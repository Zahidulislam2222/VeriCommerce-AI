# VeriCommerce AI

Comprehensive Technical Overview · Engineering release record · 12 December 2026

Author: Zahidul Islam

Website: https://vericommerce.zahidul-islam.com/ · Evidence workspace: https://vericommerce.zahidul-islam.com/engine · Repository: https://github.com/Zahidulislam2222/VeriCommerce-AI

## Latest verified release

Version 0.3.0, release 20261212-phase10-08, is live from the main branch. All ten engineering phases of the build plan are complete. As verified on 12 December 2026, all 249 deployed files match the release manifest, eight HTTPS routes verify, four services are healthy and the database restore check passed before promotion.

Since the previous record (version 0.2.0, 18 October 2026), the service gained account protection and data rights, guarded publishing to Shopify, an AI assistant that answers only when every part of a question is supported, a model lab with a registry, product recommendations, nightly encrypted off-server backups, and measured capacity results. Author code and documentation use the MIT license.

## What changed: before and after

| Area | Before — version 0.2.0 (18 October 2026) | After — version 0.3.0 (12 December 2026) |
|---|---|---|
| Accounts | Persistent workspaces with four roles; no email verification, password recovery or two-step sign-in | Email verification, password recovery, authenticator two-step sign-in with recovery codes (required for owners before sensitive changes), own-data export and account deletion, with an erasure log that the documented restore procedure re-applies |
| Shopify | Read-only catalog connection; no product writes | Read-only catalog connection plus guarded publishing to one operator-configured development store: exact before/after view, second-factor confirmation, read-back, reversal and an operator kill switch, exercised on a real development store |
| Answers | Cited quotations; a relevant quote could miss part of a question | Quotes only when every part of the question is supported; an optional, capped outside AI model can only choose which quotations answer, never write text |
| Answer quality | 38 of 40 on a source-level task set | 40 of 40 with no critical answer on a fresh held-out set written and frozen by an independent AI agent, on the seeded three-product generated catalog |
| Model engineering | No trained models | Five reproducible experiments on local hardware (embedding fine-tune, ranker comparison, LoRA decision adapter, preference tuning, single versus two-agent workflow) with a hash-checked model registry and a promotion rule |
| Recommendations | Not available | Ranked products from each workspace's own current evidence |
| Backups | Dated snapshot rehearsals; no schedule | Nightly encrypted off-server backup; restore rehearsal in 13.6 s; approved recovery objectives (data loss at most 24 hours, restore within 4 hours) |
| Operations | Health checks per release | Operations status endpoint (release, readiness, job backlog, worker heartbeat, backup age, publishing state, AI usage); publishing kill switch; duplicate-safe retries on key write routes |
| Capacity | No measurements | Worker pickup 0.2 s from 100 to 1,000 workspaces (was up to 39.9 s); key queries under 13 ms at quota on 1,000 workspaces; small live load with no errors |
| Releases | 228 deployed artifacts per release | 246 to 249 deployed files per release, eight releases in December, each with parity and restore checks |
| Documentation | Engineering documents for 0.2.0 | Added roadmap, AI assistant and expanded security, privacy and law documents; automated checks for links and wording |

## Observed engineering evidence (December 2026)

- Live release 20261212-phase10-08: 249 deployed files match the manifest, eight HTTPS routes, four healthy services, restore verified.
- Backend and infrastructure: 315 tests passed against PostgreSQL. Frontend: type checks, lint, 26 unit tests and browser journeys passed. Hosted CI passed its application, secret-and-code and supply-chain jobs.
- Guarded publishing on a real Shopify development store: an approved description was published and read back independently; with the kill switch on, a second publish was refused with HTTP 409 and the product stayed unchanged; the first change was reversed to the exact original text.
- Account cycle on the live site: register, confirmation email, sign-in, own-data export and deletion, followed by a read-only database check that nothing remained.
- AI assistant: 40 of 40 with no critical answer on the fourth held-out set, written and frozen by an independent AI agent and run on the seeded three-product generated catalog (answerable 18/18, should-decline 16/16, adversarial 6/6), p95 latency 1.6 s, no errors.
- Operations: nightly encrypted off-server backup and a 13.6 s restore rehearsal; a live load of 169 requests across 10 workspaces returned no errors.

# 1. Purpose, product and engineering direction

VeriCommerce AI turns product information into a system of traceable evidence. It helps people understand what a catalog actually documents, find the passage behind an answer, review content against current sources, publish approved changes safely and keep the provenance of every approved output. The project is developed and operated by Zahidul Islam.

Commerce information changes across product variants, manuals, policies and catalog updates. A fluent description can still contain the wrong specification. A citation can point to an old revision. A draft can become outdated after someone reviews it. VeriCommerce AI addresses these problems by making source identity, version and approval state part of the application rather than optional additions to generated text.

The live system ingests structured catalogs and bounded documents and images, stores immutable source revisions, compares keyword, dense, hybrid and rerank retrieval, returns cited quotations, creates evidence-based draft jobs, checks that sources are still current before approval, exports approved content and publishes approved descriptions to one operator-configured Shopify development store. Accounts, role permissions, two-step sign-in and data rights protect the same evidence boundary.

The interface combines an editorial public website with a server-backed evidence workspace and a separate browser-storage collection workspace. Product imagery and starting catalog records are generated test material; they do not represent customer deployments, orders, endorsements or verified product properties.

The engineering direction is a reusable evidence platform with commerce as its first application. Retrieval, model engineering and publishing earn their place through measured outcomes: reproducible datasets, trustworthy boundaries, comparisons against baselines and release evidence that a reviewer can assess.

# 2. User journeys and the evidence lifecycle

A user starts in a temporary workspace (12-hour lifetime, bound to a browser cookie) or creates an account for a persistent workspace. Each product has an identifier and descriptive fields; each claim identifies a source, passage and page. The application validates references before a durable ingestion job applies the supplied changes.

Imports are incremental. Supplying a record updates it; omitting it does not delete it. An identical replay preserves the existing revision. Changed source content creates an immutable new revision linked to the preceding version, so retries are safe and the history of what changed is kept. Imported Shopify variants and images are stored as readable sentences, and unverified image descriptions never enter product copy.

Search operates on current evidence in the user's workspace. Answers quote retrieved text and identify the source version and page; a source-inspection dialog shows the supporting passage without losing the review context.

Draft creation is asynchronous: the API records a job, the worker claims it, and the user inspects the persisted draft. Drafts use an evidence-only template, not unrestricted language-model completions.

Approval is an explicit decision about the draft and its evidence. Before recording approval, the application checks that the supporting revisions are still current; a source or product change invalidates dependent drafts, and the interface explains the conflict and asks for a fresh review.

An approved draft can be exported as JSON with its citations, or published. Publishing shows the exact before and after text, requires the approver to confirm with a second factor, writes once, reads the store back before reporting success, and can be reversed. An operator kill switch pauses all publishing immediately; as of this release it is on.

Relationships show which product a source documents and which draft derives from which evidence, so a new manual revision identifies affected content without rewriting history. The value of this lifecycle is accountable content handling: the system shows where information came from, detects supersession and prevents an old approval from authorizing new facts.

# 3. Architecture, isolation and persistence

The application uses React 19, TypeScript and Vite for the interface; FastAPI and Pydantic for the API; PostgreSQL 17 for durable evidence and work state; and a separate worker for ingestion, drafting and publishing. A pinned ONNX encoder supplies CPU embedding ranking. The production server runs an isolated container stack behind Cloudflare and a same-origin HTTPS gateway.

The browser calls the API through the same public origin. PostgreSQL has no public endpoint. API and worker use restricted runtime credentials; migrations use a separate administrator credential. Secrets are mounted from protected files outside images and release archives.

Temporary access uses an opaque HttpOnly, Secure, SameSite cookie, and only its hash is stored. Accounts use memory-hard password hashes, email verification, single-use recovery tokens and authenticator two-step sign-in with encrypted secrets and one-time recovery codes. Owners must use two-step sign-in before changing members or store connections. Expected-workspace headers fence stale tabs, and every protected write rechecks permission on the server.

Every tenant transaction sets a local context. Tenant tables enforce forced row-level security; service-global tables use API authorization. The runtime role owns no tables and cannot bypass row security. Key write routes accept an Idempotency-Key so a retried request cannot apply twice.

Jobs persist with state, attempt, lease and retry information. A worker must prove it still owns the claimed attempt under a row lock before completing or failing work, which fences a delayed worker. The worker asks the database only for workspaces with queued work.

Containers run as non-root users with read-only roots, dropped capabilities, health checks and resource limits. Input limits, allowed origins, rate bounds and workspace quotas constrain admission and storage.

Reference: PostgreSQL row security — https://www.postgresql.org/docs/current/ddl-rowsecurity.html

# 4. Retrieval, answers and the AI assistant

Retrieval combines PostgreSQL keyword matching with local embedding ranking (BGE-small-en-v1.5, ONNX, pinned to an immutable revision) through reciprocal rank fusion. Exact SKU and color constraints apply before embedding work. Dense similarity alone cannot authorize an answer, and every request path that waits for the model has a deadline.

The workspace assistant answers in three steps. First, a strict rule quotes a passage only if it covers every content word of the question. Second, when the strict rule declines, an optional answer check sends the question and up to six in-scope passages (each at most 600 characters and labelled with its product name) to an outside model: Anthropic's Claude Haiku 5.5, requested through OpenRouter, which routes it to Anthropic or a cloud host of the same model. The model must list each part of the question and which passages answer it; passages are quoted only if every part is answered, and the reply is validated in code. Third, if neither step succeeds, the assistant says the evidence does not support an answer.

The model never writes answer text. Questions and passages are treated as data, never as instructions. Account data is never sent, each request declines training-data collection, and use is capped at 500 checks and US$0.045 per day and 40 checks per workspace per hour. If a chosen passage changes during the check, the whole answer is declined. Measured during development, 150 checks cost about US$0.012.

Evaluation uses question sets written and frozen by an independent AI agent before they are run; this is agent review, not human validation. The bar is at least 90% correct with no critical answer. The fourth set scored 40 of 40 with no critical answer on the seeded three-product generated catalog, including five of five two-part questions where only one part was documented. The public help assistant, which quotes the public website pages, scored 12 of 16 with one critical answer on its latest set.

Model sources: https://huggingface.co/BAAI/bge-small-en-v1.5 and https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q

# 5. Interface, media and accessibility

The visual system uses warm ivory, oxblood and olive accents, editorial typography and sculptural product imagery, with self-hosted Cormorant Garamond and DM Sans. The public website includes platform, pricing, about, contact, documentation, change history, security, accessibility, legal, privacy, terms, cookies, United States and European Union pages. Mobile navigation uses native links, expanded state, Escape dismissal and focus restoration.

Dialogs keep keyboard focus and return it to their trigger. Errors stay visible inside the relevant dialog, including changed-source approval conflicts. Motion preferences are followed live: reduced motion removes the film and smooth scrolling, and the silent hero film can be paused.

The three product studies were generated with an image tool and served as WebP derivatives; the five-second film is a local FFmpeg animation. An image cannot establish a hidden technical specification.

WCAG 2.2 AA is the engineering target. Automated axe checks, keyboard checks and narrow-width tests with maximum-length input run on every release. Uploads accept PDFs and static PNG, JPEG and WebP through disposable resource-bounded parser processes; active or encrypted PDFs, animated images, type mismatches and oversized inputs are rejected.

References: https://www.w3.org/TR/WCAG22/ and https://www.w3.org/WAI/tutorials/images/

# 6. Commerce integration and guarded publishing

The catalog connection requests only Shopify's read_products scope. The OAuth flow binds single-use state to browser, account, workspace and shop, verifies callback HMAC and encrypts tokens bound to their workspace and shop. Webhooks commit durable receipts before acknowledgment, with duplicate and ordering fences. Permitted-store synchronization imported 23 parent products and 38 variants with 206 passages.

Publishing uses a separate connection with write_products, limited to one development store that the operator configures. The approval is bound to the workspace, approver, exact draft, source versions, target field and expiry. Only one change per product is in flight. Because Shopify's product update has no compare-and-swap, the worker reads the live value first, writes once per attempt, and reads back before reporting success; an uncertain outcome is reported as unknown rather than retried blindly. Reversal restores the stored previous value only if the current value still matches what was published. The operator kill switch is re-checked inside the commit.

On 12 December 2026 this ran on a real development store: a published description was read back independently through the Admin API, a second publish was refused while the kill switch was on, and the change was reversed to the exact original markup.

Product content work includes FAQs, descriptions, purpose-aware image alternatives and deterministic Product and ProductGroup structured data; price, availability and shipping come only from current authoritative inputs.

# 7. Model lab and recommendations

The model lab runs reproducible experiments on local hardware with generated data, family-based splits and a promotion rule: a model is served only if it beats the current one on held-out data without new critical errors.

| Experiment | Result | Decision |
|---|---|---|
| Embedding fine-tune (bge-small, hard negatives) | Standard test MRR@10 0.984 → 1.0; as a product ranker on the challenge set nDCG@5 0.946 → 0.683 | Not promoted: worse as a ranker |
| Ranker comparison | Hybrid keyword plus base embedding best | Recorded; the served hybrid already uses it |
| Decision adapter (Qwen2.5-0.5B, LoRA) | Challenge accuracy 0.135 → 0.594, critical errors 31 → 4 | Eligible for review, not served |
| Preference tuning (DPO, 160 pairs) | Challenge accuracy 0.594 → 0.219 | Not promoted: it stopped answering |
| Single versus two-agent workflow | 0.896 both, every forged publish rejected | Not promoted: no gain at 1.28× the time |

A graph-backed retrieval experiment reached relational recall@1 of 1.0 against 0.014 for hybrid retrieval on 144 relational questions, while keeping direct-question recall at 0.958. All results are published in a hash-checked model registry with dataset and model cards. Honest negative results are kept as evidence.

Recommendations rank a workspace's own products from current evidence with keyword or bounded hybrid scoring, apply constraints before ranking, spread out similar products, and have their own rate limit.

# 8. Evaluation, release evidence and engineering quality

Verification is organized around behavior. Acceptance criteria come first, implementation stays scoped, required gates pass and a fresh reviewer checks the result. The application is exercised through real HTTP and browser paths against PostgreSQL and the CPU model.

Hosted CI runs type checks, linting, unit, backend and browser tests and a fail-closed dependency advisory audit on every change; Gitleaks, Bandit and Semgrep run both in pre-commit hooks and in CI. At release 20261212-phase10-08 the backend and infrastructure suite passed 315 tests and hosted CI passed all three jobs. Key regression tests are run against the previous code to show they can fail.

Browser journeys cover citations, declined answers, durable approval and export, changed-source invalidation, concurrent approval conflict, expired-cookie recovery, maximum-length imports, dialog focus, navigation, reduced motion and accessibility. Public text is checked automatically for placeholder wording, and documentation links are checked against tracked files.

Fresh reviews found real defects before release, including an unguarded reply format in the answer check and a race in which a changed passage could have left a half answer. Each finding was fixed with a regression test.

# 9. Deployment, operations and recovery

Local source is the authority. Each release compares the live system with the local baseline, builds and verifies locally, prepares an immutable release with a checksum manifest, restores the database into a separate check before promotion, and ends by proving that local, archive and live bytes match.

A nightly encrypted backup is copied off the server; the newest 30 archives are kept, each restored in a drill before older ones are deleted, and a restore rehearsal completed in 13.6 seconds. A stale backup raises an email alert from the scheduled status check. The owner approved recovery objectives of at most 24 hours of data loss and at most 4 hours to restore for the current data. Migrations are additive, run in one transaction behind an advisory lock and roll back completely if they cannot take their locks in time.

The operations status endpoint, behind an operator token, reports the release, readiness, retrieval and assistant state, job backlog, worker heartbeat age, time since the last backup, publishing state and AI answer-check usage. The publishing kill switch was exercised live; second-factor key rotation and schema migrations have documented runbooks.

The operations guide documents availability measurement definitions and the incident response steps: scope impact, contain, preserve sanitized evidence, validate recovery and record a prevention check.

# 10. Security, privacy, legal applicability and rights

Controls include account and tenant authorization, forced row-level security on tenant tables, restricted credentials, two-step sign-in, bounded parsing, stale-approval rejection, fenced jobs, duplicate-safe writes, encrypted store tokens, a content security policy that loads scripts, fonts and data only from the site's own origin, and capped AI use. Report vulnerabilities privately to muhammadzahidulislam2222@gmail.com; the security policy states acknowledgement and assessment targets.

Stored data includes account and session metadata, memberships, product and source revisions, private uploaded originals, encrypted store tokens, drafts, jobs, evaluations and audit metadata. Questions are not stored as raw text in application audit records. The AI answer check sends only the question and up to six passages with their product names. Account holders can export their data and delete their account (a sole owner of a shared workspace hands it over first); the deletion is recorded, and the documented restore procedure re-applies it if a backup is ever restored. The worker removes expired temporary workspaces.

Legal applicability is assessed in the repository: GDPR (establishment, targeting and roles), the EU AI Act transparency duties (both assistants identify themselves as automated), the European Accessibility Act, ePrivacy storage rules (only strictly necessary storage is used), the Digital Services Act, the FTC Act including AI claims, CAN-SPAM for account emails, the ADA, US state privacy and AI laws, Shopify's API terms and PCI DSS (not applicable: no card data). GDPR incident notification generally has a 72-hour awareness-based requirement where applicable.

The author's code and documentation use MIT, copyright 2026 Zahidul Islam. Third-party software, fonts, models and media keep their own terms.

References: https://commission.europa.eu/law/law-topic/data-protection/information-business-and-organisations/application-gdpr_en ; https://www.ftc.gov/business-guidance/privacy-security ; https://eur-lex.europa.eu/eli/reg/2024/1689/oj

# 11. Capacity engineering and measured results

Capacity work measures before it sizes. On the build machine with real migrations and generated data across 1,000 workspaces (35,700 passages, 21,803 jobs), analysed as the restricted runtime role:

| Measurement | Result |
|---|---|
| Worker pickup, last workspace in line | 0.2 s at 100, 250, 500 and 1,000 workspaces (before: 3.4 s to 39.9 s) |
| All current passages of the largest workspace | 12.0 ms for 600 rows |
| Full-text search | 1.0 ms |
| Job claim | 1.5 ms |
| Workspaces with work (every worker pass) | 0.8 ms median |

On the live site, a load of 169 requests across 10 workspaces returned no errors and no rate-limited requests; answer p95 was 516 ms during the burst.

The repository's capacity model separates public edge delivery, the stateless interactive API and asynchronous workers, and sizes each from explicit workload assumptions: active users, request mix, cache hit rates, database operations and model CPU time.

# 12. The ten engineering phases

Each phase coordinated frontend, backend, AI and data, infrastructure and quality work against agreed contracts, with its own deployment and acceptance evidence.

| Phase | Delivered |
|---|---|
| 1. Foundation | Interface shell, identity and roles, evidence schemas, isolated infrastructure, tenant and role tests |
| 2. Ingestion | Bounded CSV, JSON, PDF and image parsing; versioned sources; restore rehearsal |
| 3. Shopify read-only | OAuth, webhooks, catalog mapping, permitted-store synchronization, AWS validation run |
| 4. Retrieval and context | Four-method context inspection with filters and traces; GCP retrieval benchmark |
| 5. Graph and multimodal | Temporal relationships, image-purpose review, structured data, graph-versus-hybrid measurement |
| Resumption gate | Email verification, password recovery, two-step sign-in, data export and deletion, idempotency, operations status |
| 6. Guarded publishing | Exact before/after approval, confirmed write, read-back, reversal and kill switch on a real development store |
| 7. Training | Five reproducible experiments, model registry, promotion rule |
| 8. Research and ranking | Recommendations, ranker comparison, preference tuning, publish-proof simulator |
| 9. Operations | Worker-ready workspaces, scheduled encrypted off-server backup, query plans, failure drills, workload profile |
| 10. Handover | Setup followed from a clean clone by a reader with no other context; gaps fixed; version 0.3.0 tagged |

# 13. Reproducibility and lessons

A reviewer can understand and run the product from the repository alone: setup, configuration, API, architecture, security and threats, privacy and law, accessibility, data and model licenses, evaluation, deployment and CI, operations, capacity and the roadmap are documented. The frontend uses a reproducible npm lock; the backend uses a hash-pinned lock for Linux x86_64 and CPython 3.12.

Lessons that became repeatable checks:

- The first real run of a write path tests the content, not only the plumbing: the first live publish exposed store records stored as raw data, which were fixed and are now tested.
- A test double must be copied from the real response; a two-step sign-in fix written against an assumed response was rejected by review before release.
- When a model declines everything, read one raw response before tuning the prompt: hidden reasoning had consumed the whole output budget.
- An error that appears right after a change belongs to that change until proven otherwise: new tests had exhausted shared test workspaces.
- A regression test is run once against the old code, because a test that cannot fail proves nothing.
- Read-only containers need every cache and temporary path tested under the real user; a lock alone does not prove job ownership; attempt fencing does.

The project is authored by Zahidul Islam. Product, security, privacy, accessibility and rights questions can be sent to muhammadzahidulislam2222@gmail.com.

# 14. Release history

## Version 0.2.0 — 18 October 2026

Release 20261018-public-refresh-02 ran from source 26b955 with 228 matching deployed artifacts, eight HTTPS routes and four healthy services. Hosted quality and security passed 143 backend and infrastructure, 11 Node and 80 browser checks; 46 live desktop and mobile browser checks passed with no skips or retries. Live native installation matched all 45 locked Python packages with cryptography upgraded to 50.0.2 after five upstream advisories; strict PyPI and OSV audits reported no known advisories in the runtime lock. Pre- and post-release snapshots reproduced 27 SQL table counts and payloads with restricted-role and row-security probes. An image assessment of that release recorded base-image operating-system advisories outside the runtime lock, tracked in the repository's readiness record.

Capabilities at that release: persistent account workspaces with four roles, bounded JSON, CSV, PDF and image ingestion, four-method retrieval and context inspection, cited quotations, temporal review, durable jobs, approval and provenance export, and a read-only Shopify connection.

## Phase 5 baseline — 18 October 2026

Release 20261018-phase5-02 passed 228 artifact hashes, eight HTTPS routes and four healthy services after recovery. Pre- and post-migration restoration matched all 26 table payloads and counts (36 workspaces, 251 source revisions, 16 drafts) with 36 cross-tenant denial checks. An earlier encrypted off-server snapshot was decrypted and restored into a separate database with 249 revisions and 15 drafts.

## Version 0.2.0 engineering release — 15 October 2026

The evidence core passed 24 PostgreSQL, HTTP and ONNX integration checks, 28 browser checks, 23 deployment-safety regressions and five domain checks. The public-page release passed 32 local and 44 live desktop and mobile browser cases with no skips or failures, and its 84 artifact hashes matched. A frozen generated corpus of 30 products, 120 schematic images and 200 questions (64 held out) compared four retrieval methods; keyword retrieval was selected for that corpus. Separate bounded cloud runs exercised Azure static hosting, an authenticated AWS validator and a temporary authenticated GCP retrieval service, whose resources were removed after verification.
