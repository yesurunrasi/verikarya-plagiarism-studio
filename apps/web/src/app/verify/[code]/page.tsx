"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { CheckCircle2, ShieldAlert } from "lucide-react";
import { fetchPublicReceiptVerification } from "../../../lib/api-client";
import type { PublicVerifyResponse } from "../../../lib/types";

export default function VerifyCertificatePage() {
  const params = useParams<{ code: string }>();
  const code = params?.code || "";
  const [data, setData] = useState<PublicVerifyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!code) {
      setData(null);
      setError("Kode sertifikat tidak ditemukan.");
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let mounted = true;
    setLoading(true);
    setError(null);
    setData(null);
    fetchPublicReceiptVerification(code, controller.signal)
      .then((res) => {
        if (!mounted) return;
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if (!mounted || (err instanceof DOMException && err.name === "AbortError")) return;
        setError(err instanceof Error ? err.message : "Sertifikat tidak ditemukan.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [code]);

  return (
    <div className="page-scroll-view" style={{ minHeight: "100dvh", background: "var(--surface-well)", padding: "48px 20px" }}>
      <div style={{ maxWidth: 680, margin: "0 auto", background: "var(--surface-sheet)", borderRadius: 12, boxShadow: "var(--shadow-sheet)", padding: "36px 36px 40px" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingBottom: 16, borderBottom: "1px solid var(--border-hairline)", marginBottom: 24 }}>
          <Link href="/" className="brand-mark">
            <span>VeriKarya</span>
          </Link>
          <span className="mono" style={{ fontSize: "0.75rem", color: "var(--ink-muted)" }}>
            Verifikasi Sertifikat QR
          </span>
        </div>

        {loading ? (
          <div style={{ color: "var(--ink-secondary)" }}>Memeriksa keaslian sertifikat...</div>
        ) : error || !data || !data.valid ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "inline-flex", alignItems: "center", gap: 8, color: "var(--status-danger)", fontWeight: 700, fontSize: "1.0625rem" }}>
              <ShieldAlert size={20} /> Sertifikat Tidak Valid atau Tidak Ditemukan
            </div>
            <p style={{ margin: 0, color: "var(--ink-secondary)", fontSize: "0.875rem" }}>
              {error || "Kode sertifikat tidak cocok dengan arsip VeriKarya."}
            </p>
            <div style={{ marginTop: 12 }}>
              <Link href="/" className="btn btn-secondary">
                Kembali ke VeriKarya Studio
              </Link>
            </div>
          </div>
        ) : (
          <div>
            <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "5px 12px", borderRadius: 999, background: "var(--status-safe-wash)", color: "var(--status-safe)", fontWeight: 600, fontSize: "0.8125rem", marginBottom: 16 }}>
              <CheckCircle2 size={16} /> Sertifikat Asli &amp; Terverifikasi Kriptografis
            </div>

            <h1 style={{ margin: "0 0 6px", fontFamily: "var(--font-serif)", fontSize: "1.375rem", lineHeight: 1.3 }}>
              {data.title}
            </h1>
            <p style={{ margin: "0 0 24px", fontSize: "0.875rem", color: "var(--ink-secondary)" }}>
              {data.author_name} · {data.faculty}
            </p>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12, padding: "16px 0", borderTop: "1px solid var(--border-hairline)", borderBottom: "1px solid var(--border-hairline)", marginBottom: 20 }}>
              <div>
                <div className="tabular" style={{ fontSize: "1.75rem", fontWeight: 700, color: "var(--accent)" }}>
                  {data.similarity_index_pct}%
                </div>
                <div style={{ fontSize: "0.6875rem", fontWeight: 600, color: "var(--ink-muted)" }}>SIMILARITY INDEX</div>
              </div>
              <div>
                <div className="tabular" style={{ fontSize: "1.375rem", fontWeight: 700 }}>{data.internet_sources_pct}%</div>
                <div style={{ fontSize: "0.6875rem", fontWeight: 600, color: "var(--ink-muted)" }}>INTERNET SOURCES</div>
              </div>
              <div>
                <div className="tabular" style={{ fontSize: "1.375rem", fontWeight: 700 }}>{data.publications_pct}%</div>
                <div style={{ fontSize: "0.6875rem", fontWeight: 600, color: "var(--ink-muted)" }}>PUBLICATIONS</div>
              </div>
              <div>
                <div className="tabular" style={{ fontSize: "1.375rem", fontWeight: 700 }}>{data.student_papers_pct}%</div>
                <div style={{ fontSize: "0.6875rem", fontWeight: 600, color: "var(--ink-muted)" }}>STUDENT PAPERS</div>
              </div>
            </div>

            <table className="data-table">
              <tbody>
                <tr>
                  <td style={{ fontWeight: 600, width: 180 }}>Submission ID</td>
                  <td className="mono">{data.numeric_submission_id}</td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Receipt Code</td>
                  <td className="mono">{data.receipt_code}</td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Berkas</td>
                  <td>
                    {data.original_filename} ({data.word_count.toLocaleString("id-ID")} kata / {data.char_count.toLocaleString("id-ID")} karakter)
                  </td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Indikator AI Writing</td>
                  <td className="tabular">{data.ai_display_label || "N/A"}</td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Skor Tanpa Filter (Baseline)</td>
                  <td className="tabular">
                    {data.unfiltered_similarity_pct}% · Sumber dikecualikan manual: {data.excluded_source_count}
                    {data.excluded_span_count ? ` · Blok dikecualikan: ${data.excluded_span_count}` : ""}
                  </td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Pengaturan Filter Aktif</td>
                  <td>
                    Exclude quotes: {data.exclude_quotes ? "On" : "Off"} · Exclude bibliography: {data.exclude_bibliography ? "On" : "Off"} · Exclude citations: {data.exclude_citations ? "On" : "Off"} · Exclude abstract: {data.exclude_abstract ? "On" : "Off"} · Exclude matches:{" "}
                    {data.exclude_small_match_words > 0
                      ? `< ${data.exclude_small_match_words} kata`
                      : data.exclude_small_match_pct && data.exclude_small_match_pct > 0
                      ? `< ${data.exclude_small_match_pct}%`
                      : "Off"}
                  </td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Kebijakan Repositori</td>
                  <td className="mono">{data.deposit_policy}</td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Waktu Unggah</td>
                  <td className="tabular">
                    {new Date(data.submitted_at).toLocaleString("id-ID", {
                      dateStyle: "medium",
                      timeStyle: "short",
                    })}
                  </td>
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>SHA-256 Digest</td>
                  <td className="mono" style={{ wordBreak: "break-all", fontSize: "0.75rem" }}>
                    {data.sha256_hash}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
