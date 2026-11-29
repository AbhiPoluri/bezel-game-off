"""Stitch labeled side-by-side comparison PNGs (Old Courier v1 vs New Exposed-Chassis Courier v2)."""
import os
import sys
from PIL import Image, ImageDraw, ImageFont


def get_font(size):
    for p in ("/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Helvetica.ttc"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def side_by_side(left_path, right_path, out_path, title, left_lbl="OLD COURIER (BEZEL_COURIER=1)", right_lbl="NEW COURIER V2 (BEZEL_COURIER=2)"):
    im_l = Image.open(left_path).convert("RGB")
    im_r = Image.open(right_path).convert("RGB")
    if im_l.size != im_r.size:
        im_r = im_r.resize(im_l.size, Image.LANCZOS)
    w, h = im_l.size
    bar = 44
    gap = 8
    out = Image.new("RGB", (w * 2 + gap, h + bar), (24, 26, 32))
    out.paste(im_l, (0, bar))
    out.paste(im_r, (w + gap, bar))
    d = ImageDraw.Draw(out)
    ft = get_font(18)
    d.text((14, 11), f"{title}  |  LEFT: {left_lbl}", fill=(215, 220, 230), font=ft)
    d.text((w + gap + 14, 11), f"RIGHT: {right_lbl}", fill=(126, 232, 220), font=ft)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    out.save(out_path)
    print("Wrote", out_path, out.size)


if __name__ == "__main__":
    old_dir, new_dir, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    pairs = [
        ("front.png", "front.png", "compare_front.png", "FRONT ORTHOGRAPHIC"),
        ("side.png", "side.png", "compare_side.png", "SIDE PROFILE"),
        ("3q.png", "3q.png", "compare_3q.png", "THREE-QUARTER HERO"),
        ("hand_out.png", "hand_out.png", "compare_hands.png", "HANDS CLOSE-UP (DORSAL)"),
        ("hand_palm.png", "hand_palm.png", "compare_hands_palm.png", "HANDS CLOSE-UP (PALMAR)"),
        ("forearm.png", "forearm.png", "compare_forearm.png", "FOREARM & ELBOW CLOSE-UP"),
        ("knee.png", "knee.png", "compare_knee.png", "KNEE MECHANISM CLOSE-UP"),
        ("shoes.png", "shoes.png", "compare_shoes.png", "SNEAKERS CLOSE-UP"),
    ]
    for lf, rf, of, title in pairs:
        lp, rp = os.path.join(old_dir, lf), os.path.join(new_dir, rf)
        if os.path.exists(lp) and os.path.exists(rp):
            side_by_side(lp, rp, os.path.join(out_dir, of), title)
