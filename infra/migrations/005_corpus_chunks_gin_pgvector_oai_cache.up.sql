-- Migration 005 UP: Corpus Chunks (GIN + pgvector >= 0.7 halfvec), Document Zones, OAI Repos, Hydration Cache & Scoring Version
-- Enforces FORCE RLS on tenant-scoped tables and preserves all existing rows.

ALTER TABLE similarity_reports
    ADD COLUMN IF NOT EXISTS scoring_version SMALLINT NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS document_zones (
    id BIGSERIAL PRIMARY KEY,
    submission_id VARCHAR(36) NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    zone_type VARCHAR(32) NOT NULL
        CHECK (zone_type IN ('FRONT_MATTER', 'ABSTRACT', 'BODY', 'BLOCK_QUOTE', 'INLINE_QUOTE', 'INLINE_CITATION', 'BIBLIOGRAPHY')),
    char_start INT NOT NULL,
    char_end INT NOT NULL,
    token_start INT NOT NULL,
    token_end INT NOT NULL,
    language_code VARCHAR(8) NOT NULL DEFAULT 'id',
    confidence REAL NOT NULL DEFAULT 1.0
);

CREATE INDEX IF NOT EXISTS idx_doc_zones_sub_tok
    ON document_zones (submission_id, token_start);

CREATE TABLE IF NOT EXISTS corpus_chunks (
    id BIGSERIAL PRIMARY KEY,
    corpus_doc_id VARCHAR(36) NOT NULL REFERENCES corpus_documents(id) ON DELETE CASCADE,
    tenant_id VARCHAR(36) REFERENCES tenants(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    language_code VARCHAR(8) NOT NULL DEFAULT 'id',
    license_class VARCHAR(24) NOT NULL DEFAULT 'FAIR_USE_EXCERPT'
        CHECK (license_class IN ('OPEN_ACCESS_CC', 'TENANT_OWNED', 'FAIR_USE_EXCERPT')),
    chunk_text TEXT,
    stemmed_text TEXT NOT NULL DEFAULT '',
    winnowing_hashes_json TEXT NOT NULL DEFAULT '[]',
    winnowing_hashes BIGINT[] NOT NULL DEFAULT ARRAY[]::BIGINT[],
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (corpus_doc_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_corpus_chunks_winnowing_gin
    ON corpus_chunks USING GIN (winnowing_hashes);
CREATE INDEX IF NOT EXISTS idx_corpus_chunks_tenant
    ON corpus_chunks (tenant_id) WHERE tenant_id IS NOT NULL;

-- Conditionally add pgvector halfvec(1024) + HNSW index when pgvector C extension >= 0.7.0
DO $$
DECLARE
    vec_ver TEXT;
    major_v INT;
    minor_v INT;
BEGIN
    SELECT extversion INTO vec_ver FROM pg_extension WHERE extname = 'vector';
    IF vec_ver IS NOT NULL THEN
        major_v := COALESCE(NULLIF(split_part(vec_ver, '.', 1), ''), '0')::INT;
        minor_v := COALESCE(NULLIF(split_part(vec_ver, '.', 2), ''), '0')::INT;
        IF major_v > 0 OR (major_v = 0 AND minor_v >= 7) THEN
            ALTER TABLE corpus_chunks ADD COLUMN IF NOT EXISTS embedding halfvec(1024);
            CREATE INDEX IF NOT EXISTS idx_corpus_chunks_embedding_hnsw
                ON corpus_chunks USING hnsw (embedding halfvec_cosine_ops)
                WITH (m = 16, ef_construction = 64);
        END IF;
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS oai_repositories (
    id VARCHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(36) REFERENCES tenants(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    domain VARCHAR(255) NOT NULL,
    oai_base_url TEXT NOT NULL UNIQUE,
    software_type VARCHAR(32) NOT NULL DEFAULT 'eprints'
        CHECK (software_type IN ('eprints', 'dspace', 'ojs3', 'neliti', 'core_id', 'custom')),
    allow_http_fallback BOOLEAN NOT NULL DEFAULT FALSE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    last_datestamp VARCHAR(32),
    last_resumption_token TEXT,
    total_indexed_docs INT NOT NULL DEFAULT 0,
    last_error TEXT,
    last_synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hydration_cache (
    url_sha256 CHAR(64) PRIMARY KEY,
    canonical_url TEXT NOT NULL,
    domain VARCHAR(255) NOT NULL,
    content_type VARCHAR(32) NOT NULL CHECK (content_type IN ('pdf', 'html')),
    extracted_title VARCHAR(500) NOT NULL DEFAULT '',
    extracted_text TEXT NOT NULL,
    word_count INT NOT NULL DEFAULT 0,
    discovered_pdf_url TEXT,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hydration_cache_expires
    ON hydration_cache (expires_at);

ALTER TABLE document_zones ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_zones FORCE ROW LEVEL SECURITY;
ALTER TABLE corpus_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE corpus_chunks FORCE ROW LEVEL SECURITY;
ALTER TABLE oai_repositories ENABLE ROW LEVEL SECURITY;
ALTER TABLE oai_repositories FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenant_isolation_doc_zones ON document_zones;
CREATE POLICY tenant_isolation_doc_zones ON document_zones
    USING (tenant_id = current_setting('app.current_tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));

DROP POLICY IF EXISTS tenant_or_public_corpus_chunks ON corpus_chunks;
CREATE POLICY tenant_or_public_corpus_chunks ON corpus_chunks
    USING (tenant_id IS NULL OR tenant_id = current_setting('app.current_tenant_id', true))
    WITH CHECK (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            tenant_id IS NULL
            AND current_setting('app.auth_lookup_mode', true) IN ('seed', 'harvester')
        )
    );

DROP POLICY IF EXISTS tenant_or_public_oai_repos ON oai_repositories;
CREATE POLICY tenant_or_public_oai_repos ON oai_repositories
    USING (tenant_id IS NULL OR tenant_id = current_setting('app.current_tenant_id', true))
    WITH CHECK (
        tenant_id = current_setting('app.current_tenant_id', true)
        OR (
            tenant_id IS NULL
            AND current_setting('app.auth_lookup_mode', true) IN ('seed', 'harvester')
        )
    );

INSERT INTO schema_migrations (version, description)
VALUES (
    '005_corpus_chunks_gin_pgvector_oai_cache',
    'Corpus chunks GIN/pgvector, document zones, OAI-PMH repositories, hydration cache, and scoring_version'
)
ON CONFLICT (version) DO NOTHING;
