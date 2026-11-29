"""Godot materials for the synthwave export materials (assets/art/synth/mat/<name>.tres), bound by
name over the chunks' imported ones (art manifest "materials"). Every one is a synth shader
(shaders/synth/): surfaces, windows, neon, holo, paint. 10 materials, 6 shaders.
    python3 -I tools/blender/art_synth/write_mats.py [res://dir/of/neon_field.png]"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = os.path.join(ROOT, "assets", "art", "synth", "mat")
T = "res://assets/art/synth/tex/"
FIELD = sys.argv[1] if len(sys.argv) > 1 else "res://assets/art/synth/city_8148/neon_field.png"
SH = "res://shaders/synth/"

SURF = {  # tile, metallic, rust, leaks, chips, edge_wear, wet, rough_scale
    "metal": ((3.0, 3.5), 0.6, 0.65, 0.5, 0.45, 0.7, 0.0, 0.9),
    "concrete": ((4.0, 4.0), 0.0, 0.12, 0.55, 0.1, 0.5, 0.0, 1.0),
    "panel": ((2.5, 2.5), 0.45, 0.7, 0.5, 0.3, 0.6, 0.0, 0.9),
    "roof": ((6.0, 6.0), 0.0, 0.08, 0.0, 0.0, 0.35, 1.0, 1.0),
    "trim": ((2.0, 2.0), 0.6, 0.5, 0.3, 0.55, 0.8, 0.0, 0.8),
}


def res(name, shader, tex, params):
    ext = [("Shader", SH + shader)] + [("Texture2D", p) for p in tex.values()]
    lines = [f'[gd_resource type="ShaderMaterial" load_steps={len(ext) + 1} format=3]', ""]
    for i, (t, p) in enumerate(ext, 1):
        lines.append(f'[ext_resource type="{t}" path="{p}" id="{i}"]')
    lines += ["", "[resource]", f'resource_name = "x_{name}"', 'shader = ExtResource("1")']
    for i, k in enumerate(tex, 2):
        lines.append(f'shader_parameter/{k} = ExtResource("{i}")')
    for k, v in params.items():
        lines.append(f"shader_parameter/{k} = {v}")
    open(os.path.join(OUT, name + ".tres"), "w").write("\n".join(lines) + "\n")


def v2(a):
    return f"Vector2({a[0]}, {a[1]})"


os.makedirs(OUT, exist_ok=True)
field = {"field_rect": "Vector4(-40, -40, 560, 560)", "field_y": "Vector2(-20, 120)"}
for n, (tile, met, rust, leaks, chips, edge, wet, rs) in SURF.items():
    res(n, "synth_surface.gdshader", {"albedo_tex": f"{T}{n}_c.jpg", "normal_tex": f"{T}{n}_n.jpg", "rough_tex": f"{T}{n}_r.jpg", "neon_field": FIELD},
        dict(field, tile=v2(tile), metallic=met, rust=rust, leaks=leaks, chips=chips, edge_wear=edge, wet=wet, rough_scale=rs,
             tex_contrast=0.35 if n == "roof" else 1.0))
res("win_glass", "synth_windows.gdshader", {"wall_tex": f"{T}metal_c.jpg", "wall_normal": f"{T}metal_n.jpg", "neon_field": FIELD},
    dict(field, style=0, bay=1.6, floor_h=3.5, lit=0.24, energy=1.7, wall_tile=v2((3.0, 3.5))))
res("win_punch", "synth_windows.gdshader", {"wall_tex": f"{T}concrete_c.jpg", "wall_normal": f"{T}concrete_n.jpg", "neon_field": FIELD},
    dict(field, style=1, bay=1.4, floor_h=3.1, lit=0.26, energy=1.6, wall_tile=v2((4.0, 4.0))))
res("neon", "synth_neon.gdshader", {}, {"energy": 4.5})
res("signs", "synth_holo.gdshader", {"atlas": f"{T}signs_e.png"}, {"energy": 2.6})
res("chevron", "synth_paint.gdshader", {"albedo_tex": f"{T}chevron_c.png", "neon_field": FIELD}, dict(field, glow=0.9))
print("wrote 10 materials to", OUT)
