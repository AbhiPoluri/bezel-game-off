"""Writes lib/pars.json (level path -> par seconds) from data/routes.json, for the API's
too-fast check. Run after the routes change:  python3 -I server/leaderboard/make_pars.py"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
rs = json.loads((ROOT / "data" / "routes.json").read_text())
pars = {r["path"]: round(float(r["par"]), 2) for r in rs if float(r.get("par", 0) or 0) > 0}
(HERE / "lib" / "pars.json").write_text(json.dumps(pars, separators=(",", ":"), sort_keys=True))
print(len(pars), "pars")

# The 1v1 city pools (lib/match.js): any city with a par, ranked and unranked alike for now.
menu = [r for r in rs if r.get("menu") in ("city", "parked") and r["path"].endswith(".json")]
# (owner 2026-11-22: "ranked should pull from the random pool too for now")
every = sorted(p for p in pars if "/city_" in p)
pool = {"unranked": every, "ranked": every}
(HERE / "lib" / "match_pool.json").write_text(json.dumps(pool, separators=(",", ":")))
print(len(pool["unranked"]), "unranked,", len(pool["ranked"]), "ranked cities")
