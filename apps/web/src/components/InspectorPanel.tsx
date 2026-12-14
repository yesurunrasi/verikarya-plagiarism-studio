"use client";

import React, { useMemo, useState } from "react";
import { X } from "lucide-react";
import type {
  AiSpanDTO,
  CanvasHighlightMode,
  FullReportResponse,
  RankedSourceDTO,
} from "../lib/types";
import { InspectorAiTab } from "./inspector/InspectorAiTab";
import { InspectorFlagsTab } from "./inspector/InspectorFlagsTab";
import { InspectorSourceList } from "./inspector/InspectorSourceList";
import { InspectorSummary } from "./inspector/InspectorSummary";
import { ProviderSyncPanel, type PendingTcaEula } from "./inspector/ProviderSyncPanel";

export type InspectorTab = "groups" | "sources" | "ai" | "flags";

interface InspectorPanelProps {
  report: FullReportResponse;
  activeTab: InspectorTab;
  onChangeTab: (tab: InspectorTab) => void;
  canvasMode: CanvasHighlightMode;
  onChangeCanvasMode: (mode: CanvasHighlightMode) => void;
  activeAiSpanId: string | null;
  onSelectAiSpan: (span: AiSpanDTO) => void;
  activeGroupFilter: string | null;
  onToggleGroupFilter: (groupId: string) => void;
  activeCategoryFilter: string | null;
  onToggleCategoryFilter: (cat: string) => void;
  onClearFilters: () => void;
  activeSourceId: string | null;
  onSelectSource: (source: RankedSourceDTO) => void;
  onStepOccurrence: (corpusId: string, dir: -1 | 1) => void;
  onRequestExcludeSource: (corpusId: string, label: string) => void;
  onRestoreSource: (corpusId: string) => Promise<void>;
  onRestoreSpan: (spanId: string) => Promise<void>;
  onRestoreAllExclusions: () => Promise<void>;
  onPatchFilters: (patch: Partial<FullReportResponse["filters"]>) => Promise<void>;
  onJumpForensic: (flagIndex?: number) => void;
  pendingTcaEula: PendingTcaEula | null;
  onSyncTca: () => Promise<void>;
  onAcceptTcaEula: (version: string) => Promise<void>;
  onOpenTcaViewer: () => Promise<void>;
  onDownloadTcaOfficialPdf: () => Promise<void>;
  sheetOpen: boolean;
  onCloseSheet: () => void;
  canMutateReport?: boolean;
  busy: boolean;
}

const MATCH_GROUP_META = [
  {
    id: "not_cited",
    label: "Tanpa Sitasi & Kutipan",
    desc: "Teks identik tanpa tanda kutip dan tanpa rujukan sumber",
    colorVar: "var(--src-1-bar)",
  },
  {
    id: "missing_quotes",
    label: "Tanpa Tanda Kutip",
    desc: "Sudah menyertakan sitasi namun kutipan langsung belum diapit tanda petik",
    colorVar: "var(--src-3-bar)",
  },
  {
    id: "missing_citation",
    label: "Tanpa Rujukan",
    desc: "Teks berada dalam tanda kutip namun belum mencantumkan sitasi sumber",
    colorVar: "var(--src-2-bar)",
  },
  {
    id: "cited_quoted",
    label: "Tersitasi & Dikutip",
    desc: "Teks dikutip langsung dengan tanda petik dan rujukan lengkap",
    colorVar: "var(--src-4-bar)",
  },
];

export function InspectorPanel({
  report,
  activeTab,
  onChangeTab,
  canvasMode,
  onChangeCanvasMode,
  activeAiSpanId,
  onSelectAiSpan,
  activeGroupFilter,
  onToggleGroupFilter,
  activeCategoryFilter,
  onToggleCategoryFilter,
  onClearFilters,
  activeSourceId,
  onSelectSource,
  onStepOccurrence,
  onRequestExcludeSource,
  onRestoreSource,
  onRestoreSpan,
  onRestoreAllExclusions,
  onPatchFilters,
  onJumpForensic,
  pendingTcaEula,
  onSyncTca,
  onAcceptTcaEula,
  onOpenTcaViewer,
  onDownloadTcaOfficialPdf,
  sheetOpen,
  onCloseSheet,
  canMutateReport = true,
  busy,
}: InspectorPanelProps) {
  const [showOverlaps, setShowOverlaps] = useState(false);

  const sourcePool = useMemo(() => {
    if (showOverlaps && report.all_sources.length > 0) {
      return report.all_sources;
    }
    return report.ranked_sources;
  }, [showOverlaps, report.all_sources, report.ranked_sources]);

  const filteredSources = useMemo(() => {
    const groupCorpusIds = activeGroupFilter
      ? new Set(
          report.active_spans
            .filter((sp) => sp.match_group === activeGroupFilter)
            .map((sp) => sp.corpus_id)
        )
      : null;

    return sourcePool.filter((src) => {
      if (activeCategoryFilter && src.source_category !== activeCategoryFilter) return false;
      if (groupCorpusIds && !groupCorpusIds.has(src.corpus_id)) return false;
      return true;
    });
  }, [sourcePool, report.active_spans, activeCategoryFilter, activeGroupFilter]);

  return (
    <aside
      className={`inspector-pane${sheetOpen ? " sheet-open" : ""}`}
      aria-label="Inspektor Kemiripan dan Integritas"
    >
      <div className="inspector-drag-handle">
        <span style={{ width: 32 }} />
        <div className="drag-bar" aria-hidden="true" />
        <button
          type="button"
          className="icon-btn"
          onClick={onCloseSheet}
          aria-label="Tutup panel inspektor"
        >
          <X size={16} />
        </button>
      </div>

      <InspectorSummary
        report={report}
        activeCategoryFilter={activeCategoryFilter}
        onToggleCategoryFilter={onToggleCategoryFilter}
      />

      <div className="inspector-tabs" role="tablist" aria-label="Tab Inspektor">
        <button
          type="button"
          className="insp-tab"
          role="tab"
          aria-selected={activeTab === "groups"}
          onClick={() => onChangeTab("groups")}
        >
          Grup Cocok
        </button>
        <button
          type="button"
          className="insp-tab"
          role="tab"
          aria-selected={activeTab === "sources"}
          onClick={() => onChangeTab("sources")}
        >
          Sumber ({showOverlaps ? sourcePool.length : report.ranked_sources.length})
        </button>
        <button
          type="button"
          className="insp-tab"
          role="tab"
          aria-selected={activeTab === "ai"}
          onClick={() => onChangeTab("ai")}
        >
          AI ({report.ai_detection?.display_label || "N/A"})
        </button>
        <button
          type="button"
          className="insp-tab"
          role="tab"
          aria-selected={activeTab === "flags"}
          onClick={() => onChangeTab("flags")}
        >
          <span>Filter &amp; Flag</span>
          {report.forensic_flags.length > 0 && <span className="flag-dot" aria-hidden="true" />}
        </button>
      </div>

      <div className="inspector-body">
        {(activeGroupFilter || activeCategoryFilter) && (
          <div className="active-filter-bar">
            <span>Filter aktif diterapkan</span>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={onClearFilters}
              style={{ color: "var(--accent)" }}
            >
              Reset
            </button>
          </div>
        )}

        {activeTab === "groups" && (
          <>
            <div>
              {MATCH_GROUP_META.map((g) => {
                const stat = report.match_groups[g.id];
                return (
                  <button
                    key={g.id}
                    type="button"
                    className="group-row"
                    aria-pressed={activeGroupFilter === g.id}
                    onClick={() => onToggleGroupFilter(g.id)}
                  >
                    <div className="group-row-main">
                      <div className="group-row-title">
                        <span
                          className="group-indicator"
                          style={{ background: g.colorVar }}
                          aria-hidden="true"
                        />
                        <span>{g.label}</span>
                      </div>
                      <span className="group-row-desc">{g.desc}</span>
                    </div>
                    <div className="group-row-stat">
                      <span className="group-pct tabular">{stat ? stat.similarity_pct : 0}%</span>
                      <span className="group-count tabular">{stat ? stat.block_count : 0} blok</span>
                    </div>
                  </button>
                );
              })}
            </div>
            <div className="sources-util">
              <span>Primary Sources ({filteredSources.length})</span>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => onChangeTab("sources")}
              >
                Lihat semua
              </button>
            </div>
            <InspectorSourceList
              sources={filteredSources}
              activeSourceId={activeSourceId}
              showOverlaps={showOverlaps}
              canMutateReport={canMutateReport}
              busy={busy}
              onSelectSource={onSelectSource}
              onStepOccurrence={onStepOccurrence}
              onRequestExclude={onRequestExcludeSource}
            />
          </>
        )}

        {activeTab === "sources" && (
          <>
            <div className="sources-util">
              <span>Tampilkan sumber tumpang-tindih</span>
              <button
                type="button"
                className="toggle-switch"
                role="switch"
                aria-checked={showOverlaps}
                aria-label="Tampilkan sumber tumpang-tindih"
                onClick={() => setShowOverlaps((v) => !v)}
              >
                <span className="toggle-thumb" />
              </button>
            </div>
            <InspectorSourceList
              sources={filteredSources}
              activeSourceId={activeSourceId}
              showOverlaps={showOverlaps}
              canMutateReport={canMutateReport}
              busy={busy}
              onSelectSource={onSelectSource}
              onStepOccurrence={onStepOccurrence}
              onRequestExclude={onRequestExcludeSource}
            />
          </>
        )}

        {activeTab === "ai" && (
          <InspectorAiTab
            report={report}
            canvasMode={canvasMode}
            activeAiSpanId={activeAiSpanId}
            onChangeCanvasMode={onChangeCanvasMode}
            onSelectAiSpan={onSelectAiSpan}
          />
        )}

        {activeTab === "flags" && (
          <>
            <InspectorFlagsTab
              report={report}
              canMutateReport={canMutateReport}
              busy={busy}
              onPatchFilters={onPatchFilters}
              onRestoreSource={onRestoreSource}
              onRestoreSpan={onRestoreSpan}
              onRestoreAllExclusions={onRestoreAllExclusions}
              onJumpForensic={onJumpForensic}
            />
            <ProviderSyncPanel
              report={report}
              canMutateReport={canMutateReport}
              busy={busy}
              pendingEula={pendingTcaEula}
              onSyncTca={onSyncTca}
              onAcceptTcaEula={onAcceptTcaEula}
              onOpenTcaViewer={onOpenTcaViewer}
              onDownloadTcaOfficialPdf={onDownloadTcaOfficialPdf}
            />
          </>
        )}
      </div>
    </aside>
  );
}
