"use client";

import React, { useMemo } from "react";
import { buildSpanSearchIndex, findIntersectingSpans } from "../lib/studio-utils";
import type { FullReportResponse, SubmissionListItem } from "../lib/types";

interface LeftStructureRailProps {
  submissions: SubmissionListItem[];
  activeReport: FullReportResponse | null;
  collapsed: boolean;
  drawerOpen: boolean;
  zoom: 85 | 100 | 115;
  onSelectSubmission: (reportId: string) => void;
  onJumpSection: (sectionId: string) => void;
  onChangeZoom: (zoom: 85 | 100 | 115) => void;
}

function scoreBandClass(pct: number, threshold = 20): "safe" | "warn" | "danger" {
  const safeLimit = Math.max(1, Math.round(threshold || 20));
  const warnLimit = Math.max(safeLimit + 15, 35);
  if (pct <= safeLimit) return "safe";
  if (pct <= warnLimit) return "warn";
  return "danger";
}

export function LeftStructureRail({
  submissions,
  activeReport,
  collapsed,
  drawerOpen,
  zoom,
  onSelectSubmission,
  onJumpSection,
  onChangeZoom,
}: LeftStructureRailProps) {
  const sectionColorsById = useMemo(() => {
    const map = new Map<string, number[]>();
    if (!activeReport || activeReport.sections.length === 0) return map;
    const sorted = [...activeReport.active_spans].sort(
      (a, b) => a.doc_char_start - b.doc_char_start
    );
    const prefixMaxEnd = buildSpanSearchIndex(sorted);
    for (const sec of activeReport.sections) {
      const secSpans = findIntersectingSpans(sorted, prefixMaxEnd, sec.char_start, sec.char_end);
      map.set(sec.id, Array.from(new Set(secSpans.map((sp) => sp.color_index))).slice(0, 4));
    }
    return map;
  }, [activeReport]);
  return (
    <aside
      className={`left-rail${collapsed ? " collapsed" : ""}${drawerOpen ? " drawer-open" : ""}`}
      aria-label="Struktur Naskah dan Daftar Dokumen"
    >
      <div className="rail-scroll">
        <div>
          <h2 className="rail-group-title">Naskah Terpindai ({submissions.length})</h2>
          <div className="rail-list">
            {submissions.map((item) => {
              const isCurrent = activeReport?.report_id === item.report_id;
              return (
                <button
                  key={item.submission_id}
                  type="button"
                  className="rail-doc-btn"
                  aria-current={isCurrent ? "true" : undefined}
                  onClick={() => onSelectSubmission(item.report_id)}
                >
                  <div className="rail-doc-top">
                    <span className="rail-doc-name">{item.filename}</span>
                    <span
                      className={`rail-doc-score tabular ${scoreBandClass(
                        item.similarity_index_pct,
                        activeReport?.tenant_threshold_pct ?? 20
                      )}`}
                    >
                      {item.similarity_index_pct}%
                    </span>
                  </div>
                  <span className="rail-doc-meta tabular">
                    ID {item.numeric_submission_id} · {item.word_count.toLocaleString("id-ID")} kata
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {activeReport && activeReport.sections.length > 0 && (
          <div>
            <h2 className="rail-group-title">Peta Bagian</h2>
            <div className="rail-list">
              {activeReport.sections.map((sec) => {
                const uniqueColors = sectionColorsById.get(sec.id) ?? [];
                return (
                  <button
                    key={sec.id}
                    type="button"
                    className="outline-btn"
                    onClick={() => onJumpSection(sec.id)}
                  >
                    <span className="outline-label">{sec.title}</span>
                    <span className="outline-dots" aria-hidden="true">
                      {uniqueColors.map((c) => (
                        <span key={c} className="outline-dot" style={{ background: `var(--src-${c}-bar)` }} />
                      ))}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div>
          <h2 className="rail-group-title">Skala Baca</h2>
          <div className="zoom-strip" role="group" aria-label="Skala tampilan naskah">
            {([85, 100, 115] as const).map((z) => (
              <button
                key={z}
                type="button"
                className="zoom-opt tabular"
                aria-pressed={zoom === z}
                onClick={() => onChangeZoom(z)}
              >
                {z}%
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="rail-footer">
        <div className="shortcut-row">
          <span>Navigasi cocok</span>
          <span>
            <span className="kbd">J</span> <span className="kbd">K</span>
          </span>
        </div>
        <div className="shortcut-row">
          <span>Kecualikan aktif</span>
          <span className="kbd">E</span>
        </div>
        <div className="shortcut-row">
          <span>Palet perintah</span>
          <span className="kbd">Ctrl K</span>
        </div>
      </div>
    </aside>
  );
}
