"""Real API tests for constrained context, graph provenance and frozen evaluations."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient


def tenant(client: Any) -> str:
    return str(client.get("/api/session").json()["tenant_id"])


def test_context_constraints_budget_and_unavailable_methods(client: Any) -> None:
    products = client.get("/api/products").json()["products"]
    product = products[0]
    selected = client.post(
        "/api/context",
        json={
            "query": "battery life",
            "product_id": product["id"],
            "method": "keyword",
            "budget_chars": 100,
        },
    )
    assert selected.status_code == 200, selected.text
    response = selected.json()
    assert response["available"] and response["context"]["used_chars"] <= 100
    assert all(c["product_id"] == product["id"] for c in response["results"])
    denied = client.post(
        "/api/context",
        json={
            "query": "battery",
            "product_id": product["id"],
            "sku": "impossible-sku",
            "method": "keyword",
        },
    ).json()
    assert not denied["results"] and not denied["context"]["eligible_products"]
    unavailable = client.post("/api/context", json={"query": "battery", "method": "dense"}).json()
    assert unavailable["available"] is False and unavailable["method"] == "dense"


def test_source_delete_changes_snapshot_and_excludes_evidence(client: Any) -> None:
    original = client.post("/api/snapshot", json={}).json()["snapshot"]
    source_id = client.get("/api/sources").json()["sources"][0]["id"]
    response = client.delete("/api/sources/" + source_id, headers={"Content-Type": "application/json"})
    assert response.status_code == 200, response.text
    after = client.post("/api/snapshot", json={}).json()["snapshot"]
    assert after["hash"] != original["hash"]
    assert all(c["source_id"] != source_id for c in after["passages"])
    assert source_id not in {
        r["source_id"]
        for r in client.post(
            "/api/context",
            json={"query": "battery sound material", "method": "keyword"},
        ).json()["results"]
    }


def test_unit_normalized_conflicts_and_critical_claim_rejection(client: Any, settings: Any) -> None:
    from vericommerce_core.database import transaction
    from vericommerce_core.jobs import create_draft
    from vericommerce_core.models import CatalogInput
    from vericommerce_core.repository import ingest

    identity = tenant(client)
    catalog = json.loads(settings.seed_path.read_text())
    product = catalog["products"][0]
    source = catalog["sources"][0]
    body = {
        "products": [
            {
                **product,
                "claims": [
                    {
                        "label": "length",
                        "value": "10 cm",
                        "sourceId": source["id"],
                        "passage": "Length 10 cm",
                        "page": "1",
                    },
                    {
                        "label": "length",
                        "value": "100 mm",
                        "sourceId": source["id"],
                        "passage": "Length 100 mm",
                        "page": "2",
                    },
                ],
            }
        ],
        "sources": [source],
    }
    with transaction(settings, identity) as db:
        ingest(db, identity, CatalogInput.model_validate(body), settings)
    assert not client.get("/api/intelligence/" + product["id"]).json()["contradictions"]
    changed = copy.deepcopy(body)
    changed["products"][0]["claims"][1]["value"] = "101 mm"
    changed["products"][0]["claims"][1]["passage"] = "Length 101 mm"
    with transaction(settings, identity) as db:
        ingest(db, identity, CatalogInput.model_validate(changed), settings)
    assert client.get("/api/intelligence/" + product["id"]).json()["contradictions"]
    import pytest

    with transaction(settings, identity) as db, pytest.raises(ValueError):
        create_draft(db, identity, product["id"], settings)
    changed["products"][0]["claims"] = [
        {
            "label": "safety",
            "value": "guaranteed safe",
            "sourceId": source["id"],
            "passage": "guaranteed safe",
            "page": "1",
        }
    ]
    with transaction(settings, identity) as db:
        ingest(db, identity, CatalogInput.model_validate(changed), settings)
    result = client.get("/api/intelligence/" + product["id"]).json()
    assert result["blocked_claims"] and not result["json_ld"]["available"]


def test_structured_data_all_fields_have_current_provenance(client: Any, settings: Any) -> None:
    from vericommerce_core.benchmark import dataset
    from vericommerce_core.database import transaction
    from vericommerce_core.models import CatalogInput
    from vericommerce_core.repository import ingest

    corpus = dataset(settings)
    catalog = {
        "products": [corpus["catalog"]["products"][0]],
        "sources": [corpus["catalog"]["sources"][0]],
    }
    with transaction(settings, tenant(client)) as db:
        ingest(db, tenant(client), CatalogInput.model_validate(catalog), settings)
    result = client.get("/api/intelligence/atlas-1").json()["json_ld"]
    assert result["available"], result
    assert result["document"]["offers"]["price"] == "49.00"
    assert result["document"]["offers"]["priceCurrency"] == "USD"
    assert result["document"]["offers"]["availability"].endswith("/InStock")
    assert set(result["provenance"]) == {
        "name",
        "sku",
        "price",
        "currency",
        "availability",
    }
    catalog["products"][0]["sku"] = "visible-mismatch"
    with transaction(settings, tenant(client)) as db:
        ingest(db, tenant(client), CatalogInput.model_validate(catalog), settings)
    assert not client.get("/api/intelligence/atlas-1").json()["json_ld"]["available"]


def test_relations_are_current_candidates_and_impact_finds_dependents(client: Any, settings: Any) -> None:
    from vericommerce_core.database import transaction
    from vericommerce_core.jobs import create_draft

    source = client.get("/api/sources").json()["sources"][0]
    version = client.get("/api/sources/" + source["id"] + "/versions").json()["versions"][0]
    product = version["passages"][0]["product_id"]
    candidate = client.post(
        "/api/relations",
        json={
            "subject_id": product,
            "predicate": "documented_by",
            "object_id": source["id"],
            "revision_id": version["revision_id"],
        },
    )
    assert candidate.status_code == 200, candidate.text
    assert candidate.json()["relation"]["status"] == "candidate"
    with transaction(settings, tenant(client)) as db:
        draft = create_draft(db, tenant(client), product, settings)
    impact = client.get("/api/sources/" + source["id"] + "/impact").json()
    assert draft["draft_id"] in {d["id"] for d in impact["drafts"]}
    client.delete("/api/sources/" + source["id"], headers={"Content-Type": "application/json"})
    assert client.get("/api/intelligence/" + product).json()["relations"][0]["status"] == "stale"


def test_new_phase_endpoints_preserve_two_tenant_isolation(client: Any, settings: Any) -> None:
    from vericommerce_core.main import create_app

    source = client.get("/api/sources").json()["sources"][0]
    revision_id = source["revision_id"]
    with TestClient(
        create_app(settings),
        base_url="https://testserver",
        headers={"Origin": "https://testserver"},
    ) as other:
        assert other.post("/api/session", json={}).status_code == 200
        versions = other.get("/api/sources/" + source["id"] + "/versions").json()["versions"]
        assert revision_id not in {v["revision_id"] for v in versions}
        product_id = client.get("/api/products").json()["products"][0]["id"]
        result = other.post(
            "/api/relations",
            json={
                "subject_id": product_id,
                "predicate": "documented_by",
                "object_id": source["id"],
                "revision_id": revision_id,
            },
        )
        assert result.status_code == 409
        assert (
            client.post("/api/snapshot", json={}).json()["snapshot"]["hash"]
            != other.post("/api/snapshot", json={}).json()["snapshot"]["hash"]
        )


def test_frozen_corpus_size_split_hash_and_human_gate(client: Any, settings: Any) -> None:
    from vericommerce_core.benchmark import dataset
    from vericommerce_core.repository import digest

    corpus = dataset(settings)
    assert len(corpus["products"]) == 30 and len(corpus["images"]) == 120 and len(corpus["questions"]) == 200
    assert len([q for q in corpus["questions"] if q["split"] == "test"]) >= 50
    family_splits: dict[str, set[str]] = {}
    for product in corpus["products"]:
        family_splits.setdefault(product["family"], set()).add(product["split"])
    assert all(len(splits) == 1 for splits in family_splits.values())
    import hashlib

    root = Path(__file__).resolve().parents[2]
    for asset in corpus["images"]:
        assert (
            hashlib.sha256((root / "public" / asset["path"].lstrip("/")).read_bytes()).hexdigest()
            == asset["sha256"]
        )
    frozen = dict(corpus)
    expected = frozen.pop("hash")
    assert digest(frozen) == expected
    reviewed = client.get("/api/benchmark-dataset").json()
    assert reviewed["human_review_status"] == "pending"
    assert reviewed["review_status"] in {"pending", "agent_reviewed"}
    rejected = client.post(
        "/api/benchmark-reviews",
        json={
            "dataset_hash": expected,
            "question_ids": [corpus["questions"][0]["id"]],
            "image_ids": [],
            "decision": "approved",
            "notes": "",
        },
    )
    assert rejected.status_code == 401


def test_benchmark_measures_actual_keyword_and_marks_dense_unavailable(
    client: Any,
) -> None:
    response = client.post("/api/benchmarks", json={})
    assert response.status_code == 200, response.text
    result = response.json()["benchmark"]
    assert result["human_review_status"] == "pending" and result["split"] == "test"
    assert result["review_status"] in {"pending", "agent_reviewed"}
    keyword = next(r for r in result["results"] if r["method"] == "keyword")
    assert keyword["available"] and keyword["recall_at_10"] >= 0.85
    assert 0 <= keyword["ndcg_at_10"] <= 1 and keyword["latency_ms_p95"] >= 0
    assert all(
        not r["available"] and r["recall_at_10"] is None
        for r in result["results"]
        if r["method"] != "keyword"
    )
    assert client.get("/api/benchmarks").json()["benchmarks"][0]["id"] == result["id"]


def test_context_reports_a_busy_model_instead_of_waiting(settings: Any) -> None:
    """A dense context request stops at the configured deadline when another request holds the model,
    and the vectors it does compute are stored for later requests."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    import psycopg
    from fastapi.testclient import TestClient
    from vericommerce_core.main import create_app

    class StubModel:
        def __init__(self) -> None:
            self.embedded = 0

        def embed(self, texts: list[str], batch_size: int = 0) -> Any:
            self.embedded += len(texts)
            return [np.array([1.0, 0.0], dtype=np.float32) for _ in texts]

        def query_embed(self, query: str) -> Any:
            return iter([np.array([1.0, 0.0], dtype=np.float32)])

    configured = settings.model_copy(update={"embedding_query_timeout_seconds": 0.5})
    with TestClient(
        create_app(configured), base_url="https://testserver", headers={"Origin": "https://testserver"}
    ) as client:
        tenant = client.post("/api/session", json={}).json()["tenant_id"]
        engine = client.app.state.engine  # type: ignore[attr-defined]
        stub = StubModel()
        engine.model = stub
        try:
            free = client.post("/api/context", json={"query": "battery life", "method": "dense"}).json()
            assert free["available"] is True and free["context"]["selected"], free
            first_pass = stub.embedded
            again = client.post("/api/context", json={"query": "battery life", "method": "dense"}).json()
            assert again["available"] is True and stub.embedded == first_pass, "stored vectors are reused"
            engine.lock.acquire()  # another request is using the model
            try:
                with ThreadPoolExecutor(1) as pool:  # a regression fails on the timeout instead of hanging
                    started = time.monotonic()
                    future = pool.submit(
                        client.post, "/api/context", json={"query": "battery life", "method": "hybrid"}
                    )
                    busy = future.result(timeout=10).json()
                    waited = time.monotonic() - started
                keyword = client.post(
                    "/api/context", json={"query": "battery life", "method": "keyword"}
                ).json()
            finally:
                engine.lock.release()
        finally:
            engine.model = None
    admin = settings.migration_database_url.get_secret_value()
    with psycopg.connect(admin) as db:
        stored = db.execute(
            "SELECT count(*) FROM passages WHERE tenant_id=%s AND embedding IS NOT NULL", (tenant,)
        ).fetchone()[0]
    assert first_pass > 0 and stored == first_pass, (first_pass, stored)
    assert (
        busy["available"] is False and busy["reason"] == "deadline" and busy["context"]["selected"] == []
    ), busy
    assert waited < 5, f"bounded wait, took {waited:.1f}s"
    assert keyword["available"] is True and keyword["context"]["selected"], "keyword needs no model"


def test_storing_a_vector_never_waits_for_a_locked_passage_row(settings: Any) -> None:
    """While a request holds the shared model it must not queue behind another transaction's row lock:
    the locked passage is skipped and a later request stores its vector."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    import psycopg
    from fastapi.testclient import TestClient
    from vericommerce_core.main import create_app

    class StubModel:
        def __init__(self) -> None:
            self.embedded = 0

        def embed(self, texts: list[str], batch_size: int = 0) -> Any:
            self.embedded += len(texts)
            return [np.array([1.0, 0.0], dtype=np.float32) for _ in texts]

        def query_embed(self, query: str) -> Any:
            return iter([np.array([1.0, 0.0], dtype=np.float32)])

    body = {"query": "battery life", "method": "dense"}
    admin = settings.migration_database_url.get_secret_value()
    with TestClient(
        create_app(settings), base_url="https://testserver", headers={"Origin": "https://testserver"}
    ) as client:
        tenant = client.post("/api/session", json={}).json()["tenant_id"]
        engine = client.app.state.engine  # type: ignore[attr-defined]
        stub = StubModel()
        engine.model = stub
        try:
            assert client.post("/api/context", json=body).json()["available"] is True
            with psycopg.connect(admin, autocommit=True) as db:
                stored = "SELECT count(*) FROM passages WHERE tenant_id=%s AND embedding IS NOT NULL"
                total = db.execute(stored, (tenant,)).fetchone()[0]
                # Two passages lose their vectors; another transaction then holds one of the rows.
                cleared = [
                    row[0]
                    for row in db.execute(
                        "UPDATE passages SET embedding=NULL,embedding_revision=NULL WHERE tenant_id=%s "
                        "AND id IN (SELECT id FROM passages WHERE tenant_id=%s AND embedding IS NOT NULL "
                        "ORDER BY id LIMIT 2) RETURNING id",
                        (tenant, tenant),
                    ).fetchall()
                ]
                assert len(cleared) == 2 and total >= 2, (cleared, total)
                before = stub.embedded
                with psycopg.connect(admin) as holder:
                    holder.execute(
                        "SELECT id FROM passages WHERE tenant_id=%s AND id=%s FOR UPDATE",
                        (tenant, cleared[0]),
                    )
                    with ThreadPoolExecutor(1) as pool:  # a regression waits for the row, then fails
                        started = time.monotonic()
                        blocked = pool.submit(client.post, "/api/context", json=body).result(timeout=20)
                        waited = time.monotonic() - started
                    during = db.execute(stored, (tenant,)).fetchone()[0]
                    holder.rollback()
                assert blocked.status_code == 200 and blocked.json()["available"] is True, blocked.text
                assert waited < 3, f"no lock wait, took {waited:.1f}s"
                assert stub.embedded == before + 2, "both missing vectors were computed for this answer"
                assert during == total - 1, "the free row was stored; the locked row was skipped"
                assert client.post("/api/context", json=body).json()["available"] is True
                assert stub.embedded == before + 3, "only the skipped passage is embedded again"
                assert db.execute(stored, (tenant,)).fetchone()[0] == total
        finally:
            engine.model = None


def test_benchmark_reports_a_busy_model_per_method_instead_of_waiting(settings: Any) -> None:
    """Review finding: POST /api/benchmarks waited for the shared model with no deadline."""
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    from fastapi.testclient import TestClient
    from vericommerce_core.main import create_app

    class StubModel:
        def embed(self, texts: list[str], batch_size: int = 0) -> Any:
            return [np.array([1.0, 0.0], dtype=np.float32) for _ in texts]

        def query_embed(self, query: str) -> Any:
            return iter([np.array([1.0, 0.0], dtype=np.float32)])

    configured = settings.model_copy(update={"embedding_query_timeout_seconds": 0.3})
    with TestClient(
        create_app(configured), base_url="https://testserver", headers={"Origin": "https://testserver"}
    ) as client:
        client.post("/api/session", json={})
        engine = client.app.state.engine  # type: ignore[attr-defined]
        engine.model = StubModel()
        engine.lock.acquire()  # another request is using the model
        try:
            with ThreadPoolExecutor(1) as pool:
                response = pool.submit(client.post, "/api/benchmarks", json={}).result(timeout=20)
        finally:
            engine.lock.release()
            engine.model = None
    assert response.status_code == 200, response.text
    results = {r["method"]: r for r in response.json()["benchmark"]["results"]}
    assert results["keyword"]["available"] and results["keyword"]["recall_at_10"] is not None
    for method in ("dense", "hybrid", "rerank"):
        report = results[method]
        assert report["available"] is False and report["reason"] == "deadline", report
        assert report["recall_at_10"] is None and report["latency_ms_p50"] is None, report


def test_benchmark_stops_at_its_whole_run_budget(settings: Any) -> None:
    """Each model wait is bounded, so the whole run needs its own budget (it ranks inside one transaction)."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    from fastapi.testclient import TestClient
    from vericommerce_core.main import create_app

    class SlowModel:
        def embed(self, texts: list[str], batch_size: int = 0) -> Any:
            import time

            time.sleep(0.2)
            return [np.array([1.0, 0.0], dtype=np.float32) for _ in texts]

        def query_embed(self, query: str) -> Any:
            return iter([np.array([1.0, 0.0], dtype=np.float32)])

    configured = settings.model_copy(update={"benchmark_max_seconds": 1.0})
    with TestClient(
        create_app(configured), base_url="https://testserver", headers={"Origin": "https://testserver"}
    ) as client:
        client.post("/api/session", json={})
        engine = client.app.state.engine  # type: ignore[attr-defined]
        engine.model = SlowModel()
        try:
            with ThreadPoolExecutor(1) as pool:
                started = time.monotonic()
                response = pool.submit(client.post, "/api/benchmarks", json={}).result(timeout=30)
                elapsed = time.monotonic() - started
        finally:
            engine.model = None
    assert response.status_code == 200, response.text
    results = {r["method"]: r for r in response.json()["benchmark"]["results"]}
    reasons = {method: r.get("reason") for method, r in results.items()}
    assert "run_budget" in reasons.values(), reasons
    assert results["keyword"]["available"] and results["keyword"]["recall_at_10"] is not None, results
    # Unbounded, 64 questions x 3 model methods x 0.2 s per embedding call would take far longer.
    assert elapsed < 15, f"the run stops near its 1 s budget, took {elapsed:.1f}s"
    assert all(
        r["recall_at_10"] is None for r in response.json()["benchmark"]["results"] if r.get("reason")
    ), reasons


def test_settings_refuse_a_benchmark_budget_longer_than_the_idle_timeout(settings: Any) -> None:
    from pydantic import ValidationError
    from vericommerce_core.settings import Settings

    values = settings.model_dump()
    values.update(benchmark_max_seconds=300, db_idle_in_transaction_timeout_ms=60000)
    try:
        Settings.model_validate(values)
    except ValidationError as exc:
        assert "benchmark budget" in str(exc)
    else:
        raise AssertionError("a budget the idle timeout would cut off is refused")
