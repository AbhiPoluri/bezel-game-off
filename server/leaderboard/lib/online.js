// Who's on (owner 2026-11-23: "player count is useful for the queue system so people know if it's
// worth it to matchmake"): only what the server already hears about, so it costs no extra calls.
// A game in a 1v1 match says it's still there every few seconds (op "here"), a co-op game asks for
// its session's state every few seconds (coop_state), and someone searching keeps an open match
// alive (open/...). Each of those marks the player seen; the counts are the ones seen in the last
// minute.
//   GET /match?op=online -> {ok, searching, in_matches, in_coop, last_match_at}
import { key } from "./board.js";

const SEEN_MS = 60_000;
const SEARCH_MS = 15_000; // an open match not kept alive this long: nobody's searching on it
const P = (n) => `online/${key(n.toLowerCase())}.json`;
const LAST = "online_meta/last_match.json";
let cache = { at: 0, out: null };

export async function seen(store, name, what) {
  await store.putJSON(P(name), { name, what, at: Date.now() }).catch(() => {});
}

export async function matched(store) {
  await store.putJSON(LAST, { at: Date.now() }).catch(() => {});
}

export async function counts(store, now = Date.now()) {
  if (cache.out && now - cache.at < 10_000) return cache.out; // (asked often from the 1v1 screen)
  const rows = (await store.listJSON("online/")).filter((r) => r && now - r.at < SEEN_MS);
  const open = [...(await store.listJSON("open/unranked/")), ...(await store.listJSON("open/ranked/"))]
    .filter((o) => o && now - (o.alive || o.at || 0) < SEARCH_MS);
  const last = await store.getJSON(LAST).catch(() => null);
  const out = {
    ok: true,
    searching: open.length,
    in_matches: rows.filter((r) => r.what === "match").length,
    in_coop: rows.filter((r) => r.what === "coop").length,
    last_match_at: last ? last.at : null,
  };
  cache = { at: now, out };
  if (store.dropOlder && Math.random() < 0.05) await store.dropOlder("online/", 24 * 60 * 60_000).catch(() => {});
  return out;
}

export function _resetOnline() {
  cache = { at: 0, out: null };
}
