"""Safe document extraction for PDF, DOCX, TXT, and MD with anti-zip-bomb guards."""

from __future__ import annotations

import io
import logging
import math
import re
import zipfile
from dataclasses import dataclass
from typing import Any

from docx import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from .models import ForensicFlag

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 100 * 1024 * 1024  # 100 MB ceiling aligned with Turnitin
MAX_DOCX_ENTRIES = 1_500
MAX_DOCX_XML_UNCOMPRESSED_BYTES = 40 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES = 150 * 1024 * 1024
MAX_DOCX_RATIO_THRESHOLD_BYTES = 25 * 1024 * 1024
MAX_DOCX_COMPRESSION_RATIO = 25.0
MAX_PDF_PAGES = 400
MAX_EXTRACTED_CHARS = 500_000
MAX_PDF_HIDDEN_FLAGS = 10
ALLOWED_EXTENSIONS = frozenset({".pdf", ".docx", ".txt", ".md"})
_ALLOWED_ZIP_METHODS = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})
_SOFT_BREAK_RE = re.compile(r"\s*\n\s*")


class DocumentParseError(ValueError):
    """Raised when uploaded file fails magic-byte, zip-bomb, or text extraction."""


@dataclass(frozen=True)
class ParsedDocument:
    """Extracted document content, structural counts, and PDF forensic flags."""

    text: str
    page_count: int
    word_count: int
    char_count: int
    mime_type: str
    pdf_forensic_flags: tuple[ForensicFlag, ...] = ()


def validate_magic_bytes(filename: str, content: bytes) -> str:
    """Verify extension, magic signature, and streamed DOCX decompression size."""
    if not content:
        raise DocumentParseError("Berkas kosong tidak dapat diproses.")
    if len(content) > MAX_FILE_BYTES:
        raise DocumentParseError("Ukuran berkas melebihi batas maksimum 100 MB.")

    lower_name = filename.lower().strip()
    if lower_name.endswith(".pdf"):
        if not content.startswith(b"%PDF-"):
            raise DocumentParseError(
                "Tanda tangan biner berkas bukan PDF yang valid."
            )
        return "application/pdf"

    if lower_name.endswith(".docx"):
        if not content.startswith(b"PK\x03\x04"):
            raise DocumentParseError(
                "Tanda tangan biner berkas bukan arsip DOCX yang valid."
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                infos = zf.infolist()
                if len(infos) > MAX_DOCX_ENTRIES:
                    raise DocumentParseError(
                        "Jumlah entri arsip DOCX melampaui batas keamanan."
                    )
                names = {info.filename for info in infos}
                if "word/document.xml" not in names:
                    raise DocumentParseError(
                        "Struktur internal DOCX tidak memiliki word/document.xml."
                    )

                total_actual = 0
                xml_actual = 0
                compressed_len = max(1, len(content))
                for info in infos:
                    if info.compress_type not in _ALLOWED_ZIP_METHODS:
                        raise DocumentParseError(
                            "Metode kompresi arsip DOCX tidak diizinkan "
                            "(hanya STORED/DEFLATED)."
                        )
                    is_xml = info.filename.lower().endswith((".xml", ".rels"))
                    with zf.open(info, "r") as stream:
                        while True:
                            chunk = stream.read(65_536)
                            if not chunk:
                                break
                            chunk_len = len(chunk)
                            total_actual += chunk_len
                            if is_xml:
                                xml_actual += chunk_len
                                if xml_actual > MAX_DOCX_XML_UNCOMPRESSED_BYTES:
                                    raise DocumentParseError(
                                        "Ukuran XML internal DOCX melampaui batas "
                                        "keamanan (zip bomb guard)."
                                    )
                            too_large = total_actual > MAX_DOCX_UNCOMPRESSED_BYTES
                            bad_ratio = (
                                total_actual > MAX_DOCX_RATIO_THRESHOLD_BYTES
                                and (total_actual / compressed_len)
                                > MAX_DOCX_COMPRESSION_RATIO
                            )
                            if too_large or bad_ratio:
                                raise DocumentParseError(
                                    "Ukuran ekstraksi DOCX melampaui batas "
                                    "keamanan (zip bomb guard)."
                                )
        except DocumentParseError:
            raise
        except zipfile.BadZipFile as exc:
            raise DocumentParseError(
                "Arsip DOCX rusak atau tidak valid."
            ) from exc
        return (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        )

    if lower_name.endswith(".txt"):
        if b"\x00" in content[:4096]:
            raise DocumentParseError(
                "Berkas teks mengandung byte nol biner yang tidak valid."
            )
        return "text/plain"

    if lower_name.endswith(".md"):
        if b"\x00" in content[:4096]:
            raise DocumentParseError(
                "Berkas Markdown mengandung byte nol biner yang tidak valid."
            )
        return "text/markdown"

    raise DocumentParseError(
        "Format berkas tidak didukung. Gunakan PDF, DOCX, TXT, atau MD."
    )


def parse_document_bytes(filename: str, content: bytes) -> ParsedDocument:
    """Validate and extract normalized text, counts, and PDF forensic flags."""
    mime_type = validate_magic_bytes(filename, content)
    pdf_flags: tuple[ForensicFlag, ...] = ()

    if mime_type == "application/pdf":
        text, pages, pdf_flags = _extract_pdf(content)
    elif mime_type.endswith("wordprocessingml.document"):
        text, pages = _extract_docx(content)
    else:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentParseError(
                "Berkas teks (.txt/.md) wajib menggunakan pengkodean UTF-8 valid."
            ) from exc
        if len(text) > MAX_EXTRACTED_CHARS:
            raise DocumentParseError(
                "Panjang teks melebihi batas maksimum 500.000 karakter."
            )
        pages = max(1, (len(text.split()) + 349) // 350)

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(cleaned) < 20:
        raise DocumentParseError(
            "Teks yang berhasil diekstrak terlalu pendek (<20 karakter). "
            "Pastikan PDF memiliki lapisan teks bukan sekadar pindaian gambar."
        )
    if len(cleaned) > MAX_EXTRACTED_CHARS:
        raise DocumentParseError(
            "Panjang teks terekstrak melebihi batas maksimum 500.000 karakter."
        )

    words = len(cleaned.split())
    chars = len(cleaned)
    return ParsedDocument(
        text=cleaned,
        page_count=max(1, pages),
        word_count=words,
        char_count=chars,
        mime_type=mime_type,
        pdf_forensic_flags=pdf_flags,
    )


def _extract_pdf(content: bytes) -> tuple[str, int, tuple[ForensicFlag, ...]]:
    """Extract PDF text via pypdf with micro-font detection and pypdfium2 fallback."""
    hidden_flags: list[ForensicFlag] = []
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise DocumentParseError(
                "PDF terenkripsi kata sandi tidak dapat dipindai."
            )
        total_pages = len(reader.pages)
        if total_pages > MAX_PDF_PAGES:
            raise DocumentParseError(
                f"Jumlah halaman PDF melampaui batas maksimum "
                f"{MAX_PDF_PAGES} halaman."
            )
        page_texts: list[str] = []
        acc_chars = 0
        for page_idx, page in enumerate(reader.pages, start=1):
            base_offset = acc_chars

            def _visit_text(
                text_seg: str,
                _cm: Any,
                tm: Any,
                _font_dict: Any,
                font_size: float,
                p_num: int = page_idx,
                p_off: int = base_offset,
            ) -> None:
                if len(hidden_flags) >= MAX_PDF_HIDDEN_FLAGS:
                    return
                if not text_seg or font_size is None:
                    return
                scale = 1.0
                if isinstance(tm, (list, tuple)) and len(tm) >= 4:
                    sx = math.hypot(float(tm[0]), float(tm[1]))
                    sy = math.hypot(float(tm[2]), float(tm[3]))
                    scale = max(sx, sy) if max(sx, sy) > 0 else 1.0
                eff_size = abs(float(font_size)) * scale
                if 0.0 < eff_size < 1.5:
                    snippet = " ".join(text_seg.split()).strip()
                    alpha_cnt = sum(1 for c in snippet if c.isalpha())
                    if alpha_cnt >= 5:
                        hidden_flags.append(
                            ForensicFlag(
                                flag_type="HIDDEN_TEXT",
                                severity="HIGH",
                                word=snippet[:60],
                                char_offset=p_off,
                                bad_char=f"{eff_size:.2f}pt",
                                bad_codepoint="PDF Micro-Font (<1.5pt)",
                                expected_char=">=8pt",
                                expected_codepoint="Visible Academic Font",
                                description=(
                                    f"Teks berukuran mikro ({eff_size:.2f}pt) "
                                    f"ditemukan pada halaman {p_num}: "
                                    f"'{snippet[:48]}'."
                                ),
                            )
                        )

            try:
                extracted = (
                    page.extract_text(visitor_text=_visit_text) or ""
                ).strip()
            except Exception:
                extracted = (page.extract_text() or "").strip()

            if extracted:
                acc_chars += len(extracted)
                if acc_chars > MAX_EXTRACTED_CHARS:
                    raise DocumentParseError(
                        "Panjang teks PDF melebihi batas maksimum 500.000 karakter."
                    )
                page_texts.append(extracted)
        if page_texts:
            return ("\n\n".join(page_texts), total_pages, tuple(hidden_flags))
    except DocumentParseError:
        raise
    except Exception as exc:
        logger.debug("pypdf extraction fell back to pypdfium2: %s", exc)

    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(content)
        pages_out: list[str] = []
        acc_chars = 0
        try:
            num_pages = len(pdf)
            if num_pages > MAX_PDF_PAGES:
                raise DocumentParseError(
                    f"Jumlah halaman PDF melampaui batas maksimum "
                    f"{MAX_PDF_PAGES} halaman."
                )
            for idx in range(num_pages):
                page = pdf[idx]
                textpage = page.get_textpage()
                txt = (textpage.get_text_range() or "").strip()
                textpage.close()
                page.close()
                if txt:
                    acc_chars += len(txt)
                    if acc_chars > MAX_EXTRACTED_CHARS:
                        raise DocumentParseError(
                            "Panjang teks PDF melebihi batas maksimum "
                            "500.000 karakter."
                        )
                    pages_out.append(txt)
            return ("\n\n".join(pages_out), max(1, num_pages), ())
        finally:
            pdf.close()
    except DocumentParseError:
        raise
    except Exception as exc:
        raise DocumentParseError(
            "Gagal membaca konten teks dari berkas PDF."
        ) from exc


def _extract_docx(content: bytes) -> tuple[str, int]:
    """Extract paragraph and table text in true document order."""
    try:
        doc = DocxDocument(io.BytesIO(content))
        lines: list[str] = []
        acc_chars = 0

        def _append_line(text_val: str) -> None:
            nonlocal acc_chars
            cleaned = text_val.strip()
            if not cleaned:
                return
            acc_chars += len(cleaned)
            if acc_chars > MAX_EXTRACTED_CHARS:
                raise DocumentParseError(
                    "Panjang teks DOCX melebihi batas maksimum 500.000 karakter."
                )
            lines.append(cleaned)

        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = Paragraph(child, doc)
                if para.text:
                    raw_para = para.text.strip()
                    if (
                        len(raw_para) <= 95
                        and "\n" in raw_para
                        and raw_para.upper().startswith("BAB ")
                    ):
                        raw_para = _SOFT_BREAK_RE.sub(" ", raw_para)
                    _append_line(raw_para)
            elif isinstance(child, CT_Tbl):
                table = Table(child, doc)
                for row in table.rows:
                    seen_tcs: set[int] = set()
                    cells: list[str] = []
                    for cell in row.cells:
                        tc_id = id(cell._tc)
                        if tc_id in seen_tcs:
                            continue
                        seen_tcs.add(tc_id)
                        cell_txt = " ".join(cell.text.split()).strip()
                        if cell_txt:
                            cells.append(cell_txt)
                    if cells:
                        _append_line(" | ".join(cells))

        joined = "\n\n".join(lines)
        est_pages = max(1, (len(joined.split()) + 349) // 350)
        return (joined, est_pages)
    except DocumentParseError:
        raise
    except Exception as exc:
        raise DocumentParseError(
            "Gagal mengekstrak teks dari berkas DOCX."
        ) from exc
