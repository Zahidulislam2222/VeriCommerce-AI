-- Resumption gate (2026-12-10): operating indexes, closed status sets, recovery
-- records, account protection, data rights, duplicate-safe writes and feedback.

CREATE INDEX audit_events_tenant_created ON audit_events(tenant_id, created_at);
CREATE INDEX rate_limits_bucket_start ON rate_limits(bucket_start);
CREATE INDEX memberships_account ON memberships(account_id);
CREATE INDEX account_sessions_account ON account_sessions(account_id);

ALTER TABLE shopify_connections ADD CONSTRAINT shopify_connections_status_known
    CHECK (status IN ('connected','disconnected','reconnect_required'));
ALTER TABLE shopify_bindings ADD CONSTRAINT shopify_bindings_status_known
    CHECK (status IN ('connected','disconnected'));
ALTER TABLE shopify_syncs ADD CONSTRAINT shopify_syncs_status_known
    CHECK (status IN ('running','completed','failed'));
ALTER TABLE shopify_receipts ADD CONSTRAINT shopify_receipts_status_known
    CHECK (status IN ('applied','ignored'));

-- Written by the scheduled off-server backup operator after a verified archive.
CREATE TABLE ops_backups (
    id uuid PRIMARY KEY,
    completed_at timestamptz NOT NULL,
    archive_sha256 text NOT NULL CHECK (archive_sha256 ~ '^[0-9a-f]{64}$'),
    archive_bytes bigint NOT NULL CHECK (archive_bytes > 0),
    kind text NOT NULL CHECK (kind IN ('daily','weekly','manual')),
    recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ops_backups_completed ON ops_backups(completed_at);

-- Liveness of background components, written by the worker at a bounded interval.
CREATE TABLE ops_heartbeats (
    component text PRIMARY KEY CHECK (component IN ('worker')),
    seen_at timestamptz NOT NULL
);

-- Aggregate queue health for the operations status endpoint. Only counts leave the
-- function; it refuses to run when its owner could not see every tenant's rows,
-- so it never reports a silently empty queue.
CREATE FUNCTION ops_job_summary()
RETURNS TABLE(queued bigint, running bigint, oldest_queued_seconds double precision, failed_24h bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user AND (rolsuper OR rolbypassrls)) THEN
        RAISE EXCEPTION 'ops_job_summary owner must bypass row security';
    END IF;
    RETURN QUERY SELECT
        count(*) FILTER (WHERE j.status = 'queued'),
        count(*) FILTER (WHERE j.status = 'running'),
        coalesce(extract(epoch FROM now() - min(j.created_at) FILTER (WHERE j.status = 'queued')), 0)::double precision,
        count(*) FILTER (WHERE j.status = 'failed' AND j.created_at > now() - interval '24 hours')
    FROM jobs j;
END
$$;
REVOKE ALL ON FUNCTION ops_job_summary() FROM PUBLIC;

ALTER TABLE accounts ADD COLUMN email_verified_at timestamptz;
-- Accounts created before verification existed are NOT treated as verified: the earlier demo
-- accepted any address unchecked, so each must confirm it once (at next sign-in when email is on).
ALTER TABLE account_sessions ADD COLUMN mfa_verified_at timestamptz;

CREATE TABLE email_tokens (
    token_hash text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    purpose text NOT NULL CHECK (purpose IN ('verify','reset')),
    expires_at timestamptz NOT NULL,
    used_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX email_tokens_account ON email_tokens(account_id, purpose);
CREATE INDEX email_tokens_expiry ON email_tokens(expires_at);

CREATE TABLE account_mfa (
    account_id uuid PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    encrypted_secret text NOT NULL,
    enabled_at timestamptz,
    last_step bigint NOT NULL DEFAULT 0,
    -- SHA-256 digests of unused single-use recovery codes; a used code is removed.
    recovery_codes text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Identifiers only (random UUIDs); reapplied after any restore so erased data stays erased.
CREATE TABLE erasure_log (
    id uuid PRIMARY KEY,
    account_id uuid NOT NULL,
    tenant_ids uuid[] NOT NULL,
    erased_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE idempotency_keys (
    tenant_id uuid NOT NULL REFERENCES demo_sessions(tenant_id) ON DELETE CASCADE,
    key text NOT NULL CHECK (key ~ '^[A-Za-z0-9-]{16,64}$'),
    route text NOT NULL,
    request_hash text NOT NULL,
    status_code integer NOT NULL,
    response jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, key)
);
CREATE INDEX idempotency_keys_created ON idempotency_keys(created_at);

CREATE TABLE assistant_feedback (
    tenant_id uuid NOT NULL REFERENCES demo_sessions(tenant_id) ON DELETE CASCADE,
    id uuid NOT NULL,
    rating smallint NOT NULL CHECK (rating IN (-1, 1)),
    reason text NOT NULL CHECK (reason IN
        ('helpful','not_relevant','missing_answer','wrong_citation','unclear','other')),
    answer_sha256 text NOT NULL CHECK (answer_sha256 ~ '^[0-9a-f]{64}$'),
    method text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);
CREATE INDEX assistant_feedback_created ON assistant_feedback(tenant_id, created_at);

ALTER TABLE idempotency_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE idempotency_keys FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_only ON idempotency_keys USING
    (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK(tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE assistant_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant_feedback FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_only ON assistant_feedback USING
    (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK(tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

-- Adding a member records an invitation for the address whether or not an account exists,
-- so owners cannot test which addresses are registered. It becomes a membership when the
-- address's owner signs in or confirms the address.
CREATE TABLE member_invitations (
    tenant_id uuid NOT NULL REFERENCES demo_sessions(tenant_id) ON DELETE CASCADE,
    email text NOT NULL CHECK (email = lower(email) AND length(email) BETWEEN 3 AND 254),
    role text NOT NULL CHECK (role IN ('owner','reviewer','editor','viewer')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, email)
);
CREATE INDEX member_invitations_email ON member_invitations(email);
