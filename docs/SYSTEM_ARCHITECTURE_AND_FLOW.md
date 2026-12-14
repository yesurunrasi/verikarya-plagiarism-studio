# Arsitektur Sistem End-to-End, PRD Flow, & Keputusan Tech Stack: VeriKarya v3.0 (Paritas Akurasi Mulfu & Turnitin)

- **Status Dokumen**: Rancangan Produksi Final (`v3.0.0` — Tahap Perancangan Selesai, Siap Review & Implementasi Bertahap)
- **Tanggal**: 11 Desember 2026
- **Workspace**: `.`
- **Dokumen Pendamping**:
  - [ENGINEERING_PLAN.md](../docs/ENGINEERING_PLAN.md) (Pilar 5 & 6: Peta Jalan Implementasi, Quality Gate, & Traceability Matrix)
  - [architecture-decision-matrix-v3.json](../docs/architecture-decision-matrix-v3.json) (Matriks Keputusan Kuantitatif P0: Skor `91,91/100`, `0` sensitivity flips)
  - Baseline v2.0 terdahulu: [01-RESEARCH-PRD-AND-GITHUB-ECOSYSTEM.md](../docs/01-RESEARCH-PRD-AND-GITHUB-ECOSYSTEM.md), [02-PRD-TURNITIN-SIMILARITY-PLATFORM.md](../docs/02-PRD-TURNITIN-SIMILARITY-PLATFORM.md), [03-ENGINEERING-PLAN-AND-ARCHITECTURE.md](../docs/03-ENGINEERING-PLAN-AND-ARCHITECTURE.md)
- **Konvensi Label Epistemik & Keputusan**:
  - `[KEBUTUHAN]`: Persyaratan eksplisit pengguna atau regulasi (`Permendikbudristek 39/2021`, `UU PDP 27/2022`).
  - `[KEPUTUSAN TEKNIS]`: Pilihan arsitektur/stack definitif yang ditetapkan arsitek utama berbasis bukti & trade-off.
  - `[ASUMSI]`: Asumsi operasional/bisnis yang perlu divalidasi sebelum rilis penuh.
  - `[Terverifikasi: ...]`, `[Kemungkinan: ...]`, `[Tidak Diketahui]`: Derajat kepastian faktual terhadap dokumentasi primer, registri paket (`PyPI`/`npm`), OSV.dev, atau audit langsung codebase.

---

## Bagian 0: Analisis Realitas Teknis — Mulfu.co, Manuru.id, CekPlagiat.id, Turnitin, & Akar Masalah VeriKarya Saat Ini

### 0.1 Mengapa Hasil 100% Identik Literal (1:1 Angka Persis) dengan Turnitin Web Mustahil Tanpa Lisensi Resmi Turnitin?

Secara teknis dan hukum, tidak ada mesin mandiri di luar Turnitin — termasuk **Mulfu.co** sendiri — yang dapat menjamin angka persentase kemiripan identik persis (`delta = 0%`) terhadap Turnitin kampus tanpa jalur integrasi resmi Turnitin. Penyebab strukturalnya ada tiga:

1. **Repositori Tertutup *Student Paper Repository* Turnitin**: Turnitin mengindeks miliaran karya mahasiswa lintas universitas global yang bersifat *private/contractual* dan tidak pernah dipublikasikan ke internet terbuka [Terverifikasi: https://developers.turnitin.com/turnitin-core-api]. Tidak ada *reverse engineering* atau *web scraping* yang sah secara hukum maupun andal secara operasional untuk mengakses korpus privat ini.
2. **Feed Teks Penuh Penerbit Berbayar (*Paywalled Publisher Agreements*)**: Turnitin/iThenticate memiliki kontrak *full-text indexing* langsung dengan penerbit jurnal berbayar (Crossref Similarity Check, Elsevier, Springer, Wiley, ProQuest) di luar dokumen Open Access.
3. **Pengakuan Terbuka Mulfu.co Sendiri**: Halaman resmi Mulfu menyatakan secara eksplisit bahwa **Mulfu Similarity Checker** adalah sistem pengecekan milik Mulfu sendiri, **bukan Turnitin**, membandingkan dokumen terhadap **jurnal, internet, dan repository**, dengan waktu proses **3–5 menit**, harga **Rp 4.500–5.000/cek** via QRIS/token, dan jaminan tidak masuk repositori [Terverifikasi: https://mulfu.co/services/plagiarism-checker]. Di blog resminya, Mulfu juga menulis secara jujur: *"Apakah hasilnya sama dengan Turnitin kampus? Jawaban yang jujur adalah 'bisa berbeda', karena setiap alat memakai database dan pengaturan yang berbeda. Hati-hati dengan layanan yang menjanjikan hasil identik."* [Terverifikasi: https://mulfu.co/blog/plagiarisme-cek-gratis-vs-berbayar-mana-yang-paling-worth-it].
4. **Fakta Kritis AI Writing Detection untuk Bahasa Indonesia**: Per akhir 2026, **Turnitin AI Writing Detection hanya mendukung 7 bahasa** (`English, Spanish, Japanese, Modern Standard Arabic, Dutch, German, Turkish`) dan **TIDAK mendukung Bahasa Indonesia** [Terverifikasi: https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report]. Demikian pula **Copyleaks AI Detection** (30 bahasa, tanpa `id`) [Terverifikasi: https://docs.copyleaks.com/reference/actions/miscellaneous/ai-detection-supported-languages] dan **Pangram Labs** (24 bahasa, tanpa `id`) [Terverifikasi: https://pangram.com/knowledge-hub/what-languages-does-pangram-work-on]. Sebaliknya, **GPTZero (`Model 3.5m` hingga `4.2m`)** dan **Originality.ai (`Model 5.0`)** secara resmi mendukung **Bahasa Indonesia** [Terverifikasi: https://support.gptzero.me/articles/1682612063-what-languages-does-gptzero-support] [Terverifikasi: https://help.originality.ai/en/article/multiple-languages-how-to-use-multi-language-ai-detection-13e5plo/].

### 0.2 Cara Kerja Nyata Layanan di Pasar Indonesia (Mulfu.co, Manuru.id, CekPlagiat.id)

| Layanan | Model Mesin Plagiarisme | Model Mesin AI Detector | SLA & Alur UX | Catatan Legalitas & Replikasi Arsitektur |
| :--- | :--- | :--- | :--- | :--- |
| **Mulfu.co** | **Mesin Mandiri (*Mulfu Similarity Checker*)**: Pencarian web + jurnal + repositori + filter kampus + PDF bertanda per halaman [Terverifikasi: https://mulfu.co/services/plagiarism-checker] | Layanan terpisah (non-Turnitin / multi-detector) [Kemungkinan: https://mulfu.co/services/plagiarism/ai] | 3–5 menit, batch <= 10 file (maks 50 MB / 800 hal.), Rp 4.500–5.000/cek via QRIS / token 30 hari | **100% legal & skalabel** — membangun mesin sendiri + korpus + web search API agar bebas ketergantungan akun Turnitin. |
| **Manuru.id** | **Multi-Engine**: Cek Turnitin + **Cek DrillBit** (API resmi DrillBit: jurnal & internet, no-repository) [Terverifikasi: https://manuru.id/services/cek-drillbit/order] | **Cek AI (GPTZero)** secara eksplisit untuk naskah skripsi Indonesia [Terverifikasi: https://manuru.id/services/gptzero/order] | Otomatis 24 jam, pemisahan pesanan Cek Plagiasi / DrillBit / GPTZero | Jalur **DrillBit API v1** & **GPTZero API** adalah jalur partner/developer resmi; jalur reseller slot akun Turnitin melanggar EULA Turnitin. |
| **CekPlagiat.id** | **Multi-Engine**: Turnitin & **DrillBit** 24 jam No Repository, garansi tidak masuk repositori, auto-hapus 14 hari [Terverifikasi: https://cekplagiat.id] | Terpisah / terintegrasi per paket | ~5 menit, login Google, mulai Rp 5.000/file | Pola UX cepat & transparansi retensi 14 hari sangat cocok ditiru, namun eksekusi Turnitin wajib melalui jalur **TCA v1 resmi** bagi tenant berlisensi, bukan *shared instructor bot*. |

### 0.3 Bukti Empiris Mengapa VeriKarya Saat Ini Jauh di Bawah Mulfu & Turnitin (Audit Codebase & SQLite)

Inspeksi langsung terhadap codebase eksisting dan basis data lokal `services/api/data/verikarya.db` menemukan bukti konkret: sebuah naskah skripsi Bahasa Indonesia nyata berukuran **29.485 kata** (`Skripsi_Final_Turnitin_Abstrak_Bab1-5_DenganDaftarPustaka_Compressed.docx`) yang dipindai 4 kali pada VeriKarya saat ini hanya menghasilkan skor **`1%` (`~221 kata` cocok di `10–17` span, `0%` Student Papers, dengan peringatan `HTTP 429` pada OpenAlex/Crossref)** [Terverifikasi: audit langsung codebase & SQLite 2026-12-11].

Enam akar masalah struktural yang menyebabkan kegagalan *recall* dan akurasi tersebut telah teridentifikasi hingga ke baris kode:

1. **Kelaparan Kueri & Nihilnya Pencarian Web Aktif**:
   - Di [winnowing.py](../packages/similarity_core/src/similarity_core/winnowing.py#L188-L192), anggaran kueri dibatasi `min(32, max(8, n_body // 850))` (hanya 1 kueri tiap ~850 kata / 3 halaman), dan `_ACADEMIC_ANCHOR_RE` ([winnowing.py](../packages/similarity_core/src/similarity_core/winnowing.py#L28-L37)) meng-hardcode frasa IT/SDLC/UML sehingga gagal menangkap jangkar bidang Hukum/Ekonomi/Kedokteran/Pendidikan.
   - Di [corpus_clients.py](../services/api/src/verikarya_api/infrastructure/corpus_clients.py#L57-L71), seluruh pencarian dikompres menjadi 3–4 kata kunci tanpa tanda kutip (`_compact_keywords`), dipangkas di `MAX_WEB_QUERIES = 10` dan `MAX_RETRIEVAL_SECONDS = 32.0` (`meta_deadline = 18s`), dan seluruh kunci API web (`brave`, `serper`, `tavily`) kosong secara default ([config.py](../services/api/src/verikarya_api/core/config.py#L60-L65)). Tanpa kunci API, CORE v3 langsung memicu `401/403` dan OpenAlex/Semantic Scholar langsung memicu *circuit breaker* `429`. Selain itu, `google_cse` ([corpus_clients.py](../services/api/src/verikarya_api/infrastructure/corpus_clients.py#L662-L701)) **resmi ditutup untuk pelanggan baru dan dimatikan Google per 1 Januari 2027** [Terverifikasi: https://developers.google.com/custom-search/v1/overview], sementara Semantic Scholar membawa lisensi non-komersial (`CC BY-NC`) yang melanggar syarat SaaS komersial.
2. **Jebakan *Abstract-Only* & Absennya Indeks Repositori Kampus Indonesia**:
   - Sebagian besar kecocokan Turnitin pada skripsi Indonesia berasal dari repositori kampus Indonesia berbasis **EPrints / DSpace / OJS 3** (`*.ac.id`), ekosistem repositori tugas akhir nasional **RAMA Kemdiktisaintek** (`223+` repositori kampus, `1,26 juta+` skripsi/tesis) dan portal jurnal **GARUDA Kemdiktisaintek** (`5,84 juta` artikel, `30.458` jurnal) [Terverifikasi: indeksasi publik RAMA/GARUDA & CORE API v3 https://api.core.ac.uk/docs/v3], katalog OAI-PMH **Neliti** (`oai_dc`) [Terverifikasi: dokumentasi OAI-PMH Neliti], serta cermin dokumen web (Scribd/123dok/ResearchGate).
   - Pada VeriKarya saat ini, seluruh modul OAI-PMH async, `trafilatura`, `pgvector`, dan `corpus_chunks` belum pernah diinstal ([requirements.lock](../services/api/requirements.lock#L1-L22)); DB lokal hanya memuat 7 paragraf demo; dan [scan_service.py](../services/api/src/verikarya_api/services/scan_service.py#L306-L308) bahkan **tidak mengirim `query_hashes`** ke `get_candidates_for_tenant()` sehingga pre-filter Winnowing di [corpus_repo.py](../services/api/src/verikarya_api/repositories/corpus_repo.py#L54-L79) menjadi *dead code*.
   - Di [oa_hydrator.py](../services/api/src/verikarya_api/infrastructure/oa_hydrator.py#L23-L34), hidrasi PDF dipotong ekstrem (`maks 28 PDF`, `12 detik`, `2,5 MB`, `16 halaman`, `35.000 karakter` — memotong Bab III–V skripsi!), cache hanya LRU in-memory `128` entri (hilang saat restart), dan ekstraktor HTML stdlib tidak mengekstrak `<meta name="citation_pdf_url">` pada halaman landing OJS 3 / EPrints.
3. **Pencocokan Leksikal Permukaan Tanpa Stemming Indonesia, Semantik, maupun Cross-Lingual**:
   - [aligner.py](../packages/similarity_core/src/similarity_core/aligner.py#L81-L219) menggunakan `k_seed = 4` kata persis tanpa stemming (`snowballstemmer` Bahasa Indonesia/Inggris belum terpasang) sehingga imbuhan Bahasa Indonesia (`menggunakan` vs `digunakan` vs `penggunaan`) menggagalkan seed match. Lapisan `"L2_PARAPHRASE"` saat ini hanya memakai `rapidfuzz.fuzz.token_set_ratio >= 0.78` berbasis irisan kata eksak (bukan `BAAI/bge-m3` / cross-encoder) sehingga *recall* parafrase semantik dan terjemahan EN↔ID mendekati nol.
   - Selain itu, `interval_union.py` menggunakan penyebut tetap `total_words` meskipun `Exclude Bibliography/Quotes/Abstract` aktif — berbeda dengan perilaku resmi Turnitin dan spesifikasi matematis `|T_eligible|` di [02-PRD-TURNITIN-SIMILARITY-PLATFORM.md](../docs/02-PRD-TURNITIN-SIMILARITY-PLATFORM.md#L99-L103).
4. **Antrean Pekerjaan In-Process Non-Durable**:
   - [job_queue.py](../services/api/src/verikarya_api/services/job_queue.py#L15-L190) menjalankan pemindaian via `asyncio.create_task` di memori proses FastAPI (`maks 4 concurrent / 16 active`). Desain ini tidak sanggup menopang SLA pemindaian mendalam ala Mulfu (`2–4 menit`) maupun *horizontal scaling* multi-replica.
5. **Detektor AI Lokal Murni Heuristik + Bug Routing Bahasa & Offset Karakter**:
   - [analyzer.py](../packages/ai_detector/src/ai_detector/analyzer.py#L46-L362) (`verikarya-stylometric-v1`) murni berbasis 6 rumus heuristik (panjang kalimat, rasio kompresi `zlib`, daftar 28 frasa klise ID seperti `"oleh karena itu"` / `"selain itu"`, panjang kata `> 5,4` huruf). Penelitian **EMNLP 2026** membuktikan detektor statistik token/heuristik memicu *false positive* masif pada naskah akademik formal [Terverifikasi: https://aclanthology.org/2026.emnlp-industry.109.pdf], dan morfologi kata berimbuhan Bahasa Indonesia (`me-...-kan`, `pe-...-an`) otomatis mendongkrak skor `formality_score` pada tulisan manusia murni.
   - Di [providers.py](../packages/ai_detector/src/ai_detector/providers.py#L103-L395) terdapat 4 cacat kritis: (a) **tidak ada adapter GPTZero** (padahal GPTZero mendukung Bahasa Indonesia & zero API retention); (b) Originality.ai masih mengirim `"aiModelVersion": "multilang"` yang **resmi dipensiunkan pada 11 Desember 2026** (wajib migrasi ke `"model-5.0"` / `"model-5.0-max"`) [Terverifikasi: https://docs.originality.ai/]; (c) Pangram masih menembak URL lama `/v3` dan menerima teks Bahasa Indonesia meski Pangram belum mendukung `id`; serta (d) **bug koruptor offset karakter** (`providers.py:326, 338, 138`) yang mencocokkan span pada `prose_joined` bukan `raw_text`.
6. **Ketiadaan Konektor Plagiarisme Komersial, Bug TCA PDF Polling, & Kekosongan UI AI/Self-Serve**:
   - [tca_sync_service.py](../services/api/src/verikarya_api/services/tca_sync_service.py#L152-L163) memanggil status PDF TCA satu kali tanpa polling; tidak ada konektor **Copyleaks Plagiarism API v3** maupun **DrillBit API v1**; dan UI `ProofingCanvas.tsx` belum merender highlight AI interaktif maupun alur self-serve ala Mulfu.

### 0.4 Keputusan Arsitektur Inti (`[KEPUTUSAN TEKNIS]`) & Analisis Ekonomi Satuan

Berdasarkan evaluasi matriks kuantitatif P0 pada [architecture-decision-matrix-v3.json](../docs/architecture-decision-matrix-v3.json) (`plan_auditor.cjs --score-matrix`, bobot `Safety 30%, Correctness 25%, Compatibility 15%, Lightweight 12%, Reversibility 10%, ProvenBenefit 8%`), keputusan arsitektur terpilih adalah:

> **`[KEPUTUSAN TEKNIS]` VeriKarya v3.0 — Arsitektur Presisi Adaptif 3-Engine (*3-Engine Adaptive Precision Architecture*)** — Skor **`91,91 / 100`** (unggul `+5,54` poin dari runner-up `Pure Sovereign v6` sebesar `86,37`, stabil `0` flips pada geser bobot `±20%`, sedangkan *Unofficial Turnitin Scraper/Bot* di-**VETO** dengan `Safety = 0`):
> 1. **Engine A — Sovereign Deep Similarity v6 (Setara *Mulfu Similarity Checker*, Biaya Marginal Rp 1.600–2.880/cek)**: Mesin mandiri penuh (**Taskiq 0.13.0 + Redis 8.2.0 `noeviction` AOF** durable worker + Korpus Kampus Indonesia OAI-PMH async `GIN bigint[]` & `pgvector C ext >=0.7 halfvec` berbasis sidik jari & *fair-use excerpt* + 2-Pass Adaptive Short-Phrase Web Probing via Brave/Exa + `httpx` SSRF-safe `trafilatura.extract`/`citation_pdf_url` cache + Bilingual Stemmed `snowballstemmer` BSD-3-Clause L0-L1 + opt-in GPU Semantic/Cross-Lingual `BAAI/bge-m3` L2-L3 + Hybrid Neural AI Detector).
> 2. **Engine B — Commercial Pluggable Connectors (Paritas Instan Hari-1)**: Adapter asinkron resmi untuk **Copyleaks Plagiarism API v3** (`100+` bahasa termasuk Indonesia, *no-index mode*) dan **DrillBit API v1** (dipakai kampus Indonesia, Manuru.id, CekPlagiat.id) untuk tier *Deep External / Pro*.
> 3. **Engine C — Hardened Official Turnitin Core API (`TCA v1`)**: Jalur resmi *Bring Your Own License (BYOL)* khusus perguruan tinggi & pengelola jurnal yang memiliki kontrak Turnitin/iThenticate untuk paritas 100% absolut terhadap repositori Turnitin.

#### Model Unit Economics Nyata (Per 1 Skripsi 10.000 Kata / ~40 Halaman, Kurs Asumsi `[ASUMSI]` Rp 16.000/USD)

| Mode Engine | Komponen Biaya Variabel Utama | Estimasi Biaya / Cek | Target Harga Jual (B2C / B2B) | Margin Kotor & Peran Produk |
| :--- | :--- | :--- | :--- | :--- |
| **Engine A: Sovereign Deep v6** *(Default Mulfu-Parity, CPU-First)* | Local OAI-PMH/OA Index (`USD 0`), Brave/Exa Web Probing 25–40 kueri adaptif (`USD 0,09–0,15` setelah dedup/cache 24h), CPU `snowballstemmer` + `ProseGuard mmBERT INT8 ONNX` (atau opt-in GPU autoscaling `bge-m3` + `Binoculars Qwen2.5-1.5B`: `USD 0,01–0,02`) | **Rp 1.600 – Rp 2.880** (`USD 0,10–0,18`) | **Rp 4.500 – Rp 5.000/cek** (paket token) atau Langganan Kampus | **42%–64%** (setelah MDR QRIS `0%–0,7%` BI Okt 2026) — **Fondasi profitabilitas setara Mulfu.co (nol beban GPU wajib pada Fase 1–2)**. |
| **Engine A + Cek AI Pro (GPTZero)** | Sovereign Deep v6 + GPTZero API Multilingual `4.2m` (skala volume tim/enterprise) | **Rp 3.200 – Rp 5.500** (`USD 0,20–0,34`) | **Rp 7.500 – Rp 10.000/cek** (Add-on Cek AI seperti Manuru.id) | **45%–57%** — Menutup ketiadaan dukungan Bahasa Indonesia di Turnitin AI. |
| **Engine B: Commercial Pro (Copyleaks v3 / DrillBit v1)** | Kredit API Copyleaks (`40 kredit` @ 250 kata/kredit) atau volume partner DrillBit API | **Rp 8.000 – Rp 22.000** *(tergantung kontrak volume)* | **Rp 15.000 – Rp 35.000/cek** (Tier Jurnal/Tesis Pro) atau Paket Institusi | **35%–50%** — Paritas cakupan web/jurnal global instan sejak hari pertama sebelum korpus lokal penuh. |
| **Engine C: Official Turnitin TCA v1 (BYOL)** | Biaya lisensi ditanggung langsung oleh tenant kampus berlisensi Turnitin | **Rp 0 biaya API ke VeriKarya** (hanya biaya infra `~Rp 300/cek`) | SaaS Platform Kampus (Rp/semester atau Rp/kursi) | **>85%** — Menghasilkan skor & laporan Turnitin resmi 100% identik secara legal. |

---

## Pilar 1: Definisi Kebutuhan & Struktur Fitur Terprioritas

### 1.1 Rumusan Masalah Inti & Sasaran Hasil Utama

- `[KEBUTUHAN]` **Masalah Inti**: VeriKarya v2.0 sudah memiliki fondasi UI, RBAC, RLS, Citation Auditor, dan generator PDF 1:1 Turnitin yang solid, namun **mesin deteksi kemiripan dan deteksi AI-nya mengalami defisit *recall* ekstrem** (`1%` pada skripsi 29.485 kata) serta *false positive* AI Bahasa Indonesia akibat tidak adanya pencarian web berdensitas tinggi, tidak adanya indeks repositori kampus Indonesia (EPrints/DSpace/OJS/RAMA/Neliti), tidak adanya stemming/semantik L2-L3, antrean in-process 32 detik, dan detektor AI lokal berbasis heuristik regex.
- `[KEBUTUHAN]` **Sasaran Hasil Utama**: Meningkatkan VeriKarya ke **v3.0** agar (1) pada mode mandiri (*Sovereign Deep v6*) mencapai kualitas dan cakupan setara **Mulfu Similarity Checker** (jurnal, internet, dan repositori kampus Indonesia) dengan korelasi skor kuat terhadap Turnitin kampus dan biaya operasional yang masuk akal untuk harga Rp 4.500–5.000/cek; (2) menyediakan konektor komersial resmi (**Copyleaks v3 / DrillBit v1 / GPTZero 4.2m / Pangram 4.1**) dan **Official Turnitin TCA v1** tanpa jalur ilegal; serta (3) menghadirkan deteksi AI Bahasa Indonesia + Inggris yang terkalibrasi rendah *false positive* lengkap dengan tampilan sorotan interaktif.

### 1.2 Indikator Keberhasilan Terukur (KPI & Guardrail Metrics)

| Kategori | Indikator / Metrik | Baseline VeriKarya v2.0 | Target VeriKarya v3.0 | Metode Pengukuran & Bukti |
| :--- | :--- | :---: | :---: | :--- |
| **Akurasi Kemiripan — Recall Skripsi Indonesia** | Korelasi Pearson $r$ & MAE skor *Sovereign Deep v6* terhadap *Turnitin/Copyleaks Baseline* pada 50 skripsi Indonesia nyata (OA + Web) | `~1%` (defisit ekstrem) | $r \ge 0,85$, MAE $\le 6$ poin persentase pada sumber terbuka (web/OA/repo kampus) | Suite kalibrasi 50 skripsi lintas disiplin (IT, Hukum, Ekonomi, Pendidikan, Kesehatan) |
| **Akurasi L0/L1 (Verbatim & Stemmed ID/EN)** | `plagdet` & Precision pada subset `PAN-PC-11` + benchmark modifikasi imbuhan Indonesia | `plagdet` belum teruji di CI | `plagdet >= 0,85`, Precision `>= 0,95` | Harness CI otomatis `tests/benchmarks/test_similarity_accuracy.py` |
| **Akurasi L2/L3 (Parafrase & Cross-Lingual EN↔ID)** | Recall@10 & Fragment F1 pada 500 pasangan parafrase/terjemahan ilmiah ID-EN | `~0%` (tanpa embedding) | Recall@10 `>= 0,80`, Fragment F1 `>= 0,74` | Harness evaluasi bilingual (`BAAI/bge-m3` + `bge-reranker-v2-m3`) |
| **Guardrail — AI Detector FPR Bahasa Indonesia** | *False Positive Rate* pada korpus **500 skripsi Indonesia pra-2022** (100% tulisan manusia sebelum era ChatGPT) | Tinggi (bias morfologi `formality_score`) | **FPR $\le 1,5\%$** (pada ambang laporan `>= 20%` Turnitin-calibrated) | Benchmark pra-2022 OAI-PMH Indonesia (`tests/benchmarks/test_ai_fpr_id.py`) |
| **Guardrail — AI Detector TPR (ID + EN)** | True Positive Rate pada naskah GPT-4o / GPT-5 / Claude / Gemini (murni & parafrase) | Rendah (regex klise) | TPR `>= 85%` (Sovereign Neural) / `>= 93%` (GPTZero 4.2m / Pangram 4.1) | Dataset evaluasi AI-generated & AI-paraphrased EN + ID |
| **Performa — Latensi Pindai End-to-End (p95)** | Waktu unggah hingga laporan siap (30 hal. artikel / 120 hal. skripsi) | Gagal/terpotong di `32s` | `< 60 detik` (30 hal.) / `< 180 detik` (120 hal., mengungguli SLA 3–5 menit Mulfu) | OpenTelemetry trace (`api -> taskiq worker -> db`) |
| **Performa — Recalculate Filter Real-Time (p95)** | Latensi `PATCH /v1/reports/{id}/filters` dengan penyebut `T_eligible` | `< 300 ms` | **`< 250 ms`** (p95, nol re-crawl eksternal) | Histogram Prometheus endpoint filter |
| **Guardrail — Keamanan Repositori & Privasi** | Kebocoran simpan dokumen saat `NO_REPOSITORY` aktif atau kebocoran lintas tenant | `0` insiden | **`0` insiden (Zero Tolerance)** | Tes integrasi PostgreSQL `FORCE RLS` (`verikarya_app`) + audit DB |

### 1.3 Pemetaan Aktor & Matriks Hak Akses (RBAC)

| Aktor / Peran | Konteks Penggunaan | Hak Akses Utama | Batasan Ketat |
| :--- | :--- | :--- | :--- |
| **`student` / `self_serve_user`** | Mahasiswa unggah skripsi/tugas (mode Kampus atau mode B2C Mulfu-Parity) | Unggah tunggal/batch (`NO_REPOSITORY` default), pilih preset filter pra-pindai (pada mode self-serve), lihat laporan & highlight Similarity/AI miliknya sendiri, unduh PDF/Receipt, beli/pakai token (jika billing aktif), hapus permanen (UU PDP). | Tidak dapat melihat dokumen pengguna lain (`404`), tidak dapat mengubah filter laporan resmi kampus pasca-terbit (`403`), tidak dapat mengakses matriks kolusi kelas atau konsol OAI-PMH (`403`). |
| **`instructor` / `reviewer`** | Dosen pembimbing/penguji di tenant kampus | Semua hak `student` + ubah filter laporan real-time dalam batas kebijakan tenant, kecualikan sumber/span dengan alasan audit wajib, jalankan *Rescan* asinkron, lihat matriks kolusi kelas, kelola korpus repositori kelas, sinkronisasi `TCA v1` (jika aktif). | Terisolasi ketat pada `tenant_id` sendiri via `FORCE RLS`; dibatasi oleh plafon `max_exclude_small_match_words` tenant. |
| **`journal_editor`** | Pengelola jurnal SINTA / OJS 3 | Semua hak `reviewer` + konfigurasi webhook OJS 3, ekspor laporan editorial, prioritas audit DOI/sitasi & pemilihan mode *Commercial Pro* (Copyleaks/DrillBit). | Tidak dapat mengubah konfigurasi tenant lain atau kunci master platform. |
| **`institution_admin`** | Admin Perpustakaan / LPPM Perguruan Tinggi | Konfigurasi kebijakan filter fakultas, manajemen pengguna tenant, pendaftaran sumber OAI-PMH kampus, pengaturan kunci terenkripsi per-tenant (`TCA v1`, `Copyleaks`, `DrillBit`, `GPTZero`), dasbor kuota & analitik. | Tidak dapat menonaktifkan `FORCE RLS`, tidak dapat mengakses rahasia tenant lain, tidak dapat membaca nilai *plaintext* API key setelah disimpan. |
| **`super_admin` / `ops`** | Operator platform VeriKarya | Manajemen tenant global, jadwal panen OAI-PMH nasional (RAMA/Neliti/CORE-ID), pemantauan *circuit breaker* upstream, manajemen paket token & rekonsiliasi pembayaran Midtrans. | Akses ke naskah `NO_REPOSITORY` diblokir secara kebijakan & tercatat di audit log terpusat. |

### 1.4 Pembagian Cakupan Tegas: MVP Upgrade, Tahap Lanjutan, & Out-of-Scope

- **Cakupan 1 — Fondasi Inti Siap Rilis (`v3.0-Core` CPU-First, Fase 1–2)**:
  - `[KEBUTUHAN]` Migrasi antrean in-process ke **Taskiq 0.13.0 + `taskiq-redis` 1.2.4** pada instance **`redis-queue` terpisah (`noeviction` + AOF)** yang kompatibel 100% dengan `redis==8.2.0`, lengkap dengan SSE lintas-replica (`Redis Pub/Sub`), rescan asinkron, dan perbaikan `init_db_schema` (`database.py:147-148`).
  - `[KEBUTUHAN]` Perbaikan 6 cacat akurasi/keamanan eksisting: aktifkan `query_hashes` di `scan_service.py`, penyebut `T_eligible` berversi (`scoring_version=2`) di `interval_union.py`, perbaikan offset karakter `raw_text` & migrasi Originality `model-5.0` / Pangram 4.1 di `providers.py`, polling PDF TCA + perbaikan bug laten `FORCE RLS` webhook di `tca_sync_service.py:189`, serta penghapusan Google CSE & pemisahan Semantic Scholar `CC BY-NC`.
  - `[KEPUTUSAN TEKNIS]` **Query Planner Domain-Agnostik + 2-Pass Adaptive Short-Phrase Web Probing** (Brave Search API + Exa API + OpenAlex + Crossref + DataCite + DOAJ + OpenAIRE + Europe PMC + CORE v3 + Wikipedia) dengan rasio adaptif 25–45 kueri web (hanya mengirim frasa pendek 8–10 kata untuk UU PDP) & target khusus `site:.ac.id`.
  - `[KEPUTUSAN TEKNIS]` **Korpus Kampus Indonesia Terindeks Lokal (UU Hak Cipta Compliant)**: `corpus_chunks` (`BIGINT[]` GIN) menyimpan **sidik jari Winnowing + fair-use excerpt `<= 500` karakter + metadata** (full text hanya untuk karya OA berlisensi CC & submission `INSTITUTION_ONLY` milik tenant sendiri) + **OAI-PMH 2.0 Harvester Async (`httpx` SSRF-safe + `lxml` anti-XXE)** + **Stage 1B/1C Hydrator v2** (`trafilatura.extract` pada byte hasil `_download_html_ssrf_safe`, ekstraksi `<meta name="citation_pdf_url">`, batas 8 MB / 80 hal. / 180k karakter, cache ephemeral 24h untuk web HTML sesuai ToS Brave dan 14–30d untuk PDF OA/CC).
  - `[KEBUTUHAN]` **Language-Aware AI Routing v2**: deteksi bahasa `lingua-language-detector`, penambahan adapter **GPTZero `4.2m`** (Bahasa Indonesia + zero retention), perbaikan **Originality `model-5.0`** & **Pangram `4.1`**, plus mode toggle **AI Highlight interaktif** (non-overlapping, palet biru/teal/amber tanpa ungu sesuai `DESIGN.md` v2.0) di `ProofingCanvas.tsx`.
- **Cakupan 2 — Pengembangan Tahap Lanjutan (`v3.1–v3.2`, Fase 3–4)**:
  - `[KEPUTUSAN TEKNIS]` **Dual-Track Bilingual Stemmed Aligner** (`snowballstemmer==3.2.1` `BSD-3-Clause` untuk **Indonesia + Inggris**, menggantikan `PySastrawi` karena kamus Kateglo-nya `CC-BY-NC-SA 3.0`!) & **Opt-In GPU/ONNX Semantic/Cross-Lingual Worker** (`BAAI/bge-m3` `halfvec(1024)` pada PostgreSQL `pgvector` C extension `>= 0.7.0` + `BAAI/bge-reranker-v2-m3`) untuk parafrase berat dan terjemahan EN↔ID.
  - `[KEPUTUSAN TEKNIS]` **Sovereign Self-Hosted Neural AI Worker**: **ProseGuard `mmBERT-base` INT8 ONNX (`MIT`, CPU-friendly)** untuk EN/multilingual + opt-in autoscaling GPU worker **Binoculars (`BSD-3-Clause`)** dengan pasangan **`Qwen/Qwen2.5-1.5B` + `Qwen/Qwen2.5-1.5B-Instruct`** (`Apache-2.0`; hindari `Qwen2.5-3B/72B` yang berlisensi non-Apache!) terkalibrasi pada 500 skripsi Indonesia pra-2022.
  - `[KEPUTUSAN TEKNIS]` **Commercial Pluggable Plagiarism Connectors (Pure Async `httpx`)**: **Copyleaks Plagiarism API v3** (`no-index`) & **DrillBit API v1** (async PUT webhook), ditambah **Hardened Institutional TCA v1** (per-tenant KMS encryption + per-tenant webhook secrets, EULA `HTTP 451` modal UI, Cloud Viewer launch, webhook sync ber-RLS GUC).
  - `[KEPUTUSAN TEKNIS]` **Modul Opsional B2C Self-Serve Mulfu-Parity** (dikendalikan *feature flag* `VERIKARYA_ENABLE_SELF_SERVE_BILLING`): unggah batch hingga 10 file (**dikirim per-file async <= 50 MB/req** agar tetap di bawah plafon proxy `100mb / 90s` `apps/web/next.config.ts`!), preset filter pra-pindai, **Midtrans Dynamic QRIS (`SHA-512` webhook)**, Universal Token Ledger berlaku 30 hari, auto-refund bila job gagal, dan notifikasi status via Email/WhatsApp webhook.
- **Cakupan 3 — Luar Cakupan (*Explicit Out-of-Scope*)**:
  - **DILARANG MUTLAK**: Bot/scraper akun instruktur Turnitin tidak resmi, *reverse engineering* autentikasi Turnitin/Mulfu, atau *scraping* HTML Google Scholar yang melanggar ToS/CAPTCHA.
  - **DILARANG MUTLAK**: Ketergantungan lisensi copyleft `GNU AGPL-3.0` (`pymupdf`, `aegis-integrity`) maupun paket/kamus/bobot non-komersial `CC BY-NC-SA` (`PySastrawi`/kamus Kateglo, `pangram/editlens_*`, `Qwen2.5-3B/72B`, `Semantic Scholar` default komersial).
  - **DILARANG MUTLAK**: Fitur *AI Humanizer* / *Auto-Paraphraser* untuk mengakali detektor plagiarisme/AI, penyimpanan permanen teks penuh skripsi berhak cipta dari internet tanpa izin (`UU Hak Cipta 28/2014`), atau keputusan sanksi akademik otomatis.

### 1.5 Kebutuhan Non-Fungsional (NFR)

1. **Kecepatan & Latensi**: API CRUD p95 `< 200 ms`; recalculate filter `PATCH /v1/reports/{id}/filters` p95 `< 250 ms`; Sovereign Deep v6 p95 `< 60 s` (30 hal.) / `< 180 s` (120 hal.); propagasi event SSE `< 500 ms` antar worker dan browser.
2. **Keandalan & Resiliensi**: Uptime API `>= 99,5%`; *Job Completion Rate* `>= 99,2%`; *circuit breaker* per-provider (jika 1 upstream 429/5xx, job tetap selesai dengan peringatan `degraded_warnings` transparan — tidak pernah diam-diam mengembalikan `0%` palsu); *idempotent retry* pada semua webhook dan worker job.
3. **Keamanan & Kepatuhan**: PostgreSQL 17 `FORCE ROW LEVEL SECURITY` via role non-superuser `verikarya_app`; enkripsi envelope `AES-256-GCM` untuk kredensial tenant; proteksi SSRF *fail-closed* per-hop (`is_global` IP check, anti-DNS-rebinding); validasi *magic bytes* & proteksi *zip-bomb* streaming; proteksi CSP tanpa `'unsafe-eval'`; kepatuhan **UU PDP No. 27 Tahun 2022** (*default* `NO_REPOSITORY`, auto-purge berkas mentah terjadwal 7–14 hari, *Right to Erasure* permanen `< 24 jam`, *zero training on user manuscripts*).
4. **Aksesibilitas & Konsistensi Visual**: Mempertahankan `DESIGN.md` v2.0 (WCAG 2.2 AA/AAA, nol ungu/violet sebagai warna utama, navigasi keyboard `J/K/E/Ctrl+K`, kontras sorotan warna aman buta warna dengan lencana nomor sumber).
5. **Skalabilitas**: Pemisahan proses API stateless dari 4 *worker pool* independen (`queue_fast_ingest`, `queue_deep_retrieval`, `queue_gpu_ml`, `queue_oai_harvest`) sehingga setiap lapis dapat di-scale horizontal mandiri; PostgreSQL 17 `GIN + pgvector halfvec` menopang hingga `~15 juta` chunks sebelum *drop-in sharding* ke Qdrant.

---

## Pilar 2: PRD Flow & Spesifikasi Alur Sistem Detail (End-to-End)

### 2.1 Peta Halaman & Struktur Navigasi

VeriKarya v3.0 mempertahankan arsitektur UI studio eksisting (`DESIGN.md` v2.0) dan menambahkan halaman modular tanpa merusak rute yang telah terverifikasi:

| Rute Web (`apps/web`) | Peran Akses | Fungsi Utama & Keterhubungan |
| :--- | :--- | :--- |
| `/` *(Eksisting — Diperkaya)* | Semua pengguna terautentikasi | **Archival Proofing Studio 3-Panel**: Tab `Laporan` (kiri: struktur bab & heat-rail; tengah: `ProofingCanvas` dengan toggle **Mode Similarity** vs **Mode AI Writing Highlights**; kanan: `InspectorPanel` dengan *Match Overview*, *All Sources*, *Filters*, *AI Breakdown*, *TCA/Provider Sync*, *Integrity Flags*), Tab `Audit Sitasi`, dan Tab `Unggah & Repositori` (ditambah **Pemilih Engine Mode**, **Preset Filter Pra-Pindai**, dan **Unggah Batch <= 10 file**). |
| `/verify/[code]` *(Eksisting)* | Publik (tanpa login) | **Verifikasi Sertifikat Digital QR**: Menampilkan metadata submisi, hash `SHA-256`, skor tersaring & baseline, indikator AI, engine yang dipakai, dan status keaslian laporan. |
| `/check` *(Baru — Modular B2C)* | Publik / `self_serve_user` *(hanya aktif bila `ENABLE_SELF_SERVE_BILLING=true`)* | **Mulfu-Parity Quick Check Desk**: Alur 4 langkah ringkas: (1) Login Email/OTP/Google -> (2) Dropzone Batch hingga 10 file (`.pdf/.docx/.doc/.txt/.md`, maks 50 MB/file) -> (3) Pilih Engine Tier (`Sovereign Deep v6`, `+AI Pro`, `Copyleaks/DrillBit Pro`) & Preset Filter Kampus -> (4) Bayar QRIS Dinamis / Potong Token Universal. |
| `/orders/[order_id]` *(Baru — Modular B2C)* | Pemilik order | **Pelacak Pembayaran & Antrean Batch**: Menampilkan QRIS dinamis + *countdown* kedaluwarsa, status real-time SSE per dokumen dalam batch, dan tombol buka langsung ke Studio `/` atau unduh paket ZIP PDF. |
| `/admin/corpus` *(Baru — Institutional/Ops)* | `institution_admin`, `super_admin` | **Konsol Korpus OAI-PMH & Konfigurasi Engine**: Pendaftaran endpoint OAI-PMH kampus (`EPrints/DSpace/OJS`), status sinkronisasi & jumlah chunk terindeks, konfigurasi terenkripsi per-tenant (`TCA v1`, `Copyleaks`, `DrillBit`, `GPTZero`, `Brave/Exa`), dan monitor *circuit breaker* + kuota bulanan. |

### 2.2 Diagram Alur Sistem End-to-End

#### Diagram 1: Alur Keputusan Multi-Engine & Pipeline Pemindaian (`Flowchart`)

```mermaid
flowchart TD
    U["Pengguna Unggah 1..10 Dokumen + Pilih Filter & Engine Mode"] --> V{"Validasi Magic Bytes, Ukuran, Enkripsi, & Kuota/Token"}
    V -- "Gagal Validasi / Kuota Habis" --> ERR1["HTTP 400 / 413 / 402 + Pesan Spesifik, Zero Persisted State"]
    V -- "Lolos" --> B{"Billing B2C Aktif & Perlu Bayar?"}
    B -- "Ya, Belum Dibayar" --> QR["Buat PaymentOrder PENDING + Dynamic QRIS Midtrans"]
    QR --> WH{"Webhook Midtrans SHA-512 Verified == settlement?"}
    WH -- "Expire / Cancel" --> CANC["Order EXPIRED, File Dihapus Otomatis"]
    WH -- "Settled" --> ENQ["Catat scan_jobs QUEUED + Enqueue ke Taskiq/Redis"]
    B -- "Tidak / Token Cukup / Mode Kampus" --> ENQ

    ENQ --> R{"Pilih Engine Mode"}
    R -- "Mode A: Sovereign Deep v6" --> S0["Stage 0: Forensik O(N), Parse PDF/DOCX, Zoning & Bahasa (lingua)"]
    S0 --> S1A["Stage 1A: Local GIN bigint[] + HNSW + 2-Pass Adaptive Short-Phrase Web/Academic Probing"]
    S1A --> S1B["Stage 1B/1C: httpx SSRF-Safe trafilatura.extract + citation_pdf_url + PDF Hydration"]
    S1B --> S2["Stage 2: Dual-Track Bilingual L0-L1 snowballstemmer + Opt-In BGE-M3/Reranker L2-L3"]
    S2 --> S3["Stage 3: Interval-Union T_eligible + Hybrid AI v2 + Citation Audit"]

    R -- "Mode B: Copyleaks v3 / DrillBit v1" --> EXT1["Kirim File (no-index) ke Provider API + Tunggu Signed Webhook"]
    EXT1 --> MAP["Normalisasi Span & Sumber ke Skema VeriKarya + Hybrid AI v2"]

    R -- "Mode C: Official Turnitin TCA v1" --> TCA1{"Cek EULA Tenant (HTTP 451?)"}
    TCA1 -- "Belum Setuju" --> EULA["Tampilkan Modal EULA Turnitin -> POST accept_eula"]
    EULA --> TCA2["Upload & Request Similarity TCA v1 + Webhook HMAC-SHA256"]
    TCA1 -- "Sudah Setuju" --> TCA2

    S3 --> DONE["Simpan Report + Emit SSE COMPLETED + Opsional Notifikasi"]
    MAP --> DONE
    TCA2 --> DONE
    DONE --> VIEW["Studio Interaktif (Similarity + AI Toggle, Filter < 250ms, PDF 1:1 & QR)"]
```

#### Diagram 2: Sekuens Worker Asinkron Taskiq/Redis, SSE Lintas-Replica, & Filter Real-Time (`Sequence`)

```mermaid
sequenceDiagram
    actor User as "Mahasiswa / Dosen"
    participant Web as "Next.js Studio (apps/web)"
    participant API as "FastAPI Gateway (Stateless)"
    participant Redis as "Redis 8.2 (redis-queue AOF + PubSub)"
    participant WRet as "Taskiq Worker: Deep Retrieval & Hydration"
    participant WML as "Taskiq Worker: CPU ONNX / Opt-In GPU ML"
    participant PG as "PostgreSQL 17 (FORCE RLS + GIN + pgvector >=0.7)"

    User->>Web: Unggah skripsi.pdf (per-file <= 50MB) + NO_REPOSITORY + Filter Awal
    Web->>API: POST /v1/submissions/async (Idempotency-Key + batch_id)
    API->>PG: INSERT scan_jobs (QUEUED) & simpan file terenkripsi ke S3/MinIO
    API->>Redis: kiq("run_deep_scan", job_id)
    API-->>Web: 202 Accepted (job_id, stream_url)
    Web->>API: GET /v1/submissions/jobs/{job_id}/events (SSE)
    API->>Redis: SUBSCRIBE channel vk:job:{job_id}

    Redis->>WRet: Dequeue run_deep_scan(job_id)
    WRet->>Redis: PUBLISH stage=STAGE_0_FORENSICS (15%)
    Redis-->>API: Push SSE event
    API-->>Web: Update progress bar (15%)

    WRet->>PG: Query corpus_chunks (GIN winnowing &&) + hydration_cache hit
    WRet->>WRet: 2-Pass Adaptive Web (Brave/Exa) + Academic APIs + httpx SSRF-safe trafilatura/PDF Hydration
    WRet->>Redis: Cache OA/HTML (24h web / 14d OA) + PUBLISH stage=STAGE_1_HYDRATED (55%)

    WRet->>WML: Dispatch dense BGE-M3 (opt-in) + Neural AI (GPTZero/Pangram/ProseGuard/Binoculars)
    WML-->>WRet: Semantic spans L2/L3 + Calibrated AI spans (raw_text offsets)
    WRet->>WRet: L0-L1 snowballstemmer Align + Interval-Union (T_eligible v2) + Citation Audit
    WRet->>PG: Atomic Txn: INSERT submission, report (scoring_version=2), matched_spans, document_zones
    WRet->>Redis: PUBLISH complete (report_id, similarity_pct, ai_label)
    Redis-->>API: Push SSE complete
    API-->>Web: Buka Laporan Lengkap

    User->>Web: Toggle "Exclude Bibliography" & "Exclude Quotes"
    Web->>API: PATCH /v1/reports/{report_id}/filters
    API->>PG: Baca matched_spans + document_zones (RLS tenant)
    API->>API: Hitung ulang Interval-Union dengan |T_eligible| (< 250ms)
    API-->>Web: Skor & Top Sources Terbarukan Instan
```

#### Diagram 3: Siklus Status `ScanJob` & `PaymentOrder` (`State Machine`)

```mermaid
stateDiagram-v2
    [*] --> QUEUED : Enqueue Taskiq Job
    QUEUED --> STAGE_0_FORENSICS : Worker Claimed
    STAGE_0_FORENSICS --> STAGE_1_RETRIEVAL : Parsed & Zoned
    STAGE_1_RETRIEVAL --> STAGE_2_ALIGNMENT : Candidates Hydrated
    STAGE_2_ALIGNMENT --> STAGE_3_SCORING : Spans & AI Computed
    STAGE_3_SCORING --> COMPLETED : Atomic DB Commit

    QUEUED --> AWAITING_EXTERNAL_WEBHOOK : Mode B (Copyleaks/DrillBit) atau Mode C (TCA)
    AWAITING_EXTERNAL_WEBHOOK --> COMPLETED : Signed Webhook Valid & Synced
    AWAITING_EXTERNAL_WEBHOOK --> FAILED_TIMEOUT : SLA Webhook Terlampaui (Fallback Refund)

    STAGE_0_FORENSICS --> FAILED_PARSE : PDF Encrypted / Corrupt / < 50 Kata
    STAGE_1_RETRIEVAL --> COMPLETED_DEGRADED : >=1 Upstream 429/5xx (Partial Banner)
    STAGE_2_ALIGNMENT --> RETRYING : Transient Worker Error (max 2x backoff)
    RETRYING --> STAGE_1_RETRIEVAL : Retry Attempt
    RETRYING --> FAILED_INTERNAL : Max Retries Exhausted (Auto-Refund Token)
    COMPLETED --> [*]
    COMPLETED_DEGRADED --> [*]
    FAILED_PARSE --> [*]
    FAILED_INTERNAL --> [*]
    FAILED_TIMEOUT --> [*]
```

### 2.3 Spesifikasi Rinci 7 Alur Utama Hulu-Hilir

#### Flow F1: Unggah Dokumen (Tunggal/Batch), Pemilihan Engine, Filter Awal, & Deposit Policy
- **Kondisi Awal**: Pengguna terautentikasi (`JWT` valid atau sesi self-serve); penyimpanan objek dan Redis sehat.
- **Pemicu & Aksi Pengguna**: Pengguna memilih/menyeret 1 hingga 10 file (`.pdf`, `.docx`, `.txt`, `.md`; `.doc` dikonversi LibreOffice headless jika aktif), memilih `engine_mode` (`verikarya_sovereign_v6` default, `copyleaks_v3`, `drillbit_v1`, atau `turnitin_tca_v1`), memilih `deposit_policy` (`NO_REPOSITORY` default terkunci untuk cek mandiri, `INSTITUTION_ONLY` khusus dosen/admin), dan mengatur preset filter awal (*Exclude Quotes*, *Exclude Bibliography*, *Exclude Citations*, *Exclude Abstract*, *Exclude Small Matches* `0..tenant_cap`).
- **Aturan Validasi**:
  - Ukuran per file `<= 50 MB` (mode B2C batch — **dikirim per-file melalui request async paralel berlabel `batch_id`** agar tidak pernah menabrak batas `proxyClientMaxBodySize: "100mb"` dan `proxyTimeout: 90_000` di [next.config.ts](../apps/web/next.config.ts#L25-L28)) atau `<= 100 MB` (mode Institutional tunggal); jumlah halaman `<= 800` halaman; teks terekstrak `>= 50 kata` (`422 MINIMUM_WORD_COUNT_NOT_MET`).
  - Validasi *magic bytes* (`%PDF-`, ZIP PK header untuk `.docx` dengan streaming zip-bomb cap `<= 50 MB` uncompressed XML, strict UTF-8 untuk `.txt/.md`).
  - PDF terenkripsi ditolak di tahap validasi awal (`422 FAILED_ENCRYPTED_PDF`) tanpa memotong kuota/token.
  - Header `Idempotency-Key` wajib pada endpoint batch/checkout untuk mencegah duplikasi job saat double-click.
- **Pemrosesan Logika & Perubahan State**: API menyimpan file terenkripsi AES-256 ke Object Storage, menyisipkan baris `scan_jobs` (`status='QUEUED'`, `initial_filters_json`, `engine_mode`), dan mendorong job ke **`redis-queue` (`Taskiq 0.13.0`, `noeviction` + AOF)** pada antrean `queue_fast_ingest`. Jika `billing_enabled=true` dan pengguna memakai token, saldo di `credit_wallets` dipotong secara atomik via `SELECT ... FOR UPDATE` + entri `DEBIT_HOLD` di `credit_ledger`.
- **Keluaran Akhir**: `202 Accepted` berisi `batch_id`, daftar `job_id`, `stream_url` SSE, dan estimasi waktu tunggu.
- **Cabang Alternatif & Pemulihan**: Jika antrean melewati batas *backpressure* (`> 200` job aktif per worker pool), kembalikan `503 Service Unavailable` + `Retry-After: 10` tanpa memotong token. Jika PDF terdeteksi hasil pindaian gambar (`< 20 char/halaman`), tandai status `SCANNED_DOCUMENT_DETECTED` dengan pesan jelas (tidak lanjut memakan kuota API web).
- **UI States**: `empty` (dropzone + contoh preset filter kampus), `disabled` (tombol submit terkunci saat file invalid atau saldo token 0), `loading` (upload progress bar + checklist SSE per tahap), `success` (tautan otomatis ke laporan di Studio `/`), `error` (banner spesifik dengan kode error & tombol coba lagi tanpa kehilangan preset filter).
- **Acceptance Criteria**:
  - **Given** mahasiswa mengunggah 3 file `.docx`/`.pdf` dalam mode `NO_REPOSITORY` dengan preset *Exclude Bibliography = true*, **When** `POST /v1/submissions/batch` dikirim dengan `Idempotency-Key` valid, **Then** sistem mengembalikan `202 Accepted` dengan 3 `job_id` unik, tidak menyimpan 1 pun file ke `corpus_documents`, dan mengirim event SSE hingga `COMPLETED`.
  - **Given** file `.exe` diubah namanya menjadi `skripsi.pdf`, **When** diunggah, **Then** sistem menolak dengan `400 Bad Request` (`INVALID_FILE_SIGNATURE`), nol file tersimpan di S3/MinIO, dan nol token terpotong.

#### Flow F2: Pipeline Sovereign Deep Similarity v6 di Taskiq/Redis Worker
- **Kondisi Awal**: Job berstatus `QUEUED` dengan `engine_mode = 'verikarya_sovereign_v6'` diambil oleh worker `queue_deep_retrieval`.
- **Tahap Pemrosesan Hulu-Hilir**:
  1. **Stage 0 (Forensik, Ekstraksi & Zonasi — Target `< 5 detik`)**: Ekstraksi teks (`pypdf` + `pypdfium2` fallback, atau `Docling` opsional untuk PDF 2-kolom), deteksi forensik `O(N)` (`homoglyph`, `zero-width`, `bidi`, PDF micro-font `<1.5pt`), deteksi bahasa per paragraf (`lingua-language-detector`), segmentasi kalimat (`pysbd`), dan zonasi struktural (`ABSTRACT`, `BODY`, `INLINE_QUOTE`, `BLOCK_QUOTE`, `INLINE_CITATION` termasuk sitasi naratif `"Menurut Santoso (2024)"`, `BIBLIOGRAPHY` termasuk `"BAB VI DAFTAR PUSTAKA"`). Simpan `document_zones` untuk recalculate instan.
  2. **Stage 1A (Local Indexed Pre-Filter + 2-Pass Adaptive Retrieval — Target `20–75 detik`)**:
     - **Local Index Hit (`< 200 ms`)**: Hitung `winnowing_hashes` (`k=5, w=4`) dan jalankan query SQL PostgreSQL **`corpus_chunks.winnowing_hashes && ARRAY[...]`** (GIN index, terisolasi `FORCE RLS`) terhadap jutaan chunk dari repositori kampus Indonesia OAI-PMH, OpenAlex/CORE lokal, dan submission institusi (`INSTITUTION_ONLY`).
     - **Pass 1 Stratified Short-Phrase Probing (Domain-Agnostik, UU PDP Safe)**: Bagi tubuh naskah (sebelum `BIBLIOGRAPHY`) menjadi blok tiap `250–350` kata; pilih 1 frasa pendek *high-IDF* 8–10 kata yang paling khas per blok (plafon ketat `24–45` kueri web untuk skripsi 10–15 ribu kata, `<= 60` untuk disertasi — tidak pernah mengirim teks utuh ke mesin pencari eksternal!; cek **Redis L1 Query Cache 24h** terlebih dulu agar selaras ToS Brave Search!). Kirim paralel ke:
       - **Web Search API Resmi**: **Brave Search API** (`50 QPS`) + **Exa Lite Search** (termasuk 25% slot kueri berfokus akademik Indonesia: `site:.ac.id`, `site:ejournal.*`, `site:repository.*`, `site:eprints.*`, `site:neliti.com`). *(Serper.dev hanya aktif bila admin secara eksplisit menyalakan opt-in flag).*
       - **Scholarly & Repository APIs**: OpenAlex (`search` + `fulltext.search`), Crossref, DataCite, DOAJ, OpenAIRE, Europe PMC, CORE API v3 (dengan key terdaftar), arXiv, dan Wikipedia ID/EN. *(Tanpa Google CSE & tanpa Semantic Scholar pada mode komersial).*
     - **Pass 2 Adaptive Neighbor Probing**: Untuk setiap paragraf yang menghasilkan kecocokan awal dari Pass 1, ekstrak 2–3 frasa tetangga pada paragraf sebelum/sesudahnya untuk menangkap kelanjutan blok yang disalin dari sumber yang sama.
  3. **Stage 1B/1C (Full-Text Hydration & Ephemeral/OA Cache — Target `15–45 detik`)**:
     - Cek **L2 Hydration Cache** (`redis-cache` + tabel `hydration_cache` Postgres, **TTL 24 jam** untuk HTML web agar patuh ToS & hak cipta; **TTL 14–30 hari** khusus untuk PDF Open Access berlisensi CC) berdasarkan URL kanonikal sebelum mengunduh ulang.
     - Untuk URL HTML baru: unduh eksklusif lewat `_download_html_ssrf_safe` (`httpx`, `follow_redirects=False`, IP `is_global` ketat — **dilarang memanggil `trafilatura.fetch_url()`!**), lalu serahkan byte HTML ke **`trafilatura.extract(html_bytes)`** dan **inspeksi `<meta name="citation_pdf_url">`** (standar OJS 3 & EPrints kampus Indonesia!) untuk menemukan tautan PDF full-text otomatis.
     - Untuk URL PDF OA/kampus (batas dinaikkan: `<= 8 MB`, `<= 80 halaman`, `<= 180.000 karakter`, hingga `64` kandidat prioritas domain `.ac.id`/OJS/DOI): ekstrak via `pypdf`/`pypdfium2` dan simpan hasilnya ke `hydration_cache` sesuai kebijakan TTL lisensi.
     - *Kebijakan SSRF Khusus `.ac.id`*: Default tetap **HTTPS-only port 443**. Pengecualian port `80` (`http://`) **hanya** diizinkan bila admin mengaktifkan `VERIKARYA_ALLOW_HTTP_ID_ACADEMIC_REPOS=true` DAN hostname terverifikasi berada dalam daftar putih `oai_repositories` (`.ac.id` / `.go.id`) dengan pengecekan IP `is_global` per-hop yang tidak pernah bisa dilewati.
  4. **Stage 2 (4-Layer Bilingual Alignment `L0–L3` — Target `10–35 detik`)**:
     - **L0 Exact & L1 Stemmed Near-Verbatim**: Tokenisasi dual-track (`surface` + `stemmed` menggunakan **`snowballstemmer==3.2.1` `BSD-3-Clause`** dengan algoritma `'indonesian'` dan `'english'` pada instance *thread-local* + LRU cache token unik) sehingga perubahan imbuhan Bahasa Indonesia tertangkap 100% bebas lisensi NC.
     - **L2 Semantic Paraphrase & L3 Cross-Lingual (EN↔ID)** *(Opt-In Phase 3)*: Paragraf yang belum tertutup L0/L1 di-encode dengan **`BAAI/bge-m3`** (`MIT`, `1024-d halfvec`) di worker terisolasi `queue_gpu_ml`, dicocokkan terhadap top-20 kandidat `pgvector` (`C ext >= 0.7.0`) HNSW + kandidat terhidrasi, lalu diverifikasi ulang dengan **`BAAI/bge-reranker-v2-m3`** (`Apache-2.0`, ambang ketat `score >= 0,74`).
  5. **Stage 3 (`T_eligible` Interval-Union v2 & Persistensi — Target `< 3 detik`)**:
     - Jalankan penggabungan interval `O(M log M)` dengan penyebut **`|T_eligible|`** (`scoring_version = 2`, menjaga laporan lama `scoring_version = 1` agar tidak berubah skornya!).
     - Simpan atomik ke PostgreSQL (`submissions`, `similarity_reports`, `matched_spans`, `document_zones`, `citation_audits`), update `scan_jobs = COMPLETED`, dan publikasikan event SSE `complete` ke Redis Pub/Sub.
- **Kegagalan & Fallback**: Jika Brave Search mengembalikan `429`/`5xx`, *circuit breaker* langsung mengalihkan sisa kuota ke Exa API; jika seluruh Web Search down, pemindaian tetap diselesaikan menggunakan Local OAI-PMH Index + Scholarly APIs + menandai `status = COMPLETED_DEGRADED` dan peringatan banner `WEB_CORPUS_DEGRADED`.
- **Acceptance Criteria**:
  - **Given** naskah skripsi Indonesia 15.000 kata yang menyalin 3 paragraf dari repositori EPrints `.ac.id` (dengan variasi imbuhan) dan 2 paragraf diterjemahkan dari jurnal Inggris OpenAlex, **When** dipindai pada Engine A (`Sovereign Deep v6`), **Then** sistem mendeteksi kecocokan L1 stemmed untuk sumber EPrints dan L3 cross-lingual untuk jurnal Inggris dalam `< 180 detik`, menyimpan hasil hidrasi ke `hydration_cache`, dan menampilkan skor akurat tanpa `HTTP 429` mematikan seluruh scan.

#### Flow F3: Deteksi Penulisan AI Hibrida Berbasis Bahasa (`packages/ai_detector v2`)
- **Kondisi Awal**: Teks naskah telah diekstrak pada Stage 0 beserta pemetaan offset karakter presisi `block -> raw_text`.
- **Pemrosesan Logika**:
  1. Ekstrak blok prosa kualifikasi (mengeluarkan daftar pustaka, tabel, kode, URL; syarat resmi `300 <= qualifying_words <= 30.000` — di luar rentang ini mengembalikan `UNAVAILABLE / N/A`).
  2. Deteksi bahasa dominan per blok menggunakan `lingua-language-detector` (`id`, `en`, `mixed`, `other`).
  3. **Routing Berbasis Bahasa (Wajib — Mencegah Salah Kirim Bahasa)**:
     - **Bahasa Indonesia (`id`) / Campuran (`mixed`)**:
       - Jika mode Commercial AI aktif: **GPTZero (`Model 4.2m` multilingual)** *(didukung resmi untuk `id`, zero API retention)* -> fallback **Originality.ai (`model-5.0`, `storeScan=false`)**. **DILARANG** merutekan `id` ke Pangram atau Copyleaks AI.
       - Jika mode Sovereign Self-Hosted aktif: **Binoculars (`BSD-3-Clause`)** dengan pasangan **`Qwen/Qwen2.5-1.5B` + `Qwen/Qwen2.5-1.5B-Instruct`** (`Apache-2.0`, opsional `7B` pada GPU 24GB), menggunakan ambang batas terkalibrasi khusus korpus **500 skripsi Indonesia pra-2022** agar `FPR <= 1,5%`.
     - **Bahasa Inggris (`en`)**:
       - Jika mode Commercial AI aktif: **Pangram `4.1` async `/task`** (`text.external-api.pangram.com`, `0,0041%` FPR, klasifikasi ternary `Human / AI-Assisted / AI-Generated`) -> fallback **GPTZero `5.0b`** / **Originality `model-5.0`**.
       - Jika mode Sovereign Self-Hosted aktif: Ensemble **ProseGuard `mmBERT-base` INT8 ONNX (`MIT`)** (3-kelas + 64-token span) + **Binoculars**.
     - **Fallback Darurat CPU Tanpa GPU & Tanpa API Key**: Menurunkan status ke `verikarya-stylometric-v2` dengan **label wajib UI & PDF `"Indikator Heuristik (Non-Neural)"`** dan koreksi bias morfologi Indonesia (tidak lagi menalti rata-rata panjang kata Bahasa Indonesia `> 5,4`).
  4. **Perbaikan Pemetaan Offset (`raw_text` Alignment)**: Setiap cuplikan span yang dikembalikan API eksternal dicocokkan balik terhadap indeks karakter **`raw_text`** (memakai *block offset table* dari Stage 0, bukan `prose_joined`!), sehingga sorotan biru (`AI_GENERATED`) dan teal/amber (`AI_PARAPHRASED`, **tanpa warna ungu/violet** sesuai `DESIGN.md` v2.0) mendarat tepat pada kalimat asli di UI & PDF.
  5. **Kalibrasi Turnitin 2026**: `0%` -> `CLEAN`; `1%–19%` -> `LOW_CONFIDENCE_MASKED (*%)` (menahan sorotan untuk mencegah tuduhan palsu); `>= 20%` -> `DETECTED` dengan sorotan per paragraf/kalimat + *disclaimer* akademik wajib.
- **Acceptance Criteria**:
  - **Given** skripsi Bahasa Indonesia pra-2022 (tulisan manusia murni 8.000 kata) dipindai dengan mode `auto`, **When** AI detector berjalan, **Then** sistem merutekan teks ke `gptzero` / `binoculars-qwen2.5-id` (bukan Pangram/Copyleaks), menghasilkan `FPR <= 1,5%`, dan seluruh offset span (jika ada) terverifikasi valid terhadap indeks karakter `raw_text`.

#### Flow F4: Pluggable Commercial Connectors (Copyleaks v3, DrillBit v1) & Hardened Official TCA v1
- **Scoped RLS Webhook Pattern (Wajib di PostgreSQL 17 `FORCE RLS`)**: Seluruh webhook masuk (`TCA`, `Copyleaks`, `DrillBit`, `Midtrans`) wajib mengikat GUC pencarian sempit (`SET LOCAL app.webhook_lookup_ref = :external_ref` pada transaksi baca awal, atau routing per-tenant `/v1/webhooks/{provider}/{tenant_slug}/...` dengan secret per-tenant terenkripsi) sebelum mengkueri `similarity_reports`/`scan_jobs`/`payment_orders`, **memperbaiki bug laten `tca_sync_service.py:189`** yang gagal menemukan baris di bawah role `verikarya_app`.
- **Copyleaks Plagiarism API v3 (`mode = copyleaks_v3`, via pure async `httpx` — nol blocking `requests`)**:
  - Login token `POST https://id.copyleaks.com/v3/account/login/api` (cache token di `redis-cache` selama masa berlaku) -> submit file base64 `PUT /v3/scans/submit/file/{scanId}` dengan **`properties.indexing.exclude = true`** (memaksa `NO_REPOSITORY`!) dan webhook status ber-header rahasia per-tenant `X-VeriKarya-Webhook-Token` -> terima callback `POST /v1/webhooks/copyleaks/{tenant_slug}/completed/{scanId}` -> tarik detail hasil & petakan kecocokan `identical/minorChanges/relatedMeaning` ke tabel `matched_spans` (`L0_EXACT`/`L1_NEAR_VERBATIM`/`L2_PARAPHRASE`) agar langsung kompatibel dengan UI Studio dan generator PDF 1:1 Turnitin!
- **DrillBit API v1 (`mode = drillbit_v1`, via pure async `httpx`)**:
  - Submit dokumen ke `https://s1.drillbitplagiarismcheck.com` pada folder tenant -> job berstatus `AWAITING_EXTERNAL_WEBHOOK` (SLA 10–15 menit) -> terima callback `PUT /v1/webhooks/drillbit/{tenant_slug}` (`paper_id, similarity, download_url, flag`), verifikasi header/IP allowlist, segera balas `200 OK`, enqueue unduh PDF DrillBit tervalidasi SSRF ke S3/MinIO, dan sinkronkan skor ke laporan.
- **Hardened Official Turnitin Core API (`mode = turnitin_tca_v1`)**:
  - Ambil `tca_base_url`, `tca_api_key`, dan `tca_webhook_secret` khusus tenant dari `tenant_provider_configs` (didekripsi in-memory via `cryptography 51.0.1` AES-256-GCM).
  - Cek EULA (`GET /api/v1/eula/latest`); jika server TCA membalas `HTTP 451`, kembalikan `451` terstruktur ke UI agar menampilkan Modal Persetujuan EULA Turnitin resmi sebelum mengulang submisi.
  - Perbaikan **Async PDF Polling**: `export_tca_official_pdf` melakukan polling berbatas eksponensial (`max 15 percobaan`, `2s..8s` jeda, total `<= 60s`) hingga status `COMPLETE`, dan webhook `X-Turnitin-Signature` (HMAC-SHA256 + 300s replay window) menyinkronkan `overall_match_percentage` + breakdown ke `similarity_reports` secara idempoten.
- **Acceptance Criteria**:
  - **Given** webhook Copyleaks/TCA diterima dua kali dengan `event_id` yang sama pada PostgreSQL `FORCE RLS` (`verikarya_app`), **When** diproses, **Then** transaksi menemukan laporan melalui scoped lookup GUC/tenant slug, permintaan kedua dikembalikan `200 OK` (`duplicate_ignored`) tanpa menggandakan span/audit log, dan signature salah ditolak `401 Unauthorized`.

#### Flow F5: Penampil Laporan Split-Screen, Filter Real-Time `T_eligible`, & Ekspor 1:1 PDF
- **Aksi Pengguna**: Membuka laporan selesai di Studio `/`; beralih dengan **toggle mode eksklusif** (*mutually exclusive — mencegah tabrakan `<mark>` pada linear cursor `ProofingCanvas.tsx:153-222`*) antara **Similarity View** (sorotan 5 warna bernomor + `Match Overview` vs `All Sources` + 4 *Match Groups*) dan **AI Writing View** (sorotan biru `AI_GENERATED` & teal/amber `AI_PARAPHRASED`, nol violet sesuai `DESIGN.md` v2.0 + skor kalibrasi + penjelasan sinyal); menyalakan/mematikan filter pengecualian; mengecualikan sumber/span individual dengan alasan audit wajib; atau mengunduh **Current View Originality PDF (Mode B Native Overlay)**, **AI Writing Report PDF**, **Digital Receipt QR**, dan **Original File**.
- **Pemrosesan Logika**: `PATCH /v1/reports/{id}/filters` membaca `matched_spans` dan `document_zones` dari PostgreSQL, menghitung ulang `|T_eligible| = total_words - |excluded_zone_tokens|` (`scoring_version = 2`) dan gabungan interval aktif `O(M log M)` dalam `< 250 ms`, menyimpan state filter, dan mengembalikan breakdown terbarukan. Mode B PDF mempertahankan 100% urutan resmi Turnitin (`Cover Page -> Integrity Overview -> Top Sources -> Integrity Submission`, `pypdfium2` + `pypdf >= 7.0`, `0-AGPL`), dan LibreOffice headless di Docker memastikan file `.docx` juga mendapatkan Mode B native overlay.
- **UI States**: `loading` (skeleton 3-panel + badge "Menghitung ulang..."), `empty` (0% similarity / 0% AI dengan pesan hijau terverifikasi), `success` (navigasi keyboard `J/K`, diff berdampingan, badge `Partial Corpus` bila `degraded_warnings` non-kosong), `error` (toast non-blocking), `disabled` (kontrol filter & exclude terkunci read-only untuk peran `student` pada laporan resmi kampus).

#### Flow F6: Panen Korpus Kampus Indonesia Otomatis (`OAI-PMH 2.0 Harvester Async`)
- **Kondisi Awal**: Admin mendaftarkan atau menyetujui repositori kampus pada tabel `oai_repositories` (EPrints `cgi/oai2`, DSpace `oai/request`, OJS 3 `index.php/.../oai`, Neliti OAI, atau hasil penemuan CORE `location.countryCode:id`).
- **Pemrosesan Logika**: Worker terjadwal `queue_oai_harvest` (cron malam / inkremental per `from=last_harvested_at`) menjalankan **klien OAI-PMH 2.0 pure async `httpx`** yang 100% lewat `validate_outbound_url_async` (`follow_redirects=False`) + **`lxml==6.2.1` hardened `XMLParser(resolve_entities=False, no_network=True, load_dtd=False)`** (anti-XXE & anti-SSRF; tidak memakai `Sickle` sync `requests`!), mematuhi `resumptionToken` dan jeda sopan (`1–2 req/detik` per domain kampus), mengekstrak judul/abstrak/tautan PDF OA, mengunduh PDF dengan SSRF Guard, memecah menjadi chunk 250 kata ber-overlap 50 kata, menghitung `winnowing_hashes BIGINT[]` + embedding `BAAI/bge-m3 halfvec(1024)` (opt-in), dan menyisipkan secara idempoten (`ON CONFLICT content_sha256 DO NOTHING`) ke `corpus_documents` + `corpus_chunks` (**hanya menyimpan sidik jari + fair-use excerpt `<= 500` karakter untuk karya berhak cipta non-CC guna kepatuhan UU Hak Cipta No. 28/2014!**).
- **Pemulihan**: Jika server kampus `503`/timeout, simpan *cursor checkpoint* (`last_resumption_token` / `last_datestamp`) dan jadwalkan ulang dengan *exponential backoff* (`1h -> 6h -> 24h`) tanpa mengulang dari awal.

#### Flow F7: Siklus Checkout Dynamic QRIS Midtrans & Universal Token Ledger *(Opsional B2C Mulfu-Parity)*
- **Kondisi Awal**: Feature flag `VERIKARYA_ENABLE_SELF_SERVE_BILLING=true`.
- **Alur Transaksi**: Pengguna memilih paket (`1x Cek Rp 5.000` atau paket `10/20/30 Token Universal` mulai `Rp 4.500/cek`, berlaku 30 hari) -> API membuat `payment_orders` (`status='PENDING'`, `expires_at = NOW() + 15m`) & meminta Dynamic QRIS ke Midtrans Core API (`httpx`, bukan SDK berat) -> pengguna memindai QRIS -> Midtrans mengirim webhook `POST /v1/webhooks/midtrans` -> server memverifikasi **`SHA512(order_id + status_code + gross_amount + MIDTRANS_SERVER_KEY)`** secara *constant-time* (`hmac.compare_digest`), mencocokkan `gross_amount` eksak, lalu dalam satu transaksi atomik mengubah status order `SETTLED` (menangani notifikasi *out-of-order* bila `settlement` tiba sebelum `pending`) dan mengkreditkan token ke `credit_wallets` + `credit_ledger` (`CREDIT_PURCHASE`).
- **Edge Case & Auto-Refund**: Jika sebuah `scan_job` berbayar gagal permanen akibat galat internal (`FAILED_INTERNAL`) atau timeout webhook eksternal (`FAILED_TIMEOUT`), worker otomatis mengembalikan `1` token (`CREDIT_REFUND`) secara idempoten berdasarkan `(job_id, 'CREDIT_REFUND')` unik — mencegah kehilangan uang pengguna.

---

## Pilar 3: Evaluasi & Keputusan Pemilihan Tech Stack (Format ADR)

Seluruh paket dan versi di bawah ini telah diverifikasi langsung pada registri primer (`PyPI`, `npm`) dan **Google OSV.dev** pada **11 Desember 2026** dengan **`0` kerentanan (CVE)**, **`0` paket halusinasi**, **`0` lisensi GNU AGPL-3.0**, dan **`0` lisensi non-komersial `CC BY-NC-SA` pada jalur komersial** [Terverifikasi: `verify_claims.cjs --check-registry` 2026-12-11].

### ADR-001: Arsitektur Mesin Kemiripan 3-Engine Adaptif
- **Pilihan Ditetapkan**: **3-Engine Adaptive Precision** (`Sovereign Deep v6` + `Copyleaks v3 / DrillBit v1` + `Hardened Institutional TCA v1`).
- **Alasan Teknis**: Mencapai biaya satuan Rp 1.760–2.880/cek pada Sovereign Mode (memungkinkan harga Rp 4.500–5.000/cek setara Mulfu) sambil menyediakan opsi paritas instan Hari-1 via Copyleaks/DrillBit dan paritas legal 100% Turnitin via BYOL TCA v1.
- **Alternatif Dibandingkan**: (1) Pure Commercial Wrapper (`81,84` — margin tergerus biaya API per kata & vendor lock-in tinggi), (2) Pure Sovereign tanpa konektor (`86,37` — *cold-start recall* korpus kampus lambat di bulan 1–2), (3) Unofficial Turnitin Bot (**VETO** — pelanggaran hukum/ToS & risiko kontaminasi repositori).
- **Trade-Off & Mitigasi**: Menambah kompleksitas abstraksi provider -> dimitigasi dengan kontrak tunggal `SimilarityProviderPort` yang seluruh keluarannya dinormalisasi ke `RawMatchSpan` & tabel `matched_spans` yang sama.

### ADR-002: Antrean Pekerjaan Asinkron Terdistribusi (`Taskiq 0.13.0` + `taskiq-redis 1.2.4` + Dual-Redis 8.2.0)
- **Pilihan Ditetapkan**: **`taskiq==0.13.0`** (`MIT`) + **`taskiq-redis==1.2.4`** (`MIT`, deklarasi resmi `redis<9,>=8.0.0`) pada **2 instance Redis terpisah**: **`redis-queue`** (`--maxmemory-policy noeviction --appendonly yes`, durable untuk broker job & Pub/Sub SSE) dan **`redis-cache`** (`--maxmemory 256mb --maxmemory-policy allkeys-lru --save ""`, untuk rate limit, L1 query cache, & JWT denylist), dengan 4 antrean worker terpisah (`queue_fast_ingest`, `queue_deep_retrieval`, `queue_gpu_ml`, `queue_oai_harvest`).
- **Alasan Teknis**: Audit supply-chain menemukan bahwa `arq==0.28.0` mendeklarasikan **`redis[hiredis]<6,>=4.2.0`** — **bentrok keras** dengan `redis==8.2.0` yang terkunci di `requirements.prod.lock` [Terverifikasi: PyPI JSON API 2026-12-11], dan konfigurasi Redis lama di [docker-compose.yml](../infra/docker-compose.yml#L25) (`allkeys-lru --save ""`) akan **menghapus antrean job saat memori penuh**. `taskiq` + `taskiq-redis` mendukung `redis 8.x` secara natif, 100% `asyncio` dengan FastAPI DI, 0 CVE, dan memisahkan durabilitas antrean dari cache LRU.
- **Alternatif Dibandingkan**: (1) `arq==0.28.0` (ditolak: konflik `redis<6`); (2) `celery==5.7.0` (`BSD-3-Clause` — overhead prefork/memori & perlu *sync-to-async bridge*); (3) In-process `asyncio.create_task` (eksisting — non-durable, rusak pada multi-worker).
- **Trade-Off & Mitigasi**: Menambah 1 container Redis ringan (`redis-queue`) di Docker Compose -> overhead RAM hanya `~30 MB` dan menghilangkan risiko kehilangan job berbayar secara permanen.

### ADR-003: Engine Database, Fingerprinting, & Vector Index (`PostgreSQL 17` + `GIN` + `pgvector` C Ext `>= 0.7.0`)
- **Pilihan Ditetapkan**: **PostgreSQL 17** (`pgvector/pgvector:pg17`, membawa **C extension `vector` `0.8.x` >= `0.7.0`** yang wajib untuk `halfvec(1024)` HNSW!), adapter Python **`SQLAlchemy==2.1.10`** (`MIT`), **`asyncpg==0.32.0`** (`Apache-2.0`), **`alembic==1.20.1`** (`MIT`), klien Python **`pgvector==0.5.1`** (`MIT`), dan indeks **GIN `BIGINT[]`** untuk Winnowing; jalur skalabilitas tahap lanjut (>15 juta chunks) ke **`qdrant-client==1.20.0`** (`Apache-2.0`).
- **Alasan Teknis**: Memisahkan secara tegas versi **klien Python `pgvector==0.5.1`** dengan **ekstensi C PostgreSQL `vector >= 0.7.0`** mencegah kegagalan DDL `halfvec` pada managed Postgres lama. Memanfaatkan klaster PostgreSQL 17 + `FORCE ROW LEVEL SECURITY` (`verikarya_app`) eksisting menjaga isolasi multi-tenant tanpa sinkronisasi dua mesin pencarian terpisah.
- **Alternatif Dibandingkan**: (1) Menjalankan OpenSearch + Qdrant + Postgres sejak Hari-1 (over-engineering & menuntut sinkronisasi RLS ganda); (2) SQLite lokal (eksisting — tanpa GIN array, tanpa `pgvector`, tanpa RLS, *write-lock bottleneck*).
- **Trade-Off & Mitigasi**: Di atas `~15–20 juta` chunks, memori HNSW Postgres meningkat -> abstraksi `VectorIndexPort` memungkinkan *drop-in cutover* ke Qdrant, dan skrip migrasi `005` memeriksa `pg_extension.extversion >= '0.7.0'` sebelum membuat kolom `halfvec`.

### ADR-004: Pencarian Web Langsung & Korpus Akademik Indonesia (Async SSRF-Safe + UU Hak Cipta Compliant)
- **Pilihan Ditetapkan**: **Brave Search API** (`USD 5 / 1.000 req`, 50 QPS, ZDR Enterprise) + **Exa API** (`USD 4 / 1.000` Lite Search + `USD 1 / 1.000` `/contents`) + **OpenAlex** + **Crossref** + **DataCite** + **DOAJ** + **OpenAIRE** + **Europe PMC** + **CORE API v3** (berkunci API gratis/VIP) + **Wikipedia ID/EN** + **Klien OAI-PMH 2.0 Pure Async (`httpx==0.29.0` + `lxml==6.2.1` hardened anti-XXE)** untuk repositori EPrints/DSpace/OJS 3 Indonesia (ekosistem RAMA/OpenDOAR/Neliti/CORE-ID). *(Serper.dev diposisikan murni opsional opt-in dengan peringatan ToS).*
- **Alasan Teknis**: **Google Custom Search JSON API telah ditutup untuk pelanggan baru dan dimatikan 1 Januari 2027** [Terverifikasi: https://developers.google.com/custom-search/v1/overview]; **Semantic Scholar (`CC BY-NC`)** tidak boleh aktif default pada SaaS komersial; dan **`Sickle==0.7.0` ditolak** karena memakai `requests` sinkron (`allow_redirects=True`) + parser `lxml` default yang mem-bypass `validate_outbound_url_async` dan membuka vektor XXE! Klien OAI-PMH async murni lewat `httpx` + `lxml` hardened 100% menjaga batas SSRF/XXE dan hanya menyimpan **sidik jari Winnowing + fair-use excerpt `<= 500` karakter** untuk karya non-CC demi kepatuhan **UU Hak Cipta No. 28/2014**.
- **Alternatif Dibandingkan**: (1) `Sickle==0.7.0` (ditolak: SSRF/XXE & blocking event loop); (2) SerpApi (`USD 25 / 1.000` — 5x lebih mahal); (3) SearXNG self-hosted tunggal (rentan blokir CAPTCHA).
- **Trade-Off & Mitigasi**: Menulis klien OAI-PMH 2.0 sendiri (~180 baris Python untuk `Identify`/`ListRecords`/`resumptionToken`) sangat ringan dan jauh lebih aman; biaya query web dikendalikan dengan plafon adaptif `24–45` kueri/skripsi + cache ephemeral 24 jam (patuh ToS Brave).

### ADR-005: Parsing Dokumen & Hidrasi Konten Full-Text (0-AGPL Lock + SSRF-Only Extract)
- **Pilihan Ditetapkan**: **`pypdfium2==5.15.2`** (`BSD-3-Clause/Apache-2.0`), **`pypdf==7.3.1`** (`BSD-3-Clause`), **`python-docx==1.2.0`** (`MIT`), **`trafilatura==2.4.0`** (`Apache-2.0`, instalasi core tanpa extra `[eval]`, **hanya memanggil `trafilatura.extract(html_bytes)` pada byte dari `_download_html_ssrf_safe()`**), **`lxml==6.2.1`** (`BSD-3-Clause`), **`pdfplumber==0.11.11`** (`MIT`, opsional tabel), **`docling==2.158.0`** (`MIT`, opsional PDF 2-kolom), dan LibreOffice headless pada Docker untuk konversi DOCX->PDF Mode B.
- **Alasan Teknis**: Menjaga **100% bebas lisensi GNU AGPL-3.0** (melarang `pymupdf`) sekaligus mencegah bypass SSRF dari `trafilatura.fetch_url()`, mengekstrak teks artikel bersih tanpa menu navigasi, serta menemukan `<meta name="citation_pdf_url">` pada halaman OJS 3 / EPrints.
- **Alternatif Dibandingkan**: `pymupdf` (ditolak: AGPL-3.0); `trafilatura.fetch_url()` (ditolak: mem-bypass per-hop SSRF Guard); Playwright headless untuk semua URL (terlalu berat & lambat).
- **Trade-Off & Mitigasi**: Halaman SPA murni tidak terekstrak `trafilatura.extract()` -> gunakan **Exa `/contents`** fallback hanya untuk URL prioritas tinggi yang mengembalikan `< 150` kata.

### ADR-006: Penyelarasan Teks Bilingual L0–L3 & Deteksi Bahasa (0-NC License Clean)
- **Pilihan Ditetapkan**: **`lingua-language-detector==2.2.0`** (`Apache-2.0`), **`pysbd==0.3.4`** (`MIT`), **`snowballstemmer==3.2.1`** (`BSD-3-Clause`, **secara natif mendukung `'indonesian'` DAN `'english'`** [Terverifikasi: https://pypi.org/project/snowballstemmer/]), **`RapidFuzz==3.14.7`** (`MIT`), **`datasketch==2.0.0`** (`MIT`), serta opt-in Fase 3 **`FlagEmbedding==1.4.2`** / **`sentence-transformers==6.3.0`** (`Apache-2.0`) dengan model **`BAAI/bge-m3`** (`MIT`) + **`BAAI/bge-reranker-v2-m3`** (`Apache-2.0`) dan **`onnxruntime==1.32.0`** (`MIT`).
- **Alasan Teknis**: Audit lisensi primer menemukan bahwa meskipun kode **`PySastrawi`** berlisensi MIT, **kamus kata dasar Kateglo yang dibundel di dalamnya berlisensi `CC-BY-NC-SA 3.0` (Non-Commercial)** [Terverifikasi: https://github.com/har07/PySastrawi/blob/master/README.md]! Menggantinya dengan **`snowballstemmer==3.2.1` (`BSD-3-Clause`)** untuk kedua bahasa (`'indonesian'` + `'english'`) menjaga **100% kepatuhan lisensi komersial** tanpa mengorbankan performa stemming (menggunakan instance *thread-local* + LRU cache token unik, selesai `< 30 ms` untuk 25.000 kata!).
- **Alternatif Dibandingkan**: `PySastrawi` (ditolak untuk SaaS komersial: kamus Kateglo `CC-BY-NC-SA 3.0`); LLM-as-a-Judge per paragraf (biaya & latensi terlalu tinggi); lexical-only tanpa semantik (gagal parafrase/EN↔ID).
- **Trade-Off & Mitigasi**: Algoritma Snowball Indonesian bersifat *rule-based* (sedikit kurang agresif pada kata tak baku dibanding kamus Kateglo) -> justru menguntungkan karena mengurangi *over-stemming false positive* pada istilah ilmiah!

### ADR-007: Deteksi Penulisan AI Hibrida Berbasis Bahasa (Commercial-Safe & CPU-First)
- **Pilihan Ditetapkan**:
  - **Commercial Routing (Bahasa Indonesia / Campuran)**: **GPTZero API (`Model 4.2m`, via pure async `httpx`)** *(verified mendukung Bahasa Indonesia, zero API retention)* -> fallback **Originality.ai v3 (`model-5.0`, `storeScan=false`)**.
  - **Commercial Routing (Bahasa Inggris)**: **Pangram `4.1` API (async `/task` pada `text.external-api.pangram.com` via `httpx` / `pangram-sdk==1.2.0`)** *(0,0041% FPR, ternary Human/AI-Assisted/AI-Generated)* -> fallback **GPTZero `5.0b`**.
  - **Sovereign Self-Hosted Neural Worker (Biaya API `Rp 0`)**: Fase 1–2 CPU-friendly **ProseGuard `mmBERT-base` INT8 ONNX (`MIT`, `296 MB`, `8.192` token)** di worker terisolasi `queue_ml_cpu` untuk EN/multilingual; Fase 3 opt-in autoscaling GPU worker **Binoculars (`ahans30/Binoculars`, `BSD-3-Clause`)** dengan pasangan **`Qwen/Qwen2.5-1.5B` + `Qwen/Qwen2.5-1.5B-Instruct`** (`Apache-2.0`; **hindari `Qwen2.5-3B` dan `72B`** yang berlisensi non-Apache!) dikalibrasi pada 500 skripsi Indonesia pra-2022 (`FPR <= 1,5%`).
- **Alasan Teknis**: Menghilangkan ketergantungan pada heuristik regex (`verikarya-stylometric-v1`), memperbaiki bug Originality `"multilang"` yang pensiun `11 Des 2026`, melarang **`Open Pangram` (`CC BY-NC-SA 4.0`)** dan **`Qwen2.5-3B/72B`** di SaaS komersial, menjaga Fase 1–2 tetap 100% CPU-friendly agar COGS Sovereign masuk di harga Mulfu Rp 4.500–5.000/cek, serta mencegah pengiriman teks `id` ke detektor non-`id`.
- **Alternatif Dibandingkan**: Menjalankan dua model `Qwen2.5-7B` FP16 (~28 GB VRAM) sejak Hari-1 (ditolak: meledakkan biaya GPU & melampaui ekonomi Rp 5.000/cek); memakai heuristik saja (ditolak: gagal di EMNLP 2026).
- **Trade-Off & Mitigasi**: ProseGuard belum punya benchmark resmi skripsi Indonesia -> di Fase 1–2 Bahasa Indonesia memakai GPTZero `4.2m` (tier AI Pro) atau dilabeli eksplisit hingga Binoculars `Qwen2.5-1.5B` selesai dikalibrasi pada 500 skripsi pra-2022 di Fase 3.

### ADR-008: Frontend Studio & Penampil Laporan (`Next.js 16.5.1` + `React 19.3.1` + `DESIGN.md v2.0`)
- **Pilihan Ditetapkan**: Mempertahankan **`next==16.5.1`**, **`react==19.3.1`**, **`typescript==7.0.2`**, **`zod==4.6.7`**, **`lucide-react==1.89.0`**, batas `proxyClientMaxBodySize: "100mb"` / `proxyTimeout: 90_000` di [next.config.ts](../apps/web/next.config.ts#L25-L28), dan token **`DESIGN.md` v2.0** (zero-regression, **nol warna ungu/violet!**), dengan tambahan opsional **`pdfjs-dist==6.5.438`** (`Apache-2.0`) di Fase 4.
- **Alasan Teknis**: Frontend eksisting sudah cepat (`O(log S + k)` binary search span) dan patuh CSP tanpa `'unsafe-eval'`. Mengunggah batch `<= 10` file secara **per-file async** menghindari batas 100 MB proxy Next.js, dan **mode toggle eksklusif** (*Similarity View* vs *AI Writing View*) mencegah tabrakan cursor linear di `ProofingCanvas.tsx:153-222`.
- **Alternatif Dibandingkan**: Merender `<mark>` Similarity dan AI bersarang bersamaan (ditolak: merusak `cursor = relE` & melanggar keterbacaan visual); migrasi framework baru (ditolak: churn tanpa naikkan akurasi).
- **Trade-Off & Mitigasi**: Fitur B2C (`/check`, `/orders/[id]`) dipisahkan ke rute modular di belakang *feature flag* sehingga Studio Kampus `/` tetap bersih dan `DESIGN.md` v2.0 tidak berubah.

### ADR-009: Keamanan Rahasia, Object Storage, Konektor Eksternal Pure Async, & Observabilitas
- **Pilihan Ditetapkan**: **`cryptography==51.0.1`** (`Apache-2.0/BSD-3-Clause`, AES-256-GCM envelope encryption), **`boto3==1.44.22`** (`Apache-2.0`, S3/MinIO/R2), **pure async `httpx==0.29.0`** (`BSD-3-Clause`) untuk **seluruh** konektor eksternal (Copyleaks v3, DrillBit v1, Midtrans Dynamic QRIS `SHA-512`, GPTZero `4.2m`, Pangram `4.1`, Exa, Brave — **menghindari SDK sinkron berbasis `requests` seperti `copyleaks` & `midtransclient` agar event loop FastAPI/Taskiq tidak pernah terblokir!**), serta **`opentelemetry-api==1.46.1`** (`Apache-2.0`) + **`prometheus-client==0.26.0`** (`Apache-2.0/BSD-2-Clause`).
- **Alasan Teknis**: Penyimpanan lokal tidak kompatibel dengan klaster worker terdistribusi; envelope encryption mengamankan API key & webhook secret per-tenant; pure async `httpx` menjaga throughput tinggi & kontrol per-hop SSRF penuh.
- **Alternatif Dibandingkan**: Memakai SDK sinkron `copyleaks==6.1.0` / `midtransclient==1.4.2` (ditolak: memblokir event loop `asyncio` dan menambah dependensi `requests` terpisah dari `httpx`).
- **Trade-Off & Mitigasi**: Perlu menulis kontrak typed Pydantic sendiri untuk payload Copyleaks/DrillBit/Midtrans -> justru meningkatkan keamanan validasi skema & mudah diuji dengan `httpx.MockTransport`.

---

## Pilar 4: Rancangan Arsitektur Sistem, Data, & Kontrak Teknis

### 4.1 Topologi Arsitektur Komponen & Aliran Data Makro

```mermaid
flowchart TB
    subgraph Clients["Lapisan Klien & Ekosistem Eksternal"]
        STUDIO["Next.js 16.5.1 Studio + Self-Serve /check + /verify/[code]"]
        LMS["OJS 3 / Moodle LTI / Admin OAI Console"]
    end

    subgraph EdgeAPI["Lapisan API Gateway Stateless (FastAPI 0.165+)"]
        GW["REST API + SSE Streamer + RBAC + Rate Limiter (Redis)"]
        WH["Signed Webhook Receiver (TCA HMAC-SHA256, Copyleaks, DrillBit, Midtrans SHA-512)"]
    end

    subgraph Brokers["Broker, Cache, & Object Storage (Dual-Redis Terisolasi)"]
        REDISQ["redis-queue 8.2.0 (noeviction + AOF: Taskiq Broker & PubSub SSE)"]
        REDISC["redis-cache 8.2.0 (256MB allkeys-lru: L1 Query Cache 24h, Rate Limit, JWT Denylist)"]
        S3["S3 / MinIO / R2 (AES-256 Encrypted Manuscripts & Official PDFs)"]
    end

    subgraph Workers["Klaster Worker Asinkron Independen (Taskiq 0.13.0 + taskiq-redis 1.2.4)"]
        W_ING["Pool 1: queue_fast_ingest (Forensik, Parse, Zoning, Lingua)"]
        W_RET["Pool 2: queue_deep_retrieval (GIN Pre-Filter, 2-Pass Brave/Exa + OA APIs, httpx SSRF-safe trafilatura/PDF Hydration)"]
        W_ML["Pool 3: queue_ml_cpu / queue_gpu_ml (ProseGuard ONNX CPU + Opt-In BAAI/bge-m3 + Binoculars Qwen2.5-1.5B)"]
        W_EXT["Pool 4: External Adapters Pure Async httpx (Copyleaks v3, DrillBit v1, TCA v1, GPTZero 4.2m, Pangram 4.1)"]
        W_OAI["Cron Pool: queue_oai_harvest (Async httpx OAI-PMH + lxml anti-XXE: RAMA/EPrints/DSpace/Neliti/CORE-ID)"]
    end

    subgraph Data["Lapisan Penyimpanan Persisten"]
        PG["PostgreSQL 17 (FORCE RLS verikarya_app + corpus_chunks GIN bigint[] + pgvector C ext >=0.7 halfvec(1024) HNSW)"]
    end

    STUDIO --> GW
    LMS --> GW
    GW --> PG
    GW --> REDISQ
    GW --> REDISC
    GW --> S3
    WH --> PG
    WH --> REDISQ
    REDISQ --> W_ING
    W_ING --> W_RET
    W_RET --> W_ML
    W_RET --> W_EXT
    W_RET --> REDISC
    W_ING --> PG
    W_RET --> PG
    W_RET --> S3
    W_ML --> PG
    W_EXT --> PG
    W_EXT --> S3
    W_OAI --> PG
```

### 4.2 Struktur Direktori & Modularitas Monorepo (Evolusi Bersih dari Codebase Eksisting)

Mempertahankan batas Clean Architecture eksisting tanpa *breaking rename*:

```text
Turnitin/
├── apps/web/src/
│   ├── app/
│   │   ├── page.tsx                         # Studio 3-Panel (Similarity + AI View Toggle)
│   │   ├── verify/[code]/page.tsx           # Verifikasi QR Publik
│   │   ├── check/page.tsx                   # [BARU] B2C Self-Serve Upload & Preset Filter (Feature-flagged)
│   │   ├── orders/[id]/page.tsx             # [BARU] Pelacak Order QRIS & Batch Progress
│   │   └── admin/corpus/page.tsx            # [BARU] Konsol OAI-PMH & Engine Keys per Tenant
│   └── components/
│       ├── ProofingCanvas.tsx               # [UPGRADE] Overlay Similarity + AI Blue/Purple Highlights
│       ├── UploadPolicyDesk.tsx             # [UPGRADE] Batch <=10 file, Engine Selector, Preset Filter
│       └── inspector/
│           ├── InspectorAiTab.tsx           # [BARU] Rincian AI per Bahasa, Sinyal, & Disclaimer
│           └── ProviderSyncPanel.tsx        # [BARU] Kontrol TCA v1 (EULA 451, Viewer, PDF) / Copyleaks / DrillBit
├── packages/
│   ├── similarity_core/src/similarity_core/
│   │   ├── stemming.py                      # [BARU] snowballstemmer (BSD-3-Clause ID + EN) cached stemmer
│   │   ├── language.py                      # [BARU] Wrapper lingua-language-detector per paragraf
│   │   ├── query_planner.py                 # [BARU] Domain-agnostic 2-pass adaptive short-phrase planner
│   │   ├── aligner.py                       # [UPGRADE] Dual-track surface+stemmed L0-L1 + semantic hook L2-L3
│   │   ├── interval_union.py                # [UPGRADE] Perbaikan denominator |T_eligible| berversi (scoring_version)
│   │   └── zoning.py                        # [UPGRADE] Narrative citation ID + BAB VI Daftar Pustaka
│   ├── semantic_engine/src/semantic_engine/ # [BARU] Opt-in BAAI/bge-m3 encoder + bge-reranker-v2-m3 cross-encoder
│   ├── ai_detector/src/ai_detector/
│   │   ├── providers.py                     # [UPGRADE] GPTZero 4.2m, Pangram 4.1, Originality 5.0, raw_text offset fix
│   │   ├── neural_local.py                  # [BARU] ProseGuard mmBERT INT8 ONNX (CPU) + opt-in Binoculars Qwen2.5-1.5B
│   │   └── router.py                        # [BARU] Language-aware router (ID vs EN) + calibration
│   ├── external_plagiarism/src/             # [BARU] SimilarityProviderPort + pure async httpx Copyleaks v3 & DrillBit v1
│   ├── oai_harvester/src/oai_harvester/     # [BARU] Pure async httpx OAI-PMH 2.0 + lxml anti-XXE + chunker UU Hak Cipta
│   ├── tca_adapter/                         # [UPGRADE] Async PDF polling & EULA helper
│   ├── citation_auditor/                    # [UPGRADE] Fallback Garuda/OpenAlex non-DOI
│   └── turnitin_pdf/                        # [PERTAHANKAN 0-AGPL] Mode A/B + label AI provider/heuristik
├── services/api/src/verikarya_api/
│   ├── core/crypto.py                       # [BARU] AES-256-GCM envelope encryption untuk tenant API keys & webhook secrets
│   ├── infrastructure/
│   │   ├── s3_storage.py                    # [BARU] ObjectStoragePort (LocalFileStore / S3ObjectStore)
│   │   ├── corpus_clients.py                # [UPGRADE] Brave + Exa + CORE-keyed (hapus Google CSE & S2 default)
│   │   └── oa_hydrator.py                   # [UPGRADE] httpx SSRF-safe + trafilatura.extract + citation_pdf_url + cache
│   ├── workers/                             # [BARU] Taskiq Worker Entrypoints (ingest, retrieval, ml, oai)
│   ├── routers/
│   │   ├── webhooks.py                      # [UPGRADE] Scoped RLS GUC + TCA + Copyleaks + DrillBit + Midtrans SHA-512
│   │   ├── billing.py                       # [BARU] Feature-flagged Midtrans QRIS & Universal Token API
│   │   └── admin_oai.py                     # [BARU] Manajemen OAI-PMH & Provider Config per Tenant
│   └── services/
│       ├── job_queue.py                     # [UPGRADE] Taskiq + Redis PubSub SSE + DB scan_jobs persistence
│       └── scan_service.py                  # [UPGRADE] Multi-engine dispatch + query_hashes GIN pass + scoring_version=2
└── infra/migrations/
    ├── 004_durable_jobs_and_provider_configs.{up,down}.sql
    ├── 005_corpus_chunks_gin_pgvector_oai_cache.{up,down}.sql
    └── 006_optional_b2c_billing_ledger.{up,down}.sql
```

### 4.3 Desain Model Data & Skema PostgreSQL 17 (Migration `004–006` + `FORCE RLS`)

Melanjutkan 8 tabel ORM eksisting (`tenants`, `users`, `submissions`, `corpus_documents`, `similarity_reports`, `matched_spans`, `citation_audits`, `report_audit_logs`) tanpa merusak data lama:

```sql
-- ============================================================================
-- MIGRATION 004: Durable Scan Jobs & Encrypted Per-Tenant Provider Configs
-- ============================================================================
CREATE TABLE scan_jobs (
    id UUID PRIMARY KEY,
    batch_id UUID,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    submission_id UUID REFERENCES submissions(id) ON DELETE SET NULL,
    report_id UUID REFERENCES similarity_reports(id) ON DELETE SET NULL,
    idempotency_key VARCHAR(128),
    engine_mode VARCHAR(32) NOT NULL DEFAULT 'verikarya_sovereign_v6'
        CHECK (engine_mode IN ('verikarya_sovereign_v6', 'copyleaks_v3', 'drillbit_v1', 'turnitin_tca_v1')),
    external_scan_id VARCHAR(128),
    status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',
    stage_idx SMALLINT NOT NULL DEFAULT 0,
    progress_pct SMALLINT NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
    initial_filters_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_code VARCHAR(64),
    error_detail TEXT,
    attempt_count SMALLINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX uq_scan_jobs_tenant_idemp
    ON scan_jobs (tenant_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX idx_scan_jobs_tenant_created ON scan_jobs (tenant_id, created_at DESC, id DESC);
CREATE INDEX idx_scan_jobs_external ON scan_jobs (engine_mode, external_scan_id) WHERE external_scan_id IS NOT NULL;

CREATE TABLE tenant_provider_configs (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    provider_code VARCHAR(32) NOT NULL
        CHECK (provider_code IN ('turnitin_tca', 'copyleaks', 'drillbit', 'gptzero', 'pangram', 'originality', 'brave', 'exa')),
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    base_url TEXT,
    encrypted_credentials BYTEA NOT NULL, -- AES-256-GCM ciphertext
    encryption_nonce BYTEA NOT NULL,      -- 96-bit unique nonce
    key_version SMALLINT NOT NULL DEFAULT 1,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, provider_code)
);

-- ============================================================================
-- MIGRATION 005: Corpus Chunks (GIN + pgvector halfvec), Zones, OAI & Cache
-- ============================================================================
CREATE TABLE document_zones (
    id BIGSERIAL PRIMARY KEY,
    submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    zone_type VARCHAR(32) NOT NULL
        CHECK (zone_type IN ('FRONT_MATTER', 'ABSTRACT', 'BODY', 'BLOCK_QUOTE', 'INLINE_QUOTE', 'INLINE_CITATION', 'BIBLIOGRAPHY')),
    char_start INT NOT NULL,
    char_end INT NOT NULL,
    token_start INT NOT NULL,
    token_end INT NOT NULL,
    language_code VARCHAR(8) NOT NULL DEFAULT 'id',
    confidence REAL NOT NULL DEFAULT 1.0
);
CREATE INDEX idx_doc_zones_sub_tok ON document_zones (submission_id, token_start);

CREATE TABLE corpus_chunks (
    id BIGSERIAL PRIMARY KEY,
    corpus_doc_id UUID NOT NULL REFERENCES corpus_documents(id) ON DELETE CASCADE,
    tenant_id UUID, -- NULL = global public OA/OAI-PMH corpus; non-NULL = private tenant repo
    chunk_index INT NOT NULL,
    language_code VARCHAR(8) NOT NULL DEFAULT 'id',
    license_class VARCHAR(24) NOT NULL DEFAULT 'FAIR_USE_EXCERPT'
        CHECK (license_class IN ('OPEN_ACCESS_CC', 'TENANT_OWNED', 'FAIR_USE_EXCERPT')),
    chunk_text TEXT, -- NULL untuk mode fingerprint-only; <= 500 char untuk FAIR_USE_EXCERPT (UU Hak Cipta 28/2014)
    stemmed_text TEXT NOT NULL DEFAULT '',
    winnowing_hashes BIGINT[] NOT NULL,
    embedding halfvec(1024), -- Wajib PostgreSQL pgvector C extension >= 0.7.0 (0.8.x pada pgvector:pg17)
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (corpus_doc_id, chunk_index)
);
ALTER TABLE similarity_reports ADD COLUMN IF NOT EXISTS scoring_version SMALLINT NOT NULL DEFAULT 1;
CREATE INDEX idx_corpus_chunks_winnowing_gin ON corpus_chunks USING GIN (winnowing_hashes);
CREATE INDEX idx_corpus_chunks_embedding_hnsw ON corpus_chunks
    USING hnsw (embedding halfvec_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX idx_corpus_chunks_tenant ON corpus_chunks (tenant_id) WHERE tenant_id IS NOT NULL;

CREATE TABLE oai_repositories (
    id UUID PRIMARY KEY,
    tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE, -- NULL = national Indonesian OAI feed
    name VARCHAR(255) NOT NULL,
    domain VARCHAR(255) NOT NULL,
    oai_base_url TEXT NOT NULL UNIQUE,
    software_type VARCHAR(32) NOT NULL DEFAULT 'eprints'
        CHECK (software_type IN ('eprints', 'dspace', 'ojs3', 'neliti', 'core_id', 'custom')),
    allow_http_fallback BOOLEAN NOT NULL DEFAULT FALSE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    last_datestamp VARCHAR(32),
    last_resumption_token TEXT,
    total_indexed_docs INT NOT NULL DEFAULT 0,
    last_error TEXT,
    last_synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE hydration_cache (
    url_sha256 CHAR(64) PRIMARY KEY,
    canonical_url TEXT NOT NULL,
    domain VARCHAR(255) NOT NULL,
    content_type VARCHAR(32) NOT NULL CHECK (content_type IN ('pdf', 'html')),
    extracted_title VARCHAR(500) NOT NULL DEFAULT '',
    extracted_text TEXT NOT NULL,
    word_count INT NOT NULL DEFAULT 0,
    discovered_pdf_url TEXT,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_hydration_cache_expires ON hydration_cache (expires_at);

-- ============================================================================
-- MIGRATION 006: Optional B2C Self-Serve Orders & Universal Token Ledger
-- ============================================================================
CREATE TABLE credit_wallets (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    balance INT NOT NULL DEFAULT 0 CHECK (balance >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE payment_orders (
    id UUID PRIMARY KEY,
    order_code VARCHAR(64) NOT NULL UNIQUE,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    package_code VARCHAR(32) NOT NULL,
    token_qty INT NOT NULL CHECK (token_qty > 0),
    gross_amount_idr INT NOT NULL CHECK (gross_amount_idr > 0),
    provider VARCHAR(32) NOT NULL DEFAULT 'midtrans_qris',
    provider_transaction_id VARCHAR(128),
    qris_payload TEXT,
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'SETTLED', 'EXPIRED', 'CANCELLED', 'FAILED')),
    expires_at TIMESTAMPTZ NOT NULL,
    settled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_payment_orders_user_created ON payment_orders (user_id, created_at DESC, id DESC);

CREATE TABLE credit_ledger (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    entry_type VARCHAR(24) NOT NULL
        CHECK (entry_type IN ('CREDIT_PURCHASE', 'CREDIT_PROMO', 'DEBIT_SCAN', 'CREDIT_REFUND', 'EXPIRE_SWEEP')),
    delta INT NOT NULL,
    ref_id VARCHAR(128) NOT NULL, -- order_code atau scan_job_id
    expires_at TIMESTAMPTZ,       -- Berlaku 30 hari untuk paket token universal
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, entry_type, ref_id)
);

-- ============================================================================
-- ENFORCE ROW LEVEL SECURITY (FORCE RLS via role verikarya_app)
-- ============================================================================
ALTER TABLE scan_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE scan_jobs FORCE ROW LEVEL SECURITY;
ALTER TABLE tenant_provider_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_provider_configs FORCE ROW LEVEL SECURITY;
ALTER TABLE document_zones ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_zones FORCE ROW LEVEL SECURITY;
ALTER TABLE corpus_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE corpus_chunks FORCE ROW LEVEL SECURITY;
ALTER TABLE credit_wallets ENABLE ROW LEVEL SECURITY;
ALTER TABLE credit_wallets FORCE ROW LEVEL SECURITY;
ALTER TABLE payment_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE payment_orders FORCE ROW LEVEL SECURITY;
ALTER TABLE credit_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE credit_ledger FORCE ROW LEVEL SECURITY;

CREATE POLICY rls_corpus_chunks_read ON corpus_chunks
    USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);
-- Scoped lookup policy untuk webhook masuk di bawah verikarya_app (memperbaiki bug laten tca_sync_service.py:189)
CREATE POLICY rls_scan_jobs_webhook_lookup ON scan_jobs FOR SELECT
    USING (
        tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
        OR (external_scan_id IS NOT NULL AND external_scan_id = NULLIF(current_setting('app.webhook_lookup_ref', true), ''))
    );
```

### 4.4 Spesifikasi Kontrak Komunikasi API (REST, SSE, & Webhooks)

Seluruh galat API memakai skema JSON terstandar (RFC 9457 *Problem Details* yang tetap mempertahankan field `detail` untuk backward-compatibility frontend eksisting):

```json
{
  "type": "https://verikarya.local/errors/minimum-word-count",
  "title": "Minimum Word Count Not Met",
  "status": 422,
  "code": "MINIMUM_WORD_COUNT_NOT_MET",
  "detail": "Naskah harus memiliki minimal 50 kata untuk dianalisis kemiripannya.",
  "request_id": "req_9f4e2a1c"
}
```

| Method & Endpoint | Auth & Rate Limit | Request Contract | Response Contract |
| :--- | :--- | :--- | :--- |
| `POST /v1/submissions/async` | Bearer JWT + `Idempotency-Key`; `30 req/min` | `multipart/form-data`: `file` (`<= 50 MB` per request, opsional `batch_id` untuk mengelompokkan 1..10 file secara paralel di bawah batas `100mb` Next.js proxy), `engine_mode`, `deposit_policy`, preset filter awal, `ai_mode` | `202 Accepted`: `{ "batch_id", "job_id", "filename", "status", "stream_url", "tokens_debited" }` |
| `GET /v1/submissions/jobs/{job_id}/events` | Bearer JWT (owner / reviewer tenant) | Query `?last_event_id=` (resume SSE setelah putus koneksi) | `text/event-stream`: event `stage`, `degraded`, `complete`, `error`, `: keepalive` tiap 15s (didukung `redis-queue` Pub/Sub lintas-replica) |
| `PATCH /v1/reports/{report_id}/filters` | Bearer JWT (`instructor`/`admin`, atau owner pada mode `self_serve`); `60 req/min` | JSON `{ "exclude_quotes", "exclude_bibliography", "exclude_citations", "exclude_abstract", "exclude_small_match_words", "exclude_small_match_pct" }` | `200 OK`: `FullReportResponse` terbarukan `< 250ms` dengan `scoring_version`, `eligible_word_count`, `similarity_index_pct`, `top_sources`, `all_sources` |
| `POST /v1/reports/{report_id}/rescan` | Bearer JWT (`instructor`/`admin`); `10 req/min` | JSON `{ "engine_mode": "verikarya_sovereign_v6", "ai_mode": "auto" }` | `202 Accepted`: `{ "job_id", "status": "QUEUED", "stream_url" }` *(diubah dari sinkron ke asinkron Taskiq agar tidak pernah timeout di batas 90s proxy!)* |
| `POST /v1/reports/{report_id}/tca/pdf` | Bearer JWT (`instructor`/`admin`) | Empty / `{ "poll_timeout_seconds": 45 }` | `200 OK` (`application/pdf`) setelah polling selesai, atau `202 Accepted` + `pdf_job_id` bila Turnitin >45s |
| `POST /v1/webhooks/copyleaks/{tenant_slug}/{status}/{scan_id}` | Header `X-VeriKarya-Webhook-Token` per-tenant (constant-time) | Payload resmi Copyleaks v3 `completed` / `error` | `200 OK` instan -> enqueue Taskiq normalizer |
| `PUT /v1/webhooks/drillbit/{tenant_slug}` | Bearer/Token header per-tenant + IP Allowlist DrillBit | `{ "paper_id", "similarity", "download_url", "flag" }` | `200 OK` instan -> enqueue Taskiq PDF fetcher |
| `POST /v1/webhooks/midtrans` | Verifikasi `SHA512(order_id+status_code+gross_amount+ServerKey)` + cek `transaction_status`, `fraud_status`, & exact `gross_amount` | Payload notifikasi QRIS Midtrans | `200 OK` idempoten -> transaksi atomik `SETTLED` + `CREDIT_PURCHASE` |
| `POST /v1/admin/oai-repositories` | Bearer JWT (`institution_admin`/`super_admin`) | `{ "name", "oai_base_url", "software_type", "allow_http_fallback" }` | `201 Created` + trigger tes `verb=Identify` berproteksi SSRF |
| `POST /v1/admin/providers/{provider_code}` | Bearer JWT (`institution_admin`) | `{ "enabled", "base_url", "api_key", "email" }` | `200 OK`: `{ "provider_code", "enabled", "key_masked": "****abcd" }` *(plaintext key tidak pernah dikembalikan!)* |

### 4.5 Arsitektur Keamanan (*Security-by-Design*)

1. **Batas Kepercayaan (*Trust Boundaries*)**:
   - **Internet -> Edge/API**: Wajib TLS 1.3, header OWASP (`Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, CSP ketat tanpa `'unsafe-eval'`), CIDR-aware `VERIKARYA_TRUSTED_PROXIES`, rate limiting Redis sliding window, dan **Redis JWT Denylist (`vk:jwt:revoked:{jti}`)** agar logout/pencabutan token berlaku lintas semua replica API.
   - **API/Worker -> Internet Eksternal (SSRF Defense)**: Setiap panggilan keluar (API web, OAI-PMH, hidrasi HTML/PDF, unduhan DrillBit) wajib melewati `validate_outbound_url_async` dengan `follow_redirects=False` dan pengecekan IP `is_global` per-hop (memblokir `10.0.0.0/8`, `127.0.0.0/8`, `169.254.169.254`, IPv4-mapped IPv6, link-local, dan private CIDR). Pengecualian port `80` hanya berlaku untuk domain `.ac.id`/`.go.id` yang terdaftar eksplisit di `oai_repositories` dengan `allow_http_fallback=true` dan tetap menegakkan blokir IP privat.
   - **API/Worker -> PostgreSQL**: Koneksi aplikasi menggunakan role `verikarya_app` (`NOSUPERUSER NOBYPASSRLS`) dengan `SET LOCAL app.current_tenant_id` di setiap transaksi; public QR `/v1/verify/{code}` hanya mengikat `app.public_receipt_code`.
   - **Data Eksternal sebagai Untrusted DATA**: Seluruh teks PDF, halaman HTML terhidrasi, respons JSON pihak ketiga, dan metadata OAI-PMH diperlakukan murni sebagai data; *escaping* ketat pada ReportLab XML/PDF dan React JSX mencegah XSS dan PDF injection.
   - **Rahasia & Kredensial**: Kunci master enkripsi (`VERIKARYA_KMS_MASTER_KEY`, >= 32 byte base64) disuntikkan dari secret manager (Vault/AWS KMS/Doppler), tidak pernah ditulis di repo atau log; API key per-tenant disimpan terenkripsi AES-256-GCM dengan nonce 96-bit unik per pembaruan.
   - **Privasi UU PDP No. 27 Tahun 2022**: Mode default `NO_REPOSITORY`; berkas mentah mode `NO_REPOSITORY` otomatis dihapus permanen oleh cron purge setelah `7 hari` (dapat diatur 1–14 hari); tombol *Right to Erasure* (`DELETE /v1/submissions/{id}`) menghapus objek S3/MinIO + semua baris DB dalam `< 60 detik`.

### 4.6 Strategi Performa, Concurrency, & Multi-Layer Caching

1. **L1 Redis Query Result Cache (`redis-cache`, `TTL 24 jam`, kunci `vk:qcache:{provider}:{sha256(normalized_query)}`)**: Frasa akademik pendek yang muncul di banyak skripsi tidak memukul Brave/Exa/OpenAlex berulang kali dalam 24 jam -> menekan biaya API web `35%–50%` sekaligus patuh ToS mesin pencari (tidak menyimpan ulang indeks SERP jangka panjang).
2. **L2 Persistent Hydration Cache (`redis-cache + PostgreSQL hydration_cache`, `TTL 24 jam` untuk HTML web / `TTL 14–30 hari` khusus PDF Open Access CC)**: Setiap PDF Open Access yang pernah diekstrak oleh `trafilatura.extract`/`pypdf` disimpan bersama `discovered_pdf_url` -> membangun aset *recall* majemuk tanpa melanggar hak cipta.
3. **L3 PostgreSQL Pre-Filter (`GIN bigint[]` + `pgvector halfvec HNSW`)**: Mengeliminasi pemuatan O(N) seluruh baris `corpus_documents` ke RAM Python; hanya top-60 kandidat dengan irisan sidik jari Winnowing tertinggi atau jarak kosinus terdekat yang dihidrasi untuk penyelarasan presisi karakter.
4. **Concurrency & Circuit Breakers**: *Semaphore* terpisah per upstream (`Brave: 10`, `Exa: 10`, `OpenAlex: 6`, `Crossref: 5`, `CORE: 4`, `Hydration: 12`), *sliding failure counter* per host (trip 60 detik bila `429/5xx >= 3` berturut-turut), dan *adaptive budget reallocation* (memindahkan sisa anggaran waktu dari provider yang *tripped* ke provider yang sehat).
