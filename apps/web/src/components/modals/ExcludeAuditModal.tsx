"use client";

import React, { useState } from "react";
import { X } from "lucide-react";

export interface ExcludeModalProps {
  targetKind: "source" | "span";
  sourceTitle: string;
  busy: boolean;
  onCancel: () => void;
  onConfirm: (reason: string) => Promise<void>;
}

export function ExcludeAuditModal({
  targetKind,
  sourceTitle,
  busy,
  onCancel,
  onConfirm,
}: ExcludeModalProps) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const trimmed = reason.trim();
    if (trimmed.length < 8) {
      setError("Tuliskan alasan audit akademik minimal 8 karakter.");
      return;
    }
    if (trimmed.length > 500) {
      setError("Alasan audit akademik maksimal 500 karakter.");
      return;
    }
    setError("");
    try {
      await onConfirm(trimmed);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan pengecualian.");
    }
  };

  const isSpan = targetKind === "span";

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ex-modal-title"
      onClick={() => {
        if (!busy) onCancel();
      }}
    >
      <form
        className="modal-card"
        onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => void handleSubmit(e)}
      >
        <div className="dialog-head">
          <h2 className="dialog-title" id="ex-modal-title">
            {isSpan ? "Kecualikan Blok Kecocokan dari Skor" : "Kecualikan Sumber dari Skor"}
          </h2>
          <button
            type="button"
            className="icon-btn"
            disabled={busy}
            onClick={onCancel}
            aria-label="Tutup modal"
            style={{ width: 28, height: 28 }}
          >
            <X size={15} />
          </button>
        </div>
        <div className="dialog-body">
          <p style={{ margin: 0, fontSize: "0.8125rem", color: "var(--ink-secondary)" }}>
            {isSpan ? "Blok kecocokan " : "Sumber "}
            <strong>{sourceTitle}</strong> akan dikeluarkan dari perhitungan Interval-Union dan
            dicatat permanen di log audit.
          </p>
          <label htmlFor="exclude-reason-box" style={{ fontSize: "0.8125rem", fontWeight: 600 }}>
            Alasan Audit Akademik (Wajib, min. 8 karakter)
          </label>
          <textarea
            id="exclude-reason-box"
            className="paste-area"
            maxLength={500}
            style={{ minHeight: 86, fontFamily: "var(--font-sans)", fontSize: "0.84375rem" }}
            placeholder={
              isSpan
                ? "Contoh: Frasa metodologi standar program studi atau rumusan instrumen baku."
                : "Contoh: Sumber merupakan pracetak (preprint) resmi milik penulis sendiri di repositori kampus."
            }
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            autoFocus
          />
          {error && (
            <div style={{ fontSize: "0.75rem", color: "var(--status-danger)" }}>{error}</div>
          )}
        </div>
        <div className="dialog-foot">
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={onCancel}>
            Batal
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Menyimpan..." : "Simpan Pengecualian"}
          </button>
        </div>
      </form>
    </div>
  );
}
