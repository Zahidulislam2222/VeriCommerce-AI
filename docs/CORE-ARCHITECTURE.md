# Architecture and current capabilities

VeriCommerce AI stores evidence before producing content. **Current release (2026-12-12): version 0.3.0, `20261212-phase10-08`**, which adds account protection and data rights, guarded publishing to one operator-configured development store, the model lab and registry, recommendations and the every-part answer rule; see [release evidence](RELEASE-VERIFICATION.md). The paragraph below is the dated October record.

As verified on 2026-10-18, release `20261018-public-refresh-02` was live from source `26b955`, with 228 matching deployed artifacts, eight verified HTTPS routes and four healthy constrained services. Accounts, uploads, context/retrieval, temporal content review and read-only Shopify retain the React/TypeScript, FastAPI, PostgreSQL, durable-worker and pinned CPU embedding architecture. The security patch changes the cryptographic dependency and CI advisory gate; API version 0.2.0 and evidence formats remain unchanged. [Release evidence](RELEASE-VERIFICATION.md) separates current verification from the preceding integrated expansion. Training and store publishing were added in version 0.3.0.

```mermaid
flowchart LR
    Browser[Browser / account or temporary workspace] --> Web[Same-origin static web and reverse proxy]
    Web --> API[FastAPI / cookie identity and membership]
    API --> DB[(PostgreSQL / forced tenant RLS)]
    API --> Jobs[Durable job records]
    Jobs --> Worker[Fenced worker]
    Worker --> DB
    Worker --> Parser[Disposable bounded document parser]
    Shopify[Read-only Shopify / signed receipts] --> API
    DB --> Search[Current passages / lexical candidates]
    Search --> Rank[Optional pinned CPU embedding ranking]
    Rank --> Answer[Quoted answer / revision and page citations]
    DB --> Draft[Evidence-only draft]
    Draft --> Approve[Explicit approval / current-source check]
    Approve --> Export[JSON export with provenance]
```

> **Audit note, 2026-12-10.** The public site and API version endpoint answered on this date; release identity and artifact parity were last verified on 2026-10-18. Sections "Deployment and trust boundaries", "Data ownership", "Time, retry and admission budgets", "Decisions and review triggers", "Known design debts" and "Architecture added in phases 6–10" were added by the 2026-12-10 engineering-baseline audit and updated for version 0.3.0 on 2026-12-12. Objectives and workload numbers are owned by [operations](OPERATIONS.md) and [capacity](SCALABILITY-AND-COST.md) and are not repeated here.

## Access and persistence

Temporary browser workspaces use an opaque HttpOnly, Secure, SameSite cookie; only its hash is stored. Their default lifetime is 12 hours and the worker removes expired temporary data. Clearing cookies loses access without immediately deleting server data.

Separate account sessions and persistent workspace memberships are deployed. Salted scrypt password hashes, bounded password concurrency, login attempt limits and session limits protect the identity boundary. Owners read/edit/approve/manage memberships and the connector; reviewers read/approve, editors read/edit and viewers read. Persistent data survives logout/session expiry. Added by the resumption gate and live since version 0.3.0 (2026-12-11): email verification and password recovery by single-use emailed links; TOTP second factor with ten hashed single-use recovery codes, required within a recent window for owner and approval actions; invitations recorded by email address and accepted at sign-in or confirmation, with no email sent and the same response for known and unknown addresses; account export covering every workspace table; and three separate operations tokens for status, backup records and erasure reads.

Account identity and current membership select the tenant. `X-Workspace-ID` lets a browser tab reject requests after another tab changes its active workspace; it is an expectation, never an authorization credential. Protected mutations recheck permissions under the tenant lock so membership revocation serializes with writes. Identified reviewer accounts are required for image, relation and benchmark approvals.

Every tenant transaction sets a local tenant context. Forced PostgreSQL row-level security covers 23 tenant tables (version 0.3.0); 15 service-global application tables instead rely on their authorized API paths. Both complement application filters. The runtime role is neither superuser nor BYPASSRLS; migration uses a separate administrator. API/worker do not receive a Docker socket or administrator DSN. PostgreSQL explains owner/superuser exceptions, which is why restricted-role checks matter: [row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).

Configured origin, JSON body, request-rate and workspace quotas restrict writes. Limits cap admission/storage, not simultaneous-user capacity. Reverse-proxy trust is explicitly bounded; an observed edge address is not automatically the original visitor.

## Evidence lifecycle

1. JSON/CSV catalog imports validate product/source references and enqueue durable jobs; catalogs can initialize empty account workspaces.
2. The worker upserts supplied records; omission is not deletion.
3. Exact replay preserves current revision. Changed source content creates an immutable revision linked to its predecessor.
4. Current passages remain connected to product, source revision, page and evidence text.
5. Drafts retain their original citations. Source or product-metadata changes invalidate dependent drafts, and source revisions retire dependent relationship/image approvals.
6. Approval rechecks current evidence under transaction protection; stale/unapproved export is rejected.

PDF and static PNG/JPEG/WebP uploads attach to existing products. Parsing occurs in disposable processes with memory/CPU/wall-time/text/result limits and bounded JSON IPC. Active/encrypted PDFs, animated images, MIME mismatches and oversized inputs fail closed. Text-bearing PDF pages become attributable passages; scanned/empty pages and raster images require OCR or reviewer observation. No OCR/vision model is executed by this path.

Source deletion tombstones current evidence, clears associated uploaded original bytes and invalidates dependent approvals. Extracted historical revisions/citations remain available for lineage; this is not complete historical erasure. Generation checks stop queued old imports from silently restoring changed/deleted evidence. Exact replay deduplicates rather than creating a new logical source revision.

The original graph endpoint retains evidence/draft/supersession lineage. Additional tables store typed candidate/approved/stale relationships, temporal validity and transitive impact inspection. Approval requires current supporting evidence. Normalized scalar contradictions and curated critical technical claims block drafts; these deterministic checks do not prove general factual entailment. Graph summaries or measured graph-retrieval improvements are not claimed.

Description/FAQ drafts quote source evidence. Product/ProductGroup JSON-LD is generated deterministically with field provenance and missing/conflicting offer, visible metadata and variant checks. Missing price/currency/availability blocks output; image observations never supply those facts. Purpose-aware image review distinguishes decorative, informative and functional uses, records the reviewer, and keeps alt text separate from verified technical attributes.

## Retrieval and answer behavior

PostgreSQL text search establishes candidate subject relevance. Quantized ONNX embeddings add local ranking through reciprocal rank fusion. Dense similarity alone cannot authorize a factual answer; lexical subject matching remains required. This protects against unrelated semantic neighbors but can reduce purely semantic recall. History: from 2026-12-10 a passage had to cover half of the question's content terms. A fresh held-out set written by an independent agent on 2026-12-11 showed that rule answering two unsupported questions by quoting a related passage (27/40 correct, 2 critical), and an independent 90-question development set reproduced it (65/90, 6 critical). Since 2026-12-11 a lexical-candidate passage must cover every content term, where a term is covered by the word, a maintained synonym in `policy.json`, or a passage word whose word-vector similarity is at least 0.85 (the vectors only decide whether a term is covered, never whether a passage is relevant). A one-edit typo rule was tried and removed after review the same day: it turned real words into other words ("night"/"light", "tower"/"power", "cable"/"table") and answered unsupported questions. Measured word pairs put true synonyms and near-misses in the same 0.6–0.8 band ("wide"/"diameter" 0.71, "waterproof"/"dry" 0.72), so only very close pairs count and common synonyms live in the maintained list. Products are scoped by full name, SKU, an explicit filter, or — when none is given — an exact type word from a parent product's name, product type or category ("the lamp"); a named parent brings its variants. When type words name several products ("the lamp's audio cable"), they stay terms that a passage must cover, so one product's passage cannot answer for another. Variants are named only by their exact SKU, because their subtitle is an option title ("Black / Large") and SKUs often encode options: scoping on subtitles was tried and removed on 2026-12-10 for exactly that reason. Question-scaffolding words added to the stop list are function words only; verbs such as "come" or "keep" stay terms because they can carry the question ("Does the battery come out?"). Consequences, measured on development questions only: the independent 90-question set went from 65/90 with 6 critical to 66/90 with 0 critical; the developer's own 27-question set answers 4/10 supported (was 7/10) and declines 16/17 unsupported (was 13/17). Supported paraphrases whose key word appears in no passage ("Bluetooth version", "rain") are declined; "How loud is the volume?" is still answered because "volume" is in the battery passage. Every miss is recorded in `tests/backend/data/abstention-dev.json` and the test fails if one silently changes. Ceiling: with word coverage, no setting on the development set reached 90% without critical answers (half coverage: 73/90 with 8 critical). Separating "Bluetooth version" (answered by "Bluetooth 5.3") from "Bluetooth range" (not answered) needs language understanding; a model-based support check is the identified next step and is an owner decision (provider, cost, privacy notice). Review trigger: any production report of a wrong-product answer or wrong abstention, or an owner decision on a model-based check.

Answers are retrieved quotations with explicit citations. Absence of relevant evidence produces abstention. A quotation can still answer only part of a question: provenance is not complete entailment verification. Drafts use evidence-only templates; no open-ended paid language-model completion runs here.

The exact public encoder repository/revision/file is configured and cached. Normal startup does not download a replacement. Missing cache produces an honest lexical-only status. See [data/models/evaluation](DATA-MODELS-EVALUATION.md).

The context API separately compares keyword, dense, hybrid and deterministic reranking. Tenant/current-source/product/SKU/color/category constraints apply before model computation. Its authorized trace includes context budget, selected/excluded passages, source authority, snapshot hash and a versioned cache key. Requested unavailable methods report unavailability rather than substituting another method. Frozen synthetic results select keyword for that corpus only; they establish no general hybrid gain.

## Shopify boundary

The catalog connector permits only `read_products`; guarded publishing uses a separate `write_products` connection limited to an allowlisted development store (see the [API](CORE-API.md#guarded-publishing-phase-6)). Single-use expiring OAuth state binds browser, account session, selected workspace and shop; callback HMAC and returned shop identity are checked. Encrypted credentials bind workspace/shop; refresh/expiry, bounded pagination/throttling and a pinned API version are explicit transport concerns. An actual expired-token refresh retained exactly `read_products`, with rotated access/refresh credentials recorded in protected private recovery storage. Real OAuth installation and initial development-store synchronization passed: 23 parents and 38 variants produced 61 products, 23 sources and 206 passages. Actual SKU/color constraints selected the intended child evidence and returned a cited answer. A three-citation FAQ was blocked from preapproval export, then approved and exported with unchanged text and no publishing. Review was performed by the delegated agent. Two real HMAC-verified `products/update` events were durably applied after an explicitly approved Shopify Admin title change and restoration. Parent/child titles returned to their originals, the earlier draft was blocked from export with 409, and a subsequent full sync matched every canonical product record. These two Admin saves were separate from the connector, which made no product-write calls. Replay/delete/order/uninstall tests retain their separate provider-fixture scope.

Normalized parent products retain catalog/media observations. Stable variant child products carry exact SKU and authoritative named Color options; titles/images cannot infer color. Parent-plus-SKU/color selection exposes only eligible child passages to retrieval. Removed/deleted/uninstalled products are tombstoned; their drafts, relations and image approvals become stale while historical identifiers/citations remain. Manual input cannot overwrite the provider namespace or attach a manual child to a provider parent.

Webhooks verify raw-body HMAC and commit durable receipts with their effects before acknowledgment. Duplicate delivery IDs are idempotent and older records cannot resurrect newer deletions. Local disconnect clears tokens; it does not assert remote uninstall/revocation. The read connector has no write transport: its client refuses any query containing a mutation.

### Guarded publishing (Phase 6, implemented 2026-12-11; real-store run pending)

Store writes live in a separate module (`publishing.py`, `publisher_client.py`) with its own app credential (`write_products`, client-credentials grant, token in memory only), its own query file, and an allowlist of exactly one development store. The read connector and the assistant have no path to it.

1. **Review**: an approver previews an approved, current draft. The server reads the live description outside any transaction and stores a `publications` row (`preview`) whose `binding` hashes tenant, approver, draft id, draft text, evidence fingerprint, product, field, live value, new value and expiry.
2. **Confirm**: the same approver submits that binding before expiry. The draft must still be approved with unchanged text and evidence and the kill switch must be off. The publication becomes `queued` and its job is inserted in the same transaction (transactional outbox). A partial unique index allows one in-flight change per product.
3. **Send**: the worker claims the job, re-checks the kill switch and allowlist, marks `sending`, then (with no transaction open) reads the live value. The live value must equal the reviewed earlier value exactly, otherwise the result is `conflict` and nothing is written. The worker then commits a write marker under its unexpired lease, reading the kill switch again in that commit, writes once and reads back. The read-back, and the check for a change already applied by an earlier attempt, compare visible text, because Shopify may reformat stored HTML.
4. **Reverse**: allowed from `succeeded`, `reversal_failed` or `reversal_conflict`; writes the earlier value only if the live value still equals what was written. A reversal that sends nothing (paused, refused) returns to the status it started from.

Crash windows: after commit before send, the job is retried and the read-first rule prevents a second logical write; after send before acknowledgement, the retry finds the new value and records success; with an unknown outcome on the last attempt the status is `unknown` and a person reconciles. Shopify provides no compare-and-swap for `productUpdate`, so a merchant edit between the read and the write cannot be prevented, only detected on read-back. Deferred in Phase 6: alt text, FAQ metafields and structured data writes; multi-step workflow checkpoints beyond the single publication job.

## Durable jobs and failure boundaries

PostgreSQL holds queued/running/succeeded/failed state, leases and bounded retries. Before executing, completing or failing work, the worker checks the claimed attempt under a row lock. A resumed superseded worker cannot overwrite another attempt's result. This is fencing within the database; it is not distributed exactly-once publishing.

Fair tenant scanning covers persistent and temporary workspaces without allowing a busy early tenant to starve the unvisited tail. Explicit manual retries retain the original attempt budget and cannot replay successful/running jobs or restore deleted uploads. Shopify reads use bounded synchronous provider transactions rather than the durable import worker. Since migration 009 the worker asks the database only for workspaces that have something to act on (a claimable job, an expired lease, or a publication whose job ended without an outcome), least recently visited first. A narrow definer function returns workspace ids only and refuses to run if it could not see every workspace's jobs. Before this, a job in the last-visited workspace waited one pass and one poll interval per 100 workspaces (measured 40 s at 1,000 workspaces on the build PC); afterwards about 0.2 s at 100 to 1,000 workspaces.

Containers separate web, API, worker and database, with resource limits, nonroot users, read-only roots and narrow writable paths. Database/cache volumes persist across image changes. A schema change requires compatibility review; image rollback does not undo an incompatible migration.

The dated `20261018-phase5-02` pre/post-migration restoration reproduced all 26 table counts and payloads with restricted-role isolation, from a snapshot containing 36 workspaces, 251 revisions and 16 drafts. The separately retained authenticated AES-256-GCM off-server recovery belongs to the earlier `phase3-01` snapshot with 249 revisions and 15 drafts; it left the primary unchanged. That phase5 release's actual rollback to `phase3-01` and forward recovery returned readiness 200, preserved three approved drafts and persistent volumes, then passed 228-artifact parity, eight HTTPS checks and four healthy services. These are rehearsals; scheduled recovery, retention and ongoing RPO/RTO compliance remain unestablished. One server remains one failure domain. No multi-region failover, broad workload benchmark or continuous availability measurement is claimed. See [operations](OPERATIONS.md).

## Extension boundaries

The [roadmap](BUILD-PLAN.md) retains phase-specific external acceptance gates, followed by guarded publishing and training. The sanitized Azure Static Web Apps Free reference is actually published: nine desktop/mobile checks passed and six served assets matched local hashes. The authenticated AWS deterministic validator passed four initial and four final-source invocations; all verdicts matched local execution, with final ZIP/native parity verified. The IAM-authenticated GCP lexical smoke ran three successful health/retrieve/abstain cases against three synthetic documents, matching the local image. Its temporary service, image repository and service account were removed before the approved deadline, with 135 baseline resource payloads unchanged. Initial failed attempts remain recorded; final billing is not established. None of these bounded runs measures held-out cloud model quality or continuous backup/RPO compliance. [Cloud packages and cost boundaries](../infra/cloud/README.md) remain outside the primary critical path. Future large-scale design is specified separately in [scalability](SCALABILITY-AND-COST.md).

## Source map and evolution gates

| Concern | Source boundary / next engineering gate |
|---|---|
| Browser orchestration | `src/CoreWorkspace.tsx`, `src/core/`: scope-bound snapshots, native forms and explicit review states |
| Configuration and maintained content | `src/config.ts`, backend `settings.py`, validated `src/data/` and `backend/data/` |
| Identity and provider operations | Backend account/Shopify routes and repositories: keep membership, tokens and remote transport outside model authority |
| Evidence/currentness | Backend repository, phase repository and migrations: revision/tombstone/approval invariants across every new query |
| Worker/parser | Durable job fencing and disposable bounded parsing; future worker pools need contention and fairness evidence |
| Serving persistence | Connection-per-transaction today; a future pool must reset tenant context and reserve recovery capacity |
| Future cells | Separate tenant write authority, persistence, queues, object storage and keys; measured routing/migration/failover precedes expansion |

The current store is optimized for bounded catalogs, not an unbounded search corpus. API replicas alone do not remove model locking, transaction/connection pressure, index maintenance or storage retention. The [capacity plan](SCALABILITY-AND-COST.md) defines the workload and migration gates; [operations](OPERATIONS.md) assigns the future SLO/incident policy and [data governance](PRIVACY-AND-LEGAL.md) constrains regions and retention.

The patched candidate passed fake Fernet/AES-GCM format compatibility and tamper checks in both 46.0.6→50.0.2 and 50.0.2→46.0.6 directions. Release 02 pre/post snapshots restored matching counts and JSON payload hashes for 27 public tables, including six schema-migration records. Restricted-runtime/RLS probes cover 26 application tables and 36 cross-tenant denials. The pre-browser snapshot contains 36 workspaces, 251 source revisions and 16 drafts. Three original approved-draft UUID payloads, database/model volumes and protected runtime files remained unchanged. These checks do not establish comprehensive DDL metadata equality. Actual release 02 runtime rollback/forward remains unperformed. The retained prior phase5 image contains affected cryptography 46.0.6; see [operations](OPERATIONS.md) for the recovery risk decision and preference for patched fix-forward recovery.

## Ask assistance and interaction boundaries

The candidate Ask workspace extends the existing local retrieval assistant with explicit AI identification, maintained workflow guidance and real operator contact. It supports evidence questions, visible product scoping, corrections and fresh reruns. Public documentation/FAQ/contact remain separate help paths. Account and staff administration remain ordinary permission-checked forms; the assistant cannot manage accounts, publish, charge, send messages or run write tools.

At most six recent question texts and their visible product IDs live in page memory. Old answers/citations are not saved as conversation history. Each query still reaches the project server. Reload, Restart, identity/workspace change and leaving the workspace clear this local context; this is not a server-data deletion control. A follow-up button appears only when the current answer cites one product still present in the authorized product list. It visibly selects that product for a fresh query, without interpreting pronouns or treating prior answers as evidence.

Stop waiting aborts only the browser's read-only answer wait; the server may finish reading. Generation and identity guards cover the answer, snapshot refresh, module workspace scope and busy/error cleanup. A current search observing access loss clears private state before cookie recovery. Canceled older work cannot install a snapshot or log out a newer session. Mutations and jobs keep their existing completion/recovery contracts and are not canceled or replayed by this control.

Results are quotations, not a verdict that a conflicting source is true. Unknown answers point to current evidence, permitted import, product selection or human contact. Source content never authorizes actions. [OWASP prompt-injection guidance](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) and the [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework) inform this scoped design; they do not certify it. The candidate passed local lifecycle/real-API checks and independent frozen held-out acceptance: 38/40 relevant outcomes and 29/29 critical invariants. Two relevance misses in All products remain recorded; explicit product selection/follow-up passed. Final deployment and public/hosted execution remain separate gates. [Evaluation scope](RELEASE-VERIFICATION.md).

## Database and consistency choices

PostgreSQL is the durable source of truth for identities, memberships, product/source state, immutable revisions, citations, approvals and jobs. Version 0.3.0 has 38 application tables: 23 forced-RLS tenant tables and 15 service-global tables protected by API authorization (version 0.2.0 had 26: 19 and seven); migration metadata is a separate 39th table. The restricted runtime owns no public relations and cannot become a privileged role. Migration uses a separate administrator, an advisory schema lock and ten immutable hash-checked transactional SQL migrations (`001`–`010`).

UUID and composite identifiers, unique/hash constraints, explicit source/current-revision pointers and tombstones support deduplication and stale-evidence checks. JSONB retains product, claim and job payloads; some references remain validated by application schemas rather than foreign keys. `timestamptz` records instants with UTC runtime settings. There is no payment ledger or monetary arithmetic path. English generated `tsvector`/GIN indexes support lexical retrieval; `REAL[]` vectors support bounded local candidate ranking, not an indexed vector database. Relations, citations and versions retain lineage when evidence leaves current retrieval.

Connections are opened per transaction; there is no connection pool. Tenant context and the configured statement deadline are transaction-local. Observed PostgreSQL 17 runtime metadata uses read committed isolation, a 10-second statement deadline and 100 maximum connections. Lock, idle-in-transaction and whole-transaction timeouts are zero in that observed configuration. Internal database TLS is disabled: private networking is not proof of encrypted transport. TLS validation or an explicit justified transport design is a merchant-data gate.

Read committed does not give one stable snapshot across separate queries or requests. Selected writes instead use tenant advisory locks, row locks, fresh authorization and current-revision comparisons. Approval/export reject stale citations; the browser verifies identity/session checkpoints and expected workspace headers. Durable worker claims use `SKIP LOCKED`, leases and attempt fences. Effects and successful completion commit together; fixed-delay retries are bounded. Shopify sync is synchronous and bounded; a verified webhook receipt/effects transaction precedes acknowledgment. No transactional outbox or exactly-once external-write guarantee is claimed.

```mermaid
sequenceDiagram
    actor User
    participant UI as Same-origin Ask UI
    participant API as Authorized API
    participant DB as PostgreSQL current evidence
    User->>UI: Question and visible product scope
    UI->>API: Read-only answer request / expected workspace
    API->>DB: Tenant transaction / current candidates
    DB-->>API: Current passages and revisions
    API-->>UI: Quotes or abstention / citations
    UI->>API: Existing identity and workspace snapshot checks
    API-->>UI: Verified current account / products / sources
    UI-->>User: Current answer or clear-and-recover on access change
    Note over UI: Stop or navigation fences every old continuation
```

```mermaid
sequenceDiagram
    actor Reviewer
    participant UI as Review UI
    participant API as Authorized mutation
    participant DB as PostgreSQL
    Reviewer->>UI: Approve a displayed draft
    UI->>API: Exact draft ID / expected workspace
    API->>DB: Lock tenant / recheck membership and current citations
    alt Evidence changed or permission revoked
        DB-->>API: Stale revision or denied role
        API-->>UI: Conflict or authorization failure
        UI-->>Reviewer: Refresh evidence / no success claim
    else Still authorized and current
        API->>DB: Commit approval and audit together
        API-->>UI: Committed result
        UI-->>Reviewer: Refresh verified state
    end
    Note over UI,API: An ambiguous write timeout is not an automatic replay
```

The deployment boundary is the existing HTTPS gateway, a static web/API proxy, separate API and worker containers, private PostgreSQL networking and owned data/model volumes. Cloud component contracts remain separate from this complete application. One host is a shared failure domain; current source/state separation does not establish high availability.

Representative query plans/skew, N+1 behavior, cursor pagination, connection exhaustion, deadlock/uncertain-commit matrices, long backfills, storage exhaustion, vacuum/statistics/slow-query alerting, failover, engine upgrades and complete metadata/PITR recovery remain unverified. Selected transaction/lease/isolation/restore tests establish only their tested paths. Zahidul owns measurement and rollout decisions before valuable merchant data or larger operating commitments. A pool, vector extension, cache, broker or service split needs measured contention and recovery criteria, not a technology checklist. See [readiness](RELEASE-READINESS.md), [operations](OPERATIONS.md) and [capacity](SCALABILITY-AND-COST.md).

## Deployment and trust boundaries

```mermaid
flowchart TB
    subgraph NET["Untrusted network"]
        U["Browser"]
        SP["Shopify platform"]
    end
    EDGE["Public edge: DNS and CDN proxy, public TLS"]
    subgraph HOST["Shared server: one failure domain"]
        GW["Shared HTTPS gateway: origin TLS, per-site config"]
        OTHER["Other projects' stacks"]
        subgraph STACK["Project network: private, resource-limited containers"]
            WEB["web: static files and API proxy, loopback port only"]
            API["api: restricted database role, no Docker socket"]
            WRK["worker: durable jobs, same restricted role"]
            PAR["parser: disposable bounded child process"]
            PG[("postgres 17: no published port")]
            DBV[("database volume")]
            MV[("model cache volume")]
        end
    end
    subgraph CLOUD["Independent reference pieces: synthetic data only"]
        AZ["Azure static reference site"]
        LAM["AWS validator: authenticated invoke"]
        RUN["GCP benchmark: removed after its run"]
    end
    OFF[("Operator machine: nightly encrypted dumps, 30-archive retention")]
    U -->|HTTPS| EDGE --> GW --> WEB --> API --> PG
    SP -->|"HMAC-signed webhooks"| EDGE
    API -->|"read-only GraphQL, bounded"| SP
    WRK -->|"guarded description write and read-back, development store only"| SP
    WRK --> PG
    WRK --> PAR
    PG --- DBV
    API --- MV
    WRK --- MV
    PG -.->|"dump, encrypt, copy"| OFF
    GW --- OTHER
```

Trust boundaries, outermost first:

| Boundary | What crosses it | Control today | Not established |
|---|---|---|---|
| Network → edge → gateway | Browser requests, signed webhooks | Public and origin TLS, security headers, body limit, request-rate limit, origin and fetch-site checks on mutations | No web application firewall rule set of our own; bot controls are rate limits only |
| Gateway → project stack | Proxied requests | Loopback-only published port, explicit trusted-proxy address, per-site gateway file | Shared gateway is operated for several projects; another project's change is detected, not prevented |
| API/worker → database | SQL as a restricted role | Forced row-level security on tenant tables, transaction-local tenant context, no schema ownership, separate migration administrator | Transport encryption inside the private network is off; statement, lock and idle-in-transaction timeouts are set (see time budgets below) |
| Worker → parser child | Untrusted file bytes in, JSON result out | Memory, CPU, wall-time, page, pixel and result-size limits; JSON-only pipe; fail closed | No network egress control specific to the child beyond the container's |
| API → Shopify | OAuth exchange, read-only queries | One-use bound state, pinned API version, encrypted tokens bound to workspace and shop, bounded pages and retries | Remote uninstall/revocation is not asserted by local disconnect |
| Worker → Shopify (publishing) | One approved product description per publication, development store only | Separate `write_products` credential outside any model tool, approver's second-factor confirmation, read before and after the write, kill switch re-checked in the commit | Publishing to merchant stores |
| API → outside model (answer check, optional) | The question and up to six passages with product names | Daily, cost and per-workspace caps; 6 s timeout; training-data collection declined; reply validated to passage labels only | A data processing agreement with the provider |
| Project → clouds | Synthetic fixtures only | Authenticated invocation, no merchant data, independent of the primary path | Infrastructure state is local and unencrypted; no remote locking |
| Operator → server | Deployment and recovery | Key-based access, immutable release manifests, drift check before change | No second operator; the live runtime database password was rotated in Phase 9 with the old value proven rejected; wider revocation drills not performed |

One server is a single failure domain for the whole application. Database and
application share that host, so a host loss is an outage and, without a current
off-server backup, data loss.

## Data ownership

| Data | Source of truth | Derived copies | Deletion today |
|---|---|---|---|
| Accounts, sessions, memberships | PostgreSQL identity tables | None | Logout and expiry remove sessions; the account holder can export their data and delete the account, unless they are the last owner of a workspace that has other members (erasure log re-applied by the restore procedure) |
| Products, variants | PostgreSQL; for connected stores the provider record wins and manual input cannot overwrite its namespace | Search vectors, embeddings | Removed with their workspace when an account deletion removes it; otherwise tombstone on provider delete or uninstall; history retained |
| Sources and revisions | PostgreSQL immutable revisions with current pointers | Passages, text-search vectors, embeddings | Removed with their workspace when an account deletion removes it; otherwise source delete tombstones current evidence and clears uploaded bytes; extracted historical revisions remain |
| Uploaded original files | Private storage, tenant scoped | Extracted revisions | Cleared on source delete or with their workspace |
| Drafts, approvals, exports | PostgreSQL, bound to cited revisions | Exported JSON held by the user | Invalidated when evidence changes; removed with their workspace when an account deletion removes it |
| Jobs and audit events | PostgreSQL | None | Bounded by quota trimming; removed with their workspace |
| Webhook receipts | PostgreSQL, keyed by delivery identifier and body hash | None | Bounded by quota |
| Backups | Encrypted archives on the operator machine | None | The nightly backup job (operator-side, outside this repository) keeps the newest 30 archives, each restored in a drill before older ones are deleted; manual archives are kept |
| Assistant question history | Browser page memory, at most six questions | None | Cleared on reload, restart or workspace change; nothing stored server-side |

Account and workspace export and deletion exist since version 0.3.0 (gate G12), with an erasure ledger re-applied after a restore. Propagation to exported copies outside the service remains the recipient's responsibility.

## Time, retry and admission budgets

Values are the defaults in the typed settings and frontend configuration;
deployed overrides are private. One owner per value: backend `settings.py`,
frontend `src/config.ts`, proxy values injected from the deployment descriptor.

| Hop | Deadline | Retries | Admission bound |
|---|---|---|---|
| Browser → API (interactive) | 90 s client abort | One automatic snapshot retry; none for writes | Per-session requests per minute; body size limit at proxy and API |
| Browser job polling | 120 s, 1 s interval | None after timeout | One poll loop per submitted job |
| Proxy → API | Connect and read timeouts from the deployment descriptor | None | Body size limit |
| API → database | 5 s connect, 10 s statement, 5 s lock wait, 60 s idle in transaction (startup refuses a value that does not exceed the 30 s Shopify operation budget, or the 40 s benchmark budget plus one 5 s embedding wait) | None | Engine connection limit; no pool |
| API → password hashing | 2 s queue wait | None | Bounded concurrent hashes |
| API → Shopify | 10 s per call, 30 s per operation | Up to 3, only on throttling, 1–5 s capped backoff honouring retry-after | 20 pages × 25 items |
| Worker job | 120 s lease, 30 s heartbeat timeout | 3 attempts, fixed 3 s delay | Per-tenant job quota; least-recently-visited rotation over workspaces that have work |
| Worker → parser | 10 s wall time | None; job-level attempts apply | Upload bytes, pixels, pages, text and result size |
| Embedding inference | 5 s per query, then lexical fallback | None | Batch size; one inference at a time per instance |
| API → answer check | 6 s per call | None | 500 checks and US$0.045 per day; 40 per workspace per hour |
| Worker → Shopify publishing | 10 s per call | One write per attempt; a throttled write ends the attempt and the next attempt reads the store first | One change in flight per product |

Retries do not multiply across layers today: writes are never retried by the
browser, provider retries stay inside the 30-second operation deadline, and job
attempts are fenced. One gap remains: the 90-second client deadline is far
above the proposed 5-second interactive objective, and there is no server-side
request deadline or cancellation propagation. Embedding inference and lock and
idle-in-transaction waits gained deadlines in the 2026-12-10 resumption gate.

## Decisions and review triggers

| Decision | Alternatives considered | Consequence accepted | Review when |
|---|---|---|---|
| Modular API plus one worker, deployed together | Separately owned services | One release unit; no independent scaling or data ownership | A component needs its own release cadence or scaling, shown by measurement |
| PostgreSQL for records, job queue, text search and small vectors | Message broker, search engine, vector index or database | One store to operate and back up; queue and search share its capacity | Queue-age or search-latency objective is missed because of database contention, or the corpus outgrows exact candidate scoring |
| Hand-written SQL with hash-verified migrations | ORM with generated migrations | Explicit SQL and mapping code; full control of locks and policies | Migration volume makes hand-review error-prone |
| New connection per transaction | Application pool or external pooler | Measured on 2026-12-10 against local PostgreSQL 17 over loopback TCP (300 runs each): opening a connection per transaction costs p50 12.8 ms / p95 24.1 ms, against 1.5 / 2.0 ms on a reused connection. Tenant context is set transaction-locally and reads empty after commit, so a pool would not carry it across requests | Interactive latency budget is exceeded by connection time, or connections approach the engine limit |
| Extractive cited answers with a pinned local CPU encoder | Hosted generative model | No per-request provider charge and no data leaving the server for the strict rule; limited synthesis. Since `-07` an optional, capped answer check sends the question and up to six passages to an outside model that may only choose passages ([AI assistant](AI-ASSISTANT.md)) | Owner-approved budget, provider data review, and a held-out evaluation showing a gain |
| Compose stack on one shared server | Kubernetes, managed platform services | Single failure domain; manual scaling; lowest cost | An availability objective a single host cannot meet, or a measured capacity ceiling, with approved spend |
| Unencrypted database transport on the private Compose network | `sslmode=verify-full` with a private certificate authority | Database traffic stays on one host's internal bridge network; PostgreSQL publishes no host port. Encryption would protect only against an attacker already on the host | The database moves to another host or a managed service, or the network is shared with untrusted containers |
| Opaque server-side sessions in cookies | Self-contained signed tokens | A database read per request; immediate revocation | Read cost becomes material at measured scale |
| Request-rate counters in PostgreSQL | In-memory cache service | A write on each request; correct across instances | Measured write overhead on the request path |
| Synchronous bounded store sync inside the request | Durable background job | Catalog pages and the OAuth code exchange run with no transaction or lock held; products are written in one short transaction after re-checking the connection. Refresh-token rotation stays under the connection row lock because rotated refresh tokens are single-use; that is one provider call bounded by the 10 s timeout | Catalogs beyond the 20 × 25 bound, or sync time beyond the interactive deadline |
| Local infrastructure state for three small cloud roots | Remote encrypted backend with locking | No concurrent-run protection; protection relies on private storage | Before any persistent cloud resource beyond the reference pieces, or a second operator |
| Private filesystem for evidence files behind an adapter | Object storage | Tied to the host's disk and backups | Storage growth or a second application host |

Unselected by decision, not by omission: Kubernetes, a cache tier, a message
broker, read replicas, partitioning and regional redundancy. Each needs a
measured trigger above and separate cost approval.

## Known design debts

Found by the 2026-12-10 source audit. Status after the resumption-gate work, which is live since version 0.3.0:

- Partly resolved: structured JSON logs with request identifiers and a
  token-protected status check exist. There are still no metrics or traces.
- Resolved: readiness reports a distinct degraded state when the embedding
  model is unavailable.
- Partly resolved: audit trimming and rate-limit purging now have indexes. A
  request still opens three to four database connections.
- Open: three in-process limits (password concurrency, benchmark and retrieval
  locks) apply per instance and would multiply with more API replicas.
- Resolved: drafts, relations, ingestions, evaluations and store syncs accept an
  idempotency key.
- Open: list endpoints are bounded by quota rather than paginated, and three
  repository paths issue one query per item.
- Partly resolved: status columns have validated check constraints. Four
  references are still validated only in application code.
- Open: there is no dead-letter state distinct from failed, and no lease
  renewal for long jobs.
- Resolved: the assistant has an off switch, a dedicated quota and a feedback
  route.
- Resolved when email delivery is configured: registration no longer reveals
  whether an address exists. Without email delivery it keeps the immediate
  sign-in behaviour.

## Architecture added in phases 6–10

This diagram was drawn as the plan for phases 6–10, which shipped in version 0.3.0: guarded publishing with a separate credential, read-back and a kill switch; the model and dataset registry (no model is promoted to serving); structured logs with correlation identifiers; and scheduled encrypted off-server backups with a restore drill. Alert delivery by email was verified for a manually started status check (scheduled-run failures were not separately forced); metrics and a synthetic user journey are not yet in place; see the [roadmap](ROADMAP.md). Publishing's exact contract is in the [API reference](CORE-API.md#guarded-publishing-phase-6).

```mermaid
flowchart LR
    subgraph NOW["Implemented"]
        API2["API"] --> PG2[("PostgreSQL")]
        WRK2["Worker"] --> PG2
    end
    subgraph P6["Phase 6: guarded publishing"]
        OUT["Transactional outbox"] --> PUB["Publisher worker: separate credential, kill switch"]
        PUB -->|"write, then read back"| SHOP["Shopify write API"]
        CHK["Workflow checkpoints in the application store"]
    end
    subgraph P78["Phases 7–8: model lab"]
        EXP["Permission-aware dataset export"] --> LAB["Isolated training runtime"]
        LAB --> REG["Model and dataset registry: digests, licences, promotion state"]
        REG -->|"promoted only"| API2
    end
    subgraph OPS["Gate and Phase 9: operations"]
        LOG["Structured logs and correlation identifiers"]
        MET["Metrics, synthetic journey, alerts"]
        BAK["Scheduled encrypted backups and restore drill"]
    end
    PG2 --> OUT
    PG2 --> CHK
    PG2 --> EXP
    API2 -.-> LOG
    WRK2 -.-> MET
    PG2 -.-> BAK
```

Rules that hold across these phases: the model and the assistant never receive
publishing credentials; training never runs on the shared server by default and
never sees store credentials; every external effect is driven from committed
state and reconciled by reading the result; no component is added without a
rollback path and a failure test.

Official PostgreSQL references: [read committed semantics](https://www.postgresql.org/docs/17/transaction-iso.html), [row security and role exceptions](https://www.postgresql.org/docs/17/ddl-rowsecurity.html), [statement/lock/transaction deadlines](https://www.postgresql.org/docs/17/runtime-config-client.html), [TLS verification](https://www.postgresql.org/docs/17/libpq-ssl.html).
