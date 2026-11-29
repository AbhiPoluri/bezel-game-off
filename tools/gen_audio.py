#!/usr/bin/env python3
"""Placeholder SFX, synthesised so there are no licensing questions. Run once; writes assets/audio/*.wav."""
import math, random, struct, wave
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets" / "audio"
OUT.mkdir(parents=True, exist_ok=True)
SR = 44100
random.seed(7)


def write(name, samples):
    peak = max(1e-9, max(abs(s) for s in samples))
    with wave.open(str(OUT / name), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(s / peak * 0.9 * 32767)) for s in samples))


def env(t, a, d):
    return min(1.0, t / a) * math.exp(-t / d) if a > 0 else math.exp(-t / d)


# Bezel click: a sharp metallic tick plus a short ring.
n = int(SR * 0.09)
write("click.wav", [env(i / SR, 0.0005, 0.008) * (random.uniform(-1, 1) * 0.6 + math.sin(2 * math.pi * 3400 * i / SR))
                    + 0.3 * env(i / SR, 0.0005, 0.03) * math.sin(2 * math.pi * 5200 * i / SR) for i in range(n)])
# Jam: a dull, detuned double thunk.
n = int(SR * 0.18)
write("jam.wav", [env(i / SR, 0.001, 0.03) * math.sin(2 * math.pi * 180 * i / SR) * 1.0
                  + env(max(0, i / SR - 0.05), 0.001, 0.03) * math.sin(2 * math.pi * 140 * i / SR) * (i / SR > 0.05)
                  + 0.2 * env(i / SR, 0.0005, 0.01) * random.uniform(-1, 1) for i in range(n)])
# Shift: filtered noise sweep downwards with a low sub drop.
n = int(SR * 0.5)
y = 0.0
out = []
for i in range(n):
    t = i / SR
    cutoff = 0.35 * math.exp(-t * 6) + 0.02
    y += cutoff * (random.uniform(-1, 1) - y)
    sub = math.sin(2 * math.pi * (90 - 50 * t) * t) * env(t, 0.005, 0.18)
    out.append(y * env(t, 0.01, 0.15) * 2.5 + sub * 0.8)
write("shift.wav", out)
print("wrote", sorted(p.name for p in OUT.glob("*.wav")))
