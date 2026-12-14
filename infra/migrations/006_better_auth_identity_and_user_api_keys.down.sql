-- Migration 006 DOWN: Transactional reversible rollback for Better Auth identity & user API key ownership
-- NOTE: Before running rollback in production, migrate or deactivate Better Auth accounts
-- (auth_provider = 'better_auth') because they do not hold local PBKDF2 passwords.

BEGIN;

DROP POLICY IF EXISTS tenant_isolation_users_write ON users;
DROP POLICY IF EXISTS tenant_isolation_users_select ON users;
DROP POLICY IF EXISTS tenant_isolation_users ON users;

CREATE POLICY tenant_isolation_users ON users
    USING (
        tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')
        OR lower(email) = lower(NULLIF(current_setting('app.auth_lookup_email', true), ''))
        OR current_setting('app.auth_lookup_mode', true) = 'seed'
    );

DROP INDEX IF EXISTS ix_tpc_owner_user_id;
ALTER TABLE tenant_provider_configs DROP COLUMN IF EXISTS owner_user_id;

DROP INDEX IF EXISTS uq_users_external_auth_id;
ALTER TABLE users DROP COLUMN IF EXISTS external_auth_id;
ALTER TABLE users DROP COLUMN IF EXISTS auth_provider;

DELETE FROM schema_migrations WHERE version = '006_better_auth_identity_and_user_api_keys';

COMMIT;
