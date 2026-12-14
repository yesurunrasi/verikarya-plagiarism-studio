"""Front-matter builder matching official 2025/2026 Turnitin Integrity Report."""

from __future__ import annotations

from datetime import UTC, datetime
from xml.sax.saxutils import escape as xml_escape

from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    PageBreak,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from similarity_core.models import TurnitinMetrics

from .common import (
    TurnitinReportPdfInput,
    format_turnitin_gmt7_date,
    format_turnitin_oid,
    human_size,
    make_qr_flowable,
)
from .palette import SourceColorSpec, color_for_rank, integrity_category_label


class _RankAndCategoryPill(Flowable):
    """Turnitin 2026 rounded rank pill + soft-tinted category chip."""

    def __init__(self, rank: int, category_label: str, spec: SourceColorSpec) -> None:
        super().__init__()
        self._rank = str(rank)
        self._cat = category_label
        self._spec = spec
        self.width = 165.0
        self.height = 15.0

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        pill_w = 24.0 if len(self._rank) < 3 else 28.0
        pill_h = 13.5
        c.setFillColor(colors.HexColor(self._spec.badge_hex))
        c.roundRect(0.0, 1.0, pill_w, pill_h, 6.5, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 7.2)
        c.drawCentredString(pill_w / 2.0, 5.2, self._rank)

        chip_x = pill_w + 6.0
        chip_w = max(58.0, len(self._cat) * 4.9 + 18.0)
        c.setFillColor(colors.HexColor(self._spec.highlight_bg_hex))
        c.roundRect(chip_x, 1.0, chip_w, pill_h, 6.5, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#191919"))
        c.setFont("Helvetica-Bold", 7.0)
        c.drawCentredString(chip_x + chip_w / 2.0, 5.2, self._cat)
        c.restoreState()


def _make_source_icon(kind: str) -> Drawing:
    """Compact vector icon (globe / book / person) matching Turnitin Top Sources."""
    d = Drawing(11, 11)
    stroke = colors.HexColor("#4B5563")
    if kind == "internet":
        d.add(Circle(5.5, 5.5, 4.3, fillColor=None, strokeColor=stroke, strokeWidth=0.75))
        d.add(Line(1.3, 5.5, 9.7, 5.5, strokeColor=stroke, strokeWidth=0.6))
        d.add(Line(5.5, 1.2, 5.5, 9.8, strokeColor=stroke, strokeWidth=0.6))
    elif kind == "publication":
        d.add(
            Rect(
                1.4,
                2.0,
                4.0,
                7.2,
                fillColor=None,
                strokeColor=stroke,
                strokeWidth=0.75,
            )
        )
        d.add(
            Rect(
                5.4,
                2.0,
                4.0,
                7.2,
                fillColor=None,
                strokeColor=stroke,
                strokeWidth=0.75,
            )
        )
    else:
        d.add(Circle(5.5, 7.8, 2.0, fillColor=stroke, strokeColor=stroke, strokeWidth=0.4))
        d.add(
            Rect(
                2.2,
                1.6,
                6.6,
                3.8,
                rx=1.8,
                ry=1.8,
                fillColor=stroke,
                strokeColor=stroke,
                strokeWidth=0.4,
            )
        )
    return d


def _format_deposit_policy(policy: str) -> str:
    if policy == "INSTITUTION_ONLY":
        return "Institution Repository"
    return "No Repository"


def build_integrity_styles() -> dict[str, ParagraphStyle]:
    """Typography scale measured from official Turnitin Integrity PDF."""
    base = getSampleStyleSheet()
    ink = colors.HexColor("#191919")
    ink_sub = colors.HexColor("#2D2D2D")
    muted = colors.HexColor("#636363")
    return {
        "inst_title": ParagraphStyle(
            "InstTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=19,
            leading=23,
            alignment=TA_LEFT,
            textColor=ink,
            spaceAfter=6,
        ),
        "sub_title": ParagraphStyle(
            "SubTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15.5,
            leading=20,
            alignment=TA_LEFT,
            textColor=ink,
            spaceAfter=5,
        ),
        "folder_meta": ParagraphStyle(
            "FolderMeta",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=muted,
            spaceAfter=18,
        ),
        "sec_head": ParagraphStyle(
            "SecHead",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=ink,
            spaceBefore=8,
            spaceAfter=6,
        ),
        "detail_label": ParagraphStyle(
            "DetailLabel",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            textColor=muted,
            spaceAfter=1,
        ),
        "detail_val": ParagraphStyle(
            "DetailVal",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.0,
            leading=11,
            textColor=ink,
            spaceAfter=9,
        ),
        "stat_val": ParagraphStyle(
            "StatVal",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=16,
            textColor=ink,
        ),
        "hero_sim": ParagraphStyle(
            "HeroSim",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            alignment=TA_LEFT,
            textColor=ink,
            spaceAfter=3,
        ),
        "sub_copy": ParagraphStyle(
            "SubCopy",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=11,
            textColor=muted,
            spaceAfter=10,
        ),
        "metric_row": ParagraphStyle(
            "MetricRow",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.0,
            leading=12,
            textColor=ink,
        ),
        "callout": ParagraphStyle(
            "CalloutCopy",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.0,
            leading=10.5,
            textColor=ink_sub,
        ),
        "src_name": ParagraphStyle(
            "SrcName",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11.5,
            textColor=ink,
        ),
        "src_pct": ParagraphStyle(
            "SrcPct",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11.5,
            alignment=TA_RIGHT,
            textColor=ink,
        ),
        "small_muted": ParagraphStyle(
            "SmallMuted",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=10.5,
            textColor=muted,
        ),
        "body": ParagraphStyle(
            "ManuscriptBody",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=10.0,
            leading=15.0,
            textColor=ink,
            spaceAfter=7,
        ),
        "heading": ParagraphStyle(
            "ManuscriptHeading",
            parent=base["Heading2"],
            fontName="Times-Bold",
            fontSize=11.5,
            leading=15.5,
            textColor=ink,
            spaceBefore=11,
            spaceAfter=5,
        ),
        "tbl_cell": ParagraphStyle(
            "TableCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.0,
            leading=10.5,
            textColor=ink,
        ),
    }


def _build_top_sources_summary_table(
    metrics: TurnitinMetrics, st: dict[str, ParagraphStyle]
) -> Table:
    rows = [
        [
            Paragraph(f"<b>{metrics.internet_sources_pct}%</b>", st["metric_row"]),
            _make_source_icon("internet"),
            Paragraph("Internet sources", st["metric_row"]),
        ],
        [
            Paragraph(f"<b>{metrics.publications_pct}%</b>", st["metric_row"]),
            _make_source_icon("publication"),
            Paragraph("Publications", st["metric_row"]),
        ],
        [
            Paragraph(f"<b>{metrics.student_papers_pct}%</b>", st["metric_row"]),
            _make_source_icon("student"),
            Paragraph("Submitted works (Student Papers)", st["metric_row"]),
        ],
    ]
    tbl = Table(rows, colWidths=[28, 16, 230], hAlign="LEFT")
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tbl


def build_cover_page_story(
    data: TurnitinReportPdfInput, st: dict[str, ParagraphStyle]
) -> list[object]:
    """Page 1: Official Turnitin Integrity Cover Page + Document Details."""
    oid = format_turnitin_oid(data.numeric_submission_id)
    dl_dt = data.downloaded_at or datetime.now(UTC)
    sub_date = format_turnitin_gmt7_date(data.submitted_at)
    dl_date = format_turnitin_gmt7_date(dl_dt)
    inst_label = (data.faculty or "VERIKARYA ACADEMIC INTEGRITY").strip()
    policy_label = _format_deposit_policy(data.deposit_policy)

    story: list[object] = [
        Spacer(1, 136),
        Paragraph(xml_escape(inst_label), st["inst_title"]),
        Paragraph(xml_escape(data.title), st["sub_title"]),
        Paragraph(
            f"Author: {xml_escape(data.author_name)} · Policy: "
            f"{xml_escape(policy_label)}",
            st["folder_meta"],
        ),
        HRFlowable(
            width="100%",
            thickness=0.6,
            color=colors.HexColor("#CDCDCD"),
            spaceAfter=12,
        ),
        Paragraph("Document Details", st["sec_head"]),
    ]

    left_details: list[object] = [
        Paragraph("Submission ID", st["detail_label"]),
        Paragraph(xml_escape(oid), st["detail_val"]),
        Paragraph("Submission Date", st["detail_label"]),
        Paragraph(xml_escape(sub_date), st["detail_val"]),
        Paragraph("Download Date", st["detail_label"]),
        Paragraph(xml_escape(dl_date), st["detail_val"]),
        Paragraph("File Name", st["detail_label"]),
        Paragraph(xml_escape(data.original_filename), st["detail_val"]),
        Paragraph("File Size", st["detail_label"]),
        Paragraph(xml_escape(human_size(data.file_size_bytes)), st["detail_val"]),
    ]

    stat_rows = [
        [Paragraph(f"{max(1, data.page_count):,} Pages", st["stat_val"])],
        [Paragraph(f"{data.word_count:,} Words", st["stat_val"])],
        [Paragraph(f"{data.char_count:,} Characters", st["stat_val"])],
    ]
    stat_card = Table(stat_rows, colWidths=[168])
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
                ("LINEABOVE", (0, 0), (-1, -1), 0.5, colors.HexColor("#CDCDCD")),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(proof_tbl)
    story.append(PageBreak())
    return story


def build_integrity_overview_story(
    data: TurnitinReportPdfInput, st: dict[str, ParagraphStyle]
) -> list[object]:
    """Page 2 (Overview + Flags + AI Summary) & Pages 3..K (Top Sources)."""
    m = data.metrics
    rule = colors.HexColor("#CDCDCD")
    story: list[object] = [
        Paragraph(f"{m.similarity_index_pct}% Overall Similarity", st["hero_sim"]),
        Paragraph(
            "The combined total of all matches, including overlapping sources, "
            "for each database.",
            st["sub_copy"],
        ),
        Paragraph("Top Sources", st["sec_head"]),
        _build_top_sources_summary_table(m, st),
        Spacer(1, 14),
        HRFlowable(width="100%", thickness=0.5, color=rule, spaceAfter=10),
        Paragraph("Integrity Flags", st["sec_head"]),
    ]

    flag_count = len(data.forensic_flags)
    flag_lines: list[object] = [
        Paragraph(
            f"<b>{flag_count} Integrity Flags for Review</b>",
            st["detail_val"],
        )
    ]
    if flag_count > 0:
        by_type: dict[str, int] = {}
        for fl in data.forensic_flags:
            by_type[fl.flag_type] = by_type.get(fl.flag_type, 0) + 1
        for ftype, cnt in sorted(by_type.items()):
            flag_lines.append(
                Paragraph(
                    f"<b>{xml_escape(ftype)}</b>: {cnt} finding(s) flagged for review",
                    st["small_muted"],
                )
            )
    else:
        flag_lines.append(
            Paragraph(
                "No hidden text, invisible Unicode, or replaced character "
                "anomalies detected.",
                st["small_muted"],
            )
        )

    callout_box = Table(
        [
            [
                Paragraph(
                    "Our system's algorithms look deeply at a document for any "
                    "inconsistencies that would set it apart from a normal "
                    "submission. If we notice something strange, we flag it for "
                    "you to review.<br/><br/>"
                    "A Flag is not necessarily an indicator of a problem. "
                    "However, we'd recommend you focus your attention there "
                    "for further review.",
                    st["callout"],
                )
            ]
        ],
        colWidths=[250],
    )
    callout_box.setStyle(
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

    flags_grid = Table([[flag_lines, callout_box]], colWidths=[280, 260])
    flags_grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(flags_grid)

    if data.ai_display_label:
        story.append(Spacer(1, 12))
        prov_txt = f" ({xml_escape(data.ai_provider)})" if data.ai_provider else ""
        story.append(
            Paragraph(
                f"<b>AI Writing Indicator:</b> "
                f"<font color='#005BB5'><b>{xml_escape(data.ai_display_label)} "
                f"detected as AI</b></font>{prov_txt} "
                "· Download AI Writing Report PDF for full breakdown.",
                st["small_muted"],
            )
        )

    story.append(Spacer(1, 16))

    # Active Filter Configuration Summary (all 5 Turnitin exclusion filters)
    q_state = "On" if data.filters.exclude_quotes else "Off"
    b_state = "On" if data.filters.exclude_bibliography else "Off"
    c_state = "On" if data.filters.exclude_citations else "Off"
    a_state = "On" if data.filters.exclude_abstract else "Off"
    match_parts: list[str] = []
    if data.filters.exclude_small_match_words > 0:
        match_parts.append(f"&lt; {data.filters.exclude_small_match_words} words")
    if data.filters.exclude_small_match_pct > 0:
        match_parts.append(f"&lt; {data.filters.exclude_small_match_pct}%")
    m_state = ", ".join(match_parts) if match_parts else "Off"

    filter_tbl = Table(
        [
            [
                Paragraph(f"<b>Exclude quotes</b> {q_state}", st["small_muted"]),
                Paragraph(f"<b>Exclude bibliography</b> {b_state}", st["small_muted"]),
                Paragraph(f"<b>Exclude citations</b> {c_state}", st["small_muted"]),
                Paragraph(f"<b>Exclude abstract</b> {a_state}", st["small_muted"]),
                Paragraph(f"<b>Exclude matches</b> {m_state}", st["small_muted"]),
            ]
        ],
        colWidths=[102, 114, 108, 104, 112],
    )
    filter_tbl.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, -1), 0.6, rule),
                ("LINEBELOW", (0, 0), (-1, -1), 0.6, rule),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    story.append(filter_tbl)

    n_src = len(data.filters.excluded_source_ids)
    n_sp = len(data.filters.excluded_span_ids)
    if n_src > 0 or n_sp > 0:
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                f"Manual Exclusions Applied: {n_src} source(s), {n_sp} match block(s).",
                st["small_muted"],
            )
        )

    # Page 3+: Top Sources Directory (Official Turnitin Integrity 1:1 Pills)
    story.append(PageBreak())
    story.append(Paragraph("Top Sources", st["sec_head"]))
    story.append(_build_top_sources_summary_table(m, st))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=0.5, color=rule, spaceAfter=8))
    story.append(Paragraph("Top Sources", st["sec_head"]))
    story.append(
        Paragraph(
            "The sources with the highest number of matches within the "
            "submission. Overlapping sources will not be displayed.",
            st["sub_copy"],
        )
    )

    if m.ranked_sources:
        rows: list[list[object]] = []
        for src in m.ranked_sources:
            spec = color_for_rank(src.rank)
            cat_str = integrity_category_label(src.source_category)
            pill = _RankAndCategoryPill(src.rank, cat_str, spec)
            if src.source_category == "INTERNET":
                display_line = xml_escape(src.domain)
            else:
                display_line = xml_escape(src.title[:96])
            pct_str = "&lt;1%" if src.exact_pct < 1.0 else f"{src.similarity_pct}%"
            left_cell: list[object] = [
                pill,
                Spacer(1, 3),
                Paragraph(f"<b>{display_line}</b>", st["src_name"]),
            ]
            rows.append([left_cell, Paragraph(pct_str, st["src_pct"])])

        src_tbl = Table(rows, colWidths=[494, 46])
        src_tbl.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#E4E4E4")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        story.append(src_tbl)
    else:
        story.append(
            Paragraph(
                "No matching primary sources under current filter configuration "
                "(0% Overall Similarity).",
                st["small_muted"],
            )
        )

    return story
