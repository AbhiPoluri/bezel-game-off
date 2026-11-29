"""Build labeled side-by-side contact sheets comparing Current vs Candidates A/B/C/D
across seeds 8202 and 8210:
  - Main 4-view sheets (Aerial, Route, Wall-Run Face, Rooftop) + 256-px thumbnail row
  - Mid-route run-height sheet (3 speed-height shots per seed) + 256-px thumbnail row
  - Exact |ΔL| > 20 pixel-change matrix printed and written to qa/out/neon_buildings/checks/pixel_deltas.json

    python3 -I tools/procgen/make_contact_sheet.py
"""
import json
import pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[2]
RENDERS = ROOT / "qa/out/neon_buildings/renders"
VERDICTS = ROOT / "qa/out/neon_buildings/verdicts"
CHECKS = ROOT / "qa/out/neon_buildings/checks"
OUT_DIR = ROOT / "docs/reports/neon_buildings"

COLS = [
    ("current", "CURRENT (SHIPPED)", "Flat boxes + eggcrate/slab/bastion + default backdrop"),
    ("candA", "CAND A: BRUTALIST ZIGGURATS", "Stepped ziggurats + warm ochre concrete + amber ribbons"),
    ("candB", "CAND B: EXOSKELETON FRAMES", "Dark cores + bright cages + open sky-portal backdrop"),
    ("candC", "CAND C: CANTED BRUTALISM", "Leaning blades + wedge skyline + vertical slits"),
    ("candD", "CAND D: CIVIC MEGASTRUCTURES", "Ribbed drums + flared heads + pale limestone"),
]

MAIN_SHOTS = [
    ("01_aerial", "HERO AERIAL"),
    ("02_route", "RUN-HEIGHT ROUTE"),
    ("03_wallrun", "WALL-RUN FACE"),
    ("04_rooftop", "ROOFTOP"),
]

MID_SHOTS = [
    ("05_run_mid1", "MID-ROUTE 1"),
    ("06_run_mid2", "MID-ROUTE 2"),
    ("07_run_mid3", "MID-ROUTE 3"),
]

INK = (14, 15, 17)
CARD = (24, 26, 30)
RULE = (48, 52, 58)
BONE = (230, 228, 222)
MUTED = (154, 158, 166)
AMBER = (255, 184, 103)
DRIFT = (255, 210, 31)
STILL = (126, 232, 220)


def load_font(size, bold=False):
    candidates = [
        ROOT / "assets/fonts/inter/Inter[opsz,wght].ttf",
        pathlib.Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"),
        pathlib.Path("/System/Library/Fonts/Helvetica.ttc"),
    ]
    for p in candidates:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except Exception:
                pass
    return ImageFont.load_default()


def pct_luma_diff(p_ref, p_cmp, thr=20.0):
    a = np.asarray(Image.open(p_ref).convert("RGB"), dtype=np.float32)
    b = np.asarray(Image.open(p_cmp).convert("RGB"), dtype=np.float32)
    la = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    lb = 0.2126 * b[..., 0] + 0.7152 * b[..., 1] + 0.0722 * b[..., 2]
    dl = np.abs(la - lb)
    return round(float((dl > thr).mean() * 100.0), 1), round(float(dl.mean()), 1)


def compute_all_deltas(seeds, shots):
    deltas = {}
    for seed in seeds:
        deltas[str(seed)] = {}
        for sfile, _ in shots:
            ref = RENDERS / f"current_{seed}" / f"{sfile}.png"
            if not ref.exists():
                continue
            deltas[str(seed)][sfile] = {}
            for ckey, _, _ in COLS[1:]:
                cmp_p = RENDERS / f"{ckey}_{seed}" / f"{sfile}.png"
                if cmp_p.exists():
                    pct, mean_dl = pct_luma_diff(ref, cmp_p)
                    deltas[str(seed)][sfile][ckey] = {"pct_gt20": pct, "mean_dl": mean_dl}
    return deltas


def stats_line(col_key, seeds):
    if col_key == "current":
        p8202 = json.loads((VERDICTS / "8202_candA.json").read_text())["baseline_size"]
        p8210 = json.loads((VERDICTS / "8210_candA.json").read_text())["baseline_size"]
        if len(seeds) == 1:
            s = p8202 if seeds[0] == 8202 else p8210
            return f"{s['pieces']:,} pcs | {s['bzm_kb']:.1f} KB .bzm | baseline"
        return f"12.1k / 12.9k pcs | 70.2 / 70.0 KB .bzm"
    vals = [json.loads((VERDICTS / f"{sd}_{col_key}.json").read_text()) for sd in seeds]
    if len(vals) == 1:
        v = vals[0]
        return f"{v['size']['pieces']:,} pcs ({v['delta_pieces_pct']:+.0f}%) | {v['size']['bzm_kb']:.1f} KB ({v['delta_bzm_pct']:+.0f}%) | {v['result']}"
    v0, v1 = vals
    return f"{v0['size']['pieces']/1000:.1f}k / {v1['size']['pieces']/1000:.1f}k pcs ({v0['delta_pieces_pct']:+.0f}%) | {v0['size']['bzm_kb']:.0f} / {v1['size']['bzm_kb']:.0f} KB .bzm"


def draw_badge(dr, x, y, text, font, bg=(12, 14, 18), fg=STILL):
    tw = int(dr.textlength(text, font=font))
    dr.rectangle([x, y, x + tw + 10, y + 18], fill=bg, outline=RULE, width=1)
    dr.text((x + 5, y + 2), text, fill=fg, font=font)


def build_sheet(seeds, shots, out_path, deltas, title_tag="", tile_w=480, tile_h=270, thumb_shot="01_aerial"):
    pad = 12
    row_lbl_w = 136
    title_h = 66
    col_hdr_h = 64
    sec_h = 34 if len(seeds) > 1 else 0
    thumb_w, thumb_h = 256, 144
    thumb_row_h = thumb_h + 28  # exact 256-px thumbnail row for owner judgment

    n_cols = len(COLS)
    W = row_lbl_w + pad + n_cols * (tile_w + pad)
    H = (title_h + col_hdr_h
         + len(seeds) * (sec_h + len(shots) * (tile_h + pad))
         + 34 + len(seeds) * (thumb_row_h + pad) + pad)

    img = Image.new("RGB", (W, H), INK)
    dr = ImageDraw.Draw(img)

    f_title = load_font(24, bold=True)
    f_sub = load_font(14, bold=False)
    f_col = load_font(15, bold=True)
    f_col_sub = load_font(12, bold=False)
    f_stat = load_font(12, bold=True)
    f_row = load_font(14, bold=True)
    f_sec = load_font(15, bold=True)
    f_badge = load_font(11, bold=True)

    seed_str = " + ".join(f"City {s}" for s in seeds)
    head = f"BEZEL BUILDING REDESIGN (ROUND 2){title_tag} — {seed_str.upper()}"
    dr.text((pad, 14), head, fill=BONE, font=f_title)
    dr.text((pad, 44), "Sodium night grade (CAP_NOARMS=1) · Custom CityBackdrop skylines + materials + silhouettes · Exact |ΔL|>20 pixel deltas + 256px thumbnails",
            fill=MUTED, font=f_sub)
    dr.line([(pad, title_h - 2), (W - pad, title_h - 2)], fill=RULE, width=1)

    y_hdr = title_h + 4
    for ci, (ckey, cname, cdesc) in enumerate(COLS):
        x0 = row_lbl_w + pad + ci * (tile_w + pad)
        dr.rectangle([x0, y_hdr, x0 + tile_w, y_hdr + col_hdr_h - 6], fill=CARD, outline=RULE, width=1)
        accent = AMBER if ckey == "current" else STILL
        dr.rectangle([x0, y_hdr, x0 + tile_w, y_hdr + 3], fill=accent)
        dr.text((x0 + 10, y_hdr + 8), cname, fill=BONE, font=f_col)
        dr.text((x0 + 10, y_hdr + 26), cdesc, fill=MUTED, font=f_col_sub)
        dr.text((x0 + 10, y_hdr + 42), stats_line(ckey, seeds), fill=DRIFT if ckey != "current" else AMBER, font=f_stat)

    y = title_h + col_hdr_h
    for seed in seeds:
        if sec_h:
            dr.rectangle([pad, y + 2, W - pad, y + sec_h - 4], fill=(20, 22, 26), outline=RULE, width=1)
            dr.text((pad + 10, y + 8), f"SEED {seed}  (shipped baseline: city_{seed}_gear.json · 100% route-identical across all 4 candidates)",
                    fill=AMBER, font=f_sec)
            y += sec_h
        for sfile, slabel in shots:
            dr.rectangle([pad, y, row_lbl_w, y + tile_h], fill=CARD, outline=RULE, width=1)
            dr.text((pad + 10, y + tile_h // 2 - 22), f"SEED {seed}", fill=AMBER, font=f_col_sub)
            for li, word in enumerate(slabel.split(" ")):
                dr.text((pad + 10, y + tile_h // 2 - 4 + li * 18), word, fill=BONE, font=f_row)
            for ci, (ckey, _, _) in enumerate(COLS):
                x0 = row_lbl_w + pad + ci * (tile_w + pad)
                src = RENDERS / f"{ckey}_{seed}" / f"{sfile}.png"
                tile = Image.open(src).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
                img.paste(tile, (x0, y))
                dr.rectangle([x0, y, x0 + tile_w - 1, y + tile_h - 1], outline=RULE, width=1)
                if ckey != "current":
                    info = deltas.get(str(seed), {}).get(sfile, {}).get(ckey)
                    if info:
                        draw_badge(dr, x0 + 6, y + 6, f"ΔL>20: {info['pct_gt20']:.1f}%", f_badge)
            y += tile_h + pad

    # Dedicated 256-px thumbnail row (exact 256x144 tiles so owner judges at thumbnail scale!)
    dr.rectangle([pad, y + 2, W - pad, y + 30], fill=(20, 22, 26), outline=RULE, width=1)
    dr.text((pad + 10, y + 8), f"256-PX THUMBNAIL CHECK (exact 256x144px · {thumb_shot} — silhouette & tone readability at thumbnail size)",
            fill=STILL, font=f_sec)
    y += 34
    for seed in seeds:
        dr.rectangle([pad, y, row_lbl_w, y + thumb_row_h], fill=CARD, outline=RULE, width=1)
        dr.text((pad + 10, y + thumb_row_h // 2 - 18), f"SEED {seed}", fill=AMBER, font=f_col_sub)
        dr.text((pad + 10, y + thumb_row_h // 2), "256-PX", fill=STILL, font=f_row)
        dr.text((pad + 10, y + thumb_row_h // 2 + 18), "THUMBNAIL", fill=BONE, font=f_col_sub)
        for ci, (ckey, _, _) in enumerate(COLS):
            x0 = row_lbl_w + pad + ci * (tile_w + pad)
            dr.rectangle([x0, y, x0 + tile_w - 1, y + thumb_row_h - 1], fill=(18, 20, 24), outline=RULE, width=1)
            src = RENDERS / f"{ckey}_{seed}" / f"{thumb_shot}.png"
            thumb = Image.open(src).convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            tx = x0 + (tile_w - thumb_w) // 2
            ty = y + 6
            img.paste(thumb, (tx, ty))
            dr.rectangle([tx, ty, tx + thumb_w - 1, ty + thumb_h - 1], outline=RULE, width=1)
            lbl = "CURRENT (256px)" if ckey == "current" else f"{ckey.upper()} · ΔL>20: {deltas[str(seed)][thumb_shot][ckey]['pct_gt20']:.1f}%"
            dr.text((tx, ty + thumb_h + 4), lbl, fill=AMBER if ckey == "current" else BONE, font=f_badge)
        y += thumb_row_h + pad

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, optimize=True)
    print(f"wrote {out_path} ({W}x{H}, {out_path.stat().st_size / 1024:.0f} KB)")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CHECKS.mkdir(parents=True, exist_ok=True)
    all_shots = MAIN_SHOTS + MID_SHOTS
    deltas = compute_all_deltas([8202, 8210], all_shots)
    (CHECKS / "pixel_deltas.json").write_text(json.dumps(deltas, indent=2, sort_keys=True))

    print("\n=== FULL PIXEL-CHANGE MATRIX (|ΔL| > 20 vs CURRENT) ===")
    for seed in (8202, 8210):
        print(f"Seed {seed}:")
        for sfile, slabel in all_shots:
            row = deltas.get(str(seed), {}).get(sfile, {})
            parts = [f"{c}={row[c]['pct_gt20']:5.1f}%" for c in ("candA", "candB", "candC", "candD") if c in row]
            print(f"  {sfile:12s} ({slabel:16s}): " + "  ".join(parts))

    build_sheet([8202, 8210], MAIN_SHOTS, OUT_DIR / "contact_sheet.png", deltas, tile_w=480, tile_h=270, thumb_shot="01_aerial")
    build_sheet([8202], MAIN_SHOTS, OUT_DIR / "contact_sheet_8202.png", deltas, tile_w=560, tile_h=315, thumb_shot="01_aerial")
    build_sheet([8210], MAIN_SHOTS, OUT_DIR / "contact_sheet_8210.png", deltas, tile_w=560, tile_h=315, thumb_shot="01_aerial")
    build_sheet([8202, 8210], MID_SHOTS, OUT_DIR / "contact_sheet_midroute.png", deltas,
                title_tag=" · MID-ROUTE SPEED HEIGHT", tile_w=480, tile_h=270, thumb_shot="05_run_mid1")


if __name__ == "__main__":
    main()
