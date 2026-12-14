"""VeriKarya 1:1 Turnitin Integrity Report & Digital Receipt PDF engine."""

from .ai_report_generator import (
    TurnitinAiReportPdfInput,
    generate_turnitin_ai_report_pdf,
)
from .common import format_turnitin_gmt7_date, format_turnitin_oid
from .docx_converter import clear_docx_pdf_cache, convert_docx_bytes_to_pdf_bytes
from .palette import (
    TURNITIN_PDF_PALETTE,
    SourceColorSpec,
    category_display_name,
    color_for_rank,
    integrity_category_label,
)
from .receipt_generator import DigitalReceiptPdfInput, generate_digital_receipt_pdf
from .report_generator import TurnitinReportPdfInput, generate_turnitin_report_pdf

__all__ = [
    "DigitalReceiptPdfInput",
    "SourceColorSpec",
    "TURNITIN_PDF_PALETTE",
    "TurnitinAiReportPdfInput",
    "TurnitinReportPdfInput",
    "category_display_name",
    "clear_docx_pdf_cache",
    "color_for_rank",
    "convert_docx_bytes_to_pdf_bytes",
    "format_turnitin_gmt7_date",
    "format_turnitin_oid",
    "generate_digital_receipt_pdf",
    "generate_turnitin_ai_report_pdf",
    "generate_turnitin_report_pdf",
    "integrity_category_label",
]
