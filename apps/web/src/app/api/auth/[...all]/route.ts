import { toNextJsHandler } from "better-auth/next-js";
import { ensureBetterAuthMigrated } from "../../../../lib/auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<Response> {
  const auth = await ensureBetterAuthMigrated();
  const handler = toNextJsHandler(auth);
  return handler.GET(request);
}

export async function POST(request: Request): Promise<Response> {
  const auth = await ensureBetterAuthMigrated();
  const handler = toNextJsHandler(auth);
  return handler.POST(request);
}
