"""Deco ornament: chevron friezes, sunbursts, fluted pilasters, stepped pinnacles, zigzag spandrels.

All functions take a wall Frame (a along, d out, z up) and write into a MeshBuilder.
"""
import math


def chevron_strip(mb, fr, a0, a1, d, z0, h, mat="bronze", n=None, depth=0.06):
    """Row of raised V chevrons (relief) between a0..a1 at height z0..z0+h."""
    w = a1 - a0
    n = n or max(2, int(w / (h * 1.1)))
    step = w / n
    t = h * 0.22
    for i in range(n):
        ca = a0 + step * (i + 0.5)
        hw = step * 0.48
        # each chevron = two slanted bars, as thin prisms built from quads
        for side in (-1, 1):
            pa = ca + side * hw
            # bar from (pa, z0+h) down to (ca, z0)
            pts_front = [(pa, z0 + h), (pa - side * t, z0 + h), (ca, z0 + t * 0.9), (ca, z0)]
            if side < 0:
                pts_front = list(reversed(pts_front))
            _relief(mb, fr, pts_front, d, depth, mat)


def _relief(mb, fr, poly_az, d, depth, mat):
    """Extrude a polygon given in (a, z) on the wall plane outwards by depth (front face + sides)."""
    front = [fr.p(a, d + depth, z) for a, z in poly_az]
    back = [fr.p(a, d, z) for a, z in poly_az]
    flip = fr.a.cross(fr.d).z < 0
    # front face (normal along +d): order CCW when seen from +d
    f = front if not flip else list(reversed(front))
    # determine winding via signed area in a-z
    area = 0.0
    n = len(poly_az)
    for i in range(n):
        a1, z1 = poly_az[i]
        a2, z2 = poly_az[(i + 1) % n]
        area += a1 * z2 - a2 * z1
    if area < 0:
        f = list(reversed(f))
    mb.face(f, mat)
    for i in range(n):
        j = (i + 1) % n
        q = [back[i], back[j], front[j], front[i]]
        if (area < 0) != flip:
            q = list(reversed(q))
        mb.face(q, mat)


def sunburst(mb, fr, ca, z0, radius, d, mat="bronze", rays=13, depth=0.08, inner=0.25, arc=math.pi):
    """Half-sunburst fan of tapered rays centred at (ca, z0), opening upward."""
    for i in range(rays):
        t0 = (i + 0.18) / rays * arc
        t1 = (i + 0.82) / rays * arc
        tm = (t0 + t1) / 2
        r_out = radius * (1.0 if i % 2 == 0 else 0.78)
        pts = [(ca + inner * radius * math.cos(t0), z0 + inner * radius * math.sin(t0)),
               (ca + inner * radius * math.cos(t1), z0 + inner * radius * math.sin(t1)),
               (ca + r_out * math.cos(tm), z0 + r_out * math.sin(tm))]
        # rotate so it opens upward: angles measured from +a axis, arc 0..pi above
        _relief(mb, fr, pts, d, depth, mat)
    # hub
    hub = [(ca + inner * radius * 0.9 * math.cos(math.pi * k / 10), z0 + inner * radius * 0.9 * math.sin(math.pi * k / 10))
           for k in range(11)]
    _relief(mb, fr, hub, d, depth * 1.3, mat)


def fluted_pier(mb, fr, a0, a1, d0, d1, z0, z1, mat, flutes=3):
    """Pier with vertical flutes: back block plus raised fillets separated by grooves."""
    groove = 0.06
    fr.box(mb, a0, a1, d0, d1 - 0.07, z0, z1, mat)
    w = a1 - a0
    k = flutes * 2 + 1
    for i in range(0, k, 2):
        fa0 = a0 + w * i / k
        fa1 = a0 + w * (i + 1) / k
        fr.box(mb, fa0, fa1, d1 - 0.07, d1, z0, z1, mat)


def stepped_pinnacle(mb, fr, a0, a1, d0, d1, z0, steps=3, step_h=0.7, mat="stone"):
    """Pier top that steps in, rising above the parapet: the deco skyline 'teeth'."""
    w = a1 - a0
    for s in range(steps):
        ins = w * 0.16 * s
        dins = (d1 - d0) * 0.18 * s
        fr.box(mb, a0 + ins, a1 - ins, d0, d1 - dins, z0 + s * step_h, z0 + (s + 1) * step_h, mat)


def zigzag_band(mb, fr, a0, a1, d, z0, h, mat="stone", teeth=None, depth=0.05):
    """Sawtooth/zigzag relief band (a stringcourse)."""
    w = a1 - a0
    teeth = teeth or max(3, int(w / (h * 1.4)))
    step = w / teeth
    for i in range(teeth):
        pa = a0 + i * step
        _relief(mb, fr, [(pa, z0), (pa + step, z0), (pa + step * 0.5, z0 + h)], d, depth, mat)


def diamond_panel(mb, fr, ca, cz, r, d, mat="bronze", depth=0.05):
    _relief(mb, fr, [(ca, cz - r), (ca + r * 0.7, cz), (ca, cz + r), (ca - r * 0.7, cz)], d, depth, mat)
