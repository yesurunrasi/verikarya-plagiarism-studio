-- Migration 004 UP: Durable Scan Jobs, Encrypted Per-Tenant Provider Configs & Scoped Webhook RLS
-- Compatible with PostgreSQL 17 FORCE RLS (role verikarya_app) and VARCHAR(36) FKs from 001.

CREATE TABLE IF NOT EXISTS scan_jobs (
    id VARCHAR(36) PRIMARY KEY,
    batch_id VARCHAR(36),
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    submission_id VARCHAR(36) REFERENCES submissions(id) ON DELETE SET NULL,
    report_id VARCHAR(36) REFERENCES similarity_reports(id) ON DELETE SET NULL,
    idempotency_key VARCHAR(128),
    engine_mode VARCHAR(32) NOT NULL DEFAULT 'verikarya_sovereign_v6'
        CHECK (engine_mode IN ('verikarya_sovereign_v6', 'copyleaks_v3', 'drillbit_v1', 'turnitin_tca_v1')),
    external_scan_id VARCHAR(128),
    status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',
    stage_idx SMALLINT NOT NULL DEFAULT 0,
    progress_pct SMALLINT NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
    initial_filters_json TEXT NOT NULL DEFAULT '{}',
    error_code VARCHAR(64),
    error_detail TEXT,
    attempt_count SMALLINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_scan_jobs_tenant_idemp
    ON scan_jobs (tenant_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_scan_jobs_tenant_created
    ON scan_jobs (tenant_id, created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_scan_jobs_external
    ON scan_jobs (engine_mode, external_scan_id) WHERE external_scan_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS tenant_provider_configs (
    id VARCHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    provider_code VARCHAR(32) NOT NULL
        CHECK (provider_code IN ('turnitin_tca', 'copyleaks', 'drillbit', 'gptzero', 'pangram', 'originality', 'brave', 'exa')),
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    base_url TEXT,
    encrypted_credentials BYTEA NOT NULL,
    encryption_nonce BYTEA NOT NULL,
    key_version SMALLINT NOT NULL DEFAULT 1,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, provider_code)
);

CREATE INDEX IF NOT EXISTS idx_provider_configs_tenant
    ON tenant_provider_configs (tenant_id, provider_code);

ALTER TABLE scan_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE scan_jobs FORCE ROW LEVEL SECURITY;
ALTER TABLE tenant_provider_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_provider_configs FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenant_isolation_scan_jobs ON scan_jobs;
CREATE POLICY tenant_isolation_scan_jobs ON scan_jobs
    USING (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            NULLIF(current_setting('app.webhook_lookup_ref', true), '') IS NOT NULL
            AND external_scan_id = current_setting('app.webhook_lookup_ref', true)
        )
    )
    WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));

DROP POLICY IF EXISTS tenant_isolation_provider_configs ON tenant_provider_configs;
CREATE POLICY tenant_isolation_provider_configs ON tenant_provider_configs
    USING (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            NULLIF(current_setting('app.webhook_tenant_slug', true), '') IS NOT NULL
            AND EXISTS (
                SELECT 1
                FROM tenants t
                WHERE t.id = tenant_provider_configs.tenant_id
                  AND t.slug = current_setting('app.webhook_tenant_slug', true)
            )
        )
    )
    WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));

-- Extend similarity_reports FORCE RLS policy to support scoped TCA/external webhook lookup
DROP POLICY IF EXISTS tenant_isolation_reports ON similarity_reports;
CREATE POLICY tenant_isolation_reports ON similarity_reports
    USING (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            NULLIF(current_setting('app.public_receipt_code', true), '') IS NOT NULL
            AND receipt_code = current_setting('app.public_receipt_code', true)
        )
        OR (
            NULLIF(current_setting('app.webhook_lookup_ref', true), '') IS NOT NULL
            AND (
                tca_submission_id = current_setting('app.webhook_lookup_ref', true)
                OR submission_id = current_setting('app.webhook_lookup_ref', true)
            )
        )
    )
    WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));

INSERT INTO schema_migrations (version, description)
VALUES (
    '004_durable_jobs_and_provider_configs',
    'Durable scan_jobs queue tracking, encrypted tenant provider configs, and scoped webhook RLS'
)
ON CONFLICT (version) DO NOTHING;
