"""1:1 Official Turnitin 2026 AI Writing Detection Report PDF Generator."""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from xml.sax.saxutils import escape as xml_escape

from ai_detector.models import AiDetectionResult
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .common import (
    INTEGRITY_PAGE_SIZE,
    create_integrity_canvas_class,
    format_turnitin_gmt7_date,
    format_turnitin_oid,
    human_size,
    make_qr_flowable,
)
from .integrity_overview import build_integrity_styles
from .manuscript_renderer import (
    _build_page_overlay_pdf,
    _localize_spans_to_pdf_pages,
    find_pdf_highlight_boxes,
    safe_pdf_text,
)

logger = logging.getLogger(__name__)
TURNITIN_AI_BLUE_HEX = "#0066CC"
TURNITIN_AI_HIGHLIGHT_HEX = "#BFE3FB"


@dataclass(frozen=True)
class TurnitinAiReportPdfInput:
    """Complete input bundle for rendering a 1:1 Turnitin AI Writing Report PDF."""

    numeric_submission_id: int
    receipt_code: str
    title: str
    author_name: str
    faculty: str
    original_filename: str
    file_size_bytes: int
    word_count: int
    char_count: int
    sha256_hash: str
    submitted_at: datetime
    raw_text: str
    ai_result: AiDetectionResult
    verify_url: str
    page_count: int = 1
    downloaded_at: datetime | None = None
    original_pdf_bytes: bytes | None = None


def _build_ai_front_matter(
    data: TurnitinAiReportPdfInput,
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
        title=f"{data.title} - AI Writing Report",
        author="VeriKarya Academic Integrity Studio",
    )
    st = build_integrity_styles()
    dl_dt = data.downloaded_at or datetime.now(UTC)
    sub_date = format_turnitin_gmt7_date(data.submitted_at)
    dl_date = format_turnitin_gmt7_date(dl_dt)
    inst_label = (data.faculty or "VERIKARYA ACADEMIC INTEGRITY").strip()
    rule = colors.HexColor("#CDCDCD")
    ai = data.ai_result

    # Page 1: Official Cover Page
    story: list[object] = [
        Spacer(1, 136),
        Paragraph(xml_escape(inst_label), st["inst_title"]),
        Paragraph(xml_escape(data.title), st["sub_title"]),
        Paragraph(
            f"Author: {xml_escape(data.author_name)} · AI Writing Detection Report",
            st["folder_meta"],
        ),
        HRFlowable(width="100%", thickness=0.6, color=rule, spaceAfter=12),
        Paragraph("Document Details", st["sec_head"]),
    ]

    left_details: list[object] = [
        Paragraph("Submission ID", st["detail_label"]),
        Paragraph(xml_escape(oid_str), st["detail_val"]),
        Paragraph("Submission Date", st["detail_label"]),
        Paragraph(xml_escape(sub_date), st["detail_val"]),
        Paragraph("Download Date", st["detail_label"]),
        Paragraph(xml_escape(dl_date), st["detail_val"]),
        Paragraph("File Name", st["detail_label"]),
        Paragraph(xml_escape(data.original_filename), st["detail_val"]),
        Paragraph("File Size", st["detail_label"]),
        Paragraph(xml_escape(human_size(data.file_size_bytes)), st["detail_val"]),
    ]
    stat_card = Table(
        [
            [Paragraph(f"{max(1, data.page_count):,} Pages", st["stat_val"])],
            [Paragraph(f"{data.word_count:,} Words", st["stat_val"])],
            [Paragraph(f"{data.char_count:,} Characters", st["stat_val"])],
        ],
        colWidths=[168],
    )
    stat_card.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8F8F8")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E4E4E4")),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    grid = Table([[left_details, stat_card]], colWidths=[355, 185])
    grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(grid)
    story.append(Spacer(1, 22))

    qr_img = make_qr_flowable(data.verify_url, size_mm=19.0)
    proof_para = Paragraph(
        "<b>VeriKarya Cryptographic Integrity Proof</b><br/>"
        f"Receipt Code: <font face='Courier'>{xml_escape(data.receipt_code)}"
        f"</font> · SHA-256: <font face='Courier'>"
        f"{xml_escape(data.sha256_hash[:32])}...</font><br/>"
        f"Verify online: {xml_escape(data.verify_url)}",
        st["small_muted"],
    )
    proof_tbl = Table([[qr_img, proof_para]], colWidths=[64, 476])
    proof_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEABOVE", (0, 0), (-1, -1), 0.5, rule),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(proof_tbl)
    story.append(PageBreak())

    # Page 2: AI Writing Overview (Official Turnitin 2026 Spec)
    if ai.status == "UNAVAILABLE":
        headline = "AI writing detection unavailable"
    else:
        headline = f"{ai.display_label} detected as AI"

    story.append(
        Paragraph(
            f"<font color='{TURNITIN_AI_BLUE_HEX}'>{xml_escape(headline)}</font>",
            st["hero_sim"],
        )
    )
    story.append(
        Paragraph(
            "The percentage indicates the combined amount of likely AI-generated "
            "text as well as likely AI-generated text that was also likely "
            "AI-paraphrased (unified blue highlight per Turnitin 2026 standard).",
            st["sub_copy"],
        )
    )

    caution_box = Table(
        [
            [
                Paragraph(
                    "<b>Caution: Review required.</b><br/>"
                    f"{xml_escape(ai.caveat_note)}",
                    st["callout"],
                )
            ]
        ],
        colWidths=[540],
    )
    caution_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#D1E9FA")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(caution_box)
    story.append(Spacer(1, 14))
    story.append(Paragraph("Detection Breakdown & Provenance", st["sec_head"]))

    breakdown_rows = [
        [
            Paragraph("<b>AI-generated prose</b>", st["metric_row"]),
            Paragraph(
                (
                    f"{ai.ai_generated_pct}%"
                    if ai.status == "DETECTED"
                    else ai.display_label
                ),
                st["metric_row"],
            ),
        ],
        [
            Paragraph("<b>AI-generated &amp; AI-paraphrased</b>", st["metric_row"]),
            Paragraph(
                f"{ai.ai_paraphrased_pct}%" if ai.status == "DETECTED" else "0%",
                st["metric_row"],
            ),
        ],
        [
            Paragraph("<b>Qualifying long-form prose</b>", st["metric_row"]),
            Paragraph(
                f"{ai.qualifying_word_count:,} / {ai.total_word_count:,} words "
                f"(Language: {xml_escape(ai.language.upper())})",
                st["metric_row"],
            ),
        ],
        [
            Paragraph("<b>Detection Engine / Provider</b>", st["metric_row"]),
            Paragraph(
                f"{xml_escape(ai.provider)} "
                + (
                    "(Heuristik Non-Neural)"
                    if ai.provider.startswith("verikarya-stylometric")
                    else "(Detektor Neural)"
                ),
                st["metric_row"],
            ),
        ],
    ]
    bd_tbl = Table(breakdown_rows, colWidths=[210, 330], hAlign="LEFT")
    bd_tbl.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#E4E4E4")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(bd_tbl)
    story.append(Spacer(1, 14))
    story.append(Paragraph("Frequently Asked Questions", st["sec_head"]))
    story.append(
        Paragraph(
            "<b>Why does an asterisk (*%) appear for scores 1%–19%?</b><br/>"
            "Turnitin's false-positive testing shows lower reliability below 20%. "
            "Accordingly, VeriKarya masks 1%–19% as '*%' and suppresses all "
            "highlights to prevent unfair student accusations.<br/><br/>"
            "<b>What qualifies as long-form prose?</b><br/>"
            "Continuous prose sentences in paragraphs (300–30,000 words), excluding "
            "bibliographies, tables, headers, and short bullet fragments.",
            st["small_muted"],
        )
    )

    def _front_sec(page_num: int) -> str:
        return "Cover Page" if page_num == 1 else "AI Writing Overview"

    doc.build(
        story,
        canvasmaker=create_integrity_canvas_class(
            oid_str,
            _front_sec,
            total_pages_override=total_pages_override,
        ),
    )
    return buf.getvalue()


def _render_ai_mode_a_paragraphs(
    raw_text: str,
    ai_result: AiDetectionResult,
    st: dict[str, object],
) -> list[object]:
    spans = (
        sorted(ai_result.highlighted_spans, key=lambda s: s.char_start)
        if ai_result.status == "DETECTED"
        else []
    )
    story: list[object] = []
    cursor = 0
    for block in raw_text.split("\n"):
        pos = raw_text.find(block, cursor)
        if pos < 0:
            pos = cursor
        cursor = pos + len(block) + 1
        stripped = block.strip()
        if not stripped:
            continue
        lead_ws = len(block) - len(block.lstrip())
        p_start = pos + lead_ws
        p_end = p_start + len(stripped)

        is_hit = any(
            sp.char_start < p_end and sp.char_end > p_start for sp in spans
        )
        escaped = safe_pdf_text(stripped, flagged_offsets=frozenset())
        if is_hit:
            escaped = (
                f'<font backColor="{TURNITIN_AI_HIGHLIGHT_HEX}" '
                f'color="#0A2B4E">{escaped}</font>'
            )
        story.append(Paragraph(escaped, st["body"]))
    return story


def generate_turnitin_ai_report_pdf(data: TurnitinAiReportPdfInput) -> bytes:
    """Generate 1:1 Turnitin 2026 AI Writing Detection Report PDF (Mode B / A)."""
    oid_str = format_turnitin_oid(data.numeric_submission_id)

    # Mode B: Native PDF Direct Unified Blue Overlay
    if data.original_pdf_bytes and data.original_pdf_bytes.startswith(b"%PDF-"):
        try:
            orig_reader = PdfReader(io.BytesIO(data.original_pdf_bytes))
            if not orig_reader.is_encrypted and len(orig_reader.pages) > 0:
                probe = _build_ai_front_matter(data, oid_str)
                front_count = len(PdfReader(io.BytesIO(probe)).pages)
                total_pages = front_count + len(orig_reader.pages)
                front_pdf = _build_ai_front_matter(
                    data, oid_str, total_pages_override=total_pages
                )
                front_reader = PdfReader(io.BytesIO(front_pdf))

                boxes_by_page: dict[
                    int, list[tuple[float, float, float, float, int]]
                ] = {}
                if (
                    data.ai_result.status == "DETECTED"
                    and data.ai_result.highlighted_spans
                ):
                    entries = [
                        (sp.text_excerpt, 2)
                        for sp in data.ai_result.highlighted_spans
                        if len(sp.text_excerpt.split()) >= 4
                    ]
                    localized = _localize_spans_to_pdf_pages(
                        data.original_pdf_bytes, entries
                    )
                    boxes_by_page = find_pdf_highlight_boxes(
                        data.original_pdf_bytes,
                        [],
                        page_localized_targets=localized,
                    )

                writer = PdfWriter()
                for page in front_reader.pages:
                    writer.add_page(page)
                for idx, orig_page in enumerate(orig_reader.pages):
                    overlay_bytes = _build_page_overlay_pdf(
                        page_w=float(orig_page.mediabox.width),
                        page_h=float(orig_page.mediabox.height),
                        page_num=front_count + idx + 1,
                        total_pages=total_pages,
                        oid_str=oid_str,
                        highlight_boxes=boxes_by_page.get(idx, []),
                        section_label="AI Writing Submission",
                        override_fill_hex=TURNITIN_AI_HIGHLIGHT_HEX,
                        draw_rank_pills=False,
                    )
                    ov_page = PdfReader(io.BytesIO(overlay_bytes)).pages[0]
                    added = writer.add_page(orig_page)
                    added.merge_page(ov_page)
                out_buf = io.BytesIO()
                writer.write(out_buf)
                return out_buf.getvalue()
        except Exception as exc:
            logger.debug("AI PDF Mode B overlay fell back to Mode A: %s", exc)

    # Mode A: Front Matter + Unified Blue Highlighted Manuscript
    probe = _build_ai_front_matter(data, oid_str)
    front_pages = len(PdfReader(io.BytesIO(probe)).pages)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=INTEGRITY_PAGE_SIZE,
        leftMargin=36,
        rightMargin=36,
        topMargin=52,
        bottomMargin=48,
        title=f"{data.title} - AI Writing Report",
        author="VeriKarya Academic Integrity Studio",
    )
    st = build_integrity_styles()
    story = _render_ai_mode_a_paragraphs(data.raw_text, data.ai_result, st)

    # Build Mode A body separately then merge cleanly with stamped front matter
    def _body_sec(page_num: int) -> str:
        return "AI Writing Submission"

    doc.build(
        story or [Paragraph("(Empty submission)", st["body"])],
        canvasmaker=create_integrity_canvas_class(oid_str, _body_sec),
    )
    body_reader = PdfReader(io.BytesIO(buf.getvalue()))
    total_pages = front_pages + len(body_reader.pages)

    stamped_front = _build_ai_front_matter(
        data, oid_str, total_pages_override=total_pages
    )
    front_reader = PdfReader(io.BytesIO(stamped_front))

    # Re-stamp body pages with true combined total page numbers
    body_buf = io.BytesIO()
    body_doc = SimpleDocTemplate(
        body_buf,
        pagesize=INTEGRITY_PAGE_SIZE,
        leftMargin=36,
        rightMargin=36,
        topMargin=52,
        bottomMargin=48,
        title=f"{data.title} - AI Writing Report",
        author="VeriKarya Academic Integrity Studio",
    )
    story2 = _render_ai_mode_a_paragraphs(data.raw_text, data.ai_result, st)

    body_doc.build(
        story2 or [Paragraph("(Empty submission)", st["body"])],
        canvasmaker=create_integrity_canvas_class(
            oid_str,
            lambda _n: "AI Writing Submission",
            total_pages_override=total_pages,
            page_number_offset=front_pages,
        ),
    )
    stamped_body = PdfReader(io.BytesIO(body_buf.getvalue()))

    writer = PdfWriter()
    for page in front_reader.pages:
        writer.add_page(page)
    for page in stamped_body.pages:
        writer.add_page(page)
    merged_buf = io.BytesIO()
    writer.write(merged_buf)
    return merged_buf.getvalue()
