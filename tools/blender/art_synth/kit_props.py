"""Rooftop and street props. Each function adds geometry into a caller's MB so a whole roof
dresses into one object. All modeled; no text anywhere (pad markings are chevrons and rings)."""
import math

from mathutils import Vector

from kit_core import catenary
import kit_materials as M


def _rot(p, c, a):
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a))


def ac_unit(mb, pos, rz=0.0, s=1.0, housing=None):
    """Condenser: louvred housing, top fan shroud with blades, raised on rails."""
    housing = housing or M.plastic("#8a8b80", name="acunit")
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    x, y, z = pos
    w, d, h = 1.8 * s, 1.1 * s, 1.0 * s
    for k in (-1, 1):
        a = _rot((x - w * 0.45, y + k * d * 0.4), (x, y), rz)
        b = _rot((x + w * 0.45, y + k * d * 0.4), (x, y), rz)
        mb.beam((a[0], a[1], z + 0.08), (b[0], b[1], z + 0.08), 0.12, 0.16, dark)
    mb.box((x, y, z + 0.16 + h / 2), (w, d, h), housing, rz=rz)
    # side louvres
    nx, ny = -math.sin(rz), math.cos(rz)
    for k in range(6):
        zz = z + 0.3 + k * h * 0.12
        a = _rot((x - w * 0.42, y), (x, y), rz)
        b = _rot((x + w * 0.42, y), (x, y), rz)
        for sgn in (-1, 1):
            o = (d / 2 + 0.02) * sgn
            mb.beam((a[0] + nx * o, a[1] + ny * o, zz), (b[0] + nx * o, b[1] + ny * o, zz), 0.05, 0.03, dark)
    # fan shroud + blades
    for k, off in enumerate((-w * 0.24, w * 0.24)):
        c = _rot((x + off, y), (x, y), rz)
        zt = z + 0.16 + h
        mb.cyl((c[0], c[1], zt + 0.06), 0.4 * s, 0.12, dark, segs=20, cap=False)
        mb.cyl((c[0], c[1], zt + 0.02), 0.08 * s, 0.06, dark, segs=8)
        for b in range(5):
            a = b * 2 * math.pi / 5 + k
            mb.beam((c[0], c[1], zt + 0.03), (c[0] + math.cos(a) * 0.36 * s, c[1] + math.sin(a) * 0.36 * s, zt + 0.05), 0.12, 0.015, dark)


def vent_stack(mb, pos, r=0.35, h=1.4):
    m = M.metal("#3a3c44", 0.4, seams=False, name="vent", rust=0.8)
    x, y, z = pos
    mb.cyl((x, y, z + h / 2), r, h, m, segs=14)
    mb.cyl((x, y, z + h + 0.18), r * 1.6, 0.12, m, segs=14, r2=r * 0.4)
    mb.cyl((x, y, z + h + 0.06), r * 1.1, 0.06, m, segs=14)


def mushroom_fan(mb, pos, r=0.7):
    m = M.metal("#2e3038", 0.4, seams=False, name="vent", paint="#3b4a52", rust=0.7)
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    x, y, z = pos
    mb.cyl((x, y, z + 0.35), r, 0.7, m, segs=18)
    for k in range(10):
        a = k * math.pi / 5
        mb.beam((x + math.cos(a) * r, y + math.sin(a) * r, z + 0.75), (x + math.cos(a) * r, y + math.sin(a) * r, z + 1.0), 0.05, 0.05, dark)
    mb.cyl((x, y, z + 1.12), r * 1.25, 0.24, m, segs=18, r2=r * 0.3)


def water_tank(mb, pos, r=1.6, h=3.2):
    """Riveted tank on a braced stand, banded hoops, conical cap, ladder."""
    body = M.metal("#2f2a2a", 0.55, seams=True, name="tank", panel=(1.2, 0.9), paint="#5b3428", rust=1.0, decals=False)
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    x, y, z = pos
    sh = 2.4
    legs = [(x + r * 0.75 * math.cos(a), y + r * 0.75 * math.sin(a)) for a in (0.785, 2.356, 3.927, 5.498)]
    for i, (lx, ly) in enumerate(legs):
        mb.beam((lx, ly, z), (lx, ly, z + sh), 0.18, 0.18, dark)
        nx, ny = legs[(i + 1) % 4]
        mb.beam((lx, ly, z + 0.2), (nx, ny, z + sh - 0.2), 0.07, 0.07, dark)
        mb.beam((lx, ly, z + sh), (nx, ny, z + sh), 0.14, 0.14, dark)
    mb.cyl((x, y, z + sh + h / 2), r, h, body, segs=24)
    for k in range(4):
        mb.cyl((x, y, z + sh + 0.3 + k * (h - 0.6) / 3), r + 0.04, 0.1, dark, segs=24)
    mb.cyl((x, y, z + sh + h + 0.45), r * 1.05, 0.9, body, segs=24, r2=0.15)
    # ladder
    lx, ly = x + r + 0.15, y
    for side in (-0.22, 0.22):
        mb.beam((lx, ly + side, z), (lx, ly + side, z + sh + h), 0.05, 0.05, dark)
    for k in range(int((sh + h) / 0.35)):
        mb.beam((lx, ly - 0.22, z + 0.3 + k * 0.35), (lx, ly + 0.22, z + 0.3 + k * 0.35), 0.03, 0.03, dark)


def dish(mb, pos, r=1.2, az=0.0, el=0.5):
    """Parabolic dish (lathed), feed tripod, yoke mount."""
    m = M.metal("#8a8d94", 0.35, seams=False, name="dish", paint="#b8b6ae", rust=0.35)
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    x, y, z = pos
    mb.cyl((x, y, z + 0.6), 0.12, 1.2, dark, segs=8)
    aim = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
    c = Vector((x, y, z + 1.3))
    ref = Vector((0, 0, 1)) if abs(aim.z) < 0.9 else Vector((1, 0, 0))
    u = aim.cross(ref).normalized()
    v = aim.cross(u).normalized()
    rings = []
    for k in range(7):
        rr = r * k / 6
        depth = (rr * rr) / (4 * r * 0.55)
        rings.append([c + aim * depth + (u * math.cos(a) + v * math.sin(a)) * rr for a in [2 * math.pi * i / 24 for i in range(24)]])
    for k in range(6):
        for i in range(24):
            j = (i + 1) % 24
            mb.face([rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i]], m)
    f = c + aim * r * 0.9
    for a in (0, 2.094, 4.189):
        e = rings[6][int(a / (2 * math.pi) * 24) % 24]
        mb.beam(e, f, 0.04, 0.04, dark)
    mb.cyl(tuple(f), 0.09, 0.2, dark, segs=8)


def hatch(mb, pos, rz=0.0):
    m = M.metal("#3c3d44", 0.45, seams=False, name="hatch", paint="#3d4a3c", rust=0.7)
    paint = M.chevron_paint("drift")
    x, y, z = pos
    mb.box((x, y, z + 0.35), (1.4, 1.4, 0.7), m, rz=rz)
    mb.box((x, y, z + 0.74), (1.5, 1.5, 0.08), m, rz=rz)
    mb.box((x, y, z + 0.79), (1.5, 0.12, 0.03), paint, rz=rz)
    mb.beam((x - 0.3, y + 0.5, z + 0.8), (x + 0.3, y + 0.5, z + 0.8), 0.05, 0.12, m)


def railing(mb, p0, p1, h=1.1, spacing=1.5, mat=None):
    mat = mat or M.metal("#2a2a30", 0.35, seams=False, name="rail")
    p0, p1 = Vector(p0), Vector(p1)
    L = (p1 - p0).length
    n = max(1, int(L / spacing))
    for i in range(n + 1):
        p = p0.lerp(p1, i / n)
        mb.beam(p, p + Vector((0, 0, h)), 0.05, 0.05, mat)
    mb.beam(p0 + Vector((0, 0, h)), p1 + Vector((0, 0, h)), 0.06, 0.06, mat)
    mb.beam(p0 + Vector((0, 0, h * 0.5)), p1 + Vector((0, 0, h * 0.5)), 0.035, 0.035, mat)


def landing_pad(mb, c, r, heading=0.0, accent="drift", edge="still"):
    """Octagonal pad on stub legs: modeled chevrons pointing along `heading`, touchdown ring,
    perimeter light tubes. No markings are glyphs."""
    deck = M.metal("#22232a", 0.55, seams=True, name="deck", panel=(1.2, 1.2), rust=0.6)
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    paint = M.chevron_paint(accent)
    x, y, z = c
    oct_ = [(x + r * math.cos(heading + math.pi / 8 + k * math.pi / 4), y + r * math.sin(heading + math.pi / 8 + k * math.pi / 4)) for k in range(8)]
    mb.prism(oct_, z, z + 0.35, deck, top=deck)
    for px, py in oct_:
        mb.beam((px * 0.85 + x * 0.15, py * 0.85 + y * 0.15, z - 0.8), (px * 0.85 + x * 0.15, py * 0.85 + y * 0.15, z), 0.3, 0.3, dark)
    zt = z + 0.36
    # touchdown ring: 16 raised segments
    for k in range(16):
        if k % 4 == 3:
            continue
        a0, a1 = k * math.pi / 8, (k + 0.8) * math.pi / 8
        pts = []
        for a in (a0, a1):
            pts.append((x + r * 0.55 * math.cos(a), y + r * 0.55 * math.sin(a)))
        for a in (a1, a0):
            pts.append((x + r * 0.62 * math.cos(a), y + r * 0.62 * math.sin(a)))
        mb.prism(pts, zt - 0.02, zt + 0.02, paint, top=paint)
    # three chevrons along the heading
    hx, hy = math.cos(heading), math.sin(heading)
    px, py = -hy, hx
    for k in range(3):
        o = (k - 1) * r * 0.24
        tip = (x + hx * (o + r * 0.12), y + hy * (o + r * 0.12))
        w = r * 0.28
        t = r * 0.07
        arm_l = (tip[0] - hx * w + px * w, tip[1] - hy * w + py * w)
        arm_r = (tip[0] - hx * w - px * w, tip[1] - hy * w - py * w)
        poly = [tip, arm_r, (arm_r[0] - hx * t, arm_r[1] - hy * t), (tip[0] - hx * t * 1.4, tip[1] - hy * t * 1.4), (arm_l[0] - hx * t, arm_l[1] - hy * t), arm_l]
        mb.prism(poly, zt - 0.02, zt + 0.025, paint, top=paint)
    # edge lights
    ring = [(x + (r + 0.05) * math.cos(heading + math.pi / 8 + k * math.pi / 4), y + (r + 0.05) * math.sin(heading + math.pi / 8 + k * math.pi / 4), z + 0.2) for k in range(9)]
    mb.tube(ring, 0.05, M.neon(edge, 10.0), segs=6)


def duct_run(mb, pts, w=0.7, h=0.5):
    m = M.corrugated("#6a6c72", 0.5, name="duct")
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    for a, b in zip(pts[:-1], pts[1:]):
        mb.beam(a, b, w, h, m)
        A, B = Vector(a), Vector(b)
        L = (B - A).length
        for k in range(1, int(L / 1.5)):
            p = A.lerp(B, k * 1.5 / L)
            q = p + (B - A).normalized() * 0.08
            mb.beam(p, q, w + 0.08, h + 0.08, dark)


def cable(mb, p0, p1, sag=1.5, r=0.025, mat=None):
    mat = mat or M.metal("#050506", 0.6, seams=False, name="cable", rust=0.0)
    mb.tube(catenary(p0, p1, sag), r, mat, segs=5)


def catwalk(mb, p0, p1, width=1.6, truss=True):
    """Grated deck with railings both sides and an under-truss."""
    deck = M.metal("#2a2b31", 0.5, seams=False, name="grate", rust=0.8)
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    A, B = Vector(p0), Vector(p1)
    d = (B - A)
    L = d.length
    d.normalize()
    n = Vector((-d.y, d.x, 0)).normalized() * (width / 2)
    for k in range(int(L / 0.4)):
        p = A + d * (k * 0.4)
        mb.beam(p - n, p + n, 0.06, 0.05, deck)
    for s in (-1, 1):
        mb.beam(A + n * s, B + n * s, 0.12, 0.25, dark)
        railing(mb, A + n * s, B + n * s, 1.05, 1.6)
    if truss:
        k = max(2, int(L / 2.0))
        for i in range(k):
            a = A.lerp(B, i / k) - Vector((0, 0, 0.9))
            b = A.lerp(B, (i + 1) / k)
            mb.beam(A.lerp(B, i / k) - Vector((0, 0, 0.9)), A.lerp(B, (i + 1) / k) - Vector((0, 0, 0.9)), 0.1, 0.1, dark)
            mb.beam(a, b, 0.06, 0.06, dark)


def parapet(mb, poly, z, h=1.0, t=0.3, mat=None, neon=None):
    """Roof edge wall with coping; optional neon strip on the outer face."""
    from kit_core import offset
    mat = mat or M.concrete(0.08, 0.6)
    outer = offset(poly, t / 2)
    inner = offset(poly, -t / 2)
    n = len(poly)
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        c, d = inner[(i + 1) % n], inner[i]
        mb.prism([a, b, c, d], z, z + h, mat, top=mat, perimeter_uv=False)
    cap = M.metal("#2a2b31", 0.4, seams=False, name="coping")
    for i in range(n):
        a, b = offset(poly, t / 2 + 0.06)[i], offset(poly, t / 2 + 0.06)[(i + 1) % n]
        c, d = offset(poly, -t / 2 - 0.06)[(i + 1) % n], offset(poly, -t / 2 - 0.06)[i]
        mb.prism([a, b, c, d], z + h, z + h + 0.08, cap, top=cap, perimeter_uv=False)
    if neon is not None:
        ring = offset(poly, t / 2 + 0.08)
        mb.tube([(x, y, z - 0.25) for x, y in ring] + [(ring[0][0], ring[0][1], z - 0.25)], 0.05, neon, segs=6)


def dress_roof(mb, poly, z, r, density=1.0, keep_clear=None):
    """Scatter AC units, vents, fans, a tank and a dish on a roof polygon (axis-aligned bbox
    sampling, rejecting points outside an inset polygon or inside keep_clear(x, y))."""
    from kit_core import offset
    inner = offset(poly, -1.5)
    xs = [p[0] for p in inner]
    ys = [p[1] for p in inner]
    if max(xs) - min(xs) < 3 or max(ys) - min(ys) < 3:
        return
    area = (max(xs) - min(xs)) * (max(ys) - min(ys))
    n = int(area / 30 * density)

    def inside(x, y):
        c = False
        for i in range(len(inner)):
            (x1, y1), (x2, y2) = inner[i - 1], inner[i]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-9) + x1:
                c = not c
        return c

    placed = []
    for _ in range(n * 4):
        if len(placed) >= n:
            break
        x = r.uniform(min(xs), max(xs))
        y = r.uniform(min(ys), max(ys))
        if not inside(x, y) or (keep_clear and keep_clear(x, y)):
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < (pr + 1.8) ** 2 for px, py, pr in placed):
            continue
        k = r.random()
        if k < 0.45:
            ac_unit(mb, (x, y, z), rz=r.choice([0, math.pi / 2]) + r.uniform(-0.05, 0.05))
            placed.append((x, y, 1.1))
        elif k < 0.62:
            vent_stack(mb, (x, y, z), r.uniform(0.2, 0.4), r.uniform(0.8, 2.2))
            placed.append((x, y, 0.5))
        elif k < 0.78:
            mushroom_fan(mb, (x, y, z), r.uniform(0.5, 0.9))
            placed.append((x, y, 1.0))
        elif k < 0.86 and not any(pr > 2 for _, _, pr in placed):
            water_tank(mb, (x, y, z), r.uniform(1.3, 2.0), r.uniform(2.5, 3.8))
            placed.append((x, y, 2.4))
        elif k < 0.94:
            dish(mb, (x, y, z), r.uniform(0.6, 1.4), r.uniform(0, 6.28), r.uniform(0.3, 0.9))
            placed.append((x, y, 1.2))
        else:
            hatch(mb, (x, y, z), r.choice([0, math.pi / 2]))
            placed.append((x, y, 1.0))


def pod_car(mb, pos, heading, body_col="#1c1d24", glow="pink", tail=True):
    """Low wedge city pod: chamfered hull, glass canopy, light bars, under-glow. Modeled, no badges."""
    from kit_core import chamfer, rect
    body = M.metal(body_col, 0.22, seams=False, name="carbody", paint=body_col, rust=0.15)
    glass = M.glass_dark()
    x, y, z = pos
    L, W = 4.6, 2.0
    ca, sa = math.cos(heading), math.sin(heading)

    def tr(poly):
        return [(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in poly]

    hull = chamfer(rect(0, 0, L, W), [0.7, 0.9, 0.9, 0.7])
    mb.prism(tr(hull), z + 0.3, z + 0.95, body, top=body, bottom=body)
    cab = chamfer(rect(-0.3, 0, 2.4, 1.6), 0.5)
    mb.prism(tr(cab), z + 0.95, z + 1.45, glass, top=glass)
    fwd = Vector((ca, sa, 0))
    side = Vector((-sa, ca, 0))
    c = Vector((x, y, z))
    head = c + fwd * (L / 2 + 0.02)
    mb.tube([head - side * 0.8 + Vector((0, 0, 0.7)), head + side * 0.8 + Vector((0, 0, 0.7))], 0.05, M.neon("white", 60.0), segs=6)
    if tail:
        back = c - fwd * (L / 2 + 0.02)
        mb.tube([back - side * 0.85 + Vector((0, 0, 0.75)), back + side * 0.85 + Vector((0, 0, 0.75))], 0.08, M.neon("redline", 50.0), segs=6)
    mb.tube([c - fwd * 1.6 - side * 0.9 + Vector((0, 0, 0.28)), c + fwd * 1.6 - side * 0.9 + Vector((0, 0, 0.28))], 0.04, M.neon(glow, 12.0), segs=6)
    mb.tube([c - fwd * 1.6 + side * 0.9 + Vector((0, 0, 0.28)), c + fwd * 1.6 + side * 0.9 + Vector((0, 0, 0.28))], 0.04, M.neon(glow, 12.0), segs=6)
    for s in (-1, 1):
        for f in (-1, 1):
            mb.cyl(tuple(c + fwd * f * 1.4 + side * s * 0.85 + Vector((0, 0, 0.34))), 0.34, 0.25, M.metal("#08080a", 0.6, seams=False, name="tyre", rust=0.0), segs=12, axis="Y" if abs(sa) < 0.7 else "X")


def street_lamp(mb, base, n, color="white"):
    """Pole with a cantilever arm and a linear light bar over the road."""
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    n = Vector((n[0], n[1], 0)).normalized()
    b = Vector(base)
    top = b + Vector((0, 0, 7.5))
    mb.cyl(tuple(b + Vector((0, 0, 3.75))), 0.12, 7.5, dark, segs=8)
    tip = top + n * 3.0
    mb.beam(top, tip, 0.14, 0.14, dark)
    mb.beam(b + Vector((0, 0, 6.2)), top + n * 1.6, 0.06, 0.06, dark)
    mb.box(tuple(tip - n * 0.8 - Vector((0, 0, 0.12))), (1.6 if abs(n.x) > 0.5 else 0.35, 0.35 if abs(n.x) > 0.5 else 1.6, 0.18), dark)
    mb.tube([tip - n * 1.5 - Vector((0, 0, 0.25)), tip - n * 0.1 - Vector((0, 0, 0.25))], 0.05, M.neon(color, 20.0), segs=6)


def shopfront(mb, wall_x0, wall_x1, y0, y1, n, r, colors):
    """Ground-floor frontage along a facade: lit glazing bays, pilasters, an awning with a neon
    edge. wall at x between wall_x0 (inside) and wall_x1 (face); n = +1/-1 toward the street."""
    dark = M.metal("#141418", 0.5, seams=False, name="trim", rust=0.7)
    conc = M.concrete(0.08, 0.6)
    face = wall_x1
    bay = r.uniform(3.0, 4.5)
    yy = y0
    while yy < y1 - 1.0:
        ye = min(y1, yy + bay)
        c = r.choice(colors)
        lit = M.emissive_flat(c, r.uniform(1.2, 3.0)) if r.random() < 0.8 else M.glass_dark()
        mb.face([(face + n * 0.01, yy + 0.3, 0.4), (face + n * 0.01, ye - 0.3, 0.4), (face + n * 0.01, ye - 0.3, 3.4), (face + n * 0.01, yy + 0.3, 3.4)][::(1 if n > 0 else -1)], lit)
        mb.box((face + n * 0.15, yy + 0.15, 2.0), (0.3, 0.3, 4.0), conc)
        # roller-shutter box + awning
        mb.box((face + n * 0.25, (yy + ye) / 2, 3.7), (0.5, ye - yy, 0.5), dark)
        if r.random() < 0.6:
            ac = r.choice(colors)
            p0 = (face + n * 0.3, yy + 0.2, 3.9)
            p1 = (face + n * 2.2, yy + 0.2, 3.3)
            p2 = (face + n * 2.2, ye - 0.2, 3.3)
            p3 = (face + n * 0.3, ye - 0.2, 3.9)
            mb.face([p0, p1, p2, p3], M.holo("bars", ac, "magenta", 1.2))
            mb.tube([p1, p2], 0.04, M.neon(ac, 12.0), segs=6)
        yy = ye
