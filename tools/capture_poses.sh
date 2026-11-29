#!/usr/bin/env bash
# Capture the pose gallery; windowed Movie Maker runs sometimes quit early, so retry until the
# full run (>= 300 frames) is on disk.
cd "$(dirname "$0")/.."
# Refresh the class cache first, so new class_name scripts resolve (same as tests/run.sh).
perl -e 'alarm 180; exec @ARGV' godot --headless --path . --import > qa/out/import.log 2>&1
for try in 1 2 3; do
  rm -rf qa/out/poses qa/out/poses_log.json; mkdir -p qa/out/poses
  perl -e 'alarm 300; exec @ARGV' godot --audio-driver Dummy --path . --resolution 960x540 \
    --write-movie qa/out/poses/f.png --fixed-fps 30 res://tests/capture_poses.tscn > qa/out/poses.log 2>&1
  if grep -qE "SCRIPT ERROR|Parse Error" qa/out/poses.log; then grep -E "SCRIPT ERROR" qa/out/poses.log | head -5; exit 2; fi
  n=$(ls qa/out/poses/f*.png 2>/dev/null | wc -l | tr -d ' ')
  if [ "$n" -ge 300 ] && [ -s qa/out/poses_log.json ]; then echo "captured $n frames (try $try)"; exit 0; fi
  echo "short capture ($n frames), retrying"
done
exit 1
