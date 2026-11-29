"""Chord, scale and voicing helpers for the Bezel bebop-noir generator."""
from __future__ import annotations

import random

# quality -> (chord tones as intervals, scale, rootless voicing A, rootless voicing B)
QUAL = {
    "m9": ([0, 3, 7, 10, 14], [0, 2, 3, 5, 7, 9, 10], [3, 7, 10, 14], [10, 14, 15, 19]),
    "m7b5": ([0, 3, 6, 10], [0, 2, 3, 5, 6, 8, 10], [3, 6, 10, 12], [10, 12, 15, 18]),
    "7alt": ([0, 4, 10, 13, 15, 20], [0, 1, 3, 4, 6, 8, 10], [4, 10, 15, 20], [10, 16, 20, 27]),
    "7b9": ([0, 4, 7, 10, 13], [0, 1, 4, 5, 7, 8, 10], [4, 7, 10, 13], [10, 13, 16, 19]),
    "13": ([0, 4, 7, 10, 14, 21], [0, 2, 4, 5, 7, 9, 10], [4, 9, 10, 14], [10, 14, 16, 21]),
    "13#11": ([0, 4, 10, 14, 18, 21], [0, 2, 4, 6, 7, 9, 10], [4, 10, 14, 18], [10, 14, 16, 21]),
    "maj7": ([0, 4, 7, 11, 14], [0, 2, 4, 5, 7, 9, 11], [4, 7, 11, 14], [11, 14, 16, 19]),
    "maj7#11": ([0, 4, 7, 11, 14, 18], [0, 2, 4, 6, 7, 9, 11], [4, 6, 11, 14], [11, 14, 16, 18]),
}

PC = {"C": 0, "Db": 1, "C#": 1, "D": 2, "Eb": 3, "D#": 3, "E": 4, "F": 5, "Gb": 6, "F#": 6,
      "G": 7, "Ab": 8, "G#": 8, "A": 9, "Bb": 10, "A#": 10, "B": 11, "Cb": 11}


def parse_chord(sym: str) -> tuple[int, str]:
    root = sym[:2] if len(sym) > 1 and sym[1] in "b#" else sym[:1]
    return PC[root], sym[len(root):]


def chord_pcs(ch) -> set[int]:
    r, q = ch
    return {(r + i) % 12 for i in QUAL[q][0]}


def scale_pcs(ch) -> set[int]:
    r, q = ch
    return {(r + i) % 12 for i in QUAL[q][1]}


def nearest(pc_set, ref: int, lo: int, hi: int, exclude=()) -> int:
    best = None
    for m in range(lo, hi + 1):
        if m % 12 in pc_set and m not in exclude:
            if best is None or abs(m - ref) < abs(best - ref):
                best = m
    return best if best is not None else ref


def voicing(ch, prev: list[int] | None, lo: int = 50, hi: int = 74) -> list[int]:
    """Rootless A/B voicing, placed to move least from the previous one."""
    r, q = ch
    cands = []
    for form in (QUAL[q][2], QUAL[q][3]):
        for base in range(lo - 12, hi):
            v = [base + i for i in form]
            if (base - r) % 12 == 0 and v[0] >= lo and v[-1] <= hi:
                cands.append(v)
    if not cands:
        raise ValueError(f"no voicing for {ch}")
    if prev is None:
        mid = (lo + hi) / 2
        return min(cands, key=lambda v: abs(sum(v) / len(v) - mid))
    return min(cands, key=lambda v: sum(abs(a - b) for a, b in zip(sorted(v), sorted(prev))))


NOTE_RE_OCT = {"1": 48, "2.": 36, "2": 24, "4.": 18, "4": 12, "8.": 9, "8": 6, "16": 3, "3": 4, "t4": 8}


def parse_line(text: str, start: int) -> list[tuple[int, int, int | None]]:
    """'G4/8 Bb4/8 r/4 ...' -> [(tick, dur, midi|None)]. Ties: 'C5/4~' joins with the next note."""
    out = []
    t = start
    tie = False
    for tok in text.split():
        nm, d = tok.split("/")
        tie_next = d.endswith("~")
        d = d.rstrip("~")
        du = NOTE_RE_OCT[d]
        if nm == "r":
            m = None
        else:
            letter = nm[0]
            acc = nm[1] if len(nm) > 2 and nm[1] in "b#" else ""
            octv = int(nm[1 + len(acc):])
            m = (octv + 1) * 12 + PC[letter + acc] if acc else (octv + 1) * 12 + PC[letter]
        if tie and out and m is not None and out[-1][2] == m:
            pt, pd, pm = out[-1]
            out[-1] = (pt, pd + du, pm)
        else:
            out.append((t, du, m))
        tie = tie_next
        t += du
    return out


def rng(seed: int) -> random.Random:
    return random.Random(seed)
