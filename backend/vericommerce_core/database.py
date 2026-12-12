"""Bounded PostgreSQL connections and transaction-local tenant contexts."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .settings import Settings

Connection = psycopg.Connection[dict[str, Any]]

# Schema identifiers are fixed protocol constants, shared by readiness and recovery.
TENANT_TABLES = (
    "products",
    "sources",
    "source_revisions",
    "passages",
    "drafts",
    "jobs",
    "audit_events",
    "evaluations",
    "shopify_connections",
    "shopify_receipts",
    "shopify_records",
    "shopify_syncs",
    "evidence_uploads",
    "image_reviews",
    "knowledge_relations",
    "source_tombstones",
    "product_tombstones",
    "benchmark_runs",
    "benchmark_reviews",
    "idempotency_keys",
    "assistant_feedback",
    "publishing_targets",
    "publications",
)
GLOBAL_TABLES = (
    "demo_sessions",
    "rate_limits",
    "accounts",
    "memberships",
    "account_sessions",
    "shopify_bindings",
    "shopify_oauth_states",
    "ops_backups",
    "assistant_verifier_usage",
    "ops_heartbeats",
    "email_tokens",
    "account_mfa",
    "erasure_log",
    "member_invitations",
    "ops_flags",
)


@contextmanager
def transaction(settings: Settings, tenant_id: str | None = None) -> Iterator[Connection]:
    with psycopg.connect(
        settings.database_url.get_secret_value(),
        row_factory=dict_row,
        connect_timeout=settings.db_connect_timeout_seconds,
    ) as connection:
        connection.execute(
            "SELECT set_config('statement_timeout', %s, true),set_config('lock_timeout', %s, true),"
            "set_config('idle_in_transaction_session_timeout', %s, true)",
            (
                str(settings.db_statement_timeout_ms),
                str(settings.db_lock_timeout_ms),
                str(settings.db_idle_in_transaction_timeout_ms),
            ),
        )
        if tenant_id is not None:
            connection.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        yield connection


def check_runtime_role(connection: Connection) -> None:
    role = connection.execute(
        "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user"
    ).fetchone()
    if role is None or role["rolsuper"] or role["rolbypassrls"]:
        raise RuntimeError("Runtime database role must not be superuser or BYPASSRLS")


def tenant_lock(connection: Connection, tenant_id: str) -> None:
    connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (tenant_id,))
