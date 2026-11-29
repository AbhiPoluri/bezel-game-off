"""Listen-check soundtrack drafts by analysis (2026-11-25: the agent can't hear them).

    python3 -I tools/music/analyze_drafts.py [--dir qa/out/music_drafts] [--only sunny,synthdrive-a,...]

Per draft folder (run_{still,drift,rush,redline}.ogg + menu_*.ogg, decoded from the OGGs):
  * the gear mixes (music.gd LAYERS rows): peak dBFS, active RMS dBFS, and against the installed
    liquid set (assets/music/liquid) gear for gear;
  * loop seams: high-frequency energy across the wrap against the other bar lines (a click), and
    the level change across the wrap against the same spot at bar 8;
  * band balance (sub / bass / low-mid / mid / high share of energy), to flag empty or muddy mixes;
  * a spectrogram PNG of the preview (scipy + PIL, log frequency) into <dir>/spectrograms/.
And per raw MuseScore render in <dir>/_work (Muse Sounds and MS Basic, before the MUSE_LAG roll):
  * kick and hat attack lag against the grid (the Muse kit), and the median onset lag of the other
    parts against the nearest 16th; then the kick against the grid after the roll.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import numpy as np
import soundfile
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
SR = 44100
LAYERS = [[1, 0, 0, 0], [1, 1, 0, 0], [1, 1, 1, 0], [1, 0.9, 0.85, 1]]
ORDER = ["still", "drift", "rush", "redline"]
GEARS = ["Still", "Drift", "Rush", "Redline"]
BPM = {"liquid": 175, "sunny": 172, "nightdrive": 170, "soulful": 174, "synthdrive": 128, "synthbounce": 122}
BARS = 32
MUSE_LAG_MS = 28.0
BANDS = [("sub", 20, 60), ("bass", 60, 250), ("lowmid", 250, 800), ("mid", 800, 4000), ("high", 4000, 16000)]


def load(path):
    x, sr = soundfile.read(path, dtype="float32", always_2d=True)
    assert sr == SR, (path, sr)
    return x


def db(v):
    return float(20 * np.log10(max(float(v), 1e-9)))


def active_rms(x):
    m = x.mean(1)
    hop = 2048
    fr = np.sqrt(np.add.reduceat(m[: len(m) // hop * hop] ** 2, np.arange(0, len(m) // hop * hop, hop)) / hop)
    if fr.max() <= 0:
        return 0.0
    act = fr[fr > fr.max() * 0.05]
    return float(np.sqrt((act ** 2).mean()))


def seam(x):
    """(click ratio, level jump in dB). Click: the energy above 8 kHz in 5 ms across the wrap (the
    loop's end spliced to its start) against the median of the same window across the other section starts (bars 8, 16, 24),
    where the same downbeat things happen (a kick, a crash, a chord change): ~1 or less is no click. Level: the wrap (last 50 ms -> first 50 ms) against bar 8 (A -> A'), so a downbeat's own
    lift isn't counted as a jump; 0 dB means the wrap behaves like bar 8."""
    n = len(x)
    m = x.mean(1)
    w = int(0.0025 * SR)
    pad = 2048
    y = signal.sosfilt(signal.butter(4, 8000, "highpass", fs=SR, output="sos"), np.concatenate([m[-pad:], m[:pad]]))
    at_wrap = float((y[pad - w:pad + w] ** 2).sum())
    hp_all = signal.sosfilt(signal.butter(4, 8000, "highpass", fs=SR, output="sos"), m)
    # (the wrap is a section start, A'' -> A: judged against the other section starts, bars 8, 16, 24,
    # where the same crashes, risers and chord changes land)
    lines = [float((hp_all[t - w:t + w] ** 2).sum()) for t in (int(round(b * n / BARS)) for b in (8, 16, 24))]
    # (a floor at -60 dBFS: on a near-silent top band, Vorbis noise makes the ratio meaningless and
    # nothing that quiet can click)
    floor = (10 ** (-60 / 20)) ** 2 * 2 * w
    click = at_wrap / max(float(np.median(lines)), floor)
    k = int(0.05 * SR)
    q = n // 4

    def rms(v):
        return float(np.sqrt((v ** 2).mean()))
    lv_wrap = db(rms(x[:k])) - db(rms(x[-k:]))
    lv_bar8 = db(rms(x[q:q + k])) - db(rms(x[q - k:q]))
    return click, lv_wrap - lv_bar8


def bands(x):
    m = x.mean(1)
    f, p = signal.welch(m, SR, nperseg=8192)
    tot = p[(f >= 20) & (f < 16000)].sum()
    return {n: float(p[(f >= lo) & (f < hi)].sum() / tot) for n, lo, hi in BANDS}


def spectrogram_png(x, path, title=""):
    from PIL import Image, ImageDraw
    m = x.mean(1)
    f, t, s = signal.spectrogram(m, SR, nperseg=4096, noverlap=4096 - 1024)
    s = 10 * np.log10(s + 1e-12)
    W, H = 1400, 500
    fq = np.geomspace(30, 16000, H)
    rows = np.array([np.interp(fq, f, s[:, i]) for i in range(s.shape[1])]).T  # H x T
    cols = np.linspace(0, rows.shape[1] - 1, W).astype(int)
    img = rows[::-1][:, cols]
    hi = np.percentile(img, 99.9)
    img = np.clip((img - (hi - 90)) / 90, 0, 1) ** 1.8
    # a dark-to-warm ramp
    r = np.clip(img * 2.2, 0, 1)
    g = np.clip(img * 2.2 - 0.8, 0, 1)
    b = np.clip(0.35 * img + np.clip(img * 2.2 - 1.6, 0, 1), 0, 1)
    rgb = (np.stack([r, g, b], 2) * 255).astype(np.uint8)
    im = Image.fromarray(rgb)
    dr = ImageDraw.Draw(im)
    for hz in (50, 100, 250, 500, 1000, 2000, 4000, 8000):
        y = H - 1 - int(np.searchsorted(fq, hz))
        dr.line([(0, y), (12, y)], fill=(200, 200, 200))
        dr.text((15, y - 6), f"{hz}", fill=(200, 200, 200))
    dr.text((W - 400, 6), title, fill=(230, 230, 230))
    im.save(path)


# ------------------------------------------------------------------ timing

def attack_times(x, band, centers, win_ms=(-25, 70), frac=0.5):
    """For each expected hit, the time (s, relative to it) the band envelope first crosses `frac` of
    its peak inside the window. Returns the array (NaN where there's nothing)."""
    m = x.mean(1) if x.ndim == 2 else x
    lo, hi = band
    y = signal.sosfilt(signal.butter(4, [lo, hi] if lo else hi, "bandpass" if lo else "lowpass", fs=SR, output="sos"), m)
    env = np.abs(signal.hilbert(y))
    env = signal.sosfiltfilt(signal.butter(2, 400, fs=SR, output="sos"), env)
    out = []
    w0, w1 = int(win_ms[0] / 1000 * SR), int(win_ms[1] / 1000 * SR)
    for c in centers:
        a, b = c + w0, c + w1
        if a < 0 or b > len(env):
            out.append(np.nan)
            continue
        seg = env[a:b]
        pk = seg.max()
        if pk < 1e-4:
            out.append(np.nan)
            continue
        i = int(np.argmax(seg >= frac * pk))
        out.append((a + i - c) / SR)
    return np.array(out)


def synth_kick_ref():
    import synth as sy
    n = SR
    x = np.zeros(n)
    k = sy.kick(2, tune=50, length=0.35, drive=1.8)
    x[int(0.2 * SR): int(0.2 * SR) + len(k)] = k
    return float(attack_times(x, (0, 150), [int(0.2 * SR)])[0])


_CAL = {}


def onset_lag(x, n, bpm, calibrate=True):
    """Median signed offset (ms) of strong onsets from the nearest 16th of the grid, less the
    detector's own bias (measured on numpy plucks placed exactly on the same grid)."""
    if calibrate and n not in _CAL:
        import synth as sy
        ref = np.zeros((n, 2))
        s16 = n / (BARS * 16)
        for i in range(0, BARS * 16, 3):
            t = int(i * s16)
            p = sy.pluck(60 + i % 12, length=0.1)
            ref[t:t + len(p)] += p[:, None]
        _CAL[n] = onset_lag(ref, n, bpm, False)[0]
    bias = _CAL.get(n, 0.0) if calibrate else 0.0
    m = x.mean(1)
    hop = 64
    S = np.abs(signal.stft(m, SR, nperseg=1024, noverlap=1024 - hop)[2])
    flux = np.maximum(0, np.diff(np.log1p(100 * S), axis=1)).sum(0)
    flux = flux / (flux.max() + 1e-9)
    pk, _ = signal.find_peaks(flux, height=0.25, distance=int(0.06 * SR / hop))
    t = pk * hop  # samples (stft frame centres line up with the frame start + nperseg/2 ... close enough)
    s16 = n / (BARS * 16)
    off = (t - np.round(t / s16) * s16) / SR * 1000
    off = off[np.abs(off) < s16 / SR * 1000 * 0.45]
    return (float(np.median(off)) - bias) if len(off) else float("nan"), len(off)


def kit_lags(path, bpm):
    x = np.load(path)
    n = len(x)
    spb = n / (BARS * 4)
    downbeats = [int(round(i * 4 * spb)) for i in range(BARS)]  # (every kick pattern has one there)
    ref = synth_kick_ref()
    k = attack_times(x, (0, 150), downbeats)
    eighths = [int(round(i * spb / 2)) for i in range(BARS * 8)]
    h = attack_times(x, (7000, 14000), eighths)
    k = k[~np.isnan(k)]
    h = h[~np.isnan(h)]
    m = x.mean(1)
    f, p = signal.welch(m, SR, nperseg=8192)
    hi_db = 10 * np.log10(p[f >= 3000].sum() + 1e-20) - 10 * np.log10(p[f < 150].sum() + 1e-20)
    return {"kick_ms": float(np.median(k) - ref) * 1000 if len(k) else None, "kick_n": int(len(k)),
            "kick_after_roll_ms": float(np.median(k) - ref) * 1000 - MUSE_LAG_MS if len(k) else None,
            "hat_ms": float(np.median(h)) * 1000 if len(h) else None,
            "above_3k_vs_kick_db": round(float(hi_db), 1)}  # (the Muse kit's hats render all but silent)


# ------------------------------------------------------------------ main

def stems_of(dirp):
    st = {k: load(os.path.join(dirp, f"run_{k}.ogg")) for k in ORDER}
    n = min(len(v) for v in st.values())
    return {k: v[:n] for k, v in st.items()}


def gear_mixes(st):
    return [sum(st[k] * LAYERS[g][i] for i, k in enumerate(ORDER)) for g in range(4)]


def analyse_set(name, dirp, ref=None, png_dir=None, preview=None):
    st = stems_of(dirp)
    mixes = gear_mixes(st)
    rep = {"name": name, "loop_s": round(len(st["still"]) / SR, 3), "gears": [], "stems": {}, "seams": {}}
    lengths = {k: len(soundfile.info(os.path.join(dirp, f"run_{k}.ogg")).frames * [0]) for k in ORDER}
    rep["stem_lengths_equal"] = len(set(lengths.values())) == 1
    for gi, mx in enumerate(mixes):
        r = {"gear": GEARS[gi], "peak_dbfs": round(db(np.abs(mx).max()), 2), "rms_dbfs": round(db(active_rms(mx)), 2)}
        if ref:
            r["vs_liquid_db"] = round(r["rms_dbfs"] - ref["gears"][gi]["rms_dbfs"], 2)
        r["bands"] = {k: round(v, 3) for k, v in bands(mx).items()}
        rep["gears"].append(r)
    for k in ORDER:
        rep["stems"][k] = {"rms_dbfs": round(db(active_rms(st[k])), 2), "peak_dbfs": round(db(np.abs(st[k]).max()), 2)}
        j, lv = seam(st[k])
        rep["seams"][k] = {"click_ratio": round(j, 2), "level_jump_db": round(lv, 2)}
    j, lv = seam(mixes[3])
    rep["seams"]["redline_mix"] = {"click_ratio": round(j, 2), "level_jump_db": round(lv, 2)}
    # the groove as heard (decoded drift stem: the Muse kick rolled plus the synth kick, synth hats):
    # the kick at each downbeat and the hats on the off-beat 8ths, against the grid
    n = len(st["drift"])
    spb = n / (BARS * 4)
    k = attack_times(st["still"] + st["drift"], (0, 150), [int(round(i * 4 * spb)) for i in range(BARS)])
    h = attack_times(st["drift"] + st["still"], (6000, 14000), [int(round(i * spb / 2)) for i in range(1, BARS * 8, 2)])
    k, h = k[~np.isnan(k)], h[~np.isnan(h)]
    rep["groove"] = {"kick_ms": round((float(np.median(k)) - synth_kick_ref()) * 1000, 1) if len(k) else None,
                     "kick_spread_ms": round(float(np.percentile(k, 90) - np.percentile(k, 10)) * 1000, 1) if len(k) else None,
                     "hat_ms": round(float(np.median(h)) * 1000, 1) if len(h) else None}
    menus = glob.glob(os.path.join(dirp, "menu_*.ogg"))
    if menus:
        mn = load(menus[0])
        j, lv = seam(mn)
        rep["menu"] = {"file": os.path.basename(menus[0]), "peak_dbfs": round(db(np.abs(mn).max()), 2),
                       "rms_dbfs": round(db(active_rms(mn)), 2), "click_ratio": round(j, 2), "level_jump_db": round(lv, 2)}
    if preview and os.path.exists(preview):
        pv = load(preview)
        rep["preview"] = {"file": preview, "seconds": round(len(pv) / SR, 1), "peak_dbfs": round(db(np.abs(pv).max()), 2)}
        if png_dir:
            os.makedirs(png_dir, exist_ok=True)
            png = os.path.join(png_dir, os.path.basename(preview).replace(".ogg", ".png"))
            spectrogram_png(pv, png, f"{os.path.basename(preview)}  (Still / Drift / Rush / Redline)")
            rep["preview"]["spectrogram"] = png
    return rep


def preview_for(dirp, name):
    base, _, var = name.partition("-")
    cands = [os.path.join(dirp, f"{name}_preview.ogg"), os.path.join(dirp, f"{base}_preview_{var.upper()}.ogg")]
    return next((c for c in cands if os.path.exists(c)), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join(ROOT, "qa", "out", "music_drafts"))
    ap.add_argument("--only", default="")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    ref = analyse_set("liquid (installed)", os.path.join(ROOT, "assets", "music", "liquid"))
    out = {"liquid": ref, "sets": [], "renders": {}}
    names = [n for n in a.only.split(",") if n] or sorted(
        os.path.basename(p) for p in glob.glob(os.path.join(a.dir, "*")) if os.path.exists(os.path.join(p, "run_still.ogg")))
    for name in names:
        dirp = os.path.join(a.dir, name)
        out["sets"].append(analyse_set(name, dirp, ref, os.path.join(a.dir, "spectrograms"), preview_for(a.dir, name)))
    for p in sorted(glob.glob(os.path.join(a.dir, "_work", "*.npy"))):
        tag = os.path.basename(p)[:-4]
        base = tag.split("_")[0]
        if base not in BPM or (names and not any(n.split("-")[0] == base for n in names)):
            continue
        x = np.load(p)
        if tag.endswith("_kit") or tag.endswith("_kit2"):
            out["renders"][tag] = kit_lags(p, BPM[base])
        else:
            lag, cnt = onset_lag(x, len(x), BPM[base])
            out["renders"][tag] = {"onset_lag_ms": round(lag, 1), "onsets": cnt}
    print(json.dumps(out, indent=1))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
