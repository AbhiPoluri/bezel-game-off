#!/usr/bin/env python3
"""Turning test room (player.gd turn_model): flat concrete, 3.5 m walls, sized to feel the
difference between snap and carve turning at flow speed (v^2 / carve_lat is 8-17 m at 12-15 m/s).

    110 m run-up (flow builds to ~13-15 m/s)
    slalom: six baffles every 14 m in a 12 m lane, alternate sides, 5 m gaps (a +-3.5 m weave)
    40 m straight, then a 90 deg left corner (12 m wide)
    70 m straight, then a hairpin: a 180 left round a divider, 14 m of turn-around
    back 60 m to the goal

Writes data/maps/turning_test.json and tests/turning_test_routes.json (one bot route).
Usage: python3 tools/gen_turning_test.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = 3.5  # wall height: over a pull-up and a ledge pop, so the lane is the lane
pieces = []


def add(kind, **kw):
    p = {"id": "p%d" % (len(pieces) + 1), "kind": kind}
    p.update(kw)
    pieces.append(p)


def block(cx, cz, sx, sz, cy=None, sy=H, surface="concrete"):
    add("block", pos=[cx, H / 2 if cy is None else cy, cz], size=[sx, sy, sz], rot=[0.0, 0.0, 0.0], band=-1, surface=surface)


def wall_x(x, z0, z1):  # a wall along z at x
    block(x, (z0 + z1) / 2, 1.0, abs(z1 - z0))


def wall_z(z, x0, x1, t=1.0):  # a wall along x at z
    block((x0 + x1) / 2, z, abs(x1 - x0), t)


def lamp(x, y, z):
    add("lamp", pos=[x, y, z], size=[0.3, 0.3, 0.6], color=[1.0, 0.9, 0.76], light=1.6, rot=[0.0, 0.0, 0.0])


# Floor: one slab, top at y = 0.
block(-37.5, -120.0, 110.0, 270.0, cy=-0.5, sy=1.0)

# Lane 1: south from the spawn (x -6..6), z 5 .. -242.
wall_z(5.5, -7.0, 7.0)
wall_x(6.5, 5.0, -243.0)
wall_x(-6.5, 5.0, -228.0)          # also the dead end of lane 3
# Slalom baffles (7 m of a 12 m lane, alternate sides).
SLALOM = [-117.0 - 14.0 * i for i in range(6)]
gates = []
for i, z in enumerate(SLALOM):
    left = i % 2 == 0
    block(-2.5 if left else 2.5, z, 7.0, 1.0)
    gates.append((3.5 if left else -3.5, z))
# Lane 2: west at z -242..-230, after the 90 deg left at z ~ -236.
wall_z(-242.5, -82.0, 7.0)
block(-36.25, -229.0, 59.5, 2.0)    # the divider (z -230..-228), x -6.5 .. -66
wall_x(-81.5, -243.0, -215.0)       # the hairpin's outside
# Lane 3: east at z -228..-216 back to the goal.
wall_z(-215.5, -82.0, -6.0)

# Lamps along the lanes (on the walls).
for z in range(-10, -240, -20):
    lamp(5.85, 3.2, float(z))
    lamp(-5.85, 3.2, float(z) - 10.0)
for x in range(-15, -80, -15):
    lamp(float(x), 3.2, -241.85)
    lamp(float(x), 3.2, -216.15)

add("trigger", pos=[0.0, 0.0, -2.0], trigger="start", name="start", size=[12.0, 4.0, 1.0], band=-1, aim=None)
add("trigger", pos=[-16.0, 0.0, -222.0], trigger="goal", name="goal", size=[2.0, 4.0, 12.0], band=-1, aim=None)

m = {"name": "turning_test", "look": "city", "story": "", "kill_y": -20.0, "merge_solids": True,
     "spawn": {"pos": [0.0, 0.05, 2.0], "yaw": 0.0}, "pieces": pieces, "next_id": len(pieces) + 1}
with open(os.path.join(ROOT, "data/maps/turning_test.json"), "w") as f:
    json.dump(m, f, indent=1)

# The bot's line: centre of the run-up, through the gaps, wide into the corner, round the pin.
wps = [[0.0, 0.0, -20.0], [0.0, 0.0, -100.0]]
for x, z in gates:
    wps.append([x, 0.0, z])
wps += [[0.0, 0.0, -200.0], [2.0, 0.0, -224.0], [-6.0, 0.0, -237.0], [-20.0, 0.0, -237.0],
        [-62.0, 0.0, -238.0], [-74.0, 0.0, -234.0], [-74.0, 0.0, -224.0], [-62.0, 0.0, -221.0],
        [-30.0, 0.0, -222.0], [-12.0, 0.0, -222.0]]
routes = {"_meta": {"about": "tools/gen_turning_test.py: the bot's line round the turning test room"},
          "lap": [[a, b, c, {}] for a, b, c in wps]}
with open(os.path.join(ROOT, "tests/turning_test_routes.json"), "w") as f:
    json.dump(routes, f, indent=1)
print("turning_test: %d pieces" % len(pieces))
