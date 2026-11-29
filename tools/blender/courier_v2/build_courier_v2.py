"""Courier V2 ("Calibre Shell") — Reference-First, Part-by-Part Build Script.

Applies the AnyMachine hard-surface reference-first pipeline (github.com/apekshik/anymachine,
MIT license — method only, zero vendored assets) to Bezel's feminine Marathon-inspired runner:
  1. Metered six-side & close-up reference sheets (make_sheets.py -> qa/out/courier_v2/sheets/)
  2. Parts breakdown (PARTS.md, P01..P45)
  3. Modular part-by-part build (parts_arms.py, parts_legs.py, parts_body_head.py) with
     two-geometry discipline (silhouette geometry vs bake-only micro-detail < 8 mm)
  4. Review renders from the sheet's own six directions + close-ups, then Pass 2 refinement
  5. Cycles METAL texture bake (via tools/blender/courier_bake.py) -> assets/characters/courier_v2_tex/
  6. Game-ready GLB export -> assets/characters/courier_v2.glb (opt-in BEZEL_COURIER=2)

Usage:
  # Fast part-by-part geometry check (--nobake):
  /opt/homebrew/bin/blender -b -P tools/blender/courier_v2/build_courier_v2.py -- \\
      --parts arms --nobake --preview-dir qa/out/courier_v2/pass1_arms

  # Full build + Cycles 2048->1024 texture bake + export:
  /opt/homebrew/bin/blender -b -P tools/blender/courier_v2/build_courier_v2.py -- \\
      --parts all --out assets/characters/courier_v2.glb \\
      --bake-dir assets/characters/courier_v2_tex --preview-dir qa/out/courier_v2/final
"""
import argparse
import json
import os
import sys
import bpy
import bmesh
from mathutils import Vector

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
BLENDER_DIR = os.path.dirname(THIS_DIR)
for p in (THIS_DIR, BLENDER_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--parts", default="all", choices=("arms", "legs", "body", "all"))
ap.add_argument("--out", default="")
ap.add_argument("--bake-dir", default="")
ap.add_argument("--bake-size", type=int, default=2048)
ap.add_argument("--bake-out-size", type=int, default=1024)
ap.add_argument("--nobake", action="store_true")
ap.add_argument("--preview-dir", default="")
ap.add_argument("--stats", default="")
args = ap.parse_args(argv)

bpy.ops.wm.read_factory_settings(use_empty=True)

from kit import BuildCtx, COLORS, WRIST_Z
from parts_arms import build_arm
from parts_legs import build_leg
from parts_body_head import build_body, build_head

ctx = BuildCtx()

if args.parts in ("arms", "all"):
    build_arm(ctx, "Left", 1)
    build_arm(ctx, "Right", -1)
if args.parts in ("legs", "all"):
    build_leg(ctx, "Left", 1)
    build_leg(ctx, "Right", -1)
if args.parts in ("body", "all"):
    build_body(ctx)
    build_head(ctx)


def count_tris(objs):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)


hi_all = [o for g in ctx.groups for o in ctx.hires[g]]
lo_all = [o for g in ctx.groups for o in ctx.game[g]]
hi_tris = count_tris(hi_all)
lo_tris = count_tris(lo_all)
bake_only_tris = sum(ht for _, _, bo, ht, _ in ctx.parts_log if bo)

print(f"=== COURIER V2 ({args.parts}) ===")
print(f"STAGE 1 HI-RES SCULPT : {len(hi_all)} parts, {hi_tris:,} triangles (incl. {bake_only_tris:,} bake-only micro-detail tris)")
print(f"STAGE 2 GAME REMESH   : {len(lo_all)} parts, {lo_tris:,} triangles (structured quad flow)")

# Join Game-Ready parts into the exact 6 view groups required by BodyRig & Viewmodel
final_meshes = []
for group in ctx.groups:
    objs = ctx.game[group]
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
    o.parent = ctx.rig
    md = o.modifiers.new("Armature", "ARMATURE")
    md.object = ctx.rig
    final_meshes.append(o)

# Verify bounding box against intended size (AnyMachine assertion habit!)
all_cos = [o.matrix_world @ v.co for o in final_meshes for v in o.data.vertices]
if all_cos:
    min_v = Vector((min(c.x for c in all_cos), min(c.y for c in all_cos), min(c.z for c in all_cos)))
    max_v = Vector((max(c.x for c in all_cos), max(c.y for c in all_cos), max(c.z for c in all_cos)))
    dims = max_v - min_v
    print(f"BBOX: min=({min_v.x:.4f}, {min_v.y:.4f}, {min_v.z:.4f}) max=({max_v.x:.4f}, {max_v.y:.4f}, {max_v.z:.4f}) "
          f"dims=({dims.x:.4f}, {dims.y:.4f}, {dims.z:.4f}) m")
    if args.parts == "all":
        err_h_mm = abs(dims.z - 1.703) * 1000.0
        print(f"HEIGHT CHECK: {dims.z:.4f} m (target 1.703 m, err {err_h_mm:.1f} mm)")

# Stage 3: Texture Bake (Cycles METAL, via Bezel's courier_bake.py)
baked = False
if args.bake_dir and not args.nobake and args.parts == "all":
    import courier_bake
    courier_bake.run(final_meshes, ctx.hires, COLORS, WRIST_Z, args.bake_dir,
                     size=args.bake_size, out_size=args.bake_out_size)
    baked = True

# Remove hi-res sculpt parts before export & game-mesh preview renders
for o in hi_all:
    bpy.data.objects.remove(o, do_unlink=True)

final_tris = count_tris(final_meshes)
final_verts = sum(len(o.data.vertices) for o in final_meshes)
all_mats = sorted({m.name for o in final_meshes for m in o.data.materials if m})
per_group = {}
print(f"FINAL MESHES: BONES={len(ctx.rig.data.bones)} MESHES={len(final_meshes)} "
      f"MATS={len(all_mats)} ({all_mats}) VERTS={final_verts:,} TRIS={final_tris:,}")
for o in final_meshes:
    t = sum(len(p.vertices) - 2 for p in o.data.polygons)
    per_group[o.name] = {"verts": len(o.data.vertices), "tris": t, "mats": [m.name for m in o.data.materials]}
    print(f"  {o.name:6s}: verts={len(o.data.vertices):5d} tris={t:5d} mats={[m.name for m in o.data.materials]}")

if args.stats:
    os.makedirs(os.path.dirname(os.path.abspath(args.stats)), exist_ok=True)
    with open(args.stats, "w") as f:
        json.dump({
            "parts_mode": args.parts,
            "hires_tris": hi_tris,
            "bake_only_tris": bake_only_tris,
            "game_tris": final_tris,
            "game_verts": final_verts,
            "bones": len(ctx.rig.data.bones),
            "materials": all_mats,
            "groups": per_group,
            "baked": baked,
            "parts_count": len(ctx.parts_log),
            "bake_only_parts": sum(1 for _, _, bo, _, _ in ctx.parts_log if bo),
        }, f, indent=2)

# Export GLB (only RIG + the 6 view-group meshes!)
if args.out:
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    ctx.rig.select_set(True)
    for o in final_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ctx.rig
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
    print("EXPORTED:", args.out)

# Studio Review Renders matching the exact reference sheet angles!
if args.preview_dir:
    os.makedirs(args.preview_dir, exist_ok=True)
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

    def shoot(fname, loc, tgt, ortho=False, ortho_scale=2.05, lens=75, res=(720, 1080), up_axis="Y"):
        sc.render.resolution_x, sc.render.resolution_y = res
        cd.type = "ORTHO" if ortho else "PERSP"
        cd.clip_start = 0.01
        if ortho:
            cd.ortho_scale = ortho_scale
        else:
            cd.lens = lens
        cam.location = loc
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", up_axis)
        sc.render.filepath = os.path.join(args.preview_dir, fname)
        bpy.ops.render.render(write_still=True)

    if args.parts in ("arms", "all"):
        shoot("hand_out.png",  (0.56, -0.44, 0.90), (0.19, -0.01, 0.81), lens=82, res=(720, 720))
        for o in final_meshes:
            o.hide_render = o.name != "arm_l"
        shoot("hand_palm.png", (-0.05, -0.12, 0.80), (0.19, -0.005, 0.80), lens=60, res=(720, 720))
        shoot("forearm.png",   (0.62, -0.50, 1.06), (0.19, 0.0, 0.98), lens=70, res=(720, 720))
        shoot("elbow.png",     (0.58,  0.40, 1.12), (0.19, 0.0, 1.10), lens=75, res=(720, 720))
        for o in final_meshes:
            o.hide_render = False

    if args.parts in ("legs", "all"):
        shoot("shoes_3q.png",   (-0.62, -0.82, 0.24), (0.0, -0.04, 0.12), lens=75, res=(720, 540))
        shoot("shoes_side.png", (0.72,  -0.06, 0.10), (0.09, -0.04, 0.07), lens=85, res=(720, 540))
        fl_obj.hide_render = True
        shoot("shoe_sole.png",  (-0.05, -0.40, -0.30), (0.09, -0.02, 0.02), lens=60, res=(720, 540))
        fl_obj.hide_render = False
        shoot("knee.png",       (-0.45, -0.75, 0.62), (0.09, 0.0, 0.47), lens=80, res=(720, 720))

    if args.parts in ("body", "all"):
        shoot("head_torso.png", (-0.80, -1.30, 1.44), (0.0, 0.0, 1.38), lens=80, res=(720, 720))
        shoot("back_dial.png",  (0.55,   1.10, 1.30), (0.0, 0.0, 1.18), lens=70, res=(720, 720))

    if args.parts == "all":
        # Six-side orthographic turnaround matching sheet_01_six_views.png!
        shoot("front.png",  (0.0, -4.0, 0.90), (0, 0, 0.90), ortho=True)
        shoot("left.png",   (4.0,  0.0, 0.90), (0, 0, 0.90), ortho=True)
        shoot("back.png",   (0.0,  4.0, 0.90), (0, 0, 0.90), ortho=True)
        shoot("right.png",  (-4.0, 0.0, 0.90), (0, 0, 0.90), ortho=True)
        fl_obj.hide_render = True
        shoot("top.png",    (0.0,  0.0, 3.20), (0, 0, 0.90), ortho=True, ortho_scale=0.80, res=(640, 640), up_axis="Y")
        shoot("bottom.png", (0.0,  0.0,-2.20), (0, 0, 0.05), ortho=True, ortho_scale=0.60, res=(640, 640), up_axis="Y")
        fl_obj.hide_render = False
        shoot("3q.png",     (-2.2, -3.0, 1.15), (0, 0, 0.90), lens=72)
        shoot("3q_back.png",(2.2,   3.0, 1.22), (0, 0, 0.95), lens=72)

    print("PREVIEWS DONE:", args.preview_dir)
