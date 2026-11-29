"""PBR texture-set plumbing for the synthwave kit (ambientCG CC0 sets in assets/textures/cc0_synth).

* Every set is sampled on the kit's world-scale UVs (metres; u along the wall, v = height), so
  tangent-space NormalGL maps go through a Normal Map node with correct tangents.
* Anti-tiling: each map is sampled twice -- different scale, rotation and offset -- and the
  two samples are blended by a low-frequency noise mask. Per-object Random adds a further
  offset / rotation / scale, so neighbouring buildings never line up.
* Overlays (Leaking006 drips, Scratches005, SurfaceImperfections003) are placed per cell with
  random gating, never as a visible repeat.
"""
import math
import os

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "assets", "textures", "cc0_synth"))
MAPS = {"color": "Color", "normal": "NormalGL", "rough": "Roughness", "ao": "AmbientOcclusion",
        "metal": "Metalness", "opacity": "Opacity"}


def _path(set_name, key):
    return os.path.join(ROOT, set_name, f"{set_name}_1K-JPG_{MAPS[key]}.jpg")


def has(set_name, key):
    return os.path.exists(_path(set_name, key))


def image(set_name, key):
    p = _path(set_name, key)
    img = bpy.data.images.load(p, check_existing=True)
    if key != "color":
        img.colorspace_settings.name = "Non-Color"
    return img


def _tex(t, set_name, key, vec):
    node = t.n("ShaderNodeTexImage")
    node.image = image(set_name, key)
    node.interpolation = "Linear"
    t._in(node, "Vector", vec)
    return node.outputs["Color"]


def coords(t, scale, salt=0.0):
    """Two decorrelated UV vectors (A, B) for one set + the blend mask between them."""
    uv = t.uv()
    orand = t.objinfo()["Random"]
    # per-object offset / rotation / scale
    a = t.n("ShaderNodeMapping")
    t._in(a, "Vector", uv)
    t._in(a, "Location", t.comb(t.math("MULTIPLY", orand, 13.7 + salt), t.math("MULTIPLY", orand, 7.3 + salt), 0.0))
    t._in(a, "Rotation", t.comb(0.0, 0.0, t.math("MULTIPLY", t.math("FLOOR", t.math("MULTIPLY", orand, 4.0)), math.pi / 2)))
    s = 1.0 / scale
    t._in(a, "Scale", t.comb(t.math("MULTIPLY", t.math("ADD", 0.85, t.math("MULTIPLY", orand, 0.3)), s),
                             t.math("MULTIPLY", t.math("ADD", 0.85, t.math("MULTIPLY", orand, 0.3)), s), 1.0))
    b = t.n("ShaderNodeMapping")
    t._in(b, "Vector", uv)
    b.inputs["Location"].default_value = (0.37 + salt, 0.71, 0.0)
    b.inputs["Rotation"].default_value = (0.0, 0.0, 0.61)
    b.inputs["Scale"].default_value = (s * 0.73, s * 0.73, 1.0)
    n = t.noise(uv, 0.12, 3, 0.55)[0]
    n2 = t.n("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
    t._in(n2, 0, n)
    n2.inputs[1].default_value = 0.42
    n2.inputs[2].default_value = 0.58
    return a.outputs[0], b.outputs[0], n2.outputs[0]


def sample(t, set_name, scale, salt=0.0, keys=("color", "normal", "rough", "ao", "metal")):
    """Anti-tiled sample of a set. Returns {key: socket} for the maps that exist."""
    va, vb, mask = coords(t, scale, salt)
    out = {}
    for k in keys:
        if not has(set_name, k):
            continue
        ca = _tex(t, set_name, k, va)
        cb = _tex(t, set_name, k, vb)
        out[k] = t.mix(mask, ca, cb)
    return out


def bw(t, c):
    node = t.n("ShaderNodeRGBToBW")
    t._in(node, 0, c)
    return node.outputs[0]


def normal(t, ncol, strength=1.0):
    nm = t.n("ShaderNodeNormalMap")
    nm.space = "TANGENT"
    nm.uv_map = "UVMap"
    nm.inputs["Strength"].default_value = strength
    t._in(nm, "Color", ncol)
    return nm.outputs[0]


def micro_bump(t, height, n_in, strength=0.15, dist=0.005):
    b = t.n("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = dist
    t._in(b, "Height", height)
    t._in(b, "Normal", n_in)
    return b.outputs[0]


def leaks(t, cell=(4.0, 6.5), chance=0.45, salt=0.0):
    """Leaking006 drip decals hung from the top of random UV cells. Returns opacity (0..1)."""
    uv = t.uv()
    u, v, _ = t.sep(uv)
    orand = t.objinfo()["Random"]
    u = t.math("ADD", u, t.math("MULTIPLY", orand, 17.0 + salt))
    cu = t.math("FLOOR", t.math("DIVIDE", u, cell[0]))
    cv = t.math("FLOOR", t.math("DIVIDE", v, cell[1]))
    fu = t.math("FRACT", t.math("DIVIDE", u, cell[0]))
    fv = t.math("FRACT", t.math("DIVIDE", v, cell[1]))
    wn = t.white(t.comb(cu, cv, t.math("ADD", t.math("MULTIPLY", orand, 9.0), salt)))
    gate = t.math("LESS_THAN", wn[0], chance)
    # random horizontal jitter and stretch inside the cell
    jit = t.math("MULTIPLY", t.math("SUBTRACT", t.sep(wn[1])[0], 0.5), 0.5)
    lu = t.math("ADD", t.math("SUBTRACT", fu, jit), 0.0)
    lv = t.math("ADD", t.math("MULTIPLY", fv, 1.0), 0.0)
    op = _tex(t, "Leaking006", "opacity", t.comb(lu, lv, 0.0))
    inside = t.math("MULTIPLY", t.math("GREATER_THAN", lu, 0.0), t.math("LESS_THAN", lu, 1.0))
    return t.math("MULTIPLY", t.math("MULTIPLY", bw(t, op), gate), inside)


def overlay(t, set_name, scale, salt=0.0):
    """Single anti-tiled opacity overlay (scratches, smudges) as a 0..1 mask."""
    va, vb, mask = coords(t, scale, salt)
    a = _tex(t, set_name, "opacity", va)
    b = _tex(t, set_name, "opacity", vb)
    return bw(t, t.mix(mask, a, b))
