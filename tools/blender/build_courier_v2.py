"""Build Bezel's redesigned player character ("Dial Runner" — escaped Pacer courier).

Inspired by Marathon's hard-over-soft graphic industrial design language (structure, not costume):
  - Athletic dark compression undersuit with exposed mechanical joint drums
  - Chamfered Bone/Concrete hard-surface aero shells over crisp shadow gaps
  - Bezel's 270-degree dial motif (dorsal kinetic flywheel, chest clasp, cranial bezel crest)
  - Bezel's four speed-band colours (Still, Drift, Rush, Redline) as disciplined micro-accents
  - Zero text, numbers, or decals anywhere
  - Exact 48-bone skeleton matching assets/characters/mannequin.glb (100% retarget-free)
  - 6 mesh groups (head, body, arm_l, arm_r, leg_l, leg_r) sharing one skin
  - 2 materials total (vertex-coloured matte shell + dark glossy visor)
  - Game-ready budget: ~14-18k triangles for Compatibility web build

Usage:
  /opt/homebrew/bin/blender -b -P tools/blender/build_courier_v2.py -- \\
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
    "ink":       hex_to_linear("#121318"),  # dark undersuit & outsole
    "ink_deep":  hex_to_linear("#07080c"),  # recessed cavities, sternum bay
    "graphite":  hex_to_linear("#2d3139"),  # mechanical joints, straps, trim
    "concrete":  hex_to_linear("#82868d"),  # secondary shells, struts, thigh pods
    "bone":      hex_to_linear("#e6e4de"),  # primary hard-surface aero carapace
    "still":     hex_to_linear("#7ee8dc"),  # Band 1 (port accent)
    "drift":     hex_to_linear("#ffd21f"),  # Band 2
    "rush":      hex_to_linear("#8f55ff"),  # Band 3
    "redline":   hex_to_linear("#e01a2b"),  # Band 4 (starboard accent)
}


def make_materials():
    # Material 0: Vertex-coloured matte/satin hard-surface & undersuit
    m_shell = bpy.data.materials.new("courier_shell")
    m_shell.use_nodes = True
    nt = m_shell.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.56
    bsdf.inputs["Metallic"].default_value = 0.06

    # Material 1: Glossy obsidian visor & sternum lens
    m_visor = bpy.data.materials.new("courier_visor")
    m_visor.use_nodes = True
    bsdf_v = m_visor.node_tree.nodes["Principled BSDF"]
    bsdf_v.inputs["Base Color"].default_value = (*hex_to_linear("#07080d"), 1.0)
    bsdf_v.inputs["Roughness"].default_value = 0.10
    bsdf_v.inputs["Metallic"].default_value = 0.30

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
# 3. Geometry & Weighting Toolkit (Crisp 1-seg Industrial Chamfers, ~16k Tri Target)
# ======================================================================================
PARTS = {g: [] for g in ("head", "body", "arm_l", "arm_r", "leg_l", "leg_r")}


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def make_part(group, name, bm, color_key="bone", weight_fn=None, bone=None,
              mat=None, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    for p in me.polygons:
        p.use_smooth = smooth

    use_mat = mat if mat is not None else MAT_SHELL
    me.materials.append(use_mat)

    # Corner-domain linear vertex colour ("Col") -> crisp per-island colour blocking!
    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    rgba = (1.0, 1.0, 1.0, 1.0) if use_mat is MAT_VISOR else (*COLORS[color_key], 1.0)
    col_attr.data.foreach_set("color", rgba * len(col_attr.data))

    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)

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

    PARTS[group].append(obj)
    return obj


def _xform_bm(bm, loc=(0, 0, 0), rot=(0, 0, 0)):
    M = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)


def add_box(group, name, size, loc, color="bone", bone=None, weight_fn=None,
            rot=(0, 0, 0), bevel=0.004, mat=None, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=1,
                        affect="EDGES", clamp_overlap=True)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat, smooth=smooth)


def add_cyl(group, name, r1, r2, h, loc, color="graphite", bone=None, weight_fn=None,
            rot=(0, 0, 0), segs=12, bevel=0.002, mat=None, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=r1, radius2=r2, depth=h)
    if bevel > 0.0:
        cap_edges = [e for e in bm.edges if len(e.link_faces) == 2 and
                     abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.5]
        bmesh.ops.bevel(bm, geom=cap_edges, offset=bevel, segments=1,
                        affect="EDGES", clamp_overlap=True)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat, smooth=smooth)


def add_sphere(group, name, r, loc, color="graphite", bone=None, weight_fn=None,
               scale=(1, 1, 1), rot=(0, 0, 0), segs=12, rings=8, mat=None, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat, smooth=smooth)


def add_loft(group, name, rings, color="bone", bone=None, weight_fn=None,
             sides=12, profile="ellipse", cap_start=True, cap_end=True,
             bevel_caps=0.0, mat=None, smooth=True):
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
            if profile == "squircle":
                px = math.copysign(abs(ca) ** 0.72, ca) * rx
                py = math.copysign(abs(sa) ** 0.72, sa) * ry
            elif profile == "shield":
                px = math.copysign(abs(ca) ** 0.80, ca) * rx
                py = sa * ry * (0.92 if sa < 0 else 1.06)
            elif profile == "aero":
                # Smooth velodrome teardrop: sleek brow (-Y), tapered aero tail (+Y)
                px = ca * rx * (0.78 if sa > 0 else 1.0)
                py = sa * ry * (1.30 if sa > 0 else 0.88)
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
        bmesh.ops.bevel(bm, geom=list(set(end_edges)), offset=bevel_caps, segments=1,
                        affect="EDGES", clamp_overlap=True)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat, smooth=smooth)


def add_arc_ring(group, name, r_in, r_out, thick, a0_deg, a1_deg, loc,
                 color="bone", bone=None, weight_fn=None, rot=(0, 0, 0),
                 segs=18, bevel=0.002, mat=None, smooth=True):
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
            bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=1,
                            affect="EDGES", clamp_overlap=True)
    _xform_bm(bm, loc, rot)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat, smooth=smooth)


def add_curved_plate(group, name, z_rings, a0_deg, a1_deg, thick, color="bone",
                     bone=None, weight_fn=None, segs=8, bevel=0.002, mat=None, smooth=True):
    bm = bmesh.new()
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    outer_grid, inner_grid = [], []
    for cx, cy, z, rx, ry in z_rings:
        o_row, i_row = [], []
        for s in range(segs + 1):
            a = a0 + (a1 - a0) * (s / segs)
            ca, sa = math.cos(a), math.sin(a)
            o_row.append(bm.verts.new((cx + ca * (rx + thick), cy + sa * (ry + thick), z)))
            i_row.append(bm.verts.new((cx + ca * rx, cy + sa * ry, z)))
        outer_grid.append(o_row)
        inner_grid.append(i_row)

    nr = len(z_rings)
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
        # Only bevel outer-face perimeter edges (keeps silhouette crisp while saving ~45% hidden inner-rim tris!)
        outer_verts = set(v for row in outer_grid for v in row)
        sharp = [e for e in bm.edges if len(e.link_faces) == 2 and
                 e.verts[0] in outer_verts and e.verts[1] in outer_verts and
                 abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.65]
        if sharp:
            bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=1,
                            affect="EDGES", clamp_overlap=True)
    return make_part(group, name, bm, color, weight_fn, bone, mat=mat, smooth=smooth)


# ======================================================================================
# 4. HEAD — Seamless Velodrome Aero-Helmet + Recessed Obsidian Visor + Raised Bezel Crest
# ======================================================================================
def build_head():
    # Neck column + two flex bellows
    add_loft("head", "neck_upper", [
        ((0, 0.008, 1.430), 0.043, 0.043),
        ((0, 0.006, 1.475), 0.041, 0.042),
        ((0, 0.004, 1.515), 0.043, 0.045),
    ], color="ink", bone="Head", sides=12)
    for z in (1.464, 1.488):
        add_cyl("head", f"neck_ring_{z:.3f}", 0.045, 0.045, 0.010, (0, 0.006, z),
                color="graphite", bone="Head", segs=12, bevel=0.0015)

    # Inner dark cranium core (backs the recessed visor cleanly, zero leaks)
    add_loft("head", "head_core", [
        ((0, -0.004, 1.500), 0.050, 0.064),
        ((0, -0.008, 1.550), 0.068, 0.084),
        ((0, -0.006, 1.605), 0.075, 0.092),
        ((0,  0.002, 1.655), 0.068, 0.086),
        ((0,  0.012, 1.695), 0.046, 0.064),
    ], color="ink_deep", bone="Head", sides=14)

    # Seamless Sculpted Bone Aero-Shell Helmet (tapers smoothly into the upper dome — zero temple ledge!)
    add_curved_plate("head", "helmet_side_shell", [
        (0,  0.014, 1.514, 0.068, 0.084),
        (0,  0.020, 1.560, 0.078, 0.100),
        (0,  0.028, 1.610, 0.080, 0.114),
        (0,  0.020, 1.652, 0.072, 0.102),
    ], a0_deg=-34, a1_deg=214, thick=0.010, color="bone", bone="Head", segs=10, bevel=0.0025)

    # Seamless Upper Dome & Forward Brow Hood (cleanly overhangs top of visor at Z=1.644!)
    add_loft("head", "helmet_dome", [
        ((0,  0.016, 1.638), 0.088, 0.114, 0.14, 0.0),
        ((0,  0.018, 1.668), 0.084, 0.116, 0.09, 0.0),
        ((0,  0.022, 1.702), 0.066, 0.098, 0.04, 0.0),
        ((0,  0.024, 1.728), 0.036, 0.064, 0.00, 0.0),
    ], color="bone", bone="Head", sides=14, profile="aero", bevel_caps=0.003)

    # Recessed dark graphite exhaust vent tucked cleanly into the lower rear aero tail
    add_box("head", "tail_vent", (0.056, 0.032, 0.024), (0, 0.126, 1.570),
            color="graphite", bone="Head", rot=(-0.30, 0, 0), bevel=0.002)

    # Recessed Panoramic Obsidian Visor (Material 1: glossy black, sits neatly under brow hood!)
    add_curved_plate("head", "visor_lens", [
        (0, -0.014, 1.542, 0.070, 0.078),
        (0, -0.020, 1.582, 0.079, 0.088),
        (0, -0.018, 1.622, 0.080, 0.088),
        (0, -0.012, 1.644, 0.076, 0.084),
    ], a0_deg=-152, a1_deg=-28, thick=0.008, color="ink_deep", bone="Head",
        segs=10, bevel=0.0, mat=MAT_VISOR)

    # Sculpted Graphite Jaw / Chin Guard framing lower visor cleanly
    add_curved_plate("head", "chin_guard", [
        (0, -0.008, 1.494, 0.050, 0.066),
        (0, -0.014, 1.522, 0.064, 0.078),
        (0, -0.012, 1.545, 0.072, 0.084),
    ], a0_deg=-156, a1_deg=-24, thick=0.010, color="graphite", bone="Head", segs=8, bevel=0.002)
    # Crisp Bone chin apex accent
    add_box("head", "chin_tip", (0.044, 0.018, 0.028), (0, -0.095, 1.514),
            color="bone", bone="Head", rot=(0.24, 0, 0), bevel=0.002)

    # Raised 270° Bezel Crown Crest Spine (cleanly proud of helmet dome!)
    add_arc_ring("head", "crown_crest", 0.098, 0.124, 0.018, -22, 148, (0, 0.022, 1.622),
                 color="graphite", bone="Head", rot=(0, math.pi / 2, 0), segs=12, bevel=0.0)
    # Flush Still-cyan brow center notch inlaid right at the front of the crest!
    add_box("head", "brow_notch", (0.016, 0.018, 0.014), (0, -0.086, 1.662),
            color="still", bone="Head", rot=(0.35, 0, 0), bevel=0.0)

    # Flush Circular Temple Bezel Dials (port Still cyan / starboard Redline crimson)
    for sx in (1, -1):
        add_cyl("head", f"temple_hub_{sx}", 0.025, 0.022, 0.016, (sx * 0.087, 0.012, 1.590),
                color="graphite", bone="Head", rot=(0, math.pi / 2, 0), segs=10, bevel=0.0)
        add_arc_ring("head", f"temple_ring_{sx}", 0.013, 0.020, 0.006, -45, 225,
                     (sx * 0.095, 0.012, 1.590),
                     color="still" if sx > 0 else "redline", bone="Head",
                     rot=(0, math.pi / 2, 0), segs=10, bevel=0.0)


# ======================================================================================
# 5. BODY — Undersuit + Aero-Collar + Clean Asymmetric Carapace + Dorsal 270° Flywheel
# ======================================================================================
def body_weight(co: Vector):
    w_spine = smoothstep(0.96, 1.14, co.z)
    return {"Spine": w_spine, "Hips": 1.0 - w_spine}


def build_body():
    # 1. Athletic V-Tapered Compression Undersuit
    add_loft("body", "torso_undersuit", [
        ((0,  0.006, 0.810), 0.066, 0.062),
        ((0,  0.004, 0.865), 0.116, 0.084),
        ((0,  0.002, 0.945), 0.130, 0.090),
        ((0,  0.000, 1.010), 0.112, 0.080),
        ((0,  0.002, 1.060), 0.102, 0.075),  # crisp athletic waist taper
        ((0,  0.002, 1.115), 0.110, 0.080),
        ((0,  0.000, 1.180), 0.128, 0.090),
        ((0, -0.002, 1.265), 0.150, 0.100),
        ((0,  0.000, 1.355), 0.162, 0.098),
        ((0,  0.006, 1.420), 0.114, 0.076),
        ((0,  0.008, 1.455), 0.055, 0.050),
    ], color="ink", weight_fn=body_weight, sides=14, profile="shield")

    # 3 Flexible Graphite Waist Bellows
    for idx, z in enumerate((1.018, 1.058, 1.098)):
        rx = 0.110 if idx == 1 else 0.114
        ry = 0.082 if idx == 1 else 0.084
        add_loft("body", f"waist_rib_{idx}", [
            ((0, 0.001, z - 0.012), rx * 0.97, ry * 0.97),
            ((0, 0.001, z),         rx * 1.03, ry * 1.03),
            ((0, 0.001, z + 0.012), rx * 0.97, ry * 0.97),
        ], color="graphite", weight_fn=body_weight, sides=14, profile="squircle",
            cap_start=False, cap_end=False)

    # Recessed Mechanical Shoulder & Hip Socket Housings
    for sx in (1, -1):
        add_cyl("body", f"sh_socket_{sx}", 0.056, 0.050, 0.036, (sx * 0.156, 0.0, 1.380),
                color="graphite", bone="Spine", rot=(0, math.pi / 2, 0), segs=12, bevel=0.0025)
        add_cyl("body", f"hip_socket_{sx}", 0.056, 0.052, 0.034, (sx * 0.088, 0.0, 0.880),
                color="graphite", bone="Hips", rot=(0, 0.28 * sx, 0), segs=12, bevel=0.0025)

    # 2. Cropped Molded Bone Aero-Carapace (Front & Back — crisp sculptural upper torso!)
    # Front chest shell max forward Y is around -0.012 - 0.104 - 0.012 = -0.128 at Z=1.30
    add_curved_plate("body", "chest_front_shell", [
        (0, -0.004, 1.168, 0.128, 0.092),
        (0, -0.010, 1.245, 0.152, 0.104),
        (0, -0.010, 1.335, 0.162, 0.106),
        (0, -0.004, 1.402, 0.138, 0.090),
    ], a0_deg=-160, a1_deg=-20, thick=0.012, color="bone", bone="Spine", segs=12, bevel=0.003)

    add_curved_plate("body", "chest_back_shell", [
        (0,  0.006, 1.158, 0.126, 0.092),
        (0,  0.010, 1.245, 0.148, 0.102),
        (0,  0.010, 1.340, 0.158, 0.102),
        (0,  0.006, 1.404, 0.134, 0.088),
    ], a0_deg=20, a1_deg=160, thick=0.012, color="bone", bone="Spine", segs=12, bevel=0.003)

    for sx in (1, -1):
        add_box("body", f"rib_gusset_{sx}", (0.028, 0.112, 0.142), (sx * 0.142, 0.002, 1.235),
                color="graphite", bone="Spine", rot=(0, -sx * 0.14, 0), bevel=0.005)

    # Swept Architectural Wind-Collar + Drift-Yellow Inner Rim
    add_curved_plate("body", "aero_collar", [
        (0,  0.008, 1.398, 0.086, 0.082),
        (0,  0.014, 1.440, 0.094, 0.090),
        (0,  0.018, 1.478, 0.090, 0.092),
    ], a0_deg=-12, a1_deg=192, thick=0.013, color="bone", bone="Spine", segs=10, bevel=0.0025)
    add_curved_plate("body", "collar_trim", [
        (0,  0.015, 1.470, 0.088, 0.090),
        (0,  0.017, 1.482, 0.089, 0.091),
    ], a0_deg=15, a1_deg=165, thick=0.007, color="drift", bone="Spine", segs=10, bevel=0.0012)
    add_curved_plate("body", "clavicle_bar", [
        (0, -0.004, 1.390, 0.084, 0.078),
        (0, -0.004, 1.416, 0.080, 0.074),
    ], a0_deg=-150, a1_deg=-30, thick=0.011, color="graphite", bone="Spine", segs=10, bevel=0.002)

    # CLEAN PROUD STERNUM GAUGE MODULE (sits cleanly proud of chest curvature at Y=-0.128..-0.142, ZERO clipping!)
    add_box("body", "sternum_housing", (0.124, 0.024, 0.108), (0, -0.124, 1.286),
            color="graphite", bone="Spine", rot=(0.04, 0, 0), bevel=0.005)
    add_box("body", "sternum_lens", (0.106, 0.014, 0.090), (0, -0.132, 1.286),
            color="ink_deep", bone="Spine", rot=(0.04, 0, 0), bevel=0.003, mat=MAT_VISOR)
    # 4 Stepped Speed-Band Bars cleanly seated on the obsidian sternum lens!
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        h = 0.024 + i * 0.011
        x = -0.033 + i * 0.022
        z = 1.266 + i * 0.0055
        add_box("body", f"band_bar_{i}", (0.014, 0.010, h), (x, -0.140, z),
                color=ckey, bone="Spine", rot=(0.04, 0, 0), bevel=0.0)

    # Clean Asymmetric Shoulder-Strap & 270° Bezel Clasp (upper-left chest, flush along pectoral curve!)
    add_curved_plate("body", "port_shoulder_strap", [
        (0, -0.012, 1.342, 0.164, 0.110),
        (0, -0.006, 1.400, 0.142, 0.094),
    ], a0_deg=-68, a1_deg=-42, thick=0.012, color="graphite", bone="Spine", segs=4, bevel=0.0)
    # Machined 270° Bezel Chest Clasp flush on upper-left pectoral (+0.34 Z rot aligns normal outward!)
    add_cyl("body", "chest_clasp_base", 0.026, 0.024, 0.014, (0.092, -0.106, 1.338),
            color="graphite", bone="Spine", rot=(math.pi / 2 + 0.05, 0, 0.36), segs=12, bevel=0.0)
    add_arc_ring("body", "chest_clasp_arc", 0.014, 0.022, 0.006, -45, 225,
                 (0.095, -0.114, 1.338), color="still", bone="Spine",
                 rot=(math.pi / 2 + 0.05, 0, 0.36), segs=12, bevel=0.0)

    # 3. SIGNATURE DORSAL 270° KINETIC FLYWHEEL / BEZEL DYNAMO (vertical, flush on upper back!)
    add_loft("body", "back_housing", [
        ((0, 0.108, 1.185), 0.080, 0.030),
        ((0, 0.120, 1.280), 0.096, 0.036),
        ((0, 0.112, 1.375), 0.080, 0.030),
    ], color="graphite", bone="Spine", sides=10, profile="squircle", bevel_caps=0.003)
    add_cyl("body", "flywheel_hub", 0.062, 0.055, 0.042, (0, 0.132, 1.285),
            color="ink_deep", bone="Spine", rot=(math.pi / 2, 0, 0), segs=14, bevel=0.002)
    add_cyl("body", "flywheel_cap", 0.036, 0.031, 0.016, (0, 0.151, 1.285),
            color="concrete", bone="Spine", rot=(math.pi / 2, 0, 0), segs=12, bevel=0.0)
    add_arc_ring("body", "flywheel_bezel", 0.068, 0.102, 0.026, -45, 225,
                 (0, 0.142, 1.285), color="bone", bone="Spine",
                 rot=(math.pi / 2, 0, 0), segs=16, bevel=0.002)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        a0 = 205 - i * 64
        a1 = a0 - 46
        add_arc_ring("body", f"flywheel_arc_{i}", 0.077, 0.094, 0.010, a1, a0,
                     (0, 0.155, 1.285), color=ckey, bone="Spine",
                     rot=(math.pi / 2, 0, 0), segs=5, bevel=0.0)
    for sx in (1, -1):
        add_box("body", f"spine_vent_{sx}", (0.024, 0.028, 0.084), (sx * 0.035, 0.122, 1.168),
                color="concrete", bone="Spine", rot=(-0.18, 0, 0), bevel=0.0)

    # 4. Pelvis Kinetic Belt & Hip Bumpers (rigid to Hips)
    add_loft("body", "pelvis_belt", [
        ((0, 0.002, 0.908), 0.134, 0.096),
        ((0, 0.002, 0.946), 0.142, 0.102),
        ((0, 0.002, 0.984), 0.132, 0.094),
    ], color="graphite", bone="Hips", sides=14, profile="squircle", bevel_caps=0.0025)
    add_box("body", "belt_buckle_f", (0.080, 0.028, 0.050), (0, -0.104, 0.946),
            color="bone", bone="Hips", bevel=0.005)
    add_box("body", "belt_buckle_inlay", (0.044, 0.012, 0.012), (0, -0.118, 0.946),
            color="ink_deep", bone="Hips", bevel=0.0015)
    add_box("body", "pelvis_bumper_b", (0.106, 0.032, 0.070), (0, 0.096, 0.936),
            color="bone", bone="Hips", rot=(0.14, 0, 0), bevel=0.006)
    for sx in (1, -1):
        add_box("body", f"hip_bumper_{sx}", (0.026, 0.084, 0.074), (sx * 0.140, 0.004, 0.940),
                color="concrete", bone="Hips", rot=(0, -sx * 0.12, 0), bevel=0.005)


# ======================================================================================
# 6. ARMS & HERO FIRST-PERSON HANDS (arm_l, arm_r)
#    ONLY weighted to own arm's bones (never Spine!) for Viewmodel camera-space posing.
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
            w_u = smoothstep(1.045, 1.155, co.z)
            return {ua: w_u, la: 1.0 - w_u}
        else:
            w_l = smoothstep(0.836, 0.864, co.z)
            return {la: w_l, hb: 1.0 - w_l}

    # 1. Continuous Athletic Undersuit Sleeve (dense rings around elbow & wrist!)
    add_loft(grp, f"arm_sleeve_{side}", [
        ((ax, 0.000, 1.405), 0.044, 0.044),
        ((ax, 0.000, 1.370), 0.050, 0.050),
        ((ax, 0.000, 1.290), 0.045, 0.047),
        ((ax, 0.000, 1.200), 0.040, 0.042),
        ((ax, 0.000, 1.150), 0.037, 0.038),
        ((ax, 0.000, 1.122), 0.035, 0.036),
        ((ax, 0.000, 1.100), 0.034, 0.035),
        ((ax, 0.000, 1.078), 0.035, 0.036),
        ((ax, 0.000, 1.045), 0.038, 0.040),
        ((ax, 0.000, 0.990), 0.037, 0.039),
        ((ax, 0.000, 0.935), 0.033, 0.035),
        ((ax, 0.000, 0.898), 0.031, 0.032),  # watch dock upper
        ((ax, 0.000, 0.870), 0.029, 0.031),  # watch dock lower
        ((ax, 0.000, 0.850), 0.025, 0.030),  # wrist pivot
        ((ax, 0.000, 0.835), 0.023, 0.031),
    ], color="ink", weight_fn=arm_sleeve_w, sides=12)

    # 2. Shoulder Ball + Sculpted Bone Deltoid Aero-Cap (slightly broader athletic runner shoulders!)
    add_sphere(grp, f"sh_ball_{side}", 0.052, (ax, 0.0, 1.380), color="graphite", bone=ua, segs=12, rings=8)
    a0, a1 = (-72, 72) if sx > 0 else (108, 252)
    add_curved_plate(grp, f"delt_shell_{side}", [
        (ax, 0.0, 1.308, 0.050, 0.052),
        (ax, 0.0, 1.356, 0.058, 0.058),
        (ax, 0.0, 1.404, 0.055, 0.055),
        (ax, 0.0, 1.434, 0.036, 0.040),
    ], a0_deg=a0, a1_deg=a1, thick=0.011, color="bone", bone=ua, segs=8, bevel=0.0025)
    add_box(grp, f"delt_light_{side}", (0.011, 0.044, 0.013), (ax + sx * 0.066, -0.004, 1.376),
            color=accent, bone=ua, rot=(0, -sx * 0.25, 0), bevel=0.0018)
    add_box(grp, f"bicep_strip_{side}", (0.016, 0.044, 0.132), (ax + sx * 0.042, 0.006, 1.225),
            color="concrete", bone=ua, bevel=0.0035)

    # 3. Anti-Collapse Elbow Drum (50/50 UpperArm / LowerArm!)
    elbow_w = lambda co: {ua: 0.5, la: 0.5}
    add_cyl(grp, f"elbow_drum_{side}", 0.033, 0.033, 0.070, (ax, 0.002, 1.100),
            color="graphite", weight_fn=elbow_w, rot=(0, math.pi / 2, 0), segs=12, bevel=0.0025)
    add_box(grp, f"elbow_pad_{side}", (0.040, 0.022, 0.048), (ax, 0.035, 1.100),
            color="concrete", weight_fn=elbow_w, bevel=0.004)

    # 4. HERO FIRST-PERSON FOREARM SHELL & STEPPED WATCH DOCK
    fa0, fa1 = (-95, 105) if sx > 0 else (75, 275)
    add_curved_plate(grp, f"forearm_shell_{side}", [
        (ax, 0.0, 0.916, 0.034, 0.036),
        (ax, 0.0, 0.975, 0.040, 0.042),
        (ax, 0.0, 1.038, 0.042, 0.044),
        (ax, 0.0, 1.064, 0.038, 0.040),
    ], a0_deg=fa0, a1_deg=fa1, thick=0.0085, color="bone", bone=la, segs=10, bevel=0.0022)

    add_curved_plate(grp, f"forearm_band_{side}", [
        (ax, 0.0, 0.906, 0.033, 0.035),
        (ax, 0.0, 0.920, 0.034, 0.036),
    ], a0_deg=fa0 - 15, a1_deg=fa1 + 15, thick=0.0095, color=accent, bone=la, segs=10, bevel=0.0015)

    add_box(grp, f"forearm_rail_{side}", (0.012, 0.020, 0.115), (ax + sx * 0.046, 0.004, 0.985),
            color="graphite", bone=la, bevel=0.0025)
    if sx < 0:
        add_box(grp, "forearm_r_drift", (0.008, 0.011, 0.044), (ax + sx * 0.051, -0.006, 0.968),
                color="drift", bone=la, bevel=0.0012)

    # Stepped Watch Dock (Z=0.864..0.906, radius ~3.3cm -> watch strap 4.48cm seats cleanly!)
    add_loft(grp, f"wrist_dock_{side}", [
        ((ax, 0.0, 0.864), 0.030, 0.032),
        ((ax, 0.0, 0.878), 0.033, 0.034),
        ((ax, 0.0, 0.896), 0.033, 0.034),
        ((ax, 0.0, 0.908), 0.035, 0.036),
    ], color="graphite", bone=la, sides=12, profile="squircle", bevel_caps=0.0018)

    # 5. TACTILE ARTICULATED HANDS (Hero close-up detail!)
    add_loft(grp, f"palm_core_{side}", [
        ((ax,  0.000, WRIST_Z + 0.004), 0.019, 0.028),
        ((ax, -0.002, WRIST_Z - 0.022), 0.019, 0.035),
        ((ax, -0.002, KNUCKLE_Z + 0.020), 0.016, 0.038),
        ((ax, -0.001, KNUCKLE_Z + 0.001), 0.013, 0.034),
    ], color="graphite", bone=hb, sides=12, profile="squircle", bevel_caps=0.002)

    add_box(grp, f"palm_pad_{side}", (0.010, 0.054, 0.052), (ax - sx * 0.013, -0.002, WRIST_Z - 0.044),
            color="ink", bone=hb, bevel=0.0025)

    add_loft(grp, f"thenar_{side}", [
        ((ax - sx * 0.006, -0.018, WRIST_Z - 0.006), 0.012, 0.013),
        ((ax - sx * 0.010, -0.026, WRIST_Z - 0.028), 0.015, 0.017),
        ((ax - sx * 0.006, -0.024, WRIST_Z - 0.050), 0.010, 0.012),
    ], color="graphite", bone=hb, sides=10)

    # Crisp Chamfered Bone Dorsal Hand Plate (seated cleanly proud of palm — zero notch clipping!)
    add_box(grp, f"hand_plate_{side}", (0.012, 0.058, 0.054), (ax + sx * 0.018, -0.001, WRIST_Z - 0.036),
            color="bone", bone=hb, rot=(0, -sx * 0.05, 0), bevel=0.0025)
    for i, f_name in enumerate(("Index", "Middle", "Ring", "Little")):
        fy, back, _, _, w = FINGERS[f_name]
        add_box(grp, f"knuckle_{side}_{i}", (0.013, 0.014, 0.013),
                (ax + sx * 0.016, fy, KNUCKLE_Z + back + 0.007),
                color="concrete", bone=hb, bevel=0.0)
    add_box(grp, f"hand_pip_{side}", (0.007, 0.018, 0.008), (ax + sx * 0.023, -0.001, WRIST_Z - 0.011),
            color=accent, bone=hb, bevel=0.0)

    def build_digit_seg(bname, p, q, d, w, is_distal=False, is_thumb=False):
        L = (q - p).length
        out = Vector((sx, 0.0, 0.0))
        out = (out - d * out.dot(d)).normalized()
        side_v = d.cross(out).normalized()
        bm = bmesh.new()
        specs = [
            (0.00, 0.80, 0.78),
            (0.22, 1.00, 0.90),
            (0.76, 0.90 if not is_distal else 0.78, 0.82 if not is_distal else 0.70),
            (1.00, 0.68 if not is_distal else 0.45, 0.62 if not is_distal else 0.40),
        ]
        sides_f = 6
        loops = []
        for t, ws, hs in specs:
            c = p + d * (L * t)
            pts = []
            for k in range(sides_f):
                a = 2.0 * math.pi * k / sides_f + math.pi / sides_f
                ca, sa = math.cos(a), math.sin(a)
                px = math.copysign(abs(ca) ** 0.85, ca) * (w * ws)
                py = math.copysign(abs(sa) ** 0.85, sa) * (w * hs)
                pts.append(bm.verts.new(c + side_v * px + out * py))
            loops.append(pts)
        for A, B in zip(loops, loops[1:]):
            for k in range(sides_f):
                bm.faces.new((A[k], A[(k + 1) % sides_f], B[(k + 1) % sides_f], B[k]))
        bm.faces.new(list(reversed(loops[0])))
        bm.faces.new(loops[-1])
        make_part(grp, f"seg_{bname}", bm, color_key="ink" if is_distal else "graphite",
                  bone=bname, smooth=True)

        if not is_distal:
            bm2 = bmesh.new()
            bmesh.ops.create_cube(bm2, size=1.0)
            bmesh.ops.scale(bm2, vec=(w * 1.40, w * 0.52, L * 0.66), verts=bm2.verts)
            mid = p + d * (L * 0.50) + out * (w * 0.74)
            R = Matrix((side_v, out, d)).transposed().to_4x4()
            bmesh.ops.transform(bm2, matrix=Matrix.Translation(mid) @ R, verts=bm2.verts)
            make_part(grp, f"cap_{bname}", bm2, color_key="bone" if not is_thumb else "concrete",
                      bone=bname, smooth=False)

    for f in FINGERS:
        for i, (p, q, d, w) in enumerate(finger_segments(f, sx)):
            build_digit_seg(side + f + SEG[i], p, q, d, w, is_distal=(i == 2))
    for i, (p, q, d, w) in enumerate(thumb_segments(sx)):
        build_digit_seg(side + "Thumb" + ("Metacarpal", "Proximal", "Distal")[i],
                        p, q, d, w, is_distal=(i == 2), is_thumb=True)


# ======================================================================================
# 7. LEGS & SCULPTED SPRINT SNEAKERS (leg_l, leg_r)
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
            w_u = smoothstep(0.415, 0.525, co.z)
            return {ul: w_u, ll: 1.0 - w_u}
        else:
            w_l = smoothstep(0.068, 0.118, co.z)
            return {ll: w_l, ft: 1.0 - w_l}

    # 1. Continuous Athletic Compression Leg Undersuit
    add_loft(grp, f"leg_undersuit_{side}", [
        ((lx,  0.002, 0.915), 0.056, 0.060),
        ((lx,  0.000, 0.875), 0.066, 0.072),
        ((lx, -0.005, 0.770), 0.070, 0.078),
        ((lx, -0.008, 0.650), 0.062, 0.070),
        ((lx, -0.005, 0.545), 0.052, 0.056),
        ((lx, -0.003, 0.505), 0.047, 0.051),
        ((lx, -0.002, 0.470), 0.045, 0.049),
        ((lx,  0.000, 0.435), 0.046, 0.050),
        ((lx,  0.005, 0.380), 0.049, 0.055),
        ((lx,  0.012, 0.305), 0.049, 0.057),
        ((lx,  0.008, 0.210), 0.040, 0.046),
        ((lx,  0.004, 0.130), 0.033, 0.039),
        ((lx,  0.002, 0.092), 0.031, 0.036),
        ((lx,  0.000, 0.068), 0.033, 0.040),
    ], color="ink", weight_fn=leg_sleeve_w, sides=14)

    # 2. Tighter Contoured Lateral Thigh Fairing & Cinch Strap (sleeker runner profile!)
    ta0, ta1 = (-52, 58) if sx > 0 else (122, 232)
    add_curved_plate(grp, f"thigh_fairing_{side}", [
        (lx, -0.004, 0.595, 0.056, 0.062),
        (lx, -0.006, 0.695, 0.065, 0.072),
        (lx, -0.004, 0.795, 0.068, 0.075),
        (lx,  0.000, 0.840, 0.062, 0.068),
    ], a0_deg=ta0, a1_deg=ta1, thick=0.009, color="concrete", bone=ul, segs=8, bevel=0.0025)
    add_box(grp, f"thigh_fin_{side}", (0.011, 0.036, 0.135), (lx + sx * 0.074, -0.006, 0.720),
            color="bone", bone=ul, rot=(0, -sx * 0.06, 0), bevel=0.003)
    add_loft(grp, f"thigh_strap_{side}", [
        ((lx, -0.006, 0.618), 0.063, 0.070),
        ((lx, -0.006, 0.644), 0.065, 0.072),
    ], color="graphite", bone=ul, sides=14, cap_start=False, cap_end=False)

    # 3. Anti-Collapse Articulated Knee (50/50 UpperLeg / LowerLeg!)
    knee_w = lambda co: {ul: 0.5, ll: 0.5}
    add_cyl(grp, f"knee_drum_{side}", 0.043, 0.043, 0.092, (lx, -0.002, 0.470),
            color="graphite", weight_fn=knee_w, rot=(0, math.pi / 2, 0), segs=12, bevel=0.0025)
    add_cyl(grp, f"knee_pin_{side}", 0.017, 0.015, 0.014, (lx + sx * 0.050, -0.002, 0.470),
            color=knee_pin, weight_fn=knee_w, rot=(0, math.pi / 2, 0), segs=10, bevel=0.0015)
    add_curved_plate(grp, f"knee_cap_{side}", [
        (lx, -0.008, 0.434, 0.047, 0.051),
        (lx, -0.012, 0.472, 0.053, 0.057),
        (lx, -0.008, 0.512, 0.047, 0.051),
    ], a0_deg=-138, a1_deg=-42, thick=0.012, color="bone", weight_fn=knee_w, segs=8, bevel=0.003)

    # 4. Sculpted Aero Shin Guard & Posterior Calf Damper Struts
    add_curved_plate(grp, f"shin_guard_{side}", [
        (lx, -0.004, 0.132, 0.035, 0.039),
        (lx, -0.008, 0.225, 0.044, 0.051),
        (lx, -0.010, 0.335, 0.051, 0.057),
        (lx, -0.006, 0.415, 0.048, 0.053),
    ], a0_deg=-162, a1_deg=-18, thick=0.010, color="bone", bone=ll, segs=10, bevel=0.0025)
    # Clean contoured shin crest blade (curved plate proud of shin_guard -> ZERO clipping!)
    add_curved_plate(grp, f"shin_crest_{side}", [
        (lx, -0.006, 0.175, 0.044, 0.053),
        (lx, -0.010, 0.275, 0.053, 0.063),
        (lx, -0.010, 0.365, 0.055, 0.064),
    ], a0_deg=-102, a1_deg=-78, thick=0.009, color="graphite", bone=ll, segs=3, bevel=0.002)

    add_curved_plate(grp, f"ankle_band_{side}", [
        (lx, 0.000, 0.122, 0.036, 0.041),
        (lx, 0.000, 0.142, 0.037, 0.043),
    ], a0_deg=-165, a1_deg=-15, thick=0.008, color=accent, bone=ll, segs=10, bevel=0.0015)

    # Posterior Calf Spring-Strut
    add_box(grp, f"calf_strut_up_{side}", (0.028, 0.034, 0.140), (lx, 0.063, 0.315),
            color="concrete", bone=ll, rot=(0.14, 0, 0), bevel=0.004)
    add_cyl(grp, f"calf_piston_{side}", 0.011, 0.010, 0.138, (lx, 0.051, 0.195),
            color="graphite", bone=ll, rot=(0.06, 0, 0), segs=10, bevel=0.0012)

    # Subtle recessed ankle pivot discs on sides only (no poking out top of shoe!)
    add_cyl(grp, f"ankle_drum_{side}", 0.018, 0.018, 0.088, (lx, 0.008, 0.082),
            color="graphite", bone=ft, rot=(0, math.pi / 2, 0), segs=10, bevel=0.0015)

    # 5. SCULPTED TECHNICAL SPRINT SNEAKERS (Zero clipping, smooth Foot <-> Toes flex!)
    def shoe_w(co: Vector):
        w_toe = smoothstep(-0.078, -0.118, co.y)
        return {ts: w_toe, ft: 1.0 - w_toe}

    def shoe_loft(name, y_rings, color, weight_fn, sides=12):
        bm = bmesh.new()
        loops = []
        for y, cz, rx, rz in y_rings:
            pts = []
            for k in range(sides):
                a = 2.0 * math.pi * k / sides
                ca, sa = math.cos(a), math.sin(a)
                px = math.copysign(abs(ca) ** 0.72, ca) * rx
                pz = (sa * rz * 0.72) if sa < 0 else (math.copysign(abs(sa) ** 0.82, sa) * rz)
                pts.append(bm.verts.new(Vector((lx + px, y, max(0.0, cz + pz)))))
            loops.append(pts)
        for A, B in zip(loops, loops[1:]):
            for k in range(sides):
                bm.faces.new((A[k], A[(k + 1) % sides], B[(k + 1) % sides], B[k]))
        bm.faces.new(list(reversed(loops[0])))
        bm.faces.new(loops[-1])
        make_part(grp, name, bm, color_key=color, weight_fn=weight_fn, smooth=True)

    # Bone aerodynamic sneaker body
    shoe_loft(f"shoe_upper_{side}", [
        ( 0.068, 0.048, 0.030, 0.032),
        ( 0.050, 0.056, 0.044, 0.042),
        ( 0.015, 0.062, 0.047, 0.044),
        (-0.035, 0.048, 0.051, 0.034),
        (-0.078, 0.039, 0.055, 0.027),
        (-0.100, 0.036, 0.056, 0.024),
        (-0.125, 0.033, 0.054, 0.022),
        (-0.158, 0.028, 0.045, 0.018),
        (-0.178, 0.024, 0.028, 0.013),
    ], color="bone", weight_fn=shoe_w, sides=12)

    # Chunky flared dark Ink traction outsole (Z=0.000 flat)
    shoe_loft(f"shoe_outsole_{side}", [
        ( 0.080, 0.018, 0.036, 0.022),
        ( 0.052, 0.017, 0.050, 0.022),
        ( 0.005, 0.019, 0.046, 0.018),
        (-0.045, 0.015, 0.056, 0.020),
        (-0.085, 0.015, 0.061, 0.020),
        (-0.115, 0.015, 0.060, 0.019),
        (-0.155, 0.015, 0.052, 0.017),
        (-0.184, 0.016, 0.032, 0.014),
    ], color="ink", weight_fn=shoe_w, sides=12)

    # Reinforced Graphite parkour toe-cap + cleanly proud molded midfoot saddle strap (ZERO clipping!)
    shoe_loft(f"shoe_toecap_{side}", [
        (-0.120, 0.034, 0.056, 0.025),
        (-0.158, 0.029, 0.047, 0.020),
        (-0.181, 0.025, 0.030, 0.015),
    ], color="graphite", weight_fn=shoe_w, sides=12)
    shoe_loft(f"shoe_saddle_{side}", [
        (-0.022, 0.052, 0.054, 0.039),
        (-0.056, 0.044, 0.057, 0.034),
    ], color="graphite", weight_fn=lambda co: {ft: 1.0}, sides=12)

    # Bold Port/Starboard Sculpted Heel Stabilizer Clip
    add_curved_plate(grp, f"shoe_heel_clip_{side}", [
        (lx, 0.034, 0.026, 0.044, 0.040),
        (lx, 0.036, 0.052, 0.046, 0.042),
        (lx, 0.034, 0.072, 0.040, 0.036),
    ], a0_deg=15, a1_deg=165, thick=0.009, color=accent, bone=ft, segs=8, bevel=0.002)


# ======================================================================================
# 8. Assemble All Body Zones, Join Into 6 View Groups, Bind Armature, Export GLB
# ======================================================================================
build_head()
build_body()
build_arm("Left", 1)
build_arm("Right", -1)
build_leg("Left", 1)
build_leg("Right", -1)

final_meshes = []
for group, objs in PARTS.items():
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

total_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in final_meshes)
total_verts = sum(len(o.data.vertices) for o in final_meshes)
all_mats = set(m.name for o in final_meshes for m in o.data.materials if m)
print(f"COURIER STATS: BONES={len(RIG.data.bones)} MESHES={len(final_meshes)} "
      f"MATS={len(all_mats)} ({sorted(all_mats)}) VERTS={total_verts} TRIS={total_tris}")
for o in final_meshes:
    t = sum(len(p.vertices) - 2 for p in o.data.polygons)
    print(f"  {o.name:6s}: verts={len(o.data.vertices):5d} tris={t:5d} mats={[m.name for m in o.data.materials]}")

os.makedirs(os.path.dirname(os.path.abspath(OUT_GLB)), exist_ok=True)
bpy.ops.export_scene.gltf(
    filepath=os.path.abspath(OUT_GLB),
    export_format="GLB",
    export_yup=True,
    export_skins=True,
    export_animations=False,
    export_attributes=True,
    export_vertex_color="ACTIVE",
    export_materials="EXPORT",
)
print("EXPORTED:", OUT_GLB)


# ======================================================================================
# 9. Studio Turnaround & Detail Renders + Joint-Deformation Stress Check!
# ======================================================================================
if PREVIEW_DIR:
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.view_settings.view_transform = "AgX"

    w = bpy.data.worlds.new("StudioWorld")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.09, 0.10, 0.125, 1.0)

    bm_fl = bmesh.new()
    bmesh.ops.create_circle(bm_fl, cap_ends=True, radius=1.6, segments=48)
    me_fl = bpy.data.meshes.new("floor")
    bm_fl.to_mesh(me_fl)
    bm_fl.free()
    m_fl = bpy.data.materials.new("floor_mat")
    m_fl.use_nodes = True
    m_fl.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.04, 0.045, 0.055, 1.0)
    m_fl.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
    me_fl.materials.append(m_fl)
    fl_obj = bpy.data.objects.new("floor", me_fl)
    fl_obj.location = (0, 0, -0.001)
    sc.collection.objects.link(fl_obj)

    for n, loc, e, sz, col in (
        ("key",  (2.4, -3.2, 3.0),  500, 1.8, (1.00, 0.99, 0.96)),
        ("fill", (-2.6, -2.0, 1.8), 165, 2.2, (0.82, 0.90, 1.00)),
        ("rim",  (-1.0, 3.0, 2.6),  460, 1.5, (0.95, 0.98, 1.00)),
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

    shoot("turnaround_front.png", (0.0, -4.0, 0.90), (0, 0, 0.90), ortho=True)
    shoot("turnaround_side.png",  (-4.0, 0.0, 0.90), (0, 0, 0.90), ortho=True)
    shoot("turnaround_back.png",  (0.0,  4.0, 0.90), (0, 0, 0.90), ortho=True)
    shoot("turnaround_3q.png",    (-2.3, -3.1, 1.15), (0, 0, 0.90), ortho=False, lens=72)
    shoot("turnaround_3q_back.png", (2.3, 3.0, 1.25), (0, 0, 0.95), ortho=False, lens=72)

    shoot("closeup_head_torso.png", (-0.85, -1.35, 1.46), (0, 0.0, 1.40), lens=80, res=(800, 800))
    shoot("closeup_hand_l.png",     (0.55, -0.45, 0.92),  (0.19, -0.01, 0.82), lens=85, res=(800, 800))
    shoot("closeup_shoes.png",      (-0.65, -0.85, 0.25), (0.0, -0.04, 0.14), lens=75, res=(800, 600))

    # Deformation Stress-Test Pose (arm bones have local Z outward, so Z = forward/back swing!)
    bpy.context.view_layer.objects.active = RIG
    bpy.ops.object.mode_set(mode="POSE")
    pb = RIG.pose.bones
    for b in pb:
        b.rotation_mode = "XYZ"
    pb["Spine"].rotation_euler = (0.26, 0, 0.14)
    pb["Head"].rotation_euler = (-0.18, 0, -0.10)
    pb["LeftUpperLeg"].rotation_euler = (1.15, 0, 0)
    pb["LeftLowerLeg"].rotation_euler = (-1.65, 0, 0)
    pb["LeftFoot"].rotation_euler = (0.35, 0, 0)
    pb["RightUpperLeg"].rotation_euler = (-0.50, 0, 0)
    pb["RightLowerLeg"].rotation_euler = (-0.85, 0, 0)
    pb["RightToes"].rotation_euler = (0.55, 0, 0)
    # Arm forward/back is local Z on Left (+X out) and -Z on Right (-X out)
    pb["LeftUpperArm"].rotation_euler = (0.12, 0, -0.75)
    pb["LeftLowerArm"].rotation_euler = (0.0, 0, -1.40)
    pb["RightUpperArm"].rotation_euler = (0.12, 0, -0.85)
    pb["RightLowerArm"].rotation_euler = (0.0, 0, 1.35)
    bpy.context.view_layer.update()
    shoot("stress_pose_side.png", (-2.6, -1.6, 1.05), (0, 0, 0.85), lens=65, res=(800, 800))
    bpy.ops.object.mode_set(mode="OBJECT")
    print("PREVIEWS DONE:", PREVIEW_DIR)
