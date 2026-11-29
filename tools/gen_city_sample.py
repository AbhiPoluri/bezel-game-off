"""Generate levels/city_sample.tscn: a short look-test for the night city (owner: "dystopian
almost cyberpunk city ... rooftops and inside buildings maybe subways", "visuals will come from
atmosphere rather than details", "just make a sample scene"). Rooftop -> wall-run gap beside a
tower -> through a building -> down a ramp into a subway tunnel -> goal.
Run: python3 tools/gen_city_sample.py
"""
import math
from scene_bits import NOTICE_EXT, notice_nodes
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "levels" / "city_sample.tscn"
layers = {-1: [], 0: [], 1: [], 2: [], 3: []}
deco = []
names = set()

CYAN = (0.35, 0.85, 1.0)
PINK = (1.0, 0.2, 0.65)
ACID = (0.75, 1.0, 0.15)
RED = (1.0, 0.15, 0.12)
WARM = (1.0, 0.72, 0.45)


def uniq(n):
    base, i = n, 2
    while n in names:
        n = f"{base}_{i}"; i += 1
    names.add(n)
    return n


def box(dim, name, center, size, rot_x=0.0):
    layers[dim].append((uniq(name), center, size, rot_x))


def slab(dim, name, z0, z1, y_top, width=12.0, x=0.0, thick=1.0):
    box(dim, name, (x, y_top - thick / 2, (z0 + z1) / 2), (width, thick, abs(z0 - z1)))


def ramp(dim, name, z0, y0, z1, y1, width=10.0, x=0.0, thick=1.0):
    run = abs(z1 - z0); drop = y0 - y1
    length = math.hypot(run, drop); theta = math.atan2(drop, run)
    ny, nz = math.cos(theta), -math.sin(theta)
    box(dim, name, (x, (y0 + y1) / 2 - ny * thick / 2, (z0 + z1) / 2 - nz * thick / 2), (width, thick, length), rot_x=-theta)


def solid(pos, size, rot=(0, 0, 0)):
    deco.append(("solid", pos, size, (1, 1, 1), rot, 0, "", False))


def cyl(pos, r, h, rot=(0, 0, 0)):
    deco.append(("cyl", pos, (r, h, 0), (1, 1, 1), rot, 0, "", False))


def hazard(pos, size):
    deco.append(("hazard", pos, size, (1, 1, 0), (0, 0, 0), 0, "", False))


def shaft(top, r0, length, r1, color=(0.85, 0.9, 1.0), strength=0.3, rot=(0, 0, 0)):
    deco.append(("shaft", top, (r0, length, r1), color, rot, strength, "", False))


def core(pos, r, color):
    deco.append(("core", pos, (r, 0, 0), color, (0, 0, 0), 0, "", False))


def lamp(pos, size, color=(0.9, 0.92, 1.0), light=0.0):
    deco.append(("lamp", pos, size, color, (0, 0, 0), light, "", False))


def facade_ribs(x_face, side, z0, z1, top, step=4.0, depth=0.5, drop=40.0):
    """Vertical structural ribs down a building side below a roof edge."""
    z = z0
    while z > z1:
        solid((x_face + side * depth / 2, top - drop / 2 - 0.4, z), (depth, drop, 0.7))
        z -= step


cables = []
pipes = []
lanes = []


def prop(name, pos, rot_y=0.0, scale=1.0, collide=True):
    deco.append(("prop", pos, (scale, 0, 0), (1, 1, 1), (0, rot_y, 0), 0, name, collide))


def cable(a, b, sag=None, r=0.03, n=1, spread=(0, 0.35, 0)):
    cables.append((a, b, sag if sag is not None else math.dist(a, b) * 0.06, r, n, spread))


def pipe(pts, r=0.15, color=(0.3, 0.32, 0.36), brackets=2.0):
    pipes.append((pts, r, color, brackets))


POLE_ARMS = [(-1.2, 9.52), (-0.45, 9.52), (0.45, 9.52), (1.2, 9.52)]  # utility_pole.glb insulator tops


def pole_wires(p0, p1, yaw0=0.0, yaw1=0.0, sag_k=0.04):
    """String the four top conductors between two utility poles (poles face +Z, arms along x)."""
    for ax, ay in POLE_ARMS:
        c0, s0 = math.cos(math.radians(yaw0)), math.sin(math.radians(yaw0))
        c1, s1 = math.cos(math.radians(yaw1)), math.sin(math.radians(yaw1))
        a = (p0[0] + ax * c0, p0[1] + ay, p0[2] - ax * s0)
        b = (p1[0] + ax * c1, p1[1] + ay, p1[2] - ax * s1)
        cable(a, b, math.dist(a, b) * sag_k, 0.025)


# ---- Rooftop 1 -------------------------------------------------------------------------
slab(-1, "roof1", 8, -30, 0.0, thick=60.0)
solid((0, -0.25, 8.2), (12.4, 0.5, 0.4))  # coping
for x in (-6.2, 6.2):
    solid((x, 0.15, -11), (0.4, 0.3, 38.4))  # low parapet lip (visual)
    facade_ribs(x, 1 if x > 0 else -1, 6, -30, 0.0)
prop("water_tank", (-3.3, 0, 4.0))
prop("antenna_mast", (4.6, 0, 5.5), collide=False)
prop("sat_dish", (4.4, 0, 0.5), rot_y=30)
prop("hvac_unit", (-4.2, 0, -6.5), rot_y=90)
prop("hvac_unit", (4.4, 0, -16.5), rot_y=-90)
prop("vent_stack", (-4.7, 0, -22.5), rot_y=90)
prop("generator", (4.2, 0, -9.0), rot_y=90)
prop("pipe_rack", (-5.4, 0, -14.0), collide=False)
prop("junction_box", (-6.0, 0, -18.5), rot_y=90, collide=False)
hazard((0, 0.03, -29.8), (12, 0.06, 0.4))
# Pipes off the roof edge and down the building face.
pipe([(-5.4, 1.15, -17.0), (-5.4, 1.15, -19.0), (-6.6, 1.15, -19.0), (-6.6, -30, -19.0)], 0.16, (0.32, 0.34, 0.4))
pipe([(-5.1, 1.35, -17.0), (-5.1, 1.35, -20.0), (-6.9, 1.35, -20.0), (-6.9, -30, -20.0)], 0.12, (0.42, 0.24, 0.16))
pipe([(6.6, -1.0, 6.0), (6.6, -1.0, -28.0)], 0.3, (0.26, 0.28, 0.33), 3.0)  # a trunk main along the face
# Utility poles: one each side of the gap, wires across, drops to the tower and the hall block.
prop("utility_pole", (-5.0, 0, -27.5), collide=False)
prop("utility_pole", (-5.0, 0, -45.0), collide=False)
pole_wires((-5.0, 0, -27.5), (-5.0, 0, -45.0))
cable((-6.2, 9.52, -27.5), (6.5, 14.0, -26.0), r=0.03)
cable((-6.2, 9.52, -45.0), (-6.5, 12.0, -52.0), r=0.03)
# An overhead gantry over the gap.
solid((0, 9.0, -36), (30, 0.8, 1.6))
for x in (-14.5, 14.5):
    solid((x, -10.0, -36), (1.2, 38, 1.2))
prop("floodlight", (0, 9.4, -36), rot_y=180, collide=False)
shaft((0, 12.4, -35.6), 0.6, 15, 4.5, (1.0, 0.92, 0.75), 0.3)
prop("cable_tray", (0, 9.42, -40.0), rot_y=90, scale=1.0, collide=False)

# ---- The tower you wall-run past (right of the gap) --------------------------------------------------------
box(-1, "tower_r", (8.0, -15.0, -36.0), (3.0, 90.0, 24.0))
for z in range(-25, -48, -3):
    solid((6.3, 12, z), (0.4, 24, 0.5))  # fins above the run line, below stays smooth to run on
solid((8.0, 30.6, -36.0), (5.0, 1.2, 26))
prop("junction_box", (6.5, 4.5, -27.0), rot_y=-90, collide=False)
pipe([(6.3, 6.6, -26.5), (6.3, 30, -26.5)], 0.08, (0.36, 0.38, 0.44), 2.0)
pipe([(6.3, 6.6, -27.4), (6.3, 30, -27.4)], 0.08, (0.36, 0.38, 0.44), 2.0)
# Cable bundles from the tower across the route to the far side.
for k, (h, z2) in enumerate(((17, -60), (21, -75), (25, -95))):
    cable((6.5, h, -30 - k * 6), (-9.0, h - 4, z2), r=0.05, n=3, spread=(0, 0.45, 0))

# ---- Rooftop 2 and the building you run through ----------------------------------------
slab(-1, "roof2", -42, -72, 0.0, thick=60.0)
hazard((0, 0.03, -42.2), (12, 0.06, 0.4))
for x in (-6.2, 6.2):
    facade_ribs(x, 1 if x > 0 else -1, -42, -72, 0.0)
prop("barrier", (4.6, 0, -46.0), collide=True)
prop("barrier", (-4.6, 0, -46.5), rot_y=10, collide=True)
box(-1, "hall_ceiling", (0, 6.75, -61), (13.0, 0.5, 22))
box(-1, "hall_wall_l", (-6.25, 3.25, -61), (0.5, 6.5, 22))
box(-1, "hall_wall_r", (6.25, 3.25, -61), (0.5, 6.5, 22))
box(-1, "hall_block", (0, 14.0, -61), (13.0, 14.0, 22))
for z in range(-52, -72, -4):
    for x in (-4.0, 4.0):
        solid((x, 3.25, z), (0.6, 6.5, 0.6))  # columns
    solid((0, 6.25, z), (12, 0.5, 0.4))  # beams
for z in (-53, -61, -69):
    lamp((0, 6.48, z), (3.0, 0.04, 1.2), (0.9, 0.95, 1.0), light=1.5)
    shaft((0, 6.45, z), 1.0, 6.4, 2.2, (0.85, 0.9, 1.0), 0.18)
# Warm work lights low on the walls: a second colour so the hall isn't one flat blue.
for x, z in ((-5.9, -57.0), (5.9, -65.0)):
    lamp((x, 2.6, z), (0.08, 0.3, 1.4), (1.0, 0.68, 0.38), light=0.9)
solid((0, 7.3, -49.7), (13.5, 1.2, 0.6))  # door lintel
# Services along the hall: pipe runs high on both walls, cable trays in the ceiling corners.
for x, cols in ((-5.7, ((0.3, 0.32, 0.38), (0.42, 0.24, 0.16))), (5.7, ((0.24, 0.32, 0.26), (0.3, 0.32, 0.38)))):
    sx = 1 if x > 0 else -1
    pipe([(x, 5.3, -50.3), (x, 5.3, -71.7)], 0.18, cols[0], 2.5)
    pipe([(x - sx * 0.05, 4.75, -50.3), (x - sx * 0.05, 4.75, -66.0), (x - sx * 0.05, 0.4, -66.0)], 0.1, cols[1], 2.0)
for z in range(-52, -72, -4):
    prop("cable_tray", (-4.9, 6.2, z), collide=False)
    prop("cable_tray", (4.9, 6.2, z), collide=False)
prop("junction_box", (-6.0, 0, -58.0), rot_y=90, collide=False)
prop("junction_box", (6.0, 0, -68.0), rot_y=-90, collide=False)
prop("generator", (-4.5, 0, -69.5), rot_y=0, collide=True)

# ---- Ramp down to the street, the subway mouth ---------------------------------------------
y_s = -40 * math.tan(math.radians(15))
ramp(-1, "stair_ramp", -72, 0.0, -112, y_s, width=10.0, thick=1.0)
box(-1, "ramp_base", (0, y_s - 15, -92), (10, 28, 40))
def ramp_y(z):
    return -(z + 72) / -40.0 * 40 * math.tan(math.radians(15)) * -1 if False else (z + 72) * math.tan(math.radians(15))
for z in range(-76, -112, -6):
    y = ramp_y(z)
    for x in (-5.3, 5.3):
        solid((x, y + 0.5, z), (0.15, 1.0, 0.15))  # railing posts
solid((-5.3, y_s / 2 + 1.0, -92), (0.1, 0.1, 41.5), rot=(-15, 0, 0))
solid((5.3, y_s / 2 + 1.0, -92), (0.1, 0.1, 41.5), rot=(-15, 0, 0))
# Utility poles down both sides of the ramp, wired pole to pole and across.
prev = {}
for z in (-78, -92, -106):
    for x in (-5.7, 5.7):
        p0 = (x, ramp_y(z), z)
        prop("utility_pole", p0, rot_y=0, collide=False)
        if x in prev:
            pole_wires(prev[x], p0)
        prev[x] = p0
    cable((-6.9, ramp_y(z) + 9.52, z), (6.9, ramp_y(z) + 9.52, z + 3), r=0.025)
pole_wires((-5.0, 0, -45.0), (-5.7, ramp_y(-78), -78))
prop("container", (-8.6, ramp_y(-100) - 1.2, -100.0), rot_y=90, collide=False)

slab(-1, "subway_floor", -112, -195, y_s, width=16.0, thick=40.0)
box(-1, "tunnel_l", (-8.5, y_s + 3.5, -155.5), (1.0, 7.0, 79))
box(-1, "tunnel_r", (8.5, y_s + 3.5, -155.5), (1.0, 7.0, 79))
box(-1, "tunnel_roof", (0, y_s + 7.5, -155.5), (18.0, 1.0, 79))
box(-1, "street_block", (0, y_s + 16, -155.5), (40.0, 16.0, 79))
hazard((0, y_s + 6.85, -116.2), (16, 0.3, 0.3))
for z in range(-118, -195, -5):
    for x in (-7.7, 7.7):
        solid((x, y_s + 3.5, z), (0.6, 7.0, 0.8))
    solid((0, y_s + 6.7, z), (16, 0.6, 0.8))
# Sodium fittings every 10 m (8 lights: the Compatibility renderer's per-mesh cap), shafts under
# every other one, and fluorescent tubes on both walls between them (glow only, no light).
for i, z in enumerate(range(-120, -195, -10)):
    lamp((0, y_s + 6.35, z), (2.0, 0.08, 0.6), (1.0, 0.74, 0.46), light=1.7)
    if i % 2 == 1:
        shaft((0, y_s + 6.3, z), 0.8, 6.3, 3.0, (1.0, 0.82, 0.6), 0.16)
    for x in (-7.95, 7.95):
        lamp((x, y_s + 4.6, z - 5), (0.06, 0.08, 2.4), (0.75, 0.9, 1.0))
for x in (-1.6, -0.6, 0.6, 1.6):
    solid((x, y_s + 0.06, -155), (0.1, 0.12, 78))  # rails
hazard((-4.5, y_s + 0.02, -155), (0.5, 0.04, 78))
hazard((4.5, y_s + 0.02, -155), (0.5, 0.04, 78))
# Tunnel services: pipe bundles down the left wall, cable trays and boxes on the right.
for z in range(-118, -194, -4):
    prop("pipe_bundle", (-8.0, y_s + 3.6, z), collide=False)
    prop("cable_tray", (7.3, y_s + 6.0, z), collide=False)
for z in (-125, -145, -165, -185):
    prop("junction_box", (8.0, y_s, z), rot_y=-90, collide=False)
pipe([(7.6, y_s + 5.3, -116.5), (7.6, y_s + 5.3, -194.5)], 0.22, (0.24, 0.3, 0.36), 2.5)
prop("subway_car", (-4.6, y_s, -172.0), collide=True)
prop("barrier", (3.5, y_s, -120.0), rot_y=0, collide=True)
core((0, y_s + 3.5, -200), 4.0, (1.0, 0.9, 0.7))
slab(1, "drift_ledge", -132, -142, y_s + 2.5, width=3.0, x=6.0, thick=0.4)  # ghost readability check

# ---- The city's light: one huge source far ahead, a few shafts from on high -----------------------
core((60, 180, -900), 45, (0.8, 1.0, 0.35))
shaft((60, 160, -900), 20, 420, 140, (0.8, 1.0, 0.4), 0.18)
for (x, y, z, l, c) in [(-140, 160, -300, 340, (0.85, 0.9, 1.0)), (180, 220, -150, 400, (1.0, 0.55, 0.8)),
                        (-90, 120, 80, 260, (0.85, 0.9, 1.0))]:
    shaft((x, y, z), 3, l, 50, c, 0.14)
    lamp((x, y + 1, z), (6, 1.5, 6), c)

def v3(t):
    return "Vector3(%s)" % ", ".join(f"{float(x):.4f}".rstrip("0").rstrip(".") for x in t)


def col(c):
    return "Color(%s, 1)" % ", ".join(f"{x:.3f}" for x in c)


lines = [
    "[gd_scene load_steps=8 format=3]", "",
    '[ext_resource type="Script" path="res://scripts/level.gd" id="1_level"]',
    '[ext_resource type="Script" path="res://scripts/dims/dim_layer.gd" id="2_dl"]',
    '[ext_resource type="Script" path="res://scripts/trigger.gd" id="3_tr"]',
    '[ext_resource type="PackedScene" path="res://scenes/player.tscn" id="4_pl"]', NOTICE_EXT,
    '[ext_resource type="Script" path="res://scripts/city/city_backdrop.gd" id="5_cb"]',
    '[ext_resource type="Script" path="res://scripts/city/city_deco.gd" id="6_cd"]',
    '[ext_resource type="Script" path="res://scripts/city/city_lines.gd" id="7_cl"]',
    "",
    '[node name="CitySample" type="Node3D"]', 'script = ExtResource("1_level")', "kill_y = -40.0", 'look = "city"', "",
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
lan = ", ".join('{"a": %s, "b": %s, "n": %d, "speed": %.1f}' % (v3(a), v3(b), n, sp) for (a, b, n, sp) in lanes)
lines += ['[node name="Deco" type="Node3D" parent="."]', 'script = ExtResource("6_cd")', f"items = [{items}]", ""]
lines += ['[node name="City" type="Node3D" parent="."]', 'script = ExtResource("5_cb")', ""]
lines += ['[node name="Lines" type="Node3D" parent="."]', 'script = ExtResource("7_cl")', f"cables = [{cab}]", f"pipes = [{pip}]", ""]
lines += ['[node name="Triggers" type="Node3D" parent="."]', "",
          '[node name="goal" type="Node3D" parent="Triggers"]', f"position = {v3((0, y_s, -188))}",
          'script = ExtResource("3_tr")', 'kind = "goal"', "size = Vector3(6, 6, 2)", "dim = -1", "",
          '[node name="Spawn" type="Marker3D" parent="."]', "position = Vector3(0, 0.05, 5)", "",
          '[node name="Player" parent="." instance=ExtResource("4_pl")]', "position = Vector3(0, 0.05, 5)", ""]
lines += notice_nodes([])  # owner, 2026-11-14: no recall signs
OUT.write_text("\n".join(lines))
print(f"wrote {OUT}: {sum(len(v) for v in layers.values())} boxes, {len(deco)} deco; subway y {y_s:.2f}")
