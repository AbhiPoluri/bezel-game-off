"""Turn a portrait image into the in-game ASCII portrait (scripts/ui/portrait.gd reads
assets/ui/wren_ascii.txt). Hair becomes falling vertical strands (| ! : .) that dissolve toward
the bottom; everything else is a density ramp. Also writes a preview PNG (big and at in-game size).

  python3 tools/ascii_portrait.py <portrait.png> <out.txt> [--preview out.png] [--cols 76]
                                  [--hair-mask mask.png] [--auto-hair]

Best sources: one face, front or three-quarter, on a dark or plain background, strong light.
--hair-mask: a white-on-black mask of the hair (optional). --auto-hair guesses hair as the dark
regions inside the subject's silhouette (works for dark-haired, well-lit portraits).
"""
import argparse, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

RAMP = " .:-=+*#%@"
STRAND = " .:!|"
FONT = "assets/fonts/martianmono/MartianMono.ttf"


def convert(src: Image.Image, cols: int, hair: np.ndarray | None, seed=2):
    rows = int(cols * 0.62)  # mono cells are ~0.62 as wide as tall: keep the picture's aspect
    g = ImageOps.autocontrast(src.convert("L"), cutoff=1)
    g = g.filter(ImageFilter.UnsharpMask(radius=3, percent=160, threshold=2))
    w, h = g.size
    side = min(w, h)  # centre square crop
    g = g.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
    face = np.asarray(g.resize((cols, rows), Image.LANCZOS), dtype=float) / 255
    hm = None
    if hair is not None:
        hi = Image.fromarray((hair * 255).astype("uint8")).crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
        hm = np.asarray(hi.resize((cols, rows), Image.BILINEAR), dtype=float) / 255
    rng = random.Random(seed)
    col_b = [rng.choice([0.35, 0.55, 0.75, 0.95]) for _ in range(cols)]
    lines = []
    for y in range(rows):
        row = ""
        for x in range(cols):
            f = face[y, x]
            if hm is not None and hm[y, x] > 0.45:
                v = col_b[x] * (0.6 + 0.4 * rng.random()) * max(0.35, 1.0 - f * 0.3)
                if y > rows * 0.78 and rng.random() < (y - rows * 0.78) / (rows * 0.25):
                    v *= 0.3  # strands break up into dots at the bottom, like data falling away
                row += STRAND[min(int(v * len(STRAND)), len(STRAND) - 1)]
            else:
                row += RAMP[min(int(f * len(RAMP)), len(RAMP) - 1)]
        lines.append(row.rstrip())
    return lines


def auto_hair(src: Image.Image) -> np.ndarray:
    g = np.asarray(src.convert("L"), dtype=float) / 255
    blur = np.asarray(src.convert("L").filter(ImageFilter.GaussianBlur(25)), dtype=float) / 255
    subject = blur > 0.08
    return ((g < 0.28) & subject).astype(float)


def preview(lines, path):
    cols = max(len(l) for l in lines)
    f = ImageFont.truetype(FONT, 9)
    big = Image.new("RGB", (cols * 6 + 20, len(lines) * 10 + 20), (10, 10, 10))
    d = ImageDraw.Draw(big)
    for i, l in enumerate(lines):
        d.text((10, 10 + i * 10), l, font=f, fill=(242, 231, 201))
    small = big.resize((200, int(200 * big.height / big.width)), Image.LANCZOS)
    sheet = Image.new("RGB", (big.width + small.width + 30, big.height), (10, 10, 10))
    sheet.paste(big, (0, 0))
    sheet.paste(small, (big.width + 20, 10))
    sheet.save(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--cols", type=int, default=76)
    ap.add_argument("--hair-mask")
    ap.add_argument("--auto-hair", action="store_true")
    a = ap.parse_args()
    img = Image.open(a.src)
    hair = None
    if a.hair_mask:
        hair = np.asarray(Image.open(a.hair_mask).convert("L").resize(img.size), dtype=float) / 255
    elif a.auto_hair:
        hair = auto_hair(img)
    lines = convert(img, a.cols, hair)
    open(a.out, "w").write("\n".join(lines))
    if a.preview:
        preview(lines, a.preview)
    print(f"wrote {a.out} ({len(lines)} rows)")
