# Turnitin PDF Export

## Purpose

Generates authentic 1:1 Turnitin-aligned Current View Originality Report PDFs, Digital Receipt PDFs with cryptographic SHA-256 QR verification, original file downloads, and Turnitin Core API (TCA v1) compatible JSON payloads.

## Requirements

### Requirement: Current View Turnitin Web Integrity Report PDF
The system SHALL generate a Turnitin Integrity Report PDF in official front-matter order: Page 1 `Cover Page` (`trn:oid:::3618:{id}`, `GMT+7` dates, `Pages/Words/Characters` card, SHA-256 QR), Page 2 `Integrity Overview` (similarity scores, `Integrity Flags`, active filters), Pages 3..K `Top Sources`, and `Integrity Submission` (bordered tables or native PDF highlight overlay) with top and bottom running `Page X of Y` bars.

#### Scenario: Export reflects active filters, tables, and escapes markup
- **WHEN** an authorized user downloads the Current View PDF for a manuscript containing XML-like characters, pipe-delimited tables, and active exclusion filters
- **THEN** the PDF SHALL place Cover Page and Integrity Overview before the annotated manuscript, render tables as bordered academic grids, safely escape markup, display exact active filter states, and stamp `Page 1 of N - Cover Page` through `Page N of N - Integrity Submission` with `trn:oid:::3618:{id}`

#### Scenario: Native PDF or converted DOCX upload preserves original pages via 0-AGPL overlay
- **WHEN** the submitted file is an unencrypted PDF, or a DOCX converted via LibreOffice/Word COM when `VERIKARYA_ENABLE_DOCX_TO_PDF` is enabled
- **THEN** the exporter SHALL prepend Cover Page and Integrity Overview front-matter pages and overlay Apache/BSD `pypdfium2`-located translucent match highlights, rank badges, and running `Integrity Submission` chrome directly onto the preserved pages (or fall back cleanly to Mode A)

### Requirement: Cryptographic Digital Receipt and Public QR Verification
The system SHALL generate a Digital Receipt PDF with Turnitin metadata fields including numeric Submission ID and `trn:oid:::3618:{id}` OID, WIB (`UTC+0700`) formatted timestamp, filtered and unfiltered baseline scores, repository policy, SHA-256 digest, and a scannable QR code linked to the public unauthenticated `/verify/{receipt_code}` endpoint.

#### Scenario: Public certificate verification
- **WHEN** an unauthenticated verifier requests `/v1/verify/{receipt_code}`
- **THEN** the API SHALL return the verified submission metadata, filtered score, unfiltered baseline score, active filters, and SHA-256 hash

### Requirement: Turnitin Core API v1 JSON Contract Parity
The system SHALL provide a Turnitin Core API (`TCA v1`) compatible JSON representation of any completed report and a clean-room `TcaV1Client` supporting official TCA endpoints, `HTTP 451` EULA handling, and HMAC-SHA256 webhook verification.

#### Scenario: Retrieve TCA-compatible report JSON
- **WHEN** an authorized user requests `/v1/reports/{report_id}/tca-format`
- **THEN** the response SHALL return `overall_match_percentage`, `internet_match_percentage`, `publication_match_percentage`, `submitted_works_match_percentage`, `top_source_largest_matched_word_count`, and ranked `top_matches`
