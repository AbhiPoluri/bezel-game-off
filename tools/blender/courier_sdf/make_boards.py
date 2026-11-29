"""Verify courier_sdf.glb rig contract + stitch labeled JPEG turnaround & side-by-side boards.

Usage:
  python3 -I tools/blender/courier_sdf/make_boards.py
"""
import json
import os
import shutil
import struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = "."
QA_DIR = os.path.join(REPO, "qa/out/courier_sdf")
TMP_DIR = "/tmp/claude-501/courier_sdf"


def inspect_glb(path):
    with open(path, "rb") as f:
        f.read(12)
        clen, _ = struct.unpack("<I4s", f.read(8))
        gltf = json.loads(f.read(clen))
        blen, _ = struct.unpack("<I4s", f.read(8))
        blob = f.read(blen)
    accs = gltf["accessors"]
    bvs = gltf["bufferViews"]
    skin = gltf["skins"][0]
    jnames = [gltf["nodes"][j]["name"] for j in skin["joints"]]
    total_tris = 0
    total_verts = 0
    groups = {}
    for m in gltf["meshes"]:
        mt, mv = 0, 0
        used_bones = set()
        for prim in m["primitives"]:
            if "indices" in prim:
                mt += accs[prim["indices"]]["count"] // 3
            mv += accs[prim["attributes"]["POSITION"]]["count"]
            ja = accs[prim["attributes"]["JOINTS_0"]]
            wa = accs[prim["attributes"]["WEIGHTS_0"]]
            jbv, wbv = bvs[ja["bufferView"]], bvs[wa["bufferView"]]
            jtype = np.uint8 if ja["componentType"] == 5121 else np.uint16
            js = np.frombuffer(blob, dtype=jtype, count=ja["count"] * 4,
                               offset=jbv.get("byteOffset", 0) + ja.get("byteOffset", 0)).reshape(-1, 4)
            ws = np.frombuffer(blob, dtype=np.float32, count=wa["count"] * 4,
                               offset=wbv.get("byteOffset", 0) + wa.get("byteOffset", 0)).reshape(-1, 4)
            for ji in np.unique(js[ws > 1e-4]):
                used_bones.add(jnames[ji])
        total_tris += mt
        total_verts += mv
        groups[m["name"]] = {"verts": mv, "tris": mt, "bones": sorted(used_bones)}
    return {
        "file_kb": round(os.path.getsize(path) / 1024.0, 1),
        "skins": len(gltf.get("skins", [])),
        "joints": len(skin["joints"]),
        "joint_names": jnames,
        "nodes": len(gltf.get("nodes", [])),
        "materials": [m.get("name") for m in gltf.get("materials", [])],
        "total_verts": total_verts,
        "total_tris": total_tris,
        "groups": groups,
    }


def verify_skeleton(sdf_glb):
    skel_ref = json.load(open(os.path.join(REPO, "tools/mb_bake/mannequin_skel.json")))
    ref_names = {b["name"] for b in skel_ref}
    info = inspect_glb(sdf_glb)
    assert info["skins"] == 1, f"Expected 1 shared skin, got {info['skins']}"
    assert info["joints"] == 48, f"Expected 48 joints, got {info['joints']}"
    assert set(info["joint_names"]) == ref_names, f"Bone mismatch: {set(info['joint_names']) ^ ref_names}"
    assert set(info["groups"].keys()) == {"head", "body", "arm_l", "arm_r", "leg_l", "leg_r"}
    return info


def _font(size=18):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNSMono.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def make_grid(rows, title, out_path, bg=(22, 25, 31)):
    """rows: list of list of (img_path, label)."""
    pad = 12
    hdr = 38
    cap = 26
    loaded = []
    for r in rows:
        lr = []
        for path, label in r:
            im = Image.open(path).convert("RGB")
            lr.append((im, label))
        loaded.append(lr)

    # Normalize each row to consistent cell height
    row_w = []
    row_h = []
    for lr in loaded:
        h = max(im.height for im, _ in lr)
        w = sum(im.width for im, _ in lr) + pad * (len(lr) + 1)
        row_w.append(w)
        row_h.append(h + cap)
    W = max(row_w)
    H = hdr + sum(row_h) + pad * (len(loaded) + 1)

    canvas = Image.new("RGB", (W, H), bg)
    draw = ImageDraw.Draw(canvas)
    f_title = _font(20)
    f_cap = _font(15)
    draw.text((pad, 9), title, fill=(236, 234, 228), font=f_title)

    y = hdr + pad
    for lr, rh in zip(loaded, row_h):
        x = pad
        for im, label in lr:
            canvas.paste(im, (x, y))
            draw.text((x + 4, y + im.height + 5), label, fill=(210, 214, 222), font=f_cap)
            x += im.width + pad
        y += rh + pad

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    canvas.save(out_path, "JPEG", quality=88)
    print("WROTE BOARD:", out_path, f"({os.path.getsize(out_path) / 1024:.1f} KB)")


def main():
    v1 = inspect_glb(os.path.join(REPO, "assets/characters/courier.glb"))
    v2 = inspect_glb(os.path.join(REPO, "assets/characters/courier_v2.glb"))
    sdf = verify_skeleton(os.path.join(REPO, "assets/characters/courier_sdf.glb"))

    print("=== GLB COMPARISON ===")
    for tag, d in (("default courier.glb", v1), ("courier_v2.glb", v2), ("courier_sdf.glb", sdf)):
        print(f"  {tag:20s}: tris={d['total_tris']:6,d} verts={d['total_verts']:6,d} "
              f"skins={d['skins']} bones={d['joints']} size={d['file_kb']:6.1f} KB")
    assert sdf["total_tris"] <= v1["total_tris"], f"SDF tris ({sdf['total_tris']}) > default ({v1['total_tris']})"

    # Save comparison metrics JSON
    with open(os.path.join(QA_DIR, "glb_metrics.json"), "w") as f:
        json.dump({"default": v1, "v2": v2, "sdf": sdf}, f, indent=2)

    d_v1 = os.path.join(QA_DIR, "_cmp_v1")
    d_v2 = os.path.join(QA_DIR, "_cmp_v2")
    d_sdf = os.path.join(QA_DIR, "_cmp_sdf")

    if all(os.path.isdir(d) for d in (d_v1, d_v2, d_sdf)):
        make_grid(
            [[
                (os.path.join(d_sdf, "front.jpg"), "Front"),
                (os.path.join(d_sdf, "side.jpg"), "Side"),
                (os.path.join(d_sdf, "back.jpg"), "Back"),
                (os.path.join(d_sdf, "3q.jpg"), "Three-Quarter"),
            ]],
            f"Courier SDF (BEZEL_COURIER=3) — Turnaround ({sdf['total_tris']:,} tris, 48 bones)",
            os.path.join(QA_DIR, "turnaround_sdf.jpg"),
        )
        make_grid(
            [[
                (os.path.join(d_sdf, "head_chest.jpg"), "Head & Chest Targets"),
                (os.path.join(d_sdf, "hand_watch.jpg"), "Slim Fingered Hand & 27mm Watch Dock"),
                (os.path.join(d_sdf, "shoes.jpg"), "Ankle Seam & Plain Shoes"),
            ]],
            "Courier SDF (BEZEL_COURIER=3) — Detail Close-Ups",
            os.path.join(QA_DIR, "closeups_sdf.jpg"),
        )
        make_grid(
            [
                [
                    (os.path.join(d_v1, "front.jpg"), f"Default courier.glb ({v1['total_tris']:,} tris)"),
                    (os.path.join(d_v2, "front.jpg"), f"courier_v2.glb ({v2['total_tris']:,} tris)"),
                    (os.path.join(d_sdf, "front.jpg"), f"courier_sdf.glb ({sdf['total_tris']:,} tris)"),
                ],
                [
                    (os.path.join(d_v1, "3q.jpg"), "Default — 3/4"),
                    (os.path.join(d_v2, "3q.jpg"), "V2 — 3/4"),
                    (os.path.join(d_sdf, "3q.jpg"), "SDF Dummy — 3/4"),
                ],
            ],
            "Side-by-Side Comparison: Default vs V2 vs SDF Dummy (Front & 3/4)",
            os.path.join(QA_DIR, "compare_front_3q.jpg"),
        )
        make_grid(
            [
                [
                    (os.path.join(d_v1, "side.jpg"), "Default — Side"),
                    (os.path.join(d_v2, "side.jpg"), "V2 — Side"),
                    (os.path.join(d_sdf, "side.jpg"), "SDF Dummy — Side"),
                ],
                [
                    (os.path.join(d_v1, "back.jpg"), "Default — Back"),
                    (os.path.join(d_v2, "back.jpg"), "V2 — Back"),
                    (os.path.join(d_sdf, "back.jpg"), "SDF Dummy — Back"),
                ],
            ],
            "Side-by-Side Comparison: Default vs V2 vs SDF Dummy (Side & Back)",
            os.path.join(QA_DIR, "compare_side_back.jpg"),
        )

    # Copy all final JPEGs to /tmp/claude-501/courier_sdf/
    os.makedirs(TMP_DIR, exist_ok=True)
    for fn in os.listdir(QA_DIR):
        if fn.endswith(".jpg"):
            shutil.copy2(os.path.join(QA_DIR, fn), os.path.join(TMP_DIR, fn))


if __name__ == "__main__":
    main()
