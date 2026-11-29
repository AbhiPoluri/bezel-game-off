"""Capture views of a Noir Streets map (nyc_build.py): a street run, the fire-escape climb, the jam
at an intersection and the roofs, as a shots json for tests/capture_map.tscn.

    python3 -I tools/procgen/nyc_shots.py nyc_9001_gear      # -> qa/out/nycstreets/<map>_shots.json
    godot --path . res://tests/capture_map.tscn -- --map=nyc_9001_gear --shots=qa/out/nycstreets/nyc_9001_gear_shots.json \
        --out=res://qa/out/nycstreets/shots_9001
"""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def look(eye, at):
    d = (at[0] - eye[0], at[1] - eye[1], at[2] - eye[2])
    yaw = math.degrees(math.atan2(-d[0], -d[2]))
    pitch = math.degrees(math.atan2(d[1], math.hypot(d[0], d[2])))
    return round(yaw, 1), round(pitch, 1)


def shot(name, eye, at, dim=0):
    yaw, pitch = look(eye, at)
    return {"name": name, "pos": [round(v, 2) for v in eye], "yaw": yaw, "pitch": pitch, "dim": dim, "frames": 30, "ground": True}


def main(name):
    m = json.loads((ROOT / f"data/maps/{name}.json").read_text())
    P = [p for p in m["pieces"] if p.get("kind") == "block"]
    by = {}
    for p in P:
        by.setdefault(p.get("role"), []).append(p)
    sp = m["spawn"]["pos"]
    shots = []
    # 1. the avenue out of the start, the first plates ahead
    shots.append(shot("street_run", (sp[0], 1.7, sp[2] + 30.0), (sp[0], 1.2, sp[2] + 90.0), dim=2))
    # 2. the fire escape, from across the cross street
    L = by.get("landing", [])
    if L:
        xs = [p["pos"][0] for p in L]
        zs = [p["pos"][2] for p in L]
        ys = [p["pos"][1] for p in L]
        cx, cz, cy = (min(xs) + max(xs)) / 2, sum(zs) / len(zs), (min(ys) + max(ys)) / 2
        sgx = 1.0 if (max(xs) - sp[0]) > 0 else -1.0       # which way the course runs in x
        eye = (cx - sgx * 26.0, 4.5, cz - 13.0)
        shots.append(shot("fire_escape", eye, (cx, cy, cz)))
    # 3. the jam across the avenue at the first intersection (kiosks at its ends)
    K = sorted(by.get("kiosk", []), key=lambda p: math.dist((p["pos"][0], p["pos"][2]), (sp[0], sp[2])))
    if K:
        k = K[0]["pos"]
        shots.append(shot("intersection", (sp[0] + 6.0, 2.4, k[2] - 20.0), (sp[0], 0.8, k[2] + 4.0)))
    # 4. the roofs: off the dead end's roof toward the taxpayer and the avenue beyond
    T = by.get("taxpayer", [])
    if L and T:
        top = max(L, key=lambda p: p["pos"][1])["pos"]
        t = T[0]["pos"]
        shots.append(shot("roofs", (top[0] + (t[0] - top[0]) * 0.08, top[1] + 1.9, top[2] - 6.0), (t[0], t[1] + 3.0, t[2])))
    out = ROOT / f"qa/out/nycstreets/{name}_shots.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(shots, indent=1))
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
