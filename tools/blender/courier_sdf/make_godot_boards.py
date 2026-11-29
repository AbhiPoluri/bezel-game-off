"""Stitch Godot pose & first-person captures into labeled JPEG sheets and sync to /tmp/claude-501/courier_sdf/.

Usage:
  python3 -I tools/blender/courier_sdf/make_godot_boards.py
"""
import os
import shutil
import sys

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)
from make_boards import make_grid, QA_DIR, TMP_DIR


def main():
    gd_sdf = os.path.join(QA_DIR, "_gd_sdf")
    gd_v1 = os.path.join(QA_DIR, "_gd_v1")
    gd_v2 = os.path.join(QA_DIR, "_gd_v2")

    if os.path.isdir(gd_sdf):
        make_grid(
            [
                [
                    (os.path.join(gd_sdf, "pose_run.jpg"), "Run (Godot BodyRig)"),
                    (os.path.join(gd_sdf, "pose_slide.jpg"), "Slide (Godot BodyRig)"),
                ],
                [
                    (os.path.join(gd_sdf, "pose_wallrun.jpg"), "Wall-Run (Godot BodyRig)"),
                    (os.path.join(gd_sdf, "pose_mantle.jpg"), "Mantle (Godot BodyRig)"),
                ],
            ],
            "Courier SDF (BEZEL_COURIER=3) — Godot Gameplay Poses (Dark Concrete Arena)",
            os.path.join(QA_DIR, "godot_poses_sdf.jpg"),
        )
        if os.path.isdir(gd_v1):
            make_grid(
                [
                    [
                        (os.path.join(gd_v1, "fp_lookdown.jpg"), "Default courier.glb — FP Look-Down"),
                        (os.path.join(gd_sdf, "fp_lookdown.jpg"), "Courier SDF — FP Look-Down"),
                    ],
                    [
                        (os.path.join(gd_v1, "fp_watch_twist.jpg"), "Default courier.glb — FP Watch Twist"),
                        (os.path.join(gd_sdf, "fp_watch_twist.jpg"), "Courier SDF — FP Watch Twist"),
                    ],
                ],
                "First-Person Comparison: Default courier.glb vs Courier SDF (BEZEL_COURIER=3)",
                os.path.join(QA_DIR, "godot_fp_sdf.jpg"),
            )
        else:
            make_grid(
                [[
                    (os.path.join(gd_sdf, "fp_lookdown.jpg"), "First-Person Look-Down (Legs & Shoes)"),
                    (os.path.join(gd_sdf, "fp_watch_twist.jpg"), "First-Person Watch Twist (Finger Curl & 27mm Watch Dock)"),
                ]],
                "Courier SDF (BEZEL_COURIER=3) — First-Person Look-Down & Hands",
                os.path.join(QA_DIR, "godot_fp_sdf.jpg"),
            )

    if os.path.isdir(gd_sdf) and os.path.isdir(gd_v1):
        rows = [
            [
                (os.path.join(gd_v1, "pose_run.jpg"), "Default courier.glb — Run"),
                (os.path.join(gd_sdf, "pose_run.jpg"), "Courier SDF — Run"),
            ],
            [
                (os.path.join(gd_v1, "pose_slide.jpg"), "Default courier.glb — Slide"),
                (os.path.join(gd_sdf, "pose_slide.jpg"), "Courier SDF — Slide"),
            ],
            [
                (os.path.join(gd_v1, "fp_lookdown.jpg"), "Default courier.glb — FP Look-Down"),
                (os.path.join(gd_sdf, "fp_lookdown.jpg"), "Courier SDF — FP Look-Down"),
            ],
        ]
        if os.path.isdir(gd_v2):
            rows = [
                [
                    (os.path.join(gd_v1, "pose_run.jpg"), "Default — Run"),
                    (os.path.join(gd_v2, "pose_run.jpg"), "V2 — Run"),
                    (os.path.join(gd_sdf, "pose_run.jpg"), "SDF Dummy — Run"),
                ],
                [
                    (os.path.join(gd_v1, "fp_lookdown.jpg"), "Default — FP Look-Down"),
                    (os.path.join(gd_v2, "fp_lookdown.jpg"), "V2 — FP Look-Down"),
                    (os.path.join(gd_sdf, "fp_lookdown.jpg"), "SDF Dummy — FP Look-Down"),
                ],
                [
                    (os.path.join(gd_v1, "fp_watch_twist.jpg"), "Default — FP Watch Twist"),
                    (os.path.join(gd_v2, "fp_watch_twist.jpg"), "V2 — FP Watch Twist"),
                    (os.path.join(gd_sdf, "fp_watch_twist.jpg"), "SDF Dummy — FP Watch Twist"),
                ],
            ]
        make_grid(
            rows,
            "Godot Side-by-Side: Default vs V2 vs SDF Dummy (Run, Look-Down, Watch Twist)",
            os.path.join(QA_DIR, "godot_compare_all.jpg"),
        )

    os.makedirs(TMP_DIR, exist_ok=True)
    for fn in os.listdir(QA_DIR):
        if fn.endswith(".jpg"):
            shutil.copy2(os.path.join(QA_DIR, fn), os.path.join(TMP_DIR, fn))
            print("COPIED TO TMP:", os.path.join(TMP_DIR, fn))


if __name__ == "__main__":
    main()
