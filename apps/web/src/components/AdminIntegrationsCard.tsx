"use client";

import React, { useState } from "react";
import { Globe, KeyRound, Play, Plus, RefreshCw } from "lucide-react";
import type { OaiRepositoryDTO, ProviderConfigDTO } from "../lib/types";

interface AdminIntegrationsCardProps {
  canMutateReport: boolean;
  busy: boolean;
  oaiRepos: OaiRepositoryDTO[];
  providers: ProviderConfigDTO[];
  onRefreshIntegrations: () => Promise<void>;
  onSeedIndonesiaOai: () => Promise<void>;
  onRegisterOaiRepo: (payload: {
    name: string;
    oai_base_url: string;
    software_type: string;
    verify_identify: boolean;
  }) => Promise<void>;
  onHarvestOaiRepo: (repoId: string) => Promise<void>;
  onSaveProviderConfig: (
    providerCode: string,
    payload: {
      enabled: boolean;
      api_key?: string;
      email?: string | null;
      webhook_secret?: string | null;
      sandbox?: boolean;
    }
  ) => Promise<void>;
}

const PROVIDER_OPTIONS = [
  { code: "openalex", label: "OpenAlex API (Gratis · Tanpa CC)" },
  { code: "crossref_email", label: "Crossref Polite Pool Email (Gratis)" },
  { code: "core", label: "CORE API v3 (Gratis · Tanpa CC)" },
  { code: "serper", label: "Serper.dev Google Search (Gratis 2.500 · Tanpa CC)" },
  { code: "exa", label: "Exa AI Web Search (Gratis · Tanpa CC)" },
  { code: "tavily", label: "Tavily Search API (Gratis 1.000/bln · Tanpa CC)" },
  { code: "brave", label: "Brave Web Search API ($5/bln · Perlu CC)" },
  { code: "gptzero", label: "GPTZero AI Detector" },
  { code: "originality", label: "Originality.ai v5 (ID/EN)" },
  { code: "pangram", label: "Pangram AI Detector (EN)" },
  { code: "winston", label: "Winston AI Detector" },
  { code: "copyleaks", label: "Copyleaks Plagiarism v3 (Pro)" },
  { code: "drillbit", label: "DrillBit Plagiarism v1 (Pro)" },
  { code: "tca", label: "Turnitin Core API (TCA v1)" },
] as const;

export const AdminIntegrationsCard = React.memo(function AdminIntegrationsCard({
  canMutateReport,
  busy,
  oaiRepos,
  providers,
  onRefreshIntegrations,
  onSeedIndonesiaOai,
  onRegisterOaiRepo,
  onHarvestOaiRepo,
  onSaveProviderConfig,
}: AdminIntegrationsCardProps) {
  const [repoName, setRepoName] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [repoSoftware, setRepoSoftware] = useState("eprints");

  const [provCode, setProvCode] = useState("brave");
  const [provKey, setProvKey] = useState("");
  const [provEmail, setProvEmail] = useState("");
  const [provWebhookSecret, setProvWebhookSecret] = useState("");
  const [provSandbox, setProvSandbox] = useState(false);

  if (!canMutateReport) {
    return null;
  }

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

  const handleSaveProvider = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!provKey.trim()) return;
    await onSaveProviderConfig(provCode, {
      enabled: true,
      api_key: provKey.trim(),
      email: provEmail.trim() || null,
      webhook_secret: provWebhookSecret.trim() || null,
      sandbox: provSandbox,
    });
    setProvKey("");
    setProvWebhookSecret("");
  };

  return (
    <div className="admin-desk-grid">
      <section className="admin-panel-card" aria-label="Repositori OAI-PMH Kampus Indonesia">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
            <Globe size={16} color="var(--accent)" />
            <h2 style={{ margin: 0, fontSize: "0.9375rem", fontWeight: 700 }}>
              Panen OAI-PMH Repositori ({oaiRepos.length})
            </h2>
          </div>
          <div style={{ display: "inline-flex", gap: 6 }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={busy}
              onClick={() => void onSeedIndonesiaOai()}
            >
              Seed Kampus ID
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy}
              onClick={() => void onRefreshIntegrations()}
              aria-label="Segarkan daftar OAI"
            >
              <RefreshCw size={13} />
            </button>
          </div>
        </div>

        <form
          onSubmit={(e) => void handleAddOai(e)}
          style={{ display: "flex", flexDirection: "column", gap: 8 }}
        >
          <input
            type="text"
            className="text-input"
            value={repoName}
            onChange={(e) => setRepoName(e.target.value)}
            placeholder="Nama repositori kampus (mis. EPrints Univ X)"
            aria-label="Nama repositori OAI"
          />
          <div style={{ display: "flex", gap: 8 }}>
            <input
              type="url"
              className="text-input"
              style={{ flex: 1 }}
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              placeholder="https://eprints.kampus.ac.id/cgi/oai2"
              aria-label="URL endpoint OAI-PMH"
            />
            <select
              className="text-input"
              value={repoSoftware}
              onChange={(e) => setRepoSoftware(e.target.value)}
              aria-label="Tipe perangkat lunak repositori"
            >
              <option value="eprints">EPrints</option>
              <option value="dspace">DSpace</option>
              <option value="ojs">OJS</option>
              <option value="custom">Kustom</option>
            </select>
          </div>
          <button
            type="submit"
            className="btn btn-secondary btn-sm"
            disabled={busy || repoName.trim().length < 3 || !repoUrl.trim().startsWith("https://")}
            style={{ alignSelf: "flex-start" }}
          >
            <Plus size={13} />
            <span>Daftarkan Endpoint OAI-PMH</span>
          </button>
        </form>

        <div style={{ maxHeight: 220, overflowY: "auto" }}>
          {oaiRepos.length === 0 ? (
            <div style={{ fontSize: "0.78125rem", color: "var(--ink-muted)" }}>
              Belum ada repositori OAI-PMH terdaftar. Klik &quot;Seed Kampus ID&quot; untuk memuat 12
              repositori PTN/PTS Indonesia.
            </div>
          ) : (
            oaiRepos.map((repo) => (
              <div className="corpus-row" key={repo.id}>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600 }}>{repo.name}</div>
                  <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                    {repo.domain} · {repo.software_type.toUpperCase()} ·{" "}
                    <span className="tabular">{repo.total_indexed_docs} dok</span>
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  disabled={busy}
                  onClick={() => void onHarvestOaiRepo(repo.id)}
                  title="Panen metadata OAI-PMH secara inkremental"
                >
                  <Play size={12} />
                  <span>Panen</span>
                </button>
              </div>
            ))
          )}
        </div>
      </section>

      <section className="admin-panel-card" aria-label="Kredensial Provider Eksternal Terenkripsi">
        <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
          <KeyRound size={16} color="var(--accent)" />
          <h2 style={{ margin: 0, fontSize: "0.9375rem", fontWeight: 700 }}>
            Konektor Provider Pro &amp; AI (AES-256-GCM)
          </h2>
        </div>

        <form
          onSubmit={(e) => void handleSaveProvider(e)}
          style={{ display: "flex", flexDirection: "column", gap: 8 }}
        >
          <select
            className="text-input"
            value={provCode}
            onChange={(e) => setProvCode(e.target.value)}
            aria-label="Pilih provider eksternal"
          >
            {PROVIDER_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                {opt.label}
              </option>
            ))}
          </select>
          <input
            type="password"
            className="text-input"
            value={provKey}
            onChange={(e) => setProvKey(e.target.value)}
            placeholder="API Key provider (dienkripsi AES-256-GCM, tidak pernah ditampilkan ulang)"
            autoComplete="off"
            aria-label="API Key Provider"
          />
          <div style={{ display: "flex", gap: 8 }}>
            <input
              type="email"
              className="text-input"
              style={{ flex: 1 }}
              value={provEmail}
              onChange={(e) => setProvEmail(e.target.value)}
              placeholder="Email akun provider (opsional)"
              aria-label="Email akun provider"
            />
            <input
              type="password"
              className="text-input"
              style={{ flex: 1 }}
              value={provWebhookSecret}
              onChange={(e) => setProvWebhookSecret(e.target.value)}
              placeholder="Webhook secret (opsional)"
              autoComplete="off"
              aria-label="Webhook secret"
            />
          </div>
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
              checked={provSandbox}
              onChange={(e) => setProvSandbox(e.target.checked)}
            />
            <span>Mode Sandbox / Pengujian (untuk Copyleaks v3)</span>
          </label>
          <button
            type="submit"
            className="btn btn-secondary btn-sm"
            disabled={busy || !provKey.trim()}
            style={{ alignSelf: "flex-start" }}
          >
            Simpan Kredensial Terenkripsi
          </button>
        </form>

        <div style={{ maxHeight: 160, overflowY: "auto" }}>
          {providers.length === 0 ? (
            <div style={{ fontSize: "0.78125rem", color: "var(--ink-muted)" }}>
              Belum ada kunci eksternal tersimpan. Engine lokal Sovereign Deep v6 tetap berjalan
              penuh tanpa API key berbayar.
            </div>
          ) : (
            providers.map((p) => (
              <div className="corpus-row" key={p.provider_code}>
                <div>
                  <strong className="mono">{p.provider_code}</strong>
                  <div style={{ fontSize: "0.71875rem", color: "var(--ink-secondary)" }}>
                    Key: <span className="mono">{p.key_masked}</span>
                    {p.email ? ` · ${p.email}` : ""}
                  </div>
                </div>
                <span className={`verdict-pill ${p.enabled ? "safe" : ""}`}>
                  {p.enabled ? "Aktif" : "Nonaktif"}
                </span>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
});
