"""TDD tests for Phase 3: Bilingual Snowball L1 Aligner, Semantic Hook, & AI Detector v2."""

from __future__ import annotations

import io
import time

from pypdf import PdfReader
from similarity_core import (
    CorpusCandidate,
    align_document_against_corpus,
    detect_document_zones,
    tokenize_document,
)


def test_bilingual_snowball_stemmer_handles_indonesian_and_english_fast() -> None:
    from similarity_core.stemming import CachedBilingualStemmer

    stemmer = CachedBilingualStemmer()
    # Indonesian active/passive/nominal inflections collapse to shared root
    assert stemmer.stem("menggunakan", "id") == stemmer.stem("digunakan", "id")
    assert stemmer.stem("menggunakan", "id") == stemmer.stem("penggunaan", "id")
    assert stemmer.stem("pengembangan", "id") == stemmer.stem("dikembangkan", "id")
    assert stemmer.stem("penelitian", "id") == stemmer.stem("meneliti", "id")

    # English inflections collapse
    assert stemmer.stem("developing", "en") == stemmer.stem("developed", "en")
    assert stemmer.stem("implementing", "en") == stemmer.stem("implemented", "en")

    # Short tokens & stopwords preserved safely
    assert stemmer.stem("dan", "id") == "dan"
    assert stemmer.stem("the", "en") == "the"

    # Throughput check: 25,000 tokens must stay well under 250ms
    vocab = [
        "penelitian", "menggunakan", "pengembangan", "implementasi", "mahasiswa",
        "berkelanjutan", "sistem", "informasi", "akademik", "universitas",
        "developing", "algorithms", "distributed", "verification", "methodology",
    ]
    sample = [vocab[i % len(vocab)] for i in range(25_000)]
    t0 = time.perf_counter()
    out = stemmer.stem_tokens(sample, "mixed")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert len(out) == 25_000
    assert elapsed_ms < 250.0


def test_aligner_detects_indonesian_inflected_near_verbatim_and_semantic_hook() -> None:
    # Candidate uses active verbs; submission rewrites every verb/noun with passive affixes
    # so zero exact 4-word contiguous n-grams overlap, yet stemmed L1 MUST catch it!
    cand_text = (
        "Penelitian ini menggunakan metode pengembangan aplikasi berbasis web "
        "untuk meningkatkan efisiensi pengelolaan data perpustakaan perguruan tinggi."
    )
    sub_text = (
        "Abstrak singkat naskah uji. "
        "Meneliti karya digunakan metodologi dikembangkan aplikasi berbasis jaringan "
        "bagi peningkatan efisiensi mengelola data perpustakaan perguruan tinggi. "
        "Kalimat penutup independen yang membahas jadwal ujian akhir semester."
    )
    cand = CorpusCandidate(
        corpus_id="c-morph-id",
        title="Skripsi Perpustakaan Digital",
        domain="eprints.kampus.ac.id",
        source_category="PUBLICATION",
        source_url="https://eprints.kampus.ac.id/44",
        full_text=cand_text,
    )
    tokens = tokenize_document(sub_text)
    zones = detect_document_zones(sub_text, tokens)
    spans = align_document_against_corpus(
        sub_text, tokens, zones, [cand], min_match_words=5
    )

    assert len(spans) >= 1
    hit = spans[0]
    assert hit.match_layer in ("L1_NEAR_VERBATIM", "L2_PARAPHRASE")
    assert hit.word_count >= 5
    assert sub_text[hit.doc_char_start : hit.doc_char_end] == hit.matched_text

    # Optional pluggable semantic matcher hook supports L3_CROSS_LINGUAL
    def _mock_semantic_matcher(
        doc_sents: list[tuple[int, int, str]],
        cand_obj: CorpusCandidate,
    ) -> list[tuple[int, int, float, str, str]]:
        # Return (doc_tok_start, doc_tok_end, score, excerpt, layer)
        if doc_sents:
            ds, de, _ = doc_sents[-1]
            return [(ds, de, 0.89, "Cross-lingual reference excerpt.", "L3_CROSS_LINGUAL")]
        return []

    spans_sem = align_document_against_corpus(
        sub_text,
        tokens,
        zones,
        [cand],
        min_match_words=5,
        semantic_matcher=_mock_semantic_matcher,
    )
    assert any(s.match_layer == "L3_CROSS_LINGUAL" for s in spans_sem)


def test_ai_detector_v2_avoids_formal_indonesian_false_positives_and_labels_heuristic() -> None:
    from ai_detector import analyze_ai_writing
    from ai_detector.router import segment_paragraphs_by_language

    # Formal pre-2022 Indonesian thesis prose (dense affixes, normal conjunctions, NO anecdotes)
    formal_human_id = (
        "Perkembangan sistem informasi akuntansi pada instansi pemerintahan daerah menuntut "
        "ketelitian pencatatan transaksi keuangan sesuai peraturan menteri dalam negeri. "
        "Pengelolaan anggaran berbasis akrual yang diberlakukan sejak tahun 2015 menimbulkan "
        "perubahan prosedur verifikasi dokumen pertanggungjawaban di tingkat satuan kerja. "
        "Oleh karena itu, ketepatan klasifikasi kode rekening menjadi faktor penentu kualitas "
        "laporan realisasi anggaran semesteran yang diperiksa oleh inspektorat daerah.\n\n"
        "Berdasarkan hasil penelusuran dokumen tahun anggaran 2018 hingga 2020 pada Dinas "
        "Pendapatan Daerah Kabupaten Sleman, ditemukan 14 jenis keterlambatan pelaporan bendahara "
        "pengeluaran pembantu. Selain itu, perbedaan format rekapitulasi antara aplikasi kas "
        "daerah dan buku pembantu pajak menyebabkan selisih saldo sementara sebesar Rp 12.450.000 "
        "yang baru dapat direkonsiliasi pada pekan kedua bulan berikutnya. Kondisi tersebut "
        "memperlambat penyusunan neraca konsolidasi triwulan pertama.\n\n"
        "Metodologi penelitian menggunakan pendekatan deskriptif kualitatif dengan teknik "
        "triangulasi sumber dokumen anggaran, observasi alur otorisasi surat perintah membayar, "
        "serta pengujian kepatuhan pencatatan aset tetap. Pengumpulan data berlangsung selama "
        "tiga bulan kalender akademik menggunakan instrumen daftar periksa audit internal yang "
        "disusun mengacu pada Standar Akuntansi Pemerintahan berbasis akrual nomor 71 tahun 2010. "
        "Seluruh temuan dikelompokkan berdasarkan tingkat materialitas penyimpangan prosedur.\n\n"
        "Pengujian validitas rancangan perbaikan prosedur menunjukkan penurunan kesalahan "
        "penginputan nomor bukti kas dari 9,4 persen menjadi 2,1 persen pada uji coba terbatas "
        "terhadap 420 transaksi belanja barang dan jasa. Pengurangan tersebut dicapai melalui "
        "validasi silang nomor faktur sebelum persetujuan pejabat pembuat komitmen diterbitkan. "
        "Dengan demikian, pengendalian preventif pada tahap entri awal terbukti lebih hemat biaya "
        "dibandingkan koreksi jurnal penyesuaian di akhir tahun buku.\n\n"
        "Keterbatasan penelitian ini terletak pada cakupan sampel yang hanya melibatkan tiga "
        "unit pelaksana teknis dinas sehingga belum merepresentasikan kompleksitas transaksi "
        "badan layanan umum daerah rumah sakit. Penelitian lanjutan disarankan menambahkan "
        "variabel kesiapan sumber daya manusia pengelola keuangan desa serta menguji integrasi "
        "antarmuka pelaporan pajak elektronik guna memperluas generalisasi empiris temuan.\n\n"
        "Evaluasi pascapenerapan pada triwulan kedua tahun anggaran berjalan memperlihatkan "
        "peningkatan ketepatan waktu penyampaian laporan pertanggungjawaban dari sebelas unit "
        "kerja yang dipantau secara berkala oleh bagian keuangan sekretariat daerah. Catatan "
        "reviu inspektorat mengenai ketidakcocokan kode akun belanja modal berkurang menjadi "
        "hanya dua temuan minor yang langsung diperbaiki sebelum batas akhir penyusunan laporan "
        "keuangan pemerintah daerah disampaikan kepada badan pemeriksa keuangan perwakilan.\n"
    )

    res_human = analyze_ai_writing(formal_human_id)
    assert res_human.provider == "verikarya-stylometric-v2"
    assert res_human.language == "id"
    assert res_human.qualifying_word_count >= 300
    assert res_human.status in ("CLEAN", "LOW_CONFIDENCE_MASKED")
    assert res_human.raw_ai_pct < 20
    assert res_human.highlighted_spans == ()
    assert "heuristik non-neural" in res_human.caveat_note.lower()

    # Paragraph-level language router detects mixed ID/EN paragraphs cleanly
    mixed_text = (
        "Penelitian ini mengkaji pengelolaan basis data akademik pada perguruan tinggi di Indonesia "
        "menggunakan pendekatan arsitektur layanan mikro secara terukur.\n\n"
        "This study investigates distributed database reliability across university repositories "
        "using deterministic indexing and multi-tenant row level security controls."
    )
    segs = segment_paragraphs_by_language(mixed_text)
    assert len(segs) == 2
    assert segs[0].language == "id"
    assert segs[1].language == "en"


def test_ai_report_pdf_discloses_heuristic_method_and_language() -> None:
    from datetime import UTC, datetime

    from ai_detector import analyze_ai_writing
    from turnitin_pdf import TurnitinAiReportPdfInput, generate_turnitin_ai_report_pdf

    text = (
        "Furthermore, the comprehensive evolution of modern educational landscapes underscores "
        "the pivotal importance of adopting robust collaborative digital frameworks across "
        "contemporary institutions. Moreover, leveraging innovative technological ecosystems "
        "facilitates seamless knowledge exchange among diverse learners globally. Additionally, "
        "implementing structured pedagogical methodologies enables institutions to cultivate "
        "sustainable learning outcomes across multifaceted academic paradigms.\n\n"
    ) * 6
    ai_res = analyze_ai_writing(text)
    assert ai_res.provider == "verikarya-stylometric-v2"

    pdf_bytes = generate_turnitin_ai_report_pdf(
        TurnitinAiReportPdfInput(
            numeric_submission_id=2600001234,
            receipt_code="VK-2026-TEST01",
            title="Uji Transparansi Laporan AI",
            author_name="Rina Wijaya",
            faculty="Fakultas Ilmu Komputer",
            original_filename="uji_ai.pdf",
            file_size_bytes=42_000,
            word_count=ai_res.total_word_count,
            char_count=len(text),
            sha256_hash="a" * 64,
            submitted_at=datetime.now(UTC),
            raw_text=text,
            ai_result=ai_res,
            verify_url="https://verikarya.local/verify/VK-2026-TEST01",
        )
    )
    reader = PdfReader(io.BytesIO(pdf_bytes))
    extracted = "\n".join((p.extract_text() or "") for p in reader.pages)
    assert "verikarya-stylometric-v2" in extracted
    assert "Heuristik Non-Neural" in extracted
