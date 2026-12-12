# Security policy

VeriCommerce AI is maintained by **Zahidul Islam**. Report suspected vulnerabilities privately to [muhammadzahidulislam2222@gmail.com](mailto:muhammadzahidulislam2222@gmail.com) with the subject "VeriCommerce AI security report".

## Reporting a vulnerability

Include the affected URL or API route, the release (shown in the change history), a minimal reproduction, the impact you observed and a redacted example. Do not include passwords, cookies, tokens, private product data or another person's records in the first message; if sensitive evidence is needed, ask for a suitable transfer method.

| Step | Target |
|---|---|
| Acknowledge the report | Within 5 business days |
| Initial assessment (reproducibility, severity, affected releases) | Within 10 business days |
| Fix or mitigation for a confirmed high or critical issue | As fast as a safe fix allows; progress updates at least every 10 business days |
| Disclosure | Coordinated with the reporter after a fix is live |

These are targets, not contractual commitments. No bug-bounty payment is offered.

## Supported releases

| Version | Supported |
|---|---|
| 0.3.x (current, live) | Yes |
| 0.2.x and earlier | No; kept only as recovery records |

Security fixes go to the current release on `main` and are deployed through the normal release process.

## Scope

In scope: the website and evidence workspace at `vericommerce.zahidul-islam.com`, its API, and the code in this repository. Out of scope: Cloudflare, Shopify, OpenRouter and other providers' own systems; denial-of-service and load testing; social engineering; physical attacks.

## Implemented controls

**Identity and access**
- Opaque HttpOnly session cookies with stored token hashes, expiry and exact-origin checks on every write.
- Accounts with memory-hard (scrypt) password hashes, email verification and single-use password-recovery tokens.
- Authenticator two-step sign-in with one-time recovery codes; encrypted second-factor secrets with key rotation; owners must use it before changing members or store connections.
- Owner, reviewer, editor and viewer roles, re-checked on the server at write time; a workspace sent by the browser is only an expected-scope fence, never proof of membership.
- Account data export and deletion (the last owner of a workspace with other members must hand over ownership first), with an erasure log that the documented restore procedure re-applies.

**Data isolation**
- Tenant context on every request plus forced PostgreSQL row-level security, under a restricted runtime database role with no owner privileges.
- Parameterized database access only; typed input validation; body, rate, storage, job and per-workspace limits.

**Evidence and content integrity**
- Immutable source revisions; drafts become stale when their sources change; explicit approval before export or publishing.
- Bounded, isolated parsing of uploaded documents and images.
- Duplicate-safe retries on key write routes that accept an `Idempotency-Key`.

**Store integration**
- The catalog connection requests only `read_products`; store tokens are encrypted and bound to their workspace and shop; connector receipts are HMAC-verified.
- Publishing uses a separate connection limited to an allowlisted development store, with an exact before/after view, second-factor confirmation by the approver, one change in flight per product, read-back before success is reported, reversal, and an operator kill switch that is re-checked inside the commit.

**AI assistant**
- Answers are exact quotations; an outside model can only choose passages, its reply is validated in code, and its use is capped per day, per workspace and per cost. See [AI assistant](docs/AI-ASSISTANT.md).

**Platform and supply chain**
- Pinned dependencies, container images and model revision; non-root, read-only containers; secrets mounted from protected files, never stored in the repository.
- A content security policy that loads scripts, fonts, images, media and API calls only from the site's own origin (images also from `data:`), and blocks plugins, framing and foreign form targets. Inline styles are still allowed (`style-src 'unsafe-inline'`) because the animation library sets style attributes.
- Gitleaks, Bandit and Semgrep on every commit and in CI; a fail-closed dependency advisory audit of the full runtime lock; no ignored findings.
- Nightly encrypted off-server backups with restore rehearsal; local-first deployment with byte-level parity checks.

The [threat model](docs/THREAT-MODEL.md) describes assets, threats and residual risks. [Release readiness](docs/RELEASE-READINESS.md) records each security requirement's state and evidence. Passing scanners and tests is evidence of those checks, not a guarantee that no vulnerability exists.

## Safe research

Use your own temporary workspace and generated records. Do not access another workspace's data, exhaust shared resources, scan unrelated infrastructure, keep persistent access, trigger store actions or publish details before coordinated disclosure. Load or denial-of-service testing needs a separately agreed isolated environment.

## Not yet established

An independent penetration test, an OWASP ASVS Level 2 review, signed release artifacts with authenticated provenance, continuous dependency monitoring between releases, and a staffed round-the-clock response team are planned before merchant production; see the [roadmap](docs/ROADMAP.md).

## Dated assessments

The two findings below were recorded in October 2026 for release 0.2.0 artifacts and are kept as history.

The security-patched source's strict PyPI and OSV audits reported no known advisories across 45 runtime pins at the time of verification. This is a point-in-time database lookup; scheduled continuous monitoring is not established, and later advisories require reassessment. The dated old-lock failure and fake cryptographic compatibility checks are recorded in [release evidence](docs/RELEASE-VERIFICATION.md).

The actual release 02 image assessment found OS advisories and six inherited-pip findings outside the 45-package runtime lock. A 152-component SBOM and unsigned embedded provenance were recorded; signer authentication and independent reproducible builds remain unverified. Raw image/configuration findings, vendor context and the proposed maintained-base/pip remediation are recorded in [release evidence](docs/RELEASE-VERIFICATION.md). [Readiness](docs/RELEASE-READINESS.md) retains the unresolved risk and operational credential-revocation gaps; no blanket clean-image or compliance claim follows from package audits.
