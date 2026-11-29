"""Why did the bot fail? For each unfinished route in qa/out/score/<map>.json: stuck (on the floor,
not moving), fell (died falling), or other; where; the next waypoint and its flags.

    python3 -I tools/procgen/triage.py gen_7
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
for name in sys.argv[1:]:
    d = json.loads((ROOT / f"qa/out/score/{name}.json").read_text())
    R = json.loads((ROOT / f"tests/{name}_routes.json").read_text())
    for k, r in d["routes"].items():
        if r["done"]:
            continue
        tr = r["trace"]
        last = tr[-1]
        kind = "fell" if r["deaths"] else ("stuck" if last["hs"] < 0.5 and last["fl"] else "other")
        # Where it left the ground for the last time before falling.
        lift = next((s for s in reversed(tr) if s["fl"]), last)
        i = r["wp"]
        wp = R[k][i] if i < len(R[k]) else None
        prev = R[k][i - 1] if 0 < i <= len(R[k]) else None
        print(f"{name} {k:4s} {kind:5s} wp {i}/{r['of']} at ({lift['x']:.1f}, {lift['y']:.1f}, {lift['z']:.1f}) hs {lift['hs']:.1f}"
              f"  prev {prev}  next {wp}")
