-- Migration 005 DOWN: Drop indexes before tables/columns reversibly
DO $$
BEGIN
    DROP INDEX IF EXISTS idx_hydration_cache_expires;
    DROP INDEX IF EXISTS idx_corpus_chunks_embedding_hnsw;
    DROP INDEX IF EXISTS idx_corpus_chunks_tenant;
    DROP INDEX IF EXISTS idx_corpus_chunks_winnowing_gin;
    DROP INDEX IF EXISTS idx_doc_zones_sub_tok;

    DROP TABLE IF EXISTS hydration_cache;
    DROP TABLE IF EXISTS oai_repositories;
    DROP TABLE IF EXISTS corpus_chunks;
    DROP TABLE IF EXISTS document_zones;

    ALTER TABLE similarity_reports DROP COLUMN IF EXISTS scoring_version;

    DELETE FROM schema_migrations WHERE version = '005_corpus_chunks_gin_pgvector_oai_cache';
END
$$;
