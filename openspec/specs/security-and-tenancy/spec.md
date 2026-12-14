# Security and Tenancy

## Purpose

Enforces multi-tenant isolation (ORM filters plus PostgreSQL 17 Row-Level Security session context), role-based access control, fail-closed SSRF defense, rate limiting, upload hardening, and UU PDP Pasal 8 data governance.

## Requirements

### Requirement: Multi-Tenant Isolation and PostgreSQL RLS Context
The system MUST isolate all submissions, reports, corpus documents, and audit logs by `tenant_id`, enforce `FORCE ROW LEVEL SECURITY` via a `NOSUPERUSER NOBYPASSRLS` PostgreSQL role (`verikarya_app`) with `app.current_tenant_id` (and scoped `app.public_receipt_code` for public QR verification), and return `404 Not Found` on unauthorized cross-tenant access.

#### Scenario: Cross-tenant access blocked
- **WHEN** a user belonging to Tenant B requests a report, export, or deletion belonging to Tenant A
- **THEN** the API SHALL return `404 Not Found` and expose zero metadata

### Requirement: Role-Based Access Control and Policy Caps
The system MUST restrict official report filter mutations, source or span exclusions, exclusion restoration, citation reverification, rescans, institutional corpus mutations, and peer collusion scans to `instructor` and `admin` roles, and MUST enforce each tenant's `max_exclude_small_match_words` ceiling.

#### Scenario: Student mutation rejected
- **WHEN** a `student` user attempts to mutate report filters, exclude a source or span, add corpus documents, or view the peer collusion matrix
- **THEN** the API SHALL reject the request with `403 Forbidden`

#### Scenario: Tenant small-match policy cap enforced
- **WHEN** a reviewer sets `exclude_small_match_words` above the tenant's configured `max_exclude_small_match_words`
- **THEN** the API SHALL reject the update with `422 Unprocessable Entity`

### Requirement: SSRF Guard, Pluggable Rate Limiting, and UU PDP Right to Erasure
The system SHALL enforce HTTPS-only allowlisted outbound hosts (and per-hop `is_global` SSRF checks for OA PDF hydration), pluggable LRU/Redis sliding-window rate limiting with CIDR-aware trusted proxies returning `429` plus OWASP headers, live tenant-isolated async scan SSE streams, `NO_REPOSITORY` default deposit safety, and permanent UU PDP Pasal 8 deletion.

#### Scenario: Permanent erasure under UU PDP
- **WHEN** an authorized owner deletes a submission via `DELETE /v1/submissions/{id}`
- **THEN** the system SHALL remove the stored file, submission record, report, spans, audit logs, citation rows, and any indexed institutional corpus document
