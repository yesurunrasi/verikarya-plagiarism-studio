import type { z } from "zod";
import {
  AuthTokenResponseSchema,
  CitationAuditListSchema,
  CorpusDocumentListSchema,
  CorpusDocumentSchema,
  DeleteProviderResponseSchema,
  DeleteSubmissionResponseSchema,
  FeatureUnlockSummarySchema,
  FullReportResponseSchema,
  OaiHarvestResultSchema,
  OaiRepositoryListSchema,
  OaiRepositorySchema,
  OaiSeedResultSchema,
  PeerCollusionListSchema,
  ProviderCatalogListSchema,
  ProviderConfigListSchema,
  ProviderConfigSchema,
  ProviderProbeResponseSchema,
  PublicVerifyResponseSchema,
  ScanJobAcceptedSchema,
  SubmissionListSchema,
  TcaEulaAcceptedSchema,
  TcaSimilarityReportSchema,
  TcaSyncResponseSchema,
  TcaViewerUrlResponseSchema,
} from "./schemas";
import { parseApiErrorDetail } from "./studio-utils";
import type {
  AuthTokenResponse,
  CitationAuditDTO,
  CorpusDocumentDTO,
  DepositPolicy,
  EngineMode,
  FeatureUnlockSummaryDTO,
  FullReportResponse,
  InitialScanFilters,
  OaiRepositoryDTO,
  PeerCollusionPairDTO,
  ProviderCatalogItemDTO,
  ProviderConfigDTO,
  ProviderProbeResponseDTO,
  PublicVerifyResponse,
  SourceCategory,
  SubmissionListItem,
  TcaSimilarityReportResponse,
  TcaSyncResponse,
  TcaViewerUrlResponse,
} from "./types";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  payload?: unknown;
  constructor(status: number, message: string, payload?: unknown) {
    super(message);
    this.status = status;
    this.payload = payload;
  }
}

export class ScanStreamAfterAcceptError extends ApiError {
  jobId: string;
  constructor(status: number, message: string, jobId: string) {
    super(status, message);
    this.jobId = jobId;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const data: unknown = await res.json();
    return new ApiError(res.status, parseApiErrorDetail(data, res.status), data);
  } catch {
    return new ApiError(res.status, `Permintaan gagal (HTTP ${res.status}).`);
  }
}

async function apiJson<T>(
  path: string,
  token: string | null,
  schema: z.ZodType<T>,
  init?: RequestInit
): Promise<T> {
  const headers = new Headers(init?.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init?.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    throw await parseError(res);
  }
  const raw: unknown = await res.json();
  const parsed = schema.safeParse(raw);
  if (!parsed.success) {
    throw new ApiError(502, "Format respons server tidak sesuai kontrak skema VeriKarya.");
  }
  return parsed.data;
}

export async function exchangeBetterAuthSession(): Promise<AuthTokenResponse | null> {
  const res = await fetch("/api/auth/session-exchange", {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
  });
  if (res.status === 401) {
    return null;
  }
  if (!res.ok) {
    throw await parseError(res);
  }
  const raw: unknown = await res.json();
  const parsed = AuthTokenResponseSchema.safeParse(raw);
  if (!parsed.success) {
    throw new ApiError(502, "Format respons sesi Better Auth tidak valid.");
  }
  return parsed.data;
}

export async function issueDemoSession(role: "instructor" | "student"): Promise<AuthTokenResponse> {
  return apiJson(`/auth/demo-session?role=${role}`, null, AuthTokenResponseSchema, {
    method: "POST",
  });
}

export async function loginWithPassword(
  email: string,
  password: string
): Promise<AuthTokenResponse> {
  return apiJson("/auth/login", null, AuthTokenResponseSchema, {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function registerAccount(payload: {
  email: string;
  full_name: string;
  password: string;
  tenant_slug: string;
}): Promise<AuthTokenResponse> {
  return apiJson("/auth/register", null, AuthTokenResponseSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function logoutSession(token: string): Promise<void> {
  try {
    await fetch(`${API_BASE}/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    // Best-effort revocation; local session still clears unconditionally
  }
}

export async function fetchSubmissions(token: string): Promise<SubmissionListItem[]> {
  return apiJson("/submissions", token, SubmissionListSchema);
}

export async function fetchReport(token: string, reportId: string): Promise<FullReportResponse> {
  return apiJson(`/reports/${encodeURIComponent(reportId)}`, token, FullReportResponseSchema);
}

export async function rescanReport(token: string, reportId: string): Promise<FullReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/rescan`,
    token,
    FullReportResponseSchema,
    { method: "POST" }
  );
}

export async function fetchTcaSimilarityReport(
  token: string,
  reportId: string
): Promise<TcaSimilarityReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/tca-format`,
    token,
    TcaSimilarityReportSchema
  );
}

export async function updateReportFilters(
  token: string,
  reportId: string,
  patch: Partial<{
    exclude_quotes: boolean;
    exclude_bibliography: boolean;
    exclude_citations: boolean;
    exclude_abstract: boolean;
    exclude_small_match_words: number;
    exclude_small_match_pct: number;
  }>
): Promise<FullReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/filters`,
    token,
    FullReportResponseSchema,
    {
      method: "PATCH",
      body: JSON.stringify(patch),
    }
  );
}

export async function excludeReportSource(
  token: string,
  reportId: string,
  sourceId: string,
  reason: string
): Promise<FullReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/sources/${encodeURIComponent(sourceId)}/exclude`,
    token,
    FullReportResponseSchema,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    }
  );
}

export async function restoreReportSource(
  token: string,
  reportId: string,
  sourceId: string
): Promise<FullReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/sources/${encodeURIComponent(sourceId)}/exclude`,
    token,
    FullReportResponseSchema,
    { method: "DELETE" }
  );
}

export async function excludeReportSpan(
  token: string,
  reportId: string,
  spanId: string,
  reason: string
): Promise<FullReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/spans/${encodeURIComponent(spanId)}/exclude`,
    token,
    FullReportResponseSchema,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    }
  );
}

export async function restoreReportSpan(
  token: string,
  reportId: string,
  spanId: string
): Promise<FullReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/spans/${encodeURIComponent(spanId)}/exclude`,
    token,
    FullReportResponseSchema,
    { method: "DELETE" }
  );
}

export async function restoreAllReportExclusions(
  token: string,
  reportId: string
): Promise<FullReportResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/exclusions/restore-all`,
    token,
    FullReportResponseSchema,
    { method: "POST" }
  );
}

export async function reverifyCitations(
  token: string,
  reportId: string
): Promise<CitationAuditDTO[]> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/citations/reverify`,
    token,
    CitationAuditListSchema,
    { method: "POST" }
  );
}

export async function fetchCorpusDocuments(token: string): Promise<CorpusDocumentDTO[]> {
  return apiJson("/corpus", token, CorpusDocumentListSchema);
}

export async function createCorpusDocument(
  token: string,
  payload: {
    title: string;
    domain: string;
    source_category: SourceCategory;
    source_url?: string | null;
    full_text: string;
  }
): Promise<CorpusDocumentDTO> {
  return apiJson("/corpus", token, CorpusDocumentSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function deleteCorpusDocument(
  token: string,
  corpusId: string
): Promise<{ status: string }> {
  return apiJson(
    `/corpus/${encodeURIComponent(corpusId)}`,
    token,
    DeleteSubmissionResponseSchema,
    { method: "DELETE" }
  );
}

export async function fetchPeerCollusionMatrix(
  token: string,
  minSimilarityPct = 15
): Promise<PeerCollusionPairDTO[]> {
  return apiJson(
    `/submissions/collusion?min_similarity_pct=${encodeURIComponent(String(minSimilarityPct))}`,
    token,
    PeerCollusionListSchema
  );
}

export async function uploadDocumentFile(
  token: string,
  file: File,
  depositPolicy: DepositPolicy,
  faculty: string,
  title = ""
): Promise<FullReportResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("deposit_policy", depositPolicy);
  form.append("faculty", faculty);
  if (title.trim()) {
    form.append("title", title.trim());
  }
  return apiJson("/submissions", token, FullReportResponseSchema, {
    method: "POST",
    body: form,
  });
}

export async function submitTextDocument(
  token: string,
  payload: {
    title: string;
    filename: string;
    faculty: string;
    text_content: string;
    deposit_policy: DepositPolicy;
  }
): Promise<FullReportResponse> {
  return apiJson("/submissions/text", token, FullReportResponseSchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function deleteSubmissionPermanently(
  token: string,
  submissionId: string
): Promise<{ status: string }> {
  return apiJson(
    `/submissions/${encodeURIComponent(submissionId)}`,
    token,
    DeleteSubmissionResponseSchema,
    { method: "DELETE" }
  );
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  try {
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
  } finally {
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  }
}

async function streamScanJobToReport(
  token: string,
  jobId: string,
  onStage: (stageIdx: number) => void,
  signal?: AbortSignal
): Promise<FullReportResponse> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/submissions/jobs/${encodeURIComponent(jobId)}/events`, {
      headers: { Authorization: `Bearer ${token}`, Accept: "text/event-stream" },
      cache: "no-store",
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ScanStreamAfterAcceptError(
      502,
      "Koneksi pemantauan progres terputus; naskah sudah diterima server. Muat ulang daftar naskah beberapa saat lagi.",
      jobId
    );
  }
  if (!res.ok) {
    const parsedErr = await parseError(res);
    throw new ScanStreamAfterAcceptError(parsedErr.status, parsedErr.message, jobId);
  }
  if (!res.body) {
    throw new ScanStreamAfterAcceptError(
      502,
      "Stream progres pemindaian tidak tersedia setelah pekerjaan diterima.",
      jobId
    );
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completedReportId: string | null = null;

  const processBlock = (rawBlock: string) => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of rawBlock.split("\n")) {
      if (line.startsWith(":")) continue; // SSE keepalive comment
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
    } catch {
      return;
    }
    if (eventName === "stage" && typeof parsed.stage_idx === "number") {
      onStage(parsed.stage_idx);
    } else if (eventName === "complete" && typeof parsed.report_id === "string") {
      onStage(3);
      completedReportId = parsed.report_id;
    } else if (eventName === "error") {
      const msg =
        typeof parsed.detail === "string" && parsed.detail
          ? parsed.detail
          : "Pemindaian naskah gagal diproses.";
      throw new ScanStreamAfterAcceptError(500, msg, jobId);
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let sepIdx = buffer.indexOf("\n\n");
      while (sepIdx >= 0) {
        const block = buffer.slice(0, sepIdx).trim();
        buffer = buffer.slice(sepIdx + 2);
        if (block) processBlock(block);
        sepIdx = buffer.indexOf("\n\n");
      }
    }
    if (buffer.trim()) processBlock(buffer.trim());
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    if (err instanceof ScanStreamAfterAcceptError) throw err;
    throw new ScanStreamAfterAcceptError(
      502,
      "Stream progres terputus; naskah tetap diproses di server. Periksa daftar naskah beberapa saat lagi.",
      jobId
    );
  } finally {
    reader.releaseLock();
  }

  if (!completedReportId) {
    throw new ScanStreamAfterAcceptError(
      502,
      "Stream pemindaian berhenti sebelum laporan selesai. Periksa daftar naskah beberapa saat lagi.",
      jobId
    );
  }
  return fetchReport(token, completedReportId);
}

export async function uploadDocumentFileWithProgress(
  token: string,
  file: File,
  depositPolicy: DepositPolicy,
  faculty: string,
  title: string,
  onStage: (stageIdx: number) => void,
  signal?: AbortSignal,
  options?: {
    engineMode?: EngineMode;
    initialFilters?: InitialScanFilters;
    batchId?: string;
  }
): Promise<FullReportResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("deposit_policy", depositPolicy);
  form.append("faculty", faculty);
  if (title.trim()) {
    form.append("title", title.trim());
  }
  if (options?.engineMode) {
    form.append("engine_mode", options.engineMode);
  }
  if (options?.initialFilters) {
    form.append("initial_filters_json", JSON.stringify(options.initialFilters));
  }
  if (options?.batchId) {
    form.append("batch_id", options.batchId);
  }
  const idemKey =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const accepted = await apiJson("/submissions/async", token, ScanJobAcceptedSchema, {
    method: "POST",
    headers: { "Idempotency-Key": idemKey },
    body: form,
    signal,
  });
  return streamScanJobToReport(token, accepted.job_id, onStage, signal);
}

export async function submitTextDocumentWithProgress(
  token: string,
  payload: {
    title: string;
    filename: string;
    faculty: string;
    text_content: string;
    deposit_policy: DepositPolicy;
  },
  onStage: (stageIdx: number) => void,
  signal?: AbortSignal,
  options?: {
    engineMode?: EngineMode;
    initialFilters?: InitialScanFilters;
  }
): Promise<FullReportResponse> {
  const params = new URLSearchParams();
  if (options?.engineMode) params.set("engine_mode", options.engineMode);
  if (options?.initialFilters) {
    params.set("initial_filters_json", JSON.stringify(options.initialFilters));
  }
  const qs = params.toString() ? `?${params.toString()}` : "";
  const idemKey =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const accepted = await apiJson(`/submissions/text/async${qs}`, token, ScanJobAcceptedSchema, {
    method: "POST",
    headers: { "Idempotency-Key": idemKey },
    body: JSON.stringify(payload),
    signal,
  });
  return streamScanJobToReport(token, accepted.job_id, onStage, signal);
}

export async function rescanReportWithProgress(
  token: string,
  reportId: string,
  onStage: (stageIdx: number) => void,
  signal?: AbortSignal
): Promise<FullReportResponse> {
  const accepted = await apiJson(
    `/reports/${encodeURIComponent(reportId)}/rescan/async`,
    token,
    ScanJobAcceptedSchema,
    { method: "POST", signal }
  );
  return streamScanJobToReport(token, accepted.job_id, onStage, signal);
}

export async function syncReportWithTca(
  token: string,
  reportId: string
): Promise<TcaSyncResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/tca/sync`,
    token,
    TcaSyncResponseSchema,
    { method: "POST" }
  );
}

export async function acceptTcaEula(
  token: string,
  reportId: string,
  eulaVersion: string
): Promise<{ status: string; eula_version: string }> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/tca/accept-eula`,
    token,
    TcaEulaAcceptedSchema,
    {
      method: "POST",
      body: JSON.stringify({ eula_version: eulaVersion }),
    }
  );
}

export async function fetchTcaViewerUrl(
  token: string,
  reportId: string
): Promise<TcaViewerUrlResponse> {
  return apiJson(
    `/reports/${encodeURIComponent(reportId)}/tca/viewer-url`,
    token,
    TcaViewerUrlResponseSchema,
    { method: "POST" }
  );
}

export async function fetchTenantProviders(token: string): Promise<ProviderConfigDTO[]> {
  return apiJson("/admin/providers", token, ProviderConfigListSchema);
}

export async function fetchProviderCatalog(token: string): Promise<ProviderCatalogItemDTO[]> {
  return apiJson("/admin/providers/catalog", token, ProviderCatalogListSchema);
}

export async function fetchProviderUnlockStatus(token: string): Promise<FeatureUnlockSummaryDTO> {
  return apiJson("/admin/providers/unlock-status", token, FeatureUnlockSummarySchema);
}

export async function testTenantProvider(
  token: string,
  providerCode: string
): Promise<ProviderProbeResponseDTO> {
  return apiJson(
    `/admin/providers/${encodeURIComponent(providerCode)}/test`,
    token,
    ProviderProbeResponseSchema,
    { method: "POST" }
  );
}

export async function upsertTenantProvider(
  token: string,
  providerCode: string,
  payload: {
    enabled: boolean;
    api_key?: string;
    email?: string | null;
    base_url?: string | null;
    webhook_secret?: string | null;
    sandbox?: boolean;
  }
): Promise<ProviderConfigDTO> {
  return apiJson(
    `/admin/providers/${encodeURIComponent(providerCode)}`,
    token,
    ProviderConfigSchema,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function deleteTenantProvider(
  token: string,
  providerCode: string
): Promise<{ deleted: boolean; provider_code: string }> {
  return apiJson(
    `/admin/providers/${encodeURIComponent(providerCode)}`,
    token,
    DeleteProviderResponseSchema,
    { method: "DELETE" }
  );
}

export async function fetchOaiRepositories(token: string): Promise<OaiRepositoryDTO[]> {
  return apiJson("/admin/oai-repositories", token, OaiRepositoryListSchema);
}

export async function registerOaiRepository(
  token: string,
  payload: {
    name: string;
    oai_base_url: string;
    software_type: string;
    allow_http_fallback?: boolean;
    verify_identify?: boolean;
  }
): Promise<OaiRepositoryDTO> {
  return apiJson("/admin/oai-repositories", token, OaiRepositorySchema, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function seedIndonesiaOaiRepositories(
  token: string
): Promise<{ inserted: number; total_seeds: number }> {
  return apiJson("/admin/oai-repositories/seed-indonesia", token, OaiSeedResultSchema, {
    method: "POST",
  });
}

export async function harvestOaiRepository(
  token: string,
  repoId: string,
  maxRecords = 50
): Promise<{
  repo_id: string;
  harvested_count: number;
  total_indexed_docs: number;
  status: string;
}> {
  return apiJson(
    `/admin/oai-repositories/${encodeURIComponent(repoId)}/harvest?max_records=${maxRecords}`,
    token,
    OaiHarvestResultSchema,
    { method: "POST" }
  );
}

export async function downloadBinaryExport(
  token: string,
  path: string,
  fallbackFilename: string
): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok) {
    throw await parseError(res);
  }
  const blob = await res.blob();
  const disp = res.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="([^"]+)"/i);
  const filename = match ? match[1] : fallbackFilename;
  triggerBlobDownload(blob, filename);
}

export async function fetchPublicReceiptVerification(
  code: string,
  signal?: AbortSignal
): Promise<PublicVerifyResponse> {
  return apiJson(`/verify/${encodeURIComponent(code)}`, null, PublicVerifyResponseSchema, {
    signal,
  });
}
