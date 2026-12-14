"""1:1 2025/2026 Turnitin Web Integrity Report PDF Orchestrator."""

from __future__ import annotations

import io
import logging

from pypdf import PdfReader
from reportlab.platypus import PageBreak, SimpleDocTemplate

from .common import (
    INTEGRITY_PAGE_SIZE,
    TurnitinReportPdfInput,
    create_integrity_canvas_class,
    format_turnitin_oid,
)
from .integrity_overview import (
    build_cover_page_story,
    build_integrity_overview_story,
    build_integrity_styles,
)
from .manuscript_renderer import (
    build_annotated_manuscript_story,
    try_overlay_original_pdf,
)

logger = logging.getLogger(__name__)


def _build_front_matter_pdf(
    data: TurnitinReportPdfInput,
    oid_str: str,
    total_pages_override: int | None = None,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=INTEGRITY_PAGE_SIZE,
        leftMargin=36,
        rightMargin=36,
        topMargin=52,
        bottomMargin=48,
        title=f"{data.title} - Integrity Report",
        author="VeriKarya Academic Integrity Studio",
    )
    st = build_integrity_styles()
    story: list[object] = []
    story.extend(build_cover_page_story(data, st))
    story.extend(build_integrity_overview_story(data, st))

    def _front_section(page_num: int) -> str:
        return "Cover Page" if page_num == 1 else "Integrity Overview"

    doc.build(
        story,
        canvasmaker=create_integrity_canvas_class(
            oid_str,
            _front_section,
            total_pages_override=total_pages_override,
        ),
    )
    return buf.getvalue()


def _count_front_matter_pages(data: TurnitinReportPdfInput, oid_str: str) -> int:
    probe_bytes = _build_front_matter_pdf(data, oid_str)
    return len(PdfReader(io.BytesIO(probe_bytes)).pages)


def generate_turnitin_report_pdf(data: TurnitinReportPdfInput) -> bytes:
    """Generate 1:1 Turnitin Integrity PDF (Front-Matter Overview + Submission)."""
    oid_str = format_turnitin_oid(data.numeric_submission_id)

    # Mode B: Native PDF Direct Overlay when an unencrypted source PDF is supplied
    if data.original_pdf_bytes and data.original_pdf_bytes.startswith(b"%PDF-"):
        try:
            orig_reader = PdfReader(io.BytesIO(data.original_pdf_bytes))
            if not orig_reader.is_encrypted and len(orig_reader.pages) > 0:
                front_pages = _count_front_matter_pages(data, oid_str)
                total_combined = front_pages + len(orig_reader.pages)
                stamped_front = _build_front_matter_pdf(
                    data, oid_str, total_pages_override=total_combined
                )
                merged = try_overlay_original_pdf(
                    stamped_front, data.original_pdf_bytes, data
                )
                if merged is not None:
                    return merged
        except Exception as exc:
            logger.debug("Native PDF overlay fell back to Mode A: %s", exc)

    # Mode A: Formatted ReportLab Front-Matter + Highlighted Manuscript & Tables
    front_pages = _count_front_matter_pages(data, oid_str)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=INTEGRITY_PAGE_SIZE,
        leftMargin=36,
        rightMargin=36,
        topMargin=52,
        bottomMargin=48,
        title=f"{data.title} - Integrity Report",
        author="VeriKarya Academic Integrity Studio",
    )
    st = build_integrity_styles()
    story: list[object] = []
    story.extend(build_cover_page_story(data, st))
    story.extend(build_integrity_overview_story(data, st))
    story.append(PageBreak())
    story.extend(build_annotated_manuscript_story(data, st))

    def _section_label(page_num: int) -> str:
        if page_num == 1:
            return "Cover Page"
        if page_num <= front_pages:
            return "Integrity Overview"
        return "Integrity Submission"

    doc.build(
        story,
        canvasmaker=create_integrity_canvas_class(oid_str, _section_label),
    )
    return buf.getvalue()
