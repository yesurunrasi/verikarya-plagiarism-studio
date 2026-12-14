"use client";

import React, { useState } from "react";
import { Lock, ShieldCheck, X } from "lucide-react";
import type { UserProfile } from "../../lib/types";

export interface AuthModalProps {
  user: UserProfile | null;
  onClose: () => void;
  onLogout: () => Promise<void> | void;
  onDemoRole: (role: "instructor" | "student") => Promise<void>;
  onLogin: (email: string, password: string) => Promise<void>;
  onRegister: (payload: {
    email: string;
    full_name: string;
    password: string;
    tenant_slug?: string;
  }) => Promise<void>;
}

export function AuthSessionModal({
  user,
  onClose,
  onLogout,
  onDemoRole,
  onLogin,
  onRegister,
}: AuthModalProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const handleDemo = async (targetRole: "instructor" | "student") => {
    if (loading) return;
    setErr("");
    setLoading(true);
    try {
      await onDemoRole(targetRole);
      onClose();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Sesi sandbox dinonaktifkan pada server ini.");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setErr("");
    if (mode === "register" && password.length < 10) {
      setErr("Kata sandi minimal 10 karakter untuk keamanan akun Better Auth.");
      return;
    }
    setLoading(true);
    try {
      if (mode === "login") {
        await onLogin(email, password);
      } else {
        await onRegister({ email, full_name: fullName, password });
      }
      onClose();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Autentikasi Better Auth gagal.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-title"
      onClick={() => {
        if (!loading) onClose();
      }}
    >
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="dialog-head">
          <h2 className="dialog-title" id="auth-title" style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <ShieldCheck size={17} color="var(--accent)" />
            <span>Autentikasi Better Auth &amp; Isolasi Workspace</span>
          </h2>
          <button
            type="button"
            className="icon-btn"
            disabled={loading}
            onClick={onClose}
            aria-label="Tutup dialog akun"
            style={{ width: 28, height: 28 }}
          >
            <X size={15} />
          </button>
        </div>

        <div className="dialog-body">
          {user && (
            <div
              style={{
                padding: 12,
                borderRadius: 8,
                background: "var(--surface-rail)",
                border: "1px solid var(--border-hairline)",
                fontSize: "0.8125rem",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 10,
              }}
            >
              <div>
                <div style={{ fontWeight: 600 }}>{user.full_name}</div>
                <div style={{ color: "var(--ink-secondary)", fontSize: "0.75rem" }}>
                  {user.email} · Peran: <strong>{user.role}</strong> · {user.tenant_name}
                </div>
              </div>
              <button
                type="button"
                className="btn btn-danger-outline btn-sm"
                disabled={loading}
                onClick={async () => {
                  if (loading) return;
                  setErr("");
                  setLoading(true);
                  try {
                    await onLogout();
                  } finally {
                    setLoading(false);
                  }
                }}
              >
                Keluar
              </button>
            </div>
          )}

          <div
            style={{
              padding: "10px 12px",
              borderRadius: 8,
              background: "var(--accent-wash)",
              border: "1px solid var(--border-hairline)",
              fontSize: "0.75rem",
              color: "var(--ink-secondary)",
              display: "flex",
              alignItems: "flex-start",
              gap: 8,
            }}
          >
            <Lock size={14} color="var(--accent)" style={{ flexShrink: 0, marginTop: 2 }} />
            <span>
              Dilindungi cookie <strong>HttpOnly Better Auth</strong> (tanpa penyimpanan token di{" "}
              <code className="mono">localStorage</code>). Setiap akun baru otomatis memperoleh{" "}
              <strong>workspace terisolasi</strong> sehingga naskah dan API key kustom Anda tidak
              pernah dapat dilihat pengguna lain.
            </span>
          </div>

          <div style={{ borderTop: "1px solid var(--border-hairline)", paddingTop: 12 }}>
            <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
              <button
                type="button"
                className="filter-pill"
                aria-pressed={mode === "login"}
                onClick={() => {
                  setMode("login");
                  setErr("");
                }}
              >
                Masuk Better Auth
              </button>
              <button
                type="button"
                className="filter-pill"
                aria-pressed={mode === "register"}
                onClick={() => {
                  setMode("register");
                  setErr("");
                }}
              >
                Daftar Workspace Baru
              </button>
            </div>

            <form
              onSubmit={(e) => void handleSubmit(e)}
              style={{ display: "flex", flexDirection: "column", gap: 8 }}
            >
              {mode === "register" && (
                <input
                  className="text-input"
                  placeholder="Nama Lengkap (untuk Workspace Pribadi)"
                  minLength={2}
                  maxLength={150}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              )}
              <input
                type="email"
                className="text-input"
                placeholder="Alamat email aktif"
                maxLength={255}
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <input
                type="password"
                className="text-input"
                placeholder={
                  mode === "register"
                    ? "Kata sandi kuat (minimal 10 karakter)"
                    : "Kata sandi akun Better Auth"
                }
                minLength={mode === "register" ? 10 : 1}
                maxLength={128}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              {err && <div style={{ fontSize: "0.75rem", color: "var(--status-danger)" }}>{err}</div>}
              <button type="submit" className="btn btn-primary" disabled={loading}>
                {loading
                  ? "Memverifikasi sesi..."
                  : mode === "login"
                  ? "Masuk dengan Better Auth"
                  : "Buat Akun & Workspace Terisolasi"}
              </button>
            </form>
          </div>

          <details
            style={{
              borderTop: "1px solid var(--border-hairline)",
              paddingTop: 10,
              fontSize: "0.75rem",
              color: "var(--ink-muted)",
            }}
          >
            <summary style={{ cursor: "pointer", fontWeight: 600 }}>
              Mode Sandbox Lokal (hanya untuk pengembangan lokal)
            </summary>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={loading}
                onClick={() => void handleDemo("instructor")}
              >
                Sandbox Dosen (Dev)
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={loading}
                onClick={() => void handleDemo("student")}
              >
                Sandbox Mahasiswa (Dev)
              </button>
            </div>
          </details>
        </div>
      </div>
    </div>
  );
}
