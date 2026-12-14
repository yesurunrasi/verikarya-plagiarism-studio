"use client";

import React from "react";
import { Cloud, ExternalLink, FileDown, ShieldCheck } from "lucide-react";
import type { FullReportResponse, PendingTcaEula } from "../../lib/types";

export type { PendingTcaEula };

interface ProviderSyncPanelProps {
  report: FullReportResponse;
  canMutateReport: boolean;
  busy: boolean;
  pendingEula: PendingTcaEula | null;
  onSyncTca: () => Promise<void>;
  onAcceptTcaEula: (version: string) => Promise<void>;
  onOpenTcaViewer: () => Promise<void>;
  onDownloadTcaOfficialPdf: () => Promise<void>;
}

export const ProviderSyncPanel = React.memo(function ProviderSyncPanel({
  report,
  canMutateReport,
  busy,
  pendingEula,
  onSyncTca,
  onAcceptTcaEula,
  onOpenTcaViewer,
  onDownloadTcaOfficialPdf,
}: ProviderSyncPanelProps) {
  if (!canMutateReport) {
    return null;
  }

  return (
    <section
      style={{
        border: "1px solid var(--border-hairline)",
        borderRadius: "var(--radius-md)",
        padding: 12,
        background: "var(--surface-rail)",
        marginTop: 12,
        display: "flex",
        flexDirection: "column",
        gap: 8,
      }}
      aria-label="Sinkronisasi Turnitin Core API (TCA v1)"
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <Cloud size={15} color="var(--accent)" />
          <strong style={{ fontSize: "0.8125rem" }}>Turnitin Core API (TCA v1)</strong>
        </div>
        {report.tca_status && (
          <span className="secondary-badge mono">{report.tca_status}</span>
        )}
      </div>

      <p style={{ margin: 0, fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
        {report.tca_submission_id
          ? `Tersinkronisasi (ID: ${report.tca_submission_id.slice(0, 18)}...)`
          : "Opsional bagi kampus berlisensi TCA v1: kirim naskah untuk verifikasi resmi Turnitin."}
      </p>

      {pendingEula && (
        <div
          role="alert"
          style={{
            padding: 10,
            borderRadius: "var(--radius-sm)",
            background: "var(--status-warn-wash)",
            color: "var(--status-warn)",
            fontSize: "0.75rem",
            display: "flex",
            flexDirection: "column",
            gap: 6,
          }}
        >
          <strong>Persetujuan EULA Turnitin Diperlukan ({pendingEula.version})</strong>
          <span>{pendingEula.message}</span>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {pendingEula.url && (
              <a
                href={pendingEula.url}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-secondary btn-sm"
              >
                <ExternalLink size={12} />
                <span>Baca EULA</span>
              </a>
            )}
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy}
              onClick={() => void onAcceptTcaEula(pendingEula.version)}
            >
              <ShieldCheck size={13} />
              <span>Setujui EULA &amp; Lanjutkan</span>
            </button>
          </div>
        </div>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={busy}
          onClick={() => void onSyncTca()}
        >
          <Cloud size={13} />
          <span>{report.tca_submission_id ? "Segarkan Status TCA" : "Sinkronisasi TCA v1"}</span>
        </button>

        {report.tca_submission_id && (
          <>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() => void onOpenTcaViewer()}
            >
              <ExternalLink size={13} />
              <span>Cloud Viewer</span>
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() => void onDownloadTcaOfficialPdf()}
            >
              <FileDown size={13} />
              <span>PDF Resmi TCA</span>
            </button>
          </>
        )}
      </div>
    </section>
  );
});
