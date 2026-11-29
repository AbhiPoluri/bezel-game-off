"""Style-system SFX for Bezel: rank-up stings (one per rank), a rank-down cue, a fling whoosh and a
gear-landing hit. Built from the soundtrack's own voices (tools/music/synth.py: pluck, stab, kick,
hat) on D dorian degrees, so they sit in the cyber-funk score (owner: no bells, funky + cyberpunk,
not bleak industrial). No samples; everything is synthesized here.

    python3 -I -B tools/audio/style_sfx.py            # writes assets/audio/style_*.wav
    python3 -I -B tools/audio/style_sfx.py --preview  # also qa/out/style_sfx/*.ogg

Every file is 44.1 kHz 16-bit stereo, normalized to a -3 dBFS peak.
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "music"))

import numpy as np  # noqa: E402
from scipy import signal  # noqa: E402
from scipy.io import wavfile  # noqa: E402

import synth as sy  # noqa: E402

SR = sy.SR
OUT = os.path.join(ROOT, "assets", "audio")
PREVIEW = os.path.join(ROOT, "qa", "out", "style_sfx")
PEAK_DB = -3.0

# D dorian from D4: D E F G A B C
D4 = 62
DORIAN = [0, 2, 3, 5, 7, 9, 10]


def deg(i: int, base: int = D4) -> int:
    """MIDI note of dorian degree i (0 = D, 7 = the D above)."""
    return base + 12 * (i // 7) + DORIAN[i % 7]


def stereo(x: np.ndarray, pan: float = 0.0) -> np.ndarray:
    if x.ndim == 2:
        return x
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    return np.stack([x * l, x * r], 1) * np.sqrt(2)


def mix(n: int, parts) -> np.ndarray:
    """parts: (start_seconds, signal, gain, pan)."""
    out = np.zeros((n, 2))
    for t0, s, g, pan in parts:
        s = stereo(np.asarray(s, float), pan) * g
        i = int(t0 * SR)
        k = min(len(s), n - i)
        if k > 0:
            out[i:i + k] += s[:k]
    return out


_IR = None


def room(x: np.ndarray, wet: float, seconds: float = 0.9) -> np.ndarray:
    """A short concrete room, linear (not the score's circular one: a one-shot's tail must not
    wrap into its attack). The output is the input's length plus the tail."""
    global _IR
    if _IR is None:
        _IR = sy.concrete_ir(seconds, damp=4200, seed=7)
    tail = len(_IR)
    dry = np.vstack([x, np.zeros((tail, 2))])
    w = np.zeros_like(dry)
    for c in range(2):
        y = signal.fftconvolve(x[:, c], _IR[:, c])
        w[: len(y), c] = y[: len(dry)]
    return dry + wet * w


def trim(x: np.ndarray, floor_db: float = -50.0, fade: float = 0.03) -> np.ndarray:
    """Cut the silent end, with a short fade so it never clicks."""
    a = np.abs(x).max(1)
    thr = a.max() * 10 ** (floor_db / 20)
    end = int(np.nonzero(a > thr)[0][-1]) + 1
    x = x[:end].copy()
    f = min(int(fade * SR), len(x))
    x[-f:] *= np.linspace(1, 0, f)[:, None]
    return x


def norm(x: np.ndarray) -> np.ndarray:
    x = x - x.mean(0, keepdims=True)
    x[: int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))[:, None]
    return x / np.abs(x).max() * 10 ** (PEAK_DB / 20)


def noise(n: int, seed: int) -> np.ndarray:
    return sy.rng(seed).standard_normal(n)


def sweep_bp(x: np.ndarray, f_of_t: np.ndarray, q: float = 2.5, block: int = 256) -> np.ndarray:
    """A band-pass whose centre follows f_of_t, run block by block with carried filter state."""
    out = np.zeros_like(x)
    zi = np.zeros((1, 2))
    for i in range(0, len(x), block):
        fc = float(np.clip(f_of_t[i], 60, SR * 0.4))
        b, a = signal.iirpeak(fc, q, fs=SR)
        sos = signal.tf2sos(b, a)
        out[i:i + block], zi = signal.sosfilt(sos, x[i:i + block], zi=zi)
    return out


# ---------------------------------------------------------------------------------- the sounds

def rank_up(rank: int) -> np.ndarray:
    """A short rising flourish into a brassy stab. rank 1..5 = C, B, A, S, X: each rank lands a
    dorian step higher (G, A, B, C, then X on the high D, the tonic), and S/X add an octave pluck,
    a noise lift and a longer stab."""
    big = rank >= 4
    top = 2 + rank          # the stab's root, a dorian degree: C lands on G, X on the high D
    steps = [top - 4, top - 2, top] if not big else [top - 6, top - 4, top - 2, top]
    gap = 0.045 if not big else 0.038
    n = int(1.2 * SR)
    parts = []
    for i, d in enumerate(steps):
        parts.append((i * gap, sy.pluck(deg(d), seed=d + 20, length=0.18, bright=1.1 + 0.08 * rank), 0.55, (-0.3, 0.3)[i % 2]))
    hit = len(steps) * gap
    # the stab: the diatonic seventh chord on the top degree (Dm7 for X), brassy saws, no bell partials
    chord = [deg(top), deg(top + 2), deg(top + 4), deg(top + 6)]
    st = sy.stab([m - 12 for m in chord], seed=rank, length=0.42 if big else 0.32)
    parts.append((hit, st, 1.0 if big else 0.8, 0.0))
    if big:
        parts.append((hit, sy.pluck(deg(top) + 12, seed=40 + rank, length=0.3, bright=1.4), 0.4, 0.15))
        parts.append((hit + 0.075, sy.pluck(deg(top + 4) + 12, seed=50 + rank, length=0.26, bright=1.3), 0.3, -0.15))
        # a noise lift into the hit: air sweeping up, then a tight hat on the downbeat
        k = int(hit * SR) + 1
        lift = sweep_bp(noise(k, 9 + rank), np.geomspace(1500, 9000, k), q=1.6) * np.linspace(0, 1, k) ** 2
        parts.append((0.0, lift, 0.35, 0.0))
        parts.append((hit, sy.hat(False, seed=rank, bright=1.1), 0.35, 0.2))
    if rank == 5:
        # X: a sub drop under the stab (Overclocked hits harder, not longer)
        parts.append((hit, sy.kick(seed=5, tune=48.0, length=0.35, drive=1.6), 0.55, 0.0))
    x = mix(n, parts)
    x = room(x, 0.22 if big else 0.15)
    return trim(x)


def rank_down() -> np.ndarray:
    """A soft falling two-note, dark and short: a lost rank, not a punishment."""
    n = int(0.6 * SR)
    a = sy.pluck(deg(4, 50), seed=3, length=0.22, bright=0.45)   # A3
    b = sy.pluck(deg(2, 50), seed=4, length=0.3, bright=0.35)    # F3
    t = np.arange(int(0.3 * SR)) / SR
    # a slow downward bend on the second note, through a low filter
    bend = sy.lp(np.sin(2 * np.pi * np.cumsum(sy.mtof(deg(2, 50)) * 2 ** (-1.5 * t / 12)) / SR), 900) * sy.env_exp(len(t), 0.1, 0.01)
    x = mix(n, [(0.0, a, 0.7, -0.1), (0.09, b, 0.6, 0.1), (0.09, bend, 0.25, 0.0)])
    x = sy.lp(x, 2200)
    x = room(x, 0.18)
    return trim(x)


def fling() -> np.ndarray:
    """Air thrown past you: band-passed noise sweeping up then down (the doppler), panned across,
    with a faint pitched tone gliding the same way and a low push at the start."""
    dur = 0.62
    n = int(dur * SR)
    t = np.arange(n) / SR
    peak = 0.24
    # the centre rises to the pass then falls away (doppler-ish), the level peaks at the pass
    f = np.where(t < peak, 600 * (4200 / 600) ** (t / peak), 4200 * (900 / 4200) ** ((t - peak) / (dur - peak)))
    lvl = np.where(t < peak, (t / peak) ** 1.6, np.exp(-(t - peak) / 0.12))
    air = sweep_bp(noise(n, 21), f, q=1.3) * lvl
    air2 = sweep_bp(noise(n, 22), f * 1.9, q=2.2) * lvl * 0.5
    tone_f = 0.12 * f + 180
    tone = np.sin(2 * np.pi * np.cumsum(tone_f) / SR) * lvl * 0.12
    push = sy.lp(noise(n, 23), 220) * np.exp(-t / 0.08) * np.minimum(1, t / 0.01) * 0.6
    pan = np.clip((t - peak) / 0.25, -1, 1) * 0.75   # left to right across the pass
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    mono = air + air2 + tone
    x = np.stack([mono * l, mono * r], 1) * np.sqrt(2) + stereo(push)
    x = room(x, 0.12)
    return trim(x)


def gear_landing() -> np.ndarray:
    """Shifted onto the landing: a punchy low thump, a bright tick on top, and a dorian pluck
    blip a fifth up (the gear catching)."""
    n = int(0.5 * SR)
    thump = sy.kick(seed=11, tune=52.0, length=0.32, drive=2.6)
    tick = sy.hat(False, seed=12, bright=1.25)
    t = np.arange(int(0.03 * SR)) / SR
    click = sy.hp(noise(len(t), 13), 4500) * np.exp(-t / 0.003)
    blip = sy.pluck(deg(11), seed=14, length=0.14, bright=1.3)  # A5
    knock = sy.bp(noise(int(0.08 * SR), 15), 300, 1400) * sy.env_exp(int(0.08 * SR), 0.015)
    x = mix(n, [(0.0, thump, 1.0, 0.0), (0.0, knock, 0.35, 0.0), (0.004, click, 0.35, 0.0),
                (0.008, tick, 0.5, 0.25), (0.03, blip, 0.22, -0.2)])
    x = room(x, 0.12)
    return trim(x)


def write(name: str, x: np.ndarray) -> str:
    x = norm(x)
    p = os.path.join(OUT, f"{name}.wav")
    wavfile.write(p, SR, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    print(f"{name:20s} {len(x) / SR:5.2f} s  peak {20 * np.log10(np.abs(x).max()):.1f} dBFS")
    return p


def preview(paths: dict[str, str]) -> None:
    os.makedirs(PREVIEW, exist_ok=True)
    for name, p in paths.items():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-c:a", "vorbis", "-strict", "-2", "-q:a", "6",
                        os.path.join(PREVIEW, f"{name}.ogg")], check=True)
    # one file with every rank-up in order, C to X, then the other three
    sr_list = [f"style_rank_up_{r}" for r in range(1, 6)] + ["style_rank_down", "style_fling", "style_gear_landing"]
    seq = []
    for nm in sr_list:
        _, d = wavfile.read(paths[nm])
        seq.append(d.astype(np.float32) / 32767)
        seq.append(np.zeros((int(0.45 * SR), 2), np.float32))
    allp = os.path.join(PREVIEW, "_all.wav")
    wavfile.write(allp, SR, (np.vstack(seq) * 32767).astype(np.int16))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", allp, "-c:a", "vorbis", "-strict", "-2", "-q:a", "6",
                    os.path.join(PREVIEW, "all_in_order.ogg")], check=True)
    os.remove(allp)


def main() -> None:
    paths = {}
    for r in range(1, 6):
        paths[f"style_rank_up_{r}"] = write(f"style_rank_up_{r}", rank_up(r))
    paths["style_rank_down"] = write("style_rank_down", rank_down())
    paths["style_fling"] = write("style_fling", fling())
    paths["style_gear_landing"] = write("style_gear_landing", gear_landing())
    if "--preview" in sys.argv:
        preview(paths)


if __name__ == "__main__":
    main()
