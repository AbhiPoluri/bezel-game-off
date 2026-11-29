#!/bin/bash
# The inspect frames from tests/capture_cosmetics.gd as a strip (8 frames) and an mp4 clip.
#   tools/cosmetics_sheet.sh <dir> [fps]
d="$1"; fps="${2:-15}"
n=$(ls "$d"/f_*.png | wc -l | tr -d ' ')
ffmpeg -y -loglevel error -framerate "$fps" -i "$d/f_%03d.png" -vf "crop=760:600:260:120" -c:v libx264 -pix_fmt yuv420p "$d/inspect.mp4"
step=$(( n / 8 )); [ "$step" -lt 1 ] && step=1
ffmpeg -y -loglevel error -framerate 1 -i "$d/f_%03d.png" -vf "select='not(mod(n\,$step))',crop=640:560:320:140,scale=320:280,tile=8x1" -frames:v 1 "$d/strip.png"
echo "$d: $n frames"
