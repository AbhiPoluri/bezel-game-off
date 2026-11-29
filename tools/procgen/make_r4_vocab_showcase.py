"""Generate a temporary 12-family x 3-example isolated silhouette showcase map & shot spec
for Round 4's Silhouette Vocabulary Contact Sheet (`r4_family_silhouettes.png`).

Each of the 36 buildings sits isolated on a 160 m grid so zero neighbor silhouettes overlap it,
allowing all 36 clean pure-black silhouettes to be rendered in a single CAP_SILHOUETTE=1 Godot pass.
"""
import json
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/procgen"))
import arch_c_v4 as CV4  # noqa: E402
from map_kit import Map  # noqa: E402

# 3 distinct proportion/scale/orientation recipes per family so all 3 examples read as real variety
VARIANTS = [
    # (w, d, vis_h, yaw_deg, cam_azim_deg, cam_dist)
    (16.0, 12.0, 38.0,  0.0,  16.0, 42.0),   # classic medium-tall slight 3/4 view (voids/slots clear!)
    (22.0, 13.0, 26.0,  8.0, -22.0, 40.0),   # broader/lower architectural mass
    (14.0, 12.0, 52.0, -8.0,  24.0, 50.0),   # tall slender landmark proportion
]


def main():
    m = Map("city_r4_vocab_showcase", look="city", seed=4040)
    m.data["merge_solids"] = False
    m.data["kill_y"] = -80.0
    m.data["stencils"] = False
    m.data["atmos"] = {
        "fog_floor": -100.0, "fog_floor_density": 0.0, "fog": 0.0, "ambient": 0.85,
        "moon": 0.72, "moon_dir": [-36.0, -58.0], "shadow_dist": 90.0,
    }
    m.data["concrete"] = {"panels": 1.0, "panel_size": [3.0, 4.0]}
    m.spawn((0.0, 10.0, -40.0), yaw=0.0)
    m.trigger("start", (0.0, 10.0, -40.0), (6, 4, 6), name="start")
    m.trigger("goal", (0.0, 10.0, 40.0), (6, 4, 6), name="goal")

    shots = [{"name": "00_warmup", "pos": [0.0, 20.0, -40.0], "yaw": 0.0, "pitch": 0.0, "dim": 0, "frames": 30}]

    # Spacing > camera.far (600 m) guarantees ZERO background bleed from other showcase pedestals!
    SPACING = 700.0
    for fi, fam in enumerate(CV4.FAMILIES):
        rng = random.Random(f"r4_vocab:{fam}:2026")
        for vi, (w, d, vis_h, byaw, az, dist) in enumerate(VARIANTS):
            cx = fi * SPACING
            cz = vi * SPACING
            y0 = -4.0
            lo_h = 0.0
            h = vis_h - y0
            top = CV4.build_family(fam, m, cx, cz, byaw, w, d, y0, h, 0.95, rng,
                                   [2.4, CV4.FLOOR], [0.6, 2.2], lit=0.0, lo_h=lo_h)
            # Clean thin ground plinth bar under the building so the silhouette reads grounded
            m.add("block", (cx, -5.0, cz), size=[max(w, d) * 1.45, 2.0, max(w, d) * 1.45],
                  rot=[0.0, 0.0, 0.0], band=-1, surface="concrete")

            # Frame tightly so the full silhouette height [0..top] fills ~78% of frame cleanly!
            mid_y = top * 0.48
            needed_d = max(dist, (top + 6.0) * 0.88, max(w, d) * 1.75)
            ar = math.radians(az)
            cam_x = cx + math.sin(ar) * needed_d
            cam_z = cz + math.cos(ar) * needed_d
            cam_y = mid_y * 0.56
            dx, dy, dz = cx - cam_x, mid_y - cam_y, cz - cam_z
            yaw_deg = math.degrees(math.atan2(-dx, -dz))
            pitch_deg = math.degrees(math.atan2(dy, math.hypot(dx, dz)))
            shots.append({
                "name": f"{fi:02d}_{fam}_{vi + 1}",
                "pos": [round(cam_x, 2), round(cam_y, 2), round(cam_z, 2)],
                "yaw": round(yaw_deg, 2),
                "pitch": round(pitch_deg, 2),
                "dim": 0,
                "frames": 8,
            })

    map_path = ROOT / "data/maps/city_r4_vocab_showcase.json"
    shots_path = ROOT / "qa/out/neon_buildings/shots_spec/shots_r4_vocab.json"
    shots_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(json.dumps(m.data, separators=(",", ":")))
    shots_path.write_text(json.dumps(shots, indent=2))
    print(f"WROTE {map_path} ({len(m.data['pieces'])} pieces) and {shots_path} ({len(shots)-1} family shots)")


if __name__ == "__main__":
    main()
