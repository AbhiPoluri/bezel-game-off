"""Synthwave sky: world gradient, banded sun disc, stars, far retro grid, height fog."""
import math

import bpy
from mathutils import Vector

from kit_core import MB, NT, col, new_material


def world(sun_dir=(0, 1, 0.06), strength=1.0, star_density=1.0):
    """Deep violet zenith -> magenta -> hot orange at the horizon, brighter toward the sun azimuth."""
    w = bpy.data.worlds.new("synth_sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    t = NT(nt)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    d = t.texco()["Generated"]
    dn = t.vmath("NORMALIZE", d)
    _, _, z = t.sep(dn)
    sd = Vector(sun_dir).normalized()
    sdot = t.vmath("DOT_PRODUCT", dn, tuple(sd))
    glow = t.math("POWER", t.math("MAXIMUM", sdot, 0.0), 6.0)
    wide = t.math("POWER", t.math("MAXIMUM", sdot, 0.0), 1.5)
    zf = t.math("POWER", t.math("MAXIMUM", z, 0.0), 0.55)
    sky = t.ramp(zf, [
        (0.00, col("#ff3d86")),
        (0.10, col("#d81e8c")),
        (0.24, col("#8a1a8c")),
        (0.45, col("#3a0f66")),
        (0.75, col("#120632")),
        (1.00, col("#05021a")),
    ])
    sky = t.mix(t.math("MULTIPLY", glow, t.math("SUBTRACT", 1.0, t.math("MINIMUM", t.math("MULTIPLY", zf, 2.2), 1.0))), sky, col("#ff8a3c"))
    # long synthwave cloud streaks, under-lit near the sun
    cl = t.noise(t.comb(t.math("MULTIPLY", t.sep(dn)[0], 2.2), t.math("MULTIPLY", t.sep(dn)[1], 2.2), t.math("MULTIPLY", z, 38.0)), 2.2, 5, 0.55)
    band = t.math("MULTIPLY", t.math("GREATER_THAN", z, 0.03), t.math("LESS_THAN", z, 0.34))
    cmask = t.math("MULTIPLY", t.math("SUBTRACT", t.math("MULTIPLY", cl[0], 3.2), 1.55, clamp=True), band, clamp=True)
    ccol = t.mix(t.math("MINIMUM", t.math("MULTIPLY", wide, 1.6), 1.0), col("#2a0a3e"), col("#ff4fa0"))
    sky = t.mix(t.math("MULTIPLY", cmask, 0.85), sky, ccol)
    # stars, only high up and away from the sun glow
    vor = t.n("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 240.0
    t._in(vor, "Vector", dn)
    star = t.math("LESS_THAN", vor.outputs["Distance"], 0.045)
    vis = t.math("MULTIPLY", t.math("MULTIPLY", star, t.math("GREATER_THAN", z, 0.22)), t.math("SUBTRACT", 1.0, wide))
    brightness = t.math("ADD", t.math("MULTIPLY", vis, 2.5 * star_density), 1.0)
    below = t.math("LESS_THAN", z, 0.0)
    sky = t.mix(below, sky, col("#16051e"))
    bg = t.n("ShaderNodeBackground")
    t._in(bg, 0, sky)
    t._in(bg, 1, t.math("MULTIPLY", brightness, strength))
    nt.links.new(bg.outputs[0], out.inputs[0])
    return w


def sun_disc(center, radius, facing, bands=9, name="sun"):
    """Big low sun: yellow -> hot pink, horizontal band cuts thickening toward the bottom.

    Modeled as a disc mesh (radial fan) facing `facing`; cuts are alpha so the sky shows through.
    """
    center = Vector(center)
    f = Vector(facing).normalized()
    right = Vector((0, 0, 1)).cross(f).normalized()
    up = f.cross(right).normalized()
    mb = MB(name)
    m, t, out = new_material("sun_mat")
    gen = t.texco()["Generated"]
    _, gy, gz = t.sep(gen)
    # we build the disc in local (x=right, z=up) and map generated Z as height
    h = gz
    c = t.ramp(h, [(0.0, col("#ff1f8e")), (0.45, col("#ff5a5a")), (0.75, col("#ffb040")), (1.0, col("#fff27a"))])
    # cuts: in the lower 72%
    k = t.math("FRACT", t.math("MULTIPLY", h, bands * 1.0 / 0.72))
    gap = t.math("MULTIPLY", t.math("SUBTRACT", 0.72, h), 0.95)
    cut = t.math("MULTIPLY", t.math("LESS_THAN", h, 0.72), t.math("LESS_THAN", k, gap))
    e = t.n("ShaderNodeEmission")
    t._in(e, 0, c)
    t._in(e, 1, 9.0)
    tr = t.n("ShaderNodeBsdfTransparent")
    mx = t.n("ShaderNodeMixShader")
    t._in(mx, 0, cut)
    nt = t.nt
    nt.links.new(e.outputs[0], mx.inputs[1])
    nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    segs = 96
    ring = [center + (right * math.cos(2 * math.pi * i / segs) + up * math.sin(2 * math.pi * i / segs)) * radius for i in range(segs)]
    mb.face(ring[::-1] if f.dot(right.cross(up)) > 0 else ring, m)
    ob = mb.build()
    ob.visible_shadow = False
    try:
        ob.visible_diffuse = False
        ob.visible_glossy = True
    except AttributeError:
        pass
    return ob


def retro_grid(center, size, z=0.0, cell=40.0, color="magenta", fade_from=None, name="grid"):
    """Far emissive grid on a ground plane, fading with distance from fade_from."""
    m, t, out = new_material("grid_mat")
    co = t.texco()["Object"]
    x, y, _ = t.sep(co)
    gx = t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", t.math("FRACT", t.math("DIVIDE", x, cell)), 0.5)), 0.03)
    gy = t.math("LESS_THAN", t.math("ABSOLUTE", t.math("SUBTRACT", t.math("FRACT", t.math("DIVIDE", y, cell)), 0.5)), 0.03)
    g = t.math("SUBTRACT", 1.0, t.math("MULTIPLY", t.math("SUBTRACT", 1.0, gx), t.math("SUBTRACT", 1.0, gy)))
    b = t.n("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (0.004, 0.002, 0.008, 1)
    b.inputs["Roughness"].default_value = 0.12
    t._in(b, "Emission Color", col(color))
    t._in(b, "Emission Strength", t.math("MULTIPLY", g, 3.0))
    t.nt.links.new(b.outputs[0], out.inputs[0])
    mb = MB(name)
    cx, cy = center
    s = size / 2
    mb.face([(cx - s, cy - s, z), (cx + s, cy - s, z), (cx + s, cy + s, z), (cx - s, cy + s, z)], m)
    ob = mb.build()
    ob.location = (0, 0, 0)
    return ob


def fog_volume(bounds, density=0.012, height=60.0, tint="#ff4fb0", glow=0.0, name="fog"):
    """Height fog: denser near the ground, fading by `height`. Faint self-glow = city light in the haze."""
    (x0, y0, z0), (x1, y1, z1) = bounds
    m, t, out = new_material(name + "_mat")
    co = t.texco()["Object"]
    _, _, z = t.sep(co)
    # Object coords on a unit-cube-scaled object: rebuild world z from the bounds
    wz = t.math("ADD", z0, t.math("MULTIPLY", t.math("ADD", z, 1.0), (z1 - z0) / 2.0))
    fall = t.math("EXPONENT", t.math("DIVIDE", t.math("MULTIPLY", wz, -1.0), height))
    dens = t.math("MULTIPLY", t.math("ADD", fall, 0.08), density)
    v = t.n("ShaderNodeVolumePrincipled")
    t._in(v, "Density", dens)
    t._in(v, "Color", col(tint))
    if glow > 0:
        t._in(v, "Emission Color", col(tint))
        t._in(v, "Emission Strength", t.math("MULTIPLY", fall, glow))
    t.nt.links.new(v.outputs[0], out.inputs["Volume"])
    bpy.ops.mesh.primitive_cube_add(size=2, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    ob = bpy.context.object
    ob.name = name
    ob.scale = ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2)
    ob.data.materials.append(m)
    return ob
