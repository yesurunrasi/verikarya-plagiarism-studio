# Security Policy & Anti-Data-Breach Architecture — VeriKarya

## Security Model Overview

VeriKarya is architected for public open-source deployment with defense-in-depth protections against data breaches, cross-user leakage, and credential exposure:

1. **Better Auth Authentication & Zero-`localStorage` Token Storage**:
   - User registration, login, `scrypt` password hashing, CSRF Origin verification, built-in rate limiting, and session lifecycle are managed by **Better Auth** (`apps/web/src/lib/auth.ts`).
   - Browser sessions use strictly **`HttpOnly; SameSite=Lax`** cookies (`Secure` in production). No bearer JWT is ever persisted to `localStorage` or `sessionStorage`.
   - Next.js exchanges verified Better Auth cookies server-to-server for short-lived scoped API assertions signed with `VERIKARYA_AUTH_BRIDGE_SECRET` (`iss="verikarya-better-auth"`, `aud="verikarya-api"`, 120s TTL, single-use `jti` anti-replay).

2. **Per-User Cryptographic Workspace Isolation (Zero Cross-User Breach)**:
   - Every Better Auth user automatically receives an isolated personal workspace (`tenant_id`), preventing User A from accessing User B's submissions, reports, PDFs, corpus entries, OAI endpoints, or custom API keys.
   - Enforced simultaneously at the SQLAlchemy query boundary and via **PostgreSQL 17 `FORCE ROW LEVEL SECURITY`** (`verikarya_app` non-superuser role).

3. **BYOK Custom API Key Envelope Encryption (AES-256-GCM + HKDF-SHA256)**:
   - User-supplied external API keys (`OpenAlex`, `Serper`, `Exa`, `Tavily`, `Brave`, `CORE`, `GPTZero`, `Originality`, `Pangram`, `Winston`, `Copyleaks`, `DrillBit`, `TCA`) are encrypted at rest with **AES-256-GCM** using per-tenant HKDF-SHA256 derived keys and tenant-bound Associated Data (AAD).
   - Plaintext API keys are **never returned** in API responses (only masked last-4 format `****XXXX`) and are never logged.

4. **Network, File & Supply-Chain Hardening**:
   - **SSRF**: Fail-closed outbound URL validation with DNS resolution, blocking private/loopback/CGNAT/link-local/cloud-metadata IPs and validating every redirect hop (`follow_redirects=False`).
   - **XXE & Zip-Bombs**: Hardened `lxml` XML parser (`resolve_entities=False, no_network=True, load_dtd=False`) and streaming DOCX decompression ratio/byte ceilings.
   - **Privacy (`UU PDP`)**: `NO_REPOSITORY` is the default deposit policy; users can permanently erase submissions and physical files.
   - **Production Fail-Closed**: In `VERIKARYA_ENV=production`, startup aborts if `VERIKARYA_JWT_SECRET`, `VERIKARYA_KMS_MASTER_KEY`, `VERIKARYA_AUTH_BRIDGE_SECRET`, or `BETTER_AUTH_SECRET` is unset or shorter than 32 characters; demo sessions are strictly disabled.

## Before Pushing to a Public GitHub Repository

Verify that **none** of the following exist in your Git staging area (`git status`):
- `.env`, `services/api/.env`, `apps/web/.env.local`
- `services/api/data/` (`*.db`, `.dev_kms.key`, `uploads/*.bin`)
- `apps/web/data/` (`*.sqlite`, `.dev_better_auth.secret`)
- `exports/` (any generated student PDF reports)

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities. Report privately to the repository maintainer with reproduction steps, affected endpoint/file, and impact assessment.
