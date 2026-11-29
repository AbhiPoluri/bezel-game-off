"""Bezel's second soundtrack, for the grey concrete city: cyber-funk. Two original pieces in
D dorian (the B natural is the funk; A7#9 is the neon turnaround). Written as data, like compose.py.

  * "Low Rent"  - the menu: laid-back Wurlitzer chords, a lazy electric bass, rim and kick, a
                  neon pad and a soft saw lead. 84 bpm, 16 bars.
  * "Live Wire" - the run cue, 126 bpm, 32 bars (A A' B A''), four stems that loop together:
        still   - punchy kick on a funk pattern, 16th hats, a sidechained saw pad
        drift   - the groove: syncopated electric bass with octave pops; kit backbeat with ghost
                  notes; a clap on the backbeat
        rush    - Wurlitzer offbeat stabs, a 16th synth arp with echoes, saw-brass hits
        redline - the saw lead hook, open hats, risers, crashes and tom fills

Two sound sources: Muse Sounds instruments rendered through MuseScore (spec entries "muse":
Electric Bass, Wurlitzer, drum kit) and synthesis in numpy (entries "synth", tools/music/synth.py).
No samples, no quoted tunes.
"""
from __future__ import annotations

import numpy as np

import synth as sy
from compose import repeat
from mxl import BAR, Part

SR = sy.SR
REPS = 2

RUN_BPM = 126  # 44100*60/126 = 21000 samples per beat exactly
MENU_BPM = 84  # 31500 samples per beat
ST = 3  # ticks per 16th (mxl: 12 ticks per quarter)

# quality -> (chord tones, rootless voicing) as semitones over the root
QUAL = {
    "m9": ((0, 3, 7, 10, 14), (3, 7, 10, 14)),
    "m7": ((0, 3, 7, 10), (3, 7, 10, 14)),
    "9": ((0, 4, 7, 10, 14), (4, 7, 10, 14)),
    "maj7": ((0, 4, 7, 11, 14), (4, 7, 11, 14)),
    "7#9": ((0, 4, 7, 10, 15), (4, 10, 15, 19)),
}
PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11, "Bb": 10, "Eb": 3}

_A = "Dm9 Dm9 G9 G9 Dm9 Dm9 Bbmaj7 A7#9"
RUN_CHART = (_A + " " + _A + " Fmaj7 Fmaj7 Em7 A7#9 Bbmaj7 Bbmaj7 Gm9 A7#9 " + _A).split()
MENU_CHART = "Dm9 Dm9 Bbmaj7 Bbmaj7 Gm9 Gm9 A7#9 A7#9 Dm9 Dm9 Bbmaj7 Bbmaj7 Em7 A7#9 Dm9 A7#9".split()
RUN_BARS = len(RUN_CHART)
MENU_BARS = len(MENU_CHART)


def chord(sym: str) -> tuple[int, str]:
    root = sym[:2] if len(sym) > 1 and sym[1] == "b" else sym[:1]
    q = sym[len(root):]
    return PC[root], {"m9": "m9", "m7": "m7", "9": "9", "maj7": "maj7", "7#9": "7#9"}[q]


def near(pc: int, ref: float, lo: int, hi: int) -> int:
    return min((m for m in range(lo, hi + 1) if m % 12 == pc % 12), key=lambda m: abs(m - ref))


def voicing(sym: str, lo=57, hi=74, ref=64) -> list[int]:
    r, q = chord(sym)
    base = near(r, ref - 5, lo - 12, hi)
    v = [base + i for i in QUAL[q][1]]
    while min(v) < lo:
        v = [m + 12 for m in v]
    while max(v) > hi + 3:
        v = [m - 12 for m in v]
    return sorted(v)


def runs(chart):
    """[(first bar, bars, chord)] merging repeated chords, at most 4 bars a run."""
    out = []
    for b, c in enumerate(chart):
        if out and out[-1][2] == c and out[-1][1] < 4:
            out[-1] = (out[-1][0], out[-1][1] + 1, c)
        else:
            out.append((b, 1, c))
    return out


class Grid:
    def __init__(self, bpm: int, bars: int):
        self.spb = SR * 60 // bpm
        assert self.spb * bpm == SR * 60
        self.bars = bars
        self.n = self.spb * 4 * bars
        self.s16 = self.spb // 4
        assert self.s16 * 4 == self.spb

    def at(self, bar: int, step: float = 0) -> int:
        return int(bar * 4 * self.spb + step * self.s16)


# ======================================================================================
# Muse Sounds parts
# ======================================================================================

def kit() -> Part:
    return Part("P1", "Drumset", "drum.group.set", 1, "perc", True)


def bass_root(sym: str) -> int:
    return near(chord(sym)[0], 34, 28, 39)


def iv(sym: str, name: str) -> int:
    r, q = chord(sym)
    tones = QUAL[q][0]
    return {"R": 0, "O": 12, "3": tones[1], "5": 7, "7": tones[3], "4": 5}[name]


# (step, interval, 16ths, articulation). Two-bar cell; "L" leads a half step into the next root.
BASS_A = [(0, "R", 2, "accent"), (3, "R", 1, "staccato"), (4, "O", 1, "staccato"), (6, "7", 1, "staccato"),
          (7, "O", 1, "accent"), (10, "5", 2, None), (12, "R", 1, "staccato"), (14, "3", 1, "staccato"),
          (15, "5", 1, "staccato")]
BASS_B = [(0, "R", 3, "accent"), (3, "O", 1, "staccato"), (5, "R", 1, "staccato"), (6, "7", 2, None),
          (8, "5", 1, "staccato"), (10, "O", 1, "accent"), (11, "7", 1, "staccato"), (12, "5", 2, None),
          (15, "L", 1, "staccato")]


def funk_bass(chart, cells=(BASS_A, BASS_B), dyn="mf") -> Part:
    p = Part("P1", "Electric Bass", "pluck.bass.electric", 34, "F", dyn={0: dyn})
    for b, c in enumerate(chart):
        r = bass_root(c)
        nxt = bass_root(chart[(b + 1) % len(chart)])
        for s, name, d, art in cells[b % 2]:
            m = nxt - 1 if name == "L" else r + iv(c, name)
            p.add(b * BAR + s * ST, d * ST, m, 100 if art == "accent" else 82, art=art)
    return p


def backbeat(bars: int) -> Part:
    p = kit()
    for b in range(bars):
        hits = [(4, 38, 105, 2, "accent"), (12, 38, 105, 2, "accent"), (7, 38, 40, 1, None), (9, 38, 36, 1, None)]
        hits.append((15, 38, 44, 1, None) if b % 2 else (14, 38, 38, 1, None))
        for s, m, v, d, art in sorted(hits):
            p.add(b * BAR + s * ST, d * ST, m, v, art=art)
    return p


def wurly_stabs(chart, dyn="mf") -> Part:
    p = Part("P1", "Wurlitzer", "keyboard.piano.electric", 5, dyn={0: dyn})
    pats = [[(2, 2), (6, 1), (10, 2), (13, 1)], [(0, 1), (2, 2), (7, 1), (10, 1), (12, 2)]]
    for b, c in enumerate(chart):
        v = voicing(c)
        for s, d in pats[b % 2]:
            p.add(b * BAR + s * ST, d * ST, v, 92 if s in (2, 10) else 76, art="staccato" if d == 1 else None)
    return p


def kit_fx(bars: int) -> Part:
    """Redline: crashes on the section heads, a tom run into every eighth bar."""
    p = kit()
    for b in range(bars):
        if b % 8 == 0:
            p.add(b * BAR, 4 * ST, 49, 105)
        elif b % 4 == 0:
            p.add(b * BAR, 4 * ST, 57, 85)
        if b % 8 == 7:
            for i, m in enumerate((50, 50, 48, 48, 47, 47, 45, 41)):
                p.add(b * BAR + (8 + i) * ST, ST, m, 82 + 3 * i)
    return p


def wurly_menu(chart) -> Part:
    p = Part("P1", "Wurlitzer", "keyboard.piano.electric", 5, dyn={0: "mp"})
    for b, c in enumerate(chart):
        v = voicing(c, 55, 72, 62)
        for s, d, vel in ((0, 5, 70), (6, 2, 62), (10, 4, 66)):
            p.add(b * BAR + s * ST, d * ST, v, vel)
    return p


MENU_BASS = [[(0, "R", 5, None), (6, "5", 2, "staccato"), (10, "O", 2, None), (14, "7", 2, "staccato")],
             [(0, "R", 6, None), (7, "R", 1, "staccato"), (10, "5", 3, None), (15, "L", 1, "staccato")]]


def menu_kit(bars: int) -> Part:
    p = kit()
    for b in range(bars):
        for s, m, v in ((0, 36, 92), (4, 37, 70), (10, 36, 80), (12, 37, 74), (15, 37, 40)):
            p.add(b * BAR + s * ST, ST, m, v)
    return p


# ======================================================================================
# Synth parts: fn(grid) -> stereo loop (N, 2)
# ======================================================================================

IR = None


def ir():
    global IR
    if IR is None:
        IR = sy.concrete_ir(1.8, 5000, seed=7)
    return IR


def echoes(buf: sy.Buf, t: int, x, gain: float, pan: float, delay: int, taps=((0.4, 1), (0.18, -1))):
    """Add a one-shot plus ping-pong echoes (delay in samples)."""
    buf.add(t, x, gain, pan)
    for k, (a, side) in enumerate(taps, 1):
        buf.add(t + k * delay, x, gain * a, -side * 0.6)


KICK_PATS = [[(0, 1.0), (6, 0.75), (10, 0.9)], [(0, 1.0), (3, 0.6), (8, 0.85), (14, 0.7)]]


def kicks(g: Grid, pats=KICK_PATS, seed=1):
    buf = sy.Buf(g.n)
    k = sy.kick(seed, tune=52.0, length=0.4, drive=1.7)
    for b in range(g.bars):
        for s, a in pats[b % 2]:
            buf.add(g.at(b, s), k, a)
    return buf.x


def hats(g: Grid, open_=False, seed=3, every=1):
    buf = sy.Buf(g.n)
    if open_:
        hs = [sy.hat(True, seed + i, 1.1 + 0.05 * i) for i in range(3)]
        for b in range(g.bars):
            for i, s in enumerate((2, 6, 10, 14)):
                buf.add(g.at(b, s), hs[(b + i) % 3], 0.9 if s in (6, 14) else 0.65, pan=0.35)
        return sy.reverb(buf.x, 0.25, ir())
    hs = [sy.hat(False, seed + i, 1.15 + 0.04 * i) for i in range(4)]
    acc = [1.0, 0.3, 0.6, 0.38]
    for b in range(g.bars):
        for s in range(0, 16, every):
            buf.add(g.at(b, s), hs[(s + b) % 4], acc[s % 4], pan=-0.3 if s % 2 else 0.2)
    return sy.reverb(buf.x, 0.15, ir())


def neon_pad(g: Grid, chart, cutoff=1800, depth=0.55, seed=5):
    buf = sy.Buf(g.n)
    bar = 4 * g.spb
    for b0, n, c in runs(chart):
        r, _ = chord(c)
        notes = [near(r, 50, 45, 56)] + voicing(c, 57, 74, 64)
        xf = int(0.25 * SR)
        x = sy.pad_note(notes, (n * bar + 2 * xf) / SR, seed=seed + b0, cutoff=cutoff, attack=2 * xf / SR)
        buf.add(g.at(b0) - xf, x)
    pos = np.arange(g.n)
    lfo = 0.85 + 0.15 * np.sin(2 * np.pi * pos * (g.bars // 2) / g.n)
    x = buf.x * (sy.pump(pos, g.spb, depth) * lfo)[:, None]
    return sy.reverb(x.astype(np.float32), 0.45, ir())


def claps(g: Grid):
    buf = sy.Buf(g.n)
    cl = [sy.clap(i) for i in range(2)]
    for b in range(g.bars):
        for i, s in enumerate((4, 12)):
            buf.add(g.at(b, s), cl[i], 1.0, pan=0.1 - 0.2 * i)
    return sy.reverb(buf.x, 0.5, ir())


ARP = [0, 1, 2, 3, 4, 3, 2, 1, 0, 2, 4, 2, 3, 1, 4, 2]


def arp(g: Grid, chart):
    """16th synth arp through each chord's tones, a dotted-eighth ping-pong echo on top."""
    buf = sy.Buf(g.n)
    cache = {}
    delay = 3 * g.s16
    for b, c in enumerate(chart):
        r, q = chord(c)
        base = near(r, 62, 57, 68)
        tones = [base + i for i in QUAL[q][0]]
        for s in range(16):
            m = tones[ARP[s] % len(tones)] + (12 if b % 4 == 3 and s >= 8 else 0)
            key = (m, s % 4 == 0)
            if key not in cache:
                cache[key] = sy.pluck(m, seed=m, bright=1.15 if s % 4 == 0 else 0.85)
            echoes(buf, g.at(b, s), cache[key], 1.0 if s % 4 == 0 else 0.7, (-0.35, 0.35)[s % 2], delay,
                   taps=((0.3, 1),))
    return sy.reverb(sy.tiled(buf.x, lambda x: sy.hp(x, 180)), 0.3, ir())


def brass_hits(g: Grid, chart):
    buf = sy.Buf(g.n)
    for b, c in enumerate(chart):
        v = voicing(c, 60, 77, 67)
        if b % 2 == 0:
            buf.add(g.at(b, 0), sy.stab(v, seed=b), 1.0)
        else:
            nxt = voicing(chart[(b + 1) % len(chart)], 60, 77, 67)
            buf.add(g.at(b, 10), sy.stab(v, seed=b + 50, length=0.18), 0.65)
            buf.add(g.at(b, 14), sy.stab(nxt, seed=b, length=0.22), 0.85)
    return sy.reverb(buf.x, 0.35, ir())


# (bar, step, midi, 16ths) - the run's hook, an original line over the chart
HOOK_A = [
    (0, 0, 74, 3), (0, 3, 77, 3), (0, 6, 79, 2), (0, 8, 81, 4), (0, 12, 79, 2), (0, 14, 77, 2),
    (1, 0, 76, 6), (1, 6, 74, 2), (1, 8, 72, 8),
    (2, 0, 71, 3), (2, 3, 74, 3), (2, 6, 77, 4), (2, 10, 76, 2), (2, 12, 74, 4),
    (3, 2, 77, 2), (3, 4, 79, 4), (3, 8, 81, 3), (3, 11, 79, 5),
    (4, 0, 74, 3), (4, 3, 77, 3), (4, 6, 79, 2), (4, 8, 84, 4), (4, 12, 81, 4),
    (5, 0, 79, 6), (5, 6, 77, 2), (5, 8, 76, 8),
    (6, 0, 77, 4), (6, 4, 74, 2), (6, 6, 77, 2), (6, 8, 81, 6), (6, 14, 79, 2),
    (7, 0, 73, 4), (7, 4, 76, 2), (7, 6, 79, 2), (7, 8, 84, 4), (7, 12, 81, 4),
]
HOOK_B = [
    (0, 0, 81, 6), (0, 6, 79, 2), (0, 8, 77, 4), (0, 12, 76, 4),
    (1, 0, 72, 8), (1, 8, 77, 4), (1, 12, 81, 4),
    (2, 0, 79, 6), (2, 6, 76, 2), (2, 8, 74, 8),
    (3, 0, 73, 4), (3, 4, 76, 4), (3, 8, 79, 4), (3, 12, 82, 4),
    (4, 0, 81, 8), (4, 8, 77, 8),
    (5, 0, 74, 4), (5, 4, 77, 4), (5, 8, 81, 4), (5, 12, 86, 4),
    (6, 0, 82, 8), (6, 8, 81, 4), (6, 12, 79, 4),
    (7, 0, 76, 4), (7, 4, 73, 4), (7, 8, 84, 8),
]


def hook_line():
    out = []
    for sec, line in ((0, HOOK_A), (8, HOOK_A), (16, HOOK_B), (24, HOOK_A)):
        for b, s, m, d in line:
            if sec == 8 and b == 7 and s == 8:  # A' answers lower before the bridge
                m = 81
            out.append((sec + b, s, m, d))
    return out


def lead(g: Grid, line, vib=18.0, wet=0.4, taps=((0.35, 1), (0.15, -1)), bright=1.0):
    buf = sy.Buf(g.n)
    delay = 3 * g.s16
    for i, (b, s, m, d) in enumerate(line):
        x = sy.lead_note(m, d * g.s16 / SR * 0.92, seed=i, vib_cents=vib, bright=bright)
        echoes(buf, g.at(b, s), x, 1.0, 0.0, delay, taps=taps)
    return sy.reverb(buf.x, wet, ir())


def risers(g: Grid):
    """Noise that climbs through the last four bars of every eight and cuts on the downbeat."""
    bar = 4 * g.spb
    eight = 8 * bar
    n = g.n
    pos = np.arange(n)
    ph = (pos % eight) / eight
    w = np.clip((ph - 0.5) / 0.5, 0, 1)
    bands = [(300, 900), (700, 2000), (1500, 4500), (3500, 9000), (7000, 16000)]
    out = np.zeros(n)
    for i, (lo, hi) in enumerate(bands):
        nb = sy.tiled(np.random.default_rng(40 + i).standard_normal(n)[:, None], lambda x: sy.bp(x, lo, hi))[:, 0]
        centre = i / (len(bands) - 1)
        out += nb * np.clip(1 - np.abs(w - centre) * (len(bands) - 1), 0, 1)
    out *= w ** 2
    st = np.stack([out, np.roll(out, 211)], 1)
    return sy.reverb(st.astype(np.float32), 0.35, ir())


def rain(g: Grid):
    """Neon rain on concrete: a soft high hiss, breathing slowly."""
    n = g.n
    pos = np.arange(n)
    x = sy.tiled(np.random.default_rng(19).standard_normal((n, 2)), lambda v: sy.bp(v, 2500, 11000))
    amp = 0.6 + 0.4 * np.sin(2 * np.pi * pos * 3 / n + 2.0) ** 2
    return (x * amp[:, None]).astype(np.float32)


MENU_LEAD = [
    (0, 0, 69, 6), (0, 6, 72, 2), (0, 8, 74, 8), (1, 4, 77, 4), (1, 8, 76, 8),
    (2, 0, 74, 12), (2, 12, 72, 4), (3, 0, 69, 14),
    (4, 0, 70, 6), (4, 6, 74, 2), (4, 8, 77, 8), (5, 0, 76, 4), (5, 4, 74, 4), (5, 8, 72, 8),
    (6, 0, 73, 8), (6, 8, 76, 8), (7, 0, 79, 8), (7, 8, 77, 6),
    (8, 0, 81, 8), (8, 8, 77, 8), (9, 0, 79, 6), (9, 6, 77, 2), (9, 8, 74, 8),
    (10, 0, 77, 14), (11, 0, 76, 8), (11, 8, 74, 8),
    (12, 0, 74, 8), (12, 8, 71, 8), (13, 0, 73, 8), (13, 8, 79, 8), (14, 0, 77, 14), (15, 0, 76, 8), (15, 8, 73, 6),
]


# ======================================================================================
# Pieces. Stem entries: ("muse", name, Part, level, instrument id override or None, reverb wet)
#                       ("synth", name, fn(grid) -> loop, level)
# ======================================================================================

def _rep(p: Part, bars: int) -> Part:
    return repeat(p, bars * BAR, REPS)


def run_spec():
    g = Grid(RUN_BPM, RUN_BARS)
    n, ch = RUN_BARS, RUN_CHART
    stems = {
        "still": [
            ("synth", "kick", kicks, 1.0),
            ("synth", "hats", hats, 0.38),
            ("synth", "pad", lambda g: neon_pad(g, ch), 0.5),
        ],
        "drift": [
            ("muse", "bass", _rep(funk_bass(ch), n), 1.0, None, 0.0),
            ("muse", "snare", _rep(backbeat(n), n), 0.6, None, 0.2),
            ("synth", "clap", claps, 0.3),
        ],
        "rush": [
            ("muse", "wurly", _rep(wurly_stabs(ch), n), 0.62, "wurlitzer-piano", 0.25),
            ("synth", "arp", lambda g: arp(g, ch), 0.42),
            ("synth", "brass", lambda g: brass_hits(g, ch), 0.36),
        ],
        "redline": [
            ("synth", "lead", lambda g: lead(g, hook_line()), 0.72),
            ("synth", "ohats", lambda g: hats(g, True), 0.3),
            ("synth", "risers", risers, 0.24),
            ("muse", "kitfx", _rep(kit_fx(n), n), 0.4, None, 0.2),
        ],
    }
    return {"bars": n, "bpm": RUN_BPM, "grid": g, "stems": stems}


def menu_spec():
    g = Grid(MENU_BPM, MENU_BARS)
    n, ch = MENU_BARS, MENU_CHART
    stems = {
        "menu": [
            ("muse", "wurly", _rep(wurly_menu(ch), n), 0.75, "wurlitzer-piano", 0.3),
            ("muse", "bass", _rep(funk_bass(ch, MENU_BASS, "mp"), n), 0.8, None, 0.0),
            ("muse", "kit", _rep(menu_kit(n), n), 0.5, None, 0.2),
            ("synth", "hats", lambda g: hats(g, every=2), 0.25),
            ("synth", "pad", lambda g: neon_pad(g, ch, cutoff=1300, depth=0.25), 0.5),
            ("synth", "lead", lambda g: lead(g, MENU_LEAD, vib=24.0, wet=0.7, bright=0.6,
                                             taps=((0.4, 1), (0.22, -1), (0.1, 1))), 0.5),
            ("synth", "rain", rain, 0.1),
        ],
    }
    return {"bars": n, "bpm": MENU_BPM, "grid": g, "stems": stems}
