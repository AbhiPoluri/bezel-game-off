// Endless distance boards (owner 2026-11-24): "your distance is your score", Redline or bust, and
// Daily Endless ("one shared Endless seed a day, a distance board and streaks"). Distance boards
// sort the other way from the time boards (more is better), so they live here, apart.
//
//   GET  /endless?op=board&board=<b>&v=<n>[&name=..]          -> {ok, board, total, top: [...10], me}
//   GET  /endless?op=daily&v=<n>[&date=YYYY-MM-DD][&name=..]   -> {ok, date, today, seed, ends_at, total, top, me}
//   POST /endless {op: "run", board, name, token, dist, secs, seed, v, client_version}
//                                                             -> {ok, rank, total, best, improved, top, me}
// Boards: "endless" (any seed), "endless_redline" (Redline or bust), "daily:<date>" (that day's seed
// only, posted that day). v is the course generator's version (scripts/modes/endless_gen.gd
// VERSION): a change to the generator moves every course, so each version has its own boards.
//
// Checks: a claimed name's token (as /run); dist and secs in range; and a distance can't be
// impossible for its run time: no faster than MAX_MS on average (a runner holds about 15 m/s; the
// top gear tops out at 26), with a SLACK for the start roof. A board keeps MAX_ENTRIES names, each
// name's best.
import { createHash } from "node:crypto";
import { HttpError, checkName, checkOwner, key } from "./board.js";
import { today } from "./daily.js";

export const MAX_ENTRIES = 500;
export const MAX_DIST = 100000; // m
export const MAX_SECS = 4 * 3600; // s
export const MAX_MS = 21.0; // m/s, averaged over the run
export const SLACK = 60.0; // m
export const MAX_V = 99;
const TEST = process.env.MATCH_TEST === "1"; // (a local test server only: no rate limit, so the size cap can be filled)
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const BOARD_RE = /^(endless|endless_redline|daily:\d{4}-\d{2}-\d{2})$/;

export const boardFile = (b, v) => `endless/v${v}/${key(b)}.json`;

// The day's seed: the same hash the game uses (scripts/modes/endless_store.gd daily_seed).
export function seedFor(date) {
  const h = createHash("sha256").update("bezel-endless:" + date).digest();
  return (h.readUInt32BE(0) % 99999989) + 1;
}

function version(v) {
  const n = typeof v === "string" ? parseInt(v, 10) : v;
  if (!Number.isInteger(n) || n < 1 || n > MAX_V) throw new HttpError(400, "bad version");
  return n;
}

function boardName(b) {
  if (typeof b !== "string" || !BOARD_RE.test(b)) throw new HttpError(400, "bad board");
  return b;
}

// A distance and its time: in range, and not faster than anyone can run.
export function checkDistance(dist, secs) {
  if (typeof dist !== "number" || !Number.isFinite(dist) || dist < 0 || dist > MAX_DIST) throw new HttpError(400, "bad dist");
  if (typeof secs !== "number" || !Number.isFinite(secs) || secs <= 0 || secs > MAX_SECS) throw new HttpError(400, "bad secs");
  if (dist > secs * MAX_MS + SLACK) throw new HttpError(400, "too far for the time");
  return { dist: Math.round(dist * 10) / 10, secs: Math.round(secs * 100) / 100 };
}

async function load(store, b, v) {
  return (await store.getJSON(boardFile(b, v)).catch(() => null)) || { board: b, v, entries: [] };
}

// entries: [{name, dist, secs, at, cv}], the farthest first, then who got there first
function sortEntries(e) {
  e.sort((a, b) => b.dist - a.dist || a.at - b.at);
}

export function rankOf(board, name) {
  const i = board.entries.findIndex((e) => e.name === name);
  return i < 0 ? null : { rank: i + 1, dist: board.entries[i].dist, secs: board.entries[i].secs };
}

export function top(board, n = 10) {
  return board.entries.slice(0, n).map((e, i) => ({ rank: i + 1, name: e.name, dist: e.dist, secs: e.secs }));
}

// Apply a checked run (mutates): a name's best is kept; the board is cut to MAX_ENTRIES.
export function applyRun(board, run, now = Date.now()) {
  const cur = board.entries.find((e) => e.name === run.name);
  let improved = false;
  if (!cur) {
    board.entries.push({ name: run.name, dist: run.dist, secs: run.secs, at: now, cv: run.cv });
    improved = true;
  } else if (run.dist > cur.dist) {
    Object.assign(cur, { dist: run.dist, secs: run.secs, at: now, cv: run.cv });
    improved = true;
  }
  sortEntries(board.entries);
  board.entries.splice(MAX_ENTRIES);
  return { improved, me: rankOf(board, run.name) };
}

export async function handleEndless(store, method, query, body, rateLimited, ip) {
  if (method === "GET") {
    const op = query.get("op") || "board";
    const v = version(query.get("v") ?? "1");
    const name = (query.get("name") || "").trim();
    if (op === "board") {
      const b = boardName(query.get("board"));
      const board = await load(store, b, v);
      return { ok: true, board: b, v, total: board.entries.length, top: top(board, 10), me: name ? rankOf(board, name) : null };
    }
    if (op === "daily") {
      const t = today();
      const date = query.get("date") || t.date;
      if (!DATE_RE.test(date) || date > t.date) throw new HttpError(400, "bad date");
      const b = `daily:${date}`;
      const board = await load(store, b, v);
      return { ok: true, date, today: t.date, seed: seedFor(date), ends_at: date === t.date ? t.ends_at : null, v,
        total: board.entries.length, top: top(board, 10), me: name ? rankOf(board, name) : null };
    }
    throw new HttpError(400, "bad op");
  }
  if (method === "POST") {
    if (!body || typeof body !== "object" || body.op !== "run") throw new HttpError(400, "bad op");
    const b = boardName(body.board);
    const v = version(body.v);
    const run = { name: checkName(body.name), token: typeof body.token === "string" ? body.token.slice(0, 128) : "",
      cv: String(body.client_version ?? "").slice(0, 32), ...checkDistance(body.dist, body.secs) };
    if (b.startsWith("daily:")) {
      // only today's, on today's seed
      const date = b.slice(6);
      if (date !== today().date) throw new HttpError(400, "not today");
      if (body.seed !== seedFor(date)) throw new HttpError(400, "not the day's seed");
    } else if (!Number.isInteger(body.seed) || body.seed < 1 || body.seed > 2 ** 31) {
      throw new HttpError(400, "bad seed");
    }
    if (!TEST && rateLimited("endless:" + ip)) throw new HttpError(429, "slow down");
    await checkOwner(store, run);
    const board = await load(store, b, v);
    const r = applyRun(board, run);
    if (r.improved) await store.putJSON(boardFile(b, v), board);
    return { ok: true, board: b, v, rank: r.me ? r.me.rank : null, total: board.entries.length,
      best: r.me ? r.me.dist : run.dist, improved: r.improved, top: top(board, 10), me: r.me };
  }
  throw new HttpError(405, "method");
}
