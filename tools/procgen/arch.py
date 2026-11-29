"""Bezel's building kit (owner 2026-11-15: "design a good building for me and I'll approve").

One building type, from the VHOLUME references (docs/refs/vholume: T1, R9, R15, steam_04/07):
heavy concrete, windows set deep in an egg-crate of fins and sills (black only, no lit windows),
a battered plinth, a crown of upper floors overhanging on angled struts, a parapet and roof
furniture, a drain pipe down a back corner. Nothing floats: every overhang has struts under it.

    block(m, x, z, yaw, w, d, y0, h, rng, run_face=None, run_y=None)

The footprint is a w x d rectangle centred on (x, z), turned by yaw (degrees, Godot's: local +x is
(cos, 0, -sin)); y0 its foot (usually down in the dark), h its height. run_face: which face a
route runs along ("+z", "-z", "+x", "-x"): that face stays flat (a wall to run) up to run_y + 3.6,
no fins, no buttresses.
"""
import math

FLOOR = 3.4        # storey height
BAY = 1.9          # window bay width
FIN = 0.32         # fin / sill thickness
FIN_OUT = 0.55     # how far the egg-crate stands proud of the wall
INK = (0.018, 0.018, 0.022)


class _Frame:
    def __init__(self, x, z, yaw):
        self.x, self.z = x, z
        a = math.radians(yaw)
        self.ax = (math.cos(a), -math.sin(a))      # local +x in the world (x, z)
        self.az = (math.sin(a), math.cos(a))       # local +z
        self.yaw = yaw

    def w(self, lx, ly, lz):
        return (self.x + lx * self.ax[0] + lz * self.az[0], ly, self.z + lx * self.ax[1] + lz * self.az[1])


def _faces(w, d):
    """Each face: name, centre (lx, lz), outward normal (lx, lz), its length, its yaw offset."""
    return [
        ("+z", (0.0, d / 2), (0.0, 1.0), w, 0.0),
        ("-z", (0.0, -d / 2), (0.0, -1.0), w, 180.0),
        ("+x", (w / 2, 0.0), (1.0, 0.0), d, 90.0),
        ("-x", (-w / 2, 0.0), (-1.0, 0.0), d, -90.0),
    ]


def block(m, x, z, yaw, w, d, y0, h, rng, run_face=None, run_y=None, crown=True):
    F = _Frame(x, z, yaw)
    top = y0 + h
    run_clear = (run_y + 3.6) if run_y is not None else -1e9

    def box(lx, ly, lz, sx, sy, sz, extra_yaw=0.0, pitch=0.0, surface="concrete"):
        m.block(F.w(lx, ly, lz), [sx, sy, sz], yaw=F.yaw + extra_yaw, pitch=pitch, surface=surface)

    # 1. The core.
    box(0, y0 + h / 2, 0, w, h, d)
    # Where the windows go: above the plinth (2 storeys over the lowest place anyone sees it)
    # and below the crown.
    seen_lo = max(y0 + 2.0, (run_y if run_y is not None else y0 + 6.0) - 6.0)
    plinth_top = seen_lo + 2 * FLOOR * 0.5
    crown_h = 2 * FLOOR if (crown and h > 5 * FLOOR) else 0.0
    if crown_h and run_y is not None and top - crown_h - 3.4 < run_y + 4.0:
        crown_h = 0.0      # its struts would come down to the run: no crown
    win_lo = max(plinth_top, seen_lo)
    win_hi = top - crown_h - 0.6
    # 2. Egg-crate window bands on each face.
    for name, (cx, cz), (nx, nz), L, fyaw in _faces(w, d):
        lo = max(win_lo, run_clear) if name == run_face else win_lo
        hi = win_hi
        if hi - lo < FLOOR:
            continue
        floors = int((hi - lo) / FLOOR)
        lo = hi - floors * FLOOR
        bays = max(1, int((L - 1.2) / BAY))
        span = bays * BAY
        # Dark openings behind the crate.
        wy = (lo + hi) / 2
        m.add("windows", F.w(cx + nx * 0.03, wy, cz + nz * 0.03), size=[round(span, 2), round(floors * FLOOR, 2)],
              rot=[0, round(F.yaw + fyaw, 1), 0], cell=[BAY, FLOOR], win=[BAY - FIN - 0.35, FLOOR - FIN - 0.9],
              lit=0.0, seed=rng.randrange(1 << 30))
        # Sills: one per storey, the face's width, standing proud.
        tx, tz = -nz, nx       # along the face
        for k in range(floors + 1):
            yy = lo + k * FLOOR
            box(cx + nx * FIN_OUT / 2, yy, cz + nz * FIN_OUT / 2,
                *((span + FIN, FIN, FIN_OUT) if abs(nz) > 0.5 else (FIN_OUT, FIN, span + FIN)))
        # Fins: one per bay edge, the band's height.
        for k in range(bays + 1):
            o = -span / 2 + k * BAY
            box(cx + nx * FIN_OUT / 2 + tx * o, (lo + hi) / 2, cz + nz * FIN_OUT / 2 + tz * o,
                *((FIN, hi - lo, FIN_OUT) if abs(nz) > 0.5 else (FIN_OUT, hi - lo, FIN)))
    # 3. The plinth: a heavier skirt and battered buttresses at the corners (not on a run face).
    skirt_top = plinth_top
    box(0, (y0 + skirt_top) / 2, 0, w + 0.5, skirt_top - y0, d + 0.5)
    box(0, skirt_top + 0.15, 0, w + 0.8, 0.3, d + 0.8)          # its capping band
    for sx in (-1, 1):
        for sz in (-1, 1):
            near_run = run_face in (("+z" if sz > 0 else "-z"), ("+x" if sx > 0 else "-x"))
            if near_run:
                continue
            # A buttress: a sloped wedge down the corner, along the diagonal.
            ang = math.degrees(math.atan2(sx * 1.0, sz * 1.0))
            bx, bz = sx * (w / 2 + 0.2), sz * (d / 2 + 0.2)
            bh = min(skirt_top - y0, 9.0)
            m.add("extrude", F.w(bx, skirt_top - bh, bz), profile=[[0.0, 0.0], [1.8, 0.0], [0.0, bh]], depth=1.1,
                  rot=[0, F.yaw + ang - 90.0, 0], band=-1, surface="concrete")
    # 4. The crown: two storeys overhanging the two long faces by 1.6 m, on angled struts.
    if crown_h > 0:
        over = 1.6
        cy0 = top - crown_h
        long_x = w >= d
        cw, cd = (w, d + 2 * over) if long_x else (w + 2 * over, d)
        box(0, cy0 + crown_h / 2, 0, cw, crown_h, cd)
        box(0, cy0 - 0.2, 0, cw + 0.2, 0.4, cd + 0.2)                 # its soffit band
        # Its own window band (a strip of deep slots).
        for name, (cx, cz), (nx, nz), L, fyaw in _faces(cw, cd):
            if name == run_face:
                continue
            m.add("windows", F.w(cx + nx * 0.03, cy0 + crown_h / 2, cz + nz * 0.03), size=[round(L - 1.5, 2), FLOOR * 0.8],
                  rot=[0, round(F.yaw + fyaw, 1), 0], cell=[1.1, FLOOR], win=[0.45, 1.6], lit=0.0, seed=rng.randrange(1 << 30))
        # Struts: from the wall 3 m down to the overhang's edge, every ~3.5 m, both long sides.
        L = w if long_x else d
        n = max(2, int(L / 3.5))
        for side in (-1, 1):
            for k in range(n):
                o = -L / 2 + (k + 0.5) * L / n
                # In the plane across the overhang: from (wall, cy0 - 3) up to (wall + over, cy0).
                sl = math.hypot(over, 3.0)
                pitch = math.degrees(math.atan2(3.0, over))
                if long_x:
                    # rot about x: +z dips by sin(pitch); the outer end must rise, so -side.
                    box(o, cy0 - 1.5, side * (d / 2 + over / 2), 0.45, 0.45, sl, pitch=-side * pitch)
                else:
                    box(side * (w / 2 + over / 2), cy0 - 1.5, o, 0.45, 0.45, sl, extra_yaw=90.0, pitch=-side * pitch)
    # 5. Roof: a parapet, a stair house, a vent stack.
    rw, rd = ((w, d + 3.2) if (crown_h > 0 and w >= d) else (w + 3.2, d) if crown_h > 0 else (w, d))
    for (px, pz, sx_, sz_) in ((0, rd / 2 - 0.15, rw, 0.3), (0, -rd / 2 + 0.15, rw, 0.3), (rw / 2 - 0.15, 0, 0.3, rd), (-rw / 2 + 0.15, 0, 0.3, rd)):
        box(px, top + 0.5, pz, sx_, 1.0, sz_)
    if rw > 7 and rd > 7:
        box(rng.uniform(-rw / 4, rw / 4), top + 1.5, rng.uniform(-rd / 4, rd / 4), 3.2, 3.0, 2.6)
        vx, vz = rng.uniform(-rw / 3, rw / 3), rng.uniform(-rd / 3, rd / 3)
        m.add("cyl", F.w(vx, top + 2.0, vz), radius=0.5, height=4.0, rot=[0, 0, 0], band=-1, surface="concrete")
    # 6. A drain pipe down a back corner, on brackets.
    bx, bz = (-w / 2 - 0.35, -d / 2 + 0.6) if run_face != "-x" else (w / 2 + 0.35, -d / 2 + 0.6)
    m.pipe([F.w(bx, top - 0.5, bz), F.w(bx, max(y0, top - 40.0), bz)], r=0.14, color=(0.32, 0.33, 0.34))


# ---- More types (owner: "a good option, need some variety") -------------------------------------
# All share the language: heavy concrete, deep black openings, nothing floating, a run face flat.

def _box(m, F, lx, ly, lz, sx, sy, sz, extra_yaw=0.0, pitch=0.0, surface="concrete"):
    m.block(F.w(lx, ly, lz), [sx, sy, sz], yaw=F.yaw + extra_yaw, pitch=pitch, surface=surface)


def _parapet(m, F, w, d, top):
    for (px, pz, sx, sz) in ((0, d / 2 - 0.15, w, 0.3), (0, -d / 2 + 0.15, w, 0.3), (w / 2 - 0.15, 0, 0.3, d), (-w / 2 + 0.15, 0, 0.3, d)):
        _box(m, F, px, top + 0.5, pz, sx, 1.0, sz)


def _windows(m, F, face, w, d, lo, hi, cell, win, rng):
    """A grid of black openings on one face (local frame), between heights lo and hi."""
    for name, (cx, cz), (nx, nz), L, fyaw in _faces(w, d):
        if name != face or hi - lo < cell[1]:
            continue
        rows = int((hi - lo) / cell[1])
        cols = max(1, int((L - 1.5) / cell[0]))
        m.add("windows", F.w(cx + nx * 0.03, lo + rows * cell[1] / 2, cz + nz * 0.03), size=[round(cols * cell[0], 2), round(rows * cell[1], 2)],
              rot=[0, round(F.yaw + fyaw, 1), 0], cell=list(cell), win=list(win), lit=0.0, seed=rng.randrange(1 << 30))


def slab(m, x, z, yaw, w, d, y0, h, rng, run_face=None, run_y=None):
    """Punched slab: mostly blank concrete, small deep windows few and far between, pilaster ribs
    every ~6 m and a string course every two storeys. The heavy, grimy one."""
    F = _Frame(x, z, yaw)
    top = y0 + h
    clear = (run_y + 3.6) if run_y is not None else -1e9
    _box(m, F, 0, y0 + h / 2, 0, w, h, d)
    lo = max(y0 + 8.0, (run_y if run_y is not None else y0 + 8.0) - 4.0)
    for name, (cx, cz), (nx, nz), L, fyaw in _faces(w, d):
        flo = max(lo, clear) if name == run_face else lo
        _windows(m, F, name, w, d, flo, top - 2.0, (3.4, FLOOR * 1.5), (0.8, 1.3), rng)
        tx, tz = -nz, nx
        n = int(L / 6.0)
        for k in range(1, n):
            o = -L / 2 + k * L / n
            ylo = clear if name == run_face else y0
            _box(m, F, cx + nx * 0.2 + tx * o, (ylo + top) / 2, cz + nz * 0.2 + tz * o,
                 *((0.6, top - ylo, 0.4) if abs(nz) > 0.5 else (0.4, top - ylo, 0.6)))
    y = top - 3.0
    while y > max(y0 + 4.0, clear):
        _box(m, F, 0, y, 0, w + 0.5, 0.35, d + 0.5)
        y -= 2 * FLOOR
    _box(m, F, 0, top - 0.25, 0, w + 0.7, 0.5, d + 0.7)
    _parapet(m, F, w, d, top)


def terraced(m, x, z, yaw, w, d, y0, h, rng, run_face=None, run_y=None):
    """Terraced block: 3-5 tiers stepping back from the back and sides (the run face stays flush),
    each with a strip of windows under its own cornice."""
    F = _Frame(x, z, yaw)
    tiers = rng.randint(3, 5)
    base_h = h * 0.45
    tw, td, ox, oz = w, d, 0.0, 0.0
    y = y0
    for t in range(tiers):
        th = base_h if t == 0 else (h - base_h) / (tiers - 1)
        _box(m, F, ox, y + th / 2, oz, tw, th, td)
        _box(m, F, ox, y + th - 0.2, oz, tw + 0.6, 0.4, td + 0.6)
        clear = (run_y + 3.6) if run_y is not None else -1e9
        for name in ("+z", "-z", "+x", "-x"):
            lo = max(y + th - 3.2, y0 + 6.0, clear if name == run_face else -1e9)
            # One strip of windows near the tier's top, on this tier's faces.
            for nm, (cx, cz), (nx, nz), L, fyaw in _faces(tw, td):
                if nm != name or y + th - 0.8 - lo < 1.4:
                    continue
                m.add("windows", F.w(ox + cx + nx * 0.03, lo + 1.0, oz + cz + nz * 0.03), size=[round(L - 1.5, 2), 1.4],
                      rot=[0, round(F.yaw + fyaw, 1), 0], cell=[1.2, 2.0], win=[0.95, 1.2], lit=0.0, seed=rng.randrange(1 << 30))
        y += th
        # Step back 2-3 m from the back and both sides (keep the run face's side flush).
        st = rng.uniform(2.0, 3.2)
        if run_face in ("+z", "-z"):
            tw -= 2 * st
            td -= st
            oz += st / 2 if run_face == "+z" else -st / 2
        else:
            td -= 2 * st
            tw -= st
            ox += st / 2 if run_face == "+x" else -st / 2
        if tw < 4 or td < 4:
            break
    if tw >= 4 and td >= 4:
        _parapet(m, F, tw, td, y)


def drum(m, x, z, yaw, w, d, y0, h, rng, run_face=None, run_y=None):
    """Drum tower: a round core ringed with ribs, black slots between them, and a wider cap at the
    top on radial brackets."""
    F = _Frame(x, z, yaw)
    r = min(w, d) / 2
    top = y0 + h
    cap_h = 4.5
    m.add("cyl", F.w(0, y0 + (h - cap_h) / 2, 0), radius=r, height=h - cap_h, rot=[0, 0, 0], band=-1, surface="concrete")
    n = max(10, int(2 * math.pi * r / 2.2))
    for k in range(n):
        a = 2 * math.pi * k / n
        px, pz = math.cos(a) * (r + 0.25), math.sin(a) * (r + 0.25)
        _box(m, F, px, y0 + (h - cap_h) / 2, pz, 0.5, h - cap_h, 0.5, extra_yaw=-math.degrees(a))
        # A slot between this rib and the next.
        a2 = a + math.pi / n
        sx, sz = math.cos(a2) * (r + 0.03), math.sin(a2) * (r + 0.03)
        yaw2 = F.yaw + 90.0 - math.degrees(a2)        # the slot faces straight out
        m.add("windows", F.w(sx, y0 + (h - cap_h) * 0.55 + 6.0, sz), size=[0.6, round(max(4.0, (h - cap_h) * 0.5), 2)],
              rot=[0, round(yaw2, 1), 0], cell=[0.6, FLOOR], win=[0.35, 1.8], lit=0.0, seed=rng.randrange(1 << 30))
    cr = r + 1.8
    m.add("cyl", F.w(0, top - cap_h / 2, 0), radius=cr, height=cap_h, rot=[0, 0, 0], band=-1, surface="concrete")
    m.add("cyl", F.w(0, top + 0.4, 0), radius=cr - 0.6, height=0.8, rot=[0, 0, 0], band=-1, surface="concrete")
    # Brackets under the cap: angled struts from the drum out to the cap's rim.
    for k in range(8):
        a = 2 * math.pi * k / 8
        mid = r + 0.9
        sl = math.hypot(1.8, 2.6)
        pitch = math.degrees(math.atan2(2.6, 1.8))
        _box(m, F, math.cos(a) * mid, top - cap_h - 1.3, math.sin(a) * mid, 0.45, 0.45, sl,
             extra_yaw=90.0 - math.degrees(a), pitch=-pitch)


def stilts(m, x, z, yaw, w, d, y0, h, rng, run_face=None, run_y=None):
    """Stilt block: a mass lifted on a grid of columns (pilotis), open under it, with an egg-crate
    face above. The columns go down into the dark."""
    F = _Frame(x, z, yaw)
    lift = y0 + h * 0.4
    nx_, nz_ = max(2, int(w / 6)), max(2, int(d / 6))
    for i in range(nx_):
        for j in range(nz_):
            px = -w / 2 + 1.2 + i * (w - 2.4) / (nx_ - 1)
            pz = -d / 2 + 1.2 + j * (d - 2.4) / (nz_ - 1)
            m.add("cyl", F.w(px, (y0 + lift) / 2, pz), radius=0.75, height=lift - y0, rot=[0, 0, 0], band=-1, surface="concrete")
    _box(m, F, 0, lift + 0.6, 0, w + 0.4, 1.2, d + 0.4)          # the transfer slab
    block(m, x, z, yaw, w, d, lift + 1.2, h - (lift - y0) - 1.2, rng, run_face=run_face, run_y=run_y, crown=False)


def bastion(m, x, z, yaw, w, d, y0, h, rng, run_face=None, run_y=None):
    """Bastion: a near-windowless megastructure, sloped buttress fins down its long faces, a few
    tall slit windows high up. The VHOLUME wall you run beside."""
    F = _Frame(x, z, yaw)
    top = y0 + h
    _box(m, F, 0, y0 + h / 2, 0, w, h, d)
    long_x = w >= d
    for name, (cx, cz), (nx, nz), L, fyaw in _faces(w, d):
        if name == run_face:
            continue
        is_long = (abs(nz) > 0.5) == long_x
        if is_long:
            n = max(2, int(L / 5.0))
            tx, tz = -nz, nx
            for k in range(n):
                o = -L / 2 + (k + 0.5) * L / n
                bh = h * rng.uniform(0.55, 0.8)
                # A wedge: 2.4 m out at its foot, back to the wall at its top.
                ang = math.degrees(math.atan2(nx, nz))
                p = F.w(cx + tx * (o - 0.5), y0, cz + tz * (o - 0.5))
                m.add("extrude", p, profile=[[0.0, 0.0], [2.4, 0.0], [0.0, bh]], depth=1.0,
                      rot=[0, F.yaw + ang - 90.0, 0], band=-1, surface="concrete")
        _windows(m, F, name, w, d, top - 9.0, top - 2.0, (4.0, 6.0), (0.45, 3.4), rng)
    _box(m, F, 0, top - 0.3, 0, w + 0.8, 0.6, d + 0.8)
    _parapet(m, F, w, d, top)


TYPES = {"eggcrate": block, "slab": slab, "terraced": terraced, "drum": drum, "stilts": stilts, "bastion": bastion}


# ---- Roof furniture (city art pass, owner: "make everything actually look good") -----------------
# Dressing only (Map.deco: no collision), all standing on the roof they're given: legs, plinths and
# sleepers down to y. Concrete and dark steel (tone < 0.5), no markings. Each returns its footprint
# radius and height so a caller can keep them apart and off the routes.

STEEL = 0.42


def tank(m, x, y, z, rng, tone=0.85):
    """A water tank on four legs, tied by beams, a hooped drum with a shallow cap."""
    lh = rng.uniform(2.4, 3.8)
    r = rng.uniform(1.3, 1.7)
    o = r * 0.72
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.deco((x + sx * o, y + lh / 2, z + sz * o), [0.28, lh, 0.28], tone=STEEL)
    for yy in (lh * 0.45, lh - 0.12):           # tie beams: a mid ring and the ring the drum sits on
        for sx in (-1, 1):
            m.deco((x + sx * o, y + yy, z), [0.18, 0.24, 2 * o + 0.28], tone=STEEL)
            m.deco((x, y + yy, z + sx * o), [2 * o + 0.28, 0.24, 0.18], tone=STEEL)
    th = rng.uniform(2.6, 3.6)
    m.deco((x, y + lh + th / 2, z), [2 * r, th, 2 * r], shape="cyl", tone=tone)
    for k in (0.3, 0.7):
        m.deco((x, y + lh + th * k, z), [2 * r + 0.08, 0.12, 2 * r + 0.08], shape="cyl", tone=tone * 0.7)
    m.deco((x, y + lh + th + 0.12, z), [2 * r + 0.25, 0.24, 2 * r + 0.25], shape="cyl", tone=tone * 1.1)
    return r + 0.4, lh + th + 0.3


def plant(m, x, y, z, rng, tone=1.0, yaw=0.0):
    """A plant room: a concrete box on a low plinth, a dark louvre panel, an overhanging lid."""
    w, d, h = rng.uniform(3.2, 5.2), rng.uniform(2.4, 3.4), rng.uniform(2.4, 3.2)
    m.deco((x, y + 0.15, z), [w + 0.3, 0.3, d + 0.3], yaw=yaw, tone=tone * 0.8)
    m.deco((x, y + 0.3 + h / 2, z), [w, h, d], yaw=yaw, tone=tone)
    m.deco((x, y + 0.3 + h + 0.12, z), [w + 0.4, 0.24, d + 0.4], yaw=yaw, tone=tone * 1.08)
    a = math.radians(yaw)
    nx, nz = math.sin(a), math.cos(a)        # the box's +z face
    m.deco((x + nx * (d / 2 + 0.03), y + 0.3 + h * 0.55, z + nz * (d / 2 + 0.03)), [w * 0.55, h * 0.45, 0.06], yaw=yaw, tone=0.22)
    return math.hypot(w, d) / 2 + 0.3, h + 0.6


def vents(m, x, y, z, rng, tone=0.9):
    """Two or three vent stacks on a shared plinth, each capped."""
    m.deco((x, y + 0.2, z), [1.9, 0.4, 1.1], tone=tone * 0.85)
    n = rng.randint(2, 3)
    for k in range(n):
        dx = -0.6 + 1.2 * k / max(1, n - 1)
        dia = rng.uniform(0.4, 0.7)
        h = rng.uniform(1.6, 3.4)
        m.deco((x + dx, y + 0.4 + h / 2, z), [dia, h, dia], shape="cyl", tone=STEEL + 0.1)
        m.deco((x + dx, y + 0.4 + h + 0.08, z), [dia + 0.2, 0.16, dia + 0.2], shape="cyl", tone=STEEL)
    return 1.3, 4.0


def mast(m, x, y, z, rng, tone=0.9):
    """An antenna mast on a concrete pad: a steel stick with a few crossarms near its top."""
    H = rng.uniform(7.0, 13.0)
    m.deco((x, y + 0.3, z), [1.3, 0.6, 1.3], tone=tone)
    m.deco((x, y + 0.6 + H / 2, z), [0.22, H, 0.22], tone=STEEL)
    for k in range(rng.randint(2, 3)):
        yy = y + 0.6 + H * (0.72 + 0.1 * k)
        m.deco((x, yy, z), [1.6 - 0.35 * k, 0.1, 0.1], yaw=rng.choice([0.0, 90.0]), tone=STEEL)
    # Three struts from the pad up the mast (it doesn't stand on a pin).
    for k in range(3):
        a = k * 2.0 * math.pi / 3.0
        L = math.hypot(0.55, 2.2)
        m.deco((x + math.cos(a) * 0.28, y + 0.6 + 1.1, z + math.sin(a) * 0.28), [0.08, L, 0.08],
               yaw=-math.degrees(a) + 90.0, pitch=math.degrees(math.atan2(0.55, 2.2)), tone=STEEL)
    return 0.9, H + 0.6


def hvac(m, x, y, z, rng, tone=0.95, yaw=0.0):
    """A condenser on two sleepers, two dark fan discs on its lid."""
    w, d, h = rng.uniform(1.8, 2.6), rng.uniform(1.2, 1.6), rng.uniform(1.0, 1.4)
    a = math.radians(yaw)
    ax, az = math.cos(a), -math.sin(a)
    for s in (-1, 1):
        m.deco((x + ax * s * w * 0.35, y + 0.12, z + az * s * w * 0.35), [0.22, 0.24, d + 0.3], yaw=yaw, tone=STEEL)
    m.deco((x, y + 0.24 + h / 2, z), [w, h, d], yaw=yaw, tone=tone)
    for s in (-1, 1):
        m.deco((x + ax * s * w * 0.24, y + 0.24 + h + 0.04, z + az * s * w * 0.24), [d * 0.62, 0.08, d * 0.62], shape="cyl", tone=0.2)
    return math.hypot(w, d) / 2 + 0.3, h + 0.4


ROOF_ITEMS = {"tank": tank, "plant": plant, "vents": vents, "mast": mast, "hvac": hvac}


def roofscape(m, x, z, w, d, top, rng, keep_out=lambda px, pz, r: False):
    """Furniture across a tower's roof (inside its parapet): a tank or two, a plant room, vents,
    sometimes a mast. keep_out(px, pz, r) vetoes a spot."""
    if w < 6.0 or d < 6.0:
        return
    placed = []
    want = ["plant", "tank", "vents", "hvac"] + (["mast"] if rng.random() < 0.55 else []) + (["tank"] if w * d > 500 else [])
    for kind in want:
        for _ in range(12):
            px, pz = x + rng.uniform(-w / 2 + 2.6, w / 2 - 2.6), z + rng.uniform(-d / 2 + 2.6, d / 2 - 2.6)
            r = 2.8 if kind in ("plant", "tank") else 1.6
            if keep_out(px, pz, r) or any(math.dist((px, pz), q) < r + qr for q, qr in placed):
                continue
            yaw = rng.choice([0.0, 90.0])
            fn = ROOF_ITEMS[kind]
            rr = fn(m, px, top, pz, rng, yaw=yaw) if kind in ("plant", "hvac") else fn(m, px, top, pz, rng)
            placed.append(((px, pz), rr[0]))
            break
