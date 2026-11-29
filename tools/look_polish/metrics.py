"""Look metrics per shot: % near-black (luma<0.05), median luma, mean saturation, and gear
separation (mean abs diff between gear variants of one view).
  python3 -I tools/look_polish/metrics.py <dir> [<dir> ...]"""
import sys, os
from PIL import Image
import numpy as np

def load(p):
    return np.asarray(Image.open(p).convert('RGB'), dtype=np.float32) / 255.0

def stats(a):
    y = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    mx, mn = a.max(2), a.min(2)
    sat = np.where(mx > 1e-3, (mx - mn) / np.maximum(mx, 1e-3), 0)
    return (y < 0.05).mean() * 100, float(np.median(y)), float(sat.mean()), float(np.percentile(y, 95))

for d in sys.argv[1:]:
    names = sorted(f[:-4] for f in os.listdir(d) if f.endswith('.png'))
    print(f'== {d}')
    imgs = {n: load(os.path.join(d, n + '.png')) for n in names}
    for n in names:
        b, med, sat, p95 = stats(imgs[n])
        print(f'  {n:22s} black {b:5.1f}%  median {med:.3f}  p95 {p95:.3f}  sat {sat:.3f}')
    groups = {}
    for n in names:
        if '_g' in n and n[-1].isdigit():
            groups.setdefault(n.rsplit('_g', 1)[0], []).append(n)
    for g, ns in [(g, ns) for g, ns in groups.items() if len(ns) > 1]:
        ds = [float(np.abs(imgs[ns[i]] - imgs[ns[j]]).mean()) for i in range(len(ns)) for j in range(i + 1, len(ns))]
        print(f'  gear separation {g}: mean {np.mean(ds):.4f} min {min(ds):.4f}')
