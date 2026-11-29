"""Bezel night-city props, authored as Oddlings Studio specs (~/oddlings-studio).

Owner: "Create some assets using oddlings studio to help populate add some textures use some
effort". Industrial rooftop and subway kit for the haze-and-silhouettes city: every prop is a
fused surface (one mesh) so its "paint" bakes into real textures (colour, normal, roughness,
emission) in the GLB. Shared paint: plate seams, edge wear, grime running down, rust, hazard
stripes, stencil marks. Lights are emissive so the game's glow picks them up.

  python3 tools/oddlings/city_props.py     # writes tools/oddlings/city/*.spec.json
  tools/oddlings/build_city.sh             # builds assets/props/city/*.glb + preview renders

Oddlings axes: Y up, +Z front, metres.
"""
import json
import math
import os

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "city")

# --- Palette: dark, cold, worn; colour comes from the city's light, accents from hazard paint.
STEEL = "#5d6573"
STEEL_DK = "#363c47"
PAINT_GREY = "#7b818a"
PAINT_BLUE = "#3e5878"
OFFWHITE = "#c9c6bd"
YELLOW = "#f2c014"
BLACK = "#16171a"
RUST = "#7a3a1c"
CONCRETE = "#77746e"
LAMP = "#ffe2b0"
COLD = "#bfe0ff"
RED = "#ff2a1a"

# --- Paint expressions (x, y, z in the part's unit box; size in metres) ---------------------------
# Plate seams on vertical faces (x+z runs around the part), wear on edges, grime down from the
# top, slight per-plate tone change.
PLATES = ("const u = x * size[0] + z * size[2]; const v = y * size[1];"
          " const t = s.tiles(u, v, %(cell)s, 0.012);"
          " const w = s.step(0.55, 0.85, s.worn(x * size[0], y * size[1], z * size[2], 7, 0.9));"
          " const streak = s.step(0.45, 0.75, s.fbm(u * 9, v * 0.35, 1, 3));"
          " const grime = s.step(-0.2, 0.5, -y) * 0.5 + streak * 0.22;"
          " let c = s.shade(base, 0.82 + t.r * 0.22);"
          " c = s.blend(c, s.rgb('#1b1814'), grime * %(dirt)s);"
          " c = s.blend(c, s.rgb('#9aa0a8'), w * 0.5);"
          " return { color: c, bump: t.m * 0.004 - w * 0.001, roughness: 0.55 + grime * 0.35 - w * 0.2, metalness: w * 0.6 }")

def plates(cell=0.6, dirt=0.8):
    return PLATES % {"cell": cell, "dirt": dirt}

# Corrugated sheet (shipping container, cladding): ribs along u, rust blooms low down.
CORRUGATED = ("const u = x * size[0] + z * size[2]; const v = y * size[1];"
              " const rib = 0.5 + 0.5 * M.sin(u * 2 * M.PI / %(pitch)s);"
              " const r = s.step(0.62, 0.85, s.fbm(u * 1.2, v * 2.5, 3, 4) + s.step(0, 0.5, -y) * 0.3);"
              " const w = s.step(0.55, 0.85, s.worn(x * size[0], y * size[1], z * size[2], 5, 0.8));"
              " let c = s.shade(base, 0.78 + rib * 0.25);"
              " c = s.blend(c, s.rgb('" + RUST + "'), r * 0.85);"
              " c = s.blend(c, s.rgb('#1b1814'), s.step(-0.2, 0.5, -y) * 0.35);"
              " return { color: c, bump: rib * 0.012, roughness: 0.5 + r * 0.45, metalness: (1 - r) * 0.35 + w * 0.3 }")

def corrugated(pitch=0.14):
    return CORRUGATED % {"pitch": pitch}

# Diagonal hazard stripes, chipped.
HAZARD = ("const d = s.stripes(x * size[0] + y * size[1] + z * size[2], %(p)s, 0.5);"
          " const w = s.worn(x * size[0], y * size[1], z * size[2], 9, 1.0);"
          " let c = d > 0.5 ? s.rgb('" + YELLOW + "') : s.rgb('" + BLACK + "');"
          " c = s.blend(c, s.rgb('#5a5650'), w * 0.6);"
          " return { color: c, roughness: 0.7, bump: -w * 0.0015 }")

def hazard(p=0.35):
    return HAZARD % {"p": p}

# Concrete: mottled, streaked (rain runs down), pitted.
CONCRETE_PAINT = ("const u = x * size[0] + z * size[2]; const v = y * size[1];"
                  " const n = s.fbm(u * 2, v * 2, 7, 4);"
                  " const streak = s.fbm(u * 6, v * 0.4, 2, 3);"
                  " const pit = s.speckle(u, v, z * size[2], 40, 0.25);"
                  " let c = s.shade(base, 0.85 + n * 0.15 - s.step(0.5, 0.8, streak) * 0.18);"
                  " return { color: c, bump: -pit * 0.002 + n * 0.003, roughness: 0.95 }")

# Brushed steel with fine lines.
BRUSHED = ("const v = y * size[1]; const n = s.fbm(x * 40, v * 400, z * 40, 2);"
           " const w = s.step(0.55, 0.85, s.worn(x * size[0], y * size[1], z * size[2], 8, 0.7));"
           " return { color: s.shade(base, 0.85 + n * 0.25 - w * 0.1), roughness: 0.35 + n * 0.2, metalness: 0.85 }")

# Grating / grille: square holes read as dark.
GRILLE = ("const g = s.tiles(x * size[0] + z * size[2], y * size[1], %(cell)s, %(bar)s);"
          " return { color: g.m > 0.5 ? s.rgb('#0b0c0e') : s.shade(base, 0.9), bump: (1 - g.m) * 0.006, roughness: 0.6, metalness: 0.6 }")

def grille(cell=0.05, bar=0.012):
    return GRILLE % {"cell": cell, "bar": bar}

# Lit window band: emissive panes in a mullion grid, some panes dim.
WINDOWS = ("const g = s.tiles(x * size[0] + z * size[2], y * size[1], %(cell)s, 0.05);"
           " const on = g.r > %(off)s ? 1 : 0.15;"
           " return { color: g.m > 0.5 ? s.blend(base, s.rgb('" + LAMP + "'), on) : s.rgb('#202228'),"
           " emissive: g.m > 0.5 ? on : 0, roughness: 0.2 }")

def windows(cell=0.9, off=0.2):
    return WINDOWS % {"cell": cell, "off": off}

LIT = lambda c, k=3.0: {"emissive": c, "emissiveStrength": k, "roughness": 0.3}


def spec(name, parts, budget=4000, detail=192, crease=40, blend=0.012, color=STEEL, defs=None):
    s = {"version": 1, "name": name, "kind": "prop", "seed": abs(hash(name)) % 1000, "scale": 1,
         "color": color, "surface": {"blend": blend, "detail": detail, "budget": budget, "crease": crease},
         "parts": parts}
    if defs:
        s["defs"] = defs
    return s


def box(name, size, pos, color=STEEL, paint=None, bevel=0.0, material=None, rot=None, **kw):
    p = {"name": name, "shape": "box", "size": size, "position": pos, "color": color}
    if bevel:
        p["bevel"] = bevel
    if paint:
        p["paint"] = paint
    if material:
        p["material"] = material
    if rot:
        p["rotation"] = rot
    p.update(kw)
    return p


def cyl(name, r, h, pos, color=STEEL, paint=None, rot=None, detail=16, **kw):
    p = {"name": name, "shape": "cylinder", "size": [2 * r, h, 2 * r], "position": pos, "color": color, "detail": detail}
    if paint:
        p["paint"] = paint
    if rot:
        p["rotation"] = rot
    p.update(kw)
    return p


def limb(name, a, b, r, color=STEEL, via=None, paint=None, **kw):
    p = {"name": name, "shape": "limb", "from": a, "to": b, "radius": r, "color": color}
    if via:
        p["via"] = via
    if paint:
        p["paint"] = paint
    p.update(kw)
    return p


SPECS = {}

# ---- HVAC unit: the rooftop staple. Housing with plate seams, a fan grille on top, louvred sides.
SPECS["hvac_unit"] = spec("HVAC Unit", [
    box("skid", [2.3, 0.14, 1.5], [0, 0.07, 0], STEEL_DK, plates(0.5, 1.0)),
    box("housing", [2.1, 1.1, 1.3], [0, 0.69, 0], PAINT_GREY, plates(0.55, 0.9), bevel=0.03),
    box("louvres", [1.2, 0.7, 0.04], [-0.3, 0.66, 0.66], STEEL_DK,
        "const st = s.stripes(y * size[1], 0.07, 0.55); return { color: st > 0.5 ? s.shade(base, 1.1) : s.rgb('#0c0d10'), bump: st * 0.01, roughness: 0.6 }"),
    box("panel", [0.5, 0.6, 0.03], [0.65, 0.7, 0.665], PAINT_GREY, plates(0.6, 0.6)),
    box("label", [0.36, 0.14, 0.02], [0.65, 0.85, 0.685], OFFWHITE,
        "const st = s.stripes(x * size[0] * 3, 0.08, 0.6) * s.step(-0.2, -0.1, -M.abs(y) + 0.2); return { color: st > 0.5 ? s.rgb('#1b1b1b') : base }"),
    box("hazard_edge", [2.12, 0.08, 1.32], [0, 1.27, 0], YELLOW, hazard(0.18)),
    cyl("fan_shroud", 0.42, 0.22, [-0.45, 1.36, 0], STEEL_DK, plates(0.3, 0.4), detail=24),
    cyl("fan_grille", 0.4, 0.02, [-0.45, 1.475, 0], STEEL, grille(0.04, 0.008), detail=24),
    cyl("fan_shroud_b", 0.42, 0.22, [0.5, 1.36, 0], STEEL_DK, plates(0.3, 0.4), detail=24),
    cyl("fan_grille_b", 0.4, 0.02, [0.5, 1.475, 0], STEEL, grille(0.04, 0.008), detail=24),
    limb("conduit", [1.05, 0.4, -0.3], [1.3, 0.12, -0.3], 0.05, STEEL_DK, via=[1.3, 0.4, -0.3]),
    box("status_lamp", [0.06, 0.06, 0.02], [0.9, 1.05, 0.67], "#4dff7a", material=LIT("#4dff7a", 4)),
], budget=4500)

# ---- Water tank on a steel stand: the rooftop silhouette everyone knows.
SPECS["water_tank"] = spec("Water Tank", [
    box("base_plate", [2.6, 0.1, 2.6], [0, 0.05, 0], STEEL_DK, plates(0.6)),
    *[limb(f"leg_{i}", [sx * 1.05, 0.1, sz * 1.05], [sx * 0.85, 2.4, sz * 0.85], 0.07, STEEL_DK, paint=plates(0.3, 0.6))
      for i, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1)))],
    *[limb(f"brace_{i}", [a[0], 0.4, a[1]], [b[0], 2.0, b[1]], 0.035, STEEL_DK)
      for i, (a, b) in enumerate((((1.0, 1.0), (-0.9, 0.9)), ((-1.0, -1.0), (0.9, -0.9)), ((1.0, -1.0), (0.9, 0.9)), ((-1.0, 1.0), (-0.9, -0.9))))],
    box("deck", [2.2, 0.12, 2.2], [0, 2.46, 0], STEEL_DK, grille(0.06, 0.012)),
    {"name": "tank", "shape": "lathe", "size": [2.0, 2.6, 2.0], "position": [0, 3.82, 0], "color": "#6b5a4a",
     "detail": 24, "profile": [[0.0, 0.0], [0.5, 0.0], [0.5, 0.86], [0.42, 0.95], [0.12, 1.0], [0.0, 1.0]],
     "paint": ("const a = M.atan2(z, x); const u = a * 1.0; const v = y * size[1];"
               " const st = s.stripes(u * 6, 0.5, 0.92); const hoop = s.stripes(v, 0.55, 0.9);"
               " const r = s.step(0.5, 0.8, s.fbm(a * 3, v * 2, 1, 4) + s.step(0, 0.5, -y) * 0.3);"
               " let c = s.shade(base, 0.8 + st * 0.15); c = s.blend(c, s.rgb('" + RUST + "'), r * 0.7);"
               " c = s.blend(c, s.rgb('#141210'), (1 - hoop) * 0.7);"
               " return { color: c, bump: (1 - hoop) * 0.01 + (1 - st) * 0.004, roughness: 0.75 }")},
    box("ladder_l", [0.04, 3.6, 0.04], [0.22, 2.3, 1.02], STEEL),
    box("ladder_r", [0.04, 3.6, 0.04], [-0.22, 2.3, 1.02], STEEL),
    *[box(f"rung_{i}", [0.44, 0.03, 0.03], [0, 0.7 + i * 0.3, 1.02], STEEL) for i in range(11)],
    box("stencil", [0.9, 0.3, 0.02], [0, 4.1, 0.99], OFFWHITE,
        "const g = s.tiles(x * size[0] * 1.0, y * size[1], 0.1, 0.03); const on = g.r > 0.45 && M.abs(y) < 0.3 ? 1 : 0; return { color: on ? s.rgb('#e8e2d0') : s.rgb('#3a3028') }",
        rot=[0, 0, 0]),
], budget=5500)

# ---- Vent stacks: a cluster of exhaust pipes with cowls and a bent duct.
SPECS["vent_stack"] = spec("Vent Stack", [
    box("plinth", [1.4, 0.3, 1.0], [0, 0.15, 0], CONCRETE, CONCRETE_PAINT),
    cyl("pipe_a", 0.22, 2.6, [-0.35, 1.6, 0], STEEL, BRUSHED),
    {"name": "cowl_a", "shape": "cone", "size": [0.6, 0.35, 0.6], "position": [-0.35, 3.05, 0], "color": STEEL_DK, "taper": 0.25, "detail": 16, "paint": plates(0.2, 0.8)},
    cyl("pipe_b", 0.15, 1.8, [0.3, 1.2, 0.15], STEEL, BRUSHED),
    cyl("band_b", 0.17, 0.08, [0.3, 1.6, 0.15], YELLOW, hazard(0.1)),
    cyl("cap_b", 0.2, 0.08, [0.3, 2.14, 0.15], STEEL_DK),
    limb("duct", [0.35, 0.3, -0.3], [1.2, 0.3, -0.3], 0.16, STEEL_DK, via=[0.35, 1.2, -0.3], paint=corrugated(0.08)),
    cyl("pipe_c", 0.09, 1.2, [0.45, 0.9, -0.05], RUST, None, material="rust"),
], budget=4000)

# ---- Satellite dish on a pivoting mount.
SPECS["sat_dish"] = spec("Satellite Dish", [
    box("ballast", [1.0, 0.25, 1.0], [0, 0.125, 0], CONCRETE, CONCRETE_PAINT, bevel=0.02),
    cyl("post", 0.07, 1.2, [0, 0.8, 0], STEEL_DK, BRUSHED),
    box("yoke", [0.3, 0.2, 0.25], [0, 1.45, 0], STEEL_DK, plates(0.2, 0.3)),
    limb("mount", [0, 1.5, 0.0], [0, 1.8, 0.14], 0.06, STEEL_DK),  # the yoke up to the back of the bowl
    {"name": "dish", "shape": "lathe", "size": [1.7, 0.42, 1.7], "position": [0, 1.95, 0.35], "rotation": [55, 0, 0],
     "color": OFFWHITE, "detail": 24, "profile": [[0.0, 0.0], [0.2, 0.01], [0.5, 0.06], [0.75, 0.2], [0.95, 0.45], [1.0, 0.55], [0.97, 0.6], [0.0, 0.08]],
     "paint": ("const r = M.sqrt(x * x + z * z); const ring = s.stripes(r * size[0], 0.12, 0.92);"
               " const g = s.fbm(x * 8, y * 8, z * 8, 3); let c = s.shade(base, 0.8 + ring * 0.1 - g * 0.25);"
               " c = s.blend(c, s.rgb('#3a352c'), s.step(0.55, 0.85, g + 0.2));"
               " return { color: c, bump: (1 - ring) * 0.003, roughness: 0.7 }")},
    # The feed sits at the dish's focus, on its axis, in front where you can see it: the bowl
    # opens along its local +y, turned 55 degrees about x, so the axis is (0, 0.574, 0.819).
    limb("feed_arm", [0, 2.0, 0.42], [0, 2.38, 0.96], 0.022, STEEL),
    *[limb(f"feed_strut_{i}", [sx * 0.62, 2.16, 0.32], [0, 2.36, 0.93], 0.012, STEEL) for i, sx in enumerate((1, -1))],
    cyl("lnb", 0.05, 0.16, [0, 2.4, 0.99], STEEL_DK, rot=[55, 0, 0], detail=12),
    box("tip_lamp", [0.05, 0.05, 0.05], [0, 2.47, 1.08], RED, material=LIT(RED, 5)),
], budget=4000)

# ---- Lattice antenna mast with a red beacon.
_mast = [box("foot", [1.2, 0.2, 1.2], [0, 0.1, 0], CONCRETE, CONCRETE_PAINT)]
H = 9.0
for i, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1))):
    _mast.append(limb(f"chord_{i}", [sx * 0.4, 0.2, sz * 0.4], [sx * 0.12, H, sz * 0.12], 0.035, PAINT_BLUE, paint=plates(0.4, 0.5)))
for k in range(12):
    y0 = 0.2 + k * (H - 0.4) / 12.0
    y1 = y0 + (H - 0.4) / 12.0
    w0 = 0.4 - 0.28 * (y0 / H)
    w1 = 0.4 - 0.28 * (y1 / H)
    _mast.append(limb(f"x_{k}a", [w0, y0, w0], [-w1, y1, w1], 0.015, PAINT_BLUE))
    _mast.append(limb(f"x_{k}b", [-w0, y0, -w0], [w1, y1, -w1], 0.015, PAINT_BLUE))
    _mast.append(limb(f"x_{k}c", [w0, y0, -w0], [w1, y1, w1], 0.015, PAINT_BLUE))
    _mast.append(limb(f"x_{k}d", [-w0, y0, w0], [-w1, y1, -w1], 0.015, PAINT_BLUE))
_mast += [
    box("dish_panel", [0.5, 0.8, 0.12], [0.3, 6.0, 0.0], OFFWHITE, plates(0.25, 0.3), rot=[0, 45, 0]),
    box("dish_panel_b", [0.5, 0.8, 0.12], [-0.3, 7.0, 0.0], OFFWHITE, plates(0.25, 0.3), rot=[0, -45, 0]),
    box("cap", [0.36, 0.08, 0.36], [0, H - 0.02, 0], STEEL_DK),
    cyl("beacon_mount", 0.08, 0.3, [0, H + 0.15, 0], STEEL_DK),
    {"name": "beacon", "shape": "sphere", "size": [0.22, 0.22, 0.22], "position": [0, H + 0.36, 0], "color": RED, "material": LIT(RED, 6)},
]
SPECS["antenna_mast"] = spec("Antenna Mast", _mast, budget=6000, detail=320, blend=0.04)

# ---- Shipping container: corrugated, doors with locking bars, stencil band.
SPECS["container"] = spec("Container", [
    box("shell", [6.06, 2.59, 2.44], [0, 1.295, 0], "#3d5f86", corrugated(0.14)),
    box("frame_b", [6.1, 0.12, 2.48], [0, 0.06, 0], STEEL_DK, plates(1.0, 1.0)),
    box("frame_t", [6.1, 0.1, 2.48], [0, 2.54, 0], STEEL_DK, plates(1.0, 0.6)),
    *[box(f"post_{i}", [0.14, 2.6, 0.14], [sx * 3.0, 1.3, sz * 1.19], STEEL_DK)
      for i, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1)))],
    box("doors", [0.04, 2.4, 2.3], [3.04, 1.3, 0], "#3d5f86", plates(1.15, 0.7)),
    *[box(f"lockbar_{i}", [0.05, 2.3, 0.05], [3.08, 1.3, -0.9 + i * 0.6], STEEL) for i in range(4)],
    box("hazard_band", [6.07, 0.25, 2.45], [0, 2.2, 0], YELLOW, hazard(0.4)),
    box("stencil", [2.4, 0.5, 0.02], [-0.8, 1.35, 1.23], OFFWHITE,
        "const g = s.tiles(x * size[0], y * size[1], 0.16, 0.05); const on = g.r > 0.4 && M.abs(y) < 0.32 ? 1 : 0; return { color: on ? s.rgb('#dcd6c4') : s.rgb('#3d5f86'), roughness: 0.8 }"),
], budget=4000, detail=256)

# ---- Jersey barrier: concrete, hazard-striped.
SPECS["barrier"] = spec("Barrier", [
    {"name": "body", "shape": "extrude", "size": [0.6, 0.82, 2.0], "position": [0, 0.41, 0], "color": CONCRETE,
     "profile": [[-0.3, 0], [0.3, 0], [0.26, 0.1], [0.1, 0.32], [0.08, 1.0], [-0.08, 1.0], [-0.1, 0.32], [-0.26, 0.1]],
     "paint": CONCRETE_PAINT},
    box("stripe", [0.22, 0.25, 2.0], [0, 0.62, 0], YELLOW, hazard(0.3)),
    box("reflector", [0.05, 0.08, 0.12], [0.06, 0.78, 0.8], "#ff7a1a", material=LIT("#ff7a1a", 2.5)),
], budget=1500, detail=160)

# ---- Floodlight: a work light on a pole, emissive face (pair with a light shaft in the level).
SPECS["floodlight"] = spec("Floodlight", [
    box("foot", [0.6, 0.12, 0.6], [0, 0.06, 0], STEEL_DK, plates(0.3)),
    cyl("pole", 0.06, 3.0, [0, 1.6, 0], STEEL_DK, BRUSHED),
    box("bracket", [0.9, 0.08, 0.08], [0, 3.1, 0], STEEL_DK),
    *[box(f"head_{i}", [0.4, 0.3, 0.22], [sx * 0.35, 3.1, 0.12], STEEL_DK, plates(0.2, 0.4), rot=[-25, 0, 0],
          children=[box(f"lens_{i}", [0.34, 0.24, 0.02], [0, 0, 0.115], LAMP, material=LIT(LAMP, 6))])
      for i, sx in enumerate((1, -1))],
    limb("cable", [0.05, 2.9, -0.05], [0.25, 0.12, -0.25], 0.012, BLACK, via=[0.3, 1.0, -0.4]),
], budget=2500)

# ---- Transformer / generator: cooling fins, warning plate, cable runs.
SPECS["generator"] = spec("Generator", [
    box("pad", [2.4, 0.2, 1.8], [0, 0.1, 0], CONCRETE, CONCRETE_PAINT),
    box("core", [1.6, 1.5, 1.1], [0, 0.95, 0], "#4b5e4f", plates(0.5, 0.9), bevel=0.03),
    *[box(f"fin_{i}", [0.04, 1.2, 0.3], [-0.7 + i * 0.1, 0.9, 0.7], "#3f4f43", plates(0.3, 1.0)) for i in range(15)],
    *[box(f"finb_{i}", [0.04, 1.2, 0.3], [-0.7 + i * 0.1, 0.9, -0.7], "#3f4f43", plates(0.3, 1.0)) for i in range(15)],
    *[cyl(f"bushing_{i}", 0.07, 0.45, [-0.45 + i * 0.45, 1.92, 0], "#c9c2b0", detail=10,
          paint="const st = s.stripes(y * size[1], 0.06, 0.5); return { color: s.shade(base, 0.7 + st * 0.35), bump: st * 0.006, roughness: 0.3 }") for i in range(3)],
    box("warning", [0.5, 0.35, 0.02], [0.4, 1.1, 0.56], YELLOW,
        "const tri = M.abs(x) * 2 < (y + 0.5) * 0.9 && y > -0.35 ? 1 : 0; return { color: tri ? s.rgb('#16171a') : base, roughness: 0.6 }"),
    limb("cable_a", [-0.45, 2.1, 0], [-1.3, 0.2, 0.6], 0.035, BLACK, via=[-1.4, 2.0, 0.3]),
    limb("cable_b", [0.45, 2.1, 0], [1.3, 0.2, -0.6], 0.035, BLACK, via=[1.5, 1.8, -0.2]),
    box("status", [0.08, 0.08, 0.02], [-0.5, 1.4, 0.56], "#ff9a1a", material=LIT("#ff9a1a", 4)),
], budget=5000)

# ---- Subway car: the station's centrepiece. Lit interior through the windows, doors, bogies.
_car_L, _car_W, _car_H = 16.0, 2.9, 3.0
SPECS["subway_car"] = spec("Subway Car", [
    box("body", [_car_W, _car_H - 0.6, _car_L], [0, 0.6 + (_car_H - 0.6) / 2, 0], "#8a9098", plates(1.6, 0.7), bevel=0.06),
    box("roof", [_car_W - 0.3, 0.25, _car_L - 0.3], [0, _car_H + 0.12, 0], STEEL_DK, corrugated(0.3)),
    box("stripe", [_car_W + 0.02, 0.18, _car_L - 0.4], [0, 1.25, 0], "#d9331f",
        "const w = s.worn(x * size[0], y * size[1], z * size[2], 8, 0.7); return { color: s.blend(base, s.rgb('#6a6e74'), w * 0.6), roughness: 0.5 }"),
    *[box(f"win_{side}", [0.04, 0.85, _car_L - 1.6], [sx * (_car_W / 2 + 0.005), 2.15, 0], "#cfc4a8", windows(1.05, 0.15))
      for side, sx in (("l", -1), ("r", 1))],
    *[box(f"door_{side}{k}", [0.05, 2.0, 1.3], [sx * (_car_W / 2 + 0.01), 1.75, -5.0 + k * 5.0], "#6e747c",
          "const seam = M.abs(z) < 0.015 ? 0 : 1; const w = s.tiles(z * size[2], y * size[1] - 0.25, 0.6, 0.02);"
          " return { color: seam ? s.shade(base, 0.9 + w.r * 0.1) : s.rgb('#0a0b0d'), roughness: 0.4, metalness: 0.5 }")
      for side, sx in (("l", -1), ("r", 1)) for k in range(3)],
    box("cab_glass", [_car_W - 0.6, 0.9, 0.05], [0, 2.2, _car_L / 2 + 0.01], "#20262e",
        "return { color: base, roughness: 0.05, metalness: 0.2 }"),
    *[box(f"headlamp_{i}", [0.25, 0.12, 0.05], [sx * 0.95, 1.1, _car_L / 2 + 0.02], LAMP, material=LIT(LAMP, 6)) for i, sx in enumerate((1, -1))],
    *[box(f"tail_{i}", [0.2, 0.1, 0.05], [sx * 0.95, 1.1, -_car_L / 2 - 0.02], RED, material=LIT(RED, 4)) for i, sx in enumerate((1, -1))],
    box("skirt", [_car_W - 0.2, 0.35, _car_L - 1.0], [0, 0.45, 0], BLACK, plates(0.8, 1.0)),
    *[box(f"bogie_{i}", [2.0, 0.45, 2.6], [0, 0.25, sz * 5.6], "#1d1f23", plates(0.4, 1.0)) for i, sz in enumerate((1, -1))],
    *[cyl(f"wheel_{i}{j}", 0.38, 0.12, [sx * 0.75, 0.38, sz * 5.6 + dz], "#2a2c30", rot=[0, 0, 90], detail=18)
      for i, sz in enumerate((1, -1)) for j, (sx, dz) in enumerate(((1, 0.8), (-1, 0.8), (1, -0.8), (-1, -0.8)))],
    box("number", [0.6, 0.25, 0.02], [0.8, 2.85, _car_L / 2 + 0.005], "#ffb43a",
        "const g = s.tiles(x * size[0], y * size[1], 0.06, 0.02); return { color: g.r > 0.5 && M.abs(y) < 0.35 ? base : s.rgb('#120d06'), emissive: g.r > 0.5 && M.abs(y) < 0.35 ? 1 : 0 }",
        material=LIT("#ffb43a", 2.5)),
], budget=9000, detail=320, crease=35)

# ---- Hover car: a small flying vehicle for the traffic lanes.
SPECS["hover_car"] = spec("Hover Car", [
    {"name": "hull", "shape": "loft", "size": [1.9, 0.8, 4.4], "position": [0, 0.6, 0], "color": "#2c313a",
     "stations": [
         {"at": 0.0, "profile": [[0, 0.1], [0.7, 0.15], [0.85, 0.45], [0.6, 0.7], [0, 0.72]]},
         {"at": 0.35, "profile": [[0, 0.0], [0.95, 0.1], [1.0, 0.5], [0.7, 0.95], [0, 1.0]]},
         {"at": 0.8, "profile": [[0, 0.05], [0.95, 0.1], [1.0, 0.45], [0.8, 0.7], [0, 0.75]]},
         {"at": 1.0, "profile": [[0, 0.2], [0.6, 0.25], [0.7, 0.45], [0.5, 0.55], [0, 0.56]]}],
     "paint": plates(0.7, 0.4)},
    box("canopy", [1.3, 0.35, 1.4], [0, 1.05, 0.15], "#0e1218", "return { color: base, roughness: 0.05, metalness: 0.3 }", rot=[-8, 0, 0]),
    *[cyl(f"thruster_{i}", 0.28, 0.35, [sx * 0.95, 0.35, sz * 1.4], "#1a1d22", rot=[0, 0, 0], detail=16,
          children=[cyl(f"glow_{i}", 0.2, 0.04, [0, -0.19, 0], "#7fd4ff", material=LIT("#7fd4ff", 5), detail=16)])
      for i, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1)))],
    *[box(f"head_{i}", [0.3, 0.08, 0.2], [sx * 0.45, 0.72, 2.0], LAMP, material=LIT(LAMP, 7)) for i, sx in enumerate((1, -1))],
    box("tail_bar", [1.2, 0.07, 0.2], [0, 0.85, -2.05], RED, material=LIT(RED, 5)),
], budget=4000, detail=224, crease=45, blend=0.02)

# ---- Pipe rack: a run of pipes on stands, for rooftop edges and tunnel walls.
_rack = []
for i, z in enumerate((-2.4, 0, 2.4)):
    _rack += [box(f"stand_{i}", [0.1, 1.0, 0.1], [0.45, 0.5, z], STEEL_DK), box(f"standb_{i}", [0.1, 1.0, 0.1], [-0.45, 0.5, z], STEEL_DK),
              box(f"cross_{i}", [1.1, 0.08, 0.12], [0, 0.95, z], STEEL_DK)]
for j, (x, r, c, p) in enumerate(((-0.3, 0.14, STEEL, BRUSHED), (0.0, 0.1, "#6b5a4a", None), (0.28, 0.16, PAINT_BLUE, plates(1.2, 0.5)))):
    part = cyl(f"pipe_{j}", r, 6.0, [x, 0.99 + r, 0], c, p, rot=[90, 0, 0], detail=14)
    if c == "#6b5a4a":
        part["material"] = "rust"
    _rack.append(part)
    _rack.append(cyl(f"flange_{j}", r + 0.04, 0.06, [x, 0.99 + r, 1.2], STEEL_DK, rot=[90, 0, 0], detail=14))
_rack.append(cyl("valve_stem", 0.025, 0.3, [0.28, 1.42, -1.0], STEEL_DK, detail=8))
_rack.append(cyl("valve_wheel", 0.16, 0.04, [0.28, 1.57, -1.0], "#c8321f", detail=14))
SPECS["pipe_rack"] = spec("Pipe Rack", _rack, budget=3500)

# ---- Infrastructure (owner: "I was thinking about pipes and power lines and stuff like that").
# The hardware the game's generated cable and pipe runs hang from; the runs themselves are built
# in Godot (scripts/city/city_lines.gd) so they can span any gap.

# Power pylon: a tapering lattice tower with three crossarms and insulator strings. ~24 m.
_py = [box("footing", [5.0, 0.4, 5.0], [0, 0.2, 0], CONCRETE, CONCRETE_PAINT)]
PH = 24.0
def _w(y):  # half-width of the lattice at height y
    return 2.2 - 1.7 * min(y / PH, 1.0)
for i, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1))):
    _py.append(limb(f"leg_{i}", [sx * _w(0.4), 0.4, sz * _w(0.4)], [sx * _w(PH), PH, sz * _w(PH)], 0.09, STEEL_DK, paint=plates(0.5, 0.4)))
N = 10
for k in range(N):
    y0 = 0.4 + k * (PH - 0.4) / N
    y1 = y0 + (PH - 0.4) / N
    a, b = _w(y0), _w(y1)
    for side, (p0, p1) in enumerate((([a, a], [-b, b]), ([-a, -a], [b, -b]), ([a, -a], [b, b]), ([-a, a], [-b, -b]))):
        _py.append(limb(f"brace_{k}_{side}", [p0[0], y0, p0[1]], [p1[0], y1, p1[1]], 0.04, STEEL_DK))
    for side, (p0, p1) in enumerate((([a, a], [-a, a]), ([a, -a], [-a, -a]), ([a, a], [a, -a]), ([-a, a], [-a, -a]))):
        _py.append(limb(f"ring_{k}_{side}", [p0[0], y0, p0[1]], [p1[0], y0, p1[1]], 0.035, STEEL_DK))
for j, (y, span) in enumerate(((PH * 0.62, 5.5), (PH * 0.8, 4.5), (PH * 0.97, 3.5))):
    _py.append(box(f"arm_{j}", [span * 2, 0.35, 0.5], [0, y, 0], STEEL_DK, plates(0.6, 0.3)))
    for sx in (1, -1):
        _py.append(limb(f"strut_{j}_{sx}", [sx * _w(y - 2.0), y - 2.0, 0], [sx * span * 0.8, y - 0.15, 0], 0.05, STEEL_DK))
        _py.append(cyl(f"insulator_{j}_{sx}", 0.12, 1.4, [sx * (span - 0.25), y - 0.85, 0], "#9fc3c8", detail=10,
                       paint="const st = s.stripes(y * size[1], 0.12, 0.55); return { color: s.shade(base, 0.6 + st * 0.5), bump: st * 0.02, roughness: 0.15 }"))
_py.append(box("warning_plate", [0.6, 0.6, 0.03], [0, 2.4, _w(2.4) + 0.06], YELLOW,
               "const tri = M.abs(x) * 2 < (y + 0.5) * 0.9 && y > -0.35 ? 1 : 0; return { color: tri ? s.rgb('#16171a') : base }"))
_py.append({"name": "beacon", "shape": "sphere", "size": [0.35, 0.35, 0.35], "position": [0, PH + 0.6, 0], "color": RED, "material": LIT(RED, 6)})
_py.append(cyl("beacon_post", 0.06, 0.5, [0, PH + 0.25, 0], STEEL_DK))
_py.append(box("top_cap", [1.2, 0.2, 1.2], [0, PH, 0], STEEL_DK))
SPECS["power_pylon"] = spec("Power Pylon", _py, budget=9000, detail=400, blend=0.12, crease=30)

# Utility pole: concrete pole, two crossarms with insulators, a transformer can, a street lamp.
SPECS["utility_pole"] = spec("Utility Pole", [
    {"name": "pole", "shape": "cylinder", "size": [0.36, 10.0, 0.36], "position": [0, 5.0, 0], "color": CONCRETE, "taper": 0.6, "detail": 12, "paint": CONCRETE_PAINT},
    box("arm_a", [2.6, 0.14, 0.14], [0, 9.3, 0], STEEL_DK, plates(0.4, 0.3)),
    box("arm_b", [2.0, 0.14, 0.14], [0, 8.4, 0], STEEL_DK, plates(0.4, 0.3)),
    *[cyl(f"ins_a{i}", 0.06, 0.3, [x, 9.52, 0], "#9fc3c8", detail=8,
          paint="const st = s.stripes(y * size[1], 0.07, 0.55); return { color: s.shade(base, 0.6 + st * 0.5), bump: st * 0.01, roughness: 0.15 }")
      for i, x in enumerate((-1.2, -0.45, 0.45, 1.2))],
    *[cyl(f"ins_b{i}", 0.06, 0.3, [x, 8.62, 0], "#9fc3c8", detail=8) for i, x in enumerate((-0.9, 0.9))],
    cyl("transformer", 0.32, 1.0, [0.38, 7.2, 0], "#55605a", plates(0.4, 0.6), detail=14),
    box("transformer_strap", [0.2, 0.9, 0.12], [0.18, 7.2, 0], STEEL_DK),
    limb("drop_a", [0.38, 7.7, 0], [0.9, 8.62, 0], 0.012, BLACK, via=[0.7, 7.9, 0]),
    limb("lamp_arm", [0, 6.2, 0.15], [0, 6.6, 1.7], 0.05, STEEL_DK, via=[0, 6.8, 0.6]),
    box("lamp_head", [0.35, 0.12, 0.6], [0, 6.55, 1.8], STEEL_DK, children=[box("lamp_lens", [0.28, 0.02, 0.5], [0, -0.07, 0], LAMP, material=LIT(LAMP, 6))]),
    box("tag", [0.3, 0.4, 0.02], [0, 2.4, 0.17], YELLOW, hazard(0.12)),
], budget=4000, detail=320, blend=0.03)

# Wall junction box: a cabinet with conduits running up and down out of it.
SPECS["junction_box"] = spec("Junction Box", [
    box("backplate", [1.2, 1.6, 0.06], [0, 1.6, 0.03], STEEL_DK, plates(0.4, 0.6)),
    box("cabinet", [1.0, 1.3, 0.38], [0, 1.6, 0.25], "#59626b", plates(0.5, 0.7), bevel=0.02),
    box("door_seam", [0.02, 1.2, 0.02], [0, 1.6, 0.445], BLACK),
    box("handle", [0.04, 0.2, 0.05], [0.12, 1.6, 0.46], STEEL),
    box("sticker", [0.3, 0.3, 0.01], [-0.25, 1.95, 0.445], YELLOW,
        "const tri = M.abs(x) * 2 < (y + 0.5) * 0.9 && y > -0.35 ? 1 : 0; return { color: tri ? s.rgb('#16171a') : base }"),
    box("lamp", [0.06, 0.06, 0.02], [0.35, 2.1, 0.445], "#ff9a1a", material=LIT("#ff9a1a", 4)),
    *[cyl(f"conduit_down_{i}", 0.04, 1.0, [x, 0.48, 0.18], STEEL, BRUSHED, detail=10) for i, x in enumerate((-0.3, -0.1, 0.2))],
    *[cyl(f"conduit_up_{i}", 0.05, 1.5, [x, 3.0, 0.15], STEEL, BRUSHED, detail=10) for i, x in enumerate((-0.25, 0.25))],
], budget=2500)

# Pipe bundle wall section: 4 m of four pipes on wall brackets, tiles end to end.
_pb = []
for i, z in enumerate((-1.6, 0.0, 1.6)):
    _pb.append(box(f"bracket_{i}", [0.1, 1.3, 0.6], [0, 0.65, z], STEEL_DK, plates(0.3, 0.6)))
for j, (y, r, c, mat) in enumerate(((0.2, 0.12, STEEL, None), (0.5, 0.15, "#4a5a4c", None), (0.85, 0.1, "#6b5a4a", "rust"), (1.15, 0.13, PAINT_BLUE, None))):
    part = cyl(f"pipe_{j}", r, 4.0, [0.12 + r, y, 0], c, BRUSHED if c == STEEL else plates(1.5, 0.5), rot=[90, 0, 0], detail=14)
    if mat:
        part["material"] = mat
        del part["paint"]
    _pb.append(part)
    _pb.append(cyl(f"clamp_{j}", r + 0.03, 0.08, [0.12 + r, y, 0.0], STEEL_DK, rot=[90, 0, 0], detail=14))
_pb.append(box("flow_band", [0.02, 0.1, 0.5], [0.12 + 0.3 + 0.01, 0.5, 1.0], YELLOW, hazard(0.08)))
SPECS["pipe_bundle"] = spec("Pipe Bundle", _pb, budget=3000, detail=256)

# Cable tray: a ladder tray with a fat bundle of cables, 4 m, tiles end to end.
SPECS["cable_tray"] = spec("Cable Tray", [
    box("rail_l", [0.04, 0.12, 4.0], [-0.3, 0.06, 0], STEEL, BRUSHED),
    box("rail_r", [0.04, 0.12, 4.0], [0.3, 0.06, 0], STEEL, BRUSHED),
    *[box(f"rung_{i}", [0.6, 0.03, 0.05], [0, 0.015, -1.8 + i * 0.4], STEEL) for i in range(10)],
    *[cyl(f"cable_{k}", 0.035, 4.0, [-0.2 + k * 0.08, 0.065 + (k % 2) * 0.04, 0], "#141518" if k % 3 else "#2b2f6a", rot=[90, 0, 0], detail=8)
      for k in range(6)],
], budget=1500, detail=256)

# ---- Route 2 (Sublevel) kit: the station, the relay, Wren's shop. -------------------------------
# Turnstile: a waist-high gate, vaultable (the level puts a vault-height bar under a row of them).
SPECS["turnstile"] = spec("Turnstile", [
    box("cabinet", [0.32, 1.0, 1.3], [0, 0.5, 0], "#7b818a", plates(0.4, 0.8), bevel=0.02),
    box("top", [0.36, 0.05, 1.34], [0, 1.02, 0], STEEL, BRUSHED),
    box("reader", [0.2, 0.06, 0.24], [0, 1.07, 0.45], BLACK, "return { color: base, roughness: 0.2 }"),
    box("reader_lamp", [0.12, 0.02, 0.06], [0, 1.1, 0.45], RED, material=LIT(RED, 4)),
    limb("arm", [0.16, 0.85, -0.1], [0.75, 0.85, -0.1], 0.025, STEEL, paint=BRUSHED),
    box("hub", [0.06, 0.16, 0.16], [0.18, 0.85, -0.1], STEEL_DK),
    box("stencil", [0.02, 0.18, 0.7], [0.17, 0.55, 0], YELLOW, hazard(0.12)),
], budget=1500, detail=160)

# Relay cabinet: Cadence's lane relay, a tall rack with a lit key bay. The thing route 2 robs.
SPECS["relay_cabinet"] = spec("Relay Cabinet", [
    box("plinth", [1.6, 0.15, 1.0], [0, 0.075, 0], CONCRETE, CONCRETE_PAINT),
    box("rack", [1.4, 2.6, 0.9], [0, 1.45, 0], "#2a2e36", plates(0.45, 0.6), bevel=0.02),
    *[box(f"blade_{i}", [1.2, 0.16, 0.04], [0, 0.55 + i * 0.22, 0.46], "#1a1c21",
          "const st = s.stripes(x * size[0], 0.05, 0.5); return { color: s.shade(base, 0.8 + st * 0.3), bump: st * 0.004, roughness: 0.5 }")
      for i in range(8)],
    *[box(f"led_{i}", [0.03, 0.03, 0.02], [-0.5 + (i % 4) * 0.12, 0.55 + (i // 4) * 0.66, 0.485], "#bfe0ff", material=LIT("#bfe0ff", 5)) for i in range(12)],
    box("key_bay", [0.6, 0.35, 0.05], [0, 2.4, 0.47], BLACK),
    box("key", [0.4, 0.12, 0.06], [0, 2.4, 0.49], "#e01a2b", material=LIT("#e01a2b", 7)),
    box("crown", [1.44, 0.1, 0.94], [0, 2.8, 0], STEEL, BRUSHED),
    *[limb(f"trunk_{i}", [-0.5 + i * 0.5, 2.85, -0.2], [-0.5 + i * 0.5, 4.2, -0.6], 0.06, BLACK, via=[-0.5 + i * 0.5, 3.6, -0.1]) for i in range(3)],
    box("label", [0.5, 0.12, 0.02], [0.35, 2.68, 0.47], OFFWHITE,
        "const g = s.tiles(x * size[0], y * size[1], 0.05, 0.02); return { color: g.r > 0.5 && M.abs(y) < 0.3 ? s.rgb('#1b1b1b') : base }"),
], budget=4000, detail=224)

# Workbench: Wren's bench, with a vice, an anglepoise lamp, tools, a screen and a spare Pacer forearm.
SPECS["workbench"] = spec("Workbench", [
    box("top", [2.4, 0.08, 0.9], [0, 0.92, 0], "#6b5a4a",
        "const g = s.fbm(x * 9, z * 3, 1, 4); return { color: s.shade(base, 0.75 + g * 0.35), roughness: 0.8 }"),
    *[box(f"leg_{i}", [0.07, 0.9, 0.07], [sx * 1.12, 0.45, sz * 0.38], STEEL_DK) for i, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1)))],
    box("shelf", [2.3, 0.04, 0.8], [0, 0.25, 0], STEEL_DK, plates(0.5, 0.8)),
    box("crate", [0.6, 0.35, 0.5], [-0.7, 0.45, 0], "#3d5f86", corrugated(0.08)),
    box("vice", [0.2, 0.18, 0.25], [1.0, 1.05, 0.3], "#3e5878", plates(0.2, 0.4)),
    # The anglepoise: a post up from the back edge, an arm out over the bench, the shade hanging
    # open-side down over the work.
    limb("lamp_post", [-0.95, 0.96, -0.32], [-0.95, 1.55, -0.32], 0.025, STEEL_DK),
    limb("lamp_arm", [-0.95, 1.55, -0.32], [-0.6, 1.62, -0.05], 0.022, STEEL_DK),
    {"name": "lamp_head", "shape": "cone", "size": [0.26, 0.18, 0.26], "position": [-0.6, 1.55, -0.05], "color": STEEL_DK, "taper": 0.35, "detail": 16},
    box("lamp_bulb", [0.12, 0.03, 0.12], [-0.6, 1.47, -0.05], LAMP, material=LIT(LAMP, 6)),
    limb("forearm", [-0.2, 1.0, 0.1], [0.5, 1.0, -0.05], 0.06, "#c9c6bd", paint=plates(0.15, 0.4)),
    box("wrist_lamp", [0.05, 0.05, 0.05], [0.5, 1.06, -0.05], "#4dff7a", material=LIT("#4dff7a", 4)),
    *[box(f"tool_{i}", [0.03, 0.02, 0.28], [0.1 + i * 0.08, 0.97, 0.3], STEEL, BRUSHED) for i in range(4)],
    box("screen", [0.5, 0.32, 0.04], [0.3, 1.12, -0.38], "#0d1a14",
        "const sl = s.stripes(y * size[1], 0.02, 0.5); return { color: s.blend(base, s.rgb('#3cff9a'), sl * 0.35), emissive: sl * 0.5 }",
        material=LIT("#3cff9a", 1.5)),
], budget=3500, detail=192)

# Tunnel lamp: a caged bulkhead light for tunnel walls (pair with a lamp light in the level).
SPECS["tunnel_lamp"] = spec("Tunnel Lamp", [
    box("plate", [0.3, 0.4, 0.06], [0, 0, 0.03], STEEL_DK, plates(0.2, 0.6)),
    cyl("glass", 0.1, 0.22, [0, 0, 0.14], LAMP, rot=[90, 0, 0], material=LIT(LAMP, 7), detail=14),
    *[box(f"cage_{i}", [0.02, 0.26, 0.02], [-0.09 + i * 0.06, 0, 0.26], STEEL_DK) for i in range(4)],
], budget=600, detail=128)

# ---- Route 2 station kit (owner's reference: a curved metro station, two side platforms, yellow
# railings and edge strips, grey service doors, small teal seats). ------------------------------
_rail = []
for i, x in enumerate((-1.95, -0.65, 0.65, 1.95)):
    _rail.append(cyl(f"post_{i}", 0.035, 1.05, [x, 0.525, 0], YELLOW, BRUSHED, detail=10))
_rail += [
    cyl("top_rail", 0.04, 4.0, [0, 1.06, 0], YELLOW, BRUSHED, rot=[0, 0, 90], detail=10),
    cyl("mid_rail", 0.03, 4.0, [0, 0.55, 0], YELLOW, BRUSHED, rot=[0, 0, 90], detail=10),
    *[box(f"foot_{i}", [0.14, 0.04, 0.14], [x, 0.02, 0], STEEL_DK) for i, x in enumerate((-1.95, -0.65, 0.65, 1.95))],
]
SPECS["railing"] = spec("Railing", _rail, budget=1500, detail=200, blend=0.02)

SPECS["metro_seat"] = spec("Metro Seat", [
    box("pod", [0.55, 0.45, 0.5], [0, 0.225, 0], "#1fa3b5", "return { color: base, roughness: 0.35 }", bevel=0.06),
    box("back", [0.55, 0.45, 0.12], [0, 0.62, -0.2], "#1fa3b5", "return { color: base, roughness: 0.35 }", bevel=0.05),
], budget=800, detail=160)

SPECS["service_door"] = spec("Service Door", [
    box("frame", [1.2, 2.3, 0.08], [0, 1.15, 0.04], "#8d9196", plates(0.6, 0.4)),
    box("leaf", [1.0, 2.1, 0.06], [0, 1.05, 0.1], "#a7abb0", plates(1.2, 0.3)),
    box("grille", [0.6, 0.9, 0.02], [0, 1.3, 0.135], "#6b7076",
        "const st = s.stripes(y * size[1], 0.05, 0.55); return { color: st > 0.5 ? s.shade(base, 1.15) : s.rgb('#1a1c1f'), bump: st * 0.006, roughness: 0.6 }"),
    box("plate", [0.16, 0.2, 0.02], [0.3, 1.95, 0.135], "#e06a1f", "return { color: base, roughness: 0.5 }"),
    box("handle", [0.04, 0.16, 0.05], [0.38, 1.05, 0.15], STEEL_DK),
], budget=1200, detail=200)

# ---- Metro car: a rounded modern metro (owner's reference), worn down. Silver body, a black
# face mask round the windscreen, a dark window band, red tail lamps. Faces +z (the cab at +z).
_mL, _mW, _mH = 16.0, 2.9, 3.3
_prof = [[0, 0.0], [0.9, 0.0], [1.0, 0.1], [1.0, 0.78], [0.9, 0.95], [0.55, 1.0], [0, 1.0]]
_nose = [[0, 0.06], [0.82, 0.06], [0.9, 0.16], [0.88, 0.74], [0.74, 0.88], [0.45, 0.93], [0, 0.93]]
_tip = [[0, 0.16], [0.6, 0.16], [0.68, 0.3], [0.64, 0.66], [0.5, 0.78], [0.3, 0.8], [0, 0.8]]
SILVER = "#a4a9ae"
SPECS["metro_car"] = spec("Metro Car", [
    {"name": "body", "shape": "loft", "size": [_mW, _mH - 0.55, _mL], "position": [0, 0.55 + (_mH - 0.55) / 2, 0], "color": SILVER,
     "stations": [{"at": 0.0, "profile": _prof}, {"at": 0.86, "profile": _prof}, {"at": 0.95, "profile": _nose}, {"at": 1.0, "profile": _tip}],
     "paint": ("const u = z * size[2]; const v = y * size[1];"
               " const seam = s.step(0.47, 0.5, M.abs(M.sin(u * 0.55)));"
               " const g = s.step(0.5, 0.85, s.fbm(u * 0.4, v * 3.0, x * 2.0, 4)) * 0.6 + s.step(-0.1, 0.5, -y) * 0.35;"
               " let c = s.shade(base, 0.92 - seam * 0.1); c = s.blend(c, s.rgb('#2a2620'), g * 0.55);"
               " return { color: c, roughness: 0.35 + g * 0.4, metalness: 0.4 }")},
    *[box(f"band_{sd}", [0.04, 0.95, _mL * 0.8], [sx * (_mW / 2 + 0.005), 2.25, -0.6], "#0d0f12",
          "const st = s.stripes(z * size[2], 1.6, 0.86); return { color: st > 0.5 ? s.rgb('#1b2129') : s.rgb('#08090b'), roughness: 0.15, metalness: 0.2 }")
      for sd, sx in (("l", -1), ("r", 1))],
    *[box(f"door_{sd}{k}", [0.05, 2.0, 1.3], [sx * (_mW / 2 + 0.01), 1.7, -5.2 + k * 4.6], "#7f858b",
          "const seam = M.abs(z) < 0.015 ? 0 : 1; return { color: seam ? base : s.rgb('#0a0b0d'), roughness: 0.4, metalness: 0.5 }")
      for sd, sx in (("l", -1), ("r", 1)) for k in range(3)],
    box("mask", [_mW * 0.74, 1.5, 0.36], [0, 2.0, _mL / 2 - 0.02], "#07080a", "return { color: base, roughness: 0.08, metalness: 0.3 }", bevel=0.12),
    box("windscreen", [_mW * 0.56, 0.8, 0.06], [0, 2.25, _mL / 2 + 0.17], "#1b2530", "return { color: base, roughness: 0.03, metalness: 0.4 }"),
    box("sign", [0.8, 0.14, 0.03], [0, 2.78, _mL / 2 + 0.18], "#ff9a2a", material=LIT("#ff9a2a", 2.0)),
    *[box(f"head_{i}", [0.22, 0.3, 0.05], [sx * 0.82, 1.6, _mL / 2 + 0.17], LAMP, material=LIT(LAMP, 7)) for i, sx in enumerate((1, -1))],
    *[box(f"tail_{i}", [0.16, 0.22, 0.05], [sx * 1.05, 1.55, -_mL / 2 - 0.01], RED, material=LIT(RED, 4)) for i, sx in enumerate((1, -1))],
    box("skirt", [_mW - 0.25, 0.4, _mL - 1.2], [0, 0.42, 0], "#1c1e21", plates(0.8, 1.0)),
    box("coupler", [0.3, 0.25, 0.6], [0, 0.75, _mL / 2 + 0.05], "#2a2c30"),
    *[box(f"bogie_{i}", [2.1, 0.5, 2.6], [0, 0.28, sz * 5.4], "#18191c", plates(0.4, 1.0)) for i, sz in enumerate((1, -1))],
], budget=9000, detail=320, crease=35, blend=0.03)


# ---- Station wall kit (route 2 ref: a lived-in metro, panel cladding, screens, cameras, cabinets;
# dystopian: grimed, some panels missing, screens dead or showing only a cold glow). -------------
# Cladding: a 4.8 m run of four enamel panels over a dark kick strip, with a vent grille in one.
PANEL = ("const u = x * size[0]; const v = y * size[1];"
         " const seam = s.step(0.985, 1.0, M.abs(M.sin(u * M.PI / 1.2)));"
         " const g = s.step(0.45, 0.8, s.fbm(u * 1.5, v * 2.5, 2, 4)) * 0.5 + s.step(-0.1, 0.5, -y) * 0.4;"
         " const streak = s.step(0.5, 0.8, s.fbm(u * 12, v * 0.4, 5, 3)) * s.step(0.0, 0.5, y) * 0.35;"
         " let c = s.blend(base, s.rgb('#3a352c'), g * 0.6 + streak);"
         " c = s.blend(c, s.rgb('#121314'), seam);"
         " return { color: c, bump: -seam * 0.004, roughness: 0.3 + g * 0.5, metalness: 0.05 }")
SPECS["wall_panels"] = spec("Wall Panels", [
    box("panels", [4.8, 2.3, 0.05], [0, 1.55, 0.025], "#b9b6ad", PANEL),
    box("kick", [4.8, 0.4, 0.07], [0, 0.2, 0.035], "#2b2d31", plates(1.2, 1.0)),
    box("cap", [4.8, 0.06, 0.1], [0, 2.73, 0.05], "#5b6068", BRUSHED),
    box("vent", [0.7, 0.4, 0.02], [1.8, 0.75, 0.06], "#3c4046",
        "const st = s.stripes(y * size[1], 0.05, 0.55); return { color: st > 0.5 ? s.shade(base, 1.2) : s.rgb('#0c0d0e'), bump: st * 0.005, roughness: 0.6 }"),
], budget=1400, detail=220)

# A ceiling-hung departure screen: dead dark glass with a faint cold scanline glow, on two rods.
SPECS["hung_screen"] = spec("Hung Screen", [
    box("case", [1.5, 0.5, 0.14], [0, 0, 0], "#202327", plates(0.5, 0.8), bevel=0.02),
    box("glass", [1.38, 0.38, 0.02], [0, 0, 0.075], "#0b1418",
        "const ln = s.stripes(y * size[1], 0.04, 0.5); return { color: base, emissive: '#3fa6c4', emissiveStrength: 0.25 + ln * 0.25, roughness: 0.05 }"),
    *[cyl(f"rod_{i}", 0.015, 0.7, [sx * 0.6, 0.6, 0], STEEL_DK, detail=8) for i, sx in enumerate((1, -1))],
], budget=700, detail=150)

SPECS["cctv"] = spec("CCTV Camera", [
    box("mount", [0.12, 0.16, 0.06], [0, 0, 0.03], STEEL_DK),
    limb("arm", [0, 0, 0.05], [0, -0.06, 0.22], 0.025, STEEL_DK),
    box("body", [0.13, 0.12, 0.3], [0, -0.1, 0.32], "#d5d3cc", plates(0.3, 0.7), bevel=0.03, rot=[-15, 0, 0]),
    box("hood", [0.16, 0.03, 0.34], [0, -0.03, 0.34], "#bfbdb6", rot=[-15, 0, 0]),
    box("led", [0.02, 0.02, 0.02], [0.04, -0.07, 0.47], RED, material=LIT(RED, 5)),
], budget=600, detail=120)

SPECS["pa_speaker"] = spec("PA Speaker", [
    box("bracket", [0.1, 0.12, 0.08], [0, 0, 0.04], STEEL_DK),
    cyl("horn", 0.13, 0.32, [0, -0.05, 0.22], "#c9c6bd", plates(0.3, 0.8), rot=[90, 0, 0], detail=18),
    cyl("mouth", 0.11, 0.02, [0, -0.05, 0.385], "#141516", rot=[90, 0, 0], detail=18),
], budget=500, detail=110)

SPECS["fire_cabinet"] = spec("Fire Cabinet", [
    box("box", [0.8, 1.0, 0.25], [0, 0.5, 0.125], "#a8231a", plates(0.8, 0.9), bevel=0.02),
    box("glass", [0.62, 0.5, 0.02], [0, 0.62, 0.26], "#22282c", "return { color: base, roughness: 0.05, metalness: 0.3 }"),
    cyl("reel", 0.2, 0.12, [0, 0.62, 0.18], "#c23a22", rot=[90, 0, 0], detail=16),
    box("stripe", [0.8, 0.08, 0.02], [0, 0.2, 0.26], YELLOW, hazard()),
], budget=800, detail=150)

SPECS["litter_bin"] = spec("Litter Bin", [
    cyl("can", 0.24, 0.8, [0, 0.4, 0], "#3d4a45", plates(0.4, 1.0), detail=18),
    cyl("lid", 0.26, 0.06, [0, 0.83, 0], "#2a2f2d", detail=18),
    cyl("slot", 0.15, 0.03, [0, 0.87, 0], "#0b0c0c", detail=14),
], budget=600, detail=120)

# Pictogram roundel (no words): a coloured disc with a white glyph. Arrow (way out) and a ring.
SPECS["roundel_exit"] = spec("Roundel Exit", [
    box("plate", [0.5, 0.5, 0.03], [0, 0, 0.015], "#1e8a4a", material=LIT("#1e8a4a", 0.8)),
    box("shaft", [0.24, 0.07, 0.01], [-0.03, 0, 0.035], "#f2f2ee", material=LIT("#f2f2ee", 1.2)),
    box("head_a", [0.13, 0.06, 0.01], [0.08, 0.04, 0.035], "#f2f2ee", material=LIT("#f2f2ee", 1.2), rot=[0, 0, -40]),
    box("head_b", [0.13, 0.06, 0.01], [0.08, -0.04, 0.035], "#f2f2ee", material=LIT("#f2f2ee", 1.2), rot=[0, 0, 40]),
], budget=300, detail=100)
SPECS["roundel_line"] = spec("Roundel Line", [
    cyl("disc", 0.32, 0.03, [0, 0, 0.015], "#e0b41c", rot=[90, 0, 0], material=LIT("#e0b41c", 0.8), detail=24),
    cyl("ring", 0.2, 0.01, [0, 0, 0.035], "#141414", rot=[90, 0, 0], detail=24),
    cyl("dot", 0.12, 0.012, [0, 0, 0.04], "#e0b41c", rot=[90, 0, 0], material=LIT("#e0b41c", 0.8), detail=24),
], budget=400, detail=110)

def main():
    os.makedirs(HERE, exist_ok=True)
    for key, s in SPECS.items():
        with open(os.path.join(HERE, key + ".spec.json"), "w") as f:
            json.dump(s, f, indent=1)
    print("wrote", len(SPECS), "specs to", HERE)


if __name__ == "__main__":
    main()
