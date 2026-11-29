"""SDF definitions, palette, skeleton, skinning, crisp geometry rings, and calibration targets for courier_sdf.

Design direction (Pass 2 refinement):
  - White crash-test dummy built from smooth SDF-blended segments + crisp, even-width
    geometric elastomer joint rings (never fuzzy vertex-color smudges across decimated tris).
  - Priority #1: Slim, clearly fingered first-person hands matching default courier.glb's
    athletic scale (narrower ~58 mm palm, ~22 mm thickness, sculpted 4-knuckle ridge,
    clearly separated digits with crisp miniature joint bands, defined thumb, clean wrist
    taper into the exact 27.00 mm watch-dock seat).
  - Clean dummy pelvis block (solid rounded box, crisp horizontal waist ring, circular
    ball-joint hip rings where thighs meet — no underwear/diaper silhouette).
  - Clean ball-joint shoulders (compact spherical deltoid cap into crisp circular shoulder
    ring, squarer crash-test-dummy chest/ribcage — no puffy sleeves).
  - Rounder, slightly squarer jaw-less dummy head on a clearly visible articulated neck ring.
  - Sparse original quartered-circle calibration marks (temples, chest, hips, upper back);
    zero text, zero glow.

Exact rig contract:
  - 48-bone mannequin skeleton (matches tools/mb_bake/mannequin_skel.json)
  - 6 mesh view groups (head, body, arm_l, arm_r, leg_l, leg_r) with strict isolation
  - Cylindrical watch-dock seat on left forearm: Z = 0.862..0.903 m, r = 27.0 mm, 100% LeftLowerArm
"""
import math
import numpy as np
import bpy
from mathutils import Vector

import sdf_core as sc


# ==============================================================================
# 1. Palette (Linear RGB for Blender Vertex Colors; Zero Glow)
# ==============================================================================
def hex_to_linear(h: str):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in srgb)


COLORS = {
    "dummy_white": hex_to_linear("#eceae4"),  # primary matte-to-satin off-white dummy shell
    "seam_dark":   hex_to_linear("#232730"),  # crisp matte charcoal elastomer joint rings
    "palm_pad":    hex_to_linear("#353a45"),  # subtle matte slate inner palm grip pad (FP contrast)
    "sole_rubber": hex_to_linear("#1f232b"),  # plain matte rubber shoe outsole
    "cal_ink":     hex_to_linear("#101319"),  # calibration target matte black quadrant
    "still":       hex_to_linear("#45d8c8"),  # Bezel Band 1 (port / left temple target)
    "drift":       hex_to_linear("#f5c418"),  # Bezel Band 2 (sternum chest target)
    "rush":        hex_to_linear("#7b3ff2"),  # Bezel Band 3 (upper back dorsal target)
    "redline":     hex_to_linear("#dc1b2c"),  # Bezel Band 4 (starboard / right temple target)
}


# ==============================================================================
# 2. Exact 48-Bone Skeleton Constants (Identical to tools/mb_bake/mannequin_skel.json)
#    Blender Z-up: +X = Left, -Y = Front (glTF +Z), +Z = Up (glTF +Y).
# ==============================================================================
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


def smoothstep_scalar(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def build_armature():
    """Create the exact 48-bone mannequin skeleton (100% rest-pose parity)."""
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


def _pure_white_mat(p):
    """100% solid off-white dummy plastic (zero vertex-color smearing on decimated shells)."""
    rgb = np.broadcast_to(np.asarray(COLORS["dummy_white"], dtype=np.float32), (len(p), 3)).copy()
    rough = np.full(len(p), 0.46, dtype=np.float32)
    grip = np.zeros(len(p), dtype=np.float32)
    return rgb, rough, grip


# ==============================================================================
# 3. GROUP 1: HEAD (Rounder, Slightly Squarer Jaw-Less Dummy Head + Visible Neck Ring)
# ==============================================================================
def head_spec():
    def sdf(p):
        # Rounder, slightly squarer jaw-less dummy head (top at Z = 1.698 m)
        cranium = sc.sd_ellipsoid(p, (0.0, 0.005, 1.608), (0.081, 0.090, 0.089))
        # Slightly squarer jaw-less dummy lower head (no tall pointy egg chin!)
        face_box = sc.sd_round_box(p, (0.0, -0.014, 1.560), (0.068, 0.074, 0.048), 0.038)
        head = sc.smin(cranium, face_box, 0.022)

        # Gentle flat temple planes so temple calibration targets seat cleanly
        t_left = sc.sd_plane(p, (0.078, 0.0, 1.588), (1.0, -0.04, 0.0))
        t_right = sc.sd_plane(p, (-0.078, 0.0, 1.588), (-1.0, -0.04, 0.0))
        head = sc.smax(head, t_left, 0.020)
        head = sc.smax(head, t_right, 0.020)

        # Sturdy athletic articulated neck column (Z = 1.430..1.522)
        neck = sc.sd_round_cone(p, (0.0, 0.008, 1.524), (0.0, 0.008, 1.432), 0.0465, 0.0470)
        d = sc.smin(head, neck, 0.014)

        # Clean bottom cap at Z = 1.428
        d = sc.smax(d, sc.sd_plane(p, (0.0, 0.0, 1.428), (0.0, 0.0, -1.0)), 0.004)
        # Concave recessed channel at Z = 1.472 for the visible dark neck collar ring
        g_neck = np.abs(p[:, 2] - np.float32(1.472)) - np.float32(0.0068)
        d = sc.sd_groove(d, g_neck, depth=0.0014, k=0.0024)
        return d

    def weight_fn(co):
        return {"Head": 1.0}

    # Prominent, crisp geometric dark neck collar ring
    rings = [
        dict(center=(0.0, 0.008, 1.472), axis=(0, 0, 1), band_width=0.0130,
             col_key="seam_dark", r_hint=0.065, protrude=0.0016, segs=28, weight_fn=weight_fn),
    ]

    # Sparing temple calibration targets (port Still / starboard Redline)
    medallions = [
        dict(anchor=(0.080, -0.003, 1.588), up=(0, 0, 1), radius=0.013,
             col_a="still", col_b="cal_ink", ring_col="cal_ink", weight_fn=weight_fn),
        dict(anchor=(-0.080, -0.003, 1.588), up=(0, 0, 1), radius=0.013,
             col_a="redline", col_b="cal_ink", ring_col="cal_ink", weight_fn=weight_fn),
    ]

    return {
        "group": "head",
        "parts": [{
            "name": "head_sdf",
            "sdf": sdf,
            "bmin": (-0.095, -0.105, 1.422),
            "bmax": (0.095, 0.115, 1.712),
            "h": 0.0030,
            "target_tris": 1400,
            "color_and_mat": _pure_white_mat,
            "weight_fn": weight_fn,
            "rings": rings,
            "medallions": medallions,
        }],
    }


# ==============================================================================
# 4. GROUP 2: BODY (Squarer Crash-Test-Dummy Chest + Crisp Waist Ring + Solid Pelvis Block)
# ==============================================================================
def body_spec():
    def sdf(p):
        # Sculpted athletic V-tapered crash-test-dummy ribcage (square-shouldered industrial feel,
        # smooth athletic taper from chest to waist, taut athletic side profile!)
        chest_hi = sc.sd_ellipsoid(p, (0.0, -0.004, 1.312), (0.145, 0.092, 0.096))
        chest_plate = sc.sd_round_box(p, (0.0, -0.004, 1.300), (0.132, 0.084, 0.088), 0.042)
        upper_chest = sc.smin(chest_hi, chest_plate, 0.026)

        # Clean athletic thoracic / upper-back depth (flat-sternum dummy feel, not busty)
        pec = sc.sd_ellipsoid(p, (0.0, -0.014, 1.302), (0.118, 0.072, 0.068))
        upper_back = sc.sd_ellipsoid(p, (0.0, 0.022, 1.308), (0.122, 0.072, 0.080))
        upper_chest = sc.smin(upper_chest, pec, 0.028)
        upper_chest = sc.smin(upper_chest, upper_back, 0.028)

        # Clean athletic lower ribcage & taut waist (silky smooth oblique contour, NO double pinch!)
        mid_ribs = sc.sd_ellipsoid(p, (0.0, 0.001, 1.180), (0.122, 0.080, 0.115))
        waist_core = sc.sd_ellipsoid(p, (0.0, 0.004, 1.062), (0.116, 0.078, 0.115))
        thorax = sc.smin(upper_chest, mid_ribs, 0.042)
        thorax = sc.smin(thorax, waist_core, 0.042)

        # Natural athletic trapezius slope from neck base (Z=1.435) out to shoulders (Z=1.365)
        trap_l = sc.sd_round_cone(p, (0.0, 0.008, 1.418), (0.128, 0.002, 1.364), 0.052, 0.044)
        trap_r = sc.sd_round_cone(p, (0.0, 0.008, 1.418), (-0.128, 0.002, 1.364), 0.052, 0.044)
        collar = sc.sd_round_cone(p, (0.0, 0.008, 1.390), (0.0, 0.008, 1.442), 0.058, 0.047)
        thorax = sc.smin(thorax, np.minimum(trap_l, trap_r), 0.022)
        thorax = sc.smin(thorax, collar, 0.018)

        # SCULPTED ATHLETIC DUMMY PELVIS (sleek, taut front, solid rounded hip block — NO Lego box, NO hourglass, NO diaper!)
        pelvis_top = sc.sd_ellipsoid(p, (0.0, 0.007, 0.962), (0.121, 0.079, 0.088))
        pelvis_core = sc.sd_round_box(p, (0.0, 0.007, 0.934), (0.117, 0.076, 0.068), 0.040)
        # Subtle gluteal contour on rear + clean tapered pelvic base between thighs
        glute = sc.sd_ellipsoid(p, (0.0, 0.032, 0.918), (0.113, 0.063, 0.068))
        pelvis_base = sc.sd_ellipsoid(p, (0.0, 0.006, 0.878), (0.096, 0.070, 0.046))
        lower = sc.smin(pelvis_top, pelvis_core, 0.028)
        lower = sc.smin(lower, glute, 0.028)
        lower = sc.smin(lower, pelvis_base, 0.024)

        d = sc.smin(thorax, lower, 0.044)

        # Trim collar top cleanly at Z = 1.444 and lower pelvis cleanly at Z = 0.844
        d = sc.smax(d, sc.sd_plane(p, (0.0, 0.0, 1.444), (0.0, 0.0, 1.0)), 0.004)
        d = sc.smax(d, sc.sd_plane(p, (0.0, 0.0, 0.844), (0.0, 0.0, -1.0)), 0.016)
        # Clean slightly-angled lateral shoulder socket planes at |x| = 0.146 for flush ball-joint rings
        d = sc.smax(d, sc.sd_plane(p, (0.147, 0.0, 1.356), (0.96, 0.0, 0.28)), 0.012)
        d = sc.smax(d, sc.sd_plane(p, (-0.147, 0.0, 1.356), (-0.96, 0.0, 0.28)), 0.012)

        # Subtle concave horizontal waist channel at Z = 1.058 (crisp dark ring seats cleanly over it!)
        g_waist = np.abs(p[:, 2] - np.float32(1.058)) - np.float32(0.0056)
        d = sc.sd_groove(d, g_waist, depth=0.0014, k=0.0024)
        return d

    def weight_fn(co):
        w_sp = smoothstep_scalar(0.97, 1.13, co.z)
        return {"Spine": w_sp, "Hips": 1.0 - w_sp}

    def waist_ring_w(co):
        return {"Spine": 0.5, "Hips": 0.5}

    # Crisp geometric horizontal waist ring + crisp circular ball-joint shoulder socket rings!
    rings = [
        dict(center=(0.0, 0.002, 1.058), axis=(0, 0, 1), band_width=0.0110,
             col_key="seam_dark", r_hint=0.160, protrude=0.0018, segs=36, weight_fn=waist_ring_w),
        # Left & right circular shoulder ball-joint socket rings bridging chest & deltoid cap!
        dict(center=(0.150, 0.001, 1.358), axis=(0.96, 0.0, 0.28), band_width=0.0110,
             col_key="seam_dark", r_hint=0.048, protrude=0.0012, segs=26,
             weight_fn=lambda co: {"Spine": 1.0}, fixed_radius=0.0415),
        dict(center=(-0.150, 0.001, 1.358), axis=(-0.96, 0.0, 0.28), band_width=0.0110,
             col_key="seam_dark", r_hint=0.048, protrude=0.0012, segs=26,
             weight_fn=lambda co: {"Spine": 1.0}, fixed_radius=0.0415),
    ]

    medallions = [
        # Center chest calibration target (Drift yellow + matte black)
        dict(anchor=(0.0, -0.104, 1.298), up=(0, 0, 1), radius=0.021,
             col_a="drift", col_b="cal_ink", ring_col="cal_ink",
             weight_fn=lambda co: {"Spine": 1.0}),
        # Outer hip calibration targets cleanly centered on sculpted iliac flank
        dict(anchor=(0.126, 0.008, 0.958), up=(0, 0, 1), radius=0.016,
             col_a="cal_ink", col_b="dummy_white", ring_col="cal_ink",
             weight_fn=lambda co: {"Hips": 1.0}),
        dict(anchor=(-0.126, 0.008, 0.958), up=(0, 0, 1), radius=0.016,
             col_a="cal_ink", col_b="dummy_white", ring_col="cal_ink",
             weight_fn=lambda co: {"Hips": 1.0}),
        # Upper back center target (Rush violet + matte black)
        dict(anchor=(0.0, 0.102, 1.300), up=(0, 0, 1), radius=0.017,
             col_a="rush", col_b="cal_ink", ring_col="cal_ink",
             weight_fn=lambda co: {"Spine": 1.0}),
    ]

    return {
        "group": "body",
        "parts": [{
            "name": "body_sdf",
            "sdf": sdf,
            "bmin": (-0.160, -0.115, 0.835),
            "bmax": (0.160, 0.115, 1.456),
            "h": 0.0036,
            "target_tris": 2400,
            "color_and_mat": _pure_white_mat,
            "weight_fn": weight_fn,
            "rings": rings,
            "medallions": medallions,
        }],
    }


# ==============================================================================
# 5. GROUPS 3 & 4: ARM_L & ARM_R
#    - Clean compact ball-joint shoulder (NO puff!)
#    - Exact 27.00 mm watch-dock seat (Z = 0.862..0.903 m, 100% LowerArm)
#    - PRIORITY #1: Slim, clearly fingered FP hand matching default courier.glb's scale!
# ==============================================================================
def arm_spec(side: str, sx: int):
    grp = "arm_l" if sx > 0 else "arm_r"
    ua = side + "UpperArm"
    la = side + "LowerArm"
    hb = side + "Hand"
    ax = sx * ARM_X

    def arm_sdf(p):
        # Clean compact spherical ball-joint deltoid cap nesting snugly into angled shoulder socket!
        delt_ball = sc.sd_sphere(p, (ax - sx * 0.014, 0.000, 1.358), 0.0425)
        # Lean athletic upper arm (r = 0.0380 -> 0.0325 m)
        humerus = sc.sd_round_cone(p, (ax, 0.0, 1.354), (ax, 0.0, 1.112), 0.0380, 0.0325)
        upper = sc.smin(delt_ball, humerus, 0.016)

        # Clean elbow sphere (Z = 1.100)
        elbow = sc.sd_sphere(p, (ax, 0.001, ELBOW_Z), 0.0325)

        # Lean sculpted forearm tapering smoothly down into the 27.0 mm watch dock
        forearm = sc.sd_round_cone(p, (ax, 0.0, 1.095), (ax, 0.0, 0.946), 0.0355, 0.0290)
        brach = sc.sd_ellipsoid(p, (ax + sx * 0.002, -0.003, 1.036), (0.0365, 0.0375, 0.062))
        forearm = sc.smin(forearm, brach, 0.016)
        cuff_taper = sc.sd_round_cone(p, (ax, 0.0, 0.948), (ax, 0.0, 0.916), 0.0290, 0.0270)
        forearm = sc.smin(forearm, cuff_taper, 0.008)

        # EXACT Cylindrical Watch-Dock Seat: Z = 0.862..0.903 m, r = 27.0 mm!
        watch_dock = sc.sd_cylinder(p, (ax, 0.0, 0.858), (ax, 0.0, 0.912), 0.0270, bevel=0.0012)

        # Sleek wrist taper from watch dock into narrow athletic palm!
        wrist_taper = sc.sd_round_cone(p, (ax, 0.0, 0.856), (ax, 0.0, 0.832), 0.0225, 0.0165)

        # PRIORITY #1: SLIM, ATHLETIC, SCULPTED PALM (matching default courier.glb: ~58mm Y x ~22mm X!)
        # Main metacarpal body (narrower in Y=58mm, thinner in X=22mm!)
        palm_core = sc.sd_round_box(p, (ax, -0.0005, 0.804), (0.0108, 0.0295, 0.0365), 0.0082)
        # Subtle dorsal hand arch (slight convexity on back of hand +sx)
        dors_arch = sc.sd_ellipsoid(p, (ax + sx * 0.0025, -0.001, 0.806), (0.0112, 0.0285, 0.0340))
        palm = sc.smin(palm_core, dors_arch, 0.008)

        # Defined thumb base / thenar muscle (cleanly sculpted, NOT swollen!)
        thenar = sc.sd_ellipsoid(p, (ax - sx * 0.006, -0.021, 0.822), (0.0108, 0.0145, 0.0195))
        palm = sc.smin(palm, thenar, 0.008)

        # REAL KNUCKLE DEFINITION: 4 distinct rounded MCP knuckle domes across the knuckle ridge!
        knuckles = None
        for fname, (fy, back, _, _, _) in FINGERS.items():
            kn = sc.sd_sphere(p, (ax + sx * 0.0025, fy, KNUCKLE_Z + back + 0.004), 0.0074)
            knuckles = kn if knuckles is None else np.minimum(knuckles, kn)
        palm = sc.smin(palm, knuckles, 0.0055)

        # Subtle ergonomic palm hollow on inner (-sx) face so hand feels lean & athletic
        palm_scoop = sc.sd_sphere(p, (ax - sx * 0.034, 0.003, 0.800), 0.026)
        palm = sc.smax(palm, -palm_scoop, 0.006)

        arm_up = sc.smin(upper, elbow, 0.012)
        arm_up = sc.smin(arm_up, forearm, 0.012)
        arm_low = sc.smin(wrist_taper, palm, 0.008)
        d = sc.smin(arm_up, watch_dock, 0.0045)
        d = sc.smin(d, arm_low, 0.0022)

        # Subtle concave channels for crisp elbow & wrist joint rings (never touches watch-dock Z=0.862..0.903!)
        g_el = np.abs(p[:, 2] - np.float32(ELBOW_Z)) - np.float32(0.0042)
        g_wr = np.abs(p[:, 2] - np.float32(0.854)) - np.float32(0.0032)
        d = sc.sd_groove(d, np.minimum(g_el, g_wr), depth=0.0012, k=0.0020)
        return d

    def arm_weight_fn(co):
        z = co.z
        # Strict contract: 100% LowerArm across Z = 0.860..0.910 (entire watch-dock seat!)
        if z >= 1.135:
            return {ua: 1.0}
        if z >= 1.065:
            w = smoothstep_scalar(1.065, 1.135, z)
            return {ua: w, la: 1.0 - w}
        if z >= 0.860:
            return {la: 1.0}
        if z >= 0.842:
            w = smoothstep_scalar(0.842, 0.860, z)
            return {la: w, hb: 1.0 - w}
        return {hb: 1.0}

    arm_rings = [
        # Crisp elbow joint ring
        dict(center=(ax, 0.001, ELBOW_Z), axis=(0, 0, 1), band_width=0.0076,
             col_key="seam_dark", r_hint=0.048, protrude=0.0015, segs=26, weight_fn=arm_weight_fn),
        # Crisp wrist joint ring right below the 27.00 mm watch dock (separating forearm & hand!)
        dict(center=(ax, 0.0, 0.854), axis=(0, 0, 1), band_width=0.0056,
             col_key="seam_dark", r_hint=0.040, protrude=0.0014, segs=26, weight_fn=arm_weight_fn),
    ]

    # Clean pure white sculpted palm (no polka-dot medallion on inner hand!)
    arm_medallions = []

    parts = [{
        "name": f"arm_trunk_{side}",
        "sdf": arm_sdf,
        "bmin": (ax - 0.062, -0.052, 0.752),
        "bmax": (ax + 0.062,  0.052, 1.420),
        "h": 0.0026,
        "target_tris": 1820,
        "color_and_mat": _pure_white_mat,
        "weight_fn": arm_weight_fn,
        "bisect_z_list": [0.866, 0.882, 0.898],
        "rings": arm_rings,
        "medallions": arm_medallions,
    }]

    # --- Part B: 5 Slim, Clearly Fingered SDF Digits with Crisp Miniature Joint Rings ---
    # Sized to leave ~3.0-4.0 mm visible gaps between adjacent digits so even with Bezel's
    # 2.5 mm Viewmodel ink outline every single finger reads unmistakably in first-person!
    def _make_digit_part(dname, segs_data, bone_names, base_rad, tip_rad, target_tris):
        pts_a = [np.array(s[0], dtype=np.float32) for s in segs_data]
        pts_b = [np.array(s[1], dtype=np.float32) for s in segs_data]
        dirs = [np.array(s[2], dtype=np.float32) for s in segs_data]
        # Proximal base tucks 5 mm into the sculpted MCP knuckle dome
        p0_ext = pts_a[0] - dirs[0] * np.float32(0.0050)
        r0 = base_rad
        r1 = base_rad * 0.91
        r2 = base_rad * 0.83
        r3 = tip_rad

        j1_c, j1_ax = pts_b[0], dirs[0]
        j2_c, j2_ax = pts_b[1], dirs[1]

        def d_sdf(p):
            s0 = sc.sd_round_cone(p, p0_ext, pts_b[0], r0, r1)
            s1 = sc.sd_round_cone(p, pts_a[1], pts_b[1], r1, r2)
            s2 = sc.sd_round_cone(p, pts_a[2], pts_b[2] - dirs[2] * np.float32(r3 * 0.55), r2, r3)
            d = sc.smin(s0, s1, 0.0024)
            d = sc.smin(d, s2, 0.0020)
            # Subtle concave channels at PIP & DIP for crisp miniature dummy joint bands
            g1 = np.abs(np.sum((p - j1_c) * j1_ax, axis=-1)) - np.float32(0.0014)
            g2 = np.abs(np.sum((p - j2_c) * j2_ax, axis=-1)) - np.float32(0.0012)
            d = sc.sd_groove(d, np.minimum(g1, g2), depth=0.0007, k=0.0012)
            return d

        seg_lens = [float(np.linalg.norm(pts_b[i] - pts_a[i])) for i in range(3)]
        b0, b1, b2 = bone_names

        def d_weight_fn(co):
            q = np.array([co.x, co.y, co.z], dtype=np.float32)
            best_s = 0.0
            best_d2 = 1e9
            acc_l = 0.0
            for i in range(3):
                ab = pts_b[i] - pts_a[i]
                L = seg_lens[i]
                t = float(np.dot(q - pts_a[i], ab)) / (L * L + 1e-12)
                tc = max(-0.4 if i == 0 else 0.0, min(1.3 if i == 2 else 1.0, t))
                proj = pts_a[i] + ab * np.float32(tc)
                d2 = float(np.sum((q - proj) ** 2))
                if d2 < best_d2:
                    best_d2 = d2
                    best_s = acc_l + tc * L
                acc_l += L
            L0 = seg_lens[0]
            L01 = L0 + seg_lens[1]
            if best_s < 0.004:
                w_p = smoothstep_scalar(-0.005, 0.004, best_s)
                return {hb: 1.0 - w_p, b0: w_p}
            if best_s < L0 - 0.004:
                return {b0: 1.0}
            if best_s < L0 + 0.004:
                w = smoothstep_scalar(L0 - 0.004, L0 + 0.004, best_s)
                return {b0: 1.0 - w, b1: w}
            if best_s < L01 - 0.004:
                return {b1: 1.0}
            if best_s < L01 + 0.004:
                w = smoothstep_scalar(L01 - 0.004, L01 + 0.004, best_s)
                return {b1: 1.0 - w, b2: w}
            return {b2: 1.0}

        # Crisp miniature dark joint rings at PIP & DIP so every finger reads clearly in FP!
        d_rings = [
            dict(center=tuple(float(x) for x in j1_c), axis=tuple(float(x) for x in j1_ax),
                 band_width=0.0022, col_key="seam_dark", r_hint=r1 + 0.005,
                 protrude=0.0009, embed=0.0018, segs=12, weight_fn=lambda co: {b0: 0.5, b1: 0.5}),
            dict(center=tuple(float(x) for x in j2_c), axis=tuple(float(x) for x in j2_ax),
                 band_width=0.0019, col_key="seam_dark", r_hint=r2 + 0.005,
                 protrude=0.0009, embed=0.0016, segs=12, weight_fn=lambda co: {b1: 0.5, b2: 0.5}),
        ]

        all_p = np.vstack([p0_ext[None, :]] + [x[None, :] for x in pts_a] + [x[None, :] for x in pts_b])
        pad = base_rad + 0.005
        bmin = tuple(float(x) for x in (all_p.min(axis=0) - pad))
        bmax = tuple(float(x) for x in (all_p.max(axis=0) + pad))

        return {
            "name": f"digit_{side}_{dname}",
            "sdf": d_sdf,
            "bmin": bmin,
            "bmax": bmax,
            "h": 0.0013,
            "target_tris": target_tris,
            "color_and_mat": _pure_white_mat,
            "weight_fn": d_weight_fn,
            "rings": d_rings,
            "medallions": [],
        }

    # Slimmer, distinctly separated digits (3.2-4.2 mm gaps at rest -> crisp in FP!)
    finger_rads = {
        "Index":  (0.0061, 0.0047, 210),
        "Middle": (0.0063, 0.0049, 220),
        "Ring":   (0.0060, 0.0046, 210),
        "Little": (0.0053, 0.0041, 190),
    }
    for fname, (br, tr, tris) in finger_rads.items():
        segs_data = finger_segments(fname, sx)
        bnames = [side + fname + SEG[i] for i in range(3)]
        parts.append(_make_digit_part(fname, segs_data, bnames, br, tr, tris))

    # Defined, slim athletic thumb (matches courier.glb's 14 mm tip)
    t_segs = thumb_segments(sx)
    t_bnames = [side + "Thumb" + s for s in ("Metacarpal", "Proximal", "Distal")]
    parts.append(_make_digit_part("Thumb", t_segs, t_bnames, 0.0078, 0.0059, 230))

    return {"group": grp, "parts": parts}


# ==============================================================================
# 6. GROUPS 5 & 6: LEG_L & LEG_R
#    - Clean ball-joint hip ring (horizontal-ish, NO diaper V-cut!)
#    - Crisp geometric knee & ankle rings
#    - Exact plane-bisected plain shoe outsole (ZERO sawtooth!)
# ==============================================================================
def leg_spec(side: str, sx: int):
    grp = "leg_l" if sx > 0 else "leg_r"
    ul = side + "UpperLeg"
    ll = side + "LowerLeg"
    ft = side + "Foot"
    ts = side + "Toes"
    lx = sx * LEG_X

    def leg_sdf(p):
        # Clean rounded ball-joint thigh top tucked cleanly INSIDE the sculpted pelvis contour (zero side ears!)
        hip_ball = sc.sd_sphere(p, (lx - sx * 0.008, 0.005, 0.874), 0.053)
        thigh = sc.sd_round_cone(p, (lx - sx * 0.005, 0.004, 0.858), (lx, -0.002, 0.484), 0.057, 0.0465)
        quad = sc.sd_ellipsoid(p, (lx + sx * 0.000, -0.011, 0.680), (0.052, 0.051, 0.140))
        thigh = sc.smin(hip_ball, sc.smin(thigh, quad, 0.022), 0.018)

        # Smooth knee joint & gentle rounded patella contour
        knee = sc.sd_sphere(p, (lx, -0.002, 0.470), 0.0465)
        patella = sc.sd_ellipsoid(p, (lx, -0.021, 0.476), (0.029, 0.025, 0.035))
        knee = sc.smin(knee, patella, 0.016)

        # Sculpted shin + smooth calf
        shin = sc.sd_round_cone(p, (lx, -0.002, 0.460), (lx, 0.002, 0.095), 0.0450, 0.0325)
        calf = sc.sd_ellipsoid(p, (lx, 0.021, 0.335), (0.043, 0.045, 0.110))
        shin = sc.smin(shin, calf, 0.020)

        # Sleeker plain SDF-sculpted dummy athletic runner shoe (Blender -Y = forward)
        ankle_collar = sc.sd_round_cone(p, (lx, 0.004, 0.095), (lx, 0.014, 0.052), 0.0340, 0.0385)
        heel = sc.sd_ellipsoid(p, (lx, 0.025, 0.038), (0.038, 0.043, 0.036))
        midfoot = sc.sd_round_cone(p, (lx, 0.014, 0.044), (lx, -0.105, 0.029), 0.040, 0.040)
        toe_box = sc.sd_ellipsoid(p, (lx, -0.128, 0.025), (0.043, 0.058, 0.025))
        sole_pad = sc.sd_round_cone(p, (lx, 0.026, 0.016), (lx, -0.132, 0.016), 0.041, 0.043)
        shoe = sc.smin(ankle_collar, heel, 0.016)
        shoe = sc.smin(shoe, midfoot, 0.018)
        shoe = sc.smin(shoe, toe_box, 0.016)
        shoe = sc.smin(shoe, sole_pad, 0.012)
        shoe = sc.smax(shoe, sc.sd_plane(p, (0.0, 0.0, 0.002), (0.0, 0.0, -1.0)), 0.0045)

        d = sc.smin(thigh, knee, 0.016)
        d = sc.smin(d, shin, 0.016)
        d = sc.smin(d, shoe, 0.012)

        # Subtle concave channels for crisp hip ball-joint ring, knee ring, ankle ring
        n_hip = np.array([sx * 0.22, 0.0, -0.975], dtype=np.float32)
        c_hip = np.array([lx - sx * 0.004, 0.002, 0.850], dtype=np.float32)
        g_hip = np.abs(np.sum((p - c_hip) * n_hip, axis=-1)) - np.float32(0.0046)
        g_knee = np.abs(p[:, 2] - np.float32(0.470)) - np.float32(0.0044)
        g_ank = np.abs(p[:, 2] - np.float32(0.095)) - np.float32(0.0038)
        d = sc.sd_groove(d, np.minimum(np.minimum(g_hip, g_knee), g_ank), depth=0.0014, k=0.0022)
        return d

    def leg_weight_fn(co):
        z, y = co.z, co.y
        if z >= 0.510:
            return {ul: 1.0}
        if z >= 0.430:
            w = smoothstep_scalar(0.430, 0.510, z)
            return {ul: w, ll: 1.0 - w}
        if z >= 0.115:
            return {ll: 1.0}
        if z >= 0.070:
            w = smoothstep_scalar(0.070, 0.115, z)
            return {ll: w, ft: 1.0 - w}
        if y <= -0.115:
            return {ts: 1.0}
        if y <= -0.078:
            w_toe = 1.0 - smoothstep_scalar(-0.115, -0.078, y)
            return {ft: 1.0 - w_toe, ts: w_toe}
        return {ft: 1.0}

    leg_rings = [
        # Clean circular ball-joint hip ring right where the thigh meets the dummy pelvis!
        dict(center=(lx - sx * 0.004, 0.002, 0.850), axis=(sx * 0.22, 0.0, -0.975),
             band_width=0.0092, col_key="seam_dark", r_hint=0.085, protrude=0.0018, segs=28,
             weight_fn=lambda co: {ul: 1.0}),
        # Crisp horizontal knee joint ring
        dict(center=(lx, -0.002, 0.470), axis=(0, 0, 1), band_width=0.0086,
             col_key="seam_dark", r_hint=0.070, protrude=0.0016, segs=28, weight_fn=leg_weight_fn),
        # Crisp horizontal ankle joint ring
        dict(center=(lx, 0.002, 0.095), axis=(0, 0, 1), band_width=0.0076,
             col_key="seam_dark", r_hint=0.055, protrude=0.0016, segs=26, weight_fn=leg_weight_fn),
    ]

    return {
        "group": grp,
        "parts": [{
            "name": f"leg_sdf_{side}",
            "sdf": leg_sdf,
            "bmin": (lx - 0.084, -0.198, -0.006),
            "bmax": (lx + 0.084,  0.084,  0.940),
            "h": 0.0036,
            "target_tris": 2220,
            "color_and_mat": _pure_white_mat,
            "sole_bisect_z": 0.022,  # Exact horizontal plane cut for razor-sharp rubber outsole!
            "weight_fn": leg_weight_fn,
            "rings": leg_rings,
            "medallions": [],
        }],
    }


def all_group_specs():
    return [
        head_spec(),
        body_spec(),
        arm_spec("Left", 1),
        arm_spec("Right", -1),
        leg_spec("Left", 1),
        leg_spec("Right", -1),
    ]
