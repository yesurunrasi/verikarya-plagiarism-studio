"""Unit tests verifying 1:1 2025/2026 Turnitin Integrity Report & Digital Receipt PDFs."""

from __future__ import annotations

import io
from datetime import UTC, datetime

from pypdf import PdfReader
from reportlab.pdfgen import canvas as rl_canvas
from similarity_core import (
    CorpusCandidate,
    FilterConfig,
    ForensicFlag,
    align_document_against_corpus,
    compute_turnitin_metrics,
    detect_document_zones,
    detect_forensic_flags,
    tokenize_document,
)
from turnitin_pdf import (
    DigitalReceiptPdfInput,
    TurnitinReportPdfInput,
    format_turnitin_oid,
    generate_digital_receipt_pdf,
    generate_turnitin_report_pdf,
)


def test_turnitin_1_to_1_integrity_report_front_matter_tables_and_xml_safety() -> None:
    raw_text = (
        "Abstrak\n"
        "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
        "mendeteksi salinan leksikal lintas dokumen. "
        "Uji karakter khusus <script>alert(1)</script> & <font color='red'>safe</font> "
        "tetap aman dirender.\n\n"
        "BAB 4 IMPLEMENTASI DAN PENGUJIAN\n"
        "No | Skenario Pengujian | Input Data | Hasil Yang Diharapkan\n"
        "1 | Login Mahasiswa | NIM Valid | Masuk ke Dashboard\n"
        "2 | Unggah Naskah | Skripsi DOCX | Laporan Kemiripan Muncul\n"
    )
    tokens = tokenize_document(raw_text)
    zones = detect_document_zones(raw_text, tokens)
    flags = list(detect_forensic_flags(raw_text)) + [
        ForensicFlag(
            flag_type="HIDDEN_TEXT",
            severity="HIGH",
            word="microfont-text",
            char_offset=10,
            bad_char="0.8pt",
            bad_codepoint="PDF Font < 1.5pt",
            expected_char=">=8pt",
            expected_codepoint="Visible Text",
            description="Teks ukuran mikro terdeteksi pada PDF.",
        )
    ]
    cands = [
        CorpusCandidate(
            corpus_id="src-1",
            title="IEEE Winnowing & <Safe> Study",
            domain="ieeexplore.ieee.org",
            source_category="PUBLICATION",
            source_url="https://ieeexplore.ieee.org/doc/1",
            full_text=(
                "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
                "mendeteksi salinan leksikal lintas dokumen."
            ),
        )
    ]
    spans = align_document_against_corpus(raw_text, tokens, zones, cands)
    filters = FilterConfig(
        exclude_quotes=True,
        exclude_bibliography=False,
        exclude_abstract=False,
        exclude_small_match_words=0,
    )
    metrics = compute_turnitin_metrics(len(tokens), spans, filters)
    oid = format_turnitin_oid(2695598485)
    assert oid == "trn:oid:::3618:2695598485"

    pdf_bytes = generate_turnitin_report_pdf(
        TurnitinReportPdfInput(
            numeric_submission_id=2695598485,
            receipt_code="VK-TEST-1234",
            title="Skripsi Uji Turnitin 1:1",
            author_name="Raka Pratama",
            faculty="PERPUSTAKAAN UNIVERSITAS NUSANTARA",
            original_filename="Skripsi_Uji.docx",
            file_size_bytes=24576,
            page_count=12,
            word_count=len(tokens),
            char_count=len(raw_text),
            sha256_hash="a" * 64,
            submitted_at=datetime(2026, 6, 12, 9, 0, tzinfo=UTC),
            raw_text=raw_text,
            metrics=metrics,
            filters=filters,
            forensic_flags=tuple(flags),
            verify_url="http://localhost:3000/verify/VK-TEST-1234",
        )
    )

    assert pdf_bytes.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    # Page 1 Cover + Page 2 Overview + Page 3 Top Sources + Page 4+ Submission
    assert len(reader.pages) >= 4
    total = len(reader.pages)

    # Page 1: Cover Page matching official Turnitin Integrity structure
    cover_text = reader.pages[0].extract_text() or ""
    assert f"Page 1 of {total} - Cover Page" in cover_text
    assert oid in cover_text
    assert "Document Details" in cover_text
    assert "Submission Date" in cover_text
    assert "Jun 12, 2026, 4:00 PM GMT+7" in cover_text
    assert "File Name" in cover_text
    assert "Skripsi_Uji.docx" in cover_text
    assert "12 Pages" in cover_text
    assert "Words" in cover_text
    assert "Characters" in cover_text
    assert "VK-TEST-1234" in cover_text

    # Page 2: Integrity Overview BEFORE manuscript
    overview_text = reader.pages[1].extract_text() or ""
    assert f"Page 2 of {total} - Integrity Overview" in overview_text
    assert "Overall Similarity" in overview_text
    assert "Internet sources" in overview_text
    assert "Publications" in overview_text
    assert "Submitted works (Student Papers)" in overview_text
    assert "Integrity Flags" in overview_text
    assert "1 Integrity Flags for Review" in overview_text
    assert "HIDDEN_TEXT" in overview_text
    assert "Exclude quotes" in overview_text
    assert "Exclude bibliography" in overview_text

    # Page 3: Top Sources list
    sources_text = reader.pages[2].extract_text() or ""
    assert "Top Sources" in sources_text
    assert "Publication" in sources_text
    assert "IEEE Winnowing" in sources_text

    # Page 4+: Integrity Submission with formatted table cells
    sub_text = "\n".join(p.extract_text() or "" for p in reader.pages[3:])
    assert f"Page {total} of {total} - Integrity Submission" in sub_text
    assert "Skenario Pengujian" in sub_text
    assert "Login Mahasiswa" in sub_text


def test_turnitin_native_pdf_direct_overlay_preserves_original_pages() -> None:
    orig_buf = io.BytesIO()
    c = rl_canvas.Canvas(orig_buf)
    c.setFont("Helvetica", 11)
    c.drawString(
        72,
        740,
        "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten",
    )
    c.drawString(72, 720, "mendeteksi salinan leksikal lintas dokumen akademik.")
    c.showPage()
    c.setFont("Helvetica", 11)
    c.drawString(72, 740, "Halaman kedua naskah asli mahasiswa untuk uji overlay.")
    c.save()
    orig_pdf = orig_buf.getvalue()

    raw_text = (
        "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
        "mendeteksi salinan leksikal lintas dokumen akademik.\n\n"
        "Halaman kedua naskah asli mahasiswa untuk uji overlay."
    )
    tokens = tokenize_document(raw_text)
    zones = detect_document_zones(raw_text, tokens)
    cands = [
        CorpusCandidate(
            corpus_id="src-overlay-1",
            title="Winnowing Benchmark Study",
            domain="media.neliti.com",
            source_category="INTERNET",
            source_url="https://media.neliti.com/1",
            full_text=(
                "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
                "mendeteksi salinan leksikal lintas dokumen akademik."
            ),
        )
    ]
    spans = align_document_against_corpus(raw_text, tokens, zones, cands)
    metrics = compute_turnitin_metrics(len(tokens), spans, FilterConfig())

    pdf_bytes = generate_turnitin_report_pdf(
        TurnitinReportPdfInput(
            numeric_submission_id=142762846,
            receipt_code="VK-OVL-0001",
            title="Skripsi Overlay PDF Asli",
            author_name="Yesyurun Nitaneel Rasi",
            faculty="PERPUSTAKAAN SERPONG",
            original_filename="Skripsi_Asli.pdf",
            file_size_bytes=len(orig_pdf),
            page_count=2,
            word_count=len(tokens),
            char_count=len(raw_text),
            sha256_hash="c" * 64,
            submitted_at=datetime(2026, 6, 12, 9, 0, tzinfo=UTC),
            raw_text=raw_text,
            metrics=metrics,
            filters=FilterConfig(),
            forensic_flags=(),
            verify_url="http://localhost:3000/verify/VK-OVL-0001",
            original_pdf_bytes=orig_pdf,
        )
    )
    reader = PdfReader(io.BytesIO(pdf_bytes))
    # 3 front-matter pages + 2 preserved original PDF pages = 5 pages total
    assert len(reader.pages) == 5
    last_text = reader.pages[-1].extract_text() or ""
    assert "Halaman kedua naskah asli mahasiswa" in last_text
    assert "Page 5 of 5 - Integrity Submission" in last_text
    assert "trn:oid:::3618:142762846" in last_text


def test_turnitin_1_to_1_digital_receipt_pdf() -> None:
    pdf_bytes = generate_digital_receipt_pdf(
        DigitalReceiptPdfInput(
            numeric_submission_id=2695598485,
            receipt_code="VK-RCPT-9999",
            author_name="Raka Pratama",
            title="Skripsi Uji Digital Receipt",
            faculty="Universitas Nusantara",
            original_filename="Skripsi_Uji.pdf",
            file_size_bytes=24576,
            page_count=4,
            word_count=1240,
            char_count=8420,
            similarity_index_pct=21,
            unfiltered_similarity_pct=25,
            excluded_source_count=1,
            deposit_policy="NO_REPOSITORY",
            sha256_hash="b" * 64,
            submitted_at=datetime(2026, 12, 8, 18, 18),
            verify_url="http://localhost:3000/verify/VK-RCPT-9999",
        )
    )
    assert pdf_bytes.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    full_text = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "Digital Receipt" in full_text
    assert "2695598485" in full_text
    assert "trn:oid:::3618:2695598485" in full_text
    assert "VK-RCPT-9999" in full_text
    assert "NO_REPOSITORY" in full_text
    assert "Unfiltered baseline: 25%" in full_text
    assert "09-Dec-2026 01:18AM (UTC+0700)" in full_text


def test_mode_b_pypdfium2_finds_highlight_boxes_without_agpl() -> None:
    from turnitin_pdf.manuscript_renderer import find_pdf_highlight_boxes

    orig_buf = io.BytesIO()
    c = rl_canvas.Canvas(orig_buf)
    c.setFont("Helvetica", 11)
    c.drawString(
        72,
        720,
        "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten",
    )
    c.save()
    orig_pdf = orig_buf.getvalue()

    boxes_by_page = find_pdf_highlight_boxes(
        orig_pdf,
        [("Pendekatan berbasis k-gram dan algoritma Winnowing", 1)],
    )
    assert 0 in boxes_by_page
    assert len(boxes_by_page[0]) >= 1
    x0, y0, x1, y1, rank = boxes_by_page[0][0]
    assert rank == 1
    assert x1 > x0 >= 65.0
    assert y1 > y0 >= 700.0


def test_docx_to_pdf_converter_guards_and_libreoffice_path(
    monkeypatch: object,
) -> None:
    import subprocess
    from pathlib import Path

    from turnitin_pdf import docx_converter

    # Disabled or non-ZIP bytes fail closed without running subprocesses
    assert docx_converter.convert_docx_bytes_to_pdf_bytes(b"not a zip", enabled=True) is None
    assert docx_converter.convert_docx_bytes_to_pdf_bytes(b"PK\x03\x04fake", enabled=False) is None

    # Mock LibreOffice headless converting temp DOCX -> valid PDF bytes
    fake_pdf_buf = io.BytesIO()
    c = rl_canvas.Canvas(fake_pdf_buf)
    c.drawString(72, 740, "Converted DOCX layout")
    c.save()
    fake_pdf = fake_pdf_buf.getvalue()

    mp = monkeypatch
    assert hasattr(mp, "setattr")
    mp.setattr(docx_converter, "_find_soffice_executable", lambda: "/usr/bin/soffice")

    def _fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        out_dir = Path(cmd[cmd.index("--outdir") + 1])
        src_file = Path(cmd[-1])
        (out_dir / f"{src_file.stem}.pdf").write_bytes(fake_pdf)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    mp.setattr(docx_converter.subprocess, "run", _fake_run)
    result = docx_converter.convert_docx_bytes_to_pdf_bytes(
        b"PK\x03\x04minimal-docx", enabled=True
    )
    assert result is not None
    assert result.startswith(b"%PDF-")

    # Failed subprocess returns None cleanly (graceful fallback to Mode A)
    docx_converter.clear_docx_pdf_cache()

    def _fail_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, "", "conversion failed")

    mp.setattr(docx_converter.subprocess, "run", _fail_run)
    assert (
        docx_converter.convert_docx_bytes_to_pdf_bytes(
            b"PK\x03\x04minimal-docx", enabled=True
        )
        is None
    )


def test_mode_a_preserves_math_greek_and_cover_shows_policy_and_citations_filter() -> None:
    raw_text = (
        "Abstrak\n"
        "Pengujian hipotesis menggunakan taraf signifikansi \u03b1=0.05 dan "
        "koefisien \u03b2-blending tanpa substitusi homoglyph.\n"
    )
    tokens = tokenize_document(raw_text)
    flags = detect_forensic_flags(raw_text)
    assert flags == []
    filters = FilterConfig(exclude_citations=True)
    metrics = compute_turnitin_metrics(len(tokens), [], filters)

    pdf_bytes = generate_turnitin_report_pdf(
        TurnitinReportPdfInput(
            numeric_submission_id=123456789,
            receipt_code="VK-MATH-01",
            title="Uji Simbol Matematika",
            author_name="Raka",
            faculty="Fakultas MIPA",
            original_filename="uji.txt",
            file_size_bytes=512,
            page_count=1,
            word_count=len(tokens),
            char_count=len(raw_text),
            sha256_hash="d" * 64,
            submitted_at=datetime(2026, 6, 12, 9, 0, tzinfo=UTC),
            raw_text=raw_text,
            metrics=metrics,
            filters=filters,
            forensic_flags=tuple(flags),
            verify_url="http://localhost:3000/verify/VK-MATH-01",
            deposit_policy="NO_REPOSITORY",
            ai_display_label="*%",
        )
    )
    reader = PdfReader(io.BytesIO(pdf_bytes))
    full_text = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "[U+03B1]" not in full_text
    assert "No Repository" in (reader.pages[0].extract_text() or "")
    overview = reader.pages[1].extract_text() or ""
    assert "Exclude citations" in overview
    assert "*%" in overview


def test_mode_b_places_rank_badges_in_left_margin_not_over_body_text() -> None:
    from turnitin_pdf.manuscript_renderer import _build_page_overlay_pdf

    # Simulated highlight starting in the MIDDLE of a line (x0 = 260pt)
    overlay = _build_page_overlay_pdf(
        page_w=612.0,
        page_h=792.0,
        page_num=4,
        total_pages=5,
        oid_str="trn:oid:::3618:142762846",
        highlight_boxes=[(260.0, 500.0, 420.0, 514.0, 6)],
    )
    # Inspect raw PDF content stream: badge rect must be in left margin (x < 36), never x=245
    reader = PdfReader(io.BytesIO(overlay))
    raw_stream = reader.pages[0].get_contents().get_data().decode("latin-1", errors="ignore")
    assert "245 " not in raw_stream
    assert "12 " in raw_stream


def test_turnitin_ai_writing_report_pdf_detected_and_masked() -> None:
    from ai_detector import AiHighlightSpan, apply_turnitin_ai_calibration
    from turnitin_pdf import TurnitinAiReportPdfInput, generate_turnitin_ai_report_pdf

    raw_text = (
        "Furthermore, this synthetic paragraph demonstrates uniform academic phrasing "
        "across multiple sentences for Turnitin AI report verification.\n\n"
        "Second paragraph providing additional qualifying prose context."
    )
    span = AiHighlightSpan(
        span_id="ai-001",
        char_start=0,
        char_end=135,
        word_count=18,
        probability=0.91,
        category="AI_GENERATED",
        text_excerpt=raw_text[:135],
        signals=("LLM Discourse Density",),
    )
    detected = apply_turnitin_ai_calibration(
        raw_ai_pct=42,
        ai_generated_pct=38,
        ai_paraphrased_pct=4,
        qualifying_word_count=450,
        total_word_count=480,
        language="en",
        provider="verikarya-stylometric-v1",
        signals={"burstiness_cv": 0.12},
        candidate_spans=[span],
    )
    pdf_det = generate_turnitin_ai_report_pdf(
        TurnitinAiReportPdfInput(
            numeric_submission_id=142762846,
            receipt_code="VK-AI-001",
            title="Skripsi Uji AI Report",
            author_name="Raka Pratama",
            faculty="PERPUSTAKAAN SERPONG",
            original_filename="Skripsi.pdf",
            file_size_bytes=120_000,
            page_count=4,
            word_count=480,
            char_count=len(raw_text),
            sha256_hash="e" * 64,
            submitted_at=datetime(2026, 6, 12, 9, 0, tzinfo=UTC),
            raw_text=raw_text,
            ai_result=detected,
            verify_url="http://localhost:3000/verify/VK-AI-001",
        )
    )
    assert pdf_det.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf_det))
    assert len(reader.pages) >= 3
    p2 = reader.pages[1].extract_text() or ""
    assert "42% detected as AI" in p2
    assert "AI Writing Overview" in p2

    masked = apply_turnitin_ai_calibration(
        raw_ai_pct=12,
        ai_generated_pct=12,
        ai_paraphrased_pct=0,
        qualifying_word_count=450,
        total_word_count=480,
        language="id",
        provider="verikarya-stylometric-v1",
        signals={},
        candidate_spans=[span],
    )
    pdf_mask = generate_turnitin_ai_report_pdf(
        TurnitinAiReportPdfInput(
            numeric_submission_id=142762846,
            receipt_code="VK-AI-002",
            title="Skripsi Uji AI Masked",
            author_name="Raka Pratama",
            faculty="PERPUSTAKAAN SERPONG",
            original_filename="Skripsi.pdf",
            file_size_bytes=120_000,
            page_count=4,
            word_count=480,
            char_count=len(raw_text),
            sha256_hash="f" * 64,
            submitted_at=datetime(2026, 6, 12, 9, 0, tzinfo=UTC),
            raw_text=raw_text,
            ai_result=masked,
            verify_url="http://localhost:3000/verify/VK-AI-002",
        )
    )
    reader_m = PdfReader(io.BytesIO(pdf_mask))
    p2_m = reader_m.pages[1].extract_text() or ""
    assert "*% detected as AI" in p2_m

