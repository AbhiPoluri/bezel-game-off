"""Round 3 variety measurement (average pairwise SSIM & feature cosine) and contact sheet builder.

Generates:
  - qa/out/neon_buildings/checks/round3_variety.json
  - docs/reports/neon_buildings/variety_sheet_C1.png .. variety_sheet_C4.png (+ candC_r2)
  - docs/reports/neon_buildings/direction_sheet_8202.png
  - docs/reports/neon_buildings/cross_city_8202_8210.png

Usage:
    PYTHONDONTWRITEBYTECODE=1 python3 -I tools/procgen/make_round3_sheets.py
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

SPOTS = [
    ("01_d1_knife_nw",    "Spot 1 — D1 KNIFE SPIRES (NW)"),
    ("02_d1_knife_mid",   "Spot 2 — D1 KNIFE SPIRES (Landmark)"),
    ("03_d2_bridges_cen", "Spot 3 — D2 TWIN BRIDGES (Central)"),
    ("04_d2_bridges_ne",  "Spot 4 — D2 TWIN BRIDGES (NE)"),
    ("05_d3_terraces_sw", "Spot 5 — D3 STEPPED TERRACES (SW)"),
    ("06_d4_plazas_se",   "Spot 6 — D4 MONOLITH PLAZAS (SE)"),
]

DIR_META = {
    "candC": ("Round 2 candC (Baseline C)", "Uniform canted blades & comb skyline, sodium look"),
    "C1":    ("C1 — Blue Hour", "Cold cobalt dusk sky, warm sodium windows, wet-look concrete sheen"),
    "C2":    ("C2 — Painted Brutalism", "Clean concrete + flat civic band-colour supergraphics (no text/logos)"),
    "C3":    ("C3 — Fog & Floodlight", "Dense misty low fog, silhouette slabs, upward white/sodium floodlight cones"),
    "C4":    ("C4 — Dawn Concrete", "Low warm sunrise, soft shadows, pale morning sky, bone & rust weathering"),
}

DIR_COLS = [
    ("01_aerial",   "01 Aerial (Skyline + Districts)"),
    ("02_route",    "02 Route Start (Lit Surfaces)"),
    ("03_wallrun",  "03 Wallrun Canyon"),
    ("05_run_mid1", "05 Mid-Route (Shadow Fix)"),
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
    """Fast integral-image box filter of size k x k (valid region)."""
    p = np.pad(a, ((1, 0), (1, 0)), mode="constant", constant_values=0.0)
    ii = p.cumsum(axis=0).cumsum(axis=1)
    return (ii[k:, k:] - ii[:-k, k:] - ii[k:, :-k] + ii[:-k, :-k]) / float(k * k)


def ssim_pair(img_a, img_b):
    """Returns (full_ssim, struct_ssim_arch) on 320x180 (8x8 window).
    struct_ssim_arch measures the luminance-invariant structural correlation over the lower 64%
    building/skyline band so uniform sky & crushed-black shadows don't confound geometry variety.
    """
    a = np.asarray(img_a.resize((320, 180), Image.LANCZOS), dtype=np.float64) / 255.0
    b = np.asarray(img_b.resize((320, 180), Image.LANCZOS), dtype=np.float64) / 255.0
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    full_vals, struct_vals = [], []
    for ch in range(3):
        x, y = a[:, :, ch], b[:, :, ch]
        mx, my = _box_blur2d(x, 8), _box_blur2d(y, 8)
        vx = np.maximum(0.0, _box_blur2d(x * x, 8) - mx * mx)
        vy = np.maximum(0.0, _box_blur2d(y * y, 8) - my * my)
        vxy = _box_blur2d(x * y, 8) - mx * my
        num = (2.0 * mx * my + c1) * (2.0 * vxy + c2)
        den = (mx * mx + my * my + c1) * (vx + vy + c2)
        full_vals.append(float(np.mean(num / den)))
        xa, ya = a[65:, :, ch], b[65:, :, ch]
        mxa, mya = _box_blur2d(xa, 8), _box_blur2d(ya, 8)
        vxa = np.maximum(0.0, _box_blur2d(xa * xa, 8) - mxa * mxa)
        vya = np.maximum(0.0, _box_blur2d(ya * ya, 8) - mya * mya)
        vxya = _box_blur2d(xa * ya, 8) - mxa * mya
        struct_vals.append(float(np.mean((vxya + c2 * 0.5) / (np.sqrt(vxa * vya) + c2 * 0.5))))
    return float(np.mean(full_vals)), float(np.mean(struct_vals))


def visual_feature(img):
    """Luminance-normalized architectural HOG + HSV hue visual descriptor (L2-normalized).

    Normalizing luminance per image isolates geometry, facade rhythm, window density, and color
    accent differences from lighting/shadow crush so genuinely distinct districts score lower.
    """
    arr = np.asarray(img.resize((256, 144), Image.LANCZOS), dtype=np.float64) / 255.0
    arr = arr[40:, :, :]  # architecture & skyline band (excludes blank upper sky)
    lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    lum_n = (lum - lum.mean()) / (lum.std() + 1e-6)
    gx = (
        -lum_n[:-2, :-2] + lum_n[:-2, 2:]
        - 2.0 * lum_n[1:-1, :-2] + 2.0 * lum_n[1:-1, 2:]
        - lum_n[2:, :-2] + lum_n[2:, 2:]
    )
    gy = (
        -lum_n[:-2, :-2] - 2.0 * lum_n[:-2, 1:-1] - lum_n[:-2, 2:]
        + lum_n[2:, :-2] + 2.0 * lum_n[2:, 1:-1] + lum_n[2:, 2:]
    )
    mag = np.hypot(gx, gy)
    ang = (np.arctan2(gy, gx) + math.pi) / (2.0 * math.pi)

    feats = []
    H, W = mag.shape
    gh, gw = H // 3, W // 6
    for r in range(3):
        for c in range(6):
            m_cell = mag[r * gh:(r + 1) * gh, c * gw:(c + 1) * gw]
            a_cell = ang[r * gh:(r + 1) * gh, c * gw:(c + 1) * gw]
            hist, _ = np.histogram(a_cell, bins=8, range=(0.0, 1.0), weights=m_cell)
            feats.append(hist / (np.sum(hist) + 1e-6))
    hsv = np.asarray(img.resize((128, 72), Image.LANCZOS).convert("HSV"), dtype=np.float64)[20:, :, :]
    h_hist, _ = np.histogram(hsv[:, :, 0], bins=16, range=(0, 256), weights=hsv[:, :, 1] / 255.0)
    feats.append(h_hist / (np.sum(h_hist) + 1e-6) * 1.5)
    vec = np.concatenate(feats)
    vec = vec - np.mean(vec)
    nrm = float(np.linalg.norm(vec))
    return vec / (nrm + 1e-12)


def measure_variety(label, img_dir):
    imgs = [Image.open(img_dir / f"{s}.png").convert("RGB") for s, _ in SPOTS]
    feats = [visual_feature(im) for im in imgs]
    ssims, structs, cosines = [], [], []
    pair_details = []
    for i, j in itertools.combinations(range(len(imgs)), 2):
        ss, st = ssim_pair(imgs[i], imgs[j])
        cs = float(np.dot(feats[i], feats[j]))
        ssims.append(ss)
        structs.append(st)
        cosines.append(cs)
        pair_details.append({"a": SPOTS[i][0], "b": SPOTS[j][0],
                             "ssim": round(ss, 4), "struct_ssim": round(st, 4), "cosine": round(cs, 4)})
    return {
        "label": label,
        "n_spots": len(imgs),
        "n_pairs": len(ssims),
        "avg_ssim": round(float(np.mean(ssims)), 4),
        "avg_struct_ssim": round(float(np.mean(structs)), 4),
        "avg_cosine": round(float(np.mean(cosines)), 4),
        "min_cosine": round(float(np.min(cosines)), 4),
        "max_cosine": round(float(np.max(cosines)), 4),
        "pairs": pair_details,
    }


def make_variety_sheet(key, img_dir, stats, baseline_stats, out_path):
    title, subtitle = DIR_META[key]
    f_title = load_font(26)
    f_sub = load_font(16)
    f_lbl = load_font(15)
    f_sm = load_font(13)

    PW, PH = 640, 360
    GAP = 16
    PAD = 24
    HDR = 88
    CAP = 26
    TH_W, TH_H = 256, 144

    W = PAD * 2 + PW * 3 + GAP * 2
    grid_h = (PH + CAP) * 2 + GAP
    thumb_y = HDR + grid_h + 26
    H = thumb_y + 24 + TH_H + PAD

    canvas = Image.new("RGB", (W, H), (14, 16, 20))
    draw = ImageDraw.Draw(canvas)

    # Header
    draw.rectangle([0, 0, W, HDR - 6], fill=(22, 26, 33))
    draw.text((PAD, 14), f"Bezel Round 3 Variety Sheet — {title} (City 8202, 6 District Spots, CAP_NOARMS=1)",
              fill=(242, 244, 248), font=f_title)
    draw.text((PAD, 48), subtitle, fill=(175, 186, 202), font=f_sub)

    # Metric badge top-right
    dst = stats["avg_struct_ssim"] - baseline_stats["avg_struct_ssim"]
    dc = stats["avg_cosine"] - baseline_stats["avg_cosine"]
    if key == "candC":
        badge = f"Baseline Struct-SSIM: {stats['avg_struct_ssim']:.4f} | Arch Cosine: {stats['avg_cosine']:.4f} | Raw SSIM: {stats['avg_ssim']:.4f}"
    else:
        badge = (f"Struct-SSIM: {stats['avg_struct_ssim']:.4f} ({dst:+.4f}) | "
                 f"Arch Cosine: {stats['avg_cosine']:.4f} ({dc:+.4f}) | Raw SSIM: {stats['avg_ssim']:.4f}")
    draw.text((W - PAD - 780, 50), badge, fill=(126, 232, 220) if (dst <= 0 or dc <= 0) else (255, 210, 120), font=f_sub)

    # 3x2 full-size spot grid
    imgs = []
    for idx, (sname, slabel) in enumerate(SPOTS):
        im = Image.open(img_dir / f"{sname}.png").convert("RGB")
        imgs.append((sname, slabel, im))
        r, c = divmod(idx, 3)
        x0 = PAD + c * (PW + GAP)
        y0 = HDR + r * (PH + CAP + GAP)
        draw.rectangle([x0, y0, x0 + PW, y0 + CAP], fill=(28, 32, 40))
        draw.text((x0 + 10, y0 + 5), slabel, fill=(230, 234, 240), font=f_lbl)
        canvas.paste(im.resize((PW, PH), Image.LANCZOS), (x0, y0 + CAP))

    # 256-px thumbnail strip across bottom
    draw.text((PAD, thumb_y), "256 px Thumbnails (at-a-glance district readability check):", fill=(185, 195, 210), font=f_lbl)
    th_gap = (W - PAD * 2 - TH_W * 6) // 5
    for idx, (sname, slabel, im) in enumerate(imgs):
        tx = PAD + idx * (TH_W + th_gap)
        ty = thumb_y + 24
        canvas.paste(im.resize((TH_W, TH_H), Image.LANCZOS), (tx, ty))
        short = slabel.split("—")[-1].strip()
        draw.rectangle([tx, ty + TH_H - 20, tx + TH_W, ty + TH_H], fill=(12, 14, 18))
        draw.text((tx + 6, ty + TH_H - 18), short[:34], fill=(225, 230, 238), font=f_sm)

    REPORTS.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    print("WROTE", out_path)


def make_direction_sheet(out_path):
    f_title = load_font(28)
    f_sub = load_font(16)
    f_row = load_font(18)
    f_lbl = load_font(15)
    f_sm = load_font(13)

    rows = [
        ("Current (Shipped)", "city_8202_gear, sodium", RENDERS / "current_8202"),
        ("Round 2 candC", "Uniform canted C, sodium", RENDERS / "candC_8202"),
        ("C1 — Blue Hour", "Cobalt dusk + sodium windows + wet sheen", RENDERS / "8202_C1"),
        ("C2 — Painted Brutalism", "Flat band-colour supergraphics (no text)", RENDERS / "8202_C2"),
        ("C3 — Fog & Floodlight", "Low mist + dark silhouettes + light cones", RENDERS / "8202_C3"),
        ("C4 — Dawn Concrete", "Warm low sunrise + pale sky + rust streaks", RENDERS / "8202_C4"),
    ]

    PW, PH = 520, 292
    TH_W, TH_H = 256, 144
    LBL_W = 240
    GAP = 12
    PAD = 24
    HDR = 92
    COL_H = 30

    W = PAD * 2 + LBL_W + len(DIR_COLS) * PW + (len(DIR_COLS) - 1) * GAP + GAP + TH_W
    H = HDR + COL_H + len(rows) * (PH + GAP) + PAD

    canvas = Image.new("RGB", (W, H), (14, 16, 20))
    draw = ImageDraw.Draw(canvas)

    draw.rectangle([0, 0, W, HDR - 8], fill=(22, 26, 33))
    draw.text((PAD, 14), "Bezel Round 3 Direction Sheet — City 8202 (Current vs Round 2 candC vs C1–C4)",
              fill=(242, 244, 248), font=f_title)
    draw.text((PAD, 52), "Identical solid geometry across C1–C4 (varied C districts + landmarks + clustered skyline) with fixed lit running surfaces",
              fill=(175, 186, 202), font=f_sub)

    # Column headers
    for ci, (_, cname) in enumerate(DIR_COLS):
        cx = PAD + LBL_W + ci * (PW + GAP)
        draw.text((cx + 6, HDR + 4), cname, fill=(215, 222, 234), font=f_lbl)
    tx0 = PAD + LBL_W + len(DIR_COLS) * (PW + GAP)
    draw.text((tx0 + 6, HDR + 4), "256 px Thumbnails (Aerial + Route)", fill=(215, 222, 234), font=f_lbl)

    for ri, (rtitle, rsub, rdir) in enumerate(rows):
        y0 = HDR + COL_H + ri * (PH + GAP)
        draw.rectangle([PAD, y0, PAD + LBL_W - 10, y0 + PH], fill=(22, 26, 34))
        draw.text((PAD + 12, y0 + 22), rtitle, fill=(242, 245, 250), font=f_row)
        # Wrap subtitle
        words, line, ly = rsub.split(), "", y0 + 56
        for w in words:
            if len(line + " " + w) > 26:
                draw.text((PAD + 12, ly), line.strip(), fill=(165, 176, 192), font=f_sm)
                line, ly = w, ly + 18
            else:
                line = (line + " " + w).strip()
        if line:
            draw.text((PAD + 12, ly), line, fill=(165, 176, 192), font=f_sm)

        for ci, (sh, _) in enumerate(DIR_COLS):
            cx = PAD + LBL_W + ci * (PW + GAP)
            im = Image.open(rdir / f"{sh}.png").convert("RGB")
            canvas.paste(im.resize((PW, PH), Image.LANCZOS), (cx, y0))

        # Stacked 256-px thumbnails (aerial + mid-route)
        im_a = Image.open(rdir / "01_aerial.png").convert("RGB").resize((TH_W, TH_H), Image.LANCZOS)
        im_m = Image.open(rdir / "05_run_mid1.png").convert("RGB").resize((TH_W, TH_H), Image.LANCZOS)
        canvas.paste(im_a, (tx0, y0))
        canvas.paste(im_m, (tx0, y0 + TH_H + 4))

    canvas.save(out_path)
    print("WROTE", out_path)


def make_cross_city_sheet(out_path):
    f_title = load_font(24)
    f_lbl = load_font(15)
    PW, PH = 540, 304
    GAP = 14
    PAD = 20
    HDR = 62
    cands = ["C1", "C2", "C3", "C4"]
    cols = [("8202", "01_aerial"), ("8210", "01_aerial"), ("8202", "02_route"), ("8210", "02_route")]
    W = PAD * 2 + 120 + len(cols) * PW + (len(cols) - 1) * GAP
    H = HDR + 28 + len(cands) * (PH + GAP) + PAD
    canvas = Image.new("RGB", (W, H), (14, 16, 20))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, HDR - 6], fill=(22, 26, 33))
    draw.text((PAD, 14), "Between-City Dialect Variety — Seed 8202 vs Seed 8210 (C1–C4)", fill=(242, 244, 248), font=f_title)
    for ci, (sd, sh) in enumerate(cols):
        cx = PAD + 120 + ci * (PW + GAP)
        draw.text((cx + 6, HDR + 2), f"City {sd} — {sh}", fill=(210, 218, 230), font=f_lbl)
    for ri, c in enumerate(cands):
        y0 = HDR + 28 + ri * (PH + GAP)
        draw.rectangle([PAD, y0, PAD + 110, y0 + PH], fill=(22, 26, 34))
        draw.text((PAD + 14, y0 + 24), c, fill=(240, 244, 250), font=f_title)
        for ci, (sd, sh) in enumerate(cols):
            cx = PAD + 120 + ci * (PW + GAP)
            p = RENDERS / f"{sd}_{c}" / f"{sh}.png"
            if p.exists():
                im = Image.open(p).convert("RGB").resize((PW, PH), Image.LANCZOS)
                canvas.paste(im, (cx, y0))
    canvas.save(out_path)
    print("WROTE", out_path)


def main():
    CHECKS.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    results = {}
    for key, folder in (("candC", "8202_candC_variety6"), ("C_v3_sodium", "8202_C_v3_sodium_variety6"),
                        ("C1", "8202_C1_variety6"), ("C2", "8202_C2_variety6"),
                        ("C3", "8202_C3_variety6"), ("C4", "8202_C4_variety6")):
        d = RENDERS / folder
        if d.exists():
            results[key] = measure_variety(key, d)

    base = results["candC"]
    summary = {"baseline_round2_candC": base, "directions": {}}
    print("\n=== VARIETY METRICS (6 District Spots in City 8202, 15 Pairs; LOWER = MORE VARIED) ===")
    print(f"  {'Version':13s} | {'Raw SSIM':>8s} | {'StructSSIM':>10s} | {'dStruct':>8s} | {'ArchCos':>8s} | {'dCos':>14s}")
    print("  " + "-" * 76)
    for key in [k for k in ("candC", "C_v3_sodium", "C1", "C2", "C3", "C4") if k in results]:
        r = results[key]
        dst = r["avg_struct_ssim"] - base["avg_struct_ssim"]
        dc = r["avg_cosine"] - base["avg_cosine"]
        pct_c = (dc / max(1e-6, abs(base["avg_cosine"]))) * 100.0
        print(f"  {key:13s} | {r['avg_ssim']:8.4f} | {r['avg_struct_ssim']:10.4f} | {dst:+8.4f} | {r['avg_cosine']:8.4f} | {dc:+7.4f} ({pct_c:+5.1f}%)")
        if key != "candC":
            summary["directions"][key] = dict(r, delta_struct_ssim=round(dst, 4), delta_cosine=round(dc, 4),
                                              pct_cosine=round(pct_c, 1))

    (CHECKS / "round3_variety.json").write_text(json.dumps(summary, indent=2))
    print("WROTE", CHECKS / "round3_variety.json")

    for key in ("candC", "C1", "C2", "C3", "C4"):
        suffix = "candC_r2" if key == "candC" else key
        make_variety_sheet(key, RENDERS / f"8202_{key}_variety6", results[key], base,
                           REPORTS / f"variety_sheet_{suffix}.png")

    make_direction_sheet(REPORTS / "direction_sheet_8202.png")
    make_cross_city_sheet(REPORTS / "cross_city_8202_8210.png")


if __name__ == "__main__":
    main()
