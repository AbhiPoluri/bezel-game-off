"""Game-export side of the synthwave kit: export materials and the textures the game uses.

The kit's own materials (kit_materials.py) are Cycles node graphs: beautiful for the concept
frames, but nothing of them survives a glTF export. So geometry is built with the kit (MB, props,
signs), then every face's kit material is remapped here by name onto one of 10 export materials,
which are untextured name tags in the glTF: in the game each is a synth shader material
(assets/art/synth/mat/<name>.tres, shaders/synth/), bound by that name through the art manifest.
Per face the mesh carries the building's tint and seed (vertex colour), neon gas colours, and
sign faces' UVs into the sign atlas.

Textures (assets/art/synth/tex/): the CC0 ambientCG sets (assets/textures/cc0_synth, CC0 1.0)
resized to 512 with the leak / grime sets baked into their albedo, plus the sign atlas and the
chevron sheet drawn here with numpy. Windows and neon are procedural in their shaders. All
original or CC0.
"""
import math
import os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SRC = os.path.join(ROOT, "assets", "textures", "cc0_synth")
TEX = os.path.join(ROOT, "assets", "art", "synth", "tex")

# --------------------------------------------------------------------------------------
# Palettes
# --------------------------------------------------------------------------------------
NEON = ["pink", "cyan", "magenta", "violet", "blue", "amber", "white", "still", "drift", "rush", "redline"]
NEON_HEX = {"pink": "#ff2a8a", "magenta": "#ff1fd2", "cyan": "#18e4ff", "blue": "#2f6bff", "violet": "#a640ff",
            "amber": "#ff9a2e", "white": "#ffe9f6", "still": "#7ee8dc", "drift": "#ffd21f", "rush": "#8f55ff",
            "redline": "#e01a2b"}
GEARS = ["still", "drift", "rush", "redline"]

# Texture tile sizes in metres (u, v) per export material: UVs are world metres / tile.
TILE = {"metal": (3.0, 3.5), "concrete": (4.0, 4.0), "panel": (2.5, 2.5), "roof": (6.0, 6.0), "trim": (2.0, 2.0)}
# Window bays per style (the window shader draws them; build_city uses the sizes for tiling).
WIN = {"win_glass": {"cols": 16, "floors": 8, "bay": 1.6, "floor": 3.5},
       "win_punch": {"cols": 16, "floors": 8, "bay": 1.4, "floor": 3.1}}
SIGN_CELLS = 4  # sign atlas is 4 x 4 wordless marks
SIGN_KINDS = ["ring", "chev", "grid", "wave", "bars", "tri", "arrow", "dots", "diamond", "split", "scan", "target",
              "zig", "stripe", "eye", "pill"]


def hex_lin(h):
    h = h.lstrip("#")
    s = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in s)


# --------------------------------------------------------------------------------------
# Texture making (numpy, through bpy images)
# --------------------------------------------------------------------------------------
def _load(path):
    im = bpy.data.images.load(path, check_existing=True)
    return im


def _arr(im, size):
    if tuple(im.size) != (size, size):
        im.scale(size, size)
    a = np.empty(size * size * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    return a.reshape(size, size, 4)


def _save(arr, name, fmt="JPEG", colorspace="sRGB", quality=88):
    h, w = arr.shape[:2]
    path = os.path.join(TEX, name)
    im = bpy.data.images.new(name, w, h, alpha=(fmt == "PNG"), float_buffer=False)
    im.colorspace_settings.name = colorspace
    a = np.clip(arr, 0, 1).astype(np.float32)
    if a.shape[2] == 3:
        a = np.concatenate([a, np.ones((h, w, 1), np.float32)], axis=2)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw = path
    im.file_format = fmt
    if fmt == "JPEG":
        bpy.context.scene.render.image_settings.quality = quality
    im.save(filepath=path, quality=quality) if fmt == "JPEG" else im.save(filepath=path)
    bpy.data.images.remove(im)
    return path


def _src(set_name, key):
    d = os.path.join(SRC, set_name)
    for f in os.listdir(d):
        if f.endswith(f"_{key}.jpg"):
            return os.path.join(d, f)
    return None


def _set_maps(out, set_name, size=512, grime=0.0, grime_salt=0, lum_to=0.5):
    """Albedo (normalised to a mid grey luminance, so a vertex colour sets each building's paint,
    grime baked in), normal, roughness of an ambientCG set, resized."""
    col = _arr(_load(_src(set_name, "Color")), size)[..., :3].copy()
    # images load as sRGB-decoded linear floats? bpy gives the stored values (sRGB); work in sRGB
    lum = (col @ np.array([0.2126, 0.7152, 0.0722])).mean()
    col *= lum_to / max(lum, 1e-3)
    if grime > 0:
        leak = _arr(_load(_src("Leaking006", "Color")), size)[..., :3]
        op = _arr(_load(_src("Leaking006", "Opacity")), size)[..., 0]
        op = np.roll(op, grime_salt * 97, axis=1)
        leak = np.roll(leak, grime_salt * 97, axis=1)
        dirt = np.clip(leak.mean(axis=2, keepdims=True) * 0.55, 0, 1)
        col = col * (1 - grime * op[..., None]) + col * dirt * grime * op[..., None]
        imp = _src("SurfaceImperfections003", "Color")
        if imp:
            s = _arr(_load(imp), size)[..., :3].mean(axis=2, keepdims=True)
            col *= 0.75 + 0.35 * s
    _save(col, f"{out}_c.jpg")
    nrm = _arr(_load(_src(set_name, "NormalGL")), size)[..., :3]
    _save(nrm, f"{out}_n.jpg", colorspace="Non-Color")
    rough = _arr(_load(_src(set_name, "Roughness")), size)[..., :3]
    if grime > 0:
        rough = np.clip(rough * (1 - 0.35 * grime * op[..., None]), 0, 1)  # leaks read wet
    _save(rough, f"{out}_r.jpg", colorspace="Non-Color")


def _signs(size=512):
    """Wordless emissive marks for sign faces, 4x4: rings, chevrons, grids, waves, gear bars..."""
    n = SIGN_CELLS
    cs = size // n
    out = np.zeros((size, size, 3), np.float32)
    yy, xx = np.mgrid[0:cs, 0:cs]
    u = (xx + 0.5) / cs * 2 - 1
    v = (yy + 0.5) / cs * 2 - 1
    rr = np.sqrt(u * u + v * v)
    ang = np.arctan2(v, u)
    pal = [np.array(hex_lin(NEON_HEX[k])) for k in ("pink", "cyan", "magenta", "drift", "violet", "still", "rush", "redline", "amber")]

    def line(mask, c):
        return mask[..., None] * c[None, None, :]

    for idx, kind in enumerate(SIGN_KINDS):
        a, b = pal[idx % len(pal)], pal[(idx * 3 + 1) % len(pal)]
        if kind == "ring":
            m = line((np.abs(rr - 0.7) < 0.07), a) + line((np.abs(rr - 0.4) < 0.06), b)
        elif kind == "chev":
            m = sum(line(np.abs(v - 0.6 * np.abs(u) - k * 0.45 + 0.6) < 0.08, a) for k in range(3)) * (np.abs(u) < 0.75)[..., None]
        elif kind == "grid":
            m = line(((np.abs(np.sin(u * 9)) < 0.18) | (np.abs(np.sin(v * 9)) < 0.18)) & (rr < 0.95), a) * 0.6 + line(rr < 0.25, b)
        elif kind == "wave":
            m = line(np.abs(v - 0.35 * np.sin(u * 6.3)) < 0.08, a) + line(np.abs(v + 0.45 - 0.2 * np.sin(u * 9)) < 0.05, b)
        elif kind == "bars":
            m = sum(line((np.abs(v - (k * 0.45 - 0.68)) < 0.13) & (np.abs(u) < 0.8), np.array(hex_lin(NEON_HEX[GEARS[k]]))) for k in range(4))
        elif kind == "tri":
            m = line(np.abs(np.maximum(-v * 0.5 + np.abs(u) * 0.87, v) - 0.45) < 0.07, a) + line(rr < 0.15, b)
        elif kind == "arrow":
            m = line(((np.abs(v) < 0.1) & (u > -0.8) & (u < 0.4)) | (np.abs(np.abs(v) - (0.75 - u)) < 0.1) & (u > 0.0) & (u < 0.8), a)
        elif kind == "dots":
            m = line((np.sqrt((np.mod(u + 1, 0.5) - 0.25) ** 2 + (np.mod(v + 1, 0.5) - 0.25) ** 2) < 0.12), a) * (rr < 1.0)[..., None]
        elif kind == "diamond":
            m = line(np.abs(np.abs(u) + np.abs(v) - 0.7) < 0.08, a) + line(np.abs(u) + np.abs(v) < 0.25, b)
        elif kind == "split":
            m = line((np.abs(rr - 0.65) < 0.1) & (np.mod(ang + 3.2, 1.57) > 0.25), a)
        elif kind == "scan":
            m = ((np.sin(v * 40) > 0.3) & (np.abs(u) < 0.85) & (np.abs(v) < 0.85))[..., None] * (a[None, None, :] * ((1 - v) / 2)[..., None] + b[None, None, :] * ((1 + v) / 2)[..., None])
        elif kind == "target":
            m = line((np.abs(rr - 0.75) < 0.05) | ((np.abs(u) < 0.04) | (np.abs(v) < 0.04)) & (rr < 0.95), a) + line(rr < 0.12, b)
        elif kind == "zig":
            m = line(np.abs(v - 0.5 * (2 * np.abs(np.mod(u * 2, 2) - 1) - 1)) < 0.09, a)
        elif kind == "stripe":
            m = line((np.mod(u - v + 2, 0.4) < 0.12) & (np.abs(u) < 0.85) & (np.abs(v) < 0.85), a)
        elif kind == "eye":
            m = line(np.abs(np.abs(v) - 0.45 * np.sqrt(np.clip(1 - u * u, 0, 1))) < 0.07, a) + line(rr < 0.2, b)
        else:  # pill
            m = line(np.abs(np.sqrt(np.maximum(np.abs(u) - 0.4, 0) ** 2 + v * v) - 0.35) < 0.07, a)
        # a thin frame round every cell, so a sign face reads as a panel
        frame = (np.maximum(np.abs(u), np.abs(v)) > 0.93) & (np.maximum(np.abs(u), np.abs(v)) < 0.97)
        m = m + line(frame, b) * 0.6
        row, colm = divmod(idx, n)
        out[row * cs:(row + 1) * cs, colm * cs:(colm + 1) * cs] = np.clip(m, 0, 1)
    out = out[::-1]
    _save(out ** (1 / 2.2), "signs_e.png", fmt="PNG")


def sign_uv(kind, u, v):
    idx = SIGN_KINDS.index(kind) if kind in SIGN_KINDS else hash(kind) % len(SIGN_KINDS)
    row, colm = divmod(idx, SIGN_CELLS)
    # the sheet is flipped on save: row 0 is at the top of the image (v near 1)
    return ((colm + u) / SIGN_CELLS, 1 - (row + 1 - v) / SIGN_CELLS)


def _chevrons(size=512):
    """Worn hazard chevrons, one gear colour per row (still, drift, rush, redline from the bottom),
    4 per row side by side, each pointing +v. Drawn bottom-up (Blender's pixel order)."""
    rows = 4
    rh = size // rows
    r = np.random.default_rng(7)
    out = np.zeros((size, size, 4), np.float32)
    yy, xx = np.mgrid[0:rh, 0:size]
    cu = np.mod(xx / size * 4.0, 1.0) * 2 - 1   # across, per chevron cell
    v = yy / rh * 2 - 1                          # along the point, up the row
    chev = (np.abs(v - (0.35 - 0.75 * np.abs(cu))) < 0.2) & (np.abs(cu) < 0.82)
    noise = r.random((rh // 4 + 1, size // 4 + 1)).repeat(4, 0).repeat(4, 1)[:rh, :size]
    worn = noise > 0.22
    for k, g in enumerate(GEARS):
        c = np.array(hex_lin(NEON_HEX[g]))
        blk = np.zeros((rh, size, 4), np.float32)
        blk[..., :3] = (c[None, None, :] * (0.75 + 0.25 * noise[..., None])) ** (1 / 2.2)
        blk[..., 3] = (chev & worn).astype(np.float32)
        out[k * rh:(k + 1) * rh] = blk
    _save(out, "chevron_c.png", fmt="PNG")


def chevron_uv(gear, u, v):
    """u across the strip (1.0 = 4 chevrons), v along the point (0..1), in the gear's row."""
    k = GEARS.index(gear) if gear in GEARS else 1
    return (u, (k + 0.02 + v * 0.96) / 4.0)


def make_textures(force=False):
    os.makedirs(TEX, exist_ok=True)
    stamp = os.path.join(TEX, "metal_c.jpg")
    if os.path.exists(stamp) and not force:
        return
    _set_maps("metal", "MetalPlates006", grime=0.8, grime_salt=1)
    _set_maps("concrete", "Concrete034", grime=0.9, grime_salt=2, lum_to=0.55)
    _set_maps("panel", "CorrugatedSteel005", grime=0.7, grime_salt=3)
    _set_maps("roof", "Asphalt031", grime=0.4, grime_salt=4, lum_to=0.4)
    _set_maps("trim", "Metal009", grime=0.5, grime_salt=5, lum_to=0.45)
    _signs()
    _chevrons()


# --------------------------------------------------------------------------------------
# Export materials
# --------------------------------------------------------------------------------------
_MATS = {}


def _img(name, noncolor=False):
    im = bpy.data.images.load(os.path.join(TEX, name), check_existing=True)
    if noncolor:
        im.colorspace_settings.name = "Non-Color"
    return im


def _pbr(name, base, metallic=0.0, rough_scale=1.0, emit=None, emit_strength=1.0, alpha=None):
    m = bpy.data.materials.new("x_" + name)
    m.use_nodes = True
    m.use_backface_culling = True  # (glTF doubleSided false: walls are closed)
    nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bs.outputs[0], out.inputs[0])
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    if base:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = _img(base)
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(t.outputs["Color"], mix.inputs[6])
        nt.links.new(vc.outputs["Color"], mix.inputs[7])
        nt.links.new(mix.outputs[2], bs.inputs["Base Color"])
        if alpha:
            rd = nt.nodes.new("ShaderNodeMath")
            rd.operation = "ROUND"  # (the glTF exporter reads Round on alpha as alphaMode MASK)
            nt.links.new(t.outputs["Alpha"], rd.inputs[0])
            nt.links.new(rd.outputs[0], bs.inputs["Alpha"])
    else:
        nt.links.new(vc.outputs["Color"], bs.inputs["Base Color"])
    rn = name + "_r.jpg"
    if os.path.exists(os.path.join(TEX, rn)):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = _img(rn, True)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t.outputs["Color"], sep.inputs[0])
        nt.links.new(sep.outputs[1], bs.inputs["Roughness"])
    else:
        bs.inputs["Roughness"].default_value = 0.5 * rough_scale
    bs.inputs["Metallic"].default_value = metallic
    nn = name + "_n.jpg"
    if os.path.exists(os.path.join(TEX, nn)):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = _img(nn, True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 1.0
        nt.links.new(t.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs[0], bs.inputs["Normal"])
    if emit:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = _img(emit)
        if emit.endswith(".png") and "neon" in emit:
            t.interpolation = "Closest"
        nt.links.new(t.outputs["Color"], bs.inputs["Emission Color"])
        bs.inputs["Emission Strength"].default_value = emit_strength
    return m


def mat(name):
    """The export material by short name: an untextured name tag. In the game every surface is
    drawn by the synth shaders (assets/art/synth/mat/<name>.tres, bound by this name through the
    art manifest), so the glTF chunks carry no images and the web build ships each texture once."""
    if name in _MATS:
        return _MATS[name]
    m = bpy.data.materials.new("x_" + name)
    m.use_nodes = True
    m.use_backface_culling = True  # (glTF doubleSided false: walls are closed)
    nt = m.node_tree
    bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    nt.links.new(vc.outputs["Color"], bs.inputs["Base Color"])
    _MATS[name] = m
    return m


ALL = ["metal", "concrete", "panel", "roof", "trim", "win_glass", "win_punch", "neon", "signs", "chevron"]


# --------------------------------------------------------------------------------------
# Kit material -> export material
# --------------------------------------------------------------------------------------
def _hex_in(name):
    for part in name.split("_"):
        if len(part) == 6:
            try:
                int(part, 16)
                return "#" + part
            except ValueError:
                pass
    return None


def remap(kit_name):
    """(export material, tint rgb linear, neon colour or None, sign pattern or None) for a kit
    material name."""
    n = kit_name
    if n.startswith("neon_") or n.startswith("emit_"):
        return "neon", (1, 1, 1), n.split("_")[1], None
    if n.startswith("holo_"):
        return "signs", (1, 1, 1), None, n.split("_")[1]
    if n.startswith("synth_paint_"):
        return "chevron", (1, 1, 1), None, n.split("_")[2]
    if n.startswith("synth_metal_"):
        h = _hex_in(n.replace("synth_metal_", "").split("_", 2)[-1]) or "#1b1d26"
        paint = None
        parts = n.split("_")
        for p in parts:
            if len(p) == 6 and p != h.lstrip("#"):
                try:
                    int(p, 16)
                    paint = "#" + p
                except ValueError:
                    pass
        c = hex_lin(paint or h)
        return ("trim" if "trim" in n or "rail" in n else "metal"), tuple(min(1.0, x * 3.2 + 0.08) for x in c), None, None
    if n.startswith("synth_concrete_"):
        try:
            tone = float(n.split("_")[-2])
        except ValueError:
            tone = 0.09
        v = min(1.0, tone * 4.0)
        return "concrete", (v, v * 0.97, v * 1.02), None, None
    if n.startswith("synth_tiles_") or n.startswith("synth_corrugated_"):
        h = _hex_in(n) or "#4a4c52"
        c = hex_lin(h)
        return "panel", tuple(min(1.0, x * 2.6 + 0.02) for x in c), None, None
    if n.startswith("synth_plastic_"):
        h = _hex_in(n) or "#3a3c44"
        c = hex_lin(h)
        return "trim", tuple(min(1.0, x * 2.0 + 0.02) for x in c), None, None
    if n.startswith("win"):
        return "win_glass", (1, 1, 1), None, None
    if n.startswith("glass"):
        return "trim", (0.05, 0.05, 0.07), None, None
    return "trim", (0.3, 0.3, 0.32), None, None
