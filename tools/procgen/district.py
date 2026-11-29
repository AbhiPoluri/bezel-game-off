"""M2 (docs/PROCGEN_ARCHITECTURE.md sections 3-4): a district's route graph by a grammar, laid out
in 3D, its routes kept apart by an occupancy grid, scored on structure before any geometry exists.

    python3 -I tools/procgen/district.py 1 2 3 ...      # writes qa/out/procgen/m2/seed_<n>.json

Coordinates: everything is first laid out in spine space (the entry at z = 0, progress toward
-z, x across, y up, in m), then bent along the spine (owner 2026-11-15: "more compact and folds
back on itself"): a centreline that turns back on itself inside a small box and climbs, so later
stretches pass over or under earlier ones (LOOP-BACK). See Spine.
Times use the bot's measured average speeds on The Slot (11-12.5 m/s); see budget().
Gear profiles model only the two speed puzzles the rules enforce (a shift-up gate, a collapse
sprint): with free_down, brake-to-enter isn't enforced (night report, finding 1).
"""
import json
import math
import pathlib
import random
import sys
from dataclasses import dataclass, field

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "qa/out/procgen/m2"

# Average speed along a route by tier (m/s), from the bot on The Slot (score card traces).
SPEED = {"shared": 11.0, "speed": 12.5, "safe": 10.0, "bside": 10.5}
TIERS_BRANCH = ["speed", "safe", "bside"]


SCALE = 1.8      # plan size against the first folded districts (150 m box)
V_SCALE = 2.4    # height: fold gaps and total climb


def budget(rng):
    """The district's size from the time it should take (benchmark: 30-55 s on its fastest line)."""
    # Owner 2026-11-16: "the scale is so small the maps are uninteresting and easy". SCALE grows
    # the plan (box, turns, legs, folds) and more than that the height (fold gaps, climb).
    t_fast = rng.uniform(36.0, 46.0) * SCALE
    return {"t_fast": t_fast, "len": 300.0 * SCALE, "width": 56.0, "y_lo": -18.0, "y_hi": 30.0,
            "box": 150.0 * SCALE, "turn_r": 24.0 * SCALE, "fold_gap": 12.0 * V_SCALE,
            "len_max": 520.0 * SCALE, "climb_max": 30.0 * V_SCALE}


# Spine-space scale for lanes in a folded district (the corridor version used 40 m sides), and
# how close in plan two stretches of spine must come to count as passing over each other.
LANE_K = 0.3
FOLD_NEAR = 26.0 * SCALE
WIN = int(60 * SCALE)   # along-spine window: passes closer than this are one fold
MIN_TURN_R = 8.0
SOCKET_LEN = 24.0    # routes leave and meet hubs fanned out along their sockets this far
LANE_SWITCH = False  # the first speed branch crossing over the bundle: off while the layout check is tuned
OCC_R = 2.0         # a route's swept half width for the clash check (runs are 3-3.8 m wide)
# Chance each turn reverses the way it loops. Low: a spiral (laps stack over each other). Higher:
# figure-eights, where the second pass crosses the first at an angle.
S_BEND = 0.4
# Share of districts with one designed drop skip (a fold the other way up). Off: on this spine
# every fold is about a lap apart, so a flipped fold skips half the district from several
# places at once (seeds 1, 2, 11 on 2026-11-15). A smaller, local skip is still to design.
DROP_SKIP_SHARE = 0.0


# Shape families (owner 2026-11-15: "more shape families, throw some downward spirals back in").
# legs: straight run before each turn (m); turn: degrees; r: turn radius as a multiple of turn_r;
# flip: chance a turn reverses the way it loops; alt: every turn reverses (switchbacks);
# folds: how many places it may pass over itself; down: the earlier pass goes on top, so this
# one is a descent you can drop through (its twist: drop skips are allowed here, and only here).
FAMILIES = {
    "ring":     dict(w=0.22, legs=(4, 22), turn=(60, 150), r=(1.0, 1.7), flip=0.1, folds=(2, 4)),
    "s":        dict(w=0.20, legs=(4, 22), turn=(70, 160), r=(1.0, 1.5), flip=0.55, folds=(2, 4)),
    # Switchback rows sit 28 m apart (x SCALE): each counts as passing beside the last and steps
    # up: cutting from row to row is a wall climb only reachable near 14 m/s (a hard skip).
    "zigzag":   dict(w=0.18, legs=(45, 80), turn=(178, 182), r=(0.58, 0.62), alt=True, folds=(2, 10), near=40.0, gap=6.0, climb=1.5),
    "blocky":   dict(w=0.22, legs=(12, 40), turn=(90, 90), r=(0.75, 0.8), flip=0.5, folds=(1, 4)),
    "spiral":   dict(w=0.18, legs=(0, 6), turn=(80, 140), r=(1.1, 1.4), flip=0.0, folds=(2, 10), down=True, climb=1.5),
}


for _f in FAMILIES.values():   # plan lengths grow with SCALE (zigzag's step stays a wall climb)
    _f["legs"] = tuple(v * SCALE for v in _f["legs"])
    if "near" in _f:
        _f["near"] *= SCALE


def pick_family(seed):
    rng = random.Random(f"{seed}:family")
    t = rng.random() * sum(f["w"] for f in FAMILIES.values())
    for k, f in FAMILIES.items():
        t -= f["w"]
        if t <= 0:
            return k
    return "ring"


class Spine:
    """The district's centreline in plan, with a height for each point. A turtle walks straight
    legs and tight turns of 90-200 deg, turning back toward the middle of a box so it folds back
    over itself; then heights are set so every place it passes over itself is fold_gap apart."""

    def __init__(self, rng, L, B, want_skip=False, family="ring"):
        self.ok = False
        self.family = family
        self.F = FAMILIES[family]
        for self.want_skip in ([True, False] if want_skip else [False]):
            for _ in range(80):
                if self._walk(rng, L + 40.0, B) and self._heights(rng, B):
                    self.ok = True
                    return

    def _walk(self, rng, L, B):
        box, R = B["box"], B["turn_r"]
        x, z, h = 0.0, 0.0, math.pi           # heading angle: direction (sin h, cos h); pi = toward -z
        P = [(x, z, h)]
        def step(dh):
            nonlocal x, z, h
            h += dh
            x += math.sin(h)
            z += math.cos(h)
            P.append((x, z, h))
        F = self.F
        s, first = 0.0, True
        sign = rng.choice([-1.0, 1.0])     # the way it loops; it reverses now and then
        r_spiral = rng.uniform(*F["r"]) * R
        while s < L:
            leg = rng.uniform(16.0, 28.0) if first and not F.get("alt") else rng.uniform(*F["legs"])
            first = False
            for _ in range(int(leg)):
                step(0.0)
            s += int(leg)
            if F.get("alt"):
                sign = -sign
            elif rng.random() < F.get("flip", 0.0):
                sign = -sign
            # Wandered toward the box's edge: loop back toward its middle (not switchbacks or a
            # spiral, whose shape already keeps them in).
            if not F.get("alt") and not F.get("down") and math.hypot(x, z + box / 2) > box * 0.32:
                to_c = math.atan2(-x, -box / 2 - z)
                sign = 1.0 if math.sin(to_c - h) > 0 else -1.0
            r = r_spiral * rng.uniform(0.95, 1.05) if F.get("down") else rng.uniform(*F["r"]) * R
            ang = math.radians(rng.uniform(*F["turn"]))
            n = int(ang * r)
            for _ in range(n):
                step(sign / r)
            s += n
        P = P[: int(L) + 1]
        xs, zs = [q[0] for q in P], [q[1] for q in P]
        if max(xs) - min(xs) > box or max(zs) - min(zs) > box:
            return False
        self.P = P
        return True

    def _heights(self, rng, B):
        """Heights along the spine. Wherever it passes over itself, the LATER pass goes on top
        (owner 2026-11-15: otherwise you just jump from the top to the bottom), fold_gap above; so
        dropping off anything takes you backwards. Districts chosen for it (DROP_SKIP_SHARE) get
        one deliberate drop skip instead (that one fold the other way up): a strategy to spot,
        not the norm. Two to five pass-overs before the exit: compact, not a tower of laps."""
        P, gap = self.P, self.F.get("gap", B["fold_gap"])
        near = self.F.get("near", FOLD_NEAR)
        n = len(P)
        folds = []
        for i in range(0, n, 3):
            for j in range(i + WIN, n, 3):
                if math.dist(P[i][:2], P[j][:2]) < near:
                    folds.append((i, j))
        clusters = []
        for i, j in folds:
            for c in clusters:
                if abs(i - c[0][0]) < WIN and abs(j - c[0][1]) < WIN:
                    c.append((i, j))
                    break
            else:
                clusters.append([(i, j)])
        lo, hi = self.F["folds"]
        if not lo <= sum(1 for c in clusters if c[0][1] < B["len_max"]) <= hi:
            return False
        m = 0.2
        amp, per, ph = rng.uniform(0.0, 3.0) * V_SCALE, rng.uniform(80.0, 160.0) * SCALE, rng.uniform(0, 6.28)
        base = [amp * (1 + math.sin(k / per * 6.28 + ph)) for k in range(n)]
        options = [None]
        if self.want_skip:
            # A skip worth spotting but not a teleport: it saves 60-260 m of the way (about a lap), not from the start.
            options = [ci for ci, c in enumerate(clusters) if c[0][0] >= 40 * SCALE and 60 * SCALE <= c[0][1] - c[0][0] <= 260 * SCALE
                       and c[0][1] < 0.85 * B["len_max"]]
            rng.shuffle(options)
        if self.F.get("down"):
            options = ["all"]
        for skip in options:
            Y = self._solve(n, clusters, skip, base, gap, m)
            if Y is not None and max(Y) - min(Y) <= B["climb_max"] * self.F.get("climb", 1.0):
                break
        else:
            return False
        y0 = Y[0]
        self.Y = [y - y0 for y in Y]
        self.folds = folds
        self.skip = None if skip in (None, "all") else clusters[skip][0]
        return True

    @staticmethod
    def _solve(n, clusters, skip, base, gap, m):
        """Difference constraints by relaxation (longest path): Y >= base everywhere, slopes no
        steeper than m, Y[top] >= Y[bottom] + gap at each fold. None if they can't all hold."""
        # The skip's fold and any fold right beside it go the other way up together (a fold split
        # into two clusters would otherwise contradict itself).
        flip = set()
        if skip == "all":
            flip = set(range(len(clusters)))
        elif skip is not None:
            i0, j0 = clusters[skip][0]
            flip = {ci for ci, c in enumerate(clusters) if abs(c[0][0] - i0) < 100 and abs(c[0][1] - j0) < 100}
        cons = []
        for ci, c in enumerate(clusters):
            for i, j in c:
                cons.append((j, i) if ci in flip else (i, j))
        Y = base[:]
        for _ in range(200):
            changed = False
            for lo, hi in cons:
                if Y[hi] < Y[lo] + gap - 1e-6:
                    Y[hi] = Y[lo] + gap
                    changed = True
            for k in range(1, n):
                if Y[k] < Y[k - 1] - m:
                    Y[k] = Y[k - 1] - m
                    changed = True
            for k in range(n - 2, -1, -1):
                if Y[k] < Y[k + 1] - m:
                    Y[k] = Y[k + 1] - m
                    changed = True
            if not changed:
                return Y
        return None

    def loopbacks_within(self, L):
        """Distinct places the spine (up to the exit, at L m) passes over itself."""
        seen = []
        for i, j in self.folds:
            if j > L:
                continue
            if not any(abs(i - a) < WIN and abs(j - b) < WIN for a, b in seen):
                seen.append((i, j))
        return len(seen)

    def curvature(self):
        """Heading change per metre along the spine, smoothed over 20 m (+ turns toward -x)."""
        if getattr(self, "_K", None) is None or len(self._K) != len(self.P):
            n = len(self.P)
            H = [q[2] for q in self.P]
            self._K = [(H[min(n - 1, i + 10)] - H[max(0, i - 10)]) / max(1, min(n - 1, i + 10) - max(0, i - 10)) for i in range(n)]
        return self._K

    def bend(self, x, y, z):
        """Spine space (x across, y, z = -progress) to the world. A lane on the inside of a turn
        is pulled in so its own radius stays MIN_TURN_R or more (the envelope: 8 m is what a
        runner at 11 m/s holds without losing speed); outside lanes are left alone."""
        s = -z
        n = len(self.P)
        i = max(0, min(n - 2, int(math.floor(s))))
        k = self.curvature()[i]
        if abs(k) > 1e-4:
            sg = 1.0 if k > 0 else -1.0
            if 1.0 / abs(k) + x * sg < MIN_TURN_R:
                x = sg * (MIN_TURN_R - 1.0 / abs(k))
        f = s - i
        (x0, z0, h0), (x1, z1, h1) = self.P[i], self.P[i + 1]
        cx, cz = x0 + (x1 - x0) * f, z0 + (z1 - z0) * f
        h = h0 + (h1 - h0) * f
        Y = self.Y[i] + (self.Y[i + 1] - self.Y[i]) * max(0.0, min(1.0, f))
        # Right of the heading (sin h, cos h) is (-cos h, sin h): at h = pi that's +x, as before.
        return (cx - math.cos(h) * x, y + Y, cz + math.sin(h) * x)


def _lerp_knots(K, Y, i):
    for q in range(len(K) - 1):
        if K[q] <= i <= K[q + 1]:
            f = (i - K[q]) / max(1, K[q + 1] - K[q])
            return Y[q] + (Y[q + 1] - Y[q]) * f
    return Y[-1]


@dataclass
class Hub:
    id: str
    kind: str
    p: float = 0.0
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


@dataclass
class Edge:
    id: str
    a: str
    b: str
    tier: str
    tags: list = field(default_factory=list)
    t: float = 0.0
    line: list = field(default_factory=list)
    cross: str = ""
    lane: float = 0.0
    y_band: float = 0.0
    wob: float = 4.0
    phase: float = 1.0
    chord: str = ""        # "over" / "under": leaves the bundle, straight across the spine's curve


class District:
    def __init__(self, seed):
        self.seed = seed
        self.rng_g = random.Random(f"{seed}:graph")
        self.rng_l = random.Random(f"{seed}:layout")
        self.B = budget(random.Random(f"{seed}:budget"))
        self.hubs, self.edges = {}, {}
        self._n = 0
        self.log = []

    # ---- the graph ------------------------------------------------------------------------------

    def hub(self, kind):
        self._n += 1
        h = Hub(f"h{self._n}", kind)
        self.hubs[h.id] = h
        return h

    def edge(self, a, b, tier, tags=()):
        self._n += 1
        e = Edge(f"e{self._n}", a, b, tier, list(tags))
        self.edges[e.id] = e
        return e

    def out(self, h):
        return [e for e in self.edges.values() if e.a == h]

    def inn(self, h):
        return [e for e in self.edges.values() if e.b == h]

    def paths(self, h=None, limit=64):
        h = h or "entry"
        if h == "exit":
            return [[]]
        res = []
        for e in self.out(h):
            for rest in self.paths(e.b, limit):
                res.append([e.id] + rest)
                if len(res) >= limit:
                    return res
        return res

    def subdivide(self, e, kind):
        """Put a hub on an edge: u -> w -> v (a place for later splits)."""
        w = self.hub(kind)
        self.edges.pop(e.id)
        self.edge(e.a, w.id, e.tier, e.tags)
        self.edge(w.id, e.b, e.tier, e.tags)
        self.log.append(f"SUBDIVIDE {e.id} at {w.id} ({kind})")
        return w

    def diamond(self, e, tier):
        """SPLIT: a second way between the same two hubs, of another tier (splits at e.a, rejoins at e.b)."""
        f = self.edge(e.a, e.b, tier, ["branch"])
        if e.tier == "shared":
            e.tier = self.rng_g.choice([t for t in TIERS_BRANCH if t != tier])
        self.log.append(f"SPLIT {e.id} -> {f.id} ({e.tier} / {tier})")
        return f

    def build_graph(self):
        """Like The Slot, with the choices drawn: the entry splits two or three ways (speed / safe /
        B-side) into a first rejoin; the safe branch splits again inside itself (nesting); then one
        or two more splits on the way to the exit. Paths are kept between 6 and 10."""
        rng = self.rng_g
        E, X = Hub("entry", "entry"), Hub("exit", "exit")
        self.hubs = {"entry": E, "exit": X}
        e = self.edge("entry", "exit", "shared")
        n_spine = rng.choice([1, 2])
        spine = [e]
        for _ in range(n_spine):
            w = self.subdivide(spine[-1], rng.choice(["court", "terrace", "jumble"]))
            spine = [ed for ed in self.edges.values()]
            spine.sort(key=lambda ed: 0 if ed.a == "entry" else 1 if ed.b != "exit" else 2)
        first = next(ed for ed in self.edges.values() if ed.a == "entry")
        first.tier = "safe"
        sp = self.diamond(first, "speed")
        if LANE_SWITCH:
            sp.tags.append("lane_switch")      # it crosses over the safe branch (OVER/UNDER)
        if rng.random() < 0.65:
            self.diamond(first, "bside").tags.append("blind_drop")
        # NEST: a hub inside the safe branch, splitting again before the branch rejoins.
        w = self.subdivide(first, "court")
        self.hubs[w.id].lane_of = first.id
        inner = self.out(w.id)[0]
        inner.tier = "safe"
        self.diamond(inner, rng.choice(["speed", "bside"]))
        # Later spine edges: one or two more splits.
        later = [ed for ed in self.edges.values() if ed.tier == "shared"]
        rng.shuffle(later)
        for ed in later:
            if len(self.paths()) * 2 > 10:
                break
            ed.tier = "safe"
            self.diamond(ed, rng.choice(["speed", "speed", "bside"]))
        # SHORTCUT: a gear-gated skip over a hub, if the paths allow it.
        if len(self.paths()) < 9:
            sk = [(e1, e2) for e1 in self.edges.values() for e2 in self.edges.values()
                  if e1.b == e2.a and e1.a != "entry" and e2.b != e1.a and e1.tier == "safe" and e2.tier in ("safe", "shared")]
            if sk:
                e1, e2 = rng.choice(sk)
                s = self.edge(e1.a, e2.b, "speed", ["shortcut", "shift_up_gate"])
                self.log.append(f"SHORTCUT {s.id} {e1.a} -> {e2.b} (gear gate)")
        for ed in self.edges.values():
            if ed.tier == "speed" and not ({"shift_up_gate", "wallrun_chain", "upper_beam"} & set(ed.tags)):
                ed.tags.append(rng.choice(["wallrun_chain", "shift_up_gate", "upper_beam"]))
            if ed.tier == "bside":
                ed.tags.append("collapse_sprint")
            if ed.tier == "safe":
                ed.tags.append(rng.choice(["climb_chain", "gear_bridge", "drop_slope"]))
        self.log.append(f"{len(self.paths())} paths")
        return self

    # ---- layout ---------------------------------------------------------------------------------

    def depth(self):
        """Progress of each hub: its longest-path depth from the entry, normalised."""
        order = {"entry": 0}
        changed = True
        while changed:
            changed = False
            for e in self.edges.values():
                if e.a in order and order.get(e.b, -1) < order[e.a] + 1:
                    order[e.b] = order[e.a] + 1
                    changed = True
        top = order["exit"]
        return {h: order[h] / top for h in order}

    def lanes(self):
        """Slots across and up: every edge gets a lane (x) and a height (y) in spine space. Edges
        that run alongside each other (overlapping progress) must differ by 8 m across or 5 m up,
        so in a folded district siblings stack as well as spread. Each tier prefers its own slot
        (speed high on one side, B-side low on the other, safe in the middle); greedy, longest
        edges first."""
        rng = self.rng_l
        side = rng.choice([-1.0, 1.0])
        d = self.depth()
        # Side by side, not stacked: stacked lanes get squeezed as both grade toward a hub, and
        # their height adds to a fold's (the over/under comes from the folds and bridges).
        pref = {"speed": (side * 12.0, 3.0), "safe": (0.0, 0.0), "bside": (-side * 12.0, -3.0), "shared": (0.0, 0.0)}
        lats = [-24.0, -16.0, -8.0, 0.0, 8.0, 16.0, 24.0]   # 8 m apart, all of them
        hub_y = {h: self.hubs[h].y for h in self.hubs}
        ys = [-3.0, 0.0, 3.0]
        placed = []
        order = sorted(self.edges.values(), key=lambda e: -(d[e.b] - d[e.a]) - (1 if e.tier == "shared" else 0))
        for e in order:
            e.wob = 1.0 if e.tier == "speed" else 2.0
            e.phase = rng.choice([-1.0, 1.0])
            p0, p1 = d[e.a], d[e.b]
            if e.tier == "shared":
                e.lane, e.y_band = 0.0, rng.uniform(-1.0, 2.0)
                placed.append((p0, p1, e.lane, e.y_band))
                continue
            px, py = pref[e.tier]
            best = None
            for lx in lats:
                for yy in ys:
                    if any(min(p1, q1) - max(p0, q0) > 0.02 and abs(lx - qx) < 8.0
                           for q0, q1, qx, qy in placed):
                        continue
                    # A hub this edge passes but doesn't use is an obstacle: its pad and the runs
                    # fanning into it. Pass it 18 m out or 5 m above or below.
                    if any(p0 + 0.02 < d[h] < p1 - 0.02 and h not in (e.a, e.b) and abs(lx) < 18.0 and abs(yy - hy) < 5.0
                           for h, hy in hub_y.items()):
                        continue
                    cost = abs(lx - px) / 7.0 + abs(yy - py) / 4.0 + (3.0 if yy * py < 0 else 0.0)
                    if best is None or cost < best[0]:
                        best = (cost, lx, yy)
            if best is None:
                best = (0, px, py)
                self.log.append(f"no free lane for {e.id}: fell back to its preferred one")
            e.lane = best[1] + rng.uniform(-1.0, 1.0)
            e.y_band = best[2] + rng.uniform(-0.5, 0.5)
            placed.append((p0, p1, e.lane, e.y_band))
        return self

    def place_hubs(self):
        rng = self.rng_l
        B = self.B
        d = self.depth()
        for hid, h in self.hubs.items():
            h.p = d.get(hid, 0.5)
            jit = rng.uniform(-6, 6) if 0 < h.p < 1 else 0.0
            h.z = -h.p * B["len"] + jit
            if hid == "entry":
                h.x, h.y, h.z = 0.0, 0.0, 0.0
            elif hid == "exit":
                h.x, h.y = rng.uniform(-3, 3), 4.0
            elif getattr(h, "lane_of", None):
                ins = self.inn(hid)
                h.x = ins[0].lane if ins else 0.0
                h.y = ins[0].y_band if ins else 0.0
            else:
                h.x = rng.uniform(-4, 4)
                h.y = rng.uniform(-1, 3)

    def sockets(self):
        """At a split, each way out leaves straight along its own heading for 15 m: headings spread
        70 deg or more apart (benchmark: branches diverge 45+ deg), ordered by lane."""
        out = {}
        for hid in self.hubs:
            # Ways out, and (owner 2026-11-15, no lips at hubs) ways in: siblings arriving at a hub
            # come in fanned out the same way instead of overlapping at different heights.
            for key, es in ((lambda e: e.id, self.out(hid)), (lambda e: ("in", e.id), self.inn(hid))):
                es = sorted(es, key=lambda e: e.lane)
                if len(es) < 2:
                    for e in es:
                        out[key(e)] = 0.0
                    continue
                spread = [-38.0, 38.0] if len(es) == 2 else [-60.0, 0.0, 60.0] if len(es) == 3 else [-66.0, -22.0, 22.0, 66.0]
                for e, ang in zip(es, spread + [0.0] * len(es)):
                    out[key(e)] = math.radians(ang)
        return out

    def route_lines(self):
        B = self.B
        sock = self.sockets()
        self.pick_chords()
        for e in self.edges.values():
            if e.chord:
                continue
            a, b = self.hubs[e.a], self.hubs[e.b]
            lane0 = lane1 = e.lane
            if "lane_switch" in e.tags:
                lane0, lane1 = e.lane, -e.lane * 0.9   # over to the other side, above the middle branch
            ymid = e.y_band if e.tier != "shared" else (a.y + b.y) / 2
            dz = b.z - a.z
            span = abs(dz)
            ang = sock.get(e.id, 0.0)
            # Out of hub a straight along its socket (heading measured from -z, + toward +x).
            pts = [(a.x, a.y, a.z)]
            # Fanned out along its socket for SOCKET_LEN m, at the hub's height (grade_line keeps it
            # flat to HUB_FLAT): siblings are clear of each other sideways before their heights part.
            for r in (6.0, 14.0, SOCKET_LEN):
                pts.append((a.x + math.sin(ang) * r, a.y, a.z - math.cos(ang) * r))
            # Along the lane, weaving by the edge's own amount.
            k0 = min(0.45, max(0.22, (SOCKET_LEN + 8.0) / max(span, 1.0)))
            n = max(1, int(span / 22))
            for k in range(n + 1):
                f = k0 + (1 - 2 * k0) * (k / max(n, 1))
                # A lane switch crosses over the others only in the middle third, once it's up.
                u = min(1.0, max(0.0, (f - 0.35) / 0.3)) if lane0 != lane1 else 0.0
                lane = lane0 + (lane1 - lane0) * u
                wob = e.wob * e.phase * (1 if k % 2 else -1)
                pts.append((lane + wob, ymid, a.z + dz * f))
            # Into hub b along its arrival socket (mirroring the way out of a), at b's height by 6 m.
            ain = sock.get(("in", e.id), 0.0)
            for r in (SOCKET_LEN, 14.0, 6.0):
                pts.append((b.x + math.sin(ain) * r, b.y, b.z + math.cos(ain) * r))
            pts.append((b.x, b.y, b.z))
            pts = [(max(-B["width"] / 2 + 4, min(B["width"] / 2 - 4, x)), y, z) for x, y, z in pts]
            e.sline = spline(pts)
            A, Bw = self.world(a), self.world(b)
            e.line = grade_line(ease_turns([self.spine.bend(*q) for q in e.sline]), A[1], Bw[1], (A[0], A[2]), (Bw[0], Bw[2]))
            if "lane_switch" in e.tags:
                e.cross = "lane"
            e.t = length(e.line) / SPEED[e.tier] * (0.9 if "shortcut" in e.tags else 1.0)
        for e in self.edges.values():
            if e.chord and not self.chord_line(e):
                self._chord_failed = getattr(self, "_chord_failed", set()) | {e.id}
                self.route_lines()      # it didn't fit: back into the bundle
                return

    def pick_chords(self):
        """Branches that leave the bundle (owner 2026-11-15): where the spine goes a long way
        round between a branch's two hubs (1.5x the straight distance or more), a speed branch
        may cut straight across on a bridge over everything ("over"), a B-side under it
        ("under"). At most one of each per district; each kept with a chance, per edge."""
        failed = getattr(self, "_chord_failed", set())
        taken = set()
        for e in sorted(self.edges.values(), key=lambda e: e.id):
            e.chord = ""
            if e.tier not in ("speed", "bside") or e.tier in taken or "shortcut" in e.tags or e.id in failed:
                continue
            A, Bw = self.world(self.hubs[e.a]), self.world(self.hubs[e.b])
            straight = math.dist((A[0], A[2]), (Bw[0], Bw[2]))
            arc = abs(self.hubs[e.b].z - self.hubs[e.a].z)
            # A real cut, not a teleport: the curve is 1.4-2.6x the straight line.
            if straight < 35.0 or not 1.4 <= arc / straight <= 2.6:
                continue
            if random.Random(f"{self.seed}:chord:{e.id}").random() < 0.85:
                e.chord = "over" if e.tier == "speed" else "under"
                taken.add(e.tier)

    def chord_line(self, e):
        """A straight-ish line hub to hub in the world, at a height clear of every other route it
        crosses (7 m over the highest, or under the lowest), with ramps no steeper than 1 in 2.5.
        False if it can't."""
        a, b = self.hubs[e.a], self.hubs[e.b]
        A, Bw = self.world(a), self.world(b)
        dx, dz = Bw[0] - A[0], Bw[2] - A[2]
        L = math.hypot(dx, dz)
        ux, uz = dx / L, dz / L
        px, pz = -uz, ux
        bow = random.Random(f"{self.seed}:bow:{e.id}").uniform(-0.12, 0.12) * L
        plan = lambda f: (A[0] + dx * f + px * bow * math.sin(math.pi * f), A[2] + dz * f + pz * bow * math.sin(math.pi * f))
        # What it crosses in its middle stretch (ends are inside hub merge zones).
        crossed = []
        for o in self.edges.values():
            if o is e or o.chord:
                continue
            for q in o.line[::2]:
                for k in range(26):
                    f = 0.3 + 0.4 * k / 25
                    x, z = plan(f)
                    if abs(q[0] - x) < 9 and abs(q[2] - z) < 9 and math.dist((q[0], q[2]), (x, z)) < 9.0:
                        crossed.append(q[1])
                        break
        if e.chord == "over":
            ymid = max([A[1], Bw[1]] + [y + 7.0 for y in crossed])
        else:
            ymid = min([A[1], Bw[1]] + [y - 7.0 for y in crossed])
        ramp = 0.3 * L
        if max(abs(ymid - A[1]), abs(ymid - Bw[1])) > ramp / 2.5 + 0.01:
            return False
        pts = []
        for k in range(11):
            f = k / 10
            x, z = plan(f)
            if f < 0.3:
                y = A[1] + (ymid - A[1]) * (f / 0.3)
            elif f > 0.7:
                y = Bw[1] + (ymid - Bw[1]) * ((1 - f) / 0.3)
            else:
                y = ymid
            pts.append((x, y, z))
        e.line = grade_line(spline(pts), A[1], Bw[1], (A[0], A[2]), (Bw[0], Bw[2]))
        pa, pb = -a.z, -b.z
        n = len(e.line)
        e.sline = [(0.0, q[1], -(pa + (pb - pa) * i / max(1, n - 1))) for i, q in enumerate(e.line)]
        e.cross = e.chord
        e.t = length(e.line) / SPEED[e.tier]
        return True

    def route_time(self, p):
        return sum(self.edges[i].t for i in p)

    def fit_times(self):
        """Weave each edge so the speed line is the fastest route and the safe line takes 15-30%
        longer (target 22%); other routes fall between. Bounded passes."""
        rng = self.rng_l
        target = rng.uniform(0.18, 0.26)
        for _ in range(40):
            paths = self.paths()
            tier = lambda p: {self.edges[i].tier for i in p}
            speed_p = [p for p in paths if tier(p) <= {"shared", "speed"}]
            safe_p = [p for p in paths if tier(p) <= {"shared", "safe"}]
            if not speed_p or not safe_p:
                return
            ts = min(self.route_time(p) for p in speed_p)
            tsafe = min(self.route_time(p) for p in safe_p)
            gain = (tsafe - ts) / tsafe
            changed = False
            # Anything (but the speed line) faster than it: lengthen its non-speed edges.
            for p in paths:
                if p in speed_p:
                    continue
                if self.route_time(p) < ts * 1.04:
                    for i in p:
                        e = self.edges[i]
                        if e.tier not in ("speed", "shared"):
                            e.wob = min(e.wob + 1.0, 3.5)
                            changed = True
            if gain < target - 0.03:
                for i in min(safe_p, key=self.route_time):
                    if self.edges[i].tier == "safe":
                        self.edges[i].wob = min(self.edges[i].wob + 1.0, 3.5)
                        changed = True
            elif gain > target + 0.03:
                for i in min(safe_p, key=self.route_time):
                    if self.edges[i].tier == "safe":
                        self.edges[i].wob = max(self.edges[i].wob - 1.5, 0.0)
                        changed = True
            if not changed:
                return
            self.route_lines()

    def occupancy(self):
        """Each route's swept volume on a 1 m grid: a disc OCC_R across (the built run's half width
        and a margin) from 1 m under to 3 m over the line. Two edges may share space only near a
        hub they BOTH meet (siblings converging); anything else crossing near a hub clashes too."""
        owner = {}
        clashes = []
        disc = [(dx, dz) for dx in range(-3, 4) for dz in range(-3, 4) if dx * dx + dz * dz <= OCC_R * OCC_R]
        for e in self.edges.values():
            ends = {e.a: self.world(self.hubs[e.a]), e.b: self.world(self.hubs[e.b])}
            cells = {}
            for (x, y, z) in e.line[::2]:
                near = frozenset(h for h, w in ends.items() if math.dist((x, z), (w[0], w[2])) < SOCKET_LEN + 8.0)
                for dx, dz in disc:
                    for dy in (-1, 0, 1, 2, 3):
                        c = (round(x + dx), round(y + dy), round(z + dz))
                        cells[c] = cells.get(c, frozenset()) | near
            for c, near in cells.items():
                for (o, onear) in owner.get(c, []):
                    if o != e.id and not (near & onear):
                        clashes.append((o, e.id, c))
                owner.setdefault(c, []).append((e.id, near))
        pairs = {}
        for a, b, c in clashes:
            pairs.setdefault(tuple(sorted((a, b))), c)
        return pairs

    def drop_skips(self):
        """Places where you can get onto a route 30 m+ further along without running the way.
        Owner 2026-11-15: a skip is fine if it isn't easy. Each is (from, to, height, kind, easy):
          drop:  4-40 m down, within the measured running jump for that drop less 1 m
                 (data/procgen/envelope.json, 12 m/s); easy if inside 60% of that reach;
          climb: up to 6.5 m up and within 3 m; easy if 2.1 m or less (a step or a mantle),
                 hard above (a wall climb at speed: 6.4 m needs 14 m/s, envelope)."""
        reach = _jump_reach()
        cell = 5.0
        grid = {}
        for e in self.edges.values():
            for (x, y, z), q in list(zip(e.line, e.sline))[::2]:
                grid.setdefault((int(x // cell), int(z // cell)), []).append((x, y, z, -q[2]))
        R = int(math.ceil(reach(40.0) / cell))
        found = []
        for (gx, gz), pts in grid.items():
            near = [p for dx in range(-R, R + 1) for dz in range(-R, R + 1) for p in grid.get((gx + dx, gz + dz), [])]
            for u in pts:
                for d in near:
                    if d[3] - u[3] <= 30.0:
                        continue
                    h = u[1] - d[1]
                    pd = math.dist((u[0], u[2]), (d[0], d[2]))
                    hit = None
                    if 4.0 < h < 40.0 and pd < reach(h) - 1.0:
                        hit = ("drop", pd < 0.6 * reach(h))
                    elif -6.5 < h <= 4.0 and pd < 3.0:
                        hit = ("climb", h > -2.1)
                    if not hit:
                        continue
                    same = [f for f in found if abs(u[3] - f[0]) < 40 and abs(d[3] - f[1]) < 40]
                    if not same:
                        found.append([u[3], d[3], h, hit[0], hit[1]])
                    elif hit[1] and not same[0][4]:
                        same[0][2:] = [h, hit[0], True]   # the easiest way across is what counts
        return [tuple(f) for f in found]

    def world(self, h):
        return self.spine.bend(h.x, h.y, h.z)

    def generate(self, tries=40):
        base = self.seed
        for attempt in range(tries):
            self.__init__(base)
            self._chord_failed = set()
            if attempt:
                self.rng_g = random.Random(f"{base}:graph:{attempt}")
                self.rng_l = random.Random(f"{base}:layout:{attempt}")
            self.build_graph()
            want_skip = random.Random(f"{base}:skip").random() < DROP_SKIP_SHARE
            self.family = pick_family(base)
            self.spine = Spine(random.Random(f"{base}:spine:{attempt}"), 560.0 * SCALE, self.B, want_skip, self.family)
            if not self.spine.ok:
                self.log.append(f"attempt {attempt + 1}: no spine fits the box")
                continue
            self.lanes()
            self.place_hubs()
            self.route_lines()
            # The time budget: scale the district's length so its fastest line takes t_fast.
            for _ in range(3):
                self.fit_times()
                fastest = min(sum(self.edges[i].t for i in p) for p in self.paths())
                k = self.B["t_fast"] / fastest
                self.B["len"] = max(160.0 * SCALE, min(520.0 * SCALE, self.B["len"] * k))
                self.place_hubs()
                self.route_lines()
            self.fit_times()
            clashes = self.occupancy()
            all_skips = self.drop_skips()
            skips = [f for f in all_skips if f[4]]       # only easy skips count against a layout
            allowed = 1 if self.spine.skip is not None and self.spine.skip[1] < self.B["len"] else 0
            if FAMILIES[self.family].get("down"):
                allowed = 99   # the spiral's twist: drop through it
            if not clashes and len(skips) > allowed:
                self.log.append(f"attempt {attempt + 1}: {len(skips)} drop skips (allowed {allowed}), e.g. {[(round(f[0]), round(f[1]), f[3]) for f in skips[:3]]}")
                continue
            self.skips = all_skips
            lb = self.spine.loopbacks_within(self.B["len"])
            if not clashes and lb < FAMILIES[self.family]["folds"][0]:
                self.log.append(f"attempt {attempt + 1}: folds back only {lb}x")
                continue
            if not clashes:
                self.log.append(f"loop-backs {lb}")
                self.log.append(f"layout ok on attempt {attempt + 1} (length {self.B['len']:.0f} m)")
                return True
            self.log.append(f"attempt {attempt + 1}: {len(clashes)} clashing pairs, e.g. {list(clashes)[:3]}")
        return False

    # ---- output ---------------------------------------------------------------------------------

    def routes(self):
        out = {}
        for k, p in enumerate(self.paths()):
            pts, t, tiers = [], 0.0, []
            for eid in p:
                e = self.edges[eid]
                pts += e.line if not pts else e.line[1:]
                t += e.t
                tiers.append(e.tier)
            kind = "speed" if all(x in ("shared", "speed") for x in tiers) else \
                   "bside" if "bside" in tiers else "safe" if all(x in ("shared", "safe") for x in tiers) else "mixed"
            out[f"r{k + 1}"] = {"edges": p, "tier": kind, "secs": round(t, 1), "line": pts}
        return out

    def to_json(self):
        return {
            "seed": self.seed, "budget": self.B, "log": self.log,
            "hubs": {h.id: dict(kind=h.kind, p=round(-h.z, 1), **dict(zip("xyz", (round(v, 2) for v in self.world(h))))) for h in self.hubs.values()},
            "spine": [[round(q[0], 1), round(self.spine.Y[i], 1), round(q[1], 1)] for i, q in enumerate(self.spine.P[: int(self.B["len"]) + 8])],
            "loopbacks": self.spine.loopbacks_within(self.B["len"]),
            "family": self.family,
            "designed_skip": self.spine.skip is not None,
            "drop_skips": [{"from": round(a), "to": round(b), "drop": round(h, 1), "kind": k, "easy": e}
                           for a, b, h, k, e in getattr(self, "skips", [])],
            "edges": {e.id: {"a": e.a, "b": e.b, "tier": e.tier, "tags": e.tags, "secs": round(e.t, 1), "cross": e.cross,
                             "line": [[round(v, 2) for v in p] for p in e.line],
                             "prog": [round(-q[2], 1) for q in e.sline]} for e in self.edges.values()},
            "routes": {k: {kk: (vv if kk != "line" else [[round(v, 2) for v in p] for p in vv]) for kk, vv in r.items()}
                       for k, r in self.routes().items()},
        }


_REACH = None


def _jump_reach():
    """Horizontal reach of a running jump at 12 m/s by how far below you land, from the envelope."""
    global _REACH
    if _REACH is None:
        env = json.loads((ROOT / "data/procgen/envelope.json").read_text())
        traj = env["jumps"]["kinds"]["jump"]["12.0"]["traj"]
        def reach(h):
            for (d0, y0), (d1, y1) in zip(traj, traj[1:]):
                if y0 >= -h >= y1 and d1 > d0:
                    return d0 + (d1 - d0) * ((y0 + h) / max(1e-6, y0 - y1))
            return traj[-1][0]
        _REACH = reach
    return _REACH


GRADE = 0.25        # no route steeper than 1 in 4 (the greybox builds exactly these heights)
HUB_FLAT = 18.0
PAD_MIN = 14.0      # a run is at its hub's height at least this far out (the greybox pad is 12 m)     # routes are flat at their hub's height this far out (one level floor at a hub)


def grade_line(line, ya, yb, a_xz, b_xz, grade=GRADE, flat=HUB_FLAT):
    """A route's heights made buildable: flat at each hub's height within `flat` of it, and between
    no steeper than `grade` (each point bounded by both ends, then neighbours evened); where the
    hubs are further apart in height than that allows, an even ramp between the flats (shrunk
    if need be)."""
    L = [list(q) for q in line]
    n = len(L)
    S = [0.0]
    for i in range(1, n):
        S.append(S[-1] + math.dist((L[i][0], L[i][2]), (L[i - 1][0], L[i - 1][2])))
    fa = next((i for i in range(n) if math.dist((L[i][0], L[i][2]), a_xz) >= flat), 0)
    fb = next((i for i in range(n - 1, -1, -1) if math.dist((L[i][0], L[i][2]), b_xz) >= flat), n - 1)
    need = abs(yb - ya) / grade + 2.0
    # Never shrink a flat inside PAD_MIN of its hub: a run meets a pad at the pad's height.
    fa_min = next((i for i in range(n) if math.dist((L[i][0], L[i][2]), a_xz) >= PAD_MIN), 0)
    fb_max = next((i for i in range(n - 1, -1, -1) if math.dist((L[i][0], L[i][2]), b_xz) >= PAD_MIN), n - 1)
    while fb > fa and S[fb] - S[fa] < need and (fa > fa_min or fb < fb_max):
        if fa > fa_min and (S[fa] >= S[-1] - S[fb] or fb >= fb_max):
            fa -= 1
        elif fb < fb_max:
            fb += 1
        else:
            break
    if fb <= fa:
        fa, fb = 0, n - 1
    for i in range(n):
        if i <= fa:
            L[i][1] = ya
        elif i >= fb:
            L[i][1] = yb
    sa, sb = S[fa], S[fb]
    if abs(yb - ya) > grade * (sb - sa):
        for i in range(fa + 1, fb):
            L[i][1] = ya + (yb - ya) * (S[i] - sa) / max(1e-6, sb - sa)
    else:
        for i in range(fa + 1, fb):
            lo = max(ya - grade * (S[i] - sa), yb - grade * (sb - S[i]))
            hi = min(ya + grade * (S[i] - sa), yb + grade * (sb - S[i]))
            L[i][1] = min(max(L[i][1], lo), hi)
        for _ in range(4):
            for i in list(range(fa + 1, fb)) + list(range(fb - 1, fa, -1)):
                for j in (i - 1, i + 1):
                    lim = grade * abs(S[i] - S[j])
                    L[i][1] = min(max(L[i][1], L[j][1] - lim), L[j][1] + lim)
    return [tuple(q) for q in L]


def _radius(a, b, c):
    A = math.dist((a[0], a[2]), (b[0], b[2]))
    B = math.dist((b[0], b[2]), (c[0], c[2]))
    C = math.dist((a[0], a[2]), (c[0], c[2]))
    area = abs((b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])) / 2
    return A * B * C / (4 * area) if area > 1e-9 else 1e9


def ease_turns(line, r_min=MIN_TURN_R, keep=16, passes=60):
    """Smooth a route's plan wherever it turns tighter than r_min (a lane weaving on the inside
    of a spine turn, a socket meeting the lane), leaving `keep` points at each end (the hubs)."""
    L = [list(q) for q in line]
    n = len(L)
    for _ in range(passes):
        bad = [i for i in range(max(3, keep), n - max(3, keep)) if _radius(L[i - 3], L[i], L[i + 3]) < r_min]
        if not bad:
            break
        for i in bad:
            for j in range(i - 2, i + 3):
                if keep <= j < n - keep:
                    for c in (0, 2):
                        L[j][c] += 0.5 * ((L[j - 1][c] + L[j + 1][c]) / 2 - L[j][c])
    return [tuple(q) for q in L]


def spline(pts, step=1.0):
    """Catmull-Rom through pts, sampled about every `step` m."""
    out = []
    P = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        n = max(2, int(math.dist(p1, p2) / step))
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[c] + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2
                                    + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3) for c in range(3)))
    out.append(pts[-1])
    return out


def length(line):
    return sum(math.dist(a, b) for a, b in zip(line, line[1:]))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    seeds = [int(s) for s in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    for s in seeds:
        d = District(s)
        ok = d.generate()
        if not hasattr(d.spine, "Y"):
            print(f"seed {s}: REJECTED (no spine fitted the box)")
            (OUT / f"seed_{s}.json").unlink(missing_ok=True)
            continue
        j = d.to_json()
        j["ok"] = ok
        (OUT / f"seed_{s}.json").write_text(json.dumps(j))
        R = j["routes"]
        print(f"seed {s}: {'ok ' if ok else 'REJECTED'} hubs {len(j['hubs'])} edges {len(j['edges'])} routes {len(R)} "
              f"times {sorted(r['secs'] for r in R.values())}")


if __name__ == "__main__":
    main()
