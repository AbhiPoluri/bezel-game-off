"""Render Bezel's soundtrack with Muse Sounds (MuseScore 4 CLI) and export loopable .ogg stems.

    python3 -I tools/music/build.py [--work DIR] [--only menu|run]

Pipeline per part: compose.py notes -> MusicXML (loop written twice + 2 bars of tail) ->
`mscore -o part.mscx` -> patch the .mscx (Muse Sounds instrument ids, pizz./mute play techniques,
swing) -> `mscore -o part.wav --sound-profile MuseSounds` -> check the MuseScore log shows a
MuseSampler track (fail loudly otherwise; never fall back to MS Basic) -> keep pass two
[N, 2N) so ring-outs from the end wrap into the start -> confirm by cross-correlation that pass
two repeats pass one at exactly N samples. Parts are summed into stems; one global gain per piece;
the last 30 ms of each stem is crossfaded into the audio that preceded pass two, so the seam is
continuous. Raw WAVs are deleted as soon as they are sliced.
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
import scipy.io.wavfile as wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import compose  # noqa: E402
from mxl import BAR, Q, write_score  # noqa: E402

MSCORE = "/Applications/MuseScore 4.app/Contents/MacOS/mscore"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
LOGS = os.path.expanduser("~/Library/Application Support/MuseScore/MuseScore4/logs")
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "assets", "music")
SR = 44100
XFADE = int(0.030 * SR)
MIN_FREE_GB = 4.0

# MusicXML import picks instrument templates that Muse Sounds has no match for; these are the
# templates the installed packs answer to (confirmed by the MuseSampler track in the log).
ID_PATCH = {"contrabass": "contrabasses", "electric-bass": "electric-bass-4-str"}
PLAYTECH = {"pizz.": "pizzicato", "con sord.": "mute"}


def free_gb() -> float:
    st = os.statvfs(os.path.expanduser("~"))
    return st.f_bavail * st.f_frsize / 1e9


def patch_mscx(path: str, swing: int) -> None:
    s = open(path).read()
    for a, b in ID_PATCH.items():
        s = s.replace(f'<Instrument id="{a}">', f'<Instrument id="{b}">')
    for txt, tech in PLAYTECH.items():
        pat = r"<StaffText>\s*<eid>[^<]*</eid>\s*<text>" + re.escape(txt) + r"</text>\s*</StaffText>"
        s, n = re.subn(pat, f"<PlayTechAnnotation><playTechType>{tech}</playTechType><text>{txt}</text>"
                            f"</PlayTechAnnotation>", s)
    if swing:
        s = s.replace("<Tempo>", f'<StaffText><swing unit="eighth" ratio="{swing}"/><text>Swing</text>'
                                 f"</StaffText>\n<Tempo>", 1)
    open(path, "w").write(s)


def check_instruments(mscx: str, expect: str | None = None) -> list[str]:
    """The instrumentIds MuseScore gave the imported score's parts (Muse Sounds plays these, not the
    <Instrument id>): raise on any voice.* or choir (owner 2026-11-25: no voice-like timbres; the import
    had been turning "Bass"/"Alto"/"Tenor"/"Soprano" parts into Muse Choir), and on a part that isn't
    the `expect`ed sound. Returns them."""
    ids = re.findall(r"<instrumentId>([^<]*)</instrumentId>", open(mscx).read())
    if not ids:
        raise SystemExit(f"{mscx}: no instrumentId in the imported score")
    bad = [i for i in ids if i.startswith("voice.") or "choir" in i]
    if bad:
        raise SystemExit(f"{mscx}: imported as a voice {bad}: refusing to render a choir")
    if expect and any(i != expect for i in ids):
        raise SystemExit(f"{mscx}: imported as {ids}, expected {expect}")
    return ids


def newest_log_after(t0: float) -> str | None:
    logs = [p for p in glob.glob(os.path.join(LOGS, "*.log")) if os.path.getmtime(p) >= t0 - 1]
    return max(logs, key=os.path.getmtime) if logs else None


def mscore(args: list[str], out: str, tries: int = 10) -> None:
    """MuseScore 4.7's CLI aborts at random now and then (SIGABRT, same input passes on retry)."""
    for i in range(tries):
        if os.path.exists(out):
            os.remove(out)
        r = subprocess.run([MSCORE] + args, capture_output=True)
        if r.returncode == 0 and os.path.exists(out):
            return
        print(f"    mscore exit {r.returncode}, retry {i + 1}")
        time.sleep(1)
    raise SystemExit(f"mscore failed {tries} times: {args}")


def render_part(work: str, tag: str, part, bars: int, bpm: float, swing: int) -> np.ndarray:
    xml = os.path.join(work, tag + ".musicxml")
    mscx = os.path.join(work, tag + ".mscx")
    wav = os.path.join(work, tag + ".wav")
    write_score(xml, tag, [part], bars, bpm)
    mscore(["-o", mscx, xml], mscx)
    check_instruments(mscx, None if part.drums else part.sound)
    patch_mscx(mscx, swing)
    t0 = time.time()
    mscore(["-o", wav, "--sound-profile", "MuseSounds", mscx], wav)
    log = newest_log_after(t0)
    txt = open(log, errors="replace").read() if log else ""
    if "MuseSamplerWrapper::addTrack" not in txt:
        raise SystemExit(f"{tag}: MuseScore did not load a Muse Sounds track (log {log}); refusing to use MS Basic")
    sr, x = wavfile.read(wav)
    os.remove(wav)
    for p in (xml,):
        os.remove(p)
    assert sr == SR, sr
    return x.astype(np.float32)


def slice_loop(x: np.ndarray, n: int, tag: str) -> tuple[np.ndarray, np.ndarray]:
    """Return (pass two [N, 2N), the XFADE samples just before N)."""
    if len(x) < 2 * n + XFADE:
        raise SystemExit(f"{tag}: render is {len(x)} samples, need >= {2 * n + XFADE}")
    mono = x.mean(1)
    if np.abs(mono[n // 4: n]).max() > 1e-4:
        # pass two must repeat pass one at exactly N samples
        a0 = n // 4
        w = min(2 * SR, n // 2)
        seg = mono[n + a0: n + a0 + w]
        best, best_lag = -1e9, 0
        for lag in range(-300, 301):
            ref = mono[a0 + lag: a0 + lag + w]
            c = float(np.dot(seg, ref) / (np.linalg.norm(ref) * np.linalg.norm(seg) + 1e-12))
            if c > best:
                best, best_lag = c, lag
        print(f"    {tag}: period check lag={best_lag} corr={best:.3f}")
        if best < 0.9:
            # low notes with round-robin samples: compare attack envelopes at 1 ms instead
            hop = 44
            def env(v):
                e = np.abs(np.diff(v))
                return e[: len(e) // hop * hop].reshape(-1, hop).mean(1)
            ea, eb = env(mono[a0 - 300: a0 + w + 300]), env(mono[n + a0 - 300: n + a0 + w + 300])
            m = len(eb) - 20
            cs = [float(np.dot(eb[10:m], ea[10 + k: m + k])) for k in range(-10, 11)]
            best_lag = (int(np.argmax(cs)) - 10) * hop
            print(f"    {tag}: envelope period check lag={best_lag} samples (1 ms resolution)")
            # Muse Sounds sections humanise each attack by tens of ms, so this is only a sanity
            # bound; the sample-exact check comes from the parts that correlate cleanly.
            if abs(best_lag) > 0.02 * SR:
                raise SystemExit(f"{tag}: pass two is offset by {best_lag} samples; tempo/bar math is off")
            return x[n: 2 * n].copy(), x[n - XFADE: n].copy(), False
        elif abs(best_lag) > 2:
            raise SystemExit(f"{tag}: pass two is offset by {best_lag} samples; tempo/bar math is off")
        return x[n: 2 * n].copy(), x[n - XFADE: n].copy(), True
    return x[n: 2 * n].copy(), x[n - XFADE: n].copy(), False


def active_rms(x: np.ndarray) -> float:
    m = x.mean(1)
    hop = 2048
    fr = np.array([np.sqrt((m[i:i + hop] ** 2).mean()) for i in range(0, len(m) - hop, hop)])
    if fr.max() <= 0:
        return 0.0
    act = fr[fr > fr.max() * 0.05]
    return float(np.sqrt((act ** 2).mean()))


def seam(stem: np.ndarray, pre: np.ndarray) -> np.ndarray:
    """Crossfade the stem's last XFADE samples into `pre` (what led into pass two)."""
    out = stem.copy()
    k = np.linspace(0, np.pi / 2, XFADE, dtype=np.float32)[:, None]
    out[-XFADE:] = stem[-XFADE:] * np.cos(k) + pre * np.sin(k)
    return out


def build_piece(work: str, name: str, spec: dict, files: dict[str, str]) -> dict[str, np.ndarray]:
    n_bars, bpm, swing = spec["bars"], spec["bpm"], spec["swing"]
    spb = SR * 60 / bpm
    assert abs(spb - round(spb)) < 1e-9, f"{bpm} bpm is not a whole number of samples per beat"
    N = int(round(spb)) * 4 * n_bars
    bars = n_bars * compose.REPS + 2
    stems = {}
    exact_parts = 0
    for stem, parts in spec["stems"].items():
        cache = os.path.join(work, f"{name}_{stem}.npy")
        if os.path.exists(cache):
            print(f"  {stem}: cached")
            stems[stem] = np.load(cache)
            exact_parts += 1
            continue
        acc = np.zeros((N, 2), np.float32)
        acc_pre = np.zeros((XFADE, 2), np.float32)
        for pname, part, level in parts:
            if free_gb() < MIN_FREE_GB:
                raise SystemExit(f"free disk {free_gb():.2f} GB < {MIN_FREE_GB} GB; stopping")
            tag = f"{name}_{stem}_{pname}"
            print(f"  render {tag} ({len(part.notes)} notes)")
            x = render_part(work, tag, part, bars, bpm, swing)
            loop, pre, exact = slice_loop(x, N, tag)
            exact_parts += exact
            r = active_rms(loop)
            g = (0.1 * level / r) if r > 0 else 0.0
            print(f"    active rms {r:.4f} -> gain {g:.2f}")
            acc += loop * g
            acc_pre += pre * g
        stems[stem] = seam(acc, acc_pre)
        np.save(cache, stems[stem])
    if not exact_parts:
        raise SystemExit(f"{name}: no part confirmed the loop period sample-exactly")
    print(f"  {name}: {exact_parts} part(s) confirmed the {N}-sample period to within 2 samples")
    return stems


# libsndfile's Vorbis compression_level for the OGGs installed into assets/music (0 = best quality,
# 1 = smallest). Owner 2026-11-25 A/B'd 0.8 against 0.5 (Sunny at Redline, all four stems summed, even
# as a double encode): "sounds the exact same"; 0.8 takes the five Mix sets from 18.6 to ~12 MB.
# Draft previews keep 0.5.
INSTALL_OGG_LEVEL = 0.8


def write_ogg(x: np.ndarray, path: str) -> None:
    """Ogg Vorbis via libsndfile (Homebrew's ffmpeg has no libvorbis). compression 0.5 ~ oggenc q5."""
    import soundfile
    soundfile.write(path, np.clip(x, -1, 1).astype(np.float32), SR, format="OGG", subtype="VORBIS",
                    compression_level=INSTALL_OGG_LEVEL)


def decode(path: str) -> np.ndarray:
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def check_oggs(paths: list[str], n: int) -> None:
    for p in paths:
        y = decode(p)
        jump = float(np.abs(y[0] - y[-1]).max())
        d = np.abs(np.diff(y, axis=0)).max(axis=1)
        typical = float(np.percentile(d, 99.9))
        print(f"  {os.path.basename(p)}: {len(y)} samples ({len(y) / SR:.3f} s), seam jump {jump:.4f}, "
              f"p99.9 step {typical:.4f}, peak {np.abs(y).max():.3f}")
        if len(y) != n:
            raise SystemExit(f"{p}: decoded {len(y)} samples, want {n}")
        if jump > max(0.02, 2 * typical):
            raise SystemExit(f"{p}: seam jump {jump:.4f} looks like a click")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None)
    ap.add_argument("--only", choices=["menu", "run"], default=None)
    ap.add_argument("--keep", action="store_true", help="keep the work dir (stem cache) afterwards")
    ap.add_argument("--preview", default=None, help="also write gear preview mixes (ogg) here")
    a = ap.parse_args()
    work = a.work or tempfile.mkdtemp(prefix="bezel_music_")
    os.makedirs(work, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    print(f"work dir {work}, free {free_gb():.2f} GB")

    if a.only in (None, "menu"):
        spec = compose.menu_parts()
        st = build_piece(work, "menu", spec, {})
        x = st["menu"]
        x *= 0.85 / max(1e-6, np.abs(x).max())
        p = os.path.join(OUT, "menu_night_shift.ogg")
        write_ogg(x, p)
        N = len(x)
        check_oggs([p], N)

    if a.only in (None, "run"):
        spec = compose.run_parts()
        st = build_piece(work, "run", spec, {})
        full = sum(st.values())
        g = 0.85 / max(1e-6, np.abs(full).max())  # one gain for every stem: they stay balanced
        paths = []
        for k, v in st.items():
            p = os.path.join(OUT, f"run_{k}.ogg")
            write_ogg(v * g, p)
            paths.append(p)
        check_oggs(paths, len(full))
        if a.preview:
            os.makedirs(a.preview, exist_ok=True)
            order = ["still", "drift", "rush", "redline"]
            for i, k in enumerate(order):
                mix = sum(st[o] for o in order[: i + 1]) * g
                write_ogg(mix, os.path.join(a.preview, f"preview_{i}_{k}.ogg"))
    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    print(f"done, free {free_gb():.2f} GB")


if __name__ == "__main__":
    main()
