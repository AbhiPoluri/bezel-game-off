"""Noir kit buildings for a playable map: one .glb per 96 m cell and level of detail, for the game's
art hook (docs/ART_HOOK.md).

    Blender -b -P tools/blender/art_noir/build_city.py -- \
        --map data/maps/city_8148_noir.json --buildings /tmp/b.json \
        --routes tests/city_8148_noir_routes.json --out assets/art/noir/city_8148 [--cells 4,1;4,2]

--buildings is tools/art/extract_buildings.py's output for the same map. Rules it keeps:
  * Every block is skinned exactly: its faces are its collision box's faces, so every roof, ledge and
    terrace top is where the runner stands. Windows, sills, frames and spandrels are drawn by the
    game's shader (shaders/noir/noir_surface.gdshader) on those faces, not modelled.
  * Ornament that stands proud of a block face (deco piers, cornice fascias) stays within 0.15 m of
    the face wherever it is within 1.5 m of a route segment (every route in --routes); crowns,
    water towers and neon signs only go where they are nowhere near a route, and never over a
    piece the game still draws (gear roofs, set pieces, morphs, dressing, landmarks).
  * No collision is added: the hook keeps the map's own.
Writes chunk_<ix>_<iz>_near.glb / _far.glb and manifest.json (chunks, ranges, materials, lights).
"""
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
import nk_core as K  # noqa: E402
from nk_core import MeshBuilder, Frame  # noqa: E402
import nk_building as NB  # noqa: E402
import nk_props as NP  # noqa: E402
import nk_signs as NS  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
CELL = 96.0
NEAR_END = 230.0     # m: near chunks drawn up to here, far chunks from here on
NEAR_ROUTE = 1.5     # m: inside this of a route segment, protrusions stay within PROUD_MAX
PROUD_MAX = 0.15
ABYSS = -16.5

# Game materials (assets/art/noir/materials/<name>.tres)
GM = ["noir_brick_red", "noir_brick_dark", "noir_stone", "noir_stucco", "noir_roof", "noir_iron", "noir_emit", "noir_far"]
# (all of them shaders/noir/: noir_surface, noir_neon for noir_emit)
GI = {n: i for i, n in enumerate(GM)}
FAMILY_STYLE = {"noir_brick_red": 1, "noir_brick_dark": 1, "noir_stone": 2, "noir_stucco": 3}


def srgb_lin(h, k=1.0):
    c = K.srgb(h, k)
    return (c[0], c[1], c[2])


# kit slot -> (game material, tint rgb or None for the building's own)
NEON = {
    "neon_amber": srgb_lin("#ff8a2a"), "neon_drift": srgb_lin("#ffb347"), "neon_still": srgb_lin("#9fd8ff"),
    "neon_rush": srgb_lin("#ff7aa8"), "neon_redline": srgb_lin("#ff5a3a"), "neon_blue": srgb_lin("#7fb8ff"),
    "bulb": srgb_lin("#ffe0a8"), "lamp_glass": srgb_lin("#ffc07a"), "canopy_glow": srgb_lin("#ffcf8a"), "tail": srgb_lin("#ff3a1a"),
}
SLOT = {
    "brick": ("noir_brick_red", None), "brick_bright": ("noir_brick_red", (0.6, 0.47, 0.4)), "brick_dark": ("noir_brick_dark", None),
    "brick_painted": ("noir_stucco", (0.55, 0.53, 0.48)),
    "stone": ("noir_stone", (0.47, 0.47, 0.48)), "stone_cream": ("noir_stone", (0.56, 0.53, 0.47)),
    "sandstone": ("noir_stone", (0.6, 0.5, 0.38)), "terra_teal": ("noir_stucco", (0.32, 0.5, 0.47)),
    "stucco": ("noir_stucco", None), "roof": ("noir_roof", None), "street": ("noir_roof", None),
    "iron": ("noir_iron", (0.32, 0.3, 0.29)), "sheet": ("noir_iron", (0.38, 0.36, 0.33)), "chrome": ("noir_iron", (0.6, 0.6, 0.62)),
    "bronze": ("noir_iron", (0.55, 0.38, 0.22)), "copper": ("noir_iron", (0.25, 0.5, 0.42)), "paint": ("noir_iron", (0.45, 0.12, 0.1)),
    "wood": ("noir_iron", (0.5, 0.36, 0.25)), "awning": ("noir_iron", (0.5, 0.15, 0.12)), "glass": ("noir_iron", (0.05, 0.06, 0.08)),
}


def slot_of(kit_mi):
    name = K.MATS[kit_mi] if kit_mi < len(K.MATS) else "stone"
    if name in NEON:
        return "noir_emit", NEON[name]
    return SLOT.get(name, ("noir_stone", None))


# ------------------------------------------------------------------------------------- vector bits
def v_add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def v_sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def v_mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def v_dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def v_cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def v_len(a): return math.sqrt(v_dot(a, a))
def v_norm(a):
    L = v_len(a)
    return (a[0] / L, a[1] / L, a[2] / L) if L > 1e-12 else (0.0, 0.0, 0.0)


def to_b(p):
    """Godot (x, y up, z) -> Blender (x, -z, y up). A proper rotation: winding is kept."""
    return (p[0], -p[2], p[1])


def to_g(p):
    return (p[0], p[2], -p[1])


def euler_basis(rot):
    x, y, z = (math.radians(a) for a in rot)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    Ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    Rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]

    def mm(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    B = mm(mm(Ry, Rx), Rz)
    return [(B[0][j], B[1][j], B[2][j]) for j in range(3)]


class Box:
    def __init__(self, part):
        self.part = part
        self.c = tuple(part["pos"])
        self.ax = euler_basis(part["rot"])
        self.h = tuple(s / 2.0 for s in part["size"])

    def corner(self, s0, s1, s2):
        p = self.c
        for k, s in enumerate((s0, s1, s2)):
            p = v_add(p, v_mul(self.ax[k], s * self.h[k]))
        return p

    def inside(self, p, eps=0.002):
        d = v_sub(p, self.c)
        return all(abs(v_dot(d, self.ax[k])) < self.h[k] - eps for k in range(3))

    def on_or_in(self, p, eps=0.004):
        d = v_sub(p, self.c)
        return all(abs(v_dot(d, self.ax[k])) <= self.h[k] + eps for k in range(3))


# ------------------------------------------------------------------------------------- routes
class Routes:
    def __init__(self, path):
        r = json.load(open(path))
        self.segs = []
        for k, v in r.items():
            if k.startswith("_") or not isinstance(v, list):
                continue
            for i in range(len(v) - 1):
                a = tuple(float(c) for c in v[i][:3])
                b = tuple(float(c) for c in v[i + 1][:3])
                if a != b:
                    self.segs.append((a, b))
        self.G = 16.0
        self.grid = {}
        for si, (a, b) in enumerate(self.segs):
            lo = [min(a[j], b[j]) for j in range(3)]
            hi = [max(a[j], b[j]) for j in range(3)]
            for gx in range(math.floor(lo[0] / self.G), math.floor(hi[0] / self.G) + 1):
                for gz in range(math.floor(lo[2] / self.G), math.floor(hi[2] / self.G) + 1):
                    self.grid.setdefault((gx, gz), []).append(si)

    def dist_aabb(self, lo, hi, reach=40.0):
        """Distance from an AABB to the nearest route segment (sampled every 0.25 m), capped at reach."""
        best = reach
        seen = set()
        for gx in range(math.floor((lo[0] - reach) / self.G), math.floor((hi[0] + reach) / self.G) + 1):
            for gz in range(math.floor((lo[2] - reach) / self.G), math.floor((hi[2] + reach) / self.G) + 1):
                for si in self.grid.get((gx, gz), ()):
                    if si in seen:
                        continue
                    seen.add(si)
                    a, b = self.segs[si]
                    n = max(1, int(math.dist(a, b) / 0.25))
                    for i in range(n + 1):
                        t = i / n
                        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
                        d2 = 0.0
                        for j in range(3):
                            e = lo[j] - p[j] if p[j] < lo[j] else (p[j] - hi[j] if p[j] > hi[j] else 0.0)
                            d2 += e * e
                        if d2 < best * best:
                            best = math.sqrt(d2)
        return best


def aabb_of(pts):
    lo = [min(p[j] for p in pts) for j in range(3)]
    hi = [max(p[j] for p in pts) for j in range(3)]
    return lo, hi


# ------------------------------------------------------------------------------------- keep-out
def piece_aabb(p):
    """A piece's world AABB (Godot space) from its pos / size / rot, profile or radius."""
    k = p.get("kind")
    pos = [float(c) for c in p.get("pos", [0, 0, 0])]
    rot = [float(c) for c in p.get("rot", [0, 0, 0])] if isinstance(p.get("rot"), list) else [0.0, 0.0, 0.0]
    if k == "extrude":
        prof = p.get("profile", [[-1, 0], [1, 0], [1, -1], [-1, -1]])
        px = [float(q[0]) for q in prof]
        py = [float(q[1]) for q in prof]
        d = float(p.get("depth", 2.0))
        r = math.hypot(max(abs(min(px)), abs(max(px))), d) + 0.2
        return [pos[0] - r, pos[1] + min(py) - 0.2, pos[2] - r], [pos[0] + r, pos[1] + max(py) + 0.2, pos[2] + r]
    if k == "cyl":
        r = float(p.get("radius", 1.5)) + 0.2
        h = float(p.get("height", 1.0)) / 2 + 0.2
        return [pos[0] - r, pos[1] - h, pos[2] - r], [pos[0] + r, pos[1] + h, pos[2] + r]
    if k in ("loft", "sweep"):
        pts = p.get("pts", [[0, 0, 0]])
        xs = [pos[0] + float(q[0]) for q in pts]
        ys = [pos[1] + float(q[1]) for q in pts]
        zs = [pos[2] + float(q[2]) for q in pts]
        return [min(xs) - 3, min(ys) - 3, min(zs) - 3], [max(xs) + 3, max(ys) + 1, max(zs) + 3]
    size = p.get("size", [2, 2, 2])
    if not isinstance(size, list) or len(size) < 3:
        size = [2.0, 2.0, 2.0]
    ax = euler_basis(rot)
    h = [float(c) / 2 for c in size]
    ext = [sum(abs(ax[q][j]) * h[q] for q in range(3)) for j in range(3)]
    return [pos[j] - ext[j] for j in range(3)], [pos[j] + ext[j] for j in range(3)]


DECO_KEEP = []  # the map's dressing alone (a crown may enclose a rooftop tank; nothing else may)


def keepouts(m):
    """AABBs (Godot space) of everything the game still draws (or that has its own skin) that
    ornament must not cover: gear roofs, set pieces, morph poses, dressing, lamps, landmarks."""
    out = []
    for p in m.get("pieces", []):
        k = p.get("kind")
        if k == "block" and int(p.get("band", -1)) == -1 and p.get("surface", "concrete") == "concrete":
            continue
        if k in ("windows", "pipe", "decal", "shaft", "carve", "water", "trigger"):
            continue
        bb = piece_aabb(p)
        out.append(bb)
        if k == "deco":
            DECO_KEEP.append(bb)
    gc = m.get("gear_config", {}) if isinstance(m.get("gear_config"), dict) else {}
    for mo in gc.get("morphs", []):
        for pose in mo.get("poses", {}).values():
            out.append(piece_aabb({"pos": pose.get("pos"), "size": mo.get("size"), "rot": pose.get("rot")}))
    for sp in m.get("shift_props", []) or []:
        pos = sp.get("pos", [0, 0, 0])
        r = max(float(sp.get("w", 2)), float(sp.get("h", 2))) + float(sp.get("slide", 0)) + 0.5
        out.append(([pos[0] - r, pos[1] - r, pos[2] - r], [pos[0] + r, pos[1] + r, pos[2] + r]))
    for lm in m.get("shift_landmarks", []) or []:
        pos = lm.get("pos", [0, 0, 0])
        r = float(lm.get("jib", lm.get("r", 10))) + 6.0
        h = float(lm.get("h", 20)) + 8.0
        out.append(([pos[0] - r, pos[1] - 6, pos[2] - r], [pos[0] + r, pos[1] + h, pos[2] + r]))
    return out


def hits(lo, hi, boxes, grow=1.0):
    for a, b in boxes:
        if all(lo[j] - grow <= b[j] and a[j] <= hi[j] + grow for j in range(3)):
            return True
    return False


# ------------------------------------------------------------------------------------- game mesh
class GB:
    """Faces in Godot space with a game material, per-corner UV / UV2 and a per-face colour."""

    def __init__(self):
        self.v = []
        self.f = []
        self.mat = []
        self.uv = []
        self.uv2 = []
        self.col = []

    def face(self, pts, mat, uv=None, uv2=(0.0, 0.0), col=(0.5, 0.5, 0.5, 0.5)):
        base = len(self.v)
        self.v.extend(pts)
        self.f.append(tuple(range(base, base + len(pts))))
        self.mat.append(GI[mat])
        self.uv.append(uv or [(0.0, 0.0)] * len(pts))
        self.uv2.append(uv2)
        self.col.append(col)

    def tris(self):
        return sum(len(f) - 2 for f in self.f)

    def add_kit(self, mb, xf, tint, seed, near_check=None):
        """Merge a kit MeshBuilder (Blender-space coordinates, local frame) through xf(p) -> Godot p."""
        for fi, f in enumerate(mb.f):
            pts = [xf(mb.v[i]) for i in f]
            mat, slot_tint = slot_of(mb.m[fi])
            t = slot_tint if slot_tint is not None else tint
            if mat == "noir_emit":
                # alpha tells noir_neon what it is: 1 a tube, 0.5 a bulb (marquee chase), 0.25 lamp glass
                kn = K.MATS[mb.m[fi]] if mb.m[fi] < len(K.MATS) else ""
                col = (t[0], t[1], t[2], 0.5 if kn == "bulb" else 0.25 if kn in ("lamp_glass", "canopy_glow") else 1.0)
            else:
                col = (t[0], t[1], t[2], seed)
            uv = wall_uv(pts, None) if mat not in ("noir_roof", "noir_emit") else None
            self.face(pts, mat, uv=uv, col=col)


def face_normal(pts):
    n = (0.0, 0.0, 0.0)
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n = v_add(n, ((a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])))
    return v_norm(n)


def wall_uv(pts, origin_left):
    """Metres: (along cross(up, n), down from the face's top). origin_left None: global along."""
    n = face_normal(pts)
    if abs(n[1]) > 0.6:
        return [(p[0], p[2]) for p in pts]
    A = v_norm(v_cross((0.0, 1.0, 0.0), n))
    top = max(p[1] for p in pts)
    if origin_left is None:
        return [(v_dot(p, A), top - p[1]) for p in pts]
    return [(v_dot(p, A) - origin_left, top - p[1]) for p in pts]


# ------------------------------------------------------------------------------------- styling
def q255(x):
    return round(max(0.0, min(1.0, x)) * 255.0) / 255.0


def building_style(b, rng):
    H = b["height"]
    r = rng.random()
    if H > 55:
        fam = "noir_stone" if r < 0.7 else "noir_brick_dark"
    elif H > 25:
        fam = "noir_brick_red" if r < 0.45 else "noir_brick_dark" if r < 0.7 else "noir_stone" if r < 0.85 else "noir_stucco"
    else:
        fam = "noir_brick_red" if r < 0.4 else "noir_stucco" if r < 0.7 else "noir_brick_dark" if r < 0.9 else "noir_stone"
    j = lambda s: rng.uniform(-s, s)  # noqa: E731
    if fam == "noir_brick_red":
        v = rng.uniform(0.85, 1.15)
        tint = (0.5 * v + j(0.04), 0.5 * v + j(0.03), 0.5 * v + j(0.03))
    elif fam == "noir_brick_dark":
        v = rng.uniform(0.85, 1.2)
        tint = (0.5 * v, 0.5 * v + j(0.02), 0.5 * v + j(0.03))
    elif fam == "noir_stone":
        tint = rng.choice([(0.56, 0.53, 0.47), (0.48, 0.48, 0.5), (0.6, 0.5, 0.38), (0.52, 0.5, 0.46)])
        tint = tuple(c * rng.uniform(0.9, 1.08) for c in tint)
    else:
        tint = rng.choice([(0.58, 0.54, 0.46), (0.45, 0.52, 0.46), (0.58, 0.46, 0.44), (0.6, 0.52, 0.36)])
    tint = tuple(q255(c) for c in tint)
    seed = q255(rng.random())
    return fam, tint, seed


def bays(width, seed, style):
    """The shader's bay grid (shaders/art_surface.gdshader), so modelled piers land between windows."""
    bw = 2.6 + (3.5 - 2.6) * math.modf(seed * 7.13)[0]
    if style == 3:
        bw = 1.6
    nb = max(1.0, math.floor(width / bw))
    return int(nb), width / nb


# ------------------------------------------------------------------------------------- the city
def build(args):
    m = json.load(open(args["map"]))
    data = json.load(open(args["buildings"]))
    routes = Routes(args["routes"])
    keep = keepouts(m)
    abyss = ABYSS
    cc = m.get("concrete", {})
    if isinstance(cc, dict) and isinstance(cc.get("abyss"), list):
        abyss = float(cc["abyss"][0])
    cells_only = None
    if args.get("cells"):
        cells_only = {tuple(int(c) for c in s.split(",")) for s in args["cells"].split(";")}
    chunks = {}
    lights = []
    stats = {"crowns": 0, "towers": 0, "signs": 0, "piers": 0, "fascias": 0, "skipped_route": 0}

    def chunk(key):
        if key not in chunks:
            chunks[key] = {"near": GB(), "far": GB()}
        return chunks[key]

    for b in data["buildings"]:
        parts = b["parts"]
        if not parts:
            continue
        # chunk by the building's biggest mass (so a building never splits)
        key = tuple(b["cell"])
        if cells_only and key not in cells_only:
            continue
        rng = random.Random(int(b["id"][1:]) * 7919 + 1)
        fam, tint, seed = building_style(b, rng)
        style = FAMILY_STYLE[fam]
        col = (tint[0], tint[1], tint[2], seed)
        ch = chunk(key)
        near, far = ch["near"], ch["far"]
        boxes = [Box(p) for p in parts]
        for bi, bx in enumerate(boxes):
            p = bx.part
            cls = p["cls"]
            others = [o for oi, o in enumerate(boxes) if oi != bi]
            for k in range(3):
                for s in (-1, 1):
                    n = v_mul(bx.ax[k], s)
                    i2, j2 = [x for x in range(3) if x != k]
                    pts = []
                    for a, c in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        sv = [0, 0, 0]
                        sv[k] = s
                        sv[i2] = a
                        sv[j2] = c
                        pts.append(bx.corner(*sv))
                    if v_dot(v_cross(v_sub(pts[1], pts[0]), v_sub(pts[2], pts[0])), n) < 0:
                        pts.reverse()
                    up = n[1] > 0.6
                    down = n[1] < -0.6
                    if down and cls == "mass" and p["bottom"] < abyss - 6.0:
                        continue
                    # hidden only when the whole face is buried: a 4x4 grid of points just outside
                    # it (inset from its edges) all inside other blocks of the building. (Testing
                    # the centre alone dropped big faces whose middle a small block covered, which
                    # left see-through holes in the walls.)
                    ctr = v_mul(v_add(v_add(pts[0], pts[1]), v_add(pts[2], pts[3])), 0.25)
                    e1 = v_sub(pts[1], pts[0])
                    e2 = v_sub(pts[3], pts[0])
                    buried = True
                    for a in (0.02, 0.35, 0.65, 0.98):
                        for c2 in (0.02, 0.35, 0.65, 0.98):
                            q = v_add(v_add(v_add(pts[0], v_mul(e1, a)), v_mul(e2, c2)), v_mul(n, 0.02))
                            if not any(o.inside(q) for o in others):
                                buried = False
                                break
                        if not buried:
                            break
                    if buried:
                        continue
                    vert = not up and not down
                    width = 0.0
                    if vert:
                        # (the horizontal extent: the first edge may run up the face, not along it)
                        Aw = v_norm(v_cross((0.0, 1.0, 0.0), n))
                        width = max(v_dot(q, Aw) for q in pts) - min(v_dot(q, Aw) for q in pts)
                    fh = (max(q[1] for q in pts) - min(q[1] for q in pts)) if vert else 0.0
                    if cls in ("rail", "post", "nub", "tilted"):
                        mat, fst = "noir_iron", 0
                    elif up:
                        mat, fst = ("noir_roof" if cls in ("mass", "slab") else "noir_stone"), 0
                    elif cls == "mass":
                        mat = fam
                        fst = style if (vert and width >= 2.0 and fh >= 3.0) else 0
                    elif cls == "wall":
                        mat, fst = (fam if fam != "noir_stone" else "noir_stone"), 0
                    else:
                        mat, fst = "noir_stone", 0
                    fcol = col if mat not in ("noir_iron",) else (0.34, 0.31, 0.29, seed)
                    if mat == "noir_stone" and fam != "noir_stone":
                        fcol = (0.54, 0.52, 0.47, seed)  # trim stone on brick and stucco buildings
                    if vert:
                        A = v_norm(v_cross((0.0, 1.0, 0.0), n))
                        left = min(v_dot(q, A) for q in pts)
                        uv = wall_uv(pts, left)  # from the face's left edge (windows, worn corners)
                    else:
                        uv = wall_uv(pts, None)
                    near.face(pts, mat, uv=uv, uv2=(width, float(fst)), col=fcol)
                    # far: building volumes only (masses, slabs), one material, windows kept
                    if cls in ("mass", "slab", "other") and not down:
                        if up:
                            far.face(pts, "noir_far", uv=uv, uv2=(0.0, 0.0), col=(fcol[0] * 0.55, fcol[1] * 0.55, fcol[2] * 0.6, seed))
                        else:
                            far.face(pts, "noir_far", uv=uv, uv2=(width, float(fst)), col=fcol)
                    if not vert or cls != "mass":
                        continue
                    # ---- ornament on this wall face (near only)
                    bot = max(min(q[1] for q in pts), abyss - 8.0)
                    top = max(q[1] for q in pts)
                    if top - bot < 3.0:
                        continue
                    fr_o = min(pts, key=lambda q: v_dot(q, A))
                    fr_o = (fr_o[0], 0.0, fr_o[2])
                    lo, hi = aabb_of(pts)
                    lo = [lo[0] - 0.6, lo[1], lo[2] - 0.6]
                    hi = [hi[0] + 0.6, hi[1], hi[2] + 0.6]
                    rd = routes.dist_aabb(lo, hi)
                    # deco piers between the windows (stone tint)
                    if fst == 2 and width >= 6.0:
                        nb, bw = bays(width, seed, 2)
                        proud = 0.12 if rd < 3.0 else 0.22
                        if rd < NEAR_ROUTE + 0.5:
                            proud = min(proud, PROUD_MAX - 0.03)
                        for i in range(1, nb):
                            u = i * bw
                            _pier(near, fr_o, A, n, u - 0.28, u + 0.28, bot, top - 0.6, proud, col)
                            stats["piers"] += 1
                    # cornice fascia under an oversailing slab (stays under the slab's overhang)
                    over = None
                    for o in boxes:
                        if o.part["cls"] != "slab":
                            continue
                        sb = o.part["bottom"]
                        if not (top - 0.7 <= sb <= top + 0.05 and o.part["top"] >= top - 0.05):
                            continue
                        # the slab must sit over this face (its top centre, just inside the wall)...
                        probe = (ctr[0] - n[0] * 0.05, (sb + o.part["top"]) * 0.5, ctr[2] - n[2] * 0.05)
                        if not o.on_or_in(probe):
                            continue
                        # ...and reach past it: how far its edge stands out of the wall plane
                        reach = max(v_dot(v_sub(o.corner(x0, x1, x2), ctr), n)
                                    for x0 in (-1, 1) for x1 in (-1, 1) for x2 in (-1, 1))
                        if reach > 0.15 and (over is None or reach > over[1]):
                            over = (sb, reach)
                    if over is not None:
                        sb, reach = over
                        depth = min(reach - 0.05, 0.35)
                        if rd < NEAR_ROUTE + depth:
                            depth = min(depth, PROUD_MAX - 0.02)
                        if depth > 0.04 and sb - 1.0 > bot:
                            _fascia(near, fr_o, A, n, 0.0, width, sb - 1.0, sb, depth, fam, col)
                            stats["fascias"] += 1
                    # neon blade sign: near a route (seen from it) but well clear of it
                    if 6.0 <= rd <= 30.0 and width >= 8.0 and stats["signs"] < int(args.get("max_signs", 60)):
                        sg = _maybe_sign(near, rng, fr_o, A, n, width, bot, top, routes, keep, abyss)
                        if sg:
                            stats["signs"] += 1
                            lights.extend(sg)
        # crowns and water towers on the building's top mass (or slab over it)
        _roof_dressing(b, boxes, chunk(key), rng, fam, tint, seed, routes, keep, stats, lights)
    # The map's own dressing (rooftop tanks, stacks, plant boxes; solid in the game): skinned at
    # its exact shape, so the roofs read as one city. Its collision stays the game's.
    for p in m.get("pieces", []):
        if p.get("kind") != "deco":
            continue
        pos = [float(c) for c in p["pos"]]
        key = (math.floor(pos[0] / CELL), math.floor(pos[2] / CELL))
        if cells_only and key not in cells_only:
            continue
        _deco(chunk(key)["near"], p)
        stats["deco"] = stats.get("deco", 0) + 1
    return chunks, lights, stats


def _deco(gb, p):
    size = [float(c) for c in p.get("size", [1, 1, 1])]
    tone = float(p.get("tone", 1.0))
    seed = q255((int(p["id"][1:]) * 0.618) % 1.0) if str(p.get("id", "p0"))[1:].isdigit() else 0.5
    if p.get("shape", "box") == "cyl":
        # a tank: timber staves (iron material, wood tint) when big, iron pipe or stack when small
        big = size[0] >= 1.2
        col = (0.46, 0.33, 0.24, seed) if big else (0.3, 0.29, 0.28, seed)
        r = size[0] / 2.0
        hh = size[1] / 2.0
        ax = euler_basis([float(c) for c in p.get("rot", [0, 0, 0])])
        c = tuple(pos for pos in p["pos"])
        seg = 14
        ring = [(math.cos(2 * math.pi * i / seg), math.sin(2 * math.pi * i / seg)) for i in range(seg)]

        def P(cx, cz, y):
            return v_add(v_add(v_add(c, v_mul(ax[0], cx * r)), v_mul(ax[2], cz * r)), v_mul(ax[1], y))
        for i in range(seg):
            a, b = ring[i], ring[(i + 1) % seg]
            f = [P(a[0], a[1], -hh), P(b[0], b[1], -hh), P(b[0], b[1], hh), P(a[0], a[1], hh)]
            ctr = v_mul(v_add(f[0], f[2]), 0.5)
            if v_dot(face_normal(f), v_sub(ctr, c)) < 0:
                f.reverse()
            gb.face(f, "noir_iron", uv=wall_uv(f, None), col=col)
        top = [P(x, z, hh) for x, z in ring]
        if face_normal(top)[1] < 0:
            top.reverse()
        gb.face(top, "noir_iron", uv=wall_uv(top, None), col=(0.3, 0.28, 0.26, seed))
        return
    bx = Box({"pos": p["pos"], "size": size, "rot": p.get("rot", [0, 0, 0])})
    thin = min(size) < 0.3
    if thin or tone < 0.6:
        mat, col = "noir_iron", (0.3, 0.29, 0.28, seed)
    elif size[1] >= 2.0 and min(size[0], size[2]) >= 1.5:
        mat, col = "noir_brick_dark", (0.5, 0.48, 0.47, seed)   # stair bulkheads, plant rooms
    else:
        mat, col = "noir_stone", (0.5, 0.48, 0.45, seed)        # plinths, boxes, kerbs
    for k in range(3):
        for sgn in (-1, 1):
            n = v_mul(bx.ax[k], sgn)
            i2, j2 = [x for x in range(3) if x != k]
            pts = []
            for a, cc in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                sv = [0, 0, 0]
                sv[k] = sgn
                sv[i2] = a
                sv[j2] = cc
                pts.append(bx.corner(*sv))
            if v_dot(v_cross(v_sub(pts[1], pts[0]), v_sub(pts[2], pts[0])), n) < 0:
                pts.reverse()
            if n[1] < -0.6:
                continue
            m2 = "noir_roof" if (n[1] > 0.6 and mat != "noir_iron") else mat
            gb.face(pts, m2, uv=wall_uv(pts, min(v_dot(q, v_norm(v_cross((0.0, 1.0, 0.0), n))) for q in pts) if abs(n[1]) < 0.6 else None),
                    uv2=(0.0, 0.0), col=col)


def _quad_uv(gb, pts, mat, col):
    gb.face(pts, mat, uv=wall_uv(pts, None), uv2=(0.0, 0.0), col=col)


def _proud_box(gb, o, A, n, u0, u1, y0, y1, d0, d1, mat, col, skip_back=True):
    """A box on a wall: u along A from o, d out along n, y absolute."""
    def P(u, d, y):
        return (o[0] + A[0] * u + n[0] * d, y, o[2] + A[2] * u + n[2] * d)
    faces = [
        [P(u0, d1, y0), P(u1, d1, y0), P(u1, d1, y1), P(u0, d1, y1)],   # front
        [P(u0, d0, y1), P(u0, d1, y1), P(u1, d1, y1), P(u1, d0, y1)],   # top
        [P(u0, d0, y0), P(u1, d0, y0), P(u1, d1, y0), P(u0, d1, y0)],   # bottom
        [P(u0, d0, y0), P(u0, d1, y0), P(u0, d1, y1), P(u0, d0, y1)],   # left end
        [P(u1, d1, y0), P(u1, d0, y0), P(u1, d0, y1), P(u1, d1, y1)],   # right end
    ]
    centre = P((u0 + u1) / 2, (d0 + d1) / 2, (y0 + y1) / 2)
    for f in faces:
        fn = face_normal(f)
        c = v_mul(v_add(v_add(f[0], f[1]), v_add(f[2], f[3])), 0.25)
        if v_dot(fn, v_sub(c, centre)) < 0:
            f.reverse()
        _quad_uv(gb, f, mat, col)


def _pier(gb, o, A, n, u0, u1, y0, y1, proud, col):
    _proud_box(gb, o, A, n, u0, u1, y0, y1, 0.0, proud, "noir_stone", (col[0] * 1.06, col[1] * 1.06, col[2] * 1.04, col[3]))


def _fascia(gb, o, A, n, u0, u1, y0, y1, depth, fam, col):
    trim = (0.55, 0.52, 0.47, col[3]) if fam != "noir_stone" else (col[0] * 1.1, col[1] * 1.1, col[2] * 1.08, col[3])
    # two steps: a frieze band, then the full-depth corbel course right under the slab
    _proud_box(gb, o, A, n, u0 - depth * 0.5, u1 + depth * 0.5, y0, y0 + 0.45, 0.0, depth * 0.5, "noir_stone", trim)
    _proud_box(gb, o, A, n, u0 - depth, u1 + depth, y0 + 0.45, y1, 0.0, depth, "noir_stone", trim)


SIGN_SYMS = [["star", "trumpet"], ["cocktail", "moon"], ["note", "sax"], ["diamond", "cup"], ["moon", "star"],
             ["arrow_down", "cocktail"], ["sax"], ["note", "diamond"], ["trumpet"], ["cup", "note"]]


def _maybe_sign(gb, rng, o, A, n, width, bot, top, routes, keep, abyss):
    if rng.random() > 0.55:
        return None
    h = rng.uniform(5.0, 8.5)
    w = rng.uniform(1.4, 2.2)
    # height: the low part of the face that is still above the haze floor
    z0 = max(bot, abyss + 3.0) + rng.uniform(2.0, 9.0)
    if z0 + h > top - 1.5:
        return None
    a = width * rng.choice([0.12, 0.5, 0.88])
    standoff = 0.45
    reach = standoff + w + 0.3
    pts = [(o[0] + A[0] * a + n[0] * d, y, o[2] + A[2] * a + n[2] * d) for d in (0.0, reach) for y in (z0, z0 + h)]
    pts += [(p[0] + A[0] * s, p[1], p[2] + A[2] * s) for p in pts for s in (-0.4, 0.4)]
    lo, hi = aabb_of(pts)
    if routes.dist_aabb(lo, hi) < 4.0 or hits(lo, hi, keep, 1.0):
        return None
    mb = MeshBuilder()
    # Blender-space wall frame: origin o, along A, out n (converted), z up
    fr = Frame(to_b((o[0], 0.0, o[2])), to_b(A), to_b(n))
    syms = rng.choice(SIGN_SYMS)
    neon, acc = rng.choice([("neon_amber", "neon_blue"), ("neon_amber", "neon_still"), ("bulb", "neon_amber"),
                            ("neon_rush", "neon_amber"), ("neon_amber", "neon_drift")])
    glows = NS.blade_sign(mb, fr, a, z0, h, w, syms, neon=neon, accent=acc, kind=rng.choice(["stepped", "round", "stepped"]),
                          bulbs=rng.random() < 0.5, standoff=standoff)
    gb.add_kit(mb, to_g, (0.4, 0.38, 0.35), 0.5)
    col = NEON.get(neon, (1.0, 0.6, 0.3))
    return [{"pos": list(to_g(g)), "color": [round(c, 3) for c in col], "energy": 1.6, "range": 9.0} for g in glows[:1]]


def _roof_dressing(b, boxes, ch, rng, fam, tint, seed, routes, keep, stats, lights):
    masses = [x for x in boxes if x.part["cls"] == "mass" and abs(x.part["rot"][0]) < 0.01 and abs(x.part["rot"][2]) < 0.01]
    if not masses:
        return
    # the tower's top: the widest mass that reaches within 8 m of the highest (not the stair
    # bulkhead standing on the roof)
    hi_top = max(x.part["top"] for x in masses)
    top = max([x for x in masses if x.part["top"] >= hi_top - 8.0], key=lambda x: x.h[0] * x.h[2])
    # the roof the dressing stands on: the highest walkable top over the top mass (its slab, if any)
    roof_y = top.part["top"]
    for x in boxes:
        if x.part["cls"] == "slab" and x.on_or_in((top.c[0], x.part["top"] - 0.01, top.c[2])):
            roof_y = max(roof_y, x.part["top"])
    hx, hz = top.h[0], top.h[2]
    if min(hx, hz) < 3.5:
        return
    # anything else of the building standing on that roof (bulkheads, parapets) is fine; route check:
    lo = [top.c[0] - max(hx, hz) - 2, roof_y - 2, top.c[2] - max(hx, hz) - 2]
    hi = [top.c[0] + max(hx, hz) + 2, roof_y + 40, top.c[2] + max(hx, hz) + 2]
    rd = routes.dist_aabb(lo, hi, reach=30.0)
    ax0, ax2 = top.ax[0], top.ax[2]
    c = (top.c[0], 0.0, top.c[2])

    def xf(p):
        # local Blender-style (a along ax0, b along -ax2, z = world y) -> Godot
        a, bb, z = p
        return (c[0] + ax0[0] * a - ax2[0] * bb, z, c[2] + ax0[2] * a - ax2[2] * bb)
    H = b["height"]
    blocked = hits(lo, hi, keep, 2.0)
    if blocked:
        stats["roof_keepout"] = stats.get("roof_keepout", 0) + 1
        hard = [k for k in keep if k not in DECO_KEEP]
        if H < 30.0 or hits(lo, hi, hard, 2.0):
            return
    if H >= 30.0 and rd >= 10.0 and (H >= 45.0 or rng.random() < 0.6):
        mb = MeshBuilder()
        mbf = MeshBuilder()
        kind = rng.choice(["stepped", "sunburst", "copper", "mast", "stepped"])
        pal = rng.choice(NB.TOWER_PALETTES)
        rect = (-hx, -hz, hx, hz)
        NB.build_crown(mb, rect, roof_y, kind, random.Random(rng.random()), 1, pal)
        NB.build_crown(mbf, rect, roof_y, kind, random.Random(0), 2, pal)
        ch["near"].add_kit(mb, xf, tint, seed)
        ch["far"].add_kit(mbf, xf, tint, seed)
        stats["crowns"] += 1
        # a warm uplight on the crown
        lights.append({"pos": list(xf((0.0, 0.0, roof_y + 1.5))), "color": [1.0, 0.72, 0.42], "energy": 3.0, "range": 26.0, "far": True})
        return
    if blocked:
        return  # (only a crown may stand over the map's rooftop dressing)
    if -2.0 <= H < 60.0 and rd >= 12.0 and rng.random() < 0.55 and min(hx, hz) >= 4.0:
        mb = MeshBuilder()
        sa = rng.choice([-1, 1])
        sb = rng.choice([-1, 1])
        r = rng.uniform(1.6, 2.2)
        NP.water_tower(mb, sa * (hx - r - 1.2), sb * (hz - r - 1.2), roof_y, r=r, tank_h=rng.uniform(3.6, 4.6),
                       leg_h=rng.uniform(3.0, 4.6), lod=1)
        ch["near"].add_kit(mb, xf, tint, seed)
        stats["towers"] += 1


# ------------------------------------------------------------------------------------- export
def make_materials():
    mats = {}
    for n in GM:
        mt = bpy.data.materials.get(n) or bpy.data.materials.new(n)
        mats[n] = mt
    return mats


def to_object(gb, name, mats):
    me = bpy.data.meshes.new(name)
    me.from_pydata([to_b(p) for p in gb.v], [], gb.f)
    used = sorted(set(gb.mat))
    remap = {g: i for i, g in enumerate(used)}
    for g in used:
        me.materials.append(mats[GM[g]])
    me.polygons.foreach_set("material_index", [remap[g] for g in gb.mat])
    uv0 = me.uv_layers.new(name="UVMap")
    uv1 = me.uv_layers.new(name="UV2")
    flat0 = []
    flat1 = []
    cols = []
    for fi, f in enumerate(gb.f):
        for k in range(len(f)):
            u, v = gb.uv[fi][k]
            flat0 += [u, 1.0 - v]              # (the glTF exporter flips V; the game reads it back)
            flat1 += [gb.uv2[fi][0], 1.0 - gb.uv2[fi][1]]
            cols += list(gb.col[fi])
    uv0.data.foreach_set("uv", flat0)
    uv1.data.foreach_set("uv", flat1)
    ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    ca.data.foreach_set("color", cols)
    me.color_attributes.active_color = ca
    me.validate(clean_customdata=False)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def export(ob, path):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_texcoords=True, export_normals=True, export_materials="EXPORT",
                              export_vertex_color="ACTIVE", export_all_vertex_colors=False,
                              export_tangents=False, export_apply=False, export_extras=False)


def check(args, chunks):
    """The route rules, measured on what will be exported (near chunks):
      proud: art vertices within NEAR_ROUTE of a route segment that stand more than PROUD_MAX
             outside every block (the solid the runner meets),
      tops:  up-facing art faces near a route that are neither at a block's top nor inside a block
             (something that looks walkable but isn't, or a floating ledge)."""
    data = json.load(open(args["buildings"]))
    routes = Routes(args["routes"])
    m = json.load(open(args["map"]))
    boxes = [Box(p) for b in data["buildings"] for p in b["parts"]]
    # the map's other solids the art may sit against (dressing it skins, gear roofs)
    for p in m.get("pieces", []):
        if p.get("kind") in ("deco",) or (p.get("kind") == "block" and int(p.get("band", -1)) != -1):
            sz = p.get("size", [1, 1, 1])
            boxes.append(Box({"pos": p["pos"], "size": sz, "rot": p.get("rot", [0, 0, 0]), "top": float(p["pos"][1]) + float(sz[1]) / 2}))
    G = 8.0
    grid = {}
    for bi, bx in enumerate(boxes):
        lo, hi = aabb_of([bx.corner(a, b2, c) for a in (-1, 1) for b2 in (-1, 1) for c in (-1, 1)])
        for gx in range(math.floor(lo[0] / G), math.floor(hi[0] / G) + 1):
            for gz in range(math.floor(lo[2] / G), math.floor(hi[2] / G) + 1):
                grid.setdefault((gx, gz), []).append(bi)

    def outside(p):
        best = 1e9
        for bi in grid.get((math.floor(p[0] / G), math.floor(p[2] / G)), ()):
            bx = boxes[bi]
            d = v_sub(p, bx.c)
            o2 = 0.0
            for k in range(3):
                e = abs(v_dot(d, bx.ax[k])) - bx.h[k]
                if e > 0:
                    o2 += e * e
            best = min(best, math.sqrt(o2))
            if best == 0.0:
                break
        return best

    lim = float(args.get("check_proud", PROUD_MAX))
    near_r = float(args.get("check_near", NEAR_ROUTE))
    proud = []
    tops = []
    checked = 0
    for key, ch in chunks.items():
        gb = ch["near"]
        for fi, f in enumerate(gb.f):
            pts = [gb.v[i] for i in f]
            lo, hi = aabb_of(pts)
            if routes.dist_aabb(lo, hi, reach=near_r + 0.01) > near_r:
                continue
            if GM[gb.mat[fi]] == "noir_emit":
                proud.append({"face": fi, "cell": list(key), "why": "sign/light near a route", "at": [round(c, 2) for c in pts[0]]})
                continue
            checked += 1
            for p in pts:
                if routes.dist_aabb(p, p, reach=near_r + 0.01) <= near_r:
                    o = outside(p)
                    if o > lim + 1e-3:
                        proud.append({"cell": list(key), "out": round(o, 3), "at": [round(c, 2) for c in p]})
                        break
            n = face_normal(pts)
            if n[1] > 0.6:
                ctr = v_mul(v_add(v_add(pts[0], pts[1]), v_add(pts[2], pts[3 % len(pts)])), 0.25)
                on_top = any(abs(bx.part.get("top", 1e9) - ctr[1]) < 0.01 and bx.on_or_in(ctr, 0.02)
                             for bx in (boxes[bi] for bi in grid.get((math.floor(ctr[0] / G), math.floor(ctr[2] / G)), ())))
                below = v_add(ctr, (0.0, -0.02, 0.0))
                covered = outside(v_add(ctr, (0.0, 0.03, 0.0))) == 0.0   # tucked under a slab: not a surface
                if not on_top and not covered and outside(below) > 0.0:
                    tops.append({"cell": list(key), "at": [round(c, 2) for c in ctr]})
    return {"faces_near_routes": checked, "proud": proud[:20], "proud_n": len(proud), "tops": tops[:20], "tops_n": len(tops)}


GLB_IMPORT = """[remap]

importer="scene"
importer_version=1
type="PackedScene"

[params]

meshes/ensure_tangents=false
meshes/generate_lods=false
meshes/create_shadow_meshes=true
meshes/light_baking=0
"""


def write_import(path):
    """Import settings for a chunk: no tangents (the shader builds its own frame), no auto LODs
    (the manifest's far chunks are the LOD), no baking."""
    if not os.path.exists(path + ".import"):
        with open(path + ".import", "w") as f:
            f.write(GLB_IMPORT)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = {}
    i = 0
    while i < len(argv):
        args[argv[i].lstrip("-")] = argv[i + 1]
        i += 2
    out = args.get("out", os.path.join(ROOT, "assets", "art", "noir", "city_8148"))
    os.makedirs(out, exist_ok=True)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    chunks, lights, stats = build(args)
    # real lights are costly in the Compatibility renderer (a pass per light per lit mesh): the crown
    # uplights and every fourth sign; emission and the grade's glow carry the rest
    signs = [l for l in lights if not l.get("far")]
    lights = [l for l in lights if l.get("far")] + signs[::4]
    report = check(args, chunks)
    print("CHECK", json.dumps(report))
    if report["proud"] or report["tops"]:
        print("CHECK FAILED: art breaks the route rules (see above)")
    mats = make_materials()
    res_dir = "res://" + os.path.relpath(out, ROOT).replace(os.sep, "/")
    man_chunks = []
    tot_near = tot_far = 0
    for key in sorted(chunks):
        ch = chunks[key]
        entry = {"cell": list(key)}
        for lod in ("near", "far"):
            gb = ch[lod]
            if not gb.f:
                continue
            name = "chunk_%d_%d_%s" % (key[0], key[1], lod)
            ob = to_object(gb, name, mats)
            export(ob, os.path.join(out, name + ".glb"))
            write_import(os.path.join(out, name + ".glb"))
            bpy.data.objects.remove(ob)
            entry[lod] = "%s/%s.glb" % (res_dir, name)
            entry[lod + "_tris"] = gb.tris()
            if lod == "near":
                tot_near += gb.tris()
            else:
                tot_far += gb.tris()
        man_chunks.append(entry)
    manifest_path = os.path.join(out, "manifest.json")
    man = json.load(open(manifest_path)) if os.path.exists(manifest_path) else {}
    man.update({
        "style": "noir",
        "generator": "tools/blender/art_noir/build_city.py",
        "chunks": man_chunks if not args.get("cells") else man.get("chunks", []) + [c for c in man_chunks if c not in man.get("chunks", [])],
        "lod": {"near_end": NEAR_END, "far_begin": NEAR_END, "margin": 6.0},
        "materials": {n: "res://assets/art/noir/materials/%s.tres" % n for n in GM},
        "replaces": {"kinds": ["block", "windows", "deco"], "band": -1, "surfaces": ["concrete"]},
        "look": man.get("look", "noir"),
        "backdrop_shader": "res://shaders/noir/noir_backdrop.gdshader",
        "backdrop_haze_gain": 1.15,
        "lights": [dict(l, pos=[round(c, 2) for c in l["pos"]]) for l in lights],
        "tris": {"near": tot_near, "far": tot_far},
    })
    with open(manifest_path, "w") as f:
        json.dump(man, f, indent=1)
    print("BUILD_CITY chunks %d  near tris %d  far tris %d  lights %d  %s" % (len(man_chunks), tot_near, tot_far, len(lights), stats))


if __name__ == "__main__":
    main()
