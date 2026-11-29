"""Draw a top-down plan of a map (data/maps/<name>.json): carved spaces shaded by depth, blocks,
train lines in their licence colours, triggers, the spawn. For reviewing layouts.

  python3 tools/map_plan.py route2 [out.png] [--scale 2.0]
"""
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BAND = {-1: (240, 240, 240), 0: (126, 232, 220), 1: (255, 210, 31), 2: (143, 85, 255), 3: (224, 26, 43)}


def corners(c, size, rot):
    rx, ry = math.radians(rot[0]), math.radians(rot[1])
    hx, hz = size[0] / 2, size[2] / 2 * abs(math.cos(rx))
    out = []
    for a, b in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)):
        out.append((c[0] + a * math.cos(ry) + b * math.sin(ry), c[2] - a * math.sin(ry) + b * math.cos(ry)))
    return out


def main():
    name = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else str(ROOT / "qa" / "out" / f"plan_{name}.png")
    scale = 2.0
    if "--scale" in sys.argv:
        scale = float(sys.argv[sys.argv.index("--scale") + 1])
    m = json.loads((ROOT / "data" / "maps" / f"{name}.json").read_text())
    ps = m["pieces"]
    xs, zs = [], []
    for p in ps:
        if p["kind"] == "carve":
            for q in corners(p["pos"], p["size"], p.get("rot", [0, 0, 0])):
                xs.append(q[0]); zs.append(q[1])
    x0, x1, z0, z1 = min(xs) - 20, max(xs) + 20, min(zs) - 20, max(zs) + 20
    W, H = int((x1 - x0) * scale), int((z1 - z0) * scale)
    im = Image.new("RGB", (W, H), (12, 13, 16))
    d = ImageDraw.Draw(im, "RGBA")

    def P(x, z):  # north (-z) up
        return ((x - x0) * scale, (z - z0) * scale)

    ys = [p["pos"][1] - p["size"][1] / 2 for p in ps if p["kind"] == "carve"]
    ylo, yhi = min(ys), max(ys)
    for p in sorted([p for p in ps if p["kind"] == "carve"], key=lambda p: p["pos"][1] - p["size"][1] / 2):
        f = (p["pos"][1] - p["size"][1] / 2 - ylo) / max(yhi - ylo, 1)
        v = int(55 + 110 * f)
        d.polygon([P(*q) for q in corners(p["pos"], p["size"], p.get("rot", [0, 0, 0]))], fill=(v, v, v + 8, 255))
    for p in ps:
        k = p["kind"]
        if k == "block" and p.get("band", -1) >= 0:
            d.polygon([P(*q) for q in corners(p["pos"], p["size"], p.get("rot", [0, 0, 0]))], fill=BAND[p["band"]] + (200,))
        elif k == "water":
            d.polygon([P(*q) for q in corners([p["pos"][0], 0, p["pos"][2]], p["size"], [0, 0, 0])], fill=(40, 90, 140, 200))
        elif k == "train":
            o = p["pos"]
            col = BAND[p.get("band", -1)]
            for path in [p["path"]] + p.get("branches", []):
                d.line([P(o[0] + q[0], o[2] + q[2]) for q in path], fill=col + (255,), width=max(2, int(scale)))
            for q in p.get("doors", []):
                c = P(o[0] + q[0], o[2] + q[2])
                d.rectangle([c[0] - 4, c[1] - 4, c[0] + 4, c[1] + 4], fill=(255, 140, 40, 255))
        elif k == "trigger":
            c = P(p["pos"][0], p["pos"][2])
            col = {"checkpoint": (80, 220, 255), "goal": (90, 255, 120), "hint": (255, 255, 255)}.get(p.get("trigger"), (255, 80, 80))
            d.ellipse([c[0] - 3, c[1] - 3, c[0] + 3, c[1] + 3], fill=col + (255,))
        elif k == "shutter":
            c = P(p["pos"][0], p["pos"][2])
            d.rectangle([c[0] - 3, c[1] - 3, c[0] + 3, c[1] + 3], fill=(255, 60, 60, 255))
    sp = m.get("spawn", {}).get("pos", [0, 0, 0])
    c = P(sp[0], sp[2])
    d.ellipse([c[0] - 6, c[1] - 6, c[0] + 6, c[1] + 6], outline=(255, 205, 90), width=3)
    im.save(out)
    print(out, im.size)


if __name__ == "__main__":
    main()
