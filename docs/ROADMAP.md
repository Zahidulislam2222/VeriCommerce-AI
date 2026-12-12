# Roadmap

VeriCommerce AI grows in measured stages. Each stage below lists what it adds and the evidence needed to leave it. A stage is reported as reached only when its exit evidence exists; until then it is a plan. What is live today is in the [README](../README.md) and [release readiness](RELEASE-READINESS.md).

Owner: **Zahidul Islam**. Last reviewed: 2026-12-12.

## Where the project is today

Version 0.3.0 (release `20261212-phase10-08`) delivers the features of all ten engineering phases of the [build plan](BUILD-PLAN.md) (phases 1–5 shipped as integrated releases rather than five separate deployments, as the plan records): evidence ingestion, cited retrieval, durable drafting and approval, a read-only Shopify connection, guarded publishing to a development store, account protection and data rights, a model lab with a registry, recommendations, operations hardening, and a handover test from a clean clone.

It runs on one shared server with Docker Compose, PostgreSQL 17 and a resident CPU retrieval model, behind Cloudflare. Measured so far on the build machine: worker pickup stays at 0.2 s from 100 to 1,000 workspaces and the main evidence queries stay under 13 ms at the per-workspace quota across 1,000 workspaces. On the live site, a small load of 169 requests returned no errors, and a nightly encrypted off-server backup restores. See [scalability and cost](SCALABILITY-AND-COST.md) for the exact conditions.

## Scale track: toward 1M+ simultaneously active users

The design target is **1M+ simultaneously active users** with a **99% rolling-30-day availability objective** ([definitions](OPERATIONS.md)). Simultaneously active users are people participating at the same time, each making about six requests per minute, as defined in the [capacity plan](SCALABILITY-AND-COST.md); one million monthly users is a much smaller load.

| Stage | Target | What it adds | Exit evidence |
|---|---|---|---|
| S1 | 500–1,000 simultaneous users | Dedicated application host or managed containers; managed PostgreSQL with point-in-time recovery; uptime monitoring and paging; start measuring the 99% objective | Baseline, 10× spike, recovery and 24-hour soak tests at this size with p95 latency and error rate inside the objective; a full 30-day measured window |
| S2 | 10,000 | Stateless API replicas behind a load balancer; connection pooling; job claims tested under contention; public pages fully edge-cached; uploads in object storage; multiple availability zones | Load and fault tests at 10,000 (worker kill, database failover, failed deploy) with no lost or duplicated accepted work |
| S3 | 100,000 | Autoscaled API and workers; read replicas where staleness is safe; a dedicated search/vector tier; shared cache for rate limits; per-tenant quotas and fair queueing; full tracing, metrics and log stack | Measured headroom at 100,000 with cost per active user recorded; noisy-tenant containment shown |
| S4 | 1M+ | Tenant cells (each with its own database, queues and workers) behind versioned tenant-to-cell routing; regional cells with residency-aware routing; cross-region recovery with tested failover | Representative sustained, spike, soak and failure tests at 1M+; a measured 30-day objective window; contractual capacity and cost review |

Rules that hold at every stage: do not shard before indexing, pooling, batching and replicas are shown to be insufficient; each tenant's approval and source state has one write authority; a stale replica can never authorize a publication; and expanding to the next stage needs the previous stage's measurements and an approved cost.

## Availability track

| Step | What it adds |
|---|---|
| A1 | External uptime probes, alert delivery to a named responder, and the error-budget dashboard; start the 30-day measurement window for the 99% objective |
| A2 | Documented on-call and escalation, runbooks rehearsed per quarter, recovery objectives re-tested after every major change (current approved objectives: data loss at most 24 hours, restore within 4 hours) |
| A3 | Multi-zone deployment and managed failover; tighter recovery objectives (minutes of data loss) through point-in-time recovery |
| A4 | Option to offer 99.9% once a full year of measured windows supports it |

## Merchant production track

Before real merchant or customer personal data is accepted:

- Legal review of the actual countries, data and business model, with a processing register, data processing agreements and subprocessor terms (see [privacy and law](PRIVACY-AND-LEGAL.md)).
- Review of the AI answer check's provider terms, data locations and retention, or switching it to a provider with an executed agreement.
- An independent penetration test and an OWASP ASVS Level 2 review; signed release artifacts with verified provenance.
- A screen-reader review with assistive-technology users, then a public accessibility statement (see [accessibility](ACCESSIBILITY.md)).
- Publishing to merchant stores (not only development stores), with per-store approval and the existing kill switch, confirmation and read-back.
- A dedicated AI provider key with its own spending limit.

## Product track

| Item | Purpose |
|---|---|
| Public help assistant quality | Bring the public help assistant to the same bar as the workspace assistant (90% correct and no critical answer on a fresh independent set) |
| Larger evaluation catalogs | Re-measure the workspace assistant on bigger and multilingual catalogs |
| Scanned PDF text (OCR) | Extract text from scanned documents with confidence reporting |
| Promoted models | Serve a fine-tuned retrieval model only after it beats the current one on held-out data under the [promotion rule](../lab/README.md) |
| More languages | Localized interface and evidence handling |

## How this roadmap changes

The owner reviews this roadmap after each release and whenever measurements, costs, laws or requirements change. Completed items move to the [change history](../CHANGELOG.md) with their evidence.
