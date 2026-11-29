"""Content-hashed, parallel MuseScore renders for the music drafts (2026-11-25, owner: "speed up music
making").

Cache: every rendered part (Muse Sounds or MS Basic) is stored as <cache>/<kind>_<key>.npy, where key
is a SHA-256 of what decides the audio: the part's MusicXML as rendered (its notes, velocities,
articulations, instrument sound and program, tempo, swing, key, two passes + tail), the instrument fix
(Muse) or GM program, the sound profile, the loop length it is sliced to, the seam crossfade, the
MuseScore version and PIPELINE (bump it when this module's render or slice code changes). Not the
part's tag: edit one part and only that part renders again, and a stale render can't be picked up.
The render lag (drafts.py MUSE_LAG_*, drafts_more.LAG) and every effect after it are applied to the
cached raw loop each time, so they're deliberately not in the key: changing a lag costs no render.

Parallel: render_jobs() runs up to MAX_WORKERS mscore jobs at once (default 4: the machine has 10
cores and the owner may be playing). Each mscore launch is spaced STAGGER s from the last, because
MuseScore names its log by the second; each job then finds its own log by its own file names and
checks it (Muse Sounds: a MuseSampler track; MS Basic: the soundfont, no MuseSampler), and the period
check must pass. A failed job halves the workers and is tried again; at one worker a failure stops.
The SIGABRT retry (MuseScore 4.7's CLI aborts at random) is kept on every mscore call.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

import build

SR = 44100
PIPELINE = "2"  # 2: instrumentId guard (renders before it may be Muse Choir: never reuse them)
MAX_WORKERS = 6
STAGGER = 1.1  # s between mscore launches (log names are per second)
MUSE_KEY_FIFTHS = -1  # (as build_concrete.render_muse wrote them; cosmetic)
GM_KEY_FIFTHS = -3

_launch = threading.Lock()
_last = [0.0]


def mscore_version() -> str:
    try:
        out = subprocess.run(["defaults", "read", "/Applications/MuseScore 4.app/Contents/Info.plist",
                              "CFBundleShortVersionString"], capture_output=True, text=True)
        return out.stdout.strip() or "?"
    except OSError:
        return "?"


_VERSION = [None]


def _version() -> str:
    if _VERSION[0] is None:
        _VERSION[0] = mscore_version()
    return _VERSION[0]


class GuardError(RuntimeError):
    """The imported score isn't the instrument asked for (a choir voice, or another sound): no retry."""


class Job:
    """One part to render. kind: "muse" (fix: the Muse Sounds instrument id, or None) or "gm"
    (program: 0-based GM program on MS Basic)."""

    def __init__(self, tag, kind, part, bars, bpm, n, fix=None, program=None, cache_dir=""):
        # (a Muse part must import as exactly its instrument-sound; the drum set as the drum group)
        self.expect = part.sound if kind == "muse" else None
        from mxl import write_score
        import tempfile
        self.tag, self.kind, self.bars, self.bpm, self.n = tag, kind, bars, bpm, n
        self.fix, self.program = fix, program
        self.profile = "MuseSounds" if kind == "muse" else "MuseScore Basic"
        fd, tmp = tempfile.mkstemp(suffix=".musicxml")
        os.close(fd)
        write_score(tmp, "bezel", [part], bars, bpm, key_fifths=MUSE_KEY_FIFTHS if kind == "muse" else GM_KEY_FIFTHS)
        self.xml = open(tmp).read()
        os.remove(tmp)
        h = hashlib.sha256(json.dumps({
            "xml": self.xml, "kind": kind, "fix": fix, "program": program, "profile": self.profile,
            "bars": bars, "bpm": bpm, "n": n, "xfade": build.XFADE, "mscore": _version(), "pipeline": PIPELINE,
        }, sort_keys=True).encode()).hexdigest()
        self.key = h[:24]
        self.path = os.path.join(cache_dir, f"{kind}_{self.key}.npy")

    def cached(self) -> bool:
        return os.path.exists(self.path)

    def load(self) -> np.ndarray:
        return np.load(self.path)


def _mscore(args, out, tries=10):
    """build.mscore with launches spaced STAGGER apart (each launch, retries too)."""
    for i in range(tries):
        if os.path.exists(out):
            os.remove(out)
        with _launch:
            wait = _last[0] + STAGGER - time.time()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        r = subprocess.run([build.MSCORE] + args, capture_output=True)
        if r.returncode == 0 and os.path.exists(out):
            return
        print(f"    mscore exit {r.returncode}, retry {i + 1}", flush=True)
        time.sleep(1)
    raise RuntimeError(f"mscore failed {tries} times: {args}")


def _own_log(t0: float, name: str) -> str:
    for p in sorted(glob.glob(os.path.join(build.LOGS, "*.log")), key=os.path.getmtime, reverse=True):
        if os.path.getmtime(p) < t0 - 2:
            break
        txt = open(p, errors="replace").read()
        if name in txt:
            return txt
    return ""


def _slice(x, n, tag, gm):
    try:
        loop, pre, _ok = build.slice_loop(x, n, tag)
    except SystemExit as e:
        # FluidSynth (MS Basic) puts events on 32-sample blocks: pass two can sit up to a block off
        m = re.search(r"offset by (-?\d+) samples", str(e))
        if not gm or not m or abs(int(m.group(1))) > 64:
            raise RuntimeError(str(e)) from None
        print(f"    {tag}: pass two {m.group(1)} samples off (FluidSynth block jitter), kept", flush=True)
        loop, pre = x[n: 2 * n].copy(), x[n - build.XFADE: n].copy()
    return build.seam(loop, pre)


def run_job(job: Job, work: str) -> float:
    """Render one job into its cache file; returns the seconds it took."""
    from scipy.io import wavfile
    t_start = time.time()
    if build.free_gb() < 10:
        raise RuntimeError(f"free disk {build.free_gb():.2f} GB; stopping")
    jd = os.path.join(work, "jobs", job.key)
    os.makedirs(jd, exist_ok=True)
    xml, mscx, wav = (os.path.join(jd, job.key + e) for e in (".musicxml", ".mscx", ".wav"))
    with open(xml, "w") as f:
        f.write(job.xml)
    _mscore(["-o", mscx, xml], mscx)
    try:
        ids = build.check_instruments(mscx, job.expect)
    except SystemExit as e:
        raise GuardError(str(e)) from None
    with open(job.path[:-4] + ".instrument", "w") as f:  # (the instrumentId it rendered as, for reports)
        f.write(",".join(sorted(set(ids))))
    if job.kind == "muse":
        build.patch_mscx(mscx, 0)
    sc = open(mscx).read()
    if job.kind == "muse" and job.fix:
        sc = re.sub(r'<Instrument id="[^"]*">', f'<Instrument id="{job.fix}">', sc, count=1)
    if job.kind == "gm":
        sc, k = re.subn(r'<program value="\d+"/>', f'<program value="{job.program}"/>', sc)
        if k < 1:
            raise RuntimeError(f"{job.tag}: no channel program in the score")
    with open(mscx, "w") as f:
        f.write(sc)
    t0 = time.time()
    _mscore(["-o", wav, "--sound-profile", job.profile, mscx], wav)
    log = _own_log(t0, job.key + ".wav")
    if not log:
        raise RuntimeError(f"{job.tag}: no MuseScore log names {job.key}.wav")
    if job.kind == "muse" and "MuseSamplerWrapper::addTrack" not in log:
        raise RuntimeError(f"{job.tag}: MuseScore did not load a Muse Sounds track")
    if job.kind == "gm" and ("MuseSamplerWrapper::addTrack" in log or "MS Basic.sf3" not in log):
        raise RuntimeError(f"{job.tag}: MuseScore did not render on MS Basic")
    sr, x = wavfile.read(wav)
    if sr != SR:
        raise RuntimeError(f"{job.tag}: {sr} Hz")
    x = x.astype(np.float32)
    if np.abs(x).max() > 2:
        x /= 32768.0
    if np.sqrt((x ** 2).mean()) < 1e-5:
        raise RuntimeError(f"{job.tag}: silent render")
    loop = _slice(x, job.n, job.tag, job.kind == "gm")
    tmp = job.path + f".{os.getpid()}.{threading.get_ident()}.tmp.npy"
    np.save(tmp, loop)
    os.replace(tmp, job.path)
    shutil.rmtree(jd, ignore_errors=True)
    return time.time() - t_start


def render_jobs(jobs, work: str, workers: int = 4) -> dict:
    """Render every job not already cached (each key once), `workers` at a time; returns
    {"rendered": [(tag, kind, seconds)], "wall": seconds, "workers": the count it ended on}."""
    os.makedirs(work, exist_ok=True)
    todo, seen = [], set()
    for j in jobs:
        if j.key in seen or j.cached():
            continue
        seen.add(j.key)
        os.makedirs(os.path.dirname(j.path), exist_ok=True)
        todo.append(j)
    w = max(1, min(workers, MAX_WORKERS))
    done = []
    t0 = time.time()
    while todo:
        print(f"  rendering {len(todo)} part(s), {w} at a time", flush=True)
        failed = []
        errors = {}
        with ThreadPoolExecutor(w) as ex:
            futs = {ex.submit(run_job, j, work): j for j in todo}
            for f in as_completed(futs):
                j = futs[f]
                try:
                    secs = f.result()
                    done.append((j.tag, j.kind, round(secs, 1)))
                    print(f"    {j.tag} ({j.kind}) {secs:.1f} s", flush=True)
                except (Exception, SystemExit) as e:  # noqa: BLE001 (build raises SystemExit)
                    print(f"    {j.tag} FAILED: {e}", flush=True)
                    errors[j.key] = e
                    failed.append(j)
        guarded = [j for j in failed if isinstance(errors.get(j.key), GuardError)]
        if guarded:
            raise SystemExit(f"wrong instrument on import (no retry): {[j.tag for j in guarded]}")
        if failed:
            if w == 1:
                raise SystemExit(f"{len(failed)} part(s) failed with one worker: {[j.tag for j in failed]}")
            w = max(1, w // 2)
            print(f"  backing off to {w} worker(s)", flush=True)
        todo = failed
    return {"rendered": done, "wall": round(time.time() - t0, 1), "workers": w}
