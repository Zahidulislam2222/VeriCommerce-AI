# VeriCommerce AI

**Evidence-grounded commerce intelligence, by Zahidul Islam.**

VeriCommerce AI connects every product claim to the source that supports it. It imports catalogs and documents, keeps every source revision, answers questions with exact cited quotations, prepares product descriptions for human approval, and can publish approved changes to an operator-configured Shopify development store through a confirmed, reversible, read-back step.

[Website](https://vericommerce.zahidul-islam.com/) · [Evidence workspace](https://vericommerce.zahidul-islam.com/engine) · [Documentation](docs/README.md) · [Roadmap](docs/ROADMAP.md) · [Security](SECURITY.md) · [Change history](CHANGELOG.md)

## Current release

Version **0.3.0**, release `20261212-phase10-08`, is live from `main`. As verified on 2026-12-12: all 249 deployed files match the release manifest, eight HTTPS routes verify, four services are healthy, and the database restore check passed.

| Area | What is live | Verified by |
|---|---|---|
| Accounts | Persistent workspaces with owner, reviewer, editor and viewer roles; email verification; password recovery; authenticator two-step sign-in with recovery codes, required for owners before sensitive changes; own-data export and account deletion | Automated tests; a full account cycle (register, confirm, sign in, export, delete) on the live site |
| Evidence | CSV/JSON catalogs, text PDFs and static images; immutable revisions; changed evidence invalidates dependent approvals | Automated tests against PostgreSQL |
| Search and answers | Keyword, dense, hybrid and rerank retrieval; answers are exact quotations with revision and page citations; the assistant answers only when every part of a question is supported | A held-out set of 40 questions written and frozen by an independent AI agent (not human validation), run on the seeded three-product generated catalog: 40 of 40, no critical answer. The separate public help assistant scores 12 of 16 with 1 critical answer. See [AI assistant](docs/AI-ASSISTANT.md) |
| Drafts and approval | Durable draft jobs, approval, JSON export, stale-source protection | Automated and browser tests |
| Shopify | Read-only catalog connection; guarded publishing of approved descriptions to one operator-configured development store, with exact before/after view, second-factor confirmation, read-back, reversal and an operator kill switch | A real publish, kill-switch refusal and exact reversal on that development store |
| Recommendations | Ranked products from each workspace's own current evidence | Automated tests and live requests |
| Operations | Nightly encrypted off-server backup with restore rehearsal, operations status endpoint, duplicate-safe writes, publishing kill switch | Restore rehearsal and live checks |

Store publishing is enabled only for one operator-configured Shopify development store, and the operator's kill switch keeps it paused as of this release. The [release readiness record](docs/RELEASE-READINESS.md) lists every requirement with its state (for example Verified, Partly verified, Unverified, Failed, Deferred or Not applicable), its evidence, and what remains before merchant production.

## How it works

```text
Browser (React 19, TypeScript, Vite)
   │  same-origin HTTPS, opaque HttpOnly session cookie
Edge (Cloudflare) → reverse proxy (Caddy / nginx)
   │
API (FastAPI, Python)  ──  Worker (durable fenced jobs)
   │                          │
PostgreSQL 17 with forced row-level security, one restricted runtime role
   │
Local CPU retrieval (pinned ONNX embedding model) · optional capped AI answer check · Shopify Admin API
```

Every request is scoped to one workspace. Tenant tables use forced PostgreSQL row-level security under a restricted database role, as a second line of defence behind the API's own authorization checks. Answers never contain model-written text: when an outside model is used, it can only choose which source passages answer. Details are in [architecture](docs/CORE-ARCHITECTURE.md) and the [API reference](docs/CORE-API.md).

## Scale, availability and roadmap

The architecture is designed to grow in measured stages toward **1M+ simultaneously active users** with a **99% rolling-30-day availability objective**. Each stage has entry and exit evidence; a stage is claimed only after its load, failure and recovery tests pass. The current deployment runs on one shared server, and its measured results are stated separately from these targets.

- [Roadmap](docs/ROADMAP.md): the staged path from today to 1M+ users and merchant production.
- [Scalability and cost](docs/SCALABILITY-AND-COST.md): workload model, capacity arithmetic, regional cells and cost equations.
- [Operations](docs/OPERATIONS.md): availability objective, error budget, backups, recovery objectives and incident response.

## Run locally

```sh
npm ci
npm run dev
```

The frontend runs on its own. Follow [setup](docs/SETUP.md) for PostgreSQL, the API and the worker, and [configuration](docs/CONFIGURATION.md) for every setting. No paid service is required to run or test the project; the AI answer check is off by default.

## Quality gates

Hosted CI runs type checks, linting, unit, backend (PostgreSQL) and browser tests and a fail-closed dependency audit on every change; Gitleaks, Bandit and Semgrep run in pre-commit hooks and in CI. Releases are deployed local-first with byte-level parity checks against a manifest. See [deployment and CI](docs/DEPLOYMENT-CI.md).

## Documentation

| For clients | For developers |
|---|---|
| [Security policy](SECURITY.md) · [Privacy and law (US/EU)](docs/PRIVACY-AND-LEGAL.md) · [Accessibility](docs/ACCESSIBILITY.md) · [AI assistant](docs/AI-ASSISTANT.md) · [Roadmap](docs/ROADMAP.md) | [Setup](docs/SETUP.md) · [Architecture](docs/CORE-ARCHITECTURE.md) · [API](docs/CORE-API.md) · [Configuration](docs/CONFIGURATION.md) · [Contributing](CONTRIBUTING.md) |

The full index is in [docs/README.md](docs/README.md). A narrative overview of version 0.3.0 (12 December 2026), with a before-and-after comparison against 0.2.0, is in the [technical overview](my-project-view/technical-overview.md) and its [PDF](my-project-view/VeriCommerce%20AI%20%E2%80%94%20Comprehensive%20Technical%20Overview.pdf).

## Contact and license

Contact: [muhammadzahidulislam2222@gmail.com](mailto:muhammadzahidulislam2222@gmail.com). Security reports: see [SECURITY.md](SECURITY.md).

License: [MIT](LICENSE), copyright 2026 Zahidul Islam. Third-party software, fonts, models and media keep their own terms; see [third-party notices](public/THIRD-PARTY-NOTICES.txt).
