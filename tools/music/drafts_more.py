"""More soundtrack drafts for Bezel (owner 2026-11-25: "I want more music so there's some variety";
then "make some similar ones to liquid"; then "some synthwave 2000s style ones too"; "try both").

Registered into tools/music/drafts.py (run that):

    python3 -I tools/music/drafts.py --only sunny,nightdrive,soulful --target-rms 0.089
    python3 -I tools/music/drafts.py --only synthdrive-a,synthdrive-b,synthdrive-c --target-rms 0.089

Three liquid siblings, the same family as the installed liquid set (a Muse kit break with the synth
kick under it, ONE clean synth snare, the liquid "shuffle" hats, a warm sub, Muse keys and horns),
each its own song; 32 bars, A A' B A'':
  sunny       172 bpm, D major: bright Suitcase, bouncy Muse electric bass, soprano sax hook
  nightdrive  170 bpm, F minor: reese-sub, Muse violin pads, a sparse Wurly melody on a delay
  soulful     174 bpm, G minor ii-V harmony: Hammond, Muse electric bass, tenor sax calls answered by
              a trumpet, a busier ghost-note break that peaks at Redline
Two 2000s synthwave sets (four-on-the-floor, pumped saw stabs, filter sweeps, gated bass, a talky
formant lead, crunchy drums with one clap), each in branches that differ only in the synth source:
  synthdrive  128 bpm, C# minor: pumping saw bass; the lead and stabs open through the gears and
              Redline is the filter-open drop. Muse kit under the synth drums, Wurly accents.
  synthbounce 122 bpm, G mixolydian: disco octave bass doubled an octave up by Muse electric bass,
              chopped-chord hook, clap on 2 and 4, a soaring lead at Rush and Redline, Suitcase
              accents, a Muse trumpet doubling the hook at Redline.
  -a  numpy synths (tools/music/synth.py + drafts.py voices)
  -b  the same notes on MuseScore's bundled General MIDI soundfont (MS Basic.sf3, drafts.render_gm),
      with the same numpy filters, pumps and sweeps applied to the render
  -c  the hybrid picked after comparing A and B (see HYBRID)
Original material only: no samples, no quoted tunes, no imitation of any artist. No bells, no
orchestral drones, never two snares (or a snare and a clap) on one hit.

NO VOICE-LIKE TIMBRES, in any set, ever (owner 2026-11-25: "im not a fan of the choir/voice notes or
whatever its called"): no formant or talky leads (drafts.vox, formant_post, talky_voice), no choir or
"aah"/"ooh" pads (nothing vowel-filtered; GM 52-54 choir/voice and 85 voice lead are out), and no
soprano sax (the sunny hook the owner heard as a voice). Pads are plain detuned saws, keys or strings.
Owner verdict the same day: the synthwave sets are dropped (kept here, not installed), nightdrive is
installed, sunny goes on with a non-vocal lead, and new sets branch on liquid ("we should just keep
branching on liquid").
"""
from __future__ import annotations

import numpy as np

d = None  # the drafts module (set by drafts())
# MuseScore render lag per instrument, ms, measured 2026-11-25 on these drafts' raw renders, kept only
# where two methods agree (the kick's attack against the synth kick; the onset-strength curve
# cross-correlated with the score's note starts, and the median flux onset against the nearest 16th,
# both less their bias on numpy notes placed exactly): kit 23-25, Suitcase 25-27, Wurly 0-1.5,
# soprano 4-5.5, MS Basic (FluidSynth) 1.5-7. The electric bass, tenor, trumpet, violins and Hammond
# gave no clear peak (legato and humanised attacks), so they keep drafts.MUSE_LAG_MS (28, the liquid
# convention the owner approved).
LAG = {"kit": 25.0, "suitcase": 26.0, "wurly": 1.0, "soprano": 5.0, "gm": 4.5,
       "alto": 8.7,  # (alto: sunny v2's short, punchy line, a clear peak; liquid's legato alto is not affected)
       "bass": 0.0}  # (the real Muse electric bass, measured 2026-11-25 once it stopped importing as a choir bass)
sy = None
SR = 44100


# ====================================================================================== shared

def segs(ch):
    """Runs of one chord: [(first bar, bars, chord)]."""
    out = []
    for b, c in enumerate(ch):
        if out and out[-1][2] == c:
            out[-1][1] += 1
        else:
            out.append([b, 1, c])
    return [tuple(x) for x in out]


def lp_sweep(x, g, lo, hi, period_bars=8, shape=None):
    """A filter sweep from `lo` to `hi` Hz over each `period_bars` (exact loop: a function of position),
    by crossfading four fixed low-passes (log-spaced) of the tiled loop."""
    fs = np.geomspace(lo, hi, 4)
    bands = [sy.tiled(x, lambda y, f=f: sy.lp(y, f, 2)) for f in fs]
    pos = np.arange(len(x))
    u = (pos % (g.n * period_bars / g.bars)) / (g.n * period_bars / g.bars)
    # (the sweep closes again over the last 6% of each period, so it never snaps shut: a hard reset
    # from the open filter to the closed one is a step in the waveform, a click on ringing stabs)
    w = (shape(u) if shape else u) * np.clip((1 - u) / 0.06, 0, 1) * 3
    out = np.zeros_like(x)
    for i, bx in enumerate(bands):
        out += bx * np.clip(1 - np.abs(w - i), 0, 1)[:, None]
    return out.astype(np.float32)


def norm(x, rms=0.1):
    r = d.active_rms(x)
    return (x * (rms / r if r > 0 else 0)).astype(np.float32)


def crunch(x, drive=2.2):
    """Drum-bus crunch: soft clip plus a slow-ish compressor (envelope follower), loop-exact."""
    y = np.tanh(drive * x) / np.tanh(drive)
    env = sy.tiled(np.abs(y).mean(1, keepdims=True).repeat(2, 1), lambda v: sy.lp(v, 12))
    gr = 1 / (1 + 2.5 * np.clip(env - 0.12, 0, None))
    return (y * gr).astype(np.float32)


def kit_part(ch, kpats, hats=lambda b, s: (70 if s % 4 else 55) if s % 2 == 0 else None, extra=None):
    """A Muse kit pass: kick patterns per bar parity, hats per (bar, step) -> velocity or None.
    One voice, so a beat's hits are one chord. No snare here, ever (the snare is the synth one)."""
    def build(p):
        from mxl import BAR
        ST = d.ST
        hits = {}

        def hit(t, m, v):
            h = hits.setdefault(t, [[], 0])
            h[0].append(m)
            h[1] = max(h[1], v)
        for b in range(len(ch)):
            for s, v in kpats[b % len(kpats)]:
                hit(b * BAR + s * ST, 36, v)
            for s in range(16):
                v = hats(b, s)
                if v:
                    hit(b * BAR + s * ST, 42 if v > 0 else 46, abs(v))
            if extra:
                for s, m, v in extra(b):
                    hit(b * BAR + s * ST, m, v)
        for t in sorted(hits):
            p.add(t, d.ST, sorted(set(hits[t][0])), hits[t][1])
    return build


def synth_kick_layer(g, kick, kpats, gain=0.9):
    kb = sy.Buf(g.n)
    for b in range(g.bars):
        for s, a in kpats[b % len(kpats)]:
            kb.add(g.at(b, s), kick, a / 100 * gain)
    return kb.x


def synth_snare(g, ghosts, seed=20, tone=195, wet=0.22, backbeat=(4, 12), skip_bars=()):
    """The one snare: snare2 on the backbeat, ghosts per bar parity [(step, gain)]."""
    buf = sy.Buf(g.n)
    sn2 = [d.snare2(i + seed, tone) for i in range(3)]
    for b in range(g.bars):
        if b in skip_bars:
            continue
        for k, s in enumerate(backbeat):
            buf.add(g.at(b, s), sn2[(b + k) % 3], 1.0, 0.05)
        for s, a in ghosts[b % len(ghosts)]:
            buf.add(g.at(b, s), sn2[2], a, 0.15)
    return sy.reverb(buf.x, wet, d.ir())


def still_dnb(g, ch, kick, pad_ref=64, pad_cut=1400, pad_lo=45, kick_steps=(0,), seed=0):
    """Liquid's Still: a half-time kick, a rim on the 3, 8th shaker, a pad per chord."""
    buf = sy.Buf(g.n)
    for b in range(g.bars):
        for s in kick_steps:
            buf.add(g.at(b, s), kick, 1.0)
        buf.add(g.at(b, 8), d.rim(b + seed), 0.35, 0.15)
        for s in range(0, 16, 2):
            buf.add(g.at(b, s), d.shaker(s % 4 + seed), (0.5, 0.18, 0.32, 0.2)[s % 4] * 0.8, 0.25)
    pad = sy.Buf(g.n)
    for b0, n, c in segs(ch):
        r, _ = d.chord(c)
        x = sy.pad_note([d.near(r, pad_lo)] + d.voicing(c, pad_ref), g.dur(16 * n) + 0.5, seed=b0 + seed,
                        cutoff=pad_cut, attack=0.25)
        pad.add(g.at(b0) - int(0.25 * SR), x)
    return buf.x + sy.reverb(pad.x * 0.8, 0.5, d.ir("hall"))


def shuffle_hats(g, **kw):
    hb = sy.Buf(g.n)
    for b in range(g.bars):
        d.shuffle_bar(hb, g, b, **kw)
    return sy.reverb(hb.x, 0.15, d.ir())


def fx_dnb(g, seed=0, tamb=True, sections=(0, 8, 16, 24)):
    fx = sy.Buf(g.n)
    for bar in sections:
        fx.add(g.at(bar), d.crash(bar + seed), 0.6, 0.2)
        t, x = d.riser_into(g, bar, 2, seed=bar + seed)
        fx.add(t, x, 0.35)
    if tamb:
        for b in range(g.bars):  # (as liquid's shuffle Redline: a shaker on the "and"s, not a 16th wash)
            for s in (2, 6, 10, 14):
                fx.add(g.at(b, s), d.shaker(s + seed, 0.05), 0.3, 0.45)
    return sy.reverb(fx.x, 0.3, d.ir()) * 0.6


def ride_odd(g, seed=0, steps=(0,), every=2):
    rd = sy.Buf(g.n)
    for b in range(g.bars):
        if b % every == every - 1:
            for s in steps:
                rd.add(g.at(b, s), d.ride(s + seed), 0.45, 0.4)
    return sy.reverb(rd.x, 0.2, d.ir()) * 0.35


def delay_loop(x, g, steps=3, taps=((0.32, 1), (0.14, -1))):
    """A tempo delay over a whole rendered loop (circular), ping-ponged."""
    out = x.copy()
    dl = int(round(steps * g.s16))
    for k, (a, side) in enumerate(taps, 1):
        y = np.roll(x, k * dl, axis=0) * a
        if side > 0:
            y = y * np.array([0.35, 1.0], np.float32)
        else:
            y = y * np.array([1.0, 0.35], np.float32)
        out = out + y
    return out


def full_form(a8, a_end, bridge):
    """A A' B A'': the 8-bar A line, A' with its last bars replaced from a_end, B, A again."""
    return d.two_cycles(a8, a_end) + bridge + [(b + 24, s, m, dd) for b, s, m, dd in a8]


# ====================================================================================== sunny (172, D major)

def sunny():
    g = d.Grid(172, 32)
    A = ["Dmaj9", "Dmaj9", "F#m7", "F#m7", "Gmaj9", "Gmaj9", "A9sus", "A9"]
    A2 = A[:6] + ["Em9", "A9"]
    B = ["Gmaj9", "Gmaj9", "A9", "A9", "F#m7", "Bm9", "Em9", "A9sus"]
    ch = A + A2 + B + A
    kick = sy.kick(12, tune=52, length=0.32, drive=1.7)
    KP = [[(0, 100), (10, 90)], [(0, 100), (6, 62), (10, 86)]]
    GH = [[(7, 0.16), (9, 0.12)], [(3, 0.12), (11, 0.14), (15, 0.18)]]

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    def still(g):
        return still_dnb(g, ch, kick, pad_ref=66, pad_cut=2000, seed=3)

    def drift(g):
        sub = sy.Buf(g.n)
        for b in range(g.bars):  # the weight under the electric bass: a root on 1 and on the "a" of 3
            r, prev = root(b, 33), root(b - 1, 33)
            sub.add(g.at(b, 0), d.sub(r, g.dur(7), slide_from=prev if prev != r else None), 1.0)
            sub.add(g.at(b, 10), d.sub(r, g.dur(5)), 0.8)
        return synth_kick_layer(g, kick, KP, 0.7) + shuffle_hats(g, seed=70) + sub.x * 0.8

    def ebass(p):  # bouncy: octave pops and a fifth, a pickup into the next bar
        from mxl import BAR
        for b in range(len(ch)):
            r = root(b, 40)
            q = d.chord(ch[b])[1]
            fifth = 7
            pat = [(0, 0, 3, 100), (3, 12, 1, 82), (6, 0, 2, 92), (8, fifth, 2, 88), (10, 0, 2, 94),
                   (13, 12, 1, 80), (14, 10 if 10 in q else 7, 2, 84)]
            for s, iv, du, v in pat:
                p.add(b * BAR + s * d.ST, du * d.ST, r + iv, v, "staccato" if du == 1 else None)

    def keys(p):  # bright Suitcase: pushed off-beat chords, a different rhythm every other bar
        d.mchords(p, ch, [[(0, 3), (3, 3), (8, 2), (10, 4)], [(2, 2), (6, 4), (12, 4)]], 68, 59, vel=82)

    HOOK = [
        (0, 0, 81, 3), (0, 3, 83, 3), (0, 6, 85, 2), (0, 8, 86, 6), (0, 14, 85, 2),
        (1, 0, 81, 8), (1, 10, 78, 2), (1, 12, 81, 4),
        (2, 0, 85, 3), (2, 3, 81, 3), (2, 6, 78, 2), (2, 8, 76, 4), (2, 12, 73, 4),
        (3, 0, 76, 10), (3, 12, 78, 4),
        (4, 0, 79, 3), (4, 3, 81, 3), (4, 6, 83, 2), (4, 8, 86, 4), (4, 12, 83, 4),
        (5, 0, 81, 6), (5, 6, 79, 2), (5, 8, 78, 8),
        (6, 0, 76, 3), (6, 3, 79, 3), (6, 6, 81, 4), (6, 10, 83, 6),
        (7, 0, 85, 10), (7, 12, 81, 4),
    ]
    END = [(14, 0, 83, 4), (14, 4, 79, 4), (14, 8, 76, 8), (15, 0, 73, 6), (15, 6, 76, 2), (15, 8, 81, 8)]
    BR = [
        (16, 0, 86, 6), (16, 6, 83, 2), (16, 8, 79, 8), (17, 0, 81, 4), (17, 4, 83, 4), (17, 8, 86, 8),
        (18, 0, 85, 6), (18, 6, 83, 2), (18, 8, 81, 8), (19, 0, 79, 4), (19, 4, 81, 4), (19, 8, 85, 4), (19, 12, 86, 4),
        (20, 0, 85, 8), (20, 8, 81, 8), (21, 0, 83, 6), (21, 6, 81, 2), (21, 8, 78, 8),
        (22, 0, 79, 4), (22, 4, 78, 4), (22, 8, 76, 8), (23, 0, 74, 4), (23, 4, 76, 4), (23, 8, 79, 4), (23, 12, 81, 4),
    ]
    LINE = full_form(HOOK, END, BR)

    def rush(g):
        return ride_odd(g, 5)

    def redline(g):
        return fx_dnb(g, seed=11)

    M = d.muse
    if not d.USE_MUSE:
        return g, {"still": [(still, 1.0)], "drift": [(drift, 0.7), (lambda g: synth_snare(g, GH), 0.55)],
                   "rush": [(rush, 0.4)], "redline": [(redline, 0.45)], "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}
    return g, {"still": [(still, 1.0)],
               "drift": [M("kit", "kit", kit_part(ch, KP), 0.7, 0.15), (lambda g: synth_snare(g, GH), 0.55),
                         M("bass", "bass", ebass, 0.75, 0.0), (drift, 0.7)],
               "rush": [M("keys", "suitcase", keys, 0.8, 0.3), (rush, 0.4)],
               "redline": [M("sax", "soprano", lambda p: d.mline(p, LINE, 0, 94), 0.85, 0.4, "f"), (redline, 0.45)],
               "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}


DNB_WALK = [(0, 8), (1, 8), (2, 8), (3, 16)]  # ~56 s at 170


# ====================================================================================== night drive (170, F minor)

def nightdrive():
    g = d.Grid(170, 32)
    A = ["Fm9", "Fm9", "Bbm9", "Bbm9", "Dbmaj9", "Dbmaj9", "Eb9sus", "Eb9sus"]
    A2 = A[:6] + ["Cm9", "C7#9"]
    B = ["Dbmaj9", "Dbmaj9", "Cm9", "Cm9", "Bbm9", "Bbm9", "Eb9sus", "Eb9sus"]
    ch = A + A2 + B + A
    kick = sy.kick(14, tune=47, length=0.4, drive=1.9)
    KP = [[(0, 100), (10, 90)], [(0, 100), (11, 72)]]
    GH = [[(7, 0.12)], [(3, 0.1), (15, 0.15)]]

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    def still(g):
        return still_dnb(g, ch, kick, pad_ref=63, pad_cut=1150, pad_lo=41, seed=7)

    def drift(g):
        bass = sy.Buf(g.n)  # smooth reese-sub: long roots that slide, a push on the "a" of 3
        for b in range(g.bars):
            r, prev = root(b, 29), root(b - 1, 29)
            bass.add(g.at(b, 0), d.sub(r, g.dur(10), drive=1.2, slide_from=prev if prev != r else None), 1.0)
            bass.add(g.at(b, 11), d.sub(r + (12 if b % 4 == 3 else 0), g.dur(5), drive=1.2), 0.8)
        rs = sy.Buf(g.n)
        for b0, n, c in segs(ch):
            rs.add(g.at(b0), d.reese(d.near(d.chord(c)[0], 41), g.dur(16 * n - 1), seed=b0 + 5, cutoff=520), 1.0)
        reese = sy.tiled(rs.x, lambda x: sy.hp(x, 80))
        return (synth_kick_layer(g, kick, KP, 0.7) + shuffle_hats(g, seed=80, bright=0.95, open_every=4)
                + bass.x * 0.9 + reese * 0.3)

    def strings(p):  # violin pads: three-note voicings held for the chord
        from mxl import BAR
        for b0, n, c in segs(ch):
            p.add(b0 * BAR, n * BAR, d.voicing(c, 72, 63)[-3:], 66)

    MEL = [
        (0, 0, 79, 6), (0, 8, 80, 2), (0, 10, 79, 2), (0, 12, 75, 4), (1, 0, 72, 12),
        (2, 4, 77, 4), (2, 8, 80, 4), (2, 12, 82, 4), (3, 0, 84, 8), (3, 10, 80, 6),
        (4, 0, 77, 6), (4, 6, 75, 2), (4, 8, 72, 8), (5, 4, 75, 4), (5, 8, 77, 8),
        (6, 0, 80, 6), (6, 6, 82, 2), (6, 8, 80, 4), (6, 12, 77, 4), (7, 0, 75, 12),
    ]
    END = [(14, 0, 79, 6), (14, 6, 77, 2), (14, 8, 75, 8), (15, 0, 76, 4), (15, 4, 79, 4), (15, 8, 82, 8)]
    BR = [
        (16, 0, 84, 8), (16, 8, 80, 8), (17, 4, 77, 4), (17, 8, 79, 8),
        (18, 0, 79, 6), (18, 6, 75, 2), (18, 8, 74, 8), (19, 8, 72, 4), (19, 12, 75, 4),
        (20, 0, 77, 6), (20, 6, 80, 2), (20, 8, 82, 8), (21, 0, 84, 4), (21, 4, 82, 4), (21, 8, 80, 8),
        (22, 0, 82, 6), (22, 6, 80, 2), (22, 8, 77, 8), (23, 4, 75, 4), (23, 8, 72, 8),
    ]
    LINE = full_form(MEL, END, BR)

    def wurly(p):  # the sparse melody, a soft fifth under the long notes
        from mxl import BAR
        for b, s, m, du in LINE:
            p.add(b * BAR + s * d.ST, du * d.ST, [m - 7, m] if du >= 8 else [m], 84 if du >= 8 else 78)

    def rush(g):
        ar = sy.Buf(g.n)  # a quiet pluck answer on the off-beats, echoed (fills the room under the violins)
        for b in range(g.bars):
            r, q = d.chord(ch[b])
            tones = [d.near(r, 68) + i for i in q[1:4]]
            for k, s in enumerate((2, 7, 10, 15)):
                if b % 2 == 0 and k == 3:
                    continue
                d.echoes(ar, g.at(b, s), sy.pluck(tones[k % 3], seed=b * 4 + k, length=0.22, bright=0.6),
                         0.5, (-0.5, 0.5)[k % 2], int(3 * g.s16), ((0.3, 1),))
        return sy.reverb(ar.x, 0.45, d.ir("hall")) * 0.5 + ride_odd(g, 9)

    def redline(g):
        return fx_dnb(g, seed=17)

    def wurly_post(x):
        return delay_loop(x, g)

    M = d.muse
    if not d.USE_MUSE:
        return g, {"still": [(still, 1.0)], "drift": [(drift, 0.75), (lambda g: synth_snare(g, GH, seed=30, tone=185), 0.5)],
                   "rush": [(rush, 0.5)], "redline": [(redline, 0.45)], "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}
    return g, {"still": [(still, 1.0)],
               "drift": [M("kit", "kit", kit_part(ch, KP, hats=lambda b, s: (64 if s % 4 else 50) if s % 2 == 0 else None), 0.6, 0.15),
                         (lambda g: synth_snare(g, GH, seed=30, tone=185), 0.5), (drift, 0.75)],
               "rush": [M("strings", "violins", strings, 0.6, 0.5, "mp"), (rush, 0.4)],
               "redline": [("muse", "wurly", "wurly", _muse_make(d, "wurly", wurly, "mf"), 0.85, 0.35, wurly_post),
                           (redline, 0.45)],
               "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}


def _muse_make(dm, kind, build, dyn):
    def make():
        p = dm.mpart(kind, dyn)
        build(p)
        return p
    return make


# ====================================================================================== soulful (174, G minor)

def soulful():
    g = d.Grid(174, 32)
    A = ["Gm9", "Gm9", "Cm9", "F13", "Bbmaj9", "Ebmaj9", "Am7b5", "D7#9"]
    A2 = A[:6] + ["Ebmaj9", "D7#9"]
    B = ["Ebmaj9", "Ebmaj9", "Dm7", "G7#9", "Cm9", "Cm9", "F13", "D7#9"]
    ch = A + A2 + B + A
    kick = sy.kick(16, tune=50, length=0.34, drive=1.8)
    KP = [[(0, 100), (7, 60), (10, 90)], [(0, 100), (10, 86), (13, 52)]]
    GH = [[(2, 0.1), (7, 0.16), (9, 0.13), (15, 0.18)], [(3, 0.12), (6, 0.1), (9, 0.15), (11, 0.12), (14, 0.16)]]
    GH_PEAK = [[(1, 0.08), (5, 0.1), (13, 0.11)], [(1, 0.09), (7, 0.08), (13, 0.12), (15, 0.1)]]  # (no shared steps)

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    def still(g):
        return still_dnb(g, ch, kick, pad_ref=64, pad_cut=1500, kick_steps=(0,), seed=13)

    def drift(g):
        sub = sy.Buf(g.n)
        for b in range(g.bars):
            r, prev = root(b, 31), root(b - 1, 31)
            sub.add(g.at(b, 0), d.sub(r, g.dur(6), slide_from=prev if prev != r else None), 1.0)
            sub.add(g.at(b, 10), d.sub(r, g.dur(4)), 0.75)
        return synth_kick_layer(g, kick, KP, 0.7) + shuffle_hats(g, seed=90, bright=1.0) + sub.x * 0.8

    def ebass(p):  # a rolling line: root, the fifth, the octave, a chromatic walk-up into the next chord
        from mxl import BAR
        for b in range(len(ch)):
            r = root(b, 40)
            nxt = root((b + 1) % len(ch), 40)
            q = d.chord(ch[b])[1]
            five = 6 if 6 in q else 7
            pat = [(0, r, 3, 100), (3, r, 1, 70), (6, r + five, 2, 88), (8, r + 12, 2, 92), (10, r + five, 2, 84),
                   (12, r, 2, 90), (14, nxt - 1 if nxt - 1 != r else r + 10, 2, 82)]
            for s, m, du, v in pat:
                p.add(b * BAR + s * d.ST, du * d.ST, m, v, "staccato" if du == 1 else None)

    def organ(p):  # Hammond: short soul stabs, a held chord on the long bars
        d.mchords(p, ch, [[(0, 2), (3, 3), (8, 2), (11, 3), (14, 2)], [(2, 2), (6, 6), (14, 2)]], 66, 57, vel=86)

    CALL = [  # tenor (concert pitch), bars 0, 2, 4, 6
        (0, 0, 62, 3), (0, 3, 65, 3), (0, 6, 67, 2), (0, 8, 70, 4), (0, 12, 67, 2), (0, 14, 65, 2),
        (2, 0, 63, 3), (2, 3, 67, 3), (2, 6, 70, 2), (2, 8, 72, 6),
        (4, 0, 65, 3), (4, 3, 69, 3), (4, 6, 72, 2), (4, 8, 74, 4), (4, 12, 72, 4),
        (6, 0, 63, 3), (6, 3, 67, 3), (6, 6, 69, 2), (6, 8, 72, 4), (6, 12, 69, 4),
    ]
    RESP = [  # trumpet answers, bars 1, 3, 5, 7
        (1, 2, 74, 2), (1, 4, 77, 2), (1, 6, 74, 4), (1, 10, 72, 2), (1, 12, 70, 4),
        (3, 2, 74, 2), (3, 4, 75, 2), (3, 6, 77, 6), (3, 12, 74, 4),
        (5, 2, 79, 2), (5, 4, 77, 2), (5, 6, 74, 6), (5, 12, 70, 4),
        (7, 2, 77, 2), (7, 4, 78, 2), (7, 6, 81, 4), (7, 10, 77, 2), (7, 12, 74, 4),
    ]
    CALL_END = [(14, 0, 63, 3), (14, 3, 67, 3), (14, 6, 70, 2), (14, 8, 74, 4), (14, 12, 70, 4)]
    CALL_B = [
        (16, 0, 67, 6), (16, 6, 70, 2), (16, 8, 74, 8), (17, 0, 72, 4), (17, 4, 70, 4), (17, 8, 67, 8),
        (18, 0, 69, 3), (18, 3, 72, 3), (18, 6, 65, 2), (18, 8, 62, 8),
        (20, 0, 63, 4), (20, 4, 67, 4), (20, 8, 70, 4), (20, 12, 74, 4), (21, 0, 75, 8), (21, 8, 72, 8),
        (23, 0, 66, 3), (23, 3, 69, 3), (23, 6, 72, 2), (23, 8, 74, 8),
    ]
    RESP_B = [(19, 2, 74, 2), (19, 4, 77, 2), (19, 6, 82, 4), (19, 10, 79, 6),
              (22, 2, 81, 2), (22, 4, 79, 2), (22, 6, 77, 4), (22, 10, 74, 6)]
    TEN = d.two_cycles(CALL, CALL_END) + CALL_B + [(b + 24, s, m, du) for b, s, m, du in CALL]
    TPT = d.two_cycles(RESP) + RESP_B + [(b + 24, s, m, du) for b, s, m, du in RESP]

    def rush(g):
        rd = sy.Buf(g.n)  # a ride bell on the backbeat's "and"s
        for b in range(g.bars):
            for s in (6, 14):
                rd.add(g.at(b, s), d.ride(s + 3), 0.4 if s == 6 else 0.3, 0.4)
        return sy.reverb(rd.x, 0.2, d.ir()) * 0.35

    def redline(g):  # the peak: more ghost notes on the same snare (never on a step it already plays)
        return synth_snare(g, GH_PEAK, seed=40, backbeat=(), wet=0.18) * 1.0 + fx_dnb(g, seed=23)

    M = d.muse
    if not d.USE_MUSE:
        return g, {"still": [(still, 1.0)], "drift": [(drift, 0.7), (lambda g: synth_snare(g, GH, seed=40), 0.55)],
                   "rush": [(rush, 0.35)], "redline": [(redline, 0.5)], "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}
    return g, {"still": [(still, 1.0)],
               "drift": [M("kit", "kit", kit_part(ch, KP), 0.7, 0.15), (lambda g: synth_snare(g, GH, seed=40), 0.55),
                         M("bass", "bass", ebass, 0.75, 0.0), (drift, 0.7)],
               "rush": [M("organ", "organ", organ, 0.75, 0.3), (rush, 0.35)],
               "redline": [M("tenor", "tenor", lambda p: d.mline(p, TEN, 0, 96), 0.8, 0.35, "f"),
                           M("tpt", "trumpet", lambda p: d.mline(p, TPT, 0, 92), 0.55, 0.35, "mf"),
                           (redline, 0.5)],
               "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}


# ====================================================================================== liquid branches, round 2
# (owner 2026-11-25: "sunny has potential and i like night drive. we should just keep branching on
# liquid" - and no voice-like timbres: see the module notes)

def punchy(line, shift=0, long_from=8):
    """Short and punchy horn phrasing: short notes staccato, longer ones accented and clipped a 16th
    early (a gap before the next), only phrase-ending holds (>= long_from 16ths) kept long."""
    out = []
    for b, s, m, du in line:
        if du <= 2:
            out.append((b, s, m + shift, du, "staccato"))
        elif du < long_from:
            out.append((b, s, m + shift, du - 1, "accent"))
        else:
            out.append((b, s, m + shift, du - 2, "tenuto"))
    return out


def mline_art(p, line, vel=96):
    from mxl import BAR
    for b, s, m, du, art in line:
        p.add(b * BAR + s * d.ST, max(1, du) * d.ST, m, vel + (8 if art == "accent" else 0), art)


def sunny2(lead="alto"):
    """Sunny v2: the D major brightness, the bouncy bass and the Suitcase stabs kept; the soprano hook
    (heard as a voice) replaced by an alto sax played short and punchy or a trumpet, an octave down,
    with the Suitcase moved under it; the stabs and the sub clipped tighter."""
    g = d.Grid(172, 32)
    A = ["Dmaj9", "Dmaj9", "F#m7", "F#m7", "Gmaj9", "Gmaj9", "A9sus", "A9"]
    A2 = A[:6] + ["Em9", "A9"]
    B = ["Gmaj9", "Gmaj9", "A9", "A9", "F#m7", "Bm9", "Em9", "A9sus"]
    ch = A + A2 + B + A
    kick = sy.kick(12, tune=52, length=0.3, drive=1.7)
    KP = [[(0, 100), (10, 90)], [(0, 100), (6, 62), (10, 86)]]
    GH = [[(7, 0.16), (9, 0.12)], [(3, 0.12), (11, 0.14), (15, 0.18)]]

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    def still(g):
        return still_dnb(g, ch, kick, pad_ref=66, pad_cut=2000, seed=3)

    def drift(g):
        sub = sy.Buf(g.n)
        for b in range(g.bars):  # tighter than v1: shorter tails under the electric bass
            r, prev = root(b, 33), root(b - 1, 33)
            sub.add(g.at(b, 0), d.sub(r, g.dur(5), slide_from=prev if prev != r else None), 1.0)
            sub.add(g.at(b, 10), d.sub(r, g.dur(3)), 0.8)
        return synth_kick_layer(g, kick, KP, 0.7) + shuffle_hats(g, seed=70) + sub.x * 0.8

    def ebass(p):  # (the v1 bass, unchanged: same notes, same cached render)
        from mxl import BAR
        for b in range(len(ch)):
            r = root(b, 40)
            q = d.chord(ch[b])[1]
            pat = [(0, 0, 3, 100), (3, 12, 1, 82), (6, 0, 2, 92), (8, 7, 2, 88), (10, 0, 2, 94),
                   (13, 12, 1, 80), (14, 10 if 10 in q else 7, 2, 84)]
            for s, iv, du, v in pat:
                p.add(b * BAR + s * d.ST, du * d.ST, r + iv, v, "staccato" if du == 1 else None)

    def keys(p):  # the bright Suitcase stabs, shorter, voiced under the lead
        d.mchords(p, ch, [[(0, 2), (3, 2), (8, 2), (10, 3)], [(2, 2), (6, 3), (12, 3)]], 62, 54, vel=86)

    HOOK = [
        (0, 0, 81, 3), (0, 3, 83, 3), (0, 6, 85, 2), (0, 8, 86, 6), (0, 14, 85, 2),
        (1, 0, 81, 8), (1, 10, 78, 2), (1, 12, 81, 4),
        (2, 0, 85, 3), (2, 3, 81, 3), (2, 6, 78, 2), (2, 8, 76, 4), (2, 12, 73, 4),
        (3, 0, 76, 10), (3, 12, 78, 4),
        (4, 0, 79, 3), (4, 3, 81, 3), (4, 6, 83, 2), (4, 8, 86, 4), (4, 12, 83, 4),
        (5, 0, 81, 6), (5, 6, 79, 2), (5, 8, 78, 8),
        (6, 0, 76, 3), (6, 3, 79, 3), (6, 6, 81, 4), (6, 10, 83, 6),
        (7, 0, 85, 10), (7, 12, 81, 4),
    ]
    END = [(14, 0, 83, 4), (14, 4, 79, 4), (14, 8, 76, 8), (15, 0, 73, 6), (15, 6, 76, 2), (15, 8, 81, 8)]
    BR = [
        (16, 0, 86, 6), (16, 6, 83, 2), (16, 8, 79, 8), (17, 0, 81, 4), (17, 4, 83, 4), (17, 8, 86, 8),
        (18, 0, 85, 6), (18, 6, 83, 2), (18, 8, 81, 8), (19, 0, 79, 4), (19, 4, 81, 4), (19, 8, 85, 4), (19, 12, 86, 4),
        (20, 0, 85, 8), (20, 8, 81, 8), (21, 0, 83, 6), (21, 6, 81, 2), (21, 8, 78, 8),
        (22, 0, 79, 4), (22, 4, 78, 4), (22, 8, 76, 8), (23, 0, 74, 4), (23, 4, 76, 4), (23, 8, 79, 4), (23, 12, 81, 4),
    ]
    LINE = full_form(HOOK, END, BR)  # (an octave down on either horn: 61-74)

    def rush(g):
        return ride_odd(g, 5)

    def redline(g):
        return fx_dnb(g, seed=11)

    M = d.muse
    if lead == "alto":
        lead_entry = ("muse", "alto2", "alto", _muse_make(d, "alto", lambda p: mline_art(p, punchy(LINE, -12), 92), "f"),
                      0.8, 0.3)
    else:
        tline = [(b, s, m - 12, du, "accent" if s % 4 == 0 and du < 8 else ("tenuto" if du >= 8 else None))
                 for b, s, m, du in LINE]
        lead_entry = ("muse", "tpt2", "trumpet", _muse_make(d, "trumpet", lambda p: mline_art(p, tline, 90), "f"), 0.75, 0.35)
    return g, {"still": [(still, 1.0)],
               "drift": [M("kit", "kit", kit_part(ch, KP), 0.7, 0.15), (lambda g: synth_snare(g, GH), 0.55),
                         M("bass", "bass", ebass, 0.75, 0.0), (drift, 0.7)],
               "rush": [M("keys2", "suitcase", keys, 0.8, 0.3), (rush, 0.4)],
               "redline": [lead_entry, (redline, 0.45)],
               "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK, "_variant": lead.upper()}


def rainy():
    """Rainy rooftops: 168 bpm, E minor (dorian on the IV): lush Suitcase chords, a deep rolling sub,
    a soft ride, a sparse Wurly melody."""
    g = d.Grid(168, 32)
    A = ["Em9", "Em9", "A13", "A13", "Cmaj9", "Cmaj9", "B9sus", "B7#9"]
    A2 = A[:6] + ["Am9", "B7#9"]
    B = ["Cmaj9", "Cmaj9", "Bm9", "Bm9", "Am9", "Am9", "B9sus", "B7#9"]
    ch = A + A2 + B + A
    kick = sy.kick(18, tune=46, length=0.42, drive=1.7)
    KP = [[(0, 100), (10, 90)], [(0, 100), (10, 80), (14, 50)]]
    GH = [[(7, 0.12), (15, 0.12)], [(3, 0.1), (9, 0.12)]]

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    def still(g):
        return still_dnb(g, ch, kick, pad_ref=62, pad_cut=1250, pad_lo=40, seed=21)

    def drift(g):
        bass = sy.Buf(g.n)  # deep rolling sub: a long root that slides in, then rolls on the off-beats
        for b in range(g.bars):
            r, prev = root(b, 31), root(b - 1, 31)
            bass.add(g.at(b, 0), d.sub(r, g.dur(6), drive=1.3, slide_from=prev if prev != r else None), 1.0)
            bass.add(g.at(b, 6), d.sub(r, g.dur(2), drive=1.3), 0.65)
            bass.add(g.at(b, 10), d.sub(r, g.dur(3), drive=1.3), 0.85)
            bass.add(g.at(b, 13), d.sub(r + (12 if b % 2 else 7), g.dur(3), drive=1.3), 0.6)
        return (synth_kick_layer(g, kick, KP, 0.7) + shuffle_hats(g, seed=100, bright=0.92, open_every=4)
                + bass.x * 0.9)

    def keys(p):  # lush: wide voicings held, a push into the second half
        d.mchords(p, ch, [[(0, 6), (6, 2), (10, 6)], [(0, 10), (12, 4)]], 64, 55, vel=74)

    MEL = [
        (0, 4, 79, 4), (0, 8, 78, 4), (0, 12, 74, 4), (1, 0, 76, 10),
        (2, 6, 78, 2), (2, 8, 81, 6), (2, 14, 79, 2), (3, 0, 76, 8), (3, 8, 73, 8),
        (4, 4, 79, 4), (4, 8, 83, 8), (5, 0, 81, 4), (5, 4, 79, 4), (5, 8, 76, 8),
        (6, 4, 78, 4), (6, 8, 76, 4), (6, 12, 73, 4), (7, 0, 75, 12),
    ]
    END = [(14, 4, 76, 4), (14, 8, 72, 4), (14, 12, 71, 4), (15, 0, 74, 6), (15, 6, 75, 10)]
    BR = [
        (16, 0, 83, 6), (16, 6, 79, 2), (16, 8, 76, 8), (17, 8, 79, 4), (17, 12, 81, 4),
        (18, 0, 78, 8), (18, 8, 74, 8), (19, 4, 73, 4), (19, 8, 74, 4), (19, 12, 78, 4),
        (20, 0, 79, 6), (20, 6, 76, 2), (20, 8, 72, 8), (21, 8, 71, 4), (21, 12, 72, 4),
        (22, 0, 76, 6), (22, 6, 73, 2), (22, 8, 71, 8), (23, 4, 75, 4), (23, 8, 78, 8),
    ]
    LINE = full_form(MEL, END, BR)

    def wurly(p):
        from mxl import BAR
        for b, s, m, du in LINE:
            p.add(b * BAR + s * d.ST, du * d.ST, m, 80 if du >= 8 else 74)

    def rush(g):
        rd = sy.Buf(g.n)  # the soft ride: quarters, the "and" of 4 a touch louder
        for b in range(g.bars):
            for s in (0, 4, 8, 12, 14):
                rd.add(g.at(b, s), d.ride(s + 21), 0.2 if s != 14 else 0.28, 0.4)
        return sy.reverb(rd.x, 0.3, d.ir()) * 0.35

    def redline(g):
        return fx_dnb(g, seed=31)

    def wurly_post(x):
        return delay_loop(x, g, steps=3, taps=((0.3, 1), (0.15, -1), (0.07, 1)))

    M = d.muse
    return g, {"still": [(still, 1.0)],
               "drift": [M("kit", "kit", kit_part(ch, KP, hats=lambda b, s: (64 if s % 4 else 50) if s % 2 == 0 else None), 0.6, 0.15),
                         (lambda g: synth_snare(g, GH, seed=50, tone=180), 0.5), (drift, 0.75)],
               "rush": [M("keys", "suitcase", keys, 0.8, 0.45, "mp"), (rush, 0.4)],
               "redline": [("muse", "wurly", "wurly", _muse_make(d, "wurly", wurly, "mf"), 0.85, 0.4, wurly_post),
                           (redline, 0.45)],
               "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}


def uplift():
    """Uplifting roller: 176 bpm, Bb major: a driving rolling break, Hammond stabs, a bright Suitcase
    lead in octaves, and a big lift at Redline (more ghost notes on the one snare, risers into every
    four bars, crashes on the sections)."""
    g = d.Grid(176, 32)
    A = ["Bbmaj9", "Bbmaj9", "Dm7", "Dm7", "Ebmaj9", "Ebmaj9", "F9sus", "F9"]
    A2 = A[:6] + ["Cm9", "F9"]
    B = ["Gm9", "Gm9", "Ebmaj9", "Ebmaj9", "Cm9", "Dm7", "Ebmaj9", "F9sus"]
    ch = A + A2 + B + A
    kick = sy.kick(20, tune=51, length=0.32, drive=1.9)
    KP = [[(0, 100), (6, 62), (10, 92)], [(0, 100), (10, 90), (11, 58), (14, 52)]]
    GH = [[(2, 0.1), (7, 0.16), (9, 0.13), (15, 0.17)], [(3, 0.12), (7, 0.12), (9, 0.15), (13, 0.1)]]
    GH_PEAK = [[(1, 0.08), (5, 0.1), (11, 0.09), (13, 0.1)], [(1, 0.09), (5, 0.08), (11, 0.1), (15, 0.1)]]  # (no shared steps)

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    def still(g):
        return still_dnb(g, ch, kick, pad_ref=65, pad_cut=1800, seed=27)

    def drift(g):
        sub = sy.Buf(g.n)  # rolling: root, octave, fifth on the 8ths around the snare
        for b in range(g.bars):
            r, prev = root(b, 34), root(b - 1, 34)
            for s, iv, du, a in ((0, 0, 3, 1.0), (3, 0, 1, 0.6), (6, 12, 2, 0.75), (8, 0, 2, 0.85), (10, 0, 3, 0.9), (14, 7, 2, 0.7)):
                sl = prev if (s == 0 and prev != r) else None
                sub.add(g.at(b, s), d.sub(r + iv, g.dur(du), slide_from=sl), a)
        return synth_kick_layer(g, kick, KP, 0.75) + shuffle_hats(g, seed=110, bright=1.08) + sub.x * 0.85

    def organ(p):  # Hammond stabs: pushed 8ths, a longer one into the next bar
        d.mchords(p, ch, [[(0, 2), (3, 2), (6, 2), (10, 2), (14, 2)], [(2, 2), (6, 3), (10, 2), (13, 3)]], 66, 57, vel=90)

    MEL = [
        (0, 0, 77, 3), (0, 3, 79, 3), (0, 6, 81, 2), (0, 8, 82, 4), (0, 12, 81, 2), (0, 14, 77, 2),
        (1, 0, 74, 6), (1, 8, 77, 4), (1, 12, 79, 4),
        (2, 0, 81, 3), (2, 3, 77, 3), (2, 6, 74, 2), (2, 8, 72, 4), (2, 12, 74, 4),
        (3, 0, 77, 12), (3, 12, 79, 2), (3, 14, 81, 2),
        (4, 0, 82, 3), (4, 3, 79, 3), (4, 6, 75, 2), (4, 8, 77, 4), (4, 12, 79, 4),
        (5, 0, 82, 6), (5, 6, 84, 2), (5, 8, 86, 8),
        (6, 0, 84, 3), (6, 3, 82, 3), (6, 6, 79, 2), (6, 8, 77, 4), (6, 12, 79, 4),
        (7, 0, 81, 12), (7, 12, 77, 4),
    ]
    END = [(14, 0, 79, 3), (14, 3, 75, 3), (14, 6, 74, 2), (14, 8, 72, 8), (15, 0, 75, 4), (15, 4, 77, 4), (15, 8, 81, 8)]
    BR = [
        (16, 0, 86, 6), (16, 6, 82, 2), (16, 8, 81, 8), (17, 0, 79, 4), (17, 4, 81, 4), (17, 8, 82, 8),
        (18, 0, 84, 6), (18, 6, 82, 2), (18, 8, 79, 8), (19, 0, 77, 4), (19, 4, 79, 4), (19, 8, 82, 8),
        (20, 0, 84, 4), (20, 4, 82, 4), (20, 8, 79, 8), (21, 0, 81, 4), (21, 4, 77, 4), (21, 8, 74, 8),
        (22, 0, 75, 4), (22, 4, 79, 4), (22, 8, 82, 8), (23, 0, 84, 8), (23, 8, 82, 4), (23, 12, 84, 4),
    ]
    LINE = full_form(MEL, END, BR)

    def lead(p):  # bright Suitcase lead in octaves
        from mxl import BAR
        for b, s, m, du in LINE:
            p.add(b * BAR + s * d.ST, du * d.ST, [m - 12, m], 96 if s % 4 == 0 else 88)

    def rush(g):
        rd = sy.Buf(g.n)  # a ride bell on the "and"s of 2 and 4
        for b in range(g.bars):
            for s in (6, 14):
                rd.add(g.at(b, s), d.ride(s + 9), 0.38, 0.4)
        return sy.reverb(rd.x, 0.2, d.ir()) * 0.35

    def redline(g):  # the lift: ghost notes on the same snare, risers into every 4 bars
        fx = sy.Buf(g.n)
        for bar in range(4, 32, 8):
            t, x = d.riser_into(g, bar, 1, seed=bar + 60)
            fx.add(t, x, 0.25)
        return (synth_snare(g, GH_PEAK, seed=60, backbeat=(), wet=0.18) + fx_dnb(g, seed=41)
                + sy.reverb(fx.x, 0.3, d.ir()) * 0.6)

    M = d.muse
    return g, {"still": [(still, 1.0)],
               "drift": [M("kit", "kit", kit_part(ch, KP), 0.72, 0.15), (lambda g: synth_snare(g, GH, seed=60, tone=200), 0.55),
                         (drift, 0.72)],
               "rush": [M("organ", "organ", organ, 0.75, 0.3), (rush, 0.35)],
               "redline": [M("lead", "suitcase", lead, 0.85, 0.35, "f"), (redline, 0.55)],
               "_peak": 0.85, "_lag": LAG, "_preview": DNB_WALK}


# ====================================================================================== synthwave shared

SYNTH_WALK = [(0, 4), (1, 8), (2, 8), (3, 8)]  # ~53 s at 128, ~55 s at 122


class Line:
    """One synth part, the same notes two ways: numpy (`voice(midis, seconds, vel)` -> audio) or a GM
    program on MS Basic (0-based); `post` (filters, pumps, sweeps, levelling) runs on either.
    notes: [(bar, step, [midis], 16ths, vel 0-127)]."""

    def __init__(self, tag, notes, voice, prog, post=None, clef="G"):
        self.tag, self.notes, self.voice, self.prog, self.post, self.clef = tag, notes, voice, prog, post, clef

    def numpy(self, g):
        buf = sy.Buf(g.n)
        cache = {}
        for b, s, ms, du, v in self.notes:
            key = (tuple(ms), du, v)
            if key not in cache:
                cache[key] = self.voice(list(ms), g.dur(du), v / 100)
            buf.add(g.at(b, s), cache[key], 1.0)
        return buf.x

    def make(self):
        from mxl import BAR, Part
        p = Part("P1", f"Synth {self.tag.title()}", "synth.tone.sawtooth", self.prog + 1, self.clef, False, dyn={0: "mf"})
        for b, s, ms, du, v in self.notes:
            p.add(b * BAR + s * d.ST, du * d.ST, list(ms), v)
        return p

    def entry(self, src, level, wet=0.0, post=None, raw=False, g=None):
        post = post or self.post
        if src == "gm" and d.USE_MUSE:
            return ("gm", self.tag, self.prog, self.make, level, wet, post, raw)

        def fn(gg):
            x = self.numpy(gg)
            if post:
                x = post(x)
            return sy.reverb(x, wet, d.ir("hall")) if wet else x
        return (fn, level, "raw") if raw else (fn, level)


def smooth_pump(pos, beat, depth, tau, ramp=0.003):
    """A sidechain duck on every beat, as a function of loop position (so it loops exactly), that
    ramps into the duck over `ramp` s (under the kick) instead of dropping in one sample: synth.pump's
    instant 40% drop clicks on a sustained bass."""
    ph = (pos % beat) / SR
    return 1 - depth * (1 - np.exp(-ph / ramp)) * np.exp(-ph / tau)


def pumped(g, depth=0.6, tau=0.12):
    def f(x):
        return x * smooth_pump(np.arange(len(x)), g.spb, depth, tau)[:, None].astype(np.float32)
    return f


def split_open(g, lo, hi, period=8, shape=None, rms=0.1):
    """For a sound that opens up through the gears: (rush half, redline half). Rush gets it swept
    `lo`->`hi` Hz each `period` bars; Redline gets exactly what the sweep took away, so the two
    together at Redline are the filter-open drop. Both levelled to the open sound (raw entries)."""
    def rush_half(x):
        x = norm(x, rms)
        return lp_sweep(x, g, lo, hi, period, shape)

    def red_half(x):
        x = norm(x, rms)
        return x - lp_sweep(x, g, lo, hi, period, shape)
    return rush_half, red_half


def stab_voice(ms, sec, v):
    return sy.stab(ms, seed=ms[0], length=sec + 0.04) * (0.6 + 0.4 * v)


def pad_voice(ms, sec, v):
    return sy.pad_note(ms, sec + 0.3, seed=ms[0], cutoff=1800, attack=0.12) * 0.9


def talky_voice(vowels):
    def f(ms, sec, v):
        m = ms[0]
        v0, v1 = vowels[m % len(vowels)]
        return d.vox(m, sec, v0, v1, seed=m, vib=18)
    return f


def formant_post(g, vowel_cycle=("o", "a", "e", "a"), beats=2):
    """MS Basic's saw lead made talky the same way the numpy lead is: through vowel formants that
    morph every `beats` beats (as a function of loop position, so it loops)."""
    def f(x):
        forms = [d._formant(x, v) for v in vowel_cycle]
        pos = np.arange(len(x))
        per = g.spb * beats
        u = (pos % (per * len(vowel_cycle))) / per
        out = np.zeros_like(x)
        for i, fx in enumerate(forms):
            w = np.clip(1 - np.abs(((u - i + len(forms) / 2) % len(forms)) - len(forms) / 2), 0, 1)
            out += fx * w[:, None]
        return np.tanh(2.0 * out / max(1e-6, np.abs(out).max())).astype(np.float32) + 0.25 * x
    return f


def synth_drums(g, kick, clap_steps=(4, 12), clap_gain=0.85, extra=None, seed=0):
    """Crunchy four-on-the-floor: the synth kick and ONE clap layer, through the crunch bus."""
    buf = sy.Buf(g.n)
    cl = [sy.clap(seed + i) for i in range(2)]
    for b in range(g.bars):
        for s in (0, 4, 8, 12):
            buf.add(g.at(b, s), kick, 1.0)
        if extra:
            extra(buf, b)
    clap = sy.Buf(g.n)
    for b in range(g.bars):
        for k, s in enumerate(clap_steps):
            clap.add(g.at(b, s), cl[k % 2], clap_gain, 0.05)
    return crunch(buf.x), crunch(sy.reverb(clap.x, 0.3, d.ir()), 1.6)


# ====================================================================================== synthdrive (128, C# minor)

# The -c branch: per part, the source picked after comparing A and B (tools/music/compare_ab.py,
# 2026-11-25). MS Basic was fuller (1-6 more third-octave bands within 24 dB of the top one) and
# brighter (centroid +25-60%, the numpy voices have ~nothing above 6 kHz), and the filter sweeps
# travel further on it; but its saw lead is 4-7% inharmonic above 1.5 kHz (sample noise/aliasing)
# and Synth Bass 1 27%, where the numpy voices are band-limited and ~0%. So: MS Basic for the beds,
# stabs, chops and the drive's bass; numpy for the talky/soaring leads and the bounce's bass.
HYBRID = {
    # (the drive's MS Basic bass made the low-mids 31% of Still and 42% of Redline, against liquid's
    # 15% / 31%: muddy, so its pumping bass stays numpy; the gated bass above it takes MS Basic)
    "synthdrive": {"bass": "np", "gate": "gm", "stabs": "gm", "lead": "np", "arp": "gm", "pad": "gm"},
    "synthbounce": {"bass": "np", "chops": "gm", "lead": "np", "lead8": "np", "pad": "gm"},
}


def synthdrive(variant="a"):
    g = d.Grid(128, 32)
    A = ["C#m9", "C#m9", "Amaj9", "Amaj9", "Eadd9", "Eadd9", "B", "B"]
    A2 = A[:6] + ["G#7#9", "G#7#9"]
    B = ["F#m9", "F#m9", "Amaj9", "Amaj9", "B9sus", "B9sus", "G#7#9", "G#7#9"]
    ch = A + A2 + B + A
    kick = sy.kick(30, tune=48, length=0.36, drive=2.8)
    src = (lambda part: "np") if variant == "a" else (lambda part: "gm") if variant == "b" else \
        (lambda part: HYBRID["synthdrive"][part])

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    # --- the synth parts (one note list, two sources)
    bass_n = []  # pumping 8ths, the octave on the "and" of 2 and of 4
    for b in range(32):
        r = root(b, 37)
        for s in range(0, 16, 2):
            bass_n.append((b, s, [r + (12 if s in (6, 14) else 0)], 2, 100 if s % 4 == 0 else 84))
    gate_n = []  # Drift's gated 16ths an octave up (root, fifth, octave), gaps that make the groove
    GATE = [1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0, 1]
    for b in range(32):
        r = root(b, 49)
        q = d.chord(ch[b])[1]
        for s in range(16):
            if GATE[s]:
                iv = (0, 7, 12, 7)[s % 4] if 7 in q else (0, 5, 12, 5)[s % 4]
                gate_n.append((b, s, [r + iv], 1, 96 if s % 4 == 0 else 78))
    stab_n = []
    HITS = [[(0, 2), (3, 2), (6, 2), (10, 3), (14, 2)], [(0, 2), (3, 3), (8, 2), (11, 2), (14, 2)]]
    for b in range(32):
        v = d.voicing(ch[b], 66, 58)
        for s, du in HITS[b % 2]:
            stab_n.append((b, s, v, du, 92))
    LEAD = [
        (0, 0, 68, 3), (0, 3, 71, 3), (0, 6, 73, 2), (0, 8, 71, 2), (0, 10, 68, 2), (0, 12, 66, 4),
        (1, 0, 64, 6), (1, 8, 66, 2), (1, 10, 68, 6),
        (2, 0, 69, 3), (2, 3, 71, 3), (2, 6, 73, 2), (2, 8, 76, 4), (2, 12, 73, 4),
        (3, 0, 71, 8), (3, 10, 69, 2), (3, 12, 68, 4),
        (4, 0, 71, 3), (4, 3, 68, 3), (4, 6, 64, 2), (4, 8, 66, 4), (4, 12, 68, 4),
        (5, 0, 71, 6), (5, 8, 73, 8),
        (6, 0, 75, 3), (6, 3, 73, 3), (6, 6, 71, 2), (6, 8, 71, 4), (6, 12, 66, 4),
        (7, 0, 68, 12),
    ]
    LEND = [(14, 0, 72, 4), (14, 4, 75, 4), (14, 8, 78, 8), (15, 0, 80, 8), (15, 8, 75, 8)]
    LB = [
        (16, 0, 73, 6), (16, 6, 69, 2), (16, 8, 68, 8), (17, 0, 66, 4), (17, 4, 68, 4), (17, 8, 69, 4), (17, 12, 73, 4),
        (18, 0, 76, 6), (18, 6, 73, 2), (18, 8, 71, 8), (19, 0, 69, 4), (19, 4, 71, 4), (19, 8, 73, 8),
        (20, 0, 71, 3), (20, 3, 73, 3), (20, 6, 76, 2), (20, 8, 78, 8), (21, 0, 76, 4), (21, 4, 73, 4), (21, 8, 71, 8),
        (22, 0, 72, 4), (22, 4, 75, 4), (22, 8, 80, 8), (23, 0, 78, 8), (23, 8, 75, 8),
    ]
    lead_n = [(b, s, [m], du, 96) for b, s, m, du in full_form(LEAD, LEND, LB)]
    arp_n = []  # Redline: a high 16th arp, the chord tones up and back, every other 16th accented
    ORD = [0, 1, 2, 3, 2, 1, 0, 2, 1, 3, 2, 4, 3, 2, 1, 2]
    for b in range(32):
        r, q = d.chord(ch[b])
        tones = [d.near(r, 73) + i for i in q[:4]] + [d.near(r, 73) + 12]
        for s in range(16):
            arp_n.append((b, s, [tones[ORD[s] % len(tones)]], 1, 90 if s % 2 == 0 else 70))
    pad_n = [(b0, 0, [d.near(d.chord(c)[0], 48)] + d.voicing(c, 64), 16 * n, 70) for b0, n, c in segs(ch)]

    def pluck_voice(ms, sec, v):
        return sy.pluck(ms[0], seed=ms[0], length=max(sec, 0.12) + 0.05, bright=0.9) * (0.5 + 0.5 * v)

    def bass_voice(ms, sec, v):
        return d.bass_pluck(ms[0], sec * 0.92, bright=0.45, seed=ms[0]) * v

    def gate_voice(ms, sec, v):
        return d.bass_pluck(ms[0], sec * 0.8, bright=0.8, seed=ms[0] + 3) * v

    LV = {"o": ("o", "a"), "a": ("a", "e"), "e": ("e", "a"), "u": ("u", "a")}
    lead = Line("lead", lead_n, talky_voice([LV["o"], LV["a"], LV["e"], LV["u"]]), 81)  # GM 81: Lead 2 (sawtooth)
    bass = Line("bass", bass_n, bass_voice, 39, clef="F")  # GM 39: Synth Bass 2
    gate = Line("gate", gate_n, gate_voice, 38, clef="F")  # GM 38: Synth Bass 1
    stabs = Line("stabs", stab_n, stab_voice, 62)  # GM 62: Synth Brass 1
    arp = Line("arp", arp_n, pluck_voice, 80)  # GM 80: Lead 1 (square)
    pad = Line("pad", pad_n, pad_voice, 89)  # GM 89: Pad 2 (warm)

    pump = pumped(g, 0.65, 0.13)
    stab_r, stab_x = split_open(g, 350, 6000, 8, lambda u: u ** 1.5)
    lead_r, lead_x = split_open(g, 900, 7000, 16)

    def bass_post(x):
        return pump(sy.tiled(x, lambda y: sy.lp(y, 650)))

    def gate_post(x):
        return pump(sy.tiled(x, lambda y: sy.hp(sy.lp(y, 3500), 140)))

    def lead_gm_talk(half):
        talk = formant_post(g)

        def f(x):
            return half(talk(x))
        return f

    def drums_still(g):
        k, _ = synth_drums(g, kick)
        hb = sy.Buf(g.n)  # hats on the "and"s, a 16th pickup into beat 1 every other bar: not a wash
        for b in range(g.bars):
            for s in (2, 6, 10, 14):
                hb.add(g.at(b, s), sy.hat(False, s + b % 2, 1.15), 0.42, -0.25)
            if b % 2:
                hb.add(g.at(b, 15), sy.hat(False, 40, 1.2), 0.22, 0.25)
        return k + sy.reverb(hb.x, 0.12, d.ir())

    def drums_drift(g):
        _, c = synth_drums(g, kick, seed=31)
        sh = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (3, 7, 11, 13):
                sh.add(g.at(b, s), d.shaker(s, 0.03), 0.3, 0.35)
        return c + sy.reverb(sh.x, 0.15, d.ir())

    def drums_rush(g):
        hb = sy.Buf(g.n)
        for b in range(g.bars):
            for s in (2, 10):
                hb.add(g.at(b, s), sy.hat(True, s + 7, 1.0), 0.38, 0.3)
        return sy.reverb(hb.x, 0.2, d.ir())

    def fx_red(g):
        fx = sy.Buf(g.n)
        for bar in (0, 8, 16, 24):
            fx.add(g.at(bar), d.crash(bar + 30), 0.6, 0.2)
            t, x = d.riser_into(g, bar, 2, seed=bar + 30)
            fx.add(t, x, 0.4)
        return sy.reverb(fx.x, 0.3, d.ir()) * 0.6

    def wurly(p):  # Wurly accents: a chord on the "a" of beat 2 every other bar
        from mxl import BAR
        for b in range(1, 32, 2):
            p.add(b * BAR + 6 * d.ST, 2 * d.ST, d.voicing(ch[b], 70, 62)[-3:], 80)

    KP = [[(0, 100), (4, 96), (8, 100), (12, 96)]]
    mk = kit_part(ch, KP, hats=lambda b, s: 64 if s in (2, 6, 10, 14) else None)

    spec = {"still": [(drums_still, 0.75), bass.entry(src("bass"), 0.56, post=bass_post),
                      pad.entry(src("pad"), 0.17, wet=0.3)],
            "drift": [gate.entry(src("gate"), 0.6, post=gate_post), (drums_drift, 0.6)],
            "rush": [stabs.entry(src("stabs"), 0.7, wet=0.25, post=lambda x: pump(stab_r(x)), raw=True),
                     lead.entry(src("lead"), 0.75, wet=0.3, post=lead_gm_talk(lead_r) if src("lead") == "gm" else lead_r, raw=True),
                     (drums_rush, 0.35)],
            "redline": [stabs.entry(src("stabs"), 0.7, wet=0.25, post=lambda x: pump(stab_x(x)), raw=True),
                        lead.entry(src("lead"), 0.75, wet=0.3, post=lead_gm_talk(lead_x) if src("lead") == "gm" else lead_x, raw=True),
                        arp.entry(src("arp"), 0.3, wet=0.3, post=lambda x: sy.tiled(x, lambda y: sy.hp(y, 900))),
                        (fx_red, 0.4)],
            "_peak": 0.85, "_lag": LAG, "_preview": SYNTH_WALK, "_variant": variant.upper()}
    if d.USE_MUSE:
        spec["still"].insert(0, d.muse("kit", "kit", mk, 0.34, 0.1))
        spec["rush"].append(d.muse("wurly", "wurly", wurly, 0.3, 0.3))

    def menu(g, stems):
        pd = norm(pad.numpy(g) if src("pad") == "np" or not d.USE_MUSE else
                  d.render_gm_entry(_WORK[0], "synthdrive", g, pad.entry("gm", 1.0)))
        st = norm(sy.tiled(stabs.numpy(g) if src("stabs") == "np" or not d.USE_MUSE else
                           d.render_gm_entry(_WORK[0], "synthdrive", g, stabs.entry("gm", 1.0)), lambda y: sy.lp(y, 900)))
        return sy.reverb(pd * 0.8 + pump(st) * 0.45, 0.4, d.ir("hall"))
    spec["_menu"] = menu
    spec["_lines"] = {"bass": bass, "gate": gate, "stabs": stabs, "lead": lead, "arp": arp, "pad": pad}
    spec["_sweeps"] = {"stabs": stab_r, "lead": lead_r}  # (for tools/music/compare_ab.py)
    return g, spec


_WORK = [""]  # (the drafts' _work folder, for menus that reuse a cached render)


# ====================================================================================== synthbounce (122, G mixolydian)

def synthbounce(variant="a"):
    g = d.Grid(122, 32)
    A = ["G9", "G9", "Fadd9", "Fadd9", "Cadd9", "Cadd9", "D9sus", "D9"]
    A2 = A
    B = ["Em9", "Em9", "Cmaj9", "Cmaj9", "Am9", "Am9", "D9sus", "D9sus"]
    ch = A + A2 + B + A
    kick = sy.kick(32, tune=50, length=0.34, drive=2.4)
    src = (lambda part: "np") if variant == "a" else (lambda part: "gm") if variant == "b" else \
        (lambda part: HYBRID["synthbounce"][part])

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    bass_n = []  # disco octaves: low/high 8ths, a 16th pickup (the b7 or the fifth) into each bar
    for b in range(32):
        r = root(b, 43)
        q = d.chord(ch[b])[1]
        for s in range(0, 16, 2):
            bass_n.append((b, s, [r + (12 if s % 4 == 2 else 0)], 1 if s % 4 == 2 else 2, 100 if s % 4 == 0 else 88))
        bass_n.append((b, 15, [r + (10 if 10 in q else 7)], 1, 80))
    chop_n = []
    CH = [[(0, 2), (3, 1), (6, 2), (10, 1), (11, 2), (14, 2)], [(2, 2), (6, 1), (8, 3), (12, 2)]]
    for b in range(32):
        v = d.voicing(ch[b], 67, 59)
        for s, du in CH[b % 2]:
            chop_n.append((b, s, v, du, 94))
    MEL = [
        (0, 0, 74, 4), (0, 4, 79, 4), (0, 8, 81, 6), (0, 14, 79, 2), (1, 0, 83, 8), (1, 8, 81, 4), (1, 12, 79, 4),
        (2, 0, 77, 4), (2, 4, 81, 4), (2, 8, 84, 6), (2, 14, 81, 2), (3, 0, 79, 12), (3, 12, 77, 4),
        (4, 0, 76, 4), (4, 4, 79, 4), (4, 8, 84, 4), (4, 12, 83, 4), (5, 0, 81, 8), (5, 8, 79, 8),
        (6, 0, 81, 4), (6, 4, 79, 4), (6, 8, 76, 4), (6, 12, 74, 4), (7, 0, 78, 8), (7, 8, 81, 8),
    ]
    MEND = [(14, 0, 81, 4), (14, 4, 84, 4), (14, 8, 86, 8), (15, 0, 83, 8), (15, 8, 78, 8)]
    MB = [
        (16, 0, 83, 6), (16, 6, 79, 2), (16, 8, 78, 8), (17, 0, 76, 4), (17, 4, 78, 4), (17, 8, 79, 4), (17, 12, 83, 4),
        (18, 0, 84, 6), (18, 6, 83, 2), (18, 8, 79, 8), (19, 0, 76, 8), (19, 8, 79, 8),
        (20, 0, 81, 4), (20, 4, 84, 4), (20, 8, 88, 8), (21, 0, 86, 4), (21, 4, 84, 4), (21, 8, 81, 8),
        (22, 0, 79, 6), (22, 6, 81, 2), (22, 8, 83, 8), (23, 0, 86, 12), (23, 12, 83, 4),
    ]
    LINE = full_form(MEL, MEND, MB)
    lead_n = [(b, s, [m - 12], du, 92) for b, s, m, du in LINE]  # Rush: the lead an octave down, warm
    lead8_n = [(b, s, [m], du, 100) for b, s, m, du in LINE]  # Redline: up the octave, soaring
    pad_n = [(b0, 0, d.voicing(c, 64), 16 * n, 64) for b0, n, c in segs(ch)]

    def bass_voice(ms, sec, v):
        return d.bass_pluck(ms[0], sec * 0.9, bright=0.6, seed=ms[0]) * v

    def lead_voice(ms, sec, v):
        return d.lead(ms[0], sec, seed=ms[0], vib=20, bright=0.75) * v

    def soar_voice(ms, sec, v):
        return d.lead(ms[0], sec, seed=ms[0] + 1, vib=26, bright=1.0, octave=False) * v

    bass = Line("bass", bass_n, bass_voice, 38, clef="F")  # GM 38: Synth Bass 1
    chops = Line("chops", chop_n, stab_voice, 90)  # GM 90: Pad 3 (polysynth)
    lead = Line("lead", lead_n, lead_voice, 81)  # GM 81: Lead 2 (sawtooth)
    lead8 = Line("lead8", lead8_n, soar_voice, 81)
    pad = Line("pad", pad_n, pad_voice, 89)  # GM 89: Pad 2 (warm)

    pump = pumped(g, 0.55, 0.11)
    chop_r, chop_x = split_open(g, 700, 7000, 8, lambda u: np.sin(np.pi * u) ** 2)

    def drums_still(g):
        k, _ = synth_drums(g, kick)
        hb = sy.Buf(g.n)  # the disco off-beat open hat, a light 16th shaker accent before it
        for b in range(g.bars):
            for s in (2, 6, 10, 14):
                hb.add(g.at(b, s), sy.hat(True, s, 1.05), 0.36, -0.2)
                hb.add(g.at(b, s - 1), d.shaker(s, 0.02), 0.14, 0.3)
        return k + sy.reverb(hb.x, 0.15, d.ir())

    def drums_drift(g):
        _, c = synth_drums(g, kick, seed=33, clap_gain=0.9)
        return c

    def fx_red(g):
        fx = sy.Buf(g.n)
        for bar in (0, 8, 16, 24):
            fx.add(g.at(bar), d.crash(bar + 40), 0.55, 0.2)
            t, x = d.riser_into(g, bar, 2, seed=bar + 40)
            fx.add(t, x, 0.35)
        for b in range(g.bars):  # tambourine on the "and"s
            for s in (2, 6, 10, 14):
                fx.add(g.at(b, s), d.shaker(s + 40, 0.045), 0.28, 0.45)
        return sy.reverb(fx.x, 0.3, d.ir()) * 0.6

    def ebass(p):  # Muse electric bass doubling the synth bass an octave up
        from mxl import BAR
        for b, s, ms, du, v in bass_n:
            p.add(b * BAR + s * d.ST, du * d.ST, ms[0] + 12, int(v * 0.9), "staccato" if du == 1 else None)

    def keys(p):  # Suitcase accents: the "and" of 2 and of 4
        d.mchords(p, ch, [[(6, 2), (14, 2)], [(6, 2), (11, 3)]], 66, 57, vel=78)

    tpt = [(b, s, m - 12, du) for b, s, m, du in LINE]  # (trumpet doubles the hook an octave below the soar)

    KP = [[(0, 100), (4, 96), (8, 100), (12, 96)]]
    mk = kit_part(ch, KP, hats=lambda b, s: -58 if s in (2, 6, 10, 14) else None)

    spec = {"still": [(drums_still, 0.85), pad.entry(src("pad"), 0.21, wet=0.3)],
            "drift": [bass.entry(src("bass"), 0.75, post=pumped(g, 0.35, 0.1)), (drums_drift, 0.55)],
            "rush": [chops.entry(src("chops"), 0.7, wet=0.25, post=lambda x: pump(chop_r(x)), raw=True),
                     lead.entry(src("lead"), 0.55, wet=0.35, post=lambda x: sy.tiled(x, lambda y: sy.lp(y, 3500)))],
            "redline": [chops.entry(src("chops"), 0.7, wet=0.25, post=lambda x: pump(chop_x(x)), raw=True),
                        lead8.entry(src("lead8"), 0.7, wet=0.4),
                        (fx_red, 0.4)],
            "_peak": 0.85, "_lag": LAG, "_preview": SYNTH_WALK, "_variant": variant.upper()}
    if d.USE_MUSE:
        spec["still"].insert(0, d.muse("kit", "kit", mk, 0.38, 0.1))
        spec["drift"].append(d.muse("bass", "bass", ebass, 0.4, 0.0))
        spec["rush"].append(d.muse("keys", "suitcase", keys, 0.35, 0.3))
        spec["redline"].append(d.muse("tpt", "trumpet", lambda p: d.mline(p, tpt, 0, 90), 0.4, 0.35, "mf"))

    def menu(g, stems):
        pd = norm(pad.numpy(g) if src("pad") == "np" or not d.USE_MUSE else
                  d.render_gm_entry(_WORK[0], "synthbounce", g, pad.entry("gm", 1.0)))
        ck = norm(sy.tiled(chops.numpy(g) if src("chops") == "np" or not d.USE_MUSE else
                           d.render_gm_entry(_WORK[0], "synthbounce", g, chops.entry("gm", 1.0)), lambda y: sy.lp(y, 1100)))
        bs = norm(sy.tiled(bass.numpy(g), lambda y: sy.lp(y, 300)))
        return sy.reverb(pd * 0.8 + pump(ck) * 0.4 + pump(bs) * 0.35, 0.35, d.ir("hall"))
    spec["_menu"] = menu
    spec["_lines"] = {"bass": bass, "chops": chops, "lead": lead, "lead8": lead8, "pad": pad}
    spec["_sweeps"] = {"chops": chop_r}
    return g, spec


# ====================================================================================== register

def drafts(module) -> dict:
    import os
    global d, sy
    d, sy = module, module.sy
    _WORK[0] = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "qa", "out", "music_drafts", "_work")
    return {"sunny": sunny, "nightdrive": nightdrive, "soulful": soulful,
            "sunny-alto": lambda: sunny2("alto"), "sunny-tpt": lambda: sunny2("tpt"), "rainy": rainy, "uplift": uplift,
            "synthdrive-a": lambda: synthdrive("a"), "synthdrive-b": lambda: synthdrive("b"),
            "synthdrive-c": lambda: synthdrive("c"),
            "synthbounce-a": lambda: synthbounce("a"), "synthbounce-b": lambda: synthbounce("b"),
            "synthbounce-c": lambda: synthbounce("c")}
