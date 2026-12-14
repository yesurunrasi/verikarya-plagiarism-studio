"""Manuscript renderer (Mode A formatted tables + Mode B native PDF overlay)."""

from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape as xml_escape

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
from similarity_core.forensics import (
    BIDI_CONTROL_CHARS,
    CONFUSABLE_TO_LATIN,
    ZERO_WIDTH_CHARS,
)

from .common import (
    TurnitinReportPdfInput,
    draw_integrity_chrome,
    format_turnitin_oid,
)
from .palette import color_for_rank

_FORENSIC_CHAR_SET = (
    frozenset(CONFUSABLE_TO_LATIN)
    | frozenset(ZERO_WIDTH_CHARS)
    | BIDI_CONTROL_CHARS
)
_FORENSIC_SCAN_RE = re.compile(
    "[" + "".join(re.escape(ch) for ch in sorted(_FORENSIC_CHAR_SET)) + "]"
)
_HEADING_PREFIXES = (
    "abstrak",
    "abstract",
    "bab ",
    "daftar pustaka",
    "daftar referensi",
    "referensi",
    "references",
    "bibliography",
    "hasil",
    "metodologi",
    "kesimpulan",
    "simpulan",
    "penutup",
)
_NORM_WS_RE = re.compile(r"\s+")


def safe_pdf_text(
    text: str,
    *,
    base_offset: int = 0,
    flagged_offsets: frozenset[int] | None = None,
) -> str:
    """Escape XML and badge ONLY verified forensic offsets (preserves math Greek)."""
    if not _FORENSIC_SCAN_RE.search(text):
        return xml_escape(text)
    out: list[str] = []
    for idx, ch in enumerate(text):
        abs_off = base_offset + idx
        is_flagged = flagged_offsets is None or abs_off in flagged_offsets
        if is_flagged and ch in CONFUSABLE_TO_LATIN:
            expected, _ = CONFUSABLE_TO_LATIN[ch]
            out.append(
                '<font backColor="#FEDCE7" color="#CB1476">'
                f"<b>{xml_escape(expected)}[U+{ord(ch):04X}]</b></font>"
            )
        elif is_flagged and (ch in ZERO_WIDTH_CHARS or ch in BIDI_CONTROL_CHARS):
            out.append(
                '<font backColor="#FEDCE7" color="#CB1476">'
                f"<b>[U+{ord(ch):04X}]</b></font>"
            )
        else:
            out.append(xml_escape(ch))
    return "".join(out)


def render_annotated_paragraph_xml(
    paragraph_text: str,
    para_char_start: int,
    sorted_spans: list[tuple[int, int, int]],
    start_hint: int,
    *,
    flagged_offsets: frozenset[int] | None = None,
) -> tuple[str, int]:
    """Two-pointer O(local_spans) XML highlighter with numbered rank badges."""
    para_char_end = para_char_start + len(paragraph_text)
    idx = start_hint
    n = len(sorted_spans)
    while idx < n and sorted_spans[idx][1] <= para_char_start:
        idx += 1

    scan = idx
    local_spans: list[tuple[int, int, int]] = []
    while scan < n and sorted_spans[scan][0] < para_char_end:
        s_start, s_end, rank = sorted_spans[scan]
        lo = max(s_start, para_char_start)
        hi = min(s_end, para_char_end)
        if hi > lo:
            local_spans.append((lo - para_char_start, hi - para_char_start, rank))
        scan += 1

    if not local_spans:
        return (
            safe_pdf_text(
                paragraph_text,
                base_offset=para_char_start,
                flagged_offsets=flagged_offsets,
            ),
            idx,
        )

    out: list[str] = []
    cursor = 0
    for rel_s, rel_e, rank in local_spans:
        if rel_e <= cursor:
            continue
        rel_s = max(rel_s, cursor)
        if rel_s > cursor:
            out.append(
                safe_pdf_text(
                    paragraph_text[cursor:rel_s],
                    base_offset=para_char_start + cursor,
                    flagged_offsets=flagged_offsets,
                )
            )

        spec = color_for_rank(rank)
        seg = safe_pdf_text(
            paragraph_text[rel_s:rel_e],
            base_offset=para_char_start + rel_s,
            flagged_offsets=flagged_offsets,
        )
        out.append(
            f'<font backColor="{spec.badge_hex}" color="#FFFFFF" size="7">'
            f"<b> {rank} </b></font>"
            f'<font backColor="{spec.highlight_bg_hex}" '
            f'color="{spec.text_ink_hex}">{seg}</font>'
        )
        cursor = rel_e

    if cursor < len(paragraph_text):
        out.append(
            safe_pdf_text(
                paragraph_text[cursor:],
                base_offset=para_char_start + cursor,
                flagged_offsets=flagged_offsets,
            )
        )

    return ("".join(out), idx)


def _is_pipe_table_line(text: str) -> bool:
    if " | " not in text:
        return False
    cols = [c.strip() for c in text.split(" | ")]
    return 2 <= len(cols) <= 7


def _build_pipe_table_flowable(
    rows_meta: list[tuple[str, int]],
    sorted_spans: list[tuple[int, int, int]],
    span_hint: int,
    st: dict[str, ParagraphStyle],
    flagged_offsets: frozenset[int],
) -> tuple[Table, int]:
    """Convert consecutive pipe-delimited rows into a bordered ReportLab Table."""
    max_cols = max(len(line.split(" | ")) for line, _ in rows_meta)
    table_data: list[list[Paragraph]] = []
    hint = span_hint

    for row_idx, (line, abs_start) in enumerate(rows_meta):
        parts = line.split(" | ")
        cell_paras: list[Paragraph] = []
        offset = 0
        for part in parts:
            cell_pos = line.find(part, offset)
            if cell_pos < 0:
                cell_pos = offset
            offset = cell_pos + len(part)
            stripped_cell = part.strip()
            lead = len(part) - len(part.lstrip())
            xml_cell, hint = render_annotated_paragraph_xml(
                stripped_cell,
                abs_start + cell_pos + lead,
                sorted_spans,
                hint,
                flagged_offsets=flagged_offsets,
            )
            if row_idx == 0:
                xml_cell = f"<b>{xml_cell}</b>"
            cell_paras.append(Paragraph(xml_cell, st["tbl_cell"]))
        while len(cell_paras) < max_cols:
            cell_paras.append(Paragraph("", st["tbl_cell"]))
        table_data.append(cell_paras)

    col_w = 540.0 / max_cols
    tbl = Table(table_data, colWidths=[col_w] * max_cols, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F4F3EF")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CDCDCD")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return (tbl, hint)


def build_annotated_manuscript_story(
    data: TurnitinReportPdfInput, st: dict[str, ParagraphStyle]
) -> list[object]:
    """Mode A: Render highlighted academic manuscript with formatted tables."""
    rank_by_corpus = {src.corpus_id: src.rank for src in data.metrics.ranked_sources}
    flagged_offsets = frozenset(
        fl.char_offset
        for fl in data.forensic_flags
        if fl.flag_type in ("HOMOGLYPH", "ZERO_WIDTH", "BIDI_OVERRIDE")
    )
    sorted_spans: list[tuple[int, int, int]] = []
    for sp in data.metrics.active_spans:
        rk = rank_by_corpus.get(sp.corpus_id)
        if rk is not None:
            sorted_spans.append((sp.doc_char_start, sp.doc_char_end, rk))
    sorted_spans.sort(key=lambda x: (x[0], -(x[1] - x[0])))

    story: list[object] = [
        Paragraph(safe_pdf_text(data.title, flagged_offsets=frozenset()), st["heading"]),
        Spacer(1, 8),
    ]

    lines_with_pos: list[tuple[str, int]] = []
    cursor = 0
    for block in data.raw_text.split("\n"):
        pos = data.raw_text.find(block, cursor)
        if pos < 0:
            pos = cursor
        cursor = pos + len(block) + 1
        stripped = block.strip()
        if not stripped:
            continue
        lead_ws = len(block) - len(block.lstrip())
        lines_with_pos.append((stripped, pos + lead_ws))

    span_hint = 0
    idx = 0
    n_lines = len(lines_with_pos)
    while idx < n_lines:
        text_line, abs_pos = lines_with_pos[idx]
        if _is_pipe_table_line(text_line):
            table_rows: list[tuple[str, int]] = []
            while idx < n_lines and _is_pipe_table_line(lines_with_pos[idx][0]):
                table_rows.append(lines_with_pos[idx])
                idx += 1
            tbl, span_hint = _build_pipe_table_flowable(
                table_rows, sorted_spans, span_hint, st, flagged_offsets
            )
            story.append(Spacer(1, 4))
            story.append(tbl)
            story.append(Spacer(1, 6))
            continue

        annotated_xml, span_hint = render_annotated_paragraph_xml(
            text_line,
            abs_pos,
            sorted_spans,
            span_hint,
            flagged_offsets=flagged_offsets,
        )
        is_heading = len(text_line) <= 72 and text_line.lower().startswith(
            _HEADING_PREFIXES
        )
        style = st["heading"] if is_heading else st["body"]
        story.append(Paragraph(annotated_xml, style))
        idx += 1

    return story


def _slice_span_phrases(text: str, max_words: int = 120, chunk_size: int = 6) -> list[str]:
    """Slice an entire matched span into overlapping search chunks for multi-line PDFs."""
    words = text.split()[:max_words]
    if len(words) < 4:
        return []
    phrases: list[str] = []
    i = 0
    while i < len(words):
        sl = words[i : i + chunk_size]
        if len(sl) < 4:
            if len(words) >= 4 and i > 0:
                phrases.append(" ".join(words[-4:]))
            break
        phrases.append(" ".join(sl))
        i += chunk_size
    return phrases


def find_pdf_highlight_boxes(
    original_pdf_bytes: bytes,
    search_targets: list[tuple[str, int]],
    *,
    page_localized_targets: dict[int, list[tuple[str, int]]] | None = None,
) -> dict[int, list[tuple[float, float, float, float, int]]]:
    """Locate phrase rectangles via Apache/BSD pypdfium2 (native PDF y-up coords)."""
    if (
        not search_targets
        and not page_localized_targets
    ) or not original_pdf_bytes.startswith(b"%PDF-"):
        return {}

    try:
        import pypdfium2 as pdfium
    except ImportError:
        return {}

    boxes_by_page: dict[int, list[tuple[float, float, float, float, int]]] = {}
    pdf_doc = None
    try:
        pdf_doc = pdfium.PdfDocument(original_pdf_bytes)
        for page_idx in range(len(pdf_doc)):
            targets = (
                page_localized_targets.get(page_idx, [])
                if page_localized_targets is not None
                else search_targets
            )
            if not targets:
                continue
            page = pdf_doc[page_idx]
            try:
                if page.get_rotation() != 0:
                    continue
                tp = page.get_textpage()
                try:
                    page_boxes: list[tuple[float, float, float, float, int]] = []
                    for phrase, rk in targets:
                        searcher = tp.search(
                            phrase,
                            match_case=False,
                            match_whole_word=False,
                        )
                        try:
                            for _ in range(3):
                                hit = searcher.get_next()
                                if hit is None:
                                    break
                                c_idx, c_cnt = hit
                                n_rects = tp.count_rects(c_idx, c_cnt)
                                for r_idx in range(n_rects):
                                    x0, y0, x1, y1 = tp.get_rect(r_idx)
                                    if x1 > x0 and y1 > y0:
                                        page_boxes.append(
                                            (
                                                float(x0),
                                                float(y0),
                                                float(x1),
                                                float(y1),
                                                rk,
                                            )
                                        )
                        finally:
                            searcher.close()
                    if page_boxes:
                        boxes_by_page[page_idx] = page_boxes
                finally:
                    tp.close()
            finally:
                page.close()
    except Exception:
        return boxes_by_page
    finally:
        if pdf_doc is not None:
            pdf_doc.close()

    return boxes_by_page


def _localize_spans_to_pdf_pages(
    original_pdf_bytes: bytes,
    span_entries: list[tuple[str, int]],
) -> dict[int, list[tuple[str, int]]]:
    """Map each matched span only to the PDF page(s) containing its normalized text."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return {}

    page_norms: list[str] = []
    pdf_doc = None
    try:
        pdf_doc = pdfium.PdfDocument(original_pdf_bytes)
        for page_idx in range(len(pdf_doc)):
            page = pdf_doc[page_idx]
            try:
                tp = page.get_textpage()
                try:
                    raw_p = tp.get_text_range() or ""
                finally:
                    tp.close()
            finally:
                page.close()
            page_norms.append(_NORM_WS_RE.sub(" ", raw_p).lower())
    except Exception:
        return {}
    finally:
        if pdf_doc is not None:
            pdf_doc.close()

    per_page: dict[int, list[tuple[str, int]]] = {}
    seen_per_page: dict[int, set[tuple[str, int]]] = {}
    total_phrases = 0
    max_total_phrases = 1200

    for matched_text, rk in span_entries:
        if total_phrases >= max_total_phrases:
            break
        phrases = _slice_span_phrases(matched_text, max_words=120, chunk_size=6)
        if not phrases:
            continue
        first_norm = _NORM_WS_RE.sub(" ", phrases[0]).lower()
        # Restrict phrase search to pages where at least one anchor chunk appears
        candidate_pages = [
            p_idx for p_idx, p_txt in enumerate(page_norms) if first_norm in p_txt
        ]
        if not candidate_pages and len(phrases) > 1:
            last_norm = _NORM_WS_RE.sub(" ", phrases[-1]).lower()
            candidate_pages = [
                p_idx for p_idx, p_txt in enumerate(page_norms) if last_norm in p_txt
            ]
        for p_idx in candidate_pages[:3]:
            p_seen = seen_per_page.setdefault(p_idx, set())
            p_list = per_page.setdefault(p_idx, [])
            for ph in phrases:
                key = (ph.lower(), rk)
                if key in p_seen:
                    continue
                if _NORM_WS_RE.sub(" ", ph).lower() in page_norms[p_idx]:
                    p_seen.add(key)
                    p_list.append((ph, rk))
                    total_phrases += 1
                    if total_phrases >= max_total_phrases:
                        break
    return per_page


def _build_page_overlay_pdf(
    *,
    page_w: float,
    page_h: float,
    page_num: int,
    total_pages: int,
    oid_str: str,
    highlight_boxes: list[tuple[float, float, float, float, int]],
    section_label: str = "Integrity Submission",
    override_fill_hex: str | None = None,
    draw_rank_pills: bool = True,
) -> bytes:
    """Create a transparent single-page PDF overlay with left-margin pills & chrome."""
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(page_w, page_h))

    # Group top-most y per rank line so left-margin pills never cover body text
    rank_anchors: list[tuple[float, int]] = []
    seen_anchor_keys: set[tuple[int, int]] = set()

    for x0, y0_bottom, x1, y1_top, rank in highlight_boxes:
        spec = color_for_rank(rank)
        rl_y = max(38.0, y0_bottom - 1.0)
        rl_h = max(6.0, (y1_top - y0_bottom) + 2.0)
        rl_w = max(4.0, x1 - x0)
        if rl_y + rl_h > page_h - 38.0:
            continue

        c.saveState()
        fill_hex = override_fill_hex or spec.highlight_bg_hex
        c.setFillColor(colors.HexColor(fill_hex))
        c.setFillAlpha(0.38)
        c.rect(x0, rl_y, rl_w, rl_h, stroke=0, fill=1)
        c.restoreState()

        if draw_rank_pills:
            anchor_key = (rank, int(rl_y // 24))
            if anchor_key not in seen_anchor_keys:
                seen_anchor_keys.add(anchor_key)
                rank_anchors.append((rl_y, rank))

    if draw_rank_pills and rank_anchors:
        # Sort top-to-bottom (descending y) and de-overlap vertical pill positions
        rank_anchors.sort(key=lambda item: (-item[0], item[1]))
        placed_ys: list[float] = []
        bx = 12.0
        pill_w = 19.0
        pill_h = 11.5
        for raw_y, rank in rank_anchors:
            pill_y = min(page_h - 54.0, max(42.0, raw_y))
            while any(abs(pill_y - py) < 13.5 for py in placed_ys) and pill_y > 42.0:
                pill_y -= 13.5
            placed_ys.append(pill_y)
            spec = color_for_rank(rank)
            c.saveState()
            c.setFillColor(colors.HexColor(spec.badge_hex))
            c.roundRect(bx, pill_y, pill_w, pill_h, 5.5, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 6.5)
            c.drawCentredString(bx + pill_w / 2.0, pill_y + 3.4, str(rank))
            c.restoreState()

    draw_integrity_chrome(
        c,
        page_num=page_num,
        total_pages=total_pages,
        section_label=section_label,
        oid_str=oid_str,
        page_w=page_w,
        page_h=page_h,
    )
    c.save()
    return buf.getvalue()


def try_overlay_original_pdf(
    front_matter_pdf: bytes,
    original_pdf_bytes: bytes,
    data: TurnitinReportPdfInput,
) -> bytes | None:
    """Mode B: Preserve original PDF pages and overlay highlights & chrome."""
    try:
        front_reader = PdfReader(io.BytesIO(front_matter_pdf))
        orig_reader = PdfReader(io.BytesIO(original_pdf_bytes))
        if orig_reader.is_encrypted or len(orig_reader.pages) == 0:
            return None
    except Exception:
        return None

    rank_by_corpus = {src.corpus_id: src.rank for src in data.metrics.ranked_sources}
    span_entries: list[tuple[str, int]] = []
    for sp in data.metrics.active_spans:
        rk = rank_by_corpus.get(sp.corpus_id)
        if rk is not None and len(sp.matched_text.split()) >= 4:
            span_entries.append((sp.matched_text, rk))

    localized = _localize_spans_to_pdf_pages(original_pdf_bytes, span_entries)
    boxes_by_page = find_pdf_highlight_boxes(
        original_pdf_bytes,
        [],
        page_localized_targets=localized,
    )

    front_count = len(front_reader.pages)
    total_pages = front_count + len(orig_reader.pages)
    oid_str = format_turnitin_oid(data.numeric_submission_id)
    writer = PdfWriter()

    for page in front_reader.pages:
        writer.add_page(page)

    for idx, orig_page in enumerate(orig_reader.pages):
        page_w = float(orig_page.mediabox.width)
        page_h = float(orig_page.mediabox.height)
        boxes = boxes_by_page.get(idx, [])

        overlay_bytes = _build_page_overlay_pdf(
            page_w=page_w,
            page_h=page_h,
            page_num=front_count + idx + 1,
            total_pages=total_pages,
            oid_str=oid_str,
            highlight_boxes=boxes,
        )
        overlay_page = PdfReader(io.BytesIO(overlay_bytes)).pages[0]
        added_page = writer.add_page(orig_page)
        added_page.merge_page(overlay_page)

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()
