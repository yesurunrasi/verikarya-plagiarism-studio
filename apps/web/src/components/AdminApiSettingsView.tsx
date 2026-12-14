"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  Globe,
  KeyRound,
  Lock,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
  Unlock,
} from "lucide-react";
import type {
  FeatureUnlockSummaryDTO,
  OaiRepositoryDTO,
  ProviderCatalogItemDTO,
  ProviderProbeResponseDTO,
  UserProfile,
} from "../lib/types";

interface AdminApiSettingsViewProps {
  user?: UserProfile | null;
  canMutateReport: boolean;
  busy: boolean;
  loading: boolean;
  catalog: ProviderCatalogItemDTO[];
  unlockStatus?: FeatureUnlockSummaryDTO | null;
  oaiRepos: OaiRepositoryDTO[];
  onRefresh: () => Promise<void>;
  onSaveProvider: (
    providerCode: string,
    payload: {
      enabled: boolean;
      api_key?: string;
      email?: string | null;
      base_url?: string | null;
      webhook_secret?: string | null;
      sandbox?: boolean;
    }
  ) => Promise<void>;
  onDeleteProvider: (providerCode: string) => Promise<void>;
  onTestProvider?: (providerCode: string) => Promise<ProviderProbeResponseDTO | null>;
  onSeedIndonesiaOai: () => Promise<void>;
  onRegisterOaiRepo: (payload: {
    name: string;
    oai_base_url: string;
    software_type: string;
    verify_identify: boolean;
  }) => Promise<void>;
  onHarvestOaiRepo: (repoId: string) => Promise<void>;
}

type CategoryFilter = "all" | "free_no_cc" | "scholarly" | "web_search" | "ai_detector" | "plagiarism_pro";

const CATEGORY_TABS: { id: CategoryFilter; label: string }[] = [
  { id: "all", label: "Semua (14)" },
  { id: "free_no_cc", label: "Gratis Tanpa Kartu Kredit" },
  { id: "scholarly", label: "Korpus Ilmiah" },
  { id: "web_search", label: "Web Search" },
  { id: "ai_detector", label: "AI Detector Neural" },
  { id: "plagiarism_pro", label: "Pro & TCA Resmi" },
];

export function AdminApiSettingsView({
  user = null,
  canMutateReport,
  busy,
  loading,
  catalog,
  unlockStatus = null,
  oaiRepos,
  onRefresh,
  onSaveProvider,
  onDeleteProvider,
  onTestProvider,
  onSeedIndonesiaOai,
  onRegisterOaiRepo,
  onHarvestOaiRepo,
}: AdminApiSettingsViewProps) {
  const [filterCat, setFilterCat] = useState<CategoryFilter>("all");
  const [editingCode, setEditingCode] = useState<string | null>(null);
  const [probeResults, setProbeResults] = useState<Record<string, ProviderProbeResponseDTO>>({});
  const [testingCode, setTestingCode] = useState<string | null>(null);

  // Per-provider inline form state
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [email, setEmail] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [sandbox, setSandbox] = useState(false);

  // OAI form state
  const [repoName, setRepoName] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [repoSoftware, setRepoSoftware] = useState("eprints");

  // Security (M3): Clear all unsaved plaintext API keys & probe results whenever account changes
  useEffect(() => {
    setEditingCode(null);
    setApiKey("");
    setShowKey(false);
    setEmail("");
    setBaseUrl("");
    setWebhookSecret("");
    setSandbox(false);
    setProbeResults({});
    setTestingCode(null);
    setRepoName("");
    setRepoUrl("");
  }, [user?.user_id, user?.tenant_id]);

  const filtered = useMemo(() => {
    if (filterCat === "all") return catalog;
    if (filterCat === "free_no_cc") {
      return catalog.filter((item) => item.is_free_tier && !item.requires_credit_card);
    }
    return catalog.filter((item) => item.category === filterCat);
  }, [catalog, filterCat]);

  const stats = useMemo(() => {
    const activeTotal = catalog.filter((c) => c.enabled && c.source !== "unconfigured").length;
    const activeScholarly = catalog.filter(
      (c) => c.category === "scholarly" && c.enabled && c.source !== "unconfigured"
    ).length;
    const activeWeb = catalog.filter(
      (c) => c.category === "web_search" && c.enabled && c.source !== "unconfigured"
    ).length;
    const activeAi = catalog.filter(
      (c) => c.category === "ai_detector" && c.enabled && c.source !== "unconfigured"
    ).length;
    return { activeTotal, activeScholarly, activeWeb, activeAi };
  }, [catalog]);

  if (!canMutateReport) {
    return (
      <div className="page-scroll-view">
        <div className="page-container">
          <div className="readonly-notice" role="status">
            Panel Pengaturan API Key &amp; Repositori OAI-PMH hanya dapat diakses oleh akun
            Dosen/Reviewer atau Admin Institusi.
          </div>
        </div>
      </div>
    );
  }

  const openEditor = (item: ProviderCatalogItemDTO) => {
    if (editingCode === item.provider_code) {
      setEditingCode(null);
      return;
    }
    setEditingCode(item.provider_code);
    setApiKey("");
    setShowKey(false);
    setEmail(item.email || "");
    setBaseUrl(item.base_url || "");
    setWebhookSecret("");
    setSandbox(item.sandbox);
  };

  const handleSave = async (e: React.FormEvent, item: ProviderCatalogItemDTO) => {
    e.preventDefault();
    const hasExisting = item.source === "tenant_db" && Boolean(item.key_masked);
    if (item.requires_api_key && !apiKey.trim() && !hasExisting) {
      return;
    }
    if (item.requires_email && !email.trim()) {
      return;
    }
    await onSaveProvider(item.provider_code, {
      enabled: true,
      api_key: apiKey.trim() || undefined,
      email: email.trim() || null,
      base_url: baseUrl.trim() || null,
      webhook_secret: webhookSecret.trim() || null,
      sandbox,
    });
    setApiKey("");
    setWebhookSecret("");
    setShowKey(false);
    setEditingCode(null);
  };

  const handleToggleEnabled = async (item: ProviderCatalogItemDTO) => {
    await onSaveProvider(item.provider_code, {
      enabled: !item.enabled,
      email: item.email,
      base_url: item.base_url,
      sandbox: item.sandbox,
    });
  };

  const handleAddOai = async (e: React.FormEvent) => {
    e.preventDefault();
    if (repoName.trim().length < 3 || !repoUrl.trim().startsWith("https://")) return;
    await onRegisterOaiRepo({
      name: repoName.trim(),
      oai_base_url: repoUrl.trim(),
      software_type: repoSoftware,
      verify_identify: false,
    });
    setRepoName("");
    setRepoUrl("");
  };

  const handleTest = async (providerCode: string) => {
    if (!onTestProvider || testingCode) return;
    setTestingCode(providerCode);
    try {
      const res = await onTestProvider(providerCode);
      if (res) {
        setProbeResults((prev) => ({ ...prev, [providerCode]: res }));
      }
    } finally {
      setTestingCode(null);
    }
  };

  const tierCategoryTarget = (tierId: string): CategoryFilter => {
    if (tierId === "scholarly_unlimited") return "scholarly";
    if (tierId === "web_search") return "web_search";
    if (tierId === "ai_neural") return "ai_detector";
    if (tierId === "plagiarism_pro") return "plagiarism_pro";
    return "all";
  };

  return (
    <div className="page-scroll-view">
      <div className="page-container">
        <div className="page-head">
          <div>
            <h1 className="page-title">Kontrol API Key &amp; Unlock Fitur</h1>
            <p className="page-desc">
              {user ? (
                <>
                  Workspace terisolasi <strong>{user.tenant_name}</strong> ({user.email}). Masukkan
                  API key Anda sendiri (BYOK) terenkripsi <strong>AES-256-GCM</strong> untuk membuka
                  seluruh fitur tanpa membagikan kunci kepada pengguna lain.
                </>
              ) : (
                <>
                  Kelola kunci API korpus ilmiah, pencarian web, detektor AI neural, dan konektor
                  Pro terenkripsi <strong>AES-256-GCM</strong>. Perubahan langsung aktif tanpa
                  restart server.
                </>
              )}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy || loading}
            onClick={() => void onRefresh()}
          >
            <RefreshCw size={14} />
            <span>{loading ? "Memuat..." : "Segarkan Status"}</span>
          </button>
        </div>

        {/* Summary KPI Strip */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(185px, 1fr))",
            gap: 12,
            marginBottom: 20,
          }}
        >
          <div className="admin-panel-card" style={{ gap: 4 }}>
            <span style={{ fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
              Total Provider Aktif
            </span>
            <strong className="tabular" style={{ fontSize: "1.375rem", color: "var(--accent)" }}>
              {stats.activeTotal} / {catalog.length}
            </strong>
            <span style={{ fontSize: "0.71875rem", color: "var(--ink-muted)" }}>
              Enkripsi AES-256-GCM aktif
            </span>
          </div>
          <div className="admin-panel-card" style={{ gap: 4 }}>
            <span style={{ fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
              Korpus Ilmiah Gratis
            </span>
            <strong className="tabular" style={{ fontSize: "1.375rem" }}>
              {stats.activeScholarly} / 3
            </strong>
            <span style={{ fontSize: "0.71875rem", color: "var(--ink-muted)" }}>
              OpenAlex · Crossref · CORE
            </span>
          </div>
          <div className="admin-panel-card" style={{ gap: 4 }}>
            <span style={{ fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
              Mesin Web Search
            </span>
            <strong className="tabular" style={{ fontSize: "1.375rem" }}>
              {stats.activeWeb} / 4
            </strong>
            <span style={{ fontSize: "0.71875rem", color: "var(--ink-muted)" }}>
              Serper · Exa · Tavily · Brave
            </span>
          </div>
          <div className="admin-panel-card" style={{ gap: 4 }}>
            <span style={{ fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
              AI Detector Neural
            </span>
            <strong className="tabular" style={{ fontSize: "1.375rem" }}>
              {stats.activeAi} / 4
            </strong>
            <span style={{ fontSize: "0.71875rem", color: "var(--ink-muted)" }}>
              Fallback lokal v2 tetap aktif
            </span>
          </div>
        </div>

        {/* Feature Unlock Matrix (Per-User BYOK) */}
        {unlockStatus && unlockStatus.tiers.length > 0 && (
          <section
            className="admin-panel-card"
            style={{ marginBottom: 18, gap: 10 }}
            aria-label="Matriks Status Unlock Fitur"
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: 8,
              }}
            >
              <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <Unlock size={16} color="var(--accent)" />
                <strong style={{ fontSize: "0.875rem" }}>
                  Status Unlock Fitur Workspace ({unlockStatus.unlocked_tier_count} /{" "}
                  {unlockStatus.total_tier_count} Tier Aktif)
                </strong>
              </div>
              <span
                className={`verdict-pill ${unlockStatus.all_features_unlocked ? "safe" : "warn"}`}
              >
                {unlockStatus.all_features_unlocked
                  ? "Seluruh Fitur Terbuka 100%"
                  : "Tambahkan API Key Kustom untuk Membuka Tier Terkunci"}
              </span>
            </div>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                gap: 10,
              }}
            >
              {unlockStatus.tiers.map((tier) => (
                <div
                  key={tier.tier_id}
                  style={{
                    padding: "10px 12px",
                    borderRadius: "var(--radius-sm)",
                    border: `1px solid ${
                      tier.unlocked ? "var(--status-safe)" : "var(--border-hairline)"
                    }`,
                    background: "var(--surface-rail)",
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 6,
                    }}
                  >
                    <span style={{ fontSize: "0.78125rem", fontWeight: 700 }}>{tier.title}</span>
                    {tier.unlocked ? (
                      <Unlock size={13} color="var(--status-safe)" />
                    ) : (
                      <Lock size={13} color="var(--ink-muted)" />
                    )}
                  </div>
                  <span style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                    {tier.description}
                  </span>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 6,
                      marginTop: "auto",
                    }}
                  >
                    <span
                      className={`verdict-pill ${tier.unlocked ? "safe" : ""}`}
                      style={
                        !tier.unlocked
                          ? { background: "var(--surface-hover)", color: "var(--ink-secondary)" }
                          : undefined
                      }
                    >
                      {tier.is_default
                        ? "Aktif Bawaan"
                        : tier.unlocked
                        ? `Terbuka (${tier.active_providers.join(", ")})`
                        : "Terkunci"}
                    </span>
                    {!tier.is_default && !tier.unlocked && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => setFilterCat(tierCategoryTarget(tier.tier_id))}
                      >
                        Buka →
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Security & Quickstart Banner */}
        <div
          role="note"
          style={{
            display: "flex",
            alignItems: "flex-start",
            gap: 10,
            padding: "12px 14px",
            borderRadius: "var(--radius-md)",
            background: "var(--accent-wash)",
            border: "1px solid var(--border-hairline)",
            marginBottom: 18,
            fontSize: "0.8125rem",
          }}
        >
          <ShieldCheck size={17} color="var(--accent)" style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            <strong>Rekomendasi Cepat Gratis Tanpa Kartu Kredit:</strong> Isi{" "}
            <strong>OpenAlex API</strong>, <strong>Crossref Polite Pool</strong> (cukup email),
            serta minimal satu Web Search gratis (<strong>Serper.dev</strong> atau{" "}
            <strong>Exa AI</strong> / <strong>Tavily</strong>). Kunci yang tersimpan tidak pernah
            dikirim ulang dalam teks polos ke browser.
          </div>
        </div>

        {/* Category Filter Bar */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 8,
            marginBottom: 16,
          }}
          role="tablist"
          aria-label="Filter kategori provider API"
        >
          {CATEGORY_TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={filterCat === t.id}
              className={`btn btn-sm ${filterCat === t.id ? "btn-primary" : "btn-secondary"}`}
              onClick={() => setFilterCat(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Provider Cards Grid */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
            gap: 14,
          }}
        >
          {filtered.map((item) => {
            const isEditing = editingCode === item.provider_code;
            const isActive = item.enabled && item.source !== "unconfigured";
            const statusText =
              item.source === "tenant_db"
                ? item.enabled
                  ? "Aktif (Panel Admin)"
                  : "Nonaktif (Disimpan)"
                : item.source === "env"
                ? "Aktif (.env Server)"
                : "Belum Diatur";

            return (
              <article
                key={item.provider_code}
                className="admin-panel-card"
                style={{
                  borderColor: isActive ? "var(--status-safe)" : "var(--border-hairline)",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    gap: 8,
                  }}
                >
                  <div>
                    <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <KeyRound
                        size={14}
                        color={isActive ? "var(--status-safe)" : "var(--ink-secondary)"}
                      />
                      <h2 style={{ margin: 0, fontSize: "0.9375rem", fontWeight: 700 }}>
                        {item.display_name}
                      </h2>
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 6 }}>
                      {item.is_free_tier && !item.requires_credit_card ? (
                        <span className="verdict-pill safe">Gratis · Tanpa CC</span>
                      ) : item.is_free_tier ? (
                        <span className="verdict-pill warn">Kredit Gratis · Perlu CC</span>
                      ) : (
                        <span className="secondary-badge">Komersial / Lisensi</span>
                      )}
                      <span
                        className={`verdict-pill ${isActive ? "safe" : ""}`}
                        style={
                          !isActive
                            ? {
                                background: "var(--surface-hover)",
                                color: "var(--ink-secondary)",
                              }
                            : undefined
                        }
                      >
                        {isActive && <CheckCircle2 size={11} style={{ marginRight: 4 }} />}
                        {statusText}
                      </span>
                    </div>
                  </div>
                  <a
                    href={item.docs_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-ghost btn-sm"
                    title={`Buka portal resmi ${item.display_name}`}
                  >
                    <span>{item.is_free_tier ? "Daftar" : "Portal"}</span>
                    <ExternalLink size={12} />
                  </a>
                </div>

                <p style={{ margin: 0, fontSize: "0.78125rem", color: "var(--ink-secondary)" }}>
                  {item.description}
                </p>
                <div style={{ fontSize: "0.75rem", color: "var(--ink-muted)" }}>
                  <strong>Kuota:</strong> {item.quota_summary}
                </div>

                {item.source !== "unconfigured" && (
                  <div
                    className="mono"
                    style={{
                      fontSize: "0.71875rem",
                      padding: "6px 8px",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--surface-rail)",
                      color: "var(--ink-secondary)",
                    }}
                  >
                    {item.requires_api_key && (
                      <span>
                        Key: <strong>{item.key_masked || "****"}</strong>
                      </span>
                    )}
                    {item.email && (
                      <span>
                        {item.requires_api_key ? " · " : ""}Email: <strong>{item.email}</strong>
                      </span>
                    )}
                    {item.sandbox && <span> · SANDBOX</span>}
                  </div>
                )}

                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: "auto" }}>
                  <button
                    type="button"
                    className={`btn btn-sm ${isEditing ? "btn-primary" : "btn-secondary"}`}
                    disabled={busy}
                    onClick={() => openEditor(item)}
                  >
                    <SlidersHorizontal size={12} />
                    <span>
                      {isEditing
                        ? "Tutup Form"
                        : item.source === "tenant_db"
                        ? "Ubah Kunci"
                        : "Atur API Key"}
                    </span>
                  </button>

                  {item.source === "tenant_db" && (
                    <>
                      {onTestProvider && item.enabled && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={busy || testingCode === item.provider_code}
                          onClick={() => void handleTest(item.provider_code)}
                        >
                          <Activity size={12} />
                          <span>
                            {testingCode === item.provider_code ? "Menguji..." : "Uji Koneksi"}
                          </span>
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        disabled={busy}
                        onClick={() => void handleToggleEnabled(item)}
                      >
                        {item.enabled ? "Nonaktifkan" : "Aktifkan"}
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger-outline btn-sm"
                        disabled={busy}
                        onClick={() => void onDeleteProvider(item.provider_code)}
                        aria-label={`Hapus kunci ${item.display_name}`}
                      >
                        <Trash2 size={12} />
                        <span>Hapus</span>
                      </button>
                    </>
                  )}
                </div>

                {probeResults[item.provider_code] && (
                  <div
                    role="status"
                    style={{
                      fontSize: "0.71875rem",
                      padding: "6px 8px",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--surface-rail)",
                      border: `1px solid ${
                        probeResults[item.provider_code].ok
                          ? "var(--status-safe)"
                          : "var(--status-danger)"
                      }`,
                      color: probeResults[item.provider_code].ok
                        ? "var(--status-safe)"
                        : "var(--status-danger)",
                    }}
                  >
                    {probeResults[item.provider_code].message} (
                    {probeResults[item.provider_code].latency_ms} ms)
                  </div>
                )}

                {isEditing && (
                  <form
                    onSubmit={(e) => void handleSave(e, item)}
                    style={{
                      marginTop: 6,
                      paddingTop: 10,
                      borderTop: "1px solid var(--border-hairline)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 8,
                    }}
                  >
                    {item.requires_api_key && (
                      <div style={{ display: "flex", gap: 6 }}>
                        <input
                          type={showKey ? "text" : "password"}
                          className="text-input"
                          style={{ flex: 1 }}
                          value={apiKey}
                          onChange={(e) => setApiKey(e.target.value)}
                          placeholder={
                            item.source === "tenant_db"
                              ? "API key baru (kosongkan jika tidak diganti)"
                              : `Tempel API key ${item.display_name}...`
                          }
                          autoComplete="off"
                          aria-label={`API key untuk ${item.display_name}`}
                        />
                        <button
                          type="button"
                          className="icon-btn"
                          onClick={() => setShowKey((v) => !v)}
                          aria-label={showKey ? "Sembunyikan kunci" : "Tampilkan kunci"}
                        >
                          {showKey ? <EyeOff size={15} /> : <Eye size={15} />}
                        </button>
                      </div>
                    )}

                    {(item.requires_email ||
                      item.provider_code === "copyleaks" ||
                      item.provider_code === "drillbit") && (
                      <input
                        type="email"
                        className="text-input"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder={
                          item.provider_code === "crossref_email"
                            ? "email_anda@kampus.ac.id (untuk Crossref Polite Pool)"
                            : "Email akun provider"
                        }
                        aria-label={`Email untuk ${item.display_name}`}
                      />
                    )}

                    {item.supports_base_url && (
                      <input
                        type="url"
                        className="text-input"
                        value={baseUrl}
                        onChange={(e) => setBaseUrl(e.target.value)}
                        placeholder="https://tenant-anda.turnitin.com"
                        aria-label={`Base URL untuk ${item.display_name}`}
                      />
                    )}

                    {item.supports_webhook_secret && (
                      <input
                        type="password"
                        className="text-input"
                        value={webhookSecret}
                        onChange={(e) => setWebhookSecret(e.target.value)}
                        placeholder="Webhook secret (opsional, untuk verifikasi callback)"
                        autoComplete="off"
                        aria-label={`Webhook secret untuk ${item.display_name}`}
                      />
                    )}

                    {item.supports_sandbox && (
                      <label
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 6,
                          fontSize: "0.75rem",
                          color: "var(--ink-secondary)",
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={sandbox}
                          onChange={(e) => setSandbox(e.target.checked)}
                        />
                        <span>Aktifkan Mode Sandbox (pengujian tanpa potong kredit)</span>
                      </label>
                    )}

                    <div style={{ display: "flex", gap: 8 }}>
                      <button
                        type="submit"
                        className="btn btn-primary btn-sm"
                        disabled={
                          busy ||
                          (item.requires_api_key && !apiKey.trim() && item.source !== "tenant_db") ||
                          (item.requires_email && !email.trim())
                        }
                      >
                        Simpan Terenkripsi
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => setEditingCode(null)}
                      >
                        Batal
                      </button>
                    </div>
                  </form>
                )}
              </article>
            );
          })}
        </div>

        {/* Institutional OAI-PMH Harvester Section */}
        <section
          className="admin-panel-card"
          style={{ marginTop: 24 }}
          aria-label="Panen OAI-PMH Repositori Kampus Indonesia"
        >
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 10,
            }}
          >
            <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              <Globe size={17} color="var(--accent)" />
              <div>
                <h2 style={{ margin: 0, fontSize: "0.9375rem", fontWeight: 700 }}>
                  Panen Repositori OAI-PMH Kampus Indonesia ({oaiRepos.length})
                </h2>
                <div style={{ fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
                  100% gratis tanpa API key — mengisi korpus Student Papers dari EPrints, DSpace, &amp;
                  OJS perguruan tinggi.
                </div>
              </div>
            </div>
            {user?.role === "instructor" || user?.role === "admin" ? (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={busy}
                onClick={() => void onSeedIndonesiaOai()}
              >
                Seed 12 Kampus Indonesia
              </button>
            ) : null}
          </div>

          <form
            onSubmit={(e) => void handleAddOai(e)}
            style={{ display: "flex", flexWrap: "wrap", gap: 8 }}
          >
            <input
              type="text"
              className="text-input"
              style={{ flex: "1 1 200px" }}
              value={repoName}
              onChange={(e) => setRepoName(e.target.value)}
              placeholder="Nama repositori (mis. EPrints Universitas X)"
              aria-label="Nama repositori OAI"
            />
            <input
              type="url"
              className="text-input"
              style={{ flex: "2 1 260px" }}
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              placeholder="https://eprints.kampus.ac.id/cgi/oai2"
              aria-label="URL OAI-PMH"
            />
            <select
              className="text-input"
              value={repoSoftware}
              onChange={(e) => setRepoSoftware(e.target.value)}
              aria-label="Software OAI"
            >
              <option value="eprints">EPrints</option>
              <option value="dspace">DSpace</option>
              <option value="ojs">OJS</option>
              <option value="custom">Kustom</option>
            </select>
            <button
              type="submit"
              className="btn btn-secondary"
              disabled={busy || repoName.trim().length < 3 || !repoUrl.trim().startsWith("https://")}
            >
              <Plus size={14} />
              <span>Tambah Endpoint</span>
            </button>
          </form>

          <div style={{ maxHeight: 280, overflowY: "auto" }}>
            {oaiRepos.length === 0 ? (
              <div style={{ fontSize: "0.8125rem", color: "var(--ink-muted)" }}>
                Belum ada repositori terdaftar. Klik <strong>Seed 12 Kampus Indonesia</strong> untuk
                memuat ETD UGM, UI-ana, ITS, IPB, UNDIP, UNAIR, UB, UNHAS, UNS, UPI, UIN Jakarta,
                dan UMY.
              </div>
            ) : (
              oaiRepos.map((repo) => (
                <div className="corpus-row" key={repo.id}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600 }}>{repo.name}</div>
                    <div style={{ fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
                      {repo.domain} · {repo.software_type.toUpperCase()} ·{" "}
                      <span className="tabular">{repo.total_indexed_docs} dokumen terindeks</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={busy}
                    onClick={() => void onHarvestOaiRepo(repo.id)}
                  >
                    <Play size={12} />
                    <span>Panen</span>
                  </button>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
