"""Readiness and the token-protected operations status used by the external check.

Readiness stays HTTP 200 while the evidence store is usable, so serving continues
on the lexical path, but reports `degraded` when the configured dense model is not
loaded. The operations status adds only aggregate counts and ages: no tenant
identifiers, content or account data.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request

from .database import TENANT_TABLES, check_runtime_role, transaction
from .retrieval import RetrievalEngine
from .settings import Settings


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


def authorized(request: Request, config: Settings) -> None:
    expected = config.ops_token_sha256
    if expected is None or not expected.get_secret_value():
        raise HTTPException(404, "Not Found")
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    supplied = hashlib.sha256(token.encode()).hexdigest() if scheme.lower() == "bearer" and token else ""
    if not hmac.compare_digest(supplied, expected.get_secret_value()):
        raise HTTPException(401, "Operations token required", headers={"WWW-Authenticate": "Bearer"})


def install(app: FastAPI, config: Settings, engine: RetrievalEngine) -> None:
    @app.get("/api/ops/status", include_in_schema=False)
    def status(request: Request) -> dict[str, Any]:
        authorized(request, config)
        try:
            ready = readiness(config, engine)
        except HTTPException:
            ready = {"status": "unavailable"}
        jobs: dict[str, Any] | None = None
        heartbeat_age = backup_age = None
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
        }
