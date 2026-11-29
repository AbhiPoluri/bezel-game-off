"""Gear Beats module-first composition (docs/GEAR_BEATS.md, "the pivot"): a kind's fixture geometry
placed as a MODULE at lot-layout time, before the rest of the city is grown, instead of searched
for in a finished city.

A module is a few lots laid out in a piece frame (along the travel a, lateral l; Frame(n) for any
of the four axis directions), each with a height relative to the module's entry roof A, plus a
PROXY: a level catwalk across the module's crossing that exists only while the lines are planned
(routes, bypasses, corridor, facades). The proxy is the cheap crossing the piece will be, so the
main search runs through the module; it is taken away before design_gear, and the lines are
re-searched over the module's own lots (its slow way: the safe line). The kind's fit() then finds
the piece on the main line where its fixture said it would be.

  carve(c)      (City.heights, after the seam is drawn) picks module sites along the helix,
                removes the lots under each footprint (plus an alley round it) and adds the
                module's lots, locked: heights() sets them together from the first one it grows,
                the repair rounds, bypasses, corridor, facades and design_gear leave them alone.
  proxies(c)    (City.gear_bridges) the proxy catwalks, while c.proxy_on.
  drop_proxies  (make, after facadize_all) the proxies go; returns the module surfaces the
                lines may use.

Only with the pieces flag (c.modules_on): the flag-off path never imports this file.
"""
import json
import os
import math
import pathlib
import random

import city as C

MARGIN = 3.0           # m of alley kept round a module (a jump's width: the city joins it by jumps)


class Spec:
    """A module kind: lots as (name, a0, a1, l0, l1, dh, kind) in the piece frame (a along the
    travel, A's lip at a = 0; l lateral, the open side l >= 0), the proxy (a0, a1, l0, l1) at A's
    height, the entry lot's name, the piece kind it is for, and its footprint (a0, a1, l0, l1).

    SELF-CONTAINED (docs/GEAR_BEATS.md "Self-contained modules"): a module carries its own run-in
    and arrival-gear conditioning inside its footprint, so a runner always reaches the piece at
    the gear and speed its fixture was proven with; the city only has to deliver the line onto the
    entry lot (anywhere on it) and pick it up on the exit lot.
      arrival   the gear the runner arrives in (0/1/2): a conditioning waypoint {gear: arrival}
                on the entry lot, on the piece's line, before the line-up (not tagged {piece},
                so the hold control holds THIS gear through the piece). None: auto_up decides,
                as in a plain city (the Shutters' modules).
      cap       also a flow_band_cap zone over the run-in: the run speed there is capped at the
                arrival gear's top (band_max - 0.3; never under the base 8.1), so a piece proven
                at Drift's 13.7 m/s never sees a 15.1 m/s full-flow runner.
      runin     m of straight run the entry lot gives before the lip (its depth, by default).
    A spec may hold several pieces back to back (chain()): spec.subs, each a dict {kind, entry,
    exit, proxy, arrival, cap, slow (the slow way's lot names)}; one piece's exit lot is the next
    one's entry lot. A plain spec is a chain of one."""

    def __init__(self, name, kind, lots, proxy, entry="A", exit="B", arrival=None, cap=False, slow=None,
                 margin_lat=None, surfaces=(), proxies=None):
        self.name, self.kind, self.lots, self.proxy = name, kind, lots, proxy
        # (kind-mod/sump-piston) surfaces: [(lot name, kind, a0, a1, l0, l1, dh, attrs)] floors a lot
        # carries besides its roof (the Sump hall's open storey, lot_surfaces); proxies: [(kind, a0,
        # a1, l0, l1, dh, lot name or None, low)] in place of the level catwalk, for a crossing whose
        # exit is lower (a low catwalk drops like a floor; a floor of a lot leaves its own mass)
        self.surfaces, self.proxies = tuple(surfaces), proxies
        self.entry, self.exit = entry, exit
        self.arrival, self.cap = arrival, cap
        self.margin_lat = margin_lat        # m of alley either side along the middle (skip-proofing), or MARGIN
        slow = slow if slow is not None else [x[0] for x in lots if x[0] not in (entry, exit) and x[6] == "building"]
        self.subs = [{"kind": kind, "entry": entry, "exit": exit, "proxy": proxy, "arrival": arrival, "cap": cap,
                      "slow": slow}]
        self._foot()

    def _foot(self):
        lots = self.lots
        self.foot = (min(x[1] for x in lots), max(x[2] for x in lots), min(x[3] for x in lots), max(x[4] for x in lots))
        ent = next(x for x in lots if x[0] == self.entry)
        self.runin = ent[2] - ent[1]


def chain(name, parts, margin_lat=10.0):
    """Two or three module specs back to back as ONE locked strip (docs/GEAR_BEATS.md "Chaining"):
    part k's exit lot IS part k+1's entry lot (one lot, as long as the longer of the two: the
    exit's room to rejoin and the next run-in), so the line can't take one piece and skip the
    next. Heights carry on (part k+1 sits at part k's exit height). margin_lat: the alley either
    side of the strip's middle (a jump is at most 9 m: 12 m can't be jumped, so the strip's slow
    ways are the only links between its neighbours). -> Spec with len(subs) == len(parts)."""
    lots, subs = [], []
    surfs, unreached = [], []
    off_a, off_h = 0.0, 0.0
    prev_exit = None
    for k, sp in enumerate(parts):
        rn = lambda nm, k=k: f"{nm}{k}"
        ent = next(x for x in sp.lots if x[0] == sp.entry)
        if prev_exit is not None:
            # the shared lot: from the previous exit's near face to this entry's lip
            pe = prev_exit
            depth = max(pe[2] - pe[1], ent[2] - ent[1])
            a_lip = pe[1] + depth                   # this part's lip, in strip coordinates
            off_a = a_lip
            shared = (f"X{k}", pe[1], a_lip, min(pe[3], ent[3]), max(pe[4], ent[4]), pe[5], "building")
            lots[lots.index(pe)] = shared
            subs[-1]["exit"] = shared[0]
            entry_name = shared[0]
        else:
            entry_name = None
        for (nm, a0, a1, l0, l1, dh, kd) in sp.lots:
            if nm == sp.entry and entry_name is not None:
                continue
            lots.append((rn(nm), a0 + off_a, a1 + off_a, l0, l1, dh + off_h, kd))
        sub = dict(sp.subs[0])
        sub["entry"] = entry_name or rn(sp.entry)
        sub["exit"] = rn(sp.exit)
        sub["slow"] = [rn(x) for x in sp.subs[0]["slow"]]
        if sp.proxy is not None:
            a0, a1, l0, l1 = sp.proxy
            sub["proxy"] = (a0 + off_a, a1 + off_a, l0, l1)
        # (a part's surfaces beyond its roofs, module_surfs.py: carried with its lots)
        for (kd_, nm, a0, a1, l0, l1, dh, face, attrs) in getattr(sp, "surfs", ()):
            at = dict(attrs)
            if "door_a" in at:
                at["door_a"] = (at["door_a"][0] + off_a, at["door_a"][1] + off_a)
            surfs.append((kd_, rn(nm) if not (nm == sp.entry and entry_name) else entry_name,
                          a0 + off_a, a1 + off_a, l0, l1, dh + off_h, face, at))
        unreached += [rn(x) for x in getattr(sp, "unreached", ())]
        sub["spec"] = sp.name
        subs.append(sub)
        prev_exit = next(x for x in lots if x[0] == rn(sp.exit))
        off_h = prev_exit[5]
    s = Spec(name, "+".join(sp.kind for sp in parts), lots, subs[0]["proxy"], entry=subs[0]["entry"],
             exit=subs[-1]["exit"], margin_lat=margin_lat)
    s.subs = subs
    s.surfs, s.unreached = surfs, tuple(unreached)
    return s


def _steps(dy, d2=2.7):
    """The slow way's two annex heights (rel. to A): D2 a climb under B, D1 a climb under D2 and
    at least 5.5 m under the lower roof where it can be (the drop under a piece stays open)."""
    D2 = dy - d2
    return max(min(0.0, dy) - 5.5, D2 - 3.3), D2


def shutters(name="shutters_beat", G=46.0, dy=0.0, depth_a=56.0, depth_b=34.0, width=15.0):
    """The Shutters' facade (fixtures.facade): roof A runs at a G m gap along a tower's face (T,
    14 m over the roofs, lateral -20..0); B is dy m up past it (beat 0, climb +2, cascade -4). The
    slow way, graph-valid: off A onto a low annex D1 (lateral 4.2-15, clear of the ledges and their
    sweeps; the drop under the ledges stays open), a step D2 near B, two climbs up onto B."""
    d1, d2 = _steps(dy)
    return Spec(name, "shutters", [
        ("A", -depth_a, 0.0, 0.0, width, 0.0, "building"),
        ("T", 0.0, G, -20.0, 0.0, max(0.0, dy) + 14.0, "tower"),
        ("D1", 0.5, G - 6.5, 4.2, width, d1, "building"),
        ("D2", G - 6.5, G - 0.5, 4.2, width, d2, "building"),
        ("B", G, G + depth_b, 0.0, width, dy, "building"),
    ], proxy=(0.5, G - 0.5, 7.8, 10.2))


shutters_beat = shutters


def street(name, kind, gap, dy, depth_a, depth_b=34.0, width=22.0, d1=3.3):
    """Two roofs across a street (fixtures.two_lots: the Reach, the Jaws, the Fulcrum): A, then B
    `gap` m on, dy m higher. The slow way, graph-valid and off the piece's side of the street: a
    low annex D1 d1 m under A spanning the street on the open side (lateral width-7..width; a drop
    off A at speed lands on it: 3.3 m of drop carries ~12 m at 14.5 m/s, so gap >= 13), then a
    climb onto B (with a step D2 against B's face when B is more than a climb over D1). The street
    at the piece's lateral (0..width-7) is open to the city floor."""
    w0 = width - 7.0
    lots = [("A", -depth_a, 0.0, 0.0, width, 0.0, "building")]
    if gap >= 15.0:
        # a wide street: two climbs (drop 4 m onto D1, which a 13.5 m/s drop lands on in 12 m;
        # a step D2 against B's face; up onto B): the slow way costs what the piece saves
        h2 = dy - 2.2
        h1 = max(-4.0, h2 - 3.3)            # (each climb <= 3.5 m)
        lots += [("D1", 0.5, gap - 4.0, w0, width, h1, "building"),
                 ("D2", gap - 4.0, gap - 0.5, w0, width, h2, "building")]
    elif dy + d1 <= 3.5:
        lots.append(("D1", 0.5, gap - 0.5, w0, width, -d1, "building"))
    else:
        lots += [("D1", 0.5, gap - 4.0, w0, width, -d1, "building"),
                 ("D2", gap - 4.0, gap - 0.5, w0, width, dy - 2.7, "building")]
    lots.append(("B", gap, gap + depth_b, 0.0, width, dy, "building"))
    return Spec(name, kind, lots, proxy=(0.5, gap - 0.5, w0 + 1.3, w0 + 3.7), margin_lat=10.0)


SPECS = {
    "shutters_beat": lambda: shutters("shutters_beat", 46.0, 0.0),
    "shutters_climb": lambda: shutters("shutters_climb", 43.0, 2.0),
    "shutters_cascade": lambda: shutters("shutters_cascade", 51.0, -4.0),
    "reach_flat": lambda: _cond(street("reach_flat", "reach", 14.0, 0.0, 32.0), 2),
    "reach_wide": lambda: _cond(street("reach_wide", "reach", 17.0, 0.4, 32.0), 2),
    "jaws_flat": lambda: _cond(street("jaws_flat", "jaws", 16.0, 0.0, 32.0), 1),
    "fulcrum_seesaw": lambda: _cond(street("fulcrum_seesaw", "fulcrum", 16.0, 0.8, 30.0), 1),
    "fulcrum_gantry": lambda: _cond(street("fulcrum_gantry", "fulcrum", 18.0, 2.4, 30.0), 1),
}


def _cond(sp, arrival, cap=False):
    """A spec with its arrival conditioned (Spec docs): the runner reaches the lip in `arrival`."""
    sp.arrival, sp.cap = arrival, cap
    for sub in sp.subs:
        sub["arrival"], sub["cap"] = arrival, cap
    return sp


def register_spec(kind, name, factory):
    """A kind's module spec (docs/GEAR_BEATS.md "Module API"): factory() -> Spec. The variety
    picker draws from KINDS[kind]."""
    SPECS[name] = factory
    KINDS.setdefault(kind, [])
    if name not in KINDS[kind]:
        KINDS[kind].append(name)


def load_specs():
    """Every registered kind's own module specs (Kind.modules() -> {name: factory}), so a kind
    builder adds modules in pieces/<kind>.py without touching this file."""
    import setpieces as SP
    for kd in SP.load_kinds().values():
        for name, fac in (kd.modules() if hasattr(kd, "modules") else {}).items():
            register_spec(kd.kind, name, fac)
    return SPECS



class Module:
    def __init__(self, mid, spec, F, a_org, l_org):
        self.id, self.spec, self.F = mid, spec, F
        self.a_org, self.l_org = a_org, l_org
        self.lots = {}          # name -> Lot
        self.base = None        # A's height once heights() has set the module

    def rect(self, a0, a1, l0, l1):
        x0, z0 = self.F.xz(self.a_org + a0, self.l_org + l0)
        x1, z1 = self.F.xz(self.a_org + a1, self.l_org + l1)
        return min(x0, x1), min(z0, z1), max(x0, x1), max(z0, z1)


def _frame(n):
    import setpieces as SP
    return SP.Frame(n)


def place(c, spec, theta, r, mid):
    """A module of `spec` with its entry lip at helix angle theta (0..2pi past the seam) and radius
    r from the box's middle, its travel along the helix (increasing angle), snapped to an axis.
    -> Module or None if it leaves the box."""
    cx = cy = c.box / 2
    ang = theta + c.seam
    px, pz = cx + r * math.cos(ang), cy + r * math.sin(ang)
    tx, tz = -math.sin(ang), math.cos(ang)          # the way round (angle increases)
    n = (1 if tx > 0 else -1, 0) if abs(tx) >= abs(tz) else (0, 1 if tz > 0 else -1)
    F = _frame(n)
    # the lateral: the module's tower side (l < 0) toward the box's middle, its open side outward
    ox, oz = px - cx, pz - cy                        # outward
    l_out = ox if F.ax == 1 else oz                  # the world axis the lateral runs on
    a_org, l_org = F.a(px, pz), F.lat(px, pz)
    m = Module(mid, spec, F, a_org, l_org)
    if l_out < 0:
        # mirror: lateral grows inward; flip the spec's lateral about 0
        m.mirror = True
    else:
        m.mirror = False
    a0, a1, l0, l1 = spec.foot
    if m.mirror:
        l0, l1 = -l1, -l0
    x0, z0, x1, z1 = m.rect(a0, a1, l0, l1)
    if x0 < 4.0 or z0 < 4.0 or x1 > c.box - 4.0 or z1 > c.box - 4.0:
        return None
    return m


def place_xy(c, spec, x, z, n, mirror, mid, ahead=None):
    """A module whose entry roof's run-in takes in (x, z), a point a line runs through heading n:
    the entry lip `ahead` m on along n, the point at the entry roof's lateral middle. -> Module or
    None if it leaves the box."""
    if ahead is None:
        # (a strip's entry lot is 30 m: the point 5 m into it, so a line coming in from the side,
        # off the strip before it, lands near its back end and has its length to turn and run up)
        ahead = 25.0 if getattr(spec, "strip", None) is not None else 18.0
    F = _frame(tuple(n))
    ent = next(x_ for x_ in spec.lots if x_[0] == spec.entry)
    mid_l = (ent[3] + ent[4]) / 2
    m = Module(mid, spec, F, F.a(x, z) + ahead, F.lat(x, z) + (mid_l if mirror else -mid_l))
    m.mirror = mirror
    a0, a1, l0, l1 = spec.foot
    x0, z0, x1, z1 = m.rect(a0, a1, *_lat(m, l0, l1))
    if x0 < 4.0 or z0 < 4.0 or x1 > c.box - 4.0 or z1 > c.box - 4.0:
        return None
    lx, lz = F.xz(m.a_org, m.l_org)
    m.theta = (math.atan2(lz - c.box / 2, lx - c.box / 2) - c.seam) % (2 * math.pi)
    return m


def main_points(c):
    """A built city's main line (routes()) as [(x, z, heading)] at its stops."""
    g = C.Graph(c)
    start, goal, found = C.routes(c, g)
    if hasattr(c, "goal_bld"):
        del c.goal_bld
    if not found:
        return []
    out = []
    S = c.surf
    p, din = (S[start.id].cx, S[start.id].cz), None
    for k, (e, _, a) in enumerate(found[0][1]):
        tp, lp, vt, _, q, vl, air = C.follow(S, g, a, e, p, 12.0 if k else C.V_START, din, spawn=k == 0)
        din = C.heading(din, e)
        out.append((q[0], q[1], tuple(e["n"])))
        p = q
    return out


def _lat(m, l0, l1):
    return (-l1, -l0) if m.mirror else (l0, l1)


def _clip(L, R):
    """L less the rectangle R: the largest of the four side pieces 8 m+ both ways (or None)."""
    x0, z0, x1, z1 = R
    if L.x1 <= x0 or L.x0 >= x1 or L.z1 <= z0 or L.z0 >= z1:
        return L
    parts = [(L.x0, L.z0, min(L.x1, x0), L.z1), (max(L.x0, x1), L.z0, L.x1, L.z1),
             (L.x0, L.z0, L.x1, min(L.z1, z0)), (L.x0, max(L.z0, z1), L.x1, L.z1)]
    parts = [q for q in parts if q[2] - q[0] >= 8.0 and q[3] - q[1] >= 8.0]
    if not parts:
        return None
    q = max(parts, key=lambda q: (q[2] - q[0]) * (q[3] - q[1]))
    return C.Lot(*q)


TURN_LEN = 220.0       # m a turned strip needs off an exit (a two-fixture strip: ~270 m; one: ~170)


def _turn_room(c, m):
    """A strip site whose exit lot leaves room to turn another strip off it: TURN_LEN m to the box's
    edge on one side, square to the travel."""
    X = m.lots_rect_exit if hasattr(m, "lots_rect_exit") else None
    sp = m.spec
    ent = next(x for x in sp.lots if x[0] == sp.exit)
    x0, z0, x1, z1 = m.rect(ent[1], ent[2], *_lat(m, ent[3], ent[4]))
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    b = c.box
    if m.F.ax == 0:          # travel along x: turn along z
        return max(cz, b - cz) >= TURN_LEN + 10.0
    return max(cx, b - cx) >= TURN_LEN + 10.0


def _hits(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _connected(c, lots, need):
    """heights()' lot graph (neighbours facing within 15 m) from the lowest building round the
    lap: -> (buildings reached, every lot in `need` reached)."""
    cx = c.box / 2
    B = [L for L in lots if L.kind == "building"]
    for L in B:
        L._a = (math.atan2(L.cz - cx, L.cx - cx) - c.seam) % (2 * math.pi)
    first = min(B, key=lambda L: L._a)
    seen, todo = {id(first)}, [first]
    while todo:
        P = todo.pop()
        for L in B:
            if id(L) in seen or L.x0 > P.x1 + 15.0 or P.x0 > L.x1 + 15.0 or L.z0 > P.z1 + 15.0 or P.z0 > L.z1 + 15.0:
                continue
            f = C.facing(P, L, 3.0)
            if f is not None and f[0] <= 15.0:
                seen.add(id(L))
                todo.append(L)
    return len(seen), all(id(L) in seen for L in need)


def _apply(c, m, lots):
    """lots with module m carved in: -> (new lot list, m's lots by name)."""
    spec = m.spec
    a0, a1, l0, l1 = spec.foot
    Rs = [m.rect(a0 - MARGIN, a1 + MARGIN, *_lat(m, l0 - MARGIN, l1 + MARGIN))]
    if spec.margin_lat:
        # skip-proofing and exit conditioning: a wide alley either side from 12 m into the first
        # run-in to the exit lot's far end, so no jump leaves or joins the strip there; the line
        # comes onto the entry lot from behind and leaves the exit lot over its far end (a runner
        # leaving a piece at 15 m/s can't make a turn off the exit's near end)
        ml = spec.margin_lat
        Rs.append(m.rect(a0 + 12.0, a1, *_lat(m, l0 - ml, l1 + ml)))
    out = []
    for L in lots:
        if getattr(L, "module", None) is not None:
            out.append(L)
            continue
        q = L
        for R in Rs:
            q = _clip(q, R) if q is not None else None
        if q is not None:
            if q is not L:
                q.kind = L.kind
                for k_ in ("via",):
                    setattr(q, k_, getattr(L, k_, None))
            out.append(q)
    mine = {}
    for (nm, la0, la1, ll0, ll1, dh, kind) in spec.lots:
        if kind == "void":
            continue                # (a strip's fixture body: footprint only, city_build emits it)
        L = C.Lot(*m.rect(la0, la1, *_lat(m, ll0, ll1)))
        L.kind, L.module, L.mrole, L.mdh = kind, m.id, nm, dh
        L.plain, L.via = True, None
        mine[nm] = L
        out.append(L)
    return out, mine


def sites(c, spec, rng, taken):
    """Candidate placements round the helix: (theta, r, mirror), away from modules already placed."""
    out = []
    for theta in [0.9 + 0.25 * k for k in range(16)]:
        if any(abs(theta - t) < 1.1 for t in taken):
            continue
        for r in (55.0, 70.0, 85.0, 100.0):
            for mir in (False, True):
                out.append((theta + rng.uniform(-0.08, 0.08), r + rng.uniform(-4, 4), mir))
    return out


def carve(c):
    """Module sites at layout time (City.heights, right after the seam). c.module_plan = [(spec
    name, theta, r)] places those (the spike); otherwise c.module_specs (names, in order) are
    each put where the city's lot graph stays best connected (heights' neighbours, from the lap's
    foot), with the module's entry and exit lots reached. Lots under a footprint (plus MARGIN) are
    clipped to what is left beside it (8 m+) or removed; ids are re-numbered."""
    rng = random.Random(f"city:{c.seed}:modules")
    c.modules = []
    plan = getattr(c, "module_plan", None)
    # (an empty plan places nothing: it used to fall through to a stray default Shutters module)
    names = [x[0] for x in plan] if plan is not None else getattr(c, "module_specs", ["shutters_beat"])
    taken = []
    for k, name in enumerate(names):
        spec = spec_of(name)
        if plan is not None and plan[k][1] == "xy":
            m = place_xy(c, spec, plan[k][2], plan[k][3], plan[k][4], plan[k][5], len(c.modules))
            if m is not None:
                c.lots, m.lots = _apply(c, m, c.lots)
                taken.append(m.theta)
                c.modules.append(m)
            else:
                c.log.append(f"modules: {name} leaves the box")
            continue
        if plan:
            tries = [(plan[k][1], plan[k][2], plan[k][3] if len(plan[k]) > 3 else None)]
        else:
            tries = sites(c, spec, rng, taken)
        best = None
        for theta, r, mir in tries:
            m = place(c, spec, theta, r, len(c.modules))
            if m is None:
                continue
            if mir is not None:
                m.mirror = mir
                a0, a1, l0, l1 = spec.foot
                x0, z0, x1, z1 = m.rect(a0, a1, *_lat(m, l0, l1))
                if x0 < 4.0 or z0 < 4.0 or x1 > c.box - 4.0 or z1 > c.box - 4.0:
                    continue
            lots, mine = _apply(c, m, c.lots)
            n, ok = _connected(c, lots, [mine[spec.entry], mine[spec.exit]])
            if ok and (best is None or n > best[0]):
                best = (n, m, lots, mine, theta)
        if best is None:
            c.log.append(f"modules: no site for {name}")
            continue
        n, m, lots, mine, theta = best
        c.lots, m.lots = lots, mine
        m.theta = theta
        taken.append(theta)
        c.modules.append(m)
    for k, L in enumerate(c.lots):
        L.id = k
    c.log.append("modules: " + ", ".join(f"{m.spec.name}#{m.id} at {m.theta:.2f} n{m.F.n}{' mirrored' if m.mirror else ''} "
                                         f"lots {[L.id for L in m.lots.values()]}" for m in c.modules))


ANCHOR_DROP = 1.0      # m a turned strip's entry lot sits under the exit lot it is joined to


def _anchor(c, m):
    """The strip whose exit lot module m's entry lot is joined to (a turn), or None."""
    if getattr(m.spec, "strip", None) is None:
        return None
    if hasattr(m, "anchor"):
        return m.anchor
    m.anchor = None
    E = m.lots.get(m.spec.entry)
    for o in c.modules:
        if o is m or getattr(o.spec, "strip", None) is None or o.id > m.id:
            continue
        X = o.lots.get(o.spec.exit)
        if E is None or X is None:
            continue
        gx = max(X.x0 - E.x1, E.x0 - X.x1, 0.0)
        gz = max(X.z0 - E.z1, E.z0 - X.z1, 0.0)
        if gx <= 6.0 and gz <= 6.0:
            m.anchor = o.id
    return m.anchor


def settle(c, L):
    """heights(): the first module lot grown sets its whole module (A at base, the rest relative).
    A strip turned off another's exit sits ANCHOR_DROP under that exit, once that one is set."""
    m = c.modules[L.module]
    a = _anchor(c, m)
    if a is not None and c.modules[a].base is not None:
        o = c.modules[a]
        m.base = o.lots[o.spec.exit].h - ANCHOR_DROP - m.lots[m.spec.entry].mdh
        for M_ in m.lots.values():
            M_.h = round((m.base + M_.mdh) * 2) / 2
        return
    m.base = L.h - L.mdh
    for M in m.lots.values():
        M.h = round((m.base + M.mdh) * 2) / 2


def repair(c, reached):
    """City.build's repair rounds: a module whose entry lot nothing reaches comes down, all of it,
    to what its best reached neighbour reaches (a jump's rise, a climb, or level across a wide
    alley). -> modules moved."""
    moved = 0
    for m in c.modules:
        a = _anchor(c, m)
        if a is not None and c.modules[a].base is not None:
            o = c.modules[a]
            want = round((o.lots[o.spec.exit].h - ANCHOR_DROP) * 2) / 2
            if abs(m.lots[m.spec.entry].h - want) > 0.01:
                m.base = want - m.lots[m.spec.entry].mdh
                for M_ in m.lots.values():
                    M_.h = round((m.base + M_.mdh) * 2) / 2
                moved += 1
            continue
    for m in c.modules:
        A = m.lots[m.spec.entry]
        if A.id in reached or A.kind != "building":
            continue
        best = None
        for P in c.lots:
            if P.id not in reached or P.kind != "building" or getattr(P, "module", None) is not None:
                continue
            f = C.facing(P, A, 3.0)
            if f is None or f[0] > 15.0:
                continue
            r = c._reach_from(P, A) if f[0] <= 9.0 else P.h
            if r is not None and (best is None or r > best):
                best = r
        if best is None or best >= A.h - 0.01:
            continue
        m.base = round(best * 2) / 2 - A.mdh
        for M in m.lots.values():
            M.h = round((m.base + M.mdh) * 2) / 2
        moved += 1
    return moved


def proxies(c):
    """gear_bridges(): each module's proxy catwalk at A's height, while the lines are planned."""
    for m in getattr(c, "modules", []):
        for sub in m.spec.subs:
            if not sub.get("strip") and not getattr(c, "proxy_on", False):
                continue
            A = m.lots[sub["entry"]]
            if A.kind != "building":
                continue
            if getattr(m.spec, "proxies", None) or sub["proxy"] is None:
                continue            # (the spec's own proxies, below; or none: the slow way is the line's own, the Lift's climbs)
            a0, a1, l0, l1 = sub["proxy"]
            x0, z0, x1, z1 = m.rect(a0, a1, *_lat(m, l0, l1))
            s = c.add(C.Surface("bridge", x0, z0, x1, z1, A.h))
            s.proxy, s.module = True, m.id
            if sub.get("strip"):
                # a strip's crossing stays in every line (its fixtures are built in its place); low:
                # it takes the drop or climb onto the exit lot
                s.strip, s.low = True, True
                s.strip_from, s.strip_to = m.lots[sub["entry"]].id, m.lots[sub["exit"]].id
        for (kind, a0, a1, l0, l1, dh, nm, low) in (getattr(m.spec, "proxies", None) or []):
            A = m.lots[m.spec.entry]
            x0, z0, x1, z1 = m.rect(a0, a1, *_lat(m, l0, l1))
            s = c.add(C.Surface(kind, x0, z0, x1, z1, A.h + dh, bld=m.lots[nm].id if nm else None))
            s.proxy, s.module, s.low = True, m.id, low


def lot_surfaces(c, L):
    """roofs_and_pieces(): the floors a module lot carries besides its roof (Spec.surfaces)."""
    m = c.modules[L.module]
    for (nm, kind, a0, a1, l0, l1, dh, attrs) in getattr(m.spec, "surfaces", ()):
        if nm != L.mrole:
            continue
        x0, z0, x1, z1 = m.rect(a0, a1, *_lat(m, l0, l1))
        s = c.add(C.Surface(kind, x0, z0, x1, z1, round((L.h - L.mdh + dh) * 2) / 2, bld=L.id))
        s.module = m.id
        for k, v in attrs.items():
            setattr(s, k, v)


def crosses(c, s):
    """gear_bridges(): surface s (a level bridge) runs into a module's footprint (its inner street:
    the slow way, the piece's lateral). A bridge onto the entry's or exit's outer side stops 0.5 m
    short. (8103: a level bridge A -> D2 over D1 took the slow way's drop out.)"""
    for m in getattr(c, "modules", []):
        a0, a1, l0, l1 = m.spec.foot
        x0, z0, x1, z1 = m.rect(a0, a1, *_lat(m, l0, l1))
        if s.x0 < x1 - 0.1 and s.x1 > x0 + 0.1 and s.z0 < z1 - 0.1 and s.z1 > z0 + 0.1:
            return True
    return False


GUARD = 14.0        # m of filler down a run-in's sides: with MARGIN, past the longest move (16 m)


def guards(a0, a1, l0, l1, w=GUARD):
    """Filler lots (no roof, the street's dark) down both sides of a run-in a0..a1 across l0..l1:
    the line can only come onto it from behind, along the piece (8106: a Sump's line jumped onto
    A from the side 15 m before the lip; no straight run at the piece)."""
    return [("Xlo", a0, a1, l0 - w, l0, 0.0, "filler"), ("Xhi", a0, a1, l1, l1 + w, 0.0, "filler")]


def drop_proxies(c):
    """make(): the proxies go (kind "gone"); -> the module surfaces every line may use."""
    c.proxy_on = False
    for s in c.surf:
        if getattr(s, "proxy", False) and not getattr(s, "strip", False):
            s.kind = "gone"
    return {s.id for s in c.surf if getattr(s, "module", None) is not None and s.kind != "gone"}


def is_module(L):
    return getattr(L, "module", None) is not None


def _seam(seed):
    """The helix seam heights() will draw (the city's own stream, right after the split)."""
    c = C.City(seed, box=BOX[0])
    c.split(0, 0, c.box, c.box)
    return c, c.rng.uniform(0, 2 * math.pi)


def ranked_sites(seed, name, fixed=(), k=24, pts=None):
    """Placements of module `name` (with the modules in `fixed` already carved), best connected
    first: [(theta, r, mirror)]."""
    c, seam = _seam(seed)
    c.seam = seam
    for k_, L in enumerate(c.lots):
        L.id = k_
    rng = random.Random(f"city:{seed}:modules:{name}:{len(fixed)}")
    c.modules = []
    for f in fixed:
        if f[1] == "xy":
            m = place_xy(c, spec_of(f[0]), f[2], f[3], f[4], f[5], len(c.modules))
        else:
            m = place(c, spec_of(f[0]), f[1], f[2], len(c.modules))
            m.mirror = f[3]
        c.lots, m.lots = _apply(c, m, c.lots)
        c.modules.append(m)
    spec = spec_of(name)
    out = []
    if pts is not None:
        # (not in the line's first stops: a piece starts 3 s in or later; not at its very end)
        if getattr(spec, "strip", None) is not None:
            import strips
            # (a strip's handedness is its fixtures': the mirror goes with the turn). Sites on the
            # main line, and round the helix (a 200 m strip seldom fits 18 m on from a stop)
            cand = [("xy", x, z, n, strips.mirror_for(n)) for (x, z, n) in pts[4:-2]]
            # TURNS between strips (owner): off the exit lot of a strip already placed, across a
            # 4 m street onto this one's entry lot, turned 90 degrees either way
            turns = []
            for o in c.modules:
                if getattr(o.spec, "strip", None) is None:
                    continue
                X = o.lots[o.spec.exit]
                n1 = o.F.n
                far = o.F.edge(X, True)
                lat = sum(o.F.lat_range(X)) / 2
                px, pz = o.F.xz(far + 14.0, lat)
                for n2 in ((-n1[1], n1[0]), (n1[1], -n1[0])):
                    turns.append(("xy", px, pz, n2, strips.mirror_for(n2)))
                # (or off its side: the runner turns on X and goes across a 4 m street sideways)
                l0, l1 = o.F.lat_range(X)
                for side, edge in ((1, l1), (-1, l0)):
                    n2 = (side, 0) if o.F.ax == 0 and False else None
                    # the lateral direction in the world: Frame lateral is z (travel along x) or x
                    n2 = (0, side) if o.F.ax == 0 else (side, 0)
                    qx, qz = o.F.xz(far - 10.0, edge + side * (4.0 + 5.0))
                    turns.append(("xy", qx, qz, n2, strips.mirror_for(n2)))
            cand = turns + cand
            for th, r, _ in sites(c, spec, rng, [getattr(o, "theta", -9.0) for o in c.modules]):
                mm = place(c, spec, th, r, len(c.modules))
                if mm is not None:
                    cand.append((None, th, r, None, strips.mirror_for(mm.F.n)))
        else:
            cand = [("xy", x, z, n, mir) for (x, z, n) in pts[4:-2] for mir in (False, True)]
    else:
        cand = [(None, th, r, mir) for th, r, mir in sites(c, spec, rng, [f[1] for f in fixed])]
    for key, u, v, w, mir in cand:
        if key == "xy":
            m = place_xy(c, spec, u, v, w, mir, len(c.modules))
        else:
            m = place(c, spec, u, v, len(c.modules))
        if m is None:
            continue
        m.mirror = mir
        a0, a1, l0, l1 = spec.foot
        x0, z0, x1, z1 = m.rect(a0, a1, *_lat(m, l0, l1))
        if x0 < 4.0 or z0 < 4.0 or x1 > c.box - 4.0 or z1 > c.box - 4.0:
            continue
        R = m.rect(a0 - MARGIN, a1 + MARGIN, *_lat(m, l0 - MARGIN, l1 + MARGIN))
        if any(not (L.x1 <= R[0] or L.x0 >= R[2] or L.z1 <= R[1] or L.z0 >= R[3]) for o in c.modules for L in o.lots.values()):
            continue
        Rf = m.rect(a0, a1, *_lat(m, l0, l1))
        if any(_hits(Rf, o.rect(o.spec.foot[0], o.spec.foot[1], *_lat(o, o.spec.foot[2], o.spec.foot[3]))) for o in c.modules):
            continue                # (another module's footprint: a strip's fixture body)
        lots, mine = _apply(c, m, c.lots)
        n, ok = _connected(c, lots, [mine[spec.entry], mine[spec.exit]])
        if ok:
            turn = key == "xy" and (key, u, v, w, mir) in [tuple(t) for t in locals().get("turns", [])]
            bonus = (10000 if turn else 0) + (5000 if getattr(spec, "strip", None) is not None and _turn_room(c, m) else 0)
            out.append((n + bonus, (key, u, v, w, mir) if key == "xy" else (u, v, mir)))
    out.sort(key=lambda x: -x[0])
    return [x for _, x in out[:k]]


def module_ok(c, m):
    """After City.build (proxies on): the move search from the lap's foot reaches every lot of the
    module's way (entry, its slow way, exit), the entry first."""
    import city as C_
    g = C_.Graph(c)
    roofs = [s for s in c.surf if s.kind == "roof"]
    st = min(roofs, key=lambda s: c.lots[s.bld].a)
    seen = C_.search(c, g, st.id, None)
    need = [L for nm, L in m.lots.items() if L.kind == "building" and nm not in getattr(m.spec, "unreached", ())]
    if not all(L.roof is not None and L.roof.id in seen for L in need):
        return False
    for sub in m.spec.subs:
        A, B = m.lots[sub["entry"]], m.lots[sub["exit"]]
        if A.roof is None or B.roof is None or seen[A.roof.id] >= seen[B.roof.id]:
            return False
    A, B = m.lots[m.spec.entry], m.lots[m.spec.exit]
    if getattr(m.spec, "strip", None) is not None:
        return True         # (a strip's safe ways are its fixtures': the proxy stays)
    # with the proxy gone, the slow way goes on its own: from A at the speed a line brings, over
    # the annex lots, onto B
    prox = [x for x in c.surf if getattr(x, "proxy", False) and x.module == m.id]
    kinds = [x.kind for x in prox]
    for x in prox:
        x.kind = "gone"
    try:
        g2 = C_.Graph(c)
        t, path = C_.search(c, g2, st.id, B.roof.id)
    finally:
        for x, k in zip(prox, kinds):
            x.kind = k
    if not path:
        return False
    blds = [c.surf[e["to"]].bld for e, _, _ in path]
    return all(m.lots[nm].id in blds for sub in m.spec.subs for nm in sub["slow"]) and A.id in blds


def on_main(c, mods):
    """After City.build: routes()' fastest line runs through each module's entry and exit, in
    order. -> (count on it, main time)."""
    g = C.Graph(c)
    start, goal, found = C.routes(c, g)
    if not found:
        return 0, None
    blds = [c.surf[start.id].bld] + [c.surf[e["to"]].bld for e, _, _ in found[0][1]]
    n = 0
    for m in mods:
        ok = True
        for sub in m.spec.subs:
            A, B = m.lots[sub["entry"]].id, m.lots[sub["exit"]].id
            ok = ok and A in blds and B in blds and blds.index(A) < blds.index(B)
        n += ok
    if hasattr(c, "goal_bld"):
        del c.goal_bld          # (routes() pins the goal: make() picks it afresh)
    return n, found[0][0]


KINDS = {"shutters": ["shutters_beat", "shutters_climb", "shutters_cascade"],
         "reach": ["reach_flat", "reach_wide"],
         "jaws": ["jaws_flat"],
         "fulcrum": ["fulcrum_seesaw", "fulcrum_gantry"]}


BOX = [270.0]          # the city's box while modules are placed (a strip city's is STRIP_BOX)
STRIP_BOX = 480.0      # owner: longer levels ("Sprint 60-90 s"); a two-fixture strip is ~300 m
# strip-length (docs/GEAR_BEATS.md "strip-length"): a strip city is laid out in each of these boxes
# and keeps the best (most pieces, then the main line nearest the owner's 60-90 s): a bigger box
# alone is a coin toss (8107 at 600: 3 strips, 76.6 s; 8102 at 600: no strip at all).
STRIP_BOXES = [float(b) for b in __import__("os").environ.get("GB_STRIP_BOXES", "480,600").split(",")]
T_KEEP = 0.75        # a placement keeps the main line at >= this share of the module-free city's


def slow_main(c, mods):
    """After City.build: on_main with EVERY proxy gone (what make() ships: drop_proxies, then each
    line re-searched over the modules' slow ways). 8104: the main line ran a module's slow way,
    walked back along its proxy (it ends 0.5 m off B's lip) and ran it again for the speed to
    jump on into the next module; with the proxies gone B was a dead end and the city had no
    route. -> (count on it, main time)."""
    prox = [(x, x.kind) for x in c.surf if getattr(x, "proxy", False) and x.kind != "gone" and not getattr(x, "strip", False)]
    for x, _ in prox:
        x.kind = "gone"
    try:
        return on_main(c, mods)
    finally:
        for x, k in prox:
            x.kind = k


def quota(t_main):
    return max(2, min(4, round(t_main / 11.0)))


# ---- parallel candidate sites (perf 2026-11-20) ------------------------------------------------
# Each candidate site's trial build and its checks depend only on (seed, plan kind, the modules
# placed so far + the candidate) and two globals set per city (BOX[0], strips.SEED), passed in
# explicitly; so the candidates can be built in forked workers, and _built takes the first one,
# in rank order, that passes: the pick, the trial count and so the city are the serial loop's.
# GB_TRIAL_WORKERS=1 (or GB_PLACE_DEBUG) runs the serial loop.

def trial_workers():
    v = os.environ.get("GB_TRIAL_WORKERS")
    if v:
        return max(1, int(v))
    return max(1, min((os.cpu_count() or 1) - 2, 8))


_POOL = [None]


def _pool():
    """The worker pool, forked once (warm imports, the native move graph already loaded) and
    reused for every site of every module."""
    if _POOL[0] is None:
        import atexit
        import multiprocessing as mp
        _POOL[0] = mp.get_context("fork").Pool(trial_workers())

        def _done(pool=_POOL[0]):
            pool.terminate()      # (a window's leftover candidates are of no use)
            pool.join()           # (reaped: their CPU shows in the build's rusage)
        atexit.register(_done)
    return _POOL[0]


def _globals():
    st = __import__("sys").modules.get("strips")
    return (BOX[0], st is not None, st.SEED if st is not None else None)


def _trial_check(state, seed, plan_kind, plan, t_base):
    """One candidate as the serial loop in _built checks it -> ("good", t, main points) or
    (why not, ...). Runs in a worker: the globals come in with it."""
    BOX[0] = state[0]
    if state[1]:
        import strips
        strips.SEED = state[2]
    c = _trial(seed, plan_kind, plan)
    if len(c.modules) != len(plan) or not all(module_ok(c, m) for m in c.modules):
        return ("carve", len(c.modules), None)
    n, t = on_main(c, c.modules)
    if t_base and t is not None and t < T_KEEP * t_base:
        return ("keep", t, None)
    if n == len(c.modules) and slow_main(c, c.modules)[0] == len(c.modules) and strip_skip_ok(c, t):
        return ("good", t, main_points(c))
    return ("main", n, None)


def _first_good(seed, plan_kind, fixed, entries, t_base):
    """The candidates' checks in the pool, a window of workers' worth in flight, read in rank
    order -> (index of the first good one or None, its t, its main points, candidates read)."""
    pool, w = _pool(), trial_workers()
    st = _globals()
    jobs = {}
    nxt = 0
    for k in range(len(entries)):
        while nxt < len(entries) and nxt < k + w:
            jobs[nxt] = pool.apply_async(_trial_check, (st, seed, plan_kind, fixed + [entries[nxt]], t_base))
            nxt += 1
        res = jobs.pop(k).get()
        if res[0] == "good":
            return k, res[1], res[2], k + 1
    return None, None, None, len(entries)


def _trial(seed, plan_kind, fixed):
    c = C.City(seed, box=BOX[0], plan=plan_kind)
    c.slots_on, c.modules_on, c.proxy_on = True, True, True
    c.module_plan = list(fixed)
    c.build()
    return c


def spec_of(name):
    """A spec by name: a registered one, or a chain strip "chain:a+b[+c]" of registered ones."""
    if name.startswith("chain:"):
        parts = name[6:].split("+")
        return chain(name, [spec_of(p) for p in parts])
    if name.startswith("strip:"):
        import strips
        return strips.spec(name, name[6:].split("+"))
    if name not in SPECS:
        load_specs()
    return SPECS[name]()


def kind_of(name):
    if name.startswith("strip:"):
        import composed
        return [composed.FX[p]["kind"] for p in name[6:].split("+")]
    return [spec_of(p).kind for p in name[6:].split("+")] if name.startswith("chain:") else [spec_of(name).kind]


ACCEPTED = pathlib.Path(__file__).resolve().parents[2] / "qa/out/pieces/accepted_kinds.json"
SHUTTERS_EVERY = 3      # the Shutters in at most one city in three (owner: they were all five accepted pieces)


def accepted_counts():
    """Bot-accepted pieces per kind so far (measure_pieces writes it): the picker tries the kinds
    with fewest first."""
    try:
        return json.loads(ACCEPTED.read_text())
    except Exception:       # noqa: BLE001 (none measured yet)
        return {}


def pick_queue(seed, rng, pool=None):
    """The variety picker's order of tries (docs/GEAR_BEATS.md "Variety picker"): first chain
    strips of two different kinds (the city's hero: two pieces it can't skip), then single
    modules; kinds with the fewest bot-accepted pieces first (ties shuffled); the Shutters only
    in one seed in SHUTTERS_EVERY. -> [(names to try, kinds)], each entry one module."""
    load_specs()
    pool = {k: list(v) for k, v in (pool or KINDS).items()}
    if seed % SHUTTERS_EVERY != 0:
        pool.pop("shutters", None)
    acc = accepted_counts()
    kinds = list(pool)
    rng.shuffle(kinds)
    kinds.sort(key=lambda k: acc.get(k, 0))
    for k in kinds:
        rng.shuffle(pool[k])
    q = []
    # chains: pairs of different kinds, the less-accepted first; one variant each
    pairs = [(a, b) for ia, a in enumerate(kinds) for b in kinds[ia + 1:]]
    for a, b in pairs[:4]:
        first, second = (a, b) if rng.random() < 0.5 else (b, a)
        if first == "shutters":
            first, second = second, first          # (a facade's exit is short: the street goes first)
        q.append(([f"chain:{pool[first][0]}+{pool[second][0]}"], [first, second]))
    for k in kinds:
        q.append((pool[k], [k]))
    return q


# fixtures whose SAFE line the ace fails in a city strip (round 4: 8120 / 8110 / 8106's Piston
# strips die on the 11.8 m drop to the pad, 5 m wide of it; 8111's seesaw safe line): out of the
# pool until tools/procgen/strip_fx.py proves them (env GB_STRIP_SKIP overrides, "" = none). The Piston
# strips are back (strip-m1: deck out 6 m, column wall open 12 m short of B's end; strip_fx PASS)
STRIP_SKIP = set(x for x in os.environ.get("GB_STRIP_SKIP", "fulcrum_seesaw").split(",") if x)
STRIP_PAIRS = 6        # pairs of kinds tried as two-fixture strips before single ones


def strip_queue(seed, rng):
    """The variety picker for fixture strips (strips.py; docs/GEAR_BEATS.md "Variety picker"):
    composed.FX's fixtures by kind; two-fixture strips of two different kinds first (the less
    accepted kinds first, ties shuffled), then single-fixture strips; the Shutters in one seed in
    SHUTTERS_EVERY. -> [(names to try, kinds)]."""
    import composed
    pool = {}
    for name, fx in composed.FX.items():
        if name in STRIP_SKIP:
            continue
        pool.setdefault(fx["kind"], []).append(name)
    if seed % SHUTTERS_EVERY != 0:
        pool.pop("shutters", None)
    acc = accepted_counts()
    kinds = list(pool)
    rng.shuffle(kinds)
    kinds.sort(key=lambda k: acc.get(k, 0))
    for k in kinds:
        rng.shuffle(pool[k])
    q = []
    pairs = [(a, b) for ia, a in enumerate(kinds) for b in kinds[ia + 1:]]
    for a, b in pairs[:STRIP_PAIRS]:
        if rng.random() < 0.5:
            a, b = b, a
        q.append(([f"strip:{pool[a][0]}+{pool[b][0]}"], [a, b]))
    for k in kinds:
        q.append(([f"strip:{v}" for v in pool[k]], [k]))
    return q


SKIP_MARGIN = 2.0      # s a way round the city's strips must lose (8103: r2 skipped a strip, 4.8 s faster)


def strip_skip_ok(c, t_main):
    """Skip-proofing for fixture strips: with every strip crossing gone, the city's best line from
    its start to its goal is SKIP_MARGIN s slower than the line through them, or there is none
    (the strips are the only links between their neighbours)."""
    px = [x for x in c.surf if getattr(x, "strip", False) and x.kind != "gone"]
    if not px or t_main is None:
        return True
    g = C.Graph(c)
    start, goal, found = C.routes(c, g)
    if hasattr(c, "goal_bld"):
        del c.goal_bld
    if not found:
        return True
    for x in px:
        x.kind = "gone"
    try:
        t, path = C.search(c, C.Graph(c), start.id, goal.id)
    finally:
        for x in px:
            x.kind = "bridge"
    return not path or t >= found[0][0] + SKIP_MARGIN


def strip_quota(t_main):
    """Owner: longer levels (60-90 s), as many pieces as fit: ~round(T/12) capped at 6, with T the
    run the city is aiming for (STRIP_T): the planner's T crosses each strip on its proxy, well
    under the fixtures' real times, so a quota from it stops a 40 s city at three pieces."""
    return max(2, min(STRIP_QMAX, round(max(t_main, STRIP_T) / 12.0)))


STRIP_T = 75.0         # s: the owner's "Sprint 60-90 s", the middle
STRIP_QMAX = 7         # strip-length: quota cap (owner: 6-7)


def built(seed, plan_kind, names, log):
    """make(): a City with modules carved in and built. names: spec names to place in order, or
    ["auto"]: the variety picker (pick_queue): chain strips of two kinds first, then single
    modules, no kind twice in a city, until the city holds quota(T_main) pieces (clamp(round(T/11),
    2, 4), T from the trial build's main line). Each module goes at the first site (best connected
    first) where the built city's move search runs through it and routes()' fastest line takes it,
    entry before exit. -> City (built)."""
    load_specs()            # (the kinds' own module specs: Kind.modules())
    rng = random.Random(f"city:{seed}:modules:pick")
    strips_mode = names == ["strips"] or any(n.startswith("strip:") for n in names)
    if strips_mode and len(STRIP_BOXES) > 1:
        best = None
        for b in STRIP_BOXES:
            c = _built(seed, plan_kind, names, log, b)
            sc = strip_score(c)
            if best is None or sc > best[0]:
                best = (sc, c)
        BOX[0] = best[1].box
        best[1].log[0] += f" (best of boxes {', '.join(f'{b:.0f}' for b in STRIP_BOXES)})"
        return best[1]
    return _built(seed, plan_kind, names, log, STRIP_BOXES[0] if strips_mode else 270.0)


def strip_score(c):
    """strip-length: a strip city's grade across boxes: pieces placed, then its planned main line's
    distance from the owner's 60-90 s (none placed: worst)."""
    n = sum(len(getattr(m.spec, "subs", [{}])[0].get("kinds", [m.spec.kind])) for m in getattr(c, "modules", []) or [])
    t = getattr(c, "_t_main", None) or 0.0
    off = 0.0 if 60.0 <= t <= 90.0 else min(abs(t - 60.0), abs(t - 90.0))
    return (n, -off)


def _built(seed, plan_kind, names, log, box):
    load_specs()
    rng = random.Random(f"city:{seed}:modules:pick")
    strips_mode = names == ["strips"] or any(n.startswith("strip:") for n in names)
    BOX[0] = box
    auto = names in (["auto"], ["strips"])
    queue = (strip_queue(seed, rng) if names == ["strips"] else pick_queue(seed, rng)) if auto else [([n], kind_of(n)) for n in names]
    q_of = strip_quota if strips_mode else quota
    fixed, tried, t_main = [], 0, None
    used = set()
    n_pieces = 0
    base = _trial(seed, plan_kind, [])
    t_base = on_main(base, [])[1]
    pts = main_points(base)
    for variants, kinds in queue:
        if auto and t_main is not None and n_pieces >= q_of(t_main):
            break
        if auto and used & set(kinds):
            continue                            # (no kind twice in a city)
        good = None
        par = trial_workers() > 1 and not os.environ.get("GB_PLACE_DEBUG")
        for name in variants:
            sites = ranked_sites(seed, name, fixed, k=12 if name.startswith("strip:") else 8 if name.startswith("chain:") else (16 if auto else 24), pts=pts)
            if par:
                entries = [(name,) + tuple(site) for site in sites]
                i, t, p, n_read = _first_good(seed, plan_kind, fixed, entries, t_base)
                tried += n_read
                if i is not None:
                    good, t_main = entries[i], t
                    pts = p
                    break
                continue
            for site in sites:
                entry = (name,) + tuple(site)
                c = _trial(seed, plan_kind, fixed + [entry])
                tried += 1
                dbg = os.environ.get("GB_PLACE_DEBUG")
                if len(c.modules) != len(fixed) + 1 or not all(module_ok(c, m) for m in c.modules):
                    if dbg:
                        print("place:", name, "carve/module_ok", len(c.modules), flush=True)
                    continue
                n, t = on_main(c, c.modules)
                if t_base and t is not None and t < T_KEEP * t_base:
                    if dbg:
                        print("place:", name, "T_KEEP", t, flush=True)
                    continue            # (8102 + piston: the module cut the lap, an 11 s line through it)
                if dbg:
                    print("place:", name, "on_main", n, "of", len(c.modules), flush=True)
                if n == len(c.modules) and slow_main(c, c.modules)[0] == len(c.modules) and strip_skip_ok(c, t):
                    good, t_main = entry, t
                    pts = main_points(c)
                    break
            if good is not None:
                break
        if good is not None:
            fixed.append(good)
            used |= set(kinds)
            n_pieces += len(kinds)
    c = _trial(seed, plan_kind, fixed)
    c._t_main = t_main
    c.log.insert(0, f"modules: {len(fixed)} placed ({', '.join(f[0] for f in fixed)}; {tried} trial builds"
                    + (f", quota {q_of(t_main)} at T {t_main:.1f}s" if t_main else "") + f", box {BOX[0]:.0f})")
    return c


def surfaces(c):
    """roofs_and_pieces(): module surfaces beyond the roofs (a spec's `surfs`: open storeys,
    ledges, door stubs; tools/procgen/module_surfs.py)."""
    for m in getattr(c, "modules", []):
        if getattr(m.spec, "surfs", None):
            import module_surfs
            module_surfs.surfaces(c, m)
