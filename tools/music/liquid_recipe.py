"""The liquid recipe: a new liquid-family soundtrack from a short config, not new code (owner
2026-11-25: "speed up music making"; the family: liquid, nightdrive, sunny v2, rainy, uplift).

    python3 -I tools/music/drafts.py --recipe tools/music/recipes/dusk.json --target-rms 0.089
    python3 -I tools/music/drafts.py --recipe tools/music/recipes/dusk.json --snippet redline:16 --parts lead

A config (JSON) names the knobs; everything not given has a family default or comes from "seed":
  name          the draft's name (its output folder; the part tags start with what's before a "-")
  key, mode     tonic ("F", "Bb", "C#"...) and minor / dorian / major / mixolydian (the melody's scale)
  bpm           168-176
  progression   a PROGRESSIONS name, or {"A": [...], "A2_end": [...], "B": [...]} of [degree, quality,
                bars] (degree in semitones over the tonic) or [symbol, bars]; the form is always the
                32-bar A A' B A'' (A' = A with its last bars replaced by A2_end)
  kick          {"seed", "tune", "length", "drive"} of the synth kick under the Muse kick
  break         {"kicks": a KICKS name or [[step, vel]...] per bar parity, "ghosts": a GHOSTS name or
                [[step, gain]...] per parity, "snare": {"seed", "tone", "level"}, "kit_hats": [vel on
                the "and", vel on the beat], "kit_level", "kick_gain"}: ONE snare (the synth snare2)
  hats          {"seed", "bright", "open_every"}: the liquid shuffle hats (the only hat feel offered)
  pad           {"ref", "cutoff", "lo", "seed"}: Still's detuned-saw pad (no vowel filters, ever)
  bass          {"style": reese-sub | deep-rolling | rolling | bouncy-octave, + style params}
  keys          {"instrument": suitcase | wurly | organ | violins, "style": held | a HITS name |
                [[step, 16ths]...] per parity, "ref", "lo", "top", "vel", "level", "wet", "dyn"}
  lead          {"instrument": wurly | suitcase | organ | alto | tenor | trumpet, "style": single |
                dyads | octaves | punchy | accented, "melody": {"A", "A2_end", "B"} or omitted (made
                from the chords and the seed: "phrase": sparse | flowing | punchy), "shift", "vel",
                "vel_long", "level", "wet", "dyn", "delay": {"steps", "taps"} or null}
  rush_extras   what Rush adds besides the keys: [plucks | soft_ride | ride_bell | [ride_odd, seed]]
  lift          Redline besides the lead: {"fx_seed", "peak_ghosts": a GHOSTS name or list or null,
                "risers_every4": bool, "level"}
  gears         {"rush": [...], "redline": [...]}: which of keys / rush_extras / lead / lift each of the
                two top gears adds (Still is the pad and pulse, Drift the break and bass, always)
  seed          the variation seed (component seeds and the generated melody follow from it)

Built in, not knobs: the no-voice-timbres rule (only the Muse instruments above; no soprano sax, no
choir or vowel sounds: drafts_more notes), the single snare (ghost layers checked never to share a
step), per-instrument Muse lag (drafts_more.LAG), the content-hashed parallel renders
(render_pool.py), the levels and 30 Hz high-pass of drafts.render, peaks under -1 dBFS.
"""
from __future__ import annotations

import json
import math
import os
import random

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
PCS = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7,
       "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
MODES = {"minor": (0, 2, 3, 5, 7, 8, 10), "dorian": (0, 2, 3, 5, 7, 9, 10), "major": (0, 2, 4, 5, 7, 9, 11),
         "mixolydian": (0, 2, 4, 5, 7, 9, 10)}

# Progressions of the family, in degrees over the tonic: [degree, quality, bars].
PROGRESSIONS = {
    "liquid": {"A": [[0, "m9", 2], [8, "maj7", 2], [5, "m9", 2], [7, "m7", 2]], "A2_end": [[7, "7#9", 2]],
               "B": [[8, "maj7", 2], [7, "m7", 2], [5, "m9", 2], [7, "7#9", 2]]},
    "night": {"A": [[0, "m9", 2], [5, "m9", 2], [8, "maj9", 2], [10, "9sus", 2]], "A2_end": [[7, "m9", 1], [7, "7#9", 1]],
              "B": [[8, "maj9", 2], [7, "m9", 2], [5, "m9", 2], [10, "9sus", 2]]},
    "rainy": {"A": [[0, "m9", 2], [5, "13", 2], [8, "maj9", 2], [7, "9sus", 1], [7, "7#9", 1]],
              "A2_end": [[5, "m9", 1], [7, "7#9", 1]],
              "B": [[8, "maj9", 2], [7, "m9", 2], [5, "m9", 2], [7, "9sus", 1], [7, "7#9", 1]]},
    "sunny": {"A": [[0, "maj9", 2], [4, "m7", 2], [5, "maj9", 2], [7, "9sus", 1], [7, "9", 1]],
              "A2_end": [[2, "m9", 1], [7, "9", 1]],
              "B": [[5, "maj9", 2], [7, "9", 2], [4, "m7", 1], [9, "m9", 1], [2, "m9", 1], [7, "9sus", 1]]},
    "uplift": {"A": [[0, "maj9", 2], [4, "m7", 2], [5, "maj9", 2], [7, "9sus", 1], [7, "9", 1]],
               "A2_end": [[2, "m9", 1], [7, "9", 1]],
               "B": [[9, "m9", 2], [5, "maj9", 2], [2, "m9", 1], [4, "m7", 1], [5, "maj9", 1], [7, "9sus", 1]]},
    "soul": {"A": [[0, "m9", 2], [5, "m9", 1], [10, "13", 1], [3, "maj9", 1], [8, "maj9", 1], [2, "m7b5", 1], [7, "7#9", 1]],
             "A2_end": [[8, "maj9", 1], [7, "7#9", 1]],
             "B": [[8, "maj9", 2], [7, "m7", 1], [0, "7#9", 1], [5, "m9", 2], [10, "13", 1], [7, "7#9", 1]]},
}
KICKS = {
    "two_step": [[[0, 100], [10, 90]], [[0, 100], [7, 55], [10, 84]]],
    "night": [[[0, 100], [10, 90]], [[0, 100], [11, 72]]],
    "rainy": [[[0, 100], [10, 90]], [[0, 100], [10, 80], [14, 50]]],
    "bouncy": [[[0, 100], [10, 90]], [[0, 100], [6, 62], [10, 86]]],
    "roller": [[[0, 100], [6, 62], [10, 92]], [[0, 100], [10, 90], [11, 58], [14, 52]]],
}
GHOSTS = {
    "sparse": [[[7, 0.12]], [[3, 0.1], [15, 0.15]]],
    "light": [[[7, 0.12], [15, 0.12]], [[3, 0.1], [9, 0.12]]],
    "medium": [[[7, 0.16], [9, 0.12]], [[3, 0.12], [11, 0.14], [15, 0.18]]],
    "busy": [[[2, 0.1], [7, 0.16], [9, 0.13], [15, 0.17]], [[3, 0.12], [7, 0.12], [9, 0.15], [13, 0.1]]],
    "busy_peak": [[[1, 0.08], [5, 0.1], [11, 0.09], [13, 0.1]], [[1, 0.09], [5, 0.08], [11, 0.1], [15, 0.1]]],
}
HITS = {
    "lush": [[[0, 6], [6, 2], [10, 6]], [[0, 10], [12, 4]]],
    "comp": [[[0, 6], [6, 4], [10, 6]], [[2, 4], [8, 8]]],
    "bright_stabs": [[[0, 2], [3, 2], [8, 2], [10, 3]], [[2, 2], [6, 3], [12, 3]]],
    "hammond_push": [[[0, 2], [3, 2], [6, 2], [10, 2], [14, 2]], [[2, 2], [6, 3], [10, 2], [13, 3]]],
    "soul_stabs": [[[0, 2], [3, 3], [8, 2], [11, 3], [14, 2]], [[2, 2], [6, 6], [14, 2]]],
}
# The Muse instruments a recipe may use (the no-voice rule: no soprano sax, no choir, no GM voices)
KEYS_INSTRUMENTS = ("suitcase", "wurly", "organ", "violins")
LEAD_INSTRUMENTS = ("wurly", "suitcase", "organ", "alto", "tenor", "trumpet")
LEAD_RANGE = {"wurly": (70, 86), "suitcase": (72, 88), "organ": (64, 84), "alto": (58, 76), "tenor": (50, 70),
              "trumpet": (60, 79)}
RHYTHMS = {  # one bar of melody rhythm, [(step, 16ths)], for the generated lines
    "sparse": [[(4, 4), (8, 4), (12, 4)], [(6, 2), (8, 6), (14, 2)], [(0, 8), (10, 6)], [(4, 4), (8, 8)], [(0, 6), (8, 4), (12, 4)]],
    "flowing": [[(0, 3), (3, 3), (6, 2), (8, 4), (12, 4)], [(0, 6), (6, 2), (8, 8)], [(0, 4), (4, 4), (8, 8)],
                [(0, 8), (8, 4), (12, 4)], [(0, 3), (3, 3), (6, 2), (8, 6), (14, 2)]],
    "punchy": [[(0, 2), (3, 2), (6, 2), (8, 2), (11, 2), (14, 2)], [(0, 3), (3, 3), (6, 2), (10, 2), (12, 4)],
               [(2, 2), (4, 2), (6, 2), (8, 6)], [(0, 6), (8, 2), (11, 2), (14, 2)]],
}
CADENCES = {
    "sparse": [[(0, 12)], [(0, 10), (12, 4)], [(4, 12)]],
    "flowing": [[(0, 6), (8, 8)], [(0, 12), (12, 4)], [(0, 4), (4, 12)]],
    "punchy": [[(0, 2), (3, 3), (8, 6)], [(0, 6), (8, 8)]],
}


# ====================================================================================== chords and melody

def chord_list(cfg) -> list[str]:
    """The 32 bars' chords: A, A' (A with its end replaced), B, A."""
    tonic = PCS[cfg["key"]]
    prog = cfg.get("progression", "night")
    prog = PROGRESSIONS[prog] if isinstance(prog, str) else prog

    def expand(sec):
        out = []
        for item in sec:
            if isinstance(item[0], str):
                sym, bars = item
            else:
                deg, qual, bars = item
                sym = NAMES[(tonic + deg) % 12] + qual
            out += [sym] * bars
        return out
    A, end, B = expand(prog["A"]), expand(prog["A2_end"]), expand(prog["B"])
    if len(A) != 8 or len(B) != 8 or not 0 < len(end) <= 8:
        raise ValueError(f"progression sections must be 8 bars (A {len(A)}, B {len(B)}, A2_end {len(end)})")
    A2 = A[: 8 - len(end)] + end
    return A + A2 + B + A


def gen_melody(d, ch, cfg, lead) -> list[tuple]:
    """A lead line for the 32 bars from the chords, the mode and the seed: A (8 bars), A' (A again with
    a new 2-bar ending), B (8 bars, a little higher), A again. Downbeats and long notes on chord tones,
    the rest stepping in the scale toward an arch-shaped target; a long note ends each 2-bar phrase."""
    rng = random.Random(cfg.get("seed", 1) * 7919 + 17)
    lo, hi = LEAD_RANGE[lead["instrument"]]
    tonic = PCS[cfg["key"]]
    scale = [m for m in range(lo, hi + 1) if (m - tonic) % 12 in MODES[cfg.get("mode", "minor")]]
    style = lead.get("phrase", "sparse")
    rhy, cad = RHYTHMS[style], CADENCES[style]

    def tones(b):
        r, q = d.chord(ch[b])
        pcs = {(r + i) % 12 for i in q}
        return [m for m in range(lo, hi + 1) if m % 12 in pcs]

    def line(bars, lift, first):
        out, prev = [], first
        for k, b in enumerate(bars):
            tmpl = rng.choice(cad if k % 2 == 1 else rhy)
            target = (lo + hi) / 2 - 2 + lift + 5 * math.sin(math.pi * (k + 0.5) / len(bars))
            for i, (s, du) in enumerate(tmpl):
                if i == 0 or du >= 6:
                    cands = tones(b)
                    want = prev + (2 if target > prev else -2)
                    m = min(cands, key=lambda c: abs(c - want) + 0.3 * abs(c - target))
                else:
                    j = min(range(len(scale)), key=lambda x: abs(scale[x] - prev))
                    step = rng.choice((1, 1, 2)) * (1 if target > prev else -1)
                    if rng.random() < 0.25:
                        step = -step
                    m = scale[max(0, min(len(scale) - 1, j + step))]
                out.append((b, s, m, du))
                prev = m
        return out, prev
    a, last = line(range(8), 0, (lo + hi) // 2)
    end, _ = line(range(14, 16), 1, a[-5][2])
    br, _ = line(range(16, 24), 3, last)
    return d.two_cycles(a, end) + br + [(b + 24, s, m, du) for b, s, m, du in a]


def explicit_melody(d, mel) -> list[tuple]:
    t = lambda xs: [tuple(x) for x in xs]  # noqa: E731
    return d.two_cycles(t(mel["A"]), t(mel["A2_end"])) + t(mel["B"]) + [(b + 24, s, m, du) for b, s, m, du in t(mel["A"])]


# ====================================================================================== checks

def check(cfg) -> None:
    """The family's rules, before anything renders."""
    if not 168 <= cfg["bpm"] <= 176:
        raise ValueError(f"bpm {cfg['bpm']}: the liquid family runs 168-176")
    if cfg["key"] not in PCS or cfg.get("mode", "minor") not in MODES:
        raise ValueError(f"key {cfg['key']!r} / mode {cfg.get('mode')!r}")
    keys, lead = cfg.get("keys", {}), cfg.get("lead", {})
    if keys.get("instrument", "suitcase") not in KEYS_INSTRUMENTS:
        raise ValueError(f"keys instrument {keys.get('instrument')!r}: one of {KEYS_INSTRUMENTS} (no voices, no soprano)")
    if lead.get("instrument", "wurly") not in LEAD_INSTRUMENTS:
        raise ValueError(f"lead instrument {lead.get('instrument')!r}: one of {LEAD_INSTRUMENTS} (no voices, no soprano)")
    brk = cfg.get("break", {})
    gh = _ghosts(brk.get("ghosts", "light"))
    peak = cfg.get("lift", {}).get("peak_ghosts")
    pk = _ghosts(peak) if peak else [[], []]
    for par in range(2):
        steps = [s for s, _ in gh[par % len(gh)]]
        psteps = [s for s, _ in pk[par % len(pk)]]
        if {4, 12} & (set(steps) | set(psteps)):
            raise ValueError("a ghost note on the backbeat: that's a second snare hit")
        if set(steps) & set(psteps) or len(steps) != len(set(steps)) or len(psteps) != len(set(psteps)):
            raise ValueError(f"ghost layers share a step (bar parity {par}): never two snares on one hit")
    for k, v in cfg.get("gears", {}).items():
        if k not in ("rush", "redline") or any(c not in ("keys", "rush_extras", "lead", "lift") for c in v):
            raise ValueError(f"gears {k}: {v}")


def _ghosts(g):
    return GHOSTS[g] if isinstance(g, str) else g


def _kicks(k):
    return KICKS[k] if isinstance(k, str) else k


# ====================================================================================== the build

def build(d, dm, cfg):
    """(Grid, spec) for drafts.render, from a config."""
    check(cfg)
    sy = d.sy
    seed = int(cfg.get("seed", 1))
    g = d.Grid(int(cfg["bpm"]), 32)
    ch = chord_list(cfg)
    kc = {"seed": seed % 40, "tune": 48, "length": 0.4, "drive": 1.8, **cfg.get("kick", {})}
    kick = sy.kick(kc["seed"], tune=kc["tune"], length=kc["length"], drive=kc["drive"])
    brk = cfg.get("break", {})
    KP = [[tuple(x) for x in bar] for bar in _kicks(brk.get("kicks", "two_step"))]
    GH = [[tuple(x) for x in bar] for bar in _ghosts(brk.get("ghosts", "light"))]
    sn = {"seed": 20 + seed % 40, "tone": 190, "level": 0.5, **brk.get("snare", {})}
    kit_hats = brk.get("kit_hats", [70, 55])
    hats = {"seed": 60 + seed % 60, "bright": 1.0, "open_every": 2, **cfg.get("hats", {})}
    pad = {"ref": 64, "cutoff": 1400, "lo": 45, "seed": seed % 50, **cfg.get("pad", {})}
    bass = {"style": "deep-rolling", **cfg.get("bass", {})}
    keys = {"instrument": "suitcase", "style": "lush", "ref": 64, "lo": 55, "top": 0, "vel": 76, "level": 0.8,
            "wet": 0.4, "dyn": "mf", **cfg.get("keys", {})}
    lead = {"instrument": "wurly", "style": "single", "shift": 0, "vel": 74, "vel_long": 80, "level": 0.85,
            "wet": 0.35, "dyn": "mf", "delay": {"steps": 3}, **cfg.get("lead", {})}
    lift = {"fx_seed": seed % 50, "peak_ghosts": None, "risers_every4": False, "level": 0.45, **cfg.get("lift", {})}
    gears = {"rush": ["keys", "rush_extras"], "redline": ["lead", "lift"], **cfg.get("gears", {})}

    def root(b, ref):
        return d.near(d.chord(ch[b])[0], ref)

    # --- Still: the pad and the half-time pulse
    def still(g):
        return dm.still_dnb(g, ch, kick, pad_ref=pad["ref"], pad_cut=pad["cutoff"], pad_lo=pad["lo"], seed=pad["seed"])

    # --- Drift: the break (Muse kick + the synth kick under it + ONE synth snare + shuffle hats) and the bass
    def bass_terms(g):
        st = bass["style"]
        if st == "reese-sub":  # long roots that slide, a push on the "a" of 3, a soft reese above
            p = {"ref": 29, "drive": 1.2, "long": 10, "push": 11, "push_len": 5, "octave_every": 4, "reese_ref": 41,
                 "reese_cutoff": 520, "reese_seed": 5, "mix": [0.9, 0.3], **bass}
            bb = sy.Buf(g.n)
            for b in range(g.bars):
                r, prev = root(b, p["ref"]), root(b - 1, p["ref"])
                bb.add(g.at(b, 0), d.sub(r, g.dur(p["long"]), drive=p["drive"], slide_from=prev if prev != r else None), 1.0)
                oct_ = 12 if b % p["octave_every"] == p["octave_every"] - 1 else 0
                bb.add(g.at(b, p["push"]), d.sub(r + oct_, g.dur(p["push_len"]), drive=p["drive"]), 0.8)
            rs = sy.Buf(g.n)
            for b0, n, c in dm.segs(ch):
                rs.add(g.at(b0), d.reese(d.near(d.chord(c)[0], p["reese_ref"]), g.dur(16 * n - 1), seed=b0 + p["reese_seed"],
                                         cutoff=p["reese_cutoff"]), 1.0)
            return [bb.x * p["mix"][0], sy.tiled(rs.x, lambda x: sy.hp(x, 80)) * p["mix"][1]]
        if st == "deep-rolling":  # a long root that slides in, then rolls on the off-beats
            p = {"ref": 31, "drive": 1.3, "mix": [0.9], **bass}
            bb = sy.Buf(g.n)
            for b in range(g.bars):
                r, prev = root(b, p["ref"]), root(b - 1, p["ref"])
                bb.add(g.at(b, 0), d.sub(r, g.dur(6), drive=p["drive"], slide_from=prev if prev != r else None), 1.0)
                bb.add(g.at(b, 6), d.sub(r, g.dur(2), drive=p["drive"]), 0.65)
                bb.add(g.at(b, 10), d.sub(r, g.dur(3), drive=p["drive"]), 0.85)
                bb.add(g.at(b, 13), d.sub(r + (12 if b % 2 else 7), g.dur(3), drive=p["drive"]), 0.6)
            return [bb.x * p["mix"][0]]
        if st == "rolling":  # root, octave, fifth on the 8ths around the snare
            p = {"ref": 34, "mix": [0.85], **bass}
            bb = sy.Buf(g.n)
            for b in range(g.bars):
                r, prev = root(b, p["ref"]), root(b - 1, p["ref"])
                for s, iv, du, a in ((0, 0, 3, 1.0), (3, 0, 1, 0.6), (6, 12, 2, 0.75), (8, 0, 2, 0.85), (10, 0, 3, 0.9), (14, 7, 2, 0.7)):
                    bb.add(g.at(b, s), d.sub(r + iv, g.dur(du), slide_from=prev if (s == 0 and prev != r) else None), a)
            return [bb.x * p["mix"][0]]
        if st == "bouncy-octave":  # a tight sub under the Muse electric bass's octave pops
            p = {"ref": 33, "mix": [0.8], **bass}
            bb = sy.Buf(g.n)
            for b in range(g.bars):
                r, prev = root(b, p["ref"]), root(b - 1, p["ref"])
                bb.add(g.at(b, 0), d.sub(r, g.dur(5), slide_from=prev if prev != r else None), 1.0)
                bb.add(g.at(b, 10), d.sub(r, g.dur(3)), 0.8)
            return [bb.x * p["mix"][0]]
        raise ValueError(f"bass style {st!r}")

    def drift(g):
        out = dm.synth_kick_layer(g, kick, KP, brk.get("kick_gain", 0.7)) + dm.shuffle_hats(
            g, seed=hats["seed"], bright=hats["bright"], open_every=hats["open_every"])
        for t in bass_terms(g):
            out = out + t
        return out

    def ebass(p):  # (bouncy-octave) the Muse electric bass: octave pops and a fifth, a pickup
        from mxl import BAR
        for b in range(len(ch)):
            r = root(b, 40)
            q = d.chord(ch[b])[1]
            for s, iv, du, v in [(0, 0, 3, 100), (3, 12, 1, 82), (6, 0, 2, 92), (8, 7, 2, 88), (10, 0, 2, 94),
                                 (13, 12, 1, 80), (14, 10 if 10 in q else 7, 2, 84)]:
                p.add(b * BAR + s * d.ST, du * d.ST, r + iv, v, "staccato" if du == 1 else None)

    # --- the keys (Rush by default)
    def keys_part(p):
        from mxl import BAR
        if keys["style"] == "held":
            for b0, n, c in dm.segs(ch):
                v = d.voicing(c, keys["ref"], keys["lo"])
                p.add(b0 * BAR, n * BAR, v[-keys["top"]:] if keys["top"] else v, keys["vel"])
            return
        hits = HITS[keys["style"]] if isinstance(keys["style"], str) else keys["style"]
        d.mchords(p, ch, [[tuple(x) for x in bar] for bar in hits], keys["ref"], keys["lo"],
                  top=keys["top"] or None, vel=keys["vel"])

    # --- the rest of Rush
    def rush_extras(g):
        parts = []
        for item in cfg.get("rush_extras", [["ride_odd", seed % 20]]):
            name, arg = (item, None) if isinstance(item, str) else (item[0], item[1])
            if name == "plucks":  # a quiet pluck answer on the off-beats, echoed
                ar = sy.Buf(g.n)
                for b in range(g.bars):
                    r, q = d.chord(ch[b])
                    tn = [d.near(r, 68) + i for i in q[1:4]]
                    for k, s in enumerate((2, 7, 10, 15)):
                        if b % 2 == 0 and k == 3:
                            continue
                        d.echoes(ar, g.at(b, s), sy.pluck(tn[k % 3], seed=b * 4 + k, length=0.22, bright=0.6),
                                 0.5, (-0.5, 0.5)[k % 2], int(3 * g.s16), ((0.3, 1),))
                parts.append(sy.reverb(ar.x, 0.45, d.ir("hall")) * 0.5)
            elif name == "ride_odd":
                parts.append(dm.ride_odd(g, arg if arg is not None else seed % 20))
            elif name == "soft_ride":  # quarters, the "and" of 4 a touch louder
                rd = sy.Buf(g.n)
                for b in range(g.bars):
                    for s in (0, 4, 8, 12, 14):
                        rd.add(g.at(b, s), d.ride(s + (arg if arg is not None else 21)), 0.2 if s != 14 else 0.28, 0.4)
                parts.append(sy.reverb(rd.x, 0.3, d.ir()) * 0.35)
            elif name == "ride_bell":  # on the "and"s of 2 and 4
                rd = sy.Buf(g.n)
                for b in range(g.bars):
                    for s in (6, 14):
                        rd.add(g.at(b, s), d.ride(s + (arg if arg is not None else 9)), 0.38, 0.4)
                parts.append(sy.reverb(rd.x, 0.2, d.ir()) * 0.35)
            else:
                raise ValueError(f"rush extra {name!r}")
        out = parts[0]
        for x in parts[1:]:
            out = out + x
        return out

    # --- the lead
    LINE = explicit_melody(d, lead["melody"]) if "melody" in lead else gen_melody(d, ch, cfg, lead)

    def lead_part(p):
        from mxl import BAR
        st, sh = lead["style"], lead["shift"]
        if st == "punchy":
            dm.mline_art(p, dm.punchy(LINE, sh), lead["vel"])
            return
        for b, s, m, du in LINE:
            m = m + sh
            long_ = du >= 8
            vel = lead["vel_long"] if long_ else lead["vel"]
            if st == "dyads":
                p.add(b * BAR + s * d.ST, du * d.ST, [m - 7, m] if long_ else [m], vel)
            elif st == "octaves":
                p.add(b * BAR + s * d.ST, du * d.ST, [m - 12, m], lead["vel_long"] if s % 4 == 0 else lead["vel"])
            elif st == "accented":
                p.add(b * BAR + s * d.ST, du * d.ST, m, vel, "accent" if s % 4 == 0 and not long_ else ("tenuto" if long_ else None))
            else:
                p.add(b * BAR + s * d.ST, du * d.ST, m, vel)

    def lead_post(x):
        dl = lead["delay"]
        if not dl:
            return x
        if "taps" in dl:
            return dm.delay_loop(x, g, steps=dl.get("steps", 3), taps=tuple(tuple(t) for t in dl["taps"]))
        return dm.delay_loop(x, g)

    # --- Redline's lift
    def lift_fn(g):
        out = dm.fx_dnb(g, seed=lift["fx_seed"])
        if lift["peak_ghosts"]:  # more ghost notes on the same snare (never on a step it already plays)
            pk = [[tuple(x) for x in bar] for bar in _ghosts(lift["peak_ghosts"])]
            out = dm.synth_snare(g, pk, seed=sn["seed"], backbeat=(), wet=0.18) + out
        if lift["risers_every4"]:
            fx = sy.Buf(g.n)
            for bar in range(4, 32, 8):
                t, x = d.riser_into(g, bar, 1, seed=bar + 60)
                fx.add(t, x, 0.25)
            out = out + sy.reverb(fx.x, 0.3, d.ir()) * 0.6
        return out

    M = d.muse
    comp = {
        "keys": M("keys", keys["instrument"], keys_part, keys["level"], keys["wet"], keys["dyn"]),
        "rush_extras": (rush_extras, cfg.get("rush_level", 0.4)),
        "lead": ("muse", "lead", lead["instrument"], _make(d, lead["instrument"], lead_part, lead["dyn"]),
                 lead["level"], lead["wet"], lead_post),
        "lift": (lift_fn, lift["level"]),
    }
    kit_hat = lambda b, s: (kit_hats[0] if s % 4 else kit_hats[1]) if s % 2 == 0 else None  # noqa: E731
    drift_entries = [M("kit", "kit", dm.kit_part(ch, KP, hats=kit_hat), brk.get("kit_level", 0.7), 0.15),
                     (lambda g: dm.synth_snare(g, GH, seed=sn["seed"], tone=sn["tone"]), sn["level"])]
    if bass["style"] == "bouncy-octave":
        drift_entries.append(M("bass", "bass", ebass, 0.75, 0.0))
    drift_entries.append((drift, cfg.get("drift_level", 0.75)))
    spec = {"still": [(still, 1.0)], "drift": drift_entries,
            "rush": [comp[c] for c in gears["rush"]], "redline": [comp[c] for c in gears["redline"]],
            "_peak": 0.85, "_lag": dm.LAG, "_preview": dm.DNB_WALK}
    return g, spec


def _make(d, kind, fn, dyn):
    def make():
        p = d.mpart(kind, dyn)
        fn(p)
        return p
    return make


def load(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def register(d, path: str) -> str:
    """Add a recipe config to drafts.DRAFTS (drafts.py --recipe); returns its name."""
    import drafts_more as dm
    cfg = load(path)
    check(cfg)
    d.DRAFTS[cfg["name"]] = lambda: build(d, dm, cfg)
    return cfg["name"]
