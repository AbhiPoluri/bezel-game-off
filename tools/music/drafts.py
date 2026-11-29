"""Draft run cues in new genres for Bezel (owner 2026-11-21: "draft up some new music, choose a few
genres"; "we have muse sounds"). Muse Sounds players (through MuseScore, as build_concrete.py)
for the live parts, numpy synthesis (tools/music/synth.py plus the voices below) for the rest;
--synth-only renders synth stand-ins in under a minute. Each draft has the run cue's shape: a 16-bar loop, four stems that
stack with the gear (still / drift / rush / redline, scripts/audio/music.gd LAYERS).

    python3 -I tools/music/drafts.py [--out DIR] [--only liquid,house,dark,garage]

  liquid  - liquid drum & bass, 175 bpm, A minor: sub, a Muse kit break, Suitcase piano, violins,
            reese, an alto sax line
  house   - filter house / nu-disco, 125 bpm, E dorian: four-on-the-floor, octave disco bass,
            filtered chord chops that open up, Muse electric bass, disco violins, trumpet + tenor hook
  dark    - darksynth / outrun, 105 bpm, C minor: 16th octave bass, gated snare, saw pads, arp,
            a Muse violin ostinato, a wide saw lead (for the synthwave maps)
  garage  - UK two-step garage, 135 bpm swung, G minor: skippy kick, wobbling sub, Hammond stabs,
            vowel chops, a soprano sax hook

Writes, per draft, DIR/<name>/run_{still,drift,rush,redline}.ogg (loopable stems) and
DIR/<name>_preview.ogg (a 48-bar ride up the gears: 8 bars each of Still, Drift, Rush, then 24 of
Redline). Original material only: no samples, no quoted tunes. No bells. No voice-like timbres either (owner
2026-11-25, "not a fan of the choir/voice notes"): no vox()/formant leads, choir or vowel pads, GM
voice patches or soprano sax in any new set (tools/music/drafts_more.py has the rule in full).
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import synth as sy  # noqa: E402

SR = sy.SR
BARS = 16
LAYERS = [[1, 0, 0, 0], [1, 1, 0, 0], [1, 1, 1, 0], [1, 0.9, 0.85, 1]]
ORDER = ["still", "drift", "rush", "redline"]

PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "Ab": 8, "A": 9,
      "Bb": 10, "B": 11,
      "D#": 3, "Gb": 6, "G#": 8, "A#": 10}
QUAL = {  # quality -> chord tones over the root
    "m9": (0, 3, 7, 10, 14), "m7": (0, 3, 7, 10), "9": (0, 4, 7, 10, 14), "maj7": (0, 4, 7, 11, 14),
    "7#9": (0, 4, 7, 10, 15), "m": (0, 3, 7, 12), "": (0, 4, 7, 12),
    # (2026-11-25 drafts)
    "maj9": (0, 4, 7, 11, 14), "9sus": (0, 5, 7, 10, 14), "13": (0, 4, 10, 14, 21), "m7b5": (0, 3, 6, 10),
    "add9": (0, 4, 7, 14), "m11": (0, 3, 7, 10, 14, 17), "7": (0, 4, 7, 10),
}


def chord(sym: str) -> tuple[int, tuple]:
    root = sym[:2] if len(sym) > 1 and sym[1] in "b#" else sym[:1]
    return PC[root], QUAL[sym[len(root):]]


def near(pc: int, ref: float) -> int:
    return min((m for m in range(12, 108) if m % 12 == pc % 12), key=lambda m: abs(m - ref))


def voicing(sym: str, ref: float = 64, lo: int = 55) -> list[int]:
    """Close voicing of the chord's upper tones (no root) around `ref`, lowest above `lo`."""
    r, q = chord(sym)
    tones = q[1:] if len(q) > 3 else q
    base = near(r, ref - 6)
    v = sorted(base + i for i in tones)
    while v[0] < lo:
        v = [m + 12 for m in v]
    return v


class Grid:
    def __init__(self, bpm: int, bars: int = BARS, swing: float = 0.0):
        self.bpm, self.bars, self.swing = bpm, bars, swing
        if (SR * 60) % bpm == 0 and (SR * 60 // bpm) % 4 == 0:
            self.spb = SR * 60 // bpm
            self.s16 = self.spb // 4
            self.n = self.spb * 4 * bars
        else:
            # (any whole bpm, 2026-11-25: the loop is the nearest whole sample count; a beat and a 16th
            # are fractional, under half a sample off MuseScore's grid over the whole loop)
            self.n = int(round(SR * 60 * 4 * bars / bpm))
            self.spb = self.n / (4 * bars)
            self.s16 = self.spb / 4

    def at(self, bar: int, step: float = 0) -> int:
        """Sample of a 16th step; odd 16ths are pushed late by `swing` of a 16th."""
        sw = self.swing if int(step) % 2 == 1 and step == int(step) else 0.0
        return int(bar * 4 * self.spb + (step + sw) * self.s16)

    def dur(self, steps: float) -> float:
        return steps * self.s16 / SR


_IR = {}


def ir(kind: str = "room") -> np.ndarray:
    if kind not in _IR:
        _IR[kind] = {"room": lambda: sy.concrete_ir(1.4, 6500, 11),
                     "hall": lambda: sy.concrete_ir(2.8, 5000, 12)}[kind]()
    return _IR[kind]


def echoes(buf: sy.Buf, t: int, x, gain: float, pan: float, delay: int, taps=((0.35, 1), (0.15, -1))):
    buf.add(t, x, gain, pan)
    for k, (a, side) in enumerate(taps, 1):
        buf.add(t + k * delay, x, gain * a, -side * 0.6)


# ====================================================================================== voices

def _fade(x: np.ndarray, a: float = 0.003, r: float = 0.03) -> np.ndarray:
    n = len(x)
    e = np.ones(n)
    na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    if na:
        e[:na] = np.linspace(0, 1, na)
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr)
    return x * (e if x.ndim == 1 else e[:, None])


def snare(seed: int = 0, tone: float = 185.0, length: float = 0.32, snap: float = 1.0, gated: bool = False):
    r = sy.rng(seed)
    n = int((0.5 if gated else length) * SR)
    t = np.arange(n) / SR
    f = tone * (1 + 0.6 * np.exp(-t / 0.008))
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.05)
    noise = sy.bp(r.standard_normal(n), 1400, 9500) * np.exp(-t / 0.085) * snap
    x = np.tanh(1.6 * (body * 0.9 + noise * 0.7))
    if gated:  # a big room cut short: the 80s gated snare
        room = sy.lp(r.standard_normal(n), 5500) * 0.35 * np.exp(-t / 0.6)
        room *= np.clip((0.26 - t) / 0.03, 0, 1)
        x = x + room
    return _fade(x, 0.0005, 0.02)


def snare2(seed: int = 0, tone: float = 190.0, snap: float = 1.0):
    """A tight, clean snare: two drum-head modes and a crisp wire burst, no clipping."""
    r = sy.rng(seed)
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    head = (np.sin(2 * np.pi * np.cumsum(tone * (1 + 0.25 * np.exp(-t / 0.006))) / SR) * np.exp(-t / 0.045)
            + 0.45 * np.sin(2 * np.pi * tone * 1.72 * t) * np.exp(-t / 0.025))
    wires = sy.hp(sy.bp(r.standard_normal(n), 1800, 9000), 1200) * (np.exp(-t / 0.07) * 0.9 + np.exp(-t / 0.012) * 0.6)
    x = 0.8 * head + snap * wires
    return _fade(x / np.abs(x).max() * 0.9, 0.0003, 0.03)


def rim(seed: int = 0):
    r = sy.rng(seed)
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 820 * t) * np.exp(-t / 0.012) + sy.bp(r.standard_normal(n), 2000, 7000) * np.exp(-t / 0.008)
    return _fade(x, 0.0003, 0.01)


def shaker(seed: int = 0, tau: float = 0.025):
    r = sy.rng(seed)
    n = int(tau * 5 * SR)
    t = np.arange(n) / SR
    x = sy.hp(r.standard_normal(n), 5000) * np.minimum(1, t / 0.006) * np.exp(-t / tau)
    return _fade(x, 0, 0.005)


def ride(seed: int = 0):
    x = sy.hat(True, seed, 0.85)
    n = int(1.2 * SR)
    y = np.zeros(n)
    y[: len(x)] = x
    t = np.arange(n) / SR
    r = sy.rng(seed + 9)
    y += sy.bp(r.standard_normal(n), 4500, 11000) * 0.25 * np.exp(-t / 0.45)
    return _fade(y, 0, 0.05)


def crash(seed: int = 0):
    r = sy.rng(seed)
    n = int(2.6 * SR)
    t = np.arange(n) / SR
    x = sum(np.sign(np.sin(2 * np.pi * f * 1.9 * t + r.uniform(0, 6))) for f in sy.METAL_F)
    x = sy.hp(x, 4000) * 0.4 + sy.hp(r.standard_normal(n), 3000)
    x *= np.exp(-t / 0.75) * np.minimum(1, t / 0.002)
    return _fade(x, 0, 0.2)


def tom(midi: float, seed: int = 0):
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    f = sy.mtof(midi) * (1 + 0.5 * np.exp(-t / 0.02))
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.16)
    x += sy.lp(sy.rng(seed).standard_normal(n), 1800) * np.exp(-t / 0.02) * 0.3
    return _fade(np.tanh(1.4 * x), 0.0005, 0.03)


def sub(midi: float, length: float, drive: float = 1.4, slide_from: float | None = None):
    n = int(length * SR)
    t = np.arange(n) / SR
    m = np.full(n, float(midi))
    if slide_from is not None:
        m += (slide_from - midi) * np.exp(-t / 0.035)
    f = 440 * 2 ** ((m - 69) / 12)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.12 * np.sin(2 * ph)
    return _fade(np.tanh(drive * x) / np.tanh(drive), 0.004, 0.025)


def reese(midi: float, length: float, seed: int = 0, cutoff: float = 700.0):
    """Two detuned saws a hair apart, the phasing is the growl; a slow filter breathes on it."""
    r = sy.rng(seed)
    n = int(length * SR)
    t = np.arange(n) / SR
    f = sy.mtof(midi)
    a = sy.saw(f, n, -14, r.uniform(0, 6), top=5000)
    b = sy.saw(f, n, 14, r.uniform(0, 6), top=5000)
    out = np.stack([a + 0.6 * b, b + 0.6 * a], 1)
    w = (0.5 + 0.5 * np.sin(2 * np.pi * 1.3 * t - np.pi / 2))[:, None]
    out = sy.lp(out, cutoff * 0.45) * (1 - w) + sy.lp(out, cutoff * 1.8) * w
    out = np.tanh(1.8 * out)
    return _fade(out, 0.006, 0.04) * 0.6


def bass_pluck(midi: float, length: float, bright: float = 0.5, seed: int = 0):
    n = int(length * SR)
    f = sy.mtof(midi)
    x = 0.8 * sy.saw(f, n, phase=sy.rng(seed).uniform(0, 6), top=6000) + 0.45 * sy.square(f, n, 3000)
    e = sy.env_exp(n, 0.05)
    x = sy.lp(x, 2600 * bright) * e + sy.lp(x, 380) * (1 - e)
    x += 0.5 * np.sin(2 * np.pi * f * np.arange(n) / SR)
    return _fade(np.tanh(1.3 * x), 0.002, 0.02)


def epiano(midis, length: float, seed: int = 0, vel: float = 1.0):
    """FM electric piano: a bell-less tine (ratio 1 modulator, index falling), slow stereo tremolo."""
    r = sy.rng(seed)
    n = int((length + 0.25) * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    for m in midis:
        f = sy.mtof(m) * 2 ** (r.uniform(-3, 3) / 1200)
        idx = (1.6 * vel) * np.exp(-t / 0.35) + 0.25
        mod = idx * np.sin(2 * np.pi * f * t)
        car = np.sin(2 * np.pi * f * t + mod) * np.exp(-t / 1.6)
        bark = np.sin(2 * np.pi * 2 * f * t + 0.8 * mod) * np.exp(-t / 0.08) * 0.12 * vel
        x = (car + bark)
        trem = 0.5 + 0.35 * np.sin(2 * np.pi * 4.2 * t + r.uniform(0, 6))
        out[:, 0] += x * trem
        out[:, 1] += x * (1 - trem)
    rel = np.clip((length + 0.25 - t) / 0.25, 0, 1)
    return _fade(out * rel[:, None] / max(1, len(midis)) * 1.4, 0.002, 0.01)


ORGAN_H = ((1, 1.0), (2, 0.7), (3, 0.55), (4, 0.4), (6, 0.25), (8, 0.18))


def organ(midis, length: float, seed: int = 0):
    """Garage organ stab: drawbar sines, a key click, a quick fall."""
    r = sy.rng(seed)
    n = int(length * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    for m in midis:
        f = sy.mtof(m)
        for h, a in ORGAN_H:
            if f * h > 9000:
                continue
            for c, cents in ((0, -4), (1, 4)):
                out[:, c] += a * np.sin(2 * np.pi * f * h * 2 ** (cents / 1200) * t + r.uniform(0, 6))
    out *= (0.55 + 0.45 * np.exp(-t / 0.09))[:, None]
    click = sy.bp(r.standard_normal(n), 1500, 6000) * np.exp(-t / 0.003) * 0.6
    out += click[:, None]
    return _fade(out / (len(midis) * 2.5), 0.002, 0.04)


VOWELS = {  # F1, F2, F3 (Hz) and their gains
    "a": ((800, 1.0), (1200, 0.6), (2800, 0.25)),
    "o": ((480, 1.0), (820, 0.55), (2700, 0.18)),
    "e": ((420, 1.0), (1950, 0.5), (2650, 0.3)),
    "u": ((330, 1.0), (720, 0.35), (2400, 0.12)),
    "i": ((290, 1.0), (2250, 0.45), (3000, 0.3)),
}


def _formant(x, vowel: str):
    return sum(a * sy.bp(x, f * 0.88, f * 1.12) for f, a in VOWELS[vowel])


def vox(midi: float, length: float, v0: str = "o", v1: str = "a", seed: int = 0, vib: float = 25.0,
        glide: float = 0.0):
    """A talkbox-style lead: a buzzy saw through vowel formants that morph v0 -> v1 over the note."""
    r = sy.rng(seed)
    n = int((length + 0.06) * SR)
    t = np.arange(n) / SR
    m = midi + glide * np.exp(-t / 0.05)
    cents = vib * np.clip((t - 0.1) / 0.2, 0, 1) * np.sin(2 * np.pi * 5.3 * t)
    f = 440 * 2 ** ((m - 69) / 12) * 2 ** (cents / 1200)
    ph = 2 * np.pi * np.cumsum(f) / SR + r.uniform(0, 6)
    src = sy._additive_saw(ph, sy.mtof(midi + max(glide, 0)) * 1.03, 6500) + 0.3 * np.sign(np.sin(ph))
    w = np.clip(t / max(0.05, length * 0.7), 0, 1)
    x = _formant(src, v0) * (1 - w) + _formant(src, v1) * w
    x = np.tanh(2.2 * x) * 0.7
    rel = np.clip((length + 0.06 - t) / 0.06, 0, 1)
    return x * np.minimum(1, t / 0.008) * rel


def lead(midi: float, length: float, seed: int = 0, vib: float = 18.0, bright: float = 1.0, octave: bool = False):
    x = sy.lead_note(midi, length, seed, vib, bright)
    if octave:
        x = x + 0.45 * sy.lead_note(midi + 12, length, seed + 1, vib * 0.8, bright * 0.8)
    return x


def riser_into(g: Grid, bar: int, bars: int = 2, seed: int = 0):
    """White noise swept up through four bands, ending on `bar` (returns (start sample, audio))."""
    r = sy.rng(seed)
    n = g.at(bars)
    u = np.linspace(0, 1, n)
    x = r.standard_normal(n)
    bands = [(250, 700), (700, 1800), (1800, 4500), (4500, 12000)]
    y = np.zeros(n)
    for i, (lo, hi) in enumerate(bands):
        c = (i + 0.5) / len(bands)
        w = np.clip(1 - np.abs(u - c) * len(bands) * 0.9, 0, 1)
        y += sy.bp(x, lo, hi) * w
    y *= u ** 2
    return g.at(bar) - n, _fade(y, 0.05, 0.01)


def shuffle_bar(hb: sy.Buf, g: Grid, b: int, skip=(4, 12), seed: int = 60, bright: float = 1.05,
                open_step: int | None = 6, open_every: int = 2, gain: float = 1.0, pan: float = -0.3, sw: float = 0.17):
    """The liquid "shuffle" hats (owner 2026-11-22 picked them over constant 16ths): swung 16ths, the
    "and"s accented, the e/a ghosted, gaps for the snare, an open hat every `open_every` bars."""
    late = int(sw * g.s16)  # swung 16ths: the off 16ths late
    for s in range(16):
        if s in skip:
            continue  # (room for the snare)
        acc = 0.42 if s % 4 == 2 else (0.13 if s % 2 else 0.24)
        open_ = s == open_step and b % open_every == 0
        hb.add(g.at(b, s) + (late if s % 2 else 0), sy.hat(open_, seed + s, bright), (0.3 if open_ else acc) * gain,
               pan + 0.04 * (s % 3))


def melody(buf: sy.Buf, g: Grid, line, voice, gain=1.0, pan=0.0, delay=None, taps=((0.35, 1), (0.15, -1))):
    cache = {}
    for item in line:
        b, s, m, d = item[:4]
        extra = item[4] if len(item) > 4 else {}
        key = (m, d, tuple(sorted(extra.items())))
        if key not in cache:
            cache[key] = voice(m, g.dur(d), **extra)
        if delay:
            echoes(buf, g.at(b, s), cache[key], gain, pan, delay, taps)
        else:
            buf.add(g.at(b, s), cache[key], gain, pan)


def two_cycles(line8, end=None):
    """An 8-bar phrase played twice; `end` replaces the second pass's bars from end[0][0] on."""
    out = list(line8) + [(b + 8, s, m, d, *rest) for b, s, m, d, *rest in line8]
    if end:
        cut = end[0][0]
        out = [x for x in out if x[0] < cut] + list(end)
    return out


def chart_bars(chart: list[str]) -> list[str]:
    """['Am9', 2, 'Fmaj7', 2, ...] -> one chord per bar."""
    out = []
    for i in range(0, len(chart), 2):
        out += [chart[i]] * chart[i + 1]
    return out


# ====================================================================================== Muse Sounds parts
# Real players where the genre wants them; rendered by build_concrete.render_muse (MuseScore 4,
# Muse Sounds, the log checked for a MuseSampler track), two passes + tail, pass two kept.

ST = 3  # mxl ticks per 16th
MUSE = {  # name -> (MusicXML sound, program, clef, instrument-id override)
    "kit": ("drum.group.set", 1, "perc", None),
    "bass": ("pluck.bass.electric", 34, "F", None),
    "suitcase": ("keyboard.piano.electric", 5, "G", "electric-piano"),
    "wurly": ("keyboard.piano.electric", 5, "G", "wurlitzer-piano"),
    "organ": ("keyboard.organ.drawbar", 17, "G", "hammond-organ"),  # (drawbar: the Hammond, not a pipe organ)
    "violins": ("strings.group", 49, "G", "violins"),
    "trumpet": ("brass.trumpet", 57, "G", "trumpet"),
    "alto": ("wind.reed.saxophone.alto", 66, "G", "alto-saxophone"),
    "tenor": ("wind.reed.saxophone.tenor", 67, "G", None),
    "soprano": ("wind.reed.saxophone.soprano", 65, "G", "soprano-saxophone"),
}


# The part names MuseScore's MusicXML import sees. A bare "Alto", "Tenor", "Soprano" or "Bass" is
# matched to a CHOIR voice (instrumentId voice.alto ...) whatever the instrument-sound says, and Muse
# Sounds plays the instrumentId: until 2026-11-25 every draft "Bass" and the saxes (liquid's alto too)
# were sung by Muse Choir (owner: "weird chanting"). Full names; build.check_instruments guards it.
MUSE_NAME = {"kit": "Drum Set", "bass": "Electric Bass", "suitcase": "Electric Piano", "wurly": "Wurlitzer Electric Piano",
             "organ": "Hammond Organ", "violins": "Violins", "trumpet": "Trumpet", "alto": "Alto Saxophone",
             "tenor": "Tenor Saxophone", "soprano": "Soprano Saxophone"}


def mpart(kind: str, dyn: str = "mf"):
    from mxl import Part
    snd, prog, clef, _ = MUSE[kind]
    return Part("P1", MUSE_NAME[kind], snd, prog, clef, kind == "kit", dyn={0: dyn})


def muse(tag: str, kind: str, build, level: float, wet: float = 0.0, dyn: str = "mf"):
    """A stem entry: build(part) adds one 16-bar pass; render() repeats and renders it."""
    def make():
        p = mpart(kind, dyn)
        build(p)
        return p
    return ("muse", tag, kind, make, level, wet)


def mline(p, line, shift: int = 0, vel: int = 90, art=None, even: bool = False):
    from mxl import BAR
    for b, s, m, d, *_ in line:
        s = int(s) - (int(s) % 2 if even else 0)
        p.add(b * BAR + s * ST, max(1, d) * ST, m + shift, vel, art)


def mchords(p, ch, hits, ref: float = 66, lo: int = 57, top: int | None = None, vel: int = 85, art=None):
    """hits: per bar parity, [(step, 16ths)]; each hit is the bar's chord voicing."""
    from mxl import BAR
    for b, c in enumerate(ch):
        v = voicing(c, ref, lo)
        if top:
            v = v[-top:]
        for s, d in hits[b % len(hits)]:
            p.add(b * BAR + s * ST, d * ST, v, vel, art)


# ====================================================================================== drafts

# ------------------------------------------------------------------ liquid drum & bass (175)

def liquid(hats: str = "orig"):
    # owner 2026-11-22: "liquid is good i like it" -> the full cue, 32 bars: A A' B A''
    # hats (owner 2026-11-22: "the hi-hats are constant ... give me some branches"): "orig" as it was;
    # "fixed" the same with the Muse timing fixed; "tight" offbeat hats, open hats, fills every 4
    # bars instead of a 16th wash; "breathe" hats that follow the sections (drop going in, ride in
    # the middle, full for the last A); "shuffle" swung 16ths with accents and ghosts
    g = Grid(175, 32)
    HV = hats
    SECT = [0, 8, 16, 24]  # A A' B A'' (bars)

    def in_b(b):
        return 16 <= b < 24

    def pre_drop(b, s):  # the second half of the bar before each section: hats out
        return (b + 1) % 8 == 0 and s >= 8
    a = chart_bars(["Am9", 2, "Fmaj7", 2, "Dm9", 2, "Em7", 2])
    ch = a + a[:6] + ["E7#9", "E7#9"] + chart_bars(["Fmaj7", 2, "Em7", 2, "Dm9", 2, "E7#9", 2]) + a
    kick = sy.kick(2, tune=50, length=0.35, drive=1.8)
    sn = [snare(i, tone=200, snap=1.1) for i in range(3)]

    def roots(b):
        return near(chord(ch[b])[0], 33)

    def still(g):
        buf = sy.Buf(g.n)
        for b in range(g.bars):  # half-time pulse: kick on 1, a rim on the 3, shaker 16ths
            buf.add(g.at(b, 0), kick, 1.0)
            buf.add(g.at(b, 8), rim(b), 0.35, 0.15)
            for s in range(16):
                if HV in ("tight", "breathe", "shuffle") and s % 2:
                    continue  # (8ths, not a constant 16th shaker)
                if HV == "breathe" and pre_drop(b, s):
                    continue
                buf.add(g.at(b, s), shaker(s % 4), (0.5, 0.18, 0.32, 0.2)[s % 4] * (0.8 if HV in ("tight", "breathe", "shuffle") else 1.0),
                        -0.25 if s % 2 else 0.25)
        pad = sy.Buf(g.n)
        for b in range(0, g.bars, 2):
            r, _ = chord(ch[b])
            x = sy.pad_note([near(r, 45)] + voicing(ch[b], 64), g.dur(32) + 0.5, seed=b, cutoff=1400, attack=0.25)
            pad.add(g.at(b) - int(0.25 * SR), x)
        return buf.x + sy.reverb(pad.x * 0.8, 0.5, ir("hall"))

    def drift(g):
        buf = sy.Buf(g.n)
        pats = [[(0, 1.0), (10, 0.9)], [(0, 1.0), (7, 0.55), (10, 0.85)]]
        ghosts = [(3, 0.12), (7, 0.18), (9, 0.14), (15, 0.2)]
        for b in range(g.bars):
            for s, a in pats[b % 2]:
                buf.add(g.at(b, s), kick, a * 0.9)
            buf.add(g.at(b, 4), sn[b % 3], 1.0)
            buf.add(g.at(b, 12), sn[(b + 1) % 3], 1.0)
            for s, a in ghosts[(b % 2) * 2:(b % 2) * 2 + 3]:
                buf.add(g.at(b, s), sn[2], a, 0.2)
            for s in range(0, 16, 2):
                buf.add(g.at(b, s), sy.hat(False, s, 1.2), 0.4 if s % 4 else 0.25, -0.3)
        drums = sy.reverb(buf.x, 0.18, ir())
        if USE_MUSE:  # the Muse kit plays the break; keep only the synth kick under it, for weight
            kb = sy.Buf(g.n)
            for b in range(g.bars):
                for s, a in pats[b % 2]:
                    kb.add(g.at(b, s), kick, a * 0.9)
            drums = kb.x * 0.7
        if HV in ("tight", "breathe", "shuffle"):
            drums = drums + drift_hats(g)
        bass = sy.Buf(g.n)
        for b in range(g.bars):
            r = roots(b)
            prev = roots(b - 1)
            bass.add(g.at(b, 0), sub(r, g.dur(9), slide_from=prev if prev != r else None), 1.0)
            bass.add(g.at(b, 10), sub(r + (12 if b % 2 else 0), g.dur(5)), 0.85)
            if b % 4 == 3:
                bass.add(g.at(b, 14), sub(r + 7, g.dur(2)), 0.7)
        return drums + bass.x * 0.95

    def drift_hats(g):
        hb = sy.Buf(g.n)
        for b in range(g.bars):
            if HV == "tight":
                for s in (2, 6, 10, 14):  # the "and"s
                    open_ = s == 14 and b % 2 == 1
                    hb.add(g.at(b, s), sy.hat(open_, s + b, 1.1), 0.34 if open_ else 0.42, -0.3)
                if b % 4 == 3:  # a 16th fill into the next phrase
                    for s in range(12, 16):
                        hb.add(g.at(b, s), sy.hat(False, 40 + s, 1.25), 0.18 + 0.05 * (s - 12), 0.3)
            elif HV == "breathe":
                if in_b(b):
                    continue  # (the middle: the ride carries it)
                for s in (2, 6, 10, 14):
                    if pre_drop(b, s):
                        continue
                    hb.add(g.at(b, s), sy.hat(s == 6 and b % 4 == 1, s + b, 1.1), 0.4, -0.3)
            elif HV == "shuffle":
                shuffle_bar(hb, g, b)
        return sy.reverb(hb.x, 0.15, ir())

    def rush(g):
        ep = sy.Buf(g.n)
        comp = [[(0, 6, 1.0), (6, 4, 0.7), (10, 6, 0.85)], [(2, 4, 0.75), (8, 8, 0.95)]]
        for b in range(g.bars):
            v = voicing(ch[b], 66)
            for s, d, a in comp[b % 2]:
                ep.add(g.at(b, s), epiano(v, g.dur(d), seed=b * 16 + s, vel=a), a)
        rs = sy.Buf(g.n)
        for b in range(0, g.bars, 2):
            r = near(chord(ch[b])[0], 45)
            rs.add(g.at(b), reese(r, g.dur(30), seed=b), 1.0)
        rd = sy.Buf(g.n)
        for b in range(g.bars):
            if HV == "tight":
                for s in (4, 12):  # the bell with the backbeat only
                    rd.add(g.at(b, s), ride(s), 0.45, 0.4)
            elif HV == "breathe":
                if in_b(b):  # the middle: a ride on 8ths in place of the hats
                    for s in range(0, 16, 2):
                        rd.add(g.at(b, s), ride(s), 0.5 if s % 4 else 0.32, 0.4)
            elif HV == "shuffle":
                if b % 2 == 1:
                    rd.add(g.at(b, 0), ride(0), 0.45, 0.4)
            else:
                for s in range(0, 16, 4):
                    rd.add(g.at(b, s), ride(s), 0.55 if s % 8 else 0.35, 0.4)
        return ((0 if USE_MUSE else sy.reverb(ep.x, 0.4, ir("hall")) * 0.9) + sy.tiled(rs.x, lambda x: sy.hp(x, 70)) * 0.5
                + sy.reverb(rd.x, 0.2, ir()) * 0.35)

    LINE = [
        (0, 0, 76, 6), (0, 6, 74, 2), (0, 8, 72, 4), (0, 12, 74, 4), (1, 0, 76, 10), (1, 12, 79, 4),
        (2, 0, 81, 6), (2, 6, 79, 2), (2, 8, 76, 8), (3, 0, 77, 4), (3, 4, 76, 4), (3, 8, 72, 8),
        (4, 0, 74, 6), (4, 6, 72, 2), (4, 8, 69, 4), (4, 12, 72, 4), (5, 0, 74, 12), (5, 12, 76, 4),
        (6, 0, 79, 6), (6, 6, 76, 2), (6, 8, 74, 4), (6, 12, 71, 4), (7, 0, 76, 16),
    ]
    END = [(14, 0, 80, 4), (14, 4, 83, 4), (14, 8, 86, 8), (15, 0, 83, 12), (15, 12, 80, 4)]
    BRIDGE = [  # B: up high over Fmaj7 / Em7 / Dm9 / E7#9, then the A line comes home
        (16, 0, 81, 4), (16, 4, 84, 4), (16, 8, 88, 8), (17, 0, 86, 4), (17, 4, 84, 4), (17, 8, 81, 8),
        (18, 0, 83, 6), (18, 6, 79, 2), (18, 8, 76, 8), (19, 0, 79, 4), (19, 4, 83, 4), (19, 8, 86, 8),
        (20, 0, 84, 4), (20, 4, 81, 4), (20, 8, 77, 4), (20, 12, 76, 4), (21, 0, 74, 12), (21, 12, 77, 4),
        (22, 0, 80, 4), (22, 4, 83, 4), (22, 8, 86, 8), (23, 0, 83, 8), (23, 8, 80, 8),
    ]
    FULL = two_cycles(LINE, END) + BRIDGE + [(b + 24, s, m, d) for b, s, m, d in LINE]

    def redline(g):
        ld = sy.Buf(g.n)
        melody(ld, g, FULL, lambda m, d: lead(m, d, seed=m, vib=22, octave=True), 1.0,
               delay=3 * g.s16, taps=((0.35, 1), (0.18, -1), (0.08, 1)))
        fx = sy.Buf(g.n)
        for bar in range(0, g.bars, 8):
            fx.add(g.at(bar), crash(bar), 0.6, 0.2)
            t, x = riser_into(g, bar, 2, seed=bar)
            fx.add(t, x, 0.35)
        for b in range(g.bars):  # a double-time hat on top
            if HV == "tight":
                if b % 4 == 3:  # only a lift into each phrase
                    for s in range(8, 16):
                        fx.add(g.at(b, s), sy.hat(False, 20 + s % 3, 1.3), 0.16 + 0.03 * (s - 8), 0.45)
                continue
            if HV == "breathe":
                if b < 24 or pre_drop(b, 15):
                    continue  # (only the last A gets the double-time hat)
            if HV == "shuffle":
                for s in (2, 6, 10, 14):  # a tambourine-ish shaker on the "and"s
                    fx.add(g.at(b, s), shaker(s, 0.05), 0.3, 0.45)
                continue
            for s in range(16):
                fx.add(g.at(b, s), sy.hat(False, 20 + s % 3, 1.3), 0.22 if s % 2 else 0.35, 0.45)
        return (0 if USE_MUSE else sy.reverb(ld.x, 0.45, ir("hall"))) + sy.reverb(fx.x, 0.3, ir()) * 0.6

    def kit(p):
        from mxl import BAR
        pats = [[(0, 100), (10, 92)], [(0, 100), (7, 60), (10, 88)]]
        hits = {}  # tick -> [pitches, velocity]: a Muse part is one voice, so a beat's hits are one chord

        def hit(t, m, v):
            h = hits.setdefault(t, [[], 0])
            h[0].append(m)
            h[1] = max(h[1], v)
        for b in range(len(ch)):
            for s, v in pats[b % 2]:
                hit(b * BAR + s * ST, 36, v)
            for s in range(0, 16, 2):
                hit(b * BAR + s * ST, 42, 70 if s % 4 else 55)
        for t in sorted(hits):
            p.add(t, ST, sorted(set(hits[t][0])), hits[t][1])

    def msnare(p):
        from mxl import BAR
        for b in range(len(ch)):
            for s in range(16):
                if s in (4, 12):
                    p.add(b * BAR + s * ST, ST, 38, 96)
                elif s in ((3, 9, 15) if b % 2 else (7, 9)):
                    p.add(b * BAR + s * ST, ST, 38, 34)

    def synth_snare(g):
        buf = sy.Buf(g.n)
        sn2 = [snare2(i + 20, 195) for i in range(3)]
        for b in range(g.bars):
            buf.add(g.at(b, 4), sn2[b % 3], 1.0, 0.05)
            buf.add(g.at(b, 12), sn2[(b + 1) % 3], 1.0, 0.05)
            for s in ((3, 9, 15) if b % 2 else (7, 9)):
                buf.add(g.at(b, s), sn2[2], 0.16, 0.15)
        return sy.reverb(buf.x, 0.22, ir())

    snare_entry = (muse("snare", "kit", msnare, 0.55, 0.15) if os.environ.get("LIQUID_SNARE", "synth") == "muse"
                   else (synth_snare, 0.55))

    def comp(p):
        mchords(p, ch, [[(0, 6), (6, 4), (10, 6)], [(2, 4), (8, 8)]], 66, vel=78)

    def strings(p):
        from mxl import BAR
        for b in range(0, len(ch), 2):
            p.add(b * BAR, 2 * BAR, voicing(ch[b], 74, 66)[-2:], 70)

    sax = FULL
    if not USE_MUSE:
        return g, {"still": [(still, 1.0)], "drift": [(drift, 1.0)], "rush": [(rush, 0.8)], "redline": [(redline, 0.8)]}
    return g, {"still": [(still, 1.0)],
               "drift": [muse("kit2", "kit", kit, 0.7, 0.15), snare_entry, (drift, 0.7)],
               "rush": [muse("keys", "suitcase", comp, 0.75, 0.35), muse("strings", "violins", strings, 0.4, 0.45, "mp"),
                        (rush, 0.4)],
               "redline": [muse("sax", "alto", lambda p: mline(p, sax, -12, 96), 0.85, 0.4, "f"), (redline, 0.45)]}


# ------------------------------------------------------------------ filter house (125)

def house():
    g = Grid(125)
    ch = chart_bars(["Em9", 2, "A9", 2, "Em9", 2, "A9", 2, "Cmaj7", 2, "Bm7", 2, "Am9", 2, "B7#9", 2])
    kick = sy.kick(4, tune=48, length=0.42, drive=2.0)
    CHOPS = [(0, 2), (3, 2), (6, 3), (10, 2), (13, 2)]

    def chops(g):
        buf = sy.Buf(g.n)
        for b in range(g.bars):
            v = voicing(ch[b], 66, 57)
            for s, d in CHOPS[: 4 if b % 2 else 5]:
                buf.add(g.at(b, s), sy.stab(v, seed=b * 7 + s, length=g.dur(d) + 0.05), 1.0)
        return buf.x

    _ch = {}

    def chop_loop(g):
        if "x" not in _ch:
            _ch["x"] = chops(g)
        return _ch["x"]

    def still(g):
        buf = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (0, 4, 8, 12):
                buf.add(g.at(b, s), kick, 1.0)
            for s in range(16):
                buf.add(g.at(b, s), shaker(s % 3, 0.02), (0.15, 0.3, 0.5, 0.3)[s % 4], 0.2)
        dark = sy.tiled(chop_loop(g), lambda x: sy.lp(x, 650, 4))
        pos = np.arange(g.n)
        dark *= sy.pump(pos, g.spb, 0.6, 0.11)[:, None]
        return buf.x + sy.reverb(dark, 0.3, ir()) * 0.8

    def drift(g):
        buf = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (4, 12):
                buf.add(g.at(b, s), sy.clap(b % 2), 0.9)
        bass = sy.Buf(g.n)
        pat = [(0, 0, 2, 1.0), (2, 12, 1, 0.8), (4, 0, 1, 0.7), (6, 12, 1, 0.85), (7, 10, 1, 0.5),
               (8, 0, 2, 0.95), (10, 12, 1, 0.8), (12, 7, 1, 0.75), (14, 12, 1, 0.85), (15, 10, 1, 0.5)]
        for b in range(g.bars):
            r = near(chord(ch[b])[0], 38)
            for s, iv, d, a in pat:
                if iv == 10 and 11 in chord(ch[b])[1]:
                    iv = 7  # a maj7 chord has no b7: the fifth instead
                bass.add(g.at(b, s), bass_pluck(r + iv, g.dur(d) * 0.9, bright=0.55, seed=s), a)
        return sy.reverb(buf.x, 0.35, ir()) * 0.7 + bass.x

    def rush(g):
        x = chop_loop(g)
        pos = np.arange(g.n)
        # the filter opens over the first 8 bars, stays open, and closes back over the last 4
        u = (pos / g.n) * 16
        w = np.clip(u / 8, 0, 1) * np.clip((16 - u) / 4, 0, 1)
        bands = [sy.tiled(x, lambda y, f=f: sy.lp(y, f, 4)) for f in (1000, 2500, 7000)]
        idx = w * 2
        out = (bands[0] * np.clip(1 - idx, 0, 1)[:, None] + bands[1] * np.clip(1 - np.abs(idx - 1), 0, 1)[:, None]
               + bands[2] * np.clip(idx - 1, 0, 1)[:, None])
        out = sy.tiled(out, lambda y: sy.hp(y, 600))
        out *= sy.pump(pos, g.spb, 0.5, 0.1)[:, None]
        hats = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (2, 6, 10, 14):
                hats.add(g.at(b, s), sy.hat(True, s, 1.0), 0.6, -0.25)
        return sy.reverb(out, 0.3, ir()) + sy.reverb(hats.x, 0.2, ir()) * 0.45

    LINE = [
        (0, 0, 83, 3, {"v0": "o", "v1": "a"}), (0, 3, 81, 3), (0, 6, 79, 2), (0, 8, 78, 4, {"v0": "a", "v1": "u"}),
        (0, 12, 76, 4), (1, 0, 79, 6, {"v0": "u", "v1": "a", "glide": -2}), (1, 6, 78, 2), (1, 8, 76, 8, {"v0": "a", "v1": "o"}),
        (2, 0, 73, 3), (2, 3, 76, 3), (2, 6, 78, 2), (2, 8, 79, 4, {"v0": "e", "v1": "a"}), (2, 12, 81, 4),
        (3, 0, 78, 12, {"v0": "o", "v1": "u", "glide": -3}),
        (4, 0, 83, 3, {"v0": "o", "v1": "a"}), (4, 3, 81, 3), (4, 6, 79, 2), (4, 8, 78, 4, {"v0": "a", "v1": "u"}),
        (4, 12, 76, 4), (5, 0, 79, 6, {"v0": "u", "v1": "a", "glide": -2}), (5, 6, 81, 2), (5, 8, 83, 8, {"v0": "a", "v1": "e"}),
        (6, 0, 85, 3), (6, 3, 83, 3), (6, 6, 81, 2), (6, 8, 79, 4, {"v0": "e", "v1": "a"}), (6, 12, 78, 4),
        (7, 0, 76, 12, {"v0": "a", "v1": "o", "glide": -3}),
        (8, 0, 79, 6, {"v0": "o", "v1": "a"}), (8, 6, 76, 2), (8, 8, 79, 4), (8, 12, 83, 4),
        (9, 0, 81, 12, {"v0": "a", "v1": "u"}), (10, 0, 78, 6, {"v0": "e", "v1": "a"}), (10, 6, 74, 2), (10, 8, 78, 4),
        (10, 12, 81, 4), (11, 0, 83, 12, {"v0": "a", "v1": "o", "glide": -2}),
        (12, 0, 84, 4, {"v0": "a", "v1": "e"}), (12, 4, 83, 4), (12, 8, 81, 8, {"v0": "o", "v1": "a"}), (13, 0, 79, 4),
        (13, 4, 76, 12, {"v0": "a", "v1": "u"}), (14, 0, 75, 4, {"v0": "e", "v1": "a"}), (14, 4, 78, 4),
        (14, 8, 81, 8, {"v0": "a", "v1": "o"}), (15, 0, 83, 16, {"v0": "o", "v1": "a", "glide": -5}),
    ]

    def redline(g):
        ld = sy.Buf(g.n)
        melody(ld, g, [(*x[:4], x[4] if len(x) > 4 else {"v0": "a", "v1": "a"}) for x in LINE],
               lambda m, d, **k: vox(m - 12, d, seed=m, **k), 1.0, delay=3 * g.s16)
        fx = sy.Buf(g.n)
        for bar in (0, 8):
            fx.add(g.at(bar), crash(bar + 3), 0.55)
            t, x = riser_into(g, bar, 2, seed=bar + 3)
            fx.add(t, x, 0.3)
        return (0 if USE_MUSE else sy.reverb(ld.x, 0.35, ir("hall"))) + sy.reverb(fx.x, 0.3, ir()) * 0.6

    def clap_only(g):
        buf = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (4, 12):
                buf.add(g.at(b, s), sy.clap(b % 2), 0.9)
        return sy.reverb(buf.x, 0.35, ir())

    def ebass(p):
        from mxl import BAR
        pat = [(0, 0, 2, 100), (2, 12, 1, 80), (4, 0, 1, 76), (6, 12, 1, 88), (7, 10, 1, 60),
               (8, 0, 2, 96), (10, 12, 1, 82), (12, 7, 1, 78), (14, 12, 1, 88), (15, 10, 1, 60)]
        for b in range(16):
            r = near(chord(ch[b])[0], 38)
            for s, iv, d, v in pat:
                if iv == 10 and 11 in chord(ch[b])[1]:
                    iv = 7
                p.add(b * BAR + s * ST, d * ST, r + iv, v, "staccato" if d == 1 else None)

    def disco_strings(p):
        from mxl import BAR
        for b in range(16):  # a held chord, then a lift into the next bar
            v = voicing(ch[b], 76, 69)[-3:]
            p.add(b * BAR, 10 * ST, v, 72)
            if b % 2 == 1:
                nxt = voicing(ch[(b + 1) % 16], 76, 69)[-1]
                for k, s in enumerate((12, 13, 14, 15)):
                    p.add(b * BAR + s * ST, ST, nxt - 4 + k if k < 3 else nxt, 80, "staccato")

    horn = [x[:4] for x in LINE]
    if not USE_MUSE:
        return g, {"still": [(still, 1.0)], "drift": [(drift, 1.0)], "rush": [(rush, 0.7)], "redline": [(redline, 0.85)]}
    return g, {"still": [(still, 1.0)],
               "drift": [muse("bass", "bass", ebass, 1.0), (clap_only, 0.3)],
               "rush": [(rush, 0.55), muse("strings", "violins", disco_strings, 0.5, 0.35)],
               "redline": [muse("tpt", "trumpet", lambda p: mline(p, horn, -12, 100), 0.7, 0.3, "f"),
                           muse("tenor", "tenor", lambda p: mline(p, horn, -24, 96), 0.45, 0.3, "f"),
                           (redline, 0.4)]}


# ------------------------------------------------------------------ darksynth / outrun (105)

def dark():
    g = Grid(105)
    ch = chart_bars(["Cm9", 2, "Abmaj7", 2, "Ebmaj7", 2, "Bb9", 2] * 2)
    ch[14:16] = ["G7#9", "G7#9"]
    kick = sy.kick(6, tune=44, length=0.5, drive=2.6)

    def still(g):
        buf = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (0, 4, 8, 12):
                buf.add(g.at(b, s), kick, 1.0)
        bass = sy.Buf(g.n)
        oct_pat = [0, 0, 12, 0, 0, 0, 12, 0, 0, 0, 12, 0, 0, 12, 0, 12]
        cache = {}
        for b in range(g.bars):
            r = near(chord(ch[b])[0], 34)
            for s in range(16):
                m = r + oct_pat[s]
                if m not in cache:
                    cache[m] = bass_pluck(m, g.dur(1) * 0.85, bright=0.35, seed=m)
                bass.add(g.at(b, s), cache[m], 1.0 if s % 4 == 0 else 0.78)
        pos = np.arange(g.n)
        return buf.x + bass.x * sy.pump(pos, g.spb, 0.45, 0.12)[:, None] * 0.9

    def drift(g):
        buf = sy.Buf(g.n)
        gs = [snare(i + 4, tone=170, gated=True) for i in range(2)]
        for b in range(g.bars):
            buf.add(g.at(b, 4), gs[0], 1.0)
            buf.add(g.at(b, 12), gs[1], 1.0)
            for s in range(0, 16, 2):
                buf.add(g.at(b, s), sy.hat(False, s, 1.0), 0.45 if s % 4 else 0.3, 0.3)
            if b % 8 == 7:  # tom fill into the next phrase
                for k, s in enumerate((12, 13, 14, 15)):
                    buf.add(g.at(b, s), tom(50 - 3 * k, k), 0.8, 0.4 - 0.25 * k)
        return sy.reverb(buf.x, 0.3, ir("hall"))

    def rush(g):
        pad = sy.Buf(g.n)
        for b in range(0, g.bars, 2):
            r, _ = chord(ch[b])
            x = sy.pad_note([near(r, 48)] + voicing(ch[b], 66), g.dur(32) + 0.4, seed=b + 30, cutoff=2600, attack=0.2)
            pad.add(g.at(b) - int(0.2 * SR), x)
        pos = np.arange(g.n)
        padx = pad.x * sy.pump(pos, g.spb, 0.5, 0.15)[:, None]
        ar = sy.Buf(g.n)
        order = [0, 1, 2, 3, 2, 1, 0, 2, 1, 3, 2, 4, 3, 2, 1, 2]
        cache = {}
        for b in range(g.bars):
            r, q = chord(ch[b])
            tones = [near(r, 62) + i for i in q]
            for s in range(16):
                m = tones[order[s] % len(tones)]
                if m not in cache:
                    cache[m] = sy.pluck(m, seed=m, length=0.25, bright=0.9)
                echoes(ar, g.at(b, s), cache[m], 0.8 if s % 4 else 1.0, (-0.4, 0.4)[s % 2], 3 * g.s16, ((0.3, 1),))
        return sy.reverb(padx, 0.5, ir("hall")) * 0.75 + sy.reverb(ar.x, 0.35, ir("hall")) * 0.55

    LINE = [
        (0, 0, 79, 4), (0, 4, 75, 4), (0, 8, 77, 2), (0, 10, 79, 6), (1, 0, 82, 4), (1, 4, 80, 4), (1, 8, 79, 8),
        (2, 0, 80, 4), (2, 4, 79, 4), (2, 8, 75, 4), (2, 12, 72, 4), (3, 0, 75, 12), (3, 12, 77, 4),
        (4, 0, 79, 4), (4, 4, 82, 4), (4, 8, 87, 8), (5, 0, 86, 4), (5, 4, 82, 4), (5, 8, 79, 8),
        (6, 0, 77, 6), (6, 6, 79, 2), (6, 8, 82, 8), (7, 0, 80, 4), (7, 4, 77, 4), (7, 8, 74, 8),
    ]
    END = [(14, 0, 79, 4), (14, 4, 83, 4), (14, 8, 86, 4), (14, 12, 82, 4), (15, 0, 83, 16)]

    def redline(g):
        ld = sy.Buf(g.n)
        melody(ld, g, two_cycles(LINE, END), lambda m, d: lead(m - 12, d, seed=m, vib=28, bright=0.9, octave=True),
               1.0, delay=3 * g.s16)
        fx = sy.Buf(g.n)
        for bar in (0, 8):
            fx.add(g.at(bar), crash(bar + 6), 0.6)
            t, x = riser_into(g, bar, 2, seed=bar + 6)
            fx.add(t, x, 0.3)
        return sy.reverb(ld.x, 0.5, ir("hall")) + sy.reverb(fx.x, 0.35, ir("hall")) * 0.55

    def ostinato(p):
        from mxl import BAR
        for b in range(16):
            r, q = chord(ch[b])
            tones = [near(r, 67) + i for i in q[:3]]
            for k, s in enumerate(range(0, 16, 2)):
                p.add(b * BAR + s * ST, 2 * ST, tones[(0, 2, 1, 2)[k % 4]] + (12 if k == 7 else 0),
                      92 if k % 4 == 0 else 74, "staccato")

    if not USE_MUSE:
        return g, {"still": [(still, 1.0)], "drift": [(drift, 0.8)], "rush": [(rush, 0.75)], "redline": [(redline, 0.85)]}
    return g, {"still": [(still, 1.0)], "drift": [(drift, 0.8)],
               "rush": [(rush, 0.65), muse("strings", "violins", ostinato, 0.45, 0.4, "f")],
               "redline": [(redline, 0.85)]}


# ------------------------------------------------------------------ UK two-step garage (135, swung)

def garage():
    g = Grid(135, swing=0.3)
    ch = chart_bars(["Gm9", 2, "Ebmaj7", 2, "Cm9", 2, "D7#9", 2] * 2)
    kick = sy.kick(8, tune=50, length=0.4, drive=1.9)

    def still(g):
        buf = sy.Buf(g.n)
        pats = [[(0, 1.0), (10, 0.85)], [(0, 1.0), (7, 0.55), (10, 0.8), (15, 0.4)]]
        for b in range(g.bars):
            for s, a in pats[b % 2]:
                buf.add(g.at(b, s), kick, a)
            for s in range(16):
                buf.add(g.at(b, s), shaker(s % 4, 0.022), (0.35, 0.2, 0.5, 0.28)[s % 4], 0.3 if s % 2 else -0.15)
        return sy.reverb(buf.x, 0.15, ir())

    def drift(g):
        buf = sy.Buf(g.n)
        sn = [snare(i + 10, tone=230, length=0.2, snap=1.3) for i in range(2)]
        for b in range(g.bars):
            buf.add(g.at(b, 4), sn[0], 1.0)
            buf.add(g.at(b, 12), sn[1], 1.0)
            buf.add(g.at(b, 15), rim(b), 0.3 if b % 2 else 0.0, 0.3)
        bass = sy.Buf(g.n)
        pat = [[(0, 0, 4), (6, 0, 2), (8, 7, 2), (11, 0, 3), (14, 10, 2)],
               [(0, 0, 3), (3, 12, 2), (6, 0, 2), (10, 0, 4), (14, 7, 2)]]
        for b in range(g.bars):
            r = near(chord(ch[b])[0], 31)
            q = chord(ch[b])[1]
            prev = None
            for s, iv, d in pat[b % 2]:
                m = r + (7 if iv == 10 and 11 in q else iv)
                bass.add(g.at(b, s), sub(m, g.dur(d) * 0.95, drive=2.2, slide_from=prev), 1.0)
                prev = m
        return sy.reverb(buf.x, 0.22, ir()) * 0.85 + bass.x

    def rush(g):
        org = sy.Buf(g.n)
        hits = [[(3, 2), (6, 3), (11, 2), (14, 2)], [(2, 2), (6, 2), (10, 4)]]
        for b in range(g.bars):
            v = voicing(ch[b], 67, 58)
            for s, d in hits[b % 2]:
                org.add(g.at(b, s), organ(v, g.dur(d) + 0.03, seed=b * 3 + s), 1.0)
        vx = sy.Buf(g.n)
        chopsv = [(1, 0, "a"), (5, 2, "o"), (9, 1, "e"), (13, 3, "a")]
        for b in range(g.bars):
            r, q = chord(ch[b])
            tones = [near(r, 70) + i for i in q]
            for s, ti, v in chopsv[: 2 + (b % 2) * 2]:
                x = vox(tones[ti % len(tones)], g.dur(1.5), v, v, seed=b + s, vib=0)
                echoes(vx, g.at(b, s), x, 0.8, 0.3 * (1 if s % 4 == 1 else -1), 3 * g.s16, ((0.3, 1),))
        return (0 if USE_MUSE else sy.reverb(org.x, 0.3, ir()) * 0.9) + sy.reverb(vx.x, 0.4, ir("hall")) * 0.5

    LINE = [
        (0, 0, 74, 2), (0, 3, 77, 2), (0, 6, 74, 2), (0, 10, 72, 2), (0, 12, 70, 3), (1, 0, 67, 4), (1, 6, 70, 2),
        (1, 8, 72, 4), (1, 13, 74, 3),
        (2, 0, 75, 2), (2, 3, 74, 2), (2, 6, 70, 2), (2, 10, 67, 2), (2, 12, 70, 4), (3, 0, 74, 6), (3, 8, 72, 8),
        (4, 0, 72, 2), (4, 3, 75, 2), (4, 6, 79, 2), (4, 10, 77, 2), (4, 12, 75, 4), (5, 0, 74, 4), (5, 6, 72, 2),
        (5, 8, 70, 8),
        (6, 0, 69, 2), (6, 3, 72, 2), (6, 6, 74, 2), (6, 10, 78, 2), (6, 12, 77, 4), (7, 0, 74, 8), (7, 10, 69, 6),
    ]

    def redline(g):
        ld = sy.Buf(g.n)
        melody(ld, g, two_cycles(LINE), lambda m, d: sy.pluck(m + 12, seed=m, length=g.dur(d) + 0.08, bright=1.1)
               + 0.5 * sy.pluck(m, seed=m + 1, length=g.dur(d) + 0.08, bright=0.8), 1.0, delay=3 * g.s16)
        fx = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (2, 6, 10, 14):
                fx.add(g.at(b, s), sy.hat(True, s + 1, 1.05), 0.55, 0.3)
        for bar in (0, 8):
            fx.add(g.at(bar), crash(bar + 8), 0.5)
            t, x = riser_into(g, bar, 2, seed=bar + 8)
            fx.add(t, x, 0.28)
        return (0 if USE_MUSE else sy.reverb(ld.x, 0.35, ir("hall"))) + sy.reverb(fx.x, 0.25, ir()) * 0.6

    def hammond(p):
        mchords(p, ch, [[(2, 2), (6, 3), (10, 2), (14, 2)], [(2, 2), (6, 2), (10, 4)]], 67, 58, vel=88)

    sop = [x[:4] for x in two_cycles(LINE)]
    if not USE_MUSE:
        return g, {"still": [(still, 1.0)], "drift": [(drift, 1.0)], "rush": [(rush, 0.75)], "redline": [(redline, 0.8)]}
    return g, {"still": [(still, 1.0)], "drift": [(drift, 1.0)],
               "rush": [muse("organ", "organ", hammond, 0.6, 0.3), (rush, 0.35)],
               "redline": [muse("sax", "soprano", lambda p: mline(p, sop, 0, 96, even=True), 0.75, 0.35, "f"),
                           (redline, 0.5)]}


def _with_lag(gs, lag):
    g, spec = gs
    spec["_lag"] = {**spec.get("_lag", {}), **lag}
    return g, spec


USE_MUSE = True
INSTALL = False
INSTALL_SETS = ("liquid", "liquid-shuffle", "nightdrive", "sunny-alto", "rainy", "dusk")  # drafts the owner picked
# (nightdrive: owner 2026-11-25 "i like night drive"; sunny-alto, rainy, dusk: "add sunny alto and rainy to mix
# and dusk" - sunny's ALTO lead variant installs as assets/music/sunny, dusk is tools/music/recipes/dusk.json)
# (a branch installs as its draft: owner 2026-11-22 picked the "shuffle" hats for liquid)
ROOT = os.path.dirname(os.path.dirname(HERE))
DRAFTS = {"liquid": liquid, "house": house, "dark": dark, "garage": garage,
          # the hi-hat branches of the liquid cue (owner 2026-11-22)
          "liquid-fixed": lambda: liquid("fixed"), "liquid-tight": lambda: liquid("tight"),
          "liquid-breathe": lambda: liquid("breathe"), "liquid-shuffle": lambda: liquid("shuffle"),
          # (liquid as installed with its alto sax on time: owner to decide, 2026-11-25)
          "liquid-fixed": lambda: _with_lag(liquid("shuffle"), {"alto": LIQUID_ALTO_LAG_FIXED})}


# ====================================================================================== render

def active_rms(x: np.ndarray) -> float:
    m = x.mean(1)
    hop = 2048
    fr = np.array([np.sqrt((m[i:i + hop] ** 2).mean()) for i in range(0, len(m) - hop, hop)])
    if fr.max() <= 0:
        return 0.0
    act = fr[fr > fr.max() * 0.05]
    return float(np.sqrt((act ** 2).mean()))


PREVIEW_OGG_LEVEL = 0.5  # (drafts, previews, snippets; what's installed uses build.INSTALL_OGG_LEVEL)


def write_ogg(x: np.ndarray, path: str, level: float = PREVIEW_OGG_LEVEL) -> None:
    import soundfile
    x = np.clip(x, -1, 1).astype(np.float32)
    with soundfile.SoundFile(path, "w", SR, 2, format="OGG", subtype="VORBIS", compression_level=level) as f:
        for i in range(0, len(x), 65536):
            f.write(x[i:i + 65536])


# MuseScore's renders come out late against the grid: measured 2026-11-22 on the liquid stems, the
# kit's kick a steady 29 ms and the keys about 26 ms behind the numpy drums (owner: "the hi-hats ...
# sound out of the beat"). The loops are seamless, so they're rolled earlier by this much.
MUSE_LAG_MS = 28.0
# per Muse instrument, where a measured lag differs from MUSE_LAG_MS. (Liquid's legato alto sax measures
# 2.9 ms, so at 28 it plays ~25 ms early in the installed liquid; that stays as it is until the owner
# decides: the "liquid-fixed" draft has the 2.9.)
MUSE_LAG_KIND: dict[str, float] = {}
LIQUID_ALTO_LAG_FIXED = 2.9
_DRAFT_LAG: dict[str, float] = {}  # the draft being rendered's own measured lags (spec "_lag"), over the two above
MIN_FREE_GB = 10.0  # (2026-11-25: stop the drafts well before the disk is tight)


CACHE_DIR = [""]  # the content-hashed render cache (tools/music/render_pool.py); main() sets it
WORKERS = [4]


def _job(name: str, g: Grid, entry):
    """The render job for a Muse ("muse", tag, kind, make, ...) or MS Basic ("gm", tag, program, make,
    ...) entry: its cache key is a hash of the part's notes and render settings, not of its tag."""
    import render_pool as rp
    from compose import repeat
    from mxl import BAR
    part = repeat(entry[3](), g.bars * BAR, 2)
    base = name.split("-")[0]
    cache = CACHE_DIR[0] or os.path.join(ROOT, "qa", "out", "music_drafts", "_work", "cache")
    if entry[0] == "muse":
        return rp.Job(f"{base}_{entry[1]}", "muse", part, g.bars * 2 + 2, g.bpm, g.n, fix=MUSE[entry[2]][3],
                      cache_dir=cache)
    return rp.Job(f"{base}_gm_{entry[1]}", "gm", part, g.bars * 2 + 2, g.bpm, g.n, program=entry[2], cache_dir=cache)


def jobs_for(name: str) -> list:
    g, spec = DRAFTS[name]()
    return [_job(name, g, e) for k in ORDER for e in spec[k] if e[0] in ("muse", "gm")]


def _rendered(work: str, name: str, g: Grid, entry) -> tuple[np.ndarray, str]:
    import render_pool as rp
    job = _job(name, g, entry)
    if not job.cached():
        rp.render_jobs([job], work, 1)
    return job.load(), job.tag


def _after(loop: np.ndarray, tag: str, kind: str, wet: float, post) -> np.ndarray:
    lag = _DRAFT_LAG.get(tag, _DRAFT_LAG.get(kind, MUSE_LAG_KIND.get(kind, MUSE_LAG_MS)))  # (by part, then instrument)
    if lag:
        loop = np.roll(loop, -int(lag / 1000.0 * SR), axis=0)
    if post:
        loop = np.asarray(post(loop), np.float32)
    return sy.reverb(loop, wet, ir("hall")) if wet else loop


def render_muse_entry(work: str, name: str, g: Grid, entry) -> np.ndarray:
    """("muse", tag, kind, make, level, wet[, post]): the cached raw render, rolled for MuseScore's
    lag, then `post` (a delay or filter on the loop), then reverb."""
    loop, tag = _rendered(work, name, g, entry)
    return _after(loop, tag, entry[2], entry[5], entry[6] if len(entry) > 6 else None)


GM_SOUNDFONT = "/Applications/MuseScore 4.app/Contents/Resources/sound/MS Basic.sf3"


def render_gm_entry(work: str, name: str, g: Grid, entry) -> np.ndarray:
    """("gm", tag, program0, make, level, wet, post, raw): a part on MuseScore's bundled General MIDI
    soundfont (MS Basic; owner 2026-11-25 "try both"), cached, rolled for its lag, `post`, reverb."""
    loop, tag = _rendered(work, name, g, entry)
    return _after(loop, tag, "gm", entry[5], entry[6])


GEARS = {"still": 0, "drift": 1, "rush": 2, "redline": 3}
# The installed liquid set's active RMS per gear (dBFS): a snippet of a whole gear is set to it (every
# set is matched to liquid within ~1 dB), a snippet of soloed parts gets a typical master gain.
LIQUID_GEAR_DB = [-26.54, -22.82, -21.49, -21.03]
SOLO_GAIN = 0.46


def write_snippet(name, g, spec, stems, out, gear: int, soloed: bool, start: int, seconds: float):
    """A 15-20 s clip for quick A/B: the gear's mix (or the soloed parts at that gear) from `start`."""
    bar_s = g.n / g.bars / SR
    bars = max(1, int(round(seconds / bar_s)))
    mix = sum(stems[k] * LAYERS[gear][i] for i, k in enumerate(ORDER))
    if soloed:
        mix = mix * SOLO_GAIN
    else:
        mix = mix * (10 ** (LIQUID_GEAR_DB[gear] / 20) / max(1e-9, active_rms(mix)))
    a = g.at(start % g.bars)
    clip = np.tile(mix, (2, 1))[a:a + int(round(bars * g.n / g.bars))].copy()
    f = int(0.3 * SR)
    clip[:f] *= np.linspace(0, 1, f)[:, None]
    clip[-f:] *= np.linspace(1, 0, f)[:, None]
    clip *= min(1.0, 0.85 / max(1e-9, np.abs(clip).max()))
    d = os.path.join(out, "snippets")
    os.makedirs(d, exist_ok=True)
    tag = ORDER[gear] + ("-" + "+".join(SNIPPET_PARTS[0]) if soloed else "")
    path = os.path.join(d, f"{name}_{tag}.ogg")
    write_ogg(clip, path)
    print(f"{name}: snippet {path} ({len(clip) / SR:.1f} s, bars {start}-{start + bars - 1})", flush=True)
    return path


SNIPPET_PARTS = [[]]


def render(name: str, out: str, target_rms: float = 0.12, snippet=None) -> None:
    """Render a draft's stems, menu and preview (and --install them); with `snippet` = (gear, soloed,
    start bar, seconds), only the stems up to that gear (or only the parts named in --parts) and a clip."""
    g, spec = DRAFTS[name]()
    only_parts = SNIPPET_PARTS[0] if snippet is not None else []
    only_stems = ORDER[: snippet[0] + 1] if snippet is not None else None
    _DRAFT_LAG.clear()
    _DRAFT_LAG.update(spec.get("_lag", {}))
    work = os.path.join(out, "_work")
    os.makedirs(work, exist_ok=True)
    stems = {}
    parts = {}  # stem -> [(label, levelled audio)] (for --snippet)
    for k in ORDER:
        acc = np.zeros((g.n, 2), np.float32)
        parts[k] = []
        if only_stems is not None and k not in only_stems:
            stems[k] = acc
            continue
        for ei, entry in enumerate(spec[k]):
            label = entry[1] if entry[0] in ("muse", "gm") else getattr(entry[0], "__name__", "synth")
            label = f"{k}_synth{ei}" if label == "<lambda>" else label
            if only_parts and not any(p in label for p in only_parts):
                continue
            raw = False  # (a "raw" entry is already levelled against a sibling: rush/redline halves of one sound)
            if entry[0] == "muse":
                x, level = render_muse_entry(work, name, g, entry), entry[4]
            elif entry[0] == "gm":
                x, level, raw = render_gm_entry(work, name, g, entry), entry[4], entry[7]
            else:
                fn, level = entry[:2]
                raw = len(entry) > 2 and entry[2] == "raw"
                x = np.asarray(fn(g), np.float32)
            assert x.shape == (g.n, 2), (name, k, x.shape)
            r = active_rms(x)
            xl = x * (level if raw else (0.1 * level / r if r > 0 else 0))
            parts[k].append((label, xl))
            acc += xl
        stems[k] = sy.circ_hp(acc, 30.0)
    if snippet is not None:
        return write_snippet(name, g, spec, stems, out, *snippet)
    full = sum(stems[k] * LAYERS[3][i] for i, k in enumerate(ORDER))
    gain = target_rms / max(1e-9, active_rms(full))
    # (a draft may ask for a lower ceiling: the 2026-11-25 drafts keep every gear under -1 dBFS)
    peak_cap = spec.get("_peak", 0.95)
    top = max(np.abs(sum(stems[k] * LAYERS[gr][i] for i, k in enumerate(ORDER))).max() for gr in range(4))
    gain = min(gain, peak_cap / max(1e-9, top))
    d = os.path.join(out, name)
    os.makedirs(d, exist_ok=True)
    for k in ORDER:
        write_ogg(stems[k] * gain, os.path.join(d, f"run_{k}.ogg"))
    # the menu theme: by default the loop without the break or the lead (still + rush); a draft can
    # give its own calm mix ("_menu"), set as loud as that default would be
    plain_menu = (stems["still"] + stems["rush"]) * 0.8
    menu = plain_menu
    if "_menu" in spec:
        menu = np.asarray(spec["_menu"](g, stems), np.float32)
        menu *= active_rms(plain_menu) / max(1e-9, active_rms(menu))
    menu = menu * min(gain, peak_cap / max(1e-9, np.abs(menu).max()))
    write_ogg(menu, os.path.join(d, f"menu_{name.split('-')[0]}.ogg"))
    # the preview: the loop tiled, the stems following the gear; by default 8 bars per gear then
    # Redline to 48 bars; a draft can give its own walk ("_preview": [(gear, bars), ...])
    bar = g.at(1)
    walk = spec.get("_preview") or [(0, 8), (1, 8), (2, 8), (3, 24)]
    total = sum(b for _, b in walk)
    reps = -(-total // g.bars)
    n = int(round(g.n * total / g.bars))
    pv = np.zeros((n, 2), np.float32)
    k_s = int(0.35 * SR)
    for i, k in enumerate(ORDER):
        env = np.concatenate([np.full(int(round(b * g.n / g.bars)), LAYERS[gr][i], np.float32) for gr, b in walk])
        env = np.pad(env, (0, max(0, n - len(env))), mode="edge")[:n]
        env = np.convolve(env, np.ones(k_s) / k_s, mode="same").astype(np.float32)
        pv += np.tile(stems[k], (reps, 1))[:n] * env[:, None]
    pv *= gain
    pv[-int(2 * SR):] *= np.linspace(1, 0, int(2 * SR))[:, None]
    pv_name = f"{name}_preview.ogg"
    if "_variant" in spec:  # (A/B/C branches side by side: <draft>_preview_A.ogg ...)
        pv_name = f"{name.split('-')[0]}_preview_{spec['_variant']}.ogg"
    write_ogg(pv, os.path.join(out, pv_name))
    if INSTALL and name in INSTALL_SETS:
        import build
        dst = os.path.join(ROOT, "assets", "music", name.split("-")[0])
        os.makedirs(dst, exist_ok=True)
        for k in ORDER:
            write_ogg(stems[k] * gain, os.path.join(dst, f"run_{k}.ogg"), build.INSTALL_OGG_LEVEL)
        # the menu: the same loop without the break or the lead (pad, shaker, keys, strings, reese)
        write_ogg(menu, os.path.join(dst, f"menu_{name.split('-')[0]}.ogg"), build.INSTALL_OGG_LEVEL)
        print(f"  installed {dst}", flush=True)
    print(f"{name}: {g.bpm} bpm, loop {g.n / SR:.1f} s, gain {gain:.2f}, preview {n / SR:.0f} s", flush=True)


def main() -> None:
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "qa", "out", "music_drafts"))
    ap.add_argument("--only", default="")
    ap.add_argument("--install", action="store_true", help="also write the picked sets into assets/music/<name>/")
    ap.add_argument("--target-rms", type=float, default=0.12)
    ap.add_argument("--synth-only", action="store_true", help="no MuseScore: synth stand-ins for the Muse parts")
    ap.add_argument("--workers", type=int, default=4, help="MuseScore renders at once (at most render_pool.MAX_WORKERS)")
    ap.add_argument("--cache", default="", help="the render cache folder (default <out>/_work/cache)")
    ap.add_argument("--render-only", action="store_true", help="render the parts into the cache, mix nothing")
    ap.add_argument("--snippet", default="", help="a 15-20 s clip instead of the set: GEAR[:START_BAR[:SECONDS]], "
                    "e.g. redline:16:18 (with --parts to solo parts by tag, e.g. --parts alto2,keys2)")
    ap.add_argument("--parts", default="", help="with --snippet: only the parts whose tag contains one of these")
    ap.add_argument("--recipe", action="append", default=[], help="a liquid_recipe config (.json) to render as a draft")
    a = ap.parse_args()
    import drafts_more  # the 2026-11-25 drafts: liquid siblings and branches (and the dropped synthwave sets)
    import render_pool
    DRAFTS.update(drafts_more.drafts(sys.modules[__name__]))
    names = [n for n in a.only.split(",") if n]
    if a.recipe:
        import liquid_recipe
        for path in a.recipe:
            nm = liquid_recipe.register(sys.modules[__name__], path)
            names.append(nm)
    if not names:
        names = list(DRAFTS)
    global USE_MUSE, INSTALL
    USE_MUSE = not a.synth_only
    INSTALL = a.install
    CACHE_DIR[0] = a.cache or os.path.join(a.out, "_work", "cache")
    os.makedirs(a.out, exist_ok=True)
    if USE_MUSE:
        t0 = time.time()
        jobs = [j for name in names for j in jobs_for(name)]
        st = render_pool.render_jobs(jobs, os.path.join(a.out, "_work"), a.workers)
        print(f"parts: {len(jobs)} ({len({j.key for j in jobs})} distinct), rendered {len(st['rendered'])} "
              f"in {st['wall']} s with {a.workers} worker(s) (ended on {st['workers']}); "
              f"{time.time() - t0:.1f} s with hashing", flush=True)
    if a.render_only:
        return
    snip = None
    if a.snippet:
        bits = a.snippet.split(":")
        SNIPPET_PARTS[0] = [p for p in a.parts.split(",") if p]
        snip = (GEARS[bits[0]], bool(SNIPPET_PARTS[0]), int(bits[1]) if len(bits) > 1 else 0,
                float(bits[2]) if len(bits) > 2 else 18.0)
    for name in names:
        t1 = time.time()
        render(name, a.out, a.target_rms, snip)
        print(f"  ({name}: mixed in {time.time() - t1:.1f} s)", flush=True)


if __name__ == "__main__":
    main()
