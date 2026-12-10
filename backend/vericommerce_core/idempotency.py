"""Duplicate-safe client writes keyed by the `Idempotency-Key` request header.

The key, the request fingerprint and the stored response commit in the same
transaction as the write, under a per-key advisory lock, so a retried request
replays the original response instead of creating a second logical effect.
A key is optional; without one the write behaves exactly as before.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from fastapi import HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic_core import to_jsonable_python

from .database import Connection
from .settings import Settings

# Protocol constants: header name and accepted key shape (UUIDs and similar tokens).
HEADER = "Idempotency-Key"
KEY_PATTERN = re.compile(r"^[A-Za-z0-9-]{16,64}$")


def requested_key(request: Request) -> str | None:
    value = request.headers.get(HEADER)
    if value is None:
        return None
    if not KEY_PATTERN.fullmatch(value):
        raise HTTPException(422, "Idempotency-Key must be 16–64 letters, digits or hyphens")
    return value


def fingerprint(route: str, payload: Any) -> str:
    canonical = json.dumps(to_jsonable_python(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((route + "\n" + canonical).encode()).hexdigest()


def replay(
    db: Connection, tenant_id: str, key: str | None, route: str, request_hash: str, settings: Settings
) -> dict[str, Any] | None:
    """Return the stored response for a repeated key, or None when the write should run."""
    if key is None:
        return None
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (tenant_id + ":" + key,))
    db.execute(
        "DELETE FROM idempotency_keys WHERE tenant_id=%s AND created_at<now()-(%s * interval '1 hour')",
        (tenant_id, settings.idempotency_retention_hours),
    )
    row = db.execute(
        "SELECT route,request_hash,response FROM idempotency_keys WHERE tenant_id=%s AND key=%s",
        (tenant_id, key),
    ).fetchone()
    if row is None:
        return None
    if row["route"] != route or row["request_hash"] != request_hash:
        raise HTTPException(422, "Idempotency-Key was already used for a different request")
    stored: dict[str, Any] = row["response"]
    return stored


def remember(
    db: Connection,
    tenant_id: str,
    key: str | None,
    route: str,
    request_hash: str,
    status_code: int,
    response: dict[str, Any],
) -> dict[str, Any]:
    # Stored and returned in the response serializer's own form, so a replay is identical.
    encoded: dict[str, Any] = to_jsonable_python(response)
    if key is not None:
        db.execute(
            "INSERT INTO idempotency_keys(tenant_id,key,route,request_hash,status_code,response) "
            "VALUES(%s,%s,%s,%s,%s,%s)",
            (tenant_id, key, route, request_hash, status_code, Jsonb(encoded)),
        )
    return encoded


def revise(db: Connection, tenant_id: str, key: str | None, response: dict[str, Any]) -> dict[str, Any]:
    """Replace a reserved key's stored response once a multi-step write finishes."""
    encoded: dict[str, Any] = to_jsonable_python(response)
    if key is not None:
        db.execute(
            "UPDATE idempotency_keys SET response=%s WHERE tenant_id=%s AND key=%s",
            (Jsonb(encoded), tenant_id, key),
        )
    return encoded


def forget(db: Connection, tenant_id: str, key: str | None) -> None:
    """Release a reserved key after a failed write so the same key may retry it."""
    if key is not None:
        db.execute("DELETE FROM idempotency_keys WHERE tenant_id=%s AND key=%s", (tenant_id, key))
