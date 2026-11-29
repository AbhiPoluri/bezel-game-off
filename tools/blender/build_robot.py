# Builds the Bezel runner: a slender robot (owner: "go back to blender make a slender robot").
# Sleek rounded shell plates over a thin dark mechanical frame, rigged with a humanoid skeleton
# (Godot SkeletonProfileHumanoid bone names) and 3 bones per finger.
#
#   blender -b -P tools/blender/build_robot.py -- assets/characters/robot.glb [preview_dir]
#
# Conventions (checked by tools/blender/spike.py and by import in Godot, 2026-11-13):
#   Blender +Y is the robot's front and becomes Godot -Z (forward). Blender +X is its right.
#   Bones run along local +Y. Arm, hand and finger bones have local Z on the back of the hand;
#   leg bones have Z forward; the foot has Z up.
#   Every part is rigid and weighted 100% to one bone (it's a robot: no skin to stretch).
# Rest pose: T-pose, palms down. Mesh groups for per-view visibility:
#   head, body (torso, pelvis, shoulder sockets), arm_l, arm_r, leg_l, leg_r.
import bpy, sys, math, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "robot.glb"
PREVIEW_DIR = argv[1] if len(argv) > 1 else ""

bpy.ops.wm.read_factory_settings(use_empty=True)

# ---- Materials ---------------------------------------------------------------------------
PALETTE = {  # name: (colour, roughness, metallic, emission)
    "shell": ((0.82, 0.81, 0.78), 0.32, 0.0, 0.0),    # white body plates
    "frame": ((0.035, 0.038, 0.045), 0.45, 0.4, 0.0),  # graphite frame, rods, joints
    "metal": ((0.22, 0.24, 0.27), 0.38, 0.75, 0.0),    # hands, pistons
    "accent": ((1.0, 0.33, 0.06), 0.4, 0.0, 0.0),      # courier orange
    "face": ((0.012, 0.014, 0.018), 0.08, 0.0, 0.0),   # glossy faceplate
    "glow": ((0.4, 0.95, 1.0), 0.3, 0.0, 4.0),         # lights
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
    m.diffuse_color = (*c, 1.0)
    MATS[k] = m

# ---- Skeleton ----------------------------------------------------------------------------
BONES = []
UP, FWD = Vector((0, 0, 1)), Vector((0, 1, 0))


def bone(name, head, tail, parent=None, z=UP):
    BONES.append((name, Vector(head), Vector(tail), parent, Vector(z)))


bone("Hips", (0, 0, 0.98), (0, 0, 1.06), None, FWD)
bone("Spine", (0, 0, 1.06), (0, 0, 1.18), "Hips", FWD)
bone("Chest", (0, 0, 1.18), (0, 0, 1.42), "Spine", FWD)
bone("Neck", (0, 0, 1.42), (0, 0, 1.53), "Chest", FWD)
bone("Head", (0, 0, 1.53), (0, 0, 1.82), "Neck", FWD)

SH_X, ARM_Z = 0.175, 1.40
UPPER, LOWER, PALM = 0.29, 0.27, 0.085
LEG_X = 0.095
X1 = SH_X + UPPER          # elbow
X2 = X1 + LOWER            # wrist
XK = X2 + PALM             # knuckles
# Hand anatomy (right hand, palm down, fingers toward +X, thumb side toward +Y/front).
# Knuckles sit on an arc (middle furthest out, little finger set back), fingers fan slightly,
# and each segment is shorter and thinner than the one before it.
FINGERS = {  # name: (knuckle y, setback from XK, spread degrees, segment lengths, base radius)
    "Index": (0.025, 0.004, 6.0, (0.04, 0.026, 0.021), 0.0098),
    "Middle": (0.0085, 0.0, 1.5, (0.044, 0.029, 0.023), 0.0102),
    "Ring": (-0.008, 0.003, -3.5, (0.041, 0.027, 0.022), 0.0097),
    "Little": (-0.024, 0.011, -9.0, (0.032, 0.021, 0.018), 0.0086),
}
SEG = ("Proximal", "Intermediate", "Distal")
SEG_TAPER = (1.0, 0.9, 0.82)
THUMB_SEG = ("Metacarpal", "Proximal", "Distal")
# The thumb leaves the side of the palm near the wrist, angled forward, down and across.
THUMB_BASE = Vector((X2 + 0.02, 0.026, ARM_Z - 0.004))
THUMB_DIR = Vector((0.58, 0.74, -0.26)).normalized()
THUMB_LEN = (0.036, 0.03, 0.025)
THUMB_R = 0.0118
THUMB_BEND = Vector((0.32, -0.12, 0.06))  # each segment turns toward the fingers


def finger_segments(name):
    """[(start, end, dir, length, radius)] for the right hand."""
    fy, back, spread, lens, r = FINGERS[name]
    a = math.radians(spread)
    d = Vector((math.cos(a), math.sin(a), 0.0))
    p = Vector((XK - back, fy, ARM_Z + 0.002))
    out = []
    for i, L in enumerate(lens):
        q = p + d * L
        out.append((p.copy(), q.copy(), d.copy(), L, r * SEG_TAPER[i]))
        p = q
    return out


def thumb_points():
    p, d, out = THUMB_BASE.copy(), THUMB_DIR.copy(), []
    for i, L in enumerate(THUMB_LEN):
        q = p + d * L
        out.append((p.copy(), q.copy(), d.copy(), L, THUMB_R * SEG_TAPER[i]))
        p = q
        d = (d + THUMB_BEND).normalized()
    return out


for s in ("Left", "Right"):
    sx = 1 if s == "Right" else -1
    bone(s + "Shoulder", (sx * 0.05, 0, ARM_Z - 0.02), (sx * SH_X, 0, ARM_Z), "Chest")
    bone(s + "UpperArm", (sx * SH_X, 0, ARM_Z), (sx * X1, 0, ARM_Z), s + "Shoulder")
    bone(s + "LowerArm", (sx * X1, 0, ARM_Z), (sx * X2, 0, ARM_Z), s + "UpperArm")
    bone(s + "Hand", (sx * X2, 0, ARM_Z), (sx * XK, 0, ARM_Z), s + "LowerArm")
    for f in FINGERS:
        parent = s + "Hand"
        for i, (p, q, d, L, r) in enumerate(finger_segments(f)):
            n = s + f + SEG[i]
            bone(n, (sx * p.x, p.y, p.z), (sx * q.x, q.y, q.z), parent)
            parent = n
    parent = s + "Hand"
    for i, (p, q, d, L, r) in enumerate(thumb_points()):
        n = s + "Thumb" + THUMB_SEG[i]
        bone(n, (sx * p.x, p.y, p.z), (sx * q.x, q.y, q.z), parent)
        parent = n
    bone(s + "UpperLeg", (sx * LEG_X, 0, 0.97), (sx * LEG_X, 0, 0.53), "Hips", FWD)
    bone(s + "LowerLeg", (sx * LEG_X, 0, 0.53), (sx * LEG_X, 0, 0.1), s + "UpperLeg", FWD)
    bone(s + "Foot", (sx * LEG_X, 0, 0.1), (sx * LEG_X, 0.13, 0.03), s + "LowerLeg", UP)
    bone(s + "Toes", (sx * LEG_X, 0.13, 0.03), (sx * LEG_X, 0.21, 0.03), s + "Foot", UP)

arm_data = bpy.data.armatures.new("RobotRig")
rig = bpy.data.objects.new("RobotRig", arm_data)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
eb = {}
for name, h, t, parent, z in BONES:
    e = arm_data.edit_bones.new(name)
    e.head, e.tail = h, t
    e.align_roll(z)
    if parent:
        e.parent = eb[parent]
    eb[name] = e
bpy.ops.object.mode_set(mode="OBJECT")

# ---- Geometry helpers ---------------------------------------------------------------------
PARTS = {}


def _finish(o, bone_name, mat, group, smooth=True):
    o.data.materials.append(MATS[mat])
    vg = o.vertex_groups.new(name=bone_name)
    vg.add([v.index for v in o.data.vertices], 1.0, "REPLACE")
    if smooth:
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
    PARTS.setdefault(group, []).append(o)
    return o


def _point(o, axis_from, axis_to):
    q = Vector(axis_from).rotation_difference(Vector(axis_to))
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = q @ o.rotation_quaternion


def shell(group, bone_name, center, size, mat, round_=0.6, along=None, taper=1.0):
    """Sleek rounded plate: a box with deep multi-segment bevels (reads as moulded).
    along: point its local +X along this direction. taper: scale of the +X end."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    o = bpy.context.active_object
    if taper != 1.0:
        for v in o.data.vertices:
            if v.co.x > 0:
                v.co.y *= taper
                v.co.z *= taper
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.location = center
    if along is not None:
        _point(o, (1, 0, 0), along)
    bpy.ops.object.transform_apply(location=True, rotation=True)
    m = o.modifiers.new("bev", "BEVEL")
    m.width = min(size) * round_ * 0.5 * min(1.0, taper + 0.2)
    m.segments = 4
    m.limit_method = "NONE"
    m.profile = 0.6
    bpy.ops.object.modifier_apply(modifier="bev")
    return _finish(o, bone_name, mat, group)


def pill(group, bone_name, p0, p1, r0, mat, r1=None, verts=20):
    """Capsule between two points, rounded ends, optional taper."""
    p0, p1 = Vector(p0), Vector(p1)
    r1 = r0 if r1 is None else r1
    d = p1 - p0
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r0, radius2=r1, depth=d.length,
                                    location=(p0 + p1) * 0.5)
    o = bpy.context.active_object
    _point(o, (0, 0, 1), d)
    bpy.ops.object.transform_apply(location=False, rotation=True)
    m = o.modifiers.new("bev", "BEVEL")
    m.width = min(r0, r1) * 0.7
    m.segments = 5
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(60)
    bpy.ops.object.modifier_apply(modifier="bev")
    return _finish(o, bone_name, mat, group)


def rod(group, bone_name, p0, p1, r, mat, verts=12):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d.length, location=(p0 + p1) * 0.5)
    o = bpy.context.active_object
    _point(o, (0, 0, 1), d)
    bpy.ops.object.transform_apply(location=False, rotation=True)
    m = o.modifiers.new("bev", "BEVEL")
    m.width = r * 0.25
    m.segments = 2
    m.limit_method = "ANGLE"
    bpy.ops.object.modifier_apply(modifier="bev")
    return _finish(o, bone_name, mat, group)


def ovoid(group, bone_name, center, size, mat, segs=32, rings=20):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=0.5, location=center)
    o = bpy.context.active_object
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.shade_smooth()
    return _finish(o, bone_name, mat, group, smooth=False)


def joint(group, bone_name, center, r, mat="frame"):
    return ovoid(group, bone_name, center, (2 * r, 2 * r, 2 * r), mat, segs=16, rings=10)


# ---- Head: a tall smooth egg with a glossy black face and one thin light line ----------
ovoid("head", "Head", (0, -0.005, 1.675), (0.19, 0.235, 0.27), "shell")
ovoid("head", "Head", (0, 0.062, 1.665), (0.165, 0.13, 0.175), "face")
shell("head", "Head", (0, 0.124, 1.678), (0.1, 0.012, 0.011), "glow", round_=0.9)
for sx in (1, -1):
    shell("head", "Head", (sx * 0.098, -0.03, 1.7), (0.014, 0.12, 0.05), "accent", round_=0.9, along=(0, 1, 0.35))
    joint("head", "Head", (sx * 0.093, 0.0, 1.655), 0.024, "metal")
shell("head", "Head", (0, -0.075, 1.775), (0.022, 0.13, 0.04), "frame", round_=0.9, along=(0, 1, -0.6))
# Neck: a twin-piston stalk.
for sx in (1, -1):
    rod("head", "Neck", (sx * 0.022, -0.01, 1.43), (sx * 0.022, -0.005, 1.56), 0.012, "metal")
rod("head", "Neck", (0, 0.012, 1.42), (0, 0.01, 1.55), 0.017, "frame")

# ---- Torso: a V of white plates over a dark core, an exposed spine at the waist ---------
shell("body", "Chest", (0, -0.005, 1.3), (0.27, 0.16, 0.25), "frame", round_=0.7)            # core
shell("body", "Chest", (0, 0.025, 1.345), (0.34, 0.17, 0.17), "shell", round_=0.75, taper=1.0)  # upper chest
shell("body", "Chest", (0, 0.03, 1.235), (0.22, 0.14, 0.1), "shell", round_=0.8)              # ribs
shell("body", "Chest", (0, 0.108, 1.36), (0.11, 0.02, 0.1), "frame", round_=0.8)              # chest vent
shell("body", "Chest", (0, 0.12, 1.36), (0.06, 0.01, 0.012), "glow", round_=0.9)
shell("body", "Chest", (0, -0.085, 1.33), (0.2, 0.04, 0.2), "shell", round_=0.8)              # back plate
shell("body", "Chest", (0, -0.108, 1.33), (0.025, 0.02, 0.16), "accent", round_=0.9)          # back stripe
for sx in (1, -1):
    joint("body", "Chest", (sx * SH_X, 0, ARM_Z), 0.046)                                        # shoulder sockets
    shell("body", "Chest", (sx * 0.115, 0.07, 1.4), (0.07, 0.03, 0.02), "accent", round_=0.9)   # collar flash
rod("body", "Spine", (0, -0.01, 1.04), (0, -0.01, 1.22), 0.03, "metal")                         # spine rod
for i, z in enumerate((1.08, 1.12, 1.16)):
    pill("body", "Spine", (0, -0.01, z - 0.012), (0, -0.01, z + 0.012), 0.062 - i * 0.004, "frame")
shell("body", "Hips", (0, 0.0, 1.0), (0.24, 0.15, 0.1), "shell", round_=0.8)                   # pelvis
shell("body", "Hips", (0, 0.07, 0.985), (0.07, 0.03, 0.06), "accent", round_=0.9)

# ---- Arms --------------------------------------------------------------------------------
for s in ("Left", "Right"):
    sx = 1 if s == "Right" else -1
    g = "arm_" + s[0].lower()
    X = lambda x: sx * x
    # Upper arm: dark rod, a white shell, a sleek shoulder cap.
    rod(g, s + "UpperArm", (X(SH_X), 0, ARM_Z), (X(X1), 0, ARM_Z), 0.02, "frame")
    pill(g, s + "UpperArm", (X(SH_X + 0.05), 0, ARM_Z), (X(X1 - 0.035), 0, ARM_Z), 0.043, "shell", r1=0.036)
    shell(g, s + "UpperArm", (X(SH_X + 0.03), 0, ARM_Z + 0.03), (0.11, 0.105, 0.06), "shell", round_=0.9)
    shell(g, s + "UpperArm", (X(SH_X + 0.04), 0, ARM_Z + 0.062), (0.06, 0.035, 0.008), "accent", round_=0.9)
    # Elbow, forearm.
    joint(g, s + "LowerArm", (X(X1), 0, ARM_Z), 0.034)
    rod(g, s + "LowerArm", (X(X1), 0, ARM_Z), (X(X2), 0, ARM_Z), 0.017, "frame")
    pill(g, s + "LowerArm", (X(X1 + 0.035), 0, ARM_Z), (X(X2 - 0.04), 0, ARM_Z), 0.038, "shell", r1=0.03)
    if s == "Right":
        shell(g, s + "LowerArm", (X(X1 + 0.13), 0, ARM_Z + 0.036), (0.1, 0.022, 0.008), "accent", round_=0.9)
    else:  # the watch sits here; a dark mount pad under it
        shell(g, s + "LowerArm", (X(X2 - 0.06), 0, ARM_Z + 0.03), (0.06, 0.05, 0.012), "frame", round_=0.8)
    joint(g, s + "Hand", (X(X2), 0, ARM_Z), 0.024, "metal")

    # Hand (sleek android): a white palm shell thick at the heel and thinning to the
    # knuckles over a dark underside, a thenar mound for the thumb; every finger segment is a
    # smooth white capsule, and the joints are thin dark rings of the same radius.
    M = lambda v: Vector((sx * v.x, v.y, v.z))
    hx = X2 + PALM * 0.5
    shell(g, s + "Hand", (X(hx), -0.002, ARM_Z + 0.002), (PALM * 0.96, 0.072, 0.03), "shell", round_=0.6,
          along=(sx, 0, 0), taper=0.82)
    shell(g, s + "Hand", (X(hx), -0.002, ARM_Z - 0.008), (PALM * 0.9, 0.066, 0.016), "frame", round_=0.7,
          along=(sx, 0, 0), taper=0.85)
    ovoid(g, s + "Hand", (X(X2 + 0.03), 0.02, ARM_Z - 0.006), (0.05, 0.03, 0.026), "shell")         # thenar mound
    shell(g, s + "Hand", (X(hx), -0.002, ARM_Z + 0.0175), (0.018, 0.018, 0.003), "glow", round_=0.9)
    for f in FINGERS:
        segs = finger_segments(f)
        for i, (p, q, d, L, r) in enumerate(segs):
            n = s + f + SEG[i]
            gap = r * 0.35
            rod(g, n, M(p - d * gap * 0.5), M(p + d * gap), r * 0.8, "frame", verts=14)   # joint ring
            pill(g, n, M(p + d * gap), M(q - d * gap * 0.5), r, "shell", r1=r * 0.92)
            if i == 2:
                shell(g, n, M(q - d * (r * 0.9) - Vector((0, 0, r * 0.55))), (r * 1.6, r * 1.3, r * 0.5), "accent",
                      round_=0.9, along=(sx * d.x, d.y, d.z))
    for i, (p, q, d, L, r) in enumerate(thumb_points()):
        n = s + "Thumb" + THUMB_SEG[i]
        gap = r * 0.35
        if i > 0:
            rod(g, n, M(p - d * gap * 0.5), M(p + d * gap), r * 0.8, "frame", verts=14)
        pill(g, n, M(p + d * (gap if i else -0.004)), M(q - d * gap * 0.5), r, "shell", r1=r * 0.92)
        if i == 2:
            shell(g, n, M(q - d * (r * 0.9) - Vector((0, 0, r * 0.55))), (r * 1.6, r * 1.3, r * 0.5), "accent",
                  round_=0.9, along=(sx * d.x, d.y, d.z))

# ---- Legs --------------------------------------------------------------------------------
for s in ("Left", "Right"):
    sx = 1 if s == "Right" else -1
    g = "leg_" + s[0].lower()
    X = lambda x: sx * x
    L = LEG_X
    joint(g, s + "UpperLeg", (X(L), 0, 0.97), 0.045)
    rod(g, s + "UpperLeg", (X(L), 0, 0.97), (X(L), 0, 0.53), 0.024, "frame")
    pill(g, s + "UpperLeg", (X(L), 0.005, 0.92), (X(L), 0.01, 0.6), 0.058, "shell", r1=0.044)
    shell(g, s + "UpperLeg", (X(L + 0.05), 0, 0.78), (0.014, 0.05, 0.14), "accent", round_=0.9)
    joint(g, s + "LowerLeg", (X(L), 0, 0.53), 0.04)
    shell(g, s + "LowerLeg", (X(L), 0.04, 0.535), (0.06, 0.03, 0.075), "accent", round_=0.9)  # knee cap
    rod(g, s + "LowerLeg", (X(L), 0, 0.53), (X(L), 0, 0.1), 0.02, "frame")
    pill(g, s + "LowerLeg", (X(L), 0.012, 0.48), (X(L), 0.008, 0.17), 0.047, "shell", r1=0.032)
    rod(g, s + "LowerLeg", (X(L), -0.035, 0.46), (X(L), -0.03, 0.16), 0.01, "metal")  # calf piston
    # Foot: one sculpted shell from heel to ball (narrow at the heel, low at the front), a
    # rounded toe on its own bone, each over a slim inset dark sole; an orange heel tab.
    joint(g, s + "Foot", (X(L), 0, 0.1), 0.03, "metal")
    rod(g, s + "LowerLeg", (X(L), 0.0, 0.16), (X(L), 0.0, 0.12), 0.036, "frame", verts=20)          # ankle cuff
    shell(g, s + "Foot", (X(L), 0.045, 0.05), (0.2, 0.08, 0.08), "shell", round_=0.95,
          along=(0, 1, -0.12), taper=0.82)                                                             # foot
    shell(g, s + "Toes", (X(L), 0.172, 0.027), (0.075, 0.074, 0.05), "shell", round_=0.95,
          along=(0, 1, 0), taper=0.8)                                                                  # toe
    shell(g, s + "Foot", (X(L), 0.045, 0.009), (0.2, 0.07, 0.016), "frame", round_=0.95, along=(0, 1, 0))  # sole
    shell(g, s + "Toes", (X(L), 0.17, 0.008), (0.07, 0.066, 0.014), "frame", round_=0.95, along=(0, 1, 0))
    shell(g, s + "Foot", (X(L), -0.05, 0.065), (0.03, 0.04, 0.035), "accent", round_=0.9)            # heel tab
    shell(g, s + "Toes", (X(L), 0.2, 0.04), (0.03, 0.026, 0.01), "accent", round_=0.9, along=(0, 1, -0.6))


# ---- Join per group, bind -------------------------------------------------------------------
for group, objs in PARTS.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = o.data.name = group
    o.parent = rig
    md = o.modifiers.new("rig", "ARMATURE")
    md.object = rig

tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
print("BONES", len(BONES), "TRIS", tris, "GROUPS", sorted(PARTS))
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True, export_skins=True,
                          export_animations=False)
print("WROTE", OUT)

# ---- Lit preview renders ---------------------------------------------------------------------
if PREVIEW_DIR:
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    scene = bpy.context.scene
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            pass
    scene.render.resolution_x, scene.render.resolution_y = 700, 900
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.36, 0.42, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.6

    def light(name, kind, loc, energy, color=(1, 1, 1), size=1.0):
        ld = bpy.data.lights.new(name, kind)
        ld.energy = energy
        ld.color = color
        if kind == "AREA":
            ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        d = Vector((0, 0, 1.0)) - Vector(loc)
        lo.rotation_mode = "QUATERNION"
        lo.rotation_quaternion = d.to_track_quat("-Z", "Y")
        scene.collection.objects.link(lo)

    light("key", "AREA", (1.6, 2.2, 2.6), 600, (1.0, 0.96, 0.9), 1.5)
    light("fill", "AREA", (-2.2, 1.2, 1.2), 150, (0.7, 0.8, 1.0), 2.0)
    light("rim", "AREA", (-0.6, -2.4, 2.4), 500, (0.6, 0.9, 1.0), 1.0)
    # A floor to catch shadows.
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    floor = bpy.context.active_object
    fm = bpy.data.materials.new("floor")
    fm.use_nodes = True
    fm.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.08, 0.09, 0.1, 1)
    floor.data.materials.append(fm)

    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    shots = [("front", (0, 4.2, 1.0), (0, 0, 0.95), 70),
             ("threequarter", (2.4, 3.0, 1.45), (0, 0, 0.95), 70),
             ("side", (4.2, 0, 1.0), (0, 0, 0.95), 70),
             ("head", (0.55, 1.1, 1.75), (0, 0, 1.6), 70),
             ("hand", (0.95, 0.42, 1.68), (0.85, 0.0, 1.4), 60),
             ("hand_under", (0.95, 0.4, 1.18), (0.83, 0.0, 1.4), 60),
             ("foot", (0.5, 0.65, 0.3), (0.095, 0.07, 0.05), 60)]
    for name, loc, target, lens in shots:
        cam.location = loc
        d = Vector(target) - Vector(loc)
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = d.to_track_quat("-Z", "Y")
        cam_data.lens = lens if name not in ("hand", "hand_under", "foot") else 85
        scene.render.filepath = os.path.join(PREVIEW_DIR, name + ".png")
        bpy.ops.render.render(write_still=True)
    print("PREVIEW", PREVIEW_DIR)
