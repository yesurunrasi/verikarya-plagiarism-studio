"use client";

import React, { useMemo, useState } from "react";
import type { CitationAuditDTO, CitationConsistencyDTO } from "../lib/types";

interface CitationAuditViewProps {
  citations: CitationAuditDTO[];
  consistency?: CitationConsistencyDTO | null;
  reverifying: boolean;
  canMutateReport?: boolean;
  onReverify: () => Promise<void>;
}

const CITATION_FILTER_PILLS = [
  { id: "all", label: "Semua" },
  { id: "verified", label: "Terverifikasi" },
  { id: "not_found", label: "DOI Tidak Ditemukan" },
  { id: "mismatch", label: "Anomali Metadata" },
  { id: "manual_review", label: "Perlu Tinjau Manual" },
] as const;

export function CitationAuditView({
  citations,
  consistency,
  reverifying,
  canMutateReport = true,
  onReverify,
}: CitationAuditViewProps) {
  const [filter, setFilter] = useState<string>("all");
  const [query, setQuery] = useState("");
  const [showAllMissing, setShowAllMissing] = useState(false);
  const [showAllUncited, setShowAllUncited] = useState(false);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return citations.filter((c) => {
      if (filter !== "all" && c.status !== filter) return false;
      if (q && !(c.raw_reference.toLowerCase().includes(q) || c.doi.toLowerCase().includes(q))) {
        return false;
      }
      return true;
    });
  }, [citations, filter, query]);

  const missingCount = consistency?.missing_in_bibliography.length ?? 0;
  const uncitedCount = consistency?.uncited_in_body.length ?? 0;

  return (
    <div className="page-scroll-view">
      <div className="page-container">
        <div className="page-head">
          <div>
            <h1 className="page-title">Audit Keabsahan Sitasi &amp; Konsistensi Dua Arah</h1>
            <p className="page-desc">
              Verifikasi silang otomatis setiap referensi daftar pustaka terhadap Crossref,
              OpenAlex, dan DataCite DOI untuk mendeteksi sitasi fiktif, artikel ditarik, anomali
              judul/tahun, serta keselarasan sitasi tubuh naskah.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={reverifying || !canMutateReport || citations.length === 0}
            title={
              !canMutateReport
                ? "Verifikasi ulang DOI hanya tersedia untuk Dosen/Reviewer"
                : undefined
            }
            onClick={() => void onReverify()}
          >
            {reverifying ? "Memverifikasi DOI..." : "Verifikasi Ulang DOI"}
          </button>
        </div>

        {consistency && (
          <>
            <div className="consistency-grid" aria-label="Ringkasan konsistensi sitasi dua arah">
              <div className="consistency-card">
                <span className="excerpt-label">Sitasi di Naskah</span>
                <span className="consistency-val tabular">
                  {consistency.in_text_citations_found}
                </span>
              </div>
              <div className="consistency-card">
                <span className="excerpt-label">Entri Daftar Pustaka</span>
                <span className="consistency-val tabular">
                  {consistency.bibliography_entries_found}
                </span>
              </div>
              <div className="consistency-card">
                <span className="excerpt-label">Belum Ada di Daftar Pustaka</span>
                <span className={`consistency-val tabular ${missingCount > 0 ? "danger" : "safe"}`}>
                  {missingCount}
                </span>
              </div>
              <div className="consistency-card">
                <span className="excerpt-label">Belum Dirujuk di Naskah</span>
                <span className={`consistency-val tabular ${uncitedCount > 0 ? "warn" : "safe"}`}>
                  {uncitedCount}
                </span>
              </div>
            </div>

            {(missingCount > 0 || uncitedCount > 0) && (
              <div className="consistency-details">
                <div className="consistency-box">
                  <strong style={{ color: "var(--status-danger)" }}>
                    Dirujuk di Naskah, Belum Ada di Daftar Pustaka ({missingCount})
                  </strong>
                  {missingCount === 0 ? (
                    <p style={{ margin: "6px 0 0", color: "var(--status-safe)" }}>
                      Semua sitasi tubuh naskah telah tercantum di Daftar Pustaka.
                    </p>
                  ) : (
                    <>
                      <ul className="consistency-list">
                        {(showAllMissing
                          ? consistency.missing_in_bibliography
                          : consistency.missing_in_bibliography.slice(0, 8)
                        ).map((item, idx) => (
                          <li key={`miss-${idx}`}>{item}</li>
                        ))}
                      </ul>
                      {missingCount > 8 && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          style={{ marginTop: 6 }}
                          onClick={() => setShowAllMissing((prev) => !prev)}
                        >
                          {showAllMissing
                            ? "Ringkas daftar"
                            : `Tampilkan +${missingCount - 8} lainnya`}
                        </button>
                      )}
                    </>
                  )}
                </div>

                <div className="consistency-box">
                  <strong style={{ color: "var(--status-warn)" }}>
                    Ada di Daftar Pustaka, Belum Dirujuk di Naskah ({uncitedCount})
                  </strong>
                  {uncitedCount === 0 ? (
                    <p style={{ margin: "6px 0 0", color: "var(--status-safe)" }}>
                      Semua entri Daftar Pustaka telah dirujuk pada isi naskah.
                    </p>
                  ) : (
                    <>
                      <ul className="consistency-list">
                        {(showAllUncited
                          ? consistency.uncited_in_body
                          : consistency.uncited_in_body.slice(0, 8)
                        ).map((item, idx) => (
                          <li key={`uncited-${idx}`}>{item}</li>
                        ))}
                      </ul>
                      {uncitedCount > 8 && (
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          style={{ marginTop: 6 }}
                          onClick={() => setShowAllUncited((prev) => !prev)}
                        >
                          {showAllUncited
                            ? "Ringkas daftar"
                            : `Tampilkan +${uncitedCount - 8} lainnya`}
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>
            )}
          </>
        )}

        <div className="toolbar-strip">
          <div className="pill-group" role="group" aria-label="Filter status sitasi">
            {CITATION_FILTER_PILLS.map((item) => (
              <button
                key={item.id}
                type="button"
                className="filter-pill"
                aria-pressed={filter === item.id}
                onClick={() => setFilter(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <label className="sr-only" htmlFor="cite-search-input">
            Cari penulis, judul, atau DOI
          </label>
          <input
            id="cite-search-input"
            type="search"
            className="text-input"
            placeholder="Cari penulis, judul, atau DOI..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Referensi di Naskah</th>
                <th>DOI / Indeks</th>
                <th>Status Verifikasi</th>
                <th>Catatan Bukti Silang</th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 ? (
                <tr>
                  <td
                    colSpan={4}
                    style={{ textAlign: "center", padding: 28, color: "var(--ink-muted)" }}
                  >
                    Tidak ada referensi yang sesuai dengan kriteria filter.
                  </td>
                </tr>
              ) : (
                filtered.map((c) => {
                  const badgeCls =
                    c.status === "verified"
                      ? "safe"
                      : c.status === "mismatch" || c.status === "manual_review"
                      ? "warn"
                      : "danger";
                  return (
                    <tr key={c.id}>
                      <td
                        style={{
                          maxWidth: 420,
                          fontFamily: "var(--font-serif)",
                          fontSize: "0.9rem",
                          lineHeight: 1.5,
                        }}
                      >
                        {c.raw_reference}
                      </td>
                      <td className="mono" style={{ fontSize: "0.75rem", whiteSpace: "nowrap" }}>
                        {c.doi}
                      </td>
                      <td>
                        <span className={`status-badge ${badgeCls}`}>{c.status_label}</span>
                      </td>
                      <td style={{ color: "var(--ink-secondary)", maxWidth: 320 }}>{c.evidence}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
