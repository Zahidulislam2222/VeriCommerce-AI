"""Resumption gate G11: no account enumeration, email verification and recovery, TOTP MFA."""

from __future__ import annotations

import base64
import secrets
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402


def fresh_password() -> str:
    """Generated per run: no credential literals in the test source."""
    return "pw-" + secrets.token_urlsafe(18)


PASSWORD = fresh_password()


def make_client(settings: Any, **updates: Any) -> TestClient:
    from vericommerce_core.main import create_app

    values = {
        "account_attempts_per_hour": 1000,
        "mfa_encryption_key": SecretStr(Fernet.generate_key().decode()),
        **updates,
    }
    # A distinct client address keeps this module's sign-in attempts out of other tests' rate buckets.
    client = TestClient(
        create_app(settings.model_copy(update=values)),
        base_url="https://testserver",
        client=("gate-identity", 50000),
    )
    client.headers["Origin"] = "https://testserver"
    return client


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    from vericommerce_core import identity

    sent: list[dict[str, str]] = []

    def capture(settings: Any, recipient: str, template: str, **values: str) -> bool:
        sent.append({"to": recipient, "template": template, **values})
        return True

    monkeypatch.setattr(identity, "send_email", capture)
    return sent


EMAIL_ON = {
    "smtp_enabled": True,
    "smtp_host": "smtp.invalid",
    "smtp_username": "sender@example.test",
    "smtp_password": SecretStr("unused-in-tests"),
    "smtp_sender": "sender@example.test",
    "public_base_url": "https://testserver",
}


def token_from(message: dict[str, str], fragment: str) -> str:
    link = message["link"]
    expect(link.startswith("https://testserver/engine#" + fragment + "="), "link uses the fragment")
    return link.split("=", 1)[1]


def code_for(secret_b32: str, offset_steps: int = 0) -> str:
    from vericommerce_core.identity import hotp

    secret = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    return hotp(secret, int(time.time() // 30) + offset_steps)


def test_totp_matches_rfc6238_reference_vectors() -> None:
    from vericommerce_core.identity import hotp

    secret = b"12345678901234567890"
    vectors = {
        59: "287082",
        1111111109: "081804",
        1111111111: "050471",
        1234567890: "005924",
        2000000000: "279037",
    }
    for moment, code in vectors.items():
        expect(hotp(secret, moment // 30) == code, f"RFC 6238 vector at T={moment}")


def test_registration_does_not_reveal_existing_accounts(settings: Any, outbox: list[dict[str, str]]) -> None:
    email = f"owner-{uuid.uuid4().hex[:10]}@example.test"
    with make_client(settings, **EMAIL_ON) as client:
        first = client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
        again = client.post("/api/auth/register", json={"email": email, "password": fresh_password()})
    expect(first.status_code == again.status_code == 202, "same status for new and existing address")
    expect(first.json() == again.json(), "same body for new and existing address")
    expect(
        "set-cookie" not in first.headers and "set-cookie" not in again.headers, "no session before verify"
    )
    expect([m["template"] for m in outbox] == ["verify", "existing"], "owner of the address is told instead")


def test_unverified_login_verification_and_single_use_tokens(
    settings: Any, outbox: list[dict[str, str]]
) -> None:
    email = f"verify-{uuid.uuid4().hex[:10]}@example.test"
    with make_client(settings, **EMAIL_ON) as client:
        client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
        blocked = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        token = token_from(outbox[-1], "verify")
        verified = client.post("/api/auth/verify", json={"token": token})
        reused = client.post("/api/auth/verify", json={"token": token})
        signed_in = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    expect(blocked.status_code == 403, "unverified accounts cannot sign in")
    expect(verified.status_code == 200, "first use verifies")
    expect(reused.status_code == 400, "tokens are single-use")
    expect(signed_in.status_code == 200 and signed_in.json()["email_verified"], "verified account signs in")


def test_password_recovery_is_generic_single_use_and_revokes_sessions(
    settings: Any, outbox: list[dict[str, str]]
) -> None:
    from vericommerce_core.database import transaction

    email = f"reset-{uuid.uuid4().hex[:10]}@example.test"
    with make_client(settings, **EMAIL_ON) as client:
        client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
        client.post("/api/auth/verify", json={"token": token_from(outbox[-1], "verify")})
        client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        expect(client.get("/api/auth/me").json()["authenticated"], "signed in before reset")
        unknown = client.post("/api/auth/password/forgot", json={"email": "nobody-" + email})
        known = client.post("/api/auth/password/forgot", json={"email": email})
        expect(
            unknown.status_code == known.status_code == 202 and unknown.json() == known.json(),
            "recovery requests look identical",
        )
        token = token_from(outbox[-1], "reset")
        replacement = fresh_password()
        done = client.post("/api/auth/password/reset", json={"token": token, "password": replacement})
        again = client.post("/api/auth/password/reset", json={"token": token, "password": fresh_password()})
        expect(done.status_code == 200 and again.status_code == 400, "reset token works once")
        expect(client.get("/api/auth/me").status_code == 401, "existing sessions revoked")
        old = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        new = client.post("/api/auth/login", json={"email": email, "password": replacement})
        expect(old.status_code == 401 and new.status_code == 200, "only the new password works")
        client.post("/api/auth/password/forgot", json={"email": email})
        stale = token_from(outbox[-1], "reset")
    with transaction(settings) as db:
        db.execute("UPDATE email_tokens SET expires_at=now()-interval '1 minute' WHERE purpose='reset'")
    with make_client(settings, **EMAIL_ON) as client:
        expired = client.post("/api/auth/password/reset", json={"token": stale, "password": fresh_password()})
    expect(expired.status_code == 400, "expired tokens are refused")


def register_owner(client: TestClient) -> str:
    email = f"mfa-{uuid.uuid4().hex[:10]}@example.test"
    response = client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    expect(response.status_code == 200, "email-off registration signs in directly")
    return email


def test_mfa_enrolment_pending_login_replay_and_disable(settings: Any) -> None:
    with make_client(settings) as client:
        email = register_owner(client)
        wrong = client.post("/api/auth/mfa/enroll", json={"password": fresh_password()})
        enrolled = client.post("/api/auth/mfa/enroll", json={"password": PASSWORD}).json()
        bad = client.post("/api/auth/mfa/activate", json={"code": "000000"})
        code = code_for(enrolled["secret"])
        active = client.post("/api/auth/mfa/activate", json={"code": code})
        expect(
            wrong.status_code == 401 and bad.status_code == 400, "enrolment needs password and a real code"
        )
        expect(active.status_code == 200 and active.json()["mfa"]["enabled"], "second factor on")
        expect(enrolled["uri"].startswith("otpauth://totp/"), "authenticator provisioning URI")
        client.post("/api/auth/logout", json={})
        pending = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()
        expect(pending["mfa_pending"] and not pending["authenticated"], "password alone is not a session")
        expect(client.get("/api/products").status_code == 401, "workspace data needs the second factor")
        replay = client.post("/api/auth/mfa/verify", json={"code": code})
        expect(replay.status_code == 400, "an already used code cannot be replayed")
        verified = client.post("/api/auth/mfa/verify", json={"code": code_for(enrolled["secret"], 1)})
        expect(verified.status_code == 200 and verified.json()["authenticated"], "code completes sign-in")
        expect(client.get("/api/products").status_code == 200, "workspace data available after the code")
        disabled = client.post("/api/auth/mfa/disable", json={"code": code_for(enrolled["secret"], -1)})
        expect(disabled.status_code == 400, "codes older than the last accepted step are refused")


def test_owner_actions_require_a_recent_second_factor(settings: Any) -> None:
    from vericommerce_core.database import transaction

    with make_client(settings, mfa_required_privileged=True) as client:
        register_owner(client)
        member = {"email": "nobody@example.test", "role": "viewer"}
        no_mfa = client.post("/api/auth/members", json=member)
        expect(no_mfa.status_code == 403 and no_mfa.headers.get("x-mfa-required") == "enrol", "enrol first")
        enrolled = client.post("/api/auth/mfa/enroll", json={"password": PASSWORD}).json()
        client.post("/api/auth/mfa/activate", json={"code": code_for(enrolled["secret"])})
        allowed = client.post("/api/auth/members", json=member)
        expect(allowed.status_code == 200, "recent second factor passes the gate (invitation recorded)")
        with transaction(settings) as db:
            db.execute("UPDATE account_sessions SET mfa_verified_at=now()-interval '2 hours'")
        stale = client.post("/api/auth/members", json=member)
        expect(stale.status_code == 403 and stale.headers.get("x-mfa-required") == "verify", "step-up needed")
