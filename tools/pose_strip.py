"""One animation from the pose gallery as a strip of evenly spaced frames, big enough to judge.

usage: python3 tools/pose_strip.py <label substring> [frames=6] [out.png]
reads qa/out/poses/f*.png and qa/out/poses_log.json (ticks at 120 Hz, capture at 30 fps)."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw

label = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 6
out = sys.argv[3] if len(sys.argv) > 3 else "qa/out/strip_%s.png" % "_".join(label.split()[:2]).replace("/", "")
log = json.loads(Path("qa/out/poses_log.json").read_text())
shot = next(s for s in log if label in s["label"])
f0, f1 = shot["start_tick"] // 4, (shot["start_tick"] + shot["ticks"]) // 4 - 1
idx = [round(f0 + (f1 - f0) * k / (n - 1)) for k in range(n)]
ims = []
for i in idx:
    im = Image.open("qa/out/poses/f%08d.png" % i).convert("RGB").resize((640, 360))
    ImageDraw.Draw(im).text((8, 8), "%s  f%d" % (shot["label"], i), fill=(255, 255, 0))
    ims.append(im)
cols = 3
rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (640 * cols, 360 * rows))
for k, im in enumerate(ims):
    sheet.paste(im, ((k % cols) * 640, (k // cols) * 360))
sheet.save(out)
print(out)
