"""Cadence's radio voice in the Gauntlet (owner 2026-11-22: "make it like cadence talking to u"): no
speech, a dispatcher's channel. A soft formant blip as her words type out (scripts/gauntlet/gauntlet.gd
varies its pitch per syllable) and the key-up click of the channel opening at each line. Synthesized
here, no samples.

    python3 -I -B tools/audio/cadence_voice.py   # writes assets/audio/cadence_blip.wav, cadence_key.wav
"""
import os

import numpy as np
from scipy import signal
from scipy.io import wavfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "audio")
SR = 44100


def radio(x):
    """The channel: a 350-3200 Hz band, a little grit."""
    b, a = signal.butter(2, [350 / (SR / 2), 3200 / (SR / 2)], "band")
    y = signal.lfilter(b, a, x)
    return np.tanh(y * 1.6) / np.tanh(1.6)


def norm(x, db):
    return x / (np.max(np.abs(x)) + 1e-9) * 10 ** (db / 20)


def blip():
    n = int(0.055 * SR)
    t = np.arange(n) / SR
    f0 = 230.0 * (1.0 + 0.06 * np.exp(-t * 60))                 # a voiced pulse, falling a touch
    ph = 2 * np.pi * np.cumsum(f0) / SR
    src = signal.sawtooth(ph) * 0.6 + np.sin(ph) * 0.4
    # two vowel formants ("ah" to "eh") over the syllable
    out = np.zeros(n)
    for f1, f2 in ((700, 1150), (550, 1750)):
        for f in (f1, f2):
            b, a = signal.iirpeak(f / (SR / 2), 6.0)
            out += signal.lfilter(b, a, src)
    env = np.minimum(1.0, t / 0.006) * np.exp(-np.maximum(0.0, t - 0.012) * 55)
    return norm(radio(out * env), -9.0)


def key():
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    burst = rng.standard_normal(n) * np.exp(-t * 70)
    click = np.zeros(n)
    click[:40] = np.hanning(80)[:40] * 2.0
    tone = np.sin(2 * np.pi * 1850 * t) * np.exp(-t * 90) * 0.35
    return norm(radio(burst * 0.5 + click + tone), -14.0)


for name, x in (("cadence_blip", blip()), ("cadence_key", key())):
    p = os.path.join(OUT, name + ".wav")
    wavfile.write(p, SR, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    print(p)
