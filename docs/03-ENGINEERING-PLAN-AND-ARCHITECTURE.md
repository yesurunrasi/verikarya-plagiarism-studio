# Rencana Implementasi Teknikal & Arsitektur Sistem (Engineering Plan): VeriKarya

- **Versi Rencana**: `v2.0.0` (Auditable Production Engineering Blueprint — Fullstack Implemented)
- **Tanggal**: 9 Desember 2026
- **Workspace Target**: `.`
- **Referensi Terkait**: [01-RESEARCH-PRD-AND-GITHUB-ECOSYSTEM.md](../docs/01-RESEARCH-PRD-AND-GITHUB-ECOSYSTEM.md), [02-PRD-TURNITIN-SIMILARITY-PLATFORM.md](../docs/02-PRD-TURNITIN-SIMILARITY-PLATFORM.md), [architecture-decision-matrix.json](../docs/architecture-decision-matrix.json)

---

## 1. Alasan Arsitektur (*Rationale*) & Evaluasi Alternatif (*Adversarial Trade-Offs*)

### 1.1 Matriks Keputusan P0 Terverifikasi
Sebelum memilih tumpukan teknologi (*tech stack*) dan arsitektur layanan, empat opsi arsitektur dievaluasi secara kuantitatif melalui `plan_auditor.cjs --score-matrix` pada [architecture-decision-matrix.json](../docs/architecture-decision-matrix.json) menggunakan bobot P0 (`Safety 30%`, `Correctness 25%`, `Compatibility 15%`, `Lightweight 12%`, `Reversibility 10%`, `ProvenBenefit 8%`) [Terverifikasi: plan_auditor.cjs 2026-12-08]:

| Peringkat | Alternatif Arsitektur | Skor P0 | Status | Analisis Trade-Off & Bukti Disconfirming |
| :---: | :--- | :---: | :--- | :--- |
| **#1 (Dipilih)** | **Hybrid Self-Hosted L0–L3 Engine + Pluggable Official TCA Adapter** | **90,2** | **MENANG** (stabil pada uji geser bobot `±20%`, 0 flips) | Memberikan kendali penuh atas data/privasi (`UU PDP`), bebas *vendor lock-in*, mencakup salinan verbatim (L0/L1), parafrase & lintas bahasa ID-EN (L2/L3), serta tetap membuka jalur integrasi resmi Turnitin (`TCA v1`) bagi kampus berlisensi. |
| #2 (Ditolak sebagai target akhir, dipakai sebagai Fase 1 MVP) | **Lexical-Only Winnowing Engine (`NoplagLabs`-style L0/L1)** | 80,4 | Runner-Up (`-9,8` poin) | Sangat ringan dan presisi tinggi (`>= 0,95`) pada teks verbatim, tetapi bukti benchmark `PAN-PC-11` menunjukkan *recall* mendekati `0` pada parafrase berat dan terjemahan lintas bahasa [Terverifikasi: github.com/NoplagLabs/noplag-engine]. Ideal sebagai **Fase 1 MVP**, lalu ditingkatkan ke L2/L3 di Fase 3. |
| #3 (Ditolak sebagai inti) | **Pure Official Turnitin Core API (`TCA v1`) Wrapper** | 78,3 | Ditolak untuk Core | Membutuhkan kontrak institusional mahal Turnitin, tidak memiliki korpus mandiri, dan Turnitin Help Center (Okt 2026) mengonfirmasi keterbatasan akses API tertentu (misalnya skor AI Writing tidak tersedia lewat TCA REST API) [Terverifikasi: helpcenter.turnitin.com]. |
| #4 (**VETO**) | **Unofficial Turnitin Account Scraper / Proxy Bot** | **-1 (VETO)** | **DITOLAK (`Safety = 0`)** | Melanggar ToS Turnitin, rentan blokir akun/CAPTCHA, tanpa SLA, dan berisiko membocorkan naskah belum terbit ke repositori asing (kontaminasi *self-plagiarism*). |

### 1.2 Audit Lisensi Supply-Chain (Anti-Copyleft Trap)
Audit langsung terhadap registri `PyPI` dan `npm` pada `2026-12-08` menemukan dua jebakan lisensi **GNU AGPL-3.0** yang wajib dihindari pada backend SaaS komersial [Terverifikasi: supply_chain_intel.cjs 2026-12-08]:
- **`pymupdf@2.2`** berlisensi ganda *GNU AGPL-3.0 / Artifex Commercial License*. **Keputusan**: Diganti penuh dengan **`pypdfium2@5.15.2`** (`BSD-3-Clause / Apache-2.0`) + **`docling@2.157.0`** (`MIT`) + **`pypdf@7.3.1`** (`BSD-3-Clause`) + **`pdfplumber@0.11.11`** (`MIT`).
- **`aegis-integrity@3.5.2`** berlisensi *GNU AGPL-3.0-or-later*. **Keputusan**: Diisolasi murni sebagai perkakas QA/benchmark lokal di workstation developer, **tidak pernah di-import** ke repositori backend SaaS; fondasi kode mengikuti pola **`NoplagLabs/noplag-engine`** (`Apache-2.0`) dan **`wp-a/nature-academic-search`** (`MIT`).

---

## 2. Tumpukan Teknologi Terverifikasi (*Pinned Production Tech Stack*)

Seluruh paket di bawah ini telah diverifikasi langsung pada registri primer (`npm`, `PyPI`, GitHub Releases) dan **Google OSV.dev** pada `2026-12-08` dengan **0 kerentanan diketahui** (`vulnCount: 0`, `hallucinatedCount: 0`) [Terverifikasi: supply_chain_intel.cjs 2026-12-08]:

| Lapisan | Teknologi & Versi Terkunci (*Pinned*) | Lisensi | Alasan Pemilihan |
| :--- | :--- | :--- | :--- |
| **Frontend Web & Viewer** | `next@16.5.1`, `react@19.3.1`, `tailwindcss@4.3.5`, `pdfjs-dist@6.5.438`, `@tanstack/react-query@5.108.7`, `zustand@5.1.0`, `zod@4.6.7`, TypeScript `7.0.2` (`module: "ESNext"`, `moduleResolution: "Bundler"`, tanpa `"baseUrl"`) | MIT / Apache-2.0 | `PDF.js` memungkinkan *overlay* sorotan kotak batas (*bounding-box highlight*) di atas halaman PDF asli dengan virtualisasi halaman untuk skripsi ratusan halaman. |
| **API Gateway & Orchestrator** | Python `3.12+`, `fastapi@0.165.2`, `uvicorn@0.56.0`, `pydantic@2.14.4`, `httpx@0.29.0` | MIT / BSD-3-Clause | Ekosistem NLP/ML Python paling matang, validasi skema ketat Pydantic v2, dukungan SSE natif untuk progres pemindaian real-time. |
| **Async Worker Queue & Cache** | `celery@5.7.0` (atau `arq@0.28.0` untuk worker ringan asyncio), `redis@8.2.0` *(versi stabil; hindari prerelease `8.2.1b2`)* | BSD-3-Clause / MIT | Pemisahan antrean (*queue routing*): `queue_fast_ingest`, `queue_lexical_web`, `queue_gpu_semantic`, `queue_oai_harvest` agar pekerjaan berat tidak memblokir API. |
| **Database, Fingerprints & Vector** | **PostgreSQL 17**, `SQLAlchemy@2.1.10`, `alembic@1.20.1`, `psycopg@3.3.10`, **`pgvector@0.5.1`** (`HNSW` `halfvec`), **GIN `bigint[]`**; skalabilitas lanjut -> **`qdrant-client@1.20.0`** | PostgreSQL / MIT / LGPL-3.0 / Apache-2.0 | Menyederhanakan operasi MVP (satu klaster Postgres untuk relasional, Row-Level Security multi-tenant, Winnowing `bigint[]` GIN index, dan `pgvector` HNSW hingga `~15–20M` chunks) sebelum *sharding* ke Qdrant/OpenSearch. |
| **Object Storage** | **S3-Compatible** (MinIO self-hosted / AWS S3 / Cloudflare R2) dengan enkripsi `AES-256-GCM` | Apache-2.0 / Managed | Penyimpanan aman dokumen asli, hasil PDF tersorot, dan bukti JSON arsip. |
| **Document Parsing & Zoning** | `docling@2.157.0` (MIT), `pypdfium2@5.15.2` (BSD/Apache-2.0), `pypdf@7.3.1` (BSD-3-Clause), `python-docx@1.2.0` (MIT), **`grobidOrg/grobid@0.9.1`** (Apache-2.0 Docker) | MIT / BSD / Apache-2.0 | Ekstraksi teks multi-kolom presisi tinggi, koordinat kotak batas PDF tanpa AGPL, dan pemisahan struktural TEI-XML (`Abstract`, `Body`, `Citations`, `Bibliography`). |
| **Lexical & Alignment Core** | `copydetect@0.5.0` (MIT), `datasketch@2.0.0` (MIT), `RapidFuzz@3.14.7` (MIT), `pysbd@0.3.4` (MIT), `PySastrawi@1.2.1` (MIT), `lingua-language-detector@2.2.0` (Apache-2.0) | MIT / Apache-2.0 | Fingerprinting Winnowing, MinHash LSH, penyelarasan karakter lokal berkecepatan C++, segmentasi kalimat, deteksi bahasa per paragraf ID/EN, dan stemming Bahasa Indonesia. |
| **Semantic & Cross-Lingual (L2/L3)** | `FlagEmbedding@1.4.2`, `sentence-transformers@6.3.0` dengan model **`BAAI/bge-m3`** + **`BAAI/bge-reranker-v2-m3`** | MIT / Apache-2.0 | Terbukti SOTA pada **PAN 2026 CLEF** untuk deteksi parafrase generatif & lintas bahasa 100+ bahasa termasuk Indonesia–Inggris [Terverifikasi: ceur-ws.org/Vol-4283/paper394.pdf]. |
| **Web & OAI-PMH Ingestion** | `trafilatura@2.4.0` (Apache-2.0), `Sickle@0.7.0` (BSD), Brave Search API / Serper / Tavily | Apache-2.0 / BSD | Ekstraksi teks utama halaman web bersih + panen repositori kampus EPrints/DSpace/OJS 3 Indonesia. |

---

## 3. Arsitektur Sistem & Aliran Data

### 3.1 Diagram Kontainer Sistem

```mermaid
flowchart TB
    subgraph ClientLayer["Lapisan Klien & Integrasi Eksternal"]
        WEB["Next.js 16.5.1 Web App + PDF.js 6.5.438 Viewer"]
        LMS["OJS 3 / Moodle LTI 1.3 Webhooks"]
    end

    subgraph APILayer["Lapisan API & Keamanan"]
        GW["FastAPI 0.165.2 Gateway (RBAC, Rate Limit, SSE)"]
        TCA["Pluggable Adapter: Official Turnitin Core API (TCA v1)"]
    end

    subgraph AsyncWorkers["Klaster Worker Asinkron (Redis 8.2.0 + Celery 5.7.0)"]
        W0["Stage 0 Worker: Anti-Evasion Forensics + Docling/pypdfium2 + GROBID 0.9.1"]
        W1["Stage 1 Worker: Winnowing + MinHash LSH + BM25 + Live Web Fetcher (SSRF Guard)"]
        W2["Stage 2 GPU Worker: BAAI/bge-m3 + RRF + bge-reranker-v2-m3"]
        W3["Stage 3 Worker: Seed-and-Extend Alignment + Interval-Union + Citation Audit"]
        WOAI["Scheduled Harvester: OpenAlex S3 + Crossref + OAI-PMH (Sickle 0.7.0)"]
    end

    subgraph DataLayer["Lapisan Penyimpanan & Indeks"]
        PG["PostgreSQL 17 (RLS Multi-Tenant + bigint[] GIN + pgvector 0.5.1 HNSW)"]
        S3["S3 / MinIO Encrypted Object Storage (AES-256)"]
        CACHE["Redis 8.2.0 (URL Content Cache 14d + Job State)"]
    end

    WEB --> GW
    LMS --> GW
    GW --> PG
    GW --> S3
    GW --> CACHE
    GW -. "Opsional (Tenant Berlisensi)" .-> TCA
    GW --> W0
    W0 --> W1
    W1 --> W2
    W2 --> W3
    W3 --> PG
    W3 --> S3
    W1 --> CACHE
    WOAI --> PG
```

---

## 4. Desain Skema Basis Data (PostgreSQL 17 + GIN + `pgvector` + RLS)

Seluruh isolasi multi-tenant ditegakkan langsung di lapisan database via PostgreSQL Row-Level Security (RLS) guna menjamin naskah `INSTITUTION_ONLY` milik satu universitas tidak pernah terekspos ke universitas lain [Terverifikasi: supabase-postgres-best-practices].

```sql
-- Ekstensi wajib
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Tenant & Kebijakan Institusi
CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    default_similarity_threshold NUMERIC(5,2) NOT NULL DEFAULT 25.00,
    max_exclude_small_match_words INT NOT NULL DEFAULT 15,
    tca_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    tca_base_url TEXT,
    tca_api_key_kms_ref TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Submisi Dokumen
CREATE TABLE submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    assignment_id UUID,
    title TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    sha256_hash CHAR(64) NOT NULL,
    storage_object_key TEXT NOT NULL,
    deposit_policy TEXT NOT NULL CHECK (deposit_policy IN ('NO_REPOSITORY', 'INSTITUTION_ONLY', 'CONSORTIUM_FINGERPRINT_ONLY')),
    provider_mode TEXT NOT NULL DEFAULT 'verikarya_hybrid' CHECK (provider_mode IN ('verikarya_hybrid', 'turnitin_tca')),
    status TEXT NOT NULL DEFAULT 'QUEUED',
    word_count INT NOT NULL DEFAULT 0,
    forensic_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
    retention_delete_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX idx_submissions_tenant_created ON submissions (tenant_id, created_at DESC, id DESC);

-- 3. Zona Struktural Dokumen (Untuk Filter Real-Time Tanpa Re-Scan)
CREATE TABLE document_zones (
    id BIGSERIAL PRIMARY KEY,
    submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    zone_type TEXT NOT NULL CHECK (zone_type IN ('FRONT_MATTER', 'ABSTRACT', 'BODY', 'BLOCK_QUOTE', 'INLINE_QUOTE', 'INLINE_CITATION', 'BIBLIOGRAPHY')),
    char_start INT NOT NULL,
    char_end INT NOT NULL,
    token_start INT NOT NULL,
    token_end INT NOT NULL,
    page_bboxes JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence REAL NOT NULL DEFAULT 1.0
);

CREATE INDEX idx_doc_zones_submission ON document_zones (submission_id, token_start);

-- 4. Korpus Sumber Referensi (Publikasi Ilmiah, Web Cache, & Repositori Institusi)
CREATE TABLE corpus_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE, -- NULL untuk korpus publik global (OpenAlex/Web/OAI-OA)
    source_type TEXT NOT NULL CHECK (source_type IN ('PUBLICATION', 'WEB', 'INSTITUTION_REPO', 'CONSORTIUM_FINGERPRINT')),
    external_id TEXT, -- DOI / OpenAlex ID / URL Canonical / OAI Identifier
    title TEXT NOT NULL,
    authors JSONB NOT NULL DEFAULT '[]'::jsonb,
    published_year INT,
    source_url TEXT,
    license_code TEXT,
    content_sha256 CHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_corpus_docs_dedup ON corpus_documents (COALESCE(tenant_id, '00000000-0000-0000-0000-000000000000'::uuid), source_type, content_sha256);

-- 5. Chunk Korpus dengan Sidik Jari Winnowing (GIN) & Embedding BGE-M3 (HNSW)
CREATE TABLE corpus_chunks (
    id BIGSERIAL PRIMARY KEY,
    corpus_doc_id UUID NOT NULL REFERENCES corpus_documents(id) ON DELETE CASCADE,
    tenant_id UUID, -- Denormalisasi untuk filter RLS super cepat
    chunk_index INT NOT NULL,
    language_code CHAR(2) NOT NULL DEFAULT 'id',
    chunk_text TEXT, -- NULL pada mode CONSORTIUM_FINGERPRINT_ONLY
    char_start INT NOT NULL,
    char_end INT NOT NULL,
    winnowing_hashes BIGINT[] NOT NULL,
    embedding halfvec(1024) -- BAAI/bge-m3 1024-d disimpan sebagai halfvec (hemat memori 50%)
);

CREATE INDEX idx_chunks_winnowing_gin ON corpus_chunks USING GIN (winnowing_hashes);
CREATE INDEX idx_chunks_embedding_hnsw ON corpus_chunks USING hnsw (embedding halfvec_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX idx_chunks_tenant ON corpus_chunks (tenant_id) WHERE tenant_id IS NOT NULL;

-- 6. Laporan Kemiripan & Rentang Kecocokan Presisi Karakter
CREATE TABLE similarity_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID NOT NULL UNIQUE REFERENCES submissions(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    overall_similarity_pct NUMERIC(5,2) NOT NULL,
    publications_pct NUMERIC(5,2) NOT NULL DEFAULT 0.00,
    web_pct NUMERIC(5,2) NOT NULL DEFAULT 0.00,
    repository_pct NUMERIC(5,2) NOT NULL DEFAULT 0.00,
    active_filters JSONB NOT NULL DEFAULT '{"exclude_quotes": false, "exclude_bibliography": false, "exclude_citations": false, "exclude_small_match_words": 8}'::jsonb,
    excluded_source_ids UUID[] NOT NULL DEFAULT '{}',
    degraded_warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    receipt_code TEXT NOT NULL UNIQUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE matched_spans (
    id BIGSERIAL PRIMARY KEY,
    report_id UUID NOT NULL REFERENCES similarity_reports(id) ON DELETE CASCADE,
    corpus_doc_id UUID NOT NULL REFERENCES corpus_documents(id),
    match_layer TEXT NOT NULL CHECK (match_layer IN ('L0_EXACT', 'L1_NEAR_VERBATIM', 'L2_PARAPHRASE', 'L3_CROSS_LINGUAL')),
    doc_char_start INT NOT NULL,
    doc_char_end INT NOT NULL,
    doc_token_start INT NOT NULL,
    doc_token_end INT NOT NULL,
    source_char_start INT NOT NULL,
    source_char_end INT NOT NULL,
    similarity_score REAL NOT NULL,
    source_snippet TEXT NOT NULL,
    page_bboxes JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX idx_matched_spans_report ON matched_spans (report_id, doc_token_start);

-- 7. Audit Sitasi & Jejak Audit Pengecualian Sumber
CREATE TABLE citation_audits (
    id BIGSERIAL PRIMARY KEY,
    submission_id UUID NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
    raw_reference TEXT NOT NULL,
    extracted_doi TEXT,
    verdict TEXT NOT NULL CHECK (verdict IN ('VERIFIED', 'MISMATCH', 'NOT_FOUND', 'PREPRINT_ONLY', 'MANUAL_REVIEW_NEEDED')),
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE report_audit_logs (
    id BIGSERIAL PRIMARY KEY,
    report_id UUID NOT NULL REFERENCES similarity_reports(id) ON DELETE CASCADE,
    actor_user_id UUID NOT NULL,
    action_type TEXT NOT NULL,
    reason TEXT NOT NULL,
    score_before NUMERIC(5,2) NOT NULL,
    score_after NUMERIC(5,2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Penegakan Isolasi Multi-Tenant (PostgreSQL RLS)
ALTER TABLE submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE similarity_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE corpus_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE corpus_chunks ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_submissions ON submissions
    USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY tenant_isolation_reports ON similarity_reports
    USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY tenant_or_public_corpus_docs ON corpus_documents
    USING (tenant_id IS NULL OR tenant_id = current_setting('app.current_tenant_id', true)::uuid);

CREATE POLICY tenant_or_public_corpus_chunks ON corpus_chunks
    USING (tenant_id IS NULL OR tenant_id = current_setting('app.current_tenant_id', true)::uuid);
```

---

## 5. Spesifikasi Pipeline Algoritma 4-Lapis (L0–L3)

1. **Stage 0 — Anti-Evasion Forensics & Structural Zoning**:
   - Inspeksi Unicode mentah sebelum normalisasi: hitung karakter *zero-width* (`U+200B`, `U+200C`, `U+200D`, `U+FEFF`, *soft hyphen* `U+00AD`) dan karakter non-Latin dalam token kata Latin (*Unicode Confusables* Kiril/Yunani di luar konteks matematika). Catat lokasi ke `submissions.forensic_flags`.
   - Ekstraksi lapisan teks & kotak batas PDF menggunakan `pypdfium2@5.15.2` + inspeksi warna/ukuran font pada `pdfplumber@0.11.11` untuk mendeteksi teks tersembunyi (putih di atas putih atau `font_size < 1.5pt`).
   - Ekstraksi struktur ilmiah menggunakan `docling@2.157.0` + `grobidOrg/grobid@0.9.1` (TEI-XML untuk PDF) dan parser gaya heading OpenXML `python-docx@1.2.0` (untuk DOCX) untuk mengisi tabel `document_zones`.
2. **Stage 1 — L0/L1 Lexical Fingerprinting & Live Web Retrieval**:
   - Deteksi bahasa per paragraf (`lingua-language-detector@2.2.0`), segmentasi kalimat (`pysbd@0.3.4`), dan jendela geser 3–5 kalimat beririsan (*overlapping chunks*).
   - Hitung sidik jari **Winnowing** (`k = 5` word-grams ternormalisasi, `window w = 4`, hash 64-bit deterministik *xxHash/BLAKE2b* disimpan sebagai `BIGINT[]`) dan **MinHash LSH** (`datasketch@2.0.0`, 128 permutasi) untuk memanggil kandidat dari `corpus_chunks` via operator GIN `&&` (array overlap) dalam `< 50ms`.
   - **Live Web High-Entropy Shingle Query Selector**:
     - Abaikan chunk yang sudah cocok `>= 85%` di korpus ilmiah lokal (menghemat biaya API pencarian hingga `40%–60%`).
     - Pilih 1 frasa *high-entropy* sepanjang `8–12 kata` (skor IDF/kelangkaan kata tertinggi, bebas *stopword* Bahasa Indonesia/Inggris) setiap `~180 kata` dokumen.
     - Kirim kueri paralel ke **Brave Search API** (primer, `50 QPS`) dengan fallback **Serper**, ambil top-5 URL unik, cek cache Redis 14 hari, lalu unduh konten melalui **SSRF-guarded `httpx@0.29.0`** (validasi DNS IP publik RFC 6890, batas timeout `5s`, ukuran maks `5 MB`, patuh `robots.txt`) dan ekstrak teks bersih via `trafilatura@2.4.0`.
3. **Stage 2 — L2/L3 Semantic Paraphrase & Cross-Lingual Retrieval (`v2.0`)**:
   - Encode chunk dokumen yang belum terdeteksi di Stage 1 menggunakan **`BAAI/bge-m3`** (multilingual 100+ bahasa, 1024-d `halfvec`).
   - Ambil Top-50 kandidat dari `corpus_chunks` via `pgvector` HNSW cosine similarity, gabungkan peringkat dengan BM25 menggunakan **Reciprocal Rank Fusion (RRF)**:
     $$\text{RRF}(d) = \sum_{r \in \{\text{BM25}, \text{Dense}\}} \frac{1}{60 + \text{rank}_r(d)}$$
   - Lakukan *reranking* pada Top-15 kandidat menggunakan cross-encoder **`BAAI/bge-reranker-v2-m3`** dengan $\beta$-blending ($\beta = 0,65$ cross-encoder + $0,35$ skor fusi) dan ambang batas ketat `>= 0,72` untuk menjaga presisi tinggi [Terverifikasi: ceur-ws.org/Vol-4283/paper394.pdf].
4. **Stage 3 — Seed-and-Extend Alignment & Real-Time Interval-Union Aggregator**:
   - Untuk setiap kandidat lolos, jalankan *seed-and-extend alignment* + `RapidFuzz@3.14.7` untuk menemukan batas tepat `(doc_char_start, doc_char_end, doc_token_start, doc_token_end)` dan memetakannya kembali ke `page_bboxes` PDF.
   - Hitung skor `Overall Similarity` melalui algoritma penggabungan interval (*interval merging* $O(M \log M)$) sehingga toggle filter pada `PATCH /v1/reports/{id}/filters` cukup memfilter `matched_spans` di memori/DB tanpa pernah menjalankan ulang pencarian web atau embedding.

---

## 6. Struktur Monorepo & Kontrak API Utama

### 6.1 Tata Letak Monorepo Produksi Aktual
```text
Turnitin/
├── apps/
│   └── web/                      # Next.js 16.5.1 + React 19.3.1 + TypeScript 7.0.2 + Zod 4.6.7 Studio
├── services/
│   └── api/                      # FastAPI 0.165.2 Gateway, Auth RBAC, Tri-Corpus Retriever, SSE, RLS
├── packages/
│   ├── similarity_core/          # Pure Python: Forensics, Zoning, Stratified Winnowing, Alignment, Interval-Union, Collusion
│   ├── citation_auditor/         # Crossref + OpenAlex + DataCite Multi-Registry Verifier, Retraction & FR-18 Consistency
│   ├── turnitin_pdf/             # 1:1 Current View Originality Report PDF & Digital Receipt QR Generator
│   └── tca_adapter/              # Clean-Room Official Turnitin Core API (TCA v1) Async Client & HMAC Webhook Parser
├── openspec/                     # config.yaml + 4 Strict-Validated OpenSpec Specs (openspec/specs/*/spec.md)
├── infra/                        # Docker Compose, Dockerfiles, & 001_init_postgres_rls.sql (PostgreSQL 17 + RLS)
├── design-system/                # Interactive Archival Proofing Studio Token Specimen (WCAG 2.2 AA/AAA)
└── docs/                         # Research v2.0, PRD v2.0, Engineering Plan v2.0, & Decision Matrix
```

### 6.2 Kontrak Endpoint REST & SSE Produksi (`v2.0`)
- `POST /v1/auth/register`, `POST /v1/auth/login`, `POST /v1/auth/demo-session`, `GET /v1/auth/me` — Autentikasi JWT HS256 + PBKDF2-SHA256.
- `GET /v1/submissions`, `POST /v1/submissions` (`.pdf`, `.docx`, `.txt`, `.md`), `POST /v1/submissions/text` — Unggah & pemindaian Tri-Korpus.
- `GET /v1/submissions/collusion` — Matriks deteksi kolusi berpasangan antar-naskah dalam satu tenant (`FR-19`, khusus `instructor`/`admin`).
- `GET /v1/submissions/{id}/events` — Stream progres 4-tahap pemindaian real-time (`SSE`: `stage` + `status`).
- `GET /v1/submissions/{id}/download` & `DELETE /v1/submissions/{id}` — Unduh berkas asli & penghapusan permanen UU PDP Pasal 8.
- `GET /v1/reports/{id}`, `PATCH /v1/reports/{id}/filters`, `POST /v1/reports/{id}/rescan` — Laporan lengkap (`ranked_sources`, `all_sources`, `citation_consistency`, kebijakan tenant), filter real-time (`exclude_quotes`, `exclude_bibliography`, `exclude_citations`, `exclude_abstract`, `exclude_small_match_words`, `exclude_small_match_pct`), dan pindai ulang (*Regenerate Report*).
- `POST /v1/reports/{id}/sources/{source_id}/exclude` & `DELETE .../exclude` — Pengecualian & pemulihan sumber teraudit.
- `POST /v1/reports/{id}/spans/{span_id}/exclude`, `DELETE .../exclude`, & `POST /v1/reports/{id}/exclusions/restore-all` — Pengecualian blok teks individual (*Exclude Match*) & pemulihan semua pengecualian (*Include All*).
- `GET /v1/reports/{id}/citations` & `POST /v1/reports/{id}/citations/reverify` — Audit & verifikasi ulang DOI multi-registri.
- `GET /v1/reports/{id}/export/pdf`, `GET /v1/reports/{id}/export/receipt`, & `GET /v1/reports/{id}/tca-format` — Unduh PDF 1:1 Turnitin, Digital Receipt QR, dan JSON kontrak `TCA v1`.
- `GET /v1/corpus`, `POST /v1/corpus`, `DELETE /v1/corpus/{id}` — Manajemen korpus referensi & repositori institusi terisolasi per tenant (`FR-12`).
- `GET /v1/verify/{receipt_code}` — Endpoint verifikasi publik keaslian sertifikat & `SHA-256` dokumen.
- `POST /v1/webhooks/tca` — Penerima callback resmi Turnitin Core API dengan verifikasi HMAC `X-Turnitin-Signature` & parser event terstruktur.
- **PostgreSQL 17 RLS Binding**: Setiap sesi transaksi PostgreSQL mengeksekusi `SELECT set_config('app.current_tenant_id', :tid, true)` melalui `apply_rls_tenant_context()` sebelum kueri repositori untuk menegakkan kebijakan `ROW LEVEL SECURITY` di lapisan database.

---

## 7. Roadmap Implementasi 6 Fase & Gerbang Verifikasi (*Verification Gates*)

| Fase | Rentang | Deliverable Utama | Gerbang Verifikasi Otomatis (*Exit Criteria*) |
| :--- | :--- | :--- | :--- |
| **Fase 0 — Fondasi & Eval Harness** | Minggu 1–2 | Setup monorepo, Docker Compose (`Postgres 17 + pgvector`, `Redis 8.2`, `GROBID 0.9.1`, `MinIO`), skema Alembic + RLS, CI pipeline (`ruff`, `mypy`, `pytest`, `oxlint`, `tsc`), harness evaluasi `PAN-PC-11`. | `pytest` lulus 100% pada uji isolasi RLS antar 2 tenant; `alembic upgrade head` & `alembic downgrade -1` berjalan mulus tanpa error. |
| **Fase 1 — Forensik, Zoning, & Engine L0/L1** | Minggu 3–6 | Parser `Docling` + `pypdfium2` + `GROBID` + `python-docx`, Anti-Evasion Forensics, Winnowing + MinHash LSH + `RapidFuzz` Seed-and-Extend Aligner, dan fungsi matematika Interval-Union. | Benchmark `PAN-PC-11` verbatim mencapai `plagdet >= 0,82` & precision `>= 0,95`; uji unit interval-union menjamin skor selalu `0% <= S <= 100%`; uji deteksi *homoglyph* & teks putih lulus 100%. |
| **Fase 2 — Korpus Ilmiah, Web Retrieval, & API** | Minggu 7–9 | Ingestor snapshot OpenAlex `CC0`, klien Crossref/CORE, Live Web High-Entropy Shingle Selector (Brave/Serper + SSRF Guard + `trafilatura` + Redis cache), FastAPI REST + SSE. | Uji SSRF memblokir 100% alamat IP privat/loopback/DNS-rebinding; uji *fault injection* `HTTP 429` membuktikan *graceful degradation* tanpa kegagalan job; latensi p95 30 halaman `< 45s`. |
| **Fase 3 — Penampil PDF Interaktif & MVP Go-Live (`v1.0`)** | Minggu 10–12 | Frontend Next.js 16.5.1 + `PDF.js` split-screen bounding-box highlights, filter real-time `< 300ms`, ekspor PDF tersorot & QR Digital Receipt, mode `NO_REPOSITORY` + tombol hapus permanen. | Uji E2E Playwright memverifikasi unggah -> SSE -> klik highlight -> toggle filter -> unduh PDF & verifikasi QR; audit WCAG 2.2 AA lulus tanpa pelanggaran kritikal. |
| **Fase 4 — Institutional Suite, OAI-PMH, & Audit Sitasi (`v1.5`)** | Minggu 13–18 | Batch upload kelas + matriks kolusi, OAI-PMH 2.0 Harvester (`Sickle`) untuk EPrints/DSpace/OJS 3, Modul Audit Halusinasi Sitasi (Crossref/OpenAlex), Audit Trail pengecualian sumber. | Uji regresi audit sitasi menangkap 100% DOI fiktif (`NOT_FOUND`) & DOI tertukar (`MISMATCH`) pada dataset uji sintetik; sinkronisasi OAI-PMH idempoten (0 duplikasi saat diulang). |
| **Fase 5 — Semantic L2/L3, Cross-Lingual, & Enterprise (`v2.0`)** | Minggu 19–24 | GPU worker `BAAI/bge-m3` + RRF + `bge-reranker-v2-m3`, dukungan `.tex`, plugin OJS 3 & Moodle LTI 1.3, Adapter opsional Official Turnitin Core API (`TCA v1`), load testing & pen-test. | Benchmark bilingual ID-EN mencapai `Recall@10 >= 0,78`; load test `100` pemindaian konkuren lolos SLO; pen-test OWASP ASVS L2 lulus tanpa temuan High/Critical. |

### Perintah Verifikasi Lokal (Windows PowerShell 5.1 Safe)
Seluruh verifikasi deterministik lokal dijalankan tanpa operator `&&` / `||` (kepatuhan Windows PowerShell 5.1):

```powershell
# 1. Verifikasi sintaks, tipe, lint, & hygiene kode (Python, TS 7.0.2, JSON, SQL)
node "~/.gemini/config\skills\engineering-verification-and-planning\scripts\verify_code.cjs" "."
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 2. Audit integritas rencana & kelengkapan elemen wajib
node "~/.gemini/config\agent-workbench\scripts\plan_auditor.cjs" --audit-plan ".\docs\03-ENGINEERING-PLAN-AND-ARCHITECTURE.md" --require-replan
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# 3. Audit grounding & tautan dokumen
node "~/.gemini/config\agent-workbench\scripts\grounding_gate.cjs" ".\docs\03-ENGINEERING-PLAN-AND-ARCHITECTURE.md"
```

---

## 8. Strategi Rollback, Pemulihan Bencana, & Manajemen Risiko Operasional

1. **Rollback Skema Basis Data**: Setiap migrasi `alembic@1.20.1` wajib menyertakan fungsi `downgrade()` yang diuji di CI dan mematuhi pola *expand-and-contract* (tidak pernah menghapus kolom yang masih dibaca versi API sebelumnya dalam satu rilis).
2. **Rollback Model & Feature Flags**: Aktivasi lapisan L2/L3 (`BAAI/bge-m3`), penyedia Web Search (`Brave` vs `Serper`), dan Adapter `TCA v1` dikendalikan melalui *feature flags* per tenant di Redis/PostgreSQL sehingga dapat dimatikan (*instant rollback*) dalam `< 10 detik` tanpa *redeploy* jika terjadi lonjakan latensi atau regresi akurasi.
3. **Pemulihan Kegagalan Antrean (*Dead-Letter Queue*)**: Pekerjaan yang gagal setelah 3 percobaan *exponential backoff* dipindahkan ke Redis/Celery DLQ dan dapat dipicu ulang secara idempoten (berdasarkan `submission_id` + `sha256_hash`) tanpa menggandakan tagihan kuota pengguna.
4. **Backup & Point-in-Time Recovery (PITR)**: PostgreSQL dikonfigurasi dengan WAL archiving harian (RPO `< 15 menit`, RTO `< 1 jam`), sementara file draf `NO_REPOSITORY` sengaja dipisahkan ke *bucket* S3 ber-lifecycle auto-expire agar penghapusan UU PDP tetap terjaga pada salinan cadangan.

---

## 9. Kriteria Evaluasi Ulang (*Re-plan if*)

Tim wajib menghentikan eskalasi fitur dan melakukan **evaluasi ulang arsitektur (*Re-plan if*)** apabila salah satu kondisi terukur berikut terjadi selama implementasi atau pengujian beban:
1. **Re-plan if** latensi kueri `GIN (winnowing_hashes)` atau `pgvector HNSW` pada PostgreSQL 17 melebihi `250 ms` (p95) ketika korpus melewati `15 juta` chunk -> *Aksi*: Pisahkan indeks vektor ke klaster **Qdrant** (`qdrant-client@1.20.0`) dan indeks leksikal/BM25 ke **OpenSearch / Meilisearch** secara independen.
2. **Re-plan if** waktu tunggu antrean GPU inferensi `BAAI/bge-m3` + `bge-reranker-v2-m3` melebihi `20 detik` pada beban puncak -> *Aksi*: Migrasi ke server inferensi terkuantisasi (**Hugging Face TEI / ONNX Runtime INT8**) atau aktifkan *cascaded semantic routing* hanya untuk paragraf yang tidak teridentifikasi pada L0/L1.
3. **Re-plan if** biaya Web Search API per dokumen rata-rata melebihi `\$0,04/dokumen` (melampaui anggaran unit economics) -> *Aksi*: Perketat seleksi *high-entropy shingle*, perluas indeks lokal snapshot OpenAlex/CORE/OAI-PMH, dan ubah prioritas pencarian web ke **Serper** pada tier standar.
4. **Re-plan if** klien institusi pilot mensyaratkan perbandingan wajib terhadap *Turnitin Global Student Paper Database* sejak Hari ke-1 -> *Aksi*: Majukan pengerjaan paket `packages/tca-adapter` (Fase 5) ke Fase 2 paralel dengan mesin mandiri.
5. **Re-plan if** *false-positive rate* pada zona Daftar Pustaka / Kutipan Bahasa Indonesia melebihi `3,0%` pada korpus 100 skripsi uji -> *Aksi*: Latih ulang (*fine-tune*) model CRF/DL `GROBID` dengan anotasi struktur tata letak skripsi Indonesia (UI/ITB/UGM/format Kemdiktisaintek).
