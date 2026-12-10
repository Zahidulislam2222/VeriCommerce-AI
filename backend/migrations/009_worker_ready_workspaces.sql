-- The worker used to visit up to a fixed batch of workspaces per pass, in rotation, to look for
-- work. Measured 2026-12-11: a queued job waited 3 s with 100 workspaces and 40 s with 1,000.
-- This function returns only workspaces that have something the worker can act on, so pickup
-- no longer depends on how many idle workspaces exist. Only workspace ids leave the function;
-- it refuses to run when its owner cannot see every tenant's rows, so it never silently
-- reports "no work".
CREATE INDEX jobs_worker_ready ON jobs(tenant_id) WHERE status IN ('queued', 'running');

CREATE FUNCTION worker_ready_tenants(batch integer, max_attempts integer)
RETURNS TABLE(tenant_id uuid)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user AND (rolsuper OR rolbypassrls)) THEN
        RAISE EXCEPTION 'worker_ready_tenants owner must bypass row security';
    END IF;
    RETURN QUERY
    SELECT s.tenant_id FROM demo_sessions s
    WHERE s.expires_at > now() AND (
        EXISTS (
            SELECT 1 FROM jobs j WHERE j.tenant_id = s.tenant_id AND (
                (j.status = 'queued' AND j.available_at <= now() AND j.attempts < max_attempts)
                -- An expired lease is either reclaimed or, with no attempts left, swept to failed.
                OR (j.status = 'running' AND j.lease_until < now())
            )
        )
        -- A publication whose job ended without recording an outcome still has to be settled.
        OR EXISTS (
            SELECT 1 FROM publications p JOIN jobs j ON j.tenant_id = p.tenant_id AND j.id = p.job_id
            WHERE p.tenant_id = s.tenant_id AND j.status = 'failed'
              AND p.status IN ('queued', 'sending', 'reverse_queued', 'reversing')
        )
    )
    -- Least recently visited first, so one busy workspace cannot starve the others.
    ORDER BY s.last_worker_scan_at NULLS FIRST, s.created_at, s.tenant_id
    LIMIT batch;
END
$$;
REVOKE ALL ON FUNCTION worker_ready_tenants(integer, integer) FROM PUBLIC;
