"use client";

import React from "react";
import { Cpu, Eye, Info, Sparkles } from "lucide-react";
import type { AiSpanDTO, CanvasHighlightMode, FullReportResponse } from "../../lib/types";

interface InspectorAiTabProps {
  report: FullReportResponse;
  canvasMode: CanvasHighlightMode;
  activeAiSpanId: string | null;
  onChangeCanvasMode: (mode: CanvasHighlightMode) => void;
  onSelectAiSpan: (span: AiSpanDTO) => void;
}

const LANG_LABELS: Record<string, string> = {
  id: "Bahasa Indonesia",
  en: "Bahasa Inggris",
  mixed: "Campuran ID/EN",
  other: "Lainnya",
};

export const InspectorAiTab = React.memo(function InspectorAiTab({
  report,
  canvasMode,
  activeAiSpanId,
  onChangeCanvasMode,
  onSelectAiSpan,
}: InspectorAiTabProps) {
  const ai = report.ai_detection;
  if (!ai) {
    return (
      <div className="empty-inspector">
        Data deteksi penulisan AI belum tersedia untuk laporan ini. Jalankan pindai ulang untuk
        memperbarui analisis AI.
      </div>
    );
  }

  const isHeuristic = ai.provider.startsWith("verikarya-stylometric");
  const statusTone =
    ai.status === "DETECTED" ? "warn" : ai.status === "CLEAN" ? "safe" : "neutral";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div
        style={{
          border: "1px solid var(--border-hairline)",
          borderRadius: "var(--radius-md)",
          padding: 12,
          background: "var(--surface-rail)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <Cpu size={15} color="var(--accent)" />
            <strong style={{ fontSize: "0.84375rem" }}>Indikator AI Writing</strong>
          </div>
          <span
            className={`verdict-pill tabular ${statusTone === "neutral" ? "" : statusTone}`}
            style={
              statusTone === "neutral"
                ? { background: "var(--surface-active)", color: "var(--ink-secondary)" }
                : undefined
            }
          >
            {ai.display_label}
          </span>
        </div>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 6,
            marginTop: 8,
            fontSize: "0.71875rem",
          }}
        >
          <span className="secondary-badge">
            Bahasa: {LANG_LABELS[ai.detected_language] || ai.detected_language.toUpperCase()}
          </span>
          <span
            className="secondary-badge"
            style={
              isHeuristic
                ? { background: "var(--status-warn-wash)", color: "var(--status-warn)" }
                : { background: "var(--accent-wash)", color: "var(--accent)" }
            }
          >
            {isHeuristic ? "Heuristik Non-Neural" : `Neural: ${ai.provider}`}
          </span>
          <span className="secondary-badge tabular">
            {ai.qualifying_word_count.toLocaleString("id-ID")} kata prosa
          </span>
        </div>

        <div style={{ marginTop: 10, display: "flex", gap: 8 }}>
          <button
            type="button"
            className={`btn btn-sm ${canvasMode === "ai" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => onChangeCanvasMode(canvasMode === "ai" ? "similarity" : "ai")}
          >
            <Eye size={13} />
            <span>
              {canvasMode === "ai" ? "Tampilan Sorotan AI Aktif" : "Tampilkan Sorotan AI di Kanvas"}
            </span>
          </button>
        </div>
      </div>

      <div
        role="note"
        style={{
          display: "flex",
          gap: 8,
          padding: "10px 12px",
          borderRadius: "var(--radius-sm)",
          background: "var(--accent-wash)",
          color: "var(--ink-primary)",
          fontSize: "0.75rem",
          lineHeight: 1.45,
        }}
      >
        <Info size={15} color="var(--accent)" style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Kalibrasi Turnitin 2026:</strong> {ai.calibration_note}
        </div>
      </div>

      {ai.status === "LOW_CONFIDENCE_MASKED" && (
        <div className="readonly-notice" role="status">
          Skor terdeteksi pada rentang 1%–19% (<strong>*%</strong>). Sesuai standar Turnitin 2026,
          seluruh sorotan blok AI disembunyikan untuk mencegah tuduhan positif palsu.
        </div>
      )}

      {ai.status === "UNAVAILABLE" && (
        <div className="readonly-notice" role="status">
          Naskah belum memenuhi syarat minimum 300 kata teks prosa berkesinambungan (daftar pustaka
          dan tabel dikecualikan).
        </div>
      )}

      {ai.status === "DETECTED" && ai.spans.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div style={{ fontSize: "0.75rem", fontWeight: 600, color: "var(--ink-secondary)" }}>
            Blok Prosa Terindikasi AI ({ai.spans.length})
          </div>
          {ai.spans.map((sp, idx) => {
            const isParaphrased = sp.label.toUpperCase() === "AI_PARAPHRASED";
            const active = activeAiSpanId === sp.span_id;
            return (
              <button
                key={sp.span_id || `ai-sp-${idx}`}
                type="button"
                className="group-row"
                aria-pressed={active}
                onClick={() => {
                  onChangeCanvasMode("ai");
                  onSelectAiSpan(sp);
                }}
              >
                <div className="group-row-main">
                  <div className="group-row-title">
                    <span
                      className="group-indicator"
                      style={{
                        background: isParaphrased ? "var(--status-warn)" : "var(--accent)",
                      }}
                      aria-hidden="true"
                    />
                    <Sparkles
                      size={12}
                      color={isParaphrased ? "var(--status-warn)" : "var(--accent)"}
                    />
                    <span>
                      {isParaphrased ? "AI + Parafrase" : "Terindikasi AI"} #{idx + 1}
                    </span>
                  </div>
                  <span className="group-row-desc" style={{ marginTop: 3 }}>
                    &quot;{sp.excerpt.slice(0, 110)}
                    {sp.excerpt.length > 110 ? "..." : ""}&quot;
                  </span>
                </div>
                <div className="group-row-stat">
                  <span className="group-pct tabular">{Math.round(sp.probability * 100)}%</span>
                  <span className="group-count tabular">{sp.word_count} kata</span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
});
