"""1:1 Turnitin Digital Receipt PDF Generator (shared turnitin_pdf utilities)."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .common import (
    format_turnitin_date,
    format_turnitin_oid,
    human_size,
    make_qr_flowable,
)


@dataclass(frozen=True)
class DigitalReceiptPdfInput:
    """Official Turnitin-compatible Digital Receipt fields."""

    numeric_submission_id: int
    receipt_code: str
    author_name: str
    title: str
    faculty: str
    original_filename: str
    file_size_bytes: int
    page_count: int
    word_count: int
    char_count: int
    similarity_index_pct: int
    unfiltered_similarity_pct: int
    excluded_source_count: int
    deposit_policy: str
    sha256_hash: str
    submitted_at: datetime
    verify_url: str


def generate_digital_receipt_pdf(data: DigitalReceiptPdfInput) -> bytes:
    """Render 1:1 Turnitin-style Digital Receipt PDF with SHA-256 QR proof."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title=f"Digital Receipt - {data.numeric_submission_id}",
        author="VeriKarya Academic Integrity Studio",
    )

    styles = getSampleStyleSheet()
    ink = colors.HexColor("#17191C")
    muted = colors.HexColor("#4B525C")
    accent = colors.HexColor("#1B4B7A")
    border = colors.HexColor("#D5D1C8")

    s_brand = ParagraphStyle(
        "ReceiptBrand",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=17,
        textColor=accent,
        spaceAfter=2,
    )
    s_sub = ParagraphStyle(
        "ReceiptSub",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        textColor=ink,
        spaceAfter=10,
    )
    s_lead = ParagraphStyle(
        "ReceiptLead",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=muted,
        spaceAfter=14,
    )
    s_label = ParagraphStyle(
        "RLabel", fontName="Helvetica-Bold", fontSize=9.5, textColor=muted
    )
    s_val = ParagraphStyle(
        "RVal", fontName="Helvetica", fontSize=9.5, leading=13, textColor=ink
    )
    s_mono = ParagraphStyle(
        "RMono", fontName="Courier", fontSize=8.5, leading=12, textColor=ink
    )

    story: list[object] = [
        Paragraph("VeriKarya", s_brand),
        Paragraph("Digital Receipt", s_sub),
        HRFlowable(width="100%", thickness=1.5, color=accent, spaceAfter=12),
        Paragraph(
            "This receipt acknowledges that VeriKarya received your paper. "
            "Below you will find the official submission information and "
            "cryptographic verification code.",
            s_lead,
        ),
    ]

    sim_str = (
        f"{data.similarity_index_pct}% "
        f"(Unfiltered baseline: {data.unfiltered_similarity_pct}%)"
    )
    rows = [
        ("Author", xml_escape(data.author_name)),
        ("Institution / Unit", xml_escape(data.faculty or "Academic Workspace")),
        ("Submission title", xml_escape(data.title)),
        ("File name", xml_escape(data.original_filename)),
        ("File size", human_size(data.file_size_bytes, verbose=True)),
        ("Page count", str(data.page_count)),
        ("Word count", str(data.word_count)),
        ("Character count", str(data.char_count)),
        ("Submission date", xml_escape(format_turnitin_date(data.submitted_at))),
        ("Submission ID", str(data.numeric_submission_id)),
        ("Turnitin OID", xml_escape(format_turnitin_oid(data.numeric_submission_id))),
        ("Similarity Index", sim_str),
        ("Excluded Sources", str(data.excluded_source_count)),
        ("Repository Policy", xml_escape(data.deposit_policy)),
        ("Receipt Code", xml_escape(data.receipt_code)),
        ("SHA-256 Digest", xml_escape(data.sha256_hash)),
    ]

    table_data = [
        [
            Paragraph(label, s_label),
            Paragraph(
                val,
                s_mono if label in ("SHA-256 Digest", "Receipt Code") else s_val,
            ),
        ]
        for label, val in rows
    ]
    tbl = Table(table_data, colWidths=[45 * mm, 121 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, border),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 14 * mm))

    qr_img = make_qr_flowable(data.verify_url, size_mm=28.0)
    qr_note = Paragraph(
        "<b>Cryptographic Authenticity Verification</b><br/>"
        "Scan this QR code or open the link below to verify that this receipt "
        "and Similarity Index match the immutable record stored by VeriKarya:"
        "<br/><br/>"
        f"<font face='Courier' size='8.5'>{xml_escape(data.verify_url)}</font>",
        s_val,
    )
    qr_tbl = Table([[qr_img, qr_note]], colWidths=[34 * mm, 132 * mm])
    qr_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(qr_tbl)

    doc.build(story)
    return buf.getvalue()
