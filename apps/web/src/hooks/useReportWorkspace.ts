"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Dispatch, MutableRefObject, SetStateAction } from "react";
import {
  ApiError,
  ScanStreamAfterAcceptError,
  acceptTcaEula,
  createCorpusDocument,
  deleteCorpusDocument,
  deleteSubmissionPermanently,
  deleteTenantProvider,
  downloadBinaryExport,
  excludeReportSource,
  excludeReportSpan,
  fetchCorpusDocuments,
  fetchOaiRepositories,
  fetchPeerCollusionMatrix,
  fetchProviderCatalog,
  fetchProviderUnlockStatus,
  fetchReport,
  fetchTcaSimilarityReport,
  fetchTcaViewerUrl,
  fetchTenantProviders,
  harvestOaiRepository,
  registerOaiRepository,
  rescanReport,
  rescanReportWithProgress,
  restoreAllReportExclusions,
  restoreReportSource,
  restoreReportSpan,
  reverifyCitations,
  seedIndonesiaOaiRepositories,
  submitTextDocument,
  submitTextDocumentWithProgress,
  syncReportWithTca,
  testTenantProvider,
  triggerBlobDownload,
  updateReportFilters,
  uploadDocumentFile,
  uploadDocumentFileWithProgress,
  upsertTenantProvider,
} from "../lib/api-client";
import type {
  CorpusDocumentDTO,
  DepositPolicy,
  EngineMode,
  FeatureUnlockSummaryDTO,
  FullReportResponse,
  InitialScanFilters,
  OaiRepositoryDTO,
  PeerCollusionPairDTO,
  PendingTcaEula,
  ProviderCatalogItemDTO,
  ProviderConfigDTO,
  ProviderProbeResponseDTO,
  SourceCategory,
  StudioView,
  SubmissionListItem,
} from "../lib/types";

export type ExcludeTarget = {
  kind: "source" | "span";
  id: string;
  label: string;
};

interface UseReportWorkspaceOptions {
  token?: string | null;
  tokenRef: MutableRefObject<string | null>;
  activeReportIdRef: MutableRefObject<string | null>;
  report: FullReportResponse | null;
  setReport: Dispatch<SetStateAction<FullReportResponse | null>>;
  setSubmissions: Dispatch<SetStateAction<SubmissionListItem[]>>;
  loadWorkspace: (authToken: string, preferReportId?: string) => Promise<void>;
  onResetReportUi: () => void;
  setActiveView: Dispatch<SetStateAction<StudioView>>;
  setDrawerOpen: Dispatch<SetStateAction<boolean>>;
  setPopoverSpanNull: () => void;
  setActiveSourceIdNull: () => void;
  setExcludeTargetNull: () => void;
  pushToast: (message: string, actionLabel?: string, onAction?: () => void) => void;
}

export function useReportWorkspace({
  token,
  tokenRef,
  activeReportIdRef,
  report,
  setReport,
  setSubmissions,
  loadWorkspace,
  onResetReportUi,
  setActiveView,
  setDrawerOpen,
  setPopoverSpanNull,
  setActiveSourceIdNull,
  setExcludeTargetNull,
  pushToast,
}: UseReportWorkspaceOptions) {
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [scanStageIdx, setScanStageIdx] = useState<number>(-1);
  const [corpusDocs, setCorpusDocs] = useState<CorpusDocumentDTO[]>([]);
  const [collusionPairs, setCollusionPairs] = useState<PeerCollusionPairDTO[]>([]);
  const [oaiRepos, setOaiRepos] = useState<OaiRepositoryDTO[]>([]);
  const [providers, setProviders] = useState<ProviderConfigDTO[]>([]);
  const [providerCatalog, setProviderCatalog] = useState<ProviderCatalogItemDTO[]>([]);
  const [unlockStatus, setUnlockStatus] = useState<FeatureUnlockSummaryDTO | null>(null);
  const [pendingTcaEula, setPendingTcaEula] = useState<PendingTcaEula | null>(null);
  const [loadingCorpus, setLoadingCorpus] = useState(false);
  const selectSeqRef = useRef(0);
  const busyCountRef = useRef(0);
  const downloadCountRef = useRef(0);
  const scanAbortRef = useRef<AbortController | null>(null);

  const beginBusy = useCallback(() => {
    busyCountRef.current += 1;
    setBusy(true);
  }, []);

  const endBusy = useCallback(() => {
    busyCountRef.current = Math.max(0, busyCountRef.current - 1);
    if (busyCountRef.current === 0) setBusy(false);
  }, []);

  const beginDownload = useCallback(() => {
    downloadCountRef.current += 1;
    setDownloading(true);
  }, []);

  const endDownload = useCallback(() => {
    downloadCountRef.current = Math.max(0, downloadCountRef.current - 1);
    if (downloadCountRef.current === 0) setDownloading(false);
  }, []);

  // Clear cached tenant corpus & collusion state and abort in-flight SSE on logout/switch
  useEffect(() => {
    scanAbortRef.current?.abort();
    scanAbortRef.current = null;
    setCorpusDocs([]);
    setCollusionPairs([]);
    setOaiRepos([]);
    setProviders([]);
    setProviderCatalog([]);
    setUnlockStatus(null);
    setPendingTcaEula(null);
    return () => {
      scanAbortRef.current?.abort();
    };
  }, [token]);

  const syncSubmissionScore = useCallback(
    (updated: FullReportResponse) => {
      setSubmissions((prev) =>
        prev.map((s) =>
          s.report_id === updated.report_id
            ? {
                ...s,
                similarity_index_pct: updated.similarity_index_pct,
                forensic_flag_count: updated.forensic_flags.length,
                citation_issue_count: updated.citations.filter((c) => c.status !== "verified")
                  .length,
              }
            : s
        )
      );
    },
    [setSubmissions]
  );

  const handleSelectSubmission = useCallback(
    async (reportId: string) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      const seq = ++selectSeqRef.current;
      beginBusy();
      try {
        const loaded = await fetchReport(currentToken, reportId);
        if (seq !== selectSeqRef.current || tokenRef.current !== currentToken) return;
        setReport(loaded);
        onResetReportUi();
        setDrawerOpen(false);
        setActiveView("report");
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal memuat laporan.");
        }
      } finally {
        endBusy();
      }
    },
    [
      tokenRef,
      beginBusy,
      endBusy,
      setReport,
      onResetReportUi,
      setDrawerOpen,
      setActiveView,
      pushToast,
    ]
  );

  const handlePatchFilters = useCallback(
    async (patch: Partial<FullReportResponse["filters"]>) => {
      const currentToken = tokenRef.current;
      const targetReportId = activeReportIdRef.current;
      if (!currentToken || !targetReportId) return;
      beginBusy();
      try {
        const updated = await updateReportFilters(currentToken, targetReportId, patch);
        if (tokenRef.current !== currentToken) return;
        if (activeReportIdRef.current === updated.report_id) {
          setReport(updated);
        }
        syncSubmissionScore(updated);
        setPopoverSpanNull();
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal memperbarui filter.");
        }
      } finally {
        endBusy();
      }
    },
    [
      tokenRef,
      activeReportIdRef,
      beginBusy,
      endBusy,
      setReport,
      syncSubmissionScore,
      setPopoverSpanNull,
      pushToast,
    ]
  );

  const handleRestoreSourceForReport = useCallback(
    async (targetReportId: string, corpusId: string) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        const updated = await restoreReportSource(currentToken, targetReportId, corpusId);
        if (tokenRef.current !== currentToken) return;
        if (activeReportIdRef.current === updated.report_id) {
          setReport(updated);
        }
        syncSubmissionScore(updated);
        pushToast("Sumber dipulihkan ke perhitungan skor kemiripan.");
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal memulihkan sumber.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, activeReportIdRef, beginBusy, endBusy, setReport, syncSubmissionScore, pushToast]
  );

  const handleRestoreSpanForReport = useCallback(
    async (targetReportId: string, spanId: string) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        const updated = await restoreReportSpan(currentToken, targetReportId, spanId);
        if (tokenRef.current !== currentToken) return;
        if (activeReportIdRef.current === updated.report_id) {
          setReport(updated);
        }
        syncSubmissionScore(updated);
        pushToast("Blok teks dipulihkan ke perhitungan skor kemiripan.");
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal memulihkan blok.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, activeReportIdRef, beginBusy, endBusy, setReport, syncSubmissionScore, pushToast]
  );

  const handleRestoreAllExclusions = useCallback(async () => {
    const currentToken = tokenRef.current;
    const targetReportId = activeReportIdRef.current;
    if (!currentToken || !targetReportId) return;
    beginBusy();
    try {
      const updated = await restoreAllReportExclusions(currentToken, targetReportId);
      if (tokenRef.current !== currentToken) return;
      if (activeReportIdRef.current === updated.report_id) {
        setReport(updated);
      }
      syncSubmissionScore(updated);
      pushToast("Seluruh sumber dan blok yang dikecualikan telah dipulihkan.");
    } catch (err) {
      if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Gagal memulihkan seluruh pengecualian.");
      }
    } finally {
      endBusy();
    }
  }, [tokenRef, activeReportIdRef, beginBusy, endBusy, setReport, syncSubmissionScore, pushToast]);

  const handleConfirmExclude = useCallback(
    async (target: ExcludeTarget | null, reason: string) => {
      const currentToken = tokenRef.current;
      const targetReportId = activeReportIdRef.current;
      if (!currentToken || !targetReportId || !target) return;
      beginBusy();
      try {
        const updated =
          target.kind === "span"
            ? await excludeReportSpan(currentToken, targetReportId, target.id, reason)
            : await excludeReportSource(currentToken, targetReportId, target.id, reason);
        if (tokenRef.current !== currentToken) return;
        if (activeReportIdRef.current === updated.report_id) {
          setReport(updated);
        }
        syncSubmissionScore(updated);
        setExcludeTargetNull();
        setPopoverSpanNull();
        setActiveSourceIdNull();
        const label = target.kind === "span" ? "Blok teks" : "Sumber";
        pushToast(`${label} dikecualikan dari skor. Log audit tersimpan.`, "Urungkan", () => {
          if (target.kind === "span") {
            void handleRestoreSpanForReport(targetReportId, target.id);
          } else {
            void handleRestoreSourceForReport(targetReportId, target.id);
          }
        });
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal menyimpan pengecualian.");
        }
        throw err;
      } finally {
        endBusy();
      }
    },
    [
      tokenRef,
      activeReportIdRef,
      beginBusy,
      endBusy,
      setReport,
      syncSubmissionScore,
      setExcludeTargetNull,
      setPopoverSpanNull,
      setActiveSourceIdNull,
      pushToast,
      handleRestoreSourceForReport,
      handleRestoreSpanForReport,
    ]
  );

  const handleRescanReport = useCallback(async () => {
    const currentToken = tokenRef.current;
    const targetReportId = activeReportIdRef.current;
    if (!currentToken || !targetReportId) return;
    beginBusy();
    setScanStageIdx(0);
    try {
      let updated: FullReportResponse;
      try {
        updated = await rescanReportWithProgress(
          currentToken,
          targetReportId,
          (idx) => {
            if (tokenRef.current === currentToken) {
              setScanStageIdx((prev) => Math.max(prev, idx));
            }
          }
        );
      } catch (err) {
        if (err instanceof ApiError && (err.status === 404 || err.status === 405)) {
          updated = await rescanReport(currentToken, targetReportId);
        } else {
          throw err;
        }
      }
      if (tokenRef.current !== currentToken) return;
      if (activeReportIdRef.current === updated.report_id) {
        setReport(updated);
      }
      syncSubmissionScore(updated);
      setPopoverSpanNull();
      pushToast(
        `Pemindaian ulang 3 korpus selesai (${updated.similarity_index_pct}% similarity index).`
      );
    } catch (err) {
      if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Gagal memindai ulang naskah.");
      }
    } finally {
      setScanStageIdx(-1);
      endBusy();
    }
  }, [
    tokenRef,
    activeReportIdRef,
    beginBusy,
    endBusy,
    setReport,
    syncSubmissionScore,
    setPopoverSpanNull,
    pushToast,
  ]);

  const handleReverifyCitations = useCallback(async () => {
    const currentToken = tokenRef.current;
    const targetReportId = activeReportIdRef.current;
    if (!currentToken || !targetReportId) return;
    beginBusy();
    try {
      const fresh = await reverifyCitations(currentToken, targetReportId);
      if (tokenRef.current !== currentToken) return;
      setReport((prev) =>
        prev && prev.report_id === targetReportId ? { ...prev, citations: fresh } : prev
      );
      const issueCount = fresh.filter((c) => c.status !== "verified").length;
      setSubmissions((prev) =>
        prev.map((s) =>
          s.report_id === targetReportId ? { ...s, citation_issue_count: issueCount } : s
        )
      );
      pushToast("Verifikasi silang DOI Crossref, OpenAlex, & DataCite berhasil diperbarui.");
    } catch (err) {
      if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Gagal memverifikasi sitasi.");
      }
    } finally {
      endBusy();
    }
  }, [tokenRef, activeReportIdRef, beginBusy, endBusy, setReport, setSubmissions, pushToast]);

  const handleLoadCorpusAndCollusion = useCallback(
    async (canViewCollusion: boolean) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      try {
        setLoadingCorpus(true);
        const docs = await fetchCorpusDocuments(currentToken);
        if (tokenRef.current !== currentToken) return;
        setCorpusDocs(docs);
        if (canViewCollusion) {
          const [pairs, repos, provs, catalog, unlocks] = await Promise.all([
            fetchPeerCollusionMatrix(currentToken, 15),
            fetchOaiRepositories(currentToken).catch(() => []),
            fetchTenantProviders(currentToken).catch(() => []),
            fetchProviderCatalog(currentToken).catch(() => []),
            fetchProviderUnlockStatus(currentToken).catch(() => null),
          ]);
          if (tokenRef.current !== currentToken) return;
          setCollusionPairs(pairs);
          setOaiRepos(repos);
          setProviders(provs);
          setProviderCatalog(catalog);
          setUnlockStatus(unlocks);
        } else {
          setCollusionPairs([]);
          setOaiRepos([]);
          setProviders([]);
          setProviderCatalog([]);
          setUnlockStatus(null);
        }
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal memuat korpus institusi.");
        }
      } finally {
        if (tokenRef.current === currentToken) {
          setLoadingCorpus(false);
        }
      }
    },
    [tokenRef, pushToast]
  );

  const handleCreateCorpus = useCallback(
    async (payload: {
      title: string;
      domain: string;
      source_category: SourceCategory;
      full_text: string;
    }) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        const created = await createCorpusDocument(currentToken, payload);
        if (tokenRef.current !== currentToken) return;
        setCorpusDocs((prev) => [created, ...prev]);
        pushToast(`Dokumen referensi "${created.title}" ditambahkan ke korpus institusi.`);
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal menambahkan dokumen korpus.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, pushToast]
  );

  const handleDeleteCorpus = useCallback(
    async (corpusId: string) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        await deleteCorpusDocument(currentToken, corpusId);
        if (tokenRef.current !== currentToken) return;
        setCorpusDocs((prev) => prev.filter((c) => c.corpus_id !== corpusId));
        pushToast("Dokumen korpus institusi berhasil dihapus.");
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal menghapus dokumen korpus.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, pushToast]
  );

  const runScanWithSse = useCallback(
    async (
      runStream: (
        authToken: string,
        onStage: (idx: number) => void,
        signal: AbortSignal
      ) => Promise<FullReportResponse>,
      runSyncFallback: (authToken: string) => Promise<FullReportResponse>,
      errFallback: string
    ) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      scanAbortRef.current?.abort();
      const controller = new AbortController();
      scanAbortRef.current = controller;
      beginBusy();
      setScanStageIdx(0);
      try {
        let created: FullReportResponse;
        try {
          created = await runStream(
            currentToken,
            (idx) => {
              if (tokenRef.current === currentToken) {
                setScanStageIdx((prev) => Math.max(prev, idx));
              }
            },
            controller.signal
          );
        } catch (streamErr) {
          if (
            tokenRef.current !== currentToken ||
            (streamErr instanceof DOMException && streamErr.name === "AbortError")
          ) {
            return;
          }
          // NEVER double-submit / double-deposit after the async job was already accepted!
          if (streamErr instanceof ScanStreamAfterAcceptError) {
            await loadWorkspace(currentToken).catch(() => undefined);
            throw streamErr;
          }
          // Fallback to synchronous POST ONLY when /async endpoint itself is unsupported (404/405)
          if (
            streamErr instanceof ApiError &&
            (streamErr.status === 404 || streamErr.status === 405)
          ) {
            created = await runSyncFallback(currentToken);
          } else {
            throw streamErr;
          }
        }
        if (tokenRef.current !== currentToken) return;
        setScanStageIdx(3);
        await loadWorkspace(currentToken, created.report_id);
        if (tokenRef.current !== currentToken) return;
        onResetReportUi();
        setActiveView("report");
        pushToast(
          `Pemindaian "${created.original_filename}" selesai (${created.similarity_index_pct}%).`
        );
      } catch (err) {
        if (
          tokenRef.current === currentToken &&
          !(err instanceof DOMException && err.name === "AbortError")
        ) {
          pushToast(err instanceof Error ? err.message : errFallback);
        }
      } finally {
        if (scanAbortRef.current === controller) {
          scanAbortRef.current = null;
        }
        setScanStageIdx(-1);
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, loadWorkspace, onResetReportUi, setActiveView, pushToast]
  );

  const handleUploadFile = useCallback(
    async (
      file: File,
      policy: DepositPolicy,
      faculty: string,
      title: string,
      options?: {
        engineMode?: EngineMode;
        initialFilters?: InitialScanFilters;
        batchId?: string;
      }
    ) => {
      await runScanWithSse(
        (tok, onStage, signal) =>
          uploadDocumentFileWithProgress(tok, file, policy, faculty, title, onStage, signal, options),
        (tok) => uploadDocumentFile(tok, file, policy, faculty, title),
        "Gagal memindai berkas."
      );
    },
    [runScanWithSse]
  );

  const handleUploadBatchFiles = useCallback(
    async (
      files: File[],
      policy: DepositPolicy,
      faculty: string,
      options?: {
        engineMode?: EngineMode;
        initialFilters?: InitialScanFilters;
      }
    ) => {
      const currentToken = tokenRef.current;
      if (!currentToken || files.length === 0) return;
      const batchId =
        typeof crypto !== "undefined" && "randomUUID" in crypto
          ? crypto.randomUUID()
          : `batch-${Date.now()}`;
      let completed = 0;
      let lastReportId: string | undefined;
      beginBusy();
      try {
        for (const f of files.slice(0, 10)) {
          if (tokenRef.current !== currentToken) return;
          setScanStageIdx(0);
          const cleanTitle = f.name.replace(/\.(pdf|docx|txt|md)$/i, "");
          const rep = await uploadDocumentFileWithProgress(
            currentToken,
            f,
            policy,
            faculty,
            cleanTitle,
            (idx) => setScanStageIdx(idx),
            undefined,
            { ...options, batchId }
          );
          completed += 1;
          lastReportId = rep.report_id;
        }
        await loadWorkspace(currentToken, lastReportId);
        onResetReportUi();
        setActiveView("report");
        pushToast(`Batch selesai: ${completed}/${files.length} berkas berhasil dipindai.`);
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(
            err instanceof Error
              ? err.message
              : `Batch terhenti setelah ${completed} berkas.`
          );
        }
      } finally {
        setScanStageIdx(-1);
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, loadWorkspace, onResetReportUi, setActiveView, pushToast]
  );

  const handleSubmitText = useCallback(
    async (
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
    ) => {
      await runScanWithSse(
        (tok, onStage, signal) =>
          submitTextDocumentWithProgress(tok, payload, onStage, signal, options),
        (tok) => submitTextDocument(tok, payload),
        "Gagal memindai teks."
      );
    },
    [runScanWithSse]
  );

  const handleSeedIndonesiaOai = useCallback(async () => {
    const currentToken = tokenRef.current;
    if (!currentToken) return;
    beginBusy();
    try {
      const res = await seedIndonesiaOaiRepositories(currentToken);
      const repos = await fetchOaiRepositories(currentToken);
      if (tokenRef.current !== currentToken) return;
      setOaiRepos(repos);
      pushToast(`Repositori Indonesia dimuat (+${res.inserted} baru, total ${repos.length}).`);
    } catch (err) {
      if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Gagal memuat daftar OAI Indonesia.");
      }
    } finally {
      endBusy();
    }
  }, [tokenRef, beginBusy, endBusy, pushToast]);

  const handleRegisterOaiRepo = useCallback(
    async (payload: {
      name: string;
      oai_base_url: string;
      software_type: string;
      verify_identify: boolean;
    }) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        const created = await registerOaiRepository(currentToken, payload);
        if (tokenRef.current !== currentToken) return;
        setOaiRepos((prev) => [created, ...prev.filter((r) => r.id !== created.id)]);
        pushToast(`Endpoint OAI-PMH "${created.domain}" terdaftar.`);
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal mendaftarkan endpoint OAI-PMH.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, pushToast]
  );

  const handleHarvestOaiRepo = useCallback(
    async (repoId: string) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        const res = await harvestOaiRepository(currentToken, repoId, 50);
        const repos = await fetchOaiRepositories(currentToken);
        if (tokenRef.current !== currentToken) return;
        setOaiRepos(repos);
        pushToast(`Panen OAI selesai: ${res.harvested_count} dokumen baru diindeks.`);
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Panen OAI-PMH gagal.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, pushToast]
  );

  const handleSaveProviderConfig = useCallback(
    async (
      providerCode: string,
      payload: {
        enabled: boolean;
        api_key?: string;
        email?: string | null;
        base_url?: string | null;
        webhook_secret?: string | null;
        sandbox?: boolean;
      }
    ) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        const saved = await upsertTenantProvider(currentToken, providerCode, payload);
        const [freshCatalog, freshUnlocks] = await Promise.all([
          fetchProviderCatalog(currentToken).catch(() => null),
          fetchProviderUnlockStatus(currentToken).catch(() => null),
        ]);
        if (tokenRef.current !== currentToken) return;
        setProviders((prev) => [
          saved,
          ...prev.filter((p) => p.provider_code !== saved.provider_code),
        ]);
        if (freshCatalog) setProviderCatalog(freshCatalog);
        if (freshUnlocks) setUnlockStatus(freshUnlocks);
        pushToast(
          `Pengaturan "${saved.provider_code}" disimpan (${
            saved.enabled ? `Aktif · ${saved.key_masked}` : "Nonaktif"
          }). Langsung berlaku pada pemindaian berikutnya.`
        );
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal menyimpan kredensial provider.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, pushToast]
  );

  const handleDeleteProviderConfig = useCallback(
    async (providerCode: string) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginBusy();
      try {
        await deleteTenantProvider(currentToken, providerCode);
        const [freshCatalog, freshUnlocks] = await Promise.all([
          fetchProviderCatalog(currentToken).catch(() => null),
          fetchProviderUnlockStatus(currentToken).catch(() => null),
        ]);
        if (tokenRef.current !== currentToken) return;
        setProviders((prev) => prev.filter((p) => p.provider_code !== providerCode));
        if (freshCatalog) setProviderCatalog(freshCatalog);
        if (freshUnlocks) setUnlockStatus(freshUnlocks);
        pushToast(`Kredensial "${providerCode}" telah dihapus dari workspace Anda.`);
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal menghapus kredensial provider.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, pushToast]
  );

  const handleTestProviderConfig = useCallback(
    async (providerCode: string): Promise<ProviderProbeResponseDTO | null> => {
      const currentToken = tokenRef.current;
      if (!currentToken) return null;
      beginBusy();
      try {
        const res = await testTenantProvider(currentToken, providerCode);
        if (tokenRef.current !== currentToken) return null;
        pushToast(
          res.ok
            ? `${res.message} (${res.latency_ms} ms)`
            : `Uji koneksi gagal: ${res.message}`
        );
        return res;
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal menguji koneksi provider.");
        }
        return null;
      } finally {
        endBusy();
      }
    },
    [tokenRef, beginBusy, endBusy, pushToast]
  );

  const handleSyncTca = useCallback(async () => {
    const currentToken = tokenRef.current;
    const targetReportId = activeReportIdRef.current;
    if (!currentToken || !targetReportId) return;
    beginBusy();
    try {
      const res = await syncReportWithTca(currentToken, targetReportId);
      setPendingTcaEula(null);
      const refreshed = await fetchReport(currentToken, targetReportId);
      if (tokenRef.current !== currentToken) return;
      setReport(refreshed);
      pushToast(res.detail || `Sinkronisasi TCA v1 berhasil (${res.tca_status}).`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 451 && err.payload && typeof err.payload === "object") {
        const detailObj = (err.payload as { detail?: unknown }).detail;
        const eulaObj =
          detailObj && typeof detailObj === "object"
            ? (detailObj as Record<string, unknown>)
            : (err.payload as Record<string, unknown>);
        setPendingTcaEula({
          version: String(eulaObj.eula_version || "v1beta"),
          url: String(eulaObj.eula_url || ""),
          message: String(
            eulaObj.message || "Setujui perjanjian EULA Turnitin sebelum sinkronisasi."
          ),
        });
      } else if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Sinkronisasi TCA v1 gagal.");
      }
    } finally {
      endBusy();
    }
  }, [tokenRef, activeReportIdRef, beginBusy, endBusy, setReport, pushToast]);

  const handleAcceptTcaEula = useCallback(
    async (eulaVersion: string) => {
      const currentToken = tokenRef.current;
      const targetReportId = activeReportIdRef.current;
      if (!currentToken || !targetReportId) return;
      beginBusy();
      try {
        await acceptTcaEula(currentToken, targetReportId, eulaVersion);
        setPendingTcaEula(null);
        pushToast(`EULA Turnitin (${eulaVersion}) diterima. Klik Sinkronisasi TCA lagi.`);
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : "Gagal mencatat persetujuan EULA.");
        }
      } finally {
        endBusy();
      }
    },
    [tokenRef, activeReportIdRef, beginBusy, endBusy, pushToast]
  );

  const handleOpenTcaViewer = useCallback(async () => {
    const currentToken = tokenRef.current;
    const targetReportId = activeReportIdRef.current;
    if (!currentToken || !targetReportId) return;
    beginBusy();
    try {
      const res = await fetchTcaViewerUrl(currentToken, targetReportId);
      window.open(res.viewer_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Gagal membuka Turnitin Cloud Viewer.");
      }
    } finally {
      endBusy();
    }
  }, [tokenRef, activeReportIdRef, beginBusy, endBusy, pushToast]);

  const reportId = report?.report_id ?? null;
  const submissionId = report?.submission_id ?? null;
  const numericSubmissionId = report?.numeric_submission_id ?? null;
  const originalFilename = report?.original_filename ?? null;

  const handleDeleteActiveSubmission = useCallback(async () => {
    const currentToken = tokenRef.current;
    if (!currentToken || !submissionId || !reportId || !originalFilename) return;
    beginBusy();
    try {
      await deleteSubmissionPermanently(currentToken, submissionId);
      if (tokenRef.current !== currentToken) return;
      setCorpusDocs((prev) => prev.filter((c) => c.source_submission_id !== submissionId));
      setCollusionPairs((prev) =>
        prev.filter((p) => p.submission_a_id !== submissionId && p.submission_b_id !== submissionId)
      );
      if (activeReportIdRef.current === reportId) {
        onResetReportUi();
      }
      await loadWorkspace(currentToken);
      if (tokenRef.current !== currentToken) return;
      pushToast(`"${originalFilename}" dihapus permanen sesuai UU PDP Pasal 8.`);
    } catch (err) {
      if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Gagal menghapus naskah.");
      }
    } finally {
      endBusy();
    }
  }, [
    tokenRef,
    activeReportIdRef,
    submissionId,
    reportId,
    originalFilename,
    beginBusy,
    endBusy,
    onResetReportUi,
    loadWorkspace,
    pushToast,
  ]);

  const runExport = useCallback(
    async (path: string, filename: string, okToast: string, errFallback: string) => {
      const currentToken = tokenRef.current;
      if (!currentToken) return;
      beginDownload();
      try {
        await downloadBinaryExport(currentToken, path, filename);
        if (tokenRef.current === currentToken) {
          pushToast(okToast);
        }
      } catch (err) {
        if (tokenRef.current === currentToken) {
          pushToast(err instanceof Error ? err.message : errFallback);
        }
      } finally {
        endDownload();
      }
    },
    [tokenRef, beginDownload, endDownload, pushToast]
  );

  const handleDownloadCurrentViewPdf = useCallback(async () => {
    if (!reportId || numericSubmissionId === null) return;
    await runExport(
      `/reports/${encodeURIComponent(reportId)}/export/pdf`,
      `VeriKarya_Originality_Report_${numericSubmissionId}.pdf`,
      "Originality Report PDF (1:1 Turnitin Current View) berhasil diunduh.",
      "Gagal mengunduh PDF."
    );
  }, [reportId, numericSubmissionId, runExport]);

  const handleDownloadAiReportPdf = useCallback(async () => {
    if (!reportId || numericSubmissionId === null) return;
    await runExport(
      `/reports/${encodeURIComponent(reportId)}/export/ai-pdf`,
      `VeriKarya_AI_Writing_Report_${numericSubmissionId}.pdf`,
      "AI Writing Report PDF (Kalibrasi Turnitin 2026) berhasil diunduh.",
      "Gagal mengunduh AI Writing Report PDF."
    );
  }, [reportId, numericSubmissionId, runExport]);

  const handleDownloadDigitalReceiptPdf = useCallback(async () => {
    if (!reportId || numericSubmissionId === null) return;
    await runExport(
      `/reports/${encodeURIComponent(reportId)}/export/receipt`,
      `VeriKarya_Digital_Receipt_${numericSubmissionId}.pdf`,
      "Digital Receipt PDF beserta QR verifikasi berhasil diunduh.",
      "Gagal mengunduh Digital Receipt."
    );
  }, [reportId, numericSubmissionId, runExport]);

  const handleDownloadOriginalFile = useCallback(async () => {
    if (!submissionId || !originalFilename) return;
    await runExport(
      `/submissions/${encodeURIComponent(submissionId)}/download`,
      originalFilename,
      `Berkas asli "${originalFilename}" berhasil diunduh.`,
      "Gagal mengunduh berkas asli."
    );
  }, [submissionId, originalFilename, runExport]);

  const handleDownloadTcaJson = useCallback(async () => {
    const currentToken = tokenRef.current;
    if (!currentToken || !reportId || numericSubmissionId === null) return;
    beginDownload();
    try {
      const payload = await fetchTcaSimilarityReport(currentToken, reportId);
      if (tokenRef.current !== currentToken) return;
      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: "application/json",
      });
      triggerBlobDownload(blob, `VeriKarya_TCA_v1_${numericSubmissionId}.json`);
      pushToast("JSON kontrak Turnitin Core API (TCA v1) berhasil diunduh.");
    } catch (err) {
      if (tokenRef.current === currentToken) {
        pushToast(err instanceof Error ? err.message : "Gagal mengunduh JSON TCA v1.");
      }
    } finally {
      endDownload();
    }
  }, [tokenRef, reportId, numericSubmissionId, beginDownload, endDownload, pushToast]);

  const handleDownloadTcaOfficialPdf = useCallback(async () => {
    if (!reportId || numericSubmissionId === null) return;
    await runExport(
      `/reports/${encodeURIComponent(reportId)}/tca/pdf`,
      `Turnitin_Official_TCA_${numericSubmissionId}.pdf`,
      "PDF Resmi Turnitin Core API (TCA v1) berhasil diunduh.",
      "Gagal mengunduh PDF Resmi TCA."
    );
  }, [reportId, numericSubmissionId, runExport]);

  return {
    busy,
    downloading,
    scanStageIdx,
    corpusDocs,
    collusionPairs,
    oaiRepos,
    providers,
    providerCatalog,
    unlockStatus,
    pendingTcaEula,
    loadingCorpus,
    handleSelectSubmission,
    handlePatchFilters,
    handleRestoreSourceForReport,
    handleRestoreSpanForReport,
    handleRestoreAllExclusions,
    handleConfirmExclude,
    handleRescanReport,
    handleReverifyCitations,
    handleLoadCorpusAndCollusion,
    handleSeedIndonesiaOai,
    handleRegisterOaiRepo,
    handleHarvestOaiRepo,
    handleSaveProviderConfig,
    handleDeleteProviderConfig,
    handleTestProviderConfig,
    handleCreateCorpus,
    handleDeleteCorpus,
    handleUploadFile,
    handleUploadBatchFiles,
    handleSubmitText,
    handleSyncTca,
    handleAcceptTcaEula,
    handleOpenTcaViewer,
    handleDownloadTcaOfficialPdf,
    handleDeleteActiveSubmission,
    handleDownloadCurrentViewPdf,
    handleDownloadAiReportPdf,
    handleDownloadDigitalReceiptPdf,
    handleDownloadOriginalFile,
    handleDownloadTcaJson,
  };
}
