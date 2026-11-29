"""Every city's route lines for the shipped game: data/route_lines.json.gz.

The bot's route files (tests/<map>_routes.json) don't ship (export_presets excludes tests/), but
the city's lamps hang over the main line and keep clear of every line (scripts/world/ambience.gd).
Per map: {"m": main line r1, "s": the safe line r_safe}, each flat [x, y, z, ...] points at least
4 m apart, to 0.1 m.   python3 -I tools/procgen/route_lines.py
"""
import gzip
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def thin(line):
    pts, last = [], None
    for w in line:
        if not isinstance(w, list) or len(w) < 3:
            continue
        v = (round(w[0], 1), round(w[1], 1), round(w[2], 1))
        if last is None or math.dist(v, last) >= 4.0:
            pts.append(v)
            last = v
    return [c for v in pts for c in v]


def main():
    routes = json.load(open(os.path.join(ROOT, "data/routes.json")))
    rs = routes if isinstance(routes, list) else routes.get("routes", [])
    out = {}
    for r in rs:
        p = r.get("path", "")
        if "/city_" not in p:
            continue
        base = os.path.basename(p).replace(".json", "")
        f = os.path.join(ROOT, "tests", base + "_routes.json")
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        e = {}
        for k, key in (("m", "r1"), ("s", "r_safe")):
            if isinstance(d.get(key), list):
                e[k] = thin(d[key])
        if e:
            out[base] = e
    raw = json.dumps(out, separators=(",", ":")).encode()
    dst = os.path.join(ROOT, "data/route_lines.json.gz")
    with open(dst, "wb") as fh:
        fh.write(gzip.compress(raw, 9, mtime=0))
    print(f"{len(out)} maps -> {dst} ({os.path.getsize(dst) // 1024} KB)")


if __name__ == "__main__":
    main()
