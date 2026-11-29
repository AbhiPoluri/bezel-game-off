"""M3 v1 (docs/PROCGEN_ARCHITECTURE.md section 5): an M2 district's routes made into a greybox you
can play, with the bot's waypoints and technique for every route.

    python3 -I tools/procgen/greybox.py 7 [11 ...]
        reads  qa/out/procgen/m2/seed_<n>.json
        writes data/maps/gen_<n>.json and tests/gen_<n>_routes.json
    then  SCORE_MAP=gen_<n> bash tests/run.sh score   (the bot on every route, the edge scan, the card)

v1 builds only what the route bot already drives (tests/lib/route_bot.gd: jump, gear):
  - every edge is one smooth surface (a loft) along its line, its width by tier, joined flush to
    round hub pads; thick down into the dark unless another route passes under it, where it
    keeps 3.5 m of head room;
  - gap jumps cut into the runs, each sized from the measured running jump at the tier's speed
    (data/procgen/envelope.json) times a tier margin: forgiving on the safe line, longer on the
    speed line;
  - gear bridges (edges tagged gear_bridge): a stretch solid only in Drift, with the shift flagged
    to the bot a few waypoints early.
Wall-runs, climbs and shift-up gates come next (v2). Night, blocks only: no carving, no lettering.
"""
import json
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/procgen"))
from map_kit import Map  # noqa: E402
import district as D  # noqa: E402
import arch  # noqa: E402

M2 = ROOT / "qa/out/procgen/m2"
WIDTH = {"shared": 4.5, "safe": 3.8, "speed": 3.0, "bside": 3.4}
GRADE = 0.25        # no run steeper than 1 in 4
FLARE = (0.0, 15.0) # runs are 3 m wider at a pad, back to their width 15 m out (where they bend)
SPEED = {"shared": 10.0, "safe": 10.0, "speed": 11.0, "bside": 10.0}     # the bot's speed on each, for gap sizing
GAP_MARGIN = {"safe": 0.55, "speed": 0.8, "bside": 0.7, "shared": 0.5}  # of the running jump's reach (harder, owner)
GAPS = {"safe": (2, 3), "speed": (3, 5), "bside": (2, 4), "shared": (1, 3)}  # how many per edge
BEATS = {"safe": (3, 5), "speed": (4, 6), "bside": (3, 5), "shared": (2, 3)}  # shift beats per edge
# lane, braid, collapse, handoff: how each tier mixes them
# lane, braid, collapse, handoff, wallrun
BEAT_MIX = {"safe": [0.3, 0.15, 0.15, 0.1, 0.3], "speed": [0.15, 0.2, 0.1, 0.15, 0.4], "bside": [0.2, 0.15, 0.2, 0.15, 0.3],
            "shared": [0.4, 0.2, 0.1, 0.1, 0.2]}
V_GAP = 13.5          # gaps are sized for at most this speed (runners arrive at 10-15 m/s)
V_SETTLE = 15.0       # what a runner settles to on the level (full flow is 15.1; the bot's flow often isn't)
V_FLAT = 11.0         # the speed a runner settles to on the level (the bot's, measured on these runs)
HANDOFF_MARGIN = 0.7  # a hand-off's gap, of the running jump's reach at 14 m/s
# Terraces (owner 2026-11-17: "separate surfaces instead of one road; height changed by moves, not
# ramps"). Each run is roofs that stay near level, joined by moves: a run-off drop onto a lower roof
# across a short gap, or a climb up the next roof's face. Measured on tools/procgen/moves_fixture.py:
# a 6 m run-off at 15 m/s lands 9.4 m out, 8 m lands 10 m out, both keeping speed; a 3.5 m climb
# stops you at the face and you leave its top at ~9 m/s (so a climb ends a chain).
ROOF_SLOPE = {"speed": 0.12, "shared": 0.05, "safe": 0.04, "bside": 0.04}  # most a roof slopes
LINK_RATE = {"speed": 0.035, "shared": 0.03, "safe": 0.06, "bside": 0.07}   # chance per m of a move on the level
CLIMB = (2.8, 4.2)      # a climb's height (envelope: 3.1-3.7 m of feet height, plus the pop)
DROP = (4.0, 10.0)      # a drop's height
DROP_GAP = 3            # the gap you run off across (m)
DROP_LAND = 14          # straight, link-free roof after the gap (lands ~10 m out at 15 m/s)
CLIMB_V = 9.0           # speed off the top of a climb
CHAIN = 0.55            # chance the next beat follows 3-8 m after the last (moves strung together)
RISE_GAP = (0.8, 1.4)   # the speed line's way up: a jump gap onto a roof this much higher
DROP_GEAR = 0.6         # chance a drop lands on a roof only there in the gear you're carrying
STAIR_RAMP = 0.4        # chance a climb is followed by a steeper roof (0.18) for 15-25 m, not another climb
WALL_RATE = {"speed": 0.03, "shared": 0.015, "safe": 0.03, "bside": 0.04}
MOVE_DENSITY = 2.5      # moves per 100 m an edge should reach (owner: the inner loops "don't have anything")  # chance per m of a wall-run section
VIEW = 45               # m past a split's apron kept free of buildings on the side facing the sibling
PAD_R = 12.0
APRON = PAD_R + 6.0   # runs are flat at the hub's height out to here
LOFT_IN = 4.0
WEB_GAP = 1.5         # two level runs closer than this edge to edge are joined by a web         # runs start this far from a hub's centre, well inside its pad (no corners poke out)
HEAD = 3.5          # head room kept over a route that passes under another
THIN = 1.0          # the least thickness of a run
# Hosts (owner 2026-11-15, the VHOLUME refs): a route mostly runs as a ledge or a catwalk along the
# side of a building that rises well above it, not on top of a wall. Per tier, the share of each.
HOSTS = {
    "safe":   [("ledge", 0.55), ("catwalk", 0.35), ("walltop", 0.10)],
    "speed":  [("ledge", 0.35), ("catwalk", 0.30), ("walltop", 0.35)],
    "bside":  [("ledge", 0.70), ("walltop", 0.30)],
    "shared": [("ledge", 0.50), ("catwalk", 0.30), ("walltop", 0.20)],
}
STRETCH = (24, 60)  # a host's length along the route (m)
RISE = (12.0, 45.0)  # how far a ledge's building rises over the path (7+: no climbing onto it, envelope 6.4 m)
DEPTH = (8.0, 16.0) # the building's depth back from the path
CHORD_TOL = 0.3     # a building's face is straight: the path stays within this of it along the face
LEDGE_TH = 1.2      # a hosted ledge is a shelf this thick; the building beside it carries it


def reach_at(v, dy=0.0):
    """Reach of a running jump at speed v (m) to a landing dy above the takeoff, from the
    envelope's measured trajectories."""
    env = json.loads((ROOT / "data/procgen/envelope.json").read_text())
    kinds = env["jumps"]["kinds"]["jump"]
    vs = sorted(kinds, key=float)
    best = min(vs, key=lambda k: abs(float(k) - v))
    traj = kinds[best]["traj"]
    for (d0, y0), (d1, y1) in zip(traj, traj[1:]):
        if y0 >= dy >= y1 and y0 > y1:
            return d0 + (d1 - d0) * (y0 - dy) / (y0 - y1)
    return 0.0 if dy > 0 else traj[-1][0]


def radial_ends(line, a, b, r1=None, blend=8.0):
    """Leave and meet each hub straight out from its centre: inside r1 (just past the pad's rim)
    a run points along the radius, easing back onto its own line over `blend` m. A run leaving a
    round pad at a slant leaves a sliver wedge at the rim (an edge-scan notch)."""
    r1 = PAD_R + 2.0 if r1 is None else r1
    L = [list(q) for q in line]
    for h, order in ((a, range(len(L))), (b, range(len(L) - 1, -1, -1))):
        idx = list(order)
        k = next((m for m, i in enumerate(idx) if math.dist((L[i][0], L[i][2]), (h["x"], h["z"])) >= r1), None)
        if k is None:
            continue
        P = L[idx[k]]
        ux, uz = P[0] - h["x"], P[2] - h["z"]
        un = math.hypot(ux, uz)
        ux, uz = ux / un, uz / un
        for m, i in enumerate(idx):
            d = math.dist((L[i][0], L[i][2]), (h["x"], h["z"]))
            if m < k:
                L[i][0], L[i][2] = h["x"] + ux * d, h["z"] + uz * d
            else:
                t = min(1.0, (d - r1) / blend)
                if t >= 1.0:
                    break
                rx, rz = h["x"] + ux * d, h["z"] + uz * d
                L[i][0], L[i][2] = rx + (L[i][0] - rx) * t, rz + (L[i][2] - rz) * t
    return [tuple(q) for q in L]


def _straight(line, i0, i1, r_min):
    """No bend tighter than r_min (m) over points i0..i1 (clipped to the line)."""
    seg = line[max(0, i0): min(len(line), i1 + 1)]
    return all(D._radius(seg[k - 3], seg[k], seg[k + 3]) >= r_min for k in range(3, len(seg) - 3))


def _chord_ok(line, a, b, dev=3.0, ang=30.0):
    """A wall-run's gap a..b: over a gap the path needn't bend, so its wall runs straight from
    lip to landing. OK if the route keeps within dev m of that chord and leaves the lip and meets
    the landing within ang deg of it."""
    n = len(line)
    if b >= n - 5 or a < 5:
        return False
    A, B = line[a], line[b]
    cx, cz = B[0] - A[0], B[2] - A[2]
    Lc = math.hypot(cx, cz)
    if Lc < 8.0:
        return False
    ux, uz = cx / Lc, cz / Lc
    for k in range(a, b + 1):
        q = line[k]
        if abs((q[0] - A[0]) * -uz + (q[2] - A[2]) * ux) > dev:
            return False
    c = math.cos(math.radians(ang))
    for k in (a - 2, b + 2):
        q0, q1 = line[k - 2], line[k + 2]
        hx, hz = q1[0] - q0[0], q1[2] - q0[2]
        hl = math.hypot(hx, hz) or 1.0
        if (hx * ux + hz * uz) / hl < c:
            return False
    return True


def resample(line, step):
    """The polyline at even `step` spacing in plan (heights carried along)."""
    out = [tuple(line[0])]
    carry = 0.0
    for a, b in zip(line, line[1:]):
        seg = math.dist((a[0], a[2]), (b[0], b[2]))
        if seg < 1e-9:
            continue
        t = step - carry
        while t <= seg:
            f = t / seg
            out.append(tuple(a[c] + (b[c] - a[c]) * f for c in range(3)))
            t += step
        carry = seg - (t - step)
    if math.dist((out[-1][0], out[-1][2]), (line[-1][0], line[-1][2])) > 0.3:
        out.append(tuple(line[-1]))
    else:
        out[-1] = tuple(line[-1])
    return out


def _simple(poly):
    """No two non-adjacent edges of the outline cross."""
    n = len(poly)
    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or j == (i + 1) % n:
                continue
            c, d = poly[j], poly[(j + 1) % n]
            if (cross(a, b, c) * cross(a, b, d) < 0) and (cross(c, d, a) * cross(c, d, b) < 0):
                return False
    return True


def _hull(pts):
    """Convex hull (monotone chain)."""
    P = sorted(set((round(p[0], 3), round(p[1], 3)) for p in pts))
    if len(P) < 3:
        return P
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in P:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(P):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def _chamfer(poly, k, c):
    """Cut corner k of a polygon by c along both its edges."""
    p, a, n = poly[k], poly[k - 1], poly[(k + 1) % len(poly)]
    def toward(q, r, d):
        L = math.dist(q, r) or 1.0
        return (q[0] + (r[0] - q[0]) * d / L, q[1] + (r[1] - q[1]) * d / L)
    return poly[:k] + [toward(p, a, c), toward(p, n, c)] + poly[k + 1:]


def _round_corner(poly, k, r, segs=6):
    """Round corner k of a polygon with radius r (a quarter-ish arc between the two edges)."""
    p, a, n = poly[k], poly[k - 1], poly[(k + 1) % len(poly)]
    def toward(q, s, d):
        L = math.dist(q, s) or 1.0
        return (q[0] + (s[0] - q[0]) * d / L, q[1] + (s[1] - q[1]) * d / L)
    p0, p1 = toward(p, a, r), toward(p, n, r)
    arc = []
    for i in range(segs + 1):
        t = i / segs
        # A quadratic Bezier with the corner as its control point: a smooth round end.
        arc.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p[0] + t * t * p1[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p[1] + t * t * p1[1]))
    return poly[:k] + arc + poly[k + 1:]


def _inset(poly, d):
    """The polygon pulled in toward its centroid by about d (a set-back tier's footprint)."""
    cx = sum(q[0] for q in poly) / len(poly)
    cz = sum(q[1] for q in poly) / len(poly)
    out = []
    for q in poly:
        L = math.dist(q, (cx, cz))
        if L < d + 1.0:
            return None
        out.append((cx + (q[0] - cx) * (L - d) / L, cz + (q[1] - cz) * (L - d) / L))
    return out


class Greybox:
    def __init__(self, seed, name=None):
        self.seed = seed
        self.name = name or f"gen_{seed}"   # another name builds a variant beside the menu's map
        self.d = json.loads((M2 / f"seed_{seed}.json").read_text())
        self.rng = random.Random(f"{seed}:moves")
        self.m = Map(self.name, look="city", seed=seed)
        self.m.data["merge_solids"] = True
        ys = [p[1] for e in self.d["edges"].values() for p in e["line"]]
        self.deep = min(ys) - 30.0
        self.m.data["kill_y"] = min(ys) - 14.0
        self.hubs = self.d["hubs"]
        self.edges = self.d["edges"]
        self.gaps = {}      # edge id -> [(i0, i1)]: point ranges cut out of its run
        self.gear = {}      # edge id -> [(i0, i1, band)]
        self.walls = {}     # edge id -> [(i0, i1, band, side)]: a gear wall beside a gap, to wall-run
        self.drops = {}     # edge id -> [(i0, i1, d)]: a run-off drop (also in gaps)
        self.climbs = {}    # edge id -> [(i, c)]: the roof steps up c m at point i (a face to climb)
        self.rises = {}     # edge id -> [(i0, i1, dy)]: a jump gap onto a higher roof (also in gaps)
        self.wallgaps = {}  # edge id -> [(i0, i1, side)]: a wall-run's gap (terrace-planned; walls/gaps in plan_moves)
        self.log = []

    # ---- what's under a point ----------------------------------------------------------------

    def _below_index(self):
        """Every built route point on a 2 m plan grid, for 'what passes under here'."""
        g = {}
        for eid, e in self.edges.items():
            for i, q in enumerate(e["built"]):
                g.setdefault((int(q[0] // 2), int(q[2] // 2)), []).append((q[1], eid, i))
        return g

    def thickness(self, skip, line, w, own=None):
        """Per point: down into the dark, or to HEAD over the highest route passing under within
        the run's half width plus that route's (4 m), minimum THIN; then the least over +-4 m so a
        route crossing at an angle gets its clearance across its whole width. `own`: this run's
        edge id: its own points count too, except its near ones (a run can loop under itself)."""
        g = self.below
        R = int(math.ceil((w / 2 + 3.0) / 2))
        raw = []
        for qi, q in enumerate(line):
            top = None
            gx, gz = int(q[0] // 2), int(q[2] // 2)
            for dx in range(-R, R + 1):
                for dz in range(-R, R + 1):
                    for (y, other, oi) in g.get((gx + dx, gz + dz), []):
                        if other in skip or (other == own and abs(oi - qi) < 40):
                            continue
                        if y < q[1] - 1.0 and (top is None or y > top):
                            top = y
            raw.append(q[1] - self.deep if top is None else max(THIN, q[1] - top - HEAD))
        return [min(raw[max(0, i - 4): i + 5]) for i in range(len(raw))]

    # ---- moves ---------------------------------------------------------------------------------

    def terrace(self, eid, e, i_lo, i_hi):
        """terrace_once with up to 6 tries (other seeds, then higher move rates) until the edge
        has MOVE_DENSITY moves per 100 m; the best try stands."""
        if "_L" not in e:
            e["_L"] = [q[1] for q in e["built"]]
        best = None
        for t in range(6):
            r = self.terrace_once(eid, e, i_lo, i_hi, salt=t, boost=1.0 + 0.3 * t)
            k = sum(len(x) for x in r) / max(1, i_hi - i_lo) * 100
            if best is None or k > best[0]:
                best = (k, t)
            if k >= MOVE_DENSITY:
                break
        if best[1] != t:
            self.terrace_once(eid, e, i_lo, i_hi, salt=best[1], boost=1.0 + 0.3 * best[1])
        return self.drops[eid], self.climbs[eid]

    def terrace_once(self, eid, e, i_lo, i_hi, salt=0, boost=1.0):
        """Turn the layout's grade into roofs and moves (see CLIMB/DROP). Walks the run keeping its
        own height h, sloping toward the layout's height by at most ROOF_SLOPE; when the layout has
        climbed 3 m past h, a climb (not on the speed tier: it ramps, and drops); when h is 3-5 m
        over it, a drop. Both only on straight stretches with room after them. Stays within ~6 m of
        the layout (fold gaps are ~29 m), and back on it 40 m before the far apron, so the
        layout's clearance and skip checks still hold. Writes the heights into e["built"]."""
        line, tier = e["built"], e["tier"]
        n = len(line)
        L = list(e["_L"])
        H = L[:]
        rng = random.Random(f"{self.seed}:terrace:{eid}:{salt}")
        slope = ROOF_SLOPE[tier]
        drops, climbs, rises, wallgaps = [], [], [], []
        h, i, cool, steep_to = L[i_lo], i_lo, 0, -1
        last = (None, -999)     # the last move and where: no climb straight back up after a drop (or down after a climb)
        while i < i_hi:
            dev = h - L[i]
            # On the level too, now and then (owner: "every transition is a move"): a drop to a
            # roof below, or (off the speed tier) a climb to one above; the roofs after drift
            # back toward the layout and the next move evens it out.
            # A wall-run section (owner: "wall-run sections"): a gap too long to jump (11-16 m)
            # with a straight wall beside it, landing level or up to 2 m lower; half the time a
            # second right after (6 m of roof between) on the other side. The roofs here set the
            # landing's height, so it always fits the run (a run rises ~0.8 m).
            if cool <= 0 and i + 60 < i_hi and abs(dev) < 3.0 and rng.random() < WALL_RATE[tier] * boost \
                    and _straight(line, i - 6, i + 1, 14):
                at, side, placed = i, rng.choice([-1, 1]), 0
                for _r in range(2 if rng.random() < 0.5 else 1):
                    Gw = rng.randint(11, 16)
                    if at + Gw + 20 >= i_hi or not _chord_ok(line, at + 1, at + 1 + Gw):
                        break
                    H[at] = h
                    h2 = h - rng.uniform(0.0, 2.0) if h - L[at] > -1.5 else h + rng.uniform(0.0, 0.6)
                    for k in range(at + 1, at + Gw + 7):
                        H[k] = h2
                    h = h2
                    wallgaps.append((at + 1, at + 1 + Gw, side))
                    side, at, placed = -side, at + Gw + 7, placed + 1
                if placed:
                    last = ("wall", i)
                    i, cool = at, 14
                    continue
            if cool <= 0 and i + 30 < i_hi and abs(dev) < 3.0 and rng.random() < LINK_RATE[tier] * boost:
                if tier != "speed" and dev < 0.5 and rng.random() < 0.5 and not (last[0] == "drop" and i - last[1] < 40):
                    dev = -3.0          # forces a climb below
                else:
                    dev = 5.0           # forces a drop below
            if cool <= 0 and i + 30 < i_hi:
                undo = i - last[1] < 40 and abs(dev) < 5.0   # would just undo the last move
                if tier != "speed" and dev <= -2.8 and not (undo and last[0] == "drop") and _straight(line, i - 6, i + 10, 6):
                    c = min(CLIMB[1], max(CLIMB[0], -dev + rng.uniform(0.0, 1.0)))
                    h += c
                    H[i] = h
                    climbs.append((i, round(c, 2)))
                    last = ("climb", i)
                    if rng.random() < STAIR_RAMP:
                        steep_to = i + rng.randint(15, 25)   # a steeper roof next, not another climb at once
                    i, cool = i + 1, 10
                    continue
                if tier == "speed" and dev <= -2.0 and not (undo and last[0] == "drop") and _straight(line, i - 3, i + 30, 11):
                    # The speed line climbs by jumping: a gap onto a roof 0.8-1.4 m up, sized
                    # for 11 m/s (it arrives faster).
                    dr = rng.uniform(*RISE_GAP)
                    G = max(3, int(reach_at(11.0, dr) * 0.6))
                    H[i] = h
                    h += dr
                    for k in range(i + 1, i + G + 1):
                        H[k] = h
                    rises.append((i, i + G, round(dr, 2)))
                    last = ("rise", i)
                    i, cool = i + G + 1, 14
                    continue
                if dev >= rng.uniform(2.5, 4.0) and not (undo and last[0] in ("climb", "rise")) \
                        and _straight(line, i - 3, i + DROP_GAP + DROP_LAND, 9):
                    d = min(DROP[1], max(DROP[0], min(dev, 6.0) + rng.uniform(0.0, 3.0)))
                    H[i] = h                    # the lip, then the gap and the lower roof
                    h -= d
                    for k in range(i + 1, i + DROP_GAP + 1):
                        H[k] = h
                    drops.append((i, i + DROP_GAP, round(d, 2)))
                    last = ("drop", i)
                    i, cool = i + DROP_GAP + 1, DROP_LAND + 4
                    continue
            # Back onto the layout's height by i_hi - 2 (at 1 in 4 at most), else toward it gently
            # (faster when it's drifted far: no move fitted).
            r = i_hi - 2 - i
            goal = L[i_hi]
            if r < 40 and abs(h - goal) > slope * max(1, r):
                rate = min(GRADE, abs(h - goal) / max(1, r))
                h += max(-rate, min(rate, goal - h))
            else:
                rate = 0.18 if i < steep_to else slope if abs(dev) < 5.0 else GRADE
                h += max(-rate, min(rate, L[i] - h))
            H[i] = h
            i, cool = i + 1, cool - 1
        for k in range(i_hi - 2, n):
            H[k] = L[k]
        for k in range(n):
            line[k][1] = round(H[k], 3)
        self.drops[eid], self.climbs[eid], self.rises[eid], self.wallgaps[eid] = drops, climbs, rises, wallgaps
        return drops, climbs, rises, wallgaps

    def plan_moves(self):
        """The beats along each edge (owner 2026-11-15: harder, and the shift mechanic on every
        line), planned in order while simulating the runner: speed settles toward the run speed
        the current gear allows (V_FLAT, capped at the gear's top: Still 9.7, Drift 13.7), gains
        downhill and loses uphill; a shift down clamps it to the lower gear's top; a shift up
        needs the higher gear's minimum. A beat goes in only where the sim can do it:
          gap       a jump gap: GAP_MARGIN x the measured jump at the predicted speed
          lane      10-18 m solid only in Drift or Rush (after a run-up: a speed gate)
          braid     3-4 pieces of 6-8 m alternating Rush / Drift: shift at every seam
          collapse  an uphill stretch solid only in the top gear: hold its minimum or drop through
          handoff   a top-gear run-up, a gap, a landing a gear lower: shift down in the air
        self.gaps[eid] = [(i0, i1)], self.gear[eid] = [(i0, i1, band)]."""
        MINS = [0.0, 9.5, 13.5, 17.5]
        CAPS = [10.0, 14.0, 18.0, 26.0]   # a band's top: where a shift down into it clamps you
        for eid, e in self.edges.items():
            line, tier = e["built"], e["tier"]
            n = len(line)
            i_lo, i_hi = int(APRON + 8), n - int(APRON + 10)
            drops, climbs = self.terrace(eid, e, i_lo, i_hi) if i_hi - i_lo > 60 else ([], [])
            self.drops[eid], self.climbs[eid] = drops, climbs
            climb_at = {c for c, _ in climbs}
            # Beats keep clear of the moves: a climb's face and the 8 m after it, a drop's lip,
            # gap and landing roof.
            blocked = [False] * n
            for c, _ in climbs:
                for k in range(max(0, c - 4), min(n, c + 9)):
                    blocked[k] = True
            rises = self.rises.get(eid, []) if i_hi - i_lo > 60 else []
            self.rises[eid] = rises
            wallgaps = self.wallgaps.get(eid, []) if i_hi - i_lo > 60 else []
            self.wallgaps[eid] = wallgaps
            for w0, w1, _ in wallgaps:
                for k in range(max(0, w0 - 6), min(n, w1 + 8)):
                    blocked[k] = True
            for d0, d1, _ in drops + rises:
                for k in range(max(0, d0 - 3), min(n, d1 + 12)):
                    blocked[k] = True
            def free(a, b):
                return not any(blocked[max(0, a): min(n, b + 1)])
            dy = [0.0] + [line[i][1] - line[i - 1][1] for i in range(1, n)]
            for c, _ in climbs:
                dy[c] = 0.0
            for d0, d1, _ in drops + rises + wallgaps:
                for k in range(d0, d1 + 1):
                    dy[k] = 0.0
            ds = [0.0] + [math.dist((line[i][0], line[i][2]), (line[i - 1][0], line[i - 1][2])) for i in range(1, n)]

            def step(v, i, band):
                """One metre on: toward the run speed the gear allows, plus the slope."""
                # Flow carries a runner toward V_SETTLE in any gear (no per-gear cap in the game:
                # flow_band_cap is off); a slope adds or takes energy.
                if i in climb_at:
                    return CLIMB_V
                v = V_SETTLE + (v - V_SETTLE) * math.exp(-ds[i] / 20.0)
                v = math.sqrt(max(4.0, v * v - 2 * 9.8 * 0.7 * dy[i]))
                return min(v, 17.0)

            def straight(i0, i1, r_min):
                seg = line[max(0, i0 - 4): min(n, i1 + 4)]
                return all(D._radius(seg[k - 3], seg[k], seg[k + 3]) >= r_min for k in range(3, len(seg) - 3))

            def chord_ok(a, b, dev=2.2, ang=28.0):
                """A wall-run's gap a..b: over a gap the path needn't bend, so its wall runs
                straight from lip to landing. OK if the route keeps within dev m of that chord
                and leaves the lip and meets the landing within ang deg of it."""
                if b >= n - 3 or a < 3:
                    return False
                A, B = line[a], line[b]
                cx, cz = B[0] - A[0], B[2] - A[2]
                Lc = math.hypot(cx, cz)
                if Lc < 8.0:
                    return False
                ux, uz = cx / Lc, cz / Lc
                for k in range(a, b + 1):
                    q = line[k]
                    if abs((q[0] - A[0]) * -uz + (q[2] - A[2]) * ux) > dev:
                        return False
                c = math.cos(math.radians(ang))
                for k in (a - 2, b + 2):
                    q0, q1 = line[k - 2], line[k + 2]
                    hx, hz = q1[0] - q0[0], q1[2] - q0[2]
                    hl = math.hypot(hx, hz) or 1.0
                    if (hx * ux + hz * uz) / hl < c:
                        return False
                return True

            def sim(v, g, i0, pieces):
                """Run pieces [(len, band or None for common or 'gap')] from i0 with speed v in gear g.
                Returns (ok, v, g, i) after them; None band keeps the gear."""
                i = i0
                for L, band in pieces:
                    if band == "wallgap":
                        if v < 8.0:
                            return False, v, g, i
                        i += L
                        v = max(11.2, min(v + 1.2, 15.0))     # a wall-run's exit (envelope 11.2 from 7; fixture 15.1 from 13.6)
                        continue
                    if band == "gap":
                        # Airborne: speed held; the gap must be within reach (at V_GAP at most).
                        dys = line[min(n - 1, i + L)][1] - line[i][1]
                        if L > reach_at(min(v, V_GAP), dys) * 0.92:
                            return False, v, g, i
                        i += L
                        continue
                    if band is not None and band != g:
                        if band < g:
                            v = min(v, CAPS[band])            # shift down: clamped
                        elif v < MINS[band] + 0.1:
                            return False, v, g, i             # too slow to shift up
                        g = band
                    for k in range(L):
                        if i + 1 >= n:
                            return False, v, g, i
                        i += 1
                        v = step(v, i, g)
                        if band is not None and v < MINS[band]:
                            return False, v, g, i             # collapsed: the floor's gone
                        if band is None and g > 0 and v < MINS[g]:
                            g -= 1                            # collapses a gear (harmless here)
                        elif band is None and g < 2 and v >= MINS[g + 1] + 0.1:
                            g += 1                            # shifts up at the top of the gear
                return True, v, g, i

            gaps, gear, plan, walls = [], [], [], []
            wr_side = [0]       # the last wall-run's side (the next goes on the other)
            v, g, i = 10.0, 0, 1
            while i < i_lo:
                v = step(v, i, g)
                i += 1
            budget_b = self.rng.randint(*BEATS[tier])
            budget_g = self.rng.randint(*GAPS[tier])
            while i < i_hi - 20 and (budget_b > 0 or budget_g > 0):
                # A run of common floor first (8-30 m), then try a beat.
                run = self.rng.randint(3, 8) if self.rng.random() < CHAIN else self.rng.randint(15, 30)
                for _ in range(run):
                    if i + 1 >= n:
                        break
                    i += 1
                    v = step(v, i, g)
                    if g > 0 and v < MINS[g]:
                        g -= 1
                    elif g < 2 and v >= MINS[g + 1] + 0.1:
                        g += 1
                if i >= i_hi - 20:
                    break
                # The top of a gear is just over the next one's minimum (the caps): shift up from it.
                # Margins over each gear's minimum: the runner's speed varies (the bot's 10-15 m/s).
                hi = 2 if v >= MINS[2] + 0.8 else 1 if v >= MINS[1] + 1.0 else 0
                options = []
                if budget_b > 0:
                    options += self.rng.choices(["lane", "braid", "collapse", "handoff", "wallrun"], BEAT_MIX[tier], k=2)
                if budget_g > 0:
                    options.append("gap")
                self.rng.shuffle(options)
                done = False
                for kind in options:
                    if kind == "gap":
                        G = max(2, int(round(reach_at(min(v, V_GAP)) * GAP_MARGIN[tier])))
                        dyg = line[min(n - 1, i + G)][1] - line[i][1]
                        if not straight(i, i + G + 6, 12) or abs(dyg) > 0.12 * G:
                            continue
                        # The landing's height counts: up is shorter, down longer (measured).
                        if G > reach_at(min(v, V_GAP), dyg) * GAP_MARGIN[tier] + 0.5:
                            continue
                        ok, v2, g2, j = sim(v, g, i, [(G, "gap"), (4, None)])
                        if ok and j < i_hi and free(i, j):
                            gaps.append((i, i + G))
                            v, g, i = v2, g2, j
                            budget_g -= 1
                            plan.append(f"gap{G}")
                            done = True
                            break
                    elif kind == "lane" and hi >= 1:
                        L = self.rng.randint(18, 32)
                        ok, v2, g2, j = sim(v, g, i, [(L, hi)])
                        if ok and j < i_hi and free(i, j):
                            gear.append((i, i + L, hi))
                            v, g, i = v2, g2, j
                            budget_b -= 1
                            plan.append(f"lane{hi}")
                            done = True
                            break
                    elif kind == "braid" and hi == 2:
                        k = self.rng.randint(3, 4)
                        segs = [(self.rng.randint(7, 10), 2 if q % 2 == 0 else 1) for q in range(k)]
                        ok, v2, g2, j = sim(v, g, i, segs)
                        if ok and j < i_hi and free(i, j):
                            at = i
                            for L, b in segs:
                                gear.append((at, at + L, b))
                                at += L
                            v, g, i = v2, g2, j
                            budget_b -= 1
                            plan.append(f"braid{k}")
                            done = True
                            break
                    elif kind == "collapse" and hi >= 1:
                        L = self.rng.randint(18, 28)
                        if line[min(n - 1, i + L)][1] - line[i][1] < 0.06 * L:
                            continue
                        ok, v2, g2, j = sim(v, g, i, [(L, hi)])
                        if ok and j < i_hi and free(i, j):
                            gear.append((i, i + L, hi))
                            v, g, i = v2, g2, j
                            budget_b -= 1
                            plan.append(f"collapse{hi}")
                            done = True
                            break
                    elif kind == "wallrun":
                        # A gap too long to jump (11-16 m; a wall-run carries ~18 m in 1.9 s and
                        # leaves at ~15 m/s, envelope + moves_fixture) with a wall beside it: half
                        # the time only there in the top gear, else a plain wall (a run-and-wall
                        # section, any gear). The landing may be 3 m lower or 1.5 m higher (a run rises ~0.8 m, plus its start lift). Often a second
                        # straight after, on the other side (owner: "wall-run sections").
                        n_runs = 2 if self.rng.random() < 0.5 else 1
                        side = -wr_side[0] if wr_side[0] else self.rng.choice([-1, 1])
                        at, placed = i, 0
                        vv, gg = v, g
                        for _r in range(n_runs):
                            Gw = self.rng.randint(11, 16)
                            dyw = line[min(n - 1, at + 2 + Gw)][1] - line[at][1]
                            if not chord_ok(at + 2, at + 2 + Gw) or not straight(at - 6, at + 2, 14) or not -3.0 <= dyw <= 1.5:
                                break
                            hiw = 2 if vv >= MINS[2] + 0.8 else 1 if vv >= MINS[1] + 1.0 else 0
                            band = hiw if hiw >= 1 and self.rng.random() < 0.5 else -1
                            lead = (2, band if band >= 0 else None)
                            ok, v2, g2, j = sim(vv, gg, at, [lead, (Gw, "wallgap"), (4 if _r == n_runs - 1 else 6, None)])
                            if not (ok and j < i_hi and free(at, j)):
                                break
                            walls.append((at + 2, at + 2 + Gw, band, side))
                            gaps.append((at + 2, at + 2 + Gw))
                            if band >= 0:
                                gear.append((at, at + 2, band))
                            plan.append(f"wallrun{band if band >= 0 else ''}")
                            vv, gg, at = v2, g2, j
                            wr_side[0] = side
                            side = -side
                            placed += 1
                        if placed:
                            v, g, i = vv, gg, at
                            budget_b -= 1
                            done = True
                            break
                    elif kind == "handoff" and hi >= 1:
                        # The shift down in the air clamps the speed to the lower gear's top: the
                        # gap is sized for that, not the run-up.
                        vc = min(v, CAPS[hi - 1], V_GAP)
                        Gl = max(2, int(round(reach_at(vc) * HANDOFF_MARGIN)))
                        if not straight(i, i + 8 + Gl + 8, 12):
                            continue
                        # The landing's height counts (a 2 m rise cost a 9 m hand-off, gen_7 r3).
                        dyh = line[min(n - 1, i + 8 + Gl)][1] - line[min(n - 1, i + 8)][1]
                        if abs(dyh) > 0.12 * Gl or Gl > reach_at(vc, dyh) * HANDOFF_MARGIN + 0.5:
                            continue
                        segs = [(8, hi), (Gl, "gap"), (8, hi - 1)]
                        ok, v2, g2, j = sim(v, g, i, segs)
                        if ok and j < i_hi and free(i, j):
                            gear.append((i, i + 8, hi))
                            gaps.append((i + 8, i + 8 + Gl))
                            gear.append((i + 8 + Gl, i + 16 + Gl, hi - 1))
                            v, g, i = v2, g2, j
                            budget_b -= 1
                            plan.append(f"handoff{hi}")
                            done = True
                            break
            # Drops strung into gear (owner: "a drop, then a gear-only landing"): the runner's
            # speed along the whole edge, then some drops land on a roof only there in the gear
            # that speed carries (Rush from 14.3 m/s, Drift from 10.5): shift before the lip.
            # Speed by the measured flow, stricter than step(): run speed builds ~1.17 m/s per s
            # toward 15.13 (envelope build_up), a climb leaves you at 9, gaps keep speed, a
            # wall-run exits at max(11.2, min(v + 1.2, 15)) (moves_fixture). Owner 2026-11-17:
            # Rush-only stretches "seem implausible": these get 1.2 m/s over the gear's minimum.
            wall_at = {w0: w1 for w0, w1, _ in wallgaps}
            gap_at = {a: b for a, b in gaps}
            gap_at.update({d0: d1 for d0, d1, _ in drops + rises})
            vrec, v, k = [0.0] * n, 10.0, 0
            while k < n:
                if k in climb_at:
                    v = CLIMB_V
                if k in wall_at or k in gap_at:
                    b = wall_at.get(k, gap_at.get(k))
                    if k in wall_at:
                        v = max(11.2, min(v + 1.2, 15.0))
                    for q in range(k, min(n, b + 1)):
                        vrec[q] = v
                    k = b + 1
                    continue
                if v < 15.13:
                    v = min(15.13, v + 1.17 / max(v, 1.0))
                v = min(17.0, math.sqrt(max(16.0, v * v - 2 * 9.8 * 0.7 * dy[k])))
                vrec[k] = v
                k += 1
            for d0, d1, _ in drops:
                if self.rng.random() >= DROP_GEAR:
                    continue
                band = 2 if vrec[d0] >= MINS[2] + 1.2 else 1 if vrec[d0] >= MINS[1] + 1.2 else None
                s1 = d1 + self.rng.randint(10, 14)
                if band is None or s1 >= i_hi or any(not (c1 < d1 - 14 or c0 > s1) for c0, c1, _ in gear) \
                        or any(not (c1 < d1 or c0 > s1) for c0, c1 in gaps):
                    continue
                gear.append((d1, s1, band))
                plan.append(f"drop>{band}")
            # The terrace's wall-run sections: the wall only there in the gear the runner carries
            # into it, half the time (Drift from 10.5 m/s, Rush from 14.3), else a plain wall.
            for w0, w1, side in wallgaps:
                hiw = 2 if min(vrec[max(0, w0 - 3): w0 + 1]) >= MINS[2] + 1.2 else 1 if min(vrec[max(0, w0 - 3): w0 + 1]) >= MINS[1] + 1.2 else 0
                band = hiw if hiw >= 1 and self.rng.random() < 0.5 else -1
                walls.append((w0, w1, band, side))
                if band >= 0 and not any(not (c1 < w0 - 3 or c0 > w0) for c0, c1, _ in gear):
                    gear.append((w0 - 3, w0, band))
                plan.append(f"wall{band if band >= 0 else ''}")
            self.gaps[eid] = sorted(gaps + [(d0, d1) for d0, d1, _ in drops + rises] + [(w0, w1) for w0, w1, _ in wallgaps])
            self.gear[eid] = sorted(gear)
            self.walls[eid] = walls
            if plan:
                self.log.append(f"{eid} {tier}: {plan}")

    # ---- geometry ------------------------------------------------------------------------------

    def pad(self, hid, h):
        top = h["y"]
        # Everything under the pad counts, its own runs too (one can loop back under its hub).
        under = self.thickness(set(), [(h["x"], top, h["z"])], PAD_R * 2)[0]
        self.m.add("cyl", (h["x"], top - under / 2, h["z"]), radius=PAD_R, height=under, rot=[0, 0, 0], band=-1,
                   surface="concrete")

    def separation(self):
        """For each run end: how far out from its hub it still runs within WEB_GAP (edge to edge)
        of a sibling leaving or joining the same hub. Its flat apron reaches at least that far, so
        siblings stay level until they're clear of each other (no lips, no V's at hubs)."""
        plan = {eid: radial_ends(resample(e["line"], 1.0), self.hubs[e["a"]], self.hubs[e["b"]]) for eid, e in self.edges.items()}
        out = {}
        for eid, e in self.edges.items():
            for end, hid in (("a", e["a"]), ("b", e["b"])):
                h = self.hubs[hid]
                mine = plan[eid] if end == "a" else plan[eid][::-1]
                far = APRON
                for oid, o in self.edges.items():
                    if oid == eid or hid not in (o["a"], o["b"]):
                        continue
                    other = plan[oid]
                    lim = (WIDTH[e["tier"]] + WIDTH[o["tier"]]) / 2 + WEB_GAP
                    for q in mine:
                        dq = math.dist((q[0], q[2]), (h["x"], h["z"]))
                        if dq > 70:
                            break
                        close = any(math.dist((q[0], q[2]), (r[0], r[2])) < lim and abs(q[1] - r[1]) < 2.0 for r in other[::2])
                        if close:
                            far = max(far, dq + 2.0)
                out[(eid, end)] = min(far, 45.0)
        self.sep = out

    def shape(self, eid, e):
        """The edge's built line: flat at its hubs' heights over the pads and aprons, no steeper
        than GRADE between. Stored as e["built"] (and the index ranges in e["_ix"]). Resampled to
        even 1 m steps first, so a count of points is metres everywhere after (gaps, waypoints)."""
        line = resample(e["line"], 1.0)
        a, b = self.hubs[e["a"]], self.hubs[e["b"]]
        w = WIDTH[e["tier"]]
        n = len(line)
        line = radial_ends(line, a, b)
        # Into each pad by 1.5 m (flush tops, so the join melts), and flush with the hub's top there.
        def inside(q, h, r):
            return math.dist((q[0], q[2]), (h["x"], h["z"])) < r
        i_start = next((i for i in range(n) if not inside(line[i], a, LOFT_IN)), 0)
        i_end = next((i for i in range(n - 1, -1, -1) if not inside(line[i], b, LOFT_IN)), n - 1)
        # The apron: every run is flat at its hub's height out to APRON, so runs converging on a
        # hub meet as one level floor (no lips where siblings overlap).
        # Heights come from the layout (district.grade_line: flat at hubs, 1 in 4 at most), so
        # its clearance checks hold for what's built. The aprons here only decide where runs are
        # square-edged (to meet level siblings) rather than rounded.
        f_start = next((i for i in range(n) if not inside(line[i], a, D.HUB_FLAT)), i_start)
        f_end = next((i for i in range(n - 1, -1, -1) if not inside(line[i], b, D.HUB_FLAT)), i_end)
        if f_start >= f_end:
            f_start, f_end = i_start, i_end
        pts = [list(q) for q in line]
        for i in range(n):          # exactly the hub's height on the pad
            if i <= i_start:
                pts[i][1] = a["y"]
            if i >= i_end:
                pts[i][1] = b["y"]
        e["built"] = pts
        e["_ix"] = (i_start, i_end, f_start, f_end)
        # Its width per point: the tier's, wider on tight curves (up to +2.5 m under a 10 m radius:
        # room to hold a line at speed). Buildings stand off this width, not the base one.
        wid = [w] * n
        for i in range(3, n - 3):
            rad = D._radius(pts[i - 3], pts[i], pts[i + 3])
            wid[i] += min(2.5, max(0.0, (20.0 - rad) / 4.0))
        e["_wb"] = [max(wid[max(0, i - 3): i + 4]) for i in range(n)]

    def view_sides(self):
        """(edge, point) -> the side (+-1, as plan_hosts' sides) facing a sibling: for VIEW m past
        each hub's apron, where another edge leaves or meets the same hub and runs within 40 m."""
        out = {}
        for eid, e in self.edges.items():
            pts = e["built"]
            n = len(pts)
            _, _, f0, f1 = e["_ix"]
            for hid, rng_i in ((e["a"], range(f0, min(n - 3, f0 + VIEW))), (e["b"], range(max(3, f1 - VIEW), f1))):
                sibs = [o["built"] for oid, o in self.edges.items() if oid != eid and hid in (o["a"], o["b"])]
                if not sibs:
                    continue
                for i in rng_i:
                    q = pts[i]
                    best = None
                    for sp in sibs:
                        for r in sp[::3]:
                            d = math.dist((q[0], q[2]), (r[0], r[2]))
                            if 4.0 < d < 40.0 and (best is None or d < best[0]):
                                best = (d, r)
                    if best is None:
                        continue
                    (ux, uz), _ = self._frame(pts, i)
                    vx, vz = best[1][0] - q[0], best[1][2] - q[2]
                    out[(eid, i)] = 1 if (-uz * vx + ux * vz) > 0 else -1
        return out

    def plan_hosts(self):
        """Each route's stretches between its hub aprons get a host: ledge / catwalk (a building
        beside the path, on the side that has room, rising RISE over it) or walltop (the path is
        the top of a wall down into the dark, as before). A building may not come within 2 m of
        any other route that isn't 2.5 m or more above its roof, nor over a hub's pad; if neither
        side fits, the stretch is a walltop."""
        self.hosts = {}
        self.capped = set()     # (edge, segment start): a route passes over: no taller roof, no tier
        grid = {}
        for eid, e in self.edges.items():
            for i, q in enumerate(e["built"]):
                grid.setdefault((int(q[0] // 4), int(q[2] // 4)), []).append((eid, i, q))
        hub_xz = [(h["x"], h["z"]) for h in self.hubs.values()]
        view = self.view_sides()
        n_ok = {"ledge": 0, "catwalk": 0, "walltop": 0}
        for eid, e in sorted(self.edges.items()):
            pts, tier = e["built"], e["tier"]
            n = len(pts)
            _, _, f0, f1 = e["_ix"]
            w = WIDTH[tier]
            out = []
            j = f0 + 1
            side_pref = self.rng.choice([-1, 1])
            while j < f1 - 6:
                L = self.rng.randint(*STRETCH)
                j1 = min(f1 - 1, j + L)
                if f1 - 1 - j1 < 10:
                    j1 = f1 - 1
                host = self.rng.choices([h for h, _ in HOSTS[tier]], [p for _, p in HOSTS[tier]])[0]
                segs = [(j, j1, "walltop", 0, 0.0, 0.0)]
                if host != "walltop" and e.get("cross") not in ("over",):
                    rise = self.rng.uniform(*RISE)
                    depth0 = self.rng.uniform(*DEPTH)
                    # A building where there's room, else a 5 m block, else a 3 m wall (a slot's
                    # wall between two runs: a ledge on each side of it). The side and depth that
                    # host the most of the stretch win; only the parts that fit (8 m+) are built.
                    best = None
                    for depth in (depth0, 5.0, 3.0):
                        for side in (side_pref, -side_pref):
                            ok = self._mass_fits(eid, pts, j, j1, side, w, depth, rise, grid, hub_xz)
                            # Not on a wall-run's wall side (you'd run the building in any gear).
                            for (w0, w1, _, wside) in self.walls.get(eid, []):
                                if wside == side:
                                    for q in range(max(j, w0 - 4), min(j1, w1 + 4) + 1):
                                        ok[q - j] = False
                            # Not between a split's two lines (owner: "visible choices": from
                            # one you see the other).
                            for q in range(j, j1 + 1):
                                if view.get((eid, q)) == side:
                                    ok[q - j] = False
                            cover = sum(ok)
                            if best is None or cover > best[0] + 4:
                                best = (cover, side, depth, ok, dict(self._rise_cap))
                        if best and best[0] >= 0.8 * (j1 - j + 1):
                            break
                    cover, side, depth, ok, caps = best
                    if cover >= 8:
                        segs, k0 = [], j
                        k = 0
                        while k < len(ok):
                            if ok[k]:
                                k1 = k
                                while k1 + 1 < len(ok) and ok[k1 + 1]:
                                    k1 += 1
                                if k1 - k >= 8:
                                    if j + k > k0:
                                        segs.append((k0, j + k, "walltop", 0, 0.0, 0.0))
                                    r_seg = min([rise] + [caps[q] for q in range(j + k, j + k1 + 1) if q in caps])
                                    if r_seg < rise:
                                        self.capped.add((eid, j + k))
                                    segs.append((j + k, j + k1, host, side, r_seg, depth))
                                    k0 = j + k1
                                k = k1 + 1
                            else:
                                k += 1
                        if k0 < j1:
                            segs.append((k0, j1, "walltop", 0, 0.0, 0.0))
                        side_pref = -side if self.rng.random() < 0.35 else side
                for sg in segs:
                    out.append(sg)
                    n_ok[sg[2]] += sg[1] - sg[0]
                j = j1
            self.hosts[eid] = out
        tot = max(1, sum(n_ok.values()))
        self.log.append("hosts: " + ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in n_ok.items()))

    def _frame(self, pts, i):
        """Plan direction and left normal of a line at point i."""
        a, b = pts[max(0, i - 2)], pts[min(len(pts) - 1, i + 2)]
        dx, dz = b[0] - a[0], b[2] - a[2]
        L = math.hypot(dx, dz) or 1.0
        return (dx / L, dz / L), (-dz / L, dx / L)

    def _mass_fits(self, eid, pts, j0, j1, side, w, depth, rise, grid, hub_xz):
        """Per point j0..j1: whether a building there (on `side`, `depth` deep, roof `rise` over
        the path) keeps off every hub's pad, every other route not 2.5 m+ above its roof, and
        doesn't fold on a bend toward it."""
        wb = self.edges[eid]["_wb"]
        ok = []
        self._rise_cap = {}
        for i in range(j0, j1 + 1):
            p = pts[i]
            _, nrm = self._frame(pts, i)
            off = wb[i] / 2 + depth / 2
            c = (p[0] + nrm[0] * side * off, p[2] + nrm[1] * side * off)
            top = p[1] + rise
            good = not any(math.dist(c, hx) < PAD_R + depth / 2 for hx in hub_xz)
            if good:
                k = int(math.ceil((depth / 2 + 4.0) / 4))
                gx, gz = int(c[0] // 4), int(c[1] // 4)
                for dx in range(-k, k + 1):
                    for dz in range(-k, k + 1):
                        for (o, oi, r) in grid.get((gx + dx, gz + dz), []):
                            if o == eid and abs(oi - i) < 30:
                                continue
                            if math.dist(c, (r[0], r[2])) < depth / 2 + 1.9 + 0.3 and r[1] < top + 2.5:
                                # A route over the building: a lower roof (3.5 m+ over the run)
                                # passes 2.5 m under it; a route level or below can't be cleared.
                                cap = r[1] - 2.5 - p[1]
                                if cap >= 3.5:
                                    self._rise_cap[i] = min(self._rise_cap.get(i, rise), cap)
                                    continue
                                good = False
                                break
                        if not good:
                            break
                    if not good:
                        break
            if good and 3 <= i < len(pts) - 3:
                rad = D._radius(pts[i - 3], pts[i], pts[i + 3])
                if rad < w / 2 + depth + 2.0:
                    d0, _ = self._frame(pts, i - 3)
                    d1, _ = self._frame(pts, i + 3)
                    if (d0[0] * d1[1] - d0[1] * d1[0]) * side > 0:
                        good = False
            ok.append(good)
        return ok

    def host_at(self, eid, i):
        for (j0, j1, host, side, rise, depth) in self.hosts.get(eid, []):
            if j0 <= i <= j1:
                return host, side, rise, depth
        return "walltop", 0, 0.0, 0.0

    def _clear_below(self, x, z, y, r, skip_edge=None, skip_i=None):
        """No route passes under (x, z) below y within r + 2.2 m (plan): a column can stand there."""
        g = self.below
        R = int(math.ceil((r + 2.2) / 2)) + 1
        for dx in range(-R, R + 1):
            for dz in range(-R, R + 1):
                for (yy, other, oi) in g.get((int(x // 2) + dx, int(z // 2) + dz), []):
                    if other == skip_edge and skip_i is not None and abs(oi - skip_i) < 30:
                        continue
                    q = self.edges[other]["built"][oi]
                    if yy < y - 0.5 and math.dist((x, z), (q[0], q[2])) < r + 2.2:
                        return False
        return True

    def supports(self):
        """Nothing floats (owner): whatever doesn't reach down into the dark is held up.
        - A hub pad thinned over a route gets 3-6 round columns under it, where nothing passes.
        - A run that is a thin bridge (not a ledge on its building, not a wall down into the dark)
          gets a pier every ~12 m where nothing passes under it, and a thick end where it can't.
        Columns go down into the dark."""
        n_cols = 0
        for hid, h in self.hubs.items():
            under = self.thickness(set(), [(h["x"], h["y"], h["z"])], PAD_R * 2)[0]
            if under >= h["y"] - self.deep - 0.5:
                continue
            got = 0
            for ring_r in (PAD_R * 0.62, PAD_R * 0.3, 0.0):
                for k in range(6 if ring_r > 0 else 1):
                    a = 2 * math.pi * k / 6 + (0.5 if ring_r < PAD_R * 0.5 else 0.0)
                    x, z = h["x"] + math.cos(a) * ring_r, h["z"] + math.sin(a) * ring_r
                    if self._clear_below(x, z, h["y"] - under, 0.9):
                        top = h["y"] - under + 0.05
                        self.m.add("cyl", (x, (top + self.deep) / 2, z), radius=0.9, height=round(top - self.deep, 2),
                                   rot=[0, 0, 0], band=-1, surface="concrete")
                        got += 1
                if got >= 3:
                    break
            n_cols += got
            if got == 0:
                self.log.append(f"pad {hid}: no room for a column under it")
        for eid, e in self.edges.items():
            pts, th = e["built"], e["_th"]
            n = len(pts)
            i0, i1, _, _ = e["_ix"]
            full = [pts[i][1] - self.deep - 0.5 for i in range(n)]
            last = -99
            for i in range(i0 + 6, i1 - 6):
                if th[i] >= full[i] or self.host_at(eid, i)[0] in ("ledge", "catwalk"):
                    continue
                if any(c0 - 2 <= i <= c1 + 2 for c0, c1 in self.gaps.get(eid, [])):
                    continue
                if i - last < 12:
                    continue
                q = pts[i]
                if self._clear_below(q[0], q[2], q[1] - th[i], 0.8, eid, i):
                    top = q[1] - th[i] + 0.05
                    self.m.add("cyl", (q[0], (top + self.deep) / 2, q[2]), radius=0.8, height=round(top - self.deep, 2),
                               rot=[0, 0, 0], band=-1, surface="concrete")
                    last = i
                    n_cols += 1
        self.log.append(f"supports: {n_cols} columns")

    def fill(self):
        """The city round the routes (owner: no island in a void): plain buildings in the empty
        space, never within 6 m of a route or a pad, their roofs mostly well below the routes
        (you look down onto them), now and then a tower over them; and beyond, a ring of murky
        silhouettes. Own RNG stream, so dressing never moves a route."""
        rng = random.Random(f"{self.seed}:fill")
        allp = [q for e in self.edges.values() for q in e["built"][::2]]
        hubs = [(h["x"], h["z"]) for h in self.hubs.values()]
        xs, zs = [q[0] for q in allp], [q[2] for q in allp]
        x0, x1, z0, z1 = min(xs) - 25, max(xs) + 25, min(zs) - 25, max(zs) + 25
        grid = {}
        for q in allp:
            grid.setdefault((int(q[0] // 8), int(q[2] // 8)), []).append(q)
        def clear(cx, cz, r):
            for dx in range(-3, 4):
                for dz in range(-3, 4):
                    for q in grid.get((int(cx // 8) + dx, int(cz // 8) + dz), []):
                        if math.dist((cx, cz), (q[0], q[2])) < r + 6.0:
                            return None
            if any(math.dist((cx, cz), h) < PAD_R + r + 4.0 for h in hubs):
                return None
            near = min(allp, key=lambda q: math.dist((cx, cz), (q[0], q[2])))
            return near
        n = 0
        z = z0
        while z < z1:
            x = x0
            while x < x1:
                cx, cz = x + rng.uniform(-3, 3), z + rng.uniform(-3, 3)
                r = rng.uniform(6.0, 13.0)
                near = clear(cx, cz, r)
                if near is not None:
                    d = math.dist((cx, cz), (near[0], near[2]))
                    top = near[1] - rng.uniform(6.0, 26.0) if (d < 30 or rng.random() < 0.7) else near[1] + rng.uniform(15.0, 60.0)
                    ang = rng.uniform(0, math.pi)
                    poly = []
                    for k in range(4):
                        a = ang + k * math.pi / 2 + rng.uniform(-0.25, 0.25)
                        rr = r * rng.uniform(0.8, 1.15)
                        poly.append((cx + math.cos(a) * rr, cz + math.sin(a) * rr))
                    if rng.random() < 0.35:
                        poly = _chamfer(poly, rng.randrange(4), r * 0.35)
                    # Near the routes, readable concrete; further out, murky silhouettes (VHOLUME:
                    # what you run on and beside reads, the rest sinks into the haze).
                    kind = rng.choices(list(arch.TYPES), [0.25, 0.2, 0.2, 0.15, 0.1, 0.1])[0]
                    bw, bd = 2 * r * rng.uniform(0.8, 1.2), 2 * r * rng.uniform(0.6, 1.0)
                    arch.TYPES[kind](self.m, cx, cz, rng.uniform(0, 90), bw, bd, self.deep, top - self.deep, rng)
                    n += 1
                x += rng.uniform(19.0, 27.0)
            z += rng.uniform(19.0, 27.0)
        # The far ring: murky silhouettes 60-140 m out, tall.
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        R0 = max(x1 - x0, z1 - z0) / 2 + 40.0
        ytop = max(q[1] for q in allp)
        for k in range(36):
            a = 2 * math.pi * k / 36 + rng.uniform(-0.05, 0.05)
            rr = R0 + rng.uniform(0, 70)
            px, pz = cx + math.cos(a) * rr, cz + math.sin(a) * rr
            sx, sz = rng.uniform(14, 34), rng.uniform(14, 34)
            h = ytop + rng.uniform(20, 110)
            self.m.block((px, (h + self.deep) / 2, pz), [sx, h - self.deep, sz], yaw=rng.uniform(0, 90), surface="facade")
        self.log.append(f"fill: {n} buildings")

    def lights(self):
        """Light only where you're going: a warm lamp on a short post at each hub's rim (on its
        side away from the runs), a shaft under it; beyond the exit, a tower with one lit door
        (the landmark), seen from the entry."""
        WARM = [1.0, 0.9, 0.76]
        for hid, h in self.hubs.items():
            outs = []
            for e in self.edges.values():
                if hid in (e["a"], e["b"]):
                    q = e["built"][min(14, len(e["built"]) - 1)] if e["a"] == hid else e["built"][max(0, len(e["built"]) - 15)]
                    outs.append(math.atan2(q[2] - h["z"], q[0] - h["x"]))
            # The rim direction furthest from every run.
            best = max((a for a in [k * math.pi / 8 for k in range(16)]),
                       key=lambda a: min(abs(math.atan2(math.sin(a - o), math.cos(a - o))) for o in outs) if outs else 0)
            px, pz = h["x"] + math.cos(best) * (PAD_R - 1.2), h["z"] + math.sin(best) * (PAD_R - 1.2)
            self.m.add("cyl", (px, h["y"] + 1.6, pz), radius=0.18, height=3.2, rot=[0, 0, 0], band=-1, surface="concrete")
            self.m.lamp((px, h["y"] + 3.3, pz), (0.5, 0.25, 0.5), color=WARM, light=1.8)
            self.m.add("shaft", (px, h["y"] + 1.6, pz), size=[0.3, 3.0, 1.9], color=[0.92, 0.9, 0.86], strength=0.3, rot=[0, 0, 0])
        # The landmark: past the exit on the side no run comes from, clear of every route by 8 m.
        X = self.hubs["exit"]
        allp = [q for e in self.edges.values() for q in e["built"][::3]]
        best = None
        for k in range(24):
            a = 2 * math.pi * k / 24
            for dist in (PAD_R + 12.0, PAD_R + 20.0, PAD_R + 30.0):
                tx, tz = X["x"] + math.cos(a) * dist, X["z"] + math.sin(a) * dist
                clear = min(math.dist((tx, tz), (q[0], q[2])) for q in allp)
                if clear > 13.0 and (best is None or dist < best[0]):
                    best = (dist, tx, tz, a)
                    break
        if best:
            _, tx, tz, a = best
            dx, dz = math.cos(a), math.sin(a)             # from the exit toward the tower
            yaw = math.degrees(math.atan2(-dx, -dz))
            dy = X["y"] + 14.0
            self.m.block((tx, (dy + self.deep) / 2, tz), [16, dy - self.deep, 8], yaw=yaw, surface="facade")
            self.m.block((tx, dy + 12.0, tz), [16, 24, 8], yaw=yaw, surface="facade")
            self.m.lamp((tx - dx * 4.05, dy + 1.6, tz - dz * 4.05), (2.3, 3.1, 0.1), color=WARM, light=2.6, yaw=yaw)

    def plan_faces(self):
        """Where each hosted stretch's buildings stand: straight chords of the path (it stays
        within CHORD_TOL of each), each face set just past the path's bulge toward it. Per path
        point, the gap from the path's edge to its face: the run itself widens over it (one
        surface up to the wall: no seam, no slot)."""
        self.chords, self.facegap = {}, {}
        for eid, e in self.edges.items():
            pts = e["built"]
            w = WIDTH[e["tier"]]
            ch, fg = [], {}
            for (j0, j1, host, side, rise, depth) in self.hosts.get(eid, []):
                if host == "walltop":
                    continue
                for (c0, c1) in self._chords(pts, j0, j1):
                    A, B = pts[c0], pts[c1]
                    dx, dz = B[0] - A[0], B[2] - A[2]
                    L = math.hypot(dx, dz)
                    if L < 3.0:
                        continue
                    ux, uz = dx / L, dz / L
                    nx, nz = -uz * side, ux * side
                    wb = e["_wb"]
                    # How far the run's building-side edge reaches past w/2 off the chord.
                    proj = [((pts[i][0] - A[0]) * nx + (pts[i][2] - A[2]) * nz) + (wb[i] - w) / 2 for i in range(c0, c1 + 1)]
                    bulge = max(0.0, max(proj))
                    ch.append((c0, c1, side, bulge, host, rise if (eid, j0) not in self.capped else -rise, depth))
                    for k, i in enumerate(range(c0, c1 + 1)):
                        g = bulge - proj[k]
                        fg[i] = (side, max(fg.get(i, (side, 0.0))[1], g))
            self.chords[eid], self.facegap[eid] = ch, fg

    def buildings(self, eid, e):
        """The hosts' buildings (owner: boxy, but not completely square). Each hosted stretch is
        cut into straight chords where the path bends (it stays within CHORD_TOL of the chord),
        and each chord gets one building: a flat face along the path, a trapezoid plan (its back
        corners shifted and pulled in), now and then a chamfered or rounded back corner, its own
        roof height (so roofs step), sometimes a set-back tier on top. A plinth strip fills
        between the path's edge and the face where the path curves away from it. A catwalk also
        has no rail (owner: no railings)."""
        pts = e["built"]
        w = WIDTH[e["tier"]]
        rng = random.Random(f"{self.seed}:arch:{eid}")
        for (c0, c1, side, bulge, host, rise, depth) in self.chords.get(eid, []):
            A, B = pts[c0], pts[c1]
            dx, dz = B[0] - A[0], B[2] - A[2]
            L = math.hypot(dx, dz)
            ux, uz = dx / L, dz / L
            nx, nz = -uz * side, ux * side          # toward the building
            off = w / 2 + bulge - 0.02              # its face: just inside the run's widened edge
            F0 = (A[0] + nx * off, A[2] + nz * off)
            F1 = (B[0] + nx * off, B[2] + nz * off)
            D = depth * rng.uniform(0.85, 1.0)
            # Back corners pulled in (never out past the face's ends: at a bend they'd cross the
            # next stretch of path).
            k0, k1 = rng.uniform(0.0, 0.25), rng.uniform(0.0, 0.25)
            d0, d1 = rng.uniform(0.7, 1.0), rng.uniform(0.7, 1.0)
            b0 = (F0[0] + nx * D * d0 + ux * D * k0, F0[1] + nz * D * d0 + uz * D * k0)
            b1 = (F1[0] + nx * D * d1 - ux * D * k1, F1[1] + nz * D * d1 - uz * D * k1)
            poly = [F0, F1, b1, b0]
            r = rng.random()
            if r < 0.35:
                poly = _chamfer(poly, rng.choice([2, 3]), rng.uniform(1.2, min(3.0, D * 0.4)))
            elif r < 0.5:
                poly = _round_corner(poly, rng.choice([2, 3]), min(D * 0.45, L * 0.45))
            capped = rise < 0
            rise = abs(rise)
            ypath = max(pts[i][1] for i in range(c0, c1 + 1))
            ytop = ypath + rise * (1.0 if capped else rng.uniform(0.75, 1.25))
            # The approved kit (tools/procgen/arch.py): a rectangle on this chord, its -z face the
            # wall the run goes along. Under a passing route only a punched slab (nothing over its
            # parapet); otherwise slab, bastion or egg-crate.
            kind = "slab" if capped else rng.choices(["slab", "bastion", "eggcrate"], [0.5, 0.25, 0.25])[0]
            cx, cz = (F0[0] + F1[0]) / 2 + nx * D / 2, (F0[1] + F1[1]) / 2 + nz * D / 2
            yaw_b = math.degrees(math.atan2(nx, nz))
            top_b = ytop - (1.2 if capped else 0.0)
            arch.TYPES[kind](self.m, cx, cz, yaw_b, L, D, self.deep, top_b - self.deep, rng, run_face="-z", run_y=ypath)
            # Corbels under the ledge every ~7 m: a wedge from the face out under the shelf.
            if host in ("ledge", "catwalk"):
                for t in [x / max(1, int(L / 7.0)) for x in range(1, max(1, int(L / 7.0)))] or [0.5]:
                    i = c0 + int((c1 - c0) * t)
                    q = pts[i]
                    room = self.thickness(set(), [q], w, own=eid)[0]
                    if room < LEDGE_TH + 2.8:
                        continue
                    reach = off - 0.3
                    fx, fz = q[0] + nx * off, q[2] + nz * off
                    prof = [[0.0, 0.0], [0.0, -2.6], [reach * 0.85, 0.0]]
                    self.m.add("extrude", (fx - ux * 0.3, q[1] - LEDGE_TH + 0.02, fz - uz * 0.3), profile=prof, depth=0.6,
                               rot=[0, math.degrees(math.atan2(nz, -nx)), 0], band=-1, surface="concrete")
        # No railings (owner 2026-11-15): a catwalk's open side is just the drop.

    def _samples(self, pts, i0, i1, step=5, turn_deg=999.0, min_step=5):
        """Loft control points: every `step` m on the straight, closer where the heading turns
        (a new point once it has turned turn_deg), so tight bends don't fold the surface."""
        out = [i0]
        last = i0
        for i in range(i0 + 1, i1):
            (d0, _), (d1, _) = self._frame(pts, last), self._frame(pts, i)
            ang = math.degrees(math.acos(max(-1.0, min(1.0, d0[0] * d1[0] + d0[1] * d1[1]))))
            if i - last >= step or (ang >= turn_deg and i - last >= min_step):
                out.append(i)
                last = i
        if out[-1] != i1:
            out.append(i1)
        return out

    def _building(self, poly, ytop, rng, front=None, tall=True, far=False):
        """A building with a molded silhouette (owner: not two squares cut out of a box): its mass
        from the dark up to ytop; a cornice slab round the roof; string courses between storeys;
        0-2 set-back tiers (if `tall`: nothing over it); a parapet and now and then a stair house on
        the roof; pilaster fins down its back corners; window grids on every face. `front`: (edge
        index, y): that face is a wall someone runs along, so nothing on it under y and no fins."""
        surf = "facade" if far else "concrete"
        self._prism(poly, self.deep, ytop, surf)
        n = len(poly)
        fe, fy = front if front else (-1, -1e9)
        # Cornice and string courses: thin slabs a little proud of the walls.
        self._prism(_inset(poly, -0.35) or poly, ytop - 0.45, ytop, surf)
        y = max(fy + 1.0, ytop - 5.5)
        k = 0
        while y > max(self.deep + 4.0, fy + 0.6) and k < 4:
            if y < ytop - 2.0:
                self._prism(_inset(poly, -0.22) or poly, y - 0.28, y, surf)
            y -= 6.5
            k += 1
        # Set-back tiers and roof furniture.
        top, cur = ytop, poly
        if tall:
            for _ in range(rng.choice([0, 1, 1, 2])):
                nxt = _inset(cur, rng.uniform(1.2, 2.4))
                if not nxt:
                    break
                h = rng.uniform(3.0, 9.0)
                self._prism(nxt, top - 0.02, top + h, surf)
                self._prism(_inset(nxt, -0.25) or nxt, top + h - 0.35, top + h, surf)
                top, cur = top + h, nxt
        for i in range(len(cur)):
            a, b = cur[i - 1], cur[i]
            L = math.dist(a, b)
            if L > 1.0:
                yaw = math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
                self.m.block(((a[0] + b[0]) / 2, top + 0.45, (a[1] + b[1]) / 2), [L, 0.9, 0.25], yaw=yaw, surface=surf)
        cx = sum(q[0] for q in cur) / len(cur)
        cz = sum(q[1] for q in cur) / len(cur)
        if tall and rng.random() < 0.5 and _inset(cur, 2.2):
            self.m.block((cx + rng.uniform(-1, 1), top + 1.4, cz + rng.uniform(-1, 1)), [2.6, 2.8, 2.6],
                         yaw=rng.uniform(0, 90), surface=surf)
        # Fins down the back corners (never on the face someone runs along).
        for i in range(n):
            if i in (fe, (fe + 1) % n):
                continue
            q = poly[i]
            self.m.block((q[0], (ytop - 1.0 + self.deep) / 2, q[1]), [0.7, ytop - 1.0 - self.deep, 0.7],
                         yaw=rng.uniform(0, 90), surface=surf)
        # Window grids, face by face, between the string courses.
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            L = math.dist(a, b)
            if L < 2.5:
                continue
            ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            # The outward normal: right of a counter-clockwise outline... test against the centre.
            nx, nz = uz, -ux
            ccx = sum(q[0] for q in poly) / n
            ccz = sum(q[1] for q in poly) / n
            mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            if (mx - ccx) * nx + (mz - ccz) * nz < 0:
                nx, nz = -nx, -nz
            y0 = fy + 1.0 if i == fe else max(self.deep + 6.0, ytop - 30.0)
            y1 = ytop - 1.2
            if y1 - y0 < 3.0:
                continue
            yaw = math.degrees(math.atan2(nx, nz))
            self.m.add("windows", (mx + nx * 0.02, (y0 + y1) / 2, mz + nz * 0.02), size=[round(L - 1.2, 2), round(y1 - y0, 2)],
                       rot=[0, round(yaw, 1), 0], cell=[rng.choice([1.6, 2.0, 2.6]), rng.choice([3.0, 3.3])],
                       win=[rng.choice([0.5, 0.8, 1.1]), rng.choice([1.2, 1.6, 2.0])], lit=0.0,
                       seed=rng.randrange(1 << 30))

    def _chords(self, pts, j0, j1, tol=None, max_len=28):
        """Split j0..j1 into straight chords the path stays within tol of."""
        tol = CHORD_TOL if tol is None else tol
        out, a = [], j0
        while a < j1:
            b = a + 1
            while b + 1 <= j1 and b + 1 - a <= max_len:
                A, B = pts[a], pts[b + 1]
                dx, dz = B[0] - A[0], B[2] - A[2]
                L = math.hypot(dx, dz) or 1.0
                dev = max(abs((pts[i][0] - A[0]) * -dz / L + (pts[i][2] - A[2]) * dx / L) for i in range(a, b + 2))
                if dev > tol:
                    break
                b += 1
            out.append((a, b))
            a = b
        return out

    def _prism(self, poly, y0, y1, surface="concrete"):
        """A vertical prism: footprint poly ([(x, z)], world) from y0 up to y1 (an extrude turned
        to stand up: its profile in x/z, its depth up)."""
        # Drop near-duplicate corners; an outline that crosses itself (a chamfer on a sliver, a
        # jittered quad) falls back to its convex hull: the engine can't triangulate it.
        clean = []
        for q in poly:
            if not clean or math.dist(q, clean[-1]) > 0.05:
                clean.append(q)
        if len(clean) > 2 and math.dist(clean[0], clean[-1]) <= 0.05:
            clean.pop()
        poly = clean if (len(clean) >= 3 and _simple(clean)) else _hull(poly)
        if len(poly) < 3:
            return
        cx = sum(q[0] for q in poly) / len(poly)
        cz = sum(q[1] for q in poly) / len(poly)
        prof = [[round(q[0] - cx, 3), round(q[1] - cz, 3)] for q in poly]
        area = sum(prof[i][0] * prof[i - 1][1] - prof[i - 1][0] * prof[i][1] for i in range(len(prof)))
        if area < 0:
            prof = prof[::-1]
        self.m.add("extrude", (cx, y0, cz), profile=prof, depth=round(y1 - y0, 2), rot=[90, 0, 0], band=-1, surface=surface)

    def run(self, eid, e):
        """The edge's surface: its built line from deep inside one pad to deep inside the other,
        cut at its gaps and gear stretches, each piece a loft (thinned to every 5 m, square at
        its ends and over the aprons, rounded between)."""
        pts = e["built"]
        n = len(pts)
        a, b = self.hubs[e["a"]], self.hubs[e["b"]]
        w = WIDTH[e["tier"]]
        i_start, i_end, f_start, f_end = e["_ix"]
        da = [math.dist((q[0], q[2]), (a["x"], a["z"])) - PAD_R for q in pts]
        db = [math.dist((q[0], q[2]), (b["x"], b["z"])) - PAD_R for q in pts]
        wid = list(e["_wb"])
        th = self.thickness(set(), pts, w, own=eid)
        # Hosted stretches are shelves on their building, not walls down into the dark.
        th = [min(th[i], LEDGE_TH) if self.host_at(eid, i)[0] in ("ledge", "catwalk") else th[i] for i in range(n)]
        # A band stretch is a slab that's only there in its gear (nothing under it in the others).
        for c0, c1, band in self.gear.get(eid, []):
            for i in range(max(0, c0), min(n, c1 + 2)):
                th[i] = min(th[i], LEDGE_TH)
        # A climb's face: the upper roof stands solid down past the lower one's underside.
        for c, ch in self.climbs.get(eid, []):
            for i in range(c, min(n, c + 4)):
                th[i] = max(th[i], ch + th[max(0, c - 2)] + 0.5)
        e["_w"], e["_th"] = wid, th
        # Pieces between cuts. A climb is a cut between the lower roof (to c - 1) and the upper
        # (from c); the lower one then runs 2 m on under the upper's face (no slot at its foot).
        climb_ends = {c - 1: c + 1 for c, _ in self.climbs.get(eid, [])}
        cuts = sorted([(c0, c1, -1) for c0, c1 in self.gaps.get(eid, [])] + self.gear.get(eid, [])
                      + [(c - 1, c, -1) for c, _ in self.climbs.get(eid, [])])
        pieces, s = [], i_start
        for c0, c1, band in cuts:
            if band < 0:
                pieces.append((s, c0, -1))
                s = c1
            else:
                pieces.append((s, c0, -1))
                pieces.append((c0, c1, band))
                s = c1
        pieces.append((s, i_end, -1))
        for k, (i0, i1, band) in enumerate(pieces):
            if i1 - i0 < 2:
                continue
            # Seams: pieces that meet overlap (no square end to clip at speed). Braid seams more:
            # a band piece runs 2 m on into the next and that one starts 1 m early, so both
            # floors are there for 3 m round the seam.
            nxt = pieces[k + 1] if k + 1 < len(pieces) else None
            prv = pieces[k - 1] if k > 0 else None
            hold = None                 # under a climb's face the lower roof stays at its height
            if i1 in climb_ends:
                hold, i1 = i1, climb_ends[i1]
            elif nxt and nxt[0] == i1:
                i1 = min(n - 1, i1 + (2 if band >= 0 and nxt[2] >= 0 else 1))
            if prv and prv[1] == i0:
                i0 = max(0, i0 - 1)
            idx = self._samples(pts, i0, i1)
            # Widen toward a building's face where the path curves away from it (one surface).
            fg = self.facegap.get(eid, {})
            P, Wd = [], []
            for i in idx:
                side, g = fg.get(i, (0, 0.0))
                y = pts[hold][1] if hold is not None and i > hold else pts[i][1]
                if g > 0.0:
                    _, nrm = self._frame(pts, i)
                    P.append((pts[i][0] + nrm[0] * side * g / 2, y, pts[i][2] + nrm[1] * side * g / 2))
                else:
                    P.append((pts[i][0], y, pts[i][2]))
                Wd.append(wid[i] + g)
            if prv and prv[1] == pieces[k][0]:
                # Its start dips under the piece it overlaps: a straight 5 m first segment over a
                # curve up stands proud of that floor by a few cm at the start, and runners at
                # 15 m/s stopped dead on the lip (gen_7, 2026-11-16).
                P[0] = (P[0][0], P[0][1] - 0.08, P[0][2])
            o = P[0]
            # Square where it joins (the ends, the aprons), rounded between.
            rnd = [0.0 if (k == 0 or k == len(idx) - 1 or idx[k] <= f_start or idx[k] >= f_end
                           or self.host_at(eid, idx[k])[0] in ("ledge", "catwalk")) else 0.25 for k in range(len(idx))]
            self.m.add("loft", o, pts=[[round(p[0] - o[0], 3), round(p[1] - o[1], 3), round(p[2] - o[2], 3)] for p in P],
                       w=[round(x, 2) for x in Wd], h=[round(th[i], 2) for i in idx], round=rnd, rot=[0, 0, 0], band=band,
                       surface="concrete")

    def level_pairs(self):
        """Two runs side by side (within WEB_GAP edge to edge) and nearly level with each other
        (within 0.6 m) are made exactly level there (their mean), then re-evened to GRADE: so
        webs can join them and no V or slit is left between."""
        grid = {}
        for eid, e in self.edges.items():
            for i, q in enumerate(e["built"]):
                grid.setdefault((int(q[0] // 4), int(q[2] // 4)), []).append((eid, i))
        touched = set()
        for _ in range(2):
            for ea, A in self.edges.items():
                i0, i1, f0, f1 = A["_ix"]
                for i in range(f0 + 1, f1):
                    q = A["built"][i]
                    wa = WIDTH[A["tier"]]
                    for dx in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            for (eb, j) in grid.get((int(q[0] // 4) + dx, int(q[2] // 4) + dz), []):
                                if eb == ea:
                                    continue
                                B = self.edges[eb]
                                r = B["built"][j]
                                dd = math.dist((q[0], q[2]), (r[0], r[2]))
                                if dd - (wa + WIDTH[B["tier"]]) / 2 < WEB_GAP and 0.0 < abs(q[1] - r[1]) < 0.6:
                                    m = (q[1] + r[1]) / 2
                                    q[1] = m
                                    r[1] = m
                                    touched |= {ea, eb}
        for eid in touched:
            e = self.edges[eid]
            pts = e["built"]
            i0, i1, f0, f1 = e["_ix"]
            for _ in range(3):
                for i in list(range(f0 + 1, f1)) + list(range(f1 - 1, f0, -1)):
                    for j in (i - 1, i + 1):
                        lim = GRADE * 1.0
                        pts[i][1] = min(max(pts[i][1], pts[j][1] - lim), pts[j][1] + lim)
        self.log.append(f"levelled {len(touched)} runs where they run side by side")

    def gear_walls(self):
        """Each wall-run's wall: a 0.6 m slab beside the gap (on its side), from 2 m before it to
        1 m past it, its top 4.5 m over the run and its foot 2 m under it, only there in its gear.
        Straight chords of the run, like the buildings."""
        for eid, e in self.edges.items():
            pts = e["built"]
            w = WIDTH[e["tier"]]
            for (i0, i1, band, side) in self.walls.get(eid, []):
                # Straight from lip to landing (the gap's chord), 2 m back over the lip and 1 m
                # on past the landing, beside where the runner flies.
                A, B = pts[i0], pts[i1]
                dx, dz = B[0] - A[0], B[2] - A[2]
                L = math.hypot(dx, dz)
                if L < 0.5:
                    continue
                ux, uz = dx / L, dz / L
                nx, nz = -uz * side, ux * side
                off = w / 2 + 0.3 + 0.3
                s0, s1 = -2.0, L + 1.0
                cx = A[0] + ux * (s0 + s1) / 2 + nx * off
                cz = A[2] + uz * (s0 + s1) / 2 + nz * off
                yb = min(A[1], B[1]) - 2.0
                yt = max(A[1], B[1]) + 4.5
                self.m.block((cx, (yb + yt) / 2, cz), [0.6, yt - yb, s1 - s0], yaw=math.degrees(math.atan2(ux, uz)), band=band)

    def webs(self):
        """No V's or slits (owner: no blocky seams, things melt together): wherever two level runs
        come within WEB_GAP edge to edge (a hub's siblings pulling apart, two runs side by side),
        a flat web joins them, so what's left between them is never narrower than WEB_GAP: a U,
        not a V. Not across a gap jump, and only where their tops are within 5 cm."""
        cut = {}
        for eid, e in self.edges.items():
            i0, i1, _, _ = e["_ix"]
            bad = set(range(0, i0)) | set(range(i1 + 1, len(e["built"])))
            for c0, c1 in self.gaps.get(eid, []):
                bad |= set(range(c0 - 1, c1 + 2))
            for c0, c1, _ in self.gear.get(eid, []):
                bad |= set(range(c0 - 1, c1 + 2))
            cut[eid] = bad
        grid = {}
        for eid, e in self.edges.items():
            for i, q in enumerate(e["built"]):
                if i not in cut[eid]:
                    grid.setdefault((int(q[0] // 4), int(q[2] // 4)), []).append((eid, i))
        done = set()
        n_webs = 0
        for ea, A in sorted(self.edges.items()):
            for eb, B in sorted(self.edges.items()):
                if eb <= ea or (ea, eb) in done:
                    continue
                done.add((ea, eb))
                # Along A: the nearest point of B, the edge gap, the height difference.
                hits = []
                for i, q in enumerate(A["built"]):
                    if i in cut[ea]:
                        continue
                    best = None
                    gx, gz = int(q[0] // 4), int(q[2] // 4)
                    for dx in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            for (o, j) in grid.get((gx + dx, gz + dz), []):
                                if o != eb:
                                    continue
                                r = B["built"][j]
                                dd = math.dist((q[0], q[2]), (r[0], r[2]))
                                if best is None or dd < best[0]:
                                    best = (dd, j)
                    if best is None:
                        continue
                    dd, j = best
                    r = B["built"][j]
                    gap = dd - (A["_w"][i] + B["_w"][j]) / 2
                    if gap < WEB_GAP and abs(q[1] - r[1]) < 0.05 and dd > 0.3:
                        hits.append((i, j, dd))
                # Contiguous stretches along A become one web each.
                runs, cur = [], []
                for h in hits:
                    if cur and h[0] - cur[-1][0] > 2:
                        runs.append(cur)
                        cur = []
                    cur.append(h)
                if cur:
                    runs.append(cur)
                for rn in runs:
                    if len(rn) < 2:
                        continue
                    P, Wd, H = [], [], []
                    for i, j, dd in rn[::2] + ([rn[-1]] if len(rn) % 2 == 0 else []):
                        q, r = A["built"][i], B["built"][j]
                        P.append(((q[0] + r[0]) / 2, (q[1] + r[1]) / 2, (q[2] + r[2]) / 2))
                        Wd.append(round(dd, 2))
                        H.append(round(min(A["_th"][i], B["_th"][j]), 2))
                    if len(P) < 2:
                        continue
                    o = P[0]
                    self.m.add("loft", o, pts=[[round(p[0] - o[0], 3), round(p[1] - o[1], 3), round(p[2] - o[2], 3)] for p in P],
                               w=Wd, h=H, round=[0.0] * len(P), rot=[0, 0, 0], band=-1, surface="concrete")
                    n_webs += 1
        self.log.append(f"{n_webs} webs")

    # ---- the bot -------------------------------------------------------------------------------

    def waypoints(self, route):
        """Every 4 m along the route's edges (every 2 m through band stretches); at each gap a lip
        waypoint flagged jump 2 m before it and the landing 3 m past it. Gear: each band stretch
        wants its band from 14 m before its first piece (or from the previous piece's end, in a
        braid), so the bot shifts on the seam; the landing of a hand-off wants the landing's band,
        so the shift happens in the air."""
        W = []
        for eid in route["edges"]:
            e = self.edges[eid]
            pts = e["built"]
            n = len(pts)
            gaps = self.gaps.get(eid, [])
            want = [None] * n
            segs = sorted(self.gear.get(eid, []))
            for k, (c0, c1, band) in enumerate(segs):
                # The shift for a band stretch comes up to 14 m early, but never while still on
                # the stretch before it (that floor would vanish under the runner).
                lead = 14 if k == 0 else max(0, min(14, c0 - segs[k - 1][1] - 3))
                if k > 0 and segs[k - 1][1] >= c0 - 1:
                    # A braid's next piece: the bot shifts as it starts for a waypoint, so the
                    # first one wanting the new gear sits just past the seam (it heads for it from
                    # inside the 3 m where both floors are).
                    lead = -1
                elif k > 0 and any(g0 >= segs[k - 1][1] - 1 and g1 <= c0 + 1 for g0, g1 in gaps):
                    lead = 0                          # a hand-off's landing: shift in the air
                for i in range(max(0, c0 - lead), min(n, c1 + 1)):
                    want[i] = band
            in_band = [False] * n
            for c0, c1, band in segs:
                for i in range(max(0, c0 - 14), min(n, c1 + 1)):
                    in_band[i] = True
            i = 0
            while i < n:
                q = pts[i]
                g = next(((c0, c1) for c0, c1 in gaps if i <= c0 < i + 4), None)
                wr = next(((c0, c1, band, side) for c0, c1, band, side in self.walls.get(eid, []) if g and c0 == g[0]), None)
                if wr:
                    # A wall-run: jump at the lip, then waypoints hard against the wall (pure
                    # pursuit steers into it at an angle and the runner catches it), then the landing.
                    c0, c1, band, side = wr
                    lip = max(0, c0 - 2)
                    W.append([round(pts[lip][0], 2), round(pts[lip][1], 2), round(pts[lip][2], 2),
                              {"jump": True, "gear": band} if band >= 0 else {"jump": True}])
                    w = WIDTH[e["tier"]]
                    # Along the gap's chord, like its wall (gear_walls).
                    A, B = pts[c0], pts[c1]
                    Lc = math.hypot(B[0] - A[0], B[2] - A[2]) or 1.0
                    ux, uz = (B[0] - A[0]) / Lc, (B[2] - A[2]) / Lc
                    off = side * (w / 2 + 0.45)
                    for k in range(2, int(Lc), 3):
                        t = k / Lc
                        W.append([round(A[0] + ux * k - uz * off, 2), round(A[1] + (B[1] - A[1]) * t + 0.8, 2),
                                  round(A[2] + uz * k + ux * off, 2), {"gear": band} if band >= 0 else {}])
                    land = min(n - 1, c1 + 3)
                    W.append([round(pts[land][0], 2), round(pts[land][1], 2), round(pts[land][2], 2), {}])
                    i = land + 2
                    continue
                dr = next(((d0, d1) for d0, d1, _ in self.drops.get(eid, []) if g and d0 == g[0]), None)
                if dr:
                    # A drop: run off the lip (no jump) and land on the roof below, ~10 m out.
                    d0, d1 = dr
                    f = {} if want[d0] is None else {"gear": want[d0]}
                    W.append([round(pts[d0][0], 2), round(pts[d0][1], 2), round(pts[d0][2], 2), f])
                    land = min(n - 1, d1 + 8)
                    f2 = {} if want[land] is None else {"gear": want[land]}
                    W.append([round(pts[land][0], 2), round(pts[land][1], 2), round(pts[land][2], 2), f2])
                    i = land + 2
                    continue
                cl = next((c for c, _ in self.climbs.get(eid, []) if i <= c < i + 4), None)
                if cl is not None:
                    # A climb: up to the face, then a waypoint on the roof above flagged climb.
                    a0, a1 = pts[max(0, cl - 3)], pts[min(n - 1, cl + 2)]
                    W.append([round(a0[0], 2), round(a0[1], 2), round(a0[2], 2), {}])
                    W.append([round(a1[0], 2), round(a1[1], 2), round(a1[2], 2), {"climb": True}])
                    i = cl + 4
                    continue
                if g:
                    c0, c1 = g
                    lip = max(0, c0 - 2)
                    f = {"jump": True}
                    if want[lip] is not None:
                        f["gear"] = want[lip]
                    W.append([round(pts[lip][0], 2), round(pts[lip][1], 2), round(pts[lip][2], 2), f])
                    land = min(n - 1, c1 + 3)
                    f2 = {} if want[land] is None else {"gear": want[land]}
                    W.append([round(pts[land][0], 2), round(pts[land][1], 2), round(pts[land][2], 2), f2])
                    i = land + 2
                    continue
                f = {} if want[i] is None else {"gear": want[i]}
                W.append([round(q[0], 2), round(q[1], 2), round(q[2], 2), f])
                i += 2 if in_band[i] else 4
        return W

    def build(self):
        for eid, e in self.edges.items():
            self.shape(eid, e)
        self.below = self._below_index()
        self.plan_moves()
        self.plan_hosts()
        self.plan_faces()
        for hid, h in self.hubs.items():
            self.pad(hid, h)
        for eid, e in self.edges.items():
            self.run(eid, e)
            self.buildings(eid, e)
        self.webs()
        self.gear_walls()
        self.supports()
        self.fill()
        self.lights()
        E, X = self.hubs["entry"], self.hubs["exit"]
        first = next(e for e in self.edges.values() if e["a"] == "entry")
        q = first["line"][min(12, len(first["line"]) - 1)]
        yaw = math.degrees(math.atan2(-(q[0] - E["x"]), -(q[2] - E["z"])))
        self.m.spawn((E["x"], E["y"] + 0.05, E["z"]), yaw=round(yaw, 1))
        self.m.trigger("start", (E["x"], E["y"], E["z"]), (PAD_R * 2 + 4, 4, PAD_R * 2 + 4), name="start")
        self.m.trigger("goal", (X["x"], X["y"], X["z"]), (6, 4, 6), name="goal")   # pos is the box's base
        routes = {}
        tiers = {}
        for k, r in self.d["routes"].items():
            wps = self.waypoints(r)
            wps.append([X["x"], X["y"], X["z"], {}])
            routes[k] = wps
            tiers[k] = r["tier"]
        safe = min((k for k in tiers if tiers[k] == "safe"), key=lambda k: self.d["routes"][k]["secs"], default=None)
        routes["_meta"] = {"tiers": tiers, "safe": safe, "puzzles": [], "seed": self.seed, "family": self.d.get("family"),
                           "auto_up": True}
        # The atmosphere (owner: you shouldn't see the bottoms of the buildings: thick fog): a
        # haze floor a few metres under the lowest route, thick under it; distance fog; light.
        lo = min(q[1] for e in self.edges.values() for q in e["built"])
        self.m.data["atmos"] = {"fog_floor": round(lo - 5.0, 1), "fog_floor_density": 0.09, "fog": 1.3,
                                "scatter": 0.05, "ambient": 0.4, "moon": 0.75, "ramp_hi": 0.65, "ramp_gamma": 1.35,
                                "city_glow": 0.9, "city_col": [0.6, 0.33, 0.15], "sky_fog": 0.55}
        out = self.m.save()
        (ROOT / "tests" / f"{self.name}_routes.json").write_text(json.dumps(routes, indent=1))
        print(f"wrote {out.relative_to(ROOT)}: {len(self.m.data['pieces'])} pieces, {len(routes) - 1} routes; "
              f"gaps {sum(len(v) for v in self.gaps.values())}, gear stretches {sum(len(v) for v in self.gear.values())}")
        return self


def main():
    for s in [int(a) for a in sys.argv[1:]] or [7]:
        Greybox(s).build()


if __name__ == "__main__":
    main()
