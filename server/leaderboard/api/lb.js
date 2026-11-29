// The Vercel function: every endpoint in one (vercel.json rewrites /run, /board, /ghost here).
import { handle, corsHeaders, HttpError, MAX_BODY } from "../lib/board.js";
import { defaultStore } from "../lib/store.js";
import { maskOut } from "../lib/names.js";

const store = defaultStore();

async function serve(request) {
  const url = new URL(request.url);
  const path = url.searchParams.get("p") ? "/" + url.searchParams.get("p") : url.pathname.replace(/^\/api\/lb/, "") || "/";
  const cors = corsHeaders(request.headers.get("origin"));
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  const ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "?";
  let status = 200;
  let out;
  try {
    let body = null;
    if (request.method === "POST") {
      const text = await request.text();
      if (text.length > MAX_BODY) throw new HttpError(413, "too big");
      try {
        body = JSON.parse(text);
      } catch {
        throw new HttpError(400, "not JSON");
      }
    }
    out = await handle(store, request.method, path, url.searchParams, body, ip);
  } catch (e) {
    status = e instanceof HttpError ? e.status : 500;
    out = { ok: false, error: e instanceof HttpError ? e.message : "server error" };
    if (status === 500) console.error(e);
  }
  return new Response(JSON.stringify(maskOut(out)), {
    status,
    headers: { ...cors, "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

export const GET = serve;
export const POST = serve;
export const OPTIONS = serve;
