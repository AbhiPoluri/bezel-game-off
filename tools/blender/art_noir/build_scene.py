"""Bezel noir art direction: build the 1940s deco city with the kit and render concept frames.

Usage (headless):
  Blender -b -P tools/blender/art_noir/build_scene.py -- --frames 1,2,3 --scale 1.0 --samples 96 \
      --out qa/out/art_directions/noir
  --layout test   builds a small kit test (one of each building type) and renders frame 'test'.

Everything is generated from code; no external assets. Run one Blender at a time.
"""
import sys
import os
import math
import random
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import nk_core as K  # noqa: E402
import nk_weather  # noqa: E402,F401  (registers the weathered v2 materials)
import nk_pbr  # noqa: E402,F401  (CC0 PBR texture-set materials override the procedural ones)
import nk_building as B  # noqa: E402
import nk_props as P  # noqa: E402
import nk_signs as S  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"frames": "1,2,3", "scale": 0.5, "samples": 48, "out": "qa/out/art_directions/noir", "layout": "city",
         "seed": 1940}
    i = 0
    while i < len(argv):
        k = argv[i].lstrip("-")
        a[k] = argv[i + 1]
        i += 2
    a["scale"] = float(a["scale"])
    a["samples"] = int(a["samples"])
    a["seed"] = int(a["seed"])
    a["frames"] = [f for f in str(a["frames"]).split(",") if f]
    return a


ARGS = parse_args()

# ---------------------------------------------------------------------------------------------
# Scene, world, render, compositor
# ---------------------------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene
COLL = SC.collection


def setup_render():
    SC.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "METAL"
    cy = SC.cycles
    cy.device = "GPU"
    cy.samples = ARGS["samples"]
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    cy.max_bounces = 6
    cy.diffuse_bounces = 2
    cy.glossy_bounces = 3
    cy.transmission_bounces = 2
    cy.volume_bounces = 0
    cy.transparent_max_bounces = 4
    cy.sample_clamp_indirect = 4.0
    cy.sample_clamp_direct = 20.0
    cy.use_light_tree = True
    cy.use_auto_tile = True
    cy.tile_size = 1024
    SC.render.resolution_x = int(1920 * ARGS["scale"])
    SC.render.resolution_y = int(1080 * ARGS["scale"])
    SC.render.resolution_percentage = 100
    SC.render.image_settings.file_format = "PNG"
    SC.render.image_settings.color_depth = "8"
    vs = SC.view_settings
    try:
        vs.view_transform = "AgX"
        vs.look = "AgX - Medium High Contrast"
    except Exception as e:
        print("colour mgmt", e)
    vs.exposure = 0.45
    SC.view_layers[0].use_pass_mist = True


AMB = 3.5


def setup_world(haze_col=(0.11, 0.065, 0.05)):
    w = bpy.data.worlds.new("noir_sky")
    SC.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    z = sep.outputs[2]
    # sky gradient: amber city glow at horizon -> mauve -> deep navy
    zc = K._math(nt, "MAXIMUM", z, 0.0)
    g = K._math(nt, "POWER", zc, 0.45)
    sky = K._ramp(nt, g, [(0.0, K.srgb("#ffa252", 1.3)), (0.14, K.srgb("#e0763c", 0.85)), (0.3, K.srgb("#8a5060", 0.5)),
                          (0.55, K.srgb("#46426e", 0.36)), (0.8, K.srgb("#252a4c", 0.3)), (1.0, K.srgb("#141a33", 0.28))])
    # cloud layer projected onto a plane, lit warm from below near the horizon
    div = nt.nodes.new("ShaderNodeVectorMath")
    div.operation = "SCALE"
    nt.links.new(tc.outputs["Generated"], div.inputs[0])
    inv = K._math(nt, "DIVIDE", 1.0, K._math(nt, "MAXIMUM", z, 0.04))
    nt.links.new(inv, div.inputs["Scale"])
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.5, 1.4, 1.0)
    nt.links.new(div.outputs[0], mp.inputs["Vector"])
    cl = K._noise(nt, mp.outputs[0], 1.1, 6.0, 0.62)
    cmask = K._math(nt, "MULTIPLY", K._math(nt, "SUBTRACT", cl, 0.48, clamp=True), 3.2, clamp=True)
    fade = K._math(nt, "MULTIPLY", K._math(nt, "SUBTRACT", 1.0, K._math(nt, "MULTIPLY", g, 1.3), clamp=True),
                   K._math(nt, "MULTIPLY", K._math(nt, "SUBTRACT", g, 0.18), 5.0, clamp=True))
    cmask = K._math(nt, "MULTIPLY", cmask, fade)
    ccol = K._ramp(nt, g, [(0.0, K.srgb("#b8642e", 0.9)), (0.3, K.srgb("#5a3a48", 0.45)), (1.0, K.srgb("#1a1d2e", 0.3))])
    sky = K._mix(nt, cmask, sky, ccol)
    # moon: soft disc + halo
    mv = nt.nodes.new("ShaderNodeVectorMath")
    mv.operation = "DOT_PRODUCT"
    nt.links.new(tc.outputs["Generated"], mv.inputs[0])
    md = Vector((-0.363, 0.90, 0.242)).normalized()
    mv.inputs[1].default_value = md
    dot = mv.outputs["Value"]
    disc = K._math(nt, "GREATER_THAN", dot, 0.99996)
    halo = K._math(nt, "POWER", K._math(nt, "MAXIMUM", dot, 0.0), 2500.0)
    moon = K._math(nt, "ADD", K._math(nt, "MULTIPLY", disc, 6.0), K._math(nt, "MULTIPLY", halo, 0.12))
    moon = K._math(nt, "MULTIPLY", moon, K._math(nt, "SUBTRACT", 1.0, K._math(nt, "MULTIPLY", cmask, 0.8)))
    sky = K._mix(nt, K._math(nt, "MINIMUM", moon, 1.0), sky, K.srgb("#dfe6ff", 1.0)) if False else sky
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(sky, bg.inputs["Color"])
    # the sky lights the city ~3x brighter than it looks (fill so facades read), camera sees it as-is
    lp = nt.nodes.new("ShaderNodeLightPath")
    nt.links.new(K._math(nt, "SUBTRACT", AMB, K._math(nt, "MULTIPLY", lp.outputs["Is Camera Ray"], AMB - 1.0)),
                 bg.inputs["Strength"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = K.srgb("#f2ead8")
    nt.links.new(moon, em.inputs["Strength"])
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(bg.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    w.mist_settings.start = 30.0
    w.mist_settings.depth = 900.0
    w.mist_settings.falloff = "QUADRATIC"
    return w


def setup_compositor(haze=(0.16, 0.085, 0.06, 1.0), haze_amt=0.75, bloom=0.6):
    """Depth haze over geometry only (sky comes from the environment pass), then bloom."""
    SC.render.film_transparent = True
    vl = SC.view_layers[0]
    vl.use_pass_environment = True
    ng = bpy.data.node_groups.new("noir_comp", "CompositorNodeTree")
    SC.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    amt = ng.nodes.new("ShaderNodeMath")
    amt.operation = "MULTIPLY"
    amt.inputs[1].default_value = haze_amt
    print("RLOUT", [o.name for o in rl.outputs]); ng.links.new(rl.outputs["Mist"], amt.inputs[0])
    amt_a = ng.nodes.new("ShaderNodeMath")       # haze only where there is geometry (keeps additive beams)
    amt_a.operation = "MULTIPLY"
    ng.links.new(amt.outputs[0], amt_a.inputs[0])
    ng.links.new(rl.outputs["Alpha"], amt_a.inputs[1])
    mix = ng.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    ng.links.new(amt_a.outputs[0], mix.inputs[0])
    ng.links.new(rl.outputs["Image"], mix.inputs[6])
    mix.inputs[7].default_value = haze
    # premultiplied: hazed colour * alpha, then sky underneath
    sa = ng.nodes.new("CompositorNodeSetAlpha")
    print("SA_TYPE", [e.name for e in sa.inputs["Type"].enum_items] if hasattr(sa.inputs["Type"], "enum_items") else sa.inputs["Type"].default_value)
    try:
        sa.inputs["Type"].default_value = "Replace Alpha"
    except Exception as e:
        print("SA type", e)
    ng.links.new(mix.outputs[2], sa.inputs[0])
    ng.links.new(rl.outputs["Alpha"], sa.inputs[1])
    ao = ng.nodes.new("CompositorNodeAlphaOver")
    ng.links.new(rl.outputs["Environment"] if "Environment" in rl.outputs else rl.outputs[[o.name for o in rl.outputs if o.name.startswith("Env")][0]], ao.inputs[0])
    ng.links.new(sa.outputs[0], ao.inputs[1])
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Threshold"].default_value = 1.0
    gl.inputs["Strength"].default_value = bloom
    gl.inputs["Size"].default_value = 0.7
    ng.links.new(ao.outputs[0], gl.inputs["Image"])
    go = ng.nodes.new("NodeGroupOutput")
    em = ng.nodes.new("CompositorNodeEllipseMask")
    print("ELLIPSE", [i.name for i in em.inputs])
    for nm, v in (("Width", 1.25), ("Height", 1.25)):
        if nm in em.inputs:
            em.inputs[nm].default_value = v
    bl = ng.nodes.new("CompositorNodeBlur")
    print("BLUR", [i.name for i in bl.inputs])
    ng.links.new(em.outputs[0], bl.inputs[0])
    for nm in ("Size",):
        if nm in bl.inputs:
            try:
                bl.inputs[nm].default_value = (400, 400)
            except Exception:
                bl.inputs[nm].default_value = 400
    vg = ng.nodes.new("ShaderNodeMix")
    vg.data_type = "RGBA"
    vg.blend_type = "MULTIPLY"
    vg.inputs[0].default_value = 1.0
    ng.links.new(gl.outputs[0], vg.inputs[6])
    rmp = ng.nodes.new("ShaderNodeMapRange")
    rmp.inputs["To Min"].default_value = 0.55
    ng.links.new(bl.outputs[0], rmp.inputs[0])
    ng.links.new(rmp.outputs[0], vg.inputs[7])
    ng.links.new(vg.outputs[2], go.inputs[0])
    print("SETALPHA", [i.name for i in sa.inputs], "AO", [i.name for i in ao.inputs], "RL", [o.name for o in rl.outputs])
    return ng, mix, amt


# ---------------------------------------------------------------------------------------------
# Lights / camera helpers
# ---------------------------------------------------------------------------------------------
def light(kind, loc, color, energy, size=0.2, rot=None, spot=None, name="L"):
    ld = bpy.data.lights.new(name, kind)
    ld.color = color
    ld.energy = energy
    if kind in ("POINT", "SPOT"):
        ld.shadow_soft_size = size
    if kind == "AREA":
        ld.size = size
    if kind == "SPOT" and spot:
        ld.spot_size = spot
        ld.spot_blend = 0.6
    if kind == "SUN":
        ld.angle = 0.01
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    if rot:
        ob.rotation_euler = rot
    COLL.objects.link(ob)
    return ob


def aim(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def camera(name, loc, target, lens, roll=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.1
    cd.clip_end = 4000
    ob = bpy.data.objects.new(name, cd)
    ob.location = loc
    COLL.objects.link(ob)
    from mathutils import Quaternion
    q = (Vector(target) - ob.location).to_track_quat("-Z", "Y")
    if roll:
        q = q @ Quaternion((0.0, 0.0, 1.0), math.radians(roll))
    ob.rotation_euler = q.to_euler()
    return ob


SODIUM = (1.0, 0.55, 0.22)


def night_lights(moon=1.8, bounce=3.0, moon_dir=(1.0, -0.25, -0.42)):
    """Cool raking moonlight (direction it travels) + warm city bounce from below (wide weak sun)."""
    m = light("SUN", (0, 0, 100), (0.62, 0.72, 1.0), moon, name="moon")
    aim(m, (moon_dir[0] * 10, moon_dir[1] * 10, 100 + moon_dir[2] * 10))
    m.data.angle = math.radians(1.5)
    b = light("SUN", (0, 0, 0), (1.0, 0.55, 0.3), bounce * 0.05, rot=(math.radians(180 - 75), 0, math.radians(20)),
              name="city_bounce")
    b.data.angle = math.radians(40)
TUNGSTEN = (1.0, 0.72, 0.45)


MERCURY = (0.62, 0.78, 1.0)


def lamp_lights(heads, energy=350.0, cool_every=3):
    """Sodium pools with every n-th lamp a cool mercury-vapour white: warm/cool alternation down a street."""
    for i, h in enumerate(heads):
        cool = cool_every and i % cool_every == 1
        light("POINT", (h[0], h[1], h[2] - 0.15), MERCURY if cool else SODIUM, energy * (1.2 if cool else 1.0), 0.25)


def crown_uplights(rect, z, energy=4000.0, color=(1.0, 0.78, 0.55)):
    """Floodlit crown: one flood just off each face of the top tier, low on the crown, so each face is
    brightest at its base and fades upward (the classic deco night look)."""
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w = min(x1 - x0, y1 - y0)
    off = max(4.0, w * 0.35)
    for (px, py) in ((x0 - off, cy), (x1 + off, cy), (cx, y0 - off), (cx, y1 + off)):
        light("POINT", (px, py, z + 2.0), color, energy * (off / 10.0) ** 2, 0.5, name="flood")


# ---------------------------------------------------------------------------------------------
# Building dispatch
# ---------------------------------------------------------------------------------------------
BUILT = []
STATS = {}


def building(kind, rect, height, rng, lod, name=None, **kw):
    mb = K.MeshBuilder()
    if kind == "tower":
        an = B.deco_tower(mb, rect, height, rng, lod=lod, **kw)
    elif kind == "stream":
        an = B.streamline_block(mb, rect, height, rng, lod=lod, **kw)
    else:
        an = B.brick_block(mb, rect, height, rng, lod=lod, **kw)
    ob = mb.to_object(name or f"{kind}_{len(BUILT)}", COLL)
    BUILT.append(ob)
    STATS[lod] = STATS.get(lod, 0) + len(mb.f)
    an["mb_faces"] = len(mb.f)
    return an


def props_object(mb, name):
    if mb.f:
        return mb.to_object(name, COLL)


def dress_roof(rng, rect, z, mb, lod=0, water=True, bulk=True, clutter=True):
    """Rooftop clutter on a roof rect at height z."""
    x0, y0, x1, y1 = rect
    w, d = x1 - x0, y1 - y0
    spots = []
    if water and w > 9 and d > 9:
        wx = x0 + w * rng.uniform(0.25, 0.75)
        wy = y0 + d * rng.uniform(0.55, 0.8)
        P.water_tower(mb, wx, wy, z, r=rng.uniform(1.7, 2.3), lod=lod)
    if bulk:
        bx = x0 + w * rng.uniform(0.15, 0.5)
        by = y0 + d * rng.uniform(0.15, 0.35)
        P.bulkhead(mb, bx, by, bx + rng.uniform(3, 4.5), by + rng.uniform(3, 4), z, h=rng.uniform(2.8, 3.6), lod=lod)
    if clutter and lod < 2:
        for _ in range(int(w * d / 60)):
            px, py = x0 + 1.5 + rng.random() * (w - 3), y0 + 1.5 + rng.random() * (d - 3)
            k = rng.random()
            if k < 0.35:
                P.mushroom_vent(mb, px, py, z, r=rng.uniform(0.2, 0.35))
            elif k < 0.55:
                P.gooseneck(mb, px, py, z, yaw=rng.random() * 6.28)
            elif k < 0.7:
                P.chimney(mb, px, py, z, h=rng.uniform(1.5, 2.8))
            elif k < 0.85 and lod == 0:
                P.skylight(mb, px - 1.2, py - 1.6, px + 1.2, py + 1.6, z, lit=rng.choice([0.0, 0.0, 0.6]))
            else:
                P.radio_mast(mb, px, py, z, h=rng.uniform(5, 10), guys=lod == 0)


def lod_for(cams, rect):
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    dmin = min(math.hypot(cx - c[0], cy - c[1]) for c in cams)
    return 0 if dmin < 110 else (1 if dmin < 260 else 2)


# ---------------------------------------------------------------------------------------------
# Layouts
# ---------------------------------------------------------------------------------------------
def ground(x0, y0, x1, y1, mat="street", z=0.0):
    mb = K.MeshBuilder()
    mb.face([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], mat)
    return mb.to_object("ground", COLL)


def layout_test():
    rng = random.Random(ARGS["seed"])
    ground(-200, -200, 400, 400)
    a = building("tower", (20, 40, 52, 70), 95, rng, 0, crown="sunburst",
                 palette={"pier": "stone", "span": "bronze", "base": "stone", "par": "stone"})
    crown_uplights(a["crown_rect"], 95.8, energy=8000)
    building("brick", (-12, 40, 14, 62), 26, rng, 0, wall="brick_bright", turret=0, arched=True, party=(3,))
    tb = K.MeshBuilder()
    B.skybridge(tb, 14.0, 20.0, 50.0, 56.0, 30.0, 6.0, rng, B.Occupancy(rng, 0.7), 0)
    tb.to_object("bridge", COLL)
    building("stream", (-40, 42, -16, 66), 18, rng, 0)
    mb = K.MeshBuilder()
    dress_roof(rng, (-12, 40, 14, 62), 27.2, mb)
    fr = B.sides((-12, 40, 14, 62))[0][0]
    g = S.blade_sign(mb, fr, 6.0, 8.0, 7.5, 1.8, ["star", "trumpet"], neon="neon_amber", accent="neon_still")
    for p in g:
        light("POINT", p, (1.0, 0.6, 0.3), 120, 0.5)
    S.marquee(mb, B.sides((-40, 42, -16, 66))[0][0], 6, 18, 4.2)
    heads = P.street_lamp(mb, 2, 33, 0, arm_dir=(0, 1)) + P.street_lamp(mb, -24, 33, 0, arm_dir=(0, 1))
    lamp_lights(heads)
    S.rooftop_neon(mb, 0, 55, 27.2, 0.0, 6.0, "cup", "neon_drift")
    props_object(mb, "props")
    night_lights()
    cam = camera("cam_test", (-34, 8, 22), (0, 45, 24), 28)
    cam2 = camera("cam_close", (20, 22, 16), (44, 40, 20), 30)
    cam3 = camera("cam_roof", (-8, 44, 28.9), (10, 60, 27), 20)
    cam4 = camera("cam_crown", (-20, 10, 112), (36, 55, 108), 35)
    return {"test": cam, "close": cam2, "roof": cam3, "crown": cam4}


# The full city ----------------------------------------------------------------------------
AVE = 66.0      # avenue pitch (x); avenue x=0 is the frame-2 canyon
AVE_W = 18.0
XST = 76.0      # cross-street pitch (y)
XST_W = 16.0
NEONS = ["neon_still", "neon_drift", "neon_rush", "neon_redline", "neon_amber"]
NEON_RGB = {"neon_still": (0.5, 0.95, 0.9), "neon_drift": (1.0, 0.85, 0.2), "neon_rush": (0.6, 0.35, 1.0),
            "neon_redline": (1.0, 0.15, 0.18), "neon_amber": (1.0, 0.6, 0.25)}

BRIDGES = [(96.0, 103.0, 24.0), (212.0, 219.0, 31.0)]   # (y0, y1, deck z) across avenue x=0
CAM1 = ((45.5, 25.6, 24.0 + 1.75), (42.0, 80.0, 21.5), 16)
CAM2 = ((0.0, -8.4, 42.6), (2.0, 90.0, -12.0), 20)
CAM3 = ((-45.0, -360.0, 11.0), (12.0, 400.0, 92.0), 33)


def overlaps(a, b, pad=0.0):
    return not (a[2] + pad <= b[0] or a[0] - pad >= b[2] or a[3] + pad <= b[1] or a[1] - pad >= b[3])


def water(y_edge=-95.0):
    m = bpy.data.materials.new("water")
    m.use_nodes = True
    nt, out = K._nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.25, 1.6, 1.0)
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])
    n = K._noise(nt, mp.outputs[0], 1.2, 8.0, 0.6)
    b = K._bsdf(nt, out, K.srgb("#05070b"), 0.035)
    nt.links.new(K._bump(nt, n, 0.12, 0.2), b.inputs["Normal"])
    mb = K.MeshBuilder()
    me = bpy.data.meshes.new("water")
    me.from_pydata([(-3000, -3000, -1.6), (3000, -3000, -1.6), (3000, y_edge, -1.6), (-3000, y_edge, -1.6)], [], [(0, 1, 2, 3)])
    me.materials.append(m)
    ob = bpy.data.objects.new("water", me)
    COLL.objects.link(ob)
    return ob


def fog_volume(x0, y0, x1, y1, z1, density=0.03):
    m = bpy.data.materials.new("street_fog")
    m.use_nodes = True
    nt, out = K._nodes(m)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    fall = K._math(nt, "EXPONENT", K._math(nt, "MULTIPLY", sep.outputs[2], -0.28))
    nz = K._noise(nt, None, 0.08, 3.0, 0.5)
    dens = K._math(nt, "MULTIPLY", K._math(nt, "MULTIPLY", fall, density),
                   K._math(nt, "ADD", 0.4, K._math(nt, "MULTIPLY", nz, 1.2)))
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (0.75, 0.72, 0.7, 1)
    pv.inputs["Anisotropy"].default_value = 0.45
    nt.links.new(dens, pv.inputs["Density"])
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    mb = K.MeshBuilder()
    mb.box((x0, y0, 0.05), (x1, y1, z1), 0)
    me = bpy.data.meshes.new("fog")
    me.from_pydata(mb.v, [], mb.f)
    me.materials.append(m)
    ob = bpy.data.objects.new("street_fog", me)
    COLL.objects.link(ob)
    return ob


def searchlight(origin, lean, tilt, length=1500.0, r0=1.5, r1=80.0, strength=0.28, name="beam"):
    """Premiere searchlight beam: an open cone, additive glow fading along its length and to soft edges.
    Visible to the camera only (casts nothing)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, out = K._nodes(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    t = sep.outputs[2]
    along = K._math(nt, "POWER", K._math(nt, "SUBTRACT", 1.0, t, clamp=True), 3.0)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    edge = K._math(nt, "POWER", K._math(nt, "SUBTRACT", 1.0, lw.outputs["Facing"], clamp=True), 4.0)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.86, 0.66, 1)
    nt.links.new(K._math(nt, "MULTIPLY", K._math(nt, "MULTIPLY", along, edge), strength), em.inputs["Strength"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    try:
        m.emission_sampling = "NONE"
    except Exception:
        pass
    mb = K.MeshBuilder()
    mb.cylinder(0, 0, r0, 0, length, 0, seg=32, cap_top=False, r_top=r1)
    me = bpy.data.meshes.new(name)
    me.from_pydata(mb.v, [], mb.f)
    me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    ob.location = origin
    ob.rotation_euler = (tilt, lean, 0.0)
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow"):
        setattr(ob, attr, False)
    COLL.objects.link(ob)
    return ob


def catenary(mb, p0, p1, sag, r=0.012, n=16, mat="iron"):
    """Sagging overhead wire between two points."""
    pts = []
    for k in range(n + 1):
        t = k / n
        pts.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t,
                    p0[2] + (p1[2] - p0[2]) * t - sag * 4 * t * (1 - t)))
    mb.tube(pts, r, mat, seg=4)


def roof_junk(mb, rng, x0, y0, x1, y1, z, n=6):
    """Lived-in roof clutter: crates, tar buckets, stacked planks, cinder blocks, a coiled hose."""
    for _ in range(n):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        k = rng.random()
        if k < 0.3:
            s = rng.uniform(0.45, 0.7)
            mb.box((x, y, z), (x + s, y + s * 0.9, z + s * 0.8), "boards")
            if rng.random() < 0.5:
                mb.box((x + 0.05, y + 0.05, z + s * 0.8), (x + s * 0.8, y + s * 0.75, z + s * 1.4), "boards")
        elif k < 0.5:
            mb.cylinder(x, y, 0.2, z, z + 0.4, "rust", seg=10)
        elif k < 0.7:
            for j in range(rng.randint(2, 5)):
                mb.box((x, y + j * 0.02, z + j * 0.04), (x + 2.4, y + 0.22 + j * 0.02, z + j * 0.04 + 0.04), "boards")
        elif k < 0.85:
            for j in range(rng.randint(2, 4)):
                mb.box((x + j * 0.42, y, z), (x + j * 0.42 + 0.39, y + 0.2, z + 0.19), "stone")
        else:
            pts = [(x + 0.4 * math.cos(t * 0.5), y + 0.4 * math.sin(t * 0.5), z + 0.04 + 0.03 * t / 12) for t in range(48)]
            mb.tube(pts, 0.03, "awning", seg=4)


def add_neon_light(p, mat, energy):
    light("POINT", p, NEON_RGB[mat], energy, 0.6, name="neon_l")


def layout_city_full():
    rng = random.Random(ARGS["seed"])
    cam_xy = [CAM1[0][:2], CAM2[0][:2], (0.0, 380.0)]
    ground(-1200, -95, 1200, 1600)
    water()
    # embankment wall + railing + lamps along the waterfront
    em = K.MeshBuilder()
    em.box((-1200, -96.2, -1.7), (1200, -95.0, 0.9), "stone")
    em.box((-1200, -96.4, 0.9), (1200, -94.8, 1.05), "stone")
    heads = []
    for k in range(-24, 25):
        x = k * 22.0
        em.box((x - 0.35, -96.2, 0.9), (x + 0.35, -95.0, 1.6), "stone")
        if k % 2 == 0:
            heads += P.street_lamp(em, x, -95.6, 0.9, h=4.6, arm_dir=(0, -1))
    props_object(em, "embankment")
    lamp_lights(heads, 500)
    hero = []

    # ---- frame 1: the run ----------------------------------------------------------------
    A = (34.0, -6.0, 57.0, 29.0)
    Bl = (32.0, 39.0, 58.0, 69.0)
    building("brick", A, 24.0, random.Random(11), 0, lit=0.3, name="hero_A_roof", parapet_h=0.12, low_edge=True)
    building("brick", Bl, 21.0, random.Random(12), 0, lit=0.45, dark=True, name="hero_B_landing", parapet_h=0.7,
             fire_escape_side=0)
    hero += [A, Bl]
    pm = K.MeshBuilder()
    r1 = random.Random(5)
    # A: clutter near the camera, kept off the run line (x 41..50)
    P.mushroom_vent(pm, 37.5, 24.0, 24.0, r=0.32)
    P.gooseneck(pm, 50.5, 27.2, 24.0, yaw=2.6)
    P.skylight(pm, 51.5, 12.0, 54.5, 17.5, 24.0, lit=0.5)
    P.chimney(pm, 36.5, 15.0, 24.0, h=2.6)
    P.duct(pm, [(55.5, 4.0, 24.9), (55.5, 20.0, 24.9), (52.0, 27.0, 24.9)], r=0.3)
    P.bulkhead(pm, 35.0, -4.5, 39.5, -0.5, 24.0)
    # caged work lamp on a pole behind/left of the runner: throws a pool forward over A's roof and coping
    # caged work lamp on a pole ahead-right of the runner: a hard pool of light on the wet roof by the edge
    pm.cylinder(53.0, 26.5, 0.06, 24.0, 27.6, "iron", seg=6)
    pm.tube([(53.0, 26.5, 27.6), (52.2, 26.0, 27.7)], 0.04, "iron", seg=4)
    pm.cylinder(52.2, 26.0, 0.12, 27.35, 27.6, "lamp_glass", seg=8)
    pm.cylinder(52.2, 26.0, 0.18, 27.6, 27.7, "iron", seg=8, r_top=0.05)
    light("POINT", (52.2, 26.0, 27.3), TUNGSTEN, 2600, 0.1)
    # B: the landing: water tower, bulkhead with lamp, vents, rooftop neon (trumpet + star)
    P.water_tower(pm, 53.0, 60.5, 21.0, r=2.2, leg_h=4.5)
    lamp = P.bulkhead(pm, 35.5, 46.0, 40.0, 50.0, 21.0, h=3.3)
    light("POINT", lamp, TUNGSTEN, 120, 0.15)
    for (vx, vy) in ((48.5, 43.5), (50.5, 49.0), (36.0, 58.0)):
        P.mushroom_vent(pm, vx, vy, 21.0, r=0.28)
    P.skylight(pm, 42.0, 52.0, 45.0, 58.0, 21.0, lit=0.7)
    P.radio_mast(pm, 56.0, 42.5, 21.0, h=8.0)
    tp = S.rooftop_neon(pm, 41.0, 65.5, 21.0, math.pi, 7.5, "trumpet", "neon_amber", second="star", second_mat="neon_still")
    add_neon_light(tp, "neon_amber", 1600)
    light("POINT", (41.0, 63.0, 24.5), NEON_RGB["neon_still"], 300, 0.5)
    # the figure on the landing roof: waiting by the sign, silhouetted against the neon, cigarette lit
    ember = P.figure(pm, 47.6, 60.8, -math.pi / 2 - 0.45, 21.0, smoking=True)
    light("POINT", (46.5, 63.0, 23.4), (1.0, 0.62, 0.3), 160, 0.3, name="rim")
    light("POINT", ember, (1.0, 0.35, 0.1), 0.6, 0.01, name="ember")
    # the alley between A and B glows from below: sodium lamps over side doors, light climbing B's wall
    for ax in (38.0, 51.0):
        light("POINT", (ax, 33.0, 7.0), SODIUM, 5000, 0.4, name="alley")
    light("POINT", (45.0, 34.0, 17.5), (1.0, 0.58, 0.28), 4500, 0.6, name="alley_hi")
    # grit: phone/power wires sagging across the gap, a conduit along A's edge, junk on both roofs
    catenary(pm, (35.0, 28.6, 25.2), (34.5, 39.4, 23.4), 0.7)
    catenary(pm, (39.0, 28.6, 24.9), (56.0, 42.5, 27.5), 1.1)
    catenary(pm, (53.0, 26.5, 27.5), (56.0, 42.5, 26.0), 0.9, r=0.01)
    catenary(pm, (57.2, 20.0, 26.0), (57.2, 50.0, 24.0), 1.6, r=0.009)
    pm.tube([(34.6, 2.0, 24.25), (34.6, 28.4, 24.25), (57.0, 28.4, 24.25)], 0.03, "rust", seg=5)
    jr = random.Random(404)
    roof_junk(pm, jr, 36.0, 3.0, 40.0, 14.0, 24.0, n=5)
    roof_junk(pm, jr, 50.0, 46.0, 56.0, 56.0, 21.0, n=6)
    roof_junk(pm, jr, 34.0, 52.0, 39.0, 66.0, 21.0, n=4)
    props_object(pm, "f1_props")

    # ---- frame 2: the canyon edge roof (west of avenue) -----------------------------------
    W2 = (-22.0, -44.0, 22.0, -8.8)    # closes the avenue's south end: the camera stands on its north edge
    building("brick", W2, 40.0, random.Random(13), 0, lit=0.3, name="hero_W2", parapet_h=0.9)
    hero.append(W2)
    # ---- skyline heroes ---------------------------------------------------------------------
    sky_heroes = [((0.0, 450.0, 44.0, 490.0), 238.0, "sunburst", {"pier": "stone", "span": "bronze", "base": "stone", "par": "stone"}),
                  ((-124.0, 520.0, -90.0, 552.0), 182.0, "copper", None),
                  ((140.0, 420.0, 170.0, 450.0), 166.0, "mast", None),
                  ((-60.0, 330.0, -36.0, 356.0), 128.0, "stepped", None),
                  ((80.0, 610.0, 112.0, 640.0), 150.0, "sunburst", None),
                  ((-230.0, 400.0, -196.0, 436.0), 120.0, "stepped", {"pier": "brick", "span": "bronze", "base": "stone", "par": "brick"}),
                  ((215.0, 530.0, 245.0, 566.0), 135.0, "copper", None),
                  ((-150.0, 640.0, -118.0, 672.0), 205.0, "mast", None),
                  ((40.0, 300.0, 64.0, 324.0), 96.0, "sunburst", {"pier": "brick_dark", "span": "stone", "base": "stone", "par": "brick_dark"})]
    for rect, h, crown, pal in sky_heroes:
        an = building("tower", rect, h, random.Random(int(h)), 1, crown=crown, palette=pal, lit=0.3, name=f"sky_{crown}")
        crown_uplights(an["crown_rect"], h + 0.8, energy=42000 if h > 200 else 28000)
        hero.append(rect)
    # ---- procedural lots ----------------------------------------------------------------------
    plans = []
    for ix in range(-5, 5):
        bx0 = ix * AVE + AVE_W / 2
        bx1 = (ix + 1) * AVE - AVE_W / 2
        for jy in range(-1, 11):
            by0 = jy * XST + XST_W / 2
            by1 = (jy + 1) * XST - XST_W / 2
            mid = (bx0 + bx1) / 2
            for (rx0, rx1) in ((bx0, mid - 0.6), (mid + 0.6, bx1)):
                y = max(by0, -70.0)
                while y < by1 - 6:
                    lw = rng.uniform(13, 24)
                    y1 = min(by1, y + lw)
                    if by1 - y1 < 9:
                        y1 = by1
                    rect = (rx0, y, rx1, y1)
                    y = y1 + 0.8
                    if any(overlaps(rect, h, 1.0) for h in hero):
                        continue
                    plans.append(rect)
    print("lots", len(plans))
    avenue_lots = []
    prev_wall = {}
    front_roofs = []
    for rect in plans:
        cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
        lod = lod_for(cam_xy, rect)
        dct = math.hypot(cx - 20.0, (cy - 470.0) * 0.8)
        on_ave = (abs(rect[0] - AVE_W / 2) < 0.1 or abs(rect[2] + AVE_W / 2) < 0.1) and -20 < cy < 420
        low = 70 < cy < 235 and 30 < cx < 125
        r = rng.random()
        if low:
            h, kind = rng.uniform(8, 15), ("brick" if r < 0.8 else "stream")
        elif on_ave:
            h = rng.uniform(24, 46)
            if any(lo - 12 < cy < hi + 12 for lo, hi, _ in BRIDGES):
                h = rng.uniform(42, 52)
            kind = "tower" if r < 0.3 else ("stream" if r < 0.42 else "brick")
            if kind == "tower":
                h = rng.uniform(48, 78)
        elif dct < 330:
            hmax = 110 - dct * 0.2
            if r < 0.36:
                h, kind = rng.uniform(34, max(38, hmax * 0.85)), "tower"
            elif r < 0.72:
                h, kind = rng.uniform(16, 32), "stream"
            else:
                h, kind = rng.uniform(18, 42), "brick"
        else:
            if r < 0.12:
                h, kind = rng.uniform(42, 72), "tower"
            elif r < 0.27:
                h, kind = rng.uniform(12, 24), "stream"
            else:
                h, kind = rng.uniform(12, 32), "brick"
        if kind == "stream":
            h = min(h, 26)
        lit = rng.uniform(0.18, 0.38)
        if kind == "brick":
            wide = min(rect[2] - rect[0], rect[3] - rect[1]) > 13
            wall = rng.choice(B.WALLS)
            wall0 = wall
            gr = random.Random(int(rect[0] * 3 + rect[1] * 101))      # grit decisions: own stream
            if wall == prev_wall.get(rect[0]):                       # neighbours never share a facade
                wall = gr.choice([w for w in set(B.WALLS) if w != wall])
            prev_wall[rect[0]] = wall
            party = tuple(si for si in (0, 2) if gr.random() < 0.45 and not (si == 0 and cy < 0))
            an = building(kind, rect, h, rng, lod, lit=lit, wall=wall, party=party, rng_wall=wall0,
                          fire_escape_side=(rng.choice([0, 1, 2, 3]) if rng.random() < 0.35 else None),
                          turret=(rng.choice([0, 1, 2, 3]) if wide and rng.random() < 0.28 else None),
                          arched=rng.random() < 0.45)
        elif kind == "tower":
            an = building(kind, rect, h, rng, lod, lit=lit)
            if h > 90:
                crown_uplights(an["crown_rect"], h + 0.7, energy=18000)
        else:
            an = building(kind, rect, h, rng, lod, lit=lit)
        if on_ave:
            avenue_lots.append((rect, h, kind))
        if kind == "brick" and rect[1] < -30 and rect[2] - rect[0] > 18:
            front_roofs.append((rect, h))
        if kind == "brick" and lod < 2:
            pm = K.MeshBuilder()
            dress_roof(rng, rect, h, pm, lod=lod, water=rng.random() < 0.45, clutter=lod == 0)
            if lod < 2 and rng.random() < (0.3 if cy < 0 else 0.12) and rect[2] - rect[0] > 12:
                mat = rng.choice(NEONS)
                sym = rng.choice(["star", "cocktail", "note", "moon", "diamond", "cup", "arrow_right"])
                p = S.rooftop_neon(pm, cx, cy, h, rng.choice([0.0, math.pi, math.pi / 2, -math.pi / 2]),
                                   rng.uniform(4.5, 7.5), sym, mat)
                add_neon_light(p, mat, 900)
            props_object(pm, "roofprops")

    # ---- giant jazz neons on the waterfront roofs (they reflect in the river) --------------------
    giants = [("sax", "neon_amber", -150.0), ("note", "neon_rush", 95.0), ("cocktail", "neon_still", -20.0),
              ("trumpet", "neon_drift", 210.0)]
    gm = K.MeshBuilder()
    for sym, mat, gx in giants:
        best = None
        for rect, hh in front_roofs:
            cx = (rect[0] + rect[2]) / 2
            if best is None or abs(cx - gx) < abs((best[0][0] + best[0][2]) / 2 - gx):
                best = (rect, hh)
        if best:
            rect, hh = best
            cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
            p = S.rooftop_neon(gm, cx, cy, hh, math.pi, 13.0, sym, mat, frame_h=3.0)
            add_neon_light(p, mat, 9000)
    props_object(gm, "giant_neons")

    # ---- frame 2 avenue dressing: sidewalks, lamps, blade signs, marquee, fog ------------------
    st = K.MeshBuilder()
    heads = []
    for side in (-1, 1):
        for jy in range(-1, 6):
            y0 = jy * XST + XST_W / 2
            y1 = (jy + 1) * XST - XST_W / 2
            xa, xb = (5.4, 9.0) if side > 0 else (-9.0, -5.4)
            st.box((xa, max(y0, -8.8), 0.0), (xb, y1, 0.18), "stone")
            n = int((y1 - y0) / 15)
            for k in range(n):
                yy = y0 + 6 + k * (y1 - y0 - 12) / max(1, n - 1)
                if yy < -6:
                    continue
                heads += P.street_lamp(st, side * 6.0, yy, 0.18, h=5.4, arm_dir=(-side, 0))
    lamp_lights(heads, 1400)
    lone = [h for h in heads if 40 < h[1] < 80 and h[0] < 0]
    if lone:
        h0 = lone[0]
        P.figure(st, h0[0] - 0.9, h0[1] + 0.4, math.pi / 2 + 0.3, 0.18)
    rs = random.Random(77)
    marquee_done = False
    jazz = {}
    for rect, h, kind in avenue_lots:
        if rect[1] > 330:
            continue
        east = rect[0] > 0
        fr, sw = B.sides(rect)[3 if east else 1]
        if east and not marquee_done and 48 < rect[1] < 120 and sw > 12:
            # the jazz club: marquee over the door, a tall sax + note blade sign, figures at the door
            g = S.marquee(st, fr, sw * 0.15, sw * 0.75, 5.0, depth=3.0)
            light("AREA", (g[0][0], g[0][1], 4.2), (1.0, 0.75, 0.45), 900, size=4.0, rot=(0, 0, 0))
            gl = S.blade_sign(st, fr, sw * 0.88, 7.0, 11.0, 2.4, ["note", "sax"], neon="neon_amber", accent="neon_rush",
                              kind="stepped", standoff=0.8)
            for p in gl:
                add_neon_light(p, "neon_amber", 260)
            for (fa, fd, yaw, coat) in ((sw * 0.4, 3.6, math.pi * 0.95, "sheet"), (sw * 0.47, 3.9, -math.pi * 0.55, "paint"),
                                        (sw * 0.62, 3.4, math.pi * 0.7, "sheet")):
                q = fr.p(fa, fd, 0.18)
                P.figure(st, q[0], q[1], yaw, 0.18, coat=coat)
            marquee_done = True
            continue
        if not east and 30 < rect[1] < 80 and not jazz.get("lounge") and sw > 12:
            gl = S.blade_sign(st, fr, sw * 0.5, 6.5, 8.5, 2.0, ["cocktail", "moon"], neon="neon_still",
                              accent="neon_drift", kind="shield", standoff=0.8)
            for p in gl:
                add_neon_light(p, "neon_still", 220)
            jazz["lounge"] = True
            continue
        nsign = 1 if sw < 20 else 2
        for k in range(nsign):
            if rs.random() < 0.25:
                continue
            a = sw * (k + 0.5) / nsign + rs.uniform(-2, 2)
            hh = rs.uniform(5.0, 8.5)
            neon = rs.choice(NEONS)
            acc = rs.choice([n for n in NEONS if n != neon])
            syms = rs.sample(["star", "cup", "trumpet", "cocktail", "note", "sax", "bass_clef", "arrow_down", "chevrons",
                              "moon", "diamond"],
                             2 if hh > 6.5 else 1)
            gl = S.blade_sign(st, fr, a, rs.uniform(6.2, 9.0), hh, rs.uniform(1.4, 2.1), syms, neon=neon, accent=acc,
                              kind=rs.choice(["stepped", "stepped", "shield", "round"]), standoff=0.8)
            for p in gl:
                add_neon_light(p, acc, 140)
    rc = random.Random(31)
    for k in range(14):
        lane = rc.choice([-4.2, -1.6, 1.6, 4.2])
        yy = rc.uniform(4, 260)
        parked = abs(lane) > 3
        yaw = math.pi / 2 if lane > 0 else -math.pi / 2
        hl, fwd = P.streamline_car(st, lane, yy, yaw, 0.0, paint=rc.choice(["paint", "paint", "sheet", "iron"]),
                                   lights_on=not parked or rc.random() < 0.2)
        if not parked:
            for h in hl:
                ob = light("SPOT", h, (1.0, 0.85, 0.6), 220, 0.05, spot=math.radians(55))
                aim(ob, (h[0] + fwd[0] * 12, h[1] + fwd[1] * 12, -1.0))
    # overhead wires across the canyon (telephone / trolley feeders), sagging between the facades
    wr = random.Random(88)
    for k in range(14):
        y0 = wr.uniform(5, 300)
        z0 = wr.uniform(7.5, 15.0)
        catenary(st, (-9.2, y0, z0), (9.2, y0 + wr.uniform(-6, 6), z0 + wr.uniform(-1.5, 1.5)), wr.uniform(0.4, 1.2),
                 r=0.014)
    bocc = B.Occupancy(random.Random(5), 0.75)
    for (y0, y1, zb) in BRIDGES:
        B.skybridge(st, -9.1, 9.1, y0, y1, zb, 6.5, rs, bocc, 0 if y0 < 150 else 1,
                    wall=rs.choice(["stone_cream", "terra_teal"]), trim="stone_cream")
        light("POINT", (0.0, (y0 + y1) / 2, zb - 3.0), MERCURY, 1500, 1.0, name="bridge_under")
    props_object(st, "avenue")
    fog = fog_volume(-30, -10, 30, 420, 16, density=0.045)

    # two premiere searchlights behind downtown, crossing over the skyline
    beams = [searchlight((-60.0, 700.0, 10.0), math.radians(24), math.radians(-6), name="beam_a"),
             searchlight((90.0, 720.0, 10.0), math.radians(-30), math.radians(-4), name="beam_b")]
    sun = night_lights()
    cams = {
        "1": {"cam": camera("cam1_rooftop", *CAM1, roll=-3.5), "mist": (40, 900, 0.92), "haze": (0.78, 0.38, 0.16, 1), "fog": False, "falloff": "LINEAR"},
        "2": {"cam": camera("cam2_canyon", *CAM2), "mist": (25, 260, 0.9), "haze": (0.7, 0.36, 0.16, 1), "fog": False, "falloff": "LINEAR"},
        "3": {"cam": camera("cam3_skyline", *CAM3), "mist": (380, 1500, 0.88), "haze": (0.8, 0.4, 0.17, 1), "fog": False, "beams": True, "falloff": "LINEAR"},
    }
    for k, c in cams.items():
        def pre(c=c):
            w = SC.world
            w.mist_settings.start, w.mist_settings.depth, amt = c["mist"]
            HAZE["amt"].inputs[1].default_value = amt
            HAZE["mix"].inputs[7].default_value = c["haze"]
            fog.hide_render = not c["fog"]
            for bm in beams:
                bm.hide_render = not c.get("beams", False)
            w.mist_settings.falloff = c.get("falloff", "QUADRATIC")
        c["pre"] = pre
    return cams


HAZE = {}


TMP = os.environ.get("NOIR_TMP", "")


def wait_for_disk(min_gb=4.0):
    """Pause (not fail) while the disk is nearly full; other agents render on this machine too."""
    import shutil
    while shutil.disk_usage(os.path.expanduser("~")).free / 1e9 < min_gb:
        print(f"DISK low ({shutil.disk_usage(os.path.expanduser('~')).free / 1e9:.1f} GB) - waiting", flush=True)
        time.sleep(30)


def clean_tmp():
    """Delete finished Cycles tile buffers only; Blender's live session folder must stay."""
    if TMP and os.path.isdir(TMP):
        for root, _, files in os.walk(TMP):
            for f in files:
                if f.startswith("cycles-tile-buffer"):
                    try:
                        os.remove(os.path.join(root, f))
                    except OSError:
                        pass


def main():
    if TMP:
        os.makedirs(TMP, exist_ok=True)
        bpy.context.preferences.filepaths.temporary_directory = TMP
    t0 = time.time()
    setup_render()
    setup_world()
    ng, mix, amt = setup_compositor()
    HAZE["amt"] = amt
    HAZE["mix"] = mix
    if ARGS["layout"] == "test":
        cams = layout_test()
    else:
        cams = layout_city_full()
    print("FACES_BY_LOD", STATS)
    print(f"BUILD {time.time() - t0:.1f}s objects={len(bpy.data.objects)} "
          f"faces={sum(len(o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')}")
    out = ARGS["out"]
    if not os.path.isabs(out):
        out = os.path.join(os.getcwd(), out)
    os.makedirs(out, exist_ok=True)
    for name, cam in cams.items():
        if name not in ARGS["frames"]:
            continue
        SC.camera = cam["cam"] if isinstance(cam, dict) else cam
        if isinstance(cam, dict) and "pre" in cam:
            cam["pre"]()
        wait_for_disk()
        SC.render.filepath = os.path.join(out, f"frame_{name}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"RENDER {name} {time.time() - t:.1f}s -> {SC.render.filepath}")
        clean_tmp()


if __name__ == "__main__":
    main()
