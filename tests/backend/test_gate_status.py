"""Resumption gate: degraded readiness and the token-protected operations status."""

from __future__ import annotations

import hashlib
import sys
import uuid
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from pydantic import SecretStr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402

TOKEN = "ops-test-" + "a" * 40


def app_client(settings: Any, **updates: Any) -> TestClient:
    from vericommerce_core.main import create_app

    return TestClient(create_app(settings.model_copy(update=updates)), base_url="https://testserver")


def test_status_is_hidden_without_a_configured_token(settings: Any) -> None:
    with app_client(settings, ops_token_sha256=None) as client:
        response = client.get("/api/ops/status", headers={"Authorization": "Bearer " + TOKEN})
    expect(response.status_code == 404, "unconfigured status endpoint does not exist")


def test_status_rejects_missing_and_wrong_tokens_without_detail(settings: Any) -> None:
    digest = SecretStr(hashlib.sha256(TOKEN.encode()).hexdigest())
    with app_client(settings, ops_token_sha256=digest) as client:
        missing = client.get("/api/ops/status")
        wrong = client.get("/api/ops/status", headers={"Authorization": "Bearer wrong-token"})
        basic = client.get("/api/ops/status", headers={"Authorization": "Basic " + TOKEN})
    for response in (missing, wrong, basic):
        expect(response.status_code == 401, "token required")
        expect("jobs" not in response.text and "release" not in response.text, "no data without token")


def test_status_reports_aggregates_heartbeat_and_backup_age(settings: Any) -> None:
    from vericommerce_core.database import transaction

    digest = SecretStr(hashlib.sha256(TOKEN.encode()).hexdigest())
    with transaction(settings) as db:
        db.execute(
            "INSERT INTO ops_heartbeats(component,seen_at) VALUES('worker',now()-interval '5 seconds') "
            "ON CONFLICT(component) DO UPDATE SET seen_at=EXCLUDED.seen_at"
        )
        db.execute(
            "INSERT INTO ops_backups(id,completed_at,archive_sha256,archive_bytes,kind) "
            "VALUES(%s,now()-interval '2 hours',%s,1024,'manual')",
            (str(uuid.uuid4()), "0" * 64),
        )
    with app_client(settings, ops_token_sha256=digest, release_id="gate-test") as client:
        client.headers["Origin"] = "https://testserver"
        client.post("/api/session", json={})
        client.post("/api/drafts", json={"product_id": "forma-one"})
        body = client.get("/api/ops/status", headers={"Authorization": "Bearer " + TOKEN}).json()
    expect(body["release"] == "gate-test", "release identity reported")
    expect(body["readiness"] == "ready", f"readiness {body['readiness']}")
    expect(body["jobs"]["queued"] >= 1, "queued jobs across workspaces are counted")
    expect(4 <= body["worker_heartbeat_age_seconds"] < 120, "heartbeat age measured")
    expect(7000 <= body["backup_age_seconds"] < 7400, "latest backup age measured")
    expect("tenant" not in str(body), "no tenant identifiers leave the status endpoint")


def test_readiness_is_degraded_but_serving_when_the_configured_model_is_absent(
    settings: Any, tmp_path: Path
) -> None:
    configured = {
        "embedding_enabled": True,
        "embedding_download_allowed": False,
        "embedding_model": "configured-test-model",
        "embedding_repository": "local/absent-model",
        "embedding_revision": "0" * 40,
        "embedding_model_file": "model.onnx",
        "embedding_cache_dir": tmp_path,
    }
    with app_client(settings, **configured) as client:
        degraded = client.get("/api/readyz")
        client.headers["Origin"] = "https://testserver"
        client.post("/api/session", json={})
        answer = client.post("/api/answers", json={"query": "battery life", "product_id": "forma-one"})
    expect(degraded.status_code == 200, "degraded readiness keeps serving")
    expect(degraded.json()["status"] == "degraded", f"status {degraded.json()['status']}")
    expect(degraded.json()["retrieval"]["status"] == "lexical_only", "lexical fallback reported")
    expect(answer.status_code == 200, "answers still served on the lexical path")
    with app_client(settings, embedding_enabled=False) as client:
        normal = client.get("/api/readyz").json()
    expect(normal["status"] == "ready", "no dense model configured is not degraded")
    expect(normal["assistant"] == "enabled", "assistant state reported")


BACKUP_TOKEN = "ops-backup-" + "b" * 40


def test_backup_record_requires_the_token_and_feeds_backup_age(settings: Any) -> None:
    digest = SecretStr(hashlib.sha256(TOKEN.encode()).hexdigest())
    backup_digest = SecretStr(hashlib.sha256(BACKUP_TOKEN.encode()).hexdigest())
    body = {"archive_sha256": "ab" * 32, "archive_bytes": 4096, "kind": "daily"}
    backup = {"Authorization": "Bearer " + BACKUP_TOKEN}
    tokens = {"ops_token_sha256": digest, "ops_backup_token_sha256": backup_digest}
    with app_client(settings, **tokens) as client:
        client.headers["Origin"] = "https://testserver"
        denied = client.post("/api/ops/backups", json=body)
        status_headers = {"Authorization": "Bearer " + TOKEN}
        status_token = client.post("/api/ops/backups", json=body, headers=status_headers)
        malformed = {**body, "archive_sha256": "not-a-digest"}
        invalid = client.post("/api/ops/backups", json=malformed, headers=backup)
        extra = client.post("/api/ops/backups", json={**body, "path": "/x"}, headers=backup)
        recorded = client.post("/api/ops/backups", json=body, headers=backup)
        cross = client.get("/api/ops/status", headers=backup)
        status = client.get("/api/ops/status", headers={"Authorization": "Bearer " + TOKEN}).json()
    expect(denied.status_code == 401, "recording needs the operations token")
    expect(status_token.status_code == 401, "the status token cannot record backups")
    expect(cross.status_code == 401, "the backup token cannot read status")
    expect(invalid.status_code == 422 and extra.status_code == 422, "only a digest, size and kind accepted")
    expect(recorded.status_code == 201, "verified archive recorded")
    expect(status["backup_age_seconds"] < 60, "fresh record resets backup age")
