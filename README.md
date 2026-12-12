# VeriCommerce AI

**Evidence-grounded commerce intelligence, by Zahidul Islam.**

VeriCommerce AI connects product information to the sources that support it. It ingests structured catalogs, preserves source revisions, searches current evidence, returns cited quotations, and prepares drafts for explicit approval and provenance-preserving export.

[Website](https://vericommerce.zahidul-islam.com/) · [Evidence workspace](https://vericommerce.zahidul-islam.com/engine) · [Repository](https://github.com/Zahidulislam2222/VeriCommerce-AI) · [Documentation](docs/README.md) · [Release evidence](docs/RELEASE-VERIFICATION.md)

## Current release

As verified on 2026-12-12, release `20261212-phase10-08` (version 0.3.0) is live from `main` at `3f01125`: 249 deployed files match their manifest, eight HTTPS routes verify and four services are healthy. Guarded Shopify publishing (Phase 6) has run for real on the disposable development store, with the owner's approval: a reviewed change was published and read back, the operator kill switch blocked a second one, and the change was reversed; publishing stays limited to that store with the kill switch on. The workspace assistant now asks an outside AI model (owner-approved, capped per day) to pick which quotations answer when its strict rule finds none; the answer is still the sources' exact words, and the model never writes text. The check quotes only when every part of a question is answered. A fourth fresh independent evaluation, on a three-product demo catalog, scored the workspace assistant 40 of 40 with no critical answer, meeting the 90%-with-no-critical bar for that set (the third had scored 39 of 40 with one critical); public help is a separate assistant and stays at 12 of 16 with one critical (see [release readiness](docs/RELEASE-READINESS.md)). Recommendations (Phase 8) are switched on. The model lab's five experiments are published in the model registry, one eligible for review and none served. Alert email, live email, an account cycle and a small live load (169 requests, no errors) were exercised with the owner's approval. The tag `v0.3.0` marks the first 0.3.0 release (`ccb556d`). Compatibility with 0.2.0 is in the [change history](CHANGELOG.md).

The history below is the earlier release's record.

As verified on 2026-10-18, release `20261018-public-refresh-02` was live from source `26b955`, with 228 matching deployed artifacts, eight verified HTTPS routes and four healthy constrained services.

The patched source at `26b955` passed 143 local backend/infrastructure checks with zero failures, errors or skips. Strict PyPI and OSV audits covered all 45 runtime pins with zero known findings or skipped packages; the current npm production advisory audit also reported zero findings. Native installation, exact populated restoration and artifact/persistence checks passed; 46 actual public desktop/mobile browser checks passed; hosted quality/security passed on source `26b955`, with 143 backend/infrastructure, 11 Node and 80 browser checks.

A separate exact-image assessment found OS and inherited-pip advisories; the maintained-base/build-tool remediation and its release results remain unverified. [Readiness](docs/RELEASE-READINESS.md) records the findings, residual risk and publication hold.

The preceding `20261018-phase5-02` baseline passed 142 backend/infrastructure, 11 domain and 80 browser checks in hosted CI. Its earlier 46 live browser checks and separately verified store flows retain their original scope; [release evidence](docs/RELEASE-VERIFICATION.md) records the dated history.

The application combines an editorial React interface with FastAPI, PostgreSQL tenant isolation, durable fenced workers and pinned ONNX CPU retrieval. Dedicated product, company, documentation, accessibility, security and US/EU information pages use self-hosted fonts and media.

| Available now | Boundary |
|---|---|
| Accounts and persistent workspaces with four roles | Temporary workspaces remain separate; email verification and password recovery are absent |
| CSV/JSON, text PDF and static raster ingestion | Isolated bounded parsing; scanned PDFs require OCR; image observations do not establish specifications |
| Immutable revisions and temporal relationships | Changed/deleted evidence invalidates dependent approvals; retained history is excluded from current retrieval |
| Keyword, dense, hybrid and deterministic rerank comparison | Exact SKU/color constraints apply before embedding; unavailable methods are reported |
| Answers with revision/page citations | Quotations; relevance does not establish complete question entailment |
| Persisted jobs, description/FAQ drafts, approval and JSON export | Export does not write to Shopify; retry stays within the original attempt budget |
| Read-only Shopify connector | Actual `read_products` installation and sync verified: 23 parent products and 38 variants; app product-write calls remain zero |
| Product/ProductGroup JSON-LD and image-purpose review | Missing offer evidence blocks output; critical claims require separate verification |
| Frozen synthetic retrieval comparison | 30 products, 120 original schematics, 200 questions, 64 held-out test cases; agent review is not human validation |
| Responsive navigation, dialogs and reduced motion | Automated and keyboard checks; no independent certification |

Temporary access uses an isolated cookie-bound workspace with a configured 12-hour lifetime. Account login sessions expire separately from persistent workspace data. There is no password recovery. Use generated or explicitly permitted non-sensitive catalog material; do not submit customer records or credentials. Shopify publishing and model training remain later-phase work. Azure Free hosting, an authenticated AWS validator and a temporary authenticated GCP retrieval contract were deployed and exercised. The GCP resources were removed after verification within the approved experiment window.

## Run and contribute

```sh
npm ci
npm run dev
```

The frontend runs independently. Follow [setup](docs/SETUP.md) for PostgreSQL/API/worker execution and [configuration](docs/CONFIGURATION.md) for its configuration boundaries. Paid model APIs are not required.

Read [contributing](CONTRIBUTING.md), [security reporting](SECURITY.md) and [conduct](CODE_OF_CONDUCT.md). Third-party licenses are in [the published notice file](public/THIRD-PARTY-NOTICES.txt).

Read [release readiness](docs/RELEASE-READINESS.md) for the scoped verification states, merchant-production blockers and operational owners.

## Evidence and future targets

The security refresh upgrades `cryptography` from 46.0.6 to 50.0.2 and adds a fail-closed runtime advisory gate. Fake application Fernet and chunked AES-GCM fixtures passed exact decryption in both version directions, including modified-ciphertext and wrong-key rejection. Native API/worker installation independently matched all 45 runtime pins, and pre/post snapshots reproduced 27 public table payloads/counts, including migration records. Runtime tenant-isolation probes covered 26 application tables; no new runtime rollback was exercised. [Release evidence](docs/RELEASE-VERIFICATION.md) preserves the prior phase3 encrypted snapshot and phase5 restoration rather than relabeling them as new recovery.

The earlier verified public-page release passed 44 live desktop/mobile browser checks, 8 domain checks, type/lint/build/security gates and independent review. Its 84 artifact hashes matched; the existing backend remained unchanged. The release report states recovery scope and limitations.

The [ten-phase roadmap](docs/BUILD-PLAN.md) expands this foundation. The future design targets **1M+ simultaneously active users** with a **99% rolling-30-day availability SLO**, subject to workload, quotas, paid capacity and staged validation. The current single-host deployment has no measured 500–1,000-user or million-user capacity result. The [capacity plan](docs/SCALABILITY-AND-COST.md) defines request mix, connection/database/queue budgets, viral bursts, regional cells and cost equations; [operations](docs/OPERATIONS.md) defines eligible requests, error budgets, recovery and measurement activation.

For an engineering walkthrough, follow account → import → inspect context → prepare draft → inspect citations → approve → export. Import permitted non-sensitive product material only. Read [data and evaluation](docs/DATA-MODELS-EVALUATION.md) for synthetic-corpus limits and [privacy/data governance](docs/PRIVACY-AND-LEGAL.md) for retention, rights requests and US/EU assessment before expanding the data scope.

Future infrastructure prioritizes appropriate AWS, GCP and Azure services within verified allowances, alongside a measured hybrid use of existing capacity for persistent or heavy CPU workloads. The capacity plan records component placement and dependent costs; this direction does not imply automatic migration or free operation at large scale.

Contact: [muhammadzahidulislam2222@gmail.com](mailto:muhammadzahidulislam2222@gmail.com).

License: [MIT](LICENSE), copyright 2026 Zahidul Islam. Preserve the license/copyright notice when reusing the author’s code. Third-party software, fonts, models and media retain their own terms.
