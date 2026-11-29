"""Personality tags for every city (owner 2026-11-23: "can we add the personality tags to the current
maps"): measured from the bot's checked line through each city (tests/city_<n>_gear_routes.json, r1:
waypoints [x, y, z, {jump, climb, wallrun, crouch, gear, ...}] and its time), never guessed. A city
gets a tag when it stands out on that measure (top ~20% of all cities; wall-runs: any at all, they're
rare), at most 3, the strongest first. Writes data/city_tags.json {"tags": {"8148": [...]}, "about": {...}}.

    python3 -I tools/city_tags.py [--show 8148,8131]
"""
import argparse
import glob
import json
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data/city_tags.json"
TOP = 0.20  # a tag for the top this-fraction on its measure
MAX_TAGS = 3
LONG_GAP = 6.0  # m of ground covered by one jump: a long jump

# tag -> (measure, what it means on the card)
TAGS = {
    "Vertical": ("climb_per_100m", "lots of height to gain and lose"),
    "Long jumps": ("long_jumps", "big gaps between roofs"),
    "Climbing": ("climbs", "walls to climb up"),
    "Wall-runs": ("wallruns", "wall-runs on the line"),
    "Slides": ("crouches", "low gaps to slide under"),
    "Shifting": ("shifts_per_min", "lots of gear shifts"),
    "Fast": ("speed", "long open lines, high speed"),
    "Quick": ("short", "a short run"),
    "Long": ("time", "a long run"),
}


def measure(route, secs):
    pts = route
    length = climb = 0.0
    long_jumps = climbs = wallruns = crouches = shifts = 0
    gear = None
    for i, w in enumerate(pts):
        f = w[3] if len(w) > 3 and isinstance(w[3], dict) else {}
        if i > 0:
            a = pts[i - 1]
            dx, dy, dz = w[0] - a[0], w[1] - a[1], w[2] - a[2]
            length += math.sqrt(dx * dx + dy * dy + dz * dz)
            climb += max(dy, 0.0)
            pf = a[3] if len(a) > 3 and isinstance(a[3], dict) else {}
            if pf.get("jump") and math.hypot(dx, dz) >= LONG_GAP:
                long_jumps += 1
        climbs += 1 if f.get("climb") else 0
        wallruns += 1 if f.get("wallrun") else 0
        crouches += 1 if f.get("crouch") else 0
        g = f.get("gear")
        if g is not None:
            if gear is not None and g != gear:
                shifts += 1
            gear = g
    secs = secs if secs and secs > 0 else None
    return {
        "length": round(length, 1), "secs": secs,
        "climb_per_100m": round(100.0 * climb / length, 2) if length > 0 else 0.0,
        "long_jumps": long_jumps, "climbs": climbs, "wallruns": wallruns, "crouches": crouches,
        "shifts_per_min": round(60.0 * shifts / secs, 2) if secs else 0.0,
        "speed": round(length / secs, 2) if secs else 0.0,
        "time": secs or 0.0, "short": -(secs or 1e9),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", default="")
    a = ap.parse_args()
    m = {}
    for f in sorted(glob.glob(str(ROOT / "tests/city_*_gear_routes.json"))):
        n = re.search(r"city_(\d+)_gear_routes", f).group(1)
        d = json.loads(pathlib.Path(f).read_text())
        r1 = d.get("r1") or []
        if len(r1) < 2:
            continue
        times = (d.get("_meta") or {}).get("times") or []
        m[n] = measure(r1, float(times[0]) if times else None)
    cut = {}
    for tag, (key, _) in TAGS.items():
        vals = sorted(v[key] for v in m.values() if (v["secs"] or key not in ("shifts_per_min", "speed", "time", "short")))
        if tag == "Wall-runs":
            cut[tag] = 1  # (rare: any at all)
        else:
            cut[tag] = vals[int(len(vals) * (1 - TOP))] if vals else math.inf
    tags = {}
    for n, v in m.items():
        got = []
        for tag, (key, _) in TAGS.items():
            if tag in ("Quick", "Long", "Fast", "Shifting") and not v["secs"]:
                continue
            # (counts tie a lot at the cut: strictly above it for those, so a tag stays near TOP)
            above = v[key] > cut[tag] if isinstance(cut[tag], int) and tag != "Wall-runs" else v[key] >= cut[tag]
            if above and (v[key] > 0 or tag == "Quick"):
                # (strength: how far past the cut, as a share of the cut, so tags can be ranked)
                strength = (v[key] - cut[tag]) / (abs(cut[tag]) or 1.0)
                got.append((strength, tag))
        if "Quick" in [t for _, t in got] and "Long" in [t for _, t in got]:
            got = [g for g in got if g[1] != "Long"]
        got.sort(reverse=True)
        tags[n] = [t for _, t in got[:MAX_TAGS]]
    about = {t: TAGS[t][1] for t in TAGS}
    OUT.write_text(json.dumps({"tags": tags, "about": about}, separators=(",", ":"), sort_keys=True) + "\n")
    # (the server's copy: a friend's 1v1 can pick a style, server/leaderboard/lib/match.js)
    (ROOT / "server/leaderboard/lib/city_tags.json").write_text(OUT.read_text())
    counts = {t: sum(1 for v in tags.values() if t in v) for t in TAGS}
    none = sum(1 for v in tags.values() if not v)
    print(f"{len(tags)} cities; tag counts {counts}; no tag {none}")
    print("cuts", {t: round(c, 2) if isinstance(c, float) else c for t, c in cut.items()})
    for n in [x for x in a.show.split(",") if x]:
        print(n, tags.get(n), m.get(n))


if __name__ == "__main__":
    main()
