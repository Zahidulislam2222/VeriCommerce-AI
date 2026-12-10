# Security policy

VeriCommerce AI is maintained by **Zahidul Islam**. Report suspected vulnerabilities privately to [muhammadzahidulislam2222@gmail.com](mailto:muhammadzahidulislam2222@gmail.com) with the subject “VeriCommerce AI security report”.

Include the affected route/version, minimal reproduction, impact and a safe redacted example. Do not include passwords, cookies, tokens, private product data or another user's records in the first message. If sensitive evidence is necessary, request an appropriate transfer method. No response-time guarantee or bug-bounty payment is offered.

## Supported release

Security fixes target the current maintained release. Older immutable artifacts are recovery records, not separately supported product branches. A report is assessed for reproducibility, severity and affected versions before disclosure. Coordinated disclosure timing is agreed case by case; no fixed remediation deadline has been measured.

## Implemented controls

- Opaque cookie access, stored token hashes, expiry and exact-origin JSON write checks.
- Persistent scrypt account identities, separate account sessions and owner/reviewer/editor/viewer memberships, with expected-workspace request binding and write-time permission rechecks.
- Tenant context plus forced PostgreSQL RLS and restricted runtime credentials.
- Typed input, body/rate/storage bounds and parameterized database operations.
- Immutable source revisions, stale-draft rejection, explicit approval and fenced job attempts.
- Bounded isolated document parsing; current-only variant retrieval; HMAC-verified connector receipts and encrypted tenant/shop-bound tokens with only `read_products` permission.
- Pinned dependencies/images/model revision, nonroot/read-only containers and protected secret mounts.
- A pinned CI advisory auditor checks the full runtime hash lock before tests, failing closed on findings or unauditable dependencies; no automatic fixes or ignored findings.
- Self-hosted browser assets and local/live artifact verification. The content-security policy loads scripts, fonts, images, media and API connections only from the site's own origin (images also from `data:`), blocks plugins, framing and foreign form targets, and still allows inline styles (`style-src 'unsafe-inline'`) because the animation library sets style attributes.

The [threat model](docs/THREAT-MODEL.md) describes scope and residual risks. [Release readiness](docs/RELEASE-READINESS.md) records scoped security evidence, unverified ASVS coverage and merchant-production blockers. Passing Gitleaks, Bandit, Semgrep and automated tests is evidence of those checks, not a guarantee that no vulnerability exists.

## Safe research

Use your own temporary workspace and generated records. Do not extract another workspace's data, exhaust public resources, scan unrelated infrastructure, persist access, trigger external-store actions or publish exploit details before coordination. Capacity/denial-of-service testing requires a separately agreed isolated environment.

Persistent account workspaces and expiring temporary access have different lifecycles. Login does not provide email verification, password recovery or administrator MFA. Use permitted non-sensitive product inputs; do not store customer records, credentials or regulated data. Formal security certification, independent penetration testing, complete at-rest encryption verification and a staffed round-the-clock response team are not established by this release.

Growing the service requires a tested auth/abuse policy, key rotation, data-retention and rights procedures, dependency monitoring, recovery ownership and tenant isolation across caches, workers and regional cells. [Operations](docs/OPERATIONS.md), [data governance](docs/PRIVACY-AND-LEGAL.md) and [capacity planning](docs/SCALABILITY-AND-COST.md) track those gates. A provider certificate or security scanner does not establish application compliance.

The security-patched source's strict PyPI and OSV audits reported no known advisories across 45 runtime pins at the time of verification. This is a point-in-time database lookup; scheduled continuous monitoring is not established, and later advisories require reassessment. The dated old-lock failure and fake cryptographic compatibility checks are recorded in [release evidence](docs/RELEASE-VERIFICATION.md).

The actual release 02 image assessment found OS advisories and six inherited-pip findings outside the 45-package runtime lock. A 152-component SBOM and unsigned embedded provenance were recorded; signer authentication and independent reproducible builds remain unverified. Raw image/configuration findings, vendor context and the proposed maintained-base/pip remediation are recorded in [release evidence](docs/RELEASE-VERIFICATION.md). [Readiness](docs/RELEASE-READINESS.md) retains the unresolved risk and operational credential-revocation gaps; no blanket clean-image or compliance claim follows from package audits.
