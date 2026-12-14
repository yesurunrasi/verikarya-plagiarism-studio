-- VeriKarya Migration 003 (UP): AI Writing Indicator & Turnitin Core API v1 Sync Columns
-- Reversible via 003_ai_detection_and_tca.down.sql

ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS ai_score_pct INT;
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS ai_raw_score_pct INT NOT NULL DEFAULT 0;
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS ai_status VARCHAR(32) NOT NULL DEFAULT 'UNAVAILABLE';
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS ai_display_label VARCHAR(16) NOT NULL DEFAULT 'N/A';
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS ai_provider VARCHAR(64) NOT NULL DEFAULT 'verikarya-stylometric-v1';
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS ai_analysis_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS tca_submission_id VARCHAR(128);
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS tca_status VARCHAR(48);
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS tca_last_event_id VARCHAR(128);

CREATE INDEX IF NOT EXISTS idx_reports_tca_submission
    ON similarity_reports (tca_submission_id);

INSERT INTO schema_migrations (version, description)
VALUES (
    '003_ai_detection_and_tca_tracking',
    'AI writing indicator analysis & Turnitin Core API v1 sync tracking'
)
ON CONFLICT (version) DO NOTHING;
