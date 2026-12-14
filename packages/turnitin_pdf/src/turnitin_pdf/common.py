"""Shared PDF formatting, Turnitin OID, QR generation & two-pass chrome canvas."""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Image
from similarity_core.models import FilterConfig, ForensicFlag, TurnitinMetrics

WIB_TZ = timezone(timedelta(hours=7))
INTEGRITY_PAGE_SIZE = letter  # 612 x 792 pt matching official Turnitin Web


@dataclass(frozen=True)
class TurnitinReportPdfInput:
    """Complete input bundle for rendering a 1:1 Turnitin Integrity PDF."""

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
    metrics: TurnitinMetrics
    filters: FilterConfig
    forensic_flags: tuple[ForensicFlag, ...]
    verify_url: str
    page_count: int = 1
    downloaded_at: datetime | None = None
    original_pdf_bytes: bytes | None = None
    deposit_policy: str = "NO_REPOSITORY"
    ai_display_label: str | None = None
    ai_status: str | None = None
    ai_provider: str | None = None


def format_turnitin_oid(numeric_submission_id: int) -> str:
    """Format official Turnitin Integrity OID (trn:oid:::3618:<id>)."""
    return f"trn:oid:::3618:{numeric_submission_id}"


def human_size(num_bytes: int, verbose: bool = False) -> str:
    """Format byte sizes matching Turnitin Cover & Receipt displays."""
    if num_bytes < 1024:
        return f"{num_bytes} bytes" if verbose else f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        val = num_bytes / 1024
        return f"{val:.2f} KB" if verbose else f"{val:.1f} KB"
    val_mb = num_bytes / (1024 * 1024)
    return f"{val_mb:.2f} MB" if verbose else f"{val_mb:.1f} MB"


def format_turnitin_date(dt: datetime) -> str:
    """Convert UTC/aware timestamp into classic Receipt UTC+0700 format."""
    utc_dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return utc_dt.astimezone(WIB_TZ).strftime("%d-%b-%Y %I:%M%p (UTC+0700)")


def format_turnitin_gmt7_date(dt: datetime) -> str:
    """Format official Turnitin Integrity date (e.g. 'Jun 12, 2026, 4:00 PM GMT+7')."""
    utc_dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    wib = utc_dt.astimezone(WIB_TZ)
    month_abbr = wib.strftime("%b")
    hour_12 = wib.hour % 12 or 12
    ampm = "AM" if wib.hour < 12 else "PM"
    return (
        f"{month_abbr} {wib.day}, {wib.year}, "
        f"{hour_12}:{wib.minute:02d} {ampm} GMT+7"
    )


def make_qr_flowable(url: str, size_mm: float = 24.0) -> Image:
    """Generate a high-contrast QR code ReportLab Image flowable."""
    qr = qrcode.QRCode(version=1, box_size=6, border=1)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#191919", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return Image(buf, width=size_mm * mm, height=size_mm * mm)


def draw_integrity_chrome(
    c: rl_canvas.Canvas,
    *,
    page_num: int,
    total_pages: int,
    section_label: str,
    oid_str: str,
    page_w: float,
    page_h: float,
) -> None:
    """Stamp authentic Turnitin top header + bottom footer chrome on a page."""
    c.saveState()
    ink = colors.HexColor("#191919")
    accent = colors.HexColor("#1B4B7A")
    rule = colors.HexColor("#CDCDCD")
    left_x = 36.0
    right_x = page_w - 36.0

    for bar_y, line_y in ((page_h - 32.0, page_h - 40.0), (24.0, 36.0)):
        # Compact brand mark box + text
        c.setFillColor(accent)
        c.roundRect(left_x, bar_y - 1.5, 9.0, 9.0, 2.0, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 6.0)
        c.drawCentredString(left_x + 4.5, bar_y + 0.7, "V")

        c.setFillColor(ink)
        c.setFont("Helvetica-Bold", 6.5)
        c.drawString(left_x + 12.0, bar_y + 0.5, "VeriKarya")

        c.setFont("Helvetica", 6.5)
        c.drawString(
            left_x + 56.0,
            bar_y + 0.5,
            f"Page {page_num} of {total_pages} - {section_label}",
        )
        c.drawRightString(right_x, bar_y + 0.5, f"Submission ID {oid_str}")

        c.setStrokeColor(rule)
        c.setLineWidth(0.4)
        c.line(left_x, line_y, right_x, line_y)

    c.restoreState()


def create_integrity_canvas_class(
    oid_str: str,
    section_resolver: Callable[[int], str],
    total_pages_override: int | None = None,
    page_number_offset: int = 0,
) -> type[rl_canvas.Canvas]:
    """Two-pass canvas stamping Turnitin Integrity top & bottom chrome bars."""

    class IntegrityTurnitinCanvas(rl_canvas.Canvas):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._saved_page_states: list[dict[str, Any]] = []

        def showPage(self) -> None:
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total_pages = (
                total_pages_override
                if total_pages_override is not None
                else len(self._saved_page_states)
            )
            for state in self._saved_page_states:
                self.__dict__.update(state)
                p_num = int(self._pageNumber) + page_number_offset
                w, h = self._pagesize
                draw_integrity_chrome(
                    self,
                    page_num=p_num,
                    total_pages=total_pages,
                    section_label=section_resolver(p_num),
                    oid_str=oid_str,
                    page_w=float(w),
                    page_h=float(h),
                )
                super().showPage()
            super().save()

    return IntegrityTurnitinCanvas


def create_numbered_canvas_class(submission_id: int) -> type[rl_canvas.Canvas]:
    """Legacy compatible canvas wrapper delegating to Turnitin Integrity chrome."""
    oid = format_turnitin_oid(submission_id)

    def _legacy_section(page_num: int) -> str:
        if page_num == 1:
            return "Cover Page"
        return "Integrity Submission"

    return create_integrity_canvas_class(oid, _legacy_section)


__all__ = [
    "A4",
    "INTEGRITY_PAGE_SIZE",
    "TurnitinReportPdfInput",
    "WIB_TZ",
    "create_integrity_canvas_class",
    "create_numbered_canvas_class",
    "draw_integrity_chrome",
    "format_turnitin_date",
    "format_turnitin_gmt7_date",
    "format_turnitin_oid",
    "human_size",
    "make_qr_flowable",
]
