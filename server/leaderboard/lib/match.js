// 1v1 races (owner 2026-11-22: "1v1 racing: unranked through a random city, best of 3 maps, and
// ranked also best of 3"; races run on each player's own machine and the times are compared after;
// a round counts your best time within its limit, with both players on). One endpoint, /match:
//
//   POST /match {op:"new",   name, token, ranked, public}       -> {ok, match}   (a room code: match.id)
//   POST /match {op:"join",  name, token[, id][, ranked]}       -> {ok, match}   (no id: the oldest open)
//   POST /match {op:"ready", name, token, id, round}            -> {ok, match}   (both ready: the round's on)
//   POST /match {op:"run",   name, token, id, round, ticks, ghost} -> {ok, best, match}
//   POST /match {op:"here",  name, token, id}                  -> {ok}          (this game's still on: every
//        5 s; op "gone" as it quits or closes. A player silent LEAVE_MS mid-match forfeits)
//   POST /match {op:"ended", name, token, id, round}            -> {ok, match}   (the clock's out and
//        this game's last time is in: once both have said so the round's done, no waiting out the grace)
//   GET  /match?id=…&name=…                                     -> {ok, match}   (the state, as name sees it)
//   GET  /match?op=ghost&id=…&round=…&name=…                    -> {ok, ghost}   (after the round only)
//   POST /match {op:"keep",  name, token, id}                  -> {ok, match}   (waiting in Find a match:
//        every few seconds. Keeps your open match alive, and joins an older open one if there's one:
//        two players searching at the same moment each open one, and this pairs them)
//   POST /match {op:"cancel", name, token, id}                 -> {ok}          (stop waiting: nobody
//        can join it after)
//   POST /match {op:"mine",  name, token}                       -> {ok, match|null} (the one you're in, to rejoin)
//   POST /match {op:"abandon", name, token, id}                 -> {ok, match}   (you leave: the other wins)
// (owner 2026-11-22: rejoin a match after the game closes, or abandon it, before anything else.)
// A player who doesn't come back holds nothing up: READY_WAIT after one player's ready, the round
// starts without the other (who then has no time, and loses it).
//   POST /match {op:"rematch", name, token, id}                -> {ok, match}   (after a match: the
//        first asks and waits in a new private match; the other's rematch joins it)
//   GET  /match?op=record&name=…                                -> {ok, record}  (wins and losses per
//        bucket: unranked (Find a match), friends (a code), ranked; and the last few matches)
//   GET  /match?op=history&name=…[&offset=…]                  -> {ok, matches, total} (newest first,
//        20 a page: each with its bucket, opponent, score and every round's city and both times)
//   GET  /match?op=board[&name=…]                              -> {ok, top, total, you?} (the 1v1 board:
//        every Find a match game; most wins, then win rate; refreshed every 30 s)
//   GET  /rating?name=…                                         -> {ok, rating, played}
//
// Every write goes to its own file, so two players never overwrite each other: the match itself
// (written once, at "new"), p2 (created only if it doesn't exist: the join), each player's ready
// and best per round, and the rating update (created once per match). A round starts LOAD_MS after
// both are ready and lasts ROUND_MS (a short grace after for the last finish's upload). No peeking:
// the other player's time and ghost show only once the round's over. First to 2 rounds wins.
import { readFileSync } from "node:fs";
import { randomInt } from "node:crypto";
import { counts, matched, seen } from "./online.js";
import { HttpError, checkName, checkToken, checkLevel, key } from "./board.js";

// (MATCH_TEST=1, a local test server only: seconds-long rounds and no time checks)
const TEST = process.env.MATCH_TEST === "1";
export const ROUND_MS = +(process.env.MATCH_ROUND_MS || 0) || (TEST ? 4_000 : 180_000); // a round: 3 minutes to set your best
export const LOAD_MS = TEST ? 1_000 : 8_000; // from both ready to the start: the city loads, the countdown runs
export const GRACE_MS = +(process.env.MATCH_GRACE_MS || 0) || (TEST ? 1_000 : 10_000); // a finish just before the end still gets in (when a game doesn't say it's done)
export const ROUNDS = 3;
export const READY_WAIT_MS = TEST ? 2_000 : 60_000;
const OPEN_MS = 10 * 60_000; // an open match nobody joins goes stale
const ALIVE_MS = TEST ? 3_000 : 20_000; // an open match whose host hasn't kept it alive this long is gone (game closed)
const CODE = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
const MIN_TICKS = 3 * 120;
const B64_RE = /^[A-Za-z0-9+/]*={0,2}$/;

let POOL = { unranked: [], ranked: [] };
try {
  POOL = JSON.parse(readFileSync(new URL("./match_pool.json", import.meta.url), "utf8"));
  // (parked cities: the bot can't finish their route; never in a match, 2026-11-29)
  const parked = new Set(POOL.parked || []);
  POOL.unranked = (POOL.unranked || []).filter((p) => !parked.has(p));
  POOL.ranked = (POOL.ranked || []).filter((p) => !parked.has(p));
} catch {}
if (TEST && process.env.MATCH_POOL) POOL = { unranked: process.env.MATCH_POOL.split(","), ranked: process.env.MATCH_POOL.split(",") };

const mPath = (id) => `matches/${id}/match.json`;
const p2Path = (id) => `matches/${id}/p2.json`;
const endedPath = (id, r, n) => `matches/${id}/ended_${r}_${key(n.toLowerCase())}.json`;  // (its last time's in)
const lobbyReadyPath = (id) => `matches/${id}/lobby_ready.json`; // (the friend's Ready, in the lobby)
const readyPath = (id, r, n) => `matches/${id}/ready_${r}_${key(n.toLowerCase())}.json`;
const bestPath = (id, r, n) => `matches/${id}/best_${r}_${key(n.toLowerCase())}.json`;
// A finished match's files (its rounds, times and replays) go this long after; your record and
// history of it stay (owner 2026-11-23: "clear out old match files after about 30 days").
export const KEEP_MS = (+(process.env.MATCH_KEEP_DAYS || 0) || 30) * 24 * 60 * 60_000;
const ghostPathM = (id, r, n) => `matches/${id}/ghost_${r}_${key(n.toLowerCase())}.txt`;
const forfeitPath = (id) => `matches/${id}/forfeit.json`;
const ratedPath = (id) => `matches/${id}/rated.json`;
const rematchPath = (id) => `matches/${id}/rematch.json`;
const herePath = (id, n) => `matches/${id}/here_${key(n.toLowerCase())}.json`;  // (a player's game is still on: every few s)
export const AWAY_MS = TEST ? 2_500 : 20_000; // no word from a player's game this long: shown as away
export const LEAVE_MS = +(process.env.MATCH_LEAVE_MS || 0) || (TEST ? 5_000 : 45_000); // ...this long mid-match: they forfeit
const recordedPath = (id) => `matches/${id}/recorded.json`;
const recordPath = (n, id) => `records/${key(n.toLowerCase())}/${id}.json`;
export const kindOf = (m) => (m.ranked ? "ranked" : m.public ? "unranked" : "friends");
const ratingPath = (n) => `ratings/${key(n.toLowerCase())}.json`;
const minePath = (n) => `players/${key(n.toLowerCase())}.json`;  // (the match you're in: rejoin after a crash)
const MINE_MS = 2 * 60 * 60_000;
const openPath = (ranked, id) => `open/${ranked ? "ranked" : "unranked"}/${id}.json`;

function checkId(id) {
  if (typeof id !== "string" || !/^[A-Z2-9]{5}$/.test(id.toUpperCase())) throw new HttpError(400, "bad match code");
  return id.toUpperCase();
}

// A friend's match can set its own format (owner 2026-11-23: "should be able to choose style and
// format in custom games for 1v1"): how many rounds (first to most of them wins), how long each is,
// and a city style (data/city_tags.json, copied here by tools/city_tags.py). Public and ranked
// matches stay best of 3, 3 minutes, any city.
export const FORMAT_ROUNDS = [1, 3, 5];
export const FORMAT_MINUTES = [1, 2, 3, 5, 10];
export const FORMAT_LEGS = [3, 5]; // back to back: cities in the one race
export const FORMAT_SHIFTS = [0, 6, 10, 15]; // limited shifts: 0 off
let TAGS = {};
try {
  TAGS = JSON.parse(readFileSync(new URL("./city_tags.json", import.meta.url), "utf8")).tags || {};
} catch { TAGS = {}; }
export const STYLES = ["Vertical", "Long jumps", "Climbing", "Wall-runs", "Slides", "Shifting", "Fast", "Quick", "Long"];
const cityNo = (p) => (String(p).match(/city_(\d+)/) || [])[1] || "";

// The format a "new" asks for, checked: {mode, n, legs, round_ms, style, shifts} (null: the standard
// one). Back to back (mode "b2b"; owner 2026-11-23 "add back to back and stuff to 1v1 friends"): one
// round, a race through `legs` cities on one clock; your best whole set counts. Limited shifts: both
// get that many shifts a run.
// Custom amounts too (owner 2026-11-23: "let people choose custom amounts too for rounds and time
// and stuff"): any whole number in these ranges. Picked cities: one per round (per city of a back-to-
// back set), "" for random; only cities from the pool.
export const RANGE = { rounds: [1, 9], minutes: [1, 30], legs: [2, 10], shifts: [0, 50] };
const inRange = (v, k, dflt) => (Number.isInteger(+v) && +v >= RANGE[k][0] && +v <= RANGE[k][1] ? +v : dflt);
export function format(body, pool = POOL.unranked) {
  const b2b = body.mode === "b2b";
  const n = b2b ? 1 : inRange(body.rounds, "rounds", ROUNDS);
  const legs = b2b ? inRange(body.legs, "legs", 3) : 1;
  const mins = inRange(body.minutes, "minutes", b2b ? 10 : ROUND_MS / 60_000);
  const style = STYLES.includes(body.style) ? body.style : "";
  const shifts = inRange(body.shifts, "shifts", 0);
  const slots = b2b ? legs : n;
  const picks = Array.isArray(body.picks) ? body.picks.slice(0, slots).map((p) => (typeof p === "string" && pool.includes(p) ? p : "")) : [];
  if (!b2b && n === ROUNDS && mins * 60_000 === ROUND_MS && !style && !shifts && !picks.some((p) => p) && !body.lobby) return null;
  return { mode: b2b ? "b2b" : "rounds", n, legs, round_ms: TEST && body.minutes == null ? ROUND_MS : mins * 60_000, style, shifts, picks };
}

function pick3(list, n = ROUNDS, style = "", picks = []) {
  const out = [];
  const fixed = picks.filter((p) => p);
  let pool = list.filter((p) => !fixed.includes(p));
  if (style) {
    const styled = pool.filter((p) => (TAGS[cityNo(p)] || []).includes(style));
    if (styled.length >= n) pool = styled; // (too few of that style: any city)
  }
  for (let i = 0; i < n; i++) {
    if (picks[i]) out.push(picks[i]);
    else if (pool.length) out.push(pool.splice(randomInt(pool.length), 1)[0]);
  }
  return out;
}

const roundsOf = (m) => (m.fmt && m.fmt.n) || ROUNDS;
const citiesOf = (m) => (m.fmt && m.fmt.mode === "b2b" ? m.fmt.legs : roundsOf(m)); // (cities to pick)
const roundMsOf = (m) => (m.fmt && m.fmt.round_ms) || ROUND_MS;

// The match as `who` sees it: rounds with their times (yours always; theirs once the round's over),
// the score, the winner.
async function view(store, id, who, now = Date.now()) {
  // (one query for the whole match where the store can: a poll every couple of seconds per player)
  const full = store; // (ratings live outside the match's files)
  if (store.listRaw) {
    const files = await store.listRaw(`matches/${id}/`, "/ghost_"); // (not the replays: they're asked for on their own)
    const get = async (p) => (files[p] != null ? JSON.parse(files[p]) : null);
    store = { ...store, getJSON: get };
  }
  const m = await store.getJSON(mPath(id));
  if (!m) throw new HttpError(404, "no such match");
  const p2raw = await store.getJSON(p2Path(id));
  const cancelled = !!(p2raw && p2raw.cancelled);
  const p2 = cancelled ? null : p2raw;
  const players = [m.host, p2 ? p2.name : null];
  const rounds = [];
  const wins = [0, 0];
  let next = 0;
  const N = roundsOf(m);
  const need = Math.floor(N / 2) + 1; // (first to most of the rounds)
  for (let r = 0; r < N; r++) {
    const rd = { city: m.cities[r], cities: m.fmt && m.fmt.mode === "b2b" ? m.cities : undefined, state: "waiting", start_at: null, end_at: null, ready: [false, false], best: [null, null],
      finished: [false, false] };
    if (p2) {
      const rs = await Promise.all(players.map((n) => store.getJSON(readyPath(id, r, n))));
      rd.ready = rs.map((x) => !!x);
      const one = rs[0] || rs[1];
      if (one && !(rs[0] && rs[1])) rd.wait_until = one.at + READY_WAIT_MS; // (starts without the other then)
      if ((rs[0] && rs[1]) || (one && now - one.at > READY_WAIT_MS)) {
        rd.start_at = rs[0] && rs[1] ? Math.max(rs[0].at, rs[1].at) + LOAD_MS : one.at + READY_WAIT_MS;
        rd.end_at = rd.start_at + roundMsOf(m);
        // done once the clock's out and every game that raced says its last time is in (op ended);
        // the grace is only for a game that never says (closed, offline)
        let all_in = false;
        if (now >= rd.end_at) {
          const es = await Promise.all(players.map((n) => store.getJSON(endedPath(id, r, n))));
          all_in = rs.every((x, i) => !x || es[i]);
        }
        rd.state = now < rd.start_at ? "starting" : now < rd.end_at || (!all_in && now < rd.end_at + GRACE_MS) ? "running" : "done";
      }
      const bs = await Promise.all(players.map((n) => store.getJSON(bestPath(id, r, n))));
      rd.finished = bs.map((b) => !!b); // (that they've a time: never what it is till the round's over)
      for (let i = 0; i < 2; i++) {
        const mine = who && players[i] && players[i].toLowerCase() === who.toLowerCase();
        if (bs[i] && (rd.state === "done" || mine)) rd.best[i] = bs[i].ticks;
      }
      if (rd.state === "done") {
        const [a, b] = [bs[0] ? bs[0].ticks : Infinity, bs[1] ? bs[1].ticks : Infinity];
        rd.winner = a < b ? 0 : b < a ? 1 : -1; // (neither finished, or a dead heat: no point)
        if (rd.winner >= 0) wins[rd.winner]++;
      }
    }
    rounds.push(rd);
    if (rd.state === "done") next = r + 1;
    if (rd.state !== "done") break; // (later rounds wait for this one)
  }
  // who's still there: each game says so every few s (op here), and "gone" as it quits or closes
  const here = await Promise.all(players.map((n) => (n ? store.getJSON(herePath(id, n)) : null)));
  const age = here.map((h) => (h ? (h.gone ? Infinity : now - h.at) : null));
  const away = age.map((a) => a != null && a > AWAY_MS);
  let ff = p2 ? await store.getJSON(forfeitPath(id)) : null;
  let over = wins[0] >= need || wins[1] >= need || next >= N;
  const waiting = m.lobby && !m.started; // (still in the lobby: nothing's running, nobody forfeits)
  if (p2 && !over && !ff && !waiting) {
    // one game's been silent LEAVE_MS (or said it's gone) while the other's still on: it forfeits
    for (let i = 0; i < 2; i++) {
      if (age[i] != null && age[i] > LEAVE_MS && age[1 - i] != null && age[1 - i] < AWAY_MS) {
        await full.createJSON(forfeitPath(id), { name: players[i], at: now, auto: true });
        ff = (await full.getJSON(forfeitPath(id))) || { name: players[i] };
        break;
      }
    }
  }
  let winner = over ? (wins[0] > wins[1] ? 0 : wins[1] > wins[0] ? 1 : -1) : null;
  if (ff && !over) {
    over = true;
    winner = players[0] && players[0].toLowerCase() === ff.name.toLowerCase() ? 1 : 0;
  }
  const rm = over ? await store.getJSON(rematchPath(id)) : null;
  const out = { id, ranked: m.ranked, kind: kindOf(m), rematch_of: m.rematch_of || null, rematch: rm ? { id: rm.id, by: rm.by } : null, players, rounds, score: wins, round: Math.min(next, N - 1), over, winner,
    lobby: !!m.lobby, started: !m.lobby || !!m.started, closed: !!m.closed, picks: (m.fmt && m.fmt.picks) || [], minutes: Math.round(roundMsOf(m) / 60_000),
    guest_ready: p2 ? !!(await store.getJSON(lobbyReadyPath(id))) : false,
    rounds_n: N, need, style: (m.fmt && m.fmt.style) || "", mode: (m.fmt && m.fmt.mode) || "rounds",
    legs: (m.fmt && m.fmt.legs) || 1, shifts: (m.fmt && m.fmt.shifts) || 0,
    abandoned: ff ? ff.name : null, away,
    now, round_ms: roundMsOf(m), load_ms: LOAD_MS, open: !p2 && !cancelled && now - m.at < OPEN_MS, cancelled };
  if (!p2 && m.rematch_of && m.opp) {
    // a rematch waiting for its opponent: are they still on the last match's screen?
    const h = await full.getJSON(herePath(m.rematch_of, m.opp));
    out.opp_left = !!h && (h.gone || now - h.at > AWAY_MS);
  }
  if (over && m.ranked && p2) out.ratings = await rate(full, id, players, winner);
  if (over && p2 && !(await store.getJSON(recordedPath(id)))) await record(full, m, out);
  return out;
}

// Elo (K 32, from 1000), applied once a match: whoever reads the finished match first creates its
// rated marker and updates both players.
async function rate(store, id, players, winner) {
  const rs = await Promise.all(players.map(async (n) => (await store.getJSON(ratingPath(n))) || { name: n, rating: 1000, played: 0 }));
  if (await store.createJSON(ratedPath(id), { at: Date.now(), winner })) {
    const ea = 1 / (1 + 10 ** ((rs[1].rating - rs[0].rating) / 400));
    const sa = winner === 0 ? 1 : winner === 1 ? 0 : 0.5;
    const d = Math.round(32 * (sa - ea));
    rs[0].rating += d;
    rs[1].rating -= d;
    rs[0].played++;
    rs[1].played++;
    await Promise.all(rs.map((r) => store.putJSON(ratingPath(r.name), r)));
  }
  return rs.map((r) => r.rating);
}

// Each player's line for a finished match, written once (whoever reads it over first).
async function record(store, m, v) {
  if (!(await store.createJSON(recordedPath(m.id), { at: Date.now() }))) return;
  await Promise.all(v.players.map((n, i) => store.putJSON(recordPath(n, m.id), {
    id: m.id, me: n, kind: kindOf(m), opp: v.players[1 - i], won: v.winner === i ? 1 : v.winner === 1 - i ? 0 : -1,
    score: [v.score[i], v.score[1 - i]], left: v.abandoned ? (v.abandoned.toLowerCase() === n.toLowerCase() ? "you" : "them") : null,
    rounds: v.rounds.map((rd) => ({ city: rd.city, mine: rd.best[i], theirs: rd.best[1 - i] })), at: Date.now(),
  })));
  await Promise.all(v.players.map((n) => putTotals(store, n)));
}

// ---- the 1v1 board (owner 2026-11-22: "ranked isn't out yet, you can make an unranked one"): every
// Find a match game, each player's wins and losses (owner 2026-11-22: not games with friends, which
// a second account could farm) -------------------------------------------------------------------
const TOTALS_V = 2;  // (2: Find a match only; older totals are rebuilt from the records)
const totalsPath = (n) => `vstotals/${key(n.toLowerCase())}.json`;
const BOARD_CACHE = "vstotals_cache/board.json";
const BOARD_TTL_MS = TEST ? 0 : 30_000;

function unrankedTotals(name, rows) {
  const t = { name, v: TOTALS_V, wins: 0, losses: 0, draws: 0, rounds_won: 0, rounds_lost: 0, played: 0, at: 0 };
  for (const r of rows) {
    if (!r || r.kind !== "unranked") continue;
    t.played++;
    if (r.won === 1) t.wins++;
    else if (r.won === 0) t.losses++;
    else t.draws++;
    t.rounds_won += r.score[0];
    t.rounds_lost += r.score[1];
    t.at = Math.max(t.at, r.at || 0);
  }
  return t;
}

async function putTotals(store, name) {
  const rows = await store.listJSON(`records/${key(name.toLowerCase())}/`);
  await store.putJSON(totalsPath(name), unrankedTotals(name, rows));
}

// The first time: totals for everyone who's played, from their records (a record before names were
// kept in it is matched to its owner through its match: the player who isn't the opponent).
async function backfillTotals(store) {
  if (!store.listRaw) return;
  const raw = await store.listRaw("records/");
  const byDir = {};
  for (const [p, b] of Object.entries(raw)) {
    const dir = p.split("/")[1];
    (byDir[dir] ||= []).push(JSON.parse(b));
  }
  for (const rows of Object.values(byDir)) {
    let name = rows.find((r) => r.me)?.me;
    for (const r of rows) {
      if (name) break;
      const m = await store.getJSON(mPath(r.id));
      const p2 = await store.getJSON(p2Path(r.id));
      if (!m || !p2 || !p2.name) continue;
      name = m.host.toLowerCase() === String(r.opp).toLowerCase() ? p2.name : m.host;
    }
    if (name) await store.putJSON(totalsPath(name), unrankedTotals(name, rows));
  }
}

export async function getBoard(store, who) {
  let c = await store.getJSON(BOARD_CACHE);
  if (!c || Date.now() - c.at > BOARD_TTL_MS) {
    let all = await store.listJSON("vstotals/");
    if (all.length === 0 || all.some((t) => t && t.v !== TOTALS_V)) {
      await backfillTotals(store);
      all = await store.listJSON("vstotals/");
    }
    const rows = all.filter((t) => t && t.name && t.played > 0).map((t) => ({
      name: t.name, wins: t.wins, losses: t.losses, draws: t.draws, played: t.played,
      rate: t.played ? t.wins / t.played : 0, rounds: t.rounds_won + t.rounds_lost ? t.rounds_won / (t.rounds_won + t.rounds_lost) : 0,
    }));
    // most wins, then the better win rate, then the better round rate
    rows.sort((a, b) => b.wins - a.wins || b.rate - a.rate || b.rounds - a.rounds || a.name.localeCompare(b.name));
    rows.forEach((r, i) => (r.rank = i + 1));
    c = { at: Date.now(), rows };
    await store.putJSON(BOARD_CACHE, c);
  }
  const out = { ok: true, total: c.rows.length, top: c.rows.slice(0, 20) };
  if (who) {
    const you = c.rows.find((r) => r.name.toLowerCase() === who.toLowerCase());
    if (you) out.you = you;
  }
  return out;
}

export async function getRecord(store, name) {
  const rows = (await store.listJSON(`records/${key(name.toLowerCase())}/`)).filter((r) => r && r.kind);
  const out = {};
  for (const k of ["unranked", "friends", "ranked"]) out[k] = { wins: 0, losses: 0, draws: 0, rounds_won: 0, rounds_lost: 0 };
  for (const r of rows) {
    const b = out[r.kind];
    if (!b) continue;
    if (r.won === 1) b.wins++;
    else if (r.won === 0) b.losses++;
    else b.draws++;
    b.rounds_won += r.score[0];
    b.rounds_lost += r.score[1];
  }
  rows.sort((a, b) => b.at - a.at);
  out.recent = rows.slice(0, 5).map((r) => ({ opp: r.opp, kind: r.kind, won: r.won, score: r.score, at: r.at }));
  return out;
}

export async function handleMatch(store, method, query, body, rateLimited, ip) {
  if (method === "GET") {
    if (query.get("op") === "history") {
      const rows = (await store.listJSON(`records/${key(checkName(query.get("name")).toLowerCase())}/`)).filter((r) => r && r.kind);
      rows.sort((a, b) => b.at - a.at);
      const off = Math.max(0, parseInt(query.get("offset") || "0", 10) || 0);
      return { ok: true, total: rows.length, matches: rows.slice(off, off + 20) };
    }
    if (query.get("op") === "board") return await getBoard(store, query.get("name") || "");
    if (query.get("op") === "online") return await counts(store);
    if (query.get("op") === "record") return { ok: true, record: await getRecord(store, checkName(query.get("name"))) };
    const id = checkId(query.get("id"));
    const who = query.get("name") || "";
    if (query.get("op") === "ghost") {
      const r = parseInt(query.get("round") || "", 10);
      const v = await view(store, id, who).catch((e) => {
        throw e instanceof HttpError && e.status === 404 ? new HttpError(410, "replays are kept for 30 days") : e;
      });
      if (!(r >= 0 && r < (v.rounds_n || ROUNDS)) || !v.rounds[r] || v.rounds[r].state !== "done") throw new HttpError(403, "not yet");
      const n = checkName(query.get("name"));
      const g = await store.getText(ghostPathM(id, r, n));
      if (!g) throw new HttpError(404, "no ghost");
      return { ok: true, ghost: g };
    }
    return { ok: true, match: await view(store, id, who) };
  }
  if (!body || typeof body !== "object") throw new HttpError(400, "not a JSON object");
  const name = checkName(body.name);
  // (per account, not per address: two friends on one home network share an address)
  if (!["mine", "abandon", "rematch", "keep", "cancel", "ended", "here", "gone", "coop_state", "coop_sig", "coop_leave", "coop_lock", "coop_kick", "coop_setup", "coop_start", "set", "lobby_ready", "start", "lobby_leave"].includes(body.op) && !TEST && rateLimited("match:" + name.toLowerCase())) throw new HttpError(429, "slow down");
  if (name.includes("#")) throw new HttpError(403, "claim this name first");
  await checkToken(store, name, body.token);
  const op = body.op;
  if (typeof op === "string" && op.startsWith("coop_")) return await (await import("./coop.js")).handleCoop(store, op, name, body);
  if (op === "new") {
    const ranked = !!body.ranked;
    const pool = ranked ? POOL.ranked : POOL.unranked;
    const fmt = !ranked && !body.public ? format({ ...body, lobby: true }, pool) : null; // (a friend's match only: a lobby)
    if (pool.length < (fmt ? (fmt.mode === "b2b" ? fmt.legs : fmt.n) : ROUNDS)) throw new HttpError(503, "no cities");
    if (body.public) {
      // one open match a player (owner 2026-11-24: "we both queued he loaded in and I didn't"): a
      // second search (a double press) opened a second match, the game followed that one, and the
      // friend who joined the first was left alone. Your open one comes back instead.
      const mine = await store.getJSON(minePath(name));
      if (mine && mine.id) {
        const m0 = await store.getJSON(mPath(mine.id));
        const v0 = m0 && m0.public && m0.host.toLowerCase() === name.toLowerCase() && !!m0.ranked === ranked
          && Date.now() - m0.at < OPEN_MS ? await view(store, mine.id, name) : null;
        if (v0 && !v0.cancelled && !v0.players[1]) {
          await store.putJSON(openPath(ranked, mine.id), { id: mine.id, at: m0.at, alive: Date.now() });
          return { ok: true, match: v0 };
        }
      }
    }
    for (let tries = 0; tries < 8; tries++) {
      let id = "";
      for (let i = 0; i < 5; i++) id += CODE[randomInt(CODE.length)];
      const m = { id, host: name, ranked, public: !!body.public, cities: pick3(pool, fmt ? (fmt.mode === "b2b" ? fmt.legs : fmt.n) : ROUNDS, fmt ? fmt.style : "", fmt ? fmt.picks : []), at: Date.now() };
      if (fmt) {
        m.fmt = fmt;
        // (a friend's match waits in its lobby: the host can change it till they press Start)
        m.lobby = true;
        m.started = false;
      }
      if (await store.createJSON(mPath(id), m)) {
        // (now and then, as matches start: the ones past KEEP_MS go, in one request)
        if (store.dropOlder && Math.random() < (TEST ? 1 : 0.05)) await store.dropOlder("matches/", KEEP_MS).catch(() => {});
        await store.putJSON(minePath(name), { id, at: m.at });
        if (m.public) await store.putJSON(openPath(ranked, id), { id, at: m.at });
        return { ok: true, match: await view(store, id, name) };
      }
    }
    throw new HttpError(503, "try again");
  }
  if (op === "set" || op === "start" || op === "lobby_ready" || op === "lobby_leave") {
    // the lobby (owner 2026-11-23: "let players adjust settings after making the lobby ... have a
    // start button, let them choose maps"): the host changes it, the friend says Ready, the host starts
    const id = checkId(body.id);
    const m = await store.getJSON(mPath(id));
    if (!m) throw new HttpError(404, "no such match");
    if (!m.lobby || m.started) throw new HttpError(409, "already started");
    const host = m.host.toLowerCase() === name.toLowerCase();
    const p2 = await store.getJSON(p2Path(id));
    const guest = p2 && !p2.cancelled && p2.name.toLowerCase() === name.toLowerCase();
    if (op === "set" || op === "start") {
      if (!host) throw new HttpError(403, "only the host changes the match");
      if (op === "set") {
        const fmt = format({ ...body, lobby: true }, POOL.unranked);
        m.fmt = fmt;
        m.cities = pick3(POOL.unranked, fmt.mode === "b2b" ? fmt.legs : fmt.n, fmt.style, fmt.picks);
        m.at = Date.now(); // (still open to join while it's being set up)
        await store.del(lobbyReadyPath(id)).catch(() => {}); // (the match changed: the friend says Ready again)
      } else {
        if (!p2 || p2.cancelled) throw new HttpError(409, "nobody's joined yet");
        if (!(await store.getJSON(lobbyReadyPath(id)))) throw new HttpError(409, "your friend isn't ready");
        m.started = true;
        m.started_at = Date.now();
      }
      await store.putJSON(mPath(id), m);
    } else if (op === "lobby_ready") {
      if (!guest) throw new HttpError(403, "not in this match");
      if (body.ready) await store.putJSON(lobbyReadyPath(id), { at: Date.now() });
      else await store.del(lobbyReadyPath(id)).catch(() => {});
    } else {
      if (!guest) throw new HttpError(403, "not in this match");
      await store.del(p2Path(id)).catch(() => {}); // (the seat's free again)
      await store.del(lobbyReadyPath(id)).catch(() => {});
      await store.del(minePath(name)).catch(() => {});
      return { ok: true, match: null };
    }
    return { ok: true, match: await view(store, id, name) };
  }
  if (op === "join") {
    const tryJoin = async (id) => {
      const m = await store.getJSON(mPath(id));
      if (!m || m.host.toLowerCase() === name.toLowerCase() || m.closed) return null;
      if (m.opp && m.opp.toLowerCase() !== name.toLowerCase()) return null; // (a rematch: theirs only)
      if (Date.now() - m.at > OPEN_MS) return null;
      if (!(await store.createJSON(p2Path(id), { name, at: Date.now() }))) return null; // (someone else got it)
      await matched(store);
      await store.del(openPath(m.ranked, id)).catch(() => {});
      await store.putJSON(minePath(name), { id, at: Date.now() });
      return id;
    };
    let got = null;
    if (body.id) {
      got = await tryJoin(checkId(body.id));
      if (!got) throw new HttpError(409, "that match is full, old or yours");
    } else {
      const ranked = !!body.ranked;
      const open = (await store.listJSON(`open/${ranked ? "ranked" : "unranked"}/`)).sort((a, b) => a.at - b.at);
      for (const o of open) {
        if (Date.now() - (o.alive || o.at) > ALIVE_MS || Date.now() - o.at > OPEN_MS) {
          await store.del(openPath(ranked, o.id)).catch(() => {});
          continue;
        }
        if ((got = await tryJoin(o.id))) break;
      }
      if (!got) return { ok: true, match: null }; // nobody waiting: make one (op new, public)
    }
    return { ok: true, match: await view(store, got, name) };
  }
  if (op === "cancel" || op === "keep") {
    const id = checkId(body.id);
    const m = await store.getJSON(mPath(id));
    if (!m || m.host.toLowerCase() !== name.toLowerCase()) throw new HttpError(403, "not your match");
    if (op === "cancel") {
      if (m.lobby && !m.started) {
        // (the host closes their lobby, friend in it or not: no match, no forfeit)
        m.closed = true;
        await store.putJSON(mPath(id), m);
        await store.del(minePath(name)).catch(() => {});
      }
      await store.createJSON(p2Path(id), { cancelled: true, at: Date.now() }); // (no-op if someone joined)
      await store.del(openPath(m.ranked, id)).catch(() => {});
      return { ok: true, match: await view(store, id, name) };
    }
    let v = await view(store, id, name);
    if (v.players[1] || !m.public || v.cancelled) return { ok: true, match: v };
    const now = Date.now();
    await store.putJSON(openPath(m.ranked, id), { id, at: m.at, alive: now });
    // someone else opened one before us and is still there: join theirs, close ours
    const open = (await store.listJSON(`open/${m.ranked ? "ranked" : "unranked"}/`)).sort((a, b) => a.at - b.at);
    for (const o of open) {
      if (o.id === id || o.at > m.at || (o.at === m.at && o.id > id)) continue; // (only older: never both ways)
      if (now - (o.alive || o.at) > ALIVE_MS || now - o.at > OPEN_MS) continue;
      const other = await store.getJSON(mPath(o.id));
      if (!other || other.host.toLowerCase() === name.toLowerCase()) continue;
      if (!(await store.createJSON(p2Path(id), { cancelled: true, at: now }))) break; // (someone just joined ours)
      await store.del(openPath(m.ranked, id)).catch(() => {});
      if (await store.createJSON(p2Path(o.id), { name, at: now })) {
        await matched(store);
        await store.del(openPath(m.ranked, o.id)).catch(() => {});
        await store.putJSON(minePath(name), { id: o.id, at: now });
        return { ok: true, match: await view(store, o.id, name) };
      }
      // (taken in between: open ours again)
      await store.del(p2Path(id)).catch(() => {});
      await store.putJSON(openPath(m.ranked, id), { id, at: m.at, alive: now });
      break;
    }
    return { ok: true, match: await view(store, id, name) };
  }
  if (op === "here" || op === "gone") {
    const id = checkId(body.id);
    const m = await store.getJSON(mPath(id));
    if (!m) throw new HttpError(404, "no such match");
    await store.putJSON(herePath(id, name), op === "gone" ? { at: Date.now(), gone: true } : { at: Date.now() });
    if (op === "here") await seen(store, name, "match");
    return { ok: true };
  }
  if (op === "abandon") {
    const v0 = await view(store, checkId(body.id), name);
    if (!v0.players.some((p) => p && p.toLowerCase() === name.toLowerCase())) throw new HttpError(403, "not in this match");
    if (!v0.over) await store.createJSON(forfeitPath(v0.id), { name, at: Date.now() });
    await store.del(minePath(name)).catch(() => {});
    return { ok: true, match: await view(store, v0.id, name) };
  }
  if (op === "rematch") {
    const old = checkId(body.id);
    const v0 = await view(store, old, name);
    const i = v0.players.findIndex((p) => p && p.toLowerCase() === name.toLowerCase());
    if (i < 0) throw new HttpError(403, "not in this match");
    if (!v0.over || !v0.players[1]) throw new HttpError(409, "not over");
    let ptr = await store.getJSON(rematchPath(old));
    if (!ptr) {
      const m0 = await store.getJSON(mPath(old));
      const pool = m0.ranked ? POOL.ranked : POOL.unranked;
      if (pool.length < citiesOf(m0)) throw new HttpError(503, "no cities");
      let made = null;
      for (let tries = 0; tries < 8 && !made; tries++) {
        let id = "";
        for (let k = 0; k < 5; k++) id += CODE[randomInt(CODE.length)];
        const m = { id, host: name, opp: v0.players[1 - i], ranked: m0.ranked, public: m0.public, rematch_of: old,
          cities: pick3(pool, citiesOf(m0), (m0.fmt && m0.fmt.style) || "", (m0.fmt && m0.fmt.picks) || []), at: Date.now() };
        if (m0.fmt) m.fmt = m0.fmt; // (a rematch keeps the format)
        if (await store.createJSON(mPath(id), m)) made = m;
      }
      if (!made) throw new HttpError(503, "try again");
      if (await store.createJSON(rematchPath(old), { id: made.id, by: name, at: made.at })) {
        await store.putJSON(minePath(name), { id: made.id, at: made.at });
        return { ok: true, match: await view(store, made.id, name) };
      }
      await store.del(mPath(made.id)).catch(() => {}); // (they asked at the same moment: theirs stands)
      ptr = await store.getJSON(rematchPath(old));
    }
    if (ptr.by.toLowerCase() !== name.toLowerCase()) {
      await store.createJSON(p2Path(ptr.id), { name, at: Date.now() });
      await store.putJSON(minePath(name), { id: ptr.id, at: Date.now() });
    }
    return { ok: true, match: await view(store, ptr.id, name) };
  }
  if (op === "mine") {
    const ptr = await store.getJSON(minePath(name));
    if (!ptr || Date.now() - ptr.at > MINE_MS) return { ok: true, match: null };
    const v = await view(store, ptr.id, name).catch(() => null);
    return { ok: true, match: v && !v.over && v.players[1] && v.started && !v.closed ? v : null }; // (not a lobby: nothing to rejoin)
  }
  const id = checkId(body.id);
  const r = body.round;
  if (!Number.isInteger(r) || r < 0 || r >= Math.max(...FORMAT_ROUNDS)) throw new HttpError(400, "bad round");
  let v = await view(store, id, name);
  if (r >= (v.rounds_n || ROUNDS)) throw new HttpError(400, "bad round");
  if (!v.started) throw new HttpError(409, "the match hasn't started"); // (a friend's lobby: Start first)
  const me = v.players.findIndex((p) => p && p.toLowerCase() === name.toLowerCase());
  if (me < 0) throw new HttpError(403, "not in this match");
  if (op === "ended") {
    const rd = v.rounds[r];
    if (!rd || rd.end_at == null || Date.now() < rd.end_at - 2_000) throw new HttpError(409, "round not over");
    await store.createJSON(endedPath(id, r, name), { at: Date.now() });
    return { ok: true, match: await view(store, id, name) };
  }
  if (op === "ready") {
    if (v.over || r !== v.round) throw new HttpError(409, "not that round");
    await store.createJSON(readyPath(id, r, name), { at: Date.now() });
    return { ok: true, match: await view(store, id, name) };
  }
  if (op === "run") {
    const rd = v.rounds[r];
    const now = Date.now();
    if (!rd || rd.start_at == null || now < rd.start_at || rd.state === "done") throw new HttpError(409, "round not running");
    const ticks = body.ticks;
    if (!Number.isInteger(ticks) || ticks < MIN_TICKS || (!TEST && ticks > Math.ceil(((now - rd.start_at) / 1000 + 10) * 120)))
      throw new HttpError(400, "bad ticks"); // (no run is longer than the time since the start)
    const ghost = typeof body.ghost === "string" ? body.ghost : "";
    if (ghost.length > 65536 || !B64_RE.test(ghost)) throw new HttpError(400, "bad ghost");
    const old = await store.getJSON(bestPath(id, r, name));
    if (!old || ticks < old.ticks) {
      await store.putJSON(bestPath(id, r, name), { ticks, at: now });
      if (ghost) await store.putText(ghostPathM(id, r, name), ghost);
    }
    v = await view(store, id, name);
    return { ok: true, best: Math.min(ticks, old ? old.ticks : Infinity), match: v };
  }
  throw new HttpError(400, "bad op");
}

export async function handleRating(store, query) {
  const n = checkName(query.get("name"));
  const r = await store.getJSON(ratingPath(n));
  return { ok: true, rating: r ? r.rating : 1000, played: r ? r.played : 0 };
}
