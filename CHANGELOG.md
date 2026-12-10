# Change history

Dates describe recorded engineering work. Deployment and publication claims require the linked evidence; future roadmap items are not completed features.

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
