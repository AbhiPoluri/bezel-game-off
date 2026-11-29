"""Contact sheet of stick figures: for each sampled frame a side view (Z forward, right) and a
front view (X, left of the figure on the right). Review aid for baked clips.

  python -I tools/mb_bake/sheet.py out.png frames.json [n_columns] [label]
frames.json: {"frames": [[[x,y,z] per joint] per frame], "parents": [...]}
"""
import json, sys
from PIL import Image, ImageDraw


def sheet(out, frames, parents, cols=8, label="", left=None):
    cw, ch, s = 150, 170, 70.0
    pick = [round(i * (len(frames) - 1) / max(1, cols - 1)) for i in range(cols)] if len(frames) > cols else list(range(len(frames)))
    im = Image.new("RGB", (cw * len(pick), ch * 2 + 18), (24, 28, 30))
    dr = ImageDraw.Draw(im)
    dr.text((4, 2), label, fill=(220, 220, 200))
    for c, k in enumerate(pick):
        F = frames[k]
        hz, hx = F[1][2] if len(F) > 1 else 0, F[1][0] if len(F) > 1 else 0
        for row, (ax, sign, base) in enumerate(((2, 1, hz), (0, -1, hx))):
            ox, oy = c * cw + cw / 2, 18 + row * ch + ch - 12
            dr.line([(c * cw + 4, oy), (c * cw + cw - 4, oy)], fill=(70, 80, 80))
            P = lambda p: (ox + sign * (p[ax] - base) * s, oy - p[1] * s)
            for i, pi in enumerate(parents):
                if pi >= 0 and not (pi == 0 and F[0] == [0, 0, 0]):
                    col = (230, 225, 210)
                    if left is not None:
                        col = (240, 150, 90) if left[i] == 1 else (110, 180, 240) if left[i] == -1 else col
                    dr.line([P(F[pi]), P(F[i])], fill=col, width=2)
        dr.text((c * cw + 4, 18), str(k), fill=(160, 160, 150))
    im.save(out)


if __name__ == "__main__":
    d = json.load(open(sys.argv[2]))
    names = d.get("names")
    left = [1 if n.startswith("Left") else -1 if n.startswith("Right") else 0 for n in names] if names else None
    sheet(sys.argv[1], d["frames"], d["parents"], int(sys.argv[3]) if len(sys.argv) > 3 else 8,
          sys.argv[4] if len(sys.argv) > 4 else "", left)
