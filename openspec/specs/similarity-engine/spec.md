# Similarity Engine

## Purpose

Provides deterministic document extraction, anti-evasion forensics, structural zoning, stratified multi-corpus retrieval query planning, seed-and-extend alignment, and real-time O(M log M) Interval-Union Turnitin 1:1 similarity scoring.

## Requirements

### Requirement: Document Extraction and Format Support
The system SHALL extract normalized plain text from PDF, DOCX, TXT, and Markdown (MD) files up to 100 MB while enforcing magic-byte validation, streamed DOCX zip-bomb limits, strict UTF-8 decoding, and PDF hidden micro-font text detection.

#### Scenario: Markdown and PDF extraction
- **WHEN** a valid `.md` or `.pdf` file is submitted for parsing
- **THEN** the parser SHALL return normalized text, word count, character count, page count, and any detected PDF hidden micro-font flags

#### Scenario: Encrypted or spoofed file rejection
- **WHEN** a password-protected PDF, non-UTF8 text file, or spoofed binary file is uploaded
- **THEN** the parser SHALL reject the file with a descriptive validation error and zero persisted state

### Requirement: Anti-Evasion Forensics Without Math False Alarms
The system SHALL detect Unicode homoglyph substitutions (including zero-width-split and all-confusable Latin-context stems), invisible zero-width characters (`U+200B..U+200D`, `U+2060`, `U+034F`, `U+FEFF`, `U+00AD`), bidirectional controls, and PDF micro-font hidden text in O(N) time with bounded flag output (`<= 200`), without flagging standalone or hyphenated mathematical Greek symbols.

#### Scenario: Cyrillic homoglyph inside Latin word
- **WHEN** a manuscript word mixes Latin letters with a Cyrillic lookalike such as `metodologi` with `U+0430`
- **THEN** the forensic scanner SHALL emit a `HOMOGLYPH` flag and the normalizer SHALL fold it to standard Latin before similarity matching

#### Scenario: Mathematical Greek notation
- **WHEN** a manuscript contains valid statistical expressions such as `α=0.05`, `α-level`, or `β-blending`
- **THEN** the forensic scanner SHALL emit zero `HOMOGLYPH` false alarms

### Requirement: Real-Time Interval-Union Scoring and Turnitin Exclusions
The system MUST compute overall similarity and independent Internet, Publication, and Student Paper percentages via O(M log M) Interval-Union merging. New scans SHALL default to `exclude_small_match_words = 0`, while supporting live exclusion toggles (quotes, bibliography, citations, abstract, small matches, sources, and spans) plus primary and overlapping source views.

#### Scenario: Overlapping sources do not inflate score
- **WHEN** two sources match the exact same passage in a manuscript
- **THEN** the overall similarity SHALL count those tokens once, primary sources SHALL attribute unclaimed tokens greedily, and `all_sources` SHALL preserve both sources with their full independent percentages

#### Scenario: Individual match and abstract exclusion
- **WHEN** a reviewer activates `exclude_abstract` or excludes an individual `span_id`
- **THEN** the scorer SHALL recompute overall and category percentages immediately without re-crawling external corpora

#### Scenario: Gapped near-verbatim phrase alignment
- **WHEN** two lexical seed matches from the same candidate source are separated by up to 2 document words and up to 3 candidate words
- **THEN** the aligner SHALL bridge them into a single cohesive `L1_NEAR_VERBATIM` match span with proportional similarity ratio

### Requirement: Stratified Multi-Corpus v4 Query Planning, Retrieval, and OA Hydration
The system SHALL generate 4-stratum academic queries (citation contexts, methodology/table-header anchors, chapter strata up to 32 queries, and bibliography titles) plus encyclopedia terms for concurrent SSRF-hardened retrieval across OpenAlex (`search` and `fulltext.search`), Crossref, DataCite, DOAJ, OpenAIRE, full Wikipedia extracts, optional web search, tenant student papers, and Stage 1B SSRF-safe open-access PDF full-text hydration.

#### Scenario: Long thesis stratified sampling and OA full-text hydration
- **WHEN** a multi-chapter thesis exceeding 10,000 words is scanned
- **THEN** the query planner SHALL generate up to 32 stratified queries, deduplicate cross-API records across OpenAlex, Crossref, DataCite, DOAJ, and OpenAIRE, and hydrate open-access PDFs using per-hop SSRF validation, a 2.5 MB stream cap, and bounded LRU caching
