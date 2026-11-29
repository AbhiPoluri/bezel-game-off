"""Add a city-wide gear layer to a built city map from the route bot's own runs (owner 2026-11-19:
"too much empty running with gear mechanic here and there"; "rebuild for the ranges using purple and
yellow in similar sections").

    python3 -I tools/procgen/gear_layer.py city_8131_env qa/out/rbt.json [--max 24]

Reads the score file of a frame-stepped ace run of every route (SCORE_POLICIES="" score_test),
finds the roofs each route runs on and the gear the ace is in there, and makes the roofs that
every route crosses in ONE gear solid only in that gear: Drift (yellow) where the line is slower
(after climbs, into turns), Rush (purple) where it runs flat out. The routes don't change: the ace
was already in that gear on them, so the line still works, and a runner in the wrong gear falls.

Left alone: set-piece zones (near a morph or the flow-cap zone), the start and goal roofs, roofs
the routes touch for under MIN_SAMPLES samples, and roofs crossed in more than one gear.
"""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIN_SAMPLES = 12      # floor samples (score traces are ~every 0.05 s) on a roof before it counts
PIECE_CLEAR = 30.0    # m from any set-piece morph
TOP_TOL = 0.6         # m: a sample is on a roof if it is this close to its top


def on_top(b, x, y, z):
    px, py, pz = b["pos"]
    sx, sy, sz = b["size"]
    top = py + sy * 0.5
    if abs(y - top) > TOP_TOL:
        return False
    a = -math.radians(float(b.get("rot", [0, 0, 0])[1]))
    dx, dz = x - px, z - pz
    lx = dx * math.cos(a) + dz * math.sin(a)
    lz = -dx * math.sin(a) + dz * math.cos(a)
    return abs(lx) <= sx * 0.5 + 0.2 and abs(lz) <= sz * 0.5 + 0.2


def near_body(b, x, y, z, pad=0.9):
    """A point at or just outside a block's sides (or over it), between its foot and 1.5 m over its top."""
    px, py, pz = b["pos"]
    sx, sy, sz = b["size"]
    if not (py - sy * 0.5 - 0.5 <= y <= py + sy * 0.5 + 1.5):
        return False
    a = -math.radians(float(b.get("rot", [0, 0, 0])[1]))
    dx, dz = x - px, z - pz
    lx = dx * math.cos(a) + dz * math.sin(a)
    lz = -dx * math.sin(a) + dz * math.cos(a)
    return abs(lx) <= sx * 0.5 + pad and abs(lz) <= sz * 0.5 + pad


def main(name, score_path, cap=24, min_samples=MIN_SAMPLES, slack=0.0):
    mp = ROOT / f"data/maps/{name}.json"
    m = json.loads(mp.read_text())
    sc = json.loads((ROOT / score_path).read_text())
    # ("nogear": a street's floor, its sidewalks, its plates: never taken away, nyc_build.py)
    blocks = [p for p in m["pieces"] if p.get("kind") == "block" and "size" in p and p.get("band", -1) == -1
              and not p.get("nogear")]
    cells = {}
    for b in blocks:
        cells.setdefault((int(b["pos"][0] // 40), int(b["pos"][2] // 40)), []).append(b)
    zones = [mo["poses"]["0"]["pos"] for mo in m.get("gear_config", {}).get("morphs", [])]
    caps = m.get("gear_config", {}).get("flow_band_cap_zones", [])
    use = {}   # block id -> {route: {dim: n}}
    touch = {}  # block id -> dims it was touched in off the floor (walls)
    ends = set()
    for rname, r in sc["routes"].items():
        tr = r.get("trace", [])
        if not r.get("done"):
            sys.exit(f"{rname} did not finish: measure a clean run first")
        for i, s in enumerate(tr):
            x, y, z = s["x"], s["y"], s["z"]
            if not s.get("fl"):
                # Off the floor (a climb, a wall-run, a jump past an edge): note any block this
                # touches, in whatever gear it's in, so a gear-only body never loses a wall the
                # line needs in another gear.
                cx, cz = int(x // 40), int(z // 40)
                for dx in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for b in cells.get((cx + dx, cz + dz), []):
                            if near_body(b, x, y, z):
                                touch.setdefault(b["id"], set()).add(s["dim"])
                continue
            cx, cz = int(x // 40), int(z // 40)
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for b in cells.get((cx + dx, cz + dz), []):
                        if on_top(b, x, y, z):
                            use.setdefault(b["id"], {}).setdefault(rname, {})
                            d = use[b["id"]][rname]
                            d[s["dim"]] = d.get(s["dim"], 0) + 1
                            if i < 40 or i > len(tr) - 40:
                                ends.add(b["id"])
    by_id = {b["id"]: b for b in blocks}
    pick = {1: [], 2: []}
    for bid, per in use.items():
        if bid in ends:
            continue
        b = by_id[bid]
        if any(math.dist((b["pos"][0], b["pos"][2]), (z[0], z[2])) < PIECE_CLEAR for z in zones):
            continue
        if any(c[0] - 10 <= b["pos"][0] <= c[3] + 10 and c[2] - 10 <= b["pos"][2] <= c[5] + 10 for c in caps):
            continue
        dims = set()
        n = 0
        for rname, d in per.items():
            dims |= set(d)
            n += sum(d.values())
        if len(dims) != 1 or n < min_samples:
            continue
        g = dims.pop()
        if touch.get(bid, {g}) - {g}:
            continue
        if g in (1, 2):
            pick[g].append((n, bid))
    # Balance: as many yellow as purple (the owner's "similar sections"), the most-run roofs first.
    # The map's own gear bodies count toward their gear's share.
    have = {g: sum(1 for p in m["pieces"] if p.get("band", -1) == g) for g in (1, 2)}
    want = {g: len(pick[g]) for g in (1, 2)}
    total = {g: have[g] + want[g] for g in (1, 2)}
    level = min(total[1], total[2], cap // 2 + max(have.values()))
    # (slack: a share of the total either gear may run over the other, for a second pass that fills
    # a gap where only one gear's roofs are on offer: "similar", not equal)
    extra = int(slack * (total[1] + total[2]) / 2)
    want = {g: max(0, min(len(pick[g]), level + extra - have[g])) for g in (1, 2)}
    chosen = {}
    for g in (1, 2):
        for n, bid in sorted(pick[g], reverse=True)[:want[g]]:
            chosen[bid] = g
    k = want
    for p in m["pieces"]:
        if p["id"] in chosen:
            p["band"] = chosen[p["id"]]
    mp.write_text(json.dumps(m, separators=(",", ":")))
    print(f"{name}: candidates drift {len(pick[1])} rush {len(pick[2])}; already drift {have[1]} rush {have[2]}; "
          f"set {k[1]} drift + {k[2]} rush roofs gear-only")
    return chosen


if __name__ == "__main__":
    cap = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 24
    main(sys.argv[1], sys.argv[2], cap)
