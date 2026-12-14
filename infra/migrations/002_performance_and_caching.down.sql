-- VeriKarya Migration 002 (DOWN, PostgreSQL): Safe Reversible Rollback

DROP INDEX IF EXISTS idx_audit_logs_report_id_desc;
DROP INDEX IF EXISTS idx_corpus_tenant_cat_sha;
DROP INDEX IF EXISTS idx_matched_spans_report_tokens;
DROP INDEX IF EXISTS idx_submissions_tenant_user_created;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'similarity_reports'
          AND column_name = 'exclude_small_match_words'
    ) THEN
        ALTER TABLE similarity_reports
            ALTER COLUMN exclude_small_match_words SET DEFAULT 8;
    END IF;

    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'submissions'
          AND column_name = 'citation_consistency_json'
    ) THEN
        ALTER TABLE submissions
            DROP COLUMN citation_consistency_json;
    END IF;
END
$$;

DELETE FROM schema_migrations
WHERE version = '002_performance_indexes_and_citation_cache';
