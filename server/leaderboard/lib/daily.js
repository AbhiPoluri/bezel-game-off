// The daily city (owner 2026-11-23, "1 2 7 is good"): one city a day for everyone, picked from the
// 1v1 pool (cities with a bot-checked route), changing at midnight Pacific (the jam's time zone).
// Its own board per day: a run on today's city sent with {daily: "<date>"} also goes there.
//   GET /daily[?date=YYYY-MM-DD][&name=..] -> {ok, date, level, ends_at, total, top: [...10], me: {rank, ticks}|null}
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { applyRun, emptyBoard, rankOf, top, HttpError } from "./board.js";

let POOL = [];
let PARKED = new Set();  // (cities whose route the bot can't finish: never the daily, 2026-11-29)
try {
  const mp = JSON.parse(readFileSync(new URL("./match_pool.json", import.meta.url), "utf8"));
  POOL = mp.unranked || [];
  PARKED = new Set(mp.parked || []);
} catch {}
if (process.env.DAILY_POOL) POOL = process.env.DAILY_POOL.split(",");

const TZ = "America/Los_Angeles";
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
export const dailyKey = (date) => `daily:${date}`;

// Today's date in Pacific time, and how long till it changes.
export function today(now = Date.now()) {
  const f = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
  const p = Object.fromEntries(f.formatToParts(new Date(now)).map((x) => [x.type, x.value]));
  const into = ((+p.hour * 60 + +p.minute) * 60 + +p.second) * 1000 + (now % 1000);
  return { date: `${p.year}-${p.month}-${p.day}`, ends_at: now - into + 24 * 60 * 60_000 };
}

export function cityFor(date) {
  const pool = [...POOL].sort();
  if (!pool.length) return null;
  // (the whole pool stays the index, so every other day keeps its city; a day that lands on a parked
  // one hashes again)
  for (let i = 0; i < 64; i++) {
    const h = createHash("sha256").update("bezel-daily:" + date + (i ? ":" + i : "")).digest();
    const c = pool[h.readUInt32BE(0) % pool.length];
    if (!PARKED.has(c)) return c;
  }
  return pool.find((c) => !PARKED.has(c)) || null;
}

// A run on the daily city: onto that day's board too (no ghost kept there). Returns {rank, total} or null.
export async function dailyRun(store, run, date) {
  const t = today();
  if (date !== t.date || run.level !== cityFor(date)) return null;
  const board = (await store.getBoard(dailyKey(date))) || emptyBoard(dailyKey(date));
  const r = applyRun(board, { ...run, level: dailyKey(date), ghost: "" });
  if (r.improved) await store.putBoard(board);
  return r.me ? { rank: r.me.rank, total: board.entries.length, best: r.me.ticks } : null;
}

export async function getDaily(store, query) {
  const t = today();
  const date = query.get("date") || t.date;
  if (!DATE_RE.test(date) || date > t.date) throw new HttpError(400, "bad date");
  const level = cityFor(date);
  if (!level) throw new HttpError(503, "no cities");
  const board = (await store.getBoard(dailyKey(date))) || emptyBoard(dailyKey(date));
  const name = query.get("name") || "";
  return { ok: true, date, today: t.date, level, ends_at: date === t.date ? t.ends_at : null, total: board.entries.length,
    top: top(board, 10), me: name ? rankOf(board, name) : null };
}
