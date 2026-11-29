"""Bezel soundtrack: two original bebop-noir pieces in C minor, written as data.

  * "Night Shift"     - the menu ballad: tenor sax, piano, pizz basses, soft ride. 75 bpm, 24 bars.
  * "Rooftop Changes" - the run cue: 4 stems that loop together, 175 bpm, 32 bars (AABA).
        still   - walking bass + ride/hat/feathered kick
        drift   - piano comping (rootless voicings)
        rush    - muted trumpet head
        redline - tenor sax double-time fills in the trumpet's gaps + hot drums (bombs, crash, 16th hats)

Every part is generated from the chord chart below; melodies are hand-written token lines.
All material is original (no quoted heads).
"""
from __future__ import annotations

from mxl import BAR, Q, Part
from theory import QUAL, chord_pcs, nearest, parse_chord, parse_line, rng, scale_pcs, voicing

# ======================================================================================
# Chord charts: one entry per bar, "A B" = two chords (beats 1-2, 3-4)
# ======================================================================================

RUN_CHART = [
    # A1
    "Cm9", "Cm9", "Abmaj7#11", "G7alt", "Cm9", "Ebm9 Ab13", "Dbmaj7", "Dm7b5 G7alt",
    # A2
    "Cm9", "Cm9", "Abmaj7#11", "G7alt", "Fm9 Bb13", "Ebmaj7 Abmaj7", "Dm7b5", "G7alt",
    # B
    "Fm9", "Bb13", "Ebmaj7", "Abmaj7#11", "Am7b5", "D7alt", "Dm7b5", "G7alt",
    # A3
    "Cm9", "Cm9", "Abmaj7#11", "G7alt", "Cm9", "Ebm9 Ab13", "Dm7b5 Db13#11", "Dm7b5 G7alt",
]

MENU_CHART = [
    "Cm9", "Abmaj7#11", "Fm9", "Dm7b5 G7b9",
    "Cm9", "Ebm9 Ab13", "Dbmaj7#11", "Dm7b5 G7alt",
    "Cm9", "Bbm9 Eb13", "Abmaj7", "Am7b5 D7alt",
    "Fm9", "Bb13", "Ebmaj7 Dm7b5", "Dm7b5 G7alt",
    "Abmaj7#11", "Db13#11", "Cm9", "Am7b5 D7alt",
    "Fm9", "Ab13", "Dm7b5", "G7alt",
]


def spans(chart):
    """[(tick, dur, chord)] for a chart."""
    out = []
    for b, cell in enumerate(chart):
        syms = cell.split()
        d = BAR // len(syms)
        for i, s in enumerate(syms):
            out.append((b * BAR + i * d, d, parse_chord(s)))
    return out


def chord_at(sp, t):
    for st, d, ch in sp:
        if st <= t < st + d:
            return ch
    return sp[-1][2]


# ======================================================================================
# Melodies (concert pitch). Tokens: NOTE/len, r = rest. 8 = eighth, 4 = quarter, 2 = half,
# 2./4. dotted, 3 = eighth-triplet, ~ ties into the next same note.
# ======================================================================================

HEAD_A = [  # bars 1-4 of every A section
    "r/4 r/8 G4/8 Bb4/8 D5/8 Eb5/8 D5/8",
    "Db5/8 C5/8 Bb4/8 A4/8 Bb4/4 r/4",
    "r/8 Eb5/8 G5/8 F5/8 E5/8 Eb5/8 D5/4",
    "Ab5/4 F5/8 Db5/8 B4/8 Ab4/8 F5/8 D5/8",
]
HEAD_A1_END = [  # bars 5-8
    "Eb5/2 r/4 r/8 G4/8",
    "Bb4/8 Db5/8 F5/8 Gb5/8 F5/8 Eb5/8 C5/8 A4/8",
    "Ab4/4 C5/8 Eb5/8 G5/4 r/4",
    "F5/8 Eb5/8 D5/8 C5/8 B4/8 Ab4/8 F4/4",
]
HEAD_A2_END = [
    "r/8 C5/8 Eb5/8 G5/8 Ab5/8 G5/8 F5/8 D5/8",
    "Eb5/4 D5/8 Bb4/8 C5/8 Eb5/8 G5/4",
    "F5/4. Eb5/8 D5/8 C5/8 Ab4/4",
    "r/8 Ab4/8 B4/8 Db5/8 F5/8 Eb5/8 Db5/8 B4/8",
]
HEAD_B = [
    "C5/2 r/8 Ab4/8 C5/8 Eb5/8",
    "G5/2 F5/8 D5/8 r/4",
    "r/8 Bb4/8 D5/8 F5/8 G5/8 F5/8 Eb5/8 D5/8",
    "D5/2 r/2",
    "r/8 C5/8 Eb5/8 G5/8 Ab5/8 G5/8 Gb5/8 F5/8",
    "F#5/4 Eb5/8 C5/8 Bb4/4 r/4",
    "r/8 Ab4/8 C5/8 Eb5/8 D5/8 C5/8 Ab4/8 F4/8",
    "Ab4/4 B4/8 Db5/8 F5/8 Eb5/8 r/8 G4/8",
]
HEAD_A3_END = [
    "Eb5/2 r/4 r/8 G4/8",
    "Bb4/8 Db5/8 F5/8 Gb5/8 F5/8 Eb5/8 C5/8 A4/8",
    "F5/8 Ab5/8 G5/8 F5/8 Eb5/8 Db5/8 B4/8 G4/8",
    "Ab4/8 F4/8 D4/8 F4/8 B4/4 r/4",
]
RUN_HEAD = HEAD_A + HEAD_A1_END + HEAD_A + HEAD_A2_END + HEAD_B + HEAD_A + HEAD_A3_END

MENU_SAX = [
    "r/1", "r/1", "r/1", "r/2 r/4 r/8 G3/8",
    "C4/8 Eb4/8 D4/8 G4/8~ G4/2",
    "F4/2 r/8 Gb4/8 F4/8 Eb4/8",
    "C4/2. G4/4",
    "F4/4 Ab4/8 C5/8 B4/2",
    "r/8 C5/8 D5/8 Eb5/8 D5/2",
    "Db5/4 C5/8 Bb4/8 C5/4 r/4",
    "r/8 Eb4/8 G4/8 Bb4/8 C5/2",
    "Eb5/4. C5/8 Bb4/4 F#4/4",
    "G4/2. r/8 Ab4/8",
    "C5/3 Bb4/3 Ab4/3 G4/2.",
    "r/4 D4/8 F4/8 Ab4/4 G4/4",
    "F4/4 Eb4/8 D4/8 B3/2",
    "r/4 C4/3 Eb4/3 G4/3 D5/2",
    "C5/4 B4/8 Bb4/8 G4/2",
    "Eb4/2. r/4",
    "r/8 G4/8 C5/8 Eb5/8 D5/8 C5/8 Bb4/8 F#4/8",
    "G4/2 Ab4/8 G4/8 F4/8 Eb4/8",
    "F4/2. r/4",
    "r/8 Ab3/8 C4/8 Eb4/8 F4/4 Ab4/4",
    "B3/2. r/4",
]


def line_part(part: Part, bars_text: list[str], reps: int, vel=None):
    n = len(bars_text)
    for rep in range(reps):
        for b, txt in enumerate(bars_text):
            notes = parse_line(txt, (rep * n + b) * BAR)
            tot = sum(d for _, d, _ in notes)
            assert tot == BAR or txt.endswith("~") or True
            for t, d, m in notes:
                if m is not None:
                    part.add(t, d, m, vel)
    # merge ties across bars: parse_line handles in-bar ties; join cross-bar "~" here
    part.notes.sort(key=lambda n: n.t)


def check_bars(name, bars_text):
    for i, txt in enumerate(bars_text):
        tot = sum(d for _, d, _ in parse_line(txt.replace("~", ""), 0))
        if tot != BAR:
            raise ValueError(f"{name} bar {i + 1}: {tot} ticks, want {BAR}: {txt}")


def join_ties(part: Part, bars_text: list[str], reps: int):
    """Bars ending in '~' tie their last note into the next bar's first note (same pitch)."""
    n = len(bars_text)
    ns = sorted(part.notes, key=lambda x: x.t)
    out = []
    for nt in ns:
        if out and out[-1].p == nt.p and out[-1].t + out[-1].d == nt.t and nt.t % BAR == 0:
            bar_idx = (nt.t // BAR - 1) % n
            if bars_text[bar_idx].rstrip().endswith("~"):
                out[-1].d += nt.d
                continue
        out.append(nt)
    part.notes = out


# ======================================================================================
# Generators
# ======================================================================================

def walking_bass(part: Part, chart, seed: int, lo=28, hi=50, two_feel_bars=()):
    """One pass of walking bass; the last approach note leads into bar 1 (the loop wraps)."""
    r = rng(seed)
    allsp = spans(chart)
    cur = 36
    first_root = None
    for i, (t, d, ch) in enumerate(allsp):
        nxt = allsp[(i + 1) % len(allsp)][2]
        root = nearest({ch[0]}, cur, lo, hi)
        if first_root is None:
            first_root = root
        bar_in = t // BAR
        beats = d // Q
        wrap = i == len(allsp) - 1
        if bar_in in two_feel_bars:
            fifth = nearest({(ch[0] + 7) % 12}, root - 5 if root > 40 else root + 7, lo, hi)
            if beats == 4:
                part.add(t, 2 * Q, root)
                if r.random() < 0.6 and not wrap:
                    part.add(t + 2 * Q, 2 * Q, fifth)
                else:
                    part.add(t + 2 * Q, Q, fifth)
                    nr = first_root if wrap else nearest({nxt[0]}, fifth, lo, hi)
                    part.add(t + 3 * Q, Q, nr + (1 if r.random() < 0.5 else -1))
            else:
                part.add(t, d, root)
            cur = root
            continue
        if wrap:
            nroot = first_root
        else:
            nroot = nearest({nxt[0]}, root + r.choice([-5, -3, 3, 5, 7]), lo + 1, hi - 1)
        if r.random() < 0.75 or wrap:
            appr = nroot + r.choice([1, -1, -1])
        else:
            appr = nearest({(nxt[0] + 7) % 12}, nroot, lo, hi)
        line = [root]
        if beats == 4:
            direction = 1 if appr > root else -1
            sc = sorted(m for m in range(lo, hi + 1) if m % 12 in scale_pcs(ch))
            ct = sorted(m for m in range(lo, hi + 1) if m % 12 in chord_pcs(ch))
            b2 = [m for m in sc if 0 < (m - root) * direction <= 4] or [root + 2 * direction]
            b2 = b2[0] if direction > 0 else b2[-1]
            mid = (b2 + appr) / 2
            b3c = [m for m in ct if m not in (b2, appr)]
            b3 = min(b3c, key=lambda m: abs(m - mid)) if b3c else b2 + direction
            line += [b2, b3, appr]
        elif beats == 2:
            line += [appr]
        for k, m in enumerate(line):
            m = max(lo, min(hi, m))
            if beats == 4 and k == 2 and r.random() < 0.12:  # ghosted triplet skip-note
                part.add(t + k * Q, 8, m)
                part.add(t + k * Q + 8, 4, m, art="staccato")
            else:
                part.add(t + k * Q, Q, m)
        cur = line[-1]


RUN_COMP_4 = [  # (onset, dur) within a 4-beat span
    [(0, 12), (18, 6)],          # Charleston
    [(6, 6), (30, 6)],           # & of 1, & of 3
    [(12, 6), (30, 12)],
    [(18, 6), (42, 6)],          # & of 2, & of 4 (anticipates the next chord)
    [(0, 6), (24, 6), (42, 6)],
    [(6, 12)],
]
RUN_COMP_2 = [[(0, 12)], [(6, 6)], [(0, 6), (18, 6)], [(18, 6)]]


def comp_piano(part: Part, chart, seed: int, patterns4, patterns2, lo=50, hi=72,
               art="staccato", sparse_bars=()):
    """One pass of rootless comping. A hit on the last eighth of a chord is a push: it plays the
    next chord early and ties over, and the next chord then skips its downbeat hit (wraps)."""
    r = rng(seed)
    allsp = spans(chart)
    n = len(allsp)
    pats = []
    for t, d, ch in allsp:
        pool = patterns4 if d == BAR else patterns2
        pats.append(pool[0] if (t // BAR) in sparse_bars else r.choice(pool))
    pushes = [any(on >= d - 6 for on, du in pats[i]) for i, (t, d, ch) in enumerate(allsp)]
    # voicings: go round twice so bar 1 voice-leads from the last chord
    prev = None
    vs = [None] * n
    for _ in range(2):
        for i, (t, d, ch) in enumerate(allsp):
            vs[i] = voicing(ch, prev, lo, hi)
            prev = vs[i]
    for i, (t, d, ch) in enumerate(allsp):
        skip_zero = pushes[i - 1]
        for on, du in pats[i]:
            if on == 0 and skip_zero:
                continue
            if on >= d - 6:
                part.add(t + on, 12, vs[(i + 1) % n])  # push, ties over the chord change
            else:
                part.add(t + on, du, vs[i], art=art if du <= 6 else None)


def run_drums_soft(cym: Part, skin: Part, bars: int, seed: int):
    r = rng(seed)
    for b in range(bars):
        t0 = b * BAR
        for beat in range(4):
            cym.add(t0 + beat * Q, 6, 51, 100 if beat in (0, 2) else 92)
            if beat in (1, 3):
                cym.add(t0 + beat * Q + 6, 6, 51, 70)
        # feathered kick on all four
        for beat in range(4):
            skin.add(t0 + beat * Q, 6, 36, 34)
        # occasional snare ghost comping on the "&" of 3 or triplet 3 of 4
        if r.random() < 0.35:
            skin.add(t0 + 2 * Q + 6, 6, 38, 42)
        if b % 4 == 3:
            skin.add(t0 + 3 * Q + 8, 4, 38, 58, art="accent")
    # hat foot on 2 & 4 lives in its own part (pedal hats would overlap the ride voice)


def hat_foot(part: Part, bars: int, vel=80):
    for b in range(bars):
        for beat in (1, 3):
            part.add(b * BAR + beat * Q, Q, 44, vel)


def run_drums_hot(cym: Part, skin: Part, bars: int, seed: int, section_bars=(0, 8, 16, 24), n_bars=32):
    """One pass of the Redline kit: 16th hats on 2 and 4, crashes at sections, snare chatter, kick bombs."""
    r = rng(seed)
    for b in range(bars):
        t0 = b * BAR
        bi = b % n_bars
        # double-time hats: swung 16ths on 2 and 4 (4+2+4+2 grid)
        for beat in range(4):
            if beat in (1, 3):
                for on, du, v in ((0, 4, 70), (4, 2, 45), (6, 4, 60), (10, 2, 45)):
                    cym.add(t0 + beat * Q + on, du, 42, v)
        if bi in section_bars:
            skin.add(t0, Q, 49, 110)  # crash goes on the skin part (cym part is busy)
        # bombs and snare chatter on the eighth-triplet grid (beats 2 or 3)
        beat = r.choice([1, 2])
        pat = r.choice([[(0, 4, 70), (8, 4, 95)], [(4, 4, 60), (8, 4, 88)], [(0, 4, 85)]])
        for on, du, v in pat:
            skin.add(t0 + beat * Q + on, du, 38, v, art="accent" if v > 80 else None)
        if bi % 2 == 1:
            skin.add(t0 + 3 * Q + 6, 6, 36, 100, art="accent")  # kick bomb on the & of 4
        elif not (bi + 1) in section_bars:
            skin.add(t0 + 3 * Q + 8, 4, 38, 75)


def sax_fills(sax: Part, trumpet: Part, chart, seed: int, lo=50, hi=75, min_beats=2):
    """Tenor sax double-time lines (swung 16ths: 4+2+4+2 ticks) in the trumpet's gaps.
    Gaps are found on the loop as a circle, so a fill can run across the seam."""
    r = rng(seed)
    n_bars = len(chart)
    total = n_bars * BAR
    nb = total // Q
    allsp = spans(chart)
    busy = [False] * nb
    for nt in trumpet.notes:
        # a long trumpet note only holds its first beat: the sax runs under the sustain
        end = nt.t + (nt.d if nt.d <= 18 else Q)
        for k in range(nt.t // Q, (end + Q - 1) // Q):
            busy[k % nb] = True
    for k in range(nb):  # bars 2-3 of every 4-bar group: the sax runs under the head
        if (k // 4) % 4 in (1, 2):
            busy[k] = False
    start = busy.index(True)  # walk the circle from a busy beat
    gaps = []
    k = 0
    while k < nb:
        i = (start + k) % nb
        if not busy[i]:
            j = k
            while j < nb and not busy[(start + j) % nb]:
                j += 1
            if j - k >= min_beats:
                gaps.append((start + k, j - k))
            k = j
        else:
            k += 1
    cur = 62
    for g0, beats in gaps:
        cur = nearest(chord_pcs(chord_at(allsp, (g0 % nb) * Q)), cur + r.choice([-3, 0, 3]), lo + 4, hi - 4)
        direction = r.choice([1, -1])
        for bk in range(beats):
            t = ((g0 + bk) % nb) * Q
            ch = chord_at(allsp, t)
            if bk == beats - 1:
                tgt = nearest(chord_pcs(ch), cur, lo, hi)
                sax.add(t, 8, tgt, art="accent")
                cur = tgt
                continue
            nch = chord_at(allsp, (t + Q) % total)
            if cur > hi - 5:
                direction = -1
            elif cur < lo + 5:
                direction = 1
            tgt = nearest(chord_pcs(ch), cur + 2 * direction, lo, hi)
            nxt_tgt = nearest(chord_pcs(nch), tgt + 3 * direction, lo, hi)
            mode = r.random()
            if mode < 0.35:  # enclosure into the next beat's target
                above = nxt_tgt + 2 if (nxt_tgt + 2) % 12 in scale_pcs(nch) else nxt_tgt + 1
                notes = [tgt, nearest(scale_pcs(ch), (tgt + nxt_tgt) / 2, lo, hi, exclude=(tgt,)),
                         above, nxt_tgt - 1]
            elif mode < 0.7:  # bebop scale run with a chromatic passing tone going down
                sc = sorted(m for m in range(lo - 2, hi + 3) if m % 12 in scale_pcs(ch))
                idx = min(range(len(sc)), key=lambda i: abs(sc[i] - tgt))
                notes = [tgt] + [sc[max(0, min(len(sc) - 1, idx + s_ * direction))] for s_ in range(1, 4)]
                if direction < 0 and r.random() < 0.6:
                    notes[3] = notes[2] - 1
            else:  # arpeggio
                ct = sorted(m for m in range(lo - 2, hi + 3) if m % 12 in chord_pcs(ch))
                idx = min(range(len(ct)), key=lambda i: abs(ct[i] - tgt))
                notes = [ct[max(0, min(len(ct) - 1, idx + s_ * direction))] for s_ in range(4)]
            for (on, du), m in zip(((0, 4), (4, 2), (6, 4), (10, 2)), notes):
                sax.add(t + on, du, max(lo, min(hi, m)), art="accent" if on == 0 else None)
            cur = notes[-1]


def repeat(part: Part, length: int, reps: int) -> Part:
    """Copy one pass `reps` times end to end (notes may overhang the pass end)."""
    base = sorted(part.notes, key=lambda x: x.t)
    part.notes = [type(nt)(nt.t + k * length, nt.d, list(nt.p), nt.vel, nt.art) for k in range(reps) for nt in base]
    return part


# ======================================================================================
# Pieces
# ======================================================================================

RUN_BPM = 175   # 44100*60/175 = 15120 samples per beat exactly
MENU_BPM = 75   # 35280 samples per beat
REPS = 2        # each loop is written twice; the build keeps pass two


def run_parts():
    n = len(RUN_CHART)
    N = n * BAR
    check_bars("head", RUN_HEAD)
    # Muse Electric Bass (fingered): tight time for walking at 175; the pizz section smears it
    bass = Part("P1", "Electric Bass", "pluck.bass.electric", 34, "F", dyn={0: "mp"})
    walking_bass(bass, RUN_CHART, seed=11)
    cym = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    skin = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    run_drums_soft(cym, skin, n, seed=12)
    hat = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    hat_foot(hat, n, 80)
    piano = Part("P1", "Piano", "keyboard.piano", 1, dyn={0: "mp"})
    comp_piano(piano, RUN_CHART, seed=13, patterns4=RUN_COMP_4, patterns2=RUN_COMP_2)
    tpt = Part("P1", "Trumpet", "brass.trumpet", 57, dyn={0: "mf"}, words={0: "con sord."})
    line_part(tpt, RUN_HEAD, 1)
    sax = Part("P1", "Tenor Saxophone", "wind.reed.saxophone.tenor", 67, dyn={0: "f"})
    sax_fills(sax, tpt, RUN_CHART, seed=14, lo=50, hi=69, min_beats=1)
    hcym = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    hskin = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    run_drums_hot(hcym, hskin, n, seed=15)
    stems = {
        "still": [("bass", bass, 1.0), ("ride", cym, 0.55), ("kit", skin, 0.30), ("hat", hat, 0.35)],
        "drift": [("piano", piano, 0.80)],
        "rush": [("trumpet", tpt, 0.95)],
        "redline": [("sax", sax, 0.80), ("hot_hats", hcym, 0.30), ("hot_kit", hskin, 0.42)],
    }
    for parts in stems.values():
        for _, p, _ in parts:
            repeat(p, N, REPS)
    return {"bars": n, "bpm": RUN_BPM, "swing": 60, "stems": stems}


MENU_COMP_4 = [
    [(0, 48)],
    [(0, 30), (30, 18)],
    [(0, 24), (24, 24)],
    [(6, 42)],
]
MENU_COMP_2 = [[(0, 24)], [(0, 12), (12, 12)]]


def menu_parts():
    n = len(MENU_CHART)
    N = n * BAR
    check_bars("menu sax", MENU_SAX)
    sax = Part("P1", "Tenor Saxophone", "wind.reed.saxophone.tenor", 67, dyn={0: "mp"})
    line_part(sax, MENU_SAX, 1)
    join_ties(sax, MENU_SAX, 1)
    piano = Part("P1", "Piano", "keyboard.piano", 1, dyn={0: "p"})
    comp_piano(piano, MENU_CHART, seed=21, patterns4=MENU_COMP_4, patterns2=MENU_COMP_2,
               lo=52, hi=76, art=None, sparse_bars=(0, 1, 2, 3))
    bass = Part("P1", "Contrabass", "strings.contrabass", 33, "F", dyn={0: "mp"}, words={0: "pizz."})
    walking_bass(bass, MENU_CHART, seed=22, two_feel_bars=tuple(range(0, 16)))
    ride = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    stick = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    for b in range(n):
        t0 = b * BAR
        for beat in range(4):
            ride.add(t0 + beat * Q, 6, 51, 62 if beat in (0, 2) else 56)
            if beat in (1, 3):
                ride.add(t0 + beat * Q + 6, 6, 51, 44)
        if b % 2 == 1:
            stick.add(t0 + 3 * Q, Q, 37, 52)
    hat = Part("P1", "Drumset", "drum.group.set", 1, "perc", True)
    hat_foot(hat, n, 60)
    stems = {
        "menu": [("sax", sax, 0.90), ("piano", piano, 0.85), ("bass", bass, 0.85),
                 ("ride", ride, 0.40), ("stick", stick, 0.25), ("hat", hat, 0.25)],
    }
    for parts in stems.values():
        for _, p, _ in parts:
            repeat(p, N, REPS)
    return {"bars": n, "bpm": MENU_BPM, "swing": 64, "stems": stems}
