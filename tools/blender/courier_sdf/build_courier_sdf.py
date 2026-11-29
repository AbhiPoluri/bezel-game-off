"""Deterministic SDF-based build script for Bezel's white crash-test dummy runner (courier_sdf.glb).

Pipeline:
  1. Pure-NumPy SDF evaluation + Surface Nets all-quad dual meshing with Newton
     isosurface projection (sdf_core.py, parts_sdf.py) -> hi-res smooth sculpts
  2. QEM Collapse decimation to stay below default courier.glb's 19,412 tris,
     followed by exact Newton re-projection onto f(p) = 0
  3. Surface-conformal quartered-circle calibration target medallions (temples,
     chest, outer hips, upper back; zero text, zero glow)
  4. Exact 48-bone mannequin rig + strict cross-group skin isolation + verified
     watch-dock seat (Z = 0.862..0.903 m, r = 27.0 mm, 100% LeftLowerArm)
  5. Optional Cycles METAL texture bake -> assets/characters/courier_sdf_tex/
  6. Game-ready GLB export -> assets/characters/courier_sdf.glb (opt-in BEZEL_COURIER=3)
  7. Optional JPEG studio turnaround & close-up renders

Usage:
  /opt/homebrew/bin/blender -b -P tools/blender/courier_sdf/build_courier_sdf.py -- \\
      --out assets/characters/courier_sdf.glb \\
      --bake-dir assets/characters/courier_sdf_tex \\
      --preview-dir qa/out/courier_sdf/turnaround
"""
import argparse
import json
import math
import os
import sys
import time

import bpy
import bmesh
import numpy as np
from mathutils import Vector

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out", default="")
ap.add_argument("--bake-dir", default="")
ap.add_argument("--bake-size", type=int, default=2048)
ap.add_argument("--bake-out-size", type=int, default=1024)
ap.add_argument("--nobake", action="store_true")
ap.add_argument("--preview-dir", default="")
ap.add_argument("--stats", default="")
args = ap.parse_args(argv)

t_start = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)

import sdf_core as sc
import parts_sdf as ps
import bake_sdf


# ==============================================================================
# 1. Material Setup (Matte-to-Satin Off-White Laboratory Plastic)
# ==============================================================================
def make_shell_material():
    m = bpy.data.materials.new("courier_shell")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.48
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.04
        bsdf.inputs["Coat Roughness"].default_value = 0.35
    return m


# ==============================================================================
# 2. Mesh Construction Helpers (SDF -> Hi-Res -> Decimated Game Mesh + Weights)
# ==============================================================================
def paint_mesh_from_sdf(me, color_and_mat_fn):
    """Evaluate analytic SDF color, roughness, and grip directly onto mesh corners."""
    n_verts = len(me.vertices)
    if n_verts == 0:
        return
    pts = np.empty(n_verts * 3, dtype=np.float32)
    me.vertices.foreach_get("co", pts)
    pts = pts.reshape(-1, 3)

    rgb, rough, grip = color_and_mat_fn(pts)

    n_loops = len(me.loops)
    v_idx = np.empty(n_loops, dtype=np.int32)
    me.loops.foreach_get("vertex_index", v_idx)

    for attr_name in ("Col", "Mat", "Grip"):
        if attr_name in me.color_attributes:
            me.color_attributes.remove(me.color_attributes[attr_name])

    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    col_buf = np.ones((n_loops, 4), dtype=np.float32)
    col_buf[:, :3] = rgb[v_idx]
    col_attr.data.foreach_set("color", col_buf.ravel())

    mat_attr = me.color_attributes.new(name="Mat", type="FLOAT_COLOR", domain="CORNER")
    mat_buf = np.zeros((n_loops, 4), dtype=np.float32)
    mat_buf[:, 0] = rough[v_idx]
    mat_buf[:, 3] = 1.0
    mat_attr.data.foreach_set("color", mat_buf.ravel())

    grip_attr = me.color_attributes.new(name="Grip", type="FLOAT_COLOR", domain="CORNER")
    grip_buf = np.ones((n_loops, 4), dtype=np.float32)
    grip_buf[:, :3] = grip[v_idx][:, None]
    grip_attr.data.foreach_set("color", grip_buf.ravel())


def apply_weights(obj, weight_fn):
    me = obj.data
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


def build_sdf_mesh_object(name, verts, quads, mat, normals=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], quads.tolist())
    me.materials.append(mat)
    # Clean any tiny surface-nets saddle non-manifold normals cleanly
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = smooth
    me.update()
    if normals is not None and len(normals) == len(me.vertices):
        me.normals_split_custom_set_from_vertices(normals.tolist())
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    return obj


def build_medallion_object(name, sdf_fn, mspec, mat):
    verts, faces, fcols = sc.make_target_medallion(
        sdf_fn,
        anchor_hint=mspec["anchor"],
        up_hint=mspec["up"],
        radius=mspec["radius"],
        col_a=mspec["col_a"],
        col_b=mspec["col_b"],
        ring_col=mspec["ring_col"],
    )
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces)
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = False  # crisp flat calibration medallion face!

    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mat_attr = me.color_attributes.new(name="Mat", type="FLOAT_COLOR", domain="CORNER")
    grip_attr = me.color_attributes.new(name="Grip", type="FLOAT_COLOR", domain="CORNER")
    for p, ckey in zip(me.polygons, fcols):
        rgba = (*ps.COLORS[ckey], 1.0)
        for li in p.loop_indices:
            col_attr.data[li].color = rgba
            mat_attr.data[li].color = (0.40, 0.0, 0.0, 1.0)  # satin printed decal, zero glow
            grip_attr.data[li].color = (0.0, 0.0, 0.0, 1.0)

    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    apply_weights(obj, mspec["weight_fn"])
    return obj


def build_ring_object(name, sdf_fn, rspec, mat):
    """Build a crisp, even-width geometric dark elastomer joint ring (never decimated!)."""
    if "fixed_radius" in rspec:
        # Exact circular ball-joint collar ring (e.g. shoulder socket collar on chest flank)
        c = np.asarray(rspec["center"], dtype=np.float32)
        ax = np.asarray(rspec["axis"], dtype=np.float32)
        ax = ax / np.float32(np.linalg.norm(ax) + 1e-12)
        ref = np.array([1.0, 0.0, 0.0], dtype=np.float32) if abs(ax[0]) < 0.85 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
        u = np.cross(ax, ref); u /= np.float32(np.linalg.norm(u) + 1e-12)
        v = np.cross(ax, u); v /= np.float32(np.linalg.norm(v) + 1e-12)
        segs = rspec.get("segs", 24)
        R = np.float32(rspec["fixed_radius"])
        hw = np.float32(rspec["band_width"] * 0.5)
        emb = np.float32(rspec.get("embed", 0.0050))
        angles = np.linspace(0.0, 2.0 * math.pi, segs, endpoint=False, dtype=np.float32)
        dirs = np.cos(angles)[:, None] * u[None, :] + np.sin(angles)[:, None] * v[None, :]
        p_mid = c[None, :] + R * dirs
        p_top_in = p_mid + hw * ax[None, :] - emb * dirs
        p_top_out = p_mid + hw * ax[None, :]
        p_bot_out = p_mid - hw * ax[None, :]
        p_bot_in = p_mid - hw * ax[None, :] - emb * dirs
        verts = np.vstack([p_top_in, p_top_out, p_bot_out, p_bot_in]).astype(np.float32)
        faces, fcols = [], []
        ck = rspec["col_key"]
        for i in range(segs):
            j = (i + 1) % segs
            ti0, to0, bo0, bi0 = i, segs + i, 2 * segs + i, 3 * segs + i
            ti1, to1, bo1, bi1 = j, segs + j, 2 * segs + j, 3 * segs + j
            faces.extend([(ti0, to0, to1, ti1), (to0, bo0, bo1, to1), (bo0, bi0, bi1, bo1)])
            fcols.extend([ck, ck, ck])
        rough = rspec.get("rough", 0.78)
    else:
        verts, faces, fcols, rough = sc.make_seam_ring(
            sdf_fn,
            center=rspec["center"],
            axis=rspec["axis"],
            band_width=rspec["band_width"],
            col_key=rspec["col_key"],
            r_hint=rspec.get("r_hint", 0.06),
            protrude=rspec.get("protrude", 0.0008),
            embed=rspec.get("embed", 0.0038),
            segs=rspec.get("segs", 24),
            rough=rspec.get("rough", 0.78),
        )

    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces)
    me.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True

    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mat_attr = me.color_attributes.new(name="Mat", type="FLOAT_COLOR", domain="CORNER")
    grip_attr = me.color_attributes.new(name="Grip", type="FLOAT_COLOR", domain="CORNER")
    for p, ckey in zip(me.polygons, fcols):
        rgba = (*ps.COLORS[ckey], 1.0)
        for li in p.loop_indices:
            col_attr.data[li].color = rgba
            mat_attr.data[li].color = (rough, 0.0, 0.0, 1.0)
            grip_attr.data[li].color = (0.0, 0.0, 0.0, 1.0)

    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    apply_weights(obj, rspec["weight_fn"])
    return obj


def apply_sole_bisect(obj, z_cut):
    """Insert an exact horizontal edge loop at z_cut so the shoe outsole color is 100% razor-sharp."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(
        bm, geom=geom, plane_co=(0.0, 0.0, z_cut), plane_no=(0.0, 0.0, 1.0),
        clear_inner=False, clear_outer=False,
    )
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.update()

    for attr_name in ("Col", "Mat", "Grip"):
        if attr_name in me.color_attributes:
            me.color_attributes.remove(me.color_attributes[attr_name])
    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    mat_attr = me.color_attributes.new(name="Mat", type="FLOAT_COLOR", domain="CORNER")
    grip_attr = me.color_attributes.new(name="Grip", type="FLOAT_COLOR", domain="CORNER")
    c_white = (*ps.COLORS["dummy_white"], 1.0)
    c_sole = (*ps.COLORS["sole_rubber"], 1.0)
    for p in me.polygons:
        is_sole = p.center.z < z_cut
        is_bottom = p.center.z < 0.008 and p.normal.z < -0.5
        rgba = c_sole if is_sole else c_white
        rough = 0.88 if is_sole else 0.46
        grip = 1.0 if is_bottom else 0.0
        for li in p.loop_indices:
            col_attr.data[li].color = rgba
            mat_attr.data[li].color = (rough, 0.0, 0.0, 1.0)
            grip_attr.data[li].color = (grip, grip, grip, 1.0)


def decimate_and_reproject(hi_obj, part, mat):
    """Clone hi-res SDF mesh, collapse-decimate to target_tris, re-project onto f(p)=0."""
    lo_me = hi_obj.data.copy()
    lo_me.name = part["name"] + "_lo"
    lo_obj = bpy.data.objects.new(lo_me.name, lo_me)
    bpy.context.collection.objects.link(lo_obj)

    hi_tris = sum(len(p.vertices) - 2 for p in lo_me.polygons)
    target = part["target_tris"]
    if hi_tris > target:
        bpy.ops.object.select_all(action="DESELECT")
        lo_obj.select_set(True)
        bpy.context.view_layer.objects.active = lo_obj
        dm = lo_obj.modifiers.new("Dec", "DECIMATE")
        dm.decimate_type = "COLLAPSE"
        dm.ratio = max(0.01, min(1.0, float(target) / float(hi_tris)))
        dm.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier="Dec")

    # Optional horizontal ring cuts (e.g. exact watch-dock seat Z rings so unweighted decimation
    # never collapses intermediate vertices across a zero-curvature cylinder)
    if part.get("bisect_z_list"):
        bm_z = bmesh.new()
        bm_z.from_mesh(lo_obj.data)
        for zc in part["bisect_z_list"]:
            geom = list(bm_z.verts) + list(bm_z.edges) + list(bm_z.faces)
            bmesh.ops.bisect_plane(
                bm_z, geom=geom,
                plane_co=(0.0, 0.0, float(zc)),
                plane_no=(0.0, 0.0, 1.0),
                clear_inner=False, clear_outer=False,
            )
        bmesh.ops.triangulate(bm_z, faces=list(bm_z.faces))
        bm_z.to_mesh(lo_obj.data)
        bm_z.free()
        lo_obj.data.update()

    # Project decimated vertices back onto exact f(p) = 0 so decimation causes zero shrinkage
    me = lo_obj.data
    n_v = len(me.vertices)
    pts = np.empty(n_v * 3, dtype=np.float32)
    me.vertices.foreach_get("co", pts)
    pts = pts.reshape(-1, 3)
    pts_proj = sc.project_to_sdf(part["sdf"], pts, step_cap=part["h"] * 0.6, iters=3)
    me.vertices.foreach_set("co", pts_proj.ravel())

    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.update()

    if "sole_bisect_z" in part:
        apply_sole_bisect(lo_obj, part["sole_bisect_z"])
    else:
        paint_mesh_from_sdf(me, part["color_and_mat"])
    apply_weights(lo_obj, part["weight_fn"])
    return lo_obj


# ==============================================================================
# 3. Build All 6 View Groups
# ==============================================================================
mat_shell = make_shell_material()
rig = ps.build_armature()
specs = ps.all_group_specs()

hires = {s["group"]: [] for s in specs}
game = {s["group"]: [] for s in specs}
hi_total_tris = 0

for s in specs:
    grp = s["group"]
    for part in s["parts"]:
        t0 = time.time()
        verts, quads, nrms = sc.mesh_sdf(
            part["sdf"], part["bmin"], part["bmax"], h=part["h"],
            newton_iters=3, smooth_iters=2,
        )
        hi_obj = build_sdf_mesh_object(part["name"] + "_hi", verts, quads, mat_shell, normals=nrms, smooth=True)
        if "sole_bisect_z" in part:
            apply_sole_bisect(hi_obj, part["sole_bisect_z"])
        else:
            paint_mesh_from_sdf(hi_obj.data, part["color_and_mat"])
        hi_t = sum(len(p.vertices) - 2 for p in hi_obj.data.polygons)
        hi_total_tris += hi_t
        hires[grp].append(hi_obj)

        lo_obj = decimate_and_reproject(hi_obj, part, mat_shell)
        lo_t = sum(len(p.vertices) - 2 for p in lo_obj.data.polygons)
        game[grp].append(lo_obj)

        # Attach crisp geometric dark joint seam rings (both hi-res for AO/rough bake and game mesh)
        for ri, rspec in enumerate(part.get("rings", [])):
            r_hi = build_ring_object(f"{part['name']}_ring_{ri}_hi", part["sdf"], rspec, mat_shell)
            r_lo = build_ring_object(f"{part['name']}_ring_{ri}_lo", part["sdf"], rspec, mat_shell)
            hires[grp].append(r_hi)
            game[grp].append(r_lo)

        # Attach conformal calibration target medallions (both hi-res for AO bake and game mesh)
        for mi, mspec in enumerate(part["medallions"]):
            m_hi = build_medallion_object(f"{part['name']}_med_{mi}_hi", part["sdf"], mspec, mat_shell)
            m_lo = build_medallion_object(f"{part['name']}_med_{mi}_lo", part["sdf"], mspec, mat_shell)
            hires[grp].append(m_hi)
            game[grp].append(m_lo)

        print(f"  [{grp:5s}] {part['name']:20s}: hi={hi_t:6,d} -> lo={lo_t:5,d} tris ({time.time() - t0:.2f}s)")

# Join game parts into the exact 6 named view groups
final_meshes = []
for s in specs:
    grp = s["group"]
    objs = game[grp]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = o.data.name = grp
    o.parent = rig
    md = o.modifiers.new("Armature", "ARMATURE")
    md.object = rig
    final_meshes.append(o)


# ==============================================================================
# 4. Contract Verification (Height, Budget, Cross-Group Isolation, Watch Dock)
# ==============================================================================
def count_tris(objs):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)


all_cos = [o.matrix_world @ v.co for o in final_meshes for v in o.data.vertices]
min_v = Vector((min(c.x for c in all_cos), min(c.y for c in all_cos), min(c.z for c in all_cos)))
max_v = Vector((max(c.x for c in all_cos), max(c.y for c in all_cos), max(c.z for c in all_cos)))
dims = max_v - min_v
print(f"BBOX: min=({min_v.x:.4f}, {min_v.y:.4f}, {min_v.z:.4f}) "
      f"max=({max_v.x:.4f}, {max_v.y:.4f}, {max_v.z:.4f}) "
      f"dims=({dims.x:.4f}, {dims.y:.4f}, {dims.z:.4f}) m")

# Verify strict cross-group skin isolation
ALLOWED_BONES = {
    "head": {"Head"},
    "body": {"Hips", "Spine"},
    "arm_l": {"LeftUpperArm", "LeftLowerArm", "LeftHand"} | {
        f"Left{f}{sg}" for f in ps.FINGERS for sg in ps.SEG
    } | {"LeftThumbMetacarpal", "LeftThumbProximal", "LeftThumbDistal"},
    "arm_r": {"RightUpperArm", "RightLowerArm", "RightHand"} | {
        f"Right{f}{sg}" for f in ps.FINGERS for sg in ps.SEG
    } | {"RightThumbMetacarpal", "RightThumbProximal", "RightThumbDistal"},
    "leg_l": {"LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "LeftToes"},
    "leg_r": {"RightUpperLeg", "RightLowerLeg", "RightFoot", "RightToes"},
}
for o in final_meshes:
    used = {vg.name for vg in o.vertex_groups}
    bad = used - ALLOWED_BONES[o.name]
    assert not bad, f"Cross-group bone leak in {o.name}: {bad}"

# Verify watch-dock seat on arm_l: Z = 0.862..0.903 m, r = 27.0 mm, 100% LeftLowerArm
arm_l_obj = [o for o in final_meshes if o.name == "arm_l"][0]
vg_map = {vg.index: vg.name for vg in arm_l_obj.vertex_groups}
dock_rads = []
dock_bad_weights = 0
for v in arm_l_obj.data.vertices:
    if 0.862 <= v.co.z <= 0.903:
        r = math.hypot(v.co.x - ps.ARM_X, v.co.y)
        dock_rads.append(r)
        ws = {vg_map[g.group]: g.weight for g in v.groups if g.weight > 1e-4}
        if ws.get("LeftLowerArm", 0.0) < 0.999 or len(ws) != 1:
            dock_bad_weights += 1
r_min, r_med, r_max = min(dock_rads), sorted(dock_rads)[len(dock_rads) // 2], max(dock_rads)
print(f"WATCH-DOCK CHECK (arm_l Z=0.862..0.903, n={len(dock_rads)}): "
      f"r_min={r_min*1000:.2f}mm r_med={r_med*1000:.2f}mm r_max={r_max*1000:.2f}mm "
      f"bad_weights={dock_bad_weights}")
assert dock_bad_weights == 0, f"Watch dock has non-100% LeftLowerArm weights ({dock_bad_weights} verts)"
assert 0.0260 <= r_min and r_max <= 0.0282, f"Watch dock radius out of tolerance: {r_min*1000:.2f}..{r_max*1000:.2f} mm"


# ==============================================================================
# 5. Stage 3: Cycles METAL Texture Bake (Optional)
# ==============================================================================
baked = False
if args.bake_dir and not args.nobake:
    bake_sdf.run(final_meshes, hires, args.bake_dir, size=args.bake_size, out_size=args.bake_out_size)
    baked = True

# Delete hi-res SDF meshes so memory & export stay clean
for objs in hires.values():
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)

final_tris = count_tris(final_meshes)
final_verts = sum(len(o.data.vertices) for o in final_meshes)
all_mats = sorted({m.name for o in final_meshes for m in o.data.materials if m})
per_group = {}
print(f"=== COURIER SDF FINAL ({time.time() - t_start:.1f}s) ===")
print(f"HI-RES SDF SCULPT : {hi_total_tris:,} tris")
print(f"GAME MESH FINAL   : BONES={len(rig.data.bones)} MESHES={len(final_meshes)} "
      f"MATS={len(all_mats)} VERTS={final_verts:,} TRIS={final_tris:,} (default courier.glb = 19,412)")
for o in final_meshes:
    t = sum(len(p.vertices) - 2 for p in o.data.polygons)
    per_group[o.name] = {"verts": len(o.data.vertices), "tris": t, "mats": [m.name for m in o.data.materials]}
    print(f"  {o.name:6s}: verts={len(o.data.vertices):5d} tris={t:5d} mats={[m.name for m in o.data.materials]}")
assert final_tris <= 19412, f"Triangle count {final_tris} exceeds default courier.glb (19,412)!"

if args.stats:
    os.makedirs(os.path.dirname(os.path.abspath(args.stats)), exist_ok=True)
    with open(args.stats, "w") as f:
        json.dump({
            "hires_tris": hi_total_tris,
            "game_tris": final_tris,
            "game_verts": final_verts,
            "bones": len(rig.data.bones),
            "materials": all_mats,
            "groups": per_group,
            "baked": baked,
            "height_m": round(dims.z, 4),
            "watch_dock_mm": {"min": round(r_min * 1000, 2), "med": round(r_med * 1000, 2), "max": round(r_max * 1000, 2)},
        }, f, indent=2)


# ==============================================================================
# 6. Export Game-Ready GLB (strip bake-only attrs so Col is the sole COLOR_0!)
# ==============================================================================
if args.out:
    for o in final_meshes:
        me = o.data
        for extra_attr in ("Mat", "Grip"):
            if extra_attr in me.color_attributes:
                me.color_attributes.remove(me.color_attributes[extra_attr])
        if "Col" in me.color_attributes:
            idx = me.color_attributes.find("Col")
            me.color_attributes.active_color_index = idx
            me.color_attributes.render_color_index = idx
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for o in final_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(
        filepath=os.path.abspath(args.out),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_skins=True,
        export_animations=False,
        export_attributes=True,
        export_vertex_color="ACTIVE",
        export_tangents=baked,
        export_materials="EXPORT",
    )
    print("EXPORTED:", args.out, f"({os.path.getsize(args.out) / 1024:.1f} KB)")


# ==============================================================================
# 7. Studio JPEG Turnaround & Close-Up Renders (Low Disk Footprint)
# ==============================================================================
if args.preview_dir:
    os.makedirs(args.preview_dir, exist_ok=True)
    sc_b = bpy.context.scene
    sc_b.render.engine = "BLENDER_EEVEE"
    sc_b.view_settings.view_transform = "AgX"
    sc_b.render.image_settings.file_format = "JPEG"
    sc_b.render.image_settings.quality = 88

    w = bpy.data.worlds.new("StudioWorld")
    sc_b.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.075, 0.085, 0.105, 1.0)

    bm_fl = bmesh.new()
    bmesh.ops.create_circle(bm_fl, cap_ends=True, radius=1.8, segments=48)
    me_fl = bpy.data.meshes.new("floor")
    bm_fl.to_mesh(me_fl)
    bm_fl.free()
    m_fl = bpy.data.materials.new("floor_mat")
    m_fl.use_nodes = True
    m_fl.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.032, 0.036, 0.045, 1.0)
    m_fl.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.88
    me_fl.materials.append(m_fl)
    fl_obj = bpy.data.objects.new("floor", me_fl)
    fl_obj.location = (0, 0, -0.001)
    sc_b.collection.objects.link(fl_obj)

    for n, loc, e, sz, col in (
        ("key",  (2.4, -3.2, 3.0),  500, 1.8, (1.00, 0.99, 0.96)),
        ("fill", (-2.6, -2.0, 1.8), 180, 2.2, (0.82, 0.90, 1.00)),
        ("rim",  (-1.0,  3.0, 2.6), 440, 1.5, (0.95, 0.98, 1.00)),
    ):
        ld = bpy.data.lights.new(n, "AREA")
        ld.energy, ld.size, ld.color = e, sz, col
        lo = bpy.data.objects.new(n, ld)
        lo.location = loc
        lo.rotation_mode = "QUATERNION"
        lo.rotation_quaternion = (Vector((0, 0, 0.95)) - Vector(loc)).to_track_quat("-Z", "Y")
        sc_b.collection.objects.link(lo)

    cd = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cd)
    sc_b.collection.objects.link(cam)
    sc_b.camera = cam

    def shoot(fname, loc, tgt, ortho=False, ortho_scale=2.05, lens=75, res=(600, 900)):
        sc_b.render.resolution_x, sc_b.render.resolution_y = res
        cd.type = "ORTHO" if ortho else "PERSP"
        cd.clip_start = 0.01
        if ortho:
            cd.ortho_scale = ortho_scale
        else:
            cd.lens = lens
        cam.location = loc
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y")
        sc_b.render.filepath = os.path.join(args.preview_dir, fname)
        bpy.ops.render.render(write_still=True)

    shoot("front.jpg",   (0.0, -4.0, 0.88), (0, 0, 0.88), ortho=True)
    shoot("side.jpg",    (4.0,  0.0, 0.88), (0, 0, 0.88), ortho=True)
    shoot("back.jpg",    (0.0,  4.0, 0.88), (0, 0, 0.88), ortho=True)
    shoot("3q.jpg",      (-2.2, -3.0, 1.12), (0, 0, 0.88), lens=72)
    shoot("head_chest.jpg", (-0.78, -1.25, 1.44), (0, 0, 1.38), lens=80, res=(600, 600))
    shoot("hand_watch.jpg", (0.56, -0.44, 0.88), (0.19, -0.01, 0.81), lens=82, res=(600, 600))
    shoot("shoes.jpg",   (-0.60, -0.78, 0.22), (0, -0.04, 0.10), lens=75, res=(600, 480))
    print("PREVIEWS DONE:", args.preview_dir)
