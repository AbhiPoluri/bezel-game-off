"""Shift world placement (scripts/dims/shift_world.gd): add reactive scenery and landmarks to a built
city map, so something in view reacts on every shift (owner 2026-11-19: "if shifting changed the
environment more often it would be cool, not only for parkour and platforms, like environmental
objects and stuff").

    python3 -I tools/procgen/shift_props.py city_8131 city_8131_env

Reads data/maps/<src>.json and tests/<src>_routes.json, and writes data/maps/<dst>.json and
tests/<dst>_routes.json (the same routes: the route geometry is untouched). Everything placed is
scenery: ShiftWorld builds it without collision, so nothing can block the route or make a shortcut.

Placement:
- Roof props (fans, steam vents) go only on roofs no route touches, so a runner never passes
  through one.
- Facade props (shutters, sliding panels) go on window bays off the route's own faces.
- The coverage pass puts at least MIN_IN_VIEW props within VIEW m of every point along r1.
- Landmarks sit well off the route, where most of the line can see them: cranes on tall roofs, a
  rotor crown on the tallest tower, and a lift bridge between two roofs of equal height.
"""
import json
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
VIEW = 70.0         # m: a prop "in view" of a route point
FACE_IN_VIEW = 6    # facade props within VIEW m of every r1 sample
ROOF_IN_VIEW = 3    # roof props within VIEW + 20 m of every r1 sample
SAMPLE = 12.0       # m between r1 samples for the coverage pass
MAX_PROPS = 260     # a draw-call budget
ROOF_CLEAR = 10.0   # m: no route point this close (horizontally) to a roof prop's roof
FACE_CLEAR = 7.0    # m: facade props this far from the route at least


def dense(route, step=2.0):
    pts = []
    for a, b in zip(route, route[1:]):
        ax, ay, az = a[:3]
        bx, by, bz = b[:3]
        d = math.dist((ax, az), (bx, bz))
        n = max(1, int(d / step))
        for i in range(n):
            f = i / n
            pts.append((ax + (bx - ax) * f, ay + (by - ay) * f, az + (bz - az) * f))
    pts.append(tuple(route[-1][:3]))
    return pts


class Grid:
    def __init__(self, pts, cell=10.0):
        self.c = cell
        self.g = {}
        for p in pts:
            self.g.setdefault((int(p[0] // cell), int(p[2] // cell)), []).append(p)

    def near(self, x, z, r):
        c = self.c
        out = []
        for i in range(int((x - r) // c), int((x + r) // c) + 1):
            for j in range(int((z - r) // c), int((z + r) // c) + 1):
                out += self.g.get((i, j), [])
        return [p for p in out if math.dist((p[0], p[2]), (x, z)) <= r]

    def dist(self, x, z, cap=200.0):
        r = 10.0
        while r <= cap:
            ps = self.near(x, z, r)
            if ps:
                return min(math.dist((p[0], p[2]), (x, z)) for p in ps)
            r *= 2
        return cap


def main(src, dst, seed=1):
    cand_env = __import__("os").environ.get("BEZEL_ARCH_CAND") or None
    seed_src = src.replace(f"_{cand_env}", "_Cv3") if cand_env in ("C1", "C2", "C3", "C4") else src
    rng = random.Random(f"shift_props:{seed_src}:{seed}")
    m = json.loads((ROOT / f"data/maps/{src}.json").read_text())
    routes = json.loads((ROOT / f"tests/{src}_routes.json").read_text())
    rpts = [p for k, r in routes.items() if not k.startswith("_") for p in dense(r)]
    grid = Grid(rpts)
    blocks = [p for p in m["pieces"] if p.get("kind") == "block" and p["size"][1] >= 6.0
              and p["size"][0] >= 6.0 and p["size"][2] >= 6.0]
    wins = [p for p in m["pieces"] if p.get("kind") == "windows"]

    cands = []   # facade props: (x, z, spec)
    roofc = []   # roof props
    for b in blocks:
        x, y, z = b["pos"]
        top = y + b["size"][1] * 0.5
        half = max(b["size"][0], b["size"][2]) * 0.5
        d = grid.dist(x, z)
        if d < half + ROOF_CLEAR or d > 150:
            continue
        # No route point over this roof (within its footprint + margin, a few m above it).
        if any(abs(p[1] - top) < 6.0 for p in grid.near(x, z, half + 4.0)):
            continue
        yaw = float(b.get("rot", [0, 0, 0])[1])
        if rng.random() < 0.55:
            spec = {"t": "fan", "pos": [round(x, 2), round(top, 2), round(z, 2)], "yaw": yaw,
                    "d": round(min(3.2, min(b["size"][0], b["size"][2]) * 0.3), 2),
                    "seq": [0.0, 1.2, 2.6, 4.2]}   # spins up with the gear
        else:
            ph = rng.random() < 0.5
            spec = {"t": "vent", "pos": [round(x, 2), round(top, 2), round(z, 2)],
                    "h": round(rng.uniform(1.6, 2.6), 2), "seq": [1, 0, 1, 0] if ph else [0, 1, 0, 1]}
        roofc.append((x, z, spec))
    for w in wins:
        x, y, z = w["pos"]
        d = grid.dist(x, z)
        if d < FACE_CLEAR or d > 150:
            continue
        yaw = float(w.get("rot", [0, 0, 0])[1])
        cw, ch = w.get("cell", [3.4, 5.1])
        top_cell = y + w["size"][1] * 0.5 - ch * 0.5
        ph = rng.random() < 0.5
        if rng.random() < 0.6:
            spec = {"t": "shutter", "pos": [round(x, 2), round(top_cell, 2), round(z, 2)], "yaw": yaw,
                    "w": round(min(2.8, cw * 0.8), 2), "h": round(min(2.8, ch * 0.55), 2),
                    "seq": [1, 0, 1, 0] if ph else [0, 1, 0, 1]}
        else:
            spec = {"t": "panel", "pos": [round(x, 2), round(top_cell, 2), round(z, 2)], "yaw": yaw,
                    "w": round(cw * 0.8, 2), "h": round(ch * 0.7, 2), "slide": round(cw * 0.8, 2),
                    "seq": [0, 1, 0, 1] if ph else [1, 0, 1, 0]}
        cands.append((x, z, spec))

    # Coverage: at least FACE_IN_VIEW facade props and ROOF_IN_VIEW roof props within VIEW m of
    # every r1 sample, nearest first, so every stretch has both kinds reacting.
    r1 = dense(routes["r1"], SAMPLE)
    rng.shuffle(cands)
    rng.shuffle(roofc)

    def cover(pool, want, view, spread):
        used = []
        for (sx, _, sz) in r1:
            have = sum(1 for c in used if math.dist((c[0], c[1]), (sx, sz)) <= view)
            near = sorted((math.dist((c[0], c[1]), (sx, sz)), i) for i, c in enumerate(pool)
                          if math.dist((c[0], c[1]), (sx, sz)) <= view)
            for _, i in near:
                if have >= want:
                    break
                c = pool[i]
                if c in used or any(math.dist((c[0], c[1]), (u[0], u[1])) < spread for u in used):
                    continue
                used.append(c)
                have += 1
        short = sum(1 for (sx, _, sz) in r1
                    if sum(1 for c in used if math.dist((c[0], c[1]), (sx, sz)) <= view) < want)
        return used, short

    face, fshort = cover(cands, FACE_IN_VIEW, VIEW, 6.0)
    roof, rshort = cover(roofc, ROOF_IN_VIEW, VIEW + 20.0, 10.0)
    props = [c[2] for c in (face + roof)[:MAX_PROPS]]
    gaps = (fshort, rshort)

    # Landmarks: off the route, seen from most of it.
    tall = sorted(((b["pos"][1] + b["size"][1] * 0.5, b) for b in blocks), key=lambda t: -t[0])
    lms = []
    taken = []

    def free(x, z, r=40.0):
        return all(math.dist((x, z), t) > r for t in taken)

    for top, b in tall:     # the rotor crown on the tallest tower off the route
        x, _, z = b["pos"]
        if grid.dist(x, z) >= 35 and free(x, z):
            lms.append({"t": "crown", "pos": [round(x, 2), round(top, 2), round(z, 2)], "h": 20, "r": 8,
                        "seq": [0, 45, 90, 135], "twist": [0, 50, 0, 50], "rise": [0, 2.5, 0, 2.5]})
            taken.append((x, z))
            break
    cranes = 0
    for top, b in tall:     # two cranes on tall roofs, apart from each other
        x, _, z = b["pos"]
        if cranes < 2 and 40 <= grid.dist(x, z) <= 170 and free(x, z, 90.0):
            lms.append({"t": "crane", "pos": [round(x, 2), round(top, 2), round(z, 2)], "h": 34 + 6 * cranes,
                        "jib": 34, "seq": [0, 90, 180, 270] if cranes == 0 else [180, 90, 0, 270],
                        "trolley": [8, 22, 12, 26]})
            taken.append((x, z))
            cranes += 1
    best = None             # the lift bridge: two roofs of equal height 20-36 m apart, off the route
    for i, (ta, a) in enumerate(tall[:120]):
        for tb, b in tall[i + 1:120]:
            if abs(ta - tb) > 0.6:
                continue
            ax, _, az = a["pos"]
            bx, _, bz = b["pos"]
            d = math.dist((ax, az), (bx, bz))
            mx, mz = (ax + bx) * 0.5, (az + bz) * 0.5
            if 20 <= d <= 36 and grid.dist(mx, mz) >= 60 and grid.dist(ax, az) >= 50 and grid.dist(bx, bz) >= 50 \
                    and free(mx, mz):
                score = -abs(grid.dist(mx, mz) - 90)
                if best is None or score > best[0]:
                    best = (score, a, b, ta)
    if best:
        _, a, b, ta = best
        lms.append({"t": "lift", "pos": [round(a["pos"][0], 2), round(ta, 2), round(a["pos"][2], 2)],
                    "b": [round(b["pos"][0] - a["pos"][0], 2), 0, round(b["pos"][2] - a["pos"][2], 2)],
                    "h": 28, "seq": [0, 1, 0, 1]})

    m["shift_world"] = True
    m["shift_props"] = props
    m["shift_landmarks"] = lms
    m["name"] = m.get("name", src) + " (shift world)"
    (ROOT / f"data/maps/{dst}.json").write_text(json.dumps(m, separators=(",", ":")))
    (ROOT / f"tests/{dst}_routes.json").write_text(json.dumps(routes))
    kinds = {}
    for p in props:
        kinds[p["t"]] = kinds.get(p["t"], 0) + 1
    print(f"{dst}: {len(props)} props {kinds}, landmarks {[l['t'] for l in lms]}, "
          f"r1 samples short (facade, roof): {gaps} of {len(r1)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
