"""Resumption gate G12: account export, erasure with cascade, and no resurrection after restore."""

from __future__ import annotations

import secrets
import sys
import uuid
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402


def fresh_password() -> str:
    return "pw-" + secrets.token_urlsafe(18)


def signed_in(settings: Any) -> tuple[TestClient, str, str]:
    from vericommerce_core.main import create_app

    client = TestClient(
        create_app(settings.model_copy(update={"account_attempts_per_hour": 1000})),
        base_url="https://testserver",
        client=("gate-data-rights", 50000),
    )
    client.headers["Origin"] = "https://testserver"
    client.__enter__()
    email, password = f"rights-{uuid.uuid4().hex[:10]}@example.test", fresh_password()
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    expect(response.status_code == 200, "registered")
    return client, email, password


def counts(settings: Any, account_id: str, tenant: str) -> dict[str, int]:
    from psycopg import connect

    with connect(settings.migration_database_url.get_secret_value()) as db:
        return {
            "accounts": db.execute("SELECT count(*) FROM accounts WHERE id=%s", (account_id,)).fetchone()[0],
            "workspace": db.execute(
                "SELECT count(*) FROM demo_sessions WHERE tenant_id=%s", (tenant,)
            ).fetchone()[0],
            "products": db.execute("SELECT count(*) FROM products WHERE tenant_id=%s", (tenant,)).fetchone()[
                0
            ],
        }


def test_export_contains_account_memberships_and_owned_workspace_data(settings: Any) -> None:
    client, email, _ = signed_in(settings)
    try:
        client.post(
            "/api/ingestions",
            json={"products": [{"id": "export-lamp", "name": "Export Lamp"}], "sources": []},
        )
        response = client.get("/api/auth/account/export")
    finally:
        client.__exit__(None, None, None)
    expect(response.status_code == 200, "export available")
    expect("attachment" in response.headers["content-disposition"], "downloaded as a file")
    document = response.json()
    expect(document["account"]["email"] == email, "account data included")
    expect(len(document["memberships"]) == 1, "memberships included")
    expect(len(document["owned_workspaces"]) == 1, "owned workspace content included")
    expect("password_hash" not in response.text, "no credential material exported")


def test_erasure_cascades_and_requires_password_and_confirmation(settings: Any) -> None:
    client, _, password = signed_in(settings)
    try:
        me = client.get("/api/auth/me").json()
        account_id, tenant = me["user"]["id"], me["active_tenant_id"]
        client.post(
            "/api/ingestions", json={"products": [{"id": "gone-lamp", "name": "Gone Lamp"}], "sources": []}
        )
        wrong = client.request(
            "DELETE", "/api/auth/account", json={"password": fresh_password(), "confirm": "DELETE"}
        )
        unconfirmed = client.request(
            "DELETE", "/api/auth/account", json={"password": password, "confirm": "yes"}
        )
        deleted = client.request(
            "DELETE", "/api/auth/account", json={"password": password, "confirm": "DELETE"}
        )
        after = client.get("/api/auth/me")
    finally:
        client.__exit__(None, None, None)
    expect(wrong.status_code == 401 and unconfirmed.status_code == 422, "password and explicit confirmation")
    expect(deleted.status_code == 200 and deleted.json()["workspaces_deleted"] == 1, "account erased")
    expect(after.status_code in {200, 401} and not after.json().get("authenticated"), "session ended")
    expect(counts(settings, account_id, tenant) == {"accounts": 0, "workspace": 0, "products": 0}, "cascade")


def test_shared_workspace_without_another_owner_blocks_erasure(settings: Any) -> None:
    owner, _, owner_password = signed_in(settings)
    member, member_email, member_password = signed_in(settings)
    try:
        expect(
            owner.post("/api/auth/members", json={"email": member_email, "role": "viewer"}).status_code
            == 200,
            "member invited",
        )
        accepted = member.post("/api/auth/login", json={"email": member_email, "password": member_password})
        expect(accepted.status_code == 200, "the invitation is accepted at sign-in")
        blocked = owner.request(
            "DELETE", "/api/auth/account", json={"password": owner_password, "confirm": "DELETE"}
        )
    finally:
        owner.__exit__(None, None, None)
        member.__exit__(None, None, None)
    expect(blocked.status_code == 409, "cannot orphan a shared workspace")


def test_restored_backup_does_not_resurrect_erased_accounts(settings: Any) -> None:
    from psycopg import connect
    from vericommerce_core.data_rights import reapply

    client, _, password = signed_in(settings)
    try:
        me = client.get("/api/auth/me").json()
        account_id, tenant = me["user"]["id"], me["active_tenant_id"]
        client.request("DELETE", "/api/auth/account", json={"password": password, "confirm": "DELETE"})
    finally:
        client.__exit__(None, None, None)
    admin = settings.migration_database_url.get_secret_value()
    with connect(admin) as db:
        ledger = db.execute(
            "SELECT id,account_id,tenant_ids FROM erasure_log WHERE account_id=%s", (account_id,)
        ).fetchall()
        expect(len(ledger) == 1 and str(ledger[0][2][0]) == tenant, "identifier-only erasure record")
        # Simulate restoring an older backup: the account and workspace exist again, the log does not.
        db.execute("DELETE FROM erasure_log WHERE account_id=%s", (account_id,))
        db.execute(
            "INSERT INTO accounts(id,email,password_hash) VALUES(%s,%s,'restored')",
            (account_id, f"restored-{account_id}@example.test"),
        )
        db.execute(
            "INSERT INTO demo_sessions(tenant_id,token_hash,expires_at,mode,name) "
            "VALUES(%s,%s,'infinity','merchant','restored')",
            (tenant, uuid.uuid4().hex),
        )
        db.execute(
            "INSERT INTO memberships(tenant_id,account_id,role) VALUES(%s,%s,'owner')", (tenant, account_id)
        )
    entries = [
        {
            "id": str(ledger[0][0]),
            "account_id": str(ledger[0][1]),
            "tenant_ids": [str(t) for t in ledger[0][2]],
        }
    ]
    with connect(admin) as db:
        result = reapply(db, entries)
    expect(result == {"accounts_removed": 1, "workspaces_removed": 1}, "ledger reapplied after restore")
    expect(
        counts(settings, account_id, tenant) == {"accounts": 0, "workspace": 0, "products": 0},
        "no resurrection",
    )
