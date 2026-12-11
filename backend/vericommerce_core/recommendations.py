"""Content-based product recommendations over the workspace's own current evidence (Phase 8).

Off unless `VC_RECOMMENDATIONS_ENABLED=true`. It changes no catalog or evidence data; it only counts
the request against its own rate limit and stores passage vectors it had to compute. Relevance comes
only from current passages (deleted sources and retired products are excluded by
`current_passages`), so every explanation cites evidence that exists now; a product with no matching
current evidence is not recommended. Hard constraints filter; maximal marginal relevance (MMR) adds
diversity. Nothing here reaches the publishing path or default assistance.
"""

from __future__ import annotations

import math
import re
from typing import Annotated, Any, Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field

from .database import transaction
from .models import StrictModel
from .repository import citation, current_passages
from .retrieval import RetrievalEngine
from .security import rate_limit, require_capability
from .settings import Settings

router = APIRouter(prefix="/api")
Read = Annotated[str, Depends(require_capability("read"))]
WORDS = re.compile(r"[a-z0-9]+")
# Function words never count as evidence of relevance (same principle as answer retrieval).
STOP = frozenset(
    "a an and are as at be by can do does for from has have how i in is it its me my of on or "
    "the this to was what when where which who why will with you your".split()
)


class RecommendationInput(StrictModel):
    query: str = Field(min_length=2, max_length=500)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    required_terms: list[Annotated[str, Field(min_length=2, max_length=40)]] = Field(default=[], max_length=5)
    exclude_product_ids: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        default=[], max_length=50
    )
    limit: int = Field(default=5, ge=1, le=50)
    method: Literal["keyword", "hybrid"] = "hybrid"


def terms(text: str) -> set[str]:
    return {word for word in WORDS.findall(text.casefold()) if word not in STOP}


def similarity(left: set[str], right: set[str]) -> float:
    return len(left & right) / len(left | right) if left and right else 0.0


def recommend(
    db: Any, tenant_id: str, body: RecommendationInput, engine: RetrievalEngine, settings: Settings
) -> dict[str, Any]:
    if body.limit > settings.recommendation_max_results:
        raise HTTPException(422, f"At most {settings.recommendation_max_results} recommendations per request")
    query = terms(body.query)
    if not query:
        raise HTTPException(422, "The request needs at least one content word")
    passages = current_passages(db, tenant_id)
    products = {
        str(row["id"]): dict(row)
        for row in db.execute(
            "SELECT id,fields->>'name' AS name,fields->>'category' AS category FROM products p "
            "WHERE tenant_id=%s AND NOT EXISTS (SELECT 1 FROM product_tombstones t "
            "WHERE t.tenant_id=p.tenant_id AND t.product_id=p.id) ORDER BY id LIMIT %s",
            (tenant_id, settings.recommendation_max_products),
        ).fetchall()
    }
    passages = [p for p in passages if str(p["product_id"]) in products]
    by_product: dict[str, list[dict[str, Any]]] = {}
    for passage in passages:
        words = terms(" ".join(str(passage.get(k) or "") for k in ("text", "label", "value")))
        passage["_words"], passage["_lexical"], passage["_dense"] = (
            words,
            len(query & words) / len(query),
            0.0,
        )
        by_product.setdefault(str(passage["product_id"]), []).append(passage)
    # Dense similarity is only ever used for passages that already match lexically, so only those
    # are embedded. The pass is bounded (one wait for the model, one deadline) and stores what it
    # computes; when it cannot finish in time the request is answered by keyword and says so.
    relevant = [p for p in passages if p["_lexical"] > 0]
    vector = None
    if body.method == "hybrid" and engine.model is not None and relevant:
        vector = engine.query_vector(db, tenant_id, relevant, body.query)
    dense_used = vector is not None
    if vector is not None:
        for passage in relevant:
            score = float(np.dot(vector, np.asarray(passage["embedding"], dtype=np.float32)))
            if math.isfinite(score) and score >= settings.dense_min_similarity:
                passage["_dense"] = score
    excluded = {"category": 0, "required_terms": 0, "excluded": 0, "no_matching_evidence": 0}
    candidates = []
    required = [term.casefold() for term in body.required_terms]
    if any(not terms(term) for term in required):
        raise HTTPException(422, "Each required term needs at least one content word")
    for product_id, product in products.items():
        if product_id in body.exclude_product_ids:
            excluded["excluded"] += 1
            continue
        if body.category and (product["category"] or "").casefold() != body.category.casefold():
            excluded["category"] += 1
            continue
        evidence = by_product.get(product_id, [])
        vocabulary = set().union(*(p["_words"] for p in evidence)) if evidence else set()
        satisfied = {term: terms(term) <= vocabulary for term in required}
        if not all(satisfied.values()):
            excluded["required_terms"] += 1
            continue
        # Lexical overlap is required: dense similarity alone never makes a product relevant.
        matched = sorted(
            (p for p in evidence if p["_lexical"] > 0), key=lambda p: (-p["_lexical"], -p["_dense"])
        )
        if not matched:
            excluded["no_matching_evidence"] += 1
            continue
        lexical = max(p["_lexical"] for p in matched)
        dense_score = max((p["_dense"] for p in matched), default=0.0)
        score = (lexical + dense_score) / 2 if dense_used else lexical
        candidates.append(
            {
                "product_id": product_id,
                "name": product["name"],
                "category": product["category"],
                "relevance": round(score, 4),
                "parts": {"lexical": round(lexical, 4), "dense": round(dense_score, 4)},
                "constraints": satisfied,
                "_words": vocabulary,
                "explanation": [
                    {**citation(p), "matched_terms": sorted(query & p["_words"])} for p in matched[:2]
                ],
            }
        )
    weight = settings.recommendation_diversity
    selected: list[dict[str, Any]] = []
    pool = sorted(candidates, key=lambda c: (-c["relevance"], c["product_id"]))
    while pool and len(selected) < body.limit:

        def mmr(candidate: dict[str, Any]) -> float:
            overlap = max(
                (similarity(candidate["_words"], chosen["_words"]) for chosen in selected), default=0.0
            )
            same_category = bool(candidate["category"]) and any(
                candidate["category"] == chosen["category"] for chosen in selected
            )
            return weight * candidate["relevance"] - (1 - weight) * max(
                overlap, 0.5 if same_category else 0.0
            )

        best = max(pool, key=mmr)  # ties keep the earlier (more relevant, then lower id) candidate
        best["mmr"] = round(mmr(best), 4)
        pool.remove(best)
        selected.append(best)
    for item in selected:
        item.pop("_words")
    return {
        "method": "hybrid" if dense_used else "keyword",
        "dense_available": engine.model is not None,
        # Why a hybrid request was answered by keyword, if it was.
        "dense_fallback": None
        if dense_used or body.method == "keyword"
        else (
            "model_unavailable"
            if engine.model is None
            else "no_matching_passages"
            if not relevant
            else "deadline"
        ),
        "diversity": weight,
        "considered": len(products),
        "excluded": excluded,
        "results": selected,
    }


@router.post("/recommendations")
def recommendations(body: RecommendationInput, request: Request, tenant_id: Read) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    if not settings.recommendations_enabled:
        raise HTTPException(503, "Recommendations are not enabled on this server")
    with transaction(settings, tenant_id) as db:
        # Its own budget: ranking a whole catalog costs more than an ordinary read. Counted and
        # committed on its own, so the counter's row lock is not held during ranking and a second
        # request from the same workspace is not queued behind the first one's embedding work.
        rate_limit(
            db, "recommendations:" + tenant_id, "recommendations", settings.recommendation_requests_per_minute
        )
    with transaction(settings, tenant_id) as db:
        return recommend(db, tenant_id, body, request.app.state.engine, settings)
