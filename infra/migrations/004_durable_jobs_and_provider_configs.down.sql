-- Migration 004 DOWN: Reversibly remove durable scan_jobs & tenant_provider_configs
DO $$
BEGIN
    DROP POLICY IF EXISTS tenant_isolation_reports ON similarity_reports;
    CREATE POLICY tenant_isolation_reports ON similarity_reports
        USING (
            tenant_id = current_setting('app.current_tenant_id', true)
            OR (
                NULLIF(current_setting('app.public_receipt_code', true), '') IS NOT NULL
                AND receipt_code = current_setting('app.public_receipt_code', true)
            )
        )
        WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));

    DROP INDEX IF EXISTS idx_provider_configs_tenant;
    DROP INDEX IF EXISTS idx_scan_jobs_external;
    DROP INDEX IF EXISTS idx_scan_jobs_tenant_created;
    DROP INDEX IF EXISTS uq_scan_jobs_tenant_idemp;

    DROP TABLE IF EXISTS tenant_provider_configs;
    DROP TABLE IF EXISTS scan_jobs;

    DELETE FROM schema_migrations WHERE version = '004_durable_jobs_and_provider_configs';
END
$$;
