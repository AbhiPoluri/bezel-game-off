"""Write the noir style's in-game materials (Godot .tres, shaders/noir/noir_surface.gdshader) and the import
settings of the packed textures (assets/art/noir/tex, from game_pack.py).

    python3 -I tools/blender/art_noir/game_materials.py

One material per name the chunks carry (build_city.py GM); the art hook binds them by name from the
manifest's "materials". Tune the look here, then re-run (no Blender needed).
"""
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
TEX = "res://assets/art/noir/tex/"
OUT = os.path.join(ROOT, "assets", "art", "noir", "materials")

COMMON = {
    "grime_tex": TEX + "grime.jpg", "leak_tex": TEX + "leak.jpg", "interiors": TEX + "interiors.png",
    "lit_warm": (1.0, 0.56, 0.22, 1.0), "lit_cool": (0.62, 0.86, 1.0, 1.0), "lit_energy": 2.6, "lit_share": 0.38,
    "cool_share": 0.1, "trim_col": (0.62, 0.58, 0.5, 1.0), "spandrel_col": (0.17, 0.11, 0.07, 1.0),
    "bounce_col": (1.0, 0.52, 0.22, 1.0), "bounce": 1.0, "bounce_height": 75.0, "halo": 0.4,
    "soot": 0.45, "dirt": 0.5, "wear": 0.5, "patches": 0.04,
    "canyon_col": (1.0, 0.55, 0.24, 1.0), "canyon_glow": 0.45, "canyon_height": 22.0, "canyon_density": 0.014, "haze_gain": 1.15,
}

MATS = {
    "noir_brick_red": dict(mode=0, a="Bricks082A", a_tile=(1.35, 1.35), b="Bricks077", b_tile=(1.65, 0.83), b_amount=0.25,
                           grime=0.5, leak=0.55, normal_strength=1.3, base_tint=(0.85, 0.64, 0.52, 1.0), saturation=0.6),
    "noir_brick_dark": dict(mode=0, a="Bricks056", a_tile=(1.0, 1.0), b="Bricks042", b_tile=(1.0, 1.0), b_amount=0.35,
                            grime=0.45, leak=0.5, normal_strength=1.3, base_tint=(0.72, 0.6, 0.54, 1.0), saturation=0.5),
    "noir_stone": dict(mode=0, a="Tiles143", a_tile=(2.4, 2.4), b="Bricks068", b_tile=(2.4, 2.4), b_amount=0.3,
                       grime=0.4, leak=0.4, normal_strength=1.0, base_tint=(0.74, 0.66, 0.56, 1.0), saturation=0.5),
    "noir_stucco": dict(mode=0, a="Plaster003", a_tile=(2.0, 2.0), b="PaintedPlaster016", b_tile=(2.2, 2.2), b_amount=0.3,
                        grime=0.4, leak=0.4, normal_strength=1.0, base_tint=(0.6, 0.55, 0.48, 1.0), saturation=0.55),
    "noir_roof": dict(mode=1, a="Asphalt025C", a_tile=(3.0, 3.0), b="Concrete044C", b_tile=(2.5, 2.5), b_amount=0.45,
                      grime=0.35, leak=0.0, wet=0.75, soot=0.0, dirt=0.0, wear=0.0, normal_strength=1.0, base_tint=(1.25, 1.18, 1.1, 1.0), tint_mix=0.35),
    "noir_iron": dict(mode=2, a="Metal022", a_tile=(1.5, 1.5), b="Rust009", b_tile=(1.2, 1.2), b_amount=0.5,
                      grime=0.3, leak=0.0, soot=0.0, dirt=0.3, wear=0.0, metallic=0.35, normal_strength=1.0, base_tint=(1.0, 1.0, 1.0, 1.0)),
    "noir_far": dict(mode=3, far_col=(0.36, 0.25, 0.2, 1.0), grime=0.0, leak=0.0, base_tint=(1.0, 1.0, 1.0, 1.0)),
}


def fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, tuple) and len(v) == 2:
        return "Vector2(%s, %s)" % (v[0], v[1])
    if isinstance(v, tuple) and len(v) == 4:
        return "Color(%s, %s, %s, %s)" % v
    raise ValueError(v)


def write_tres(name, spec):
    ext = [("Shader", "res://shaders/noir/noir_surface.gdshader")]
    params = {}
    p = dict(COMMON)
    p.update(spec)
    if "a" in p:
        p["a_col"] = TEX + p["a"] + "_col.jpg"
        p["a_nrm"] = TEX + p["a"] + "_nrm.jpg"
        p["b_col"] = TEX + p["b"] + "_col.jpg"
        p["b_nrm"] = TEX + p["b"] + "_nrm.jpg"
        p["a_orm"] = TEX + p["a"] + "_orm.jpg"
        p["b_orm"] = TEX + p["b"] + "_orm.jpg"
        del p["a"], p["b"]
    for k, v in p.items():
        if isinstance(v, str):
            ext.append(("Texture2D", v))
            params[k] = 'ExtResource("%d")' % len(ext)
        else:
            params[k] = fmt(v)
    lines = ['[gd_resource type="ShaderMaterial" load_steps=%d format=3]' % (len(ext) + 1), ""]
    for i, (t, path) in enumerate(ext):
        lines.append('[ext_resource type="%s" path="%s" id="%d"]' % (t, path, i + 1))
    lines += ["", "[resource]", 'resource_name = "%s"' % name, 'shader = ExtResource("1")']
    for k, v in params.items():
        lines.append("shader_parameter/%s = %s" % (k, v))
    with open(os.path.join(OUT, name + ".tres"), "w") as f:
        f.write("\n".join(lines) + "\n")


def write_emit():
    with open(os.path.join(OUT, "noir_emit.tres"), "w") as f:
        f.write('[gd_resource type="ShaderMaterial" load_steps=2 format=3]\n\n'
                '[ext_resource type="Shader" path="res://shaders/noir/noir_neon.gdshader" id="1"]\n\n'
                '[resource]\nresource_name = "noir_emit"\nshader = ExtResource("1")\nshader_parameter/energy = 3.2\n'
                'shader_parameter/flicker_share = 0.18\nshader_parameter/chase_speed = 3.0\n')


IMPORT = """[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=1
compress/high_quality=false
compress/lossy_quality=0.82
compress/normal_map=%d
mipmaps/generate=true
mipmaps/limit=-1
detect_3d/compress_to=0
"""


def write_imports():
    d = os.path.join(ROOT, "assets", "art", "noir", "tex")
    for f in sorted(os.listdir(d)):
        if f.endswith((".jpg", ".png")):
            path = os.path.join(d, f + ".import")
            if not os.path.exists(path):  # (Godot owns the file once it has imported it)
                with open(path, "w") as fh:
                    fh.write(IMPORT % (2 if "_nrm" in f else 0))


def main():
    os.makedirs(OUT, exist_ok=True)
    for n, s in MATS.items():
        write_tres(n, s)
    write_emit()
    write_imports()
    print("materials ->", OUT)


if __name__ == "__main__":
    main()
