"""Same-origin accounts: registration without enumeration, email verification and recovery,
TOTP second factors, workspace selection and owner membership administration."""

from __future__ import annotations

import base64
import threading
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from . import account_repository as accounts
from . import identity as protection
from .database import transaction
from .models import EmptyBody
from .security import rate_limit
from .settings import Settings

Email = Annotated[
    str,
    StringConstraints(
        min_length=3,
        max_length=254,
        pattern=r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?\.[a-zA-Z]{2,63}$",
    ),
]
Role = Literal["owner", "reviewer", "editor", "viewer"]


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Email
    password: str = Field(min_length=12, max_length=128)
    tenant_name: str = Field(default="My workspace", min_length=1, max_length=100)


class EmailOnly(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Email


class TokenInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


class PasswordReset(TokenInput):
    password: str = Field(min_length=12, max_length=128)


class PasswordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)


class CodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # A six-digit authenticator code, or a single-use recovery code (xxxxx-xxxxx).
    code: str = Field(pattern=r"^(?:[0-9]{6}|[A-Za-z2-9]{5}-[A-Za-z2-9]{5})$")


GENERIC_EMAIL_RESPONSE = {
    "status": "check_email",
    "detail": "If the address can receive mail, a message with the next step is on its way.",
}


class TenantName(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)


class SelectTenant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tenant_id: UUID


class AddMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Email
    role: Role


class ChangeMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: UUID
    role: Role | None


def install(app: FastAPI, settings: Settings) -> None:
    capacity = threading.BoundedSemaphore(settings.password_parallelism)

    def login_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            settings.account_cookie_name,
            token,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="strict",
            max_age=settings.account_session_ttl_seconds,
            path="/api",
        )

    def attempts(request: Request) -> None:
        address = request.client.host if request.client else "unknown"
        with transaction(settings) as db:
            rate_limit(
                db, accounts.hashed(address), "account-auth", settings.account_attempts_per_hour, hour=True
            )

    def output_for_token(request: Request, token: str) -> dict[str, Any]:
        request._cookies = {**request.cookies, settings.account_cookie_name: token}
        return accounts.account_output(request)

    @app.get("/api/auth/me")
    def me(request: Request) -> dict[str, Any]:
        return accounts.account_output(request)

    def email_quota(email: str) -> bool:
        """Per-address send budget; exceeding it silently skips sending (never reveals existence)."""
        try:
            with transaction(settings) as db:
                key = accounts.hashed("email:" + email)
                rate_limit(db, key, "account-email", settings.email_sends_per_hour, hour=True)
        except HTTPException:
            return False
        return True

    def send_verification(account_id: str, email: str) -> None:
        if not email_quota(email):
            return
        with transaction(settings) as db:
            token = protection.issue_email_token(db, account_id, "verify", settings)
        protection.send_email(
            settings,
            email,
            "verify",
            link=protection.link(settings, "verify", token),
            minutes=str(settings.email_token_ttl_minutes),
        )

    def send_reset(account_id: str, email: str, template: str = "reset") -> None:
        if not email_quota(email):
            return
        with transaction(settings) as db:
            token = protection.issue_email_token(db, account_id, "reset", settings)
        protection.send_email(
            settings,
            email,
            template,
            link=protection.link(settings, "reset", token),
            minutes=str(settings.password_reset_ttl_minutes),
        )

    @app.post("/api/auth/register")
    def register(body: Credentials, request: Request, response: Response) -> dict[str, Any]:
        if not settings.registration_enabled:
            raise HTTPException(403, "Account registration is disabled")
        attempts(request)
        if not capacity.acquire(timeout=settings.password_queue_timeout_seconds):
            raise HTTPException(429, "Password processing capacity reached; retry later")
        try:
            encoded = accounts.password_hash(body.password, settings)
        finally:
            capacity.release()
        email = body.email.lower()
        account_id = str(uuid4())
        try:
            with transaction(settings) as db:
                db.execute("SELECT pg_advisory_xact_lock(hashtext('vericommerce-account-quota'))")
                count = db.execute("SELECT count(*) AS n FROM accounts").fetchone()
                if count and count["n"] >= settings.account_max_accounts:
                    raise HTTPException(429, "Account registration capacity reached")
                db.execute(
                    "INSERT INTO accounts(id,email,password_hash) VALUES(%s,%s,%s)",
                    (account_id, email, encoded),
                )
                tenant = accounts.create_tenant(db, account_id, body.tenant_name, settings)
                token = None
                if not settings.smtp_enabled:
                    accounts.accept_invitations(db, account_id, settings)
                    token = accounts.create_session(db, account_id, tenant, settings)
        except psycopg.errors.UniqueViolation:
            if not settings.smtp_enabled:
                raise HTTPException(409, "Registration could not be completed for this email") from None
            # Same response as a new address; the owner of the address is told instead.
            with transaction(settings) as db:
                existing = db.execute("SELECT id FROM accounts WHERE email=%s", (email,)).fetchone()
            if existing:
                send_reset(str(existing["id"]), email, "existing")
            response.status_code = 202
            return GENERIC_EMAIL_RESPONSE
        if token is None:
            send_verification(account_id, email)
            response.status_code = 202
            return GENERIC_EMAIL_RESPONSE
        login_cookie(response, token)
        return output_for_token(request, token)

    @app.post("/api/auth/verify")
    def verify_email(body: TokenInput, request: Request) -> dict[str, Any]:
        attempts(request)
        with transaction(settings) as db:
            account_id = protection.consume_email_token(db, body.token, "verify")
            if account_id is None:
                raise HTTPException(400, "This confirmation link is invalid, used or expired")
            row = db.execute(
                "UPDATE accounts SET email_verified_at=coalesce(email_verified_at,now()) "
                "WHERE id=%s RETURNING email",
                (account_id,),
            ).fetchone()
            if row:
                accounts.accept_invitations(db, str(account_id), settings)
        return {"verified": True}

    @app.post("/api/auth/verify/resend", status_code=202)
    def resend_verification(body: EmailOnly, request: Request) -> dict[str, str]:
        attempts(request)
        with transaction(settings) as db:
            row = db.execute(
                "SELECT id FROM accounts WHERE email=%s AND email_verified_at IS NULL", (body.email.lower(),)
            ).fetchone()
        if row and settings.smtp_enabled:
            send_verification(str(row["id"]), body.email.lower())
        return GENERIC_EMAIL_RESPONSE

    @app.post("/api/auth/password/forgot", status_code=202)
    def forgot_password(body: EmailOnly, request: Request) -> dict[str, str]:
        attempts(request)
        with transaction(settings) as db:
            row = db.execute("SELECT id FROM accounts WHERE email=%s", (body.email.lower(),)).fetchone()
        if row and settings.smtp_enabled:
            send_reset(str(row["id"]), body.email.lower())
        return GENERIC_EMAIL_RESPONSE

    @app.post("/api/auth/password/reset")
    def reset_password(body: PasswordReset, request: Request) -> dict[str, Any]:
        attempts(request)
        if not capacity.acquire(timeout=settings.password_queue_timeout_seconds):
            raise HTTPException(429, "Password processing capacity reached; retry later")
        try:
            encoded = accounts.password_hash(body.password, settings)
        finally:
            capacity.release()
        with transaction(settings) as db:
            account_id = protection.consume_email_token(db, body.token, "reset")
            if account_id is None:
                raise HTTPException(400, "This reset link is invalid, used or expired")
            db.execute(
                "UPDATE accounts SET password_hash=%s,email_verified_at=coalesce(email_verified_at,now()) "
                "WHERE id=%s",
                (encoded, account_id),
            )
            # Every existing session ends: a reset is also the response to a suspected takeover.
            db.execute("DELETE FROM account_sessions WHERE account_id=%s", (account_id,))
        return {"reset": True}

    @app.post("/api/auth/login")
    def login(body: Credentials, request: Request, response: Response) -> dict[str, Any]:
        attempts(request)
        with transaction(settings) as db:
            account = db.execute(
                "SELECT id,password_hash,email_verified_at FROM accounts WHERE email=%s",
                (body.email.lower(),),
            ).fetchone()
        if not capacity.acquire(timeout=settings.password_queue_timeout_seconds):
            raise HTTPException(429, "Password processing capacity reached; retry later")
        try:
            valid = accounts.password_valid(
                body.password, account["password_hash"] if account else None, settings
            )
        finally:
            capacity.release()
        if not valid or account is None:
            raise HTTPException(401, "Email or password is incorrect")
        if settings.smtp_enabled and account["email_verified_at"] is None:
            raise HTTPException(403, "Confirm your email address first; you can request a new link")
        with transaction(settings) as db:
            old = request.cookies.get(settings.account_cookie_name, "")
            db.execute("DELETE FROM account_sessions WHERE token_hash=%s", (accounts.hashed(old),))
            accounts.accept_invitations(db, str(account["id"]), settings)
            membership = db.execute(
                "SELECT tenant_id FROM memberships WHERE account_id=%s ORDER BY tenant_id LIMIT 1",
                (account["id"],),
            ).fetchone()
            token = accounts.create_session(
                db, str(account["id"]), str(membership["tenant_id"]) if membership else None, settings
            )
        login_cookie(response, token)
        return output_for_token(request, token)

    @app.post("/api/auth/logout")
    def logout(_: EmptyBody, request: Request, response: Response) -> dict[str, bool]:
        with transaction(settings) as db:
            db.execute(
                "DELETE FROM account_sessions WHERE token_hash=%s",
                (accounts.hashed(request.cookies.get(settings.account_cookie_name, "")),),
            )
        response.delete_cookie(
            settings.account_cookie_name,
            path="/api",
            secure=settings.cookie_secure,
            httponly=True,
            samesite="strict",
        )
        return {"authenticated": False}

    def mfa_attempts(account_id: str) -> None:
        with transaction(settings) as db:
            key = accounts.hashed("mfa:" + account_id)
            rate_limit(db, key, "account-mfa", settings.mfa_attempts_per_hour, hour=True)

    @app.post("/api/auth/mfa/enroll")
    def mfa_enroll(body: PasswordInput, request: Request) -> dict[str, str]:
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        mfa_attempts(identity["id"])
        with transaction(settings) as db:
            row = db.execute("SELECT password_hash FROM accounts WHERE id=%s", (identity["id"],)).fetchone()
        if not capacity.acquire(timeout=settings.password_queue_timeout_seconds):
            raise HTTPException(429, "Password processing capacity reached; retry later")
        try:
            valid = accounts.password_valid(body.password, row["password_hash"] if row else None, settings)
        finally:
            capacity.release()
        if not valid:
            raise HTTPException(401, "Password is incorrect")
        secret = protection.new_secret()
        with transaction(settings) as db:
            if protection.mfa_enabled(db, identity["id"]):
                raise HTTPException(409, "Two-step verification is already on")
            db.execute(
                "INSERT INTO account_mfa(account_id,encrypted_secret) VALUES(%s,%s) ON CONFLICT(account_id) "
                "DO UPDATE SET encrypted_secret=EXCLUDED.encrypted_secret,last_step=0,created_at=now() "
                "WHERE account_mfa.enabled_at IS NULL",
                (identity["id"], protection.seal(secret, settings)),
            )
        return {
            "secret": base64.b32encode(secret).decode().rstrip("="),
            "uri": protection.provisioning_uri(secret, identity["email"], settings),
        }

    @app.post("/api/auth/mfa/activate")
    def mfa_activate(body: CodeInput, request: Request) -> dict[str, Any]:
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        mfa_attempts(identity["id"])
        with transaction(settings) as db:
            if not protection.accept_code(db, identity["id"], body.code, settings, enabled=False):
                raise HTTPException(400, "That code did not match; check the time on your device and retry")
            codes = protection.new_recovery_codes()
            db.execute(
                "UPDATE account_mfa SET enabled_at=now(),recovery_codes=%s WHERE account_id=%s",
                ([protection.recovery_digest(code, settings) for code in codes], identity["id"]),
            )
            # Other signed-in devices must confirm the new factor; only this session is verified.
            db.execute(
                "UPDATE account_sessions SET mfa_verified_at=CASE WHEN token_hash=%s THEN now() END "
                "WHERE account_id=%s",
                (identity["token_hash"], identity["id"]),
            )
        # Shown once; only digests are stored.
        return {**accounts.account_output(request), "recovery_codes": codes}

    @app.post("/api/auth/mfa/verify")
    def mfa_verify(body: CodeInput, request: Request) -> dict[str, Any]:
        identity = accounts.account_identity(request, allow_mfa_pending=True)
        if identity is None:
            raise HTTPException(401, "Account required")
        mfa_attempts(identity["id"])
        with transaction(settings) as db:
            if not protection.accept_code(db, identity["id"], body.code, settings, enabled=True):
                raise HTTPException(400, "That code did not match or was already used")
            db.execute(
                "UPDATE account_sessions SET mfa_verified_at=now() WHERE token_hash=%s",
                (identity["token_hash"],),
            )
        return accounts.account_output(request)

    @app.post("/api/auth/mfa/recovery-codes")
    def mfa_recovery_codes(body: CodeInput, request: Request) -> dict[str, Any]:
        """Replace all recovery codes after a current code; the new ones are shown once."""
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        mfa_attempts(identity["id"])
        codes = protection.new_recovery_codes()
        with transaction(settings) as db:
            if not protection.accept_code(db, identity["id"], body.code, settings, enabled=True):
                raise HTTPException(400, "That code did not match or was already used")
            db.execute(
                "UPDATE account_mfa SET recovery_codes=%s WHERE account_id=%s",
                ([protection.recovery_digest(code, settings) for code in codes], identity["id"]),
            )
        return {"recovery_codes": codes}

    @app.post("/api/auth/mfa/disable")
    def mfa_disable(body: CodeInput, request: Request) -> dict[str, Any]:
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        mfa_attempts(identity["id"])
        with transaction(settings) as db:
            if not protection.accept_code(db, identity["id"], body.code, settings, enabled=True):
                raise HTTPException(400, "That code did not match or was already used")
            db.execute("DELETE FROM account_mfa WHERE account_id=%s", (identity["id"],))
            # No session keeps a verification that belonged to the removed factor.
            db.execute(
                "UPDATE account_sessions SET mfa_verified_at=NULL WHERE account_id=%s", (identity["id"],)
            )
        return accounts.account_output(request)

    @app.post("/api/auth/tenants")
    def create_workspace(body: TenantName, request: Request) -> dict[str, Any]:
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        with transaction(settings) as db:
            tenant = accounts.create_tenant(db, identity["id"], body.name, settings)
            db.execute(
                "UPDATE account_sessions SET active_tenant_id=%s WHERE token_hash=%s",
                (tenant, identity["token_hash"]),
            )
        return accounts.account_output(request)

    @app.post("/api/auth/tenant/select")
    def select_workspace(body: SelectTenant, request: Request) -> dict[str, Any]:
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        with transaction(settings) as db:
            if not db.execute(
                "SELECT 1 FROM memberships WHERE account_id=%s AND tenant_id=%s",
                (identity["id"], body.tenant_id),
            ).fetchone():
                raise HTTPException(403, "Workspace membership required")
            db.execute(
                "UPDATE account_sessions SET active_tenant_id=%s WHERE token_hash=%s",
                (body.tenant_id, identity["token_hash"]),
            )
        return accounts.account_output(request)

    @app.get("/api/auth/members")
    def list_members(request: Request) -> dict[str, Any]:
        identity = accounts.require_owner(request)
        with transaction(settings) as db:
            tenant = accounts.lock_owner(db, identity)
            return {"members": accounts.members(db, tenant), "invitations": accounts.invitations(db, tenant)}

    @app.post("/api/auth/members")
    def add_member(body: AddMember, request: Request) -> dict[str, Any]:
        identity = accounts.require_owner(request)
        accounts.require_recent_mfa(identity, settings)
        if settings.account_email_required and not settings.smtp_enabled:
            # Only a confirmed address accepts an invitation. Without email no new address can be
            # confirmed, so refuse rather than record invitations most invitees could never accept.
            raise HTTPException(409, "Invitations need email delivery to be configured on this deployment")
        tenant = identity["active_tenant_id"]
        with transaction(settings) as db:
            accounts.lock_owner(db, identity)
            rate_limit(
                db, "invite:" + identity["id"], "invite", settings.member_invitations_per_hour, hour=True
            )
            count = db.execute(
                "SELECT (SELECT count(*) FROM memberships WHERE tenant_id=%s)"
                "+(SELECT count(*) FROM member_invitations WHERE tenant_id=%s) AS n",
                (tenant, tenant),
            ).fetchone()
            if count and count["n"] >= settings.account_max_members:
                raise HTTPException(409, "Workspace member limit reached")
            # Same record and response whether or not the address has an account.
            db.execute(
                "INSERT INTO member_invitations(tenant_id,email,role) VALUES(%s,%s,%s) "
                "ON CONFLICT(tenant_id,email) DO UPDATE SET role=EXCLUDED.role",
                (tenant, body.email.lower(), body.role),
            )
            return {"members": accounts.members(db, tenant), "invitations": accounts.invitations(db, tenant)}

    @app.delete("/api/auth/invitations")
    def cancel_invitation(body: EmailOnly, request: Request) -> dict[str, Any]:
        identity = accounts.require_owner(request)
        accounts.require_recent_mfa(identity, settings)
        with transaction(settings) as db:
            tenant = accounts.lock_owner(db, identity)
            db.execute(
                "DELETE FROM member_invitations WHERE tenant_id=%s AND email=%s", (tenant, body.email.lower())
            )
            return {"members": accounts.members(db, tenant), "invitations": accounts.invitations(db, tenant)}

    @app.patch("/api/auth/members")
    def change_member(body: ChangeMember, request: Request) -> dict[str, Any]:
        identity = accounts.require_owner(request)
        accounts.require_recent_mfa(identity, settings)
        tenant = identity["active_tenant_id"]
        with transaction(settings) as db:
            accounts.lock_owner(db, identity)
            row = db.execute(
                "SELECT role FROM memberships WHERE tenant_id=%s AND account_id=%s FOR UPDATE",
                (tenant, body.account_id),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Member not found")
            owners = db.execute(
                "SELECT count(*) AS n FROM memberships WHERE tenant_id=%s AND role='owner'", (tenant,)
            ).fetchone()
            if row["role"] == "owner" and body.role != "owner" and owners and owners["n"] <= 1:
                raise HTTPException(409, "The last owner cannot be removed or demoted")
            if body.role is None:
                db.execute(
                    "DELETE FROM memberships WHERE tenant_id=%s AND account_id=%s", (tenant, body.account_id)
                )
            else:
                db.execute(
                    "UPDATE memberships SET role=%s WHERE tenant_id=%s AND account_id=%s",
                    (body.role, tenant, body.account_id),
                )
            return {"members": accounts.members(db, tenant)}
