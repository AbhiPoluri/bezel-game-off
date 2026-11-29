#!/usr/bin/env python3
"""Assemble Round 5 comparison sheets (midnight):
1. docs/reports/neon_buildings/r5_window_closeup.png
   OLD flat vs NEW recessed windows at 0 deg, 45 deg, 70 deg grazing (4.8 m wall-run & 26 m route)
2. docs/reports/neon_buildings/r5_city_sheet_8202.png
   Round 4 (lit flat) vs Round 5 (unlit recessed) across aerial, route, mid-run, and all 6 districts
3. docs/reports/neon_buildings/r5_city_sheet_8210.png
   Round 4 (lit flat) vs Round 5 (unlit recessed) across 8210 aerial, route, wall-run, and mid-run
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
RENDERS = ROOT / "qa/out/neon_buildings/renders"
OUT = ROOT / "docs/reports/neon_buildings"
OUT.mkdir(parents=True, exist_ok=True)


def get_font(size: int):
    for p in [
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
    ]:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


F_TITLE = get_font(26)
F_SUB = get_font(16)
F_LBL = get_font(15)
F_SMALL = get_font(13)


def fit(path: Path, w: int, h: int) -> Image.Image:
    im = Image.open(path).convert("RGB")
    if im.size != (w, h):
        im = im.resize((w, h), Image.Resampling.LANCZOS)
    return im


def draw_label_bar(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, text: str, bg=(14, 18, 28), fg=(225, 232, 245)):
    draw.rectangle([x, y, x + w, y + h], fill=bg)
    draw.text((x + 10, y + (h - 16) // 2), text, fill=fg, font=F_LBL)


def make_closeup_sheet():
    bef = RENDERS / "8202_win_before"
    aft = RENDERS / "8202_win_after"
    tw, th = 640, 360
    pad = 14
    bar = 28
    header = 88
    rows = [
        ("OLD Flat (R4) — 4.8 m wall-run", bef, ["near_headon.png", "near_45deg.png", "near_grazing.png"], (42, 22, 22), (255, 190, 165)),
        ("NEW Recessed (R5) — 4.8 m wall-run", aft, ["near_headon.png", "near_45deg.png", "near_grazing.png"], (18, 34, 46), (185, 235, 255)),
        ("OLD Flat (R4) — 26 m route", bef, ["far_headon.png", "far_45deg.png", "far_grazing.png"], (42, 22, 22), (255, 190, 165)),
        ("NEW Recessed (R5) — 26 m route", aft, ["far_headon.png", "far_45deg.png", "far_grazing.png"], (18, 34, 46), (185, 235, 255)),
    ]
    col_titles = ["Head-On (0°)", "45° Oblique", "Grazing (70°)"]
    cw = pad + 3 * (tw + pad)
    ch = header + len(rows) * (bar + th + pad) + pad
    sheet = Image.new("RGB", (cw, ch), (8, 10, 16))
    draw = ImageDraw.Draw(sheet)

    draw.text((pad, 14), "ROUND 5 — WINDOW CLOSE-UP COMPARISON (city_8202_C_v4, --look=midnight)", fill=(238, 242, 250), font=F_TITLE)
    draw.text((pad, 48), "Analytic tangent-space ray-box parallax recess (0.48–0.74 m deep)  |  0 lit windows  |  0 extra pieces  |  Flat wall-run collision  |  fps_probe: -0.063 ms", fill=(165, 182, 208), font=F_SUB)

    for ri, (rtitle, folder, files, bg, fg) in enumerate(rows):
        y0 = header + ri * (bar + th + pad)
        for ci, fn in enumerate(files):
            x0 = pad + ci * (tw + pad)
            draw_label_bar(draw, x0, y0, tw, bar, f"{col_titles[ci]}   •   {rtitle}", bg=bg, fg=fg)
            sheet.paste(fit(folder / fn, tw, th), (x0, y0 + bar))

    out_path = OUT / "r5_window_closeup.png"
    sheet.save(out_path, optimize=True)
    print(f"Wrote {out_path} ({sheet.size[0]}x{sheet.size[1]})")


def make_city_sheet_8202():
    r4 = RENDERS / "8202_C_v4_midnight"
    r5 = RENDERS / "8202_C_v4_r5_midnight"
    views = [
        ("01_aerial.png", "Aerial Overview"),
        ("02_route.png", "Route Approach"),
        ("05_run_mid1.png", "Mid-Run View"),
        ("01_d1_knife_nw.png", "District 1 — NW Knife"),
        ("02_d1_knife_mid.png", "District 1 — Mid Knife"),
        ("03_d2_bridges_cen.png", "District 2 — Central Bridges"),
        ("04_d2_bridges_ne.png", "District 2 — NE Bridges"),
        ("05_d3_terraces_sw.png", "District 3 — SW Terraces"),
        ("06_d4_plazas_se.png", "District 4 — SE Plazas"),
    ]
    tw, th = 560, 315
    gap_pair = 8
    gap_group = 22
    pad = 16
    bar = 26
    header = 86
    # 2 pairs per row -> 4 tiles wide, 5 rows (9 views + 1 summary card)
    pair_w = 2 * tw + gap_pair
    cw = pad * 2 + 2 * pair_w + gap_group
    ch = header + 5 * (bar + th + pad) + pad
    sheet = Image.new("RGB", (cw, ch), (8, 10, 16))
    draw = ImageDraw.Draw(sheet)

    draw.text((pad, 14), "ROUND 5 vs ROUND 4 — city_8202_C_v4 (--look=midnight)", fill=(238, 242, 250), font=F_TITLE)
    draw.text((pad, 48), "Identical 12-family Round 4 geometry (3,843 pieces, 0 floating)  |  0 lit windows (down from 1,252 lit sets)  |  Shader-recessed windows + unlit backdrop bands", fill=(165, 182, 208), font=F_SUB)

    for idx, (fn, label) in enumerate(views):
        row = idx // 2
        col = idx % 2
        x0 = pad + col * (pair_w + gap_group)
        y0 = header + row * (bar + th + pad)
        draw_label_bar(draw, x0, y0, tw, bar, f"R4 (Lit Flat)  —  {label}", bg=(40, 22, 22), fg=(255, 195, 170))
        draw_label_bar(draw, x0 + tw + gap_pair, y0, tw, bar, f"R5 (Unlit Recessed)  —  {label}", bg=(18, 34, 46), fg=(185, 235, 255))
        sheet.paste(fit(r4 / fn, tw, th), (x0, y0 + bar))
        sheet.paste(fit(r5 / fn, tw, th), (x0 + tw + gap_pair, y0 + bar))

    # Summary card in slot 9 (row=4, col=1)
    sx = pad + (pair_w + gap_group)
    sy = header + 4 * (bar + th + pad)
    draw.rectangle([sx, sy, sx + pair_w, sy + bar + th], fill=(14, 18, 28), outline=(45, 62, 86), width=2)
    lines = [
        ("ROUND 5 VERIFICATION SUMMARY (city_8202_C_v4)", (235, 242, 255), F_SUB),
        ("", (0, 0, 0), F_SMALL),
        ("• Shapes & pieces:  3,843 pieces (bit-for-bit identical to Round 4; 0 added)", (195, 212, 232), F_LBL),
        ("• Lit windows:      0 of 1,252 window pieces (all warm/cool emitters removed)", (195, 212, 232), F_LBL),
        ("• .bzm lossless:    42.0 KB (-40.2% vs shipped; smaller than R4's 49.7 KB)", (195, 212, 232), F_LBL),
        ("• Bot verdict:      KEEP, routes_identical_to_shipped=True", (165, 235, 185), F_LBL),
        ("• fps_probe (3x):   5.395 ms -> 5.332 ms  (delta -0.063 ms; budget <= +0.5 ms)", (165, 235, 185), F_LBL),
        ("• Engine suites:    flatwalls 114/114, hidden_faces 16/16, envelope 26/26,", (195, 212, 232), F_LBL),
        ("                    edges 7/7, roof_routes_check PASS, clip_audit matches R4", (195, 212, 232), F_LBL),
        ("• Renderer:         Compatibility (GLES3 / WebGL2), zero loops, zero extra tex", (195, 212, 232), F_LBL),
    ]
    cy = sy + 24
    for txt, col_rgb, font in lines:
        if txt:
            draw.text((sx + 24, cy), txt, fill=col_rgb, font=font)
            cy += 29
        else:
            cy += 10

    out_path = OUT / "r5_city_sheet_8202.png"
    sheet.save(out_path, optimize=True)
    print(f"Wrote {out_path} ({sheet.size[0]}x{sheet.size[1]})")


def make_city_sheet_8210():
    r4 = RENDERS / "8210_C_v4_midnight"
    r5 = RENDERS / "8210_C_v4_r5_midnight"
    views = [
        ("01_aerial.png", "Aerial Overview"),
        ("02_route.png", "Route Approach"),
        ("03_wallrun.png", "Wall-Run View"),
        ("05_run_mid1.png", "Mid-Run View"),
    ]
    tw, th = 720, 405
    gap = 12
    pad = 16
    bar = 28
    header = 84
    cw = pad * 2 + 2 * tw + gap
    ch = header + len(views) * (bar + th + pad) + pad
    sheet = Image.new("RGB", (cw, ch), (8, 10, 16))
    draw = ImageDraw.Draw(sheet)

    draw.text((pad, 14), "ROUND 5 vs ROUND 4 — city_8210_C_v4 (--look=midnight)", fill=(238, 242, 250), font=F_TITLE)
    draw.text((pad, 48), "Identical Round 4 geometry (3,625 pieces, bzm 40.72 KB -41.8%)  |  0 lit windows of 1,146  |  KEEP, routes_same=True", fill=(165, 182, 208), font=F_SUB)

    for ri, (fn, label) in enumerate(views):
        y0 = header + ri * (bar + th + pad)
        draw_label_bar(draw, pad, y0, tw, bar, f"Round 4 (Lit Flat)  —  {label}", bg=(40, 22, 22), fg=(255, 195, 170))
        draw_label_bar(draw, pad + tw + gap, y0, tw, bar, f"Round 5 (Unlit Recessed)  —  {label}", bg=(18, 34, 46), fg=(185, 235, 255))
        sheet.paste(fit(r4 / fn, tw, th), (pad, y0 + bar))
        sheet.paste(fit(r5 / fn, tw, th), (pad + tw + gap, y0 + bar))

    out_path = OUT / "r5_city_sheet_8210.png"
    sheet.save(out_path, optimize=True)
    print(f"Wrote {out_path} ({sheet.size[0]}x{sheet.size[1]})")


if __name__ == "__main__":
    make_closeup_sheet()
    make_city_sheet_8202()
    make_city_sheet_8210()
