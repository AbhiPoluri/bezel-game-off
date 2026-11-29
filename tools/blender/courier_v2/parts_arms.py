"""Courier V2 ("Calibre-X") — Assembly 1: Exposed-Chassis Arms, Forearms & Articulated Mechanical Hands.

Built completely from scratch with ZERO solid mannequin tubes:
  - Open twin-rail anodized dark structural humerus & radius/ulna trusses (visible negative space!)
  - Hero Stilt-style coaxial rotary elbow & shoulder hinge drums with stacked dark discs, real
    visible hex-bolt circles, contrasting Bone bolted outer caps, and clevis fork yokes.
  - Real 2-stage hydraulic actuators (matte black barrels + gleaming CHROME piston rods on pivoted pins).
  - Routed parallel dark flexible hydraulic hoses with steel clamp brackets.
  - Segmented, gapped, corner-bolted curved Bone aerodynamic half-shell fairings with vent louvers.
  - Exact cylindrical watch dock (Z=0.862..0.903 m, r=27.0 mm, 100% LeftLowerArm).
  - Exposed-mechanics precision hand: open metacarpal frame, bolted dorsal bridge, 4 gleaming chrome
    extensor tendons, real rotary MCP/PIP/DIP knuckle hinge barrels, sculpted Bone phalanx shells,
    dark tactile palmar grip pads, dorsal fingertip slits & Still+Drift / Redline+Rush thumbtip badge.
"""
import math
import bmesh
from mathutils import Vector

from kit import (
    ARM_X, SH_Z, ELBOW_Z, WRIST_Z, KNUCKLE_Z, SEG,
    finger_segments, thumb_segments, smoothstep, ortho_basis,
)


def _build_mechanical_hand(ctx, grp, side, sx):
    """From-scratch exposed-mechanics athletic hand on exact 16 hand/digit bones."""
    hb = side + "Hand"
    ax = sx * ARM_X
    accent_a = "still" if sx > 0 else "redline"
    accent_b = "drift" if sx > 0 else "rush"
    out_x = Vector((sx, 0.0, 0.0))

    f_names = ("Index", "Middle", "Ring", "Little")
    f_segs = {f: finger_segments(f, sx) for f in f_names}
    t_segs = thumb_segments(sx)

    # 1. Miniature Rotary Wrist Gimbal Drum (Z = 0.850 m, bridges watch dock into hand frame!)
    wrist_w = lambda co: {side + "LowerArm": smoothstep(0.844, 0.856, co.z),
                          hb: 1.0 - smoothstep(0.844, 0.856, co.z)}
    ctx.build_cyl(grp, f"wrist_gimbal_barrel_{side}",
                  (ax, -0.025, WRIST_Z), (ax, 0.025, WRIST_Z),
                  0.0115, 0.0115, color="ink", weight_fn=wrist_w, segs=12, bevel=0.0010)
    ctx.build_cyl(grp, f"wrist_gimbal_axle_{side}",
                  (ax, -0.030, WRIST_Z), (ax, 0.030, WRIST_Z),
                  0.0055, 0.0055, color="chrome", weight_fn=wrist_w, segs=10, bevel=0.0006)
    for sy_w in (-1, 1):
        ctx.build_hex_bolt(grp, f"wrist_gimbal_bolt_{side}_{sy_w}",
                           (ax, sy_w * 0.028, WRIST_Z), (0, sy_w, 0),
                           radius=0.0038, height=0.0022, color="gunmetal", weight_fn=wrist_w)

    # 2. Open-Frame Dark Machined Metacarpal Chassis (structural twin palm rails + cross bridge!)
    # Slimmed anatomical palm core leaving side cutouts & sculpted dorsal/palmar structure
    ctx.build_box(grp, f"palm_core_frame_{side}", (0.017, 0.056, 0.068),
                  (ax, 0.000, WRIST_Z - 0.044), (0, 0, 0), color="ink", bone=hb,
                  bevel=0.0028, taper_z=(1.04, 0.78))
    # Side structural clevis rails along Index (-Y) and Pinky (+Y) edges of palm
    for sy_p, y_off in (("idx", -0.029), ("pnk", 0.027)):
        ctx.build_strut(grp, f"palm_rail_{side}_{sy_p}",
                        (ax, y_off * 0.82, WRIST_Z - 0.006),
                        (ax, y_off, KNUCKLE_Z + 0.008),
                        0.010, 0.007, color="graphite", bone=hb, bevel=0.0012)

    # 3. Sculpted Corner-Bolted Bone/Graphite Dorsal Metacarpal Carapace Plate (+X face!)
    # Spans cleanly across ALL 4 metacarpals from Index rail (-Y) to Pinky rail (+Y)!
    dors_a0, dors_a1 = (-56, 48) if sx > 0 else (132, 236)
    ctx.build_curved_fairing(
        grp, f"hand_dorsal_carapace_{side}", [
            {"c": (ax + sx * 0.002, -0.002, KNUCKLE_Z + 0.014), "rx": 0.0145, "ry": 0.036},
            {"c": (ax + sx * 0.003, -0.002, WRIST_Z - 0.046),   "rx": 0.0165, "ry": 0.037},
            {"c": (ax + sx * 0.002, -0.002, WRIST_Z - 0.024),   "rx": 0.0148, "ry": 0.031},
        ], dors_a0, dors_a1, thick=0.0024, color="graphite", inner_color="ink_deep",
        bone=hb, nu=5, add_bolts=True, bolt_r=0.0016, subsurf_hi=2, subsurf_game=0,
    )
    # Crisp contrasting Bone dorsal metacarpal bridge accent plate bolted across upper knuckles!
    ctx.build_curved_fairing(
        grp, f"hand_knuckle_bridge_{side}", [
            {"c": (ax + sx * 0.003, -0.002, KNUCKLE_Z + 0.009), "rx": 0.0162, "ry": 0.037},
            {"c": (ax + sx * 0.003, -0.002, KNUCKLE_Z + 0.024), "rx": 0.0172, "ry": 0.038},
        ], dors_a0, dors_a1, thick=0.0022, color="bone", inner_color="ink",
        bone=hb, nu=5, add_bolts=True, bolt_r=0.0014, subsurf_hi=2, subsurf_game=0,
    )

    # 4. Four Gleaming CHROME Extensor Tendon Rods running from Wrist Gimbal -> MCP Knuckles!
    for fi, fname in enumerate(f_names):
        p0_f = f_segs[fname][0][0]
        fy = p0_f.y
        ctx.build_cyl(grp, f"hand_chrome_tendon_{side}_{fname}",
                      (ax + sx * 0.0125, fy * 0.65, WRIST_Z - 0.005),
                      (ax + sx * 0.0120, fy, p0_f.z + 0.008),
                      0.0014, 0.0014, color="chrome", bone=hb, segs=6, bevel=0.0002, subsurf_hi=0)

    # 5. Sculpted Palmar Knurled Rubber Grip Pad Cushions (-X palm face!)
    ctx.build_box(grp, f"palm_grip_bar_{side}", (0.005, 0.052, 0.020),
                  (ax - sx * 0.010, 0.000, KNUCKLE_Z + 0.020), (0, 0, 0),
                  color="ink_deep", bone=hb, bevel=0.0018, subsurf_hi=1)
    ctx.build_box(grp, f"palm_thenar_pad_{side}", (0.007, 0.022, 0.030),
                  (ax - sx * 0.011, -0.015, WRIST_Z - 0.034), (0.18, 0, 0),
                  color="ink_deep", bone=hb, bevel=0.0025, subsurf_hi=1)
    ctx.build_box(grp, f"palm_hypothenar_pad_{side}", (0.006, 0.018, 0.028),
                  (ax - sx * 0.010, 0.016, WRIST_Z - 0.036), (-0.10, 0, 0),
                  color="ink_deep", bone=hb, bevel=0.0022, subsurf_hi=1)

    # 6. FOUR ARTICULATED MECHANICAL FINGERS (Real Rotary Knuckle Drums + Bolted Bone Phalanx Shells!)
    for fname in f_names:
        segs = f_segs[fname]
        for s_idx, (p, q, d, w) in enumerate(segs):
            bname = side + fname + SEG[s_idx]
            parent_b = hb if s_idx == 0 else (side + fname + SEG[s_idx - 1])
            L = (q - p).length
            ov = (out_x - d * out_x.dot(d)).normalized()
            sv = d.cross(ov).normalized()
            if sv.y < 0:
                sv = -sv

            # A. REAL MINIATURE ROTARY KNUCKLE HINGE BARREL AT JOINT p (MCP / PIP / DIP!)
            j_w = lambda co, b1=parent_b, b2=bname: {b1: 0.5, b2: 0.5}
            r_kn = w * (0.74 if s_idx == 0 else 0.68)
            hw_kn = w * 0.86
            ctx.build_cyl(grp, f"knuckle_drum_{side}_{fname}_{s_idx}",
                          p - sv * hw_kn, p + sv * hw_kn,
                          r_kn, r_kn, color="graphite", weight_fn=j_w,
                          segs=10, bevel=0.0006, subsurf_hi=1)
            # Gleaming miniature chrome hinge axle pin peeking through sides of knuckle drum!
            ctx.build_cyl(grp, f"knuckle_pin_{side}_{fname}_{s_idx}",
                          p - sv * (hw_kn * 1.14), p + sv * (hw_kn * 1.14),
                          r_kn * 0.42, r_kn * 0.42, color="chrome", weight_fn=j_w,
                          segs=8, bevel=0.0003, subsurf_hi=0)

            # B. Slender dark structural phalanx inner spar (visible around the knuckle barrels!)
            p_s0 = p + d * (L * 0.14)
            p_s1 = q - d * (L * (0.04 if s_idx == 2 else 0.14))
            ctx.build_cyl(grp, f"phal_core_{side}_{fname}_{s_idx}",
                          p_s0, p_s1, w * 0.56, w * (0.42 if s_idx == 2 else 0.52),
                          color="ink", bone=bname, segs=8, bevel=0.0006, subsurf_hi=1)

            # C. Sculpted Curved Satin BONE Dorsal Phalanx Armor Shell (floating cleanly on dorsum!)
            mid_c = p + d * (L * 0.52)
            shell_len = L * (0.86 if s_idx == 2 else 0.72)
            x_b, y_b, z_b = sv, ov, d
            bm_sh = bmesh.new()
            # Build sleek curved dorsal Bone cowl wrapping the outer 200 deg of the phalanx!
            n_u = 5
            sh_rings = []
            for iv, (t_l, rw_s, rh_s) in enumerate((
                (-0.48, 0.90, 0.84),
                ( 0.00, 0.96, 0.90),
                ( 0.48, 0.62 if s_idx == 2 else 0.88, 0.58 if s_idx == 2 else 0.82),
            )):
                cc = mid_c + z_b * (shell_len * t_l)
                ring_o, ring_i = [], []
                for iu in range(n_u + 1):
                    ang = math.radians(-100.0 + 200.0 * (iu / n_u))
                    local = x_b * (math.sin(ang) * w * rw_s) + y_b * (math.cos(ang) * w * rh_s)
                    local_in = x_b * (math.sin(ang) * w * rw_s * 0.62) + y_b * (math.cos(ang) * w * rh_s * 0.62)
                    ring_o.append(bm_sh.verts.new(cc + local))
                    ring_i.append(bm_sh.verts.new(cc + local_in))
                sh_rings.append((ring_o, ring_i))

            fc_sh = []
            for ir in range(len(sh_rings) - 1):
                Ao, Ai = sh_rings[ir]
                Bo, Bi = sh_rings[ir + 1]
                for iu in range(n_u):
                    bm_sh.faces.new((Ao[iu], Ao[iu + 1], Bo[iu + 1], Bo[iu]))
                    # Crisp dark dorsal fingertip sensor slit on distal phalanx center strip!
                    is_slit = (s_idx == 2 and ir == 1 and iu == 2)
                    fc_sh.append("ink_deep" if is_slit else "bone")
                    bm_sh.faces.new((Ai[iu + 1], Ai[iu], Bi[iu], Bi[iu + 1]))
                    fc_sh.append("graphite")
                bm_sh.faces.new((Ai[0], Ao[0], Bo[0], Bi[0])); fc_sh.append("bone")
                bm_sh.faces.new((Ao[n_u], Ai[n_u], Bi[n_u], Bo[n_u])); fc_sh.append("bone")
            for iu in range(n_u):
                bm_sh.faces.new((sh_rings[0][0][iu + 1], sh_rings[0][0][iu], sh_rings[0][1][iu], sh_rings[0][1][iu + 1]))
                fc_sh.append("bone")
                bm_sh.faces.new((sh_rings[-1][0][iu], sh_rings[-1][0][iu + 1], sh_rings[-1][1][iu + 1], sh_rings[-1][1][iu]))
                fc_sh.append("bone")
            ctx.register_part(grp, f"phal_shell_{side}_{fname}_{s_idx}", bm_sh, fc_sh,
                              bone=bname, subsurf_hi=2, subsurf_game=0, hi_bevel=0.0004, smooth=True)

            # D. Tactile dark knurled rubber palmar flexor pad on -ov (palm) face of each phalanx!
            pad_c = mid_c - ov * (w * 0.56)
            ctx.build_cyl(grp, f"phal_grip_{side}_{fname}_{s_idx}",
                          pad_c - d * (shell_len * 0.34), pad_c + d * (shell_len * 0.34),
                          w * 0.42, w * (0.32 if s_idx == 2 else 0.40),
                          color="ink_deep", bone=bname, segs=6, bevel=0.0005, subsurf_hi=1)

            # E. Flush circular PIP knuckle detail ring on Intermediate phalanx dorsum!
            if s_idx == 1:
                ctx.build_arc(grp, f"pip_ring_{side}_{fname}", w * 0.30, w * 0.44, 0.0014, 0, 360,
                              p + d * (L * 0.22) + ov * (w * 0.88), (0, math.pi / 2, 0),
                              color="graphite", bone=bname, segs_lo=6, subsurf_hi=2)

    # 7. ARTICULATED MECHANICAL THUMB (Real Saddle Gimbal + Rotary Joints + Speed-Band Thumbtip!)
    t_bnames = (side + "ThumbMetacarpal", side + "ThumbProximal", side + "ThumbDistal")
    for s_idx, (p, q, d, w) in enumerate(t_segs):
        bname = t_bnames[s_idx]
        parent_b = hb if s_idx == 0 else t_bnames[s_idx - 1]
        L = (q - p).length
        ov = (out_x - d * out_x.dot(d)).normalized()
        up_v = ov.cross(d).normalized()
        if up_v.z < 0:
            up_v = -up_v

        # Rotary knuckle drum + chrome axle pin at each thumb joint!
        j_w = lambda co, b1=parent_b, b2=bname: {b1: 0.5, b2: 0.5}
        ctx.build_cyl(grp, f"thumb_drum_{side}_{s_idx}",
                      p - up_v * (w * 0.82), p + up_v * (w * 0.82),
                      w * 0.74, w * 0.74, color="graphite", weight_fn=j_w, segs=10, bevel=0.0006)
        ctx.build_cyl(grp, f"thumb_pin_{side}_{s_idx}",
                      p - up_v * (w * 1.02), p + up_v * (w * 1.02),
                      w * 0.36, w * 0.36, color="chrome", weight_fn=j_w, segs=8, bevel=0.0003, subsurf_hi=0)

        # Thumb phalanx sculpted body
        col_t = "graphite" if s_idx == 0 else "ink"
        ctx.build_cyl(grp, f"thumb_seg_{side}_{s_idx}",
                      p + d * (L * 0.10), q - d * (L * (0.02 if s_idx == 2 else 0.10)),
                      w * 0.82, w * (0.56 if s_idx == 2 else 0.76),
                      color=col_t, bone=bname, segs=10, bevel=0.0012, subsurf_hi=2)

        # Crisp dual-band Bezel speed accent strip on thumbtip dorsum (Still+Drift / Redline+Rush!)
        if s_idx == 2:
            for ai, (t0, t1, acol) in enumerate(((0.16, 0.52, accent_a), (0.54, 0.86, accent_b))):
                pa = p + d * (L * t0) + ov * (w * 0.66)
                pb = p + d * (L * t1) + ov * (w * 0.56)
                ctx.build_strut(grp, f"thumb_accent_{side}_{ai}", pa, pb,
                                w * 0.72, 0.0028, color=acol, bone=bname, bevel=0.0005)


def build_arm(ctx, side, sx):
    grp = "arm_l" if sx > 0 else "arm_r"
    ua = side + "UpperArm"
    la = side + "LowerArm"
    ax = sx * ARM_X
    accent = "still" if sx > 0 else "redline"
    out_ax = (sx, 0, 0)

    # ==================================================================================
    # 1. SHOULDER ROTARY JOINT DRUM + OPEN UPPER-ARM HUMERUS TRUSS + CHROME PISTON!
    # ==================================================================================
    ctx.build_stilt_joint_drum(
        grp, f"sh_drum_{side}",
        center=(ax - sx * 0.012, 0.000, SH_Z),
        axis_vec=(1, 0, 0), r_drum=0.030, width=0.044,
        cap_side=sx, accent_color=accent, n_bolts=8,
        bone=ua, add_clevis=True, clevis_up_dir=(-sx, 0, 0.35), clevis_dn_dir=(0, 0, -1),
    )

    # Open Twin-Spar Dark Machined Humerus Structural Frame (NO solid arm tube!)
    for sy_s in (-1, 1):
        ctx.build_strut(grp, f"humerus_spar_{side}_{sy_s}",
                        (ax - sx * 0.004, sy_s * 0.017, SH_Z - 0.030),
                        (ax,              sy_s * 0.014, ELBOW_Z + 0.026),
                        0.013, 0.010, color="ink", bone=ua, bevel=0.0014)
    # Cross truss braces creating real mechanical depth & open negative space!
    for zb, sy_a, sy_b in ((1.30, -1, 1), (1.22, 1, -1), (1.15, -1, 1)):
        ctx.build_strut(grp, f"humerus_xbrace_{side}_{int(zb*100)}",
                        (ax, sy_a * 0.016, zb + 0.032),
                        (ax, sy_b * 0.015, zb - 0.032),
                        0.008, 0.007, color="graphite", bone=ua, bevel=0.0010)

    # REAL 2-STAGE CHROME/BLACK HYDRAULIC BICEP ACTUATOR PISTON ON CLEVIS PINS!
    elbow_w = lambda co: {ua: smoothstep(ELBOW_Z - 0.025, ELBOW_Z + 0.025, co.z),
                          la: 1.0 - smoothstep(ELBOW_Z - 0.025, ELBOW_Z + 0.025, co.z)}
    ctx.build_hydraulic_piston(
        grp, f"bicep_piston_{side}",
        p_base=(ax + sx * 0.006, -0.030, SH_Z - 0.055),
        p_tip=(ax + sx * 0.004, -0.025, ELBOW_Z + 0.028),
        r_cyl=0.0075, bone=ua, pin_axis=(1, 0, 0), cyl_frac=0.56,
    )
    # Rear triceps chrome hydraulic damper piston!
    ctx.build_hydraulic_piston(
        grp, f"tricep_piston_{side}",
        p_base=(ax - sx * 0.006, 0.030, SH_Z - 0.050),
        p_tip=(ax - sx * 0.004, 0.026, ELBOW_Z + 0.024),
        r_cyl=0.0068, bone=ua, pin_axis=(1, 0, 0), cyl_frac=0.58,
    )

    # 2 Stacked Corner-Bolted Curved Bone Outer Upper-Arm Fairing Half-Shells (outer 140 deg only!)
    a0_out, a1_out = (-72, 72) if sx > 0 else (108, 252)
    ctx.build_curved_fairing(
        grp, f"deltoid_fairing_{side}", [
            {"c": (ax,              0.0, 1.298), "rx": 0.044, "ry": 0.044, "dz_fn": lambda u: -0.014 * math.sin(u * math.pi)},
            {"c": (ax,              0.0, 1.352), "rx": 0.048, "ry": 0.048},
            {"c": (ax - sx * 0.016, 0.0, 1.396), "rx": 0.042, "ry": 0.042},
        ], a0_out, a1_out, thick=0.0038, color="bone", bone=ua, nu=7,
        add_bolts=True, bolt_r=0.0020, add_louvers=True, subsurf_hi=2, subsurf_game=0,
    )
    ctx.build_curved_fairing(
        grp, f"bicep_fairing_{side}", [
            {"c": (ax, 0.0, 1.148), "rx": 0.036, "ry": 0.038, "dz_fn": lambda u: -0.010 * math.sin(u * math.pi)},
            {"c": (ax, 0.0, 1.218), "rx": 0.041, "ry": 0.042},
            {"c": (ax, 0.0, 1.284), "rx": 0.043, "ry": 0.044},
        ], a0_out, a1_out, thick=0.0035, color="bone", bone=ua, nu=6,
        add_bolts=True, bolt_r=0.0018, subsurf_hi=2, subsurf_game=0,
    )

    # ==================================================================================
    # 2. HERO STILT COAXIAL ROTARY ELBOW DRUM (Z = 1.100 m)!
    # ==================================================================================
    ctx.build_stilt_joint_drum(
        grp, f"elbow_drum_{side}",
        center=(ax, 0.000, ELBOW_Z),
        axis_vec=(1, 0, 0), r_drum=0.024, width=0.036,
        cap_side=sx, accent_color=None, n_bolts=8,
        weight_fn=elbow_w, add_clevis=True,
        clevis_up_dir=(0, 0, 1), clevis_dn_dir=(0, 0, -1),
    )
    # Routed twin parallel flexible hydraulic cables sweeping behind the elbow with clamp brackets!
    for ci, x_off in enumerate((-0.007, 0.007)):
        ctx.build_cable(grp, f"arm_cable_{side}_{ci}", [
            (ax + x_off, 0.022, 1.280),
            (ax + x_off, 0.032, 1.150),
            (ax + x_off, 0.034, ELBOW_Z),
            (ax + x_off, 0.031, 1.045),
            (ax + x_off, 0.025, 0.935),
        ], radius=0.0020, color="ink", weight_fn=elbow_w, segs=6, add_clamps=True)

    # ==================================================================================
    # 3. PRIORITY #1: EXPOSED-CHASSIS FOREARM GAUNTLET + EXACT WATCH DOCK (Z=0.862..0.903)!
    # ==================================================================================
    # Open Twin-Rail Radius/Ulna Dark Structural Frame (NO solid forearm tube!)
    for sy_f in (-1, 1):
        ctx.build_strut(grp, f"forearm_rail_{side}_{sy_f}",
                        (ax, sy_f * 0.015, ELBOW_Z - 0.028),
                        (ax, sy_f * 0.012, 0.905),
                        0.012, 0.009, color="ink", bone=la, bevel=0.0012)
    # Central forearm truss cross-webbing
    for zb, sy_a, sy_b in ((1.03, -1, 1), (0.96, 1, -1)):
        ctx.build_strut(grp, f"forearm_xbrace_{side}_{int(zb*100)}",
                        (ax, sy_a * 0.014, zb + 0.026),
                        (ax, sy_b * 0.013, zb - 0.026),
                        0.007, 0.006, color="graphite", bone=la, bevel=0.0008)

    # TWIN GLEAMING CHROME/BLACK HYDRAULIC FLEXOR PISTONS ALONG THE EXPOSED FOREARM SIDES!
    for sy_p in (-1, 1):
        ctx.build_hydraulic_piston(
            grp, f"forearm_piston_{side}_{sy_p}",
            p_base=(ax + sx * 0.004, sy_p * 0.032, ELBOW_Z - 0.036),
            p_tip=(ax + sx * 0.002, sy_p * 0.027, 0.916),
            r_cyl=0.0056, bone=la, pin_axis=(1, 0, 0), cyl_frac=0.52,
        )

    # 2 Stacked Corner-Bolted Curved Bone Dorsal Forearm Fairing Plates (with 4mm air gap & louvers!)
    # Wraps outer dorsal 148 deg -> leaves anterior/posterior chrome pistons & dark rails WIDE OPEN!
    a0_fa, a1_fa = (-74, 74) if sx > 0 else (106, 254)
    ctx.build_curved_fairing(
        grp, f"forearm_fairing_prox_{side}", [
            {"c": (ax, 0.0, 0.996), "rx": 0.040, "ry": 0.041},
            {"c": (ax, 0.0, 1.032), "rx": 0.042, "ry": 0.043},
            {"c": (ax, 0.0, 1.064), "rx": 0.038, "ry": 0.039, "dz_fn": lambda u: 0.012 * math.sin(u * math.pi)},
        ], a0_fa, a1_fa, thick=0.0036, color="bone", bone=la, nu=7,
        add_bolts=True, bolt_r=0.0018, subsurf_hi=2, subsurf_game=0,
    )
    ctx.build_curved_fairing(
        grp, f"forearm_fairing_dist_{side}", [
            {"c": (ax, 0.0, 0.922), "rx": 0.035, "ry": 0.036},
            {"c": (ax, 0.0, 0.958), "rx": 0.038, "ry": 0.039},
            {"c": (ax, 0.0, 0.990), "rx": 0.040, "ry": 0.041},
        ], a0_fa, a1_fa, thick=0.0036, color="bone", bone=la, nu=7,
        add_bolts=True, bolt_r=0.0018, add_louvers=True, subsurf_hi=2, subsurf_game=0,
    )
    # Subtle contrasting inner-volar concrete guard rail plate (narrow 80 deg so sides stay open!)
    a0_in, a1_in = (140, 220) if sx > 0 else (-40, 40)
    ctx.build_curved_fairing(
        grp, f"forearm_volar_guard_{side}", [
            {"c": (ax, 0.0, 0.928), "rx": 0.032, "ry": 0.034},
            {"c": (ax, 0.0, 1.028), "rx": 0.035, "ry": 0.037},
        ], a0_in, a1_in, thick=0.0030, color="concrete", bone=la, nu=4,
        add_bolts=True, bolt_r=0.0016, subsurf_hi=2, subsurf_game=0,
    )
    # Glowing Bezel accent bar inlaid neatly along the anterior radial edge (clears vent louvers!)
    ctx.build_strut(grp, f"forearm_accent_{side}",
                    (ax + sx * 0.030, -0.024, 0.928),
                    (ax + sx * 0.033, -0.026, 0.976),
                    0.0026, 0.0042, color="still" if sx > 0 else "drift", bone=la, bevel=0.0005)

    # EXACT CYLINDRICAL WATCH-DOCK COLLAR (Z = 0.862..0.903 m, r = 27.0 mm, 100% LeftLowerArm!)
    # Guarantees zero clipping and zero bobble with Viewmodel's fitted watch strap (r = 29.5 mm)!
    ctx.build_cyl(grp, f"watch_dock_collar_{side}",
                  (ax, 0.0, 0.858), (ax, 0.0, 0.906),
                  0.0268, 0.0272, color="graphite", bone=la, segs=16, bevel=0.0012, subsurf_hi=1)
    # Machined Glowing Still/Redline Wrist Bezel Ring separating forearm fairing from watch dock!
    ctx.build_ring_loft(grp, f"wrist_bezel_ring_{side}", [
        {"c": (ax, 0.0, 0.904), "rx": 0.0305, "ry": 0.0315, "band": "ink_deep"},
        {"c": (ax, 0.0, 0.907), "rx": 0.0332, "ry": 0.0342, "band": accent},
        {"c": (ax, 0.0, 0.916), "rx": 0.0342, "ry": 0.0352, "band": "ink_deep"},
        {"c": (ax, 0.0, 0.919), "rx": 0.0315, "ry": 0.0325, "band": "ink_deep"},
    ], sides=14, bone=la, cap_start=False, cap_end=False, subsurf_hi=2, subsurf_game=0)

    # 4. HERO EXPOSED-MECHANICS ARTICULATED HAND!
    _build_mechanical_hand(ctx, grp, side, sx)
