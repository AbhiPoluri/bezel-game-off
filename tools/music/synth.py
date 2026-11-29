"""Small numpy/scipy synth kit for Bezel's concrete score (tools/music/concrete.py).

Everything here is built to loop exactly with period N samples:
  * one-shot events are rendered on their own and added at (t mod N), so a tail that runs past the
    loop end wraps into its start (`Buf.add`);
  * LTI effects on a whole loop run circularly: `circ_conv` (reverb) and `circ_hp` work in the FFT
    domain on the N-sample loop, and `tiled` runs an IIR filter over two copies and keeps the second;
  * LFOs and sweeps are functions of the loop position (whole cycles per loop).
No samples or recordings: every sound is synthesized here.
"""
from __future__ import annotations

import numpy as np
from scipy import signal

SR = 44100


def rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


class Buf:
    """A stereo loop of N samples that one-shots are mixed into, wrapping at the end."""

    def __init__(self, n: int):
        self.n = n
        self.x = np.zeros((n, 2), np.float32)

    def add(self, t: int, s: np.ndarray, gain: float = 1.0, pan: float = 0.0) -> None:
        if s.ndim == 1:
            l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
            s = np.stack([s * l * np.sqrt(2), s * r * np.sqrt(2)], 1)
        s = (s * gain).astype(np.float32)
        t %= self.n
        while len(s):
            k = min(len(s), self.n - t)
            self.x[t:t + k] += s[:k]
            s = s[k:]
            t = 0


# ---------------------------------------------------------------------------------- filters

def _sos(kind: str, f, order=2):
    return signal.butter(order, f, btype=kind, fs=SR, output="sos")


def lp(x, f, order=2):
    return signal.sosfilt(_sos("lowpass", min(f, SR * 0.45), order), x, axis=0)


def hp(x, f, order=2):
    return signal.sosfilt(_sos("highpass", f, order), x, axis=0)


def bp(x, lo, hi, order=2):
    return signal.sosfilt(_sos("bandpass", [lo, min(hi, SR * 0.45)], order), x, axis=0)


def tiled(x: np.ndarray, fn) -> np.ndarray:
    """Run a (causal, decaying-memory) process over the loop as if it had always been looping."""
    y = fn(np.concatenate([x, x], 0))
    return y[len(x):].astype(np.float32)


def circ_hp(x: np.ndarray, fc: float) -> np.ndarray:
    """Zero-phase circular high-pass (smooth 4th-order magnitude) of a loop."""
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = 1.0 / np.sqrt(1.0 + (fc / np.maximum(f, 1e-3)) ** 8)
    return np.fft.irfft(X * g[:, None], n=len(x), axis=0).astype(np.float32)


def circ_conv(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """Circular convolution of a stereo loop with a stereo impulse response (len(ir) < len(x))."""
    n = len(x)
    out = np.empty_like(x)
    for c in range(2):
        h = np.zeros(n, np.float32)
        h[:len(ir)] = ir[:, c]
        out[:, c] = np.fft.irfft(np.fft.rfft(x[:, c]) * np.fft.rfft(h), n=n)
    return out


def concrete_ir(seconds: float = 2.2, damp: float = 3500.0, seed: int = 1) -> np.ndarray:
    """A bare concrete room: hard early slaps off parallel walls, then a long grey tail."""
    r = rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = np.zeros((n, 2), np.float32)
    for c in range(2):
        tail = r.standard_normal(n) * np.exp(-t * 6.9 / seconds)
        tail = lp(tail, damp)
        tail[: int(0.03 * SR)] *= np.linspace(0, 1, int(0.03 * SR))
        ir[:, c] = tail * 0.35
        for ms, a in ((19 + 4 * c, 0.6), (37 - 3 * c, 0.45), (61 + 5 * c, 0.33), (97 - 6 * c, 0.22)):
            ir[int(ms * SR / 1000), c] += a
    ir /= np.sqrt((ir ** 2).sum(0, keepdims=True))
    return ir


def reverb(x: np.ndarray, wet: float, ir: np.ndarray) -> np.ndarray:
    return (x + wet * circ_conv(x, ir)).astype(np.float32)


# ---------------------------------------------------------------------------------- oscillators

def env_exp(n: int, tau: float, attack: float = 0.001) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.minimum(1.0, t / max(attack, 1e-5))
    return a * np.exp(-t / tau)


def saw(freq: float, n: int, detune_cents: float = 0.0, phase: float = 0.0, top: float = 9000.0) -> np.ndarray:
    """Band-limited saw by additive partials up to `top` Hz."""
    f = freq * 2 ** (detune_cents / 1200)
    t = np.arange(n) / SR
    k_max = max(1, int(top / f))
    ph = 2 * np.pi * f * t + phase
    out = np.zeros(n)
    for k in range(1, k_max + 1):
        out += np.sin(k * ph) / k
    return out * (2 / np.pi)


def square(freq: float, n: int, top: float = 9000.0) -> np.ndarray:
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k in range(1, max(2, int(top / freq)) + 1, 2):
        out += np.sin(2 * np.pi * k * freq * t) / k
    return out * (4 / np.pi)


def mtof(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


# ---------------------------------------------------------------------------------- voices

def kick(seed: int = 0, tune: float = 46.0, length: float = 0.55, drive: float = 2.2) -> np.ndarray:
    """A sub thud with a hard concrete knock on top."""
    r = rng(seed)
    n = int(length * SR)
    t = np.arange(n) / SR
    f = tune + 110 * np.exp(-t / 0.03)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.28)
    knock = lp(r.standard_normal(n), 900) * np.exp(-t / 0.012) * 0.8
    click = hp(r.standard_normal(n), 3000) * np.exp(-t / 0.0015) * 0.25
    x = np.tanh(drive * (body + knock)) / np.tanh(drive) + click
    x[-256:] *= np.linspace(1, 0, 256)
    return x


METAL_F = (205.3, 304.4, 369.6, 522.7, 540.0, 800.0)


def hat(open_: bool = False, seed: int = 0, bright: float = 1.0) -> np.ndarray:
    """Metallic hat: six detuned squares through a high band (struck sheet metal)."""
    r = rng(seed)
    tau = 0.16 if open_ else 0.028
    n = int((tau * 6 + 0.01) * SR)
    t = np.arange(n) / SR
    x = sum(np.sign(np.sin(2 * np.pi * f * 1.5 * bright * t + r.uniform(0, 6))) for f in METAL_F)
    x = hp(bp(x, 6000, 14000), 7000) + 0.25 * hp(r.standard_normal(n), 9000)
    return x * env_exp(n, tau, 0.0004)


def pad_note(midis, length: float, seed: int = 0, cutoff: float = 900, attack: float = 1.5) -> np.ndarray:
    """A grey drone pad: detuned saw stacks per note, dark, slow swell, stereo by detune."""
    r = rng(seed)
    n = int(length * SR)
    out = np.zeros((n, 2))
    for m in midis:
        f = mtof(m)
        for c, cents in ((0, -7), (1, 6)):
            out[:, c] += saw(f, n, cents + r.uniform(-2, 2), r.uniform(0, 6), top=3500)
    out = lp(out, cutoff, 2)
    a = int(attack * SR)
    e = np.ones(n)
    e[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    e[-a:] = np.cos(np.linspace(0, np.pi / 2, a)) ** 2
    return out * e[:, None] / max(1, len(midis))


# ---------------------------------------------------------------------------------- cyber-funk voices

def _additive_saw(phase: np.ndarray, f_max: float, top: float) -> np.ndarray:
    out = np.zeros(len(phase))
    for k in range(1, max(1, int(top / f_max)) + 1):
        out += np.sin(k * phase) / k
    return out * (2 / np.pi)


def lead_note(midi: float, length: float, seed: int = 0, vib_cents: float = 18.0, bright: float = 1.0) -> np.ndarray:
    """Saw + detuned square lead: plucky filter, vibrato that grows in after the attack."""
    r = rng(seed)
    n = int((length + 0.08) * SR)
    t = np.arange(n) / SR
    f0 = mtof(midi)
    vib = vib_cents * np.clip((t - 0.12) / 0.25, 0, 1) * np.sin(2 * np.pi * 5.6 * t)
    f = f0 * 2 ** (vib / 1200)
    ph = 2 * np.pi * np.cumsum(f) / SR + r.uniform(0, 6)
    ph2 = 2 * np.pi * np.cumsum(f * 2 ** (7 / 1200)) / SR
    sq = np.sign(np.sin(ph2))
    x = _additive_saw(ph, f0 * 1.02, 7000) + 0.35 * lp(sq, 4000)
    hi, lo_ = lp(x, 5200 * bright), lp(x, 1500)
    e = env_exp(n, 0.12)
    x = hi * e + lo_ * (1 - e)
    a = np.minimum(1, t / 0.004)
    rel = np.clip((length + 0.08 - t) / 0.08, 0, 1)
    return x * a * rel * (0.75 + 0.25 * np.exp(-t / 0.3))


def pluck(midi: float, seed: int = 0, length: float = 0.32, bright: float = 1.0) -> np.ndarray:
    """Arp pluck: saw + square, fast filter snap."""
    f = mtof(midi)
    n = int(length * SR)
    x = 0.8 * saw(f, n, phase=rng(seed).uniform(0, 6), top=8000) + 0.4 * square(f, n, 6000)
    hi, lo_ = lp(x, 6000 * bright), lp(x, 700)
    e = env_exp(n, 0.035)
    x = (hi * e + lo_ * (1 - e)) * env_exp(n, 0.14, 0.001)
    x[-64:] *= np.linspace(1, 0, 64)
    return x


def stab(midis, seed: int = 0, length: float = 0.35) -> np.ndarray:
    """Brassy saw chord hit (stereo by detune)."""
    r = rng(seed)
    n = int(length * SR)
    out = np.zeros((n, 2))
    for m in midis:
        for c, cents in ((0, -9), (1, 8)):
            out[:, c] += saw(mtof(m), n, cents, r.uniform(0, 6), top=7000)
    e = env_exp(n, 0.09, 0.004)
    hi, lo_ = lp(out, 4200), lp(out, 900)
    out = (hi * e[:, None] + lo_ * (1 - e[:, None])) * env_exp(n, 0.2, 0.004)[:, None]
    out[-128:] *= np.linspace(1, 0, 128)[:, None]
    return out / len(midis)


def clap(seed: int = 0) -> np.ndarray:
    r = rng(seed)
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for k, d in enumerate((0.0, 0.011, 0.022)):
        tt = np.clip(t - d, 0, None)
        x += (t >= d) * np.exp(-tt / (0.004 if k < 2 else 0.09))
    x *= bp(r.standard_normal(n), 900, 3200)
    return x


def pump(pos: np.ndarray, beat: int, depth: float = 0.55, tau: float = 0.09) -> np.ndarray:
    """Sidechain duck on every beat, as a function of loop position (so it loops exactly)."""
    ph = (pos % beat) / SR
    return 1 - depth * np.exp(-ph / tau) * np.minimum(1, ph / 0.004 + 0.6)
