"""Tower generator: megastructure spires, louvred slabs and dense stacked blocks.

Every builder takes what tools/procgen/city_build.py emits per building -- a footprint and a
height -- plus a seed, and returns (object, roofs) where roofs is a list of (poly, z) tops that
the prop dresser can populate. Origin = world; footprints are in world XY.
"""
import math

from mathutils import Vector

from kit_core import MB, centroid, chamfer, edges_of, offset, rect, rng, scale_poly, translate
import kit_materials as M

TONES = ["#1a1c26", "#15161d", "#1f1b26", "#22201c", "#1b2224", "#262028", "#181a1a", "#20232c"]
PAINTS = [None, None, "#2d3b3e", "#3a3440", "#45372c", "#262a38", "#3b2a2e", "#30382c", "#4a4a46"]
PANELS = [(1.5, 1.75), (2.4, 1.2), (1.0, 3.5), (3.0, 1.75), (1.2, 1.2), (1.8, 0.875)]


# Six cladding variants per family. A building takes variant seed % 6, so lots with
# consecutive seeds (neighbours) never share one; inside the shader, Object Info > Random
# shifts texture offset / rotation / scale and tint, so equal variants still differ.
# Keeping the material count small keeps Cycles shader compile time sane.
SLEEK = [("#1a1c26", 0.3, (1.5, 1.75), 0.2, None), ("#22201c", 0.35, (3.0, 1.75), 0.3, "#262a38"),
         ("#1b2224", 0.28, (1.0, 3.5), 0.1, None), ("#262028", 0.33, (2.4, 1.2), 0.3, "#3a3440"),
         ("#15161d", 0.3, (1.8, 0.875), 0.2, None), ("#20232c", 0.38, (1.2, 1.2), 0.4, "#2d3b3e")]
ROUGH = [("#1d1a24", 0.38, (1.2, 1.2), 0.7, "#45372c"), ("#181c22", 0.35, (2.4, 1.2), 0.5, None),
         ("#221c1c", 0.4, (1.5, 1.75), 0.9, "#3b2a2e"), ("#1b2224", 0.36, (1.0, 3.5), 0.6, "#30382c"),
         ("#262028", 0.4, (3.0, 1.75), 0.8, "#4a4a46"), ("#181a1a", 0.34, (1.8, 0.875), 0.5, None)]


def skin(r, sleek=True, seed=0):
    """Per-building cladding variant (see SLEEK / ROUGH). Consumes the rng exactly as the
    earlier per-building draw did, so tower geometry for a given seed is unchanged."""
    r.choice(TONES), r.uniform(0.25, 0.42), r.choice(PANELS)
    r.uniform(0.1, 0.4) if sleek else r.uniform(0.4, 0.95)
    if not (sleek and r.random() < 0.6):
        r.choice(PAINTS)
    tone, rough, panel, rust, paint = (SLEEK if sleek else ROUGH)[seed % 6]
    return M.metal(tone, rough, panel=panel, rust=rust, paint=paint)


def _q(v, step):
    """Quantise a drawn parameter so material variants stay few."""
    return round(round(v / step) * step, 3)


FLOOR = 3.5


def _edge_fins(mb, poly, z0, z1, every, depth, width, mat, skip_ends=0.8):
    for a, b in edges_of(poly):
        e = b - a
        L = e.length
        if L < every:
            continue
        d = e / L
        n = Vector((d.y, -d.x))
        k = int(L // every)
        for i in range(1, k + 1):
            t = i * L / (k + 1)
            if t < skip_ends or t > L - skip_ends:
                continue
            p = a + d * t + n * depth / 2
            mb.beam((p.x, p.y, z0), (p.x, p.y, z1), width, depth, mat, up=(n.x, n.y, 0))


def _corner_ribs(mb, poly, z0, z1, depth, width, mat, neon=None, neon_every=1):
    for i, p in enumerate(poly):
        p = Vector(p)
        a = Vector(poly[i - 1])
        b = Vector(poly[(i + 1) % len(poly)])
        n = ((p - a).normalized() + (p - b).normalized()).normalized()
        q = p + n * depth * 0.5
        mb.beam((q.x, q.y, z0), (q.x, q.y, z1), width, depth, mat, up=(n.x, n.y, 0))
        if neon is not None and i % neon_every == 0:
            r = p + n * (depth + 0.05)
            mb.tube([(r.x, r.y, z0 + 0.5), (r.x, r.y, z1 - 0.3)], 0.07, neon, segs=6)


def _bands(mb, poly, z0, z1, every_floors, mat, out=0.35, h=0.45):
    ring_out = offset(poly, out)
    z = z0 + FLOOR * every_floors
    while z < z1 - 1.0:
        mb.prism(ring_out, z - h / 2, z + h / 2, mat, top=mat, bottom=mat, perimeter_uv=False)
        z += FLOOR * every_floors


def _louvre_floor(mb, poly, z0, h, metal, fin_mat, every=0.7):
    """Mechanical floor: recessed core + dense vertical louvre fins."""
    mb.prism(offset(poly, -0.6), z0, z0 + h, metal, top=False)
    mb.prism(offset(poly, 0.25), z0 - 0.25, z0, metal, top=metal, bottom=metal, perimeter_uv=False)
    mb.prism(offset(poly, 0.25), z0 + h, z0 + h + 0.25, metal, top=metal, bottom=metal, perimeter_uv=False)
    _edge_fins(mb, offset(poly, -0.2), z0, z0 + h, every, 0.5, 0.08, fin_mat, skip_ends=0.3)


def _mullions(mb, poly, z0, z1, cell, mat, depth=0.18):
    _edge_fins(mb, poly, z0, z1, cell, depth, 0.07, mat, skip_ends=0.2)


def _spandrels(mb, poly, z0, z1, mat, every=1):
    ring = offset(poly, 0.12)
    z = z0
    while z < z1 - 0.5:
        mb.prism(ring, z, z + 0.85, mat, top=mat, bottom=mat, perimeter_uv=False)
        z += FLOOR * every


def lattice_mast(mb, base, h, w, mat, light_mat=None):
    """Four-leg tapering truss with K-bracing and aviation lights."""
    x, y, z = base
    legs = []
    levels = max(3, int(h / 3.0))
    for k in range(levels + 1):
        t = k / levels
        s = w * (1 - 0.7 * t) / 2
        zz = z + h * t
        legs.append([(x - s, y - s, zz), (x + s, y - s, zz), (x + s, y + s, zz), (x - s, y + s, zz)])
    for k in range(levels):
        for i in range(4):
            j = (i + 1) % 4
            mb.beam(legs[k][i], legs[k + 1][i], 0.12, 0.12, mat)
            mb.beam(legs[k][i], legs[k][j], 0.08, 0.08, mat)
            mb.beam(legs[k][i], legs[k + 1][j], 0.06, 0.06, mat)
    mb.beam((x, y, z + h), (x, y, z + h + h * 0.35), 0.1, 0.1, mat)
    if light_mat is not None:
        mb.cyl((x, y, z + h * 1.35 + 0.15), 0.22, 0.3, light_mat, segs=8)
        mb.cyl((x, y, z + h * 0.6), 0.16, 0.2, light_mat, segs=8)


def antenna_farm(mb, poly, z, r, mat, light_mat, n=6):
    c = Vector(centroid(poly))
    for i in range(n):
        a = r.uniform(0, 2 * math.pi)
        d = r.uniform(0.0, 0.6)
        p = c.lerp(Vector(poly[r.randrange(len(poly))]), d)
        h = r.uniform(3, 12)
        mb.beam((p.x, p.y, z), (p.x, p.y, z + h), 0.09, 0.09, mat)
        for k in range(r.randint(1, 3)):
            zz = z + h * r.uniform(0.4, 0.95)
            L = r.uniform(0.6, 1.6)
            mb.beam((p.x - L * math.cos(a), p.y - L * math.sin(a), zz), (p.x + L * math.cos(a), p.y + L * math.sin(a), zz), 0.05, 0.05, mat)
        if r.random() < 0.6:
            mb.cyl((p.x, p.y, z + h + 0.1), 0.12, 0.2, light_mat, segs=6)


def _sloped_crown(mb, poly, z0, rise, direction, metal, neon, rib_mat):
    c = Vector(centroid(poly))
    d = Vector(direction).normalized()
    span = max((Vector(p) - c).dot(d) for p in poly) or 1.0

    def top(x, y):
        return z0 + rise * (0.5 + 0.5 * (Vector((x, y)) - c).dot(d) / span)

    mb.prism(poly, z0, z0 + rise, metal, top_fn=top)
    # neon line tracing the cut edge
    if neon is not None:
        ring = offset(poly, 0.08)
        pts = [(x, y, top(x, y) + 0.05) for x, y in ring] + [(ring[0][0], ring[0][1], top(*ring[0]) + 0.05)]
        mb.tube(pts, 0.08, neon, segs=6)
    # ribs on the slope (exposed rafters)
    perp = Vector((-d.y, d.x))
    w = max(abs((Vector(p) - c).dot(perp)) for p in poly)
    for k in range(-3, 4):
        o = c + perp * (w * 0.8 * k / 3)
        p0 = o - d * span * 0.95
        p1 = o + d * span * 0.95
        mb.beam((p0.x, p0.y, top(p0.x, p0.y) + 0.25), (p1.x, p1.y, top(p1.x, p1.y) + 0.25), 0.25, 0.35, rib_mat)
    return top


def crown_blade(mb, poly, z0, rise, ang, metal, neon):
    """Tall angled blade fin: a tapered wedge leaning off the roof, neon on the leading edge."""
    c = Vector(centroid(poly))
    d = Vector((math.cos(ang), math.sin(ang)))
    perp = Vector((-d.y, d.x))
    span = max(abs((Vector(p) - c).dot(d)) for p in poly) * 0.9
    th = 1.6
    pts = [c - d * span - perp * th, c + d * span - perp * th, c + d * span + perp * th, c - d * span + perp * th]

    def top(x, y):
        k = (Vector((x, y)) - c).dot(d) / span
        return z0 + rise * (0.25 + 0.75 * max(0.0, k))

    mb.prism([tuple(p) for p in pts], z0, z0 + rise, metal, top_fn=top)
    if neon is not None:
        a = c - d * span
        b = c + d * span
        mb.tube([(a.x + perp.x * (th + 0.1), a.y + perp.y * (th + 0.1), z0 + rise * 0.25), (b.x + perp.x * (th + 0.1), b.y + perp.y * (th + 0.1), z0 + rise)], 0.1, neon, segs=6)
        mb.tube([(a.x - perp.x * (th + 0.1), a.y - perp.y * (th + 0.1), z0 + rise * 0.25), (b.x - perp.x * (th + 0.1), b.y - perp.y * (th + 0.1), z0 + rise)], 0.1, neon, segs=6)


def crown_halo(mb, poly, z0, metal, dark, neon, r):
    """Stepped core with an open ring frame held on posts: reads as a crown at any distance."""
    core = scale_poly(poly, 0.55)
    mb.prism(chamfer(core, 2.0), z0, z0 + 14, metal, top=metal)
    ring = offset(poly, 2.5)
    for zz in (z0 + 6, z0 + 11):
        mb.tube([(x, y, zz) for x, y in ring] + [(ring[0][0], ring[0][1], zz)], 0.45, dark, segs=6)
        if neon is not None:
            mb.tube([(x, y, zz + 0.5) for x, y in ring] + [(ring[0][0], ring[0][1], zz + 0.5)], 0.09, neon, segs=6)
    for x, y in ring:
        mb.beam((x, y, z0), (x, y, z0 + 11.5), 0.6, 0.6, dark)
    return z0 + 14


def crown_stepped(mb, poly, z0, metal, win, neon, r):
    """Three chamfered setbacks, each lit at the edge."""
    p = poly
    z = z0
    for k in range(3):
        p = chamfer(scale_poly(p, 0.74), 1.5)
        h = r.uniform(5, 9)
        mb.prism(p, z, z + h, win if k < 2 else metal, top=metal)
        if neon is not None:
            ring = offset(p, 0.3)
            mb.tube([(x, y, z + h + 0.1) for x, y in ring] + [(ring[0][0], ring[0][1], z + h + 0.1)], 0.07, neon, segs=6)
        z += h
    return z


def spire(footprint, height, seed, accent="pink", accent2="cyan", near=False, name="spire", neon_level=1, lit=None, crown=None, hero=False):
    """Sleek glass-and-metal megatower: podium, 2-4 chamfered tiers with cantilever shifts,
    louvred mechanical floors between tiers, corner ribs, a crown (slope / blade / halo /
    stepped) and a mast. neon_level 0 = dark silhouette, 1 = selective, 2 = hero."""
    r = rng(seed)
    mb = MB(f"{name}_{seed}")
    lit = r.uniform(0.12, 0.32) if lit is None else lit
    win = M.windows(cell_w=r.choice([1.5, 1.8, 2.2]), floor_h=FLOOR, lit=_q(lit, 0.1), strength=_q(r.uniform(1.4, 2.4), 0.5))
    metal = skin(r, sleek=True, seed=seed)
    dark = M.metal("#0c0d12", 0.4, seams=False, name="trim", rust=0.3)
    neon_a = M.neon(accent, 14.0) if neon_level > 0 else None
    neon_b = M.neon(accent2, 10.0) if neon_level > 1 else None
    roofs = []
    base = chamfer(footprint, min(4.0, 0.18 * min(_dims(footprint))))
    # podium
    pod_h = FLOOR * r.choice([3, 4])
    pod = offset(base, 2.0)
    mb.prism(pod, 0, pod_h, metal, top=metal)
    mb.prism(offset(pod, 0.2), pod_h * 0.55, pod_h * 0.55 + 0.6, dark, top=dark, bottom=dark, perimeter_uv=False)
    if neon_a is not None:
        mb.prism(offset(pod, 0.4), pod_h * 0.55 - 0.15, pod_h * 0.55 - 0.05, neon_a, top=neon_a, bottom=neon_a, perimeter_uv=False)
    z = pod_h
    tiers = r.choice([2, 3, 3, 4])
    shaft_top = height * r.uniform(0.82, 0.9)
    poly = base
    tier_h = (shaft_top - z) / tiers
    rib_neon_tier = r.randrange(tiers)
    for i in range(tiers):
        z1 = z + tier_h
        if i > 0:
            if hero or r.random() < 0.5:
                dx, dy = r.choice([(1, 0), (-1, 0)]) if hero else r.choice([(1, 0), (-1, 0), (0, 1), (0, -1)])
                sh = r.uniform(14, 22) if hero else r.uniform(4, 8)
                new = translate(scale_poly(poly, r.uniform(0.7, 0.8) if hero else r.uniform(0.78, 0.9)), dx * sh, dy * sh)
                for p in new:
                    v = Vector(p)
                    if (v - Vector(centroid(poly))).dot(Vector((dx, dy))) > 0:
                        back = v - Vector((dx, dy)) * (sh + 2.0)
                        mb.beam((v.x, v.y, z), (back.x, back.y, z - sh * 1.6), 2.0 if hero else 0.6, 2.0 if hero else 0.6, dark)
                        mb.beam((v.x, v.y, z - 0.1), (back.x, back.y, z - 0.1), 0.5, 0.5, dark)
                poly = new
            else:
                poly = chamfer(scale_poly(poly, r.uniform(0.76, 0.88)), r.choice([0.0, 2.0]))
            lh = FLOOR * r.choice([1, 2])
            _louvre_floor(mb, poly, z, lh, dark, metal)
            z = z + lh + 0.25
            z1 = z + tier_h - lh
        mb.prism(poly, z, z1, win, top=metal, bottom=metal)
        hero_ribs = neon_level >= 2 or (neon_level == 1 and i == rib_neon_tier)
        _corner_ribs(mb, poly, z, z1 + 0.6, 0.7, 0.5, metal, neon=(neon_a if i % 2 == 0 or neon_b is None else neon_b) if hero_ribs else None, neon_every=r.choice([1, 2]))
        _bands(mb, poly, z, z1, r.choice([4, 6, 8]), dark)
        if near:
            _mullions(mb, poly, z, z1, 1.8, dark)
        else:
            _edge_fins(mb, poly, z, z1, r.choice([4.5, 6.0, 9.0]), 0.45, 0.25, metal)
        if neon_a is not None and (neon_level >= 2 or r.random() < 0.5):
            ring = offset(poly, 0.55)
            mb.tube([(x, y, z1 + 0.35) for x, y in ring] + [(ring[0][0], ring[0][1], z1 + 0.35)], 0.07, neon_a, segs=6)
        mb.prism(offset(poly, 0.45), z1, z1 + 0.6, metal, top=metal, bottom=metal, perimeter_uv=False)
        roofs.append((poly, z1 + 0.6))
        z = z1 + 0.6
    # crown
    kind = crown or r.choice(["slope", "blade", "halo", "stepped"])
    cpoly = scale_poly(poly, 0.86)
    mb.prism(cpoly, z, z + FLOOR * 2, M.windows(cell_w=3.0, floor_h=7.0, lit=0.5, strength=3.0, warm_bias=0.5), top=metal)
    zc = z + FLOOR * 2
    rise = max(8.0, height - zc) * (2.6 if hero else 1.0)
    ang = r.uniform(0, 2 * math.pi)
    c = centroid(cpoly)
    if kind == "slope":
        _sloped_crown(mb, offset(cpoly, 0.3), zc, rise, (math.cos(ang), math.sin(ang)), metal, neon_a, dark)
        mast_z = zc + rise * 0.5
    elif kind == "blade":
        crown_blade(mb, cpoly, zc, rise * 1.6, ang, metal, neon_a)
        mast_z = zc
    elif kind == "halo":
        mast_z = crown_halo(mb, cpoly, zc, metal, dark, neon_a, r)
        if hero:
            mast_z = crown_halo(mb, scale_poly(cpoly, 0.7), mast_z, metal, dark, neon_a, r)
    else:
        mast_z = crown_stepped(mb, cpoly, zc, metal, win, neon_a, r)
        if hero:
            mast_z = crown_stepped(mb, scale_poly(cpoly, 0.5), mast_z, metal, win, neon_a, r)
    if kind != "blade":
        lattice_mast(mb, (c[0], c[1], mast_z), r.uniform(12, 30) * (2.5 if hero else 1.0), 2.4 * (2.0 if hero else 1.0), dark, M.emissive_flat("redline", 30.0))
    else:
        antenna_farm(mb, cpoly, zc, r, dark, M.emissive_flat("redline", 30.0), n=4)
    return mb.build(bevel=0.04 if near else 0.0), roofs


def slab(footprint, height, seed, accent="cyan", near=False, name="slab"):
    """Mid-rise louvred slab: horizontal fin bands over recessed window strips, angled roof plant."""
    r = rng(seed)
    mb = MB(f"{name}_{seed}")
    win = M.windows(cell_w=r.choice([1.2, 1.6]), floor_h=FLOOR, lit=_q(r.uniform(0.15, 0.35), 0.1), strength=1.8, warm_bias=_q(r.uniform(-0.2, 0.2), 0.2))
    metal = skin(r, sleek=False, seed=seed)
    dark = M.metal("#0c0d12", 0.4, seams=False, name="trim", rust=0.6)
    neon = M.neon(accent, 12.0)
    poly = chamfer(footprint, r.choice([0.0, 1.5, 3.0]))
    mb.prism(offset(poly, -0.7), 0, height, win, top=metal)
    # floor slabs projecting past the recessed glass
    z = FLOOR
    while z < height - 0.5:
        mb.prism(offset(poly, 0.15), z - 0.2, z + 0.25, metal, top=metal, bottom=metal, perimeter_uv=False)
        z += FLOOR
    # horizontal louvre blades on every second floor across some faces
    for a, b in edges_of(poly):
        if r.random() < 0.5:
            continue
        e = b - a
        L = e.length
        if L < 4:
            continue
        d = e / L
        n = Vector((d.y, -d.x))
        z = FLOOR * 0.55
        while z < height - 1:
            p0 = a + d * 0.6 + n * 0.55
            p1 = b - d * 0.6 + n * 0.55
            for k in range(3):
                zz = z + k * 0.35
                mb.beam((p0.x, p0.y, zz), (p1.x, p1.y, zz), 0.45, 0.05, dark, up=(n.x, n.y, 0))
            z += FLOOR * 2
    _corner_ribs(mb, poly, 0, height + 1.2, 0.5, 0.45, metal, neon=neon if r.random() < 0.25 else None, neon_every=2)
    mb.prism(offset(poly, 0.3), height, height + 1.1, metal, top=metal, bottom=metal, perimeter_uv=False)
    return mb.build(bevel=0.03 if near else 0.0), [(poly, height + 1.1)]


def stack(footprint, height, seed, accent="pink", near=False, name="stack", jitter_m=1.2):
    """Dense grimy stacked block: offset 2-4 storey boxes, balconies with railings, hanging AC
    units, riser pipes, warm windows. Returns per-box roof tops."""
    r = rng(seed)
    mb = MB(f"{name}_{seed}")
    win = M.windows(cell_w=r.choice([1.1, 1.3]), floor_h=3.1, lit=_q(r.uniform(0.15, 0.3) if near else r.uniform(0.2, 0.38), 0.1), grime=_q(r.uniform(0.6, 1.0), 0.4), strength=0.8 if near else 1.8, warm_bias=-0.25 if near else -0.15)
    conc = M.concrete(_q(r.uniform(0.05, 0.13), 0.03), 0.6, warm=_q(r.uniform(-1, 1), 1.0))
    dark = M.metal("#121216", 0.45, seams=False, name="trim", rust=0.9)
    rail = M.metal("#2a2a30", 0.35, seams=False, name="rail", paint=r.choice(["#3b4a52", "#5b3428", "#2a2a30", "#4a4436"]), rust=0.8)
    acm = M.plastic(r.choice(["#8a8b80", "#9a9890", "#6e7a78"]), name="acunit")
    clad = M.tiles(_q(r.uniform(0.06, 0.12), 0.03), broken=r.random() < 0.4) if r.random() < 0.5 else M.corrugated(r.choice(["#4a4c52", "#5a4a44", "#3e4a4e"]), _q(r.uniform(0.4, 0.9), 0.3))
    neon = M.neon(accent, 10.0)
    roofs = []
    z = 0.0
    poly = footprint
    while z < height - 2:
        storeys = r.randint(2, 4)
        h = min(storeys * 3.1, height - z)
        jitter = translate(scale_poly(poly, r.uniform(1 - 0.07 * jitter_m, 1 + 0.05 * jitter_m)), r.uniform(-jitter_m, jitter_m), r.uniform(-jitter_m, jitter_m)) if z > 0 else poly
        mb.prism(jitter, z, z + h, win, top=conc, bottom=conc)
        # concrete frame: floor slabs + corner columns
        zz = z
        while zz < z + h - 0.3:
            mb.prism(offset(jitter, 0.18), zz, zz + 0.4, conc, top=conc, bottom=conc)
            zz += 3.1
        _corner_ribs(mb, jitter, z, z + h, 0.45, 0.45, clad if (int(z) // 7) % 2 else conc)
        # balconies on one random face
        edges = list(edges_of(jitter))
        a, b = edges[r.randrange(len(edges))]
        e = b - a
        L = e.length
        if L > 5:
            d = e / L
            n = Vector((d.y, -d.x))
            for f in range(storeys):
                fz = z + f * 3.1 + 0.4
                if r.random() < 0.45:
                    continue
                t0 = r.uniform(0.5, L * 0.4)
                t1 = min(L - 0.5, t0 + r.uniform(3, 7))
                p0, p1 = a + d * t0, a + d * t1
                q0, q1 = p0 + n * 1.3, p1 + n * 1.3
                mb.prism([tuple(p0), tuple(p1), tuple(q1), tuple(q0)], fz - 0.2, fz, conc, top=conc, bottom=conc, perimeter_uv=False)
                for s in range(int((t1 - t0) / 0.9) + 1):
                    pp = q0.lerp(q1, s / max(1, int((t1 - t0) / 0.9)))
                    mb.beam((pp.x, pp.y, fz), (pp.x, pp.y, fz + 1.05), 0.04, 0.04, rail)
                mb.beam((q0.x, q0.y, fz + 1.05), (q1.x, q1.y, fz + 1.05), 0.06, 0.06, rail)
        # hanging AC units
        for _ in range(r.randint(2, 6)):
            a, b = edges[r.randrange(len(edges))]
            e = b - a
            L = e.length
            if L < 2:
                continue
            d = e / L
            n = Vector((d.y, -d.x))
            p = a + d * r.uniform(0.6, L - 0.6) + n * 0.45
            pz = z + r.uniform(0.5, h - 1.2)
            mb.box((p.x, p.y, pz), (1.0, 0.6, 0.7), acm, rz=math.atan2(d.y, d.x))
            mb.beam((p.x - n.x * 0.4, p.y - n.y * 0.4, pz - 0.4), (p.x + n.x * 0.25, p.y + n.y * 0.25, pz - 0.36), 0.05, 0.05, dark)
        roofs.append((jitter, z + h))
        z += h
    # riser pipes up one corner
    p = Vector(poly[r.randrange(len(poly))])
    c = Vector(centroid(poly))
    q = p + (p - c).normalized() * 0.9
    for k in range(r.randint(2, 4)):
        mb.cyl((q.x + k * 0.3, q.y, height / 2), 0.11, height, dark, segs=8)
    if r.random() < 0.4:
        # neon strip under the top slab: traces the parapet
        ring = offset(roofs[-1][0], 0.3)
        zt = roofs[-1][1] - 0.25
        mb.tube([(x, y, zt) for x, y in ring] + [(ring[0][0], ring[0][1], zt)], 0.05, neon, segs=6)
    mb.prism(offset(roofs[-1][0], 0.15), roofs[-1][1], roofs[-1][1] + 1.0, conc, top=conc, bottom=False, perimeter_uv=False)
    return mb.build(bevel=0.03 if near else 0.0), roofs


def _dims(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (max(xs) - min(xs), max(ys) - min(ys))


def from_lot(x0, y0, x1, y1, height, seed, **kw):
    """Adapter for city_build.py lots: pick a building type from height + footprint."""
    w, d = x1 - x0, y1 - y0
    fp = rect((x0 + x1) / 2, (y0 + y1) / 2, w, d)
    if height > 90:
        return spire(fp, height, seed, **kw)
    if height > 35 and min(w, d) > 14:
        return slab(fp, height, seed, **{k: v for k, v in kw.items() if k in ("accent", "near")})
    return stack(fp, height, seed, **{k: v for k, v in kw.items() if k in ("accent", "near")})
