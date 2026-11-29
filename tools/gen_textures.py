"""Tileable detail textures for world surfaces (owner: "add some textures"). Greyscale around
0.5: the world shader multiplies its colour by them, so one texture works in every band's light.

  concrete_panels.png   precast panels: joints, per-panel tone, rain streaks, pits, tie holes
  metal_plates.png      riveted plates with weld seams and scuffs
Run: python3 tools/gen_textures.py
"""
from pathlib import Path
import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "assets" / "textures"
N = 1024
rng = np.random.default_rng(7)


def noise(scale_px, octaves=4, aniso=(1.0, 1.0)):
    """Periodic fractal noise via filtered random spectrum: tiles by construction."""
    out = np.zeros((N, N))
    amp = 1.0
    for o in range(octaves):
        f = rng.normal(size=(N, N)) + 1j * rng.normal(size=(N, N))
        ky = np.fft.fftfreq(N)[:, None] * aniso[1]
        kx = np.fft.fftfreq(N)[None, :] * aniso[0]
        k = np.sqrt(kx ** 2 + ky ** 2)
        k0 = (2 ** o) / scale_px
        spec = f * np.exp(-((k - k0) ** 2) / (2 * (k0 * 0.6) ** 2))
        layer = np.real(np.fft.ifft2(spec))
        layer /= layer.std() + 1e-9
        out += layer * amp
        amp *= 0.5
    out -= out.min()
    return out / out.max()


def concrete():
    base = 0.5 + (noise(256, 5) - 0.5) * 0.35
    fine = (noise(24, 3) - 0.5) * 0.18
    # Rain streaks: stretched vertically.
    streak = noise(40, 3, aniso=(1.0, 0.08))
    streak = np.clip((streak - 0.55) * 3.0, 0, 1) * 0.22
    img = base + fine - streak
    # Panels: 4 x 2 per tile (wide panels), each its own tone, joints dark with a lit lip.
    pw, ph = N // 4, N // 2
    ys, xs = np.mgrid[0:N, 0:N]
    tone = rng.uniform(-0.08, 0.08, size=(2, 4))
    img += tone[ys // ph, xs // pw]
    jx = np.minimum(xs % pw, pw - xs % pw)
    jy = np.minimum(ys % ph, ph - ys % ph)
    joint = np.minimum(jx, jy)
    img *= np.where(joint < 3, 0.45, np.where(joint < 6, 1.08, 1.0))
    # Dirt collects under each horizontal joint and runs down.
    below = (ys % ph).astype(float)
    img -= np.exp(-below / 60.0) * 0.12 * (0.6 + 0.4 * noise(64, 2, aniso=(1, 0.2)))
    # Form-tie holes and pits.
    for py in range(2):
        for px in range(4):
            for (fx, fy) in ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)):
                cx, cy = int((px + fx) * pw), int((py + fy) * ph)
                d = (xs - cx) ** 2 + (ys - cy) ** 2
                img -= np.where(d < 49, 0.3, np.where(d < 100, -0.05, 0))
    pits = noise(6, 1)
    img -= np.clip((pits - 0.8) * 3, 0, 1) * 0.25
    return img


def plates():
    base = 0.5 + (noise(200, 4) - 0.5) * 0.2
    scuff = noise(16, 2, aniso=(1.0, 0.15))
    img = base + (scuff - 0.5) * 0.12
    pw, ph = N // 2, N // 4
    ys, xs = np.mgrid[0:N, 0:N]
    # Offset alternate rows: running-bond plates.
    xo = (xs + (ys // ph % 2) * (pw // 2)) % N
    tone = rng.uniform(-0.06, 0.06, size=(4, 2))
    img += tone[ys // ph, xo // pw]
    jx = np.minimum(xo % pw, pw - xo % pw)
    jy = np.minimum(ys % ph, ph - ys % ph)
    seam = np.minimum(jx, jy)
    img *= np.where(seam < 2, 0.4, np.where(seam < 5, 1.12, 1.0))
    # Rivets along the seams.
    for r in range(4):
        for c in range(0, N, 32):
            for yy in (r * ph + 12, (r + 1) * ph - 12):
                cx = (c - (r % 2) * (pw // 2)) % N
                d = (xs - cx) ** 2 + (ys - yy % N) ** 2
                img += np.where(d < 16, 0.25, np.where(d < 30, -0.15, 0))
    rust = np.clip((noise(80, 4) - 0.7) * 2.5, 0, 1)
    img -= rust * 0.2
    return img


def save(name, img):
    img = np.clip(img, 0, 1)
    # Re-centre on mid grey so the shader's multiply keeps the material's brightness.
    img = np.clip(img - img.mean() + 0.5, 0, 1)
    Image.fromarray((img * 255).astype(np.uint8), "L").save(OUT / name)
    print("wrote", OUT / name)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    save("concrete_panels.png", concrete())
    save("metal_plates.png", plates())
