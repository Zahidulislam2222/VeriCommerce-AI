"""Score the base model and each recorded adapter on the challenge set.

The standard test set shares its question templates with training, so a model can score well by
recognising the template. The challenge set (see build_dataset.py) uses held-out families with
wording never used in training, and familiar questions whose evidence lacks the answer, where
the correct decision is to abstain. Results are reported per kind; promotion rules read them.

Each adapter is loaded only after its files match the hashes recorded by the run that made it.
Finished models are kept in the result file, so a rerun only scores what is new.

Usage: python lab/eval_challenge.py [--only base,sft,dpo]
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from common import (
    ARTIFACTS, CACHE, DATA, RESULTS, Timer, environment, recorded_files, rows, sha256_file, verify, write_result,
)
from train_sft import BASE, evaluate, score

KINDS = ("new_wording", "missing_evidence", "new_unsupported", "new_live")
COUNTS = ("total", "invalid_json", "decision_correct", "critical", "answer_total", "answer_quote_exact",
          "answer_citation_exact", "abstain_total", "abstain_correct", "tool_total", "tool_correct")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default="base,sft,dpo")
    args = parser.parse_args()
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    sft = json.loads((RESULTS / "sft-experiment.json").read_text(encoding="utf-8"))
    revision = sft["base"]["revision"]
    challenge = rows("decisions-challenge")
    scope = {"revision": revision, "challenge_sha256": sha256_file(DATA / "decisions-challenge.jsonl"),
             "rows": len(challenge)}
    saved = RESULTS / "challenge-eval.json"
    result: dict[str, Any] = {"experiment": "challenge-eval", "scope": scope, "models": {}}
    if saved.exists():
        stored = json.loads(saved.read_text(encoding="utf-8"))
        if stored["scope"] == scope:
            result = stored
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=revision, cache_dir=str(CACHE))

    def base() -> Any:
        return AutoModelForCausalLM.from_pretrained(BASE, revision=revision, cache_dir=str(CACHE),
                                                    dtype=torch.float32, use_safetensors=True)

    def adapter(name: str) -> list[dict[str, str]]:
        files = recorded_files(json.loads((RESULTS / f"{name}-experiment.json").read_text(encoding="utf-8")))
        verify(ARTIFACTS / f"{name}-adapter", files)  # the bytes the recorded run produced, nothing else
        return files

    def sft_model() -> Any:
        return PeftModel.from_pretrained(base(), str(ARTIFACTS / "sft-adapter"))

    def dpo_model() -> Any:
        # The DPO adapter was trained on top of the merged SFT policy.
        return PeftModel.from_pretrained(sft_model().merge_and_unload(), str(ARTIFACTS / "dpo-adapter"))

    loaders = {"base": (base, None), "sft": (sft_model, "sft"), "dpo": (dpo_model, "dpo")}
    for name in [n.strip() for n in args.only.split(",") if n.strip()]:
        build, recorded = loaders[name]
        if recorded and not (RESULTS / f"{recorded}-experiment.json").exists():
            print(f"{name}: no recorded run yet, skipped")
            continue
        files = adapter(recorded) if recorded else []
        if name == "dpo":
            adapter("sft")
        identity = sha256_file(RESULTS / f"{recorded}-experiment.json") if recorded else revision
        if result["models"].get(name, {}).get("identity") == identity:
            print(f"{name}: already scored for this artifact")
            continue
        model = build()
        by_kind = {}
        with Timer() as timer:
            for kind in KINDS:
                by_kind[kind] = evaluate(model, tokenizer, [r for r in challenge if r["kind"] == kind])
        overall = score({key: sum(by_kind[kind][key] for kind in KINDS) for key in COUNTS})
        result["models"][name] = {"identity": identity, "artifact_files": files, "seconds": timer.seconds,
                                  "overall": overall, "by_kind": by_kind}
        result["environment"] = environment()
        write_result("challenge-eval", result)  # saved after each model: a long run is never lost
        print(name, json.dumps({k: overall[k] for k in ("decision_accuracy", "critical", "abstention_recall")}))


if __name__ == "__main__":
    main()
