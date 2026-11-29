"""City-first districts (owner 2026-11-17: "7 is the goal ... I want the game to feel like 7").

Buildings first, then routes found through them. A district is a compact box of building lots
with a designed height structure and themed sections; every walkable surface (roofs, terrace
shelves, ledges up a facade, an open storey through a building, gear-only bridges) is a node, and
every move a runner can measurably make from one to another is an edge. A search over
(surface, entry point, speed) finds the fastest route from the start to the goal, then a few
different ones. Routes are stored as move sequences, so later passes can score, pace and mine them.

    python3 -I tools/procgen/city.py 1 [2 ...]      # writes qa/out/city/city_<seed>.json + .png

Sections (owner: "half and half [roofs and facades] with specific sections that make sense for
the theme"): the helix the district climbs is cut into arcs, each one themed:
  rooftops   low wide blocks, alleys to jump; neighbours within a climb or a jump of each other
  facades    tall slabs over narrow alleys; you go up and along them on ledges: a stepped ledge
             climbs a face pier by pier, balcony hops cross it, a running ledge at a neighbour's
             roof height takes you along it, and an open storey takes you through it
  terraces   stepped buildings: each setback is a wide shelf, the one above a climb away
Ledge depths vary 1.5-3 m (owner: "a variety makes sense for the space"). Through-building
passages are an open storey (a breezeway with the floors above on columns) at the height of the
roofs on both sides, never a cut through a solid block (owner: "make it make sense").

Move limits from data/procgen/envelope.json and tools/procgen/moves_fixture.py (the real Player):
a running jump's reach by speed and landing height; a run-off drop keeps speed; a climb up to ~4 m
leaves you at 9 m/s; a wall-run carries 10-16 m beside a wall and leaves at ~11-15 m/s. Speed
between moves follows the measured flow build-up (~1.17 m/s per s toward 15.13 m/s).
"""
import bisect
import heapq
import json
import math
import os
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
# CITY_OUT=<dir> sends the plan files (city_N.json/.png) there instead, so a scratch run never
# overwrites qa/out/city plans of shipped seeds (docs/GEAR_BEATS.md step 0).
OUT = pathlib.Path(os.environ["CITY_OUT"]) if os.environ.get("CITY_OUT") else ROOT / "qa/out/city"
ENV = json.loads((ROOT / "data/procgen/envelope.json").read_text())

V_MAX = 15.13          # full-flow run speed
V_PLAN = 10.0          # heights across gaps are set for a jump at this speed (after a climb: 9-10)
V_START = 12.0         # (legacy) speed leaving the start pad; the first move now uses spawn_run()
V_SPAWN = 8.3          # m/s a runner from rest is at within a few steps (route bot, city 27)
CLIMB_MAX = 3.7        # tallest face used for a climb (fixture 3.5 m)
CLIMB_V = 9.0          # speed off the top of a climb
VAULT_MAX = 1.1        # a step this high is vaulted at speed
DROP_MAX = 12.0        # deepest drop used (measured to 12 m: speed kept)
MINS = [0.0, 9.5, 13.5]
CAPS = [10.0, 14.0, 18.0]
GEAR_MARGIN = 1.2      # m/s over a gear's minimum a gear-only piece asks for
JUMP_MARGIN = 0.92     # a gap is at most this share of the measured reach (tight: owner "lame jumps")
V_SPEEDGAP = 14.6      # a speed gap's landing is set for a jump at this speed (Rush, near full flow)
WALL_GAP = (10.0, 16.0)
SLOT_DROP = 3.3        # Gear Beats Reach slot: its catwalk this far under the roofs (a drop, then a climb)
SLOT_P = 0.7           # share of the wide-street catwalks that become Reach slots (pieces flag only)
FALL_G = 9.8 * 1.15 * 1.35
TERRACE_UP = 3.2 + 2 * 1.0   # most a stepped building climbs over its approach: one climb, two vault steps
FACE_MAX = 9.0         # most a facade climbs over its approach (14 made 5-6 climbs in a row: r2)
BRANCHY = 0.6          # chance a building is kept reachable from its two best neighbours (loops = branches)
SECTIONS = ["rooftops", "facades", "terraces", "facades", "rooftops", "facades"]
PAIRS = [("facades", "rooftops"), ("terraces", "rooftops"), ("rooftops", "facades"), ("facades", "terraces"), ("rooftops", "terraces")]


# (perf 2026-11-20: reach() re-sorted the envelope's speeds and rescanned its trajectories on
# every call, a tenth of a city build. ENV is read-only after load: its tables are built once,
# the same segments in the same order, and max_rise's answers kept per (gap, v).)
_TAB = {}


def _reach_tab(k, dy):
    tab = _TAB.get(k)
    if tab is None:
        traj = ENV["jumps"]["kinds"]["jump"][k]["traj"]
        segs = [(d0, y0, d1, y1) for (d0, y0), (d1, y1) in zip(traj, traj[1:]) if y0 > y1]
        tab = _TAB[k] = (segs, traj[-1][0])
    segs, last_d = tab
    for d0, y0, d1, y1 in segs:
        if y0 >= dy >= y1:
            return d0 + (d1 - d0) * (y0 - dy) / (y0 - y1)
    return 0.0 if dy > 0 else last_d


_KS = []


def _speeds():
    """The envelope's measured jump speeds: [(key, speed)] in speed order, and the adjacent pairs."""
    if not _KS:
        ks = sorted(ENV["jumps"]["kinds"]["jump"], key=float)
        vs = [float(k) for k in ks]
        _KS.append((ks, vs, list(zip(zip(ks, vs), zip(ks[1:], vs[1:])))))
    return _KS[0]


_ARC = {}


def _arc_y(d):
    """Height over the takeoff d m out on the measured 10 m/s running jump (every speed flies
    the same arc in time: d scales with speed). (The segments are cached and found by bisection:
    the linear scan was a fifth of a city build, perf 2026-11-20; same segment, same value.)"""
    traj = ENV["jumps"]["kinds"]["jump"]["10.0"]["traj"]
    if d <= 0:
        return 0.0
    tab = _ARC.get(id(traj))
    if tab is None:
        segs = list(zip([(0.0, 0.0)] + traj, traj))
        tab = _ARC[id(traj)] = (segs, [s1[0] for _, s1 in segs], traj[-1][1])
    segs, ends, last = tab
    i = bisect.bisect_left(ends, d)
    if i < len(segs):
        (d0, y0), (d1, y1) = segs[i]
        if d0 <= d <= d1:
            return y0 + (y1 - y0) * (d - d0) / max(d1 - d0, 1e-6)
        # (not monotonic here: fall back to the scan)
        for (d0, y0), (d1, y1) in segs:
            if d0 <= d <= d1:
                return y0 + (y1 - y0) * (d - d0) / max(d1 - d0, 1e-6)
    return last


def reach(v, dy):
    """Horizontal reach of a running jump at speed v to a landing dy above the takeoff, from the
    envelope's measured trajectories, interpolated between the measured speeds."""
    ks, vs, pairs = _speeds()
    if v <= vs[0]:
        return _reach_tab(ks[0], dy) * v / vs[0]
    for (k0, a), (k1, b) in pairs:
        if a <= v <= b:
            t = (v - a) / (b - a)
            return _reach_tab(k0, dy) * (1 - t) + _reach_tab(k1, dy) * t
    return _reach_tab(ks[-1], dy)


_RISE = {}


def max_rise(gap, v):
    """Most a landing can stand over the takeoff and still be in reach of a running jump at v
    across gap (None if not even a 12 m drop makes it)."""
    # (the answer is a dy off the fixed ladder below, picked by comparisons alone: the same for
    # any gap and v that compare equal, so one per (gap, v) key)
    key = (gap, v)
    got = _RISE.get(key, _RISE)
    if got is _RISE:
        got = _RISE[key] = _max_rise(gap, v)
    return got


def _max_rise(gap, v):
    dy = 1.2
    while dy >= -DROP_MAX:
        if reach(v, dy) * JUMP_MARGIN >= gap:
            return dy
        dy -= 0.5
    return None


def run_speed(v, d):
    """Speed after running d m on the level from v (flow build-up)."""
    for _ in range(int(d)):
        if v < V_MAX:
            v = min(V_MAX, v + 1.17 / max(v, 1.0))
    return v


def run_time(v, d):
    t = 0.0
    for _ in range(int(d)):
        v2 = run_speed(v, 1)
        t += 2.0 / (v + v2)
        v = v2
    return t + (d - int(d)) / max(v, 1.0)


class Rect:
    @property
    def cx(self):
        return (self.x0 + self.x1) / 2

    @property
    def cz(self):
        return (self.z0 + self.z1) / 2

    def clamp(self, x, z, inset=0.6):
        ix = min(inset, (self.x1 - self.x0) / 2 - 0.05)
        iz = min(inset, (self.z1 - self.z0) / 2 - 0.05)
        return (min(max(x, self.x0 + ix), self.x1 - ix), min(max(z, self.z0 + iz), self.z1 - iz))

    def area(self):
        return (self.x1 - self.x0) * (self.z1 - self.z0)


class Lot(Rect):
    """A building's footprint and roof height."""

    def __init__(self, x0, z0, x1, z1):
        self.x0, self.z0, self.x1, self.z1 = x0, z0, x1, z1
        self.h = 0.0
        self.kind = "building"      # or tower (stands over everything), filler (no route uses it)
        self.zone = "rooftops"
        self.id = -1
        self.a = 0.0


class Surface(Rect):
    """Somewhere to run: a roof, a terrace shelf, a ledge or balcony on a face, an open storey,
    a bridge. band -1: there in every gear; 1 Drift-only, 2 Rush-only."""

    def __init__(self, kind, x0, z0, x1, z1, h, bld=None, band=-1, face=None):
        self.kind, self.x0, self.z0, self.x1, self.z1, self.h = kind, x0, z0, x1, z1, h
        self.bld, self.band, self.face = bld, band, face
        self.id = -1


class _Grid:
    """Rects bucketed by GRID_CELL m cells (perf 2026-11-20: the move graph tried every surface
    against every other, and every flight against every mass in the city, 75% of a city build).
    query() gives the indices of the rects touching a box, in their original order, so a loop
    over them sees what the full loop would have, minus rects its own checks would skip."""
    CELL = 16.0

    def __init__(self, rects):
        self.cells = {}
        for i, R in enumerate(rects):
            for cx in range(int(R.x0 // self.CELL), int(R.x1 // self.CELL) + 1):
                for cz in range(int(R.z0 // self.CELL), int(R.z1 // self.CELL) + 1):
                    self.cells.setdefault((cx, cz), []).append(i)
        xs = [k[0] for k in self.cells] or [0]
        zs = [k[1] for k in self.cells] or [0]
        self.lo, self.hi = (min(xs), min(zs)), (max(xs), max(zs))

    def query(self, x0, z0, x1, z1):
        cx0, cx1 = max(int(x0 // self.CELL), self.lo[0]), min(int(x1 // self.CELL), self.hi[0])
        cz0, cz1 = max(int(z0 // self.CELL), self.lo[1]), min(int(z1 // self.CELL), self.hi[1])
        got = set()
        for cx in range(cx0, cx1 + 1):
            for cz in range(cz0, cz1 + 1):
                got.update(self.cells.get((cx, cz), ()))
        return sorted(got)


_GRID_CHECK = os.environ.get("GB_GRID_CHECK") == "1"   # every grid-filtered loop also runs in full and must agree


def _grid_of(rects):
    """A _Grid over rects, or None if one is inverted (x0 > x1: no cell would hold it, so a loop
    over the grid could miss what the full loop sees)."""
    for R in rects:
        if not (R.x0 <= R.x1 and R.z0 <= R.z1):
            return None
    return _Grid(rects)


def _near(lots, lg, x0, z0, x1, z1):
    """The lots touching the box, in list order (all of them without a usable grid). lg: (lots,
    their count, _Grid) built when lots was last laid out."""
    if lg is None or lg[0] is not lots or lg[1] != len(lots) or lg[2] is None:
        return lots
    return [lots[i] for i in lg[2].query(x0, z0, x1, z1)]


def facing(A, B, min_over=1.2):
    """The gap between two rects and the takeoff / landing points across it (the middle of the
    stretch where they face each other), the direction of travel, the stretch's length and the
    landing rect's depth along the travel; or None if they only meet at a corner."""
    gx = max(B.x0 - A.x1, A.x0 - B.x1, 0.0)
    gz = max(B.z0 - A.z1, A.z0 - B.z1, 0.0)
    if gx > 0 and gz > 0:
        return None
    if gz == 0 and gx > 0 or (gx == 0 and gz == 0 and (min(A.z1, B.z1) - max(A.z0, B.z0)) >= (min(A.x1, B.x1) - max(A.x0, B.x0))):
        z0, z1 = max(A.z0, B.z0), min(A.z1, B.z1)
        if z1 - z0 < min_over:
            return None
        z = (z0 + z1) / 2
        if B.cx >= A.cx:
            return gx, (A.x1 - 0.5, z), (B.x0 + 0.5, z), (1, 0), z1 - z0, B.x1 - B.x0
        return gx, (A.x0 + 0.5, z), (B.x1 - 0.5, z), (-1, 0), z1 - z0, B.x1 - B.x0
    x0, x1 = max(A.x0, B.x0), min(A.x1, B.x1)
    if x1 - x0 < min_over:
        return None
    x = (x0 + x1) / 2
    if B.cz >= A.cz:
        return gz, (x, A.z1 - 0.5), (x, B.z0 + 0.5), (0, 1), x1 - x0, B.z1 - B.z0
    return gz, (x, A.z0 + 0.5), (x, B.z1 - 0.5), (0, -1), x1 - x0, B.z1 - B.z0


def blocked(lots, t, l, half, y, skip=(), lg=None):
    """Does a building stand in the way between t and l (a corridor half wide), reaching over
    height y? (Two lots can face each other across a street with a third one in it.) lg: a lot
    grid (_near): only the lots touching the corridor can stand in it."""
    x0, x1 = min(t[0], l[0]) - half, max(t[0], l[0]) + half
    z0, z1 = min(t[1], l[1]) - half, max(t[1], l[1]) + half
    if lg is not None:
        got = _blocked_in(_near(lots, lg, x0, z0, x1, z1), skip, y, x0, z0, x1, z1)
        if _GRID_CHECK:
            assert got == _blocked_in(lots, skip, y, x0, z0, x1, z1), "grid: blocked"
        return got
    return _blocked_in(lots, skip, y, x0, z0, x1, z1)


def _blocked_in(lots, skip, y, x0, z0, x1, z1):
    for C in lots:
        if C.id in skip or C.kind == "filler" or C.h <= y:
            continue
        if C.x0 < x1 - 0.05 and C.x1 > x0 + 0.05 and C.z0 < z1 - 0.05 and C.z1 > z0 + 0.05:
            return True
    return False


def wall_line(A, B, f, lots, skip=()):
    """For a gap from A to B (facing f): a building whose face runs beside the flight and the
    lateral line to fly along it, 1.6 m off the face, inside where A and B face each other.
    -> (lot, lateral) or None. The face must span the gap (2 m short of either end at most)."""
    gap, t, l, n, span, depth = f
    if n[0]:
        olo, ohi = max(A.z0, B.z0), min(A.z1, B.z1)
    else:
        olo, ohi = max(A.x0, B.x0), min(A.x1, B.x1)
    best = None
    for C in lots:
        if C.id in skip or C.kind == "filler":
            continue
        if n[0]:
            if not (C.x0 <= min(t[0], l[0]) + 2 and C.x1 >= max(t[0], l[0]) - 2):
                continue
            faces = ((C.z0, -1), (C.z1, 1))
        else:
            if not (C.z0 <= min(t[1], l[1]) + 2 and C.z1 >= max(t[1], l[1]) - 2):
                continue
            faces = ((C.x0, -1), (C.x1, 1))
        for fc, sg in faces:
            # the flight runs on the face's outer side (sg: +1 the face looks toward +)
            lat = min(max(fc + sg * 1.6, olo + 0.6), ohi - 0.6)
            d = (lat - fc) * sg
            if 0.8 <= d <= 3.0 and (best is None or d < best[0]):     # reachable mid-air (fixture: 2.8 m)
                best = (d, C, lat)
    return None if best is None else (best[1], best[2])


# ---- the city ---------------------------------------------------------------------------------

class City:
    def __init__(self, seed, box=270.0, plan="helix"):
        self.seed = seed
        self.plan = plan          # helix: grown from the start (City 24); braid: lines planned first
        self.rng = random.Random(f"city:{seed}")
        self.box = box
        self.lots = []
        self.surf = []
        self.log = []

    # Lots: split the box recursively; each cut leaves an alley whose width sets the move across
    # it: 0 (roofs touch: a step, a climb or a drop), 3-7 m (a jump), 10-15 m (a wall-run, if a
    # wall stands beside it), 18-24 m (a street: round it, or a bridge).
    ALLEYS = [(0.0, 0.0, 0.18), (3.0, 6.0, 0.3), (6.5, 8.5, 0.24), (10.0, 15.0, 0.18), (18.0, 24.0, 0.1)]

    def split(self, x0, z0, x1, z1, depth=0):
        """Lots of mixed sizes and shapes (owner 2026-11-18: "mix up building length and width"):
        each region stops splitting below its own random size (small towers to big blocks), cuts
        fall anywhere from 20 to 80% across (long thin slabs as well as squares), and a long
        region is sometimes cut across its short side first."""
        w, d = x1 - x0, z1 - z0
        stop = self.rng.uniform(14.0, 50.0)
        if (max(w, d) < stop and min(w, d) < stop * 0.8) or depth > 10:
            self.lots.append(Lot(x0, z0, x1, z1))
            return
        lo, hi, _ = self.rng.choices(self.ALLEYS, [a[2] for a in self.ALLEYS])[0]
        gap = self.rng.uniform(lo, hi)
        along_x = w >= d if self.rng.random() < 0.8 else w < d
        span = w if along_x else d
        if span - gap < 2 * 8.0:
            if max(w, d) - gap < 16.0:
                self.lots.append(Lot(x0, z0, x1, z1))      # no room for two lots 8 m+ wide
                return
            along_x, span = not along_x, (d if along_x else w)
        a0 = (x0 if along_x else z0) + max(span * 0.2, 8.0 + gap / 2)
        a1 = (x1 if along_x else z1) - max(span * 0.2, 8.0 + gap / 2)
        if a1 <= a0:
            self.lots.append(Lot(x0, z0, x1, z1))
            return
        c = self.rng.uniform(a0, a1)
        if along_x:
            self.split(x0, z0, c - gap / 2, z1, depth + 1)
            self.split(c + gap / 2, z0, x1, z1, depth + 1)
        else:
            self.split(x0, z0, x1, c - gap / 2, depth + 1)
            self.split(x0, c + gap / 2, x1, z1, depth + 1)

    def add(self, s):
        s.id = len(self.surf)
        self.surf.append(s)
        return s

    def zones(self):
        """Themed arcs of the helix (4-6), each split into two lines, an inner ring and an outer
        one, themed differently (owner: "need branching pathways"): the two lines run side by
        side through the arc and meet at its ends, so every arc is a choice between, say, the
        facade climb on the inside and the rooftop jumps on the outside."""
        n = self.rng.randint(4, 6)
        cuts = sorted(self.rng.uniform(0.3, 2 * math.pi - 0.3) for _ in range(n - 1))
        arcs = [0.0] + cuts + [2 * math.pi]
        k0 = self.rng.randrange(len(PAIRS))
        self.arcs = [(arcs[i], arcs[i + 1], PAIRS[(i + k0) % len(PAIRS)]) for i in range(n)]
        c = self.box / 2
        rs = sorted(math.hypot(L.cx - c, L.cz - c) for L in self.lots)
        r_mid = rs[len(rs) // 2]
        for L in self.lots:
            a0, a1, (zin, zout) = next(x for x in self.arcs if x[0] <= L.a <= x[1])
            L.ring = 0 if math.hypot(L.cx - c, L.cz - c) < r_mid else 1
            L.zone = zin if L.ring == 0 else zout
            # Where in its arc (0 at either end, 1 in the middle): the two lines part mid-arc.
            L.mid = math.sin(math.pi * (L.a - a0) / max(1e-6, a1 - a0))

    def _profile(self, a):
        """The district's height round the lap, section by section (owner: too climb-heavy):
        an arc whose inner line is facades or terraces climbs 14-22 m (you go up the buildings: a
        stepped building by vault steps and at most one climb), a rooftop-led arc comes down
        10-18 m (drops and jumps, speed kept); so the climb comes in
        bursts between fast descents, and the lap ends 15-30 m over its start."""
        if not hasattr(self, "_prof"):
            prof, base = [], 0.0
            for a0, a1, (zin, zout) in self.arcs:
                up = zin in ("facades", "terraces")
                dh = self.rng.uniform(14.0, 22.0) if up else -self.rng.uniform(10.0, 18.0)
                prof.append((a0, a1, base, dh))
                base += dh
            self._prof = prof
        for a0, a1, base, dh in self._prof:
            if a0 <= a <= a1:
                return base + dh * (a - a0) / max(1e-6, a1 - a0)
        return self._prof[-1][2] + self._prof[-1][3]

    def heights(self):
        """Roof heights: a helix round the box's middle (one lap climbs RISE; where it would wrap
        it's a cliff, so the way up goes round, not across: compact, folding back on itself).
        Lots are grown from the helix's foot (always next the unset neighbour lowest on the
        helix), each aiming for the helix's height. On rooftops a lot stays where a move from a
        set neighbour reaches it (a climb if they touch, a jump at its measured reach across an
        alley). On terraces it may stand two setbacks higher (its shelves are the climbs); on
        facades up to 14 m higher (a stepped ledge up its face is the way). The neighbour it's
        reached from is kept (L.via) so the facade pieces can be built on the face toward it."""
        RISE = 45.0             # one lap's climb (70 m made every route a staircase of climbs)
        self.catwalks = []
        self.wallruns = []
        c = self.box / 2
        self.seam = self.rng.uniform(0, 2 * math.pi)
        if getattr(self, "modules_on", False):
            import modules      # Gear Beats module-first (pieces flag only): lots for each module, locked
            modules.carve(self)
        for L in self.lots:
            L.a = (math.atan2(L.cz - c, L.cx - c) - self.seam) % (2 * math.pi)
        self.zones()
        for L in self.lots:
            if self.rng.random() < 0.05 and L.area() < 500 and getattr(L, "module", None) is None:
                L.kind = "tower"            # stands over everything; no route on it
        nb = {L.id: [] for L in self.lots}
        for A in self.lots:
            for B in self.lots:
                if A is not B and A.kind == B.kind == "building":
                    f = facing(A, B, 3.0)
                    if f is not None and f[0] <= 15.0:
                        nb[A.id].append(B)
        first = min((L for L in self.lots if L.kind == "building"), key=lambda L: L.a)
        order, inq = [], {first.id}
        heap = [(first.a, first.id)]
        while heap:
            _, i = heapq.heappop(heap)
            order.append(self.lots[i])
            for B in nb[i]:
                if B.id not in inq:
                    inq.add(B.id)
                    heapq.heappush(heap, (B.a, B.id))
        for L in self.lots:
            if L.id not in inq and L.kind == "building":
                L.kind = "filler"
        done = []
        tallest = 0.0
        for L in order:
            if getattr(L, "module", None) is not None and self.modules[L.module].base is not None:
                done.append(L)          # (set with its module)
                continue
            target = self._profile(L.a) + self.rng.gauss(0, 2.0)
            # Facade sections are tall slabs over their approach (you go up them by their ledges
            # and come off the far side by a drop); terraces stand a little over theirs.
            target += {"facades": self.rng.uniform(4.0, FACE_MAX), "terraces": self.rng.uniform(2.0, 4.5)}.get(L.zone, 0.0)
            # Mid-arc the two lines part: the inner one rises over the outer (crossing over is a
            # drop one way, out of reach the other), at the arc's ends they meet again.
            target += (5.0 if L.ring == 0 else -3.0) * L.mid
            best = None          # (highest height a move reaches, from whom, gap)
            ins = []
            for P in done:
                f = facing(P, L, 3.0)
                if f is None or f[0] > 15.0:
                    continue
                if f[0] < 0.6:
                    up = VAULT_MAX - 0.1 if (L.zone == "rooftops" and self.rng.random() < 0.5) else CLIMB_MAX - 0.2
                elif 6.5 <= f[0] <= 9.0 and self.rng.random() < 0.65:
                    up = max_rise(f[0], V_SPEEDGAP)     # a speed gap: level, only at Rush speed
                else:
                    up = max_rise(f[0], V_PLAN) if f[0] <= 9.0 else None
                if up is None:
                    # Wide (9-15 m): a facade's ledge across it, or elsewhere a catwalk (level).
                    up = -1.0 if L.zone == "facades" else 0.0
                if up is None:
                    continue
                ins.append((P.h + up, P, f[0]))
                if best is None or P.h + up > best[0]:
                    best = (P.h + up, P, f[0])
            L.via = None
            h = target
            # Branching (owner: "need branching pathways"): most of the time a building stays
            # low enough that two of its neighbours both reach it (only by jumps or climbs, no
            # catwalks), so the move graph has loops: two ways in, so two ways through.
            two = sorted([x for x in ins if x[2] <= 9.0], key=lambda x: -x[0])
            if len(two) >= 2 and self.rng.random() < BRANCHY and L.zone != "facades":
                best = two[1]
            if best is not None:
                extra = {"rooftops": 0.0, "terraces": TERRACE_UP, "facades": self._face_capacity(L, best[1])}[L.zone]
                if best[2] > 9.0 and L.zone != "facades":
                    extra = 0.0
                h = min(h, best[0] + extra)
                h = max(h, best[1].h - DROP_MAX + 2)
                L.via = (best[1], best[2])
                if best[2] > 9.0 and L.zone != "facades":
                    if best[2] <= WALL_GAP[1] - 1.0 and self.rng.random() < 0.55:
                        # A wall-run over it: a wall stands beside the gap; land level or lower.
                        h = best[1].h + self.rng.uniform(-1.5, 0.3)
                        self.wallruns.append((best[1].id, L.id))
                    else:
                        h = best[1].h + self.rng.uniform(-0.4, 0.4)     # level with the catwalk over
                        self.catwalks.append((best[1].id, L.id))
            L.h = round(h * 2) / 2
            if getattr(L, "module", None) is not None:
                import modules
                modules.settle(self, L)
            done.append(L)
        for L in self.lots:
            if L.kind == "filler":
                L.h = -20.0
            elif L.kind == "tower" and getattr(L, "module", None) is None:
                L.h = RISE * L.a / (2 * math.pi) + self.rng.uniform(25, 45)
        lo = min(L.h for L in self.lots if L.kind != "filler")
        for L in self.lots:
            L.h -= lo

    # ---- braided lines (owner 2026-11-18: "1 or 2 more definite routes per seed") ---------------

    def _lot_graph(self, forward=True):
        """Lot adjacency for planning lines: neighbours within a jump (or a wall-run's span) that
        lie forward round the lap. -> {lot id: [(lot, gap, heading)]}"""
        B = [L for L in self.lots if getattr(L, "cand", False)]
        nb = {L.id: [] for L in self.lots}
        for P in B:
            for L in B:
                if P is L:
                    continue
                f = facing(P, L, 3.0)
                if f is None or f[0] > 24.0:
                    continue          # over 9 m: a wall-run (to 15 m) or a level catwalk
                da = L.a - P.a
                if forward and (da < -0.3 or da > math.pi):
                    continue
                nb[P.id].append((L, f[0], f[3]))
        return nb

    def _line_path(self, nb, src, hd0, goal, used, pref, banned=()):
        """Cheapest lot path src -> goal over (lot, heading). A line may only turn on a lot with
        room to (a runner lands at ~14 m/s: ~8 m ahead to turn in, then a run-up on the new
        heading); it keeps to ring `pref` mid-arc, and another line's lots cost more mid-arc
        than at an arc's end (lines part mid-arc and meet at hubs)."""
        s0 = (src, hd0)
        dist, prev = {s0: 0.0}, {}
        pq = [(0.0, 0, s0)]
        cnt, end = 0, None
        while pq:
            d, _, st_ = heapq.heappop(pq)
            if d > dist.get(st_, 1e18):
                continue
            i, hd = st_
            if i == goal:
                end = st_
                break
            Li = self.lots[i]
            for L, gap, n in nb[i]:
                if L.id in banned:
                    continue
                c = 1.0 + (1.2 if gap > 9.0 else 0.0) + (1.5 if gap > WALL_GAP[1] else 0.0) + 0.04 * gap
                if hd is not None and n != hd:
                    ext_in = (Li.x1 - Li.x0) if hd[0] else (Li.z1 - Li.z0)
                    ext_out = (Li.x1 - Li.x0) if n[0] else (Li.z1 - Li.z0)
                    if hd[0] * n[0] + hd[1] * n[1] < 0 or ext_in < TURN_ROOM or ext_out < TURN_ROOM:
                        continue
                    c += 0.6
                if pref is not None and L.ring != pref and L.mid > 0.35:
                    c *= 3.0
                if L.id in used and L.id != goal:
                    c *= 2.0 + 6.0 * L.mid
                nxt = (L.id, n)
                if d + c < dist.get(nxt, 1e18):
                    dist[nxt] = d + c
                    prev[nxt] = st_
                    cnt += 1
                    heapq.heappush(pq, (d + c, cnt, nxt))
        if end is None:
            return None
        path, st_ = [end[0]], end
        while st_ != s0:
            st_ = prev[st_]
            path.append(st_[0])
        return path[::-1]

    def plan_lines(self, n_lines=3):
        """Up to three lines from the start (the lot lowest round the lap) to the goal (~85%
        round): inner ring, outer ring, then one that weaves between them; a line sharing over
        60% of its lots with the others is dropped (no different way there). -> [lot ids]"""
        self.nb = nb = self._lot_graph()
        B = [L for L in self.lots if getattr(L, "cand", False)]
        start = min(B, key=lambda L: L.a)
        far = [L for L in B if 0.78 * 2 * math.pi <= L.a <= 0.92 * 2 * math.pi and L.area() >= 150]
        lines, used, G = [], {}, None
        for G in sorted(far, key=lambda L: -L.area())[:6]:
            lines, used = [], {}
            for k in range(n_lines):
                path = self._line_path(nb, start.id, None, G.id, used, [0, 1, None][k])
                if path is None:
                    break
                share = sum(1 for i in path if i in used) / len(path)
                if lines and share > 0.6:
                    continue
                lines.append(path)
                for i in path:
                    used[i] = used.get(i, 0) + 1
            if len(lines) >= 2:
                break
        self.start_lot = start.id
        self.goal_lot = G.id if (lines and G is not None) else None
        self.line_used = used
        if lines:
            self.goal_bld = G.id
        return lines

    def _target(self, L):
        t = self._profile(L.a) + self.rng.gauss(0, 2.0)
        t += {"facades": self.rng.uniform(4.0, FACE_MAX), "terraces": self.rng.uniform(2.0, 4.5)}.get(L.zone, 0.0)
        return t + (5.0 if L.ring == 0 else -3.0) * L.mid

    def _init_h(self, L, P):
        """L's first height, from P before it on a line: as near the section profile as the
        move from P allows (a climb, a jump at its reach, a speed gap, a drop; across a wide
        alley level for a wall-run or a catwalk)."""
        g = (facing(P, L, 3.0) or facing(P, L, 1.2) or (99.0,))[0]
        if g < 0.6:
            lo, hi = P.h - (DROP_MAX - 2.0), P.h + CLIMB_MAX - 0.2
            if L.zone == "rooftops" and self.rng.random() < 0.4:
                hi = P.h + VAULT_MAX - 0.1
        elif g <= 9.0:
            sg = 6.5 <= g and self.rng.random() < 0.65
            up = max_rise(g, V_SPEEDGAP if sg else V_PLAN)
            if up is None:
                up = max_rise(g, V_SPEEDGAP) or -4.0
            lo, hi = P.h - (DROP_MAX - 2.0), P.h + up
        else:
            lo, hi = P.h - 1.5, P.h + 0.3
            if g <= WALL_GAP[1] - 1.0 and self.rng.random() < 0.6:
                self.wallruns.append((P.id, L.id))
            else:
                self.catwalks.append((P.id, L.id))
        if g <= 9.0:
            hi += {"rooftops": 0.0, "terraces": TERRACE_UP, "facades": self._face_capacity(L, P)}[L.zone]
        L.via = (P, g)
        L.h = round(min(max(self._target(L), lo), hi) * 2) / 2

    def heights_braid(self):
        """Lines first, then heights (owner 2026-11-18: "1 or 2 more definite routes per seed"):
        plan the lines through the lots, give each line lot a first height from the lot before it,
        then grow the lines with the real move search (grow_braid), and take every other lot out
        of reach (a tower beside a line, else down in the fog)."""
        self.catwalks, self.wallruns = [], []
        c = self.box / 2
        self.seam = self.rng.uniform(0, 2 * math.pi)
        for L in self.lots:
            L.a = (math.atan2(L.cz - c, L.cx - c) - self.seam) % (2 * math.pi)
        self.zones()
        # The lap must end well over its start (else the goal's block is a jump from the start).
        self._profile(0.0)
        end = self._prof[-1][2] + self._prof[-1][3]
        if end < 18.0:
            ups = [i for i, p in enumerate(self._prof) if p[3] > 0] or [0]
            add = (18.0 - end) / len(ups)
            base, prof = 0.0, []
            for i, (a0, a1, _, dh) in enumerate(self._prof):
                dh = dh + add if i in ups else dh
                prof.append((a0, a1, base, dh))
                base += dh
            self._prof = prof
        for L in self.lots:
            L.cand = L.kind == "building"
            L.via = None
        self.lines = self.plan_lines()
        if not self.lines:
            self.plan = "helix"
            del self._prof
            self.log.append("no lines planned: grown instead")
            return self.heights()
        on = {i for p in self.lines for i in p}
        for L in self.lots:
            if L.kind == "building" and L.id not in on:
                L.kind, L.h = "filler", -20.0       # for now (towers once the lines are set)
        set_ids = {self.start_lot}
        self.lots[self.start_lot].h = 0.0
        for path in self.lines:
            for k in range(1, len(path)):
                if path[k] not in set_ids:
                    self._init_h(self.lots[path[k]], self.lots[path[k - 1]])
                    set_ids.add(path[k])

    def _line_reach(self, path):
        """Which line lots the real move search reaches from the start, on the line's own
        buildings and the catwalks only (any surface of a lot counts)."""
        self.roofs_and_pieces()
        self.gear_bridges()
        g = Graph(self)
        mine = set(path)
        S = self.surf
        allowed = {x.id for x in S if x.bld in mine or x.kind == "bridge"}
        st = self.lots[self.start_lot].roof
        seen = search(self, g, st.id, None, forbid={x.id for x in S} - allowed)
        # a lot counts once its roof is reached (its ledges or shelves alone don't carry on)
        return {S[i].bld for i in seen if S[i].kind == "roof"}

    def _grow(self, path, li, locked, out, G, st):
        """Grow one line with the real move search (see repair_braid). -> the grown path, or
        None if it can't be. st: [tries, fixed, re-plans] counters."""
        nb = self.nb
        tries, fixed, rer = st
        path = list(path)
        banned, k, alive, rer_line = set(), 1, True, 0
        while k < len(path):
            r = self._line_reach(path)
            while k < len(path) and path[k] in r:
                k += 1
            if k >= len(path):
                break
            L, P = self.lots[path[k]], self.lots[path[k - 1]]
            ok = False
            if L.id not in locked and L.id not in path[:k]:
                g = (facing(P, L, 3.0) or facing(P, L, 1.2) or (99.0,))[0]
                h0, plain0 = L.h, getattr(L, "plain", False)
                if g < 0.6:
                    ds = (3.4, 1.0, 0.0, -2.0, -4.0, -6.0)
                elif g <= 9.0:
                    ds = (1.0, 0.0, -1.0, -2.0, -3.0, -4.5, -6.0, -8.0, -10.0)
                else:
                    ds = (0.0, -1.0)
                for plain in (False, True):
                    for d in ds:
                        L.h, L.plain = round((P.h + d) * 2) / 2, plain
                        tries += 1
                        if L.id in self._line_reach(path[:k + 1]):
                            ok = True
                            break
                    if ok:
                        break
                if not ok and g > 9.0:
                    L.h, L.plain = P.h, True
                    self.catwalks.append((P.id, L.id))
                    ok = L.id in self._line_reach(path[:k + 1])
                if not ok:
                    L.h, L.plain = h0, plain0
            if not ok and P.id not in locked and k >= 2:
                # Into another line's lot (a hub, already set): set the lot before it instead,
                # so that it's still reached and the hub is a move from it.
                Q = self.lots[path[k - 2]]
                h0, plain0 = P.h, getattr(P, "plain", False)
                gq = (facing(Q, P, 3.0) or facing(Q, P, 1.2) or (99.0,))[0]
                span = range(-20, 9) if gq <= 9.0 else range(-3, 2)
                for plain in (False, True):
                    for d2 in sorted(span, key=lambda x: abs(Q.h + x * 0.5 - h0)):
                        hp = round((Q.h + d2 * 0.5) * 2) / 2
                        if gq < 0.6 and hp - Q.h > CLIMB_MAX - 0.2:
                            continue
                        P.h, P.plain = hp, plain
                        tries += 1
                        r2 = self._line_reach(path[:k + 1])
                        if P.id in r2 and L.id in r2:
                            ok = True
                            break
                        if P.id in r2 and L.id not in locked:
                            # and L re-set from there (a little up or down)
                            hl0 = L.h
                            for dl in (0.0, 1.0, -1.0, -2.5, -4.0, -6.0):
                                L.h = round((P.h + dl) * 2) / 2 if (facing(P, L, 3.0) or facing(P, L, 1.2) or (99.0,))[0] <= 9.0 else P.h
                                tries += 1
                                if L.id in self._line_reach(path[:k + 1]):
                                    ok = True
                                    break
                            if ok:
                                break
                            L.h = hl0
                        if tries > 4000:
                            break
                    if ok:
                        break
                if not ok:
                    P.h, P.plain = h0, plain0
            if ok:
                fixed += 1
                k += 1
                continue
            self.dbg.append(f"line {li} stuck {P.id}->{L.id} (locked {L.id in locked})")
            # Round it: re-plan from the lot before, not through this one.
            if rer_line >= 10:
                alive = False
                break
            rer += 1
            rer_line += 1
            banned.add(L.id)
            used = {i: 1 for p in out for i in p}
            # From the lot before, or back up to 4 lots further (the line leaves earlier).
            new = None
            for back in range(1, min(5, k + 1)):
                j0 = k - back
                fh = facing(self.lots[path[j0 - 1]], self.lots[path[j0]], 3.0) if j0 >= 1 else None
                hd = fh[3] if fh else None
                new = self._line_path(nb, path[j0], hd, G, used, [0, 1, None][li] if li < 3 else None,
                                      banned | set(path[:j0]) | set(path[j0 + 1:k]))
                if new is not None:
                    break
            if new is None:
                self.dbg.append(f"line {li}: no way round {L.id}")
                alive = False
                break
            k = j0 + 1
            path = path[:k] + new[1:]
            for j in range(k, len(path)):
                M = self.lots[path[j]]
                if M.id not in locked and M.kind == "filler":
                    M.kind = "building"
                if M.id not in locked:
                    self._init_h(M, self.lots[path[j - 1]])
        st[0], st[1], st[2] = tries, fixed, rer
        return path if alive else None

    def repair_braid(self):
        """Grow each line with the real move search: walk it from the start; at the first lot the
        search can't reach (a speed gap without the run-up, a turn with no room, a facade piece
        that didn't fit), try that lot at other heights, plain, from the most the lot before
        allows down to a 10 m drop, then over a wide alley a level catwalk; if none goes (or the
        lot is another line's, already set), re-plan the rest of the line from the lot before
        round it (up to 8 times). Lines that can't be grown are dropped. Then every other lot is
        taken out of reach."""
        nb = self.nb
        G = self.goal_lot
        self.dbg = []
        locked = {self.start_lot}
        out = []
        st = [0, 0, 0]
        for li, path0 in enumerate(self.lines):
            path = self._grow(list(path0), li, locked, out, G, st)
            alive = path is not None
            if alive:
                share = sum(1 for i in path if i in locked) / len(path)
                if out and share > 0.75:
                    self.dbg.append(f"line {li}: share {share:.2f}")
                    continue
                out.append(path)
                locked |= set(path)
            # lots this line tried and dropped go back to the fog
            for L in self.lots:
                if L.kind == "building" and L.id not in locked and L.id not in {i for p in self.lines[li + 1:] for i in p}:
                    L.kind, L.h = "filler", -20.0
        self.lines = out
        on = {i for p in out for i in p}
        for L in self.lots:
            if L.kind == "building" and L.id not in on:
                L.kind, L.h = "filler", -20.0
        # The rest out of reach: beside a line (within 16 m) most rise 8-20 m over it (canyon
        # walls and wall-run faces), the others stay down in the fog.
        line_lots = [self.lots[i] for i in on]
        for L in self.lots:
            if L.id in on or not getattr(L, "cand", False):
                continue
            near = [M for M in line_lots if max(M.x0 - L.x1, L.x0 - M.x1, M.z0 - L.z1, L.z0 - M.z1) < 16.0]
            if near and self.rng.random() < 0.65:
                L.kind = "tower"
                L.h = max(M.h for M in near) + self.rng.uniform(8.0, 20.0)
            else:
                L.kind, L.h = "filler", -20.0
        lo = min([L.h for L in self.lots if L.kind != "filler"] or [0.0])
        for L in self.lots:
            if L.kind != "filler":
                L.h -= lo
        for L in self.lots:
            L.preds = []
        for p in out:
            for k in range(1, len(p)):
                self.lots[p[k]].preds.append((self.lots[p[k - 1]], 0))
        ok_lines = sum(1 for p in out if p[-1] in self._line_reach(p))
        self.log.append(f"lines {[len(p) for p in out]} lots ({ok_lines} reach the goal), {st[1]} lots re-set in {st[0]} tries, {st[2]} re-plans")
        kinds = {}
        for s_ in self.surf:
            kinds[s_.kind] = kinds.get(s_.kind, 0) + 1
        self.log.append(f"{len(self.lots)} lots; sections {[z for _, _, z in self.arcs]}; surfaces {kinds}")

    def _face_capacity(self, L, P):
        """How much higher than P a stepped ledge up L's face toward P can take you: steps of
        2.8 m every 6 m of face from where P faces it, plus the last climb onto the roof; 0 if
        the alley's too narrow for a ledge (capped at 14 m)."""
        fa = self.face_toward(L, P)
        if fa is None:
            return 0.0
        ax, sg = fa
        if self._alley(L, ax, sg) < 2.6:
            return 0.0
        lo, hi = (L.z0, L.z1) if ax == "x" else (L.x0, L.x1)
        plo, phi = ((max(lo, P.z0), min(hi, P.z1)) if ax == "x" else (max(lo, P.x0), min(hi, P.x1)))
        if phi - plo < 2.0:
            return 0.0
        room = max(hi - plo, phi - lo)
        n = int(room // 6.0)
        if n < 1:
            return 0.0
        return min(FACE_MAX, (n - 1) * 2.8 + CLIMB_MAX - 0.4)

    # ---- surfaces ------------------------------------------------------------------------------

    def roofs_and_pieces(self):
        """Roofs, then each building's pieces by its section: terraces get setback shelves on the
        side toward the neighbour it's reached from; facades get a stepped ledge up the face
        toward it (piers to climb between steps, a gap now and then: hop or wall-run along the
        face), running ledges at a lower neighbour's roof height along other faces, and now and
        then an open storey right through."""
        self.surf = []
        for L in self.lots:
            L.roof = None
            L.rng = random.Random(f"city:{self.seed}:pieces:{L.id}")
            if L.kind == "filler":
                continue
            L.roof = self.add(Surface("roof" if L.kind == "building" else "tower", L.x0, L.z0, L.x1, L.z1, L.h, bld=L.id))
            if getattr(L, "module", None) is not None:
                L.roof.module = L.module
                if self.modules[L.module].spec.surfaces:
                    import modules
                    modules.lot_surfaces(self, L)
        if getattr(self, "modules", None):
            import modules
            modules.surfaces(self)      # (a module's passages and ledges: module_surfs.py)
        # (perf 2026-11-20: _alley, running_ledges and passage tried every lot against every
        # other; the lots stay as laid out from here on, so a grid of them stands for the list)
        self._lg = (self.lots, len(self.lots), _grid_of(self.lots))
        try:
            self._pieces()
        finally:
            self._lg = None

    def _pieces(self):
        for L in self.lots:
            if L.kind != "building" or L.via is None or getattr(L, "plain", False):
                continue
            P, gap = L.via
            if P.kind != "building":
                continue          # what it was grown from is gone (corridor): its pieces would face nothing
            if L.zone == "terraces":
                self.terraces(L, P)
            elif L.zone == "facades":
                self.stepped_ledge(L, P, gap)
        for L in self.lots:
            if L.kind == "building" and L.zone == "facades" and not getattr(L, "plain", False):
                self.running_ledges(L)
                self.passage(L)

    def face_toward(self, L, P):
        """L's face toward P: (axis, sign): axis 'x' means the face is at x = L.x0 or L.x1."""
        f = facing(P, L, 1.0)
        if f is None:
            return None
        n = f[3]
        if n[0]:
            return ("x", -n[0])      # P -> L travels +x: L's face toward P is its x0 side (sign -1)
        return ("z", -n[1])

    def terraces(self, L, P):
        """Setback shelves 3-8 m deep (each its own) on the side toward P, a vault step or one
        climb above the one below, the lowest within reach from P; the roof is what's left."""
        reach_h = self._reach_from(P, L)
        if reach_h is None or L.h - reach_h <= 0.3:
            return
        # Rises between shelves (owner 2026-11-18: "too slow going up", "looks like stairs"): 2-3
        # shelves, vault steps (0.8-1.1 m, taken at speed) and at most one climb (2.6-3.4 m),
        # the climb anywhere in the order; each shelf its own depth, so it reads as a stepped
        # building, not a staircase.
        need = L.h - reach_h
        if need > 3.4 + 2 * 1.1:
            return
        rises, climbed = [], False
        while sum(rises) < need - 0.3 and len(rises) < 3:
            rem = need - sum(rises)
            left = 3 - len(rises) - 1                 # shelves still to come after this one
            if not climbed and (rem > 1.1 * (left + 1) or L.rng.random() < 0.25) and rem > 1.5:
                r = min(rem, max(L.rng.uniform(2.6, 3.4), min(3.4, rem - 1.1 * left)))
                climbed = True
            else:
                r = min(rem, L.rng.uniform(0.8, 1.1))
            rises.append(r)
        if sum(rises) < need - 0.3:
            return
        n = len(rises)
        ax, sg = self.face_toward(L, P) or (None, None)
        if ax is None:
            return
        span = (L.x1 - L.x0) if ax == "x" else (L.z1 - L.z0)
        deps = [L.rng.uniform(3.5, 8.0) for _ in range(n)]
        if sum(deps) > span * n / (n + 1):
            deps = [d * span * n / (n + 1) / sum(deps) for d in deps]
        if min(deps) < 3.0:
            return
        # Each shelf up is narrower than the one below, all held to one side of the face; beside
        # it the building stands at the next level (a stepped mass, not a flight of stairs).
        # The lowest is the face's full width.
        lat0, lat1 = (L.z0, L.z1) if ax == "x" else (L.x0, L.x1)
        width = lat1 - lat0
        fr = [1.0] + sorted((L.rng.uniform(0.5, 0.85) for _ in range(n - 1)), reverse=True)
        left = L.rng.random() < 0.5
        x0, z0, x1, z1 = L.x0, L.z0, L.x1, L.z1
        for k in range(n):
            dep = deps[k]
            hk = round((reach_h + sum(rises[:k])) * 10) / 10
            h_up = L.h if k == n - 1 else round((reach_h + sum(rises[:k + 1])) * 10) / 10
            w = width * fr[k] if width * fr[k] >= 4.0 else width
            a0, a1 = (lat0, lat0 + w) if left else (lat1 - w, lat1)
            parts = [(a0, a1, hk, "terrace")]
            if w < width - 0.05:
                parts.append(((a1, lat1) if left else (lat0, a0)) + (h_up, "terrace"))
            for b0, b1, hh, kind in parts:
                if ax == "x":
                    s_ = Surface(kind, x0, b0, x0 + dep, b1, hh, bld=L.id) if sg < 0 else Surface(kind, x1 - dep, b0, x1, b1, hh, bld=L.id)
                else:
                    s_ = Surface(kind, b0, z0, b1, z0 + dep, hh, bld=L.id) if sg < 0 else Surface(kind, b0, z1 - dep, b1, z1, hh, bld=L.id)
                self.add(s_)
            if ax == "x":
                if sg < 0:
                    x0 += dep
                else:
                    x1 -= dep
            else:
                if sg < 0:
                    z0 += dep
                else:
                    z1 -= dep
        L.roof.x0, L.roof.z0, L.roof.x1, L.roof.z1 = x0, z0, x1, z1

    def _reach_from(self, P, L):
        f = facing(P, L, 1.0)
        if f is None:
            return None
        if f[0] < 0.6:
            return P.h + CLIMB_MAX - 0.2
        up = max_rise(f[0], V_PLAN)
        return None if up is None else P.h + up

    def _ledge(self, L, ax, sg, s0, s1, dep, h, band=-1):
        """A ledge on L's face (axis, sign) from s0 to s1 along it, dep deep, top at h."""
        if ax == "x":
            x = L.x0 if sg < 0 else L.x1
            r = (x - dep, s0, x, s1) if sg < 0 else (x, s0, x + dep, s1)
        else:
            z = L.z0 if sg < 0 else L.z1
            r = (s0, z - dep, s1, z) if sg < 0 else (s0, z, s1, z + dep)
        return self.add(Surface("ledge", *r, h, bld=L.id, band=band, face=(ax, sg)))

    def _alley(self, L, ax, sg):
        """Width of the alley off L's face (axis, sign): to the nearest lot facing it."""
        lg = getattr(self, "_lg", None)
        if lg is not None:
            # (only a lot past the face within 99 m, beside it across, can be nearer than 99)
            if ax == "x":
                box = (L.x0 - 99.05, L.z0 - 0.05, L.x0 + 0.05, L.z1 + 0.05) if sg < 0 else (L.x1 - 0.05, L.z0 - 0.05, L.x1 + 99.05, L.z1 + 0.05)
            else:
                box = (L.x0 - 0.05, L.z0 - 99.05, L.x1 + 0.05, L.z0 + 0.05) if sg < 0 else (L.x0 - 0.05, L.z1 - 0.05, L.x1 + 0.05, L.z1 + 99.05)
            got = self._alley_in(_near(self.lots, lg, *box), L, ax, sg)
            if _GRID_CHECK:
                full = self._alley_in(self.lots, L, ax, sg)
                assert repr(got) == repr(full), f"grid: _alley {got!r} {full!r}"
            return got
        return self._alley_in(self.lots, L, ax, sg)

    def _alley_in(self, lots, L, ax, sg):
        best = 99.0
        for M in lots:
            if M is L:
                continue
            if ax == "x":
                if min(L.z1, M.z1) - max(L.z0, M.z0) < 2:
                    continue
                g = (L.x0 - M.x1) if sg < 0 else (M.x0 - L.x1)
            else:
                if min(L.x1, M.x1) - max(L.x0, M.x0) < 2:
                    continue
                g = (L.z0 - M.z1) if sg < 0 else (M.z0 - L.z1)
            if g >= -0.01:
                best = min(best, g)
        return best

    def stepped_ledge(self, L, P, gap):
        """Up the face toward P: ledge steps 5-12 m long, each 2.8-3.4 m over the last (a pier
        to climb at the seam), now and then a level step across a 2.5-4 m gap (a hop) or, on a
        long face, a 10-13 m gap with the face itself to wall-run; the last within a climb of the
        roof. The first sits where a jump from P reaches it. Needs an alley at least the ledge's
        depth + 1 m; otherwise the building drops to what P reaches (a rooftop)."""
        fa = self.face_toward(L, P)
        if fa is None:
            return
        ax, sg = fa
        alley = self._alley(L, ax, sg)
        dep = L.rng.choice([1.6, 2.0, 2.5, 3.0])
        if alley < dep + 1.0:
            dep = alley - 1.0
        if dep < 1.5:
            reach_h = self._reach_from(P, L)
            if reach_h is not None:
                L.h = L.roof.h = min(L.h, round(reach_h * 2) / 2)
            return
        g_rem = max(0.0, gap - dep)
        up = (CLIMB_MAX - 0.2) if g_rem < 0.6 else max_rise(g_rem, V_PLAN)
        if up is None:
            return
        h = round((P.h + min(up, 0.5)) * 2) / 2
        if L.h - h <= CLIMB_MAX - 0.2:
            return
        lo, hi = (L.z0, L.z1) if ax == "x" else (L.x0, L.x1)
        # The first step starts where P faces this face (a jump from P lands on it), and the
        # ledge climbs on toward whichever end has more room.
        plo, phi = ((max(lo, P.z0), min(hi, P.z1)) if ax == "x" else (max(lo, P.x0), min(hi, P.x1)))
        if phi - plo < 2.0:
            return
        d = 1 if (hi - plo) >= (phi - lo) else -1
        s = plo if d > 0 else phi
        room = (hi - plo) if d > 0 else (phi - lo)
        need = max(1, math.ceil((L.h - (CLIMB_MAX - 0.4) - h) / 2.8) + 1)   # steps to reach a climb under the roof
        spare = room - need * 5.0                  # room for hops and longer steps
        segs = []
        while True:
            seg_len = min(12.0, 5.0 + L.rng.uniform(0.0, max(0.0, spare) / need))
            e = s + d * seg_len
            if (d > 0 and e > hi) or (d < 0 and e < lo):
                e = hi if d > 0 else lo
            band = L.rng.choice([1, 2]) if segs and L.rng.random() < 0.15 else -1
            a0, a1 = min(s, e), max(s, e)
            if a1 - a0 < 3.0:
                break
            segs.append(self._ledge(L, ax, sg, a0, a1, dep, h, band))
            if L.h - h <= CLIMB_MAX - 0.2 or e in (lo, hi):
                break
            r = L.rng.random()
            if r < 0.15 and spare > 20:
                s = e + d * L.rng.uniform(10.0, 13.0)        # wall-run along the face
                spare -= 13.0
            elif r < 0.35 and spare > 6:
                s = e + d * L.rng.uniform(2.5, 4.0)          # hop
                spare -= 4.0
            elif spare > 4 and L.rng.random() < 0.7:
                s = e + d * L.rng.uniform(2.5, 3.2)          # a hop up 1 m (speed kept)
                h = round((h + 1.0) * 2) / 2
                spare -= 3.2
            else:
                s = e                                           # pier: climb
                h = round((h + L.rng.uniform(2.8, 3.2)) * 2) / 2
            if (d > 0 and s >= hi - 3) or (d < 0 and s <= lo + 3):
                break
        if segs and L.h - segs[-1].h > CLIMB_MAX - 0.2:
            L.h = L.roof.h = segs[-1].h + round(L.rng.uniform(2.8, 3.4) * 2) / 2

    def running_ledges(self, L):
        """Along a face over an alley (3-15 m) toward a lower neighbour: a ledge 1.5-3 m deep at
        about that neighbour's roof height, the whole face or most of it: you hop onto the side
        of the building and run it."""
        for ax, sg in (("x", -1), ("x", 1), ("z", -1), ("z", 1)):
            if L.rng.random() < 0.5:
                continue
            alley = self._alley(L, ax, sg)
            if not 3.0 <= alley <= 15.0:
                continue
            # The neighbour across: its roof sets the ledge height.
            M = self._across(L, ax, sg, alley)
            if M is None or L.h - M.h < 5.0:
                continue
            dep = min(L.rng.choice([1.5, 2.0, 2.5, 3.0]), alley - 1.0)
            if dep < 1.5:
                continue
            lo, hi = (L.z0, L.z1) if ax == "x" else (L.x0, L.x1)
            cut = L.rng.uniform(0.0, 0.25) * (hi - lo)
            self._ledge(L, ax, sg, lo + cut, hi, dep, round((M.h + L.rng.uniform(-1.0, 0.5)) * 2) / 2)

    def _across(self, L, ax, sg, alley):
        """running_ledges: the first building facing L's face across the alley (gap within 0.5 m
        of it: under 15.5 m)."""
        lg = getattr(self, "_lg", None)
        near = _near(self.lots, lg, L.x0 - 15.55, L.z0 - 15.55, L.x1 + 15.55, L.z1 + 15.55) if lg is not None else self.lots
        M = self._across_in(near, L, ax, sg, alley)
        if _GRID_CHECK and lg is not None:
            assert M is self._across_in(self.lots, L, ax, sg, alley), "grid: running_ledges"
        return M

    def _across_in(self, lots, L, ax, sg, alley):
        for N in lots:
            if N is L or N.kind != "building":
                continue
            f = facing(L, N, 3.0)
            if f and abs(f[0] - alley) < 0.5 and ((ax == "x" and f[3][0] == sg) or (ax == "z" and f[3][1] == sg)):
                return N
        return None

    def _end(self, L, ax, sg, near):
        for N in near:
            if N is L or N.kind != "building":
                continue
            f = facing(L, N, 6.0)
            if f and f[0] <= 7.0 and ((ax == "x" and f[3][0] == sg) or (ax == "z" and f[3][1] == sg)):
                return N
        return None

    def passage(self, L):
        """An open storey right through L (a breezeway: the floors above stand on columns),
        between two opposite faces whose neighbours' roofs are within 2 m of each other and at
        least 6 m under L's roof: 5 m wide, at their mean height."""
        if L.rng.random() < 0.5:
            return
        lg = getattr(self, "_lg", None)
        # (a face's neighbour within 7 m: the lots touching L grown by 7 m)
        near = _near(self.lots, lg, L.x0 - 7.05, L.z0 - 7.05, L.x1 + 7.05, L.z1 + 7.05) if lg is not None else self.lots
        for ax in ("x", "z"):
            ends = []
            for sg in (-1, 1):
                N = self._end(L, ax, sg, near)
                if _GRID_CHECK and lg is not None:
                    assert N is self._end(L, ax, sg, self.lots), "grid: passage"
                if N is not None:
                    ends.append(N)
            if len(ends) == 2 and abs(ends[0].h - ends[1].h) <= 2.0 and L.h - max(e.h for e in ends) >= 6.0:
                y = round((ends[0].h + ends[1].h) / 2 * 2) / 2
                if ax == "x":
                    lo, hi = max(L.z0, ends[0].z0, ends[1].z0), min(L.z1, ends[0].z1, ends[1].z1)
                    m = (lo + hi) / 2
                    self.add(Surface("passage", L.x0, m - 2.5, L.x1, m + 2.5, y, bld=L.id))
                else:
                    lo, hi = max(L.x0, ends[0].x0, ends[1].x0), min(L.x1, ends[0].x1, ends[1].x1)
                    m = (lo + hi) / 2
                    self.add(Surface("passage", m - 2.5, L.z0, m + 2.5, L.z1, y, bld=L.id))
                return

    def _slot_low(self, a, b, gap, A, B):
        """Gear Beats reserve-first (pieces flag only, c.slots_on): a catwalk across a 9-18 m
        street can be a Reach slot instead. The catwalk is built SLOT_DROP under the roofs, so
        the safe line goes down onto it and climbs B's face, and the street at roof level is
        left for the slab. Its own stream per pair (city:{seed}:slots:a:b): nothing else moves."""
        if not getattr(self, "slots_on", False) or not 9.0 <= gap <= 18.0 or abs(A.h - B.h) > CLIMB_MAX - SLOT_DROP:
            return False
        return (min(a, b), max(a, b)) in getattr(self, "slot_pairs", ())

    def _bridge_draw(self, brng, A, B):
        """gear_bridges' level-bridge draw for roofs A, B. Module cities (pieces flag): one draw per
        pair of lots, so a rebuild that changes other roofs (corridor raising unused lots) can't
        reshuffle the bridges the lines were planned over (8102 + piston module: the main line's
        first catwalk vanished after corridor, no route). Flag off: the city's own stream, as ever."""
        if getattr(self, "modules_on", False):
            return random.Random(f"city:{self.seed}:bridges:{min(A.bld, B.bld)}:{max(A.bld, B.bld)}").random()
        return brng.random()

    def gear_bridges(self):
        """Catwalks over the wide alleys the city grew across (narrow, 2.4 m; 30% of them only
        there in Drift or Rush), and gear-only catwalks over some other streets and wide alleys
        between roofs within 1.5 m of each other (the shift mechanic, built into the city)."""
        crng = random.Random(f"city:{self.seed}:catwalks")
        # The wall-run walls: a slab 0.6 m thick beside each wall-run gap, 2.2 m off the flight
        # line, from 2 m before the lip to 1 m past the landing, 4.5 m over the higher roof, on
        # piers down into the fog; 30% only there in Drift or Rush.
        # Wall-run walls are building faces (owner: "wall runs shouldn't be floating walls"):
        # for each wall-run gap, the building whose face lines the flight 0.8-4.5 m to one side
        # rises 6-10 m over it and becomes the wall (out of reach on top, a flat face to run).
        self.walls = []
        for a, b in self.wallruns:
            A, B = self.lots[a].roof, self.lots[b].roof
            if A is None or B is None:
                continue
            f = facing(A, B, 3.0)
            if f is None:
                continue
            skip = set(i for p in getattr(self, 'lines', []) for i in p) | {a, b} if getattr(self, 'lines', None) else (a, b)
            best = wall_line(A, B, f, self.lots, skip=skip)
            if best is None:
                # No building lines the gap: an infill one does, a slim tower (4 m) standing in
                # the alley between A and B on one side of the flight, joining their faces (a
                # building, on the ground, with windows: not a wall in the air).
                if not hasattr(self, "annexes"):
                    self.annexes = {}
                if (a, b) not in self.annexes and (b, a) not in self.annexes:
                    gap, t, l, n, span, depth = f
                    if n[0]:
                        olo, ohi = max(A.z0, B.z0), min(A.z1, B.z1)
                        g0, g1 = min(A.x1, B.x1), max(A.x0, B.x0)       # the alley along x
                        lat = olo + 2.2
                        X = Lot(g0, lat - 1.6 - 4.0, g1, lat - 1.6)
                    else:
                        olo, ohi = max(A.x0, B.x0), min(A.x1, B.x1)
                        g0, g1 = min(A.z1, B.z1), max(A.z0, B.z0)
                        lat = olo + 2.2
                        X = Lot(lat - 1.6 - 4.0, g0, lat - 1.6, g1)
                    X.id = len(self.lots)
                    X.kind, X.zone, X.a = "tower", self.lots[a].zone, self.lots[a].a
                    X.h = max(A.h, B.h) + crng.uniform(6.0, 10.0)
                    X.wall_for = (a, b)
                    X.rng = random.Random(f"city:{self.seed}:annex:{X.id}")
                    self.lots.append(X)
                    self.annexes[(a, b)] = X
                    self.add(Surface("tower", X.x0, X.z0, X.x1, X.z1, X.h, bld=X.id))
                continue
            Cl = best[0]
            if getattr(Cl, "module", None) is not None:
                continue              # (a module's lots stay as laid out)
            Cl.kind = "tower"
            Cl.wall_for = (a, b)
            Cl.h = max(Cl.h, max(A.h, B.h) + crng.uniform(6.0, 10.0))
        # (perf 2026-11-20: the lots are final from here on, annexes added: a grid of them for
        # blocked(), and one of the roofs for the level-bridge pairs)
        lg = (self.lots, len(self.lots), _grid_of(self.lots))
        for a, b in self.catwalks:
            A, B = self.lots[a].roof, self.lots[b].roof
            if A is None or B is None:
                continue
            f = facing(A, B, 3.0)
            if f is None:
                continue
            t, l = f[1], f[2]
            if blocked(self.lots, t, l, 1.2, min(A.h, B.h) - 2.0, skip={A.bld, B.bld}, lg=lg):
                continue
            band = -1          # gear is designed into the route afterwards (design_gear), not scattered
            y = (A.h + B.h) / 2
            low = self._slot_low(a, b, f[0], A, B)
            if low:
                y = min(A.h, B.h) - SLOT_DROP
            if f[3][0]:
                self.add(Surface("bridge", min(t[0], l[0]) + 0.5, t[1] - 1.2, max(t[0], l[0]) - 0.5, t[1] + 1.2, y, band=band))
            else:
                self.add(Surface("bridge", t[0] - 1.2, min(t[1], l[1]) + 0.5, t[0] + 1.2, max(t[1], l[1]) - 0.5, y, band=band))
            if low:
                self.surf[-1].low = True
        roofs = [s for s in self.surf if s.kind == "roof"]
        brng = random.Random(f"city:{self.seed}:bridges")
        rg = _grid_of(roofs)
        for i, A in enumerate(roofs):
            # (a pair 24 m+ apart never makes the gap test: only the roofs touching A grown by 24 m,
            # after A in the list, in order)
            if rg is not None:
                later = [roofs[j] for j in rg.query(A.x0 - 24.05, A.z0 - 24.05, A.x1 + 24.05, A.z1 + 24.05) if j > i]
                if _GRID_CHECK:
                    def _ok(B):
                        f = facing(A, B, 6.0)
                        return bool(f and 9.0 <= f[0] <= 24.0)
                    assert [B for B in later if _ok(B)] == [B for B in roofs[i + 1:] if _ok(B)], "grid: bridges"
            else:
                later = roofs[i + 1:]
            for B in later:
                f = facing(A, B, 6.0)
                if f and 9.0 <= f[0] <= 24.0 and abs(A.h - B.h) <= 1.5 and self._bridge_draw(brng, A, B) < 0.25 \
                        and not blocked(self.lots, f[1], f[2], 1.2, min(A.h, B.h) - 2.0, skip={A.bld, B.bld}, lg=lg):
                    t, l = f[1], f[2]
                    band = -1
                    if f[3][0]:
                        s = Surface("bridge", min(t[0], l[0]) + 0.5, t[1] - 1.2, max(t[0], l[0]) - 0.5, t[1] + 1.2, A.h, band=band)
                    else:
                        s = Surface("bridge", t[0] - 1.2, min(t[1], l[1]) + 0.5, t[0] + 1.2, max(t[1], l[1]) - 0.5, A.h, band=band)
                    if getattr(self, "modules", None):
                        import modules
                        if modules.crosses(self, s):
                            continue      # (8103: a level bridge over a module's street skipped its slow way)
                    self.add(s)
        if getattr(self, "modules", None):
            import modules
            modules.proxies(self)

    def build(self):
        self.split(0, 0, self.box, self.box)
        for k, L in enumerate(self.lots):
            L.id = k
        if self.plan == "braid":
            self.heights_braid()
        else:
            self.heights()
        # Repair: a building nothing reaches (its facade piece didn't fit, its neighbour is
        # across a street) comes down to what the neighbour it was set from reaches, plain;
        # until everything grown is reachable (or 8 rounds).
        if self.plan == "braid":
            return self.repair_braid()
        for rnd in range(8):
            self.roofs_and_pieces()
            self.gear_bridges()
            g = Graph(self)
            roofs = [s for s in self.surf if s.kind == "roof"]
            st = min(roofs, key=lambda s: self.lots[s.bld].a)
            seen = search(self, g, st.id, None)       # reachable at the speeds a runner has
            reached = {self.surf[i].bld for i in seen if self.surf[i].kind == "roof"}
            fix = 0
            for L in self.lots:
                if L.kind != "building" or L.id in reached or L.via is None or getattr(L, "module", None) is not None:
                    continue
                # The reached neighbour that reaches it highest: it comes down to that, plain.
                best = None
                cands = [P for P, _ in L.preds] if self.plan == "braid" else self.lots
                for P in cands:
                    if P.id in reached and P.kind == "building":
                        f = facing(P, L, 3.0)
                        if f is not None and f[0] <= 15.0:
                            r = self._reach_from(P, L) if f[0] <= 9.0 else P.h
                            if r is not None and (best is None or r > best[0]):
                                best = (r, P, f[0])
                if best is None:
                    continue
                L.h = min(L.h, round(best[0] * 2) / 2) if best[2] <= 9.0 else best[1].h
                L.via = (best[1], best[2])
                L.plain = True
                if best[2] > 9.0:
                    self.catwalks.append((best[1].id, L.id))
                fix += 1
            if getattr(self, "modules", None):
                import modules
                fix += modules.repair(self, reached)
            if not fix:
                break
        self.log.append(f"repair rounds {rnd + 1}, reached {len(reached)} of {sum(1 for L in self.lots if L.kind == 'building')} buildings")
        kinds = {}
        for s in self.surf:
            kinds[s.kind] = kinds.get(s.kind, 0) + 1
        self.log.append(f"{len(self.lots)} lots; sections {[z for _, _, z in self.arcs]}; surfaces {kinds}")


# ---- the move graph ---------------------------------------------------------------------------

# ---- the native move graph (perf 2026-11-20) ---------------------------------------------------
# native/movegraph.cpp is Graph._pairs (with facing, blocked, _wall, wall_line, _wall_lands, _lanes,
# _arc_y and the _Grid indexes) in C++, bit for bit; built by native/build.sh, loaded with ctypes.
# The Python stays the source of truth: without the library (or GB_NATIVE=0) it runs instead, and
# GB_NATIVE=check runs both on every graph and stops at the first difference. A graph the port
# can't follow exactly (a non-float coordinate that would change a stored value's type) runs the
# Python.

def _native_load():
    if os.environ.get("GB_NATIVE", "1") == "0":
        return None
    lib_path = pathlib.Path(__file__).resolve().parent / "native" / "libmovegraph.dylib"
    if not lib_path.exists():
        return None
    import ctypes
    lib = ctypes.CDLL(str(lib_path))
    P, I = ctypes.c_void_p, ctypes.c_int
    lib.mg_build.argtypes = [I, P, P, I, P, P, I, P, I, P, P, P, I, P, P, I, P, ctypes.POINTER(P)]
    lib.mg_build.restype = I
    lib.mg_result.argtypes = [P, ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(P), ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(P)]
    lib.mg_result.restype = None
    lib.mg_free.argtypes = [P]
    lib.mg_free.restype = None
    lib.mg_stride.restype = I
    q, d = ctypes.c_int64, ctypes.c_double
    lib.ms_graph.argtypes = [q, P, q, P, q, P, q, P, q, P, P, P, P]
    lib.ms_graph.restype = P
    lib.ms_graph_free.argtypes = [P]
    lib.ms_graph_free.restype = None
    lib.ms_search.argtypes = [P, q, P, P, q, P, q, q, P, d, P, d, d, d, I, I, P, ctypes.POINTER(P)]
    lib.ms_search.restype = I
    lib.ms_result.argtypes = [P, ctypes.POINTER(I), ctypes.POINTER(d), ctypes.POINTER(q), ctypes.POINTER(P)]
    lib.ms_result.restype = None
    lib.ms_free.argtypes = [P]
    lib.ms_free.restype = None
    return lib


_NATIVE = _native_load()
_NATIVE_CHECK = os.environ.get("GB_NATIVE") == "check"
_NATIVE_STATS = {"native": 0, "python": 0}
if os.environ.get("GB_NATIVE_STATS"):
    import atexit
    atexit.register(lambda: print(f"native move graphs: {_NATIVE_STATS}; searches: {_NSTATS}", file=sys.stderr))
_MOVES = ("walk", "vault", "climb", "drop", "jump", "dropjump", "wallrun")
_NS = {(1, 0): (1, 0), (-1, 0): (-1, 0), (0, 1): (0, 1), (0, -1): (0, -1)}
_NONE_ID = -(1 << 63)


def _native_skip(why):
    _NATIVE_STATS["python"] += 1
    _NATIVE_STATS[why] = _NATIVE_STATS.get(why, 0) + 1
    return None


def _ints5(*vs):
    """Bits for which of the values are Python ints (1, 2, 4, ...), or -1 for anything not an int or
    a float (a bool, a numpy scalar: the port doesn't follow those)."""
    b = 0
    for i, v in enumerate(vs):
        t = type(v)
        if t is int:
            if not -(1 << 53) <= v <= (1 << 53):
                return -1
            b |= 1 << i
        elif t is not float:
            return -1
    return b


def _native_pairs(g, S, lots):
    """Graph._pairs in native/movegraph.cpp -> the out dict, or None to run the Python."""
    import ctypes
    from array import array
    F = float
    sf, si, first = array("d"), array("q"), {}
    for i, s in enumerate(S):
        x0, z0, x1, z1, h = s.x0, s.z0, s.x1, s.z1, s.h
        ints = _ints5(x0, z0, x1, z1, h)
        if ints < 0:
            return _native_skip(f"surface {s.kind} {[type(v).__name__ for v in (x0, z0, x1, z1, h)]}")
        k = s.kind
        fl = (1 if k in ("tower", "gone") else 0) | (2 if k == "bridge" else 0) | (4 if k == "passage" else 0) \
            | (8 if k == "roof" else 0) | (16 if k == "ledge" else 0) | (32 if k in ("ledge", "passage", "deck") else 0)
        if getattr(s, "low", False):
            fl |= 64
        sh = getattr(s, "slot_h", None)
        if sh is not None:
            fl |= 128
        bld, sid = s.bld, s.id
        if (bld is not None and type(bld) is not int) or type(sid) is not int:
            return _native_skip(f"surface ids {type(bld).__name__} {type(sid).__name__}")
        sf.extend((F(x0), F(z0), F(x1), F(z1), F(h), F(sh) if sh is not None else 0.0, s.cx, s.cz))
        si.extend((sid, _NONE_ID if bld is None else bld, fl, first.setdefault(id(s), i), ints))
    lf, li = array("d"), array("q")
    for L in lots:
        if type(L.id) is not int:
            return _native_skip(f"lot id {type(L.id).__name__}")
        lf.extend((F(L.x0), F(L.z0), F(L.x1), F(L.z1), F(L.h)))
        li.extend((L.id, 1 if L.kind == "filler" else 0))
    walls = getattr(g.c, "walls", [])
    wf = array("d")
    for W in walls:
        wf.extend((F(W.x0), F(W.z0), F(W.x1), F(W.z1), F(W.h), F(W.cx), F(W.cz)))
    mf, mi, iv = array("d"), array("q"), array("d")
    for (R, ivs, bld, sid), top in zip(g.masses, g._mtop):
        x0, z0, x1, z1 = R.x0, R.z0, R.x1, R.z1
        ints = _ints5(x0, z0, x1, z1, 0.0)
        if ints < 0 or (bld is not None and type(bld) is not int) or (sid is not None and type(sid) is not int):
            return _native_skip(f"mass {type(R).__name__} {[type(v).__name__ for v in (x0, z0, x1, z1, bld, sid)]}")
        mf.extend((F(x0), F(z0), F(x1), F(z1), F(top)))
        mi.extend((_NONE_ID if bld is None else bld, _NONE_ID if sid is None else sid, len(iv) // 2, len(ivs), ints))
        for y0, y1 in ivs:
            iv.extend((F(y0), F(y1)))
    traj = array("d")
    for d, y in ENV["jumps"]["kinds"]["jump"]["10.0"]["traj"]:
        traj.extend((F(d), F(y)))
    kk = array("d", (VAULT_MAX, CLIMB_MAX, DROP_MAX, WALL_GAP[0], WALL_GAP[1], EDGE_CLEAR, SIDE_CLEAR, WALL_LAND, FALL_G))
    lv = array("d", LANE_V)

    def ptr(a):
        return a.buffer_info()[0] if len(a) else None
    h = ctypes.c_void_p()
    rc = _NATIVE.mg_build(len(S), ptr(sf), ptr(si), len(lots), ptr(lf), ptr(li), len(walls), ptr(wf),
                          len(g.masses), ptr(mf), ptr(mi), ptr(iv), len(traj) // 2, ptr(traj),
                          ptr(kk), len(lv), ptr(lv), ctypes.byref(h))
    try:
        if rc != 0:
            return _native_skip("native refused")
        ne, nd, ep, dp = ctypes.c_int64(), ctypes.c_int64(), ctypes.c_void_p(), ctypes.c_void_p()
        _NATIVE.mg_result(h, ctypes.byref(ne), ctypes.byref(ep), ctypes.byref(nd), ctypes.byref(dp))
        st = _NATIVE.mg_stride()
        E = array("d")
        if ne.value:
            E.frombytes(ctypes.string_at(ep.value, ne.value * st * 8))
        D = array("d")
        if nd.value:
            D.frombytes(ctypes.string_at(dp.value, nd.value * 8))
    finally:
        _NATIVE.mg_free(h)
    E, D = E.tolist(), D.tolist()
    out = {s.id: [] for s in S}
    for r in range(0, len(E), st):
        ai, bi, mc, gap, dy, t0, t1, l0, l1, nx, nz, span, depth, wk, wv, hl, lat, lo, ti = E[r:r + 19]
        if ti:
            ti = int(ti)      # (Python ints in, ints out: the box's corner lots stand at 0)
            if ti & 1:
                gap = int(gap)
            if ti & 2:
                dy = int(dy)
            if ti & 4:
                span = int(span)
            if ti & 8:
                depth = int(depth)
        A, B = S[int(ai)], S[int(bi)]
        wall = None if wk == 0 else ("w", int(wv)) if wk == 1 else int(wv)
        lanes, stops = None, ()
        if lo >= 0:
            p = int(lo)
            lanes = []
            for v in LANE_V:
                k = int(D[p])
                lanes.append((v, [(D[p + 1 + 2 * j], D[p + 2 + 2 * j]) for j in range(k)]))
                p += 1 + 2 * k
            k = int(D[p])
            stops = tuple((int(a) if fi & 1 else a, int(b) if fi & 2 else b)
                          for a, b, fi in ((D[p + 1 + 3 * j], D[p + 2 + 3 * j], int(D[p + 3 + 3 * j])) for j in range(k)))
        out[A.id].append({"to": B.id, "move": _MOVES[int(mc)], "t": (t0, t1), "l": (l0, l1), "gap": gap, "dy": dy,
                          "wall": wall, "band": B.band, "depth": depth, "fband": A.band, "n": _NS[(int(nx), int(nz))],
                          "span": span, "lat": lat if hl else None, "lanes": lanes, "stops": stops})
    _NATIVE_STATS["native"] += 1
    return out


def _native_compare(py, nat):
    """GB_NATIVE=check: the native edges must be the Python's, value for value and type for type."""
    a, b = list(py.items()), list(nat.items())
    if repr(a) == repr(b):
        return
    for (ka, ea), (kb, eb) in zip(a, b):
        if repr((ka, ea)) != repr((kb, eb)):
            for i, (x, y) in enumerate(zip(ea, eb)):
                if repr(x) != repr(y):
                    raise AssertionError(f"native move graph differs at surface {ka} edge {i}:\n py  {x!r}\n nat {y!r}")
            raise AssertionError(f"native move graph differs at surface {ka}: {len(ea)} vs {len(eb)} edges")
    raise AssertionError(f"native move graph differs: {len(a)} vs {len(b)} surfaces")


class Graph:
    """Edges A -> B between surfaces: the move, its takeoff and landing points, what it needs."""

    def __init__(self, city):
        self.c = city
        S = city.surf
        self.out = {s.id: [] for s in S}
        lots = city.lots
        self.masses = self._masses()
        self._mtop = [max(y1 for _, y1 in ivs) for _, ivs, _, _ in self.masses]
        nat = _native_pairs(self, S, lots) if _NATIVE is not None else None
        if nat is None or _NATIVE_CHECK:
            self._pairs(S, lots)
            if nat is not None:
                _native_compare(self.out, nat)
        else:
            self.out = nat
        # Gear Beats fixture strips (modules.proxies, pieces flag only): a strip's crossing is one
        # way, entered from its entry roof only, left onto its exit roof only (8103: a line walked
        # back over a strip's proxy and ran the strip twice)
        sp = [s for s in S if getattr(s, "strip", False)]
        if sp:
            ids = {s.id: s for s in sp}
            for a_id in list(self.out):
                A_ = S[a_id]
                if a_id in ids:
                    self.out[a_id] = [e for e in self.out[a_id] if S[e["to"]].bld == ids[a_id].strip_to]
                else:
                    self.out[a_id] = [e for e in self.out[a_id] if e["to"] not in ids or A_.bld == ids[e["to"]].strip_from]
        self.log = f"{sum(len(v) for v in self.out.values())} moves"

    def _pairs(self, S, lots):
        """Every move from each surface to the ones near it (the source of truth: native/movegraph.cpp
        mirrors this, _lanes, _wall, _wall_lands, facing and blocked bit for bit)."""
        self._mgrid = _Grid([R for R, _, _, _ in self.masses])
        sgrid = _Grid(S)
        for A in S:
            if A.kind in ("tower", "gone"):
                continue
            # (only surfaces within the 16 m gap cap can pass facing() and the gap test below)
            for bi in sgrid.query(A.x0 - 16.05, A.z0 - 16.05, A.x1 + 16.05, A.z1 + 16.05):
                B = S[bi]
                if B is A or B.kind in ("tower", "gone"):
                    continue
                f = facing(A, B)
                if f is None:
                    continue
                gap, t, l, n, span, depth = f
                if gap > 16.0:
                    continue
                dy = B.h - A.h
                m, wall, lat = None, None, None
                if (A.kind == "bridge" or B.kind == "bridge") and not (getattr(A, "low", False) or getattr(B, "low", False)):
                    if gap < 1.0 and abs(dy) <= 0.6:
                        m = "walk"
                elif gap < 0.6:
                    if abs(dy) <= 0.3:
                        m = "walk"
                    elif 0.3 < dy <= VAULT_MAX:
                        m = "vault"
                    elif VAULT_MAX < dy <= CLIMB_MAX:
                        m = "climb"
                    elif -DROP_MAX <= dy < -0.3:
                        m = "drop"
                elif gap <= 9.0 and -DROP_MAX <= dy <= 1.2:
                    m = "jump" if dy > -2.0 else "dropjump"
                elif WALL_GAP[0] <= gap <= WALL_GAP[1] and -3.0 <= dy <= 1.0:
                    wall = self._wall(A, B, t, l, n)
                    if wall is not None:
                        m = "wallrun"
                        lat = self._lat
                if m is None:
                    continue
                if B.kind == "passage" and getattr(B, "slot_h", None) is not None and A.bld != B.bld \
                        and A.h + 1.7 > B.h + B.slot_h:
                    continue          # (a module's open storey: its mouth's top is under the runner's head)
                if m == "wallrun" and not self._wall_lands(B, wall, lat, t, n):
                    continue          # the run comes off its wall too near the landing's side edge
                if gap >= 0.6 and blocked(lots, t, l, 0.6, min(A.h, B.h) - 1.0, skip={A.bld, B.bld}):
                    continue          # a building stands in the gap
                # Same building: the roof and its own pieces join only by a climb up from a piece
                # (a run-off from the roof would overshoot a ledge), terrace to terrace / roof.
                if A.bld is not None and A.bld == B.bld and A.kind == "roof" and B.kind in ("ledge", "passage", "deck"):
                    continue
                lanes, stops = None, ()
                if m in ("jump", "dropjump", "drop"):
                    lanes, stops = self._lanes(A, B, m, t, l, n, span, depth, gap, dy)
                    if not any(fr for _, fr in lanes):
                        continue      # no line across that clears every face beside the flight
                self.out[A.id].append({"to": B.id, "move": m, "t": t, "l": l, "gap": gap, "dy": dy, "wall": wall,
                                       "band": B.band, "depth": depth, "fband": A.band, "n": n, "span": span, "lat": lat,
                                       "lanes": lanes, "stops": stops})

    def _masses(self):
        """Everything solid a runner in the air could touch: each building as its stepped shape
        (a terraced one as its roof and shelves), an open deck storey left open, run walls.
        -> [(rect, [(y0, y1)], building id, surface id)]."""
        c = self.c
        S = c.surf
        parts = {}
        for s in S:
            if s.kind in ("roof", "terrace", "tower") and s.bld is not None:
                parts.setdefault(s.bld, []).append(s)
        out = []
        for L in c.lots:
            if L.kind == "filler":
                continue
            dk = getattr(L, "deck", None)

            def iv(top):
                return [(-1e9, dk.h), (dk.h + PASS_H, top)] if dk is not None else [(-1e9, top)]
            if any(s.kind == "terrace" for s in parts.get(L.id, [])):
                for s in parts[L.id]:
                    out.append((s, iv(s.h) if s.kind == "roof" else [(-1e9, s.h)], L.id, s.id))
            else:
                out.append((L, iv(L.h), L.id, None))
        for W in getattr(c, "walls", []):
            out.append((W, [(-1e9, W.h)], None, None))
        # Gear Beats pieces (setpieces.py): every pose, sweep and housing is solid to a flight.
        for R, ivs in getattr(c, "extra_masses", []):
            out.append((R, ivs, None, None))
        return out

    def _lanes(self, A, B, m, t, l, n, span, depth, gap, dy):
        """The lines across a gap that keep the flight SIDE_CLEAR off every face beside it
        that stands over the runner's feet there: a face within ~1 m of a flight catches a
        wall-run (Player._touching_wall: a 0.65 m side probe off a 0.4 m body) and the jump
        never crosses (city 1024 / 1026 / 3, 2026-11-18). A part of either building standing in
        the way counts too (city 1024: a terrace's run-off through its own top storey). The
        feet follow the measured arc (a run-off: a fall), so it depends on the takeoff speed:
        -> ([(speed, lateral intervals in world coords)] for LANE_V, backstops) where backstops
        are the lateral intervals a face stands right past the landing's far edge (an
        overshoot hits it rather than flying off)."""
        ax = 0 if n[0] else 1
        sg = n[0] or n[1]
        lip = t[ax] + sg * 0.5
        far = (B.x1 if sg > 0 else B.x0) if ax == 0 else (B.z1 if sg > 0 else B.z0)
        near_b = (B.x0 if sg > 0 else B.x1) if ax == 0 else (B.z0 if sg > 0 else B.z1)
        c = t[1 - ax]
        # kept EDGE_CLEAR inside the stretch both floors share: a full-flow jump along a floor's
        # side edge drifts off it (city 2: 0.8 m in, city 4: 1.5 m in, 2026-11-18)
        # a drop-jump flies longer, so any sideways drift off the run-up carries further (city 2:
        # a 6 m drop-jump 2 m in from the landing's side edge clipped it, 2026-11-18)
        half = max(0.0, span / 2 - EDGE_CLEAR - (1.0 if dy < -2.5 else 0.0))
        cands, stops = [], []
        lo_all = lip - sg * 1.1
        # The masses the checks below can keep: a backstop (its near face just past the far edge,
        # anywhere across) or a candidate (reaching past lip - 1.1 along the flight, within the
        # lane +- SIDE_CLEAR across): two strips of the grid, in the masses' own order.
        BIG = 1e9
        if ax == 0:
            st = (far - 0.06, -BIG, far + 0.81, BIG) if sg > 0 else (far - 0.81, -BIG, far + 0.06, BIG)
            ca = (lip - 1.11, c - half - SIDE_CLEAR - 0.01, BIG, c + half + SIDE_CLEAR + 0.01) if sg > 0 else \
                (-BIG, c - half - SIDE_CLEAR - 0.01, lip + 1.11, c + half + SIDE_CLEAR + 0.01)
        else:
            st = (-BIG, far - 0.06, BIG, far + 0.81) if sg > 0 else (-BIG, far - 0.81, BIG, far + 0.06)
            ca = (c - half - SIDE_CLEAR - 0.01, lip - 1.11, c + half + SIDE_CLEAR + 0.01, BIG) if sg > 0 else \
                (c - half - SIDE_CLEAR - 0.01, -BIG, c + half + SIDE_CLEAR + 0.01, lip + 1.11)
        near = sorted(set(self._mgrid.query(*st)) | set(self._mgrid.query(*ca)))
        for mi in near:
            R, ivs, bld, sid = self.masses[mi]
            if sid is not None and sid in (A.id, B.id):
                continue
            if sid is None and bld is not None and ((A.bld == bld and A.kind != "ledge") or (B.bld == bld and B.kind != "ledge")):
                continue          # the building the runner stands in / lands in (its shape: its parts)
            ra0, ra1 = (R.x0, R.x1) if ax == 0 else (R.z0, R.z1)
            rl0, rl1 = (R.z0, R.z1) if ax == 0 else (R.x0, R.x1)
            top = self._mtop[mi]
            if top > B.h + 1.0 and ((sg > 0 and far - 0.05 <= ra0 <= far + 0.8) or (sg < 0 and far - 0.8 <= ra1 <= far + 0.05)):
                stops.append((rl0, rl1))      # a face just past the far edge: a backstop
            # along the flight, measured from the lip
            d0 = (ra0 - lip) * sg if sg > 0 else (lip - ra1)
            d1 = (ra1 - lip) * sg if sg > 0 else (lip - ra0)
            if d1 <= -1.1 or top <= min(A.h, B.h) + 0.3:
                continue
            if rl1 + SIDE_CLEAR <= c - half or rl0 - SIDE_CLEAR >= c + half:
                continue
            cands.append((max(d0, -1.1), d1, ivs, rl0, rl1))
        nb = (near_b - lip) * sg                # the landing's near edge, from the lip
        nf = (far - lip) * sg
        out = []
        for v in LANE_V:
            free = [(c - half, c + half)]
            for d0, d1, ivs, rl0, rl1 in cands:
                hit = False
                x = d0
                while x <= d1 + 1e-6 and not hit:
                    if m == "drop":
                        feet = A.h - 0.5 * FALL_G * (max(x, 0.0) / v) ** 2
                    else:
                        feet = A.h + _arc_y((x + 0.5 + 0.6) * 10.0 / v)   # taken off up to 0.6 m short
                    if x >= nb and feet <= B.h:
                        break                           # landed
                    if x > nf + 0.5 and feet < B.h - 3.0:
                        break                           # long past it (flown off: landing() refuses)
                    hit = any(y0 < feet + 1.8 and y1 > feet + 0.3 for y0, y1 in ivs)
                    x += 0.3
                if not hit:
                    continue
                f0, f1 = rl0 - SIDE_CLEAR, rl1 + SIDE_CLEAR
                nxt = []
                for a_, b_ in free:
                    if f1 <= a_ or f0 >= b_:
                        nxt.append((a_, b_))
                        continue
                    if f0 > a_:
                        nxt.append((a_, f0))
                    if f1 < b_:
                        nxt.append((f1, b_))
                free = nxt
                if not free:
                    break
            out.append((v, free))
        return out, tuple(stops)

    def _wall_lands(self, B, wall, lat, t, n):
        """A wall-run's runner is on the face (0.45 m off it) when the wall ends and drifts as
        it lets go: the landing must reach WALL_LAND m past that line on both sides across the
        run (city 11: 1.0 m in, the bot came off the end and fell beside the roof)."""
        ax = 1 if n[0] else 0           # the lateral axis
        if isinstance(wall, tuple):
            W = self.c.walls[wall[1]]
            c0 = t[ax]
            lo_w, hi_w = (W.z0, W.z1) if ax == 1 else (W.x0, W.x1)
            face = hi_w if c0 > hi_w else lo_w
        else:
            C = self.c.lots[wall]
            lo_w, hi_w = (C.z0, C.z1) if ax == 1 else (C.x0, C.x1)
            ref = lat if lat is not None else t[ax]
            face = hi_w if abs(ref - hi_w) < abs(ref - lo_w) else lo_w
        ref = lat if lat is not None else t[ax]
        run = face + (0.45 if ref > face else -0.45)
        lo, hi = (B.z0, B.z1) if ax == 1 else (B.x0, B.x1)
        return lo + WALL_LAND <= run <= hi - WALL_LAND

    def _wall(self, A, B, t, l, n):
        """A building face lining the flight from t to l, 1-4.5 m to one side, standing 3 m+ over
        the takeoff: the wall to run (it can be A's or B's own building: a ledge's face)."""
        top = max(A.h, B.h) + 3.0
        self._lat = None      # (a placed wall stands at the middle: no stale line from the last lot wall)
        for k, W in enumerate(getattr(self.c, "walls", [])):
            if W.h < top:
                continue
            if n[0]:
                if W.x0 <= min(t[0], l[0]) + 1 and W.x1 >= max(t[0], l[0]) - 1 and 0.8 <= abs(W.cz - t[1]) <= 3.3:
                    return ("w", k)
            else:
                if W.z0 <= min(t[1], l[1]) + 1 and W.z1 >= max(t[1], l[1]) - 1 and 0.8 <= abs(W.cx - t[0]) <= 3.3:
                    return ("w", k)
        tall = [C for C in self.c.lots if C.kind != "filler" and C.h >= top]
        f = facing(A, B)
        w = wall_line(A, B, f, tall) if f else None
        if w is None:
            return None
        self._lat = w[1]
        return w[0].id

    def step(self, e, v_take):
        """Can the move be made at takeoff speed v_take? -> (ok, landing speed, airtime s)."""
        m, gap, dy, band, depth = e["move"], e["gap"], e["dy"], e["band"], e["depth"]
        ok, v, t = False, 0.0, 0.0
        if m == "walk":
            ok, v, t = True, v_take, 0.0
        elif m == "vault":
            ok, v, t = True, max(8.0, v_take - 1.0), 0.25
        elif m == "climb":
            # Not off a gear-only floor: a climb stops you dead at the face, and under the gear's
            # minimum the gear collapses and the floor goes (City 5's bot, 2026-11-18).
            ok, v, t = e.get("fband", -1) < 1, CLIMB_V, 0.6
        elif m == "drop":
            # A run-off lands this far out; the landing must be deep enough (air brake: 60%).
            tf = math.sqrt(2 * -dy / FALL_G)
            ok, v, t = depth >= 0.6 * v_take * tf, v_take, tf
        elif m in ("jump", "dropjump"):
            ok = gap <= reach(v_take, dy) * JUMP_MARGIN and (depth >= 1.4 if dy > -2.5 else depth >= 4.0)
            v, t = v_take, gap / max(v_take, 1.0) + 0.2
        elif m == "wallrun":
            ok = v_take >= 8.0
            w = e["wall"]
            if ok and isinstance(w, tuple) and self.c.walls[w[1]].band >= 1:
                wb = self.c.walls[w[1]].band      # a gear-only wall: be in its gear at the lip
                ok = v_take >= MINS[wb] + GEAR_MARGIN
                v_take = min(v_take, CAPS[wb])
            v, t = max(11.2, min(v_take + 1.2, 15.0)), gap / max(v_take, 1.0) + 0.3
        if ok and band >= 1:
            # Onto a gear-only piece: the runner carries that gear (shift down clamps to its top).
            if v < MINS[band] + GEAR_MARGIN:
                return False, 0, 0
            v = min(v, CAPS[band])
        return ok, v, t


def touchdown(S, e, lp, vt):
    """Where a runner really lands: a jump at speed vt carries reach(vt, dy) - gap past the near
    edge (the route bot never brakes in the air), a run-off drop v x t_fall; kept 0.6 m inside
    the landing. (City 24's bot overshot a 5 m roof and couldn't turn, 2026-11-18.)"""
    m, n = e["move"], e["n"]
    if m in ("jump", "dropjump"):
        over = max(0.0, reach(vt, e["dy"]) - e["gap"])
    elif m == "drop":
        over = vt * math.sqrt(2 * -e["dy"] / FALL_G)
    else:
        return lp
    B = S[e["to"]]
    return B.clamp(lp[0] + n[0] * over, lp[1] + n[1] * over)


def landing(S, e, lp, vt, k=0.0):
    """touchdown(), or None when the runner would carry past the landing's far edge into the
    air: the route bot never brakes (city 3: a 5.5 m run-off at 15 m/s flies 12.9 m, the roof
    was 9 m deep; touchdown() clamped that onto the roof and the route turned there). Measured
    from the takeoff (0.5 m short of the lip) to where the arc comes down, kept 0.4 m inside the
    far edge. A face right past the far edge (a terrace's next storey) stops the runner."""
    m = e["move"]
    if m not in ("jump", "dropjump", "drop"):
        return touchdown(S, e, lp, vt)
    n = e["n"]
    if m == "drop":
        out = vt * math.sqrt(2 * -e["dy"] / FALL_G) - 0.5          # from the lip, past lp
    else:
        out = reach(vt, e["dy"]) - e["gap"] - 1.0                   # from 0.5 m short of the lip
    B = S[e["to"]]
    ax = 0 if n[0] else 1
    sg = n[0] or n[1]
    far = (B.x1 if sg > 0 else B.x0) if ax == 0 else (B.z1 if sg > 0 else B.z0)
    room = (far - lp[ax]) * sg - 0.4
    lat0 = lp[1] if n[0] else lp[0]
    if out > room:
        if not any(a - 0.4 <= lat0 <= b + 0.4 for a, b in e.get("stops", ())):
            return None
    q = touchdown(S, e, lp, vt)
    if k:
        # a jump run at from the side drifts that way: down on the floor, on a clear line
        lat = lat0 + k * (e["gap"] + 1.0 + max(out, 0.0))
        lo, hi = (B.z0, B.z1) if n[0] else (B.x0, B.x1)
        if not lo + 0.6 <= lat <= hi - 0.6:
            return None
        if e.get("lanes") and not any(a <= lat0 <= b and a - 0.3 <= lat <= b + 0.3 for a, b in lanes_at(e, vt)):
            return None
        q = (q[0], lat) if n[0] else (lat, q[1])
    return q


def spawn_run(S, a, e):
    """Takeoff speed of the first move: the bot spawns at rest on the start roof's corner
    furthest from the first takeoff (city_build) and reaches V_SPAWN within a few steps, then
    builds speed by the flow model (city 27: 9.9 m/s at the first lip, planned at 12+)."""
    A = S[a]
    t0 = A.clamp(*e["t"])
    corners = [(A.x0 + 1.0, A.z0 + 1.0), (A.x1 - 1.0, A.z0 + 1.0), (A.x0 + 1.0, A.z1 - 1.0), (A.x1 - 1.0, A.z1 - 1.0)]
    sp = max(corners, key=lambda q: math.dist(q, t0))
    return run_speed(V_SPAWN, math.dist(sp, t0))


def approach(S, a, e, p, v, din, spawn=False):
    """Setting up move e from surface a for a runner at p heading din at v: -> (takeoff,
    landing, takeoff speed, turned) or None. A takeoff off to the side of the runner (more than
    ~15 deg off the move's line) is a swerve onto it, not a straight run: the bot took a jump
    41 deg off its line on city 10 and one 90 deg off it after a climb on city 1024
    (2026-11-18). A swerve needs the S-bend's length at that speed (two arcs of radius
    v^2 / A_LAT) plus 2 m straight; a turn RUNUP m of straight run. A takeoff behind the runner
    (landed past it) can't be made."""
    A = S[a]
    n = e["n"]
    v_est = run_speed(v, math.dist(p, e["t"]))
    tp, lp = points(S, a, e, p, v_est)
    if e.get("lanes") and not lanes_at(e, v_est):
        return None
    d = math.dist(p, tp)
    dx, dz = tp[0] - p[0], tp[1] - p[1]
    along = dx * n[0] + dz * n[1]
    lat = abs(dx * n[1] - dz * n[0])
    dot_in = din[0] * n[0] + din[1] * n[1] if din is not None else 1.0
    turn = din is not None and dot_in < 0.5
    side = e["move"] != "walk" and d > 1.0 and lat > 0.3 + SIDE_TAN * max(along, 0.0)
    if e["move"] in ("jump", "dropjump", "drop", "wallrun", "vault") and din is not None and along < -0.05:
        return None
    if e["move"] != "walk":
        if turn and along < (RUNUP if not CARVE or dot_in < -0.5 else carve_runup(v)):
            return None
        if side and not turn:
            r = v_est * v_est / A_LAT
            need = (2 * math.sqrt(max(r * lat - lat * lat / 4, 0.0)) if lat < 2 * r else 2 * r + (lat - 2 * r)) + 2.0
            if along < need:
                return None
    vt = spawn_run(S, a, e) if spawn else run_speed(v, d)
    if turn:
        # A turn onto the move costs speed (City 5's bot: 15.1 -> 12.2 m/s through a 90 deg
        # turn before a lip): down to 12.5, then the last 8 m build it back.
        vt = min(vt, run_speed(min(v, TURN_V), min(d, 8.0)))
        if CARVE and dot_in < -0.5:
            vt = min(vt, run_speed(CARVE_PLANT_V, d))       # a reversal plants: from rest
        elif CARVE and dot_in < -0.17:
            vt = min(vt, run_speed(v * CARVE_V_SHARP, min(d, 8.0)))
    # Run straight at a takeoff a little to the side (under ~25 deg off the line) and the jump
    # goes that way: longer, and drifting sideways (landing() checks where it comes down).
    k = 0.0
    if not (turn or side) and along > 0.5 and lat > 0.3:
        k = (dz if n[0] else dx) / along
        if e["move"] in ("jump", "dropjump") and e["gap"] * math.sqrt(1 + k * k) > reach(vt, e["dy"]) * JUMP_MARGIN:
            return None
    return tp, lp, vt, turn or side, k


def heading(din, e):
    """Which way the runner heads after move e (a step onto a touching surface in the way
    they're running doesn't change it; a step that turns does: city 1026 walked onto a bridge
    and back for free)."""
    n = e["n"]
    if e["move"] == "walk" and din is not None and din[0] * n[0] + din[1] * n[1] >= 0.5:
        return din
    return n


def follow(S, graph, a, e, p, v, din, spawn=False):
    """Replays one move of a found route: -> (takeoff, landing, takeoff speed, turned, landing
    point, landing speed, airtime)."""
    ap = approach(S, a, e, p, v, din, spawn)
    if ap is None:                      # (only for lines made before these checks)
        tp, lp = points(S, a, e, p)
        ap = (tp, lp, run_speed(v, math.dist(p, tp)), False, 0.0)
    tp, lp, vt, turned, k = ap
    ok, vl, air = graph.step(e, vt)
    q = landing(S, e, lp, vt, k) or touchdown(S, e, lp, vt)
    return tp, lp, vt, turned, q, vl, air


def lanes_at(e, v):
    """A move's clear lines for a takeoff at v (the next speed class up)."""
    for vc, fr in e["lanes"]:
        if v is None or v <= vc + 0.05:
            return fr
    return e["lanes"][-1][1]


def points(S, a, e, p, v=None):
    """Takeoff and landing for move e from surface a, for a runner at p: the point on the edge
    straight ahead of them (the nearest along the facing stretch), not its middle; a runner
    meets a face head on and climbs it rather than glancing off into a wall-run (City 5's bot,
    2026-11-18). A wall-run keeps the middle (its wall is placed there)."""
    t, l, n = e["t"], e["l"], e["n"]
    u = 0.0
    if e["move"] == "wallrun" and e.get("lat") is not None:
        u = e["lat"] - (t[1] if n[0] else t[0])     # along its wall's face
    elif e.get("lanes"):
        # the line nearest the runner that keeps the flight clear of faces beside it
        c0 = t[1] if n[0] else t[0]
        want = c0 if p is None else (p[1] if n[0] else p[0])
        best = None
        for a_, b_ in lanes_at(e, v):
            q = max(a_, min(b_, want))
            if best is None or abs(q - want) < abs(best - want):
                best = q
        u = (c0 if best is None else best) - c0
    elif e["move"] != "wallrun" and p is not None:
        half = max(0.0, e.get("span", 0.0) / 2 - 0.8)
        u = (p[1] - t[1]) if n[0] else (p[0] - t[0])
        u = max(-half, min(half, u))
    if n[0]:
        tp, lp = (t[0], t[1] + u), (l[0], l[1] + u)
    else:
        tp, lp = (t[0] + u, t[1]), (l[0] + u, l[1])
    B = S[e["to"]]
    return S[a].clamp(*tp), B.clamp(*lp)


TURN_ROOM = 11.0       # a planned line turns only on a lot this long both ways
RUNUP = 6.0            # m of straight run-up a move needs after a turn (City 24's bot, 2026-11-18)
PASS_H = 6.0           # clear height of an open storey / arcade
TURN_V = 12.5          # speed out of a quarter turn at full flow (measured on the route bot)
A_LAT = 20.0           # m/s2 a runner turns with on the ground (envelope: 11 m/s round 5.5 m)
LANE_V = (10.0, 12.5, V_MAX)   # takeoff speeds a jump's clear lines are worked out for
WALL_LAND = 1.5        # m a wall-run's line comes down inside the landing, across the run
EDGE_CLEAR = 2.0       # m a jump's line keeps inside the side edges of the floors it joins
SIDE_CLEAR = 1.5       # m a jump's line keeps off a face beside it (a wall-run catches at ~1.05 m)
SIDE_TAN = 0.47        # a run-up more than ~25 deg off a move's line is a swerve onto it, not a run at it

# carve-gen (docs/GEAR_BEATS.md "carve-gen"): CITY_TURN=carve plans for the carve turn model
# (scripts/player/player.gd, BEZEL_TURN=carve:tight) instead of snap. Off (unset), nothing changes.
# Measured on tests/carve_probe_test.gd (carve:tight, flow held, flick then hold W):
#   90 deg at v: the runner runs on past the turn point off = v^2 / 34 m (1.96 m at 8, 4.17 at
#   12, 6.51 at 15) and is lined up after d_align ~ off along the new line; it brakes to 0.78 v
#   (11.74 at 15). 120 deg: 0.6 v. Over 120 deg the runner plants (1.2-5 m/s).
CARVE = os.environ.get("CITY_TURN", "").startswith("carve")
CARVE_OFF90 = 34.0     # m/s2: a 90's overshoot is v^2 / this (the brake tightens it past carve_lat 26)
CARVE_A = 26.0         # m/s2: carve_lat, the grip an S-bend back onto the line turns with
CARVE_TURN_V = 11.5    # speed out of a quarter turn at full flow (15 -> 11.74 measured)
CARVE_V_SHARP = 0.6    # share of the speed kept through a 120 deg turn
CARVE_PLANT_V = 1.5    # m/s left after a reversal (over 120 deg) plants the runner
if CARVE:
    TURN_V = CARVE_TURN_V
    TURN_ROOM = float(os.environ.get("CARVE_TURN_ROOM", "13.0"))   # a lot a planned line turns on needs room for the run-up after a carve


def carve_runup(v):
    """Straight run a move needs after a turn of 60-120 deg at v under carve: the runner is lined
    up d_align ~ off past the turn, off to the side of the line, and an S-bend at carve grip
    brings it back (approach()'s swerve), then 2 m straight. ~0.09 v^2 + 2 m: 11 m at 10 m/s,
    15 at 12, 22 at 15 (snap: RUNUP 6 m at any speed)."""
    off = v * v / CARVE_OFF90
    r = v * v / CARVE_A
    bend = 2 * math.sqrt(max(r * off - off * off / 4, 0.0))
    return max(RUNUP, (off + bend) * float(os.environ.get("CARVE_RUNUP_K", "0.8")) + 2.0)


def can_turn(A, p, v, din, nout):
    """Landed at p on A moving along din at v: can the runner turn onto nout before running off?
    A quarter turn needs ~0.8 x the turn radius (v^2 / A_LAT) of floor ahead; a half turn that
    as well and 1.2 radii of width across. (City 5's bot ran off a 4.6 m terrace shelf turning
    90 deg at 15 m/s, 2026-11-18.) The route bot never brakes, and neither should a route."""
    dot = din[0] * nout[0] + din[1] * nout[1]
    if dot > 0.5:
        return True
    r = v * v / A_LAT
    ahead = (A.x1 - p[0] if din[0] > 0 else p[0] - A.x0) if din[0] else (A.z1 - p[1] if din[1] > 0 else p[1] - A.z0)
    if ahead < 0.8 * r:
        return False
    if dot < -0.5:
        across = (A.z1 - A.z0) if din[0] else (A.x1 - A.x0)
        return across >= 1.2 * r
    return True


def search(city, graph, start, goal, avoid=None, avoid_k=1.6, p0=None, v0=None, forbid=None, din0=None):
    """Fastest way start -> goal over states (surface, entry point, speed bucket). Running across
    a surface from where you landed to the next takeoff builds speed by the flow model. avoid:
    surface ids that cost avoid_k x to cross (for different routes). (native/search.cpp when
    built: _search_py is the source of truth, GB_NATIVE=check runs both and compares.)"""
    if _NATIVE is not None and _NATIVE_SEARCH:
        got = _native_search(city, graph, start, goal, avoid, avoid_k, p0, v0, forbid, din0)
        if got is not _NO:
            if _NATIVE_CHECK:
                _search_compare(got, _search_py(city, graph, start, goal, avoid, avoid_k, p0, v0, forbid, din0), goal)
            return got
    return _search_py(city, graph, start, goal, avoid, avoid_k, p0, v0, forbid, din0)


def _search_py(city, graph, start, goal, avoid=None, avoid_k=1.6, p0=None, v0=None, forbid=None, din0=None):
    S = city.surf
    fresh = p0 is None and v0 is None          # from the spawn (not a branch from a stop)
    p0 = p0 or (S[start].cx, S[start].cz)
    best, prev = {}, {}
    reached_all = {}
    pq = [(0.0, 0, start, p0, v0 or V_START, None, din0)]     # din0: heading at p0 (None: free)
    seen = 0
    while pq:
        t, _, a, p, v, back, din = heapq.heappop(pq)
        key = (a, round(p[0]), round(p[1]), int(v * 2), din)
        if key in best:
            continue
        best[key] = t
        prev[key] = back
        if goal is None:
            reached_all[a] = min(reached_all.get(a, 1e9), t)
        if a == goal:
            out, k = [], key
            while prev[k] is not None:
                k0, e, vt, fr = prev[k]
                out.append((e, vt, fr))
                k = k0
            return t, out[::-1]
        A = S[a]
        for e in graph.out[a]:
            if forbid and e["to"] in forbid:
                continue
            if din is not None and not can_turn(A, p, v, din, e["n"]):
                continue
            if din is not None and A.band >= 1 and din[0] * e["n"][0] + din[1] * e["n"][1] < 0.5 \
                    and TURN_V < MINS[A.band] + 0.5:
                continue      # a sharp turn on a Rush-only floor drops you out of Rush, and the floor
            if A.band >= 1 and e["band"] != A.band and e["move"] in ("walk", "vault"):
                continue      # off a gear-only floor onto another gear's: only through the air
            if e["move"] == "walk" and back is not None and e["to"] == back[3]:
                continue      # straight back onto the surface just left: no line does that
            ap = approach(S, a, e, p, v, din, spawn=fresh and back is None)
            if ap is None:
                continue      # out of a turn, a move needs a straight run-up in its own direction
            tp, lp, vt, _, k = ap
            d = math.dist(p, tp)
            tt = run_time(v, d) * (avoid_k if avoid and a in avoid else 1.0)
            ok, vl, air = graph.step(e, vt)
            if not ok:
                continue
            q = landing(S, e, lp, vt, k)
            if q is None:
                continue      # carried off the far edge
            seen += 1
            heapq.heappush(pq, (t + tt + air, seen, e["to"], q, vl, (key, e, vt, a), heading(din, e)))
    if goal is None:
        return reached_all
    return None, []



# ---- the native search (perf 2026-11-21) -----------------------------------------------------
# native/search.cpp is search() with approach, points, lanes_at, spawn_run, landing, touchdown,
# Graph.step, can_turn, heading, run_time / run_speed, reach, Rect.clamp and math.dist, op for op.
# A graph's edges go over once (graph.out never changes after Graph.__init__); the surfaces' rects
# and bands and the walls' bands every search (setpieces / design_gear change them). Anything the
# port doesn't follow (a non-float v0, an odd heading, a band past Rush) runs the Python.

_NO = object()
_MOVE_CODE = {"walk": 0, "vault": 1, "climb": 2, "drop": 3, "jump": 4, "dropjump": 5, "wallrun": 6}
_DIN_CODE = {(1, 0): 1, (-1, 0): 2, (0, 1): 3, (0, -1): 4}
_NSTATS = {"search native": 0, "search python": 0}
_NATIVE_SEARCH = os.environ.get("GB_NATIVE_SEARCH", "1") != "0"     # (GB_NATIVE_SEARCH=0: the move graph native, the search not)


def _skip_search(why):
    _NSTATS["search python"] += 1
    _NSTATS[why] = _NSTATS.get(why, 0) + 1
    return _NO


def _din_code(d):
    if d is None:
        return 0
    try:
        if len(d) != 2:
            return -1
        return _DIN_CODE.get((d[0], d[1]), -1)
    except TypeError:
        return -1


def _native_graph_for(graph, S):
    """graph's edges as the native library holds them (made once per graph) -> handle or None."""
    import ctypes
    from array import array
    fp = (id(graph.out), len(graph.out))
    got = getattr(graph, "_nsearch", None)
    if got is not None and got[1] == fp and all(id(v) == i and len(v) == n for v, (i, n) in zip(graph.out.values(), got[2])):
        return got[0]
    keys = list(graph.out)
    if any(type(k) is not int or k < 0 for k in keys):
        return None
    nkeys = max(keys) + 1 if keys else 0
    cnt = array("q", [-1]) * nkeys
    er, lanes, stops = array("d"), array("d"), array("d")
    lists = []
    for a in range(nkeys):
        es = graph.out.get(a)
        if es is None:
            continue
        cnt[a] = len(es)
        for e in es:
            m = _MOVE_CODE.get(e["move"], 7)
            n = e["n"]
            if _DIN_CODE.get((n[0], n[1])) is None:
                return None
            to, band, fband = e["to"], e["band"], e.get("fband", -1)
            if type(to) is not int or type(band) is not int or type(fband) is not int or to < 0:
                return None
            if m == 3 and not -e["dy"] >= 0:
                return None          # (a drop up: math.sqrt would raise)
            w = e["wall"]
            wk, wi = (1, w[1]) if isinstance(w, tuple) else (0, 0)
            lat = e.get("lat")
            ln = e.get("lanes") or ()
            for vc, fr in ln:
                lanes.append(vc)
                lanes.append(len(fr))
                for a_, b_ in fr:
                    lanes.append(a_)
                    lanes.append(b_)
            st = e.get("stops", ())
            for a_, b_ in st:
                stops.append(a_)
                stops.append(b_)
            t, l = e["t"], e["l"]
            er.extend((to, m, n[0], n[1], band, fband, t[0], t[1], l[0], l[1], e["gap"], e["dy"], e["depth"],
                       e.get("span", 0.0), 1.0 if lat is not None else 0.0, lat if lat is not None else 0.0,
                       wk, wi, len(ln), len(st), 0.0))
    for k in keys:
        lists.append((id(graph.out[k]), len(graph.out[k])))
    rv, rn, rs, rl = array("d"), array("q"), array("d"), array("d")
    ks, vs, _ = _speeds()
    for k, v in zip(ks, vs):
        _reach_tab(k, 0.0)                    # (fills _TAB)
        segs, last_d = _TAB[k]
        rv.append(v)
        rn.append(len(segs))
        for sg in segs:
            rs.extend(sg)
        rl.append(last_d)

    def ptr(a):
        return a.buffer_info()[0] if len(a) else None
    h = _NATIVE.ms_graph(nkeys, ptr(cnt), len(er) // 21, ptr(er), len(lanes), ptr(lanes), len(stops), ptr(stops),
                         len(rv), ptr(rv), ptr(rn), ptr(rs), ptr(rl))
    import weakref
    weakref.finalize(graph, _NATIVE.ms_graph_free, h)
    graph._nsearch = (h, fp, lists)
    return h


def _native_search(city, graph, start, goal, avoid, avoid_k, p0, v0, forbid, din0):
    import ctypes
    from array import array
    S = city.surf
    if type(start) is not int or (goal is not None and type(goal) is not int):
        return _skip_search("ids")
    fresh = p0 is None and v0 is None
    if v0 is not None and type(v0) is not float:
        return _skip_search("v0 type")
    dc = _din_code(din0)
    if dc < 0:
        return _skip_search("din0")
    try:
        p0 = p0 or (S[start].cx, S[start].cz)
        p0x, p0z = float(p0[0]), float(p0[1])
    except (IndexError, TypeError):
        return _skip_search("p0")
    h = _native_graph_for(graph, S)
    if h is None:
        return _skip_search("graph")
    ns = len(S)
    sr, sb = array("d"), array("q")
    for x in S:
        b = x.band
        if type(b) is not int:
            return _skip_search("band")
        sr.extend((x.x0, x.z0, x.x1, x.z1))
        sb.append(b)
    walls = getattr(city, "walls", [])
    wb = array("q")
    for W in walls:
        if type(W.band) is not int:
            return _skip_search("band")
        wb.append(W.band)
    av = fb = None
    if avoid:
        av = bytearray(ns)
        for i in avoid:
            if type(i) is int and 0 <= i < ns:
                av[i] = 1
    if forbid:
        fb = bytearray(ns)
        for i in forbid:
            if type(i) is int and 0 <= i < ns:
                fb[i] = 1
    kk = array("d", (V_MAX, V_SPAWN, V_START, CLIMB_V, FALL_G, JUMP_MARGIN, GEAR_MARGIN, A_LAT, SIDE_TAN, RUNUP,
                     TURN_V, 1.0 if CARVE else 0.0, CARVE_OFF90, CARVE_A, CARVE_V_SHARP, CARVE_PLANT_V,
                     float(os.environ.get("CARVE_RUNUP_K", "0.8")) if CARVE else 0.8)
               + tuple(MINS) + tuple(CAPS))

    def ptr(a):
        return a.buffer_info()[0] if len(a) else None

    keep = [None if x is None else (ctypes.c_uint8 * len(x)).from_buffer(x) for x in (av, fb)]
    avp, fbp = (None if x is None else ctypes.addressof(x) for x in keep)
    out = ctypes.c_void_p()
    rc = _NATIVE.ms_search(h, ns, ptr(sr), ptr(sb), len(wb), ptr(wb), start, -1 if goal is None else goal,
                           avp, float(avoid_k), fbp, p0x, p0z, v0 or V_START, 1 if fresh else 0, dc,
                           ptr(kk), ctypes.byref(out))
    if rc != 0:
        return _skip_search("native refused")
    try:
        kind, t, n, dp = ctypes.c_int(), ctypes.c_double(), ctypes.c_int64(), ctypes.c_void_p()
        _NATIVE.ms_result(out, ctypes.byref(kind), ctypes.byref(t), ctypes.byref(n), ctypes.byref(dp))
        D = array("d")
        if n.value:
            D.frombytes(ctypes.string_at(dp.value, n.value * 8))
    finally:
        _NATIVE.ms_free(out)
    D = D.tolist()
    _NSTATS["search native"] += 1
    if kind.value == 0:
        return {int(D[i]): D[i + 1] for i in range(0, len(D), 2)}
    if kind.value == 2:
        return None, []
    path = [(graph.out[int(D[i])][int(D[i + 1])], D[i + 2], int(D[i])) for i in range(0, len(D), 3)]
    return t.value, path


def _search_compare(nat, py, goal):
    """GB_NATIVE=check: the native search's answer must be the Python's: the same edges (the same
    dicts), speeds and times, bit for bit and type for type."""
    if goal is None:
        ok = repr(list(nat.items())) == repr(list(py.items()))
    else:
        ok = repr(nat[0]) == repr(py[0]) and len(nat[1]) == len(py[1]) and all(
            a[0] is b[0] and repr(a[1:]) == repr(b[1:]) for a, b in zip(nat[1], py[1]))
    if not ok:
        raise AssertionError(f"native search differs (goal {goal}):\n nat {nat!r}\n py  {py!r}"[:4000])


def route_time(city, graph, start, path):
    S = city.surf
    p, v, t, a = (S[start].cx, S[start].cz), V_START, 0.0, start
    din = None
    for k, (e, _, _) in enumerate(path):
        tp, lp, vt, _, q, vl, air = follow(S, graph, a, e, p, v, din, spawn=k == 0)
        din = heading(din, e)
        t += run_time(v, math.dist(p, tp)) + air
        a, p, v = e["to"], q, vl
    return t


def routes(city, graph, n=4):
    """The fastest route to the highest reachable roof, then up to n-1 more that avoid the
    surfaces the earlier ones crossed (each kept within 1.4x the best time, sharing under 60% of
    its surfaces with any kept route)."""
    roofs = [s for s in city.surf if s.kind == "roof"]
    lots = city.lots
    start = min(roofs, key=lambda s: lots[s.bld].a)
    # The goal: the roof furthest round the helix (the top of the lap) that a runner reaches.
    goal, found = None, []
    reach_set = search(city, graph, start.id, None)
    # (the roof that takes longest to reach: the far end of the climb, whatever the seam does;
    # once chosen it stays that building's roof through the later passes)
    cand = [s for s in roofs if s.id in reach_set and s is not start and s.area() >= 150]
    pinned = getattr(city, "goal_bld", None)
    tries = [cand]
    if pinned is not None:
        # the goal stays that building's roof through the later passes, unless a pass cut every
        # way to it (a face raised beside a flight): then the furthest roof still reached
        tries = [[s for s in roofs if s.bld == pinned], cand]
    for cs in tries:
        for G in sorted(cs, key=lambda s: -reach_set.get(s.id, 0))[:10]:
            t, path = search(city, graph, start.id, G.id)
            if path:
                goal = G
                found = [(t, path)]
                break
        if goal is not None:
            break
    if goal is None:
        return start, None, []
    city.goal_bld = goal.bld
    if getattr(city, "lines", None):
        # The planned lines, each searched on its own buildings' pieces (and the catwalks): a
        # line that still goes is a route; kept if it's within 1.6x the best and mostly its own.
        S = city.surf
        ALL = {x.id for x in S}
        for path_lots in city.lines:
            mine_l = set(path_lots)
            allowed = {x.id for x in S if (x.bld in mine_l) or x.kind == "bridge"}
            t2, p2 = search(city, graph, start.id, goal.id, forbid=ALL - allowed)
            if not p2:
                continue
            mine = {e["to"] for e, _, _ in p2}
            if t2 <= found[0][0] * 1.6 and all(len(mine & {e["to"] for e, _, _ in f[1]}) / max(1, len(mine)) < 0.8 for f in found):
                found.append((t2, p2))
        found.sort(key=lambda x: x[0])
        return start, goal, found[:n]
    used = {e["to"] for e, _, _ in found[0][1]}
    for _ in range(n * 3):
        if len(found) >= n:
            break
        t2, p2 = search(city, graph, start.id, goal.id, avoid=used)
        if not p2:
            break
        mine = {e["to"] for e, _, _ in p2}
        used |= mine
        tt = route_time(city, graph, start.id, p2)
        if tt <= found[0][0] * 1.4 and all(len(mine & {e["to"] for e, _, _ in f[1]}) / max(1, len(mine)) < 0.6 for f in found):
            found.append((tt, p2))
    return start, goal, found


def replay(city, graph, start, path):
    """Along a found route: (surface, landing point, landing speed, time so far) at each stop."""
    S = city.surf
    p, v, t, a = (S[start].cx, S[start].cz), V_START, 0.0, start
    out = [(a, p, v, 0.0)]
    din = None
    for k, (e, _, _) in enumerate(path):
        tp, lp, vt, _, q, vl, air = follow(S, graph, a, e, p, v, din, spawn=k == 0)
        din = heading(din, e)
        t += run_time(v, math.dist(p, tp)) + air
        a, p, v = e["to"], q, vl
        out.append((a, p, v, t))
    return out


def branches(city, graph, start, path, slack=1.5, max_n=8):
    """Places the route splits and rejoins (owner: "need branching pathways"): for stops i < j
    3-14 moves apart on the fastest route, another way from i to j that never touches the
    surfaces between them and costs at most slack x that stretch. Kept greedily, longest
    first, never overlapping another kept branch's stretch."""
    stops = replay(city, graph, start, path)
    ids = [s[0] for s in stops]
    cand = []
    for i in range(len(stops) - 3):
        for j in range(i + 3, min(len(stops), i + 22)):
            if ids[j] == ids[i]:
                continue
            between = set(ids[i + 1:j])
            seg_t = stops[j][3] - stops[i][3]
            t, alt = search(city, graph, ids[i], ids[j], p0=stops[i][1], v0=stops[i][2], forbid=between)
            if alt and len(alt) >= 2 and t <= seg_t * slack + 1.0:
                cand.append((j - i, i, j, t, seg_t, alt))
    cand.sort(key=lambda c: (-c[0], c[3] - c[4]))
    kept = []
    for c in cand:
        if len(kept) >= max_n:
            break
        if all(c[2] <= k[1] or c[1] >= k[2] for k in kept):
            kept.append(c)
    return sorted(kept, key=lambda c: c[1])


def flight_box(e, margin=SIDE_CLEAR + 0.3):
    """The ground a move's flight passes over, any line across its stretch, out to where a
    full-flow runner comes down, and margin m each side: nothing may rise beside it there (a
    face within ~1 m of the flight catches a wall-run). (x0, z0, x1, z1), or None for a move
    on the ground or a wall-run (its wall is meant to be there)."""
    m = e["move"]
    if m not in ("jump", "dropjump", "drop"):
        return None
    t, l, n = e["t"], e["l"], e["n"]
    ax = 0 if n[0] else 1
    sg = n[0] or n[1]
    if m == "drop":
        over = V_MAX * math.sqrt(2 * -e["dy"] / FALL_G)
    else:
        over = max(0.0, reach(V_MAX, e["dy"]) - e["gap"])
    a0 = t[ax] + sg * (0.5 - 1.1)
    a1 = l[ax] + sg * min(max(e["depth"] - 1.1, 0.0), over)
    c = t[1 - ax]
    w = e.get("span", 0.0) / 2 + margin
    lo_a, hi_a = min(a0, a1), max(a0, a1)
    return (lo_a, c - w, hi_a, c + w) if ax == 0 else (c - w, lo_a, c + w, hi_a)


def in_flight(R, boxes):
    return any(b is not None and R.x0 < b[2] and R.x1 > b[0] and R.z0 < b[3] and R.z1 > b[1] for b in boxes)


def corridor(city, graph, start, found, BR, rng):
    """Only the routes are somewhere to run (owner 2026-11-18: "the only accessible sections
    should be the route"): every building no found route or branch lands on is taken out of
    reach: beside a route (within 16 m) 60% rise 8-20 m over it (they frame the route like
    canyon walls) and the rest sink into the fog, like everything further off. Then the surfaces
    are rebuilt from the lots."""
    S = city.surf
    used = {start.bld}
    walls = set()
    lines = [p for _, p in found] + [alt for _, _, _, _, _, alt in BR]
    for p in lines:
        for e, _, fr in p:
            for sid in (fr, e["to"]):
                if S[sid].bld is not None:
                    used.add(S[sid].bld)
            if isinstance(e.get("wall"), int):
                walls.add(e["wall"])
    used_s = [S[sid] for p in lines for e, _, fr in p for sid in (fr, e["to"])]
    boxes = [flight_box(e) for p in lines for e, _, _ in p]
    for L in city.lots:
        if L.kind != "building" or L.id in used or getattr(L, "module", None) is not None:
            if L.id in walls and L.id not in used:
                pass
            continue
        if L.id in walls:
            continue                  # a building whose face is run: it stays as it is (unreachable top?)
        near = [x for x in used_s if max(x.x0 - L.x1, L.x0 - x.x1, x.z0 - L.z1, L.z0 - x.z1) < 16.0]
        # never raised where it stands in a move's flight (a lot in the street a jump crosses)
        # (beside one either: a face along a flight turns the jump into a wall-run)
        flying = any(L.x0 < max(e["t"][0], e["l"][0]) + 1.5 and L.x1 > min(e["t"][0], e["l"][0]) - 1.5 and
                     L.z0 < max(e["t"][1], e["l"][1]) + 1.5 and L.z1 > min(e["t"][1], e["l"][1]) - 1.5
                     for p in lines for e, _, _ in p) or in_flight(L, boxes)
        if near and not flying and rng.random() < 0.6:
            L.kind = "tower"
            L.h = max(x.h for x in near) + rng.uniform(8.0, 20.0)
        else:
            L.kind = "filler"
            L.h = -20.0
    for L in city.lots:
        if L.id in walls and L.kind == "building" and L.id not in used and getattr(L, "module", None) is None:
            L.kind = "tower"          # its face is a wall to run; its top out of reach
    city.roofs_and_pieces()
    city.gear_bridges()


def facade_ledges(city, rng):
    """Running ledges on the buildings that frame the route (owner 2026-11-18: "too roof
    heavy"): on each face of a corridor tower over an alley 3 m+ wide, a ledge 1.6-3 m deep at
    the lowest height of the route roofs it reaches (two or more within a jump of its ends or
    front), so the route can run the side of the tower across a gap instead of hopping roofs.
    Returns the new surfaces (unused ones are removed after the routes are found again)."""
    added = []
    roofs = [s for s in city.surf if s.kind == "roof"]
    for L in city.lots:
        if L.kind != "tower":
            continue
        for ax, sg in (("x", -1), ("x", 1), ("z", -1), ("z", 1)):
            alley = city._alley(L, ax, sg)
            if alley < 3.0:
                continue
            dep = min(rng.choice([1.6, 2.0, 2.5, 3.0]), alley - 1.0)
            lo, hi = (L.z0, L.z1) if ax == "x" else (L.x0, L.x1)
            probe = Surface("ledge", 0, 0, 0, 0, 0.0)
            if ax == "x":
                x = L.x0 if sg < 0 else L.x1
                probe.x0, probe.x1 = (x - dep, x) if sg < 0 else (x, x + dep)
                probe.z0, probe.z1 = lo, hi
            else:
                z = L.z0 if sg < 0 else L.z1
                probe.z0, probe.z1 = (z - dep, z) if sg < 0 else (z, z + dep)
                probe.x0, probe.x1 = lo, hi
            near = []
            for R in roofs:
                f = facing(probe, R)
                if f is not None and f[0] <= 7.0:
                    near.append(R.h)
            if len(near) < 2 or max(near) - min(near) > 6.0 or L.h - min(near) < 4.0:
                continue
            probe.h = round(min(near) * 2) / 2
            probe.bld, probe.face = L.id, (ax, sg)
            city.add(probe)
            added.append(probe)
    return added


def facadize(city, start, goal, path, rng, share=0.85, protect=()):
    """Turn roof crossings on the route into facade running (owner: "too roof heavy"). Where the
    route crosses a building straight (lands on its roof moving along n and leaves it along n,
    by jumps, drops or a walk, no climb), the building rises 8-14 m out of reach and the
    crossing moves to its side at the old roof height: a running ledge (1.6-3 m) along a side
    face, if the buildings before and after both line up with it; else an open storey right
    through it (a breezeway, 5 m wide). Gaps and heights stay as they were, so the moves do too.
    About `share` of the eligible crossings, facade sections first."""
    S = city.surf
    lots = city.lots
    if not hasattr(city, "swapped"):
        city.swapped = {}
    cand = []
    for k in range(len(path) - 1):
        e_in, _, a = path[k]
        e_out, _, b = path[k + 1]
        B = S[e_in["to"]]
        if B.kind != "roof" or B.id in (start.id, goal.id) or e_in["n"] != e_out["n"]:
            continue
        if e_in["move"] in ("climb", "wallrun") or e_out["move"] in ("climb", "wallrun"):
            continue          # a climb needs the face, a wall-run its wall in line with the flight
        L = lots[B.bld]
        if L.kind != "building" or getattr(L, "facade_done", False) or B.bld in protect:
            continue
        if S[a].h - B.h > PASS_H - 3.2:
            continue          # jumping in from higher, the arc would hit the storey over the opening
        pri = 0 if L.zone in ("facades", "terraces") else 1
        cand.append((pri, rng.random(), S[a], B, S[e_out["to"]], e_in["n"]))
    cand.sort(key=lambda c: (c[0], c[1]))
    n_do = int(len(cand) * share + 0.5)
    did = {"ledge": 0, "passage": 0}
    for _, _, A, B, C, n in cand:
        if did["ledge"] + did["passage"] >= n_do:
            break
        L = lots[B.bld]
        # Never two in a row: the crossing before and after stay roofs (their ledges and open
        # storeys would have to line up with each other).
        if any(getattr(lots[R.bld], "facade_done", False) for R in (A, C) if R.bld is not None):
            continue
        h0 = B.h
        rise = rng.uniform(8.0, 14.0)
        along_x = bool(n[0])
        made = None
        for side in rng.sample([-1, 1], 2):
            ax = "z" if along_x else "x"          # the side faces are parallel to n
            alley = city._alley(L, ax, side)
            dep = min(rng.choice([1.6, 2.0, 2.5, 3.0]), alley - 1.0)
            if dep < 1.6:
                continue
            if along_x:
                z = L.z0 if side < 0 else L.z1
                strip = (L.x0, z - dep, L.x1, z) if side < 0 else (L.x0, z, L.x1, z + dep)
                lat = (strip[1], strip[3])
                ok = all(R.z0 <= lat[0] - 0.1 and R.z1 >= lat[1] + 0.1 or (min(R.z1, lat[1]) - max(R.z0, lat[0]) >= 1.4) for R in (A, C))
            else:
                x = L.x0 if side < 0 else L.x1
                strip = (x - dep, L.z0, x, L.z1) if side < 0 else (x, L.z0, x + dep, L.z1)
                lat = (strip[0], strip[2])
                ok = all(min(R.x1, lat[1]) - max(R.x0, lat[0]) >= 1.4 for R in (A, C))
            if ok:
                made = city.add(Surface("ledge", *strip, h0, bld=L.id, face=(ax, side)))
                did["ledge"] += 1
                break
        if made is None:
            # An arcade if it fits: a 4.5 m walkway set into B's side face, open to the alley on
            # that side, the floors above on columns (a sidewalk along the building: owner's
            # "sidewalks on the sides of buildings"); else a breezeway through the middle where
            # A and C both face B, 5 m wide, 1.5 m in from its sides.
            a0, a1 = (L.z0, L.z1) if along_x else (L.x0, L.x1)
            lo, hi = (max(A.z0, C.z0), min(A.z1, C.z1)) if along_x else (max(A.x0, C.x0), min(A.x1, C.x1))
            band_ = None
            for e0, e1 in rng.sample([(a0, a0 + 4.5), (a1 - 4.5, a1)], 2):
                if min(e1, hi) - max(e0, lo) >= 3.0:
                    band_ = (e0, e1)
                    did["arcade"] = did.get("arcade", 0) + 1
                    break
            if band_ is None:
                lo2, hi2 = max(lo, a0 + 1.5), min(hi, a1 - 1.5)
                if hi2 - lo2 < 5.0:
                    continue
                m = (lo2 + hi2) / 2
                band_ = (m - 2.5, m + 2.5)
                did["passage"] += 1
            if along_x:
                made = city.add(Surface("passage", L.x0, band_[0], L.x1, band_[1], h0, bld=L.id))
            else:
                made = city.add(Surface("passage", band_[0], L.z0, band_[1], L.z1, h0, bld=L.id))
        L.h = round((h0 + rise) * 2) / 2
        L.facade_done = True
        city.swapped[B.id] = made.id
        for x in S:
            if x.bld == L.id and x.kind in ("roof", "terrace"):
                x.h = L.h
    city.log.append(f"facadized {did['ledge']} onto ledges, {did.get('arcade', 0)} into arcades, {did['passage']} through open storeys (of {len(cand)} straight crossings)")
    return did


def facadize_all(city, start, goal, lines, rng, share=0.85):
    """Facade running across every line at once (owner: "too roof heavy", then "need to adjust
    for alternate routes"): a building every line lands on can become an open deck. It rises
    8-14 m and its old roof becomes a storey open on all four sides (6 m clear, corner columns,
    the floors above): you run through the inside of the building with the city around you, like
    a parking deck. It covers the whole roof, so it serves every line, straight or turning.
    Not where a line jumps in from more than PASS_H - 3.2 m up (the arc would hit the floor
    above) or comes in or out by a wall-run; never two in a row on a line. lines: [(first
    surface id, path)]. Returns one {old surface id: new id} per line (the same deck for all)."""
    S = city.surf
    lots = city.lots
    cross = {}
    for li, (first, path) in enumerate(lines):
        for k, (e, _, fr) in enumerate(path):
            nxt = path[k + 1][0] if k + 1 < len(path) else None
            cross.setdefault(e["to"], []).append((li, S[fr], e, nxt))
    elig = []
    for bid, cs in cross.items():
        B = S[bid]
        if B.kind != "roof" or bid in (start.id, goal.id) or B.bld is None or lots[B.bld].kind != "building" \
                or getattr(lots[B.bld], "module", None) is not None:
            continue
        if all(nxt is not None and A.h - B.h <= PASS_H - 3.2 and e["move"] != "wallrun" and nxt["move"] != "wallrun"
               for (li, A, e, nxt) in cs):
            elig.append((0 if lots[B.bld].zone in ("facades", "terraces") else 1, rng.random(), bid))
    elig.sort()
    maps = [dict() for _ in lines]
    done = set()
    n_do = int(len(elig) * share + 0.5)
    for _, _, bid in elig:
        if len(done) >= n_do:
            break
        B = S[bid]
        L = lots[B.bld]
        # never two in a row on a line
        nb = set()
        for (li, A, e, nxt) in cross[bid]:
            nb.add(A.bld)
            if nxt is not None:
                nb.add(S[nxt["to"]].bld)
        if nb & done:
            continue
        # raised 8-14 m, it mustn't stand beside a flight that doesn't land on it or leave it
        if in_flight(L, [flight_box(e) for (first, path) in lines for e, _, fr in path
                         if S[e["to"]].bld != L.id and S[fr].bld != L.id]):
            continue
        deck = city.add(Surface("deck", B.x0, B.z0, B.x1, B.z1, B.h, bld=L.id))
        for (li, A, e, nxt) in cross[bid]:
            maps[li][bid] = deck.id
        L.h = round((B.h + rng.uniform(8.0, 14.0)) * 2) / 2
        L.deck = deck
        L.facade_done = True
        done.add(L.id)
        B.h = L.h                 # only the roof rises: its terrace shelves stay as they were
    city.log.append(f"facades: {len(done)} buildings opened into decks (of {len(elig)} eligible)")
    return maps


def design_gear(city, start, rng, lines=None):
    """Gear designed into the routes (owner: "the shifting feels like an afterthought"):
      - at each branch, the faster of the two lines is made the Rush line: its catwalks, ledges and
        small roofs (under 250 m2) where the runner lands at 14.7 m/s or more become Rush-only;
        the slower line stays open in any gear (a safe line and a faster shifting line);
      - on the main line, a shift beat every ~8 s: a piece it lands on at 14.7+ m/s becomes
        Rush-only, or at 10.7-14 m/s Drift-only (landing on it from over 14 is a hand-off: the
        shift down costs the speed over Drift's top), and some wall-run walls take the gear the
        runner carries into them;
      - each change is kept only if the routes still go (re-searched)."""
    g = Graph(city)
    if lines is None:
        start, goal, found = routes(city, g)
        if not found:
            return g, start, goal, found, []
        BR = branches(city, g, start.id, found[0][1])
    else:
        start, goal, found, BR = lines
    S = city.surf
    # Whole buildings may be gear-only (up to 800 m2 of roof): a block that's only there in Rush
    # reads at a glance, and the route keeps you in that gear across it.
    convertible = lambda s: (s.kind in ("bridge", "ledge", "terrace", "passage") or (s.kind in ("roof", "deck") and s.area() < 800)) \
        and getattr(s, "module", None) is None
    plans = []
    stops = replay(city, g, start.id, found[0][1])
    # Branch lines: the faster line of each branch becomes a Rush line.
    for _, i, j, bt, st, alt in BR:
        main_ids = [stops[k][0] for k in range(i + 1, j)]
        if bt < st:
            ids = [e["to"] for e, _, _ in alt[:-1]]
            vs = replay(city, g, stops[i][0], alt)
        else:
            ids = main_ids
            vs = stops[i + 1:j + 1]
        for sid, (_, _, v, _) in zip(ids, vs[1:] if bt < st else vs):
            if convertible(S[sid]) and v >= MINS[2] + GEAR_MARGIN and sid not in (start.id, goal.id):
                plans.append((sid, 2))
    # Whole alternative routes: where the fastest route leaves an alternative, its own pieces
    # become the Rush line (the alternatives are the safe lines, open in any gear).
    alt_ids = set()
    for _, p in found[1:]:
        alt_ids |= {e["to"] for e, _, _ in p}
    if alt_ids:
        for sid, _, v, _ in stops[1:-1]:
            if sid not in alt_ids and convertible(S[sid]) and v >= MINS[2] + GEAR_MARGIN and rng.random() < 0.7:
                plans.append((sid, 2))
    # Main-line beats, never on a piece the other lines use too (they're the safe lines: open
    # in any gear).
    shared = set(alt_ids)
    for _, i, j, bt, st, alt in BR:
        shared |= {e["to"] for e, _, _ in alt}
        shared |= {stops[k][0] for k in (i, j)}
    # The alternatives' own beats: Drift, where they run at 10.7-14 m/s (each line has its gear).
    for _, ap in found[1:]:
        for sid, _, v, _ in replay(city, g, start.id, ap)[1:-1]:
            if sid not in {x[0] for x in stops} and convertible(S[sid]) and MINS[1] + GEAR_MARGIN <= v:
                plans.append((sid, 1))
    last_t = -99.0
    for sid, p, v, t in stops[1:-1]:
        if t - last_t < 2.0 or sid in (start.id, goal.id) or not convertible(S[sid]):
            continue
        if v >= MINS[2] + GEAR_MARGIN and rng.random() < 0.75:
            plans.append((sid, 2))
        elif v >= MINS[1] + GEAR_MARGIN:
            plans.append((sid, 1))
        else:
            continue
        last_t = t
    walls = getattr(city, "walls", [])
    for e, vt, fr in found[0][1]:
        w = e.get("wall")
        if isinstance(w, tuple) and rng.random() < 0.9:
            band = 2 if vt >= MINS[2] + GEAR_MARGIN else 1 if vt >= MINS[1] + GEAR_MARGIN else -1
            if band >= 1:
                plans.append((("wall", w[1]), band))
    # The lines are frozen here: the main route, the alternatives and the branches are the
    # design. Each change is kept only if every one of them still goes, by its own pieces, and
    # the main route is still the fastest way exactly as it was (a gear piece it would route
    # around is on nobody's line).
    ALL = {x.id for x in S}
    main = found[0][1]
    main_ids = [e["to"] for e, _, _ in main]
    alts = [p for _, p in found[1:]]
    own = lambda path, first: {first} | {e["to"] for e, _, _ in path}

    t_main0 = found[0][0]
    # (module-first: the main line is the module's slow way, so a free route may already beat it;
    # a gear piece mustn't open anything faster than that)
    t_free0 = search(city, Graph(city), start.id, goal.id)[0] if getattr(city, "modules", None) else None

    def lines_go(g2):
        # The main line still goes by its own pieces, at most 5% slower, and no way round it is
        # more than 3% faster (a gear piece it could just skip is on nobody's line).
        tm, pm = search(city, g2, start.id, goal.id, forbid=ALL - own(main, start.id))
        if not pm or tm > t_main0 * 1.05:
            return False
        t2, p2 = search(city, g2, start.id, goal.id)
        if not p2 or t2 < (min(tm, t_free0) if t_free0 is not None else tm) * 0.97:
            return False
        for ap in alts:
            if not search(city, g2, start.id, goal.id, forbid=ALL - own(ap, start.id))[1]:
                return False
        for _, i, j, bt, st, alt in BR:
            si = stops[i]
            if not search(city, g2, si[0], stops[j][0], p0=si[1], v0=si[2], forbid=ALL - own(alt, si[0]))[1]:
                return False
        return True

    kept = 0
    for target, band in plans:
        obj = walls[target[1]] if isinstance(target, tuple) else S[target]
        if obj.band >= 1:
            continue
        obj.band = band
        if lines_go(Graph(city)):
            kept += 1
        else:
            obj.band = -1
    # The frozen lines again, with the gear on their edges (for drawing and the bot).
    g = Graph(city)
    main_t, main_p = search(city, g, start.id, goal.id, forbid=ALL - own(main, start.id))
    found2 = [(main_t, main_p)]
    for ap in alts:
        ta, pa = search(city, g, start.id, goal.id, forbid=ALL - own(ap, start.id))
        if pa:
            found2.append((ta, pa))
    stops = replay(city, g, start.id, main_p)
    BR2 = []
    for k, i, j, bt, st, alt in BR:
        if j >= len(stops):
            continue          # (the main line came out shorter: that branch's stops are gone)
        si = stops[i]
        tb, pb = search(city, g, si[0], stops[j][0], p0=si[1], v0=si[2], forbid=ALL - own(alt, si[0]))
        if pb:
            BR2.append((k, i, j, tb, stops[j][3] - si[3], pb))
    n_gear = sum(1 for x in S if x.band >= 1) + sum(1 for w in walls if w.band >= 1)
    city.log.append(f"gear: {kept} of {len(plans)} planned gear pieces kept ({n_gear} gear-only pieces)")
    return g, start, goal, found2, BR2


def _step_limits(c, P, L, via=True):
    """(most L can stand over P, most under it) for a move P -> L, as a line plans it."""
    g = (facing(P, L, 3.0) or (99.0,))[0]
    if g < 0.6:
        up = CLIMB_MAX - 0.2
    elif g <= 9.0:
        up = max_rise(g, V_PLAN)
        if up is None:
            up = max_rise(g, V_SPEEDGAP) or -3.0
    else:
        return 0.3, 1.5
    if via and g <= 9.0:
        up += {"rooftops": 0.0, "terraces": TERRACE_UP, "facades": c._face_capacity(L, P)}.get(L.zone, 0.0)
    return up, DROP_MAX - 2.0


def _bypass_heights(c, bp):
    """Heights for a bypass's inner lots, joining the two hubs' fixed heights: each step within
    its move's limits forward, and every lot still able to reach the rejoin hub by the steps
    left (a backward pass), near a line from one hub height to the other. None if it can't."""
    n = len(bp)
    L = [c.lots[i] for i in bp]
    lim = [None] + [_step_limits(c, L[k - 1], L[k]) for k in range(1, n)]
    hi_b, lo_b = [0.0] * n, [0.0] * n          # h_k must be in [lo_b, hi_b] to still reach hB
    hi_b[-1] = lo_b[-1] = L[-1].h
    for k in range(n - 2, -1, -1):
        up, down = lim[k + 1]
        lo_b[k] = lo_b[k + 1] - up               # can climb up to `up` into k+1
        hi_b[k] = hi_b[k + 1] + down             # can drop up to `down` into k+1
    if not lo_b[0] - 0.01 <= L[0].h <= hi_b[0] + 0.01:
        return None
    hs = [L[0].h]
    for k in range(1, n - 1):
        up, down = lim[k]
        lo = max(hs[-1] - down, lo_b[k])
        hi = min(hs[-1] + up, hi_b[k])
        if lo > hi + 0.01:
            return None
        t = L[0].h + (L[-1].h - L[0].h) * k / (n - 1) + c.rng.gauss(0, 1.5)
        hs.append(round(min(max(t, lo), hi) * 2) / 2)
        if hs[-1] < lo - 0.01 or hs[-1] > hi + 0.01:
            hs[-1] = round(((lo + hi) / 2) * 2) / 2
    up, down = lim[-1]
    if not (hs[-1] - down - 0.01 <= L[-1].h <= hs[-1] + up + 0.01):
        return None
    return hs + [L[-1].h]


def add_bypasses(c, start, goal, found, n=2):
    """One or two more routes (owner 2026-11-18: "1 or 2 more definite routes per seed"): the
    city's lots are a tree from the start (each grown from one neighbour), so there's no second
    way through until one is built. A bypass leaves the main route at a hub ~15-40% along and
    rejoins it at one ~60-85% along, over lots the main route doesn't use; those lots get new
    heights from the lot before them and are grown with the real move search (each must be
    reached on the line's own pieces, or it's re-set or the line re-planned round it). Returns
    the lot lines (main first)."""
    S = c.surf
    main_lots = []
    for sid in [start.id] + [e["to"] for e, _, _ in found[0][1]]:
        b = S[sid].bld
        if b is not None and (not main_lots or main_lots[-1] != b) and b not in main_lots:
            main_lots.append(b)
    for L in c.lots:
        L.cand = L.kind == "building"
        if getattr(L, "module", None) is not None and L.mrole not in ("A", "B"):
            L.cand = False        # a module's inner lots are its slow way, no bypass's
    c.nb = c._lot_graph(forward=False)       # a grown city's routes needn't go round the lap
    c.start_lot, c.goal_lot = start.bld, goal.bld
    c.dbg = []
    c.lines = [main_lots]
    locked = set(main_lots) | {L.id for L in c.lots if getattr(L, "module", None) is not None}
    st = [0, 0, 0]
    m = len(main_lots)
    # Candidate (leave, rejoin) pairs: leave 10-45% along, rejoin 4+ lots later, nearest a
    # span of ~45% first; each is kept only if the bypass's heights can join the two hubs.
    pairs = []
    for fa in (0.15, 0.3, 0.1, 0.4, 0.22, 0.5, 0.05, 0.35, 0.6):
        iA = int(fa * m)
        for iB in sorted(range(iA + 4, m - 1), key=lambda j: abs(j - (iA + 0.45 * m))):
            pairs.append((iA, iB))
    tried = 0
    for iA, iB in pairs:
        if len(c.lines) > n or tried >= 80:
            break
        if any(iA <= x[0] <= iB or x[0] <= iA <= x[1] for x in getattr(c, "_byp_spans", [])):
            continue          # a second bypass takes a different stretch
        hA, hB = main_lots[iA], main_lots[iB]
        fA = facing(c.lots[main_lots[iA - 1]], c.lots[hA], 3.0) if iA >= 1 else None
        hd = fA[3] if fA else None
        banned = (set(main_lots) - {hB}) | {i for p in c.lines[1:] for i in p}
        bp = c._line_path(c.nb, hA, hd, hB, {}, None, banned)
        tried += 1
        if not bp or len(bp) < 4 or len(bp) - 1 > (iB - iA) * 1.6 + 2:
            continue          # a detour much longer than the stretch it replaces is no choice
        hs = _bypass_heights(c, bp)
        if hs is None:
            continue
        fa, fb = iA / m, iB / m
        snap = ({L.id: (L.h, getattr(L, "plain", False), getattr(L, "via", None), L.kind) for L in c.lots},
                list(c.catwalks), list(c.wallruns), len(c.lots), dict(getattr(c, "annexes", {})))
        for j in range(1, len(bp) - 1):
            L = c.lots[bp[j]]
            L.h, L.plain, L.kind = hs[j], False, "building"
            L.via = (c.lots[bp[j - 1]], (facing(c.lots[bp[j - 1]], L, 3.0) or (99.0,))[0])
            g = L.via[1]
            if 9.0 < g < 90:
                if g <= WALL_GAP[1] - 1.0 and c.rng.random() < 0.6:
                    c.wallruns.append((bp[j - 1], bp[j]))
                else:
                    c.catwalks.append((bp[j - 1], bp[j]))
        gB = (facing(c.lots[bp[-2]], c.lots[bp[-1]], 3.0) or (99.0,))[0]
        if 9.0 < gB < 90:
            c.catwalks.append((bp[-2], bp[-1]))
        full = main_lots[:iA] + bp + main_lots[iB + 1:]
        grown = c._grow(full, 2, locked, c.lines, c.goal_lot, st)
        good = grown is not None and grown[-1] in c._line_reach(grown)
        if good:
            # the main line must still go on its own lots, and no new way may beat it by 15%+
            gg = Graph(c)
            ALL = {x.id for x in c.surf}
            mine = lambda lots_: {x.id for x in c.surf if x.bld in set(lots_) or x.kind == "bridge"}
            st_r, go_r = c.lots[c.start_lot].roof, c.lots[c.goal_lot].roof
            tm, pm = search(c, gg, st_r.id, go_r.id, forbid=ALL - mine(main_lots))
            ta, pa = search(c, gg, st_r.id, go_r.id)
            tb, pb = search(c, gg, st_r.id, go_r.id, forbid=ALL - mine(grown))
            good = bool(pm) and bool(pa) and bool(pb) and ta >= found[0][0] * 0.85 and tb <= tm * 1.35
            if not good:
                c.dbg.append(f"bypass {fa}-{fb} rejected: main {tm} best {ta}")
        if good:
            c.lines.append(grown)
            locked |= set(grown)
            c._byp_spans = getattr(c, "_byp_spans", []) + [(iA, iB)]
        else:
            vals, cw, wr, nl, ax = snap
            del c.lots[nl:]
            for L in c.lots:
                L.h, L.plain, L.via, L.kind = vals[L.id]
            c.catwalks[:], c.wallruns[:] = cw, wr
            c.annexes = ax
    c.roofs_and_pieces()
    c.gear_bridges()
    c.log.append(f"bypasses: {len(c.lines) - 1} grown ({st[1]} lots re-set in {st[0]} tries, {st[2]} re-plans)")
    return c.lines


def make(seed, plan="helix", bypass=True, pieces=False):
    """The whole pipeline: city, routes, branches, route-only access, gear by design; with
    pieces=True, Gear Beats set pieces stamped on last (tools/procgen/setpieces.py)."""
    c = City(seed, plan=plan)
    if pieces:
        c.slots_on = True         # Gear Beats: the generator makes room for pieces (setpieces.py)
        if str(pathlib.Path(__file__).parent) not in sys.path:
            sys.path.insert(0, str(pathlib.Path(__file__).parent))   # (python3 -I drops the script's dir)
        if os.environ.get("GB_MODULES", "1") != "0":
            # module-first (modules.py): pieces' sites laid out with the lots, a proxy crossing
            # pulling the lines through each until the facades are done
            c.modules_on, c.proxy_on = True, True
            import modules
            names = os.environ.get("GB_MODULE_SPECS", "strips").split(",")
            c = modules.built(seed, plan, names, c.log)
    if not getattr(c, "modules_on", False):
        c.build()
    g = Graph(c)
    start, goal, found = routes(c, g)
    if not found:
        return c, g, start, goal, found, []
    strip_city = any(getattr(m.spec, "strip", None) is not None for m in getattr(c, "modules", None) or [])
    if bypass and plan == "helix" and not strip_city:
        # (not round fixture strips: a grown bypass is a way round a strip, and 80% of the build)
        add_bypasses(c, start, goal, found)
        g = Graph(c)
        start, goal, found = routes(c, g)
        if not found:
            return c, g, start, goal, found, []
    BR = branches(c, g, start.id, found[0][1])
    corridor(c, g, start, found, BR, random.Random(f"city:{seed}:corridor"))
    # Straight roof crossings on the lines become facade running (ledges, arcades, open
    # storeys); the lines are carried through (each converted roof swapped for its new piece).
    frng = random.Random(f"city:{seed}:facades")
    g = Graph(c)
    start, goal, found = routes(c, g)
    if not found:
        return c, g, start, goal, found, []
    BR = branches(c, g, start.id, found[0][1])
    # Planned across every line and branch at once; then each line is carried through with its
    # own converted pieces swapped in.
    L_all = [(start.id, p) for _, p in found] + [(found[0][1][i - 1][0]["to"] if i > 0 else start.id, alt) for _, i, j, bt, st, alt in BR]
    maps = facadize_all(c, start, goal, L_all, frng)
    mod_ok = set()
    if getattr(c, "modules", None):
        import modules
        mod_ok = modules.drop_proxies(c)       # the proxies go: each line takes the module's slow way
    g = Graph(c)
    S = c.surf
    ALL = {x.id for x in S}
    own = lambda path, first, mp: {mp.get(first, first)} | {mp.get(e["to"], e["to"]) for e, _, _ in path} | mod_ok
    found2 = []
    for li, (_, p) in enumerate(found):
        t2, p2 = search(c, g, start.id, goal.id, forbid=ALL - own(p, start.id, maps[li]))
        if p2:
            found2.append((t2, p2, li))
    found2.sort(key=lambda x: x[0])
    if mod_ok:
        # module-first: the main line is the one through the most modules (their slow way is the
        # safe line; the pieces make it the fast one), then the fastest
        def n_mod(p2):
            bl = {S[e["to"]].bld for e, _, _ in p2}
            return sum(1 for m in c.modules if m.lots[m.spec.entry].id in bl and m.lots[m.spec.exit].id in bl)
        found2.sort(key=lambda x: (-n_mod(x[1]), x[0]))
    if not found2:
        return c, g, start, goal, [], []
    main_li = found2[0][2]
    found2 = [(t2, p2) for t2, p2, _ in found2]
    stops = replay(c, g, start.id, found2[0][1])
    ids = [x[0] for x in stops]
    BR2 = []
    for bi, (k, i, j, bt, st, alt) in enumerate(BR):
        mp = maps[len(found) + bi]
        mm = maps[0]
        a_old = found[0][1][i - 1][0]["to"] if i > 0 else start.id
        b_old = found[0][1][j - 1][0]["to"]
        a0, b0 = mm.get(a_old, a_old), mm.get(b_old, b_old)
        if a0 in ids and b0 in ids:
            i2, j2 = ids.index(a0), ids.index(b0)
            si = stops[i2]
            tb, pb = search(c, g, a0, b0, p0=si[1], v0=si[2], forbid=(ALL - own(alt, a_old, mp)) - {a0})
            if pb and j2 > i2:
                BR2.append((k, i2, j2, tb, stops[j2][3] - si[3], pb))
    found, BR = found2, BR2
    g, start, goal, found, BR = design_gear(c, start, random.Random(f"city:{seed}:gear"), lines=(start, goal, found, BR))
    if pieces and found and any(getattr(m.spec, "strip", None) is not None for m in getattr(c, "modules", [])):
        c.pieces = []           # (fixture strips carry their own pieces: city_build emits them)
    elif pieces and found:
        if str(pathlib.Path(__file__).parent) not in sys.path:
            sys.path.insert(0, str(pathlib.Path(__file__).parent))   # (python3 -I drops the script's dir)
        import setpieces
        g, found, BR = setpieces.stamp_pieces(c, g, start, goal, found, BR, random.Random(f"city:{seed}:pieces"))
    return c, g, start, goal, found, BR


# ---- drawing ----------------------------------------------------------------------------------

def draw(city, graph, start, goal, found, path_png, BR=()):
    from PIL import Image, ImageDraw, ImageFont
    F = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 14)
    FM = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 16)
    FB = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 20)
    S = 900 / city.box
    img = Image.new("RGB", (1560, 990), (14, 15, 17))
    d = ImageDraw.Draw(img)
    def P(x, z):
        return (40 + x * S, 70 + z * S)
    ZC = {"rooftops": (70, 60, 40), "facades": (40, 55, 80), "terraces": (40, 70, 55)}
    hmax = max(L.h for L in city.lots if L.kind == "building") or 1
    for L in city.lots:
        if L.kind == "filler":
            d.rectangle([P(L.x0, L.z0), P(L.x1, L.z1)], fill=(24, 24, 27))
            continue
        g = 0.35 + 0.65 * min(1.0, max(0.0, L.h) / hmax)
        zc = ZC[L.zone]
        col = tuple(int(c * 0.5 + 200 * g * 0.5) for c in zc) if L.kind == "building" else (80, 66, 100)
        d.rectangle([P(L.x0, L.z0), P(L.x1, L.z1)], fill=col, outline=(14, 15, 17))
    KC = {"terrace": (150, 210, 160), "ledge": (255, 170, 90), "passage": (240, 120, 200), "bridge": (126, 232, 220), "deck": (240, 120, 200)}
    BC = {1: (126, 232, 220), 2: (160, 110, 255)}
    for s in city.surf:
        if s.kind in ("roof", "tower", "gone"):
            q = P(s.cx, s.cz)
            d.text((q[0] - 8, q[1] - 7), f"{s.h:.0f}", fill=(10, 10, 12), font=F)
            continue
        col = BC[s.band] if s.band >= 1 else KC[s.kind]
        d.rectangle([P(s.x0, s.z0), P(s.x1, s.z1)], outline=col, width=3 if s.kind == "deck" else 2, fill=None if s.kind in ("terrace", "passage", "deck") else col)
        if s.kind in ("terrace", "passage", "deck"):
            q = P(s.cx, s.cz)
            d.text((q[0] - 8, q[1] - 7), f"{s.h:.0f}", fill=col, font=F)
    for W in getattr(city, "walls", []):
        col = BC[W.band] if W.band >= 1 else (90, 160, 255)
        d.rectangle([P(W.x0, W.z0), P(W.x1, W.z1)], fill=col, outline=col)
    RC = [(255, 230, 60), (255, 90, 90), (120, 240, 120), (90, 170, 255)]
    MV = {"climb": "^", "drop": "v", "dropjump": "v", "jump": "o", "wallrun": "W", "vault": "+", "walk": ""}
    SU = city.surf
    for k, (t, path) in enumerate(found):
        col = RC[k % len(RC)]
        off = (k - (len(found) - 1) / 2) * 2.5
        p = (SU[start.id].cx, SU[start.id].cz)
        for e, vt, a in path:
            tp, lp = points(SU, a, e, p)
            d.line([P(p[0] + off, p[1] + off), P(tp[0] + off, tp[1] + off)], fill=col, width=3)
            d.line([P(tp[0] + off, tp[1] + off), P(lp[0] + off, lp[1] + off)], fill=col, width=1)
            q = P(tp[0] + off, tp[1] + off)
            lab = MV[e["move"]] + ("B" if SU[e["to"]].kind == "bridge" else "") + ("G" if e["band"] >= 1 else "")
            if lab:
                d.text((q[0] + 3, q[1] - 17), lab, fill=col, font=FB)
            p = lp
    for bi, (_, i, j, bt, st, alt) in enumerate(BR):
        col = (255, 120, 220)
        stops = replay(city, graph, start.id, found[0][1])
        p = stops[i][1]
        for e, vt, a in alt:
            tp, lp = points(SU, a, e, p)
            d.line([P(*p), P(*tp)], fill=col, width=3)
            d.line([P(*tp), P(*lp)], fill=col, width=1)
            lab = MV[e["move"]] + ("G" if e["band"] >= 1 else "")
            if lab:
                q = P(*tp)
                d.text((q[0] + 3, q[1] - 17), lab, fill=col, font=FB)
            p = lp
        q = P(*stops[i][1])
        d.ellipse([q[0] - 6, q[1] - 6, q[0] + 6, q[1] + 6], outline=col, width=2)
    for s, lab, col in ((start, "START", (120, 230, 120)), (goal, "GOAL", (255, 210, 31))):
        if s is None:
            continue
        q = P(s.cx, s.cz)
        d.ellipse([q[0] - 10, q[1] - 10, q[0] + 10, q[1] + 10], outline=col, width=3)
        d.text((q[0] + 12, q[1] - 10), lab, fill=col, font=FB)
    d.text((40, 15), f"city {city.seed}: sections (tint), roofs by height; ledges orange, terraces green, open storeys pink, wall-run walls blue, gear pieces teal/violet", fill=(230, 228, 222), font=FM)
    d.text((40, 38), "routes: ^ climb  v drop  o jump  W wall-run  + vault  B bridge  G gear-only landing", fill=(170, 172, 178), font=FM)
    y = 80
    for z, c in ZC.items():
        d.rectangle([980, y + 3, 1000, y + 15], fill=tuple(int(x * 0.5 + 100) for x in c))
        d.text((1010, y), z, fill=(230, 228, 222), font=FM)
        y += 22
    y += 10
    for k, (t, path) in enumerate(found):
        mv = {}
        on = {}
        for e, _, _ in path:
            mv[e["move"]] = mv.get(e["move"], 0) + 1
            kd = SU[e["to"]].kind
            on[kd] = on.get(kd, 0) + 1
        d.rectangle([980, y + 4, 1000, y + 16], fill=RC[k % len(RC)])
        d.text((1010, y), f"route {k + 1}: {t:.1f} s, {len(path)} moves", fill=(230, 228, 222), font=FB)
        y += 26
        d.text((1010, y), ", ".join(f"{m} {n}" for m, n in sorted(mv.items(), key=lambda x: -x[1]) if m != "walk"), fill=(170, 172, 178), font=FM)
        y += 20
        d.text((1010, y), "onto: " + ", ".join(f"{m} {n}" for m, n in sorted(on.items(), key=lambda x: -x[1])), fill=(150, 152, 158), font=FM)
        y += 20
        seq = " ".join(MV[e["move"]] or "-" for e, _, _ in path)
        for i in range(0, len(seq), 64):
            d.text((1010, y), seq[i:i + 64], fill=(130, 132, 138), font=F)
            y += 18
        y += 12
    if BR:
        d.rectangle([980, y + 4, 1000, y + 16], fill=(255, 120, 220))
        d.text((1010, y), f"{len(BR)} branches off route 1 (pink)", fill=(230, 228, 222), font=FB)
        y += 26
        for _, i, j, bt, st, alt in BR:
            d.text((1010, y), f"stops {i}->{j}: {bt:.1f} s vs {st:.1f} s; " + " ".join(MV[e["move"]] or "-" for e, _, _ in alt), fill=(170, 172, 178), font=FM)
            y += 20
    img.save(path_png)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plan = "braid" if "--braid" in sys.argv else "helix"
    for s in [int(a) for a in sys.argv[1:] if not a.startswith("--")] or [1]:
        c, g, start, goal, found, BR = make(s, plan, bypass="--no-bypass" not in sys.argv, pieces="--pieces" in sys.argv)
        print(f"city {s}: {'; '.join(c.log)}; {g.log}; routes {[round(t, 1) for t, _ in found]}")
        print(f"  branches {len(BR)}: " + "; ".join(f"{i}->{j} {bt:.1f}/{st:.1f}s" for _, i, j, bt, st, _ in BR))
        draw(c, g, start, goal, found, OUT / f"city_{s}.png", BR)
        data = {"seed": s, "box": c.box, "sections": c.arcs,
                "lots": [{"id": L.id, "x0": L.x0, "z0": L.z0, "x1": L.x1, "z1": L.z1, "h": L.h, "kind": L.kind, "zone": L.zone} for L in c.lots],
                "surfaces": [{"id": x.id, "kind": x.kind, "x0": x.x0, "z0": x.z0, "x1": x.x1, "z1": x.z1, "h": x.h, "bld": x.bld,
                              "band": x.band, "face": x.face} for x in c.surf],
                "start": start.id, "goal": goal.id if goal else None, "branches": len(BR),
                "plan": c.plan, "log": c.log,
                "routes": [{"time": round(t, 2), "moves": [{"from": a, "to": e["to"], "move": e["move"], "gap": round(e["gap"], 2),
                                                             "dy": round(e["dy"], 2), "band": e["band"], "wall": e["wall"], "v": round(vt, 2)}
                                                            for e, vt, a in path]} for t, path in found]}
        if getattr(c, "pieces", None):
            import setpieces  # noqa: E402 (on sys.path once make() stamped)
            data["pieces"] = [setpieces.plan_json(p) for p in c.pieces]
            data["t_fast"] = round(c.t_fast, 2)
        if hasattr(c, "piece_funnel"):
            data["piece_funnel"] = c.piece_funnel
        (OUT / f"city_{s}.json").write_text(json.dumps(data))


if __name__ == "__main__":
    main()
