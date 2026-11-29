// Bezel leaderboards: the rules, with the storage left to the caller (store.js: Vercel Blob, or
// a folder on disk for the local server). One board per level path: every name's best run,
// fastest first, the top GHOSTS of them with their ghost kept.
//
//   POST /run    {level, name, ticks, ghost, client_version} -> {ok, rank, total, best, improved, top}
//   GET  /board?level=…&limit=10[&name=…]                    -> {level, total, top, you?}
//   GET  /ghost?level=…&rank=1                                -> {level, rank, name, ticks, ghost}
//   POST /claim  {name, pass}                                  -> {ok, name, token, new}
//   POST /save   {name, token[, data]}                         -> {ok, data, at}
//   GET  /overall?limit=10[&name=…]                            -> {ok, top: [{rank, name, points, levels}], total, you?}
//
// The overall board (owner 2026-11-22: "an overall leaderboard in general"): every level you've
// finished is worth points for how close your best is to its par (1000 at par, up to 1500 under;
// a level with no par 500), summed. Each runner's total lives in their own file (totals/<name>),
// updated when a best improves; the board is those, sorted, cached for a minute.
//
// A save (owner 2026-11-22: "can we save based on account"): a claimed name's small record of
// what should follow the player between browsers: {saved: [level paths], wings: {lesson: true}}.
// With data it's replaced (the client merges first), without it's read; either needs a token.
//
// Names (owner 2026-11-22: "should add a password when u set ur name"): the first /claim of a
// name sets its password (stored as a salted PBKDF2 hash) and the name is that player's; a /claim
// with the right password hands that device a token (only its hash is kept, eight devices a name).
// A run under a claimed name needs one of its tokens. Names are claimed case-insensitively. Names
// with a "#" (the old random-tag names) can't be claimed and still post as before.
//
// The Python twin (board.py, used by tools/dev_server.py and serve.py) follows the same rules;
// test_api.py runs against either.
import { blocked } from "./names.js";
import { createHash, pbkdf2Sync, randomBytes, timingSafeEqual } from "node:crypto";
import { readFileSync } from "node:fs";

export const TICK_HZ = 120;
export const MAX_ENTRIES = 1000; // names kept per level (each name's best)
export const GHOSTS = 10; // ranks whose ghost is kept
export const MAX_GHOST = 65536; // base64 chars
// No too-fast floor against par: pars are the route bot's times and people beat them by a lot
// (real 1v1 bests at 0.51-0.55 of par; faster ones were refused at 0.5). Owner 2026-11-22:
// "dont throw out any times".
export const MAX_BODY = 80000;
export const RATE = { runs: 12, per_ms: 60_000 }; // POST /run per IP
const LEVEL_RE = /^res:\/\/[A-Za-z0-9_\-./]{1,160}\.(tscn|json)$/;
const B64_RE = /^[A-Za-z0-9+/]*={0,2}$/;
const MIN_TICKS = 3 * TICK_HZ; // no level is cleared in under 3 s
const MAX_TICKS = 60 * 60 * TICK_HZ; // nor counts after an hour

let PARS = {};
try {
  PARS = JSON.parse(readFileSync(new URL("./pars.json", import.meta.url), "utf8"));
} catch {
  PARS = {};
}

export const PARS_OF = (level) => PARS[level] || 0;
export const key = (s) => createHash("sha1").update(s).digest("hex").slice(0, 20);
export const boardPath = (level) => `boards/${key(level)}.json`;
export const ghostPath = (level, name) => `ghosts/${key(level)}/${key(name)}.txt`;
export const claimPath = (name) => `claims/${key(name.toLowerCase())}.json`;
export const savePath = (name) => `saves/${key(name.toLowerCase())}.json`;
const SAVE_CITIES = 300;
const WING_RE = /^[a-z_]{1,24}$/;
export const PASS_MIN = 4;
export const PASS_MAX = 64;
const PBKDF2_ITER = 60000;
const TOKENS = 8; // devices signed in to one name
const sha256 = (s) => createHash("sha256").update(s).digest("hex");
export const hashPass = (pass, salt) => pbkdf2Sync(pass, salt, PBKDF2_ITER, 32, "sha256").toString("hex");

export class HttpError extends Error {
  constructor(status, msg) {
    super(msg);
    this.status = status;
  }
}

export function checkLevel(level) {
  if (typeof level !== "string" || !LEVEL_RE.test(level) || level.includes(".."))
    throw new HttpError(400, "bad level");
  return level;
}

export function checkName(name) {
  if (typeof name !== "string") throw new HttpError(400, "bad name");
  const n = name.trim();
  const chars = [...n];
  // printable: no control or format characters, no newlines; 1-16 characters
  if (chars.length < 1 || chars.length > 16 || /[\p{C}]/u.test(n)) throw new HttpError(400, "bad name");
  if (blocked(n.split("#")[0])) throw new HttpError(400, "name not allowed");  // (lib/names.js)
  return n;
}

export function checkRun(body) {
  if (!body || typeof body !== "object") throw new HttpError(400, "not a JSON object");
  const level = checkLevel(body.level);
  const name = checkName(body.name);
  const ticks = body.ticks;
  if (!Number.isInteger(ticks) || ticks < MIN_TICKS || ticks > MAX_TICKS) throw new HttpError(400, "bad ticks");
  let ghost = body.ghost ?? "";
  if (typeof ghost !== "string" || ghost.length > MAX_GHOST || !B64_RE.test(ghost)) throw new HttpError(400, "bad ghost");
  const cv = String(body.client_version ?? "").slice(0, 32);
  const token = typeof body.token === "string" ? body.token.slice(0, 128) : "";
  return { level, name, ticks, ghost, client_version: cv, token };
}

export function emptyBoard(level) {
  return { level, entries: [] };
}

// entries: [{name, ticks, at, cv}] sorted by ticks, then who got there first
function sortEntries(e) {
  e.sort((a, b) => a.ticks - b.ticks || a.at - b.at);
}

export function rankOf(board, name) {
  const i = board.entries.findIndex((e) => e.name === name);
  return i < 0 ? null : { rank: i + 1, ticks: board.entries[i].ticks };
}

export function top(board, limit) {
  return board.entries.slice(0, limit).map((e, i) => ({ rank: i + 1, name: e.name, ticks: e.ticks }));
}

// Apply a checked run to a board (mutates). Returns what changed, for the store to act on.
export function applyRun(board, run, now = Date.now()) {
  const before = new Map(board.entries.slice(0, GHOSTS).map((e) => [e.name, true]));
  const cur = board.entries.find((e) => e.name === run.name);
  let improved = false;
  if (!cur) {
    board.entries.push({ name: run.name, ticks: run.ticks, at: now, cv: run.client_version, g: false });
    improved = true;
  } else if (run.ticks < cur.ticks) {
    Object.assign(cur, { ticks: run.ticks, at: now, cv: run.client_version, g: false });
    improved = true;
  }
  sortEntries(board.entries);
  const dropped = board.entries.splice(MAX_ENTRIES).map((e) => e.name);
  const me = rankOf(board, run.name);
  const writeGhost = improved && run.ghost !== "" && me && me.rank <= GHOSTS;
  if (writeGhost) board.entries[me.rank - 1].g = true;
  // ghosts pushed out of the top GHOSTS are deleted
  const fell = [];
  board.entries.forEach((e, i) => {
    if (i >= GHOSTS && e.g) {
      e.g = false;
      if (before.has(e.name)) fell.push(e.name);
    }
  });
  for (const n of dropped) if (before.has(n)) fell.push(n);
  return { improved, writeGhost, dropGhosts: fell, me };
}

export function limitParam(v, dflt = 10) {
  const n = parseInt(v ?? "", 10);
  return Number.isFinite(n) ? Math.min(Math.max(n, 1), 100) : dflt;
}

// --- rate limit: per IP, per instance (best effort: Fluid compute keeps instances warm) ---------
const hits = new Map();
export function checkPass(pass) {
  if (typeof pass !== "string") throw new HttpError(400, "bad password");
  const n = [...pass].length;
  if (n < PASS_MIN || n > PASS_MAX) throw new HttpError(400, `a password is ${PASS_MIN} to ${PASS_MAX} characters`);
  return pass;
}

// a name's claim: {name, salt, hash, tokens: [sha256(token)], at}
export async function claimName(store, body) {
  if (!body || typeof body !== "object") throw new HttpError(400, "not a JSON object");
  const name = checkName(body.name);
  if (name.includes("#")) throw new HttpError(400, "no # in a name");
  const pass = checkPass(body.pass);
  let claim = await store.getClaim(name);
  const fresh = !claim;
  if (fresh) {
    const salt = randomBytes(16).toString("hex");
    claim = { name, salt, hash: hashPass(pass, salt), tokens: [], at: Date.now() };
  } else {
    const a = Buffer.from(hashPass(pass, claim.salt), "hex");
    const b = Buffer.from(claim.hash, "hex");
    if (a.length !== b.length || !timingSafeEqual(a, b)) throw new HttpError(403, "name taken");
  }
  const token = randomBytes(24).toString("hex");
  claim.tokens = [sha256(token), ...(claim.tokens || [])].slice(0, TOKENS);
  await store.putClaim(claim);
  return { ok: true, name: claim.name, token, new: fresh };
}

export async function checkToken(store, name, token) {
  const claim = await store.getClaim(name);
  if (!claim) throw new HttpError(403, "claim this name first");
  if (typeof token !== "string" || !token || !(claim.tokens || []).includes(sha256(token.slice(0, 128))))
    throw new HttpError(403, "not your name");
  return claim;
}

export function checkSaveData(d) {
  if (!d || typeof d !== "object" || Array.isArray(d)) throw new HttpError(400, "bad save");
  const saved = d.saved ?? [];
  if (!Array.isArray(saved) || saved.length > SAVE_CITIES) throw new HttpError(400, "bad save");
  const out = { saved: [], wings: {} };
  for (const p of saved) out.saved.push(checkLevel(p));
  // days in a row on the daily city (owner 2026-11-23): {last: "YYYY-MM-DD", count}
  if (d.daily !== undefined && d.daily !== null) {
    const dl = d.daily;
    if (typeof dl !== "object" || !/^\d{4}-\d{2}-\d{2}$/.test(String(dl.last || "")) || !Number.isInteger(dl.count) || dl.count < 0 || dl.count > 100000)
      throw new HttpError(400, "bad save");
    out.daily = { last: dl.last, count: dl.count };
  }
  // Daily Endless's days in a row (2026-11-24): the same shape as the daily city's
  if (d.edaily !== undefined && d.edaily !== null) {
    const dl = d.edaily;
    if (typeof dl !== "object" || !/^\d{4}-\d{2}-\d{2}$/.test(String(dl.last || "")) || !Number.isInteger(dl.count) || dl.count < 0 || dl.count > 100000)
      throw new HttpError(400, "bad save");
    out.edaily = { last: dl.last, count: dl.count };
  }
  // cosmetics and cases (owner 2026-11-24): kept as the game sends them, checked for shape and size
  if (d.cos !== undefined && d.cos !== null) {
    const c = d.cos;
    const ID = /^[a-z_]{1,32}$/;
    if (typeof c !== "object" || Array.isArray(c) || JSON.stringify(c).length > 20000) throw new HttpError(400, "bad save");
    const owned = Array.isArray(c.owned) ? c.owned.filter((x) => typeof x === "string" && ID.test(x)).slice(0, 200) : [];
    const eq = {};
    for (const s of ["glove", "held", "watch", "trail", "hat"]) eq[s] = typeof (c.equipped || {})[s] === "string" && (c.equipped[s] === "" || ID.test(c.equipped[s])) ? c.equipped[s] : "";
    const num = (v) => (Number.isInteger(v) && v >= 0 && v <= 100000 ? v : 0);
    const earned = {};
    for (const [k, v] of Object.entries(c.earned && typeof c.earned === "object" ? c.earned : {}).slice(0, 2000))
      if (typeof k === "string" && k.length <= 200 && v === true) earned[k] = true;
    out.cos = { owned, equipped: eq, cases: num(c.cases), scrap: num(c.scrap), earned, opened: num(c.opened) };
    const wk = checkWeekly(c.wk);
    if (wk) out.cos.wk = wk;
  }
  const wings = d.wings ?? {};
  if (!wings || typeof wings !== "object" || Array.isArray(wings) || Object.keys(wings).length > 32) throw new HttpError(400, "bad save");
  for (const [k, v] of Object.entries(wings)) {
    if (!WING_RE.test(k)) throw new HttpError(400, "bad save");
    if (v) out.wings[k] = true;
  }
  return out;
}

// This week's challenges (2026-11-24, scripts/modes/challenges.gd): {w: week, p: {id: [tokens]}}, a few
// short tokens per challenge. Anything else is dropped (not refused: the rest of the save is good).
const WK_ID = /^[a-z0-9_]{1,24}$/;
export function checkWeekly(v) {
  if (!v || typeof v !== "object" || Array.isArray(v) || !Number.isInteger(v.w) || v.w < 0 || v.w > 100000) return null;
  const p = {};
  for (const [id, toks] of Object.entries(v.p && typeof v.p === "object" && !Array.isArray(v.p) ? v.p : {}).slice(0, 24)) {
    if (!WK_ID.test(id) || !Array.isArray(toks)) continue;
    p[id] = toks.filter((t) => typeof t === "string" && t.length <= 120).slice(0, 12);
  }
  return { w: v.w, p };
}

// Two copies of the week's challenges: the newer week, or (the same week) each one's tokens joined;
// a distance ("d<metres>") keeps the best.
export function mergeWeekly(a, b) {
  if (!a) return b || undefined;
  if (!b) return a;
  if (a.w !== b.w) return a.w > b.w ? a : b;
  const p = {};
  for (const id of new Set([...Object.keys(a.p), ...Object.keys(b.p)])) {
    let u = [...new Set([...(a.p[id] || []), ...(b.p[id] || [])])];
    if (u.length && u.every((t) => /^d\d+$/.test(t))) u = [u.reduce((x, y) => (+y.slice(1) > +x.slice(1) ? y : x))];
    p[id] = u.slice(0, 12);
  }
  return { w: a.w, p };
}

// The newest 400 reasons paid (the oldest go first; the game keeps 300): a save that's synced from
// many devices for months doesn't grow past the size check.
function capEarned(e) {
  const keys = Object.keys(e);
  if (keys.length <= 400) return e;
  const out = {};
  for (const k of keys.slice(keys.length - 400)) out[k] = true;
  return out;
}

// The later run of days ({last, count}): the account's or the device's.
function laterRun(a, b) {
  if (!a) return b;
  if (!b) return a;
  if (a.last !== b.last) return a.last > b.last ? a : b;
  return a.count >= b.count ? a : b;
}

export async function saveData(store, body) {
  if (!body || typeof body !== "object") throw new HttpError(400, "not a JSON object");
  const name = checkName(body.name);
  if (name.includes("#")) throw new HttpError(403, "claim this name first");
  const claim = await checkToken(store, name, body.token);
  if (body.data !== undefined) {
    const data = checkSaveData(body.data);
    // cosmetics are merged, never replaced (owner 2026-11-24: "cosmetics dont sync with ur account"):
    // a device that hadn't caught up yet sent its empty Locker and wiped what you'd won elsewhere
    const had = (await store.getSave(claim.name))?.data;
    const prev = had?.cos;
    if (data.cos && prev && typeof prev === "object") {
      const owned = [...new Set([...(prev.owned || []), ...data.cos.owned])].slice(0, 200);
      const wk = mergeWeekly(checkWeekly(prev.wk), data.cos.wk);
      data.cos = { ...data.cos, owned, earned: capEarned({ ...(prev.earned || {}), ...data.cos.earned }),
        opened: Math.max(+prev.opened || 0, data.cos.opened) };
      if (wk) data.cos.wk = wk;
      else delete data.cos.wk;
    } else if (!data.cos && prev) {
      data.cos = prev;  // (an older game that doesn't send its Locker keeps the account's)
    }
    // (an older game that doesn't send Daily Endless's days keeps the account's; else the later run)
    const ed = laterRun(had?.edaily, data.edaily);
    if (ed) data.edaily = ed;
    const rec = { name: claim.name, data, at: Date.now() };
    await store.putSave(rec);
    return { ok: true, data, at: rec.at };
  }
  const rec = await store.getSave(claim.name);
  return { ok: true, data: rec ? rec.data : { saved: [], wings: {} }, at: rec ? rec.at : 0 };
}

// May this run post under its name? A "#" name (old tags): yes. Otherwise the name must be claimed
// and the run must carry one of its tokens.
export async function checkOwner(store, run) {
  if (run.name.includes("#")) return;
  const claim = await store.getClaim(run.name);
  if (!claim) throw new HttpError(403, "claim this name first");
  if (!run.token || !(claim.tokens || []).includes(sha256(run.token))) throw new HttpError(403, "not your name");
}

// (v2: test levels, res://tests/..., never count; the first v2 read rebuilds from the level boards)
export const totalsPath = (name) => `totals2/${key(name.toLowerCase())}.json`;
const OVERALL_CACHE = "overall/cache2.json";
const OVERALL_MS = 60_000;

export function levelPoints(level, ticks) {
  const par = PARS[level];
  if (!(par > 0)) return 500;
  return Math.round(Math.min(1500, (1000 * par * TICK_HZ) / ticks));
}

async function addPoints(store, name, level, ticks) {
  if (level.startsWith("res://tests/")) return; // (the API's own self-tests)
  const tot = (await store.getJSON(totalsPath(name))) || { name, points: 0, levels: {} };
  const k = key(level);
  const pts = levelPoints(level, ticks);
  const old = tot.levels[k] || 0;
  if (pts <= old) return;
  tot.levels[k] = pts;
  tot.points += pts - old;
  tot.name = name;
  tot.at = Date.now();
  await store.putJSON(totalsPath(name), tot);
}

async function overall(store, query) {
  let cache = await store.getJSON(OVERALL_CACHE);
  if (!cache || Date.now() - cache.at > OVERALL_MS) {
    let all = await store.listJSON("totals2/");
    if (!cache && all.length === 0) {
      // (the first time: every best already on a level board counts, from before this board)
      for (const b of await store.listJSON("boards/"))
        for (const e of b.entries || []) await addPoints(store, e.name, b.level, e.ticks);
      all = await store.listJSON("totals2/");
    }
    all.sort((a, b) => b.points - a.points || a.at - b.at);
    cache = { at: Date.now(), rows: all.map((t) => ({ name: t.name, points: t.points, levels: Object.keys(t.levels || {}).length })) };
    await store.putJSON(OVERALL_CACHE, cache);
  }
  const lim = limitParam(query.get("limit"));
  const out = { ok: true, total: cache.rows.length, top: cache.rows.slice(0, lim).map((r, i) => ({ rank: i + 1, ...r })) };
  const nm = (query.get("name") || "").trim().toLowerCase();
  if (nm) {
    const i = cache.rows.findIndex((r) => r.name.toLowerCase() === nm);
    if (i >= 0) out.you = { rank: i + 1, ...cache.rows[i] };
    if (query.get("mine") === "1") {
      // (the account page and the level counters, owner 2026-11-22: "the city counter doesn't reflect the
      // actual account value"): your best on every level you've a time on, from the level boards
      const mine = [];
      for (const b of await store.listJSON("boards/")) {
        if (!b || !b.level || String(b.level).startsWith("res://tests/")) continue;
        const es = (b.entries || []).slice().sort((x, y) => x.ticks - y.ticks);
        const j = es.findIndex((e) => String(e.name).toLowerCase() === nm);
        if (j >= 0) mine.push({ level: b.level, ticks: es[j].ticks, rank: j + 1, total: es.length });
      }
      out.mine = mine;
    }
  }
  return out;
}

export function rateLimited(ip, now = Date.now()) {
  const h = (hits.get(ip) || []).filter((t) => now - t < RATE.per_ms);
  if (h.length >= RATE.runs) {
    hits.set(ip, h);
    return true;
  }
  h.push(now);
  hits.set(ip, h);
  if (hits.size > 5000) hits.clear();
  return false;
}

// --- CORS: itch.io (the page and its html5 frame host), the LAN dev server, localhost ----------
const ORIGIN_RES = [
  /^https:\/\/([a-z0-9-]+\.)*itch\.io$/,
  /^https:\/\/([a-z0-9-]+\.)*itch\.zone$/,
  /^https:\/\/([a-z0-9-]+\.)*hwcdn\.net$/,
  /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/,
  /^https?:\/\/(10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|[a-z0-9-]+\.local)(:\d+)?$/,
];
export function corsHeaders(origin) {
  const h = {
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
  const extra = (process.env.LB_ORIGINS || "").split(",").map((s) => s.trim()).filter(Boolean);
  if (origin && (ORIGIN_RES.some((r) => r.test(origin)) || extra.includes(origin)))
    h["Access-Control-Allow-Origin"] = origin;
  return h;
}

// --- the endpoints, over a store {getBoard(level), putBoard(board), getGhost(level, name),
//     putGhost(level, name, text), delGhost(level, name)} -------------------------------------
export async function handle(store, method, path, query, body, ip) {
  if (method === "POST" && path === "/run") {
    const run = checkRun(body); // (a malformed run is refused before it counts or touches the store)
    if (rateLimited(ip)) throw new HttpError(429, "slow down");
    await checkOwner(store, run);
    const board = (await store.getBoard(run.level)) || emptyBoard(run.level);
    const r = applyRun(board, run);
    if (r.writeGhost) await store.putGhost(run.level, run.name, run.ghost);
    if (r.improved) await store.putBoard(board);
    for (const n of r.dropGhosts) await store.delGhost(run.level, n).catch(() => {});
    if (r.improved && r.me) await addPoints(store, run.name, run.level, r.me.ticks);
    // (today's daily city: onto that day's board too; lib/daily.js)
    const daily = typeof body.daily === "string" ? await (await import("./daily.js")).dailyRun(store, run, body.daily) : null;
    return {
      ok: true, rank: r.me ? r.me.rank : null, total: board.entries.length,
      best: r.me ? r.me.ticks : run.ticks, improved: r.improved, top: top(board, 10), daily,
    };
  }
  if (method === "POST" && path === "/claim") {
    if (rateLimited("claim:" + ip)) throw new HttpError(429, "slow down");
    return await claimName(store, body);
  }
  if (method === "GET" && path === "/overall") return await overall(store, query);
  if (path === "/match") return await (await import("./match.js")).handleMatch(store, method, query, body, rateLimited, ip);
  if (method === "GET" && path === "/rating") return await (await import("./match.js")).handleRating(store, query);
  if (method === "GET" && path === "/daily") return await (await import("./daily.js")).getDaily(store, query);
  if (path === "/endless") return await (await import("./endless.js")).handleEndless(store, method, query, body, rateLimited, ip);
  if (path === "/replay") return await (await import("./replays.js")).handleReplay(store, method, query, body, rateLimited);
  if (method === "POST" && path === "/save") {
    if (rateLimited("save:" + ip)) throw new HttpError(429, "slow down");
    return await saveData(store, body);
  }
  if (method === "GET" && path === "/board") {
    const level = checkLevel(query.get("level"));
    const board = (await store.getBoard(level)) || emptyBoard(level);
    const out = { level, total: board.entries.length, top: top(board, limitParam(query.get("limit"))) };
    const nm = query.get("name");
    if (nm) out.you = rankOf(board, nm.trim());
    return out;
  }
  if (method === "GET" && path === "/ghost") {
    const level = checkLevel(query.get("level"));
    const rank = limitParam(query.get("rank"), 1);
    const board = (await store.getBoard(level)) || emptyBoard(level);
    // the best-ranked kept ghost at or below the asked rank
    for (let i = rank - 1; i < Math.min(board.entries.length, GHOSTS); i++) {
      const e = board.entries[i];
      if (!e.g) continue;
      const ghost = await store.getGhost(level, e.name);
      if (ghost) return { level, rank: i + 1, name: e.name, ticks: e.ticks, ghost };
    }
    throw new HttpError(404, "no ghost");
  }
  if (method === "GET" && (path === "/" || path === "/health")) {
    // (?db=1: one small read, so the database counts as in use: a daily cron keeps the free Supabase
    // project from pausing after a quiet week; owner 2026-11-23)
    if (query.get("db") === "1") await store.getJSON("overall/players.json").catch(() => null);
    return { ok: true, service: "bezel-leaderboard" };
  }
  throw new HttpError(404, "not found");
}
