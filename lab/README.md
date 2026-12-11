# Model lab (Phase 7)

Offline, CPU-only training experiments. Nothing here is used by the running application: the
assistant keeps its verified retrieval route, and the API only *reads* the registry this lab
publishes (`GET /api/model-registry`). Weights and downloaded base models stay in the ignored
`lab/artifacts/` and `lab/cache/`; their SHA-256 manifests are tracked in the registry.

## Data

`build_dataset.py` writes a fictional catalog (64 product families, 4 categories) and labels it
by construction, from a seed. No merchant, store or account data is used and nothing is
uploaded. Splits are by product family (40/12/12). Checks that must be zero: a family or a
passage in two splits, and challenge wording or families seen in training.

Question *templates* repeat across the standard splits (every test template also occurs in
training; the manifest records the count), so the standard test measures new products, not
new wording. `decisions-challenge.jsonl` (96 tasks on held-out families) measures what it
cannot: wording never used in training, unsupported and live-price questions in new words, and
familiar questions whose evidence does not contain the answer, where the correct decision is
to abstain. Output: `data/*.jsonl` and `data/manifest.json` (row counts, per-file SHA-256,
leakage counts, template overlap).

## Reproduce (WSL, from `lab/`)

```bash
export PYTHONPATH=~/.cache/vc-lab-pkgs HF_HOME="$PWD/cache/hf" HF_HUB_DISABLE_TELEMETRY=1 OMP_NUM_THREADS=6
python3 build_dataset.py              # deterministic; same seed -> identical hashes
python3 train_embedding.py            # bge-small + hard negatives; base vs tuned on held-out families
python3 rank_eval.py                  # keyword / base dense / tuned dense / hybrid as product rankers
python3 graph_eval.py                 # graph-backed versus plain hybrid retrieval on relational questions
python3 train_sft.py                  # Qwen2.5-0.5B-Instruct LoRA; base vs adapter on held-out families
python3 train_dpo.py                  # DPO on the merged SFT adapter; compared with the SFT adapter
python3 simulator.py                  # single vs verifier workflow in a tool environment with no publish tool
python3 eval_challenge.py             # base and each adapter on the challenge set, per kind
python3 publish_registry.py           # writes backend/data/model_registry.json (integrity-checked by the API)
```

The committed results record the threads each run actually used (four; two for the ranker
comparison). At that setting the fine-tune takes about 70 minutes plus about 20 minutes for each
evaluation of the 156-task test set. `simulator.py` refuses to start if store, operations or
database settings are present in its environment.

Base models are resolved to an immutable hub commit and their declared licence at run time
(`common.pinned`), loaded as safetensors without remote code, and every result records the
seed, configuration, wall time and hardware (`results/*.json`).

## Promotion

`publish_registry.py` computes the state; it never asserts one. `eligible_for_review` means
the candidate beat its base on held-out families with no critical regression (for the adapter:
no increase in answering when it should abstain or call the tool, and no increase in invalid
JSON). A decision adapter must also clearly beat its comparison model on the challenge set:
decision accuracy up by at least `promotion_rules.challenge_min_accuracy_gain` in `cards.json`,
no more critical errors, and no drop in abstaining when the evidence lacks the answer. Without a
challenge result it stays `unpromoted`. The tuned embedding is also
scored as a product ranker, and a drop there blocks it. A card with no result is listed as
not run. `promoted` additionally needs the unchanged held-out assistant evaluation, and the API
refuses a registry that records it. Failing to improve is a recorded result, not a failure.

Deferred: human annotation review and a disagreement queue (no human labels exist yet), a
candidate inference route on the shared server (no measured CPU headroom), and publishing
weights (owner decision, Phase 10). Model cards: `cards.json`.

## Results (2026-12-11, local CPU, generated data)

| Experiment | Standard test | Challenge set (96 tasks) | State |
|---|---|---|---|
| Embedding fine-tune (bge-small, hard negatives) | MRR@10 0.984 → 1.0 | As a product ranker nDCG@5 0.946 → 0.683 | Unpromoted: worse as a ranker |
| Ranker comparison | Hybrid keyword + base embedding best | | Recorded; the served hybrid already uses it |
| Decision adapter (Qwen2.5-0.5B, LoRA SFT) | Accuracy 0.199 → 0.917, critical 27 → 1 | Accuracy 0.135 → 0.594, critical 31 → 4, abstains on missing evidence 0.0 → 0.31 | Eligible for review: not served; needs the unchanged held-out assistant evaluation |
| Preference tuning (DPO on the SFT adapter, 160 pairs) | Accuracy 0.917 → 0.558, tool choice 0.75 → 1.0 | Accuracy 0.594 → 0.219 | Unpromoted: it learned to call the tool and stopped answering |
| Single versus two-agent workflow (simulator) | 0.896 both, 0 critical, every forged publish rejected | | Unpromoted: no gain at 1.28× the time |

The standard test shares every question template with training, so the challenge column is the
better estimate. On the 36 missing-evidence challenge tasks the SFT adapter abstains on only 11
(31%) and makes one critical error; the other 24 get a wrong decision. That is why it is not used
by the assistant.

### Graph-backed versus plain hybrid retrieval

`graph_eval.py` answers the roadmap's Phase 5 question on generated data: 24 products, 36 typed
relations (`replaced_by`, `pairs_with`), 144 relational questions that name one product and ask
about the related one, and the dataset's 192 direct questions as a control. Every relation also
exists as a text passage, so plain retrieval has the same information.

| Method | Relational recall@1 | Relational recall@5 | Direct recall@1 |
|---|---|---|---|
| Keyword | 0.014 | 0.292 | 0.667 |
| Dense (bge-small) | 0.0 | 0.181 | 0.943 |
| Hybrid | 0.014 | 0.222 | 0.958 |
| Two-pass hybrid (follow the best relation passage) | 0.014 | 0.604 | 0.464 |
| Graph + hybrid (follow the typed edge, then rank) | 1.0 | 1.0 | 0.958 |

Plain retrieval returns the named product's passage instead of the related one in 96% of
relational questions. Following the typed edge fixes that and leaves direct questions
unchanged; the two-pass variant helps recall@5 but damages direct questions. Limits: the
graph method finds the named product by exact name and the relation by a cue word, so its
perfect score is by construction. Entity resolution and relation detection on real questions
are not measured, and nothing here is served. Result: `results/graph-comparison.json`.

