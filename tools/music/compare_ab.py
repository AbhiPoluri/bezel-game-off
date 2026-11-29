"""Numpy synths (A) against MS Basic's General MIDI patches (B), part by part, for the synthwave drafts
(owner 2026-11-25: "try both"). Same notes, same levels; run after drafts.py has rendered the -b
branches (their raw MS Basic loops are cached in qa/out/music_drafts/_work).

    python3 -I tools/music/compare_ab.py [--json out.json]

Per part, for each source:
  * centroid (Hz) and the share of energy above 6 kHz: bright or dull;
  * fullness: how many third-octave bands (40 Hz-16 kHz) sit within 24 dB of the loudest one;
  * inharmonic share: of the energy above 1.5 kHz in held notes, how much is off the notes' harmonic
    series (aliasing, sample noise, chorus smear), from known pitches and onsets;
  * for the swept parts: the spectral centroid's travel through one 8-bar sweep (how much the
    filter is heard to move), after the same numpy sweep on both;
  * B only: its onset lag against the grid (the MS Basic render latency).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_drafts as an  # noqa: E402
import drafts as d  # noqa: E402
import drafts_more as dm  # noqa: E402

SR = 44100
WORK = os.path.join(os.path.dirname(os.path.dirname(HERE)), "qa", "out", "music_drafts", "_work")


def third_octaves():
    f = 40.0
    out = []
    while f < 16000:
        out.append((f, f * 2 ** (1 / 3)))
        f *= 2 ** (1 / 3)
    return out


def spectrum_stats(x):
    m = x.mean(1)
    f, p = signal.welch(m, SR, nperseg=8192)
    tot = p[(f >= 20)].sum() + 1e-20
    cen = float((f * p).sum() / p.sum())
    hf = float(p[f >= 6000].sum() / tot)
    bands = np.array([p[(f >= lo) & (f < hi)].sum() for lo, hi in third_octaves()]) + 1e-20
    bdb = 10 * np.log10(bands)
    full = int((bdb >= bdb.max() - 24).sum())
    return {"centroid_hz": round(cen), "above_6k": round(hf, 3), "fullness_bands": full}


def inharmonic(x, g, notes, max_notes=40):
    m = x.mean(1)
    vals = []
    for b, s, ms, du, _v in notes:
        if du < 1:
            continue
        t0 = g.at(b, s) + int(0.02 * SR)
        t1 = g.at(b, s) + int(min(g.dur(du) * 0.9, 0.3) * SR)
        if t1 - t0 < 1024:
            continue
        seg = m[t0:t1] * np.hanning(t1 - t0)
        P = np.abs(np.fft.rfft(seg, 16384)) ** 2
        f = np.fft.rfftfreq(16384, 1 / SR)
        mask = np.zeros_like(f, bool)
        for mi in ms:
            f0 = d.sy.mtof(mi)
            for k in range(1, int(16000 / f0) + 1):
                w = max(15.0, 0.015 * k * f0)
                mask |= np.abs(f - k * f0) < w
        hi = f >= 1500
        e = P[hi].sum()
        if e <= 0:
            continue
        vals.append(P[hi & ~mask].sum() / e)
        if len(vals) >= max_notes:
            break
    return round(float(np.median(vals)), 3) if vals else None


def sweep_travel(x, g, sweep):
    y = sweep(x)
    bar = g.n // g.bars
    cents = []
    m = y.mean(1)
    for b in range(8):
        seg = m[b * bar:(b + 1) * bar]
        f, p = signal.welch(seg, SR, nperseg=4096)
        cents.append(float((f * p).sum() / (p.sum() + 1e-20)))
    return {"centroid_bar1_hz": round(cents[0]), "centroid_bar8_hz": round(cents[-1]),
            "travel_x": round(cents[-1] / max(cents[0], 1), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    d.DRAFTS.update(dm.drafts(d))
    d.USE_MUSE = True
    out = {}
    for draft in ("synthdrive", "synthbounce"):
        g, spec = d.DRAFTS[f"{draft}-a"]()
        res = {}
        for tag, line in spec["_lines"].items():
            job = d._job(draft, g, line.entry("gm", 1.0))  # (the content-hashed MS Basic render)
            if not job.cached():
                continue
            A = dm.norm(line.numpy(g))
            braw = job.load()
            lag, cnt = an.onset_lag(braw, len(braw), g.bpm)
            B = dm.norm(np.roll(braw, -int(dm.LAG.get("gm", d.MUSE_LAG_MS) / 1000 * SR), axis=0))
            r = {"gm_program": line.prog, "gm_onset_lag_ms": round(lag, 1),
                 "A": spectrum_stats(A), "B": spectrum_stats(B)}
            r["A"]["inharmonic"] = inharmonic(A, g, line.notes)
            r["B"]["inharmonic"] = inharmonic(B, g, line.notes)
            if tag in spec.get("_sweeps", {}):
                r["A"]["sweep"] = sweep_travel(A, g, spec["_sweeps"][tag])
                r["B"]["sweep"] = sweep_travel(B, g, spec["_sweeps"][tag])
            res[tag] = r
            print(draft, tag, json.dumps(r))
        out[draft] = res
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
