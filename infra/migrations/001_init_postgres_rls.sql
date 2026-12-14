-- VeriKarya Production PostgreSQL 17 + pgvector + RLS Migration
-- Aligned 1:1 with SQLAlchemy 2.0 ORM schema (services/api/src/verikarya_api/infrastructure/models.py)

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS tenants (
    id VARCHAR(36) PRIMARY KEY,
    slug VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    default_similarity_threshold DOUBLE PRECISION NOT NULL DEFAULT 20.0,
    max_exclude_small_match_words INT NOT NULL DEFAULT 40,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(200) NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'instructor', 'admin')),
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_tenant ON users (tenant_id);

CREATE TABLE IF NOT EXISTS submissions (
    id VARCHAR(36) PRIMARY KEY,
    numeric_submission_id BIGINT NOT NULL UNIQUE,
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(500) NOT NULL,
    author_name VARCHAR(255) NOT NULL,
    faculty VARCHAR(255) NOT NULL DEFAULT '',
    original_filename VARCHAR(255) NOT NULL,
    mime_type VARCHAR(120) NOT NULL,
    file_size_bytes INT NOT NULL DEFAULT 0,
    sha256_hash VARCHAR(64) NOT NULL,
    storage_object_key VARCHAR(255) NOT NULL,
    deposit_policy VARCHAR(32) NOT NULL DEFAULT 'NO_REPOSITORY' CHECK (deposit_policy IN ('NO_REPOSITORY', 'INSTITUTION_ONLY')),
    status VARCHAR(32) NOT NULL DEFAULT 'COMPLETED',
    word_count INT NOT NULL DEFAULT 0,
    char_count INT NOT NULL DEFAULT 0,
    page_count INT NOT NULL DEFAULT 1,
    extracted_text TEXT NOT NULL DEFAULT '',
    forensic_flags_json TEXT NOT NULL DEFAULT '[]',
    sections_json TEXT NOT NULL DEFAULT '[]',
    citation_consistency_json TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_submissions_tenant_created ON submissions (tenant_id, created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_submissions_user ON submissions (user_id);
CREATE INDEX IF NOT EXISTS idx_submissions_sha256 ON submissions (sha256_hash);

CREATE TABLE IF NOT EXISTS corpus_documents (
    id VARCHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(36) REFERENCES tenants(id) ON DELETE CASCADE,
    source_submission_id VARCHAR(36) REFERENCES submissions(id) ON DELETE CASCADE,
    source_category VARCHAR(32) NOT NULL CHECK (source_category IN ('INTERNET', 'PUBLICATION', 'STUDENT_PAPER')),
    external_id VARCHAR(255),
    title VARCHAR(500) NOT NULL,
    domain VARCHAR(255) NOT NULL,
    source_url VARCHAR(1000),
    content_sha256 VARCHAR(64) NOT NULL,
    full_text TEXT NOT NULL,
    winnowing_hashes_json TEXT NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corpus_tenant ON corpus_documents (tenant_id);
CREATE INDEX IF NOT EXISTS idx_corpus_submission ON corpus_documents (source_submission_id);
CREATE INDEX IF NOT EXISTS idx_corpus_sha256 ON corpus_documents (content_sha256);

CREATE TABLE IF NOT EXISTS similarity_reports (
    id VARCHAR(36) PRIMARY KEY,
    submission_id VARCHAR(36) NOT NULL UNIQUE REFERENCES submissions(id) ON DELETE CASCADE,
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    receipt_code VARCHAR(64) NOT NULL UNIQUE,
    similarity_index_pct INT NOT NULL DEFAULT 0,
    internet_sources_pct INT NOT NULL DEFAULT 0,
    publications_pct INT NOT NULL DEFAULT 0,
    student_papers_pct INT NOT NULL DEFAULT 0,
    exclude_quotes BOOLEAN NOT NULL DEFAULT FALSE,
    exclude_bibliography BOOLEAN NOT NULL DEFAULT FALSE,
    exclude_citations BOOLEAN NOT NULL DEFAULT FALSE,
    exclude_abstract BOOLEAN NOT NULL DEFAULT FALSE,
    exclude_small_match_words INT NOT NULL DEFAULT 0,
    exclude_small_match_pct INT NOT NULL DEFAULT 0,
    excluded_source_ids_json TEXT NOT NULL DEFAULT '[]',
    excluded_span_ids_json TEXT NOT NULL DEFAULT '[]',
    degraded_warnings_json TEXT NOT NULL DEFAULT '[]',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS exclude_abstract BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS exclude_small_match_pct INT NOT NULL DEFAULT 0;
ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS excluded_span_ids_json TEXT NOT NULL DEFAULT '[]';

CREATE INDEX IF NOT EXISTS idx_reports_tenant ON similarity_reports (tenant_id);

CREATE TABLE IF NOT EXISTS matched_spans (
    id SERIAL PRIMARY KEY,
    report_id VARCHAR(36) NOT NULL REFERENCES similarity_reports(id) ON DELETE CASCADE,
    span_id VARCHAR(64) NOT NULL,
    corpus_id VARCHAR(64) NOT NULL,
    source_title VARCHAR(500) NOT NULL,
    source_domain VARCHAR(255) NOT NULL,
    source_category VARCHAR(32) NOT NULL CHECK (source_category IN ('INTERNET', 'PUBLICATION', 'STUDENT_PAPER')),
    source_url VARCHAR(1000),
    match_layer VARCHAR(32) NOT NULL,
    match_group VARCHAR(32) NOT NULL,
    doc_char_start INT NOT NULL,
    doc_char_end INT NOT NULL,
    doc_token_start INT NOT NULL,
    doc_token_end INT NOT NULL,
    word_count INT NOT NULL,
    similarity_ratio DOUBLE PRECISION NOT NULL,
    matched_text TEXT NOT NULL,
    source_excerpt TEXT NOT NULL,
    is_quote BOOLEAN NOT NULL DEFAULT FALSE,
    is_bibliography BOOLEAN NOT NULL DEFAULT FALSE,
    is_short_ref BOOLEAN NOT NULL DEFAULT FALSE,
    is_abstract BOOLEAN NOT NULL DEFAULT FALSE
);

ALTER TABLE matched_spans
    ADD COLUMN IF NOT EXISTS is_abstract BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_matched_spans_report ON matched_spans (report_id);
CREATE INDEX IF NOT EXISTS idx_matched_spans_corpus ON matched_spans (corpus_id);

CREATE TABLE IF NOT EXISTS citation_audits (
    id SERIAL PRIMARY KEY,
    submission_id VARCHAR(36) NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    raw_reference TEXT NOT NULL,
    doi VARCHAR(255) NOT NULL,
    status VARCHAR(32) NOT NULL,
    status_label VARCHAR(80) NOT NULL,
    evidence TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_citation_audits_submission ON citation_audits (submission_id);

CREATE TABLE IF NOT EXISTS report_audit_logs (
    id SERIAL PRIMARY KEY,
    report_id VARCHAR(36) NOT NULL REFERENCES similarity_reports(id) ON DELETE CASCADE,
    actor_user_id VARCHAR(36) NOT NULL,
    actor_name VARCHAR(200) NOT NULL,
    action_type VARCHAR(48) NOT NULL,
    source_id VARCHAR(64) NOT NULL,
    source_title VARCHAR(500) NOT NULL,
    reason TEXT NOT NULL,
    score_before INT NOT NULL,
    score_after INT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_report_audit_logs_report ON report_audit_logs (report_id);

-- Row-Level Security policies for multi-tenant isolation (enforced even on table owner)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
ALTER TABLE submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE submissions FORCE ROW LEVEL SECURITY;
ALTER TABLE corpus_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE corpus_documents FORCE ROW LEVEL SECURITY;
ALTER TABLE similarity_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE similarity_reports FORCE ROW LEVEL SECURITY;
ALTER TABLE matched_spans ENABLE ROW LEVEL SECURITY;
ALTER TABLE matched_spans FORCE ROW LEVEL SECURITY;
ALTER TABLE citation_audits ENABLE ROW LEVEL SECURITY;
ALTER TABLE citation_audits FORCE ROW LEVEL SECURITY;
ALTER TABLE report_audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE report_audit_logs FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenant_isolation_users ON users;
CREATE POLICY tenant_isolation_users ON users
    USING (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            NULLIF(current_setting('app.auth_lookup_email', true), '') IS NOT NULL
            AND lower(email) = lower(current_setting('app.auth_lookup_email', true))
        )
        OR current_setting('app.auth_lookup_mode', true) = 'seed'
    )
    WITH CHECK (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR current_setting('app.auth_lookup_mode', true) = 'seed'
    );

DROP POLICY IF EXISTS tenant_isolation_submissions ON submissions;
CREATE POLICY tenant_isolation_submissions ON submissions
    USING (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            NULLIF(current_setting('app.public_receipt_code', true), '') IS NOT NULL
            AND EXISTS (
                SELECT 1
                FROM similarity_reports sr
                WHERE sr.submission_id = submissions.id
                  AND sr.receipt_code = current_setting('app.public_receipt_code', true)
            )
        )
    )
    WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));

DROP POLICY IF EXISTS tenant_or_public_corpus ON corpus_documents;
CREATE POLICY tenant_or_public_corpus ON corpus_documents
    USING (tenant_id IS NULL OR tenant_id = current_setting('app.current_tenant_id', true))
    WITH CHECK (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            tenant_id IS NULL
            AND current_setting('app.auth_lookup_mode', true) = 'seed'
        )
    );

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

DROP POLICY IF EXISTS tenant_isolation_matched_spans ON matched_spans;
CREATE POLICY tenant_isolation_matched_spans ON matched_spans
    USING (
        EXISTS (
            SELECT 1
            FROM similarity_reports sr
            WHERE sr.id = matched_spans.report_id
              AND sr.tenant_id = current_setting('app.current_tenant_id', true)
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM similarity_reports sr
            WHERE sr.id = matched_spans.report_id
              AND sr.tenant_id = current_setting('app.current_tenant_id', true)
        )
    );

DROP POLICY IF EXISTS tenant_isolation_citation_audits ON citation_audits;
CREATE POLICY tenant_isolation_citation_audits ON citation_audits
    USING (
        EXISTS (
            SELECT 1
            FROM submissions s
            WHERE s.id = citation_audits.submission_id
              AND s.tenant_id = current_setting('app.current_tenant_id', true)
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM submissions s
            WHERE s.id = citation_audits.submission_id
              AND s.tenant_id = current_setting('app.current_tenant_id', true)
        )
    );

DROP POLICY IF EXISTS tenant_isolation_audit_logs ON report_audit_logs;
CREATE POLICY tenant_isolation_audit_logs ON report_audit_logs
    USING (
        EXISTS (
            SELECT 1
            FROM similarity_reports sr
            WHERE sr.id = report_audit_logs.report_id
              AND sr.tenant_id = current_setting('app.current_tenant_id', true)
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1
            FROM similarity_reports sr
            WHERE sr.id = report_audit_logs.report_id
              AND sr.tenant_id = current_setting('app.current_tenant_id', true)
        )
    );

CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(64) PRIMARY KEY,
    description VARCHAR(255) NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO schema_migrations (version, description)
VALUES (
    '001_report_filter_extensions',
    'Report filter extensions & abstract zoning'
)
ON CONFLICT (version) DO NOTHING;

-- Idempotent default institution tenant + least-privilege NOSUPERUSER NOBYPASSRLS role
DO $$
BEGIN
    INSERT INTO tenants (id, slug, name, default_similarity_threshold, max_exclude_small_match_words)
    VALUES ('11111111-1111-4111-8111-111111111111', 'univ-nusantara', 'Universitas Nusantara', 20.0, 40)
    ON CONFLICT (slug) DO NOTHING;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verikarya_app') THEN
        CREATE ROLE verikarya_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO verikarya_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO verikarya_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO verikarya_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO verikarya_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO verikarya_app;
