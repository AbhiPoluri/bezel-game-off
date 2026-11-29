# Courier SDF (`BEZEL_COURIER=3`) — Build Notes

## Design Direction (Pass 2)
- **Concept**: White crash-test dummy runner ("my vision is like a white crash test dummy"), 100% original procedural SDF design with zero text, zero external assets, and zero emissive glow.
- **First-Person Hands (Priority #1)**: Slim athletic palm (`~58 mm` wide × `~22 mm` thick, matching default `courier.glb`'s hand scale) with 4 sculpted MCP knuckle domes, subtle inner palm hollow, defined thumb/thenar, and 5 individually meshed slim digits (`Index 6.1→4.7 mm`, `Middle 6.3→4.9 mm`, `Ring 6.0→4.6 mm`, `Little 5.3→4.1 mm`, `Thumb 7.8→5.9 mm`) with ~3.2–4.2 mm gaps and 2 crisp miniature dark joint rings (PIP/DIP) per digit so every finger reads unmistakably under Bezel's Viewmodel ink outline.
- **Crisp Geometric Seam Rings**: Zero fuzzy vertex-color seams. All white SDF shells are 100% solid matte-satin off-white plastic (`#eceae4`, roughness ~0.46); every articulation seam (neck, shoulders, elbows, wrists, waist, hips, knees, ankles, plus all 10 finger joints) is a separate, watertight, 2-plane-traced dark charcoal elastomer collar (`make_seam_ring`, `#2b303a`, roughness ~0.78) seated over a subtle concave SDF channel so edges stay razor-even all 360° around and are never smudged by QEM decimation. Shoe rubber outsoles use an exact `bmesh.ops.bisect_plane` cut at `Z = 0.022 m` for a razor-sharp horizontal outsole line.
- **Torso, Shoulders, Pelvis & Head**:
  - **Chest & Shoulders**: Sculpted athletic V-tapered crash-test-dummy ribcage with natural trapezius slope into angled shoulder sockets (`|x| = 0.147 m`) and flush circular dark shoulder rings; compact spherical ball-joint deltoid caps (`r = 42.5 mm`, zero sleeve puff).
  - **Pelvis & Hips**: Solid rounded athletic dummy pelvis block (no underwear/diaper silhouette, no boxy corners, no protruding thigh ears), crisp horizontal waist ring (`Z = 1.058 m`), and clean circular ball-joint hip rings (`Z = 0.850 m`) where the thighs emerge.
  - **Head**: Rounder, slightly squarer jaw-less dummy cranium (`1.695 m` total height) on an athletic neck column with a prominent dark articulated neck collar (`Z = 1.472 m`, `13 mm` wide).
- **Accents**: Sparse, razor-sharp quartered-circle calibration target medallions projected conformally onto `f(p) = 0` at temples (port Still `#45d8c8` / starboard Redline `#dc1b2c` + black), chest sternum (Drift `#f5c418` + black), outer hips (black + off-white), and upper back (Rush `#7b3ff2` + black). Zero text, zero glow (`detail.b == 0`).

## SDF Pipeline (`tools/blender/courier_sdf/`)
1. `sdf_core.py`: Pure-NumPy vectorized SDF primitives (`sd_sphere`, `sd_ellipsoid`, `sd_capsule`, `sd_round_cone`, `sd_round_box`, `sd_cylinder`, `sd_torus`, `sd_elliptic_torus`, `sd_plane`), smooth combinators (`smin`, `smax`, bounded `sd_groove`), pure-NumPy **Surface Nets** all-quad dual mesher with tangential Laplacian relaxation + clamped Newton projection onto `f(p) = 0`, 2-plane-traced `make_seam_ring()` generator, and surface-conformal calibration medallion generator.
2. `parts_sdf.py`: Exact 48-bone mannequin skeleton (matching `tools/mb_bake/mannequin_skel.json`), SDF definitions for all 6 view groups (`head`, `body`, `arm_l`, `arm_r`, `leg_l`, `leg_r`), strict cross-group bone isolation, and the exact cylindrical watch-dock seat (`Z = 0.862..0.903 m`, `r = 27.00 mm`, 100% `LeftLowerArm`).
3. `bake_sdf.py`: Shared UV atlas unwrap (higher texel density on `arm_l`/`arm_r` and `leg_l`/`leg_r`) + Cycles METAL selected-to-active bake from the 440,360-tri hi-res SDF sculpts onto the 19,066-tri game mesh -> `assets/characters/courier_sdf_tex/{courier_detail,courier_normal,courier_orm}.png`.
4. `build_courier_sdf.py`: Deterministic end-to-end build script (SDF meshing -> unweighted QEM Collapse decimation -> watch-dock Z-ring bisect cuts `[0.866, 0.882, 0.898]` -> Newton re-projection onto `f(p)=0` -> exact shoe outsole bisect at `Z = 0.022` -> crisp geometric seam rings + medallions -> automated contract assertions -> bake -> GLB export).

## Regeneration Command
```bash
/opt/homebrew/bin/blender -b --factory-startup -P tools/blender/courier_sdf/build_courier_sdf.py -- \
    --out assets/characters/courier_sdf.glb \
    --bake-dir assets/characters/courier_sdf_tex \
    --bake-size 1024 --bake-out-size 1024 \
    --stats qa/out/courier_sdf/stats.json
```

## Rig & Contract Verification (Pass 2)
- **Skeleton**: 48 bones, 1 shared skin (`BodyRig._merge_shadow()` merges all 6 parts into 1 shadow surface), exact bone names & rest pose parity with `tools/mb_bake/mannequin_skel.json`.
- **Height**: `1.6949 m` (within 8 mm of `1.703 m` target; BBOX `0.4601 × 0.2860 × 1.6949 m`).
- **Watch-Dock Seat (`arm_l`, `Z = 0.862..0.903 m`, `n = 158` verts)**: `r_min = 27.00 mm`, `r_med = 27.00 mm`, `r_max = 27.07 mm`, `0` non-`LeftLowerArm` vertices.
- **Zero Glow & Zero Wear**: `courier_detail.png` channels verified `R: 0..133` (subtle mottle), `G: 0..0` (zero wear), `B: 0..0` (zero glow).
- **Triangle & Size Budget**:
  - `courier.glb` (default): `19,412` tris / `16,676` verts / `1,374.1 KB`
  - `courier_v2.glb`: `33,892` tris / `32,252` verts / `1,857.1 KB`
  - `courier_sdf.glb` (Pass 2): **`19,066` tris** / `15,838` verts / **`1,308.4 KB`** (`-346` tris / `-1.8%`, `-4.8%` file size vs default)

## Godot Tests & Clean Idle Frame-Time Comparison
- **Tests (both `BEZEL_COURIER=3` and default unset pass 100%)**:
  - `tools/blender/courier_sdf/verify_rig_godot.tscn`: **15/15 PASS** (both modes; finger tip curl travel identical to default: left index `0.1154 m`, left thumb `0.0873 m`; `BodyRig._merge_shadow()` creates single-surface `shadow`; `glove_graphite` applies cleanly).
  - `tests/cosmetics_test.gd` (via `tests/test_main.tscn -- --test=cosmetics`): **18/18 PASS** (both modes).
  - `tests/ghost_test.gd` (via `tests/test_main.tscn -- --test=ghost`): **12/12 PASS** (both modes; deterministic `64.07 s` vs `64.07 s` against own ghost).
- **Clean Idle-Machine FPS Probe (`tests/fps_probe.tscn -- --map=city_24 --secs=2`, 1280×720, Compatibility renderer, 0 other `godot` processes, 3 alternating runs each `1,3,1,3,1,3`)**:
  - Default (`BEZEL_COURIER=1`) per-run means: `3.334 ms` (300.7 fps), `3.982 ms` (255.0 fps), `3.320 ms` (302.3 fps) -> **overall mean `3.545 ms` (`286.0 fps`, `rcpu 1.119 ms`), median `3.460 ms` (`288.8 fps`)**.
  - SDF (`BEZEL_COURIER=3`) per-run means: `3.384 ms` (296.8 fps), `3.192 ms` (315.4 fps), `3.236 ms` (310.0 fps) -> **overall mean `3.271 ms` (`307.4 fps`, `rcpu 1.047 ms`), median `3.350 ms` (`298.6 fps`)**.
  - Per-view means (Default vs SDF):
    - `01_spawn`: `3.43 ms` (`275,000` prims) vs `3.17 ms` (`273,576` prims, `-0.26 ms`, `-1,424` prims)
    - `02_mid_gear_row`: `3.44 ms` (`282,392` prims) vs `3.39 ms` (`280,968` prims, `-0.05 ms`, `-1,424` prims)
    - `03_mid_turn`: `3.85 ms` (`313,058` prims) vs `3.55 ms` (`311,980` prims, `-0.30 ms`, `-1,078` prims)
    - `07_overview_sw`: `3.62 ms` (`219,040` prims) vs `3.12 ms` (`216,678` prims, `-0.50 ms`, `-2,362` prims)
    - `08_overview_ne`: `3.39 ms` (`213,892` prims) vs `3.13 ms` (`211,530` prims, `-0.27 ms`, `-2,362` prims)
  - Identical draw calls (`86–100`) and object counts (`93–100`), `-1,078` to `-2,362` fewer primitives per frame, and `-0.11 ms` median / `-0.28 ms` mean faster than default on an idle machine.

## Renders (`qa/out/courier_sdf/` & `/tmp/claude-501/courier_sdf/`)
- `turnaround_sdf.jpg` (`sdf_front.jpg`, `sdf_side.jpg`, `sdf_back.jpg`, `sdf_3q.jpg`)
- `closeups_sdf.jpg` (head/chest targets, slim fingered hand & 27 mm watch dock, ankle seam & plain shoes)
- `compare_front_3q.jpg`, `compare_side_back.jpg` (studio side-by-sides vs default `courier.glb` & `courier_v2.glb`)
- `godot_poses_sdf.jpg` (run, slide, wall-run, mid-mantle in Godot)
- `godot_fp_sdf.jpg` (first-person look-down & watch-twist side-by-side: Default `courier.glb` vs `courier_sdf.glb`)
- `godot_compare_all.jpg` (Godot 3-way side-by-side: Default vs V2 vs SDF across run, look-down, watch twist)

## Remaining Rough Edges
- Because `arm_l`/`arm_r` and `body` remain strictly separated across the 6-group visibility split (so FP look-down hides only the head/torso cleanly), extreme overhead arm raises still show the rigid circular ball-joint seam rather than soft deltoid skinning across the torso.
- In `godot_poses_sdf.jpg` (Run), the dark interior crease at the sharp inner-knee/inner-thigh bend casts a heavy NPR shadow patch under direct grazing sun angles — standard for `courier.gdshader`'s steep toon ramp on high-albedo white shells.
