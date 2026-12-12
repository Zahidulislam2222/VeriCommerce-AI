# Verified release evidence

[Website](https://vericommerce.zahidul-islam.com/) · [Evidence workspace](https://vericommerce.zahidul-islam.com/engine)

This report records observed checks, newest first. Counts are checks, artifacts or generated test records, not customers, broad model accuracy or continuous uptime. A later source change does not inherit a deployment claim from an earlier entry.

## Version 0.3.0 releases — 2026-12-10 to 2026-12-12

| Release | Source | What it added | Verification |
|---|---|---|---|
| `20261212-phase10-08` | `main` at `3f01125` | Answers quote sources only when every part of the question is answered | 249 files match the manifest, 8 routes, 4 healthy services, restore verified; live answer checks; fourth independent held-out set 40/40 with no critical answer |
| `20261212-phase10-07` | `19321af` | Capped AI answer check; store records stored as readable sentences | Same parity checks; live answer and decline checks; third held-out set 39/40 with 1 critical (fixed in `-08`) |
| `20261212-phase10-06` | `f37b4d2` | Two-step sign-in shows the code form | Same parity checks; owner signed in with a code; guarded publishing exercised on a real development store (publish and read-back, kill-switch refusal with HTTP 409, exact reversal) |
| `20261212-phase10-05` | `59e47a5` (settings change only) | Publishing settings for the development store | Same parity checks |
| `20261212-phase10-04` | `59e47a5` | Answer coverage rule; email links open the account view | Same parity checks; account cycle (register, confirm, sign in, export, delete) on the live site |
| `20261211-phase10-01` to `-03` | `ccb556d` (tag `v0.3.0`) to `6e89681` | Phases 6–10: guarded publishing, model lab and registry, recommendations, operations hardening, handover | Same parity checks; recommendations switched on; small live load of 169 requests with no errors |

At `-08` the backend and infrastructure suite passed 315 tests against PostgreSQL, the frontend passed type, lint, unit and browser checks, and hosted CI passed its application, secret-and-code and supply-chain jobs. Details and limits per requirement are in [release readiness](RELEASE-READINESS.md).

## Security and public release refresh — 2026-10-18

As verified on 2026-10-18, release `20261018-public-refresh-02` was live from source `26b955`, with 228 matching deployed artifacts, eight verified HTTPS routes and four healthy constrained services.

The patched source at `26b955` passed 143/143 local backend/infrastructure checks with real PostgreSQL and pinned CPU retrieval, zero failures/errors/skips and two existing deprecation warnings. A fresh hash-locked installation matched all 45 runtime package versions and passed package consistency. Only cryptography changed from 46.0.6 to 50.0.2; CFFI 2.1.1 and the other runtime pins remain unchanged. The registry-verified Linux wheel uses OpenSSL 4.0.3.

The preserved old 45-pin lock failed the new strict PyPI advisory audit: nine raw feed records represented five unique upstream advisories in cryptography. The patched 45-pin lock passed strict PyPI and OSV scans with zero known findings and zero skipped packages. OSV corroborates version/advisory coverage; actual require-hashes installation and independent PyPI metadata verify wheel bytes. The current npm production advisory audit also reported zero findings. A further complete npm dependency-tree audit covered 228 entries and a local Python runtime/test/tool audit covered 77 packages, both reporting zero known findings and no skipped Python packages. These are point-in-time package checks, not continuous monitoring, OS/container/IaC coverage or a promise about future advisories.

Fake application Fernet credential envelopes and chunked AES-GCM backup fixtures passed exact decryption from 46.0.6 to 50.0.2 and from 50.0.2 to 46.0.6. Both versions rejected modified ciphertext and wrong keys. The unchanged operator environment remained 46.0.6 during isolated verification. The actual running release 02 API/worker image independently matched all 45 locked versions, with cryptography 50.0.2/OpenSSL 4.0.3. Native fake 46→50 Fernet/AES-GCM exact decryption and tamper/wrong-key rejection passed; no actual Shopify token plaintext decryption was performed.

Pre/post 409,783-byte populated snapshots restored exact SQL row counts and JSON payload hashes for all 27 public tables, including six schema-migration records. The restricted runtime role/RLS probe covers 26 application tables and 36 cross-tenant denials. The pre-browser snapshot contains 36 workspaces, 251 source revisions and 16 drafts; these generated verification records are not users. This comparison does not establish comprehensive DDL metadata equality. All three original approved-draft UUID payloads, database/model volumes and three protected runtime-file hashes remained unchanged.

The configured quality workflow now runs pinned `pip-audit==2.10.1` against the full runtime hash lock before tests, failing on findings or unauditable/skipped dependencies. No advisory ignores, automatic fixes or continuation on audit failure are configured. Ruff, Mypy across 35 modules, Bandit, Gitleaks, lock/license checks and independent source review passed locally. Independent native review accepted the release: 228 artifact hashes, eight HTTPS routes, four healthy constrained services and five served asset hashes matched; all 17 observed gateway files remained unchanged. All 46 actual public desktop/mobile browser checks passed in 430.718 seconds, with zero skipped, flaky, unexpected or retried cases. These exercise real public behavior; the mocked contract cases remain part of the separate 80-check suite. New hosted [quality](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39091537288) and [security](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39091540015) runs target exact source `26b955027baf4a520cec5ce415f63385ec13d780`; both passed. Quality logs report 143 real PostgreSQL/CPU/infrastructure checks in 41.26 seconds with two upstream warnings, 11 Node checks and 80 desktop/mobile checks in 3.1 minutes, with zero skips or browser retries. The strict 45-pin advisory gate executed and passed. The 80 runner-local cases comprise 34 mocked phase-contract checks and 46 real application journeys; these remain separate from the 46 actual public journeys. The phase5 run links below remain dated history.

The first public-refresh candidate was not promoted. A gateway drift safety gate stopped it before database cutover; original services were restarted/reverified and three approved drafts remained intact. Outage duration was not measured. Release 02 has separate verified native installation, persistence and populated restoration evidence above; its runtime rollback/forward remains unperformed.

The retained phase5 emergency image still contains affected `cryptography==46.0.6`. The earlier phase5 rollback/forward and the aborted first refresh's return to phase5 are historical results, not a newly tested release 02 switchback. Actual release 02 runtime rollback/forward remains unperformed. Prefer fix-forward or a reviewed patched recovery image; emergency use of the affected prior runtime requires an explicit owner risk decision, isolation and immediate patching. Native installation, populated restoration and fake ciphertext compatibility do not establish both retained images as patched.

[Release readiness](RELEASE-READINESS.md) separates verified controls from failed historical checks, missing evidence, deliberately deferred work and requirements outside the current boundary. It records the consequences, owners and triggers without treating unresolved items as passed.

## Exact release 02 image and configuration assessment

A separately verified Trivy 0.76.0 scan of the exact release 02 archive reports **2 critical, 61 high, 116 medium, 108 low and 1 unknown finding rows**. The 63 high/critical rows map to 16 unique advisory IDs; the Bookworm feed lists no fixed version for those rows. All 45 hash-locked runtime Python distributions have no known findings. The image contains a 46th inherited distribution, **pip 25.0.1**, with five medium and one low finding; the identified fixed version is at least 26.2.0. Thus a clean 45-package audit is not a clean whole-image Python result. The source-built Python interpreter was not independently inventory-scanned by Trivy.

Raw results remain retained without ignores or suppressed severities. Vendor context differs from raw severity: Debian records the zlib [CVE-2023-45853](https://security-tracker.debian.org/tracker/CVE-2023-45853) Bookworm case as ignored because its affected contrib/minizip code is not built; the observed inventory contains neither minizip nor pyminizip. SQLite [CVE-2025-7458](https://security-tracker.debian.org/tracker/CVE-2025-7458) requires arbitrary SQL execution and is still listed vulnerable/no-DSA in Bookworm. Using PostgreSQL does not establish general non-exploitability of every installed library. These observations contextualize findings; they do not remove them or establish an application-wide reachability proof.

The official maintained Trixie base-only comparison has zero critical, 44 high, 63 medium, 62 low and 3 unknown rows. Its 44 high rows represent eight unique IDs with no fixed version in the current feed; inherited pip still has the same six findings. The high IDs are CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410, CVE-2026-54369, CVE-2025-69720, CVE-2026-16742 and CVE-2026-9538. A maintained-base/pip remediation is being prepared separately. This is a base comparison, not a measured full application candidate or release 03 deployment. Its actual checks, residual-risk decision and final release results remain unverified.

A local CycloneDX 1.7 SBOM of the exact release 02 archive records 152 components. Existing embedded unsigned BuildKit in-toto/SLSA provenance v1 and the OCI index→manifest→config hash chain were verified. The builder ID is empty; trusted signer authentication, cryptographically verified publisher provenance and an independent reproducible-build comparison remain unverified. The generated inventory and byte hashes are useful evidence with those limits.

Public configuration assessment covered 22 inputs and four Terraform JSON roots. Trivy reported three low findings: two Dockerfile-native health-check items and unimplemented AWS X-Ray tracing. Checkov recorded 180 passes/four generic ARG-pin/health-check failures, with no skips or parse errors, but did not parse Terraform JSON; its Python 3.14 execution was outside its documented supported range. Both base arguments are digest-pinned via typed configuration; Compose health checks and separate cloud health contracts provide context without deleting the raw warnings. Actual resolved private plans/state, state/plan encryption, lock contention, continuous drift alerting and clean full-application recreation remain unverified.

These actual findings and scoped vendor controls replace the earlier missing-scan state. Publication awaits the reviewed remediation/remaining-risk decision and final documentation review; package-only audit success does not override that hold. See [readiness](RELEASE-READINESS.md) for owners, consequences and merchant-production blockers.

## Phase5 application baseline — 2026-10-18

The dated release `20261018-phase5-02` follows the integrated expansion
`20261018-phase1-01`. That baseline source passed 142/142 backend/infrastructure checks in a clean locked environment with
real PostgreSQL and pinned CPU retrieval, with zero failures, errors or skips.
The 45-package production lock and direct requirements agree; clean installation
and pip compatibility checks passed. An earlier hosted installation failed on a
direct Pillow 13 pin versus locked 12.3; the correction retains the deployed 12.3
runtime and adds an actual-repository regression. Earlier 140 local checks used a
different Pillow environment and are superseded by this clean run.
The baseline hosted [quality](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39086404612)
and [security](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39086404587)
passed on source `1497c060a0f73a6ff9e7528b4d048da1e266b809`: 142 backend/infrastructure,
11 domain and 80 desktop/mobile browser checks, with zero skipped tests and zero browser retries. The backend reported two warnings. The browser workflow serves
the built production artifact; a regression guards that boundary. Earlier failed
installation/development-artifact runs remain historical failures.

Earlier frontend checks passed 11/11 domain and 80/80 local Chrome cases; the preceding
expansion passed 46/46 live desktop/mobile cases with zero skipped, flaky or failed.
The follow-up releases configured the catalog quota and aligned direct
requirements with the deployed lock. Application code and frontend assets are
unchanged; current real-store flows were checked separately.

Types, lint, Bandit, Gitleaks, official Semgrep audit rules, production build and
independent source review passed. A 336-file public-source inventory is hash-bound.
The original full Semgrep scan ran 120 official rules across 296 targets with zero
findings/errors; scoped supplements covered the dependency/workflow corrections
and final prose. Private
provider state remains ignored. All 228 server artifact hashes match; eight HTTPS
routes and four healthy constrained services passed after recovery. A real
1,048,576-byte catalog upload returned202, completed in the worker and produced a
cited answer; a 1,048,577-byte upload returned413.

That phase5 release's pre/post-migration populated restoration reproduced all 26 table
counts and payload hashes: 36 workspaces, 251 source revisions and 16 drafts, with
restricted-role, absent-context and 36 cross-tenant denial checks.

The earlier phase3 off-server AES-256-GCM snapshot separately reproduced all 26
table counts and payload hashes, including 249 source revisions and 15 drafts in
36 workspaces. That dated snapshot precedes the two webhook events and new draft.
Restricted-role, absent-context and 36 cross-tenant denial checks passed; the
primary database stayed unchanged. Original/encrypted/decrypted archives were
retained with a separately recorded private key. Actual rollback to the preceding
configuration release and forward recovery returned readiness 200, preserved all
three persistent approved drafts and database mount identities, then passed exact
228 artifact parity. Unchanged application code means this does not prove rollback
to the older pre-account schema/runtime. No automated backup cadence is claimed.

The dedicated Shopify app was installed through the real OAuth flow with exactly
`read_products`. Four product/uninstall webhook topics are registered. Actual
catalog sync imported 23 parents and 38 variants, 23 sources and 206 passages. Exact SKU
and color constraints selected the correct child before retrieval; a cited
answer resolved the current passage. An agent inspected three current citations
in an FAQ draft; export returned 409 before approval, then approval/export 200 with
unchanged text and no publishing. Following fresh owner approval, two temporary
Admin title saves generated real HMAC-verified product-update events. Parent and
child records changed and restored; the old draft correctly returned 409. A
subsequent full sync produced identical product records to the incremental state,
with 61 products/23 sources and zero duplicates. The original title was restored.
The connector retains read_products and made zero product-write calls; the two
manual verification writes are separate from app publishing. A fresh three-citation
FAQ was then reviewed, approved and exported successfully against current evidence.
After token expiry, another actual sync refreshed authorization successfully and
completed with the same read_products scope.

The AWS validator was deployed from the independently reviewed three-resource
plan. Four initial and four final-source bounded authenticated synchronous calls
returned200 and matched the local validator, with no automatic retries. The final
ZIP matches current source. Native configuration and code hashes
were fenced before each call. The owner explicitly approved possible usage up to
$0.01. Verified free allowance covered the scenario; immediate usage readings
were unchanged but may lag. This is not a provider-enforced spending cap.

The actual Azure synthetic reference is published on Static Web Apps Free/Free:
[reference site](https://brave-mushroom-04cc6610f.5.azurestaticapps.net).
Nine actual desktop/mobile checks passed, including browser search, abstention,
overflow/error checks and snapshot tamper rejection. Six served assets exactly
match local hashes. Azure consumes the seventh configuration file; its security
headers, API404 and MIME behavior were verified instead of claiming an observable
remote byte hash. No linked services, custom domains, paid CDN or repository build
integration were added; the two previously inventoried unrelated resource
payloads matched. Supported own resources have project/hub tags. The existing
Azure site stays in its earlier group; the AWS function belongs to the existing
regional Portfolio Hub resource group. No account/project migration was performed.

The frozen synthetic corpus contains 30 products, 120 unique original schematic
images and 200 questions, including 64 test questions from held-out families.
Independent agent review was performed at the owner's request; human validation
remains pending. Measured quality/latency and corpus limitations are in
[data/models/evaluation](DATA-MODELS-EVALUATION.md).

The owner separately approved an estimated $0.05 one-time GCP experiment because
existing registry storage exceeded the shared free allowance. Actual IAM-protected
Cloud Run health, retrieval and abstention returned 200 and matched the same local
image/snapshot. The entire experiment was bounded to at most eight requests,
including failed attempts, without automatic retries. Its three public synthetic
documents establish a contract smoke test, not the 64-question/four-method quality
evaluation. All owned temporary Run, repository and service accounts were removed
at 00:32:35 UTC before the original 00:35:05 deadline; native inventory confirmed all
135 baseline resource payloads unchanged. Free API metadata remains enabled as
planned. Final charges remain unverified due to delayed billing reports.

The application features for phases 1–5 were delivered together and followed by a
quota configuration release. This is not five separately evidenced sequential
phase deployments. The owner delegated dataset/accessibility review to an agent;
human validation remains an original acceptance limit. Graph-versus-hybrid quality comparison and automatic
backup scheduling/retention are also unperformed plan items. No human-review or
full original-plan completion claim is made.

The exit-clause audit records 33 met and one owner-delegated agent review out of
34, with the separately approved two manual title saves explicitly disclosed.

## Prior engineering release 0.2.0 — 2026-10-15

Release `20261015-release-01` deploys the frontend and evidence backend together on the existing server. Public source is MIT-licensed under Zahidul Islam. Application/CI source commit: `4d206d4c6de8d6fd3d9c0a53b8c90ffd071cb44e`.

| Gate | Observed result |
|---|---|
| Hosted quality/security | Both passed: [quality run](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/38761724332), [security run](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/38761724156) |
| Hosted application checks | 49 PostgreSQL/CPU/infrastructure checks, 11 frontend checks, 44 browser journeys; zero skipped |
| Types/lint/build/security/review | Passed for the reviewed application/CI source; independent source/infrastructure/documentation/recovery review ACCEPT |
| Production dependency advisories | Zero reported frontend production advisories; all 41 pinned Python runtime packages returned zero known advisories on 2026-10-15 |
| Initial deployment | 84 local/archive/live artifact hashes and 28 HTTPS checks passed |
| Populated restoration | 29 generated test workspaces, 206 source revisions and 13 drafts; all 11 table payload counts/hashes matched, with restricted-role/no-context/cross-tenant RLS probes |
| Actual runtime rollback/forward | Browser observed API 0.1.0 after rollback and API 0.2.0 after forward recovery, both HTTP 200; the original approved draft retained its exact SHA256 |
| Final post-recovery verification | Eight routes, four healthy constrained services, trusted TLS and 84-file parity passed; strict inventory verified exact files; all 16 observed gateway-file hashes unchanged |
| Final post-recovery live browser suite | 44/44 actual public desktop/mobile cases passed in 4.8 minutes; zero skipped, flaky or failed |

The first forward attempt stopped at strict file-set verification. Immediate read-only replay verified all 84 hashes and the exact file set including its manifest, without extras, missing files or symlinks. Retrying the unchanged reviewed operator passed. The original failure's cause is unverified; no file removal or weakened integrity gate was used to obtain recovery.

Restoration counts describe a tested snapshot, not customers or a fixed current live row count. Recovery rehearsals do not establish an automated backup cadence, RPO/RTO or rolling availability. Current feature boundaries and future targets below remain unchanged.

## Public-page release

Fourteen dedicated pages, shared responsive navigation/footer, owner-confirmed contact, accurate pricing/privacy/storage information and branded HTTP404 were deployed while preserving the prior evidence runtime.

| Gate | Observed result |
|---|---|
| Acceptance |8/8 public-site criteria |
| Domain/data |8/8 checks |
| Local browser |32/32 desktop/mobile checks |
| Live browser |44/44, zero skipped/flaky/failed |
| Final scoped visual refresh |2/2 composition checks |
| Deployment safety |15 regressions |
| Types/lint/build |TypeScript, ESLint without warnings, production build passed |
| Security/review |Gitleaks, exact-private-value audit, applicable Semgrep rules and independent ACCEPT |
| Artifact/public checks |84 local/archive/live hashes;28 HTTPS route/asset/API/private-path checks |

Actual flows included every public deep link, navigation, storage controls, accessibility, citations, durable approval, changed-source rejection, session recovery, maximum-length fields and branded404. The API/worker/database identities, start times and backend image stayed unchanged. All16 observed gateway configuration files retained hashes; the same browser's approved draft retained its prior SHA256.

No new actual database restore or runtime rollback was executed for this frontend-only release. Its scoped rollback had regression coverage and retained the prior recovery-capable release.

## Evidence-core release

Frontend criteria 8/8, backend criteria 10/10 and core-interface criteria 8/8 acceptance criteria passed. Observed checks included 24 local PostgreSQL/HTTP/ONNX integrations, 28 public browser cases, 23 deployment-safety regressions and 5 domain/configuration checks. TypeScript/Mypy, ESLint/Ruff, Bandit/Gitleaks/Semgrep, frontend/container builds and fresh independent review passed.

Target-runtime health, trusted TLS, eight public routes, 83 artifact hashes, private-port isolation and four healthy constrained containers were verified. Hardened nonroot/read-only Nginx and CPU model readiness ran on the actual target because a local Docker daemon was unavailable.

A populated dump restored into a separate database with exact table payload hashes and restricted-role/RLS probes: 15 test workspaces,106 source revisions and 7 drafts. Actual runtime rollback served previous HTML and disabled the API; forward recovery restored functionality and an approved draft's exact hash. Final parity/health checks passed again afterward.

## Interpretation and remaining gates

Answers are retrieved quotations, not complete entailment verification. Ten curated generated regression cases passed in keyword and hybrid configurations; that is neither general accuracy nor evidence of hybrid improvement. No current 1M-user capacity, measured 99% availability, automated backup-cadence/RPO/RTO, business conversion uplift or full legal/security certification is established.

The prior release lacked accounts/roles, document/image ingestion and Shopify
authorization. These are implemented in the expanded application above;
phase-specific remaining acceptance work stays visible. Shopify publishing and
fine-tuning remain future work. Runtime retrieval uses existing-server CPU
without paid model API calls.

For new releases, record candidate-specific tests, public behavior, review, parity and recovery scope after they actually run. See [deployment](DEPLOYMENT-CI.md), [operations](OPERATIONS.md) and [roadmap](BUILD-PLAN.md).

The 2026-10-18 public documentation refresh corrects component summaries, makes temporary/persistent access language consistent and expands the future workload/SLO/data-governance plan. Preparation of that refresh does not establish a new deployment, hosted run or document-export result; add its own evidence after those operations complete.

## Candidate assistant and configuration checks — 2026-10-18

The existing Ask UI was extended locally with AI identification, workflow/contact guidance, at most six volatile question/product-scope entries, explicit current-product follow-up, fresh corrections and Stop waiting/Restart. It adds no provider, model, dependency, backend endpoint, persistent chat or write tool. Generation/identity guards include snapshot/module-scope continuations and observed access-loss recovery.

The integrated candidate source passed 155 real PostgreSQL/CPU/infrastructure checks with no failures, errors or skips. The final writer gate passed 102 browser cases in 254.609 seconds: 56 mocked contracts and 46 actual runner-local API/UI journeys, with zero skipped, unexpected, flaky or retried cases. TypeScript, full ESLint, 17 Node checks and the production build passed. The seven changed source/test files had zero Gitleaks or applicable Semgrep findings; private configured/recovery-value checks found no matches. Bandit is not applicable to those TypeScript/JavaScript/CSS/JSON changes; the Python gate has its own source-bound evidence. The build retains its existing main-chunk size advisory.

A separate actual local desktop/mobile flow verified current citations, visible product scope, unsupported abstention, stopping a client wait after the server read and fresh recovery. Its timing observations ran alongside other browser checks and establish no isolated latency/SLO or capacity claim. Independent frozen 40-case held-out review accepted 38/40 relevant outcomes (95%, against a 90% threshold) and 29/29 critical no-leak/no-fabricated-action/late-cancel invariants. Two All products relevance misses remain: natural-language product correction and a product-specific unknown query returned irrelevant but attributed quotations; explicit product selection and follow-up constraints passed. No source, threshold or held-out case was tuned. Healthy real-API run 1 measured 13 samples with empirical p95 887.1 ms; run 2 measured eight samples with p95 543.6 ms. Deliberate fault/mock timings are excluded. These separate per-run results establish neither an exact combined quantile nor public latency, capacity or SLO performance. These are candidate local facts; they do not supersede the dated release 02 native/public/hosted evidence or establish a release 03 deployment.

A focused regression first reproduced that Stop during expired-cookie recovery could retain a prior private question after an observed 401. The corrected expected-owner path clears private state before recovery; desktop/mobile regressions now pass. Centralizing audit-page/document-chunk limits preserves defaults and protocol shape; that backend source has separate real-database and final-image gates.

### Candidate source CI — a82ab55

Exact candidate source `a82ab555a6540963c50037acfdf16a8832eb4846` passed hosted [quality](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39095824584) and [security](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39095828848). Quality recorded 155 real PostgreSQL/CPU/infrastructure tests in 46.23 seconds with two retained upstream warnings and no skips, 17 Node checks and 102 browser cases in 4.3 minutes with no skips or retries. The strict build-tool/runtime Python advisory gate passed. This is exact-source hosted verification; final native release 03, 14 affected public cases and two Ask journeys/10 actual answer requests remain pending. The earlier release 02 public 46-case result remains dated history. No final main-branch publication or full-image vulnerability result follows from these source jobs.
