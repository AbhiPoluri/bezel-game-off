"""Courier V2 ("Calibre-X") — From-Scratch Exposed-Chassis Mechanical Builder Kit.

Built from scratch following the AnyMachine reference-first, part-by-part hard-surface
methodology (github.com/apekshik/anymachine, MIT — method only, zero vendored assets).

Key architectural shift vs Courier V1:
  - NO fat solid mannequin tube cores!
  - Open dark anodized structural truss spars & clevis forks (visible negative space & inner guts).
  - Multi-disc coaxial rotary joint drums with real 3D hex-bolt circles & contrasting Bone outer caps.
  - Real 2-stage hydraulic actuators (matte-black cylinder barrel + bright chrome steel piston rod
    anchored on pivoted clevis brackets with pins).
  - Routed flexible cable/hose bundles held by rectangular bracket clamps.
  - Segmented, gapped, corner-bolted curved Bone aerodynamic half-shell fairings wrapping only
    the outer contour so internal mechanics stay unmistakably visible from every angle.
"""
import math
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler


# ======================================================================================
# 1. Palette (Bezel Design System + High-Contrast Mechanical Material Values)
# ======================================================================================
def hex_to_linear(h: str):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in srgb)


COLORS = {
    "ink_deep":  hex_to_linear("#08090d"),  # deep recessed grooves, louvers, fingertip slits
    "ink":       hex_to_linear("#13151c"),  # matte anodized black structural frame, clevis yokes, cylinders, hoses
    "graphite":  hex_to_linear("#262b36"),  # dark machined rotary discs, knuckle barrels, exoskeleton cages
    "gunmetal":  hex_to_linear("#525866"),  # machined steel brackets, pivot pins, hex bolts
    "concrete":  hex_to_linear("#9096a2"),  # secondary light-alloy trim, sneaker propulsion midsole
    "chrome":    hex_to_linear("#cdd3de"),  # gleaming steel hydraulic piston rods & actuator shafts!
    "bone":      hex_to_linear("#e7e5df"),  # primary satin warm-white bolted aerodynamic fairing shells!
    "still":     hex_to_linear("#7ee8dc"),  # Bezel Band 1 (Port / Left accent)
    "drift":     hex_to_linear("#ffd21f"),  # Bezel Band 2
    "rush":      hex_to_linear("#8f55ff"),  # Bezel Band 3
    "redline":   hex_to_linear("#e01a2b"),  # Bezel Band 4 (Starboard / Right accent)
}


# ======================================================================================
# 2. Exact 48-Bone Mannequin Skeleton Contract (100% Retarget-Free with CourierRig)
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


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def ortho_basis(z_dir: Vector):
    z = z_dir.normalized()
    ref = Vector((0, 0, 1)) if abs(z.z) < 0.92 else Vector((1, 0, 0))
    x = ref.cross(z).normalized()
    y = z.cross(x).normalized()
    return x, y, z


# ======================================================================================
# 3. Build Context & Dual-Geometry Registry (Hi-Res Sculpt -> Game-Ready Remesh)
# ======================================================================================
class BuildCtx:
    def __init__(self):
        self.mat_shell, self.mat_visor = self._make_materials()
        self.rig = self._build_armature()
        self.groups = ("head", "body", "arm_l", "arm_r", "leg_l", "leg_r")
        self.hires = {g: [] for g in self.groups}
        self.game = {g: [] for g in self.groups}
        self.parts_log = []

    @staticmethod
    def _make_materials():
        m_shell = bpy.data.materials.new("courier_shell")
        m_shell.use_nodes = True
        nt = m_shell.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        vcol = nt.nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Col"
        nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.36
        bsdf.inputs["Metallic"].default_value = 0.14
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.15
            bsdf.inputs["Coat Roughness"].default_value = 0.24

        m_visor = bpy.data.materials.new("courier_visor")
        m_visor.use_nodes = True
        bsdf_v = m_visor.node_tree.nodes["Principled BSDF"]
        bsdf_v.inputs["Base Color"].default_value = (*hex_to_linear("#05060b"), 1.0)
        bsdf_v.inputs["Roughness"].default_value = 0.04
        bsdf_v.inputs["Metallic"].default_value = 0.35
        return m_shell, m_visor

    @staticmethod
    def _build_armature():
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

            place(side + "UpperLeg", (sx * LEG_X, 0, 0.88),     (sx * LEG_X, 0, 0.47),      FRONT, "Hips")
            place(side + "LowerLeg", (sx * LEG_X, 0, 0.47),     (sx * LEG_X, 0, 0.085),     FRONT, side + "UpperLeg")
            place(side + "Foot",     (sx * LEG_X, 0, 0.085),    (sx * LEG_X, -0.10, 0.03),  UP,    side + "LowerLeg")
            place(side + "Toes",     (sx * LEG_X, -0.10, 0.03), (sx * LEG_X, -0.175, 0.03), UP,    side + "Foot")

        bpy.ops.object.mode_set(mode="OBJECT")
        return rig

    @staticmethod
    def apply_weights(obj, weight_fn=None, bone=None):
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

    @staticmethod
    def _paint_faces(me, face_colors):
        col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
        for p, ckey in zip(me.polygons, face_colors):
            rgba = (1.0, 1.0, 1.0, 1.0) if ckey == "_VISOR_" else (*COLORS[ckey], 1.0)
            for li in p.loop_indices:
                col_attr.data[li].color = rgba

    @staticmethod
    def _tri_count(obj):
        return sum(len(p.vertices) - 2 for p in obj.data.polygons)

    def register_part(self, group, name, bm_base, face_colors, weight_fn=None, bone=None,
                      mat=None, subsurf_hi=2, subsurf_game=0, hi_bevel=0.0, smooth=True,
                      bake_only=False, bm_game=None, face_colors_game=None):
        bmesh.ops.recalc_face_normals(bm_base, faces=bm_base.faces)
        if bm_game is not None:
            bmesh.ops.recalc_face_normals(bm_game, faces=bm_game.faces)
        use_mat = mat if mat is not None else self.mat_shell

        def build_variant(suffix, bm_src, fcols, sub_lvl, do_bev, hi_ref=None):
            me = bpy.data.meshes.new(f"{name}_{suffix}")
            bm_src.to_mesh(me)
            me.materials.append(use_mat)
            for p in me.polygons:
                p.use_smooth = smooth
            self._paint_faces(me, fcols)
            obj = bpy.data.objects.new(f"{name}_{suffix}", me)
            bpy.context.collection.objects.link(obj)

            if (do_bev and hi_bevel > 0.0) or sub_lvl > 0:
                bpy.context.view_layer.objects.active = obj
                if do_bev and hi_bevel > 0.0:
                    bv = obj.modifiers.new("Bev", "BEVEL")
                    bv.width = hi_bevel
                    bv.segments = 2
                    bv.limit_method = "ANGLE"
                    bv.angle_limit = math.radians(38)
                    bpy.ops.object.modifier_apply(modifier="Bev")
                if sub_lvl > 0:
                    sm = obj.modifiers.new("Subsurf", "SUBSURF")
                    sm.levels = sub_lvl
                    sm.render_levels = sub_lvl
                    sm.boundary_smooth = "ALL"
                    bpy.ops.object.modifier_apply(modifier="Subsurf")
                if hi_ref is not None and sub_lvl > 0:
                    sw = obj.modifiers.new("ShrinkHi", "SHRINKWRAP")
                    sw.target = hi_ref
                    sw.wrap_method = "NEAREST_SURFACEPOINT"
                    sw.offset = 0.0
                    bpy.ops.object.modifier_apply(modifier="ShrinkHi")
                for p in obj.data.polygons:
                    p.use_smooth = smooth

            self.apply_weights(obj, weight_fn, bone)
            return obj

        obj_hi = build_variant("hi", bm_base, face_colors, subsurf_hi, do_bev=(hi_bevel > 0.0), hi_ref=None)
        self.hires[group].append(obj_hi)
        hi_t = self._tri_count(obj_hi)

        if bake_only:
            bm_base.free()
            if bm_game is not None:
                bm_game.free()
            self.parts_log.append((name, group, True, hi_t, 0))
            return obj_hi, None

        g_bm = bm_game if bm_game is not None else bm_base
        g_fc = face_colors_game if face_colors_game is not None else face_colors
        obj_game = build_variant("lo", g_bm, g_fc, subsurf_game, do_bev=False, hi_ref=obj_hi)
        bm_base.free()
        if bm_game is not None:
            bm_game.free()
        self.game[group].append(obj_game)
        self.parts_log.append((name, group, False, hi_t, self._tri_count(obj_game)))
        return obj_hi, obj_game

    # ----------------------------------------------------------------------------------
    # Low-Level Mechanical Primitives (Dual Hi-Res Beveled vs Clean Low-Poly Game Mesh!)
    # ----------------------------------------------------------------------------------
    def build_box(self, group, name, size, loc, rot=(0, 0, 0), color="ink",
                  weight_fn=None, bone=None, bevel=0.0018, bevel_segs=1,
                  taper_y=(1.0, 1.0), taper_z=(1.0, 1.0), subsurf_hi=1, subsurf_game=0,
                  smooth=False, bake_only=False):
        M = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()

        def mk(do_bev):
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts:
                ty = taper_y[1] if v.co.y > 0 else taper_y[0]
                tz = taper_z[1] if v.co.z > 0 else taper_z[0]
                v.co.x *= size[0] * ty * tz
                v.co.y *= size[1] * tz
                v.co.z *= size[2]
            if do_bev and bevel > 0.0:
                bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * 0.35),
                                segments=bevel_segs, affect="EDGES", clamp_overlap=True, profile=0.55)
            bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
            return bm

        bm_hi = mk(True)
        # Keep bevel on game mesh only for large visible hero blocks (> 25 mm), skip on tiny pins!
        bm_lo = mk(min(size) > 0.015) if not bake_only else None
        return self.register_part(group, name, bm_hi, [color] * len(bm_hi.faces),
                                  weight_fn=weight_fn, bone=bone,
                                  subsurf_hi=subsurf_hi, subsurf_game=subsurf_game,
                                  smooth=smooth, bake_only=bake_only,
                                  bm_game=bm_lo, face_colors_game=([color] * len(bm_lo.faces)) if bm_lo else None)

    def build_strut(self, group, name, p0, p1, wx, wy, color="ink",
                    weight_fn=None, bone=None, bevel=0.0014, bake_only=False):
        """Machined rectangular structural chassis rail / truss spar from p0 to p1."""
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        L = d.length
        if L < 1e-5:
            return None, None
        x_ax, y_ax, z_ax = ortho_basis(d)
        mid = 0.5 * (v0 + v1)
        rot_m = Matrix((
            (x_ax.x, y_ax.x, z_ax.x, mid.x),
            (x_ax.y, y_ax.y, z_ax.y, mid.y),
            (x_ax.z, y_ax.z, z_ax.z, mid.z),
            (0, 0, 0, 1),
        ))

        def mk(do_bev):
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts:
                v.co = Vector((v.co.x * wx, v.co.y * wy, v.co.z * L))
            if do_bev and bevel > 0.0:
                bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(wx, wy) * 0.32),
                                segments=1, affect="EDGES", clamp_overlap=True, profile=0.55)
            bmesh.ops.transform(bm, matrix=rot_m, verts=bm.verts)
            return bm

        bm_hi = mk(True)
        bm_lo = mk(False) if not bake_only else None
        return self.register_part(group, name, bm_hi, [color] * len(bm_hi.faces),
                                  weight_fn=weight_fn, bone=bone,
                                  subsurf_hi=0, subsurf_game=0, smooth=False, bake_only=bake_only,
                                  bm_game=bm_lo, face_colors_game=([color] * len(bm_lo.faces)) if bm_lo else None)

    def build_cyl(self, group, name, p0, p1, r0, r1=None, color="graphite",
                  weight_fn=None, bone=None, segs=12, bevel=0.0012,
                  subsurf_hi=1, subsurf_game=0, smooth=True, bake_only=False):
        """Machined cylinder / lathe barrel (high-seg beveled hi-res -> lean clean game mesh!)."""
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        L = d.length
        if L < 1e-5:
            return None, None
        if r1 is None:
            r1 = r0
        x_ax, y_ax, z_ax = ortho_basis(d)
        mid = 0.5 * (v0 + v1)
        rot_m = Matrix((
            (x_ax.x, y_ax.x, z_ax.x, mid.x),
            (x_ax.y, y_ax.y, z_ax.y, mid.y),
            (x_ax.z, y_ax.z, z_ax.z, mid.z),
            (0, 0, 0, 1),
        ))

        def mk(s_n, do_bev):
            bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=s_n,
                                  radius1=r0, radius2=r1, depth=L)
            if do_bev and bevel > 0.0:
                bmesh.ops.bevel(bm, geom=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-5],
                                offset=min(bevel, min(r0, r1, L * 0.4) * 0.4),
                                segments=1, affect="EDGES", clamp_overlap=True, profile=0.55)
            bmesh.ops.transform(bm, matrix=rot_m, verts=bm.verts)
            return bm

        # Hi-res gets crisp beveled geometry; game mesh keeps round drums (>= 10mm) smooth at 12 segs, tiny pins at 6!
        s_lo = max(6, min(segs, 12 if max(r0, r1) > 0.009 else 6))
        bm_hi = mk(max(segs, 12), True)
        bm_lo = mk(s_lo, False) if not bake_only else None
        return self.register_part(group, name, bm_hi, [color] * len(bm_hi.faces),
                                  weight_fn=weight_fn, bone=bone,
                                  subsurf_hi=0, subsurf_game=0,
                                  smooth=smooth, bake_only=bake_only,
                                  bm_game=bm_lo, face_colors_game=([color] * len(bm_lo.faces)) if bm_lo else None)

    def build_hex_bolt(self, group, name, center, normal, radius=0.0024, height=0.0020,
                       color="gunmetal", weight_fn=None, bone=None, bake_only=False):
        """Crisp 6-sided machined hex bolt head (visible specular catch; tiny bolts < 1.8mm bake-only!)."""
        c = Vector(center)
        n = Vector(normal).normalized()
        return self.build_cyl(group, name, c - n * (height * 0.2), c + n * height,
                              radius, radius * 0.94, color=color,
                              weight_fn=weight_fn, bone=bone, segs=6,
                              bevel=radius * 0.16, subsurf_hi=0, subsurf_game=0,
                              smooth=False, bake_only=bake_only)

    def build_arc(self, group, name, r_in, r_out, thick, a0_deg, a1_deg, loc, rot,
                  color, bone=None, weight_fn=None, segs_lo=12, subsurf_hi=2, subsurf_game=0,
                  bake_only=False):
        bm = bmesh.new()
        a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
        hz = thick * 0.5
        rm = 0.5 * (r_in + r_out)
        dr = 0.5 * (r_out - r_in)
        cross_n = 4 if segs_lo <= 8 else 6
        rings = []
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
        return self.register_part(group, name, bm, face_colors, weight_fn=weight_fn, bone=bone,
                                  subsurf_hi=subsurf_hi, subsurf_game=subsurf_game, bake_only=bake_only)

    # ----------------------------------------------------------------------------------
    # HERO STILT MECHANISM #1: Coaxial Multi-Disc Bolted Rotary Joint Drum + Clevis Forks!
    # Directly inspired by the AnyMachine Stilt close-up knee render!
    # ----------------------------------------------------------------------------------
    def build_stilt_joint_drum(self, group, name, center, axis_vec, r_drum, width,
                               cap_side=1, accent_color=None, n_bolts=8,
                               weight_fn=None, bone=None, add_clevis=True,
                               clevis_up_dir=None, clevis_dn_dir=None):
        """Real multi-piece coaxial rotary joint mechanism:
          - 3 stacked dark anodized brake/bearing discs separated by recessed grooves
          - Real 3D visible circular hex-bolt flange rings on BOTH faces
          - Contrasting satin Bone/White bolted outer hub cap (signature Stilt look!)
          - Optional Bezel speed-band accent ring recessed inside the hub
          - Optional upper & lower matte-black machined clevis fork yokes!
        """
        c = Vector(center)
        ax = Vector(axis_vec).normalized()  # typically (+X) or (-X)
        u_ax, v_ax, _ = ortho_basis(ax)
        hw = width * 0.5

        # 1. Central stacked dark rotary drum (3 grooved bearing discs!)
        # Center disc + twin outer flange discs with dark recesses between them
        self.build_cyl(group, f"{name}_core", c - ax * hw, c + ax * hw,
                       r_drum * 0.84, r_drum * 0.84, color="ink_deep",
                       weight_fn=weight_fn, bone=bone, segs=16, bevel=0.0008, subsurf_hi=1)
        for frac, rad, col in (
            (-0.76, r_drum * 1.00, "ink"),
            (-0.26, r_drum * 0.94, "graphite"),
            ( 0.26, r_drum * 0.94, "graphite"),
            ( 0.76, r_drum * 1.00, "ink"),
        ):
            dc = c + ax * (hw * frac)
            dt = width * 0.14
            self.build_cyl(group, f"{name}_disc_{int((frac+1)*10)}",
                           dc - ax * (dt * 0.5), dc + ax * (dt * 0.5),
                           rad, rad, color=col, weight_fn=weight_fn, bone=bone,
                           segs=16, bevel=0.0010, subsurf_hi=1)

        # 2. Inner side (-cap_side): Exposed Dark Bolted Bearing Hub + Chrome Center Axle Pin!
        in_dir = -ax * cap_side
        in_face = c + in_dir * (hw * 0.96)
        self.build_cyl(group, f"{name}_in_flange", in_face, in_face + in_dir * (width * 0.14),
                       r_drum * 0.76, r_drum * 0.74, color="ink",
                       weight_fn=weight_fn, bone=bone, segs=14, bevel=0.0010, subsurf_hi=1)
        self.build_cyl(group, f"{name}_in_axle", in_face + in_dir * (width * 0.10),
                       in_face + in_dir * (width * 0.22),
                       r_drum * 0.26, r_drum * 0.24, color="chrome",
                       weight_fn=weight_fn, bone=bone, segs=10, bevel=0.0008, subsurf_hi=1)
        for k in range(n_bolts):
            a = 2.0 * math.pi * k / n_bolts
            bp = in_face + in_dir * (width * 0.13) + (u_ax * math.cos(a) + v_ax * math.sin(a)) * (r_drum * 0.56)
            self.build_hex_bolt(group, f"{name}_in_bolt_{k}", bp, in_dir,
                                radius=r_drum * 0.072, height=r_drum * 0.060,
                                color="gunmetal", weight_fn=weight_fn, bone=bone, bake_only=False)

        # 3. Outer side (+cap_side): CONTRASTING BONE/WHITE BOLTED HUB CAP + BEZEL ACCENT!
        out_dir = ax * cap_side
        out_face = c + out_dir * (hw * 0.96)
        # Outer dark bolt ring peeking behind the white cap
        for k in range(n_bolts):
            a = 2.0 * math.pi * k / n_bolts
            bp = out_face + out_dir * (width * 0.03) + (u_ax * math.cos(a) + v_ax * math.sin(a)) * (r_drum * 0.88)
            self.build_hex_bolt(group, f"{name}_flange_bolt_{k}", bp, out_dir,
                                radius=r_drum * 0.068, height=r_drum * 0.065,
                                color="gunmetal", weight_fn=weight_fn, bone=bone, bake_only=False)
        # Contrasting satin Bone outer flange ring + recessed stepped white dome cap!
        self.build_cyl(group, f"{name}_white_flange",
                       out_face + out_dir * (width * 0.04), out_face + out_dir * (width * 0.16),
                       r_drum * 0.82, r_drum * 0.78, color="bone",
                       weight_fn=weight_fn, bone=bone, segs=16, bevel=0.0012, subsurf_hi=1)
        self.build_cyl(group, f"{name}_white_recess",
                       out_face + out_dir * (width * 0.15), out_face + out_dir * (width * 0.21),
                       r_drum * 0.60, r_drum * 0.58, color="graphite",
                       weight_fn=weight_fn, bone=bone, segs=14, bevel=0.0008, subsurf_hi=1)
        self.build_cyl(group, f"{name}_white_dome",
                       out_face + out_dir * (width * 0.19), out_face + out_dir * (width * 0.28),
                       r_drum * 0.52, r_drum * 0.44, color="bone",
                       weight_fn=weight_fn, bone=bone, segs=14, bevel=0.0014, subsurf_hi=1)
        # 6 tiny visible metallic bolts on the white outer flange (straight from the Stilt photo!)
        for k in range(6):
            a = 2.0 * math.pi * k / 6
            bp = out_face + out_dir * (width * 0.15) + (u_ax * math.cos(a) + v_ax * math.sin(a)) * (r_drum * 0.70)
            self.build_hex_bolt(group, f"{name}_cap_bolt_{k}", bp, out_dir,
                                radius=r_drum * 0.055, height=r_drum * 0.045,
                                color="gunmetal", weight_fn=weight_fn, bone=bone, bake_only=False)
        # Optional Bezel speed-band glow accent ring seated inside the outer cap recess!
        if accent_color is not None:
            rot_y = math.pi / 2 if out_dir.x > 0 else -math.pi / 2
            self.build_arc(group, f"{name}_bezel_glow", r_drum * 0.53, r_drum * 0.62, width * 0.08,
                           0, 360, out_face + out_dir * (width * 0.20), (0, rot_y, 0),
                           color=accent_color, weight_fn=weight_fn, bone=bone, segs_lo=10, subsurf_hi=2)

        # 4. Structural Clevis Fork Yokes straddling the drum above & below!
        if add_clevis:
            up_d = Vector(clevis_up_dir).normalized() if clevis_up_dir else Vector((0, 0, 1))
            dn_d = Vector(clevis_dn_dir).normalized() if clevis_dn_dir else Vector((0, 0, -1))
            for lbl, dvec in (("up", up_d), ("dn", dn_d)):
                for s_f in (-1, 1):
                    p_a = c + ax * (s_f * hw * 0.54) + dvec * (r_drum * 0.45)
                    p_b = c + ax * (s_f * hw * 0.54) + dvec * (r_drum * 1.48)
                    self.build_strut(group, f"{name}_yoke_{lbl}_{s_f}", p_a, p_b,
                                     width * 0.22, r_drum * 0.62, color="ink",
                                     weight_fn=weight_fn, bone=bone, bevel=0.0014)

    # ----------------------------------------------------------------------------------
    # HERO STILT MECHANISM #2: 2-Stage Chrome/Black Hydraulic Piston + Pivoted Clevis Lugs!
    # ----------------------------------------------------------------------------------
    def build_hydraulic_piston(self, group, name, p_base, p_tip, r_cyl,
                               cyl_color="ink", rod_color="chrome",
                               weight_fn=None, bone=None, pin_axis=(1, 0, 0),
                               cyl_frac=0.56, segs=8):
        """Real 2-stage hydraulic actuator:
          - Pivoted dark clevis lug + silver steel pivot pin at p_base and p_tip
          - Matte black anodized cylinder barrel (0.06..cyl_frac) with machined gland collar
          - Bright gleaming CHROME steel piston rod (cyl_frac..0.95)!
        """
        v0, v1 = Vector(p_base), Vector(p_tip)
        d = v1 - v0
        L = d.length
        if L < 1e-4:
            return
        dn = d.normalized()
        pa = Vector(pin_axis).normalized()
        r_rod = r_cyl * 0.58

        # End clevis eyes & bright pivot pins at both anchor points
        for lbl, pt in (("base", v0), ("tip", v1)):
            self.build_cyl(group, f"{name}_eye_{lbl}",
                           pt - pa * (r_cyl * 1.15), pt + pa * (r_cyl * 1.15),
                           r_cyl * 1.25, r_cyl * 1.25, color="ink",
                           weight_fn=weight_fn, bone=bone, segs=8, bevel=0.0006, subsurf_hi=1)
            self.build_cyl(group, f"{name}_pin_{lbl}",
                           pt - pa * (r_cyl * 1.45), pt + pa * (r_cyl * 1.45),
                           r_cyl * 0.62, r_cyl * 0.62, color="chrome",
                           weight_fn=weight_fn, bone=bone, segs=8, bevel=0.0004, subsurf_hi=1)

        # Matte black anodized outer cylinder barrel + stepped machined end-gland nut!
        p_c0 = v0 + dn * (r_cyl * 0.9)
        p_c1 = v0 + d * cyl_frac
        self.build_cyl(group, f"{name}_barrel", p_c0, p_c1, r_cyl, r_cyl, color=cyl_color,
                       weight_fn=weight_fn, bone=bone, segs=segs, bevel=0.0008, subsurf_hi=1)
        self.build_cyl(group, f"{name}_gland",
                       p_c1 - dn * (r_cyl * 0.9), p_c1 + dn * (r_cyl * 0.55),
                       r_cyl * 1.24, r_cyl * 1.18, color="graphite",
                       weight_fn=weight_fn, bone=bone, segs=segs, bevel=0.0006, subsurf_hi=1)

        # Gleaming CHROME steel piston rod sliding out to p_tip!
        p_r1 = v1 - dn * (r_cyl * 0.85)
        self.build_cyl(group, f"{name}_rod", p_c1, p_r1, r_rod, r_rod, color=rod_color,
                       weight_fn=weight_fn, bone=bone, segs=segs, bevel=0.0004, subsurf_hi=1)

    # ----------------------------------------------------------------------------------
    # HERO STILT MECHANISM #3: Flexible Hydraulic Cable / Hose with Bracket Clamps!
    # ----------------------------------------------------------------------------------
    def build_cable(self, group, name, pts, radius=0.0022, color="ink",
                    weight_fn=None, bone=None, segs=6, add_clamps=True):
        """Smooth swept hydraulic hose / braided cable through control points + clamp brackets."""
        vs = [Vector(p) for p in pts]
        bm = bmesh.new()
        rings = []
        for i, p in enumerate(vs):
            if i == 0:
                tang = (vs[1] - vs[0]).normalized()
            elif i == len(vs) - 1:
                tang = (vs[-1] - vs[-2]).normalized()
            else:
                tang = (vs[i + 1] - vs[i - 1]).normalized()
            x_ax, y_ax, _ = ortho_basis(tang)
            ring = []
            for k in range(segs):
                a = 2.0 * math.pi * k / segs
                ring.append(bm.verts.new(p + (x_ax * math.cos(a) + y_ax * math.sin(a)) * radius))
            rings.append(ring)
        face_colors = []
        for A, B in zip(rings, rings[1:]):
            for k in range(segs):
                k1 = (k + 1) % segs
                bm.faces.new((A[k], A[k1], B[k1], B[k]))
                face_colors.append(color)
        bm.faces.new(list(reversed(rings[0]))); face_colors.append(color)
        bm.faces.new(rings[-1]); face_colors.append(color)
        self.register_part(group, name, bm, face_colors, weight_fn=weight_fn, bone=bone,
                           subsurf_hi=1, subsurf_game=0, smooth=True)
        if add_clamps and len(vs) >= 3:
            for ci in range(1, len(vs) - 1):
                tang = (vs[ci + 1] - vs[ci - 1]).normalized()
                self.build_cyl(group, f"{name}_clamp_{ci}",
                               vs[ci] - tang * (radius * 1.4), vs[ci] + tang * (radius * 1.4),
                               radius * 1.75, radius * 1.75, color="gunmetal",
                               weight_fn=weight_fn, bone=bone, segs=6, bevel=0.0003, subsurf_hi=0)

    # ----------------------------------------------------------------------------------
    # HERO STILT MECHANISM #4: Curved Bolted Aerodynamic Half-Shell Fairing Plate!
    # Wraps ONLY the outer arc (leaving sides/rear WIDE OPEN to see the inner mechanics!)
    # ----------------------------------------------------------------------------------
    def build_curved_fairing(self, group, name, ring_specs, a0_deg, a1_deg, thick=0.0038,
                             color="bone", inner_color="graphite", weight_fn=None, bone=None,
                             nu=8, add_bolts=True, bolt_r=0.0020, add_louvers=False,
                             subsurf_hi=2, subsurf_game=0):
        """Build a silky doubly-curved, thickened aerodynamic composite half-shell fairing
        directly from parametric ring specs (NO shrinkwrap distortion!) with:
          - Open wrap arc [a0_deg..a1_deg] so internal structural mechanics stay exposed!
          - Distinct inner dark backing face + satin Bone outer face + crisp chamfered rim!
          - Real 3D visible corner hex-bolts seated neatly near the plate edges!
          - Optional crisp dark horizontal vent louver bars!
        """
        a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
        bm = bmesh.new()
        outer_grid, inner_grid = [], []
        face_colors = []

        # Track outer surface points & normals for exact corner bolt placement!
        surf_pts = []
        surf_nrms = []

        for r in ring_specs:
            cx, cy, cz = r["c"]
            rx, ry = r["rx"], r["ry"]
            dz_fn = r.get("dz_fn", None)
            o_row, i_row = [], []
            p_row, n_row = [], []
            for iu in range(nu + 1):
                u = iu / nu
                a = a0 + (a1 - a0) * u
                ca, sa = math.cos(a), math.sin(a)
                # Subtle organic superellipse rounding
                ox = cx + ca * rx
                oy = cy + sa * ry
                oz = cz + (dz_fn(u) if dz_fn else 0.0)
                nrm = Vector((ca / max(1e-4, rx), sa / max(1e-4, ry), 0.0)).normalized()
                po = Vector((ox, oy, oz))
                pi = po - nrm * thick
                o_row.append(bm.verts.new(po))
                i_row.append(bm.verts.new(pi))
                p_row.append(po)
                n_row.append(nrm)
            outer_grid.append(o_row)
            inner_grid.append(i_row)
            surf_pts.append(p_row)
            surf_nrms.append(n_row)

        nv = len(ring_specs) - 1
        # Outer & inner faces
        for iv in range(nv):
            for iu in range(nu):
                bm.faces.new((outer_grid[iv][iu], outer_grid[iv][iu + 1],
                              outer_grid[iv + 1][iu + 1], outer_grid[iv + 1][iu]))
                face_colors.append(color)
                bm.faces.new((inner_grid[iv][iu + 1], inner_grid[iv][iu],
                              inner_grid[iv + 1][iu], inner_grid[iv + 1][iu + 1]))
                face_colors.append(inner_color)
        # Side & top/bottom rim walls
        for iv in range(nv):
            bm.faces.new((inner_grid[iv][0], outer_grid[iv][0], outer_grid[iv + 1][0], inner_grid[iv + 1][0]))
            face_colors.append(color)
            bm.faces.new((outer_grid[iv][nu], inner_grid[iv][nu], inner_grid[iv + 1][nu], outer_grid[iv + 1][nu]))
            face_colors.append(color)
        for iu in range(nu):
            bm.faces.new((outer_grid[0][iu + 1], outer_grid[0][iu], inner_grid[0][iu], inner_grid[0][iu + 1]))
            face_colors.append(color)
            bm.faces.new((outer_grid[nv][iu], outer_grid[nv][iu + 1], inner_grid[nv][iu + 1], inner_grid[nv][iu]))
            face_colors.append(color)

        hi_o, lo_o = self.register_part(group, name, bm, face_colors, weight_fn=weight_fn, bone=bone,
                                        subsurf_hi=subsurf_hi, subsurf_game=subsurf_game,
                                        hi_bevel=min(0.0009, thick * 0.25), smooth=True)

        # Real 3D visible corner hex-bolts inset slightly from the 4 fairing corners!
        if add_bolts and nv >= 1 and nu >= 2:
            for bi, (iv_f, iu_f) in enumerate(((0.14, 0.14), (0.14, 0.86), (0.86, 0.14), (0.86, 0.86))):
                iv0 = min(nv - 1, int(iv_f * nv))
                tv = iv_f * nv - iv0
                iu0 = min(nu - 1, int(iu_f * nu))
                tu = iu_f * nu - iu0
                p00, p01 = surf_pts[iv0][iu0], surf_pts[iv0][iu0 + 1]
                p10, p11 = surf_pts[iv0 + 1][iu0], surf_pts[iv0 + 1][iu0 + 1]
                bp = (p00.lerp(p01, tu)).lerp(p10.lerp(p11, tu), tv)
                n00, n01 = surf_nrms[iv0][iu0], surf_nrms[iv0][iu0 + 1]
                n10, n11 = surf_nrms[iv0 + 1][iu0], surf_nrms[iv0 + 1][iu0 + 1]
                bn = (n00.lerp(n01, tu)).lerp(n10.lerp(n11, tu), tv).normalized()
                self.build_hex_bolt(group, f"{name}_bolt_{bi}", bp, bn,
                                    radius=bolt_r, height=bolt_r * 0.80,
                                    color="gunmetal", weight_fn=weight_fn, bone=bone, bake_only=False)

        # Optional crisp dark horizontal vent louver bars (like Stilt leg fairing louvers!)
        if add_louvers and nv >= 1:
            iv_m = nv // 2
            iu_m = nu // 2
            lp = surf_pts[iv_m][iu_m]
            ln = surf_nrms[iv_m][iu_m]
            x_ax, y_ax, _ = ortho_basis(ln)
            for li in (-1, 0, 1):
                c_l = lp + ln * 0.0006 + Vector((0, 0, li * 0.0055))
                self.build_strut(group, f"{name}_louver_{li+1}",
                                 c_l - x_ax * 0.011, c_l + x_ax * 0.011,
                                 0.0018, 0.0022, color="ink_deep",
                                 weight_fn=weight_fn, bone=bone, bevel=0.0003)

        return hi_o, lo_o

    def build_ring_loft(self, group, name, ring_specs, sides=12, profile_fn=None,
                        weight_fn=None, bone=None, cap_start=True, cap_end=True,
                        subsurf_hi=2, subsurf_game=1, mat=None, bake_only=False):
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

        return self.register_part(group, name, bm, face_colors, weight_fn=weight_fn, bone=bone,
                                  mat=mat, subsurf_hi=subsurf_hi, subsurf_game=subsurf_game,
                                  bake_only=bake_only)

    def build_shell_plate(self, group, name, host_hi, u_range, v_range, pos_fn,
                          color_key, weight_fn=None, bone=None, mat=None,
                          nu=6, nv=4, offset=0.0010, thick=0.0026,
                          subsurf_hi=2, subsurf_game=0, hi_bevel=0.0007, bake_only=False):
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
        use_mat = mat if mat is not None else self.mat_shell

        def make_plate(suffix, sub_lvl, do_bev):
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
            if do_bev and hi_bevel > 0.0:
                bv = obj.modifiers.new("Bev", "BEVEL")
                bv.width = min(hi_bevel, thick * 0.35)
                bv.segments = 2
                bv.limit_method = "ANGLE"
                bv.angle_limit = math.radians(38)
                bpy.ops.object.modifier_apply(modifier="Bev")
            me = obj.data
            for p in me.polygons:
                p.use_smooth = True
            col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
            rgba = (1.0, 1.0, 1.0, 1.0) if use_mat is self.mat_visor else (*COLORS[color_key], 1.0)
            col_attr.data.foreach_set("color", rgba * len(col_attr.data))
            self.apply_weights(obj, weight_fn, bone)
            return obj

        o_hi = make_plate("hi", subsurf_hi, do_bev=True)
        self.hires[group].append(o_hi)
        hi_t = self._tri_count(o_hi)
        if bake_only:
            bm.free()
            self.parts_log.append((name, group, True, hi_t, 0))
            return o_hi, None
        o_lo = make_plate("lo", subsurf_game, do_bev=False)
        bm.free()
        self.game[group].append(o_lo)
        self.parts_log.append((name, group, False, hi_t, self._tri_count(o_lo)))
        return o_hi, o_lo
