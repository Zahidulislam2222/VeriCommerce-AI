"""Resumption gate G10/G13: provider calls outside database locks, and keyed sync and evaluation."""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
import test_identity_and_shopify as support

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402


@pytest.fixture(autouse=True)
def store(monkeypatch: Any) -> None:
    monkeypatch.setattr(support, "SHOP", f"test-{uuid.uuid4().hex}.myshopify.com")


def admin() -> psycopg.Connection[Any]:
    return psycopg.connect(os.environ["VC_TEST_ADMIN_DATABASE_URL"], autocommit=True)


def during_catalog_fetch(client: Any, action: Any) -> list[Any]:
    """Run `action` inside the provider call for each catalog page, then answer normally."""
    original = client.app.state.shopify_transport
    seen: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if not request.url.path.endswith("/oauth/access_token") and "VeriCommerceProducts" in json.loads(
            request.content
        ).get("query", ""):
            seen.append(action())
        return original.handle_request(request)

    client.app.state.shopify_transport = httpx.MockTransport(handler)
    return seen


def connected(settings: Any) -> tuple[Any, Any, str]:
    config = support.configured(settings)
    client = support.browser(config)
    client.__enter__()
    tenant = str(support.register(client)["active_tenant_id"])
    support.install_provider(client, config)
    support.connect(client, config)
    return config, client, tenant


def test_catalog_pages_are_fetched_without_a_held_connection_lock(settings: Any) -> None:
    config, client, tenant = connected(settings)

    def probe() -> dict[str, Any]:
        with admin() as db:
            try:
                with db.transaction():
                    db.execute(
                        "SELECT 1 FROM shopify_connections WHERE tenant_id=%s FOR UPDATE NOWAIT", (tenant,)
                    )
                locked = False
            except psycopg.errors.LockNotAvailable:
                locked = True
        return {"locked": locked}

    seen = during_catalog_fetch(client, probe)
    response = client.post("/api/shopify/sync", json={})
    client.__exit__(None, None, None)
    expect(response.status_code == 200, response.text)
    expect(len(seen) == 1, f"one catalog page fetched: {seen}")
    expect(seen[0]["locked"] is False, "the connection row was not locked during the provider call")


def test_disconnect_during_fetch_imports_nothing(settings: Any) -> None:
    config, client, tenant = connected(settings)

    def disconnect() -> None:
        with admin() as db:
            db.execute("SET lock_timeout = '2s'")
            db.execute("UPDATE shopify_connections SET status='disconnected' WHERE tenant_id=%s", (tenant,))

    during_catalog_fetch(client, disconnect)
    response = client.post("/api/shopify/sync", json={})
    products = client.get("/api/products").json()["products"]
    history = client.get("/api/shopify").json()["syncs"]
    client.__exit__(None, None, None)
    expect(response.status_code == 409, response.text)
    expect(not any(item["id"].startswith("shopify_") for item in products), "no store products imported")
    expect(history[0]["status"] == "failed", f"sync recorded as failed: {history[0]}")


def test_keyed_sync_runs_once_and_failed_keys_can_retry(settings: Any) -> None:
    config, client, tenant = connected(settings)
    calls = support.install_provider(
        client,
        config,
        [{"data": {"products": {"nodes": [support.product()], "pageInfo": {"hasNextPage": False}}}}],
    )
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    first = client.post("/api/shopify/sync", json={}, headers=headers)
    second = client.post("/api/shopify/sync", json={}, headers=headers)
    syncs = client.get("/api/shopify").json()["syncs"]
    expect(first.status_code == second.status_code == 200, first.text + second.text)
    expect(first.json() == second.json(), "replay returns the completed sync")
    expect(len(calls) == 1, f"the catalog was fetched once: {len(calls)}")
    expect(len(syncs) == 1, "one sync recorded")

    support.install_provider(client, config, [{"data": {"products": {"nodes": "invalid"}}}])
    retry = {"Idempotency-Key": str(uuid.uuid4())}
    failed = client.post("/api/shopify/sync", json={}, headers=retry)
    support.install_provider(client, config)
    again = client.post("/api/shopify/sync", json={}, headers=retry)
    client.__exit__(None, None, None)
    expect(failed.status_code == 502, failed.text)
    expect(again.status_code == 200 and again.json()["sync"]["status"] == "completed", again.text)


def test_keyed_evaluation_runs_once(client: Any, settings: Any) -> None:
    from vericommerce_core.database import transaction

    headers = {"Idempotency-Key": str(uuid.uuid4())}
    first = client.post("/api/evaluations", json={}, headers=headers)
    tenant = first.headers["x-workspace-id"]
    second = client.post("/api/evaluations", json={}, headers=headers)
    expect(first.status_code == second.status_code == 200, first.text)
    expect(first.json()["id"] == second.json()["id"], "replay returns the same evaluation")
    with transaction(settings, tenant) as db:
        count = db.execute("SELECT count(*) AS n FROM evaluations WHERE tenant_id=%s", (tenant,)).fetchone()
    expect(count is not None and count["n"] == 1, "one evaluation stored")


def test_oauth_code_exchange_runs_without_an_open_transaction(settings: Any) -> None:
    config = support.configured(settings)
    with support.browser(config) as client:
        tenant = str(support.register(client)["active_tenant_id"])
        support.install_provider(client, config)
        original = client.app.state.shopify_transport
        waiting: list[int] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/oauth/access_token"):
                with admin() as db:
                    row = db.execute(
                        "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                        "AND state LIKE 'idle in transaction%%' AND pid<>pg_backend_pid()"
                    ).fetchone()
                    waiting.append(int(row[0]) if row else -1)
            return original.handle_request(request)

        client.app.state.shopify_transport = httpx.MockTransport(handler)
        support.connect(client, config)
        expect(client.get("/api/shopify").json()["connection"]["shop"] == support.SHOP, "store connected")
    expect(waiting == [0], f"no open transaction during the code exchange: {waiting} ({tenant})")


def test_tenant_context_does_not_outlive_its_transaction(settings: Any) -> None:
    """The property a connection pool would rely on: no tenant carries over to the next use."""
    with psycopg.connect(os.environ["VC_TEST_DATABASE_URL"], autocommit=True) as db:
        with db.transaction():
            db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(uuid.uuid4()),))
        after_commit = db.execute("SELECT current_setting('app.tenant_id', true)").fetchone()
        try:
            with db.transaction():
                db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(uuid.uuid4()),))
                raise RuntimeError("roll back")
        except RuntimeError:
            pass
        after_rollback = db.execute("SELECT current_setting('app.tenant_id', true)").fetchone()
    expect(after_commit is not None and not after_commit[0], f"empty after commit: {after_commit}")
    expect(after_rollback is not None and not after_rollback[0], f"empty after rollback: {after_rollback}")
