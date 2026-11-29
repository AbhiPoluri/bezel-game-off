"""Generate 3 distinct 3D concept turnaround sheets for Bezel's Courier in Blender.

Run:
  /opt/homebrew/bin/blender -b -P tools/blender/courier_concepts.py -- qa/out/courier/concepts
"""
import bpy
import bmesh
import math
import os
import sys
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_DIR = argv[0] if argv else "qa/out/courier/concepts"
os.makedirs(OUT_DIR, exist_ok=True)


def srgb_to_linear(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in vals)


PALETTE = {
    "ink":      ("#111216", 0.72, 0.05),
    "graphite": ("#2e3138", 0.58, 0.12),
    "concrete": ("#8a8d91", 0.55, 0.10),
    "bone":     ("#e6e4de", 0.45, 0.04),
    "visor":    ("#050608", 0.08, 0.25),
    "still":    ("#7ee8dc", 0.35, 0.05),
    "drift":    ("#ffd21f", 0.35, 0.05),
    "rush":     ("#8f55ff", 0.35, 0.05),
    "redline":  ("#e01a2b", 0.35, 0.05),
}


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    for name, (hx, rough, metal) in PALETTE.items():
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (*srgb_to_linear(hx), 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        mats[name] = m
    return mats


def add_mesh(name, bm, mat, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.0):
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.location = loc
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = False
    bpy.context.collection.objects.link(obj)
    return obj


def loft_tube(name, rings, mat, sides=10, cap=True, flat=True):
    """rings: [(center_xyz, rx, ry, rot_x_deg, rot_y_deg)] along Z."""
    bm = bmesh.new()
    loops = []
    for c, rx, ry in rings:
        pts = []
        for k in range(sides):
            a = 2 * math.pi * k / sides + math.pi / sides
            pts.append(bm.verts.new(Vector((c[0] + math.cos(a) * rx, c[1] + math.sin(a) * ry, c[2]))))
        loops.append(pts)
    for A, B in zip(loops, loops[1:]):
        for k in range(sides):
            bm.faces.new((A[k], A[(k + 1) % sides], B[(k + 1) % sides], B[k]))
    if cap:
        bm.faces.new(list(reversed(loops[0])))
        bm.faces.new(loops[-1])
    return add_mesh(name, bm, mat)


def add_box(name, size, loc, mat, rot=(0, 0, 0), bevel=0.006):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    return add_mesh(name, bm, mat, loc=loc, rot=rot, bevel=bevel)


def add_cyl(name, r1, r2, h, loc, mat, rot=(0, 0, 0), segs=16, bevel=0.003):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=h)
    return add_mesh(name, bm, mat, loc=loc, rot=rot, bevel=bevel)


def add_sphere(name, r, loc, mat, scale=(1, 1, 1), segs=16, rings=10):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    return add_mesh(name, bm, mat, loc=loc)


def add_arc_ring(name, r_in, r_out, thick, a0_deg, a1_deg, loc, mat, rot=(0, 0, 0), segs=24):
    """270-degree or arbitrary arc ring in XY plane before rot."""
    bm = bmesh.new()
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    hz = thick * 0.5
    rings = []
    for i in range(segs + 1):
        a = a0 + (a1 - a0) * i / segs
        ca, sa = math.cos(a), math.sin(a)
        v0 = bm.verts.new((ca * r_in,  sa * r_in,  -hz))
        v1 = bm.verts.new((ca * r_out, sa * r_out, -hz))
        v2 = bm.verts.new((ca * r_out, sa * r_out,  hz))
        v3 = bm.verts.new((ca * r_in,  sa * r_in,   hz))
        rings.append((v0, v1, v2, v3))
    for A, B in zip(rings, rings[1:]):
        for k in range(4):
            bm.faces.new((A[k], A[(k + 1) % 4], B[(k + 1) % 4], B[k]))
    if abs(a1_deg - a0_deg) < 359.0:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    return add_mesh(name, bm, mat, loc=loc, rot=rot, bevel=0.002)


def build_base_undersuit(mats):
    """Shared athletic runner proportions matching Bezel's exact mannequin skeleton!
    Front = -Y, Left = +X, Up = +Z. Height ~1.76m."""
    # Pelvis & waist undersuit
    loft_tube("pelvis_sub", [
        ((0, 0.005, 0.84), 0.095, 0.078),
        ((0, 0.002, 0.94), 0.128, 0.092),
        ((0, 0.000, 1.04), 0.112, 0.082),
        ((0, 0.000, 1.15), 0.118, 0.086),
        ((0, 0.002, 1.32), 0.145, 0.096),
        ((0, 0.005, 1.43), 0.115, 0.080),
    ], mats["ink"], sides=10)
    # Neck
    add_cyl("neck", 0.048, 0.044, 0.11, (0, 0.005, 1.46), mats["graphite"], segs=12)
    # Limbs undersuit + exposed mechanical joint drums
    for sx in (1, -1):
        ax, lx = sx * 0.19, sx * 0.09
        # Shoulder ball, upper arm, elbow drum, forearm, wrist
        add_sphere(f"sh_{sx}", 0.052, (ax, 0, 1.38), mats["graphite"])
        loft_tube(f"ua_{sx}", [((ax, 0, 1.37), 0.044, 0.044), ((ax, 0, 1.12), 0.036, 0.036)], mats["ink"], sides=10)
        add_cyl(f"el_{sx}", 0.036, 0.036, 0.056, (ax, 0, 1.10), mats["graphite"], rot=(0, math.pi/2, 0), segs=12)
        loft_tube(f"la_{sx}", [((ax, 0, 1.08), 0.036, 0.036), ((ax, 0, 0.86), 0.027, 0.029)], mats["ink"], sides=10)
        # Hand blockout
        add_box(f"hand_{sx}", (0.028, 0.068, 0.082), (ax, -0.004, 0.805), mats["graphite"], bevel=0.005)
        add_box(f"fing_{sx}", (0.022, 0.064, 0.075), (ax, -0.006, 0.73), mats["ink"], bevel=0.004)
        # Hip drum, thigh, knee drum, shin, ankle
        add_sphere(f"hip_{sx}", 0.058, (lx, 0, 0.88), mats["graphite"])
        loft_tube(f"ul_{sx}", [((lx, 0, 0.87), 0.066, 0.072), ((lx, 0, 0.49), 0.048, 0.052)], mats["ink"], sides=10)
        add_cyl(f"kn_{sx}", 0.042, 0.042, 0.074, (lx, -0.005, 0.47), mats["graphite"], rot=(0, math.pi/2, 0), segs=12)
        loft_tube(f"ll_{sx}", [((lx, 0, 0.45), 0.046, 0.050), ((lx, 0.004, 0.09), 0.033, 0.038)], mats["ink"], sides=10)
        add_cyl(f"an_{sx}", 0.030, 0.030, 0.060, (lx, 0, 0.085), mats["graphite"], rot=(0, math.pi/2, 0), segs=12)


def build_concept_a(mats):
    """CONCEPT A — DIAL RUNNER (Aero-Ring Kinetic Courier)"""
    build_base_undersuit(mats)
    # 1. Head: Forward-swept aero cycling shell (bone) + sleek obsidian wrap visor + notched bezel crown ring
    add_sphere("head_core", 0.102, (0, 0.010, 1.595), mats["bone"], scale=(0.88, 1.12, 1.05), segs=16, rings=12)
    add_box("head_tail", (0.11, 0.13, 0.095), (0, 0.085, 1.615), mats["bone"], rot=(-0.22, 0, 0), bevel=0.018)
    # Recessed black wraparound visor
    add_sphere("visor", 0.098, (0, -0.022, 1.585), mats["visor"], scale=(0.86, 0.88, 0.68), segs=16, rings=10)
    # Jaw chin-guard in graphite
    add_box("chin", (0.105, 0.105, 0.055), (0, -0.028, 1.515), mats["graphite"], rot=(0.18, 0, 0), bevel=0.010)
    # Bezel 270-deg crown ring arching over helmet top-front
    add_arc_ring("crown_ring", 0.096, 0.114, 0.018, -35, 215, (0, -0.005, 1.61), mats["graphite"], rot=(0, math.pi/2, 0))
    add_box("crown_pip_still", (0.022, 0.014, 0.016), (0, -0.106, 1.655), mats["still"], bevel=0.002)

    # 2. Torso: Cropped bone aero-bib carapace + diagonal harness + dorsal 270° kinetic flywheel ring
    loft_tube("chest_shell", [
        ((0, -0.006, 1.16), 0.132, 0.096),
        ((0, -0.010, 1.29), 0.162, 0.112),
        ((0, -0.004, 1.40), 0.152, 0.102),
    ], mats["bone"], sides=8)
    # Black sternum cutout plate + 4-band notch strip
    add_box("sternum", (0.12, 0.04, 0.14), (0, -0.102, 1.29), mats["visor"], rot=(0.08, 0, 0), bevel=0.006)
    for i, col in enumerate(("still", "drift", "rush", "redline")):
        add_box(f"notch_{i}", (0.018, 0.012, 0.024 + i * 0.004), (-0.036 + i * 0.024, -0.120, 1.31), mats[col], bevel=0.001)
    # Asymmetric diagonal harness strap + bezel chest buckle (left/port side)
    add_box("strap_f", (0.036, 0.022, 0.28), (0.04, -0.112, 1.26), mats["graphite"], rot=(0.08, 0.42, 0), bevel=0.004)
    add_cyl("chest_hub", 0.036, 0.036, 0.022, (0.068, -0.118, 1.335), mats["graphite"], rot=(math.pi/2, 0, 0), segs=16)
    add_arc_ring("chest_hub_arc", 0.026, 0.034, 0.010, -45, 225, (0.068, -0.128, 1.335), mats["still"])
    # Hip belt & kinetic waist plates
    loft_tube("hip_shell", [((0, 0.002, 0.89), 0.132, 0.096), ((0, 0.002, 0.99), 0.138, 0.098)], mats["graphite"], sides=8)
    add_box("belt_buckle", (0.075, 0.035, 0.048), (0, -0.098, 0.95), mats["bone"], bevel=0.006)

    # Dorsal 270° kinetic flywheel ring on upper back!
    add_cyl("back_core", 0.068, 0.062, 0.052, (0, 0.118, 1.28), mats["graphite"], rot=(math.pi/2, 0, 0), segs=18)
    add_arc_ring("back_bezel", 0.078, 0.106, 0.030, -45, 225, (0, 0.132, 1.28), mats["bone"], rot=(0, 0, 0))
    # 4 speed-band detent pips around the dorsal bezel ring
    for i, col in enumerate(("still", "drift", "rush", "redline")):
        ang = math.radians(-20 + i * 65)
        px = math.cos(ang) * 0.092
        pz = 1.28 + math.sin(ang) * 0.092
        add_box(f"back_pip_{i}", (0.018, 0.036, 0.018), (px, 0.136, pz), mats[col], rot=(0, -ang, 0), bevel=0.002)

    # 3. Shoulders, Arms, Forearms & Sculpted Watch Wrist
    for sx in (1, -1):
        ax = sx * 0.19
        # Sleek angled deltoid cap (bone) + port Still / starboard Redline micro-bar
        add_box(f"delt_{sx}", (0.068, 0.105, 0.095), (ax + sx * 0.022, 0, 1.385), mats["bone"], rot=(0, -sx * 0.25, 0), bevel=0.012)
        add_box(f"delt_led_{sx}", (0.014, 0.052, 0.014), (ax + sx * 0.054, -0.01, 1.395), mats["still" if sx > 0 else "redline"], bevel=0.002)
        # Molded forearm shell (bone) with stepped wrist cuff (leaves clean dock at Z=0.885 on Left!)
        loft_tube(f"fa_shell_{sx}", [
            ((ax + sx * 0.004, 0, 1.06), 0.044, 0.046),
            ((ax + sx * 0.004, 0, 0.93), 0.038, 0.040),
        ], mats["bone"], sides=8)
        # Colored band ring just above wrist dock
        loft_tube(f"fa_band_{sx}", [
            ((ax + sx * 0.004, 0, 0.93), 0.039, 0.041),
            ((ax + sx * 0.004, 0, 0.91), 0.036, 0.038),
        ], mats["still" if sx > 0 else "redline"], sides=8)
        # Knuckle plate on back of hand
        add_box(f"knuck_{sx}", (0.014, 0.062, 0.034), (ax + sx * 0.016, -0.004, 0.785), mats["bone"], bevel=0.004)

    # 4. Legs: Sculpted thigh side-pods, articulated knee caps, aero bone shin guards & chunky sprint shoes
    for sx in (1, -1):
        lx = sx * 0.09
        # Outer thigh aero plate
        add_box(f"thigh_p_{sx}", (0.040, 0.105, 0.22), (lx + sx * 0.052, -0.004, 0.71), mats["concrete"], rot=(0, -sx * 0.08, 0), bevel=0.010)
        # Knee shell
        add_box(f"knee_cap_{sx}", (0.072, 0.052, 0.088), (lx, -0.046, 0.475), mats["bone"], bevel=0.010)
        # Sculpted shin guard (bone front, graphite calf fin)
        loft_tube(f"shin_g_{sx}", [
            ((lx, -0.012, 0.42), 0.052, 0.056),
            ((lx, -0.008, 0.24), 0.048, 0.054),
            ((lx, -0.004, 0.12), 0.038, 0.044),
        ], mats["bone"], sides=8)
        add_box(f"calf_fin_{sx}", (0.032, 0.055, 0.24), (lx, 0.052, 0.29), mats["graphite"], rot=(0.08, 0, 0), bevel=0.008)
        # Chunky sprint runner sneaker (bone upper, dark sole, bold Redline/Drift heel clip)
        add_box(f"shoe_up_{sx}", (0.102, 0.21, 0.064), (lx, -0.045, 0.048), mats["bone"], bevel=0.012)
        add_box(f"shoe_sole_{sx}", (0.114, 0.25, 0.032), (lx, -0.042, 0.016), mats["ink"], bevel=0.006)
        add_box(f"shoe_toe_{sx}", (0.106, 0.075, 0.040), (lx, -0.145, 0.025), mats["graphite"], bevel=0.008)
        add_box(f"shoe_heel_{sx}", (0.110, 0.052, 0.042), (lx, 0.068, 0.036), mats["redline" if sx < 0 else "still"], bevel=0.006)


def build_concept_b(mats):
    """CONCEPT B — SLIPSTREAM (High-Collar Windbreaker / Mono-Fin Courier)"""
    build_base_undersuit(mats)
    # 1. Head: Narrow angular monolith sensor mask + tall architectural wind-collar
    add_box("head_mono", (0.145, 0.185, 0.22), (0, 0.005, 1.60), mats["graphite"], bevel=0.022)
    add_box("visor_mono", (0.132, 0.06, 0.145), (0, -0.076, 1.595), mats["visor"], rot=(0.14, 0, 0), bevel=0.012)
    add_box("brow_bar", (0.148, 0.07, 0.028), (0, -0.078, 1.665), mats["bone"], bevel=0.004)
    # High wrap wind-collar around neck/jaw
    add_arc_ring("collar_hi", 0.095, 0.135, 0.11, -20, 200, (0, 0.015, 1.465), mats["bone"], rot=(0.15, 0, 0), segs=12)
    add_arc_ring("collar_trim", 0.098, 0.138, 0.018, -20, 200, (0, 0.022, 1.52), mats["drift"], rot=(0.15, 0, 0), segs=12)

    # 2. Torso: Cropped boxy technical shell jacket (bone/concrete) + tall narrow spine capacitor fin
    add_box("jacket_chest", (0.35, 0.22, 0.25), (0, -0.005, 1.30), mats["bone"], bevel=0.022)
    add_box("jacket_front_flap", (0.18, 0.05, 0.21), (-0.04, -0.105, 1.29), mats["graphite"], bevel=0.008)
    add_box("jacket_stripe", (0.028, 0.054, 0.20), (0.075, -0.104, 1.29), mats["drift"], bevel=0.002)
    # Tall spine capacitor fin
    add_box("spine_fin", (0.068, 0.105, 0.34), (0, 0.125, 1.26), mats["graphite"], rot=(-0.08, 0, 0), bevel=0.010)
    for i, col in enumerate(("still", "drift", "rush", "redline")):
        add_box(f"fin_cell_{i}", (0.074, 0.032, 0.042), (0, 0.165, 1.36 - i * 0.062), mats[col], bevel=0.003)
    # Hip tech belt with boxy courier pouch on right hip
    loft_tube("belt_b", [((0, 0, 0.90), 0.136, 0.098), ((0, 0, 0.98), 0.140, 0.100)], mats["graphite"], sides=8)
    add_box("hip_pouch", (0.065, 0.12, 0.11), (-0.145, 0.01, 0.93), mats["concrete"], bevel=0.010)

    # 3. Arms: Bold graphic color-blocked sleeves & oversized asymmetric forearm gauntlets
    for sx in (1, -1):
        ax = sx * 0.19
        add_box(f"sh_b_{sx}", (0.095, 0.135, 0.11), (ax + sx * 0.02, 0, 1.38), mats["bone"], bevel=0.014)
        # Oversized asymmetric forearm: right is bold Drift yellow, left is crisp Bone with Still dock
        fa_col = mats["bone"] if sx > 0 else mats["drift"]
        add_box(f"fa_b_{sx}", (0.082, 0.092, 0.18), (ax + sx * 0.005, 0, 0.99), fa_col, bevel=0.012)
        add_box(f"cuff_b_{sx}", (0.066, 0.074, 0.036), (ax, 0, 0.89), mats["still" if sx > 0 else "ink"], bevel=0.005)

    # 4. Legs: Dark compression + asymmetrical gaiter blocks + chunky trail runners
    for sx in (1, -1):
        lx = sx * 0.09
        add_box(f"knee_b_{sx}", (0.082, 0.062, 0.095), (lx, -0.042, 0.475), mats["graphite"], bevel=0.008)
        gait_col = mats["still"] if sx > 0 else mats["concrete"]
        loft_tube(f"gait_{sx}", [
            ((lx, -0.005, 0.41), 0.056, 0.060),
            ((lx, -0.005, 0.13), 0.044, 0.048),
        ], gait_col, sides=8)
        add_box(f"boot_b_{sx}", (0.115, 0.25, 0.085), (lx, -0.045, 0.044), mats["bone"], bevel=0.012)
        add_box(f"sole_b_{sx}", (0.122, 0.27, 0.034), (lx, -0.045, 0.017), mats["ink"], bevel=0.005)


def build_concept_c(mats):
    """CONCEPT C — ESCAPEMENT (Exposed Exo-Frame / Orbital Gimbal Pacer)"""
    build_base_undersuit(mats)
    # 1. Head: Minimalist obsidian dome + angled bone orbital escapement halo
    add_sphere("head_dome", 0.096, (0, 0.002, 1.595), mats["visor"], scale=(0.86, 1.02, 1.08), segs=18, rings=12)
    add_arc_ring("halo_ring", 0.104, 0.126, 0.022, -60, 240, (0, 0.002, 1.60), mats["bone"], rot=(0.45, 0.18, 0), segs=24)
    add_cyl("ear_pivot_l", 0.028, 0.028, 0.03, (0.095, 0.002, 1.595), mats["redline"], rot=(0, math.pi/2, 0), segs=14)
    add_cyl("ear_pivot_r", 0.028, 0.028, 0.03, (-0.095, 0.002, 1.595), mats["still"], rot=(0, math.pi/2, 0), segs=14)

    # 2. Torso: Open-frame collarbone yoke + skeletal segmented rib plates + lower-back kinetic cylinder
    add_arc_ring("yoke", 0.11, 0.16, 0.042, -160, 160, (0, 0, 1.40), mats["bone"], rot=(0.15, 0, 0), segs=16)
    for k in range(3):
        z = 1.32 - k * 0.068
        w = 0.25 - k * 0.028
        add_box(f"rib_{k}", (w, 0.19 - k * 0.01, 0.044), (0, -0.004, z), mats["bone" if k == 0 else "concrete"], bevel=0.008)
    # 4 speed-band micro-pins vertically down chest center
    for i, col in enumerate(("still", "drift", "rush", "redline")):
        add_box(f"c_pip_{i}", (0.024, 0.018, 0.016), (0, -0.106, 1.34 - i * 0.032), mats[col], bevel=0.002)
    # Lower-back horizontal kinetic battery drum (lumbar weight, hyper-low center of gravity)
    add_cyl("lumbar_drum", 0.052, 0.052, 0.22, (0, 0.112, 1.02), mats["bone"], rot=(0, math.pi/2, 0), segs=18)
    add_cyl("lumbar_cap_l", 0.056, 0.056, 0.028, (0.112, 0.112, 1.02), mats["still"], rot=(0, math.pi/2, 0), segs=16)
    add_cyl("lumbar_cap_r", 0.056, 0.056, 0.028, (-0.112, 0.112, 1.02), mats["redline"], rot=(0, math.pi/2, 0), segs=16)

    # 3. Limbs: Prominent mechanical drum joints + floating carbon/bone outer blades + calf spring struts
    for sx in (1, -1):
        ax, lx = sx * 0.19, sx * 0.09
        add_cyl(f"sh_drum_{sx}", 0.056, 0.056, 0.075, (ax, 0, 1.38), mats["concrete"], rot=(0, math.pi/2, 0), segs=16)
        add_box(f"ua_blade_{sx}", (0.026, 0.058, 0.20), (ax + sx * 0.042, 0, 1.24), mats["bone"], bevel=0.006)
        add_box(f"la_blade_{sx}", (0.026, 0.052, 0.18), (ax + sx * 0.036, 0, 0.99), mats["bone"], bevel=0.006)
        add_cyl(f"el_cap_{sx}", 0.042, 0.042, 0.068, (ax, 0, 1.10), mats["redline" if sx < 0 else "still"], rot=(0, math.pi/2, 0), segs=14)
        # Legs
        add_box(f"th_blade_{sx}", (0.032, 0.078, 0.28), (lx + sx * 0.062, 0, 0.68), mats["bone"], bevel=0.008)
        add_cyl(f"kn_drum_{sx}", 0.048, 0.048, 0.088, (lx, -0.006, 0.47), mats["redline"], rot=(0, math.pi/2, 0), segs=14)
        # Posterior carbon spring-blade strut on calf!
        add_box(f"calf_strut_{sx}", (0.028, 0.045, 0.34), (lx, 0.065, 0.26), mats["bone"], rot=(-0.12, 0, 0), bevel=0.006)
        add_box(f"shin_strip_{sx}", (0.054, 0.036, 0.28), (lx, -0.045, 0.27), mats["concrete"], bevel=0.006)
        # Split parkour sprint shoe
        add_box(f"shoe_c_{sx}", (0.095, 0.23, 0.055), (lx, -0.045, 0.032), mats["graphite"], bevel=0.010)
        add_box(f"toe_c_{sx}", (0.088, 0.075, 0.034), (lx, -0.155, 0.020), mats["bone"], bevel=0.006)


def render_turnaround(concept_key, builder_fn):
    mats = reset_scene()
    builder_fn(mats)

    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = 520, 760
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.07, 0.08, 0.10, 1.0)

    # Clean 3-point studio rig
    lights = [
        ("key",  (2.4, -3.2, 3.0), 420, 1.8, (1.0, 0.99, 0.96)),
        ("fill", (-2.6, -2.0, 1.8), 140, 2.2, (0.82, 0.90, 1.0)),
        ("rim",  (-1.0, 3.0, 2.6),  380, 1.5, (0.95, 0.98, 1.0)),
    ]
    for n, loc, e, sz, col in lights:
        ld = bpy.data.lights.new(n, "AREA")
        ld.energy, ld.size, ld.color = e, sz, col
        lo = bpy.data.objects.new(n, ld)
        lo.location = loc
        lo.rotation_mode = "QUATERNION"
        lo.rotation_quaternion = (Vector((0, 0, 0.95)) - Vector(loc)).to_track_quat("-Z", "Y")
        sc.collection.objects.link(lo)

    cd = bpy.data.cameras.new("cam")
    cd.type = "ORTHO"
    cd.ortho_scale = 2.05
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    views = [
        ("front", (0.0, -4.0, 0.92), (0, 0, 0.92), True),
        ("side",  (-4.0, 0.0, 0.92), (0, 0, 0.92), True),
        ("back",  (0.0,  4.0, 0.92), (0, 0, 0.92), True),
        ("tq",    (-2.6, -3.2, 1.15), (0, 0, 0.92), False),
    ]
    paths = []
    for vname, loc, tgt, ortho in views:
        cd.type = "ORTHO" if ortho else "PERSP"
        if ortho:
            cd.ortho_scale = 2.05
        else:
            cd.lens = 75
        cam.location = loc
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y")
        p = os.path.join(OUT_DIR, f"{concept_key}_{vname}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    return paths


for key, fn in [("concept_a_dial_runner", build_concept_a),
                ("concept_b_slipstream", build_concept_b),
                ("concept_c_escapement", build_concept_c)]:
    render_turnaround(key, fn)
print("CONCEPTS DONE:", OUT_DIR)
