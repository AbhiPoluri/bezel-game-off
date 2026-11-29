"""Mean abs diff per shot between two capture dirs: python3 -I diff.py <a> <b>"""
import os, sys, numpy as np
from PIL import Image
a, b = sys.argv[1], sys.argv[2]
for f in sorted(os.listdir(a)):
    if f.endswith('.png') and os.path.exists(f'{b}/{f}'):
        x = np.asarray(Image.open(f'{a}/{f}').convert('RGB'), dtype=float)
        y = np.asarray(Image.open(f'{b}/{f}').convert('RGB'), dtype=float)
        print(f'{f:24s} {np.abs(x - y).mean():6.3f}')
