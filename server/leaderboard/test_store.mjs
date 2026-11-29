// The file store's list-skipping and old-file clearing (lib/store.js): a match's poll leaves out its
// replays; files past the cutoff go, newer ones stay.
//   cd server/leaderboard && node test_store.mjs
import { fileStore } from "./lib/store.js";
import { mkdtemp, utimes } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

let fails = 0;
const check = (what, ok, got) => { console.log(`${ok ? "ok  " : "FAIL"} ${what}`); if (!ok) { fails++; console.log("     ", JSON.stringify(got)); } };
const root = await mkdtemp(join(tmpdir(), "bezel-store-"));
const s = fileStore(root);
await s.putJSON("matches/OLD01/match.json", { id: "OLD01" });
await s.putText("matches/OLD01/ghost_0_kai.txt", "g");
await s.putJSON("matches/NEW01/match.json", { id: "NEW01" });
await s.putText("matches/NEW01/ghost_0_kai.txt", "g");
await s.putJSON("records/kai/OLD01.json", { won: 1 });
const all = await s.listRaw("matches/NEW01/");
const lean = await s.listRaw("matches/NEW01/", "/ghost_");
check("a list has the replay; skipping leaves it out", Object.keys(all).length === 2 && Object.keys(lean).length === 1 && !Object.keys(lean)[0].includes("ghost"), lean);
const old = (Date.now() - 40 * 86400_000) / 1000;
for (const p of ["matches/OLD01/match.json", "matches/OLD01/ghost_0_kai.txt", "records/kai/OLD01.json"]) await utimes(join(root, p), old, old);
await s.dropOlder("matches/", 30 * 86400_000);
check("a 40-day-old match's files go", (await s.getJSON("matches/OLD01/match.json")) === null && (await s.getText("matches/OLD01/ghost_0_kai.txt")) === null, null);
check("a new match stays", (await s.getJSON("matches/NEW01/match.json")) !== null, null);
check("the old match's record stays (outside matches/)", (await s.getJSON("records/kai/OLD01.json")) !== null, null);
console.log(fails ? `${fails} FAILED` : "store: all passed");
process.exit(fails ? 1 : 0);
