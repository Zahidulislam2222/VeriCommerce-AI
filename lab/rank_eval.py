"""Phase 8 offline ranker comparison on the generated catalog (no merchant data).

Shopper-style requests name an attribute value, never a product ("a serum that is fragrance free").
A product is relevant when one of its passages states that value. Only validation and test
families are ranked, so the tuned embedding model never saw these products in training.

Rankers: keyword overlap, base dense (bge-small), tuned dense (Phase 7 candidate), and hybrid
(mean of keyword and base dense). Each is scored with and without the hard category filter.
Metrics: nDCG@5, category-constraint satisfaction in the top 5, intra-list diversity (share of
distinct categories in an unconstrained top 5) and catalog coverage across all requests.

Usage: python lab/rank_eval.py
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from typing import Any

from common import (
    ARTIFACTS, CACHE, RESULTS, Timer, environment, pinned, recorded_files, rows, verify, write_result,
)

BASE = "BAAI/bge-small-en-v1.5"
WORDS = re.compile(r"[a-z0-9.]+")
K = 5
NOUNS = {"audio": "headphones", "lighting": "lamp", "skincare": "serum", "kitchen": "kettle"}


def catalog() -> dict[str, dict[str, Any]]:
    products: dict[str, dict[str, Any]] = {}
    for split in ("validation", "test"):
        for row in rows(f"retrieval-{split}"):
            family = row["family"]
            product = products.setdefault(family, {"family": family, "passages": set()})
            product["passages"].add(row["positive"])
    for product in products.values():
        noun = next(iter(product["passages"])).split(":")[0].split()[-1]
        product["category"] = next(c for c, n in NOUNS.items() if n == noun)
    return products


def requests(products: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """One request per distinct (category, attribute value); relevance by construction."""
    seen: dict[tuple[str, str], set[str]] = defaultdict(set)
    for name, product in products.items():
        for passage in product["passages"]:
            label, value = passage.split(": ", 1)[1].rstrip(".").split(" is ", 1)
            seen[(product["category"], f"{label} {value}")].add(name)
    result = []
    for (category, need), relevant in sorted(seen.items()):
        if len(relevant) == len([p for p in products.values() if p["category"] == category]):
            continue  # every product in the category qualifies: nothing to rank
        # "named" requests say the product type; "bare" ones leave it to the category constraint.
        result.append({"query": f"a {NOUNS[category]} with {need}", "category": category, "relevant": relevant,
                       "style": "named"})
        result.append({"query": f"something with {need}", "category": category, "relevant": relevant,
                       "style": "bare"})
    return result


def words(text: str) -> set[str]:
    return set(WORDS.findall(text.casefold())) - {"a", "with", "is", "the", "and", "of", "something"}


def ndcg(ranked: list[str], relevant: set[str]) -> float:
    gain = sum(1 / math.log2(i + 2) for i, name in enumerate(ranked[:K]) if name in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(K, len(relevant))))
    return gain / ideal if ideal else 0.0


def evaluate(name: str, score: Any, products: dict[str, dict[str, Any]], cases: list[dict[str, Any]]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for style in ("named", "bare"):
        subset = [c for c in cases if c["style"] == style]
        results[style] = evaluate_style(score, products, subset)
    return {"ranker": name, **results}


def evaluate_style(score: Any, products: dict[str, dict[str, Any]], cases: list[dict[str, Any]]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for filtered in (False, True):
        totals = {"ndcg": 0.0, "constraint": 0.0, "diversity": 0.0}
        shown: set[str] = set()
        for case in cases:
            pool = [p for p in products if not filtered or products[p]["category"] == case["category"]]
            scores = score(case["query"], pool)
            ranked = sorted(pool, key=lambda p: (-scores[p], p))[:K]
            shown.update(ranked)
            totals["ndcg"] += ndcg(ranked, case["relevant"])
            totals["constraint"] += sum(products[p]["category"] == case["category"] for p in ranked) / len(ranked)
            totals["diversity"] += len({products[p]["category"] for p in ranked}) / len(ranked)
        key = "category_filter" if filtered else "no_filter"
        results[key] = {metric: round(value / len(cases), 4) for metric, value in totals.items()}
        results[key]["coverage"] = round(len(shown) / len(products), 4)
    return results


def main() -> None:
    from sentence_transformers import SentenceTransformer

    products = catalog()
    cases = requests(products)
    texts = {name: sorted(p["passages"]) for name, p in products.items()}

    def keyword(query: str, pool: list[str]) -> dict[str, float]:
        q = words(query)
        return {p: max(len(q & words(t)) / len(q) for t in texts[p]) for p in pool}

    def dense_scorer(model: Any) -> Any:
        flat = [(p, t) for p, ts in texts.items() for t in ts]
        vectors = model.encode([t for _, t in flat], normalize_embeddings=True, batch_size=64)
        by_product: dict[str, list[Any]] = defaultdict(list)
        for (p, _), v in zip(flat, vectors, strict=True):
            by_product[p].append(v)

        def score(query: str, pool: list[str]) -> dict[str, float]:
            q = model.encode([query], normalize_embeddings=True)[0]
            return {p: float(max(v @ q for v in by_product[p])) for p in pool}

        return score

    base = pinned(BASE)
    with Timer() as timer:
        base_dense = dense_scorer(SentenceTransformer(BASE, revision=base["revision"], cache_folder=str(CACHE),
                                                      device="cpu"))
        recorded = json.loads((RESULTS / "embedding-experiment.json").read_text(encoding="utf-8"))
        verify(ARTIFACTS / "embedding-candidate", recorded_files(recorded))  # exactly the recorded candidate
        tuned_dense = dense_scorer(SentenceTransformer(str(ARTIFACTS / "embedding-candidate"), device="cpu"))

        def hybrid(query: str, pool: list[str]) -> dict[str, float]:
            k, d = keyword(query, pool), base_dense(query, pool)
            return {p: (k[p] + d[p]) / 2 for p in pool}

        report = [evaluate(n, f, products, cases) for n, f in
                  (("keyword", keyword), ("dense-base", base_dense), ("dense-tuned", tuned_dense), ("hybrid", hybrid))]
    path = write_result("ranker-comparison", {
        "experiment": "ranker-comparison", "base": base, "products": len(products), "requests": len(cases),
        "k": K, "evaluation_split": "validation+test families (unseen by the tuned model)",
        "seconds": timer.seconds, "environment": environment(), "rankers": report,
    })
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
