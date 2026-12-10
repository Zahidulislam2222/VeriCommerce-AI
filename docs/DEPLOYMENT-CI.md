# Deployment, CI and release engineering

The public deployment uses immutable frontend artifacts and a separately controlled API/worker/database runtime. Existing infrastructure is reused. This document is an operating contract, not authorization to provision resources or access another environment.

## Local-first release sequence

1. Inventory the owned application and shared resources using native tools. Compare the active artifact/source manifest with the local baseline; reconcile newer remote changes before editing.
2. Write acceptance criteria; implement locally with one configuration owner and reviewed data. Exclude private credentials, operator state, backups and project records.
3. Run unit/domain, real PostgreSQL/CPU integration, types, lint, secret/security scans, production build and actual browser journeys. A missing gate remains missing.
4. Obtain fresh independent review against criteria. Verify dependency registry/source, lock hashes, image digests and model revision.
5. Prepare a unique immutable release ID, exact allowed file set, SHA256 manifest and archive; restore the archive locally and verify every hash.
6. Preflight actual target ports/networks/disk/UIDs/cache/temp paths, active pointer and protected backups. Validate pinned containers under real read-only/nonroot constraints.
7. Start the candidate, migrate only through its separate credential path, warm the exact model where authorized, check readiness and exercise the actual flow before promotion.
8. Switch only the owned gateway route. Verify trusted TLS, public routes/private-path blocking, all artifact hashes, persistent content and unchanged unrelated services.
9. Retain the previous compatible release and recovery evidence. Record criteria/gates/behavior/review; do not infer success from upload completion.

No source edit is made directly on the live server. A frontend-only release must preserve the frozen backend/image and database when backend changes are excluded. Do not accidentally package unverified working files.

## Container and network boundaries

Core Compose runs static Nginx, API, worker and PostgreSQL. Only web publishes a loopback port behind the existing TLS gateway; database is private. Nonroot users, read-only roots, dropped capabilities, resource bounds, health checks, tmpfs and owned persistent volumes constrain execution.

Dynamic IPAM excludes the reserved trusted proxy address. Redirect all enabled Nginx temporary directories to writable tmpfs. API trusts forwarded addresses only from the dedicated proxy. Do not infer a real client IP from an arbitrary forwarded header.

Runtime secrets mount outside images/archive; migration gets a separate admin DSN. Model cache persists, normal startup forbids downloads, and empty-cache preparation configures all downloader cache roots. Public examples need environment-specific rendering and do not contain real credentials.

## CI quality contract

Automated CI should reproduce frontend domain/type/lint/build checks, backend tests against a real dedicated PostgreSQL service, CPU model readiness, security scans and browser journeys against API/worker. Tests must fail rather than silently skip a required integration dependency. Store only sanitized short-lived reports; never upload settings, database dumps or credentials.

Hosted workflow configuration and a green hosted run are different evidence. Local gates have been observed; a remote hosted run must be linked after publication before claiming CI executed there. Inspect `.github/workflows/` for the current implementation and triggers.

| Configured workflow/job | Scope |
|---|---|
| `quality` / `application` | Real PostgreSQL and CPU-model checks, backend/infrastructure tests, frontend types/lint/domain/build, lock/license checks, strict runtime-lock advisory lookup and Chrome journeys against API/worker |
| `security` / `secret-and-code` | Full-history Gitleaks, Bandit and official Semgrep security-audit rules |

Both target standard Ubuntu24.04 runners with read-only repository contents permission, public-repository guards, and push-to-main/pull-request/manual triggers. There is no deployment, paid API, cache upload or artifact upload step. The quality job explicitly sets `VITE_HERO_VIDEO=true` for full media/reduced-motion tests instead of assuming a developer’s ignored local `.env` exists. Action references and scanner inputs are pinned in the workflows. A hosted success claim still requires an actual run URL and matching commit.

The browser job serves the already-built production artifact and retains the configured same-origin API proxy. This matters for request-count contracts: development React StrictMode intentionally replays initial effects, while the deployed production runtime does not. An isolated comparison reproduced the four earlier development-only count failures and passed the same unchanged cases with production serving. Keep StrictMode, exact security assertions and no-skip/no-retry gates; test the artifact that will be released. [React StrictMode](https://react.dev/reference/react/StrictMode), [Vite production serving and proxy configuration](https://vite.dev/config/preview-options.html#preview-proxy).

The CI-only auditor is pinned separately from runtime dependencies. Its configured gate is:

```sh
python -m pip_audit -r backend/build-requirements.lock -r backend/requirements.lock --require-hashes --disable-pip --strict --progress-spinner off
```

The current candidate audits the build-tool lock and complete 45-pin runtime lock, not only direct dependencies. Strict mode fails on unauditable/skipped packages; known findings fail the job. There are no ignored advisories, automatic fixes, retries or continuation on audit failure. An unavailable feed is a missing gate, not clean evidence. The preserved old lock failed and the patched lock passed locally; new hosted [quality](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39091537288) and [security](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39091540015) execution on source `26b955` both passed. The quality logs confirm the strict full-runtime advisory step, 143 backend/infrastructure, 11 Node and 80 browser checks with zero skips or browser retries. Current npm production and Python audits are point-in-time checks, not continuous monitoring. [PyPA pip-audit](https://github.com/pypa/pip-audit).

Use minimal repository permissions, pinned verified actions/dependencies, separate untrusted pull-request checks from privileged deployment, and no production secrets in forked jobs. Protect release environments and prefer short-lived workload identity when introducing cloud automation. Never interpolate untrusted PR text into shell code. GitHub recommends least privilege and protecting against untrusted-code execution: [secure workflow use](https://docs.github.com/en/actions/reference/security/secure-use).

CI must not deploy or incur paid model usage merely because tests passed. Hosted minutes, artifacts, storage, image registry and cloud builds have independent allowances. Do not enable a paid AI reviewer by default.

## Rollback and data compatibility

Frontend rollback changes only the scoped web artifact/pointer after drift checks. Core image rollback preserves database/cache volumes and requires compatible schema. Never delete volumes, prune shared networks or force an old schema onto newer data to make rollback appear successful.

For corrupted/incompatible data, preserve the primary and restore independently; compare schema, all-table payload hashes, runtime grants and RLS. Reapply deletion records before exposure. Record what was actually restored versus what was only tested in regressions. See [operations](OPERATIONS.md).

Public release reports contain sanitized counts and outcomes. Deployment access, server paths, private addresses, secrets and full incident narrative remain private.

## Additional release assurance boundaries

Runtime package auditing, application static analysis and local/live artifact hashes cover different risks from container OS/base-image/IaC scanning and SBOM/provenance/signature verification. The actual exact-release 02 assessment has image findings: two critical/61 high rows plus lower severities, including six inherited-pip findings outside the 45-pin runtime lock. Trivy parsed four public Terraform JSON roots; its public configuration scan reported three low items. Checkov completed 180 passes/four generic ARG-pin/health warnings and did not parse Terraform JSON. Raw results and scope limitations remain recorded, with actual resolved deployment state separate from source scanning. A local CycloneDX 1.7 SBOM has 152 components; embedded unsigned SLSA v1 provenance and the OCI hash chain were verified, while signer authentication and independent reproducibility remain unverified. The maintained-base/pip remediation and any release 03 gates need their own actual results; do not infer those passed from the 45-pin Python audit. [Release readiness](RELEASE-READINESS.md) records evidence, gaps, ownership and any required risk decision. A signature policy, scanner installation or CI expansion is a separately reviewed change, not implied by this document.

## Candidate build-tool boundary

`backend/build-requirements.lock` is the sole hash-pinned installer owner. Both Docker builds and both CI workflows consume it; the strict candidate audit covers this build lock and the 45-pin runtime lock together. Both images install runtime dependencies, run the dependency consistency check, uninstall the build installer and remove only the standard-library `ensurepip` directory. Installer/module/distribution/entrypoint absence requires inspection of the actual resulting image. The dated `26b955` hosted result above audited only its runtime lock; it is not evidence that the new two-lock pipeline executed remotely.

For a separate cloud image, stage only the explicit public whitelist using `python -m infra.cloud.cli package-container <new-staging-directory>`, then build that directory with its staged Dockerfile and the digest from central typed deployment configuration. Do not send the whole checkout as a Docker build context. Final maintained-base, system-package, installer-absence, vulnerability/SBOM, native, actual public and hosted results remain source/release-specific gates.

The candidate two-lock pipeline has now executed successfully on exact source `a82ab55`: [quality](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39095824584) and [security](https://github.com/Zahidulislam2222/VeriCommerce-AI/actions/runs/39095828848) passed. Logs confirm the strict build-tool/runtime advisory step, 155 backend/infrastructure, 17 Node and 102 browser checks with zero skips/browser retries. These source-job results do not establish a new deployment, native image inventory, system-package scan or public latency.
