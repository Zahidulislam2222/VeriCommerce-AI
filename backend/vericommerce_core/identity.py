"""Account protection: single-use email tokens, account email and TOTP second factors.

TOTP follows RFC 6238 (HMAC-SHA1, 6 digits) with a bounded clock window and strictly
increasing accepted time steps, so a code cannot be replayed. Secrets are encrypted at
rest with a dedicated key. Email tokens are random, stored only as SHA-256 digests,
expire, and are consumed atomically.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import smtplib
import ssl
import struct
import time
from email.message import EmailMessage
from email.utils import formataddr
from functools import lru_cache
from typing import Any
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from fastapi import HTTPException

from .database import Connection
from .observability import log
from .settings import Settings

# RFC 6238 / RFC 4226 protocol constants (authenticator-app compatible).
TOTP_DIGITS = 6
TOTP_SECRET_BYTES = 20
EMAIL_TOKEN_BYTES = 32


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hotp(secret: bytes, counter: int) -> str:
    mac = hmac.new(secret, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**TOTP_DIGITS).zfill(TOTP_DIGITS)


def totp_step(secret: bytes, code: str, settings: Settings, now: float | None = None) -> int | None:
    """Return the matching time step within the configured window, else None."""
    if len(code) != TOTP_DIGITS or not code.isdigit():
        return None
    current = int((time.time() if now is None else now) // settings.mfa_period_seconds)
    for step in range(current - settings.mfa_window_steps, current + settings.mfa_window_steps + 1):
        if hmac.compare_digest(hotp(secret, step), code):
            return step
    return None


def mfa_keys(settings: Settings) -> list[str]:
    """Configured keys, newest first: `VC_MFA_ENCRYPTION_KEY=new,old` during a rotation."""
    if settings.mfa_encryption_key is None:
        raise HTTPException(503, "Second-factor protection is not configured on this deployment")
    return [key.strip() for key in settings.mfa_encryption_key.get_secret_value().split(",") if key.strip()]


def fernet(settings: Settings) -> MultiFernet:
    """Encrypts with the newest key and decrypts with any listed key."""
    return MultiFernet([Fernet(key.encode()) for key in mfa_keys(settings)])


def new_secret() -> bytes:
    return secrets.token_bytes(TOTP_SECRET_BYTES)


# Recovery codes: ten groups of 5+5 characters from an unambiguous alphabet (about 50 bits each).
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
RECOVERY_CODE_COUNT = 10


def new_recovery_codes() -> list[str]:
    def part() -> str:
        return "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(5))

    return [part() + "-" + part() for _ in range(RECOVERY_CODE_COUNT)]


def is_recovery_code(code: str) -> bool:
    return len(code) == 11 and code[5] == "-"


def recovery_digests(code: str, settings: Settings) -> list[str]:
    """HMAC digests under each listed MFA key (newest first); a database copy alone cannot test guesses."""
    normalized = code.strip().lower().encode()
    digests = []
    for secret in mfa_keys(settings):
        key = hashlib.sha256(b"vericommerce-recovery-codes:" + secret.encode()).digest()
        digests.append(hmac.new(key, normalized, hashlib.sha256).hexdigest())
    return digests


def recovery_digest(code: str, settings: Settings) -> str:
    """The digest stored for a new code: under the newest key."""
    return recovery_digests(code, settings)[0]


def seal(secret: bytes, settings: Settings) -> str:
    return fernet(settings).encrypt(secret).decode()


def unseal(sealed: str, settings: Settings) -> bytes:
    try:
        return fernet(settings).decrypt(sealed.encode())
    except InvalidToken:
        raise HTTPException(503, "Second-factor secret cannot be read with the configured key") from None


def provisioning_uri(secret: bytes, email: str, settings: Settings) -> str:
    label = quote(settings.mfa_issuer + ":" + email)
    encoded = base64.b32encode(secret).decode().rstrip("=")
    return (
        f"otpauth://totp/{label}?secret={encoded}&issuer={quote(settings.mfa_issuer)}"
        f"&algorithm=SHA1&digits={TOTP_DIGITS}&period={settings.mfa_period_seconds}"
    )


def accept_code(db: Connection, account_id: str, code: str, settings: Settings, *, enabled: bool) -> bool:
    """Verify and consume a code for the account's (pending or enabled) secret under a row lock."""
    row = db.execute(
        "SELECT encrypted_secret,enabled_at,last_step FROM account_mfa WHERE account_id=%s FOR UPDATE",
        (account_id,),
    ).fetchone()
    if row is None or (row["enabled_at"] is not None) != enabled:
        return False
    if is_recovery_code(code):
        if not enabled:
            return False
        candidates = recovery_digests(code, settings)
        used = db.execute(
            "UPDATE account_mfa SET recovery_codes=ARRAY(SELECT c FROM unnest(recovery_codes) AS c "
            "WHERE c <> ALL(%s::text[])) WHERE account_id=%s AND recovery_codes && %s::text[] RETURNING 1",
            (candidates, account_id, candidates),
        ).fetchone()
        return used is not None
    step = totp_step(unseal(row["encrypted_secret"], settings), code, settings)
    if step is None or step <= row["last_step"]:
        return False
    # Re-seal under the newest key, so an old key can be retired once every secret has moved.
    resealed = fernet(settings).rotate(row["encrypted_secret"].encode()).decode()
    db.execute(
        "UPDATE account_mfa SET last_step=%s,encrypted_secret=%s WHERE account_id=%s",
        (step, resealed, account_id),
    )
    return True


def mfa_enabled(db: Connection, account_id: str) -> bool:
    row = db.execute(
        "SELECT 1 FROM account_mfa WHERE account_id=%s AND enabled_at IS NOT NULL", (account_id,)
    ).fetchone()
    return row is not None


def issue_email_token(db: Connection, account_id: str, purpose: str, settings: Settings) -> str:
    minutes = settings.email_token_ttl_minutes if purpose == "verify" else settings.password_reset_ttl_minutes
    token = secrets.token_urlsafe(EMAIL_TOKEN_BYTES)
    db.execute(
        "DELETE FROM email_tokens WHERE expires_at<now() OR (account_id=%s AND purpose=%s)",
        (account_id, purpose),
    )
    db.execute(
        "INSERT INTO email_tokens(token_hash,account_id,purpose,expires_at) "
        "VALUES(%s,%s,%s,now()+(%s * interval '1 minute'))",
        (digest(token), account_id, purpose, minutes),
    )
    return token


def consume_email_token(db: Connection, token: str, purpose: str) -> str | None:
    if not token or len(token) > 128:
        return None
    row = db.execute(
        "UPDATE email_tokens SET used_at=now() WHERE token_hash=%s AND purpose=%s "
        "AND used_at IS NULL AND expires_at>now() RETURNING account_id",
        (digest(token), purpose),
    ).fetchone()
    return str(row["account_id"]) if row else None


@lru_cache(maxsize=4)
def _templates(path: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(open(path, encoding="utf-8").read())
    for name in ("verify", "reset", "existing"):
        if not {"subject", "body"} <= set(data[name]):
            raise ValueError("Email template " + name + " needs subject and body")
    return data


def send_email(settings: Settings, recipient: str, template: str, **values: str) -> bool:
    """Send one account email. Failures are logged by class only and never change the response."""
    if not settings.smtp_enabled:
        log(logging.INFO, "email.skipped", template=template, reason="smtp_disabled")
        return False
    content = _templates(str(settings.email_templates_path))[template]
    message = EmailMessage()
    message["From"] = formataddr((settings.smtp_sender_name, settings.smtp_sender or ""))
    message["To"] = recipient
    message["Subject"] = content["subject"]
    message.set_content(content["body"].format(**values))
    password = settings.smtp_password.get_secret_value() if settings.smtp_password else ""
    host, port, timeout = settings.smtp_host or "", settings.smtp_port, settings.smtp_timeout_seconds
    try:
        context = ssl.create_default_context()
        if settings.smtp_starttls:
            with smtplib.SMTP(host, port, timeout=timeout) as smtp:
                smtp.starttls(context=context)
                smtp.login(settings.smtp_username or "", password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP_SSL(host, port, timeout=timeout, context=context) as smtp:
                smtp.login(settings.smtp_username or "", password)
                smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        log(logging.ERROR, "email.failed", template=template, error_class=type(error).__name__)
        return False
    log(logging.INFO, "email.sent", template=template)
    return True


def link(settings: Settings, fragment: str, token: str) -> str:
    # Tokens travel in the URL fragment, which browsers never send to servers or in Referer.
    base = (settings.public_base_url or "").rstrip("/")
    return f"{base}{settings.account_link_path}#{fragment}={token}"
