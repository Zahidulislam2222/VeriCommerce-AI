"""Graph-backed versus ordinary hybrid retrieval on relational questions (generated catalog).

The plan's Phase 5 asks whether typed product relations improve retrieval over plain hybrid
search. Ordinary attribute questions cannot show that, so this script builds a relational set:

- Relations between validation and test products (never seen by any tuned model), chosen
  deterministically: `replaced_by` inside a category and `pairs_with` across categories.
- Every relation also exists as a text passage ("Glint headphones: replaced by Orrin
  headphones."), so plain retrieval has the same information the graph has.
- Relational questions name one product and ask for an attribute of the related one
  ("What is the battery life of the model that replaced the Glint headphones?"). The gold
  passage belongs to the related product. Direct questions (the dataset's own) are the control.

Methods rank every passage in the corpus:
- keyword, dense (bge-small, pinned) and hybrid (their mean), as in rank_eval.py;
- two-pass hybrid: hybrid, then a second hybrid pass with the best relation passage's text
  appended to the question (the usual way to follow a link without a graph);
- graph + hybrid: find the product the question names, follow typed edges whose predicate the
  question mentions, and rank only the neighbours' passages with hybrid. With no named product
  or no matching edge it is plain hybrid.

Reported per question kind: recall@1, recall@5, MRR@10, and how often the top passage belongs
to the product the question names instead of the related one.

Usage: python lab/graph_eval.py
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Any

from common import CACHE, Timer, environment, pinned, rows, write_result

BASE = "BAAI/bge-small-en-v1.5"
WORDS = re.compile(r"[a-z0-9.]+")
STOP = {"a", "an", "the", "is", "of", "what", "that", "with", "and", "for", "does", "how", "this", "to"}
PREDICATES = {
    "replaced_by": {"text": "replaced by", "cue": "replaced", "ask": "the model that replaced the {name}"},
    "pairs_with": {"text": "pairs with", "cue": "pairs", "ask": "the product that pairs with the {name}"},
}


def order(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def catalog() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Products keyed by display name ("Glint headphones") and the dataset's direct questions."""
    products: dict[str, dict[str, Any]] = {}
    direct = []
    for split in ("validation", "test"):
        for row in rows(f"retrieval-{split}"):
            name = row["positive"].split(":")[0]
            product = products.setdefault(name, {"name": name, "noun": name.split()[-1], "passages": set()})
            product["passages"].add(row["positive"])
            direct.append({"kind": "direct", "query": row["query"], "gold": row["positive"], "named": name})
    return products, direct


def relations(products: dict[str, dict[str, Any]]) -> list[tuple[str, str, str]]:
    """Deterministic edges: a replaced_by partner in the same category, a pairs_with partner outside it."""
    by_noun: dict[str, list[str]] = defaultdict(list)
    for name in sorted(products, key=order):
        by_noun[products[name]["noun"]].append(name)
    edges = []
    nouns = sorted(by_noun)
    for index, noun in enumerate(nouns):
        members = by_noun[noun]
        others = by_noun[nouns[(index + 1) % len(nouns)]]
        for position in range(0, len(members) - 1, 2):
            edges.append((members[position], "replaced_by", members[position + 1]))
        for position, name in enumerate(members):
            edges.append((name, "pairs_with", others[position % len(others)]))
    return edges


def label_of(passage: str) -> str:
    return passage.split(": ", 1)[1].split(" is ", 1)[0]


def questions(products: dict[str, dict[str, Any]], edges: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
    cases = []
    for subject, predicate, target in edges:
        for passage in sorted(products[target]["passages"]):
            ask = PREDICATES[predicate]["ask"].format(name=subject)
            cases.append({"kind": predicate, "query": f"What is the {label_of(passage)} of {ask}?",
                          "gold": passage, "named": subject, "target": target})
    return cases


def words(text: str) -> set[str]:
    return set(WORDS.findall(text.casefold())) - STOP


def metrics(ranked_lists: list[tuple[list[str], dict[str, Any]]], owner: dict[str, str]) -> dict[str, Any]:
    total = len(ranked_lists)
    first = sum(ranked[0] == case["gold"] for ranked, case in ranked_lists)
    top5 = sum(case["gold"] in ranked[:5] for ranked, case in ranked_lists)
    mrr = sum(1 / (ranked.index(case["gold"]) + 1) for ranked, case in ranked_lists if case["gold"] in ranked[:10])
    named = sum(owner[ranked[0]] == case["named"] and ranked[0] != case["gold"] for ranked, case in ranked_lists)
    return {"questions": total, "recall_at_1": round(first / total, 4), "recall_at_5": round(top5 / total, 4),
            "mrr_at_10": round(mrr / total, 4), "top_passage_from_named_product": round(named / total, 4)}


def main() -> None:
    from sentence_transformers import SentenceTransformer

    products, direct = catalog()
    edges = relations(products)
    relation_text = {f"{s}: {PREDICATES[p]['text']} {t}.": (s, p, t) for s, p, t in edges}
    owner = {passage: name for name, product in products.items() for passage in product["passages"]}
    owner.update({text: subject for text, (subject, _, _) in relation_text.items()})
    corpus = sorted(owner)
    cases = questions(products, edges) + direct
    base = pinned(BASE)
    with Timer() as timer:
        model = SentenceTransformer(BASE, revision=base["revision"], cache_folder=str(CACHE), device="cpu")
        vectors = dict(zip(corpus, model.encode(corpus, normalize_embeddings=True, batch_size=64), strict=True))

        def keyword(query: str, pool: list[str]) -> dict[str, float]:
            q = words(query)
            return {p: len(q & words(p)) / len(q) for p in pool}

        def dense(query: str, pool: list[str]) -> dict[str, float]:
            q = model.encode([query], normalize_embeddings=True)[0]
            return {p: float(vectors[p] @ q) for p in pool}

        def hybrid(query: str, pool: list[str]) -> dict[str, float]:
            k, d = keyword(query, pool), dense(query, pool)
            return {p: (k[p] + d[p]) / 2 for p in pool}

        def rank(scores: dict[str, float]) -> list[str]:
            return sorted(scores, key=lambda p: (-scores[p], p))

        def two_pass(query: str, pool: list[str]) -> list[str]:
            first = rank(hybrid(query, pool))
            link = next((p for p in first[:5] if p in relation_text), None)
            return rank(hybrid(query + " " + link, pool)) if link else first

        def graph(query: str, pool: list[str]) -> list[str]:
            lowered = query.casefold()
            named = [name for name in products if name.casefold() in lowered]
            cues = [p for p, spec in PREDICATES.items() if spec["cue"] in lowered]
            neighbours = {t for s, p, t in edges if s in named and p in cues}
            if not neighbours:
                return rank(hybrid(query, pool))
            inside = [p for p in pool if owner[p] in neighbours and p not in relation_text]
            return rank(hybrid(query, inside)) + [p for p in pool if p not in inside]

        methods = {
            "keyword": lambda q: rank(keyword(q, corpus)),
            "dense": lambda q: rank(dense(q, corpus)),
            "hybrid": lambda q: rank(hybrid(q, corpus)),
            "two-pass-hybrid": lambda q: two_pass(q, corpus),
            "graph+hybrid": lambda q: graph(q, corpus),
        }
        report = []
        for name, method in methods.items():
            ranked = [(method(case["query"]), case) for case in cases]
            entry: dict[str, Any] = {"method": name}
            for kind in ("replaced_by", "pairs_with", "direct"):
                entry[kind] = metrics([(r, c) for r, c in ranked if c["kind"] == kind], owner)
            relational = [(r, c) for r, c in ranked if c["kind"] != "direct"]
            entry["relational"] = metrics(relational, owner)
            report.append(entry)
    path = write_result("graph-comparison", {
        "experiment": "graph-comparison", "base": base, "products": len(products), "relations": len(edges),
        "passages": len(corpus), "evaluation_split": "validation+test families",
        "relational_questions": len(cases) - len(direct), "direct_questions": len(direct),
        "seconds": timer.seconds, "environment": environment(), "methods": report,
        "limits": [
            "Relations, questions and relevance are generated by construction, not judged by people.",
            "The graph method finds the named product by exact name and the relation by a cue word; real "
            "questions need entity resolution and relation detection, which are not measured here.",
            "One hop only; one seed; a small corpus.",
        ],
    })
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
