# Laporan Riset Mendalam: Standar PRD Production-Ready, Mekanisme Turnitin, API Korpus Ilmiah, & Audit Ekosistem GitHub (Plugin, Tools, MCP, dan Skill)

- **Tanggal Riset & Verifikasi**: 9 Desember 2026 (Pembaruan `v2.0`)
- **Tujuan Dokumen**: Menjadi fondasi riset berbasis bukti (*evidence-grounded*) untuk PRD, OpenSpec, dan Rencana Implementasi Teknikal aplikasi pengecekan kemiripan teks (*similarity checker*) setara Turnitin 1:1 untuk karya tulis ilmiah.
- **Standar Epistemik**: Setiap klaim kritikal diberi label `[Terverifikasi: <sumber>]`, `[Kemungkinan: <sumber>]`, atau `[Tidak Diketahui]`. Seluruh versi paket dan status kerentanan telah diverifikasi terhadap registri primer (`npm`, `PyPI`, GitHub API) dan Google OSV.dev pada `2026-12-09`.

---

## Daftar Isi
1. [Standar PRD Production-Ready (2026)](#1-standar-prd-production-ready-2026)
2. [Konteks Regulasi & Integritas Akademik Indonesia](#2-konteks-regulasi--integritas-akademik-indonesia)
3. [Cara Kerja Turnitin & Algoritma Similarity State-of-the-Art](#3-cara-kerja-turnitin--algoritma-similarity-state-of-the-art)
4. [Audit Ekosistem GitHub: Plugin, Tools, MCP Server, & Agent Skills](#4-audit-ekosistem-github-plugin-tools-mcp-server--agent-skills)
5. [Matriks API Basis Data Publikasi Ilmiah & Pencarian Web (2026)](#5-matriks-api-basis-data-publikasi-ilmiah--pencarian-web-2026)
6. [Kesimpulan & Rekomendasi Strategis](#6-kesimpulan--rekomendasi-strategis)

---

## 1. Standar PRD Production-Ready (2026)

### 1.1 Perbedaan MRD, PRD, dan SRS / Technical Specification
Dalam rekayasa perangkat lunak modern, kesalahan paling umum adalah mencampuradukkan dokumen strategi bisnis dengan detail implementasi kode tanpa batas tanggung jawab yang tegas [Terverifikasi: Jama Software 2026; Atlassian 2026; The Innovation Mode 2026].

| Dimensi | MRD (Market Requirements) | PRD (Product Requirements) | SRS / Technical Spec |
| :--- | :--- | :--- | :--- |
| **Audiens Utama** | Eksekutif, PM, Bisnis | Lintas fungsi (PM, Design, Eng, QA, Legal) | Engineer, Architect, SRE, QA |
| **Pertanyaan Inti** | Apakah ada masalah pasar dan untuk siapa? | **Apa** yang harus dibangun, **mengapa**, dan **seberapa baik** ukurannya? | **Bagaimana** perangkat lunak dibangun (skema DB, API, algoritma, infra)? |
| **Keluaran Kunci** | Segmentasi pasar, TAM/SAM, positioning | Problem statement, persona, MoSCoW FR + `Given/When/Then`, NFR/SLO, non-goals | DDL SQL, diagram kontainer, kontrak REST/SSE, runbook rollback |

### 1.2 Elemen Wajib PRD Production-Ready
Berdasarkan konsensus praktik rekayasa produk 2026 (Atlassian, Figma, Airfocus, Product Lifecycle Templates, Gensudo) [Terverifikasi: atlassian.com; airfocus.com; product-on-purpose.github.io], PRD yang siap menuju produksi (*production-ready*) wajib memiliki:
1. **Document Control & Decision Visibility**: Versi dokumen, pemilik keputusan, status, target rilis, dan keputusan arsitektur kunci di bagian paling atas (tidak disembunyikan di lampiran).
2. **Evidence-Grounded Problem Statement**: Bagian masalah harus lebih kuat daripada bagian solusi, berakar pada nyeri pengguna nyata dan bukti regulasi/operasional.
3. **North Star Metric + Guardrail Metrics**: Ditetapkan **sebelum** pembangunan dimulai. Untuk sistem deteksi kemiripan berbasis NLP/AI, wajib menyertakan metrik akurasi (`plagdet`, precision, recall) dan metrik pagar pembatas (*guardrail*) seperti *false-positive rate* pada kutipan/daftar pustaka serta tingkat kebocoran repositori (*zero unauthorized deposit*).
4. **Persona Spesifik & Jobs-to-be-Done (JTBD)**: Menghindari target generik "semua pengguna".
5. **Scope Bertahap (*Value Chunks*) & Explicit Non-Goals**: Mencegah *scope creep* dengan menyatakan secara tegas apa yang **tidak** dibangun pada rilis ini.
6. **Functional Requirements yang Dapat Diuji**: Setiap kebutuhan diberi ID unik (`FR-xx`), prioritas MoSCoW (`Must/Should/Could`), dipetakan ke User Story, dan dilengkapi kriteria penerimaan `Given / When / Then` termasuk **minimal satu skenario kegagalan atau kasus tepi (*edge case*)**.
7. **Non-Functional Requirements (NFR) Kuantitatif**: Menghindari kata kabur seperti "cepat dan aman"; harus berbentuk SLO terukur (contoh: latensi p95 `< 45 detik`, isolasi tenant via PostgreSQL RLS, enkripsi AES-256-GCM/TLS 1.3, kepatuhan `UU PDP No. 27 Tahun 2022`).
8. **Edge Cases, Error States, & Empty States**: Tidak hanya mendeskripsikan *happy path*, tetapi juga dokumen terenkripsi, PDF hasil pindaian (OCR), *rate limit* API eksternal (`HTTP 429`), dan serangan manipulasi karakter (*homoglyph*).

### 1.3 Enam Anti-Pattern PRD yang Harus Dihindari
1. *Feature-first, problem-thin*: Langsung memaparkan fitur tanpa membuktikan urgensi masalah [Terverifikasi: product-on-purpose.github.io].
2. *No non-goals*: Membuka pintu *scope creep* tanpa kendali.
3. *Happy-path only*: Membiarkan engineer menebak sendiri bagaimana menangani *error*, *timeout*, atau file korup.
4. *Untestable NFRs*: Menulis "sistem harus akurat dan cepat" tanpa ambang batas numerik.
5. *Metrics after launch*: Menentukan metrik keberhasilan setelah produk jadi.
6. *Frozen document*: Dokumen tidak pernah diperbarui saat asumsi atau batasan API berubah.

---

## 2. Konteks Regulasi & Integritas Akademik Indonesia

Perancangan aplikasi pengecekan kemiripan di ekosistem akademik Indonesia wajib selaras dengan norma hukum dan praktik perguruan tinggi nasional:
- **Permendikbudristek Nomor 39 Tahun 2021** tentang Integritas Akademik dalam Menghasilkan Karya Ilmiah (Pasal 9) menetapkan plagiarisme sebagai pelanggaran integritas akademik, termasuk pengambilan karya orang lain tanpa rujukan, ketidakmampuan memparafrase meski menyebut sumber, serta *self-plagiarism* [Terverifikasi: publikasi.ikipsiliwangi.ac.id; danlevlibrary.net].
- **Ekosistem Nasional Kemdiktisaintek**: Portal **ANJANI** (*Anjungan Integritas Akademik Indonesia*) mengintegrasikan repositori tugas akhir (**Rama**), portal jurnal ilmiah Indonesia (**Garuda**), dan profil kekayaan intelektual peneliti (**SINTA**) [Terverifikasi: danlevlibrary.net].
- **Ambang Batas Toleransi Umum di Indonesia**:
  - **Skripsi (S1 / D3)**: Umumnya maksimal `25%–30%` tergantung SK Rektor / Perpustakaan kampus [Terverifikasi: publikasi.ikipsiliwangi.ac.id; fmipa.unm.ac.id; repository.uinsa.ac.id].
  - **Tesis (S2) & Disertasi (S3)**: Umumnya maksimal `20%–25%` [Terverifikasi: publikasi.ikipsiliwangi.ac.id; repository.uinsa.ac.id].
  - **Jurnal Nasional Terakreditasi (SINTA)**: Panduan editorial Kemdiktisaintek umumnya menetapkan batas toleransi maksimal `20%–25%`, sedangkan **Jurnal Internasional** sekitar `15%–20%`, dengan pengecualian (*exclude*) kutipan langsung dan daftar pustaka; kemiripan tinggi yang berurutan dari satu sumber tunggal tetap tidak diterima meski skor total di bawah `15%` [Terverifikasi: mahripublisher.com; mediapustaka.id].
- **Prinsip Konseptual Kritis (`Similarity != Plagiarism`)**: Baik Turnitin maupun kajian integritas akademik menegaskan bahwa persentase *similarity* adalah **sinyal indikatif awal untuk pemeriksaan manusia (*expert judgment*)**, bukan vonis otomatis pelanggaran plagiarisme [Terverifikasi: persepsi.co.id]. Aplikasi wajib menonjolkan penyangkalan (*disclaimer*) ini di laporan dan sertifikat.
- **Privasi Naskah & Kontaminasi Repositori (*No-Repository Check*)**: Mahasiswa dan peneliti Indonesia sangat rentan terhadap masalah *self-plagiarism* buatan ketika draf skripsi/artikel yang diunggah untuk uji mandiri tersimpan otomatis ke repositori global sehingga saat pemeriksaan final di kampus skor melonjak hingga `90%–100%`. Oleh karena itu, tata kelola **Mode Repositori (`No Repository` vs `Institutional Repository`)** adalah kebutuhan produk tingkat P0, sejalan dengan perlindungan data pribadi dan naskah belum terbit di bawah **UU No. 27 Tahun 2022 tentang Pelindungan Data Pribadi (UU PDP)**.

---

## 3. Cara Kerja Turnitin & Algoritma Similarity State-of-the-Art

### 3.1 Arsitektur Resmi Turnitin Core API (`TCA v1`) & LTI 1.3
Turnitin adalah platform komersial tertutup yang menyediakan **dua jalur integrasi resmi** bagi institusi/mitra berlisensi [Terverifikasi: turnitin.com/blog; apis.io/apis/turnitin/turnitin-core-api-tca]:
1. **LTI 1.3 (Learning Tools Interoperability)**: Handshake OAuth/OIDC standar LMS (Moodle, Canvas, Blackboard).
2. **Turnitin Core API (`TCA v1`)**: RESTful API berbasis HTTPS JSON untuk alur kerja kustom (misalnya jurnal ilmiah, portal skripsi kampus, atau SaaS terintegrasi).

Berdasarkan dokumentasi publik Turnitin Developer Guides, `api-evangelist/turnitin`, RubyGem `tca_client`, dan implementasi produksi Python `openlibhums/turnitin_tca` (`v1.1.0`, Oktober 2026) [Terverifikasi: github.com/openlibhums/turnitin_tca/blob/main/client.py; rubygems.org/gems/tca_client]:
- **Autentikasi & Header Wajib**:
  - `Authorization: Bearer <integration_instance_api_key>` (dikeluarkan per *Integration Scope* — Sandbox dan Production terisolasi penuh; tidak ada *public consumer API key* gratis).
  - `X-Turnitin-Integration-Name` dan `X-Turnitin-Integration-Version`.
- **Alur Asinkron (Webhook-First + Polling Fallback)**:
  1. `GET /api/v1/features-enabled` -> memeriksa apakah lisensi tenant mewajibkan EULA (`tenant.require_eula`).
  2. `GET /api/v1/eula/{version}` & `POST /api/v1/eula/{version}/accept` -> menangani `HTTP 451 Unavailable For Legal Reasons` jika pengguna belum menyetujui EULA Turnitin.
  3. `POST /api/v1/submissions` -> mendaftarkan metadata submisi (`owner`, `submitter`, `group`, `group_context`).
  4. `PUT /api/v1/submissions/{id}/original` -> mengunggah biner dokumen (`Content-Type: binary/octet-stream`, `Content-Disposition: inline; filename="..."`).
  5. Menunggu webhook bertanda tangan HMAC `X-Turnitin-Signature` untuk event `SUBMISSION_COMPLETE`.
  6. `PUT /api/v1/submissions/{id}/similarity` -> meminta pembuatan laporan kemiripan lengkap dengan parameter pengecualian (`exclude_quotes`, `exclude_bibliography`, `exclude_citations`, `exclude_abstract`, `exclude_methods`, `exclude_custom_sections`, `exclude_preprints`, `exclude_small_matches >= 8` kata).
  7. Menunggu event `SIMILARITY_COMPLETE` (atau `SIMILARITY_UPDATED` saat editor mengubah filter di viewer), lalu mengambil skor via `GET /api/v1/submissions/{id}/similarity` atau membuat URL penampil interaktif via `POST /api/v1/submissions/{id}/viewer-url`.
- **Limitasi Resmi TCA (Oktober 2026)**: Turnitin Help Center secara eksplisit menyatakan bahwa **skor AI Writing Detection tidak dapat diambil melalui TCA REST API** ke antarmuka kustom; pengguna hanya dapat melihatnya di dalam Cloud Viewer standar Turnitin [Terverifikasi: helpcenter.turnitin.com/hc/en-us/articles/49302416618637].

### 3.2 Evolusi Algoritma Deteksi Kemiripan (L0–L3 Hybrid Cascade)
Riset akademis dan benchmark terbaru membuktikan bahwa tidak ada satu algoritma tunggal yang memadai untuk semua jenis penyalinan:

1. **L0/L1 — Exact & Near-Verbatim Matching (Winnowing + MinHash LSH)**:
   - **Winnowing** (Schleimer, Wilkerson, & Aiken, ACM SIGMOD 2003) menjamin deteksi setiap kecocokan substring sepanjang minimal $t = w + k - 1$ dengan memilih nilai hash minimum dalam jendela geser $w$ atas $k$-gram rolling hash [Terverifikasi: dl.acm.org/doi/10.1145/872757.872770].
   - Studi perbandingan Jēkabsons (ACSS 2021) dan implementasi produksi `NoplagLabs/noplag-engine` (2026) menunjukkan bahwa Winnowing yang diindeks pada `bigint[]` GIN PostgreSQL + *seed-and-extend aligner* mencapai `plagdet >= 0.80` dengan **precision `>= 0.95`** pada salinan verbatim dan modifikasi ringan, sekaligus mereduksi jejak sidik jari hingga `~20%` [Terverifikasi: github.com/NoplagLabs/noplag-engine; cs.rtu.lv/jekabsons/Files/Jek_ACSS2021.pdf].
   - **Kelemahan L0/L1 saja**: Benchmark `NoplagLabs` pada korpus penuh `PAN-PC-11` secara jujur melaporkan skor mendekati `0` pada **parafrase berat, ringkasan, dan plagiarisme terjemahan lintas bahasa** (*cross-lingual*) [Terverifikasi: github.com/NoplagLabs/noplag-engine].
2. **L2/L3 — Paraphrase, Generative, & Cross-Lingual Retrieval (SOTA PAN 2026 / CLEF 2026)**:
   - Laporan resmi **Overview of the Plagiarism Detection Task at PAN 2026** (Juli 2026) dan sistem pemenang/terbaik (Team JLP, Team ENGsTF, Team FosuAI) membuktikan bahwa pendekatan **Hybrid Sparse-Dense Retrieval + Cross-Encoder Reranking** secara konsisten mengungguli metode leksikal saja atau vektor saja [Terverifikasi: ceur-ws.org/Vol-4283/paper389.pdf; ceur-ws.org/Vol-4283/paper394.pdf]:
     - **Tahap 1 (Candidate Retrieval)**: Gabungan **BM25** (sparse/leksikal dengan *Query-Chunk Provenance Voting*) + **Dense Long-Context Multilingual Embeddings** menggunakan **`BAAI/bge-m3`** (mendukung 100+ bahasa termasuk **Bahasa Indonesia & Inggris** hingga 8.192 token) yang digabungkan via **Reciprocal Rank Fusion (RRF)** atau *weighted score fusion*.
     - **Tahap 2 (Cross-Encoder Reranking & Local Fragment Alignment)**: Kandidat teratas diperingkat ulang menggunakan **`BAAI/bge-reranker-v2-m3`** dengan *score blending* ($\beta$-blending mempertahankan skor fusi awal) serta pencocokan fragmen tingkat kalimat.
3. **Structural Zoning & Non-Textual Academic Signals (HyPlag & GROBID)**:
   - Pendekatan **HyPlag** (Meuschke et al., JCDL 2019 / ACM Computing Surveys 2019) memanfaatkan **GROBID** (TEI-XML) untuk memisahkan judul, abstrak, isi utama, sitasi dalam teks, dan daftar pustaka secara akurat, serta mengidentifikasi pola kesamaan urutan sitasi (*Greedy Citation Tiling*) dan rumus matematika [Terverifikasi: gipplab.uni-goettingen.de/wp-content/papercite-data/pdf/meuschke2019.pdf; dl.acm.org/doi/10.1145/3345317].
4. **Anti-Evasion Document Forensics**:
   - Karena beredarnya alat penghindar deteksi (*humanizer* & *evader*) di internet, prapemrosesan wajib mendeteksi: (a) substitusi karakter **Unicode homoglyph** di dalam batang kata aksara Latin (misalnya huruf Kiril `а`/`е`/`о` menggantikan Latin `a`/`e`/`o`, tanpa memicu *false alarm* pada notasi matematika Yunani seperti `α=0.05` atau `α-level`), (b) injeksi *zero-width space/joiner* (`U+200B`, `U+200C`, `U+200D`, `U+FEFF`), (c) teks mikro/tersembunyi (`font_size < 1.5pt`) pada lapisan PDF, dan (d) paragraf yang diubah menjadi gambar raster (*image-as-text*).

### 3.3 Spesifikasi 1:1 Turnitin Enhanced Similarity Report (2025–2026)
Berdasarkan dokumentasi resmi *Turnitin Enhanced Similarity Report* dan *iThenticate v2* (`guides.turnitin.com` & `guides.ithenticate.com`, November 2026) [Terverifikasi: guides.turnitin.com/hc/en-us/articles/24194876779661; guides.turnitin.com/hc/en-us/articles/27396134275597], kesetaraan perilaku 1:1 mencakup:
1. **Ambang Minimum Naskah**: Minimal `20` kata agar laporan kemiripan valid secara statistik.
2. **Empat Match Groups**: `Not Cited or Quoted`, `Missing Quotations`, `Missing Citation`, dan `Cited and Quoted` dengan navigasi `Prev/Next occurrence` per sumber.
3. **Top Sources (`Show overlapping sources: Off`) vs. All Sources (`Show overlapping sources: On`)**:
   - Mode *Top Sources* menampilkan sumber primer non-tumpang-tindih dengan urutan *tie-breaking* resmi Turnitin (`Internet` -> `Publications` -> `Student Papers`) dan hanya menghitung token yang belum diklaim.
   - Mode *All Sources* (`Show overlapping sources: On`) menampilkan **seluruh** sumber kandidat termasuk sumber sekunder yang tumpang-tindih 100% dengan sumber teratas beserta persentase cakupan penuhnya.
4. **Pengecualian Bertingkat & Pemulihan Instan**:
   - **Exclude Source** (`excluded_source_ids`): mengeluarkan seluruh kecocokan dari satu sumber (sumber tumpang-tindih berikutnya otomatis naik menggantikan).
   - **Exclude Match** (`excluded_span_ids`): mengeluarkan satu blok kecocokan teks spesifik tanpa membuang sumber lain dari dokumen tersebut.
   - **Exclusion Filters**: `Exclude quotes`, `Exclude bibliography`, `Exclude citations`, `Exclude abstract`, dan `Exclude small matches` berdasarkan jumlah kata (`< N words`) atau persentase (`< X%`), serta **Restore All (`Include All`)** dan **New Report (`Rescan`)**.

### 3.4 Clean-Room Behavioral & Public OpenAPI (`TCA v1`) Parity vs. Larangan Unofficial Scraping
Pendekatan **Clean-Room Specification & Public API Contract Engineering** membedakan secara tegas antara inovasi rekayasa yang sah dengan pelanggaran kontrol akses:
- **Dilarang Mutlak (VETO `Safety = 0`)**: Mengikis (*scraping*) endpoint privat/terautentikasi web Turnitin, mengakali CAPTCHA/kredensial akun tidak resmi, atau mengalirkan naskah skripsi ke akun pihak ketiga. Praktik ini melanggar *Terms of Service*, rentan blokir permanen, dan memicu kebocoran naskah/kontaminasi *self-plagiarism* 100%.
- **Jalur Sah Kualitas 1:1 Turnitin (Diterapkan di VeriKarya)**:
  1. Mempelajari spesifikasi OpenAPI & klien publik resmi Turnitin LLC (`turnitin/tca-client-javascript` `v1.0.258`, `openlibhums/turnitin_tca` `v1.1.0`, `turnitin/moodle-plagiarism_turnitinsim`) untuk mereplikasi secara presisi kontrak JSON `TCA v1` (`overall_match_percentage`, `internet_match_percentage`, `publication_match_percentage`, `submitted_works_match_percentage`, `top_source_largest_matched_word_count`, alur `HTTP 451` EULA, dan webhook `X-Turnitin-Signature`) [Terverifikasi: github.com/openlibhums/turnitin_tca/blob/main/client.py; github.com/turnitin/tca-client-javascript].
  2. Membangun **Tri-Corpus Live Retriever Mandiri** yang menanyakan klausul akademik berstrata (berjangkar sitasi `(Author, YYYY)` & definisi lintas bab) secara paralel ke **OpenAlex (`include_xpac=true`, 448,7M karya termasuk repositori/OJS Indonesia)**, **Crossref Works (abstrak JATS XML jurnal SINTA/internasional)**, **Wikipedia ID & EN (ekstrak teks penuh definisi teori)**, dan **Repositori Mahasiswa Multi-Tenant + Matriks Kolusi**, dengan klasifikasi domain nyata `INTERNET` vs `PUBLICATION` vs `STUDENT_PAPER`.
  3. Menghindari jebakan false-positive DOI: **DOI DataCite (`10.48550/arXiv.*`, `10.5281/zenodo.*`) selalu mengembalikan HTTP 404 pada Crossref**, sehingga verifikator wajib fallback ke OpenAlex & DataCite sebelum menyatakan `not_found`, serta wajib memeriksa **kecocokan judul** (anti-hijack DOI) dan **status penarikan (`retraction`)** [Terverifikasi: github.com/sunilgentyala/aegis-integrity; github.com/seun-john/litsearch-ii; github.com/tobiasosDev/citecheck].

---

## 4. Audit Ekosistem GitHub: Plugin, Tools, MCP Server, & Agent Skills

Hasil penelusuran dan verifikasi langsung melalui GitHub API dan registri paket pada `2026-12-08` memetakan ekosistem *Turnitin*, *plagiarism detection*, dan *academic research* ke dalam **4 Tingkat (*Tiers*)** berdasarkan kelayakan produksi, lisensi, dan risiko hukum [Terverifikasi: GitHub API & supply_chain_intel.cjs 2026-12-08]:

### 4.1 Tier 1 — Engine & Pustaka Deteksi Plagiarisme Open-Source (Fondasi Core Engine)

| Repositori / Paket | Bintang / Versi | Lisensi | Bahasa / Stack | Kegunaan & Evaluasi Produksi |
| :--- | :--- | :--- | :--- | :--- |
| [NoplagLabs/noplag-engine](https://github.com/NoplagLabs/noplag-engine) | 91 stars (aktif Nov 2026) | **Apache-2.0** | Python 3.12+, FastAPI, PostgreSQL (`bigint[]` GIN) | **Referensi Arsitektur Utama L0/L1.** Engine *verbatim & near-verbatim* berbasis Winnowing + *seed-and-extend character offset aligner* + harness evaluasi `PAN-PC-11`. Aman diadaptasi untuk SaaS komersial. |
| [grobidOrg/grobid](https://github.com/grobidOrg/grobid) | 5.263 stars (`v0.9.1`) | **Apache-2.0** | Java / ML CRF+DL (Docker service) | **Standar emas parsing PDF ilmiah.** Mengekstrak struktur TEI-XML (abstrak, bab, sitasi inline, daftar pustaka) untuk fitur *Exclude Bibliography/Citations* yang presisi. |
| [blingenf/copydetect](https://github.com/blingenf/copydetect) | 327 stars (`0.5.0`) | **MIT** | Python + C extension | Implementasi Winnowing $k$-gram cepat dengan ekstensi C. Berguna sebagai referensi/komponen fingerprinting untuk kode & teks. |
| [cs50/compare50](https://github.com/cs50/compare50) | 233 stars | **GPL-3.0** | Python | Engine deteksi plagiarisme CS50 (Winnowing, greedy string tiling). Catatan lisensi: **GPL-3.0** (hanya untuk referensi algoritmik, bukan dependensi SaaS tertutup). |
| [dodona-edu/dolos](https://github.com/dodona-edu/dolos) | 356 stars | **MIT** | TypeScript | Referensi UI visualisasi klaster kemiripan & fingerprinting berbasis Web/TypeScript (fokus utama kode sumber). |
| `datasketch` (`2.0.0`) & `RapidFuzz` (`3.14.7`) | PyPI terverifikasi (0 OSV vuln) | **MIT** | Python / C++ | Pustaka produksi untuk **MinHash LSH** (kandidat korpus skala jutaan) dan **local string alignment** berkecepatan C++. |

### 4.2 Tier 2 — Plugin Integrasi Resmi Turnitin (LMS & Editorial TCA Reference)

| Repositori | Bintang / Versi | Lisensi | Bahasa | Kegunaan untuk Pengembangan |
| :--- | :--- | :--- | :--- | :--- |
| [openlibhums/turnitin_tca](https://github.com/openlibhums/turnitin_tca) | `v1.1.0` (Okt 2026) | Open Source (Janeway plugin) | Python (Django) | **Referensi terbaik implementasi Turnitin Core API (`TCA v1`)** di Python: memuat klien REST lengkap (`client.py`), verifikasi tanda tangan webhook `X-Turnitin-Signature`, penanganan `HTTP 451` EULA, retry backoff, dan *polling fallback*. |
| [turnitin/tca-client-javascript](https://github.com/turnitin/tca-client-javascript) | OpenAPI `v1.0.258` | Official Turnitin SDK | JavaScript | SDK resmi berbasis OpenAPI Generator dari Turnitin LLC; memetakan seluruh kontrak endpoint resmi TCA (`PUT /submissions/{id}/index`, `GET /submissions/{id}/similarity`, `GET /submissions/{id}/similarity/pdf/{pdf_id}`, `POST /submissions/{id}/viewer-url`) [Terverifikasi: GitHub Des 2026]. |
| [turnitin/moodle-plagiarism_turnitinsim](https://github.com/turnitin/moodle-plagiarism_turnitinsim) | Moodle `4.1+` | GPL-3.0 | PHP | Plugin resmi **Turnitin Integrity** untuk Moodle modern (Originality, Similarity, SimCheck, dukungan *anonymized submissions*) [Terverifikasi: GitHub Des 2026]. |
| [turnitin/moodle-plagiarism_turnitin](https://github.com/turnitin/moodle-plagiarism_turnitin) | 81 stars (aktif Des 2026) | GPL-3.0 | PHP | Plugin resmi Turnitin untuk Moodle LMS; referensi perilaku pengaturan pengecualian (*exclusion settings*) & *repository deposit options*. |
| [turnitin/moodle-mod_turnitintooltwo](https://github.com/turnitin/moodle-mod_turnitintooltwo) | 37 stars (aktif Des 2026) | GPL-3.0 | PHP | Plugin resmi Turnitin Direct v2 untuk Moodle. |
| [eduNEXT/platform-plugin-turnitin](https://github.com/eduNEXT/platform-plugin-turnitin) | Aktif Agu 2026 | Apache-2.0 / AGPL (cek repo) | Python (Open edX) | Referensi integrasi Turnitin pada ekosistem LMS berbasis Python. |

### 4.3 Tier 3 — MCP Server & Agent Skills untuk Riset Akademik, Sitasi, & Pengembangan

Repositori MCP dan Skill di bawah ini **sangat bermanfaat selama fase pengembangan, pengujian kualitas, verifikasi referensi, dan orkestrasi dokumen akademik**:

| Repositori / Tool | Tipe | Bintang / Versi | Lisensi | Fungsi Utama & Catatan Integrasi |
| :--- | :--- | :--- | :--- | :--- |
| [wp-a/nature-academic-search](https://github.com/wp-a/nature-academic-search) | **MCP Server + Agent Skill + CLI** | 426 stars (`v0.3.4`) | **MIT** | Pencarian multi-sumber across 7 database (Crossref, OpenAlex, PubMed, arXiv, Europe PMC, Semantic Scholar, ClinicalTrials) + **verifikasi sitasi anti-halusinasi** (`verified`/`mismatch`/`not_found`/`manual_needed`). Referensi kuat untuk Modul E (Audit Referensi). |
| [FRCHN-GSTN/MenulisCep4t](https://github.com/FRCHN-GSTN/MenulisCep4t) (`laporan-generator@4.0.1`) | **MCP Server + Agent Skill + CLI** | 109 stars (`v1.1` / npm `4.0.1`) | **MIT** | Engine dokumen akademik **Indonesia** (preset kampus UI, ITB, UGM, ITS, dll.), kaidah EYD V/KBBI, cek rujukan OpenAlex/Crossref, dan mendukung direktori skill Antigravity. Berguna untuk menghasilkan dataset uji skripsi Indonesia yang realistis. |
| [oksure/openalex-research-mcp](https://github.com/oksure/openalex-research-mcp) | **MCP Server** | 64 stars (`v0.5.0`) | **MIT** | MCP Server TypeScript untuk mengakses katalog OpenAlex (240M+ karya ilmiah). Cocok untuk pengujian cepat konektor OpenAlex. |
| [cyanheads/openalex-mcp-server](https://github.com/cyanheads/openalex-mcp-server) | **MCP Server (Stdio + Streamable HTTP)** | 18 stars (aktif Des 2026) | Apache-2.0 | Mendukung transport modern **Streamable HTTP** yang kompatibel penuh dengan Antigravity `mcp_config.json`. |
| [Hylouis233/bibverify](https://github.com/Hylouis233/bibverify) | **MCP Server + Python API + CLI** | 98 stars | Open Source | Verifikasi BibTeX lintas Crossref & OpenAlex secara terjelaskan (*explainable matching*). |
| [zongmin-yu/semantic-scholar-fastmcp-mcp-server](https://github.com/zongmin-yu/semantic-scholar-fastmcp-mcp-server) | **MCP Server** | 166 stars | Open Source | Server FastMCP untuk Semantic Scholar API (hanya untuk riset non-komersial sesuai lisensi S2). |
| [sunilgentyala/aegis-integrity](https://github.com/sunilgentyala/aegis-integrity) | **Local-First Integrity Tool + MCP Server (`aegis-mcp`) + Skills** | 12 stars (`v3.5.2`) | **AGPL-3.0-or-later** | Memiliki 14 modul integritas & 7 MCP tools (`aegis_analyze_paper`, `aegis_check_citations`, `aegis_compare_papers`, dll.). **PERINGATAN LISENSI**: Karena berlisensi **AGPL-3.0**, tool ini **hanya aman dipakai secara terisolasi di mesin developer/QA sebagai pembanding benchmark**, dan **DILARANG** di-import atau ditautkan ke backend SaaS komersial. |
| [WuP1ao0/ManuSift](https://github.com/WuP1ao0/ManuSift) | **Offline Forensics CLI + MCP** | Aktif Agu 2026 | Open Source | Referensi teknik forensik PDF ilmiah (anomali metadata, penggunaan ulang gambar/tabel). |
| [ssamba1/untell](https://github.com/ssamba1/untell) | **Audit Harness CLI + Skill** | 27 stars | **MIT** | Harness pengujian tingkat *false positive* detektor & keamanan karakter Unicode (*homoglyph/robustness testing*). |
| [leomcamilo/bx-scholar-mcp](https://github.com/leomcamilo/bx-scholar-mcp) | **MCP Server** | Aktif Nov 2026 | Open Source | 25+ tool MCP untuk OpenAlex, Crossref, arXiv, SciELO, Unpaywall, dan verifikasi sitasi sadar-retraksi (*retraction-aware*) [Terverifikasi: GitHub Des 2026]. |
| [algonacci/mcp-crossref](https://github.com/algonacci/mcp-crossref) | **MCP Server** | Aktif Nov 2026 | Open Source | Pencarian ~170M karya Crossref, resolusi DOI, *snowballing* via OpenAlex, dan format CSL/BibTeX [Terverifikasi: GitHub Des 2026]. |
| [seun-john/litsearch-ii](https://github.com/seun-john/litsearch-ii) | **Keyless MCP Server** | Aktif Nov 2026 | Open Source | Server MCP tanpa API key lintas 6 basis data (OpenAlex, Crossref, Europe PMC, PubMed, arXiv, ClinicalTrials) dengan verdict `VERIFIED`/`METADATA_MISMATCH`/`RETRACTED`/`NOT_FOUND` [Terverifikasi: GitHub Des 2026]. |
| [tobiasosDev/citecheck](https://github.com/tobiasosDev/citecheck) | **Keyless MCP + Plugin** | Aktif Des 2026 | Open Source | Audit daftar pustaka (`.docx`/`.txt`/`.md`/`.bib`) lintas Crossref, OpenAlex, DOAJ & Retraction Watch tanpa API key [Terverifikasi: GitHub Des 2026]. |
| [tfscharff/doi-mcp](https://github.com/tfscharff/doi-mcp) | **MCP Server** | Aktif 2026 | Open Source | Verifikasi sitasi anti-halusinasi terhadap 8 basis data otoritatif (CrossRef, OpenAlex, PubMed, zbMATH, ERIC, HAL, INSPIRE-HEP, S2) [Terverifikasi: GitHub Des 2026]. |
| [benchoi93/refcheck](https://github.com/benchoi93/refcheck) & [cogpros/verify-citation](https://github.com/cogpros/verify-citation) | **Agent Skill + CLI / MCP** | Aktif 2026 | **MIT** | Pipeline deterministik verifikasi DOI + fuzzy title/author/year matching (`CONFIRMED`/`PROBABLE`/`NO-MATCH`) dan skill audit sitasi (`SteadfastAsArt/citation-verification-skill`, `vibhorxpandey/Aurelius`) [Terverifikasi: GitHub Des 2026]. |
| **MCP & Skill Sudah Terpasang di Antigravity Anda** | **Local MCP & Skills** | Terpasang | — | `pdf-toolkit` (ekstrak/render/banding PDF), `word-suite_word-redline` (audit DOCX), `supabase_mcp` + `supabase-postgres-best-practices` (Postgres + `pgvector` + RLS), `keenable_keenable` & `parallel_parallel-search` (prototipe web retrieval), `playwright` & `chrome-devtools` (E2E viewer testing). |
| **Antigravity Marketplace: `Tavily`** | **Partner Plugin (`antigravity-plugins-partners/plugin/tavily`)** | Tersedia di Marketplace | Komersial / Free 1k/bln | Belum terpasang; dapat ditambahkan dari Marketplace untuk mempercepat prototipe ekstraksi halaman web secara langsung. |

### 4.4 Tier 4 — Repositori yang DILARANG / VETO untuk Produksi

| Kategori | Contoh Repositori | Alasan Penolakan (VETO `Safety = 0`) |
| :--- | :--- | :--- |
| **Unofficial Turnitin Scrapers / Account Bots** | `r2dev2/Turnitin-API`, `dimondevceo/turnitinFree`, `cu-sanjay/Free-Turnitin-Plagiarism-Checker` (Archived), `pengchenghaoche51/turnitin0_skill` | Melanggar *Terms of Service* Turnitin, rentan pemblokiran akun/CAPTCHA, tanpa SLA, dan berisiko fatal **membocorkan naskah skripsi/jurnal yang belum terbit ke akun/repositori pihak ketiga** sehingga memicu kontaminasi *self-plagiarism* 100%. |
| **AI Bypass / Plagiarism Evader / Humanizer** | `AhmadHassan-BTed/Turnitout-Humanizer`, `rudra496/StealthHumanizer`, `obaskly/AiTextDetectionBypass` | Bertentangan dengan tujuan integritas akademik (alat untuk mengakali detektor). Teknik manipulasi teks di repo semacam ini justru dipelajari secara defensif untuk membangun modul **Anti-Evasion Forensics** (deteksi *homoglyph* & *zero-width*). |

---

## 5. Matriks API Basis Data Publikasi Ilmiah & Pencarian Web (2026)

### 5.1 API Publikasi Ilmiah & Repositori Akademik
Semua angka kuota dan lisensi di bawah ini telah diverifikasi terhadap dokumentasi resmi dan perubahan kebijakan pertengahan-hingga-akhir 2026 [Terverifikasi: help.openalex.org; crossref.org; semanticscholar.org; api.core.ac.uk; hyperresearch.ai]:

| Sumber Korpus | Cakupan Data | Batas Laju & Harga (Des 2026) | Lisensi Data & Kelayakan Komersial | Strategi Integrasi |
| :--- | :--- | :--- | :--- | :--- |
| **OpenAlex** | `297,7M` karya inti (`448,7M` dgn `include_xpac=true`) | **Perubahan 27 Jun 2026**: Tanpa key `\$0,10/hari` (`10 req/s`); Free API key **`\$1,00/hari`** (`30 req/s`). Lookup DOI tunggal `\$0`, filter `\$0,0001`, search `\$0,001`. Snapshot S3 kuartalan **gratis**. | **CC0 1.0 (Domain Publik)** — **100% aman untuk komersial.** | **Korpus Primer.** Unduh snapshot S3 kuartalan untuk indeks metadata/abstrak lokal + sinkronisasi inkremental API. |
| **Crossref** | `189,5M+` rekaman DOI & tautan teks-penuh | **Perubahan 21 Jul 2026**: Polite pool (`?mailto=`) memberi `10 req/s` (lookup DOI) dan `3 req/s` (list, maks 3 konkuren). Public data file tahunan (`208 GB`). | Fakta bibliografi **CC0 / bebas hak cipta**; abstrak mengikuti hak cipta penerbit. | **Verifikasi DOI & Sitasi + Tautan Text-Mining** (`link[]` dgn `intended-application: text-mining` setelah cek kolom `license[]`). |
| **CORE API v3** | `400M+` rekaman, `40M+` **teks penuh Open Access** | Free personal key: `1.000 token/hari` (`25/menit`). Dataset massal & akses tinggi via registrasi institusi/enterprise. | Mengikuti lisensi masing-masing dokumen OA (silang-cek via Unpaywall/OpenAlex `license`). | **Sumber Teks Penuh OA.** Gunakan `downloadUrl` langsung + kontrak dataset untuk *bulk indexing* korpus lokal. |
| **arXiv & Europe PMC** | Jutaan pracetak STEM & artikel biomedis OA | Gratis dengan *rate limit* sopan; menyediakan bulk dumps (arXiv S3 / Europe PMC FTP XML). | Mayoritas CC-BY / OA (wajib patuhi atribut lisensi per artikel). | Indeks lokal penuh (full-text XML/ar5iv) ke tabel `corpus_chunks` untuk cakupan STEM/Medis mendalam. |
| **OAI-PMH Kampus Indonesia (Garuda / EPrints / DSpace / OJS 3)** | Skripsi, tesis, & jurnal nasional Indonesia berstatus *open access* | Protokol standar **OAI-PMH 2.0** (diakses via `Sickle@0.7.0` dengan *resumptionToken* & *politeness delay*). | Mematuhi `robots.txt` & lisensi repositori/jurnal OJS masing-masing. | **Keunggulan Lokal (Moat).** Harvester terjadwal untuk repositori kampus mitra & jurnal nasional OJS 3 Open Access. |
| **Semantic Scholar (S2)** | `214M` makalah, `2,49B` sitasi | Keyless `1.000 req/s` berbagi global (sering `429`); API key baru `1 req/s`. | **PERHATIAN: CC BY-NC / ODC-BY** (pembatasan non-komersial) + AI2 dapat memakai payload kueri untuk peningkatan API. | **Dinonaktifkan di tier SaaS komersial**; jangan pernah kirim paragraf naskah rahasia mahasiswa ke endpoint pencarian S2. |
| **Google Scholar** | — | **TIDAK ADA API RESMI.** `robots.txt` melarang jalur `/scholar`. | Melanggar ToS jika di-scrape otomatis. | **DILARANG** di-scrape. Digantikan penuh oleh OpenAlex + Crossref + CORE + OAI-PMH. |

### 5.2 API Pencarian Web Langsung (*Live Web Corpus*)
Microsoft telah **menghentikan (*retired*) Bing Search APIs pada Agustus 2025**, dan Google Programmable Search menghadapi transisi kuota menuju awal 2027 [Terverifikasi: stork.ai; searchpipe.tech; brave.com/search/api]. Oleh karena itu, pilihan produksi 2026 untuk pencarian halaman web adalah:

| Provider | Indeks | Harga Publik (Nov–Des 2026) | Kapasitas & Privasi | Rekomendasi Peran |
| :--- | :--- | :--- | :--- | :--- |
| **Brave Search API** | **Indeks Web Independen** (`40B+` halaman, tanpa fallback Google/Bing) | `\$5 / 1.000` kueri (kredit prabayar, termasuk kredit bulanan `\$5`) | `50 QPS`; tersedia **Enterprise Zero Data Retention (ZDR)** & Goggles filtering. | **Primary Live-Web Search Provider** (independen, latensi p90 `< 500ms`, mendukung ZDR untuk privasi naskah). |
| **Serper** | Google SERP JSON | `\$1,00 / 1.000` (paket 50k) turun hingga `\$0,30 / 1.000` (volume besar) | `50–300 QPS`; butuh langkah *fetch* & ekstraksi terpisah (`trafilatura@2.4.0`). | **Secondary / Cost-Optimized Fallback** untuk cakupan halaman web berbahasa Indonesia yang terindeks Google. |
| **Tavily** | Search + Ekstraksi konten | `\$0,008 / kredit` (`\$8 / 1.000` basic search); gratis `1.000 kredit/bln` | Menyediakan endpoint `/search` & `/extract` serta **Plugin Marketplace Antigravity resmi**. | **Prototyping cepat & Fallback Extraction** untuk halaman web dinamis. |

---

## 6. Kesimpulan & Rekomendasi Strategis

1. **Strategi Arsitektur Pemenang**: Bangun **Mesin Similarity Hibrida Mandiri (L0–L3)** yang 100% dapat diaudit, mendukung Bahasa Indonesia & Inggris secara natif, dan bebas dari jerat lisensi AGPL-3.0 pada backend SaaS (`docling` MIT + `pypdfium2` BSD/Apache-2.0 + `grobid` Apache-2.0 + pola `noplag-engine` Apache-2.0 + `BAAI/bge-m3`), **sekaligus** menyediakan antarmuka *adapter* opsional untuk **Turnitin Core API (`TCA v1`)** bagi kampus/jurnal yang sudah memiliki lisensi resmi Turnitin.
2. **Diferensiator Nyata di Pasar Indonesia**:
   - Kontrol eksplisit **Mode Repositori (`No Repository` vs `Institutional Deposit`)** guna mencegah bencana *self-plagiarism* mahasiswa.
   - **Harvester OAI-PMH** untuk repositori *skripsi/jurnal* kampus Indonesia (EPrints, DSpace, OJS 3).
   - **Deteksi Plagiarisme Lintas Bahasa (Inggris -> Indonesia)** via `BAAI/bge-m3` + `bge-reranker-v2-m3`.
   - **Verifikasi Sitasi Anti-Halusinasi** via Crossref & OpenAlex (mendeteksi DOI fiktif atau tidak cocok judul/penulis yang sering dihasilkan AI generatif).
   - **Forensik Anti-Evasion** (deteksi *homoglyph* Kiril, *zero-width characters*, dan teks putih tersembunyi).
3. **Langkah Berikutnya**: Seluruh temuan ini diterjemahkan secara terukur ke dalam [02-PRD-TURNITIN-SIMILARITY-PLATFORM.md](../docs/02-PRD-TURNITIN-SIMILARITY-PLATFORM.md) dan [03-ENGINEERING-PLAN-AND-ARCHITECTURE.md](../docs/03-ENGINEERING-PLAN-AND-ARCHITECTURE.md).
