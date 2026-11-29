#!/usr/bin/env bash
# Build the city props with Oddlings Studio: GLBs into assets/props/city, previews into qa/out/props.
set -u
cd "$(dirname "$0")/../.."
ROOT=$(pwd)
python3 tools/oddlings/city_props.py
mkdir -p assets/props/city qa/out/props
for spec in tools/oddlings/city/*.spec.json; do
  name=$(basename "$spec" .spec.json)
  if [ $# -gt 0 ] && [[ " $* " != *" $name "* ]]; then continue; fi
  ( cd ~/oddlings-studio && npm run -s oddlings -- build "$ROOT/$spec" --out "$ROOT/qa/out/props/build_$name" --format glb >"$ROOT/qa/out/props/$name.build.log" 2>&1
    npm run -s oddlings -- render "$ROOT/$spec" --out "$ROOT/qa/out/props" --views three-quarter --size 420 >>"$ROOT/qa/out/props/$name.build.log" 2>&1 )
  glb=$(ls qa/out/props/build_$name/*.glb 2>/dev/null | head -1)
  if [ -n "$glb" ]; then cp "$glb" "assets/props/city/$name.glb"; echo "ok   $name  $(grep -oE '[0-9,]+ tris' qa/out/props/$name.build.log | head -1)  $(du -h assets/props/city/$name.glb | cut -f1)"
  else echo "FAIL $name"; tail -5 "qa/out/props/$name.build.log"; fi
  grep -E "✗" "qa/out/props/$name.build.log" | head -3 | sed 's/^/      /'
done
