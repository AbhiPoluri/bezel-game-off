"""Noir Streets: a New York street district for the city planner (owner 2026-11-20: "make a new gen
based on this one but its only the streets of new york kinda thing for the noir aesthetic").

    python3 -I tools/procgen/nyc.py 9001 [--fixture]     # plan only: prints the routes

The run is at street level and up to the low walk-up roofs: sidewalks, parked cars, kiosks,
loading docks, sidewalk sheds, fire escapes, 4-6 storey roofs, and back down. No trains and no
tracks. This module lays the district out as the planner's own pieces (city.Lot, city.Surface,
extra masses) and leaves the planning to city.py as it is: city.Graph (native movegraph), city.search
(native search) and city_build.waypoints for the bot. Nothing in city.py changes.

The course (one template, the seed picks its sizes and which way it turns):
  1. Avenue W, out of the start: a wide straight. Rush-only road plates over a street-works trench
     (too long to jump: you are in Rush or you fall), a stalled jam across the intersection to vault.
  2. A T at the cross street: turn into it. Narrower, parked cars both sides, stoops and docks.
     The street dead-ends at a walk-up across its end.
  3. The climb: a loading dock (1.1 m), a newsstand (2.2 m), a sidewalk shed (3.3 m), all vaults,
     then the fire escape's landings, one storey at a time, up onto the dead end's roof.
  4. The roofs: walk-up roofs a storey up or down from each other, an airshaft to jump, and a
     one-storey taxpayer at the avenue frontage to drop onto.
  5. Avenue E: drop into the avenue, turn, and run it back with another trench and jam to the goal.

Pieces carry "role" (street, sidewalk, car, newsstand, dock, stoop, shed, awning, landing, pier,
mailbox, subway, plate, hoarding, walkup, taxpayer, tower) so an art style can dress them later.

Rules kept: never brake (the planner's model: turns only on floors with room for them, every
move but a walk straight on); nothing floats (every solid stands on the street or hangs on a
facade); no railings; no lettering. The street is a floor, so it is reachable everywhere: the
streets off the route end in walls (hoardings, buildings) no lip reach gets over, and every pit
(a trench, an airshaft) drops below the kill plane.

Heights (data/procgen/envelope.json): vault_max 1.15 m, so the runnable furniture steps by 1.1 m
(car 1.1, newsstand 2.2, shed 3.3); a fire-escape storey is 3.3 m, a climb (planner CLIMB_MAX 3.7).
A real 1940s sedan's roof is ~1.55 m: as collision that is a climb (a dead stop at the face), so a
car here is its 1.1 m body; the cabin is for the art to suggest, not to stand on.
"""
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
import city as C  # noqa: E402

STOREY = 3.3
# A fire escape's step (landing to landing, and onto the roof at the top): a climb from a standing
# jump tops out with the feet ~2.3 m up (envelope "climbs"), and the bot presses again for the pop
# only once its feet are within 0.6 m of the lip; a 3.3 m storey popped only when a press in the
# air had armed it (9001: stuck at the top). 2.75 pops every time.
FE_STEP = 2.75
PARAPET = 1.0
DEEP = -30.0         # building masses go down to here (the pits are dark under the street)
KILL_Y = -8.0
CAR = (1.9, 4.8, 1.1)          # width, length, height (runnable body)
GAP_SEAL = 0.45                # gaps in a jam row: nobody (0.8 m) passes, no floor between


class Box(C.Rect):
    """A solid for the map (and, if `mass`, for the planner's flights)."""

    def __init__(self, x0, z0, x1, z1, y0, y1, role, band=-1, **kw):
        self.x0, self.z0, self.x1, self.z1, self.y0, self.y1 = x0, z0, x1, z1, y0, y1
        self.role, self.band = role, band
        self.kw = kw


def walkup_h(n):
    return round(n * STOREY + PARAPET, 2)


class Nyc:
    """Duck-types city.City for Graph / search / waypoints: lots, surf, walls, extra_masses."""

    def __init__(self, seed):
        self.seed = seed
        self.rng = random.Random(f"nyc:{seed}")
        self.lots, self.surf, self.walls, self.extra_masses, self.log = [], [], [], [], []
        self.solids = []         # every Box the map builds (buildings are built from lots)
        self.voids = []          # pits: no floor, no land (x0, z0, x1, z1)
        self.corridors = []      # (x0, z0, x1, z1, axis, cuts): street floor regions
        self.items = []          # footprints on the street (no floor under them): Box
        self.keepouts = []       # (x0, z0, x1, z1): no floor (under a fire escape, an awning)
        self.fixed_h = {}        # land rect -> fixed height (the course's own buildings)
        self.notes = {}

    # ---- pieces -------------------------------------------------------------------------------
    def add_surf(self, kind, x0, z0, x1, z1, h, bld=None, band=-1, face=None, role=None):
        s = C.Surface(kind, x0, z0, x1, z1, h, bld=bld, band=band, face=face)
        s.role = role
        s.id = len(self.surf)
        self.surf.append(s)
        return s

    def add_lot(self, x0, z0, x1, z1, h, kind="building", role="walkup"):
        L = C.Lot(x0, z0, x1, z1)
        L.h, L.kind, L.role = h, kind, role
        L.id = len(self.lots)
        self.lots.append(L)
        return L

    def item(self, x0, z0, x1, z1, h, role, band=-1, runnable=True, **kw):
        """Street furniture: a solid box from the street up to h, its top a floor (a lot, so it
        blocks flights as a building does), and no street floor under it."""
        L = self.add_lot(x0, z0, x1, z1, h, kind="building", role=role)
        b = Box(x0, z0, x1, z1, 0.0, h, role, band, **kw)
        self.solids.append(b)
        self.items.append(b)
        if runnable:
            self.add_surf("roof", x0, z0, x1, z1, h, bld=L.id, band=band, role=role)
        return L

    def hang(self, x0, z0, x1, z1, y0, y1, role, surf_kind="ledge", face=None, band=-1, keepout=True):
        """Something on a facade (a landing, an awning): solid y0..y1, its top a floor, the street
        under it left without floor (no surface may sit under another in plan)."""
        self.solids.append(Box(x0, z0, x1, z1, y0, y1, role, band))
        self.extra_masses.append((Box(x0, z0, x1, z1, y0, y1, role), [(y0, y1)]))
        if keepout:
            self.keepouts.append((x0, z0, x1, z1))
        if surf_kind:
            return self.add_surf(surf_kind, x0, z0, x1, z1, y1, band=band, face=face, role=role)

    # ---- street floors ------------------------------------------------------------------------
    def floors(self):
        """Each corridor's floor: bands along its axis cut at every footprint's edges, each band the
        stretches across it with no footprint, void or keepout; consecutive bands with the same
        stretches merged (big floors: a turn needs room on the floor you're on)."""
        holes = [(b.x0, b.z0, b.x1, b.z1) for b in self.items] + self.keepouts + list(self.voids)
        for (x0, z0, x1, z1, ax, cuts, *lanes) in self.corridors:
            a0, a1, c0, c1 = (z0, z1, x0, x1) if ax == "z" else (x0, x1, z0, z1)
            bounds = sorted({c0, c1} | {k for k in (lanes[0] if lanes else ()) if c0 < k < c1})
            for l0, l1 in zip(bounds, bounds[1:]):
                self._lane(holes, ax, a0, a1, l0, l1, cuts)

    def _lane(self, holes, ax, a0, a1, c0, c1, cuts):
        x0, z0, x1, z1 = (c0, a0, c1, a1) if ax == "z" else (a0, c0, a1, c1)
        if True:
            mine = []
            for hx0, hz0, hx1, hz1 in holes:
                if hx0 < x1 - 1e-6 and hx1 > x0 + 1e-6 and hz0 < z1 - 1e-6 and hz1 > z0 + 1e-6:
                    ha0, ha1, hc0, hc1 = (hz0, hz1, hx0, hx1) if ax == "z" else (hx0, hx1, hz0, hz1)
                    mine.append((max(ha0, a0), min(ha1, a1), max(hc0, c0), min(hc1, c1)))
            ks = sorted({a0, a1} | {k for h in mine for k in h[:2]} | {k for k in cuts if a0 < k < a1})
            bands = []
            for u0, u1 in zip(ks, ks[1:]):
                if u1 - u0 < 1e-6:
                    continue
                um = (u0 + u1) / 2
                cov = sorted((hc0, hc1) for ha0, ha1, hc0, hc1 in mine if ha0 <= um <= ha1)
                free, c = [], c0
                for hc0, hc1 in cov:
                    if hc0 > c + 1e-6:
                        free.append((c, hc0))
                    c = max(c, hc1)
                if c1 > c + 1e-6:
                    free.append((c, c1))
                free = [(round(p, 3), round(q, 3)) for p, q in free if q - p >= 0.8]
                hard = any(abs(u0 - k) < 1e-6 for k in cuts)
                if bands and bands[-1][2] == free and not hard:
                    bands[-1][1] = u1
                else:
                    bands.append([u0, u1, free])
            for u0, u1, free in bands:
                if u1 - u0 < 0.8:
                    continue
                for p, q in free:
                    if ax == "z":
                        self.add_surf("roof", p, u0, q, u1, 0.0, role="street")
                    else:
                        self.add_surf("roof", u0, p, u1, q, 0.0, role="street")

    # ---- land and buildings -------------------------------------------------------------------
    def land(self, bbox, open_rects):
        """Everything in bbox that is not street or void, as walk-up lots shoulder to shoulder:
        the plan's breakpoints make a grid; each land cell is cut into 7-12 m frontages along its
        longer side (and in two rows across if it is deep). Heights are storeys, relaxed so no
        roof sits more than a storey under all its neighbours (no roof is a pit you can't climb
        out of: a lip over ~5 m can't be reached)."""
        rng = self.rng
        X0, Z0, X1, Z1 = bbox
        xs, zs = {X0, X1}, {Z0, Z1}
        for r in open_rects + self.voids + [k for k in self.fixed_h]:
            xs |= {r[0], r[2]}
            zs |= {r[1], r[3]}
        xs, zs = sorted(x for x in xs if X0 <= x <= X1), sorted(z for z in zs if Z0 <= z <= Z1)

        def inside(px, pz, rs):
            return any(r[0] - 1e-6 <= px <= r[2] + 1e-6 and r[1] - 1e-6 <= pz <= r[3] + 1e-6 for r in rs)
        cells = []
        for xa, xb in zip(xs, xs[1:]):
            for za, zb in zip(zs, zs[1:]):
                cx, cz = (xa + xb) / 2, (za + zb) / 2
                if xb - xa < 0.5 or zb - za < 0.5 or inside(cx, cz, open_rects + self.voids):
                    continue
                cells.append((xa, za, xb, zb))
        out = []
        for (xa, za, xb, zb) in cells:
            fixed = next((v for r, v in self.fixed_h.items() if r[0] - 1e-6 <= (xa + xb) / 2 <= r[2] + 1e-6
                          and r[1] - 1e-6 <= (za + zb) / 2 <= r[3] + 1e-6), None)
            if fixed is not None:
                out.append(((xa, za, xb, zb), fixed))
                continue
            w, d = xb - xa, zb - za
            # frontage runs along the longer side
            along_x = w >= d
            span, depth = (w, d) if along_x else (d, w)
            rows = [(0.0, depth)] if depth < 40 else [(0.0, depth / 2), (depth / 2, depth)]
            for r0, r1 in rows:
                k = 0.0
                while k < span - 0.01:
                    fw = rng.uniform(7.0, 12.0)
                    if span - (k + fw) < 6.0:
                        fw = span - k
                    if along_x:
                        out.append(((xa + k, za + r0, xa + k + fw, za + r1), None))
                    else:
                        out.append(((xa + r0, za + k, xa + r1, za + k + fw), None))
                    k += fw
        return out

    def raise_lots(self, rects, street_rects, ring):
        """Lots from land rects: storeys 4-6 (walk-ups), a corner on two streets 8-12 (a tower: no
        one stands on it), the outer ring 10-24 (the skyline). Fixed heights stay."""
        rng = self.rng
        n = {}
        kind = {}

        def touches(r, s, pad=0.05):
            return r[0] <= s[2] + pad and r[2] >= s[0] - pad and r[1] <= s[3] + pad and r[3] >= s[1] - pad
        for i, (r, fixed) in enumerate(rects):
            if fixed is not None:
                n[i], kind[i] = fixed, "fixed"
                continue
            fr = sum(1 for s in street_rects if touches(r, s))
            if not (ring[0] <= (r[0] + r[2]) / 2 <= ring[2] and ring[1] <= (r[1] + r[3]) / 2 <= ring[3]):
                n[i], kind[i] = rng.randint(10, 24), "tower"
            elif fr >= 2 and rng.random() < 0.6:
                n[i], kind[i] = rng.randint(8, 12), "tower"
            else:
                n[i], kind[i] = rng.choice([4, 4, 5, 5, 6]), "walkup"
        # relax: a walk-up roof is at most a storey under its lowest-reaching neighbour's... i.e.
        # every walk-up has a neighbour (walk-up or fixed) at most one storey over it
        nb = {i: [j for j, (s, _) in enumerate(rects) if j != i and touches(r, s) and
                  (min(r[2], s[2]) - max(r[0], s[0]) > 1.2 or min(r[3], s[3]) - max(r[1], s[1]) > 1.2)]
              for i, (r, _) in enumerate(rects)}
        for _ in range(8):
            for i in n:
                if kind[i] != "walkup":
                    continue
                walk = [n[j] for j in nb[i] if kind[j] in ("walkup",) or (kind[j] == "fixed" and isinstance(n[j], int))]
                if walk and min(walk) > n[i] + 1:
                    n[i] = min(walk) - 1
                if walk and max(walk) < n[i] - 1 and all(kind[j] != "fixed" for j in nb[i]):
                    pass
        for i, (r, fixed) in enumerate(rects):
            v = n[i]
            if kind[i] == "fixed":
                h, role = (v[0], v[1]) if isinstance(v, tuple) else (walkup_h(v), "walkup")
                L = self.add_lot(*r, h, role=role)
                self.add_surf("roof", *r, h, bld=L.id, role=role)
            elif kind[i] == "tower":
                L = self.add_lot(*r, walkup_h(v), kind="tower", role="tower")
            else:
                L = self.add_lot(*r, walkup_h(v), role="walkup")
                self.add_surf("roof", *r, L.h, bld=L.id, role="walkup")


# ---- the course ---------------------------------------------------------------------------------

def district(seed):
    c = Nyc(seed)
    rng = c.rng
    AW = round(rng.uniform(24.0, 28.0), 1)       # avenue kerb to kerb
    SW = 5.0                                     # avenue sidewalk
    CW = round(rng.uniform(15.0, 18.0), 1)       # cross street kerb to kerb
    CSW = 4.0
    PL = 2.4                                     # parking lane
    AT = AW / 2 + SW                             # avenue half width, wall to wall
    CT = CW / 2 + CSW
    Zs = 0.0
    Z1 = round(rng.uniform(100.0, 110.0), 1)     # the stub cross street (a jam), past the first trench
    Z2 = round(Z1 + rng.uniform(74.0, 86.0), 1)  # the route's cross street
    k_fe = rng.choice([3, 3, 4])                 # fire escape landings
    LX = round(rng.uniform(86.0, 104.0), 1)      # cross street from the avenue wall to the dead end
    XW = 0.0
    G = XW + AT + LX                             # the dead end's west face
    gate_w = round(rng.uniform(10.0, 14.0), 1)
    shaft = round(rng.uniform(3.8, 5.0), 1)      # the airshaft across the roofs (jumped at ~10 m/s off the climb: 5.9 was out of reach, 9007)
    mid_w = round(rng.uniform(16.0, 24.0), 1)    # walk-ups between the shaft and the taxpayer
    tax_w = round(rng.uniform(14.0, 18.0), 1)    # (a drop at speed carries ~11 m)
    XE_wall = G + gate_w + shaft + mid_w + tax_w
    XE = XE_wall + AT
    ZN = Z2 + CT                                 # avenue W's north end (the far wall of the T)
    ZE_n = ZN + round(rng.uniform(20.0, 30.0), 1)
    c.notes.update(AW=AW, CW=CW, Z1=Z1, Z2=Z2, k_fe=k_fe, LX=LX, G=G, XE=XE)

    # streets (corridors): avenue W, the T's cross street, avenue E; stubs at Z1
    STUB = round(rng.uniform(18.0, 24.0), 1)
    corr = []
    # (lanes: a floor is banded on its own lane's pieces only, so the roadway stays one long floor;
    # a sideways step onto another lane turns the runner that way, so the lanes a line turns
    # off are merged: avenue E's west side with its road (the drop in), the T street's north
    # side with its road (the climb is on it))
    corr.append((XW - AT, Zs, XW + AT, ZN, "z", [Zs + 14.0], [XW - AW / 2 + PL, XW + AW / 2 - PL]))
    corr.append((XW + AT, Z2 - CT, G, Z2 + CT, "x", [], [Z2 - CW / 2 + PL]))
    corr.append((XE - AT, Zs, XE + AT, ZE_n, "z", [Zs + 14.0, Z2 - CT, Z2 + CT], [XE + AW / 2 - PL]))
    for xc, sg in ((XW, -1), (XW, 1), (XE, -1), (XE, 1)):
        a = xc + sg * AT
        b = a + sg * STUB
        corr.append((min(a, b), Z1 - CT, max(a, b), Z1 + CT, "x", []))
        # the stub ends in a hoarding (7 m: over any lip reach from the street or a car)
        e0 = b - 0.6 if sg > 0 else b
        c.solids.append(Box(e0, Z1 - CT, e0 + 0.6, Z1 + CT, 0.0, 7.0, "hoarding"))
        c.add_lot(e0, Z1 - CT, e0 + 0.6, Z1 + CT, 7.0, kind="building", role="hoarding")
        c.keepouts.append((e0, Z1 - CT, e0 + 0.6, Z1 + CT))
        # (a lot with no roof surface: it blocks flights, nobody stands on it)
    c.corridors = corr

    # ---- avenue W: trench + Rush plates, the jam at Z1 ----
    def trench(xc, z0, z1, band):
        """Street works across an avenue: a pit, and road plates over it in one gear only."""
        # (the plates stop short of the pit's lips: a jump on and a jump off. The planner never
        # walks off a gear-only floor onto an every-gear one, only through the air)
        c.voids.append((xc - AT, z0, xc + AT, z1))
        p0, p1 = z0 + 1.6, z1 - 1.6
        c.solids.append(Box(xc - AT + 0.3, p0, xc + AT - 0.3, p1, DEEP, 0.0, "plate", band, nogear=True))
        c.add_surf("roof", xc - AT + 0.3, p0, xc + AT - 0.3, p1, 0.0, band=band, role="plate")
        # (the plates stand on a fill down into the dark, in their gear only: nothing floats; in
        # the other gears the dig is open)

    TW = round(rng.uniform(11.0, 12.5), 1)       # over the 8.4 m a full-flow jump reaches
    tz = round(rng.uniform(Z1 + CT + 28.0, Z2 - CT - TW - 10.0), 1)
    trench(XW, tz, tz + TW, 2)
    # and one before the jam, where the run from the start has built Rush (~63 m from 8.3 m/s)
    tz0 = round(rng.uniform(Zs + 70.0, max(Zs + 70.0, Z1 - CT - TW - 3.0)), 1)
    trench(XW, tz0, tz0 + TW, 2)

    def jam(xc, zc):
        """A stalled jam across the whole avenue at an intersection: cars nose to nose across the
        road, a kiosk on each sidewalk, queued cars down each stub to its hoarding."""
        n = int((2 * AT + GAP_SEAL) // (CAR[0] + GAP_SEAL))
        w = (2 * AT - (n - 1) * GAP_SEAL) / n
        x = xc - AT
        for i in range(n):
            role = "taxi" if rng.random() < 0.35 else "car"
            if i == 0 or i == n - 1:
                role = "kiosk"      # (a kiosk at the building line, car height: the stubs open there)
            c.item(x, zc - CAR[1] / 2, x + w, zc + CAR[1] / 2, CAR[2], role, yaw=0.0)
            x += w + GAP_SEAL
        for sg in (-1, 1):
            a = xc + sg * AT
            k = 0.0
            while k < STUB - 0.6 - 0.3:
                L_ = min(CAR[1], STUB - 0.6 - k)
                p0 = a + sg * (k + GAP_SEAL if k else 0.0)
                p1 = p0 + sg * L_
                c.item(min(p0, p1), zc - CAR[0] / 2, max(p0, p1), zc + CAR[0] / 2, CAR[2], "car", yaw=90.0)
                k += L_ + GAP_SEAL
    jam(XW, Z1)

    # parked cars along the avenue kerbs (off the line, both sides), a few sidewalk pieces
    def parked(xc, z0, z1, side_x, along="z", keep=()):
        k = z0 + rng.uniform(2.0, 8.0)
        while k + CAR[1] < z1:
            if not any(a - 3.0 < k + CAR[1] and k < b + 3.0 for a, b in keep):
                if along == "z":
                    xa = side_x
                    c.item(min(xa, xa + 1.9 * (1 if xa < xc else -1)), k, max(xa, xa + 1.9 * (1 if xa < xc else -1)), k + CAR[1],
                           CAR[2], rng.choice(["car", "car", "taxi"]), yaw=0.0)
                else:
                    za = side_x
                    c.item(k, min(za, za + 1.9 * (1 if za < xc else -1)), k + CAR[1], max(za, za + 1.9 * (1 if za < xc else -1)),
                           CAR[2], rng.choice(["car", "car", "taxi"]), yaw=90.0)
            k += CAR[1] + rng.uniform(1.5, 9.0)
    for side in (-1, 1):
        kx = XW + side * (AW / 2 - 0.25)          # kerb line, the car on the road side of it
        parked(XW, Zs + 16.0, Z1 - CT - 2.0, kx, keep=[(tz0, tz0 + TW)])
        parked(XW, Z1 + CT + 2.0, tz - 4.0, kx)
        parked(XW, tz + TW + 4.0, Z2 - CT - 2.0, kx)

    # ---- the cross street (x): parked cars both sides, then the climb on its north side ----
    zn = Z2 + CT                                  # its north building line
    zsb = Z2 - CT
    fe_x1 = G
    FE_D = 3.0           # landing depth: the line 1.5 m off the facade (a wall-run catches at ~1.05 m)
    TOP_L = 4.0          # the top landing (2.6: the pop's hop met the face with no jump and climbed nowhere; 7: the jump came 2 m out)
    fe_x0 = G - 4.0 * (k_fe - 1) - TOP_L
    shed_x0 = round(fe_x0 - rng.uniform(10.0, 16.0), 2)
    ns_x0 = shed_x0 - 3.0
    dock_x0 = ns_x0 - 3.0
    climb_zone = (dock_x0 - 12.0, fe_x1)
    # a Drift trench down the cross street (out of the T at ~12.5 m/s: the slow street's gear)
    xt_lo, xt_hi = XW + AT + 18.0, dock_x0 - 14.0 - TW
    if xt_hi >= xt_lo:
        xt = round(rng.uniform(xt_lo, xt_hi), 1)
        c.voids.append((xt, zsb, xt + TW, zn))
        c.solids.append(Box(xt + 1.6, zsb + 0.3, xt + TW - 1.6, zn - 0.3, DEEP, 0.0, "plate", 1, nogear=True))
        c.add_surf("roof", xt + 1.6, zsb + 0.3, xt + TW - 1.6, zn - 0.3, 0.0, band=1, role="plate")

    def clear(x0, z0, x1, z1):
        return not any(v[0] < x1 + 1 and v[2] > x0 - 1 and v[1] < z1 + 1 and v[3] > z0 - 1 for v in c.voids)
    for zk, sgn in ((zsb + CSW + 0.25, 1), (zn - CSW - 0.25, -1)):
        k = XW + AT + rng.uniform(6.0, 12.0)
        while k + CAR[1] < G - 2.0:
            if sgn < 0:
                break          # (the north side is the road's own lane: kept clear for the climb)
            z0_, z1_ = (zk, zk + 1.9) if sgn > 0 else (zk - 1.9, zk)
            if clear(k, z0_, k + CAR[1], z1_):
                c.item(k, z0_, k + CAR[1], z1_, CAR[2], rng.choice(["car", "car", "taxi"]), yaw=90.0)
            k += CAR[1] + rng.uniform(2.0, 10.0)
    # stoops on the south side (brownstone stoops: 1.0 m, vaultable)
    k = XW + AT + rng.uniform(8.0, 14.0)
    while k + 3.0 < G - 6.0:
        if clear(k, zsb, k + 3.0, zsb + 2.2):
            c.item(k, zsb, k + 3.0, zsb + 2.2, 1.0, "stoop")
        k += rng.uniform(12.0, 22.0)
    # the climb: dock, newsstand, shed (vaults), fire escape (climbs), onto the dead end's roof
    c.item(dock_x0, zn - 2.6, dock_x0 + 3.0, zn, 1.1, "dock")
    c.item(ns_x0, zn - 3.4, ns_x0 + 3.0, zn - 0.6, 2.2, "newsstand")
    c.item(shed_x0, zn - CSW, fe_x0, zn, 3.3, "shed")
    landings = []
    for i in range(k_fe):
        x0 = fe_x0 + 4.0 * i
        h = round(3.3 + FE_STEP * (i + 1), 2)
        # a column under the landing's first metre, from the street: the face you climb
        c.solids.append(Box(x0, zn - FE_D, x0 + 1.0, zn, 0.0, h - 0.3, "pier"))
        c.extra_masses.append((Box(x0, zn - FE_D, x0 + 1.0, zn, 0.0, h - 0.3, "pier"), [(0.0, h - 0.3)]))
        ln = TOP_L if i == k_fe - 1 else 4.0      # (9001's bot, a 4 m top landing: it wall-ran the face)
        landings.append(c.hang(x0, zn - FE_D, x0 + ln, zn, h - 0.3, h, "landing", face=("z", -1)))
    c.keepouts.append((fe_x0, zn - FE_D, fe_x1, zn))
    # a climb off the top landing (a storey): a vault there is made from a standstill after the
    # last climb, and the runner only pops a step at speed (9001's bot stood at the face)
    gate_h = round(landings[-1].h + FE_STEP, 2)
    # ... and that last step is a column and slab like the others, standing against the dead
    # end's corner (its own wide face climbed from the top landing: the bot met it in the air
    # with its climb spent and never popped, 9001). The slab walks onto the dead end's roof.
    c.solids.append(Box(G, zn - FE_D, G + 1.0, zn, 0.0, gate_h - 0.3, "pier"))
    c.extra_masses.append((Box(G, zn - FE_D, G + 1.0, zn, 0.0, gate_h - 0.3, "pier"), [(0.0, gate_h - 0.3)]))
    landings.append(c.hang(G, zn - FE_D, G + 1.0, zn, gate_h - 0.3, gate_h, "landing", face=("z", -1), keepout=False))
    # an awning or two on the south side (a second layer, off the main line)
    for _ in range(2):
        a0 = rng.uniform(XW + AT + 10.0, G - 20.0)
        if clear(a0, zsb, a0 + 6.0, zsb + 1.6) and not any(min(a0 + 7, k[2]) > max(a0 - 1, k[0]) and k[1] < zsb + 1.7
                                                            for k in c.keepouts) and \
                not any(b.role == "stoop" and b.x0 - 1 < a0 + 6 and b.x1 + 1 > a0 for b in c.items):
            c.hang(a0, zsb, a0 + 6.0, zsb + 1.6, 2.4, 3.3, "awning", surf_kind="roof", face=("z", 1))

    # ---- the roofs: the dead end, an airshaft, walk-ups, the taxpayer ----
    gx1 = G + gate_w
    c.voids.append((gx1, Z2 - CT - 18.0, gx1 + shaft, Z2 + CT + 18.0))       # the airshaft (to the dark)
    n_gate = int(round((gate_h - PARAPET) / STOREY))
    c.fixed_h[(G, Z2 - CT, gx1, zn - FE_D)] = (gate_h, "walkup")
    c.fixed_h[(G + 1.0, zn - FE_D, gx1, zn)] = (gate_h, "walkup")
    c.voids.append((G, zn - FE_D, G + 1.0, zn))     # (the top step's own footprint: not land)
    m0 = gx1 + shaft
    k = m0
    n_prev = n_gate + 1      # (the roof over the shaft is level with the dead end or a storey down:
    first = True             # a jump only goes up 1.2 m)
    while k < m0 + mid_w - 0.01:
        fw = min(rng.uniform(7.0, 11.0), m0 + mid_w - k)
        if m0 + mid_w - (k + fw) < 6.0:
            fw = m0 + mid_w - k
        n_prev = max(4, min(5, n_prev + rng.choice([-1, 0, 1]) if not first else n_gate - rng.choice([0, 1])))
        if k + fw >= m0 + mid_w - 0.01:
            n_prev = 4           # the last before the taxpayer: a drop of under 8 m, landed on it
        first = False
        c.fixed_h[(k, Z2 - CT, k + fw, Z2 + CT)] = n_prev
        k += fw
    tax_h = round(rng.choice([6.6, 7.6]), 1)
    c.fixed_h[(m0 + mid_w, Z2 - CT, XE_wall, Z2 + CT)] = (tax_h, "taxpayer")

    # ---- avenue E: the turn, a trench, the jam, the goal ----
    # two trenches: ~30 m after the turn out of the drop (Rush needs ~14.7 m/s on the plates:
    # 25 m from the turn's 12.5) and one south of the jam (9001: 8 s from one to the goal with
    # nothing to shift for)
    # (9002 / 9004: 40 m from the turn to the first and 90 m between them was 7 s without a moment)
    tz2 = round(max(Z1 + CT + 10.0, Z2 - CT - TW - rng.uniform(24.0, 30.0)), 1)
    trench(XE, tz2, tz2 + TW, 2)
    tz3 = round(rng.uniform(max(Zs + 22.0, Z1 - CT - TW - 10.0), max(Zs + 22.0, Z1 - CT - TW - 3.0)), 1)
    trench(XE, tz3, tz3 + TW, 2)
    jam(XE, Z1)
    for side in (1,):         # (the west side is the road's lane: the drop in lands there)
        kx = XE + side * (AW / 2 - 0.25)
        parked(XE, Zs + 16.0, Z1 - CT - 2.0, kx, keep=[(tz3, tz3 + TW)])
        parked(XE, Z1 + CT + 2.0, tz2 - 4.0, kx)
        parked(XE, tz2 + TW + 4.0, Z2 - CT - 4.0, kx)
    # a sidewalk shed and a subway stair housing on avenue E's east side (scenery you can run)
    def clear_of_pits(x0, z0, x1, z1):
        return not any(v[0] < x1 + 1 and v[2] > x0 - 1 and v[1] < z1 + 1 and v[3] > z0 - 1 for v in c.voids)
    sl = rng.uniform(14.0, 22.0)
    for zs_ in (Zs + 30.0, Z1 + CT + 16.0, tz2 + TW + 6.0):
        if clear_of_pits(XE + AT - 4.0, zs_, XE + AT, zs_ + sl) and zs_ + sl < ZE_n - 2:
            c.item(XE + AT - 4.0, zs_, XE + AT, zs_ + sl, 3.3, "shed")
            break
    if clear_of_pits(XE + AW / 2 + 0.6, Z1 + CT + 8.0, XE + AW / 2 + 3.4, Z1 + CT + 13.0):
        c.item(XE + AW / 2 + 0.6, Z1 + CT + 8.0, XE + AW / 2 + 3.4, Z1 + CT + 13.0, 2.6, "subway")

    # ---- floors, land, lots ----
    c.floors()
    street_rects = [r[:4] for r in corr]
    bbox = (XW - AT - 70.0, Zs - 50.0, XE + AT + 70.0, ZE_n + 50.0)
    ring = (XW - AT - 30.0, Zs - 25.0, XE + AT + 30.0, ZE_n + 25.0)
    rects = c.land(bbox, street_rects)
    c.raise_lots(rects, street_rects, ring)
    # the fire escape's facade: the walk-ups behind the landings stand 2+ storeys over the top one
    for L in c.lots:
        if L.role == "walkup" and L.z0 <= zn + 0.05 <= L.z1 + 0.05 and abs(L.z0 - zn) < 0.05 and L.x1 > fe_x0 - 1 and L.x0 < fe_x1:
            L.h = max(L.h, walkup_h(n_gate + 2))
            for s in c.surf:
                if s.bld == L.id and s.kind == "roof":
                    s.h = L.h
    c.start = next(s for s in c.surf if s.role == "street" and abs(s.z0 - Zs) < 0.01 and s.x0 <= XW <= s.x1)
    c.goal = next(s for s in c.surf if s.role == "street" and abs(s.z0 - Zs) < 0.01 and s.x0 <= XE <= s.x1)
    c.spawn = (XW, 0.05, Zs + 1.5, 0.0)
    c.mirror = rng.random() < 0.5
    c.bbox = bbox
    check(c)
    return c


def check(c):
    """No two floors overlap in plan (facing() makes an overlap a phantom climb or drop); every
    lot's id is its index."""
    S = [s for s in c.surf if s.kind not in ("gone", "tower")]
    g = C._Grid(S)
    for s in S:
        for j in g.query(s.x0, s.z0, s.x1, s.z1):
            t = S[j]
            if t is s:
                continue
            if min(s.x1, t.x1) - max(s.x0, t.x0) > 0.05 and min(s.z1, t.z1) - max(s.z0, t.z0) > 0.05:
                raise AssertionError(f"floors overlap: {s.role} {s.id} {[s.x0, s.z0, s.x1, s.z1, s.h]} / "
                                     f"{t.role} {t.id} {[t.x0, t.z0, t.x1, t.z1, t.h]}")
    for i, L in enumerate(c.lots):
        assert L.id == i


def mirror(c):
    """Flip the district in x (the seed picks which way the course turns)."""
    def fx(r):
        r.x0, r.x1 = -r.x1, -r.x0
    for L in c.lots:
        fx(L)
    for s in c.surf:
        fx(s)
        if s.face is not None and s.face[0] == "x":
            s.face = ("x", -s.face[1])
    for b in c.solids:
        fx(b)
    for R, _ in c.extra_masses:
        if R not in c.solids:
            fx(R)
    x, y, z, yaw = c.spawn
    c.spawn = (-x, y, z, yaw)
    c.bbox = (-c.bbox[2], c.bbox[1], -c.bbox[0], c.bbox[3])


def plan(c, n=3):
    """The planner as it is: the move graph, the fastest route start -> goal, and up to n-1 more
    that keep off the surfaces of the ones before (city.routes' rule: within 1.4x, under 60%
    shared)."""
    g = C.Graph(c)
    t, p = C.search(c, g, c.start.id, c.goal.id)
    if not p:
        return g, []
    found = [(t, p)]
    used = {e["to"] for e, _, _ in p}
    for _ in range(n * 3):
        if len(found) >= n:
            break
        t2, p2 = C.search(c, g, c.start.id, c.goal.id, avoid=used)
        if not p2:
            break
        mine = {e["to"] for e, _, _ in p2}
        used |= mine
        tt = C.route_time(c, g, c.start.id, p2)
        if tt <= found[0][0] * 1.4 and all(len(mine & {e["to"] for e, _, _ in f[1]}) / max(1, len(mine)) < 0.6 for f in found):
            found.append((tt, p2))
    return g, found


def describe(c, path):
    S = c.surf
    out = []
    for e, vt, fr in path:
        B = S[e["to"]]
        if e["move"] != "walk" or B.role != S[fr].role:
            out.append(f"{e['move']}->{B.role}{'' if B.band < 0 else '[' + str(B.band) + ']'}@{B.h:g} v{vt:.1f}")
    return out


if __name__ == "__main__":
    for a in [x for x in sys.argv[1:] if not x.startswith("--")] or ["9001"]:
        c = district(int(a))
        if c.mirror:
            mirror(c)
        g, found = plan(c)
        print(f"nyc {a}: {len(c.surf)} surfaces, {len(c.lots)} lots, {g.log}; routes {[round(t, 1) for t, _ in found]}")
        for t, p in found:
            print("  ", round(t, 1), " | ".join(describe(c, p)))
