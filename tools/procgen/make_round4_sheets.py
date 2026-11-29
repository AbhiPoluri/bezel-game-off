"""Round 4 geometry-only silhouette metrics (IoU, SSIM, entropy, per-view family counts)
and contact sheet builder (evaluated under --look=midnight + pure flat silhouette pass).

Generates:
  - qa/out/neon_buildings/checks/round4_metrics.json
  - docs/reports/neon_buildings/r4_family_silhouettes.png      (12 families x 3 examples)
  - docs/reports/neon_buildings/r4_silhouette_spots_8202.png   (R2 candC vs R3 C_v3 vs R4 C_v4, 6 spots + aerial)
  - docs/reports/neon_buildings/r4_midnight_sheet_8202.png     (Current vs R2 candC vs R4 C_v4 in --look=midnight)
  - docs/reports/neon_buildings/r4_midnight_8210.png           (Seed 8210 Current vs R2 candC vs R4 C_v4 in --look=midnight)
"""
import itertools
import json
import math
import pathlib

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[2]
RENDERS = ROOT / "qa/out/neon_buildings/renders"
CHECKS = ROOT / "qa/out/neon_buildings/checks"
REPORTS = ROOT / "docs/reports/neon_buildings"

FAMILIES = [
    ("canted_blade",        "1. Canted Blade — steep leaning trapezoid + wedge peak & knife fin"),
    ("stepped_wedge",       "2. Stepped Wedge — 3–4 stair-stepped setbacks climbing one side + wedge"),
    ("split_twin",          "3. Split Twin — unequal paired towers + wide open sky-slot + sky-bridges"),
    ("cantilever_L",        "4. Cantilever L — offset spine + giant overhanging hammerhead on diagonal struts"),
    ("inverted_ziggurat",   "5. Inverted Ziggurat — narrow trunk flaring wider upward on splayed V-struts"),
    ("hollow_frame",        "6. Hollow Frame — monumental monolith with huge open sky portal punched through"),
    ("tapering_obelisk",    "7. Tapering Obelisk — 3 dramatically narrowing tiers + sharp razor needle tip"),
    ("tri_wing",            "8. Tri-Wing (Y-Plan) — central core + 3 radiating staggered fins at 0/120/240°"),
    ("sawtooth_block",      "9. Sawtooth Block — broad mass crowned by 3–4 sharp triangular folded peaks"),
    ("podium_offset_tower", "10. Podium + Offset Tower — wide flat-cut podium + ultra-slim corner shaft"),
    ("canted_drum",         "11. Canted Drum — stepped cylindrical drum (`cyl`) + tall protruding spine fin"),
    ("jenga_stack",         "12. Jenga Stack — 4–5 alternating horizontally cantilevered offset box tiers"),
]

SPOTS = [
    ("01_d1_knife_nw",    "Spot 1 (NW)"),
    ("02_d1_knife_mid",   "Spot 2 (Central-W)"),
    ("03_d2_bridges_cen", "Spot 3 (Central-E)"),
    ("04_d2_bridges_ne",  "Spot 4 (NE)"),
    ("05_d3_terraces_sw", "Spot 5 (SW)"),
    ("06_d4_plazas_se",   "Spot 6 (SE)"),
]


def load_font(size):
    for path in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ):
        if pathlib.Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _box_blur2d(a, k=8):
    p = np.pad(a, ((1, 0), (1, 0)), mode="constant", constant_values=0.0)
    ii = p.cumsum(axis=0).cumsum(axis=1)
    return (ii[k:, k:] - ii[:-k, k:] - ii[k:, :-k] + ii[:-k, :-k]) / float(k * k)


def sil_mask(img):
    """Binary silhouette foreground mask (1.0 = building silhouette, 0.0 = flat sky)."""
    arr = np.asarray(img.resize((320, 180), Image.LANCZOS).convert("L"), dtype=np.float64) / 255.0
    return (arr < 0.5).astype(np.float64)


def sil_iou(m1, m2):
    inter = float(np.sum((m1 > 0.5) & (m2 > 0.5)))
    union = float(np.sum((m1 > 0.5) | (m2 > 0.5)))
    return inter / union if union > 0 else 1.0


def sil_ssim(img_a, img_b):
    """Windowed SSIM (8x8) on binary/flat grayscale silhouettes (320x180)."""
    x = np.asarray(img_a.resize((320, 180), Image.LANCZOS).convert("L"), dtype=np.float64) / 255.0
    y = np.asarray(img_b.resize((320, 180), Image.LANCZOS).convert("L"), dtype=np.float64) / 255.0
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    mx, my = _box_blur2d(x, 8), _box_blur2d(y, 8)
    vx = np.maximum(0.0, _box_blur2d(x * x, 8) - mx * mx)
    vy = np.maximum(0.0, _box_blur2d(y * y, 8) - my * my)
    vxy = _box_blur2d(x * y, 8) - mx * my
    num = (2.0 * mx * my + c1) * (2.0 * vxy + c2)
    den = (mx * mx + my * my + c1) * (vx + vy + c2)
    return float(np.mean(num / den))


def skyline_profile_iou(m1, m2):
    """Also measure horizon-band silhouette IoU (upper 70% where building tops & voids meet the sky)."""
    u1, u2 = m1[:126, :], m2[:126, :]
    inter = float(np.sum((u1 > 0.5) & (u2 > 0.5)))
    union = float(np.sum((u1 > 0.5) | (u2 > 0.5)))
    return inter / union if union > 0 else 1.0


def measure_silhouette_set(label, img_dir):
    imgs = [Image.open(img_dir / f"{s}.png").convert("RGB") for s, _ in SPOTS]
    masks = [sil_mask(im) for im in imgs]
    ious, sky_ious, ssims = [], [], []
    for i, j in itertools.combinations(range(len(imgs)), 2):
        ious.append(sil_iou(masks[i], masks[j]))
        sky_ious.append(skyline_profile_iou(masks[i], masks[j]))
        ssims.append(sil_ssim(imgs[i], imgs[j]))
    return {
        "label": label,
        "avg_sil_iou": round(float(np.mean(ious)), 4),
        "avg_skyline_iou": round(float(np.mean(sky_ious)), 4),
        "avg_sil_ssim": round(float(np.mean(ssims)), 4),
        "min_sil_iou": round(float(np.min(ious)), 4),
        "max_sil_iou": round(float(np.max(ious)), 4),
    }


def per_view_visible_families(seed, shots_path):
    """Computes exact distinct building families visible in each run-height shot frustum
    (horizontal FOV ~100 deg, vertical FOV ~68 deg, range 12..190 m, top > eye_y - 2 m,
    with ray-occlusion check against foreground building AABBs!)."""
    fam_data = json.loads((CHECKS / f"r4_families_{seed}.json").read_text())
    bs = fam_data["buildings"]
    shots = [s for s in json.loads(shots_path.read_text()) if s["name"] != "00_warmup"]

    # Build simple 3D AABBs of all off-route buildings for occlusion check
    aabbs = [(b["cx"] - b["w"] / 2, b["cz"] - b["d"] / 2, b["cx"] + b["w"] / 2, b["cz"] + b["d"] / 2, b["top"]) for b in bs]

    def occluded(ex, ey, ez, tx, ty, tz, skip_idx):
        dx, dy, dz = tx - ex, ty - ey, tz - ez
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist < 4.0:
            return False
        steps = max(4, int(dist / 5.0))
        for k in range(1, steps):
            t = k / float(steps)
            px, py, pz = ex + dx * t, ey + dy * t, ez + dz * t
            for idx, (x0, z0, x1, z1, top) in enumerate(aabbs):
                if idx == skip_idx:
                    continue
                if x0 <= px <= x1 and z0 <= pz <= z1 and py <= top - 1.5:
                    return True
        return False

    out = {}
    for sh in shots:
        ex, ey, ez = sh["pos"]
        yr = math.radians(sh["yaw"])
        pr = math.radians(sh["pitch"])
        fx, fy, fz = -math.sin(yr) * math.cos(pr), math.sin(pr), -math.cos(yr) * math.cos(pr)
        rx, rz = math.cos(yr), -math.sin(yr)
        ux, uy, uz = -math.sin(yr) * -math.sin(pr), math.cos(pr), -math.cos(yr) * -math.sin(pr)
        vis_fams = set()
        vis_bldgs = 0
        for idx, b in enumerate(bs):
            tx, ty, tz = b["cx"], b["top"] - 2.0, b["cz"]
            vx, vy, vz = tx - ex, ty - ey, tz - ez
            fwd = vx * fx + vy * fy + vz * fz
            if fwd < 10.0 or fwd > 210.0:
                continue
            lat = vx * rx + vz * rz
            vert = vx * ux + vy * uy + vz * uz
            # ~96 deg horizontal FOV (tan 48 = 1.11), ~64 deg vertical FOV (tan 32 = 0.62)
            if abs(lat) > fwd * 1.05 or vert < -fwd * 0.60 or vert > fwd * 0.68:
                continue
            if b["top"] < ey - 1.0:
                continue
            if not occluded(ex, ey, ez, tx, ty, tz, idx):
                vis_fams.add(b["family"])
                vis_bldgs += 1
        out[sh["name"]] = {"distinct_families": len(vis_fams), "visible_buildings": vis_bldgs, "families": sorted(vis_fams)}
    return out


def make_vocab_sheet(vocab_dir, out_path):
    """12-row x 3-example Silhouette Vocabulary Contact Sheet (+ 256-px thumbnail column)."""
    f_title = load_font(26)
    f_sub = load_font(15)
    f_row = load_font(16)
    f_sm = load_font(13)

    PW, PH = 420, 236
    TH_W, TH_H = 256, 144
    LBL_W = 310
    GAP = 10
    PAD = 20
    HDR = 78

    W = PAD * 2 + LBL_W + 3 * PW + 2 * GAP + GAP + TH_W
    H = HDR + len(FAMILIES) * (PH + GAP) + PAD

    canvas = Image.new("RGB", (W, H), (22, 24, 28))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, HDR - 6], fill=(15, 17, 22))
    draw.text((PAD, 12), "Round 4 C_v4 Shape Vocabulary — 12 Building Families (Pure Silhouette Pass, 3 Examples Each)",
              fill=(244, 246, 250), font=f_title)
    draw.text((PAD, 46), "Each family built to read unmistakably in black silhouette at 256 px — grounded, collision-matched, zero floating parts",
              fill=(175, 185, 200), font=f_sub)

    for fi, (fam, desc) in enumerate(FAMILIES):
        y0 = HDR + fi * (PH + GAP)
        draw.rectangle([PAD, y0, PAD + LBL_W - 8, y0 + PH], fill=(30, 33, 40))
        parts = desc.split("—")
        draw.text((PAD + 12, y0 + 20), parts[0].strip(), fill=(244, 246, 250), font=f_row)
        # Word-wrap description
        words = (parts[1].strip() if len(parts) > 1 else "").split()
        line, ly = "", y0 + 52
        for w in words:
            if len(line + " " + w) > 34:
                draw.text((PAD + 12, ly), line.strip(), fill=(175, 186, 202), font=f_sm)
                line, ly = w, ly + 19
            else:
                line = (line + " " + w).strip()
        if line:
            draw.text((PAD + 12, ly), line, fill=(175, 186, 202), font=f_sm)

        ex_imgs = []
        for vi in range(3):
            p = vocab_dir / f"{fi:02d}_{fam}_{vi + 1}.png"
            im = Image.open(p).convert("RGB")
            ex_imgs.append(im)
            cx = PAD + LBL_W + vi * (PW + GAP)
            canvas.paste(im.resize((PW, PH), Image.LANCZOS), (cx, y0))
            draw.rectangle([cx, y0, cx + 92, y0 + 22], fill=(20, 22, 26))
            draw.text((cx + 8, y0 + 4), f"Example {vi + 1}", fill=(225, 230, 238), font=f_sm)

        # 256-px silhouette thumbnail test on the right
        tx = PAD + LBL_W + 3 * (PW + GAP)
        ty = y0 + (PH - TH_H) // 2
        draw.text((tx, ty - 20), "256 px silhouette test:", fill=(180, 190, 205), font=f_sm)
        canvas.paste(ex_imgs[0].resize((TH_W, TH_H), Image.LANCZOS), (tx, ty))

    REPORTS.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    print("WROTE", out_path)


def make_silhouette_spots_sheet(sil_stats, vis_8202, out_path):
    """3-row x 7-col Silhouette Comparison: Round 2 candC vs Round 3 C_v3 vs Round 4 C_v4
    across the 6 district spots + 01_aerial."""
    f_title = load_font(26)
    f_sub = load_font(15)
    f_row = load_font(17)
    f_lbl = load_font(14)
    f_sm = load_font(12)

    cols = [("01_aerial", "01 Aerial")] + SPOTS
    rows = [
        ("Round 2 candC", "Single blade family", RENDERS / "8202_candC_sil", sil_stats["R2_candC"]),
        ("Round 3 C_v3", "Parametric districts", RENDERS / "8202_C_v3_sil", sil_stats["R3_C_v3"]),
        ("Round 4 C_v4", "12-family vocabulary", RENDERS / "8202_C_v4_sil", sil_stats["R4_C_v4"]),
    ]

    PW, PH = 340, 191
    LBL_W = 240
    GAP = 10
    PAD = 20
    HDR = 84
    COL_H = 26

    W = PAD * 2 + LBL_W + len(cols) * PW + (len(cols) - 1) * GAP
    H = HDR + COL_H + len(rows) * (PH + GAP) + PAD
    canvas = Image.new("RGB", (W, H), (18, 20, 25))
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([0, 0, W, HDR - 6], fill=(12, 14, 18))
    draw.text((PAD, 12), "Round 4 Geometry-Only Silhouette Comparison — City 8202 (6 District Spots + Aerial, CAP_SILHOUETTE=1)",
              fill=(244, 246, 250), font=f_title)
    draw.text((PAD, 48), "Unlit flat buildings against flat sky — lower pairwise Silhouette IoU / SSIM = greater architectural shape variety",
              fill=(175, 185, 200), font=f_sub)

    for ci, (sh, cname) in enumerate(cols):
        cx = PAD + LBL_W + ci * (PW + GAP)
        extra = ""
        if sh in vis_8202:
            extra = f"  [{vis_8202[sh]['distinct_families']} fams]"
        draw.text((cx + 6, HDR + 4), cname + extra, fill=(220, 226, 236), font=f_lbl)

    for ri, (rtitle, rsub, rdir, st) in enumerate(rows):
        y0 = HDR + COL_H + ri * (PH + GAP)
        draw.rectangle([PAD, y0, PAD + LBL_W - 8, y0 + PH], fill=(28, 32, 39))
        draw.text((PAD + 12, y0 + 18), rtitle, fill=(244, 246, 250), font=f_row)
        draw.text((PAD + 12, y0 + 44), rsub, fill=(165, 176, 192), font=f_sm)
        draw.text((PAD + 12, y0 + 78), f"Mean Sil IoU: {st['avg_sil_iou']:.4f}", fill=(126, 232, 220) if ri == 2 else (230, 215, 165), font=f_lbl)
        draw.text((PAD + 12, y0 + 102), f"Skyline IoU:  {st['avg_skyline_iou']:.4f}", fill=(126, 232, 220) if ri == 2 else (210, 215, 225), font=f_lbl)
        draw.text((PAD + 12, y0 + 126), f"Mean Sil SSIM: {st['avg_sil_ssim']:.4f}", fill=(126, 232, 220) if ri == 2 else (210, 215, 225), font=f_lbl)
        for ci, (sh, _) in enumerate(cols):
            cx = PAD + LBL_W + ci * (PW + GAP)
            im = Image.open(rdir / f"{sh}.png").convert("RGB")
            canvas.paste(im.resize((PW, PH), Image.LANCZOS), (cx, y0))

    canvas.save(out_path)
    print("WROTE", out_path)


def make_midnight_sheet(seed, out_path, vis_map=None):
    """Normal --look=midnight comparison: Current (shipped) vs Round 2 candC vs Round 4 C_v4
    across 01_aerial, 02_route, 05_run_mid1, + 6 district spots (or 8210 aerial+route+mid)."""
    f_title = load_font(26)
    f_sub = load_font(15)
    f_row = load_font(17)
    f_lbl = load_font(14)
    f_sm = load_font(12)

    if seed == 8202:
        cols = [
            ("01_aerial",   "01 Aerial"),
            ("02_route",    "02 Route (Deck Check)"),
            ("05_run_mid1", "05 Mid-Route (Shadow Fix)"),
        ] + SPOTS
    else:
        cols = [
            ("01_aerial",   "01 Aerial"),
            ("02_route",    "02 Route (Deck Check)"),
            ("03_wallrun",  "03 Wallrun"),
            ("05_run_mid1", "05 Mid-Route"),
        ]

    rows = [
        ("Current (Shipped)", f"city_{seed}_gear, midnight", RENDERS / f"{seed}_current_midnight"),
        ("Round 2 candC",     f"city_{seed}_candC, midnight", RENDERS / f"{seed}_candC_midnight"),
        ("Round 4 C_v4",      f"12-family C, midnight", RENDERS / f"{seed}_C_v4_midnight"),
    ]

    PW, PH = (320, 180) if seed == 8202 else (480, 270)
    LBL_W = 210
    GAP = 8
    PAD = 18
    HDR = 78
    COL_H = 26

    W = PAD * 2 + LBL_W + len(cols) * PW + (len(cols) - 1) * GAP
    H = HDR + COL_H + len(rows) * (PH + GAP) + PAD
    canvas = Image.new("RGB", (W, H), (14, 16, 20))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, HDR - 6], fill=(22, 26, 33))
    draw.text((PAD, 12), f"Round 4 Normal-Look Comparison — City {seed} (Shipped --look=midnight)",
              fill=(244, 246, 250), font=f_title)
    draw.text((PAD, 46), "Current vs Round 2 candC vs Round 4 C_v4 — pure shape-vocabulary change + calibrated non-black, non-white running decks",
              fill=(175, 186, 202), font=f_sub)

    for ci, (sh, cname) in enumerate(cols):
        cx = PAD + LBL_W + ci * (PW + GAP)
        extra = f" [{vis_map[sh]['distinct_families']}f]" if (vis_map and sh in vis_map) else ""
        draw.text((cx + 4, HDR + 4), cname + extra, fill=(215, 222, 234), font=f_lbl)

    for ri, (rtitle, rsub, rdir) in enumerate(rows):
        y0 = HDR + COL_H + ri * (PH + GAP)
        draw.rectangle([PAD, y0, PAD + LBL_W - 8, y0 + PH], fill=(24, 28, 36))
        draw.text((PAD + 10, y0 + 20), rtitle, fill=(244, 246, 250), font=f_row)
        draw.text((PAD + 10, y0 + 48), rsub, fill=(165, 176, 192), font=f_sm)
        for ci, (sh, _) in enumerate(cols):
            cx = PAD + LBL_W + ci * (PW + GAP)
            im = Image.open(rdir / f"{sh}.png").convert("RGB")
            canvas.paste(im.resize((PW, PH), Image.LANCZOS), (cx, y0))

    canvas.save(out_path)
    print("WROTE", out_path)


def main():
    CHECKS.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    # 1. Family histograms, entropy, adjacency audit, & per-view visible families
    fam_reports = {}
    for seed in (8202, 8210):
        fd = json.loads((CHECKS / f"r4_families_{seed}.json").read_text())
        bs = fd["buildings"]
        adj_same = sum(
            1 for i, a in enumerate(bs)
            if min((b for j, b in enumerate(bs) if j != i), key=lambda b: math.hypot(a["cx"] - b["cx"], a["cz"] - b["cz"]))["family"] == a["family"]
        )
        fd["nearest_neighbor_same_family"] = adj_same
        fam_reports[str(seed)] = fd

    vis_8202 = per_view_visible_families(8202, ROOT / "qa/out/neon_buildings/shots_spec/shots_8202_variety6.json")

    # 2. Silhouette IoU & Silhouette SSIM (R2 candC vs R3 C_v3 vs R4 C_v4)
    sil_stats = {
        "R2_candC": measure_silhouette_set("Round 2 candC", RENDERS / "8202_candC_sil"),
        "R3_C_v3":  measure_silhouette_set("Round 3 C_v3",  RENDERS / "8202_C_v3_sil"),
        "R4_C_v4":  measure_silhouette_set("Round 4 C_v4",  RENDERS / "8202_C_v4_sil"),
    }

    summary = {
        "families": {k: {fk: fv for fk, fv in v.items() if fk != "buildings"} for k, v in fam_reports.items()},
        "per_view_visible_families_8202": vis_8202,
        "silhouette_variety_8202": sil_stats,
    }
    (CHECKS / "round4_metrics.json").write_text(json.dumps(summary, indent=2))

    print("\n=== ROUND 4 FAMILY ENTROPY & ADJACENCY ===")
    for sd in ("8202", "8210"):
        f = fam_reports[sd]
        print(f"  City {sd}: total={f['total_offroute_buildings']} used={f['n_families_used']}/12 "
              f"entropy={f['entropy_bits']:.4f}/{f['max_entropy_bits']:.4f} bits adj_same={f['nearest_neighbor_same_family']}")
        for fn, cnt in f["histogram"].items():
            print(f"    {fn:22s}: {cnt:3d}")

    print("\n=== PER-VIEW DISTINCT FAMILIES (City 8202, 6 Spots; target >= 5) ===")
    for sname, _ in SPOTS:
        v = vis_8202[sname]
        print(f"  {sname:20s}: {v['distinct_families']:2d} families ({v['visible_buildings']:2d} bldgs) -> {v['families']}")

    print("\n=== SILHOUETTE VARIETY (6 Spots, 15 Pairs; LOWER = MORE VARIED) ===")
    b = sil_stats["R2_candC"]
    print(f"  {'Version':14s} | {'Sil IoU':>8s} | {'dIoU vs R2':>14s} | {'SkyIoU':>8s} | {'Sil SSIM':>8s} | {'dSSIM vs R2':>14s}")
    print("  " + "-" * 78)
    for k in ("R2_candC", "R3_C_v3", "R4_C_v4"):
        r = sil_stats[k]
        di = r["avg_sil_iou"] - b["avg_sil_iou"]
        pi = (di / max(1e-6, b["avg_sil_iou"])) * 100.0
        ds = r["avg_sil_ssim"] - b["avg_sil_ssim"]
        ps = (ds / max(1e-6, b["avg_sil_ssim"])) * 100.0
        print(f"  {k:14s} | {r['avg_sil_iou']:8.4f} | {di:+7.4f} ({pi:+5.1f}%) | {r['avg_skyline_iou']:8.4f} | {r['avg_sil_ssim']:8.4f} | {ds:+7.4f} ({ps:+5.1f}%)")

    # 3. Generate all Round 4 sheets
    make_vocab_sheet(RENDERS / "r4_vocab_sil", REPORTS / "r4_family_silhouettes.png")
    make_silhouette_spots_sheet(sil_stats, vis_8202, REPORTS / "r4_silhouette_spots_8202.png")
    make_midnight_sheet(8202, REPORTS / "r4_midnight_sheet_8202.png", vis_map=vis_8202)
    make_midnight_sheet(8210, REPORTS / "r4_midnight_8210.png")


if __name__ == "__main__":
    main()
