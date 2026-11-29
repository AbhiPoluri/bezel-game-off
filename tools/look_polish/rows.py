"""Side-by-side rows per view: current | A | B | C (full res), a squint copy, and an overview.
  python3 -I rows.py <root> <out> <dir_current> <dir_a> <dir_b> <dir_c>"""
import os, sys
from PIL import Image, ImageDraw
root, out = sys.argv[1], sys.argv[2]
dirs = sys.argv[3:]
os.makedirs(out, exist_ok=True)
names = sorted(f[:-4] for f in os.listdir(os.path.join(root, dirs[0])) if f.endswith('.png') and not f.startswith('_'))
tiles = []
for n in names:
    ims = [Image.open(os.path.join(root, d, n + '.png')).convert('RGB') for d in dirs]
    w, h = ims[0].size
    row = Image.new('RGB', (w * len(ims) + 8 * (len(ims) - 1), h), (12, 12, 12))
    for i, im in enumerate(ims):
        row.paste(im, (i * (w + 8), 0))
    row.save(os.path.join(out, f'{n}.png'))
    sq = row.resize((row.width // 6, row.height // 6), Image.BILINEAR)  # squint: detail gone, value and colour left
    sq.save(os.path.join(out, f'{n}_squint.png'))
    tiles.append(row.resize((row.width // 3, row.height // 3), Image.LANCZOS))
ov = Image.new('RGB', (tiles[0].width, sum(t.height + 4 for t in tiles)), (12, 12, 12))
y = 0
for t in tiles:
    ov.paste(t, (0, y)); y += t.height + 4
ov.save(os.path.join(out, '_overview.jpg'), quality=88)
