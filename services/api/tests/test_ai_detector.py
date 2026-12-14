"""TDD tests for Turnitin 2026 calibrated AI Writing Detection package."""

from __future__ import annotations

import asyncio
import json

import httpx
from ai_detector import (
    AiProviderConfig,
    analyze_ai_writing,
    detect_ai_writing_async,
)


def _human_academic_prose_id() -> str:
    """Natural Indonesian human thesis prose with varied cadence and field notes."""
    return (
        "Pada hari Selasa tanggal 14 Maret, kami turun langsung ke ruang server "
        "gedung B lantai tiga untuk mengukur suhu rak penyimpanan. Hasilnya cukup "
        "mengejutkan. Kipas pendingin nomor dua mati sejak semalam, jadi angka "
        "termometer melonjak ke 38 derajat Celsius!\n\n"
        "Pak Budi, teknisi jaringan yang sudah bekerja sebelas tahun di kampus, "
        "langsung memutus kabel daya cadangan lalu mengganti modul kipas dengan "
        "stok lama dari gudang belakang. Prosesnya tidak mulus karena baut pengunci "
        "sudah berkarat dan harus dibuka pakai tang jepit. Setelah empat puluh "
        "menit, suhu perlahan turun lagi ke 24 derajat. Catatan lapangan ini kami "
        "pakai untuk merevisi estimasi waktu henti yang sebelumnya terlalu optimis.\n\n"
        "Di bab berikutnya, wawancara dengan tujuh belas mahasiswa tingkat akhir "
        "memperlihatkan pola yang berbeda jauh dari dugaan awal dosen pembimbing. "
        "Sebagian besar responden tidak pernah memakai komputer perpustakaan; mereka "
        "lebih sering mengetik naskah di kafe dekat stasiun atau di kamar kos lewat "
        "laptop pinjaman. Dua orang bahkan menulis draf awal di ponsel saat naik "
        "kereta komuter pagi hari karena jadwal magang mereka padat.\n\n"
        "Ketika kami cek log unggahan semester lalu, lonjakan trafik justru terjadi "
        "pukul 23.15 sampai 01.40 WIB menjelang tenggat revisi sidang. Artinya, "
        "jadwal pemeliharaan basis data pukul 00.00 yang dipakai tim TI selama ini "
        "keliru besar dan memutus sesi unggah ratusan mahasiswa. Rekomendasi kami "
        "sederhana saja: geser jendela perawatan ke hari Minggu pukul 06.00 pagi, "
        "tambahkan antrean ulang otomatis di sisi peramban, dan kirim notifikasi "
        "peringatan dua jam sebelum server dimatikan. Jika langkah praktis ini "
        "dijalankan, keluhan berkas rusak bisa ditekan tanpa beli server baru.\n\n"
        "Sebagai pembanding tambahan, kami juga menanyakan kebiasaan penyimpanan "
        "draf di Google Drive versus flashdisk. Sembilan responden mengaku pernah "
        "kehilangan satu bab penuh gara-gara lupa menyinkronkan folder lokal. "
        "Data mentah kuesioner dan transkrip obrolan singkat kami lampirkan utuh "
        "pada Lampiran C agar pembaca bisa memeriksa kutipan asli responden.\n\n"
        "Menjelang akhir bulan April, kami kembali lagi ke perpustakaan bersama "
        "dua asisten laboratorium untuk menguji perbaikan yang sudah dipasang. "
        "Hasil uji beban kecil memperlihatkan waktu tunggu unggahan turun dari "
        "empat belas detik menjadi tiga detik saja. Tidak ada lagi mahasiswa yang "
        "mengeluh halaman membeku saat mengunggah berkas revisi malam hari.\n"
    )


def _synthetic_llm_prose_en() -> str:
    """Characteristic uniform-cadence LLM-generated English academic prose."""
    return (
        "Furthermore, the comprehensive evolution of modern educational landscapes "
        "underscores the pivotal importance of adopting robust collaborative digital "
        "frameworks in contemporary institutions. Moreover, leveraging innovative "
        "technological ecosystems facilitates seamless knowledge exchange among "
        "diverse learners across multiple academic disciplines. Additionally, "
        "implementing structured pedagogical methodologies enables institutions to "
        "enhance student engagement while cultivating sustainable learning outcomes.\n\n"
        "Furthermore, the strategic integration of gamified token economies "
        "demonstrates a transformative paradigm for fostering active participation "
        "within structured academic environments. Moreover, empirical evaluations "
        "underscore how transparent incentive architectures effectively streamline "
        "collaborative workflows and elevate overall institutional performance. "
        "Additionally, the synergy between peer mentoring and digital repositories "
        "provides a holistic foundation for advancing educational excellence.\n\n"
        "Furthermore, ensuring transactional integrity within scalable web-based "
        "platforms requires meticulous attention to architectural resilience and "
        "deterministic concurrency mechanisms. Moreover, adopting comprehensive "
        "validation protocols mitigates operational vulnerabilities while optimizing "
        "system reliability across high-demand operational scenarios. Additionally, "
        "establishing clear governance frameworks empowers administrators to sustain "
        "long-term platform scalability and institutional accountability.\n\n"
        "In conclusion, it is worth noting that the holistic orchestration of "
        "collaborative learning tools represents a crucial milestone in modern "
        "educational transformation. Furthermore, these multifaceted innovations "
        "seamlessly bridge traditional instructional gaps while empowering students "
        "to thrive in an increasingly interconnected digital realm. Moreover, "
        "future research should delve into predictive analytics to further elevate "
        "the efficacy and adaptability of these comprehensive digital ecosystems.\n\n"
        "Furthermore, establishing transparent algorithmic accountability remains "
        "essential for safeguarding institutional trust across modern higher "
        "education landscapes. Moreover, comprehensive validation mechanisms "
        "facilitate seamless compliance with contemporary governance frameworks "
        "while fostering equitable learning pathways. Additionally, leveraging "
        "robust multi-layered assessment infrastructures empowers educators to "
        "cultivate authentic scholarly rigor without compromising operational "
        "efficiency across diverse academic cohorts.\n\n"
        "Furthermore, the continual refinement of interactive digital ecosystems "
        "underscores the transformative role of adaptive feedback loops in "
        "sustaining long-term learner motivation. Moreover, integrating holistic "
        "analytics dashboards streamlines administrative oversight while enabling "
        "faculty members to identify emerging pedagogical bottlenecks proactively. "
        "Additionally, prioritizing resilient architectural foundations guarantees "
        "consistent service availability during peak academic submission periods.\n"
    )


def test_short_text_below_300_words_returns_turnitin_unavailable() -> None:
    short = (
        "Ini adalah paragraf pendek akademis yang hanya memiliki "
        "dua puluh kata saja untuk pengujian batas minimum Turnitin."
    )
    res = analyze_ai_writing(short)
    assert res.status == "UNAVAILABLE"
    assert res.overall_ai_pct is None
    assert res.display_label == "N/A"
    assert res.highlighted_spans == ()
    assert res.qualifying_word_count < 300


def test_human_prose_avoids_false_positive_detection() -> None:
    res = analyze_ai_writing(_human_academic_prose_id())
    assert res.qualifying_word_count >= 300
    assert res.status in ("CLEAN", "LOW_CONFIDENCE_MASKED")
    assert res.raw_ai_pct < 20
    assert res.highlighted_spans == ()
    if res.status == "LOW_CONFIDENCE_MASKED":
        assert res.display_label == "*%"
        assert res.overall_ai_pct is None
    else:
        assert res.display_label == "0%"
        assert res.overall_ai_pct == 0


def test_synthetic_llm_prose_is_detected_with_blue_spans() -> None:
    res = analyze_ai_writing(_synthetic_llm_prose_en())
    assert res.qualifying_word_count >= 300
    assert res.status == "DETECTED"
    assert res.overall_ai_pct is not None
    assert res.overall_ai_pct >= 20
    assert res.display_label == f"{res.overall_ai_pct}%"
    assert len(res.highlighted_spans) >= 2
    for sp in res.highlighted_spans:
        assert sp.char_end > sp.char_start
        assert sp.probability >= 0.55


def test_bibliography_and_pipe_tables_are_excluded_from_qualifying_prose() -> None:
    body = _synthetic_llm_prose_en()
    bib = (
        "\n\nDaftar Pustaka\n"
        "Author, A. (2024). Comprehensive Framework. DOI: 10.1000/test1\n" * 40
    )
    table = "\n\nKolom A | Kolom B | Kolom C\nNilai 1 | Nilai 2 | Nilai 3\n" * 15
    res_body = analyze_ai_writing(body)
    res_with_extras = analyze_ai_writing(body + table + bib)
    # Qualifying word count should not inflate by hundreds of bibliography/table words
    assert abs(res_with_extras.qualifying_word_count - res_body.qualifying_word_count) < 40


def test_commercial_provider_pangram_adapter_and_turnitin_asterisk_masking() -> None:
    text = _human_academic_prose_id()

    async def _handler(request: httpx.Request) -> httpx.Response:
        assert "pangram" in request.url.host
        return httpx.Response(
            200,
            json={
                "ai_likelihood": 0.14,
                "fraction_ai": 0.14,
                "fraction_ai_assisted": 0.0,
                "windows": [],
            },
        )

    transport = httpx.MockTransport(_handler)
    cfg = AiProviderConfig(provider="pangram", pangram_api_key="test-key-123")
    res, warnings = asyncio.run(
        detect_ai_writing_async(
            text,
            config=cfg,
            enable_live=True,
            transport=transport,
            skip_ssrf_dns_for_test=True,
        )
    )
    assert warnings == []
    assert res.provider == "pangram"
    # 14% MUST be masked to *% with zero highlights per official Turnitin 2026 rule
    assert res.raw_ai_pct == 14
    assert res.status == "LOW_CONFIDENCE_MASKED"
    assert res.overall_ai_pct is None
    assert res.display_label == "*%"
    assert res.highlighted_spans == ()


def test_commercial_provider_failure_falls_back_gracefully_to_local() -> None:
    text = _synthetic_llm_prose_en()

    async def _failing_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, content=json.dumps({"error": "upstream down"}).encode())

    transport = httpx.MockTransport(_failing_handler)
    cfg = AiProviderConfig(provider="sapling", sapling_api_key="test-key-456")
    res, warnings = asyncio.run(
        detect_ai_writing_async(
            text,
            config=cfg,
            enable_live=True,
            transport=transport,
            skip_ssrf_dns_for_test=True,
        )
    )
    assert res.provider == "verikarya-stylometric-v2"
    assert res.status == "DETECTED"
    assert len(warnings) == 1
    assert "sapling" in warnings[0].lower()
