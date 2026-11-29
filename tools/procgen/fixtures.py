"""Tiny hand-made cities for the Gear Beats kind tests (tools/procgen/test_setpieces.py): a few lots,
their roofs, and one line across them, so a kind's fit() can be checked without running the
generator. Every fixture returns a Fixture: (ctx, i, j) plus the lots, for the acceptance checks.

    two_lots(gap, dy)    A then B along +x, a street of `gap` m between; B is dy m higher. The
                         main line lands on A heading +x and goes round by a low street deck D
                         off to the side (the slow way), then onto B.
"""
import math

import city as C
import setpieces as SP

H = 20.0


class _City:
    def __init__(self):
        self.lots, self.surf, self.walls, self.log = [], [], [], []


def _lot(c, x0, z0, x1, z1, h):
    L = C.Lot(x0, z0, x1, z1)
    L.h, L.id = h, len(c.lots)
    c.lots.append(L)
    s = C.Surface("roof", x0, z0, x1, z1, h, bld=L.id)
    s.id = len(c.surf)
    c.surf.append(s)
    return L, s


class Fixture:
    def __init__(self, c, ctx, i, j, others):
        self.c, self.ctx, self.i, self.j, self.others = c, ctx, i, j, others


def two_lots(gap=12.0, dy=0.0, depth_a=34.0, depth_b=30.0, width=44.0, v=14.8):
    c = _City()
    _, A = _lot(c, -depth_a, -width / 2, 0.0, width / 2, H)
    _, B = _lot(c, gap, -width / 2, gap + depth_b, width / 2, H + dy)
    # the way round: a low deck in the street, at the side the slab never takes
    _, D = _lot(c, 0.5, width / 2 - 8.0, gap - 0.5, width / 2 - 1.0, H - 6.0)
    _lot(c, -60.0, -60.0, -50.0, -50.0, H - 12.0)          # a low building: the street's depth
    g = C.Graph(c)
    p_i = (-depth_a + 2.0, 0.0)
    stops = [
        {"sid": A.id, "p": (-depth_a + 1.0, 0.0), "v": v, "din": (1, 0), "t": 0.0, "tp": (-depth_a + 1.5, 0.0)},
        {"sid": A.id, "p": p_i, "v": v, "din": (1, 0), "t": 0.1, "tp": (-0.5, width / 2 - 4.5)},
        {"sid": D.id, "p": (2.0, width / 2 - 4.5), "v": 12.0, "din": (1, 0), "t": 3.6, "tp": (gap - 1.0, width / 2 - 4.5),
         "e": {"move": "drop"}},
        {"sid": B.id, "p": (gap + 1.0, width / 2 - 4.5), "v": 9.0, "din": (1, 0), "t": 6.0, "e": {"move": "climb"}},
    ]
    stops[2]["e"] = {"move": "drop"}
    stops[3]["e"] = {"move": "climb"}
    # another line, along A's far side: a piece must keep off it
    others = [SP.Box(-depth_a, H, -width / 2 + 0.5, 0.0, H + SP.BODY, -width / 2 + 2.5)]
    ctx = SP.Ctx(c, g, stops, [], others, 30.0)
    return Fixture(c, ctx, 1, 3, others)


def passage_lots(gap=10.0, dy=-3.0, length=36.0, side=1, tall=True, v=12.2, door_wall=3.0):
    """The Points (pieces/points.py): A, then building B along +x with an open storey (a 5 m
    passage) right through it at A's height less 1.5 m (you drop in), then a lower roof C past
    B's far face across a `gap` m street (dy under the passage). The main line lands in the
    passage in Drift (v m/s), swerves out of a side door onto a ledge on B's side face (side +1:
    the +z face, -1: the -z face; the wall is door_wall m thick), runs it, drops onto a low deck
    D in the alley and climbs a step block E, then C's face (the slow way). tall: B stands a
    storey and more over the passage (room for the drop variant's plates above)."""
    c = _City()
    _, A = _lot(c, -34.0, -12.0, 0.0, 12.0, H + 1.5)
    x0, x1 = 3.0, 3.0 + length
    plo, phi = -2.5, 2.5
    if side > 0:
        blo, bhi = -9.5, phi + door_wall
    else:
        blo, bhi = plo - door_wall, 9.5
    LB, B = _lot(c, x0, blo, x1, bhi, H + (14.5 if tall else 7.5))
    P = C.Surface("passage", x0, plo, x1, phi, H, bld=LB.id)
    P.id = len(c.surf)
    c.surf.append(P)
    face = bhi if side > 0 else blo
    l0, l1 = x0 + 8.0, x0 + 24.0
    led = C.Surface("ledge", l0, face if side > 0 else face - 2.5, l1, face + 2.5 if side > 0 else face, H, bld=LB.id, face=("z", side))
    led.id = len(c.surf)
    c.surf.append(led)
    cx0 = x1 + gap
    h_c = H + dy
    dlo, dhi = (face, face + 5.5) if side > 0 else (face - 5.5, face)
    ex0 = cx0 - 6.0
    _, D = _lot(c, l1 - 2.0, dlo, ex0, dhi, h_c - 6.6)            # the low deck in the alley
    _, E = _lot(c, ex0, dlo, cx0, dhi, h_c - 3.3)                 # a step up to C's face
    _, Cs = _lot(c, cx0, -12.0, cx0 + 30.0, 12.0, h_c)
    _lot(c, -60.0, -60.0, -50.0, -50.0, H - 12.0)                 # a low building: the street's depth
    g = C.Graph(c)
    lat_l = (led.z0 + led.z1) / 2
    # the slow way's times, from the flow model (a climb leaves you at C.CLIMB_V, ~1.1 s on the face)
    t1 = 2.6
    door_a = x0 + 12.0
    t_door = t1 + C.run_time(v, door_a - 6.0) + 0.15
    t_led_end = t_door + C.run_time(v, l1 - door_a)
    v_led = C.run_speed(v, l1 - 6.0)
    fall = math.sqrt(2 * (H - D.h) / C.FALL_G)
    land_d = l1 + v_led * fall
    t_d = t_led_end + fall
    t_e = t_d + C.run_time(v_led, max(0.0, ex0 - 0.5 - land_d)) + 1.1
    t_c = t_e + C.run_time(C.CLIMB_V, 4.5) + 1.1
    stops = [
        {"sid": A.id, "p": (-33.0, 0.0), "v": 9.0, "din": (1, 0), "t": 0.0, "tp": (-0.5, 0.0)},
        {"sid": P.id, "p": (6.0, 0.0), "v": v, "din": (1, 0), "t": t1, "tp": (door_a, phi if side > 0 else plo)},
        {"sid": led.id, "p": (door_a + 4.0, lat_l), "v": v, "din": (1, 0), "t": t_door, "tp": (l1 - 0.5, lat_l), "e": {"move": "run"}},
        {"sid": D.id, "p": (land_d, lat_l), "v": v_led, "din": (1, 0), "t": t_d, "tp": (ex0 - 0.5, lat_l), "e": {"move": "drop"}},
        {"sid": E.id, "p": (ex0 + 1.0, lat_l), "v": C.CLIMB_V, "din": (1, 0), "t": t_e, "tp": (cx0 - 0.5, lat_l), "e": {"move": "climb"}},
        {"sid": Cs.id, "p": (cx0 + 1.0, lat_l), "v": C.CLIMB_V, "din": (1, 0), "t": t_c, "e": {"move": "climb"}},
    ]
    # another line, along A's far side: a piece must keep off it
    others = [SP.Box(-34.0, H + 1.5, -11.5, 0.0, H + 1.5 + SP.BODY, -9.5)]
    ctx = SP.Ctx(c, g, stops, [], others, 30.0)
    fx = Fixture(c, ctx, 1, 5, others)
    fx.A, fx.B, fx.P, fx.led, fx.D, fx.E, fx.Cs = A, LB, P, led, D, E, Cs
    return fx

SLOT_H = 4.5          # an open storey's clear height (city_build's passage slot)


def sump_site(drop=4.0, rise=3.4, hall_len=16.0, exit_dy=0.0, depth_a=52.0, depth_b=40.0, width=30.0, v=15.0,
              slot_h=None, safe_lat=8.0):
    """The Sump's site (pieces/sump.py): roof A along +x runs into a plant hall H (adjacent, rise m
    taller) with an open storey P right through it along the travel, its floor drop m under A's
    roof and its clear height slot_h (default: drop, so the mouth's top is A's roof and nothing at
    roof level gets in); beyond the hall, roof B (the exit) at P's floor + exit_dy. The main line
    lands on A, climbs H's face at lateral safe_lat (well off the passage), crosses H's roof and
    drops onto B: the way over (ceil(rise / CLIMB_MAX) climbs). Stop times are plan estimates (city.py's run model, a climb at
    about 1 s, a run-off's airtime)."""
    c = _City()
    _, A = _lot(c, -depth_a, -width / 2, 0.0, width / 2, H)
    LH, Hr = _lot(c, 0.0, -width / 2, hall_len, width / 2, H + rise)
    P = C.Surface("passage", 0.0, -2.5, hall_len, 2.5, H - drop, bld=LH.id)
    P.id = len(c.surf)
    c.surf.append(P)
    P.slot_h = drop if slot_h is None else slot_h
    _, B = _lot(c, hall_len, -width / 2, hall_len + depth_b, width / 2, H - drop + exit_dy)
    _lot(c, -60.0, -60.0, -50.0, -50.0, H - 12.0)          # a low building: the street's depth
    g = C.Graph(c)
    p_i = (-depth_a + 2.0, safe_lat)          # the main line runs A along its own lane, off the passage
    climb_at = (-0.6, safe_lat)
    climbs = math.ceil(rise / C.CLIMB_MAX)              # a plinth then the hall: about 1 s a climb
    t_lh = 0.1 + C.run_time(v, math.dist(p_i, climb_at)) + 1.0 * climbs
    t_b = t_lh + C.run_time(C.CLIMB_V, hall_len) + math.sqrt(2.0 * (rise + drop - exit_dy) / C.FALL_G) * 0.5
    stops = [
        {"sid": A.id, "p": (-depth_a + 1.0, safe_lat), "v": v, "din": (1, 0), "t": 0.0, "tp": (-depth_a + 1.5, safe_lat)},
        {"sid": A.id, "p": p_i, "v": v, "din": (1, 0), "t": 0.1, "tp": climb_at},
        {"sid": Hr.id, "p": (2.0, safe_lat), "v": C.CLIMB_V, "din": (1, 0), "t": t_lh, "tp": (hall_len - 0.5, safe_lat),
         "e": {"move": "climb"}},
        {"sid": B.id, "p": (hall_len + 3.0, safe_lat), "v": 10.0, "din": (1, 0), "t": t_b, "e": {"move": "drop"}},
    ]
    # another line, along A's far side: a piece must keep off it
    others = [SP.Box(-depth_a, H, -width / 2 + 0.5, 0.0, H + SP.BODY, -width / 2 + 2.5)]
    ctx = SP.Ctx(c, g, stops, [], others, 30.0)
    return Fixture(c, ctx, 1, 3, others)

COL_OPEN = 12.0     # m the column variant's deck-side wall stops short of B's far end (drop_lots)
DECK_OUT = 6.0      # m the way-round deck runs out past B's side (drop_lots)


def drop_lots(variant="column", gap=16.0, dd=5.0, depth_a=80.0, width=24.0, v=14.8, climbs=1):
    """The Piston's site (pieces/piston.py): a high roof A, then a street of `gap` m, then B whose
    floor (an open storey for variant "column", a lower roof for "rail") is dd m under A. The
    main line goes round: off A's side onto a long low deck D beside it, along the street, and
    a vault up into B. Also carries what tools/gen_piston_fixture.py needs to build the map
    (spawn, goal, the safe line's waypoints). climbs=2: the deck a storey lower and a step block
    at its end, two climbs up into B (the Piston module's way round, modkinds/piston.py)."""
    c = _City()
    LA, A = _lot(c, -depth_a, -width / 2, 0.0, width / 2, H)
    sill = H - dd
    zb1 = width / 2 + 7.0               # B runs on past A's side, over the deck's end
    if variant == "column":
        # B: taller, with an open storey at the sill (a breezeway); walls split it into two
        # corridors, the piston's and the deck's.
        LB, _ = _lot(c, gap, -width / 2, gap + 30.0, zb1, H + 4.0)
        B = C.Surface("passage", gap, -width / 2, gap + 30.0, zb1, sill, bld=LB.id)
        B.id = len(c.surf)
        c.surf.append(B)
        LB.deck = B
        # the deck corridor's wall stops COL_OPEN m short of B's far end: a strip leaves B at the
        # goal's lateral (strips.py lip), and the safe line, in the deck corridor, ran into this wall
        # (strip_fx piston_column / _c2: r_safe stuck at x 6.4 under the lip)
        LB.columns = [(gap, -width / 2, gap + 30.0, -3.5), (gap, 3.5, gap + 30.0 - COL_OPEN, 6.0)]
    else:
        LB, B = _lot(c, gap, -width / 2, gap + 30.0, zb1, sill)
    # the way round: a long deck beside A, a climb under B's floor, from half way along A to B
    if climbs == 2:
        # the deck runs DECK_OUT m past B's side: the drop off A's side is taken at a city's 15 m/s
        # (the fixture proved it from rest), and the runner's lateral carry overshot a 6 m deck by
        # 0.4-2.6 m (strip cities 8106 / 8110 / 8120: r_safe and r1_no<piston> fell off its far edge)
        LD, D = _lot(c, -depth_a / 2, width / 2 + 0.5, gap - 5.0, zb1 - 0.5 + DECK_OUT, sill - 6.8)
        _, E = _lot(c, gap - 5.0, width / 2 + 0.5, gap, zb1 - 0.5, sill - 3.4)
    else:
        LD, D = _lot(c, -depth_a / 2, width / 2 + 0.5, gap, zb1 - 0.5 + DECK_OUT, sill - 3.4)
    low, _ = _lot(c, -60.0, -80.0, -50.0, -70.0, H - 12.0)          # a low building: the street's depth
    low.fixture_skip = True
    g = C.Graph(c)
    zd = width / 2 + 3.5
    stops = [
        {"sid": A.id, "p": (-depth_a + 2.0, 0.0), "v": C.V_SPAWN, "din": (1, 0), "t": 0.0, "tp": (-depth_a + 2.5, 0.0)},
        {"sid": A.id, "p": (-40.0, 0.0), "v": v, "din": (1, 0), "t": 4.0, "tp": (-30.0, width / 2 - 0.5)},
        {"sid": D.id, "p": (-14.0, zd), "v": 11.0, "din": (1, 0), "t": 6.2, "tp": (gap - 0.5, zd), "e": {"move": "drop"}},
        {"sid": B.id, "p": (gap + 1.0, zd), "v": 9.0, "din": (1, 0), "t": 9.6, "e": {"move": "climb"}},
    ]
    if climbs == 2:
        stops[2]["tp"] = (gap - 5.5, zd)
        stops[3:3] = [{"sid": E.id, "p": (gap - 4.0, zd), "v": 9.0, "din": (1, 0), "t": 8.4, "tp": (gap - 0.5, zd), "e": {"move": "climb"}}]
        stops[4]["t"] = 10.6
    others = [SP.Box(-depth_a, H, -width / 2 + 0.5, 0.0, H + SP.BODY, -width / 2 + 2.5)]
    ctx = SP.Ctx(c, g, stops, [], others, 30.0)
    fx = Fixture(c, ctx, 1, len(stops) - 1, others)
    fx.spawn = (-depth_a + 3.0, H, 0.0)
    fx.goal = (gap + 14.0, sill, 3.5)
    fx.goal_w = width + 8.0
    fx.extra_blocks = []
    # (the ease over to A's side starts 40 m before the lip and takes 20 m: a fixture strip
    # (strips.py) cuts the run-in to 50 m and lands the runner on it at a city's speed, and the old
    # 8 m side-step 46 m out swung the bot wide past the 6 m deck)
    fx.safe_wps = [(-62.0, H, 0.0), (-40.0, H, 1.0), (-30.0, H, 6.0), (-20.0, H, 11.0), (-12.0, D.h, zd), (gap - 1.2, D.h, zd),
                   (gap + 1.5, sill, zd, {"climb": True}), (gap + 5.0, sill, zd)]
    if climbs == 2:
        fx.safe_wps[5:7] = [(gap - 6.2, D.h, zd), (gap - 3.5, E.h, zd, {"climb": True}), (gap - 1.2, E.h, zd),
                            (gap + 1.5, sill, zd, {"climb": True})]
    return fx


def _surf(c, kind, R, h, bld, face=None):
    s = C.Surface(kind, R.x0, R.z0, R.x1, R.z1, h, bld=bld, face=face)
    s.id = len(c.surf)
    c.surf.append(s)
    return s


def facade_gap(gap=13.0, dy=-1.0, dh=4.0, dep=2.5, n=(1, 0), v=15.4, H0=None):
    """The Flip's site (pieces/flip.py): two towers side by side along the travel n, their faces
    in one plane, a slot of `gap` m between them. A facade ledge runs along each face (A, then B
    dy m lower); over B's ledge, dh m above A, a terrace shelf T on B's face whose far end butts a
    jutting upper storey (its top, U, is the safe line's roof). The main line goes the slow way:
    ledge A -> terrace T (a climb) -> U -> down onto ledge B. Laid out in a piece frame: along
    grows with n, the faces at lateral 0, the ledges on the + side. -> Fixture (with .geo)."""
    import setpieces as SPx
    H0 = H if H0 is None else H0
    F = SPx.Frame(n)
    c = _City()
    face = ("z", 1) if F.ax == 0 else ("x", 1)

    def rect(a0, a1, l0, l1):
        return F.box(a0, a1, l0, l1, 0, 0).rect()

    def lot(a0, a1, l0, l1, h):
        R = rect(a0, a1, l0, l1)
        L, s = _lot(c, R.x0, R.z0, R.x1, R.z1, h)
        return L, s
    TA, _ = lot(-40.0, 0.0, -20.0, 0.0, H0 + 14.0)
    TB, _ = lot(gap, gap + 40.0, -20.0, 0.0, H0 + 14.0)
    A = _surf(c, "ledge", rect(-40.0, 0.0, 0.0, dep), H0, TA.id, face)
    B = _surf(c, "ledge", rect(gap, gap + 40.0, 0.0, dep), H0 + dy, TB.id, face)
    T = _surf(c, "ledge", rect(gap, gap + 10.0, 0.0, dep), H0 + dh, TB.id, face)
    U = _surf(c, "ledge", rect(gap + 10.0, gap + 18.0, 0.0, dep + 0.1), H0 + dh + 3.5, TB.id, face)
    _lot(c, -90.0, -90.0, -80.0, -80.0, H0 - 12.0)        # a low building: the street's depth
    g = C.Graph(c)

    def pt(a, l):
        return F.xz(a, l)
    stops = [
        {"sid": A.id, "p": pt(-38.0, 0.75), "v": v, "din": F.n, "t": 0.0, "tp": pt(-37.0, 0.75)},
        {"sid": A.id, "p": pt(-36.0, 0.75), "v": v, "din": F.n, "t": 0.15, "tp": pt(-0.5, 1.25)},
        {"sid": T.id, "p": pt(gap + 1.0, 1.25), "v": 9.0, "din": F.n, "t": 4.2, "tp": pt(gap + 9.5, 1.25),
         "e": {"move": "climb"}},
        {"sid": U.id, "p": pt(gap + 11.0, 1.25), "v": 9.0, "din": F.n, "t": 5.6, "tp": pt(gap + 17.5, 1.25),
         "e": {"move": "climb"}},
        {"sid": B.id, "p": pt(gap + 21.0, 1.25), "v": 11.0, "din": F.n, "t": 7.4, "e": {"move": "drop"}},
    ]
    # another line, on tower A's roof: a piece must keep off it
    oa = F.box(-40.0, 0.0, -18.0, -16.0, H0 + 14.0, H0 + 14.0 + SPx.BODY)
    others = [oa]
    ctx = SPx.Ctx(c, g, stops, [], others, 30.0)
    fx = Fixture(c, ctx, 1, 4, others)
    fx.geo = {"F": F, "gap": gap, "dy": dy, "dh": dh, "dep": dep, "H": H0, "A": A, "B": B, "T": T, "U": U}
    return fx


def facade(length=40.0, dy=0.0, low=5.5, depth_a=70.0, depth_b=30.0, v=14.8, face_x=-4.0):
    """A facade over a drop (the Shutters, pieces/shutters.py). The line runs -z: A (z 0..depth_a)
    then a `length` m gap, then B (dy m higher). A tower T stands along the gap on the -x side,
    its face at x = face_x, 14 m over the higher roof. The main line drops off A's lip onto a
    low catch deck (an annex across the gap, `low` m under the lower roof), runs it 9 m off the
    face, clear of the shutters (3.2 m out) and their sweeps, and takes a stair back up onto B
    (the slow way). Travel -z matches the bot's spawn heading, so the game fixture map
    (tools/procgen/gen_shutters_fx.py) uses these coordinates as they are."""
    c = _City()
    w0, w1 = face_x, face_x + 12.0
    _, A = _lot(c, w0, 0.0, w1, depth_a, H)
    _, B = _lot(c, w0, -length - depth_b, w1, -length, H + dy)
    T, _ = _lot(c, face_x - 20.0, -length, face_x, 0.0, max(H, H + dy) + 14.0)
    T.kind = "tower"
    c.surf.pop()                     # a tower's top is no surface (out of reach)
    _lot(c, -90.0, 60.0, -80.0, 70.0, H - 12.0)          # a low building: the street's depth
    y_low = min(H, H + dy) - low
    D = C.Surface("deck", face_x, -length + 0.5, face_x + 12.0, -0.5, y_low, bld=T.id)
    D.id = len(c.surf)
    c.surf.append(D)
    g = C.Graph(c)
    x = face_x + 1.8                 # the fast line's lateral
    xs = face_x + 9.0                # the safe line's, clear of the shutters (3.2 m out) and their sweeps
    stops = [
        {"sid": A.id, "p": (x, depth_a - 1.0), "v": v, "din": (0, -1), "t": 0.0, "tp": (x, depth_a - 1.5)},
        {"sid": A.id, "p": (x, depth_a - 2.0), "v": v, "din": (0, -1), "t": 0.1, "tp": (xs, 0.5)},
        {"sid": D.id, "p": (xs, -8.0), "v": 13.0, "din": (0, -1), "t": 5.6, "tp": (xs, -length + 1.5),
         "e": {"move": "drop"}},
        {"sid": B.id, "p": (xs, -length - 1.5), "v": 9.0, "din": (0, -1), "t": 9.6, "e": {"move": "climb"}},
    ]
    # another line, along A's far side: a piece must keep off it
    others = [SP.Box(w1 - 2.5, H, 0.0, w1 - 0.5, H + SP.BODY, depth_a)]
    ctx = SP.Ctx(c, g, stops, [], others, 40.0)
    fx = Fixture(c, ctx, 1, 3, others)
    fx.tower, fx.low = T, D
    return fx
