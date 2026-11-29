// Saved and shared replays (owner 2026-11-23: "saving and sharing replays is a good idea"): a run's
// ghost kept under a short id. Saving needs a signed-in name (its token); anyone with the link
// watches it (bezel-playtest.vercel.app/r/<id> opens the game straight into it). No public list:
// only you list your own. Up to MAX_PER per name.
//   POST /replay {name, token, level, ticks, ghost}   -> {ok, id}
//   POST /replay {op:"del", name, token, id}            -> {ok}
//   POST /replay {op:"mine", name, token}               -> {ok, replays: [{id, level, ticks, at}]} (newest first)
//   GET  /replay?id=<id>                                -> {ok, replay: {id, name, level, ticks, ghost, at}}
import { randomInt } from "node:crypto";
import { HttpError, checkName, checkToken, checkLevel, key } from "./board.js";

export const MAX_PER = 20; // (owner 2026-11-23: "keep in mind server storage and limits": ~4-8 KB a run, 20 a player)
const GHOST_MAX = 30_000; // (about an 8-minute run)
const ID = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
const LEVEL_RE = /^res:\/\/(levels\/[a-z0-9_]+\.tscn|data\/maps\/[a-z0-9_]+\.json)$/;
const rPath = (id) => `replays/${id}.json`;
const byPath = (n, id) => `replays_by/${key(n.toLowerCase())}/${id}.json`;

function checkId(id) {
  if (typeof id !== "string" || !/^[A-Z2-9]{8}$/.test(id.toUpperCase())) throw new HttpError(400, "bad replay");
  return id.toUpperCase();
}

export async function handleReplay(store, method, query, body, rateLimited) {
  if (method === "GET") {
    const id = checkId(query.get("id"));
    const r = await store.getJSON(rPath(id));
    if (!r) throw new HttpError(404, "that replay's gone");
    return { ok: true, replay: r };
  }
  if (!body || typeof body !== "object") throw new HttpError(400, "not a JSON object");
  const name = checkName(body.name);
  if (name.includes("#")) throw new HttpError(403, "sign in first");
  await checkToken(store, name, body.token);
  if (body.op === "mine") {
    const rows = (await store.listJSON(`replays_by/${key(name.toLowerCase())}/`)).filter(Boolean).sort((a, b) => b.at - a.at);
    return { ok: true, replays: rows };
  }
  if (body.op === "del") {
    const id = checkId(body.id);
    const r = await store.getJSON(rPath(id));
    if (r && r.name.toLowerCase() !== name.toLowerCase()) throw new HttpError(403, "not yours");
    await store.del(rPath(id)).catch(() => {});
    await store.del(byPath(name, id)).catch(() => {});
    return { ok: true };
  }
  if (rateLimited("replay:" + name.toLowerCase())) throw new HttpError(429, "slow down");
  const level = checkLevel(body.level);
  if (!LEVEL_RE.test(level)) throw new HttpError(400, "bad level");
  const ticks = Number(body.ticks);
  if (!Number.isInteger(ticks) || ticks <= 0 || ticks > 120 * 60 * 30) throw new HttpError(400, "bad time");
  const ghost = body.ghost;
  if (typeof ghost !== "string" || !ghost.length || ghost.length > GHOST_MAX || !/^[A-Za-z0-9+/=]+$/.test(ghost)) throw new HttpError(400, "bad ghost");
  const mine = await store.listJSON(`replays_by/${key(name.toLowerCase())}/`);
  if (mine.length >= MAX_PER) throw new HttpError(409, `you have ${MAX_PER} saved replays: delete one first`);
  for (let tries = 0; tries < 8; tries++) {
    let id = "";
    for (let i = 0; i < 8; i++) id += ID[randomInt(ID.length)];
    const at = Date.now();
    if (await store.createJSON(rPath(id), { id, name, level, ticks, ghost, at })) {
      await store.putJSON(byPath(name, id), { id, level, ticks, at });
      return { ok: true, id };
    }
  }
  throw new HttpError(503, "try again");
}
