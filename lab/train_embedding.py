"""Phase 7 retrieval experiment: fine-tune the production embedding model with hard negatives.

Base and tuned models are scored on held-out families only (recall@1, recall@5, MRR@10), with
the same corpus: every passage text in the test split. The tuned model is saved as safetensors
with a SHA-256 manifest; it is a candidate, not a production change.

Usage: python lab/train_embedding.py [--epochs 1] [--seed 20261211]
"""

from __future__ import annotations

import argparse
from typing import Any

from common import ARTIFACTS, CACHE, Timer, environment, manifest, pinned, rows, to_dataset, verify, write_result

BASE = "BAAI/bge-small-en-v1.5"
# Production embeds questions as-is (fastembed's query_embed adds no instruction), so the
# experiment does the same; scores then reflect how the model is actually used.
QUERY_PREFIX = ""


def score(model: Any, split: list[dict[str, Any]]) -> dict[str, float]:
    import numpy as np

    corpus = sorted({r["positive"] for r in split} | {n for r in split for n in r["negatives"]})
    index = {text: i for i, text in enumerate(corpus)}
    passages = model.encode(corpus, normalize_embeddings=True, batch_size=64)
    queries = model.encode([QUERY_PREFIX + r["query"] for r in split], normalize_embeddings=True, batch_size=64)
    ranks = []
    for query, row in zip(queries, split, strict=True):
        order = np.argsort(-(passages @ query))
        ranks.append(int(np.where(order == index[row["positive"]])[0][0]) + 1)
    total = len(ranks)
    return {
        "queries": total,
        "corpus": len(corpus),
        "recall_at_1": round(sum(r <= 1 for r in ranks) / total, 4),
        "recall_at_5": round(sum(r <= 5 for r in ranks) / total, 4),
        "mrr_at_10": round(sum(1 / r for r in ranks if r <= 10) / total, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20261211)
    args = parser.parse_args()
    from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer
    from sentence_transformers.losses import MultipleNegativesRankingLoss
    from sentence_transformers.training_args import SentenceTransformerTrainingArguments
    from transformers import set_seed

    set_seed(args.seed)
    base = pinned(BASE)
    test = rows("retrieval-test")
    model = SentenceTransformer(BASE, revision=base["revision"], cache_folder=str(CACHE), device="cpu")
    before = score(model, test)
    train = rows("retrieval-train")
    triplets = to_dataset(
        [{"anchor": QUERY_PREFIX + r["query"], "positive": r["positive"], "negative": n}
         for r in train for n in r["negatives"]]
    )
    output = ARTIFACTS / "embedding-candidate"
    training = SentenceTransformerTrainingArguments(
        output_dir=str(ARTIFACTS / "embedding-run"), num_train_epochs=args.epochs, per_device_train_batch_size=32,
        learning_rate=2e-5, warmup_ratio=0.1, seed=args.seed, logging_steps=10, save_strategy="no",
        report_to=[], use_cpu=True,
    )
    trainer = SentenceTransformerTrainer(model=model, args=training, train_dataset=triplets,
                                         loss=MultipleNegativesRankingLoss(model))
    with Timer() as timer:
        trainer.train()
    model.save(str(output), safe_serialization=True)
    files = manifest(output)
    verify(output, files)
    reloaded = SentenceTransformer(str(output), device="cpu")
    after = score(reloaded, test)
    path = write_result("embedding-experiment", {
        "experiment": "embedding-hard-negatives", "base": base, "seed": args.seed, "epochs": args.epochs,
        "train_triplets": len(triplets), "train_seconds": timer.seconds, "environment": environment(),
        "evaluation_split": "retrieval-test (held-out families)", "base_metrics": before,
        "candidate_metrics": after, "artifact": "lab/artifacts/embedding-candidate", "artifact_files": files,
        "promotion": "unpromoted",
    })
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
