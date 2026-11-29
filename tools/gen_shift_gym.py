"""Generate levels/shift_gym.tscn: "Shift Gym", one room per shift idea from docs/SHIFT_DESIGN.md
(owner: "I feel like we're losing the shift mechanic ... do it"). A test level for feel, not a
final route. Run: python3 tools/gen_shift_gym.py

The level turns on flow_band_cap: flow fills your band but never takes you past it, so the
bezel is your gearbox (shift up to go faster). Going -Z:
  A  Gearbox      a long runway; a wall at the end that only exists in Still and Drift.
                  Turn up twice as your speed allows and you're in Rush when you reach it.
  B  Brake        a Still-only bridge. You arrive in Rush: let go to slow, turn down twice.
  C  Mid-air      a Drift-only landing over a short gap (turn up), then a drop to a Still-only
                  landing (brake in the air with S, turn down before you land).
  D  Tempo lane   gates timed for Drift's pace from the start line: hold Drift and they open
                  as you reach them; in Still they've shut again; in Rush they're solid.
  E  Phase pop    a 7 m wall with a Drift-only block at its foot. Run into the block in Still,
                  turn up inside it: it throws you up; hold SPACE to climb the rest.
"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "levels" / "shift_gym.tscn"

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


def box(dim, name, center, size):
    layers[dim].append((uniq(name), center, size))


def slab(dim, name, z0, z1, y_top, width=10.0, x=0.0, thick=1.0):
    box(dim, name, (x, y_top - thick / 2, (z0 + z1) / 2), (width, thick, abs(z0 - z1)))


def trig(kind, name, pos, size=(10, 4, 3), dim=-1, message=""):
    triggers.append((uniq(name), kind, pos, size, dim, message))


def side_walls(z0, z1, y, h=6.0, half=5.5):
    for x in (-half, half):
        box(-1, "side", (x, y + h / 2, (z0 + z1) / 2), (1.0, h, abs(z0 - z1)))


# ---- A: Gearbox -------------------------------------------------------------------------------
slab(-1, "runway", 8, -112, 0.0)
trig("hint", "hint_gears", (0, 0, 3), message="SHIFT GYM   ·   flow fills your band but never past it   ·   turn the bezel UP (E) to go faster")
trig("hint", "hint_gears2", (0, 0, -30), message="E again once you're near the top of Drift   ·   the wall ahead is only there in Still and Drift")
for d in (0, 1):
    box(d, "gear_wall", (0, 3.0, -72.0), (10, 6, 1))
trig("checkpoint", "cp_gears", (0, 0, -80), (8, 3, 3))

# ---- B: Brake to enter ------------------------------------------------------------------------
trig("hint", "hint_brake", (0, 0, -84), message="STILL-ONLY BRIDGE   ·   you can only turn down when you're slow enough   ·   let go of W, then Q, Q")
slab(0, "still_bridge", -112, -124, 0.0, width=6.0)
slab(-1, "brake_deck", -124, -146, 0.0)
trig("checkpoint", "cp_brake", (0, 0, -132), (8, 3, 3))

# ---- C: Mid-air shifts --------------------------------------------------------------------------
trig("hint", "hint_air", (0, 0, -136), message="DRIFT-ONLY LANDING   ·   turn up (E) before you land on it")
slab(1, "drift_landing", -152, -164, 0.0)
slab(-1, "air_deck", -164, -176, 0.0)
y_c = -4.0
trig("hint", "hint_air2", (0, 0, -166), message="DROP TO A STILL-ONLY LANDING   ·   hold S in the air to brake, Q before you land")
slab(0, "still_landing", -181, -197, y_c)
slab(-1, "low_deck", -197, -236, y_c)
trig("checkpoint", "cp_air", (0, y_c, -202), (8, 3, 3))

# ---- D: Tempo lane --------------------------------------------------------------------------------
trig("hint", "hint_lane", (0, y_c, -205), message="TEMPO LANE   ·   the gates are timed for DRIFT from the white line   ·   too slow and they've shut, Rush can't pass")
lane_start = -236.0
gates = [lane_start - d for d in (6.0, 19.0, 32.0, 45.0, 58.0)]
lane_end = lane_start - 64.0
slab(-1, "lane_floor", lane_start, lane_end, y_c)
box(-1, "start_line", (0, y_c + 0.02, lane_start), (10, 0.04, 0.3))
side_walls(lane_start, lane_end, y_c)
for g in gates:
    for d in (2, 3):
        box(d, "lane_gate", (0, y_c + 3.0, g), (10, 6, 0.4))  # licence: Drift. Rush can't pass.
trig("checkpoint", "cp_lane", (0, y_c, lane_end - 4), (8, 3, 3))

# ---- E: Phase pop ----------------------------------------------------------------------------------
pop_wall_z = lane_end - 34.0
slab(-1, "pop_deck", lane_end, pop_wall_z, y_c)
trig("hint", "hint_pop", (0, y_c, lane_end - 8), message="PHASE POP   ·   in STILL, run into the Drift block and turn up (E) inside it   ·   it throws you up: hold SPACE to climb")
wall_h = 7.0
box(-1, "pop_wall", (0, y_c + wall_h / 2, pop_wall_z - 0.5), (10, wall_h, 1.0))
box(1, "pop_block", (0, y_c + 1.2, pop_wall_z + 1.5), (10, 2.4, 3.0))
side_walls(lane_end, pop_wall_z, y_c, h=wall_h)
slab(-1, "top_deck", pop_wall_z, pop_wall_z - 16, y_c + wall_h)
trig("goal", "goal", (0, y_c + wall_h, pop_wall_z - 10), (6, 6, 2))
kill_y = y_c - 20.0

# ---- Write the scene ------------------------------------------------------------------------------
def v3(t):
    return "Vector3(%s)" % ", ".join(f"{x:.4f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x) for x in t)


lines = [
    "[gd_scene load_steps=6 format=3]",
    "",
    '[ext_resource type="Script" path="res://scripts/level.gd" id="1_level"]',
    '[ext_resource type="Script" path="res://scripts/dims/dim_layer.gd" id="2_dl"]',
    '[ext_resource type="Script" path="res://scripts/trigger.gd" id="3_tr"]',
    '[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="4_pl"]',
    '[ext_resource type="Script" path="res://scripts/gates/tempo_lane.gd" id="5_tl"]',
    "",
    '[node name="ShiftGym" type="Node3D"]',
    'script = ExtResource("1_level")',
    "kill_y = %.1f" % kill_y,
    'look = "city"',  # the shipping look (docs/DESIGN_SYSTEM.md 7)
    "",
]
layer_names = {-1: "Common", 0: "Still", 1: "Drift", 2: "Rush", 3: "Redline"}
for d, items in layers.items():
    ln = layer_names[d]
    lines += [f'[node name="{ln}" type="Node3D" parent="."]', 'script = ExtResource("2_dl")', f"dim = {d}", ""]
    for (n, c, s) in items:
        lines += [f'[node name="{n}" type="CSGBox3D" parent="{ln}"]', f"position = {v3(c)}", f"size = {v3(s)}", ""]
lines += ['[node name="Triggers" type="Node3D" parent="."]', ""]
for (n, kind, p, s, d, msg) in triggers:
    lines += [f'[node name="{n}" type="Node3D" parent="Triggers"]', f"position = {v3(p)}", 'script = ExtResource("3_tr")',
              f'kind = "{kind}"', f"size = {v3(s)}", f"dim = {d}"]
    if msg:
        lines.append(f'message = "{msg}"')
    lines.append("")
lines += [
    '[node name="TempoLane" type="Node3D" parent="."]',
    'script = ExtResource("5_tl")',
    f"start_z = {lane_start}",
    "gates_z = PackedFloat32Array(%s)" % ", ".join(str(g) for g in gates),
    f"floor_y = {y_c}",
    "",
    '[node name="Spawn" type="Marker3D" parent="."]',
    "position = Vector3(0, 0.05, 5)",
    "",
    '[node name="Player" parent="." instance=ExtResource("4_pl")]',
    "position = Vector3(0, 0.05, 5)",
    "flow_band_cap = true",
    "",
]
OUT.write_text("\n".join(lines))
print(f"wrote {OUT}  ({sum(len(v) for v in layers.values())} boxes, {len(triggers)} triggers)  lane {lane_start}..{lane_end}  pop wall z {pop_wall_z}")
