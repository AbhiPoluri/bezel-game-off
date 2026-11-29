# The Bezel runner: the owner's mannequin (assets/characters/source/mannequin.glb, built in
# Oddlings Studio; owner: "i love the model i sent"), kept as is, with two changes:
#   * the box hands become faceted hands with a thumb and four fingers, 3 bones per digit
#     (owner: "the hands are very important each finger needs to be rigged")
#   * the slab feet become faceted shoes with a heel, an instep and a toe on its own bone
#     (owner: "make the feet better too")
# The skeleton is rebuilt with Godot humanoid bone names and the game's axis conventions.
#
#   blender -b -P tools/blender/build_mannequin.py -- assets/characters/mannequin.glb [preview_dir]
#
# Source axes after import: Blender -Y is the mannequin's FRONT (glTF +Z), +X its LEFT, arms
# hang straight down. Bone conventions written here: every bone runs along local +Y; arm,
# hand and finger bones have local Z on the back of the hand (outward); leg bones have Z to
# the front; spine bones have Z to the front; the foot has Z up.
import bpy, bmesh, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "mannequin.glb"
PREVIEW_DIR = argv[1] if len(argv) > 1 else ""
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "characters", "source", "mannequin.glb")

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.abspath(SRC))
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
meshes = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
for n in ("Icosphere",):  # the importer's bone display shape
    if n in meshes:
        bpy.data.objects.remove(meshes.pop(n))


def mat(name):
    return bpy.data.materials[name]


SKIN = mat("paint_d9c8a8")   # the cream of the head and the old hands
DARK = mat("paint_2a2530")   # visor and old feet
GREY = mat("paint_4a4f58")   # pelvis, neck
ORANGE = mat("paint_ff7a2a")

# Drop the parts being replaced: box hands (on the forearms) and slab feet.
for o in list(meshes.values()):
    names = set()  # bones that actually carry weight (every part lists all 14 groups)
    for v in o.data.vertices:
        for ge in v.groups:
            if ge.weight > 0.01:
                names.add(o.vertex_groups[ge.group].name)
    zmax = max((o.matrix_world @ v.co).z for v in o.data.vertices)
    if (names & {"Forearm_L", "Forearm_R"} and zmax < 0.86) or names & {"Foot_L", "Foot_R"}:
        bpy.data.objects.remove(o)
meshes = {o.name: o for o in bpy.data.objects if o.type == "MESH"}

# ---- Skeleton ------------------------------------------------------------------------------
FRONT = Vector((0, -1, 0))
UP = Vector((0, 0, 1))
SH_Z, ELBOW_Z, WRIST_Z = 1.38, 1.1, 0.85
ARM_X = 0.19
LEG_X = 0.09
PALM = 0.082
RENAME = {"Arm_L": "LeftUpperArm", "Forearm_L": "LeftLowerArm", "Arm_R": "RightUpperArm",
          "Forearm_R": "RightLowerArm", "Thigh_L": "LeftUpperLeg", "Shin_L": "LeftLowerLeg",
          "Foot_L": "LeftFoot", "Thigh_R": "RightUpperLeg", "Shin_R": "RightLowerLeg", "Foot_R": "RightFoot"}

# Hand anatomy for the LEFT hand (+X side), hanging down: fingers along -Z, back of the hand
# facing out (+X), thumb at the front (-Y). Knuckles on an arc, fingers fanning slightly.
FINGERS = {  # name: (knuckle y, setback, spread deg toward the front, lengths, half-width)
    "Index": (-0.024, 0.004, 6.0, (0.038, 0.025, 0.02), 0.0095),
    "Middle": (-0.008, 0.0, 1.5, (0.042, 0.028, 0.022), 0.0099),
    "Ring": (0.008, 0.003, -3.5, (0.039, 0.026, 0.021), 0.0094),
    "Little": (0.023, 0.011, -9.0, (0.031, 0.02, 0.017), 0.0083),
}
SEG = ("Proximal", "Intermediate", "Distal")
TAPER = (1.0, 0.9, 0.8)
KNUCKLE_Z = WRIST_Z - PALM
THUMB_LEN = (0.034, 0.028, 0.024)
THUMB_W = 0.0112


def finger_segments(name, sx):
    """[(start, end, dir, half-width)] for one finger of the hand on side sx (+1 left)."""
    fy, back, spread, lens, w = FINGERS[name]
    a = math.radians(spread)
    d = Vector((0, -math.sin(a), -math.cos(a)))  # down, fanned toward the front for index
    p = Vector((sx * ARM_X, fy, KNUCKLE_Z + back))
    out = []
    for i, L in enumerate(lens):
        q = p + d * L
        out.append((p.copy(), q.copy(), d.copy(), w * TAPER[i]))
        p = q
    return out


def thumb_segments(sx):
    # From the inner front corner of the palm near the wrist: forward, down and across.
    p = Vector((sx * (ARM_X - 0.012), -0.022, WRIST_Z - 0.022))
    d = Vector((-sx * 0.3, -0.62, -0.72)).normalized()
    bend = Vector((sx * 0.05, 0.22, -0.18))
    out = []
    for i, L in enumerate(THUMB_LEN):
        q = p + d * L
        out.append((p.copy(), q.copy(), d.copy(), THUMB_W * TAPER[i]))
        p = q
        d = (d + bend).normalized()
    return out


bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
eb = rig.data.edit_bones
for old, new in RENAME.items():
    eb[old].name = new


def place(name, head, tail, z, parent=None):
    b = eb.get(name) or eb.new(name)
    b.head, b.tail = Vector(head), Vector(tail)
    b.align_roll(Vector(z))
    if parent:
        b.parent = eb[parent]
        b.use_connect = False
    return b


place("Root", (0, 0, 0), (0, 0, 0.3), FRONT)
place("Hips", (0, 0, 0.95), (0, 0, 1.05), FRONT, "Root")
place("Spine", (0, 0, 1.05), (0, 0, 1.43), FRONT, "Hips")
place("Head", (0, 0, 1.45), (0, 0, 1.75), FRONT, "Spine")
for side, sx in (("Left", 1), ("Right", -1)):
    out = Vector((sx, 0, 0))
    place(side + "UpperArm", (sx * ARM_X, 0, SH_Z), (sx * ARM_X, 0, ELBOW_Z), out, "Spine")
    place(side + "LowerArm", (sx * ARM_X, 0, ELBOW_Z), (sx * ARM_X, 0, WRIST_Z), out, side + "UpperArm")
    place(side + "Hand", (sx * ARM_X, 0, WRIST_Z), (sx * ARM_X, 0, KNUCKLE_Z), out, side + "LowerArm")
    for f in FINGERS:
        parent = side + "Hand"
        for i, (p, q, d, w) in enumerate(finger_segments(f, sx)):
            n = side + f + SEG[i]
            place(n, p, q, out, parent)
            parent = n
    parent = side + "Hand"
    for i, (p, q, d, w) in enumerate(thumb_segments(sx)):
        n = side + "Thumb" + ("Metacarpal", "Proximal", "Distal")[i]
        place(n, p, q, out, parent)
        parent = n
    place(side + "UpperLeg", (sx * LEG_X, 0, 0.88), (sx * LEG_X, 0, 0.47), FRONT, "Hips")
    place(side + "LowerLeg", (sx * LEG_X, 0, 0.47), (sx * LEG_X, 0, 0.085), FRONT, side + "UpperLeg")
    place(side + "Foot", (sx * LEG_X, 0, 0.085), (sx * LEG_X, -0.1, 0.03), UP, side + "LowerLeg")
    place(side + "Toes", (sx * LEG_X, -0.1, 0.03), (sx * LEG_X, -0.175, 0.03), UP, side + "Foot")
bpy.ops.object.mode_set(mode="OBJECT")

for o in meshes.values():
    for g in o.vertex_groups:
        if g.name in RENAME:
            g.name = RENAME[g.name]

# ---- Faceted loft helper: the mannequin's look is low-poly, flat-shaded tapered prisms -------
GROUPS = {}


def loft(group, bone, rings, material, sides=8):
    """rings: [(centre, forward_dir, side_dir, half_w, half_h)]. An 8-sided chamfered section
    at each ring, bridged, both ends capped. Rigid: 100% on one bone."""
    bm = bmesh.new()
    loops = []
    for c, f, sdir, hw, hh in rings:
        f = Vector(f).normalized()
        sdir = Vector(sdir)
        sdir = (sdir - f * sdir.dot(f)).normalized()
        u = f.cross(sdir).normalized()
        pts = []
        if sides == 8:
            prof = [(1, 0.5), (0.5, 1), (-0.5, 1), (-1, 0.5), (-1, -0.5), (-0.5, -1), (0.5, -1), (1, -0.5)]
        else:
            prof = [(math.cos(2 * math.pi * k / sides), math.sin(2 * math.pi * k / sides)) for k in range(sides)]
        for a, b in prof:
            pts.append(bm.verts.new(Vector(c) + sdir * (a * hw) + u * (b * hh)))
        loops.append(pts)
    for A, B in zip(loops, loops[1:]):
        n = len(A)
        for k in range(n):
            bm.faces.new((A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]))
    bm.faces.new(list(reversed(loops[0])))
    bm.faces.new(loops[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(group)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(group, me)
    bpy.context.collection.objects.link(o)
    me.materials.append(material)
    vg = o.vertex_groups.new(name=bone)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    GROUPS.setdefault(group, []).append(o)
    return o


def segment(group, bone, p, q, d, out, w, material, end_taper=0.88, flat=0.8):
    """A finger-type segment from p to q: chamfered ends, a slight taper."""
    L = (q - p).length
    rings = [(p + d * (L * 0.06), d, out, w * 0.75, w * flat * 0.75),
             (p + d * (L * 0.22), d, out, w, w * flat),
             (q - d * (L * 0.22), d, out, w * end_taper, w * flat * end_taper),
             (q - d * (L * 0.04), d, out, w * end_taper * 0.7, w * flat * end_taper * 0.7)]
    return loft(group, bone, rings, material)


# ---- Hands ------------------------------------------------------------------------------
for side, sx in (("Left", 1), ("Right", -1)):
    g = "hand_" + side[0].lower()
    out = Vector((sx, 0, 0))          # back of the hand
    down = Vector((0, 0, -1))
    hx = sx * ARM_X
    # Palm: a tapered chamfered block, deeper at the heel; the cuff ring where the wrist was.
    loft(g, side + "Hand", [
        (Vector((hx, 0, WRIST_Z + 0.004)), down, Vector((0, 1, 0)), 0.026, 0.017),
        (Vector((hx, 0, WRIST_Z - 0.018)), down, Vector((0, 1, 0)), 0.035, 0.02),
        (Vector((hx, 0, KNUCKLE_Z + 0.018)), down, Vector((0, 1, 0)), 0.038, 0.016),
        (Vector((hx, 0.0, KNUCKLE_Z + 0.002)), down, Vector((0, 1, 0)), 0.034, 0.012),
    ], SKIN)
    # The thenar mound, where the thumb leaves the palm.
    loft(g, side + "Hand", [
        (Vector((hx - sx * 0.006, -0.018, WRIST_Z - 0.008)), down, Vector((0, 1, 0)), 0.012, 0.012),
        (Vector((hx - sx * 0.008, -0.022, WRIST_Z - 0.03)), down, Vector((0, 1, 0)), 0.016, 0.014),
        (Vector((hx - sx * 0.006, -0.02, WRIST_Z - 0.05)), down, Vector((0, 1, 0)), 0.01, 0.01),
    ], SKIN)
    loft(g, side + "LowerArm", [
        (Vector((hx, 0, WRIST_Z + 0.022)), down, Vector((0, 1, 0)), 0.033, 0.033),
        (Vector((hx, 0, WRIST_Z + 0.004)), down, Vector((0, 1, 0)), 0.03, 0.03),
    ], GREY)
    for f in FINGERS:
        for i, (p, q, d, w) in enumerate(finger_segments(f, sx)):
            segment(g, side + f + SEG[i], p, q, d, Vector((0, 1, 0)), w, SKIN)
    for i, (p, q, d, w) in enumerate(thumb_segments(sx)):
        segment(g, side + "Thumb" + ("Metacarpal", "Proximal", "Distal")[i], p, q, d, Vector((0, 1, 0)), w, SKIN)

# ---- Feet ---------------------------------------------------------------------------------
for side, sx in (("Left", 1), ("Right", -1)):
    g = "foot_" + side[0].lower()
    x = sx * LEG_X
    fwd = Vector((0, -1, 0))
    across = Vector((1, 0, 0))
    # Shoe: a rounded heel, the ankle collar, an instep that drops and widens to the ball.
    loft(g, side + "Foot", [
        (Vector((x, 0.062, 0.04)), fwd, across, 0.028, 0.032),
        (Vector((x, 0.048, 0.05)), fwd, across, 0.04, 0.046),
        (Vector((x, 0.015, 0.055)), fwd, across, 0.047, 0.05),
        (Vector((x, -0.035, 0.045)), fwd, across, 0.052, 0.04),
        (Vector((x, -0.085, 0.034)), fwd, across, 0.056, 0.03),
        (Vector((x, -0.102, 0.032)), fwd, across, 0.055, 0.027),
    ], DARK)
    # Toe box on its own bone, so the foot can roll onto it.
    loft(g, side + "Toes", [
        (Vector((x, -0.098, 0.03)), fwd, across, 0.054, 0.026),
        (Vector((x, -0.135, 0.026)), fwd, across, 0.052, 0.022),
        (Vector((x, -0.162, 0.021)), fwd, across, 0.042, 0.017),
        (Vector((x, -0.176, 0.017)), fwd, across, 0.024, 0.011),
    ], DARK)
    # Sole: a slightly wider grey slab under each, and an orange heel tab.
    loft(g, side + "Foot", [
        (Vector((x, 0.07, 0.009)), fwd, across, 0.03, 0.009),
        (Vector((x, 0.05, 0.009)), fwd, across, 0.044, 0.009),
        (Vector((x, -0.04, 0.009)), fwd, across, 0.054, 0.009),
        (Vector((x, -0.1, 0.009)), fwd, across, 0.059, 0.009),
    ], GREY)
    loft(g, side + "Toes", [
        (Vector((x, -0.1, 0.009)), fwd, across, 0.059, 0.009),
        (Vector((x, -0.15, 0.008)), fwd, across, 0.055, 0.008),
        (Vector((x, -0.18, 0.007)), fwd, across, 0.03, 0.007),
    ], GREY)
    loft(g, side + "Foot", [
        (Vector((x, 0.07, 0.06)), Vector((0, 0, 1)), across, 0.016, 0.006),
        (Vector((x, 0.068, 0.085)), Vector((0, 0, 1)), across, 0.013, 0.005),
    ], ORANGE)

# ---- Bind new parts, flat shade everything, export ------------------------------------------
for group, objs in GROUPS.items():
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
for o in bpy.data.objects:
    if o.type == "MESH":
        for p in o.data.polygons:
            p.use_smooth = False

# Join everything into view groups by the bone that carries each part, so the game can show
# just the arms in first person: head, body, arm_l, arm_r, leg_l, leg_r.
def view_group(bone):
    side = "l" if bone.startswith("Left") else "r"
    if any(k in bone for k in ("Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")):
        return "arm_" + side
    if any(k in bone for k in ("Leg", "Foot", "Toes")):
        return "leg_" + side
    return "head" if bone == "Head" else "body"


by_group = {}
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    best, bw = "body", 0.0
    for v in o.data.vertices:
        for ge in v.groups:
            if ge.weight > bw:
                bw, best = ge.weight, view_group(o.vertex_groups[ge.group].name)
    by_group.setdefault(best, []).append(o)
for group, objs in by_group.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = o.data.name = group

tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
print("BONES", len(rig.data.bones), "TRIS", tris, "MESHES", len([o for o in bpy.data.objects if o.type == "MESH"]))
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_yup=True, export_skins=True,
                          export_animations=False)
print("WROTE", OUT)

# ---- Preview ---------------------------------------------------------------------------------
if PREVIEW_DIR:
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = 600, 800
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.36, 0.42, 1)
    for n, loc, e in (("k", (2, -2.5, 3), 500), ("f", (-2.5, -1.5, 1.5), 150), ("r", (-0.5, 2.5, 2.5), 400)):
        ld = bpy.data.lights.new(n, "AREA")
        ld.energy, ld.size = e, 1.5
        lo = bpy.data.objects.new(n, ld)
        lo.location = loc
        lo.rotation_mode = "QUATERNION"
        lo.rotation_quaternion = (Vector((0, 0, 1)) - Vector(loc)).to_track_quat("-Z", "Y")
        sc.collection.objects.link(lo)
    cd = bpy.data.cameras.new("c")
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    shots = (("front", (0, -4.2, 1.0), (0, 0, 0.88), 70), ("tq", (-2.4, -3.0, 1.4), (0, 0, 0.88), 70),
             ("hand_out", (0.62, -0.45, 0.95), (0.19, -0.01, 0.79), 85),
             ("hand_in", (-0.15, -0.5, 0.9), (0.19, -0.01, 0.79), 85),
             ("foot", (0.45, -0.6, 0.3), (0.09, -0.05, 0.04), 85))
    for name, loc, tgt, lens in shots:
        cam.location = loc
        cd.lens = lens
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y")
        sc.render.filepath = os.path.join(PREVIEW_DIR, name + ".png")
        bpy.ops.render.render(write_still=True)
    print("PREVIEW", PREVIEW_DIR)
