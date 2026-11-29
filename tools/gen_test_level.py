#!/usr/bin/env python3
"""Generate levels/test_level.tscn: the first-playable test course.

Forward is -Z. Dims: -1 common, 0 Still (teal), 1 Drift (amber), 2 Rush (violet), 3 Redline (red).
Slide terminal speed on a slope is roughly g*sin(angle)/slide_friction (20.3 m/s^2, 0.25), so
8 deg ~ 11 m/s (middle of Drift), 10 deg ~ 14, 14 deg ~ 19.6.

Sections
  0  start runway + side stairs (step-up test)
  1  12 deg slide ramp -> Drift speed (straight onto the bridge; a flat run-in bled too much speed)
  A  "shift up, then brake and drop": a 20 m gap with a Drift-only bridge, an island, and the
     key on a Still-only tower (you must slow down to see and climb it)
  2  12 deg ramp off the island -> bleed or shift up into Drift
  B  "stay in band": a 50 m, 8 deg Drift-only chute over the void with two jump gaps. Slide to
     hold ~11 m/s. Stand up and you collapse to Still (no floor); go too fast and you bleed
     into Rush (no floor)
  C  "forced shift is the answer": a 45 m, 17 deg ramp into a wall that exists in Still and Drift
     only. Reach Rush and it's gone. A Redline-only secret floats at the foot of the ramp
  end  landing pad and goal gate (needs the key)

Run: python3 tools/gen_test_level.py
"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "levels" / "test_level.tscn"

layers = {-1: [], 0: [], 1: [], 2: [], 3: []}
triggers = []
names = set()


def uniq(n):
    base, i = n, 2
    while n in names:
        n = f"{base}_{i}"
        i += 1
    names.add(n)
    return n


def box(dim, name, center, size, rot_x=0.0, rot_y=0.0):
    layers[dim].append((uniq(name), center, size, rot_x, rot_y))


def slab(dim, name, z0, z1, y_top, width=12.0, x=0.0, thick=1.0):
    """Flat floor from z0 to z1 (z0 > z1), top surface at y_top."""
    box(dim, name, (x, y_top - thick / 2, (z0 + z1) / 2), (width, thick, abs(z0 - z1)))


def ramp(dim, name, z0, y0, z1, y1, width=12.0, x=0.0, thick=1.0):
    """Sloped floor whose top surface runs from (z0, y0) to (z1, y1), going -Z."""
    run = abs(z1 - z0)
    drop = y0 - y1
    length = math.hypot(run, drop)
    theta = math.atan2(drop, run)
    alpha = -theta
    mid = ((z0 + z1) / 2, (y0 + y1) / 2)
    ny, nz = math.cos(theta), -math.sin(theta)
    center = (x, mid[1] - ny * thick / 2, mid[0] - nz * thick / 2)
    box(dim, name, center, (width, thick, length), rot_x=alpha)
    return math.degrees(theta)


def trig(kind, name, pos, size=(4, 3, 4), dim=-1):
    triggers.append((uniq(name), kind, pos, size, dim))


# ---- Section 0: start ------------------------------------------------------------------
slab(-1, "start_floor", 6, -40, 0.0)
# Side stairs (0.3 m risers) up to a ledge and back down, to feel the step-up.
for i in range(4):
    box(-1, "stair_up", (8.5, 0.15 * (i + 1), -8 - i * 0.6), (3, 0.3 * (i + 1), 0.6))
box(-1, "stair_ledge", (8.5, 0.6, -12.0), (3, 1.2, 3.8))
for i in range(3):  # and back down the far side
    box(-1, "stair_down", (8.5, 0.15 * (3 - i), -14.2 - i * 0.6), (3, 0.3 * (3 - i), 0.6))
slab(-1, "stair_side", 6, -40, 0.0, width=5, x=8.5)
box(-1, "side_wall", (11.5, 2, -17), (1, 4, 46))
box(-1, "side_wall_l", (-6.5, 1, -17), (1, 2, 46))
trig("checkpoint", "cp_start", (0, 0, 0), (6, 3, 6))

# ---- Section 1: first slide ramp (10 deg) ---------------------------------------------
drop1 = 35 * math.tan(math.radians(12))
ramp(-1, "ramp1", -40, 0.0, -75, -drop1)
y_a = -drop1

# ---- Section A: the gap, the Drift bridge, the island and the Still tower -------------
slab(1, "bridge_drift", -75, -95, y_a, width=6)
slab(-1, "island", -95, -128, y_a, width=18)
trig("checkpoint", "cp_island", (4, y_a, -100), (5, 3, 4))
# Still-only tower with stairs, key on top. Only visible (and solid) in Still.
tx, tz = -5.5, -118.0
for i in range(8):
    box(0, "tower_step", (tx + 3.0, y_a + 0.15 + 0.3 * i, tz + 4 - i * 0.8), (3, 0.3, 0.8))
box(0, "tower", (tx, y_a + 1.25, tz), (5, 2.5, 5))
trig("key", "key", (tx, y_a + 2.5, tz), (2, 2.5, 2), dim=0)

# ---- Section 2: 12 deg ramp off the island --------------------------------------------
drop2 = 25 * math.tan(math.radians(12))
ramp(-1, "ramp2", -128, y_a, -153, y_a - drop2, width=10)
y_b = y_a - drop2

# ---- Section B: the Drift chute (8 deg) with two gaps ---------------------------------
chute_len = 50.0
drop_b = chute_len * math.tan(math.radians(8))
segs = [(-153, -168), (-171, -186), (-189, -203)]  # two 3 m gaps
for (z0, z1) in segs:
    t0 = (z0 + 153) / -chute_len
    t1 = (z1 + 153) / -chute_len
    ramp(1, "chute", z0, y_b - drop_b * t0, z1, y_b - drop_b * t1, width=5)
y_c = y_b - drop_b * ((203 - 153) / chute_len)
# Low rails so you can read the chute's edges.
for side in (-1, 1):
    box(1, "chute_rail", (side * 2.75, y_c + drop_b / 2 + 0.3, -178), (0.3, 0.6, 50), rot_x=-math.radians(8))

# ---- Section C: steep ramp into the Still/Drift wall ----------------------------------
slab(-1, "plat_c", -203, -216, y_c, width=14)
trig("checkpoint", "cp_c", (0, y_c, -208), (6, 3, 4))
drop3 = 45 * math.tan(math.radians(17))
ramp(-1, "ramp3", -216, y_c, -261, y_c - drop3, width=14)
y_end = y_c - drop3
slab(-1, "runout", -261, -305, y_end, width=16)
for d in (0, 1):
    box(d, "wall", (0, y_end + 5, -271), (16, 10, 1))
# Redline secret right at the foot of the ramp.
trig("secret", "secret_redline", (0, y_end, -264), (3, 3, 3), dim=3)
trig("goal", "goal", (0, y_end, -297), (6, 6, 2))

# ---- Write the scene -------------------------------------------------------------------
def v3(t):
    return "Vector3(%s)" % ", ".join(f"{x:.4f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x) for x in t)


lines = [
    "[gd_scene load_steps=5 format=3]",
    "",
    '[ext_resource type="Script" path="res://scripts/level.gd" id="1_level"]',
    '[ext_resource type="Script" path="res://scripts/dims/dim_layer.gd" id="2_dl"]',
    '[ext_resource type="Script" path="res://scripts/trigger.gd" id="3_tr"]',
    '[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="4_pl"]',
    "",
    '[node name="TestLevel" type="Node3D"]',
    'script = ExtResource("1_level")',
    "kill_y = %.1f" % (y_end - 18),
    "",
]
layer_names = {-1: "Common", 0: "Still", 1: "Drift", 2: "Rush", 3: "Redline"}
for d, items in layers.items():
    ln = layer_names[d]
    lines += [f'[node name="{ln}" type="Node3D" parent="."]', 'script = ExtResource("2_dl")', f"dim = {d}", ""]
    for (n, c, s, rx, ry) in items:
        lines += [f'[node name="{n}" type="CSGBox3D" parent="{ln}"]', f"position = {v3(c)}"]
        if rx or ry:
            lines.append(f"rotation = {v3((rx, ry, 0.0))}")
        lines += [f"size = {v3(s)}", ""]
lines += ['[node name="Triggers" type="Node3D" parent="."]', ""]
for (n, kind, p, s, d) in triggers:
    lines += [
        f'[node name="{n}" type="Node3D" parent="Triggers"]',
        f"position = {v3(p)}",
        'script = ExtResource("3_tr")',
        f'kind = "{kind}"',
        f"size = {v3(s)}",
        f"dim = {d}",
        "",
    ]
lines += [
    '[node name="Spawn" type="Marker3D" parent="."]',
    "position = Vector3(0, 0.05, 2)",
    "",
    '[node name="Player" parent="." instance=ExtResource("4_pl")]',
    "position = Vector3(0, 0.05, 2)",
    "",
]
OUT.write_text("\n".join(lines))
print(f"wrote {OUT}  ({sum(len(v) for v in layers.values())} boxes, {len(triggers)} triggers)")
print(f"y: A {y_a:.2f}  B {y_b:.2f}  C {y_c:.2f}  end {y_end:.2f}")
