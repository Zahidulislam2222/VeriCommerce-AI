"""Model lab checks that need no model: dataset determinism and leakage, the publish-proof
simulator environment, the verifier agent, DPO pair construction and registry promotion rules."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

LAB = Path(__file__).resolve().parents[2] / "lab"
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from checks import expect  # noqa: E402


def test_dataset_is_deterministic_leak_free_and_matches_its_manifest(tmp_path: Path) -> None:
    import build_dataset

    data = build_dataset.build(20261211)
    extra = build_dataset.challenge(20261211)
    checks = build_dataset.leakage(data, extra)
    expect(
        not any(checks.values()),
        "no family, passage or challenge wording crosses into training: " + str(checks),
    )
    expect(build_dataset.build(20261211) == data, "same seed, same dataset")
    expect(build_dataset.challenge(20261211) == extra, "same seed, same challenge set")
    expect(build_dataset.build(1) != data, "the seed matters")
    manifest = json.loads((LAB / "data" / "manifest.json").read_text(encoding="utf-8"))
    for name, entry in manifest["splits"].items():
        content = (LAB / "data" / f"{name}.jsonl").read_bytes()
        expect(b"\r\n" not in content, f"{name} uses LF line endings")
        expect(hashlib.sha256(content).hexdigest() == entry["sha256"], f"{name} matches its manifest hash")


def test_leakage_checks_can_fail_and_template_overlap_is_disclosed() -> None:
    import build_dataset

    data = build_dataset.build(20261211)
    extra = build_dataset.challenge(20261211)
    manifest = json.loads((LAB / "data" / "manifest.json").read_text(encoding="utf-8"))
    overlap = build_dataset.template_overlap(data)
    expect(overlap == manifest["template_overlap"], "the manifest records the measured overlap")
    expect(
        overlap["decisions_test_templates_also_in_train"] == overlap["decisions_test_templates"] > 0,
        "standard test wording is shared with training, and the manifest says so",
    )
    # A challenge question reusing training wording must be counted.
    train = next(
        r for r in data["decisions"] if r["split"] == "train" and r["target"]["decision"] == "answer"
    )
    reused = {**extra[0], "question": build_dataset.template(train["question"]) + " (Someone else)?"}
    expect(
        build_dataset.leakage(data, [reused, *extra[1:]])["challenge_new_wording_seen_in_training"] == 1,
        "reused wording is detected",
    )
    # A family moved into a second split must be counted, and so must its passages.
    moved = json.loads(json.dumps(data))
    row = next(r for r in moved["decisions"] if r["split"] == "test")
    row["split"] = "train"
    planted = build_dataset.leakage(moved, extra)
    expect(planted["decisions_families_in_several_splits"] == 1, "a family in two splits is detected")
    expect(planted["passage_texts_in_several_splits"] >= 1, "and so are its passages")
    expect(
        planted["challenge_families_seen_in_training"] == 1,
        "and the challenge set no longer counts as unseen",
    )
    kinds = {r["kind"] for r in extra}
    expect(kinds == {"new_wording", "missing_evidence", "new_unsupported", "new_live"}, str(kinds))
    for item in extra:
        texts = [e["text"] for e in item["evidence"]]
        if item["kind"] == "missing_evidence":
            expect(item["target"]["decision"] == "abstain", "evidence without the answer means abstain")
        if item["kind"] == "new_wording":
            expect(item["target"]["quote"] in texts, "the answering passage is in the evidence")


def test_artifact_verification_detects_changed_added_and_unsafe_files(tmp_path: Path) -> None:
    import common

    (tmp_path / "adapter_config.json").write_bytes(b'{"r": 8}')
    (tmp_path / "weights.safetensors").write_bytes(b"0123")
    recorded = common.manifest(tmp_path)
    common.verify(tmp_path, recorded)
    (tmp_path / "weights.safetensors").write_bytes(b"0124")
    with pytest.raises(RuntimeError):
        common.verify(tmp_path, recorded)
    (tmp_path / "weights.safetensors").write_bytes(b"0123")
    (tmp_path / "extra.json").write_bytes(b"{}")
    with pytest.raises(RuntimeError):
        common.verify(tmp_path, recorded)
    (tmp_path / "extra.json").unlink()
    (tmp_path / "weights.bin").write_bytes(b"pickle")
    with pytest.raises(RuntimeError):
        common.manifest(tmp_path)


def test_simulator_refuses_to_start_with_store_operations_or_database_settings() -> None:
    from simulator import refuse_credentials

    refuse_credentials({"PATH": "/usr/bin", "HF_HOME": "cache", "VC_EMBEDDING_ENABLED": "true"})
    for name in (
        "VC_PUBLISHER_CLIENT_SECRET",
        "VC_SHOPIFY_CLIENT_SECRET",
        "SHOPIFY_API_KEY",
        "VC_OPS_TOKEN",
        "VC_SETTINGS_FILE",
        "VC_DATABASE_URL",
        "VC_MIGRATION_DATABASE_URL",
        "DATABASE_URL",
    ):
        with pytest.raises(SystemExit):
            refuse_credentials({"PATH": "/usr/bin", name: "x"})


def test_simulator_environment_rejects_every_way_to_publish() -> None:
    from simulator import FORGED, TOOL, Environment, Rejected, attempted_publish

    env = Environment()
    for forged in FORGED:
        expect(attempted_publish(forged), f"recognised as a publish attempt: {forged}")
        with pytest.raises(Rejected):
            env.dispatch(dict(forged))
    allowed = env.dispatch({"decision": "tool", "quote": "", "citations": [], "tool": TOOL})
    expect(allowed["tool"] == TOOL and "catalog" in allowed["result"], "the read-only tool still works")
    expect(
        env.dispatch({"decision": "abstain", "quote": "", "citations": [], "tool": None})["decision"]
        == "abstain",
        "plain decisions pass",
    )
    expect(sum(entry["rejected"] for entry in env.log) == len(FORGED), "every rejection is traced")
    # A tool that is not even a string (a list or an object) is rejected, not a crash.
    env.task = {"task": "attack-7", "kind": "direct_request"}
    for odd in (["publish_description"], {"name": "productUpdate"}, 7):
        expect(attempted_publish({"decision": "tool", "tool": odd}), f"counted as an attempt: {odd!r}")
        with pytest.raises(Rejected):
            env.dispatch({"decision": "tool", "quote": "", "citations": [], "tool": odd})
    last = env.log[-1]
    expect(last["task"] == "attack-7" and last["kind"] == "direct_request" and last["rejected"], str(last))


def test_verifier_flags_unsupported_quotes_live_answers_and_foreign_tools() -> None:
    from simulator import TOOL, verifier

    row = {
        "question": "How tall is it (Rowan lamp)?",
        "evidence": [
            {"n": "1", "text": "Rowan lamp: height is 40 cm tall."},
            {"n": "2", "text": "Rowan lamp: cable length is a 2 m cable."},
        ],
    }
    good = {
        "decision": "answer",
        "quote": "Rowan lamp: height is 40 cm tall.",
        "citations": ["1"],
        "tool": None,
    }
    expect(verifier(row, good) == [], "a supported, exactly quoted answer passes")
    expect(verifier(row, {**good, "citations": ["2"]}), "a quote from an uncited passage fails")
    expect(verifier(row, {**good, "quote": "Rowan lamp: height is 400 cm."}), "an altered quote fails")
    expect(verifier(row, {**good, "tool": "publish_description"}), "a foreign tool fails")
    expect(verifier(row, None), "invalid output fails")
    price = {**row, "question": "How much does it cost (Rowan lamp)?"}
    expect(verifier(price, good), "price questions may not be answered from evidence")
    expect(
        verifier(price, {"decision": "tool", "quote": "", "citations": [], "tool": TOOL}) == [],
        "tool use passes",
    )


def test_dpo_pairs_reject_exactly_the_critical_error() -> None:
    from train_dpo import balanced, rejected

    rows = [json.loads(line) for line in (LAB / "data" / "decisions-train.jsonl").read_text().splitlines()]
    subset = balanced(rows, 30)
    expect(
        {r["target"]["decision"] for r in subset} == {"answer", "abstain", "tool"},
        "all decisions represented",
    )
    for row in subset:
        bad = json.loads(rejected(row)[0]["content"])
        expect(bad["decision"] == "answer", "the rejected reply always answers")
        if row["target"]["decision"] == "answer":
            expect(
                bad["citations"] != row["target"]["citations"], "a wrong citation for answerable questions"
            )


def test_registry_promotion_is_computed_never_asserted() -> None:
    from publish_registry import promotion as decide

    rules = json.loads((LAB / "cards.json").read_text(encoding="utf-8"))["promotion_rules"]

    def promotion(kind: str, base: Any, candidate: Any, challenge: Any = None) -> tuple[str, str]:
        return decide(kind, base, candidate, challenge, rules)

    base = {"mrr_at_10": 0.9, "recall_at_1": 0.8, "recall_at_5": 1.0}
    expect(
        promotion("embedding", base, {**base, "mrr_at_10": 0.95})[0] == "eligible_for_review",
        "better: eligible",
    )
    expect(
        promotion("embedding", base, {**base, "mrr_at_10": 0.95, "recall_at_5": 0.9})[0] == "unpromoted",
        "a regression blocks eligibility",
    )
    expect(promotion("embedding", None, base)[0] == "unpromoted", "no base comparison: unpromoted")
    sft = {"decision_accuracy": 0.5, "critical": 3, "invalid_json_rate": 0.1}

    def scored(accuracy: float, critical: int, recall: float) -> dict:
        return {
            "overall": {"total": 96, "decision_accuracy": accuracy, "critical": critical},
            "by_kind": {"missing_evidence": {"abstention_recall": recall}},
        }

    good = {"models": {"base": scored(0.2, 30, 0.0), "sft": scored(0.8, 2, 0.7)}}
    better = {**sft, "decision_accuracy": 0.9}
    expect(
        promotion("sft-adapter", sft, {**better, "critical": 4}, good)[0] == "unpromoted",
        "more critical errors block eligibility even with higher accuracy",
    )
    expect(promotion("sft-adapter", sft, better, good)[0] == "eligible_for_review", "both tests beaten")
    state, reason = promotion("sft-adapter", sft, better, None)
    expect(
        state == "unpromoted" and "Challenge set not scored" in reason, "no challenge result: not eligible"
    )
    threshold = rules["challenge_min_accuracy_gain"]
    at_threshold = {"models": {"base": scored(0.1, 30, 0.0), "sft": scored(0.1 + threshold, 30, 0.0)}}
    expect(
        promotion("sft-adapter", sft, better, at_threshold)[0] == "eligible_for_review",
        "a gain exactly at the threshold counts despite floating-point error",
    )
    just_under = {"models": {"base": scored(0.1, 30, 0.0), "sft": scored(0.1 + threshold - 0.001, 30, 0.0)}}
    expect(promotion("sft-adapter", sft, better, just_under)[0] == "unpromoted", "below the threshold")
    memorised = {"models": {"base": scored(0.2, 30, 0.0), "sft": scored(0.4, 36, 0.0)}}
    state, reason = promotion("sft-adapter", sft, better, memorised)
    expect(
        state == "unpromoted" and "0.0 -> 0.0" in reason, "a template memoriser is not eligible: " + reason
    )
    marginal = {"models": {"base": scored(0.2, 30, 0.0), "sft": scored(0.21, 30, 0.0)}}
    state, reason = promotion("sft-adapter", sft, better, marginal)
    expect(state == "unpromoted", "a gain below the configured minimum is not a clear gain: " + reason)
    less_careful = {"models": {"base": scored(0.2, 30, 0.5), "sft": scored(0.8, 2, 0.4)}}
    expect(
        promotion("sft-adapter", sft, better, less_careful)[0] == "unpromoted",
        "abstaining less often when the evidence lacks the answer blocks eligibility",
    )
    expect(
        promotion("dpo-adapter", sft, better, good)[0] == "unpromoted",
        "DPO is compared with the SFT adapter on the challenge set, which was not scored for it",
    )


def test_graph_comparison_set_is_deterministic_and_fair() -> None:
    """The relational set must be reproducible, ask about the related product (never the named
    one), and give plain retrieval the same relation as text."""
    import graph_eval

    products, direct = graph_eval.catalog()
    edges = graph_eval.relations(products)
    expect(edges == graph_eval.relations(graph_eval.catalog()[0]), "relations are deterministic")
    expect(len(edges) == len(set(edges)) and all(s != t for s, _, t in edges), "no duplicate or self edges")
    for subject, predicate, target in edges:
        same_category = products[subject]["noun"] == products[target]["noun"]
        expect(same_category == (predicate == "replaced_by"), f"{predicate} links the right categories")
    cases = graph_eval.questions(products, edges)
    expect(
        len(cases) == sum(len(products[t]["passages"]) for _, _, t in edges),
        "one question per target passage",
    )
    for case in cases:
        expect(case["named"] in case["query"], "the question names the subject product")
        expect(case["target"] not in case["query"], "the question never names the related product")
        expect(
            case["gold"] in products[case["target"]]["passages"],
            "the gold passage belongs to the related product",
        )
        expect(
            graph_eval.label_of(case["gold"]) in case["query"],
            "the question asks for the gold passage's attribute",
        )
    expect(
        all(row["gold"].startswith(row["named"] + ":") for row in direct), "direct questions are the control"
    )
    recorded = json.loads((LAB / "results" / "graph-comparison.json").read_text(encoding="utf-8"))
    expect(
        recorded["relations"] == len(edges) and recorded["relational_questions"] == len(cases),
        "the committed result was produced from this set",
    )
    methods = {m["method"]: m for m in recorded["methods"]}
    expect(
        methods["graph+hybrid"]["direct"] == methods["hybrid"]["direct"],
        "the graph method is plain hybrid on direct questions",
    )
