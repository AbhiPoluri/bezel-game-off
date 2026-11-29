"""Build Bezel's sleek, smooth, high-fidelity player character (Pacer Runner Chassis).

Inspired by Marathon Vandal's stripped-down synthetic body (no clothing, no poncho, no
canisters/gear, no blocky bolted-on armor) — 100% original Bezel courier:
  - Silky-smooth anatomical athletic silhouette with recessed panel-seam grooves
  - EVERY colour-blocking boundary sits on a true curved topological edge loop
    (ZERO stair-stepping, ZERO pixelated borders, ZERO jagged decimation!)
  - Curved graphic details (panoramic obsidian visor, flush 270-degree dorsal Bezel ring,
    4-band sternum micro-bars, shoulder indicators, sneaker heel wing) are smooth Sub-D
    surfaces shrinkwrapped cleanly onto the sculpted body
  - Stage 1: ~140k+ triangle Catmull-Clark Hi-Res Sculpt master
  - Stage 2: Clean structured quad-flow remesh (Shrinkwrapped to the Hi-Res master) at
    ~16k-19k game-ready triangles, 2 materials, 6 view groups, exact 48 mannequin bones

Usage:
  /opt/homebrew/bin/blender -b -P tools/blender/build_courier_sleek.py -- \\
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
    "ink":       hex_to_linear("#14151b"),  # matte dark compression synth
    "ink_deep":  hex_to_linear("#07080d"),  # recessed panel seams & outsole
    "graphite":  hex_to_linear("#2b2f39"),  # knee-high sleeves, joint cuffs, trims
    "concrete":  hex_to_linear("#8d9198"),  # subtle secondary synth trim
    "bone":      hex_to_linear("#e6e4de"),  # primary smooth satin synth shell
    "still":     hex_to_linear("#7ee8dc"),  # Band 1 (port accent)
    "drift":     hex_to_linear("#ffd21f"),  # Band 2
    "rush":      hex_to_linear("#8f55ff"),  # Band 3
    "redline":   hex_to_linear("#e01a2b"),  # Band 4 (starboard accent)
}


def make_materials():
    m_shell = bpy.data.materials.new("courier_shell")
    m_shell.use_nodes = True
    nt = m_shell.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.40
    bsdf.inputs["Metallic"].default_value = 0.05
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.16
        bsdf.inputs["Coat Roughness"].default_value = 0.25

    m_visor = bpy.data.materials.new("courier_visor")
    m_visor.use_nodes = True
    bsdf_v = m_visor.node_tree.nodes["Principled BSDF"]
    bsdf_v.inputs["Base Color"].default_value = (*hex_to_linear("#05060b"), 1.0)
    bsdf_v.inputs["Roughness"].default_value = 0.05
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

FINGERS = {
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
# 3. Dual-Resolution Structured Quad Pipeline:
#    Stage 1 = High-Fidelity Sub-D Sculpt (subsurf_hi, ~140k+ tris)
#    Stage 2 = Clean Structured Quad-Flow Game Mesh (subsurf_lo + Shrinkwrap to Hi-Res!)
#    EVERY colour-zone boundary is a clean topological edge loop -> ZERO jagged seams!
# ======================================================================================
HIRES_PARTS = {g: [] for g in ("head", "body", "arm_l", "arm_r", "leg_l", "leg_r")}
GAME_PARTS  = {g: [] for g in ("head", "body", "arm_l", "arm_r", "leg_l", "leg_r")}


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _apply_weights(obj, weight_fn=None, bone=None):
    me = obj.data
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


def _paint_bm_faces(me, face_colors):
    """Assign exact per-face corner colours on base mesh; Blender Subsurf preserves
    CORNER face-zone colours sharply along every topological edge loop!!"""
    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    for p, ckey in zip(me.polygons, face_colors):
        rgba = (1.0, 1.0, 1.0, 1.0) if ckey == "_VISOR_" else (*COLORS[ckey], 1.0)
        for li in p.loop_indices:
            col_attr.data[li].color = rgba


def register_dual_part(group, name, bm_base, face_colors, weight_fn=None, bone=None,
                       mat=None, subsurf_hi=2, subsurf_game=0, shrink_target=None,
                       shrink_offset=0.0):
    """Create BOTH:
      1) Hi-Res Sub-D Sculpt object (subsurf_hi levels, smooth curved perfection)
      2) Game-Ready Clean Quad-Flow object (subsurf_game levels, Shrinkwrapped to Hi-Res!)
    Because colour zones are assigned per-band on the topological quad cage BEFORE Subsurf,
    BOTH meshes have 100% RAZOR-SHARP, SILKY-SMOOTH CURVED COLOUR BOUNDARIES!
    """
    bmesh.ops.recalc_face_normals(bm_base, faces=bm_base.faces)
    use_mat = mat if mat is not None else MAT_SHELL

    def build_variant(suffix, sub_lvl, hi_ref=None):
        me = bpy.data.meshes.new(f"{name}_{suffix}")
        bm_base.to_mesh(me)
        me.materials.append(use_mat)
        for p in me.polygons:
            p.use_smooth = True
        _paint_bm_faces(me, face_colors)
        obj = bpy.data.objects.new(f"{name}_{suffix}", me)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj

        if sub_lvl > 0:
            sm = obj.modifiers.new("Subsurf", "SUBSURF")
            sm.levels = sub_lvl
            sm.render_levels = sub_lvl
            # Keep corner colour boundaries crisp across subdivision!
            sm.boundary_smooth = "ALL"
            bpy.ops.object.modifier_apply(modifier="Subsurf")

        # If this is a flush overlay detail (like the visor or sternum bars), shrinkwrap onto host!
        if shrink_target is not None:
            sw = obj.modifiers.new("ShrinkHost", "SHRINKWRAP")
            sw.target = shrink_target
            sw.wrap_method = "NEAREST_SURFACEPOINT"
            sw.wrap_mode = "ABOVE_SURFACE"
            sw.offset = shrink_offset
            bpy.ops.object.modifier_apply(modifier="ShrinkHost")
        elif hi_ref is not None:
            # Game-ready quad mesh hugs the exact 150k Hi-Res Sub-D silhouette!
            sw = obj.modifiers.new("ShrinkHi", "SHRINKWRAP")
            sw.target = hi_ref
            sw.wrap_method = "NEAREST_SURFACEPOINT"
            sw.offset = 0.0
            bpy.ops.object.modifier_apply(modifier="ShrinkHi")

        for p in obj.data.polygons:
            p.use_smooth = True
        _apply_weights(obj, weight_fn, bone)
        return obj

    obj_hi = build_variant("hi", subsurf_hi, hi_ref=None)
    obj_game = build_variant("lo", subsurf_game, hi_ref=obj_hi if shrink_target is None else None)
    bm_base.free()

    HIRES_PARTS[group].append(obj_hi)
    GAME_PARTS[group].append(obj_game)
    return obj_hi, obj_game


def build_ring_loft(group, name, ring_specs, sides=20, profile_fn=None,
                    weight_fn=None, bone=None, cap_start=True, cap_end=True,
                    subsurf_hi=2, subsurf_game=0, sector_color_fn=None):
    """Build a topological-loop sculpted loft where EVERY colour zone is a true curved edge loop!
    ring_specs: list of dicts:
      {
        "c": (x, y, z), "rx": rx, "ry": ry,
        "dz_fn": optional fn(angle_rad) -> delta_z (creates smooth curved V-hems, cuffs, knee curves!),
        "groove": optional radial scale (e.g. 0.985 for crisp inlaid panel-seam groove!),
        "band": colour key for the quad strip ABOVE this ring (between ring i and ring i+1),
      }
    sector_color_fn(ring_idx, angle_mid_rad, default_band_col) -> colour_key (optional crisp
    angular splits aligned cleanly to radial edge loops!).
    """
    bm = bmesh.new()
    loops = []
    for r in ring_specs:
        c = Vector(r["c"])
        rx, ry = r["rx"], r["ry"]
        g = r.get("groove", 1.0)
        dz_fn = r.get("dz_fn", None)
        pts = []
        for k in range(sides):
            a = 2.0 * math.pi * k / sides
            if profile_fn is not None:
                px, py = profile_fn(a, rx * g, ry * g, c.z)
            else:
                px, py = math.cos(a) * rx * g, math.sin(a) * ry * g
            dz = dz_fn(a) if dz_fn else 0.0
            pts.append(bm.verts.new(Vector((c.x + px, c.y + py, c.z + dz))))
        loops.append(pts)

    face_colors = []
    for i in range(len(loops) - 1):
        A, B = loops[i], loops[i + 1]
        bcol = ring_specs[i].get("band", "bone")
        for k in range(sides):
            k1 = (k + 1) % sides
            bm.faces.new((A[k], A[k1], B[k1], B[k]))
            if sector_color_fn is not None:
                a_mid = 2.0 * math.pi * (k + 0.5) / sides
                face_colors.append(sector_color_fn(i, a_mid, bcol))
            else:
                face_colors.append(bcol)

    if cap_start:
        c0 = sum((v.co for v in loops[0]), Vector()) / len(loops[0])
        pole = bm.verts.new(c0)
        col0 = ring_specs[0].get("cap_color", ring_specs[0].get("band", "ink"))
        for k in range(sides):
            k1 = (k + 1) % sides
            bm.faces.new((loops[0][k1], loops[0][k], pole))
            face_colors.append(col0)
    if cap_end:
        c1 = sum((v.co for v in loops[-1]), Vector()) / len(loops[-1])
        pole = bm.verts.new(c1)
        col1 = ring_specs[-1].get("cap_color", ring_specs[-2].get("band", "bone"))
        for k in range(sides):
            k1 = (k + 1) % sides
            bm.faces.new((loops[-1][k], loops[-1][k1], pole))
            face_colors.append(col1)

    return register_dual_part(group, name, bm, face_colors, weight_fn=weight_fn, bone=bone,
                              subsurf_hi=subsurf_hi, subsurf_game=subsurf_game)


def add_curved_overlay(group, name, host_hi, u_range, v_range, pos_fn,
                       color_key, weight_fn=None, bone=None, mat=None,
                       nu=10, nv=6, offset=0.0014, thick=0.0032,
                       subsurf_hi=2, subsurf_game=0):
    """Build a silky-smooth curved panel (e.g. flush obsidian visor, heel wing, collar strip)
    shrinkwrapped mathematically flush onto host_hi with rounded edges — ZERO stair-stepping!
    pos_fn(u, v) -> Vector3 roughly on/outside the host surface.
    """
    bm = bmesh.new()
    grid = []
    for iv in range(nv + 1):
        v = v_range[0] + (v_range[1] - v_range[0]) * (iv / nv)
        row = []
        for iu in range(nu + 1):
            u = u_range[0] + (u_range[1] - u_range[0]) * (iu / nu)
            row.append(bm.verts.new(pos_fn(u, v)))
        grid.append(row)

    for iv in range(nv):
        for iu in range(nu):
            bm.faces.new((grid[iv][iu], grid[iv][iu + 1],
                          grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    use_mat = mat if mat is not None else MAT_SHELL

    def make_ov(suffix, sub_lvl):
        me = bpy.data.meshes.new(f"{name}_{suffix}")
        bm.to_mesh(me)
        me.materials.append(use_mat)
        obj = bpy.data.objects.new(f"{name}_{suffix}", me)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj

        # Subdivide first -> Shrinkwrap flush onto smooth host -> Solidify thin sleek thickness!
        if sub_lvl > 0:
            sm = obj.modifiers.new("Sub", "SUBSURF")
            sm.levels = sub_lvl
            sm.render_levels = sub_lvl
            bpy.ops.object.modifier_apply(modifier="Sub")

        sw = obj.modifiers.new("Shrink", "SHRINKWRAP")
        sw.target = host_hi
        sw.wrap_method = "NEAREST_SURFACEPOINT"
        sw.wrap_mode = "ABOVE_SURFACE"
        sw.offset = offset
        bpy.ops.object.modifier_apply(modifier="Shrink")

        sol = obj.modifiers.new("Sol", "SOLIDIFY")
        sol.thickness = thick
        sol.offset = 1.0  # extrude cleanly outward by `thick` (2-3mm sleek flush bezel!)
        sol.use_rim = True
        bpy.ops.object.modifier_apply(modifier="Sol")

        me = obj.data
        for p in me.polygons:
            p.use_smooth = True
        col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
        rgba = (1.0, 1.0, 1.0, 1.0) if use_mat is MAT_VISOR else (*COLORS[color_key], 1.0)
        col_attr.data.foreach_set("color", rgba * len(col_attr.data))
        _apply_weights(obj, weight_fn, bone)
        return obj

    o_hi = make_ov("hi", subsurf_hi)
    o_lo = make_ov("lo", subsurf_game)
    bm.free()
    HIRES_PARTS[group].append(o_hi)
    GAME_PARTS[group].append(o_lo)
    return o_hi, o_lo


def add_smooth_arc(group, name, r_in, r_out, thick, a0_deg, a1_deg, loc, rot,
                   color, bone, segs_lo=18, subsurf_hi=2, subsurf_game=0):
    """Sleek rounded bezel arc ring (smooth oval cross-section, zero boxy corners!)."""
    bm = bmesh.new()
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    hz = thick * 0.5
    rm = 0.5 * (r_in + r_out)
    dr = 0.5 * (r_out - r_in)
    rings = []
    for i in range(segs_lo + 1):
        a = a0 + (a1 - a0) * (i / segs_lo)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for j in range(6):
            b = 2.0 * math.pi * j / 6
            rr = rm + math.cos(b) * dr
            zz = math.sin(b) * hz
            pts.append(bm.verts.new((ca * rr, sa * rr, zz)))
        rings.append(pts)
    face_colors = []
    for A, B in zip(rings, rings[1:]):
        for j in range(6):
            bm.faces.new((A[j], A[(j + 1) % 6], B[(j + 1) % 6], B[j]))
            face_colors.append(color)
    bm.faces.new(list(reversed(rings[0]))); face_colors.append(color)
    bm.faces.new(rings[-1]); face_colors.append(color)
    M = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    return register_dual_part(group, name, bm, face_colors, bone=bone,
                              subsurf_hi=subsurf_hi, subsurf_game=subsurf_game)


def panel_gap(c, rx, ry, band_above, dz_fn=None, depth=0.954, half_h=0.0028):
    """3 tight topological rings that carve a real physical 3D recessed panel gap!
    Catches shadow, rim light, and Deadlock NPR ink outlines cleanly with zero blockiness."""
    x, y, z = c
    return [
        {"c": (x, y, z - half_h), "rx": rx, "ry": ry, "dz_fn": dz_fn, "band": "ink_deep"},
        {"c": (x, y, z),          "rx": rx, "ry": ry, "dz_fn": dz_fn, "groove": depth, "band": "ink_deep"},
        {"c": (x, y, z + half_h), "rx": rx, "ry": ry, "dz_fn": dz_fn, "band": band_above},
    ]


# ======================================================================================
# 4. HEAD — Silky-Smooth Sculpted Synthetic Head + Shrinkwrapped Curved Obsidian Visor
# ======================================================================================
def build_head():
    build_ring_loft("head", "neck", [
        {"c": (0, 0.008, 1.418), "rx": 0.056, "ry": 0.052, "band": "graphite"},
        {"c": (0, 0.006, 1.448), "rx": 0.044, "ry": 0.043, "band": "graphite"},
        *panel_gap((0, 0.005, 1.458), 0.042, 0.042, "ink", depth=0.942, half_h=0.0024),
        {"c": (0, 0.004, 1.478), "rx": 0.042, "ry": 0.043, "band": "ink"},
        {"c": (0, 0.002, 1.515), "rx": 0.045, "ry": 0.048, "band": "ink"},
    ], sides=10, bone="Head", subsurf_hi=2, subsurf_game=1)

    def head_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        if z < 1.555:
            t = smoothstep(1.485, 1.555, z)
            pinch = (0.74 + 0.26 * t) if sa < 0 else 1.0
            return ca * rx * pinch, sa * ry * (1.06 if sa < 0 else 0.94)
        if z < 1.655:
            return ca * rx * (0.95 if sa < 0 else 0.98), sa * ry * (0.98 if sa < 0 else 1.12)
        return ca * rx * (0.93 if sa > 0 else 0.98), sa * ry * (1.10 if sa > 0 else 0.96)

    jaw_dz = lambda a: -0.012 * max(0.0, -math.sin(a)) + 0.010 * max(0.0, math.sin(a))

    head_hi, _ = build_ring_loft("head", "head_sculpt", [
        {"c": (0, -0.012, 1.488), "rx": 0.036, "ry": 0.046, "band": "graphite", "cap_color": "graphite"},
        {"c": (0, -0.009, 1.510), "rx": 0.058, "ry": 0.074, "dz_fn": jaw_dz, "band": "graphite"},
        *panel_gap((0, -0.006, 1.530), 0.068, 0.086, "bone", dz_fn=jaw_dz, depth=0.960, half_h=0.0024),
        {"c": (0, -0.002, 1.564), "rx": 0.078, "ry": 0.098, "band": "bone"},
        {"c": (0,  0.002, 1.598), "rx": 0.082, "ry": 0.105, "band": "bone"},
        {"c": (0,  0.006, 1.632), "rx": 0.081, "ry": 0.107, "band": "bone"},
        {"c": (0,  0.010, 1.664), "rx": 0.076, "ry": 0.103, "band": "bone"},
        {"c": (0,  0.012, 1.690), "rx": 0.063, "ry": 0.088, "band": "bone"},
        {"c": (0,  0.012, 1.710), "rx": 0.042, "ry": 0.062, "band": "bone"},
        {"c": (0,  0.010, 1.722), "rx": 0.020, "ry": 0.030, "band": "bone", "cap_color": "bone"},
    ], sides=12, profile_fn=head_prof, bone="Head", subsurf_hi=2, subsurf_game=1)

    # RAZOR-CLEAN FLUSH CURVED PANORAMIC OBSIDIAN VISOR (Shrinkwrapped onto head_hi!)
    def visor_pos(u, v):
        ang = math.radians(64.0) * u
        t = u * u
        z_lo = 1.546 + 0.015 * t
        z_hi = 1.644 - 0.012 * t
        z = z_lo + (z_hi - z_lo) * v
        corner = 1.0 - 0.10 * ((2.0 * v - 1.0) ** 4)
        ang *= corner
        r = 0.115
        return Vector((math.sin(ang) * r, -math.cos(ang) * r, z))

    add_curved_overlay("head", "visor_gasket", head_hi, (-1.04, 1.04), (-0.06, 1.06), visor_pos,
                       color_key="graphite", bone="Head", nu=8, nv=3,
                       offset=0.0005, thick=0.0022, subsurf_hi=2, subsurf_game=1)
    add_curved_overlay("head", "visor_glass", head_hi, (-0.98, 0.98), (0.0, 1.0), visor_pos,
                       color_key="_VISOR_", bone="Head", mat=MAT_VISOR, nu=8, nv=3,
                       offset=0.0018, thick=0.0028, subsurf_hi=2, subsurf_game=1)

    # Sleek flush Still-cyan brow detent pip right above the visor center!
    add_curved_overlay("head", "brow_pip", head_hi, (-0.12, 0.12), (0.0, 1.0),
                       lambda u, v: Vector((u * 0.08, -0.12, 1.653 + v * 0.011)),
                       color_key="still", bone="Head", nu=3, nv=2,
                       offset=0.0010, thick=0.0020, subsurf_hi=1, subsurf_game=0)

    # Subtle flush circular temple bezel arcs (port Still cyan / starboard Redline crimson)
    for sx in (1, -1):
        add_smooth_arc("head", f"temple_bezel_{sx}", 0.015, 0.020, 0.0045, -45, 225,
                       (sx * 0.080, 0.006, 1.594), (0, math.pi / 2, 0),
                       color="still" if sx > 0 else "redline", bone="Head",
                       segs_lo=14, subsurf_hi=2, subsurf_game=0)


# ======================================================================================
# 5. BODY — Silky-Smooth Sculpted Athletic Torso & Pelvis (100% Clean Curved Seam Loops!)
# ======================================================================================
def body_weight(co: Vector):
    w_spine = smoothstep(0.955, 1.145, co.z)
    return {"Spine": w_spine, "Hips": 1.0 - w_spine}


def build_body():
    def torso_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        spine_dip = 1.0 - 0.08 * math.exp(-((ca / 0.24) ** 2)) if (sa > 0.3 and z > 0.96) else 1.0
        pec_full = (1.0 + 0.08 * smoothstep(1.18, 1.32, z) * (1.0 - smoothstep(1.34, 1.42, z))) if sa < -0.2 else 1.0
        glute_full = (1.0 + 0.14 * math.exp(-(((z - 0.895) / 0.065) ** 2))) if sa > 0.2 else 1.0
        px = math.copysign(abs(ca) ** 0.88, ca) * rx
        py = sa * ry * spine_dip * pec_full * glute_full
        return px, py

    # Smooth curved V-chevron chest hem loop (dips gracefully in center front & back, rises cleanly over ribs!)
    chest_hem_dz = lambda a: -0.030 * (math.sin(a) ** 2) + 0.024 * (math.cos(a) ** 2)
    # Subtle athletic V-dip on waistband
    waist_dz = lambda a: -0.014 * max(0.0, -math.sin(a))

    torso_hi, _ = build_ring_loft("body", "torso_sculpt", [
        {"c": (0,  0.008, 0.802), "rx": 0.056, "ry": 0.058, "band": "ink", "cap_color": "ink"},
        {"c": (0,  0.008, 0.848), "rx": 0.106, "ry": 0.082, "band": "ink"},
        {"c": (0,  0.008, 0.898), "rx": 0.132, "ry": 0.094, "band": "ink"},
        {"c": (0,  0.004, 0.946), "rx": 0.126, "ry": 0.089, "dz_fn": waist_dz, "band": "graphite"},
        *panel_gap((0, 0.002, 0.976), 0.117, 0.084, "ink", dz_fn=waist_dz, depth=0.952, half_h=0.0032),
        {"c": (0,  0.002, 1.032), "rx": 0.100, "ry": 0.074, "band": "ink"},
        {"c": (0,  0.002, 1.088), "rx": 0.104, "ry": 0.077, "band": "ink"},
        {"c": (0,  0.000, 1.146), "rx": 0.119, "ry": 0.086, "dz_fn": chest_hem_dz, "band": "graphite"},
        *panel_gap((0, -0.001, 1.163), 0.124, 0.089, "bone", dz_fn=chest_hem_dz, depth=0.952, half_h=0.0034),
        {"c": (0, -0.004, 1.240), "rx": 0.145, "ry": 0.100, "band": "bone"},
        {"c": (0, -0.005, 1.312), "rx": 0.159, "ry": 0.105, "band": "bone"},
        {"c": (0, -0.002, 1.372), "rx": 0.168, "ry": 0.097, "band": "bone"},
        *panel_gap((0, 0.004, 1.404), 0.134, 0.083, "graphite", depth=0.955, half_h=0.0028),
        {"c": (0,  0.007, 1.430), "rx": 0.072, "ry": 0.062, "band": "graphite"},
        {"c": (0,  0.008, 1.448), "rx": 0.054, "ry": 0.052, "band": "graphite", "cap_color": "graphite"},
    ], sides=12, profile_fn=torso_prof, weight_fn=body_weight, subsurf_hi=2, subsurf_game=1)

    # Flush 4-Band Sternum Speed-Band Micro-Badge (Shrinkwrapped wafer-thin onto smooth chest!)
    add_curved_overlay("body", "sternum_bar_bg", torso_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((u * 0.044, -0.14, 1.316 + v * 0.036)),
                       color_key="ink_deep", bone="Spine", nu=4, nv=2,
                       offset=0.0006, thick=0.0020, subsurf_hi=1, subsurf_game=0)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        bx = -0.028 + i * 0.0187
        bh = 0.013 + i * 0.0042
        add_curved_overlay("body", f"sternum_band_{i}", torso_hi, (-1.0, 1.0), (0.0, 1.0),
                           lambda u, v, bx=bx, bh=bh: Vector((bx + u * 0.0058, -0.14, 1.321 + v * bh)),
                           color_key=ckey, bone="Spine", nu=2, nv=2,
                           offset=0.0022, thick=0.0018, subsurf_hi=1, subsurf_game=0)

    # FLUSH DORSAL 270° BEZEL DIAL RING (Sleek rounded horological inlay on upper back!)
    add_smooth_arc("body", "dorsal_bezel_base", 0.050, 0.072, 0.010, -45, 225,
                   (0, 0.107, 1.298), (math.pi / 2 + 0.08, 0, 0),
                   color="graphite", bone="Spine", segs_lo=22, subsurf_hi=2, subsurf_game=0)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        a0 = 205 - i * 64
        a1 = a0 - 46
        add_smooth_arc("body", f"dorsal_band_{i}", 0.055, 0.067, 0.007, a1, a0,
                       (0, 0.112, 1.298), (math.pi / 2 + 0.08, 0, 0),
                       color=ckey, bone="Spine", segs_lo=7, subsurf_hi=2, subsurf_game=0)


# ======================================================================================
# 6. ARMS & SMOOTH SCULPTED FIRST-PERSON HANDS (arm_l, arm_r)
#    ONLY weighted to own arm's bones (never Spine!) so Viewmodel posing is 100% clean!
# ======================================================================================
def build_arm(side, sx):
    grp = "arm_l" if sx > 0 else "arm_r"
    ua = side + "UpperArm"
    la = side + "LowerArm"
    hb = side + "Hand"
    ax = sx * ARM_X
    accent = "still" if sx > 0 else "redline"

    def arm_w(co: Vector):
        if co.z > 1.00:
            w_u = smoothstep(1.040, 1.160, co.z)
            return {ua: w_u, la: 1.0 - w_u}
        else:
            w_l = smoothstep(0.834, 0.866, co.z)
            return {la: w_l, hb: 1.0 - w_l}

    def arm_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        delt = (1.0 + 0.12 * math.exp(-(((z - 1.360) / 0.055) ** 2))) if (ca * sx > 0.1) else 1.0
        bi = (1.0 + 0.07 * math.exp(-(((z - 1.245) / 0.065) ** 2))) if sa < 0 else 1.0
        return ca * rx * delt, sa * ry * bi

    # Smooth curved athletic deltoid & gauntlet cuff edge loops (ZERO jagged pixels!)
    delt_dz = lambda a: -0.022 * max(0.0, math.cos(a) * sx) + 0.015 * max(0.0, -math.cos(a) * sx)
    gaunt_dz = lambda a: 0.022 * (math.cos(a) * sx)  # sleek angled sweep up the outer forearm!

    arm_hi, _ = build_ring_loft(grp, f"arm_sculpt_{side}", [
        {"c": (ax,              0.000, 0.834), "rx": 0.021, "ry": 0.031, "band": "ink", "cap_color": "ink"},
        {"c": (ax,              0.000, 0.852), "rx": 0.025, "ry": 0.030, "band": "graphite"},
        {"c": (ax,              0.000, 0.874), "rx": 0.029, "ry": 0.031, "band": "graphite"},  # watch dock
        *panel_gap((ax, 0.000, 0.902), 0.031, 0.033, accent, depth=0.948, half_h=0.0020),
        *panel_gap((ax, 0.000, 0.918), 0.034, 0.036, "bone", depth=0.955, half_h=0.0020),
        {"c": (ax,              0.000, 0.974), "rx": 0.038, "ry": 0.040, "band": "bone"},
        {"c": (ax,              0.000, 1.032), "rx": 0.041, "ry": 0.043, "dz_fn": gaunt_dz, "band": "graphite"},
        *panel_gap((ax, 0.000, 1.044), 0.040, 0.042, "ink", dz_fn=gaunt_dz, depth=0.950, half_h=0.0024),
        {"c": (ax,              0.000, 1.078), "rx": 0.037, "ry": 0.038, "band": "graphite"},
        *panel_gap((ax, 0.002, 1.100), 0.035, 0.036, "graphite", depth=0.945, half_h=0.0022),  # elbow joint gap!
        {"c": (ax,              0.000, 1.122), "rx": 0.036, "ry": 0.038, "band": "ink"},
        {"c": (ax,              0.000, 1.175), "rx": 0.039, "ry": 0.041, "band": "ink"},
        {"c": (ax,             -0.002, 1.245), "rx": 0.044, "ry": 0.048, "band": "ink"},
        *panel_gap((ax, 0.000, 1.318), 0.048, 0.051, "bone", dz_fn=delt_dz, depth=0.952, half_h=0.0026),
        {"c": (ax,              0.000, 1.358), "rx": 0.051, "ry": 0.054, "band": "bone"},
        {"c": (ax - sx * 0.010, 0.000, 1.394), "rx": 0.050, "ry": 0.052, "band": "graphite"},
        {"c": (ax - sx * 0.022, 0.000, 1.416), "rx": 0.036, "ry": 0.042, "band": "graphite", "cap_color": "graphite"},
    ], sides=12, profile_fn=arm_prof, weight_fn=arm_w, subsurf_hi=2, subsurf_game=1)

    # Flush Port Still / Starboard Redline shoulder indicator + First-Person Forearm Panel Lines!
    add_curved_overlay(grp, f"sh_pip_{side}", arm_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((ax + sx * 0.08, u * 0.018, 1.358 + v * 0.012)),
                       color_key=accent, bone=ua, nu=3, nv=2,
                       offset=0.0008, thick=0.0022, subsurf_hi=1, subsurf_game=0)
    # Sleek longitudinal dorsal forearm seam rail (gives rich first-person mechanical definition!)
    add_curved_overlay(grp, f"fa_seam_{side}", arm_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((ax + sx * 0.07, u * 0.0038, 0.924 + v * 0.104)),
                       color_key="graphite", bone=la, nu=2, nv=5,
                       offset=0.0006, thick=0.0018, subsurf_hi=1, subsurf_game=0)
    if sx < 0:
        add_curved_overlay(grp, "fa_r_drift", arm_hi, (-1.0, 1.0), (0.0, 1.0),
                           lambda u, v: Vector((ax + sx * 0.07, -0.010 + u * 0.0045, 0.936 + v * 0.050)),
                           color_key="drift", bone=la, nu=2, nv=4,
                           offset=0.0008, thick=0.0020, subsurf_hi=1, subsurf_game=0)

    # 2. HERO FIRST-PERSON SCULPTED HANDS (Priority #1 — smooth, detailed, tactile up close!)
    def palm_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        out = ca * sx
        # Sculpted metacarpal arch on dorsum (+sx) and cupped ergonomic hollow on palm (-sx)!
        px = ca * rx * (1.08 if out > 0 else 0.90)
        thumb_bulge = (1.0 + 0.24 * smoothstep(KNUCKLE_Z + 0.014, WRIST_Z - 0.016, z)) if sa < -0.2 else 1.0
        return px, sa * ry * thumb_bulge

    palm_hi, _ = build_ring_loft(grp, f"palm_sculpt_{side}", [
        {"c": (ax, -0.001, KNUCKLE_Z + 0.002), "rx": 0.014, "ry": 0.036, "band": "graphite", "cap_color": "graphite"},
        {"c": (ax, -0.003, KNUCKLE_Z + 0.020), "rx": 0.017, "ry": 0.041, "band": "graphite"},
        {"c": (ax, -0.005, WRIST_Z - 0.038),   "rx": 0.020, "ry": 0.040, "band": "graphite"},
        {"c": (ax, -0.003, WRIST_Z - 0.014),   "rx": 0.021, "ry": 0.035, "band": "graphite"},
        {"c": (ax,  0.000, WRIST_Z + 0.006),   "rx": 0.020, "ry": 0.028, "band": "ink", "cap_color": "ink"},
    ], sides=14, profile_fn=palm_prof, bone=hb, subsurf_hi=2, subsurf_game=1)

    # SPLIT SCULPTED DORSAL HAND SHELLS (2 curved Bone plates with clean center metacarpal panel gap!)
    for tag, y0, y1 in (("ant", -0.029, -0.0025), ("post", 0.0025, 0.027)):
        add_curved_overlay(grp, f"hand_dorsal_{tag}_{side}", palm_hi, (0.0, 1.0), (0.0, 1.0),
                           lambda u, v, y0=y0, y1=y1: Vector((ax + sx * 0.042,
                                                              y0 + (y1 - y0) * u,
                                                              KNUCKLE_Z + 0.012 + v * 0.056)),
                           color_key="bone", bone=hb, nu=3, nv=4,
                           offset=0.0007, thick=0.0024, subsurf_hi=2, subsurf_game=1)

    # 4 Smooth Contoured MCP Knuckle Arch Bridges (curved, NOT blocky cubes!)
    for idx_k, f_name in enumerate(("Index", "Middle", "Ring", "Little")):
        fy, back, _, _, fw = FINGERS[f_name]
        add_curved_overlay(grp, f"mcp_arch_{side}_{idx_k}", palm_hi, (-1.0, 1.0), (0.0, 1.0),
                           lambda u, v, fy=fy, back=back, fw=fw: Vector((ax + sx * 0.042,
                                                                         fy + u * fw * 0.72,
                                                                         KNUCKLE_Z + back + 0.001 + v * 0.010)),
                           color_key="concrete", bone=hb, nu=2, nv=2,
                           offset=0.0012, thick=0.0024, subsurf_hi=1, subsurf_game=0)

    # Crisp port/starboard wrist bridge indicator pip + ergonomic dark Ink palm grip pad
    add_curved_overlay(grp, f"hand_pip_{side}", palm_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((ax + sx * 0.045, u * 0.010, WRIST_Z - 0.015 + v * 0.007)),
                       color_key=accent, bone=hb, nu=2, nv=2,
                       offset=0.0026, thick=0.0018, subsurf_hi=1, subsurf_game=0)
    add_curved_overlay(grp, f"palm_pad_{side}", palm_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((ax - sx * 0.042, u * 0.027, KNUCKLE_Z + 0.010 + v * 0.056)),
                       color_key="ink", bone=hb, nu=4, nv=4,
                       offset=0.0008, thick=0.0022, subsurf_hi=1, subsurf_game=0)

    # Smooth rounded thenar thumb pad
    build_ring_loft(grp, f"thenar_{side}", [
        {"c": (ax - sx * 0.006, -0.025, WRIST_Z - 0.048), "rx": 0.011, "ry": 0.013, "band": "graphite", "cap_color": "graphite"},
        {"c": (ax - sx * 0.010, -0.027, WRIST_Z - 0.028), "rx": 0.016, "ry": 0.018, "band": "graphite"},
        {"c": (ax - sx * 0.005, -0.016, WRIST_Z - 0.008), "rx": 0.013, "ry": 0.014, "band": "graphite", "cap_color": "graphite"},
    ], sides=10, bone=hb, subsurf_hi=2, subsurf_game=0)

    # HERO 10-SIDED SMOOTH ARTICULATED FINGERS (recessed knuckle crease groove + contoured dorsal synth shell!)
    def build_clean_digit(bname, p, q, d, w, is_distal=False, is_thumb=False):
        L = (q - p).length
        out = Vector((sx, 0.0, 0.0))
        out = (out - d * out.dot(d)).normalized()
        side_v = d.cross(out).normalized()
        bm = bmesh.new()
        # 6 sculpted longitudinal rings: recessed base joint groove -> full phalanx -> sleek tapered tip!
        specs = [
            (0.00, 0.76, 0.74, "ink_deep"),
            (0.10, 0.70, 0.68, "ink_deep"),  # physical recessed knuckle articulation groove!
            (0.22, 1.00, 0.90, None),
            (0.58, 0.95, 0.86, None),
            (0.84, 0.88 if not is_distal else 0.74, 0.80 if not is_distal else 0.66, None),
            (1.00, 0.66 if not is_distal else 0.36, 0.60 if not is_distal else 0.32, None),
        ]
        sides_f = 10  # Silky-smooth 10-sided close-up finger curvature!
        loops = []
        for t, ws, hs, _ in specs:
            c = p + d * (L * t)
            pts = []
            for k in range(sides_f):
                a = 2.0 * math.pi * k / sides_f
                px = math.cos(a) * (w * ws)
                py = math.sin(a) * (w * hs)
                pts.append(bm.verts.new(c + side_v * px + out * py))
            loops.append(pts)
        face_colors = []
        for ri in range(len(loops) - 1):
            A, B = loops[ri], loops[ri + 1]
            override_col = specs[ri][3]
            for k in range(sides_f):
                k1 = (k + 1) % sides_f
                bm.faces.new((A[k], A[k1], B[k1], B[k]))
                if override_col is not None:
                    face_colors.append(override_col)
                elif is_distal:
                    # Subtle concrete fingernail/sensor pad on dorsal distal tip, dark ink grip underneath!
                    face_colors.append("concrete" if (k in (1, 2, 3) and ri >= 2) else "ink")
                else:
                    if k in (1, 2, 3):
                        face_colors.append("concrete" if is_thumb else "bone")
                    elif k in (6, 7, 8):
                        face_colors.append("ink")
                    else:
                        face_colors.append("graphite")
        for end_idx, rev in ((0, True), (-1, False)):
            ring = loops[end_idx]
            cen = sum((v.co for v in ring), Vector()) / len(ring)
            tip_off = (-d * w * 0.22) if end_idx == 0 else (d * w * (0.44 if is_distal else 0.18))
            pole = bm.verts.new(cen + tip_off)
            for k in range(sides_f):
                k1 = (k + 1) % sides_f
                bm.faces.new((ring[k1], ring[k], pole) if rev else (ring[k], ring[k1], pole))
                face_colors.append("ink" if is_distal else "ink_deep")

        register_dual_part(grp, f"digit_{bname}", bm, face_colors, bone=bname,
                           subsurf_hi=2, subsurf_game=0)

    for f in FINGERS:
        for i, (p, q, d, w) in enumerate(finger_segments(f, sx)):
            build_clean_digit(side + f + SEG[i], p, q, d, w, is_distal=(i == 2))
    for i, (p, q, d, w) in enumerate(thumb_segments(sx)):
        build_clean_digit(side + "Thumb" + ("Metacarpal", "Proximal", "Distal")[i],
                          p, q, d, w, is_distal=(i == 2), is_thumb=True)


# ======================================================================================
# 7. LEGS & SCULPTED ORGANIC-TECH SPRINT SNEAKERS (leg_l, leg_r)
#    Clean curved topological seam loops:
#      Dark Ink hip cut -> Sleek satin Bone sculpted thighs -> Crisp dark Graphite
#      knee-high shin sleeves -> Still/Redline ankle trim -> Sculpted modern runner kicks!
# ======================================================================================
def build_leg(side, sx):
    grp = "leg_l" if sx > 0 else "leg_r"
    ul = side + "UpperLeg"
    ll = side + "LowerLeg"
    ft = side + "Foot"
    ts = side + "Toes"
    lx = sx * LEG_X
    accent = "still" if sx > 0 else "redline"
    knee_accent = "drift" if sx > 0 else "rush"

    def leg_w(co: Vector):
        if co.z > 0.25:
            w_u = smoothstep(0.410, 0.530, co.z)
            return {ul: w_u, ll: 1.0 - w_u}
        else:
            w_l = smoothstep(0.068, 0.120, co.z)
            return {ll: w_l, ft: 1.0 - w_l}

    def leg_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        if z > 0.52:
            lat = (1.0 + 0.08 * math.exp(-(((z - 0.72) / 0.11) ** 2))) if (ca * sx > 0.1) else 1.0
            quad = 1.08 if sa < 0 else 0.96
            return ca * rx * lat, sa * ry * quad
        calf = (1.0 + 0.16 * math.exp(-(((z - 0.31) / 0.08) ** 2))) if sa > 0.1 else 0.94
        return ca * rx * (0.94 if sa < 0 else 1.0), sa * ry * calf

    # Sleek high-cut athletic hip seam (sweeps higher on outer hip like modern compression shorts!)
    hip_dz = lambda a: 0.020 * (math.cos(a) * sx)
    # Graceful knee-cap curve dipping slightly over patella (-Y) and rising cleanly behind knee (+Y)
    knee_dz = lambda a: 0.022 * math.sin(a)

    leg_hi, _ = build_ring_loft(grp, f"leg_sculpt_{side}", [
        {"c": (lx,  0.000, 0.064), "rx": 0.033, "ry": 0.040, "band": "graphite", "cap_color": "graphite"},
        {"c": (lx,  0.002, 0.098), "rx": 0.032, "ry": 0.037, "band": accent},
        *panel_gap((lx, 0.002, 0.114), 0.033, 0.038, "graphite", depth=0.950, half_h=0.0022),
        {"c": (lx,  0.005, 0.165), "rx": 0.036, "ry": 0.041, "band": "graphite"},
        {"c": (lx,  0.009, 0.240), "rx": 0.044, "ry": 0.049, "band": "graphite"},
        {"c": (lx,  0.011, 0.320), "rx": 0.051, "ry": 0.058, "band": "graphite"},
        {"c": (lx,  0.005, 0.390), "rx": 0.050, "ry": 0.056, "band": "graphite"},
        *panel_gap((lx, -0.003, 0.445), 0.047, 0.051, "ink", dz_fn=knee_dz, depth=0.948, half_h=0.0026),
        {"c": (lx, -0.005, 0.472), "rx": 0.048, "ry": 0.052, "dz_fn": knee_dz, "band": "ink"},
        *panel_gap((lx, -0.005, 0.502), 0.049, 0.054, "bone", dz_fn=knee_dz, depth=0.950, half_h=0.0026),
        {"c": (lx, -0.006, 0.585), "rx": 0.056, "ry": 0.062, "band": "bone"},
        {"c": (lx, -0.007, 0.690), "rx": 0.066, "ry": 0.074, "band": "bone"},
        {"c": (lx, -0.004, 0.785), "rx": 0.074, "ry": 0.082, "band": "bone"},
        *panel_gap((lx, 0.001, 0.842), 0.072, 0.079, "ink", dz_fn=hip_dz, depth=0.952, half_h=0.0028),
        {"c": (lx,  0.002, 0.875), "rx": 0.069, "ry": 0.076, "band": "ink"},
        {"c": (lx,  0.004, 0.916), "rx": 0.056, "ry": 0.062, "band": "ink", "cap_color": "ink"},
    ], sides=12, profile_fn=leg_prof, weight_fn=leg_w, subsurf_hi=2, subsurf_game=1)

    # Flush lateral knee pivot ring accent (Drift left / Rush right — sleek, zero bulk!)
    add_smooth_arc(grp, f"knee_bezel_{side}", 0.011, 0.016, 0.004, 0, 360,
                   (lx + sx * 0.048, -0.003, 0.472), (0, math.pi / 2, 0),
                   color=knee_accent, bone=None, segs_lo=12, subsurf_hi=2, subsurf_game=0)
    # Apply 50/50 knee weights to the knee bezel ring
    for o in (HIRES_PARTS[grp][-1], GAME_PARTS[grp][-1]):
        _apply_weights(o, weight_fn=lambda co: {ul: 0.5, ll: 0.5})

    # 2. SILKY-SMOOTH SCULPTED ATHLETIC RUNNING SNEAKERS (Zero blocky boxes, ZERO jagged seams!)
    def shoe_w(co: Vector):
        w_toe = smoothstep(-0.076, -0.118, co.y)
        return {ts: w_toe, ft: 1.0 - w_toe}

    def build_sneaker_part(name, y_specs, sides=16, subsurf_hi=2, subsurf_game=1):
        """Sneaker loft along Y where EVERY colour band sits on a crisp smooth Y ring!"""
        bm = bmesh.new()
        loops = []
        for s in y_specs:
            y, cz, rx, rz, fb = s["y"], s["cz"], s["rx"], s["rz"], s.get("fb", 0.72)
            dy_fn = s.get("dy_fn", None)
            pts = []
            for k in range(sides):
                a = 2.0 * math.pi * k / sides
                ca, sa = math.cos(a), math.sin(a)
                px = math.copysign(abs(ca) ** 0.84, ca) * rx
                pz = (math.copysign(abs(sa) ** fb, sa) * rz * 0.72) if sa < 0 else (math.copysign(abs(sa) ** 0.90, sa) * rz)
                dy = dy_fn(a) if dy_fn else 0.0
                pts.append(bm.verts.new(Vector((lx + px, y + dy, max(0.0, cz + pz)))))
            loops.append(pts)
        face_colors = []
        for i in range(len(loops) - 1):
            A, B = loops[i], loops[i + 1]
            bcol = y_specs[i]["band"]
            for k in range(sides):
                k1 = (k + 1) % sides
                bm.faces.new((A[k], A[k1], B[k1], B[k]))
                face_colors.append(bcol)
        for end_idx, nudge, rev, ccol in (
            (0, 0.010, True, y_specs[0]["band"]),
            (-1, -0.010, False, y_specs[-2]["band"]),
        ):
            ring = loops[end_idx]
            cen = sum((v.co for v in ring), Vector()) / len(ring)
            pole = bm.verts.new(Vector((cen.x, cen.y + nudge, cen.z)))
            for k in range(sides):
                k1 = (k + 1) % sides
                bm.faces.new((ring[k1], ring[k], pole) if rev else (ring[k], ring[k1], pole))
                face_colors.append(ccol)
        return register_dual_part(grp, name, bm, face_colors, weight_fn=shoe_w,
                                  subsurf_hi=subsurf_hi, subsurf_game=subsurf_game)

    # Smooth curved toe-cap & saddle seam profiles along the sneaker!
    toe_dy = lambda a: -0.012 * max(0.0, math.sin(a))
    heel_dy = lambda a: 0.010 * max(0.0, math.sin(a))

    # Molded Bone aerodynamic sneaker upper (crisp topological colour bands: Heel -> Bone -> Saddle -> Bone -> Ink Toe!)
    upper_hi, _ = build_sneaker_part(f"sneaker_upper_{side}", [
        {"y":  0.066, "cz": 0.046, "rx": 0.030, "rz": 0.030, "band": accent},
        {"y":  0.042, "cz": 0.056, "rx": 0.043, "rz": 0.040, "dy_fn": heel_dy, "band": "bone"},
        {"y":  0.012, "cz": 0.064, "rx": 0.046, "rz": 0.043, "band": "bone"},
        {"y": -0.022, "cz": 0.054, "rx": 0.049, "rz": 0.036, "band": "graphite"},
        {"y": -0.060, "cz": 0.044, "rx": 0.053, "rz": 0.030, "band": "bone"},
        {"y": -0.098, "cz": 0.037, "rx": 0.055, "rz": 0.025, "band": "bone"},
        {"y": -0.128, "cz": 0.033, "rx": 0.052, "rz": 0.022, "dy_fn": toe_dy, "band": "ink"},
        {"y": -0.158, "cz": 0.028, "rx": 0.042, "rz": 0.017, "band": "ink"},
        {"y": -0.176, "cz": 0.024, "rx": 0.024, "rz": 0.011, "band": "ink"},
    ], sides=10, subsurf_hi=2, subsurf_game=1)

    # Sculpted High-Stack Marathon Midsole & Outsole (flared sprint heel + carved arch + smooth toe rocker!)
    build_sneaker_part(f"sneaker_sole_{side}", [
        {"y":  0.086, "cz": 0.021, "rx": 0.033, "rz": 0.021, "fb": 0.60, "band": "ink"},
        {"y":  0.052, "cz": 0.018, "rx": 0.049, "rz": 0.023, "fb": 0.55, "band": "ink"},
        {"y":  0.006, "cz": 0.022, "rx": 0.043, "rz": 0.017, "fb": 0.65, "band": "ink"},
        {"y": -0.046, "cz": 0.016, "rx": 0.055, "rz": 0.021, "fb": 0.55, "band": "ink"},
        {"y": -0.088, "cz": 0.015, "rx": 0.060, "rz": 0.020, "fb": 0.55, "band": "ink"},
        {"y": -0.122, "cz": 0.015, "rx": 0.058, "rz": 0.019, "fb": 0.55, "band": "ink"},
        {"y": -0.158, "cz": 0.017, "rx": 0.048, "rz": 0.017, "fb": 0.60, "band": "ink"},
        {"y": -0.184, "cz": 0.022, "rx": 0.028, "rz": 0.013, "fb": 0.70, "band": "ink"},
    ], sides=10, subsurf_hi=2, subsurf_game=1)


# ======================================================================================
# 8. Build Stage 1 Hi-Res Sculpt (~140k tris) & Stage 2 Clean Game-Ready Mesh (~18k tris)
# ======================================================================================
build_head()
build_body()
build_arm("Left", 1)
build_arm("Right", -1)
build_leg("Left", 1)
build_leg("Right", -1)


def count_tris(obj_list):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obj_list)


hires_objs = [o for grp in HIRES_PARTS.values() for o in grp]
game_raw_objs = [o for grp in GAME_PARTS.values() for o in grp]
hires_tris = count_tris(hires_objs)
game_tris = count_tris(game_raw_objs)
print(f"STAGE 1 HI-RES SCULPT : {len(hires_objs)} parts, {hires_tris:,} triangles")
print(f"STAGE 2 CLEAN REMESH  : {len(game_raw_objs)} parts, {game_tris:,} triangles (structured quad flow!)")

# Setup studio lighting for renders if requested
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
        ("fill", (-2.6, -2.0, 1.8), 185, 2.2, (0.82, 0.90, 1.00)),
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

    # Render Hi-Res Master Sculpt proof shots (hide game parts temporarily)
    for o in game_raw_objs:
        o.hide_render = True
    shoot("hires_sculpt_3q.png",   (-2.2, -3.0, 1.15), (0, 0, 0.90), lens=72, res=(800, 1200))
    shoot("hires_sculpt_head.png", (-0.82, -1.32, 1.46), (0, 0.0, 1.40), lens=80, res=(800, 800))

# Remove Hi-Res sculpt objects now that Game-Ready meshes are Shrinkwrapped to them!
for o in hires_objs:
    bpy.data.objects.remove(o, do_unlink=True)
for o in game_raw_objs:
    o.hide_render = False

# Join Game-Ready parts into the exact 6 view groups required by BodyRig & Viewmodel
final_meshes = []
for group, objs in GAME_PARTS.items():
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
print(f"FINAL COURIER.GLB: BONES={len(RIG.data.bones)} MESHES={len(final_meshes)} "
      f"MATS={len(all_mats)} ({sorted(all_mats)}) VERTS={final_verts:,} TRIS={final_tris:,} "
      f"(shrinkwrapped from {hires_tris:,} hi-res Sub-D sculpt)")
for o in final_meshes:
    t = sum(len(p.vertices) - 2 for p in o.data.polygons)
    print(f"  {o.name:6s}: verts={len(o.data.vertices):5d} tris={t:5d} mats={[m.name for m in o.data.materials]}")

# Export ONLY RIG + 6 character meshes (never floor/camera/lights!)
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
# 9. Render Final Game-Ready Turnarounds, Close-Ups & Extreme-Pose Stress Test!
# ======================================================================================
if PREVIEW_DIR:
    shoot("turnaround_front.png",   (0.0, -4.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_side.png",    (-4.0, 0.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_back.png",    (0.0,  4.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_3q.png",      (-2.2, -3.0, 1.15), (0, 0, 0.90), ortho=False, lens=72)
    shoot("turnaround_3q_back.png", (2.2, 3.0, 1.22),   (0, 0, 0.95), ortho=False, lens=72)

    shoot("closeup_head_torso.png",    (-0.82, -1.32, 1.46), (0, 0.0, 1.40), lens=80, res=(800, 800))
    shoot("closeup_back_flywheel.png", (0.75, 1.25, 1.35),   (0, 0.06, 1.28), lens=80, res=(800, 800))
    shoot("closeup_hand_l.png",        (0.55, -0.45, 0.92),  (0.19, -0.01, 0.82), lens=85, res=(800, 800))
    shoot("closeup_shoes.png",         (-0.65, -0.85, 0.25), (0.0, -0.04, 0.14), lens=75, res=(800, 600))

    # Extreme parkour sprint/slide deformation check on FINAL game-ready mesh!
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
