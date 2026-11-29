# Builds the Bezel courier: a chunky original runner with mechanical hands, rigged with a
# humanoid skeleton (Godot SkeletonProfileHumanoid bone names) and 3 bones per finger.
#
#   blender -b -P tools/blender/build_courier.py -- assets/characters/courier.glb [preview.png]
#
# Conventions (checked by tools/blender/spike.py, 2026-11-13):
#   Blender +Y is the character's front and becomes Godot -Z (forward). Blender +X is the
#   character's right. Bones run along their local +Y. Arm, hand and finger bones have their
#   local Z on the back of the hand; leg bones have Z forward; the foot has Z up.
#   Every part is one rigid piece weighted 100% to one bone (mechanical look, no skinning
#   artefacts at the joints; joint caps hide the seams).
# Rest pose: T-pose, palms down, so fingers run along +-X and curl about their local X.
#
# Parts are joined into groups so the game can show or hide them per view:
#   head, body (torso, hips, shoulders), arm_l, arm_r, leg_l, leg_r.
import bpy, bmesh, sys, math
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "courier.glb"
PREVIEW = argv[1] if len(argv) > 1 else ""

bpy.ops.wm.read_factory_settings(use_empty=True)

# ---- Palette ---------------------------------------------------------------------------
PALETTE = {
    "suit": (1.0, 0.36, 0.07),      # courier orange, the one dominant colour
    "dark": (0.06, 0.065, 0.08),    # under-layer: collar, belt, boots, faceplate
    "metal": (0.32, 0.35, 0.4),     # gauntlets
    "glass": (0.7, 0.9, 1.0),       # helmet dome
    "glow": (0.45, 0.95, 1.0),      # lights
}
MATS = {}
for k, c in PALETTE.items():
    m = bpy.data.materials.new(k)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*c, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.55
    if k == "metal":
        bsdf.inputs["Metallic"].default_value = 0.6
    if k == "glass":
        bsdf.inputs["Alpha"].default_value = 0.22
        bsdf.inputs["Roughness"].default_value = 0.05
        m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
        m.diffuse_color = (*c, 0.25)
    if k == "glow":
        bsdf.inputs["Emission Color"].default_value = (*c, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 3.0
    if k != "glass":
        m.diffuse_color = (*c, 1.0)  # workbench preview
    MATS[k] = m

# ---- Skeleton ---------------------------------------------------------------------------
BONES = []  # (name, head, tail, parent, roll_axis)
UP, FWD = Vector((0, 0, 1)), Vector((0, 1, 0))


def bone(name, head, tail, parent=None, z=UP):
    BONES.append((name, Vector(head), Vector(tail), parent, Vector(z)))


bone("Hips", (0, 0, 0.92), (0, 0, 1.02), None, FWD)
bone("Spine", (0, 0, 1.02), (0, 0, 1.16), "Hips", FWD)
bone("Chest", (0, 0, 1.16), (0, 0, 1.40), "Spine", FWD)
bone("Neck", (0, 0, 1.40), (0, 0, 1.50), "Chest", FWD)
bone("Head", (0, 0, 1.50), (0, 0, 1.80), "Neck", FWD)

SH_X, ARM_Z = 0.21, 1.40
LEG_X = 0.145
UPPER, LOWER, PALM = 0.29, 0.27, 0.09
FINGERS = {  # name: (y offset at the knuckle, segment lengths)
    "Index": (0.036, (0.040, 0.029, 0.024)),
    "Middle": (0.012, (0.044, 0.031, 0.026)),
    "Ring": (-0.012, (0.041, 0.029, 0.024)),
    "Little": (-0.035, (0.034, 0.024, 0.020)),
}
SEG = ("Proximal", "Intermediate", "Distal")
THUMB_SEG = ("Metacarpal", "Proximal", "Distal")
THUMB_DIR = Vector((0.55, 0.82, -0.12)).normalized()
THUMB_LEN = (0.038, 0.032, 0.027)


def side_x(s, x):
    return x if s == "Right" else -x


for s in ("Left", "Right"):
    sx = 1 if s == "Right" else -1
    bone(s + "Shoulder", (sx * 0.05, 0, ARM_Z - 0.02), (sx * SH_X, 0, ARM_Z), "Chest")
    x0 = SH_X
    bone(s + "UpperArm", (sx * x0, 0, ARM_Z), (sx * (x0 + UPPER), 0, ARM_Z), s + "Shoulder")
    x1 = x0 + UPPER
    bone(s + "LowerArm", (sx * x1, 0, ARM_Z), (sx * (x1 + LOWER), 0, ARM_Z), s + "UpperArm")
    x2 = x1 + LOWER
    bone(s + "Hand", (sx * x2, 0, ARM_Z), (sx * (x2 + PALM), 0, ARM_Z), s + "LowerArm")
    xk = x2 + PALM
    for f, (fy, lens) in FINGERS.items():
        x = xk
        parent = s + "Hand"
        for i, L in enumerate(lens):
            n = "%s%s%s" % (s, f, SEG[i])
            bone(n, (sx * x, fy, ARM_Z), (sx * (x + L), fy, ARM_Z), parent)
            parent = n
            x += L
    # Thumb: from the palm's thumb side, angled forward and a little down.
    p = Vector((x2 + 0.02, 0.045, ARM_Z - 0.006))
    parent = s + "Hand"
    d = THUMB_DIR
    for i, L in enumerate(THUMB_LEN):
        q = p + d * L
        n = "%sThumb%s" % (s, THUMB_SEG[i])
        bone(n, (sx * p.x, p.y, p.z), (sx * q.x, q.y, q.z), parent)
        parent = n
        p = q
        d = (d + Vector((0.25, 0.0, 0.0))).normalized()  # curves toward the fingers
    # Legs.
    bone(s + "UpperLeg", (sx * LEG_X, 0, 0.92), (sx * LEG_X, 0, 0.5), "Hips", FWD)
    bone(s + "LowerLeg", (sx * LEG_X, 0, 0.5), (sx * LEG_X, 0, 0.11), s + "UpperLeg", FWD)
    bone(s + "Foot", (sx * LEG_X, 0, 0.11), (sx * LEG_X, 0.15, 0.035), s + "LowerLeg", UP)
    bone(s + "Toes", (sx * LEG_X, 0.15, 0.035), (sx * LEG_X, 0.24, 0.035), s + "Foot", UP)

arm_data = bpy.data.armatures.new("CourierRig")
rig = bpy.data.objects.new("CourierRig", arm_data)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
eb = {}
for name, h, t, parent, z in BONES:
    b = arm_data.edit_bones.new(name)
    b.head, b.tail = h, t
    b.align_roll(z)
    if parent:
        b.parent = eb[parent]
    eb[name] = b
bpy.ops.object.mode_set(mode="OBJECT")

# ---- Mesh helpers -----------------------------------------------------------------------
PARTS = {}  # group -> [objects]


def _finish(o, bone_name, mat, group):
    o.data.materials.append(MATS[mat])
    vg = o.vertex_groups.new(name=bone_name)
    vg.add([v.index for v in o.data.vertices], 1.0, "REPLACE")
    PARTS.setdefault(group, []).append(o)
    return o


def _orient(o, axis_from, axis_to):
    q = Vector(axis_from).rotation_difference(Vector(axis_to))
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = q @ o.rotation_quaternion


def rbox(group, bone_name, center, size, mat, bevel=0.35, rot_to=None):
    """Rounded box. rot_to: point its local +X along this direction."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    o = bpy.context.active_object
    o.scale = size
    if rot_to is not None:
        _orient(o, (1, 0, 0), rot_to)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    m = o.modifiers.new("bev", "BEVEL")
    m.width = min(size) * bevel * 0.5
    m.segments = 2
    m.limit_method = "NONE"
    bpy.ops.object.modifier_apply(modifier="bev")
    return _finish(o, bone_name, mat, group)


def cyl(group, bone_name, p0, p1, r0, mat, r1=None, verts=10):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r0, radius2=r1 if r1 is not None else r0,
                                    depth=d.length, location=(p0 + p1) * 0.5)
    o = bpy.context.active_object
    _orient(o, (0, 0, 1), d)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    m = o.modifiers.new("bev", "BEVEL")
    m.width = min(r0, r1 if r1 is not None else r0) * 0.25
    m.segments = 1
    m.limit_method = "ANGLE"
    bpy.ops.object.modifier_apply(modifier="bev")
    return _finish(o, bone_name, mat, group)


def sph(group, bone_name, center, size, mat, segs=12, rings=8):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=0.5, location=center)
    o = bpy.context.active_object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return _finish(o, bone_name, mat, group)


# ---- Soft-body helpers -------------------------------------------------------------------
# The suit is one blended surface: metaball capsules and ellipsoids melted together, turned
# into a mesh, smoothed, then skinned with automatic (heat) weights. That's what gives the
# big soft padded forms. Hard kit (gauntlets, boots, helmet) stays rigid per bone.


BULK = 1.5


def metaball_mesh(name, elements, resolution=0.012, threshold=0.6):
    mb = bpy.data.metaballs.new(name)
    mb.resolution = resolution
    mb.render_resolution = resolution
    mb.threshold = threshold
    ob = bpy.data.objects.new(name, mb)
    bpy.context.collection.objects.link(ob)
    for kind, co, radius, size, rot in elements:
        e = mb.elements.new(type=kind)
        e.co = co
        e.radius = radius * BULK  # a metaball's surface sits ~2/3 of its radius out at threshold 0.6
        e.stiffness = 2.0
        if size:
            e.size_x, e.size_y, e.size_z = size
        if rot is not None:
            e.rotation = rot
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target="MESH")
    me = bpy.context.active_object
    me.name = name
    return me


def capsule(a, b, r):
    """Metaball capsule between two points (Blender capsules run along local X)."""
    a, b = Vector(a), Vector(b)
    d = b - a
    q = Vector((1, 0, 0)).rotation_difference(d)
    return ("CAPSULE", (a + b) * 0.5, r, (d.length * 0.5, 1, 1), q)


def ball(c, r):
    return ("BALL", c, r, None, None)


def ellip(c, r, size):
    return ("ELLIPSOID", c, r, size, None)


SUIT = []
SUIT += [
    ellip((0, 0.015, 1.27), 0.25, (1.1, 0.85, 0.95)),   # barrel chest
    ball((0, 0.05, 1.12), 0.2),                          # belly
    ellip((0, 0.0, 0.97), 0.21, (1.05, 0.8, 0.7)),      # hips
    ellip((0, -0.03, 1.4), 0.17, (1.25, 0.8, 0.5)),     # shoulders / upper back
]
for sx in (1, -1):
    X = lambda x: sx * x
    SUIT += [
        ball((X(0.25), 0, 1.40), 0.13),                                    # shoulder puff
        capsule((X(0.27), 0, ARM_Z), (X(0.45), 0, ARM_Z), 0.09),           # upper sleeve
        ball((X(0.5), 0, ARM_Z), 0.085),                                   # elbow
        capsule((X(0.53), 0, ARM_Z), (X(0.68), 0, ARM_Z), 0.085),          # forearm sleeve
        capsule((X(LEG_X), 0, 0.84), (X(LEG_X), 0, 0.6), 0.1),            # thigh
        ball((X(LEG_X), 0.01, 0.5), 0.09),                                 # knee
        capsule((X(LEG_X), 0, 0.44), (X(LEG_X), 0, 0.24), 0.088),         # shin
    ]
suit = metaball_mesh("suit", SUIT)
bpy.ops.object.shade_smooth()
suit.data.materials.append(MATS["suit"])
dec = suit.modifiers.new("dec", "DECIMATE")
dec.ratio = 0.35
bpy.ops.object.modifier_apply(modifier="dec")
bpy.ops.object.shade_smooth()

# Rigid kit -----------------------------------------------------------------------------
# Helmet: glass dome over a dark faceplate with a segmented light bar, on a thick collar ring.
sph("head", "Head", (0, 0.035, 1.665), (0.36, 0.36, 0.35), "glass", segs=24, rings=16)  # dome
sph("head", "Head", (0, 0.03, 1.645), (0.25, 0.24, 0.25), "dark", segs=18, rings=12)    # head / faceplate
for i, x in enumerate((-0.045, 0.0, 0.045)):
    rbox("head", "Head", (x, 0.148, 1.66), (0.034, 0.012, 0.02), "glow", bevel=0.6)
rbox("head", "Head", (0, 0.135, 1.61), (0.1, 0.03, 0.03), "metal", bevel=0.8)  # vent under the lights
cyl("head", "Head", (0, 0.03, 1.49), (0, 0.03, 1.535), 0.19, "dark", r1=0.18, verts=24)  # dome seal ring
sph("head", "Head", (0.0, -0.09, 1.82), (0.05, 0.05, 0.05), "glow", segs=8, rings=6)  # beacon
cyl("head", "Head", (0.0, -0.09, 1.79), (0.0, -0.11, 1.70), 0.012, "dark", verts=6)
cyl("body", "Chest", (0, 0.02, 1.44), (0, 0.02, 1.5), 0.2, "dark", r1=0.19, verts=24)  # collar

# Belt and a small chest light.
cyl("body", "Hips", (0, 0, 1.02), (0, 0, 1.07), 0.24, "dark", r1=0.235, verts=24)
rbox("body", "Chest", (0.1, 0.235, 1.33), (0.07, 0.03, 0.05), "dark", bevel=0.8)
rbox("body", "Chest", (0.1, 0.252, 1.33), (0.04, 0.01, 0.02), "glow", bevel=0.5)

for s in ("Left", "Right"):
    sx = 1 if s == "Right" else -1
    g = "arm_r" if s == "Right" else "arm_l"
    X = lambda x: sx * x
    # Gauntlet: a chunky metal cuff swallowing the end of the sleeve.
    cyl(g, s + "LowerArm", (X(0.64), 0, ARM_Z), (X(0.78), 0, ARM_Z), 0.1, "metal", r1=0.08, verts=16)
    cyl(g, s + "LowerArm", (X(0.632), 0, ARM_Z), (X(0.66), 0, ARM_Z), 0.11, "dark", verts=16)
    cyl(g, s + "LowerArm", (X(0.73), 0, ARM_Z), (X(0.745), 0, ARM_Z), 0.09, "dark", verts=16)
    if s == "Right":
        rbox(g, s + "LowerArm", (X(0.72), 0, ARM_Z + 0.068), (0.06, 0.03, 0.012), "glow", bevel=0.5)

    x2 = SH_X + UPPER + LOWER
    xk = x2 + PALM
    hx = x2 + PALM * 0.5
    rbox(g, s + "Hand", (X(hx), 0, ARM_Z), (PALM + 0.02, 0.125, 0.055), "metal", bevel=0.6)
    rbox(g, s + "Hand", (X(hx - 0.004), 0, ARM_Z + 0.031), (0.075, 0.092, 0.016), "dark", bevel=0.5)
    rbox(g, s + "Hand", (X(hx - 0.004), 0, ARM_Z + 0.04), (0.032, 0.032, 0.005), "glow", bevel=0.4)
    cyl(g, s + "Hand", (X(xk), -0.058, ARM_Z), (X(xk), 0.058, ARM_Z), 0.02, "dark", verts=10)
    for f, (fy, lens) in FINGERS.items():
        x = xk
        for i, L in enumerate(lens):
            n = "%s%s%s" % (s, f, SEG[i])
            w = 0.026 if f != "Little" else 0.022
            rbox(g, n, (X(x + L * 0.5 + 0.002), fy, ARM_Z), (L * 0.86, w, 0.031), "metal", bevel=0.6)
            cyl(g, n, (X(x), fy - w * 0.56, ARM_Z), (X(x), fy + w * 0.56, ARM_Z), 0.016, "dark", verts=10)
            if i == 2:
                rbox(g, n, (X(x + L * 0.6), fy, ARM_Z - 0.012), (L * 0.6, w * 0.82, 0.008), "suit", bevel=0.5)
            x += L
    p = Vector((x2 + 0.02, 0.045, ARM_Z - 0.006))
    d = THUMB_DIR
    for i, L in enumerate(THUMB_LEN):
        q = p + d * L
        n = "%sThumb%s" % (s, THUMB_SEG[i])
        c = (p + q) * 0.5
        rbox(g, n, (X(c.x), c.y, c.z), (L * 0.88, 0.032, 0.032), "metal", bevel=0.6,
             rot_to=(sx * d.x, d.y, d.z))
        sph(g, n, (X(p.x), p.y, p.z), (0.036, 0.036, 0.036), "dark", segs=10, rings=6)
        p = q
        d = (d + Vector((0.25, 0.0, 0.0))).normalized()

    # Boots: big rounded dark boots with an orange-free sole line.
    gl = "leg_r" if s == "Right" else "leg_l"
    sph(gl, s + "Foot", (X(LEG_X), 0.02, 0.15), (0.24, 0.26, 0.24), "dark", segs=16, rings=10)  # ankle bulk
    rbox(gl, s + "Foot", (X(LEG_X), 0.07, 0.075), (0.23, 0.34, 0.15), "dark", bevel=0.9)
    rbox(gl, s + "Foot", (X(LEG_X), 0.075, 0.014), (0.24, 0.37, 0.028), "metal", bevel=0.6)  # sole
    rbox(gl, s + "Toes", (X(LEG_X), 0.22, 0.06), (0.21, 0.12, 0.11), "dark", bevel=0.95)
    sph(gl, s + "LowerLeg", (X(LEG_X), 0.085, 0.5), (0.15, 0.08, 0.15), "dark", segs=14, rings=8)  # knee pad

# ---- Join rigid parts per group ------------------------------------------------------------
for group, objs in PARTS.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = group + "_kit"
    o.data.name = group + "_kit"
    o.parent = rig
    md = o.modifiers.new("rig", "ARMATURE")
    md.object = rig
    bpy.ops.object.shade_flat()

# ---- Skin the suit with heat weights, then split it into view groups --------------------
NO_DEFORM = [b[0] for b in BONES if any(k in b[0] for k in ("Thumb", "Index", "Middle", "Ring", "Little", "Toes", "Head"))]
for n in NO_DEFORM:
    arm_data.bones[n].use_deform = False
bpy.ops.object.select_all(action="DESELECT")
suit.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
for n in NO_DEFORM:
    arm_data.bones[n].use_deform = True

GROUP_OF = {}
for b in BONES:
    n = b[0]
    side = "l" if n.startswith("Left") else "r"
    if any(k in n for k in ("UpperArm", "LowerArm", "Hand")):
        GROUP_OF[n] = "arm_" + side
    elif any(k in n for k in ("UpperLeg", "LowerLeg", "Foot")):
        GROUP_OF[n] = "leg_" + side
    else:
        GROUP_OF[n] = "body"
vg_names = {vg.index: vg.name for vg in suit.vertex_groups}
owner = {}
for v in suit.data.vertices:
    best, bw = "body", -1.0
    for ge in v.groups:
        if ge.weight > bw:
            bw, best = ge.weight, GROUP_OF.get(vg_names[ge.group], "body")
    owner[v.index] = best
for grp in ("arm_l", "arm_r", "leg_l", "leg_r"):
    bpy.ops.object.select_all(action="DESELECT")
    suit.select_set(True)
    bpy.context.view_layer.objects.active = suit
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    # Vertex indices shift after each separate, so recompute ownership by position-free
    # weights on the current mesh.
    vg_names = {vg.index: vg.name for vg in suit.vertex_groups}
    for v in suit.data.vertices:
        best, bw = "body", -1.0
        for ge in v.groups:
            if ge.weight > bw:
                bw, best = ge.weight, GROUP_OF.get(vg_names[ge.group], "body")
        v.select = best == grp
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    part = [o for o in bpy.context.selected_objects if o != suit][0]
    part.name = grp + "_suit"
suit.name = "body_suit"

# Final view groups: head, body, arm_l, arm_r, leg_l, leg_r (suit + kit joined per group).
for grp in ("head", "body", "arm_l", "arm_r", "leg_l", "leg_r"):
    objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name in (grp + "_suit", grp + "_kit")]
    if not objs:
        continue
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = grp
    o.data.name = grp
    if not any(m.type == "ARMATURE" for m in o.modifiers):
        md = o.modifiers.new("rig", "ARMATURE")
        md.object = rig

tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
print("BONES", len(BONES), "TRIS", tris, "GROUPS", sorted(o.name for o in bpy.data.objects if o.type == "MESH"))

bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True, export_skins=True,
                          export_animations=False, export_apply=False)
print("WROTE", OUT)

# ---- Optional preview: front, side, back and a hand close-up -------------------------
if PREVIEW:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_cavity = True
    scene.render.resolution_x, scene.render.resolution_y = 640, 800
    scene.render.film_transparent = False
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    shots = [("front", (0, 3.2, 1.0), (0, 0, 0.95), 1.9),
             ("side", (3.2, 0, 1.0), (0, 0, 0.95), 1.9),
             ("back", (-1.8, -2.6, 1.3), (0, 0, 0.95), 1.9),
             ("hand", (0.86, 0.45, 1.62), (0.82, 0.0, 1.4), 0.32)]
    base = PREVIEW[:-4]
    for name, loc, target, ortho in shots:
        cam.location = loc
        d = Vector(target) - Vector(loc)
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = d.to_track_quat("-Z", "Y")
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = ortho
        scene.render.filepath = "%s_%s.png" % (base, name)
        bpy.ops.render.render(write_still=True)
    print("PREVIEW", base)
