"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  Download,
  FileCheck2,
  FileCode2,
  FileDown,
  FileText,
  KeyRound,
  Moon,
  PanelLeft,
  RefreshCw,
  Search,
  ShieldCheck,
  Sun,
  UserCircle2,
} from "lucide-react";
import type { FullReportResponse, StudioView, UserProfile } from "../lib/types";

export type { StudioView };

interface StudioTopbarProps {
  activeView: StudioView;
  onSelectView: (view: StudioView) => void;
  report: FullReportResponse | null;
  user: UserProfile | null;
  canMutateReport?: boolean;
  activeProviderCount?: number;
  theme: "light" | "dark";
  onToggleTheme: () => void;
  onToggleRail: () => void;
  onOpenCommandPalette: () => void;
  onOpenAuthModal: () => void;
  onRescanReport: () => Promise<void>;
  onDownloadCurrentViewPdf: () => Promise<void>;
  onDownloadAiReportPdf: () => Promise<void>;
  onDownloadDigitalReceiptPdf: () => Promise<void>;
  onDownloadOriginalFile: () => Promise<void>;
  onDownloadTcaJson: () => Promise<void>;
  onCopyVerifyLink: () => void;
  downloading: boolean;
  busy?: boolean;
}

export function StudioTopbar({
  activeView,
  onSelectView,
  report,
  user,
  canMutateReport = false,
  activeProviderCount = 0,
  theme,
  onToggleTheme,
  onToggleRail,
  onOpenCommandPalette,
  onOpenAuthModal,
  onRescanReport,
  onDownloadCurrentViewPdf,
  onDownloadAiReportPdf,
  onDownloadDigitalReceiptPdf,
  onDownloadOriginalFile,
  onDownloadTcaJson,
  onCopyVerifyLink,
  downloading,
  busy = false,
}: StudioTopbarProps) {
  const [downloadOpen, setDownloadOpen] = useState(false);
  const [menuPos, setMenuPos] = useState<{ top: number; right: number }>({ top: 58, right: 16 });
  const dlBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!downloadOpen) return;
    const onOutside = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (!target?.closest("[data-download-menu]") && !target?.closest("#btn-download-menu")) {
        setDownloadOpen(false);
      }
    };
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDownloadOpen(false);
    };
    document.addEventListener("click", onOutside);
    document.addEventListener("keydown", onEsc);
    return () => {
      document.removeEventListener("click", onOutside);
      document.removeEventListener("keydown", onEsc);
    };
  }, [downloadOpen]);

  const toggleDownloadMenu = () => {
    if (!downloadOpen && dlBtnRef.current) {
      const r = dlBtnRef.current.getBoundingClientRect();
      setMenuPos({
        top: Math.round(r.bottom + 6),
        right: Math.max(12, Math.round(window.innerWidth - r.right)),
      });
    }
    setDownloadOpen((v) => !v);
  };

  const citationIssues = report
    ? report.citations.filter((c) => c.status !== "verified").length
    : 0;

  return (
    <header className="topbar" role="banner">
      <div className="topbar-left">
        <button
          type="button"
          className="icon-btn"
          id="btn-toggle-rail"
          onClick={onToggleRail}
          aria-label="Buka atau tutup bilah struktur"
          title="Bilah Struktur"
        >
          <PanelLeft size={18} strokeWidth={1.75} />
        </button>

        <button
          type="button"
          className="brand-mark"
          onClick={() => onSelectView("report")}
          aria-label="VeriKarya Studio"
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <rect x="2" y="2" width="20" height="20" rx="5" fill="var(--accent)" />
            <path
              d="M7.5 12.2L10.6 15.3L16.8 8.8"
              stroke="var(--accent-on)"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span>VeriKarya</span>
        </button>

        <span className="breadcrumb-sep" aria-hidden="true">
          /
        </span>

        <button
          type="button"
          className="doc-pill"
          onClick={onOpenCommandPalette}
          title={report?.original_filename || "Pilih naskah"}
        >
          <FileText size={14} strokeWidth={1.75} />
          <span className="doc-pill-name">{report?.original_filename || "Belum ada naskah"}</span>
        </button>
      </div>

      <nav className="topbar-tabs" role="tablist" aria-label="Navigasi Ruang Kerja">
        <button
          type="button"
          className="studio-tab"
          role="tab"
          aria-selected={activeView === "report"}
          onClick={() => onSelectView("report")}
        >
          <span>Laporan</span>
          <span className="tab-count tabular">
            {report ? `${report.similarity_index_pct}%` : "0%"}
          </span>
        </button>
        <button
          type="button"
          className="studio-tab"
          role="tab"
          aria-selected={activeView === "citations"}
          onClick={() => onSelectView("citations")}
        >
          <span>Audit Sitasi</span>
          <span className="tab-count tabular">{citationIssues}</span>
        </button>
        <button
          type="button"
          className="studio-tab"
          role="tab"
          aria-selected={activeView === "upload"}
          onClick={() => onSelectView("upload")}
        >
          <span>Unggah &amp; Repositori</span>
        </button>
        {canMutateReport && (
          <button
            type="button"
            className="studio-tab"
            role="tab"
            aria-selected={activeView === "admin"}
            onClick={() => onSelectView("admin")}
          >
            <KeyRound size={13} strokeWidth={1.8} />
            <span>Kontrol API</span>
            {activeProviderCount > 0 && (
              <span className="tab-count tabular">{activeProviderCount}</span>
            )}
          </button>
        )}
      </nav>

      <div className="topbar-right">
        <button
          type="button"
          className="cmd-trigger"
          onClick={onOpenCommandPalette}
          aria-label="Buka palet perintah"
        >
          <Search size={14} strokeWidth={1.75} />
          <span className="cmd-trigger-label">Cari</span>
          <span className="kbd">Ctrl K</span>
        </button>

        {report && (
          <button
            type="button"
            className="policy-chip"
            onClick={() => onSelectView("upload")}
            title="Kebijakan privasi repositori UU PDP"
          >
            <span className="policy-dot" aria-hidden="true" />
            <span>
              {report.deposit_policy === "NO_REPOSITORY" ? "No Repository" : "Repositori Kampus"}
            </span>
          </button>
        )}

        {report && canMutateReport && (
          <button
            type="button"
            className="icon-btn topbar-rescan-btn"
            disabled={busy}
            onClick={() => void onRescanReport()}
            aria-label="Pindai ulang 3 korpus"
            title="Pindai Ulang 3 Korpus (Turnitin New Report)"
          >
            <RefreshCw size={16} strokeWidth={1.75} />
          </button>
        )}

        <button
          type="button"
          className="icon-btn"
          onClick={onOpenAuthModal}
          aria-label="Akun dan peran pengguna"
          title={user ? `${user.full_name} (${user.role})` : "Masuk akun"}
        >
          <UserCircle2 size={18} strokeWidth={1.75} />
        </button>

        <button
          type="button"
          className="icon-btn"
          onClick={onToggleTheme}
          aria-label="Ubah tema terang atau gelap"
          title="Ubah Tema"
        >
          {theme === "dark" ? (
            <Sun size={17} strokeWidth={1.75} />
          ) : (
            <Moon size={17} strokeWidth={1.75} />
          )}
        </button>

        <button
          ref={dlBtnRef}
          type="button"
          id="btn-download-menu"
          className="btn btn-primary"
          disabled={!report || downloading}
          onClick={toggleDownloadMenu}
          aria-haspopup="menu"
          aria-expanded={downloadOpen}
        >
          <Download size={14} strokeWidth={2} />
          <span>{downloading ? "Menyiapkan..." : "Unduh"}</span>
          <ChevronDown size={13} strokeWidth={2} />
        </button>
      </div>

      {downloadOpen && report && (
        <div
          className="dropdown-menu"
          data-download-menu="true"
          role="menu"
          aria-label="Opsi unduhan 1:1 Turnitin"
          style={{ top: menuPos.top, right: menuPos.right }}
        >
          <div className="dropdown-label">Unduhan Laporan (Format 1:1 Turnitin)</div>
          <button
            type="button"
            className="dropdown-item"
            role="menuitem"
            onClick={() => {
              setDownloadOpen(false);
              void onDownloadCurrentViewPdf();
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600 }}>
              <FileDown size={14} /> Current View (Originality Report PDF)
            </span>
            <span className="dropdown-item-sub">
              Sampul + naskah tersorot bernomor + ringkasan Primary Sources
            </span>
          </button>

          <button
            type="button"
            className="dropdown-item"
            role="menuitem"
            onClick={() => {
              setDownloadOpen(false);
              void onDownloadAiReportPdf();
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600 }}>
              <FileDown size={14} /> AI Writing Report (PDF ·{" "}
              {report.ai_detection?.display_label || "N/A"})
            </span>
            <span className="dropdown-item-sub">
              Laporan deteksi AI terkalibrasi Turnitin 2026 (sorotan biru tunggal &amp; FAQ)
            </span>
          </button>

          <button
            type="button"
            className="dropdown-item"
            role="menuitem"
            onClick={() => {
              setDownloadOpen(false);
              void onDownloadDigitalReceiptPdf();
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600 }}>
              <FileCheck2 size={14} /> Digital Receipt (PDF)
            </span>
            <span className="dropdown-item-sub">
              Bukti resmi Submission ID {report.numeric_submission_id} &amp; kode QR
            </span>
          </button>

          <button
            type="button"
            className="dropdown-item"
            role="menuitem"
            onClick={() => {
              setDownloadOpen(false);
              void onDownloadOriginalFile();
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600 }}>
              <FileText size={14} /> Originally Submitted File
            </span>
            <span className="dropdown-item-sub">Berkas asli ({report.original_filename})</span>
          </button>

          <button
            type="button"
            className="dropdown-item"
            role="menuitem"
            onClick={() => {
              setDownloadOpen(false);
              void onDownloadTcaJson();
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600 }}>
              <FileCode2 size={14} /> Unduh JSON Kontrak TCA v1
            </span>
            <span className="dropdown-item-sub">
              Skema integrasi standar Turnitin Core API v1
            </span>
          </button>

          <div style={{ borderTop: "1px solid var(--border-hairline)", margin: "4px 0" }} />

          {canMutateReport && (
            <button
              type="button"
              className="dropdown-item"
              role="menuitem"
              disabled={busy}
              onClick={() => {
                setDownloadOpen(false);
                void onRescanReport();
              }}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600 }}>
                <RefreshCw size={14} /> Pindai Ulang 3 Korpus (New Report)
              </span>
              <span className="dropdown-item-sub">
                Perbarui kecocokan OpenAlex, Crossref, Wikipedia, dan repositori kampus
              </span>
            </button>
          )}

          <button
            type="button"
            className="dropdown-item"
            role="menuitem"
            onClick={() => {
              setDownloadOpen(false);
              onCopyVerifyLink();
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 600 }}>
              <ShieldCheck size={14} /> Salin Tautan Verifikasi QR ({report.receipt_code})
            </span>
            <span
              className="dropdown-item-sub"
              style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
            >
              <Check size={11} /> Verifikasi publik keaslian SHA-256
            </span>
          </button>
        </div>
      )}
    </header>
  );
}
