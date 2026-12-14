-- Migration 006 UP: Better Auth identity mapping & per-user API key audit/ownership
-- Compatible with PostgreSQL 17 FORCE ROW LEVEL SECURITY (VARCHAR(36) FKs)

BEGIN;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS auth_provider VARCHAR(32) NOT NULL DEFAULT 'local';

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS external_auth_id VARCHAR(128) NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_external_auth_id
    ON users (external_auth_id)
    WHERE external_auth_id IS NOT NULL;

ALTER TABLE tenant_provider_configs
    ADD COLUMN IF NOT EXISTS owner_user_id VARCHAR(36) NULL
    REFERENCES users(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS ix_tpc_owner_user_id
    ON tenant_provider_configs (owner_user_id);

-- Split PostgreSQL RLS policies on users: lookup GUCs apply ONLY to SELECT, never to writes!
DROP POLICY IF EXISTS tenant_isolation_users ON users;
DROP POLICY IF EXISTS tenant_isolation_users_select ON users;
DROP POLICY IF EXISTS tenant_isolation_users_write ON users;

CREATE POLICY tenant_isolation_users_select ON users
    FOR SELECT
    USING (
        tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')
        OR lower(email) = lower(NULLIF(current_setting('app.auth_lookup_email', true), ''))
        OR external_auth_id = NULLIF(current_setting('app.auth_lookup_external_id', true), '')
        OR current_setting('app.auth_lookup_mode', true) = 'seed'
    );

CREATE POLICY tenant_isolation_users_write ON users
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')
        OR current_setting('app.auth_lookup_mode', true) = 'seed'
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')
        OR current_setting('app.auth_lookup_mode', true) = 'seed'
    );

INSERT INTO schema_migrations (version, description)
VALUES ('006_better_auth_identity_and_user_api_keys', 'Better Auth external identity mapping and per-user API key ownership')
ON CONFLICT (version) DO NOTHING;

COMMIT;
