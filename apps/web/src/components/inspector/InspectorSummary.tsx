"use client";

import React from "react";
import type { FullReportResponse } from "../../lib/types";

interface InspectorSummaryProps {
  report: FullReportResponse;
  activeCategoryFilter: string | null;
  onToggleCategoryFilter: (cat: string) => void;
}

export const InspectorSummary = React.memo(function InspectorSummary({
  report,
  activeCategoryFilter,
  onToggleCategoryFilter,
}: InspectorSummaryProps) {
  const threshold = Math.round(report.tenant_threshold_pct || 20);
  const dangerLimit = Math.max(threshold + 15, 35);
  const scoreCls =
    report.similarity_index_pct <= threshold
      ? "safe"
      : report.similarity_index_pct <= dangerLimit
      ? "warn"
      : "danger";
  const verdictText =
    report.similarity_index_pct <= threshold
      ? `Lolos batas ${threshold}%`
      : report.similarity_index_pct <= dangerLimit
      ? `Di atas batas ${threshold}%`
      : `Risiko tinggi (>${dangerLimit}%)`;

  const sumCat = Math.max(
    1,
    report.publications_pct + report.internet_sources_pct + report.student_papers_pct
  );
  const wPub = (report.publications_pct / sumCat) * report.similarity_index_pct;
  const wWeb = (report.internet_sources_pct / sumCat) * report.similarity_index_pct;
  const wStudent = (report.student_papers_pct / sumCat) * report.similarity_index_pct;

  return (
    <div className="inspector-summary">
      <div className="score-row">
        <div className="score-figure-wrap">
          <span className={`score-big tabular ${scoreCls}`} id="score-readout">
            {report.similarity_index_pct}%
          </span>
          <span className="score-words tabular">
            {report.matched_words.toLocaleString("id-ID")} /{" "}
            {report.word_count.toLocaleString("id-ID")} kata
          </span>
        </div>
        <span className={`verdict-pill ${scoreCls}`}>{verdictText}</span>
      </div>

      <div className="bullet-chart" aria-label="Komposisi tiga kategori indeks Turnitin">
        <div className="bullet-track-wrap">
          <div className="bullet-segments">
            <button
              type="button"
              className={`bullet-seg pub${activeCategoryFilter && activeCategoryFilter !== "PUBLICATION" ? " dim" : ""}`}
              style={{ width: `${wPub.toFixed(1)}%`, border: 0, padding: 0 }}
              onClick={() => onToggleCategoryFilter("PUBLICATION")}
              title={`Publications: ${report.publications_pct}%`}
              aria-label={`Filter Publikasi (${report.publications_pct}%)`}
              aria-pressed={activeCategoryFilter === "PUBLICATION"}
            />
            <button
              type="button"
              className={`bullet-seg web${activeCategoryFilter && activeCategoryFilter !== "INTERNET" ? " dim" : ""}`}
              style={{ width: `${wWeb.toFixed(1)}%`, border: 0, padding: 0 }}
              onClick={() => onToggleCategoryFilter("INTERNET")}
              title={`Internet Sources: ${report.internet_sources_pct}%`}
              aria-label={`Filter Internet (${report.internet_sources_pct}%)`}
              aria-pressed={activeCategoryFilter === "INTERNET"}
            />
            <button
              type="button"
              className={`bullet-seg repo${activeCategoryFilter && activeCategoryFilter !== "STUDENT_PAPER" ? " dim" : ""}`}
              style={{ width: `${wStudent.toFixed(1)}%`, border: 0, padding: 0 }}
              onClick={() => onToggleCategoryFilter("STUDENT_PAPER")}
              title={`Student Papers: ${report.student_papers_pct}%`}
              aria-label={`Filter Repositori Mahasiswa (${report.student_papers_pct}%)`}
              aria-pressed={activeCategoryFilter === "STUDENT_PAPER"}
            />
          </div>
          <div
            className="bullet-threshold"
            style={{ left: `${Math.min(95, Math.max(5, threshold))}%` }}
            title={`Batas toleransi kampus ${threshold}%`}
          />
        </div>

        <div className="corpus-legend">
          <button
            type="button"
            className="corpus-chip"
            aria-pressed={activeCategoryFilter === "PUBLICATION"}
            onClick={() => onToggleCategoryFilter("PUBLICATION")}
          >
            <span className="corpus-dot pub" aria-hidden="true" />
            <span>Publikasi</span>
            <strong className="tabular">{report.publications_pct}%</strong>
          </button>
          <button
            type="button"
            className="corpus-chip"
            aria-pressed={activeCategoryFilter === "INTERNET"}
            onClick={() => onToggleCategoryFilter("INTERNET")}
          >
            <span className="corpus-dot web" aria-hidden="true" />
            <span>Internet</span>
            <strong className="tabular">{report.internet_sources_pct}%</strong>
          </button>
          <button
            type="button"
            className="corpus-chip"
            aria-pressed={activeCategoryFilter === "STUDENT_PAPER"}
            onClick={() => onToggleCategoryFilter("STUDENT_PAPER")}
          >
            <span className="corpus-dot repo" aria-hidden="true" />
            <span>Repositori</span>
            <strong className="tabular">{report.student_papers_pct}%</strong>
          </button>
        </div>

        {report.ai_detection && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
              paddingTop: 8,
              marginTop: 4,
              borderTop: "1px solid var(--border-hairline)",
              fontSize: "0.75rem",
            }}
            title={report.ai_detection.calibration_note}
          >
            <span style={{ color: "var(--ink-secondary)", fontWeight: 500 }}>
              Indikator AI Writing (Turnitin 2026)
            </span>
            <span
              className={`verdict-pill tabular ${
                report.ai_detection.status === "DETECTED"
                  ? "warn"
                  : report.ai_detection.status === "CLEAN"
                  ? "safe"
                  : ""
              }`}
              style={
                report.ai_detection.status !== "DETECTED" &&
                report.ai_detection.status !== "CLEAN"
                  ? { background: "var(--surface-hover)", color: "var(--ink-secondary)" }
                  : undefined
              }
            >
              AI {report.ai_detection.display_label}
            </span>
          </div>
        )}
      </div>
    </div>
  );
});
