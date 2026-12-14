import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";
import { betterAuth } from "better-auth";
import { getMigrations } from "better-auth/db/migration";
import { nextCookies } from "better-auth/next-js";
import { Pool } from "pg";

const WEB_DATA_DIR = path.resolve(process.cwd(), "data");
const DEV_AUTH_SECRET_PATH = path.join(WEB_DATA_DIR, ".dev_better_auth.secret");
const DEV_SQLITE_DB_PATH = path.join(WEB_DATA_DIR, "better-auth.sqlite");
const DEV_BACKEND_BRIDGE_PATHS = [
  path.resolve(process.cwd(), "..", "..", "services", "api", "data", ".dev_bridge.secret"),
  path.resolve(process.cwd(), "services", "api", "data", ".dev_bridge.secret"),
];

function isStrictProductionDeployment(): boolean {
  if ((process.env.VERIKARYA_ENV || "").trim().toLowerCase() === "production") {
    return true;
  }
  const configuredUrl = (
    process.env.BETTER_AUTH_URL ||
    process.env.NEXT_PUBLIC_APP_URL ||
    ""
  ).trim();
  if (!configuredUrl) return false;
  try {
    const parsed = new URL(configuredUrl);
    return parsed.hostname !== "localhost" && parsed.hostname !== "127.0.0.1";
  } catch {
    return false;
  }
}

function readOrCreateDevSecret(filePath: string): string {
  try {
    if (fs.existsSync(filePath)) {
      const existing = fs.readFileSync(filePath, "utf8").trim();
      if (existing.length >= 32) return existing;
    }
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    const fresh = crypto.randomBytes(48).toString("base64url");
    fs.writeFileSync(filePath, fresh, { encoding: "utf8", mode: 0o600 });
    return fresh;
  } catch {
    return crypto.randomBytes(48).toString("base64url");
  }
}

const WEAK_SECRET_MARKERS = [
  "change_me",
  "replace_me",
  "example",
  "placeholder",
  "default_secret",
];

function assertStrongProductionSecret(envName: string, raw: string): string {
  const cleaned = raw.trim();
  if (cleaned.length < 32) {
    throw new Error(`${envName} (>=32 chars) is mandatory for production deployments.`);
  }
  const lower = cleaned.toLowerCase();
  if (WEAK_SECRET_MARKERS.some((marker) => lower.includes(marker))) {
    throw new Error(
      `${envName} still contains a public template placeholder; generate a random CSPRNG secret.`
    );
  }
  if (new Set(cleaned).size < 10) {
    throw new Error(`${envName} has insufficient entropy for production deployments.`);
  }
  return cleaned;
}

function resolveBetterAuthSecret(): string {
  const envSecret = (process.env.BETTER_AUTH_SECRET || "").trim();
  if (isStrictProductionDeployment()) {
    const validated = assertStrongProductionSecret("BETTER_AUTH_SECRET", envSecret);
    const bridgeEnv = (process.env.VERIKARYA_AUTH_BRIDGE_SECRET || "").trim();
    if (bridgeEnv && validated === bridgeEnv) {
      throw new Error(
        "BETTER_AUTH_SECRET and VERIKARYA_AUTH_BRIDGE_SECRET must be distinct values."
      );
    }
    return validated;
  }
  if (envSecret.length >= 32) {
    return envSecret;
  }
  return readOrCreateDevSecret(DEV_AUTH_SECRET_PATH);
}

export function getAuthBridgeSecret(): string {
  const envSecret = (process.env.VERIKARYA_AUTH_BRIDGE_SECRET || "").trim();
  if (isStrictProductionDeployment()) {
    return assertStrongProductionSecret("VERIKARYA_AUTH_BRIDGE_SECRET", envSecret);
  }
  if (envSecret.length >= 32) {
    return envSecret;
  }
  for (const candidate of DEV_BACKEND_BRIDGE_PATHS) {
    try {
      if (fs.existsSync(/*turbopackIgnore: true*/ candidate)) {
        const saved = fs.readFileSync(/*turbopackIgnore: true*/ candidate, "utf8").trim();
        if (saved.length >= 32) return saved;
      }
    } catch {
      // Continue trying fallback paths
    }
  }
  return readOrCreateDevSecret(DEV_BACKEND_BRIDGE_PATHS[0]);
}

export function getInternalApiOrigin(): string {
  return (process.env.VERIKARYA_API_INTERNAL_URL || "http://127.0.0.1:8000").replace(
    /\/+$/,
    ""
  );
}

function resolveBaseUrl(): string {
  return (
    process.env.BETTER_AUTH_URL ||
    process.env.NEXT_PUBLIC_APP_URL ||
    "http://localhost:3000"
  ).replace(/\/+$/, "");
}

export function resolveTrustedOrigins(baseUrl = resolveBaseUrl()): string[] {
  const origins = new Set<string>([baseUrl]);
  const extra = (process.env.BETTER_AUTH_TRUSTED_ORIGINS || "").split(",");
  for (const item of extra) {
    const cleaned = item.trim().replace(/\/+$/, "");
    if (cleaned) origins.add(cleaned);
  }
  if (!isStrictProductionDeployment()) {
    origins.add("http://localhost:3000");
    origins.add("http://127.0.0.1:3000");
  }
  return Array.from(origins);
}

export function isTrustedRequestOrigin(reqHeaders: Headers): boolean {
  const secFetchSite = (reqHeaders.get("sec-fetch-site") || "").trim().toLowerCase();
  if (secFetchSite && secFetchSite !== "same-origin" && secFetchSite !== "none") {
    return false;
  }
  const trusted = new Set(resolveTrustedOrigins());
  const origin = (reqHeaders.get("origin") || "").trim().replace(/\/+$/, "");
  if (origin) {
    return trusted.has(origin);
  }
  const referer = (reqHeaders.get("referer") || "").trim();
  if (referer) {
    try {
      return trusted.has(new URL(referer).origin);
    } catch {
      return false;
    }
  }
  return true;
}

function createAuthDatabase(): Pool | DatabaseSync {
  const dbUrl = (process.env.BETTER_AUTH_DATABASE_URL || "").trim();
  if (dbUrl.startsWith("postgres://") || dbUrl.startsWith("postgresql://")) {
    return new Pool({
      connectionString: dbUrl,
      max: 10,
      idleTimeoutMillis: 30_000,
      connectionTimeoutMillis: 5_000,
    });
  }
  const sqlitePath =
    dbUrl.startsWith("sqlite://")
      ? dbUrl.replace(/^sqlite:\/\//, "")
      : DEV_SQLITE_DB_PATH;
  if (sqlitePath !== ":memory:") {
    fs.mkdirSync(path.dirname(sqlitePath), { recursive: true });
  }
  const db = new DatabaseSync(sqlitePath);
  db.exec("PRAGMA journal_mode = WAL;");
  db.exec("PRAGMA foreign_keys = ON;");
  return db;
}

type BetterAuthInstance = ReturnType<typeof createBetterAuthInstance>;

function createBetterAuthInstance() {
  const baseURL = resolveBaseUrl();
  const secret = resolveBetterAuthSecret();
  const database = createAuthDatabase();

  return betterAuth({
    appName: "VeriKarya Studio",
    baseURL,
    secret,
    database,
    trustedOrigins: resolveTrustedOrigins(baseURL),
    emailAndPassword: {
      enabled: true,
      minPasswordLength: 10,
      maxPasswordLength: 128,
      autoSignIn: true,
    },
    rateLimit: {
      enabled: true,
      window: 60,
      max: 30,
    },
    session: {
      expiresIn: 60 * 60 * 24 * 7,
      updateAge: 60 * 60 * 24,
      cookieCache: {
        enabled: true,
        maxAge: 300,
      },
    },
    advanced: {
      useSecureCookies: baseURL.startsWith("https://"),
    },
    plugins: [nextCookies()],
  });
}

const globalForAuth = globalThis as unknown as {
  __verikaryaBetterAuth?: BetterAuthInstance;
  __verikaryaBetterAuthMigrated?: Promise<void>;
};

export function getAuth(): BetterAuthInstance {
  if (!globalForAuth.__verikaryaBetterAuth) {
    globalForAuth.__verikaryaBetterAuth = createBetterAuthInstance();
  }
  return globalForAuth.__verikaryaBetterAuth;
}

export async function ensureBetterAuthMigrated(): Promise<BetterAuthInstance> {
  const instance = getAuth();
  if (!globalForAuth.__verikaryaBetterAuthMigrated) {
    globalForAuth.__verikaryaBetterAuthMigrated = (async () => {
      const { runMigrations } = await getMigrations(instance.options);
      await runMigrations();
    })().catch((err) => {
      globalForAuth.__verikaryaBetterAuthMigrated = undefined;
      throw err;
    });
  }
  await globalForAuth.__verikaryaBetterAuthMigrated;
  return instance;
}
