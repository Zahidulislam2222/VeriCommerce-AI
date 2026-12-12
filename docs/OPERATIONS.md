# Operations, recovery and availability

This document separates existing recovery evidence from operating targets. The current deployment runs on one shared server with a nightly encrypted off-server backup and approved recovery objectives (data loss at most 24 hours, restore within 4 hours). The 99% availability objective below is a target: a rolling availability history, contractual SLA and staffed round-the-clock on-call are not yet in place. The staged path is in the [roadmap](ROADMAP.md).

## Observed operational evidence

### December 2026 (version 0.3.0)

- Releases `20261212-phase10-04` to `-08` were each deployed local-first and verified: 246 to 249 deployed files matching each release manifest, eight HTTPS routes, four healthy services and a verified database restore before promotion.
- A nightly encrypted off-server backup runs, and a restore rehearsal completed in 13.6 s; both are measured against the approved recovery objectives below.
- The operations status endpoint, behind an operator token, reports the release, readiness, retrieval and assistant state, job backlog, worker heartbeat age, time since the last backup, publishing state (enabled and paused) and AI answer-check usage.
- The publishing kill switch was exercised live: with it on, a publish request was refused with HTTP 409 and the store was unchanged.
- A small live load (169 requests across 10 temporary workspaces) returned no errors and no rate-limited requests.

### October 2026 (version 0.2.0)

As verified on 2026-10-18, release `20261018-public-refresh-02` was live from source `26b955`, with 228 matching deployed artifacts, eight verified HTTPS routes and four healthy constrained services.

The release 02 running API/worker image matched all 45 runtime pins, including cryptography 50.0.2/OpenSSL 4.0.3; native fake 46→50 Fernet/AES-GCM compatibility and tamper/wrong-key checks passed. Five served assets matched local bytes. Pre/post 409,783-byte populated snapshots restored exact counts and JSON payload hashes across 27 public SQL tables, including six schema-migration records. Restricted-runtime/RLS probes cover 26 application tables and 36 cross-tenant denials. The pre-browser snapshot contains 36 workspaces, 251 source revisions and 16 drafts. All three original approved-draft UUID payloads, database/model volumes, three protected runtime files and 17 observed gateway files remained unchanged. This is not comprehensive DDL metadata equality. All 46 actual public desktop/mobile checks passed; hosted quality/security passed on source `26b955`, with 143 backend/infrastructure, 11 Node and 80 browser checks. Actual release 02 runtime rollback/forward remains unperformed. The isolated patched source passed 143 checks and fake bidirectional cryptographic compatibility/tamper checks; those are not a substitute for runtime recovery.

The dated phase5 release `20261018-phase5-02` passed 228 artifact hashes, eight HTTPS routes
and four healthy constrained services after recovery. Its application code and frontend assets match
the preceding expansion, which passed 46 live desktop/mobile checks; current
Shopify import, cited answer and draft approval/export were exercised separately.
Account workspaces persist beyond session expiry; the worker expires temporary
workspaces only. See [release evidence](RELEASE-VERIFICATION.md).

Its phase5 pre/post-migration restoration matched all 26 table payloads and
counts: 36 workspaces, 251 source revisions and 16 drafts, with restricted-role,
absent-context and 36 cross-tenant denial checks.

An earlier phase3 populated snapshot was transferred off-server, encrypted with AES-256-GCM,
authenticated-decrypted and restored into a separate rehearsal database. All 26
table counts and payload hashes matched: 36 generated/account workspaces, 249
source revisions and 15 drafts. Restricted-role, absent-context and 36 cross-tenant
denial checks passed; the primary database stayed unchanged. Original, encrypted
and decrypted archives were retained with the key recorded separately in private
recovery storage. This establishes the tested snapshot, not a backup schedule.

The phase5 release's actual rollback to the preceding configuration release and forward recovery both
served readiness 200. All three persistent approved drafts retained their exact
combined payload hash, database mount identities stayed unchanged and final228
artifact parity passed. Both releases use identical application code: this
rehearsal does not prove rollback to the older pre-account schema/runtime.

Prior release `20261015-release-01` (version 0.2.0) passed populated restoration into a separate database: 29 generated test workspaces, 206 source revisions and 13 drafts. All 11 table payload counts/hashes matched; restricted-role, absent-context and cross-tenant RLS probes passed. Actual application rollback exposed API 0.1.0, then forward recovery restored API 0.2.0 and the original approved draft's exact hash; persistent volumes were preserved.

The initial forward file-set gate failed. Exact read-only replay found the complete 84-hash file set plus its manifest and no extras/missing/symlinks. An unchanged operator retry passed; the initial cause is unverified. Final route/TLS/four-service health/parity and 16 unchanged gateway hashes passed. Final actual public desktop/mobile browser revalidation passed 44/44, with zero skipped, flaky or failed cases.

Earlier recovery history follows; these snapshot rehearsals do not prove continuous backup scheduling or measured recovery targets.

The evidence-core release was restored into a separate database with exact table payload hashes and restricted-role/tenant-isolation probes: 15 test workspaces, 106 source revisions and 7 drafts. Those counts are test records, not customers. Actual application rollback served the previous frontend and disabled the API; forward recovery restored it and preserved a previously approved draft's exact content hash.

The subsequent public-page release preserved the existing API/worker/database identities and backend image. Its new frontend rollback path passed 15 safety regressions, but no additional actual database restoration or runtime rollback was performed for that frontend-only change. A successful rehearsal proves recoverability for the tested state; it does not establish scheduled recovery-point or recovery-time performance.

### Security scope of retained recovery images

The retained phase5 emergency runtime contains `cryptography==46.0.6`, with the known advisories recorded in [release evidence](RELEASE-VERIFICATION.md). Retaining that image preserves a historical recovery artifact; it does not make the prior runtime security-patched. No actual release 02 runtime rollback/forward has been performed. Database restoration, native 50.0.2 verification and fake bidirectional ciphertext checks have separate scopes and do not establish a newly exercised live switchback. Prefer fix-forward or a reviewed patched recovery image. Emergency use of the affected prior runtime requires Zahidul's explicit risk decision, isolation of its exposure and immediate patching.

### Public-refresh candidate safety abort

The first public-refresh candidate was not promoted: a gateway drift safety check stopped the operation before database cutover. The original application services were restarted and reverified, and three previously approved drafts remained intact. Outage duration was not measured. This failed attempt is separate from the final release 02 verification and is not recorded as a deployed release.

[Release readiness](RELEASE-READINESS.md) assigns explicit evidence states and merchant-production blockers, including recovery objectives and response ownership.

## Proposed 99% availability SLO

**Status: future target, not observed uptime or a customer SLA.** Start measurement only after instrumentation, coverage and alert delivery have been validated.

| SLI | Definition | Proposed target |
|---|---|---|
| Interactive availability | Good eligible requests / all eligible requests, over rolling 30 days | At least 99% |
| Interactive latency | Eligible non-model requests completed within 1 second / eligible requests | At least 95%, after workload validation |
| Interactive tail latency | Eligible non-model requests completed within 2 seconds / eligible requests | At least 99%, after workload validation |
| Job acceptance | Valid requests durably acknowledged within 2 seconds / eligible submissions | At least 99%, measured separately |
| Job outcome | Accepted jobs reaching a usable terminal result within the agreed class deadline / accepted jobs | Define per workload after CPU benchmarks; failures/cancellations reported separately |
| Evidence freshness | Accepted, valid source changes visible to current-evidence reads within 60 seconds / accepted valid changes | At least 99%, subject to ingestion workload validation |

Eligible interactive traffic is well-formed in-scope product/evidence/search/draft-read/approval traffic from admitted workspaces. Good responses have the expected success schema, no server failure and complete within the proposed 5-second interactive deadline. This deadline still requires implementation, cancellation and workload validation before SLO measurement starts. Invalid input, expired credentials and genuinely over-quota clients are counted separately. Capacity-driven rejection or unexpected429 for an otherwise admitted eligible request is a bad event; excluding overload would hide failure. Missing telemetry is reported as unknown coverage and cannot be silently called success.

Measure website delivery and working API separately; a healthy static page must not hide unavailable evidence functionality. Readiness probes supplement, not replace, real user-journey signals. Valid abstention is a successful transport/business response; unsupported factual content is a separate correctness failure.

The request error budget is **1% of eligible requests** in the rolling window. At one million eligible requests that permits 10,000 bad events. A time-based equivalent at continuously observed full outage is 432 minutes in 30 days (7 hours 12 minutes); it is not interchangeable with a traffic-weighted request budget. A 4-hour full outage would consume about 56% of that time-equivalent allowance.

Proposed actions: record budget consumption daily; pause nonessential releases when the window is exhausted; permit recovery/security fixes; investigate sustained burn above 1× and page the operator for a validated fast-burn alert. Choose multiwindow thresholds from actual traffic and incident simulations to avoid paging on one sparse request. Publish window, numerator, denominator, coverage and burn—not a bare uptime percentage. Google distinguishes SLIs, SLOs and contractual SLAs: [SRE definitions](https://sre.google/sre-book/service-level-objectives/), [SLO implementation](https://sre.google/workbook/implementing-slos/).

### Measurement activation and ownership

Zahidul Islam owns the initial service and release decision. Before activating the SLO, assign a reachable incident responder and recovery substitute, validate alert delivery, record coverage gaps and accept the workload/cost envelope. The current service has no staffed continuous on-call rota.

Measure API availability at the user-facing gateway plus application outcome, using bounded route templates/status/deadline labels. Count a 200 response with an invalid success schema or unusable result as a failed journey where that contract applies. Measure upload acceptance separately from successful terminal processing; an accepted202 must not hide a failed job. Keep source freshness separate from the invariant that retired or superseded evidence cannot be used for a new approval. Cross-tenant disclosure and approval-integrity failures trigger an incident regardless of the availability budget.

Use synthetic journeys for login → import → current search → citation inspection → approval/export and separately monitor public page delivery. Correlate a random request ID, job ID and release ID through gateway/API/worker without logging credentials, raw questions or source content. Do not use email, tenant IDs or product IDs as unbounded metric labels. Proposed sparse-traffic fallback is a synthetic result with its own denominator; never combine it with user-request counts as though they were the same population.

| Proposed trigger | Action / owner |
|---|---|
| 14.4× burn over both 1 hour and 5 minutes | Notify incident responder; inspect recent releases, dependency errors and admission pressure |
| 6× burn over both 6 hours and 30 minutes | Escalate sustained failure, contain the affected workload/cell and prepare compatible rollback |
| Budget exhausted or telemetry coverage lost | Release owner pauses nonessential changes; allow reviewed recovery/security work and restore trustworthy measurement |
| Queue age/freshness deadline breach | Worker owner reduces admission, exposes delay and reconciles accepted work before retrying |

These are proposed alert starting points, to be calibrated with a minimum useful event volume and fault exercises. Record false positives, missed incidents and delivery failures before enabling paging. Maintain a daily budget report and a monthly review of eligibility, latency classes, retention, cost and unresolved operational risk. No 30-day success percentage is published until the entire window and measurement coverage are available.

## Proposed backup and restoration policy

For the current release (generated and permitted data only) the owner approved **RPO≤24 hours** and **RTO≤4 hours** on 2026-12-11; the nightly backup and the 13.6 s restore rehearsal are measured against them. These are not approved recovery objectives for valuable merchant data. RPO is maximum acceptable data loss relative to the incident; RTO runs from incident declaration through validated service recovery. Before onboarding, Zahidul and the data owner must agree acceptable objectives from the data value, failure risk and operating cost, then measure them in representative isolated recovery exercises. Point-in-time restoration checks do not establish either objective.

In place today: a nightly consistent PostgreSQL dump, encrypted and copied off the server, a 30-archive retention rule, a restore drill before older archives are deleted, and an email alert from the scheduled status check when the last backup is too old. Still required before valuable durable data is accepted: an assigned operator, model/release manifests and protected configuration in the backup set, separate handling of future evidence objects, independently recoverable keys, account-retention and legal-hold rules, restricted access, and a second alert channel.

Restore procedure:

1. Preserve the primary database and incident evidence; select a known compatible release and verified backup.
2. Verify archive hashes, completeness and protected permissions before restore.
3. Restore into a separate empty database with an appropriately privileged maintenance role.
4. Restore grants and restricted role settings; compare all-table payload hashes, counts and schema migration hashes.
5. Test forced RLS with two tenants and absent tenant context; exercise a source, draft, approval and export.
6. Before exposure, re-apply account erasures from the off-database erasure ledger with the `data_rights` `reapply` command (the operations endpoint exposes the erasure identifiers the ledger records); record backup-age loss.
7. Promote only after readiness, real HTTP/UI and source-version checks pass. Record start/end times, observed RPO/RTO and failures.

A database dump alone excludes evidence files, secrets and models unless explicitly covered. Restoring a newer schema with an older image can fail; use expand/contract migrations or a separately reviewed data recovery plan. Never claim image rollback reverses migrations. [PostgreSQL backup methods](https://www.postgresql.org/docs/17/backup.html).

## Incident response

The initial operator is Zahidul Islam; report through the [security policy](../SECURITY.md) or contact page. No guaranteed response time is offered. Proposed severity1: isolation breach, data corruption, suspected credential theft or complete critical-path outage; severity2: sustained degraded retrieval/queue/approval; severity3: limited noncritical defect.

Declare and timestamp the incident, freeze risky changes, scope impact, preserve sanitized evidence, and contain the narrow affected service. For corrupted or stale data, block new approvals before attempting recovery. Revoke/rotate affected credentials through the protected operator path; a deployment rollback is not credential rotation. Do not restart shared services or delete unrelated containers.

Prefer fix-forward or a compatible reviewed patched recovery image for application regressions; use independent restore when data recovery is required. The retained affected phase5 image requires the explicit emergency risk decision described above before any use. Validate health, readiness, tenant isolation, citations, approval version fences, persistent draft content, public TLS and artifact parity before closing. Record impact, timeline, root cause, fix, evidence and a prevention gate. For personal-data incidents, assess jurisdiction-specific notification duties with appropriate legal support.

## Monitoring and routine maintenance

Required future telemetry: route success/latency, readiness, queue age/attempts/fencing conflicts, worker heartbeat, expiry cleanup, database connections/locks/disk, model/fallback status, backup freshness/restore success and artifact drift. Never label raw query text, source text, credentials or cookie tokens as metrics. Bound log/trace retention and cardinality.

Review security updates and pinned revisions, rotate credentials, verify disk headroom, rehearse recovery after schema/role changes, and check exports before workspace expiry. Load and failure tests belong on isolated owned environments; public or shared-host stress testing needs separately verified headroom and authorization.

## Schema migrations

Migrations run in one transaction behind an advisory lock, with the configured database lock wait (`VC_DB_LOCK_TIMEOUT_MS`, 5 s by default). An index build such as migration 009's blocks job inserts and updates while it runs. If a long ingestion or upload transaction holds the jobs table, the migration stops at the lock wait and rolls back completely, with nothing recorded in `schema_migrations`. Run it again when the long transaction has finished, or stop the worker first. A migration that reports success has also called both definer functions (`ops_job_summary`, `worker_ready_tenants`) on the migration connection, so a function owner that cannot see every workspace fails the migration instead of starving the worker. The runtime role's EXECUTE grants are checked by the test suite, not by the migration.

## Second-factor key rotation

`VC_MFA_ENCRYPTION_KEY` seals authenticator secrets and keys the recovery-code digests. To rotate it (for example after suspected exposure):

1. Generate a new Fernet key and set `VC_MFA_ENCRYPTION_KEY=<new>,<old>` (newest first); restart the API. New secrets and codes use the new key; existing ones still verify under the old key.
2. Each successful authenticator sign-in re-seals that account's secret under the new key. Ask users to choose **New recovery codes** so their codes move to the new key too.
3. Recovery codes issued before step 1 stop working when the old key is removed; their digests cannot be counted or migrated. Tell two-step users beforehand to choose **New recovery codes**.
4. Remove the old key only after re-sealing is complete. An account whose secret is still under the old key afterwards cannot complete two-step sign-in and needs an operator-assisted reset. Count how many remain first (decrypt-test each `account_mfa.encrypted_secret` against the new key alone, offline), and record the decision.

Locally tested on 2026-12-10 (`test_mfa_key_rotation_keeps_factors_and_codes_working`); not yet exercised on a deployed server.

## Publishing kill switch

Pausing stops every store write that has not been sent yet: the worker reads the flag when a job starts and again in the commit just before the write request, and each attempt sends the write at most once (a throttled write is not resent within the attempt). After a pause, a request already on its way to Shopify cannot be recalled; one that was throttled is reported as `unknown`, because the write marker was recorded before it. Pausing does not undo writes already made.

1. Pause: `POST /api/ops/publishing` with `{"paused": true}` and `Authorization: Bearer <publishing token>` (digest in `VC_OPS_PUBLISHING_TOKEN_SHA256`). Confirming new changes is refused; a queued publish ends as `failed` with "Publishing was paused by the operator; nothing was sent", and a queued reversal returns to the status it started from with the same reason. If an earlier attempt may already have written, the change is marked `unknown` for a person to reconcile instead.
2. Check: `GET /api/ops/status` shows `publishing.paused`.
3. Resume with `{"paused": false}`. Refused changes are not resent automatically; approvers review them again.
4. To stop publishing entirely, set `VC_PUBLISHING_ENABLED=false` and restart, or revoke the publisher app's installation on the store.

Policy (proposed 2026-12-11, owner to approve): pause on any `conflict` or `unknown` outcome that is not understood, on a suspected credential exposure, or on request from the store owner.

## Retirement inventory

What exists because of this project, so a later authorized shutdown removes nothing unknowingly. Listed 2026-12-11; owner of every item: Zahidul Islam. Nothing here is deleted automatically. No item is known to add a recurring charge of its own; cloud invoices were not re-checked on this date.

| Item | Where it lives | What retiring it involves |
|---|---|---|
| Application containers (web, API, worker, database) and their release folders | The shared server, under this project's own directory and Compose project | Stop the Compose project, then remove release folders and images; other sites on the server are untouched |
| Database volume and model cache volume | Docker volumes of that Compose project | Export first if the data is wanted; removing the volume is irreversible |
| Server-side backup copies | The project's backup directory on the server | Delete after the retention decision below |
| Off-server encrypted backups and the erasure ledger | The build PC's ignored backup folder | Keep or delete by the owner's retention decision; the decryption key is in the private recovery file |
| Nightly backup task | Windows Task Scheduler on the build PC, 03:00 daily | Disable or delete the task |
| Scheduled status check | GitHub Actions workflow `status-check.yml`, twice an hour, with two repository secrets | Disable the workflow and delete the two secrets |
| Gateway route and TLS certificate for the public hostname | The shared server's gateway configuration | Remove this site's route file and reload the gateway; the certificate lapses on its own |
| DNS record for the public hostname | The domain's DNS provider | Delete the record |
| Account-mail sender | A mailbox on the owner's mail service, used only for verification and recovery mail | Keep the mailbox; remove its password from the runtime settings |
| Shopify read app (one install) and the separate write-test development store | The owner's Shopify organisation | Uninstall the app from the store; archive or delete the test store |
| Cloud leftovers from earlier phases: one AWS function, one Azure static site (free tier), the shared GCP project | The owner's cloud accounts | Listed by each provider's inventory command; remove with the saved Terraform configuration after an explicit decision |
| Model lab artifacts and downloaded base models | Ignored folders on the build PC | Delete the folders; hashes and results stay in the repository |
| Credentials: server access, database roles, session and second-factor keys, operations tokens, Shopify app secret and store token, mail password, hub token | The private recovery file and the server's protected settings files | Revoke at each provider, then remove; a retired value is kept in the recovery file, labelled inactive |
| Public repository, Google Doc and PDF | GitHub and the owner's Drive | Owner decision; archiving the repository keeps the history |

Backup retention (owner decision, 2026-12-11): the nightly job keeps the newest 30 scheduled archives on the build PC and deletes older ones, only after that night's archive has been restored in a drill and recorded on the server; manually taken archives are never deleted. Alerts go by GitHub's failure email from the scheduled status check; no other channel is configured. Retention is not yet decided for accounts registered on the live site.

## Assistant and database operating boundaries

For an incorrect or unsupported quotation, inspect its source revision, use content review for consistency and correct/retire evidence through authorized forms. Restart clears local question context; it does not erase source revisions, server records or backups. Stop waiting releases the client read wait only. If identity or workspace changes, private context must clear before recovery; never replay an ambiguous mutation as a search retry. Ordinary navigation, public workflow documentation and operator contact remain fallback paths. No guaranteed live staff response or separate administrator assistant is offered.

(Dated 2026-10-18.) The candidate's local lifecycle checks cover cancellation, late responses, scope/user change and outage recovery. Independent frozen review accepted 38/40 relevant outcomes and 29/29 critical invariants, retaining two All products relevance misses. Healthy per-run local p95 values were 887.1 ms over 13 samples and 543.6 ms over eight; these are not public latency or capacity evidence. Final release flows and monitoring of completion/error/latency/usage/privacy remain distinct evidence. A dedicated assistant disable control and validated continuous assistant metrics/incident delivery are not established. Zahidul owns source correction, incident triage, patch/release review and any justified disable/fix-forward decision. Since version 0.3.0 the assistant has off switches (`VC_ASSISTANT_ENABLED`, `VC_VERIFIER_ENABLED`).

Observed database metadata shows a restricted nonowner runtime, read committed isolation, statement, lock and idle-in-transaction deadlines (version 0.3.0) and no connection pool. Database TLS and whole-transaction deadline coverage are unresolved merchant-data decisions. Before valuable data, Zahidul must validate transport, shared connection/lock pressure, representative query/index plans, storage/vacuum behavior, timeout/uncertain-commit recovery and encrypted scheduled recovery against approved RPO/RTO. Selected payload restores do not establish DDL/roles/grants/extensions/configuration/key or PITR equivalence; engine upgrades need their own tested migration and recovery plan.
