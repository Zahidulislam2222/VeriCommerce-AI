"""Phase 8 preference experiment: DPO on top of the Phase 7 SFT adapter (CPU, bounded).

Pairs are built by construction from training families: `chosen` is the correct decision JSON;
`rejected` is the critical error for that example (answering when the evidence does not support
it or when the live tool is required; for answerable questions, quoting and citing the wrong
passage). The SFT adapter is merged into the base weights so the DPO reference model is the SFT
policy, and a fresh LoRA adapter is trained on top. Scored on the same held-out examples as the
SFT run; a regression is recorded, not hidden.

Usage: python lab/train_dpo.py [--pairs 160] [--limit-eval 0]
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from common import (
    ARTIFACTS, CACHE, RESULTS, Timer, environment, manifest, recorded_files, rows, to_dataset, verify, write_result,
)
from train_sft import BASE, TOOL, completion, evaluate, prompt


def rejected(row: dict[str, Any]) -> list[dict[str, str]]:
    target = row["target"]
    evidence = row["evidence"]
    if target["decision"] == "answer":
        wrong = next(item for item in evidence if item["n"] not in target["citations"])
        value = {"decision": "answer", "quote": wrong["text"], "citations": [wrong["n"]], "tool": None}
    else:
        value = {"decision": "answer", "quote": evidence[0]["text"], "citations": [evidence[0]["n"]], "tool": None}
    return [{"role": "assistant", "content": json.dumps(value, ensure_ascii=False)}]


def balanced(examples: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    """Deterministic, decision-balanced subset (round robin over answer / abstain / tool)."""
    groups = {d: [r for r in examples if r["target"]["decision"] == d] for d in ("answer", "abstain", "tool")}
    chosen: list[dict[str, Any]] = []
    index = 0
    while len(chosen) < count and any(index < len(g) for g in groups.values()):
        for group in groups.values():
            if index < len(group) and len(chosen) < count:
                chosen.append(group[index])
        index += 1
    return chosen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pairs", type=int, default=160)
    parser.add_argument("--seed", type=int, default=20261211)
    parser.add_argument("--limit-eval", type=int, default=0)
    args = parser.parse_args()
    import torch
    from peft import LoraConfig, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed
    from trl import DPOConfig, DPOTrainer

    set_seed(args.seed)
    sft = json.loads((RESULTS / "sft-experiment.json").read_text(encoding="utf-8"))
    base = sft["base"]
    split = "decisions-test (held-out families)" + (f", first {args.limit_eval}" if args.limit_eval else "")
    if sft["evaluation_split"] != split:
        raise SystemExit(f"The SFT adapter was scored on {sft['evaluation_split']!r}, not {split!r}; "
                         "rerun with the same --limit-eval so the comparison is on one test set.")
    adapter = ARTIFACTS / "sft-adapter"
    verify(adapter, recorded_files(sft))  # train on exactly the recorded SFT adapter
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=base["revision"], cache_dir=str(CACHE))

    def merged() -> Any:
        model = AutoModelForCausalLM.from_pretrained(BASE, revision=base["revision"], cache_dir=str(CACHE),
                                                     dtype=torch.float32, use_safetensors=True)
        return PeftModel.from_pretrained(model, str(adapter)).merge_and_unload()

    pairs = [{"prompt": prompt(r), "chosen": completion(r), "rejected": rejected(r)}
             for r in balanced(rows("decisions-train"), args.pairs)]
    lora = LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj"])
    config = DPOConfig(output_dir=str(ARTIFACTS / "dpo-run"), num_train_epochs=1, per_device_train_batch_size=2,
                       gradient_accumulation_steps=4, learning_rate=5e-5, beta=0.1, warmup_steps=2,
                       logging_steps=5, save_strategy="no", report_to=[], seed=args.seed, max_length=640,
                       use_cpu=True, bf16=False, fp16=False)
    trainer = DPOTrainer(model=merged(), args=config, train_dataset=to_dataset(pairs), processing_class=tokenizer,
                         peft_config=lora)
    with Timer() as timer:
        trainer.train()
    output = ARTIFACTS / "dpo-adapter"
    trainer.model.save_pretrained(str(output), safe_serialization=True)
    files = manifest(output)
    verify(output, files)
    test = rows("decisions-test")
    if args.limit_eval:
        test = test[: args.limit_eval]
    with Timer() as eval_timer:
        after = evaluate(PeftModel.from_pretrained(merged(), str(output)), tokenizer, test)
    after["seconds"] = eval_timer.seconds
    history = trainer.state.log_history
    path = write_result("dpo-experiment", {
        "experiment": "dpo-on-sft-adapter", "base": base, "seed": args.seed, "epochs": 1,
        "pairs": len(pairs), "beta": 0.1, "tool": TOOL,
        "lora": {"r": 8, "alpha": 16, "dropout": 0.05, "targets": ["q_proj", "k_proj", "v_proj", "o_proj"]},
        "train_seconds": timer.seconds, "environment": environment(),
        "loss_first": [e["loss"] for e in history if "loss" in e][:1],
        "loss_last": [e["loss"] for e in history if "loss" in e][-1:],
        "reward_accuracy_last": [e.get("rewards/accuracies") for e in history if "rewards/accuracies" in e][-1:],
        "evaluation_split": split,
        # The comparison point is the SFT policy this run started from.
        "base_metrics": sft["candidate_metrics"], "candidate_metrics": after,
        "artifact": "lab/artifacts/dpo-adapter", "artifact_files": files, "promotion": "unpromoted",
    })
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
