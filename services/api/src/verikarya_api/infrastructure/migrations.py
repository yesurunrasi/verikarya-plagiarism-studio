"""Versioned, reversible database migration runner for SQLite and PostgreSQL."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

MIGRATION_V1 = "001_report_filter_extensions"
MIGRATION_V2 = "002_performance_indexes_and_citation_cache"
MIGRATION_V3 = "003_ai_detection_and_tca_tracking"
MIGRATION_V4 = "004_durable_jobs_and_provider_configs"
MIGRATION_V5 = "005_corpus_chunks_gin_pgvector_oai_cache"
MIGRATION_V6 = "006_better_auth_identity_and_user_api_keys"

ALL_MIGRATIONS: tuple[str, ...] = (
    MIGRATION_V1,
    MIGRATION_V2,
    MIGRATION_V3,
    MIGRATION_V4,
    MIGRATION_V5,
    MIGRATION_V6,
)
_ORDERED_VERSIONS = ALL_MIGRATIONS

_V1_COLUMNS: tuple[tuple[str, str, str], ...] = (
    (
        "similarity_reports",
        "exclude_abstract",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN exclude_abstract BOOLEAN NOT NULL DEFAULT 0",
    ),
    (
        "similarity_reports",
        "exclude_small_match_pct",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN exclude_small_match_pct INTEGER NOT NULL DEFAULT 0",
    ),
    (
        "similarity_reports",
        "excluded_span_ids_json",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN excluded_span_ids_json TEXT NOT NULL DEFAULT '[]'",
    ),
    (
        "matched_spans",
        "is_abstract",
        "ALTER TABLE matched_spans "
        "ADD COLUMN is_abstract BOOLEAN NOT NULL DEFAULT 0",
    ),
)

_V2_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "idx_submissions_tenant_user_created",
        "CREATE INDEX IF NOT EXISTS idx_submissions_tenant_user_created "
        "ON submissions (tenant_id, user_id, created_at DESC, id DESC)",
    ),
    (
        "idx_matched_spans_report_tokens",
        "CREATE INDEX IF NOT EXISTS idx_matched_spans_report_tokens "
        "ON matched_spans (report_id, doc_token_start, doc_token_end)",
    ),
    (
        "idx_corpus_tenant_cat_sha",
        "CREATE INDEX IF NOT EXISTS idx_corpus_tenant_cat_sha "
        "ON corpus_documents (tenant_id, source_category, content_sha256)",
    ),
    (
        "idx_audit_logs_report_id_desc",
        "CREATE INDEX IF NOT EXISTS idx_audit_logs_report_id_desc "
        "ON report_audit_logs (report_id, id DESC)",
    ),
)

_V3_COLUMNS: tuple[tuple[str, str], ...] = (
    (
        "ai_score_pct",
        "ALTER TABLE similarity_reports ADD COLUMN ai_score_pct INTEGER",
    ),
    (
        "ai_raw_score_pct",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN ai_raw_score_pct INTEGER NOT NULL DEFAULT 0",
    ),
    (
        "ai_status",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN ai_status VARCHAR(32) NOT NULL DEFAULT 'UNAVAILABLE'",
    ),
    (
        "ai_display_label",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN ai_display_label VARCHAR(16) NOT NULL DEFAULT 'N/A'",
    ),
    (
        "ai_provider",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN ai_provider VARCHAR(64) NOT NULL DEFAULT 'verikarya-stylometric-v2'",
    ),
    (
        "ai_analysis_json",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN ai_analysis_json TEXT NOT NULL DEFAULT '{}'",
    ),
    (
        "tca_submission_id",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN tca_submission_id VARCHAR(128)",
    ),
    (
        "tca_status",
        "ALTER TABLE similarity_reports ADD COLUMN tca_status VARCHAR(48)",
    ),
    (
        "tca_last_event_id",
        "ALTER TABLE similarity_reports "
        "ADD COLUMN tca_last_event_id VARCHAR(128)",
    ),
)

_V3_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "idx_reports_tca_submission",
        "CREATE INDEX IF NOT EXISTS idx_reports_tca_submission "
        "ON similarity_reports (tca_submission_id)",
    ),
)

_V4_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "uq_scan_jobs_tenant_idemp",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_scan_jobs_tenant_idemp "
        "ON scan_jobs (tenant_id, idempotency_key) WHERE idempotency_key IS NOT NULL",
    ),
    (
        "idx_scan_jobs_tenant_created",
        "CREATE INDEX IF NOT EXISTS idx_scan_jobs_tenant_created "
        "ON scan_jobs (tenant_id, created_at DESC, id DESC)",
    ),
    (
        "idx_scan_jobs_external",
        "CREATE INDEX IF NOT EXISTS idx_scan_jobs_external "
        "ON scan_jobs (engine_mode, external_scan_id) WHERE external_scan_id IS NOT NULL",
    ),
    (
        "idx_provider_configs_tenant",
        "CREATE INDEX IF NOT EXISTS idx_provider_configs_tenant "
        "ON tenant_provider_configs (tenant_id, provider_code)",
    ),
)

_V5_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "idx_doc_zones_sub_tok",
        "CREATE INDEX IF NOT EXISTS idx_doc_zones_sub_tok "
        "ON document_zones (submission_id, token_start)",
    ),
    (
        "idx_corpus_chunks_tenant",
        "CREATE INDEX IF NOT EXISTS idx_corpus_chunks_tenant "
        "ON corpus_chunks (tenant_id)",
    ),
    (
        "idx_hydration_cache_expires",
        "CREATE INDEX IF NOT EXISTS idx_hydration_cache_expires "
        "ON hydration_cache (expires_at)",
    ),
)

_V6_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "uq_users_external_auth_id",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_external_auth_id "
        "ON users (external_auth_id) WHERE external_auth_id IS NOT NULL",
    ),
    (
        "ix_tpc_owner_user_id",
        "CREATE INDEX IF NOT EXISTS ix_tpc_owner_user_id "
        "ON tenant_provider_configs (owner_user_id)",
    ),
)


async def _ensure_tracker_table(conn: AsyncConnection) -> None:
    if conn.dialect.name == "postgresql":
        await conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version VARCHAR(64) PRIMARY KEY, "
                "description VARCHAR(255) NOT NULL, "
                "applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW())"
            )
        )
        return
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version VARCHAR(64) PRIMARY KEY, "
            "description VARCHAR(255) NOT NULL, "
            "applied_at TEXT NOT NULL)"
        )
    )


async def _table_columns(conn: AsyncConnection, table_name: str) -> set[str]:
    if conn.dialect.name == "sqlite":
        res = await conn.execute(text(f"PRAGMA table_info({table_name})"))
        return {str(row[1]) for row in res.fetchall()}
    res = await conn.execute(
        text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = :tbl"
        ),
        {"tbl": table_name},
    )
    return {str(row[0]) for row in res.fetchall()}


async def get_applied_migrations(conn: AsyncConnection) -> list[str]:
    await _ensure_tracker_table(conn)
    res = await conn.execute(
        text("SELECT version FROM schema_migrations ORDER BY version ASC")
    )
    return [str(row[0]) for row in res.fetchall()]


async def _record_migration(
    conn: AsyncConnection, version: str, description: str
) -> None:
    ts_val: object = (
        datetime.now(UTC)
        if conn.dialect.name == "postgresql"
        else datetime.now(UTC).isoformat()
    )
    await conn.execute(
        text(
            "INSERT INTO schema_migrations (version, description, applied_at) "
            "VALUES (:ver, :desc, :ts)"
        ),
        {
            "ver": version,
            "desc": description,
            "ts": ts_val,
        },
    )


async def _delete_migration_record(
    conn: AsyncConnection, version: str
) -> None:
    await conn.execute(
        text("DELETE FROM schema_migrations WHERE version = :ver"),
        {"ver": version},
    )


async def _apply_v1_up(conn: AsyncConnection) -> None:
    is_pg = conn.dialect.name == "postgresql"
    cols_cache: dict[str, set[str]] = {}
    for table_name, col_name, sqlite_sql in _V1_COLUMNS:
        if table_name not in cols_cache:
            cols_cache[table_name] = await _table_columns(conn, table_name)
        if col_name not in cols_cache[table_name]:
            sql = (
                sqlite_sql.replace("DEFAULT 0", "DEFAULT FALSE")
                if is_pg and "BOOLEAN" in sqlite_sql
                else sqlite_sql
            )
            await conn.execute(text(sql))
            cols_cache[table_name].add(col_name)


async def _apply_v2_up(conn: AsyncConnection) -> None:
    sub_cols = await _table_columns(conn, "submissions")
    if "citation_consistency_json" not in sub_cols:
        await conn.execute(
            text(
                "ALTER TABLE submissions "
                "ADD COLUMN citation_consistency_json TEXT NOT NULL DEFAULT ''"
            )
        )
    for _, create_sql in _V2_INDEXES:
        await conn.execute(text(create_sql))


async def _apply_v2_down(conn: AsyncConnection) -> None:
    # Drop composite indexes BEFORE dropping columns (required by SQLite >=3.35)
    for idx_name, _ in _V2_INDEXES:
        await conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
    sub_cols = await _table_columns(conn, "submissions")
    if "citation_consistency_json" in sub_cols:
        await conn.execute(
            text("ALTER TABLE submissions DROP COLUMN citation_consistency_json")
        )


async def _apply_v3_up(conn: AsyncConnection) -> None:
    rep_cols = await _table_columns(conn, "similarity_reports")
    for col_name, alter_sql in _V3_COLUMNS:
        if col_name not in rep_cols:
            await conn.execute(text(alter_sql))
            rep_cols.add(col_name)
    for _, create_sql in _V3_INDEXES:
        await conn.execute(text(create_sql))


async def _apply_v3_down(conn: AsyncConnection) -> None:
    for idx_name in (
        "idx_reports_tca_submission",
        "ix_similarity_reports_tca_submission_id",
    ):
        await conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
    rep_cols = await _table_columns(conn, "similarity_reports")
    for col_name, _ in reversed(_V3_COLUMNS):
        if col_name in rep_cols:
            await conn.execute(
                text(f"ALTER TABLE similarity_reports DROP COLUMN {col_name}")
            )


async def _apply_v4_up(conn: AsyncConnection) -> None:
    ts_type = "TIMESTAMPTZ" if conn.dialect.name == "postgresql" else "DATETIME"
    bin_type = "BYTEA" if conn.dialect.name == "postgresql" else "BLOB"
    bool_false = "FALSE" if conn.dialect.name == "postgresql" else "0"
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS scan_jobs ("
            "id VARCHAR(36) PRIMARY KEY, "
            "batch_id VARCHAR(36), "
            "tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE, "
            "user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
            "submission_id VARCHAR(36) REFERENCES submissions(id) ON DELETE SET NULL, "
            "report_id VARCHAR(36) REFERENCES similarity_reports(id) ON DELETE SET NULL, "
            "idempotency_key VARCHAR(128), "
            "engine_mode VARCHAR(32) NOT NULL DEFAULT 'verikarya_sovereign_v6', "
            "external_scan_id VARCHAR(128), "
            "status VARCHAR(32) NOT NULL DEFAULT 'QUEUED', "
            "stage_idx INTEGER NOT NULL DEFAULT 0, "
            "progress_pct INTEGER NOT NULL DEFAULT 0, "
            "initial_filters_json TEXT NOT NULL DEFAULT '{}', "
            "error_code VARCHAR(64), "
            "error_detail TEXT, "
            "attempt_count INTEGER NOT NULL DEFAULT 0, "
            f"created_at {ts_type} NOT NULL, "
            f"updated_at {ts_type} NOT NULL, "
            f"completed_at {ts_type})"
        )
    )
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS tenant_provider_configs ("
            "id VARCHAR(36) PRIMARY KEY, "
            "tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE, "
            "provider_code VARCHAR(32) NOT NULL, "
            f"enabled BOOLEAN NOT NULL DEFAULT {bool_false}, "
            "base_url TEXT, "
            f"encrypted_credentials {bin_type} NOT NULL, "
            f"encryption_nonce {bin_type} NOT NULL, "
            "key_version INTEGER NOT NULL DEFAULT 1, "
            "metadata_json TEXT NOT NULL DEFAULT '{}', "
            f"updated_at {ts_type} NOT NULL, "
            "UNIQUE (tenant_id, provider_code))"
        )
    )
    for _, create_sql in _V4_INDEXES:
        await conn.execute(text(create_sql))


async def _apply_v4_down(conn: AsyncConnection) -> None:
    for idx_name, _ in reversed(_V4_INDEXES):
        await conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
    await conn.execute(text("DROP TABLE IF EXISTS tenant_provider_configs"))
    await conn.execute(text("DROP TABLE IF EXISTS scan_jobs"))


async def _apply_v5_up(conn: AsyncConnection) -> None:
    is_pg = conn.dialect.name == "postgresql"
    ts_type = "TIMESTAMPTZ" if is_pg else "DATETIME"
    pk_auto = "BIGSERIAL PRIMARY KEY" if is_pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
    bool_false = "FALSE" if is_pg else "0"
    bool_true = "TRUE" if is_pg else "1"

    rep_cols = await _table_columns(conn, "similarity_reports")
    if "scoring_version" not in rep_cols:
        await conn.execute(
            text(
                "ALTER TABLE similarity_reports "
                "ADD COLUMN scoring_version INTEGER NOT NULL DEFAULT 1"
            )
        )

    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS document_zones ("
            f"id {pk_auto}, "
            "submission_id VARCHAR(36) NOT NULL REFERENCES submissions(id) ON DELETE CASCADE, "
            "tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE, "
            "zone_type VARCHAR(32) NOT NULL, "
            "char_start INTEGER NOT NULL, "
            "char_end INTEGER NOT NULL, "
            "token_start INTEGER NOT NULL, "
            "token_end INTEGER NOT NULL, "
            "language_code VARCHAR(8) NOT NULL DEFAULT 'id', "
            "confidence REAL NOT NULL DEFAULT 1.0)"
        )
    )
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS corpus_chunks ("
            f"id {pk_auto}, "
            "corpus_doc_id VARCHAR(36) NOT NULL REFERENCES corpus_documents(id) ON DELETE CASCADE, "
            "tenant_id VARCHAR(36) REFERENCES tenants(id) ON DELETE CASCADE, "
            "chunk_index INTEGER NOT NULL, "
            "language_code VARCHAR(8) NOT NULL DEFAULT 'id', "
            "license_class VARCHAR(24) NOT NULL DEFAULT 'FAIR_USE_EXCERPT', "
            "chunk_text TEXT, "
            "stemmed_text TEXT NOT NULL DEFAULT '', "
            "winnowing_hashes_json TEXT NOT NULL DEFAULT '[]', "
            f"created_at {ts_type} NOT NULL, "
            "UNIQUE (corpus_doc_id, chunk_index))"
        )
    )
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS oai_repositories ("
            "id VARCHAR(36) PRIMARY KEY, "
            "tenant_id VARCHAR(36) REFERENCES tenants(id) ON DELETE CASCADE, "
            "name VARCHAR(255) NOT NULL, "
            "domain VARCHAR(255) NOT NULL, "
            "oai_base_url TEXT NOT NULL UNIQUE, "
            "software_type VARCHAR(32) NOT NULL DEFAULT 'eprints', "
            f"allow_http_fallback BOOLEAN NOT NULL DEFAULT {bool_false}, "
            f"enabled BOOLEAN NOT NULL DEFAULT {bool_true}, "
            "last_datestamp VARCHAR(32), "
            "last_resumption_token TEXT, "
            "total_indexed_docs INTEGER NOT NULL DEFAULT 0, "
            "last_error TEXT, "
            f"last_synced_at {ts_type}, "
            f"created_at {ts_type} NOT NULL)"
        )
    )
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS hydration_cache ("
            "url_sha256 VARCHAR(64) PRIMARY KEY, "
            "canonical_url TEXT NOT NULL, "
            "domain VARCHAR(255) NOT NULL, "
            "content_type VARCHAR(32) NOT NULL, "
            "extracted_title VARCHAR(500) NOT NULL DEFAULT '', "
            "extracted_text TEXT NOT NULL, "
            "word_count INTEGER NOT NULL DEFAULT 0, "
            "discovered_pdf_url TEXT, "
            f"fetched_at {ts_type} NOT NULL, "
            f"expires_at {ts_type} NOT NULL)"
        )
    )
    for _, create_sql in _V5_INDEXES:
        await conn.execute(text(create_sql))


async def _apply_v5_down(conn: AsyncConnection) -> None:
    for idx_name, _ in reversed(_V5_INDEXES):
        await conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
    for extra_idx in (
        "idx_corpus_chunks_winnowing_gin",
        "idx_corpus_chunks_embedding_hnsw",
        "ix_document_zones_submission_id",
        "ix_document_zones_tenant_id",
        "ix_corpus_chunks_corpus_doc_id",
        "ix_corpus_chunks_tenant_id",
        "ix_oai_repositories_tenant_id",
        "ix_hydration_cache_expires_at",
    ):
        await conn.execute(text(f"DROP INDEX IF EXISTS {extra_idx}"))
    await conn.execute(text("DROP TABLE IF EXISTS hydration_cache"))
    await conn.execute(text("DROP TABLE IF EXISTS oai_repositories"))
    await conn.execute(text("DROP TABLE IF EXISTS corpus_chunks"))
    await conn.execute(text("DROP TABLE IF EXISTS document_zones"))
    rep_cols = await _table_columns(conn, "similarity_reports")
    if "scoring_version" in rep_cols:
        await conn.execute(
            text("ALTER TABLE similarity_reports DROP COLUMN scoring_version")
        )


async def _apply_v6_up(conn: AsyncConnection) -> None:
    user_cols = await _table_columns(conn, "users")
    if "auth_provider" not in user_cols:
        await conn.execute(
            text(
                "ALTER TABLE users "
                "ADD COLUMN auth_provider VARCHAR(32) NOT NULL DEFAULT 'local'"
            )
        )
    if "external_auth_id" not in user_cols:
        await conn.execute(
            text("ALTER TABLE users ADD COLUMN external_auth_id VARCHAR(128)")
        )

    tpc_cols = await _table_columns(conn, "tenant_provider_configs")
    if "owner_user_id" not in tpc_cols:
        fk_clause = (
            " REFERENCES users(id) ON DELETE SET NULL"
            if conn.dialect.name == "postgresql"
            else ""
        )
        await conn.execute(
            text(
                "ALTER TABLE tenant_provider_configs "
                f"ADD COLUMN owner_user_id VARCHAR(36){fk_clause}"
            )
        )

    for _, create_sql in _V6_INDEXES:
        await conn.execute(text(create_sql))

    if conn.dialect.name == "postgresql":
        await conn.execute(text("DROP POLICY IF EXISTS tenant_isolation_users ON users"))
        await conn.execute(
            text("DROP POLICY IF EXISTS tenant_isolation_users_select ON users")
        )
        await conn.execute(
            text("DROP POLICY IF EXISTS tenant_isolation_users_write ON users")
        )
        await conn.execute(
            text(
                "CREATE POLICY tenant_isolation_users_select ON users FOR SELECT USING ("
                "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '') "
                "OR lower(email) = lower(NULLIF(current_setting('app.auth_lookup_email', true), '')) "
                "OR external_auth_id = NULLIF(current_setting('app.auth_lookup_external_id', true), '') "
                "OR current_setting('app.auth_lookup_mode', true) = 'seed')"
            )
        )
        await conn.execute(
            text(
                "CREATE POLICY tenant_isolation_users_write ON users FOR ALL USING ("
                "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '') "
                "OR current_setting('app.auth_lookup_mode', true) = 'seed') "
                "WITH CHECK ("
                "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '') "
                "OR current_setting('app.auth_lookup_mode', true) = 'seed')"
            )
        )


async def _apply_v6_down(conn: AsyncConnection) -> None:
    if conn.dialect.name == "postgresql":
        await conn.execute(
            text("DROP POLICY IF EXISTS tenant_isolation_users_write ON users")
        )
        await conn.execute(
            text("DROP POLICY IF EXISTS tenant_isolation_users_select ON users")
        )
        await conn.execute(text("DROP POLICY IF EXISTS tenant_isolation_users ON users"))
        await conn.execute(
            text(
                "CREATE POLICY tenant_isolation_users ON users USING ("
                "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '') "
                "OR lower(email) = lower(NULLIF(current_setting('app.auth_lookup_email', true), '')) "
                "OR current_setting('app.auth_lookup_mode', true) = 'seed')"
            )
        )

    for idx_name in (
        "ix_tpc_owner_user_id",
        "ix_tenant_provider_configs_owner_user_id",
        "uq_users_external_auth_id",
        "ix_users_external_auth_id",
    ):
        await conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))

    tpc_cols = await _table_columns(conn, "tenant_provider_configs")
    if "owner_user_id" in tpc_cols:
        await conn.execute(
            text("ALTER TABLE tenant_provider_configs DROP COLUMN owner_user_id")
        )

    user_cols = await _table_columns(conn, "users")
    if "external_auth_id" in user_cols:
        await conn.execute(text("ALTER TABLE users DROP COLUMN external_auth_id"))
    if "auth_provider" in user_cols:
        await conn.execute(text("ALTER TABLE users DROP COLUMN auth_provider"))


async def apply_migrations(conn: AsyncConnection) -> list[str]:
    """Idempotently apply all pending schema migrations in strict version order."""
    applied = set(await get_applied_migrations(conn))
    newly_applied: list[str] = []

    if MIGRATION_V1 not in applied:
        await _apply_v1_up(conn)
        await _record_migration(
            conn, MIGRATION_V1, "Report filter extensions & abstract zoning"
        )
        newly_applied.append(MIGRATION_V1)

    if MIGRATION_V2 not in applied:
        await _apply_v2_up(conn)
        await _record_migration(
            conn,
            MIGRATION_V2,
            "Composite performance indexes & citation consistency cache",
        )
        newly_applied.append(MIGRATION_V2)

    if MIGRATION_V3 not in applied:
        await _apply_v3_up(conn)
        await _record_migration(
            conn,
            MIGRATION_V3,
            "AI writing indicator analysis & Turnitin Core API v1 sync tracking",
        )
        newly_applied.append(MIGRATION_V3)

    if MIGRATION_V4 not in applied:
        await _apply_v4_up(conn)
        await _record_migration(
            conn,
            MIGRATION_V4,
            "Durable scan_jobs queue tracking & encrypted tenant provider configs",
        )
        newly_applied.append(MIGRATION_V4)

    if MIGRATION_V5 not in applied:
        await _apply_v5_up(conn)
        await _record_migration(
            conn,
            MIGRATION_V5,
            "Corpus chunks, document zones, OAI repositories, hydration cache & scoring_version",
        )
        newly_applied.append(MIGRATION_V5)

    if MIGRATION_V6 not in applied:
        await _apply_v6_up(conn)
        await _record_migration(
            conn,
            MIGRATION_V6,
            "Better Auth external identity mapping and per-user API key ownership",
        )
        newly_applied.append(MIGRATION_V6)

    return newly_applied


async def rollback_migration(
    conn: AsyncConnection, target_version: str
) -> list[str]:
    """Safely roll back applied migrations down to target_version (inclusive)."""
    if target_version not in _ORDERED_VERSIONS:
        raise ValueError(f"Unknown migration target_version: {target_version}")
    applied = set(await get_applied_migrations(conn))
    rolled_back: list[str] = []
    target_idx = _ORDERED_VERSIONS.index(target_version)

    if target_idx < _ORDERED_VERSIONS.index(MIGRATION_V6) and MIGRATION_V6 in applied:
        await _apply_v6_down(conn)
        await _delete_migration_record(conn, MIGRATION_V6)
        rolled_back.append(MIGRATION_V6)

    if target_idx < _ORDERED_VERSIONS.index(MIGRATION_V5) and MIGRATION_V5 in applied:
        await _apply_v5_down(conn)
        await _delete_migration_record(conn, MIGRATION_V5)
        rolled_back.append(MIGRATION_V5)

    if target_idx < _ORDERED_VERSIONS.index(MIGRATION_V4) and MIGRATION_V4 in applied:
        await _apply_v4_down(conn)
        await _delete_migration_record(conn, MIGRATION_V4)
        rolled_back.append(MIGRATION_V4)

    if target_idx < _ORDERED_VERSIONS.index(MIGRATION_V3) and MIGRATION_V3 in applied:
        await _apply_v3_down(conn)
        await _delete_migration_record(conn, MIGRATION_V3)
        rolled_back.append(MIGRATION_V3)

    if target_idx < _ORDERED_VERSIONS.index(MIGRATION_V2) and MIGRATION_V2 in applied:
        await _apply_v2_down(conn)
        await _delete_migration_record(conn, MIGRATION_V2)
        rolled_back.append(MIGRATION_V2)

    return rolled_back
