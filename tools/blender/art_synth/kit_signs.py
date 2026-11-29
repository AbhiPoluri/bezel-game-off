"""Wordless modeled signage: neon tube shapes in metal frames on brackets, holo panels, blade
signs. No letters, glyphs or pseudo-script -- only chevrons, arrows, rings, bars and abstract
marks. Each sign is added into a caller's MB at a wall anchor with an outward normal."""
import math

from mathutils import Vector

import kit_materials as M


def _frame(o, right, up):
    def P(u, v, w=0.0, n=None):
        return o + right * u + up * v + (n * w if n is not None else Vector())
    return P


def _bracket(mb, wall_pt, n, out, z_list, mat):
    for z in z_list:
        a = wall_pt + Vector((0, 0, z))
        b = a + n * out
        mb.beam(a, b, 0.12, 0.12, mat)
        mb.beam(a - Vector((0, 0, 0.6)), b, 0.07, 0.07, mat)


def ring_mark(mb, c, right, up, r, neon, segs=36, splits=1):
    """Full ring, or a ring split into `splits` equal arcs (3+) -- never a single-gap arc,
    which reads as a letter."""
    rad = 0.06 * max(1.0, r / 1.5)
    if splits < 3:
        pts = [c + right * (r * math.cos(2 * math.pi * k / segs)) + up * (r * math.sin(2 * math.pi * k / segs)) for k in range(segs + 1)]
        mb.tube(pts, rad, neon, segs=8)
        return
    gap = 0.32
    arc = 2 * math.pi / splits
    n = max(4, segs // splits)
    for j in range(splits):
        a0 = j * arc + math.pi / 4 + gap / 2
        pts = [c + right * (r * math.cos(a0 + (arc - gap) * k / n)) + up * (r * math.sin(a0 + (arc - gap) * k / n)) for k in range(n + 1)]
        mb.tube(pts, rad, neon, segs=8)


def chevron_mark(mb, c, right, up, w, h, neon, n=3, gap=0.55, point="up"):
    for k in range(n):
        o = c + up * (k * gap * h - (n - 1) * gap * h / 2)
        if point == "up":
            pts = [o - right * w / 2 - up * h / 2, o + up * h / 2 * 0.2, o + right * w / 2 - up * h / 2]
        else:
            pts = [o - up * w / 2 - right * h / 2, o + right * h / 2 * 0.2, o + up * w / 2 - right * h / 2]
        mb.tube(pts, 0.06, neon, segs=8)


def arrow_mark(mb, c, right, up, L, neon):
    tail = c - right * L / 2
    tip = c + right * L / 2
    mb.tube([tail, tip], 0.07, neon, segs=8)
    mb.tube([tip - right * L * 0.25 + up * L * 0.22, tip, tip - right * L * 0.25 - up * L * 0.22], 0.07, neon, segs=8)


def blade_sign(mb, wall_pt, n, h, w, palette, r, z0, depth_out=2.2, kind=None):
    """Vertical blade projecting from a wall: dark framed box, both faces carry stacked wordless
    neon marks (chevrons / rings / gear bars), held on brackets, with a capping light bar."""
    frame = M.plastic("#1c1c22", name="signframe")
    dark = M.metal("#0a0a0e", 0.5, seams=False, name="trim", rust=0.8)
    n = Vector((n[0], n[1], 0)).normalized()
    base = Vector((wall_pt[0], wall_pt[1], z0))
    c = base + n * (depth_out + w / 2)
    _bracket(mb, base, n, depth_out, [h * 0.15, h * 0.85], dark)
    t = 0.45
    side = Vector((-n.y, n.x, 0))
    poly = [c - n * w / 2 - side * t / 2, c + n * w / 2 - side * t / 2, c + n * w / 2 + side * t / 2, c - n * w / 2 + side * t / 2]
    mb.prism([(p.x, p.y) for p in poly], z0, z0 + h, frame, top=frame, bottom=frame, perimeter_uv=False)
    # rim tube
    up = Vector((0, 0, 1))
    kind = kind or r.choice(["chev", "rings", "bars", "mixed"])
    cols = palette
    for s in (-1, 1):
        face_c = c + side * (s * (t / 2 + 0.07))
        rim = [face_c - n * (w / 2 - 0.12) + up * (z0 + 0.15 - face_c.z), face_c + n * (w / 2 - 0.12) + up * (z0 + 0.15 - face_c.z),
               face_c + n * (w / 2 - 0.12) + up * (z0 + h - 0.15 - face_c.z), face_c - n * (w / 2 - 0.12) + up * (z0 + h - 0.15 - face_c.z)]
        rim.append(rim[0])
        mb.tube(rim, 0.05, M.neon(cols[0], 12.0), segs=6)
        mid = Vector((face_c.x, face_c.y, z0 + h / 2))
        if kind == "chev":
            chevron_mark(mb, mid, n, up, w * 0.6, h * 0.12, M.neon(cols[1], 14.0), n=max(3, int(h / (w * 0.8))), gap=1.6)
        elif kind == "rings":
            for k in range(int(h / (w * 1.1))):
                cc = Vector((mid.x, mid.y, z0 + w * 0.6 + k * w * 1.1))
                ring_mark(mb, cc, n, up, w * 0.32, M.neon(cols[(k % (len(cols) - 1)) + 1], 14.0), segs=28)
                ring_mark(mb, cc, n, up, w * 0.17, M.neon(cols[0], 12.0), segs=20, splits=4 if k % 2 else 1)
        elif kind == "bars":
            for k in range(4):
                zz = z0 + h * (0.15 + 0.2 * k)
                gc = ["still", "drift", "rush", "redline"][k]
                mb.tube([Vector((mid.x, mid.y, zz)) - n * w * 0.3, Vector((mid.x, mid.y, zz)) + n * w * 0.3], 0.1, M.neon(gc, 14.0), segs=8)
        else:
            ring_mark(mb, Vector((mid.x, mid.y, z0 + h * 0.75)), n, up, w * 0.3, M.neon(cols[1], 14.0), segs=28)
            chevron_mark(mb, Vector((mid.x, mid.y, z0 + h * 0.35)), n, up, w * 0.55, h * 0.08, M.neon(cols[-1], 14.0), n=3, gap=1.8)
    # top light bar
    mb.tube([c - n * w / 2 + Vector((0, 0, h + 0.15)), c + n * w / 2 + Vector((0, 0, h + 0.15))], 0.07, M.neon(cols[0], 12.0), segs=6)
    return c


def holo_panel(mb, wall_pt, n, w, h, z0, pattern, ca, cb, out=0.6, tilt=0.0):
    """Framed emissive panel (scanline holo face) standing off the wall on brackets."""
    frame = M.plastic("#1c1c22", name="signframe")
    dark = M.metal("#0a0a0e", 0.5, seams=False, name="trim", rust=0.8)
    n = Vector((n[0], n[1], 0)).normalized()
    side = Vector((-n.y, n.x, 0))
    base = Vector((wall_pt[0], wall_pt[1], z0))
    o = base + n * out
    _bracket(mb, base - side * w * 0.35, n, out, [h * 0.2, h * 0.8], dark)
    _bracket(mb, base + side * w * 0.35, n, out, [h * 0.2, h * 0.8], dark)
    tl = Vector((0, 0, 1)) + n * tilt
    corners = [o - side * w / 2, o + side * w / 2, o + side * w / 2 + tl * h, o - side * w / 2 + tl * h]
    # frame box behind
    mb.beam(o + tl * (h / 2) - n * 0.12, o + tl * (h / 2) - n * 0.12 + n * 0.001, w + 0.3, h + 0.3, frame, up=tuple(tl))
    mb.face([c + n * 0.02 for c in corners], M.holo(pattern, ca, cb, 5.0), uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    rim = [c + n * 0.06 for c in corners] + [corners[0] + n * 0.06]
    mb.tube(rim, 0.05, M.neon(ca, 10.0), segs=6)


def wall_neon(mb, wall_pt, n, z0, shape, size, color, out=0.25):
    """A neon form mounted flat on a wall on stand-offs: 'ring', 'arrow', 'chev', 'tri', 'zig'."""
    n = Vector((n[0], n[1], 0)).normalized()
    right = Vector((-n.y, n.x, 0))
    up = Vector((0, 0, 1))
    c = Vector((wall_pt[0], wall_pt[1], z0)) + n * out
    neon = M.neon(color, 14.0)
    if shape == "ring":
        ring_mark(mb, c, right, up, size / 2, neon)
        ring_mark(mb, c, right, up, size / 3.2, neon, splits=4)
    elif shape == "arrow":
        arrow_mark(mb, c, right, up, size, neon)
    elif shape == "chev":
        chevron_mark(mb, c, right, up, size, size * 0.3, neon, n=3, point="right", gap=0.9)
    elif shape == "tri":
        pts = [c + right * (-size / 2) - up * size * 0.4, c + right * (size / 2) - up * size * 0.4, c + up * size * 0.5, c + right * (-size / 2) - up * size * 0.4]
        mb.tube(pts, 0.06, neon, segs=8)
        ring_mark(mb, c - up * size * 0.05, right, up, size * 0.18, M.neon("cyan", 14.0))
    else:  # wave: smooth sine, two periods (a zigzag reads as a letter)
        pts = [c + right * (-size / 2 + k * size / 32) + up * (size * 0.16 * math.sin(k / 32 * 4 * math.pi)) for k in range(33)]
        mb.tube(pts, 0.06, neon, segs=8)
    dark = M.metal("#0a0a0e", 0.5, seams=False, name="trim", rust=0.8)
    for s in (-0.3, 0.3):
        p = c + right * size * s
        mb.beam(p - n * out, p, 0.05, 0.05, dark)
