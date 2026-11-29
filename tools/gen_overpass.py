"""Generate levels/overpass.tscn: "Overpass", a route built for rule A (docs/SHIFT_REVIEW.md;
owner: "make the level, use of the mechanic has to be intentional"). Run: python3 tools/gen_overpass.py

Rule A: turning down is free at any speed and keeps your speed; turning up needs the band's
minimum speed; nothing shifts you up on its own; you see the bands above and below as ghosts.
So a band is a choice of which geometry you're in, earned by speed on the way up.

Design rules for every beat: no hint names a key (the ghost is the hint); every shift is in
view 2-3 s ahead at speed; shifting never costs speed; where possible a safe line and a faster
shifting line. Numbers: jump airtime on the flat 0.76 s, so a gap of w metres needs w / 0.76
m/s (7 m: 9.2, 9 m: 11.8, 10 m: 13.2). Full-flow run speed 15.1 m/s (Rush needs 13.5).

Going -Z:
  1 OVERPASS (z 5..-125). Three stacked lines over one road, all ending at the same deck:
    Still: the road, with vault boxes and a 3 m climb (slow, can't fail).
    Drift: a catwalk up a ramp over the left of the road, no obstacles (faster).
    Rush: rooftops above the catwalk with 10 m gaps only Rush speed clears (fastest).
    Falling off a higher line drops you to a lower one: you learn the layering without dying.
  2 HAND-OFFS (z -125..-205). A bridge in a higher band runs out over a chasm; the landing
    is a band lower. Run the bridge, jump, turn down in the air: you keep your speed, so the
    choice is "when", not "how fast". 2a Drift bridge to a Still pad; 2b Rush bridge to a
    Drift pad.
  3 BRAID (z -205..-290). A bridge made of overlapping pieces in different bands
    (Still, Drift, Rush, Drift, Still, Drift), 6 m overlaps. Read the ghosts ahead, turn at
    each overlap, never slow down.
  4 WALL BRAID (z -290..-340). A wall-run over a pit on a wall made of Drift, Rush, Drift
    pieces. Turn at each seam while running the wall (impossible under the old rules: you
    couldn't turn down at wall-run speed).
  5 POP STAIRS (z -340..-390). Out of a trench by phase pops: a Still block, a Drift block on
    top of it, a Rush block on top of that. You arrive in Drift: run into each ghost and turn
    into its band, down, up, up. Three pops, no stopping, onto the goal deck.
"""
import math
from scene_bits import NOTICE_EXT, notice_nodes
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "levels" / "overpass.tscn"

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
    rise = y1 - y0
    length = math.hypot(run, rise)
    theta = math.atan2(rise, run)
    ny, nz = math.cos(theta), math.sin(theta)
    mid = ((z0 + z1) / 2, (y0 + y1) / 2)
    box(dim, name, (x, mid[1] - ny * thick / 2, mid[0] - nz * thick / 2), (width, thick, length), rot_x=theta)


def trig(kind, name, pos, size=(10, 4, 3), dim=-1, message=""):
    triggers.append((uniq(name), kind, pos, size, dim, message))


S, D, R = 0, 1, 2

# ---- 1 OVERPASS -----------------------------------------------------------------------------------
slab(-1, "road", 8, -125, 0.0, width=14.0)
trig("hint", "hint_start", (0, 0, 3), (14, 4, 3), message="OVERPASS   ·   three lines, one road   ·   the faster you are, the higher you can go")
for z in (-18, -32):
    box(-1, "vault_box", (1.5, 0.4, z), (11, 0.8, 0.6))
box(-1, "climb_wall", (1.5, 1.5, -60.5), (11, 3.0, 1.0))
slab(-1, "climb_deck", -60, -82, 3.0, width=11.0, x=1.5, thick=3.0)
# Drift: ramp up off the road on the left, a catwalk at 4 m to the end of the road.
ramp(D, "drift_ramp", -14, 0.0, -30, 3.92, width=4.0, x=-5.0)  # you can turn up ~1.2 s in
slab(D, "catwalk", -29, -94, 4.0, width=4.0, x=-5.0, thick=0.5)
# The catwalk drops you back to the road before two barriers across it; only the Rush line
# clears them. (With speed capped on the flat, a higher line only wins if the lower ones cost.)
for z in (-103, -113):
    box(-1, "barrier", (0, 0.65, z), (14, 1.3, 0.6))
# Rush: a ramp off the catwalk to rooftops at 7.5 m with 10 m gaps.
# From a standing start, flow is full (15.1 m/s) about 70 m in; Rush needs 13.5 and holding it
# needs margin (a Rush line you only just qualify for collapses on the first stumble). So the
# Rush piece starts there: a flat run-on laid over the catwalk (turn up anywhere along it and
# you keep a floor), a ramp up, two roofs with a 9 m gap, then a ramp back down to the road:
# the height comes back as speed, so you leave the Overpass fastest.
slab(R, "rush_runon", -60, -72, 4.0, width=4.0, x=-5.0, thick=0.5)
# The ramp tops out a touch under the roof, which starts a metre early: a box ramp meeting a slab
# leaves a lip at the seam that stops you dead; this way you step up onto the roof instead.
ramp(R, "rush_ramp", -72, 4.0, -82, 7.42, width=4.0, x=-5.0)
slab(R, "roof", -81, -92, 7.5, width=4.0, x=-5.0, thick=0.6)
slab(R, "roof", -101, -104, 7.5, width=4.0, x=-5.0, thick=0.6)
ramp(R, "rush_descent", -104, 7.5, -119, 0.0, width=4.0, x=-5.0)
trig("checkpoint", "cp_overpass", (0, 0, -121), (14, 3, 3))

# ---- 2 HAND-OFFS ----------------------------------------------------------------------------------
trig("hint", "hint_handoff", (0, 0, -123), (14, 4, 3), message="HAND-OFF   ·   turning down keeps your speed")
slab(D, "bridge_a", -125, -132, 0.0, width=6.0)          # Drift bridge over the chasm
slab(S, "pad_a", -139, -152, 0.0, width=8.0)             # 7 m gap, Still landing
slab(-1, "deck_a", -152, -165, 0.0)
trig("checkpoint", "cp_handoff_a", (0, 0, -160), (10, 3, 3))
slab(R, "bridge_b", -165, -173, 0.0, width=6.0)          # Rush bridge
slab(D, "pad_b", -182, -195, 0.0, width=8.0)             # 9 m gap, Drift landing
slab(-1, "deck_b", -195, -205, 0.0)
trig("checkpoint", "cp_handoff_b", (0, 0, -200), (10, 3, 3))

# ---- 3 BRAID ---------------------------------------------------------------------------------------
trig("hint", "hint_braid", (0, 0, -203), (10, 4, 3), message="BRAID   ·   read the ghosts")
braid = [(S, -205, -221), (D, -215, -235), (R, -229, -249), (D, -243, -257), (S, -251, -265), (D, -259, -277)]
for (d, z0, z1) in braid:
    slab(d, "braid", z0, z1, 0.0, width=5.0)
slab(-1, "deck_braid", -277, -292, 0.0)
trig("checkpoint", "cp_braid", (0, 0, -286), (10, 3, 3))

# ---- 4 WALL BRAID ----------------------------------------------------------------------------------
trig("hint", "hint_wall", (0, 0, -289), (10, 4, 3), message="WALL BRAID   ·   the wall changes under your feet")
wall_x = 4.5
# The first piece starts alongside the deck, so you're already beside it when you jump.
for (d, z0, z1) in ((D, -282, -304), (R, -300, -314), (D, -310, -326)):
    box(d, "braid_wall", (wall_x, 1.0, (z0 + z1) / 2), (1.0, 10.0, abs(z0 - z1)))
slab(-1, "deck_wall", -326, -345, 0.0)
trig("checkpoint", "cp_wall", (0, 0, -338), (10, 3, 3))

# ---- 5 POP STAIRS ----------------------------------------------------------------------------------
trig("hint", "hint_pop", (0, 0, -342), (10, 4, 3), message="POP STAIRS   ·   inside a ghost, turn into its band: it throws you on top")
slab(-1, "trench", -345, -392, 0.0)
for x in (-5.5, 5.5):
    box(-1, "trench_side", (x, 5.0, -368.5), (1.0, 10.0, 47.0))
pops = [(S, -352, -362, 0.0), (D, -358, -368, 2.4), (R, -364, -374, 4.8)]  # down, up, up
for (d, z0, z1, y0) in pops:
    box(d, "pop_block", (0, y0 + 1.2, (z0 + z1) / 2), (10.0, 2.4, abs(z0 - z1)))
box(-1, "trench_end", (0, 3.6, -374.5), (10.0, 7.2, 1.0))
slab(-1, "goal_deck", -374, -392, 7.2, thick=1.0)
trig("goal", "goal", (0, 7.2, -386), (6, 6, 2))
kill_y = -20.0

# ---- Write the scene --------------------------------------------------------------------------------
def v3(t):
    return "Vector3(%s)" % ", ".join(f"{x:.4f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x) for x in t)


lines = [
    "[gd_scene load_steps=5 format=3]", "",
    '[ext_resource type="Script" path="res://scripts/level.gd" id="1_level"]',
    '[ext_resource type="Script" path="res://scripts/dims/dim_layer.gd" id="2_dl"]',
    '[ext_resource type="Script" path="res://scripts/trigger.gd" id="3_tr"]',
    '[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="4_pl"]', NOTICE_EXT, "",
    '[node name="Overpass" type="Node3D"]', 'script = ExtResource("1_level")', "kill_y = %.1f" % kill_y,
    'look = "city"', "",  # the shipping look (docs/DESIGN_SYSTEM.md 7)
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
    lines += [f'[node name="{n}" type="Node3D" parent="Triggers"]', f"position = {v3(p)}", 'script = ExtResource("3_tr")',
              f'kind = "{kind}"', f"size = {v3(s)}", f"dim = {d}"]
    if msg:
        lines.append(f'message = "{msg}"')
    lines.append("")
lines += notice_nodes([])  # owner, 2026-11-14: no recall signs
lines += ['[node name="Spawn" type="Marker3D" parent="."]', "position = Vector3(0, 0.05, 5)", "",
          '[node name="Player" parent="." instance=ExtResource("4_pl")]', "position = Vector3(0, 0.05, 5)", ""]
OUT.write_text("\n".join(lines))
print(f"wrote {OUT}  ({sum(len(v) for v in layers.values())} boxes, {len(triggers)} triggers)")
