"""Model lab checks that need no model: dataset determinism and leakage, the publish-proof
simulator environment, the verifier agent, DPO pair construction and registry promotion rules."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[2] / "lab"
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from checks import expect  # noqa: E402


def test_dataset_is_deterministic_leak_free_and_matches_its_manifest(tmp_path: Path) -> None:
    import build_dataset

    data = build_dataset.build(20261211)
    expect(not any(build_dataset.leakage(data).values()), "no family or question crosses splits")
    expect(build_dataset.build(20261211) == data, "same seed, same dataset")
    expect(build_dataset.build(1) != data, "the seed matters")
    manifest = json.loads((LAB / "data" / "manifest.json").read_text(encoding="utf-8"))
    for name, entry in manifest["splits"].items():
        content = (LAB / "data" / f"{name}.jsonl").read_bytes()
        expect(b"\r\n" not in content, f"{name} uses LF line endings")
        expect(hashlib.sha256(content).hexdigest() == entry["sha256"], f"{name} matches its manifest hash")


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
    from publish_registry import promotion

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
    expect(
        promotion("sft-adapter", sft, {**sft, "decision_accuracy": 0.9, "critical": 4})[0] == "unpromoted",
        "more critical errors block eligibility even with higher accuracy",
    )
