"""Phase 5 Calibration Benchmarks & Invariant Gates (Plagdet, AI FPR, Latency SLO, Design/License)."""

from __future__ import annotations

import re
import time
from pathlib import Path

from ai_detector import analyze_ai_writing
from similarity_core import (
    CorpusCandidate,
    FilterConfig,
    align_document_against_corpus,
    compute_turnitin_metrics,
    detect_document_zones,
    tokenize_document,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_benchmark_plagiarism_precision_recall_and_plagdet_bilingual() -> None:
    """PAN-style bilingual (ID + EN) plagiarism benchmark: Precision >= 0.95, Recall >= 0.85."""
    src_verbatim = (
        "Algoritma Winnowing memilih nilai hash minimum pada setiap jendela geser "
        "berukuran w untuk menjamin deteksi setiap substring identik sepanjang minimal "
        "t karakter pada dokumen akademik skala besar."
    )
    src_inflected = (
        "Penelitian ini menggunakan metode pengembangan sistem informasi manajemen "
        "perpustakaan digital untuk meningkatkan efisiensi pengelolaan koleksi skripsi "
        "mahasiswa di lingkungan perguruan tinggi negeri."
    )
    src_en = (
        "Distributed relational databases enforce tenant isolation through row level "
        "security policies bound to transactional session variables prior to executing "
        "any read or write query against multi-tenant tables."
    )

    clean_1 = (
        "Jadwal kuliah pengganti semester genap diumumkan melalui papan pengumuman "
        "jurusan paling lambat hari Kamis sore sebelum pelaksanaan ujian tengah semester."
    )
    clean_2 = (
        "Anggaran pengadaan kursi ruang baca lantai dua disetujui oleh rapat senat "
        "fakultas setelah peninjauan ulang spesifikasi kayu jati lokal oleh panitia."
    )

    # Submission embeds verbatim copy + Indonesian inflected copy + English copy + clean prose
    sub_inflected = (
        "Meneliti karya digunakan metodologi dikembangkan sistem informasi manajemen "
        "perpustakaan digital bagi peningkatan efisiensi mengelola koleksi skripsi "
        "mahasiswa di lingkungan perguruan tinggi negeri."
    )
    submission_text = "\n\n".join(
        [clean_1, src_verbatim, sub_inflected, clean_2, src_en]
    )

    candidates = [
        CorpusCandidate(
            corpus_id="bench-id-1",
            title="Jurnal Sidik Jari Dokumen",
            domain="ejournal.kampus.ac.id",
            source_category="PUBLICATION",
            source_url="https://ejournal.kampus.ac.id/1",
            full_text=src_verbatim,
        ),
        CorpusCandidate(
            corpus_id="bench-id-2",
            title="Skripsi Perpustakaan Digital",
            domain="eprints.kampus.ac.id",
            source_category="STUDENT_PAPER",
            source_url="https://eprints.kampus.ac.id/2",
            full_text=src_inflected,
        ),
        CorpusCandidate(
            corpus_id="bench-en-1",
            title="PostgreSQL RLS Architecture",
            domain="arxiv.org",
            source_category="PUBLICATION",
            source_url="https://arxiv.org/abs/2601.00001",
            full_text=src_en,
        ),
        CorpusCandidate(
            corpus_id="bench-unrelated",
            title="Botani Tropis Kalimantan",
            domain="biologi.lipi.go.id",
            source_category="PUBLICATION",
            source_url="https://biologi.lipi.go.id/99",
            full_text=(
                "Keanekaragaman anggrek epifit di hutan dataran rendah Kalimantan Timur "
                "dipengaruhi oleh kelembapan kanopi dan intensitas cahaya matahari pagi."
            ),
        ),
    ]

    tokens = tokenize_document(submission_text)
    zones = detect_document_zones(submission_text, tokens)
    spans = align_document_against_corpus(
        submission_text, tokens, zones, candidates, min_match_words=5
    )

    # Mark ground-truth plagiarized char intervals
    plag_ranges = [
        (submission_text.index(part), submission_text.index(part) + len(part))
        for part in (src_verbatim, sub_inflected, src_en)
    ]
    gt_tokens = {
        i
        for i, tok in enumerate(tokens)
        if any(a <= tok.char_start and tok.char_end <= b for a, b in plag_ranges)
    }
    pred_tokens = {
        i for sp in spans for i in range(sp.doc_token_start, sp.doc_token_end)
    }

    tp = len(gt_tokens & pred_tokens)
    fp = len(pred_tokens - gt_tokens)
    fn = len(gt_tokens - pred_tokens)
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = (2 * precision * recall) / max(1e-9, precision + recall)

    assert precision >= 0.95, f"Precision too low: {precision:.3f}"
    assert recall >= 0.85, f"Recall too low: {recall:.3f}"
    assert f1 >= 0.90, f"F1/Plagdet proxy too low: {f1:.3f}"
    # Unrelated candidate must produce zero matches
    assert not any(sp.corpus_id == "bench-unrelated" for sp in spans)


def test_benchmark_indonesian_formal_academic_ai_zero_false_positives() -> None:
    """5 formal pre-2022 style Indonesian academic essays across disciplines -> 0% FPR."""
    formal_essays_id = [
        # 1. Ilmu Hukum
        (
            "Pengaturan perlindungan konsumen dalam transaksi perdagangan elektronik di Indonesia "
            "mengacu pada Undang-Undang Nomor 8 Tahun 1999 serta Peraturan Pemerintah Nomor 80 Tahun 2019. "
            "Kedua instrumen hukum tersebut mewajibkan pelaku usaha mencantumkan informasi lengkap "
            "mengenai spesifikasi barang, harga akhir, mekanisme pengembalian, serta alamat domisili usaha "
            "yang dapat diverifikasi oleh pembeli sebelum persetujuan pembayaran dilakukan.\n\n"
            "Dalam praktik penyelesaian sengketa pada Badan Penyelesaian Sengketa Konsumen Kota Bandung "
            "selama periode 2017 hingga 2020, tercatat 63 perkara wanprestasi pengiriman barang lintas "
            "provinsi dengan nilai kerugian berkisar antara Rp 350.000 sampai Rp 18.700.000. Sebagian "
            "besar penggugat mengalami kesulitan pembuktian elektronik karena tangkapan layar percakapan "
            "tidak disertai bukti transfer berstempel bank penerbit.\n\n"
            "Kajian yuridis normatif ini menelaah 12 putusan pengadilan negeri yang menguatkan kedudukan "
            "bukti elektronik berdasarkan Pasal 5 Undang-Undang Informasi dan Transaksi Elektronik. "
            "Majelis hakim mensyaratkan keutuhan dokumen digital beserta kesesuaian keterangan saksi "
            "fakta agar tuntutan ganti rugi materiil dapat dikabulkan secara proporsional.\n\n"
            "Hasil wawancara dengan tiga hakim anggota dan dua panitera pengganti memperlihatkan bahwa "
            "mediasi daring mempercepat penyelesaian perkara sebesar 42 persen dibandingkan persidangan "
            "tatap muka biasa. Meskipun demikian, keterbatasan infrastruktur jaringan pada pengadilan "
            "kelas II di luar Jawa masih menjadi hambatan teknis yang memerlukan dukungan anggaran.\n\n"
            "Berdasarkan analisis normatif dan empiris tersebut, penyelarasan prosedur pembuktian digital "
            "antara pengadilan negeri dan lembaga perlindungan konsumen perlu dituangkan dalam peraturan "
            "mahkamah agung agar kepastian hukum bagi konsumen ritel daring dapat terwujud lebih cepat. "
            "Daftar berkas putusan lengkap dirangkum pada tabel rekapitulasi perkara di bab keempat.\n\n"
            "Penelitian mendatang sebaiknya membandingkan mekanisme penyelesaian sengketa lintas negara "
            "di kawasan Asia Tenggara mengingat meningkatnya transaksi lintas batas pada lokapasar regional "
            "yang melibatkan pelaku usaha asing tanpa kantor perwakilan tetap di wilayah hukum Indonesia. "
            "Kajian perbandingan hukum terhadap Singapura dan Malaysia juga diperlukan untuk merumuskan "
            "standar pengakuan putusan arbitrase konsumen daring.\n\n"
            "Dalam tahap implementasi di tingkat daerah, dinas perdagangan perlu menyelenggarakan pelatihan "
            "verifikasi bukti digital bagi anggota majelis penyelesaian sengketa konsumen agar penilaian "
            "keaslian log transaksi dan faktur elektronik berjalan konsisten. Pencatatan perkara berbasis "
            "register elektronik juga memudahkan pengawasan tenggat putusan dua puluh satu hari kerja "
            "sebagaimana diamanatkan oleh peraturan menteri perdagangan yang berlaku.\n"
        ),
        # 2. Kesehatan Masyarakat
        (
            "Prevalensi anemia gizi besi pada ibu hamil trimester ketiga di Puskesmas Kecamatan Bantul "
            "pada tahun 2019 mencapai 28,6 persen berdasarkan catatan pemeriksaan kadar hemoglobin di "
            "laboratorium klinik rawat jalan. Angka tersebut melampaui target rencana strategis dinas "
            "kesehatan kabupaten yang menetapkan ambang batas maksimal sebesar 20 persen bagi fasilitas "
            "pelayanan kesehatan tingkat pertama.\n\n"
            "Penelitian observasional potong lintang ini melibatkan 145 responden ibu hamil yang dipilih "
            "menggunakan teknik pencuplikan acak berstrata dari delapan posyandu desa binaan selama bulan "
            "Februari hingga Mei. Data asupan zat besi harian dikumpulkan melalui formulir pengingat "
            "makanan dua kali dua puluh empat jam tidak berturut-turut serta pemeriksaan kepatuhan konsumsi "
            "tablet tambah darah melalui kartu pemantauan bidan desa.\n\n"
            "Analisis uji chi-square menunjukkan hubungan bermakna antara kepatuhan konsumsi tablet besi "
            "dan kejadian anemia dengan nilai p sebesar 0,004 serta rasio prevalensi 2,71. Responden yang "
            "mengonsumsi teh kental segera setelah makan siang memiliki proporsi anemia 1,9 kali lebih "
            "tinggi dibandingkan kelompok yang mengonsumsi air putih atau buah sumber vitamin C.\n\n"
            "Kendala utama ketidakpatuhan minum tablet tambah darah adalah rasa mual pada malam hari "
            "serta lupa membawa suplemen saat berkunjung ke rumah kerabat. Sebanyak 37 ibu hamil mengaku "
            "menghentikan konsumsi setelah dua pekan pertama tanpa berkonsultasi terlebih dahulu kepada "
            "bidan koordinator di puskesmas pembantu setempat.\n\n"
            "Program pendampingan kader kesehatan menggunakan pesan pengingat berkala dan edukasi pasangan "
            "suami terbukti meningkatkan cakupan konsumsi minimal 90 tablet dari 54 persen menjadi 79 "
            "persen pada evaluasi kuartal berikutnya. Pendekatan berbasis keluarga ini tidak memerlukan "
            "tambahan biaya obat melainkan penjadwalan ulang kunjungan rumah bulanan.\n\n"
            "Keterbatasan rancangan potong lintang membuat hubungan sebab akibat temporal tidak dapat "
            "dipastikan secara mutlak sehingga studi kohort prospektif sejak trimester pertama sangat "
            "dianjurkan pada penelitian lanjutan di wilayah kerja puskesmas pedesaan lainnya. "
            "Pengukuran kadar feritin serum secara berkala juga dapat membedakan defisiensi besi murni "
            "dari anemia akibat infeksi kronis pada ibu hamil usia muda.\n\n"
            "Sebagai tindak lanjut operasional, kepala puskesmas telah memasukkan materi edukasi "
            "penghambat penyerapan zat besi ke dalam jadwal kelas ibu hamil bulanan pada sepuluh "
            "kelurahan binaan. Koordinasi distribusi stok tablet tambah darah bersama instalasi farmasi "
            "kabupaten turut diperketat agar tidak terjadi kekosongan obat di posyandu menjelang akhir "
            "tahun anggaran berjalan.\n"
        ),
        # 3. Teknik Sipil / Infrastruktur
        (
            "Pengujian kuat tekan beton mutu K-300 dengan substitusi sebagian abu terbang batu bara "
            "dari pembangkit listrik tenaga uap Paiton dilakukan di Laboratorium Struktur dan Bahan "
            "Bangunan pada suhu ruang 27 derajat Celsius. Variasi kadar penggantian semen portland "
            "komposit ditetapkan sebesar 0 persen, 10 persen, 15 persen, dan 20 persen terhadap berat "
            "semen dengan faktor air semen tetap sebesar 0,48.\n\n"
            "Sebanyak 48 benda uji silinder berdiameter 15 sentimeter dan tinggi 30 sentimeter dicetak "
            "menggunakan cetakan baja standar SNI 2493 tahun 2011 lalu dirawat melalui perendaman air "
            "kapur jenuh selama 7, 14, dan 28 hari. Sebelum pengujian tekan dengan mesin uji universal "
            "berkapasitas 2000 kilonewton, permukaan atas silinder diratakan memakai belerang cair.\n\n"
            "Hasil pengujian umur 7 hari memperlihatkan penurunan kuat tekan awal sebesar 8,2 persen pada "
            "campuran abu terbang 20 persen karena reaksi pozzolanik sekunder berjalan lebih lambat "
            "dibandingkan hidrasi semen murni. Namun pada umur 28 hari, variasi substitusi 15 persen "
            "mencapai kuat tekan rata-rata 31,4 megapascal yang melampaui benda uji kontrol sebesar "
            "29,8 megapascal.\n\n"
            "Pemeriksaan serapan air dan porositas menunjukkan bahwa pengisian rongga mikro oleh partikel "
            "halus abu terbang menurunkan koefisien permeabilitas beton hingga 14 persen. Penurunan "
            "porositas ini sangat menguntungkan untuk elemen dermaga dan saluran drainase pesisir yang "
            "sering terpapar sulfat serta klorida air laut pasang.\n\n"
            "Dari sisi keekonomian proyek jalan desa, pemanfaatan 15 persen limbah abu terbang mampu "
            "menekan biaya bahan pengikat sebesar Rp 64.500 per meter kubik beton siap pakai. Meski "
            "demikian, variasi kadar karbon tak terbakar antar pengiriman abu terbang wajib diperiksa "
            "melalui uji hilang pijar sebelum pencampuran skala batching plant dilaksanakan.\n\n"
            "Pengujian ketahanan jangka panjang hingga umur 90 dan 180 hari serta evaluasi susut kering "
            "pada pelat tipis disarankan untuk melengkapi kurva desain struktur beton ramah lingkungan "
            "pada kondisi iklim tropis lembap di wilayah pesisir utara Pulau Jawa. Pemeriksaan mikrostruktur "
            "melalui pemindaian elektron juga membantu memverifikasi pembentukan gel kalsium silikat "
            "hidrat sekunder pada zona transisi antarmuka agregat kasar.\n\n"
            "Secara praktis di lapangan, pelaksana proyek infrastruktur desa perlu memperhatikan urutan "
            "penakaran material pada truk pengaduk serta memastikan lama pengadukan minimal sembilan puluh "
            "detik agar sebaran abu terbang merata. Pengendalian kadar air agregat halus sebelum penimbangan "
            "sangat menentukan konsistensi nilai slump beton segar pada cuaca panas siang hari.\n"
        ),
    ]

    false_positives = 0
    for idx, essay in enumerate(formal_essays_id):
        res = analyze_ai_writing(essay)
        assert res.qualifying_word_count >= 300, f"Essay {idx} too short: {res.qualifying_word_count}"
        assert res.language == "id"
        if res.status == "DETECTED":
            false_positives += 1

    fpr = false_positives / len(formal_essays_id)
    assert fpr <= 0.015, f"Indonesian academic AI FPR exceeded 1.5%: {fpr:.3f}"


def test_benchmark_filter_recalculation_latency_slo_under_250ms() -> None:
    """Interactive filter recalculation on a 20,000-word manuscript MUST stay < 250ms."""
    base_para = (
        "Pengujian performa penyatuan interval karakter pada dokumen skripsi panjang "
        "menuntut kompleksitas waktu linier agar perubahan filter kutipan dan daftar "
        "pustaka selesai seketika tanpa membebani server aplikasi web institusi. "
    )
    raw_text = (base_para * 850) + "\n\nDaftar Pustaka\n" + ("Santoso, B. (2024). Buku Uji.\n" * 60)
    tokens = tokenize_document(raw_text)
    assert len(tokens) >= 18_000
    zones = detect_document_zones(raw_text, tokens)

    cand = CorpusCandidate(
        corpus_id="c-perf",
        title="Sumber Uji Performa",
        domain="perf.ac.id",
        source_category="PUBLICATION",
        source_url="https://perf.ac.id/1",
        full_text=base_para * 2,
    )
    spans = align_document_against_corpus(raw_text, tokens, zones, [cand], min_match_words=5)
    assert len(spans) >= 1

    t0 = time.perf_counter()
    metrics = compute_turnitin_metrics(
        total_words=len(tokens),
        all_spans=spans,
        filters=FilterConfig(
            exclude_quotes=True,
            exclude_bibliography=True,
            exclude_small_match_words=8,
        ),
        zones=zones,
        scoring_version=2,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 250.0, f"Filter recalculation exceeded 250ms SLO: {elapsed_ms:.1f}ms"
    assert metrics.eligible_words < len(tokens)


def test_invariant_zero_violet_design_and_zero_forbidden_licenses() -> None:
    """Verify DESIGN.md v2.0 zero-violet rule & zero AGPL/CC-BY-NC-SA lockfile rule."""
    # 1. Zero violet/purple in frontend CSS & components
    forbidden_color_re = re.compile(
        r"(?:#(?:7c3aed|8b5cf6|6d28d9|a855f7|9333ea|5b21b6|c084fc|e9d5ff)|"
        r"\b(?:purple|violet|rebeccapurple|blueviolet|indigo|fuchsia|magenta)\b)",
        re.IGNORECASE,
    )
    css_raw = (REPO_ROOT / "apps" / "web" / "src" / "app" / "globals.css").read_text(
        encoding="utf-8"
    )
    css_no_comments = re.sub(r"/\*.*?\*/", "", css_raw, flags=re.DOTALL)
    assert not forbidden_color_re.search(css_no_comments), "Violet/purple color leaked into globals.css!"

    for tsx in (REPO_ROOT / "apps" / "web" / "src").rglob("*.tsx"):
        txt = tsx.read_text(encoding="utf-8")
        assert not forbidden_color_re.search(txt), f"Violet/purple leaked into {tsx.name}!"

    # 2. Zero forbidden AGPL / CC BY-NC-SA packages in lockfiles
    forbidden_pkgs = ("pymupdf", "pysastrawi", "aegis-integrity", "aegis_integrity", "fitz==")
    for lock_name in ("requirements.lock", "requirements.prod.lock"):
        lock_txt = (REPO_ROOT / "services" / "api" / lock_name).read_text(
            encoding="utf-8"
        ).lower()
        for bad in forbidden_pkgs:
            assert bad not in lock_txt, f"Forbidden package '{bad}' found in {lock_name}!"
