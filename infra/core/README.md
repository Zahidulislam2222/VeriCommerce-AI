# Evidence core runtime

This Compose application separates static web, FastAPI API, durable worker and PostgreSQL. Local CPU inference requires no paid model API. The existing public gateway owns TLS; only Nginx publishes a loopback host port.

## Contracts

- PostgreSQL and embedding cache have dedicated persistent volumes.
- Runtime API/worker receive only the restricted DB secret. Migration receives a separate administrator secret; PostgreSQL reads its password through a file mount.
- Migration/model preparation are explicit operations. Runtime startup cannot replace the model by downloading another revision.
- Services use nonroot UIDs, read-only roots, dropped capabilities, resource/health bounds and limited writable volumes/tmpfs.
- Dynamic allocation excludes the reserved proxy address; proxy trust is restricted to owned network endpoints.
- Nginx preserves `/api/`, serves exact public application routes and returns a branded HTTP404 for unknown paths. Private source paths remain unavailable.

`deployment.example.json` and `.env.example` describe nonsecret rendering inputs. Do not add actual access values. Validate the resulting configuration and pinned image under the target UID, filesystem and mounts.

## Release and recovery

Prepare whitelisted source/build artifacts, checksum manifest and archive locally. Verify archive restoration and active drift, reserve resource ownership, preserve image/data backups, then gate promotion on real readiness and browser behavior. Require local/archive/live hash parity afterward.

A nightly encrypted off-server backup runs against the live database, with a measured restore rehearsal; see [operations](../../docs/OPERATIONS.md). A frontend-only release preserves the accepted backend/image and data. Runtime rollback preserves volumes; it cannot reverse an incompatible SQL migration. Restore into a separate database and verify grants, all-table payload hashes and RLS before any data promotion. Empty-schema validation does not prove populated recovery.

Release 02 restoration covers 26 application tables plus migration metadata, with restricted-runtime/RLS probes; the 26 application tables include 19 forced-RLS tenant tables and seven service-global/API-authorized tables. Dated phase5 compatible rollback and current release 02 recovery are distinct evidence: release 02 runtime switchback remains unperformed. See [release evidence](../../docs/RELEASE-VERIFICATION.md). A nightly encrypted off-server backup and recovery targets (24 hours of data, 4 hours to restore) are in place, and the restore procedure re-applies erasures; archives follow a 30-archive retention rule and a stale backup raises an email alert from the scheduled status check; a second alert channel and account-retention rules are still to be set before relying on continuous protection.

Independent cloud adapters have their own [execution and cost boundaries](../cloud/README.md). Future application scaling keeps public-edge delivery, private API transactions and queued CPU work separate; increasing replicas requires a measured database connection budget and worker contention checks. Full procedures: [deployment](../../docs/DEPLOYMENT-CI.md), [operations](../../docs/OPERATIONS.md), [capacity plan](../../docs/SCALABILITY-AND-COST.md).

References: [Compose services](https://docs.docker.com/reference/compose-file/services/), [FastAPI containers](https://fastapi.tiangolo.com/deployment/docker/), [PostgreSQL restore](https://www.postgresql.org/docs/17/app-pgrestore.html), [Nginx proxy](https://nginx.org/en/docs/http/ngx_http_proxy_module.html), [Caddy proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

Candidate recipes share the locked system-package helper and sole installer lock, then install/check the runtime lock and remove installer/bootstrap material. Native final-image checks and vulnerability dispositions remain release-specific. Keep [readiness](../../docs/RELEASE-READINESS.md) and [database/assistant boundaries](../../docs/CORE-ARCHITECTURE.md) separate from health or payload-restore success.
