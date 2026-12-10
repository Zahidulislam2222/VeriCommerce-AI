"""Read-only model registry (Phase 7): datasets, experiments, model cards and promotion states.

The registry file is produced by `lab/publish_registry.py` from the lab's results and is
hash-verified on every read. Production keeps its configured retrieval route; an experiment
reaches it only through the `promoted` state, which this module never sets.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from .repository import digest
from .security import require_capability
from .settings import Settings

router = APIRouter(prefix="/api")
Read = Annotated[str, Depends(require_capability("read"))]

Promotion = Literal["unpromoted", "eligible_for_review", "promoted", "rejected"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BaseModelRef(Strict):
    repository: str = Field(min_length=3, max_length=200)
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    licence: str = Field(min_length=1, max_length=100)


class Card(Strict):
    intended_use: str = Field(min_length=10, max_length=2000)
    data: str = Field(min_length=10, max_length=2000)
    limits: list[str] = Field(min_length=1, max_length=20)


class ArtifactFile(Strict):
    path: str = Field(min_length=1, max_length=300)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Experiment(Strict):
    id: str = Field(pattern=r"^[a-z0-9-]{3,80}$")
    kind: Literal["embedding", "sft-adapter", "dpo-adapter", "ranking", "agent-workflow"]
    title: str = Field(min_length=3, max_length=200)
    base: BaseModelRef
    dataset: str
    seed: int
    configuration: dict[str, Any]
    train_seconds: float = Field(ge=0)
    environment: dict[str, Any]
    evaluation_split: str
    base_metrics: dict[str, Any] | None
    candidate_metrics: dict[str, Any]
    artifact_files: list[ArtifactFile] = Field(min_length=1)
    promotion: Promotion
    promotion_reason: str = Field(min_length=10, max_length=1000)
    card: Card


class Dataset(Strict):
    id: str = Field(pattern=r"^[a-z0-9-]{3,80}$")
    generator: str
    seed: int
    licence: str
    labels: str
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    splits: dict[str, dict[str, Any]]
    leakage: dict[str, int]


class Registry(Strict):
    version: Literal[1]
    generated_at: str
    datasets: list[Dataset] = Field(min_length=1)
    experiments: list[Experiment]
    deferred: list[str]


def registry(settings: Settings) -> dict[str, Any]:
    content: dict[str, Any] = json.loads(settings.model_registry_path.read_text(encoding="utf-8"))
    declared = content.pop("hash", None)
    if declared != digest(content):
        raise ValueError("Model registry integrity check failed")
    Registry.model_validate(content)
    if any(e["promotion"] == "promoted" for e in content["experiments"]):
        # Promotion requires the unchanged held-out assistant evaluation; it is never recorded here.
        raise ValueError("Model registry may not record a promotion")
    names = {d["id"] for d in content["datasets"]}
    if any(e["dataset"] not in names for e in content["experiments"]):
        raise ValueError("Model registry experiment refers to an unknown dataset")
    content["hash"] = declared
    return content


@router.get("/model-registry")
def model_registry(request: Request, tenant_id: Read) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    result = registry(settings)
    result["production"] = {
        "retrieval": "hybrid" if settings.embedding_enabled else "keyword",
        "embedding_model": settings.embedding_model if settings.embedding_enabled else None,
        "answering": "extractive, evidence-cited",
        "note": "Production keeps this route; no experiment is promoted.",
    }
    return result
