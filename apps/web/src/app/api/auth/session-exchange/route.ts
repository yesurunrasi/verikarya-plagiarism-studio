import crypto from "node:crypto";
import { SignJWT } from "jose";
import { headers } from "next/headers";
import { NextResponse } from "next/server";
import {
  ensureBetterAuthMigrated,
  getAuthBridgeSecret,
  getInternalApiOrigin,
  isTrustedRequestOrigin,
} from "../../../../lib/auth";
import { AuthTokenResponseSchema } from "../../../../lib/schemas";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const NO_STORE_HEADERS = {
  "Cache-Control": "no-store, private",
  Pragma: "no-cache",
};

export async function POST(): Promise<NextResponse> {
  try {
    const reqHeaders = await headers();
    if (!isTrustedRequestOrigin(reqHeaders)) {
      return NextResponse.json(
        { detail: "Permintaan lintas-origin ditolak oleh kebijakan CSRF." },
        { status: 403, headers: NO_STORE_HEADERS }
      );
    }

    const auth = await ensureBetterAuthMigrated();
    // Always bypass cookieCache so signed-out/revoked Better Auth sessions fail immediately
    const session = await auth.api.getSession({
      headers: reqHeaders,
      query: { disableCookieCache: true },
    });

    if (!session?.user?.id || !session?.user?.email) {
      return NextResponse.json(
        { detail: "Sesi Better Auth belum aktif. Silakan masuk terlebih dahulu." },
        { status: 401, headers: NO_STORE_HEADERS }
      );
    }

    const secretBytes = new TextEncoder().encode(getAuthBridgeSecret());
    const bridgeJwt = await new SignJWT({
      email: session.user.email,
      name: session.user.name || session.user.email.split("@")[0] || "Pengguna VeriKarya",
      email_verified: Boolean(session.user.emailVerified),
    })
      .setProtectedHeader({ alg: "HS256" })
      .setSubject(session.user.id)
      .setIssuer("verikarya-better-auth")
      .setAudience("verikarya-api")
      .setJti(crypto.randomUUID())
      .setIssuedAt()
      .setExpirationTime("120s")
      .sign(secretBytes);

    const apiOrigin = getInternalApiOrigin();
    const upstream = await fetch(`${apiOrigin}/v1/auth/better-auth/exchange`, {
      method: "POST",
      headers: {
        "X-Better-Auth-Bridge": bridgeJwt,
      },
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });

    const rawBody: unknown = await upstream.json().catch(() => null);
    if (!upstream.ok) {
      const detail =
        rawBody &&
        typeof rawBody === "object" &&
        "detail" in rawBody &&
        typeof (rawBody as { detail: unknown }).detail === "string"
          ? (rawBody as { detail: string }).detail
          : `Sinkronisasi sesi gagal (HTTP ${upstream.status}).`;
      return NextResponse.json(
        { detail },
        { status: upstream.status, headers: NO_STORE_HEADERS }
      );
    }

    const parsed = AuthTokenResponseSchema.safeParse(rawBody);
    if (!parsed.success) {
      return NextResponse.json(
        { detail: "Respons pertukaran sesi server tidak sesuai kontrak skema." },
        { status: 502, headers: NO_STORE_HEADERS }
      );
    }

    return NextResponse.json(parsed.data, { status: 200, headers: NO_STORE_HEADERS });
  } catch (err) {
    const safeMsg = err instanceof Error ? err.message : "unknown_error";
    console.error(`[BetterAuthExchange] Session exchange unavailable: ${safeMsg}`);
    return NextResponse.json(
      { detail: "Layanan sinkronisasi sesi sedang tidak dapat dijangkau." },
      { status: 503, headers: NO_STORE_HEADERS }
    );
  }
}
