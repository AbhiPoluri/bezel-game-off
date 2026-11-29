"""Modeled, wordless signs: neon tube symbols, deco blade signs on brackets, marquee bulbs, rooftop
neon on lattice frames. No letters anywhere: stars, arrows, chevrons, a coffee cup, a trumpet,
a cocktail glass, a musical note, a crescent moon.

Symbols are 2D polylines in a unit box (x in -0.5..0.5, y in 0..1), placed on a sign plane.
"""
import math
from nk_core import Frame


# ----------------------------------------------------------------------------- symbol library
def _circle(cx, cy, r, a0=0.0, a1=2 * math.pi, n=20):
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]


def sym_star(s=1.0):
    pts = []
    for k in range(11):
        r = 0.48 if k % 2 == 0 else 0.2
        a = math.pi / 2 + k * math.pi / 5
        pts.append((r * math.cos(a) * s, 0.5 + r * math.sin(a) * s))
    return [pts]


def sym_arrow_down():
    return [[(-0.12, 1.0), (-0.12, 0.35), (-0.35, 0.35), (0.0, 0.0), (0.35, 0.35), (0.12, 0.35), (0.12, 1.0), (-0.12, 1.0)]]


def sym_arrow_right():
    return [[(-0.5, 0.42), (0.1, 0.42), (0.1, 0.25), (0.5, 0.5), (0.1, 0.75), (0.1, 0.58), (-0.5, 0.58), (-0.5, 0.42)]]


def sym_chevrons(n=3):
    out = []
    for k in range(n):
        y = 0.15 + k * 0.28
        out.append([(-0.4, y + 0.25), (0.0, y), (0.4, y + 0.25)])
    return out


def sym_cup():
    cup = [(-0.32, 0.62), (-0.28, 0.25), (-0.18, 0.12), (0.18, 0.12), (0.28, 0.25), (0.32, 0.62), (-0.32, 0.62)]
    handle = _circle(0.36, 0.42, 0.11, -math.pi / 2, math.pi / 2, 10)
    saucer = [(-0.45, 0.06), (0.45, 0.06)]
    steam = []
    for dx in (-0.12, 0.1):
        steam.append([(dx + 0.06 * math.sin(t * math.pi * 2), 0.7 + t * 0.28) for t in [k / 10 for k in range(11)]])
    return [cup, handle, saucer] + steam


def sym_trumpet():
    # bell flaring to the right, tube to the left, three valves
    bell_top = [(0.05, 0.56), (0.25, 0.6), (0.38, 0.68), (0.47, 0.82)]
    bell_bot = [(0.05, 0.44), (0.25, 0.4), (0.38, 0.32), (0.47, 0.18)]
    bell_mouth = [(0.47, 0.82), (0.5, 0.5), (0.47, 0.18)]
    tube = [(0.05, 0.56), (-0.42, 0.56)]
    tube2 = [(0.05, 0.44), (-0.2, 0.44)]
    loop = [(-0.2, 0.44)] + _circle(-0.2, 0.33, 0.11, math.pi / 2, 3 * math.pi / 2, 10)[1:] + [(0.05, 0.22)]
    mouth = [(-0.42, 0.5), (-0.42, 0.62)]
    valves = [[(x, 0.56), (x, 0.74)] for x in (-0.22, -0.12, -0.02)]
    caps = [[(x - 0.035, 0.76), (x + 0.035, 0.76)] for x in (-0.22, -0.12, -0.02)]
    return [bell_top, bell_bot, bell_mouth, tube, tube2, loop, mouth] + valves + caps


def sym_cocktail():
    glass = [(-0.4, 0.92), (0.4, 0.92), (0.0, 0.48), (-0.4, 0.92)]
    stem = [(0.0, 0.48), (0.0, 0.1)]
    base = [(-0.22, 0.08), (0.22, 0.08)]
    olive = _circle(0.1, 0.76, 0.07, 0, 2 * math.pi, 12)
    pick = [(0.1, 0.76), (0.28, 1.0)]
    return [glass, stem, base, olive, pick]


def sym_note():
    head = _circle(-0.12, 0.2, 0.15, 0, 2 * math.pi, 16)
    stem = [(0.03, 0.22), (0.03, 0.92)]
    flag = [(0.03, 0.92), (0.2, 0.8), (0.3, 0.62), (0.22, 0.45)]
    return [head, stem, flag]


def sym_moon():
    outer = _circle(0.0, 0.5, 0.42, math.pi * 0.35, math.pi * 1.65, 18)
    inner = _circle(0.16, 0.5, 0.34, math.pi * 1.55, math.pi * 0.45, 16)
    return [outer + inner[1:]]


def sym_diamond():
    return [[(0, 0.95), (0.38, 0.5), (0, 0.05), (-0.38, 0.5), (0, 0.95)], [(0, 0.75), (0.18, 0.5), (0, 0.25), (-0.18, 0.5), (0, 0.75)]]


def _offset_outline(center, w0, w1):
    """Closed outline around a centreline with width growing from w0 to w1 (a tube drawn as neon)."""
    n = len(center)
    left, right = [], []
    for i in range(n):
        p0 = center[max(i - 1, 0)]
        p1 = center[min(i + 1, n - 1)]
        tx, ty = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(tx, ty) or 1
        nx, ny = -ty / L, tx / L
        w = (w0 + (w1 - w0) * i / (n - 1)) / 2
        left.append((center[i][0] + nx * w, center[i][1] + ny * w))
        right.append((center[i][0] - nx * w, center[i][1] - ny * w))
    return left + list(reversed(right)) + [left[0]]


def sym_sax():
    body = [(-0.04, 0.8), (-0.07, 0.6), (-0.1, 0.4), (-0.09, 0.22), (-0.02, 0.1), (0.1, 0.08), (0.19, 0.17),
            (0.25, 0.33), (0.3, 0.5)]
    outline = _offset_outline(body, 0.09, 0.2)
    bell = [(0.2, 0.55), (0.3, 0.62), (0.45, 0.6), (0.38, 0.47)]
    neck = [(-0.04, 0.8), (-0.05, 0.9), (-0.14, 0.97), (-0.3, 0.95), (-0.38, 0.9)]
    keys = [_circle(-0.07 + 0.012 * k, 0.66 - k * 0.13, 0.03, 0, 2 * math.pi, 8) for k in range(4)]
    return [outline, bell, neck] + keys


def sym_bass_clef():
    curl = [(-0.3, 0.55)] + _circle(-0.05, 0.62, 0.25, math.pi, -0.6, 14)
    tail = [curl[-1], (0.12, 0.35), (-0.25, 0.08)]
    dots = [_circle(0.32, 0.72, 0.04, 0, 2 * math.pi, 8), _circle(0.32, 0.5, 0.04, 0, 2 * math.pi, 8)]
    return [curl, tail] + dots


SYMBOLS = {"sax": sym_sax, "bass_clef": sym_bass_clef, "star": sym_star, "arrow_down": sym_arrow_down, "arrow_right": sym_arrow_right, "chevrons": sym_chevrons,
           "cup": sym_cup, "trumpet": sym_trumpet, "cocktail": sym_cocktail, "note": sym_note, "moon": sym_moon,
           "diamond": sym_diamond}


def neon_symbol(mb, fr, name, ca, z0, size, d, mat, r=0.035, flip_x=False):
    """Bend a symbol into neon tubes on a wall/sign plane: (a,z) = (ca + x*size, z0 + y*size)."""
    for line in SYMBOLS[name]():
        pts = [fr.p(ca + (-x if flip_x else x) * size, d, z0 + y * size) for x, y in line]
        mb.tube(pts, r, mat, seg=6)
        # tube housings (little standoffs) every so often
    return


# ----------------------------------------------------------------------------- deco outline
def deco_outline(w, h, kind="stepped"):
    """Sign panel outline in (a, z), a from 0..w (0 at the wall), z from 0..h."""
    if kind == "stepped":
        s = w * 0.18
        return [(0, h * 0.08), (w * 0.5, 0), (w, h * 0.08), (w, h - 2 * s), (w - s, h - 2 * s), (w - s, h - s),
                (w - 2 * s, h - s), (w - 2 * s, h), (2 * s, h), (2 * s, h - s), (s, h - s), (s, h - 2 * s), (0, h - 2 * s)]
    if kind == "shield":
        pts = [(0, h)] + [(w * 0.5 - w * 0.5 * math.cos(t * math.pi), h * 0.25 - h * 0.25 * math.sin(t * math.pi))
                          for t in [k / 10 for k in range(11)]] + [(w, h)]
        return [(0, h), (0, h * 0.25)] + pts[2:-1] + [(w, h * 0.25), (w, h)]
    if kind == "round":
        return [(w / 2 + w / 2 * math.cos(2 * math.pi * k / 24), h / 2 + h / 2 * math.sin(2 * math.pi * k / 24)) for k in range(24)]
    return [(0, 0), (w, 0), (w, h), (0, h)]


def _panel(mb, sf, outline, t, mat, z0):
    """Extrude an (a,z) outline symmetrically +/- t/2 along the sign frame's d axis."""
    n = len(outline)
    f0 = [sf.p(a, -t / 2, z0 + z) for a, z in outline]
    f1 = [sf.p(a, t / 2, z0 + z) for a, z in outline]
    mb.face(f1, mat)
    mb.face(list(reversed(f0)), mat)
    for i in range(n):
        j = (i + 1) % n
        mb.face([f0[i], f0[j], f1[j], f1[i]], mat)


def blade_sign(mb, fr, a, z0, h, w, symbols, neon="neon_amber", accent="neon_drift", kind="stepped",
               bulbs=True, standoff=0.45):
    """Vertical blade sign hung off a facade on brackets, perpendicular to the wall.

    fr: wall frame; a: position along the wall; the sign projects out along fr.d.
    symbols: list of symbol names stacked bottom-to-top. Returns glow anchor points (world) for lights.
    """
    sf = Frame(fr.p(a, standoff, 0), fr.d, fr.a)  # sign plane: a' = out from wall, d' = along wall
    outline = deco_outline(w, h, kind)
    _panel(mb, sf, outline, 0.32, "sheet", z0)
    # brackets: top and bottom arms + diagonal strut back to the wall
    for zz in (z0 + h * 0.85, z0 + h * 0.15):
        mb.tube([fr.p(a, 0.0, zz), fr.p(a, standoff + 0.2, zz)], 0.05, "iron", seg=6)
    mb.tube([fr.p(a, 0.0, z0 + h * 0.5), fr.p(a, standoff + 0.25, z0 + h * 0.85)], 0.04, "iron", seg=6)
    for zz in (z0 + h * 0.15, z0 + h * 0.5, z0 + h * 0.85):
        fr.box(mb, a - 0.18, a + 0.18, 0.0, 0.06, zz - 0.18, zz + 0.18, "iron")
    # neon border (inset) on both faces, and the stacked symbols
    inner = _inset_outline(outline, 0.16)
    glows = []
    for side in (-1, 1):
        d = side * 0.2
        pts = [sf.p(pa, d, z0 + pz) for pa, pz in inner] + [sf.p(inner[0][0], d, z0 + inner[0][1])]
        mb.tube(pts, 0.03, neon, seg=6)
        n = len(symbols)
        slot = (h - 0.6) / max(1, n)
        for k, s in enumerate(symbols):
            size = min(w * 0.62, slot * 0.8)
            neon_symbol(mb, sf, s, w / 2, z0 + 0.3 + k * slot + (slot - size) / 2, size, d * 1.05,
                        accent if k % 2 == 0 else neon, flip_x=(side < 0))
    if bulbs:
        # marquee bulbs along the outer edge, both faces
        per = _perimeter_points(outline, 0.32)
        for pa, pz in per:
            for side in (-1, 1):
                c = sf.p(pa, side * 0.17, z0 + pz)
                mb.cylinder(c[0], c[1], 0.045, c[2] - 0.045, c[2] + 0.045, "bulb", seg=6)
    for k in range(len(symbols)):
        glows.append(sf.p(w / 2, 0.0, z0 + 0.3 + (k + 0.5) * (h - 0.6) / max(1, len(symbols))))
    return glows


def _inset_outline(poly, d):
    # crude: scale about centroid
    cx = sum(p[0] for p in poly) / len(poly)
    cz = sum(p[1] for p in poly) / len(poly)
    out = []
    for a, z in poly:
        va, vz = a - cx, z - cz
        L = math.hypot(va, vz) or 1
        out.append((a - va / L * d, z - vz / L * d))
    return out


def _perimeter_points(poly, spacing):
    pts = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        k = max(1, int(L / spacing))
        for s in range(k):
            t = s / k
            pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return pts


def marquee(mb, fr, a0, a1, z, depth=2.4, h=1.1, lod=0):
    """Theatre-style marquee canopy: deco stepped fascia, rows of bulbs on the soffit and edges, neon chevrons."""
    w = a1 - a0
    fr.box(mb, a0, a1, 0.0, depth, z, z + 0.25, "sheet", skip_back=False)          # soffit slab
    fr.box(mb, a0, a1, depth - 0.12, depth, z, z + h, "sheet", skip_back=False)    # front fascia
    for a in (a0, a1 - 0.12):
        fr.box(mb, a, a + 0.12, 0.0, depth, z, z + h, "sheet", skip_back=False)    # side fascia
    # stepped crest
    for s, frac in enumerate((0.6, 0.35, 0.15)):
        cw = w * frac
        fr.box(mb, a0 + (w - cw) / 2, a0 + (w + cw) / 2, depth - 0.12, depth, z + h + s * 0.35, z + h + (s + 1) * 0.35,
               "sheet", skip_back=False)
    # glowing fascia panel (lit milk glass) and neon chevrons on it
    fr.quad(mb, a0 + 0.3, a1 - 0.3, depth + 0.01, z + 0.25, z + h - 0.15, "canopy_glow")
    n = max(3, int(w / 1.3))
    for k in range(n):
        ca = a0 + (k + 0.5) * w / n
        pts = [fr.p(ca - 0.35, depth + 0.06, z + h - 0.3), fr.p(ca, depth + 0.06, z + 0.45),
               fr.p(ca + 0.35, depth + 0.06, z + h - 0.3)]
        mb.tube(pts, 0.03, "neon_redline" if k % 2 else "neon_still", seg=5)
    # bulb rows on soffit and along the top edges
    rows = int(depth / 0.4)
    for r in range(rows):
        d = 0.3 + r * (depth - 0.5) / max(1, rows - 1)
        m = int(w / 0.4)
        for k in range(m):
            p = fr.p(a0 + 0.2 + k * (w - 0.4) / max(1, m - 1), d, z - 0.02)
            mb.cylinder(p[0], p[1], 0.05, p[2] - 0.08, p[2], "bulb", seg=6)
    m = int(w / 0.3)
    for zz in (z + h + 0.02, z + 0.05):
        for k in range(m):
            p = fr.p(a0 + 0.15 + k * (w - 0.3) / max(1, m - 1), depth + 0.05, zz)
            mb.cylinder(p[0], p[1], 0.045, p[2], p[2] + 0.09, "bulb", seg=6)
    # tie rods to the wall
    for a in (a0 + 0.3, a1 - 0.3):
        mb.tube([fr.p(a, 0.0, z + h + 1.8), fr.p(a, depth - 0.1, z + h)], 0.03, "iron", seg=4)
    return [fr.p((a0 + a1) / 2, depth + 0.8, z - 0.4)]


def rooftop_neon(mb, x, y, z, yaw, size, symbol, mat, frame_h=None, second=None, second_mat=None):
    """Big wordless neon symbol on a steel lattice frame standing on a roof (catwalk + legs)."""
    fr = Frame((x, y, 0.0), (math.cos(yaw), math.sin(yaw), 0), (-math.sin(yaw), math.cos(yaw), 0))
    fh = frame_h or size * 0.25
    zs = z + fh
    w = size * 1.1
    # lattice frame: rectangle of chords with diagonals, braced back legs
    a0, a1 = -w / 2, w / 2
    for zz in (zs, zs + size):
        mb.tube([fr.p(a0, -0.3, zz), fr.p(a1, -0.3, zz)], 0.06, "iron", seg=4)
    nb = int(w / 1.5)
    for k in range(nb + 1):
        a = a0 + w * k / nb
        mb.tube([fr.p(a, -0.3, z), fr.p(a, -0.3, zs + size)], 0.06, "iron", seg=4)
        mb.tube([fr.p(a, -0.3, zs + size * 0.8), fr.p(a, -0.3 - size * 0.45, z)], 0.05, "iron", seg=4)
        if k < nb:
            a2 = a0 + w * (k + 1) / nb
            mb.tube([fr.p(a, -0.3, zs), fr.p(a2, -0.3, zs + size)], 0.03, "iron", seg=3)
    # catwalk
    fr.box(mb, a0, a1, -0.2, 0.6, zs - 0.06, zs, "iron", skip_back=False)
    mb.tube([fr.p(a0, 0.6, zs + 1.0), fr.p(a1, 0.6, zs + 1.0)], 0.025, "iron", seg=4)
    # the symbol (double tube for heft)
    neon_symbol(mb, fr, symbol, 0.0, zs + size * 0.05, size * 0.9, 0.0, mat, r=0.07)
    neon_symbol(mb, fr, symbol, 0.0, zs + size * 0.05, size * 0.9, -0.15, "sheet", r=0.11)
    if second:
        neon_symbol(mb, fr, second, w * 0.32, zs + size * 0.55, size * 0.38, 0.05, second_mat or mat, r=0.05)
    return fr.p(0.0, 1.5, zs + size * 0.5)
