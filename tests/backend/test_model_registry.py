"""Phase 7 model registry: hash-verified, validated, read-only and never records a promotion."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402
from test_gate_identity import make_client, register_owner  # noqa: E402

REGISTRY = Path(__file__).resolve().parents[2] / "backend" / "data" / "model_registry.json"


def rewrite(path: Path, change: Any, rehash: bool = True) -> Path:
    from vericommerce_core.repository import digest

    content = json.loads(REGISTRY.read_text(encoding="utf-8"))
    content.pop("hash")
    change(content)
    if rehash:
        content["hash"] = digest(content)
    else:
        content["hash"] = "0" * 64
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def experiment(promotion: str = "unpromoted") -> dict[str, Any]:
    return {
        "id": "probe-experiment",
        "kind": "embedding",
        "title": "Probe experiment",
        "base": {"repository": "example/model", "revision": "a" * 40, "licence": "mit"},
        "dataset": "evidence-decisions-v1",
        "seed": 1,
        "configuration": {},
        "train_seconds": 1.0,
        "environment": {},
        "evaluation_split": "test",
        "base_metrics": None,
        "candidate_metrics": {},
        "artifact_files": [{"path": "model.safetensors", "sha256": "b" * 64}],
        "promotion": promotion,
        "promotion_reason": "Recorded for the registry test.",
        "card": {
            "intended_use": "Registry validation only.",
            "data": "None, a test record.",
            "limits": ["test"],
        },
    }


def test_registry_is_served_read_only_with_the_production_route(settings: Any) -> None:
    client = make_client(settings)
    expect(client.get("/api/model-registry").status_code == 401, "signed-out callers are refused")
    register_owner(client)
    response = client.get("/api/model-registry")
    expect(response.status_code == 200, response.text)
    body = response.json()
    expect(body["datasets"][0]["leakage"] and not any(body["datasets"][0]["leakage"].values()), "no leakage")
    expect(body["production"]["retrieval"] in {"keyword", "hybrid"}, "production route is reported")
    expect(all(e["promotion"] != "promoted" for e in body["experiments"]), "nothing is promoted")
    expect(client.post("/api/model-registry", json={}).status_code == 405, "the registry cannot be written")


@pytest.mark.parametrize(
    ("change", "rehash", "message"),
    [
        (lambda c: c["datasets"][0].update(seed=1), False, "integrity"),
        (lambda c: c["experiments"].append(experiment("promoted")), True, "promotion"),
        (lambda c: c["experiments"].append({**experiment(), "dataset": "unknown"}), True, "unknown dataset"),
        (
            lambda c: c["experiments"].append(
                {**experiment(), "base": {"repository": "x/y", "revision": "main", "licence": "mit"}}
            ),
            True,
            "revision",
        ),
    ],
)
def test_tampered_or_invalid_registries_are_refused(
    settings: Any, tmp_path: Path, change: Any, rehash: bool, message: str
) -> None:
    from vericommerce_core.model_registry import registry

    path = rewrite(tmp_path / "registry.json", change, rehash)
    with pytest.raises(ValueError) as raised:
        registry(settings.model_copy(update={"model_registry_path": path}))
    expect(message in str(raised.value) or "validation error" in str(raised.value), str(raised.value))


def test_a_corrupted_registry_is_refused_over_http_without_leaking_details(
    settings: Any, tmp_path: Path
) -> None:
    path = rewrite(tmp_path / "registry.json", lambda c: c["datasets"][0].update(seed=1), False)
    client = make_client(settings, model_registry_path=path)
    register_owner(client)
    response = client.get("/api/model-registry")
    expect(response.status_code == 503, response.text)
    expect("integrity" in response.json()["detail"] and str(tmp_path) not in response.text, response.text)
    missing = make_client(settings, model_registry_path=tmp_path / "absent.json")
    register_owner(missing)
    expect(missing.get("/api/model-registry").status_code == 503, "a missing file is refused the same way")
    for name, text in (("array.json", "[]"), ("broken.json", "{")):
        (tmp_path / name).write_text(text, encoding="utf-8")
        other = make_client(settings, model_registry_path=tmp_path / name)
        register_owner(other)
        expect(other.get("/api/model-registry").status_code == 503, name + " is refused, not a server error")


def test_valid_registry_with_an_eligible_experiment_loads(settings: Any, tmp_path: Path) -> None:
    from vericommerce_core.model_registry import registry

    path = rewrite(
        tmp_path / "registry.json", lambda c: c["experiments"].append(experiment("eligible_for_review"))
    )
    loaded = registry(settings.model_copy(update={"model_registry_path": path}))
    expect(loaded["experiments"][-1]["promotion"] == "eligible_for_review", "eligible state is kept")
