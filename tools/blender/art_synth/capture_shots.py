"""Capture a shots json one Godot process per shot, two at a time (tests/capture_map.tscn stalls
after a few shots in one run). python3 -I tools/blender/art_synth/capture_shots.py <map> <shots.json> <out res dir> [--look=x]"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
mp, shots, out = sys.argv[1:4]
extra = sys.argv[4:]
data = json.load(open(os.path.join(ROOT, shots.replace("res://", ""))))
tmp = tempfile.mkdtemp(dir=os.path.join(ROOT, "qa", "out"))
procs = []
for s in data:
    f = os.path.join(tmp, s["name"] + ".json")
    json.dump([s], open(f, "w"))
    rel = "res://" + os.path.relpath(f, ROOT)
    env = dict(os.environ, CAP_NOARMS="1")
    p = subprocess.Popen(["godot", "--path", ROOT, "--resolution", "1280x720", "res://tests/capture_map.tscn", "--",
                          f"--map={mp}", f"--shots={rel}", f"--out={out}"] + extra, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs.append(p)
    if len(procs) >= 2:
        procs.pop(0).wait()
for p in procs:
    p.wait()
for f in os.listdir(tmp):
    os.remove(os.path.join(tmp, f))
os.rmdir(tmp)
print("captured", len(data), "to", out)
