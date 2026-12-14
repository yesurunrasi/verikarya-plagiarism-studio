import { z } from "zod";

export const DepositPolicySchema = z.enum(["NO_REPOSITORY", "INSTITUTION_ONLY"]);
export const SourceCategorySchema = z.enum(["INTERNET", "PUBLICATION", "STUDENT_PAPER"]);
export const MatchGroupTypeSchema = z.enum([
  "not_cited",
  "missing_quotes",
  "missing_citation",
  "cited_quoted",
]);
export const CitationStatusSchema = z.enum([
  "verified",
  "mismatch",
  "not_found",
  "manual_review",
]);

export const UserProfileSchema = z.object({
  user_id: z.string(),
  tenant_id: z.string(),
  tenant_name: z.string(),
  email: z.string(),
  full_name: z.string(),
  role: z.string(),
});

export const AuthTokenResponseSchema = z.object({
  access_token: z.string().min(1),
  token_type: z.string(),
  user: UserProfileSchema,
});

export const SubmissionListItemSchema = z.object({
  submission_id: z.string(),
  report_id: z.string(),
  numeric_submission_id: z.number(),
  filename: z.string(),
  title: z.string(),
  author_name: z.string(),
  faculty: z.string(),
  deposit_policy: DepositPolicySchema,
  word_count: z.number(),
  char_count: z.number(),
  page_count: z.number(),
  similarity_index_pct: z.number(),
  ai_display_label: z.string().default("N/A"),
  forensic_flag_count: z.number(),
  citation_issue_count: z.number(),
  created_at: z.string(),
});

export const AiSpanSchema = z.object({
  span_id: z.string(),
  char_start: z.number(),
  char_end: z.number(),
  word_count: z.number(),
  probability: z.number(),
  label: z.string(),
  excerpt: z.string(),
});

export const AiWritingSummarySchema = z.object({
  ai_score_pct: z.number().nullable(),
  raw_ai_score_pct: z.number(),
  status: z.string(),
  display_label: z.string(),
  qualifying_word_count: z.number(),
  ai_word_count: z.number(),
  detected_language: z.string(),
  provider: z.string(),
  calibration_note: z.string(),
  spans: z.array(AiSpanSchema).default([]),
});

export const SubmissionListSchema = z.array(SubmissionListItemSchema);

export const ForensicFlagSchema = z.object({
  flag_type: z.string(),
  severity: z.string(),
  word: z.string(),
  char_offset: z.number(),
  bad_char: z.string(),
  bad_codepoint: z.string(),
  expected_char: z.string(),
  expected_codepoint: z.string(),
  description: z.string(),
});

export const ActiveSpanSchema = z.object({
  span_id: z.string(),
  corpus_id: z.string(),
  rank: z.number(),
  color_index: z.number(),
  source_title: z.string(),
  source_domain: z.string(),
  source_category: SourceCategorySchema,
  match_layer: z.string(),
  match_group: MatchGroupTypeSchema,
  doc_char_start: z.number(),
  doc_char_end: z.number(),
  word_count: z.number(),
  similarity_ratio: z.number(),
  matched_text: z.string(),
  source_excerpt: z.string(),
  is_quote: z.boolean(),
  is_bibliography: z.boolean(),
  is_abstract: z.boolean().default(false),
});

export const RankedSourceSchema = z.object({
  rank: z.number(),
  color_index: z.number(),
  corpus_id: z.string(),
  title: z.string(),
  domain: z.string(),
  source_category: SourceCategorySchema,
  source_url: z.string().nullable(),
  match_layer: z.string(),
  matched_words: z.number(),
  similarity_pct: z.number(),
  exact_pct: z.number(),
  match_count: z.number(),
  sample_excerpt: z.string(),
  overlapping_sources: z.array(z.string()),
  full_matched_words: z.number().default(0),
  full_similarity_pct: z.number().default(0),
  is_primary: z.boolean().default(true),
});

export const MatchGroupSchema = z.object({
  group_id: z.string(),
  matched_words: z.number(),
  similarity_pct: z.number(),
  block_count: z.number(),
});

export const AuditLogSchema = z.object({
  id: z.number(),
  actor_name: z.string(),
  action_type: z.string(),
  source_id: z.string(),
  source_title: z.string(),
  reason: z.string(),
  score_before: z.number(),
  score_after: z.number(),
  created_at: z.string(),
});

export const CitationAuditSchema = z.object({
  id: z.number(),
  raw_reference: z.string(),
  doi: z.string(),
  status: CitationStatusSchema,
  status_label: z.string(),
  evidence: z.string(),
});

export const CitationAuditListSchema = z.array(CitationAuditSchema);

export const CitationConsistencySchema = z.object({
  in_text_citations_found: z.number(),
  bibliography_entries_found: z.number(),
  missing_in_bibliography: z.array(z.string()),
  uncited_in_body: z.array(z.string()),
});

export const SectionParagraphSchema = z.object({
  id: z.string(),
  char_start: z.number(),
  char_end: z.number(),
  text: z.string(),
});

export const DocumentSectionSchema = z.object({
  id: z.string(),
  title: z.string(),
  char_start: z.number(),
  char_end: z.number(),
  paragraphs: z.array(SectionParagraphSchema),
});

export const ReportFiltersSchema = z.object({
  exclude_quotes: z.boolean(),
  exclude_bibliography: z.boolean(),
  exclude_citations: z.boolean(),
  exclude_abstract: z.boolean().default(false),
  exclude_small_match_words: z.number(),
  exclude_small_match_pct: z.number().default(0),
});

export const FullReportResponseSchema = z.object({
  report_id: z.string(),
  submission_id: z.string(),
  numeric_submission_id: z.number(),
  receipt_code: z.string(),
  title: z.string(),
  author_name: z.string(),
  faculty: z.string(),
  original_filename: z.string(),
  file_size_bytes: z.number(),
  sha256_hash: z.string(),
  deposit_policy: DepositPolicySchema,
  word_count: z.number(),
  char_count: z.number(),
  page_count: z.number(),
  created_at: z.string(),
  similarity_index_pct: z.number(),
  internet_sources_pct: z.number(),
  publications_pct: z.number(),
  student_papers_pct: z.number(),
  matched_words: z.number(),
  top_source_largest_matched_words: z.number().default(0),
  tenant_threshold_pct: z.number().default(20),
  max_exclude_small_match_words: z.number().default(40),
  filters: ReportFiltersSchema,
  excluded_source_ids: z.array(z.string()),
  excluded_span_ids: z.array(z.string()).default([]),
  degraded_warnings: z.array(z.string()),
  forensic_flags: z.array(ForensicFlagSchema),
  sections: z.array(DocumentSectionSchema),
  active_spans: z.array(ActiveSpanSchema),
  ranked_sources: z.array(RankedSourceSchema),
  all_sources: z.array(RankedSourceSchema).default([]),
  match_groups: z.record(z.string(), MatchGroupSchema),
  audit_logs: z.array(AuditLogSchema),
  citations: CitationAuditListSchema,
  citation_consistency: CitationConsistencySchema,
  ai_detection: AiWritingSummarySchema.nullable().optional(),
  scoring_version: z.number().default(2),
  tca_submission_id: z.string().nullable().optional(),
  tca_status: z.string().nullable().optional(),
});

export const CorpusDocumentSchema = z.object({
  corpus_id: z.string(),
  title: z.string(),
  domain: z.string(),
  source_category: SourceCategorySchema,
  source_url: z.string().nullable(),
  word_count: z.number(),
  is_global: z.boolean(),
  source_submission_id: z.string().nullable(),
  created_at: z.string(),
});

export const CorpusDocumentListSchema = z.array(CorpusDocumentSchema);

export const PeerCollusionPairSchema = z.object({
  submission_a_id: z.string(),
  submission_a_title: z.string(),
  submission_a_author: z.string(),
  submission_b_id: z.string(),
  submission_b_title: z.string(),
  submission_b_author: z.string(),
  shared_fingerprints: z.number(),
  similarity_pct: z.number(),
  body_overlap_pct: z.number().default(0),
  matched_word_count: z.number().default(0),
  sample_shared_phrase: z.string(),
});

export const PeerCollusionListSchema = z.array(PeerCollusionPairSchema);

export const TcaTopMatchSchema = z.object({
  source_id: z.string(),
  name: z.string(),
  domain: z.string(),
  source_type: z.string(),
  matched_word_count_total: z.number(),
  percentage: z.number(),
  url: z.string().nullable(),
});

export const TcaSimilarityReportSchema = z.object({
  submission_id: z.string(),
  status: z.string(),
  overall_match_percentage: z.number(),
  internet_match_percentage: z.number(),
  publication_match_percentage: z.number(),
  submitted_works_match_percentage: z.number(),
  top_source_largest_matched_word_count: z.number(),
  time_generated: z.string(),
  top_matches: z.array(TcaTopMatchSchema),
});

export const PublicVerifyResponseSchema = z.object({
  valid: z.boolean(),
  receipt_code: z.string(),
  numeric_submission_id: z.number(),
  title: z.string(),
  author_name: z.string(),
  faculty: z.string(),
  original_filename: z.string(),
  word_count: z.number(),
  char_count: z.number(),
  similarity_index_pct: z.number(),
  unfiltered_similarity_pct: z.number(),
  excluded_source_count: z.number(),
  excluded_span_count: z.number().default(0),
  exclude_quotes: z.boolean(),
  exclude_bibliography: z.boolean(),
  exclude_citations: z.boolean().default(false),
  exclude_abstract: z.boolean().default(false),
  exclude_small_match_words: z.number(),
  exclude_small_match_pct: z.number().default(0),
  internet_sources_pct: z.number(),
  publications_pct: z.number(),
  student_papers_pct: z.number(),
  ai_display_label: z.string().default("N/A"),
  deposit_policy: z.string(),
  sha256_hash: z.string(),
  submitted_at: z.string(),
});

export const DeleteSubmissionResponseSchema = z.object({
  status: z.string(),
  submission_id: z.string().optional(),
  corpus_id: z.string().optional(),
});

export const ScanJobAcceptedSchema = z.object({
  job_id: z.string().min(1),
  status: z.string(),
  events_url: z.string().min(1),
});

export const ProviderConfigSchema = z.object({
  provider_code: z.string(),
  enabled: z.boolean(),
  base_url: z.string().nullable(),
  key_masked: z.string(),
  email: z.string().nullable(),
  sandbox: z.boolean().default(false),
  updated_at: z.string(),
});

export const ProviderConfigListSchema = z.array(ProviderConfigSchema);

export const ProviderCatalogItemSchema = z.object({
  provider_code: z.string(),
  display_name: z.string(),
  category: z.enum(["scholarly", "web_search", "ai_detector", "plagiarism_pro"]),
  description: z.string(),
  quota_summary: z.string(),
  is_free_tier: z.boolean(),
  requires_credit_card: z.boolean(),
  requires_api_key: z.boolean(),
  requires_email: z.boolean(),
  supports_base_url: z.boolean(),
  supports_webhook_secret: z.boolean(),
  supports_sandbox: z.boolean(),
  docs_url: z.string(),
  env_var_name: z.string(),
  source: z.enum(["tenant_db", "env", "unconfigured"]),
  enabled: z.boolean(),
  key_masked: z.string(),
  email: z.string().nullable(),
  base_url: z.string().nullable(),
  sandbox: z.boolean().default(false),
  updated_at: z.string().nullable(),
});

export const ProviderCatalogListSchema = z.array(ProviderCatalogItemSchema);

export const DeleteProviderResponseSchema = z.object({
  deleted: z.boolean(),
  provider_code: z.string(),
});

export const FeatureUnlockTierSchema = z.object({
  tier_id: z.string(),
  title: z.string(),
  description: z.string(),
  unlocked: z.boolean(),
  is_default: z.boolean(),
  active_providers: z.array(z.string()),
  recommended_providers: z.array(z.string()),
});

export const FeatureUnlockSummarySchema = z.object({
  unlocked_tier_count: z.number(),
  total_tier_count: z.number(),
  all_features_unlocked: z.boolean(),
  active_provider_count: z.number(),
  tiers: z.array(FeatureUnlockTierSchema),
});

export const ProviderProbeResponseSchema = z.object({
  provider_code: z.string(),
  ok: z.boolean(),
  status_code: z.number(),
  latency_ms: z.number(),
  message: z.string(),
});

export const OaiRepositorySchema = z.object({
  id: z.string(),
  name: z.string(),
  domain: z.string(),
  oai_base_url: z.string(),
  software_type: z.string(),
  allow_http_fallback: z.boolean().default(false),
  enabled: z.boolean(),
  total_indexed_docs: z.number(),
  last_datestamp: z.string().nullable(),
  last_error: z.string().nullable(),
  last_synced_at: z.string().nullable(),
  created_at: z.string(),
});

export const OaiRepositoryListSchema = z.array(OaiRepositorySchema);

export const OaiHarvestResultSchema = z.object({
  repo_id: z.string(),
  harvested_count: z.number(),
  total_indexed_docs: z.number(),
  last_datestamp: z.string().nullable().optional(),
  status: z.string(),
});

export const OaiSeedResultSchema = z.object({
  inserted: z.number(),
  total_seeds: z.number(),
});

export const TcaSyncResponseSchema = z.object({
  report_id: z.string(),
  tca_submission_id: z.string(),
  tca_status: z.string(),
  overall_match_percentage: z.number().nullable().default(null),
  detail: z.string(),
});

export const TcaViewerUrlResponseSchema = z.object({
  report_id: z.string(),
  tca_submission_id: z.string(),
  viewer_url: z.string().min(1),
});

export const TcaEulaAcceptedSchema = z.object({
  status: z.string(),
  eula_version: z.string(),
});
