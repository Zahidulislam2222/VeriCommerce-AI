"""Fixes for the 2026-12-10 independent review of the resumption gate."""

from __future__ import annotations

import base64
import hashlib
import io
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402
from test_gate_identity import (  # noqa: E402
    EMAIL_ON,
    PASSWORD,
    code_for,
    fresh_password,
    make_client,
    register_owner,
    token_from,
)


def enrol(client: TestClient) -> dict[str, Any]:
    enrolled = client.post("/api/auth/mfa/enroll", json={"password": PASSWORD}).json()
    activated = client.post("/api/auth/mfa/activate", json={"code": code_for(enrolled["secret"])})
    expect(activated.status_code == 200, activated.text)
    return {"secret": enrolled["secret"], **activated.json()}


def test_approvals_require_a_recent_second_factor(settings: Any) -> None:
    from vericommerce_core.database import transaction

    with make_client(settings, mfa_required_privileged=True) as client:
        register_owner(client)
        path = f"/api/drafts/{uuid.uuid4()}/approve"
        without = client.post(path, json={})
        expect(without.status_code == 403 and without.headers.get("x-mfa-required") == "enrol", without.text)
        enrol(client)
        recent = client.post(path, json={})
        expect(recent.status_code == 404, f"step-up passed; draft unknown: {recent.text}")
        with transaction(settings) as db:
            db.execute("UPDATE account_sessions SET mfa_verified_at=now()-interval '2 hours'")
        stale = client.post(path, json={})
        expect(stale.status_code == 403 and stale.headers.get("x-mfa-required") == "verify", stale.text)


def test_unsafe_production_settings_fail_at_startup(settings: Any) -> None:
    from vericommerce_core.settings import Settings

    # Environment variables (CI sets VC_EMBEDDING_ENABLED) must not decide which check fires first.
    base = {
        "_env_file": None,
        "embedding_enabled": False,
        "database_url": settings.database_url,
        "allowed_origins": ["https://testserver"],
    }
    with pytest.raises(ValueError, match="email delivery"):
        Settings(**base, account_email_required=True, mfa_required_privileged=False)
    with pytest.raises(ValueError, match="VC_MFA_ENCRYPTION_KEY"):
        Settings(**base, account_email_required=False, mfa_required_privileged=True)
    # 50 s clears the benchmark floor (40 s + 5 s), so only the Shopify rule can refuse this.
    with pytest.raises(ValueError, match="Shopify operation budget"):
        Settings(
            **base,
            account_email_required=False,
            mfa_required_privileged=False,
            db_idle_in_transaction_timeout_ms=50000,
            shopify_operation_timeout_seconds=60,
        )
    with pytest.raises(ValueError, match="benchmark budget"):
        Settings(
            **base,
            account_email_required=False,
            mfa_required_privileged=False,
            db_idle_in_transaction_timeout_ms=45000,
        )
    accepted = Settings(
        **base,
        account_email_required=False,
        mfa_required_privileged=False,
        db_idle_in_transaction_timeout_ms=45001,
    )
    assert accepted.db_idle_in_transaction_timeout_ms == 45001
    same = SecretStr("a" * 64)
    with pytest.raises(ValueError, match="own token"):
        Settings(
            **base,
            account_email_required=False,
            mfa_required_privileged=False,
            ops_token_sha256=same,
            ops_backup_token_sha256=same,
        )


def test_invitations_do_not_reveal_accounts_and_join_on_sign_in(settings: Any) -> None:
    with make_client(settings, member_invitations_per_hour=3) as member_client:
        member_email = register_owner(member_client)
    with make_client(settings, member_invitations_per_hour=3) as client:
        register_owner(client)
        workspace = client.get("/api/auth/me").json()["active_tenant_id"]
        existing = client.post("/api/auth/members", json={"email": member_email, "role": "viewer"})
        unknown = client.post(
            "/api/auth/members",
            json={"email": f"nobody-{uuid.uuid4().hex[:8]}@example.test", "role": "viewer"},
        )
        expect(existing.status_code == unknown.status_code == 200, existing.text + unknown.text)
        expect(
            set(existing.json()) == set(unknown.json()) == {"members", "invitations"}, "same response shape"
        )
        expect(len(existing.json()["members"]) == len(unknown.json()["members"]) == 1, "no member added yet")
        third = client.post("/api/auth/members", json={"email": "third@example.test", "role": "viewer"})
        limited = client.post("/api/auth/members", json={"email": "fourth@example.test", "role": "viewer"})
        expect(third.status_code == 200 and limited.status_code == 429, "invitations are rate limited")
    with make_client(settings) as member_client:
        signed_in = member_client.post("/api/auth/login", json={"email": member_email, "password": PASSWORD})
        workspaces = {item["tenant_id"] for item in signed_in.json()["memberships"]}
    expect(workspace in workspaces, "the invitation became a membership at sign-in")


def test_export_contains_every_workspace_table(settings: Any) -> None:
    from psycopg import sql
    from vericommerce_core.database import TENANT_TABLES, transaction

    with make_client(settings) as client:
        register_owner(client)
        catalog = client.post(
            "/api/uploads",
            json={
                "source_id": "export-catalog",
                "filename": "catalog.json",
                "media_type": "application/json",
                "version": "1",
                "content_base64": base64.b64encode(settings.seed_path.read_bytes()).decode(),
            },
        )
        expect(catalog.status_code == 202, catalog.text)
        # Finish queued work so no stray job is left for other tests' workers.
        from vericommerce_core import jobs

        while jobs.process_one(settings):
            pass
        imported = client.get("/api/jobs/" + catalog.json()["job"]["id"]).json()["job"]
        expect(imported["status"] == "succeeded", f"catalog import job: {imported}")
        image = io.BytesIO()
        Image.new("RGB", (4, 4), (200, 30, 30)).save(image, format="PNG")
        uploaded = client.post(
            "/api/uploads",
            json={
                "product_id": "forma-one",
                "source_id": "export-photo",
                "filename": "photo.png",
                "media_type": "image/png",
                "version": "1",
                "content_base64": base64.b64encode(image.getvalue()).decode(),
            },
        )
        expect(uploaded.status_code == 202, uploaded.text)
        while jobs.process_one(settings):
            pass
        tenant = client.get("/api/auth/me").json()["active_tenant_id"]
        response = client.get("/api/auth/account/export")
        expect(response.status_code == 200, f"export with a binary upload: {response.status_code}")
        document = response.json()
    exported = document["owned_workspaces"][0]
    files = {item["source_id"]: item for item in exported["evidence_uploads"]}
    expect(files["export-photo"]["content_bytes"] == len(image.getvalue()), "file listed by size")
    expect(all("content" not in item for item in files.values()), "file bytes are not embedded")
    with transaction(settings, tenant) as db:
        for table in TENANT_TABLES:
            query = sql.SQL("SELECT count(*) AS n FROM {} WHERE tenant_id=%s").format(sql.Identifier(table))
            row = db.execute(query, (tenant,)).fetchone()
            expect(row is not None and len(exported[table]) == row["n"], f"{table} exported in full")
    expect(
        "encrypted_tokens" not in str(exported["shopify_connections"]), "sealed store tokens are not exported"
    )


def test_recovery_codes_work_once_and_mfa_changes_reset_other_sessions(settings: Any) -> None:
    # Every app instance of one deployment shares the MFA key; make_client would generate a new one.
    shared = {"mfa_encryption_key": SecretStr(Fernet.generate_key().decode())}
    with make_client(settings, **shared) as first:
        email = register_owner(first)
        activated = enrol(first)
        codes = activated["recovery_codes"]
        expect(len(codes) == 10 and len(set(codes)) == 10, "ten distinct recovery codes")
        with make_client(settings, **shared) as second:
            second.post("/api/auth/login", json={"email": email, "password": PASSWORD})
            expect(
                second.get("/api/auth/me").json().get("mfa_pending") is True,
                "second device must confirm the factor",
            )
            used = second.post("/api/auth/mfa/verify", json={"code": codes[0]})
            expect(used.status_code == 200, "a recovery code confirms the sign-in")
            first.post("/api/auth/mfa/disable", json={"code": codes[1]})
            first_again = enrol(first)
            expect(
                second.get("/api/auth/me").json().get("mfa_pending") is True,
                "a new factor needs confirming on other devices",
            )
            reused = second.post("/api/auth/mfa/verify", json={"code": codes[0]})
            expect(reused.status_code == 400, "old recovery codes stop working with the new factor")
            fresh = second.post("/api/auth/mfa/verify", json={"code": first_again["recovery_codes"][0]})
            again = second.post("/api/auth/mfa/verify", json={"code": first_again["recovery_codes"][0]})
            expect(fresh.status_code == 200 and again.status_code == 400, "each recovery code works once")


def test_operations_tokens_are_separated_by_purpose(settings: Any) -> None:
    from vericommerce_core.main import create_app

    tokens = {purpose: f"ops-{purpose}-" + uuid.uuid4().hex for purpose in ("status", "backups", "erasures")}
    digests = {
        purpose: SecretStr(hashlib.sha256(token.encode()).hexdigest()) for purpose, token in tokens.items()
    }
    app = create_app(
        settings.model_copy(
            update={
                "ops_token_sha256": digests["status"],
                "ops_backup_token_sha256": digests["backups"],
                "ops_erasure_token_sha256": digests["erasures"],
            }
        )
    )
    with TestClient(app, base_url="https://testserver") as client:
        wrong = client.get("/api/ops/erasures", headers={"Authorization": "Bearer " + tokens["status"]})
        right = client.get("/api/ops/erasures", headers={"Authorization": "Bearer " + tokens["erasures"]})
    expect(wrong.status_code == 401 and right.status_code == 200, f"{wrong.status_code} {right.status_code}")


def test_failed_sync_is_closed_and_its_key_released_on_any_error(settings: Any, monkeypatch: Any) -> None:
    import test_identity_and_shopify as support
    from vericommerce_core import shopify_routes
    from vericommerce_core.database import transaction

    monkeypatch.setattr(support, "SHOP", f"test-{uuid.uuid4().hex}.myshopify.com")
    config = support.configured(settings)
    with support.browser(config) as client:
        tenant = support.register(client)["active_tenant_id"]
        support.install_provider(client, config)
        support.connect(client, config)

        def broken(*_: Any, **__: Any) -> None:
            raise RuntimeError("simulated database failure")

        monkeypatch.setattr(shopify_routes, "apply_record", broken)
        key = {"Idempotency-Key": str(uuid.uuid4())}
        with pytest.raises(RuntimeError):
            client.post("/api/shopify/sync", json={}, headers=key)
        with transaction(config, tenant) as db:
            status = db.execute("SELECT status FROM shopify_syncs WHERE tenant_id=%s", (tenant,)).fetchone()
            stored = db.execute("SELECT 1 FROM idempotency_keys WHERE tenant_id=%s", (tenant,)).fetchone()
    expect(status is not None and status["status"] == "failed", f"sync closed: {status}")
    expect(stored is None, "the key is released for a retry")


def test_unsupported_question_across_all_products_abstains(client: Any) -> None:
    unsupported = client.post(
        "/api/answers", json={"query": "Which product carries a fire safety certification?"}
    )
    supported = client.post("/api/answers", json={"query": "What power input does the lamp require?"})
    expect(unsupported.status_code == 200 and unsupported.json()["abstained"], unsupported.text[:300])
    expect(supported.status_code == 200 and not supported.json()["abstained"], supported.text[:300])
    expect(fresh_password() != fresh_password(), "helper import used")


def test_store_sync_requires_a_recent_second_factor(settings: Any) -> None:
    with make_client(settings, mfa_required_privileged=True) as client:
        register_owner(client)
        refused = client.post("/api/shopify/sync", json={}, headers={"Idempotency-Key": str(uuid.uuid4())})
    expect(refused.status_code == 403 and refused.headers.get("x-mfa-required") == "enrol", refused.text)


def test_unconfirmed_address_never_accepts_an_invitation(settings: Any) -> None:
    from vericommerce_core import account_repository as accounts
    from vericommerce_core.database import transaction

    with make_client(settings) as squatter:
        address = register_owner(squatter)  # email-off test registration: the address is never confirmed
    with make_client(settings) as owner:
        register_owner(owner)
        workspace = owner.get("/api/auth/me").json()["active_tenant_id"]
        invited = owner.post("/api/auth/members", json={"email": address, "role": "owner"})
        expect(invited.status_code == 200, invited.text)
    strict = settings.model_copy(update={**EMAIL_ON, "account_email_required": True})
    with transaction(settings) as db:
        account = db.execute("SELECT id FROM accounts WHERE email=%s", (address,)).fetchone()
        expect(account is not None, "invited account exists")
        accounts.accept_invitations(db, str(account["id"]), strict)
        joined = db.execute(
            "SELECT 1 FROM memberships WHERE tenant_id=%s AND account_id=%s", (workspace, account["id"])
        ).fetchone()
        pending = db.execute(
            "SELECT 1 FROM member_invitations WHERE tenant_id=%s AND email=%s", (workspace, address)
        ).fetchone()
    expect(joined is None, "an unconfirmed address does not join through an invitation")
    expect(pending is not None, "the invitation stays pending for the real owner of the address")
    with make_client(
        settings, **strict.model_dump(include={*EMAIL_ON, "account_email_required"})
    ) as squatter:
        refused = squatter.post("/api/auth/login", json={"email": address, "password": PASSWORD})
    expect(refused.status_code == 403, "with email on, the unconfirmed address cannot sign in at all")


def test_recovery_codes_are_stored_as_keyed_digests(settings: Any) -> None:
    from vericommerce_core.database import transaction

    with make_client(settings) as client:
        email = register_owner(client)
        codes = enrol(client)["recovery_codes"]
    with transaction(settings) as db:
        row = db.execute(
            "SELECT m.recovery_codes FROM account_mfa m "
            "JOIN accounts a ON a.id=m.account_id WHERE a.email=%s",
            (email,),
        ).fetchone()
    stored = set(row["recovery_codes"]) if row else set()
    expect(len(stored) == 10, "ten digests stored")
    expect(not stored & {hashlib.sha256(code.encode()).hexdigest() for code in codes}, "not a bare SHA-256")
    expect(not stored & set(codes), "codes are never stored in plain text")


def test_mfa_key_rotation_keeps_factors_and_codes_working(settings: Any) -> None:
    from vericommerce_core.database import transaction

    old = Fernet.generate_key().decode()
    new = Fernet.generate_key().decode()
    with make_client(settings, mfa_encryption_key=SecretStr(old)) as client:
        email = register_owner(client)
        enrolled = enrol(client)
    rotating = {"mfa_encryption_key": SecretStr(new + "," + old)}
    with make_client(settings, **rotating) as client:
        client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        by_code = client.post("/api/auth/mfa/verify", json={"code": code_for(enrolled["secret"], 1)})
        expect(by_code.status_code == 200, f"old-key secret still verifies: {by_code.text}")
        by_recovery = client.post("/api/auth/mfa/verify", json={"code": enrolled["recovery_codes"][0]})
        expect(by_recovery.status_code == 200, "old-key recovery code still works")
        renewed = client.post("/api/auth/mfa/recovery-codes", json={"code": enrolled["recovery_codes"][1]})
        expect(renewed.status_code == 200 and len(renewed.json()["recovery_codes"]) == 10, renewed.text)
        stale = client.post("/api/auth/mfa/verify", json={"code": enrolled["recovery_codes"][2]})
        expect(stale.status_code == 400, "renewing replaces every earlier code")
    with transaction(settings) as db:
        # Test-only: reuse the current time step instead of waiting 30 s for a fresh one.
        db.execute(
            "UPDATE account_mfa SET last_step=0 WHERE account_id=(SELECT id FROM accounts WHERE email=%s)",
            (email,),
        )
    with make_client(settings, mfa_encryption_key=SecretStr(new)) as client:
        client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        resealed = client.post("/api/auth/mfa/verify", json={"code": code_for(enrolled["secret"])})
        fresh = client.post("/api/auth/mfa/verify", json={"code": renewed.json()["recovery_codes"][0]})
    expect(resealed.status_code == 200, "the secret was re-sealed under the new key, so the old key can go")
    expect(fresh.status_code == 200, "codes issued during the rotation use the new key")
    with transaction(settings) as db:
        row = db.execute(
            "SELECT m.encrypted_secret FROM account_mfa m "
            "JOIN accounts a ON a.id=m.account_id WHERE a.email=%s",
            (email,),
        ).fetchone()
    expect(
        row is not None and Fernet(new.encode()).decrypt(row["encrypted_secret"].encode()), "sealed under new"
    )


def test_invitations_are_refused_where_no_address_can_be_confirmed(settings: Any) -> None:
    strict = {"account_email_required": True, "registration_enabled": False, "smtp_enabled": False}
    with make_client(settings) as setup:
        email = register_owner(setup)
    with make_client(settings, **strict) as owner:
        owner.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        refused = owner.post("/api/auth/members", json={"email": "someone@example.test", "role": "viewer"})
    expect(refused.status_code == 409 and "email delivery" in refused.text, refused.text)


def test_confirmed_address_accepts_invitation_with_email_required(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vericommerce_core import identity

    outbox: list[dict[str, str]] = []
    monkeypatch.setattr(
        identity,
        "send_email",
        lambda _s, to, template, **v: outbox.append({"to": to, "template": template, **v}) or True,
    )
    strict = {**EMAIL_ON, "account_email_required": True}
    invitee = f"invitee-{uuid.uuid4().hex[:8]}@example.test"
    with make_client(settings, **strict) as owner:
        owner_email = f"owner-{uuid.uuid4().hex[:8]}@example.test"
        owner.post("/api/auth/register", json={"email": owner_email, "password": PASSWORD})
        owner.post("/api/auth/verify", json={"token": token_from(outbox[-1], "verify")})
        owner.post("/api/auth/login", json={"email": owner_email, "password": PASSWORD})
        workspace = owner.get("/api/auth/me").json()["active_tenant_id"]
        invited = owner.post("/api/auth/members", json={"email": invitee, "role": "editor"})
        expect(invited.status_code == 200, invited.text)
    with make_client(settings, **strict) as member:
        member.post("/api/auth/register", json={"email": invitee, "password": PASSWORD})
        confirmed = member.post("/api/auth/verify", json={"token": token_from(outbox[-1], "verify")})
        expect(confirmed.status_code == 200, confirmed.text)
        signed_in = member.post("/api/auth/login", json={"email": invitee, "password": PASSWORD})
        roles = {item["tenant_id"]: item["role"] for item in signed_in.json()["memberships"]}
    expect(roles.get(workspace) == "editor", f"confirmed address joined with the invited role: {roles}")
