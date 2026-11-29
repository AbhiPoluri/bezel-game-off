"""Bezel art direction: cyberpunk synthwave city -- concept frame builder.

Usage (headless):
  Blender -b -P tools/blender/art_synth/build_scene.py -- <frame 1|2|3> <out.png> [pct=50] [samples=96]

Each frame dresses its own layout from the shared kit (kit_*.py): the detail budget goes where
the lens looks. Nothing is downloaded; every mesh and material is generated here.
"""
import math
import os
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import kit_core as K  # noqa: E402
import kit_materials as M  # noqa: E402
import kit_sky as S  # noqa: E402
import kit_tower as T  # noqa: E402

try:
    import kit_props as P  # noqa: E402
    import kit_signs as G  # noqa: E402
except ImportError:  # during early passes
    P = G = None

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["3", "/tmp/frame.png"]
FRAME = int(argv[0])
OUT = os.path.abspath(argv[1])
PCT = int(argv[2]) if len(argv) > 2 else 50
SAMPLES = int(argv[3]) if len(argv) > 3 else 96


def setup_render():
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"
    p.get_devices()
    for d in p.devices:
        d.use = d.type == "METAL"
    s.cycles.device = "GPU"
    s.cycles.samples = SAMPLES
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 4
    s.cycles.diffuse_bounces = 2
    s.cycles.glossy_bounces = 2
    s.cycles.transmission_bounces = 2
    s.cycles.volume_bounces = 0
    s.cycles.transparent_max_bounces = 4
    s.cycles.sample_clamp_indirect = 6.0
    s.cycles.volume_step_rate = 4.0
    s.cycles.use_auto_tile = True
    s.cycles.tile_size = 512
    s.render.use_persistent_data = False
    s.render.resolution_x, s.render.resolution_y = 1920, 1080
    s.render.resolution_percentage = PCT
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Punchy"
    s.view_settings.exposure = 0.0
    s.render.filepath = OUT
    s.render.image_settings.file_format = "PNG"


SAT = [1.22]


def compositor(bloom=0.55, size=7):
    s = bpy.context.scene
    ng = bpy.data.node_groups.new("comp", "CompositorNodeTree")
    s.compositing_node_group = ng
    rl = ng.nodes.new("CompositorNodeRLayers")
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Strength"].default_value = bloom
    gl.inputs["Threshold"].default_value = 0.8
    try:
        gl.inputs["Size"].default_value = size
    except TypeError:
        gl.inputs["Size"].default_value = size / 9.0
    ld = ng.nodes.new("CompositorNodeLensdist")
    try:
        ld.inputs["Dispersion"].default_value = 0.012
        ld.inputs["Distortion"].default_value = -0.01
    except KeyError:
        pass
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    go = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
    hs = ng.nodes.new("CompositorNodeHueSat")
    hs.inputs["Saturation"].default_value = SAT[0]
    cc = ng.nodes.new("CompositorNodeCurveRGB")
    cm = cc.mapping.curves[3]
    cm.points[0].location = (0.0, 0.0)
    cm.points[1].location = (1.0, 1.0)
    cm.points.new(0.25, 0.19)
    cm.points.new(0.75, 0.8)
    cc.mapping.update()
    ng.links.new(gl.outputs[0], hs.inputs["Image"])
    ng.links.new(hs.outputs[0], cc.inputs["Image"])
    ng.links.new(cc.outputs[0], ld.inputs[0])
    ng.links.new(ld.outputs[0], go.inputs[0])


def camera(loc, look_at, lens=28.0, name="cam"):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 6000
    ob = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(look_at) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = ob
    return ob


ACCENTS = ["pink", "cyan", "magenta", "rush", "still", "pink", "blue", "drift", "redline", "violet"]


def city_field(r, x_range, y_range, cell, h_fn, seed0, skip=None, near_y=None, kinds=None):
    """Scatter buildings on a jittered lot grid; height and type come from h_fn(x, y, r)."""
    out = []
    seed = seed0
    y = y_range[0]
    while y < y_range[1]:
        x = x_range[0]
        while x < x_range[1]:
            seed += 1
            w = cell * r.uniform(0.55, 0.85)
            d = cell * r.uniform(0.55, 0.85)
            cx = x + cell / 2 + r.uniform(-0.1, 0.1) * cell
            cy = y + cell / 2 + r.uniform(-0.1, 0.1) * cell
            if skip and skip(cx, cy):
                x += cell
                continue
            h = h_fn(cx, cy, r)
            if h <= 0:
                x += cell
                continue
            acc = ACCENTS[seed % len(ACCENTS)]
            near = near_y is not None and cy < near_y
            fp = K.rect(cx, cy, w, d)
            if r.random() < 0.25:
                fp = K.lshape(cx, cy, w, d, w * 0.35, d * 0.35)
            if h > 90:
                nl = 2 if r.random() < 0.12 else (1 if r.random() < 0.45 else 0)
                ob, roofs = T.spire(fp, h, seed, accent=acc, accent2=ACCENTS[(seed + 3) % len(ACCENTS)], near=near, neon_level=nl)
            elif h > 40 and min(w, d) > 16:
                ob, roofs = T.slab(fp, h, seed, accent=acc, near=near)
            else:
                ob, roofs = T.stack(fp, h, seed, accent=acc, near=near)
            out.append((ob, roofs, (cx, cy, w, d, h)))
            x += cell
        y += cell
    return out


# --------------------------------------------------------------------------------------
# Frame 3: skyline against the synthwave sun
# --------------------------------------------------------------------------------------
def frame_skyline():
    """Telephoto across the city: big banded sun low behind the core, haze layering."""
    r = K.rng(3003)
    cam = Vector((0, -1400, 70))
    sun_dir = Vector((0.0, 1.0, 0.13)).normalized()
    M.NEON_GAIN[0] = 0.6
    S.world(sun_dir=tuple(sun_dir), strength=0.9)
    K.NEON_SCALE[0] = 2.8
    S.sun_disc(cam + sun_dir * 6000, 560, -sun_dir, bands=8)
    wmb = K.MB("harbour")
    wmb.face([(-4000, -1500, 0.2), (4000, -1500, 0.2), (4000, -330, 0.2), (-4000, -330, 0.2)], M.water())
    wmb.build()
    # quay: stepped concrete edge, lamp standards whose reflections streak across the water
    q = K.MB("quay")
    conc = M.concrete(0.07, 0.6)
    q.prism([(-4000, -330), (4000, -330), (4000, -300), (-4000, -300)], -2, 4.0, conc)
    q.prism([(-4000, -336), (4000, -336), (4000, -330), (-4000, -330)], -2, 1.6, conc)
    lamp = M.neon("amber", 25.0)
    rail = M.metal("#202028", 0.4, seams=False, name="rail")
    for i in range(-60, 61):
        x = i * 26.0
        q.beam((x, -326, 4.0), (x, -326, 11.0), 0.3, 0.3, rail)
        q.tube([(x - 0.9, -326, 11.0), (x + 0.9, -326, 11.0)], 0.22, M.neon(["pink", "cyan", "amber"][i % 3], 25.0))
    q.build()
    S.retro_grid((0, 3400), 3600, z=-0.5, cell=70.0)

    def h_fn(x, y, r):
        core = math.exp(-((x / 520.0) ** 2)) * math.exp(-(((y - 900) / 500.0) ** 2))
        roll = r.random()
        base = 16 + 70 * roll ** 1.6
        if abs(x) < 60 and 300 < y < 700:
            return 0
        tall = 420 * core * r.uniform(0.35, 1.1) if r.random() < 0.55 else 0
        return max(base, tall)

    city_field(r, (-1500, 1500), (-300, 1900), 52.0, h_fn, 5000, skip=lambda x, y: abs(x) > 300 + (y + 1400) * 0.75 or (y < -150 and r.random() < 0.3))
    # waterfront landmarks: mid-rise spires stepping the front row so it isn't a wall
    for i, (cx, h, acc, cr) in enumerate([(-610, 150, "cyan", "stepped"), (-330, 120, "pink", "blade"), (-90, 175, "still", "slope"),
                                          (300, 140, "magenta", "halo"), (560, 190, "rush", "blade"), (820, 110, "pink", "stepped"), (-880, 130, "drift", "halo")]):
        T.spire(K.chamfer(K.rect(cx, -250 + (i % 3) * 30, 34, 30), 3.0), h, 600 + i, accent=acc, accent2="pink", neon_level=1, crown=cr, lit=0.3)
    heroes = [(-190, 640, 470, 71, "pink", "slope"), (210, 760, 520, 72, "cyan", "blade"),
              (-470, 1040, 380, 73, "rush", "halo"), (520, 1120, 420, 74, "magenta", "stepped"),
              (40, 1300, 360, 75, "still", "halo")]
    for cx, cy, h, seed, acc, cr in heroes:
        T.spire(K.chamfer(K.lshape(cx, cy, 58, 50, 20, 16), 4.0), h * 0.85, seed, accent=acc, accent2="pink", neon_level=2, crown=cr, lit=0.22, hero=True)
    S.fog_volume(((-2600, -1300, -5), (2600, 2600, 700)), density=0.0011, height=180, tint="#c86aff", glow=0.0)
    camera(tuple(cam), (0, 1200, 200), lens=52)
    compositor(0.7, 8)


# --------------------------------------------------------------------------------------
# Shared pieces for the close shots
# --------------------------------------------------------------------------------------
def far_city(r, cam, sun_dir, x_range, y_range, skip, seed0=7000, neon_scale=1.6, heroes=(), sun_lane=120.0):
    K.NEON_SCALE[0] = neon_scale

    def h_fn(x, y, r):
        dist = (Vector((x, y)) - Vector((cam.x, cam.y))).length
        core = math.exp(-(((dist - 900) / 450.0) ** 2))
        base = 14 + 46 * r.random() ** 1.8
        tall = 380 * core * r.uniform(0.3, 1.1) if r.random() < 0.5 else 0
        # keep a sight-line to the sun: low buildings along the sun's bearing
        t = (Vector((x, y)) - Vector((cam.x, cam.y))).dot(Vector((sun_dir.x, sun_dir.y)).normalized())
        lat = abs((Vector((x, y)) - Vector((cam.x, cam.y)) - Vector((sun_dir.x, sun_dir.y)).normalized() * t).length)
        if t > 0 and lat < sun_lane + t * 0.08:
            return min(base, 40)
        return max(base, tall)

    city_field(r, x_range, y_range, 50.0, h_fn, seed0, skip=skip)
    for cx, cy, h, seed, acc, cr in heroes:
        T.spire(K.chamfer(K.lshape(cx, cy, 58, 50, 20, 16), 4.0), h * 0.85, seed, accent=acc, accent2="pink", neon_level=2, crown=cr, lit=0.22, hero=True)
    K.NEON_SCALE[0] = 1.0


def sun_lamp(sun_dir, color="#ff6a8a", strength=0.6):
    ld = bpy.data.lights.new("sunlamp", "SUN")
    ld.energy = strength
    ld.color = K.col(color)[:3]
    ld.angle = math.radians(2)
    ob = bpy.data.objects.new("sunlamp", ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.rotation_euler = (-Vector(sun_dir)).to_track_quat("-Z", "Y").to_euler()


def point(loc, color, energy, radius=0.3):
    ld = bpy.data.lights.new("pt", "POINT")
    ld.energy = energy
    ld.color = K.col(color)[:3]
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new("pt", ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.visible_camera = False
    ob.visible_glossy = False


def area(loc, look, color, energy, size):
    ld = bpy.data.lights.new("area", "AREA")
    ld.energy = energy
    ld.color = K.col(color)[:3]
    ld.size = size
    ob = bpy.data.objects.new("area", ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def roof_deck(mb, poly, z, r, lip_edge=None, lip_neon="still", neon_edges="pink", clear=None, density=1.0):
    """Wet membrane roof, parapets (low neon-lipped jump edge on lip_edge), dressed props."""
    from kit_core import offset as _off
    inner = _off(poly, -0.35)
    mb.face([(x, y, z + 0.02) for x, y in inner], M.wet_ground(0.035, 0.57, name="roofwet", seams=1.6))
    conc = M.concrete(0.08, 0.6)
    cap = M.metal("#2a2b31", 0.4, seams=False, name="coping")
    n = len(poly)
    outer = _off(poly, 0.0)
    inn = _off(poly, -0.35)
    for i in range(n):
        low = (i == lip_edge)
        h = 0.32 if low else 1.05
        a, b = outer[i], outer[(i + 1) % n]
        c, d = inn[(i + 1) % n], inn[i]
        mb.prism([a, b, c, d], z, z + h, conc, top=cap, perimeter_uv=False)
        if low:
            e0 = Vector(b) - Vector(a)
            L0 = e0.length
            ed0 = e0 / L0
            inw = Vector((-ed0.y, ed0.x))
            paint_y = M.chevron_paint("drift")
            for k in range(int(L0 / 0.9)):
                c0 = Vector(a) + ed0 * (0.45 + k * 0.9) + inw * 0.75
                tip = c0 + inw * -0.25
                pts = [tuple(c0 + ed0 * 0.32 + inw * 0.18), tuple(tip + ed0 * 0.0), tuple(c0 - ed0 * 0.32 + inw * 0.18),
                       tuple(c0 - ed0 * 0.32 + inw * 0.36), tuple(tip + inw * 0.2), tuple(c0 + ed0 * 0.32 + inw * 0.36)]
                mb.prism(pts, z + 0.02, z + 0.035, paint_y, top=paint_y)
            mb.tube([(a[0] * 0.98 + d[0] * 0.02, a[1] * 0.5 + d[1] * 0.5, z + h + 0.06), (b[0] * 0.98 + c[0] * 0.02, b[1] * 0.5 + c[1] * 0.5, z + h + 0.06)], 0.03, M.neon(lip_neon, 6.0), segs=6)
        elif neon_edges:
            ra, rb = _off(poly, 0.06)[i], _off(poly, 0.06)[(i + 1) % n]
            mb.tube([(ra[0], ra[1], z - 0.3), (rb[0], rb[1], z - 0.3)], 0.04, M.neon(neon_edges, 9.0), segs=6)
    P.dress_roof(mb, poly, z, r, density=density, keep_clear=clear)


# --------------------------------------------------------------------------------------
# Frame 1: rooftop run, first person
# --------------------------------------------------------------------------------------
def frame_rooftop():
    r = K.rng(1001)
    sun_dir = Vector((0.16, 1.0, 0.06)).normalized()
    S.world(sun_dir=tuple(sun_dir), strength=1.3)
    cam = Vector((-1.6, -2.2, 0))
    S.sun_disc(Vector((0, 0, 0)) + sun_dir * 6000, 520, -sun_dir, bands=8)
    sun_lamp(sun_dir, "#ff6a7a", 2.5)
    M.NEON_GAIN[0] = 1.0
    area((0, -70, 75), (0, 10, 45), "#b04cff", 60000, 30)
    lane = lambda x, y: abs(x - 0.5) < 3.2
    # the run: roof A (camera) -> gap -> roof B (drop) -> gap -> roof C (climb, pad)
    obA, roofsA = T.slab(K.rect(0, -20, 26, 44), 48, 11, accent="pink")
    obB, roofsB = T.slab(K.rect(1.5, 25, 26, 28), 43, 12, accent="cyan")
    obC, roofsC = T.slab(K.rect(3, 68, 32, 38), 36.5, 13, accent="rush")
    mb = K.MB("run_roofs")
    pA, zA = roofsA[-1]
    pB, zB = roofsB[-1]
    pC, zC = roofsC[-1]
    near_cam = lambda x, y: lane(x, y) or (x - cam.x) ** 2 + (y - cam.y) ** 2 < 3.5 ** 2
    roof_deck(mb, pA, zA, r, lip_edge=_edge_facing(pA, (0, 1)), clear=near_cam, density=1.1)
    roof_deck(mb, pB, zB, r, lip_edge=_edge_facing(pB, (0, 1)), lip_neon="drift", clear=lambda x, y: lane(x, y) or (x + 6) ** 2 + (y - 30) ** 2 < 16 or (x - 5.0) ** 2 + (y - 25.0) ** 2 < 64, density=0.9)
    P.landing_pad(mb, (5.0, 25.0, zB + 0.75), 6.0, heading=math.pi / 2, accent="drift", edge="still")
    point((5.0, 25.0, zB + 6.0), "#ffb0e0", 1800, 1.5)
    # stair bulkhead on roof B: lit door, neon header, so the landing reads from across the gap
    bulk = M.corrugated("#5a5048", 0.8, name="bulkhead")
    mb.prism(K.rect(-6.5, 30, 4.2, 5.0), zB, zB + 3.4, bulk, top=M.metal("#2a2b31", 0.4, seams=False, name="coping"))
    mb.face([(-6.0, 27.48, zB + 0.1), (-4.6, 27.48, zB + 0.1), (-4.6, 27.48, zB + 2.3), (-6.0, 27.48, zB + 2.3)], M.emissive_flat("#ffb070", 6.0))
    mb.tube([(-8.4, 27.4, zB + 2.7), (-4.6, 27.4, zB + 2.7)], 0.05, M.neon("drift", 12.0), segs=6)
    point((-5.3, 26.0, zB + 2.0), "#ffb070", 400, 0.4)
    point((5.0, 20.0, zB + 3.0), "cyan", 500, 0.4)
    roof_deck(mb, pC, zC, r, lip_edge=None, neon_edges="rush", density=0.9)
    point((-6.5, 33, zB + 4.5), "cyan", 600, 0.5)
    # side duct run on roof A and a mast with cables crossing the gap
    P.duct_run(mb, [(-9.5, -38, zA + 0.6), (-9.5, -10, zA + 0.6), (-9.5, -4, zA + 2.2), (-9.5, 1.5, zA + 2.2)])
    P.duct_run(mb, [(9.0, -40, zA + 0.5), (9.0, -6, zA + 0.5)], 0.5, 0.5)
    T.lattice_mast(mb, (-10.5, 0.0, zA), 9.0, 1.4, M.metal("#141418", 0.5, seams=False, name="trim"), M.emissive_flat("redline", 30.0))
    for k in range(4):
        P.cable(mb, (-10.5, 0.0, zA + 8.6 - k * 0.5), (26.5, 18 + k * 3.0, zA + 6 + k * 1.2), sag=2.0 + k * 0.4)
    # neighbours: left low block with a blade sign rising past roof B, right tall tower with holo
    obL, roofsL = T.stack(K.rect(-31, 14, 22, 40), 36, 21, accent="cyan")
    G.blade_sign(mb, (-20.0, 6.0), (1, 0), 16.0, 3.2, ["pink", "cyan", "drift"], r, 33.0, depth_out=1.4, kind="chev")
    G.blade_sign(mb, (-20.0, 28.0), (1, 0), 10.0, 2.4, ["cyan", "pink", "rush"], r, 27.0, depth_out=1.2, kind="rings")
    obR, roofsR = T.spire(K.rect(40, 30, 26, 34), 118, 22, accent="magenta", accent2="cyan", neon_level=1, crown="halo", near=True)
    G.holo_panel(mb, (25.4, 22.0), (-1, 0), 11.0, 7.0, 54.0, "ring", "pink", "cyan", out=0.8)
    G.wall_neon(mb, (25.4, 36.0), (-1, 0), 58.0, "chev", 5.0, "cyan")
    G.wall_neon(mb, (25.4, 11.0), (-1, 0), 62.0, "tri", 4.0, "pink")
    point((22.0, 22.0, 57.0), "pink", 9000, 2.0)
    area((14.0, 4.0, 62.0), (27.0, 20.0, 52.0), "#7a6cff", 9000, 10)
    point((-8.0, -6.0, 50.5), "cyan", 600, 0.3)
    point((7.5, 4.0, 44.5), "drift", 500, 0.3)
    point((0.0, 2.6, 49.9), "pink", 250, 0.3)
    area((cam.x - 1.5, cam.y - 4.0, 54.5), (cam.x + 1.0, cam.y + 4.0, 49.0), "#c9a0ff", 900, 6)
    point((-16.0, 6.0, 42.0), "pink", 2500, 1.0)
    # a catwalk linking roof B to the left block
    P.catwalk(mb, (-20.0, 30.0, zB - 0.2), (-10.5, 30.0, zB - 0.2))
    # hand-placed set dressing framing the run on roof A (the edge we're about to leave)
    P.ac_unit(mb, (-6.4, 0.4, zA), rz=0.08)
    P.water_tank(mb, (-9.0, -6.0, zA), 1.7, 3.2)
    P.ac_unit(mb, (-8.2, -2.0, zA), rz=-0.04)
    P.vent_stack(mb, (2.6, 0.8, zA), 0.22, 1.1)
    P.vent_stack(mb, (3.3, 0.4, zA), 0.18, 0.8)
    P.mushroom_fan(mb, (6.0, -0.5, zA), 0.8)
    P.dish(mb, (9.0, -8.0, zA), 1.3, 1.7, 0.6)
    mb.build(bevel=0.02)
    # the drop: street far below between the roofs
    gmb = K.MB("street")
    gmb.face([(-400, -200, 0), (400, -200, 0), (400, 300, 0), (-400, 300, 0)], M.wet_ground(0.015, 0.45))
    gmb.build()
    # lower ring of blocks around the run so the city drops away, then the far city
    def skip(x, y):
        return (abs(x) < 60 and -70 < y < 100) or y < -60
    far_city(r, cam, sun_dir, (-1200, 1200), (-60, 1900), skip, heroes=[
        (-240, 640, 460, 81, "pink", "blade"), (430, 720, 520, 82, "cyan", "slope"),
        (-560, 1000, 380, 83, "rush", "halo"), (-60, 1400, 330, 84, "magenta", "stepped")])
    S.fog_volume(((-1500, -200, -5), (1500, 2200, 600)), density=0.0016, height=120, tint="#c86aff")
    S.fog_volume(((-300, -100, 0), (300, 400, 28)), density=0.01, height=10, tint="#ff3fa0", glow=0.06, name="streetglow")
    camera((cam.x, cam.y, zA + 1.7), (2.0, 50, zA - 5.0), lens=20)
    compositor(0.6, 7)


def _edge_facing(poly, d):
    best, bi = -1e9, 0
    for i in range(len(poly)):
        a, b = Vector(poly[i]), Vector(poly[(i + 1) % len(poly)])
        e = (b - a).normalized()
        n = Vector((e.y, -e.x))
        v = n.dot(Vector(d))
        if v > best:
            best, bi = v, i
    return bi


# --------------------------------------------------------------------------------------
# Frame 2: looking down from a roof edge into a neon street canyon
# --------------------------------------------------------------------------------------
def frame_canyon():
    r = K.rng(2002)
    sun_dir = Vector((0.1, 1.0, 0.05)).normalized()
    S.world(sun_dir=tuple(sun_dir), strength=1.0)
    M.NEON_GAIN[0] = 1.0
    HALF = 7.5      # half road width
    WALK = 3.5      # sidewalk
    face_x = HALF + WALK
    signs = K.MB("canyon_signs")
    street = K.MB("canyon_street")
    pal_sets = [["pink", "cyan", "drift"], ["cyan", "magenta", "still"], ["magenta", "pink", "rush"],
                ["rush", "cyan", "pink"], ["redline", "pink", "drift"], ["still", "magenta", "cyan"]]
    shop_cols = ["#ff3f9a", "#ff8a3c", "#38e8ff", "#b04cff", "#ffd27a", "#ff5a5a"]
    lights = []
    # facade rows both sides
    for side in (-1, 1):
        y = -6.0
        k = 0
        while y < 420:
            w = r.uniform(14, 26)
            d = r.uniform(16, 24)
            far = y > 140
            h = r.uniform(32, 74) if y < 200 else r.uniform(18, 40)
            x_in = side * (face_x + d)
            x0, x1 = sorted((side * face_x, x_in))
            fp = K.rect((x0 + x1) / 2, y + w / 2, x1 - x0, w)
            seed = 9000 + k * 2 + (side > 0)
            acc = ACCENTS[seed % len(ACCENTS)]
            if h > 100:
                T.spire(fp, h, seed, accent=acc, accent2="cyan", neon_level=1)
            else:
                T.stack(fp, h, seed, accent=acc, jitter_m=0.25, near=y < 120)
            P.shopfront(street, side * (face_x + 0.5), side * face_x, y + 0.5, y + w - 0.5, -side, r, shop_cols)
            # signs on this facade (street-facing), layered in height and depth
            n = (-side, 0)
            wall = side * (face_x + 0.3)
            for _ in range(r.randint(1, 3)):
                sy = y + r.uniform(2, w - 2)
                sz = r.uniform(6, min(h - 8, 42))
                pal = r.choice(pal_sets)
                kind = r.random()
                if kind < 0.5:
                    sh = r.uniform(6, 15)
                    dout = r.uniform(0.6, 2.2)
                    G.blade_sign(signs, (wall, sy), n, sh, r.uniform(1.6, 3.0), pal, r, sz, depth_out=dout)
                    lights.append(((wall - side * (dout + 1.5), sy, sz + sh / 2), pal[0], 120 * sh))
                elif kind < 0.75:
                    G.holo_panel(signs, (wall, sy), n, r.uniform(4, 8), r.uniform(3, 5), sz, r.choice(["chev", "ring", "grid", "wave", "bars"]), pal[0], pal[1], out=0.5)
                    lights.append(((wall - side * 2.5, sy, sz + 2.0), pal[0], 1200))
                else:
                    G.wall_neon(signs, (wall, sy), n, sz, r.choice(["ring", "arrow", "chev", "tri", "zig"]), r.uniform(2.5, 5), pal[0])
                    lights.append(((wall - side * 1.5, sy, sz), pal[0], 500))
            y += w + r.choice([0.0, 0.0, 2.5])
            k += 1
    # street lamps, both kerbs, staggered
    for i in range(24):
        yy = 6 + i * 17
        sd = -1 if i % 2 else 1
        P.street_lamp(street, (sd * (HALF + 0.6), yy, 0.15), (-sd, 0), "white" if i % 3 else "cyan")
    # kerbs + sidewalks
    conc = M.concrete(0.06, 0.8)
    for sd in (-1, 1):
        x0, x1 = sorted((sd * HALF, sd * face_x))
        street.prism([(x0, -40), (x1, -40), (x1, 440), (x0, 440)], 0, 0.15, M.wet_ground(0.03, 0.5, name="walk", seams=1.2))
        kx = sd * HALF
        street.tube([(kx, -40, 0.17), (kx, 440, 0.17)], 0.03, M.neon("still" if sd < 0 else "pink", 6.0), segs=5)
    street.face([(-HALF, -40, 0.0), (HALF, -40, 0.0), (HALF, 440, 0.0), (-HALF, 440, 0.0)], M.wet_ground(0.012, 0.42, name="road"))
    # lane dashes (modeled), gear-coloured median rail
    for i in range(60):
        yy = -30 + i * 8
        for lx in (-HALF / 2, HALF / 2):
            street.prism(K.rect(lx, yy, 0.15, 3.0), 0.0, 0.012, M.chevron_paint("white"), top=M.chevron_paint("white"))
    street.tube([(0, -40, 0.12), (0, 440, 0.12)], 0.05, M.neon("rush", 8.0), segs=6)
    # cars with light streaks
    cars = [(-3.6, 13, math.pi / 2), (-3.6, 30, math.pi / 2), (3.6, 38, -math.pi / 2), (3.6, 52, -math.pi / 2), (-1.8, 66, math.pi / 2),
            (-3.6, 84, math.pi / 2), (3.6, 96, -math.pi / 2), (3.6, 118, -math.pi / 2), (-3.6, 140, math.pi / 2), (-3.6, 160, math.pi / 2),
            (3.6, 185, -math.pi / 2), (3.6, 210, -math.pi / 2), (-3.6, 240, math.pi / 2)]
    for i, (lx, yy, hd) in enumerate(cars):
        P.pod_car(street, (lx, yy, 0.0), hd, glow=["pink", "cyan", "rush", "still"][i % 4])
    # catwalks and cables across the canyon
    for yy, zz in [(46, 24.0), (98, 36.0), (150, 18.0), (230, 30.0)]:
        P.catwalk(signs, (-face_x - 0.2, yy, zz), (face_x + 0.2, yy + r.uniform(-4, 4), zz), width=1.8)
        signs.tube([(-face_x, yy, zz - 0.5), (face_x, yy, zz - 0.5)], 0.05, M.neon(r.choice(["pink", "cyan", "drift"]), 10.0), segs=6)
    for i in range(36):
        yy = r.uniform(-4, 300)
        z0 = r.uniform(10, 50)
        P.cable(signs, (-face_x - 0.3, yy, z0), (face_x + 0.3, yy + r.uniform(-12, 12), z0 + r.uniform(-6, 6)), sag=r.uniform(1.0, 3.5), r=r.choice([0.025, 0.04, 0.06]))
    # foreground layer: big blades on the near facades at about our height, framing the shot
    G.blade_sign(signs, (-(face_x + 0.3), 9.0), (1, 0), 15.0, 3.4, ["pink", "cyan", "drift"], r, 36.0, depth_out=1.0, kind="chev")
    lights.append(((-(face_x - 3.0), 9.0, 43.0), "pink", 2500))
    G.blade_sign(signs, ((face_x + 0.3), 16.0), (-1, 0), 18.0, 3.0, ["cyan", "magenta", "still"], r, 30.0, depth_out=1.4, kind="rings")
    lights.append(((face_x - 3.2, 16.0, 39.0), "cyan", 2500))
    G.holo_panel(signs, (-(face_x + 0.3), 26.0), (1, 0), 9.0, 5.5, 22.0, "wave", "magenta", "cyan", out=0.6)
    lights.append(((-(face_x - 3.0), 26.0, 25.0), "magenta", 1800))
    G.blade_sign(signs, ((face_x + 0.3), 4.0), (-1, 0), 9.0, 2.2, ["drift", "pink", "rush"], r, 46.0, depth_out=0.8, kind="bars")
    lights.append(((face_x - 2.4, 4.0, 50.0), "drift", 1500))
    area((0, 120, 110), (0, 120, 0), "#9a5cff", 220000, 40)
    area((6.0, 20.0, 40.0), (-12.0, 20.0, 34.0), "#ff4fb0", 14000, 16)
    area((-6.0, 24.0, 38.0), (12.0, 24.0, 32.0), "#38c8ff", 14000, 16)
    # the roof we stand on: across the head of the street, our edge at y = -6
    near = K.MB("near_roof")
    zr = 58.0
    T.slab(K.rect(0, -26, 40, 40), zr - 1.1, 31, accent="pink")
    roof_poly = K.rect(0, -26, 40, 40)
    roof_deck(near, roof_poly, zr, r, lip_edge=_edge_facing(roof_poly, (0, 1)), lip_neon="pink", clear=lambda x, y: y > -14, density=0.5)
    P.ac_unit(near, (-6.5, -9.0, zr), rz=0.1)
    P.cable(near, (-5.0, -6.2, zr + 0.5), (-face_x, 30, 40), sag=2.0, r=0.05)
    P.cable(near, (4.0, -6.2, zr + 0.3), (face_x, 22, 34), sag=2.5, r=0.04)
    near.build(bevel=0.02)
    signs.build()
    street.build()
    for loc, c, e in lights:
        if loc[1] < 300:
            point(loc, c, e, 0.8)
    # practical lights for bounce on the wet road
    for i in range(14):
        yy = 10 + i * 22
        point((r.choice([-1, 1]) * r.uniform(4, 8), yy, r.uniform(6, 22)), ["cyan", "pink", "amber", "rush", "still", "magenta", "blue"][i % 7], r.uniform(2000, 4500), 1.5)
    # skyline beyond the end of the street
    far_city(r, Vector((0, -10, 0)), sun_dir, (-900, 900), (440, 1800), None, neon_scale=1.6, heroes=[
        (-60, 760, 420, 91, "pink", "blade"), (160, 1000, 480, 92, "cyan", "halo")], sun_lane=0.0)
    S.fog_volume(((-60, -30, 0), (60, 460, 80)), density=0.0045, height=26, tint="#e070ff", glow=0.0, name="canyonfog")
    S.fog_volume(((-1200, 440, 0), (1200, 2000, 500)), density=0.002, height=120, tint="#c86aff", name="farfog")
    camera((-1.8, -5.0, zr + 1.9), (0.5, 140.0, 22.0), lens=22)
    compositor(0.65, 7)


FRAMES = {1: frame_rooftop, 2: frame_canyon, 3: frame_skyline}


def main():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_render()
    FRAMES[FRAME]()
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"BUILD {time.time() - t0:.1f}s objects={len(bpy.data.objects)} faces={tris} materials={len(bpy.data.materials)}", flush=True)
    t1 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"RENDER {time.time() - t1:.1f}s -> {OUT}", flush=True)


main()
