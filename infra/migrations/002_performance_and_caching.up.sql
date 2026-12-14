-- VeriKarya Migration 002 (UP): Composite Performance Indexes & Citation Consistency Cache
-- Reversible via 002_performance_and_caching.down.sql

CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(64) PRIMARY KEY,
    description VARCHAR(255) NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE submissions
    ADD COLUMN IF NOT EXISTS citation_consistency_json TEXT NOT NULL DEFAULT '';

ALTER TABLE similarity_reports
    ALTER COLUMN exclude_small_match_words SET DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_submissions_tenant_user_created
    ON submissions (tenant_id, user_id, created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_matched_spans_report_tokens
    ON matched_spans (report_id, doc_token_start, doc_token_end);

CREATE INDEX IF NOT EXISTS idx_corpus_tenant_cat_sha
    ON corpus_documents (tenant_id, source_category, content_sha256);

CREATE INDEX IF NOT EXISTS idx_audit_logs_report_id_desc
    ON report_audit_logs (report_id, id DESC);

INSERT INTO schema_migrations (version, description)
VALUES (
    '002_performance_indexes_and_citation_cache',
    'Composite performance indexes & citation consistency cache'
)
ON CONFLICT (version) DO NOTHING;
