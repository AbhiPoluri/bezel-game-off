#!/usr/bin/env bash
# Capture the city sample and tile the shots into qa/out/city_sheet.png.
cd "$(dirname "$0")/.."
godot --headless --path . --import >/dev/null 2>&1
rm -rf qa/out/city_shots
perl -e 'alarm 150; exec @ARGV' godot --audio-driver Dummy --path . --resolution 960x540 res://tests/capture_city.tscn > qa/out/city_shots.log 2>&1
grep -E "ERROR|SCRIPT|SHADER" qa/out/city_shots.log | head -8
python3 - <<'PY'
from PIL import Image, ImageDraw
import glob, os
fs = sorted(glob.glob('qa/out/city_shots/*.png'))
ims = []
for f in fs:
    im = Image.open(f).convert('RGB').resize((640, 360)); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 100, 16), fill=(0, 0, 0)); d.text((4, 3), os.path.basename(f)[:-4], fill=(255, 255, 0)); ims.append(im)
s = Image.new('RGB', (640 * 4, 360 * ((len(ims) + 3) // 4)))
for k, i in enumerate(ims): s.paste(i, ((k % 4) * 640, (k // 4) * 360))
s.save('qa/out/city_sheet.png'); print(len(ims), 'shots')
PY
