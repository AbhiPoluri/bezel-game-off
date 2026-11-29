"""Courier V2 ("Calibre-X") — Assembly 3: Exposed-Spine Feminine Torso & Bolted Aero-Visored Head.

Built completely from scratch with ZERO solid mannequin torso cylinder:
  - Articulated 6-vertebra dark mechanical spinal column along the feminine lumbar S-curve.
  - 4 gleaming chrome/black hydraulic torso stabilizer pistons (anterior obliques + dorsal
    paraspinals) + routed flexible hydraulic cables -> genuine see-through waist mechanics!
  - Sculpted dark pelvic chassis block + corner-bolted curved iliac hip fairings.
  - Split, corner-bolted curved Bone feminine pectoral & scapular carapace shells framing the
    flush 4-band sternum telemetry badge and the 270-deg bolted dorsal Bezel dial hub.
  - Exposed 5-vertebra cervical neck column + twin chrome cervical pistons + looping cables.
  - Sleek feminine Bezel aero-visored head with machined visor gasket, panoramic obsidian visor,
    and Stilt-style bolted rotary temple bezel hubs (Still port / Redline starboard).
"""
import math
from mathutils import Vector

from kit import smoothstep


def build_body(ctx):
    def body_w(co: Vector):
        w_spine = smoothstep(0.955, 1.145, co.z)
        return {"Spine": w_spine, "Hips": 1.0 - w_spine}

    # ==================================================================================
    # 1. EXPOSED ARTICULATED MECHANICAL SPINE + 4 CHROME WAIST STABILIZER PISTONS!
    # ==================================================================================
    # Central dark anodized spinal column shaft (curved naturally along feminine lumbar lordosis!)
    spine_pts = [
        (0.0,  0.012, 0.905),
        (0.0,  0.010, 0.960),
        (0.0,  0.004, 1.020),
        (0.0,  0.006, 1.080),
        (0.0,  0.014, 1.145),
        (0.0,  0.022, 1.220),
        (0.0,  0.018, 1.320),
        (0.0,  0.008, 1.415),
    ]
    for i in range(len(spine_pts) - 1):
        ctx.build_cyl("body", f"spine_shaft_{i}", spine_pts[i], spine_pts[i + 1],
                      0.022, 0.022, color="ink", weight_fn=body_w, segs=10, bevel=0.0012)

    # 6 Stepped Machined Lumbar/Thoracic Vertebra Discs with Dorsal Fins (visible in waist gap!)
    for vi, (vz, vy, rx, ry) in enumerate((
        (0.975, 0.010, 0.044, 0.038),
        (1.008, 0.006, 0.040, 0.036),
        (1.040, 0.004, 0.038, 0.035),
        (1.072, 0.006, 0.040, 0.036),
        (1.104, 0.010, 0.044, 0.038),
        (1.136, 0.014, 0.050, 0.041),
    )):
        ctx.build_cyl("body", f"vertebra_disc_{vi}",
                      (0, vy, vz - 0.010), (0, vy, vz + 0.010),
                      rx, rx * 0.94, color="graphite", weight_fn=body_w, segs=12, bevel=0.0018)
        # Dorsal machined spinous process fin on back of each vertebra!
        ctx.build_box("body", f"vertebra_fin_{vi}", (0.014, 0.028, 0.015),
                      (0, vy + ry * 0.95, vz), (0.18, 0, 0), color="ink",
                      weight_fn=body_w, bevel=0.0018)

    # 4 GLEAMING CHROME/BLACK HYDRAULIC WAIST & SPINE STABILIZER PISTONS (SEE-THROUGH WAIST!)
    for sx in (1, -1):
        side = "L" if sx > 0 else "R"
        # Anterior oblique abdominal piston (sweeping inward along feminine hourglass taper!)
        ctx.build_hydraulic_piston(
            "body", f"waist_front_piston_{side}",
            p_base=(sx * 0.088, -0.048, 1.180),
            p_tip=(sx * 0.072, -0.042, 0.945),
            r_cyl=0.0092, weight_fn=body_w, pin_axis=(1, 0, 0), cyl_frac=0.52,
        )
        # Lateral oblique waist piston (angled cleanly from ribcage to iliac crest!)
        ctx.build_hydraulic_piston(
            "body", f"waist_side_piston_{side}",
            p_base=(sx * 0.108, 0.006, 1.175),
            p_tip=(sx * 0.106, 0.012, 0.942),
            r_cyl=0.0085, weight_fn=body_w, pin_axis=(0, 1, 0), cyl_frac=0.50,
        )
        # Dorsal paraspinal hydraulic piston descending from scapula frame down to pelvis!
        ctx.build_hydraulic_piston(
            "body", f"waist_back_piston_{side}",
            p_base=(sx * 0.044, 0.070, 1.210),
            p_tip=(sx * 0.050, 0.064, 0.935),
            r_cyl=0.0088, weight_fn=body_w, pin_axis=(1, 0, 0), cyl_frac=0.54,
        )
        # Sweeping flexible dark hydraulic cables linking ribcage to pelvis with clamps!
        ctx.build_cable("body", f"waist_cable_{side}", [
            (sx * 0.078, 0.042, 1.195),
            (sx * 0.068, 0.048, 1.070),
            (sx * 0.078, 0.052, 0.945),
        ], radius=0.0032, color="ink", weight_fn=body_w, segs=6, add_clamps=True)

    # ==================================================================================
    # 2. SCULPTED PELVIC CHASSIS BLOCK & BOLTED CURVED ILIAC HIP FAIRINGS (`Hips`)!
    # ==================================================================================
    ctx.build_ring_loft("body", "pelvis_chassis", [
        {"c": (0,  0.008, 0.806), "rx": 0.050, "ry": 0.054, "band": "ink", "cap_color": "ink"},
        {"c": (0,  0.012, 0.855), "rx": 0.092, "ry": 0.078, "band": "ink"},
        {"c": (0,  0.014, 0.905), "rx": 0.116, "ry": 0.086, "band": "graphite"},
        {"c": (0,  0.010, 0.952), "rx": 0.108, "ry": 0.076, "band": "ink", "cap_color": "ink"},
    ], sides=10, bone="Hips", subsurf_hi=2, subsurf_game=1)
    # Cross-hip structural bridge bar linking the pelvis cleanly into both hip rotary drums!
    ctx.build_cyl("body", "pelvis_axle_bar", (-0.120, 0.004, 0.878), (0.120, 0.004, 0.878),
                  0.022, 0.022, color="ink", bone="Hips", segs=12, bevel=0.0015)

    # Corner-bolted curved Bone iliac hip crest fairings (feminine hip silhouette!)
    for sx in (1, -1):
        side = "L" if sx > 0 else "R"
        a0_h, a1_h = (-58, 58) if sx > 0 else (122, 238)
        ctx.build_curved_fairing(
            "body", f"iliac_hip_fairing_{side}", [
                {"c": (0.0, 0.012, 0.888), "rx": 0.140, "ry": 0.095},
                {"c": (0.0, 0.010, 0.946), "rx": 0.132, "ry": 0.088},
            ], a0_h, a1_h, thick=0.0042, color="bone", bone="Hips", nu=5,
            add_bolts=True, bolt_r=0.0022, subsurf_hi=2, subsurf_game=0,
        )

    # ==================================================================================
    # 3. OPEN THORACIC TRUSS + LAYERED CORNER-BOLTED BONE FEMININE CHEST & BACK SHELLS!
    # ==================================================================================
    # Compact dark structural thoracic core & shoulder crossbar (graceful feminine V-taper!)
    ctx.build_box("body", "thorax_truss_core", (0.205, 0.122, 0.188),
                  (0.0, 0.004, 1.290), (0, 0, 0), color="ink", bone="Spine",
                  bevel=0.012, taper_z=(0.64, 0.98), smooth=True)
    # Clavicle horizontal structural beam spanning shoulder-to-shoulder
    ctx.build_cyl("body", "clavicle_beam", (-0.178, 0.000, 1.380), (0.178, 0.000, 1.380),
                  0.018, 0.018, color="graphite", bone="Spine", segs=12, bevel=0.0014)
    # Machined neck base collar ring
    ctx.build_cyl("body", "neck_base_collar", (0, 0.006, 1.404), (0, 0.006, 1.426),
                  0.064, 0.052, color="graphite", bone="Spine", segs=14, bevel=0.0020)

    # SPLIT CORNER-BOLTED CURVED BONE FEMININE PECTORAL SHELL PLATES (graceful V-collar sweep!)
    for sx in (1, -1):
        side = "L" if sx > 0 else "R"
        a0_c, a1_c = (-85, -14) if sx > 0 else (-166, -95)
        ctx.build_curved_fairing(
            "body", f"chest_pec_fairing_{side}", [
                {"c": (0.0, -0.004, 1.186), "rx": 0.130, "ry": 0.094,
                 "dz_fn": lambda u: -0.014 * (1.0 - abs(2.0 * u - 1.0))},
                {"c": (0.0, -0.010, 1.282), "rx": 0.148, "ry": 0.110},
                {"c": (0.0, -0.004, 1.366), "rx": 0.150, "ry": 0.092,
                 "dz_fn": lambda u, sx=sx: 0.018 * (u if sx > 0 else 1.0 - u) - 0.010 * (1.0 - (u if sx > 0 else 1.0 - u))},
            ], a0_c, a1_c, thick=0.0045, color="bone", bone="Spine", nu=6,
            add_bolts=True, bolt_r=0.0024, add_louvers=True, subsurf_hi=2, subsurf_game=0,
        )

    # Flush 4-Band Sternum Speed-Telemetry Housing seated cleanly proud of center sternum seam!
    ctx.build_box("body", "sternum_housing", (0.074, 0.014, 0.028),
                  (0.0, -0.106, 1.326), (0.14, 0, 0), color="ink_deep", bone="Spine", bevel=0.0020)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        bx = -0.023 + i * 0.0155
        bh = 0.009 + i * 0.0032
        ctx.build_box("body", f"sternum_band_{i}", (0.0095, 0.008, bh),
                      (bx, -0.112, 1.319 + bh * 0.5), (0.14, 0, 0), color=ckey, bone="Spine", bevel=0.0008)

    # SPLIT CORNER-BOLTED CURVED BONE DORSAL SCAPULA SHELL PLATES (Left & Right!)
    for sx in (1, -1):
        side = "L" if sx > 0 else "R"
        a0_b, a1_b = (16, 84) if sx > 0 else (96, 164)
        ctx.build_curved_fairing(
            "body", f"scapula_fairing_{side}", [
                {"c": (0.0, 0.006, 1.192), "rx": 0.128, "ry": 0.090},
                {"c": (0.0, 0.010, 1.292), "rx": 0.144, "ry": 0.100},
                {"c": (0.0, 0.006, 1.374), "rx": 0.146, "ry": 0.088},
            ], a0_b, a1_b, thick=0.0045, color="bone", bone="Spine", nu=6,
            add_bolts=True, bolt_r=0.0024, subsurf_hi=2, subsurf_game=0,
        )

    # 270-Degree Bolted Dorsal Bezel Dial Housing (signature Bezel back emblem!)
    ctx.build_arc("body", "dorsal_bezel_base", 0.044, 0.066, 0.011, -45, 225,
                  (0, 0.104, 1.298), (math.pi / 2 + 0.06, 0, 0),
                  color="graphite", bone="Spine", segs_lo=16, subsurf_hi=2, subsurf_game=0)
    for i, ckey in enumerate(("still", "drift", "rush", "redline")):
        a0 = 205 - i * 64
        a1 = a0 - 46
        ctx.build_arc("body", f"dorsal_band_{i}", 0.049, 0.061, 0.007, a1, a0,
                      (0, 0.109, 1.298), (math.pi / 2 + 0.06, 0, 0),
                      color=ckey, bone="Spine", segs_lo=6, subsurf_hi=2, subsurf_game=0)
    ctx.build_cyl("body", "dorsal_center_hub", (0, 0.094, 1.298), (0, 0.112, 1.298),
                  0.022, 0.019, color="ink", bone="Spine", segs=12, bevel=0.0018)
    ctx.build_cyl("body", "dorsal_center_cap", (0, 0.108, 1.298), (0, 0.116, 1.298),
                  0.012, 0.010, color="chrome", bone="Spine", segs=10, bevel=0.0010)


def build_head(ctx):
    # ==================================================================================
    # 1. EXPOSED 5-VERTEBRA CERVICAL NECK SPINE + TWIN CHROME HYDRAULIC PISTONS + CABLES!
    # ==================================================================================
    ctx.build_cyl("head", "neck_spine_core", (0, 0.006, 1.420), (0, 0.002, 1.515),
                  0.016, 0.015, color="ink", bone="Head", segs=10, bevel=0.0010)
    for ni, nz in enumerate((1.434, 1.452, 1.470, 1.488, 1.504)):
        ctx.build_cyl("head", f"neck_vertebra_{ni}", (0, 0.005, nz - 0.006), (0, 0.005, nz + 0.006),
                      0.032 - ni * 0.0005, 0.030 - ni * 0.0005, color="graphite",
                      bone="Head", segs=12, bevel=0.0014)
    for sx in (1, -1):
        side = "L" if sx > 0 else "R"
        # Twin gleaming chrome/black cervical pistons (like Stilt neck actuators!)
        ctx.build_hydraulic_piston(
            "head", f"neck_piston_{side}",
            p_base=(sx * 0.035, -0.022, 1.422),
            p_tip=(sx * 0.032, -0.004, 1.506),
            r_cyl=0.0046, bone="Head", pin_axis=(1, 0, 0), cyl_frac=0.52, segs=6,
        )
        # Looping slender cervical hydraulic cable!
        ctx.build_cable("head", f"neck_cable_{side}", [
            (sx * 0.044, 0.016, 1.426),
            (sx * 0.040, 0.026, 1.468),
            (sx * 0.036, 0.014, 1.508),
        ], radius=0.0020, color="ink", bone="Head", segs=6, add_clamps=False)

    # ==================================================================================
    # 2. SLEEK FEMININE BEZEL AERO-VISORED HEAD + STILT BOLTED TEMPLE BEZEL HUBS!
    # ==================================================================================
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

    head_hi, _ = ctx.build_ring_loft("head", "head_aero_cranium", [
        {"c": (0, -0.012, 1.490), "rx": 0.032, "ry": 0.042, "band": "graphite", "cap_color": "graphite"},
        {"c": (0, -0.009, 1.512), "rx": 0.056, "ry": 0.068, "dz_fn": jaw_dz, "band": "graphite"},
        {"c": (0, -0.006, 1.530), "rx": 0.067, "ry": 0.081, "dz_fn": jaw_dz, "band": "ink_deep"},
        {"c": (0, -0.006, 1.534), "rx": 0.065, "ry": 0.079, "dz_fn": jaw_dz, "band": "bone"},
        {"c": (0, -0.002, 1.564), "rx": 0.080, "ry": 0.095, "band": "bone"},
        {"c": (0,  0.003, 1.596), "rx": 0.083, "ry": 0.102, "band": "bone"},
        {"c": (0,  0.008, 1.628), "rx": 0.081, "ry": 0.103, "band": "bone"},
        {"c": (0,  0.010, 1.656), "rx": 0.074, "ry": 0.096, "band": "bone"},
        {"c": (0,  0.010, 1.678), "rx": 0.058, "ry": 0.078, "band": "bone"},
        {"c": (0,  0.008, 1.694), "rx": 0.036, "ry": 0.050, "band": "bone"},
        {"c": (0,  0.005, 1.703), "rx": 0.016, "ry": 0.024, "band": "bone", "cap_color": "bone"},
    ], sides=10, profile_fn=head_prof, bone="Head", subsurf_hi=2, subsurf_game=1)

    # Sculpted continuous dark chin/jawline respirator bezel framing lower visor
    ctx.build_shell_plate(
        "head", "head_jaw_bezel", head_hi, (-1.0, 1.0), (0.0, 1.0),
        lambda u, v: Vector((
            0.11 * math.sin(math.radians(u * 82.0)),
            -0.11 * math.cos(math.radians(u * 82.0)),
            1.516 + v * 0.034 + 0.020 * (u * u),
        )),
        color_key="graphite", bone="Head", nu=8, nv=2, offset=0.0008, thick=0.0022,
        subsurf_hi=2, subsurf_game=0, hi_bevel=0.0006,
    )

    # Panoramic wraparound obsidian visor seated inside machined dark gasket + Still brow pip
    def visor_pos(u, v):
        ang = math.radians(74.0) * u
        t = u * u
        z_lo = 1.546 + 0.024 * t
        z_hi = 1.632 + 0.006 * t - 0.008 * (1.0 - t)
        z = z_lo + (z_hi - z_lo) * v
        r = 0.118
        return Vector((math.sin(ang) * r, -math.cos(ang) * r, z))

    ctx.build_shell_plate("head", "visor_gasket", head_hi, (-1.05, 1.05), (-0.07, 1.07), visor_pos,
                          color_key="ink", bone="Head", nu=8, nv=2,
                          offset=0.0007, thick=0.0024, subsurf_hi=2, subsurf_game=0, hi_bevel=0.0006)
    ctx.build_shell_plate("head", "visor_glass", head_hi, (-0.98, 0.98), (0.0, 1.0), visor_pos,
                          color_key="_VISOR_", bone="Head", mat=ctx.mat_visor, nu=8, nv=3,
                          offset=0.0022, thick=0.0026, subsurf_hi=2, subsurf_game=0, hi_bevel=0.0005)
    ctx.build_shell_plate("head", "brow_pip", head_hi, (-0.12, 0.12), (0.0, 1.0),
                          lambda u, v: Vector((u * 0.08, -0.12, 1.640 + v * 0.009)),
                          color_key="still", bone="Head", nu=2, nv=2,
                          offset=0.0010, thick=0.0018, subsurf_hi=1, subsurf_game=0, hi_bevel=0.0004)

    # STILT-STYLE BOLTED ROTARY TEMPLE BEZEL HUBS (Port Still / Starboard Redline!)
    for sx in (1, -1):
        ctx.build_stilt_joint_drum(
            "head", f"temple_hub_{sx}",
            center=(sx * 0.075, 0.010, 1.592),
            axis_vec=(1, 0, 0), r_drum=0.023, width=0.014,
            cap_side=sx, accent_color="still" if sx > 0 else "redline",
            n_bolts=6, bone="Head", add_clevis=False,
        )
