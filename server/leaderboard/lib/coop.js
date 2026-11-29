// Co-op free run (owner 2026-11-22: "regular co-op parkour: you choose a map and just run it over
// and over with a friend ... the map doesn't end when someone finishes"; "peer to peer co-op";
// "it can be more than 2"). The players connect to each other directly (WebRTC in the browser, every
// player to every other); this only introduces them: a session with a code and its members, and
// for each pair one offer and one answer (each with its network candidates). Whoever joins later
// makes the offers. Code-only, never matchmade (without the relay, each player sees the others' addresses).
//
//   POST /match {op:"coop_new",   name, token, level}     -> {ok, coop, ice}   (coop.id: the code; you're in)
//   POST /match {op:"coop_join",  name, token, id}        -> {ok, coop, ice}
//        ice: the relay's servers with a login for this session (Cloudflare TURN), or null: connect
//        directly. With the relay, players only ever see its address, not each other's (owner
//        2026-11-23). Env CF_TURN_KEY_ID + CF_TURN_API_TOKEN turn it on; CF_ACCOUNT_ID + CF_USAGE_TOKEN
//        (Account Analytics: Read) are needed too, for the cap: past RELAY_CAP_GB (800) of relay
//        traffic this month, or when the month's use can't be read, no logins (owner: "i dont want
//        to pay anything"; Cloudflare's free allowance is 1,000 GB a month).
//   POST /match {op:"coop_state", name, token, id}        -> {ok, coop}   (members, oldest first, and
//        the offers and answers sent to you: only members read them)
//   POST /match {op:"coop_sig",   name, token, id, to, kind, sdp, cands} -> {ok}   (kind offer|answer)
//   POST /match {op:"coop_level", name, token, id, level} -> {ok, coop}   (anyone in it changes the level)
//   POST /match {op:"coop_lock",  name, token, id, locked} -> {ok, coop}   (the host: no one new can join)
//   POST /match {op:"coop_kick",  name, token, id, who}   -> {ok, coop}   (the host: out, and can't rejoin)
//   POST /match {op:"coop_leave", name, token, id}        -> {ok}         (the host leaving: the longest-in takes over)
import { randomInt } from "node:crypto";
import { HttpError, checkLevel, checkName, key } from "./board.js";

// A co-op level: only the game's levels and maps (a modified game could name any scene; audit 2026-11-23).
const COOP_LEVEL_RE = /^res:\/\/(levels\/[a-z0-9_]+\.tscn|data\/maps\/[a-z0-9_]+\.json)$/;
function coopLevel(level) {
  const l = checkLevel(level);
  if (!COOP_LEVEL_RE.test(l)) throw new HttpError(400, "bad level");
  return l;
}

const CODE = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
const LIVE_MS = 3 * 60 * 60_000; // a session's code works this long
export const MAX_MEMBERS = 6;
const SIG_MAX = 24_000; // characters in one offer or answer, candidates included
// Offers and answers carry players' network addresses: they're only needed while two games connect,
// so they go SIG_TTL after they're written, and a session's files go when it ends or expires
// (security audit 2026-11-23).
const SIG_TTL_MS = +(process.env.COOP_SIG_TTL_MS || 0) || 2 * 60_000;
const sPath = (id) => `coop/${id}/session.json`;
const mPath = (id, n) => `coop/${id}/m_${key(n.toLowerCase())}.json`;
const sigPath = (id, from, to, kind) => `coop/${id}/sig_${key(from.toLowerCase())}_${key(to.toLowerCase())}_${kind}.json`;

// The relay: a fresh login from Cloudflare, good a little past the session's life (3 h), and no more:
// one handed out can't be used for long elsewhere (owner 2026-11-23). Only signed-in names get one
// (match.js checks the name's token first). Null without the keys or when Cloudflare doesn't
// answer: the game connects directly as before.
const ICE_TTL_S = LIVE_MS / 1000 + 30 * 60;
const USAGE_EVERY_MS = 10 * 60_000; // (the month's use, asked again at most this often per server)
let usage = { at: 0, bytes: -1, month: "" };
export function _resetUsage() { usage = { at: 0, bytes: -1, month: "" }; }

// Relay bytes this calendar month (UTC), in and out, from Cloudflare's analytics; -1 when it can't say.
export async function relayUsage(fetcher = globalThis.fetch, now = new Date()) {
  const acct = process.env.CF_ACCOUNT_ID;
  const tok = process.env.CF_USAGE_TOKEN;
  if (!acct || !tok) return -1;
  const start = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1));
  const month = start.toISOString().slice(0, 7);
  if (usage.month === month && usage.bytes >= 0 && now.getTime() - usage.at < USAGE_EVERY_MS) return usage.bytes;
  try {
    const query = "query($a:String!,$s:Time!,$e:Time!){viewer{accounts(filter:{accountTag:$a}){callsTurnUsageAdaptiveGroups(limit:1000,filter:{datetime_geq:$s,datetime_lt:$e}){sum{egressBytes ingressBytes}}}}}";
    const r = await fetcher("https://api.cloudflare.com/client/v4/graphql", {
      method: "POST",
      headers: { Authorization: `Bearer ${tok}`, "Content-Type": "application/json" },
      body: JSON.stringify({ query, variables: { a: acct, s: start.toISOString(), e: new Date(now.getTime() + 60_000).toISOString() } }),
      signal: AbortSignal.timeout(3000),
    });
    if (!r.ok) return -1;
    const j = await r.json();
    const groups = j?.data?.viewer?.accounts?.[0]?.callsTurnUsageAdaptiveGroups;
    if (!Array.isArray(groups) || (j.errors && j.errors.length)) return -1;
    const bytes = groups.reduce((n, g) => n + (+g?.sum?.egressBytes || 0) + (+g?.sum?.ingressBytes || 0), 0);
    usage = { at: now.getTime(), bytes, month };
    return bytes;
  } catch {
    return -1;
  }
}

export async function relayIce(fetcher = globalThis.fetch, now = new Date()) {
  const kid = process.env.CF_TURN_KEY_ID;
  const tok = process.env.CF_TURN_API_TOKEN;
  if (!kid || !tok || !process.env.CF_ACCOUNT_ID || !process.env.CF_USAGE_TOKEN) return null; // (no cap, no relay)
  const capBytes = (+(process.env.RELAY_CAP_GB || 0) || 800) * 1e9;
  // (both asked at once, each with a short wait: the game gives up on a request after 8 s)
  const [used, ice] = await Promise.all([relayUsage(fetcher, now), turnLogin(fetcher, kid, tok)]);
  if (used < 0 || used >= capBytes) return null; // (can't tell, or near the free allowance: direct, never a bill)
  return ice;
}

async function turnLogin(fetcher, kid, tok) {
  try {
    const r = await fetcher(`https://rtc.live.cloudflare.com/v1/turn/keys/${encodeURIComponent(kid)}/credentials/generate-ice-servers`, {
      method: "POST",
      headers: { Authorization: `Bearer ${tok}`, "Content-Type": "application/json" },
      body: JSON.stringify({ ttl: ICE_TTL_S }),
      signal: AbortSignal.timeout(3000),
    });
    if (!r.ok) return null;
    const j = await r.json();
    const list = (Array.isArray(j.iceServers) ? j.iceServers : j.iceServers ? [j.iceServers] : [])
      .map((e) => ({ ...e, urls: (Array.isArray(e.urls) ? e.urls : [e.urls]).filter((u) => typeof u === "string" && !/:53(\?|$)/.test(u)) }))
      .filter((e) => e.urls.length && e.urls.some((u) => u.startsWith("turn")) && e.username && e.credential);
    return list.length ? list : null; // (port 53 is blocked by browsers: Cloudflare's own advice)
  } catch {
    return null;
  }
}

function checkId(id) {
  if (typeof id !== "string" || !/^[A-Z2-9]{5}$/.test(id.toUpperCase())) throw new HttpError(400, "bad code");
  return id.toUpperCase();
}

// The session's files (one read where the store can): its session, members and signals.
// Every file of a session (where the store can list paths).
async function sessionFiles(store, id) {
  return store.listRaw ? Object.entries(await store.listRaw(`coop/${id}/`)) : [];
}

async function dropSession(store, id) {
  for (const [p] of await sessionFiles(store, id)) await store.del(p).catch(() => {});
}

async function state(store, id, name) {
  const raw = await sessionFiles(store, id);
  const objs = store.listRaw ? raw.map(([, t]) => JSON.parse(t)) : await store.listJSON(`coop/${id}/`);
  const s = objs.find((o) => o && o.host && (o.level || o.started === false) && o.id === id); // (a lobby has no level yet)
  if (s && Date.now() - s.at > LIVE_MS) {
    await dropSession(store, id); // (expired: its members and any signals go with it)
    throw new HttpError(404, "no such session");
  }
  if (!s) throw new HttpError(404, "no such session");
  for (const [p, t] of raw) {
    // (signals past their use: deleted, and not handed out)
    if (p.includes("/sig_") && Date.now() - (JSON.parse(t).at || 0) > SIG_TTL_MS) await store.del(p).catch(() => {});
  }
  const members = objs.filter((o) => o && o.name && !o.from && !o.host).sort((a, b) => a.at - b.at);
  const me = name.toLowerCase();
  const inIt = members.some((m) => m.name.toLowerCase() === me);
  const out = { id, host: s.host, level: s.level, locked: !!s.locked, started: s.started !== false, shifts: s.shifts || 0, style: s.style || "", members: members.map((m) => ({ name: m.name, at: m.at })), max: MAX_MEMBERS };
  if (inIt) {
    out.sigs = objs.filter((g) => g && g.from && g.to && g.to.toLowerCase() === me && Date.now() - (g.at || 0) <= SIG_TTL_MS
      && members.some((m) => m.name.toLowerCase() === g.from.toLowerCase()))
      .map((g) => ({ from: g.from, kind: g.kind, sdp: g.sdp, cands: g.cands, n: g.n || "", at: g.at }));
  }
  return { s, members, inIt, out };
}

export async function handleCoop(store, op, name, body) {
  if (op === "coop_new") {
    // (a lobby, owner 2026-11-23: "make new ui for coop": everyone waits, the host sets it up and starts)
    const lobby = !!body.lobby;
    const level = lobby && !body.level ? "" : coopLevel(body.level);
    // (now and then: sessions that ran out with nobody asking after them)
    if (store.listRaw && Math.random() < 0.2) {
      const all = await store.listRaw("coop/");
      for (const [p, t] of Object.entries(all)) {
        if (p.endsWith("/session.json") && Date.now() - (JSON.parse(t).at || 0) > LIVE_MS) await dropSession(store, p.split("/")[1]);
      }
    }
    for (let tries = 0; tries < 8; tries++) {
      let id = "";
      for (let i = 0; i < 5; i++) id += CODE[randomInt(CODE.length)];
      const now = Date.now();
      if (await store.createJSON(sPath(id), lobby ? { id, host: name, level, at: now, started: false, shifts: 0, style: "" } : { id, host: name, level, at: now })) {
        await store.putJSON(mPath(id, name), { name, at: now });
        return { ok: true, coop: (await state(store, id, name)).out, ice: await relayIce() };
      }
    }
    throw new HttpError(503, "try again");
  }
  const id = checkId(body.id);
  if (op === "coop_join") {
    const st = await state(store, id, name);
    if ((st.s.banned || []).includes(name.toLowerCase())) throw new HttpError(403, "you were removed from that session");
    if (!st.inIt) {
      if (st.s.locked) throw new HttpError(409, "that session is locked");
      if (st.members.length >= MAX_MEMBERS) throw new HttpError(409, "that session is full");
      await store.putJSON(mPath(id, name), { name, at: Date.now() });
    }
    return { ok: true, coop: (await state(store, id, name)).out, ice: await relayIce() };
  }
  const st = await state(store, id, name);
  if (!st.inIt) throw new HttpError(403, "not in this session");
  if (op === "coop_state") {
    await (await import("./online.js")).seen(store, name, "coop");
    return { ok: true, coop: st.out };
  }
  if (op === "coop_sig") {
    const kind = body.kind;
    const to = checkName(body.to);
    if (kind !== "offer" && kind !== "answer") throw new HttpError(400, "bad signal");
    if (!st.members.some((m) => m.name.toLowerCase() === to.toLowerCase()) || to.toLowerCase() === name.toLowerCase())
      throw new HttpError(409, "not in this session");
    const sdp = body.sdp;
    const cands = Array.isArray(body.cands) ? body.cands : [];
    if (typeof sdp !== "string" || cands.length > 64 || cands.some((c) => !Array.isArray(c) || c.length !== 3))
      throw new HttpError(400, "bad signal");
    // (each attempt has its id, n: an answer says which offer it answers, so a fresh try never takes
    // a stale answer; co-op stuck on "connecting", 2026-11-24)
    const n = typeof body.n === "string" && /^[A-Za-z0-9]{1,24}$/.test(body.n) ? body.n : "";
    const sig = { from: name, to, kind, sdp, cands, n, at: Date.now() };
    if (JSON.stringify(sig).length > SIG_MAX) throw new HttpError(400, "signal too big");
    // a new offer: their answer to the last one is no good any more
    if (kind === "offer") await store.del(sigPath(id, to, name, "answer")).catch(() => {});
    await store.putJSON(sigPath(id, name, to, kind), sig);
    return { ok: true };
  }
  if (op === "coop_level") {
    // (any member changes the session's level: everyone follows, newcomers load it)
    const level = coopLevel(body.level);
    await store.putJSON(sPath(id), { ...st.s, level, level_at: Date.now() });
    return { ok: true, coop: (await state(store, id, name)).out };
  }
  const isHost = st.s.host.toLowerCase() === name.toLowerCase();
  if (op === "coop_setup" || op === "coop_start") {
    // the lobby: the host picks the level ("" a random city, of a style), the shift limit, and starts
    if (!isHost) throw new HttpError(403, "only the host can do that");
    if (st.s.started !== false) throw new HttpError(409, "already started");
    const shifts = Number.isInteger(+body.shifts) && +body.shifts >= 0 && +body.shifts <= 50 ? +body.shifts : 0;
    const style = typeof body.style === "string" && /^[A-Za-z -]{0,20}$/.test(body.style) ? body.style : "";
    if (op === "coop_setup") {
      const level = body.level ? coopLevel(body.level) : "";
      await store.putJSON(sPath(id), { ...st.s, level, shifts, style });
    } else {
      const level = coopLevel(body.level); // (a random city's picked by then)
      await store.putJSON(sPath(id), { ...st.s, level, shifts, style, started: true, level_at: Date.now() });
    }
    return { ok: true, coop: (await state(store, id, name)).out };
  }
  if (op === "coop_lock") {
    // (the host stops the code working for anyone new, and can open it again; audit 2026-11-23)
    if (!isHost) throw new HttpError(403, "only the host can do that");
    await store.putJSON(sPath(id), { ...st.s, locked: !!body.locked });
    return { ok: true, coop: (await state(store, id, name)).out };
  }
  if (op === "coop_kick") {
    // (the host removes someone: they're out, and their name can't rejoin this session)
    if (!isHost) throw new HttpError(403, "only the host can do that");
    const who = checkName(body.who).toLowerCase();
    if (who === name.toLowerCase()) throw new HttpError(400, "that's you");
    await store.del(mPath(id, who)).catch(() => {});
    for (const [p, t] of await sessionFiles(store, id)) {
      const g = JSON.parse(t);
      if (p.includes("/sig_") && (String(g.from || "").toLowerCase() === who || String(g.to || "").toLowerCase() === who)) await store.del(p).catch(() => {});
    }
    const banned = [...new Set([...(st.s.banned || []), who])].slice(-50);
    await store.putJSON(sPath(id), { ...st.s, banned });
    return { ok: true, coop: (await state(store, id, name)).out };
  }
  if (op === "coop_leave") {
    await store.del(mPath(id, name)).catch(() => {});
    const rest = st.members.filter((m) => m.name.toLowerCase() !== name.toLowerCase());
    if (isHost && rest.length) await store.putJSON(sPath(id), { ...st.s, host: rest[0].name }); // (the longest-in takes over)
    for (const [p, t] of await sessionFiles(store, id)) {
      // (your own signals go with you)
      if (p.includes("/sig_") && String(JSON.parse(t).from || "").toLowerCase() === name.toLowerCase()) await store.del(p).catch(() => {});
    }
    if (st.members.every((m) => m.name.toLowerCase() === name.toLowerCase())) await dropSession(store, id); // (the last one out)
    return { ok: true };
  }
  throw new HttpError(400, "bad op");
}
