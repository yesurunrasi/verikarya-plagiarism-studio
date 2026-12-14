"use client";

import React from "react";
import type { RankedSourceDTO } from "../../lib/types";

interface InspectorSourceListProps {
  sources: RankedSourceDTO[];
  activeSourceId: string | null;
  showOverlaps: boolean;
  canMutateReport: boolean;
  busy: boolean;
  onSelectSource: (source: RankedSourceDTO) => void;
  onStepOccurrence: (corpusId: string, dir: -1 | 1) => void;
  onRequestExclude: (corpusId: string, label: string) => void;
}

export const InspectorSourceList = React.memo(function InspectorSourceList({
  sources,
  activeSourceId,
  showOverlaps,
  canMutateReport,
  busy,
  onSelectSource,
  onStepOccurrence,
  onRequestExclude,
}: InspectorSourceListProps) {
  if (sources.length === 0) {
    return (
      <div className="insp-section" style={{ color: "var(--ink-secondary)", fontSize: "0.8125rem" }}>
        Tidak ada sumber cocok dengan filter aktif saat ini.
      </div>
    );
  }

  return (
    <>
      {sources.map((src) => {
        const isOpen = activeSourceId === src.corpus_id;
        const displayPct = src.is_primary ? src.similarity_pct : src.full_similarity_pct;
        const displayWords = src.is_primary ? src.matched_words : src.full_matched_words;
        const barWidth = Math.min(100, Math.max(8, displayPct * 4));
        return (
          <div key={src.corpus_id} className={`source-row${isOpen ? " is-active" : ""}`}>
            <button
              type="button"
              className="source-row-head"
              aria-expanded={isOpen}
              onClick={() => onSelectSource(src)}
            >
              <span className="rank-badge tabular" data-color={src.color_index}>
                {src.rank}
              </span>
              <div className="source-info">
                <div className="source-title">{src.title}</div>
                <div className="source-meta-line">
                  <span className="source-domain">{src.domain}</span>
                  <span className="layer-tag">{src.match_layer}</span>
                  {!src.is_primary && <span className="secondary-badge">Tumpang-tindih</span>}
                </div>
                <div className="source-bar-track">
                  <div
                    className="source-bar-fill"
                    data-color={src.color_index}
                    style={{ width: `${barWidth}%` }}
                  />
                </div>
              </div>
              <div className="source-pct-col">
                <span className="source-pct tabular">
                  {src.exact_pct < 1 && src.is_primary ? "<1%" : `${displayPct}%`}
                </span>
                <span className="source-words tabular">{displayWords} kata</span>
              </div>
            </button>

            {isOpen && (
              <div className="source-detail">
                <div className="excerpt-box">
                  <span className="excerpt-label">
                    Cuplikan Teks Pembanding ({src.source_category})
                  </span>
                  {src.sample_excerpt}
                </div>
                {showOverlaps && src.overlapping_sources.length > 0 && (
                  <div className="overlap-list">
                    <strong>Sumber tumpang-tindih:</strong>
                    {src.overlapping_sources.map((ov, i) => (
                      <div key={i}>{ov}</div>
                    ))}
                  </div>
                )}
                <div className="source-actions">
                  <div
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 4,
                      fontSize: "0.71875rem",
                    }}
                  >
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      disabled={!src.is_primary}
                      onClick={() => onStepOccurrence(src.corpus_id, -1)}
                      aria-label="Blok sebelumnya"
                    >
                      &#8592;
                    </button>
                    <span className="tabular">{src.match_count} blok</span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      disabled={!src.is_primary}
                      onClick={() => onStepOccurrence(src.corpus_id, 1)}
                      aria-label="Blok berikutnya"
                    >
                      &#8594;
                    </button>
                  </div>
                  <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    {src.source_url && /^https?:\/\//i.test(src.source_url) && (
                      <a
                        href={src.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-ghost btn-sm"
                      >
                        Buka Sumber
                      </a>
                    )}
                    {canMutateReport ? (
                      <button
                        type="button"
                        className="btn btn-danger-outline btn-sm"
                        disabled={busy}
                        onClick={() => onRequestExclude(src.corpus_id, src.title)}
                      >
                        Kecualikan
                      </button>
                    ) : (
                      <span style={{ fontSize: "0.71875rem", color: "var(--ink-muted)" }}>
                        Khusus Dosen/Reviewer
                      </span>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </>
  );
});
