#!/bin/zsh
# Capture Gear City 8148 from the look-polish views in one look preset.
#   tools/look_polish/cap.sh <look> <outdir name under qa/out/concrete_polish> [shots json]
# Fails if two shots come out byte-identical (a stale frame).
cd ~/bezel-composed
SHOTS=${3:-qa/out/concrete_polish/shots.json}
OUT=qa/out/concrete_polish/$2
rm -rf $OUT
godot --always-on-top --path . res://tests/capture_map.tscn -- --map=city_8148_gear --shots=$SHOTS --out=res://$OUT --look=$1 > /private/tmp/claude-501/cap_$2.log 2>&1
rm -f $OUT/_warm.png
grep -E "SCRIPT ERROR|Parse Error|SHADER ERROR|error\(" /private/tmp/claude-501/cap_$2.log | sort | uniq -c | head
D=$(md5 -q $OUT/*.png | sort | uniq -d)
if [ -n "$D" ]; then echo "DUPLICATE FRAMES in $OUT"; exit 1; fi
echo "ok $(ls $OUT/*.png | wc -l) shots"
