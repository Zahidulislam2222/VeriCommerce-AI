"""Read-only model registry (Phase 7): datasets, experiments, model cards and promotion states.

The registry file is produced by `lab/publish_registry.py` from the lab's results. Its hash is
checked on every read: that detects a corrupted or partly edited file, not a deliberate edit by
someone who can also rewrite the hash (the file ships inside the release, whose own manifest is
verified at deployment). Production keeps its configured retrieval route; an experiment
reaches it only through the `promoted` state, which this module never sets.
"""

from __future__ import annotations

import json
import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .observability import log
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
    seed: int | None  # None for evaluation-only entries: nothing was trained
    configuration: dict[str, Any]
    train_seconds: float | None = Field(ge=0)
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
    leakage: dict[str, int]  # counts that must all be zero
    template_overlap: dict[str, int] = {}  # disclosed: test question templates also used in training


class Registry(Strict):
    version: Literal[1]
    generated_at: str
    datasets: list[Dataset] = Field(min_length=1)
    experiments: list[Experiment]
    not_run: list[str] = []  # experiments that have a card but no result yet
    deferred: list[str]


def registry(settings: Settings) -> dict[str, Any]:
    content = json.loads(settings.model_registry_path.read_text(encoding="utf-8"))
    if not isinstance(content, dict):
        raise ValueError("Model registry must be a JSON object")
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
    try:
        result = registry(settings)
    except (OSError, ValueError) as error:  # unreadable, not JSON, failed validation or integrity
        log(logging.ERROR, "model_registry.refused", reason=type(error).__name__)
        raise HTTPException(503, "The model registry is unavailable: it failed its integrity check") from None
    result["production"] = {
        "retrieval": "hybrid" if settings.embedding_enabled else "keyword",
        "embedding_model": settings.embedding_model if settings.embedding_enabled else None,
        "answering": "extractive, evidence-cited",
        "note": "Production keeps this route; no experiment is promoted.",
    }
    return result
