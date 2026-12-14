"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  exchangeBetterAuthSession,
  fetchReport,
  fetchSubmissions,
  issueDemoSession,
  logoutSession,
} from "../lib/api-client";
import { authClient } from "../lib/auth-client";
import type { FullReportResponse, SubmissionListItem, UserProfile } from "../lib/types";

interface UseStudioSessionOptions {
  onResetReportUi: () => void;
  pushToast: (message: string, actionLabel?: string, onAction?: () => void) => void;
}

function formatBetterAuthError(err: unknown, fallback: string): string {
  if (err && typeof err === "object") {
    const rec = err as { message?: unknown; code?: unknown };
    if (typeof rec.message === "string" && rec.message.trim()) {
      const lower = rec.message.toLowerCase();
      if (lower.includes("invalid email or password") || lower.includes("invalid_email_or_password")) {
        return "Email atau kata sandi tidak cocok.";
      }
      if (lower.includes("already exists") || lower.includes("user_already_exists")) {
        return "Alamat email ini sudah terdaftar. Silakan masuk menggunakan akun tersebut.";
      }
      if (lower.includes("too short") || lower.includes("password_too_short")) {
        return "Kata sandi minimal 10 karakter demi keamanan akun.";
      }
      return rec.message;
    }
  }
  return fallback;
}

export function useStudioSession({ onResetReportUi, pushToast }: UseStudioSessionOptions) {
  // Security invariant: Bearer access tokens stay strictly in memory (ZERO localStorage/sessionStorage!)
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [submissions, setSubmissions] = useState<SubmissionListItem[]>([]);
  const [report, setReport] = useState<FullReportResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">("light");

  const tokenRef = useRef<string | null>(null);
  const activeReportIdRef = useRef<string | null>(null);
  const sessionSeqRef = useRef(0);

  useEffect(() => {
    tokenRef.current = token;
  }, [token]);

  useEffect(() => {
    activeReportIdRef.current = report?.report_id || null;
  }, [report]);

  const loadWorkspace = useCallback(async (authToken: string, preferReportId?: string) => {
    const seq = sessionSeqRef.current;
    const list = await fetchSubmissions(authToken);
    if (tokenRef.current !== authToken || sessionSeqRef.current !== seq) return;
    setSubmissions(list);
    if (list.length === 0) {
      setReport(null);
      return;
    }
    const targetId =
      preferReportId && list.some((i) => i.report_id === preferReportId)
        ? preferReportId
        : list[0].report_id;
    const loaded = await fetchReport(authToken, targetId);
    if (tokenRef.current !== authToken || sessionSeqRef.current !== seq) return;
    setReport(loaded);
  }, []);

  useEffect(() => {
    let active = true;
    const bootSeq = ++sessionSeqRef.current;
    const boot = async () => {
      try {
        setLoading(true);
        // Clean up any legacy browser-storage tokens from pre-Better-Auth versions
        try {
          sessionStorage.removeItem("verikarya_jwt");
          sessionStorage.removeItem("verikarya_user");
          localStorage.removeItem("verikarya_jwt");
          localStorage.removeItem("verikarya_user");
        } catch {
          // Storage unavailable
        }

        const savedTheme = localStorage.getItem("verikarya-theme-v2");
        if (savedTheme === "dark" || savedTheme === "light") {
          setTheme(savedTheme);
          document.documentElement.setAttribute("data-theme", savedTheme);
        } else if (window.matchMedia?.("(prefers-color-scheme: dark)").matches) {
          setTheme("dark");
          document.documentElement.setAttribute("data-theme", "dark");
        }

        const exchanged = await exchangeBetterAuthSession();
        if (!active || sessionSeqRef.current !== bootSeq) return;

        if (exchanged) {
          tokenRef.current = exchanged.access_token;
          setToken(exchanged.access_token);
          setUser(exchanged.user);
          await loadWorkspace(exchanged.access_token);
          if (active && sessionSeqRef.current === bootSeq) setErrorMsg(null);
        } else {
          tokenRef.current = null;
          setToken(null);
          setUser(null);
          setSubmissions([]);
          setReport(null);
          setErrorMsg(null);
          setAuthOpen(true);
        }
      } catch (err) {
        if (active && sessionSeqRef.current === bootSeq) {
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "Tidak dapat terhubung ke layanan autentikasi VeriKarya."
          );
        }
      } finally {
        if (active && sessionSeqRef.current === bootSeq) setLoading(false);
      }
    };
    void boot();
    return () => {
      active = false;
    };
  }, [loadWorkspace]);

  const handleToggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("verikarya-theme-v2", next);
      return next;
    });
  }, []);

  const applyAuthSession = useCallback(
    async (auth: { access_token: string; user: UserProfile }) => {
      const prevToken = tokenRef.current;
      const nextSeq = ++sessionSeqRef.current;

      // Immediately clear previous user's documents before loading new workspace (anti cross-user flash)
      setSubmissions([]);
      setReport(null);
      onResetReportUi();

      if (prevToken && prevToken !== auth.access_token) {
        await logoutSession(prevToken);
      }
      if (sessionSeqRef.current !== nextSeq) return;

      tokenRef.current = auth.access_token;
      setToken(auth.access_token);
      setUser(auth.user);
      setErrorMsg(null);
      await loadWorkspace(auth.access_token);
      if (sessionSeqRef.current === nextSeq) {
        pushToast(`Masuk sebagai ${auth.user.full_name} (${auth.user.tenant_name}).`);
      }
    },
    [loadWorkspace, onResetReportUi, pushToast]
  );

  const handleLogout = useCallback(async () => {
    const prevToken = tokenRef.current;
    sessionSeqRef.current += 1;
    tokenRef.current = null;
    setToken(null);
    setUser(null);
    setSubmissions([]);
    setReport(null);
    onResetReportUi();

    await Promise.allSettled([
      prevToken ? logoutSession(prevToken) : Promise.resolve(),
      authClient.signOut(),
    ]);

    setAuthOpen(true);
    pushToast("Sesi Better Auth telah ditutup dan cookie keamanan dihapus.");
  }, [onResetReportUi, pushToast]);

  const handleDemoRole = useCallback(
    async (role: "instructor" | "student") => {
      await authClient.signOut().catch(() => undefined);
      await applyAuthSession(await issueDemoSession(role));
    },
    [applyAuthSession]
  );

  const handleLogin = useCallback(
    async (email: string, password: string) => {
      const signInRes = await authClient.signIn.email({
        email: email.trim().toLowerCase(),
        password,
      });
      if (signInRes.error) {
        throw new Error(
          formatBetterAuthError(signInRes.error, "Email atau kata sandi tidak cocok.")
        );
      }
      try {
        const exchanged = await exchangeBetterAuthSession();
        if (!exchanged) {
          throw new Error(
            "Sesi Better Auth berhasil dibuat tetapi gagal ditukar ke workspace API."
          );
        }
        await applyAuthSession(exchanged);
      } catch (err) {
        // Prevent split-brain/dangling Better Auth cookie if workspace exchange fails
        await authClient.signOut().catch(() => undefined);
        throw err;
      }
    },
    [applyAuthSession]
  );

  const handleRegister = useCallback(
    async (payload: {
      email: string;
      full_name: string;
      password: string;
      tenant_slug?: string;
    }) => {
      const signUpRes = await authClient.signUp.email({
        email: payload.email.trim().toLowerCase(),
        name: payload.full_name.trim(),
        password: payload.password,
      });
      if (signUpRes.error) {
        throw new Error(
          formatBetterAuthError(signUpRes.error, "Pendaftaran akun Better Auth gagal.")
        );
      }
      try {
        const exchanged = await exchangeBetterAuthSession();
        if (!exchanged) {
          throw new Error("Akun dibuat tetapi gagal menginisialisasi workspace pribadi Anda.");
        }
        await applyAuthSession(exchanged);
      } catch (err) {
        await authClient.signOut().catch(() => undefined);
        throw err;
      }
    },
    [applyAuthSession]
  );

  return {
    token,
    user,
    canMutateReport: Boolean(user && user.role !== "student"),
    submissions,
    setSubmissions,
    report,
    setReport,
    loading,
    errorMsg,
    authOpen,
    setAuthOpen,
    theme,
    tokenRef,
    activeReportIdRef,
    loadWorkspace,
    handleToggleTheme,
    handleLogout,
    handleDemoRole,
    handleLogin,
    handleRegister,
  };
}
