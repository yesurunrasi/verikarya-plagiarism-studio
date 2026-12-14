"""SQLAlchemy 2.0 ORM schema aligned 1:1 with Engineering Plan v3.0 & OpenSpec."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    default_similarity_threshold: Mapped[float] = mapped_column(
        Float, default=20.0
    )
    max_exclude_small_match_words: Mapped[int] = mapped_column(
        Integer, default=40
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(
        String(32), default="student"
    )  # student | instructor | admin | owner
    auth_provider: Mapped[str] = mapped_column(
        String(32), default="local"
    )  # local | better_auth
    external_auth_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True, default=None
    )
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    numeric_submission_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, index=True
    )
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(500))
    author_name: Mapped[str] = mapped_column(String(255))
    faculty: Mapped[str] = mapped_column(String(255), default="")
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(120))
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True)
    storage_object_key: Mapped[str] = mapped_column(String(255))
    deposit_policy: Mapped[str] = mapped_column(
        String(32), default="NO_REPOSITORY"
    )
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED")
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int] = mapped_column(Integer, default=1)
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    forensic_flags_json: Mapped[str] = mapped_column(Text, default="[]")
    sections_json: Mapped[str] = mapped_column(Text, default="[]")
    citation_consistency_json: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    report: Mapped[SimilarityReport | None] = relationship(
        back_populates="submission", cascade="all, delete-orphan", uselist=False
    )
    citations: Mapped[list[CitationAuditRow]] = relationship(
        back_populates="submission", cascade="all, delete-orphan"
    )
    zones: Mapped[list[DocumentZoneRow]] = relationship(
        back_populates="submission", cascade="all, delete-orphan"
    )


class CorpusDocument(Base):
    __tablename__ = "corpus_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    source_submission_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("submissions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    source_category: Mapped[str] = mapped_column(
        String(32)
    )  # INTERNET | PUBLICATION | STUDENT_PAPER
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    title: Mapped[str] = mapped_column(String(500))
    domain: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), index=True)
    full_text: Mapped[str] = mapped_column(Text)
    winnowing_hashes_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    chunks: Mapped[list[CorpusChunkRow]] = relationship(
        back_populates="corpus_doc", cascade="all, delete-orphan"
    )


class SimilarityReport(Base):
    __tablename__ = "similarity_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    submission_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("submissions.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    receipt_code: Mapped[str] = mapped_column(
        String(64), unique=True, index=True
    )
    scoring_version: Mapped[int] = mapped_column(Integer, default=1)
    similarity_index_pct: Mapped[int] = mapped_column(Integer, default=0)
    internet_sources_pct: Mapped[int] = mapped_column(Integer, default=0)
    publications_pct: Mapped[int] = mapped_column(Integer, default=0)
    student_papers_pct: Mapped[int] = mapped_column(Integer, default=0)
    exclude_quotes: Mapped[bool] = mapped_column(Boolean, default=False)
    exclude_bibliography: Mapped[bool] = mapped_column(Boolean, default=False)
    exclude_citations: Mapped[bool] = mapped_column(Boolean, default=False)
    exclude_abstract: Mapped[bool] = mapped_column(Boolean, default=False)
    exclude_small_match_words: Mapped[int] = mapped_column(Integer, default=0)
    exclude_small_match_pct: Mapped[int] = mapped_column(Integer, default=0)
    excluded_source_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    excluded_span_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    degraded_warnings_json: Mapped[str] = mapped_column(Text, default="[]")
    ai_score_pct: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )
    ai_raw_score_pct: Mapped[int] = mapped_column(Integer, default=0)
    ai_status: Mapped[str] = mapped_column(String(32), default="UNAVAILABLE")
    ai_display_label: Mapped[str] = mapped_column(String(16), default="N/A")
    ai_provider: Mapped[str] = mapped_column(
        String(64), default="verikarya-stylometric-v2"
    )
    ai_analysis_json: Mapped[str] = mapped_column(Text, default="{}")
    tca_submission_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True, default=None
    )
    tca_status: Mapped[str | None] = mapped_column(
        String(48), nullable=True, default=None
    )
    tca_last_event_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, default=None
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    submission: Mapped[Submission] = relationship(back_populates="report")
    spans: Mapped[list[MatchedSpanRow]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[list[ReportAuditLog]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )


class MatchedSpanRow(Base):
    __tablename__ = "matched_spans"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    report_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("similarity_reports.id", ondelete="CASCADE"),
        index=True,
    )
    span_id: Mapped[str] = mapped_column(String(64))
    corpus_id: Mapped[str] = mapped_column(String(64), index=True)
    source_title: Mapped[str] = mapped_column(String(500))
    source_domain: Mapped[str] = mapped_column(String(255))
    source_category: Mapped[str] = mapped_column(String(32))
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    match_layer: Mapped[str] = mapped_column(String(32))
    match_group: Mapped[str] = mapped_column(String(32))
    doc_char_start: Mapped[int] = mapped_column(Integer)
    doc_char_end: Mapped[int] = mapped_column(Integer)
    doc_token_start: Mapped[int] = mapped_column(Integer)
    doc_token_end: Mapped[int] = mapped_column(Integer)
    word_count: Mapped[int] = mapped_column(Integer)
    similarity_ratio: Mapped[float] = mapped_column(Float)
    matched_text: Mapped[str] = mapped_column(Text)
    source_excerpt: Mapped[str] = mapped_column(Text)
    is_quote: Mapped[bool] = mapped_column(Boolean, default=False)
    is_bibliography: Mapped[bool] = mapped_column(Boolean, default=False)
    is_short_ref: Mapped[bool] = mapped_column(Boolean, default=False)
    is_abstract: Mapped[bool] = mapped_column(Boolean, default=False)

    report: Mapped[SimilarityReport] = relationship(back_populates="spans")


class CitationAuditRow(Base):
    __tablename__ = "citation_audits"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    submission_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("submissions.id", ondelete="CASCADE"),
        index=True,
    )
    raw_reference: Mapped[str] = mapped_column(Text)
    doi: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32))
    status_label: Mapped[str] = mapped_column(String(80))
    evidence: Mapped[str] = mapped_column(Text)

    submission: Mapped[Submission] = relationship(back_populates="citations")


class ReportAuditLog(Base):
    __tablename__ = "report_audit_logs"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    report_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("similarity_reports.id", ondelete="CASCADE"),
        index=True,
    )
    actor_user_id: Mapped[str] = mapped_column(String(36))
    actor_name: Mapped[str] = mapped_column(String(200))
    action_type: Mapped[str] = mapped_column(String(48))
    source_id: Mapped[str] = mapped_column(String(64))
    source_title: Mapped[str] = mapped_column(String(500))
    reason: Mapped[str] = mapped_column(Text)
    score_before: Mapped[int] = mapped_column(Integer)
    score_after: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    report: Mapped[SimilarityReport] = relationship(back_populates="audit_logs")


class ScanJob(Base):
    """Durable async scan/rescan job record supporting idempotency & multi-engine dispatch."""

    __tablename__ = "scan_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    submission_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("submissions.id", ondelete="SET NULL"), nullable=True
    )
    report_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("similarity_reports.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True
    )
    engine_mode: Mapped[str] = mapped_column(
        String(32), default="verikarya_sovereign_v6"
    )
    external_scan_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="QUEUED")
    stage_idx: Mapped[int] = mapped_column(Integer, default=0)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    initial_filters_json: Mapped[str] = mapped_column(Text, default="{}")
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class TenantProviderConfig(Base):
    """Per-tenant AES-256-GCM encrypted external plagiarism/AI/web provider credentials."""

    __tablename__ = "tenant_provider_configs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "provider_code", name="uq_tenant_provider_code"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True,
        index=True,
        default=None,
    )
    provider_code: Mapped[str] = mapped_column(String(32))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    encrypted_credentials: Mapped[bytes] = mapped_column(LargeBinary)
    encryption_nonce: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(Integer, default=1)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class DocumentZoneRow(Base):
    """Persisted structural document zones for exact T_eligible denominator recalculation."""

    __tablename__ = "document_zones"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    submission_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("submissions.id", ondelete="CASCADE"), index=True
    )
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    zone_type: Mapped[str] = mapped_column(String(32))
    char_start: Mapped[int] = mapped_column(Integer)
    char_end: Mapped[int] = mapped_column(Integer)
    token_start: Mapped[int] = mapped_column(Integer)
    token_end: Mapped[int] = mapped_column(Integer)
    language_code: Mapped[str] = mapped_column(String(8), default="id")
    confidence: Mapped[float] = mapped_column(Float, default=1.0)

    submission: Mapped[Submission] = relationship(back_populates="zones")


class CorpusChunkRow(Base):
    """250-word overlapping corpus chunks with Winnowing hashes & UU Hak Cipta license classes."""

    __tablename__ = "corpus_chunks"
    __table_args__ = (
        UniqueConstraint("corpus_doc_id", "chunk_index", name="uq_corpus_chunk_idx"),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    corpus_doc_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("corpus_documents.id", ondelete="CASCADE"), index=True
    )
    tenant_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    language_code: Mapped[str] = mapped_column(String(8), default="id")
    license_class: Mapped[str] = mapped_column(String(24), default="FAIR_USE_EXCERPT")
    chunk_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    stemmed_text: Mapped[str] = mapped_column(Text, default="")
    winnowing_hashes_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    corpus_doc: Mapped[CorpusDocument] = relationship(back_populates="chunks")


class OaiRepositoryRow(Base):
    """Registered Indonesian/institutional OAI-PMH 2.0 repository harvesting target."""

    __tablename__ = "oai_repositories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255))
    domain: Mapped[str] = mapped_column(String(255))
    oai_base_url: Mapped[str] = mapped_column(Text, unique=True)
    software_type: Mapped[str] = mapped_column(String(32), default="eprints")
    allow_http_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_datestamp: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_resumption_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_indexed_docs: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class HydrationCacheRow(Base):
    """Persistent L2 cache for hydrated open-access PDFs & web HTML prose."""

    __tablename__ = "hydration_cache"

    url_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    canonical_url: Mapped[str] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(32))
    extracted_title: Mapped[str] = mapped_column(String(500), default="")
    extracted_text: Mapped[str] = mapped_column(Text)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    discovered_pdf_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
