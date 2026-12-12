"""Guarded publishing of approved drafts to one allowlisted development store (Phase 6).

Flow: an approver previews an approved, current draft against the store's live value;
the preview binds tenant, approver, draft text, evidence fingerprint, product, field,
the live value and an expiry. Confirming that exact binding commits the publication
and its job together (transactional outbox). The worker reads the live value before
writing and refuses if it changed, writes once, and claims success only after reading
back the result. Shopify offers neither an idempotency key nor compare-and-swap for
product updates, so a retry after an unknown outcome reconciles by reading first.
Store calls never run inside a database transaction.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from . import idempotency
from .account_repository import account_identity
from .database import Connection, tenant_lock, transaction
from .jobs import enqueue
from .models import EmptyBody
from .observability import log
from .operations import publishing_paused
from .publisher_client import (
    ChangeRefused,
    Publisher,
    PublishRejected,
    WriteOutcomeUnknown,
    comparable,
    description_html,
)
from .repository import audit, draft_by_id, ensure_current_draft
from .security import authorized_transaction
from .settings import Settings
from .shopify_repository import apply_record, product_number, timestamp

router = APIRouter(prefix="/api/publishing")
FIELD = "description"
PRODUCT_ID = re.compile(r"^shopify_([0-9]{1,20})$")
IN_FLIGHT = ("queued", "sending", "reverse_queued", "reversing")
LIST_LIMIT = 50
# Test seam for the worker, which has no application object; routes use app.state instead.
WORKER_TRANSPORT: Any = None


def publisher(settings: Settings, request: Request | None = None) -> Publisher:
    transport = getattr(request.app.state, "publisher_transport", None) if request else WORKER_TRANSPORT
    return Publisher(settings, transport)


class PreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_id: UUID


class ConfirmInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    binding: str = Field(pattern=r"^[0-9a-f]{64}$")


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def binding_of(row: dict[str, Any]) -> str:
    """Everything an approval covers; any change to one of them voids the confirmation."""
    fields = {
        "tenant": str(row["tenant_id"]),
        "actor": str(row["actor"]),
        "draft": str(row["draft_id"]),
        "draft_sha256": row["draft_sha256"],
        "sources": row["source_fingerprint"],
        "product": row["product_id"],
        "remote": row["remote_id"],
        "field": row["field"],
        "before_sha256": sha256(row["before_value"]),
        "target_sha256": sha256(row["target_value"]),
        "expires_at": row["expires_at"].astimezone(UTC).isoformat(),
    }
    return sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")))


def output(row: dict[str, Any]) -> dict[str, Any]:
    hidden = {"tenant_id", "binding", "actor"}
    return {
        key: (str(value) if isinstance(value, UUID) else value)
        for key, value in row.items()
        if key not in hidden
    }


def require_account(request: Request, tenant_id: str) -> str:
    """Publishing is an account action: anonymous demo workspaces cannot write to a store."""
    identity = account_identity(request, required=False)
    if identity is None or str(identity["active_tenant_id"]) != tenant_id:
        raise HTTPException(403, "Publishing requires a signed-in approver of this workspace")
    return str(identity["id"])


def tenant_of(request: Request) -> str:
    identity = account_identity(request)
    if identity is None:
        raise HTTPException(401, "Account login required")
    return str(identity["active_tenant_id"])


def enabled(settings: Settings) -> None:
    if not settings.publishing_enabled or settings.publisher_shop is None:
        raise HTTPException(503, "Publishing is not enabled on this server")


def target(db: Connection, tenant_id: str, settings: Settings) -> dict[str, Any]:
    row = db.execute("SELECT * FROM publishing_targets WHERE tenant_id=%s", (tenant_id,)).fetchone()
    if row is None:
        raise HTTPException(409, "Import the publishing store's catalog into this workspace first")
    if row["shop"] != settings.publisher_shop:
        raise HTTPException(409, "This workspace is bound to a store that is no longer allowed")
    return dict(row)


def remote_product(db: Connection, tenant_id: str, product_id: str) -> tuple[str, str]:
    """A parent product imported from the bound store (the read connector is barred on bound workspaces)."""
    row = db.execute(
        "SELECT fields FROM products WHERE tenant_id=%s AND id=%s", (tenant_id, product_id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Product not found")
    if row["fields"].get("parent_product_id"):
        raise HTTPException(
            409, "Variant text would replace the description every variant shares; publish the parent's draft"
        )
    match = PRODUCT_ID.fullmatch(product_id)
    if match is None:
        raise HTTPException(409, "Only products imported from the publishing store can be published")
    imported = db.execute(
        "SELECT 1 FROM shopify_records WHERE tenant_id=%s AND product_id=%s", (tenant_id, match.group(1))
    ).fetchone()
    if imported is None:
        raise HTTPException(409, "This product was not imported from the publishing store")
    return product_id, "gid://shopify/Product/" + match.group(1)


def require_second_factor(request: Request) -> None:
    """Publishing always needs a recently confirmed second factor, whatever the global setting."""
    from .account_repository import require_recent_mfa

    settings: Settings = request.app.state.settings
    identity = account_identity(request)
    if identity is None:
        raise HTTPException(401, "Account login required")
    require_recent_mfa(identity, settings.model_copy(update={"mfa_required_privileged": True}))


@router.get("")
def status(request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    tenant_id = tenant_of(request)
    with authorized_transaction(request, tenant_id, "read") as db:
        bound = db.execute(
            "SELECT shop,imported_at,products FROM publishing_targets WHERE tenant_id=%s", (tenant_id,)
        ).fetchone()
        rows = db.execute(
            "SELECT * FROM publications WHERE tenant_id=%s ORDER BY created_at DESC LIMIT %s",
            (tenant_id, LIST_LIMIT),
        ).fetchall()
        paused = publishing_paused(db)
    return {
        "enabled": settings.publishing_enabled,
        "paused": paused,
        "store": settings.publisher_shop if settings.publishing_enabled else None,
        "target": dict(bound) if bound else None,
        "preview_seconds": settings.publish_preview_seconds,
        "publications": [output(dict(row)) for row in rows],
    }


@router.post("/import")
def import_catalog(_: EmptyBody, request: Request) -> dict[str, Any]:
    """Bind this workspace to the publishing store and import its catalog as evidence."""
    settings: Settings = request.app.state.settings
    enabled(settings)
    tenant_id = tenant_of(request)
    with authorized_transaction(request, tenant_id, "shopify") as db:
        actor = require_account(request, tenant_id)
        connected = db.execute(
            "SELECT 1 FROM shopify_connections WHERE tenant_id=%s AND status='connected'", (tenant_id,)
        ).fetchone()
        if connected:
            raise HTTPException(
                409, "Disconnect the read-only store before using this workspace for publishing"
            )
        existing = db.execute(
            "SELECT shop FROM publishing_targets WHERE tenant_id=%s", (tenant_id,)
        ).fetchone()
        if existing and existing["shop"] != settings.publisher_shop:
            raise HTTPException(409, "This workspace is bound to a different store")
    # Provider reads run with no transaction or lock held. The read is complete or raises, so a
    # product missing from it is no longer in the store.
    read_started = datetime.now(UTC)
    records = publisher(settings, request).catalog()
    with authorized_transaction(request, tenant_id, "shopify") as db:
        tenant_lock(db, tenant_id)
        if db.execute(
            "SELECT 1 FROM shopify_connections WHERE tenant_id=%s AND status='connected'", (tenant_id,)
        ).fetchone():
            raise HTTPException(
                409, "Disconnect the read-only store before using this workspace for publishing"
            )
        try:
            db.execute(
                "INSERT INTO publishing_targets(tenant_id,shop,bound_by) VALUES(%s,%s,%s) "
                "ON CONFLICT (tenant_id) DO NOTHING",
                (tenant_id, settings.publisher_shop, actor),
            )
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "The publishing store is already bound to another workspace") from None
        for product in records:
            apply_record(db, tenant_id, product, listed_at(db, tenant_id, product), False, settings)
            db.execute(
                "UPDATE shopify_records SET payload=payload || %s WHERE tenant_id=%s AND product_id=%s "
                "AND NOT payload @> %s",
                (
                    Jsonb(PUBLISHING_ORIGIN),
                    tenant_id,
                    product_number(product.get("id")),
                    Jsonb(PUBLISHING_ORIGIN),
                ),
            )
        retired = retire_missing(db, tenant_id, records, read_started, settings)
        db.execute(
            "UPDATE publishing_targets SET imported_at=now(),products=%s WHERE tenant_id=%s",
            (len(records), tenant_id),
        )
        audit(db, tenant_id, "publishing.imported", settings.publisher_shop or "", settings)
    log(logging.INFO, "publishing.imported", products=len(records), retired=retired)
    return {"store": settings.publisher_shop, "products": len(records), "retired": retired}


PUBLISHING_ORIGIN = {"origin": "publishing"}


def listed_at(db: Connection, tenant_id: str, product: dict[str, Any]) -> datetime:
    """A complete read that lists a product undoes an earlier refresh retirement of it.

    Store timestamps are older than the retirement date, so the listing is dated just after it.
    A deletion reported by the store itself is never undone here.
    """
    event = timestamp(product.get("updatedAt"))
    current = db.execute(
        "SELECT event_at,deleted,payload->>'retired_by' AS retired_by FROM shopify_records "
        "WHERE tenant_id=%s AND product_id=%s",
        (tenant_id, product_number(product.get("id"))),
    ).fetchone()
    if current and current["deleted"] and current["retired_by"] == "refresh" and current["event_at"] >= event:
        return current["event_at"] + timedelta(microseconds=1)
    return event


def retire_missing(
    db: Connection, tenant_id: str, records: list[dict[str, Any]], read_started: datetime, settings: Settings
) -> int:
    """Retire imported products that a complete store read no longer contains (deleted in the store).

    Uses the same path as a store's delete notification. Only records this publishing binding
    imported are considered; evidence kept from an earlier read-only store connection is left alone
    (records from before origins were marked count only when the workspace never had one). The
    retirement is dated before the read began by a second (store timestamps have whole seconds) plus
    the configured clock skew, so a product the store created or changed during the read is not retired.
    """
    present = {product_number(product.get("id")) for product in records}
    never_connected = not db.execute(
        "SELECT 1 FROM shopify_connections WHERE tenant_id=%s", (tenant_id,)
    ).fetchone()
    rows = db.execute(
        "SELECT product_id FROM shopify_records WHERE tenant_id=%s AND NOT deleted "
        "AND (payload->>'origin'='publishing' OR %s)",
        (tenant_id, never_connected),
    ).fetchall()
    retired_at = read_started.replace(microsecond=0) - timedelta(
        seconds=1 + settings.shopify_clock_skew_seconds
    )
    retired = 0
    for row in rows:
        if row["product_id"] in present:
            continue
        if apply_record(db, tenant_id, {"id": row["product_id"]}, retired_at, True, settings):
            db.execute(
                "UPDATE shopify_records SET payload=payload || %s WHERE tenant_id=%s AND product_id=%s",
                (Jsonb({**PUBLISHING_ORIGIN, "retired_by": "refresh"}), tenant_id, row["product_id"]),
            )
            retired += 1
    return retired


@router.post("/previews", status_code=201)
def preview(body: PreviewInput, request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    enabled(settings)
    require_second_factor(request)
    tenant_id = tenant_of(request)
    with authorized_transaction(request, tenant_id, "approve") as db:
        actor = require_account(request, tenant_id)
        target(db, tenant_id, settings)
        draft = draft_by_id(db, tenant_id, str(body.draft_id), lock=True)
        ensure_current_draft(db, tenant_id, draft)
        if draft["status"] != "approved":
            raise HTTPException(409, "Only an approved draft can be published")
        product_id, remote_id = remote_product(db, tenant_id, draft["product_id"])
        draft_sha256 = sha256(draft["text"])
        fingerprint = draft["source_fingerprint"]
    target_value = description_html(draft["text"])
    if len(target_value) > settings.publish_max_value_chars:
        raise HTTPException(422, "The draft exceeds the configured description size")
    try:
        live = publisher(settings, request).read(remote_id)
    except PublishRejected as exc:
        raise HTTPException(409, str(exc)) from None
    with authorized_transaction(request, tenant_id, "approve") as db:
        if require_account(request, tenant_id) != actor:
            raise HTTPException(403, "The signed-in approver changed during the preview")
        current = draft_by_id(db, tenant_id, str(body.draft_id), lock=True)
        ensure_current_draft(db, tenant_id, current)
        if (
            current["status"] != "approved"
            or sha256(current["text"]) != draft_sha256
            or current["source_fingerprint"] != fingerprint
        ):
            raise HTTPException(409, "The draft or its evidence changed during the preview; preview again")
        db.execute(
            "DELETE FROM publications WHERE tenant_id=%s AND status='preview' AND expires_at<now()",
            (tenant_id,),
        )
        row = {
            "tenant_id": tenant_id,
            "id": str(uuid4()),
            "draft_id": str(body.draft_id),
            "product_id": product_id,
            "shop": settings.publisher_shop,
            "remote_id": remote_id,
            "field": FIELD,
            "before_value": live,
            "target_value": target_value,
            "draft_sha256": draft_sha256,
            "source_fingerprint": fingerprint,
            "actor": actor,
            "expires_at": datetime.now(UTC).replace(microsecond=0)
            + timedelta(seconds=settings.publish_preview_seconds),
        }
        row["binding"] = binding_of(row)
        db.execute(
            "INSERT INTO publications(tenant_id,id,draft_id,product_id,shop,remote_id,field,before_value,"
            "target_value,draft_sha256,source_fingerprint,actor,binding,expires_at,status) "
            "VALUES(%(tenant_id)s,%(id)s,%(draft_id)s,%(product_id)s,%(shop)s,%(remote_id)s,%(field)s,"
            "%(before_value)s,%(target_value)s,%(draft_sha256)s,%(source_fingerprint)s,%(actor)s,%(binding)s,"
            "%(expires_at)s,'preview')",
            row,
        )
        audit(db, tenant_id, "publication.previewed", row["id"], settings)
        stored = db.execute(
            "SELECT * FROM publications WHERE tenant_id=%s AND id=%s", (tenant_id, row["id"])
        ).fetchone()
    result = output(dict(stored)) if stored else {}
    citations = draft["citations"]
    return {
        "publication": result,
        "binding": row["binding"],
        "citations": citations,
        "unchanged": comparable(live) == comparable(target_value),
    }


def locked_publication(db: Connection, tenant_id: str, publication_id: UUID) -> dict[str, Any]:
    row = db.execute(
        "SELECT * FROM publications WHERE tenant_id=%s AND id=%s FOR UPDATE", (tenant_id, str(publication_id))
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Publication not found")
    return dict(row)


@router.post("/{publication_id}/confirm")
def confirm(publication_id: UUID, body: ConfirmInput, request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    enabled(settings)
    require_second_factor(request)
    tenant_id = tenant_of(request)
    key = idempotency.requested_key(request)
    route = "publishing.confirm"
    request_hash = idempotency.fingerprint(route, {"publication": str(publication_id), **body.model_dump()})
    with authorized_transaction(request, tenant_id, "approve") as db:
        actor = require_account(request, tenant_id)
        stored = idempotency.replay(db, tenant_id, key, route, request_hash, settings)
        if stored is not None:
            return stored
        row = locked_publication(db, tenant_id, publication_id)
        if row["status"] != "preview":
            raise HTTPException(409, "This preview was already confirmed, cancelled or replaced")
        if str(row["actor"]) != actor:
            raise HTTPException(403, "Only the approver who reviewed this preview can confirm it")
        if row["expires_at"] <= datetime.now(UTC):
            raise HTTPException(409, "This preview expired; preview the change again")
        if not hmac.compare_digest(body.binding, row["binding"]) or binding_of(row) != row["binding"]:
            raise HTTPException(409, "The confirmation does not match the reviewed change")
        target(db, tenant_id, settings)
        draft = draft_by_id(db, tenant_id, str(row["draft_id"]), lock=True)
        ensure_current_draft(db, tenant_id, draft)
        if (
            draft["status"] != "approved"
            or sha256(draft["text"]) != row["draft_sha256"]
            or draft["source_fingerprint"] != row["source_fingerprint"]
        ):
            raise HTTPException(409, "The draft or its evidence changed after review; preview again")
        if comparable(row["before_value"]) == comparable(row["target_value"]):
            raise HTTPException(409, "The store already shows this text; there is nothing to publish")
        if publishing_paused(db):
            raise HTTPException(409, "Publishing is paused by the operator; nothing was sent")
        try:
            with db.transaction():
                job = enqueue(db, tenant_id, "publish", {"publication_id": str(publication_id)}, settings)
                db.execute(
                    "UPDATE publications SET status='queued',job_id=%s,confirmed_at=now() "
                    "WHERE tenant_id=%s AND id=%s",
                    (job["id"], tenant_id, str(publication_id)),
                )
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "Another change to this product is already in progress") from None
        audit(db, tenant_id, "publication.confirmed", str(publication_id), settings)
        current = locked_publication(db, tenant_id, publication_id)
        result = {"publication": output(current)}
        return idempotency.remember(db, tenant_id, key, route, request_hash, 200, result)


@router.post("/{publication_id}/cancel")
def cancel(publication_id: UUID, _: EmptyBody, request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    tenant_id = tenant_of(request)
    with authorized_transaction(request, tenant_id, "approve") as db:
        require_account(request, tenant_id)
        row = locked_publication(db, tenant_id, publication_id)
        if row["status"] not in {"preview", "queued"}:
            raise HTTPException(409, "Only a change that has not started sending can be cancelled")
        db.execute(
            "UPDATE publications SET status='cancelled',completed_at=now() WHERE tenant_id=%s AND id=%s",
            (tenant_id, str(publication_id)),
        )
        if row["job_id"]:
            db.execute(
                "UPDATE jobs SET status='failed',error='Cancelled before sending',lease_until=NULL "
                "WHERE tenant_id=%s AND id=%s AND status='queued'",
                (tenant_id, row["job_id"]),
            )
        audit(db, tenant_id, "publication.cancelled", str(publication_id), settings)
        return {"publication": output(locked_publication(db, tenant_id, publication_id))}


@router.post("/{publication_id}/reverse")
def reverse(publication_id: UUID, _: EmptyBody, request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    enabled(settings)
    require_second_factor(request)
    tenant_id = tenant_of(request)
    key = idempotency.requested_key(request)
    route = "publishing.reverse"
    request_hash = idempotency.fingerprint(route, {"publication": str(publication_id)})
    with authorized_transaction(request, tenant_id, "approve") as db:
        require_account(request, tenant_id)
        stored = idempotency.replay(db, tenant_id, key, route, request_hash, settings)
        if stored is not None:
            return stored
        row = locked_publication(db, tenant_id, publication_id)
        if row["status"] not in {"succeeded", "reversal_failed", "reversal_conflict"}:
            raise HTTPException(409, "Only a completed publication can be reversed")
        if publishing_paused(db):
            raise HTTPException(409, "Publishing is paused by the operator; nothing was sent")
        try:
            with db.transaction():
                job = enqueue(db, tenant_id, "reverse", {"publication_id": str(publication_id)}, settings)
                db.execute(
                    "UPDATE publications SET status='reverse_queued',job_id=%s,reverse_from=%s,"
                    "write_attempted=false WHERE tenant_id=%s AND id=%s",
                    (job["id"], row["status"], tenant_id, str(publication_id)),
                )
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "Another change to this product is already in progress") from None
        audit(db, tenant_id, "publication.reversal_requested", str(publication_id), settings)
        result = {"publication": output(locked_publication(db, tenant_id, publication_id))}
        return idempotency.remember(db, tenant_id, key, route, request_hash, 200, result)


# ---- Worker side -----------------------------------------------------------------------------

STARTING = {"publish": ("queued", "sending"), "reverse": ("reverse_queued", "reversing")}
DONE = {"publish": "succeeded", "reverse": "reversed"}
CONFLICT = {"publish": "conflict", "reverse": "reversal_conflict"}
UNKNOWN = {"publish": "unknown", "reverse": "reversal_failed"}
UNKNOWN_MESSAGE = "Outcome unknown: a change may have reached the store. Check the store before trying again."
EARLIER = {
    "succeeded": "The published text remains.",
    "reversal_failed": "The earlier restore's outcome is still unknown; check the store.",
    "reversal_conflict": "The store's changed text was left as it is.",
}


def unsent(kind: str, publication: dict[str, Any], reason: str) -> tuple[str, str]:
    """Outcome when this job provably sent nothing.

    A publish failed; a reversal returns to the status it started from.
    """
    if kind == "publish":
        return "failed", reason + "; nothing was sent."
    earlier = publication.get("reverse_from") or "succeeded"
    return earlier, reason + "; nothing was sent. " + EARLIER[earlier]


def finish(
    settings: Settings,
    tenant_id: str,
    job: dict[str, Any],
    attempt: int,
    working: str,
    status: str,
    written: str | None,
    error: str | None,
) -> dict[str, Any]:
    """Record an outcome only while this worker still owns the job claim and the row is in `working`."""
    publication_id = str(job["payload"]["publication_id"])
    publish = job["kind"] == "publish"
    with transaction(settings, tenant_id) as db:
        owned = db.execute(
            "SELECT 1 FROM jobs WHERE tenant_id=%s AND id=%s AND status='running' AND attempts=%s FOR UPDATE",
            (tenant_id, job["id"], attempt),
        ).fetchone()
        changed = None
        if owned:
            changed = db.execute(
                "UPDATE publications SET status=%s,written_value=coalesce(%s,written_value),error=%s,"
                "completed_at=CASE WHEN %s THEN now() ELSE completed_at END,"
                "reversed_at=CASE WHEN %s='reversed' THEN now() ELSE reversed_at END "
                "WHERE tenant_id=%s AND id=%s AND status=%s RETURNING id",
                (status, written, error, publish, status, tenant_id, publication_id, working),
            ).fetchone()
            if changed:
                audit(db, tenant_id, "publication." + status, publication_id, settings)
    log(
        logging.INFO if status in {"succeeded", "reversed"} else logging.WARNING,
        "publication." + status,
        publication_id=publication_id,
        fenced=changed is None,
    )
    return {"publication_id": publication_id, "status": status if changed else "fenced"}


def run_job(settings: Settings, tenant_id: str, job: dict[str, Any], attempt: int) -> dict[str, Any]:
    kind = job["kind"]
    publication_id = str(job["payload"]["publication_id"])
    queued, working = STARTING[kind]
    with transaction(settings, tenant_id) as db:
        owned = db.execute(
            "SELECT status,attempts FROM jobs WHERE tenant_id=%s AND id=%s FOR UPDATE", (tenant_id, job["id"])
        ).fetchone()
        if owned is None or owned["status"] != "running" or owned["attempts"] != attempt:
            return {"publication_id": publication_id, "status": "fenced"}
        row = db.execute(
            "SELECT * FROM publications WHERE tenant_id=%s AND id=%s FOR UPDATE", (tenant_id, publication_id)
        ).fetchone()
        if row is None or row["status"] not in (queued, working) or str(row["job_id"]) != str(job["id"]):
            return {"publication_id": publication_id, "status": row["status"] if row else "missing"}
        publication = dict(row)
        # Only a recorded write attempt (this job, any earlier attempt) means the store may have changed.
        earlier_write = bool(publication["write_attempted"])
        refusal = None
        if not settings.publishing_enabled or publication["shop"] != settings.publisher_shop:
            refusal = "Publishing to this store is not enabled"
        elif publishing_paused(db):
            refusal = "Publishing was paused by the operator"
        db.execute(
            "UPDATE publications SET status=%s WHERE tenant_id=%s AND id=%s",
            (working, tenant_id, publication_id),
        )
    if refusal is not None:
        if earlier_write:
            outcome, message = UNKNOWN[kind], refusal + " during a retry. " + UNKNOWN_MESSAGE
        else:
            outcome, message = unsent(kind, publication, refusal)
        return finish(settings, tenant_id, job, attempt, working, outcome, None, message)
    if kind == "publish":
        expected, desired = publication["before_value"], publication["target_value"]
    else:
        expected, desired = (
            publication["written_value"] or publication["target_value"],
            publication["before_value"],
        )
    sent = False  # set before the write call: a write may land even when its response is lost
    try:
        client = publisher(settings)
        live = client.read(publication["remote_id"])
        # A store already showing the desired text is "done" only when a write of ours may have put it
        # there; otherwise a merchant edit that happens to match is still a change we did not make.
        ours_possible = earlier_write or publication.get("reverse_from") == "reversal_failed"
        if live != expected:
            if ours_possible and comparable(live) == comparable(desired):
                # Already applied, for example after a crash between the write and its acknowledgement.
                return finish(
                    settings,
                    tenant_id,
                    job,
                    attempt,
                    working,
                    DONE[kind],
                    live if kind == "publish" else None,
                    None,
                )
            # Exact comparison: a markup-only merchant edit (an added image or link) is also a change.
            return finish(
                settings,
                tenant_id,
                job,
                attempt,
                working,
                CONFLICT[kind],
                None,
                "The store value changed since review; nothing was written. Reconcile it manually.",
            )
        with transaction(settings, tenant_id) as db:
            # Lock the claim and require an unexpired lease, so a worker whose lease ran out cannot mark
            # (and then write) while another worker has already claimed the job and read no marker.
            claim = db.execute(
                "SELECT 1 FROM jobs WHERE tenant_id=%s AND id=%s AND status='running' AND attempts=%s "
                "AND lease_until>clock_timestamp() FOR UPDATE",
                (tenant_id, job["id"], attempt),
            ).fetchone()
            # Read the pause flag again in the commit that precedes the write: the operator may have
            # paused while this job read the store. A request already sent cannot be recalled.
            paused_now = bool(claim) and publishing_paused(db)
            marked = (
                db.execute(
                    "UPDATE publications SET write_attempted=true WHERE tenant_id=%s AND id=%s AND status=%s "
                    "RETURNING id",
                    (tenant_id, publication_id, working),
                ).fetchone()
                if claim and not paused_now
                else None
            )
        if paused_now:
            reason = "Publishing was paused by the operator"
            if earlier_write:
                outcome, message = UNKNOWN[kind], reason + " during a retry. " + UNKNOWN_MESSAGE
            else:
                outcome, message = unsent(kind, publication, reason)
            return finish(settings, tenant_id, job, attempt, working, outcome, None, message)
        if marked is None:
            return {"publication_id": publication_id, "status": "fenced"}
        sent = True
        client.write(publication["remote_id"], desired)
        after = client.read(publication["remote_id"])
        if comparable(after) != comparable(desired):
            return finish(
                settings,
                tenant_id,
                job,
                attempt,
                working,
                CONFLICT[kind],
                None,
                "The store value after writing differs from the approved change; check the store.",
            )
        return finish(
            settings, tenant_id, job, attempt, working, DONE[kind], after if kind == "publish" else None, None
        )
    except PublishRejected as exc:
        # The store validated and refused the write (not applied), or the product disappeared.
        if not isinstance(exc, ChangeRefused) and (sent or earlier_write):
            return finish(
                settings,
                tenant_id,
                job,
                attempt,
                working,
                UNKNOWN[kind],
                None,
                str(exc)[:300] + ". " + UNKNOWN_MESSAGE,
            )
        if isinstance(exc, ChangeRefused):
            # The write reached the store and was refused by its validation: nothing changed.
            status = "failed" if kind == "publish" else publication.get("reverse_from") or "succeeded"
            refused = "The store refused the change (" + str(exc)[:300] + "); nothing was changed."
            if kind == "reverse":
                refused += " " + EARLIER[status]
            return finish(settings, tenant_id, job, attempt, working, status, None, refused)
        status, message = unsent(kind, publication, str(exc)[:400])
        return finish(settings, tenant_id, job, attempt, working, status, None, message)
    except (HTTPException, WriteOutcomeUnknown) as exc:
        detail = str(exc.detail) if isinstance(exc, HTTPException) else str(exc)
        credentials = isinstance(exc, HTTPException) and exc.status_code in {403, 409}
        possibly_written = sent or earlier_write
        final = attempt >= settings.worker_max_attempts
        # 403: the credential lacks the scope (permanent). 409: refused token, already dropped from the
        # cache, so a retry with a fresh token may succeed.
        permanent = isinstance(exc, HTTPException) and exc.status_code == 403
        if credentials and not possibly_written and (permanent or final):
            status, message = unsent(kind, publication, detail[:300])
            return finish(settings, tenant_id, job, attempt, working, status, None, message)
        if final:
            if possibly_written:
                return finish(
                    settings, tenant_id, job, attempt, working, UNKNOWN[kind], None, UNKNOWN_MESSAGE
                )
            status, message = unsent(
                kind, publication, "The store could not be reached after bounded retries"
            )
            return finish(settings, tenant_id, job, attempt, working, status, None, message)
        # Retried (not terminal): the next attempt reads the store before writing.
        raise WriteOutcomeUnknown("Store call failed: " + detail[:200]) from None


def settle_abandoned(db: Connection, tenant_id: str, settings: Settings) -> None:
    """Publications whose job ended without finishing (worker died on its last attempt)."""
    rows = db.execute(
        "UPDATE publications p SET status=CASE "
        "WHEN p.write_attempted AND p.status IN ('queued','sending') THEN 'unknown' "
        "WHEN p.write_attempted THEN 'reversal_failed' "
        "WHEN p.status IN ('queued','sending') THEN 'failed' "
        "ELSE coalesce(p.reverse_from,'succeeded') END,"
        "error=CASE WHEN p.write_attempted THEN %s "
        "WHEN p.reverse_from='reversal_failed' THEN 'The background job ended before sending; nothing was "
        "sent. The earlier restore''s outcome is still unknown; check the store.' "
        "ELSE 'The background job ended before sending; nothing was sent.' END,"
        "completed_at=CASE WHEN p.status IN ('queued','sending') THEN now() ELSE p.completed_at END "
        "FROM jobs j WHERE p.tenant_id=%s AND j.tenant_id=p.tenant_id AND j.id=p.job_id "
        "AND j.status='failed' AND p.status IN ('queued','sending','reverse_queued','reversing') "
        "RETURNING p.id,p.status",
        (UNKNOWN_MESSAGE, tenant_id),
    ).fetchall()
    for row in rows:
        audit(db, tenant_id, "publication." + row["status"], str(row["id"]), settings)
        log(logging.WARNING, "publication.abandoned", publication_id=str(row["id"]), status=row["status"])
