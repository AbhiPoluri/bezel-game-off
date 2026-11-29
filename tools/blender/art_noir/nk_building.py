"""Building kit: facade bays, cornices, parapets, setback towers, brick walk-ups, streamline blocks, crowns.

Public entry points (footprint = (x0, y0, x1, y1) in metres, z = 0 at the building's base):
    deco_tower(mb, footprint, height, rng, ...)   wedding-cake tower with stepped crown
    brick_block(mb, footprint, height, rng, ...)  4-12 storey brick walk-up / loft
    streamline_block(mb, footprint, height, rng, ...)  rounded-corner moderne block with ribbon windows
These match what tools/procgen/city_build.py emits per building (footprint + height).
Each returns a dict of 'anchors' (roof rects, crown top, sign spots) so props/signs can be placed.
"""
import math
import random
from nk_core import Frame

_OCC_N = 0
import nk_ornament as orn

FLOOR_H = 3.5

TOWER_PALETTES = [
    {"pier": "stone", "span": "bronze", "base": "stone", "par": "stone"},
    {"pier": "brick", "span": "bronze", "base": "stone", "par": "brick"},
    {"pier": "brick_dark", "span": "stone", "base": "stone", "par": "brick_dark"},
    {"pier": "stone_cream", "span": "bronze", "base": "stone_cream", "par": "stone_cream"},
    {"pier": "terra_teal", "span": "bronze", "base": "stone_cream", "par": "terra_teal"},
    {"pier": "brick_bright", "span": "stone_cream", "base": "stone_cream", "par": "brick_bright"},
    {"pier": "sandstone", "span": "bronze", "base": "sandstone", "par": "sandstone"},
]
FRAME_MATS = ["iron", "iron", "frame_green", "frame_cream", "frame_red", "frame_white"]
WALLS = ["brick", "brick", "brick_dark", "brick_bright", "sandstone", "terra_teal", "stone_cream"]


def sides(rect):
    """Four wall frames, CCW, each with origin at the wall start, a along the wall, d outward."""
    x0, y0, x1, y1 = rect
    return [
        (Frame((x0, y0, 0), (1, 0, 0), (0, -1, 0)), x1 - x0),
        (Frame((x1, y0, 0), (0, 1, 0), (1, 0, 0)), y1 - y0),
        (Frame((x1, y1, 0), (-1, 0, 0), (0, 1, 0)), x1 - x0),
        (Frame((x0, y1, 0), (0, -1, 0), (-1, 0, 0)), y1 - y0),
    ]


class Occupancy:
    """Decides lit/dark windows in clusters: per-floor and per-column moods, not a uniform grid."""

    def __init__(self, rng, base=0.3):
        self.rng = rng
        self.base = base
        self.floor = {}
        self.col = {}
        # per-building character from a private stream (keeps the layout's shared rng untouched)
        global _OCC_N
        _OCC_N += 1
        self.r2 = random.Random(_OCC_N * 7919 + 17)
        self.frame = self.r2.choice(FRAME_MATS)
        self.decay = self.r2.random() ** 1.5

    def state(self):
        """Occasional boarded or broken windows, more of them on run-down buildings."""
        r = self.r2.random()
        if r < 0.035 * self.decay:
            return "boarded"
        if r < 0.06 * self.decay:
            return "broken"
        return None

    def attr(self, key_floor, key_col):
        r = self.rng
        if key_floor not in self.floor:
            self.floor[key_floor] = r.choice([0.05, 0.25, 0.5, 0.9, 1.0, 1.7])
        if key_col not in self.col:
            self.col[key_col] = r.choice([0.2, 0.6, 1.0, 1.0, 1.6])
        p = min(0.92, self.base * self.floor[key_floor] * self.col[key_col])
        if r.random() < p:
            lit = r.uniform(0.55, 1.35)
            temp = r.random() ** 1.6
            if r.random() < 0.025:
                temp = 0.97                       # rare cool fluorescent
            blind = 0.0 if r.random() < 0.35 else r.uniform(0.15, 0.95)
            sil = r.uniform(0.02, 1.0) if r.random() < 0.16 else 0.0
            return (lit, temp, blind, sil)
        if r.random() < 0.18:
            return (r.uniform(0.03, 0.09), r.random(), r.uniform(0, 0.9), 0.0)   # dim back-room glow
        return (0.0, 0.0, 0.0, 0.0)


def window(mb, fr, a0, a1, z0, z1, occ, kf, kc, lod, frame_mat="iron", sill_mat="stone", sill_d=0.32,
           panes=2, transom=True):
    """One window opening at the glass plane d=0: glass + mullions/transom + projecting sill.
    A few openings are boarded up or broken (more on run-down buildings)."""
    if frame_mat == "iron":
        frame_mat = occ.frame
    st = occ.state() if lod < 2 else None
    at = occ.attr(kf, kc)          # always drawn, so the lit/dark pattern matches the previous pass
    if st == "boarded":
        fr.quad(mb, a0, a1, -0.02, z0, z1, "void")
        n = max(3, int((z1 - z0) / 0.35))
        for k in range(n):
            zz = z0 + (k + 0.15) * (z1 - z0) / n
            j = occ.r2.uniform(-0.1, 0.1)
            fr.box(mb, a0 - 0.06 + j, a1 + 0.06 + j, 0.0, 0.045, zz, zz + (z1 - z0) / n * 0.8, "boards")
        fr.box(mb, (a0 + a1) / 2 - 0.06, (a0 + a1) / 2 + 0.06, 0.045, 0.08, z0, z1, "boards")
    elif st == "broken":
        fr.quad(mb, a0, a1, -0.02, z0, z1, "void")
        w = a1 - a0
        h = z1 - z0
        for pts in (((a0, z1), (a0 + w * 0.45, z1), (a0, z1 - h * 0.55)),
                    ((a1, z0), (a1, z0 + h * 0.35), (a1 - w * 0.6, z0))):
            q = [fr.p(pa, 0.0, pz) for pa, pz in pts]
            if fr.a.cross(fr.d).z < 0:
                q = list(reversed(q))
            mb.face(q, "glass", uv=[(0, 0), (1, 0), (0, 1)], attr=(0.0, 0.0, 0.0, 0.0))
    else:
        fr.quad(mb, a0, a1, 0.0, z0, z1, "glass", uv=[(0, 0), (1, 0), (1, 1), (0, 1)], attr=at)
    if lod >= 2:
        return
    w = a1 - a0
    mw = 0.055
    for i in range(1, panes):
        ca = a0 + w * i / panes
        fr.box(mb, ca - mw / 2, ca + mw / 2, 0.0, 0.05, z0, z1, frame_mat)
    if transom:
        tz = z0 + (z1 - z0) * 0.72
        fr.box(mb, a0, a1, 0.0, 0.05, tz - mw / 2, tz + mw / 2, frame_mat)
    # perimeter frame
    fr.box(mb, a0, a1, 0.0, 0.04, z1 - 0.05, z1, frame_mat)
    fr.box(mb, a0, a0 + 0.05, 0.0, 0.04, z0, z1, frame_mat)
    fr.box(mb, a1 - 0.05, a1, 0.0, 0.04, z0, z1, frame_mat)
    if lod == 0 and sill_mat:
        fr.box(mb, a0 - 0.08, a1 + 0.08, 0.0, sill_d, z0 - 0.09, z0, sill_mat)


def arched_window(mb, fr, a0, a1, z0, z1, occ, kf, kc, lod, wall="brick", trim="stone_cream", wall_out=0.3,
                  seg=10):
    """Round-arched opening: glass with a semicircular head, wall fill in the corners, arch soffit (reveal),
    stone voussoir ring and keystone. Fills the rect a0..a1 x z0..z1 completely."""
    w = a1 - a0
    rad = w / 2
    zs = z1 - rad
    ca = (a0 + a1) / 2
    arc = [(ca - rad * math.cos(math.pi * k / seg), zs + rad * math.sin(math.pi * k / seg)) for k in range(seg + 1)]
    at = occ.attr(kf, kc)
    poly = [(a0, z0), (a1, z0)] + list(reversed(arc))
    pts = [fr.p(a, 0.0, z) for a, z in poly]
    uv = [((a - a0) / w, (z - z0) / (z1 - z0)) for a, z in poly]
    if fr.a.cross(fr.d).z < 0:
        pts, uv = list(reversed(pts)), list(reversed(uv))
    mb.face(pts, "glass", uv=uv, attr=at)
    flip = fr.a.cross(fr.d).z < 0
    # corner fills (front face at wall_out) + soffit
    half = seg // 2
    for side in (0, 1):
        if side == 0:
            region = [(a0, zs)] + arc[1:half + 1] + [(a0, z1)]
            region = arc[:half + 1] + [(a0, z1)]
        else:
            region = arc[half:] + [(a1, z1)]
        f = [fr.p(a, wall_out, z) for a, z in region]
        area = sum(region[i][0] * region[(i + 1) % len(region)][1] - region[(i + 1) % len(region)][0] * region[i][1]
                   for i in range(len(region)))
        if (area < 0) != flip:
            f = list(reversed(f))
        mb.face(f, wall)
    for k in range(seg):
        (pa, pz), (qa, qz) = arc[k], arc[k + 1]
        q = [fr.p(pa, 0.0, pz), fr.p(qa, 0.0, qz), fr.p(qa, wall_out, qz), fr.p(pa, wall_out, pz)]
        mb.face(q if flip else list(reversed(q)), trim)
    # jambs
    fr.box(mb, a0 - 0.001, a0 + 0.001, 0.0, wall_out, z0, zs, wall)
    fr.box(mb, a1 - 0.001, a1 + 0.001, 0.0, wall_out, z0, zs, wall)
    if lod == 0:
        # voussoirs + keystone
        for k in range(seg):
            t0, t1 = math.pi * k / seg, math.pi * (k + 0.86) / seg
            r0, r1 = rad, rad + 0.32
            quad = [(ca - r0 * math.cos(t0), zs + r0 * math.sin(t0)), (ca - r1 * math.cos(t0), zs + r1 * math.sin(t0)),
                    (ca - r1 * math.cos(t1), zs + r1 * math.sin(t1)), (ca - r0 * math.cos(t1), zs + r0 * math.sin(t1))]
            orn._relief(mb, fr, quad, wall_out, 0.05, trim)
        fr.box(mb, ca - 0.16, ca + 0.16, wall_out, wall_out + 0.1, z1 - 0.12, z1 + 0.38, trim)
        # glazing bars following the head
        mb.tube([fr.p(ca, 0.03, z0), fr.p(ca, 0.03, z1)], 0.03, "iron", seg=4)
        mb.tube([fr.p(a, 0.03, z) for a, z in arc], 0.03, "iron", seg=4)
        fr.box(mb, a0 - 0.08, a1 + 0.08, 0.0, wall_out + 0.07, z0 - 0.1, z0, trim)


def bay_layout(width, bay=3.0, pier=0.55, corner=0.9):
    """Pier centre positions and widths along a wall, corner piers wider."""
    n = max(1, int(round((width - corner) / bay)))
    step = (width - corner) / n
    piers = []
    for i in range(n + 1):
        c = corner / 2 + i * step
        pw = corner if i in (0, n) else pier
        piers.append((c, pw))
    return piers


def deco_facade(mb, fr, width, z0, z1, rng, occ, lod, *, pier_mat="stone", spandrel_mat="bronze",
                major_every=3, pier_out=0.42, spandrel_out=0.14, top_ornament=True, flutes=True, tag=0):
    """Vertical-pier deco facade: piers full height, recessed dark spandrels, recessed glass."""
    piers = bay_layout(width, bay=rng.choice([2.6, 2.9, 3.2]), pier=0.5)
    floors = max(1, int((z1 - z0) / FLOOR_H))
    fh = (z1 - z0) / floors
    for i, (c, pw) in enumerate(piers):
        major = (i % major_every == 0) or i == len(piers) - 1
        out = pier_out + (0.12 if major else 0.0)
        pw2 = pw * (1.25 if major and pw < 0.8 else 1.0)
        a0, a1 = c - pw2 / 2, c + pw2 / 2
        if flutes and major and lod == 0 and pw2 < 0.8:
            orn.fluted_pier(mb, fr, a0, a1, 0.0, out, z0, z1, pier_mat, flutes=2)
        else:
            fr.box(mb, a0, a1, 0.0, out, z0, z1, pier_mat)
    for j in range(len(piers) - 1):
        c0, w0 = piers[j]
        c1, w1 = piers[j + 1]
        a0 = c0 + w0 / 2
        a1 = c1 - w1 / 2
        for f in range(floors):
            fz = z0 + f * fh
            win0, win1 = fz + 0.95, fz + fh - 0.35
            # spandrel panel below the window (from previous window head to this sill)
            fr.box(mb, a0, a1, 0.0, spandrel_out, fz - 0.35 if f else fz, win0, spandrel_mat)
            if lod == 0 and top_ornament and (f == floors - 1 or (f % 6 == 3)):
                orn.chevron_strip(mb, fr, a0 + 0.12, a1 - 0.12, spandrel_out, fz + 0.18, 0.55,
                                  mat="bronze" if spandrel_mat != "bronze" else "stone", depth=0.05)
            elif lod == 0 and (f % 3 == 1):
                orn.diamond_panel(mb, fr, (a0 + a1) / 2, fz + 0.48, 0.28, spandrel_out, mat="stone"
                                  if spandrel_mat == "bronze" else "bronze", depth=0.04)
            window(mb, fr, a0, a1, win0, win1, occ, (tag, f), (tag, j), lod, sill_mat=None,
                   panes=2 if a1 - a0 > 1.4 else 1)
        # head of top window to the cornice
        fr.box(mb, a0, a1, 0.0, spandrel_out, z0 + floors * fh - 0.35, z1, spandrel_mat)


def punched_facade(mb, fr, width, z0, z1, rng, occ, lod, *, wall_mat="brick", trim_mat="stone", tag=0,
                   bay=None, arched_top=False, wall_out=0.3):
    """Brick wall with punched openings: deep reveals, stone sills and lintels, quoins at corners."""
    bay = bay or rng.choice([2.4, 2.7, 3.0])
    n = max(1, int(width / bay))
    step = width / n
    floors = max(1, int((z1 - z0) / FLOOR_H))
    fh = (z1 - z0) / floors
    ww = min(1.5, step * 0.52)
    # wall pieces: full-height piers between columns, spandrels between windows
    edges = [0.0]
    for i in range(n):
        c = (i + 0.5) * step
        edges += [c - ww / 2, c + ww / 2]
    edges.append(width)
    for k in range(0, len(edges), 2):
        fr.box(mb, edges[k], edges[k + 1], 0.0, wall_out, z0, z1, wall_mat)
    for i in range(n):
        c = (i + 0.5) * step
        a0, a1 = c - ww / 2, c + ww / 2
        for f in range(floors):
            fz = z0 + f * fh
            s0, s1 = fz + 0.9, fz + fh - 0.45
            fr.box(mb, a0, a1, 0.0, wall_out, fz, s0, wall_mat)
            arch_here = arched_top and f == floors - 1 and lod < 2
            fr.box(mb, a0, a1, 0.0, wall_out, s1 + (0.2 if arch_here else 0.0), fz + fh, wall_mat)
            if arched_top and f == floors - 1 and lod < 2:
                arched_window(mb, fr, a0, a1, s0, s1 + 0.2, occ, (tag, f), (tag, i), lod, wall=wall_mat,
                              trim=trim_mat, wall_out=wall_out)
                continue
            window(mb, fr, a0, a1, s0, s1, occ, (tag, f), (tag, i), lod, sill_mat=trim_mat if lod == 0 else None,
                   sill_d=wall_out + 0.07, panes=2, transom=False)
            if lod == 0:
                # stone lintel with keystone
                fr.box(mb, a0 - 0.12, a1 + 0.12, wall_out, wall_out + 0.05, s1, s1 + 0.24, trim_mat)
                fr.box(mb, c - 0.1, c + 0.1, wall_out, wall_out + 0.09, s1 - 0.04, s1 + 0.3, trim_mat)
    if lod == 0:
        # quoins on both corners
        for f in range(int((z1 - z0) / 0.6)):
            qz = z0 + f * 0.6
            qw = 0.55 if f % 2 == 0 else 0.35
            fr.box(mb, 0.0, qw, wall_out, wall_out + 0.04, qz + 0.04, qz + 0.56, trim_mat)
            fr.box(mb, width - qw, width, wall_out, wall_out + 0.04, qz + 0.04, qz + 0.56, trim_mat)


def storefront(mb, fr, width, z0, z1, rng, occ, lod, *, pier_mat="stone", tag=0, awning=True, entry=True,
               marquee_glow=False):
    """Ground floor: stone piers, big shop glass with bronze frames, transom band, awnings, deco entry."""
    n = max(1, int(width / 5.0))
    step = width / n
    pw = 0.7
    fr.box(mb, 0.0, width, 0.0, 0.5, z1 - 0.7, z1, pier_mat)               # sign band / fascia
    fr.box(mb, -0.1, width + 0.1, 0.0, 0.6, z1 - 0.12, z1 + 0.05, pier_mat)  # belt course
    fr.box(mb, 0.0, width, 0.0, 0.45, z0, z0 + 0.5, "stone")                # bulkhead
    for i in range(n + 1):
        c = i * step
        a0 = max(0.0, c - pw / 2)
        a1 = min(width, c + pw / 2)
        fr.box(mb, a0, a1, 0.0, 0.55, z0, z1 - 0.7, pier_mat)
    ent = n // 2 if entry else -1
    for i in range(n):
        a0 = i * step + pw / 2
        a1 = (i + 1) * step - pw / 2
        lit = occ.rng.random() < 0.55
        at = (occ.rng.uniform(0.6, 1.2), occ.rng.uniform(0.1, 0.8), 0.0, 0.0) if lit else (0.04, 0.3, 0.0, 0.0)
        if i == ent:
            # recessed deco entry: doors deep inside, sunburst transom above
            fr.box(mb, a0, a0 + 0.3, -1.2, 0.0, z0, z1 - 0.7, pier_mat, skip_back=False)
            fr.box(mb, a1 - 0.3, a1, -1.2, 0.0, z0, z1 - 0.7, pier_mat, skip_back=False)
            fr.quad(mb, a0 + 0.3, a1 - 0.3, -1.2, z0, z0 + 2.6, "glass", uv=[(0, 0), (1, 0), (1, 1), (0, 1)], attr=at)
            fr.box(mb, a0 + 0.3, a1 - 0.3, -1.2, 0.0, z0 + 2.6, z1 - 0.7, "bronze", skip_back=False)
            if lod == 0:
                orn.sunburst(mb, fr, (a0 + a1) / 2, z0 + 2.75, min(1.4, (a1 - a0) * 0.45), 0.0, mat="bronze", rays=11)
            continue
        fr.quad(mb, a0, a1, 0.12, z0 + 0.5, z1 - 1.25, "glass", uv=[(0, 0), (1, 0), (1, 1), (0, 1)], attr=at)
        if lod == 0:
            for k in (1, 2):
                ca = a0 + (a1 - a0) * k / 3
                fr.box(mb, ca - 0.04, ca + 0.04, 0.12, 0.2, z0 + 0.5, z1 - 1.25, "bronze")
            fr.box(mb, a0, a1, 0.12, 0.2, z1 - 1.3, z1 - 1.2, "bronze")
            # transom: small panes, lit warm
            fr.quad(mb, a0, a1, 0.12, z1 - 1.2, z1 - 0.7, "glass", uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
                    attr=(at[0] * 0.8, at[1], 0.0, 0.0))
        if awning and lod == 0 and occ.rng.random() < 0.6:
            _awning(mb, fr, a0 - 0.1, a1 + 0.1, z1 - 0.75, 1.3)


def _awning(mb, fr, a0, a1, z, depth):
    """Sloped fabric awning with side cheeks and a scalloped-looking valance."""
    hz = 0.9
    pts = [fr.p(a0, 0.5, z), fr.p(a1, 0.5, z), fr.p(a1, 0.5 + depth, z - hz), fr.p(a0, 0.5 + depth, z - hz)]
    flip = fr.a.cross(fr.d).z < 0
    mb.face(pts if flip else list(reversed(pts)), "awning")
    fr.box(mb, a0, a1, 0.5 + depth - 0.02, 0.5 + depth, z - hz - 0.3, z - hz, "awning")
    for a in (a0, a1):
        mb.face([fr.p(a, 0.5, z), fr.p(a, 0.5 + depth, z - hz), fr.p(a, 0.5 + depth, z - hz - 0.3), fr.p(a, 0.5, z - 0.3)],
                "awning")


def ghost_ad(mb, fr, w, z0, z1, rng):
    """Faded painted advert on a blank wall: layered colour blocks, a border, a wordless emblem."""
    aw = min(w * 0.78, rng.uniform(9.0, 15.0))
    ah = min(z1 - z0, aw * rng.uniform(0.45, 0.7))
    if ah < 3:
        return
    a0 = (w - aw) * rng.uniform(0.2, 0.8)
    top = z1 - rng.uniform(0.0, 1.5)
    zb = top - ah
    cols = rng.sample(["ghost_cream", "ghost_red", "ghost_ochre", "ghost_teal"], 3)
    d = 0.305
    fr.quad(mb, a0, a0 + aw, d, zb, top, cols[0])
    t = 0.35
    for (qa0, qa1, qz0, qz1) in ((a0 + 0.3, a0 + aw - 0.3, top - 0.3 - t, top - 0.3), (a0 + 0.3, a0 + aw - 0.3, zb + 0.3, zb + 0.3 + t),
                                 (a0 + 0.3, a0 + 0.3 + t, zb + 0.3, top - 0.3), (a0 + aw - 0.3 - t, a0 + aw - 0.3, zb + 0.3, top - 0.3)):
        fr.quad(mb, qa0, qa1, d + 0.004, qz0, qz1, cols[1])
    kind = rng.choice(["disc", "bands", "diamond", "disc_band"])
    cx, cz = a0 + aw * rng.uniform(0.3, 0.7), zb + ah * 0.52
    if kind in ("disc", "disc_band"):
        r = ah * 0.3
        pts = [fr.p(cx + r * math.cos(2 * math.pi * k / 28), d + 0.008, cz + r * math.sin(2 * math.pi * k / 28)) for k in range(28)]
        mb.face(pts if fr.a.cross(fr.d).z > 0 else list(reversed(pts)), cols[2])
    if kind in ("bands", "disc_band"):
        for k in range(3):
            bz = zb + 0.9 + k * ah * 0.12
            fr.quad(mb, a0 + 0.9, a0 + aw - 0.9, d + 0.006, bz, bz + ah * 0.06, cols[2 if kind == "bands" else 1])
    if kind == "diamond":
        r = ah * 0.32
        pts = [fr.p(cx, d + 0.008, cz - r), fr.p(cx + r * 0.8, d + 0.008, cz), fr.p(cx, d + 0.008, cz + r), fr.p(cx - r * 0.8, d + 0.008, cz)]
        mb.face(pts if fr.a.cross(fr.d).z > 0 else list(reversed(pts)), cols[2])


def drainpipe(mb, fr, a, z_top, rng, d=0.42):
    """Cast-iron downpipe: rainwater head at the parapet, brackets every couple of metres, shoe at the foot."""
    mat = rng.choice(["rust", "sheet", "iron"])
    fr.box(mb, a - 0.22, a + 0.22, 0.3, d + 0.2, z_top - 0.9, z_top - 0.4, mat)           # hopper head
    mb.tube([fr.p(a, d + 0.05, z_top - 0.9), fr.p(a, d, z_top - 1.4), fr.p(a, d, 0.5), fr.p(a, d + 0.25, 0.15)],
            0.065, mat, seg=8)
    z = 1.2
    while z < z_top - 1.5:
        fr.box(mb, a - 0.1, a + 0.1, 0.3, d, z, z + 0.08, mat)
        z += rng.uniform(1.8, 2.6)


def cornice(mb, rect, z, rng, mat="stone", depth=0.9, steps=3, dentils=True, lod=0):
    """Stepped cornice wrapping a rect at height z (stacked oversails), with a dentil course."""
    x0, y0, x1, y1 = rect
    h = 0.22
    for s in range(steps):
        o = depth * (s + 1) / steps
        zz = z + s * h
        for fr, w in sides(rect):        # a ring, not a slab: the roof stays visible inside
            fr.box(mb, -o, w + o, -0.6, o, zz, zz + h, mat, skip_back=False)
    if dentils and lod == 0:
        o = depth / steps * 0.6
        for fr, w in sides(rect):
            n = int(w / 0.45)
            for i in range(n):
                a = (i + 0.5) * w / n
                fr.box(mb, a - 0.1, a + 0.1, 0.0, o + 0.3, z - 0.22, z, mat)
    return z + steps * h


def parapet(mb, rect, z, height, rng, mat="brick", coping="stone", thick=0.35, stepped_center=False):
    """Parapet walls with a projecting coping; optional deco stepped centre on long sides."""
    x0, y0, x1, y1 = rect
    t = thick
    for fr, w in sides(rect):
        fr.box(mb, 0.0, w, -t, 0.0, z, z + height, mat, skip_back=False)
        fr.box(mb, -0.05, w + 0.05, -t - 0.06, 0.08, z + height, z + height + 0.14, coping, skip_back=False)
        if stepped_center and w > 10:
            for s, (frac, hh) in enumerate(((0.36, 0.9), (0.22, 1.8), (0.1, 2.7))):
                fr.box(mb, w * (0.5 - frac / 2), w * (0.5 + frac / 2), -t, 0.04, z + height, z + height + hh, mat,
                       skip_back=False)
                fr.box(mb, w * (0.5 - frac / 2) - 0.05, w * (0.5 + frac / 2) + 0.05, -t - 0.06, 0.1,
                       z + height + hh, z + height + hh + 0.12, coping, skip_back=False)


def roof_slab(mb, rect, z, mat="roof"):
    x0, y0, x1, y1 = rect
    mb.face([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], mat)


def inset(rect, d):
    if isinstance(d, (int, float)):
        d = (d, d, d, d)
    x0, y0, x1, y1 = rect
    return (x0 + d[3], y0 + d[0], x1 - d[1], y1 - d[2])


# ---------------------------------------------------------------------------------------------
# Building types
# ---------------------------------------------------------------------------------------------
def deco_tower(mb, rect, height, rng, lod=0, palette=None, crown=None, lit=0.3):
    """Wedding-cake setback tower: stone base, pier-and-spandrel shaft, setbacks, stepped crown."""
    pal = palette or rng.choice(TOWER_PALETTES)
    occ = Occupancy(rng, lit)
    anchors = {"roofs": [], "terraces": [], "signs": []}
    base_h = rng.choice([5.5, 6.5]) if lod < 2 else 6.0
    # tiers: (inset, top height)
    tiers = []
    r = rect
    w = min(r[2] - r[0], r[3] - r[1])
    t1 = height * rng.uniform(0.5, 0.62)
    tiers.append((r, t1))
    if height > 45:
        d1 = max(2.0, w * rng.uniform(0.1, 0.16))
        r2 = inset(r, d1)
        t2 = height * rng.uniform(0.76, 0.84)
        tiers.append((r2, t2))
        r3 = inset(r2, max(1.8, w * 0.09))
        tiers.append((r3, height))
    else:
        tiers.append((inset(r, max(1.5, w * 0.12)), height))
    z = 0.0
    for ti, (tr, top) in enumerate(tiers):
        zb = z
        for si, (fr, sw) in enumerate(sides(tr)):
            if ti == 0:
                storefront(mb, fr, sw, 0.0, base_h, rng, occ, lod, pier_mat=pal["base"], tag=si,
                           entry=(si == 0 or rng.random() < 0.3))
                deco_facade(mb, fr, sw, base_h, top - 1.4, rng, occ, lod, pier_mat=pal["pier"],
                            spandrel_mat=pal["span"], tag=si + 10 * ti)
            else:
                deco_facade(mb, fr, sw, zb, top - 1.4, rng, occ, lod, pier_mat=pal["pier"],
                            spandrel_mat=pal["span"], tag=si + 10 * ti)
            # band of ornament under the cornice
            fr.box(mb, 0.0, sw, 0.0, 0.5, top - 1.4, top, pal["par"])
            if lod == 0:
                orn.zigzag_band(mb, fr, 0.4, sw - 0.4, 0.5, top - 1.2, 0.7, mat="bronze" if pal["span"] != "bronze" else "stone")
        cz = cornice(mb, tr, top, rng, mat=pal.get("trim", "stone_cream" if pal["par"] in ("brick", "brick_dark", "brick_bright", "terra_teal") else "stone"),
                     depth=0.45 if ti else 0.75, steps=2 if ti else 3, lod=lod)
        roof_slab(mb, tr, top)
        parapet(mb, tr, cz, 1.1, rng, mat=pal["par"], stepped_center=(ti < len(tiers) - 1))
        if ti < len(tiers) - 1:
            anchors["terraces"].append((tr, top))
        z = top
        # pinnacles on major piers of upper tiers
        if ti >= 1:
            for fr, sw in sides(tr):
                for i, (c, pw) in enumerate(bay_layout(sw, 3.0, 0.5)):
                    if i % 3 == 0:
                        orn.stepped_pinnacle(mb, fr, c - 0.35, c + 0.35, -0.2, 0.55, cz + 1.1, steps=3, step_h=0.8,
                                             mat=pal["par"] if pal["par"] != "brick_dark" else "stone")
    anchors["roofs"].append((tiers[-1][0], height + 0.0))
    top_rect = tiers[-1][0]
    crown_kind = crown or rng.choice(["stepped", "sunburst", "copper", "mast"])
    anchors["crown_top"] = build_crown(mb, top_rect, height + 0.66, crown_kind, rng, lod, pal)
    anchors["crown_kind"] = crown_kind
    anchors["crown_rect"] = top_rect
    return anchors


def build_crown(mb, rect, z, kind, rng, lod, pal):
    """Crown on top of the last setback. Returns the crown's top point."""
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w = min(x1 - x0, y1 - y0)
    if kind == "copper":
        # verdigris stepped pyramid with dormer fins
        zz = z
        r = inset(rect, 0.8)
        for s in range(5):
            h = max(2.2, w * 0.13)
            mb.box((r[0], r[1], zz), (r[2], r[3], zz + h), "copper")
            mb.box((r[0] - 0.3, r[1] - 0.3, zz + h - 0.25), (r[2] + 0.3, r[3] + 0.3, zz + h), "stone")
            zz += h
            r = inset(r, (r[2] - r[0]) * 0.13)
        mb.cylinder(cx, cy, 0.35, zz, zz + 9.0, "copper", seg=8, r_top=0.05)
        return (cx, cy, zz + 9.0)
    if kind == "sunburst":
        # drum of stacked stepped stages with sunburst fans on each face
        zz = z
        r = inset(rect, 1.2)
        for s in range(3):
            h = max(4.5, w * 0.3) * (1 - 0.18 * s)
            mb.box((r[0], r[1], zz), (r[2], r[3], zz + h), pal["pier"] if pal["pier"] != "brick" else "stone")
            for fr, sw in sides(r):
                if sw > 3:
                    orn.sunburst(mb, fr, sw / 2, zz + 0.4, min(sw * 0.42, h * 0.95), 0.0, mat="bronze",
                                 rays=15 if lod == 0 else 9, depth=0.12, inner=0.18)
            mb.box((r[0] - 0.25, r[1] - 0.25, zz + h), (r[2] + 0.25, r[3] + 0.25, zz + h + 0.3), "stone")
            zz += h + 0.3
            r = inset(r, (r[2] - r[0]) * 0.17)
        sp = max(14.0, w * 0.9)
        mb.cylinder(cx, cy, 0.5 + w * 0.02, zz, zz + sp, "bronze", seg=8, r_top=0.04)
        return (cx, cy, zz + sp)
    if kind == "mast":
        zz = z
        r = inset(rect, 1.0)
        for s in range(3):
            h = max(3.2, w * 0.2)
            mb.box((r[0], r[1], zz), (r[2], r[3], zz + h), "stone")
            # vertical fins on all four faces
            for fr, sw in sides(r):
                n = max(2, int(sw / 1.6))
                for i in range(n):
                    a = (i + 0.5) * sw / n
                    fr.box(mb, a - 0.12, a + 0.12, 0.0, 0.5, zz, zz + h + 0.6, "stone")
            zz += h
            r = inset(r, (r[2] - r[0]) * 0.2)
        # lattice mooring mast
        mast_h = 22.0
        lattice_mast(mb, cx, cy, zz, mast_h, 1.4, lod)
        return (cx, cy, zz + mast_h)
    # stepped: setbacks with vertical fins rising between stages, glowing slot windows
    zz = z
    r = inset(rect, 1.0)
    for s in range(4):
        h = max(4.0, w * 0.24) * (1 - 0.14 * s)
        mb.box((r[0], r[1], zz), (r[2], r[3], zz + h), pal["par"] if pal["par"] != "brick" else "stone")
        for fr, sw in sides(r):
            n = max(2, int(sw / 2.2))
            for i in range(n):
                a = (i + 0.5) * sw / n
                fr.box(mb, a - 0.18, a + 0.18, 0.0, 0.35, zz, zz + h + 1.2, "stone")
                if i < n - 1:
                    a2 = (i + 1) * sw / n
                    fr.quad(mb, a2 - 0.25, a2 + 0.25, 0.01, zz + 0.5, zz + h - 0.4, "glass",
                            uv=[(0, 0), (1, 0), (1, 1), (0, 1)], attr=(1.3, 0.35, 0.0, 0.0))
        zz += h
        r = inset(r, (r[2] - r[0]) * 0.16)
    mb.cylinder(cx, cy, 0.3, zz, zz + 8, "bronze", seg=8, r_top=0.03)
    return (cx, cy, zz + 8)


def lattice_mast(mb, cx, cy, z0, h, base_w, lod):
    """Tapered triangular lattice mast (steel)."""
    legs = 3
    segs = int(h / 1.5)
    pts = []
    for k in range(segs + 1):
        t = k / segs
        r = base_w * (1 - 0.85 * t)
        pts.append([(cx + r * math.cos(2 * math.pi * i / legs + 0.3), cy + r * math.sin(2 * math.pi * i / legs + 0.3),
                     z0 + h * t) for i in range(legs)])
    for i in range(legs):
        mb.tube([pts[k][i] for k in range(segs + 1)], 0.07, "iron", seg=4)
    if lod < 2:
        for k in range(segs):
            for i in range(legs):
                j = (i + 1) % legs
                mb.tube([pts[k][i], pts[k + 1][j]], 0.03, "iron", seg=3)


def brick_block(mb, rect, height, rng, lod=0, lit=0.3, dark=False, water_tower=True, base=True, parapet_h=1.0,
                fire_escape_side=None, low_edge=False, wall=None, turret=None, arched=False, party=None,
                rng_wall=None):
    """low_edge: cornice drops below roof level and only a low coping lip remains (a runnable roof edge)."""
    """Brick walk-up / loft: storefront base, punched windows, stone trim, corbelled cornice, parapet."""
    occ = Occupancy(rng, lit)
    wall = wall or ("brick_dark" if dark else "brick")
    trim = "stone_cream" if wall not in ("stone_cream", "sandstone") else "stone"
    base_h = 5.0 if base else 0.0
    party = party or ()
    g = random.Random(int(rect[0] * 1009 + rect[1] * 31 + height * 7))   # grit stream, layout rng untouched
    for si, (fr, sw) in enumerate(sides(rect)):
        if si in party:
            # build the windowed version into a throwaway builder so the shared rng advances exactly as
            # before (layout and lit-window pattern stay identical), then lay the blank wall instead
            scratch = type(mb)()
            if base:
                storefront(scratch, fr, sw, 0.0, base_h, rng, occ, lod, pier_mat=rng.choice(["stone", wall]), tag=si,
                           entry=rng.random() < 0.5)
            punched_facade(scratch, fr, sw, base_h, height - 1.2, rng, occ, lod, wall_mat=wall, trim_mat=trim, tag=si,
                           arched_top=arched)
            del scratch
            # blank party wall: common brick, ghost advert, a drainpipe; it shows above lower neighbours
            pw = "brick_painted" if g.random() < 0.4 else ("brick_dark" if wall != "brick_dark" else "brick")
            fr.box(mb, 0.0, sw, 0.0, 0.3, 0.0, height - 1.2, pw)
            if lod < 2 and sw > 8 and height > 12 and g.random() < 0.8:
                ghost_ad(mb, fr, sw, max(base_h, height * 0.35), height - 1.6, g)
            if lod < 2:
                drainpipe(mb, fr, sw * g.uniform(0.1, 0.9), height + 0.6, g)
            fr.box(mb, 0.0, sw, 0.0, 0.3, height - 1.2, height, wall)
            continue
        if base:
            storefront(mb, fr, sw, 0.0, base_h, rng, occ, lod, pier_mat=rng.choice(["stone", wall]), tag=si,
                       entry=rng.random() < 0.5)
        if lod < 2 and g.random() < 0.6:
            drainpipe(mb, fr, g.choice([0.25, sw - 0.25]), height + 0.6, g)
        punched_facade(mb, fr, sw, base_h, height - 1.2, rng, occ, lod, wall_mat=wall, trim_mat=trim, tag=si,
                       arched_top=arched)
        fr.box(mb, 0.0, sw, 0.0, 0.3, height - 1.2, height, wall)
        if lod == 0:
            # corbel table: little brackets under the cornice
            n = int(sw / 0.9)
            for i in range(n):
                a = (i + 0.5) * sw / n
                fr.box(mb, a - 0.14, a + 0.14, 0.3, 0.62, height - 0.9, height, "stone")
    if low_edge:
        cornice(mb, rect, height - 0.75, rng, mat=trim, depth=0.7, steps=2, lod=lod)
        cz = height
    else:
        cz = cornice(mb, rect, height, rng, mat=trim, depth=0.7, steps=2, lod=lod)
    roof_slab(mb, rect, height)
    parapet(mb, rect, cz, parapet_h, rng, mat=wall)
    if fire_escape_side is not None and lod < 2:
        import nk_props as P
        fr, sw = sides(rect)[fire_escape_side]
        P.fire_escape(mb, fr, sw * 0.3, sw * 0.3 + 5.5, 8.5, height - 2.0)
    if turret is not None:
        # round corner turret: corner index 0..3 = (x0,y0),(x1,y0),(x1,y1),(x0,y1)
        x0, y0, x1, y1 = rect
        cx, cy = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)][turret]
        r = min(x1 - x0, y1 - y0) * 0.24
        rw = rng_wall or wall          # rng consumption follows the pre-variation wall (layout stays put)
        coin = rng.random() if rw in ("brick", "brick_dark", "brick_bright") else 1.0
        tw = "terra_teal" if wall in ("brick", "brick_dark", "brick_bright") and coin < 0.5 else (
            "stone_cream" if wall != "stone_cream" else "sandstone")
        corner_turret(mb, cx, cy, r, base_h, height + FLOOR_H * rng.choice([1, 2]), rng, occ, lod, wall=tw)
    return {"roofs": [(rect, height)], "terraces": [], "signs": [], "top": cz + parapet_h}


def corner_turret(mb, cx, cy, r, z0, z1, rng, occ, lod, wall="terra_teal", trim="stone_cream", dome="copper"):
    """Round corner tower: radial window bays, a cornice ring every floor band, a heavy crowning cornice,
    a lantern drum and a ribbed dome with finial (the rotunda corner of the 40s city block)."""
    n = max(8, int(2 * math.pi * r / 2.4))
    floors = max(1, int((z1 - z0) / FLOOR_H))
    fh = (z1 - z0) / floors
    mb.cylinder(cx, cy, r + 0.35, 0.0, z0, trim, seg=n * 2)                   # stone base drum
    for i in range(n):
        t0 = 2 * math.pi * i / n
        t1 = 2 * math.pi * (i + 1) / n
        p0 = (cx + r * math.cos(t0), cy + r * math.sin(t0), 0.0)
        p1 = (cx + r * math.cos(t1), cy + r * math.sin(t1), 0.0)
        tm = (t0 + t1) / 2
        fr = Frame(p0, (p1[0] - p0[0], p1[1] - p0[1], 0), (math.cos(tm), math.sin(tm), 0))
        w = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ww = w * 0.56
        a0, a1 = (w - ww) / 2, (w + ww) / 2
        fr.box(mb, 0.0, a0, 0.0, 0.3, z0, z1, wall)
        fr.box(mb, a1, w, 0.0, 0.3, z0, z1, wall)
        for f in range(floors):
            fz = z0 + f * fh
            s0, s1 = fz + 0.85, fz + fh - 0.4
            fr.box(mb, a0, a1, 0.0, 0.3, fz, s0, wall)
            top = f == floors - 1 and lod < 2
            if top:
                arched_window(mb, fr, a0, a1, s0, fz + fh - 0.1, occ, ("t", f), ("t", i), lod, wall=wall, trim=trim)
            else:
                fr.box(mb, a0, a1, 0.0, 0.3, s1, fz + fh, wall)
                window(mb, fr, a0, a1, s0, s1, occ, ("t", f), ("t", i), lod, sill_mat=trim if lod == 0 else None,
                       sill_d=0.4, panes=1)
    for f in range(1, floors):
        if f % 2 == 0 or lod == 0:
            z = z0 + f * fh
            mb.cylinder(cx, cy, r + 0.5, z - 0.08, z + 0.14, trim, seg=n * 2, cap_bot=True)
    # crowning cornice: three stacked oversailing rings
    for k, (dr, h) in enumerate(((0.45, 0.3), (0.75, 0.25), (1.05, 0.3))):
        z = z1 + k * 0.28
        mb.cylinder(cx, cy, r + dr, z, z + h, trim, seg=n * 2, cap_bot=True)
    z = z1 + 0.85
    # lantern drum with slot windows and colonnettes
    dr = r * 0.72
    mb.cylinder(cx, cy, dr, z, z + 2.6, wall, seg=n * 2)
    for i in range(n):
        t = 2 * math.pi * (i + 0.5) / n
        p = (cx + (dr + 0.02) * math.cos(t), cy + (dr + 0.02) * math.sin(t))
        fr = Frame((p[0], p[1], 0), (-math.sin(t), math.cos(t), 0), (math.cos(t), math.sin(t), 0))
        fr.quad(mb, -0.25, 0.25, 0.0, z + 0.5, z + 2.1, "glass", uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
                attr=(1.2, 0.4, 0.0, 0.0))
        t2 = 2 * math.pi * i / n
        mb.cylinder(cx + (dr + 0.12) * math.cos(t2), cy + (dr + 0.12) * math.sin(t2), 0.1, z, z + 2.6, trim, seg=6)
    mb.cylinder(cx, cy, dr + 0.35, z + 2.6, z + 2.9, trim, seg=n * 2, cap_bot=True)
    # ribbed dome
    z += 2.9
    bands = 9
    for k in range(bands):
        a0 = math.pi / 2 * k / bands
        a1 = math.pi / 2 * (k + 1) / bands
        mb.cylinder(cx, cy, dr * math.cos(a0), z + dr * 0.9 * math.sin(a0), z + dr * 0.9 * math.sin(a1), dome,
                    seg=n * 2, r_top=dr * math.cos(a1), cap_top=(k == bands - 1))
    if lod < 2:
        for i in range(n):
            t = 2 * math.pi * i / n
            mb.tube([(cx + dr * math.cos(a) * math.cos(t) * 1.01, cy + dr * math.cos(a) * math.sin(t) * 1.01,
                      z + dr * 0.9 * math.sin(a)) for a in [math.pi / 2 * k / 8 for k in range(9)]], 0.05, trim, seg=4)
    top = z + dr * 0.9
    mb.cylinder(cx, cy, 0.25, top, top + 1.0, "bronze", seg=8)
    mb.cylinder(cx, cy, 0.35, top + 1.0, top + 1.3, "bronze", seg=8)
    mb.cylinder(cx, cy, 0.06, top + 1.3, top + 3.5, "bronze", seg=6, r_top=0.01)
    return top + 3.5


def skybridge(mb, x0, x1, y0, y1, z0, h, rng, occ, lod, wall="stone_cream", trim="stone"):
    """Enclosed sky bridge across a street (spanning x0..x1): window bays on both long faces, stone
    piers, cornice and roof, with a segmental arch beneath (thick at the springing, thin at the crown)."""
    L = x1 - x0
    d = y1 - y0
    mb.box((x0, y0, z0), (x1, y1, z0 + 0.4), trim)
    mb.box((x0, y0 + 0.2, z0 + h - 0.4), (x1, y1 - 0.2, z0 + h), trim)
    # cornice
    mb.box((x0, y0 - 0.45, z0 + h), (x1, y1 + 0.45, z0 + h + 0.3), trim)
    mb.box((x0, y0 - 0.25, z0 + h + 0.3), (x1, y1 + 0.25, z0 + h + 0.55), trim)
    n = max(2, int(L / 2.6))
    for face, (fy, out) in enumerate(((y0, -1), (y1, 1))):
        fr = Frame((x0, fy, 0), (1, 0, 0), (0, out, 0))
        step = L / n
        for i in range(n + 1):
            c = i * step
            fr.box(mb, max(0.0, c - 0.3), min(L, c + 0.3), 0.0, 0.35, z0 + 0.4, z0 + h - 0.4, wall)
        for i in range(n):
            a0, a1 = i * step + 0.3, (i + 1) * step - 0.3
            fr.box(mb, a0, a1, 0.0, 0.15, z0 + 0.4, z0 + 1.3, wall)
            window(mb, fr, a0, a1, z0 + 1.3, z0 + h - 0.6, occ, ("b", face), ("b", i), lod, sill_mat=None, panes=3)
        # arch spandrel: deck bottom to an arch curve
        seg = 16
        sag = min(5.0, L * 0.25)
        poly = [(0.0, z0)]
        for k in range(seg + 1):
            t = k / seg
            a = t * L
            zz = z0 - sag + sag * math.sin(math.pi * t) * 0.85
            poly.append((a, zz))
        poly.append((L, z0))
        orn._relief(mb, fr, poly, -0.5, 0.5, trim)
    # arch soffit (underside)
    seg = 16
    sag = min(5.0, L * 0.25)
    for k in range(seg):
        t0, t1 = k / seg, (k + 1) / seg
        za = z0 - sag + sag * math.sin(math.pi * t0) * 0.85
        zb = z0 - sag + sag * math.sin(math.pi * t1) * 0.85
        mb.face([(x0 + t0 * L, y1, za), (x0 + t1 * L, y1, zb), (x0 + t1 * L, y0, zb), (x0 + t0 * L, y0, za)], trim)
    # bridge interior light hint: ring of lit windows comes from occ


def rounded_rect(rect, r, seg=8):
    x0, y0, x1, y1 = rect
    r = min(r, (x1 - x0) / 2 - 0.01, (y1 - y0) / 2 - 0.01)
    pts = []
    for (cx, cy, a0) in ((x1 - r, y0 + r, -math.pi / 2), (x1 - r, y1 - r, 0.0),
                         (x0 + r, y1 - r, math.pi / 2), (x0 + r, y0 + r, math.pi)):
        for k in range(seg + 1):
            a = a0 + (math.pi / 2) * k / seg
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _offset_poly(poly, d):
    """Offset a convex CCW polygon outward by d (per-vertex miter)."""
    n = len(poly)
    out = []
    for i in range(n):
        p0, p1, p2 = poly[i - 1], poly[i], poly[(i + 1) % n]
        e1 = (p1[0] - p0[0], p1[1] - p0[1])
        e2 = (p2[0] - p1[0], p2[1] - p1[1])
        def nrm(e):
            L = math.hypot(*e) or 1
            return (e[1] / L, -e[0] / L)
        n1, n2 = nrm(e1), nrm(e2)
        m = (n1[0] + n2[0], n1[1] + n2[1])
        L = math.hypot(*m) or 1
        m = (m[0] / L, m[1] / L)
        k = d / max(0.3, (m[0] * n1[0] + m[1] * n1[1]))
        out.append((p1[0] + m[0] * k, p1[1] + m[1] * k))
    return out


def streamline_block(mb, rect, height, rng, lod=0, lit=0.3, radius=None, fin=True):
    """Streamline moderne: rounded corners, alternating stucco bands and ribbon windows, speed lines."""
    occ = Occupancy(rng, lit)
    rad = radius or min(rect[2] - rect[0], rect[3] - rect[1]) * rng.uniform(0.22, 0.35)
    core = rounded_rect(rect, rad, seg=10)
    band = _offset_poly(core, 0.28)
    lip = _offset_poly(core, 0.55)
    floors = int((height - 5.0) / FLOOR_H)
    # ground floor: recessed glass with stucco band above
    _ribbon(mb, core, 0.4, 3.6, occ, ("g",), lod, seg_len=2.2)
    mb.prism(band, 0.0, 0.4, "stucco", cap_top=True)
    mb.prism(lip, 3.6, 4.1, "stucco", cap_top=True, cap_bot=True)    # cantilevered canopy lip
    mb.prism(band, 4.1, 5.0, "stucco", cap_top=True, cap_bot=True)
    z = 5.0
    for f in range(floors):
        mb.prism(band, z, z + 1.1, "stucco", cap_top=True, cap_bot=True)
        if lod == 0:
            for k in range(3):                                  # speed lines on the spandrel band
                zz = z + 0.25 + k * 0.22
                mb.prism(_offset_poly(core, 0.36), zz, zz + 0.07, "stucco", cap_top=True, cap_bot=True)
        _ribbon(mb, core, z + 1.1, z + FLOOR_H, occ, (f,), lod)
        z += FLOOR_H
    mb.prism(band, z, height - 0.6, "stucco", cap_top=True, cap_bot=True)
    mb.prism(lip, height - 0.6, height, "stucco", cap_top=True, cap_bot=True)
    # stepped round penthouse
    pr = inset(rect, min(rect[2] - rect[0], rect[3] - rect[1]) * 0.22)
    ph = rounded_rect(pr, rad * 0.6, seg=10)
    mb.prism(ph, height, height + 3.0, "stucco")
    _ribbon(mb, ph, height + 0.6, height + 2.4, occ, ("p",), lod, seg_len=1.8, flush=0.05)
    mb.prism(_offset_poly(ph, 0.35), height + 3.0, height + 3.35, "stucco", cap_bot=True)
    anchors = {"roofs": [(rect, height)], "terraces": [], "signs": []}
    if fin:
        # vertical fin at the rounded corner: carries a neon tube later
        x0, y0, x1, y1 = rect
        fx, fy = x1 - rad * 0.3, y0 + rad * 0.3
        anchors["fin"] = (fx, fy, height)
    return anchors


def _ribbon(mb, poly, z0, z1, occ, key, lod, seg_len=1.6, flush=0.0):
    """Continuous ribbon window around a polygon, split into panes with thin mullions."""
    n = len(poly)
    run = 0.0
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        k = max(1, int(round(L / seg_len)))
        for s in range(k):
            t0, t1 = s / k, (s + 1) / k
            p0 = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            p1 = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            at = occ.attr(key, int(run / 6.0))
            mb.face([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], "glass",
                    uv=[(0, 0), (1, 0), (1, 1), (0, 1)], attr=at)
            if lod == 0 and L > 0.9:
                mb.tube([(p0[0], p0[1], z0), (p0[0], p0[1], z1)], 0.04, "iron", seg=4)
            run += L / k
