"""Migration 009: the worker visits only workspaces with work, however many idle ones exist."""

from __future__ import annotations

import hashlib
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402


def add_idle_workspaces(settings: Any, count: int) -> None:
    """Registry rows only (no data), older than any real workspace so they would be visited first."""
    with psycopg.connect(settings.migration_database_url.get_secret_value(), autocommit=True) as db:
        with db.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO demo_sessions(tenant_id,token_hash,created_at,expires_at,name) "
                "VALUES(%s,%s,now()-interval '1 hour',now()+interval '1 day','idle-filler')",
                [(str(uuid.uuid4()), hashlib.sha256(uuid.uuid4().bytes).hexdigest()) for _ in range(count)],
            )


def remove_idle_workspaces(settings: Any) -> None:
    with psycopg.connect(settings.migration_database_url.get_secret_value(), autocommit=True) as db:
        db.execute("DELETE FROM demo_sessions WHERE name='idle-filler'")


def test_a_job_is_picked_up_in_one_pass_among_many_idle_workspaces(client: Any, settings: Any) -> None:
    from vericommerce_core import jobs

    for _ in range(100):  # finish work other tests left queued
        if not jobs.process_one(settings):
            break
    add_idle_workspaces(settings, settings.worker_tenant_batch * 2 + 5)
    try:
        identity = client.post("/api/drafts", json={"product_id": "forma-one"}).json()["job"]["id"]
        expect(jobs.process_one(settings) is True, "the first pass finds the one workspace with work")
        status = client.get(f"/api/jobs/{identity}").json()["job"]["status"]
        expect(status == "succeeded", "and completes its job")
        expect(jobs.process_one(settings) is False, "no work left: idle workspaces are not visited")
    finally:
        remove_idle_workspaces(settings)  # they would otherwise use up the workspace quota


def test_ready_function_returns_only_workspace_ids_and_needs_its_grant(client: Any, settings: Any) -> None:
    from vericommerce_core import jobs
    from vericommerce_core.database import transaction

    for _ in range(100):
        if not jobs.process_one(settings):
            break
    tenant = client.get("/api/session").json()["tenant_id"]
    client.post("/api/drafts", json={"product_id": "forma-one"})
    with transaction(settings) as db:
        rows = db.execute(
            "SELECT * FROM worker_ready_tenants(%s,%s)", (10, settings.worker_max_attempts)
        ).fetchall()
        expect([set(row) for row in rows] == [{"tenant_id"}], "only the workspace id leaves the function")
        expect(str(rows[0]["tenant_id"]) == tenant, "the workspace with the queued job")
        # The runtime role still cannot read another workspace's jobs directly.
        expect(
            db.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"] == 0, "row security still applies"
        )
    jobs.process_one(settings)


def test_exhausted_and_future_jobs_are_not_ready(client: Any, settings: Any) -> None:
    from vericommerce_core import jobs
    from vericommerce_core.database import transaction

    for _ in range(100):
        if not jobs.process_one(settings):
            break
    tenant = client.get("/api/session").json()["tenant_id"]
    identity = client.post("/api/drafts", json={"product_id": "forma-one"}).json()["job"]["id"]

    def ready() -> bool:
        with transaction(settings) as db:
            rows = db.execute(
                "SELECT tenant_id FROM worker_ready_tenants(%s,%s)", (1000, settings.worker_max_attempts)
            ).fetchall()
        return tenant in {str(row["tenant_id"]) for row in rows}

    expect(ready(), "a queued, available job makes its workspace ready")
    with transaction(settings, tenant) as db:
        db.execute("UPDATE jobs SET available_at=now()+interval '1 hour' WHERE id=%s", (identity,))
    expect(not ready(), "a job scheduled for later does not")
    with transaction(settings, tenant) as db:
        db.execute(
            "UPDATE jobs SET status='running',available_at=now(),attempts=%s,"
            "lease_until=now()-interval '1 second' WHERE id=%s",
            (settings.worker_max_attempts, identity),
        )
    expect(ready(), "an expired lease is ready, so the worker can reclaim or sweep it")
    expect(jobs.process_one(settings) is False, "no attempts left: swept, nothing to run")
    with transaction(settings, tenant) as db:
        row = db.execute("SELECT status,error FROM jobs WHERE id=%s", (identity,)).fetchone()
    expect(row["status"] == "failed" and "Retry budget" in row["error"], str(row))
    expect(not ready(), "a failed job with nothing to settle is not ready")
