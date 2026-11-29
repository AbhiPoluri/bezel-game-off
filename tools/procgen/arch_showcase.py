"""The building kit (tools/procgen/arch.py) on show, for the owner to approve: a plaza with a
tower, a mid block and a long low block with a running ledge along its face.

    python3 -I tools/procgen/arch_showcase.py     # writes data/maps/arch_showcase.json and
                                                  # qa/out/arch_shots.json (camera positions)
"""
import json
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/procgen"))
from map_kit import Map  # noqa: E402
import arch  # noqa: E402

DEEP = -30.0
rng = random.Random(3)
m = Map("arch_showcase", look="city", seed=3)
m.data["merge_solids"] = True
m.data["kill_y"] = DEEP - 10.0
# A gallery: the six types in a row, 80 m apart, all facing +z, each on its own (a plaza to
# stand on in front of the first).
m.add("cyl", (0, (0 + DEEP) / 2, 30), radius=10.0, height=-DEEP, rot=[0, 0, 0], band=-1, surface="concrete")
RING = [("eggcrate", 14, 14, 70), ("slab", 26, 12, 48), ("terraced", 24, 18, 56),
        ("drum", 14, 14, 64), ("stilts", 22, 12, 52), ("bastion", 30, 12, 50)]
PLACED = []
for k, (kind, w, d, h) in enumerate(RING):
    x, z = k * 80.0, 0.0
    arch.TYPES[kind](m, x, z, 0.0, w, d, DEEP, h, rng)
    PLACED.append((kind, x, z, h))
m.spawn((0, 0.05, 30), yaw=0.0)
m.trigger("goal", (0, 0, -60), (2, 2, 2), name="goal")
m.data["atmos"] = {"ambient": 0.32, "moon": 0.8}
out = m.save()


def look(pos, at, name, pitch=None):
    dx, dy, dz = at[0] - pos[0], at[1] - pos[1], at[2] - pos[2]
    yaw = math.degrees(math.atan2(-dx, -dz))
    p = math.degrees(math.atan2(dy, math.hypot(dx, dz))) if pitch is None else pitch
    return {"name": name, "pos": list(pos), "yaw": round(yaw, 1), "pitch": round(p, 1), "dim": 0}


shots = []
for kind, x, z, h in PLACED:
    dist = h * 0.8
    shots.append(look((x + dist * 0.5, DEEP + h * 0.45, z + dist), (x, DEEP + h * 0.5, z), f"{kind}"))
(ROOT / "qa/out/arch_shots.json").write_text(json.dumps(shots))
print("wrote", out, len(m.data["pieces"]), "pieces")
