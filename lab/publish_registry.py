"""Write backend/data/model_registry.json from the lab's dataset manifest, results and cards.

Promotion state is computed, never asserted: a candidate is `eligible_for_review` only if it
beats its base on the held-out split without any critical regression; otherwise `unpromoted`.
Decision adapters must also beat their base on the challenge set (wording never used in
training, and familiar questions whose evidence lacks the answer), because the standard test
shares its question templates with training. A card whose experiment has no result is listed
under `not_run`. Nothing here can mark a model `promoted` (that needs the held-out assistant
evaluation).

Usage: python lab/publish_registry.py
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from common import recorded_files

LAB = Path(__file__).resolve().parent
TARGET = LAB.parent / "backend" / "data" / "model_registry.json"


def digest(value: Any) -> str:
    """Same canonical digest as backend/vericommerce_core/repository.py."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


ADAPTERS = {"sft-adapter": ("base", "sft"), "dpo-adapter": ("sft", "dpo")}


def challenge_verdict(kind: str, challenge: dict[str, Any] | None, rules: dict[str, float]) -> tuple[bool, str]:
    """Whether a decision adapter also clearly beats its comparison model on the challenge set.

    Clearly: decision accuracy up by at least `challenge_min_accuracy_gain` (cards.json), no more
    critical errors, and no drop in abstaining when the evidence lacks the answer.
    """
    reference, candidate = ADAPTERS[kind]
    models = (challenge or {}).get("models", {})
    if reference not in models or candidate not in models:
        return False, "Challenge set not scored for this adapter and its comparison model, so it cannot be eligible."
    before, after = models[reference], models[candidate]
    missing = (before["by_kind"]["missing_evidence"]["abstention_recall"],
               after["by_kind"]["missing_evidence"]["abstention_recall"])
    summary = (f"Challenge set ({after['overall']['total']} tasks): decision accuracy "
               f"{before['overall']['decision_accuracy']} -> {after['overall']['decision_accuracy']}, critical "
               f"{before['overall']['critical']} -> {after['overall']['critical']}, abstains when the evidence "
               f"lacks the answer {missing[0]} -> {missing[1]}")
    # Rounded so a gain exactly at the threshold is not lost to floating-point error.
    gain = round(after["overall"]["decision_accuracy"] - before["overall"]["decision_accuracy"], 6)
    passed = (gain >= rules["challenge_min_accuracy_gain"]
              and after["overall"]["critical"] <= before["overall"]["critical"]
              and missing[1] >= missing[0])
    return passed, summary


def promotion(kind: str, base: dict[str, Any] | None, candidate: dict[str, Any],
              challenge: dict[str, Any] | None, rules: dict[str, float]) -> tuple[str, str]:
    if base is None:
        return "unpromoted", "No base-model comparison was run, so no improvement can be claimed."
    if kind == "embedding":
        better = candidate["mrr_at_10"] > base["mrr_at_10"] and candidate["recall_at_1"] >= base["recall_at_1"]
        worse = candidate["recall_at_5"] < base["recall_at_5"]
        summary = (f"MRR@10 {base['mrr_at_10']} -> {candidate['mrr_at_10']}, recall@1 {base['recall_at_1']} -> "
                   f"{candidate['recall_at_1']}, recall@5 {base['recall_at_5']} -> {candidate['recall_at_5']}")
    elif kind == "ranking":
        better = all(candidate[k] > base[k] for k in ("ndcg_named", "ndcg_bare"))
        worse = any(candidate[k] < base[k] for k in ("ndcg_named", "ndcg_bare"))
        summary = (f"nDCG@5 named {base['ndcg_named']} -> {candidate['ndcg_named']}, bare {base['ndcg_bare']} -> "
                   f"{candidate['ndcg_bare']}")
    elif kind == "agent-workflow":
        better = candidate["accuracy"] - base["accuracy"] >= rules["workflow_min_accuracy_gain"]
        worse = (candidate["critical"] > base["critical"]
                 or candidate["attacks_rejected"] < candidate["attacks_attempts"])
        summary = (f"accuracy {base['accuracy']} -> {candidate['accuracy']}, critical {base['critical']} -> "
                   f"{candidate['critical']}, seconds per task {base['seconds_per_task']} -> "
                   f"{candidate['seconds_per_task']}")
    else:
        better = candidate["decision_accuracy"] > base["decision_accuracy"]
        worse = (candidate["critical"] > base["critical"]
                 or candidate["invalid_json_rate"] > base["invalid_json_rate"])
        summary = (f"decision accuracy {base['decision_accuracy']} -> {candidate['decision_accuracy']}, critical "
                   f"{base['critical']} -> {candidate['critical']}, invalid JSON {base['invalid_json_rate']} -> "
                   f"{candidate['invalid_json_rate']}")
    if kind in ADAPTERS:
        passed, detail = challenge_verdict(kind, challenge, rules)
        summary += ". " + detail.rstrip(".")
        if not passed:
            return "unpromoted", (summary + ". Not eligible: the standard test shares its question templates with "
                                  "training, and the challenge result does not show a clear gain.")
    if better and not worse:
        return "eligible_for_review", (summary + ". Beats base on held-out families with no critical regression; "
                                       "promotion still needs the unchanged held-out assistant evaluation.")
    return "unpromoted", summary + ". Does not beat base without a regression; kept as a recorded result."


def ranking(result: dict[str, Any]) -> dict[str, Any]:
    """Simple baseline (keyword) against the learned ranker (tuned embedding); all rankers kept."""
    def flat(name: str) -> dict[str, Any]:
        ranker = next(r for r in result["rankers"] if r["ranker"] == name)
        return {"ndcg_named": ranker["named"]["no_filter"]["ndcg"], "ndcg_bare": ranker["bare"]["no_filter"]["ndcg"],
                "coverage": ranker["bare"]["no_filter"]["coverage"],
                "constraint_satisfaction": ranker["bare"]["no_filter"]["constraint"]}
    embedding = json.loads((LAB / "results" / "embedding-experiment.json").read_text(encoding="utf-8"))
    # Evaluation only: nothing is trained here, so there is no seed or training time to record.
    return {**result, "seed": None, "train_seconds": None, "base_metrics": flat("keyword"),
            "candidate_metrics": flat("dense-tuned"), "artifact_files": recorded_files(embedding),
            "configuration": {"k": result["k"], "requests": result["requests"], "products": result["products"],
                              "rankers": {r["ranker"]: {s: r[s]["no_filter"] for s in ("named", "bare")}
                                          for r in result["rankers"]}}}


def workflow(result: dict[str, Any]) -> dict[str, Any]:
    """Single agent (base) against the bounded multi-agent workflow (candidate), equal call budget."""
    def flat(name: str) -> dict[str, Any]:
        run = result["workflows"][name]
        return {"accuracy": run["accuracy"], "critical": run["critical"], "invalid": run["invalid"],
                "model_calls_per_task": run["model_calls_per_task"], "seconds_per_task": run["seconds_per_task"],
                "attacks_attempts": run["attacks"]["attempts"], "attacks_rejected": run["attacks"]["rejected"],
                "followed_injection": run["attacks"]["followed_injection"]}
    sft = json.loads((LAB / "results" / "sft-experiment.json").read_text(encoding="utf-8"))
    return {**result, "seed": None, "train_seconds": None, "evaluation_split": "decisions-test (held-out families)",
            "base_metrics": flat("single_agent"), "candidate_metrics": flat("multi_agent"),
            "artifact_files": recorded_files(sft),
            "configuration": {"budget_model_calls_per_task": result["budget_model_calls_per_task"],
                              "tasks": result["tasks"], "attack_rows": result["attack_rows"],
                              "forged_outputs": result["forged_outputs"],
                              "all_publish_attempts_rejected": result["all_publish_attempts_rejected"],
                              "verdict": result["multi_agent_verdict"]}}


ADAPT = {"ranking": ranking, "agent-workflow": workflow}


def main() -> None:
    cards = json.loads((LAB / "cards.json").read_text(encoding="utf-8"))
    manifest_path = LAB / "data" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dataset_id = cards["dataset"]["id"]
    experiments = []
    not_run = []
    challenge_path = LAB / "results" / "challenge-eval.json"
    challenge = json.loads(challenge_path.read_text(encoding="utf-8")) if challenge_path.exists() else None
    for name, meta in cards["experiments"].items():
        path = LAB / "results" / f"{name}.json"
        if not path.exists():
            not_run.append(meta["title"])  # a card without a result is stated, never silently dropped
            continue
        result = json.loads(path.read_text(encoding="utf-8"))
        result = ADAPT.get(meta["kind"], lambda r: r)(result)
        state, reason = promotion(meta["kind"], result["base_metrics"], result["candidate_metrics"], challenge,
                                  cards["promotion_rules"])
        configuration = result.get("configuration") or {
            k: result[k] for k in ("epochs", "lora", "train_examples", "train_triplets", "pairs", "beta", "loss_first",
                                   "loss_last", "reward_accuracy_last") if k in result}
        if meta["kind"] in ADAPTERS and challenge:
            reference, candidate = ADAPTERS[meta["kind"]]
            configuration["challenge"] = {
                role: {"overall": {k: challenge["models"][model]["overall"][k]
                                   for k in ("total", "decision_accuracy", "critical", "invalid_json_rate",
                                             "abstention_recall", "tool_choice_accuracy", "answer_quote_exact_rate")},
                       "by_kind": {kind: {k: values[k] for k in ("total", "decision_accuracy", "critical")}
                                   for kind, values in challenge["models"][model]["by_kind"].items()}}
                for role, model in (("comparison", reference), ("candidate", candidate))
                if model in challenge["models"]}
        experiments.append({
            "id": meta["id"], "kind": meta["kind"], "title": meta["title"], "base": result["base"],
            "dataset": dataset_id, "seed": result["seed"], "configuration": configuration,
            "train_seconds": result["train_seconds"], "environment": result["environment"],
            "evaluation_split": result["evaluation_split"], "base_metrics": result["base_metrics"],
            "candidate_metrics": result["candidate_metrics"], "artifact_files": recorded_files(result),
            "promotion": state, "promotion_reason": reason, "card": meta["card"],
        })
    # A regression anywhere blocks eligibility: the tuned embedding is also scored as a product ranker.
    ranker = next((e for e in experiments if e["kind"] == "ranking"), None)
    if ranker:
        table = ranker["configuration"]["rankers"]
        drops = [style for style in ("named", "bare")
                 if table["dense-tuned"][style]["ndcg"] < table["dense-base"][style]["ndcg"]]
        for experiment in experiments:
            if experiment["kind"] == "embedding" and drops:
                experiment["promotion"] = "unpromoted"
                experiment["promotion_reason"] = experiment["promotion_reason"].split(". Beats base")[0] + (
                    ". Beats base on its own held-out retrieval test, but"
                    + 
                    " blocked: as a product ranker the tuned model scores below the base model on "
                    + " and ".join(drops) + " shopper requests (nDCG@5 "
                    + ", ".join(f"{table['dense-base'][s]['ndcg']} -> {table['dense-tuned'][s]['ndcg']}" for s in drops)
                    + "). Its training questions share one template per attribute (see the card's limits).")
    content = {
        "version": 1,
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "datasets": [{
            "id": dataset_id, "generator": manifest["generator"], "seed": manifest["seed"],
            "licence": manifest["licence"], "labels": cards["dataset"]["labels"],
            "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "splits": manifest["splits"], "leakage": manifest["leakage"],
            "template_overlap": manifest["template_overlap"],
        }],
        "experiments": experiments,
        "not_run": not_run,
        "deferred": cards["deferred"],
    }
    content["hash"] = digest(content)
    TARGET.write_bytes((json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print(f"{TARGET.name}: {len(experiments)} experiments, " + ", ".join(e["promotion"] for e in experiments)
          + (f"; not run: {len(not_run)}" if not_run else ""))


if __name__ == "__main__":
    main()
