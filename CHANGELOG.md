# Change history

Dates describe recorded engineering work. Deployment and publication claims require the linked evidence; future roadmap items are not completed features.

## Unreleased — 2026-12-13 (to be deployed as `20261213-phase10-12`)

- Publishing review: the "Current store description" and "Description after publishing" boxes keep the store's line breaks and paragraphs. They ran every paragraph together, so the reviewed text did not look like what shoppers see (the stored markup and the store itself were correct).
- Overview: the product and source counts include only current products and sources. They also counted retired ones (deleted in the store, or replaced), so a store with 3 products could show 49.

## `20261213-phase10-11` — 2026-12-13

- Store catalog: a product without options is listed once. Shopify gives such a product one placeholder variant ("Default Title"), which was also added as a second product with the same name. The product keeps that variant's SKU and color, so SKU search and filters still find it. Store evidence format 3: the next refresh rewrites existing records and retires those duplicates; because a simple product's store source changes once, its approved but unpublished drafts become stale and need approving again.

## `20261213-phase10-10` — 2026-12-13

- Publishing: refreshing the store catalog now retires products that were deleted in the store (a complete store read no longer lists them), using the same path as a store delete notification. Their approved drafts become stale and cannot be published. A later complete read that lists the product again undoes the retirement; evidence kept from an earlier read-only store connection is not touched; an invalid catalog entry now fails the refresh instead of being skipped. Before this, deleted products stayed in the workspace as current evidence.

## `20261212-phase10-09` — 2026-12-12 (documentation and website text)

- Public documentation refresh: new [roadmap](docs/ROADMAP.md) and [AI assistant](docs/AI-ASSISTANT.md) pages; rewritten README, security policy (response targets, supported releases, scope) and documentation index; privacy and law now cover the EU AI Act, European Accessibility Act, ePrivacy, Digital Services Act, FTC Act, CAN-SPAM, ADA, US state privacy and AI laws, Shopify API terms and PCI DSS; stale statements about email verification, two-step sign-in and publishing corrected. A test now rejects placeholder or trial wording in public documentation and checks that the index lists every document.
- Website text: platform, documentation, change history, security, privacy, terms and legal pages describe the current release (account protection, guarded publishing, every-part answers, operations and model lab).

## `20261212-phase10-08` — 2026-12-12 (on `main`)

- The answer check quotes passages only when every part of the question is answered, declines if a picked passage changes during the call, and never fails on an odd reply (new `VC_VERIFIER_MAX_QUESTION_PARTS`, default 4; output budget 200 tokens).
- Optional paid answer check after the assistant's strict decline (`VC_VERIFIER_*`, off by default): the model only picks among capped in-scope passages; answers stay verbatim quotes with method `extractive_source_quotes_model_checked`. Migration `010_assistant_verifier.sql` adds a per-day usage table. Additive API change: a new `method` value; such answers ignore `limit` and their citations carry no `score`.
- Imported Shopify variants and images become readable sentences, not JSON; Shopify's placeholder variant leaves no text; unverified image descriptions never enter drafts; records in the old format are rewritten by the next refresh.
- Two-step sign-in shows the code form after a password sign-in; the sign-in/sign-up toggle keeps the password and names the mode.
- Email confirmation and reset links open the account view.

## 0.3.0 — 2026-12-11

Source release for phases 6–10 of the [build plan](docs/BUILD-PLAN.md). What is deployed, and what was verified where, is in the README's current-release paragraph and [release readiness](docs/RELEASE-READINESS.md); this entry describes the source.

### Added

- **Account protection and data rights (resumption gate).** Email verification and password recovery by single-use token, authenticator second factor with recovery codes for privileged roles, account export and deletion with an erasure log that is reapplied after a restore, duplicate-safe writes through `Idempotency-Key`, and an operations status endpoint.
- **Guarded publishing (Phase 6), off by default.** An approved draft's description can be written to one allowlisted development store: exact before/after preview bound to the approver, second-factor confirmation, one in-flight change per product, read-first send, read-back before reporting success, reversal, and an operator kill switch that is re-read in the commit before the write. A throttled write is sent once per attempt. Tested against a fake store only; no real-store write has run.
- **Model lab and registry (Phase 7).** Five local-CPU experiments on generated data with dataset and model cards, a 96-task challenge set and a documented promotion rule. `GET /api/model-registry` serves the hash-checked record. One adapter is eligible for review; no trained model is served.
- **Recommendations (Phase 8), off by default.** `POST /api/recommendations` ranks a workspace's own products from current evidence with keyword or bounded hybrid scoring and its own rate limit.
- **Operations (Phase 9).** The worker selects only workspaces with work to do (migration 009); a scheduled encrypted off-server backup with a restore rehearsal; measured query plans, failure drills and a build-PC workload profile ([capacity and cost](docs/SCALABILITY-AND-COST.md)).
- **Handover (Phase 10).** [Setup](docs/SETUP.md) was followed from a clean clone by a reader with no other context, and the gaps it found were fixed.

### Changed

- Every request path that waits for the embedding model now has a deadline (`VC_EMBEDDING_QUERY_TIMEOUT_SECONDS`): search, answers, recommendations, context and benchmarks. Benchmarks also have a whole-run budget (`VC_BENCHMARK_MAX_SECONDS`, 40 s by default).

### Compatibility

Upgrading from 0.2.0 (release `20261018-public-refresh-02`):

| Area | Change | Action needed |
|---|---|---|
| Existing routes | No route was removed or renamed and no required request field was added. | None. |
| `POST /api/context`, benchmark reports | A result may now carry `available: false` with a `reason` (`model_unavailable`, `deadline` or `run_budget`) and empty `results` instead of waiting for the model. | None: the field is additive and `available: false` itself is unchanged from 0.2.0. |
| Publishing writes | A write Shopify throttles now ends that attempt instead of being resent in place. The next attempt reads the store first; if publishing was paused meanwhile the publication ends as `unknown`. | None; outcomes are read from `GET /api/publishing`. |
| New routes | `/api/publishing*`, `/api/ops/publishing`, `/api/model-registry`, `/api/recommendations`, account verification, recovery, second-factor, export and deletion routes. | Publishing and recommendations answer `503` until their flags are set. |
| Settings | New optional variables, all with defaults, are listed in `backend/.env.example`. Startup now refuses a configuration where `VC_DB_IDLE_IN_TRANSACTION_TIMEOUT_MS` is not longer than `VC_BENCHMARK_MAX_SECONDS` plus `VC_EMBEDDING_QUERY_TIMEOUT_SECONDS`. | The defaults (60 s against 45 s) pass. Check any override of these three before upgrading. |
| Accounts | Accounts created before email verification existed are not treated as verified; each confirms its address once when email is enabled. | Configure the mail settings before requiring verification. |

### Migrations

All three are additive: no column or table is dropped and no existing row is rewritten. Each runs in one transaction behind an advisory lock and rolls back completely if it cannot take its locks within `VC_DB_LOCK_TIMEOUT_MS` ([operations](docs/OPERATIONS.md#schema-migrations)).

| Migration | Adds | Note for a populated database |
|---|---|---|
| 007 operational baseline | Indexes on audit events, rate limits, memberships and sessions; closed status sets on the Shopify tables; backup and heartbeat records; `ops_job_summary()`; email tokens, second-factor records, the erasure log and idempotency keys; two nullable columns on accounts and sessions. | The status constraints validate existing rows; a row with an unknown status stops the migration with nothing applied. |
| 008 guarded publishing | Publishing targets, publications and operator flags, with forced row-level security on the tenant tables; two more job kinds. | Replaces the job-kind check constraint; existing kinds stay valid. |
| 009 worker-ready workspaces | A partial index on queued and running jobs and `worker_ready_tenants()`. | The index build blocks job inserts and updates while it runs. |

The upgrade from 001–007 to 001–009 was rehearsed on a restored copy of the newest encrypted backup, and the live database has run 001–009 since release `20261211-phase9-01`, so this version applies no further migration there. Running 0.2.0 application code against the 009 schema has not been rehearsed.

## 2026-10-18 — cryptographic dependency and public release refresh

Release `20261018-public-refresh-02` is live from source `26b955`, with 228 matching deployed artifacts, eight verified HTTPS routes and four healthy constrained services.

- Upgrade cryptography 46.0.6→50.0.2 after five known upstream advisories; preserve the other runtime pins and verified Linux wheel hash.
- Add pinned CI-only pip-audit with a strict full-runtime-lock gate before integration tests; no ignored advisories, automatic fixes or skipped dependency success.
- Clean local verification passed 143 tests with zero failures/errors/skips. All 45 pins passed current PyPI/OSV audits, and npm production audit reported zero findings.
- Fake credential/backup fixtures passed exact 46↔50 Fernet/AES-GCM decryption and tamper/wrong-key rejection; native running API/worker proof verified all 45 pins, cryptography 50.0.2 and OpenSSL 4.0.3.
- Refresh every tracked README and linked engineering guide: current features, reproducible setup, future 1M+ simultaneous-user capacity, 99% SLO, cloud/hybrid placement, costs and US/EU data governance.
- Native parity, five served assets and pre/post 27-table payload/count restoration passed; release 02 passed 46 actual public desktop/mobile checks, while hosted quality/security passed on source `26b955`, with 143 backend/infrastructure, 11 Node and 80 browser checks. The first refresh candidate stopped at a safety gate and was not promoted.

The subsequent exact-image assessment found OS and inherited-pip advisories outside the runtime lock. A generated SBOM/unsigned provenance and public configuration results are recorded in [release evidence](docs/RELEASE-VERIFICATION.md); maintained-base/pip remediation and any release 03 result remain unverified.

## 2026-10-18 — account, evidence and read-only catalog expansion

- Persistent accounts and four workspace roles, separate temporary access, expected-workspace request binding and transaction-time authorization.
- Bounded CSV/JSON/PDF/static-raster ingestion, isolated parsing, immutable revision history, retry/dead-letter controls and current-evidence retirement.
- Keyword/dense/hybrid/deterministic-rerank context comparisons, exact variant constraints, selected/excluded traces and versioned snapshots.
- Description/FAQ drafts, temporal relationships and impact, normalized claim conflicts, image-purpose review and provenance-checked Product/ProductGroup structured data.
- Read-only Shopify OAuth/sync, encrypted refreshed tokens, durable HMAC receipts and parent/variant mapping. Actual permitted-store import and changed-source approval blocking passed; application publishing remains outside the connector.
- Frozen 30-product/120-image/200-question family-split evaluation with separate agent/human review states; 64 test questions compared across four methods. Keyword led this synthetic corpus; no general method superiority is inferred.
- Azure Free static delivery, bounded private AWS validation and a temporary authenticated GCP retrieval contract were exercised independently; temporary GCP resources were removed within the approved window.
- The dated phase5 release `20261018-phase5-02`: 228 matching artifacts, eight HTTPS routes and four healthy constrained services. Its 26-table restoration and compatible rollback preserved approved drafts; dated encrypted off-server recovery retains its original snapshot scope.
- Hosted quality/security at source `1497c06` passed 142 backend/infrastructure, 11 domain and 80 browser checks. Earlier 46 live browser checks belong to the integrated expansion; real store checks are recorded separately. [Evidence and remaining gates](docs/RELEASE-VERIFICATION.md).

The documentation refresh corrects stale component summaries and expands the future simultaneous-user workload, SLO/incident ownership, cost equations, retention and US/EU governance requirements. Its new deployment and publication results will be recorded only after verification.

## 0.2.0 — engineering release, 2026-10-15

- Public engineering documentation: setup, configuration, API, architecture, security/threat model, privacy/US/EU applicability, accessibility, data/model/evaluation licenses, release/CI, incidents/recovery and future scaling/cost.
- Current-release language, explicit temporary-workspace constraints and removal of unsupported quantitative interface comparisons.
- Validated maintained API/policy metadata and configurable API version.
- MIT License selected explicitly by the owner; third-party notices remain independent.
- Hosted quality and security passed at application/CI commit `4d206d4`: 49 PostgreSQL/CPU/infrastructure, 11 frontend and 44 browser checks, zero skipped.
- Deployed release `20261015-release-01`: 84 matching artifacts and 28 initial HTTPS checks; final route/TLS/parity and 16-gateway-file checks passed.
- Populated restoration verified 29 test workspaces, 206 source revisions and 13 drafts with exact payload hashes/RLS; actual rollback/forward preserved the approved draft hash.
- Point-in-time production advisory checks reported zero frontend and zero known advisories across all 41 pinned Python runtime packages.

The final actual public desktop/mobile browser rerun passed 44/44, with zero skipped, flaky or failed cases. The initial strict forward file-set check failed; exact read-only replay and the unchanged operator retry passed, with the original cause unverified. [Release evidence](docs/RELEASE-VERIFICATION.md) preserves scope/history. No accounts, Shopify, uploads or training capability was added.

## 2026-10-15 — public information architecture

Fourteen public pages added: platform, pricing, about, contact, documentation, changelog, security, accessibility, legal hub, privacy, terms, cookies, US and EU information. Shared navigation/footer, owner-confirmed contact, accurate pricing/storage information and branded HTTP404.

Observed release evidence:44 live browser checks,32 local browser checks,8 domain checks,15 deployment-safety checks,84 matching artifacts and 28 HTTPS checks. Existing backend services/image were preserved. [Release verification](docs/RELEASE-VERIFICATION.md).

## 2026-10-15 — evidence core

Incremental JSON ingestion, immutable source revisions, forced tenant RLS, local CPU hybrid retrieval, cited quotations, durable fenced jobs, stale-aware draft approval/export, provenance graph and measured ten-case regression checks.

Observed populated restoration, runtime rollback/forward recovery and persistent approved-draft hash verification are recorded in the release report. These do not establish a continuous availability or backup-schedule result.

## 2026-10-15 — frontend and foundation

Editorial responsive interface, original generated product imagery, local silent film, evidence inspection, browser workspace and reduced-motion/keyboard support. Project structure, private recovery records, local-first release practice and security tooling established.

The [ten-phase roadmap](docs/BUILD-PLAN.md) remains the authority for future engineering scope; no entire phase is declared complete solely because this foundation exists.
