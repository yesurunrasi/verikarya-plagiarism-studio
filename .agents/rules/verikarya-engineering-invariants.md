---
description: VeriKarya 1:1 Turnitin Web Parity, 0-AGPL PDF, SSRF, RLS, and Fullstack Engineering Invariants
---

# VeriKarya Engineering Invariants

1. **1:1 Turnitin Web Integrity PDF (`packages/turnitin_pdf`) & 0-AGPL License Lock**:
   - Never install AGPL libraries (`pymupdf`) into `services/api/.venv` (`requirements.lock` enforces `0 CVEs, 0 AGPL`). Use Apache-2.0/BSD `pypdfium2` (`textpage.search()` + `get_rect()` in native y-up PDF coordinates) for Mode B highlight overlays and `pypdf` for merging/text extraction.
   - Official Turnitin Web 2025/2026 order is mandatory: `Cover Page` (`trn:oid:::3618:{id}`, `GMT+7`) -> `Integrity Overview` -> `Top Sources` -> `Integrity Submission` with running top/bottom `Page X of Y` chrome. Count front-matter pages first, then restamp with `total_pages_override`.
   - Under `pypdf >= 7.0`, always call `added = writer.add_page(orig_page)` BEFORE `added.merge_page(overlay_page)`.
   - DOCX->PDF Mode B conversion (`docx_converter.py`) runs in isolated temp directories (`soffice --headless` or Windows Word COM via env vars, zero shell interpolation) gated by `VERIKARYA_ENABLE_DOCX_TO_PDF`, falling back seamlessly to Mode A.

2. **Multi-Corpus Live Retriever v4.0 & Per-Hop SSRF Defense**:
   - Keyless Indonesian/global corpus stack: OpenAlex (`search=` + `filter=fulltext.search:` + `include_xpac=true`), Crossref JATS, DataCite REST API (`api.datacite.org/dois`), DOAJ, OpenAIRE Research Graph, and full Wikipedia extracts (`exchars=10000`, never `exintro=1`).
   - Stage 1B Open-Access PDF hydration (`oa_hydrator.py`) MUST run `follow_redirects=False` with manual per-hop `validate_outbound_url_async(hop_url, allowed_hosts=None)` (max 3 redirects, HTTPS port 443 only, strictly `is_global` IPs), hard 2.5 MB stream cap, `%PDF-` magic check, and bounded LRU cache.

3. **Anti-Evasion Forensics, TOC-Safe Zoning, & Citation Integrity**:
   - `forensics.py` MUST stay `O(N)` with capped flags (`MAX_FORENSIC_FLAGS = 200`), zero-width-stripped homoglyph stem inspection (including `U+2060`, `U+034F`, bidi controls), and all-confusable detection in Latin docs.
   - Always locate bibliography sections via `similarity_core.zoning.find_bibliography_start(raw_text)` (choosing the last post-front-matter heading) so Table of Contents (`DAFTAR ISI`) entries never truncate manuscripts.

4. **Database RLS, Reversible Migrations, & Scalability**:
   - PostgreSQL multi-tenant tables MUST enable `FORCE ROW LEVEL SECURITY` and connect via `NOSUPERUSER NOBYPASSRLS` role (`verikarya_app`); public QR lookup binds `app.public_receipt_code` per transaction.
   - SQLite/PostgreSQL rollbacks MUST drop indexes before `DROP COLUMN`, wrap Postgres rollback DDL in `DO $$ BEGIN ... END $$;`, and preserve existing submission rows.
   - Rate limiters use `RateLimiterBackend` (`SlidingWindowRateLimiter` LRU or `RedisSlidingWindowRateLimiter` with local fail-safe fallback) and CIDR-aware `VERIKARYA_TRUSTED_PROXIES`.

5. **Frontend (`apps/web`) Hygiene & Zero-Regression UI**:
   - Keep `DESIGN.md` v2.0 untouched; use relative imports (`../lib/types`) and pure `.ts` types; use `O(log S + k)` `prefixMaxEnd` binary search for spans; guard `tokenRef.current !== currentToken` after every `await`; never use `'unsafe-eval'` in production CSP; always maintain `.dockerignore` in root and `apps/web/`.
