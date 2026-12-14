# Structured Engineering Plan, Quality Gates, & Traceability Matrix: VeriKarya v3.0

> **Untuk Tim Engineer & Agentic Workers**: Ikuti urutan fase dan dependensi paket kerja di bawah secara ketat. Setiap paket kerja (*Work Package*) berakhir dengan deliverable yang dapat diuji secara independen, gerbang verifikasi deterministik (*Quality Gate*), dan *commit* atomik kecil. **Dilarang menulis kode implementasi sebelum rancangan disetujui oleh pemilik proyek.**

- **Goal**: Meningkatkan platform VeriKarya eksisting menjadi arsitektur **3-Engine Adaptive Precision (`v3.0`)** agar mode mandiri (*Sovereign Deep v6*) mencapai akurasi *similarity* dan deteksi AI Bahasa Indonesia + Inggris setara **Mulfu Similarity Checker** & berparitas tinggi terhadap Turnitin (dengan biaya satuan Rp 1.760–2.880/cek), sekaligus menyediakan konektor resmi **Copyleaks v3**, **DrillBit v1**, **GPTZero 4.2m / Pangram 4.1**, dan **Hardened Institutional Turnitin TCA v1**.
- **Architecture**: Evolusi inkremental non-destruktif (CPU-First di Fase 1–2) dari monorepo Clean Architecture eksisting (`FastAPI + SQLAlchemy Async + Next.js 16.5.1`) dengan menambahkan klaster worker terdistribusi **Taskiq 0.13.0 + `taskiq-redis` 1.2.4** pada instance **`redis-queue` terpisah (`noeviction` + AOF)**, indeks lokal PostgreSQL 17 **`corpus_chunks` (`GIN bigint[]` + `pgvector` C extension `>= 0.7.0` `halfvec(1024)` HNSW)** yang dipasok **OAI-PMH 2.0 Harvester Async (`httpx` SSRF-safe + `lxml` anti-XXE, patuh UU Hak Cipta 28/2014)**, **2-Pass Adaptive Short-Phrase Web Probing (Brave + Exa)** + **`trafilatura.extract` / `citation_pdf_url`**, aligner bilingual **`snowballstemmer` (`BSD-3-Clause` ID+EN) + opt-in `BAAI/bge-m3`**, serta **Language-Aware Hybrid AI Detector v2** (*ProseGuard mmBERT INT8 ONNX CPU + opt-in GPU Binoculars Qwen2.5-1.5B + GPTZero 4.2m / Pangram 4.1 / Originality 5.0*).
- **Tech Stack**: Python `3.12+`, `fastapi==0.165.2` (kompatibel hingga `0.167.0`), `SQLAlchemy==2.1.10`, `asyncpg==0.32.0`, `alembic==1.20.1`, `pgvector==0.5.1` (klien Python; PostgreSQL `vector` C extension `>= 0.7.0`), `taskiq==0.13.0`, `taskiq-redis==1.2.4`, `redis==8.2.0`, `httpx==0.29.0`, `pypdfium2==5.15.2`, `pypdf==7.3.1`, `python-docx==1.2.0`, `trafilatura==2.4.0` (core only), `lxml==6.2.1`, `snowballstemmer==3.2.1`, `lingua-language-detector==2.2.0`, `pysbd==0.3.4`, `RapidFuzz==3.14.7`, `datasketch==2.0.0`, `FlagEmbedding==1.4.2`, `sentence-transformers==6.3.0`, `onnxruntime==1.32.0`, `pangram-sdk==1.2.0`, `cryptography==51.0.1`, `boto3==1.44.22`, `opentelemetry-api==1.46.1`, `prometheus-client==0.26.0`, `next==16.5.1`, `react==19.3.1`, `typescript==7.0.2`, `zod==4.6.7` (0 CVE, 0 AGPL, 0 CC BY-NC-SA) [Terverifikasi: `verify_claims.cjs --check-registry` & PyPI metadata 2026-12-11].
- **Spec**: [SYSTEM_ARCHITECTURE_AND_FLOW.md](../docs/SYSTEM_ARCHITECTURE_AND_FLOW.md) & [architecture-decision-matrix-v3.json](../docs/architecture-decision-matrix-v3.json).

---

## Global Constraints (Invarian Mutlak Non-Negosiabel)

1. **0-AGPL & 0-Non-Commercial License Lock**: Dilarang menginstal `pymupdf`, `aegis-integrity` (`GNU AGPL-3.0`), `PySastrawi` (kamus Kateglo `CC-BY-NC-SA 3.0`), bobot `pangram/editlens_*` (`CC BY-NC-SA 4.0`), `Qwen2.5-3B/72B` (non-Apache), atau mengaktifkan `Semantic Scholar` (`CC BY-NC`) secara default di mode komersial.
2. **0-CVE Supply-Chain & Dependency Compatibility Pinning**: Setiap paket baru wajib dikunci versi eksaknya di `services/api/requirements.lock` / `requirements.prod.lock`, bebas konflik versi (contoh: gunakan `taskiq-redis==1.2.4` untuk `redis==8.2.0`, bukan `arq` yang menuntut `redis<6`), dan lolos `verify_claims.cjs --check-registry --fail-on-risk`.
3. **1:1 Turnitin Web Integrity PDF Order**: Pertahankan urutan wajib `Cover Page -> Integrity Overview -> Top Sources -> Integrity Submission` (`trn:oid:::3618:{id}`, `GMT+7`, `pypdfium2` + `pypdf >= 7.0` `add_page` sebelum `merge_page`).
4. **PostgreSQL 17 `FORCE ROW LEVEL SECURITY` & Scoped Webhooks**: Setiap tabel multi-tenant baru wajib mengaktifkan `FORCE ROW LEVEL SECURITY` dan diakses melalui role `verikarya_app` (`NOSUPERUSER NOBYPASSRLS`); seluruh webhook masuk wajib memakai *scoped lookup GUC* atau path per-tenant; skrip `init_db_schema` (`database.py:147-148`) diperbarui untuk migrasi `004–006`; seluruh migrasi wajib punya `.down.sql` reversibel yang menghapus indeks sebelum `DROP COLUMN`.
5. **Fail-Closed Per-Hop SSRF, Anti-XXE & Anti-Evasion**: Seluruh HTTP fetch eksternal wajib pure async `httpx` dengan `follow_redirects=False` + `validate_outbound_url_async` per-hop (dilarang memakai `trafilatura.fetch_url()` maupun `Sickle` sync `requests`); seluruh XML OAI-PMH di-parse via `lxml.etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)`. `forensics.py` tetap `O(N)` (`MAX_FORENSIC_FLAGS = 200`, `0` *false alarm* simbol Yunani matematika).
6. **Privasi UU PDP Pasal 8, UU Hak Cipta 28/2014 & Zero-Regression UI**: `NO_REPOSITORY` tetap default mutlak; korpus global hanya menyimpan sidik jari + fair-use excerpt `<= 500` char untuk karya non-CC; `DESIGN.md` v2.0 (nol ungu/violet!) dan batas `next.config.ts` (`100mb`/`90s`) dihormati penuh; `ProofingCanvas` memakai mode toggle eksklusif (tanpa `<mark>` bersarang); produksi CSP tanpa `'unsafe-eval'`; kompatibel Windows PowerShell 5.1.

## Review Focus (5 Kelas Kegagalan Kritis yang Wajib Diuji di Setiap Fase)

1. **SSRF & DNS-Rebinding pada Redirect Kampus `.ac.id`**: Sebuah URL repositori kampus `http://eprints.kampus.ac.id/123` melakukan `302 Redirect` ke `http://169.254.169.254/latest/meta-data/` atau IP privat IPv4-mapped IPv6 `::ffff:127.0.0.1` -> Hydrator & OAI Harvester WAJIB memblokir secara diam-diam pada hop redirect dan tidak pernah membocorkan isi internal.
2. **Korupsi Offset Karakter AI Highlights pada Dokumen Bertabel/Daftar Isi**: Naskah skripsi yang diawali 8 halaman Cover/Daftar Isi/Tabel lalu diikuti prosa Bab I–III -> Offset `char_start..char_end` dari GPTZero/Pangram/Originality/Binoculars WAJIB dipetakan tepat ke indeks `raw_text` (bukan `prose_joined`), sehingga sorotan biru di UI dan Mode A/B PDF tidak bergeser satu karakter pun.
3. **Bias False Positive AI pada Skripsi Bahasa Indonesia Formal Pra-2022**: Paragraf tulisan manusia formal yang padat kata berimbuhan (`mengimplementasikan`, `berkesinambungan`, `"oleh karena itu"`, `"selain itu"`) -> AI Detector v2 WAJIB merutekan `id` hanya ke model yang mendukung `id` dan menjaga `FPR <= 1,5%` pada korpus pra-2022.
4. **Webhook Ganda / Out-of-Order & Kegagalan Job Berbayar**: Midtrans mengirim notifikasi `settlement` 2 kali atau sebelum `pending`, atau `scan_job` berbayar gagal permanen karena crash worker -> Saldo `credit_wallets` tidak boleh bertambah ganda (`UNIQUE (user_id, entry_type, ref_id)`), dan kegagalan job permanen wajib memicu tepat 1 kali `CREDIT_REFUND`.
5. **Kegagalan Parsial Upstream (`429/5xx`) & Kebocoran Lintas Tenant pada `corpus_chunks`**: Brave/OpenAlex membalas `429` di tengah scan, sementara Tenant B memindai naskah yang mirip dengan skripsi `INSTITUTION_ONLY` milik Tenant A -> Scan tetap selesai dengan `COMPLETED_DEGRADED` + banner transparan (bukan `0%` palsu), dan query GIN/HNSW di `corpus_chunks` di bawah role `verikarya_app` mengembalikan **0 baris** milik Tenant A untuk Tenant B.

---

## Pilar 5: Structured Engineering Plan (5 Fase, 16 Paket Kerja)

```mermaid
flowchart LR
    P1["Fase 1: Durable Taskiq/Dual-Redis, Bug Fixes, & 2-Pass Web Probing (2 Mg)"] --> P2["Fase 2: Async OAI-PMH Kampus ID, GIN Chunks, & Hydration Cache (2-3 Mg)"]
    P2 --> P3["Fase 3: Snowball ID+EN L0-L1, Opt-In BGE-M3 L2-L3, & Hybrid AI v2 (3 Mg)"]
    P2 --> P4["Fase 4: Copyleaks/DrillBit/TCA v1, UI AI Canvas, & B2C QRIS Opsional (2-3 Mg)"]
    P3 --> P5["Fase 5: Benchmark 50 Skripsi, Load/Chaos, Security Audit, & Rilis (2 Mg)"]
    P4 --> P5
```

*(Catatan: Fase 3 dan Fase 4 dapat berjalan paralel pada 2 jalur tim setelah fondasi Fase 2 selesai karena kontrak `SimilarityProviderPort` dan `scan_jobs` sudah terkunci di Fase 1–2).*

---

### Fase 1: Fondasi Durable Worker, Perbaikan 5 Bug Kritis, & Quick-Win Recall Web (Estimasi: 2 Minggu)

**Sasaran Fase**: Menghilangkan batas in-process 32 detik, memperbaiki seluruh bug akurasi/offset/denominator yang teraudit di codebase saat ini, dan langsung menaikkan *recall* skripsi Indonesia dari `1%` ke kisaran `15%–45%` melalui 2-Pass Adaptive Web Probing + API keys terkelola.

#### WP-1.1: Migrasi Antrean In-Process ke Durable `Taskiq 0.13.0` + `taskiq-redis 1.2.4` + Dual-Redis + Migration `004` (`Kompleksitas: L`)
- **Prasyarat**: Pemisahan `redis-queue` (`--maxmemory-policy noeviction --appendonly yes`) dan `redis-cache` (`256MB allkeys-lru`) di `infra/docker-compose.yml`.
- **Files & Interfaces**:
  - Create: `infra/migrations/004_durable_jobs_and_provider_configs.up.sql`, `infra/migrations/004_durable_jobs_and_provider_configs.down.sql`, `services/api/src/verikarya_api/workers/__init__.py`, `services/api/src/verikarya_api/workers/taskiq_broker.py`, `services/api/src/verikarya_api/workers/scan_tasks.py`.
  - Modify: `services/api/src/verikarya_api/infrastructure/database.py` (perbarui `init_db_schema` agar tidak *short-circuit* di `V1..V3` dan siapkan Alembic), `services/api/src/verikarya_api/services/job_queue.py`, `services/api/src/verikarya_api/routers/submissions.py` (terima `batch_id` opsional per-file `<= 50 MB` agar aman di bawah proxy `100mb` Next.js), `services/api/src/verikarya_api/routers/reports.py` (ubah `POST /v1/reports/{id}/rescan` menjadi `202 Accepted` asinkron), `services/api/src/verikarya_api/core/security.py` (Redis JWT `jti` denylist), `services/api/src/verikarya_api/infrastructure/models.py`, `infra/docker-compose.yml` (tambah `redis-queue` + service `worker-retrieval`).
  - Produces: `enqueue_scan_job(session, broker, job_payload) -> ScanJob`, `stream_job_events_pubsub(redis_queue, job_id, last_event_id) -> AsyncIterator[str]`.
- **Deliverable Terverifikasi**: 2 replica FastAPI + 1 worker Taskiq memproses unggahan & rescan secara asinkron dengan SSE real-time via Redis Pub/Sub, `redis-queue` bebas *eviction*, *idempotency key* menolak duplikat, dan restart container API tidak menghilangkan status `scan_jobs`.
- **Risiko & Mitigasi**: Lingkungan dev lokal Windows tanpa Redis -> sediakan fallback otomatis `InMemoryJobBackend` khusus `VERIKARYA_ENV=development` bila `VERIKARYA_REDIS_QUEUE_URL=""`, sementara `production` wajib fail-closed jika `redis-queue` kosong.
- **Definition of Done**: `pytest tests/test_job_queue_taskiq.py tests/test_migrations_and_perf.py -v` PASS (termasuk rollback `004.down.sql` dan multi-subscriber SSE test).

#### WP-1.2: Perbaikan 6 Cacat Akurasi, Keamanan RLS Webhook, & Kontrak Eksisting (`Kompleksitas: M`)
- **Prasyarat**: Tidak ada (dapat dikerjakan paralel dengan WP-1.1).
- **Files & Interfaces**:
  - Modify:
    1. `services/api/src/verikarya_api/services/scan_service.py`: kirim `query_hashes` dari `compute_winnowing_hashes(tokens)` ke `get_candidates_for_tenant()`.
    2. `packages/similarity_core/src/similarity_core/interval_union.py`: ubah penyebut skor menjadi `eligible_words = max(1, total_words - excluded_zone_token_count)` dengan `scoring_version = 2` (mempertahankan `scoring_version = 1` pada laporan arsip lama agar skor historis tidak bergeser!).
    3. `packages/ai_detector/src/ai_detector/providers.py`: (a) perbaiki bug offset dengan memetakan cuplikan span kembali ke indeks karakter `raw_text` memakai `block_offsets`, (b) ganti Originality `"multilang"` yang pensiun menjadi `"model-5.0"`, (c) perbaiki endpoint Pangram ke `text.external-api.pangram.com/task` (async), (d) tambahkan adapter **GPTZero (`Model 4.2m`)** via pure async `httpx`.
    4. `services/api/src/verikarya_api/services/tca_sync_service.py`: perbaiki `export_tca_official_pdf()` dengan polling eksponensial (`max 15x`, `2s..8s`) + **perbaiki bug laten `FORCE RLS` pada baris 189** dengan mengikat scoped lookup GUC `app.webhook_lookup_ref` sebelum mengkueri `SimilarityReport`, serta sinkronkan `overall_match_percentage`.
    5. `services/api/src/verikarya_api/infrastructure/corpus_clients.py`: hapus Google Custom Search JSON API (tutup 1 Jan 2027) dan gerbang Semantic Scholar (`CC BY-NC`) di belakang flag eksplisit `VERIKARYA_ALLOW_NONCOMMERCIAL_S2=false`.
- **Deliverable Terverifikasi**: Regresi tes membuktikan `T_eligible` (`scoring_version=2`) identik dengan Turnitin tanpa mengubah laporan `v1`, offset AI mendarat akurat di `raw_text` pasca 5 halaman tabel/front-matter, Originality mengirim `"model-5.0"`, dan webhook TCA berhasil menemukan baris di PostgreSQL `FORCE RLS` (`verikarya_app`).
- **Risiko & Mitigasi**: Perubahan penyebut `T_eligible` dapat mengubah ekspektasi tes lama di `test_similarity_core.py` -> uji kedua versi `scoring_version=1` dan `scoring_version=2` secara eksplisit.
- **Definition of Done**: Seluruh test eksisting + 14 unit test regresi baru PASS; `ruff`, `mypy`, dan `verify_code.cjs` 0 FAIL.

#### WP-1.3: Query Planner Domain-Agnostik & 2-Pass Adaptive Short-Phrase Web Probing (Brave + Exa) (`Kompleksitas: M`)
- **Prasyarat**: WP-1.1, WP-1.2.
- **Files & Interfaces**:
  - Create: `packages/similarity_core/src/similarity_core/language.py` (`lingua-language-detector==2.2.0`), `packages/similarity_core/src/similarity_core/query_planner.py` (`build_pass1_queries`, `build_pass2_neighbor_queries`).
  - Modify: `packages/similarity_core/src/similarity_core/winnowing.py` (hapus hardcoded IT regex `_ACADEMIC_ANCHOR_RE`), `packages/similarity_core/src/similarity_core/zoning.py` (dukungan sitasi naratif `"Menurut Santoso (2024)"` dan heading `"BAB VI DAFTAR PUSTAKA"`), `services/api/src/verikarya_api/infrastructure/corpus_clients.py` (tambah **Exa API** `/search` + `/contents` via `httpx`, plafon adaptif `24–45` kueri frasa pendek 8–10 kata dengan **Redis L1 Query Cache 24h**, porsi 25% kueri `site:.ac.id` / `site:ejournal.*` / `site:neliti.com`, budget retrieval worker 90–140 detik, *circuit breaker* per-host 60s).
  - Produces: `plan_adaptive_queries(raw_text, tokens, zones, max_web_queries) -> QueryPlan`.
- **Deliverable Terverifikasi**: Skripsi lintas disiplin (IT, Hukum, Ekonomi, Pendidikan) menghasilkan distribusi kueri frasa pendek merata dari Bab I hingga Bab V (UU PDP safe), kueri duplikat dalam 24h terlayani dari `redis-cache`, dan kegagalan 1 provider web otomatis *failover* ke provider lainnya.
- **Risiko & Mitigasi**: Lonjakan biaya API web pada unggahan berulang -> terapkan L1 Redis cache 24h (patuh ToS Brave) dan plafon ketat `45` kueri/skripsi.
- **Definition of Done**: Tes unit + integrasi mock HTTP Brave/Exa + uji *circuit breaker* PASS; verifikasi manual terhadap 1 skripsi nyata menunjukkan peningkatan recall signifikan dibanding baseline `1%`.

---

### Fase 2: Korpus Kampus Indonesia OAI-PMH, Indeks GIN `corpus_chunks`, & Hydration Cache Persisten (Estimasi: 2–3 Minggu)

**Sasaran Fase**: Membangun aset korpus lokal Indonesia (*skripsi/tesis EPrints/DSpace/OJS/Neliti/CORE-ID*) berkecepatan tinggi dengan indeks PostgreSQL `GIN bigint[]` dan cache hidrasi 30 hari agar *recall* terus membesar dan biaya per scan terus turun.

#### WP-2.1: Skema `corpus_chunks` (`GIN bigint[]`), `document_zones`, `oai_repositories`, & `hydration_cache` (`Kompleksitas: M`)
- **Prasyarat**: WP-1.1 + pengecekan `pg_extension.extversion >= '0.7.0'` untuk ekstensi C `vector` sebelum membuat kolom `halfvec(1024)`.
- **Files & Interfaces**:
  - Create: `infra/migrations/005_corpus_chunks_gin_pgvector_oai_cache.up.sql`, `infra/migrations/005_corpus_chunks_gin_pgvector_oai_cache.down.sql`.
  - Modify: `services/api/src/verikarya_api/infrastructure/models.py`, `services/api/src/verikarya_api/repositories/corpus_repo.py` (tambahkan `query_chunks_by_winnowing_gin(session, tenant_id, hashes, top_k=60)` menggunakan operator SQL `winnowing_hashes && :hashes` di PostgreSQL dengan fallback terindeks pada SQLite dev).
- **Deliverable Terverifikasi**: Query pre-filter pada `100.000` chunk sintetis di PostgreSQL 17 selesai dalam `< 150 ms` dengan `FORCE RLS` aktif, dan `005.down.sql` menghapus indeks GIN/HNSW terlebih dulu sebelum `DROP TABLE/COLUMN` secara bersih.
- **Risiko & Mitigasi**: Pertumbuhan ukuran tabel `corpus_chunks` -> terapkan *chunking* 250 kata (overlap 50 kata), kolom `license_class`, dan indeks parsial pada `tenant_id IS NOT NULL`.
- **Definition of Done**: Tes isolasi lintas-tenant `FORCE RLS` (`verikarya_app`) + tes performa GIN + tes rollback PASS.

#### WP-2.2: Stage 1B/1C Hydrator v2 (`trafilatura.extract`, `citation_pdf_url`, Cache Ephemeral/OA, SSRF Kampus Terkontrol) (`Kompleksitas: M`)
- **Prasyarat**: WP-2.1.
- **Files & Interfaces**:
  - Modify: `services/api/src/verikarya_api/infrastructure/oa_hydrator.py`, `services/api/src/verikarya_api/core/security.py`, `services/api/src/verikarya_api/core/config.py`.
  - Interfaces: `hydrate_candidates_v2(candidates, db_session, redis_cache, policy) -> list[CorpusCandidate]`:
    - Cek `hydration_cache` (`redis-cache` -> PostgreSQL: TTL `24h` web HTML / `14–30d` OA CC PDF) sebelum jaringan.
    - Unduh eksklusif lewat `_download_html_ssrf_safe()` (`httpx`, `follow_redirects=False`) lalu serahkan byte ke **`trafilatura.extract(html_bytes)`** (dilarang `trafilatura.fetch_url()`) + parser `<meta name="citation_pdf_url">` -> lanjut hidrasi PDF otomatis.
    - Naikkan batas PDF ke `MAX_PDF_BYTES = 8_000_000`, `MAX_HYDRATE_PAGES = 80`, `MAX_HYDRATE_CHARS = 180_000`, `MAX_HYDRATE_CANDIDATES = 64`, `MAX_HYDRATE_SECONDS = 40.0`.
    - Tetap paksakan `follow_redirects=False` + `validate_outbound_url_async` per-hop; port `80` hanya terbuka untuk domain allowlisted di `oai_repositories` saat `VERIKARYA_ALLOW_HTTP_ID_ACADEMIC_REPOS=true` dengan blokir IP privat non-negosiabel.
- **Deliverable Terverifikasi**: Halaman OJS 3 / EPrints yang mengembalikan HTML landing page otomatis menemukan PDF full-text via `citation_pdf_url`, mengekstrak Bab I–V (hingga 80 hal.), menyimpannya ke `hydration_cache`, dan memblokir 100% simulasi redirect SSRF ke `169.254.169.254` / `127.0.0.1`.
- **Definition of Done**: `pytest tests/test_oa_hydrator_v2.py tests/test_security.py -v` PASS 100%.

#### WP-2.3: OAI-PMH 2.0 Harvester Worker Async (`packages/oai_harvester` via `httpx` + `lxml` Anti-XXE) (`Kompleksitas: L`)
- **Prasyarat**: WP-2.1, WP-2.2.
- **Files & Interfaces**:
  - Create: `packages/oai_harvester/src/oai_harvester/{__init__.py, async_client.py, chunker.py, seed_indonesia.py}`, `services/api/src/verikarya_api/workers/oai_tasks.py`, `services/api/src/verikarya_api/routers/admin_oai.py`.
  - Produces: `harvest_oai_repository(repo_id, max_records=500) -> HarvestSummary`.
  - Menggunakan **klien OAI-PMH 2.0 pure async `httpx`** melalui `validate_outbound_url_async` (`follow_redirects=False`) + **`lxml==6.2.1` `XMLParser(resolve_entities=False, no_network=True, load_dtd=False)`** (menghindari SSRF/XXE & sync blocking dari `Sickle`). Daftar awal: Neliti OAI, penemuan repositori Indonesia via CORE API v3 (`location.countryCode:id`), dan daftar repositori OAI-PMH perguruan tinggi Indonesia (`EPrints/DSpace/OJS 3`, `oai_dc`).
- **Deliverable Terverifikasi**: Harvester menyinkronkan metadata & PDF OA dengan *resumption token checkpoint*, polite rate limit (`<= 2 req/s` per host), deduplikasi `SHA-256`, chunking Winnowing + fair-use excerpt `<= 500` char untuk karya non-CC (patuh UU Hak Cipta 28/2014), dan pemulihan otomatis pasca `503`.
- **Risiko & Mitigasi**: Server kampus lambat/XML OAI cacat atau mengandung XXE payload -> parser `lxml` hardened + timeout ketat 10 detik per request + *circuit breaker* per repositori (pause 24 jam setelah 5 kegagalan beruntun).
- **Definition of Done**: Tes integrasi mock OAI-PMH (`Identify`, `ListRecords`, `resumptionToken`, XXE payload rejection, SSRF redirect rejection, checkpoint resume) PASS.

#### WP-2.4: Object Storage S3/MinIO (`boto3 1.44.22`) & Mode B DOCX->PDF di Docker (`Kompleksitas: S`)
- **Prasyarat**: WP-1.1.
- **Files & Interfaces**:
  - Create: `services/api/src/verikarya_api/infrastructure/s3_storage.py` (`ObjectStoragePort`, `S3ObjectStore`).
  - Modify: `services/api/src/verikarya_api/infrastructure/storage.py`, `infra/Dockerfile.api` (tambahkan `libreoffice-writer-nogui` minimal untuk Mode B DOCX->PDF), `infra/docker-compose.yml` (tambah container `minio`).
- **Deliverable Terverifikasi**: API menulis file terenkripsi ke MinIO/S3, worker Taskiq terpisah membacanya secara bersih, `DELETE /v1/submissions/{id}` menghapus objek S3 secara permanen (UU PDP), dan file `.docx` terkonversi ke Mode B Turnitin PDF di Docker.
- **Definition of Done**: `pytest tests/test_storage_s3.py tests/test_turnitin_pdf.py -v` PASS + Docker build sukses.

---

### Fase 3: Bilingual Stemmed Aligner (`L0-L1`), Semantic/Cross-Lingual (`L2-L3`), & Hybrid AI Detector v2 (Estimasi: 3 Minggu)

**Sasaran Fase**: Menangkap parafrase morfologi Bahasa Indonesia & Inggris (`snowballstemmer` `BSD-3-Clause`), parafrase semantik berat & plagiarisme terjemahan Inggris->Indonesia (`BAAI/bge-m3` + `bge-reranker-v2-m3` opt-in), serta menghadirkan deteksi AI Bahasa Indonesia + Inggris ber-FPR rendah (`<= 1,5%`).

#### WP-3.1: Dual-Track Bilingual Stemmed Aligner (`snowballstemmer==3.2.1` `BSD-3-Clause` ID + EN) (`Kompleksitas: M`)
- **Prasyarat**: WP-1.3, WP-2.1.
- **Files & Interfaces**:
  - Create: `packages/similarity_core/src/similarity_core/stemming.py` (`CachedBilingualStemmer` berbasis `snowballstemmer.stemmer('indonesian')` dan `snowballstemmer.stemmer('english')` *thread-local* + LRU cache per token unik — 100% bebas kamus Kateglo `CC-BY-NC-SA 3.0`).
  - Modify: `packages/similarity_core/src/similarity_core/aligner.py` (Pass A1 surface exact `L0`, Pass A2 stemmed seed-and-extend `L1` dengan bridged gap `<= 3` kata, tetap memetakan offset ke karakter asli `raw_text`).
  - Produces: `align_document_bilingual(...) -> list[RawMatchSpan]`.
- **Deliverable Terverifikasi**: Paragraf Indonesia yang diubah imbuhannya (`menggunakan -> digunakan`, `pengembangan -> dikembangkan`, `penelitian -> meneliti`) tertangkap sebagai `L1_NEAR_VERBATIM` dengan latensi stemming `< 35 ms` untuk naskah 25.000 kata.
- **Risiko & Mitigasi**: Over-stemming kata pendek menimbulkan *false positive* -> kecualikan kata `< 4` huruf dan stopword dari seeding, serta paksakan panjang kecocokan minimum `>= 5` kata konten.
- **Definition of Done**: Unit test morfologi Indonesia + Inggris, uji *thread-safety*, & benchmark kecepatan PASS.

#### WP-3.2: Opt-In Semantic Paraphrase & Cross-Lingual Engine (`packages/semantic_engine` — `BAAI/bge-m3` + `bge-reranker-v2-m3`) (`Kompleksitas: L`)
- **Prasyarat**: WP-2.1, WP-3.1.
- **Files & Interfaces**:
  - Create: `packages/semantic_engine/src/semantic_engine/{__init__.py, embedder.py, reranker.py, matcher.py}`, `services/api/src/verikarya_api/workers/ml_tasks.py` (`queue_gpu_ml` terisolasi dari `Dockerfile.api`).
  - Modify: `services/api/src/verikarya_api/services/scan_service.py` (dispatch blok belum tertutup L0/L1 ke `queue_gpu_ml` bila `VERIKARYA_ENABLE_SEMANTIC_L2_L3=true`), `packages/oai_harvester/src/oai_harvester/chunker.py` (backfill `embedding halfvec(1024)`).
  - Produces: `find_semantic_cross_lingual_spans(doc_blocks, candidate_chunks, threshold=0.74) -> list[RawMatchSpan]`.
- **Deliverable Terverifikasi**: Paragraf Bahasa Inggris dari OpenAlex yang diterjemahkan ke Bahasa Indonesia terdeteksi sebagai `L3_CROSS_LINGUAL` lengkap dengan cuplikan sumber Inggris asli; dua teks teknis berbeda topik dengan istilah umum yang sama ditolak cross-encoder (`score < 0,74`).
- **Risiko & Mitigasi**: Ketiadaan GPU di server murah -> dipisahkan ke container/worker opt-in (`Dockerfile.ml`) dengan degradasi halus ke L0-L1+RapidFuzz pada mode CPU-only.
- **Definition of Done**: Benchmark 100 pasangan parafrase & terjemahan EN↔ID mencapai `Recall@10 >= 0,80` dan `F1 >= 0,74`.

#### WP-3.3: Language-Aware Hybrid AI Detector v2 & Kalibrasi FPR Pra-2022 (`Kompleksitas: L`)
- **Prasyarat**: WP-1.2, WP-1.3.
- **Files & Interfaces**:
  - Create: `packages/ai_detector/src/ai_detector/router.py` (routing per bahasa `id/mixed` vs `en`), `packages/ai_detector/src/ai_detector/neural_local.py` (CPU-friendly **ProseGuard `mmBERT-base` INT8 ONNX `MIT`** + opt-in GPU **Binoculars `BSD-3-Clause`** dengan `Qwen/Qwen2.5-1.5B` + `Qwen/Qwen2.5-1.5B-Instruct` `Apache-2.0`; hindari `Qwen2.5-3B/72B`).
  - Modify: `packages/ai_detector/src/ai_detector/analyzer.py` (perbaiki bias panjang kata Indonesia pada fallback darurat `verikarya-stylometric-v2` + tandai eksplisit `"Heuristik Non-Neural"`), `packages/turnitin_pdf/src/turnitin_pdf/ai_report_generator.py` (tampilkan metode/provider & status bahasa jujur).
- **Deliverable Terverifikasi**: Naskah `id` tidak pernah dikirim ke Pangram/Copyleaks AI; naskah `id` terkalibrasi melalui GPTZero `4.2m` atau Binoculars `Qwen2.5-1.5B` dengan **`FPR <= 1,5%`** pada 500 skripsi Indonesia pra-2022; naskah `en` terkalibrasi melalui Pangram `4.1` atau ProseGuard `mmBERT-base` INT8 ONNX.
- **Risiko & Mitigasi**: Risiko salah klasifikasi kalimat campuran (Abstrak Inggris + Bab I Indonesia) -> segmentasi bahasa **per paragraf** via `lingua` dan agregasi skor berbobot jumlah kata per bahasa.
- **Definition of Done**: `pytest tests/test_ai_detector_v2.py` + suite kalibrasi FPR pra-2022 PASS (`FPR <= 1,5%`).

---

### Fase 4: Commercial Pluggable Connectors, Hardened TCA v1, UI AI Canvas, & Modul Opsional B2C Mulfu-Parity (Estimasi: 2–3 Minggu)

**Sasaran Fase**: Menghadirkan konektor resmi pure-async **Copyleaks v3**, **DrillBit v1**, dan **Hardened TCA v1**; menyempurnakan UI Studio (AI Highlights toggle eksklusif tanpa violet, Engine Selector, Preset Filter); serta menyediakan modul B2C Mulfu-Parity (Batch per-file <= 50 MB + Midtrans QRIS + Token 30 hari) di belakang *feature flag*.

#### WP-4.1: `SimilarityProviderPort` + Konektor Pure Async `httpx` Copyleaks v3 & DrillBit v1 (`Kompleksitas: L`)
- **Prasyarat**: WP-1.1, WP-2.4.
- **Files & Interfaces**:
  - Create: `packages/external_plagiarism/src/external_plagiarism/{__init__.py, port.py, copyleaks_v3.py, drillbit_v1.py}` (**pure async `httpx==0.29.0`**, nol SDK sinkron `requests`), `services/api/src/verikarya_api/core/crypto.py` (AES-256-GCM envelope encryption dengan `cryptography==51.0.1`).
  - Modify: `services/api/src/verikarya_api/routers/webhooks.py` (endpoint scoped-RLS `POST /v1/webhooks/copyleaks/{tenant_slug}/{status}/{scan_id}` & `PUT /v1/webhooks/drillbit/{tenant_slug}`), `services/api/src/verikarya_api/routers/admin_oai.py` (endpoint `POST /v1/admin/providers/{provider_code}`).
- **Deliverable Terverifikasi**: Submit file ke Copyleaks v3 dalam mode `sandbox=true` + `indexing.exclude=true` (`NO_REPOSITORY`), terima webhook terverifikasi token per-tenant pada PostgreSQL `FORCE RLS`, petakan hasil ke `matched_spans`, dan render menjadi 1:1 Turnitin PDF yang sama persis; alur callback `PUT` DrillBit teruji end-to-end dengan proteksi SSRF unduh PDF.
- **Risiko & Mitigasi**: Webhook eksternal gagal/terlambat >20 menit -> cron sweeper Taskiq menandai `FAILED_TIMEOUT`, mengirim SSE `error`, dan memicu auto-refund token (jika B2C aktif).
- **Definition of Done**: Tes kontrak sandbox/mock Copyleaks v3, DrillBit v1, enkripsi KMS, RLS lookup, & anti-replay webhook PASS.

#### WP-4.2: Hardened Institutional Turnitin Core API (`TCA v1`) End-to-End (`Kompleksitas: M`)
- **Prasyarat**: WP-1.2, WP-4.1 (`core/crypto.py`).
- **Files & Interfaces**:
  - Modify: `services/api/src/verikarya_api/services/tca_sync_service.py` (baca kunci & webhook secret terenkripsi per-tenant dari `tenant_provider_configs`, tangani `HTTP 451` EULA dengan respons terstruktur `eula_url` + `eula_version`, tambahkan endpoint `POST /v1/reports/{id}/tca/accept-eula`), `apps/web/src/lib/api-client.ts`, `apps/web/src/components/inspector/ProviderSyncPanel.tsx`.
- **Deliverable Terverifikasi**: Tenant kampus berlisensi TCA dapat menyimpan kredensial terenkripsi sendiri, menyetujui EULA Turnitin dari modal UI, meluncurkan Turnitin Cloud Viewer, dan mengunduh PDF resmi Turnitin dengan polling otomatis tanpa error.
- **Definition of Done**: `pytest tests/test_citation_and_tca.py` (diperluas dengan tes KMS per-tenant, EULA 451, `FORCE RLS` webhook lookup, dan polling PDF) PASS.

#### WP-4.3: Upgrade UI Studio (`ProofingCanvas` AI Mode Toggle Eksklusif, Pre-Scan Filter Presets, Engine Selector, & Konsol OAI) (`Kompleksitas: M`)
- **Prasyarat**: WP-1.2, WP-3.3, WP-4.1.
- **Files & Interfaces**:
  - Create: `apps/web/src/components/inspector/InspectorAiTab.tsx`, `apps/web/src/app/admin/corpus/page.tsx`.
  - Modify: `apps/web/src/components/ProofingCanvas.tsx` (**toggle mode eksklusif** `Similarity View` vs `AI Writing View` — nol `<mark>` bersarang! Sorotan biru `AI_GENERATED` & teal/amber `AI_PARAPHRASED`, **nol ungu/violet** sesuai `DESIGN.md` v2.0, binary search `O(log S + k)`), `apps/web/src/components/UploadPolicyDesk.tsx` (batch `<= 10` file dikirim per-file async `<= 50 MB` agar aman terhadap batas proxy `100mb` `next.config.ts`, pemilih Engine Mode, preset filter awal), `apps/web/src/lib/schemas.ts`, `apps/web/src/lib/types.ts`.
- **Deliverable Terverifikasi**: Pengguna dapat beralih mulus antara sorotan Similarity dan AI Writing pada kanvas yang sama tanpa clipping cursor, mempertahankan 100% token `DESIGN.md` v2.0 (WCAG 2.2 AA/AAA, nol `'unsafe-eval'`, nol regresi keyboard shortcut `J/K/E`).
- **Definition of Done**: `npm test`, `npm run typecheck`, `npm run build` di `apps/web` PASS dengan 0 error/warning kritis.

#### WP-4.4: Modul Opsional B2C Self-Serve Mulfu-Parity (`Midtrans Dynamic QRIS` + Universal Token Ledger) (`Kompleksitas: L`)
- **Prasyarat**: WP-1.1, WP-4.3. *(Diaktifkan hanya bila `VERIKARYA_ENABLE_SELF_SERVE_BILLING=true`)*.
- **Files & Interfaces**:
  - Create: `infra/migrations/006_optional_b2c_billing_ledger.{up,down}.sql`, `services/api/src/verikarya_api/routers/billing.py`, `services/api/src/verikarya_api/services/billing_service.py`, `apps/web/src/app/check/page.tsx`, `apps/web/src/app/orders/[id]/page.tsx`.
  - Modify: `services/api/src/verikarya_api/routers/webhooks.py` (tambah `POST /v1/webhooks/midtrans` dengan verifikasi `SHA-512` *constant-time*), `services/api/src/verikarya_api/workers/scan_tasks.py` (auto-refund token idempoten pada `FAILED_INTERNAL`/`FAILED_TIMEOUT`).
- **Deliverable Terverifikasi**: Alur lengkap `Upload <=10 file -> Pilih Preset -> Dynamic QRIS -> Webhook SHA-512 -> Token Credit 30 hari -> Auto-Start Scan -> Auto-Refund bila Gagal` berjalan atomik, tahan duplicate/out-of-order webhook, dan nol celah *race condition* saldo negatif (`CHECK balance >= 0` + `SELECT FOR UPDATE`).
- **Definition of Done**: Tes konkurensi debit ganda, duplicate webhook, tampered signature (`401`), dan auto-refund PASS 100%.

---

### Fase 5: Harness Benchmark Akurasi, Audit Keamanan, Observabilitas, & Kesiapan Rilis (Estimasi: 2 Minggu)

**Sasaran Fase**: Membuktikan secara empiris bahwa seluruh target KPI & Guardrail di Pilar 1 tercapai sebelum rilis produksi.

#### WP-5.1: Harness Evaluasi Akurasi Otomatis (`PAN-PC-11`, 50 Skripsi Indonesia, & 500 Skripsi Pra-2022) (`Kompleksitas: M`)
- **Prasyarat**: Fase 1–3 selesai.
- **Files**: Create `services/api/tests/benchmarks/{test_pan_pc11.py, test_skripsi_id_calibration.py, test_ai_fpr_pre2022.py}` dan laporan keluaran `docs/BENCHMARK_VERIFICATION_REPORT.md`.
- **Deliverable Terverifikasi**: Bukti terukur `plagdet >= 0,85`, precision `>= 0,95`, bilingual `Recall@10 >= 0,80`, korelasi Pearson $r \ge 0,85$ pada sumber terbuka skripsi Indonesia, dan AI Bahasa Indonesia `FPR <= 1,5%`.
- **Definition of Done**: Seluruh benchmark melewati ambang target tanpa pengecualian manual.

#### WP-5.2: Observabilitas (`OpenTelemetry` + `Prometheus`), Load Testing, & Chaos Verification (`Kompleksitas: M`)
- **Prasyarat**: WP-1.1, WP-2.1, WP-4.1.
- **Files**: Create `services/api/src/verikarya_api/core/telemetry.py`, `infra/observability/prometheus-alerts.yml`, `scripts/load_test_k6.js`.
- **Deliverable Terverifikasi**: Uji beban 50 unggahan paralel (termasuk skripsi 100+ halaman) memenuhi p95 `< 180s`, `PATCH /filters` `< 250ms`, *circuit breaker* teruji saat Brave/OpenAlex disimulasikan `429/503`, dan alert kuota API aktif di `80%`.
- **Definition of Done**: Laporan load/chaos test PASS; nol memory leak pada worker Taskiq setelah 200 job beruntun.

#### WP-5.3: Audit Keamanan Adversarial, Sinkronisasi OpenSpec, & Runbook Rilis (`Kompleksitas: S`)
- **Prasyarat**: WP-4.1..4.4, WP-5.2.
- **Files**: Create OpenSpec specs baru di `openspec/specs/{ai-detection, web-and-indonesian-corpus, semantic-paraphrase, self-serve-billing}/spec.md`, perbarui `infra/migrations/` verification script & runbook rollback.
- **Deliverable Terverifikasi**: Tes penetrasi otomatis lolos 100% (SSRF redirect, cross-tenant RLS `verikarya_app`, JWT revocation lintas-replica, webhook replay/forgery, zip-bomb, homoglyph evasion, UU PDP permanent erasure); `openspec validate --specs --strict` PASS; `verify_claims.cjs --check-registry --fail-on-risk` = `0 CVE / 0 AGPL`.
- **Definition of Done**: Seluruh Quality Gate di Pilar 6 berstatus hijau `PASS`.

## Kriteria Re-Planning & Pivot (*Replan Triggers*)

Rencana implementasi wajib dievaluasi ulang (*replan / pivot*) secara eksplisit bila salah satu kondisi ambang berikut terjadi saat eksekusi:
1. **Biaya Web Search Melebihi Plafon Ekonomi**: Jika setelah Fase 2 rata-rata biaya Brave+Exa per skripsi 10.000 kata tetap `> USD 0,20` (melampaui margin Rp 5.000/cek), lakukan *pivot* dengan menurunkan kuota kueri web live menjadi `15–20` kueri adaptif dan mempercepat panen OAI-PMH kampus lokal serta mengarahkan tier tinggi ke paket `Pro` (Copyleaks/DrillBit).
2. **Skala `corpus_chunks` Menembus 15 Juta Baris**: Jika latensi `pgvector HNSW` atau pemakaian RAM Postgres melewati 75% batas host, aktifkan cutover `VectorIndexPort` ke **`qdrant-client==1.20.0`** terpisah tanpa menyentuh lapisan API/domain.
3. **FPR AI Bahasa Indonesia `> 1,5%` pada Kalibrasi Pra-2022**: Jika *self-hosted* `Binoculars (Qwen2.5-1.5B)` tidak mampu mencapai `FPR <= 1,5%` pada 500 skripsi pra-2022, tunda aktivasi neural lokal untuk Bahasa Indonesia dan jadikan **GPTZero `4.2m`** (add-on terpisah ala Manuru.id) sebagai satu-satunya mesin produksi untuk `id` hingga model fine-tuned internal lolos gate G5.

---

## Pilar 6: Strategi Verifikasi, Quality Gate, & Keterlacakan Sistem

### 6.1 Gerbang Verifikasi Berlapis (*Quality Gates*) di Akhir Setiap Fase

Setiap Pull Request / penyelesaian fase wajib mengeksekusi dan meluluskan seluruh perintah gerbang berikut (disesuaikan untuk Windows PowerShell `5.1` lokal & Linux CI):

| Lapisan Gate | Cakupan Pengujian | Perintah Eksekusi Konkret (PowerShell 5.1 / CI) | Kriteria Lulus (*Pass Gate*) |
| :--- | :--- | :--- | :--- |
| **G1 — Static Lint, Type & Supply-Chain** | Ruff, Mypy, TypeScript `7.0.2`, `verify_code.cjs`, & OSV.dev 0-CVE/0-AGPL | `.\.venv\Scripts\ruff.exe check src tests ..\..\packages`; `.\.venv\Scripts\mypy.exe --config-file pyproject.toml src ..\..\packages`; `npm run typecheck`; `node "...\verify_code.cjs" <target>`; `node "...\verify_claims.cjs" --check-registry --fail-on-risk ...` | `0` error lint/type, `0` CVE, `0` paket AGPL-3.0 / CC BY-NC-SA di backend komersial |
| **G2 — Unit & Domain Invariants** | `T_eligible` (`scoring_version=2`) Interval-Union, `snowballstemmer` ID+EN, `raw_text` AI offset, `O(N)` forensics, 1:1 PDF Mode A/B | `.\.venv\Scripts\pytest.exe tests/test_similarity_core.py tests/test_ai_detector.py tests/test_turnitin_pdf.py tests/test_citation_and_tca.py -v`; `npm test` | `100%` PASS, cakupan logika inti `>= 85%` |
| **G3 — Integration, DB Migrations & RLS** | Migration `004–006` up + down + up, PostgreSQL `FORCE RLS` via `verikarya_app` + scoped webhook GUC, Taskiq worker + `redis-queue` Pub/Sub SSE, MinIO S3 | `.\.venv\Scripts\pytest.exe tests/test_migrations_and_perf.py tests/test_api_e2e.py tests/test_job_queue_taskiq.py -v` | Rollback bersih, `0` kebocoran lintas tenant, `0` simpanan pada `NO_REPOSITORY` |
| **G4 — Adversarial Security Gate** | SSRF per-hop redirect (`169.254.169.254`, IPv6-mapped), webhook HMAC/SHA-512 forgery & replay, zip-bomb, RBAC `403`, UU PDP delete, CSP build | `.\.venv\Scripts\pytest.exe tests/test_security.py tests/test_audit_regressions.py -v`; `npm run build` | `100%` serangan diblokir fail-closed, `0` `'unsafe-eval'` pada output build |
| **G5 — Accuracy & Calibration Gate** | `PAN-PC-11`, 50 Skripsi Indonesia (korelasi vs Turnitin/Copyleaks), 500 Skripsi ID Pra-2022 (AI FPR), EN↔ID cross-lingual | `.\.venv\Scripts\pytest.exe tests/benchmarks/ -v` | `plagdet >= 0,85`, Precision `>= 0,95`, $r \ge 0,85$, AI ID `FPR <= 1,5%`, L2/L3 `Recall@10 >= 0,80` |
| **G6 — Performance, Chaos & OpenSpec Gate** | Load test 50 unggahan paralel, `PATCH /filters` p95, simulasi `429` circuit breaker, validasi kontrak OpenSpec | `k6 run scripts/load_test_k6.js`; `openspec validate --specs --strict` | `p95 < 180s` (120p), filter `< 250ms`, completion `>= 99,2%`, OpenSpec `0` violation |

### 6.2 Matriks Keterlacakan End-to-End (*Traceability Matrix*)

Memastikan **100% keterkaitan konsisten** tanpa celah antara Kebutuhan, PRD Flow, Komponen Arsitektur, Skema Data, ADR Tech Stack, Paket Kerja, dan Quality Gate:

| ID Kebutuhan / Masalah | PRD Flow | Komponen Arsitektur | Tabel / Model Data | ADR Tech Stack | Paket Kerja | Quality Gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **REQ-01**: Antrean durable 2–4 menit (`noeviction` AOF), SSE lintas-replica, rescan asinkron | F1, F2 | `Taskiq Workers` + `redis-queue` PubSub + `job_queue.py` | `scan_jobs` (`004`) | ADR-002 | WP-1.1, WP-2.4 | G1, G3, G6 |
| **REQ-02**: Perbaikan *recall* Web & Akademik domain-agnostik (Brave/Exa, hapus Google CSE & S2 NC) | F2 | `query_planner.py` + `corpus_clients.py` + `redis-cache` L1 24h | `hydration_cache` (`005`) | ADR-004 | WP-1.2, WP-1.3 | G2, G5, G6 |
| **REQ-03**: Indeks Repositori Kampus Indonesia (Async `httpx` OAI-PMH anti-XXE, UU Hak Cipta compliant) & `GIN bigint[]` | F2, F6 | `packages/oai_harvester` + `corpus_repo.py` (`&&` GIN) | `corpus_chunks`, `oai_repositories` (`005`) | ADR-003, ADR-004 | WP-2.1, WP-2.3 | G3, G4, G5 |
| **REQ-04**: Hidrasi full-text PDF/HTML 80 hal. (`trafilatura.extract`) + `citation_pdf_url` + SSRF fail-closed | F2, F6 | `oa_hydrator.py` + `security.py` | `hydration_cache` (`005`) | ADR-005 | WP-2.2 | G2, G4, G6 |
| **REQ-05**: Penyelarasan bilingual `L0–L1` stemmed (`snowballstemmer` BSD-3-Clause ID+EN) & `T_eligible` `scoring_version=2` | F2, F5 | `stemming.py` + `aligner.py` + `interval_union.py` | `document_zones`, `matched_spans`, `similarity_reports.scoring_version` | ADR-006 | WP-1.2, WP-3.1 | G2, G5 |
| **REQ-06**: Opt-In deteksi parafrase semantik & terjemahan EN↔ID (`L2–L3`, `pgvector` C ext `>= 0.7.0`) | F2 | `packages/semantic_engine` (`queue_gpu_ml`) | `corpus_chunks.embedding` (`halfvec(1024)`) | ADR-003, ADR-006 | WP-3.2 | G5, G6 |
| **REQ-07**: Deteksi AI Bahasa Indonesia + Inggris FPR `<= 1,5%`, routing bahasa, & perbaikan offset `raw_text` | F3, F5 | `ai_detector/{router, providers, neural_local}.py` | `similarity_reports.ai_*` (`003`) | ADR-007 | WP-1.2, WP-3.3 | G2, G5 |
| **REQ-08**: Konektor komersial pure-async `httpx` (Copyleaks v3 `no-index` & DrillBit v1) + KMS per-tenant + RLS webhook | F1, F4 | `packages/external_plagiarism` + `core/crypto.py` + `webhooks.py` | `tenant_provider_configs`, `scan_jobs` (`004`) | ADR-001, ADR-009 | WP-4.1 | G3, G4 |
| **REQ-09**: Hardened Official Turnitin Core API (`TCA v1`) — EULA 451 UI, polling PDF, RLS webhook sync | F4 | `tca_adapter` + `tca_sync_service.py` + `ProviderSyncPanel.tsx` | `tenant_provider_configs`, `similarity_reports.tca_*` | ADR-001, ADR-009 | WP-1.2, WP-4.2 | G2, G3, G4 |
| **REQ-10**: Studio interaktif AI Mode Toggle Eksklusif (nol violet), preset filter pra-pindai, 1:1 Turnitin PDF Mode B | F1, F5 | `ProofingCanvas.tsx` + `UploadPolicyDesk.tsx` + `turnitin_pdf` | `similarity_reports`, `document_zones` | ADR-005, ADR-008 | WP-2.4, WP-4.3 | G1, G2, G4 |
| **REQ-11**: Modul Opsional B2C Mulfu-Parity (Batch <=10 file per-file <=50MB, Midtrans QRIS `SHA-512`, Token 30d, Auto-Refund) | F1, F7 | `routers/billing.py` + `webhooks.py` + `/check` & `/orders/[id]` | `credit_wallets`, `payment_orders`, `credit_ledger` (`006`) | ADR-008, ADR-009 | WP-4.4 | G3, G4 |
| **REQ-12**: Multi-tenant `FORCE RLS`, UU PDP Pasal 8 Permanent Erasure, 0-AGPL, 0-NC, 0-CVE, OpenSpec Strict | F1–F7 | `database.py` + `s3_storage.py` + `security.py` + `openspec/` | Seluruh tabel ber-`FORCE RLS` + S3/MinIO | ADR-003, ADR-009 | WP-1.1, WP-2.4, WP-5.3 | G1, G3, G4, G6 |
