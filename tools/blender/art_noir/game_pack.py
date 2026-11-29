"""Pack the noir kit's CC0 sets for the game: downsized (1K / 512), AO + roughness packed (R, G), and a small
window-interiors atlas drawn here (original, no external sources).

    python3 -I tools/blender/art_noir/game_pack.py

Writes assets/art/noir/tex/<set>_col.jpg, <set>_nrm.jpg, <set>_orm.jpg, grime.jpg, leak.jpg, interiors.png. The
in-game materials (assets/art/noir/materials/*.tres) point at these; the full-size sets in
assets/textures/cc0_noir stay Blender-only (that folder has a .gdignore so Godot never imports it).
"""
import os
import random
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(ROOT, "assets", "textures", "cc0_noir")
OUT = os.path.join(ROOT, "assets", "art", "noir", "tex")

# set -> colour size (normals are always 512)
SETS = {
    "Bricks082A": 1024, "Bricks077": 512,      # brick_red
    "Bricks056": 1024, "Bricks042": 512,       # brick_dark
    "Tiles143": 1024, "Bricks068": 512,        # stone
    "Plaster003": 512, "PaintedPlaster016": 512,  # stucco
    "Asphalt025C": 512, "Concrete044C": 512,   # roof
    "Metal022": 512, "Rust009": 512,           # iron
}


def find(set_id, kind):
    d = os.path.join(SRC, set_id)
    for f in os.listdir(d):
        if f.endswith("_%s.jpg" % kind):
            return os.path.join(d, f)
    return None


def pack_set(set_id, size):
    col = Image.open(find(set_id, "Color")).convert("RGB")
    # R = ambient occlusion, G = roughness (B unused): shaders/noir/noir_surface.gdshader's *_orm
    ao = find(set_id, "AmbientOcclusion")
    rg = find(set_id, "Roughness")
    a = Image.open(ao).convert("L").resize((512, 512), Image.LANCZOS) if ao else Image.new("L", (512, 512), 255)
    r = Image.open(rg).convert("L").resize((512, 512), Image.LANCZOS) if rg else Image.new("L", (512, 512), 200)
    Image.merge("RGB", (a, r, Image.new("L", (512, 512), 0))).save(os.path.join(OUT, "%s_orm.jpg" % set_id), quality=90)
    col.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, "%s_col.jpg" % set_id), quality=88)
    nrm = Image.open(find(set_id, "NormalGL")).convert("RGB")
    nrm.resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, "%s_nrm.jpg" % set_id), quality=92)


def masks():
    g = Image.open(find("Concrete044C", "Color")).convert("L").resize((512, 512), Image.LANCZOS)
    g.save(os.path.join(OUT, "grime.jpg"), quality=90)
    lk = Image.open(os.path.join(SRC, "Rust001", "Rust001_1K-JPG_Opacity.jpg")).convert("L").resize((512, 512), Image.LANCZOS)
    lk.save(os.path.join(OUT, "leak.jpg"), quality=90)


def interiors(size=512, n=4):
    """4x4 room interiors seen through a window (white light, tinted in the shader): lamp-lit walls,
    blinds, curtains, a figure, a dim back room. RGB = light, A = how open (blinds / curtains)."""
    rng = random.Random(1947)
    im = Image.new("RGBA", (size, size))
    t = size // n
    for k in range(n * n):
        cx, cy = (k % n) * t, (k // n) * t
        tile = Image.new("RGBA", (t, t), (0, 0, 0, 255))
        d = ImageDraw.Draw(tile)
        base = rng.uniform(0.35, 0.75)
        # back wall: a lamp's falloff from one side, darker towards the floor
        lx = rng.uniform(0.15, 0.85) * t
        for y in range(t):
            for x in range(0, t, 2):
                dd = ((x - lx) ** 2 + (y - t * 0.35) ** 2) ** 0.5 / t
                v = base * max(0.18, 1.15 - dd * 1.4) * (1.0 - 0.45 * (y / t) ** 2)
                c = int(255 * min(1.0, v))
                d.line([(x, y), (x + 1, y)], fill=(c, c, c, 255))
        kind = k % 8
        if kind in (1, 5):  # venetian blinds, part drawn
            drop = rng.uniform(0.3, 0.95) * t
            for y in range(0, int(drop), 5):
                d.rectangle([0, y, t, y + 2], fill=(18, 18, 18, 255))
        elif kind in (2, 6):  # curtains from both sides
            w = rng.uniform(0.15, 0.35) * t
            d.rectangle([0, 0, w, t], fill=(60, 40, 30, 255))
            d.rectangle([t - w, 0, t, t], fill=(60, 40, 30, 255))
        elif kind == 3:  # a figure against the light
            fx = rng.uniform(0.3, 0.7) * t
            d.ellipse([fx - 7, t * 0.30, fx + 7, t * 0.30 + 15], fill=(8, 8, 8, 255))
            d.polygon([(fx - 16, t), (fx - 12, t * 0.47), (fx + 12, t * 0.47), (fx + 16, t)], fill=(8, 8, 8, 255))
        elif kind == 4:  # shelves / a picture frame
            for y in (0.45, 0.62):
                d.rectangle([t * 0.1, t * y, t * 0.6, t * y + 3], fill=(25, 20, 16, 255))
            d.rectangle([t * 0.65, t * 0.2, t * 0.88, t * 0.42], outline=(30, 25, 20, 255), width=3)
        elif kind == 7:  # dim back room
            tile = Image.eval(tile, lambda v: int(v * 0.45))
            d = ImageDraw.Draw(tile)
        # a lamp shade glow
        if kind in (0, 4, 6):
            px = rng.uniform(0.2, 0.8) * t
            d.ellipse([px - 9, t * 0.55, px + 9, t * 0.55 + 12], fill=(255, 245, 220, 255))
        # window cross bar (mullion + transom), dark
        d.rectangle([t // 2 - 2, 0, t // 2 + 1, t], fill=(10, 10, 10, 255))
        d.rectangle([0, int(t * 0.33) - 2, t, int(t * 0.33) + 1], fill=(10, 10, 10, 255))
        tile = tile.filter(ImageFilter.GaussianBlur(0.6))
        im.paste(tile, (cx, cy))
    im.save(os.path.join(OUT, "interiors.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    for s, sz in SETS.items():
        pack_set(s, sz)
    masks()
    interiors()
    tot = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print("packed %d files, %.1f MB -> %s" % (len(os.listdir(OUT)), tot / 1e6, OUT))


if __name__ == "__main__":
    main()
