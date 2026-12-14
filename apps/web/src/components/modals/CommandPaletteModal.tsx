"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";
import type { FullReportResponse, RankedSourceDTO, SubmissionListItem } from "../../lib/types";

export interface CommandPaletteProps {
  submissions: SubmissionListItem[];
  report: FullReportResponse | null;
  canMutateReport?: boolean;
  onClose: () => void;
  onSelectSubmission: (reportId: string) => void;
  onJumpSection: (secId: string) => void;
  onJumpSource?: (source: RankedSourceDTO) => void;
  onToggleFilter?: (field: "exclude_quotes" | "exclude_bibliography") => void;
  onToggleTheme: () => void;
  onExportPdf: () => void;
}

interface PaletteCommand {
  id: string;
  label: string;
  cat: string;
  run: () => void;
}

export function CommandPaletteModal({
  submissions,
  report,
  canMutateReport = true,
  onClose,
  onSelectSubmission,
  onJumpSection,
  onJumpSource,
  onToggleFilter,
  onToggleTheme,
  onExportPdf,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);

  const visible = useMemo(() => {
    const commands: PaletteCommand[] = [];
    submissions.forEach((s) =>
      commands.push({
        id: `doc-${s.report_id}`,
        label: `Buka naskah: ${s.filename} (${s.similarity_index_pct}%)`,
        cat: "Naskah",
        run: () => onSelectSubmission(s.report_id),
      })
    );
    report?.sections.forEach((sec) =>
      commands.push({
        id: `sec-${sec.id}`,
        label: `Lompat ke bagian: ${sec.title}`,
        cat: "Struktur",
        run: () => onJumpSection(sec.id),
      })
    );
    if (onJumpSource && report) {
      report.ranked_sources.slice(0, 8).forEach((src) =>
        commands.push({
          id: `src-${src.corpus_id}`,
          label: `Sumber #${src.rank}: ${src.title} (${src.similarity_pct}%)`,
          cat: "Sumber",
          run: () => onJumpSource(src),
        })
      );
    }
    if (onToggleFilter && report && canMutateReport) {
      commands.push(
        {
          id: "flt-quotes",
          label: `${report.filters.exclude_quotes ? "Sertakan kembali" : "Kecualikan"} kutipan langsung`,
          cat: "Filter",
          run: () => onToggleFilter("exclude_quotes"),
        },
        {
          id: "flt-bib",
          label: `${report.filters.exclude_bibliography ? "Sertakan kembali" : "Kecualikan"} Daftar Pustaka`,
          cat: "Filter",
          run: () => onToggleFilter("exclude_bibliography"),
        }
      );
    }
    if (report) {
      commands.push({
        id: "act-pdf",
        label: "Unduh Current View (Originality Report PDF 1:1)",
        cat: "Ekspor",
        run: onExportPdf,
      });
    }
    commands.push({
      id: "act-theme",
      label: "Ubah Tema Terang / Gelap",
      cat: "Tampilan",
      run: onToggleTheme,
    });

    const q = query.trim().toLowerCase();
    return q
      ? commands.filter(
          (c) => c.label.toLowerCase().includes(q) || c.cat.toLowerCase().includes(q)
        )
      : commands;
  }, [
    submissions,
    report,
    canMutateReport,
    query,
    onSelectSubmission,
    onJumpSection,
    onJumpSource,
    onToggleFilter,
    onToggleTheme,
    onExportPdf,
  ]);

  const activeIdx = visible.length === 0 ? -1 : Math.min(selectedIndex, visible.length - 1);
  const activeOptionId = activeIdx >= 0 ? `cmd-opt-${visible[activeIdx].id}` : undefined;

  useEffect(() => {
    if (!activeOptionId) return;
    document.getElementById(activeOptionId)?.scrollIntoView({ block: "nearest" });
  }, [activeOptionId]);

  const executeSelected = (idx: number) => {
    const cmd = visible[idx];
    if (!cmd) return;
    onClose();
    cmd.run();
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (visible.length > 0) {
        setSelectedIndex((prev) => {
          const cur = Math.min(prev, visible.length - 1);
          return (cur + 1) % visible.length;
        });
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (visible.length > 0) {
        setSelectedIndex((prev) => {
          const cur = Math.min(prev, visible.length - 1);
          return (cur - 1 + visible.length) % visible.length;
        });
      }
    } else if (e.key === "Enter" && activeIdx >= 0) {
      e.preventDefault();
      executeSelected(activeIdx);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Palet perintah VeriKarya"
      onClick={onClose}
    >
      <div
        className="modal-card"
        style={{ width: "min(560px, 100%)", alignSelf: "flex-start", marginTop: "10vh" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "12px 16px",
            borderBottom: "1px solid var(--border-hairline)",
          }}
        >
          <Search size={16} color="var(--ink-muted)" />
          <input
            type="text"
            role="combobox"
            aria-label="Cari perintah studio"
            aria-expanded="true"
            aria-controls="verikarya-cmd-listbox"
            aria-activedescendant={activeOptionId}
            style={{
              flex: 1,
              border: 0,
              background: "transparent",
              outline: "none",
              fontSize: "0.9375rem",
            }}
            placeholder="Cari naskah, bab, sumber, filter, atau perintah studio..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            onKeyDown={handleKeyDown}
            autoFocus
          />
          <span className="kbd">Esc</span>
        </div>
        <div
          id="verikarya-cmd-listbox"
          role="listbox"
          style={{
            maxHeight: 320,
            overflowY: "auto",
            padding: 6,
            display: "flex",
            flexDirection: "column",
            gap: 2,
          }}
        >
          {visible.length === 0 ? (
            <div
              style={{
                padding: 16,
                textAlign: "center",
                fontSize: "0.8125rem",
                color: "var(--ink-muted)",
              }}
            >
              Tidak ada perintah yang cocok.
            </div>
          ) : (
            visible.map((cmd, idx) => (
              <button
                key={cmd.id}
                id={`cmd-opt-${cmd.id}`}
                type="button"
                role="option"
                aria-selected={idx === activeIdx}
                className={`dropdown-item${idx === activeIdx ? " is-selected" : ""}`}
                style={{
                  flexDirection: "row",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
                onMouseEnter={() => setSelectedIndex(idx)}
                onClick={() => executeSelected(idx)}
              >
                <span>{cmd.label}</span>
                <span style={{ fontSize: "0.6875rem", color: "var(--ink-muted)" }}>{cmd.cat}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
