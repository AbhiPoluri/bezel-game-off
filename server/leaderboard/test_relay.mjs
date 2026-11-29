// The relay's logins (lib/coop.js relayIce) with a stand-in for Cloudflare: off without keys, port 53
// dropped, only TURN entries with a login kept, null when Cloudflare fails.
//   cd server/leaderboard && node test_relay.mjs
import { relayIce, _resetUsage } from "./lib/coop.js";

let fails = 0;
const check = (what, ok, got) => { console.log(`${ok ? "ok  " : "FAIL"} ${what}`); if (!ok) { fails++; console.log("     ", JSON.stringify(got)); } };

delete process.env.CF_TURN_KEY_ID;
delete process.env.CF_TURN_API_TOKEN;
check("no keys: null, Cloudflare not asked", (await relayIce(() => { throw new Error("asked"); })) === null, null);

process.env.CF_TURN_KEY_ID = "kid";
process.env.CF_TURN_API_TOKEN = "tok";
let askedAny = false;
check("no usage keys: null (can't check the cap, so no relay), Cloudflare not asked", (await relayIce(async () => { askedAny = true; return { ok: true, json: async () => ({}) }; })) === null && !askedAny, null);
process.env.CF_ACCOUNT_ID = "acct";
process.env.CF_USAGE_TOKEN = "utok";
let usedBytes = 1e9; // 1 GB so far this month
let usageAsks = 0;
const usageReply = () => ({ ok: true, json: async () => ({ data: { viewer: { accounts: [{ callsTurnUsageAdaptiveGroups: [{ sum: { egressBytes: usedBytes / 2, ingressBytes: usedBytes / 2 } }] }] } }, errors: null }) });
let asked = null;
const reply = { iceServers: [
  { urls: ["stun:stun.cloudflare.com:3478", "stun:stun.cloudflare.com:53"] },
  { urls: ["turn:turn.cloudflare.com:3478?transport=udp", "turn:turn.cloudflare.com:53?transport=udp", "turns:turn.cloudflare.com:443?transport=tcp"], username: "u", credential: "c" },
] };
const cf = (turn) => async (url, opt) => {
  if (url.includes("/graphql")) { usageAsks++; return usageReply(); }
  return turn(url, opt);
};
const got = await relayIce(cf(async (url, opt) => { asked = { url, opt }; return { ok: true, json: async () => reply }; }));
check("asks Cloudflare's endpoint for this key, with the token", asked && asked.url.includes("/turn/keys/kid/credentials/generate-ice-servers") && asked.opt.headers.Authorization === "Bearer tok", asked);
check("a TTL a little past a session (3 h), no more", asked && JSON.parse(asked.opt.body).ttl >= 3 * 3600 && JSON.parse(asked.opt.body).ttl <= 4 * 3600, asked && asked.opt.body);
check("only the TURN entry with its login stays", got && got.length === 1 && got[0].username === "u" && got[0].credential === "c", got);
check("port 53 urls dropped", got && got[0].urls.length === 2 && !got[0].urls.some((u) => u.includes(":53")), got);
const old = await relayIce(cf(async () => ({ ok: true, json: async () => ({ iceServers: { urls: "turn:turn.cloudflare.com:3478", username: "u", credential: "c" } }) })));
check("the older one-object reply works too", old && old.length === 1 && old[0].urls[0] === "turn:turn.cloudflare.com:3478", old);
check("Cloudflare says no: null", (await relayIce(cf(async () => ({ ok: false, json: async () => ({}) })))) === null, null);
check("Cloudflare unreachable: null", (await relayIce(cf(async () => { throw new Error("down"); }))) === null, null);
check("the month's use is asked once, then remembered for a while", usageAsks === 1, usageAsks);
const ok = cf(async () => ({ ok: true, json: async () => reply }));
_resetUsage(); usedBytes = 799e9;
check("799 GB used: still on", (await relayIce(ok)) !== null, null);
_resetUsage(); usedBytes = 800e9;
check("800 GB used: off (the free allowance is 1,000)", (await relayIce(ok)) === null, null);
_resetUsage(); usedBytes = 900e9; process.env.RELAY_CAP_GB = "950";
check("the cap can be set (RELAY_CAP_GB)", (await relayIce(ok)) !== null, null);
delete process.env.RELAY_CAP_GB;
_resetUsage(); usedBytes = 1e9;
check("can't read the month's use: off", (await relayIce(async (url) => url.includes("/graphql") ? { ok: false, json: async () => ({}) } : (await ok(url)))) === null, null);
_resetUsage();
const errs = async (url) => url.includes("/graphql") ? { ok: true, json: async () => ({ data: null, errors: [{ message: "no" }] }) } : ok(url);
check("analytics answers with an error: off", (await relayIce(errs)) === null, null);
console.log(fails ? `${fails} FAILED` : "relay: all passed");
process.exit(fails ? 1 : 0);
