"""Weathered, varied surfaces for the noir kit (v2 materials).

Every surface gets wear at three scales (macro patches of 5-15 m, mid blotches of ~1 m, micro
pitting) plus the specific ageing of its material:
  brick      per-building tint/scale, burnt bricks, spalled and missing bricks, uneven recessed
             mortar, efflorescence, soot and rain streaks, patched repairs in a different brick
  stone      ashlar block variation, rain staining (wide wash + sharp tear lines), black crust,
             chipped edges (bevel-detected), dirt rising from the street
  tar roof   patched sheets, seams, ponding-stain rings round puddles, debris specks, uneven gloss
  street     asphalt patches, cracks, oil stains, worn wheel tracks, uneven gloss
  metals     rust, flaking paint, verdigris streaks
Plus extra materials: painted window-frame colours, faded ghost-advert paints (no lettering),
boarded-window planks, broken-window void.

Importing this module registers the materials with nk_core (MATS / MI / BUILDERS).
"""
import nk_core as K
from nk_core import srgb, _nodes, _bsdf, _math, _mix, _mix_f, _noise, _ramp, _bump, _wall_uv

NEW = ["frame_green", "frame_cream", "frame_red", "frame_white", "ghost_cream", "ghost_red", "ghost_ochre",
       "ghost_teal", "boards", "void", "rust", "brick_patch"]
for _n in NEW:
    if _n not in K.MATS:
        K.MI[_n] = len(K.MATS)
        K.MATS.append(_n)


# ----------------------------------------------------------------------------------- helpers
def _rand_k(nt, k):
    """Decorrelated per-object random in 0..1: fract(objrand * k)."""
    r = K._objrand(nt)
    return _math(nt, "FRACT", _math(nt, "MULTIPLY", r, k))


def _vadd(nt, v, s):
    """Vector + scalar offset (per-object pattern offset)."""
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = "ADD"
    nt.links.new(v, n.inputs[0])
    c = nt.nodes.new("ShaderNodeCombineXYZ")
    for i in range(3):
        nt.links.new(s, c.inputs[i])
    nt.links.new(c.outputs[0], n.inputs[1])
    return n.outputs[0]


def _scale_vec(nt, v, sx, sy, sz):
    m = nt.nodes.new("ShaderNodeMapping")
    m.inputs["Scale"].default_value = (sx, sy, sz)
    nt.links.new(v, m.inputs["Vector"])
    return m.outputs[0]


def _smooth(nt, x, lo, hi):
    """Smoothstep-ish ramp lo..hi clamped."""
    return _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", x, lo), 1.0 / (hi - lo), clamp=True)


def _hsv(nt, col, h, s, v):
    n = nt.nodes.new("ShaderNodeHueSaturation")
    for sock, val in (("Hue", h), ("Saturation", s), ("Value", v)):
        if isinstance(val, (int, float)):
            n.inputs[sock].default_value = val
        else:
            nt.links.new(val, n.inputs[sock])
    if isinstance(col, tuple):
        n.inputs["Color"].default_value = col
    else:
        nt.links.new(col, n.inputs["Color"])
    return n.outputs[0]


def _edge_mask(nt, radius=0.05, gain=6.0):
    """1 near convex/concave edges (bevel normal deviates from the true normal)."""
    bev = nt.nodes.new("ShaderNodeBevel")
    bev.inputs["Radius"].default_value = radius
    bev.samples = 6
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(bev.outputs[0], dot.inputs[0])
    nt.links.new(geo.outputs["Normal"], dot.inputs[1])
    return _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 1.0, dot.outputs["Value"]), gain, clamp=True), bev.outputs[0]


def _cells(nt, uv, cw, ch):
    """Random value per rectangular cell of size cw x ch on 2D coords (blocky patches)."""
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv, sep.inputs[0])
    fx = _math(nt, "FLOOR", _math(nt, "DIVIDE", sep.outputs[0], cw))
    fy = _math(nt, "FLOOR", _math(nt, "DIVIDE", sep.outputs[1], ch))
    c = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(fx, c.inputs[0])
    nt.links.new(fy, c.inputs[1])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    nt.links.new(c.outputs[0], wn.inputs["Vector"])
    return wn.outputs["Value"]


def weather_layers(nt, col, pos, along_z, z, rnd, *, soot=0.5, dirt=0.55, macro=0.25, wet_streak=True):
    """Shared multi-scale ageing on a wall colour. Returns (colour, roughness_offset, bump_height)."""
    p = _vadd(nt, pos, _math(nt, "MULTIPLY", rnd, 137.0))
    az = _vadd(nt, along_z, _math(nt, "MULTIPLY", rnd, 91.0))
    # macro: big value/hue patches across a facade (sun-bleach, old washes, different weathering)
    mac = _noise(nt, p, 0.06, 3.0, 0.5)
    col = _mix(nt, macro, col, _hsv(nt, col, _math(nt, "ADD", 0.48, _math(nt, "MULTIPLY", mac, 0.04)),
                                    _math(nt, "ADD", 0.6, mac), _math(nt, "ADD", 0.45, _math(nt, "MULTIPLY", mac, 1.1))))
    # mid: grimy blotches
    mid = _noise(nt, p, 0.7, 6.0, 0.62)
    col = _mix(nt, _math(nt, "MULTIPLY", _smooth(nt, mid, 0.48, 0.72), 0.65), col, srgb("#2a2826"), "MULTIPLY")
    # soot & rain streaks: wide wash + sharp tear lines, stronger on some facades than others
    wide = _noise(nt, _scale_vec(nt, az, 0.9, 0.05, 1.0), 2.0, 5.0, 0.55)
    tear = _noise(nt, _scale_vec(nt, az, 7.0, 0.12, 1.0), 2.0, 3.0, 0.5)
    streak = _math(nt, "MAXIMUM", _smooth(nt, wide, 0.48, 0.72), _math(nt, "MULTIPLY", _smooth(nt, tear, 0.6, 0.7), 0.8))
    streak = _math(nt, "MULTIPLY", streak, _math(nt, "ADD", 0.4, _math(nt, "MULTIPLY", mac, 1.0)))
    col = _mix(nt, _math(nt, "MULTIPLY", streak, soot), col, srgb("#18191b"), "MULTIPLY")
    # rain-washed lighter runs beside the soot (the contrast that reads from a distance)
    wash = _smooth(nt, _noise(nt, _scale_vec(nt, az, 2.2, 0.07, 1.0), 2.0, 4.0, 0.55), 0.6, 0.74)
    col = _mix(nt, _math(nt, "MULTIPLY", wash, 0.4), col, _hsv(nt, col, 0.5, 0.7, 1.6))
    # dirt climbing from the street (splash zone), ragged edge
    zd = _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", _math(nt, "ADD", z, _math(nt, "MULTIPLY", mid, 1.5)), 4.5), clamp=True)
    col = _mix(nt, _math(nt, "MULTIPLY", zd, dirt), col, srgb("#2a2724"))
    # micro pitting
    mic = _noise(nt, p, 38.0, 4.0, 0.7)
    rough_off = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", mic, 0.18), 0.09)
    if wet_streak:
        rough_off = _math(nt, "SUBTRACT", rough_off, _math(nt, "MULTIPLY", _smooth(nt, tear, 0.62, 0.7), 0.35))
    bump_h = _math(nt, "ADD", _math(nt, "MULTIPLY", mic, 0.35), _math(nt, "MULTIPLY", mid, 0.4))
    return col, rough_off, bump_h, mid, mac


def _wall_setup(nt):
    uv, sep_p, geo = _wall_uv(nt)
    return uv, sep_p, geo, geo.outputs["Position"], sep_p.outputs[2]


# ----------------------------------------------------------------------------------- brick
BRICK_BASE = {
    "brick": ([(0, srgb("#7a3524")), (0.35, srgb("#8c4a2e")), (0.7, srgb("#6b3a2e")), (1, srgb("#94563a"))],
              [(0, srgb("#5e2a1e")), (0.35, srgb("#a35a38")), (0.7, srgb("#51302a")), (1, srgb("#7d3f2b"))]),
    "brick_dark": ([(0, srgb("#3a2723")), (0.5, srgb("#47302a")), (1, srgb("#2b2a2e"))],
                   [(0, srgb("#4a2f27")), (0.5, srgb("#3b2622")), (1, srgb("#3a3535"))]),
    "brick_bright": ([(0, srgb("#b04a2c")), (0.5, srgb("#a8553a")), (1, srgb("#c25a34"))],
                     [(0, srgb("#8e3a24")), (0.5, srgb("#97452c")), (1, srgb("#a6492c"))]),
    "brick_patch": ([(0, srgb("#9a4a34")), (1, srgb("#6c4a3c"))], [(0, srgb("#b0603e")), (1, srgb("#5a3c34"))]),
}


def brick_v2(m, name):
    nt, out = _nodes(m)
    uv, sep_p, geo, pos, z = _wall_setup(nt)
    rnd = K._objrand(nt)
    r2, r3, r4, r5 = (_rand_k(nt, k) for k in (7.13, 13.7, 23.1, 31.9))
    # per-building brick scale (0.85..1.2) and pattern offset
    sc = _math(nt, "ADD", 0.85, _math(nt, "MULTIPLY", r2, 0.35))
    uvo = _vadd(nt, uv, _math(nt, "MULTIPLY", rnd, 53.0))
    c1s, c2s = BRICK_BASE.get(name, BRICK_BASE["brick"])
    mid0 = _noise(nt, _vadd(nt, pos, _math(nt, "MULTIPLY", rnd, 11.0)), 1.6, 3.0, 0.5)

    def brick_node(c1, c2, bias=0.0):
        br = nt.nodes.new("ShaderNodeTexBrick")
        br.offset = 0.5
        nt.links.new(uvo, br.inputs["Vector"])
        nt.links.new(_math(nt, "DIVIDE", 1.0, sc), br.inputs["Scale"])
        br.inputs["Brick Width"].default_value = 0.23
        br.inputs["Row Height"].default_value = 0.077
        # uneven mortar joints
        nt.links.new(_math(nt, "ADD", 0.007, _math(nt, "MULTIPLY", mid0, 0.012)), br.inputs["Mortar Size"])
        br.inputs["Mortar Smooth"].default_value = 0.35
        br.inputs["Bias"].default_value = bias
        for sock, v in (("Color1", c1), ("Color2", c2)):
            if isinstance(v, tuple):
                br.inputs[sock].default_value = v
            else:
                nt.links.new(v, br.inputs[sock])
        return br

    c1 = _ramp(nt, rnd, c1s)
    c2 = _ramp(nt, rnd, c2s)
    br = brick_node(c1, c2)
    br.inputs["Mortar"].default_value = srgb("#8a8174") if "dark" not in name else srgb("#5a554e")
    # per-brick random value (same layout, black/white colours)
    brr = brick_node((0, 0, 0, 1), (1, 1, 1, 1))
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(brr.outputs["Color"], bw.inputs[0])
    brand = bw.outputs[0]
    mortar = br.outputs["Fac"]
    # per-building hue / saturation / value shift
    col = _hsv(nt, br.outputs["Color"], _math(nt, "ADD", 0.46, _math(nt, "MULTIPLY", r3, 0.08)),
               _math(nt, "ADD", 0.6, _math(nt, "MULTIPLY", r4, 0.8)), _math(nt, "ADD", 0.6, _math(nt, "MULTIPLY", r5, 0.75)))
    # per-brick jitter + burnt headers
    col = _hsv(nt, col, 0.5, 1.0, _math(nt, "ADD", 0.72, _math(nt, "MULTIPLY", brand, 0.5)))
    burnt = _math(nt, "GREATER_THAN", brand, 0.9)
    col = _mix(nt, _math(nt, "MULTIPLY", burnt, 0.55), col, srgb("#2e1a14"))
    # patched repairs: blocky regions laid in a different brick
    cellv = _cells(nt, uvo, 1.9, 1.25)
    patch = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", cellv, 0.9), _math(nt, "GREATER_THAN", mid0, 0.45))
    pc = _hsv(nt, br.outputs["Color"], _math(nt, "ADD", 0.47, _math(nt, "MULTIPLY", r2, 0.07)), 1.15,
              _math(nt, "ADD", 1.0, _math(nt, "MULTIPLY", r4, 0.35)))
    col = _mix(nt, _math(nt, "MULTIPLY", patch, 0.85), col, pc)
    # spalled (raw, pink, rough, recessed) and missing (dark hole) bricks, clustered
    cluster = _noise(nt, _vadd(nt, pos, _math(nt, "MULTIPLY", rnd, 29.0)), 0.35, 2.0, 0.5)
    spall = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", brand, 0.955), _math(nt, "GREATER_THAN", cluster, 0.5))
    miss = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", brand, 0.988), _math(nt, "GREATER_THAN", cluster, 0.55))
    col = _mix(nt, spall, col, srgb("#b9735a"))
    col = _mix(nt, miss, col, srgb("#0f0c0b"))
    # mortar: some joints dark & eroded, some bright
    col = _mix(nt, _math(nt, "MULTIPLY", mortar, _math(nt, "MULTIPLY", mid0, 0.6)), col, srgb("#3a352f"))
    # efflorescence: chalky bloom low on the wall and under streaks, strongest in the joints
    eff_n = _noise(nt, _scale_vec(nt, _vadd(nt, uv, rnd), 1.2, 0.35, 1.0), 1.4, 4.0, 0.6)
    lowz = _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", z, 14.0), clamp=True)
    eff = _math(nt, "MULTIPLY", _smooth(nt, eff_n, 0.6, 0.78), _math(nt, "ADD", 0.25, _math(nt, "MULTIPLY", lowz, 0.75)))
    eff = _math(nt, "MULTIPLY", eff, _math(nt, "ADD", 0.35, _math(nt, "MULTIPLY", mortar, 0.65)))
    col = _mix(nt, _math(nt, "MULTIPLY", eff, 0.6), col, srgb("#d6d0c2"))
    col, roff, bh, mid, mac = weather_layers(nt, col, pos, uv, z, rnd, soot=0.8, dirt=0.65, macro=0.6)
    # edge wear on corners and ledges: lighter chipped arrises
    edge, bevn = _edge_mask(nt, 0.04, 7.0)
    chips = _math(nt, "MULTIPLY", edge, _smooth(nt, _noise(nt, pos, 9.0, 4.0, 0.6), 0.45, 0.6))
    col = _mix(nt, _math(nt, "MULTIPLY", chips, 0.5), col, srgb("#9a6550"))
    b = _bsdf(nt, out, rough=0.85)
    nt.links.new(col, b.inputs["Base Color"])
    rough = _math(nt, "ADD", _math(nt, "ADD", 0.84, roff), _math(nt, "MULTIPLY", spall, 0.1))
    nt.links.new(rough, b.inputs["Roughness"])
    # height: bricks proud, mortar recessed, spalls & holes sunk, pitting
    h = _math(nt, "SUBTRACT", 1.0, mortar)
    h = _math(nt, "SUBTRACT", h, _math(nt, "ADD", _math(nt, "MULTIPLY", spall, 0.5), _math(nt, "MULTIPLY", miss, 1.0)))
    h = _math(nt, "ADD", h, _math(nt, "MULTIPLY", bh, 0.15))
    nt.links.new(_bump(nt, h, 0.55, 0.015, bevn), b.inputs["Normal"])


# ----------------------------------------------------------------------------------- stone
STONE_BASE = {
    "stone": [(0, srgb("#a89a84")), (0.35, srgb("#b8aa90")), (0.7, srgb("#9a9080")), (1, srgb("#8f8577"))],
    "stone_cream": [(0, srgb("#d9cdb4")), (0.35, srgb("#e2d6bd")), (0.7, srgb("#cbbd9c")), (1, srgb("#d6c8ae"))],
    "terra_teal": [(0, srgb("#7f9e9b")), (0.35, srgb("#8aa8a0")), (0.7, srgb("#6d8d92")), (1, srgb("#95b0a8"))],
    "sandstone": [(0, srgb("#b98a5a")), (0.35, srgb("#c3946a")), (0.7, srgb("#a8794e")), (1, srgb("#b3845c"))],
    "stucco": [(0, srgb("#cfc4ae")), (0.35, srgb("#b9c2bd")), (0.7, srgb("#d8c8b0")), (1, srgb("#c2b49a"))],
}


def stone_v2(m, name):
    nt, out = _nodes(m)
    uv, sep_p, geo, pos, z = _wall_setup(nt)
    rnd = K._objrand(nt)
    r2, r3, r4 = (_rand_k(nt, k) for k in (5.3, 17.9, 41.3))
    stucco = name == "stucco"
    uvo = _vadd(nt, uv, _math(nt, "MULTIPLY", rnd, 31.0))
    base = _ramp(nt, rnd, STONE_BASE[name])
    base = _hsv(nt, base, _math(nt, "ADD", 0.485, _math(nt, "MULTIPLY", r3, 0.03)),
                _math(nt, "ADD", 0.7, _math(nt, "MULTIPLY", r4, 0.6)), _math(nt, "ADD", 0.68, _math(nt, "MULTIPLY", r2, 0.55)))
    if stucco:
        joint = _math(nt, "MULTIPLY", 0.0, 0.0)
        col = base
        blockv = _noise(nt, pos, 3.0, 2.0, 0.5)
    else:
        big = name in ("stone", "stone_cream", "sandstone")
        br = nt.nodes.new("ShaderNodeTexBrick")
        br.offset = 0.5
        nt.links.new(uvo, br.inputs["Vector"])
        br.inputs["Brick Width"].default_value = 1.2 if big else 0.6
        br.inputs["Row Height"].default_value = 0.6 if big else 0.4
        br.inputs["Mortar Size"].default_value = 0.008
        br.inputs["Color1"].default_value = (0, 0, 0, 1)
        br.inputs["Color2"].default_value = (1, 1, 1, 1)
        br.inputs["Mortar"].default_value = (0.5, 0.5, 0.5, 1)
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(br.outputs["Color"], bw.inputs[0])
        blockv = bw.outputs[0]
        joint = br.outputs["Fac"]
        # each ashlar block a slightly different stone
        col = _hsv(nt, base, 0.5, _math(nt, "ADD", 0.9, _math(nt, "MULTIPLY", blockv, 0.2)),
                   _math(nt, "ADD", 0.9, _math(nt, "MULTIPLY", blockv, 0.18)))
        col = _mix(nt, _math(nt, "MULTIPLY", joint, 0.7), col, srgb("#4f483f"))
    # fine stone texture (fossil speckle / sand grain)
    speck = _noise(nt, pos, 60.0, 2.0, 0.5)
    col = _hsv(nt, col, 0.5, 1.0, _math(nt, "ADD", 0.9, _math(nt, "MULTIPLY", speck, 0.2)))
    # black crust where rain never washes (blotchy, darker at the top of big surfaces)
    crust_n = _noise(nt, _vadd(nt, pos, rnd), 0.45, 5.0, 0.65)
    col = _mix(nt, _math(nt, "MULTIPLY", _smooth(nt, crust_n, 0.52, 0.72), 0.75), col, srgb("#1b1c1e"), "MULTIPLY")
    col, roff, bh, mid, mac = weather_layers(nt, col, pos, uv, z, rnd, soot=0.85, dirt=0.55, macro=0.55)
    if stucco:
        # hairline cracks + patched render
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.feature = "DISTANCE_TO_EDGE"
        vor.inputs["Scale"].default_value = 1.3
        nt.links.new(_vadd(nt, pos, rnd), vor.inputs["Vector"])
        crack = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", vor.outputs["Distance"], 0.012),
                      _math(nt, "GREATER_THAN", mid, 0.52))
        col = _mix(nt, _math(nt, "MULTIPLY", crack, 0.8), col, srgb("#2a2520"))
        patch = _math(nt, "GREATER_THAN", _cells(nt, uvo, 2.3, 1.6), 0.86)
        col = _mix(nt, _math(nt, "MULTIPLY", patch, 0.5), col, _hsv(nt, col, 0.5, 0.7, 1.15))
        joint = crack
    # chipped arrises: fresh lighter stone + small dents along edges
    edge, bevn = _edge_mask(nt, 0.05, 7.0)
    chipn = _noise(nt, pos, 7.0, 5.0, 0.65)
    chips = _math(nt, "MULTIPLY", edge, _smooth(nt, chipn, 0.5, 0.62))
    col = _mix(nt, _math(nt, "MULTIPLY", chips, 0.55), col, _hsv(nt, base, 0.5, 0.8, 1.25))
    # dirt caught on top of ledges (horizontal faces)
    sepn = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sepn.inputs[0])
    upf = _smooth(nt, sepn.outputs[2], 0.6, 0.95)
    col = _mix(nt, _math(nt, "MULTIPLY", upf, _math(nt, "ADD", 0.3, _math(nt, "MULTIPLY", mid, 0.5))), col, srgb("#22201c"))
    b = _bsdf(nt, out, rough=0.7)
    nt.links.new(col, b.inputs["Base Color"])
    base_r = 0.42 if name == "terra_teal" else 0.72
    nt.links.new(_math(nt, "ADD", base_r, roff), b.inputs["Roughness"])
    h = _math(nt, "ADD", _math(nt, "MULTIPLY", bh, 0.3), _math(nt, "MULTIPLY", speck, 0.1))
    h = _math(nt, "SUBTRACT", h, _math(nt, "ADD", _math(nt, "MULTIPLY", joint, 0.6), _math(nt, "MULTIPLY", chips, 0.6)))
    nt.links.new(_bump(nt, h, 0.45, 0.015, bevn), b.inputs["Normal"])


# ----------------------------------------------------------------------------------- tar roof
def roof_v2(m, name):
    nt, out = _nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    rnd = K._objrand(nt)
    p = _vadd(nt, pos, _math(nt, "MULTIPLY", rnd, 71.0))
    micro = _noise(nt, p, 40.0, 8.0, 0.7)
    midn = _noise(nt, p, 1.1, 5.0, 0.6)
    mac = _noise(nt, p, 0.12, 3.0, 0.5)
    # tar-paper strips and laps
    seam = nt.nodes.new("ShaderNodeTexBrick")
    nt.links.new(p, seam.inputs["Vector"])
    seam.inputs["Brick Width"].default_value = 6.0
    seam.inputs["Row Height"].default_value = 0.9
    seam.inputs["Mortar Size"].default_value = 0.03
    seam.inputs["Mortar Smooth"].default_value = 0.7
    sepp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(p, sepp.inputs[0])
    xy = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sepp.outputs[0], xy.inputs[0])
    nt.links.new(sepp.outputs[1], xy.inputs[1])
    base = _ramp(nt, micro, [(0.2, srgb("#232120")), (0.55, srgb("#3b3733")), (0.8, srgb("#56504a"))])
    base = _hsv(nt, base, 0.5, 1.0, _math(nt, "ADD", 0.7, _math(nt, "MULTIPLY", mac, 0.7)))
    # patched sheets: newer black tar and older chalky grey
    cell = _cells(nt, xy.outputs[0], 2.6, 1.8)
    newp = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", cell, 0.82), _math(nt, "GREATER_THAN", mac, 0.4))
    oldp = _math(nt, "LESS_THAN", cell, 0.1)
    base = _mix(nt, _math(nt, "MULTIPLY", newp, 0.85), base, srgb("#141414"))
    base = _mix(nt, _math(nt, "MULTIPLY", oldp, 0.6), base, srgb("#6a645b"))
    base = _mix(nt, _math(nt, "MULTIPLY", seam.outputs["Fac"], 0.65), base, srgb("#121111"))
    # puddles (soft-edged) with chalky ponding-stain rings where water used to stand
    pud_n = _noise(nt, p, 0.45, 4.0, 0.55)
    puddle = _smooth(nt, pud_n, 0.53, 0.6)
    ring = _math(nt, "MULTIPLY", _smooth(nt, pud_n, 0.46, 0.5), _math(nt, "SUBTRACT", 1.0, _smooth(nt, pud_n, 0.5, 0.53)))
    base = _mix(nt, _math(nt, "MULTIPLY", ring, 0.55), base, srgb("#7a7268"))
    # debris specks (grit, leaves, butts)
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 4.0
    nt.links.new(p, vor.inputs["Vector"])
    deb = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", vor.outputs["Distance"], 0.06), _math(nt, "GREATER_THAN", midn, 0.5))
    base = _mix(nt, deb, base, _ramp(nt, vor.outputs["Color"] if False else midn,
                                     [(0.4, srgb("#4a3a28")), (0.7, srgb("#8a8270"))]))
    col = _mix(nt, _math(nt, "MULTIPLY", puddle, 0.35), base, srgb("#0d0d0f"))
    b = _bsdf(nt, out, rough=0.7)
    nt.links.new(col, b.inputs["Base Color"])
    # roughness: dry tar varies; new patches glossier; puddles glossy but broken by grit & ripples
    dry = _math(nt, "ADD", 0.38, _math(nt, "ADD", _math(nt, "MULTIPLY", micro, 0.3), _math(nt, "MULTIPLY", midn, 0.2)))
    dry = _math(nt, "SUBTRACT", dry, _math(nt, "MULTIPLY", newp, 0.18))
    wet = _math(nt, "ADD", 0.02, _math(nt, "MULTIPLY", _smooth(nt, micro, 0.5, 0.8), 0.14))
    nt.links.new(_mix_f(nt, puddle, dry, wet), b.inputs["Roughness"])
    h = _math(nt, "SUBTRACT", _math(nt, "ADD", micro, _math(nt, "MULTIPLY", midn, 0.6)),
              _math(nt, "MULTIPLY", seam.outputs["Fac"], 0.9))
    h = _math(nt, "ADD", h, _math(nt, "MULTIPLY", deb, 0.6))
    h = _mix_f(nt, puddle, h, _math(nt, "MULTIPLY", _noise(nt, p, 6.0, 2.0, 0.5), 0.08))
    nt.links.new(_bump(nt, h, 0.5, 0.02), b.inputs["Normal"])


# ----------------------------------------------------------------------------------- street
def street_v2(m, name):
    nt, out = _nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(pos, sep.inputs[0])
    micro = _noise(nt, pos, 30.0, 8.0, 0.7)
    midn = _noise(nt, pos, 0.8, 5.0, 0.6)
    mac = _noise(nt, pos, 0.05, 3.0, 0.5)
    base = _ramp(nt, micro, [(0.25, srgb("#18181a")), (0.6, srgb("#2b292b")), (0.85, srgb("#3d3a38"))])
    base = _hsv(nt, base, 0.5, 1.0, _math(nt, "ADD", 0.75, _math(nt, "MULTIPLY", mac, 0.6)))
    xy = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs[0], xy.inputs[0])
    nt.links.new(sep.outputs[1], xy.inputs[1])
    # asphalt repair patches
    cell = _cells(nt, xy.outputs[0], 3.2, 4.5)
    patch = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", cell, 0.8), _math(nt, "GREATER_THAN", midn, 0.42))
    base = _mix(nt, _math(nt, "MULTIPLY", patch, 0.8), base, srgb("#0f0f10"))
    # cracks
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 0.9
    nt.links.new(pos, vor.inputs["Vector"])
    crack = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", vor.outputs["Distance"], 0.01), _math(nt, "GREATER_THAN", midn, 0.5))
    base = _mix(nt, crack, base, srgb("#050505"))
    # oil drips down the lane centres + worn lighter wheel tracks (lanes run along y)
    lane = _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "FRACT", _math(nt, "DIVIDE", sep.outputs[0], 2.6)), 0.5))
    oil = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", lane, 0.12), _smooth(nt, _noise(nt, _scale_vec(nt, pos, 1.0, 0.3, 1.0), 1.5, 3.0, 0.5), 0.5, 0.65))
    base = _mix(nt, _math(nt, "MULTIPLY", oil, 0.7), base, srgb("#060607"))
    track = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", lane, 0.3), 0.25)
    base = _hsv(nt, base, 0.5, 1.0, _math(nt, "ADD", 1.0, track))
    pud_n = _noise(nt, pos, 0.18, 4.0, 0.55)
    puddle = _smooth(nt, pud_n, 0.5, 0.58)
    col = _mix(nt, _math(nt, "MULTIPLY", puddle, 0.4), base, srgb("#08080a"))
    b = _bsdf(nt, out, rough=0.4)
    nt.links.new(col, b.inputs["Base Color"])
    dry = _math(nt, "ADD", 0.14, _math(nt, "ADD", _math(nt, "MULTIPLY", micro, 0.25), _math(nt, "MULTIPLY", midn, 0.2)))
    dry = _math(nt, "SUBTRACT", dry, _math(nt, "MULTIPLY", oil, 0.12))
    wet = _math(nt, "ADD", 0.02, _math(nt, "MULTIPLY", _smooth(nt, micro, 0.55, 0.8), 0.1))
    nt.links.new(_mix_f(nt, puddle, dry, wet), b.inputs["Roughness"])
    h = _math(nt, "SUBTRACT", micro, _math(nt, "ADD", _math(nt, "MULTIPLY", crack, 1.5), _math(nt, "MULTIPLY", patch, 0.3)))
    h = _mix_f(nt, puddle, h, 0.3)
    nt.links.new(_bump(nt, h, 0.25, 0.02), b.inputs["Normal"])


# ----------------------------------------------------------------------------------- metals, paint
def painted_metal(paint, rough=0.5, metal=0.2, rust_amt=0.5, flake=0.4):
    """Painted / bare metal with rust blooms, run-down rust streaks and flaking paint."""
    def f(m, name):
        nt, out = _nodes(m)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        pos = geo.outputs["Position"]
        rnd = K._objrand(nt)
        p = _vadd(nt, pos, _math(nt, "MULTIPLY", rnd, 19.0))
        n1 = _noise(nt, p, 3.0, 6.0, 0.65)
        n2 = _noise(nt, p, 14.0, 4.0, 0.6)
        streak = _noise(nt, _scale_vec(nt, p, 4.0, 4.0, 0.25), 2.0, 4.0, 0.6)
        base = _hsv(nt, srgb(paint) if isinstance(paint, str) else paint, 0.5, 1.0,
                    _math(nt, "ADD", 0.75, _math(nt, "MULTIPLY", n1, 0.5)))
        rust = _math(nt, "MULTIPLY", _math(nt, "MAXIMUM", _smooth(nt, n1, 0.55, 0.7), _smooth(nt, streak, 0.6, 0.72)), rust_amt)
        rcol = _ramp(nt, n2, [(0.3, srgb("#3b1c10")), (0.7, srgb("#7a3a1c")), (0.9, srgb("#9a5a2c"))])
        fl = _math(nt, "MULTIPLY", _smooth(nt, n2, 0.62, 0.66), flake)
        col = _mix(nt, rust, base, rcol)
        col = _mix(nt, fl, col, srgb("#2a2826"))
        b = _bsdf(nt, out, rough=rough, metal=metal)
        nt.links.new(col, b.inputs["Base Color"])
        nt.links.new(_math(nt, "ADD", rough, _math(nt, "ADD", _math(nt, "MULTIPLY", rust, 0.4), _math(nt, "MULTIPLY", n2, 0.15))),
                     b.inputs["Roughness"])
        nt.links.new(_math(nt, "MULTIPLY", metal, _math(nt, "SUBTRACT", 1.0, rust)), b.inputs["Metallic"])
        nt.links.new(_bump(nt, _math(nt, "ADD", _math(nt, "MULTIPLY", rust, 0.6), _math(nt, "MULTIPLY", fl, 0.5)), 0.4, 0.01),
                     b.inputs["Normal"])
    return f


def patina(base_a, base_b, rough=0.45, metal=0.4):
    """Copper / bronze: verdigris running down in streaks over darker metal."""
    def f(m, name):
        nt, out = _nodes(m)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        pos = geo.outputs["Position"]
        streak = _noise(nt, _scale_vec(nt, pos, 3.0, 3.0, 0.2), 2.0, 5.0, 0.6)
        n = _noise(nt, pos, 4.0, 6.0, 0.6)
        t = _math(nt, "MULTIPLY", _math(nt, "ADD", streak, _math(nt, "MULTIPLY", n, 0.5)), 0.7)
        col = _ramp(nt, t, [(0.3, srgb(base_a)), (0.55, srgb(base_b)), (0.75, srgb("#a8c8b4"))])
        b = _bsdf(nt, out, rough=rough, metal=metal)
        nt.links.new(col, b.inputs["Base Color"])
        nt.links.new(_math(nt, "ADD", rough - 0.1, _math(nt, "MULTIPLY", t, 0.4)), b.inputs["Roughness"])
        nt.links.new(_math(nt, "MULTIPLY", metal, _math(nt, "SUBTRACT", 1.0, t)), b.inputs["Metallic"])
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.inputs["Radius"].default_value = 0.03
        nt.links.new(_bump(nt, n, 0.3, 0.01, bev.outputs[0]), b.inputs["Normal"])
    return f


def ghost_paint(hexcol):
    """Faded painted advert: semi-transparent over the wall, peeling, washed out, brick showing through."""
    def f(m, name):
        nt, out = _nodes(m)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        pos = geo.outputs["Position"]
        n = _noise(nt, pos, 2.5, 6.0, 0.65)
        wash = _noise(nt, _scale_vec(nt, pos, 2.0, 2.0, 0.15), 1.5, 4.0, 0.6)
        peel = _smooth(nt, n, 0.38, 0.62)
        alpha = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", peel, _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", wash, 0.5))), 0.88)
        b = nt.nodes.new("ShaderNodeBsdfPrincipled")
        b.inputs["Base Color"].default_value = srgb(hexcol)
        b.inputs["Roughness"].default_value = 0.9
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(alpha, mx.inputs[0])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(b.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return f


def wood_boards(m, name):
    nt, out = _nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    rnd = K._objrand(nt)
    grain = _noise(nt, _scale_vec(nt, pos, 8.0, 8.0, 0.6), 3.0, 6.0, 0.6)
    n = _noise(nt, pos, 2.0, 4.0, 0.6)
    col = _ramp(nt, _math(nt, "ADD", _math(nt, "MULTIPLY", grain, 0.6), _math(nt, "MULTIPLY", n, 0.4)),
                [(0.3, srgb("#2c241c")), (0.6, srgb("#5a4a38")), (0.85, srgb("#7c7060"))])
    b = _bsdf(nt, out, rough=0.85)
    nt.links.new(col, b.inputs["Base Color"])
    nt.links.new(_bump(nt, grain, 0.4, 0.01), b.inputs["Normal"])


K.BUILDERS.update({
    "brick": brick_v2, "brick_dark": brick_v2, "brick_bright": brick_v2, "brick_patch": brick_v2,
    "stone": stone_v2, "stone_cream": stone_v2, "terra_teal": stone_v2, "sandstone": stone_v2, "stucco": stone_v2,
    "roof": roof_v2, "street": street_v2,
    "iron": painted_metal("#17181b", 0.5, 0.5, rust_amt=0.6, flake=0.2),
    "sheet": painted_metal("#22252b", 0.42, 0.45, rust_amt=0.45, flake=0.3),
    "rust": painted_metal("#4a2414", 0.8, 0.1, rust_amt=0.9, flake=0.0),
    "frame_green": painted_metal("#2c4636", 0.55, 0.1, rust_amt=0.25, flake=0.5),
    "frame_cream": painted_metal("#c9bd9c", 0.6, 0.05, rust_amt=0.15, flake=0.6),
    "frame_red": painted_metal("#5a221c", 0.55, 0.1, rust_amt=0.2, flake=0.5),
    "frame_white": painted_metal("#d6d1c4", 0.6, 0.05, rust_amt=0.15, flake=0.7),
    "copper": patina("#4a3020", "#3f7a6a", 0.5, 0.5),
    "bronze": patina("#5a3e22", "#8a6238", 0.42, 0.6),
    "ghost_cream": ghost_paint("#d8ccb0"), "ghost_red": ghost_paint("#8a3a2c"),
    "ghost_ochre": ghost_paint("#b8873e"), "ghost_teal": ghost_paint("#4f7a74"),
    "boards": wood_boards, "wood": wood_boards,
    "void": K._plain_factory(srgb("#040404"), 1.0),
})
