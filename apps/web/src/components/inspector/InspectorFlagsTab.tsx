"use client";

import React, { useState } from "react";
import type { FullReportResponse } from "../../lib/types";

interface InspectorFlagsTabProps {
  report: FullReportResponse;
  canMutateReport: boolean;
  busy: boolean;
  onPatchFilters: (patch: Partial<FullReportResponse["filters"]>) => Promise<void>;
  onRestoreSource: (corpusId: string) => Promise<void>;
  onRestoreSpan: (spanId: string) => Promise<void>;
  onRestoreAllExclusions: () => Promise<void>;
  onJumpForensic: (flagIndex?: number) => void;
}

export const InspectorFlagsTab = React.memo(function InspectorFlagsTab({
  report,
  canMutateReport,
  busy,
  onPatchFilters,
  onRestoreSource,
  onRestoreSpan,
  onRestoreAllExclusions,
  onJumpForensic,
}: InspectorFlagsTabProps) {
  const [showAllFlags, setShowAllFlags] = useState(false);
  const locked = busy || !canMutateReport;
  const maxWords = Math.max(8, report.max_exclude_small_match_words || 40);
  const visibleFlags = showAllFlags ? report.forensic_flags : report.forensic_flags.slice(0, 5);
  const totalExclusions = report.excluded_source_ids.length + report.excluded_span_ids.length;

  return (
    <>
      <div className="insp-section">
        <h3 className="insp-section-title">Filter Pengecualian Real-Time</h3>
        {!canMutateReport && (
          <div className="readonly-notice" role="status">
            Mode baca mahasiswa: pengubahan filter resmi dan pengecualian sumber hanya tersedia
            untuk Dosen/Reviewer.
          </div>
        )}

        <div className="filter-row">
          <div className="filter-text">
            <span className="filter-label">Kecualikan kutipan langsung</span>
            <span className="filter-help">Abaikan teks di dalam tanda petik (&quot;...&quot;)</span>
          </div>
          <button
            type="button"
            className="toggle-switch"
            role="switch"
            disabled={locked}
            aria-checked={report.filters.exclude_quotes}
            aria-label="Kecualikan kutipan langsung"
            onClick={() => void onPatchFilters({ exclude_quotes: !report.filters.exclude_quotes })}
          >
            <span className="toggle-thumb" />
          </button>
        </div>

        <div className="filter-row">
          <div className="filter-text">
            <span className="filter-label">Kecualikan Daftar Pustaka</span>
            <span className="filter-help">Abaikan bagian referensi di akhir naskah</span>
          </div>
          <button
            type="button"
            className="toggle-switch"
            role="switch"
            disabled={locked}
            aria-checked={report.filters.exclude_bibliography}
            aria-label="Kecualikan Daftar Pustaka"
            onClick={() =>
              void onPatchFilters({ exclude_bibliography: !report.filters.exclude_bibliography })
            }
          >
            <span className="toggle-thumb" />
          </button>
        </div>

        <div className="filter-row">
          <div className="filter-text">
            <span className="filter-label">Kecualikan Abstrak</span>
            <span className="filter-help">Abaikan bagian Abstrak atau Abstract di awal naskah</span>
          </div>
          <button
            type="button"
            className="toggle-switch"
            role="switch"
            disabled={locked}
            aria-checked={report.filters.exclude_abstract}
            aria-label="Kecualikan Abstrak"
            onClick={() =>
              void onPatchFilters({ exclude_abstract: !report.filters.exclude_abstract })
            }
          >
            <span className="toggle-thumb" />
          </button>
        </div>

        <div className="filter-row">
          <div className="filter-text">
            <span className="filter-label">Abaikan rujukan standar singkat</span>
            <span className="filter-help">Frasa sitasi ringkas dan keterangan umum</span>
          </div>
          <button
            type="button"
            className="toggle-switch"
            role="switch"
            disabled={locked}
            aria-checked={report.filters.exclude_citations}
            aria-label="Abaikan rujukan standar singkat"
            onClick={() =>
              void onPatchFilters({ exclude_citations: !report.filters.exclude_citations })
            }
          >
            <span className="toggle-thumb" />
          </button>
        </div>

        <div className="filter-row">
          <div className="filter-text">
            <span className="filter-label">Batas minimum cocok kecil</span>
            <span className="filter-help">
              Kecualikan blok di bawah N kata (batas institusi maks. {maxWords})
            </span>
          </div>
          <div className="stepper" role="group" aria-label="Batas kata minimum">
            <button
              type="button"
              className="stepper-btn"
              disabled={locked || report.filters.exclude_small_match_words <= 0}
              onClick={() =>
                void onPatchFilters({
                  exclude_small_match_words: Math.max(
                    0,
                    report.filters.exclude_small_match_words - 2
                  ),
                })
              }
              aria-label="Kurangi batas kata"
            >
              &#8722;
            </button>
            <span className="stepper-val tabular">{report.filters.exclude_small_match_words}</span>
            <button
              type="button"
              className="stepper-btn"
              disabled={locked || report.filters.exclude_small_match_words >= maxWords}
              onClick={() =>
                void onPatchFilters({
                  exclude_small_match_words: Math.min(
                    maxWords,
                    report.filters.exclude_small_match_words + 2
                  ),
                })
              }
              aria-label="Tambah batas kata"
            >
              +
            </button>
          </div>
        </div>

        <div className="filter-row">
          <div className="filter-text">
            <span className="filter-label">Kecualikan sumber kecil (%)</span>
            <span className="filter-help">
              Abaikan sumber dengan kontribusi di bawah N% (0 = nonaktif)
            </span>
          </div>
          <div className="stepper" role="group" aria-label="Batas persentase sumber kecil">
            <button
              type="button"
              className="stepper-btn"
              disabled={locked || report.filters.exclude_small_match_pct <= 0}
              onClick={() =>
                void onPatchFilters({
                  exclude_small_match_pct: Math.max(
                    0,
                    report.filters.exclude_small_match_pct - 1
                  ),
                })
              }
              aria-label="Kurangi batas persentase"
            >
              &#8722;
            </button>
            <span className="stepper-val tabular">{report.filters.exclude_small_match_pct}%</span>
            <button
              type="button"
              className="stepper-btn"
              disabled={locked || report.filters.exclude_small_match_pct >= 25}
              onClick={() =>
                void onPatchFilters({
                  exclude_small_match_pct: Math.min(
                    25,
                    report.filters.exclude_small_match_pct + 1
                  ),
                })
              }
              aria-label="Tambah batas persentase"
            >
              +
            </button>
          </div>
        </div>
      </div>

      <div className="insp-section">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 8,
          }}
        >
          <h3 className="insp-section-title" style={{ margin: 0 }}>
            Pemeriksaan Integritas Forensik ({report.forensic_flags.length})
          </h3>
          {report.forensic_flags.length > 5 && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setShowAllFlags((v) => !v)}
            >
              {showAllFlags ? "Ringkas" : `Tampilkan Semua (${report.forensic_flags.length})`}
            </button>
          )}
        </div>
        {visibleFlags.length > 0 ? (
          visibleFlags.map((flag, i) => (
            <div
              className="forensic-panel"
              key={`${flag.char_offset}-${i}`}
              style={{ marginBottom: 10 }}
            >
              <div className="forensic-head">
                <span>Temuan {flag.flag_type}</span>
                <span className="mono" style={{ fontSize: "0.71875rem" }}>
                  {flag.severity}
                </span>
              </div>
              <p style={{ margin: 0, fontSize: "0.75rem" }}>{flag.description}</p>
              <div className="glyph-compare">
                <div className="glyph-cell">
                  <span className="excerpt-label">Glif di Naskah</span>
                  <span className="glyph-char">{flag.bad_char}</span>
                  <span className="glyph-code">{flag.bad_codepoint}</span>
                </div>
                <div className="glyph-cell">
                  <span className="excerpt-label">Standar Referensi</span>
                  <span className="glyph-char">{flag.expected_char || "-"}</span>
                  <span className="glyph-code">{flag.expected_codepoint}</span>
                </div>
              </div>
              <button
                type="button"
                className="btn btn-danger-outline btn-sm"
                onClick={() => onJumpForensic(i)}
                style={{ alignSelf: "flex-start" }}
              >
                Sorot di Naskah
              </button>
            </div>
          ))
        ) : (
          <div style={{ fontSize: "0.8125rem", color: "var(--status-safe)", fontWeight: 500 }}>
            Tidak ditemukan karakter tak terlihat, teks mikro, atau manipulasi homoglyph.
          </div>
        )}
      </div>

      <div className="insp-section">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 8,
            marginBottom: 8,
          }}
        >
          <h3 className="insp-section-title" style={{ margin: 0 }}>
            Pengecualian ({totalExclusions}) &amp; Log Audit ({report.audit_logs.length})
          </h3>
          {canMutateReport && totalExclusions > 0 && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={busy}
              onClick={() => void onRestoreAllExclusions()}
            >
              Pulihkan Semua
            </button>
          )}
        </div>

        {totalExclusions === 0 ? (
          <div style={{ fontSize: "0.78125rem", color: "var(--ink-muted)" }}>
            Belum ada sumber atau blok teks yang dikecualikan secara manual.
          </div>
        ) : (
          <>
            {report.excluded_source_ids.map((sid) => {
              const latestLog = report.audit_logs.find(
                (l) => l.source_id === sid && l.action_type === "EXCLUDE_SOURCE"
              );
              return (
                <div
                  key={`src-${sid}`}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    gap: 10,
                    padding: "9px 0",
                    borderTop: "1px solid var(--border-hairline)",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: "0.8125rem", fontWeight: 600 }}>
                      {latestLog?.source_title || sid}
                    </div>
                    <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                      Alasan: {latestLog?.reason || "Dikecualikan oleh pemeriksa"}
                    </div>
                  </div>
                  {canMutateReport && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={busy}
                      onClick={() => void onRestoreSource(sid)}
                    >
                      Pulihkan
                    </button>
                  )}
                </div>
              );
            })}
            {report.excluded_span_ids.map((spId) => {
              const latestLog = report.audit_logs.find(
                (l) => l.source_id === spId && l.action_type === "EXCLUDE_SPAN"
              );
              return (
                <div
                  key={`sp-${spId}`}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    gap: 10,
                    padding: "9px 0",
                    borderTop: "1px solid var(--border-hairline)",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: "0.8125rem", fontWeight: 600 }}>
                      [Blok] {latestLog?.source_title || spId}
                    </div>
                    <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                      Alasan: {latestLog?.reason || "Blok dikecualikan oleh pemeriksa"}
                    </div>
                  </div>
                  {canMutateReport && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={busy}
                      onClick={() => void onRestoreSpan(spId)}
                    >
                      Pulihkan
                    </button>
                  )}
                </div>
              );
            })}
          </>
        )}

        {report.audit_logs.length > 0 && (
          <div style={{ marginTop: 12, paddingTop: 10, borderTop: "1px solid var(--border-hairline)" }}>
            <div style={{ fontSize: "0.75rem", fontWeight: 600, marginBottom: 6 }}>
              Riwayat Audit Terbaru
            </div>
            {report.audit_logs.slice(0, 8).map((log) => (
              <div
                key={log.id}
                style={{
                  padding: "6px 0",
                  borderTop: "1px solid var(--border-hairline)",
                  fontSize: "0.71875rem",
                  color: "var(--ink-secondary)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <strong style={{ color: "var(--ink-primary)" }}>{log.action_type}</strong>
                  <span className="tabular">
                    {log.score_before}% → {log.score_after}%
                  </span>
                </div>
                <div>{log.source_title}</div>
                <div style={{ color: "var(--ink-muted)" }}>
                  {log.actor_name} · {log.reason}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
});
