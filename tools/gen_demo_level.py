"""Generate levels/demo_level.tscn: "Rooftop Run", the demo level (owner: "make me a fun demo
level"). One run, about a minute and a half, each section showing off one thing and the end
putting them together. Run: python3 tools/gen_demo_level.py

Going -Z. Sections (floor heights in brackets):
  A  start deck [0]: run, vault two low boxes
  B  a 3 m wall: hold space to climb, tap again near the top to pop over; upper deck [3]
  C  a 12 m gap with a wall alongside on the right: wall-run across, land on the far deck [3]
  D  a 12 deg ramp: slide down into Drift speed, cross a Drift-and-up bridge to the island [-4.44]
  E  a wall-run chain: right wall over a gap, a pad, left wall over a gap [-4.44]
  F  a 55 m, 17 deg ramp: slide into Rush, through a wall that only exists in Still and Drift,
     to the goal. A Redline-only secret hangs at the foot of the ramp.
Checkpoints sit on common floor after each hard part. Hints pop up as you reach each section.
"""
import math
from scene_bits import NOTICE_EXT, notice_nodes
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "levels" / "demo_level.tscn"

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


def box(dim, name, center, size, rot_x=0.0):
    layers[dim].append((uniq(name), center, size, rot_x))


def slab(dim, name, z0, z1, y_top, width=10.0, x=0.0, thick=1.0):
    box(dim, name, (x, y_top - thick / 2, (z0 + z1) / 2), (width, thick, abs(z0 - z1)))


def ramp(dim, name, z0, y0, z1, y1, width=10.0, x=0.0, thick=1.0):
    run = abs(z1 - z0)
    drop = y0 - y1
    length = math.hypot(run, drop)
    theta = math.atan2(drop, run)
    ny, nz = math.cos(theta), -math.sin(theta)
    mid = ((z0 + z1) / 2, (y0 + y1) / 2)
    box(dim, name, (x, mid[1] - ny * thick / 2, mid[0] - nz * thick / 2), (width, thick, length), rot_x=-theta)


def trig(kind, name, pos, size=(10, 4, 3), dim=-1, message=""):
    triggers.append((uniq(name), kind, pos, size, dim, message))


# ---- A: start deck, two vault boxes --------------------------------------------------------
slab(-1, "start_deck", 8, -31, 0.0)
for z in (-10, -18):
    box(-1, "vault_box", (0, 0.4, z), (8, 0.8, 0.6))
trig("hint", "hint_start", (0, 0, 2), message="ROOFTOP RUN   ·   WASD run, SPACE jump   ·   run at low boxes to vault them")

# ---- B: the climb wall, upper deck ----------------------------------------------------------
box(-1, "climb_wall", (0, 1.5, -31.5), (10, 3.0, 1.0))
trig("hint", "hint_climb", (0, 0, -24), message="HOLD SPACE at a wall to climb it   ·   tap SPACE near the top to pop over")
slab(-1, "upper_deck", -31, -48, 3.0)
trig("checkpoint", "cp_upper", (0, 3.0, -38), (8, 3, 3))

# ---- C: wall-run across a gap ---------------------------------------------------------------
box(-1, "run_wall", (5.0, 2.0, -54.0), (1.0, 8.0, 22.0))
trig("hint", "hint_wallrun", (0, 3.0, -43), message="JUMP alongside the wall to WALL-RUN across   ·   SPACE to jump off it")
slab(-1, "far_deck", -60, -71, 3.0)
trig("checkpoint", "cp_far", (0, 3.0, -66), (8, 3, 3))

# ---- D: slide into Drift, the Drift-only bridge ------------------------------------------------
drop_d = 35 * math.tan(math.radians(12))
y_d = 3.0 - drop_d
ramp(-1, "slide_ramp", -71, 3.0, -106, y_d)
trig("hint", "hint_drift", (0, 3.0, -69), message="CROUCH to slide downhill   ·   past 10 m/s the watch bleeds: turn UP (E) into DRIFT   ·   the bridge is only there in Drift or faster")
# The bridge is there in Drift and in Rush: at full flow the slide carries you past Drift, and a
# bridge that vanished under a player doing what the hint says would be a cheap death.
for d in (1, 2):
    slab(d, "drift_bridge", -106, -118, y_d, width=6.0)
slab(-1, "island", -118, -136, y_d)
trig("checkpoint", "cp_island", (0, y_d, -126), (8, 3, 3))

# ---- E: a wall-run chain: right wall over a gap, a pad, left wall over a gap ----------------------
# Walls start alongside the floor before each gap, so you're already beside them (not facing
# their end) when you jump.
box(-1, "chain_wall_r", (5.0, y_d + 2.0, -140.0), (1.0, 8.0, 24.0))
slab(-1, "chain_pad", -148, -158, y_d)
box(-1, "chain_wall_l", (-5.0, y_d + 2.0, -161.5), (1.0, 8.0, 21.0))
trig("hint", "hint_walls", (0, y_d, -131), message="WALL-RUN the right wall to the pad, then the LEFT wall to the deck")
slab(-1, "walls_deck", -170, -180, y_d)
trig("checkpoint", "cp_walls", (0, y_d, -175), (8, 3, 3))

# ---- F: the long ramp into Rush, the wall that isn't there in Rush, the goal --------------------
ramp_len = 55.0
drop_f = ramp_len * math.tan(math.radians(17))
ramp(-1, "rush_ramp", -180, y_d, -180 - ramp_len, y_d - drop_f, width=14.0)
y_f = y_d - drop_f
trig("hint", "hint_rush", (0, y_d, -178), message="SLIDE the long ramp   ·   bleeding again? turn UP into RUSH   ·   the wall ahead isn't there in Rush   ·   Q turns down any time")
slab(-1, "runout", -180 - ramp_len, -300, y_f, width=16.0)
for d in (0, 1):
    box(d, "phase_wall", (0, y_f + 5.0, -247.0), (16, 10, 1))
trig("secret", "secret_redline", (0, y_f, -238), (3, 3, 3), dim=3)
trig("goal", "goal", (0, y_f, -290), (6, 6, 2))
kill_y = y_f - 18.0

# ---- Write the scene ------------------------------------------------------------------------------
def v3(t):
    return "Vector3(%s)" % ", ".join(f"{x:.4f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x) for x in t)


lines = [
    "[gd_scene load_steps=5 format=3]",
    "",
    '[ext_resource type="Script" path="res://scripts/level.gd" id="1_level"]',
    '[ext_resource type="Script" path="res://scripts/dims/dim_layer.gd" id="2_dl"]',
    '[ext_resource type="Script" path="res://scripts/trigger.gd" id="3_tr"]',
    '[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="4_pl"]', NOTICE_EXT,
    "",
    '[node name="DemoLevel" type="Node3D"]',
    'script = ExtResource("1_level")',
    "kill_y = %.1f" % kill_y,
    'look = "city"',  # the shipping look (docs/DESIGN_SYSTEM.md 7)
    'story = "res://data/story/route1.json"',
    "",
]
layer_names = {-1: "Common", 0: "Still", 1: "Drift", 2: "Rush", 3: "Redline"}
for d, items in layers.items():
    ln = layer_names[d]
    lines += [f'[node name="{ln}" type="Node3D" parent="."]', 'script = ExtResource("2_dl")', f"dim = {d}", ""]
    for (n, c, s, rx) in items:
        lines += [f'[node name="{n}" type="CSGBox3D" parent="{ln}"]', f"position = {v3(c)}"]
        if rx:
            lines.append(f"rotation = {v3((rx, 0.0, 0.0))}")
        lines += [f"size = {v3(s)}", ""]
lines += ['[node name="Triggers" type="Node3D" parent="."]', ""]
for (n, kind, p, s, d, msg) in triggers:
    lines += [
        f'[node name="{n}" type="Node3D" parent="Triggers"]',
        f"position = {v3(p)}",
        'script = ExtResource("3_tr")',
        f'kind = "{kind}"',
        f"size = {v3(s)}",
        f"dim = {d}",
    ]
    if msg:
        lines.append(f'message = "{msg}"')
    lines.append("")
lines += [
    '[node name="Spawn" type="Marker3D" parent="."]',
    "position = Vector3(0, 0.05, 5)",
    "",
    '[node name="Player" parent="." instance=ExtResource("4_pl")]',
    "position = Vector3(0, 0.05, 5)",
    "",
]
lines += notice_nodes([])  # owner, 2026-11-14: no recall signs
OUT.write_text("\n".join(lines))
print(f"wrote {OUT}  ({sum(len(v) for v in layers.values())} boxes, {len(triggers)} triggers)")
print(f"y: deck 3.0  island {y_d:.2f}  runout {y_f:.2f}  kill {kill_y:.1f}")
