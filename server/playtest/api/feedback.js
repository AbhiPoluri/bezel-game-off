// Playtest feedback (server/playtest): POST /api/feedback stores one form, feedback/<time>-<random>.json,
// in the boards' database (lib/store.js: Supabase; it was a private blob till the Blob store was
// cut off, 2026-11-22, and the form failed with it). GET /api/feedback?key=<FEEDBACK_KEY> returns
// every entry, newest first (the owner reads them with tools/playtest_feedback.py), the old blob
// ones too while that store still answers. No key in the page: only the project's env var holds it.
import { defaultStore } from "../lib/store.js";

const MAX_BODY = 16 * 1024;
const FIELDS = ["name", "played", "feel", "shift", "stuck", "best", "bugs", "again", "device"];
const hits = new Map(); // ip -> [times]

function limited(ip) {
  const now = Date.now();
  const t = (hits.get(ip) || []).filter((x) => now - x < 60_000);
  t.push(now);
  hits.set(ip, t);
  return t.length > 6;
}

function clean(body) {
  const out = {};
  for (const f of FIELDS) {
    let v = body[f];
    if (Array.isArray(v)) v = v.map(String).slice(0, 8).join(", ");
    if (v === undefined || v === null) continue;
    out[f] = String(v).slice(0, 4000);
  }
  return out;
}

const json = (o, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });

export async function POST(request) {
  const ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "?";
  if (limited(ip)) return json({ ok: false, error: "slow down" }, 429);
  const text = await request.text();
  if (text.length > MAX_BODY) return json({ ok: false, error: "too long" }, 413);
  let body;
  try {
    body = JSON.parse(text);
  } catch {
    return json({ ok: false, error: "not JSON" }, 400);
  }
  if (!body || typeof body !== "object") return json({ ok: false, error: "empty" }, 400);
  const entry = { at: new Date().toISOString(), ...clean(body) };
  const filled = FIELDS.some((f) => f !== "device" && entry[f]);
  if (!filled) return json({ ok: false, error: "empty" }, 400);
  const id = entry.at.replace(/[:.]/g, "-") + "-" + Math.random().toString(36).slice(2, 8);
  await defaultStore().putJSON(`feedback/${id}.json`, entry);
  return json({ ok: true });
}

export async function GET(request) {
  const key = new URL(request.url).searchParams.get("key") || "";
  if (!process.env.FEEDBACK_KEY || key !== process.env.FEEDBACK_KEY) return json({ ok: false, error: "no" }, 403);
  const out = (await defaultStore().listJSON("feedback/")).filter(Boolean);
  let old = "none";
  if (process.env.BLOB_READ_WRITE_TOKEN) {
    try {
      const { list, get } = await import("@vercel/blob");
      let cursor;
      do {
        const page = await list({ prefix: "feedback/", cursor, limit: 1000 });
        for (const b of page.blobs) {
          const r = await get(b.pathname, { access: "private", useCache: false });
          if (r && r.statusCode === 200) out.push({ ...JSON.parse(await new Response(r.stream).text()), from: "blob" });
        }
        cursor = page.hasMore ? page.cursor : undefined;
      } while (cursor);
      old = "read";
    } catch (e) {
      old = "unreadable: " + String(e.message || e).slice(0, 120);
    }
  }
  out.sort((a, b) => (a.at < b.at ? 1 : -1));
  return json({ ok: true, count: out.length, old_blob: old, entries: out });
}
