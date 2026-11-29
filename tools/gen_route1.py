"""Generate levels/route1.tscn: Route 1, "Rooftop Run" (docs/STORY.md; owner: "build the first
thematic level"). The last delivery across the night rooftops toward the Cadence tower; the
recall comes in on the way; you run past Depot 9 instead of stopping; the first bezel turn is a
Drift lane over a street, and Wren breaks in. Ends at the subway mouth where route 2 starts.
Run: python3 tools/gen_route1.py

Why it's laid out like this (the owner asked; see DECISIONS.md 2026-11-14):
  - Teach one thing at a time, then combine: plain parkour first (you need it to earn speed),
    the first shift is required (the lesson), then optional choices: two lines, a mid-air
    down-shift, a Rush shortcut. Never ask the player to brake.
  - Story beats sit where the play gives them meaning: the recall billboard over the wall-run,
    Depot 9's open door on the route, Wren's first words on your first licence break.
  - The Cadence tower is on the skyline straight ahead the whole way.
Proven numbers reused from the demo (tests/demo_level_test.gd): 3 m climb wall, a 12 m wall-run
gap beside a 22 m wall, a 35 m 12-degree slide into Drift, a 12 m Drift bridge, a 55 m 17-degree
hill into Rush. Jump airtime 0.76 s on the flat: a 7 m gap needs ~9.2 m/s.

Going -Z (floor y in brackets):
  1  Dispatch roof [0]        z 8..-34   vault two AC boxes, a 4 m gap
  2  Climb [0 -> 3]           z -34.5    a 3 m wall
  3  Wall-run gap [3]         z -50..-62 the wall on the right; the recall billboard ahead
  4  Rooftops [3 -> 1.5]      z -62..-108 vault, a 5 m gap down to a lower roof
  5  Depot 9 [1.5]            z -108..-150 the depot on the left, door open, still Pacers inside
  6  First Drift lane         z -160..-207 a 12-degree slide, then a Drift bridge over the street
  7  Two lines [y_d]          z -207..-262 Still: the street, a box, a 3 m climb. Drift: a catwalk
  8  Hand-off                 z -262..-283 a 7 m chasm; the far pad is Still: from the catwalk,
                              jump and turn down in the air. Miss it and you drop to the street
                              and climb out (slower, never fatal).
  9  The hill                 z -300..-420 slide into Rush; a wall that isn't there in Rush cuts
                              straight through (or go round by the door); Redline secret.
  10 Sublevel drop            z -405..-420 the subway mouth: goal
"""
import math
from scene_bits import NOTICE_EXT, notice_nodes
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "levels" / "route1.tscn"
layers = {-1: [], 0: [], 1: [], 2: [], 3: []}
triggers = []
deco = []
cables = []
pipes = []
names = set()
S, D, R, X = 0, 1, 2, 3


def uniq(n):
    base, i = n, 2
    while n in names:
        n = f"{base}_{i}"
        i += 1
    names.add(n)
    return n


def box(dim, name, center, size, rot_x=0.0):
    layers[dim].append((uniq(name), center, size, rot_x))


def slab(dim, name, z0, z1, y_top, width=12.0, x=0.0, thick=1.0):
    box(dim, name, (x, y_top - thick / 2, (z0 + z1) / 2), (width, thick, abs(z0 - z1)))


def ramp_down(dim, name, z0, y0, z1, y1, width=12.0, x=0.0, thick=1.0):
    run = abs(z1 - z0); drop = y0 - y1
    length = math.hypot(run, drop); theta = math.atan2(drop, run)
    ny, nz = math.cos(theta), -math.sin(theta)
    box(dim, name, (x, (y0 + y1) / 2 - ny * thick / 2, (z0 + z1) / 2 - nz * thick / 2), (width, thick, length), rot_x=-theta)


def ramp_up(dim, name, z0, y0, z1, y1, width=4.0, x=0.0, thick=1.0):
    run = abs(z1 - z0); rise = y1 - y0
    length = math.hypot(run, rise); theta = math.atan2(rise, run)
    ny, nz = math.cos(theta), math.sin(theta)
    box(dim, name, (x, (y0 + y1) / 2 - ny * thick / 2, (z0 + z1) / 2 - nz * thick / 2), (width, thick, length), rot_x=theta)


def trig(kind, name, pos, size=(12, 4, 3), dim=-1, message="", aim=None):
    triggers.append((uniq(name), kind, pos, size, dim, message, aim))


def solid(pos, size, rot=(0, 0, 0)):
    deco.append(("solid", pos, size, (1, 1, 1), rot, 0, "", False))


def hazard(pos, size):
    deco.append(("hazard", pos, size, (1, 1, 0), (0, 0, 0), 0, "", False))


def lamp(pos, size, color=(0.9, 0.92, 1.0), light=0.0):
    deco.append(("lamp", pos, size, color, (0, 0, 0), light, "", False))


def shaft(top, r0, length, r1, color=(0.85, 0.9, 1.0), strength=0.3, rot=(0, 0, 0)):
    deco.append(("shaft", top, (r0, length, r1), color, rot, strength, "", False))


def core(pos, r, color):
    deco.append(("core", pos, (r, 0, 0), color, (0, 0, 0), 0, "", False))


def prop(name, pos, rot_y=0.0, scale=1.0, collide=False):
    deco.append(("prop", pos, (scale, 0, 0), (1, 1, 1), (0, rot_y, 0), 0, name, collide))


def cable(a, b, sag=None, r=0.03, n=1, spread=(0, 0.35, 0)):
    cables.append((a, b, sag if sag is not None else math.dist(a, b) * 0.06, r, n, spread))


def pipe(pts, r=0.15, color=(0.3, 0.32, 0.36), brackets=2.0):
    pipes.append((pts, r, color, brackets))


def ribs(x_face, side, z0, z1, top, step=4.0, drop=40.0):
    z = z0
    while z > z1:
        solid((x_face + side * 0.25, top - drop / 2 - 0.4, z), (0.5, drop, 0.7))
        z -= step


# ---- 0 Depot 4: the escape (intro) ---------------------------------------------------------------
# You start inside, among rows of still Pacers. Wren cuts your limiter and the shutter rolls up
# (level.gd plays the "intro" lines; a retry skips it with the shutter open). The run timer starts
# at the door.
slab(-1, "dispatch_roof", 28, -22, 0.0, thick=40.0)
box(-1, "d4_back", (0, 2.75, 27.75), (12.5, 5.5, 0.5))
for x in (-6.25, 6.25):
    box(-1, "d4_side", (x, 2.75, 18.0), (0.5, 5.5, 20.0))
box(-1, "d4_roof", (0, 5.75, 18.0), (13.0, 0.5, 20.5))
box(-1, "d4_front", (-4.6, 2.75, 8.25), (3.3, 5.5, 0.5))
box(-1, "d4_front", (4.6, 2.75, 8.25), (3.3, 5.5, 0.5))
box(-1, "d4_lintel", (0, 5.0, 8.25), (6.0, 1.0, 0.5))
trig("start", "start_line", (0, 0, 7.4), (6, 5, 1))
beacons = [((-5.7, 3.6, 10.0), False), ((5.7, 3.6, 10.0), False), ((0, 5.55, 7.9), True), ((-14.0, 7.55, -116.0), False)]
drones = [(46.0, 32.0, 10.0, 0.0), (60.0, 38.0, -14.0, 2.1)]  # high and far: hunting from the sky

# ---- 1 Dispatch roof [0] -------------------------------------------------------------------------
slab(-1, "dispatch_roof_b", -26, -34, 0.0, thick=40.0)
for z in (-9, -16):
    box(-1, "ac_box", (0, 0.4, z), (8, 0.8, 0.6))
trig("hint", "hint_start", (0, 0, 3))
# Dispatch's onboarding tips (data/tips.json): each fires once, just before its move.
# Each freezes the game just before its move (scripts/ui/tutorial.gd); the key that resumes is
# the move, so they sit where pressing it works. aim: what the arrow points at.
trig("hint", "tip_vault", (0, 0, -6.0), (12, 4, 1.2), aim=(0, 0.8, -9))
trig("hint", "tip_jump", (0, 0, -20.6), (12, 4, 1.0), aim=(0, -0.5, -24))
trig("hint", "tip_climb", (0, 0, -31.8), (12, 4, 1.0), aim=(0, 2.6, -34))
trig("hint", "tip_wallrun", (0, 3.0, -44.6), (12, 4, 1.0), aim=(5.0, 4.5, -53))
trig("hint", "tip_bands", (0, 1.5, -151.0), (12, 4, 1.0), aim=(0, -5.4, -201))  # the Drift lane ahead
trig("hint", "tip_slide", (0, 1.5, -159.0), (12, 4, 1.0), aim=(0, -1.5, -176))
trig("hint", "tip_shift_down", (-4.5, -2.44, -262.6), (8, 6, 1.2), aim=(-4.0, -2.9, -275))
prop("water_tank", (-4.3, 0, 4.5))
prop("antenna_mast", (4.8, 0, 5.5))
prop("hvac_unit", (-4.6, 0, -9.0), rot_y=90, collide=True)
prop("hvac_unit", (4.6, 0, -16.0), rot_y=-90, collide=True)
prop("sat_dish", (4.6, 0, -2.0), rot_y=30)
prop("vent_stack", (-4.8, 0, -30.0), rot_y=90)
hazard((0, 0.03, -21.8), (12, 0.06, 0.4))
for x in (-6.0, 6.0):
    ribs(x, 1 if x > 0 else -1, 6, -34, 0.0)

# ---- 2 Climb [0 -> 3] ----------------------------------------------------------------------------
box(-1, "climb_wall", (0, 1.5, -34.5), (12, 3.0, 1.0))
trig("hint", "hint_climb", (0, 0, -27))
slab(-1, "upper_roof", -34, -50, 3.0, thick=40.0)
trig("checkpoint", "cp_upper", (0, 3.0, -42), (10, 3, 3))
prop("generator", (-4.4, 3.0, -44.0), rot_y=90, collide=True)
pipe([(-5.6, 4.2, -35.5), (-5.6, 4.2, -49.5)], 0.18, (0.32, 0.34, 0.4))

# ---- 3 Wall-run gap [3] --------------------------------------------------------------------------
box(-1, "run_wall", (5.5, 2.0, -55.0), (1.0, 8.0, 26.0))  # starts alongside the roof, before the jump
trig("hint", "hint_wallrun", (0, 3.0, -45))
slab(-1, "far_roof", -62, -84, 3.0, thick=40.0)
trig("checkpoint", "cp_wallrun", (0, 3.0, -70), (10, 3, 3))
# (Owner: the giant recall billboard on a blank block was out of place; it also hid the tower
# from the first roof. The recall is announced on the watch; notices stay paper-sized on walls.)
box(-1, "vault_rail", (0, 3.4, -77.0), (8, 0.8, 0.6))
prop("utility_pole", (-5.4, 3.0, -64.0))
prop("utility_pole", (-5.4, 3.0, -83.0))
for (ax, ay) in [(-1.2, 9.52), (-0.45, 9.52), (0.45, 9.52), (1.2, 9.52)]:
    cable((-5.4 + ax, 3.0 + ay, -64.0), (-5.4 + ax, 3.0 + ay, -83.0), r=0.025)

# ---- 4 Rooftops [3 -> 1.5], 5 Depot 9 [1.5] -------------------------------------------------------
# A 5 m gap down to a wide lower roof. Depot 9 stands on its left half, door facing the route.
roof_x, roof_w = -7.5, 27.0      # x -21..6
slab(-1, "depot_roof", -89, -160, 1.5, width=roof_w, x=roof_x, thick=40.0)
hazard((0, 1.53, -89.2), (12, 0.06, 0.4))
trig("checkpoint", "cp_far", (0, 1.5, -100), (10, 3, 3))  # Dispatch: "your nearest depot is Depot 9"
# Depot walls (interior x -19..-9, z -112..-128, 5 m high). The door faces +z: you see it open,
# with the still Pacers inside, as you run in (and the moon lights its front).
dy = 1.5
box(-1, "depot_back", (-14.0, dy + 2.75, -128.25), (10.5, 5.5, 0.5))
box(-1, "depot_side_a", (-19.25, dy + 2.75, -120.0), (0.5, 5.5, 17.0))
box(-1, "depot_side_b", (-8.75, dy + 2.75, -120.0), (0.5, 5.5, 17.0))
box(-1, "depot_roof_slab", (-14.0, dy + 5.75, -120.0), (11.0, 0.5, 17.0))
box(-1, "depot_front_a", (-17.6, dy + 2.75, -111.75), (3.3, 5.5, 0.5))
box(-1, "depot_front_b", (-10.4, dy + 2.75, -111.75), (3.3, 5.5, 0.5))
box(-1, "depot_lintel", (-14.0, dy + 4.75, -111.75), (4.0, 1.5, 0.5))
lamp((-14.0, dy + 4.0, -111.45), (3.6, 0.1, 0.08), (0.75, 0.85, 1.0), light=1.0)
for z in (-104, -132, -146):
    prop("hvac_unit", (4.6, 1.5, z), rot_y=-90, collide=True)
box(-1, "vault_box2", (0, 1.9, -140.0), (8, 0.8, 0.6))
prop("water_tank", (-16.0, 1.5, -142.0))
prop("antenna_mast", (-16.0, dy + 6.0, -124.0))
ribs(6.0, 1, -89, -160, 1.5)

# ---- 6 First Drift lane ----------------------------------------------------------------------------
y_d = 1.5 - 35 * math.tan(math.radians(12))
ramp_down(-1, "slide_ramp", -160, 1.5, -195, y_d)
trig("hint", "hint_drift", (0, 1.5, -157))   # Dispatch: you are not licensed for Drift
# The bridge is there in Drift and in Rush (the slide can carry you past Drift at full flow).
for d in (D, R):
    slab(d, "drift_lane", -195, -207, y_d, width=6.0)
# The street below: a gulf of haze between the blocks, lit far down.
lamp((0, y_d - 30, -201), (14, 0.2, 10), (1.0, 0.72, 0.45), light=0.0)
for z in (-197, -205):
    for x in (-3.2, 3.2):
        solid((x, y_d + 0.5, z), (0.12, 1.0, 0.12))  # lane posts

# ---- 7 Two lines [y_d] --------------------------------------------------------------------------
slab(-1, "street_deck", -207, -240, y_d, thick=30.0)
trig("checkpoint", "cp_island", (0, y_d, -211), (10, 3, 3))  # Dispatch: violation; Wren: I'm Wren
trig("hint", "two_lines", (0, y_d, -216))
box(-1, "street_box", (2.0, y_d + 0.4, -226.0), (8, 0.8, 0.6))
# Still line: a 3 m climb to a raised block, then the chasm.
box(-1, "climb_block", (1.0, y_d + 1.5, -251.0), (10.0, 3.0, 22.0))
# Drift line: a catwalk up the left, over the street, out over the chasm.
ramp_up(D, "catwalk_ramp", -211, y_d, -223, y_d + 3.5, width=4.0, x=-4.5)
# The catwalk starts where the ramp is within ~6 cm of its height: a box ramp meeting a slab
# leaves a lip at the seam that stops you dead (same as Overpass), so keep the step tiny.
slab(D, "catwalk", -222.8, -262, y_d + 3.5, width=4.0, x=-4.5, thick=0.5)
for z in range(-226, -262, -8):
    solid((-6.4, y_d + 4.1, z), (0.08, 1.0, 0.08))  # railing posts (visual)

# ---- 8 Hand-off ------------------------------------------------------------------------------------
# A 7 m chasm. The far pad is Still: from the Drift catwalk, jump and turn down in the air (free,
# keeps your speed). The Still line can try the jump too if fast enough. Either way, missing it
# drops you to the street, where a 3 m wall climbs back out: slower, never fatal.
trig("hint", "handoff", (-2, y_d + 3.5, -256), (12, 6, 3))
slab(-1, "chasm_street", -262, -283, y_d, thick=30.0)
slab(S, "still_pad", -269, -283, y_d + 3.0, width=8.0, x=-4.0, thick=3.0)
box(-1, "chasm_wall", (0, y_d + 1.5, -283.5), (12, 3.0, 1.0))
prop("container", (4.0, y_d, -272.0), rot_y=90, collide=True)

# ---- 9 The hill: Rush, the wall that isn't there in Rush, Redline ---------------------------------------
y_h = y_d + 3.0
slab(-1, "hill_deck", -283, -300, y_h, thick=30.0)
trig("checkpoint", "cp_walls", (0, y_h, -292), (10, 3, 3))  # Dispatch: defective; Wren: they're slow
trig("hint", "hint_rush", (0, y_h, -297))
hill = 55.0
y_f = y_h - hill * math.tan(math.radians(17))
ramp_down(-1, "hill", -300, y_h, -355, y_f, width=14.0)
slab(-1, "runout", -355, -405, y_f, width=16.0, thick=30.0)
# Across the runout, a wall in Still and Drift only, with a door on the right you can go round
# by. In Rush you run straight through it.
for d in (S, D):
    box(d, "phase_wall", (-1.5, y_f + 5.0, -380.0), (13.0, 10.0, 1.0))
box(-1, "door_frame", (8.0, y_f + 5.0, -380.0), (0.6, 10.0, 1.0))
box(-1, "door_box", (6.5, y_f + 0.4, -380.0), (2.4, 0.8, 0.6))
trig("secret", "secret_redline", (0, y_f, -362), (3, 3, 3), dim=X)
lamp((0, y_f + 0.05, -362), (1.2, 0.04, 1.2), (1.0, 0.3, 0.3))

# ---- 10 Sublevel drop: the subway mouth -----------------------------------------------------------------
box(-1, "mouth_l", (-7.5, y_f + 3.5, -412.5), (1.0, 7.0, 15.0))
box(-1, "mouth_r", (7.5, y_f + 3.5, -412.5), (1.0, 7.0, 15.0))
box(-1, "mouth_roof", (0, y_f + 7.5, -412.5), (16.0, 1.0, 15.0))
slab(-1, "mouth_floor", -405, -440, y_f, width=16.0, thick=30.0)
hazard((0, y_f + 6.85, -405.3), (16, 0.3, 0.3))
for z in (-409, -416):
    lamp((0, y_f + 6.9, z), (2.0, 0.08, 0.6), (1.0, 0.74, 0.46), light=1.4)
core((0, y_f + 3.5, -450), 4.0, (1.0, 0.9, 0.7))
trig("goal", "goal", (0, y_f, -418), (14, 6, 2))  # the whole mouth: you may come round by the door
kill_y = y_f - 18.0

# ---- The Cadence tower: straight ahead on the skyline, all the way ----------------------------------
TX, TZ = 30.0, -640.0
solid((TX, 40.0, TZ), (44.0, 480.0, 44.0))
solid((TX, 285.0, TZ), (30.0, 10.0, 30.0))
solid((TX, 330.0, TZ), (2.0, 80.0, 2.0))  # the broadcast mast (route 3's pylon)
for k in range(5):
    lamp((TX - 16 + k * 8, 120.0, TZ + 22.1), (0.6, 300.0, 0.2), (0.9, 0.95, 1.0))  # light strips up the face
lamp((TX, 371.0, TZ), (3.0, 3.0, 3.0), (1.0, 0.1, 0.12))  # the red beacon
shaft((TX, 368.0, TZ), 1.0, 120, 30, (1.0, 0.3, 0.3), 0.12, rot=(180, 0, 0))

# ---- Write the scene ------------------------------------------------------------------------------
def v3(t):
    return "Vector3(%s)" % ", ".join(f"{float(x):.4f}".rstrip("0").rstrip(".") for x in t)


def col(c):
    return "Color(%s, 1)" % ", ".join(f"{x:.3f}" for x in c)


lines = [
    "[gd_scene load_steps=13 format=3]", "",
    '[ext_resource type="Script" path="res://scripts/level.gd" id="1_level"]',
    '[ext_resource type="Script" path="res://scripts/dims/dim_layer.gd" id="2_dl"]',
    '[ext_resource type="Script" path="res://scripts/trigger.gd" id="3_tr"]',
    '[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="4_pl"]', NOTICE_EXT,
    '[ext_resource type="Script" path="res://scripts/city/city_backdrop.gd" id="5_cb"]',
    '[ext_resource type="Script" path="res://scripts/city/city_deco.gd" id="6_cd"]',
    '[ext_resource type="Script" path="res://scripts/city/city_lines.gd" id="7_cl"]',
    '[ext_resource type="Script" path="res://scripts/signage/depot.gd" id="8_dp"]',
    '[ext_resource type="Script" path="res://scripts/props/shutter.gd" id="10_sh"]',
    '[ext_resource type="Script" path="res://scripts/props/beacon.gd" id="11_bc"]',
    '[ext_resource type="Script" path="res://scripts/props/search_drone.gd" id="12_sd"]',
    "",
    '[node name="Route1" type="Node3D"]', 'script = ExtResource("1_level")', "kill_y = %.1f" % kill_y,
    'look = "city"', 'story = "res://data/story/route1.json"', "",
]
for d, ln in {-1: "Common", 0: "Still", 1: "Drift", 2: "Rush", 3: "Redline"}.items():
    lines += [f'[node name="{ln}" type="Node3D" parent="."]', 'script = ExtResource("2_dl")', f"dim = {d}", ""]
    for (n, c, s, rx) in layers[d]:
        lines += [f'[node name="{n}" type="CSGBox3D" parent="{ln}"]', f"position = {v3(c)}"]
        if rx:
            lines.append(f"rotation = {v3((rx, 0.0, 0.0))}")
        lines += [f"size = {v3(s)}", ""]
items = ", ".join('{"kind": "%s", "pos": %s, "size": %s, "color": %s, "rot": %s, "strength": %.2f, "name": "%s", "collide": %s}' % (k, v3(p), v3(sz), col(c), v3(r), st, nm, "true" if cl else "false") for (k, p, sz, c, r, st, nm, cl) in deco)
cab = ", ".join('{"a": %s, "b": %s, "sag": %.3f, "r": %.3f, "n": %d, "spread": %s}' % (v3(a), v3(b), sg, r, n, v3(sp)) for (a, b, sg, r, n, sp) in cables)
pip = ", ".join('{"pts": [%s], "r": %.3f, "color": %s, "brackets": %.2f}' % (", ".join(v3(q) for q in pts), r, col(c), br) for (pts, r, c, br) in pipes)
lines += ['[node name="Deco" type="Node3D" parent="."]', 'script = ExtResource("6_cd")', f"items = [{items}]", ""]
lines += ['[node name="City" type="Node3D" parent="."]', 'script = ExtResource("5_cb")',
          "center = Vector3(0, 0, -250)", "clear_half_width = 24.0", "clear_z = Vector2(-470, 30)", ""]
lines += ['[node name="Lines" type="Node3D" parent="."]', 'script = ExtResource("7_cl")', f"cables = [{cab}]", f"pipes = [{pip}]", ""]
lines += ['[node name="Depot9" type="Node3D" parent="."]',
          "transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, -14, %s, -120)" % dy,  # the door faces +z
          'script = ExtResource("8_dp")', "number = 9", "inside = Vector3(10, 5, 16)", ""]
lines += ['[node name="Depot4" type="Node3D" parent="."]',
          "transform = Transform3D(-1, 0, 0, 0, 1, 0, 0, 0, -1, 0, 0, 18)",  # the door faces -z, the way out
          'script = ExtResource("8_dp")', "number = 4", "inside = Vector3(12, 5.5, 19)", "barred = false",
          "aisle = 3.4", "light = 0.35", "rows = 4", ""]
lines += ['[node name="Shutter" type="Node3D" parent="."]', "position = Vector3(0, 0, 8.25)",
          'script = ExtResource("10_sh")', "width = 6.0", "height = 4.5", ""]
for i, (pos, siren) in enumerate(beacons):
    lines += [f'[node name="Beacon{i}" type="Node3D" parent="."]', f"position = {v3(pos)}", 'script = ExtResource("11_bc")',
              f"siren = {'true' if siren else 'false'}", ""]
for i, (back, up, side, ph) in enumerate(drones):
    lines += [f'[node name="Drone{i}" type="Node3D" parent="."]', "position = Vector3(0, 30, 60)", 'script = ExtResource("12_sd")',
              f"behind = {back}", f"above = {up}", f"side = {side}", f"phase = {ph}", ""]
lines += ['[node name="Triggers" type="Node3D" parent="."]', ""]
for (n, kind, p, s, d, msg, aim) in triggers:
    lines += [f'[node name="{n}" type="Node3D" parent="Triggers"]', f"position = {v3(p)}", 'script = ExtResource("3_tr")',
              f'kind = "{kind}"', f"size = {v3(s)}", f"dim = {d}"]
    if msg:
        lines.append(f'message = "{msg}"')
    if aim:
        lines.append(f"aim = {v3(aim)}")
    lines.append("")
lines += notice_nodes([])  # owner, 2026-11-14: no recall signs
lines += ['[node name="Spawn" type="Marker3D" parent="."]', "position = Vector3(0, 0.05, 23)", "",
          '[node name="Player" parent="." instance=ExtResource("4_pl")]', "position = Vector3(0, 0.05, 23)", ""]
OUT.write_text("\n".join(lines))
print(f"wrote {OUT}: {sum(len(v) for v in layers.values())} boxes, {len(triggers)} triggers, {len(deco)} deco")
print(f"y: drift {y_d:.2f}  hill top {y_h:.2f}  runout {y_f:.2f}  kill {kill_y:.1f}")
