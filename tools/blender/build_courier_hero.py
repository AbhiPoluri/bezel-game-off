"""Build Bezel's feminine athletic synthetic courier ("Pacer Chassis") — Hero Edition.

Directly answers all art-direction priorities:
  1. True sculpted feminine athletic anatomy (continuous organic Sub-D hand with real thumb
     webbing & inter-finger valleys, slender waist -> curved athletic hips -> sculpted
     quads/calves/ankles, natural lumbar S-curve, clean recessed physical panel gaps).
  2. Multi-part sculpted technical running sneakers (high-ankle bootie collar, chunky
     flared sprint midsole/outsole with carved arch & toe rocker, sculpted exoskeleton
     midfoot cage, aggressive toe bumper, Still/Redline TPU heel stabilizer).
  3. Hero first-person forearms & hands (flared sleek molded synthetic gauntlet cuff meeting
     a silky-smooth seamless organic hand with recessed knuckle rings, dorsal slit details,
     band-accent thumb strip, and watch-ready left wrist).
  4. 100% original Bezel character (Bezel's sleek visored synthetic head, Bone/Ink/Graphite
     palette, Still/Drift/Rush/Redline accents, flush 270-deg dorsal Bezel ring, zero text,
     zero Vandal face/hair/clothing/gear/colors).
  5. Exact 48-bone mannequin skeleton (100% retarget-free with body_clips.json), 6 view
     groups (head, body, arm_l, arm_r, leg_l, leg_r), 2 materials, ~17-19.5k game tris.

Usage:
  /opt/homebrew/bin/blender -b -P tools/blender/build_courier_hero.py -- \\
      assets/characters/courier.glb [qa/out/courier/turnaround]

The shipped courier.glb is built with its texture atlas (UVs + tangents, ~3.5 min):
  COURIER_BAKE=assets/characters/courier_tex /opt/homebrew/bin/blender -b \\
      -P tools/blender/build_courier_hero.py -- assets/characters/courier.glb
(courier_bake.py; bakes at 2048 and writes 1024 maps. Preview: render_courier_tex.py.)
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
    "ink":       hex_to_linear("#14151c"),  # matte dark compression synth & sole
    "ink_deep":  hex_to_linear("#06070b"),  # physical recessed panel gaps & slits
    "graphite":  hex_to_linear("#2b2f3a"),  # smooth synthetic glove, knee-high sleeves, cages
    "gunmetal":  hex_to_linear("#484d5b"),  # subtle mechanical seams & buckles
    "concrete":  hex_to_linear("#8f939b"),  # midsole accents & subtle trim
    "bone":      hex_to_linear("#e6e4de"),  # primary satin synth shell & gauntlet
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
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Metallic"].default_value = 0.04
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.16
        bsdf.inputs["Coat Roughness"].default_value = 0.26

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
# 3. Dual-Resolution Structured Quad Pipeline (Hi-Res Sculpt -> Shrinkwrapped Game Mesh)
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
    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    for p, ckey in zip(me.polygons, face_colors):
        rgba = (1.0, 1.0, 1.0, 1.0) if ckey == "_VISOR_" else (*COLORS[ckey], 1.0)
        for li in p.loop_indices:
            col_attr.data[li].color = rgba


def register_dual_part(group, name, bm_base, face_colors, weight_fn=None, bone=None,
                       mat=None, subsurf_hi=2, subsurf_game=1, smooth=True):
    bmesh.ops.recalc_face_normals(bm_base, faces=bm_base.faces)
    use_mat = mat if mat is not None else MAT_SHELL

    def build_variant(suffix, sub_lvl, hi_ref=None):
        me = bpy.data.meshes.new(f"{name}_{suffix}")
        bm_base.to_mesh(me)
        me.materials.append(use_mat)
        for p in me.polygons:
            p.use_smooth = smooth
        _paint_bm_faces(me, face_colors)
        obj = bpy.data.objects.new(f"{name}_{suffix}", me)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj

        if sub_lvl > 0:
            sm = obj.modifiers.new("Subsurf", "SUBSURF")
            sm.levels = sub_lvl
            sm.render_levels = sub_lvl
            sm.boundary_smooth = "ALL"
            bpy.ops.object.modifier_apply(modifier="Subsurf")

        if hi_ref is not None:
            sw = obj.modifiers.new("ShrinkHi", "SHRINKWRAP")
            sw.target = hi_ref
            sw.wrap_method = "NEAREST_SURFACEPOINT"
            sw.offset = 0.0
            bpy.ops.object.modifier_apply(modifier="ShrinkHi")

        for p in obj.data.polygons:
            p.use_smooth = smooth
        _apply_weights(obj, weight_fn, bone)
        return obj

    obj_hi = build_variant("hi", subsurf_hi, hi_ref=None)
    obj_game = build_variant("lo", subsurf_game, hi_ref=obj_hi)
    bm_base.free()

    HIRES_PARTS[group].append(obj_hi)
    GAME_PARTS[group].append(obj_game)
    return obj_hi, obj_game


def panel_gap(c, rx, ry, band_above, dz_fn=None, depth=0.955, half_h=0.0026):
    x, y, z = c
    return [
        {"c": (x, y, z - half_h), "rx": rx, "ry": ry, "dz_fn": dz_fn, "band": "ink_deep"},
        {"c": (x, y, z),          "rx": rx, "ry": ry, "dz_fn": dz_fn, "groove": depth, "band": "ink_deep"},
        {"c": (x, y, z + half_h), "rx": rx, "ry": ry, "dz_fn": dz_fn, "band": band_above},
    ]


def build_ring_loft(group, name, ring_specs, sides=14, profile_fn=None,
                    weight_fn=None, bone=None, cap_start=True, cap_end=True,
                    subsurf_hi=2, subsurf_game=1, sector_color_fn=None):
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
                       nu=8, nv=4, offset=0.0012, thick=0.0028,
                       subsurf_hi=2, subsurf_game=0):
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
        sol.offset = 1.0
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
                   color, bone, segs_lo=16, subsurf_hi=2, subsurf_game=0):
    bm = bmesh.new()
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    hz = thick * 0.5
    rm = 0.5 * (r_in + r_out)
    dr = 0.5 * (r_out - r_in)
    rings = []
    cross_n = 4 if segs_lo <= 8 else 6
    for i in range(segs_lo + 1):
        a = a0 + (a1 - a0) * (i / segs_lo)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for j in range(cross_n):
            b = 2.0 * math.pi * j / cross_n
            rr = rm + math.cos(b) * dr
            zz = math.sin(b) * hz
            pts.append(bm.verts.new((ca * rr, sa * rr, zz)))
        rings.append(pts)
    face_colors = []
    for A, B in zip(rings, rings[1:]):
        for j in range(cross_n):
            bm.faces.new((A[j], A[(j + 1) % cross_n], B[(j + 1) % cross_n], B[j]))
            face_colors.append(color)
    bm.faces.new(list(reversed(rings[0]))); face_colors.append(color)
    bm.faces.new(rings[-1]); face_colors.append(color)
    M = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    return register_dual_part(group, name, bm, face_colors, bone=bone,
                              subsurf_hi=subsurf_hi, subsurf_game=subsurf_game)


def add_sculpted_block(group, name, size, loc, rot, color, weight_fn=None, bone=None,
                       bevel=0.005, bevel_segs=1, subsurf_hi=2, subsurf_game=0,
                       taper_y=(1.0, 1.0), taper_z=(1.0, 1.0)):
    """Crisp sculpted geometric block (for technical sneaker midsole blocks, gauntlet cuffs, etc.)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        ty = taper_y[1] if v.co.y > 0 else taper_y[0]
        tz = taper_z[1] if v.co.z > 0 else taper_z[0]
        v.co.x *= size[0] * ty * tz
        v.co.y *= size[1] * tz
        v.co.z *= size[2]
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=bevel_segs,
                        affect="EDGES", clamp_overlap=True, profile=0.55)
    M = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    face_colors = [color] * len(bm.faces)
    return register_dual_part(group, name, bm, face_colors, weight_fn=weight_fn, bone=bone,
                              subsurf_hi=subsurf_hi, subsurf_game=subsurf_game)


# ======================================================================================
# 4. HEAD — Sleek Angular-Smooth Feminine Bezel Synthetic Head (NOT an egg, NOT Vandal!)
# ======================================================================================
def build_head():
    # Graceful slender feminine neck
    build_ring_loft("head", "neck", [
        {"c": (0, 0.008, 1.420), "rx": 0.047, "ry": 0.045, "band": "graphite"},
        {"c": (0, 0.006, 1.448), "rx": 0.038, "ry": 0.038, "band": "graphite"},
        *panel_gap((0, 0.005, 1.458), 0.036, 0.037, "ink", depth=0.94, half_h=0.0022),
        {"c": (0, 0.003, 1.482), "rx": 0.037, "ry": 0.039, "band": "ink"},
        {"c": (0, 0.001, 1.515), "rx": 0.040, "ry": 0.043, "band": "ink"},
    ], sides=8, bone="Head", subsurf_hi=2, subsurf_game=1)

    # Sleek sculpted feminine aero-head: clean tapered jaw, balanced temple width, aerodynamic swept occiput
    def head_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        if z < 1.558:
            t = smoothstep(1.488, 1.558, z)
            jaw_taper = (0.66 + 0.34 * t) if sa < 0 else 0.94
            return math.copysign(abs(ca) ** 0.86, ca) * rx * jaw_taper, sa * ry * (1.08 if sa < 0 else 0.92)
        if z < 1.648:
            cheek = 0.94 if sa < 0 else 0.98
            return math.copysign(abs(ca) ** 0.84, ca) * rx * cheek, sa * ry * (0.98 if sa < 0 else 1.12)
        return ca * rx * (0.92 if sa > 0 else 0.98), sa * ry * (1.08 if sa > 0 else 0.94)

    jaw_dz = lambda a: -0.014 * max(0.0, -math.sin(a)) + 0.011 * max(0.0, math.sin(a))

    head_hi, _ = build_ring_loft("head", "head_sculpt", [
        {"c": (0, -0.012, 1.490), "rx": 0.032, "ry": 0.042, "band": "graphite", "cap_color": "graphite"},
        {"c": (0, -0.009, 1.512), "rx": 0.056, "ry": 0.068, "dz_fn": jaw_dz, "band": "graphite"},
        *panel_gap((0, -0.006, 1.532), 0.068, 0.082, "bone", dz_fn=jaw_dz, depth=0.958, half_h=0.0022),
        {"c": (0, -0.002, 1.564), "rx": 0.080, "ry": 0.095, "band": "bone"},
        {"c": (0,  0.003, 1.596), "rx": 0.083, "ry": 0.102, "band": "bone"},
        {"c": (0,  0.008, 1.628), "rx": 0.081, "ry": 0.103, "band": "bone"},
        {"c": (0,  0.010, 1.656), "rx": 0.074, "ry": 0.096, "band": "bone"},
        {"c": (0,  0.010, 1.678), "rx": 0.058, "ry": 0.078, "band": "bone"},
        {"c": (0,  0.008, 1.694), "rx": 0.036, "ry": 0.050, "band": "bone"},
        {"c": (0,  0.005, 1.703), "rx": 0.016, "ry": 0.024, "band": "bone", "cap_color": "bone"},
    ], sides=9, profile_fn=head_prof, bone="Head", subsurf_hi=2, subsurf_game=1)

    # Sleek angular-swept panoramic Obsidian Visor (wraparound speed visor!)
    def visor_pos(u, v):
        ang = math.radians(74.0) * u
        t = u * u
        z_lo = 1.546 + 0.024 * t
        z_hi = 1.632 + 0.006 * t - 0.008 * (1.0 - t)
        z = z_lo + (z_hi - z_lo) * v
        r = 0.118
        return Vector((math.sin(ang) * r, -math.cos(ang) * r, z))

    add_curved_overlay("head", "visor_gasket", head_hi, (-1.04, 1.04), (-0.06, 1.06), visor_pos,
                       color_key="graphite", bone="Head", nu=8, nv=2,
                       offset=0.0005, thick=0.0020, subsurf_hi=2, subsurf_game=0)
    add_curved_overlay("head", "visor_glass", head_hi, (-0.98, 0.98), (0.0, 1.0), visor_pos,
                       color_key="_VISOR_", bone="Head", mat=MAT_VISOR, nu=8, nv=3,
                       offset=0.0018, thick=0.0026, subsurf_hi=2, subsurf_game=0)
    add_curved_overlay("head", "brow_pip", head_hi, (-0.12, 0.12), (0.0, 1.0),
                       lambda u, v: Vector((u * 0.08, -0.12, 1.640 + v * 0.009)),
                       color_key="still", bone="Head", nu=2, nv=2,
                       offset=0.0010, thick=0.0018, subsurf_hi=1, subsurf_game=0)
    for sx in (1, -1):
        add_smooth_arc("head", f"temple_bezel_{sx}", 0.014, 0.019, 0.004, -45, 225,
                       (sx * 0.080, 0.008, 1.592), (0, math.pi / 2, 0),
                       color="still" if sx > 0 else "redline", bone="Head",
                       segs_lo=8, subsurf_hi=2, subsurf_game=0)


# ======================================================================================
# 5. BODY — Sculpted Feminine Athletic Sprinter Torso (Natural S-Curve + Panel Gaps!)
# ======================================================================================
def body_weight(co: Vector):
    w_spine = smoothstep(0.955, 1.145, co.z)
    return {"Spine": w_spine, "Hips": 1.0 - w_spine}


def build_body():
    # Real feminine athletic anatomy:
    # - Slender athletic waist (rx=0.090) with graceful lumbar hollow (+Y)
    # - Sculpted feminine athletic bust/ribcage & tapered collarbone
    # - Fuller sculpted athletic hips & gluteal curve (rx=0.144) flowing cleanly into thighs!
    def torso_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        # Subtle spine furrow along center back (+Y)
        spine = 1.0 - 0.09 * math.exp(-((ca / 0.22) ** 2)) if (sa > 0.25 and z > 0.96) else 1.0
        # Subtle feminine athletic bust contour on front (-Y) around Z=1.25..1.34
        bust_l = math.exp(-(((ca - 0.42) / 0.36) ** 2))
        bust_r = math.exp(-(((ca + 0.42) / 0.36) ** 2))
        bust_z = math.exp(-(((z - 1.285) / 0.048) ** 2))
        bust = (1.0 + 0.16 * (bust_l + bust_r) * bust_z) if sa < -0.2 else 1.0
        # Sculpted gluteal fullness (+Y) around Z=0.88..0.95
        glute = (1.0 + 0.20 * math.exp(-(((z - 0.895) / 0.062) ** 2))) if sa > 0.2 else 1.0
        px = math.copysign(abs(ca) ** 0.90, ca) * rx
        py = sa * ry * spine * bust * glute
        return px, py

    chest_hem_dz = lambda a: -0.028 * (math.sin(a) ** 2) + 0.020 * (math.cos(a) ** 2)
    waist_dz = lambda a: -0.016 * max(0.0, -math.sin(a)) + 0.010 * max(0.0, math.sin(a))

    torso_hi, _ = build_ring_loft("body", "torso_sculpt", [
        {"c": (0,  0.008, 0.802), "rx": 0.056, "ry": 0.058, "band": "ink", "cap_color": "ink"},
        {"c": (0,  0.012, 0.848), "rx": 0.114, "ry": 0.086, "band": "ink"},
        {"c": (0,  0.016, 0.898), "rx": 0.144, "ry": 0.098, "band": "ink"},   # feminine athletic hip flare!
        {"c": (0,  0.010, 0.946), "rx": 0.132, "ry": 0.090, "dz_fn": waist_dz, "band": "graphite"},
        *panel_gap((0, 0.006, 0.974), 0.116, 0.082, "ink", dz_fn=waist_dz, depth=0.950, half_h=0.0030),
        {"c": (0,  0.004, 1.032), "rx": 0.092, "ry": 0.070, "band": "ink"},   # slender defined feminine waist!
        {"c": (0,  0.002, 1.092), "rx": 0.098, "ry": 0.074, "band": "ink"},
        {"c": (0,  0.000, 1.150), "rx": 0.114, "ry": 0.084, "dz_fn": chest_hem_dz, "band": "graphite"},
        *panel_gap((0, -0.002, 1.166), 0.118, 0.086, "bone", dz_fn=chest_hem_dz, depth=0.952, half_h=0.0030),
        {"c": (0, -0.006, 1.242), "rx": 0.136, "ry": 0.095, "band": "bone"},
        {"c": (0, -0.006, 1.308), "rx": 0.146, "ry": 0.097, "band": "bone"},
        {"c": (0, -0.001, 1.364), "rx": 0.150, "ry": 0.086, "band": "bone"},  # sleek feminine shoulder line!
        *panel_gap((0, 0.004, 1.396), 0.118, 0.074, "graphite", depth=0.955, half_h=0.0024),
        {"c": (0,  0.006, 1.426), "rx": 0.068, "ry": 0.056, "band": "graphite"},
        {"c": (0,  0.008, 1.448), "rx": 0.047, "ry": 0.045, "band": "graphite", "cap_color": "graphite"},
    ], sides=10, profile_fn=torso_prof, weight_fn=body_weight, subsurf_hi=2, subsurf_game=1)

    # Flush 4-Band Sternum Speed-Band Micro-Badge
    add_curved_overlay("body", "sternum_bar_bg", torso_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((u * 0.040, -0.14, 1.326 + v * 0.032)),
                       color_key="ink_deep", bone="Spine", nu=4, nv=2,
                       offset=0.0006, thick=0.0018, subsurf_hi=1, subsurf_game=0)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        bx = -0.025 + i * 0.0167
        bh = 0.011 + i * 0.0036
        add_curved_overlay("body", f"sternum_band_{i}", torso_hi, (-1.0, 1.0), (0.0, 1.0),
                           lambda u, v, bx=bx, bh=bh: Vector((bx + u * 0.0052, -0.14, 1.330 + v * bh)),
                           color_key=ckey, bone="Spine", nu=2, nv=2,
                           offset=0.0020, thick=0.0016, subsurf_hi=1, subsurf_game=0)

    # Flush Dorsal 270° Bezel Dial Ring
    add_smooth_arc("body", "dorsal_bezel_base", 0.046, 0.066, 0.009, -45, 225,
                   (0, 0.100, 1.300), (math.pi / 2 + 0.08, 0, 0),
                   color="graphite", bone="Spine", segs_lo=14, subsurf_hi=2, subsurf_game=0)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        a0 = 205 - i * 64
        a1 = a0 - 46
        add_smooth_arc("body", f"dorsal_band_{i}", 0.050, 0.062, 0.006, a1, a0,
                       (0, 0.105, 1.300), (math.pi / 2 + 0.08, 0, 0),
                       color=ckey, bone="Spine", segs_lo=6, subsurf_hi=2, subsurf_game=0)


# ======================================================================================
# 6. PRIORITY #1: HERO FIRST-PERSON FOREARMS, GAUNTLETS & UNIFIED SEAMLESS SUB-D HANDS!
#    Inspired directly by the user's attached Marathon close-up hand reference:
#      - ONE watertight, continuous organic Sub-D hand mesh (palm + sweeping thumb web +
#        inter-finger valleys + all 5 fingers extruded seamlessly out of ONE quad topology!)
#      - Sleek flared molded synthetic gauntlet cuff wrapping the lower forearm cleanly
#        into a crisp watch-ready wrist!
#      - Recessed circular PIP knuckle details + crisp dorsal fingertip slits + Bezel
#        speed-band thumb-tip micro-accent!
# ======================================================================================
def build_unified_hand(grp, side, sx):
    """Build ONE watertight, continuous, organically sculpted Sub-D hand (palm + sweeping
    thumb web + all 5 articulated fingers extruded directly out of one quad topology!)
    Matches exact mannequin bone coordinates for 100% retarget-free curl & bezel-twist grip.
    """
    hb = side + "Hand"
    ax = sx * ARM_X
    accent_a = "still" if sx > 0 else "redline"
    accent_b = "drift" if sx > 0 else "rush"

    # Gather exact finger & thumb bone segment definitions for exact skinning & extrusion
    f_names = ("Index", "Middle", "Ring", "Little")
    f_segs = {f: finger_segments(f, sx) for f in f_names}
    t_segs = thumb_segments(sx)

    bm = bmesh.new()

    # Build a 9-column palm grid along Y:
    # Columns 0..8 map cleanly to 4 finger roots with inter-finger web spacers between them:
    #   [0-1] Index, [1-2] web, [2-3] Middle, [3-4] web, [4-5] Ring, [5-6] web, [6-7] Little
    # Using 8 Y stations gives exact quad mouths for all 4 fingers + 3 smooth curved webbing bridges!
    y_knuck = [-0.0335, -0.0155, -0.0145, -0.0010, 0.0005, 0.0150, 0.0160, 0.0305]
    # Note: let's space the inter-finger webs cleanly at ~2.5mm so fingers never merge!
    y_knuck = [-0.0335, -0.0155, -0.0135, -0.0020, 0.0005, 0.0145, 0.0165, 0.0305]
    # Wait: even cleaner — exact finger centers from FINGERS:
    # Index: -0.024 (w=0.0095 -> -0.0335..-0.0145)
    # Middle: -0.008 (w=0.0099 -> -0.0179..+0.0019) -> let's use sleek slender feminine widths (0.88x)!
    y_knuck = [-0.0320, -0.0162, -0.0142, -0.0018, 0.0002, 0.0142, 0.0162, 0.0298]

    # 5 longitudinal Z rows from wrist (tucked cleanly inside forearm cuff!) down to knuckle web line
    z_rows = [
        (WRIST_Z + 0.005, 0.72,  0.000, 0.0155, -0.0145), # row 0: wrist root tucked neatly inside cuff
        (WRIST_Z - 0.013, 0.90, -0.003, 0.0185, -0.0185), # row 1: thumb root upper
        (WRIST_Z - 0.034, 1.00, -0.005, 0.0198, -0.0195), # row 2: thumb root lower / thenar peak
        (WRIST_Z - 0.056, 1.02, -0.002, 0.0180, -0.0160), # row 3: mid palm / metacarpals
        (KNUCKLE_Z + 0.003, 1.00, 0.000, 0.0135, -0.0120),# row 4: knuckle line
    ]

    # Create a closed perimeter ring around the palm at each Z row!
    # Ring layout (16 verts per Z row):
    #   Dorsal face (+sx): cols 0..7 (8 verts, Index -> Little)
    #   Palmar face (-sx): cols 7..0 (8 verts, Little -> Index)
    # Wait: to make clean rounded sides & arch across the palm, each dorsal/palmar point gets arch offset!
    palm_rings = []
    for rz_idx, (z, ys, ysh, xd, xp) in enumerate(z_rows):
        dors = []
        palm = []
        for ci, yk in enumerate(y_knuck):
            u = ci / 7.0  # 0 = index side (-Y), 1 = pinky side (+Y)
            arch = math.sin(u * math.pi)  # 0 at edges, 1 in middle of hand!
            # Subtle anatomical metacarpal curve along knuckle row
            dz_arc = 0.0
            if rz_idx == 4:
                dz_arc = [0.004, 0.003, 0.001, 0.000, 0.001, 0.003, 0.006, 0.011][ci]
            y = yk * ys + ysh
            # Thumb heel (thenar pad) fullness on palm side near index edge (rows 1..2, ci=0..2)
            thenar = 0.005 * (1.0 - smoothstep(0.0, 0.45, u)) if rz_idx in (1, 2) else 0.0
            # Edge rounding so side of hand is smooth oval, NOT a sharp rectangle
            edge_k = 0.68 + 0.32 * arch
            x_d = ax + sx * (xd * edge_k)
            x_p = ax + sx * ((xp - thenar) * edge_k)
            dors.append(bm.verts.new((x_d, y, z + dz_arc)))
            palm.append(bm.verts.new((x_p, y, z + dz_arc)))
        # Closed 16-vert loop: dors[0..7] then palm[7..0]
        palm_rings.append(dors + list(reversed(palm)))

    # Track face colors in a dict keyed by BMFace so extrusions preserve exact colors!
    fcol = {}

    def make_face(verts, col):
        f = bm.faces.new(verts)
        fcol[f] = col
        return f

    # Stitch palm side walls (row r -> row r+1)
    # Note: verify outward normal winding! For sx=+1 (Left), dors is +X, palm is -X,
    # col 0..7 goes along +Y, row 0..4 goes along -Z.
    # On dorsum (+X), (+Y) x (-Z) = (-X) -> inward! So for sx=+1, reverse order!
    def stitch_ring(A, B, col_fn):
        n = len(A)
        for k in range(n):
            k1 = (k + 1) % n
            vs = (A[k1], A[k], B[k], B[k1]) if sx > 0 else (A[k], A[k1], B[k1], B[k])
            make_face(vs, col_fn(k))

    for r in range(len(palm_rings) - 1):
        def palm_side_col(k, r=r):
            # k in 0..6 is dorsum, k=7 is pinky edge, k in 8..14 is palm, k=15 is index/thumb edge
            if r == 0:
                return "ink_deep"  # sleek recessed wrist transition crease
            if 8 <= k <= 14:
                return "ink"       # matte dark tactile palm grip!
            return "graphite"      # smooth dark matte synth glove dorsum (like reference image!)
        stitch_ring(palm_rings[r], palm_rings[r + 1], palm_side_col)

    # Cap wrist top (row 0)
    r0 = palm_rings[0]
    w_cen = sum((v.co for v in r0), Vector()) / len(r0)
    w_pole = bm.verts.new(w_cen + Vector((0, 0, 0.008)))
    for k in range(len(r0)):
        k1 = (k + 1) % len(r0)
        vs = (r0[k], r0[k1], w_pole) if sx > 0 else (r0[k1], r0[k], w_pole)
        make_face(vs, "ink_deep")

    # Stitch inter-finger webbing bridges at bottom of palm (row 4):
    # In palm_rings[4]: dors[ci] is index `ci`, palm[ci] is index `15 - ci`.
    # Web spacers are between (1,2), (3,4), (5,6)!
    R4 = palm_rings[4]
    for w_ci in (1, 3, 5):
        v_d0, v_d1 = R4[w_ci], R4[w_ci + 1]
        v_p1, v_p0 = R4[15 - (w_ci + 1)], R4[15 - w_ci]
        # Slightly nudge web face gently down/inward for natural sloped inter-finger saddle!
        vs = (v_d0, v_d1, v_p1, v_p0) if sx > 0 else (v_d1, v_d0, v_p0, v_p1)
        make_face(vs, "graphite")

    # EXTRUDE EACH OF THE 4 FINGERS SEAMLESSLY DIRECTLY OUT OF ITS EXACT PALM MOUTH!
    # Each finger mouth has 4 verts: [d0, d1, p1, p0] -> split into an 8-vert octagonal loop
    # right at the finger base (by adding midpoints on the 4 edges -> smooth seamless 8-gon finger!)
    # Wait: even cleaner & 100% quad-pure (zero T-junctions!):
    # Extrude the 4-vert quad mouth directly along the 3 phalanges! Under Catmull-Clark Subsurf
    # (level 2 Hi-Res, level 1 Game-Ready!), a 4-sided quad tube subdivides into an 8-sided (game)
    # and 16-sided (hi-res) SILKY-SMOOTH ORGANIC ROUNDED FINGER WITH ZERO T-JUNCTIONS AND PERFECT WEBBING!!
    # YES!! That's classic Pixar/AAA Sub-D hand topology!!
    finger_cols = [(0, "Index"), (2, "Middle"), (4, "Ring"), (6, "Little")]
    for ci, fname in finger_cols:
        segs = f_segs[fname]
        # Base 4-vert loop at palm mouth (ordered: d0, d1, p1, p0)
        cur_loop = [R4[ci], R4[ci + 1], R4[15 - (ci + 1)], R4[15 - ci]]
        out_v = Vector((sx, 0.0, 0.0))

        # Extrude smoothly along all 3 phalanges with anatomical knuckle contours & sleek feminine taper!
        for s_idx, (p, q, d, w) in enumerate(segs):
            L = (q - p).length
            ov = (out_v - d * out_v.dot(d)).normalized()
            sv = d.cross(ov).normalized()
            # Ensure sv points along +Y (from index toward pinky) so loop orientation matches [d0, d1, p1, p0]!
            if sv.y < 0:
                sv = -sv
            w_f = w * 0.88  # slender feminine finger width
            # 3 rings per phalanx: proximal taper, mid shaft, joint knuckle contour (or tip dome!)
            if s_idx == 0:
                stations = [(0.20, 0.96, 0.86, "graphite"),
                            (0.65, 0.90, 0.82, "bone"),      # sleek glove-to-Bone colour split on mid proximal!
                            (1.00, 0.93, 0.85, "bone")]      # subtle PIP knuckle fullness
            elif s_idx == 1:
                stations = [(0.25, 0.86, 0.78, "bone"),
                            (0.70, 0.84, 0.76, "bone"),
                            (1.00, 0.85, 0.77, "bone")]      # subtle DIP knuckle fullness
            else:
                stations = [(0.35, 0.82, 0.74, "bone"),
                            (0.76, 0.76, 0.68, "bone"),
                            (0.95, 0.56, 0.50, "bone")]      # natural rounded athletic fingertip!

            for t, ws, hs, seg_col in stations:
                c = p + d * (L * t)
                # Quad loop corners matching [d0 (-Y, +out), d1 (+Y, +out), p1 (+Y, -out), p0 (-Y, -out)]
                # Slight radial inflation factor (1.18) compensates for Catmull-Clark volume shrink!
                rw, rh = w_f * ws * 1.15, w_f * hs * 1.15
                nxt = [
                    bm.verts.new(c - sv * rw + ov * rh),
                    bm.verts.new(c + sv * rw + ov * rh),
                    bm.verts.new(c + sv * rw - ov * rh),
                    bm.verts.new(c - sv * rw - ov * rh),
                ]
                for k in range(4):
                    k1 = (k + 1) % 4
                    vs = (cur_loop[k], cur_loop[k1], nxt[k1], nxt[k]) if sx > 0 else (cur_loop[k1], cur_loop[k], nxt[k], nxt[k1])
                    # k=0 is dorsum, k=2 is palm grip, k=1,3 are finger sides!
                    if seg_col == "bone":
                        # High-contrast Bone dorsal/sides + tactile Ink fingertip slit / subtle palm contrast!
                        if s_idx == 2 and t > 0.70 and k == 0:
                            fc = "ink_deep"  # sleek dark dorsal fingertip slit like reference image!
                        elif k == 2 and s_idx == 0:
                            fc = "ink"
                        else:
                            fc = "bone"
                    else:
                        fc = "ink" if k == 2 else "graphite"
                    make_face(vs, fc)
                cur_loop = nxt

        # Clean smooth fingertip quad cap
        p_end, q_end, d_end, w_end = segs[2]
        tip_vs = [bm.verts.new(v.co + d_end * 0.0025) for v in cur_loop]
        for k in range(4):
            k1 = (k + 1) % 4
            vs = (cur_loop[k], cur_loop[k1], tip_vs[k1], tip_vs[k]) if sx > 0 else (cur_loop[k1], cur_loop[k], tip_vs[k], tip_vs[k1])
            make_face(vs, "ink_deep" if k == 0 else "bone")
        cap_vs = list(tip_vs) if sx > 0 else list(reversed(tip_vs))
        make_face(cap_vs, "bone")

    # EXTRUDE THE THUMB SEAMLESSLY OUT OF THE FRONT-INDEX PALM SIDE WALL (rows 1..2, k=15)!
    # Delete the existing side face on k=15 between row 1 and row 2 so thumb extrudes directly out
    # of the palm -> Catmull-Clark Subsurf produces that GORGEOUS organic sweeping thumb webbing!!
    v_t0 = palm_rings[1][0]   # dors, upper
    v_t1 = palm_rings[2][0]   # dors, lower
    v_t2 = palm_rings[2][15]  # palm, lower
    v_t3 = palm_rings[1][15]  # palm, upper
    # Remove the original face bridging (v_t0, v_t1, v_t2, v_t3)
    target_set = {v_t0, v_t1, v_t2, v_t3}
    for f in list(bm.faces):
        if set(f.verts) == target_set:
            fcol.pop(f, None)
            bm.faces.remove(f)
            break

    # Extrude thumb smoothly along all 3 thumb bone segments!
    # Loop order around thumb mouth: [v_t0 (dors,up), v_t1 (dors,dn), v_t2 (palm,dn), v_t3 (palm,up)]
    t_loop = [v_t0, v_t1, v_t2, v_t3]
    for s_idx, (p, q, d, w) in enumerate(t_segs):
        L = (q - p).length
        ov = Vector((sx, 0.0, 0.0))
        ov = (ov - d * ov.dot(d)).normalized()
        up_v = ov.cross(d).normalized()
        if up_v.z < 0:
            up_v = -up_v
        w_t = w * 0.90
        if s_idx == 0:
            stations = [(0.55, 1.08, 1.00, "graphite"), (1.00, 0.95, 0.88, "graphite")]
        elif s_idx == 1:
            stations = [(0.40, 0.92, 0.85, "ink"), (1.00, 0.88, 0.82, "ink")]
        else:
            stations = [(0.40, 0.82, 0.74, accent_a), (0.85, 0.62, 0.56, accent_b), (1.00, 0.42, 0.36, "ink")]

        for t, ws, hs, seg_col in stations:
            c = p + d * (L * t)
            rw, rh = w_t * ws * 1.15, w_t * hs * 1.15
            nxt = [
                bm.verts.new(c + ov * rh + up_v * rw),  # dors, up
                bm.verts.new(c + ov * rh - up_v * rw),  # dors, dn
                bm.verts.new(c - ov * rh - up_v * rw),  # palm, dn
                bm.verts.new(c - ov * rh + up_v * rw),  # palm, up
            ]
            for k in range(4):
                k1 = (k + 1) % 4
                vs = (t_loop[k], t_loop[k1], nxt[k1], nxt[k]) if sx > 0 else (t_loop[k1], t_loop[k], nxt[k], nxt[k1])
                # Crisp speed-band accent strip strictly on the thumbtip dorsum (like reference image!)
                if s_idx == 2 and k == 0:
                    fc = seg_col
                elif s_idx == 2:
                    fc = "ink"
                else:
                    fc = seg_col
                make_face(vs, fc)
            t_loop = nxt

    cap_t = list(t_loop) if sx > 0 else list(reversed(t_loop))
    make_face(cap_t, "ink")

    # Build ordered face_colors matching bm.faces iteration order
    bm.faces.ensure_lookup_table()
    face_colors = [fcol.get(f, "graphite") for f in bm.faces]

    # SMOOTH CONTINUOUS BONE WEIGHTING across palm + every phalanx!
    # Distance-to-bone-capsule weighting guarantees silky-smooth knuckle & thumb-web bending!
    bone_caps = []
    # Palm core capsule
    bone_caps.append((hb, Vector((ax, 0.0, WRIST_Z)), Vector((ax, 0.0, KNUCKLE_Z + 0.012)), 0.036))
    for f in f_names:
        for i, (p, q, d, w) in enumerate(f_segs[f]):
            bone_caps.append((side + f + SEG[i], p, q, w * 0.9))
    for i, (p, q, d, w) in enumerate(t_segs):
        bone_caps.append((side + "Thumb" + ("Metacarpal", "Proximal", "Distal")[i], p, q, w * 0.95))

    def hand_weight(co: Vector):
        # Soft blend into LowerArm at the very top of wrist (> WRIST_Z-0.004)
        if co.z > WRIST_Z + 0.002:
            w_l = smoothstep(WRIST_Z - 0.006, WRIST_Z + 0.010, co.z)
            return {side + "LowerArm": w_l, hb: 1.0 - w_l}
        # Find closest bone capsules with sharp softmax falloff (clean per-finger isolation + smooth joints!)
        dists = []
        for bname, p, q, rad in bone_caps:
            ab = q - p
            t = max(0.0, min(1.0, (co - p).dot(ab) / max(1e-7, ab.length_squared)))
            closest = p + ab * t
            dist = (co - closest).length
            # Bias palm slightly when above knuckle line so palm stays crisp
            if bname == hb and co.z > KNUCKLE_Z + 0.006 and co.y > -0.028:
                dist *= 0.65
            dists.append((dist, bname))
        dists.sort(key=lambda x: x[0])
        d0 = dists[0][0]
        weights = {}
        for dist, bname in dists[:3]:
            w = math.exp(-((dist - d0) / 0.0085) ** 2)
            if w > 0.05:
                weights[bname] = w
        return weights

    # Stage 1 Hi-Res = Subsurf 2 (silky organic perfection!), Stage 2 Game = Subsurf 1 (crisp & light!)
    hand_hi, hand_lo = register_dual_part(grp, f"hand_unified_{side}", bm, face_colors,
                                          weight_fn=hand_weight, subsurf_hi=2, subsurf_game=1)

    # Add subtle flush embossed circular PIP knuckle grooves on the 4 fingers (matching reference!)
    for f in f_names:
        p1, q1, d1, w1 = f_segs[f][1]  # Intermediate phalanx
        mid = p1 + d1 * ((q1 - p1).length * 0.14)
        out_v = Vector((sx, 0.0, 0.0))
        out_v = (out_v - d1 * out_v.dot(d1)).normalized()
        add_smooth_arc(grp, f"pip_ring_{side}_{f}", w1 * 0.34, w1 * 0.48, 0.0014, 0, 360,
                       mid + out_v * (w1 * 0.72), (0, math.pi / 2, 0),
                       color="graphite", bone=side + f + "Intermediate",
                       segs_lo=6, subsurf_hi=2, subsurf_game=0)

    return hand_hi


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
            w_l = smoothstep(0.842, 0.868, co.z)
            return {la: w_l, hb: 1.0 - w_l}

    # Slender, graceful feminine athletic arm with flared forearm gauntlet & clean chamfered wrist cuff!
    def arm_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        delt = (1.0 + 0.10 * math.exp(-(((z - 1.352) / 0.052) ** 2))) if (ca * sx > 0.1) else 1.0
        bi = (1.0 + 0.06 * math.exp(-(((z - 1.245) / 0.065) ** 2))) if sa < 0 else 1.0
        return ca * rx * delt, sa * ry * bi

    delt_dz = lambda a: -0.020 * max(0.0, math.cos(a) * sx) + 0.014 * max(0.0, -math.cos(a) * sx)
    gaunt_dz = lambda a: 0.024 * (math.cos(a) * sx)  # sleek angled Vandal-inspired gauntlet flare!

    arm_hi, _ = build_ring_loft(grp, f"arm_sculpt_{side}", [
        {"c": (ax,              0.000, 0.850), "rx": 0.019, "ry": 0.026, "band": "ink_deep", "cap_color": "ink_deep"},
        {"c": (ax,              0.000, 0.858), "rx": 0.026, "ry": 0.030, "band": "graphite"},  # crisp chamfered wrist cuff lip!
        {"c": (ax,              0.000, 0.878), "rx": 0.028, "ry": 0.030, "band": "graphite"},  # sleek watch dock!
        *panel_gap((ax, 0.000, 0.903), 0.031, 0.033, accent, depth=0.942, half_h=0.0020),
        *panel_gap((ax, 0.000, 0.919), 0.035, 0.037, "bone", depth=0.950, half_h=0.0020),
        {"c": (ax,              0.000, 0.975), "rx": 0.041, "ry": 0.043, "band": "bone"},      # flared sculpted gauntlet!
        {"c": (ax,              0.000, 1.032), "rx": 0.042, "ry": 0.044, "dz_fn": gaunt_dz, "band": "graphite"},
        *panel_gap((ax, 0.000, 1.044), 0.039, 0.041, "ink", dz_fn=gaunt_dz, depth=0.946, half_h=0.0024),
        {"c": (ax,              0.000, 1.078), "rx": 0.034, "ry": 0.035, "band": "graphite"},
        *panel_gap((ax, 0.002, 1.100), 0.032, 0.034, "graphite", depth=0.942, half_h=0.0022),  # elbow joint gap!
        {"c": (ax,              0.000, 1.122), "rx": 0.034, "ry": 0.035, "band": "ink"},
        {"c": (ax,              0.000, 1.178), "rx": 0.036, "ry": 0.038, "band": "ink"},
        {"c": (ax,             -0.002, 1.248), "rx": 0.040, "ry": 0.043, "band": "ink"},
        *panel_gap((ax, 0.000, 1.318), 0.043, 0.045, "bone", dz_fn=delt_dz, depth=0.950, half_h=0.0024),
        {"c": (ax - sx * 0.004, 0.000, 1.356), "rx": 0.045, "ry": 0.047, "band": "bone"},
        {"c": (ax - sx * 0.020, 0.000, 1.388), "rx": 0.042, "ry": 0.044, "band": "graphite"},
        {"c": (ax - sx * 0.036, 0.000, 1.404), "rx": 0.030, "ry": 0.035, "band": "graphite", "cap_color": "graphite"},
    ], sides=9, profile_fn=arm_prof, weight_fn=arm_w, subsurf_hi=2, subsurf_game=1)

    # Sculpted Sleek Faceted Wrist Cuff Collar framing the watch & organic hand (like reference!)
    add_curved_overlay(grp, f"gauntlet_collar_{side}", arm_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((ax + sx * 0.06 * math.cos(u * 1.45),
                                            0.06 * math.sin(u * 1.45),
                                            0.922 + v * 0.104 + 0.014 * (1.0 - u * u))),
                       color_key="bone", bone=la, nu=5, nv=3,
                       offset=0.0014, thick=0.0032, subsurf_hi=2, subsurf_game=0)
    # Recessed longitudinal mechanical forearm channel + Drift accent on right arm
    add_curved_overlay(grp, f"fa_channel_{side}", arm_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((ax + sx * 0.07, u * 0.0042, 0.924 + v * 0.102)),
                       color_key="graphite", bone=la, nu=2, nv=4,
                       offset=0.0044, thick=0.0016, subsurf_hi=1, subsurf_game=0)
    if sx < 0:
        add_curved_overlay(grp, "fa_r_drift", arm_hi, (-1.0, 1.0), (0.0, 1.0),
                           lambda u, v: Vector((ax + sx * 0.07, -0.012 + u * 0.0045, 0.936 + v * 0.048)),
                           color_key="drift", bone=la, nu=2, nv=3,
                           offset=0.0045, thick=0.0016, subsurf_hi=1, subsurf_game=0)
    # Port Still / Starboard Redline shoulder pip
    add_curved_overlay(grp, f"sh_pip_{side}", arm_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((ax + sx * 0.08, u * 0.016, 1.356 + v * 0.011)),
                       color_key=accent, bone=ua, nu=3, nv=2,
                       offset=0.0008, thick=0.0020, subsurf_hi=1, subsurf_game=0)

    # Build the SEAMLESS CONTINUOUS ORGANIC SUB-D HAND!
    build_unified_hand(grp, side, sx)


# ======================================================================================
# 7. PRIORITY #2: FEMININE ATHLETIC LEGS + MULTI-PART SCULPTED TECHNICAL SNEAKERS!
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

    # Real feminine athletic leg sculpting:
    # - Fuller sculpted upper outer thigh/hip sweep tapering gracefully to slender sculpted knee
    # - Real asymmetric gastrocnemius calf curve (fuller higher outer, sleek lower inner) -> slender ankle!
    def leg_prof(a, rx, ry, z):
        ca, sa = math.cos(a), math.sin(a)
        out = ca * sx
        if z > 0.52:
            # Feminine outer hip/thigh sweep + smooth anterior quad curve!
            lat = (1.0 + 0.14 * math.exp(-(((z - 0.76) / 0.12) ** 2))) if out > 0.0 else 0.96
            quad = 1.08 if sa < 0 else 1.02
            return ca * rx * lat, sa * ry * quad
        # Asymmetric athletic calf muscle contour!
        outer_calf = math.exp(-(((z - 0.335) / 0.075) ** 2)) if out > 0 else 0.0
        inner_calf = math.exp(-(((z - 0.295) / 0.070) ** 2)) if out < 0 else 0.0
        back_calf = (1.0 + 0.20 * math.exp(-(((z - 0.315) / 0.080) ** 2))) if sa > 0.1 else 0.93
        return ca * rx * (1.0 + 0.10 * outer_calf + 0.07 * inner_calf), sa * ry * back_calf

    # High-cut athletic hip shorts seam + graceful knee-high sleeve rim!
    hip_dz = lambda a: 0.026 * (math.cos(a) * sx)
    knee_dz = lambda a: 0.024 * math.sin(a)

    # Notice subtle anatomical X-curve along the leg centerline (wider at upper thigh, gracefully aligned at knee/ankle!)
    leg_hi, _ = build_ring_loft(grp, f"leg_sculpt_{side}", [
        {"c": (lx,              0.002, 0.068), "rx": 0.030, "ry": 0.036, "band": "graphite", "cap_color": "graphite"},
        {"c": (lx,              0.003, 0.104), "rx": 0.029, "ry": 0.034, "band": accent},   # trim feminine ankle!
        *panel_gap((lx, 0.003, 0.118), 0.031, 0.036, "graphite", depth=0.946, half_h=0.0022),
        {"c": (lx,              0.006, 0.172), "rx": 0.034, "ry": 0.039, "band": "graphite"},
        {"c": (lx,              0.011, 0.248), "rx": 0.043, "ry": 0.048, "band": "graphite"},
        {"c": (lx,              0.013, 0.322), "rx": 0.049, "ry": 0.056, "band": "graphite"},  # sculpted calf peak
        {"c": (lx,              0.006, 0.392), "rx": 0.046, "ry": 0.052, "band": "graphite"},
        *panel_gap((lx, -0.002, 0.444), 0.044, 0.048, "ink", dz_fn=knee_dz, depth=0.946, half_h=0.0026),
        {"c": (lx,             -0.005, 0.472), "rx": 0.045, "ry": 0.049, "dz_fn": knee_dz, "band": "ink"},
        *panel_gap((lx, -0.005, 0.502), 0.047, 0.052, "bone", dz_fn=knee_dz, depth=0.948, half_h=0.0026),
        {"c": (lx + sx * 0.002, -0.006, 0.585), "rx": 0.056, "ry": 0.062, "band": "bone"},
        {"c": (lx + sx * 0.005, -0.006, 0.690), "rx": 0.068, "ry": 0.075, "band": "bone"},
        {"c": (lx + sx * 0.006, -0.002, 0.785), "rx": 0.076, "ry": 0.084, "band": "bone"},  # athletic feminine thigh!
        *panel_gap((lx + sx * 0.004, 0.004, 0.842), 0.074, 0.082, "ink", dz_fn=hip_dz, depth=0.950, half_h=0.0028),
        {"c": (lx + sx * 0.002,  0.006, 0.878), "rx": 0.070, "ry": 0.078, "band": "ink"},
        {"c": (lx,               0.008, 0.916), "rx": 0.056, "ry": 0.062, "band": "ink", "cap_color": "ink"},
    ], sides=9, profile_fn=leg_prof, weight_fn=leg_w, subsurf_hi=2, subsurf_game=1)

    # Sleek vertical recessed thigh seam accent + flush knee bezel ring
    add_curved_overlay(grp, f"thigh_seam_{side}", leg_hi, (-1.0, 1.0), (0.0, 1.0),
                       lambda u, v: Vector((lx + sx * 0.11, u * 0.0045, 0.530 + v * 0.295)),
                       color_key="graphite", bone=ul, nu=2, nv=4,
                       offset=0.0006, thick=0.0018, subsurf_hi=1, subsurf_game=0)
    add_smooth_arc(grp, f"knee_bezel_{side}", 0.010, 0.015, 0.0038, 0, 360,
                   (lx + sx * 0.045, -0.003, 0.472), (0, math.pi / 2, 0),
                   color=knee_accent, bone=None, segs_lo=8, subsurf_hi=2, subsurf_game=0)
    for o in (HIRES_PARTS[grp][-1], GAME_PARTS[grp][-1]):
        _apply_weights(o, weight_fn=lambda co: {ul: 0.5, ll: 0.5})

    # ==================================================================================
    # MULTI-PART SCULPTED TECHNICAL SNEAKERS (NO FLAT SLIPPERS! Real Vandal-tier kicks!)
    # ==================================================================================
    def shoe_w(co: Vector):
        w_toe = smoothstep(-0.076, -0.118, co.y)
        return {ts: w_toe, ft: 1.0 - w_toe}

    def shoe_loft(name, y_specs, sides=10, subsurf_hi=2, subsurf_game=1):
        bm = bmesh.new()
        loops = []
        for s in y_specs:
            y, cz, rx, rz, fb = s["y"], s["cz"], s["rx"], s["rz"], s.get("fb", 0.72)
            dy_fn = s.get("dy_fn", None)
            pts = []
            for k in range(sides):
                a = 2.0 * math.pi * k / sides
                ca, sa = math.cos(a), math.sin(a)
                px = math.copysign(abs(ca) ** 0.76, ca) * rx
                pz = (math.copysign(abs(sa) ** fb, sa) * rz * 0.74) if sa < 0 else (math.copysign(abs(sa) ** 0.86, sa) * rz)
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

    # 1. Sculpted High-Ankle Knit/Synth Bootie Collar & Forward Tongue Peak (rises cleanly around ankle!)
    tongue_dz = lambda a: 0.022 * max(0.0, -math.sin(a)) + 0.012 * max(0.0, math.sin(a))
    build_ring_loft(grp, f"shoe_bootie_{side}", [
        {"c": (lx, 0.002, 0.056), "rx": 0.044, "ry": 0.052, "band": "graphite", "cap_color": "graphite"},
        {"c": (lx, 0.000, 0.084), "rx": 0.039, "ry": 0.046, "dz_fn": tongue_dz, "band": "ink"},
        {"c": (lx, 0.002, 0.104), "rx": 0.035, "ry": 0.041, "dz_fn": tongue_dz, "band": "ink", "cap_color": "ink"},
    ], sides=10, bone=ft, subsurf_hi=2, subsurf_game=0)

    # 2. Sculpted Athletic Bone Sneaker Upper (taller, athletic instep — NOT flat!)
    toe_dy = lambda a: -0.014 * max(0.0, math.sin(a))
    upper_hi, _ = shoe_loft(f"sneaker_upper_{side}", [
        {"y":  0.064, "cz": 0.052, "rx": 0.032, "rz": 0.032, "band": "graphite"},
        {"y":  0.044, "cz": 0.062, "rx": 0.043, "rz": 0.042, "band": "bone"},
        {"y":  0.010, "cz": 0.072, "rx": 0.045, "rz": 0.045, "band": "bone"},
        {"y": -0.032, "cz": 0.060, "rx": 0.048, "rz": 0.038, "band": "bone"},
        {"y": -0.076, "cz": 0.048, "rx": 0.051, "rz": 0.030, "band": "bone"},
        {"y": -0.108, "cz": 0.042, "rx": 0.051, "rz": 0.026, "band": "bone"},
        {"y": -0.132, "cz": 0.037, "rx": 0.048, "rz": 0.023, "dy_fn": toe_dy, "band": "ink"},
        {"y": -0.162, "cz": 0.031, "rx": 0.040, "rz": 0.019, "band": "ink"},
        {"y": -0.180, "cz": 0.025, "rx": 0.024, "rz": 0.013, "band": "ink"},
    ], sides=8, subsurf_hi=2, subsurf_game=1)

    # 3. CHUNKY MULTI-PLANE SCULPTED GEOMETRIC MIDSOLE & OUTSOLE (Real Vandal-tier runner sole!)
    # Sculpted swept athletic heel cushioning block (tight beveled taper, zero boxy overhang!)
    add_sculpted_block(grp, f"sole_heel_pod_{side}", (0.094, 0.106, 0.035),
                       (lx, 0.032, 0.018), (0.06, 0, 0), "concrete",
                       bone=ft, bevel=0.008, bevel_segs=1, subsurf_hi=2, subsurf_game=0,
                       taper_y=(1.02, 0.80), taper_z=(1.06, 0.88))
    # Dark Ink heel traction tread base (grounded flat at Z=0.000!)
    add_sculpted_block(grp, f"sole_heel_tread_{side}", (0.098, 0.098, 0.013),
                       (lx, 0.028, 0.0065), (0, 0, 0), "ink",
                       bone=ft, bevel=0.004, bevel_segs=1, subsurf_hi=1, subsurf_game=0,
                       taper_y=(1.02, 0.84))
    # Sculpted dark carved arch bridge connecting heel seamlessly into forefoot (lifted 7mm off floor!)
    add_sculpted_block(grp, f"sole_arch_{side}", (0.076, 0.074, 0.024),
                       (lx, -0.026, 0.021), (-0.05, 0, 0), "graphite",
                       bone=ft, bevel=0.005, bevel_segs=1, subsurf_hi=1, subsurf_game=0)
    # Sleek tucked athletic forefoot propulsion midsole + crisp low-profile toe rocker (NOT bulbous!)
    shoe_loft(f"sole_forefoot_{side}", [
        {"y": -0.038, "cz": 0.020, "rx": 0.051, "rz": 0.021, "fb": 0.45, "band": "concrete"},
        {"y": -0.086, "cz": 0.016, "rx": 0.056, "rz": 0.019, "fb": 0.42, "band": "concrete"},
        {"y": -0.125, "cz": 0.015, "rx": 0.053, "rz": 0.017, "fb": 0.44, "band": "ink"},
        {"y": -0.158, "cz": 0.016, "rx": 0.043, "rz": 0.015, "fb": 0.48, "band": "ink"},
        {"y": -0.181, "cz": 0.020, "rx": 0.025, "rz": 0.011, "fb": 0.58, "band": "ink"},
    ], sides=12, subsurf_hi=2, subsurf_game=0)

    # 4. Molded Lateral Midfoot Exoskeleton Cage Wings + External Still/Redline Heel Stabilizer!
    for side_k in (1, -1):
        add_sculpted_block(grp, f"shoe_cage_{side}_{side_k}", (0.014, 0.072, 0.044),
                           (lx + side_k * 0.046, -0.034, 0.048), (0.34, side_k * 0.16, 0),
                           "graphite", bone=ft, bevel=0.004, bevel_segs=1, subsurf_hi=1, subsurf_game=0)
        add_sculpted_block(grp, f"sole_side_clip_{side}_{side_k}", (0.012, 0.042, 0.022),
                           (lx + side_k * 0.048, 0.024, 0.025), (0.12, 0, 0),
                           "ink", bone=ft, bevel=0.003, bevel_segs=1, subsurf_hi=1, subsurf_game=0)
    add_smooth_arc(grp, f"shoe_heel_cage_{side}", 0.039, 0.048, 0.026, 14, 166,
                   (lx, 0.030, 0.048), (0.08, 0, 0),
                   color=accent, bone=ft, segs_lo=8, subsurf_hi=2, subsurf_game=0)
    add_sculpted_block(grp, f"shoe_pulltab_{side}", (0.016, 0.013, 0.026),
                       (lx, 0.064, 0.090), (0.28, 0, 0), "graphite",
                       bone=ft, bevel=0.003, bevel_segs=1, subsurf_hi=1, subsurf_game=0)


# ======================================================================================
# 8. Build Stage 1 Hi-Res Sculpt -> Proof Renders -> Clean Stage 2 Game-Ready Export!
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

    # Render Hi-Res Sculpt proofs of the 3/4, close-up hand, and close-up sneakers!
    for o in game_raw_objs:
        o.hide_render = True
    shoot("hires_sculpt_3q.png",    (-2.2, -3.0, 1.15), (0, 0, 0.90), lens=72, res=(720, 1080))
    shoot("hires_sculpt_hand.png",  (0.50, -0.42, 0.90), (0.19, -0.01, 0.80), lens=85, res=(720, 720))
    shoot("hires_sculpt_shoes.png", (-0.62, -0.82, 0.24), (0.0, -0.04, 0.12), lens=75, res=(720, 540))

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

# Textures (COURIER_BAKE=<dir>): UV-unwrap the six game meshes into one atlas and bake the
# hi-res sculpt onto it (tools/blender/courier_bake.py). Unset, the build is unchanged.
if os.environ.get("COURIER_BAKE"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.dont_write_bytecode = True
    import courier_bake
    courier_bake.run(final_meshes, HIRES_PARTS, COLORS, WRIST_Z, os.environ["COURIER_BAKE"],
                     size=int(os.environ.get("COURIER_BAKE_SIZE", "2048")),
                     out_size=int(os.environ.get("COURIER_ATLAS_SIZE", "1024")))
for o in hires_objs:
    bpy.data.objects.remove(o, do_unlink=True)

final_tris = count_tris(final_meshes)
final_verts = sum(len(o.data.vertices) for o in final_meshes)
all_mats = set(m.name for o in final_meshes for m in o.data.materials if m)
print(f"FINAL COURIER.GLB: BONES={len(RIG.data.bones)} MESHES={len(final_meshes)} "
      f"MATS={len(all_mats)} ({sorted(all_mats)}) VERTS={final_verts:,} TRIS={final_tris:,} "
      f"(shrinkwrapped from {hires_tris:,} hi-res Sub-D sculpt)")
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
    export_texcoords=True,
    export_tangents=bool(os.environ.get("COURIER_BAKE")),
)
print("EXPORTED:", OUT_GLB)


# ======================================================================================
# 9. Render Final Game-Ready Turnarounds, Hero Close-Ups & Extreme-Pose Stress Test!
# ======================================================================================
if PREVIEW_DIR:
    shoot("turnaround_front.png",   (0.0, -4.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_side.png",    (-4.0, 0.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_back.png",    (0.0,  4.0, 0.90),  (0, 0, 0.90), ortho=True)
    shoot("turnaround_3q.png",      (-2.2, -3.0, 1.15), (0, 0, 0.90), ortho=False, lens=72)
    shoot("turnaround_3q_back.png", (2.2, 3.0, 1.22),   (0, 0, 0.95), ortho=False, lens=72)

    shoot("closeup_head_torso.png", (-0.80, -1.30, 1.44), (0, 0.0, 1.38), lens=80, res=(720, 720))
    shoot("closeup_hand_l.png",     (0.56, -0.44, 0.90),  (0.19, -0.01, 0.81), lens=82, res=(720, 720))
    shoot("closeup_shoes.png",      (-0.62, -0.82, 0.24), (0.0, -0.04, 0.12), lens=75, res=(720, 540))

    # Posed unobstructed first-person hand & gauntlet hero close-up (palm & curled fingers!)
    bpy.context.view_layer.objects.active = RIG
    bpy.ops.object.mode_set(mode="POSE")
    pb = RIG.pose.bones
    for b in pb:
        b.rotation_mode = "XYZ"
    pb["LeftUpperArm"].rotation_euler = (0.0, 0, -0.55)
    pb["LeftLowerArm"].rotation_euler = (0.0, 0.45, -1.10)
    for f in ("Index", "Middle", "Ring", "Little"):
        pb["Left" + f + "Proximal"].rotation_euler = (-0.28, 0, 0)
        pb["Left" + f + "Intermediate"].rotation_euler = (-0.36, 0, 0)
        pb["Left" + f + "Distal"].rotation_euler = (-0.20, 0, 0)
    pb["LeftThumbProximal"].rotation_euler = (0.0, 0.22, 0.15)
    bpy.context.view_layer.update()
    shoot("closeup_hand_posed.png", (0.58, -0.86, 1.16), (0.14, -0.34, 1.06), lens=78, res=(720, 720))
    for b in pb:
        b.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()

    # Extreme parkour sprint/slide stress test on FINAL game-ready mesh!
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
    # Also test natural relaxed finger curl on both hands!
    for s in ("Left", "Right"):
        for f in ("Index", "Middle", "Ring", "Little"):
            pb[s + f + "Proximal"].rotation_euler = (-0.45, 0, 0)
            pb[s + f + "Intermediate"].rotation_euler = (-0.55, 0, 0)
            pb[s + f + "Distal"].rotation_euler = (-0.35, 0, 0)
    bpy.context.view_layer.update()
    shoot("stress_pose_side.png", (-2.6, -1.6, 1.05), (0, 0, 0.85), lens=65, res=(720, 720))
    bpy.ops.object.mode_set(mode="OBJECT")
    print("PREVIEWS DONE:", PREVIEW_DIR)
