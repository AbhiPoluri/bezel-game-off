"""Synthwave art for a map: kit buildings over the map's real solids, chunked, two levels of detail.

    Blender -b -P tools/blender/art_synth/build_city.py -- \
        --map data/maps/city_8148_gear.json --routes tests/city_8148_gear_routes.json \
        --out assets/art/synth/city_8148 [--cells 4,1;4,2] [--ids p1,p4] [--no-export]

What it makes (assets/art/<style>/<map>/): one near and one far glTF per 96 m cell, sharing the
textures in assets/art/synth/tex/, and manifest.json (see docs/ART_HOOK.md) naming the chunks,
their visibility ranges, the look preset and the map pieces the art draws instead of the game.

Rules (owner, 2026-11-20):
  * What you see is what you stand on. Hulls are the map's own solids, face for face: every roof,
    ledge and beam top sits exactly at its piece's top. The art adds no collision; the game keeps
    every collider and only stops drawing the pieces listed in the manifest.
  * Ornament stays off the routes: within ROUTE_CLEAR (1.5 m) of any route segment nothing stands
    more than FLUSH (0.15 m) off a face; props and signs keep further away still.
  * Hazard chevrons on route roofs at jump edges (gameplay cues), painted on the roof.
  * Gear-only band roofs, set pieces (morphs, chutes, shift props / landmarks) stay the game's.
  * Nothing floats: every ornament is mounted on the face or roof it decorates, and is dropped
    where that face is buried in a neighbour.
Checks at the end (asserts, printed): route tops exact, nothing proud near routes, budget.
"""
import json
import math
import os
import random
import sys
import time

import bpy
import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit_core as K  # noqa: E402
import kit_materials as KM  # noqa: E402
import kit_props as P  # noqa: E402
import kit_signs as S  # noqa: E402
import kit_tower as T  # noqa: E402
import city_export as X  # noqa: E402

ROOT = X.ROOT
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    if name in argv:
        return argv[argv.index(name) + 1]
    return default


MAP = os.path.join(ROOT, arg("--map", "data/maps/city_8148_gear.json"))
ROUTES = os.path.join(ROOT, arg("--routes", "tests/city_8148_gear_routes.json"))
OUT = os.path.join(ROOT, arg("--out", "assets/art/synth/city_8148"))
CELLS = arg("--cells")
IDS = arg("--ids")
EXPORT = "--no-export" not in argv
SEED = int(arg("--seed", "8148"))

CELL = 96.0            # chunk size (m)
ROUTE_CLEAR = 1.5      # owner: within this of a route segment ...
FLUSH = 0.15           # ... nothing stands further than this off a face
ORN_OUT = 0.6          # the deepest face ornament (fins, bands, ribs)
FOG_Y = -14.0          # below this the haze hides everything: no ornament
NEAR_END = 230.0       # near chunk drawn to this distance (m, camera to chunk centre)
FAR_BEGIN = 210.0
EPS = 0.02

NEON_ACCENTS = ["pink", "cyan", "magenta", "violet", "blue", "pink", "cyan", "amber"]


# --------------------------------------------------------------------------------------
# Game (y-up) <-> Blender (z-up). glTF export with +Y up maps Blender (x, y, z) to (x, z, -y), so
# a game point (x, y, z) is built at Blender (x, -z, y) and comes back exactly.
# --------------------------------------------------------------------------------------
def G(v):
    return Vector((v[0], -v[2], v[1]))


def rot_basis(r):
    """Godot's Basis.from_euler(deg, YXZ) == Ry * Rx * Rz (game axes)."""
    rx, ry, rz = (math.radians(a) for a in r)
    return Matrix.Rotation(ry, 3, "Y") @ Matrix.Rotation(rx, 3, "X") @ Matrix.Rotation(rz, 3, "Z")


class Solid:
    """A replaced solid piece in game coordinates (box, extrude or cylinder) with its exact faces."""
    __slots__ = ("p", "id", "kind", "c", "R", "Rt", "h", "tone", "aabb", "faces", "upright", "big", "bld", "top")

    def __init__(self, p):
        self.p = p
        self.id = p["id"]
        self.kind = p["kind"]
        self.c = Vector(p["pos"])
        r = p.get("rot", [0, 0, 0])
        self.R = rot_basis(r)
        self.Rt = self.R.transposed()
        self.upright = abs(r[0]) < 1e-6 and abs(r[2]) < 1e-6
        self.tone = float(p.get("tone", 1.0))
        self.bld = None
        if self.kind in ("block", "deco") and p.get("shape", "box") == "box":
            s = p["size"]
            self.h = Vector((s[0] / 2, s[1] / 2, s[2] / 2))
            self.kind = "box"
        elif self.kind == "cyl" or p.get("shape") == "cyl":
            if self.kind == "deco":
                s = p["size"]
                self.h = Vector((s[0] / 2, s[1] / 2, s[2] / 2))  # (deco cyl: unit cylinder scaled)
            else:
                rad, hh = float(p.get("radius", 1.5)), float(p.get("height", 1.0))
                self.h = Vector((rad, hh / 2, rad))
            self.kind = "cyl"
        else:  # extrude: profile in local xy, from z 0 back to z -depth
            prof = p["profile"]
            xs = [q[0] for q in prof]
            ys = [q[1] for q in prof]
            d = float(p.get("depth", 2.0))
            self.h = None
            self.kind = "extrude"
            loc = [Vector((x, y, z)) for x in (min(xs), max(xs)) for y in (min(ys), max(ys)) for z in (0.0, -d)]
            wp = [self.R @ q + self.c for q in loc]
            self.aabb = (Vector([min(q[i] for q in wp) for i in range(3)]), Vector([max(q[i] for q in wp) for i in range(3)]))
        if self.h is not None:
            corners = [self.R @ Vector((sx * self.h.x, sy * self.h.y, sz * self.h.z)) + self.c for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
            self.aabb = (Vector([min(q[i] for q in corners) for i in range(3)]), Vector([max(q[i] for q in corners) for i in range(3)]))
        self.big = self.kind == "box" and self.upright and min(self.h.x, self.h.z) * 2 >= 2.5 and self.h.y * 2 >= 3.0
        self.top = self.aabb[1].y

    def local(self, q):
        return self.Rt @ (q - self.c)

    def inside(self, q, grow=0.0):
        if self.kind == "box":
            l = self.local(q)
            return abs(l.x) <= self.h.x + grow and abs(l.y) <= self.h.y + grow and abs(l.z) <= self.h.z + grow
        if self.kind == "cyl":
            l = self.local(q)
            return abs(l.y) <= self.h.y + grow and (l.x / max(self.h.x, 1e-6)) ** 2 + (l.z / max(self.h.z, 1e-6)) ** 2 <= (1 + grow / max(self.h.x, 0.05)) ** 2
        lo, hi = self.aabb  # extrude: its bounds (only used for the near-route check)
        return all(lo[i] - grow <= q[i] <= hi[i] + grow for i in range(3))

    def box_faces(self):
        """[(corners ccw from outside, normal, local axis key)] of a box, game coords."""
        h = self.h
        out = []
        for ax, sgn in ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)):
            n = Vector((0, 0, 0))
            n[ax] = sgn
            a1, a2 = [(i) for i in range(3) if i != ax]
            pts = []
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                q = Vector((0, 0, 0))
                q[ax] = sgn * h[ax]
                q[a1] = u * h[a1]
                q[a2] = v * h[a2]
                pts.append(q)
            nw = self.R @ n
            wp = [self.R @ q + self.c for q in pts]
            # make ccw seen from outside
            if (wp[1] - wp[0]).cross(wp[2] - wp[0]).dot(nw) < 0:
                wp.reverse()
            out.append((wp, nw, (ax, sgn)))
        return out


class Grid:
    """Spatial hash over solids' xz bounds."""

    def __init__(self, solids, cell=8.0):
        self.cell = cell
        self.g = {}
        for s in solids:
            lo, hi = s.aabb
            for i in range(int(math.floor(lo.x / cell)), int(math.floor(hi.x / cell)) + 1):
                for k in range(int(math.floor(lo.z / cell)), int(math.floor(hi.z / cell)) + 1):
                    self.g.setdefault((i, k), []).append(s)

    def near(self, q):
        return self.g.get((int(math.floor(q.x / self.cell)), int(math.floor(q.z / self.cell))), ())

    def inside_any(self, q, skip=None, grow=0.0, kinds=("box", "cyl")):
        for s in self.near(q):
            if s is skip or s.kind not in kinds:
                continue
            lo, hi = s.aabb
            if lo.x - grow <= q.x <= hi.x + grow and lo.y - grow <= q.y <= hi.y + grow and lo.z - grow <= q.z <= hi.z + grow and s.inside(q, grow):
                return s
        return None


# --------------------------------------------------------------------------------------
# Map + routes
# --------------------------------------------------------------------------------------
t0 = time.time()
MAPD = json.load(open(MAP))
ROUTED = json.load(open(ROUTES))
pieces = MAPD["pieces"]


def replaced(p):
    k = p.get("kind")
    if k in ("windows",):
        return True
    if k == "deco":
        return True
    if k in ("block", "extrude", "cyl") and int(p.get("band", -1)) == -1 and p.get("surface", "concrete") in ("concrete", "plates"):
        return True
    return False


REPLACED = [p for p in pieces if replaced(p)]
SOLIDS = [Solid(p) for p in REPLACED if p["kind"] != "windows"]
if IDS:
    keep = set(IDS.split(","))
    SOLIDS = [s for s in SOLIDS if s.id in keep]
GRID = Grid(SOLIDS)
BLOCKERS = Grid([s for s in SOLIDS if s.kind == "box"])
print(f"[city] {len(pieces)} pieces, {len(REPLACED)} replaced, {len(SOLIDS)} solids ({time.time() - t0:.1f}s)")

# Route samples every 0.4 m along every route's segments.
route_pts = []
route_wps = {}
for name, wps in ROUTED.items():
    if name.startswith("_") or not isinstance(wps, list):
        continue
    route_wps[name] = wps
    for a, b in zip(wps, wps[1:]):
        A, B = Vector(a[:3]), Vector(b[:3])
        n = max(1, int((B - A).length / 0.4))
        for i in range(n + 1):
            route_pts.append(A.lerp(B, i / n))
RKD = KDTree(len(route_pts))
for i, q in enumerate(route_pts):
    RKD.insert(q, i)
RKD.balance()

# Set pieces and shift scenery the game animates: keep the art away from them.
keep_pts = []
for lm in MAPD.get("shift_landmarks", []):
    keep_pts.append((Vector(lm["pos"]), float(lm.get("r", 8)) + 6.0, float(lm.get("h", 20)) + 10))
for sp in MAPD.get("shift_props", []):
    keep_pts.append((Vector(sp["pos"]), 3.0, 4.0))
for mo in (MAPD.get("gear_config", {}) or {}).get("morphs", []):
    sz = mo.get("size", [4, 1, 4])
    for pose in (mo.get("poses") or {}).values():
        keep_pts.append((Vector(pose["pos"]), max(sz) / 2 + 2.0, max(sz) / 2 + 3.0))
for ch in ROUTED.get("_meta", {}).get("chutes", []):
    keep_pts.append((Vector(ch["edge"]), float(ch.get("len", 6)) + 2.0, 6.0))
for p in pieces:
    if p.get("kind") == "block" and int(p.get("band", -1)) != -1:
        keep_pts.append((Vector(p["pos"]), max(p["size"][0], p["size"][2]) / 2 + 1.5, p["size"][1] / 2 + 2.5))


def kept_out(q, r=0.0):
    for c, rad, hh in keep_pts:
        if (q.x - c.x) ** 2 + (q.z - c.z) ** 2 < (rad + r) ** 2 and abs(q.y - c.y) < hh + r:
            return True
    return False


def route_clear(q, r):
    """No route sample within r of q."""
    return not RKD.find_range(q, r)


def seg_clear(a, b, r, step=0.6):
    n = max(1, int((b - a).length / step))
    for i in range(n + 1):
        q = a.lerp(b, i / n)
        if RKD.find_range(q, r) or kept_out(q, 0.5):
            return False
    return True


# --------------------------------------------------------------------------------------
# Buildings: solids grouped into buildings (style, paint, accent)
# --------------------------------------------------------------------------------------
def group_buildings():
    """Building recovery with the shared extractor (tools/art/extract_buildings.py): its buildings
    for the blocks; extrudes, cylinders and dressing join the building of the block they sit on
    (or touch); anything left over is its own building."""
    import importlib.util
    ext = os.path.join(ROOT, "tools", "art", "extract_buildings.py")
    spec = importlib.util.spec_from_file_location("extract_buildings", ext)
    eb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(eb)
    res = eb.extract(MAPD, kinds_surface=("concrete", "plates"), cell=CELL)
    owner = {}
    for b in res["buildings"]:
        for part in b["parts"]:
            owner[part["id"]] = b["id"]
    for s in SOLIDS:
        s.bld = owner.get(s.id)
    n = 0
    for s in SOLIDS:
        if s.bld is not None:
            continue
        lo, hi = s.aabb
        probes = [s.c, Vector((s.c.x, lo.y - 0.05, s.c.z)), (lo + hi) / 2]
        for q in probes:
            o = BLOCKERS.inside_any(q, skip=s, grow=0.3)
            if o is not None and o.bld is not None:
                s.bld = o.bld
                break
        if s.bld is None:
            s.bld = f"x{n}"
            n += 1


group_buildings()


class Building:
    def __init__(self, bid, solids):
        self.id = bid
        self.solids = solids
        self.r = random.Random(f"{SEED}:{bid}")
        r = self.r
        lo = Vector([min(s.aabb[0][i] for s in solids) for i in range(3)])
        hi = Vector([max(s.aabb[1][i] for s in solids) for i in range(3)])
        self.lo, self.hi = lo, hi
        self.centre = (lo + hi) / 2
        vis_h = hi.y - max(lo.y, FOG_Y)
        foot = max(hi.x - lo.x, hi.z - lo.z)
        if vis_h > 38 and foot > 12:
            self.style = "tower"
        elif vis_h > 18 and foot > 14:
            self.style = "slab"
        else:
            self.style = "stack"
        if r.random() < 0.2:
            self.style = r.choice(["tower", "slab", "stack"])
        # paint: a vertex colour over the clad texture (dark, cool or warm, a few painted)
        pal = {"tower": [(0.22, 0.23, 0.3), (0.18, 0.2, 0.26), (0.26, 0.22, 0.3), (0.2, 0.25, 0.27), (0.3, 0.26, 0.22)],
               "slab": [(0.34, 0.3, 0.36), (0.25, 0.3, 0.33), (0.36, 0.28, 0.24), (0.28, 0.27, 0.3), (0.4, 0.32, 0.3)],
               "stack": [(0.55, 0.5, 0.5), (0.42, 0.44, 0.48), (0.5, 0.42, 0.36), (0.36, 0.4, 0.36), (0.6, 0.55, 0.5), (0.45, 0.36, 0.42)]}[self.style]
        base = r.choice(pal)
        j = r.uniform(0.8, 1.2)
        self.paint = tuple(min(1.0, c * j) for c in base)
        self.clad = {"tower": "metal", "slab": r.choice(["panel", "metal"]), "stack": r.choice(["concrete", "concrete", "panel"])}[self.style]
        self.win = "win_glass" if self.style == "tower" or (self.style == "slab" and r.random() < 0.4) else "win_punch"
        self.win_off = (r.randrange(16) / 16.0, r.randrange(8) / 8.0)
        self.accent = r.choice(NEON_ACCENTS)
        self.accent2 = r.choice([c for c in NEON_ACCENTS if c != self.accent])
        if r.random() < 0.28:
            self.accent2 = r.choice(X.GEARS)
        self.seed = r.random()
        self.neon_level = 2 if (self.style == "tower" and r.random() < 0.5) else (1 if r.random() < 0.9 else 0)
        self.cell = (int(math.floor(self.centre.x / CELL)), int(math.floor(self.centre.z / CELL)))


blds = {}
for s in SOLIDS:
    blds.setdefault(s.bld, []).append(s)
BUILDINGS = [Building(b, ss) for b, ss in blds.items()]
print(f"[city] {len(BUILDINGS)} buildings: " + ", ".join(f"{k} {sum(1 for b in BUILDINGS if b.style == k)}" for k in ("tower", "slab", "stack")))


# --------------------------------------------------------------------------------------
# Chunk mesh builder: kit MB with export materials at fixed indices, a vertex colour per corner
# and a per-face tint index; kit-made faces are remapped onto export materials at the end.
# --------------------------------------------------------------------------------------
X.make_textures(force="--textures" in argv)
EXPORT_MATS = [X.mat(n) for n in X.ALL]
MI = {n: i for i, n in enumerate(X.ALL)}


class CB(K.MB):
    def __init__(self, name):
        super().__init__(name)
        self.colr = self.bm.loops.layers.float_color.new("Col")
        self.tint = self.bm.faces.layers.int.new("tint")   # 0 = kit face to remap, 1 = set
        self.uv2 = self.bm.loops.layers.uv.new("UV2")
        self.seed = 0.5
        self.neon_log = []
        for m in EXPORT_MATS:
            self.mi(m)
        self.tris = 0

    def xface(self, pts_game, mname, uvs, col):
        """A face of this file's own (game coords). UV = metres across the face from its first
        corner (u along its first edge, v across), UV2 = the face's extent: the shaders' edge wear
        and window bays. uvs: only for atlas-mapped faces (chevrons). COLOR = tint rgb, seed a."""
        o = pts_game[0]
        ex = pts_game[1] - o
        if ex.length < 1e-6:
            return None
        ex.normalize()
        ey = pts_game[-1] - o
        ey = ey - ex * ey.dot(ex)
        ey = ey.normalized() if ey.length > 1e-6 else Vector((0, 1, 0))
        loc = [((q - o).dot(ex), (q - o).dot(ey)) for q in pts_game]
        u0 = min(c[0] for c in loc)
        v0 = min(c[1] for c in loc)
        loc = [(c[0] - u0, c[1] - v0) for c in loc]
        ext = (max(c[0] for c in loc), max(c[1] for c in loc))
        f = self.face([G(q) for q in pts_game], EXPORT_MATS[MI[mname]], uv=uvs if uvs is not None and mname == "chevron" else loc)
        if f is None:
            return None
        f[self.tint] = 1
        for l in f.loops:
            l[self.colr] = (col[0], col[1], col[2], self.seed)
            l[self.uv2].uv = (0.0, 0.0) if mname == "chevron" else ext
        return f

    def finish_kit(self, tint, bid="", seed=0.5):
        """Remap every not-yet-processed (kit) face onto export materials: surfaces take the
        building's tint and seed, neon its gas colour (seed per building and colour, so a sign's
        tubes buzz together), holo panels their colour; neon is logged for the colour field."""
        for f in self.bm.faces:
            if f[self.tint]:
                continue
            f[self.tint] = 1
            m = self.mats[f.material_index]
            a = seed
            if m.name.startswith("x_"):
                c = tint
            else:
                ename, c, neon, sign = X.remap(m.name)
                f.material_index = MI[ename]
                if ename == "neon":
                    c = X.hex_lin(X.NEON_HEX.get(neon, "#ff2a8a"))
                    a = random.Random(f"{bid}:{neon}").random()
                    cen = f.calc_center_median()
                    self.neon_log.append((cen.x, cen.z, -cen.y, c, f.calc_area()))
                elif ename == "signs":
                    parts = m.name.split("_")
                    c = X.hex_lin(X.NEON_HEX.get(parts[2] if len(parts) > 2 else "pink", "#ff2a8a"))
                    a = random.Random(f"{bid}:{m.name}").random()
                    for l in f.loops:
                        u, v = l[self.uv].uv
                        l[self.uv].uv = X.sign_uv(sign, min(max(u, 0), 1), min(max(v, 0), 1))
                elif ename in ("metal", "concrete", "panel"):
                    c = tuple(min(1.0, x * 0.7 + y * 0.3) for x, y in zip(c, tint))
            for l in f.loops:
                l[self.colr] = (c[0], c[1], c[2], a)


def neon_tube(mb, pts_game, r, color, segs=6):
    mb.tube([G(q) for q in pts_game], r, KM.neon(color, 12.0), segs=segs)


def kmat(name):
    """A stand-in kit material for geometry this file makes itself (remapped like kit ones)."""
    return {"trim": KM.metal("#0c0d12", 0.4, seams=False, name="trim", rust=0.5),
            "rail": KM.metal("#2a2a30", 0.35, seams=False, name="rail", rust=0.8),
            "ac": KM.plastic("#8a8b80", name="acunit")}[name]


# --------------------------------------------------------------------------------------
# Hulls (exact)
# --------------------------------------------------------------------------------------
def face_hidden(s, wp, nw):
    """A face is hidden only when points just outside it, on a grid at most 1.2 m apart (corners
    included), are all inside other solids: a part-covered roof keeps its face."""
    e1 = wp[1] - wp[0]
    e2 = wp[3] - wp[0]
    n1 = max(2, int(e1.length / 1.2) + 1)
    n2 = max(2, int(e2.length / 1.2) + 1)
    for i in range(n1 + 1):
        for k in range(n2 + 1):
            a = 0.02 + 0.96 * i / n1
            b = 0.02 + 0.96 * k / n2
            q = wp[0] + e1 * a + e2 * b + nw * 0.03
            if not BLOCKERS.inside_any(q, skip=s):
                return False
    return True


def wall_uv(pts, nw, tile, off=(0.0, 0.0)):
    t = Vector((-nw.z, 0, nw.x))
    if t.length < 1e-6:
        t = Vector((1, 0, 0))
    t.normalize()
    return [(q.dot(t) / tile[0] + off[0], q.y / tile[1] + off[1]) for q in pts]


def top_uv(pts, tile):
    return [(q.x / tile[0], -q.z / tile[1]) for q in pts]


def hull_box(mb, s, b, lod):
    """Exact box: roof, walls (windows + a clad cap where it's a building's mass), trims."""
    small = not s.big
    if lod == "far" and (min(s.h.x, s.h.z) * 2 < 1.2 or s.aabb[1].y < FOG_Y - 6):
        return []
    walls = []
    for wp, nw, key in s.box_faces():
        if nw.y < -0.7 and (s.aabb[0].y < FOG_Y or lod == "far"):
            continue  # undersides out of sight
        if face_hidden(s, wp, nw):
            continue
        if small or not s.upright:
            m = "trim" if min(s.h.x, s.h.y, s.h.z) * 2 < 0.7 else b.clad
            col = (0.22, 0.22, 0.26) if m == "trim" else b.paint
            tile = X.TILE[m]
            uv = top_uv(wp, tile) if abs(nw.y) > 0.7 else wall_uv(wp, nw, tile)
            mb.xface(wp, m, uv, col)
            continue
        if nw.y > 0.7:
            mb.xface(wp, "roof", top_uv(wp, X.TILE["roof"]), tuple(min(1, 0.5 + c * 0.35) for c in b.paint))
            continue
        if nw.y < -0.7:
            mb.xface(wp, b.clad, top_uv(wp, X.TILE[b.clad]), b.paint)
            continue
        walls.append((wp, nw))
        y0 = min(q.y for q in wp)
        y1 = max(q.y for q in wp)
        cap = 0.9 if (y1 - y0) > 4.0 else 0.0
        spec = X.WIN[b.win]
        wtile = (spec["cols"] * spec["bay"], spec["floors"] * spec["floor"])
        bot = [q for q in wp if q.y < (y0 + y1) / 2]
        top = [q for q in wp if q.y >= (y0 + y1) / 2]
        # order: bottom pair then top pair, keeping ccw: wp is ccw; rebuild as a0 a1 b1 b0
        a0, a1 = sorted(bot, key=lambda q: wp.index(q))
        # a ccw quad from wp: find the bottom edge direction as in wp order
        i0 = wp.index(a0)
        if wp[(i0 + 1) % 4] is not a1:
            a0, a1 = a1, a0
        b1 = next(q for q in top if abs(q.x - a1.x) < 1e-4 and abs(q.z - a1.z) < 1e-4)
        b0 = next(q for q in top if abs(q.x - a0.x) < 1e-4 and abs(q.z - a0.z) < 1e-4)
        if cap > 0:
            m0 = Vector((a0.x, y1 - cap, a0.z))
            m1 = Vector((a1.x, y1 - cap, a1.z))
            if y1 - cap > FOG_Y - 10 or lod == "near":
                mb.xface([a0, a1, m1, m0], b.win, wall_uv([a0, a1, m1, m0], nw, wtile, b.win_off), (1, 1, 1))
            mb.xface([m0, m1, b1, b0], b.clad, wall_uv([m0, m1, b1, b0], nw, X.TILE[b.clad]), b.paint)
        else:
            mb.xface([a0, a1, b1, b0], b.win, wall_uv([a0, a1, b1, b0], nw, wtile, b.win_off), (1, 1, 1))
    return walls


def hull_cyl(mb, s, b, lod):
    if lod == "far" and s.h.x < 1.0:
        return
    segs = 16 if s.h.x < 1.5 else 28
    ring = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        ring.append((math.cos(a), math.sin(a)))
    loc_b = [Vector((x * s.h.x, -s.h.y, z * s.h.z)) for x, z in ring]
    loc_t = [Vector((x * s.h.x, s.h.y, z * s.h.z)) for x, z in ring]
    wb = [s.R @ q + s.c for q in loc_b]
    wt = [s.R @ q + s.c for q in loc_t]
    m = b.clad
    tile = X.TILE[m]
    circ = 2 * math.pi * s.h.x
    for i in range(segs):
        j = (i + 1) % segs
        pts = [wb[i], wt[i], wt[j], wb[j]]
        n = (pts[1] - pts[0]).cross(pts[3] - pts[0])
        mid = sum(pts, Vector()) / 4
        if n.dot(mid - s.c) < 0:
            pts.reverse()
        u0, u1 = circ * i / segs / tile[0], circ * (i + 1) / segs / tile[0]
        mb.xface(pts, m, wall_uv(pts, (mid - s.c).normalized(), tile), b.paint)
    top = list(wt)
    if (top[1] - top[0]).cross(top[2] - top[0]).dot(s.R @ Vector((0, 1, 0))) < 0:
        top.reverse()
    mb.xface(top, "roof", top_uv(top, X.TILE["roof"]), b.paint)


def hull_extrude(mb, s, b, lod):
    p = s.p
    prof = [Vector((q[0], q[1], 0.0)) for q in p["profile"]]
    d = float(p.get("depth", 2.0))
    if lod == "far" and d < 1.0 and max(q.y for q in prof) - min(q.y for q in prof) < 3:
        return
    front = [s.R @ q + s.c for q in prof]
    back = [s.R @ (q + Vector((0, 0, -d))) + s.c for q in prof]
    cen = sum(front + back, Vector()) / (2 * len(front))
    m = b.clad
    tile = X.TILE[m]

    def put(pts):
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.length < 1e-9:
            return
        mid = sum(pts, Vector()) / len(pts)
        if n.dot(mid - cen) < 0:
            pts = pts[::-1]
            n = -n
        n.normalize()
        if n.y > 0.7:
            mb.xface(pts, "roof", top_uv(pts, X.TILE["roof"]), b.paint)
        else:
            mb.xface(pts, m, top_uv(pts, tile) if abs(n.y) > 0.7 else wall_uv(pts, n, tile), b.paint)
    put(list(front))
    put(list(back))
    k = len(prof)
    for i in range(k):
        j = (i + 1) % k
        put([front[i], front[j], back[j], back[i]])


# --------------------------------------------------------------------------------------
# Ornament (kit pieces on far-from-route faces, flush trims everywhere)
# --------------------------------------------------------------------------------------
def wall_frame(wp, nw):
    """Bottom-left origin, horizontal tangent t, width, y0, y1 of a vertical quad."""
    t = Vector((-nw.z, 0, nw.x)).normalized()
    ys = [q.y for q in wp]
    us = [q.dot(t) for q in wp]
    y0, y1 = min(ys), max(ys)
    u0, u1 = min(us), max(us)
    base = next(q for q in wp if abs(q.dot(t) - u0) < 1e-4 and abs(q.y - y0) < 1e-4)
    return base, t, u1 - u0, y0, y1


def mounted(s, q, nw, out):
    """Point q on the face, ornament reaching `out` from it: not buried in a neighbour."""
    return not BLOCKERS.inside_any(q + nw * max(out * 0.5, 0.05), skip=s)


def face_ornament(mb, s, b, wp, nw, roof_edge):
    r = b.r
    base, t, W, y0, y1 = wall_frame(wp, nw)
    ylo = max(y0, FOG_Y)
    if y1 - ylo < 2.0 or W < 2.0:
        return
    # 1) flush trims, allowed everywhere: a neon strip under the roof edge (0.13 m proud)
    if roof_edge and b.neon_level > 0 and y1 > FOG_Y + 3:
        yy = y1 - 0.22
        p0 = base + t * 0.25 + Vector((0, yy - base.y, 0)) + nw * 0.08
        p1 = base + t * (W - 0.25) + Vector((0, yy - base.y, 0)) + nw * 0.08
        if mounted(s, p0 - nw * 0.08, nw, 0.1) and mounted(s, p1 - nw * 0.08, nw, 0.1) and not kept_out((p0 + p1) / 2, 0.5):
            neon_tube(mb, [p0, p1], 0.065, b.accent if r.random() < 0.75 else b.accent2, segs=5)
    # 2) proud ornament, floor by floor, only where clear of every route by ROUTE_CLEAR + depth
    clear_r = ROUTE_CLEAR + ORN_OUT + 0.1
    fl = 3.5 if b.style != "stack" else 3.1
    floors = []
    y = math.ceil(ylo / fl) * fl
    while y < y1 - 0.5:
        floors.append(y)
        y += fl
    if not floors:
        return

    def at(u, yv, out=0.0):
        return base + t * u + Vector((0, yv - base.y, 0)) + nw * out

    def free(u, ya, yb, out):
        a, c = at(u, ya, out), at(u, yb, out)
        return seg_clear(a, c, ROUTE_CLEAR + 0.25) and mounted(s, at(u, (ya + yb) / 2), nw, out) and mounted(s, at(u, ya + 0.1), nw, out) and mounted(s, at(u, yb - 0.1), nw, out)

    def span_free(u0, u1, ya, yb, out):
        """free() all along a horizontal run (every metre), not just at its ends."""
        n = max(1, int(abs(u1 - u0) / 1.0))
        return all(free(u0 + (u1 - u0) * i / n, ya, yb, out) for i in range(n + 1))

    trim = kmat("trim")
    if b.style == "tower":
        # vertical fins every few metres + horizontal bands every 4 floors
        every = r.choice([3.2, 4.8, 6.4])
        n = int(W // every)
        for i in range(1, n + 1):
            u = i * W / (n + 1)
            run = []
            for fy in floors + [y1]:
                ok = fy < y1 and free(u, fy, min(fy + fl, y1), 0.45)
                if ok:
                    run.append(fy)
                if (not ok or fy == floors[-1]) and run:
                    ya, yb = run[0], min(run[-1] + fl, y1 - 0.1)
                    if yb - ya > 2.0:
                        p = at(u, ya, 0.22)
                        q = at(u, yb, 0.22)
                        mb.beam(G(p), G(q), 0.22, 0.45, trim, up=tuple(G(nw) - Vector((0, 0, 0))))
                    run = []
        band_every = r.choice([3, 4, 6])
        for k, fy in enumerate(floors):
            if k % band_every or fy < ylo + 1:
                continue
            ok = span_free(0.0, W, fy - 0.3, fy + 0.3, 0.35)
            if ok:
                mb.beam(G(at(0.0, fy, 0.17)), G(at(W, fy, 0.17)), 0.45, 0.34, trim, up=(0, 0, 1))
                if b.neon_level >= 2 and r.random() < 0.35:
                    neon_tube(mb, [at(0.1, fy - 0.3, 0.3), at(W - 0.1, fy - 0.3, 0.3)], 0.05, b.accent2, segs=5)
    elif b.style == "slab":
        # louvre blades over every second floor on some faces
        if r.random() < 0.6:
            for k, fy in enumerate(floors):
                if k % 2:
                    continue
                if span_free(0.4, W - 0.4, fy + 0.4, fy + 1.65, 0.5):  # (the blades span fy+0.5 .. fy+1.54)
                    for j in range(3):
                        zz = fy + 0.7 + j * 0.32
                        mb.beam(G(at(0.4, zz, 0.3)), G(at(W - 0.4, zz, 0.3)), 0.4, 0.05, trim, up=tuple(G(nw)))
        # floor-slab lips (flush: allowed anywhere)
        for fy in floors[::2]:
            if fy > ylo + 0.5 and mounted(s, at(W / 2, fy), nw, 0.1):
                mb.beam(G(at(0.0, fy, 0.04)), G(at(W, fy, 0.04)), 0.2, 0.12, trim, up=(0, 0, 1))
    else:
        # stack: slab lips, hanging AC units, the odd balcony
        for fy in floors:
            if fy > ylo + 0.5 and mounted(s, at(W / 2, fy), nw, 0.1):
                mb.beam(G(at(0.0, fy, 0.04)), G(at(W, fy, 0.04)), 0.2, 0.12, kmat("trim"), up=(0, 0, 1))
        acm = kmat("ac")
        for _ in range(r.randint(1, 4) if W > 4 else 0):
            u = r.uniform(0.8, W - 0.8)
            fy = r.choice(floors)
            yy = fy + r.uniform(0.6, 2.0)
            if yy > y1 - 1.2 or not free(u, yy - 0.5, yy + 0.5, 1.0):
                continue
            p = at(u, yy, 0.32)
            mb.box(G(p), (1.0, 0.6, 0.7), acm, rz=math.atan2(G(t).y, G(t).x))
            mb.beam(G(at(u, yy - 0.42, 0.0)), G(at(u, yy - 0.42, 0.6)), 0.05, 0.05, trim)
        if W > 6 and r.random() < 0.35 and len(floors) > 2:
            u0 = r.uniform(0.5, W * 0.4)
            u1 = min(W - 0.5, u0 + r.uniform(3, 6))
            for fy in floors[1:-1]:
                if r.random() < 0.5 or not span_free(u0, u1, fy, fy + 1.1, 1.4):
                    continue
                pts = [at(u0, fy, 0), at(u1, fy, 0), at(u1, fy, 1.3), at(u0, fy, 1.3)]
                mb.prism([(G(q).x, G(q).y) for q in pts], fy - 0.18, fy, KM.concrete(0.09, 0.6), top=KM.concrete(0.09, 0.6), bottom=KM.concrete(0.09, 0.6), perimeter_uv=False)
                q0, q1 = at(u0, fy, 1.25), at(u1, fy, 1.25)
                rail = kmat("rail")
                k = int((u1 - u0) / 1.0)
                for i in range(k + 1):
                    pp = q0.lerp(q1, i / max(k, 1))
                    mb.beam(G(pp), G(pp + Vector((0, 1.05, 0))), 0.04, 0.04, rail)
                mb.beam(G(q0 + Vector((0, 1.05, 0))), G(q1 + Vector((0, 1.05, 0))), 0.06, 0.06, rail)
    # 3) signs: one in a while on a tall clear face
    if y1 - ylo > 10 and W > 5 and r.random() < (0.35 if b.style != "stack" else 0.25):
        u = r.uniform(1.5, W - 1.5)
        h = r.uniform(5, min(14, y1 - ylo - 3))
        z0 = r.uniform(ylo + 2, y1 - h - 1)
        kind = r.random()
        if kind < 0.45:
            w = r.uniform(1.6, 2.8)
            dout = r.uniform(0.9, 1.6)
            reach = dout + w + 0.3
            if all(free(u, z, z + 0.1, reach) and route_clear(at(u, z, reach / 2), ROUTE_CLEAR + reach / 2 + 0.5) for z in (z0, z0 + h / 2, z0 + h)):
                pal = [b.accent, b.accent2, r.choice(X.GEARS)]
                S.blade_sign(mb, (G(at(u, 0)).x, G(at(u, 0)).y), (G(nw).x, G(nw).y), h, w, pal, r, z0, depth_out=dout)
        elif kind < 0.75:
            w = r.uniform(3, min(8, W - 1))
            hh = r.uniform(2.5, 5)
            if u - w / 2 > 0.3 and u + w / 2 < W - 0.3 and all(span_free(u - w / 2, u + w / 2, z, z + 0.1, 0.9) for z in (z0, z0 + hh / 2, z0 + hh)):
                S.holo_panel(mb, (G(at(u, 0)).x, G(at(u, 0)).y), (G(nw).x, G(nw).y), w, hh, z0,
                             r.choice(X.SIGN_KINDS), b.accent, b.accent2, out=0.5)
        else:
            size = r.uniform(2.5, 4.5)
            if size / 2 + 0.3 < u < W - size / 2 - 0.3 and all(span_free(u - size / 2, u + size / 2, z, z + 0.1, 0.5) for z in (z0, z0 + size / 2, z0 + size)):
                S.wall_neon(mb, (G(at(u, 0)).x, G(at(u, 0)).y), (G(nw).x, G(nw).y), z0 + size / 2, r.choice(["ring", "arrow", "chev", "tri", "wave"]), size, b.accent)


def corner_ribs(mb, s, b):
    """Towers: ribs up the block's vertical edges (with a neon line on some), where clear."""
    if not s.big or s.aabb[1].y < FOG_Y + 8:
        return
    if b.style != "tower":
        # slabs and stacks: now and then a bare neon line up a corner (no rib)
        r = b.r
        y0, y1 = max(s.aabb[0].y, FOG_Y), s.aabb[1].y
        for sx, sz in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            if b.neon_level == 0 or r.random() > 0.22:
                continue
            corner = s.R @ Vector((sx * s.h.x, 0, sz * s.h.z)) + s.c
            n = (s.R @ Vector((sx, 0, sz))).normalized()
            q0 = Vector((corner.x, y0 + 0.5, corner.z)) + n * 0.1
            q1 = Vector((corner.x, y1 - 0.4, corner.z)) + n * 0.1
            if seg_clear(q0, q1, ROUTE_CLEAR + 0.3) and not BLOCKERS.inside_any((q0 + q1) / 2 + n * 0.2, skip=s):
                neon_tube(mb, [q0, q1], 0.06, b.accent2 if r.random() < 0.5 else b.accent, segs=5)
        return
    r = b.r
    y0, y1 = max(s.aabb[0].y, FOG_Y), s.aabb[1].y
    for sx, sz in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        corner = s.R @ Vector((sx * s.h.x, 0, sz * s.h.z)) + s.c
        n = (s.R @ Vector((sx, 0, sz))).normalized()
        p0 = Vector((corner.x, y0, corner.z)) + n * 0.25
        p1 = Vector((corner.x, y1 + 0.0, corner.z)) + n * 0.25
        if not seg_clear(p0, p1, ROUTE_CLEAR + 0.5):
            continue
        if BLOCKERS.inside_any(p0 + n * 0.3 + Vector((0, 2, 0)), skip=s) or BLOCKERS.inside_any((p0 + p1) / 2 + n * 0.3, skip=s) or BLOCKERS.inside_any(p1 + n * 0.3 - Vector((0, 1, 0)), skip=s):
            continue
        mb.beam(G(p0), G(p1 - Vector((0, 0.02, 0))), 0.5, 0.5, kmat("trim"), up=tuple(G(n)))
        if b.neon_level >= 1 and r.random() < (0.6 if b.neon_level == 2 else 0.25):
            q0 = p0 + n * 0.3 + Vector((0, 0.5, 0))
            q1 = p1 + n * 0.3 - Vector((0, 0.4, 0))
            neon_tube(mb, [q0, q1], 0.06, b.accent, segs=6)


def roof_dress(mb, s, b, lod):
    """Props on a roof (uncovered top of a building block) away from routes; masts and aviation
    lights on tops nobody reaches."""
    if not s.big or s.aabb[1].y < FOG_Y + 4:
        return
    top = s.aabb[1].y
    c = s.c + Vector((0, s.h.y, 0))
    # covered?
    if BLOCKERS.inside_any(c + Vector((0, 0.1, 0)), skip=s):
        return
    r = b.r
    hx, hz = s.h.x, s.h.z
    area = 4 * hx * hz
    yaw = math.atan2(-(s.R @ Vector((1, 0, 0))).z, (s.R @ Vector((1, 0, 0))).x)  # game x-axis angle in Blender xy

    def world(lx, lz):
        return s.R @ Vector((lx, s.h.y, lz)) + s.c

    def roof_ok(lx, lz, rad):
        if abs(lx) + rad > hx - 0.4 or abs(lz) + rad > hz - 0.4:
            return False
        q = world(lx, lz)
        for dx, dz in ((0, 0), (rad, 0), (-rad, 0), (0, rad), (0, -rad)):
            qq = world(lx + dx, lz + dz) + Vector((0, 0.3, 0))
            if BLOCKERS.inside_any(qq, skip=s):
                return False
        return route_clear(q + Vector((0, 0.8, 0)), rad + ROUTE_CLEAR + 1.5) and not kept_out(q, rad + 1)

    if lod == "near" and area > 25:
        n = int(min(area / 40.0, 10) * r.uniform(0.6, 1.2))
        placed = []
        for _ in range(n * 4):
            if len(placed) >= n:
                break
            lx = r.uniform(-hx, hx)
            lz = r.uniform(-hz, hz)
            k = r.random()
            rad = 1.2 if k < 0.45 else 0.6 if k < 0.62 else 1.0 if k < 0.76 else 2.4 if k < 0.84 else 1.3
            if any((lx - px) ** 2 + (lz - pz) ** 2 < (rad + pr + 0.8) ** 2 for px, pz, pr in placed):
                continue
            if not roof_ok(lx, lz, rad):
                continue
            q = G(world(lx, lz))
            pos = (q.x, q.y, q.z)
            if k < 0.45:
                P.ac_unit(mb, pos, rz=yaw + r.choice([0, math.pi / 2]))
            elif k < 0.62:
                P.vent_stack(mb, pos, r.uniform(0.2, 0.4), r.uniform(0.8, 2.2))
            elif k < 0.76:
                P.mushroom_fan(mb, pos, r.uniform(0.5, 0.9))
            elif k < 0.84 and not any(pr > 2 for _, _, pr in placed):
                P.water_tank(mb, pos, r.uniform(1.3, 2.0), r.uniform(2.5, 3.8))
            else:
                P.dish(mb, pos, r.uniform(0.6, 1.2), r.uniform(0, 6.28), r.uniform(0.3, 0.9))
            placed.append((lx, lz, rad))
    # masts on high tops nobody reaches (no route within 45 m horizontally below top - 8)
    hits = RKD.find_range(c, 60.0)
    reach = max([route_pts[i].y for _, i, d in hits if Vector((route_pts[i].x - c.x, route_pts[i].z - c.z)).length < 45] or [-99])
    if top > reach + 10 and area > 60 and b.style in ("tower", "slab") and r.random() < 0.7 and roof_ok(0, 0, 2.0):
        q = G(world(0, 0))
        h = r.uniform(10, 26) * (1.4 if b.style == "tower" else 0.8)
        if lod == "near":
            T.lattice_mast(mb, (q.x, q.y, q.z), h, 2.2, kmat("trim"), KM.emissive_flat("redline", 30.0))
        else:
            mb.beam((q.x, q.y, q.z), (q.x, q.y, q.z + h), 1.0, 1.0, kmat("trim"))
            mb.box((q.x, q.y, q.z + h + 0.3), (0.5, 0.5, 0.5), KM.emissive_flat("redline", 30.0))


# --------------------------------------------------------------------------------------
# Chevrons at jump edges on route roofs
# --------------------------------------------------------------------------------------
def chevrons(builders):
    n = 0
    done = []
    for name, wps in route_wps.items():
        for i in range(len(wps) - 1):
            w = wps[i]
            flags = w[3] if len(w) > 3 and isinstance(w[3], dict) else {}
            if not flags.get("jump"):
                continue
            a = Vector(w[:3])
            nb = Vector(wps[i + 1][:3])
            d = Vector((nb.x - a.x, 0, nb.z - a.z))
            if d.length < 0.5:
                continue
            d.normalize()
            # the roof under the take-off
            roof = None
            for s in GRID.near(a):
                if s.kind == "box" and s.upright and abs(s.top - a.y) < 0.05 and s.inside(Vector((a.x, s.top - 0.01, a.z))):
                    roof = s
            if roof is None or any((a - q).length < 3.0 for q in done):
                continue
            # walk to the edge along the jump direction
            e = Vector(a)
            step = 0.1
            k = 0
            while k < 200 and roof.inside(Vector((e.x, roof.top - 0.01, e.z)) + d * step):
                e += d * step
                k += 1
            side = Vector((-d.z, 0, d.x))
            wdt, ln = 4.2, 1.7
            cen = e - d * 1.25
            y = roof.top + 0.012
            corners = [cen - side * wdt / 2 - d * ln / 2, cen + side * wdt / 2 - d * ln / 2, cen + side * wdt / 2 + d * ln / 2, cen - side * wdt / 2 + d * ln / 2]
            if not all(roof.inside(Vector((q.x, roof.top - 0.01, q.z))) for q in corners):
                wdt, ln = 1.4, 1.0
                corners = [cen - side * wdt / 2 - d * ln / 2, cen + side * wdt / 2 - d * ln / 2, cen + side * wdt / 2 + d * ln / 2, cen - side * wdt / 2 + d * ln / 2]
                if not all(roof.inside(Vector((q.x, roof.top - 0.01, q.z))) for q in corners):
                    continue
            corners = [Vector((q.x, y, q.z)) for q in corners]
            g = flags.get("gear", wps[i + 1][3].get("gear") if len(wps[i + 1]) > 3 and isinstance(wps[i + 1][3], dict) else None)
            gear = X.GEARS[int(g)] if g is not None and 0 <= int(g) < 4 else "drift"
            # u runs across (chevron strip's long axis), points along d (the strip's chevrons point +v)
            nchev = max(1, round(wdt / 1.05))  # chevrons ~1 m apart, as many as fit
            uvs = [X.chevron_uv(gear, 0.0, 0.0), X.chevron_uv(gear, nchev / 4.0, 0.0), X.chevron_uv(gear, nchev / 4.0, 1.0), X.chevron_uv(gear, 0.0, 1.0)]
            cell = (int(math.floor(cen.x / CELL)), int(math.floor(cen.z / CELL)))
            mb = builders.get((cell, "near"))
            if mb is None:
                continue
            # chevron points along +v in the texture: map v along the jump direction
            mb.xface(corners, "chevron", uvs, (1, 1, 1))
            done.append(a)
            n += 1
    return n


# --------------------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------------------
# --------------------------------------------------------------------------------------
# Skyline: kit towers in a ring outside the map (unreachable: no routes, nothing to stand on),
# standing in for the game's plain backdrop blocks. Cheap on purpose (~500 tris each): chamfered
# setback tiers wearing the window shader, a neon ring at every setback, the kit's crowns
# (blade / slope / halo) and lattice masts. Taller and denser on the sun's side (west), so the
# banded sun sets behind a silhouette.
# --------------------------------------------------------------------------------------
SKY_BASE = -80.0


def skyline_tower(mb, cx, cz, w, d, h, r, accent):
    yaw = r.uniform(0, math.pi / 2) if r.random() < 0.4 else 0.0

    def poly_xz(cx, cz, w, d, ch):
        base = K.chamfer(K.rect(0, 0, w, d), ch)
        out = []
        for x, z in base:
            out.append((cx + x * math.cos(yaw) - z * math.sin(yaw), cz + x * math.sin(yaw) + z * math.cos(yaw)))
        return out

    def tier(poly, y0, y1, mname, top="metal"):
        n = len(poly)
        for i in range(n):
            ax, az = poly[i]
            bx, bz = poly[(i + 1) % n]
            if math.hypot(bx - ax, bz - az) < 0.3:
                continue
            q = [Vector((ax, y0, az)), Vector((bx, y0, az * 0 + bz)), Vector((bx, y1, bz)), Vector((ax, y1, az))]
            # ccw from outside: the polygon is ccw in (x, z) seen from -y... test and flip
            nrm = (q[1] - q[0]).cross(q[3] - q[0])
            c = Vector(((ax + bx) / 2, 0, (az + bz) / 2))
            cen = Vector((sum(p[0] for p in poly) / n, 0, sum(p[1] for p in poly) / n))
            if nrm.dot(c - cen) < 0:
                q = [q[1], q[0], q[3], q[2]]
            mb.xface(q, mname, None, (0.22, 0.2, 0.3))
        tp = [Vector((x, y1, z)) for x, z in poly]
        if (tp[1] - tp[0]).cross(tp[2] - tp[0]).y < 0:
            tp.reverse()
        mb.xface(tp, top, None, (0.18, 0.17, 0.24))

    def ring(poly, y, color, rad=0.25):
        pts = [Vector((x, y, z)) for x, z in poly]
        cen = sum(pts, Vector()) / len(pts)
        pts = [cen + (q - cen) * (1 + 0.6 / max((q - cen).length, 1)) for q in pts]
        neon_tube(mb, pts + [pts[0]], rad, color, segs=4)

    tiers = r.choice([2, 3, 3, 4]) if h > 70 else r.choice([1, 2])
    y = SKY_BASE
    ww, dd = w, d
    win = "win_glass" if r.random() < 0.65 else "win_punch"
    shaft = SKY_BASE + (h - SKY_BASE) * r.uniform(0.82, 0.92)
    th = (shaft - y) / tiers
    cx0, cz0 = cx, cz
    poly = None
    for k in range(tiers):
        poly = poly_xz(cx0, cz0, ww, dd, min(ww, dd) * r.choice([0.0, 0.12, 0.25]))
        tier(poly, y, y + th, win)
        if k == tiers - 1 or r.random() < 0.8:
            ring(poly, y + th + 0.3, accent if r.random() < 0.7 else r.choice(NEON_ACCENTS))
        y += th
        ww *= r.uniform(0.68, 0.85)
        dd *= r.uniform(0.68, 0.85)
        if r.random() < 0.4:
            cx0 += r.uniform(-0.15, 0.15) * w
            cz0 += r.uniform(-0.15, 0.15) * d
    bp = [(x, -z) for x, z in poly]
    metal = KM.metal("#1a1c26", 0.3, seams=False, name="crown", rust=0.3)
    neon = KM.neon(accent, 14.0)
    kind = r.random()
    rise = max(8.0, h - y)
    if kind < 0.35:
        T.crown_blade(mb, bp, y, rise * 1.4, r.uniform(0, 6.28), metal, neon)
    elif kind < 0.65:
        T._sloped_crown(mb, bp, y, rise, (math.cos(r.uniform(0, 6.28)), math.sin(r.uniform(0, 6.28))), metal, neon, metal)
    elif kind < 0.85:
        top = T.crown_halo(mb, bp, y, metal, KM.metal("#0c0d12", 0.4, seams=False, name="trim", rust=0.3), neon, r)
        c = K.centroid(bp)
        T.lattice_mast(mb, (c[0], c[1], top), r.uniform(10, 25), 2.0, KM.metal("#0c0d12", 0.4, seams=False, name="trim", rust=0.3), KM.emissive_flat("redline", 30.0))
    else:
        c = K.centroid(bp)
        T.lattice_mast(mb, (c[0], c[1], y), r.uniform(15, 35), 2.6, KM.metal("#0c0d12", 0.4, seams=False, name="trim", rust=0.3), KM.emissive_flat("redline", 30.0))


def skyline(builders):
    r = random.Random(SEED * 7 + 1)
    lo = Vector((min(s.aabb[0].x for s in SOLIDS), 0, min(s.aabb[0].z for s in SOLIDS)))
    hi = Vector((max(s.aabb[1].x for s in SOLIDS), 0, max(s.aabb[1].z for s in SOLIDS)))
    placed = []
    n = 0
    for _ in range(1400):
        if n >= 64:
            break
        # a point in the ring 60-260 m outside the map's bounds, the west side twice as likely
        side = r.choice(["w", "w", "e", "n", "s"])
        dist = 60 + (r.random() ** 1.6) * 200
        if side == "w":
            x, z = lo.x - dist, r.uniform(lo.z - 200, hi.z + 200)
        elif side == "e":
            x, z = hi.x + dist, r.uniform(lo.z - 200, hi.z + 200)
        elif side == "n":
            x, z = r.uniform(lo.x - 200, hi.x + 200), lo.z - dist
        else:
            x, z = r.uniform(lo.x - 200, hi.x + 200), hi.z + dist
        w = r.uniform(18, 38)
        d = w * r.uniform(0.6, 1.0)
        if any(math.hypot(x - px, z - pz) < (w + pw) * 0.75 for px, pz, pw in placed):
            continue
        near_edge = max(lo.x - x, x - hi.x, lo.z - z, z - hi.z)
        h = r.uniform(40, 120) + (near_edge - 60) * 0.35 + (60 if side == "w" and r.random() < 0.5 else 0)
        accent = r.choice(NEON_ACCENTS + X.GEARS[:1])
        cell = (int(math.floor(x / CELL)), int(math.floor(z / CELL)))
        for lod in ("near", "far"):
            key = (cell, lod)
            if key not in builders:
                builders[key] = CB(f"synth_{cell[0]}_{cell[1]}_{lod}")
            mb = builders[key]
            mb.seed = r.random()
            rr = random.Random(f"sky{n}")
            skyline_tower(mb, x, z, w, d, h, rr, accent)
            mb.finish_kit((0.2, 0.2, 0.28), f"sky{n}", mb.seed)
        placed.append((x, z, w))
        n += 1
    print(f"[city] skyline towers {n}")


FIELD_RECT = (-40.0, -40.0, 560.0, 560.0)   # x0, z0, width, depth (m)
FIELD_Y = (-20.0, 120.0)                     # height = y0 + a * range
FIELD_PX = 256


def bake_neon_field(builders):
    """Top-down neon colour field for the synth shaders' fake reflections: every neon face splats
    its colour x area into a 256^2 grid over the map, blurred (~7 m); alpha = the neon's mean
    height there. Written to <out>/neon_field.png (rgb sqrt-encoded)."""
    import numpy as np
    n = FIELD_PX
    acc = np.zeros((n, n, 3), np.float32)
    hw = np.zeros((n, n), np.float32)
    w = np.zeros((n, n), np.float32)
    for mb in builders.values():
        for x, y, z, c, area in mb.neon_log:
            i = int((x - FIELD_RECT[0]) / FIELD_RECT[2] * n)
            k = int((z - FIELD_RECT[1]) / FIELD_RECT[3] * n)
            if 0 <= i < n and 0 <= k < n:
                acc[k, i] += np.array(c) * area
                hw[k, i] += y * area
                w[k, i] += area
    sig = 3.2
    r = int(sig * 3)
    ker = np.exp(-0.5 * (np.arange(-r, r + 1) / sig) ** 2)
    ker /= ker.sum()

    def blur(a):
        a = np.apply_along_axis(lambda v: np.convolve(v, ker, mode="same"), 0, a)
        return np.apply_along_axis(lambda v: np.convolve(v, ker, mode="same"), 1, a)
    for ch in range(3):
        acc[..., ch] = blur(acc[..., ch])
    hb = blur(hw)
    wb = blur(w)
    height = np.where(wb > 1e-6, hb / np.maximum(wb, 1e-6), FIELD_Y[0])
    gain = 1.0 / max(np.percentile(acc.max(axis=2), 99.5), 1e-6)
    col = np.clip(acc * gain, 0, 1)
    out = np.zeros((n, n, 4), np.float32)
    out[..., :3] = np.sqrt(col)
    out[..., 3] = np.clip((height - FIELD_Y[0]) / FIELD_Y[1], 0, 1)
    os.makedirs(OUT, exist_ok=True)
    im = bpy.data.images.new("neon_field", n, n, alpha=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(out[::-1].ravel())  # (Blender rows run bottom-up: z0 lands on the image's top row, the shader's v 0)
    im.filepath_raw = os.path.join(OUT, "neon_field.png")
    im.file_format = "PNG"
    im.save()
    print(f"[city] neon field: {sum(len(mb.neon_log) for mb in builders.values())} neon faces")


def build_all():
    builders = {}
    sel = None
    if CELLS:
        sel = {tuple(int(v) for v in c.split(",")) for c in CELLS.split(";")}
    for bi, b in enumerate(BUILDINGS):
        if sel and b.cell not in sel:
            continue
        for lod in ("near", "far"):
            key = (b.cell, lod)
            if key not in builders:
                builders[key] = CB(f"synth_{b.cell[0]}_{b.cell[1]}_{lod}")
            mb = builders[key]
            mb.seed = b.seed
            for s in b.solids:
                if s.kind == "box":
                    walls = hull_box(mb, s, b, lod)
                    if lod == "near" or s.big:
                        top_y = s.aabb[1].y
                        for wp, nw in walls:
                            roof_edge = not BLOCKERS.inside_any(s.c + Vector((0, s.h.y + 0.1, 0)), skip=s)
                            if lod == "near":
                                face_ornament(mb, s, b, wp, nw, roof_edge)
                            elif roof_edge and b.neon_level > 0:
                                base, t, W, y0, y1 = wall_frame(wp, nw)
                                if y1 > FOG_Y + 3 and W > 3 and mounted(s, base + t * (W / 2) + Vector((0, y1 - 0.2 - base.y, 0)), nw, 0.1):
                                    p0 = base + Vector((0, y1 - 0.22 - base.y, 0)) + nw * 0.08
                                    neon_tube(mb, [p0 + t * 0.25, p0 + t * (W - 0.25)], 0.09, b.accent, segs=4)
                        if lod == "near":
                            corner_ribs(mb, s, b)
                        roof_dress(mb, s, b, lod)
                elif s.kind == "cyl":
                    hull_cyl(mb, s, b, lod)
                else:
                    hull_extrude(mb, s, b, lod)
            mb.finish_kit(b.paint, b.id, b.seed)
        if bi % 100 == 0:
            print(f"[city] building {bi}/{len(BUILDINGS)} ({time.time() - t0:.0f}s)")
    if not sel:
        skyline(builders)
    nch = chevrons(builders)
    print(f"[city] chevrons {nch}")
    for mb in builders.values():
        mb.finish_kit((0.3, 0.3, 0.3))
    bake_neon_field(builders)
    return builders


builders = build_all()

col = bpy.data.collections.new("synth_city")
bpy.context.scene.collection.children.link(col)
objs = {}
for key, mb in sorted(builders.items()):
    ob = mb.build(collection=col)
    me = ob.data
    used = {p.material_index for p in me.polygons}
    if used and max(used) < len(X.ALL):
        while len(me.materials) > len(X.ALL):
            me.materials.pop(index=len(me.materials) - 1)
    if "Col" in me.color_attributes:
        me.color_attributes.active_color = me.color_attributes["Col"]
    me.calc_loop_triangles()
    tris = len(me.loop_triangles)
    objs[key] = (ob, tris)
near_tris = sum(t for (c, l), (o, t) in objs.items() if l == "near")
far_tris = sum(t for (c, l), (o, t) in objs.items() if l == "far")
print(f"[city] chunks {len(objs) // 2}, near tris {near_tris}, far tris {far_tris} ({time.time() - t0:.0f}s)")
for key, (o, t) in sorted(objs.items()):
    print(f"   {key}: {t}")


# --------------------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------------------
def _in_prism(s, q, grow):
    """q inside extrude s (its profile extruded over local z -depth..0), grown by `grow`."""
    l = s.local(q)
    d = float(s.p.get("depth", 2.0))
    if not (-d - grow <= l.z <= grow):
        return False
    prof = s.p["profile"]
    x, y = l.x, l.y
    inside = False
    n = len(prof)
    for i in range(n):
        (x1, y1), (x2, y2) = prof[i - 1], prof[i]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1:
            inside = not inside
    if inside:
        return True
    for i in range(n):  # within grow of an edge
        (x1, y1), (x2, y2) = prof[i - 1], prof[i]
        ex, ey = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * ex + (y - y1) * ey) / max(ex * ex + ey * ey, 1e-12)))
        if (x - x1 - ex * t) ** 2 + (y - y1 - ey * t) ** 2 <= grow * grow:
            return True
    return False


def inside_grown(q, grow):
    cand = set()
    for dx in (-grow, 0.0, grow):
        for dz in (-grow, 0.0, grow):
            cand.update(GRID.near(Vector((q.x + dx, q.y, q.z + dz))))  # (a point just outside a solid can sit in the next grid cell)
    for s in cand:
        lo, hi = s.aabb
        if not all(lo[i] - grow <= q[i] <= hi[i] + grow for i in range(3)):
            continue
        if s.kind == "extrude":
            if _in_prism(s, q, grow):
                return True
        elif s.inside(q, grow):
            return True
    return False


def checks():
    fails = []
    near_objs = [o for (c, l), (o, t) in objs.items() if l == "near"]
    # (a) along every route, the art's top under each sample == the collision top under it
    bvhs = []
    for o in near_objs:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bvhs.append(BVHTree.FromBMesh(bm))
        bm.free()
    bad_top = 0
    tested = 0
    for q in route_pts[::3]:
        # collision top: highest replaced box/cyl top at or below the sample + 0.3
        best = None
        for s in GRID.near(q):
            if s.kind not in ("box",) or not s.upright:
                continue
            if s.top <= q.y + 0.3 and s.inside(Vector((q.x, s.top - 0.1, q.z)), grow=-0.06):  # (not on an edge)
                if best is None or s.top > best:
                    best = s.top
        if best is None or best < q.y - 2.5:
            continue
        if any(o.kind == "extrude" or (o.kind == "box" and not o.upright) for o in GRID.near(q)
               if o.aabb[0].x - 0.2 <= q.x <= o.aabb[1].x + 0.2 and o.aabb[0].z - 0.2 <= q.z <= o.aabb[1].z + 0.2 and o.aabb[1].y >= best - 0.1):
            continue  # a ramp or wedge over the top: its own surface is the walkable one
        tested += 1
        o = G(Vector((q.x, best + 0.3, q.z)))
        hit = None
        for bv in bvhs:
            h = bv.ray_cast(o, Vector((0, 0, -1)), 3.0)
            if h[0] is not None and (hit is None or h[0].z > hit):
                hit = h[0].z
        if hit is None or abs(hit - best) > 0.015:
            bad_top += 1
            if bad_top <= 8:
                fails.append(f"top at {tuple(round(v, 2) for v in q)}: art {hit} vs collision {best}")
    print(f"[check] route tops: {tested - bad_top}/{tested} exact")
    # (b) nothing more than FLUSH proud of a solid within ROUTE_CLEAR of a route: from the route
    # side, the nearest point of every art face within ROUTE_CLEAR of each route sample (so a long
    # band crossing a route between its end vertices is caught), tested against the solids grown
    # by FLUSH (extrudes as real prisms).
    proud = 0
    for q in route_pts:
        for bv in bvhs:
            for co, nrm, idx, dist in bv.find_nearest_range(G(q), ROUTE_CLEAR):
                gq = Vector((co.x, co.z, -co.y))
                if inside_grown(gq, FLUSH + 0.01):
                    continue
                proud += 1
                if proud <= 8:
                    fails.append(f"proud art near route at {tuple(round(c, 2) for c in gq)} (route sample {tuple(round(c, 2) for c in q)})")
    print(f"[check] proud art near routes: {proud}")
    return fails, bad_top, proud


fails, bad_top, proud = checks()
for f in fails:
    print("[check] FAIL", f)


# --------------------------------------------------------------------------------------
# Export: one glTF per chunk and lod, textures shared in assets/art/synth/tex
# --------------------------------------------------------------------------------------
def export():
    os.makedirs(OUT, exist_ok=True)
    res_dir = "res://" + os.path.relpath(OUT, ROOT)
    chunks = {}
    for (cell, lod), (ob, tris) in sorted(objs.items()):
        if tris == 0:
            continue
        for o in bpy.context.scene.objects:
            o.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        fn = f"c_{cell[0]}_{cell[1]}_{lod}.gltf"
        path = os.path.join(OUT, fn)
        bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLTF_SEPARATE", export_yup=True,
                                  export_apply=True, export_texture_dir="../tex", export_image_format="AUTO",
                                  export_materials="EXPORT", export_normals=True, export_extras=False,
                                  export_cameras=False, export_lights=False, export_vertex_color="NAME",
                                  export_vertex_color_name="Col", export_all_vertex_colors=False)
        c = chunks.setdefault(cell, {"cell": list(cell), "tris": {}})
        c[lod] = f"{res_dir}/{fn}"
        c["tris"][lod] = tris
    man = {
        "style": "synth",
        "map": os.path.splitext(os.path.basename(MAP))[0],
        "look": "synthwave",
        "chunk_size": CELL,
        "lod": {"near_end": NEAR_END, "far_begin": FAR_BEGIN, "margin": 20.0},
        "chunks": [chunks[k] for k in sorted(chunks)],
        "materials": {"x_" + n: f"res://assets/art/synth/mat/{n}.tres" for n in X.ALL},
        "replaces": {"kinds": ["block", "extrude", "cyl", "windows", "deco"], "band": -1, "surfaces": ["concrete", "plates"]},
        "lights": [],
        "stats": {"near_tris": near_tris, "far_tris": far_tris, "materials": len(X.ALL),
                  "route_tops_bad": bad_top, "proud_near_route": proud},
        "source": "tools/blender/art_synth/build_city.py",
    }
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1)
    print(f"[city] wrote {len(chunks)} chunks to {OUT}")


if EXPORT:
    export()
print(f"[city] done in {time.time() - t0:.0f}s")
