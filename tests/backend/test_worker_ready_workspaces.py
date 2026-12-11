"""Migration 009: the worker visits only workspaces with work, however many idle ones exist."""

from __future__ import annotations

import hashlib
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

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


def test_an_abandoned_publication_makes_its_workspace_ready_and_one_pass_settles_it(
    client: Any, settings: Any
) -> None:
    """The third readiness clause: a store change whose job failed without recording an outcome."""
    from vericommerce_core import jobs
    from vericommerce_core.database import transaction

    for _ in range(100):
        if not jobs.process_one(settings):
            break
    tenant = client.get("/api/session").json()["tenant_id"]
    created = client.post("/api/drafts", json={"product_id": "forma-one"}).json()["job"]["id"]
    jobs.process_one(settings)
    draft_id = client.get(f"/api/jobs/{created}").json()["job"]["result"]["draft_id"]
    job_id, publication_id = str(uuid.uuid4()), str(uuid.uuid4())
    admin = settings.migration_database_url.get_secret_value()
    with psycopg.connect(admin, autocommit=True) as db:
        # Fixture rows written directly: only the settle path is under test here.
        db.execute(
            "INSERT INTO jobs(id,tenant_id,kind,status,payload,attempts) "
            "VALUES(%s,%s,'publish','failed',%s,3)",
            (job_id, tenant, Jsonb({"publication_id": publication_id})),
        )
        db.execute(
            "INSERT INTO publications(tenant_id,id,draft_id,product_id,shop,remote_id,field,before_value,"
            "target_value,draft_sha256,source_fingerprint,actor,binding,expires_at,status,job_id) "
            "VALUES(%s,%s,%s,'forma-one','settle-fixture.myshopify.com','gid://shopify/Product/1',"
            "'description','<p>before</p>','<p>after</p>',%s,'fixture',%s,%s,now()+interval '1 hour',"
            "'sending',%s)",
            (tenant, publication_id, draft_id, "0" * 64, str(uuid.uuid4()), "0" * 64, job_id),
        )

    def ready() -> bool:
        with transaction(settings) as db:
            rows = db.execute(
                "SELECT tenant_id FROM worker_ready_tenants(%s,%s)", (1000, settings.worker_max_attempts)
            ).fetchall()
        return tenant in {str(row["tenant_id"]) for row in rows}

    try:
        expect(ready(), "a publication left in flight by a failed job makes its workspace ready")
        expect(jobs.process_one(settings) is False, "the pass settles it; there is no job to run")
        with transaction(settings, tenant) as db:
            row = db.execute(
                "SELECT status,error FROM publications WHERE id=%s", (publication_id,)
            ).fetchone()
        expect(row["status"] == "failed" and "nothing was sent" in row["error"], str(row))
        expect(not ready(), "once settled, the workspace is no longer ready")
    finally:
        with psycopg.connect(admin, autocommit=True) as db:
            db.execute("DELETE FROM publications WHERE id=%s", (publication_id,))
            db.execute("DELETE FROM jobs WHERE id=%s", (job_id,))


def test_the_function_is_closed_to_public_and_checks_its_owner(settings: Any) -> None:
    admin = settings.migration_database_url.get_secret_value()
    with psycopg.connect(admin, autocommit=True) as db:
        row = db.execute(
            "SELECT has_function_privilege('public','worker_ready_tenants(integer,integer)','EXECUTE'),"
            "p.prosecdef AS definer,p.proconfig AS config,"
            "(SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE oid=p.proowner) AS owner_sees_all "
            "FROM pg_proc p WHERE p.proname='worker_ready_tenants'"
        ).fetchone()
    expect(row[0] is False, "PUBLIC cannot execute the function")
    expect(
        row[1] is True and any("search_path=public" in item for item in row[2]), "definer with a fixed path"
    )
    expect(row[3] is True, "its owner can see every workspace (the function refuses to run otherwise)")
    # Hand the function to an owner without row-security bypass, inside a transaction that is rolled
    # back: it must refuse instead of returning an empty (RLS-filtered) "no work" answer.
    with psycopg.connect(admin) as db:
        try:
            db.execute("CREATE ROLE vc_worker_probe_owner NOLOGIN NOSUPERUSER NOBYPASSRLS")
            db.execute("ALTER FUNCTION worker_ready_tenants(integer,integer) OWNER TO vc_worker_probe_owner")
            refused = False
            try:
                db.execute("SAVEPOINT probe")
                db.execute("SELECT * FROM worker_ready_tenants(1, 1)")
            except psycopg.errors.RaiseException as exc:
                refused = "must bypass row security" in str(exc)
                db.execute("ROLLBACK TO SAVEPOINT probe")
            expect(refused, "an owner that cannot see every workspace is refused")
        finally:
            db.rollback()
