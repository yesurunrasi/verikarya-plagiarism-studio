"""VeriKarya Citation Hallucination & Consistency Auditor package."""

from .consistency import CitationConsistencyReport, audit_citation_consistency
from .extractor import (
    MAX_EXTRACTED_CITATIONS,
    ExtractedCitation,
    extract_citations_from_text,
)
from .verifier import (
    ALLOWED_CITATION_HOSTS,
    CitationAuditResult,
    CitationStatus,
    verify_citations,
)

__all__ = [
    "ALLOWED_CITATION_HOSTS",
    "CitationAuditResult",
    "CitationConsistencyReport",
    "CitationStatus",
    "ExtractedCitation",
    "MAX_EXTRACTED_CITATIONS",
    "audit_citation_consistency",
    "extract_citations_from_text",
    "verify_citations",
]
