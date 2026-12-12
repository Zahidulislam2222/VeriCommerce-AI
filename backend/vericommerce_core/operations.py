"""Readiness and the token-protected operations status used by the external check.

Readiness stays HTTP 200 while the evidence store is usable, so serving continues
on the lexical path, but reports `degraded` when the configured dense model is not
loaded. The operations status adds only aggregate counts and ages: no tenant
identifiers, content or account data.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from . import verifier
from .database import TENANT_TABLES, check_runtime_role, transaction
from .observability import log
from .retrieval import RetrievalEngine
from .settings import Settings


class BackupRecord(BaseModel):
    """A verified off-server archive: digest and size only, never content or location."""

    model_config = ConfigDict(extra="forbid")
    archive_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    archive_bytes: int = Field(gt=0, le=1 << 40)
    kind: Literal["daily", "weekly", "manual"]


class PublishingSwitch(BaseModel):
    """The publishing kill switch: paused stops every store write before it is sent."""

    model_config = ConfigDict(extra="forbid")
    paused: bool


def publishing_paused(db: Any) -> bool:
    row = db.execute("SELECT enabled FROM ops_flags WHERE name='publishing_paused'").fetchone()
    # A missing flag row fails closed: no write without an explicit, recorded "not paused".
    return True if row is None else bool(row["enabled"])


def readiness(config: Settings, engine: RetrievalEngine) -> dict[str, Any]:
    try:
        with transaction(config) as db:
            check_runtime_role(db)
            db.execute("SELECT 1 FROM demo_sessions LIMIT 1")
            protected = db.execute(
                "SELECT count(*) AS n FROM pg_class WHERE relname=ANY(%s) "
                "AND relnamespace='public'::regnamespace AND relrowsecurity AND relforcerowsecurity",
                (list(TENANT_TABLES),),
            ).fetchone()
            if protected is None or protected["n"] != len(TENANT_TABLES):
                raise RuntimeError("Tenant RLS policy readiness failed")
    except Exception as exc:
        raise HTTPException(503, "Database readiness failed: " + type(exc).__name__) from None
    retrieval = engine.status()
    degraded = config.embedding_enabled and engine.model is None
    return {
        "status": "degraded" if degraded else "ready",
        "demo": True,
        "database": "postgresql_rls",
        "retrieval": retrieval,
        "assistant": "enabled" if config.assistant_enabled else "disabled",
    }


OPS_PURPOSES = {
    "status": "ops_token_sha256",
    "backups": "ops_backup_token_sha256",
    "erasures": "ops_erasure_token_sha256",
    "publishing": "ops_publishing_token_sha256",
}


def authorized(request: Request, config: Settings, purpose: str) -> None:
    """Each operations purpose accepts only its own token, so a leaked status token cannot record backups."""
    expected = getattr(config, OPS_PURPOSES[purpose])
    if expected is None or not expected.get_secret_value():
        raise HTTPException(404, "Not Found")
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    supplied = hashlib.sha256(token.encode()).hexdigest() if scheme.lower() == "bearer" and token else ""
    if not hmac.compare_digest(supplied, expected.get_secret_value()):
        raise HTTPException(401, "Operations token required", headers={"WWW-Authenticate": "Bearer"})


def install(app: FastAPI, config: Settings, engine: RetrievalEngine) -> None:
    @app.post("/api/ops/backups", status_code=201, include_in_schema=False)
    def record_backup(body: BackupRecord, request: Request) -> dict[str, Any]:
        authorized(request, config, "backups")
        identity = str(uuid.uuid4())
        with transaction(config) as db:
            db.execute(
                "INSERT INTO ops_backups(id,completed_at,archive_sha256,archive_bytes,kind) "
                "VALUES(%s,now(),%s,%s,%s)",
                (identity, body.archive_sha256, body.archive_bytes, body.kind),
            )
        return {"recorded": True, "id": identity}

    @app.post("/api/ops/publishing", include_in_schema=False)
    def switch_publishing(body: PublishingSwitch, request: Request) -> dict[str, Any]:
        authorized(request, config, "publishing")
        with transaction(config) as db:
            db.execute(
                "UPDATE ops_flags SET enabled=%s,changed_at=now() WHERE name='publishing_paused'",
                (body.paused,),
            )
        log(logging.WARNING, "ops.publishing_switch", paused=body.paused)
        return {"publishing_paused": body.paused}

    @app.get("/api/ops/status", include_in_schema=False)
    def status(request: Request) -> dict[str, Any]:
        authorized(request, config, "status")
        try:
            ready = readiness(config, engine)
        except HTTPException:
            ready = {"status": "unavailable"}
        jobs: dict[str, Any] | None = None
        heartbeat_age = backup_age = None
        paused: bool | None = None
        checks: dict[str, Any] | None = None
        try:
            with transaction(config) as db:
                row = db.execute("SELECT * FROM ops_job_summary()").fetchone()
                jobs = dict(row) if row else None
                beat = db.execute(
                    "SELECT extract(epoch FROM now()-seen_at) AS age FROM ops_heartbeats "
                    "WHERE component='worker'"
                ).fetchone()
                heartbeat_age = float(beat["age"]) if beat else None
                backup = db.execute(
                    "SELECT extract(epoch FROM now()-max(completed_at)) AS age FROM ops_backups"
                ).fetchone()
                backup_age = float(backup["age"]) if backup and backup["age"] is not None else None
                paused = publishing_paused(db)
                checks = verifier.usage(db)
        except Exception:
            jobs = None
        return {
            "checked_at": datetime.now(UTC).isoformat(),
            "release": config.release_id,
            "version": config.api_version,
            "readiness": ready["status"],
            "retrieval": ready.get("retrieval", {}).get("status"),
            "assistant": ready.get("assistant"),
            "jobs": jobs,
            "worker_heartbeat_age_seconds": heartbeat_age,
            "backup_age_seconds": backup_age,
            "publishing": {"enabled": config.publishing_enabled, "paused": paused},
            "answer_check": {
                "enabled": config.verifier_enabled,
                "daily_cap": config.verifier_daily_cap,
                "usage": checks,
            },
        }
