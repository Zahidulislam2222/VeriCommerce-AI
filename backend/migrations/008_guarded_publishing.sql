-- Phase 6 (2026-12-11): guarded publishing of approved drafts to one allowlisted
-- development store. A publication row and its job commit together (transactional
-- outbox); the worker reads the live value before and after every write.

ALTER TABLE jobs DROP CONSTRAINT jobs_kind_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_kind_check
    CHECK (kind IN ('ingest','draft','upload','publish','reverse'));

-- The workspace whose catalog was imported from the publishing store. One store per workspace.
CREATE TABLE publishing_targets (
    tenant_id uuid PRIMARY KEY REFERENCES demo_sessions(tenant_id) ON DELETE CASCADE,
    -- Unique across workspaces (enforced even where row security hides the other row).
    shop text NOT NULL UNIQUE CHECK (shop ~ '^[a-z0-9][a-z0-9-]*\.myshopify\.com$'),
    bound_by uuid NOT NULL,
    imported_at timestamptz,
    products integer NOT NULL DEFAULT 0 CHECK (products >= 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE publications (
    tenant_id uuid NOT NULL REFERENCES demo_sessions(tenant_id) ON DELETE CASCADE,
    id uuid NOT NULL,
    draft_id uuid NOT NULL,
    product_id text NOT NULL,
    shop text NOT NULL,
    remote_id text NOT NULL CHECK (remote_id ~ '^gid://shopify/Product/[0-9]+$'),
    field text NOT NULL CHECK (field IN ('description')),
    before_value text NOT NULL,
    target_value text NOT NULL,
    draft_sha256 text NOT NULL CHECK (draft_sha256 ~ '^[0-9a-f]{64}$'),
    source_fingerprint text NOT NULL,
    actor uuid NOT NULL,
    binding text NOT NULL CHECK (binding ~ '^[0-9a-f]{64}$'),
    expires_at timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN (
        'preview','queued','sending','succeeded','failed','conflict','cancelled','unknown',
        'reverse_queued','reversing','reversed','reversal_conflict','reversal_failed')),
    job_id uuid,
    -- Set (in its own commit) just before each store write; a refused or abandoned job without it
    -- provably sent nothing in that job.
    write_attempted boolean NOT NULL DEFAULT false,
    -- The status a reversal started from, restored when the reversal sends nothing.
    reverse_from text CHECK (reverse_from IS NULL OR reverse_from IN ('succeeded','reversal_failed','reversal_conflict')),
    written_value text,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    confirmed_at timestamptz,
    completed_at timestamptz,
    reversed_at timestamptz,
    PRIMARY KEY (tenant_id, id),
    FOREIGN KEY (tenant_id, draft_id) REFERENCES drafts(tenant_id, id) ON DELETE CASCADE
);
CREATE INDEX publications_product ON publications(tenant_id, remote_id, status);
-- At most one publication per product may be in flight, so two writes never race each other.
CREATE UNIQUE INDEX publications_one_in_flight ON publications(tenant_id, remote_id)
    WHERE status IN ('queued','sending','reverse_queued','reversing');

-- Operator switches read by every worker before a store write. Global, not tenant data.
CREATE TABLE ops_flags (
    name text PRIMARY KEY CHECK (name IN ('publishing_paused')),
    enabled boolean NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO ops_flags(name, enabled) VALUES ('publishing_paused', false);

ALTER TABLE publishing_targets ENABLE ROW LEVEL SECURITY;
ALTER TABLE publishing_targets FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_only ON publishing_targets USING
    (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK(tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE publications FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_only ON publications USING
    (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK(tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
