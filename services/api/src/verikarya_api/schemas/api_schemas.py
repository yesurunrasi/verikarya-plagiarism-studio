"""Strict Pydantic v2 API Request & Response Contracts (extra='forbid')."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_PATTERN = r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"

DepositPolicy = Literal["NO_REPOSITORY", "INSTITUTION_ONLY"]
CorpusCategory = Literal["INTERNET", "PUBLICATION", "STUDENT_PAPER"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Auth DTOs ---
class RegisterRequest(StrictModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    tenant_slug: str = Field(default="univ-nusantara", min_length=2, max_length=64)


class LoginRequest(StrictModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserProfileResponse(BaseModel):
    user_id: str
    tenant_id: str
    tenant_name: str
    email: str
    full_name: str
    role: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    user: UserProfileResponse


# --- Submission DTOs ---
class TextSubmissionRequest(StrictModel):
    title: str = Field(min_length=3, max_length=300)
    filename: str = Field(default="Naskah_Uji.txt", min_length=3, max_length=200)
    author_name: str = Field(default="", max_length=200)
    faculty: str = Field(default="Fakultas Ilmu Komputer", max_length=200)
    text_content: str = Field(min_length=40, max_length=500_000)
    deposit_policy: DepositPolicy = "NO_REPOSITORY"


class ScanJobAcceptedResponse(BaseModel):
    job_id: str
    status: str = "QUEUED"
    events_url: str


class SubmissionListItem(BaseModel):
    submission_id: str
    report_id: str
    numeric_submission_id: int
    filename: str
    title: str
    author_name: str
    faculty: str
    deposit_policy: str
    word_count: int
    char_count: int
    page_count: int
    similarity_index_pct: int
    ai_display_label: str = "N/A"
    forensic_flag_count: int
    citation_issue_count: int
    created_at: datetime


class PeerCollusionPairDTO(BaseModel):
    submission_a_id: str
    submission_a_title: str
    submission_a_author: str
    submission_b_id: str
    submission_b_title: str
    submission_b_author: str
    shared_fingerprints: int
    similarity_pct: int
    body_overlap_pct: int = 0
    matched_word_count: int = 0
    sample_shared_phrase: str


# --- Corpus Management DTOs ---
class CorpusDocumentCreateRequest(StrictModel):
    title: str = Field(min_length=3, max_length=500)
    domain: str = Field(min_length=3, max_length=255)
    source_category: CorpusCategory = "STUDENT_PAPER"
    source_url: str | None = Field(default=None, max_length=1000)
    full_text: str = Field(min_length=30, max_length=500_000)

    @field_validator("source_url")
    @classmethod
    def _validate_safe_http_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
            raise ValueError("URL sumber mengandung karakter kontrol tidak valid.")
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("https", "http") or not parsed.hostname:
            raise ValueError(
                "URL sumber wajib menggunakan skema https:// atau http:// yang valid."
            )
        return cleaned


class CorpusDocumentDTO(BaseModel):
    corpus_id: str
    title: str
    domain: str
    source_category: str
    source_url: str | None
    word_count: int
    is_global: bool
    source_submission_id: str | None
    created_at: datetime


# --- Report & Filter DTOs ---
class FilterPatchRequest(StrictModel):
    exclude_quotes: bool | None = None
    exclude_bibliography: bool | None = None
    exclude_citations: bool | None = None
    exclude_abstract: bool | None = None
    exclude_small_match_words: int | None = Field(default=None, ge=0, le=100)
    exclude_small_match_pct: int | None = Field(default=None, ge=0, le=100)


class ExcludeSourceRequest(StrictModel):
    reason: str = Field(min_length=8, max_length=500)


class ForensicFlagDTO(BaseModel):
    flag_type: str
    severity: str
    word: str
    char_offset: int
    bad_char: str
    bad_codepoint: str
    expected_char: str
    expected_codepoint: str
    description: str


class ActiveSpanDTO(BaseModel):
    span_id: str
    corpus_id: str
    rank: int
    color_index: int
    source_title: str
    source_domain: str
    source_category: str
    match_layer: str
    match_group: str
    doc_char_start: int
    doc_char_end: int
    word_count: int
    similarity_ratio: float
    matched_text: str
    source_excerpt: str
    is_quote: bool
    is_bibliography: bool
    is_abstract: bool = False


class RankedSourceDTO(BaseModel):
    rank: int
    color_index: int
    corpus_id: str
    title: str
    domain: str
    source_category: str
    source_url: str | None
    match_layer: str
    matched_words: int
    similarity_pct: int
    exact_pct: float
    match_count: int
    sample_excerpt: str
    overlapping_sources: list[str]
    full_matched_words: int = 0
    full_similarity_pct: int = 0
    is_primary: bool = True


class MatchGroupDTO(BaseModel):
    group_id: str
    matched_words: int
    similarity_pct: int
    block_count: int


class AuditLogDTO(BaseModel):
    id: int
    actor_name: str
    action_type: str
    source_id: str
    source_title: str
    reason: str
    score_before: int
    score_after: int
    created_at: datetime


class CitationAuditDTO(BaseModel):
    id: int
    raw_reference: str
    doi: str
    status: str
    status_label: str
    evidence: str


class CitationConsistencyDTO(BaseModel):
    in_text_citations_found: int
    bibliography_entries_found: int
    missing_in_bibliography: list[str]
    uncited_in_body: list[str]


class SectionParagraphDTO(BaseModel):
    id: str
    char_start: int
    char_end: int
    text: str


class DocumentSectionDTO(BaseModel):
    id: str
    title: str
    char_start: int
    char_end: int
    paragraphs: list[SectionParagraphDTO]


class ReportFiltersDTO(BaseModel):
    exclude_quotes: bool
    exclude_bibliography: bool
    exclude_citations: bool
    exclude_abstract: bool = False
    exclude_small_match_words: int
    exclude_small_match_pct: int = 0


class AiSpanDTO(BaseModel):
    span_id: str
    char_start: int
    char_end: int
    word_count: int
    probability: float
    label: str
    excerpt: str


class AiWritingSummaryDTO(BaseModel):
    ai_score_pct: int | None
    raw_ai_score_pct: int
    status: str
    display_label: str
    qualifying_word_count: int
    ai_word_count: int
    detected_language: str
    provider: str
    calibration_note: str
    spans: list[AiSpanDTO] = Field(default_factory=list)


class TcaSyncResponse(BaseModel):
    report_id: str
    tca_submission_id: str
    tca_status: str
    overall_match_percentage: int | None = None
    detail: str


class TcaViewerUrlResponse(BaseModel):
    report_id: str
    tca_submission_id: str
    viewer_url: str


class FullReportResponse(BaseModel):
    report_id: str
    submission_id: str
    numeric_submission_id: int
    receipt_code: str
    title: str
    author_name: str
    faculty: str
    original_filename: str
    file_size_bytes: int
    sha256_hash: str
    deposit_policy: str
    word_count: int
    char_count: int
    page_count: int
    created_at: datetime
    similarity_index_pct: int
    internet_sources_pct: int
    publications_pct: int
    student_papers_pct: int
    matched_words: int
    top_source_largest_matched_words: int = 0
    tenant_threshold_pct: float = 20.0
    max_exclude_small_match_words: int = 40
    filters: ReportFiltersDTO
    excluded_source_ids: list[str]
    excluded_span_ids: list[str] = Field(default_factory=list)
    degraded_warnings: list[str]
    forensic_flags: list[ForensicFlagDTO]
    sections: list[DocumentSectionDTO]
    active_spans: list[ActiveSpanDTO]
    ranked_sources: list[RankedSourceDTO]
    all_sources: list[RankedSourceDTO] = Field(default_factory=list)
    match_groups: dict[str, MatchGroupDTO]
    audit_logs: list[AuditLogDTO]
    citations: list[CitationAuditDTO]
    citation_consistency: CitationConsistencyDTO
    ai_detection: AiWritingSummaryDTO | None = None
    scoring_version: int = 2
    tca_submission_id: str | None = None
    tca_status: str | None = None


class TcaTopMatchDTO(BaseModel):
    source_id: str
    name: str
    domain: str
    source_type: str
    matched_word_count_total: int
    percentage: int
    url: str | None


class TcaSimilarityReportResponse(BaseModel):
    submission_id: str
    status: str
    overall_match_percentage: int
    internet_match_percentage: int
    publication_match_percentage: int
    submitted_works_match_percentage: int
    top_source_largest_matched_word_count: int
    time_generated: datetime
    top_matches: list[TcaTopMatchDTO]


class PublicVerifyResponse(BaseModel):
    valid: bool
    receipt_code: str
    numeric_submission_id: int
    title: str
    author_name: str
    faculty: str
    original_filename: str
    word_count: int
    char_count: int
    similarity_index_pct: int
    unfiltered_similarity_pct: int
    excluded_source_count: int
    excluded_span_count: int = 0
    exclude_quotes: bool
    exclude_bibliography: bool
    exclude_citations: bool = False
    exclude_abstract: bool = False
    exclude_small_match_words: int
    exclude_small_match_pct: int = 0
    internet_sources_pct: int
    publications_pct: int
    student_papers_pct: int
    ai_display_label: str = "N/A"
    deposit_policy: str
    sha256_hash: str
    submitted_at: datetime
