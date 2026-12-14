import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import assert from "node:assert/strict";
import {
  buildAiSpanSearchIndex,
  buildSpanSearchIndex,
  computePopoverPosition,
  findFlagsInRange,
  findIntersectingAiSpans,
  findIntersectingSpans,
  parseApiErrorDetail,
} from "../src/lib/studio-utils.ts";
import {
  AuthTokenResponseSchema,
  CorpusDocumentListSchema,
  FeatureUnlockSummarySchema,
  FullReportResponseSchema,
  OaiRepositoryListSchema,
  PeerCollusionListSchema,
  ProviderCatalogListSchema,
  ProviderConfigListSchema,
  ProviderProbeResponseSchema,
  PublicVerifyResponseSchema,
  ScanJobAcceptedSchema,
  TcaSimilarityReportSchema,
  TcaSyncResponseSchema,
} from "../src/lib/schemas.ts";

test("parseApiErrorDetail extracts string details, Pydantic 422 arrays, and safe fallbacks", () => {
  assert.equal(
    parseApiErrorDetail({ detail: "Email atau kata sandi tidak cocok." }, 401),
    "Email atau kata sandi tidak cocok."
  );

  assert.equal(
    parseApiErrorDetail(
      {
        detail: [
          { msg: "String should have at least 8 characters", loc: ["body", "password"] },
          { msg: "Field required", loc: ["body", "email"] },
        ],
      },
      422
    ),
    "String should have at least 8 characters; Field required"
  );

  assert.equal(parseApiErrorDetail(null, 500), "Permintaan gagal (HTTP 500).");
  assert.equal(parseApiErrorDetail({ detail: "   " }, 502), "Permintaan gagal (HTTP 502).");
});

test("computePopoverPosition clamps popover cleanly inside viewport bounds", () => {
  const normal = computePopoverPosition(
    { left: 200, top: 140, bottom: 164 },
    { width: 1440, height: 900 }
  );
  assert.deepEqual(normal, { left: 200, top: 174 });

  const clamped = computePopoverPosition(
    { left: 1320, top: 760, bottom: 785 },
    { width: 1440, height: 900 }
  );
  assert.equal(clamped.left, 1440 - 356 - 16);
  assert.equal(clamped.top, 760 - 260 - 10);

  const tiny = computePopoverPosition(
    { left: -40, top: 20, bottom: 40 },
    { width: 390, height: 700 }
  );
  assert.equal(tiny.left, 12);
  assert.ok(tiny.top >= 60);
});

test("Zod runtime schemas accept valid contracts and reject malformed API payloads", () => {
  const validAuth = AuthTokenResponseSchema.safeParse({
    access_token: "eyJhbGciOiJIUzI1NiJ9.payload.sig",
    token_type: "bearer",
    user: {
      user_id: "u1",
      tenant_id: "t1",
      tenant_name: "Universitas Nusantara",
      email: "dosen@univ-nusantara.ac.id",
      full_name: "Dr. Hendra",
      role: "instructor",
    },
  });
  assert.equal(validAuth.success, true);

  const badAuth = AuthTokenResponseSchema.safeParse({
    access_token: "",
    token_type: "bearer",
    user: { user_id: "u1" },
  });
  assert.equal(badAuth.success, false);

  const validVerify = PublicVerifyResponseSchema.safeParse({
    valid: true,
    receipt_code: "VK-ABCD1234-99AA",
    numeric_submission_id: 2695598485,
    title: "Uji Orisinalitas",
    author_name: "Raka Pratama",
    faculty: "Fakultas Ilmu Komputer",
    original_filename: "Skripsi.pdf",
    word_count: 1200,
    char_count: 8500,
    similarity_index_pct: 14,
    unfiltered_similarity_pct: 22,
    excluded_source_count: 1,
    exclude_quotes: true,
    exclude_bibliography: true,
    exclude_small_match_words: 8,
    internet_sources_pct: 6,
    publications_pct: 9,
    student_papers_pct: 3,
    deposit_policy: "NO_REPOSITORY",
    sha256_hash: "a".repeat(64),
    submitted_at: "2026-12-09T00:00:00Z",
  });
  assert.equal(validVerify.success, true);

  const badReport = FullReportResponseSchema.safeParse({ report_id: "only-partial" });
  assert.equal(badReport.success, false);
});

test("Zod v2 Turnitin parity schemas validate all_sources, consistency, corpus, collusion, and TCA", () => {
  const fullReport = FullReportResponseSchema.safeParse({
    report_id: "rep-1",
    submission_id: "sub-1",
    numeric_submission_id: 2695598485,
    receipt_code: "VK-TEST-01",
    title: "Skripsi Uji",
    author_name: "Raka",
    faculty: "Ilmu Komputer",
    original_filename: "skripsi.md",
    file_size_bytes: 1024,
    sha256_hash: "a".repeat(64),
    deposit_policy: "NO_REPOSITORY",
    word_count: 250,
    char_count: 1800,
    page_count: 1,
    created_at: "2026-12-09T00:00:00Z",
    similarity_index_pct: 18,
    internet_sources_pct: 8,
    publications_pct: 12,
    student_papers_pct: 0,
    matched_words: 45,
    top_source_largest_matched_words: 30,
    tenant_threshold_pct: 20,
    max_exclude_small_match_words: 40,
    filters: {
      exclude_quotes: false,
      exclude_bibliography: false,
      exclude_citations: false,
      exclude_abstract: true,
      exclude_small_match_words: 8,
      exclude_small_match_pct: 0,
    },
    excluded_source_ids: [],
    excluded_span_ids: ["sp-1"],
    degraded_warnings: [],
    forensic_flags: [],
    sections: [],
    active_spans: [],
    ranked_sources: [],
    all_sources: [
      {
        rank: 2,
        color_index: 2,
        corpus_id: "c-sec",
        title: "Mirror Source",
        domain: "mirror.edu",
        source_category: "INTERNET",
        source_url: "https://mirror.edu",
        match_layer: "L0_EXACT",
        matched_words: 0,
        similarity_pct: 0,
        exact_pct: 12.0,
        match_count: 1,
        sample_excerpt: "Cuplikan sumber tumpang-tindih.",
        overlapping_sources: ["ieeexplore.ieee.org (12% tumpang-tindih)"],
        full_matched_words: 30,
        full_similarity_pct: 12,
        is_primary: false,
      },
    ],
    match_groups: {},
    audit_logs: [],
    citations: [],
    citation_consistency: {
      in_text_citations_found: 3,
      bibliography_entries_found: 2,
      missing_in_bibliography: ["Kemenristek (2023)"],
      uncited_in_body: ["Kurniawan, D. (2026). Zero-Shot Semantic Plagiarism."],
    },
  });
  assert.equal(fullReport.success, true);

  const validCorpus = CorpusDocumentListSchema.safeParse([
    {
      corpus_id: "c-1",
      title: "Pedoman Skripsi",
      domain: "repo.kampus.ac.id",
      source_category: "STUDENT_PAPER",
      source_url: null,
      word_count: 340,
      is_global: false,
      source_submission_id: null,
      created_at: "2026-12-09T00:00:00Z",
    },
  ]);
  assert.equal(validCorpus.success, true);

  const validCollusion = PeerCollusionListSchema.safeParse([
    {
      submission_a_id: "sub-a",
      submission_a_title: "Skripsi A",
      submission_a_author: "Raka",
      submission_b_id: "sub-b",
      submission_b_title: "Skripsi B",
      submission_b_author: "Dina",
      shared_fingerprints: 12,
      similarity_pct: 42,
      sample_shared_phrase: "implementasi sistem informasi manajemen gudang",
    },
  ]);
  assert.equal(validCollusion.success, true);

  const validTca = TcaSimilarityReportSchema.safeParse({
    submission_id: "sub-1",
    status: "COMPLETE",
    overall_match_percentage: 18,
    internet_match_percentage: 8,
    publication_match_percentage: 12,
    submitted_works_match_percentage: 0,
    top_source_largest_matched_word_count: 30,
    time_generated: "2026-12-09T00:00:00Z",
    top_matches: [],
  });
  assert.equal(validTca.success, true);

  const validJob = ScanJobAcceptedSchema.safeParse({
    job_id: "job-abc-123",
    status: "QUEUED",
    events_url: "/v1/submissions/jobs/job-abc-123/events",
  });
  assert.equal(validJob.success, true);
  assert.equal(ScanJobAcceptedSchema.safeParse({ job_id: "", status: "QUEUED" }).success, false);
});

test("O(log S + k) binary-search span & flag lookup preserves cross-paragraph spans", () => {
  const spans = [
    { id: "s1", doc_char_start: 0, doc_char_end: 20 },
    { id: "s2-long", doc_char_start: 10, doc_char_end: 180 },
    { id: "s3", doc_char_start: 50, doc_char_end: 70 },
    { id: "s4", doc_char_start: 120, doc_char_end: 150 },
    { id: "s5", doc_char_start: 220, doc_char_end: 260 },
  ];
  const prefixMaxEnd = buildSpanSearchIndex(spans);
  const paraHits = findIntersectingSpans(spans, prefixMaxEnd, 110, 160);
  assert.deepEqual(
    paraHits.map((s) => s.id),
    ["s2-long", "s4"]
  );
  assert.deepEqual(findIntersectingSpans(spans, prefixMaxEnd, 180, 220), []);

  const flags = [
    { flag: { char_offset: 12 }, globalIdx: 0 },
    { flag: { char_offset: 95 }, globalIdx: 1 },
    { flag: { char_offset: 140 }, globalIdx: 2 },
    { flag: { char_offset: 300 }, globalIdx: 3 },
  ];
  assert.deepEqual(
    findFlagsInRange(flags, 90, 150).map((f) => f.globalIdx),
    [1, 2]
  );
  assert.deepEqual(findFlagsInRange(flags, 150, 299), []);
});

test("Zod v5 schemas validate AI Writing detection, TCA tracking, and extended verify fields", () => {
  const verifyFull = PublicVerifyResponseSchema.safeParse({
    valid: true,
    receipt_code: "VK-TEST5555-AA11",
    numeric_submission_id: 2695599999,
    title: "Uji AI & Filter Lengkap",
    author_name: "Raka",
    faculty: "Ilmu Komputer",
    original_filename: "Skripsi.pdf",
    word_count: 1500,
    char_count: 10200,
    similarity_index_pct: 5,
    unfiltered_similarity_pct: 9,
    excluded_source_count: 1,
    excluded_span_count: 2,
    exclude_quotes: true,
    exclude_bibliography: true,
    exclude_citations: true,
    exclude_abstract: false,
    exclude_small_match_words: 0,
    exclude_small_match_pct: 1,
    internet_sources_pct: 4,
    publications_pct: 2,
    student_papers_pct: 0,
    ai_display_label: "*%",
    deposit_policy: "NO_REPOSITORY",
    sha256_hash: "b".repeat(64),
    submitted_at: "2026-12-10T00:00:00Z",
  });
  assert.equal(verifyFull.success, true);
  assert.equal(verifyFull.data.ai_display_label, "*%");
  assert.equal(verifyFull.data.exclude_citations, true);

  const collusionFull = PeerCollusionListSchema.safeParse([
    {
      submission_a_id: "a",
      submission_a_title: "A",
      submission_a_author: "Mhs A",
      submission_b_id: "b",
      submission_b_title: "B",
      submission_b_author: "Mhs B",
      shared_fingerprints: 18,
      similarity_pct: 64,
      body_overlap_pct: 64,
      matched_word_count: 92,
      sample_shared_phrase: "implementasi sistem informasi",
    },
  ]);
  assert.equal(collusionFull.success, true);
  assert.equal(collusionFull.data[0].matched_word_count, 92);
});

test("O(log S + k) AI span binary search & v3 admin/TCA Zod schemas validate cleanly", () => {
  const aiSpans = [
    { span_id: "ai-1", char_start: 0, char_end: 85 },
    { span_id: "ai-2", char_start: 40, char_end: 240 },
    { span_id: "ai-3", char_start: 300, char_end: 390 },
  ];
  const aiIdx = buildAiSpanSearchIndex(aiSpans);
  const hits = findIntersectingAiSpans(aiSpans, aiIdx, 120, 210);
  assert.deepEqual(
    hits.map((s) => s.span_id),
    ["ai-2"]
  );
  assert.deepEqual(findIntersectingAiSpans(aiSpans, aiIdx, 240, 300), []);

  const validProviders = ProviderConfigListSchema.safeParse([
    {
      provider_code: "copyleaks",
      enabled: true,
      base_url: null,
      key_masked: "****9876",
      email: "integrity@univ-nusantara.ac.id",
      sandbox: true,
      updated_at: "2026-12-10T00:00:00Z",
    },
  ]);
  assert.equal(validProviders.success, true);

  const validOai = OaiRepositoryListSchema.safeParse([
    {
      id: "repo-1",
      name: "ETD UGM",
      domain: "etd.repository.ugm.ac.id",
      oai_base_url: "https://etd.repository.ugm.ac.id/oai",
      software_type: "custom",
      allow_http_fallback: false,
      enabled: true,
      total_indexed_docs: 42,
      last_datestamp: "2026-12-10",
      last_error: null,
      last_synced_at: "2026-12-10T00:00:00Z",
      created_at: "2026-12-10T00:00:00Z",
    },
  ]);
  assert.equal(validOai.success, true);

  const validCatalog = ProviderCatalogListSchema.safeParse([
    {
      provider_code: "openalex",
      display_name: "OpenAlex API",
      category: "scholarly",
      description: "250 juta+ jurnal dan repositori.",
      quota_summary: "Gratis $1/hari",
      is_free_tier: true,
      requires_credit_card: false,
      requires_api_key: true,
      requires_email: false,
      supports_base_url: false,
      supports_webhook_secret: false,
      supports_sandbox: false,
      docs_url: "https://openalex.org/settings/api",
      env_var_name: "VERIKARYA_OPENALEX_API_KEY",
      source: "tenant_db",
      enabled: true,
      key_masked: "****8899",
      email: null,
      base_url: null,
      sandbox: false,
      updated_at: "2026-12-11T00:00:00Z",
    },
  ]);
  assert.equal(validCatalog.success, true);

  const validTcaSync = TcaSyncResponseSchema.safeParse({
    report_id: "rep-1",
    tca_submission_id: "tca-123",
    tca_status: "COMPLETE",
    overall_match_percentage: 14,
    detail: "Sinkronisasi selesai.",
  });
  assert.equal(validTcaSync.success, true);
});

test("Better Auth zero-storage JWT invariant & BYOK unlock/probe schemas validate cleanly", () => {
  const validUnlock = FeatureUnlockSummarySchema.safeParse({
    unlocked_tier_count: 3,
    total_tier_count: 5,
    all_features_unlocked: false,
    active_provider_count: 2,
    tiers: [
      {
        tier_id: "core_free",
        title: "Sovereign Deep v6 Dasar",
        description: "Aktif bawaan",
        unlocked: true,
        is_default: true,
        active_providers: ["doaj"],
        recommended_providers: [],
      },
      {
        tier_id: "web_search",
        title: "Pencarian Web Terbuka",
        description: "Serper/Exa/Tavily",
        unlocked: true,
        is_default: false,
        active_providers: ["serper"],
        recommended_providers: ["serper", "exa", "tavily", "brave"],
      },
    ],
  });
  assert.equal(validUnlock.success, true);

  const validProbe = ProviderProbeResponseSchema.safeParse({
    provider_code: "openalex",
    ok: true,
    status_code: 200,
    latency_ms: 85,
    message: "Koneksi OpenAlex API terverifikasi (HTTP 200).",
  });
  assert.equal(validProbe.success, true);

  // Strict OWASP regression guard: session hook MUST NEVER store JWTs in browser storage
  const sessionHookPath = path.resolve(process.cwd(), "src", "hooks", "useStudioSession.ts");
  const sessionHookSource = fs.readFileSync(sessionHookPath, "utf8");
  assert.equal(
    /sessionStorage\.setItem\s*\(\s*["']verikarya_jwt["']/.test(sessionHookSource),
    false,
    "JWT must never be written to sessionStorage"
  );
  assert.equal(
    /localStorage\.setItem\s*\(\s*["']verikarya_jwt["']/.test(sessionHookSource),
    false,
    "JWT must never be written to localStorage"
  );
  assert.ok(
    sessionHookSource.includes("exchangeBetterAuthSession"),
    "useStudioSession must authenticate through Better Auth HttpOnly cookie exchange"
  );
});
