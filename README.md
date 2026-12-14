# VeriKarya v3.0 — Platform Cek Plagiarisme, AI Writing, & Audit Sitasi Karya Ilmiah

Monorepo fullstack modular berarsitektur **Clean Architecture** untuk pemeriksaan kemiripan karya ilmiah (*skripsi, tesis, disertasi, artikel jurnal SINTA/internasional*) terhadap 3 korpus (**Publikasi Ilmiah**, **Internet / Web Search**, dan **Repositori Kampus OAI-PMH**) beserta **AI Writing Indicator**, **Audit Sitasi DOI**, **Better Auth**, dan **Kontrol API Key Kustom (BYOK) Terisolasi Per Pengguna**.

## Keamanan & Anti-Data-Breach (Siap Repositori Publik)

- **Autentikasi Better Auth (`HttpOnly` Cookie)**: Registrasi & login dikelola oleh [Better Auth](apps/web/src/lib/auth.ts) dengan kata sandi minimal 10 karakter, proteksi brute-force rate-limit, dan **nol penyimpanan JWT pada `localStorage` maupun `sessionStorage`**.
- **Isolasi Workspace Per Pengguna (`Zero Cross-User Breach`)**: Setiap akun baru otomatis memperoleh `tenant_id` pribadi terisolasi (`role="owner"`) dengan PostgreSQL `FORCE ROW LEVEL SECURITY` serta validasi kepemilikan sisi server di seluruh rute dokumen, laporan, ekspor PDF, dan kredensial API.
- **BYOK Custom API Keys (AES-256-GCM)**: Pengguna dapat memasukkan API key milik sendiri (OpenAlex, Crossref Polite Pool, CORE, Serper, Exa, Tavily, Brave, GPTZero, Originality, Pangram, Winston, Copyleaks, DrillBit, Turnitin TCA) pada tab **Kontrol API** untuk membuka seluruh fitur. Kunci dienkripsi dengan **AES-256-GCM + HKDF terikat `tenant_id`**, tidak pernah dikirim ulang dalam bentuk teks polos ke browser, dan tidak pernah dipakai lintas akun.
- **Zero-Secret Public Repo**: Seluruh file `.env*`, database lokal (`*.db`, `*.sqlite`), unggahan pengguna (`services/api/data/`), PDF ekspor (`exports/`), dan kunci dev otomatis diblokir oleh [`.gitignore`](.gitignore). Lihat [SECURITY.md](SECURITY.md) dan template konfigurasi [infra/env.template.txt](infra/env.template.txt).

## Struktur Arsitektur Modular

| Lapisan | Direktori | Tanggung Jawab Utama |
| :--- | :--- | :--- |
| **OpenSpec** | [`openspec/specs/`](openspec/specs/similarity-engine/spec.md) | Spesifikasi kontrak mesin kemiripan, format PDF 1:1 Turnitin, audit sitasi/kolusi, dan keamanan multi-tenant. |
| **Pure Domain Core** | [`packages/similarity_core`](packages/similarity_core/src/similarity_core/__init__.py) | Forensik homoglyph/zero-width, zoning struktural, parser PDF/DOCX/TXT anti-zip-bomb, Winnowing, aligner bilingual Snowball L0-L2, dan Interval-Union `O(M log M)`. |
| **AI Writing Detector** | [`packages/ai_detector`](packages/ai_detector/src/ai_detector/__init__.py) | Detektor AI stylometrik lokal v2 + routing neural multibahasa (GPTZero, Originality v5 ID/EN, Pangram, Winston) berkalibrasi Turnitin 2026. |
| **OAI-PMH Harvester** | [`packages/oai_harvester`](packages/oai_harvester/src/oai_harvester/__init__.py) | Pemanen repositori kampus Indonesia (EPrints, DSpace, OJS) berproteksi anti-XXE (`defusedxml`) dan SSRF guard. |
| **External Pro Engines** | [`packages/external_plagiarism`](packages/external_plagiarism/src/external_plagiarism/__init__.py) & [`packages/tca_adapter`](packages/tca_adapter/src/tca_adapter/__init__.py) | Konektor Copyleaks v3, DrillBit v1, dan Turnitin Core API (TCA v1) resmi dengan verifikasi HMAC-SHA256 constant-time. |
| **Citation Auditor** | [`packages/citation_auditor`](packages/citation_auditor/src/citation_auditor/__init__.py) | Ekstraktor daftar pustaka & verifikasi silang DOI terhadap Crossref, OpenAlex, dan DataCite. |
| **1:1 Turnitin PDF** | [`packages/turnitin_pdf`](packages/turnitin_pdf/src/turnitin_pdf/__init__.py) | Generator **Current View Originality Report PDF**, **AI Writing Report PDF**, dan **Digital Receipt PDF** ber-QR SHA-256. |
| **Backend API** | [`services/api`](services/api/src/verikarya_api/main.py) | FastAPI Async, SQLAlchemy 2.x (SQLite lokal + PostgreSQL 17/RLS drop-in), jembatan Better Auth anti-replay (`jti` single-use), AES-256-GCM KMS, SSRF Guard, Rate Limiter, dan UU PDP Pasal 8. |
| **Frontend Web** | [`apps/web`](apps/web/src/app/page.tsx) | Next.js 16 + React 19 + TypeScript + Better Auth (`1.7.30`), Archival Proofing Studio 3-Panel, Panel Kontrol API & Matriks Unlock Fitur, serta Halaman Verifikasi QR `/verify/[code]`. |
| **Infra & Skrip** | [`infra/docker-compose.yml`](infra/docker-compose.yml) & [`scripts/dev.ps1`](scripts/dev.ps1) | Container API, Worker, Web, PostgreSQL 17 + `pgvector` + RLS (migrasi `001`–`006`), dan peluncur lokal. |

## Cara Menjalankan Lokal (Windows PowerShell 5.1)

```powershell
# 1. Salin template environment (opsional untuk lokal; wajib isi secret >=32 karakter untuk produksi)
Copy-Item infra\env.template.txt .env

# 2. Jalankan FastAPI (port 8000) + Next.js Studio + Better Auth (port 3000)
.\scripts\dev.ps1
```

## Perintah Verifikasi Kualitas & Keamanan

```powershell
# Backend: Ruff + Mypy + Pytest
Set-Location services\api
.\.venv\Scripts\ruff.exe check src tests ..\..\packages
.\.venv\Scripts\mypy.exe --config-file pyproject.toml src ..\..\packages\similarity_core\src ..\..\packages\citation_auditor\src ..\..\packages\turnitin_pdf\src ..\..\packages\tca_adapter\src ..\..\packages\ai_detector\src ..\..\packages\oai_harvester\src ..\..\packages\external_plagiarism\src
.\.venv\Scripts\pytest.exe -v

# Frontend: Unit Tests (Zod, Utils & Zero-Storage Invariant), TypeScript check & Next.js build
Set-Location ..\..\apps\web
npm test
npm run typecheck
npm run build
```
