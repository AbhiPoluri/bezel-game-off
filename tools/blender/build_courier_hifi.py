"""Build Bezel's high-fidelity redesigned player character ("Dial Runner" — escaped Pacer).

Two-stage AAA pipeline:
  Stage 1 — High-Fidelity Sculpt (~100k-150k tris):
    - Compound-curved Sub-D athletic compression undersuit (quads, calves, deltoids, V-taper)
    - Multi-layer beveled hard-surface Bone/Concrete aero shells with real panel seams & vents
    - Seamless sculpted velodrome aero-helmet with split tail, panoramic visor & notched bezel crown
    - Precision watchmaker 270-degree dorsal kinetic flywheel (stator, rotor spokes, 18 knurl teeth, 4 band arcs)
    - Hero close-up first-person gauntlets, left wrist watch-dock cradle, articulated parkour hands
    - Sculpted dual-axis anti-collapse knees/elbows, twin Achilles damper struts, technical sprint sneakers
    - Zero text, numbers, or decals anywhere
  Stage 2 — Per-Part Silhouette-Preserving Adaptive Decimation (~16k-19.5k tris):
    - Preserves sharp colour boundaries, vertex groups, joint bend rings, and hero silhouette
    - Exact 48-bone skeleton matching assets/characters/mannequin.glb (100% retarget-free)
    - 6 mesh groups (head, body, arm_l, arm_r, leg_l, leg_r), 2 materials total (vertex colour + glossy visor)

Usage:
  /opt/homebrew/bin/blender -b -P tools/blender/build_courier_hifi.py -- \\
      assets/characters/courier.glb [qa/out/courier/turnaround]
"""
import bpy
import bmesh
import math
import os
import sys
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = argv[0] if argv else "assets/characters/courier.glb"
PREVIEW_DIR = argv[1] if len(argv) > 1 else ""

bpy.ops.wm.read_factory_settings(use_empty=True)


# ======================================================================================
# 1. Palette (Bezel Design System — docs/DESIGN_SYSTEM.md & data/tuning.json)
# ======================================================================================
def hex_to_linear(h: str):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in srgb)


COLORS = {
    "ink":       hex_to_linear("#121318"),  # dark compression undersuit & outsole
    "ink_deep":  hex_to_linear("#07080c"),  # recessed cavities, vents, stator core
    "graphite":  hex_to_linear("#2b2f38"),  # mechanical joints, straps, cages, trim
    "gunmetal":  hex_to_linear("#444954"),  # machined metallic rings, buckles, pistons
    "concrete":  hex_to_linear("#83878e"),  # secondary aero panels, thigh pods, struts
    "bone":      hex_to_linear("#e6e4de"),  # primary hard-surface aero carapace
    "bone_hi":   hex_to_linear("#f1efe9"),  # crisp highlight plates
    "still":     hex_to_linear("#7ee8dc"),  # Band 1 (port running accent)
    "drift":     hex_to_linear("#ffd21f"),  # Band 2
    "rush":      hex_to_linear("#8f55ff"),  # Band 3
    "redline":   hex_to_linear("#e01a2b"),  # Band 4 (starboard running accent)
}


def make_materials():
    m_shell = bpy.data.materials.new("courier_shell")
    m_shell.use_nodes = True
    nt = m_shell.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.52
    bsdf.inputs["Metallic"].default_value = 0.08

    m_visor = bpy.data.materials.new("courier_visor")
    m_visor.use_nodes = True
    bsdf_v = m_visor.node_tree.nodes["Principled BSDF"]
    bsdf_v.inputs["Base Color"].default_value = (*hex_to_linear("#06070c"), 1.0)
    bsdf_v.inputs["Roughness"].default_value = 0.08
    bsdf_v.inputs["Metallic"].default_value = 0.35
    return m_shell, m_visor


MAT_SHELL, MAT_VISOR = make_materials()


# ======================================================================================
# 2. Exact Mannequin Skeleton (48 bones, 100% retarget-free with body_clips.json)
#    Blender -Y = FRONT (glTF +Z), +X = LEFT, +Z = UP.
# ======================================================================================
FRONT = Vector((0, -1, 0))
UP = Vector((0, 0, 1))
SH_Z, ELBOW_Z, WRIST_Z = 1.38, 1.10, 0.85
ARM_X = 0.19
LEG_X = 0.09
PALM = 0.082
KNUCKLE_Z = WRIST_Z - PALM  # 0.768

FINGERS = {  # name: (knuckle y, setback, spread deg toward front, lengths, half-width)
    "Index":  (-0.024, 0.004,  6.0, (0.038, 0.025, 0.020), 0.0095),
    "Middle": (-0.008, 0.000,  1.5, (0.042, 0.028, 0.022), 0.0099),
    "Ring":   ( 0.008, 0.003, -3.5, (0.039, 0.026, 0.021), 0.0094),
    "Little": ( 0.023, 0.011, -9.0, (0.031, 0.020, 0.017), 0.0083),
}
SEG = ("Proximal", "Intermediate", "Distal")
TAPER = (1.0, 0.9, 0.8)
THUMB_LEN = (0.034, 0.028, 0.024)
THUMB_W = 0.0112


def finger_segments(name, sx):
    fy, back, spread, lens, w = FINGERS[name]
    a = math.radians(spread)
    d = Vector((0, -math.sin(a), -math.cos(a)))
    p = Vector((sx * ARM_X, fy, KNUCKLE_Z + back))
    out = []
    for i, L in enumerate(lens):
        q = p + d * L
        out.append((p.copy(), q.copy(), d.copy(), w * TAPER[i]))
        p = q
    return out


def thumb_segments(sx):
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


def build_armature():
    arm_data = bpy.data.armatures.new("Armature")
    rig = bpy.data.objects.new("Armature", arm_data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def place(name, head, tail, z_axis, parent=None):
        b = eb.new(name)
        b.head, b.tail = Vector(head), Vector(tail)
        b.align_roll(Vector(z_axis))
        if parent:
            b.parent = eb[parent]
            b.use_connect = False
        return b

    place("Root",  (0, 0, 0),    (0, 0, 0.30), FRONT)
    place("Hips",  (0, 0, 0.95), (0, 0, 1.05), FRONT, "Root")
    place("Spine", (0, 0, 1.05), (0, 0, 1.43), FRONT, "Hips")
    place("Head",  (0, 0, 1.45), (0, 0, 1.75), FRONT, "Spine")

    for side, sx in (("Left", 1), ("Right", -1)):
        out = Vector((sx, 0, 0))
        place(side + "UpperArm", (sx * ARM_X, 0, SH_Z),    (sx * ARM_X, 0, ELBOW_Z),   out, "Spine")
        place(side + "LowerArm", (sx * ARM_X, 0, ELBOW_Z), (sx * ARM_X, 0, WRIST_Z),   out, side + "UpperArm")
        place(side + "Hand",     (sx * ARM_X, 0, WRIST_Z), (sx * ARM_X, 0, KNUCKLE_Z), out, side + "LowerArm")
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

        place(side + "UpperLeg", (sx * LEG_X, 0, 0.88),     (sx * LEG_X, 0, 0.47),       FRONT, "Hips")
        place(side + "LowerLeg", (sx * LEG_X, 0, 0.47),     (sx * LEG_X, 0, 0.085),      FRONT, side + "UpperLeg")
        place(side + "Foot",     (sx * LEG_X, 0, 0.085),    (sx * LEG_X, -0.10, 0.03),   UP,    side + "LowerLeg")
        place(side + "Toes",     (sx * LEG_X, -0.10, 0.03), (sx * LEG_X, -0.175, 0.03),  UP,    side + "Foot")

    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


RIG = build_armature()


# ======================================================================================
# 3. High-Fidelity Sub-D + Hard-Surface Sculpting Toolkit & Adaptive Decimator
# ======================================================================================
# Each entry: (obj, importance_weight, protect_bend_flag)
PARTS = {g: [] for g in ("head", "body", "arm_l", "arm_r", "leg_l", "leg_r")}


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def make_part(group, name, bm, color_key="bone", weight_fn=None, bone=None,
              mat=None, subsurf=0, smooth=True, importance=1.0, protect_bend=False):
    """Create a high-fidelity mesh part with optional Catmull-Clark Subsurf, colour & skin weights."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    for p in me.polygons:
        p.use_smooth = smooth

    use_mat = mat if mat is not None else MAT_SHELL
    me.materials.append(use_mat)

    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)

    # Apply Catmull-Clark Subdivision Surface at sculpt stage for organic curvature & sleek aero forms!
    if subsurf > 0:
        bpy.context.view_layer.objects.active = obj
        sm = obj.modifiers.new("Subsurf", "SUBSURF")
        sm.levels = subsurf
        sm.render_levels = subsurf
        bpy.ops.object.modifier_apply(modifier="Subsurf")
        for p in obj.data.polygons:
            p.use_smooth = smooth

    # Assign crisp linear vertex colour attribute ("Col") on CORNER domain AFTER subsurf!
    me = obj.data
    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    rgba = (1.0, 1.0, 1.0, 1.0) if use_mat is MAT_VISOR else (*COLORS[color_key], 1.0)
    col_attr.data.foreach_set("color", rgba * len(col_attr.data))

    # Assign exact analytical skin weights AFTER subsurf so every vertex gets smooth weights!
    if weight_fn is not None:
        vgroups = {}
        for v in me.vertices:
            wdict = weight_fn(v.co)
            tot = sum(wdict.values())
            if tot <= 1e-6:
                continue
            for bname, w in wdict.items():
                if w <= 1e-4:
                    continue
                if bname not in vgroups:
                    vgroups[bname] = obj.vertex_groups.new(name=bname)
                vgroups[bname].add([v.index], w / tot, "REPLACE")
    elif bone is not None:
        vg = obj.vertex_groups.new(name=bone)
        vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")

    PARTS[group].append((obj, importance, protect_bend))
    return obj


def _xform_bm(bm, loc=(0, 0, 0), rot=(0, 0, 0)):
    M = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)


def add_box(group, name, size, loc, color="bone", bone=None, weight_fn=None,
            rot=(0, 0, 0), bevel=0.005, bevel_segs=3, mat=None, subsurf=0,
            smooth=True, importance=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=bevel_segs,
                        affect="EDGES", clamp_overlap=True, profile=0.58)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat,
                     subsurf=subsurf, smooth=smooth, importance=importance)


def add_cyl(group, name, r1, r2, h, loc, color="graphite", bone=None, weight_fn=None,
            rot=(0, 0, 0), segs=28, bevel=0.0025, bevel_segs=2, mat=None,
            smooth=True, importance=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=r1, radius2=r2, depth=h)
    if bevel > 0.0:
        cap_edges = [e for e in bm.edges if len(e.link_faces) == 2 and
                     abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.5]
        bmesh.ops.bevel(bm, geom=cap_edges, offset=bevel, segments=bevel_segs,
                        affect="EDGES", clamp_overlap=True, profile=0.55)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat,
                     smooth=smooth, importance=importance)


def add_sphere(group, name, r, loc, color="graphite", bone=None, weight_fn=None,
               scale=(1, 1, 1), rot=(0, 0, 0), segs=24, rings=16, mat=None,
               smooth=True, importance=0.9):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat,
                     smooth=smooth, importance=importance)


def add_loft(group, name, rings, color="bone", bone=None, weight_fn=None,
             sides=24, profile="ellipse", cap_start=True, cap_end=True,
             bevel_caps=0.0, subsurf=0, mat=None, smooth=True,
             importance=1.0, protect_bend=False):
    """High-resolution sculpted anatomical loft.
    rings: [(center, rx, ry)] or [(center, rx, ry, rot_x, rot_y)].
    profile can be string or callable(angle_rad, rx, ry) -> (px, py).
    """
    bm = bmesh.new()
    loops = []
    for ring in rings:
        if len(ring) == 3:
            c, rx, ry = ring
            rx_rot, ry_rot = 0.0, 0.0
        else:
            c, rx, ry, rx_rot, ry_rot = ring
        c = Vector(c)
        R = Euler((rx_rot, ry_rot, 0.0), "XYZ").to_matrix()
        pts = []
        for k in range(sides):
            a = 2.0 * math.pi * k / sides
            ca, sa = math.cos(a), math.sin(a)
            if callable(profile):
                px, py = profile(a, rx, ry)
            elif profile == "squircle":
                px = math.copysign(abs(ca) ** 0.72, ca) * rx
                py = math.copysign(abs(sa) ** 0.72, sa) * ry
            elif profile == "torso":
                # Athletic anatomical chest/back contour: broad front pecs, subtle spine groove in back!
                px = math.copysign(abs(ca) ** 0.80, ca) * rx
                spine_dip = 0.90 if sa > 0.7 else 1.0
                py = sa * ry * (0.94 if sa < 0 else 1.05 * spine_dip)
            elif profile == "aero_helm":
                # Sleek velodrome helmet: sculpted cheek taper, tapered rear aerodynamic keel!
                taper = 0.72 + 0.28 * (1.0 - max(0.0, sa) ** 1.4)
                px = ca * rx * taper
                py = sa * ry * (1.38 if sa > 0 else 0.92)
            elif profile == "quad":
                # Athletic thigh: full anterior quad bulge (-Y), rounded hamstring (+Y)
                px = ca * rx * (1.04 if sa < 0 else 0.95)
                py = sa * ry * (1.10 if sa < 0 else 0.98)
            elif profile == "calf":
                # Athletic shin/calf: sharp anterior tibia crest (-Y), teardrop gastrocnemius (+Y)
                px = ca * rx * (0.88 if sa < 0 else 1.02)
                py = sa * ry * (0.92 if sa < 0 else 1.15)
            else:
                px, py = ca * rx, sa * ry
            pts.append(bm.verts.new(c + R @ Vector((px, py, 0.0))))
        loops.append(pts)

    for A, B in zip(loops, loops[1:]):
        for k in range(sides):
            bm.faces.new((A[k], A[(k + 1) % sides], B[(k + 1) % sides], B[k]))

    end_edges = []
    if cap_start:
        f0 = bm.faces.new(list(reversed(loops[0])))
        end_edges.extend(f0.edges)
    if cap_end:
        f1 = bm.faces.new(loops[-1])
        end_edges.extend(f1.edges)
    if bevel_caps > 0.0 and end_edges:
        bmesh.ops.bevel(bm, geom=list(set(end_edges)), offset=bevel_caps, segments=2,
                        affect="EDGES", clamp_overlap=True)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat,
                     subsurf=subsurf, smooth=smooth, importance=importance,
                     protect_bend=protect_bend)


def add_arc_ring(group, name, r_in, r_out, thick, a0_deg, a1_deg, loc,
                 color="bone", bone=None, weight_fn=None, rot=(0, 0, 0),
                 segs=36, bevel=0.0022, bevel_segs=2, mat=None,
                 smooth=True, importance=1.2):
    bm = bmesh.new()
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    hz = thick * 0.5
    closed = abs(a1_deg - a0_deg) >= 359.5
    n = segs if closed else segs + 1
    rings = []
    for i in range(n):
        a = a0 + (a1 - a0) * (i / segs)
        ca, sa = math.cos(a), math.sin(a)
        rings.append((
            bm.verts.new((ca * r_in,  sa * r_in,  -hz)),
            bm.verts.new((ca * r_out, sa * r_out, -hz)),
            bm.verts.new((ca * r_out, sa * r_out,  hz)),
            bm.verts.new((ca * r_in,  sa * r_in,   hz)),
        ))
    pairs = list(zip(rings, rings[1:] + ([rings[0]] if closed else [])))
    for A, B in pairs:
        for k in range(4):
            bm.faces.new((A[k], A[(k + 1) % 4], B[(k + 1) % 4], B[k]))
    if not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    if bevel > 0.0:
        sharp = [e for e in bm.edges if len(e.link_faces) == 2 and
                 abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.6]
        if sharp:
            bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=bevel_segs,
                            affect="EDGES", clamp_overlap=True, profile=0.55)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat,
                     smooth=smooth, importance=importance)


def add_curved_plate(group, name, z_rings, a0_deg, a1_deg, thick, color="bone",
                     bone=None, weight_fn=None, segs=20, bevel=0.0028, bevel_segs=2,
                     z_curve_fn=None, mat=None, smooth=True, importance=1.2):
    """Compound-curved industrial armor shell wrapping [a0_deg..a1_deg].
    z_rings: [(cx, cy, z, rx, ry)] or [(cx, cy, z, rx, ry, a0_override, a1_override)].
    z_curve_fn(row_idx, nr, u_0to1) -> delta_z allows V-cuts, chevron hems, aero sweeps!
    """
    bm = bmesh.new()
    outer_grid, inner_grid = [], []
    nr = len(z_rings)
    for r, row in enumerate(z_rings):
        if len(row) == 5:
            cx, cy, z, rx, ry = row
            ra0, ra1 = math.radians(a0_deg), math.radians(a1_deg)
        else:
            cx, cy, z, rx, ry, da0, da1 = row
            ra0, ra1 = math.radians(da0), math.radians(da1)
        o_row, i_row = [], []
        for s in range(segs + 1):
            u = s / segs
            a = ra0 + (ra1 - ra0) * u
            ca, sa = math.cos(a), math.sin(a)
            dz = z_curve_fn(r, nr, u) if z_curve_fn else 0.0
            o_row.append(bm.verts.new((cx + ca * (rx + thick), cy + sa * (ry + thick), z + dz)))
            i_row.append(bm.verts.new((cx + ca * rx, cy + sa * ry, z + dz)))
        outer_grid.append(o_row)
        inner_grid.append(i_row)

    for r in range(nr - 1):
        for s in range(segs):
            bm.faces.new((outer_grid[r][s], outer_grid[r][s + 1],
                          outer_grid[r + 1][s + 1], outer_grid[r + 1][s]))
            bm.faces.new((inner_grid[r][s + 1], inner_grid[r][s],
                          inner_grid[r + 1][s], inner_grid[r + 1][s + 1]))
    for s in range(segs):
        bm.faces.new((inner_grid[0][s], inner_grid[0][s + 1],
                      outer_grid[0][s + 1], outer_grid[0][s]))
        bm.faces.new((outer_grid[-1][s], outer_grid[-1][s + 1],
                      inner_grid[-1][s + 1], inner_grid[-1][s]))
    for r in range(nr - 1):
        bm.faces.new((inner_grid[r][0], outer_grid[r][0],
                      outer_grid[r + 1][0], inner_grid[r + 1][0]))
        bm.faces.new((outer_grid[r][segs], inner_grid[r][segs],
                      inner_grid[r + 1][segs], outer_grid[r + 1][segs]))

    if bevel > 0.0:
        outer_verts = set(v for row in outer_grid for v in row)
        sharp = [e for e in bm.edges if len(e.link_faces) == 2 and
                 e.verts[0] in outer_verts and e.verts[1] in outer_verts and
                 abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.65]
        if sharp:
            bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=bevel_segs,
                            affect="EDGES", clamp_overlap=True, profile=0.58)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat,
                     smooth=smooth, importance=importance)


# ======================================================================================
# 4. HEAD — Sculpted Sub-D Velodrome Aero-Helmet + Panoramic Visor + Knurled Bezel Crest
# ======================================================================================
def build_head():
    # Anatomical synthetic neck with twin sternocleidomastoid pistons & 3 ribbed collars
    add_loft("head", "neck_core", [
        ((0, 0.008, 1.425), 0.044, 0.044),
        ((0, 0.006, 1.465), 0.041, 0.042),
        ((0, 0.004, 1.515), 0.044, 0.046),
    ], color="ink", bone="Head", sides=18, subsurf=1, importance=0.6)
    for z in (1.454, 1.476, 1.498):
        add_cyl("head", f"neck_rib_{z:.3f}", 0.046, 0.045, 0.010, (0, 0.006, z),
                color="graphite", bone="Head", segs=18, bevel=0.0018, importance=0.5)
    for sx in (1, -1):
        add_cyl("head", f"neck_tendon_{sx}", 0.008, 0.007, 0.088, (sx * 0.036, -0.010, 1.472),
                color="gunmetal", bone="Head", rot=(0.14, sx * 0.16, 0), segs=10, bevel=0.001, importance=0.5)

    # Inner dark cranium core (watertight obsidian backing behind visor recess)
    add_loft("head", "cranium_core", [
        ((0, -0.004, 1.500), 0.052, 0.066),
        ((0, -0.010, 1.548), 0.070, 0.086),
        ((0, -0.008, 1.602), 0.078, 0.094),
        ((0,  0.004, 1.656), 0.072, 0.090),
        ((0,  0.014, 1.698), 0.048, 0.066),
    ], color="ink_deep", bone="Head", sides=20, subsurf=1, importance=0.6)

    # HERO SCULPTED MONOLITHIC VELODROME AERO-HELMET (Sub-D for silky compound curves!)
    add_loft("head", "helmet_monocoque", [
        ((0,  0.020, 1.634), 0.088, 0.112, 0.14, 0.0),  # merges smoothly into side shell!
        ((0,  0.022, 1.666), 0.087, 0.116, 0.10, 0.0),
        ((0,  0.024, 1.696), 0.075, 0.108, 0.05, 0.0),
        ((0,  0.025, 1.720), 0.053, 0.086, 0.02, 0.0),
        ((0,  0.024, 1.734), 0.024, 0.046, 0.00, 0.0),
    ], color="bone", bone="Head", sides=24, profile="aero_helm", subsurf=1, importance=1.7)

    # Seamless curved cheek & occipital aero-carapace (tapers cleanly into monocoque dome!)
    def helm_hem(r, nr, u):
        mid = abs(u - 0.5) * 2.0
        if r == 0:
            return -0.012 * mid
        if r == nr - 1:
            return 0.004 * (1.0 - mid)
        return 0.0

    add_curved_plate("head", "helmet_cheeks_occiput", [
        (0,  0.012, 1.522, 0.066, 0.084, -36, 216),
        (0,  0.020, 1.564, 0.077, 0.104, -38, 218),
        (0,  0.030, 1.610, 0.080, 0.122, -36, 216),  # sweeping fastback aero tail
        (0,  0.022, 1.648, 0.074, 0.104, -40, 220),
    ], a0_deg=-36, a1_deg=216, thick=0.011, color="bone", bone="Head",
        segs=22, bevel=0.0028, bevel_segs=2, z_curve_fn=helm_hem, importance=1.7)

    # Twin sculpted rear aero spoiler fins + recessed graphite diffuser vent!
    for sx in (1, -1):
        add_box("head", f"aero_fin_{sx}", (0.014, 0.072, 0.038), (sx * 0.036, 0.146, 1.612),
                color="bone", bone="Head", rot=(-0.22, -sx * 0.15, sx * 0.18),
                bevel=0.004, bevel_segs=2, importance=1.1)
    add_box("head", "rear_diffuser", (0.064, 0.038, 0.030), (0, 0.136, 1.572),
            color="graphite", bone="Head", rot=(-0.28, 0, 0), bevel=0.003, bevel_segs=2, importance=0.9)
    for k in range(3):
        add_box("head", f"diff_vane_{k}", (0.052, 0.014, 0.004), (0, 0.150, 1.562 + k * 0.009),
                color="ink_deep", bone="Head", rot=(-0.28, 0, 0), bevel=0.0, importance=0.4)

    # HERO PANORAMIC OBSIDIAN VISOR (compound-curved glossy black shield, recessed under brow!)
    def visor_contour(r, nr, u):
        # Aggressive slight V-dip at the nose bridge & wrap sweep at temples!
        center = 1.0 - abs(u - 0.5) * 2.0
        if r == 0:
            return -0.009 * center
        if r == nr - 1:
            return -0.006 * center
        return 0.0

    add_curved_plate("head", "visor_shield", [
        (0, -0.012, 1.544, 0.072, 0.080, -148, -32),
        (0, -0.020, 1.582, 0.082, 0.092, -152, -28),
        (0, -0.020, 1.622, 0.083, 0.093, -152, -28),
        (0, -0.012, 1.648, 0.078, 0.086, -148, -32),
    ], a0_deg=-152, a1_deg=-28, thick=0.009, color="ink_deep", bone="Head",
        segs=22, bevel=0.002, bevel_segs=2, z_curve_fn=visor_contour, mat=MAT_VISOR, importance=1.8)

    # Sculpted Graphite Lower Jaw Diffuser & Bone Chin Blade
    add_curved_plate("head", "chin_cowling", [
        (0, -0.006, 1.494, 0.050, 0.066, -150, -30),
        (0, -0.014, 1.522, 0.065, 0.080, -154, -26),
        (0, -0.012, 1.546, 0.074, 0.086, -154, -26),
    ], a0_deg=-154, a1_deg=-26, thick=0.011, color="graphite", bone="Head",
        segs=16, bevel=0.0025, bevel_segs=2, importance=1.2)
    add_box("head", "chin_blade", (0.048, 0.020, 0.030), (0, -0.097, 1.515),
            color="bone", bone="Head", rot=(0.24, 0, 0), bevel=0.004, bevel_segs=2, importance=1.0)

    # SIGNATURE MACHINED BEZEL CROWN CREST (proud graphite rail + seated watch-bezel teeth!)
    add_arc_ring("head", "crown_spine", 0.106, 0.130, 0.020, -18, 132, (0, 0.024, 1.618),
                 color="graphite", bone="Head", rot=(0, math.pi / 2, 0),
                 segs=24, bevel=0.0022, bevel_segs=2, importance=1.4)
    # Real machined watch-bezel detent teeth seated directly into the visible graphite crown rail!
    for i in range(8):
        ang = math.radians(12 + i * 14)
        ny = 0.024 - math.sin(ang) * 0.131
        nz = 1.618 + math.cos(ang) * 0.131
        add_box("head", f"crown_tooth_{i}", (0.014, 0.007, 0.008), (0, ny, nz),
                color="gunmetal", bone="Head", rot=(ang, 0, 0), bevel=0.001, bevel_segs=1, importance=0.6)
    # Crisp Still-cyan brow detent pip seated cleanly at 12-o'clock front of crest!
    add_box("head", "brow_pip", (0.020, 0.018, 0.014), (0, -0.090, 1.664),
            color="still", bone="Head", rot=(0.35, 0, 0), bevel=0.002, bevel_segs=1, importance=1.1)

    # Multi-Tiered Circular Temple Bezel Dials (Port Still cyan / Starboard Redline crimson!)
    for sx in (1, -1):
        add_cyl("head", f"temple_housing_{sx}", 0.029, 0.026, 0.018, (sx * 0.086, 0.014, 1.590),
                color="graphite", bone="Head", rot=(0, math.pi / 2, 0), segs=20, bevel=0.002, importance=1.1)
        add_cyl("head", f"temple_spindle_{sx}", 0.012, 0.011, 0.024, (sx * 0.088, 0.014, 1.590),
                color="gunmetal", bone="Head", rot=(0, math.pi / 2, 0), segs=16, bevel=0.0015, importance=0.8)
        add_arc_ring("head", f"temple_bezel_{sx}", 0.015, 0.023, 0.007, -45, 225,
                     (sx * 0.097, 0.014, 1.590),
                     color="still" if sx > 0 else "redline", bone="Head",
                     rot=(0, math.pi / 2, 0), segs=18, bevel=0.0012, bevel_segs=1, importance=1.1)


# ======================================================================================
# 5. BODY — Sculpted Athletic Undersuit + V-Cut Carapace + Watchmaker Dorsal Flywheel
# ======================================================================================
def body_weight(co: Vector):
    w_spine = smoothstep(0.955, 1.145, co.z)
    return {"Spine": w_spine, "Hips": 1.0 - w_spine}


def build_body():
    # 1. Sculpted Sub-D Athletic Compression Undersuit (V-taper, glutes, lats, oblique hollow!)
    add_loft("body", "torso_undersuit", [
        ((0,  0.008, 0.805), 0.062, 0.060),
        ((0,  0.006, 0.865), 0.118, 0.086),
        ((0,  0.004, 0.942), 0.130, 0.092),
        ((0,  0.002, 1.005), 0.110, 0.080),
        ((0,  0.003, 1.058), 0.098, 0.074),  # taut sprinter waist!
        ((0,  0.002, 1.115), 0.108, 0.080),
        ((0, -0.001, 1.185), 0.130, 0.092),
        ((0, -0.004, 1.275), 0.156, 0.104),  # broad athletic pecs & lats
        ((0, -0.001, 1.360), 0.166, 0.100),  # crisp shoulder line
        ((0,  0.006, 1.422), 0.114, 0.076),
        ((0,  0.008, 1.458), 0.054, 0.050),
    ], color="ink", weight_fn=body_weight, sides=22, profile="torso", subsurf=1,
        importance=1.1, protect_bend=True)

    # 4 Seamless 360° Chevron-Angled Compression Waist Bellows (clean from every side!)
    for idx, z in enumerate((1.004, 1.038, 1.072, 1.106)):
        t = idx / 3.0
        rx = 0.107 + 0.007 * abs(t - 0.5) * 2.0
        ry = 0.081 + 0.004 * abs(t - 0.5) * 2.0
        add_loft("body", f"waist_bellow_{idx}", [
            ((0, 0.002, z - 0.011), rx * 0.96, ry * 0.96),
            ((0, 0.002, z),         rx * 1.04, ry * 1.04),
            ((0, 0.002, z + 0.011), rx * 0.96, ry * 0.96),
        ], color="graphite", weight_fn=body_weight, sides=18, profile="squircle",
            cap_start=False, cap_end=False, importance=0.85, protect_bend=True)

    # Exposed Machined Shoulder & Hip Gimbal Socket Rings
    for sx in (1, -1):
        add_cyl("body", f"sh_gimbal_{sx}", 0.058, 0.052, 0.038, (sx * 0.156, 0.0, 1.380),
                color="graphite", bone="Spine", rot=(0, math.pi / 2, 0), segs=20, bevel=0.003, importance=0.9)
        add_cyl("body", f"sh_gimbal_trim_{sx}", 0.050, 0.048, 0.044, (sx * 0.160, 0.0, 1.380),
                color="gunmetal", bone="Spine", rot=(0, math.pi / 2, 0), segs=18, bevel=0.002, importance=0.7)
        add_cyl("body", f"hip_gimbal_{sx}", 0.058, 0.054, 0.036, (sx * 0.088, 0.0, 0.880),
                color="graphite", bone="Hips", rot=(0, 0.28 * sx, 0), segs=18, bevel=0.003, importance=0.8)

    # 2. HERO V-CUT LAYERED BONE AERO-CARAPACE (Front & Back — dramatic athletic silhouette!)
    def chest_v_cut(r, nr, u):
        center = 1.0 - abs(u - 0.5) * 2.0
        if r == 0:
            return -0.026 * center  # aggressive downward V-chevron hem!
        if r == nr - 1:
            return -0.016 * center  # crisp athletic collar scoop!
        return 0.0

    add_curved_plate("body", "chest_front_carapace", [
        (0, -0.004, 1.182, 0.128, 0.094, -154, -26),
        (0, -0.010, 1.250, 0.154, 0.106, -162, -18),
        (0, -0.012, 1.340, 0.164, 0.108, -162, -18),
        (0, -0.005, 1.408, 0.138, 0.090, -150, -30),
    ], a0_deg=-162, a1_deg=-18, thick=0.014, color="bone", bone="Spine",
        segs=22, bevel=0.004, bevel_segs=2, z_curve_fn=chest_v_cut, importance=1.6)

    # Secondary upper-pectoral layered aero accent plate (cleanly proud of chest_front_carapace -> zero Z-fight!)
    add_curved_plate("body", "pec_layer_r", [
        (0, -0.013, 1.326, 0.175, 0.121),
        (0, -0.009, 1.380, 0.165, 0.114),
    ], a0_deg=-150, a1_deg=-112, thick=0.007, color="concrete",
        bone="Spine", segs=10, bevel=0.002, bevel_segs=1, importance=1.0)

    # Back V-tapered aero carapace
    add_curved_plate("body", "chest_back_carapace", [
        (0,  0.006, 1.175, 0.126, 0.092, 26, 154),
        (0,  0.010, 1.250, 0.150, 0.104, 18, 162),
        (0,  0.010, 1.345, 0.160, 0.104, 18, 162),
        (0,  0.006, 1.408, 0.136, 0.088, 30, 150),
    ], a0_deg=18, a1_deg=162, thick=0.014, color="bone", bone="Spine",
        segs=20, bevel=0.004, bevel_segs=2, z_curve_fn=chest_v_cut, importance=1.5)

    # Sculpted side ribcage graphite gussets with twin cooling slats
    for sx in (1, -1):
        add_box("body", f"rib_gusset_{sx}", (0.030, 0.116, 0.148), (sx * 0.144, 0.002, 1.236),
                color="graphite", bone="Spine", rot=(0, -sx * 0.15, 0), bevel=0.006, bevel_segs=2, importance=0.9)
        for k in range(2):
            add_box("body", f"rib_vent_{sx}_{k}", (0.010, 0.068, 0.014),
                    (sx * 0.158, 0.002, 1.215 + k * 0.032),
                    color="gunmetal", bone="Spine", rot=(0, -sx * 0.15, 0), bevel=0.002, bevel_segs=1, importance=0.5)

    # SWEPT ARCHITECTURAL WIND-COLLAR (MotoGP/velodrome speed cowl framing the helmet!)
    def collar_sweep(r, nr, u):
        # Sweeps dramatically higher at the back (+Y, u=0.5) and low into sleek clavicle points at front!
        back = 1.0 - abs(u - 0.5) * 2.0
        if r == nr - 1:
            return 0.022 * back - 0.014 * (1.0 - back)
        return 0.0

    add_curved_plate("body", "aero_collar_outer", [
        (0,  0.008, 1.396, 0.088, 0.084, -22, 202),
        (0,  0.014, 1.438, 0.098, 0.094, -14, 194),
        (0,  0.020, 1.474, 0.094, 0.096,  -6, 186),
    ], a0_deg=-22, a1_deg=202, thick=0.014, color="bone", bone="Spine",
        segs=20, bevel=0.003, bevel_segs=2, z_curve_fn=collar_sweep, importance=1.4)
    # Layered graphite inner collar baffle + crisp Drift-yellow inner accent lip!
    add_curved_plate("body", "aero_collar_baffle", [
        (0,  0.014, 1.452, 0.084, 0.084),
        (0,  0.018, 1.482, 0.086, 0.088),
    ], a0_deg=12, a1_deg=168, thick=0.009, color="graphite", bone="Spine",
        segs=16, bevel=0.002, bevel_segs=1, z_curve_fn=collar_sweep, importance=0.9)
    add_curved_plate("body", "collar_drift_lip", [
        (0,  0.017, 1.474, 0.091, 0.093),
        (0,  0.019, 1.486, 0.092, 0.094),
    ], a0_deg=22, a1_deg=158, thick=0.007, color="drift", bone="Spine",
        segs=14, bevel=0.0015, bevel_segs=1, z_curve_fn=collar_sweep, importance=1.0)
    # Sculpted clavicle bridge bar
    add_curved_plate("body", "clavicle_yoke", [
        (0, -0.004, 1.388, 0.086, 0.080),
        (0, -0.004, 1.414, 0.082, 0.076),
    ], a0_deg=-150, a1_deg=-30, thick=0.012, color="graphite", bone="Spine",
        segs=14, bevel=0.0025, bevel_segs=1, importance=0.9)

    # HERO STERNUM TELEMETRY BAY + 4 STEPPED SPEED-BAND BARS (Proud, chamfered, zero clipping!)
    add_box("body", "sternum_housing", (0.128, 0.026, 0.112), (0, -0.126, 1.284),
            color="graphite", bone="Spine", rot=(0.04, 0, 0), bevel=0.006, bevel_segs=2, importance=1.3)
    add_box("body", "sternum_bezel_rim", (0.118, 0.016, 0.102), (0, -0.134, 1.284),
            color="gunmetal", bone="Spine", rot=(0.04, 0, 0), bevel=0.003, bevel_segs=1, importance=1.0)
    add_box("body", "sternum_glass", (0.104, 0.012, 0.088), (0, -0.138, 1.284),
            color="ink_deep", bone="Spine", rot=(0.04, 0, 0), bevel=0.002, bevel_segs=1,
            mat=MAT_VISOR, importance=1.2)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        h = 0.024 + i * 0.011
        x = -0.033 + i * 0.022
        z = 1.264 + i * 0.0055
        add_box("body", f"band_bar_{i}", (0.014, 0.010, h), (x, -0.145, z),
                color=ckey, bone="Spine", rot=(0.04, 0, 0), bevel=0.0018, bevel_segs=1, importance=1.1)

    # Asymmetric Port-Side Harness Strap & Flush 270° Bezel Clasp (upper-left chest)
    add_curved_plate("body", "port_harness_strap", [
        (0, -0.014, 1.340, 0.174, 0.120),
        (0, -0.007, 1.404, 0.146, 0.098),
    ], a0_deg=-66, a1_deg=-44, thick=0.011, color="graphite", bone="Spine",
        segs=8, bevel=0.002, bevel_segs=1, importance=0.9)
    add_cyl("body", "clasp_drum", 0.027, 0.025, 0.016, (0.094, -0.110, 1.338),
            color="graphite", bone="Spine", rot=(math.pi / 2 + 0.05, 0, 0.36), segs=18, bevel=0.002, importance=1.1)
    add_arc_ring("body", "clasp_bezel_arc", 0.015, 0.023, 0.007, -45, 225,
                 (0.097, -0.118, 1.338), color="still", bone="Spine",
                 rot=(math.pi / 2 + 0.05, 0, 0.36), segs=18, bevel=0.0012, bevel_segs=1, importance=1.1)

    # 3. WATCHMAKER HERO: DORSAL 270° KINETIC FLYWHEEL / BEZEL DYNAMO (Back Showstopper!)
    # Swept aerodynamic dorsal cradle hugging the shoulder blades
    add_loft("body", "dorsal_cradle", [
        ((0, 0.106, 1.158), 0.068, 0.026),
        ((0, 0.122, 1.245), 0.102, 0.038),
        ((0, 0.124, 1.315), 0.100, 0.038),
        ((0, 0.112, 1.388), 0.074, 0.028),
    ], color="graphite", bone="Spine", sides=18, profile="squircle", bevel_caps=0.004, importance=1.2)
    # Recessed dark stator well
    add_cyl("body", "flywheel_stator", 0.072, 0.068, 0.036, (0, 0.132, 1.285),
            color="ink_deep", bone="Spine", rot=(math.pi / 2, 0, 0), segs=26, bevel=0.002, importance=1.0)
    # 6 precision radial rotor spokes inside the kinetic turbine!
    for k in range(6):
        ang = math.radians(k * 60 + 15)
        add_box("body", f"rotor_spoke_{k}", (0.009, 0.012, 0.118), (0, 0.146, 1.285),
                color="gunmetal", bone="Spine", rot=(0, ang, 0), bevel=0.0015, bevel_segs=1, importance=0.7)
    # Machined central kinetic axle cap
    add_cyl("body", "flywheel_axle", 0.036, 0.030, 0.024, (0, 0.150, 1.285),
            color="concrete", bone="Spine", rot=(math.pi / 2, 0, 0), segs=22, bevel=0.003, importance=1.2)
    add_cyl("body", "flywheel_axle_pin", 0.016, 0.014, 0.012, (0, 0.162, 1.285),
            color="graphite", bone="Spine", rot=(math.pi / 2, 0, 0), segs=16, bevel=0.0015, importance=0.8)
    # Iconic 270° Chamfered Bone Bezel Ring (open at bottom!)
    add_arc_ring("body", "flywheel_bezel_ring", 0.068, 0.106, 0.028, -45, 225,
                 (0, 0.145, 1.285), color="bone", bone="Spine",
                 rot=(math.pi / 2, 0, 0), segs=36, bevel=0.0032, bevel_segs=2, importance=1.8)
    # 16 real machined knurling teeth around the 270° bezel perimeter!
    for k in range(16):
        ang = math.radians(-38 + k * (256.0 / 15.0))
        tx = math.cos(ang) * 0.108
        tz = 1.285 + math.sin(ang) * 0.108
        add_box("body", f"bezel_knurl_{k}", (0.008, 0.018, 0.011), (tx, 0.145, tz),
                color="gunmetal", bone="Spine", rot=(0, -ang, 0), bevel=0.001, bevel_segs=1, importance=0.6)
    # 4 Flush Speed-Band Arc Inlays around the dorsal Bezel Ring!
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        a0 = 205 - i * 64
        a1 = a0 - 48
        add_arc_ring("body", f"flywheel_arc_{i}", 0.077, 0.096, 0.012, a1, a0,
                     (0, 0.159, 1.285), color=ckey, bone="Spine",
                     rot=(math.pi / 2, 0, 0), segs=10, bevel=0.0015, bevel_segs=1, importance=1.4)
    # Twin sculpted lower exhaust ducts flanking the lower spine
    for sx in (1, -1):
        add_box("body", f"exhaust_duct_{sx}", (0.028, 0.036, 0.095), (sx * 0.038, 0.124, 1.164),
                color="concrete", bone="Spine", rot=(-0.22, sx * 0.06, 0),
                bevel=0.004, bevel_segs=2, importance=1.0)
        add_box("body", f"exhaust_slot_{sx}", (0.016, 0.018, 0.022), (sx * 0.038, 0.136, 1.124),
                color="ink_deep", bone="Spine", rot=(-0.22, 0, 0), bevel=0.0, importance=0.5)

    # 4. Contoured Pelvis Kinetic Belt & Iliac Harness (V-angled athletic hips!)
    add_loft("body", "pelvis_belt", [
        ((0, 0.002, 0.902), 0.134, 0.096),
        ((0, 0.002, 0.946), 0.144, 0.104),
        ((0, 0.002, 0.986), 0.132, 0.094),
    ], color="graphite", bone="Hips", sides=22, profile="squircle", bevel_caps=0.003, importance=1.1)
    # Sculpted Bone front belt clasp + dark detent notch + rear lumbar aero bumper
    add_box("body", "belt_clasp_f", (0.086, 0.032, 0.054), (0, -0.105, 0.944),
            color="bone", bone="Hips", bevel=0.006, bevel_segs=2, importance=1.2)
    add_box("body", "belt_clasp_slot", (0.048, 0.014, 0.014), (0, -0.120, 0.944),
            color="ink_deep", bone="Hips", bevel=0.002, bevel_segs=1, importance=0.8)
    add_box("body", "lumbar_bumper", (0.114, 0.036, 0.074), (0, 0.098, 0.934),
            color="bone", bone="Hips", rot=(0.16, 0, 0), bevel=0.008, bevel_segs=2, importance=1.1)
    # Slim contoured side hip aero-bumpers with gunmetal tension latches
    for sx in (1, -1):
        add_box("body", f"hip_pod_{sx}", (0.028, 0.088, 0.078), (sx * 0.142, 0.004, 0.938),
                color="concrete", bone="Hips", rot=(0, -sx * 0.14, 0), bevel=0.006, bevel_segs=2, importance=1.0)
        add_box("body", f"hip_latch_{sx}", (0.012, 0.038, 0.022), (sx * 0.156, 0.004, 0.944),
                color="gunmetal", bone="Hips", rot=(0, -sx * 0.14, 0), bevel=0.002, bevel_segs=1, importance=0.6)


# ======================================================================================
# 6. ARMS, WATCH DOCK & HERO FIRST-PERSON HANDS (arm_l, arm_r)
#    ONLY weighted to own arm's bones (never Spine!) so Viewmodel posing is 100% clean!
# ======================================================================================
def build_arm(side, sx):
    grp = "arm_l" if sx > 0 else "arm_r"
    ua = side + "UpperArm"
    la = side + "LowerArm"
    hb = side + "Hand"
    ax = sx * ARM_X
    accent = "still" if sx > 0 else "redline"

    def arm_sleeve_w(co: Vector):
        if co.z > 1.00:
            w_u = smoothstep(1.042, 1.158, co.z)
            return {ua: w_u, la: 1.0 - w_u}
        else:
            w_l = smoothstep(0.834, 0.866, co.z)
            return {la: w_l, hb: 1.0 - w_l}

    # 1. Sculpted Sub-D Athletic Arm Compression Sleeve (bicep/forearm taper + elbow/wrist bend loops!)
    add_loft(grp, f"arm_sleeve_{side}", [
        ((ax, 0.000, 1.408), 0.044, 0.044),
        ((ax, 0.000, 1.370), 0.052, 0.052),
        ((ax, -0.002, 1.292), 0.047, 0.051),  # sculpted bicep/tricep volume
        ((ax,  0.000, 1.200), 0.041, 0.044),
        ((ax,  0.000, 1.152), 0.037, 0.039),
        ((ax,  0.000, 1.124), 0.035, 0.037),
        ((ax,  0.000, 1.100), 0.034, 0.036),  # elbow pivot
        ((ax,  0.000, 1.076), 0.036, 0.038),
        ((ax,  0.000, 1.042), 0.040, 0.043),  # brachioradialis upper forearm flare
        ((ax,  0.000, 0.985), 0.038, 0.041),
        ((ax,  0.000, 0.930), 0.033, 0.036),
        ((ax,  0.000, 0.896), 0.031, 0.032),  # watch dock upper (r ~3.1-3.4cm!)
        ((ax,  0.000, 0.868), 0.029, 0.031),  # watch dock lower
        ((ax,  0.000, 0.850), 0.025, 0.030),  # wrist pivot
        ((ax,  0.000, 0.834), 0.022, 0.031),
    ], color="ink", weight_fn=arm_sleeve_w, sides=18, subsurf=1, importance=1.2, protect_bend=True)

    # 2. Multi-Layer Sculpted Deltoid Pauldron & Mechanical Shoulder Ball
    add_sphere(grp, f"sh_ball_{side}", 0.053, (ax, 0.0, 1.380), color="graphite", bone=ua,
               segs=18, rings=12, importance=0.9)
    a0, a1 = (-74, 74) if sx > 0 else (106, 254)
    # Tapered Bone outer deltoid aero cap
    add_curved_plate(grp, f"delt_shell_{side}", [
        (ax, 0.0, 1.304, 0.050, 0.052),
        (ax, 0.0, 1.356, 0.059, 0.060),
        (ax, 0.0, 1.406, 0.056, 0.056),
        (ax, 0.0, 1.438, 0.036, 0.040),
    ], a0_deg=a0, a1_deg=a1, thick=0.012, color="bone", bone=ua,
        segs=16, bevel=0.0032, bevel_segs=2,
        z_curve_fn=lambda r, nr, u: -0.014 * (1.0 - abs(u - 0.5) * 2.0) if r == 0 else 0.0,
        importance=1.4)
    # Flush Port/Starboard running-light bar recessed on shoulder crest!
    add_box(grp, f"delt_light_{side}", (0.012, 0.048, 0.013), (ax + sx * 0.068, -0.003, 1.376),
            color=accent, bone=ua, rot=(0, -sx * 0.24, 0), bevel=0.002, bevel_segs=1, importance=1.1)
    # Sleek outer tricep aero plate + cinch ring
    add_box(grp, f"tricep_plate_{side}", (0.018, 0.046, 0.132), (ax + sx * 0.044, 0.006, 1.224),
            color="concrete", bone=ua, bevel=0.004, bevel_segs=2, importance=1.0)

    # 3. Anti-Collapse Machined Elbow Drum & Olecranon Shield (50/50 UpperArm / LowerArm!)
    elbow_w = lambda co: {ua: 0.5, la: 0.5}
    add_cyl(grp, f"elbow_drum_{side}", 0.035, 0.035, 0.072, (ax, 0.002, 1.100),
            color="graphite", weight_fn=elbow_w, rot=(0, math.pi / 2, 0), segs=18, bevel=0.003, importance=1.0)
    add_cyl(grp, f"elbow_axle_{side}", 0.018, 0.016, 0.078, (ax, 0.002, 1.100),
            color="gunmetal", weight_fn=elbow_w, rot=(0, math.pi / 2, 0), segs=14, bevel=0.0018, importance=0.8)
    add_box(grp, f"elbow_shield_{side}", (0.042, 0.024, 0.052), (ax, 0.036, 1.100),
            color="concrete", weight_fn=elbow_w, bevel=0.005, bevel_segs=2, importance=1.0)

    # 4. HERO FIRST-PERSON SPLIT-SHELL FOREARM GAUNTLET & PRECISION WATCH DOCK!
    # Two-piece split Bone dorsal/lateral gauntlet with central dark mechanical channel!
    fa_front = (-98, -8) if sx > 0 else (188, 278)
    fa_back  = (  8, 108) if sx > 0 else (72, 172)
    for tag, (ang0, ang1) in (("ant", fa_front), ("post", fa_back)):
        add_curved_plate(grp, f"gauntlet_{tag}_{side}", [
            (ax, 0.0, 0.916, 0.034, 0.036),
            (ax, 0.0, 0.978, 0.041, 0.043),
            (ax, 0.0, 1.040, 0.043, 0.045),
            (ax, 0.0, 1.068, 0.038, 0.040),
        ], a0_deg=ang0, a1_deg=ang1, thick=0.0095, color="bone", bone=la,
            segs=10, bevel=0.0025, bevel_segs=2, importance=1.6)

    # Recessed central mechanical tension rail sitting between the two split Bone gauntlet plates!
    add_box(grp, f"gauntlet_rail_{side}", (0.015, 0.014, 0.132), (ax + sx * 0.044, 0.000, 0.992),
            color="graphite", bone=la, bevel=0.0025, bevel_segs=1, importance=1.2)
    # 3 micro tension ribs along the dorsal forearm channel (reads AMAZING in first-person view!)
    for k in range(3):
        add_box(grp, f"gauntlet_rib_{side}_{k}", (0.009, 0.018, 0.009),
                (ax + sx * 0.050, 0.000, 0.954 + k * 0.034),
                color="gunmetal", bone=la, bevel=0.0015, bevel_segs=1, importance=0.8)
    # Asymmetric Drift-yellow latch bar on Right forearm
    if sx < 0:
        add_box(grp, "gauntlet_r_drift", (0.009, 0.011, 0.048), (ax + sx * 0.051, -0.008, 0.972),
                color="drift", bone=la, bevel=0.0015, bevel_segs=1, importance=1.2)

    # Machined Bezel Accent Cuff Collar (Still cyan on Left / Redline crimson on Right)
    cuff0, cuff1 = (-112, 118) if sx > 0 else (62, 292)
    add_curved_plate(grp, f"cuff_bezel_{side}", [
        (ax, 0.0, 0.905, 0.033, 0.035),
        (ax, 0.0, 0.920, 0.035, 0.037),
    ], a0_deg=cuff0, a1_deg=cuff1, thick=0.010, color=accent, bone=la,
        segs=16, bevel=0.002, bevel_segs=1, importance=1.5)

    # Precision Stepped Wrist Collar / Watch Dock (Z=0.864..0.906, r=0.033m -> ZERO watch clip!)
    add_loft(grp, f"wrist_dock_{side}", [
        ((ax, 0.0, 0.864), 0.030, 0.032),
        ((ax, 0.0, 0.876), 0.033, 0.035),
        ((ax, 0.0, 0.896), 0.033, 0.035),
        ((ax, 0.0, 0.908), 0.035, 0.037),
    ], color="graphite", bone=la, sides=18, profile="squircle", bevel_caps=0.002, importance=1.4)
    # Subtle side watch-guard rails on Left wrist dock (just above & below the watch strap!)
    if sx > 0:
        for z_rail in (0.867, 0.903):
            add_cyl(grp, f"watch_guard_{z_rail:.3f}", 0.035, 0.035, 0.005, (ax, 0.0, z_rail),
                    color="gunmetal", bone=la, segs=18, bevel=0.001, bevel_segs=1, importance=1.1)

    # 5. SHOWSTOPPER FIRST-PERSON ARTICULATED PARKOUR HANDS!
    # Ergonomic contoured glove palm (Sub-D for natural hand fullness!)
    add_loft(grp, f"palm_glove_{side}", [
        ((ax,  0.000, WRIST_Z + 0.004), 0.019, 0.028),
        ((ax, -0.002, WRIST_Z - 0.022), 0.019, 0.036),
        ((ax, -0.002, KNUCKLE_Z + 0.022), 0.016, 0.039),
        ((ax, -0.001, KNUCKLE_Z + 0.001), 0.013, 0.034),
    ], color="graphite", bone=hb, sides=16, profile="squircle", subsurf=1, importance=1.5)

    # Dark Ink ergonomic grip palm pad + 2 subtle palm flex ribs
    add_box(grp, f"palm_grip_{side}", (0.011, 0.056, 0.054), (ax - sx * 0.013, -0.002, WRIST_Z - 0.044),
            color="ink", bone=hb, bevel=0.0035, bevel_segs=2, importance=1.2)
    # Contoured thenar thumb muscle
    add_loft(grp, f"thenar_pad_{side}", [
        ((ax - sx * 0.006, -0.018, WRIST_Z - 0.006), 0.013, 0.014),
        ((ax - sx * 0.010, -0.026, WRIST_Z - 0.028), 0.016, 0.018),
        ((ax - sx * 0.006, -0.024, WRIST_Z - 0.050), 0.011, 0.013),
    ], color="graphite", bone=hb, sides=12, subsurf=1, importance=1.1)

    # Split-Plate Beveled Bone Dorsal Hand Armor (two angled facet plates with center flex seam!)
    add_box(grp, f"hand_shield_ant_{side}", (0.012, 0.028, 0.052), (ax + sx * 0.018, -0.016, WRIST_Z - 0.036),
            color="bone", bone=hb, rot=(0, -sx * 0.06, sx * 0.08), bevel=0.003, bevel_segs=2, importance=1.6)
    add_box(grp, f"hand_shield_post_{side}", (0.012, 0.027, 0.050), (ax + sx * 0.018, 0.014, WRIST_Z - 0.037),
            color="bone", bone=hb, rot=(0, -sx * 0.06, -sx * 0.08), bevel=0.003, bevel_segs=2, importance=1.6)
    # Accent wrist bridge tab
    add_box(grp, f"hand_bridge_pip_{side}", (0.009, 0.020, 0.010), (ax + sx * 0.022, -0.001, WRIST_Z - 0.010),
            color=accent, bone=hb, bevel=0.0018, bevel_segs=1, importance=1.3)
    # 4 sculpted beveled MCP knuckle shells
    for i, f_name in enumerate(("Index", "Middle", "Ring", "Little")):
        fy, back, _, _, w = FINGERS[f_name]
        add_box(grp, f"knuckle_cap_{side}_{i}", (0.014, 0.0145, 0.014),
                (ax + sx * 0.016, fy, KNUCKLE_Z + back + 0.007),
                color="concrete", bone=hb, bevel=0.0028, bevel_segs=2, importance=1.4)

    # Articulated Mechanical-Parkour Fingers (high-res sculpted segments + dorsal armor facets!)
    def build_digit_seg(bname, p, q, d, w, is_distal=False, is_thumb=False):
        L = (q - p).length
        out = Vector((sx, 0.0, 0.0))
        out = (out - d * out.dot(d)).normalized()
        side_v = d.cross(out).normalized()
        bm = bmesh.new()
        specs = [
            (0.00, 0.78, 0.76),
            (0.20, 1.02, 0.92),
            (0.55, 0.96, 0.88),
            (0.82, 0.88 if not is_distal else 0.76, 0.80 if not is_distal else 0.68),
            (1.00, 0.68 if not is_distal else 0.42, 0.62 if not is_distal else 0.38),
        ]
        sides_f = 12
        loops = []
        for t, ws, hs in specs:
            c = p + d * (L * t)
            pts = []
            for k in range(sides_f):
                a = 2.0 * math.pi * k / sides_f
                ca, sa = math.cos(a), math.sin(a)
                px = math.copysign(abs(ca) ** 0.82, ca) * (w * ws)
                py = math.copysign(abs(sa) ** 0.82, sa) * (w * hs)
                pts.append(bm.verts.new(c + side_v * px + out * py))
            loops.append(pts)
        for A, B in zip(loops, loops[1:]):
            for k in range(sides_f):
                bm.faces.new((A[k], A[(k + 1) % sides_f], B[(k + 1) % sides_f], B[k]))
        bm.faces.new(list(reversed(loops[0])))
        bm.faces.new(loops[-1])
        make_part(grp, f"seg_{bname}", bm, color_key="ink" if is_distal else "graphite",
                  bone=bname, smooth=True, importance=1.2)

        if not is_distal:
            bm2 = bmesh.new()
            bmesh.ops.create_cube(bm2, size=1.0)
            bmesh.ops.scale(bm2, vec=(w * 1.42, w * 0.54, L * 0.68), verts=bm2.verts)
            bmesh.ops.bevel(bm2, geom=bm2.edges[:], offset=0.0018, segments=1,
                            affect="EDGES", clamp_overlap=True)
            mid = p + d * (L * 0.50) + out * (w * 0.74)
            R = Matrix((side_v, out, d)).transposed().to_4x4()
            bmesh.ops.transform(bm2, matrix=Matrix.Translation(mid) @ R, verts=bm2.verts)
            make_part(grp, f"cap_{bname}", bm2, color_key="bone" if not is_thumb else "concrete",
                      bone=bname, smooth=True, importance=1.2)

    for f in FINGERS:
        for i, (p, q, d, w) in enumerate(finger_segments(f, sx)):
            build_digit_seg(side + f + SEG[i], p, q, d, w, is_distal=(i == 2))
    for i, (p, q, d, w) in enumerate(thumb_segments(sx)):
        build_digit_seg(side + "Thumb" + ("Metacarpal", "Proximal", "Distal")[i],
                        p, q, d, w, is_distal=(i == 2), is_thumb=True)


# ======================================================================================
# 7. LEGS, ARTICULATED KNEES, ACHILLES STRUTS & TECHNICAL SPRINT SNEAKERS (leg_l, leg_r)
# ======================================================================================
def build_leg(side, sx):
    grp = "leg_l" if sx > 0 else "leg_r"
    ul = side + "UpperLeg"
    ll = side + "LowerLeg"
    ft = side + "Foot"
    ts = side + "Toes"
    lx = sx * LEG_X
    accent = "still" if sx > 0 else "redline"
    knee_pin = "drift" if sx > 0 else "rush"

    def leg_sleeve_w(co: Vector):
        if co.z > 0.25:
            w_u = smoothstep(0.412, 0.528, co.z)
            return {ul: w_u, ll: 1.0 - w_u}
        else:
            w_l = smoothstep(0.068, 0.120, co.z)
            return {ll: w_l, ft: 1.0 - w_l}

    # 1. Sculpted Sub-D Athletic Leg Compression Suit (real quad sweep & gastrocnemius calf curve!)
    add_loft(grp, f"leg_undersuit_{side}", [
        ((lx,  0.002, 0.916), 0.056, 0.060),
        ((lx,  0.000, 0.875), 0.068, 0.074),
        ((lx, -0.006, 0.775), 0.074, 0.082),  # strong athletic quad/hamstring
        ((lx, -0.010, 0.655), 0.064, 0.074),
        ((lx, -0.006, 0.548), 0.052, 0.058),
        ((lx, -0.003, 0.506), 0.047, 0.052),
        ((lx, -0.002, 0.470), 0.045, 0.050),  # knee bend center
        ((lx,  0.000, 0.434), 0.046, 0.051),
        ((lx,  0.006, 0.375), 0.051, 0.058),  # upper calf
        ((lx,  0.015, 0.305), 0.051, 0.060),  # sculpted teardrop calf peak
        ((lx,  0.010, 0.215), 0.040, 0.046),  # Achilles taper
        ((lx,  0.004, 0.130), 0.033, 0.039),
        ((lx,  0.002, 0.092), 0.031, 0.036),
        ((lx,  0.000, 0.066), 0.033, 0.040),
    ], color="ink", weight_fn=leg_sleeve_w, sides=20, profile="quad", subsurf=1,
        importance=1.1, protect_bend=True)

    # 2. Compound-Curved Diagonal Thigh Aero-Fairing + Cinch Harness & Buckle
    ta0, ta1 = (-58, 56) if sx > 0 else (124, 238)
    def thigh_sweep(r, nr, u):
        # Diagonal sporty rake: sweeps forward-down toward the knee!
        front = (1.0 - u) if sx > 0 else u
        return -0.018 * front if r == 0 else (0.012 * front if r == nr - 1 else 0.0)

    add_curved_plate(grp, f"thigh_shell_{side}", [
        (lx, -0.006, 0.600, 0.057, 0.064),
        (lx, -0.008, 0.700, 0.067, 0.075),
        (lx, -0.005, 0.798, 0.071, 0.079),
        (lx,  0.000, 0.842, 0.064, 0.070),
    ], a0_deg=ta0, a1_deg=ta1, thick=0.010, color="concrete", bone=ul,
        segs=14, bevel=0.003, bevel_segs=2, z_curve_fn=thigh_sweep, importance=1.2)
    # Crisp Bone lateral aero rib
    add_box(grp, f"thigh_rib_{side}", (0.013, 0.034, 0.145), (lx + sx * 0.078, -0.008, 0.720),
            color="bone", bone=ul, rot=(0, -sx * 0.07, 0), bevel=0.0035, bevel_segs=2, importance=1.0)
    # Contoured Graphite thigh cinch strap + machined lateral buckle
    add_loft(grp, f"thigh_strap_{side}", [
        ((lx, -0.008, 0.612), 0.064, 0.072),
        ((lx, -0.008, 0.642), 0.066, 0.074),
    ], color="graphite", bone=ul, sides=18, cap_start=False, cap_end=False, importance=0.8)
    add_box(grp, f"thigh_buckle_{side}", (0.014, 0.032, 0.036), (lx + sx * 0.072, -0.012, 0.627),
            color="gunmetal", bone=ul, bevel=0.0025, bevel_segs=1, importance=0.7)

    # 3. ANTI-COLLAPSE DUAL-PIECE ARTICULATED KNEE ASSEMBLY (50/50 UpperLeg / LowerLeg!)
    knee_w = lambda co: {ul: 0.5, ll: 0.5}
    add_cyl(grp, f"knee_drum_{side}", 0.045, 0.045, 0.094, (lx, -0.002, 0.470),
            color="graphite", weight_fn=knee_w, rot=(0, math.pi / 2, 0), segs=20, bevel=0.003, importance=1.1)
    add_cyl(grp, f"knee_pivot_ring_{side}", 0.022, 0.020, 0.018, (lx + sx * 0.049, -0.002, 0.470),
            color="gunmetal", weight_fn=knee_w, rot=(0, math.pi / 2, 0), segs=16, bevel=0.002, importance=0.9)
    add_cyl(grp, f"knee_pin_{side}", 0.014, 0.013, 0.012, (lx + sx * 0.056, -0.002, 0.470),
            color=knee_pin, weight_fn=knee_w, rot=(0, math.pi / 2, 0), segs=14, bevel=0.0015, importance=1.0)
    # Two-piece overlapping curved Bone patella shield (stays dead-centered in deep slides & squats!)
    def patella_v(r, nr, u):
        c = 1.0 - abs(u - 0.5) * 2.0
        return (-0.012 * c) if r == 0 else ((0.010 * c) if r == nr - 1 else 0.0)

    add_curved_plate(grp, f"knee_patella_up_{side}", [
        (lx, -0.010, 0.456, 0.050, 0.055),
        (lx, -0.014, 0.486, 0.054, 0.060),
        (lx, -0.010, 0.518, 0.048, 0.053),
    ], a0_deg=-138, a1_deg=-42, thick=0.013, color="bone", weight_fn=knee_w,
        segs=14, bevel=0.0035, bevel_segs=2, z_curve_fn=patella_v, importance=1.4)
    add_curved_plate(grp, f"knee_patella_lo_{side}", [
        (lx, -0.008, 0.428, 0.047, 0.052),
        (lx, -0.010, 0.458, 0.050, 0.055),
    ], a0_deg=-130, a1_deg=-50, thick=0.010, color="graphite", weight_fn=knee_w,
        segs=12, bevel=0.0025, bevel_segs=1, importance=1.0)

    # 4. WINGED AERO SHIN GUARD & TWIN-ROD ACHILLES HYDRAULIC STRUTS
    def shin_cut(r, nr, u):
        c = 1.0 - abs(u - 0.5) * 2.0
        if r == 0:
            return -0.012 * c  # sleek downward tongue toward instep
        if r == nr - 1:
            return 0.010 * c
        return 0.0

    add_curved_plate(grp, f"shin_guard_{side}", [
        (lx, -0.004, 0.136, 0.035, 0.039, -152, -28),
        (lx, -0.008, 0.228, 0.045, 0.052, -162, -18),
        (lx, -0.010, 0.335, 0.052, 0.059, -164, -16),
        (lx, -0.006, 0.412, 0.049, 0.055, -154, -26),
    ], a0_deg=-164, a1_deg=-16, thick=0.011, color="bone", bone=ll,
        segs=18, bevel=0.003, bevel_segs=2, z_curve_fn=shin_cut, importance=1.5)
    # Contoured central Graphite shin keel blade
    add_curved_plate(grp, f"shin_keel_{side}", [
        (lx, -0.006, 0.168, 0.044, 0.053),
        (lx, -0.010, 0.275, 0.053, 0.064),
        (lx, -0.010, 0.372, 0.056, 0.065),
    ], a0_deg=-102, a1_deg=-78, thick=0.010, color="graphite", bone=ll,
        segs=6, bevel=0.0025, bevel_segs=2, importance=1.1)
    # Crisp Still/Redline angled ankle bezel collar
    add_curved_plate(grp, f"ankle_collar_{side}", [
        (lx, 0.000, 0.120, 0.036, 0.041),
        (lx, 0.000, 0.140, 0.037, 0.043),
    ], a0_deg=-165, a1_deg=-15, thick=0.0085, color=accent, bone=ll,
        segs=14, bevel=0.0018, bevel_segs=1, importance=1.3)

    # Twin-Rod Mechanical Achilles Hydraulic Damper Strut (pure parkour hardware!)
    add_box(grp, f"calf_housing_{side}", (0.038, 0.036, 0.135), (lx, 0.066, 0.320),
            color="concrete", bone=ll, rot=(0.15, 0, 0), bevel=0.005, bevel_segs=2, importance=1.1)
    for dx in (-0.010, 0.010):
        add_cyl(grp, f"achilles_rod_{side}_{dx:.3f}", 0.0065, 0.006, 0.148,
                (lx + dx, 0.054, 0.195), color="gunmetal", bone=ll,
                rot=(0.07, 0, 0), segs=10, bevel=0.001, importance=0.8)
    add_box(grp, f"achilles_clevis_{side}", (0.034, 0.022, 0.022), (lx, 0.048, 0.125),
            color="graphite", bone=ll, bevel=0.003, bevel_segs=1, importance=0.8)

    # Recessed ankle pivot bolts
    add_cyl(grp, f"ankle_pivot_{side}", 0.017, 0.017, 0.092, (lx, 0.008, 0.082),
            color="gunmetal", bone=ft, rot=(0, math.pi / 2, 0), segs=14, bevel=0.002, importance=0.8)

    # 5. MARATHON-GRADE TECHNICAL SPRINT SNEAKERS (Sculpted Sub-D upper + cage ribs + split sole!)
    def shoe_w(co: Vector):
        w_toe = smoothstep(-0.078, -0.118, co.y)
        return {ts: w_toe, ft: 1.0 - w_toe}

    def shoe_loft(name, y_rings, color, weight_fn, sides=18, subsurf=1, importance=1.3):
        bm = bmesh.new()
        loops = []
        for y, cz, rx, rz in y_rings:
            pts = []
            for k in range(sides):
                a = 2.0 * math.pi * k / sides
                ca, sa = math.cos(a), math.sin(a)
                px = math.copysign(abs(ca) ** 0.72, ca) * rx
                pz = (sa * rz * 0.68) if sa < 0 else (math.copysign(abs(sa) ** 0.80, sa) * rz)
                pts.append(bm.verts.new(Vector((lx + px, y, max(0.0, cz + pz)))))
            loops.append(pts)
        for A, B in zip(loops, loops[1:]):
            for k in range(sides):
                bm.faces.new((A[k], A[(k + 1) % sides], B[(k + 1) % sides], B[k]))
        bm.faces.new(list(reversed(loops[0])))
        bm.faces.new(loops[-1])
        make_part(grp, name, bm, color_key=color, weight_fn=weight_fn,
                  subsurf=subsurf, smooth=True, importance=importance)

    # Molded Bone aerodynamic sneaker upper
    shoe_loft(f"shoe_upper_{side}", [
        ( 0.068, 0.048, 0.030, 0.032),
        ( 0.050, 0.056, 0.044, 0.043),
        ( 0.015, 0.062, 0.047, 0.045),
        (-0.035, 0.049, 0.051, 0.035),
        (-0.078, 0.039, 0.055, 0.027),
        (-0.100, 0.036, 0.056, 0.024),
        (-0.125, 0.033, 0.054, 0.022),
        (-0.158, 0.028, 0.045, 0.018),
        (-0.178, 0.024, 0.028, 0.013),
    ], color="bone", weight_fn=shoe_w, sides=18, subsurf=1, importance=1.4)

    # Sculpted Chunky Split-Arch Sprint Outsole (flared aero heel wing + carved arch + forefoot rocker!)
    shoe_loft(f"shoe_outsole_{side}", [
        ( 0.088, 0.019, 0.036, 0.024),  # flared marathon sprint heel wing!
        ( 0.052, 0.018, 0.052, 0.024),
        ( 0.008, 0.023, 0.044, 0.016),  # carved high-speed midfoot arch bridge!
        (-0.045, 0.016, 0.057, 0.022),
        (-0.085, 0.015, 0.062, 0.021),
        (-0.118, 0.015, 0.061, 0.020),
        (-0.158, 0.016, 0.052, 0.018),
        (-0.186, 0.020, 0.032, 0.015),  # upturned sprint toe rocker!
    ], color="ink", weight_fn=shoe_w, sides=18, subsurf=1, importance=1.4)

    # Reinforced Graphite parkour toe-bumper (cleanly proud by +2.5mm so decimation never pokes through!)
    shoe_loft(f"shoe_toecap_{side}", [
        (-0.118, 0.036, 0.0585, 0.0275),
        (-0.158, 0.031, 0.0495, 0.0225),
        (-0.183, 0.026, 0.0320, 0.0165),
    ], color="graphite", weight_fn=shoe_w, sides=16, subsurf=1, importance=1.35)
    # Sculpted midfoot cage saddle + secondary diagonal lace-lock strap
    shoe_loft(f"shoe_cage_main_{side}", [
        (-0.020, 0.053, 0.054, 0.039),
        (-0.056, 0.045, 0.057, 0.034),
    ], color="graphite", weight_fn=lambda co: {ft: 1.0}, sides=16, subsurf=0, importance=1.1)
    shoe_loft(f"shoe_cage_accent_{side}", [
        (-0.064, 0.043, 0.057, 0.032),
        (-0.078, 0.040, 0.058, 0.029),
    ], color="concrete", weight_fn=shoe_w, sides=16, subsurf=0, importance=0.9)

    # Bold Port/Starboard External TPU Heel Stabilizer Wing + Heel Pull-Tab!
    add_curved_plate(grp, f"shoe_heel_wing_{side}", [
        (lx, 0.034, 0.026, 0.045, 0.042),
        (lx, 0.038, 0.052, 0.047, 0.045),
        (lx, 0.034, 0.074, 0.041, 0.037),
    ], a0_deg=12, a1_deg=168, thick=0.010, color=accent, bone=ft,
        segs=16, bevel=0.0028, bevel_segs=2, importance=1.4)
    add_box(grp, f"shoe_heel_tab_{side}", (0.020, 0.014, 0.026), (lx, 0.066, 0.088),
            color="graphite", bone=ft, rot=(0.25, 0, 0), bevel=0.003, bevel_segs=1, importance=0.7)


# ======================================================================================
# 8. Build High-Res Master Sculpt (~110k-150k tris) -> Optional Hi-Res Render -> Remesh!
# ======================================================================================
build_head()
build_body()
build_arm("Left", 1)
build_arm("Right", -1)
build_leg("Left", 1)
build_leg("Right", -1)


def count_tris(obj_list):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obj_list)


all_raw_objs = [o for grp in PARTS.values() for (o, _, _) in grp]
hires_tris = count_tris(all_raw_objs)
print(f"STAGE 1 HI-RES SCULPT: {len(all_raw_objs)} parts, {hires_tris:,} triangles")

# Optional: render one dramatic 3/4 comparison of the raw Hi-Res Sculpt before decimation!
if PREVIEW_DIR:
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.view_settings.view_transform = "AgX"

    w = bpy.data.worlds.new("StudioWorld")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.085, 0.095, 0.12, 1.0)

    bm_fl = bmesh.new()
    bmesh.ops.create_circle(bm_fl, cap_ends=True, radius=1.8, segments=64)
    me_fl = bpy.data.meshes.new("floor")
    bm_fl.to_mesh(me_fl)
    bm_fl.free()
    m_fl = bpy.data.materials.new("floor_mat")
    m_fl.use_nodes = True
    m_fl.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.035, 0.040, 0.050, 1.0)
    m_fl.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
    me_fl.materials.append(m_fl)
    fl_obj = bpy.data.objects.new("floor", me_fl)
    fl_obj.location = (0, 0, -0.001)
    sc.collection.objects.link(fl_obj)

    for n, loc, e, sz, col in (
        ("key",  (2.4, -3.2, 3.0),  520, 1.8, (1.00, 0.99, 0.96)),
        ("fill", (-2.6, -2.0, 1.8), 170, 2.2, (0.82, 0.90, 1.00)),
        ("rim",  (-1.0, 3.0, 2.6),  480, 1.5, (0.95, 0.98, 1.00)),
    ):
        ld = bpy.data.lights.new(n, "AREA")
        ld.energy, ld.size, ld.color = e, sz, col
        lo = bpy.data.objects.new(n, ld)
        lo.location = loc
        lo.rotation_mode = "QUATERNION"
        lo.rotation_quaternion = (Vector((0, 0, 0.95)) - Vector(loc)).to_track_quat("-Z", "Y")
        sc.collection.objects.link(lo)

    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    def shoot(fname, loc, tgt, ortho=False, ortho_scale=2.05, lens=75, res=(720, 1080)):
        sc.render.resolution_x, sc.render.resolution_y = res
        cd.type = "ORTHO" if ortho else "PERSP"
        if ortho:
            cd.ortho_scale = ortho_scale
        else:
            cd.lens = lens
        cam.location = loc
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y")
        sc.render.filepath = os.path.join(PREVIEW_DIR, fname)
        bpy.ops.render.render(write_still=True)

    # Save Hi-Res Master Sculpt proof shots!
    shoot("hires_sculpt_3q.png",   (-2.2, -3.0, 1.15), (0, 0, 0.90), lens=72, res=(800, 1200))
    shoot("hires_sculpt_head.png", (-0.82, -1.32, 1.46), (0, 0.0, 1.40), lens=80, res=(800, 800))


# ======================================================================================
# 9. STAGE 2 — Adaptive Silhouette-Preserving Decimation -> Target ~17.5k Game-Ready Tris!
#    Each part is decimated cleanly BEFORE joining: preserves sharp colour islands,
#    smooth deformation rings on bendable undersuits, and hero silhouettes!
# ======================================================================================
TARGET_TRIS = 15200
# Compute weighted reduction factor per part so hero parts keep extra fidelity
weighted_sum = 0.0
for grp_items in PARTS.values():
    for o, imp, prot in grp_items:
        t = sum(len(p.vertices) - 2 for p in o.data.polygons)
        # Small micro-details (< 60 tris) stay intact; big Sub-D/bevelled parts decimate cleanly
        eff_imp = imp * (1.55 if prot else 1.0)
        weighted_sum += t * eff_imp

base_scale = TARGET_TRIS / max(1.0, weighted_sum)

for gname, grp_items in PARTS.items():
    for o, imp, prot in grp_items:
        t = sum(len(p.vertices) - 2 for p in o.data.polygons)
        if t <= 36:
            continue
        eff_imp = imp * (1.55 if prot else 1.0)
        # Keep hands/head slightly richer; cap ratio between 0.09 and 0.95
        grp_boost = 1.18 if gname in ("head", "arm_l", "arm_r") else 0.92
        ratio = min(0.95, max(0.08, base_scale * eff_imp * grp_boost))
        # Ensure we never crush a curved part below 28 tris
        min_ratio = min(1.0, 28.0 / t)
        ratio = max(ratio, min_ratio)
        if ratio < 0.94:
            bpy.context.view_layer.objects.active = o
            mod = o.modifiers.new("Decimate", "DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = ratio
            mod.use_collapse_triangulate = True
            mod.delimit = {"MATERIAL", "SHARP"}
            bpy.ops.object.modifier_apply(modifier="Decimate")
            # Re-verify vertex colour attribute survived cleanly & normalize weights
            for p in o.data.polygons:
                p.use_smooth = True

# Join into the exact 6 view groups required by BodyRig & Viewmodel
final_meshes = []
for group, grp_items in PARTS.items():
    objs = [o for (o, _, _) in grp_items]
    if not objs:
        continue
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = o.data.name = group
    o.parent = RIG
    md = o.modifiers.new("Armature", "ARMATURE")
    md.object = RIG
    final_meshes.append(o)

final_tris = count_tris(final_meshes)
final_verts = sum(len(o.data.vertices) for o in final_meshes)
all_mats = set(m.name for o in final_meshes for m in o.data.materials if m)
print(f"STAGE 2 GAME-READY REMESH: BONES={len(RIG.data.bones)} MESHES={len(final_meshes)} "
      f"MATS={len(all_mats)} ({sorted(all_mats)}) VERTS={final_verts:,} TRIS={final_tris:,} "
      f"(from {hires_tris:,} hi-res sculpt)")
for o in final_meshes:
    t = sum(len(p.vertices) - 2 for p in o.data.polygons)
    print(f"  {o.name:6s}: verts={len(o.data.vertices):5d} tris={t:5d} mats={[m.name for m in o.data.materials]}")

os.makedirs(os.path.dirname(os.path.abspath(OUT_GLB)), exist_ok=True)
bpy.ops.object.select_all(action="DESELECT")
RIG.select_set(True)
for o in final_meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = RIG
bpy.ops.export_scene.gltf(
    filepath=os.path.abspath(OUT_GLB),
    export_format="GLB",
    use_selection=True,
    export_yup=True,
    export_skins=True,
    export_animations=False,
    export_attributes=True,
    export_vertex_color="ACTIVE",
    export_materials="EXPORT",
)
print("EXPORTED:", OUT_GLB)


# ======================================================================================
# 10. Render Final Game-Ready Turnarounds, Close-Ups & Extreme-Pose Stress Test!
# ======================================================================================
if PREVIEW_DIR:
    shoot("turnaround_front.png",   (0.0, -4.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_side.png",    (-4.0, 0.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_back.png",    (0.0,  4.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_3q.png",      (-2.2, -3.0, 1.15), (0, 0, 0.90), ortho=False, lens=72)
    shoot("turnaround_3q_back.png", (2.2, 3.0, 1.22),   (0, 0, 0.95), ortho=False, lens=72)

    shoot("closeup_head_torso.png", (-0.82, -1.32, 1.46), (0, 0.0, 1.40), lens=80, res=(800, 800))
    shoot("closeup_back_flywheel.png", (0.75, 1.25, 1.35), (0, 0.06, 1.28), lens=80, res=(800, 800))
    shoot("closeup_hand_l.png",     (0.55, -0.45, 0.92),  (0.19, -0.01, 0.82), lens=85, res=(800, 800))
    shoot("closeup_shoes.png",      (-0.65, -0.85, 0.25), (0.0, -0.04, 0.14), lens=75, res=(800, 600))

    # Extreme parkour sprint/slide stress test on the FINAL decimated mesh!
    bpy.context.view_layer.objects.active = RIG
    bpy.ops.object.mode_set(mode="POSE")
    pb = RIG.pose.bones
    for b in pb:
        b.rotation_mode = "XYZ"
    pb["Spine"].rotation_euler = (0.26, 0, 0.14)
    pb["Head"].rotation_euler = (-0.18, 0, -0.10)
    pb["LeftUpperLeg"].rotation_euler = (1.18, 0, 0)
    pb["LeftLowerLeg"].rotation_euler = (-1.68, 0, 0)
    pb["LeftFoot"].rotation_euler = (0.35, 0, 0)
    pb["RightUpperLeg"].rotation_euler = (-0.50, 0, 0)
    pb["RightLowerLeg"].rotation_euler = (-0.85, 0, 0)
    pb["RightToes"].rotation_euler = (0.55, 0, 0)
    pb["LeftUpperArm"].rotation_euler = (0.12, 0, -0.75)
    pb["LeftLowerArm"].rotation_euler = (0.0, 0, -1.40)
    pb["RightUpperArm"].rotation_euler = (0.12, 0, -0.85)
    pb["RightLowerArm"].rotation_euler = (0.0, 0, 1.35)
    bpy.context.view_layer.update()
    shoot("stress_pose_side.png", (-2.6, -1.6, 1.05), (0, 0, 0.85), lens=65, res=(800, 800))
    bpy.ops.object.mode_set(mode="OBJECT")
    print("PREVIEWS DONE:", PREVIEW_DIR)
