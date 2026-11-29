"""Build Bezel's 14 stylized hat cosmetics fitted to assets/characters/courier.glb.

Run headless:
    /opt/homebrew/bin/blender -b --factory-startup -P tools/blender/build_hats.py

Outputs:
    assets/cosmetics/hats/<id>.glb   — one GLB per hat, origin at Head bone, +Y up, +Z forward
    qa/out/hats/<id>.png             — 256x256 transparent PNG icons, front 3/4 view
    qa/out/hats/all.png              — contact sheet of every hat on the courier's head

Coordinate reference (verified directly from assets/characters/courier.glb):
    In glTF / Godot (+Y up):
        Head bone sits at (0, 1.45, 0) with identity rotation.
        Face / visor points toward +Z (visor z = +0.023..+0.093, rear aero tail z = -0.110).
        Character's left is +X, right is -X.
    In Blender (+Z up, after glTF import):
        Head bone sits at (0, 0, 1.45).
        Face / visor points toward -Y (visor y = -0.093..-0.023, rear aero tail y = +0.110).
        Character's left is +X, right is -X.
        Blender (x, y, z) exports to glTF (x, z, -y) with export_yup=True.
"""

import math
import os
import shutil
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler
from mathutils.bvhtree import BVHTree

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
COURIER_GLB = os.path.join(REPO_ROOT, "assets", "characters", "courier.glb")
OUT_GLB_DIR = os.path.join(REPO_ROOT, "assets", "cosmetics", "hats")
OUT_ICON_DIR = os.path.join(OUT_GLB_DIR, "icons")
OUT_QA_DIR = os.path.join(REPO_ROOT, "qa", "out", "hats")

# Optional extra multi-angle verification sheet path via env var (keeps qa/out/hats clean)
CHECK_SHEET_PATH = os.environ.get("HATS_CHECK_SHEET", "")

# Tier colors matching data/tuning.json
TIER_HEX = {
    "still": "#7ee8dc",
    "drift": "#ffd21f",
    "rush": "#8f55ff",
    "redline": "#e01a2b",
}


# ======================================================================================
# 1. Color, Materials (Principled BSDF only, zero textures) & Tiny Bitmap Font
# ======================================================================================
def hex_to_linear(h: str):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in srgb)


def hex_to_srgb_f(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


MAT_CACHE = {}


def make_mat(name: str, hex_col: str, roughness: float = 0.55, metallic: float = 0.0,
             coat: float = 0.0, emission_hex: str = None, emission_strength: float = 0.0):
    """Create or reuse a clean Principled BSDF material (no textures)."""
    if name in MAT_CACHE and MAT_CACHE[name].name == name:
        return MAT_CACHE[name]
    mat = bpy.data.materials.new(name=name)
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    r, g, b = hex_to_linear(hex_col)
    bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.15
    if emission_hex is not None and emission_strength > 0.0:
        er, eg, eb = hex_to_linear(emission_hex)
        bsdf.inputs["Emission Color"].default_value = (er, eg, eb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    MAT_CACHE[name] = mat
    return mat


def get_glow_mat():
    """Shared material slot named literally 'glow' for game gear-color recolouring."""
    return make_mat(
        "glow",
        "#e01a2b",
        roughness=0.22,
        metallic=0.05,
        coat=0.35,
        emission_hex="#ff1e34",
        emission_strength=2.2,
    )


# 5x7 uppercase/lowercase/digit/underscore pixel font for crisp contact sheet labels
FONT_5X7 = {
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "b": ["10000", "10000", "11110", "10001", "10001", "10001", "11110"],
    "c": ["00000", "00000", "01110", "10000", "10000", "10001", "01110"],
    "d": ["00001", "00001", "01111", "10001", "10001", "10001", "01111"],
    "e": ["00000", "00000", "01110", "10001", "11111", "10000", "01110"],
    "f": ["00110", "01001", "01000", "11100", "01000", "01000", "01000"],
    "g": ["00000", "00000", "01111", "10001", "01111", "00001", "01110"],
    "h": ["10000", "10000", "11110", "10001", "10001", "10001", "10001"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    "j": ["00010", "00000", "00110", "00010", "00010", "10010", "01100"],
    "k": ["10000", "10000", "10010", "10100", "11000", "10100", "10010"],
    "l": ["01100", "00100", "00100", "00100", "00100", "00100", "01110"],
    "m": ["00000", "00000", "11010", "10101", "10101", "10001", "10001"],
    "n": ["00000", "00000", "11110", "10001", "10001", "10001", "10001"],
    "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
    "p": ["00000", "00000", "11110", "10001", "11110", "10000", "10000"],
    "q": ["00000", "00000", "01111", "10001", "01111", "00001", "00001"],
    "r": ["00000", "00000", "10110", "11001", "10000", "10000", "10000"],
    "s": ["00000", "00000", "01111", "10000", "01110", "00001", "11110"],
    "t": ["01000", "01000", "11100", "01000", "01000", "01001", "00110"],
    "u": ["00000", "00000", "10001", "10001", "10001", "10011", "01101"],
    "v": ["00000", "00000", "10001", "10001", "10001", "01010", "00100"],
    "w": ["00000", "00000", "10001", "10001", "10101", "10101", "01010"],
    "x": ["00000", "00000", "10001", "01010", "00100", "01010", "10001"],
    "y": ["00000", "00000", "10001", "10001", "01111", "00001", "01110"],
    "z": ["00000", "00000", "11111", "00010", "00100", "01000", "11111"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "[": ["01110", "01000", "01000", "01000", "01000", "01000", "01110"],
    "]": ["01110", "00010", "00010", "00010", "00010", "00010", "01110"],
    "(": ["00100", "01000", "01000", "01000", "01000", "01000", "00100"],
    ")": ["00100", "00010", "00010", "00010", "00010", "00010", "00100"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
}


def draw_text_rgba(arr: np.ndarray, text: str, x0: int, y0_top: int, color_rgb, scale: int = 2):
    """Draw crisp bitmap text onto a bottom-up RGBA float32 image array."""
    h, w, _ = arr.shape
    cx = x0
    for ch in text.lower():
        glyph = FONT_5X7.get(ch, FONT_5X7[" "])
        for row_i, row_str in enumerate(glyph):
            for col_i, bit in enumerate(row_str):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            px = cx + col_i * scale + dx
                            py_top = y0_top + row_i * scale + dy
                            py = h - 1 - py_top
                            if 0 <= px < w and 0 <= py < h:
                                arr[py, px, 0] = color_rgb[0]
                                arr[py, px, 1] = color_rgb[1]
                                arr[py, px, 2] = color_rgb[2]
                                arr[py, px, 3] = 1.0
        cx += 6 * scale


# ======================================================================================
# 2. Courier Head Surface Sampler (BVHTree on the actual imported courier head mesh)
# ======================================================================================
class HeadSurface:
    """Exact geometric interface to assets/characters/courier.glb's head mesh in Head-bone space."""

    def __init__(self, head_obj, head_origin: Vector):
        self.origin = head_origin.copy()
        me = head_obj.data
        mw = head_obj.matrix_world
        verts = [(mw @ v.co) - head_origin for v in me.vertices]
        polys = [tuple(p.vertices) for p in me.polygons]
        self.verts = verts
        self.bvh = BVHTree.FromPolygons(verts, polys)
        # Anchor well inside the upper skull/helmet cavity
        self.anchor = Vector((0.0, 0.008, 0.145))

        xs = [v.x for v in verts]
        ys = [v.y for v in verts]
        zs = [v.z for v in verts]
        self.min_pt = Vector((min(xs), min(ys), min(zs)))
        self.max_pt = Vector((max(xs), max(ys), max(zs)))

        # Visor bounds in Head-local Blender coords
        visor_pts = []
        for p in me.polygons:
            mn = me.materials[p.material_index].name if p.material_index < len(me.materials) else ""
            if "visor" in mn.lower():
                for vi in p.vertices:
                    visor_pts.append(verts[vi])
        self.visor_min = Vector((min(v.x for v in visor_pts), min(v.y for v in visor_pts), min(v.z for v in visor_pts)))
        self.visor_max = Vector((max(v.x for v in visor_pts), max(v.y for v in visor_pts), max(v.z for v in visor_pts)))

    def ray_from(self, origin: Vector, direction: Vector):
        """Cast a ray outward from an interior point to find the outermost head surface hit."""
        d = direction.normalized()
        # Cast from far outside inward so we ALWAYS hit the true outer shell (even with visor lip!)
        far = origin + d * 0.5
        hit, norm, idx, dist = self.bvh.ray_cast(far, -d)
        if hit is not None:
            return hit, norm.normalized()
        # Fallback from inside out
        hit, norm, idx, dist = self.bvh.ray_cast(origin, d)
        if hit is not None:
            return hit, norm.normalized()
        return origin + d * 0.085, d

    def dome_hit(self, theta: float, phi: float):
        """Surface hit & outward normal at polar angles (theta=0 front -Y, +pi/2 left +X, phi=pi/2 crown +Z)."""
        d = Vector((math.cos(phi) * math.sin(theta), -math.cos(phi) * math.cos(theta), math.sin(phi)))
        return self.ray_from(self.anchor, d)

    def horiz_hit(self, theta: float, z: float, y_center: float = 0.008):
        """Horizontal ray hit at height z and azimuth theta."""
        d = Vector((math.sin(theta), -math.cos(theta), 0.0))
        return self.ray_from(Vector((0.0, y_center, z)), d)

    def arch_hit(self, angle: float, y_offset: float = 0.006, z_pivot: float = 0.145, tilt_y: float = 0.0):
        """Coronal arch hit over crown: angle=0 top (+Z), +pi/2 left (+X), -pi/2 right (-X)."""
        d = Vector((math.sin(angle), tilt_y, math.cos(angle))).normalized()
        return self.ray_from(Vector((0.0, y_offset, z_pivot)), d)

    def down_hit(self, x: float, y: float):
        """Vertical downward ray onto top of helmet at (x, y)."""
        hit, norm, idx, dist = self.bvh.ray_cast(Vector((x, y, 0.50)), Vector((0.0, 0.0, -1.0)))
        if hit is not None:
            return hit, norm.normalized()
        return Vector((x, y, 0.24)), Vector((0.0, 0.0, 1.0))

    def signed_distance(self, pt: Vector) -> float:
        """Approximate signed distance to helmet (>0 outside, <0 inside)."""
        loc, norm, idx, dist = self.bvh.find_nearest(pt)
        if loc is None:
            return 1.0
        # Compare vector from nearest surface point against outward direction from interior anchor
        # Use radial outward check combined with face normal
        v = pt - loc
        out_hint = (loc - self.anchor).normalized()
        n = norm if norm.dot(out_hint) >= 0 else -norm
        return dist if v.dot(n) >= 0 else -dist

    def audit_objects(self, objs):
        """Check penetration (min signed distance) and minimum clearance across all mesh vertices."""
        min_sd = 999.0
        max_sd = -999.0
        inside_count = 0
        total_verts = 0
        for o in objs:
            if o.type != "MESH":
                continue
            mw = o.matrix_world
            for v in o.data.vertices:
                p = mw @ v.co
                sd = self.signed_distance(p)
                min_sd = min(min_sd, sd)
                max_sd = max(max_sd, sd)
                if sd < -0.001:
                    inside_count += 1
                total_verts += 1
        return min_sd, max_sd, inside_count, total_verts


# ======================================================================================
# 3. Clean Mesh / BMesh Sculpting Helpers
# ======================================================================================
def bm_to_obj(bm: bmesh.types.BMesh, name: str, mats: list, smooth: bool = True,
              edge_split_deg: float = 48.0, origin: Vector = None):
    """Finalize a BMesh into a clean Blender Mesh Object with smooth shading & crisp sharp creases."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if origin is not None and origin.length > 0.0:
        bmesh.ops.translate(bm, verts=bm.verts, vec=-origin)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    for m in mats:
        me.materials.append(m)

    for p in me.polygons:
        p.use_smooth = smooth

    obj = bpy.data.objects.new(name, me)
    if origin is not None:
        obj.location = origin.copy()
    bpy.context.scene.collection.objects.link(obj)

    if smooth and edge_split_deg is not None and edge_split_deg > 0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.split_angle = math.radians(edge_split_deg)
        mod.use_edge_angle = True
        mod.use_edge_sharp = True

    return obj


def add_tube_along_curve(bm: bmesh.types.BMesh, points: list, radii: list, segs: int = 8,
                         mat_idx: int = 0, cap_start: bool = True, cap_end: bool = True,
                         profile_scale_x: float = 1.0, profile_scale_y: float = 1.0,
                         closed_loop: bool = False):
    """Sweep a smooth rounded tube along a 3D polyline with parallel-transport frames."""
    n = len(points)
    if n < 2:
        return []
    rings = []
    # Compute initial frame
    t0 = (points[1] - points[0]).normalized() if not closed_loop else (points[1] - points[-1]).normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(t0.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    b_vec = t0.cross(up_ref).normalized()
    n_vec = b_vec.cross(t0).normalized()

    prev_t = t0
    for i in range(n):
        if closed_loop:
            t = (points[(i + 1) % n] - points[(i - 1) % n]).normalized()
        elif i == 0:
            t = (points[1] - points[0]).normalized()
        elif i == n - 1:
            t = (points[-1] - points[-2]).normalized()
        else:
            t = (points[i + 1] - points[i - 1]).normalized()

        # Parallel transport to prevent twisting
        rot_axis = prev_t.cross(t)
        if rot_axis.length > 1e-6:
            ang = prev_t.angle(t)
            q = Matrix.Rotation(ang, 3, rot_axis.normalized())
            b_vec = (q @ b_vec).normalized()
            n_vec = (q @ n_vec).normalized()
        prev_t = t

        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            offset = (b_vec * (math.cos(a) * r * profile_scale_x) +
                      n_vec * (math.sin(a) * r * profile_scale_y))
            ring.append(bm.verts.new(points[i] + offset))
        rings.append(ring)

    ring_count = n if closed_loop else n - 1
    faces = []
    for i in range(ring_count):
        r0 = rings[i]
        r1 = rings[(i + 1) % n]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = mat_idx
            faces.append(f)

    if not closed_loop:
        if cap_start:
            f = bm.faces.new(list(reversed(rings[0])))
            f.material_index = mat_idx
            faces.append(f)
        if cap_end:
            f = bm.faces.new(rings[-1])
            f.material_index = mat_idx
            faces.append(f)
    return faces


def add_uv_sphere(bm: bmesh.types.BMesh, center: Vector, scale_xyz, segs: int = 16,
                  rings: int = 10, mat_idx: int = 0, rot: Euler = None):
    """Add a positioned/scaled smooth UV sphere into an existing BMesh."""
    m = Matrix.Translation(center)
    if rot is not None:
        m = m @ rot.to_matrix().to_4x4()
    if isinstance(scale_xyz, (int, float)):
        sx = sy = sz = float(scale_xyz)
    else:
        sx, sy, sz = scale_xyz
    m = m @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0, matrix=m)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return res["verts"]


def add_cone(bm: bmesh.types.BMesh, center: Vector, r1: float, r2: float, depth: float,
             segs: int = 20, mat_idx: int = 0, rot: Euler = None, cap_ends: bool = True):
    m = Matrix.Translation(center)
    if rot is not None:
        m = m @ rot.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(bm, cap_ends=cap_ends, cap_tris=False, segments=segs,
                                radius1=r1, radius2=r2, depth=depth, matrix=m)
    verts = set(res["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return res["verts"]


def add_box(bm: bmesh.types.BMesh, center: Vector, size_xyz, mat_idx: int = 0,
            rot: Euler = None, bevel: float = 0.0, bevel_segs: int = 2):
    m = Matrix.Translation(center)
    if rot is not None:
        m = m @ rot.to_matrix().to_4x4()
    m = m @ Matrix.Diagonal((size_xyz[0], size_xyz[1], size_xyz[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = set(res["verts"])
    edges = [e for e in bm.edges if e.verts[0] in verts and e.verts[1] in verts]
    if bevel > 0.0:
        bev = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=bevel_segs,
                              affect="EDGES", clamp_overlap=True)
        verts.update(bev["verts"])
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return verts


def add_conformed_dome(bm: bmesh.types.BMesh, head: HeadSurface,
                       segs: int, rings: int,
                       phi_rim_fn, clearance_fn,
                       mat_fn=None,
                       tuck_inner: bool = True, inner_clearance: float = 0.003,
                       top_lift: float = 0.0,
                       skip_face_fn=None):
    """Build a smooth dome conformed to the courier's actual helmet surface.

    - theta in [0, 2*pi): 0=front (-Y), pi/2=left (+X), pi=back (+Y), 3pi/2=right (-X)
    - phi_rim_fn(theta): elevation angle (rad) of bottom rim above head.anchor
    - clearance_fn(theta, u): outward clearance (m) where u=0 at rim, u=1 at crown apex
    - mat_fn(s, r): optional material index per quad
    - top_lift: extra vertical Z lift near crown (u^2) for slouch/volume
    """
    ring_verts = []
    # Optional inner tucked lip so bottom rim looks thick & solid from underneath
    inner_ring = None
    if tuck_inner:
        inner_ring = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            phi0 = phi_rim_fn(th)
            hit, norm = head.dome_hit(th, phi0 + 0.025)
            d_out = (hit - head.anchor).normalized()
            pt = hit + d_out * inner_clearance
            inner_ring.append(bm.verts.new(pt))

    for r in range(rings):
        u = r / float(rings)  # 0 at rim, approaching 1 near crown
        row = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            phi0 = phi_rim_fn(th)
            phi = phi0 + (math.pi * 0.5 - 0.06 - phi0) * u
            hit, norm = head.dome_hit(th, phi)
            d_out = (hit - head.anchor).normalized()
            clr = clearance_fn(th, u)
            pt = hit + d_out * clr + Vector((0.0, 0.0, top_lift * (u ** 1.6)))
            row.append(bm.verts.new(pt))
        ring_verts.append(row)

    # Apex vertex
    top_hit, _ = head.dome_hit(0.0, math.pi * 0.5)
    apex_clr = clearance_fn(0.0, 1.0)
    apex_pt = top_hit + Vector((0.0, 0.0, apex_clr + top_lift))
    apex_v = bm.verts.new(apex_pt)

    # Stitch tucked inner lip to outer bottom rim
    if inner_ring is not None:
        r0 = ring_verts[0]
        for s in range(segs):
            s1 = (s + 1) % segs
            if skip_face_fn and skip_face_fn(s, -1):
                continue
            f = bm.faces.new((inner_ring[s], inner_ring[s1], r0[s1], r0[s]))
            f.material_index = mat_fn(s, 0) if mat_fn else 0

    # Stitch dome rings
    for r in range(rings - 1):
        r0 = ring_verts[r]
        r1 = ring_verts[r + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            if skip_face_fn and skip_face_fn(s, r):
                continue
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = mat_fn(s, r) if mat_fn else 0

    # Stitch top fan to apex
    top_row = ring_verts[-1]
    for s in range(segs):
        s1 = (s + 1) % segs
        f = bm.faces.new((top_row[s], top_row[s1], apex_v))
        f.material_index = mat_fn(s, rings - 1) if mat_fn else 0

    return ring_verts, inner_ring, apex_v


def add_conformed_headband(bm: bmesh.types.BMesh, head: HeadSurface,
                           max_angle_deg: float = 84.0,
                           steps: int = 24,
                           half_width: float = 0.011,
                           inner_clr: float = 0.0035,
                           thickness: float = 0.0085,
                           y_offset: float = 0.006,
                           tilt_y: float = 0.0,
                           mat_idx: int = 0,
                           taper_ends: float = 0.65,
                           inner_mat_idx: int = None):
    """Build a sleek beveled headband hugging the courier's coronal arch."""
    if inner_mat_idx is None:
        inner_mat_idx = mat_idx
    rings = []
    # 6-point rounded rectangular cross-section (inner-front, inner-back, side-back, outer-back, outer-front, side-front)
    for i in range(steps + 1):
        t = -1.0 + 2.0 * (i / float(steps))  # -1 right .. +1 left
        ang = math.radians(max_angle_deg) * t
        hit, norm = head.arch_hit(ang, y_offset=y_offset, z_pivot=0.145, tilt_y=tilt_y)
        out = (hit - Vector((0.0, y_offset, 0.145))).normalized()
        # Fore-aft tangent
        fwd = Vector((0.0, -1.0, 0.0))
        fwd = (fwd - out * fwd.dot(out)).normalized()

        # Subtle width/thickness taper toward temple tips
        end_fade = 1.0 - (1.0 - taper_ends) * (abs(t) ** 2.4)
        hw = half_width * end_fade
        thk = thickness * (0.78 + 0.22 * (1.0 - abs(t) ** 2))
        c_in = hit + out * inner_clr
        c_out = hit + out * (inner_clr + thk)
        c_mid = hit + out * (inner_clr + thk * 0.52)

        pts = [
            c_in + fwd * (hw * 0.85),
            c_in - fwd * (hw * 0.85),
            c_mid - fwd * hw,
            c_out - fwd * (hw * 0.72),
            c_out + fwd * (hw * 0.72),
            c_mid + fwd * hw,
        ]
        rings.append([bm.verts.new(p) for p in pts])

    prof_n = 6
    for i in range(steps):
        r0 = rings[i]
        r1 = rings[i + 1]
        for k in range(prof_n):
            k1 = (k + 1) % prof_n
            f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
            f.material_index = inner_mat_idx if k == 0 else mat_idx

    # Rounded end caps
    f_r = bm.faces.new(list(reversed(rings[0])))
    f_r.material_index = mat_idx
    f_l = bm.faces.new(rings[-1])
    f_l.material_index = mat_idx


def standard_rim_phi(theta: float, front_phi: float = 0.43, side_phi: float = 0.30, back_phi: float = 0.17) -> float:
    """Smooth rim elevation clearing the visor in front and hugging the aero tail in back."""
    cf = math.cos(theta)  # +1 front, 0 sides, -1 back
    if cf >= 0:
        return side_phi + (front_phi - side_phi) * (cf ** 1.4)
    return side_phi + (back_phi - side_phi) * ((-cf) ** 1.3)


# ======================================================================================
# 4. All 14 Hat Builders
# ======================================================================================

def build_beanie(head: HeadSurface):
    """[still] Classic chunky ribbed beanie with folded cuff & blank woven side tab."""
    m_dome = make_mat("beanie_dome", "#1d4ed8", roughness=0.78)
    m_cuff = make_mat("beanie_cuff", "#2563eb", roughness=0.80)
    m_tab = make_mat("beanie_tab", "#f59e0b", roughness=0.50)
    mats = [m_dome, m_cuff, m_tab]

    bm = bmesh.new()
    segs = 32

    def phi_rim(th):
        return standard_rim_phi(th, front_phi=0.45, side_phi=0.31, back_phi=0.16)

    # Outer dome with subtle vertical knit ribbing & cozy slouch
    def clr_dome(th, u):
        rib = 0.0014 * math.cos(th * 16.0) * (1.0 - 0.65 * u)
        return 0.0065 + 0.0045 * (1.0 - u) + rib

    add_conformed_dome(bm, head, segs=segs, rings=8, phi_rim_fn=phi_rim,
                       clearance_fn=clr_dome, mat_fn=lambda s, r: 0,
                       tuck_inner=True, inner_clearance=0.0032, top_lift=0.024)

    # Chunky folded ribbed cuff hugging the bottom of the dome
    cuff_rings = []
    cuff_profile = [
        (0.00, 0.0032),
        (-0.02, 0.0115),
        (0.05, 0.0185),
        (0.14, 0.0195),
        (0.24, 0.0175),
        (0.27, 0.0080),
    ]
    for dphi, c_base in cuff_profile:
        row = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            phi = phi_rim(th) + dphi
            hit, _ = head.dome_hit(th, phi)
            d_out = (hit - head.anchor).normalized()
            rib = 0.0015 * math.cos(th * 16.0) if c_base > 0.010 else 0.0
            row.append(bm.verts.new(hit + d_out * (c_base + rib)))
        cuff_rings.append(row)

    for r in range(len(cuff_rings) - 1):
        r0, r1 = cuff_rings[r], cuff_rings[r + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = 1

    # Blank chunky amber woven tab on front-left of cuff
    th_tab = 0.52
    phi_tab = phi_rim(th_tab) + 0.14
    hit_t, norm_t = head.dome_hit(th_tab, phi_tab)
    d_out = (hit_t - head.anchor).normalized()
    tab_pos = hit_t + d_out * 0.0205
    rot_z = Euler((0.0, 0.0, th_tab), "XYZ")
    add_box(bm, tab_pos, (0.020, 0.005, 0.014), mat_idx=2, rot=rot_z, bevel=0.0015, bevel_segs=2)

    obj = bm_to_obj(bm, "beanie", mats, smooth=True, edge_split_deg=50.0)
    return obj, [obj]


def build_backwards_cap(head: HeadSurface):
    """[still] Classic 6-panel baseball cap worn backwards with forehead snapback strap & rear brim."""
    m_main = make_mat("cap_red", "#d92027", roughness=0.60)
    m_cream = make_mat("cap_cream", "#f4f1e8", roughness=0.65)
    m_dark = make_mat("cap_dark", "#1a1e26", roughness=0.45)
    mats = [m_main, m_cream, m_dark]

    bm = bmesh.new()
    segs = 30

    def phi_rim(th):
        return standard_rim_phi(th, front_phi=0.46, side_phi=0.31, back_phi=0.22)

    def clr_cap(th, u):
        seam = abs(math.sin(th * 3.0))
        puff = 0.0014 * (seam ** 0.5) * (1.0 - 0.5 * u)
        return 0.0055 + 0.0035 * (1.0 - u) + puff

    def skip_front_window(s, r):
        th = 2.0 * math.pi * (s + 0.5) / segs
        if th > math.pi:
            th -= 2.0 * math.pi
        return abs(th) < 0.34 and r in (-1, 0, 1)

    ring_verts, inner_ring, apex_v = add_conformed_dome(
        bm, head, segs=segs, rings=8, phi_rim_fn=phi_rim,
        clearance_fn=clr_cap, mat_fn=lambda s, r: 0,
        tuck_inner=True, inner_clearance=0.0032, top_lift=0.010,
        skip_face_fn=skip_front_window,
    )

    # Cream border piping wrapping cleanly around the forehead snapback arch
    arch_pts = []
    for k in range(13):
        t = -1.0 + 2.0 * k / 12.0
        th = t * 0.38
        phi = phi_rim(th) + 0.01 + 0.25 * (1.0 - t * t)
        hit, _ = head.dome_hit(th, phi)
        d_out = (hit - head.anchor).normalized()
        arch_pts.append(hit + d_out * 0.0096)
    add_tube_along_curve(bm, arch_pts, 0.0042, segs=8, mat_idx=1)

    # Chunky charcoal snapback strap bridging across the forehead cutout
    strap_pts = []
    for k in range(11):
        t = -1.0 + 2.0 * k / 10.0
        th = t * 0.40
        phi = phi_rim(th) + 0.045
        hit, _ = head.dome_hit(th, phi)
        d_out = (hit - head.anchor).normalized()
        strap_pts.append(hit + d_out * 0.0092)
    add_tube_along_curve(bm, strap_pts, 0.0054, segs=8, mat_idx=2,
                         profile_scale_x=0.55, profile_scale_y=1.25)

    # Little snapback clasp block right at front center
    hit_c, _ = head.dome_hit(0.0, phi_rim(0.0) + 0.045)
    d_c = (hit_c - head.anchor).normalized()
    add_box(bm, hit_c + d_c * 0.0115, (0.018, 0.006, 0.012), mat_idx=2, bevel=0.0015, bevel_segs=2)

    # Top button ("squatchee") at apex
    top_hit, _ = head.dome_hit(0.0, math.pi * 0.5)
    add_uv_sphere(bm, top_hit + Vector((0.0, 0.0, 0.017)), (0.011, 0.011, 0.0055),
                  segs=14, rings=8, mat_idx=2)

    # Rear curved brim / bill projecting BACKWARD (+Y in Blender = -Z in Godot)
    nu, nv = 16, 6
    top_grid = []
    bot_grid = []
    for iv in range(nv + 1):
        v = iv / float(nv)
        row_t = []
        row_b = []
        for iu in range(nu + 1):
            u = -1.0 + 2.0 * (iu / float(nu))
            th = math.pi - u * 1.02
            phi0 = phi_rim(th)
            hit, _ = head.dome_hit(th, phi0 + 0.02)
            d_out = (hit - head.anchor).normalized()
            base_pt = hit + d_out * 0.0085

            reach = 0.094 * (math.cos(u * math.pi * 0.46) ** 0.70)
            x_spread = u * 0.009 * v
            y_ext = reach * v
            z_curve = -0.012 * (u * u) * (v ** 0.85) - 0.010 * (v ** 1.3)
            pt_mid = Vector((base_pt.x + x_spread, base_pt.y + y_ext, base_pt.z + z_curve))
            thick = 0.0048 * (1.0 - 0.22 * v)
            row_t.append(bm.verts.new(pt_mid + Vector((0.0, 0.0, thick * 0.55))))
            row_b.append(bm.verts.new(pt_mid - Vector((0.0, 0.0, thick * 0.45))))
        top_grid.append(row_t)
        bot_grid.append(row_b)

    for iv in range(nv):
        for iu in range(nu):
            ft = bm.faces.new((top_grid[iv][iu], top_grid[iv][iu + 1], top_grid[iv + 1][iu + 1], top_grid[iv + 1][iu]))
            ft.material_index = 0
            fb = bm.faces.new((bot_grid[iv][iu + 1], bot_grid[iv][iu], bot_grid[iv + 1][iu], bot_grid[iv + 1][iu + 1]))
            fb.material_index = 1

    for iu in range(nu):
        f = bm.faces.new((bot_grid[nv][iu], bot_grid[nv][iu + 1], top_grid[nv][iu + 1], top_grid[nv][iu]))
        f.material_index = 0
    for iv in range(nv):
        f1 = bm.faces.new((top_grid[iv][0], top_grid[iv + 1][0], bot_grid[iv + 1][0], bot_grid[iv][0]))
        f1.material_index = 0
        f2 = bm.faces.new((bot_grid[iv][nu], bot_grid[iv + 1][nu], top_grid[iv + 1][nu], top_grid[iv][nu]))
        f2.material_index = 0
    for iu in range(nu):
        f = bm.faces.new((top_grid[0][iu], top_grid[0][iu + 1], bot_grid[0][iu + 1], bot_grid[0][iu]))
        f.material_index = 0

    obj = bm_to_obj(bm, "backwards_cap", mats, smooth=True, edge_split_deg=48.0)
    return obj, [obj]


def build_headphones(head: HeadSurface):
    """[still] Chunky street-studio over-ear headphones with clean circular earcups & teal rings."""
    m_shell = make_mat("hp_shell", "#232833", roughness=0.38, metallic=0.18, coat=0.25)
    m_pad = make_mat("hp_pad", "#14171e", roughness=0.82)
    m_accent = make_mat("hp_teal", "#14b8a6", roughness=0.26, metallic=0.25, coat=0.35)
    m_metal = make_mat("hp_silver", "#cbd2da", roughness=0.24, metallic=0.88)
    mats = [m_shell, m_pad, m_accent, m_metal]

    bm = bmesh.new()

    # Thick padded headband arching cleanly over the crown (stops at +-62 deg where metal yokes begin)
    add_conformed_headband(
        bm, head, max_angle_deg=62.0, steps=20,
        half_width=0.0165, inner_clr=0.0045, thickness=0.0145,
        y_offset=0.012, tilt_y=0.0, mat_idx=0, taper_ends=0.82, inner_mat_idx=1,
    )

    # Extra soft inner cushion rib along the top of the band
    pad_pts = []
    for i in range(13):
        t = -1.0 + 2.0 * i / 12.0
        ang = math.radians(42.0) * t
        hit, _ = head.arch_hit(ang, y_offset=0.012, z_pivot=0.145)
        out = (hit - Vector((0.0, 0.012, 0.145))).normalized()
        pad_pts.append(hit + out * 0.0052)
    add_tube_along_curve(bm, pad_pts, 0.0062, segs=8, mat_idx=1,
                         profile_scale_x=1.6, profile_scale_y=0.6)

    # Left (+1) and Right (-1) sliders, curved yokes, and smooth circular/oval over-ear cups
    for side in (-1.0, 1.0):
        top_hit, _ = head.arch_hit(math.radians(62.0) * side, y_offset=0.012, z_pivot=0.145)
        top_out = (top_hit - Vector((0.0, 0.012, 0.145))).normalized()
        p_band = top_hit + top_out * 0.0115

        # Place inner cushion cleanly flush with helmet's widest side (max_x = 0.0812) — zero distortion!
        cup_in_x = side * (abs(head.max_pt.x) + 0.0010)
        cup_center = Vector((cup_in_x + side * 0.018, 0.012, 0.148))

        # Sleek brushed-silver slider arm curving smoothly from headband end into top of earcup housing
        p_join = Vector((cup_in_x + side * 0.022, 0.012, 0.184))
        p_c1 = p_band.lerp(p_join, 0.35) + Vector((side * 0.007, 0.0, 0.002))
        p_c2 = p_band.lerp(p_join, 0.72) + Vector((side * 0.006, 0.0, 0.004))
        arm_pts = [p_band, p_c1, p_c2, p_join]
        add_tube_along_curve(bm, arm_pts, 0.0048, segs=8, mat_idx=3,
                             profile_scale_x=1.35, profile_scale_y=0.68)

        # Clean revolved over-ear cup lathe (ZERO per-vertex distortion!)
        cup_segs = 24
        stations = [
            # (dx outward along side, r_base, mat_idx)
            (0.003, 0.016, 1),   # inner cushion well
            (0.000, 0.028, 1),   # inner cushion contact lip (sits flush at helmet side!)
            (0.004, 0.038, 1),   # plush cushion outer curve
            (0.011, 0.041, 1),   # cushion peak
            (0.015, 0.039, 0),   # cushion-to-shell seam
            (0.017, 0.040, 0),   # main matte shell rim
            (0.028, 0.037, 0),   # shell body taper
            (0.033, 0.031, 2),   # vibrant teal accent ring!
            (0.036, 0.025, 2),   # teal ring outer peak
            (0.035, 0.019, 0),   # recessed dark center disc
            (0.037, 0.010, 0),   # subtle center cap
        ]
        lathe_rings = []
        for dx, rb, _ in stations:
            row = []
            for k in range(cup_segs):
                a = 2.0 * math.pi * k / cup_segs
                py = cup_center.y + math.cos(a) * rb * 0.92
                pz = cup_center.z + math.sin(a) * rb * 1.10
                px = cup_in_x + side * dx
                row.append(bm.verts.new(Vector((px, py, pz))))
            lathe_rings.append(row)

        for r in range(len(lathe_rings) - 1):
            r0, r1 = lathe_rings[r], lathe_rings[r + 1]
            m_id = stations[r + 1][2]
            for k in range(cup_segs):
                k1 = (k + 1) % cup_segs
                if side > 0:
                    f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
                else:
                    f = bm.faces.new((r0[k1], r0[k], r1[k], r1[k1]))
                f.material_index = m_id

        f_in = bm.faces.new(list(reversed(lathe_rings[0])) if side > 0 else lathe_rings[0])
        f_in.material_index = 1
        f_out = bm.faces.new(lathe_rings[-1] if side > 0 else list(reversed(lathe_rings[-1])))
        f_out.material_index = 0

    obj = bm_to_obj(bm, "headphones", mats, smooth=True, edge_split_deg=45.0)
    return obj, [obj]


def build_bandana(head: HeadSurface):
    """[still] Tied runner bandana wrapped snugly above the visor with back knot & fluttering tails."""
    m_red = make_mat("bandana_red", "#dc2626", roughness=0.72)
    m_trim = make_mat("bandana_trim", "#f8f7f3", roughness=0.68)
    m_deep = make_mat("bandana_deep", "#991b1b", roughness=0.78)
    mats = [m_red, m_trim, m_deep]

    bm = bmesh.new()
    segs = 32

    # Wrap height sits cleanly above visor in front (z=0.194) and angles down to back (z=0.168)
    def wrap_z(th):
        return 0.181 + 0.014 * math.cos(th)

    # Multi-pleated band profile: (dz, clearance, mat_idx)
    profile = [
        (-0.017, 0.0032, 1),  # bottom inner tuck
        (-0.017, 0.0085, 1),  # bottom white edge trim
        (-0.012, 0.0098, 0),  # lower red fold
        (-0.005, 0.0082, 2),  # crease groove
        (0.001,  0.0108, 0),  # center red pleat
        (0.008,  0.0085, 2),  # upper crease
        (0.014,  0.0098, 0),  # upper red fold
        (0.018,  0.0082, 1),  # top white edge trim
        (0.018,  0.0032, 1),  # top inner tuck
    ]
    rings = []
    for dz, clr, _ in profile:
        row = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            z = wrap_z(th) + dz
            hit, _ = head.horiz_hit(th, z=z, y_center=0.008)
            d_out = Vector((hit.x, hit.y - 0.008, 0.0)).normalized()
            # Slight organic gather wrinkle near back knot
            wrinkle = 0.0012 * math.sin(th * 6.0) if clr > 0.005 else 0.0
            row.append(bm.verts.new(hit + d_out * (clr + wrinkle)))
        rings.append(row)

    for r in range(len(rings) - 1):
        r0, r1 = rings[r], rings[r + 1]
        m_id = profile[r][2] if r < len(rings) - 2 else 1
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = m_id

    # Chunky sculpted tie knot at the back of the head (theta = pi -> +Y)
    back_hit, _ = head.horiz_hit(math.pi, z=wrap_z(math.pi), y_center=0.008)
    knot_pos = back_hit + Vector((0.0, 0.015, 0.0))
    add_uv_sphere(bm, knot_pos, (0.017, 0.014, 0.015), segs=14, rings=10, mat_idx=0)
    add_uv_sphere(bm, knot_pos + Vector((0.0, 0.004, 0.002)), (0.010, 0.012, 0.016), segs=10, rings=8, mat_idx=2)

    # Two dynamic wind-swept cloth tails streaming behind the knot (+Y)
    def add_ribbon_tail(pts, widths, twists, thick=0.0032, mat_idx=0):
        n = len(pts)
        top_l, top_r, bot_l, bot_r = [], [], [], []
        for i in range(n):
            if i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == n - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            side_v = t.cross(Vector((0.0, 0.0, 1.0)))
            if side_v.length < 1e-4:
                side_v = Vector((1.0, 0.0, 0.0))
            side_v.normalize()
            up_v = side_v.cross(t).normalized()
            # Apply twist roll around tangent
            tw = twists[i]
            s_rot = side_v * math.cos(tw) + up_v * math.sin(tw)
            u_rot = -side_v * math.sin(tw) + up_v * math.cos(tw)
            w = widths[i]
            thk = thick * (0.65 if i == n - 1 else 1.0)
            p = pts[i]
            top_l.append(bm.verts.new(p - s_rot * w + u_rot * thk))
            top_r.append(bm.verts.new(p + s_rot * w + u_rot * thk))
            bot_l.append(bm.verts.new(p - s_rot * w - u_rot * thk))
            bot_r.append(bm.verts.new(p + s_rot * w - u_rot * thk))
        for i in range(n - 1):
            for quad in (
                (top_l[i], top_r[i], top_r[i + 1], top_l[i + 1]),
                (bot_r[i], bot_l[i], bot_l[i + 1], bot_r[i + 1]),
                (top_r[i], bot_r[i], bot_r[i + 1], top_r[i + 1]),
                (bot_l[i], top_l[i], top_l[i + 1], bot_l[i + 1]),
            ):
                f = bm.faces.new(quad)
                f.material_index = mat_idx
        f_end = bm.faces.new((top_l[-1], top_r[-1], bot_r[-1], bot_l[-1]))
        f_end.material_index = mat_idx

    # Left tail (longer, sweeps slightly up-out-back)
    t1 = [
        knot_pos + Vector((0.005, 0.004, 0.002)),
        knot_pos + Vector((0.022, 0.032, 0.006)),
        knot_pos + Vector((0.034, 0.068, -0.004)),
        knot_pos + Vector((0.044, 0.102, -0.018)),
        knot_pos + Vector((0.048, 0.128, -0.024)),
    ]
    add_ribbon_tail(t1, [0.008, 0.015, 0.018, 0.014, 0.003], [0.2, 0.45, 0.6, 0.35, 0.25], mat_idx=0)

    # Right tail (slightly shorter, dips lower & twists oppositely)
    t2 = [
        knot_pos + Vector((-0.005, 0.004, -0.003)),
        knot_pos + Vector((-0.020, 0.028, -0.012)),
        knot_pos + Vector((-0.030, 0.058, -0.030)),
        knot_pos + Vector((-0.036, 0.088, -0.048)),
        knot_pos + Vector((-0.034, 0.108, -0.060)),
    ]
    add_ribbon_tail(t2, [0.008, 0.014, 0.017, 0.013, 0.003], [-0.25, -0.5, -0.35, -0.2, -0.1], mat_idx=0)

    obj = bm_to_obj(bm, "bandana", mats, smooth=True, edge_split_deg=50.0)
    return obj, [obj]


def _add_bucket_hat_mesh(bm: bmesh.types.BMesh, head: HeadSurface,
                         segs: int = 32,
                         crown_top_z: float = 0.278,
                         brim_width_front: float = 0.048,
                         brim_width_side: float = 0.044,
                         brim_drop: float = 0.024,
                         wave_amp: float = 0.0032,
                         crown_mat: int = 0,
                         band_mat: int = 1,
                         under_mat: int = 1):
    """Shared sculpted bucket-hat shell conformed elliptically to the courier helmet."""
    def phi_rim(th):
        return standard_rim_phi(th, front_phi=0.45, side_phi=0.31, back_phi=0.18)

    # Sample base rim ring on the helmet
    base_pts = []
    base_dirs = []
    for s in range(segs):
        th = 2.0 * math.pi * s / segs
        phi0 = phi_rim(th)
        hit, _ = head.dome_hit(th, phi0)
        d_out = Vector((hit.x, hit.y - 0.008, 0.0)).normalized()
        base_pts.append(hit + d_out * 0.0065)
        base_dirs.append(d_out)

    # Crown rings: inner tuck -> base -> band top -> mid crown -> upper shoulder -> flat-ish top rim -> center
    # Note: make crown slightly roomier than the helmet so it reads as a true bucket hat!
    crown_rings = []
    # Inner tucked lip
    inner_lip = []
    for s in range(segs):
        th = 2.0 * math.pi * s / segs
        hit, _ = head.dome_hit(th, phi_rim(th) + 0.02)
        d_out = (hit - head.anchor).normalized()
        inner_lip.append(bm.verts.new(hit + d_out * 0.0032))
    crown_rings.append(inner_lip)

    # 5 crown elevation rings up to beveled flat crown top
    # Compute smooth elliptical top outline centered at (0, 0.006)
    cx, cy = 0.0, 0.006
    # Measure base radii from (cx, cy) so top tapers gently (~0.80 of base)
    stations = [
        # (t_height, radial_scale, extra_clr, mat_idx)
        (0.00, 1.00, 0.000, band_mat),
        (0.20, 0.99, 0.002, band_mat),   # contrasting band height
        (0.22, 0.985, 0.000, crown_mat), # crisp step into main crown
        (0.62, 0.92, 0.004, crown_mat),  # mid crown
        (0.92, 0.80, 0.002, crown_mat),  # crown top shoulder bevel
        (1.00, 0.68, 0.000, crown_mat),  # inner flat top ring
    ]
    for t_h, r_sc, e_clr, _ in stations:
        row = []
        for s in range(segs):
            bp = base_pts[s]
            th = 2.0 * math.pi * s / segs
            rx = (bp.x - cx) * r_sc
            ry = (bp.y - cy) * r_sc
            z = bp.z + (crown_top_z - bp.z) * t_h
            pt = Vector((cx + rx, cy + ry, z)) + base_dirs[s] * e_clr
            # Guarantee clearance over actual helmet surface
            sd = head.signed_distance(pt)
            if sd < 0.0055:
                pt += (pt - head.anchor).normalized() * (0.0055 - sd)
            row.append(bm.verts.new(pt))
        crown_rings.append(row)

    # Top center vertex (gently domed)
    top_center = bm.verts.new(Vector((cx, cy, crown_top_z + 0.004)))

    # Stitch crown rings
    for r in range(len(crown_rings) - 1):
        r0, r1 = crown_rings[r], crown_rings[r + 1]
        m_id = crown_mat if r == 0 else stations[r - 1][3]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = m_id

    # Stitch flat-ish top cap
    top_r = crown_rings[-1]
    for s in range(segs):
        s1 = (s + 1) % segs
        f = bm.faces.new((top_r[s], top_r[s1], top_center))
        f.material_index = crown_mat

    # Downward-sloping wavy brim attached around base_pts (thick solid 2-sided brim!)
    brim_steps = 4
    top_brim = []
    bot_brim = []
    for k in range(brim_steps + 1):
        u = k / float(brim_steps)
        row_t = []
        row_b = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            bp = base_pts[s]
            d_out = base_dirs[s]
            bw = brim_width_side + (brim_width_front - brim_width_side) * (math.cos(th) ** 2)
            # Gentle organic bucket-hat wave
            wave = wave_amp * math.sin(th * 3.0 + 0.4) * (u ** 1.3)
            # Slight extra lift right over front visor so visor stays open & clear!
            visor_lift = 0.008 * max(0.0, math.cos(th)) ** 2 * u
            drop = -brim_drop * (u ** 1.15) + wave + visor_lift
            mid = bp + d_out * (bw * u) + Vector((0.0, 0.0, drop))
            thick = 0.0048 * (1.0 - 0.15 * u)
            row_t.append(bm.verts.new(mid + Vector((0.0, 0.0, thick * 0.5))))
            row_b.append(bm.verts.new(mid - Vector((0.0, 0.0, thick * 0.5))))
        top_brim.append(row_t)
        bot_brim.append(row_b)

    for k in range(brim_steps):
        for s in range(segs):
            s1 = (s + 1) % segs
            ft = bm.faces.new((top_brim[k][s], top_brim[k][s1], top_brim[k + 1][s1], top_brim[k + 1][s]))
            ft.material_index = crown_mat
            fb = bm.faces.new((bot_brim[k][s1], bot_brim[k][s], bot_brim[k + 1][s], bot_brim[k + 1][s1]))
            fb.material_index = under_mat

    # Outer brim edge cap
    for s in range(segs):
        s1 = (s + 1) % segs
        fe = bm.faces.new((bot_brim[-1][s], bot_brim[-1][s1], top_brim[-1][s1], top_brim[-1][s]))
        fe.material_index = crown_mat

    return base_pts


def build_bucket_hat(head: HeadSurface):
    """[drift] Sunny mustard-gold bucket hat with deep navy band & lining."""
    m_main = make_mat("bucket_gold", "#eab308", roughness=0.72)
    m_navy = make_mat("bucket_navy", "#1e3a5f", roughness=0.68)
    mats = [m_main, m_navy]

    bm = bmesh.new()
    _add_bucket_hat_mesh(bm, head, segs=32, crown_top_z=0.278,
                         brim_width_front=0.050, brim_width_side=0.044,
                         brim_drop=0.026, wave_amp=0.0035,
                         crown_mat=0, band_mat=1, under_mat=1)

    obj = bm_to_obj(bm, "bucket_hat", mats, smooth=True, edge_split_deg=50.0)
    return obj, [obj]


def build_party_hat(head: HeadSurface):
    """[drift] Festive party cone hat with scalloped collar, colorful rings/dots & moving 'pom'."""
    m_cone = make_mat("party_pink", "#db2777", roughness=0.50, coat=0.15)
    m_teal = make_mat("party_teal", "#06b6d4", roughness=0.44)
    m_gold = make_mat("party_yellow", "#facc15", roughness=0.40)
    m_pom = make_mat("party_pom", "#fef08a", roughness=0.80)
    mats = [m_cone, m_teal, m_gold, m_pom]

    base_center = Vector((0.0, 0.008, 0.238))
    tilt = Euler((math.radians(-5.0), 0.0, 0.0), "XYZ")
    tilt_m = tilt.to_matrix()
    axis_up = (tilt_m @ Vector((0.0, 0.0, 1.0))).normalized()
    axis_x = (tilt_m @ Vector((1.0, 0.0, 0.0))).normalized()
    axis_y = (tilt_m @ Vector((0.0, 1.0, 0.0))).normalized()

    cone_h = 0.168
    base_r = 0.068
    top_r = 0.007
    apex_world = base_center + axis_up * cone_h

    bm = bmesh.new()
    segs = 24

    rim_pts = []
    for s in range(segs):
        a = 2.0 * math.pi * s / segs
        p_raw = base_center + (axis_x * math.cos(a) + axis_y * math.sin(a)) * base_r
        hit, norm = head.down_hit(p_raw.x, p_raw.y)
        p_snug = hit + norm * 0.0045
        rim_pts.append(p_snug)

    cone_rings = []
    inner_rim = [bm.verts.new(p.lerp(base_center + Vector((0, 0, 0.025)), 0.18)) for p in rim_pts]
    cone_rings.append(inner_rim)

    stations = [
        (0.00, 1.00, 0),
        (0.24, 1.00, 0),
        (0.26, 1.045, 1),
        (0.35, 1.045, 1),
        (0.37, 1.00, 0),
        (0.62, 1.00, 0),
        (0.64, 1.055, 2),
        (0.73, 1.055, 2),
        (0.75, 1.00, 0),
        (1.00, 1.00, 0),
    ]
    for t, r_mult, _ in stations:
        row = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            p_cone = rim_pts[s].lerp(apex_world, t)
            if r_mult > 1.0:
                radial = (axis_x * math.cos(a) + axis_y * math.sin(a)) * (base_r * (1.0 - t) + top_r * t)
                p_cone = p_cone + radial * (r_mult - 1.0)
            elif t == 1.0:
                p_cone = apex_world + (axis_x * math.cos(a) + axis_y * math.sin(a)) * top_r
            row.append(bm.verts.new(p_cone))
        cone_rings.append(row)

    for r in range(len(cone_rings) - 1):
        r0, r1 = cone_rings[r], cone_rings[r + 1]
        m_id = 0 if r == 0 else stations[r - 1][2]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = m_id

    f_top = bm.faces.new(cone_rings[-1])
    f_top.material_index = 0

    scallops = 12
    for i in range(scallops):
        s_idx = int(round(i * segs / scallops)) % segs
        p = rim_pts[s_idx]
        hit, norm = head.down_hit(p.x, p.y)
        puff_pos = hit + norm * 0.0120
        add_uv_sphere(bm, puff_pos, 0.0110, segs=8, rings=5, mat_idx=1 if i % 2 == 0 else 2)

    for i in range(6):
        a = 2.0 * math.pi * (i + 0.5) / 6.0
        rad_dir = (axis_x * math.cos(a) + axis_y * math.sin(a))
        t_dot = 0.49
        s_idx = int(round((a / (2.0 * math.pi)) * segs)) % segs
        p_dot = rim_pts[s_idx].lerp(apex_world, t_dot) + rad_dir * 0.003
        add_uv_sphere(bm, p_dot, 0.0078, segs=7, rings=5, mat_idx=2 if i % 2 == 0 else 1)

    base_obj = bm_to_obj(bm, "party_hat", mats, smooth=True, edge_split_deg=45.0)

    # Moving child: "pom" — origin at cone apex so it wobbles naturally on the tip!
    bm_pom = bmesh.new()
    pom_center_rel = axis_up * 0.016
    add_uv_sphere(bm_pom, pom_center_rel, 0.021, segs=10, rings=7, mat_idx=0)
    lobe_dirs = [
        (1, 0, 0.25), (-1, 0, 0.25), (0, 1, 0.25), (0, -1, 0.25),
        (0.7, 0.7, -0.35), (-0.7, -0.7, -0.35), (0, 0, 1.0),
    ]
    for dx, dy, dz in lobe_dirs:
        v = Vector((dx, dy, dz)).normalized() * 0.013
        add_uv_sphere(bm_pom, pom_center_rel + v, 0.0135, segs=7, rings=5, mat_idx=0)

    pom_obj = bm_to_obj(bm_pom, "pom", [m_pom], smooth=True, edge_split_deg=60.0)
    pom_obj.location = apex_world
    pom_obj.parent = base_obj

    return base_obj, [base_obj, pom_obj]


def build_bear_beanie(head: HeadSurface):
    """[drift] Cozy honey-brown cuffed beanie with chunky round teddy-bear ears."""
    m_fur = make_mat("bear_honey", "#a65822", roughness=0.82)
    m_cuff = make_mat("bear_espresso", "#4a2511", roughness=0.84)
    m_inner = make_mat("bear_cream", "#f2d2ad", roughness=0.78)
    mats = [m_fur, m_cuff, m_inner]

    bm = bmesh.new()
    segs = 30

    def phi_rim(th):
        return standard_rim_phi(th, front_phi=0.45, side_phi=0.31, back_phi=0.16)

    def clr_dome(th, u):
        return 0.0075 + 0.0045 * (1.0 - u)

    add_conformed_dome(bm, head, segs=segs, rings=8, phi_rim_fn=phi_rim,
                       clearance_fn=clr_dome, mat_fn=lambda s, r: 0,
                       tuck_inner=True, inner_clearance=0.0032, top_lift=0.014)

    cuff_profile = [
        (0.00, 0.0032, 1),
        (-0.02, 0.0110, 1),
        (0.05, 0.0168, 1),
        (0.11, 0.0176, 2),
        (0.16, 0.0176, 2),
        (0.18, 0.0168, 1),
        (0.24, 0.0155, 1),
        (0.27, 0.0085, 1),
    ]
    cuff_rings = []
    for dphi, c_base, _ in cuff_profile:
        row = []
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            phi = phi_rim(th) + dphi
            hit, _ = head.dome_hit(th, phi)
            d_out = (hit - head.anchor).normalized()
            rib = 0.0011 * math.cos(th * 15.0) if c_base > 0.010 else 0.0
            row.append(bm.verts.new(hit + d_out * (c_base + rib)))
        cuff_rings.append(row)

    for r in range(len(cuff_rings) - 1):
        r0, r1 = cuff_rings[r], cuff_rings[r + 1]
        m_id = cuff_profile[r][2]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = m_id

    for side in (-1.0, 1.0):
        hit, _ = head.arch_hit(math.radians(40.0) * side, y_offset=0.006, z_pivot=0.145)
        out = (hit - Vector((0.0, 0.006, 0.145))).normalized()
        ear_center = hit + out * 0.036 + Vector((0.0, -0.004, 0.008))
        rot = Euler((math.radians(-6.0), math.radians(-26.0 * side), math.radians(10.0 * side)), "XYZ")

        add_uv_sphere(bm, ear_center, (0.035, 0.016, 0.035), segs=18, rings=10, mat_idx=0, rot=rot)
        fwd_off = rot.to_matrix() @ Vector((0.0, -0.0095, -0.002))
        add_uv_sphere(bm, ear_center + fwd_off, (0.022, 0.010, 0.022), segs=14, rings=8, mat_idx=2, rot=rot)

    obj = bm_to_obj(bm, "bear_beanie", mats, smooth=True, edge_split_deg=52.0)
    return obj, [obj]


def build_antennae(head: HeadSurface):
    """[drift] Headband with two springy coiled antennae (moving children 'bob_l' & 'bob_r')."""
    m_band = make_mat("ant_band", "#232732", roughness=0.42, metallic=0.15)
    m_spring = make_mat("ant_spring", "#d4dae2", roughness=0.22, metallic=0.88)
    m_orb = make_mat("ant_lime", "#76c81e", roughness=0.24, coat=0.45)
    m_collar = make_mat("ant_cyan", "#06b6d4", roughness=0.26, coat=0.35)
    mats_base = [m_band, m_collar]
    mats_bob = [m_spring, m_orb, m_collar]

    bm = bmesh.new()
    add_conformed_headband(
        bm, head, max_angle_deg=72.0, steps=22,
        half_width=0.0115, inner_clr=0.0038, thickness=0.0085,
        y_offset=0.004, tilt_y=0.0, mat_idx=0, taper_ends=0.68,
    )

    pivots = {}
    for side, name in ((1.0, "bob_l"), (-1.0, "bob_r")):
        ang = math.radians(34.0) * side
        hit, _ = head.arch_hit(ang, y_offset=0.004, z_pivot=0.145)
        out = (hit - Vector((0.0, 0.004, 0.145))).normalized()
        sock_base = hit + out * 0.009
        sock_top = hit + out * 0.020
        rot_s = Euler((0.0, math.radians(28.0 * side), 0.0), "XYZ")
        add_cone(bm, sock_base.lerp(sock_top, 0.5), 0.0115, 0.0085, 0.014, segs=12, mat_idx=0, rot=rot_s)
        add_cone(bm, sock_top, 0.0090, 0.0075, 0.004, segs=12, mat_idx=1, rot=rot_s)
        pivots[name] = (sock_top, side)

    base_obj = bm_to_obj(bm, "antennae", mats_base, smooth=True, edge_split_deg=45.0)

    children = []
    for name, (pivot_pos, side) in pivots.items():
        bm_b = bmesh.new()
        steps = 40
        turns = 3.6
        pts = []
        for i in range(steps + 1):
            t = i / float(steps)
            sx = side * (0.036 * (t ** 1.25))
            sy = -0.014 * (t ** 1.4)
            sz = 0.088 * t
            env = math.sin(math.pi * t) ** 0.45
            coil_r = 0.0072 * env
            ang = 2.0 * math.pi * turns * t * side
            pts.append(Vector((sx + math.cos(ang) * coil_r, sy + math.sin(ang) * coil_r, sz)))

        add_tube_along_curve(bm_b, pts, 0.0028, segs=6, mat_idx=0)

        tip = pts[-1]
        add_cone(bm_b, tip + Vector((0.0, 0.0, 0.004)), 0.006, 0.010, 0.008, segs=12, mat_idx=2)
        orb_pos = tip + Vector((side * 0.003, -0.002, 0.022))
        add_uv_sphere(bm_b, orb_pos, 0.022, segs=14, rings=9, mat_idx=1)
        ring_pts = []
        for k in range(16):
            a = 2.0 * math.pi * k / 16.0
            ring_pts.append(orb_pos + Vector((math.cos(a) * 0.0225, math.sin(a) * 0.0225, 0.0)))
        add_tube_along_curve(bm_b, ring_pts, 0.0030, segs=6, mat_idx=2, closed_loop=True)

        child_obj = bm_to_obj(bm_b, name, mats_bob, smooth=True, edge_split_deg=50.0)
        child_obj.location = pivot_pos
        child_obj.parent = base_obj
        children.append(child_obj)

    return base_obj, [base_obj] + children


def _build_cat_ear_bmesh(side: float, cyber: bool = False):
    """Sculpt a clean, expressive, forward-cupped stylized cat ear with origin at its base center.

    side = +1.0 for ear_l (+X), -1.0 for ear_r (-X).
    mat_idx 0 = outer shell, 1 = inner ear (pink or 'glow'), 2 = optional cyber trim.
    """
    bm = bmesh.new()

    if not cyber:
        # Classic plump, cute rounded cat ear (rush)
        h_ear = 0.072
        w_base = 0.028
        d_back = 0.021
        lean_x = 0.018 * side
        cup_y = -0.005
        stations = [
            (0.00, 0.94, 0.92, 0.36, 0.14),
            (0.20, 0.98, 1.00, 0.46, 0.36),
            (0.48, 0.80, 0.88, 0.42, 0.40),
            (0.74, 0.52, 0.65, 0.30, 0.25),
            (0.91, 0.26, 0.38, 0.16, 0.06),
            (1.00, 0.09, 0.16, 0.07, 0.00),
        ]
    else:
        # Sleeker, taller, crisper cyber-cat ear (redline)
        h_ear = 0.086
        w_base = 0.029
        d_back = 0.022
        lean_x = 0.023 * side
        cup_y = -0.006
        stations = [
            (0.00, 0.92, 0.92, 0.38, 0.16),
            (0.22, 0.95, 1.00, 0.48, 0.42),
            (0.50, 0.72, 0.84, 0.44, 0.46),
            (0.76, 0.42, 0.56, 0.30, 0.28),
            (0.92, 0.18, 0.28, 0.14, 0.07),
            (1.00, 0.05, 0.11, 0.04, 0.00),
        ]

    rings = []
    yaw = math.radians(-14.0 * side)
    # Positive roll around +Y tilts +Z outward toward +X, matching the headband arch tangent cleanly!
    roll = math.radians(24.0 * side)
    rot_m = Euler((math.radians(4.0), roll, yaw), "XYZ").to_matrix()

    for u, ws, bd, frd, irec in stations:
        # Since rot_m tilts base by 24 deg outward, keep lean_x subtle so ears stand perky & balanced
        cx = lean_x * 0.45 * (u ** 1.1)
        cy = cup_y * (u ** 1.2)
        cz = h_ear * u
        hw = w_base * ws
        db = d_back * bd
        df = d_back * frd
        dy_in = d_back * irec

        outer_notch = -0.0028 if (0.35 < u < 0.60 and cyber) else 0.0
        raw = [
            (-hw * 0.82, -df * 0.92),
            (-hw * 0.50, -df * 0.22 + dy_in),
            (0.0,        +dy_in * 1.12),
            (+hw * 0.50, -df * 0.22 + dy_in),
            (+hw * 0.82, -df * 0.92),
            (+hw * 1.00 + (outer_notch if side > 0 else 0.0), -df * 0.15),
            (+hw * 0.72, +db * 0.72),
            (0.0,        +db * 1.05),
            (-hw * 0.72, +db * 0.72),
            (-hw * 1.00 - (outer_notch if side < 0 else 0.0), -df * 0.15),
        ]
        row = []
        for lx, ly in raw:
            # Blend from arch-tangent base orientation (u=0) smoothly into upright ear (u=1)
            p_base_rot = rot_m @ Vector((lx, ly, 0.0))
            p_up_rot = Euler((math.radians(4.0), math.radians(8.0 * side), yaw), "XYZ").to_matrix() @ Vector((lx, ly, 0.0))
            p = Vector((cx, cy, cz)) + p_base_rot.lerp(p_up_rot, min(1.0, u * 1.3))
            row.append(bm.verts.new(p))
        rings.append(row)

    pn = len(rings[0])
    for r in range(len(rings) - 1):
        r0, r1 = rings[r], rings[r + 1]
        # Start inner color cleanly above the headband collar (r >= 1) so no pink/glow leaks under headband!
        is_inner_band = (r >= 1 and r <= 3)
        for k in range(pn):
            k1 = (k + 1) % pn
            f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
            if is_inner_band and k in (1, 2):
                f.material_index = 1
            elif cyber and k in (0, 3) and r in (1, 2):
                f.material_index = 2
            else:
                f.material_index = 0

    f_base = bm.faces.new(list(reversed(rings[0])))
    f_base.material_index = 0
    f_tip = bm.faces.new(rings[-1])
    f_tip.material_index = 0

    # For cyber glow ears, add a crisp recessed glowing inner core triangle cleanly INSIDE the ear frame!
    if cyber:
        up_rot = Euler((math.radians(4.0), math.radians(10.0 * side), yaw), "XYZ").to_matrix()
        glow_pts = [
            Vector((lean_x * 0.45 * 0.26, cup_y * 0.26, h_ear * 0.24)) + up_rot @ Vector((-w_base * 0.34, 0.0018, 0.0)),
            Vector((lean_x * 0.45 * 0.26, cup_y * 0.26, h_ear * 0.24)) + up_rot @ Vector((+w_base * 0.34, 0.0018, 0.0)),
            Vector((lean_x * 0.45 * 0.76, cup_y * 0.76, h_ear * 0.76)) + up_rot @ Vector((0.0, 0.0022, 0.0)),
        ]
        fwd_dir = (up_rot @ Vector((0.0, -1.0, 0.0))).normalized()
        v_back = [bm.verts.new(p) for p in glow_pts]
        v_front = [bm.verts.new(p + fwd_dir * 0.0040) for p in glow_pts]
        f_gf = bm.faces.new((v_front[0], v_front[2], v_front[1]))
        f_gf.material_index = 1
        for k in range(3):
            k1 = (k + 1) % 3
            fs = bm.faces.new((v_back[k], v_back[k1], v_front[k1], v_front[k]))
            fs.material_index = 1

    return bm


def build_cat_ears(head: HeadSurface):
    """[rush] Classic matte-black cat-ear headband with sakura-pink inner ears ('ear_l', 'ear_r')."""
    m_outer = make_mat("cat_black", "#1b1c24", roughness=0.45, coat=0.15)
    m_pink = make_mat("cat_pink", "#ff5c93", roughness=0.58)
    mats = [m_outer, m_pink]

    bm = bmesh.new()
    add_conformed_headband(
        bm, head, max_angle_deg=72.0, steps=22,
        half_width=0.0110, inner_clr=0.0036, thickness=0.0078,
        y_offset=0.003, tilt_y=0.0, mat_idx=0, taper_ends=0.65,
    )
    base_obj = bm_to_obj(bm, "cat_ears", [m_outer], smooth=True, edge_split_deg=48.0)

    children = []
    for side, name in ((1.0, "ear_l"), (-1.0, "ear_r")):
        ang = math.radians(36.0) * side
        hit, _ = head.arch_hit(ang, y_offset=0.003, z_pivot=0.145)
        out = (hit - Vector((0.0, 0.003, 0.145))).normalized()
        pivot_pos = hit + out * 0.0095
        bm_e = _build_cat_ear_bmesh(side=side, cyber=False)
        ear_obj = bm_to_obj(bm_e, name, mats, smooth=True, edge_split_deg=52.0)
        ear_obj.location = pivot_pos
        ear_obj.parent = base_obj
        children.append(ear_obj)

    return base_obj, [base_obj] + children


def build_frog_hat(head: HeadSurface):
    """[rush] Kawaii frog bucket hat with two big bulbous forward-facing eyes on top."""
    m_green = make_mat("frog_green", "#22a538", roughness=0.65)
    m_mint = make_mat("frog_mint", "#74e38c", roughness=0.70)
    m_white = make_mat("frog_white", "#f8fafc", roughness=0.18, coat=0.4)
    m_pupil = make_mat("frog_pupil", "#0f1115", roughness=0.08, coat=0.7)
    m_blush = make_mat("frog_blush", "#fb6f88", roughness=0.62)
    mats = [m_green, m_mint, m_white, m_pupil, m_blush]

    bm = bmesh.new()
    _add_bucket_hat_mesh(bm, head, segs=28, crown_top_z=0.274,
                         brim_width_front=0.048, brim_width_side=0.042,
                         brim_drop=0.023, wave_amp=0.0028,
                         crown_mat=0, band_mat=0, under_mat=1)

    # Cute curved frog smile right on the front crown between the rosy cheeks!
    smile_pts = []
    for k in range(11):
        t = -1.0 + 2.0 * k / 10.0
        th = t * 0.34
        # Curve upward at corners for an adorable happy smile on front crown
        phi = 0.56 + 0.07 * (t * t)
        hit, _ = head.dome_hit(th, phi)
        d_out = (hit - head.anchor).normalized()
        smile_pts.append(hit + d_out * 0.0145)
    add_tube_along_curve(bm, smile_pts, 0.0028, segs=6, mat_idx=3)

    # Rosy pink blush ovals flanking the smile on front-left & front-right of crown
    for side in (-1.0, 1.0):
        th = 0.52 * side
        hit, _ = head.dome_hit(th, 0.59)
        d_out = (hit - head.anchor).normalized()
        p_blush = hit + d_out * 0.0125
        rot_b = Euler((0.0, 0.0, th), "XYZ")
        add_uv_sphere(bm, p_blush, (0.013, 0.005, 0.0085), segs=9, rings=5, mat_idx=4, rot=rot_b)

    # Two BIG bulbous frog eyes perched proudly on top of the front-upper crown, facing forward (-Y)!
    for side in (-1.0, 1.0):
        eye_center = Vector((0.042 * side, -0.020, 0.278))
        add_uv_sphere(bm, eye_center, (0.031, 0.028, 0.031), segs=14, rings=8, mat_idx=0)
        sclera_pos = eye_center + Vector((0.002 * side, -0.011, 0.002))
        add_uv_sphere(bm, sclera_pos, (0.0235, 0.020, 0.0235), segs=12, rings=8, mat_idx=2)
        pupil_pos = sclera_pos + Vector((0.001 * side, -0.0145, 0.001))
        add_uv_sphere(bm, pupil_pos, (0.0125, 0.0085, 0.0135), segs=10, rings=6, mat_idx=3)
        catch_pos = pupil_pos + Vector((0.005, -0.0072, 0.0055))
        add_uv_sphere(bm, catch_pos, 0.0038, segs=7, rings=5, mat_idx=2)

    obj = bm_to_obj(bm, "frog_hat", mats, smooth=True, edge_split_deg=50.0)
    return obj, [obj]


def build_traffic_cone(head: HeadSurface):
    """[rush] Hilarious chunky safety-orange traffic cone with curved rubber base & reflective stripes."""
    m_orange = make_mat("cone_orange", "#f95300", roughness=0.40, coat=0.25)
    m_stripe = make_mat("cone_white", "#f5f7fa", roughness=0.20, metallic=0.10, coat=0.55)
    m_rubber = make_mat("cone_rubber", "#1c1f26", roughness=0.78)
    mats = [m_orange, m_stripe, m_rubber]

    bm = bmesh.new()

    # Jaunty subtle comedic tilt (3 deg side, 3 deg back)
    tilt = Euler((math.radians(-3.0), math.radians(3.0), 0.0), "XYZ")
    tilt_m = tilt.to_matrix()
    base_center = Vector((0.0, 0.006, 0.228))
    ax_x = (tilt_m @ Vector((1.0, 0.0, 0.0))).normalized()
    ax_y = (tilt_m @ Vector((0.0, 1.0, 0.0))).normalized()
    ax_z = (tilt_m @ Vector((0.0, 0.0, 1.0))).normalized()

    # 1. Weighted rounded-square rubber base gently saddled over the helmet crown (zero floating corners!)
    # Sample a 28-segment superellipse (rounded square) around the crown
    b_segs = 28
    base_half = 0.084
    base_rings = []
    # (radial_scale, z_off, mat_idx)
    b_stations = [
        (0.62, -0.012, 2),  # snug inner collar hugging the helmet crown!
        (0.96, -0.014, 2),  # underside outer edge
        (1.00, -0.008, 2),  # bottom bevel
        (1.00, +0.004, 2),  # side wall
        (0.95, +0.011, 2),  # top bevel edge
        (0.74, +0.014, 2),  # step to cone root
    ]
    for r_sc, z_off, _ in b_stations:
        row = []
        for s in range(b_segs):
            a = 2.0 * math.pi * s / b_segs
            # Superellipse n=4 gives a crisp chunky rounded square!
            ca, sa = math.cos(a), math.sin(a)
            denom = (abs(ca) ** 4 + abs(sa) ** 4) ** 0.25
            sx = (ca / denom) * base_half * r_sc
            sy = (sa / denom) * base_half * 1.06 * r_sc
            # Saddle droop so the rubber base curves smoothly around the dome!
            r2 = sx * sx + sy * sy
            saddle = -0.018 * (r2 / (base_half * base_half))
            pt = base_center + ax_x * sx + ax_y * sy + ax_z * (z_off + saddle)
            # Ensure base never dips into the visor or penetrates the helmet
            sd = head.signed_distance(pt)
            if sd < 0.004:
                pt += (pt - head.anchor).normalized() * (0.004 - sd)
            row.append(bm.verts.new(pt))
        base_rings.append(row)

    for r in range(len(base_rings) - 1):
        r0, r1 = base_rings[r], base_rings[r + 1]
        for s in range(b_segs):
            s1 = (s + 1) % b_segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = 2

    # 2. Tall tapered orange cone rising cleanly from the rubber base with 2 raised reflective white bands!
    c_segs = 28
    cone_h = 0.205
    r_bot = 0.062
    r_top = 0.0185
    c_stations = [
        # (t_height, radius_extra, mat_idx)
        (0.00, 0.000, 0),
        (0.24, 0.000, 0),
        (0.25, 0.0018, 1),  # lower reflective white band
        (0.42, 0.0018, 1),
        (0.43, 0.000, 0),
        (0.56, 0.000, 0),
        (0.57, 0.0018, 1),  # upper reflective white band
        (0.74, 0.0018, 1),
        (0.75, 0.000, 0),
        (0.97, 0.000, 0),
        (1.00, -0.0015, 0),  # rounded top lip outer
        (1.00, -0.0055, 0),  # rounded top lip inner
        (0.92, -0.0065, 2),  # recessed dark hollow cone interior!
    ]
    cone_rings = []
    for t, r_ex, _ in c_stations:
        row = []
        rad = r_bot + (r_top - r_bot) * t + r_ex
        z_local = 0.006 + cone_h * t
        for s in range(c_segs):
            a = 2.0 * math.pi * s / c_segs
            pt = base_center + ax_x * (math.cos(a) * rad) + ax_y * (math.sin(a) * rad) + ax_z * z_local
            row.append(bm.verts.new(pt))
        cone_rings.append(row)

    for r in range(len(cone_rings) - 1):
        r0, r1 = cone_rings[r], cone_rings[r + 1]
        m_id = c_stations[r][2] if r < len(cone_rings) - 2 else 2
        for s in range(c_segs):
            s1 = (s + 1) % c_segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = m_id

    f_hole = bm.faces.new(cone_rings[-1])
    f_hole.material_index = 2

    obj = bm_to_obj(bm, "traffic_cone", mats, smooth=True, edge_split_deg=44.0)
    return obj, [obj]


def build_propeller_beanie(head: HeadSurface):
    """[rush] 6-panel primary-color propeller beanie with vertical spinning child 'prop'."""
    m_red = make_mat("prop_red", "#ef4444", roughness=0.58)
    m_yel = make_mat("prop_yellow", "#facc15", roughness=0.55)
    m_blu = make_mat("prop_blue", "#2563eb", roughness=0.58)
    m_grn = make_mat("prop_green", "#22c55e", roughness=0.58)
    m_metal = make_mat("prop_brass", "#f59e0b", roughness=0.25, metallic=0.80)
    m_blade = make_mat("prop_blade", "#ef4444", roughness=0.32, coat=0.35)
    m_tip = make_mat("prop_tip", "#facc15", roughness=0.32, coat=0.35)
    mats_base = [m_red, m_yel, m_blu, m_grn, m_metal]
    mats_prop = [m_blade, m_tip, m_metal]

    bm = bmesh.new()
    segs = 30  # divisible by 6 -> 5 segments per color panel!
    panel_colors = [0, 1, 2, 3, 0, 1]  # Red, Yellow, Blue, Green, Red, Yellow (no matching neighbors!)

    def phi_rim(th):
        return standard_rim_phi(th, front_phi=0.47, side_phi=0.32, back_phi=0.18)

    def clr_cap(th, u):
        seam = abs(math.sin(th * 3.0))
        return 0.006 + 0.003 * (1.0 - u) + 0.0014 * (seam ** 0.5) * (1.0 - 0.5 * u)

    def panel_mat(s, r):
        panel_i = (s * 6) // segs
        return panel_colors[panel_i % 6]

    add_conformed_dome(bm, head, segs=segs, rings=8, phi_rim_fn=phi_rim,
                       clearance_fn=clr_cap, mat_fn=panel_mat,
                       tuck_inner=True, inner_clearance=0.0032, top_lift=0.009)

    # Chunky sunny-yellow rolled piping band hugging right around the bottom rim
    piping_pts = []
    for s in range(segs):
        th = 2.0 * math.pi * s / segs
        hit, _ = head.dome_hit(th, phi_rim(th) + 0.015)
        d_out = (hit - head.anchor).normalized()
        piping_pts.append(hit + d_out * 0.0095)
    add_tube_along_curve(bm, piping_pts, 0.0068, segs=8, mat_idx=1, closed_loop=True)

    # Top dome button + vertical brass spindle right at the helmet apex (vertical +Z!)
    top_hit, _ = head.dome_hit(0.0, math.pi * 0.5)
    apex_pos = Vector((0.0, top_hit.y, top_hit.z + 0.015))
    add_uv_sphere(bm, apex_pos, (0.017, 0.017, 0.008), segs=16, rings=8, mat_idx=0)
    # Brass spindle post going straight up (+Z)
    add_cone(bm, apex_pos + Vector((0.0, 0.0, 0.012)), 0.0045, 0.0045, 0.020, segs=12, mat_idx=4)

    base_obj = bm_to_obj(bm, "propeller_beanie", mats_base, smooth=True, edge_split_deg=48.0)

    # Moving child: "prop" — origin at exact hub center, vertical +Z spin axis (+Y in Godot)!
    prop_pivot = apex_pos + Vector((0.0, 0.0, 0.022))
    bm_p = bmesh.new()

    # Central spinner hub + glossy cap
    add_cone(bm_p, Vector((0.0, 0.0, 0.0)), 0.010, 0.009, 0.010, segs=14, mat_idx=2)
    add_uv_sphere(bm_p, Vector((0.0, 0.0, 0.006)), (0.0095, 0.0095, 0.007), segs=14, rings=8, mat_idx=1)

    # Two chunky sculpted aerodynamic twisted blades along +X and -X
    for side in (-1.0, 1.0):
        # Blade stations: (radius, chord_half, thickness_half, pitch_deg, mat_idx)
        b_stations = [
            (0.006, 0.0065, 0.0034, 20.0, 0),
            (0.022, 0.0128, 0.0030, 18.0, 0),
            (0.044, 0.0168, 0.0026, 15.0, 0),
            (0.060, 0.0158, 0.0022, 13.0, 1),  # yellow tip stripe!
            (0.072, 0.0110, 0.0018, 12.0, 1),
            (0.078, 0.0040, 0.0013, 12.0, 1),
        ]
        b_rings = []
        for rad, ch, thk, pitch_deg, _ in b_stations:
            # 6-point rounded airfoil cross-section in YZ, pitched around X
            p_rad = math.radians(pitch_deg * side)
            cp, sp = math.cos(p_rad), math.sin(p_rad)
            prof = [
                (0.0, -ch, 0.0),
                (0.0, -ch * 0.45, +thk),
                (0.0, +ch * 0.45, +thk),
                (0.0, +ch, 0.0),
                (0.0, +ch * 0.45, -thk),
                (0.0, -ch * 0.45, -thk),
            ]
            row = []
            for _, ly, lz in prof:
                ry = ly * cp - lz * sp
                rz = ly * sp + lz * cp
                row.append(bm_p.verts.new(Vector((side * rad, ry, rz))))
            b_rings.append(row)

        for r in range(len(b_rings) - 1):
            r0, r1 = b_rings[r], b_rings[r + 1]
            m_id = b_stations[r + 1][4]
            for k in range(6):
                k1 = (k + 1) % 6
                if side > 0:
                    f = bm_p.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
                else:
                    f = bm_p.faces.new((r0[k1], r0[k], r1[k], r1[k1]))
                f.material_index = m_id
        f_tip = bm_p.faces.new(b_rings[-1] if side > 0 else list(reversed(b_rings[-1])))
        f_tip.material_index = 1

    prop_obj = bm_to_obj(bm_p, "prop", mats_prop, smooth=True, edge_split_deg=50.0)
    prop_obj.location = prop_pivot
    prop_obj.parent = base_obj

    return base_obj, [base_obj, prop_obj]


def build_halo(head: HeadSurface):
    """[redline] Floating luminous halo ring with 'glow' material slot & bezel clasps (child 'ring')."""
    m_glow = get_glow_mat()
    m_clasp = make_mat("halo_titanium", "#232630", roughness=0.28, metallic=0.82, coat=0.2)
    mats = [m_glow, m_clasp]

    # Empty root at Head bone (0, 0, 0) so 'ring' is cleanly a child object with origin at ring center!
    root_obj = bpy.data.objects.new("halo", None)
    root_obj.empty_display_type = "PLAIN_AXES"
    root_obj.empty_display_size = 0.05
    bpy.context.scene.collection.objects.link(root_obj)

    top_hit, _ = head.dome_hit(0.0, math.pi * 0.5)
    ring_center = Vector((0.0, 0.008, top_hit.z + 0.054))  # floats ~5.4cm cleanly above crown apex

    bm = bmesh.new()
    # Sculpted luminous primary ring (beveled octagonal/hexagonal rounded cross-section)
    major_r = 0.090
    segs = 36
    # 8-point sculpted beveled cross-section (slightly taller & crisper than a generic tube!)
    prof = [
        (0.0115, 0.000),
        (0.0082, +0.0068),
        (0.0000, +0.0095),
        (-0.0082, +0.0068),
        (-0.0115, 0.000),
        (-0.0082, -0.0068),
        (0.0000, -0.0095),
        (0.0082, -0.0068),
    ]
    rings = []
    for s in range(segs):
        a = 2.0 * math.pi * s / segs
        ca, sa = math.cos(a), math.sin(a)
        row = []
        for dr, dz in prof:
            r = major_r + dr
            row.append(bm.verts.new(Vector((ca * r, sa * r, dz))))
        rings.append(row)

    for s in range(segs):
        s1 = (s + 1) % segs
        r0, r1 = rings[s], rings[s1]
        for k in range(len(prof)):
            k1 = (k + 1) % len(prof)
            f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
            f.material_index = 0  # "glow"!

    # 4 sleek Bezel watch-notched dark-titanium clasp brackets around cardinal points
    for i in range(4):
        a = math.pi * 0.25 + i * math.pi * 0.5
        ca, sa = math.cos(a), math.sin(a)
        pos = Vector((ca * (major_r + 0.002), sa * (major_r + 0.002), 0.0))
        rot = Euler((0.0, 0.0, a), "XYZ")
        add_box(bm, pos, (0.024, 0.015, 0.023), mat_idx=1, rot=rot, bevel=0.0025, bevel_segs=2)

    ring_obj = bm_to_obj(bm, "ring", mats, smooth=True, edge_split_deg=44.0)
    ring_obj.location = ring_center
    ring_obj.parent = root_obj

    return root_obj, [root_obj, ring_obj]


def build_cat_ears_glow(head: HeadSurface):
    """[redline] Cyber-tech cat ears with glowing inner ears ('glow' slot, children 'ear_l', 'ear_r')."""
    m_outer = make_mat("cyber_obsidian", "#171820", roughness=0.34, metallic=0.35, coat=0.30)
    m_glow = get_glow_mat()
    m_trim = make_mat("cyber_gunmetal", "#3d4352", roughness=0.30, metallic=0.72)
    mats = [m_outer, m_glow, m_trim]

    bm = bmesh.new()
    # Sleek beveled tech headband hugging helmet arch (stops cleanly above ear rings!)
    add_conformed_headband(
        bm, head, max_angle_deg=72.0, steps=22,
        half_width=0.0115, inner_clr=0.0038, thickness=0.0090,
        y_offset=0.003, tilt_y=0.0, mat_idx=0, taper_ends=0.70, inner_mat_idx=2,
    )

    # Small glowing temple accent pips near the lower ends of the cyber headband
    for side in (-1.0, 1.0):
        hit, _ = head.arch_hit(math.radians(64.0) * side, y_offset=0.003, z_pivot=0.145)
        out = (hit - Vector((0.0, 0.003, 0.145))).normalized()
        pip_pos = hit + out * 0.0120
        rot_p = Euler((0.0, math.radians(64.0 * side), 0.0), "XYZ")
        add_box(bm, pip_pos, (0.008, 0.011, 0.005), mat_idx=1, rot=rot_p, bevel=0.001, bevel_segs=1)

    base_obj = bm_to_obj(bm, "cat_ears_glow", mats, smooth=True, edge_split_deg=42.0)

    children = []
    for side, name in ((1.0, "ear_l"), (-1.0, "ear_r")):
        ang = math.radians(36.0) * side
        hit, _ = head.arch_hit(ang, y_offset=0.003, z_pivot=0.145)
        out = (hit - Vector((0.0, 0.003, 0.145))).normalized()
        pivot_pos = hit + out * 0.0102
        bm_e = _build_cat_ear_bmesh(side=side, cyber=True)
        ear_obj = bm_to_obj(bm_e, name, mats, smooth=True, edge_split_deg=44.0)
        ear_obj.location = pivot_pos
        ear_obj.parent = base_obj
        children.append(ear_obj)

    return base_obj, [base_obj] + children


# Ordered catalog of ALL 14 hats (grouped cleanly by tier: still -> drift -> rush -> redline)
HATS_CATALOG = [
    # still (4)
    ("beanie",           "still",   build_beanie),
    ("backwards_cap",    "still",   build_backwards_cap),
    ("headphones",       "still",   build_headphones),
    ("bandana",          "still",   build_bandana),
    # drift (4)
    ("bucket_hat",       "drift",   build_bucket_hat),
    ("party_hat",        "drift",   build_party_hat),
    ("bear_beanie",      "drift",   build_bear_beanie),
    ("antennae",         "drift",   build_antennae),
    # rush (4)
    ("cat_ears",         "rush",    build_cat_ears),
    ("frog_hat",         "rush",    build_frog_hat),
    ("traffic_cone",     "rush",    build_traffic_cone),
    ("propeller_beanie", "rush",    build_propeller_beanie),
    # redline (2)
    ("halo",             "redline", build_halo),
    ("cat_ears_glow",    "redline", build_cat_ears_glow),
]


# ======================================================================================
# 5. Export, Triangle Counting, Lighting, Icon Rendering & Contact Sheet Stitching
# ======================================================================================
def count_evaluated_tris(objs):
    """Count exact triangles after modifiers (e.g. EdgeSplit) as exported to GLB."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total = 0
    for o in objs:
        if o.type != "MESH":
            continue
        eo = o.evaluated_get(depsgraph)
        me = eo.to_mesh()
        total += sum(len(p.vertices) - 2 for p in me.polygons)
        eo.to_mesh_clear()
    return total


def export_hat_glb(hat_id: str, objs: list, out_path: str):
    """Export hat objects at origin (0,0,0) = Head bone, +Y up, +Z forward."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_viewport = False
        o.hide_render = False
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_normals=True,
        export_texcoords=False,
        export_animations=False,
    )


def world_bounds(objs):
    """Compute world-space axis-aligned bounding box of a list of objects."""
    pts = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type != "MESH":
            continue
        eo = o.evaluated_get(depsgraph)
        mw = eo.matrix_world
        for corner in eo.bound_box:
            pts.append(mw @ Vector(corner))
    if not pts:
        return Vector((0, 0, 0)), Vector((0.1, 0.1, 0.1))
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def setup_studio(scene, target_pt: Vector):
    """Set up fast, bright, clean EEVEE studio lighting + camera."""
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16

    w = bpy.data.worlds.new("HatStudioWorld")
    scene.world = w
    if not w.use_nodes:
        w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.085, 0.098, 0.125, 1.0)
    bg.inputs[1].default_value = 0.85

    lights = []
    for name, offset, energy, size, col in (
        ("key",  Vector((0.95, -1.25, 0.85)), 44, 0.90, (1.00, 0.99, 0.97)),
        ("fill", Vector((-1.15, -0.85, 0.35)), 18, 1.15, (0.86, 0.93, 1.00)),
        ("rim",  Vector((-0.40,  1.25, 0.70)), 42, 0.85, (0.96, 0.99, 1.00)),
        ("top",  Vector((0.00,  -0.15, 1.20)), 10, 1.00, (1.00, 1.00, 1.00)),
    ):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        ld.color = col
        lo = bpy.data.objects.new(name, ld)
        lo.location = target_pt + offset
        lo.rotation_mode = "QUATERNION"
        lo.rotation_quaternion = (target_pt - lo.location).to_track_quat("-Z", "Y")
        scene.collection.objects.link(lo)
        lights.append((lo, offset))

    cd = bpy.data.cameras.new("HatCam")
    cd.clip_start = 0.01
    cd.clip_end = 50.0
    cam = bpy.data.objects.new("HatCam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam, cd, lights


def retarget_lights(lights, target_pt: Vector):
    for lo, offset in lights:
        lo.location = target_pt + offset
        lo.rotation_quaternion = (target_pt - lo.location).to_track_quat("-Z", "Y")


def aim_camera(cam, cd, loc: Vector, tgt: Vector, lens: float = 65.0):
    cd.type = "PERSP"
    cd.lens = lens
    cam.location = loc
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (tgt - loc).to_track_quat("-Z", "Y")


def render_to_array(scene, filepath: str, res_x: int, res_y: int, transparent: bool = False):
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.film_transparent = transparent
    scene.render.filepath = filepath
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(filepath)
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(res_y, res_x, 4)
    bpy.data.images.remove(img)
    return arr


def save_rgba_png(arr: np.ndarray, filepath: str):
    h, w, _ = arr.shape
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    img = bpy.data.images.new("_sheet_out", w, h, alpha=True)
    img.pixels.foreach_set(np.clip(arr, 0.0, 1.0).ravel())
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def remove_objs(objs: list):
    for o in objs:
        mesh_data = o.data if o.type == "MESH" else None
        bpy.data.objects.remove(o, do_unlink=True)
        if mesh_data is not None and mesh_data.users == 0:
            bpy.data.meshes.remove(mesh_data)


# ======================================================================================
# 6. Main Pipeline
# ======================================================================================
def main():
    os.makedirs(OUT_GLB_DIR, exist_ok=True)
    os.makedirs(OUT_ICON_DIR, exist_ok=True)
    os.makedirs(OUT_QA_DIR, exist_ok=True)
    # Remove any stale temp renders from previous interrupted runs
    for fn in os.listdir(OUT_QA_DIR):
        if fn.startswith("_tmp_") or fn.startswith("_chk_"):
            os.remove(os.path.join(OUT_QA_DIR, fn))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=COURIER_GLB)

    # Remove stray helper object if present in courier.glb
    if "Icosphere" in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects["Icosphere"], do_unlink=True)

    arm = bpy.data.objects["Armature"]
    head_obj = bpy.data.objects["head"]
    head_bone = arm.data.bones["Head"]
    head_origin = arm.matrix_world @ head_bone.head_local
    courier_objs = [o for o in bpy.data.objects if o.type in ("MESH", "ARMATURE")]

    head_surf = HeadSurface(head_obj, head_origin)

    print("=== COURIER HEAD FIT REFERENCE ===")
    print(f"Head bone world (Blender Z-up): {tuple(round(v, 4) for v in head_origin)}")
    print(f"Head bounds (Head-local Blender): X=[{head_surf.min_pt.x:.4f},{head_surf.max_pt.x:.4f}] "
          f"Y=[{head_surf.min_pt.y:.4f},{head_surf.max_pt.y:.4f}] Z=[{head_surf.min_pt.z:.4f},{head_surf.max_pt.z:.4f}]")
    print(f"Visor bounds (Head-local Blender): Y=[{head_surf.visor_min.y:.4f},{head_surf.visor_max.y:.4f}] "
          f"Z=[{head_surf.visor_min.z:.4f},{head_surf.visor_max.z:.4f}] -> Face points -Y (Blender) = +Z (glTF/Godot)")

    sc = bpy.context.scene
    cam, cd, lights = setup_studio(sc, head_origin + Vector((0.0, 0.0, 0.16)))

    sheet_tiles = []
    check_rows = []
    summary_rows = []

    tile_w, tile_h = 320, 340
    render_h = 304  # bottom 36px reserved for crisp label bar

    for hat_id, tier, builder_fn in HATS_CATALOG:
        # 1. Build hat in Head-bone-local space (origin = (0, 0, 0))
        root_obj, hat_objs = builder_fn(head_surf)
        bpy.context.view_layer.update()

        tris = count_evaluated_tris(hat_objs)
        min_sd, max_sd, inside_n, total_v = head_surf.audit_objects(hat_objs)

        # 2. Export GLB at origin (0, 0, 0)
        glb_path = os.path.join(OUT_GLB_DIR, f"{hat_id}.glb")
        export_hat_glb(hat_id, hat_objs, glb_path)

        # 3. Render 256x256 transparent icon (front 3/4 view, hat only)
        for co in courier_objs:
            co.hide_render = True
        mn, mx = world_bounds(hat_objs)
        ctr = (mn + mx) * 0.5
        ext = mx - mn
        radius = max(ext.x, ext.y, ext.z) * 0.55
        # Front-left 3/4 view matching courier face direction (-Y front, +X left)
        view_dir = Vector((0.52, -0.82, 0.30)).normalized()
        lens = 68.0
        # Camera distance so hat comfortably fills ~78% of 256x256 icon
        fov_half = math.atan(18.0 / lens)  # default 36mm sensor -> half-width 18mm
        cam_dist = (radius / math.sin(fov_half)) * 1.24
        retarget_lights(lights, ctr)
        aim_camera(cam, cd, ctr + view_dir * cam_dist, ctr, lens=lens)
        icon_path = os.path.join(OUT_QA_DIR, f"{hat_id}.png")
        sc.render.resolution_x = 256
        sc.render.resolution_y = 256
        sc.render.film_transparent = True
        sc.render.filepath = icon_path
        bpy.ops.render.render(write_still=True)
        shutil.copy2(icon_path, os.path.join(OUT_ICON_DIR, f"{hat_id}.png"))

        # 4. Mount hat ON courier's head at Head bone world origin (zero offset!)
        for co in courier_objs:
            co.hide_render = False
        root_obj.location = head_origin.copy()
        bpy.context.view_layer.update()

        # Compute framing target that always includes head + tall hats cleanly
        _, hat_mx = world_bounds(hat_objs)
        top_z = max(head_origin.z + 0.29, hat_mx.z + 0.03)
        bot_z = head_origin.z - 0.04
        tgt = Vector((0.0, 0.0, (top_z + bot_z) * 0.5))
        span = max(0.35, (top_z - bot_z) * 1.18)
        cam_d = (span * 0.5 / math.tan(math.atan(18.0 / 68.0))) * 1.06

        retarget_lights(lights, tgt)
        # Front three-quarter view ON courier's head
        v3q = Vector((0.46, -0.84, 0.24)).normalized()
        aim_camera(cam, cd, tgt + v3q * cam_d, tgt, lens=68.0)
        tmp_tile = os.path.join(OUT_QA_DIR, f"_tmp_{hat_id}.png")
        tile_rgb = render_to_array(sc, tmp_tile, tile_w, render_h, transparent=False)
        if os.path.exists(tmp_tile):
            os.remove(tmp_tile)

        # Assemble labeled contact-sheet cell (bottom 36px dark bar + tier color accent + hat id)
        cell = np.zeros((tile_h, tile_w, 4), dtype=np.float32)
        cell[36:, :, :] = tile_rgb
        # Dark slate footer bar
        cell[:36, :, 0] = 0.075
        cell[:36, :, 1] = 0.082
        cell[:36, :, 2] = 0.102
        cell[:36, :, 3] = 1.0
        # Colored tier stripe across top of footer bar (4px tall)
        tc = hex_to_srgb_f(TIER_HEX[tier])
        cell[32:36, :, 0] = tc[0]
        cell[32:36, :, 1] = tc[1]
        cell[32:36, :, 2] = tc[2]
        # Draw hat id (left) and tier tag (right)
        draw_text_rgba(cell, hat_id, 10, tile_h - 24, (0.96, 0.97, 0.99), scale=2)
        tier_x = tile_w - len(tier) * 12 - 10
        draw_text_rgba(cell, tier, tier_x, tile_h - 24, tc, scale=2)
        # Subtle 1px dark border around tile
        cell[0, :, :3] = 0.03
        cell[-1, :, :3] = 0.03
        cell[:, 0, :3] = 0.03
        cell[:, -1, :3] = 0.03
        sheet_tiles.append(cell)

        # Optional multi-angle diagnostic strip (front, side, back, top) if requested via env var
        if CHECK_SHEET_PATH:
            row_views = []
            c_res = 140
            for vname, vdir in (
                ("front", Vector((0.0, -1.0, 0.04)).normalized()),
                ("side",  Vector((1.0,  0.0, 0.04)).normalized()),
                ("top",   Vector((0.0, -0.18, 0.98)).normalized()),
            ):
                aim_camera(cam, cd, tgt + vdir * cam_d, tgt, lens=68.0)
                tmp_c = os.path.join(OUT_QA_DIR, f"_chk_{hat_id}_{vname}.png")
                arr_c = render_to_array(sc, tmp_c, c_res, c_res, transparent=False)
                if os.path.exists(tmp_c):
                    os.remove(tmp_c)
                if vname == "front":
                    draw_text_rgba(arr_c, hat_id, 6, 8, (1.0, 1.0, 1.0), scale=2)
                row_views.append(arr_c)
            check_rows.append(np.concatenate(row_views, axis=1))

        # Record summary
        child_names = [o.name for o in hat_objs if o is not root_obj]
        mat_names = sorted({m.name for o in hat_objs if o.type == "MESH" for m in o.data.materials if m})
        summary_rows.append((hat_id, tier, tris, min_sd * 1000.0, inside_n, total_v, child_names, mat_names))
        print(f"  [{tier:7s}] {hat_id:18s} tris={tris:4d}  min_clr={min_sd*1000:+5.1f}mm "
              f"(inside={inside_n}/{total_v})  children={child_names}  mats={mat_names}")

        # Clean up hat meshes before building next hat
        remove_objs(hat_objs)

    # 5. Stitch contact sheet qa/out/hats/all.png (5 cols x 3 rows for 14 hats)
    cols = 5
    rows = math.ceil(len(sheet_tiles) / cols)
    sheet_w = cols * tile_w
    sheet_h = rows * tile_h
    sheet = np.zeros((sheet_h, sheet_w, 4), dtype=np.float32)
    sheet[:, :, 0] = 0.065
    sheet[:, :, 1] = 0.072
    sheet[:, :, 2] = 0.090
    sheet[:, :, 3] = 1.0

    for idx, tile in enumerate(sheet_tiles):
        r = idx // cols
        c = idx % cols
        # Bottom-up rows in Blender image arrays: row 0 is at top of sheet
        y_bot = (rows - 1 - r) * tile_h
        x_left = c * tile_w
        sheet[y_bot:y_bot + tile_h, x_left:x_left + tile_w, :] = tile

    all_path = os.path.join(OUT_QA_DIR, "all.png")
    save_rgba_png(sheet, all_path)
    print(f"\nSAVED CONTACT SHEET: {all_path} ({sheet_w}x{sheet_h})")

    if CHECK_SHEET_PATH and check_rows:
        # Stack top-to-bottom (reverse for bottom-up Blender array)
        chk = np.concatenate(list(reversed(check_rows)), axis=0)
        save_rgba_png(chk, CHECK_SHEET_PATH)
        print(f"SAVED MULTI-ANGLE CHECK SHEET: {CHECK_SHEET_PATH} ({chk.shape[1]}x{chk.shape[0]})")

    # Sanity check: assert every hat < 3000 tris
    over = [r for r in summary_rows if r[2] >= 3000]
    if over:
        print("WARNING: hats >= 3000 tris:", [(r[0], r[2]) for r in over])
    else:
        print(f"ALL {len(summary_rows)} HATS BUILT CLEANLY (< 3000 tris each).")


if __name__ == "__main__":
    main()
