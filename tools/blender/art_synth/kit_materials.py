"""Procedural materials for the synthwave kit (no downloaded textures; optional CC0 repo textures)."""
import os

import bpy

from kit_core import NT, col, new_material
import kit_wear as W
import kit_pbr as P
import colorsys

_CACHE = {}
NEON_GAIN = [1.0]  # per-shot emission gain for neon tubes
CC0 = os.path.join(os.path.dirname(__file__), "..", "..", "..", "assets", "textures", "cc0")


def cached(fn):
    def wrap(*a, **k):
        key = (fn.__name__, a, tuple(sorted(k.items())))
        if key not in _CACHE:
            _CACHE[key] = fn(*a, **k)
        return _CACHE[key]
    return wrap


def _bsdf(t, out, base, rough, metal=0.0, emit=None, emit_strength=None, normal=None, coat=None):
    b = t.n("ShaderNodeBsdfPrincipled")
    t._in(b, "Base Color", base)
    t._in(b, "Roughness", rough)
    t._in(b, "Metallic", metal)
    if emit is not None:
        t._in(b, "Emission Color", emit)
        t._in(b, "Emission Strength", 1.0 if emit_strength is None else emit_strength)
    if normal is not None:
        t._in(b, "Normal", normal)
    if coat is not None:
        t._in(b, "Coat Weight", coat)
        b.inputs["Coat Roughness"].default_value = 0.04
    t.nt.links.new(b.outputs[0], out.inputs[0])
    return b


SET_LUM = {"Asphalt031": 0.188, "Concrete034": 0.481, "Concrete046": 0.604, "Concrete047A": 0.247,
           "CorrugatedSteel005": 0.327, "Metal009": 0.297, "MetalPlates006": 0.065, "MetalPlates013": 0.09,
           "PaintedMetal004": 0.235, "PaintedMetal009": 0.216, "Plastic010": 0.381, "Rust009": 0.109,
           "Tiles038": 0.461, "Tiles133D": 0.464}
SET_HUE = {"PaintedMetal004": 0.0, "PaintedMetal009": 0.119}


def _lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _toned(t, tex, set_name, tone_rgb, keep=0.5):
    """Bring a (light) texture down to the kit's night tone while keeping its detail: half the
    result is the texture scaled to the tone's luminance, half is the tone hue carrying the
    texture's luminance pattern."""
    k = max(0.02, _lum(tone_rgb)) / SET_LUM[set_name]
    scaled = t.n("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    scaled.inputs[0].default_value = 1.0
    t._in(scaled, 6, tex)
    scaled.inputs[7].default_value = (k, k, k, 1)
    l = t.math("MULTIPLY", P.bw(t, tex), 1.0 / SET_LUM[set_name])
    hue = t.n("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    hue.inputs[0].default_value = 1.0
    hue.inputs[6].default_value = tuple(tone_rgb[:3]) + (1,)
    t._in(hue, 7, t.comb(l, l, l))
    return t.mix(1.0 - keep, scaled.outputs[2], hue.outputs[2])


def _paint_shift(t, tex, set_name, paint_hex, value=0.45):
    """Hue-shift a painted set to the building's paint colour (chips stay grey metal)."""
    r, g, b = [int(paint_hex.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    hs = t.n("ShaderNodeHueSaturation")
    hs.inputs["Hue"].default_value = (0.5 + h - SET_HUE[set_name]) % 1.0
    hs.inputs["Saturation"].default_value = max(0.25, s * 1.2)
    hs.inputs["Value"].default_value = max(0.12, v * value * 2.0)
    t._in(hs, "Color", tex)
    return hs.outputs[0]


@cached
def metal(tone="#1b1d26", rough=0.32, seams=True, name="metal", panel=(1.5, 1.75), rust=0.5, paint=None, decals=True):
    """synth_metal_*: PBR cladding. Painted -> PaintedMetal004/009 hue-shifted to `paint`;
    bare -> Metal009 (brushed, low rust) or MetalPlates013 (rusty plate). Rust009 bleeds in
    through streak + chip masks, Leaking006 drips hang from random panels, Scratches005 and
    edge wear expose bright metal, SurfaceImperfections003 breaks up roughness. Procedural
    panel seams set the per-building panel module; procedural bump is micro detail only."""
    kind = ("painted" if paint else ("brushed" if rust < 0.45 else "plate"))
    m, t, out = new_material(f"synth_metal_{kind}_{name}_{tone.lstrip('#')}_{paint.lstrip('#') if paint else 'bare'}_{panel[0]}x{panel[1]}_r{rust}")
    L = W.layers(t)
    tone_rgb = col(tone)
    if paint:
        set_name = "PaintedMetal009" if rust >= 0.75 else "PaintedMetal004"
        S = P.sample(t, set_name, 1.6)
        base = _paint_shift(t, S["color"], set_name, paint)
        met = S.get("metal", 0.2)
    else:
        set_name = "Metal009" if kind == "brushed" else "MetalPlates013"
        S = P.sample(t, set_name, 1.4 if kind == "brushed" else 2.2)
        base = _toned(t, S["color"], set_name, tone_rgb, keep=0.6)
        met = S.get("metal", 0.85)
    ncol = S["normal"]
    r = t.math("MULTIPLY", P.bw(t, S["rough"]), rough / 0.45)
    # rust layer
    if rust > 0:
        R = P.sample(t, "Rust009", 1.3, salt=3.0)
        rmask = t.math("MULTIPLY", L["streak"], rust * 1.5)
        if paint and "metal" in S:
            chips = P.bw(t, S["metal"])
            rmask = t.math("ADD", rmask, t.math("MULTIPLY", t.math("MULTIPLY", chips, W.smooth(t, L["macro"], 0.35, 0.6)), rust))
        rmask = t.math("MINIMUM", rmask, 1.0)
        rcol = _toned(t, R["color"], "Rust009", (0.09, 0.035, 0.014), keep=0.8)
        base = t.mix(rmask, base, rcol)
        r = t.math("ADD", t.math("MULTIPLY", t.math("SUBTRACT", 1.0, rmask), r), t.math("MULTIPLY", rmask, P.bw(t, R["rough"])))
        ncol = t.mix(rmask, ncol, R["normal"])
        met = t.math("MULTIPLY", met, t.math("SUBTRACT", 1.0, rmask))
    # grime: macro/mid darkening, then leak drips (dark, wetter)
    base = t.mix(t.math("MULTIPLY", W.smooth(t, L["mid"], 0.4, 0.8), 0.5), base, (0.012, 0.01, 0.009, 1))
    base = t.mix(t.math("MULTIPLY", W.smooth(t, L["macro"], 0.45, 0.75), 0.4), base, (0.01, 0.009, 0.008, 1))
    lk = P.leaks(t, cell=(panel[0] * 3, panel[1] * 4), chance=0.35 + 0.3 * rust)
    base = t.mix(t.math("MULTIPLY", lk, 0.8), base, (0.02, 0.012, 0.006, 1))
    r = t.math("SUBTRACT", r, t.math("MULTIPLY", lk, 0.25))
    # scratches + edge wear: bright bare metal
    sc = t.math("MULTIPLY", P.overlay(t, "Scratches005", 1.2, salt=5.0), W.smooth(t, L["mid"], 0.35, 0.65))
    ew = t.math("MULTIPLY", W.edge_mask(t), W.smooth(t, L["micro"], 0.35, 0.6))
    bare = t.math("MINIMUM", t.math("MAXIMUM", t.math("MULTIPLY", sc, 1.5), ew), 1.0)
    base = t.mix(bare, base, (0.3, 0.29, 0.28, 1))
    r = t.math("SUBTRACT", r, t.math("MULTIPLY", bare, 0.2))
    met = t.math("MAXIMUM", met, bare)
    # roughness break-up from smudges
    sm = P.overlay(t, "SurfaceImperfections003", 1.7, salt=7.0)
    r = t.math("ADD", r, t.math("MULTIPLY", sm, 0.25))
    height = t.math("MULTIPLY", L["micro"], 0.2)
    if seams:
        rnd, rnd_c, fu, fv = W.panel_cells(t, t.sep(t.uv())[0], t.sep(t.uv())[1], panel[0], panel[1], L["orand"])
        sx = t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", fu, 0.5)), 0.49)
        sy = t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", fv, 0.5)), 0.487)
        seam = t.math("MULTIPLY", sx, sy)
        patch = t.math("GREATER_THAN", rnd, 0.84)
        base = t.mix(t.math("MULTIPLY", patch, 0.6), base, t.mix(t.sep(rnd_c)[2], (0.02, 0.02, 0.022, 1), (0.05, 0.045, 0.04, 1)))
        base = t.mix(seam, (0.003, 0.003, 0.004, 1), base)
        height = t.math("ADD", height, seam)
        if decals:
            dm, dc = W.decal(t, fu, fv, rnd, rnd_c)
            dm = t.math("MULTIPLY", dm, t.math("SUBTRACT", 1.0, t.math("MAXIMUM", sc, W.smooth(t, L["mid"], 0.6, 0.62))))
            base = t.mix(dm, base, dc)
    if "ao" in S:
        aom = t.n("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        aom.inputs[0].default_value = 0.85
        t._in(aom, 6, base)
        t._in(aom, 7, S["ao"])
        base = aom.outputs[2]
    nrm = P.micro_bump(t, height, P.normal(t, ncol, 1.0), 0.3, 0.008)
    r = t.math("MAXIMUM", t.math("MINIMUM", r, 0.95), 0.05)
    _bsdf(t, out, base, r, met, normal=nrm)
    return m


@cached
def concrete(tone=0.09, wet=0.5, name="concrete", warm=0.0):
    """synth_concrete_*: Concrete034/046/047A (picked by tone) with Concrete-set blending,
    Leaking006 drips under every slab line, procedural patch repairs, cracks and damp patches."""
    sets = ["Concrete034", "Concrete046", "Concrete047A"]
    set_name = sets[int(tone * 1000) % 3]
    m, t, out = new_material(f"synth_concrete_{name}_{set_name}_{tone}_{warm}")
    L = W.layers(t)
    S = P.sample(t, set_name, 2.4)
    O = P.sample(t, sets[(sets.index(set_name) + 1) % 3], 3.1, salt=2.0, keys=("color", "normal", "rough"))
    mixm = W.smooth(t, L["macro"], 0.45, 0.65)
    c = t.mix(mixm, _toned(t, S["color"], set_name, (tone * (1 + 0.15 * warm), tone * 0.96, tone * (1.05 - 0.15 * warm)), 0.55),
              _toned(t, O["color"], sets[(sets.index(set_name) + 1) % 3], (tone * 1.1, tone * 1.05, tone), 0.55))
    ncol = t.mix(mixm, S["normal"], O["normal"])
    r = t.mix(mixm, S["rough"], O["rough"])
    r = P.bw(t, r)
    vor = t.n("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 0.35
    t._in(vor, "Vector", L["co"])
    patch = t.math("GREATER_THAN", t.sep(vor.outputs["Color"])[0], 0.86)
    c = t.mix(t.math("MULTIPLY", patch, 0.7), c, (tone * 1.6, tone * 1.55, tone * 1.5, 1))
    lk = P.leaks(t, cell=(3.0, 3.2), chance=0.55)
    c = t.mix(t.math("MULTIPLY", lk, 0.85), c, (tone * 0.2, tone * 0.18, tone * 0.16, 1))
    c = t.mix(t.math("MULTIPLY", W.smooth(t, L["mid"], 0.5, 0.8), 0.5), c, (tone * 0.4, tone * 0.36, tone * 0.33, 1))
    cr = W.cracks(t, L)
    c = t.mix(cr, c, (0.004, 0.004, 0.004, 1))
    if "ao" in S:
        aom = t.n("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        aom.inputs[0].default_value = 0.8
        t._in(aom, 6, c)
        t._in(aom, 7, S["ao"])
        c = aom.outputs[2]
    damp = t.math("MAXIMUM", t.math("MULTIPLY", lk, wet), t.math("MULTIPLY", W.smooth(t, L["macro"], 0.5, 0.65), wet * 0.6))
    r = t.math("SUBTRACT", r, t.math("MULTIPLY", damp, 0.45))
    nrm = P.micro_bump(t, t.math("SUBTRACT", t.math("MULTIPLY", L["micro"], 0.3), cr), P.normal(t, ncol, 1.0), 0.2, 0.01)
    _bsdf(t, out, c, t.math("MAXIMUM", r, 0.08), 0.0, normal=nrm)
    return m


@cached
def tiles(tone=0.08, broken=False, name="tiles"):
    """synth_tiles_*: grimy tiled cladding (Tiles038, or Tiles133D with missing tiles)."""
    set_name = "Tiles133D" if broken else "Tiles038"
    m, t, out = new_material(f"synth_tiles_{name}_{set_name}_{tone}")
    L = W.layers(t)
    S = P.sample(t, set_name, 1.8)
    c = _toned(t, S["color"], set_name, (tone, tone * 0.98, tone * 1.04), 0.6)
    lk = P.leaks(t, cell=(2.5, 3.1), chance=0.6)
    c = t.mix(t.math("MULTIPLY", lk, 0.85), c, (tone * 0.2, tone * 0.17, tone * 0.14, 1))
    c = t.mix(t.math("MULTIPLY", W.smooth(t, L["mid"], 0.45, 0.8), 0.55), c, (tone * 0.35, tone * 0.32, tone * 0.3, 1))
    r = t.math("SUBTRACT", P.bw(t, S["rough"]), t.math("MULTIPLY", lk, 0.3))
    nrm = P.micro_bump(t, t.math("MULTIPLY", L["micro"], 0.2), P.normal(t, S["normal"], 1.0), 0.15, 0.005)
    _bsdf(t, out, c, r, 0.0, normal=nrm)
    return m


@cached
def plastic(tone="#3a3c44", name="plastic"):
    """synth_plastic_*: Plastic010 housings, sun-faded and scuffed, smudged, with drips."""
    m, t, out = new_material(f"synth_plastic_{name}_{tone.lstrip('#')}")
    L = W.layers(t)
    S = P.sample(t, "Plastic010", 1.0)
    c = _toned(t, S["color"], "Plastic010", col(tone), 0.5)
    c = t.mix(t.math("MULTIPLY", W.smooth(t, L["macro"], 0.4, 0.7), 0.5), c, tuple(min(1, v * 1.8) for v in col(tone)[:3]) + (1,))
    lk = P.leaks(t, cell=(1.2, 1.4), chance=0.5)
    c = t.mix(t.math("MULTIPLY", lk, 0.7), c, (0.015, 0.01, 0.006, 1))
    sc = P.overlay(t, "Scratches005", 0.8, salt=4.0)
    c = t.mix(t.math("MULTIPLY", sc, 0.8), c, (0.2, 0.2, 0.2, 1))
    r = t.math("ADD", P.bw(t, S["rough"]), t.math("MULTIPLY", P.overlay(t, "SurfaceImperfections003", 0.9, salt=6.0), 0.3))
    nrm = P.micro_bump(t, t.math("MULTIPLY", L["micro"], 0.15), P.normal(t, S["normal"], 1.0), 0.1, 0.003)
    _bsdf(t, out, c, r, 0.0, normal=nrm)
    return m


@cached
def corrugated(tone="#5a5c62", rust=0.6, name="corrugated"):
    """synth_corrugated_*: CorrugatedSteel005 sheet with rust bleeding along the troughs."""
    m, t, out = new_material(f"synth_corrugated_{name}_{tone.lstrip('#')}_r{rust}")
    L = W.layers(t)
    S = P.sample(t, "CorrugatedSteel005", 1.5)
    R = P.sample(t, "Rust009", 1.2, salt=3.0, keys=("color", "normal", "rough"))
    c = _toned(t, S["color"], "CorrugatedSteel005", col(tone), 0.5)
    rmask = t.math("MINIMUM", t.math("MULTIPLY", t.math("ADD", L["streak"], t.math("MULTIPLY", W.smooth(t, L["mid"], 0.55, 0.75), 0.6)), rust * 1.4), 1.0)
    c = t.mix(rmask, c, _toned(t, R["color"], "Rust009", (0.09, 0.035, 0.014), 0.8))
    r = t.mix(rmask, S["rough"], R["rough"])
    ncol = t.mix(t.math("MULTIPLY", rmask, 0.5), S["normal"], R["normal"])
    met = t.math("MULTIPLY", P.bw(t, S["metal"]), t.math("SUBTRACT", 1.0, rmask))
    nrm = P.micro_bump(t, t.math("MULTIPLY", L["micro"], 0.2), P.normal(t, ncol, 1.0), 0.15, 0.005)
    _bsdf(t, out, c, P.bw(t, r), met, normal=nrm)
    return m


@cached
def wet_ground(tone=0.012, puddle=0.55, name="wet", seams=0.0):
    """synth_ground_*: Asphalt031 PBR, blended with Concrete047A for patching, in three wetness
    states (standing puddles = flattened normal + mirror roughness; damp; dry), oil stains,
    debris specks in and around puddles, cracks; optional membrane seams for roofs."""
    m, t, out = new_material(f"synth_ground_{name}_{tone}_{puddle}_{seams}")
    L = W.layers(t)
    S = P.sample(t, "Asphalt031", 1.6)
    O = P.sample(t, "Concrete047A", 2.6, salt=4.0, keys=("color", "normal", "rough"))
    pm = W.smooth(t, t.noise(L["co"], 0.08, 3, 0.5)[0], 0.58, 0.62)
    dry = t.mix(pm, _toned(t, S["color"], "Asphalt031", (tone * 2.2, tone * 2.1, tone * 2.4), 0.5),
                _toned(t, O["color"], "Concrete047A", (tone * 3.0, tone * 2.9, tone * 2.8), 0.5))
    rough_tex = P.bw(t, t.mix(pm, S["rough"], O["rough"]))
    ncol = t.mix(pm, S["normal"], O["normal"])
    co = L["co"]
    n1 = t.noise(co, 0.18, 4, 0.55)[0]
    lvl = t.math("ADD", n1, t.math("MULTIPLY", t.math("SUBTRACT", L["mid"], 0.5), 0.25))
    pud = W.smooth(t, lvl, puddle, puddle + 0.015)
    damp = W.smooth(t, lvl, puddle - 0.12, puddle - 0.02)
    oil = W.smooth(t, t.noise(co, 0.9, 2, 0.5)[0], 0.66, 0.72)
    dry = t.mix(t.math("MULTIPLY", oil, 0.8), dry, (tone * 0.3, tone * 0.25, tone * 0.35, 1))
    base = t.mix(damp, dry, (tone * 0.75, tone * 0.7, tone * 0.85, 1))
    base = t.mix(pud, base, (tone * 0.35, tone * 0.35, tone * 0.45, 1))
    rough = t.math("ADD", t.math("MULTIPLY", t.math("SUBTRACT", 1.0, damp), rough_tex), t.math("MULTIPLY", damp, t.math("ADD", 0.16, t.math("MULTIPLY", L["micro"], 0.2))))
    rough = t.math("ADD", t.math("MULTIPLY", t.math("SUBTRACT", 1.0, pud), rough), t.math("MULTIPLY", pud, 0.025))
    rough = t.math("SUBTRACT", rough, t.math("MULTIPLY", oil, 0.25))
    vor = t.n("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 9.0
    t._in(vor, "Vector", co)
    speck = t.math("MULTIPLY", t.math("LESS_THAN", vor.outputs["Distance"], 0.09), t.math("GREATER_THAN", t.sep(vor.outputs["Color"])[0], 0.55))
    speck = t.math("MULTIPLY", speck, t.math("MAXIMUM", pud, t.math("MULTIPLY", damp, 0.5)))
    base = t.mix(speck, base, t.mix(t.sep(vor.outputs["Color"])[1], (0.05, 0.03, 0.015, 1), (0.12, 0.1, 0.08, 1)))
    rough = t.math("MAXIMUM", rough, t.math("MULTIPLY", speck, 0.7))
    cr = W.cracks(t, L)
    base = t.mix(cr, base, (0.002, 0.002, 0.002, 1))
    height = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, pud), t.math("MULTIPLY", L["micro"], 0.4))
    height = t.math("ADD", t.math("SUBTRACT", height, cr), t.math("MULTIPLY", speck, 0.4))
    if seams > 0:
        x, y, _ = t.sep(t.texco()["Object"])
        sx = t.math("LESS_THAN", t.math("FRACT", t.math("DIVIDE", x, seams)), 0.012)
        sy = t.math("LESS_THAN", t.math("FRACT", t.math("DIVIDE", y, seams * 2.5)), 0.006)
        seam = t.math("MAXIMUM", sx, sy)
        base = t.mix(seam, base, (tone * 0.3, tone * 0.3, tone * 0.35, 1))
        height = t.math("ADD", height, t.math("MULTIPLY", seam, 0.6))
        patch = t.math("GREATER_THAN", t.white(t.comb(t.math("FLOOR", t.math("DIVIDE", x, seams)), t.math("FLOOR", t.math("DIVIDE", y, seams * 2.5)), 3.0))[0], 0.85)
        base = t.mix(t.math("MULTIPLY", patch, t.math("SUBTRACT", 1.0, pud)), base, (tone * 2.8, tone * 2.5, tone * 2.2, 1))
    # puddles flatten the texture normal (standing water is a mirror)
    nm = P.normal(t, ncol, 1.0)
    flat = t.n("ShaderNodeNewGeometry").outputs["Normal"]
    nmix = t.n("ShaderNodeMix", data_type="VECTOR")
    t._in(nmix, 0, pud)
    t._in(nmix, 4, nm)
    t._in(nmix, 5, flat)
    nrm = P.micro_bump(t, height, nmix.outputs[1], 0.2, 0.02)
    _bsdf(t, out, base, t.math("MAXIMUM", rough, 0.02), 0.0, normal=nrm)
    return m


@cached
def chevron_paint(color="drift"):
    """synth_paint_*: road/pad paint on Asphalt031 relief -- chipped, scuffed, faded."""
    m, t, out = new_material(f"synth_paint_{color}")
    L = W.layers(t)
    S = P.sample(t, "Asphalt031", 1.4, keys=("normal", "rough"))
    c = col(color)
    faded = tuple(min(1.0, v * 0.55 + 0.05) for v in c[:3]) + (1,)
    base = t.mix(W.smooth(t, L["macro"], 0.35, 0.7), c, faded)
    base = t.mix(t.math("MULTIPLY", W.smooth(t, L["mid"], 0.5, 0.8), 0.4), base, (0.05, 0.04, 0.03, 1))
    fine = t.noise(L["co"], 5.0, 4, 0.6)[0]
    chip = W.smooth(t, t.math("ADD", fine, t.math("MULTIPLY", L["micro"], 0.3)), 0.7, 0.72)
    scuff = t.math("MULTIPLY", P.overlay(t, "Scratches005", 0.6, salt=8.0), 2.0)
    gone = t.math("MINIMUM", t.math("MAXIMUM", chip, scuff), 1.0)
    base = t.mix(gone, base, (0.055, 0.055, 0.06, 1))
    rough = t.math("ADD", t.math("MULTIPLY", P.bw(t, S["rough"]), 0.6), 0.2)
    nrm = P.micro_bump(t, t.math("SUBTRACT", 1.0, gone), P.normal(t, S["normal"], 0.6), 0.3, 0.004)
    em = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, gone), 0.18)
    _bsdf(t, out, base, rough, 0.0, emit=c, emit_strength=em, normal=nrm)
    return m

@cached
def neon(color, strength=12.0):
    """Gas-tube neon: hot core, saturated rim (reads as a tube, not a flat bar)."""
    m, t, out = new_material(f"neon_{color}_{strength}")
    lw = t.n("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    c = col(color)
    core = tuple(min(1.0, v * 0.8 + 0.2) for v in c[:3]) + (1,)
    strength *= NEON_GAIN[0]
    rim = t.mix(lw.outputs["Facing"], core, c)
    s = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.math("MULTIPLY", lw.outputs["Facing"], 0.6)), strength)
    e = t.n("ShaderNodeEmission")
    t._in(e, 0, rim)
    t._in(e, 1, s)
    t.nt.links.new(e.outputs[0], out.inputs[0])
    return m


@cached
def emissive_flat(color, strength=4.0):
    m, t, out = new_material(f"emit_{color}_{strength}")
    e = t.n("ShaderNodeEmission")
    t._in(e, 0, col(color))
    t._in(e, 1, strength)
    t.nt.links.new(e.outputs[0], out.inputs[0])
    return m


@cached
def windows(cell_w=1.6, floor_h=3.5, lit=0.42, grime=0.0, strength=3.0, name="win", warm_bias=0.0):
    """Curtain-wall window shader, driven by world-scale UVs.

    Per cell: lit/dark (clustered by floor + object), colour temperature (warm, neutral, cool,
    plus rare magenta/cyan screens), blind height with slats, occasional silhouettes, mullions,
    spandrel band. Dark cells are reflective glass.
    """
    m, t, out = new_material(f"{name}_{cell_w}_{floor_h}_{lit}_{grime}_{strength}_{warm_bias}")
    uv = t.uv()
    u, v, _ = t.sep(uv)
    oi = t.objinfo()
    orand = oi["Random"]
    cu = t.math("FLOOR", t.math("DIVIDE", u, cell_w))
    cv = t.math("FLOOR", t.math("DIVIDE", v, floor_h))
    fu = t.math("FRACT", t.math("DIVIDE", u, cell_w))
    fv = t.math("FRACT", t.math("DIVIDE", v, floor_h))
    cell = t.comb(cu, cv, t.math("MULTIPLY", orand, 97.0))
    r_cell = t.white(cell, "3D")
    r_floor = t.white(t.comb(0.0, cv, t.math("MULTIPLY", orand, 53.0)), "3D")
    # suite = group of 3-6 cells along a floor that share lighting
    suite = t.white(t.comb(t.math("FLOOR", t.math("DIVIDE", cu, 4.0)), cv, t.math("MULTIPLY", orand, 31.0)), "3D")
    score = t.math("ADD", t.math("MULTIPLY", suite[0], 0.55), t.math("ADD", t.math("MULTIPLY", r_floor[0], 0.25), t.math("MULTIPLY", r_cell[0], 0.2)))
    is_lit = t.math("GREATER_THAN", score, 1.0 - lit)
    # colour temperature from the suite's colour output
    sc = t.sep(suite[1])
    hue_pick = t.math("ADD", sc[0], warm_bias)
    temp = t.ramp(hue_pick, [
        (0.0, (1.0, 0.42, 0.14, 1)),    # sodium/warm 2400K
        (0.30, (1.0, 0.62, 0.32, 1)),   # 3000K
        (0.55, (0.9, 0.62, 0.5, 1)),  # neutral, pushed warm-rose
        (0.75, (0.35, 0.62, 1.0, 1)),   # cool office
        (0.90, (1.0, 0.18, 0.62, 1)),   # magenta screen glow
        (0.96, (0.15, 0.95, 1.0, 1)),   # cyan screen glow
    ], "CONSTANT")
    # inner falloff: brighter near the ceiling, a hint of room depth
    room = t.math("ADD", 0.55, t.math("MULTIPLY", fv, 0.6))
    # blinds: drop to a random height, slatted
    rc = t.sep(r_cell[1])
    blind_h = t.math("ADD", 0.45, t.math("MULTIPLY", rc[1], 0.55))
    under_blind = t.math("LESS_THAN", fv, blind_h)
    slats = t.math("GREATER_THAN", t.math("SINE", t.math("MULTIPLY", fv, 70.0)), 0.2)
    blind_f = t.math("MAXIMUM", under_blind, t.math("MULTIPLY", slats, 0.35))
    # silhouettes (rare): body + head
    sil_on = t.math("GREATER_THAN", rc[2], 0.93)
    sx = t.math("ABSOLUTE", t.math("SUBTRACT", fu, t.math("ADD", 0.3, t.math("MULTIPLY", rc[0], 0.4))))
    body = t.math("MULTIPLY", t.math("LESS_THAN", sx, 0.09), t.math("LESS_THAN", fv, 0.52))
    head = t.math("LESS_THAN", t.vmath("LENGTH", t.comb(sx, t.math("MULTIPLY", t.math("SUBTRACT", fv, 0.6), 0.9), 0.0)), 0.055)
    sil = t.math("MULTIPLY", sil_on, t.math("MAXIMUM", body, head))
    # mullions & spandrel
    mull = t.math("MAXIMUM", t.math("LESS_THAN", fu, 0.05), t.math("GREATER_THAN", fu, 0.95))
    if cell_w > 1.4:  # split wide bays with a mid mullion
        mull = t.math("MAXIMUM", mull, t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", fu, 0.5)), 0.02))
    transom = t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", fv, 0.8)), 0.012)
    mull = t.math("MAXIMUM", mull, transom)
    spandrel = t.math("MAXIMUM", t.math("LESS_THAN", fv, 0.2), t.math("GREATER_THAN", fv, 0.96))
    frame = t.math("MAXIMUM", mull, spandrel)
    glass = t.math("SUBTRACT", 1.0, frame)
    light = t.math("MULTIPLY", t.math("MULTIPLY", is_lit, glass), t.math("MULTIPLY", blind_f, t.math("SUBTRACT", 1.0, sil)))
    # room contents: soft blotches (furniture, partitions, plants) + a darker low band
    inside = t.noise(t.comb(t.math("MULTIPLY", u, 2.2), t.math("MULTIPLY", v, 1.6), t.math("MULTIPLY", orand, 40.0)), 1.0, 3, 0.6)
    contents = t.math("ADD", 0.55, t.math("MULTIPLY", t.math("SUBTRACT", inside[0], 0.5), 0.8), clamp=True)
    low = t.math("MULTIPLY", t.math("LESS_THAN", fv, 0.42), t.math("GREATER_THAN", inside[0], 0.5))
    contents = t.math("MULTIPLY", contents, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", low, 0.6)))
    light = t.math("MULTIPLY", light, t.math("ADD", 0.45, t.math("MULTIPLY", contents, 0.65)))
    flick = t.math("ADD", 0.5, t.math("MULTIPLY", rc[0], 1.0))
    e_str = t.math("MULTIPLY", t.math("MULTIPLY", light, room), t.math("MULTIPLY", flick, strength))
    # grime on frames for the stacked blocks
    nz = t.noise(t.texco()["Object"], 0.5, 3, 0.6)
    frame_col = t.mix(t.math("MULTIPLY", nz[0], grime), (0.055, 0.055, 0.065, 1), (0.075, 0.058, 0.045, 1))
    WL = W.layers(t)
    # frames rust/grime from the streak layer; glass gets dirt bands at the sill, run-off
    # streaks and blotchy film, so panes neither glow nor reflect uniformly
    frame_col = t.mix(t.math("MULTIPLY", WL["streak"], 0.6 * (0.4 + grime)), frame_col, (0.09, 0.035, 0.015, 1))
    sill = t.math("MULTIPLY", W.smooth(t, fv, 0.42, 0.21), 1.0)
    film = t.math("ADD", t.math("MULTIPLY", W.smooth(t, WL["mid"], 0.4, 0.75), 0.6), t.math("MULTIPLY", sill, 0.5))
    film = t.math("ADD", film, t.math("MULTIPLY", WL["streak"], 0.5), clamp=True)
    film = t.math("ADD", film, t.math("MULTIPLY", P.overlay(t, "SurfaceImperfections003", 1.3, salt=9.0), 0.8), clamp=True)
    wl = P.leaks(t, cell=(cell_w * 2, floor_h * 2), chance=0.4 * (0.5 + grime), salt=2.0)
    frame_col = t.mix(t.math("MULTIPLY", wl, 0.8), frame_col, (0.02, 0.012, 0.006, 1))
    film = t.math("ADD", film, t.math("MULTIPLY", wl, 0.6), clamp=True)
    glass_c = t.mix(film, (0.012, 0.013, 0.02, 1), (0.05, 0.045, 0.04, 1))
    base = t.mix(frame, glass_c, frame_col)
    rough = t.math("ADD", t.math("MULTIPLY", frame, 0.35), t.math("ADD", 0.04, t.math("MULTIPLY", film, 0.35)))
    e_str = t.math("MULTIPLY", e_str, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", film, 0.45)))
    _bsdf(t, out, base, rough, t.math("ADD", t.math("MULTIPLY", frame, 0.25), 0.25), emit=temp, emit_strength=e_str)
    return m


@cached
def holo(pattern, color_a, color_b, strength=6.0):
    """Wordless emissive sign faces: 'chev' chevrons, 'bars' gear bars, 'ring' concentric, 'grid', 'wave'."""
    m, t, out = new_material(f"holo_{pattern}_{color_a}_{color_b}_{strength}")
    x, y, _ = t.sep(t.uv())
    if pattern == "chev":
        k = t.math("FRACT", t.math("MULTIPLY", t.math("ADD", y, t.math("ABSOLUTE", t.math("SUBTRACT", x, 0.5))), 5.0))
        mask = t.math("LESS_THAN", k, 0.45)
    elif pattern == "bars":
        k = t.math("FRACT", t.math("MULTIPLY", x, 4.0))
        mask = t.math("LESS_THAN", k, 0.7)
    elif pattern == "ring":
        d = t.vmath("LENGTH", t.comb(t.math("SUBTRACT", x, 0.5), t.math("SUBTRACT", y, 0.5), 0.0))
        mask = t.math("LESS_THAN", t.math("FRACT", t.math("MULTIPLY", d, 8.0)), 0.5)
    elif pattern == "grid":
        gx = t.math("LESS_THAN", t.math("FRACT", t.math("MULTIPLY", x, 10.0)), 0.12)
        gy = t.math("LESS_THAN", t.math("FRACT", t.math("MULTIPLY", y, 6.0)), 0.12)
        mask = t.math("MAXIMUM", gx, gy)
    else:  # wave
        s = t.math("SINE", t.math("ADD", t.math("MULTIPLY", x, 14.0), t.math("MULTIPLY", y, 3.0)))
        mask = t.math("GREATER_THAN", t.math("ADD", s, t.math("MULTIPLY", t.math("SUBTRACT", y, 0.5), 3.0)), 0.0)
    grad = t.mix(y, col(color_a), col(color_b))
    scan = t.math("ADD", 0.75, t.math("MULTIPLY", t.math("SINE", t.math("MULTIPLY", y, 260.0)), 0.25))
    s = t.math("MULTIPLY", t.math("ADD", t.math("MULTIPLY", mask, 0.85), 0.15), t.math("MULTIPLY", scan, strength))
    e = t.n("ShaderNodeEmission")
    t._in(e, 0, grad)
    t._in(e, 1, s)
    t.nt.links.new(e.outputs[0], out.inputs[0])
    return m


@cached
def glass_dark():
    m, t, out = new_material("glass_dark")
    _bsdf(t, out, (0.01, 0.012, 0.02, 1), 0.04, 0.9)
    return m


@cached
def water():
    """Harbour water: near-black mirror with horizontal ripples that smear reflections vertically."""
    m, t, out = new_material("water")
    co = t.texco()["Object"]
    x, y, z = t.sep(co)
    rip = t.noise(t.comb(t.math("MULTIPLY", x, 0.05), t.math("MULTIPLY", y, 1.2), 0.0), 3.0, 4, 0.6)
    bump = t.n("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.2
    t._in(bump, "Height", rip[0])
    _bsdf(t, out, (0.002, 0.002, 0.004, 1), 0.035, 0.0, normal=bump.outputs[0])
    return m
