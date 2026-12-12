# Evidence API

API version **0.3.0** (see the [change history](../CHANGELOG.md) for compatibility with 0.2.0). For the earlier 0.2.0 line: as verified on 2026-10-18, release `20261018-public-refresh-02` was live from source `26b955`, with 228 matching deployed artifacts, eight verified HTTPS routes and four healthy constrained services. The dependency/security refresh does not change these route contracts. Release-specific deployment, recovery, live browser and hosted evidence are recorded in [release verification](RELEASE-VERIFICATION.md); earlier phase5 and permitted-store checks retain their dated scope.

All routes use same-origin `/api`; the machine-readable schema is `/api/openapi.json`. Interactive Swagger assets are disabled to retain the self-hosted CSP. The application supports temporary isolated browser workspaces and persistent membership-based account workspaces.

POST, PUT, PATCH and DELETE require an exact configured Origin; mutations use JSON, with bodyless DELETE also accepted. The signed Shopify webhook has its own raw-body verification boundary. Send opaque HttpOnly/Secure/SameSite cookies through `credentials:'include'`. Browser clients let the browser provide Origin. Once a workspace is selected, send `X-Workspace-ID` with its returned identifier to reject stale-tab requests with 409. Identity still comes from verified cookies and membership. Never copy a session token into source or logs. Fixed legacy metadata identifiers remain for compatibility.

## Start a workspace

From an authorized same-origin browser:

```js
const sessionResponse = await fetch('/api/session', {
  method: 'POST',
  credentials: 'include',
  headers: { 'Content-Type': 'application/json' },
  body: '{}'
});
if (!sessionResponse.ok) throw new Error('Workspace access failed');
const { tenant_id } = await sessionResponse.json();
const response = await fetch('/api/products', {
  credentials: 'include',
  headers: { 'X-Workspace-ID': tenant_id }
});
if (!response.ok) throw new Error('Product request failed');
const { products } = await response.json();
```

`POST /api/session {}` creates a seeded temporary workspace or resumes valid access. Response includes `tenant_id`, `expires_at`, store name and compatibility metadata. `GET /api/session` returns the selected workspace or an access error. The default temporary lifetime is 12 hours. Account workspaces return `demo:false` and `expires_at:null`; their data survives logout and account-session expiry.

## Accounts and permissions

| Route | Request / behavior |
|---|---|
| `GET /api/auth/me` | Authentication state, memberships, active tenant and capabilities |
| `POST /api/auth/register` | `{email,password,tenant_name?}`; with email delivery on, always `202` with the same body and a confirmation link sent (an existing address gets a notice instead); with it off (test environments only), creates the workspace and session |
| `POST /api/auth/verify` | `{token}` from the emailed link; confirms the address and accepts pending invitations; the user then signs in |
| `POST /api/auth/verify/resend` · `POST /api/auth/password/forgot` | `{email}`; always `202` |
| `POST /api/auth/password/reset` | `{token,password}`; ends every session of the account |
| `POST /api/auth/login` | `{email,password}`; refused for an unconfirmed address when email is on; creates an account session (pending its second factor when one is on) and accepts pending invitations for a confirmed address |
| `POST /api/auth/logout` | `{}`; revokes the current account session |
| `POST /api/auth/mfa/enroll` · `/activate` | `{password}` then `{code}`; activation returns ten single-use recovery codes once and leaves other sessions needing the new factor |
| `POST /api/auth/mfa/verify` · `/disable` | `{code}`: a six-digit authenticator code or a recovery code `xxxxx-xxxxx`; disabling clears verification on every session |
| `POST /api/auth/mfa/recovery-codes` | `{code}` (current authenticator or unused recovery code); replaces every recovery code and returns the new ten once |
| `POST /api/auth/tenants` | `{name}`; creates and selects a workspace |
| `POST /api/auth/tenant/select` | `{tenant_id}`; requires current membership |
| `GET /api/auth/members` | Owner-only `{members,invitations}` |
| `POST /api/auth/members` | Owner invites `{email,role}`; the same response whether or not the address has an account; rate-limited per owner per hour; `409` when email delivery is off but confirmation is required (no address could ever accept). The invitation becomes a membership when that address, once confirmed, signs in or confirms; no email is sent |
| `DELETE /api/auth/invitations` | Owner cancels `{email}` |
| `PATCH /api/auth/members` | Owner changes `{account_id,role}`; `role:null` removes membership |
| `GET /api/auth/account/export` | The account, its memberships, and every table's rows for each workspace it owns; sealed store tokens are excluded and file contents are listed by size (`content_bytes`) |
| `DELETE /api/auth/account` | `{password,confirm:"DELETE"}`; refused while a shared workspace would lose its last owner |

Passwords contain 12–128 characters and use salted scrypt hashes. Registration can be disabled, and is refused at startup when email delivery is not configured unless `VC_ACCOUNT_EMAIL_REQUIRED=false` (tests and local development only). Owner and approval actions (`approve`, `manage_members`, `shopify`) require a second factor confirmed within the configured window when `VC_MFA_REQUIRED_PRIVILEGED` is on; a refusal is `403` with `X-MFA-Required: enrol` or `verify`. The last owner cannot be removed or demoted.

Operations endpoints are not in the public schema and each accepts only its own bearer token: `GET /api/ops/status` (`VC_OPS_TOKEN_SHA256`), `POST /api/ops/backups` (`VC_OPS_BACKUP_TOKEN_SHA256`) and `GET /api/ops/erasures` (`VC_OPS_ERASURE_TOKEN_SHA256`). The server stores only SHA-256 digests, and the three must differ.

| Role | Capabilities |
|---|---|
| owner | Read, edit, approve, manage members and Shopify connection |
| reviewer | Read and approve |
| editor | Read and edit |
| viewer | Read |

Temporary workspaces retain read/edit/draft-approval capabilities. Image, relationship and benchmark review approvals require an identified account as well as approval permission. Protected mutations recheck membership inside the tenant transaction.

Bind each group of protected requests to the selected workspace, require the verified response scope and clear old private UI state when identity/scope changes. A workspace-change409 has structured `detail.code:workspace_changed`; other409 responses can describe stale evidence. Reload identity/current evidence before making another decision. Do not automatically replay an approval, upload, connector request or another mutation after a timeout or scope change; first reconcile its actual outcome.

## Reading contracts

| Route | Response |
|---|---|
| `GET /api/overview` | Product/source/passage/draft/approved/queued counts and retrieval status |
| `GET /api/products` | `{products:[...]}` |
| `GET /api/sources` | `{sources:[...]}` |
| `GET /api/drafts` | `{drafts:[...]}` |
| `GET /api/jobs/{id}` | `{job:{...}}` |
| `GET /api/jobs` | `{jobs:[...]}` |
| `GET /api/graph?product_id=...` | `{nodes,edges,impact}` |
| `GET /api/audit` | `{events:[{id,action,entity_id,created_at}]}` |
| `GET /api/evaluations` | `{evaluations:[...]}`, newest first |

Products retain `id,name,category,subtitle,image,alt,sku,color,description` and current `claims`, with optional `parent_product_id` for variant association. Claims include `label,value,sourceId,passage,page,passage_id,source_version`. Source records include `id,name,type,version,date,revision_id,content_hash,passage_count`. Retired products and deleted sources are excluded from current evidence.

Jobs/drafts/passages/revisions use UUID IDs; product/source IDs are catalog strings. A valid ID belonging to another workspace returns404. Empty lists are valid.

## Search and answers

`POST /api/search` and `POST /api/answers` accept:

```json
{"query":"What is Forma One's battery life?","product_id":"forma-one","limit":5}
```

`product_id` and `limit` are optional. The typed configuration owns default/maximum result counts. Search returns `{method,results,retrieval}`; method is `lexical` or `hybrid_rrf`. Each result is a citation plus score.

Citation fields: `passage_id,product_id,product_name,source_id,source_name,source_version,revision_id,page,text`.

Answers return `{answer,abstained,method,citations,retrieval}`. Method is `extractive_source_quotes`, `extractive_source_quotes_model_checked` or `unsupported_abstention`. Text quotes retrieved passages with source labels; it is not an open-ended language-model completion. No relevant evidence means abstention. A relevant quote may not answer every part of a question.

Optional answer check (`VC_VERIFIER_*`, off by default). When the strict rule declines, at most `VC_VERIFIER_MAX_CANDIDATES` in-scope passages (each cut to `VC_VERIFIER_MAX_PASSAGE_CHARS`, labelled with its product) are sent with the question to the configured model, which may only pick passage labels. The model lists each part of the question with the labels that answer it; a pick counts only when every listed part has a label (at most `VC_VERIFIER_MAX_QUESTION_PARTS` parts), and the whole answer declines if any picked passage changed during the call. This holds only as far as the model lists the parts honestly. Picked passages are quoted verbatim in retrieval order with method `extractive_source_quotes_model_checked`; such answers ignore `limit`, return at most `VC_VERIFIER_MAX_CANDIDATES` citations, and their citations carry no `score`. A workspace hourly share (`VC_VERIFIER_WORKSPACE_HOURLY_CAP`), a daily check cap (`VC_VERIFIER_DAILY_CAP`) and a daily reported-cost cap (`VC_VERIFIER_DAILY_COST_USD`) bound use; at any cap, on timeout or on an unusable reply the decline stands. `/api/evaluations` still measures the strict rule only. `/api/ops/status` reports `answer_check` with today's checks and reported cost.

Retrieval metadata reports method, model/revision and fallback status. Cached CPU embeddings rank lexical candidates; dense similarity alone cannot authorize an answer. A passage is eligible only when it covers at least `VC_LEXICAL_MIN_COVERAGE` (default: all) of the question's content terms: the term itself, a maintained synonym in `policy.json`, or a word of that passage whose word vector is at least `VC_TERM_SIMILARITY_MIN` similar. Only lexical candidates (passages sharing at least one question word) are eligible, at most `VC_TERM_COVERAGE_MAX_PASSAGES` per request, and word vectors are skipped when a request would embed more than `VC_TERM_VECTOR_MAX_WORDS` words; a skipped or busy model means more abstention, never more answers (so close-vector synonyms mostly help in small scopes; maintained synonyms work everywhere). Without a product filter, full name or exact SKU, an exact product-type word from a parent product's name, type or category ("the lamp") scopes the question to that product and its variants; variants are named only by their exact SKU. Missing optional cache yields explicit lexical fallback. Exact recognized SKU entities restrict eligible products before embedding, including child variants selected through their parent.

`POST /api/context` accepts `{query,method,product_id?,sku?,color?,category?,budget_chars?}`. Methods are `keyword`, `dense`, `hybrid`, and deterministic `rerank`; unavailable model-dependent methods return `available:false` (with `reason`; `deadline` when waiting for the shared embedding model and embedding the matching passages did not finish within `VC_EMBEDDING_QUERY_TIMEOUT_SECONDS`, the bound search, recommendations and benchmarks also use). Passage vectors computed before the deadline are stored, so a later request has less to do. Exact constraints apply before model exposure. The response contains ranked results and a context trace: selected/excluded passage IDs, budget/usage, eligible products, authority, snapshot hash, request constraints and cache key. This inspector is distinct from the legacy answer route.

`POST /api/snapshot {"product_id":"forma-one"}` returns a versioned hash and exact current citations; an empty object snapshots all current workspace evidence. `GET /api/capabilities` reports upload limits/formats, retrieval methods/context budget and frozen benchmark metadata.

## Ingestion and durable work

`POST /api/ingestions` takes `{products:[...],sources:[...]}`. Source fields are `id,name,version,type,date`; product claims contain `label,value,sourceId,passage,page`. A source replacement supplies all its current passages through product claims. Unknown references and duplicate IDs fail validation. Supplied records are updated; absence is not deletion.

Exact replay is idempotent. Changed source content creates an immutable revision and invalidates dependent drafts. Product metadata changes also invalidate that product's drafts.

`POST /api/drafts {"product_id":"forma-one","kind":"faq"}` queues evidence-template drafting. `kind` is `description` or `faq`, defaulting to description. Current contradictions and curated critical claims block drafting. Ingestion and drafting return HTTP202:

```json
{"job":{"id":"UUID","kind":"ingest","status":"queued","attempts":0,
"created_at":"ISO8601","result":null,"error":null}}
```

Poll `GET /api/jobs/{id}` until `succeeded` or `failed`, then refresh reading endpoints. Intermediate states are `queued` and `running`. Draft success result is `{draft_id}`; ingestion result contains `products_upserted,sources_changed,sources_unchanged,stale_drafts`. Workers use bounded leases/retries, source-generation fencing and fair tenant scanning. `POST /api/jobs/{id}/retry {}` accepts only failed jobs within their original attempt budget; it cannot replay successful/running jobs or restore deleted uploads.

## Uploads, revisions and deletion

`POST /api/uploads` accepts `{product_id?,source_id,filename,media_type,content_base64,version}` and returns an upload identifier, duplicate flag and durable job. JSON/CSV catalogs can initialize an empty workspace. PDF and static PNG/JPEG/WebP inputs require an existing active product. `GET /api/uploads` lists records; `GET /api/uploads/{id}/content` serves only successfully validated raster bytes under private/no-store headers.

CSV column names/order come from `/api/capabilities`. The default binary limit is 1 MiB; storage, page, pixel, extracted-text, parser-memory, result-size and runtime limits are separately configured. The actual live path accepted a 1 MiB upload, completed worker processing and returned a cited answer;1 MiB plus one byte returned 413. Archives/HTML, active/encrypted PDFs, MIME mismatches and animated images are rejected. Parsing runs in a disposable resource-limited process using bounded JSON IPC. Scanned/empty PDFs and images report OCR/observation requirements; no OCR or visual technical-attribute extraction is claimed.

`GET /api/sources/{id}/versions` returns immutable revision metadata and passages. `GET /api/sources/{id}/impact` returns revision IDs, affected relationships/products/drafts and a snapshot hash. `DELETE /api/sources/{id}` excludes current evidence, invalidates dependent drafts/relations/image approvals and clears associated uploaded original bytes. Historical extracted passages, citations and backups can remain. Manual imports cannot overwrite connector-owned identifiers or assign their provider-owned parent association.

## Approval and export

A draft has `id,product_id,product_name,text,method,status,created_at,approved_at,citations`. States are `draft`, `approved` and `stale`; method is `extractive_evidence_template`.

`POST /api/drafts/{id}/approve {}` returns `{draft}` only while referenced sources/product state remain current. Treat a 409 conflict as a need to reload and generate/review again; never retry approval blindly.

`GET /api/drafts/{id}/export` downloads JSON containing compatibility metadata and the approved draft. The draft includes product ID/name and citations; the envelope does not contain a full product object. Unapproved/stale exports return409. Export does not mutate any external store. This API does not accept freeform edited draft text.

## Graph and measured evaluation

Graph nodes have `id,type,label,status?`; edges have `source,target,relation`; impact has `stale_drafts,current_source_revisions`. Relations are `has_evidence,documented_by,derived_from,supersedes`.

`POST /api/evaluations {}` runs the maintained ten-case generated regression set and persists actual results: `id,created_at,dataset_version,method,total,passed,retrieval_recall_at_k,abstention_accuracy,cases,retrieval`. Each case reports query, expected source/abstention and actual retrieved IDs/abstention/pass result. This set is not an independent general-quality benchmark.

The additive review API exposes `GET /api/intelligence/{product_id}` for normalized contradictions, blocked claims, temporal relations, image reviews, current drafts and deterministic Product/ProductGroup JSON-LD with field provenance. `POST /api/relations {subject_id,predicate,object_id,revision_id}` proposes `compatible_with`, `documented_by`, `has_variant` or `supported_by`; `POST /api/relations/{id}/approve {}` checks current supporting evidence before approval.

`POST /api/image-reviews {upload_id,purpose,observation,alt,function?}` records visual observations separately from verified attributes. Decorative images require empty alt; informative/functional images require alt; functional images also require an action/destination. `POST /api/image-reviews/{id}/approve {}` rechecks the current image and records the reviewer. These controls support review; they do not establish accessibility certification.

`GET /api/benchmark-dataset` returns the frozen synthetic catalog/questions/images with separate review states. `POST /api/benchmark-reviews {dataset_hash,question_ids,image_ids,decision,notes}` records exact item decisions (`approved` or `needs_changes`). `POST /api/benchmarks {}` runs the 64-question test split across available methods; a model method that cannot finish a question within the embedding deadline is reported with `available:false` and `reason:"deadline"` instead of partial scores, and methods not finished when the whole-run budget (`VC_BENCHMARK_MAX_SECONDS`) ends are reported with `reason:"run_budget"`; a shortened run is still stored and counts toward the workspace's benchmark quota; `GET /api/benchmarks` returns persisted reports. See [evaluation limitations](DATA-MODELS-EVALUATION.md).

## Read-only Shopify connector

These routes require an owner account and explicit provider configuration. Real OAuth installation with exactly `read_products` and a successful development-store sync were verified: 23 parent products and 38 variants became 61 current product records, with 23 sources and 206 passages. Actual parent/SKU/color constraints selected the intended child evidence and returned a cited answer. Two subsequently received real `products/update` events passed HMAC verification and were durably applied. An explicitly approved temporary title change and restoration through Shopify Admin updated and restored parent/child records; a following full sync matched every canonical product record, with no duplicates.

In the observed store flow, a three-citation FAQ returned 409 for export before approval, then approval and export returned 200 with unchanged draft text and `published:false`. The owner-delegated agent inspected and approved this test draft; no independent human validation or application publishing is claimed. The separate webhook test made two owner-approved title saves through Shopify Admin, restored the original title, and made zero application product-write calls. A draft based on the earlier revision then returned 409 on export.

| Route | Behavior |
|---|---|
| `GET /api/shopify` | Configuration/connection/scopes, sync history and receipt health |
| `POST /api/shopify/connect` | `{shop}` using its exact Shopify domain; returns authorization URL |
| `GET /api/shopify/callback` | Signed, expiring, single-use OAuth state and verified shop identity |
| `POST /api/shopify/sync` | `{}`; bounded paginated read-only catalog import |
| `GET /api/shopify/export` | Imported normalized records; never credentials |
| `POST /api/shopify/disconnect` | `{}`; removes locally stored tokens and stops local connection use |
| `DELETE /api/shopify/data` | Retires imported current evidence; historical records may remain |
| `POST /api/shopify/webhook` | Raw-body HMAC, durable duplicate-safe receipts and ordered updates/deletes/uninstall |

Only `read_products` is permitted. Tokens are encrypted and bound to workspace/shop, with expiry/refresh handling. An actual expired-token refresh retained exactly `read_products`; rotated credentials were saved in protected private recovery storage. Stable child products carry variant SKU and authoritative Color options; removed variants are retired. Disconnect is a local credential action, not a claim that remote installation/scopes were revoked. This connector makes no product mutations; store writes exist only in the separate publishing routes below.

## Guarded publishing (Phase 6)

Off unless `VC_PUBLISHING_ENABLED=true`. Writes go to one allowlisted development store (`VC_PUBLISHER_SHOP`) through a separate app with `write_products`, authenticated by the client-credentials grant; its token is held only in worker/API memory. Only a product's description (`descriptionHtml`) is written. Every route requires a signed-in account of the active workspace; temporary browser workspaces are refused. Preview, confirm and reverse always require a second factor confirmed within the step-up window, whatever `VC_MFA_REQUIRED_PRIVILEGED` says. A workspace bound to the publishing store cannot also connect, sync, disconnect or erase a read-only store, and the OAuth callback refuses to complete into one; the bind and the connect are serialized on the workspace lock.

| Route | Behavior |
|---|---|
| `GET /api/publishing` | Enabled/paused state, bound store and the latest 50 publications |
| `POST /api/publishing/import` | `{}`; owner (step-up); binds the workspace to the store (one workspace per store) and imports its catalog as evidence |
| `POST /api/publishing/previews` | `{draft_id}`; approver/owner (step-up); approved, current draft of a parent product imported from the bound store (variants are refused: their text would replace the description every variant shares); reads the live description and returns the exact before/after markup, citations, expiry, `unchanged` and a `binding` |
| `POST /api/publishing/{id}/confirm` | `{binding}`; same approver, before expiry, draft and evidence unchanged, not paused, and the draft differs from the store's visible text; commits the publication and its job together; optional `Idempotency-Key` |
| `POST /api/publishing/{id}/cancel` | `{}`; only before sending |
| `POST /api/publishing/{id}/reverse` | `{}`; from `succeeded`, `reversal_failed` or `reversal_conflict`; restores the earlier description only if the store still shows exactly what was written |
| `POST /api/ops/publishing` | `{paused}`; operator kill switch, its own bearer token; the worker checks it when a job starts and again in the commit before the write request (a request already sent is not recalled) |

Shopify's `productUpdate` has no idempotency key or compare-and-swap (shopify.dev, read 2026-12-11), so the worker reads the live value before writing and compares it exactly (a changed value, including a markup-only edit such as an added image, ends as `conflict`, nothing written), records that a write is being attempted in its own commit, writes once, and reports `succeeded` only after reading the result back. After a timeout it reads first: already applied → `succeeded`; untouched → resend; otherwise `conflict`. "Nothing was sent" (`failed`, or for a reversal a return to the status it started from) is reported only when no write was attempted in the job; once one may have been, every refusal, credential error or exhausted retry ends `unknown` (`reversal_failed` for a reversal). A refused token is dropped and the job retried with a fresh one; a missing scope fails at once. A job that dies on its last attempt is settled by the same rule. A residual race remains between the read and the write; a merchant edit in that window is detected on read-back and reported, not prevented. Statuses: `preview`, `queued`, `sending`, `succeeded`, `failed`, `conflict`, `cancelled`, `unknown`, `reverse_queued`, `reversing`, `reversed`, `reversal_conflict`, `reversal_failed`.

## Model registry (Phase 7)

`GET /api/model-registry` (read capability) returns the lab's datasets, experiments (base model pinned by commit, licence, seed, configuration, held-out base and candidate metrics, artifact SHA-256 and model card) and each experiment's promotion state, plus the production route actually in use. The file is produced by `lab/publish_registry.py`; the API recomputes its hash on every read and refuses a tampered file, a reference to an unknown dataset, an unpinned revision or a `promoted` state. There is no write route. See [lab/README.md](../lab/README.md).

## Recommendations (Phase 8)

`POST /api/recommendations` (read capability) ranks the workspace's own products for a shopper-style request, using only current evidence. It is off unless `VC_RECOMMENDATIONS_ENABLED=true` (otherwise `503`), changes no catalog or evidence data (it counts the request against its own rate limit and stores passage vectors it computes), and is separate from answers and publishing.

Request body (unknown fields are refused):

| Field | Rule |
|---|---|
| `query` | 2–500 characters, at least one content word (`422` otherwise) |
| `category` | optional exact category, case-insensitive |
| `required_terms` | up to 5 terms of 2–40 characters; every content word of each term must occur in the product's current evidence. A term made only of function words is `422` |
| `exclude_product_ids` | up to 50 ids left out |
| `limit` | 1–50 and at most `VC_RECOMMENDATION_MAX_RESULTS` (`422` above it); default 5 |
| `method` | `hybrid` (default) or `keyword` |

Response: `method` actually used, `dense_available`, `dense_fallback` (`null`, or why a hybrid request was answered by keyword: `model_unavailable`, `no_matching_passages` or `deadline`), `diversity`, `considered` (products examined), `excluded` (counts by reason: `category`, `required_terms`, `excluded`, `no_matching_evidence`) and `results`. Each result has `product_id`, `name`, `category`, `relevance`, `parts` (`lexical`, `dense`), `constraints` (each required term and whether it held), `mmr` and `explanation`: up to two citations (source, version, page, passage text) with the request words each one matched.

Rules that hold for every result: the product belongs to the caller's workspace; it has at least one current passage sharing a content word with the request (similarity from the embedding model alone never qualifies a product); passages from deleted sources and retired products are not used. A product with no matching current evidence is left out and counted under `excluded.no_matching_evidence`, not shown as a weak result. Required terms are matched as words anywhere in the product's evidence, so a passage saying "not waterproof" still satisfies `waterproof`; read the cited passages.

Limits: its own budget of `VC_RECOMMENDATION_REQUESTS_PER_MINUTE` per workspace (`429`), at most `VC_RECOMMENDATION_MAX_PRODUCTS` products considered (lowest ids first), and one bounded embedding pass per request (`VC_EMBEDDING_QUERY_TIMEOUT_SECONDS`) over matching passages only; vectors it computes are stored for later requests. Diversity is maximal marginal relevance with weight `VC_RECOMMENDATION_DIVERSITY`.

## Errors and operational endpoints

Errors use `{"detail":...}`; FastAPI validation details may be structured. Handle401 (expired/missing access),403 (origin/permission),404 (missing/scoped entity),409 (stale/workspace conflict),413 (body limit),415 (media),422 (schema),429 (rate/quota) and 503/504 (unavailable/bounded provider timeout) explicitly. Inspect returned details rather than assuming every429 is temporary per-second throttling. Do not display raw server tracebacks.

`GET /api/healthz` reports process liveness; `GET /api/version` reports configured API metadata. `GET /api/readyz` checks database, restricted runtime role/RLS and truthful retrieval status. Keyword fallback can be ready. Readiness alone does not prove all browser journeys work.

Local module: `vericommerce_core.main:app`; commands/configuration are in [setup](SETUP.md) and [configuration](CONFIGURATION.md). The OpenAPI schema and behavioral tests are authoritative if a prose example becomes stale.

## Candidate Ask client lifecycle

The Ask enhancement retains the existing `POST /api/answers` body/response and authorization contract. Follow-ups issue a fresh request with a visibly selected, currently authorized single citation product; no previous answer is supplied as authority. At most six question/scope entries live only in page memory, with no old answer/citation history. Each query still reaches this server.

Stop waiting cancels the client wait for this read-only endpoint and fences its associated snapshot refresh. It does not promise server computation stopped, undo a mutation or cancel a durable job. A current identity/workspace mismatch or observed access loss clears private UI before ordinary recovery. There is no new chat, administrator tool or autonomous-write endpoint. Local candidate tests passed; final deployment and hosted evidence are recorded separately in [release verification](RELEASE-VERIFICATION.md).
