#!/usr/bin/env bash
# Runs every tests/*_test.gd headless. A test passes only if it exits 0, prints
# "RAN <n> CHECKS, 0 FAILED" with n > 0, and the engine logged no errors or warnings.
# Usage: bash tests/run.sh [name ...]     e.g. bash tests/run.sh motion dims
set -u
cd "$(dirname "$0")/.."
GODOT=${GODOT:-godot}
TIMEOUT=${TIMEOUT:-300}
mkdir -p qa/out
# Refresh the class cache so new class_name scripts resolve.
perl -e 'alarm shift; exec @ARGV' 180 "$GODOT" --headless --path . --import >qa/out/import.log 2>&1
pass=0; fail=0; failed=()
tests=()
if [ $# -gt 0 ]; then for n in "$@"; do tests+=("tests/${n}_test.gd"); done
else for f in tests/*_test.gd; do tests+=("$f"); done; fi

for f in "${tests[@]}"; do
  name=$(basename "$f" _test.gd)
  log="qa/out/test_${name}.log"
  perl -e 'alarm shift; exec @ARGV' "$TIMEOUT" "$GODOT" --headless --fixed-fps 120 --path . res://tests/test_main.tscn -- --test="$name" >"$log" 2>&1
  code=$?
  summary=$(grep -E '^RAN [0-9]+ CHECKS' "$log" | tail -1)
  ran=$(echo "$summary" | sed -nE 's/^RAN ([0-9]+) CHECKS, ([0-9]+) FAILED.*/\1/p')
  bad=$(echo "$summary" | sed -nE 's/^RAN ([0-9]+) CHECKS, ([0-9]+) FAILED.*/\2/p')
  errs=$(grep -cE '^(ERROR|WARNING|SCRIPT ERROR|USER ERROR|USER WARNING)' "$log")
  if [ "$code" = 0 ] && [ -n "$ran" ] && [ "$ran" -gt 0 ] && [ "$bad" = 0 ] && [ "$errs" = 0 ]; then
    echo "ok    $name  ($ran checks)"; pass=$((pass+1))
  else
    echo "FAIL  $name  (exit $code, ${summary:-no RAN line}, $errs engine errors)  -> $log"
    grep -E '^  FAIL|^(ERROR|WARNING|SCRIPT ERROR)|ORACLE' "$log" | head -15 | sed 's/^/      /'
    fail=$((fail+1)); failed+=("$name")
  fi
done
echo "---- $pass passed, $fail failed ${failed[*]:-}"
[ "$fail" = 0 ]
