"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { BarChart3 } from "lucide-react";
import { AdminApiSettingsView } from "../components/AdminApiSettingsView";
import { CitationAuditView } from "../components/CitationAuditView";
import { InspectorPanel, type InspectorTab } from "../components/InspectorPanel";
import { LeftStructureRail } from "../components/LeftStructureRail";
import { ProofingCanvas } from "../components/ProofingCanvas";
import {
  AuthSessionModal,
  CommandPaletteModal,
  ExcludeAuditModal,
} from "../components/StudioModals";
import { StudioTopbar } from "../components/StudioTopbar";
import { UploadPolicyDesk } from "../components/UploadPolicyDesk";
import { useReportWorkspace, type ExcludeTarget } from "../hooks/useReportWorkspace";
import { useStudioSession } from "../hooks/useStudioSession";
import { useToasts } from "../hooks/useToasts";
import { computePopoverPosition } from "../lib/studio-utils";
import type {
  ActiveSpanDTO,
  AiSpanDTO,
  CanvasHighlightMode,
  RankedSourceDTO,
  StudioView,
} from "../lib/types";

export default function VeriKaryaStudioPage() {
  const [activeView, setActiveView] = useState<StudioView>("report");
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("groups");
  const [canvasMode, setCanvasMode] = useState<CanvasHighlightMode>("similarity");
  const [activeGroupFilter, setActiveGroupFilter] = useState<string | null>(null);
  const [activeCategoryFilter, setActiveCategoryFilter] = useState<string | null>(null);
  const [activeSourceId, setActiveSourceId] = useState<string | null>(null);
  const [activeSpanId, setActiveSpanId] = useState<string | null>(null);
  const [activeAiSpanId, setActiveAiSpanId] = useState<string | null>(null);
  const [popoverSpan, setPopoverSpan] = useState<ActiveSpanDTO | null>(null);
  const [popoverAiSpan, setPopoverAiSpan] = useState<AiSpanDTO | null>(null);
  const [popoverPos, setPopoverPos] = useState<{ left: number; top: number } | null>(null);

  const [railCollapsed, setRailCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [zoom, setZoom] = useState<85 | 100 | 115>(100);
  const [excludeTarget, setExcludeTarget] = useState<ExcludeTarget | null>(null);
  const [cmdOpen, setCmdOpen] = useState(false);

  const { toasts, pushToast, dismissToast } = useToasts();

  const resetReportUiState = useCallback(() => {
    setCanvasMode("similarity");
    setActiveGroupFilter(null);
    setActiveCategoryFilter(null);
    setActiveSourceId(null);
    setActiveSpanId(null);
    setActiveAiSpanId(null);
    setPopoverSpan(null);
    setPopoverAiSpan(null);
    setExcludeTarget(null);
  }, []);

  const session = useStudioSession({
    onResetReportUi: resetReportUiState,
    pushToast,
  });

  const clearPopover = useCallback(() => {
    setPopoverSpan(null);
    setPopoverAiSpan(null);
  }, []);
  const clearActiveSource = useCallback(() => setActiveSourceId(null), []);
  const clearExcludeTarget = useCallback(() => setExcludeTarget(null), []);

  const workspace = useReportWorkspace({
    token: session.token,
    tokenRef: session.tokenRef,
    activeReportIdRef: session.activeReportIdRef,
    report: session.report,
    setReport: session.setReport,
    setSubmissions: session.setSubmissions,
    loadWorkspace: session.loadWorkspace,
    onResetReportUi: resetReportUiState,
    setActiveView,
    setDrawerOpen,
    setPopoverSpanNull: clearPopover,
    setActiveSourceIdNull: clearActiveSource,
    setExcludeTargetNull: clearExcludeTarget,
    pushToast,
  });

  const { report, user, submissions, canMutateReport } = session;

  const prefetchedTokenRef = useRef<string | null>(null);

  useEffect(() => {
    if (!session.token) {
      prefetchedTokenRef.current = null;
      return;
    }
    const enteringManageView = activeView === "upload" || activeView === "admin";
    const needsInitialPrefetch =
      canMutateReport && prefetchedTokenRef.current !== session.token;
    if (enteringManageView || needsInitialPrefetch) {
      prefetchedTokenRef.current = session.token;
      void workspace.handleLoadCorpusAndCollusion(canMutateReport);
    }
  }, [activeView, session.token, canMutateReport, workspace.handleLoadCorpusAndCollusion]);

  const activeProviderCount = workspace.providerCatalog.filter(
    (c) => c.enabled && c.source !== "unconfigured"
  ).length;

  const handleOpenPopover = useCallback((span: ActiveSpanDTO, el: HTMLElement) => {
    setActiveSpanId(span.span_id);
    setActiveSourceId(span.corpus_id);
    setPopoverAiSpan(null);
    setPopoverSpan(span);
    const rect = el.getBoundingClientRect();
    setPopoverPos(
      computePopoverPosition(rect, { width: window.innerWidth, height: window.innerHeight })
    );
  }, []);

  const handleOpenAiPopover = useCallback((span: AiSpanDTO, el: HTMLElement) => {
    setActiveAiSpanId(span.span_id);
    setPopoverSpan(null);
    setPopoverAiSpan(span);
    const rect = el.getBoundingClientRect();
    setPopoverPos(
      computePopoverPosition(rect, { width: window.innerWidth, height: window.innerHeight })
    );
  }, []);

  const handleChangeCanvasMode = useCallback((mode: CanvasHighlightMode) => {
    setCanvasMode(mode);
    setPopoverSpan(null);
    setPopoverAiSpan(null);
  }, []);

  const handleSelectAiSpanFromInspector = useCallback(
    (span: AiSpanDTO) => {
      setCanvasMode("ai");
      setActiveAiSpanId(span.span_id);
      setPopoverSpan(null);
      setSheetOpen(false);
      setTimeout(() => {
        const el = document.querySelector<HTMLElement>(
          `[data-ai-span-id="${CSS.escape(span.span_id)}"]`
        );
        if (el) {
          el.scrollIntoView({ behavior: "smooth", block: "center" });
          setTimeout(() => handleOpenAiPopover(span, el), 140);
        }
      }, 40);
    },
    [handleOpenAiPopover]
  );

  const handleStepOccurrence = useCallback(
    (corpusId: string, dir: -1 | 1) => {
      if (!report) return;
      const list = report.active_spans.filter((s) => s.corpus_id === corpusId);
      if (list.length === 0) return;
      const cur = list.findIndex((s) => s.span_id === activeSpanId);
      const next = list[cur < 0 ? 0 : (cur + dir + list.length) % list.length];
      const el = document.querySelector<HTMLElement>(`[data-span-id="${CSS.escape(next.span_id)}"]`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        setTimeout(() => handleOpenPopover(next, el), 140);
      }
    },
    [report, activeSpanId, handleOpenPopover]
  );

  const handleSelectSource = useCallback(
    (src: RankedSourceDTO) => {
      if (!report) return;
      setCanvasMode("similarity");
      const next = activeSourceId === src.corpus_id ? null : src.corpus_id;
      setActiveSourceId(next);
      if (next) {
        const first = report.active_spans.find((s) => s.corpus_id === next);
        if (first) {
          setTimeout(() => {
            document
              .querySelector<HTMLElement>(`[data-span-id="${CSS.escape(first.span_id)}"]`)
              ?.scrollIntoView({ behavior: "smooth", block: "center" });
          }, 30);
        }
      }
    },
    [report, activeSourceId]
  );

  const handleJumpForensic = useCallback((flagIndex = 0) => {
    setSheetOpen(false);
    const target =
      document.querySelector<HTMLElement>(`[data-forensic-idx="${flagIndex}"]`) ||
      document.querySelector<HTMLElement>("[data-forensic-idx]");
    target?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen(true);
        return;
      }
      if (e.key === "Escape") {
        setPopoverSpan(null);
        setCmdOpen(false);
        session.setAuthOpen(false);
        setExcludeTarget(null);
        setDrawerOpen(false);
        setSheetOpen(false);
        return;
      }
      const tag = (document.activeElement as HTMLElement | null)?.tagName || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || cmdOpen || session.authOpen || excludeTarget) {
        return;
      }

      if (activeView === "report" && report && report.active_spans.length > 0) {
        const lower = e.key.toLowerCase();
        if (lower === "j" || lower === "k") {
          e.preventDefault();
          const dir = lower === "j" ? 1 : -1;
          const idx = report.active_spans.findIndex((s) => s.span_id === activeSpanId);
          const next =
            report.active_spans[
              (idx + dir + report.active_spans.length) % report.active_spans.length
            ];
          const el = document.querySelector<HTMLElement>(
            `[data-span-id="${CSS.escape(next.span_id)}"]`
          );
          if (el) {
            el.scrollIntoView({ behavior: "smooth", block: "center" });
            setTimeout(() => handleOpenPopover(next, el), 140);
          }
        } else if (lower === "e" && activeSourceId && canMutateReport) {
          e.preventDefault();
          const label =
            report.ranked_sources.find((s) => s.corpus_id === activeSourceId)?.title ||
            activeSourceId;
          setExcludeTarget({ kind: "source", id: activeSourceId, label });
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    activeView,
    report,
    activeSpanId,
    activeSourceId,
    canMutateReport,
    cmdOpen,
    session.authOpen,
    session.setAuthOpen,
    excludeTarget,
    handleOpenPopover,
  ]);

  return (
    <div className="studio-shell">
      <a href="#main-workspace" className="skip-link">
        Lewati ke ruang kerja utama
      </a>

      <StudioTopbar
        activeView={activeView}
        onSelectView={(v) => {
          setActiveView(v);
          setPopoverSpan(null);
          setDrawerOpen(false);
          setSheetOpen(false);
        }}
        report={report}
        user={user}
        canMutateReport={canMutateReport}
        activeProviderCount={activeProviderCount}
        theme={session.theme}
        onToggleTheme={session.handleToggleTheme}
        onToggleRail={() => {
          if (window.innerWidth <= 1120) {
            setSheetOpen(false);
            setDrawerOpen((v) => !v);
          } else {
            setRailCollapsed((v) => !v);
          }
        }}
        onOpenCommandPalette={() => setCmdOpen(true)}
        onOpenAuthModal={() => session.setAuthOpen(true)}
        onRescanReport={workspace.handleRescanReport}
        onDownloadCurrentViewPdf={workspace.handleDownloadCurrentViewPdf}
        onDownloadAiReportPdf={workspace.handleDownloadAiReportPdf}
        onDownloadDigitalReceiptPdf={workspace.handleDownloadDigitalReceiptPdf}
        onDownloadOriginalFile={workspace.handleDownloadOriginalFile}
        onDownloadTcaJson={workspace.handleDownloadTcaJson}
        onCopyVerifyLink={() => {
          if (!report) return;
          const url = `${window.location.origin}/verify/${report.receipt_code}`;
          void navigator.clipboard?.writeText(url);
          pushToast(`Tautan verifikasi disalin: /verify/${report.receipt_code}`);
        }}
        downloading={workspace.downloading}
        busy={workspace.busy}
      />

      <main className="workspace-area" id="main-workspace">
        {session.loading ? (
          <div
            className="skeleton-studio"
            aria-busy="true"
            aria-label="Memuat ruang kerja VeriKarya Studio"
          >
            <div className="skeleton-rail">
              <div className="skeleton-bar" style={{ width: "68%", height: 14 }} />
              <div className="skeleton-bar" style={{ width: "100%", height: 48 }} />
              <div className="skeleton-bar" style={{ width: "100%", height: 48 }} />
            </div>
            <div className="skeleton-sheet">
              <div className="skeleton-bar" style={{ width: "38%", height: 12 }} />
              <div className="skeleton-bar" style={{ width: "86%", height: 24, marginTop: 14 }} />
              <div className="skeleton-bar" style={{ width: "52%", height: 14, marginTop: 8 }} />
              <div className="skeleton-bar" style={{ width: "100%", height: 16, marginTop: 28 }} />
              <div className="skeleton-bar" style={{ width: "94%", height: 16, marginTop: 10 }} />
              <div className="skeleton-bar" style={{ width: "88%", height: 16, marginTop: 10 }} />
            </div>
            <div className="skeleton-inspector">
              <div className="skeleton-bar" style={{ width: "44%", height: 38 }} />
              <div className="skeleton-bar" style={{ width: "100%", height: 12, marginTop: 14 }} />
              <div className="skeleton-bar" style={{ width: "100%", height: 56, marginTop: 22 }} />
              <div className="skeleton-bar" style={{ width: "100%", height: 56, marginTop: 10 }} />
            </div>
          </div>
        ) : session.errorMsg ? (
          <div
            style={{
              padding: 40,
              maxWidth: 560,
              margin: "40px auto",
              textAlign: "center",
              background: "var(--surface-sheet)",
              borderRadius: 12,
              boxShadow: "var(--shadow-sheet)",
            }}
          >
            <h1 style={{ margin: "0 0 8px", fontSize: "1.125rem" }}>Koneksi Layanan Terputus</h1>
            <p style={{ margin: "0 0 16px", fontSize: "0.875rem", color: "var(--ink-secondary)" }}>
              {session.errorMsg}
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => window.location.reload()}
            >
              Muat Ulang Studio
            </button>
          </div>
        ) : activeView === "report" ? (
          <div className="proofing-grid">
            <LeftStructureRail
              submissions={submissions}
              activeReport={report}
              collapsed={railCollapsed}
              drawerOpen={drawerOpen}
              zoom={zoom}
              onSelectSubmission={(rid) => void workspace.handleSelectSubmission(rid)}
              onJumpSection={(secId) => {
                setDrawerOpen(false);
                document
                  .getElementById(secId)
                  ?.scrollIntoView({ behavior: "smooth", block: "start" });
              }}
              onChangeZoom={setZoom}
            />

            {report ? (
              <>
                <ProofingCanvas
                  report={report}
                  zoom={zoom}
                  canvasMode={canvasMode}
                  onChangeCanvasMode={handleChangeCanvasMode}
                  activeGroupFilter={activeGroupFilter}
                  activeCategoryFilter={activeCategoryFilter}
                  activeSourceId={activeSourceId}
                  activeSpanId={activeSpanId}
                  activeAiSpanId={activeAiSpanId}
                  popoverSpan={popoverSpan}
                  popoverAiSpan={popoverAiSpan}
                  popoverPos={popoverPos}
                  canMutateReport={canMutateReport}
                  onClickSpan={handleOpenPopover}
                  onClickAiSpan={handleOpenAiPopover}
                  onClosePopover={clearPopover}
                  onStepOccurrence={handleStepOccurrence}
                  onRequestExcludeSource={(cid, label) => {
                    setPopoverSpan(null);
                    setExcludeTarget({ kind: "source", id: cid, label });
                  }}
                  onRequestExcludeSpan={(spId, label) => {
                    setPopoverSpan(null);
                    setExcludeTarget({ kind: "span", id: spId, label });
                  }}
                  onClickForensic={() => {
                    setInspectorTab("flags");
                    if (window.innerWidth <= 959) setSheetOpen(true);
                  }}
                />

                <InspectorPanel
                  report={report}
                  activeTab={inspectorTab}
                  onChangeTab={setInspectorTab}
                  canvasMode={canvasMode}
                  onChangeCanvasMode={handleChangeCanvasMode}
                  activeAiSpanId={activeAiSpanId}
                  onSelectAiSpan={handleSelectAiSpanFromInspector}
                  activeGroupFilter={activeGroupFilter}
                  onToggleGroupFilter={(gid) =>
                    setActiveGroupFilter((prev) => (prev === gid ? null : gid))
                  }
                  activeCategoryFilter={activeCategoryFilter}
                  onToggleCategoryFilter={(cat) =>
                    setActiveCategoryFilter((prev) => (prev === cat ? null : cat))
                  }
                  onClearFilters={() => {
                    setActiveGroupFilter(null);
                    setActiveCategoryFilter(null);
                  }}
                  activeSourceId={activeSourceId}
                  onSelectSource={handleSelectSource}
                  onStepOccurrence={handleStepOccurrence}
                  onRequestExcludeSource={(cid, label) =>
                    setExcludeTarget({ kind: "source", id: cid, label })
                  }
                  onRestoreSource={(cid) =>
                    workspace.handleRestoreSourceForReport(report.report_id, cid)
                  }
                  onRestoreSpan={(spId) =>
                    workspace.handleRestoreSpanForReport(report.report_id, spId)
                  }
                  onRestoreAllExclusions={workspace.handleRestoreAllExclusions}
                  onPatchFilters={workspace.handlePatchFilters}
                  onJumpForensic={handleJumpForensic}
                  pendingTcaEula={workspace.pendingTcaEula}
                  onSyncTca={workspace.handleSyncTca}
                  onAcceptTcaEula={workspace.handleAcceptTcaEula}
                  onOpenTcaViewer={workspace.handleOpenTcaViewer}
                  onDownloadTcaOfficialPdf={workspace.handleDownloadTcaOfficialPdf}
                  sheetOpen={sheetOpen}
                  onCloseSheet={() => setSheetOpen(false)}
                  canMutateReport={canMutateReport}
                  busy={workspace.busy}
                />

                <button
                  type="button"
                  className="mobile-fab"
                  onClick={() => {
                    setDrawerOpen(false);
                    setSheetOpen(true);
                  }}
                >
                  <BarChart3 size={16} />
                  <span className="tabular">Inspektor · {report.similarity_index_pct}%</span>
                </button>
              </>
            ) : (
              <div
                style={{
                  flex: 1,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  padding: 24,
                }}
              >
                <div style={{ textAlign: "center", maxWidth: 420 }}>
                  <h2 style={{ margin: "0 0 8px", fontSize: "1.125rem" }}>
                    {user
                      ? "Belum ada naskah pada akun ini"
                      : "Silakan masuk untuk mengakses VeriKarya Studio"}
                  </h2>
                  <p
                    style={{
                      margin: "0 0 16px",
                      fontSize: "0.875rem",
                      color: "var(--ink-secondary)",
                    }}
                  >
                    {user
                      ? "Unggah PDF, DOCX, TXT, atau Markdown untuk memulai pemindaian 3 korpus."
                      : "Masuk dengan akun institusi Anda untuk memeriksa kemiripan naskah dan mengunduh laporan 1:1 Turnitin."}
                  </p>
                  {user ? (
                    <div style={{ display: "flex", gap: 8, justifyContent: "center", flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => setActiveView("upload")}
                      >
                        Unggah Naskah Baru
                      </button>
                      {canMutateReport && (
                        <button
                          type="button"
                          className="btn btn-secondary"
                          onClick={() => setActiveView("admin")}
                        >
                          Kontrol API Key &amp; Unlock Fitur
                        </button>
                      )}
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => session.setAuthOpen(true)}
                    >
                      Masuk / Daftar Better Auth
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        ) : activeView === "citations" ? (
          <CitationAuditView
            citations={report?.citations || []}
            consistency={report?.citation_consistency || null}
            reverifying={workspace.busy}
            canMutateReport={canMutateReport}
            onReverify={workspace.handleReverifyCitations}
          />
        ) : activeView === "admin" ? (
          <AdminApiSettingsView
            user={user}
            canMutateReport={canMutateReport}
            busy={workspace.busy}
            loading={workspace.loadingCorpus}
            catalog={workspace.providerCatalog}
            unlockStatus={workspace.unlockStatus}
            oaiRepos={workspace.oaiRepos}
            onRefresh={() => workspace.handleLoadCorpusAndCollusion(canMutateReport)}
            onSaveProvider={workspace.handleSaveProviderConfig}
            onDeleteProvider={workspace.handleDeleteProviderConfig}
            onTestProvider={workspace.handleTestProviderConfig}
            onSeedIndonesiaOai={workspace.handleSeedIndonesiaOai}
            onRegisterOaiRepo={workspace.handleRegisterOaiRepo}
            onHarvestOaiRepo={workspace.handleHarvestOaiRepo}
          />
        ) : (
          <UploadPolicyDesk
            activeReport={report}
            scanning={workspace.busy}
            scanStageIdx={workspace.scanStageIdx}
            canMutateReport={canMutateReport}
            corpusDocs={workspace.corpusDocs}
            collusionPairs={workspace.collusionPairs}
            oaiRepos={workspace.oaiRepos}
            providers={workspace.providers}
            loadingCorpus={workspace.loadingCorpus}
            onRefreshCorpusAndCollusion={() =>
              workspace.handleLoadCorpusAndCollusion(canMutateReport)
            }
            onSeedIndonesiaOai={workspace.handleSeedIndonesiaOai}
            onRegisterOaiRepo={workspace.handleRegisterOaiRepo}
            onHarvestOaiRepo={workspace.handleHarvestOaiRepo}
            onSaveProviderConfig={workspace.handleSaveProviderConfig}
            onCreateCorpus={workspace.handleCreateCorpus}
            onDeleteCorpus={workspace.handleDeleteCorpus}
            onUploadFile={workspace.handleUploadFile}
            onUploadBatchFiles={workspace.handleUploadBatchFiles}
            onSubmitText={workspace.handleSubmitText}
            onDeleteActiveSubmission={workspace.handleDeleteActiveSubmission}
          />
        )}
      </main>

      {(drawerOpen || sheetOpen) && (
        <div
          className="drawer-scrim"
          onClick={() => {
            setDrawerOpen(false);
            setSheetOpen(false);
          }}
        />
      )}

      {excludeTarget && (
        <ExcludeAuditModal
          targetKind={excludeTarget.kind}
          sourceTitle={excludeTarget.label}
          busy={workspace.busy}
          onCancel={() => setExcludeTarget(null)}
          onConfirm={(reason) => workspace.handleConfirmExclude(excludeTarget, reason)}
        />
      )}

      {cmdOpen && (
        <CommandPaletteModal
          submissions={submissions}
          report={report}
          canMutateReport={canMutateReport}
          onClose={() => setCmdOpen(false)}
          onSelectSubmission={(rid) => void workspace.handleSelectSubmission(rid)}
          onJumpSection={(secId) => {
            setActiveView("report");
            setTimeout(
              () => document.getElementById(secId)?.scrollIntoView({ behavior: "smooth" }),
              50
            );
          }}
          onJumpSource={(src) => {
            setActiveView("report");
            setInspectorTab("sources");
            setActiveSourceId(src.corpus_id);
            const first = report?.active_spans.find((s) => s.corpus_id === src.corpus_id);
            if (first) {
              setTimeout(() => {
                document
                  .querySelector<HTMLElement>(`[data-span-id="${CSS.escape(first.span_id)}"]`)
                  ?.scrollIntoView({ behavior: "smooth", block: "center" });
              }, 60);
            }
          }}
          onToggleFilter={(field) => {
            if (!report) return;
            void workspace.handlePatchFilters({ [field]: !report.filters[field] });
          }}
          onToggleTheme={session.handleToggleTheme}
          onExportPdf={() => void workspace.handleDownloadCurrentViewPdf()}
        />
      )}

      {session.authOpen && (
        <AuthSessionModal
          user={user}
          onClose={() => session.setAuthOpen(false)}
          onLogout={session.handleLogout}
          onDemoRole={session.handleDemoRole}
          onLogin={session.handleLogin}
          onRegister={session.handleRegister}
        />
      )}

      <div className="toast-region" aria-live="polite" aria-atomic="true">
        {toasts.map((t) => (
          <div className="toast-card" key={t.id}>
            <span>{t.message}</span>
            {t.actionLabel && t.onAction && (
              <button
                type="button"
                className="toast-action"
                onClick={() => {
                  t.onAction?.();
                  dismissToast(t.id);
                }}
              >
                {t.actionLabel}
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
