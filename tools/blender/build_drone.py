# Builds Cadence's collection drone (owner: "model the new hover crafts"; a heavy ducted quad with
# presence, after rejecting the hover car). Original design: an armoured hex hull with a sensor
# head and one red eye, four swept arms to ducted fans with stator struts, an underslung
# searchlight on a yoke, and two folded grapple claws underneath: it's the crew that collects
# Pacers. About 3.2 m across.
#
#   blender -b -P tools/blender/build_drone.py -- assets/props/drone/collection_drone.glb [preview.png]
#
# Blender +Y is the drone's front and becomes Godot -Z. Rotors are separate objects named
# Rotor_0..3 with their origin on the spin axis (scripts/props/search_drone.gd spins them); the
# searchlight's lens centre is the empty "LightMount" (the SpotLight goes there).
import bpy, bmesh, sys, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "collection_drone.glb"
PREVIEW = argv[1] if len(argv) > 1 else ""

bpy.ops.wm.read_factory_settings(use_empty=True)

PALETTE = {  # name: (colour, roughness, metallic, emission)
    "armour": ((0.055, 0.058, 0.064), 0.42, 0.35, 0.0),   # graphite plates
    "frame": ((0.018, 0.019, 0.022), 0.6, 0.2, 0.0),     # recesses, struts, vents
    "metal": ((0.32, 0.33, 0.35), 0.3, 0.85, 0.0),       # rims, pistons, claws
    "marking": ((0.85, 0.84, 0.8), 0.5, 0.0, 0.0),       # bone-white Cadence stripe
    "eye": ((1.0, 0.06, 0.04), 0.3, 0.0, 6.0),           # the red eye
    "lens": ((0.9, 0.95, 1.0), 0.1, 0.0, 3.0),           # searchlight lens
    "blade": ((0.03, 0.03, 0.035), 0.5, 0.3, 0.0),
}
MATS = {}
for k, (c, rough, metal, emit) in PALETTE.items():
    m = bpy.data.materials.new(k)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*c, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*c, 1.0)
        b.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = (*c, 1.0)  # the Workbench preview's colour
    MATS[k] = m


def finish(o, mat, bevel=0.0, segs=2, name=None):
    o.data.materials.append(MATS[mat])
    if name:
        o.name = name
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width = bevel
        md.segments = segs
        md.limit_method = "ANGLE"
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="bevel")
    for p in o.data.polygons:
        p.use_smooth = False
    return o


def box(size, loc, mat, bevel=0.03, rot=(0, 0, 0), name=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    return finish(o, mat, bevel, name=name)


def cyl(r, depth, loc, mat, verts=24, rot=(0, 0, 0), bevel=0.02, r2=None, name=None):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r if r2 is None else r2, depth=depth, location=loc, rotation=rot)
    return finish(bpy.context.object, mat, bevel, name=name)


def ring(r_out, r_in, depth, loc, mat, verts=40, name=None):
    """A tube: the fan duct."""
    bm = bmesh.new()
    for z in (-depth / 2, depth / 2):
        pass
    outer_b = [bm.verts.new((r_out * math.cos(a), r_out * math.sin(a), -depth / 2)) for a in [2 * math.pi * i / verts for i in range(verts)]]
    outer_t = [bm.verts.new((r_out * 0.94 * math.cos(a), r_out * 0.94 * math.sin(a), depth / 2)) for a in [2 * math.pi * i / verts for i in range(verts)]]
    inner_b = [bm.verts.new((r_in * math.cos(a), r_in * math.sin(a), -depth / 2)) for a in [2 * math.pi * i / verts for i in range(verts)]]
    inner_t = [bm.verts.new((r_in * 1.02 * math.cos(a), r_in * 1.02 * math.sin(a), depth / 2)) for a in [2 * math.pi * i / verts for i in range(verts)]]
    for i in range(verts):
        j = (i + 1) % verts
        bm.faces.new((outer_b[i], outer_b[j], outer_t[j], outer_t[i]))
        bm.faces.new((inner_b[j], inner_b[i], inner_t[i], inner_t[j]))
        bm.faces.new((outer_t[i], outer_t[j], inner_t[j], inner_t[i]))
        bm.faces.new((inner_b[i], inner_b[j], outer_b[j], outer_b[i]))
    me = bpy.data.meshes.new(name or "duct")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name or "duct", me)
    bpy.context.collection.objects.link(o)
    o.location = loc
    return finish(o, mat, 0.0, name=name)


def hexhull(rx, ry, h, loc, mat, taper=0.8, name=None):
    """A flattened hex prism, narrower on top: the hull."""
    bm = bmesh.new()
    pts = [(1.0, 0.0), (0.55, 1.0), (-0.55, 1.0), (-1.0, 0.0), (-0.55, -1.0), (0.55, -1.0)]
    bot = [bm.verts.new((px * rx, py * ry, -h / 2)) for (px, py) in pts]
    top = [bm.verts.new((px * rx * taper, py * ry * taper, h / 2)) for (px, py) in pts]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(6):
        j = (i + 1) % 6
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    me = bpy.data.meshes.new(name or "hull")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name or "hull", me)
    bpy.context.collection.objects.link(o)
    o.location = loc
    return finish(o, mat, 0.035, name=name)


# ---- Hull: armoured hex body, a dorsal plate, a ventral keel ------------------------------------
hexhull(0.78, 1.15, 0.5, (0, 0, 0), "armour", name="hull")
hexhull(0.52, 0.85, 0.16, (0, -0.05, 0.32), "armour", taper=0.75, name="dorsal")
box((0.6, 1.5, 0.18), (0, 0, -0.32), "frame", 0.02, name="keel")
# Bone-white Cadence stripe down the spine, and two short side stripes.
box((0.08, 1.1, 0.012), (0, -0.05, 0.405), "marking", 0.0)
for sx in (-1, 1):
    box((0.012, 0.5, 0.07), (sx * 0.735, 0.15, 0.04), "marking", 0.0)
# Vent grilles on the flanks.
for sx in (-1, 1):
    for k in range(4):
        box((0.02, 0.07, 0.26), (sx * 0.68, -0.45 + k * 0.12, 0.0), "frame", 0.0)

# ---- Sensor head and the red eye ----------------------------------------------------------------
box((0.78, 0.46, 0.36), (0, 1.25, -0.03), "armour", 0.06, rot=(0.25, 0, 0), name="head")
box((0.58, 0.07, 0.12), (0, 1.49, -0.01), "frame", 0.01, rot=(0.25, 0, 0))     # visor slot
cyl(0.07, 0.04, (0, 1.52, -0.01), "eye", 16, rot=(math.pi / 2 - 0.25, 0, 0), bevel=0.0, name="eye")
for sx in (-1, 1):
    cyl(0.035, 0.05, (sx * 0.2, 1.515, -0.02), "metal", 12, rot=(math.pi / 2 - 0.25, 0, 0), bevel=0.0)  # flanking sensors

# ---- Arms, ducts, stators, rotors ----------------------------------------------------------------
HUBS = [(-1.45, 1.0), (1.45, 1.0), (-1.45, -1.05), (1.45, -1.05)]
TILT = 0.14  # ducts canted outward: a heavier, more deliberate stance
for i, (hx, hy) in enumerate(HUBS):
    sx, sy = math.copysign(1, hx), math.copysign(1, hy)
    # Swept arm: from the hull's shoulder out to the duct's inner edge, a little upward.
    ax0, ay0 = sx * 0.6, sy * 0.55
    ax1, ay1 = hx - sx * 0.42, hy - sy * 0.32
    mid = ((ax0 + ax1) / 2, (ay0 + ay1) / 2, 0.08)
    ln = math.hypot(ax1 - ax0, ay1 - ay0)
    ang = math.atan2(ay1 - ay0, ax1 - ax0)
    box((ln + 0.12, 0.24, 0.16), mid, "armour", 0.03, rot=(0, 0, ang))
    box((ln * 0.8, 0.07, 0.06), (mid[0], mid[1], mid[2] - 0.11), "metal", 0.01, rot=(0, 0, ang))  # piston under the arm
    # The duct: a thick ring, a bright rim, three stator struts and a motor hub.
    duct_parts = [ring(0.5, 0.42, 0.3, (hx, hy, 0.12), "armour", name=f"duct_{i}"),
                  ring(0.51, 0.48, 0.04, (hx, hy, 0.27), "metal", name=f"rim_{i}")]
    for k in range(3):
        a = k * 2 * math.pi / 3 + 0.3
        duct_parts.append(box((0.42, 0.035, 0.05), (hx + math.cos(a) * 0.21, hy + math.sin(a) * 0.21, 0.0), "frame", 0.0, rot=(0, 0, a)))
    duct_parts.append(cyl(0.09, 0.16, (hx, hy, 0.04), "frame", 16, bevel=0.01))
    for o in duct_parts[:2]:  # cant the duct and its rim outward (both built at the duct centre)
        o.rotation_euler = (sy * TILT * 0.5, -sx * TILT, 0)
    # Rotor: three blades and a spinner, origin on the spin axis.
    blades = []
    for k in range(3):
        a = k * 2 * math.pi / 3
        b = box((0.38, 0.08, 0.012), (hx + math.cos(a) * 0.2, hy + math.sin(a) * 0.2, 0.15), "blade", 0.004, rot=(0.18, 0, a))
        blades.append(b)
    sp = cyl(0.07, 0.07, (hx, hy, 0.17), "metal", 16, r2=0.03, bevel=0.0)
    blades.append(sp)
    bpy.ops.object.select_all(action="DESELECT")
    for b in blades:
        b.select_set(True)
    bpy.context.view_layer.objects.active = sp
    bpy.ops.object.join()
    rot = bpy.context.object
    rot.name = f"Rotor_{i}"
    bpy.context.scene.cursor.location = (hx, hy, 0.16)
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")

# ---- The searchlight: a yoke under the head, a drum with a bright lens ---------------------------
box((0.5, 0.14, 0.1), (0, 0.7, -0.46), "frame", 0.02)
for sx in (-1, 1):
    box((0.06, 0.12, 0.28), (sx * 0.24, 0.7, -0.58), "metal", 0.01)
cyl(0.2, 0.34, (0, 0.76, -0.66), "armour", 24, rot=(math.pi / 2 + 0.5, 0, 0), bevel=0.02)
cyl(0.17, 0.02, (0, 0.92, -0.75), "lens", 24, rot=(math.pi / 2 + 0.5, 0, 0), bevel=0.0, name="lens")
bpy.ops.object.empty_add(location=(0, 0.94, -0.76))
bpy.context.object.name = "LightMount"

# ---- Grapple claws, folded up under the keel -----------------------------------------------------
for sx in (-1, 1):
    box((0.07, 0.07, 0.38), (sx * 0.18, -0.35, -0.45), "metal", 0.01, rot=(0.5, 0, 0))
    box((0.07, 0.3, 0.07), (sx * 0.18, -0.12, -0.62), "metal", 0.01, rot=(-0.3, 0, 0))
    box((0.06, 0.06, 0.16), (sx * 0.18, 0.02, -0.56), "frame", 0.01, rot=(0.6, 0, 0))

# ---- Merge: everything but the rotors into one body (performance: ~60 parts were ~60 draw calls
# per drone; now one per material) ----------------------------------------------------------------
bpy.ops.object.select_all(action="DESELECT")
body = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Rotor_")]
for o in body:
    o.select_set(True)
bpy.context.view_layer.objects.active = body[0]
bpy.ops.object.join()
bpy.context.object.name = "Body"

# ---- Export ----------------------------------------------------------------------------------------
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_apply=True, export_yup=True)
print("wrote", OUT)

if PREVIEW:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 900
    scene.render.resolution_y = 600
    bpy.ops.object.camera_add(location=(3.3, 4.2, -1.9))  # from below and in front: how you see it
    cam = bpy.context.object
    d = Vector((0, 0, -0.1)) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.world = bpy.data.worlds.new("w")
    scene.world.color = (0.16, 0.19, 0.21)
    scene.render.filepath = PREVIEW
    bpy.ops.render.render(write_still=True)
    print("preview", PREVIEW)
