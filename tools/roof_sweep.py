"""The route bot over every 1v1 city with the roof collision on (owner 2026-11-22: "need to add
collision to all roof objects"; then "handle" a full sweep): tests/roof_routes_check.tscn in batches,
results appended to qa/out/roof_sweep/results_<shard>.txt (resumable: done cities are skipped). A city
whose r1 fails is run again with BEZEL_ROOF_SOLID=0, to tell a break the collision made from one
that was there before.

    python3 -I tools/roof_sweep.py --shard 0/2      # (and 1/2 alongside: two godot at most)
"""
import argparse
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "qa/out/roof_sweep"
GODOT = "godot"


def cities():
    pool = json.loads((ROOT / "server/leaderboard/lib/match_pool.json").read_text())["unranked"]
    out = []
    for p in pool:
        name = p.split("/")[-1].replace(".json", "")
        if (ROOT / "tests" / f"{name}_routes.json").exists():
            out.append(name.split("_")[1])
    return sorted(set(out), key=int)


def run(batch, solid=True):
    env = dict(os.environ)
    if not solid:
        env["BEZEL_ROOF_SOLID"] = "0"
    r = subprocess.run(["perl", "-e", "alarm 3600; exec @ARGV", GODOT, "--headless", "--fixed-fps", "120", "--path", str(ROOT),
                        "res://tests/roof_routes_check.tscn", "--", "--cities=" + ",".join(batch)],
                       capture_output=True, text=True, env=env)
    res = {}
    for line in r.stdout.splitlines():
        m = re.match(r"ROOFCHK city_(\d+)_[a-z_]+ roof_solid=\w+ dress_shapes=\d+ r1 (DONE|FAIL) ([\d.]+) s", line)
        if m:
            res[m.group(1)] = (m.group(2), float(m.group(3)))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--batch", type=int, default=20)
    a = ap.parse_args()
    k, n = map(int, a.shard.split("/"))
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"results_{k}.txt"
    done = set()
    if path.exists():
        done = {ln.split()[0] for ln in path.read_text().splitlines() if len(ln.split()) > 1 and ln.split()[1] in ("DONE", "FAIL")}
    mine = [c for i, c in enumerate(cities()) if i % n == k and c not in done]
    print(f"shard {k}/{n}: {len(mine)} cities to go", flush=True)
    for i in range(0, len(mine), a.batch):
        batch = mine[i:i + a.batch]
        res = run(batch)
        fails = [c for c in batch if res.get(c, ("FAIL", 0))[0] != "DONE"]
        before = run(fails, solid=False) if fails else {}
        with path.open("a") as f:
            for c in batch:
                st, t = res.get(c, ("MISSING", 0.0))
                line = f"{c} {st} {t:.2f}"
                if c in before:
                    line += f" before {before[c][0]} {before[c][1]:.2f}"
                f.write(line + "\n")
        print(f"  {min(i + a.batch, len(mine))}/{len(mine)} ({len(fails)} failing in this batch)", flush=True)


if __name__ == "__main__":
    main()
