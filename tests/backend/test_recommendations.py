"""Phase 8 recommendations: flag, constraints, cited explanations, current evidence only, diversity."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402
from test_gate_identity import make_client, register_owner  # noqa: E402


@pytest.fixture
def demo(settings: Any) -> Any:
    from vericommerce_core.main import create_app

    enabled = settings.model_copy(update={"recommendations_enabled": True})
    with TestClient(
        create_app(enabled), base_url="https://testserver", headers={"Origin": "https://testserver"}
    ) as c:
        expect(c.post("/api/session", json={}).status_code == 200, "demo workspace")
        yield c


def ask(client: TestClient, **body: Any) -> Any:
    return client.post("/api/recommendations", json={"method": "keyword", **body})


def test_disabled_by_default_and_input_limits(settings: Any, client: TestClient, demo: TestClient) -> None:
    expect(
        client.post("/api/recommendations", json={"query": "battery"}).status_code == 503, "off by default"
    )
    expect(ask(demo, query="battery", limit=11).status_code == 422, "limit above the configured maximum")
    expect(ask(demo, query="the and of").status_code == 422, "function words alone are not a request")
    expect(ask(demo, query="x" * 501).status_code == 422, "bounded query")
    expect(ask(demo, query="battery", required_terms=["a"] * 6).status_code == 422, "bounded constraints")


def test_ranked_results_cite_current_evidence_and_honour_constraints(demo: TestClient) -> None:
    response = ask(demo, query="battery life and bluetooth")
    expect(response.status_code == 200, response.text)
    body = response.json()
    first = body["results"][0]
    expect(first["product_id"] == "forma-one", str(body["results"]))
    cited = first["explanation"][0]
    expect(cited["source_id"] and cited["passage_id"] and cited["matched_terms"], str(cited))
    expect(
        {"battery", "life"} <= set(cited["matched_terms"]) or "bluetooth" in cited["matched_terms"],
        str(cited),
    )
    expect(all(item["explanation"] for item in body["results"]), "every result carries a citation")

    skincare = ask(demo, query="battery", category="skincare").json()
    expect(skincare["results"] == [] and skincare["excluded"]["category"] == 2, str(skincare))

    aluminum = ask(demo, query="aluminum finish material", required_terms=["aluminum"]).json()
    expect({r["product_id"] for r in aluminum["results"]} == {"forma-one", "arc-light"}, str(aluminum))
    expect(all(r["constraints"] == {"aluminum": True} for r in aluminum["results"]), "constraint reported")

    # arc-light matches "aluminum" and "power" but has no Bluetooth evidence, so the constraint drops it.
    bluetooth = ask(demo, query="aluminum power bluetooth", required_terms=["bluetooth"]).json()
    expect([r["product_id"] for r in bluetooth["results"]] == ["forma-one"], str(bluetooth))
    expect(bluetooth["excluded"]["required_terms"] >= 1, str(bluetooth["excluded"]))

    without = ask(demo, query="aluminum", exclude_product_ids=["forma-one"]).json()
    expect([r["product_id"] for r in without["results"]] == ["arc-light"], str(without))


def test_deleted_evidence_is_never_used_to_recommend(demo: TestClient) -> None:
    before = ask(demo, query="battery life").json()
    expect([r["product_id"] for r in before["results"]][:1] == ["forma-one"], str(before))
    for source in ("forma-manual", "forma-spec"):
        deleted = demo.delete(f"/api/sources/{source}")
        expect(deleted.status_code in {200, 202, 204}, deleted.text)
    after = ask(demo, query="battery life").json()
    expect("forma-one" not in {r["product_id"] for r in after["results"]}, str(after))


def test_other_workspaces_and_signed_out_callers_see_nothing(settings: Any) -> None:
    anonymous = make_client(settings, recommendations_enabled=True)
    expect(
        anonymous.post("/api/recommendations", json={"query": "battery"}).status_code in {401, 403},
        "no session",
    )
    merchant = make_client(settings, recommendations_enabled=True)
    register_owner(merchant)
    empty = merchant.post("/api/recommendations", json={"query": "battery", "method": "keyword"})
    expect(empty.status_code == 200 and empty.json()["results"] == [], empty.text)
    expect(empty.json()["considered"] == 0, "a new workspace has no products from anyone else")


def test_diversity_trades_relevance_for_variety(monkeypatch: pytest.MonkeyPatch, settings: Any) -> None:
    from vericommerce_core import recommendations
    from vericommerce_core.recommendations import RecommendationInput, recommend

    catalog = [("a1", "Audio"), ("a2", "Audio"), ("b1", "Lighting")]
    texts = {
        "a1": "wireless headphones battery 40 hours",
        "a2": "wireless headphones battery 38 hours",
        "b1": "wireless lamp battery",
    }

    class Rows:
        def __init__(self, rows: list[dict[str, Any]]) -> None:
            self.rows = rows

        def fetchall(self) -> list[dict[str, Any]]:
            return self.rows

    class Db:
        def execute(self, *_: Any) -> Rows:
            return Rows([{"id": i, "name": i, "category": c} for i, c in catalog])

    passages = [
        {
            "passage_id": f"p-{i}",
            "product_id": i,
            "product_name": i,
            "label": "",
            "value": "",
            "text": t,
            "page": None,
            "revision_id": "r",
            "source_id": "s-" + i,
            "source_name": "spec",
            "source_version": "v1",
        }
        for i, t in texts.items()
    ]
    monkeypatch.setattr(recommendations, "current_passages", lambda *_: [dict(p) for p in passages])

    class Engine:
        model = None

    body = RecommendationInput(query="wireless headphones battery hours", limit=2, method="keyword")
    relevant = recommend(
        Db(), "t", body, Engine(), settings.model_copy(update={"recommendation_diversity": 1.0})
    )
    varied = recommend(
        Db(), "t", body, Engine(), settings.model_copy(update={"recommendation_diversity": 0.3})
    )
    expect([r["product_id"] for r in relevant["results"]] == ["a1", "a2"], str(relevant["results"]))
    expect([r["product_id"] for r in varied["results"]] == ["a1", "b1"], str(varied["results"]))
