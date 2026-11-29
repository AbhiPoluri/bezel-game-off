"""The cities' public numbers (owner 2026-11-22: "renumber the maps so seeds make more sense"): City 1,
City 2, ... in order of their internal ids (city_8131 is City 1). Only the shown and typed number
changes; files, boards, ghosts and saves keep the internal id. Written once and kept: a city added
later goes on the end, so a number never moves.

    python3 -I tools/city_numbers.py        # -> data/city_numbers.json {"ids": [8131, 8133, ...]}
"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data/city_numbers.json"


def main():
    ids = set()
    pool = json.loads((ROOT / "server/leaderboard/lib/match_pool.json").read_text())
    for p in pool.get("unranked", []) + pool.get("ranked", []):
        m = re.search(r"/city_(\d+)", p)
        if m:
            ids.add(int(m.group(1)))
    for r in json.loads((ROOT / "data/routes.json").read_text()):
        m = re.search(r"/city_(\d+)", r.get("path", ""))
        if m and r.get("menu") in ("city", "parked"):
            ids.add(int(m.group(1)))
    old = json.loads(OUT.read_text())["ids"] if OUT.exists() else []
    order = list(old) + sorted(i for i in ids if i not in set(old))
    OUT.write_text(json.dumps({"ids": order}, separators=(",", ":")) + "\n")
    print(f"{len(order)} cities: City 1 is {order[0]}, City {len(order)} is {order[-1]} ({len(order) - len(old)} new)")


if __name__ == "__main__":
    main()
