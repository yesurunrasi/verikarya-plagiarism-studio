"""Unit tests for packages/similarity_core domain invariants."""

from __future__ import annotations

from similarity_core import (
    CorpusCandidate,
    FilterConfig,
    align_document_against_corpus,
    classify_match_group,
    compute_turnitin_metrics,
    compute_winnowing_hashes,
    detect_document_zones,
    detect_forensic_flags,
    fold_confusables,
    merge_token_intervals,
    tokenize_document,
    union_word_count,
)


def test_forensic_homoglyph_and_zero_width_detection() -> None:
    raw = "Dalam metodologi\u0430 penelitian\u200b modern digunakan sistem audit."
    flags = detect_forensic_flags(raw)
    types = {f.flag_type for f in flags}
    assert "HOMOGLYPH" in types
    assert "ZERO_WIDTH" in types
    assert "metodologia" in fold_confusables(raw)


def test_interval_union_never_double_counts_overlapping_sources() -> None:
    assert merge_token_intervals([(0, 10), (5, 15), (20, 25)]) == [(0, 15), (20, 25)]
    assert union_word_count([(0, 10), (0, 10), (2, 8)]) == 10


def test_winnowing_is_deterministic() -> None:
    text = (
        "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten "
        "mendeteksi salinan leksikal."
    )
    tokens = tokenize_document(text)
    h1 = compute_winnowing_hashes(tokens, k=5, window=4)
    h2 = compute_winnowing_hashes(tokens, k=5, window=4)
    assert h1 == h2
    assert len(h1) > 0


def test_match_groups_and_realtime_filter_recalculation() -> None:
    assert classify_match_group(is_quote=False, has_citation=False) == "not_cited"
    assert classify_match_group(is_quote=False, has_citation=True) == "missing_quotes"
    assert classify_match_group(is_quote=True, has_citation=False) == "missing_citation"
    assert classify_match_group(is_quote=True, has_citation=True) == "cited_quoted"

    doc_text = (
        "Abstrak\n"
        "Sistem deteksi kemiripan dokumen menggunakan algoritma Winnowing secara "
        "deterministik untuk seluruh repositori kampus. "
        '"Integritas akademik tidak diukur semata dari angka persentase agregat '
        'melainkan transparansi kutipan ilmiah" (Santoso, 2024).\n\n'
        "Daftar Pustaka\n"
        "Schleimer, S., Wilkerson, D., & Aiken, A. (2003). Winnowing Local "
        "Algorithms for Document Fingerprinting ACM SIGMOD.\n"
    )
    tokens = tokenize_document(doc_text)
    zones = detect_document_zones(doc_text, tokens)
    candidates = [
        CorpusCandidate(
            corpus_id="c-pub-1",
            title="Winnowing Paper",
            domain="ieeexplore.ieee.org",
            source_category="PUBLICATION",
            source_url="https://ieeexplore.ieee.org",
            full_text=(
                "Sistem deteksi kemiripan dokumen menggunakan algoritma Winnowing "
                "secara deterministik untuk seluruh repositori kampus."
            ),
        ),
        CorpusCandidate(
            corpus_id="c-web-1",
            title="Overlap Mirror",
            domain="mirror.example.edu",
            source_category="INTERNET",
            source_url="https://mirror.example.edu",
            full_text=(
                "Sistem deteksi kemiripan dokumen menggunakan algoritma Winnowing "
                "secara deterministik untuk seluruh repositori kampus."
            ),
        ),
        CorpusCandidate(
            corpus_id="c-quote-1",
            title="SINTA Pedoman",
            domain="sinta.kemdikbud.go.id",
            source_category="PUBLICATION",
            source_url="https://sinta.kemdikbud.go.id",
            full_text=(
                "Integritas akademik tidak diukur semata dari angka persentase "
                "agregat melainkan transparansi kutipan ilmiah."
            ),
        ),
        CorpusCandidate(
            corpus_id="c-bib-1",
            title="ACM SIGMOD",
            domain="dl.acm.org",
            source_category="INTERNET",
            source_url="https://dl.acm.org",
            full_text=(
                "Schleimer, S., Wilkerson, D., & Aiken, A. (2003). Winnowing Local "
                "Algorithms for Document Fingerprinting ACM SIGMOD."
            ),
        ),
    ]

    spans = align_document_against_corpus(doc_text, tokens, zones, candidates)
    m_base = compute_turnitin_metrics(len(tokens), spans, FilterConfig())
    assert 0 < m_base.similarity_index_pct <= 100
    assert m_base.internet_sources_pct > 0
    assert m_base.publications_pct > 0
    # Overlapping source must be tracked without inflating overall similarity above 100%
    assert any(s.overlapping_sources for s in m_base.ranked_sources)
    # Turnitin All Sources parity: INTERNET beats PUBLICATION on tie,
    # so 100%-overlapped c-pub-1 must stay retained in all_sources as secondary
    all_ids = {s.corpus_id for s in m_base.all_sources}
    assert "c-pub-1" in all_ids
    secondary_pub = next(s for s in m_base.all_sources if s.corpus_id == "c-pub-1")
    assert secondary_pub.full_matched_words > 0
    assert secondary_pub.is_primary is False

    m_no_quotes = compute_turnitin_metrics(
        len(tokens), spans, FilterConfig(exclude_quotes=True)
    )
    assert m_no_quotes.matched_words < m_base.matched_words

    m_no_quotes_bib = compute_turnitin_metrics(
        len(tokens),
        spans,
        FilterConfig(exclude_quotes=True, exclude_bibliography=True),
    )
    assert m_no_quotes_bib.matched_words < m_no_quotes.matched_words

    # Exclude abstract parity
    m_no_abstract = compute_turnitin_metrics(
        len(tokens), spans, FilterConfig(exclude_abstract=True)
    )
    assert m_no_abstract.matched_words < m_base.matched_words

    # Exclude single span parity
    first_span_id = m_base.active_spans[0].span_id
    m_no_one_span = compute_turnitin_metrics(
        len(tokens),
        spans,
        FilterConfig(excluded_span_ids=frozenset({first_span_id})),
    )
    assert first_span_id not in {s.span_id for s in m_no_one_span.active_spans}
    assert m_no_one_span.matched_words <= m_base.matched_words

    # Exclude small match by percentage threshold
    m_pct_filter = compute_turnitin_metrics(
        len(tokens), spans, FilterConfig(exclude_small_match_pct=40)
    )
    assert m_pct_filter.matched_words < m_base.matched_words


def test_strict_utf8_txt_rejects_invalid_bytes() -> None:
    import pytest
    from similarity_core import DocumentParseError, parse_document_bytes

    with pytest.raises(DocumentParseError):
        parse_document_bytes(
            "broken.txt",
            b"\xff\xfe\x80\x81 invalid latin1 bytes that are not utf8 text",
        )


def test_anti_evasion_tokenization_preserves_greek_homoglyph_and_zero_width_words() -> None:
    # Greek alpha (\u03b1) and zero-width space (\u200b) inside words MUST fold before matching!
    raw = "Pendekatan metodologi\u03b1 deteksi\u200bplagiarisme secara deterministik."
    tokens = tokenize_document(raw)
    norms = [t.normalized for t in tokens]
    assert "metodologia" in norms
    assert "deteksiplagiarisme" in norms


def test_math_greek_symbols_do_not_trigger_homoglyph_false_positives() -> None:
    raw = (
        "Pengujian hipotesis memakai \u03b1=0.05, \u03b1-level, dan \u03b2-blending "
        "dengan parameter \u03c1 serta \u03b5 dalam persamaan regresi."
    )
    flags = detect_forensic_flags(raw)
    assert not any(f.flag_type == "HOMOGLYPH" for f in flags)


def test_markdown_and_pdf_microfont_hidden_text_detection() -> None:
    from reportlab.pdfgen import canvas
    from similarity_core import parse_document_bytes

    md_parsed = parse_document_bytes(
        "paper.md",
        b"# Abstrak\n\nPenelitian deteksi plagiarisme akademik secara deterministik.\n",
    )
    assert md_parsed.mime_type == "text/markdown"
    assert "deteksi plagiarisme" in md_parsed.text

    import io

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setFont("Helvetica", 11)
    c.drawString(72, 750, "Pendahuluan penelitian integritas karya ilmiah.")
    c.setFont("Helvetica", 0.8)
    c.drawString(72, 730, "hiddenevasiontokenmicrotext")
    c.save()

    pdf_parsed = parse_document_bytes("micro.pdf", buf.getvalue())
    assert any(f.flag_type == "HIDDEN_TEXT" for f in pdf_parsed.pdf_forensic_flags)


def test_docx_extraction_preserves_table_position_before_daftar_pustaka() -> None:
    import io

    from docx import Document as DocxDocument
    from similarity_core import parse_document_bytes

    doc = DocxDocument()
    doc.add_paragraph("LANDASAN TEORI")
    doc.add_paragraph("Paragraf pengantar penelitian terdahulu yang relevan.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Kesimpulan"
    table.cell(0, 1).text = "Ringkasan tabel riset terdahulu dalam Bab II."
    doc.add_paragraph("DAFTAR PUSTAKA")
    doc.add_paragraph(
        "Afdal, R. (2023). Sistem Informasi Bimbingan Konseling Berbasis Web."
    )
    buf = io.BytesIO()
    doc.save(buf)

    parsed = parse_document_bytes("skripsi.docx", buf.getvalue())
    idx_table = parsed.text.find("Ringkasan tabel riset terdahulu")
    idx_bib = parsed.text.find("DAFTAR PUSTAKA")
    assert 0 <= idx_table < idx_bib, "Table from Bab II must stay BEFORE DAFTAR PUSTAKA"


def test_extract_sections_recognizes_indonesian_skripsi_headings_and_rejects_noise() -> None:
    from similarity_core import extract_sections

    sample = (
        "ABSTRAK\n"
        "Ringkasan penelitian aplikasi bimbingan konseling.\n\n"
        "BAB 1 PENDAHULUAN Berisi latar belakang, rumusan masalah, tujuan, manfaat, "
        "dan sistematika penulisan.\n\n"
        "LANDASAN TEORI\n"
        "Kesimpulan | Penelitian ini menghasilkan sistem informasi BK berbasis web.\n\n"
        "Metodologi Pengembangan Sistem (SDLC Model Waterfall)\n"
        "Tahap analisis kebutuhan dilakukan bersama stakeholder sekolah.\n\n"
        "SIMPULAN DAN SARAN\n"
        "Aplikasi membantu guru BK mencatat sesi konseling.\n\n"
        "DAFTAR PUSTAKA\n"
        "Afdal, R. (2023). Web-Based Counseling Guidance Information System.\n"
    )
    sections = extract_sections(sample)
    titles = [str(s["title"]) for s in sections]
    assert "LANDASAN TEORI" in titles
    assert "SIMPULAN DAN SARAN" in titles
    assert not any("Berisi latar belakang" in t for t in titles)
    assert not any("|" in t for t in titles)
    assert not any("SDLC Model Waterfall" in t for t in titles)


def test_stratified_academic_queries_and_peer_collusion_matrix() -> None:
    from similarity_core import (
        PeerSubmissionDoc,
        compute_peer_collusion_pairs,
        extract_stratified_academic_queries,
    )

    doc_text = (
        "ABSTRAK\n"
        "Gamifikasi dalam manajemen tugas mahasiswa meningkatkan motivasi belajar.\n\n"
        "BAB I PENDAHULUAN\n"
        "Pengembangan aplikasi web menggunakan arsitektur microservices berbasis REST "
        "API untuk pelacakan proyek akhir (Pressman, 2020).\n\n"
        "BAB II LANDASAN TEORI\n"
        "Gamifikasi adalah penerapan elemen desain permainan dalam konteks non-permainan "
        "untuk meningkatkan keterlibatan pengguna secara berkelanjutan (Deterding, 2011).\n\n"
        "DAFTAR PUSTAKA\n"
        "Pressman, R. (2020). Software Engineering A Practitioner Approach.\n"
    )
    tokens = tokenize_document(doc_text)
    zones = detect_document_zones(doc_text, tokens)
    queries = extract_stratified_academic_queries(doc_text, tokens, zones)
    assert "scholarly" in queries and "wikipedia" in queries
    assert len(queries["scholarly"]) >= 2
    assert len(queries["wikipedia"]) >= 1

    # Peer collusion must detect shared body text while ignoring shared bibliography
    shared_body = (
        "Bab I Pendahuluan\n"
        "Implementasi sistem informasi manajemen inventaris gudang berbasis web "
        "memanfaatkan arsitektur layanan mikro dan basis data relasional untuk "
        "mempercepat audit stok harian secara akurat di seluruh cabang kampus.\n\n"
        "Daftar Pustaka\n"
        "Pressman, R. (2020). Software Engineering A Practitioner Approach.\n"
    )
    only_bib_same = (
        "Bab I Pendahuluan\n"
        "Analisis sentimen ulasan pelanggan transportasi daring memakai model bahasa "
        "ringan guna mengukur kepuasan layanan pada jam sibuk perkotaan.\n\n"
        "Daftar Pustaka\n"
        "Pressman, R. (2020). Software Engineering A Practitioner Approach.\n"
    )
    docs = [
        PeerSubmissionDoc(
            submission_id="sub-a",
            title="Skripsi Gudang A",
            author_name="Raka",
            raw_text=shared_body,
        ),
        PeerSubmissionDoc(
            submission_id="sub-b",
            title="Skripsi Gudang B",
            author_name="Dina",
            raw_text=shared_body,
        ),
        PeerSubmissionDoc(
            submission_id="sub-c",
            title="Skripsi Sentimen C",
            author_name="Bima",
            raw_text=only_bib_same,
        ),
    ]
    pairs = compute_peer_collusion_pairs(docs, min_similarity_pct=15)
    pair_ids = {(p.submission_a_id, p.submission_b_id) for p in pairs}
    assert ("sub-a", "sub-b") in pair_ids
    assert ("sub-a", "sub-c") not in pair_ids
    assert ("sub-b", "sub-c") not in pair_ids


def test_gapped_phrase_bridging_merges_two_near_verbatim_anchors() -> None:
    doc_text = (
        "Rekayasa sistem memakai metodologi Software Development Life Cycle "
        "beralur klasik Waterfall yang didukung penuh oleh arsitektur web."
    )
    cand_text = (
        "Penelitian menerapkan Software Development Life Cycle metode "
        "Waterfall yang didukung penuh oleh sistem informasi akademik."
    )
    tokens = tokenize_document(doc_text)
    zones = detect_document_zones(doc_text, tokens)
    cands = [
        CorpusCandidate(
            corpus_id="c-gap-1",
            title="Studi SDLC Waterfall",
            domain="media.neliti.com",
            source_category="INTERNET",
            source_url="https://media.neliti.com/1",
            full_text=cand_text,
        )
    ]
    spans = align_document_against_corpus(doc_text, tokens, zones, cands)
    assert len(spans) == 1
    assert spans[0].match_layer == "L1_NEAR_VERBATIM"
    assert spans[0].word_count >= 10
    assert "Software Development Life Cycle" in spans[0].matched_text
    assert "Waterfall yang didukung penuh oleh" in spans[0].matched_text


def test_stratified_queries_scale_for_large_thesis_and_include_methodology_anchors() -> None:
    from similarity_core import extract_stratified_academic_queries

    unique_paragraphs = [
        (
            f"Analisis modul akademik nomor {idx} membahas integrasi basis data relasional, "
            f"validasi transaksi escrow token ekonomi sesi {idx}, pelacakan kehadiran QR "
            f"serta pengujian fungsional antarmuka web responsif tahap {idx} (Author{idx}, 2024). "
            + (" ".join(f"variabel{idx}w{k}" for k in range(36)) + ". ")
        )
        for idx in range(1, 520)
    ]
    large_body = (
        "BAB 1 PENDAHULUAN\n"
        "Perkembangan teknologi informasi mendorong digitalisasi proses belajar.\n\n"
        "BAB 2 TINJAUAN PUSTAKA\n"
        "System Development Life Cycle adalah kerangka kerja pengembangan sistem.\n"
        "Black Box Testing merupakan metode pengujian fungsional perangkat lunak.\n\n"
        "BAB 4 IMPLEMENTASI DAN PENGUJIAN\n"
        "No | Skenario Pengujian | Input Data | Hasil Yang Diharapkan | Hasil Pengujian\n"
        + "\n".join(unique_paragraphs)
        + "\n\nBAB 5 PENUTUP\n"
        "Berdasarkan hasil analisis perancangan dan implementasi aplikasi web.\n\n"
        "DAFTAR PUSTAKA\n"
        "Pressman, R. (2020). Software Engineering A Practitioner Approach.\n"
    )
    tokens = tokenize_document(large_body)
    zones = detect_document_zones(large_body, tokens)
    queries = extract_stratified_academic_queries(large_body, tokens, zones)
    assert len(queries["scholarly"]) >= 26
    assert len(queries["scholarly"]) <= 32
    joined_q = " || ".join(queries["scholarly"]).lower()
    assert "skenario pengujian" in joined_q or "software development life cycle" in joined_q


def test_interval_union_sorts_by_post_subtraction_words_and_unique_ranks() -> None:
    from similarity_core.models import RawMatchSpan

    # Source A claims [0, 30) (30w). Source B overlaps [0, 22) + unique [30, 38)
    # (30w pre-subtraction, 8w post-subtraction). Source C has unique [40, 60) (20w).
    # Post-subtraction order MUST be A (30w, rank 1), C (20w, rank 2), B (8w, rank 3),
    # and secondary source D fully covered by A gets unique rank 4 in all_sources.
    spans = [
        RawMatchSpan(
            span_id="s-a",
            corpus_id="src-a",
            source_title="Primary A",
            source_domain="a.edu",
            source_category="INTERNET",
            source_url="https://a.edu/1",
            match_layer="L0_EXACT",
            match_group="not_cited",
            doc_char_start=0,
            doc_char_end=180,
            doc_token_start=0,
            doc_token_end=30,
            word_count=30,
            similarity_ratio=1.0,
            matched_text="a " * 30,
            source_excerpt="a " * 30,
            is_quote=False,
            is_bibliography=False,
            is_short_ref=False,
        ),
        RawMatchSpan(
            span_id="s-b1",
            corpus_id="src-b",
            source_title="Overlapped B",
            source_domain="b.edu",
            source_category="INTERNET",
            source_url="https://b.edu/1",
            match_layer="L0_EXACT",
            match_group="not_cited",
            doc_char_start=0,
            doc_char_end=132,
            doc_token_start=0,
            doc_token_end=22,
            word_count=22,
            similarity_ratio=1.0,
            matched_text="a " * 22,
            source_excerpt="a " * 22,
            is_quote=False,
            is_bibliography=False,
            is_short_ref=False,
        ),
        RawMatchSpan(
            span_id="s-b2",
            corpus_id="src-b",
            source_title="Overlapped B",
            source_domain="b.edu",
            source_category="INTERNET",
            source_url="https://b.edu/1",
            match_layer="L0_EXACT",
            match_group="not_cited",
            doc_char_start=181,
            doc_char_end=229,
            doc_token_start=30,
            doc_token_end=38,
            word_count=8,
            similarity_ratio=1.0,
            matched_text="b " * 8,
            source_excerpt="b " * 8,
            is_quote=False,
            is_bibliography=False,
            is_short_ref=False,
        ),
        RawMatchSpan(
            span_id="s-c",
            corpus_id="src-c",
            source_title="Unique C",
            source_domain="c.edu",
            source_category="PUBLICATION",
            source_url="https://c.edu/1",
            match_layer="L0_EXACT",
            match_group="not_cited",
            doc_char_start=230,
            doc_char_end=350,
            doc_token_start=40,
            doc_token_end=60,
            word_count=20,
            similarity_ratio=1.0,
            matched_text="c " * 20,
            source_excerpt="c " * 20,
            is_quote=False,
            is_bibliography=False,
            is_short_ref=False,
        ),
        RawMatchSpan(
            span_id="s-d",
            corpus_id="src-d",
            source_title="Secondary D",
            source_domain="d.edu",
            source_category="PUBLICATION",
            source_url="https://d.edu/1",
            match_layer="L0_EXACT",
            match_group="not_cited",
            doc_char_start=12,
            doc_char_end=168,
            doc_token_start=2,
            doc_token_end=28,
            word_count=26,
            similarity_ratio=1.0,
            matched_text="a " * 26,
            source_excerpt="a " * 26,
            is_quote=False,
            is_bibliography=False,
            is_short_ref=False,
        ),
    ]
    metrics = compute_turnitin_metrics(200, spans, FilterConfig())
    assert [s.corpus_id for s in metrics.ranked_sources] == ["src-a", "src-c", "src-b"]
    assert [s.rank for s in metrics.ranked_sources] == [1, 2, 3]
    all_ranks = [s.rank for s in metrics.all_sources]
    assert len(all_ranks) == len(set(all_ranks)) == 4
    assert all_ranks == [1, 2, 3, 4]


def test_single_toc_daftar_pustaka_heading_is_not_treated_as_bibliography() -> None:
    filler = (
        "Analisis perancangan aplikasi sistem informasi kampus berbasis web. " * 250
    )
    doc = (
        "DAFTAR ISI\n"
        "BAB I PENDAHULUAN\n"
        "DAFTAR PUSTAKA\n\n"
        "BAB I PENDAHULUAN\n"
        + filler
        + "\n\nBAB V PENUTUP\nKesimpulan akhir penelitian.\n\n"
    )
    tokens = tokenize_document(doc)
    zones = detect_document_zones(doc, tokens)
    assert not any(z.zone_type == "BIBLIOGRAPHY" for z in zones)


def test_collusion_filters_shared_template_boilerplate_and_reports_overlap_fields() -> None:
    from similarity_core import PeerSubmissionDoc, compute_peer_collusion_pairs

    template = (
        "Skripsi ini diajukan sebagai salah satu syarat memperoleh gelar sarjana "
        "komputer pada fakultas teknologi informasi universitas nusantara tahun "
        "akademik berjalan sesuai pedoman penulisan ilmiah. "
    )
    docs = [
        PeerSubmissionDoc(
            submission_id=f"sub-{i}",
            title=f"Skripsi {i}",
            author_name=f"Mhs {i}",
            raw_text=template
            + " ".join(f"eksperimen{i}token{j}" for j in range(120)),
        )
        for i in range(6)
    ]
    # All 6 share only the template boilerplate -> must NOT trigger false collusion
    pairs = compute_peer_collusion_pairs(docs, min_similarity_pct=10)
    assert pairs == []

    # Add two truly colluding documents sharing a 90-word unique body
    copied_body = " ".join(f"algoritmakolusiunik{k}" for k in range(90))
    docs.append(
        PeerSubmissionDoc(
            submission_id="sub-x",
            title="Skripsi X",
            author_name="X",
            raw_text=template + copied_body,
        )
    )
    docs.append(
        PeerSubmissionDoc(
            submission_id="sub-y",
            title="Skripsi Y",
            author_name="Y",
            raw_text=template + copied_body,
        )
    )
    pairs2 = compute_peer_collusion_pairs(docs, min_similarity_pct=20)
    assert len(pairs2) == 1
    assert pairs2[0].body_overlap_pct >= 50
    assert pairs2[0].matched_word_count >= 50



