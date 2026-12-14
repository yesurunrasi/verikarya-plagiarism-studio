# Citation and Collusion Audit

## Purpose

Audits academic bibliography integrity against multiple authoritative scholarly registries to catch fabricated, title-hijacked, or retracted DOIs, checks bidirectional in-text citation consistency, and detects peer-to-peer manuscript collusion within an institution.

## Requirements

### Requirement: Multi-Registry DOI Verification and Retraction Check
The system SHALL cross-verify extracted bibliography entries (up to 60 entries per manuscript) against Crossref with automatic OpenAlex and DataCite fallback on Crossref `404`, flagging retracted articles, title-hijacked DOIs with zero title-word overlap, and publication year mismatches.

#### Scenario: Valid DataCite or arXiv DOI falls back cleanly
- **WHEN** a manuscript cites a valid DataCite or arXiv DOI that returns HTTP 404 on Crossref
- **THEN** the verifier SHALL check OpenAlex and DataCite before marking the DOI as `not_found`

#### Scenario: Hijacked DOI with unrelated title detected
- **WHEN** a reference pairs a fabricated or unrelated paper title with an active DOI belonging to a different publication
- **THEN** the verifier SHALL classify the entry as `mismatch` with a title-anomaly evidence note

### Requirement: Bidirectional In-Text and Bibliography Consistency
The system SHALL cross-check parenthetical in-text citations `(Author, Year)` against the manuscript's bibliography section to report both citations missing from the bibliography and bibliography entries never cited in the manuscript body.

#### Scenario: Uncited reference and missing bibliography entry reported
- **WHEN** a manuscript cites `(Kemenristek, 2023)` in body text without listing it in Daftar Pustaka and includes an uncited reference in Daftar Pustaka
- **THEN** the report's `citation_consistency` object SHALL list the missing bibliography citation and the uncited entry

### Requirement: Institutional Corpus Management and Peer Collusion Matrix
The system SHALL allow instructors and admins to list, add, and remove tenant-owned institutional reference corpus documents and compute a pairwise Peer Collusion Matrix across tenant submissions excluding bibliography sections.

#### Scenario: Pairwise collusion detection between matching submissions
- **WHEN** two submissions in the same tenant share substantial non-bibliography body text and a reviewer requests `GET /v1/submissions/collusion`
- **THEN** the API SHALL return the matching pair with Winnowing Jaccard percentage, body overlap percentage, matched word count, and sample shared excerpt
