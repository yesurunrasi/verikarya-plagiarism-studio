export type DepositPolicy = "NO_REPOSITORY" | "INSTITUTION_ONLY";
export type SourceCategory = "INTERNET" | "PUBLICATION" | "STUDENT_PAPER";
export type StudioView = "report" | "citations" | "upload" | "admin";
export type CanvasHighlightMode = "similarity" | "ai";
export type EngineMode =
  | "verikarya_sovereign_v6"
  | "copyleaks_v3"
  | "drillbit_v1"
  | "turnitin_tca_v1";

export interface InitialScanFilters {
  exclude_quotes?: boolean;
  exclude_bibliography?: boolean;
  exclude_citations?: boolean;
  exclude_abstract?: boolean;
  exclude_small_match_words?: number;
  exclude_small_match_pct?: number;
}

export interface UserProfile {
  user_id: string;
  tenant_id: string;
  tenant_name: string;
  email: string;
  full_name: string;
  role: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface SubmissionListItem {
  submission_id: string;
  report_id: string;
  numeric_submission_id: number;
  filename: string;
  title: string;
  author_name: string;
  faculty: string;
  deposit_policy: DepositPolicy;
  word_count: number;
  char_count: number;
  page_count: number;
  similarity_index_pct: number;
  ai_display_label?: string;
  forensic_flag_count: number;
  citation_issue_count: number;
  created_at: string;
}

export interface AiSpanDTO {
  span_id: string;
  char_start: number;
  char_end: number;
  word_count: number;
  probability: number;
  label: string;
  excerpt: string;
}

export interface AiWritingSummaryDTO {
  ai_score_pct: number | null;
  raw_ai_score_pct: number;
  status: string;
  display_label: string;
  qualifying_word_count: number;
  ai_word_count: number;
  detected_language: string;
  provider: string;
  calibration_note: string;
  spans: AiSpanDTO[];
}

export interface ForensicFlagDTO {
  flag_type: string;
  severity: string;
  word: string;
  char_offset: number;
  bad_char: string;
  bad_codepoint: string;
  expected_char: string;
  expected_codepoint: string;
  description: string;
}

export interface ActiveSpanDTO {
  span_id: string;
  corpus_id: string;
  rank: number;
  color_index: number;
  source_title: string;
  source_domain: string;
  source_category: SourceCategory;
  match_layer: string;
  match_group: "not_cited" | "missing_quotes" | "missing_citation" | "cited_quoted";
  doc_char_start: number;
  doc_char_end: number;
  word_count: number;
  similarity_ratio: number;
  matched_text: string;
  source_excerpt: string;
  is_quote: boolean;
  is_bibliography: boolean;
  is_abstract: boolean;
}

export interface RankedSourceDTO {
  rank: number;
  color_index: number;
  corpus_id: string;
  title: string;
  domain: string;
  source_category: SourceCategory;
  source_url: string | null;
  match_layer: string;
  matched_words: number;
  similarity_pct: number;
  exact_pct: number;
  match_count: number;
  sample_excerpt: string;
  overlapping_sources: string[];
  full_matched_words: number;
  full_similarity_pct: number;
  is_primary: boolean;
}

export interface MatchGroupDTO {
  group_id: string;
  matched_words: number;
  similarity_pct: number;
  block_count: number;
}

export interface AuditLogDTO {
  id: number;
  actor_name: string;
  action_type: string;
  source_id: string;
  source_title: string;
  reason: string;
  score_before: number;
  score_after: number;
  created_at: string;
}

export interface CitationAuditDTO {
  id: number;
  raw_reference: string;
  doi: string;
  status: "verified" | "mismatch" | "not_found" | "manual_review";
  status_label: string;
  evidence: string;
}

export interface CitationConsistencyDTO {
  in_text_citations_found: number;
  bibliography_entries_found: number;
  missing_in_bibliography: string[];
  uncited_in_body: string[];
}

export interface SectionParagraphDTO {
  id: string;
  char_start: number;
  char_end: number;
  text: string;
}

export interface DocumentSectionDTO {
  id: string;
  title: string;
  char_start: number;
  char_end: number;
  paragraphs: SectionParagraphDTO[];
}

export interface ReportFiltersDTO {
  exclude_quotes: boolean;
  exclude_bibliography: boolean;
  exclude_citations: boolean;
  exclude_abstract: boolean;
  exclude_small_match_words: number;
  exclude_small_match_pct: number;
}

export interface FullReportResponse {
  report_id: string;
  submission_id: string;
  numeric_submission_id: number;
  receipt_code: string;
  title: string;
  author_name: string;
  faculty: string;
  original_filename: string;
  file_size_bytes: number;
  sha256_hash: string;
  deposit_policy: DepositPolicy;
  word_count: number;
  char_count: number;
  page_count: number;
  created_at: string;
  similarity_index_pct: number;
  internet_sources_pct: number;
  publications_pct: number;
  student_papers_pct: number;
  matched_words: number;
  top_source_largest_matched_words: number;
  tenant_threshold_pct: number;
  max_exclude_small_match_words: number;
  filters: ReportFiltersDTO;
  excluded_source_ids: string[];
  excluded_span_ids: string[];
  degraded_warnings: string[];
  forensic_flags: ForensicFlagDTO[];
  sections: DocumentSectionDTO[];
  active_spans: ActiveSpanDTO[];
  ranked_sources: RankedSourceDTO[];
  all_sources: RankedSourceDTO[];
  match_groups: Record<string, MatchGroupDTO>;
  audit_logs: AuditLogDTO[];
  citations: CitationAuditDTO[];
  citation_consistency: CitationConsistencyDTO;
  ai_detection?: AiWritingSummaryDTO | null;
  scoring_version?: number;
  tca_submission_id?: string | null;
  tca_status?: string | null;
}

export interface ProviderConfigDTO {
  provider_code: string;
  enabled: boolean;
  base_url: string | null;
  key_masked: string;
  email: string | null;
  sandbox: boolean;
  updated_at: string;
}

export interface ProviderCatalogItemDTO {
  provider_code: string;
  display_name: string;
  category: "scholarly" | "web_search" | "ai_detector" | "plagiarism_pro";
  description: string;
  quota_summary: string;
  is_free_tier: boolean;
  requires_credit_card: boolean;
  requires_api_key: boolean;
  requires_email: boolean;
  supports_base_url: boolean;
  supports_webhook_secret: boolean;
  supports_sandbox: boolean;
  docs_url: string;
  env_var_name: string;
  source: "tenant_db" | "env" | "unconfigured";
  enabled: boolean;
  key_masked: string;
  email: string | null;
  base_url: string | null;
  sandbox: boolean;
  updated_at: string | null;
}

export interface FeatureUnlockTierDTO {
  tier_id: string;
  title: string;
  description: string;
  unlocked: boolean;
  is_default: boolean;
  active_providers: string[];
  recommended_providers: string[];
}

export interface FeatureUnlockSummaryDTO {
  unlocked_tier_count: number;
  total_tier_count: number;
  all_features_unlocked: boolean;
  active_provider_count: number;
  tiers: FeatureUnlockTierDTO[];
}

export interface ProviderProbeResponseDTO {
  provider_code: string;
  ok: boolean;
  status_code: number;
  latency_ms: number;
  message: string;
}

export interface OaiRepositoryDTO {
  id: string;
  name: string;
  domain: string;
  oai_base_url: string;
  software_type: string;
  allow_http_fallback: boolean;
  enabled: boolean;
  total_indexed_docs: number;
  last_datestamp: string | null;
  last_error: string | null;
  last_synced_at: string | null;
  created_at: string;
}

export interface TcaSyncResponse {
  report_id: string;
  tca_submission_id: string;
  tca_status: string;
  overall_match_percentage: number | null;
  detail: string;
}

export interface TcaViewerUrlResponse {
  report_id: string;
  tca_submission_id: string;
  viewer_url: string;
}

export interface PendingTcaEula {
  version: string;
  url: string;
  message: string;
}

export interface CorpusDocumentDTO {
  corpus_id: string;
  title: string;
  domain: string;
  source_category: SourceCategory;
  source_url: string | null;
  word_count: number;
  is_global: boolean;
  source_submission_id: string | null;
  created_at: string;
}

export interface PeerCollusionPairDTO {
  submission_a_id: string;
  submission_a_title: string;
  submission_a_author: string;
  submission_b_id: string;
  submission_b_title: string;
  submission_b_author: string;
  shared_fingerprints: number;
  similarity_pct: number;
  body_overlap_pct?: number;
  matched_word_count?: number;
  sample_shared_phrase: string;
}

export interface TcaTopMatchDTO {
  source_id: string;
  name: string;
  domain: string;
  source_type: string;
  matched_word_count_total: number;
  percentage: number;
  url: string | null;
}

export interface TcaSimilarityReportResponse {
  submission_id: string;
  status: string;
  overall_match_percentage: number;
  internet_match_percentage: number;
  publication_match_percentage: number;
  submitted_works_match_percentage: number;
  top_source_largest_matched_word_count: number;
  time_generated: string;
  top_matches: TcaTopMatchDTO[];
}

export interface PublicVerifyResponse {
  valid: boolean;
  receipt_code: string;
  numeric_submission_id: number;
  title: string;
  author_name: string;
  faculty: string;
  original_filename: string;
  word_count: number;
  char_count: number;
  similarity_index_pct: number;
  unfiltered_similarity_pct: number;
  excluded_source_count: number;
  excluded_span_count?: number;
  exclude_quotes: boolean;
  exclude_bibliography: boolean;
  exclude_citations?: boolean;
  exclude_abstract?: boolean;
  exclude_small_match_words: number;
  exclude_small_match_pct?: number;
  internet_sources_pct: number;
  publications_pct: number;
  student_papers_pct: number;
  ai_display_label?: string;
  deposit_policy: string;
  sha256_hash: string;
  submitted_at: string;
}
