"""Account data export and erasure, and reapplying erasures after a restore.

Erasure removes the account and every workspace it alone belongs to; deleting a
workspace registry row cascades to all of that workspace's tables. The erasure log
holds random identifiers only. Because a restore can bring back an older database,
the operations endpoint exposes those identifiers so the backup operator keeps an
append-only ledger outside the database; `reapply` runs that ledger after a restore.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field

from . import account_repository as accounts
from .database import TENANT_TABLES, Connection, transaction
from .security import rate_limit
from .settings import Settings, get_settings

# Every workspace table is exported in full for workspaces the account owns, except sealed
# credentials. Each workspace is quota-bounded. Binary columns (uploaded files) are listed by
# size as `<column>_bytes`, not embedded; the files stay downloadable from the workspace.
EXPORT_EXCLUDED_COLUMNS = {"shopify_connections": {"encrypted_tokens"}}


def export_columns(db: Connection, table: str) -> sql.Composable:
    columns = db.execute(
        "SELECT column_name,data_type FROM information_schema.columns "
        "WHERE table_schema=current_schema() AND table_name=%s ORDER BY ordinal_position",
        (table,),
    ).fetchall()
    # pg_attribute lists every column whatever the role's privileges; information_schema only
    # the visible ones. A difference would silently shorten the export, so refuse instead.
    total = db.execute(
        "SELECT count(*) AS n FROM pg_attribute "
        "WHERE attrelid=to_regclass(quote_ident(current_schema())||'.'||quote_ident(%s)) "
        "AND attnum>0 AND NOT attisdropped",
        (table,),
    ).fetchone()
    if total is None or total["n"] != len(columns):
        raise RuntimeError(f"Export cannot see every column of {table}")
    hidden = EXPORT_EXCLUDED_COLUMNS.get(table, set())
    selected: list[sql.Composable] = []
    for column in columns:
        name = column["column_name"]
        if name in hidden:
            continue
        if column["data_type"] == "bytea":
            size = sql.SQL("octet_length({}) AS {}")
            selected.append(size.format(sql.Identifier(name), sql.Identifier(name + "_bytes")))
        else:
            selected.append(sql.Identifier(name))
    if not selected:
        raise RuntimeError(f"No exportable columns for {table}")
    return sql.SQL(",").join(selected)


def workspace_export(db: Connection, tenant: str) -> dict[str, Any]:
    result: dict[str, Any] = {"tenant_id": tenant}
    for table in TENANT_TABLES:
        query = sql.SQL("SELECT {} FROM {} WHERE tenant_id=%s").format(
            export_columns(db, table), sql.Identifier(table)
        )
        result[table] = db.execute(query, (tenant,)).fetchall()
    result["member_invitations"] = db.execute(
        "SELECT email,role,created_at FROM member_invitations WHERE tenant_id=%s", (tenant,)
    ).fetchall()
    return result


class DeleteAccount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)
    confirm: str = Field(pattern=r"^DELETE$")


def owned_workspaces(db: Connection, account_id: str) -> tuple[list[str], list[str]]:
    """Return (workspaces only this account belongs to, workspaces that would lose their last owner)."""
    rows = db.execute(
        "SELECT m.tenant_id,m.role,"
        "(SELECT count(*) FROM memberships o WHERE o.tenant_id=m.tenant_id) AS members,"
        "(SELECT count(*) FROM memberships o WHERE o.tenant_id=m.tenant_id AND o.role='owner') AS owners "
        "FROM memberships m WHERE m.account_id=%s FOR UPDATE OF m",
        (account_id,),
    ).fetchall()
    solo = [str(r["tenant_id"]) for r in rows if r["members"] == 1]
    orphaned = [
        str(r["tenant_id"]) for r in rows if r["members"] > 1 and r["role"] == "owner" and r["owners"] == 1
    ]
    return solo, orphaned


def erase_account(db: Connection, account_id: str) -> list[str]:
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (account_id,))
    solo, orphaned = owned_workspaces(db, account_id)
    if orphaned:
        raise HTTPException(409, "Make another member an owner of your shared workspaces before deleting")
    for tenant in solo:
        db.execute("DELETE FROM demo_sessions WHERE tenant_id=%s AND mode='merchant'", (tenant,))
    db.execute("DELETE FROM accounts WHERE id=%s", (account_id,))
    db.execute(
        "INSERT INTO erasure_log(id,account_id,tenant_ids) VALUES(%s,%s,%s::uuid[])",
        (str(uuid.uuid4()), account_id, solo),
    )
    return solo


def reapply(db: Connection, entries: list[dict[str, Any]]) -> dict[str, int]:
    """Delete anything a restore brought back that an earlier erasure had removed."""
    accounts_removed = tenants_removed = 0
    for entry in entries:
        account_id = str(uuid.UUID(str(entry["account_id"])))
        tenants = [str(uuid.UUID(str(t))) for t in entry.get("tenant_ids", [])]
        for tenant in tenants:
            tenants_removed += db.execute("DELETE FROM demo_sessions WHERE tenant_id=%s", (tenant,)).rowcount
        accounts_removed += db.execute("DELETE FROM accounts WHERE id=%s", (account_id,)).rowcount
        db.execute(
            "INSERT INTO erasure_log(id,account_id,tenant_ids) SELECT %s,%s,%s::uuid[] "
            "WHERE NOT EXISTS (SELECT 1 FROM erasure_log WHERE account_id=%s)",
            (str(uuid.UUID(str(entry["id"]))), account_id, tenants, account_id),
        )
    return {"accounts_removed": accounts_removed, "workspaces_removed": tenants_removed}


def install(app: FastAPI, settings: Settings) -> None:
    from .operations import authorized

    @app.get("/api/auth/account/export")
    def export_account(request: Request) -> Response:
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        with transaction(settings) as db:
            account = db.execute(
                "SELECT a.id,a.email,a.created_at,a.email_verified_at,"
                "(f.enabled_at IS NOT NULL) AS mfa_enabled FROM accounts a "
                "LEFT JOIN account_mfa f ON f.account_id=a.id WHERE a.id=%s",
                (identity["id"],),
            ).fetchone()
            memberships = db.execute(
                "SELECT m.tenant_id,t.name,m.role FROM memberships m JOIN demo_sessions t "
                "ON t.tenant_id=m.tenant_id WHERE m.account_id=%s ORDER BY m.tenant_id",
                (identity["id"],),
            ).fetchall()
            sessions = db.execute(
                "SELECT count(*) AS n FROM account_sessions WHERE account_id=%s", (identity["id"],)
            ).fetchone()
        owned = [str(row["tenant_id"]) for row in memberships if row["role"] == "owner"]
        workspaces = []
        for tenant in owned:
            with transaction(settings, tenant) as db:
                workspaces.append(workspace_export(db, tenant))
        document = {
            "account": account,
            "memberships": memberships,
            "active_sessions": sessions["n"] if sessions else 0,
            "owned_workspaces": workspaces,
            "shared_workspaces_note": "Content of workspaces you belong to but do not own is controlled by "
            "their owners; your membership and role are listed above.",
        }
        from fastapi.encoders import jsonable_encoder

        return Response(
            json.dumps(jsonable_encoder(document), indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="vericommerce-account-export.json"'},
        )

    @app.delete("/api/auth/account")
    def delete_account(body: DeleteAccount, request: Request, response: Response) -> dict[str, Any]:
        identity = accounts.account_identity(request)
        if identity is None:
            raise HTTPException(401, "Account required")
        if identity.get("mfa_enabled"):
            accounts.require_recent_mfa(
                identity, settings.model_copy(update={"mfa_required_privileged": True})
            )
        with transaction(settings) as db:
            rate_limit(
                db,
                accounts.hashed("delete:" + identity["id"]),
                "account-delete",
                settings.mfa_attempts_per_hour,
                hour=True,
            )
            row = db.execute("SELECT password_hash FROM accounts WHERE id=%s", (identity["id"],)).fetchone()
        if not accounts.password_valid(body.password, row["password_hash"] if row else None, settings):
            raise HTTPException(401, "Password is incorrect")
        with transaction(settings) as db:
            removed = erase_account(db, identity["id"])
        response.delete_cookie(
            settings.account_cookie_name,
            path="/api",
            secure=settings.cookie_secure,
            httponly=True,
            samesite="strict",
        )
        return {"deleted": True, "workspaces_deleted": len(removed)}

    @app.get("/api/ops/erasures", include_in_schema=False)
    def erasures(request: Request, after: str | None = Query(default=None, max_length=40)) -> dict[str, Any]:
        authorized(request, settings, "erasures")
        with transaction(settings) as db:
            rows = db.execute(
                "SELECT id,account_id,tenant_ids,erased_at FROM erasure_log "
                "WHERE %s::timestamptz IS NULL OR erased_at>%s::timestamptz ORDER BY erased_at LIMIT %s",
                (after, after, settings.erasure_page_size),
            ).fetchall()
        return {"erasures": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description="Reapply recorded erasures after a database restore")
    parser.add_argument("ledger", type=Path, help="Append-only JSON-lines erasure ledger")
    args = parser.parse_args()
    entries = [json.loads(line) for line in args.ledger.read_text().splitlines() if line.strip()]
    settings = get_settings()
    with transaction(settings) as db:
        print(json.dumps(reapply(db, entries)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
