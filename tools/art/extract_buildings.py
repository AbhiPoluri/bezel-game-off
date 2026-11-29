"""Recover a map's buildings from its blocks (style-agnostic: any art kit can build on the output).

    python3 -I tools/art/extract_buildings.py data/maps/city_8148_gear.json out.json [--png top.png]
        [--routes tests/city_8148_gear_routes.json]

A generated city is drawn as stacks of plain blocks ("kind": "block"); a building's blocks share a
"tone" (its concrete's value) and, mostly, a yaw. Buildings are recovered by union-find over the
city blocks (band -1, the replaced surfaces) that share a tone and touch (an oriented-box test,
grown by 5 cm), so two neighbours that happen to share a tone stay apart unless they really meet.

Every block is classified by shape, the vocabulary an art kit dresses:
    mass    a building volume (both plan sides >= 1.5 m, height >= 1.5 m): facades, roofs
    slab    flat and wide (< 1.5 m tall): roof caps, floor plates, oversailing cornices
    wall    thin (< 0.7 m) and >= 0.7 m tall: parapets, screens
    rail    thin and low: rails, kerbs, beams
    post    thin both ways and taller than wide: columns, uprights
    nub     thin both ways and squat
    tilted  pitched or rolled: braces, ramps
    other   anything else (thick columns and the like)

Output (JSON): {"map", "cell", "buildings": [{"id", "tone", "yaw", "origin" [x, z] (local frame's
origin, world), "rect" [x0, z0, x1, z1] (local footprint of the mass blocks), "base", "height" (world
y of its lowest bottom / highest top), "levels" [distinct top heights of walkable tops], "parts":
[{"id", "cls", "pos", "size", "rot", "top", "route_d"}]}], "routes": {"segments": n}}.
"route_d": the block's distance (m) to the nearest route waypoint segment, when --routes is given
(every route in the file but "_meta"), so a kit can keep ornament off the lines.
"""
import json
import math
import sys
from collections import defaultdict

SURF_DEFAULT = ("concrete",)


def euler_basis(rot_deg):
    """Godot's Basis.from_euler (order YXZ: R = Ry * Rx * Rz), degrees in, 3x3 rows out."""
    x, y, z = (math.radians(a) for a in rot_deg)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    Ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    Rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return mat_mul(mat_mul(Ry, Rx), Rz)


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def axes(basis):
    """The box's three local axes as world vectors (columns of the basis)."""
    return [(basis[0][j], basis[1][j], basis[2][j]) for j in range(3)]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def obb_touch(A, B, grow=0.05):
    """Separating-axis test for two oriented boxes ({"c", "ax", "h"}), each grown by `grow`."""
    d = (B["c"][0] - A["c"][0], B["c"][1] - A["c"][1], B["c"][2] - A["c"][2])
    tests = list(A["ax"]) + list(B["ax"])
    for a in A["ax"]:
        for b in B["ax"]:
            c = cross(a, b)
            if dot(c, c) > 1e-8:
                tests.append(c)
    for L in tests:
        ra = sum(abs(dot(L, A["ax"][i])) * (A["h"][i] + grow) for i in range(3))
        rb = sum(abs(dot(L, B["ax"][i])) * (B["h"][i] + grow) for i in range(3))
        if abs(dot(L, d)) > ra + rb:
            return False
    return True


def classify(size, rot):
    x, y, z = size
    a, b = sorted((x, z))
    if abs(rot[0]) > 0.01 or abs(rot[2]) > 0.01:
        return "tilted"
    if a >= 1.5 and y >= 1.5:
        return "mass"
    if a < 0.7 and b < 0.7:
        return "post" if y > a else "nub"
    if a < 0.7:
        return "wall" if y >= 0.7 else "rail"
    if y < 1.5:
        return "slab"
    return "other"


def seg_dist(p, a, b):
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ap = (p[0] - a[0], p[1] - a[1], p[2] - a[2])
    L = dot(ab, ab)
    t = 0.0 if L < 1e-9 else max(0.0, min(1.0, dot(ap, ab) / L))
    q = (a[0] + ab[0] * t - p[0], a[1] + ab[1] * t - p[1], a[2] + ab[2] * t - p[2])
    return math.sqrt(dot(q, q))


def box_seg_dist(box, a, b, steps=None):
    """Distance from a route segment to an oriented box (sampled along the segment, exact per sample)."""
    n = steps or max(2, int(math.dist(a, b) / 0.5) + 1)
    best = 1e9
    for i in range(n + 1):
        t = i / n
        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
        d = (p[0] - box["c"][0], p[1] - box["c"][1], p[2] - box["c"][2])
        out = 0.0
        for i2 in range(3):
            e = abs(dot(d, box["ax"][i2])) - box["h"][i2]
            if e > 0:
                out += e * e
        best = min(best, math.sqrt(out))
        if best == 0.0:
            break
    return best


def load_segments(path):
    r = json.load(open(path))
    segs = set()
    for k, v in r.items():
        if k.startswith("_") or not isinstance(v, list):
            continue
        for i in range(len(v) - 1):
            a = tuple(round(float(c), 3) for c in v[i][:3])
            b = tuple(round(float(c), 3) for c in v[i + 1][:3])
            if a != b:
                segs.add((a, b))
    return sorted(segs)


def extract(m, routes=None, kinds_surface=SURF_DEFAULT, cell=96.0):
    pieces = m.get("pieces", [])
    blocks = []
    for p in pieces:
        if p.get("kind") != "block" or int(p.get("band", -1)) != -1:
            continue
        if p.get("surface", "concrete") not in kinds_surface:
            continue
        size = [float(c) for c in p.get("size", [1, 1, 1])]
        rot = [float(c) for c in p.get("rot", [0, 0, 0])]
        bs = euler_basis(rot)
        blocks.append({"p": p, "c": tuple(float(c) for c in p["pos"]), "ax": axes(bs),
                       "h": (size[0] / 2, size[1] / 2, size[2] / 2), "size": size, "rot": rot,
                       "cls": classify(size, rot)})
    # Union-find over same-tone touching blocks, through a 2D grid of world AABBs.
    parent = list(range(len(blocks)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    G = 8.0
    grid = defaultdict(list)
    aabb = []
    for i, b in enumerate(blocks):
        ext = [sum(abs(b["ax"][k][j]) * b["h"][k] for k in range(3)) for j in range(3)]
        lo = [b["c"][j] - ext[j] - 0.05 for j in range(3)]
        hi = [b["c"][j] + ext[j] + 0.05 for j in range(3)]
        aabb.append((lo, hi))
        for gx in range(math.floor(lo[0] / G), math.floor(hi[0] / G) + 1):
            for gz in range(math.floor(lo[2] / G), math.floor(hi[2] / G) + 1):
                grid[(gx, gz)].append(i)
    seen = set()
    for cellk, idx in grid.items():
        for x in range(len(idx)):
            i = idx[x]
            for y in range(x + 1, len(idx)):
                j = idx[y]
                key = (i, j) if i < j else (j, i)
                if key in seen:
                    continue
                seen.add(key)
                if blocks[i]["p"].get("tone") != blocks[j]["p"].get("tone"):
                    continue
                (la, ha), (lb, hb) = aabb[i], aabb[j]
                if any(la[k] > hb[k] or lb[k] > ha[k] for k in range(3)):
                    continue
                if find(i) != find(j) and obb_touch(blocks[i], blocks[j]):
                    parent[find(j)] = find(i)
    groups = defaultdict(list)
    for i in range(len(blocks)):
        groups[find(i)].append(i)
    segs = load_segments(routes) if routes else []
    out = []
    for gi, (root, idx) in enumerate(sorted(groups.items(), key=lambda kv: min(blocks[i]["p"]["id"] for i in kv[1]))):
        mem = [blocks[i] for i in idx]
        masses = [b for b in mem if b["cls"] == "mass"] or mem
        # The frame: the yaw of the biggest mass (plan area).
        big = max(masses, key=lambda b: b["size"][0] * b["size"][2] * b["size"][1])
        yaw = big["rot"][1]
        ox, oz = big["c"][0], big["c"][2]
        cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        x0 = z0 = 1e9
        x1 = z1 = -1e9
        tops = set()
        lo_y, hi_y = 1e9, -1e9
        parts = []
        for b in mem:
            top = b["c"][1] + sum(abs(b["ax"][k][1]) * b["h"][k] for k in range(3))
            bot = b["c"][1] - sum(abs(b["ax"][k][1]) * b["h"][k] for k in range(3))
            lo_y, hi_y = min(lo_y, bot), max(hi_y, top)
            if b["cls"] in ("mass", "slab"):
                tops.add(round(top, 3))
            if b in masses and abs(b["rot"][1] - yaw) < 0.5:
                # local frame: x' = R^-1 (p - o), Godot yaw: local x axis = (cos, 0, -sin), z axis = (sin, 0, cos)
                for sxn in (-1, 1):
                    for szn in (-1, 1):
                        wx = b["c"][0] + sxn * b["ax"][0][0] * b["h"][0] + szn * b["ax"][2][0] * b["h"][2]
                        wz = b["c"][2] + sxn * b["ax"][0][2] * b["h"][0] + szn * b["ax"][2][2] * b["h"][2]
                        lx = (wx - ox) * cy - (wz - oz) * sy
                        lz = (wx - ox) * sy + (wz - oz) * cy
                        x0, x1, z0, z1 = min(x0, lx), max(x1, lx), min(z0, lz), max(z1, lz)
            rd = None
            if segs:
                rd = 1e9
                for a, c in segs:
                    # (reject far segments by the block's bounding radius first)
                    rad = math.sqrt(sum(h * h for h in b["h"]))
                    if seg_dist(b["c"], a, c) - rad > 6.0:
                        continue
                    rd = min(rd, box_seg_dist(b, a, c))
                    if rd == 0.0:
                        break
                rd = round(rd, 3) if rd < 1e8 else None
            parts.append({"id": b["p"]["id"], "cls": b["cls"], "pos": list(b["c"]), "size": b["size"], "rot": b["rot"],
                          "top": round(top, 3), "bottom": round(bot, 3), "route_d": rd})
        out.append({"id": "b%d" % gi, "tone": mem[0]["p"].get("tone", 1.0), "yaw": yaw, "origin": [ox, oz],
                    "rect": [round(x0, 3), round(z0, 3), round(x1, 3), round(z1, 3)] if x0 < 1e8 else None,
                    "base": round(lo_y, 3), "height": round(hi_y, 3), "levels": sorted(tops),
                    "cell": [math.floor(ox / cell), math.floor(oz / cell)], "parts": parts})
    return {"map": m.get("name", ""), "cell": cell, "buildings": out, "routes": {"segments": len(segs)}}


def plot(res, path, size=1400):
    from PIL import Image, ImageDraw
    pts = [p["pos"] for b in res["buildings"] for p in b["parts"]]
    xs = [p[0] for p in pts]
    zs = [p[2] for p in pts]
    mx, Mx, mz, Mz = min(xs) - 10, max(xs) + 10, min(zs) - 10, max(zs) + 10
    s = size / max(Mx - mx, Mz - mz)
    im = Image.new("RGB", (size, size), (12, 14, 20))
    d = ImageDraw.Draw(im)
    import random
    for b in res["buildings"]:
        rng = random.Random(b["id"])
        col = tuple(rng.randint(70, 255) for _ in range(3))
        for p in sorted(b["parts"], key=lambda q: q["top"]):
            if p["cls"] not in ("mass", "slab", "wall", "other"):
                continue
            bs = euler_basis(p["rot"])
            ax = axes(bs)
            h = [c / 2 for c in p["size"]]
            poly = []
            for sxn, szn in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                wx = p["pos"][0] + sxn * ax[0][0] * h[0] + szn * ax[2][0] * h[2]
                wz = p["pos"][2] + sxn * ax[0][2] * h[0] + szn * ax[2][2] * h[2]
                poly.append(((wx - mx) * s, (wz - mz) * s))
            k = 0.45 + 0.55 * max(0.0, min(1.0, (p["top"] + 40) / 120))
            c = tuple(int(v * k) for v in col)
            d.polygon(poly, fill=c, outline=(0, 0, 0) if p["cls"] == "mass" else None)
    im.save(path)


def main():
    args = sys.argv[1:]
    png = routes = None
    if "--png" in args:
        i = args.index("--png")
        png = args[i + 1]
        del args[i:i + 2]
    if "--routes" in args:
        i = args.index("--routes")
        routes = args[i + 1]
        del args[i:i + 2]
    src, dst = args[0], args[1]
    m = json.load(open(src))
    res = extract(m, routes)
    with open(dst, "w") as f:
        json.dump(res, f, separators=(",", ":"))
    n = res["buildings"]
    print("buildings %d  blocks %d  masses %d  route segments %d" % (
        len(n), sum(len(b["parts"]) for b in n), sum(1 for b in n for p in b["parts"] if p["cls"] == "mass"),
        res["routes"]["segments"]))
    if png:
        plot(res, png)
        print("plot", png)


if __name__ == "__main__":
    main()
