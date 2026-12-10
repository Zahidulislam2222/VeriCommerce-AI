"""Resumption gate: correlation logs, transaction timeouts, constraints and duplicate-safe writes."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402


def test_request_id_is_returned_and_unsafe_supplied_ids_are_replaced(client: Any) -> None:
    generated = client.get("/api/healthz")
    expect(len(generated.headers["x-request-id"]) == 32, "generated id is a 32-char hex token")
    supplied = client.get("/api/healthz", headers={"X-Request-ID": "trace-abc-12345678"})
    expect(supplied.headers["x-request-id"] == "trace-abc-12345678", "well-formed id is echoed")
    hostile = client.get("/api/healthz", headers={"X-Request-ID": "bad id;" + "z" * 80})
    expect(len(hostile.headers["x-request-id"]) == 32, "malformed id is replaced")
    expect("bad" not in hostile.headers["x-request-id"], "malformed id is not echoed")


def test_access_log_is_json_with_route_template_and_no_query_or_body(
    client: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    secret_question = "PRIVATE-QUESTION-" + uuid.uuid4().hex
    client.post("/api/answers?token=leak-me", json={"query": secret_question})
    client.get("/api/jobs/" + str(uuid.uuid4()))
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    access = [line for line in lines if line["event"] == "http.request"]
    routes = {entry["route"] for entry in access}
    expect(routes >= {"/api/answers", "/api/jobs/{job_id}"}, f"route templates logged: {routes}")
    for entry in access:
        missing = {"ts", "level", "release", "request_id", "method", "status", "duration_ms"} - entry.keys()
        expect(not missing, f"access line lacks {missing}")
    raw = json.dumps(lines)
    expect(secret_question not in raw, "question text never logged")
    expect("leak-me" not in raw, "query string never logged")


def test_transactions_carry_lock_and_idle_timeouts(settings: Any) -> None:
    from vericommerce_core.database import transaction

    with transaction(settings) as db:
        row = db.execute(
            "SELECT current_setting('lock_timeout') AS lock,"
            "current_setting('idle_in_transaction_session_timeout') AS idle"
        ).fetchone()
    expect(row["lock"] == "5s", f"lock_timeout applied, got {row['lock']}")
    expect(row["idle"] == "1min", f"idle-in-transaction timeout applied, got {row['idle']}")


def test_unknown_status_values_are_rejected_by_the_database(settings: Any) -> None:
    from vericommerce_core.database import transaction

    with transaction(settings) as db:
        tenant = db.execute(
            "INSERT INTO demo_sessions(tenant_id,token_hash,expires_at) "
            "VALUES(%s,%s,now()+interval '1 hour') RETURNING tenant_id",
            (str(uuid.uuid4()), uuid.uuid4().hex),
        ).fetchone()["tenant_id"]
    with pytest.raises(psycopg.errors.CheckViolation), transaction(settings, str(tenant)) as db:
        db.execute(
            "INSERT INTO shopify_syncs(tenant_id,id,status) VALUES(%s,%s,'maybe')", (tenant, uuid.uuid4())
        )


def job_count(settings: Any, tenant: str) -> int:
    from vericommerce_core.database import transaction

    with transaction(settings, tenant) as db:
        return int(db.execute("SELECT count(*) AS n FROM jobs WHERE tenant_id=%s", (tenant,)).fetchone()["n"])


def test_idempotent_draft_creation_replays_and_rejects_reuse(client: Any, settings: Any) -> None:
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    first = client.post("/api/drafts", json={"product_id": "forma-one"}, headers=headers)
    tenant = first.headers["x-workspace-id"]
    before = job_count(settings, tenant)
    second = client.post("/api/drafts", json={"product_id": "forma-one"}, headers=headers)
    expect(first.status_code == second.status_code == 202, "both accepted")
    expect(first.json() == second.json(), "replay returns the identical response")
    expect(job_count(settings, tenant) == before, "replay created no second job")
    conflict = client.post("/api/drafts", json={"product_id": "arc-light"}, headers=headers)
    expect(conflict.status_code == 422, "same key with a different body is rejected")
    expect(job_count(settings, tenant) == before, "rejected reuse created no job")
    short = client.post("/api/drafts", json={"product_id": "forma-one"}, headers={"Idempotency-Key": "short"})
    expect(short.status_code == 422, "malformed key rejected")
    without = client.post("/api/drafts", json={"product_id": "forma-one"})
    expect(without.status_code == 202, "keyless write still works")
    expect(without.json()["job"]["id"] != first.json()["job"]["id"], "keyless write is a new job")


def test_idempotency_keys_are_tenant_isolated(client: Any, settings: Any) -> None:
    from fastapi.testclient import TestClient
    from vericommerce_core.main import create_app

    key = str(uuid.uuid4())
    mine = client.post("/api/drafts", json={"product_id": "forma-one"}, headers={"Idempotency-Key": key})
    with TestClient(
        create_app(settings), base_url="https://testserver", headers={"Origin": "https://testserver"}
    ) as other:
        expect(other.post("/api/session", json={}).status_code == 200, "second workspace created")
        theirs = other.post("/api/drafts", json={"product_id": "forma-one"}, headers={"Idempotency-Key": key})
    expect(theirs.status_code == 202, "same key accepted in another workspace")
    expect(theirs.json()["job"]["id"] != mine.json()["job"]["id"], "no cross-workspace replay")
