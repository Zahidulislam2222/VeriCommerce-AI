# Configuration and secret boundaries

Operational values have one owner. Maintained content is data, credentials are protected secrets, and API/schema syntax is a compatibility contract.

As verified on 2026-10-18, release `20261018-public-refresh-02` was live from source `26b955`, with 228 matching deployed artifacts, eight verified HTTPS routes and four healthy constrained services. API version was then 0.2.0; it is 0.3.0 since 2026-12-11 (`VC_API_VERSION`). The patched 45-package runtime lock changes only `cryptography` from 46.0.6 to 50.0.2; CFFI stays 2.1.1. The verified Linux wheel uses OpenSSL 4.0.3. The actual running API/worker image independently matched all 45 runtime pins, including cryptography 50.0.2/OpenSSL 4.0.3. All 46 actual public desktop/mobile checks passed; hosted quality/security passed on source `26b955`, with 143 backend/infrastructure, 11 Node and 80 browser checks. Prior connector/cloud results retain their individual scope in [release evidence](RELEASE-VERIFICATION.md).

| Boundary | Owner | Treatment |
|---|---|---|
| Browser behavior | `src/config.ts`, root `.env.example` | Validated public flags; never secrets |
| Website/content | `src/data/` | Versioned JSON with route/source validation |
| API/worker | `backend/vericommerce_core/settings.py` | Pydantic `VC_` environment settings |
| Backend names/examples | `backend/.env.example` | Safe examples, not production values |
| Orchestration | `infra/core/compose.yaml`, example environment/config | Typed release rendering owns environment values |
| Dataset/policy | `backend/data/` | Reviewed versioned inputs |
| Optional cloud/backup adapters | `infra/cloud/settings.py`, `infra/cloud/config.json` | Typed synthetic runtime and resource/backup budgets; separate from application settings |
| Cloud deployment | `infra/cloud/tofu/` | Provider-validated examples/plans; never implicit billing/API activation |
| Protocol | API paths, HTTP semantics, SQL schema | Compatibility review before changes |

`VC_SETTINGS_FILE` selects a protected dotenv file. API/worker receive only the restricted database DSN. Administrator credentials go only to migration. Private recovery material, local environment files and operator state stay out of public artifacts/history. Direct dependency pins must match the production hash lock. The phase5 baseline clean locked environment passed 142 backend/infrastructure checks and package consistency with Pillow 12.3.0; an earlier direct-pin mismatch was corrected without changing the version already running on the server.

## Setting groups

| Group | Principal settings |
|---|---|
| API metadata | `VC_API_VERSION`; validated maintained policy owns the OpenAPI title, service label and retrieval/draft copy; protocol errors remain in code |
| Persistence/origin | `VC_DATABASE_URL`, `VC_MIGRATION_DATABASE_URL`, `VC_ALLOWED_ORIGINS` |
| Access | Cookie name/security, `VC_SESSION_TTL_SECONDS`, `VC_MAX_ACTIVE_SESSIONS` |
| Accounts | Registration flag; separate account cookie/session lifetime, authentication attempts, account/member/workspace/session quotas |
| Password hashing | Scrypt N/r/p/memory; bounded parallelism and queue timeout |
| Abuse/input | `VC_MAX_BODY_BYTES`, `VC_REQUESTS_PER_MINUTE`, `VC_SESSION_CREATIONS_PER_HOUR` |
| Workspace quotas | Maximum products, sources, passages, revisions, drafts, jobs, audit events and evaluations |
| Retrieval | Search count/maximum, lexical score floor, reciprocal-rank-fusion constant, dense similarity floor |
| Context/review | `VC_CONTEXT_MAX_CHARS`, `VC_CONTEXT_MAX_PASSAGES`, `VC_MAX_RELATIONS` |
| Upload/parser | Binary/storage/page/pixel limits, parser time/memory/text/result bounds |
| Database bounds | Connection timeout and statement timeout |
| Worker | Poll interval, lease, attempts, retry interval, tenant batch and heartbeat |
| Model/cache | Enable/download flags; model/repository/revision/file/cache/thread/batch |
| Maintained inputs | Seed, policy, evaluation and migration paths |
| Intelligence/benchmark | Validated intelligence policy, frozen benchmark and delegated agent-review data paths |
| Shopify identity/secrets | Enable flag, client ID/secret, encryption key, exact callback/return URLs, allowed origin and state cookie |
| Shopify transport | Pinned stable API quarter, exact `read_products` scope, time/page/retry/response/webhook/receipt/sync bounds and maintained GraphQL queries |
| Local bind | `VC_API_HOST`, `VC_API_PORT` and explicit server start configuration |

Complete setting names/defaults stay in [the backend example](../backend/.env.example) and typed settings rather than being duplicated here. Regression coverage requires an exact setting-name match. Validation requires an immutable model revision, bounded limits, default search count within its maximum, scrypt power-of-two N, and worker tenant batch coverage at least equal to allowed temporary workspaces. Fair scanning separately covers persistent workspaces. Quotas are admission rules, not throughput measurements.

Core deployment configuration explicitly supplies `environment.MAX_PRODUCTS`;
Compose forwards it as `VC_MAX_PRODUCTS` to the API and worker through the shared
application environment. Shopify parent products and their imported variants each
count toward that quota. Choose a bounded value from measured catalog size and
capacity, then create a new immutable release; editing an active release's environment
is not a configuration rollout. Source and passage quotas remain independent.

Default binary uploads are1 MiB, distinct from the ordinary JSON request cap. Upload admission allows bounded base64/JSON overhead; reverse-proxy limits must also cover that envelope. Raising one limit does not raise storage, parser memory/text/result or page/pixel budgets. Accepted formats/CSV columns and technical-claim/unit/context policy are maintained in validated intelligence data. Static raster validation does not enable OCR or vision inference.

Shopify is disabled by default. Enabling it requires credentials, a valid encryption key and configured HTTPS callback/return origins. Validation permits only `read_products`, the verified shop-domain transport template, a stable pinned API quarter and the exact callback route. Credential values stay in protected settings; they never enter static bundles, examples or image/release environment metadata. Callback state, token refresh and webhook receipt limits remain bounded. Real OAuth and an actual expired-token refresh were separately verified with exactly `read_products`; rotated access/refresh credentials were preserved in protected private recovery storage. Settings validation alone does not establish those transport results.

Temporary session expiry enables worker cleanup; account-session expiry does not erase persistent workspace data. Product/source tombstones are schema state, not configuration toggles. Benchmark review policy separates owner-delegated agent review from human attestations; changing a review sidecar cannot change the frozen corpus hash.

Optional cloud adapters use their own typed JSON owner because they package independently without merchant/database settings. Read [their configuration and cost boundaries](../infra/cloud/README.md) before planning deployment. A local provider validation or successful backup encryption is not a cloud deployment or a populated application restore.

Deployment reserves a loopback port and nonoverlapping network from actual inventory. Its dynamic pool excludes the fixed trusted proxy address. Cache and Nginx temporary paths must be writable under the actual nonroot UIDs/read-only filesystem. Examples do not authorize shared-service mutation.

Every configuration change updates its example, validation, regression coverage and release evidence. Audit public artifacts for credentials, private addresses, workstation paths and unintended environment output.

## Change and audit checklist

Before changing a quota, timeout, provider or region, identify the typed owner and every dependent bound. In particular, binary/base64 transport, reverse-proxy body size, parser storage/memory/result size and worker deadline must agree. Password CPU limits, model threads and database connection timeouts protect different resources; raising one quota is not a capacity validation.

Public `VITE_` values are compiled into the browser; never place credentials there. `DEV_API_TARGET` is a local build-tool proxy input, inherited by production-artifact serving for integration checks. Browser requests retain same-origin `/api`. Production deployment uses the reviewed reverse-proxy configuration rather than embedding a private API address into JavaScript.

Release verification inventories intended public files through Git, scans obvious secret patterns and privately compares configured secret values without printing them. Protected settings, credentials, keys, database archives, provider state and project records stay ignored and outside release allowlists/history. Stable HTTP paths, signed-provider syntax and schema identifiers remain protocol constants; provider/model/limit choices remain configuration. Regression checks enforce settings/example coverage, lock consistency, maintained-copy discovery and production-artifact CI serving.

The security candidate clean environment passed 143 checks and exact installed-version equality for all 45 runtime pins. PyPI metadata matched every locked wheel hash; strict PyPI and OSV advisory scans reported zero known findings and zero skipped packages. CI-only `pip-audit==2.10.1` is pinned separately and never enters the application image. An advisory database result is point-in-time evidence, not a claim that future advisories cannot appear.

## Current candidate limits

Version 0.3.0 has 177 typed backend fields and exactly 177 unique matching example entries (a release test enforces the match). `VC_AUDIT_PAGE_SIZE` and `VC_DOCUMENT_CHUNK_CHARS` move existing operational choices into that owner, preserving defaults of 50 events and 4,000 text characters. Public claim-value/passage maxima remain named schema constants; this does not change the API shape or migrate stored data. Final release evidence must bind the changed source.

The Ask history limit, guidance-view allowlist and public help/contact routes live in `src/config.ts`; maintained guidance and privacy wording live in validated `src/data/core.json`. The six-entry limit stores only volatile questions/product scopes. The existing request deadline remains in central configuration. Caller cancellation composes with that deadline and preserves credentials, expected-workspace headers and authorization failures. No new provider, runtime environment field or persistent chat store is introduced by the UI change.

## AI answer check

The optional answer check is off by default (`VC_VERIFIER_ENABLED=false`). When on, it needs `VC_VERIFIER_URL` (HTTPS), `VC_VERIFIER_MODEL` and the protected `VC_VERIFIER_API_KEY`. Its limits are settings with validated ranges: `VC_VERIFIER_DAILY_CAP` (500 checks), `VC_VERIFIER_DAILY_COST_USD` (0.045), `VC_VERIFIER_WORKSPACE_HOURLY_CAP` (40), `VC_VERIFIER_MAX_CANDIDATES` (6), `VC_VERIFIER_MAX_PASSAGE_CHARS` (600), `VC_VERIFIER_MAX_OUTPUT_TOKENS` (200), `VC_VERIFIER_MAX_QUESTION_PARTS` (4) and `VC_VERIFIER_TIMEOUT_SECONDS` (6). The prompt lives in the validated data file `backend/data/verifier.json`. See [AI assistant](AI-ASSISTANT.md).
