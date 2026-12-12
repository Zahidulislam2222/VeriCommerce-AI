"""The only environment/configuration boundary for the evidence core."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .models import CLAIM_PASSAGE_MAX_CHARS


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VC_", extra="ignore", case_sensitive=False)

    settings_file: str | None = None
    database_url: SecretStr
    migration_database_url: SecretStr | None = None
    allowed_origins: list[str] = Field(default_factory=list)
    cookie_name: str = "vc_demo"
    cookie_secure: bool = True
    session_ttl_seconds: int = Field(default=43200, ge=60, le=604800)
    max_active_sessions: int = Field(default=100, ge=1, le=1000)
    max_body_bytes: int = Field(default=262144, ge=1024, le=1048576)
    requests_per_minute: int = Field(default=120, ge=10, le=1000)
    session_creations_per_hour: int = Field(default=20, ge=1, le=100)
    max_products: int = Field(default=50, ge=3, le=500)
    max_sources: int = Field(default=100, ge=6, le=1000)
    max_passages: int = Field(default=500, ge=7, le=5000)
    max_revisions_per_source: int = Field(default=20, ge=1, le=100)
    max_drafts: int = Field(default=100, ge=1, le=1000)
    max_jobs: int = Field(default=200, ge=1, le=1000)
    max_audit_events: int = Field(default=1000, ge=10, le=10000)
    audit_page_size: int = Field(default=50, ge=1, le=1000)
    max_evaluations: int = Field(default=20, ge=1, le=100)
    search_limit: int = Field(default=5, ge=1, le=20)
    max_search_limit: int = Field(default=10, ge=1, le=20)
    lexical_min_score: float = Field(default=0.01, ge=0, le=1)
    # Share of question terms one passage must cover before it can support an answer. Every term:
    # with half, a passage about a related fact answered questions it does not answer (2026-12-11).
    lexical_min_coverage: float = Field(default=1.0, ge=0, le=1)
    # A term is also covered by a passage word whose vector is at least this close ("tall"/"height").
    term_similarity_min: float = Field(default=0.85, ge=0.5, le=1)
    # At most this many best-ranked lexical candidates are checked term by term per request.
    term_coverage_max_passages: int = Field(default=50, ge=1, le=500)
    # Word-vector coverage is skipped (more abstention) when a request would embed more words.
    term_vector_max_words: int = Field(default=400, ge=10, le=5000)
    word_vector_cache_size: int = Field(default=5000, ge=100, le=100000)
    rrf_constant: int = Field(default=60, ge=1, le=100)
    dense_min_similarity: float = Field(default=0.35, ge=-1, le=1)
    db_connect_timeout_seconds: int = Field(default=5, ge=1, le=30)
    db_statement_timeout_ms: int = Field(default=10000, ge=100, le=60000)
    worker_poll_seconds: float = Field(default=1.0, ge=0.1, le=30)
    worker_lease_seconds: int = Field(default=120, ge=10, le=600)
    worker_max_attempts: int = Field(default=3, ge=1, le=5)
    worker_retry_seconds: int = Field(default=3, ge=1, le=60)
    worker_tenant_batch: int = Field(default=100, ge=1, le=1000)
    worker_heartbeat_path: Path = Path(".cache/worker.ready")
    worker_heartbeat_timeout_seconds: int = Field(default=30, ge=10, le=120)
    embedding_enabled: bool = False
    embedding_download_allowed: bool = False
    embedding_model: str | None = None
    embedding_repository: str | None = None
    embedding_revision: str | None = None
    embedding_model_file: str | None = None
    embedding_cache_dir: Path = Path(".cache/models")
    embedding_threads: int = Field(default=1, ge=1, le=4)
    embedding_batch_size: int = Field(default=16, ge=1, le=64)
    seed_path: Path = Path(__file__).resolve().parents[1] / "data" / "demo.json"
    policy_path: Path = Path(__file__).resolve().parents[1] / "data" / "policy.json"
    evaluation_path: Path = Path(__file__).resolve().parents[1] / "data" / "heldout.json"
    migrations_path: Path = Path(__file__).resolve().parents[1] / "migrations"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8081, ge=1024, le=65535)
    api_version: str = Field(default="0.3.0", pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    release_id: str = Field(default="local", pattern=r"^[a-z0-9][a-z0-9.-]{0,63}$")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # One token per operations purpose: reading status, recording backups, reading erasures.
    ops_token_sha256: SecretStr | None = None
    ops_backup_token_sha256: SecretStr | None = None
    ops_erasure_token_sha256: SecretStr | None = None
    ops_publishing_token_sha256: SecretStr | None = None
    db_lock_timeout_ms: int = Field(default=5000, ge=100, le=60000)
    db_idle_in_transaction_timeout_ms: int = Field(default=60000, ge=1000, le=600000)
    assistant_enabled: bool = True
    answer_requests_per_minute: int = Field(default=30, ge=1, le=600)
    embedding_query_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30)
    # Whole benchmark run; it holds one transaction that sends no statements while ranking.
    benchmark_max_seconds: float = Field(default=40.0, ge=1, le=300)
    feedback_retention_days: int = Field(default=180, ge=1, le=730)
    feedback_max_per_tenant: int = Field(default=5000, ge=10, le=100000)
    idempotency_retention_hours: int = Field(default=24, ge=1, le=168)
    erasure_page_size: int = Field(default=1000, ge=10, le=10000)
    public_base_url: str | None = None
    smtp_enabled: bool = False
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_starttls: bool = True
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_sender: str | None = None
    smtp_sender_name: str = "VeriCommerce AI"
    smtp_timeout_seconds: float = Field(default=10.0, ge=1, le=60)
    email_token_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=240)
    email_sends_per_hour: int = Field(default=5, ge=1, le=100)
    mfa_issuer: str = Field(default="VeriCommerce AI", min_length=1, max_length=64)
    mfa_encryption_key: SecretStr | None = None
    email_templates_path: Path = Path(__file__).resolve().parents[1] / "data" / "email.json"
    account_link_path: str = Field(default="/engine", pattern=r"^/[a-z0-9/-]{0,60}$")
    mfa_required_privileged: bool = True
    mfa_step_up_seconds: int = Field(default=900, ge=60, le=43200)
    mfa_attempts_per_hour: int = Field(default=10, ge=3, le=100)
    mfa_period_seconds: int = Field(default=30, ge=15, le=60)
    mfa_window_steps: int = Field(default=1, ge=0, le=2)

    registration_enabled: bool = True
    # Registration without email delivery reveals which addresses exist; only development opts out.
    account_email_required: bool = True
    account_cookie_name: str = "vc_account"
    account_session_ttl_seconds: int = Field(default=43200, ge=60, le=604800)
    account_attempts_per_hour: int = Field(default=20, ge=1, le=1000)
    account_max_tenants: int = Field(default=10, ge=1, le=100)
    account_max_members: int = Field(default=50, ge=1, le=500)
    member_invitations_per_hour: int = Field(default=20, ge=1, le=500)
    account_max_accounts: int = Field(default=1000, ge=1, le=10000)
    account_max_sessions: int = Field(default=10, ge=1, le=50)
    password_scrypt_n: int = Field(default=131072, ge=131072, le=262144)
    password_scrypt_r: int = Field(default=8, ge=8, le=8)
    password_scrypt_p: int = Field(default=1, ge=1, le=1)
    password_scrypt_maxmem: int = Field(default=268435456, ge=268435456, le=536870912)
    password_parallelism: int = Field(default=2, ge=1, le=2)
    password_queue_timeout_seconds: float = Field(default=2.0, ge=0.1, le=10)
    upload_max_bytes: int = Field(default=1048576, ge=1024, le=16777216)
    upload_max_storage_bytes: int = Field(default=16777216, ge=1024, le=268435456)
    upload_max_pixels: int = Field(default=12000000, ge=1024, le=64000000)
    upload_max_pages: int = Field(default=40, ge=1, le=100)
    parser_timeout_seconds: int = Field(default=10, ge=1, le=30)
    parser_memory_bytes: int = Field(default=536870912, ge=134217728, le=1073741824)
    parser_max_text_chars: int = Field(default=100000, ge=1024, le=1000000)
    parser_max_result_bytes: int = Field(default=4194304, ge=1024, le=16777216)
    document_chunk_chars: int = Field(default=CLAIM_PASSAGE_MAX_CHARS, ge=1, le=CLAIM_PASSAGE_MAX_CHARS)
    context_max_chars: int = Field(default=12000, ge=1000, le=50000)
    context_max_passages: int = Field(default=10, ge=1, le=100)
    max_relations: int = Field(default=1000, ge=1, le=10000)
    intelligence_policy_path: Path = Path(__file__).resolve().parents[1] / "data" / "intelligence.json"
    benchmark_path: Path = Path(__file__).resolve().parents[1] / "data" / "benchmark.json"
    benchmark_agent_review_path: Path = (
        Path(__file__).resolve().parents[1] / "data" / "benchmark-agent-review.json"
    )
    recommendations_enabled: bool = False
    recommendation_max_results: int = Field(default=10, ge=1, le=50)
    recommendation_max_products: int = Field(default=2000, ge=1, le=20000)
    recommendation_requests_per_minute: int = Field(default=30, ge=1, le=600)
    recommendation_diversity: float = Field(default=0.7, ge=0, le=1)
    model_registry_path: Path = Path(__file__).resolve().parents[1] / "data" / "model_registry.json"
    shopify_enabled: bool = False
    shopify_client_id: str | None = None
    shopify_client_secret: SecretStr | None = None
    shopify_encryption_key: SecretStr | None = None
    shopify_origin_template: str = "https://{shop}"
    shopify_redirect_uri: str | None = None
    shopify_return_url: str | None = None
    shopify_oauth_cookie_name: str = "vc_shopify_state"
    shopify_api_version: str = "2026-10"
    shopify_scopes: list[str] = Field(default_factory=lambda: ["read_products"])
    shopify_state_ttl_seconds: int = Field(default=600, ge=60, le=1800)
    shopify_callback_max_age_seconds: int = Field(default=600, ge=60, le=1800)
    shopify_clock_skew_seconds: int = Field(default=60, ge=0, le=300)
    shopify_timeout_seconds: float = Field(default=10, ge=1, le=30)
    shopify_operation_timeout_seconds: float = Field(default=30, ge=5, le=120)
    shopify_max_pages: int = Field(default=20, ge=1, le=100)
    shopify_page_size: int = Field(default=25, ge=1, le=100)
    shopify_max_retries: int = Field(default=3, ge=0, le=5)
    shopify_retry_seconds: float = Field(default=1, ge=0, le=10)
    shopify_max_retry_seconds: float = Field(default=5, ge=0, le=30)
    shopify_max_response_bytes: int = Field(default=2097152, ge=1024, le=8388608)
    shopify_webhook_max_bytes: int = Field(default=1048576, ge=1024, le=4194304)
    shopify_webhook_max_age_seconds: int = Field(default=172800, ge=60, le=604800)
    shopify_receipt_retention_days: int = Field(default=30, ge=1, le=90)
    shopify_max_receipts: int = Field(default=10000, ge=100, le=100000)
    shopify_max_syncs: int = Field(default=100, ge=1, le=1000)
    shopify_refresh_margin_seconds: int = Field(default=60, ge=0, le=300)
    shopify_query_path: Path = Path(__file__).resolve().parents[1] / "data" / "shopify_graphql.json"
    # Guarded publishing (Phase 6): a separate app with write access, installed on one store only.
    publishing_enabled: bool = False
    publisher_shop: str | None = None
    publisher_client_id: str | None = None
    publisher_client_secret: SecretStr | None = None
    publish_preview_seconds: int = Field(default=900, ge=60, le=3600)
    publish_max_value_chars: int = Field(default=60000, ge=1000, le=500000)
    # Paid answer check (owner-approved 2026-12-12): asked only after the strict rule declines.
    verifier_enabled: bool = False
    verifier_url: str | None = None
    verifier_model: str | None = None
    verifier_api_key: SecretStr | None = None
    verifier_daily_cap: int = Field(default=500, ge=1, le=5000)
    verifier_daily_cost_usd: float = Field(default=0.045, gt=0, le=5)
    verifier_workspace_hourly_cap: int = Field(default=40, ge=1, le=1000)
    verifier_max_passage_chars: int = Field(default=600, ge=100, le=4000)
    verifier_max_candidates: int = Field(default=6, ge=1, le=12)
    verifier_max_output_tokens: int = Field(default=200, ge=10, le=400)
    # Parts a reply may list; more means a malformed reply. Raise with the output budget.
    verifier_max_question_parts: int = Field(default=4, ge=1, le=8)
    verifier_timeout_seconds: float = Field(default=6.0, gt=0, le=20)
    verifier_prompt_path: Path = Path(__file__).resolve().parents[1] / "data" / "verifier.json"

    def mfa_key_list(self) -> list[str]:
        """`VC_MFA_ENCRYPTION_KEY` as keys, newest first; the one parser for every caller."""
        if self.mfa_encryption_key is None:
            return []
        keys = [key.strip() for key in self.mfa_encryption_key.get_secret_value().split(",")]
        if any(not key for key in keys):
            raise ValueError("VC_MFA_ENCRYPTION_KEY must list one or more keys without blanks")
        return keys

    @model_validator(mode="after")
    def validate_configuration(self) -> Settings:
        # An empty value in a dotenv file means "not configured", not an empty secret.
        for name in (
            "mfa_encryption_key",
            "ops_token_sha256",
            "ops_backup_token_sha256",
            "ops_erasure_token_sha256",
            "ops_publishing_token_sha256",
            "smtp_password",
            "publisher_client_secret",
            "verifier_api_key",
        ):
            value = getattr(self, name)
            if value is not None and not value.get_secret_value():
                setattr(self, name, None)
        for name in (
            "public_base_url",
            "smtp_host",
            "smtp_username",
            "smtp_sender",
            "publisher_shop",
            "publisher_client_id",
            "verifier_url",
            "verifier_model",
        ):
            if getattr(self, name) == "":
                setattr(self, name, None)
        if self.password_scrypt_n & (self.password_scrypt_n - 1):
            raise ValueError("Password scrypt N must be a power of two")
        if self.shopify_enabled:
            if not all(
                (
                    self.shopify_client_id,
                    self.shopify_client_secret,
                    self.shopify_encryption_key,
                    self.shopify_redirect_uri,
                    self.shopify_return_url,
                )
            ):
                raise ValueError("Enabled Shopify requires credentials, encryption and callback/return URLs")
            if self.shopify_scopes != ["read_products"]:
                raise ValueError("This connector permits only read_products")
            if self.shopify_origin_template != "https://{shop}":
                raise ValueError("Shopify transport must use the verified HTTPS shop domain")
            if not re.fullmatch(r"20[0-9]{2}-(01|04|07|10)", self.shopify_api_version):
                raise ValueError("Shopify API version must be a pinned stable quarter")
            for configured in (self.shopify_redirect_uri, self.shopify_return_url):
                parsed = urlsplit(configured or "")
                origin = f"{parsed.scheme}://{parsed.netloc}"
                if (
                    parsed.scheme != "https"
                    or not parsed.hostname
                    or parsed.username
                    or parsed.password
                    or origin not in self.allowed_origins
                ):
                    raise ValueError("Shopify callback/return URLs must use an allowed HTTPS origin")
            if urlsplit(self.shopify_redirect_uri or "").path != "/api/shopify/callback":
                raise ValueError("Shopify callback must use its exact application route")
            from cryptography.fernet import Fernet

            Fernet((self.shopify_encryption_key or SecretStr("")).get_secret_value().encode())
        if self.publisher_shop is not None and not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*\.myshopify\.com", self.publisher_shop
        ):
            raise ValueError("Publishing store must be one exact myshopify.com domain")
        if self.publishing_enabled:
            if not all((self.publisher_shop, self.publisher_client_id, self.publisher_client_secret)):
                raise ValueError("Enabled publishing requires the store and the publisher app's credentials")
            if not re.fullmatch(r"20[0-9]{2}-(01|04|07|10)", self.shopify_api_version):
                raise ValueError("Shopify API version must be a pinned stable quarter")
        if self.verifier_enabled:
            if not all((self.verifier_url, self.verifier_model, self.verifier_api_key)):
                raise ValueError("The enabled answer check requires its URL, model and API key")
            if urlsplit(self.verifier_url or "").scheme != "https":
                raise ValueError("The answer check must use an HTTPS endpoint")
        if self.embedding_enabled:
            fields = (
                self.embedding_model,
                self.embedding_repository,
                self.embedding_revision,
                self.embedding_model_file,
            )
            if not all(fields):
                raise ValueError("Enabled embeddings require configured model/repository/revision/file")
            if len(self.embedding_revision or "") != 40:
                raise ValueError("Embedding revision must be a full immutable commit hash")
        if self.search_limit > self.max_search_limit:
            raise ValueError("Default search limit exceeds configured maximum")
        email_fields = (self.smtp_host, self.smtp_username, self.smtp_password, self.smtp_sender)
        if self.smtp_enabled and not all((*email_fields, self.public_base_url)):
            raise ValueError("Enabled email requires SMTP host, credentials, sender and public base URL")
        if self.public_base_url:
            parsed = urlsplit(self.public_base_url)
            origin = f"{parsed.scheme}://{parsed.netloc}"
            if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "testserver"}:
                raise ValueError("Public base URL must use HTTPS")
            if parsed.path not in {"", "/"} or parsed.query or origin not in self.allowed_origins:
                raise ValueError("Public base URL must be an allowed origin without a path")
        if self.registration_enabled and self.account_email_required and not self.smtp_enabled:
            raise ValueError(
                "Registration needs email delivery (VC_SMTP_ENABLED); development may set "
                "VC_ACCOUNT_EMAIL_REQUIRED=false"
            )
        if self.mfa_required_privileged and self.mfa_encryption_key is None:
            raise ValueError(
                "Required two-step verification needs VC_MFA_ENCRYPTION_KEY; development may set "
                "VC_MFA_REQUIRED_PRIVILEGED=false"
            )
        # A run may overrun its budget by one bounded model wait before it notices. A model call
        # already running is not interrupted, so overrides should keep slack beyond this floor
        # (the defaults leave 15 s).
        benchmark_worst = self.benchmark_max_seconds + self.embedding_query_timeout_seconds
        if self.db_idle_in_transaction_timeout_ms <= benchmark_worst * 1000:
            raise ValueError(
                "Idle-in-transaction timeout must exceed the benchmark budget plus one embedding wait, "
                "because a benchmark run ranks inside one transaction"
            )
        if self.db_idle_in_transaction_timeout_ms <= self.shopify_operation_timeout_seconds * 1000:
            raise ValueError(
                "Idle-in-transaction timeout must exceed the Shopify operation budget, because a "
                "single-use refresh-token rotation runs inside a transaction"
            )
        if self.mfa_encryption_key is not None:
            from cryptography.fernet import Fernet

            # A comma-separated list (newest first) during a key rotation; each must be valid.
            for key in self.mfa_key_list():
                Fernet(key.encode())
        digests = [
            self.ops_token_sha256,
            self.ops_backup_token_sha256,
            self.ops_erasure_token_sha256,
            self.ops_publishing_token_sha256,
        ]
        token_digests = [value.get_secret_value() for value in digests if value is not None]
        if any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in token_digests):
            raise ValueError("Operations tokens must be configured as lowercase SHA-256 hex digests")
        if len(set(token_digests)) != len(token_digests):
            raise ValueError("Each operations purpose needs its own token")
        if self.publishing_enabled and self.worker_lease_seconds < 2 * self.shopify_operation_timeout_seconds:
            raise ValueError("The worker lease must be at least twice one publishing attempt's store budget")
        if self.worker_tenant_batch < self.max_active_sessions:
            raise ValueError("Worker tenant batch must cover all allowed active sessions")
        return self


@lru_cache
def get_settings() -> Settings:
    options: dict[str, Any] = {"_env_file": os.environ.get("VC_SETTINGS_FILE") or None}
    return Settings(**options)
