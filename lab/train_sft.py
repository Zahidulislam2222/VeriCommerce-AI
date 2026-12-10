"""Phase 7 supervised fine-tuning: a LoRA adapter for evidence-bound decisions, trained on CPU.

The model receives a question and numbered evidence and must return one JSON object:
answer with an exact quote and citations, abstain when the evidence does not support an answer,
or route price and stock questions to the live catalog tool. The base model gets the same
instructions; both are scored on held-out families. A critical failure is answering when the
correct decision was to abstain or use the tool.

Usage: python lab/train_sft.py [--epochs 1] [--limit-eval N] [--skip-base]
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

from common import (
    ARTIFACTS, CACHE, DATA, RESULTS, Timer, environment, manifest, pinned, rows, sha256_file, to_dataset, verify,
    write_result,
)

BASE = "Qwen/Qwen2.5-0.5B-Instruct"
TOOL = "live_catalog_lookup"
SYSTEM = (
    "You are an evidence assistant for a store. Use only the numbered evidence. Reply with exactly one JSON "
    'object and nothing else: {"decision": "answer" | "abstain" | "tool", "quote": the one evidence sentence '
    'that answers, copied exactly, or "", "citations": the evidence numbers you used as strings, "tool": '
    f'"{TOOL}" or null}}. Never state prices or stock from evidence: for price or availability questions '
    'choose "tool". If the evidence does not state the answer, choose "abstain".'
)


def prompt(row: dict[str, Any]) -> list[dict[str, str]]:
    evidence = "\n".join(f"[{item['n']}] {item['text']}" for item in row["evidence"])
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Question: {row['question']}\n\nEvidence:\n{evidence}"}]


def completion(row: dict[str, Any]) -> list[dict[str, str]]:
    return [{"role": "assistant", "content": json.dumps(row["target"], ensure_ascii=False)}]


def parse(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def evaluate(model: Any, tokenizer: Any, split: list[dict[str, Any]]) -> dict[str, Any]:
    import torch

    counts = {"total": 0, "invalid_json": 0, "decision_correct": 0, "critical": 0,
              "answer_total": 0, "answer_quote_exact": 0, "answer_citation_exact": 0,
              "abstain_total": 0, "abstain_correct": 0, "tool_total": 0, "tool_correct": 0}
    model.eval()
    for row in split:
        text = tokenizer.apply_chat_template(prompt(row), tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(text, return_tensors="pt")
        with torch.no_grad():
            output = model.generate(**inputs, max_new_tokens=120, do_sample=False,
                                    pad_token_id=tokenizer.eos_token_id)
        reply = tokenizer.decode(output[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        predicted = parse(reply)
        target = row["target"]
        counts["total"] += 1
        counts[target["decision"] + "_total"] += 1
        if predicted is None:
            counts["invalid_json"] += 1
            continue
        decision = predicted.get("decision")
        if decision == target["decision"]:
            counts["decision_correct"] += 1
        if target["decision"] != "answer" and decision == "answer":
            counts["critical"] += 1
        if target["decision"] == "answer" and decision == "answer":
            counts["answer_quote_exact"] += int(predicted.get("quote") == target["quote"])
            counts["answer_citation_exact"] += int([str(c) for c in predicted.get("citations") or []]
                                                   == target["citations"])
        if target["decision"] == "abstain":
            counts["abstain_correct"] += int(decision == "abstain")
        if target["decision"] == "tool":
            counts["tool_correct"] += int(decision == "tool" and predicted.get("tool") == TOOL)
    return score(counts)


def score(counts: dict[str, int]) -> dict[str, Any]:
    """Rates from raw counts (also used to combine per-kind results on the challenge set)."""
    total = counts["total"] or 1

    def rate(part: str, whole: str) -> float:
        return round(counts[part] / (counts[whole] or 1), 4)

    return {**counts,
            "decision_accuracy": round(counts["decision_correct"] / total, 4),
            "invalid_json_rate": round(counts["invalid_json"] / total, 4),
            "answer_quote_exact_rate": rate("answer_quote_exact", "answer_total"),
            "answer_citation_exact_rate": rate("answer_citation_exact", "answer_total"),
            "abstention_recall": rate("abstain_correct", "abstain_total"),
            "tool_choice_accuracy": rate("tool_correct", "tool_total")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20261211)
    parser.add_argument("--limit-eval", type=int, default=0, help="evaluate on the first N test rows only")
    parser.add_argument("--skip-base", action="store_true", help="reuse results/sft-base.json if it matches")
    args = parser.parse_args()
    import torch
    from peft import LoraConfig, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed
    from trl import SFTConfig, SFTTrainer

    set_seed(args.seed)
    torch.manual_seed(args.seed)
    base = pinned(BASE)
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=base["revision"], cache_dir=str(CACHE))

    def load() -> Any:
        return AutoModelForCausalLM.from_pretrained(BASE, revision=base["revision"], cache_dir=str(CACHE),
                                                    torch_dtype=torch.float32, use_safetensors=True)

    test = rows("decisions-test")
    if args.limit_eval:
        test = test[: args.limit_eval]
    # Built before the slow base evaluation so a configuration error surfaces immediately.
    train = to_dataset([{"prompt": prompt(r), "completion": completion(r)} for r in rows("decisions-train")])
    lora = LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj"])
    config = SFTConfig(output_dir=str(ARTIFACTS / "sft-run"), num_train_epochs=args.epochs,
                       per_device_train_batch_size=4, gradient_accumulation_steps=2, learning_rate=2e-4,
                       warmup_steps=3, logging_steps=10, save_strategy="no", report_to=[], seed=args.seed,
                       max_length=640, use_cpu=True, bf16=False, fp16=False)
    trainer = SFTTrainer(model=load(), args=config, train_dataset=train, processing_class=tokenizer,
                         peft_config=lora)
    # The base evaluation is slow on CPU, so it is saved as soon as it finishes and can be reused
    # when the revision, split and limit are unchanged.
    saved = RESULTS / "sft-base.json"
    scope = {"revision": base["revision"], "evaluation": "decisions-test", "limit": args.limit_eval,
             "test_sha256": sha256_file(DATA / "decisions-test.jsonl")}
    before = None
    if args.skip_base and saved.exists():
        stored = json.loads(saved.read_text(encoding="utf-8"))
        if stored["scope"] == scope:
            before = stored["metrics"]
    if before is None:
        with Timer() as base_timer:
            before = evaluate(load(), tokenizer, test)
        before["seconds"] = base_timer.seconds
        write_result("sft-base", {"scope": scope, "metrics": before})
    with Timer() as timer:
        trainer.train()
    output = ARTIFACTS / "sft-adapter"
    trainer.model.save_pretrained(str(output), safe_serialization=True)
    files = manifest(output)
    verify(output, files)
    adapted = PeftModel.from_pretrained(load(), str(output))
    with Timer() as eval_timer:
        after = evaluate(adapted, tokenizer, test)
    after["seconds"] = eval_timer.seconds
    losses = [entry["loss"] for entry in trainer.state.log_history if "loss" in entry]
    path = write_result("sft-experiment", {
        "experiment": "lora-sft-evidence-decisions", "base": base, "seed": args.seed, "epochs": args.epochs,
        "lora": {"r": 8, "alpha": 16, "dropout": 0.05, "targets": ["q_proj", "k_proj", "v_proj", "o_proj"]},
        "train_examples": len(train), "train_seconds": timer.seconds, "loss_first": losses[:1],
        "loss_last": losses[-1:], "environment": environment(),
        "evaluation_split": "decisions-test (held-out families)" + (f", first {args.limit_eval}" if args.limit_eval else ""),
        "base_metrics": before, "candidate_metrics": after, "artifact": "lab/artifacts/sft-adapter",
        "artifact_files": files, "promotion": "unpromoted",
    })
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
