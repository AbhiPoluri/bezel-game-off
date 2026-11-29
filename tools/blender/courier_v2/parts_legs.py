"""Courier V2 ("Calibre-X") — Assembly 2: Exposed-Chassis Legs, Stilt-Tier Knee Drum & Mechanical Sneakers.

Built completely from scratch with ZERO fat leg tubes:
  - Open twin-rail anodized dark structural femur & tibia trusses with cross-braces.
  - Hero Stilt-style coaxial rotary knee drum (Z=0.470 m): stacked grooved dark bearing discs,
    10 visible hex bolts, contrasting Bone bolted outer hub cap with Drift/Rush bezel glow,
    upper & lower dark clevis fork yokes, and dual chrome/black hydraulic pistons on pivoted pins!
  - 3 stacked, gapped, corner-bolted curved Bone feminine thigh fairings + 2 shin fairings wrapping
    only the front/outer arc so the inner truss, chrome pistons, and routed cables stay wide open!
  - Twin exposed chrome/black rear Achilles hydraulic damper pistons driving the ankle/heel.
  - Miniature rotary ankle drum + multi-part engineered technical runner sneaker with exposed heel
    suspension shock pistons, torsion arch, dual midfoot exoskeleton ribs & lug outsole.
"""
import math
import bmesh
from mathutils import Vector

from kit import LEG_X, smoothstep


def build_leg(ctx, side, sx):
    grp = "leg_l" if sx > 0 else "leg_r"
    ul = side + "UpperLeg"
    ll = side + "LowerLeg"
    ft = side + "Foot"
    ts = side + "Toes"
    lx = sx * LEG_X
    accent = "still" if sx > 0 else "redline"
    knee_accent = "drift" if sx > 0 else "rush"

    # ==================================================================================
    # 1. HIP ROTARY BEARING DRUM + OPEN FEMUR TRUSS + DUAL CHROME THIGH PISTONS!
    # ==================================================================================
    ctx.build_stilt_joint_drum(
        grp, f"hip_drum_{side}",
        center=(lx, 0.004, 0.878),
        axis_vec=(1, 0, 0), r_drum=0.032, width=0.064,
        cap_side=sx, accent_color=None, n_bolts=8,
        bone=ul, add_clevis=True, clevis_up_dir=(0, 0, 1), clevis_dn_dir=(0, 0, -1),
    )

    # Open Twin-Spar Dark Machined Femur Structural Truss (NO solid thigh tube!)
    for sy_s in (-1, 1):
        ctx.build_strut(grp, f"femur_spar_{side}_{sy_s}",
                        (lx + sx * 0.004, sy_s * 0.022, 0.840),
                        (lx,              sy_s * 0.018, 0.506),
                        0.018, 0.013, color="ink", bone=ul, bevel=0.0018)
    # Angled femur truss cross-braces (visible through side & rear open frame!)
    for zb, sy_a, sy_b in ((0.77, -1, 1), (0.67, 1, -1), (0.57, -1, 1)):
        ctx.build_strut(grp, f"femur_xbrace_{side}_{int(zb*100)}",
                        (lx, sy_a * 0.020, zb + 0.044),
                        (lx, sy_b * 0.019, zb - 0.044),
                        0.010, 0.009, color="graphite", bone=ul, bevel=0.0012)

    # TWO BIG GLEAMING CHROME/BLACK HYDRAULIC THIGH ACTUATORS (Quad front + Hamstring rear!)
    ctx.build_hydraulic_piston(
        grp, f"quad_piston_{side}",
        p_base=(lx + sx * 0.014, -0.046, 0.828),
        p_tip=(lx + sx * 0.008, -0.036, 0.520),
        r_cyl=0.0105, bone=ul, pin_axis=(1, 0, 0), cyl_frac=0.56,
    )
    ctx.build_hydraulic_piston(
        grp, f"hamstring_piston_{side}",
        p_base=(lx - sx * 0.006, 0.048, 0.836),
        p_tip=(lx - sx * 0.004, 0.038, 0.514),
        r_cyl=0.0100, bone=ul, pin_axis=(1, 0, 0), cyl_frac=0.54,
    )
    # Outer lateral secondary damper rod along the open lateral thigh!
    ctx.build_hydraulic_piston(
        grp, f"thigh_lat_damper_{side}",
        p_base=(lx + sx * 0.056, 0.016, 0.805),
        p_tip=(lx + sx * 0.042, 0.014, 0.516),
        r_cyl=0.0072, bone=ul, pin_axis=(0, 1, 0), cyl_frac=0.52,
    )

    # 3 STACKED CORNER-BOLTED CURVED BONE FEMININE THIGH FAIRING HALF-SHELLS!
    # Wraps ONLY front/outer 165 deg (leaving rear hamstring piston, dark truss & cables WIDE OPEN!)
    a0_th, a1_th = (-145, 20) if sx > 0 else (-200, -35)
    ctx.build_curved_fairing(
        grp, f"thigh_fairing_top_{side}", [
            {"c": (lx + sx * 0.006, -0.006, 0.728), "rx": 0.070, "ry": 0.076},
            {"c": (lx + sx * 0.008, -0.004, 0.788), "rx": 0.077, "ry": 0.083},
            {"c": (lx + sx * 0.005,  0.002, 0.842), "rx": 0.075, "ry": 0.080,
             "dz_fn": lambda u: 0.018 * (u if sx > 0 else 1.0 - u)},
        ], a0_th, a1_th, thick=0.0042, color="bone", bone=ul, nu=8,
        add_bolts=True, bolt_r=0.0024, subsurf_hi=2, subsurf_game=0,
    )
    ctx.build_curved_fairing(
        grp, f"thigh_fairing_mid_{side}", [
            {"c": (lx + sx * 0.003, -0.006, 0.622), "rx": 0.059, "ry": 0.065},
            {"c": (lx + sx * 0.005, -0.006, 0.672), "rx": 0.065, "ry": 0.071},
            {"c": (lx + sx * 0.006, -0.006, 0.720), "rx": 0.069, "ry": 0.075},
        ], a0_th, a1_th, thick=0.0040, color="bone", bone=ul, nu=8,
        add_bolts=True, bolt_r=0.0022, add_louvers=True, subsurf_hi=2, subsurf_game=0,
    )
    ctx.build_curved_fairing(
        grp, f"thigh_fairing_low_{side}", [
            {"c": (lx + sx * 0.001, -0.005, 0.518), "rx": 0.048, "ry": 0.053,
             "dz_fn": lambda u: -0.012 * math.sin(u * math.pi)},
            {"c": (lx + sx * 0.002, -0.006, 0.566), "rx": 0.053, "ry": 0.059},
            {"c": (lx + sx * 0.003, -0.006, 0.614), "rx": 0.058, "ry": 0.064},
        ], a0_th, a1_th, thick=0.0038, color="bone", bone=ul, nu=7,
        add_bolts=True, bolt_r=0.0020, subsurf_hi=2, subsurf_game=0,
    )

    # ==================================================================================
    # 2. HERO SHOWSTOPPER: STILT COAXIAL MULTI-DISC ROTARY KNEE DRUM (Z = 0.470 m)!!
    # Directly mirrors the owner's uploaded close-up Stilt knee reference!
    # ==================================================================================
    knee_w = lambda co: {ul: smoothstep(0.440, 0.500, co.z),
                         ll: 1.0 - smoothstep(0.440, 0.500, co.z)}
    ctx.build_stilt_joint_drum(
        grp, f"knee_drum_{side}",
        center=(lx, -0.002, 0.470),
        axis_vec=(1, 0, 0), r_drum=0.036, width=0.054,
        cap_side=sx, accent_color=knee_accent, n_bolts=10,
        weight_fn=knee_w, add_clevis=True,
        clevis_up_dir=(0, 0, 1), clevis_dn_dir=(0, 0, -1),
    )
    # Sleek floating corner-bolted curved Bone patella shield guarding front of knee drum!
    ctx.build_curved_fairing(
        grp, f"knee_patella_cap_{side}", [
            {"c": (lx, -0.004, 0.444), "rx": 0.036, "ry": 0.046, "dz_fn": lambda u: -0.006 * math.sin(u * math.pi)},
            {"c": (lx, -0.005, 0.470), "rx": 0.039, "ry": 0.050},
            {"c": (lx, -0.004, 0.496), "rx": 0.036, "ry": 0.046, "dz_fn": lambda u: 0.006 * math.sin(u * math.pi)},
        ], -128, -52, thick=0.0036, color="bone", weight_fn=knee_w, nu=5,
        add_bolts=True, bolt_r=0.0018, subsurf_hi=2, subsurf_game=0,
    )
    # Twin parallel flexible dark hydraulic hoses sweeping past the rear knee with steel clamps!
    for ci, x_off in enumerate((-0.011, 0.011)):
        ctx.build_cable(grp, f"leg_cable_{side}_{ci}", [
            (lx + x_off, 0.036, 0.640),
            (lx + x_off, 0.044, 0.530),
            (lx + x_off, 0.046, 0.470),
            (lx + x_off, 0.044, 0.405),
            (lx + x_off, 0.036, 0.270),
        ], radius=0.0026, color="ink", weight_fn=knee_w, segs=6, add_clamps=True)

    # ==================================================================================
    # 3. OPEN TIBIA TRUSS + TWIN CHROME ACHILLES PISTONS + BOLTED SHIN FAIRINGS!
    # ==================================================================================
    # Open Twin-Spar Dark Machined Tibia Frame (NO solid calf cylinder!)
    for sy_t in (-1, 1):
        ctx.build_strut(grp, f"tibia_spar_{side}_{sy_t}",
                        (lx, sy_t * 0.016, 0.432),
                        (lx, sy_t * 0.012, 0.112),
                        0.016, 0.011, color="ink", bone=ll, bevel=0.0015)
    for zb, sy_a, sy_b in ((0.36, -1, 1), (0.26, 1, -1), (0.17, -1, 1)):
        ctx.build_strut(grp, f"tibia_xbrace_{side}_{int(zb*100)}",
                        (lx, sy_a * 0.015, zb + 0.038),
                        (lx, sy_b * 0.014, zb - 0.038),
                        0.009, 0.008, color="graphite", bone=ll, bevel=0.0010)

    # TWIN EXPOSED GLEAMING CHROME/BLACK REAR ACHILLES HYDRAULIC DAMPER PISTONS!
    # Run visibly down the open back of the calf from upper-calf clevis brackets -> ankle heel!
    ach_w = lambda co: {ll: smoothstep(0.075, 0.145, co.z), ft: 1.0 - smoothstep(0.075, 0.145, co.z)}
    for side_k in (-1, 1):
        ctx.build_hydraulic_piston(
            grp, f"achilles_piston_{side}_{side_k}",
            p_base=(lx + side_k * 0.022, 0.042, 0.388),
            p_tip=(lx + side_k * 0.020, 0.048, 0.095),
            r_cyl=0.0074, weight_fn=ach_w, pin_axis=(1, 0, 0), cyl_frac=0.52,
        )

    # 2 Stacked Corner-Bolted Curved Anterior Shin Fairings (front 150 deg only -> back pistons wide open!)
    a0_sh, a1_sh = (-160, -20)
    ctx.build_curved_fairing(
        grp, f"shin_fairing_top_{side}", [
            {"c": (lx, 0.004, 0.278), "rx": 0.046, "ry": 0.048},
            {"c": (lx, 0.002, 0.345), "rx": 0.050, "ry": 0.052},
            {"c": (lx, 0.000, 0.418), "rx": 0.045, "ry": 0.048, "dz_fn": lambda u: 0.010 * math.sin(u * math.pi)},
        ], a0_sh, a1_sh, thick=0.0038, color="graphite", bone=ll, nu=7,
        add_bolts=True, bolt_r=0.0020, add_louvers=True, subsurf_hi=2, subsurf_game=0,
    )
    ctx.build_curved_fairing(
        grp, f"shin_fairing_low_{side}", [
            {"c": (lx, 0.002, 0.126), "rx": 0.032, "ry": 0.036},
            {"c": (lx, 0.004, 0.198), "rx": 0.038, "ry": 0.041},
            {"c": (lx, 0.004, 0.270), "rx": 0.045, "ry": 0.047},
        ], a0_sh, a1_sh, thick=0.0036, color="bone", bone=ll, nu=7,
        add_bolts=True, bolt_r=0.0018, subsurf_hi=2, subsurf_game=0,
    )

    # Machined Glowing Ankle Speed-Band Collar + Miniature Stilt Rotary Ankle Drum (Z = 0.085 m)!
    ctx.build_ring_loft(grp, f"ankle_bezel_collar_{side}", [
        {"c": (lx, 0.003, 0.104), "rx": 0.030, "ry": 0.034, "band": accent},
        {"c": (lx, 0.003, 0.118), "rx": 0.032, "ry": 0.036, "band": accent},
    ], sides=12, bone=ll, cap_start=False, cap_end=False, subsurf_hi=2, subsurf_game=0)

    ankle_w = lambda co: {ll: smoothstep(0.068, 0.102, co.z), ft: 1.0 - smoothstep(0.068, 0.102, co.z)}
    ctx.build_stilt_joint_drum(
        grp, f"ankle_drum_{side}",
        center=(lx, 0.004, 0.085),
        axis_vec=(1, 0, 0), r_drum=0.022, width=0.062,
        cap_side=sx, accent_color=accent, n_bolts=6,
        weight_fn=ankle_w, add_clevis=False,
    )

    # ==================================================================================
    # 4. ENGINEERED MECHANICAL RUNNER SNEAKERS (Exposed Heel Shock Pistons + Bolted Vamp!)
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
        return ctx.register_part(grp, name, bm, face_colors, weight_fn=shoe_w,
                                 subsurf_hi=subsurf_hi, subsurf_game=subsurf_game)

    # Sculpted athletic sneaker upper + sleek black toe bumper
    toe_dy = lambda a: -0.014 * max(0.0, math.sin(a))
    shoe_loft(f"shoe_upper_{side}", [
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

    # High-ankle mechanical bootie collar (tucked cleanly inside shoe_upper at Z=0.056 -> zero poke-through!)
    tongue_dz = lambda a: 0.020 * max(0.0, -math.sin(a)) + 0.010 * max(0.0, math.sin(a))
    ctx.build_ring_loft(grp, f"shoe_bootie_{side}", [
        {"c": (lx, 0.002, 0.058), "rx": 0.036, "ry": 0.044, "band": "graphite", "cap_color": "graphite"},
        {"c": (lx, 0.000, 0.084), "rx": 0.038, "ry": 0.045, "dz_fn": tongue_dz, "band": "ink"},
        {"c": (lx, 0.002, 0.102), "rx": 0.034, "ry": 0.040, "dz_fn": tongue_dz, "band": "ink", "cap_color": "ink"},
    ], sides=10, bone=ft, subsurf_hi=2, subsurf_game=0)

    # Open-Frame Mechanical Heel Suspension Pod + EXPOSED CHROME/BLACK HEEL SHOCK PISTONS!
    ctx.build_box(grp, f"sole_heel_base_{side}", (0.098, 0.102, 0.012),
                  (lx, 0.030, 0.006), (0, 0, 0), color="ink", bone=ft,
                  bevel=0.003, taper_y=(1.02, 0.84), smooth=True)
    ctx.build_box(grp, f"sole_heel_top_{side}", (0.092, 0.098, 0.014),
                  (lx, 0.032, 0.031), (0.05, 0, 0), color="concrete", bone=ft,
                  bevel=0.004, taper_y=(1.02, 0.82), smooth=True)
    # Recessed dark center pillar leaving OPEN side suspension windows for the chrome shocks!
    ctx.build_box(grp, f"sole_heel_pillar_{side}", (0.058, 0.068, 0.022),
                  (lx, 0.030, 0.018), (0, 0, 0), color="ink_deep", bone=ft, bevel=0.002)
    for side_k in (1, -1):
        ctx.build_hydraulic_piston(
            grp, f"shoe_heel_shock_{side}_{side_k}",
            p_base=(lx + side_k * 0.044, 0.056, 0.030),
            p_tip=(lx + side_k * 0.044, 0.004, 0.013),
            r_cyl=0.0042, bone=ft, pin_axis=(1, 0, 0), cyl_frac=0.52, segs=6,
        )

    # Lifted Carbon Torsion Arch Bridge + Glowing Ventral Accent Spine
    ctx.build_box(grp, f"sole_arch_{side}", (0.072, 0.076, 0.022),
                  (lx, -0.026, 0.020), (-0.05, 0, 0), color="graphite", bone=ft, bevel=0.004, smooth=True)
    ctx.build_box(grp, f"sole_arch_spine_{side}", (0.008, 0.058, 0.006),
                  (lx, -0.026, 0.009), (-0.05, 0, 0), color=accent, bone=ft, bevel=0.0015)

    # Tucked Forefoot Propulsion Midsole + Sprint Toe Rocker + Bake-Only Tread Grooves
    shoe_loft(f"sole_forefoot_{side}", [
        {"y": -0.038, "cz": 0.020, "rx": 0.051, "rz": 0.021, "fb": 0.45, "band": "concrete"},
        {"y": -0.086, "cz": 0.016, "rx": 0.056, "rz": 0.019, "fb": 0.42, "band": "concrete"},
        {"y": -0.125, "cz": 0.015, "rx": 0.053, "rz": 0.017, "fb": 0.44, "band": "ink"},
        {"y": -0.158, "cz": 0.016, "rx": 0.043, "rz": 0.015, "fb": 0.48, "band": "ink"},
        {"y": -0.181, "cz": 0.020, "rx": 0.025, "rz": 0.011, "fb": 0.58, "band": "ink"},
    ], sides=10, subsurf_hi=2, subsurf_game=0)
    for gy in (-0.068, -0.102, -0.136):
        ctx.build_box(grp, f"tread_groove_{side}_{int(-gy*1000)}", (0.084, 0.014, 0.005),
                      (lx, gy, 0.0025), (0, 0, 0), color="ink_deep", weight_fn=shoe_w,
                      bevel=0.0012, bake_only=True)

    # Dual Bolted Swept TPU Midfoot Exoskeleton Ribs + External Still/Redline Heel Cradle!
    for side_k in (1, -1):
        for r_idx, (ry, rz, rh) in enumerate(((-0.022, 0.051, 0.044), (-0.056, 0.044, 0.038))):
            ctx.build_box(grp, f"shoe_cage_rib_{side}_{side_k}_{r_idx}",
                          (0.012, 0.020, rh), (lx + side_k * 0.046, ry, rz),
                          (0.36, side_k * 0.16, 0), color="graphite", bone=ft, bevel=0.003, smooth=True)
            ctx.build_hex_bolt(grp, f"shoe_cage_bolt_{side}_{side_k}_{r_idx}",
                               (lx + side_k * 0.052, ry - 0.005, rz + 0.012), (side_k, 0, 0),
                               radius=0.0024, height=0.0018, color="gunmetal", bone=ft)
    ctx.build_arc(grp, f"shoe_heel_cage_{side}", 0.039, 0.048, 0.026, 14, 166,
                  (lx, 0.030, 0.048), (0.08, 0, 0),
                  color=accent, bone=ft, segs_lo=8, subsurf_hi=2, subsurf_game=0)
