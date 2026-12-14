"use client";

import React, { useEffect, useRef, useState } from "react";
import { Database, RefreshCw, ShieldAlert, Trash2, UploadCloud } from "lucide-react";
import type {
  CorpusDocumentDTO,
  DepositPolicy,
  EngineMode,
  FullReportResponse,
  InitialScanFilters,
  OaiRepositoryDTO,
  PeerCollusionPairDTO,
  ProviderConfigDTO,
  SourceCategory,
} from "../lib/types";
import { AdminIntegrationsCard } from "./AdminIntegrationsCard";

const MAX_BATCH_FILES = 10;
const MAX_SINGLE_FILE_BYTES = 50 * 1024 * 1024;

interface UploadPolicyDeskProps {
  activeReport: FullReportResponse | null;
  scanning: boolean;
  scanStageIdx: number;
  canMutateReport: boolean;
  corpusDocs: CorpusDocumentDTO[];
  collusionPairs: PeerCollusionPairDTO[];
  oaiRepos: OaiRepositoryDTO[];
  providers: ProviderConfigDTO[];
  loadingCorpus: boolean;
  onRefreshCorpusAndCollusion: () => Promise<void>;
  onSeedIndonesiaOai: () => Promise<void>;
  onRegisterOaiRepo: (payload: {
    name: string;
    oai_base_url: string;
    software_type: string;
    verify_identify: boolean;
  }) => Promise<void>;
  onHarvestOaiRepo: (repoId: string) => Promise<void>;
  onSaveProviderConfig: (
    providerCode: string,
    payload: {
      enabled: boolean;
      api_key?: string;
      email?: string | null;
      webhook_secret?: string | null;
      sandbox?: boolean;
    }
  ) => Promise<void>;
  onCreateCorpus: (payload: {
    title: string;
    domain: string;
    source_category: SourceCategory;
    full_text: string;
  }) => Promise<void>;
  onDeleteCorpus: (corpusId: string) => Promise<void>;
  onUploadFile: (
    file: File,
    policy: DepositPolicy,
    faculty: string,
    title: string,
    options?: {
      engineMode?: EngineMode;
      initialFilters?: InitialScanFilters;
      batchId?: string;
    }
  ) => Promise<void>;
  onUploadBatchFiles: (
    files: File[],
    policy: DepositPolicy,
    faculty: string,
    options?: {
      engineMode?: EngineMode;
      initialFilters?: InitialScanFilters;
    }
  ) => Promise<void>;
  onSubmitText: (
    payload: {
      title: string;
      filename: string;
      faculty: string;
      text_content: string;
      deposit_policy: DepositPolicy;
    },
    options?: {
      engineMode?: EngineMode;
      initialFilters?: InitialScanFilters;
    }
  ) => Promise<void>;
  onDeleteActiveSubmission: () => Promise<void>;
}

const PIPELINE_STAGES = [
  { id: "s0", title: "Tahap 0", label: "Forensik & Zonasi" },
  { id: "s1", title: "Tahap 1", label: "Pencarian 3 Korpus" },
  { id: "s2", title: "Tahap 2", label: "Penyelarasan L0-L2" },
  { id: "s3", title: "Tahap 3", label: "Interval-Union & DOI" },
] as const;

const SAMPLE_PASTE_TEXT =
  "Abstrak\n" +
  "Pendekatan berbasis k-gram dan algoritma Winnowing secara konsisten mampu mendeteksi salinan leksikal lintas dokumen secara deterministik dengan kompleksitas komputasi yang tetap terjaga pada skala repositori kampus. " +
  "Penelitian ini mengevaluasi akurasi deteksi kemiripan dokumen berbahasa Indonesia menggunakan penyatuan interval karakter.\n\n" +
  "Daftar Pustaka\n" +
  "Schleimer, S., Wilkerson, D. S., & Aiken, A. (2003). Winnowing: Local Algorithms for Document Fingerprinting. ACM SIGMOD. DOI: 10.1145/872757.872770\n";

export function UploadPolicyDesk({
  activeReport,
  scanning,
  scanStageIdx,
  canMutateReport,
  corpusDocs,
  collusionPairs,
  oaiRepos,
  providers,
  loadingCorpus,
  onRefreshCorpusAndCollusion,
  onSeedIndonesiaOai,
  onRegisterOaiRepo,
  onHarvestOaiRepo,
  onSaveProviderConfig,
  onCreateCorpus,
  onDeleteCorpus,
  onUploadFile,
  onUploadBatchFiles,
  onSubmitText,
  onDeleteActiveSubmission,
}: UploadPolicyDeskProps) {
  const [policy, setPolicy] = useState<DepositPolicy>("NO_REPOSITORY");
  const [engineMode, setEngineMode] = useState<EngineMode>("verikarya_sovereign_v6");
  const [preExcludeQuotes, setPreExcludeQuotes] = useState(false);
  const [preExcludeBib, setPreExcludeBib] = useState(false);
  const [preExcludeCitations, setPreExcludeCitations] = useState(false);
  const [preExcludeAbstract, setPreExcludeAbstract] = useState(false);
  const [preSmallWords, setPreSmallWords] = useState(0);
  const [faculty, setFaculty] = useState("Fakultas Ilmu Komputer, Universitas Nusantara");
  const [title, setTitle] = useState("Draft_Proposal_Deteksi_Plagiarisme_2026");
  const [textContent, setTextContent] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [fileError, setFileError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const selectedFile = selectedFiles.length === 1 ? selectedFiles[0] : null;

  // Institutional corpus form state
  const [corpusTitle, setCorpusTitle] = useState("");
  const [corpusDomain, setCorpusDomain] = useState("repository.univ-nusantara.ac.id");
  const [corpusCat, setCorpusCat] = useState<SourceCategory>("STUDENT_PAPER");
  const [corpusText, setCorpusText] = useState("");

  // 2-Second Asymmetric Hold-to-Delete state
  const [holdPct, setHoldPct] = useState(0);
  const [holding, setHolding] = useState(false);
  const rafRef = useRef<number | null>(null);
  const startRef = useRef<number>(0);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, []);

  const wordCount = textContent.trim().split(/\s+/).filter(Boolean).length;

  const stopHold = () => {
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    rafRef.current = null;
    setHolding(false);
    setHoldPct(0);
  };

  const startHold = () => {
    if (!activeReport || rafRef.current !== null) return;
    setHolding(true);
    startRef.current = performance.now();
    const step = (now: number) => {
      const pct = Math.min(100, ((now - startRef.current) / 2000) * 100);
      setHoldPct(pct);
      if (pct >= 100) {
        stopHold();
        void onDeleteActiveSubmission();
        return;
      }
      rafRef.current = requestAnimationFrame(step);
    };
    rafRef.current = requestAnimationFrame(step);
  };

  const handleFilesPick = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setFileError(null);
    const picked = Array.from(fileList).slice(0, MAX_BATCH_FILES);
    const oversized = picked.find((f) => f.size > MAX_SINGLE_FILE_BYTES);
    if (oversized) {
      setFileError(`Berkas "${oversized.name}" melebihi batas 50 MB per berkas.`);
      return;
    }
    if (fileList.length > MAX_BATCH_FILES) {
      setFileError(`Maksimal ${MAX_BATCH_FILES} berkas per batch; ${MAX_BATCH_FILES} pertama dipilih.`);
    }
    setSelectedFiles(picked);
    if (picked.length === 1) {
      setTitle(picked[0].name.replace(/\.(pdf|docx|txt|md)$/i, ""));
    }
  };

  const buildInitialFilters = (): InitialScanFilters => ({
    exclude_quotes: preExcludeQuotes,
    exclude_bibliography: preExcludeBib,
    exclude_citations: preExcludeCitations,
    exclude_abstract: preExcludeAbstract,
    exclude_small_match_words: preSmallWords,
  });

  const handleSubmit = async () => {
    const opts = {
      engineMode,
      initialFilters: buildInitialFilters(),
    };
    if (selectedFiles.length > 1) {
      await onUploadBatchFiles(selectedFiles, policy, faculty, opts);
      setSelectedFiles([]);
      return;
    }
    if (selectedFile) {
      await onUploadFile(selectedFile, policy, faculty, title.trim(), opts);
      setSelectedFiles([]);
      return;
    }
    if (wordCount < 10) return;
    await onSubmitText(
      {
        title: title.trim() || "Naskah Ilmiah Baru",
        filename: `${(title.trim() || "Naskah_Ilmiah").replace(/\s+/g, "_")}.txt`,
        faculty,
        text_content: textContent,
        deposit_policy: policy,
      },
      opts
    );
  };

  const handleAddCorpus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (corpusTitle.trim().length < 3 || corpusText.trim().length < 30) return;
    await onCreateCorpus({
      title: corpusTitle.trim(),
      domain: corpusDomain.trim() || "repository.kampus.ac.id",
      source_category: corpusCat,
      full_text: corpusText.trim(),
    });
    setCorpusTitle("");
    setCorpusText("");
  };

  return (
    <div className="page-scroll-view">
      <div className="page-container">
        <div className="page-head">
          <div>
            <h1 className="page-title">Unggah Naskah &amp; Kebijakan Repositori</h1>
            <p className="page-desc">
              Pindai berkas PDF, DOCX, TXT, atau Markdown secara langsung terhadap tiga korpus
              (Publikasi Ilmiah, Internet/OpenAlex/Crossref/Wikipedia, dan Repositori Kampus) serta
              kelola korpus institusi dan deteksi kolusi.
            </p>
          </div>
        </div>

        <div className="split-desk">
          <div>
            <h2 style={{ margin: "0 0 12px", fontSize: "0.9375rem", fontWeight: 700 }}>
              Pemindai Berkas &amp; Teks Langsung
            </h2>
            <div
              className="dropzone"
              style={
                dragOver
                  ? { borderColor: "var(--accent)", background: "var(--accent-wash)" }
                  : undefined
              }
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                handleFilesPick(e.dataTransfer.files);
              }}
            >
              <UploadCloud size={28} strokeWidth={1.75} color="var(--accent)" />
              <div style={{ fontWeight: 600 }}>
                {selectedFiles.length > 1
                  ? `${selectedFiles.length} berkas siap dipindai berurutan (Batch)`
                  : selectedFile
                  ? `Berkas siap dipindai: ${selectedFile.name}`
                  : "Tarik 1 hingga 10 berkas PDF, DOCX, TXT, atau MD ke sini"}
              </div>
              <div style={{ fontSize: "0.78125rem", color: "var(--ink-secondary)" }}>
                Maksimal 50 MB per berkas (hingga 10 berkas batch). Validasi tanda tangan biner &amp;
                teks mikro otomatis mencegah unggahan manipulatif.
              </div>
              {fileError && (
                <div style={{ fontSize: "0.75rem", color: "var(--status-danger)" }} role="alert">
                  {fileError}
                </div>
              )}
              <div
                style={{
                  display: "flex",
                  gap: 8,
                  flexWrap: "wrap",
                  justifyContent: "center",
                  marginTop: 6,
                }}
              >
                <label className="btn btn-secondary" htmlFor="real-file-upload">
                  Pilih Berkas (Maks. 10)
                </label>
                <input
                  id="real-file-upload"
                  type="file"
                  multiple
                  accept=".pdf,.docx,.txt,.md"
                  className="sr-only"
                  onChange={(e) => handleFilesPick(e.target.files)}
                />
                {selectedFiles.length > 0 && (
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => {
                      setSelectedFiles([]);
                      setFileError(null);
                    }}
                  >
                    Batalkan Berkas
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => {
                    setSelectedFiles([]);
                    setFileError(null);
                    setTextContent(SAMPLE_PASTE_TEXT);
                  }}
                >
                  Isi Contoh Abstrak
                </button>
              </div>
            </div>

            {scanning && scanStageIdx >= 0 && (
              <div className="scan-pipeline-bar" role="status" aria-live="polite">
                <div style={{ fontSize: "0.78125rem", fontWeight: 600, color: "var(--accent)" }}>
                  Pipeline Pemindaian 4-Tahap Sedang Berjalan...
                </div>
                <div className="scan-stage-grid">
                  {PIPELINE_STAGES.map((st, idx) => {
                    const cls =
                      idx < scanStageIdx
                        ? "is-done"
                        : idx === scanStageIdx
                        ? "is-active"
                        : "";
                    return (
                      <div key={st.id} className={`scan-stage-item ${cls}`}>
                        <span className="mono">{st.title}</span>
                        <span>{st.label}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            <div style={{ marginTop: 18, display: "flex", flexDirection: "column", gap: 10 }}>
              <label htmlFor="upload-title-input" style={{ fontSize: "0.8125rem", fontWeight: 600 }}>
                Judul Naskah &amp; Unit Institusi
              </label>
              <input
                id="upload-title-input"
                type="text"
                className="text-input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Judul karya ilmiah"
              />
              <input
                type="text"
                className="text-input"
                value={faculty}
                onChange={(e) => setFaculty(e.target.value)}
                placeholder="Fakultas / Institusi"
                aria-label="Fakultas atau Institusi"
              />

              {selectedFiles.length === 0 && (
                <>
                  <label
                    htmlFor="paste-scan-area"
                    style={{ fontSize: "0.8125rem", fontWeight: 600 }}
                  >
                    Atau tempel teks naskah (minimal 10 kata)
                  </label>
                  <textarea
                    id="paste-scan-area"
                    className="paste-area"
                    value={textContent}
                    onChange={(e) => setTextContent(e.target.value)}
                    placeholder="Tempel paragraf naskah beserta Daftar Pustaka di sini..."
                  />
                </>
              )}

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 12,
                }}
              >
                <span className="tabular" style={{ fontSize: "0.75rem", color: "var(--ink-muted)" }}>
                  {selectedFiles.length > 1
                    ? `${selectedFiles.length} berkas dipilih`
                    : selectedFile
                    ? `${(selectedFile.size / 1024).toFixed(1)} KB`
                    : `${wordCount.toLocaleString("id-ID")} kata`}
                </span>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={scanning || (selectedFiles.length === 0 && wordCount < 10)}
                  onClick={() => void handleSubmit()}
                >
                  {scanning
                    ? "Memindai 3 Korpus..."
                    : selectedFiles.length > 1
                    ? `Pindai ${selectedFiles.length} Berkas`
                    : "Pindai Naskah Sekarang"}
                </button>
              </div>
            </div>
          </div>

          <div>
            <h2 style={{ margin: "0 0 12px", fontSize: "0.9375rem", fontWeight: 700 }}>
              Kebijakan Penyimpanan Repositori
            </h2>
            <div role="radiogroup" aria-label="Pilih mode penyimpanan repositori">
              <label className={`policy-option${policy === "NO_REPOSITORY" ? " selected" : ""}`}>
                <input
                  type="radio"
                  name="deposit-policy"
                  checked={policy === "NO_REPOSITORY"}
                  onChange={() => setPolicy("NO_REPOSITORY")}
                />
                <div>
                  <div style={{ fontWeight: 600, fontSize: "0.84375rem" }}>
                    No Repository (Bawaan Aman)
                  </div>
                  <div
                    style={{ fontSize: "0.78125rem", color: "var(--ink-secondary)", marginTop: 2 }}
                  >
                    Naskah tidak diindeks ke repositori kampus sehingga revisi berikutnya tidak
                    memicu swa-plagiarisme terhadap karya sendiri.
                  </div>
                </div>
              </label>

              <label
                className={`policy-option${policy === "INSTITUTION_ONLY" ? " selected" : ""}`}
              >
                <input
                  type="radio"
                  name="deposit-policy"
                  checked={policy === "INSTITUTION_ONLY"}
                  onChange={() => setPolicy("INSTITUTION_ONLY")}
                />
                <div>
                  <div style={{ fontWeight: 600, fontSize: "0.84375rem" }}>
                    Repositori Khusus Institusi
                  </div>
                  <div
                    style={{ fontSize: "0.78125rem", color: "var(--ink-secondary)", marginTop: 2 }}
                  >
                    Indeks sidik jari Winnowing terisolasi per institusi (tenant) untuk mendeteksi
                    kesamaan antar tugas akhir mahasiswa.
                  </div>
                </div>
              </label>
            </div>

            <div
              style={{
                marginTop: 18,
                paddingTop: 16,
                borderTop: "1px solid var(--border-hairline)",
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              <label htmlFor="engine-mode-select" style={{ fontSize: "0.84375rem", fontWeight: 600 }}>
                Mesin Pemindai (3-Engine Adaptive Precision)
              </label>
              <select
                id="engine-mode-select"
                className="text-input"
                value={engineMode}
                onChange={(e) => setEngineMode(e.target.value as EngineMode)}
              >
                <option value="verikarya_sovereign_v6">
                  Sovereign Deep v6 (Lokal + OAI-PMH + 10 Korpus OA + Brave/Exa)
                </option>
                <option value="copyleaks_v3">Copyleaks API v3 (Konektor Pro Kampus)</option>
                <option value="drillbit_v1">DrillBit API v1 (Konektor Pro Kampus)</option>
                <option value="turnitin_tca_v1">Turnitin Core API v1 (Lisensi Resmi)</option>
              </select>

              <div style={{ fontSize: "0.8125rem", fontWeight: 600, marginTop: 4 }}>
                Preset Filter Pra-Pindai (Opsional)
              </div>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
                  gap: 6,
                  fontSize: "0.78125rem",
                }}
              >
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <input
                    type="checkbox"
                    checked={preExcludeQuotes}
                    onChange={(e) => setPreExcludeQuotes(e.target.checked)}
                  />
                  <span>Kecualikan Kutipan</span>
                </label>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <input
                    type="checkbox"
                    checked={preExcludeBib}
                    onChange={(e) => setPreExcludeBib(e.target.checked)}
                  />
                  <span>Kecualikan Daftar Pustaka</span>
                </label>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <input
                    type="checkbox"
                    checked={preExcludeCitations}
                    onChange={(e) => setPreExcludeCitations(e.target.checked)}
                  />
                  <span>Kecualikan Sitasi</span>
                </label>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <input
                    type="checkbox"
                    checked={preExcludeAbstract}
                    onChange={(e) => setPreExcludeAbstract(e.target.checked)}
                  />
                  <span>Kecualikan Abstrak</span>
                </label>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.78125rem" }}>
                <label htmlFor="pre-small-words">Abaikan kecocokan &lt; N kata:</label>
                <input
                  id="pre-small-words"
                  type="number"
                  min={0}
                  max={40}
                  className="text-input"
                  style={{ width: 72, padding: "4px 8px" }}
                  value={preSmallWords}
                  onChange={(e) => setPreSmallWords(Math.max(0, Math.min(40, Number(e.target.value) || 0)))}
                />
              </div>
            </div>

            <div
              style={{
                marginTop: 24,
                paddingTop: 20,
                borderTop: "1px solid var(--border-hairline)",
              }}
            >
              <h3 style={{ margin: "0 0 4px", fontSize: "0.84375rem", fontWeight: 600 }}>
                Hak Penghapusan Permanen (UU PDP Pasal 8)
              </h3>
              <p
                style={{ margin: "0 0 12px", fontSize: "0.78125rem", color: "var(--ink-secondary)" }}
              >
                {activeReport
                  ? `Menghapus permanen "${activeReport.original_filename}", seluruh span kecocokan, berkas fisik, dan indeks repositori terkait. Tahan 2 detik penuh.`
                  : "Pilih naskah aktif terlebih dahulu untuk menghapusnya secara permanen."}
              </p>
              <button
                type="button"
                className="hold-btn"
                disabled={!activeReport || scanning}
                onPointerDown={startHold}
                onPointerUp={stopHold}
                onPointerLeave={stopHold}
                onPointerCancel={stopHold}
                onKeyDown={(e) => {
                  if ((e.key === " " || e.key === "Enter") && !e.repeat) {
                    e.preventDefault();
                    startHold();
                  }
                }}
                onKeyUp={(e) => {
                  if (e.key === " " || e.key === "Enter") stopHold();
                }}
              >
                <span className="hold-fill" style={{ width: `${holdPct.toFixed(1)}%` }} />
                <span style={{ position: "relative", zIndex: 1 }}>
                  {holding
                    ? "Terus tahan untuk mengonfirmasi..."
                    : "Tahan 2 Detik untuk Hapus Permanen"}
                </span>
              </button>
            </div>
          </div>
        </div>

        {/* Institutional Corpus Manager & Peer Collusion Matrix */}
        <div className="admin-desk-grid">
          <section className="admin-panel-card" aria-label="Pengelola Korpus Referensi Institusi">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <Database size={16} color="var(--accent)" />
                <h2 style={{ margin: 0, fontSize: "0.9375rem", fontWeight: 700 }}>
                  Korpus Referensi Institusi ({corpusDocs.length})
                </h2>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={loadingCorpus}
                onClick={() => void onRefreshCorpusAndCollusion()}
              >
                <RefreshCw size={13} />
                <span>Segarkan</span>
              </button>
            </div>

            {canMutateReport && (
              <form
                onSubmit={(e) => void handleAddCorpus(e)}
                style={{ display: "flex", flexDirection: "column", gap: 8 }}
              >
                <input
                  type="text"
                  className="text-input"
                  value={corpusTitle}
                  onChange={(e) => setCorpusTitle(e.target.value)}
                  placeholder="Judul dokumen referensi institusi..."
                  aria-label="Judul dokumen korpus"
                />
                <div style={{ display: "flex", gap: 8 }}>
                  <input
                    type="text"
                    className="text-input"
                    style={{ flex: 1 }}
                    value={corpusDomain}
                    onChange={(e) => setCorpusDomain(e.target.value)}
                    placeholder="Domain repositori"
                    aria-label="Domain dokumen korpus"
                  />
                  <select
                    className="text-input"
                    value={corpusCat}
                    onChange={(e) => setCorpusCat(e.target.value as SourceCategory)}
                    aria-label="Kategori korpus"
                  >
                    <option value="STUDENT_PAPER">Student Paper</option>
                    <option value="PUBLICATION">Publication</option>
                    <option value="INTERNET">Internet</option>
                  </select>
                </div>
                <textarea
                  className="paste-area"
                  style={{ minHeight: 74 }}
                  value={corpusText}
                  onChange={(e) => setCorpusText(e.target.value)}
                  placeholder="Tempel teks referensi (min. 30 karakter) untuk diindeks ke korpus tenant..."
                />
                <button
                  type="submit"
                  className="btn btn-secondary btn-sm"
                  disabled={
                    scanning || corpusTitle.trim().length < 3 || corpusText.trim().length < 30
                  }
                  style={{ alignSelf: "flex-start" }}
                >
                  Indeks ke Korpus Kampus
                </button>
              </form>
            )}

            <div style={{ maxHeight: 240, overflowY: "auto" }}>
              {corpusDocs.length === 0 ? (
                <div style={{ fontSize: "0.78125rem", color: "var(--ink-muted)" }}>
                  {loadingCorpus ? "Memuat indeks korpus..." : "Belum ada dokumen korpus terdaftar."}
                </div>
              ) : (
                corpusDocs.map((doc) => (
                  <div className="corpus-row" key={doc.corpus_id}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600 }}>{doc.title}</div>
                      <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                        {doc.domain} · {doc.source_category} ·{" "}
                        <span className="tabular">{doc.word_count} kata</span>
                      </div>
                    </div>
                    {doc.is_global ? (
                      <span className="secondary-badge">Global</span>
                    ) : canMutateReport ? (
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        disabled={scanning}
                        onClick={() => void onDeleteCorpus(doc.corpus_id)}
                        aria-label={`Hapus ${doc.title}`}
                      >
                        <Trash2 size={13} />
                      </button>
                    ) : null}
                  </div>
                ))
              )}
            </div>
          </section>

          <section className="admin-panel-card" aria-label="Matriks Deteksi Kolusi Antar-Mahasiswa">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <ShieldAlert size={16} color="var(--status-warn)" />
                <h2 style={{ margin: 0, fontSize: "0.9375rem", fontWeight: 700 }}>
                  Matriks Kolusi Antar-Mahasiswa ({collusionPairs.length})
                </h2>
              </div>
            </div>

            {!canMutateReport ? (
              <div className="readonly-notice" role="status">
                Matriks kolusi lintas naskah hanya tersedia bagi akun Dosen/Reviewer institusi.
              </div>
            ) : collusionPairs.length === 0 ? (
              <div style={{ fontSize: "0.8125rem", color: "var(--status-safe)" }}>
                {loadingCorpus
                  ? "Menganalisis sidik jari Winnowing antar-naskah..."
                  : "Tidak terdeteksi pasangan naskah dengan indikasi kolusi (>=15% tubuh teks)."}
              </div>
            ) : (
              <div style={{ maxHeight: 320, overflowY: "auto" }}>
                {collusionPairs.map((pair) => (
                  <div
                    className="collusion-row"
                    key={`${pair.submission_a_id}-${pair.submission_b_id}`}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600 }}>
                        {pair.submission_a_title} vs {pair.submission_b_title}
                      </div>
                      <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                        {pair.submission_a_author} · {pair.submission_b_author} (
                        {pair.shared_fingerprints} sidik jari bersama
                        {pair.matched_word_count ? ` · ~${pair.matched_word_count} kata` : ""})
                      </div>
                      {pair.sample_shared_phrase && (
                        <div
                          className="mono"
                          style={{
                            fontSize: "0.6875rem",
                            color: "var(--ink-muted)",
                            marginTop: 4,
                          }}
                        >
                          &quot;{pair.sample_shared_phrase}&quot;
                        </div>
                      )}
                    </div>
                    <span className="status-badge warn tabular">{pair.similarity_pct}%</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
        <AdminIntegrationsCard
          canMutateReport={canMutateReport}
          busy={scanning || loadingCorpus}
          oaiRepos={oaiRepos}
          providers={providers}
          onRefreshIntegrations={onRefreshCorpusAndCollusion}
          onSeedIndonesiaOai={onSeedIndonesiaOai}
          onRegisterOaiRepo={onRegisterOaiRepo}
          onHarvestOaiRepo={onHarvestOaiRepo}
          onSaveProviderConfig={onSaveProviderConfig}
        />
      </div>
    </div>
  );
}
