"""Rooftop clutter and street furniture: water towers, bulkheads, vents, chimneys, skylights, masts,
fire escapes, deco street lamps. Each function writes into a MeshBuilder at a world position.
"""
import math
from nk_core import Frame


def water_tower(mb, x, y, z, r=2.0, tank_h=4.2, leg_h=4.0, lod=0):
    """Timber-stave tank on a braced steel stand, iron hoops, conical cap with finial, access ladder."""
    legs = 4
    lr = r * 0.8
    tz = z + leg_h
    tops = []
    for i in range(legs):
        a = math.pi / 4 + i * math.pi / 2
        bx, by = x + lr * 1.15 * math.cos(a), y + lr * 1.15 * math.sin(a)
        tx, ty = x + lr * math.cos(a), y + lr * math.sin(a)
        mb.tube([(bx, by, z), (tx, ty, tz)], 0.09, "iron", seg=6)
        mb.box((bx - 0.25, by - 0.25, z), (bx + 0.25, by + 0.25, z + 0.35), "stone")   # footings
        tops.append(((bx, by), (tx, ty)))
    if lod == 0:
        for i in range(legs):
            (b0, t0), (b1, t1) = tops[i], tops[(i + 1) % legs]
            mid = 0.5
            m0 = (b0[0] + (t0[0] - b0[0]) * mid, b0[1] + (t0[1] - b0[1]) * mid, z + leg_h * mid)
            m1 = (b1[0] + (t1[0] - b1[0]) * mid, b1[1] + (t1[1] - b1[1]) * mid, z + leg_h * mid)
            mb.tube([(b0[0], b0[1], z + 0.4), m1], 0.035, "iron", seg=4)
            mb.tube([(b1[0], b1[1], z + 0.4), m0], 0.035, "iron", seg=4)
            mb.tube([m0, (t1[0], t1[1], tz)], 0.035, "iron", seg=4)
            mb.tube([m1, (t0[0], t0[1], tz)], 0.035, "iron", seg=4)
            mb.tube([m0, m1], 0.04, "iron", seg=4)
    # platform with railing
    mb.cylinder(x, y, r * 1.18, tz - 0.12, tz, "iron", seg=20, cap_bot=True)
    if lod == 0:
        ring = [(x + r * 1.15 * math.cos(2 * math.pi * k / 24), y + r * 1.15 * math.sin(2 * math.pi * k / 24), tz + 0.9)
                for k in range(25)]
        mb.tube(ring, 0.025, "iron", seg=4)
        for k in range(0, 24, 3):
            px, py = ring[k][0], ring[k][1]
            mb.tube([(px, py, tz), (px, py, tz + 0.9)], 0.02, "iron", seg=3)
    # tank: slightly tapered staves (wood) with hoops
    mb.cylinder(x, y, r, tz, tz + tank_h, "wood", seg=28, r_top=r * 0.96, cap_top=False)
    nh = 6 if lod == 0 else 3
    for k in range(nh):
        hz = tz + 0.35 + k * (tank_h - 0.6) / (nh - 1)
        rr = r * (1 - 0.04 * (hz - tz) / tank_h) + 0.03
        mb.cylinder(x, y, rr, hz, hz + 0.07, "iron", seg=28, cap_top=False)
    # conical roof with overhang + finial
    rz = tz + tank_h
    mb.cylinder(x, y, r * 1.06, rz, rz + r * 0.62, "sheet", seg=28, r_top=0.08, cap_bot=True)
    mb.cylinder(x, y, 0.06, rz + r * 0.6, rz + r * 0.6 + 0.6, "iron", seg=6)
    mb.cylinder(x, y, 0.14, rz + r * 0.6 + 0.6, rz + r * 0.6 + 0.75, "iron", seg=8)
    if lod == 0:
        # ladder up one side
        lx, ly = x + r * 1.02, y
        for side in (-0.2, 0.2):
            mb.tube([(lx + 0.1, ly + side, z), (lx + 0.1, ly + side, rz)], 0.02, "iron", seg=3)
        for k in range(int((rz - z) / 0.35)):
            zz = z + 0.2 + k * 0.35
            mb.tube([(lx + 0.1, ly - 0.2, zz), (lx + 0.1, ly + 0.2, zz)], 0.015, "iron", seg=3)
    return (x, y, rz + r * 0.6 + 0.75)


def bulkhead(mb, x0, y0, x1, y1, z, h=3.2, wall="brick", door_side=0, lod=0):
    """Stair/elevator penthouse: brick walls, stone coping, a steel door, louvred vent, and a lamp over the door."""
    mb.box((x0, y0, z), (x1, y1, z + h), wall)
    mb.box((x0 - 0.15, y0 - 0.15, z + h), (x1 + 0.15, y1 + 0.15, z + h + 0.18), "stone")
    mb.box((x0 + 0.2, y0 + 0.2, z + h + 0.18), (x1 - 0.2, y1 - 0.2, z + h + 0.3), "roof")
    fr = Frame((x0, y0, z), (1, 0, 0), (0, -1, 0))
    w = x1 - x0
    if lod == 0:
        fr.box(mb, w / 2 - 0.5, w / 2 + 0.5, 0.0, 0.04, 0.0, 2.1, "sheet")
        fr.box(mb, w / 2 - 0.6, w / 2 + 0.6, 0.0, 0.12, 2.1, 2.25, "stone")
        # louvre slats
        for k in range(6):
            zz = 2.5 + k * 0.08
            if zz > h - 0.2:
                break
        lv = Frame((x1, y0, z), (0, 1, 0), (1, 0, 0))
        d = y1 - y0
        for k in range(7):
            zz = h - 1.3 + k * 0.13
            lv.box(mb, d / 2 - 0.6, d / 2 + 0.6, 0.0, 0.08, zz, zz + 0.05, "iron")
        # caged bulkhead lamp
        mb.cylinder(x0 + w / 2, y0 - 0.25, 0.1, z + 2.45, z + 2.65, "lamp_glass", seg=8)
        mb.cylinder(x0 + w / 2, y0 - 0.25, 0.13, z + 2.65, z + 2.72, "iron", seg=8)
    return (x0 + w / 2, y0 - 0.4, z + 2.55)


def mushroom_vent(mb, x, y, z, r=0.3, h=0.9):
    mb.cylinder(x, y, r, z, z + h, "sheet", seg=10)
    mb.cylinder(x, y, r * 1.7, z + h + 0.12, z + h + 0.35, "sheet", seg=10, r_top=r * 0.4, cap_bot=True)
    for k in range(4):
        a = k * math.pi / 2
        mb.tube([(x + r * math.cos(a), y + r * math.sin(a), z + h), (x + r * math.cos(a), y + r * math.sin(a), z + h + 0.15)],
                0.02, "iron", seg=3)


def gooseneck(mb, x, y, z, r=0.18, h=1.2, yaw=0.0):
    pts = [(x, y, z), (x, y, z + h)]
    for k in range(1, 7):
        a = k / 6 * math.pi
        pts.append((x + 0.35 * (1 - math.cos(a)) * math.cos(yaw), y + 0.35 * (1 - math.cos(a)) * math.sin(yaw),
                    z + h + 0.35 * math.sin(a)))
    mb.tube(pts, r, "sheet", seg=8)


def chimney(mb, x, y, z, w=0.9, h=2.4, wall="brick"):
    mb.box((x - w / 2, y - w / 2, z), (x + w / 2, y + w / 2, z + h), wall)
    mb.box((x - w / 2 - 0.1, y - w / 2 - 0.1, z + h), (x + w / 2 + 0.1, y + w / 2 + 0.1, z + h + 0.2), "stone")
    for dx in (-0.2, 0.2):
        mb.cylinder(x + dx, y, 0.12, z + h + 0.2, z + h + 0.6, "iron", seg=8)


def skylight(mb, x0, y0, x1, y1, z, h=0.9, lit=0.0):
    """Pitched skylight: curb, ridge, glass slopes with glazing bars."""
    mb.box((x0, y0, z), (x1, y1, z + 0.45), "brick")
    cx = (x0 + x1) / 2
    zz = z + 0.45
    at = (lit, 0.5, 0.0, 0.0)
    mb.face([(x0, y0, zz), (cx, y0, zz + h), (cx, y1, zz + h), (x0, y1, zz)], "glass",
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)], attr=at)
    mb.face([(cx, y0, zz + h), (x1, y0, zz), (x1, y1, zz), (cx, y1, zz + h)], "glass",
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)], attr=at)
    mb.face([(x0, y0, zz), (x1, y0, zz), (cx, y0, zz + h)], "iron")
    mb.face([(x1, y1, zz), (x0, y1, zz), (cx, y1, zz + h)], "iron")
    n = max(2, int((y1 - y0) / 0.6))
    for k in range(n + 1):
        yy = y0 + (y1 - y0) * k / n
        mb.tube([(x0, yy, zz + 0.02), (cx, yy, zz + h + 0.02), (x1, yy, zz + 0.02)], 0.025, "iron", seg=4)
    mb.tube([(cx, y0, zz + h + 0.03), (cx, y1, zz + h + 0.03)], 0.04, "iron", seg=4)


def duct(mb, pts, r=0.25):
    mb.tube(pts, r, "sheet", seg=10)
    for p in pts[1:-1]:
        mb.cylinder(p[0], p[1], r * 1.2, p[2] - r * 1.3 - 0.4, p[2] - r * 0.9, "iron", seg=6)


def radio_mast(mb, x, y, z, h=9.0, guys=True):
    mb.cylinder(x, y, 0.08, z, z + h, "iron", seg=6, r_top=0.03)
    for k in range(1, 4):
        zz = z + h * k / 4
        mb.tube([(x - 0.6, y, zz), (x + 0.6, y, zz)], 0.02, "iron", seg=3)
    if guys:
        for k in range(3):
            a = k * 2 * math.pi / 3 + 0.4
            mb.tube([(x, y, z + h * 0.8), (x + h * 0.45 * math.cos(a), y + h * 0.45 * math.sin(a), z)], 0.008, "iron", seg=3)
    mb.cylinder(x, y, 0.09, z + h, z + h + 0.18, "neon_redline", seg=6)
    return (x, y, z + h + 0.1)


def fire_escape(mb, fr, a0, a1, z0, z1, floor_h=3.5, depth=1.25):
    """Fire escape: grated landings per floor, railings, zig-zag stairs, wall brackets."""
    floors = int((z1 - z0) / floor_h)
    for f in range(floors + 1):
        z = z0 + f * floor_h
        fr.box(mb, a0, a1, 0.3, 0.3 + depth, z, z + 0.06, "iron")
        if True:
            # railing: top rail + mid rail + balusters
            rail = [fr.p(a0, 0.3, z + 1.0), fr.p(a0, 0.3 + depth, z + 1.0), fr.p(a1, 0.3 + depth, z + 1.0), fr.p(a1, 0.3, z + 1.0)]
            mb.tube(rail, 0.025, "iron", seg=4)
            mb.tube([fr.p(a0, 0.3 + depth, z + 0.5), fr.p(a1, 0.3 + depth, z + 0.5)], 0.015, "iron", seg=3)
            n = int((a1 - a0) / 0.25)
            for k in range(n + 1):
                a = a0 + (a1 - a0) * k / n
                mb.tube([fr.p(a, 0.3 + depth, z), fr.p(a, 0.3 + depth, z + 1.0)], 0.012, "iron", seg=3)
            # brackets
            for a in (a0 + 0.2, a1 - 0.2):
                mb.tube([fr.p(a, 0.3, z - 0.9), fr.p(a, 0.3 + depth * 0.9, z)], 0.03, "iron", seg=4)
        if f < floors:
            # stair from this landing up to the next, alternating direction
            if f % 2 == 0:
                s0, s1 = a1 - 0.3, a0 + (a1 - a0) * 0.45
            else:
                s0, s1 = a0 + 0.3, a0 + (a1 - a0) * 0.55
            for dd in (0.4, 0.4 + depth * 0.55):
                mb.tube([fr.p(s0, 0.3 + dd, z + 0.06), fr.p(s1, 0.3 + dd, z + floor_h)], 0.03, "iron", seg=4)
            steps = 12
            for k in range(steps):
                t = (k + 0.5) / steps
                a = s0 + (s1 - s0) * t
                zz = z + 0.06 + (floor_h - 0.06) * t
                mb.tube([fr.p(a, 0.4, zz), fr.p(a, 0.4 + depth * 0.55, zz)], 0.02, "iron", seg=3)
            mb.tube([fr.p(s0, 0.4 + depth * 0.55, z + 1.0), fr.p(s1, 0.4 + depth * 0.55, z + floor_h + 1.0)], 0.02, "iron", seg=3)


def street_lamp(mb, x, y, z=0.0, h=5.2, arm_dir=(1, 0), double=False):
    """Deco street lamp: fluted base, tapered post, scrolled arm, lantern with ribbed glass."""
    mb.cylinder(x, y, 0.32, z, z + 0.35, "iron", seg=12)
    mb.cylinder(x, y, 0.24, z + 0.35, z + 1.2, "iron", seg=12, r_top=0.14)
    for k in range(8):
        a = k * math.pi / 4
        mb.box((x + 0.17 * math.cos(a) - 0.03, y + 0.17 * math.sin(a) - 0.03, z + 0.4),
               (x + 0.17 * math.cos(a) + 0.03, y + 0.17 * math.sin(a) + 0.03, z + 1.05), "iron")
    mb.cylinder(x, y, 0.09, z + 1.2, z + h, "iron", seg=10, r_top=0.06)
    mb.cylinder(x, y, 0.14, z + h - 0.1, z + h + 0.1, "iron", seg=10)
    heads = []
    dirs = [arm_dir] + ([(-arm_dir[0], -arm_dir[1])] if double else [])
    for dx, dy in dirs:
        L = 1.1
        pts = [(x, y, z + h - 0.6)]
        for k in range(1, 9):
            t = k / 8
            pts.append((x + dx * L * t, y + dy * L * t, z + h - 0.6 + 0.55 * math.sin(t * math.pi * 0.7)))
        mb.tube(pts, 0.04, "iron", seg=5)
        hx, hy = x + dx * L, y + dy * L
        hz = z + h - 0.2
        mb.cylinder(hx, hy, 0.05, hz - 0.2, hz, "iron", seg=6)
        mb.cylinder(hx, hy, 0.26, hz - 0.3, hz - 0.2, "iron", seg=12, r_top=0.1)
        mb.cylinder(hx, hy, 0.2, hz - 0.85, hz - 0.3, "lamp_glass", seg=12, r_top=0.24, cap_bot=True)
        mb.cylinder(hx, hy, 0.22, hz - 0.92, hz - 0.85, "iron", seg=12)
        heads.append((hx, hy, hz - 0.55))
    return heads


def streamline_car(mb, x, y, yaw, z=0.0, paint="paint", lights_on=True):
    """1940s fastback sedan: lofted rounded body, separate pontoon fenders, chrome grille bars, wheels.
    Returns (headlight points, forward vector) so the scene can add lamps."""
    c, s = math.cos(yaw), math.sin(yaw)

    def W(lx, ly, lz):
        return (x + lx * c - ly * s, y + lx * s + ly * c, z + lz)

    L = 5.2
    # stations: (x along length from rear, half width, bottom z, top z)
    st = [(0.0, 0.70, 0.42, 0.85), (0.25, 0.86, 0.36, 1.12), (0.8, 0.9, 0.34, 1.38), (1.4, 0.9, 0.34, 1.55),
          (2.2, 0.9, 0.34, 1.58), (2.9, 0.88, 0.34, 1.42), (3.3, 0.86, 0.34, 1.12), (4.2, 0.82, 0.36, 1.02),
          (4.9, 0.68, 0.4, 0.92), (5.2, 0.4, 0.48, 0.8)]
    rings = []
    for (lx, hw, zb, zt) in st:
        ring = []
        for k in range(16):
            a = 2 * math.pi * k / 16
            ca, sa = math.cos(a), math.sin(a)
            # superellipse cross-section
            py = hw * math.copysign(abs(ca) ** 0.5, ca)
            pz = (zb + zt) / 2 + (zt - zb) / 2 * math.copysign(abs(sa) ** 0.6, sa)
            ring.append(W(lx - L / 2, py, pz))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(16):
            mb.face([rings[i][k], rings[i + 1][k], rings[i + 1][(k + 1) % 16], rings[i][(k + 1) % 16]], paint)
    mb.face(list(reversed(rings[0])), paint)
    mb.face(rings[-1], paint)
    # glasshouse: dark windows band on the cabin
    for side in (-1, 1):
        pts = [W(-0.95, side * 0.84, 1.18), W(0.55, side * 0.84, 1.18), W(0.35, side * 0.78, 1.48), W(-0.6, side * 0.78, 1.5)]
        mb.face(pts if side > 0 else list(reversed(pts)), "glass", uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    # pontoon fenders over the wheels
    for lx in (-1.55, 1.45):
        for side in (-1, 1):
            pts = []
            for k in range(9):
                a = math.pi * k / 8
                pts.append((lx + 0.62 * math.cos(a), 0.42 + 0.5 * math.sin(a)))
            for k in range(8):
                p0, p1 = pts[k], pts[k + 1]
                q = [W(p0[0], side * 0.97, p0[1]), W(p1[0], side * 0.97, p1[1]), W(p1[0], side * 0.6, p1[1]), W(p0[0], side * 0.6, p0[1])]
                mb.face(q if side > 0 else list(reversed(q)), paint)
            # wheel (tyre + whitewall disc)
            cxw = W(lx, side * 0.82, 0.36)
            ring = []
            for k in range(14):
                a = 2 * math.pi * k / 14
                ring.append((lx + 0.36 * math.cos(a), 0.36 + 0.36 * math.sin(a)))
            mb.tube([W(lx, side * 0.68, 0.36), W(lx, side * 0.92, 0.36)], 0.36, "iron", seg=14)
            mb.face([W(px, side * 0.93, pz) for px, pz in (ring if side > 0 else list(reversed(ring)))], "chrome")
    # chrome grille bars and bumpers
    for k in range(5):
        lz = 0.5 + k * 0.08
        mb.tube([W(2.58, -0.32, lz), W(2.66, 0.0, lz + 0.02), W(2.58, 0.32, lz)], 0.015, "chrome", seg=4)
    mb.tube([W(2.75, -0.85, 0.42), W(2.8, 0.0, 0.42), W(2.75, 0.85, 0.42)], 0.06, "chrome", seg=6)
    mb.tube([W(-2.65, -0.8, 0.45), W(-2.7, 0.0, 0.45), W(-2.65, 0.8, 0.45)], 0.06, "chrome", seg=6)
    heads = []
    for side in (-1, 1):
        hp = W(2.2, side * 0.62, 0.92)
        mb.tube([W(2.12, side * 0.62, 0.92), W(2.3, side * 0.62, 0.92)], 0.11, "lamp_glass" if lights_on else "chrome", seg=8)
        mb.tube([W(-2.62, side * 0.55, 0.8), W(-2.5, side * 0.55, 0.8)], 0.06, "tail" if lights_on else "awning", seg=6)
        heads.append(W(2.45, side * 0.62, 0.92))
    return heads, (c, s)


def figure(mb, x, y, yaw, z=0.0, coat="sheet", smoking=False, scale=1.0):
    """Trench coat + fedora silhouette (the noir figure). Elliptical lofted coat, shoulders, head, hat."""
    c, s = math.cos(yaw), math.sin(yaw)
    k = scale

    def W(lx, ly, lz):
        return (x + (lx * c - ly * s) * k, y + (lx * s + ly * c) * k, z + lz * k)

    # (height, half-depth along facing x, half-width y)
    sec = [(0.42, 0.2, 0.3), (0.8, 0.17, 0.26), (1.1, 0.15, 0.22), (1.3, 0.15, 0.24), (1.45, 0.16, 0.27),
           (1.52, 0.12, 0.2), (1.56, 0.06, 0.07)]
    seg = 14
    rings = [[W(dx * math.cos(2 * math.pi * i / seg), dy * math.sin(2 * math.pi * i / seg), h) for i in range(seg)]
             for h, dx, dy in sec]
    for a in range(len(rings) - 1):
        for i in range(seg):
            mb.face([rings[a][i], rings[a][(i + 1) % seg], rings[a + 1][(i + 1) % seg], rings[a + 1][i]], coat)
    mb.face(list(reversed(rings[0])), coat)
    # legs + shoes
    for side in (-1, 1):
        mb.tube([W(0.0, side * 0.1, 0.0), W(0.0, side * 0.1, 0.48)], 0.065 * k, coat, seg=6)
        mb.tube([W(-0.03, side * 0.1, 0.03), W(0.12, side * 0.1, 0.03)], 0.04 * k, coat, seg=5)
    # head
    hz = 1.67
    for a in range(5):
        t0 = -math.pi / 2 + math.pi * a / 5
        t1 = -math.pi / 2 + math.pi * (a + 1) / 5
        for i in range(10):
            p0 = 2 * math.pi * i / 10
            p1 = 2 * math.pi * (i + 1) / 10
            r = 0.1
            q = [W(r * math.cos(t0) * math.cos(p0), r * math.cos(t0) * math.sin(p0), hz + r * math.sin(t0)),
                 W(r * math.cos(t0) * math.cos(p1), r * math.cos(t0) * math.sin(p1), hz + r * math.sin(t0)),
                 W(r * math.cos(t1) * math.cos(p1), r * math.cos(t1) * math.sin(p1), hz + r * math.sin(t1)),
                 W(r * math.cos(t1) * math.cos(p0), r * math.cos(t1) * math.sin(p0), hz + r * math.sin(t1))]
            mb.face(q, coat)
    # fedora: brim (thin disc, slight snap) + pinched crown
    brim = [W(0.22 * math.cos(2 * math.pi * i / 16), 0.2 * math.sin(2 * math.pi * i / 16),
              1.745 + (0.012 if math.cos(2 * math.pi * i / 16) > 0.3 else 0.0)) for i in range(16)]
    brim2 = [(b[0], b[1], b[2] + 0.02 * k) for b in brim]
    mb.face(list(reversed(brim)), coat)
    mb.face(brim2, coat)
    for i in range(16):
        mb.face([brim[i], brim[(i + 1) % 16], brim2[(i + 1) % 16], brim2[i]], coat)
    crown_b = [W(0.11 * math.cos(2 * math.pi * i / 12), 0.1 * math.sin(2 * math.pi * i / 12), 1.76) for i in range(12)]
    crown_t = [W(0.09 * math.cos(2 * math.pi * i / 12), 0.085 * math.sin(2 * math.pi * i / 12),
                 1.88 - (0.025 if abs(math.sin(2 * math.pi * i / 12)) < 0.3 else 0.0)) for i in range(12)]
    for i in range(12):
        mb.face([crown_b[i], crown_b[(i + 1) % 12], crown_t[(i + 1) % 12], crown_t[i]], coat)
    mb.face(crown_t, coat)
    # hatband
    mb.tube([W(0.112 * math.cos(2 * math.pi * i / 12), 0.102 * math.sin(2 * math.pi * i / 12), 1.785) for i in range(13)],
            0.012 * k, "awning", seg=4)
    if smoking:
        mb.tube([W(0.1, 0.02, 1.63), W(0.17, 0.04, 1.62)], 0.008 * k, "bulb", seg=4)
        mb.tube([W(0.17, 0.04, 1.62), W(0.18, 0.045, 1.62)], 0.011 * k, "neon_redline", seg=4)
        return W(0.2, 0.05, 1.63)
    return None
