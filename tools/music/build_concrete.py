"""Render Bezel's concrete-city soundtrack (tools/music/concrete.py) to loopable .ogg stems.

    python3 -I tools/music/build_concrete.py [--work DIR] [--keep] [--only menu|run] [--preview DIR]

Muse parts go through the same MuseScore path as build.py (MusicXML written twice + 2 bars of
tail, Muse Sounds render, the log checked for a MuseSampler track, pass two kept and period-checked,
a 30 ms seam crossfade), with an instrument-id override where the MusicXML import picks a template
Muse has no match for (the electric piano imports as "electric-piano"; we want the Wurlitzer).
Synth parts (tools/music/synth.py) are periodic by construction and sample-exact. Each part is
level-set by its active RMS, the room is added circularly, stems are high-passed at 30 Hz, and one
gain per piece matches the bebop set's loudness (so the Music slider means the same for both).
Writes assets/music/concrete/*.ogg; it never touches the noir files in assets/music/.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
import time

import numpy as np
import scipy.io.wavfile as wavfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build  # noqa: E402
import concrete  # noqa: E402
import synth as sy  # noqa: E402
from mxl import write_score  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "assets", "music", "concrete")
NOIR = os.path.join(ROOT, "assets", "music")
SR = build.SR
KEY_FIFTHS = -1  # D minor


def write_ogg(x: np.ndarray, path: str) -> None:
    """build.write_ogg in 64k-frame chunks: libsndfile's Vorbis encoder segfaults on one big write."""
    import soundfile
    x = np.clip(x, -1, 1).astype(np.float32)
    with soundfile.SoundFile(path, "w", SR, 2, format="OGG", subtype="VORBIS", compression_level=0.5) as f:
        for i in range(0, len(x), 65536):
            f.write(x[i:i + 65536])


def render_muse(work: str, tag: str, part, bars: int, bpm: float, fix: str | None) -> np.ndarray:
    xml = os.path.join(work, tag + ".musicxml")
    mscx = os.path.join(work, tag + ".mscx")
    wav = os.path.join(work, tag + ".wav")
    write_score(xml, tag, [part], bars, bpm, key_fifths=KEY_FIFTHS)
    build.mscore(["-o", mscx, xml], mscx)
    build.check_instruments(mscx, None if part.drums else part.sound)
    build.patch_mscx(mscx, 0)
    if fix:
        s = open(mscx).read()
        s = re.sub(r'<Instrument id="[^"]*">', f'<Instrument id="{fix}">', s, count=1)
        open(mscx, "w").write(s)
    t0 = time.time()
    build.mscore(["-o", wav, "--sound-profile", "MuseSounds", mscx], wav)
    log = build.newest_log_after(t0)
    txt = open(log, errors="replace").read() if log else ""
    if "MuseSamplerWrapper::addTrack" not in txt:
        raise SystemExit(f"{tag}: MuseScore did not load a Muse Sounds track (log {log})")
    sr, x = wavfile.read(wav)
    os.remove(wav)
    os.remove(xml)
    assert sr == SR, sr
    return x.astype(np.float32)


def build_piece(work: str, name: str, spec: dict) -> dict[str, np.ndarray]:
    g: concrete.Grid = spec["grid"]
    N = g.n
    bars = spec["bars"] * concrete.REPS + 2
    ir = concrete.ir()
    stems = {}
    exact = 0
    for stem, parts in spec["stems"].items():
        acc = np.zeros((N, 2), np.float32)
        for entry in parts:
            kind, pname = entry[0], entry[1]
            tag = f"{name}_{stem}_{pname}"
            cache = os.path.join(work, tag + ".npy")
            if kind == "muse":
                _, _, part, level, fix, wet = entry
                if os.path.exists(cache):
                    loop = np.load(cache)
                else:
                    if build.free_gb() < build.MIN_FREE_GB:
                        raise SystemExit(f"free disk {build.free_gb():.2f} GB; stopping")
                    print(f"  render {tag} ({len(part.notes)} notes)", flush=True)
                    x = render_muse(work, tag, part, bars, spec["bpm"], fix)
                    loop, pre, ok = build.slice_loop(x, N, tag)
                    exact += ok
                    loop = build.seam(loop, pre)
                    np.save(cache, loop)
                if wet:
                    loop = sy.reverb(loop, wet, ir)
            else:
                _, _, fn, level = entry
                if os.path.exists(cache):
                    loop = np.load(cache)
                else:
                    print(f"  synth {tag}", flush=True)
                    loop = np.asarray(fn(g), np.float32)
                    assert loop.shape == (N, 2), loop.shape
                    np.save(cache, loop)
                exact += 1
            r = build.active_rms(loop)
            gain = (0.1 * level / r) if r > 0 else 0.0
            print(f"    {tag}: active rms {r:.4f} -> gain {gain:.2f}, peak {np.abs(loop).max() * gain:.3f}")
            acc += loop * gain
        stems[stem] = sy.circ_hp(acc, 30.0)
    if not exact:
        raise SystemExit(f"{name}: nothing confirmed the loop period")
    return stems


def noir_rms(paths: list[str]) -> float:
    return build.active_rms(sum(build.decode(p) for p in paths))


def finish(stems: dict[str, np.ndarray], ref_rms: float) -> float:
    full = sum(stems.values())
    g = ref_rms / max(1e-9, build.active_rms(full))
    peak = np.abs(full).max() * g
    if peak > 0.95:
        g *= 0.95 / peak
    print(f"  piece gain {g:.3f} (full-mix peak {np.abs(full).max() * g:.3f}, rms target {ref_rms:.4f})")
    return g


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None)
    ap.add_argument("--only", choices=["menu", "run"], default=None)
    ap.add_argument("--keep", action="store_true", help="keep the work dir (part cache) afterwards")
    ap.add_argument("--preview", default=None, help="also write gear preview mixes (ogg) here")
    a = ap.parse_args()
    work = a.work or tempfile.mkdtemp(prefix="bezel_concrete_")
    os.makedirs(work, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    print(f"work dir {work}, free {build.free_gb():.2f} GB")

    if a.only in (None, "menu"):
        spec = concrete.menu_spec()
        st = build_piece(work, "menu", spec)
        g = finish(st, noir_rms([os.path.join(NOIR, "menu_night_shift.ogg")]))
        p = os.path.join(OUT, "menu_low_rent.ogg")
        write_ogg(st["menu"] * g, p)
        build.check_oggs([p], spec["grid"].n)
        if a.preview:
            os.makedirs(a.preview, exist_ok=True)
            shutil.copy(p, os.path.join(a.preview, "concrete_menu_low_rent.ogg"))

    if a.only in (None, "run"):
        spec = concrete.run_spec()
        st = build_piece(work, "run", spec)
        order = ["still", "drift", "rush", "redline"]
        g = finish(st, noir_rms([os.path.join(NOIR, f"run_{k}.ogg") for k in order]))
        paths = []
        for k in order:
            p = os.path.join(OUT, f"run_{k}.ogg")
            write_ogg(st[k] * g, p)
            paths.append(p)
        build.check_oggs(paths, spec["grid"].n)
        if a.preview:
            os.makedirs(a.preview, exist_ok=True)
            for i, k in enumerate(order):
                mix = sum(st[o] for o in order[: i + 1]) * g
                # a preview plays the loop twice, so the seam can be heard
                write_ogg(np.concatenate([mix, mix]), os.path.join(a.preview, f"concrete_run_{i}_{k}.ogg"))
                del mix
    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    print(f"done, free {build.free_gb():.2f} GB")


if __name__ == "__main__":
    main()
