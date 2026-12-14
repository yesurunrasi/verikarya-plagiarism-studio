-- VeriKarya Migration 003 (DOWN, PostgreSQL): Safe Reversible Rollback

DROP INDEX IF EXISTS idx_reports_tca_submission;
DROP INDEX IF EXISTS ix_similarity_reports_tca_submission_id;

DO $$
DECLARE
    col_name TEXT;
BEGIN
    FOREACH col_name IN ARRAY ARRAY[
        'tca_last_event_id',
        'tca_status',
        'tca_submission_id',
        'ai_analysis_json',
        'ai_provider',
        'ai_display_label',
        'ai_status',
        'ai_raw_score_pct',
        'ai_score_pct'
    ] LOOP
        IF EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_name = 'similarity_reports'
              AND column_name = col_name
        ) THEN
            EXECUTE format('ALTER TABLE similarity_reports DROP COLUMN %I', col_name);
        END IF;
    END LOOP;
END
$$;

DELETE FROM schema_migrations
WHERE version = '003_ai_detection_and_tca_tracking';
