"""Blend the set-piece strips into their city (owner 2026-11-19, after playing Gear City 8139: "i can
really notice the set pieces super easily, that's kind of a deal breaker"; what gives them away:
"abrupt start and end, too centred on the line"; "really easy to notice once you play once").

    python3 -I tools/procgen/blend_strips.py city_8139_gear city_8139_blend

Measured on 8139 / 8131: a strip stands in a cleared corridor (its void lot plus a 10 m margin). On
the strips the nearest building beside the line is 12-16 m off and about 4 stand within 30 m; on
the city stretches 6-9 m and about 10. So the line runs down the middle of an empty runway and the
runway announces the piece.

This pass fills the corridor with towers like the city's own: city-sized footprints, 3-6 m alleys,
black window grids, standing from the street (nothing floats). It changes nothing the runner stands
on, and nothing it adds can be reached:
- every tower keeps CLEAR_ROUTE m (horizontally) off every route (r1, r_safe, every r1_no<k>), every
  pose of every moving piece and every strip block;
- its roof stands at least OVER m over every route point within 25 m, so it is no climb, vault or
  jump; and no route point within 40 m stands above it, so it is no drop either;
- it keeps clear of the shift-world landmarks (a crane's jib swings 34 m).

Writes data/maps/<dst>.json and tests/<dst>_routes.json (the routes unchanged).
"""
import json
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEBUG = bool(__import__('os').environ.get('BLEND_DEBUG'))
sys.path.insert(0, str(ROOT / "tools/procgen"))

AIR_CLEAR = 7.0      # m from the line where it's in the air or by a moving piece (no wall-run past it)
CLEAR_ROUTE = 5.0    # m from any route, horizontally
CLEAR_STRIP = 3.0    # m from any strip block (an alley, not a wall-run)
CLEAR_CITY = 2.5     # m from a city block
CLEAR_MORPH = 4.0    # m from any pose of a moving piece
OVER = 7.0           # m a tower's roof stands over the line near it, at least
NEAR = 9.0           # m: the nearest building beside the line, at most
WANT = 9             # buildings beside the line (top over the line - 6 m, within 30 m), like the city's ~10
RUNIN_MIN = 20     # m of r1 on a strip block that make it a run-in
RUNIN_END = 10.0   # m a tower keeps off either end of a run-in
TAPER = 40.0         # m of line either side of a strip stretch dressed as well
STEP = 6.0           # m between strip samples


def span(q):
    """A piece's footprint (x0, z0, x1, z1, top) or None."""
    k = q["kind"]
    if k == "block" and len(q.get("size", [])) == 3:
        a = math.radians(float((q.get("rot") or [0, 0, 0])[1]))
        ca, sa = abs(math.cos(a)), abs(math.sin(a))
        hx = ca * q["size"][0] / 2 + sa * q["size"][2] / 2     # the turned block's bounding box
        hz = sa * q["size"][0] / 2 + ca * q["size"][2] / 2
        return (q["pos"][0] - hx, q["pos"][2] - hz, q["pos"][0] + hx, q["pos"][2] + hz,
                q["pos"][1] + q["size"][1] / 2)
    if k == "extrude":
        # an outline in the piece's x-y plane, extruded `depth` m back along its -z
        xs = [a for a, _ in q["profile"]]
        ys = [b for _, b in q["profile"]]
        dep = q.get("depth", 1.0)
        a = math.radians(float((q.get("rot") or [0, 0, 0])[1]))
        ca, sa = math.cos(a), math.sin(a)
        cs = [(lx * ca + lz * sa, -lx * sa + lz * ca) for lx in (min(xs), max(xs)) for lz in (0.0, -dep)]
        return (q["pos"][0] + min(c[0] for c in cs), q["pos"][2] + min(c[1] for c in cs),
                q["pos"][0] + max(c[0] for c in cs), q["pos"][2] + max(c[1] for c in cs), q["pos"][1] + max(ys))
    if k == "cyl":
        r = q.get("radius", q.get("r", 1.0))
        h = q.get("height", 2.0)
        return (q["pos"][0] - r, q["pos"][2] - r, q["pos"][0] + r, q["pos"][2] + r, q["pos"][1] + h / 2)
    return None


def rdist(a, b):
    """Gap between two rects (x0, z0, x1, z1)."""
    return math.hypot(max(a[0] - b[2], 0.0, b[0] - a[2]), max(a[1] - b[3], 0.0, b[1] - a[3]))


def pdist(r, x, z):
    return math.hypot(max(r[0] - x, 0.0, x - r[2]), max(r[1] - z, 0.0, z - r[3]))


class Grid:
    def __init__(self, cell=20.0):
        self.c, self.g = cell, {}

    def add(self, rect, item):
        c = self.c
        for i in range(int(rect[0] // c), int(rect[2] // c) + 1):
            for j in range(int(rect[1] // c), int(rect[3] // c) + 1):
                self.g.setdefault((i, j), []).append(item)

    def near(self, rect, pad):
        c, seen, out = self.c, set(), []
        for i in range(int((rect[0] - pad) // c), int((rect[2] + pad) // c) + 1):
            for j in range(int((rect[1] - pad) // c), int((rect[3] + pad) // c) + 1):
                for it in self.g.get((i, j), []):
                    if id(it) not in seen:
                        seen.add(id(it))
                        out.append(it)
        return out


def strip_tail(routes):
    import strips as STR
    if "strip_tail" in routes["_meta"]:
        return routes["_meta"]["strip_tail"]
    n = 0
    for s in routes["_meta"].get("strips", []):
        S = STR.assemble(s.split(":", 1)[1].split("+"))
        n += sum(1 for P in S["parts"] for q in P["pcs"] if q["kind"] != "trigger")
    return n


def dense(route, step=1.0):
    pts = []
    for a, b in zip(route, route[1:]):
        n = max(1, int(math.dist(a[:3], b[:3]) / step))
        for i in range(n):
            f = i / n
            pts.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f))
    pts.append(tuple(route[-1][:3]))
    return pts


def main(src, dst, seed=1):
    cand_env = __import__("os").environ.get("BEZEL_ARCH_CAND") or None
    seed_src = src.replace(f"_{cand_env}", "_Cv3") if cand_env in ("C1", "C2", "C3", "C4") else src
    rng = random.Random(f"blend:{seed_src}:{seed}")
    m = json.loads((ROOT / f"data/maps/{src}.json").read_text())
    routes = json.loads((ROOT / f"tests/{src}_routes.json").read_text())
    P = m["pieces"]
    n0 = len(P) - strip_tail(routes)
    deep = min(q["pos"][1] - q["size"][1] / 2 for q in P if q["kind"] == "block" and len(q.get("size", [])) == 3)

    obst = Grid()
    strip_rects, city_rects = [], []
    for i, q in enumerate(P):
        s = span(q)
        if s is None or s[4] < deep + 1.0:
            continue
        (strip_rects if i >= n0 else city_rects).append(s)
        obst.add(s, ("S" if i >= n0 else "C", s))
    # every route, every metre: where a body goes
    rpts = [p for k, r in routes.items() if not k.startswith("_") for p in dense(r)]
    rgrid = Grid(10.0)
    for p in rpts:
        rgrid.add((p[0], p[2], p[0], p[2]), p)
    # where the line is in the air (a jump, a drop, a climb) or by a moving piece: no tower within
    # AIR_CLEAR m of it, so no wall stands where a wall-run could carry a runner past a gap or a
    # piece (the towers are for looking at)
    agrid = Grid(10.0)
    mpos = [pz["pos"] for mo in m.get("gear_config", {}).get("morphs", []) for pz in mo["poses"].values()]
    for k, r in routes.items():
        if k.startswith("_"):
            continue
        for a, b in zip(r, r[1:]):
            air = a[3].get("jump") or b[3].get("jump") or a[3].get("climb") or b[3].get("climb") or abs(a[1] - b[1]) > 1.0
            for p in dense([a, b], 1.0):
                if air or any(math.dist((p[0], p[2]), (q[0], q[2])) < 12.0 for q in mpos):
                    agrid.add((p[0], p[2], p[0], p[2]), p)
    morph_rects = []
    for mo in m.get("gear_config", {}).get("morphs", []):
        h = max(mo.get("size", [2, 2, 2])) / 2 + 1.0
        for pz in mo["poses"].values():
            x, _, z = pz["pos"]
            morph_rects.append((x - h, z - h, x + h, z + h))
    lm = [(l["pos"][0], l["pos"][2], 42.0 if l["t"] == "crane" else 14.0) for l in m.get("shift_landmarks", [])
          if l["t"] in ("crane", "crown")]
    for l in m.get("shift_landmarks", []):
        if l["t"] == "lift":
            ax, az = l["pos"][0], l["pos"][2]
            lm.append((ax + l["b"][0] / 2, az + l["b"][2] / 2, math.hypot(l["b"][0], l["b"][2]) / 2 + 8.0))

    # where the line runs on a strip: r1 samples on a strip block's roof
    def on_strip(x, y, z):
        return any(pdist(s, x, z) < 0.3 and abs(s[4] - y) < 1.2 for t, s in obst.near((x, z, x, z), 1.0) if t == "S")
    allp = dense(routes["r1"], STEP)
    hit = [i for i, p in enumerate(allp) if on_strip(*p)]
    # and TAPER m of the line either side of each strip stretch (its entry and exit lots, the
    # city's run-up): the enclosure starts before the piece, so nothing switches on at its lip
    k = int(TAPER / STEP)
    keep = sorted({j for i in hit for j in range(max(0, i - k), min(len(allp), i + k + 1))})
    samples = [allp[j] for j in keep]

    # the city's own window styles and block tones, to copy
    wins = [q for q in P[:n0] if q["kind"] == "windows"]
    # (the denser styles: a sparse grid on a tower this close reads as a blank wall)
    dense_wins = [q for q in wins if q.get("cell", [9, 9])[0] <= 3.0]
    tones = [q["tone"] for q in P[:n0] if q["kind"] == "block" and "tone" in q] or [None]

    placed = []
    why = {}

    def beside(x, y, z):
        """Buildings beside the line here (distinct footprints standing over its feet - 6 m, within
        30 m); 0 until one stands within NEAR m (the city's median is 6-9 m)."""
        seen, dmin = set(), 99.0
        for t, s in obst.near((x, z, x, z), 30.0):
            d = pdist(s, x, z)
            if t != "S" and s[4] > y - 6.0 and 0.5 < d < 30.0:
                seen.add(tuple(round(v) for v in s[:4]))
                dmin = min(dmin, d)
        return len(seen) if dmin <= NEAR else 0

    # The run-in roofs: strip blocks the line runs along for RUNIN_MIN m or more. A tower may rise
    # from a run-in's side (a wall beside a flat runway gives nothing to skip), but not within
    # RUNIN_END m of either end, so no wall reaches past a lip, along a gap or beside a contraption.
    on = {}
    for (x, y, z) in dense(routes["r1"], 1.0):
        for t, s in obst.near((x, z, x, z), 1.0):
            if t == "S" and pdist(s, x, z) < 0.3 and abs(s[4] - y) < 1.2:
                on[s] = on.get(s, 0) + 1
    runins = {s for s, n in on.items() if n >= RUNIN_MIN}

    def side_of_runin(rect, s):
        if s not in runins:
            return False
        if s[2] - s[0] >= s[3] - s[1]:      # runs along x
            return s[0] + RUNIN_END <= rect[0] and rect[2] <= s[2] - RUNIN_END
        return s[1] + RUNIN_END <= rect[1] and rect[3] <= s[3] - RUNIN_END

    def ok(rect, top=None):
        for t, s in obst.near(rect, CLEAR_STRIP + 0.1):
            if t == "S" and side_of_runin(rect, s):
                continue
            if t == "C" and top is not None and s[4] < top - 3.0:
                continue        # the low city's clutter: the tower stands over it, swallowing it
            if rdist(rect, s) < (CLEAR_STRIP if t == "S" else CLEAR_CITY if t == "C" else rng.uniform(3.0, 6.0)):
                why[t] = why.get(t, 0) + 1
                if t == "S" and DEBUG and 150 < rect[0] < 200 and 415 < rect[1] < 440:
                    print("S-reject", rect, s, s in runins)
                return False
        if any(rdist(rect, r) < CLEAR_MORPH for r in morph_rects):
            why["morph"] = why.get("morph", 0) + 1
            return False
        cx, cz = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
        if any(math.dist((cx, cz), (lx, lz)) < lr + max(rect[2] - rect[0], rect[3] - rect[1]) / 2 for lx, lz, lr in lm):
            return False
        if any(pdist(rect, p[0], p[2]) < AIR_CLEAR for p in agrid.near(rect, AIR_CLEAR)):
            why["air"] = why.get("air", 0) + 1
            return False
        near = [p for p in rgrid.near(rect, 40.0)]
        if any(pdist(rect, p[0], p[2]) < CLEAR_ROUTE for p in near):
            why["route"] = why.get("route", 0) + 1
            return False
        return True

    def height(rect):
        near = [p for p in rgrid.near(rect, 40.0) if pdist(rect, p[0], p[2]) < 40.0]
        hi25 = max((p[1] for p in near if pdist(rect, p[0], p[2]) < 25.0), default=None)
        hi40 = max((p[1] for p in near), default=None)
        if hi25 is None:
            return None
        lo = max(hi25 + OVER, (hi40 or hi25) + 2.0)
        return round(lo + rng.choice([0.0, 2.0, 5.0, 9.0, 14.0, 20.0, 28.0]), 1)

    # 1. The corridor is not empty: it holds the low city (its roofs 20-30 m under the line). Raise
    #    those blocks into towers first, nearest first (their footprints are the city's own).
    raised = []
    roof_props = {}
    for sp in m.get("shift_props", []):
        if sp["t"] in ("fan", "vent"):
            roof_props.setdefault((round(sp["pos"][0], 1), round(sp["pos"][2], 1)), []).append(sp)
    cand = []
    for i, q in enumerate(P[:n0]):
        if q["kind"] != "block" or len(q.get("size", [])) != 3 or q.get("band", -1) != -1:
            continue
        s = span(q)
        if s is None or min(q["size"][0], q["size"][2]) < 6.0:
            continue
        dmin = min((pdist(s, x, z) for (x, _, z) in samples), default=99.0)
        if dmin <= 32.0:
            cand.append((dmin, i, s))
    # only the top mass of a building: a block with another over its footprint is a storey or a
    # deck under it (raising it alone would push it through what stands on it)
    def covered(i, s):
        for t, o in obst.near(s[:4], 0.0):
            if o is s or o[4] <= s[4] + 0.2:
                continue
            if min(s[2], o[2]) - max(s[0], o[0]) > 0.5 and min(s[3], o[3]) - max(s[1], o[1]) > 0.5:
                return True
        return False
    cand = [c for c in cand if not covered(c[1], c[2])]
    for dmin, i, s in sorted(cand):
        x, z = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
        near_s = [p for p in samples if pdist(s, p[0], p[2]) < 30.0]
        if near_s and all(beside(*p) >= WANT for p in near_s):
            continue
        rect = s[:4]
        if any(rdist(rect, t[1]) < CLEAR_STRIP for t in obst.near(rect, CLEAR_STRIP + 0.1) if t[0] == "S"):
            continue
        if any(rdist(rect, r) < CLEAR_MORPH for r in morph_rects):
            continue
        if any(math.dist((x, z), (lx, lz)) < lr + max(s[2] - s[0], s[3] - s[1]) / 2 for lx, lz, lr in lm):
            continue
        if any(pdist(rect, p[0], p[2]) < CLEAR_ROUTE for p in rgrid.near(rect, CLEAR_ROUTE + 1)):
            continue
        if any(pdist(rect, p[0], p[2]) < AIR_CLEAR for p in agrid.near(rect, AIR_CLEAR)):
            continue
        top = height(rect)
        if top is None or top <= s[4] + 4.0:
            continue
        q = P[i]
        bot = q["pos"][1] - q["size"][1] / 2
        old_top = s[4]
        q["size"][1] = round(top - bot, 3)
        q["pos"][1] = round((top + bot) / 2, 3)
        raised.append((q, old_top, top))
        obst.add(rect + (top,), ("N", rect + (top,)))
        for sp in roof_props.get((round(q["pos"][0], 1), round(q["pos"][2], 1)), []):
            if abs(sp["pos"][1] - old_top) < 0.5:
                sp["pos"][1] = round(top, 2)

    tries = 0
    for (sx, sy, sz) in samples:
        if beside(sx, sy, sz) >= WANT:
            continue
        # the line's heading here: from the nearest r1 points
        nb = sorted(rgrid.near((sx, sz, sx, sz), 6.0), key=lambda p: math.dist((p[0], p[2]), (sx, sz)))
        far = [p for p in nb if math.dist((p[0], p[2]), (sx, sz)) > 2.0]
        hx, hz = ((far[0][0] - sx), (far[0][2] - sz)) if far else (0.0, 1.0)
        along_x = abs(hx) >= abs(hz)
        for _ in range(40):
            if beside(sx, sy, sz) >= WANT:
                break
            tries += 1
            side = rng.choice((-1, 1))
            w = rng.uniform(8.0, 18.0)          # along the line
            d = rng.uniform(8.0, 16.0)          # across
            off = rng.uniform(CLEAR_ROUTE, 26.0)        # its near face this far off the sample, across
            slide = rng.uniform(-12.0, 12.0)
            if along_x:
                cx, cz = sx + slide, sz + side * (off + d / 2)
                rect = (cx - w / 2, cz - d / 2, cx + w / 2, cz + d / 2)
            else:
                cx, cz = sx + side * (off + d / 2), sz + slide
                rect = (cx - d / 2, cz - w / 2, cx + d / 2, cz + w / 2)
            rect = tuple(round(v, 2) for v in rect)
            top = height(rect)
            if top is None or not ok(rect, top):
                continue
            placed.append((rect, top))
            obst.add(rect + (top,), ("N", rect + (top,)))

    # 3. The wide run-ins (the Sump's and the Points' plazas: 30-50 m of flat roof with the line
    #    down one side): a grid scan of each for towers on the part no route crosses, so the plaza
    #    reads as a roof among buildings, not a stage.
    for sl in sorted(runins, key=lambda t: -(t[2] - t[0]) * (t[3] - t[1])):
        along_x = sl[2] - sl[0] >= sl[3] - sl[1]
        a0, a1 = (sl[0], sl[2]) if along_x else (sl[1], sl[3])
        l0, l1 = (sl[1], sl[3]) if along_x else (sl[0], sl[2])
        if l1 - l0 < 16.0:
            continue
        for w, d in ((14.0, 12.0), (11.0, 10.0), (9.0, 8.0)):
            a = a0 + RUNIN_END
            while a + w <= a1 - RUNIN_END:
                l = l0 - 6.0
                while l + d <= l1 + 6.0:
                    rect = (a, l, a + w, l + d) if along_x else (l, a, l + d, a + w)
                    top = height(rect)
                    if top is not None and ok(rect, top):
                        placed.append((rect, top))
                        obst.add(rect + (top,), ("N", rect + (top,)))
                    l += 3.0
                a += 3.0

    nid = [int(m.get("next_id", len(P) + 1))]
    new = []     # (inserted before the strips' pieces: the strips stay the map's tail, as city_build left them)

    def windows(cx, cz, sx, sz, yaw, lo, top):
        """Black window grids on a block's four faces (centre, size, yaw), from lo to 1.5 m under top."""
        if not wins:
            return
        st = rng.choice(dense_wins or wins)
        hi = top - 1.5
        lo = max(lo, hi - 75.0)      # (down past the line: a tower beside it is seen from its foot up)
        if hi - lo < 3.0:
            return
        a = math.radians(yaw)
        ca, sa = math.cos(a), math.sin(a)
        for (lx, lz), fy, L in (((0.0, sz / 2), 0.0, sx), ((0.0, -sz / 2), 180.0, sx),
                                ((sx / 2, 0.0), 90.0, sz), ((-sx / 2, 0.0), -90.0, sz)):
            if L < 4.0:
                continue
            wx, wz = cx + lx * ca + lz * sa, cz - lx * sa + lz * ca
            new.append({"id": f"p{nid[0]}", "kind": "windows", "pos": [round(wx, 3), round((lo + hi) / 2, 3), round(wz, 3)],
                      "size": [round(L - 2.0, 2), round(hi - lo, 2)], "rot": [0.0, round(yaw + fy, 3), 0.0], "cell": st["cell"],
                      "win": st["win"], "lit": 0.0, "seed": rng.randrange(1 << 30)})
            nid[0] += 1

    cand = __import__("os").environ.get("BEZEL_ARCH_CAND") or None
    cand_mod = __import__("arch_candidates") if cand else None
    cand_key = "Cv3" if cand in ("C1", "C2", "C3", "C4") else cand
    cand_rng = random.Random(f"blend_cand:{seed_src}:{cand_key}:{seed}") if cand else None
    for rect, top in placed:
        x0, z0, x1, z1 = rect
        t = rng.choice(tones)
        if cand:
            cand_mod.build_blend_tower(cand, new, nid, rect, deep, top, t, cand_rng)
            continue
        b = {"id": f"p{nid[0]}", "kind": "block", "pos": [round((x0 + x1) / 2, 3), round((top + deep) / 2, 3), round((z0 + z1) / 2, 3)],
             "size": [round(x1 - x0, 3), round(top - deep, 3), round(z1 - z0, 3)], "rot": [0.0, 0.0, 0.0], "band": -1,
             "surface": "concrete"}
        if t is not None:
            b["tone"] = t
        new.append(b)
        nid[0] += 1
        windows((x0 + x1) / 2, (z0 + z1) / 2, x1 - x0, z1 - z0, 0.0, deep, top)
    for q, old_top, top in raised:
        windows(q["pos"][0], q["pos"][2], q["size"][0], q["size"][2], float((q.get("rot") or [0, 0, 0])[1]), old_top, top)
    P[n0:n0] = new
    m["next_id"] = nid[0]
    m["name"] = m.get("name", src).replace(" (shift world)", "") + " (blended)"
    (ROOT / f"data/maps/{dst}.json").write_text(json.dumps(m, separators=(",", ":")))
    (ROOT / f"tests/{dst}_routes.json").write_text(json.dumps(routes))
    print("rejected:", why)
    after = [beside(*p) for p in samples]
    short = sum(1 for v in after if v < WANT)
    print(f"{dst}: {len(raised)} city blocks raised, {len(placed)} towers over {len(samples)} strip samples ({tries} tries); "
          f"beside-the-line median {sorted(after)[len(after) // 2] if after else 0}, short of {WANT}: {short}")
    return placed


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
