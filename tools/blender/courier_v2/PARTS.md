# Courier V2 ("Calibre-X") — From-Scratch Exposed-Chassis Parts Breakdown

Method: Reference-first, part-by-part hard-surface construction adapted from AnyMachine (`PIPELINE.md` Part 2 & `stilt/` / `hardsurface/NOTES.md`, MIT license — method only, zero AnyMachine assets vendored).

## Architectural Shift vs Courier V1 (`BEZEL_COURIER=1`)
Courier V1 built limbs and torso as closed solid mannequin tubes with vertex-coloured bands.
Courier V2 (`BEZEL_COURIER=2`) was rebuilt **from scratch** so internal mechanics are genuinely visible from every angle:
- **NO solid mannequin tubes** on arms, legs, waist, or neck — limbs are built around open twin-rail dark anodized structural trusses with diagonal cross-bracing.
- **Coaxial multi-disc rotary joint drums** at shoulders, elbows, hips, knees, ankles, and temples: stacked dark machined bearing discs, real circular hex-bolt flange rings, contrasting satin Bone bolted outer hub caps, and matte-black structural clevis fork yokes.
- **Real 2-stage hydraulic actuators** across elbows, forearms, thighs, knees, Achilles/heels, waist/spine, and neck: matte-black anodized barrels, machined end glands, gleaming chrome steel piston rods, and pivoted clevis eyes with silver pins.
- **Routed parallel hydraulic cables/hoses** held by steel clamp brackets across elbows, knees, waist, and neck.
- **Segmented, gapped, corner-bolted curved Bone aerodynamic half-shell fairings** wrapping only the front/outer silhouette arc (`140°–165°`) with real 4–5 mm air gaps, visible hex-bolts, and vent louvers so the inner chassis, chrome pistons, and drums remain clearly visible.
- **Exact 48-bone mannequin rig** (`tools/mb_bake/mannequin_skel.json`), 6 view groups (`head`, `body`, `arm_l`, `arm_r`, `leg_l`, `leg_r`), strict cross-group skin isolation, and exact watch-dock seat (`Z = 0.862..0.903 m`, `r = 27.0 mm`, 100% `LeftLowerArm`).

## Parts Summary by View Group

### `arm_l` & `arm_r` (Priority #1: First-Person Hands, Watch-Dock & Exposed Forearm Mechanics)
- **Shoulder Rotary Drum (`sh_drum`)**: multi-disc coaxial hub + 8 flange bolts + Bone bolted outer cap + Still/Redline bezel glow + clevis yokes.
- **Open Humerus Truss (`humerus_spar`, `humerus_xbrace`)**: twin dark anodized rails + diagonal X-braces + anterior/posterior 2-stage chrome hydraulic actuators (`bicep_piston`, `tricep_piston`).
- **Upper-Arm Fairings (`deltoid_fairing`, `bicep_fairing`)**: 2 stacked corner-bolted curved Bone half-shells with vent louvers.
- **Hero Rotary Elbow Drum (`elbow_drum`)**: stacked grooved discs, 8 hex bolts, contrasting Bone bolted outer cap, upper/lower clevis forks, and twin routed elbow cables (`arm_cable`).
- **Open Forearm Frame (`forearm_rail`, `forearm_xbrace`)**: twin dark radius/ulna rails + twin exposed gleaming chrome/black hydraulic flexor pistons (`forearm_piston`).
- **Forearm Fairings (`forearm_fairing_prox`, `forearm_fairing_dist`, `forearm_volar_guard`, `forearm_accent`)**: 2 stacked corner-bolted curved Bone dorsal half-shells with vent louvers + inlaid Still/Drift speed strip.
- **Watch Dock (`watch_dock_collar`, `wrist_bezel_ring`)**: cylindrical `r = 27.0 mm` dock (100% `LowerArm`) framed by glowing Still/Redline bezel collar + miniature rotary wrist gimbal (`wrist_gimbal_barrel`, `wrist_gimbal_axle`).
- **Exposed-Mechanics Hand (`palm_core_frame`, `palm_rail`, `hand_dorsal_carapace`, `hand_knuckle_bridge`, `hand_chrome_tendon`, `palm_grip_bar/thenar/hypothenar`, `knuckle_drum/pin`, `phal_core/shell/grip`, `pip_ring`, `thumb_drum/pin/seg/accent`)**: open metacarpal chassis, 4 gleaming chrome extensor tendons, real rotary MCP/PIP/DIP knuckle drums with chrome axle pins, curved Bone dorsal phalanx shells, black fingertip slits, knurled palm/finger pads, and Still+Drift / Redline+Rush thumbtip badge.

### `leg_l` & `leg_r` (Priority #2: Stilt-Tier Knee Drum, Exposed Legs & Mechanical Sneakers)
- **Hip Rotary Drum (`hip_drum`)** + **Open Femur Truss (`femur_spar`, `femur_xbrace`)** + **3 Chrome Hydraulic Thigh Pistons** (`quad_piston`, `hamstring_piston`, `thigh_lat_damper`).
- **Thigh Fairings (`thigh_fairing_top/mid/low`)**: 3 stacked corner-bolted curved Bone feminine half-shells with air gaps & vent louvers.
- **Hero Rotary Knee Drum (`knee_drum`)**: 36 mm multi-disc coaxial bearing drum, 10 hex bolts, contrasting Bone bolted outer cap with Drift/Rush glow ring, clevis forks, floating corner-bolted Bone patella cap (`knee_patella_cap`), and twin routed hydraulic knee hoses (`leg_cable`).
- **Open Tibia Truss (`tibia_spar`, `tibia_xbrace`)** + **Twin Rear Chrome Achilles Pistons (`achilles_piston`)** + **2 Stacked Shin Fairings (`shin_fairing_top/low`)** + **Ankle Bezel & Miniature Rotary Ankle Drum (`ankle_drum`)**.
- **Engineered Technical Sneaker (`shoe_upper`, `shoe_bootie`, `sole_heel_base/top/pillar`, `shoe_heel_shock`, `sole_arch/spine`, `sole_forefoot`, `tread_groove`, `shoe_cage_rib/bolt`, `shoe_heel_cage`)**: open heel suspension cavity with twin visible diagonal chrome shock pistons, lifted carbon torsion arch with ventral Still/Redline spine, bolted dual TPU midfoot ribs, external Still/Redline heel cradle, and bake-only forefoot tread grooves.

### `body` & `head` (Exposed-Spine Feminine Torso & Bolted Aero-Visored Head)
- **Exposed Articulated Spine (`spine_shaft`, `vertebra_disc`, `vertebra_fin`)**: 6 stepped vertebrae along the feminine lumbar S-curve, flanked by **6 Chrome/Black Hydraulic Waist Pistons** (front obliques, lateral obliques, dorsal paraspinals) + routed waist cables (`waist_cable`) for a genuine see-through mechanical waist.
- **Pelvis & Iliac Fairings (`pelvis_chassis`, `pelvis_axle_bar`, `iliac_hip_fairing`)**.
- **Thorax & Split Carapace (`thorax_truss_core`, `clavicle_beam`, `chest_pec_fairing`, `sternum_housing/band`, `scapula_fairing`, `dorsal_bezel_base/band/hub`)**: corner-bolted feminine Bone pectoral & scapular half-shells framing the 4-band sternum telemetry badge and the 270° bolted dorsal Bezel dial.
- **Exposed Neck & Aero-Head (`neck_spine_core`, `neck_vertebra`, `neck_piston`, `neck_cable`, `head_aero_cranium`, `head_jaw_bezel`, `visor_gasket/glass`, `brow_pip`, `temple_hub`)**: 5-vertebra cervical spine + twin chrome neck pistons + sleek Bezel feminine aero-visored head with bolted rotary temple hubs.
