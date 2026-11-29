"""Weathering layers shared by the kit's materials: multi-scale noise, rain/rust streaks,
edge wear, scratches, patched panels, peeling paint and wordless decals.

All helpers take an NT (shader-node helper) and return float sockets in 0..1 so materials can
mix them freely. Object coordinates double as world coordinates (kit meshes sit at the
origin), so neighbouring buildings never share the same noise; Object Info > Random shifts the
pattern and tint per object on top.
"""
from kit_core import col


def smooth(t, x, a, b):
    """Smoothstep remap of x from [a, b] to [0, 1]."""
    n = t.n("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
    t._in(n, 0, x)
    n.inputs[1].default_value = a
    n.inputs[2].default_value = b
    n.inputs[3].default_value = 0.0
    n.inputs[4].default_value = 1.0
    return n.outputs[0]


def layers(t):
    """Macro (building-scale), mid (panel-scale) and micro (grain) noise, plus vertical streaks."""
    co = t.texco()["Object"]
    orand = t.objinfo()["Random"]
    shift = t.comb(t.math("MULTIPLY", orand, 37.0), t.math("MULTIPLY", orand, 11.0), 0.0)
    co = t.vmath("ADD", co, shift)
    x, y, z = t.sep(co)
    macro = t.noise(co, 0.045, 3, 0.55)[0]
    mid = t.noise(co, 0.6, 5, 0.6)[0]
    micro = t.noise(co, 16.0, 3, 0.65)[0]
    # rain streaks: noise squashed vertically, so features run down the facade
    st = t.noise(t.comb(t.math("MULTIPLY", t.math("ADD", x, y), 1.4), t.math("MULTIPLY", y, 0.2), t.math("MULTIPLY", z, 0.045)), 2.2, 5, 0.6)[0]
    streak = t.math("MULTIPLY", smooth(t, st, 0.5, 0.72), smooth(t, macro, 0.3, 0.6))
    return {"co": co, "x": x, "y": y, "z": z, "macro": macro, "mid": mid, "micro": micro,
            "streak": streak, "orand": orand}


def edge_mask(t, radius=0.06, width=0.04):
    """Convex/concave edge detector from the Cycles Bevel node (works on low-poly kit meshes)."""
    bev = t.n("ShaderNodeBevel")
    bev.samples = 6
    bev.inputs["Radius"].default_value = radius
    geo = t.n("ShaderNodeNewGeometry")
    d = t.vmath("DOT_PRODUCT", bev.outputs[0], geo.outputs["Normal"])
    return smooth(t, t.math("SUBTRACT", 1.0, d), 0.002, width)


def scratches(t, L, density=1.0):
    """Thin squiggly scratch lines: narrow contour bands of a stretched noise."""
    n = t.noise(t.comb(t.math("MULTIPLY", L["x"], 0.6), t.math("MULTIPLY", L["y"], 0.6), t.math("MULTIPLY", L["z"], 7.0)), 3.5, 2, 0.5)[0]
    line = t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", n, 0.5)), 0.006 * density)
    return t.math("MULTIPLY", line, smooth(t, L["mid"], 0.45, 0.7))


def cracks(t, L):
    n = t.noise(L["co"], 1.6, 6, 0.65)[0]
    return t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", n, 0.5)), 0.004)


def panel_cells(t, u, v, pw, ph, orand):
    """Per-panel random value on a UV-aligned grid + in-panel local coords."""
    cu = t.math("FLOOR", t.math("DIVIDE", u, pw))
    cv = t.math("FLOOR", t.math("DIVIDE", v, ph))
    fu = t.math("FRACT", t.math("DIVIDE", u, pw))
    fv = t.math("FRACT", t.math("DIVIDE", v, ph))
    wn = t.white(t.comb(cu, cv, t.math("MULTIPLY", orand, 71.0)))
    return wn[0], wn[1], fu, fv


def decal(t, fu, fv, rnd, rnd_col):
    """Wordless decal inside a panel: hazard stripes, a gear-colour bar block, or a ring badge.
    Returns (mask, colour)."""
    inside = t.math("MULTIPLY",
                    t.math("MULTIPLY", t.math("GREATER_THAN", fu, 0.22), t.math("LESS_THAN", fu, 0.78)),
                    t.math("MULTIPLY", t.math("GREATER_THAN", fv, 0.38), t.math("LESS_THAN", fv, 0.62)))
    on = t.math("GREATER_THAN", rnd, 0.93)
    mask = t.math("MULTIPLY", inside, on)
    stripes = t.math("LESS_THAN", t.math("FRACT", t.math("MULTIPLY", t.math("ADD", fu, fv), 7.0)), 0.5)
    hz = t.mix(stripes, (0.012, 0.012, 0.012, 1), col("drift"))
    r = t.sep(rnd_col)[0]
    bars = t.ramp(t.math("FRACT", t.math("MULTIPLY", fu, 1.0)), [(0.0, col("still")), (0.25, col("drift")), (0.5, col("rush")), (0.75, col("redline"))], "CONSTANT")
    c = t.mix(t.math("GREATER_THAN", r, 0.5), hz, bars)
    # fade/peel the decal itself
    return mask, c
