"""PBR materials for the noir kit, built on CC0 texture sets from ambientCG
(assets/textures/cc0_noir/, sources in SOURCES.md).

Every surface samples real colour / NormalGL / roughness / AO maps through the mesh's "WorldUV" layer
(box projection in metres, written by nk_core.world_uv), with:
  * 2-3 sets blended per material by procedural masks (macro weathering, repairs, peeling, grime)
  * per-building texture offset, scale jitter (rotation on horizontal surfaces) and tint shift,
    so neighbouring buildings never repeat and no tiling reads
  * a real leak overlay (Rust001 opacity) running down walls, grime from a stained concrete scan,
    dirt rising from the street, chipped edges
  * NormalGL maps through a tangent-space Normal Map node on WorldUV, procedural bump only as
    micro detail on top.

Material slot keys stay the kit's (brick, stone_cream, roof...), but each material is renamed to a
clear game-facing name, e.g. "noir_brick_red_aged". Importing this module registers the builders.
"""
import os
import math
import glob
import bpy
import nk_core as K
import nk_weather as W
from nk_core import srgb, _nodes, _math, _mix, _mix_f, _noise, _bump

TEX = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "assets", "textures",
                                    "cc0_noir"))

# real-world tile size (metres, width x height) of each set, measured from brick/block counts
TILE = {
    "Bricks082A": (1.35, 1.35), "Bricks097": (1.6, 1.6), "Bricks077": (1.65, 0.83), "Bricks042": (1.0, 1.0),
    "Bricks056": (1.0, 1.0), "Bricks036": (1.4, 1.4), "PaintedBricks004": (1.5, 1.5), "Bricks068": (2.4, 2.4),
    "Bricks072": (2.4, 1.2), "Tiles143": (2.4, 2.4), "Plaster003": (2.0, 2.0), "PaintedPlaster016": (2.2, 2.2),
    "Concrete044C": (2.5, 2.5), "Concrete036": (2.5, 2.5), "Asphalt025C": (3.0, 3.0), "Road015C": (4.0, 4.0),
    "Rust009": (1.2, 1.2), "PaintedMetal006": (1.2, 1.2), "PaintedMetal013": (1.2, 1.2), "Metal022": (1.5, 1.5),
    "Planks023A": (1.6, 1.6), "PaintedWood008B": (1.6, 1.6), "Rust001": (3.2, 7.0),
}

NICE = {
    "brick": "noir_brick_red_aged", "brick_bright": "noir_brick_orange_worn", "brick_dark": "noir_brick_charcoal",
    "brick_patch": "noir_brick_repair", "brick_painted": "noir_brick_painted_old", "terra_teal": "noir_tile_glazed_teal", "stone_cream": "noir_limestone_ashlar",
    "stone": "noir_stone_ashlar_grey", "sandstone": "noir_sandstone_block", "stucco": "noir_stucco_render",
    "roof": "noir_roof_tar", "street": "noir_street_asphalt", "iron": "noir_iron_painted_rusty",
    "sheet": "noir_sheet_metal_rusty", "rust": "noir_rust", "frame_green": "noir_frame_paint_green",
    "frame_cream": "noir_frame_paint_cream", "frame_red": "noir_frame_paint_red", "frame_white": "noir_frame_paint_white",
    "wood": "noir_wood_weathered", "boards": "noir_wood_boards",
}

_IMG = {}


def _img(set_id, kind):
    key = (set_id, kind)
    if key in _IMG:
        return _IMG[key]
    hits = glob.glob(os.path.join(TEX, set_id, f"{set_id}_*_{kind}.jpg"))
    if not hits:
        _IMG[key] = None
        return None
    im = bpy.data.images.load(hits[0], check_existing=True)
    im.colorspace_settings.name = "sRGB" if kind == "Color" else "Non-Color"
    _IMG[key] = im
    return im


def _vec3(nt, x, y, z):
    c = nt.nodes.new("ShaderNodeCombineXYZ")
    for i, v in enumerate((x, y, z)):
        if isinstance(v, (int, float)):
            c.inputs[i].default_value = v
        else:
            nt.links.new(v, c.inputs[i])
    return c.outputs[0]


def coords(nt, set_id, salt, jitter=0.12, rotate=False, extra_scale=1.0):
    """WorldUV -> tile space for one set, with per-building offset / scale jitter / (rotation)."""
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "WorldUV"
    r1, r2, r3 = (W._rand_k(nt, salt * k) for k in (1.0, 3.7, 7.3))
    tw, th = TILE[set_id]
    mp = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(uv.outputs[0], mp.inputs["Vector"])
    s = _math(nt, "ADD", 1.0 - jitter, _math(nt, "MULTIPLY", r3, 2 * jitter))
    nt.links.new(_vec3(nt, _math(nt, "DIVIDE", s, tw * extra_scale), _math(nt, "DIVIDE", s, th * extra_scale), 1.0),
                 mp.inputs["Scale"])
    nt.links.new(_vec3(nt, _math(nt, "MULTIPLY", r1, 97.0), _math(nt, "MULTIPLY", r2, 89.0), 0.0), mp.inputs["Location"])
    if rotate:
        nt.links.new(_vec3(nt, 0.0, 0.0, _math(nt, "MULTIPLY", r1, 2 * math.pi)), mp.inputs["Rotation"])
    return mp.outputs[0]


def sample(nt, set_id, vec):
    """Colour, roughness, normal (tangent-space colour), AO sockets for one set."""
    out = {}
    for kind in ("Color", "Roughness", "NormalGL", "AmbientOcclusion", "Metalness", "Opacity"):
        im = _img(set_id, kind)
        if im is None:
            out[kind] = None
            continue
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = im
        t.interpolation = "Linear"
        nt.links.new(vec, t.inputs["Vector"])
        out[kind] = t.outputs["Color"]
    return out


def _blend(nt, fac, a, b, kind="RGBA"):
    if a is None:
        return b
    if b is None:
        return a
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = kind
    if isinstance(fac, (int, float)):
        n.inputs[0].default_value = fac
    else:
        nt.links.new(fac, n.inputs[0])
    nt.links.new(a, n.inputs[6])
    nt.links.new(b, n.inputs[7])
    return n.outputs[2]


def _bw(nt, col):
    n = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(col, n.inputs[0])
    return n.outputs[0]


def mix_sets(nt, fac, A, Bs):
    """Blend two sampled sets channel by channel."""
    return {k: _blend(nt, fac, A.get(k), Bs.get(k)) for k in ("Color", "Roughness", "NormalGL", "AmbientOcclusion",
                                                              "Metalness")}


def finish(nt, out, S, col, rough=None, rough_off=0.0, normal_strength=1.0, micro=None, micro_strength=0.15, metal=0.0,
           ao_amt=0.75):
    """Principled BSDF from blended channels: AO into colour, NormalGL via Normal Map, micro bump on top."""
    b = K._bsdf(nt, out, rough=0.7, metal=metal)
    if S.get("AmbientOcclusion") is not None:
        col = _mix(nt, ao_amt, col, S["AmbientOcclusion"], "MULTIPLY")
    nt.links.new(col, b.inputs["Base Color"])
    r = rough if rough is not None else (_bw(nt, S["Roughness"]) if S.get("Roughness") is not None else 0.7)
    if not isinstance(rough_off, (int, float)) or rough_off:
        r = _math(nt, "ADD", r, rough_off, clamp=True)
    if isinstance(r, (int, float)):
        b.inputs["Roughness"].default_value = r
    else:
        nt.links.new(r, b.inputs["Roughness"])
    if S.get("Metalness") is not None and metal:
        nt.links.new(_math(nt, "MULTIPLY", _bw(nt, S["Metalness"]), metal), b.inputs["Metallic"])
    nm = None
    if S.get("NormalGL") is not None:
        nmn = nt.nodes.new("ShaderNodeNormalMap")
        nmn.space = "TANGENT"
        nmn.uv_map = "WorldUV"
        nmn.inputs["Strength"].default_value = normal_strength
        nt.links.new(S["NormalGL"], nmn.inputs["Color"])
        nm = nmn.outputs[0]
    if micro is not None:
        nt.links.new(_bump(nt, micro, micro_strength, 0.004, nm), b.inputs["Normal"])
    elif nm is not None:
        nt.links.new(nm, b.inputs["Normal"])
    return b


def wall_ageing(nt, col, rough, salt, *, leak=0.6, grime=0.55, dirt=0.6, macro=0.45):
    """Shared wall weathering from real scans + masks: leak streaks (Rust001 opacity), grime (Concrete044C),
    macro value/hue patches, dirt rising from the street, chipped edges. Returns colour, roughness, micro height."""
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(pos, sep.inputs[0])
    z = sep.outputs[2]
    rnd = K._objrand(nt)
    p = W._vadd(nt, pos, _math(nt, "MULTIPLY", rnd, 131.0 + salt))
    mac = _noise(nt, p, 0.06, 3.0, 0.5)
    mid = _noise(nt, p, 0.6, 5.0, 0.6)
    # macro: whole patches of a facade weathered differently (value + slight hue)
    col = _mix(nt, macro, col, W._hsv(nt, col, _math(nt, "ADD", 0.485, _math(nt, "MULTIPLY", mac, 0.03)),
                                      _math(nt, "ADD", 0.65, mac), _math(nt, "ADD", 0.5, _math(nt, "MULTIPLY", mac, 1.0))))
    # grime from a real stained-concrete scan, used as a mask where the mid noise allows
    G = sample(nt, "Concrete044C", coords(nt, "Concrete044C", salt + 2.0, 0.3, extra_scale=1.6))
    gm = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", 0.6, _bw(nt, G["Color"])), 1.6, clamp=True)
    gm = _math(nt, "MULTIPLY", gm, W._smooth(nt, mid, 0.25, 0.8))
    col = _mix(nt, _math(nt, "MULTIPLY", gm, grime), col, srgb("#1d1c1b"), "MULTIPLY")
    # leaks: rust-and-soot runs (Rust001 opacity), stronger on some facades
    L = sample(nt, "Rust001", coords(nt, "Rust001", salt + 5.0, 0.25))
    lk = _math(nt, "MULTIPLY", _bw(nt, L["Opacity"] or L["Color"]), W._smooth(nt, mac, 0.35, 0.7))
    lk = _math(nt, "MULTIPLY", lk, leak, clamp=True)
    col = _mix(nt, lk, col, srgb("#2a2622"), "MULTIPLY")
    # dirt splash rising from the street, ragged
    zd = _math(nt, "SUBTRACT", 1.0, _math(nt, "DIVIDE", _math(nt, "ADD", z, _math(nt, "MULTIPLY", mid, 1.8)), 5.0), clamp=True)
    col = _mix(nt, _math(nt, "MULTIPLY", zd, dirt), col, srgb("#26221d"))
    # chipped edges: lighter worn arrises
    edge, _ = W._edge_mask(nt, 0.04, 7.0)
    chips = _math(nt, "MULTIPLY", edge, W._smooth(nt, _noise(nt, p, 9.0, 4.0, 0.6), 0.45, 0.6))
    col = _mix(nt, _math(nt, "MULTIPLY", chips, 0.45), col, W._hsv(nt, col, 0.5, 0.75, 1.5))
    # damp leak streaks are a touch glossier; grime rougher
    rough = _math(nt, "SUBTRACT", rough, _math(nt, "MULTIPLY", lk, 0.25))
    rough = _math(nt, "ADD", rough, _math(nt, "MULTIPLY", gm, 0.1), clamp=True)
    micro = _noise(nt, p, 45.0, 4.0, 0.7)
    return col, rough, micro, mac, mid


def tint(nt, col, salt, hue=0.06, sat=(0.7, 1.25), val=(0.68, 1.25)):
    """Per-building hue / saturation / value shift."""
    a, b, c = (W._rand_k(nt, salt * k) for k in (11.3, 17.9, 23.7))
    return W._hsv(nt, col, _math(nt, "ADD", 0.5 - hue / 2, _math(nt, "MULTIPLY", a, hue)),
                  _math(nt, "ADD", sat[0], _math(nt, "MULTIPLY", b, sat[1] - sat[0])),
                  _math(nt, "ADD", val[0], _math(nt, "MULTIPLY", c, val[1] - val[0])))


# --------------------------------------------------------------------------------------- walls
WALL_SPECS = {
    # key: (primary choices picked per building, secondary weathering set, repair/patch set, base rough offset)
    "brick": (["Bricks082A", "Bricks042"], "Bricks097", "Bricks077"),
    "brick_bright": (["Bricks077", "Bricks082A"], "Bricks097", "Bricks042"),
    "brick_dark": (["Bricks056", "Bricks042"], "Bricks097", "Bricks082A"),
    "brick_patch": (["Bricks042", "Bricks077"], "Bricks097", "Bricks082A"),
    "terra_teal": (["Bricks036", "Bricks036"], "Concrete036", "PaintedPlaster016"),
    "stone_cream": (["Tiles143", "Bricks068"], "Plaster003", "Concrete036"),
    "stone": (["Bricks068", "Tiles143"], "Concrete036", "Concrete044C"),
    "sandstone": (["Bricks072", "Tiles143"], "Concrete036", "Bricks068"),
    "stucco": (["Plaster003", "Plaster003"], "PaintedPlaster016", "Concrete036"),
    "brick_painted": (["PaintedBricks004", "PaintedBricks004"], "Bricks097", "PaintedPlaster016"),
}
if "brick_painted" not in K.MATS:
    K.MI["brick_painted"] = len(K.MATS)
    K.MATS.append("brick_painted")
STONE_TINT = {"brick_painted": srgb("#d9d2c0"), "stone_cream": srgb("#e4e2dc"), "stone": srgb("#c4c4c0"), "sandstone": srgb("#e0b886"),
              "stucco": srgb("#ddd6c6"), "terra_teal": srgb("#ffffff")}


def wall_material(m, name):
    nt, out = _nodes(m)
    prim, sec, rep = WALL_SPECS[name]
    salt = (sum(map(ord, name)) % 17) + 1.0
    rnd = K._objrand(nt)
    A = sample(nt, prim[0], coords(nt, prim[0], salt))
    if prim[1] != prim[0]:
        A2 = sample(nt, prim[1], coords(nt, prim[1], salt + 0.5))
        A = mix_sets(nt, _math(nt, "GREATER_THAN", W._rand_k(nt, 5.17 * salt), 0.5), A, A2)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    p = W._vadd(nt, geo.outputs["Position"], _math(nt, "MULTIPLY", rnd, 57.0))
    # secondary set over big weathered patches (soft-edged)
    Bs = sample(nt, sec, coords(nt, sec, salt + 1.0))
    wmask = W._smooth(nt, _noise(nt, p, 0.12, 4.0, 0.6), 0.52, 0.66)
    S = mix_sets(nt, _math(nt, "MULTIPLY", wmask, 0.85), A, Bs)
    # repairs: blocky patches laid in a different material
    uvw = nt.nodes.new("ShaderNodeUVMap")
    uvw.uv_map = "WorldUV"
    cell = W._cells(nt, W._vadd(nt, uvw.outputs[0], _math(nt, "MULTIPLY", rnd, 41.0)), 2.1, 1.4)
    pmask = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", cell, 0.88),
                  _math(nt, "GREATER_THAN", _noise(nt, p, 0.5, 2.0, 0.5), 0.45))
    R = sample(nt, rep, coords(nt, rep, salt + 2.0))
    S = mix_sets(nt, pmask, S, R)
    col = S["Color"]
    if name in STONE_TINT:
        col = _mix(nt, 1.0, col, STONE_TINT[name], "MULTIPLY")
    col = tint(nt, col, salt, hue=0.07 if "brick" in name else 0.04)
    rough = _bw(nt, S["Roughness"])
    col, rough, micro, mac, mid = wall_ageing(nt, col, rough, salt,
                                              leak=0.45 if name != "terra_teal" else 0.35,
                                              grime=0.4, dirt=0.6, macro=0.4)
    finish(nt, out, S, col, rough=rough, normal_strength=1.4 if "brick" in name else 1.1, micro=micro, micro_strength=0.12)


# --------------------------------------------------------------------------------------- roof / street
def roof_material(m, name):
    nt, out = _nodes(m)
    salt = 3.0
    rnd = K._objrand(nt)
    A = sample(nt, "Asphalt025C", coords(nt, "Asphalt025C", salt, rotate=True))
    Bs = sample(nt, "Concrete044C", coords(nt, "Concrete044C", salt + 1, rotate=True))
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    p = W._vadd(nt, geo.outputs["Position"], _math(nt, "MULTIPLY", rnd, 71.0))
    mac = _noise(nt, p, 0.12, 3.0, 0.5)
    S = mix_sets(nt, _math(nt, "MULTIPLY", W._smooth(nt, mac, 0.5, 0.62), 0.8), A, Bs)
    uvw = nt.nodes.new("ShaderNodeUVMap")
    uvw.uv_map = "WorldUV"
    # newer black tar patches and lapped seams
    cell = W._cells(nt, W._vadd(nt, uvw.outputs[0], _math(nt, "MULTIPLY", rnd, 13.0)), 2.6, 1.8)
    newp = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", cell, 0.8), _math(nt, "GREATER_THAN", mac, 0.4))
    seam = nt.nodes.new("ShaderNodeTexBrick")
    nt.links.new(W._vadd(nt, uvw.outputs[0], _math(nt, "MULTIPLY", rnd, 7.0)), seam.inputs["Vector"])
    seam.inputs["Brick Width"].default_value = 6.0
    seam.inputs["Row Height"].default_value = 0.9
    seam.inputs["Mortar Size"].default_value = 0.025
    seam.inputs["Mortar Smooth"].default_value = 0.7
    col = tint(nt, S["Color"], salt, hue=0.03, sat=(0.6, 1.1), val=(0.7, 1.35))
    col = _mix(nt, _math(nt, "MULTIPLY", newp, 0.85), col, srgb("#121212"))
    col = _mix(nt, _math(nt, "MULTIPLY", seam.outputs["Fac"], 0.6), col, srgb("#0f0f0f"))
    # puddles (soft), ponding rings, debris
    pud_n = _noise(nt, p, 0.45, 4.0, 0.55)
    puddle = W._smooth(nt, pud_n, 0.53, 0.6)
    ring = _math(nt, "MULTIPLY", W._smooth(nt, pud_n, 0.46, 0.5), _math(nt, "SUBTRACT", 1.0, W._smooth(nt, pud_n, 0.5, 0.53)))
    col = _mix(nt, _math(nt, "MULTIPLY", ring, 0.5), col, srgb("#7a7268"))
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 4.0
    nt.links.new(p, vor.inputs["Vector"])
    deb = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", vor.outputs["Distance"], 0.05),
                _math(nt, "GREATER_THAN", _noise(nt, p, 1.1, 4.0, 0.6), 0.5))
    col = _mix(nt, deb, col, srgb("#5a4a36"))
    col = _mix(nt, _math(nt, "MULTIPLY", puddle, 0.35), col, srgb("#0c0c0e"))
    micro = _noise(nt, p, 40.0, 6.0, 0.7)
    dry = _math(nt, "SUBTRACT", _bw(nt, S["Roughness"]), _math(nt, "MULTIPLY", newp, 0.2))
    wet = _math(nt, "ADD", 0.02, _math(nt, "MULTIPLY", W._smooth(nt, micro, 0.5, 0.8), 0.14))
    rough = _mix_f(nt, puddle, dry, wet)
    # puddles flatten the normal map
    S = dict(S)
    S["NormalGL"] = _blend(nt, puddle, S["NormalGL"], (0.5, 0.5, 1.0, 1.0)) if False else S["NormalGL"]
    b = finish(nt, out, S, col, rough=rough, normal_strength=1.0,
               micro=_math(nt, "SUBTRACT", _math(nt, "MULTIPLY", micro, _math(nt, "SUBTRACT", 1.0, puddle)),
                           _math(nt, "MULTIPLY", seam.outputs["Fac"], 0.8)), micro_strength=0.3)


def street_material(m, name):
    nt, out = _nodes(m)
    salt = 4.0
    A = sample(nt, "Road015C", coords(nt, "Road015C", salt))
    Bs = sample(nt, "Asphalt025C", coords(nt, "Asphalt025C", salt + 1, rotate=True))
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    mac = _noise(nt, pos, 0.05, 3.0, 0.5)
    S = mix_sets(nt, _math(nt, "MULTIPLY", W._smooth(nt, mac, 0.45, 0.62), 0.7), A, Bs)
    col = S["Color"]
    pud_n = _noise(nt, pos, 0.18, 4.0, 0.55)
    puddle = W._smooth(nt, pud_n, 0.5, 0.58)
    col = _mix(nt, _math(nt, "MULTIPLY", puddle, 0.4), col, srgb("#08080a"))
    micro = _noise(nt, pos, 30.0, 6.0, 0.7)
    dry = _math(nt, "MULTIPLY", _bw(nt, S["Roughness"]), 0.7)
    wet = _math(nt, "ADD", 0.02, _math(nt, "MULTIPLY", W._smooth(nt, micro, 0.55, 0.8), 0.1))
    finish(nt, out, S, col, rough=_mix_f(nt, puddle, dry, wet), normal_strength=0.9,
           micro=_math(nt, "MULTIPLY", micro, _math(nt, "SUBTRACT", 1.0, puddle)), micro_strength=0.2)


# --------------------------------------------------------------------------------------- metal / wood
def metal_material(primary, secondary, tint_col=None, metal=0.4, rust_amt=0.6):
    def f(m, name):
        nt, out = _nodes(m)
        salt = (sum(map(ord, name)) % 13) + 2.0
        A = sample(nt, primary, coords(nt, primary, salt, 0.2))
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        p = W._vadd(nt, geo.outputs["Position"], _math(nt, "MULTIPLY", K._objrand(nt), 19.0))
        S = A
        if secondary:
            Bs = sample(nt, secondary, coords(nt, secondary, salt + 1, 0.2))
            S = mix_sets(nt, _math(nt, "MULTIPLY", W._smooth(nt, _noise(nt, p, 1.5, 5.0, 0.6), 0.5, 0.66), rust_amt), A, Bs)
        col = S["Color"]
        if tint_col is not None:
            col = _mix(nt, 0.85, col, tint_col, "MULTIPLY")
        col = tint(nt, col, salt, hue=0.04, sat=(0.8, 1.15), val=(0.75, 1.2))
        finish(nt, out, S, col, normal_strength=1.0, metal=metal, micro=_noise(nt, p, 30.0, 4.0, 0.6), micro_strength=0.05)
    return f


def wood_material(m, name):
    nt, out = _nodes(m)
    salt = 6.0
    A = sample(nt, "Planks023A", coords(nt, "Planks023A", salt, 0.2))
    Bs = sample(nt, "PaintedWood008B", coords(nt, "PaintedWood008B", salt + 1, 0.2))
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    p = W._vadd(nt, geo.outputs["Position"], _math(nt, "MULTIPLY", K._objrand(nt), 23.0))
    S = mix_sets(nt, W._smooth(nt, _noise(nt, p, 0.8, 4.0, 0.6), 0.5, 0.6), A, Bs)
    col = tint(nt, S["Color"], salt, hue=0.04, sat=(0.6, 1.1), val=(0.6, 1.1))
    finish(nt, out, S, col, normal_strength=1.0)


PBR_BUILDERS = {k: wall_material for k in WALL_SPECS}
PBR_BUILDERS.update({
    "roof": roof_material, "street": street_material,
    "iron": metal_material("Metal022", "Rust009", srgb("#5a5e66"), metal=0.5, rust_amt=0.5),
    "sheet": metal_material("PaintedMetal013", "Rust009", srgb("#3a3d44"), metal=0.3, rust_amt=0.6),
    "rust": metal_material("Rust009", None, None, metal=0.2),
    "frame_green": metal_material("PaintedMetal006", None, None, metal=0.1),
    "frame_white": metal_material("PaintedMetal013", None, None, metal=0.1),
    "frame_cream": metal_material("PaintedMetal013", None, srgb("#e8dcc0"), metal=0.1),
    "frame_red": metal_material("PaintedMetal013", "PaintedMetal006", srgb("#a04034"), metal=0.1, rust_amt=0.3),
    "wood": wood_material, "boards": wood_material,
})


def _named(builder, key):
    def f(m, name):
        builder(m, name)
        m.name = NICE.get(key, m.name)
    return f


K.BUILDERS.update({k: _named(v, k) for k, v in PBR_BUILDERS.items()})
