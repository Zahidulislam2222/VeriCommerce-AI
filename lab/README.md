# Model lab (Phase 7)

Offline, CPU-only training experiments. Nothing here is used by the running application: the
assistant keeps its verified retrieval route, and the API only *reads* the registry this lab
publishes (`GET /api/model-registry`). Weights and downloaded base models stay in the ignored
`lab/artifacts/` and `lab/cache/`; their SHA-256 manifests are tracked in the registry.

## Data

`build_dataset.py` writes a fictional catalog (64 product families, 4 categories) and labels it
by construction, from a seed. No merchant, store or account data is used and nothing is
uploaded. Splits are by product family (40/12/12), with leakage checks for families and
question text across splits. Output: `data/*.jsonl` and `data/manifest.json` (row counts,
per-file SHA-256, leakage counts).

## Reproduce (WSL, from `lab/`)

```bash
export PYTHONPATH=~/.cache/vc-lab-pkgs HF_HOME="$PWD/cache/hf" HF_HUB_DISABLE_TELEMETRY=1 OMP_NUM_THREADS=6
python3 build_dataset.py              # deterministic; same seed -> identical hashes
python3 train_embedding.py            # bge-small + hard negatives; base vs tuned on held-out families
python3 train_sft.py                  # Qwen2.5-0.5B-Instruct LoRA; base vs adapter on held-out families
python3 publish_registry.py           # writes backend/data/model_registry.json (hash-verified by the API)
```

Base models are resolved to an immutable hub commit and their declared licence at run time
(`common.pinned`), loaded as safetensors without remote code, and every result records the
seed, configuration, wall time and hardware (`results/*.json`).

## Promotion

`publish_registry.py` computes the state; it never asserts one. `eligible_for_review` means
the candidate beat its base on held-out families with no critical regression (for the adapter:
no increase in answering when it should abstain or call the tool, and no increase in invalid
JSON). `promoted` additionally needs the unchanged held-out assistant evaluation, and the API
refuses a registry that records it. Failing to improve is a recorded result, not a failure.

Deferred: human annotation review and a disagreement queue (no human labels exist yet), a
candidate inference route on the shared server (no measured CPU headroom), and publishing
weights (owner decision, Phase 10). Model cards: `cards.json`.
