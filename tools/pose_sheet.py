#!/usr/bin/env python3
"""Labelled contact sheet from a pose-gallery capture: N frames per shot, one row per shot.
usage: python3 tools/pose_sheet.py qa/out/poses qa/out/poses_log.json out.png [frames_per_shot]"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw

src, log_path, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
per = int(sys.argv[4]) if len(sys.argv) > 4 else 5
log = json.load(open(log_path))
frames = sorted(src.glob("f*.png"))
TICKS_PER_FRAME = 4  # 120 Hz physics, 30 fps capture
first = log[0]["start_tick"]
W = 384
rows = []
for shot in log:
    s0 = (shot["start_tick"] - first) // TICKS_PER_FRAME
    n = shot["ticks"] // TICKS_PER_FRAME
    picks = [s0 + int(n * (i + 0.5) / per) for i in range(per)]
    tiles = []
    for idx in picks:
        idx = min(idx, len(frames) - 1)
        im = Image.open(frames[idx]).convert("RGB")
        im = im.resize((W, int(im.height * W / im.width)))
        tiles.append(im)
    h = tiles[0].height
    row = Image.new("RGB", (W * per, h + 22), (12, 12, 14))
    for i, t in enumerate(tiles):
        row.paste(t, (i * W, 22))
    ImageDraw.Draw(row).text((6, 4), shot["label"], fill=(240, 240, 240))
    rows.append(row)
sheet = Image.new("RGB", (W * per, sum(r.height for r in rows)), (0, 0, 0))
y = 0
for r in rows:
    sheet.paste(r, (0, y)); y += r.height
sheet.save(out)
print(out, sheet.size)
