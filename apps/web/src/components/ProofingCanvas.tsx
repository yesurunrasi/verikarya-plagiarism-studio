"use client";

import React, { useMemo } from "react";
import { X } from "lucide-react";
import {
  buildAiSpanSearchIndex,
  buildSpanSearchIndex,
  findFlagsInRange,
  findIntersectingAiSpans,
  findIntersectingSpans,
} from "../lib/studio-utils";
import type {
  ActiveSpanDTO,
  AiSpanDTO,
  CanvasHighlightMode,
  FullReportResponse,
} from "../lib/types";

interface ProofingCanvasProps {
  report: FullReportResponse;
  zoom: 85 | 100 | 115;
  canvasMode: CanvasHighlightMode;
  onChangeCanvasMode: (mode: CanvasHighlightMode) => void;
  activeGroupFilter: string | null;
  activeCategoryFilter: string | null;
  activeSourceId: string | null;
  activeSpanId: string | null;
  activeAiSpanId: string | null;
  popoverSpan: ActiveSpanDTO | null;
  popoverAiSpan: AiSpanDTO | null;
  popoverPos: { left: number; top: number } | null;
  canMutateReport?: boolean;
  onClickSpan: (span: ActiveSpanDTO, el: HTMLElement) => void;
  onClickAiSpan: (span: AiSpanDTO, el: HTMLElement) => void;
  onClosePopover: () => void;
  onStepOccurrence: (corpusId: string, dir: -1 | 1) => void;
  onRequestExcludeSource: (corpusId: string, label: string) => void;
  onRequestExcludeSpan: (spanId: string, label: string) => void;
  onClickForensic: () => void;
}

const GROUP_LABELS: Record<string, string> = {
  not_cited: "Tanpa Sitasi & Kutipan",
  missing_quotes: "Tanpa Tanda Kutip",
  missing_citation: "Tanpa Rujukan",
  cited_quoted: "Tersitasi & Dikutip",
};

const CAT_LABELS: Record<string, string> = {
  INTERNET: "Internet Source",
  PUBLICATION: "Publication",
  STUDENT_PAPER: "Student Paper",
};

export const ProofingCanvas = React.memo(function ProofingCanvas({
  report,
  zoom,
  canvasMode,
  onChangeCanvasMode,
  activeGroupFilter,
  activeCategoryFilter,
  activeSourceId,
  activeSpanId,
  activeAiSpanId,
  popoverSpan,
  popoverAiSpan,
  popoverPos,
  canMutateReport = true,
  onClickSpan,
  onClickAiSpan,
  onClosePopover,
  onStepOccurrence,
  onRequestExcludeSource,
  onRequestExcludeSpan,
  onClickForensic,
}: ProofingCanvasProps) {
  const sortedSpans = useMemo(
    () => [...report.active_spans].sort((a, b) => a.doc_char_start - b.doc_char_start),
    [report.active_spans]
  );

  const spanPrefixMaxEnd = useMemo(() => buildSpanSearchIndex(sortedSpans), [sortedSpans]);

  const sortedAiSpans = useMemo(
    () =>
      [...(report.ai_detection?.spans || [])].sort((a, b) => a.char_start - b.char_start),
    [report.ai_detection]
  );

  const aiSpanPrefixMaxEnd = useMemo(
    () => buildAiSpanSearchIndex(sortedAiSpans),
    [sortedAiSpans]
  );

  const indexedFlags = useMemo(
    () =>
      report.forensic_flags
        .map((flag, globalIdx) => ({ flag, globalIdx }))
        .sort((a, b) => a.flag.char_offset - b.flag.char_offset),
    [report.forensic_flags]
  );

  const totalChars = Math.max(1, report.char_count);

  const renderSegmentWithForensics = (
    segment: string,
    segAbsStart: number,
    keyPrefix: string,
    insideInteractive = false
  ): React.ReactNode[] => {
    const segAbsEnd = segAbsStart + segment.length;
    const hitFlags = findFlagsInRange(indexedFlags, segAbsStart, segAbsEnd);
    if (hitFlags.length === 0) {
      return [<React.Fragment key={keyPrefix}>{segment}</React.Fragment>];
    }

    const out: React.ReactNode[] = [];
    let segCursor = 0;
    hitFlags.forEach(({ flag, globalIdx }, hIdx) => {
      const rel = flag.char_offset - segAbsStart;
      if (rel < segCursor) return;
      let wordS = rel;
      while (wordS > segCursor && !/\s/.test(segment[wordS - 1])) wordS -= 1;
      let wordE = rel + 1;
      while (wordE < segment.length && !/\s/.test(segment[wordE])) wordE += 1;

      if (wordS > segCursor) {
        out.push(
          <React.Fragment key={`${keyPrefix}-pre-${hIdx}`}>
            {segment.slice(segCursor, wordS)}
          </React.Fragment>
        );
      }
      if (insideInteractive) {
        out.push(
          <span
            key={`${keyPrefix}-flag-${globalIdx}`}
            data-forensic-idx={globalIdx}
            className="forensic-token"
            title={`Forensik: ${flag.bad_codepoint} (${flag.flag_type})`}
          >
            {segment.slice(wordS, wordE)}
          </span>
        );
      } else {
        out.push(
          <span
            key={`${keyPrefix}-flag-${globalIdx}`}
            data-forensic-idx={globalIdx}
            role="button"
            tabIndex={0}
            className="forensic-token"
            title={`Forensik: ${flag.bad_codepoint} (${flag.flag_type})`}
            onClick={(e) => {
              e.stopPropagation();
              onClickForensic();
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                e.stopPropagation();
                onClickForensic();
              }
            }}
          >
            {segment.slice(wordS, wordE)}
          </span>
        );
      }
      segCursor = wordE;
    });

    if (segCursor < segment.length) {
      out.push(
        <React.Fragment key={`${keyPrefix}-post`}>{segment.slice(segCursor)}</React.Fragment>
      );
    }
    return out;
  };

  const renderParagraphParts = (paraText: string, paraStart: number) => {
    const paraEnd = paraStart + paraText.length;

    // Strictly mutually exclusive AI Highlight Mode (zero nested <mark> tags!)
    if (canvasMode === "ai") {
      const aiHits = findIntersectingAiSpans(
        sortedAiSpans,
        aiSpanPrefixMaxEnd,
        paraStart,
        paraEnd
      );
      const nodes: React.ReactNode[] = [];
      let cursor = 0;

      aiHits.forEach((sp, idx) => {
        const relS = Math.max(cursor, sp.char_start - paraStart);
        const relE = Math.min(paraText.length, sp.char_end - paraStart);
        if (relE <= relS) return;

        if (relS > cursor) {
          nodes.push(
            <React.Fragment key={`ai-pl-${paraStart}-${idx}`}>
              {paraText.slice(cursor, relS)}
            </React.Fragment>
          );
        }

        const isParaphrased = sp.label.toUpperCase() === "AI_PARAPHRASED";
        const isSelected = activeAiSpanId === sp.span_id;
        nodes.push(
          <mark
            key={`${sp.span_id}-${idx}`}
            role="button"
            tabIndex={0}
            className={`ai-span${isParaphrased ? " is-paraphrased" : ""}${
              isSelected ? " is-active" : ""
            }`}
            data-ai-span-id={sp.span_id}
            onClick={(e) => {
              e.stopPropagation();
              onClickAiSpan(sp, e.currentTarget);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClickAiSpan(sp, e.currentTarget);
              }
            }}
          >
            {paraText.slice(relS, relE)}
            <sup className="match-sup">AI</sup>
          </mark>
        );
        cursor = relE;
      });

      if (cursor < paraText.length) {
        nodes.push(
          <React.Fragment key={`ai-tail-${paraStart}`}>
            {paraText.slice(cursor)}
          </React.Fragment>
        );
      }
      return nodes;
    }

    const intersecting = findIntersectingSpans(sortedSpans, spanPrefixMaxEnd, paraStart, paraEnd);

    const nodes: React.ReactNode[] = [];
    let cursor = 0;

    intersecting.forEach((sp, idx) => {
      const relS = Math.max(cursor, sp.doc_char_start - paraStart);
      const relE = Math.min(paraText.length, sp.doc_char_end - paraStart);
      if (relE <= relS) return;

      if (relS > cursor) {
        nodes.push(
          ...renderSegmentWithForensics(
            paraText.slice(cursor, relS),
            paraStart + cursor,
            `pl-${paraStart}-${idx}`
          )
        );
      }

      const matchesGroup = !activeGroupFilter || sp.match_group === activeGroupFilter;
      const matchesCat = !activeCategoryFilter || sp.source_category === activeCategoryFilter;
      const matchesSrc = !activeSourceId || sp.corpus_id === activeSourceId;
      const dimmed = !(matchesGroup && matchesCat && matchesSrc);
      const isSelected = activeSpanId === sp.span_id;

      nodes.push(
        <mark
          key={`${sp.span_id}-${idx}`}
          role="button"
          tabIndex={0}
          className={`match-span${dimmed ? " is-dimmed" : ""}${isSelected ? " is-active" : ""}`}
          data-color={sp.color_index}
          data-span-id={sp.span_id}
          onClick={(e) => {
            e.stopPropagation();
            onClickSpan(sp, e.currentTarget);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              onClickSpan(sp, e.currentTarget);
            }
          }}
        >
          {renderSegmentWithForensics(
            paraText.slice(relS, relE),
            paraStart + relS,
            `mk-${sp.span_id}-${idx}`,
            true
          )}
          <sup className="match-sup">{sp.rank}</sup>
        </mark>
      );
      cursor = relE;
    });

    if (cursor < paraText.length) {
      nodes.push(
        ...renderSegmentWithForensics(
          paraText.slice(cursor),
          paraStart + cursor,
          `tail-${paraStart}`
        )
      );
    }
    return nodes;
  };

  let paraCounter = 0;
  const popSourceSpans = popoverSpan
    ? report.active_spans.filter((s) => s.corpus_id === popoverSpan.corpus_id)
    : [];
  const popIdx = popoverSpan
    ? Math.max(0, popSourceSpans.findIndex((s) => s.span_id === popoverSpan.span_id))
    : 0;

  return (
    <div className="canvas-pane" onClick={onClosePopover}>
      <div
        className="canvas-scroll"
        onScroll={onClosePopover}
        tabIndex={0}
        aria-label="Kanvas pembacaan naskah"
      >
        <article className="paper-sheet" data-zoom={zoom}>
          <div className="paper-header">
            <div className="paper-meta-left">
              <span>{report.faculty}</span>
              <span aria-hidden="true">·</span>
              <span className="tabular">{report.word_count.toLocaleString("id-ID")} kata</span>
              <span aria-hidden="true">·</span>
              <span className="tabular">ID {report.numeric_submission_id}</span>
            </div>
            <div style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
              <div
                className="canvas-mode-switch"
                role="group"
                aria-label="Mode sorotan kanvas"
              >
                <button
                  type="button"
                  className={`canvas-mode-btn${canvasMode === "similarity" ? " is-active" : ""}`}
                  aria-pressed={canvasMode === "similarity"}
                  onClick={() => onChangeCanvasMode("similarity")}
                >
                  Kemiripan ({report.similarity_index_pct}%)
                </button>
                <button
                  type="button"
                  className={`canvas-mode-btn${canvasMode === "ai" ? " is-active" : ""}`}
                  aria-pressed={canvasMode === "ai"}
                  onClick={() => onChangeCanvasMode("ai")}
                >
                  Indikator AI ({report.ai_detection?.display_label || "N/A"})
                </button>
              </div>
              <span
                className="mono"
                style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}
              >
                SHA-256 {report.sha256_hash.slice(0, 12)}...
              </span>
            </div>
          </div>

          {report.degraded_warnings.length > 0 && (
            <div className="degraded-banner" role="status">
              <strong>Catatan cakupan korpus:</strong> {report.degraded_warnings.join(" ")}
            </div>
          )}

          <h1 className="paper-title">{report.title}</h1>
          <p className="paper-authors">{report.author_name}</p>

          {report.sections.map((sec) => (
            <section className="paper-section" key={sec.id} id={sec.id}>
              <h2 className="paper-h2">{sec.title}</h2>
              {sec.paragraphs.map((p) => {
                paraCounter += 1;
                return (
                  <p className="paper-para" key={p.id}>
                    <span className="para-anchor" aria-hidden="true">
                      ¶{paraCounter}
                    </span>
                    {renderParagraphParts(p.text, p.char_start)}
                  </p>
                );
              })}
            </section>
          ))}
        </article>
      </div>

      {/* Interactive Document Minimap Heat-Rail */}
      <div
        className="minimap-rail"
        aria-label={
          canvasMode === "ai"
            ? "Peta sebaran indikator penulisan AI"
            : "Peta sebaran kemiripan dokumen"
        }
      >
        {canvasMode === "ai"
          ? sortedAiSpans.map((sp, idx) => {
              const topPct = Math.max(3, Math.min(95, (sp.char_start / totalChars) * 100));
              const isParaphrased = sp.label.toUpperCase() === "AI_PARAPHRASED";
              return (
                <button
                  key={sp.span_id || `ai-tick-${idx}`}
                  type="button"
                  className={`minimap-tick ai-hit${isParaphrased ? " is-paraphrased" : ""}`}
                  style={{ top: `${topPct.toFixed(1)}%` }}
                  title={`Indikator AI (${Math.round(sp.probability * 100)}%)`}
                  aria-label={`Lompat ke blok AI ${idx + 1}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    const el = document.querySelector<HTMLElement>(
                      `[data-ai-span-id="${CSS.escape(sp.span_id)}"]`
                    );
                    if (el) {
                      el.scrollIntoView({ behavior: "smooth", block: "center" });
                      setTimeout(() => onClickAiSpan(sp, el), 180);
                    }
                  }}
                />
              );
            })
          : sortedSpans.map((sp) => {
              const topPct = Math.max(3, Math.min(95, (sp.doc_char_start / totalChars) * 100));
              return (
                <button
                  key={sp.span_id}
                  type="button"
                  className="minimap-tick"
                  data-color={sp.color_index}
                  style={{ top: `${topPct.toFixed(1)}%` }}
                  title={`[${sp.rank}] ${sp.source_title}`}
                  aria-label={`Lompat ke kecocokan sumber ${sp.rank}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    const el = document.querySelector<HTMLElement>(
                      `[data-span-id="${CSS.escape(sp.span_id)}"]`
                    );
                    if (el) {
                      el.scrollIntoView({ behavior: "smooth", block: "center" });
                      setTimeout(() => onClickSpan(sp, el), 180);
                    }
                  }}
                />
              );
            })}
        {report.forensic_flags.map((flag, idx) => {
          const topPct = Math.max(3, Math.min(95, (flag.char_offset / totalChars) * 100));
          return (
            <button
              key={`f-${idx}`}
              type="button"
              className="minimap-tick forensic"
              style={{ top: `${topPct.toFixed(1)}%` }}
              title={`Temuan Forensik: ${flag.bad_codepoint}`}
              aria-label={`Lompat ke temuan forensik ${idx + 1}`}
              onClick={(e) => {
                e.stopPropagation();
                const el = document.querySelector<HTMLElement>(`[data-forensic-idx="${idx}"]`);
                if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
                onClickForensic();
              }}
            />
          );
        })}
      </div>

      {/* Anchored In-Context AI Writing Popover */}
      {canvasMode === "ai" && popoverAiSpan && popoverPos && (
        <div
          className="match-popover"
          role="dialog"
          aria-label="Detail indikator penulisan AI"
          style={{ left: popoverPos.left, top: popoverPos.top }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="popover-head">
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span
                className="verdict-pill tabular"
                style={
                  popoverAiSpan.label.toUpperCase() === "AI_PARAPHRASED"
                    ? { background: "var(--status-warn-wash)", color: "var(--status-warn)" }
                    : { background: "var(--accent-wash)", color: "var(--accent)" }
                }
              >
                {Math.round(popoverAiSpan.probability * 100)}%
              </span>
              <div>
                <div style={{ fontSize: "0.8125rem", fontWeight: 600 }}>
                  {popoverAiSpan.label.toUpperCase() === "AI_PARAPHRASED"
                    ? "Terindikasi AI & Diparafrase"
                    : "Terindikasi Dihasilkan AI"}
                </div>
                <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                  {popoverAiSpan.word_count} kata · {report.ai_detection?.provider || "AI Engine"}
                </div>
              </div>
            </div>
            <button
              type="button"
              className="icon-btn"
              onClick={onClosePopover}
              aria-label="Tutup pratinjau blok AI"
              style={{ width: 28, height: 28 }}
            >
              <X size={15} />
            </button>
          </div>
          <div className="popover-body">
            <div className="popover-quote-local">{popoverAiSpan.excerpt}</div>
            <p style={{ margin: "6px 0 0", fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
              Hasil ini bersifat probabilistik dan wajib ditinjau bersama konteks penulisan
              mahasiswa.
            </p>
          </div>
        </div>
      )}

      {/* Anchored In-Context Proofing Popover */}
      {canvasMode === "similarity" && popoverSpan && popoverPos && (
        <div
          className="match-popover"
          role="dialog"
          aria-label="Detail kecocokan dalam konteks"
          style={{ left: popoverPos.left, top: popoverPos.top }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="popover-head">
            <div style={{ display: "flex", alignItems: "flex-start", gap: 9, minWidth: 0 }}>
              <span className="rank-badge tabular" data-color={popoverSpan.color_index}>
                {popoverSpan.rank}
              </span>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: "0.8125rem", fontWeight: 600, lineHeight: 1.35 }}>
                  {popoverSpan.source_title}
                </div>
                <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)", marginTop: 2 }}>
                  {CAT_LABELS[popoverSpan.source_category]} · {popoverSpan.match_layer}
                </div>
              </div>
            </div>
            <button
              type="button"
              className="icon-btn"
              onClick={onClosePopover}
              aria-label="Tutup pratinjau sumber"
              style={{ width: 28, height: 28 }}
            >
              <X size={15} />
            </button>
          </div>
          <div className="popover-body">
            <div className="popover-compare">
              <div>
                <span className="excerpt-label">Teks di Naskah Anda</span>
                <div className="popover-quote-local">{popoverSpan.matched_text}</div>
              </div>
              <div>
                <span className="excerpt-label">Teks di Sumber Pembanding</span>
                <div className="popover-quote">{popoverSpan.source_excerpt}</div>
              </div>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: "0.75rem",
                color: "var(--ink-secondary)",
              }}
            >
              <span>{GROUP_LABELS[popoverSpan.match_group] || popoverSpan.match_group}</span>
              <span className="tabular">{popoverSpan.word_count} kata</span>
            </div>
          </div>
          <div className="popover-foot">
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
                onClick={() => onStepOccurrence(popoverSpan.corpus_id, -1)}
                aria-label="Blok sebelumnya"
              >
                &#8592;
              </button>
              <span className="tabular">
                {popIdx + 1} / {Math.max(1, popSourceSpans.length)}
              </span>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => onStepOccurrence(popoverSpan.corpus_id, 1)}
                aria-label="Blok berikutnya"
              >
                &#8594;
              </button>
            </div>
            {canMutateReport ? (
              <div style={{ display: "inline-flex", gap: 6 }}>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() =>
                    onRequestExcludeSpan(
                      popoverSpan.span_id,
                      `${popoverSpan.source_domain}: "${popoverSpan.matched_text.slice(0, 48)}..."`
                    )
                  }
                >
                  Kecualikan Blok
                </button>
                <button
                  type="button"
                  className="btn btn-danger-outline btn-sm"
                  onClick={() =>
                    onRequestExcludeSource(popoverSpan.corpus_id, popoverSpan.source_title)
                  }
                >
                  Kecualikan Sumber
                </button>
              </div>
            ) : (
              <span style={{ fontSize: "0.71875rem", color: "var(--ink-muted)" }}>Mode baca</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
});
