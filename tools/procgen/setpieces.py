"""Gear Beats: moving gear set pieces stamped into the city-first generator (docs/GEAR_BEATS.md,
docs/GEAR_KIT.md). Owner: "B has some really good potential if used well and semi frequently ...
take our current procedural gen and incorporate these set pieces to make the game feel gear
shift centric"; "add as many as u can, don't limit urself"; "im worried set pieces will feel samey".

A piece is a morph (gear_rules "city": a solid body with a pose per gear, scripts/dims/gear_rules.gd)
placed where the main line takes a slow way round, so that turning to the piece's gear opens a
faster line. city.make(seed, pieces=True) calls stamp_pieces() after design_gear; with the flag
off nothing here runs.

THE REGISTRY. Each kind is one module in tools/procgen/pieces/<kind>.py, decorated @register:
    class Reach(Kind):
        kind = "reach"; variants = ("slide", ...); motion = {...}; space = {...}
        def fit(self, ctx, i, j): -> [candidate piece dicts] for main stops i -> j
        def fixtures(self): -> [(name, fixture ctx, i, j, expect)] for test_setpieces.py
A builder adds a kind by adding one file (no edits here): stamp_pieces picks from every
registered kind under the pacing and variety rules below. Helpers for fits live here
(slab poses, mass and clearance tests, timing) so kinds stay short.

A candidate piece (dict):
    kind, variant, moment ("run-up" | "mid-jump" | "wall-run"), motion, space
    i, j                 stops on the line it was fit on (A = stop i's surface, B = stop j's)
    A, B, n, lat         surface ids, travel direction, lateral line
    active, arrival      the gear the piece asks for / the gear a runner holds arriving (auto_up)
    morphs               [{id, size, surface, poses: {"0": {pos, rot}, "1": .., "2": ..}}] (all three)
    boxes                {"0": [aabb..], "1": .., "2": .., "sweep": [..], "housing": [..]}
    housed, active_boxes aabbs of the inactive poses / of the active pose (for the tests)
    housings             [aabb] ordinary concrete masses the piece needs (piers, corbels)
    extra_masses         [(Rect, [(y0, y1)])] for Graph._masses: every pose, sweep and housing
    wps                  [[x, y, z, {flags}]] line-up -> exit (gear flags in; piece:k added on stamp)
    rests                [(y, aabb of the lip it rests on)] for the active pose's rest test
    exit                 (sid, (x, z), v, (nx, nz))
    t_piece              s from stop i's landing to the exit, on the fast line
    lineup, ghost        (x, y, z) eye-level line-up point and the ghost's centre
    hero                 a size score (m2 of moving structure)
    intent               {entry, decision, hero}
"""
import importlib
import math
import os
import pathlib
import pkgutil

import city as C

GEARS = (0, 1, 2)
SLOT_TYPES = ("gap", "face", "interior", "drop")
BACK_MAX = 3          # stops back a line-up may sit (the line straight along the piece all the way)
MORPH_TIME = 0.25
SHIFT_V = [0.0, C.MINS[1] + 0.05, C.MINS[2] + 0.05]   # the route bot upshifts at band_min + 0.05
EYE = 1.7
BODY = 1.9            # a runner's height, for clearance
# The line-up: the gear flag sits this far before the piece (the bot shifts as soon as it steers
# at it, so the real lead is longer). The plan asked max(10 m, 0.6 s x v) and a 12 m straight; the
# 81xx probe found almost no sites at that (docs/GEAR_BEATS.md, checkpoint 2): 8 m / 0.55 s keeps
# the shift and the 0.25 s morph done well before the lip (about 5 m at 14 m/s).
LEAD_MIN = 10.0
LEAD_S = 0.6
SAVE_MIN = 1.0        # s a piece's line saves on the plan, over the whole line (Ctx.finish; the bot's measure is the real test)
# Measured / planned saving per kind (the route bot on fixtures and cities, measure_pieces): the
# picker ranks and filters on the planned saving times this (1.0 where unmeasured).
SAVE_CAL = {"reach": 1.04 / 1.03,     # 8102 (city): 1.04 s against a planned 1.03
            # (kind-mod/sump-piston: the module cities, measure_pieces against the raw whole-line plan:
            # sump 8101 1.40/1.72, 8104 1.55/1.83, 8106 1.82/1.84, 8107 2.05/1.63, 8109 0.90/1.65,
            # 8110 1.77/1.54; piston 8101 1.07/1.36, 8103 1.19/1.41, 8105 2.15/2.33, 8107 2.34/2.40,
            # 8109 2.50/2.46, 8110 3.70/3.08. The fixtures' 1.22/3.1 and 0.59/1.6 were against
            # hand-made fixture stops, which overrate the way round)
            "sump": 0.93,
            "piston": 0.96,
            "fulcrum": 1.3 / 4.3,     # its fixtures: seesaw 1.25 s, gantry 1.29 s against 4.1-4.5 planned
            "lift": 1.0}
# (measuring a new calibration: GB_SAVE_CAL="sump=1,piston=1" overrides, never shipped)
for _kv in filter(None, os.environ.get("GB_SAVE_CAL", "").split(",")):
    SAVE_CAL[_kv.split("=")[0]] = float(_kv.split("=")[1])
# Kinds the bot hasn't yet seen save >= 1.0 s anywhere: ranked last by pick() (still placed when
# nothing else fits, still judged by measure_pieces like any piece).
UNPROVEN = set()      # (the Piston: bot-accepted in 8103 / 8105 / 8109 / 8110, kind-mod/sump-piston)
MOD_SHARE = 0.4      # windows' share of the line in a module city (0.25 elsewhere)
SAVE_LOCAL = 0.3      # s a kind's own local estimate must show before the whole line is replayed
REGISTRY = {}
REJECT = {}           # why fits said no, "kind:reason" -> count (for tuning; see probe output)


def no(why):
    REJECT[why] = REJECT.get(why, 0) + 1
    return None


def register(cls):
    REGISTRY[cls.kind] = cls()
    return cls


def load_kinds():
    import pieces
    for m in pkgutil.iter_modules(pieces.__path__):
        if not m.name.startswith("_"):
            importlib.import_module(f"pieces.{m.name}")
    return REGISTRY


class Kind:
    kind = ""
    variants = ()
    motion = {}       # variant -> motion family (slide, tilt, rise, sink, rotate, telescope, fold)
    space = {}        # variant -> street | facade | through | roof
    # Slot types this kind bids for (SLOT_TYPES; docs/GEAR_BEATS.md "Slot types"). stamp_pieces
    # shapes a slot of a type only when some registered kind bids for it.
    slots = ()

    def fit(self, ctx, i, j):
        """Candidates for the stretch from stop i to stop j of ctx's line (any stretch: the
        generator's own sites)."""
        return []

    def bid(self, ctx, slot):
        """Candidates for a slot the generator shaped (slot["i"], slot["j"] are stops on
        ctx.stops). Default: fit() on its stretch, which candidates() already tries; override
        to use what the slot knows (its lateral lines, its catwalk) or to fit it differently."""
        return []

    def fixtures(self):
        return []


# ---- boxes ---------------------------------------------------------------------------------------

class Box:
    __slots__ = ("x0", "y0", "z0", "x1", "y1", "z1")

    def __init__(self, x0, y0, z0, x1, y1, z1):
        self.x0, self.y0, self.z0 = min(x0, x1), min(y0, y1), min(z0, z1)
        self.x1, self.y1, self.z1 = max(x0, x1), max(y0, y1), max(z0, z1)

    def hits(self, o, m=0.0, my=0.0):
        return (self.x0 < o.x1 + m and self.x1 > o.x0 - m and self.z0 < o.z1 + m and self.z1 > o.z0 - m
                and self.y0 < o.y1 + my and self.y1 > o.y0 - my)

    def grow(self, m, my=None):
        my = m if my is None else my
        return Box(self.x0 - m, self.y0 - my, self.z0 - m, self.x1 + m, self.y1 + my, self.z1 + m)

    def rect(self):
        r = C.Rect()
        r.x0, r.z0, r.x1, r.z1 = self.x0, self.z0, self.x1, self.z1
        return r

    def t(self):
        return [round(v, 2) for v in (self.x0, self.y0, self.z0, self.x1, self.y1, self.z1)]

    def __repr__(self):
        return f"Box{self.t()}"


def union(boxes):
    return Box(min(b.x0 for b in boxes), min(b.y0 for b in boxes), min(b.z0 for b in boxes),
               max(b.x1 for b in boxes), max(b.y1 for b in boxes), max(b.z1 for b in boxes))


# ---- frames: a piece is laid out along its travel axis -------------------------------------------

class Frame:
    """World <-> (along, lateral) for travel n = (+-1, 0) or (0, +-1). along grows with travel."""

    def __init__(self, n):
        self.n = n
        self.ax = 0 if n[0] else 1
        self.sg = n[0] or n[1]

    def xz(self, a, lat):
        return (a * self.sg, lat) if self.ax == 0 else (lat, a * self.sg)

    def a(self, x, z):
        return (x if self.ax == 0 else z) * self.sg

    def lat(self, x, z):
        return z if self.ax == 0 else x

    def edge(self, R, far=True):
        """R's far (or near) edge along the travel, as an along coordinate."""
        lo, hi = (R.x0, R.x1) if self.ax == 0 else (R.z0, R.z1)
        a0, a1 = sorted((lo * self.sg, hi * self.sg))
        return a1 if far else a0

    def lat_range(self, R):
        return (R.z0, R.z1) if self.ax == 0 else (R.x0, R.x1)

    def box(self, a0, a1, lat0, lat1, y0, y1):
        x0, z0 = self.xz(a0, lat0)
        x1, z1 = self.xz(a1, lat1)
        return Box(x0, y0, z0, x1, y1, z1)

    def rot(self, th):
        """Euler degrees that tilt a box's +travel end up by th radians."""
        d = math.degrees(th)
        if self.ax == 0:
            return [0.0, 0.0, round(d * self.sg, 3)]
        return [round(-d * self.sg, 3), 0.0, 0.0]

    def size(self, along, lat, thick):
        return [round(along, 3), round(thick, 3), round(lat, 3)] if self.ax == 0 else [round(lat, 3), round(thick, 3), round(along, 3)]


def _basis(rot_deg):
    """Godot's Basis.from_euler for a pose's rot (degrees, YXZ order: Ry * Rx * Rz)."""
    x, y, z = (math.radians(v) for v in rot_deg)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    Rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    Ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    Rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    mm = lambda A, B: tuple(tuple(sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    return mm(mm(Ry, Rx), Rz)


def pivot_local(pose, world):
    """A morph's "pivot" (scripts/dims/morphs/pivot.gd): the hinge as a point in the body's own
    frame. For a hinge fixed in the world (the Jaws' leaves, the Shutters' ledges) give its world
    point and any one of the poses; a hinge that travels with the body (the Flip's fold) is
    written in body coordinates directly."""
    B = _basis(pose.get("rot", [0, 0, 0]))
    d = [world[i] - pose["pos"][i] for i in range(3)]
    return [round(sum(B[j][i] * d[j] for j in range(3)), 4) for i in range(3)]     # B^T d (B is a rotation)


def slab_pose(F, a_mid, lat, y_top_mid, th, thick):
    """A slab's pose: the middle of its top at (a_mid, y_top_mid), tilted th (its +travel end up)."""
    cy = y_top_mid - math.cos(th) * thick / 2
    ca = a_mid + math.sin(th) * thick / 2
    x, z = F.xz(ca, lat)
    return {"pos": [round(x, 3), round(cy, 3), round(z, 3)], "rot": F.rot(th)}


def slab_boxes(F, a0, a1, y_at, lat, half_w, thick, step=2.0):
    """AABBs covering a slab whose top runs from along a0 to a1 at height y_at(a): chunks of
    about step m (a tilted slab as a stair of boxes, for masses and clearance)."""
    n = max(1, int(math.ceil(abs(a1 - a0) / step)))
    out = []
    for k in range(n):
        u0, u1 = a0 + (a1 - a0) * k / n, a0 + (a1 - a0) * (k + 1) / n
        y0, y1 = y_at(u0), y_at(u1)
        out.append(F.box(u0, u1, lat - half_w, lat + half_w, min(y0, y1) - thick - 0.05, max(y0, y1)))
    return out


# ---- the city: masses, lines ----------------------------------------------------------------------

def inside_mass(b, masses, slack=0.05):
    """Is box b inside one solid mass (Graph._masses: rect + solid y intervals)?"""
    for R, ivs, _, _ in masses:
        if R.x0 - slack <= b.x0 and b.x1 <= R.x1 + slack and R.z0 - slack <= b.z0 and b.z1 <= R.z1 + slack:
            if any(y0 - slack <= b.y0 and b.y1 <= y1 + slack for y0, y1 in ivs):
                return True
    return False


def mass_hits(b, masses):
    """The masses box b overlaps (for sightlines and sweeps)."""
    out = []
    for R, ivs, bld, sid in masses:
        if R.x0 < b.x1 and R.x1 > b.x0 and R.z0 < b.z1 and R.z1 > b.z0 and any(y0 < b.y1 and y1 > b.y0 for y0, y1 in ivs):
            out.append((R, ivs, bld, sid))
    return out


def sight_clear(p, q, masses, skip=()):
    """Nothing solid on the segment p -> q (3D), sampled every 0.5 m, except masses whose building
    is in skip (the piece's own A and B)."""
    d = math.dist(p, q)
    n = max(2, int(d / 0.5))
    for k in range(1, n):
        u = k / n
        x, y, z = (p[i] + (q[i] - p[i]) * u for i in range(3))
        for R, ivs, bld, sid in masses:
            if bld in skip:
                continue
            if R.x0 < x < R.x1 and R.z0 < z < R.z1 and any(y0 < y < y1 for y0, y1 in ivs):
                return False
    return True


def replay_line(c, g, a, p, v, din, path, t0=0.0, spawn=False):
    """C.replay from any state: [{sid, p, v, din, t, tp, vt, e}] per stop (stop 0 = the state)."""
    S = c.surf
    if p is None:
        p, v = (S[a].cx, S[a].cz), C.V_START
    out = [{"sid": a, "p": p, "v": v, "din": din, "t": t0}]
    t = t0
    for k, (e, _, _) in enumerate(path):
        tp, lp, vt, turned, q, vl, air = C.follow(S, g, a, e, p, v, din, spawn=spawn and k == 0)
        din = C.heading(din, e)
        t += C.run_time(v, math.dist(p, tp)) + air
        out[-1]["tp"], out[-1]["vt"], out[-1]["e_out"] = tp, vt, e
        a, p, v = e["to"], q, vl
        out.append({"sid": a, "p": p, "v": v, "din": din, "t": t, "e": e, "prev": out[-1]})
    return out


def line_hull(c, stops, lo=0, hi=None):
    """Boxes where a runner's body goes along stops[lo..hi]: the run to each takeoff and each
    flight (its chord's box, a body tall)."""
    S = c.surf
    hi = len(stops) - 1 if hi is None else hi
    out = []
    for k in range(lo, min(hi, len(stops) - 1)):
        s0, s1 = stops[k], stops[k + 1]
        A, B = S[s0["sid"]], S[s1["sid"]]
        tp = s0.get("tp", s0["p"])
        p0 = s0["p"]
        # the run to the takeoff, in pieces (one box round a diagonal run across a wide roof covers
        # all of it: a module's whole lip, where the line only cuts a corner)
        nr = max(1, min(8, int(math.dist(p0, tp) / 4.0)))
        for u in range(nr):
            x0, z0 = p0[0] + (tp[0] - p0[0]) * u / nr, p0[1] + (tp[1] - p0[1]) * u / nr
            x1, z1 = p0[0] + (tp[0] - p0[0]) * (u + 1) / nr, p0[1] + (tp[1] - p0[1]) * (u + 1) / nr
            out.append(Box(min(x0, x1), A.h, min(z0, z1), max(x0, x1), A.h + BODY, max(z0, z1)))
        q = s1["p"]
        n = 4
        for u in range(n):
            x0, z0 = tp[0] + (q[0] - tp[0]) * u / n, tp[1] + (q[1] - tp[1]) * u / n
            x1, z1 = tp[0] + (q[0] - tp[0]) * (u + 1) / n, tp[1] + (q[1] - tp[1]) * (u + 1) / n
            ya, yb = A.h + (B.h - A.h) * u / n, A.h + (B.h - A.h) * (u + 1) / n
            out.append(Box(x0, min(ya, yb) - 0.3, z0, x1, max(ya, yb) + BODY, z1))
    return out


def gear_for(v):
    return 2 if v >= SHIFT_V[2] else 1 if v >= SHIFT_V[1] else 0


def arrival_gear(c, st, v_line):
    """The gear a runner under auto_up holds at the line-up: a gear-only floor's own gear, else
    the highest gear its speed has reached (auto_up shifts up at the top of each band)."""
    A = c.surf[st["sid"]]
    ms = module_sub(c, st["sid"])
    if ms is not None and ms[1].get("arrival") is not None:
        return ms[1]["arrival"]          # (a self-contained module conditions its own arrival)
    if A.band >= 1:
        return A.band
    return gear_for(min(st["v"], v_line) if v_line else st["v"])


def opposite(arrival, v, still=False):
    """The gear a piece asks for: never the arrival gear (else it asks no decision), reachable
    at v (an upshift needs the band's minimum). Still only with still=True, as a downshift
    from Drift (owner: at most one Still piece per city, a deliberate downshift trade, never
    forced; pick() keeps it to one)."""
    if arrival == 2:
        return 1
    if arrival == 1:
        if v >= SHIFT_V[2] + 0.3:
            return 2
        return 0 if still else None
    return 1 if v >= SHIFT_V[1] + 0.3 else None


def poses_for(active, act_pose, other_pose):
    return {str(d): (act_pose if d == active else other_pose) for d in GEARS}


def lat_choices(F, A, B, half_w, edge=0.8):
    """Lateral lines a piece of half width half_w can take where A and B face each other, from
    the middle out."""
    a0, a1 = F.lat_range(A)
    b0, b1 = F.lat_range(B)
    lo, hi = max(a0, b0) + half_w + edge, min(a1, b1) - half_w - edge
    if hi < lo:
        return []
    mid = (lo + hi) / 2
    out = [mid]
    k = 1
    while True:
        moved = False
        for s in (1, -1):
            x = mid + s * k * 1.0
            if lo <= x <= hi:
                out.append(x)
                moved = True
        if not moved:
            break
        k += 1
    return out


class Lineup(tuple):
    """approach_ok's answer: ((x, z), speed there), plus
      .prev   the stop the line-up sits on when it's before A (None: on A)
      .t_to   s from the landing on A to the line-up (negative when the line-up is before it)
      .e_in   the move onto A (a line-up before A: it is made in the piece's gear)
      .extra  m the line-up sits further back than asked (the lead grows by it)"""
    prev = None
    extra = 0.0
    t_to = 0.0
    e_in = None
    pre = ()


def module_sub(c, sid):
    """The self-contained module piece whose ENTRY lot surface sid stands on: (module, sub) or
    None (modules.py Spec.subs; pieces flag only)."""
    if sid is None or not getattr(c, "modules", None):
        return None
    s = c.surf[sid]
    if s.bld is None or s.bld >= len(c.lots):
        return None
    L = c.lots[s.bld]
    if getattr(L, "module", None) is None or L.module >= len(c.modules):
        return None
    m = c.modules[L.module]
    for sub in m.spec.subs:
        if sub["entry"] == L.mrole and not sub.get("strip"):
            return m, sub
    return None


CHAIN_V = 14.5       # m/s a chained part is entered at (the part before it's exit; the bot measures it)
MOD_ALONG = 8.0      # m of straight on the module's entry lot a module line-up needs past the landing


def _module_lineup(c, st, F, a_lineup, lat, ms):
    """approach_ok on a self-contained module's entry lot (docs/GEAR_BEATS.md "Self-contained
    modules"): the module's own run-in carries the runner onto the piece's line, wherever the
    city's line lands on it (the lot is the run-in: 20-56 m along the travel). A conditioning
    waypoint goes on the piece's line first, flagged with the module's arrival gear (and the flow
    cap there when sub["cap"]), so the line-up is reached in that gear at that gear's speed: the
    one the module's fixture was proven with."""
    m, sub = ms
    A = c.surf[st["sid"]]
    if tuple(F.n) != tuple(m.F.n):
        return no("ap:mod_not_along")
    p, v = st["p"], st["v"]
    if m.spec.subs.index(sub) > 0:
        # a chained part: the fast line comes onto this lot off the part before it (a piece's
        # exit, at the run speed: CHAIN_V), not up the slow way's last climb
        v = max(v, CHAIN_V)
    lx, lz = F.xz(a_lineup, lat)
    if not (A.x0 + 0.4 <= lx <= A.x1 - 0.4 and A.z0 + 0.4 <= lz <= A.z1 - 0.4):
        return no("ap:mod_lineup_off_A")
    pa = F.a(*p)
    along = a_lineup - pa
    if along < MOD_ALONG:
        return no("ap:mod_short")
    a_e = pa + min(6.0, along / 3.0)
    ex, ez = F.xz(a_e, lat)
    d = math.dist(p, (ex, ez)) + (a_lineup - a_e)
    v_lu = C.run_speed(v, d)
    arr = sub.get("arrival")
    if sub.get("cap") and arr is not None:
        v_lu = min(v_lu, max(8.13, C.CAPS[arr] - 0.3))
    lu = Lineup(((lx, lz), v_lu))
    lu.t_to = C.run_time(v, d) + 0.15          # (the turn onto the piece's line)
    lu.module = sub
    return lu


def approach_ok(c, st, F, a_lineup, lat, lead):
    """From stop st (landed at p heading din at v) can the runner get onto a straight run along
    the piece's travel at lateral lat, lined up `lead` m before the piece? -> Lineup or None.
    The line-up sits on A, in front of the runner, after a turn the runner can make
    (C.can_turn) with C.RUNUP of straight; or, when the move onto A runs along the piece and
    lands on its line, on the stop before A (the shift is made before that move; docs/GEAR_BEATS.md
    "line-ups before A")."""
    ms = module_sub(c, st["sid"])
    if ms is not None:
        return _module_lineup(c, st, F, a_lineup, lat, ms)
    A = c.surf[st["sid"]]
    p, v, din = st["p"], st["v"], st["din"]
    a_req = a_lineup
    lx, lz = F.xz(a_lineup, lat)
    pa, pl = F.a(*p), F.lat(*p)
    along = a_lineup - pa
    on_a = A.x0 + 0.4 <= lx <= A.x1 - 0.4 and A.z0 + 0.4 <= lz <= A.z1 - 0.4
    if on_a and along >= -0.5:
        ok, why = True, ""
        if din is not None and (din[0] * F.n[0] + din[1] * F.n[1]) < 0.5:
            ok = C.can_turn(A, p, v, din, F.n) and along >= C.RUNUP
            why = "onA_turn"
        elif din is not None:
            # easing over to the piece's line on A: the S-bend C.approach allows at this speed
            # (the ease may run into the lead: the flag goes in while easing over; it is done
            # 2 m before the piece, and the run is straight-ahead along it all the way: no turn)
            dl = abs(lat - pl)
            if dl > 0.3:
                ok = along + lead >= bend(v, dl) + 2.0 and along + lead >= SLOT_STRAIGHT
                why = "onA_bend"
        if along < 2.0 and abs(lat - pl) > 0.8:
            ok, why = False, "onA_close"
        if ok:
            d = math.dist(p, (lx, lz))
            lu = Lineup(((lx, lz), C.run_speed(v, d)))
            lu.t_to = C.run_time(v, d)
            return lu
        no("ap:" + why)
    elif on_a:
        no("ap:onA_behind_landing")
    else:
        no("ap:off_A")
    # before A: the moves onto A run along the piece. The runner takes them on the piece's line:
    # landing on it already, or easing over to it on the earliest stop of the run (an S-bend the
    # run there has room for at its speed), then the straight line-up. Up to BACK_MAX stops back,
    # every one of them crossed straight along the piece's line.
    a0, a1 = F.lat_range(A)
    if not a0 + 0.8 <= lat <= a1 - 0.8:
        return no("ap:P_lat_off_A")
    if din is not None and (din[0] * F.n[0] + din[1] * F.n[1]) < 0.5:
        return no("ap:P_turn_on_A")
    cur, chain = st, []
    for back in range(1, BACK_MAX + 1):
        pv, e = cur.get("prev"), cur.get("e")
        if pv is None or e is None:
            return no("ap:P_none")
        if tuple(e["n"]) != tuple(F.n):
            return no("ap:P_move_not_along")
        if e["move"] not in ("jump", "dropjump", "drop", "walk"):
            return no("ap:P_move_" + e["move"])
        # the move's own clear lines (or the stretch both floors share, EDGE_CLEAR in)
        v_e = pv.get("vt", pv["v"])
        if e.get("lanes"):
            if not any(x0 <= lat <= x1 for x0, x1 in C.lanes_at(e, v_e)):
                return no("ap:P_lanes")
        elif e["move"] != "walk":
            c0 = e["t"][1] if F.n[0] else e["t"][0]
            if abs(lat - c0) > max(0.0, e.get("span", 0.0) / 2 - C.EDGE_CLEAR):
                return no("ap:P_span")
        P = c.surf[pv["sid"]]
        q0, q1 = F.lat_range(P)
        if not q0 + 0.4 <= lat <= q1 - 0.4:
            return no("ap:P_lat_off_P")
        chain.append((pv, e))
        ptp = pv.get("tp", pv["p"])
        a_p_far = min(F.edge(P, True) - 0.6, F.a(*ptp) - 0.5)
        a_l = min(a_lineup, a_p_far)
        pa0 = F.a(*pv["p"])
        dl = abs(F.lat(*pv["p"]) - lat)
        pdin = pv["din"]
        turn_p = pdin is None or (pdin[0] * F.n[0] + pdin[1] * F.n[1]) < 0.5
        # a turn onto the line on P: RUNUP of straight before the line-up; an ease over to it may
        # run into the lead (done 2 m before the piece)
        a_piece = a_req + lead
        ok_bend = (a_piece - pa0) >= bend(pv["v"], dl) + 2.0 + (C.RUNUP if turn_p and pdin is not None else 0.0)
        ok_turn = not (turn_p and pdin is not None) or a_l >= pa0 + C.RUNUP - 0.01
        if ok_bend and ok_turn and a_l >= pa0 - 0.01 and F.edge(P, False) + 0.4 <= a_l:
            break                       # the line-up sits on P
        # P too short for it: the run carries on back only if P is crossed straight on the line
        if turn_p or dl > 0.8 or abs(F.lat(*ptp) - lat) > 0.8:
            return no("ap:P_no_room" + ("_turn" if turn_p else "") + ("_bend" if dl > 0.8 else ""))
        a_lineup = min(a_lineup, pa0 - 0.5)       # (the lead only grows)
        cur = pv
    else:
        return no("ap:P_too_far_back")
    lx, lz = F.xz(a_l, lat)
    d = math.dist(pv["p"], (lx, lz))
    lu = Lineup(((lx, lz), C.run_speed(pv["v"], d)))
    lu.prev, lu.e_in, lu.back = pv, chain[0][1], back
    lu.extra = a_req - a_l
    lu.t_to = -max(0.0, st["t"] - pv["t"] - C.run_time(pv["v"], d))
    # the bot's line from the line-up: each takeoff on the piece's line, each landing, down on A
    pre = [(lx, P.h, lz, {})]
    seq = list(reversed(chain))          # earliest first: (stop, the move off it onward)
    for k, (sv, mv) in enumerate(seq):
        Sv = c.surf[sv["sid"]]
        nxt = seq[k + 1][0] if k + 1 < len(seq) else st
        Nx = c.surf[nxt["sid"]]
        tq = F.xz(F.a(*sv.get("tp", sv["p"])), lat)
        aq = F.xz(F.a(*nxt["p"]) + (4.0 if mv["move"] == "drop" else 1.5 if mv["move"] != "walk" else 1.0), lat)
        pre.append((tq[0], Sv.h, tq[1], {"jump": True} if mv["move"] in ("jump", "dropjump") else {}))
        pre.append((aq[0], Nx.h, aq[1], {}))
    lu.pre = pre
    return lu


def run_in(ap, A, gear):
    """A piece's first waypoints, from its line-up (approach_ok's answer) to its run on A: the
    line-up flagged with the gear, or, when it sits before A, the line-up, P's takeoff and the
    landing on A, every one flagged."""
    if ap.prev is None:
        (x, z), _ = ap
        return [[round(x, 2), round(A.h, 2), round(z, 2), {"gear": gear}]]
    return [[round(x, 2), round(y, 2), round(z, 2), {**f, "gear": gear}] for x, y, z, f in ap.pre]


def lats_near_line(F, A, B, half_w, st, first=None, edge=0.8):
    """lat_choices, nearest the runner's own line first (where it lands on A, or where it takes
    off from A when it turns there): a piece on the line it already runs needs no swerve.
    first: a lateral line to try before all (a slot's)."""
    out = lat_choices(F, A, B, half_w, edge)
    if not out:
        return out
    ref = F.lat(*st.get("tp", st["p"])) if st["din"] is not None and (st["din"][0] * F.n[0] + st["din"][1] * F.n[1]) < 0.5 else F.lat(*st["p"])
    lo, hi = min(out), max(out)
    near = max(lo, min(hi, ref))
    out = sorted(set([near] + out), key=lambda x: abs(x - ref))
    a0, a1 = F.lat_range(A)
    b0, b1 = F.lat_range(B)
    lo_r, hi_r = max(a0, b0) + half_w + edge, min(a1, b1) - half_w - edge
    for f in reversed(first if isinstance(first, (list, tuple)) else [first] if first is not None else []):
        if lo_r - 0.01 <= f <= hi_r + 0.01:
            out = [f] + [x for x in out if abs(x - f) > 0.01]
    return out


# ---- slots: reserve-first (the generator makes room for pieces) ----------------------------------
#
# A SLOT is a place on the main line the generator shapes for a piece before anything else is
# planned on it. Slot types (kinds bid for them with Kind.slots; docs/GEAR_BEATS.md "Slot types"):
#   gap       a street 9-18 m between two buildings the main line crosses (a catwalk today, built
#             SLOT_DROP low so the safe line drops and climbs): the Reach, the Jaws, the Spar ...
#   face      a face 3.5-8 m taller than the roof the line runs on, climbed the slow way: the Lift,
#             the Flip, the Shutters ...
#   interior  a passage / open storey through a building on the line: the Points, the Sump ...
#   drop      a drop of 4-8 m from a roof onto something lower across a street: the Piston ...
# A slot dict: {type, pair (lotA, lotB), A, B (surface ids on the line it was found on), n, gap,
#   v_lu (speed at a 11 m line-up on A, auto_up), arrival (gear there), straight (m of straight
#   run-in before A's lip, the stop before A counted when the move onto A runs the same way),
#   p (the chance it is taken)}.

SLOT_STRAIGHT = 12.0      # m of straight run-in a slot needs (plan: "a straight approach of >= 12 m on A")
SLOT_LEAD = 11.0          # where the line-up sits before the lip


def _straight_in(S, stops, k, n):
    """m of straight run along n before stop k's takeoff: on stop k's own surface from where the
    runner lands (0 after a turn, less what the turn takes), plus the stop before's when the
    move onto it runs along n too."""
    st = stops[k]
    tp = st.get("tp", st["p"])
    along = (tp[0] - st["p"][0]) * n[0] + (tp[1] - st["p"][1]) * n[1]
    din = st["din"]
    if din is not None and din[0] * n[0] + din[1] * n[1] < 0.5:
        r = st["v"] ** 2 / C.A_LAT
        return max(0.0, along - 0.8 * r), True
    tot = max(0.0, along)
    # the move onto this stop ran along n: the run before it counts (the line-up can sit there)
    e = st.get("e")
    if k >= 1 and e is not None and tuple(e["n"]) == tuple(n) and e["move"] in ("jump", "dropjump", "drop", "walk"):
        prev, _ = _straight_in(S, stops, k - 1, n)
        tot += prev + e.get("gap", 0.0)
    return tot, False


SLOT_GAP_MAX = 22.0      # the widest street a gap slot spans (the Reach's longest slab: 23.2 m)
SLOT_W = 4.0             # the widest piece a gap slot is laid out for (the Reach's slab)
CW_HALF = 1.2            # a catwalk's half width


def late_gap_slots(c, g, start, main, used_other):
    """Gap slots on the finished main line (stamp_pieces, before any fit): a catwalk the line
    walks at Drift or Rush speed, on a straight run-in, across a 9-22 m street between two buildings.
    The slot shapes the street for a piece: the catwalk goes 2-3.3 m under the lower roof (the
    safe line drops onto it, on the line it ran, and climbs B's face), and the street beside it at
    roof level is left for the piece (its line 3.9 m to one side: the fast line eases over on
    the run-in). -> [slot dict]; nothing is changed here (apply_slot / restore_slot)."""
    S = c.surf
    stops = replay_line(c, g, start.id, None, None, None, main, spawn=True)
    out = []
    for k in range(1, len(stops) - 2):
        A, Bg, B = S[stops[k]["sid"]], S[stops[k + 1]["sid"]], S[stops[k + 2]["sid"]]
        if Bg.kind != "bridge" or getattr(Bg, "low", False) or Bg.band >= 1:
            continue                # (a line sharing the catwalk drops and climbs too: it still goes)
        if A.bld is None or B.bld is None or A.bld == B.bld or A.band >= 1 or B.band >= 1:
            continue
        if A.kind not in ("roof", "terrace", "deck") or B.kind not in ("roof", "terrace", "deck"):
            continue
        f = C.facing(A, B, 3.0)
        if f is None or not 9.0 <= f[0] <= SLOT_GAP_MAX:
            continue
        dy = B.h - A.h
        drop = min(C.SLOT_DROP, C.CLIMB_MAX - 0.1 - abs(dy))
        if drop < 2.0:
            continue
        n = f[3]
        F = Frame(n)
        straight, turned = _straight_in(S, stops, k, n)
        st = stops[k]
        tp = st.get("tp", st["p"])
        along = (tp[0] - st["p"][0]) * n[0] + (tp[1] - st["p"][1]) * n[1]
        v0 = min(st["v"], C.TURN_V) if turned else st["v"]
        v_lu = C.run_speed(v0, max(0.0, along - SLOT_LEAD)) if along > SLOT_LEAD else (st["prev"]["vt"] if st.get("prev") and "vt" in st["prev"] else st["v"])
        v_lu = min(v_lu, st.get("vt", v_lu))
        if straight < SLOT_STRAIGHT:
            continue
        arrival = gear_for(v_lu)
        if arrival < 1:
            continue
        lo, hi = max(F.lat_range(A)[0], F.lat_range(B)[0]), min(F.lat_range(A)[1], F.lat_range(B)[1])
        # the catwalk, centred on the runner's own line (a drop onto a 2.4 m catwalk at speed
        # from a little to one side drifts off it: C.approach)
        lat_cw = max(lo + CW_HALF + 0.3, min(hi - CW_HALF - 0.3, F.lat(*tp)))
        # the piece's line: beside the catwalk, clear of the safe line's drop onto it (SLOT_W
        # wide, 0.6 m off the runner's line there), nearest side first
        off = SLOT_W / 2 + C.SIDE_CLEAR + 0.4      # (a flight keeps SIDE_CLEAR off a face beside it: Graph._lanes)
        lats = [x for x in (lat_cw + off, lat_cw - off) if lo + SLOT_W / 2 + 0.8 <= x <= hi - SLOT_W / 2 - 0.8]
        if not lats:
            continue
        lat_s = lats[0]
        # the same crossing built twice or more (gear_bridges' catwalk and its street bridge): all go low
        dups = [x.id for x in S if x.kind == "bridge" and x.id != Bg.id and abs(x.h - Bg.h) < 0.6
                and x.x0 < Bg.x1 - 0.3 and x.x1 > Bg.x0 + 0.3 and x.z0 < Bg.z1 - 0.3 and x.z1 > Bg.z0 + 0.3]
        out.append({"type": "gap", "bridge": Bg.id, "dups": dups, "k": k, "A": A.id, "B": B.id, "n": n, "gap": f[0],
                    "drop": drop, "lat": lat_s, "lats": lats, "lat_cw": lat_cw, "v_lu": v_lu, "arrival": arrival,
                    "straight": straight, "was": (Bg.x0, Bg.z0, Bg.x1, Bg.z1, Bg.h)})
    return out


def apply_slot(c, sl):
    S = c.surf
    Bg, A, B = S[sl["bridge"]], S[sl["A"]], S[sl["B"]]
    x0, z0, x1, z1, h = sl["was"]
    if sl["n"][0]:
        Bg.z0, Bg.z1 = sl["lat_cw"] - CW_HALF, sl["lat_cw"] + CW_HALF
    else:
        Bg.x0, Bg.x1 = sl["lat_cw"] - CW_HALF, sl["lat_cw"] + CW_HALF
    Bg.h = round(min(A.h, B.h) - sl["drop"], 2)
    Bg.low, Bg.slot = True, sl
    sl["dups_was"] = {d: (S[d].x0, S[d].z0, S[d].x1, S[d].z1, S[d].h) for d in sl.get("dups", ())}
    for d in sl.get("dups", ()):
        # (a line that owns the duplicate takes the low catwalk with it: it still goes)
        S[d].x0, S[d].z0, S[d].x1, S[d].z1, S[d].h = Bg.x0, Bg.z0, Bg.x1, Bg.z1, Bg.h
        S[d].low = True


def restore_slot(c, sl):
    Bg = c.surf[sl["bridge"]]
    Bg.x0, Bg.z0, Bg.x1, Bg.z1, Bg.h = sl["was"]
    Bg.low, Bg.slot = False, None
    for d, was in sl.get("dups_was", {}).items():
        X = c.surf[d]
        X.x0, X.z0, X.x1, X.z1, X.h = was
        X.low = False


# ---- stamping -------------------------------------------------------------------------------------

def _own(path, first):
    return {first} | {e["to"] for e, _, _ in path}


def lines_go(c, g, start, goal, main, alts, BR, stops, t_main0):
    """design_gear's test, for the lines a stamp could cut: the main line still goes by its own
    pieces at most 5% slower; every alternative and branch still goes."""
    ALL = {x.id for x in c.surf}
    tm, pm = C.search(c, g, start.id, goal.id, forbid=ALL - _own(main, start.id))
    if not pm or tm > t_main0 * 1.05:
        return False
    for ap in alts:
        if not C.search(c, g, start.id, goal.id, forbid=ALL - _own(ap, start.id))[1]:
            return False
    for _, i, j, bt, st, alt in BR:
        si = stops[i]
        if not C.search(c, g, si[0], stops[j][0], p0=si[1], v0=si[2], forbid=ALL - _own(alt, si[0]))[1]:
            return False
    return True


def quota(t_main):
    return max(2, min(4, round(t_main / 11.0)))


def pick(cands, t_main, rng, stops=None, S=None):
    """Pacing and variety (docs/GEAR_BEATS.md step 4, the owner's variety addendum): a quota of
    clamp(round(T/11), 2, 4); the first piece at 3 s or later; 5 s and 2 buildings between
    pieces; windows at most 25% of the line; never the same kind twice in a row; a (kind,
    variant) at most twice; no kind over 60% (rounded up); the shift moment rotated where it
    can be. Ranked by saving + hero size + variety."""
    q = quota(t_main)
    # module cities (owner, variety push: "add as many as u can, don't limit urself"): every
    # module piece on the line counts toward the quota, and windows may take up to MOD_SHARE
    mods = {p["mod"] for p in cands if p.get("mod") is not None}
    q = max(q, len(mods))
    share = MOD_SHARE if mods else 0.25
    chosen = []

    def chained(a, b):
        """Two parts of one chain strip (modules.chain): one locked beat, no spacing between."""
        return a.get("mod") is not None and b.get("mod") is not None and a["mod"][0] == b["mod"][0]

    def win(p):
        """A piece's window for the share rule: from its line-up on (the plain run along A
        before it, a module's 56 m run-in, is the line's own running, not the piece)."""
        w = p["t1"] - p["t0"]
        if stops is not None and p.get("lineup") is not None:
            st = stops[p["i"]]
            w -= math.dist(st["p"], (p["lineup"][0], p["lineup"][2])) / max(st["v"], 1.0)
        return max(w, 0.5)

    def ok(p, sel):
        if p["t0"] < 3.0:
            return False
        for o in sel:
            if chained(p, o):
                if p["mod"] == o["mod"]:
                    return False
                continue
            if not (p["t0"] >= o["t1"] + 5.0 or o["t0"] >= p["t1"] + 5.0):
                return False
            if p.get("blds", {p["A_bld"], p["B_bld"]}) & o.get("blds", {o["A_bld"], o["B_bld"]}):
                return False
            if stops is not None:
                a, b = (o, p) if o["t0"] < p["t0"] else (p, o)
                between = {S[stops[k]["sid"]].bld for k in range(a["j"] + 1, b["i"])} - {None} - a.get("blds", {a["B_bld"]}) - b.get("blds", {b["A_bld"]})
                if len(between) < 2:
                    return False
        allp = sorted(sel + [p], key=lambda x: x["t0"])
        if sum(win(x) for x in allp) > share * t_main:
            return False
        for a, b in zip(allp, allp[1:]):
            if a["kind"] == b["kind"]:
                return False
        kv = {}
        for x in allp:
            kv[(x["kind"], x["variant"])] = kv.get((x["kind"], x["variant"]), 0) + 1
        if max(kv.values()) > 2:
            return False
        if sum(1 for x in allp if x["active"] == 0) > 1:
            return False            # owner: at most one Still piece per city
        return True

    pool = list(cands)
    while len(chosen) < q and pool:
        kinds = {x["kind"] for x in chosen}
        kvs = {(x["kind"], x["variant"]) for x in chosen}
        moms = {x["moment"] for x in chosen}

        def score(p):
            s = p["t_save"] + 0.02 * p["hero"]
            s += 1.5 if p["kind"] not in kinds else 0.0
            s += 1.0 if (p["kind"], p["variant"]) not in kvs else 0.0
            s += 0.8 if p["moment"] not in moms else 0.0
            s -= 10.0 if p["kind"] in UNPROVEN else 0.0
            return s + rng.random() * 0.3
        pool.sort(key=score, reverse=True)
        took = None
        for p in pool:
            if ok(p, chosen):
                took = p
                break
        if took is None:
            if os.environ.get("GB_PICK_DEBUG"):
                for p in pool:
                    print("pick: refused", p["kind"], p["variant"], round(p["t0"], 1), round(p["t1"], 1), p.get("mod"),
                          round(p["t_save"], 2), [round(win(x), 1) for x in chosen + [p]], round(t_main, 1))
            break
        chosen.append(took)
        pool = [p for p in pool if p is not took]
    # no kind over 60% (rounded up) of the pieces
    while chosen:
        cnt = {}
        for x in chosen:
            cnt[x["kind"]] = cnt.get(x["kind"], 0) + 1
        k, m = max(cnt.items(), key=lambda kv: kv[1])
        if m <= math.ceil(0.6 * len(chosen)) or len(cnt) == 1 and len(chosen) <= 1:
            break
        if len(cnt) == 1:
            break
        worst = min((x for x in chosen if x["kind"] == k), key=lambda x: x["t_save"])
        chosen.remove(worst)
    return sorted(chosen, key=lambda x: x["t0"])


def candidates(ctx):
    out = []
    n = len(ctx.stops)
    for kind in REGISTRY.values():
        tries = [(i, j, None) for i in range(1, n - 1) for j in range(i + 1, min(n, i + 15))]
        tries += [(sl["i"], sl["j"], sl) for sl in ctx.slots if sl["type"] in kind.slots]
        for i, j, sl in tries:
            # a kind's own failure never takes the city down: it is logged (REJECT) and skipped
            try:
                got = (kind.fit(ctx, i, j) if sl is None else kind.bid(ctx, sl)) or []
            except Exception as ex:      # noqa: BLE001
                no(f"{kind.kind}:ERROR {type(ex).__name__}: {str(ex)[:80]}")
                got = []
            for p in got:
                    if p.get("rejoined") is False:
                        no(f"{p['kind']}:no_room_to_rejoin_the_line")
                        continue
                    if p.get("lu_prev") and not _in_gear_ok(ctx, p):
                        no(f"{p['kind']}:move_onto_A_in_its_gear")
                        continue
                    if p.get("cut") is None and p["t_save"] < max(SAVE_MIN, 0.08 * (ctx.stops[p["j"]]["t"] - ctx.stops[p["i"]]["t"])):
                        no(f"{p['kind']}:line_saving")
                        continue
                    out.append(p)
    return out


def _in_gear_ok(ctx, p):
    """A line-up before A: every move from it onto A is made in the piece's run-up gear (capped
    at its top speed, C.CAPS: the move is planned at it), and each floor there is there in it."""
    g_run = p["wps"][0][3].get("gear", p["active"])
    i0 = i_run(p)
    for q in range(i0 + 1, p["i"] + 1):
        st = ctx.stops[q]
        e, pv = st.get("e"), st.get("prev")
        if e is None or pv is None or ctx.S[st["sid"]].band not in (-1, g_run):
            return False
        vt = min(pv.get("vt", pv["v"]), C.CAPS[g_run]) if g_run == 0 else pv.get("vt", pv["v"])
        if not ctx.g.step(e, vt)[0]:
            return False
    return ctx.S[ctx.stops[i0]["sid"]].band in (-1, g_run)


def bend(v, dl):
    """m of run an S-bend dl m sideways takes at v (C.approach's swerve rule), 2 m straight on."""
    if dl <= 0.3:
        return 0.0
    r = v * v / C.A_LAT
    return (2 * math.sqrt(max(r * dl - dl * dl / 4, 0.0)) if dl < 2 * r else 2 * r + (dl - 2 * r)) + 2.0


def shift_speed(v, active):
    """The run speed after the shift a piece asks for. Measured (8105, the ace's trace): a Rush ->
    Drift shift at 15.1 m/s keeps 15.1 (down_clamp trims the velocity for a tick; the run speed
    comes straight back), so the planner's old clamp to Drift's top (C.CAPS) undercounted every
    downshift piece's exit. Still keeps the clamp (unmeasured)."""
    return min(v, C.CAPS[0]) if active == 0 else v


class Ctx:
    """What a fit sees: the city, the move graph, one line's stops, every other line's body hull."""

    def _rejoin(self, p, j):
        """A piece off the line's own lateral line eases back onto it on B before the line's next
        takeoff, so the rest of the line is taken where the planner proved it (8105: an exit 3 m
        to the side at full speed ran the next drop into a face)."""
        sid, xp, xv, xd = p["exit"]
        sj = self.stops[j]
        if sid != sj["sid"] or xd is None or p.get("no_rejoin"):
            return
        if self.S[sid].kind not in ("roof", "deck", "terrace"):
            return                  # (a ledge, catwalk or passage: no room to swerve on, the kind's exit stands)
        F = Frame(xd)
        B = self.S[sid]
        tp = sj.get("tp")
        if tp is None or j + 1 >= len(self.stops):
            return                  # (B is where the line ends: nothing to rejoin)
        # the line's own next takeoff from B (not where the old way landed on it: a detour may
        # come up B's face far to the side, the Jaws' fixture: 20 m)
        ml, el = F.lat(*tp), F.lat(*xp)
        need = bend(xv, abs(ml - el))
        if need <= 0.0:
            return
        # (Ctx.finish's caller drops it: no room to get back on the line; a module piece instead
        # stands or falls by the replay of the rest of the line from its exit, Ctx.finish / _stamp)
        p["rejoined"] = False if p.get("mod") is None else None
        a_back = F.a(*xp) + need
        if F.a(*tp) < a_back + 1.0:
            return
        qx, qz = F.xz(a_back, ml)
        if not (B.x0 + 0.5 <= qx <= B.x1 - 0.5 and B.z0 + 0.5 <= qz <= B.z1 - 0.5):
            return
        f = {k: v for k, v in p["wps"][-1][3].items() if k == "gear"}    # (the piece's own last gear flag, or none)
        p["wps"].append([round(qx, 2), round(B.h, 2), round(qz, 2), f])
        p["t_piece"] += (a_back - F.a(*xp)) / max(xv, 1.0)
        p["exit"] = (sid, (qx, qz), xv, xd)
        p["rejoined"] = True

    def _condition(self, p, st):
        """A self-contained module's arrival conditioning (_module_lineup): one waypoint on the
        piece's own line, between the landing on the entry lot and the line-up, flagged with the
        module's arrival gear and {cond}. Never tagged {piece} (the hold control holds the gear it
        sets). Every kind gets it here, whatever it builds its own first waypoint from."""
        ms = module_sub(self.c, p["A"])
        if ms is None or not p["wps"] or "cond" in p["wps"][0][3]:
            return
        sub = ms[1]
        p["module"] = sub.get("spec") or ms[0].spec.name
        p["mod"] = (ms[0].id, ms[0].spec.subs.index(sub))
        F = Frame(p["n"])
        lu = p["wps"][0]
        lat, a_lu = F.lat(lu[0], lu[2]), F.a(lu[0], lu[2])
        pa = F.a(*st["p"])
        along = a_lu - pa
        if along < 4.0:
            return
        x, z = F.xz(pa + min(6.0, along / 3.0), lat)
        f = {"cond": "cap" if sub.get("cap") else "gear"}
        if sub.get("arrival") is not None:
            f["gear"] = sub["arrival"]
        p["wps"].insert(0, [round(x, 2), round(lu[1], 2), round(z, 2), f])

    def __init__(self, c, g, stops, path, others, t_line):
        self.c, self.g, self.S = c, g, c.surf
        self.stops, self.path = stops, path
        self.masses = g.masses
        self.others = others        # [Box]: where other lines' runners go
        self.t_line = t_line
        # the slots shaped on this line, each with i, j: its stretch's stops here
        self.slots = []
        for k in range(len(stops)):
            sl = getattr(self.S[stops[k]["sid"]], "slot", None)
            if sl is not None and 1 <= k < len(stops) - 1:
                self.slots.append(dict(sl, i=k - 1, j=k + 1))

    def finish(self, p, i, j):
        """Fill in what every candidate needs from its geometry (timings, window, buildings)."""
        st = self.stops[i]
        p["i"], p["j"] = i, j
        p["A_bld"], p["B_bld"] = self.S[p["A"]].bld, self.S[p["B"]].bld
        # every building the piece takes up (a piece that lands off its own building, the Points'
        # roof past the far face, counts that one too: spacing, pick())
        p["blds"] = {p["A_bld"], p["B_bld"]} | ({self.S[p["land"]].bld} if p.get("land") is not None else set())
        p["blds"].discard(None)
        p["t0"] = st["t"]
        p["t1"] = st["t"] + p["t_piece"]
        # what the piece saves over the whole line: the rest of it replayed from the exit, at
        # the speed the piece leaves with, against the line as it is (a climb's lost speed
        # costs for a long way after it: the local estimate undercounts it)
        p["t_save_local"] = p["t_save"]
        self._condition(p, st)
        # (a module piece's slow way is its module's, not the fixture's the calibration was measured
        # on: the raw plan, and the bot's measure decides)
        cal = 1.0 if module_sub(self.c, p["A"]) is not None else SAVE_CAL.get(p["kind"], 1.0)
        self._rejoin(p, j)
        if p.get("cut") is None:
            sid, xp, xv, xd = p["exit"]
            rest = replay_ok(self.c, self.g, sid, xp, xv, xd, self.path[j:], st["t"] + p["t_piece"])
            if rest is not None:
                p["t_save_plan"] = self.stops[-1]["t"] - rest[-1]["t"]
                p["t_save"] = p["t_save_plan"] * cal       # (calibrated: SAVE_CAL)
            else:
                p["t_save"] = -1.0          # the line doesn't go on from its exit
        if p.get("lu_prev"):
            x, y, z = p["wps"][0][:3]
            for m in range(1, BACK_MAX + 1):
                if i - m < 0:
                    break
                R = self.S[self.stops[i - m]["sid"]]
                if R.x0 - 0.01 <= x <= R.x1 + 0.01 and R.z0 - 0.01 <= z <= R.z1 + 0.01 and abs(R.h - y) < 0.05:
                    p["i_run"] = i - m
                    break
        p.setdefault("slot", None)
        for k in range(i, j + 1):
            sl = getattr(self.S[self.stops[k]["sid"]], "slot", None)
            if sl is not None:
                p["slot"] = sl["bridge"]
        return p


def _clear_of(p, hull):
    union_b = p["boxes"].get("clear", p["boxes"]["all"])
    return not any(b.hits(h, 0.6, 0.0) for b in union_b for h in hull)


def replay_ok(c, g, a, p, v, din, path, t0):
    """Replays path from a mid-line state (a piece's exit): every move must still be set up
    (C.approach) and made (Graph.step). -> stops or None."""
    S = c.surf
    st = replay_line(c, g, a, p, v, din, path, t0=t0)
    pp, vv, dd, aa = p, v, din, a
    for e, _, _ in path:
        ap = C.approach(S, aa, e, pp, vv, dd)
        if ap is None or not g.step(e, ap[2])[0]:
            return None
        tp, lp, vt, turned, q, vl, air = C.follow(S, g, aa, e, pp, vv, dd)
        dd = C.heading(dd, e)
        aa, pp, vv = e["to"], q, vl
    return st


def _cut_save(c, start, goal, sid, t_main):
    """A Reach that takes a bridge's place: how much slower the city is without that bridge."""
    S = c.surf
    kind = S[sid].kind
    S[sid].kind = "gone"
    try:
        g2 = C.Graph(c)
        t, pth = C.search(c, g2, start.id, goal.id)
    finally:
        S[sid].kind = kind
    return (t - t_main) if pth else None


def stamp_pieces(c, g, start, goal, found, BR, rng):
    """Stamps pieces onto the finished city. -> (g, found, BR); found[0] becomes the safe line
    (the old main line, or the way round where a piece took a bridge's place). Sets c.pieces
    (route order), c.fast (the fast line: the old main line with each piece in place of its
    stretch), c.extra_masses, c.slots, and logs one line.

    Late slots first (late_gap_slots): the main line's Rush-speed catwalks over 9-18 m streets
    are lowered and moved aside so the runner's own line is free for a piece; the main line is
    re-searched on its own pieces (now dropping and climbing there). A slot no kept piece uses
    is put back and the stamp run again (at most 4 rounds), so the city only changes where a
    piece is."""
    load_kinds()
    S = c.surf
    ALL = {x.id for x in S}
    main0 = found[0][1]
    used_other = set()
    for _, ap in found[1:]:
        used_other |= _own(ap, start.id)
    for _, i, j, bt, st, alt in BR:
        used_other |= {e["to"] for e, _, _ in alt}
    bidders = {t for k in REGISTRY.values() for t in k.slots}
    slots = late_gap_slots(c, g, start, main0, used_other) if "gap" in bidders else []
    # each slot on its own: the line still gets from A to B (down onto the low catwalk, up B's
    # face) at the speed it arrives with, and that way round costs time (else no piece saves)
    st0 = replay_line(c, g, start.id, None, None, None, main0, spawn=True)
    good = []
    for sl in slots:
        apply_slot(c, sl)
        gs = C.Graph(c)
        sk = st0[sl["k"]]
        tA = C.search(c, gs, sl["A"], sl["B"], p0=sk["p"], v0=sk["v"], din0=sk["din"],
                      forbid=ALL - {sl["A"], sl["bridge"], sl["B"]})
        restore_slot(c, sl)
        if tA[1]:
            sl["t_round"] = tA[0]
            sl["t_was"] = st0[sl["k"] + 2]["t"] - sk["t"]
            good.append(sl)
    slots = good
    c.slots = slots
    bands0 = {x.id: x.band for x in S}
    state = rng.getstate()
    on = list(slots)
    res = None
    for rnd in range(4):
        for x in S:
            x.band = bands0[x.id]
            if getattr(x, "_cut", False):
                x.kind, x._cut = "bridge", False
        c.extra_masses = []
        for sl in slots:
            restore_slot(c, sl)
        for sl in on:
            apply_slot(c, sl)
        found1 = found
        g1 = g if rnd == 0 and not on else C.Graph(c)
        if on:
            tm, pm = C.search(c, g1, start.id, goal.id, forbid=ALL - _own(main0, start.id))
            if not pm:
                c.log.append(f"slots: the main line doesn't go with {[sl['bridge'] for sl in on]} low")
                on = on[:-1] if len(on) > 1 else []
                continue
            found1 = [(tm, pm)] + list(found[1:])
        rng.setstate(state)
        res = _stamp(c, g1, start, goal, found1, BR, rng, br_main=main0)
        used = {p.get("slot") for p in c.pieces} - {None}
        if {sl["bridge"] for sl in on} <= used:
            break
        on = [sl for sl in on if sl["bridge"] in used]
    c.slots_used = [sl for sl in on]
    c.log.append(f"slots: {len(on)} of {len(slots)} late gap slots used (" + ", ".join(
        f"b{sl['bridge']} v{sl['v_lu']:.1f} run{sl['straight']:.0f}" for sl in slots) + ")")
    return res


def i_run(p):
    """The stop a piece's own waypoints start from (a stop before A when its line-up is there:
    Ctx.finish finds it from the line-up waypoint)."""
    return p.get("i_run", p["i"] - (1 if p.get("lu_prev") else 0))


def fast_segments(start, main, stops, pieces):
    """The fast line through pieces (any subset of c.pieces, in route order): [("path", state,
    edges) | ("piece", k)], each path carrying on from where the last piece put the runner
    (state: (sid, p, v, din, t, spawn)). With a piece left out, its stretch is run the old way
    (city_build's r1_no<k> routes: the bot's measure of what that one piece saves)."""
    fast = []
    seg = (start.id, None, None, None, 0.0, True)
    k0 = 0
    for p in pieces:
        fast.append(("path", seg, main[k0:i_run(p)]))
        fast.append(("piece", p["k"]))
        sid, xp, xv, xd = p["exit"]
        seg = (sid, xp, xv, xd, stops[p["i"]]["t"] + p["t_piece"], False)
        k0 = p["j"]
    fast.append(("path", seg, main[k0:]))
    return fast


def _mod_kind_ok(c, p):
    """A module's lots are its own kind's site (kind-mod/sump-piston, 8105: a Lift fitted the Sump
    module's three-climb way over and took the module's stretch from the Sump). -> False when p
    stands on a module lot of a module that holds no piece of p's kind."""
    for b in p.get("blds") or {p.get("A_bld"), p.get("B_bld")}:
        if b is None or b >= len(c.lots):
            continue
        mid = getattr(c.lots[b], "module", None)
        if mid is not None and mid < len(getattr(c, "modules", [])) \
                and p["kind"] not in {sub["kind"] for sub in c.modules[mid].spec.subs}:
            return False
    return True


def _stamp(c, g, start, goal, found, BR, rng, br_main=None):
    """One stamping pass on the city as it stands (stamp_pieces). br_main: the line the
    branches' stop numbers refer to (the main line before any slot)."""
    S = c.surf
    ALL = {x.id for x in S}
    main = found[0][1]
    t_main = found[0][0]
    alts = [p for _, p in found[1:]]
    stops = replay_line(c, g, start.id, None, None, None, main, spawn=True)
    others = []
    used_other = set()
    for ap in alts:
        others += line_hull(c, replay_line(c, g, start.id, None, None, None, ap, spawn=True))
        used_other |= _own(ap, start.id)
    rstops = C.replay(c, g, start.id, br_main or main)
    for _, i, j, bt, st, alt in BR:
        si = rstops[i]
        others += line_hull(c, replay_line(c, g, si[0], si[1], si[2], None, alt, t0=si[3]))
        used_other |= _own(alt, si[0])
    ctx = Ctx(c, g, stops, main, others, t_main)
    cands = []
    raw = [p for p in candidates(ctx) if _mod_kind_ok(c, p)]
    n_used = 0
    for p in raw:
        if p.get("cut") is not None and p["cut"] in used_other:
            n_used += 1
            continue                # another line crosses that bridge
        hull = others + line_hull(c, stops, 0, p["i"]) + line_hull(c, stops, p["j"], None)
        if _clear_of(p, hull):
            cands.append(p)
    # A piece in a bridge's place saves what the way round costs (the fast line is the old one).
    cut_cache = {}
    keep_c = []
    for p in sorted(cands, key=lambda q: -q["hero"]):
        if p.get("cut") is None:
            keep_c.append(p)
            continue
        if p["cut"] not in cut_cache and len(cut_cache) < 10:
            cut_cache[p["cut"]] = _cut_save(c, start, goal, p["cut"], t_main)
        sv = cut_cache.get(p["cut"])
        if sv is not None and sv >= 1.0:
            p["t_save"] = sv
            keep_c.append(p)
    n_clear = len(cands)
    cands = keep_c
    c.piece_funnel = {"raw": len(raw), "bridge_shared": n_used, "clear": n_clear, "saving": len(cands),
                      "cut_saves": {k: (round(v, 2) if v is not None else None) for k, v in cut_cache.items()}}
    chosen = pick(cands, t_main, rng, stops, S)
    c.extra_masses = []
    c.pieces, c.fast = [], []
    if not chosen:
        c.log.append(f"pieces: none ({c.piece_funnel})")
        return g, found, BR
    keep = {p["A"] for p in chosen if p["moment"] == "mid-jump"}
    bands0 = {x.id: x.band for x in S}
    work = list(chosen)
    while work:
        # apply: bridges cut, quiet zones (design_gear's bands within 4 s of a window go, so each
        # piece reads on its own; a mid-jump piece keeps its own gear-only floor), masses
        for x in S:
            x.band = bands0[x.id]
            if x.kind == "gone" and getattr(x, "_cut", False):
                x.kind, x._cut = "bridge", False
        for p in work:
            if p.get("cut") is not None:
                S[p["cut"]].kind, S[p["cut"]]._cut = "gone", True
        quiet = 0
        for st in stops:
            if any(p["t0"] - 4.0 <= st["t"] <= p["t1"] + 4.0 for p in work):
                x = S[st["sid"]]
                if x.band >= 1 and x.id not in keep:
                    x.band = -1
                    quiet += 1
        c.extra_masses = [m for p in work for m in p["extra_masses"]]
        g2 = C.Graph(c)
        ok, why = True, ""
        cut = any(p.get("cut") is not None for p in work)
        if cut:
            safe_t, safe_p = C.search(c, g2, start.id, goal.id)
        else:
            safe_t, safe_p = C.search(c, g2, start.id, goal.id, forbid=ALL - _own(main, start.id))
            if safe_p and safe_t > t_main * 1.05:
                safe_p = None
        if not safe_p:
            ok, why = False, "no safe line"
        alts2 = []
        for ap in alts if ok else []:
            ta, pa = C.search(c, g2, start.id, goal.id, forbid=ALL - _own(ap, start.id))
            if not pa:
                ok, why = False, "an alternative"
                break
            alts2.append((ta, pa))
        for _, i, j, bt, st, alt in (BR if ok else []):
            si = rstops[i]
            if not C.search(c, g2, si[0], rstops[j][0], p0=si[1], v0=si[2], forbid=ALL - _own(alt, si[0]))[1]:
                ok, why = False, "a branch"
                break
        bad = None
        if ok:
            sst = replay_line(c, g2, start.id, None, None, None, safe_p, spawn=True)
            shull = line_hull(c, sst)
            for p in work:
                if not _clear_of(p, shull):
                    bad, why = p, "the safe line runs under it"
                    break
        # the fast line: the old main line, each piece in place of its stretch
        fast = []
        if ok and bad is None:
            for k, p in enumerate(work):
                p["k"] = k
                for w in p["wps"]:
                    if "cond" not in w[3]:
                        w[3]["piece"] = str(k)
            fast = fast_segments(start, main, stops, work)
            for k, p in enumerate(work):
                sid, xp, xv, xd = p["exit"]
                nxt = i_run(work[k + 1]) if k + 1 < len(work) else len(main)
                if replay_ok(c, g2, sid, xp, xv, xd, main[p["j"]:nxt], stops[p["i"]]["t"] + p["t_piece"]) is None:
                    bad, why = p, "the line doesn't go on from its exit"
                    break
        if ok and bad is None:
            break
        drop = bad or min(work, key=lambda q: q["t_save"])
        work = [p for p in work if p is not drop]
        c.log.append(f"pieces: dropped {drop['kind']}/{drop['variant']}@{drop['t0']:.1f}s ({why})")
    if not work:
        for x in S:
            x.band = bands0[x.id]
            if getattr(x, "_cut", False):
                x.kind, x._cut = "bridge", False
        c.extra_masses = []
        c.log.append(f"pieces: none kept ({len(chosen)} chosen)")
        return C.Graph(c), found, BR
    g = g2
    a0, p0, v0, d0, t0, _ = fast[-1][1]
    t_fast = replay_line(c, g, a0, p0, v0, d0, fast[-1][2], t0=t0)[-1]["t"]
    for p in work:
        p["t1"] = p["t0"] + p["t_piece"]
    c.pieces, c.fast, c.t_fast = work, fast, t_fast
    c.main_line, c.main_stops = main, stops
    share = sum(p["t_piece"] for p in work) / max(t_fast, 1e-6)
    c.log.append("pieces: " + " ".join(f"{p['kind']}/{p['variant']}@{p['t0']:.1f}s(-{p['t_save']:.1f}s)" for p in work)
                 + f" share {share * 100:.0f}%; fast {t_fast:.1f}s, safe {safe_t:.1f}s (main was {t_main:.1f}s);"
                 + f" {len(cands)} candidates, {quiet} bands quieted")
    return g, [(safe_t, safe_p)] + alts2, BR


def plan_json(p):
    """A piece for the plan JSON / _meta."""
    return {"k": p.get("k"), "kind": p["kind"], "variant": p["variant"], "moment": p["moment"], "motion": p["motion"],
            "space": p["space"], "A": p["A"], "B": p["B"], "active": p["active"], "arrival": p["arrival"],
            "t0": round(p["t0"], 2), "t1": round(p["t1"], 2), "t_save": round(p["t_save"], 2),
            "lineup": [round(x, 2) for x in p["lineup"]], "ghost": [round(x, 2) for x in p["ghost"]],
            "morphs": p["morphs"], "housings": [b.t() for b in p["housings"]], "intent": p["intent"]}
