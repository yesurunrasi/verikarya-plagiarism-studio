# Product Requirements Document (PRD): VeriKarya — Platform Pemeriksaan Kemiripan & Integritas Karya Ilmiah (Turnitin-Class)

## 0. Kontrol Dokumen & Ringkasan Keputusan Kunci

| Atribut | Nilai |
| :--- | :--- |
| **Nama Produk (Codename)** | **VeriKarya** (Academic Similarity & Integrity Platform) |
| **Versi Dokumen** | `v2.0.0` (Production-Ready Fullstack Implemented Baseline) |
| **Tanggal** | 9 Desember 2026 |
| **Status** | Terimplementasi End-to-End (OpenSpec Tervalidasi & Teruji) |
| **Pemilik Dokumen** | Product Management & Principal Engineering |
| **Target Rilis** | MVP `v1.0` (Minggu 1–12), Institutional `v1.5` (Minggu 13–18), Ecosystem & Cross-Lingual `v2.0` (Minggu 19–24) |
| **Keputusan Arsitektur Kunci** | **Mesin Similarity Hibrida Mandiri (L0–L3) + Adapter Opsional Official Turnitin Core API (`TCA v1`)** — Skor P0 `90,2/100`, tahan uji sensitivitas bobot `±20%` [Terverifikasi: `architecture-decision-matrix.json`] |
| **Dokumen Pendamping** | [01-RESEARCH-PRD-AND-GITHUB-ECOSYSTEM.md](../docs/01-RESEARCH-PRD-AND-GITHUB-ECOSYSTEM.md), [03-ENGINEERING-PLAN-AND-ARCHITECTURE.md](../docs/03-ENGINEERING-PLAN-AND-ARCHITECTURE.md) |

---

## 1. Ringkasan Eksekutif & Visi Produk

**VeriKarya** adalah aplikasi pengecekan kemiripan teks (*similarity checking*) berstandar produksi setara Turnitin yang dirancang khusus untuk memverifikasi orisinalitas karya tulis ilmiah (*skripsi, tesis, disertasi, artikel jurnal nasional/SINTA, artikel jurnal internasional, dan makalah akademik*) dalam **Bahasa Indonesia dan Bahasa Inggris**.

Sistem membandingkan naskah pengguna secara bersamaan terhadap **tiga korpus utama**:
1. **Basis Data Publikasi Ilmiah**: Katalog terbuka dan teks penuh Open Access (OpenAlex `CC0`, Crossref, CORE API v3, arXiv, Europe PMC) serta repositori jurnal/kampus Indonesia berbasis protokol standar **OAI-PMH 2.0** (EPrints, DSpace, OJS 3 / ekosistem Garuda) [Terverifikasi: OpenAlex, Crossref, CORE Docs 2026].
2. **Halaman Web Langsung (*Live Web Corpus*)**: Pengambilan kandidat halaman internet secara *real-time* menggunakan kueri *high-entropy shingling* melalui Web Search API komersial (Brave Search API / Serper / Tavily) dengan ekstraksi konten bersih dan *caching* URL [Terverifikasi: Brave Search API & Tavily Docs 2026].
3. **Repositori Tugas Akademik Institusi (*Multi-Tenant Student Paper Repository*)**: Basis data tugas dan karya akhir terisolasi per institusi dengan kontrol tata kelola penyimpanan eksplisit (**`No Repository`**, **`Institution Only`**, atau **`Consortium Fingerprint-Only`**).

Bagi institusi atau pengelola jurnal yang telah memiliki kontrak resmi Turnitin/iThenticate, VeriKarya juga menyediakan **Adapter Opsional Turnitin Core API (`TCA v1`)** yang mematuhi alur resmi webhook, EULA, dan penampil laporan Turnitin [Terverifikasi: openlibhums/turnitin_tca].

---

## 2. Pernyataan Masalah & Bukti Lapangan (*Problem Statement*)

### 2.1 Masalah Nyata yang Dihadapi Akademisi & Institusi
1. **Biaya Lisensi Tinggi & Antrean Pengecekan di Kampus**: Banyak perguruan tinggi dan pengelola jurnal SINTA/OJS kesulitan menanggung biaya lisensi institusional Turnitin per kursi mahasiswa, menyebabkan antrean pengecekan manual di perpustakaan kampus memakan waktu `1–5 hari kerja` sebelum sidang skripsi atau *desk evaluation* jurnal [Kemungkinan: SOP Perpustakaan Kampus Indonesia].
2. **Bencana Kontaminasi Repositori (*Accidental Self-Plagiarism*)**: Mahasiswa yang memakai layanan pengecekan tidak resmi (*jasa cek Turnitin pihak ketiga*) sering mendapati draf skripsinya tersimpan permanen di repositori akun asing. Ketika dicek resmi oleh kampus, skor kemiripan melonjak menjadi `90%–100%` terhadap naskahnya sendiri.
3. **Kesenjangan Korpus Lokal & Plagiarisme Terjemahan (*Cross-Lingual*)**: Alat deteksi murahan berbasis pencocokan string persis gagal mendeteksi (a) salinan dari repositori *skripsi* kampus Indonesia berformat EPrints/OJS, (b) parafrase struktural, dan (c) plagiarisme terjemahan dari jurnal berbahasa Inggris ke Bahasa Indonesia [Terverifikasi: NoplagLabs PAN-PC-11 Benchmark; PAN 2026 CLEF].
4. **Penghitungan Skor yang Tidak Adil pada Kutipan & Daftar Pustaka**: Alat sederhana tidak mampu membedakan tubuh naskah dengan daftar pustaka atau kutipan langsung, menghasilkan *false positive* tinggi sehingga dosen harus memverifikasi manual secara melelahkan.
5. **Ancaman Manipulasi Naskah (*Adversarial Evasion*) & Sitasi Fiktif AI**: Maraknya teknik penyamaran karakter (*homoglyph* Kiril, *zero-width space*, teks putih tersembunyi di PDF) serta referensi DOI fiktif hasil halusinasi LLM menuntut pemeriksaan forensik dokumen dan validasi referensi otomatis [Terverifikasi: Walters & Wilder, Scientific Reports 2023; ssamba1/untell].

### 2.2 Landasan Regulasi & Norma Akademik
- **Permendikbudristek No. 39 Tahun 2021** mewajibkan pencegahan plagiarisme karya ilmiah pada perguruan tinggi di Indonesia, dengan ambang toleransi umum `25%–30%` untuk Skripsi S1, `20%–25%` untuk Tesis/Disertasi/Jurnal Nasional, dan `15%–20%` untuk Jurnal Internasional (setelah pengecualian kutipan dan daftar pustaka) [Terverifikasi: publikasi.ikipsiliwangi.ac.id; mahripublisher.com].
- **Prinsip Etis Kritis**: Skor *Similarity Index* **bukan vonis plagiarisme otomatis**; penentuan pelanggaran integritas akademik tetap berada pada penilaian profesional (*expert judgment*) dosen pembimbing, editor jurnal, atau komite etik [Terverifikasi: persepsi.co.id].
- **Kepatuhan UU No. 27 Tahun 2022 (UU PDP)**: Naskah skripsi, paten, dan draf riset belum terbit adalah data sensitif berhak cipta yang wajib dilindungi dengan enkripsi, kontrol retensi (*auto-purge*), dan larangan pelatihan model AI (*zero training on user manuscripts*).

---

## 3. Tujuan, Metrik Keberhasilan (*North Star*), & Metrik Pagar Pembatas (*Guardrail Metrics*)

### 3.1 North Star Metric
> **Verified Similarity Reports Completed per Week (VSR/W)**: Jumlah laporan kemiripan yang selesai diproses secara penuh lintas 3 korpus, ditinjau di penampil interaktif, dan diekspor (PDF/Sertifikat QR) tanpa gagal sistem atau komplain *false-positive* kritikal.

### 3.2 Tabel Metrik Utama & Guardrail (Ditetapkan Sebelum Pembangunan)

| Kategori | Metrik | Target Produksi (`v1.0` / `v2.0`) | Metode Pengukuran |
| :--- | :--- | :--- | :--- |
| **Akurasi L0/L1 (Verbatim & Modifikasi Ringan)** | `plagdet` & Precision pada subset verbatim `PAN-PC-11` | `plagdet >= 0,82`, Precision `>= 0,95` | Harness evaluasi otomatis CI pada dataset `PAN-PC-11` |
| **Akurasi L2/L3 (Parafrase & Lintas Bahasa ID-EN)** | Recall@10 & F1 fragmen pada benchmark sintetis bilingual ID-EN (`v2.0`) | Recall@10 `>= 0,78`, Fragmen F1 `>= 0,72` | Suite evaluasi internal 500 pasangan naskah ilmiah ID-EN |
| **Guardrail — False Positive Zoning** | Tingkat kemiripan salah-deteksi pada Daftar Pustaka & Kutipan saat filter aktif | `< 2,0%` dari total kata yang dikecualikan | Uji regresi pada 100 PDF/DOCX skripsi kampus Indonesia & IEEE/ACM |
| **Performa — Latensi Pindai (p95)** | Waktu unggah hingga laporan siap (30 hal. artikel / 150 hal. skripsi) | `< 45 detik` (30 hal.) / `< 120 detik` (150 hal.) | Trace OpenTelemetry end-to-end (worker queue + pipeline) |
| **Performa — Recalculate Filter** | Latensi pembaruan skor saat pengguna mengubah toggle *Exclude Quotes/Bib/Small Matches* | `< 300 ms` (p95) | API latency histogram `PATCH /v1/reports/{id}/filters` |
| **Guardrail — Keamanan Repositori** | Insiden penyimpanan naskah ke repositori saat mode `NO_REPOSITORY` aktif | **`0` insiden (Zero Tolerance)** | Audit integrasi otomatis + pemeriksaan constraint DB |
| **Reliabilitas** | Uptime API & Completion Rate pemindaian (meski 1 upstream search API *throttled*) | Uptime `>= 99,5%`, Job Completion `>= 99,2%` | Prometheus/Grafana SLO dashboard & *graceful degradation* |

---

## 4. Persona Pengguna & Jobs-to-be-Done (JTBD)

| Persona | Profil | Job-to-be-Done (JTBD) | Fitur Paling Kritikal |
| :--- | :--- | :--- | :--- |
| **P1 — Mahasiswa S1/S2/S3** (*Raka, Semester 8*) | Menulis skripsi 120 halaman di MS Word/LaTeX; takut drafnya masuk repositori dan memicu *self-plagiarism*. | *"Saat saya merevisi Bab I–III sebelum bimbingan, saya ingin mengecek kemiripan tanpa menyimpan file ke repositori agar saya tahu paragraf mana yang perlu diparafrase dengan benar."* | Mode `NO_REPOSITORY`, penampil sorotan warna per sumber, filter *Exclude Quotes/Bibliography*, ringkasan sumber dominan. |
| **P2 — Dosen Pembimbing / Penguji** (*Dr. Sari*) | Membimbing 15 mahasiswa & mengampu kelas 80 mahasiswa; perlu mendeteksi *copy-paste* antar mahasiswa (*collusion*) dan manipulasi karakter. | *"Saat menilai tugas kelas dan draf sidang, saya ingin mengunggah massal, melihat bukti sumber berdampingan, mendeteksi trik teks tersembunyi, dan mengecualikan sumber secara transparan."* | Batch upload kelas, perbandingan repositori kelas/kampus, peringatan forensik *homoglyph/white-text*, pengecualian sumber dengan catatan audit. |
| **P3 — Editor Jurnal Ilmiah OJS 3 / SINTA** (*Budi, Managing Editor*) | Mengelola 200 submisi artikel/tahun pada OJS 3; wajib memeriksa batas `< 20%` dan mencegah sitasi AI palsu sebelum *peer review*. | *"Saat naskah baru masuk ke OJS, saya ingin pemindaian otomatis terhadap jurnal internasional/nasional serta audit DOI daftar pustaka agar artikel bermasalah tersaring cepat."* | Webhook/plugin OJS 3, Modul Audit Halusinasi Sitasi (Crossref/OpenAlex), pengecualian *preprint* sendiri, ekspor laporan PDF editorial. |
| **P4 — Admin Perpustakaan / LPPM Kampus** (*Ibu Ratna*) | Menerbitkan *Surat Keterangan Bebas Plagiarisme* resmi syarat yudisium dan mengelola repositori EPrints/DSpace kampus. | *"Saya perlu menetapkan batas toleransi fakultas, menghubungkan repositori OAI-PMH kampus ke mesin lokal, dan menerbitkan sertifikat QR yang tidak bisa dipalsukan mahasiswa."* | Konsol multi-tenant RBAC, konektor OAI-PMH kampus, ambang batas kebijakan fakultas, Sertifikat Digital QR terverifikasi publik, opsional adapter `TCA v1`. |

---

## 5. Cakupan Bertahap (*Value Chunks*) & Explicit Non-Goals

### 5.1 Rilis Bertahap (*Phased Value Chunks*)
- **Value Chunk 1 — MVP (`v1.0`, Minggu 1–12)**:
  - Unggah dokumen (`.pdf`, `.docx`, `.txt`, `.md`), forensik anti-evasion dasar, zoning struktural (`Docling` + `GROBID` + aturan DOCX), mesin L0/L1 (Winnowing + MinHash LSH + BM25), korpus OpenAlex + Crossref + Live Web (Brave/Serper) + Repositori Internal Tenant dengan toggle `NO_REPOSITORY`, penampil *split-screen* PDF bounding-box highlights, filter real-time (*Exclude Bibliography, Quotes, Small Matches*), dan ekspor PDF + Digital Receipt QR.
- **Value Chunk 2 — Institutional & Journal Readiness (`v1.5`, Minggu 13–18)**:
  - Multi-tenant RBAC kampus/fakultas, unggah massal (*batch assignment*), *OAI-PMH Harvester* untuk repositori EPrints/DSpace/OJS 3 Indonesia, Modul Audit Halusinasi Sitasi (DOI/judul/penulis via Crossref & OpenAlex), dan *Audit Trail* pengecualian sumber oleh dosen/editor.
- **Value Chunk 3 — Semantic Paraphrase, Cross-Lingual, & Enterprise Connectors (`v2.0`, Minggu 19–24)**:
  - Mesin L2/L3 (`BAAI/bge-m3` + `bge-reranker-v2-m3`) untuk deteksi parafrase berat dan plagiarisme terjemahan Inggris–Indonesia, integrasi plugin OJS 3 & Moodle LTI 1.3, dukungan LaTeX (`.tex`), serta **Adapter Opsional Turnitin Core API (`TCA v1`)** bagi institusi berlisensi resmi Turnitin.

### 5.2 Explicit Non-Goals (Di Luar Cakupan Produk)
1. **Bukan Alat Bypass / Humanizer / Parafrase Otomatis untuk Mengakali Detektor**: VeriKarya **tidak** menyediakan fitur "parafrase otomatis agar lolos Turnitin" atau penghilang skor deteksi.
2. **Bukan Pengikis (*Scraper*) Akun Turnitin Tidak Resmi atau Google Scholar**: Aplikasi tidak pernah memakai bot/scraper akun Turnitin ilegal maupun scraping HTML Google Scholar yang melanggar `robots.txt` dan ToS [Terverifikasi: Google Scholar Help & Turnitin ToS].
3. **Bukan Hakim Otomatis Pelanggaran Akademik**: Aplikasi tidak menerbitkan status "Terbukti Plagiat" atau menjatuhkan sanksi; keluaran adalah *Similarity Index* & bukti pencocokan untuk peninjauan manusia.
4. **Deteksi AI-Writing Generatif Bersifat Non-Blocking / Terpisah**: Sesuai literatur integritas akademik Indonesia (`Permendikbudristek 39/2021`) dan tingginya risiko *false positive* pada penulis non-native (*ESL bias*), skor deteksi penulisan AI tidak dicampur ke dalam persentase *Similarity Index* pada MVP `v1.0`.

---

## 6. Spesifikasi Matematis Penilaian Kemiripan (*Similarity Scoring Invariants*)

Kesalahan umum pada aplikasi pemula adalah menjumlahkan persentase tiap sumber secara naif ($\sum p_i$), yang dapat menghasilkan skor `> 100%` ketika beberapa sumber mencocokkan paragraf yang sama. VeriKarya menerapkan **Invarian Gabungan Interval (*Interval-Union Coverage*)** setara Turnitin:

Misalkan sebuah dokumen memiliki himpunan indeks token kata yang memenuhi syarat (*eligible tokens*) $T_{\text{eligible}}$ setelah mengeluarkan token pada zona yang dikecualikan secara aktif $E_{\text{excluded}}$ (misalnya daftar pustaka, kutipan langsung, atau blok kecocokan kecil dengan panjang $< N_{\text{min}}$ kata). Untuk setiap sumber aktif $s \in S_{\text{active}}$ (yang tidak dikecualikan manual oleh peninjau), misalkan $M_s \subseteq T_{\text{eligible}}$ adalah himpunan indeks token pada dokumen pengguna yang sejajar (*aligned*) dengan sumber $s$.

1. **Overall Similarity Index**:
   $$\text{Overall Similarity (\%)} = \frac{\left|\bigcup_{s \in S_{\text{active}}} M_s\right|}{|T_{\text{eligible}}|} \times 100\%$$
   Dengan batas terjamin $0\% \le \text{Overall Similarity} \le 100\%$.
2. **Kategori Sumber (*Breakdown Badges*)**:
   - **Publications (%)**: $\frac{|\bigcup_{s \in S_{\text{pub}}} M_s|}{|T_{\text{eligible}}|} \times 100\%$
   - **Internet Sources (%)**: $\frac{|\bigcup_{s \in S_{\text{web}}} M_s|}{|T_{\text{eligible}}|} \times 100\%$
   - **Academic Papers / Repository (%)**: $\frac{|\bigcup_{s \in S_{\text{repo}}} M_s|}{|T_{\text{eligible}}|} \times 100\%$
   *(Catatan: Total penjumlahan ketiga kategori bisa sedikit melebihi Overall Similarity karena satu paragraf yang sama bisa muncul sekaligus di halaman web dan publikasi ilmiah — identik dengan perilaku resmi Turnitin).*
3. **Mode Tampilan *Match Overview* vs. *All Sources***:
   - **Match Overview (Greedy Non-Overlapping Attribution)**: Mengurutkan sumber berdasarkan cakupan token terbesar; setiap token hanya diatribusikan ke satu sumber primer berwarna unik agar pembaca melihat sumber paling dominan tanpa duplikasi warna tumpang tindih.
   - **All Sources**: Menampilkan seluruh sumber kandidat yang melampaui ambang batas pada rentang teks tertentu meskipun tumpang tindih dengan sumber primer.

---

## 7. Kebutuhan Fungsional & Kriteria Penerimaan (*Functional Requirements*)

### Modul A: Ingesti Dokumen & Forensik Anti-Evasion

| ID | Prioritas | Persona | Deskripsi Kebutuhan | Kriteria Penerimaan (`Given / When / Then`) |
| :--- | :--- | :--- | :--- | :--- |
| **FR-01** | Must | P1, P2, P3 | Unggah dokumen `.pdf`, `.docx`, `.txt`, `.md` (hingga `100 MB` dan `800 halaman`) dengan validasi *magic bytes* & antivirus scan. | **Given** pengguna mengunggah file `.pdf` `12 MB`, **When** unggahan dikirim ke `/v1/submissions`, **Then** sistem memvalidasi MIME + *magic bytes*, menyimpan file terenkripsi di Object Storage, dan mengembalikan `202 Accepted` dengan `submission_id`. **Failure Case**: **Given** file `.exe` diubah ekstensinya menjadi `.pdf` atau melebihi `100 MB`, **When** diunggah, **Then** sistem menolak dengan `400 Bad Request` / `413 Payload Too Large` dan pesan error spesifik. |
| **FR-02** | Must | P1, P2 | Ekstraksi teks yang mempertahankan **koordinat kotak batas PDF (`page, x0, y0, x1, y1`)** dan pemetaan offset karakter presisi tinggi. | **Given** dokumen PDF 2-kolom (format IEEE/ACM/jurnal), **When** parser `Docling` + `pypdfium2` berjalan, **Then** urutan baca mengikuti alur kolom alami (bukan melintang antar kolom) dan `>= 98%` token memiliki koordinat kotak batas valid. **Failure Case**: **Given** PDF terproteksi kata sandi (*encrypted*), **When** diproses, **Then** status berubah menjadi `FAILED_ENCRYPTED_PDF` dengan panduan membuka proteksi sebelum unggah ulang. |
| **FR-03** | Must | P2, P3 | Deteksi forensik **serangan manipulasi teks (*Anti-Evasion Flags*)**: karakter *homoglyph* (Kiril/Yunani dalam teks Latin), karakter *zero-width* (`U+200B..U+FEFF`), dan teks tersembunyi warna putih-di-atas-putih di PDF. | **Given** naskah mengandung `>= 5` substitusi karakter Kiril dalam paragraf Bahasa Indonesia/Inggris atau teks berukuran `< 1pt` / warna sama dengan latar, **When** tahap forensik selesai, **Then** sistem menampilkan lencana **Integrity Flag** merah di laporan dengan jumlah temuan & lokasi halaman, sekaligus menormalisasi teks untuk pencocokan similarity yang jujur. **Failure Case**: **Given** rumus matematika sah dengan simbol Yunani (`α`, `β`, `Σ`), **When** dianalisis, **Then** simbol matematika dalam konteks persamaan tidak memicu *false alarm* homoglyph. |
| **FR-04** | Should | P1, P2 | Deteksi PDF berbasis gambar (*scanned PDF* tanpa lapisan teks) dan peringatan/fallback OCR terkelola. | **Given** PDF dengan kepadatan teks terekstrak `< 20 karakter/halaman` namun berisi objek gambar besar, **When** diperiksa, **Then** sistem menandai `SCANNED_DOCUMENT_DETECTED`, menampilkan estimasi waktu OCR, atau menolak secara jelas pada tier tanpa OCR. |

### Modul B: Zoning Struktural & Filter Pengecualian Real-Time

| ID | Prioritas | Persona | Deskripsi Kebutuhan | Kriteria Penerimaan (`Given / When / Then`) |
| :--- | :--- | :--- | :--- | :--- |
| **FR-05** | Must | P1, P2, P3 | Segmentasi otomatis zona ilmiah: `FRONT_MATTER`, `ABSTRACT`, `BODY`, `BLOCK_QUOTE`, `INLINE_QUOTE`, `INLINE_CITATION`, `BIBLIOGRAPHY`. | **Given** naskah skripsi Indonesia (memiliki "DAFTAR PUSTAKA") atau artikel Inggris ("References"), **When** pipeline zoning (`GROBID` + aturan struktural) selesai, **Then** seluruh entri bibliografi diberi tag `BIBLIOGRAPHY` dan teks dalam tanda petik ganda (`"..."` / `“...”`) diberi tag `INLINE_QUOTE`. **Failure Case**: **Given** naskah tanpa judul daftar pustaka standar, **When** detektor heuristik gagal yakin (`confidence < 0,7`), **Then** sistem tetap menandai seluruh teks sebagai `BODY` dan menginformasikan pengguna bahwa zona bibliografi tidak terdeteksi otomatis. |
| **FR-06** | Must | P1, P2, P3 | Filter dinamis real-time di laporan tanpa memindai ulang korpus: (1) *Exclude Quotes*, (2) *Exclude Bibliography*, (3) *Exclude Citations*, (4) *Exclude Abstract*, (5) *Exclude Small Matches* (`< N` kata atau `< X%`), (6) *Show Overlapping Sources (`all_sources`)*, (7) *Exclude Individual Match (`span_id`)*, dan *Restore All*. | **Given** laporan selesai dipindai dengan skor awal `34%`, **When** peninjau mengaktifkan *Exclude Bibliography*, *Exclude Quotes*, *Exclude Abstract*, atau mengecualikan satu blok teks spesifik (`span_id`), **Then** API menghitung ulang skor menggunakan interval-union dalam `< 300ms` (p95) dan memperbarui skor, *Top Sources*, serta *All Sources* secara instan. **Failure Case**: **Given** peninjau memasukkan `exclude_small_match_words` di atas batas kebijakan tenant (`max_exclude_small_match_words`) atau nilai negatif, **When** dikirim, **Then** sistem menolak dengan `422 Unprocessable Entity`. |
| **FR-07** | Should | P4 | Kebijakan penguncian filter tingkat institusi/fakultas (contoh: Admin melarang mahasiswa mengecualikan *small matches* `> 10` kata atau melarang *exclude abstract* untuk sertifikat resmi). | **Given** Admin menetapkan `max_exclude_words = 10` pada profil fakultas, **When** mahasiswa mencoba mengatur `25` kata pada pengecekan resmi, **Then** UI menonaktifkan input di atas `10` dan backend memaksakan batas kebijakan tersebut. |

### Modul C: Mesin Perbandingan Tri-Korpus & Tata Kelola Repositori

| ID | Prioritas | Persona | Deskripsi Kebutuhan | Kriteria Penerimaan (`Given / When / Then`) |
| :--- | :--- | :--- | :--- | :--- |
| **FR-08** | Must | P1, P2, P3 | Pencocokan **Korpus Publikasi Ilmiah** (indeks lokal OpenAlex `CC0`, metadata/teks OA Crossref/CORE/arXiv/Europe PMC, & indeks OAI-PMH kampus Indonesia). | **Given** dokumen mengandung 2 paragraf yang disalin dari artikel jurnal ber-DOI di korpus lokal, **When** pemindaian berjalan, **Then** sistem mencocokkan rentang karakter tepat dengan sumber publikasi termasuk judul, penulis, tahun, dan DOI aktif. **Failure Case**: **Given** API eksternal OpenAlex/CORE mengembalikan `429 Too Many Requests`, **When** circuit breaker terpicu, **Then** pemindaian tetap dilanjutkan memakai indeks lokal dan menandai peringatan parsial `PARTIAL_CORPUS_DEGRADED` di metadata laporan (tidak gagal total). |
| **FR-09** | Must | P1, P2, P3 | Pencocokan **Korpus Halaman Web Langsung** melalui ekstraksi frasa *high-entropy* -> pencarian Web Search API (Brave/Serper) -> unduh aman berproteksi SSRF + ekstraksi `trafilatura` -> penyelarasan teks. | **Given** naskah menyalin 150 kata dari blog publik atau Wikipedia Indonesia, **When** tahap Web Retrieval berjalan, **Then** sistem menemukan URL sumber, mengekstrak teks bersih, menyelaraskan rentang karakter, dan menampilkan tautan URL sumber + tanggal akses. **Failure Case**: **Given** URL hasil pencarian mengarah ke IP privat/loopback (`127.0.0.1`, `169.254.169.254`) atau melebihi batas timeout `5s` / ukuran `5 MB`, **When** fetcher memproses URL, **Then** SSRF guard memblokir permintaan secara diam-diam dan melanjutkan ke URL kandidat berikutnya. |
| **FR-10** | Must | P1, P2, P4 | Pencocokan **Repositori Tugas Akademik Multi-Tenant** dengan kontrol penyimpanan eksplisit: `NO_REPOSITORY` (default cek mandiri mahasiswa), `INSTITUTION_ONLY`, dan `CONSORTIUM_FINGERPRINT_ONLY`. | **Given** mahasiswa memilih `NO_REPOSITORY`, **When** pemindaian selesai, **Then** dokumen **hanya dibandingkan** terhadap korpus yang ada dan **tidak pernah** disisipkan ke `corpus_documents` / `corpus_chunks`, serta berkas mentah dihapus otomatis sesuai jadwal retensi (mis. 7 hari atau tombol *Delete Now*). **Failure Case**: **Given** tenant A memiliki makalah di `INSTITUTION_ONLY`, **When** pengguna tenant B memindai dokumen serupa, **Then** PostgreSQL RLS menjamin teks lengkap makalah tenant A **tidak pernah bocor** ke tenant B. |
| **FR-11** | Should | P2, P3 | Deteksi **Parafrase Semantik & Lintas Bahasa (Inggris -> Indonesia)** (`v2.0`) menggunakan `BAAI/bge-m3` + `bge-reranker-v2-m3`. | **Given** paragraf Bahasa Inggris dari jurnal Open Access diterjemahkan langsung ke Bahasa Indonesia tanpa sitasi, **When** lapisan L2/L3 aktif, **Then** sistem menandai blok tersebut sebagai `SEMANTIC_CROSS_LINGUAL_MATCH` dengan skor kemiripan semantik & teks sumber asli bahasa Inggris di panel pembanding. **Failure Case**: **Given** dua teks hanya berbagi istilah teknis standar bidang studi tanpa kemiripan gagasan/struktur, **When** cross-encoder memverifikasi (`score < 0,72`), **Then** kandidat dibuang untuk mencegah *false positive*. |
| **FR-12** | Should | P4 | **OAI-PMH 2.0 Harvester** terjadwal untuk menelan metadata dan PDF Open Access dari repositori kampus (EPrints, DSpace, OJS 3). | **Given** Admin mendaftarkan base URL OAI-PMH kampus (`verb=ListRecords`, `metadataPrefix=oai_dc`), **When** sinkronisasi inkremental berjalan, **Then** sistem mematuhi `resumptionToken` dan jeda sopan, lalu mengindeks sidik jari Winnowing + embedding tanpa menduplikasi rekaman yang sudah ada. **Failure Case**: **Given** server repositori kampus down (`503`), **When** panen gagal, **Then** sistem menyimpan *cursor checkpoint* terakhir dan menjadwalkan ulang dengan *exponential backoff*. |

### Modul D: Penampil Interaktif, Audit Pengecualian, & Sertifikat Digital

| ID | Prioritas | Persona | Deskripsi Kebutuhan | Kriteria Penerimaan (`Given / When / Then`) |
| :--- | :--- | :--- | :--- | :--- |
| **FR-13** | Must | P1, P2, P3 | **Penampil Laporan Split-Screen Interaktif** (kiri: dokumen asli PDF via `PDF.js` dengan sorotan warna per nomor sumber; kanan: panel *Match Overview*, *All Sources*, *Filters*, dan *Integrity Flags*). | **Given** pengguna membuka laporan selesai, **When** pengguna mengeklik sumber `#2 (6%)` di panel kanan, **Then** panel kiri menggulir halus (*smooth scroll*) ke halaman sorotan pertama sumber `#2`, menampilkan perbandingan cuplikan teks berdampingan (*side-by-side snippet diff*), dan tombol navigasi `Prev/Next occurrence`. **Failure Case**: **Given** dokumen sangat panjang (`500 halaman`), **When** pengguna menggulir cepat, **Then** rendering menggunakan virtualisasi halaman PDF sehingga penggunaan memori browser tetap stabil tanpa *freeze*. |
| **FR-14** | Must | P2, P3, P4 | **Pengecualian Sumber Individual (*Exclude Source*) dengan Jejak Audit (*Audit Trail*)**. | **Given** Dosen melihat kemiripan `18%` berasal dari pracetak/draft resmi milik mahasiswa itu sendiri, **When** Dosen mengecualikan sumber tersebut dengan alasan wajib `"Draft resmi penulis di repositori seminar"`, **Then** skor dihitung ulang otomatis, aksi dicatat permanen di `report_audit_logs` (aktor, waktu, skor sebelum/sesudah, alasan), dan dapat dibatalkan (*restore*). |
| **FR-15** | Must | P1, P2, P3, P4 | **Ekspor Laporan PDF Tersorot (*Highlighted Report PDF*) & Digital Receipt Ber-QR Code**. | **Given** laporan selesai, **When** pengguna memilih *Unduh Laporan Resmi*, **Then** sistem menghasilkan PDF berisi naskah dengan sorotan warna, ringkasan persentase per korpus, daftar sumber lengkap, konfigurasi filter yang digunakan, *disclaimer* integritas akademik, dan **QR Code verifikasi publik** (`/verify/{receipt_hash}`) yang menampilkan hash SHA-256 dokumen, tanggal pindai, dan skor resmi (untuk mencegah pemalsuan angka PDF oleh oknum). |
| **FR-16** | Must | P1, P2 | **Progres Pemindaian Real-Time (SSE)** menampilkan tahapan: *Uploading -> Forensics & Parsing -> Scholarly Search -> Web Search -> Repository Search -> Alignment -> Ready*. | **Given** pemindaian baru dimulai, **When** klien berlangganan `GET /v1/submissions/{id}/events`, **Then** pembaruan tahap dikirim melalui Server-Sent Events (SSE) setiap perubahan status dengan *fallback polling* otomatis jika koneksi SSE terputus. |

### Modul E: Verifikasi Sitasi & Referensi Anti-Halusinasi

| ID | Prioritas | Persona | Deskripsi Kebutuhan | Kriteria Penerimaan (`Given / When / Then`) |
| :--- | :--- | :--- | :--- | :--- |
| **FR-17** | Should | P2, P3 | **Audit Daftar Pustaka Multi-Registri & Deteksi Halusinasi/Retraksi DOI** (hingga `60` entri/naskah) mencocokkan terhadap Crossref dengan fallback otomatis OpenAlex & DataCite (untuk DOI arXiv `10.48550/*` dan Zenodo), cek kecocokan judul (*anti-title-hijacking*), cek tahun, serta status penarikan (*retraction*). | **Given** daftar pustaka mengandung 25–60 referensi termasuk DOI arXiv/DataCite dan DOI dicatut ke judul fiktif, **When** Modul Audit Sitasi berjalan, **Then** DOI arXiv valid terverifikasi via OpenAlex/DataCite (tidak salah divonis 404), DOI dengan judul tidak cocok atau artikel ditarik ditandai `MISMATCH`, dan DOI tidak terdaftar di ketiga registri ditandai `NOT_FOUND`. **Failure Case**: **Given** buku cetak lama tanpa DOI, **When** diverifikasi, **Then** sistem menjalankan pencarian bibliografi Crossref atau menandai `MANUAL_REVIEW`. |
| **FR-18** | Should | P1, P3 | **Audit Konsistensi Dua Arah Sitasi Teks <-> Daftar Pustaka**: mendeteksi sitasi dalam teks `(Penulis, Tahun)` tanpa entri Daftar Pustaka (`missing_in_bibliography`) serta entri Daftar Pustaka yang tidak pernah disitasi di isi naskah (`uncited_in_body`). | **Given** teks menyebut `(Kemenristek, 2023)` tanpa entri di Daftar Pustaka dan mencantumkan referensi yatim di Daftar Pustaka, **When** audit struktural selesai, **Then** objek `citation_consistency` menampilkan kedua daftar temuan secara terstruktur di tab *Audit Sitasi*. |

### Modul F: Kolaborasi Kelas, LMS/OJS, & Adapter Resmi Turnitin Core API (`TCA v1`)

| ID | Prioritas | Persona | Deskripsi Kebutuhan | Kriteria Penerimaan (`Given / When / Then`) |
| :--- | :--- | :--- | :--- | :--- |
| **FR-19** | Should | P2, P4 | **Manajemen Kelas / Batch Assignment & Deteksi Kolusi Antar Mahasiswa (*Peer Collusion Matrix*)**. | **Given** Dosen mengunggah 40 makalah dalam 1 tugas kelas, **When** pemindaian batch selesai, **Then** sistem menghasilkan matriks kemiripan berpasangan (*pairwise collusion graph*) menyoroti pasangan mahasiswa dengan kemiripan `>= 30%`. |
| **FR-20** | Should | P3, P4 | **Webhook & Plugin Integrasi OJS 3 / Moodle (LTI 1.3)** untuk pemeriksaan otomatis saat naskah diunggah ke sistem jurnal/LMS. | **Given** OJS 3 mengirim webhook submisi baru bertanda tangan HMAC-SHA256, **When** laporan VeriKarya selesai, **Then** VeriKarya mengirim callback ke OJS 3 berisi skor, ringkasan, dan tautan penampil *single-use signed URL*. |
| **FR-21** | Could | P4 | **Adapter Opsional Official Turnitin Core API (`TCA v1`)** bagi tenant kampus/jurnal yang memiliki lisensi resmi Turnitin. | **Given** Admin tenant mengonfigurasi `TCA Base URL` + `API Key` (terenkripsi KMS), **When** naskah dikirim melalui mode `provider=turnitin_tca`, **Then** sistem menjalankan `GET /api/v1/features-enabled`, memeriksa EULA (`HTTP 451` handler), mengirim submisi + file, memverifikasi webhook `X-Turnitin-Signature`, dan menampilkan skor/tautan Cloud Viewer resmi Turnitin. **Failure Case**: **Given** kunci API TCA kedaluwarsa (`401`), **When** permintaan gagal, **Then** sistem memberi peringatan ke Admin tanpa mengekspose isi kunci di log. |
| **FR-22** | Must | P1, P2, P4 | **Penghapusan Mandiri (*Right to Erasure*) & Retensi Otomatis UU PDP**. | **Given** pengguna menekan *Hapus Permanen* pada draf mode `NO_REPOSITORY`, **When** dikonfirmasi, **Then** objek file di S3/MinIO, teks mentah, dan `matched_spans` dihapus permanen dalam `< 24 jam` dan tercatat di audit log penghapusan. |
| **FR-23** | Must | P4 | **Multi-Tenant RBAC & Isolasi Data Ketat** (`SuperAdmin`, `InstitutionAdmin`, `Reviewer/Lecturer`, `JournalEditor`, `Student`). | **Given** pengguna dengan peran `Student`, **When** mencoba mengakses endpoint `/v1/admin/oai-sources` atau melihat dokumen mahasiswa lain, **Then** sistem mengembalikan `403 Forbidden`. |
| **FR-24** | Should | P4 | **Dasbor Analitik & Kuota Institusi** (total dokumen dipindai, distribusi skor kemiripan per fakultas/prodi, biaya kuota Web Search API per bulan). | **Given** Admin membuka dasbor bulanan, **When** rentang tanggal dipilih, **Then** sistem menampilkan tren jumlah pindai, rata-rata skor, dan sisa kuota API dengan peringatan saat pemakaian melewati `80%`. |

---

## 8. Alur Pengguna Utama (*User Flows*)

### 8.1 Alur Pemindaian Naskah & Kontrol Repositori

```mermaid
flowchart TD
    A["Pengguna Unggah Naskah (.pdf / .docx / .tex)"] --> B{"Validasi MIME, Ukuran <= 100MB, & Antivirus"}
    B -- "Gagal" --> B1["Tampilkan Error Spesifik (400 / 413)"]
    B -- "Lolos" --> C["Pilih Mode Repositori & Filter Awal"]
    C --> D{"Mode Penyimpanan?"}
    D -- "No Repository (Draft Mandiri)" --> E["Set deposit_policy = NO_REPOSITORY"]
    D -- "Institutional Official Check" --> F["Konfirmasi Persetujuan EULA & Kebijakan Kampus"]
    F --> G["Set deposit_policy = INSTITUTION_ONLY"]
    E --> H["Antre Worker Asinkron + Stream Progres SSE"]
    G --> H
    H --> I["Tahap 0: Forensik Anti-Evasion & Zoning (GROBID / Docling)"]
    I --> J["Tahap 1-3: Perbandingan Tri-Korpus & Alignment"]
    J --> K["Simpan matched_spans + Hitung Skor Interval-Union"]
    K --> L["Penampil Interaktif Split-Screen (PDF.js + Diff Panel)"]
    L --> M["Toggle Filter Real-Time (< 300ms) / Exclude Source"]
    M --> N["Unduh Highlighted PDF & Digital Receipt QR"]
```

### 8.2 Alur Interaksi Asinkron & Filter Real-Time

```mermaid
sequenceDiagram
    actor User as "Mahasiswa / Dosen / Editor"
    participant Web as "Next.js Web App (PDF.js)"
    participant API as "FastAPI Gateway"
    participant Queue as "Redis + Worker Pipeline"
    participant DB as "PostgreSQL + pgvector"

    User->>Web: Unggah file + pilih NO_REPOSITORY
    Web->>API: POST /v1/submissions (multipart)
    API->>DB: Simpan metadata & status QUEUED
    API->>Queue: Enqueue scan_submission_job(id)
    API-->>Web: 202 Accepted (submission_id)
    Web->>API: Subscribe SSE /v1/submissions/{id}/events
    Queue->>API: Progress: FORENSICS_AND_ZONING -> CORPUS_MATCHING -> ALIGNMENT
    API-->>Web: SSE Event Updates
    Queue->>DB: Simpan document_zones, matched_spans, report_summary
    Queue->>API: Progress: COMPLETED
    API-->>Web: SSE COMPLETED
    Web->>API: GET /v1/reports/{report_id}
    API-->>Web: JSON Skor, Zona, & Bounding-Box Spans
    User->>Web: Aktifkan "Exclude Bibliography" & "Exclude Quotes"
    Web->>API: PATCH /v1/reports/{report_id}/filters
    API->>DB: Baca matched_spans + Hitung ulang Interval-Union (< 300ms)
    API-->>Web: Skor & Highlight Terbarukan (Tanpa Re-Crawl)
```

---

## 9. Katalog Kasus Tepi & Penanganan Galat (*Edge Cases & Error States*)

| # | Skenario Edge Case | Perilaku yang Diharapkan Sistem |
| :--- | :--- | :--- |
| 1 | **PDF Terenkripsi / Protected Copy** | Menolak ekstraksi pada tahap awal dengan status `FAILED_ENCRYPTED_PDF` dan instruksi jelas; tidak memotong kuota pindai pengguna. |
| 2 | **PDF Pindaian (Scan Gambar) Tanpa Text Layer** | Mendeteksi kepadatan teks `< 20 char/hal`, menandai `SCANNED_DOCUMENT_DETECTED`, dan menawarkan mode OCR (atau penolakan eksplisit pada paket non-OCR). |
| 3 | **Naskah Bahasa Campuran (Indonesia + Istilah/Abstrak Inggris)** | Deteksi bahasa dijalankan **per paragraf/kalimat** (`lingua-language-detector`), bukan per dokumen, sehingga abstrak Bahasa Inggris dan isi Bahasa Indonesia masing-masing memakai stemmer/normalizer yang tepat. |
| 4 | **Serangan Homoglyph Kiril & Zero-Width Characters** | Teks dinormalisasi untuk pencocokan similarity (sehingga trik bypass tidak menurunkan skor), sambil memunculkan peringatan *Integrity Flag* merah bagi dosen/editor. |
| 5 | **Tumpang Tindih Banyak Sumber pada 1 Paragraf** | Menggunakan *interval-union* untuk mencegah skor `> 100%`; *Match Overview* mengatribusikan ke sumber berdaya tutup tertinggi, sedangkan *All Sources* tetap mendaftar seluruh sumber. |
| 6 | **Upstream Web Search API atau OpenAlex Rate-Limited (`429`)** | *Circuit breaker* & *exponential backoff*; jika habis percobaan, laporan tetap selesai dengan korpus yang berhasil + banner transparan `Pencarian Web Parsial` agar pengguna tidak dibohongi skor `0%` palsu. |
| 7 | **Dokumen Sangat Pendek (`< 50 kata`)** | Menolak pemindaian dengan pesan `MINIMUM_WORD_COUNT_NOT_MET` (`422`) karena statistik persentase kemiripan tidak bermakna di bawah 50 kata. |
| 8 | **Unggah Ulang Draf Revisi oleh Penulis yang Sama** | Jika mode `NO_REPOSITORY` digunakan, revisi ke-2 tidak akan mencocokkan draf ke-1. Jika mode `INSTITUTION_ONLY` digunakan untuk tugas bertahap, sistem mendeteksi kesamaan `(author_id, assignment_id)` untuk menandai *previous submission* agar tidak memicu *false self-plagiarism*. |
| 9 | **Teks Boilerplate Hukum / Template Lembar Pengesahan Kampus** | Admin kampus dapat mendaftarkan *Institutional Template Exclusion* (contoh: teks standar *Lembar Pengesahan*, *Surat Pernyataan Orisinalitas*) agar tidak menggelembungkan skor skripsi. |
| 10 | **Tabel & Persamaan Matematika Padat (STEM)** | `Docling`/`GROBID` memisahkan blok persamaan dan sel numerik tabel agar deretan angka statistik tidak memicu *noise* pencocokan palsu. |
| 11 | **Tautan Web Sumber Mati (*404 / Paywalled*) Saat Fetching** | *Fetcher* menandai URL sebagai *snippet-only match* (menggunakan cuplikan terverifikasi dari Search API bila memadai) dan memberi keterangan bahwa halaman penuh tidak dapat diakses. |
| 12 | **Pemalsuan Laporan PDF oleh Pengguna Tidak Bertanggung Jawab** | Setiap PDF resmi disegel dengan kode QR menuju halaman verifikasi publik yang menyimpan `SHA-256` teks naskah, tanggal pindai, filter aktif, dan skor asli di server. |

---

## 10. Kebutuhan Non-Fungsional (*Non-Functional Requirements / SLOs*)

1. **Performa & Skalabilitas**:
   - Latensi API CRUD (p95): `< 200 ms`.
   - Recalculate filter laporan (p95): `< 300 ms`.
   - Throughput pemindaian: mendukung minimal `100` pemindaian konkuren pada klaster awal dengan autoscaling worker berbasis kedalaman antrean Redis.
2. **Keamanan & Privasi (`UU PDP No. 27 Tahun 2022` & OWASP ASVS L2)**:
   - Enkripsi *in-transit* `TLS 1.3` dan *at-rest* `AES-256-GCM` untuk Object Storage (S3/MinIO) dan backup DB.
   - Isolasi multi-tenant ditegakkan pada lapisan database menggunakan **PostgreSQL Row-Level Security (RLS)** (`tenant_id = current_setting('app.current_tenant_id')::uuid`).
   - Proteksi **SSRF (Server-Side Request Forgery)** ketat pada modul Web Fetcher: memblokir blok IP RFC 1918, loopback, link-local (`169.254.0.0/16`), IPv6 ULA, dan DNS rebinding sebelum koneksi HTTP dibuka.
   - **Zero-Training Guarantee**: Kontrak operasional menjamin naskah pengguna tidak pernah dikirim ke penyedia LLM untuk pelatihan model.
3. **Aksesibilitas & Pengalaman Pengguna**:
   - Mematuhi **WCAG 2.2 Level AA**: palet warna sorotan sumber memiliki kontras memadai dan dilengkapi penanda angka/pola (ramah buta warna), serta navigasi keyboard penuh (`Tab`, `J`/`K` antar sorotan).
   - Antarmuka dwibahasa penuh (**Bahasa Indonesia** sebagai default dan **English**).
4. **Observabilitas & Auditabilitas**:
   - *Structured JSON logging* tanpa pernah mencatat isi naskah mentah atau rahasia API (`K7`).
   - OpenTelemetry tracing per `submission_id` melacak durasi setiap tahap (parsing, L0/L1, web search, L2/L3, alignment) serta pelacakan biaya kueri Web Search API per tenant.

---

## 11. Risiko, Asumsi, Dependensi, & Pertanyaan Terbuka

### 11.1 Matriks Risiko Utama
| Risiko | Dampak | Probabilitas | Mitigasi |
| :--- | :--- | :--- | :--- |
| **Biaya Web Search API membengkak** saat banyak skripsi 150 halaman dipindai | Tinggi | Sedang | Seleksi kueri *high-entropy shingle* (maks 1 kueri per 150–250 kata unik), deduplikasi & *cache* Redis URL 14 hari, serta *skip* web query untuk paragraf yang sudah cocok `>= 85%` di korpus ilmiah lokal. |
| **Pelanggaran Lisensi Copyleft (AGPL-3.0)** di backend SaaS | Kritis | Tinggi (jika tidak diaudit) | Dilarang keras memakai `PyMuPDF` (`AGPL-3.0`) dan `aegis-integrity` (`AGPL-3.0`) di kode backend SaaS; seluruh stack produksi dikunci ke lisensi permisif (`MIT`/`Apache-2.0`/`BSD`/`LGPL`) [Terverifikasi: PyPI Registry 2026-12-08]. |
| **False Positive pada Bahasa Indonesia Formal / Tinjauan Pustaka Umum** | Sedang | Sedang | Penerapan *stop-phrase/boilerplate filter*, `PySastrawi` stemming opsional terpisah dari verbatim exact match, dan verifikasi ambang batas minimum `8` kata berurutan. |
| **Harapan Pengguna atas Skor 100% Identik dengan Turnitin Global Student DB** | Tinggi | Tinggi | Transparansi produk bahwa basis data mandiri membandingkan terhadap Publikasi Ilmiah + Web + Repositori Kampus sendiri; menyediakan **Adapter `TCA v1`** bagi kampus yang membutuhkan akses resmi ke *Turnitin Global Student Paper Database*. |

### 11.2 Pertanyaan Terbuka (*Open Questions*) & Target Keputusan
| ID | Pertanyaan | Pemilik | Target Keputusan |
| :--- | :--- | :--- | :--- |
| **OQ-01** | Apakah model bisnis awal menargetkan B2B kampus/jurnal (lisensi tahunan + self-hosted on-premise) atau B2C pay-per-scan mahasiswa, atau hibrida? | Product Owner | Sebelum Sprint 1 (menentukan modul billing & quota) |
| **OQ-02** | Apakah tersedia GPU khusus (mis. 1x NVIDIA L4 / RTX 4090 / A10G) pada rilis `v1.5–v2.0` untuk inferensi `BAAI/bge-m3` + `bge-reranker-v2-m3`, atau memakai API embedding *Zero-Data-Retention*? | Tech Lead / Infra | Sebelum kickoff Fase 3 |
| **OQ-03** | Kampus atau pengelola jurnal Indonesia mana yang menjadi mitra pilot pertama untuk integrasi **OAI-PMH** dan validasi dataset uji 100 skripsi nyata? | Product / Partnerships | Sebelum akhir Fase 2 |
