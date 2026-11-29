#!/usr/bin/env bash
# The Gear Beats flag-off guard (docs/GEAR_BEATS.md, step 0 and acceptance): with the pieces flag
# off, city.py plans and city_build output for the shipped seeds must be byte-identical to
# baselines made at 789ed1d. Everything goes to scratch dirs; nothing in the repo is written.
#   bash tools/procgen/check_flag_off.sh <BASE dir> <scratch dir> [seeds...]
# BASE holds plan_city_N.json, map_city_N.json and routes_city_N.json (from a 789ed1d worktree).
set -u
cd "$(dirname "$0")/../.."
BASE=$1; OUTD=$2; shift 2
SEEDS=${*:-24 149 42 7 2010}
# The plan PNG needs PIL: use the Python that has it (PY=... overrides).
pick_py() {
  for p in /opt/homebrew/bin/python3.11 python3; do
    if "$p" -I -c "import PIL" 2>/dev/null; then echo "$p"; return; fi
  done
  echo python3
}
PY=${PY:-$(pick_py)}
mkdir -p "$OUTD/plan" "$OUTD/build"
for s in $SEEDS; do
  ( CITY_OUT="$OUTD/plan" "$PY" -I tools/procgen/city.py "$s" >"$OUTD/plan_$s.log" 2>&1
    BUILD_OUT="$OUTD/build" "$PY" -I tools/procgen/city_build.py "$s" >"$OUTD/build_$s.log" 2>&1 ) &
done
wait
bad=0
for s in $SEEDS; do
  for pair in "plan/city_$s.json:plan_city_$s.json" "build/city_$s.json:map_city_$s.json" "build/city_${s}_routes.json:routes_city_$s.json"; do
    a="$OUTD/${pair%%:*}"; b="$BASE/${pair##*:}"
    if cmp -s "$a" "$b"; then echo "same  $s ${pair%%:*}"; else echo "DIFF  $s ${pair%%:*}"; bad=1; fi
  done
done
[ "$bad" = 0 ] && echo "flag off: byte-identical" || echo "flag off: DIFFERS"
exit $bad
