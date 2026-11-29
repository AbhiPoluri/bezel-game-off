#!/usr/bin/env python3
"""Render, mix, encode, analyze telemetry, and visually inspect the Bezel launch trailer.

Runs Godot 4.7.2 Movie Maker on res://scenes/cinematic.tscn (windowed, native 1920x1080, 60 fps)
under /tmp/bezel_godot.lock and /tmp/bezel_capture.lock with 18-frame pre-roll per act (trimmed
cleanly during ffmpeg concat so every shot starts 100% settled at full speed with zero black
frames or shader-warm flashes), mixes the 5 synchronized liquid DnB stems (175 BPM), encodes to
strict TV-range H.264 MP4 (yuv420p, CRF 18), deletes AVIs, computes full quantitative motion/camera/
viewmodel telemetry, extracts 15 fps strips for every shot in 0–33 s + consecutive cut pairs +
16-tile contact sheet (13 shots + 3 kinetic type close-ups), and copies deliverables to
/tmp/claude-501/cinematic/.

Usage:
    python3 -I tools/render_cinematic.py [--acts] [--act N] [--assemble] [--frames-only] [--metrics-only]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parent.parent
GODOT = "/opt/homebrew/bin/godot"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

GODOT_LOCK = "/tmp/bezel_godot.lock"
CAPTURE_LOCK = "/tmp/bezel_capture.lock"
SETTINGS_FILE = "/tmp/bezel_cinematic_settings.cfg"

OUT_DIR = REPO / "qa" / "out" / "cinematic"
TMP_DELIVER_DIR = Path("/tmp/claude-501/cinematic")
AVI_PATH = OUT_DIR / "bezel_launch_trailer.avi"
MP4_PATH = OUT_DIR / "bezel_launch_trailer.mp4"
CONTACT_PATH = OUT_DIR / "contact_sheet.png"
METRICS_PATH = OUT_DIR / "metrics_report.json"

BEAT = 60.0 / 175.0   # 0.34285714 s per beat at 175 BPM
BAR = 4.0 * BEAT      # 1.37142857 s per bar
TOTAL_BARS = 49
TOTAL_SECS = round(TOTAL_BARS * BAR, 4)  # 67.2000 s (4032 frames @ 60 fps)
PREROLL_FRAMES = 18   # 0.30 s pre-roll per act, trimmed cleanly during ffmpeg concat
MIN_FREE_GB = 10.0

# Exact 13-shot table matching docs/cinematic_plan.md & scripts/cinematic/cinematic.gd
# Tuple: (slug, t0, t1, label, sample_frac)
SHOTS = [
    ("01_cold_open",         0.0 * BAR,  3.0 * BAR, "01 Cold Open",          0.50),
    ("02_r1_chase_opening",  3.0 * BAR,  7.0 * BAR, "02 Route1: Chase",      0.34),
    ("03_r1_fp_wallrun",     7.0 * BAR, 10.0 * BAR, "03 Route1: FP WallRun", 0.36),
    ("04_r1_fp_slide_shift",10.0 * BAR, 13.0 * BAR, "04 Route1: Slide/Dial", 0.48),
    ("05_gears_bridge",     13.0 * BAR, 16.0 * BAR, "05 Gears: Bridge Lock", 0.58),
    ("06_gears_speed",      16.0 * BAR, 19.0 * BAR, "06 Gears: Speed/Shift", 0.56),
    ("07_r1_chase_rush",    19.0 * BAR, 24.0 * BAR, "07 Route1: Drift/Rush", 0.25),
    ("08a_dusk_rise",       24.0 * BAR, 28.0 * BAR, "08a Dusk Reveal I",     0.55),
    ("08b_dusk_sweep",      28.0 * BAR, 32.0 * BAR, "08b Dusk Reveal II",    0.55),
    ("09_mode_endless",     32.0 * BAR, 36.0 * BAR, "09 Mode: ENDLESS",      0.32),
    ("10_mode_1v1",         36.0 * BAR, 40.0 * BAR, "10 Mode: 1V1",          0.30),
    ("11_mode_coop",        40.0 * BAR, 44.0 * BAR, "11 Mode: CO-OP",        0.35),
    ("12_logo_end",         44.0 * BAR, 49.0 * BAR, "12 Logo End Card",      0.58),
]

# 9 world-aligned acts (inclusive shot indices) so EVERY world load gets a full 18-frame pre-roll
# before Frame 0 (zero mid-act world loads, zero black frames, zero shader-warm flashes!)
ACTS = [
    (1,  0,  0),  # Act 1: Cold open (city_8148_noir, 4.11 s)
    (2,  1,  3),  # Act 2: route1 continuous (Chase Opening -> FP WallRun -> FP Slide/Dial, 13.71 s)
    (3,  4,  5),  # Act 3: gauntlet Wing 2 continuous (Bridge Lock -> Build Speed/Shift Up, 8.23 s)
    (4,  6,  6),  # Act 4: route1 Drift Catwalk -> Rush Hill Chase (6.86 s)
    (5,  7,  8),  # Act 5: Dusk city reveal (city_8148_noir, 10.97 s)
    (6,  9,  9),  # Act 6: Mode Endless (endless seed 7, 5.49 s)
    (7, 10, 10),  # Act 7: Mode 1v1 (city_8148_gear, 5.49 s)
    (8, 11, 11),  # Act 8: Mode Co-op (city_8148_noir, 5.49 s)
    (9, 12, 12),  # Act 9: Kinetic Logo End Card (pure ink, 6.86 s)
]

# 3 kinetic type close-up crops included in the 4x4 contact sheet
KINETIC_CLOSEUPS = [
    ("Type Close-Up: Shift Dial",   11.0 * BAR + 0.18, (0.28, 0.08, 0.98, 0.92)),
    ("Type Close-Up: Bridge Solid", 14.5 * BAR + 0.16, (0.20, 0.18, 0.80, 0.78)),
    ("Type Close-Up: 1V1 Split",    36.0 * BAR + 0.65, (0.24, 0.50, 0.76, 0.96)),
]

_active_proc: subprocess.Popen | None = None
_held_locks: list[str] = []


def _cleanup_on_signal(signum, _frame) -> None:
    global _active_proc
    if _active_proc is not None and _active_proc.poll() is None:
        try:
            _active_proc.terminate()
            _active_proc.wait(timeout=3)
        except Exception:
            try:
                _active_proc.kill()
            except Exception:
                pass
    for lk in list(reversed(_held_locks)):
        release_lock(lk)
    sys.exit(128 + signum)


signal.signal(signal.SIGTERM, _cleanup_on_signal)
signal.signal(signal.SIGINT, _cleanup_on_signal)


def check_disk(label: str) -> float:
    usage = shutil.disk_usage(REPO)
    free_gb = usage.free / (1024 ** 3)
    print(f"[disk:{label}] {free_gb:.2f} GB free", flush=True)
    if free_gb < MIN_FREE_GB:
        raise RuntimeError(f"Free disk {free_gb:.2f} GB dropped below {MIN_FREE_GB:.1f} GB limit!")
    return free_gb


def acquire_lock(path: str) -> None:
    t0 = time.monotonic()
    last_log = -10.0
    while True:
        try:
            os.mkdir(path)
            _held_locks.append(path)
            return
        except FileExistsError:
            elapsed = time.monotonic() - t0
            if elapsed - last_log >= 9.0:
                print(f"[lock] waiting for {path} ({int(elapsed)}s)...", flush=True)
                last_log = elapsed
            time.sleep(0.15)


def release_lock(path: str) -> None:
    try:
        os.rmdir(path)
    except OSError:
        pass
    if path in _held_locks:
        _held_locks.remove(path)


def _prepare_settings() -> None:
    Path(SETTINGS_FILE).write_text(
        "[video]\n"
        'quality="high"\n'
        "render_scale=1.0\n"
        "fullscreen=false\n"
        "vsync=false\n"
        "weather=false\n"
        "fov=86.0\n"
        "[sound]\n"
        "mute=true\n"
    )


def _prepare_proj_overlay(w: int, h: int) -> Path:
    tmp = Path("/tmp/bezel_cinematic_proj")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for item in REPO.iterdir():
        if item.name in (".git", "override.cfg"):
            continue
        os.symlink(item, tmp / item.name)
    (tmp / "override.cfg").write_text(
        "[display]\n"
        f"window/size/viewport_width={w}\n"
        f"window/size/viewport_height={h}\n"
        "[editor]\n"
        "movie_writer/mjpeg_quality=0.85\n"
    )
    return tmp


def telemetry_path(act_num: int) -> Path:
    return OUT_DIR / f"telemetry_act_{act_num}.jsonl"


def render_segment(out_avi: Path, res: str, from_shot: int, to_shot: int,
                   act_num: int, extra_args: list[str]) -> None:
    global _active_proc
    check_disk(f"pre-render-{out_avi.stem}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if out_avi.exists():
        out_avi.unlink()
    tpath = telemetry_path(act_num)
    if tpath.exists():
        tpath.unlink()

    w_str, h_str = res.lower().split("x")
    w, h = int(w_str), int(h_str)
    _prepare_settings()
    proj_dir = _prepare_proj_overlay(w, h)

    seg_secs = SHOTS[to_shot][2] - SHOTS[from_shot][1]
    max_frames = int(round(seg_secs * 60)) + PREROLL_FRAMES + 45

    cmd = [
        GODOT,
        "--path", str(proj_dir),
        "--audio-driver", "Dummy",
        "--windowed",
        "--resolution", res,
        "--fixed-fps", "60",
        "--disable-vsync",
        "--quit-after", str(max_frames),
        "--write-movie", str(out_avi),
        "res://scenes/cinematic.tscn",
        "--",
        "--cinematic-render",
        f"--from-shot={from_shot}",
        f"--to-shot={to_shot}",
        f"--preroll-frames={PREROLL_FRAMES}",
        f"--telemetry={tpath}",
        f"--settings-file={SETTINGS_FILE}",
        *extra_args,
    ]
    print(f"[godot] acquiring locks for act {act_num} shots {from_shot}..{to_shot} ({seg_secs:.2f}s + {PREROLL_FRAMES}f preroll)...", flush=True)
    acquire_lock(GODOT_LOCK)
    try:
        acquire_lock(CAPTURE_LOCK)
        try:
            print("[godot] running:", " ".join(cmd), flush=True)
            t0 = time.time()
            env = os.environ.copy()
            env["BEZEL_WEATHER"] = "clear"
            _active_proc = subprocess.Popen(cmd, cwd=str(REPO), env=env)
            rc = _active_proc.wait()
            _active_proc = None
            dt = time.time() - t0
            print(f"[godot] exited {rc} in {dt:.1f}s", flush=True)
            if rc != 0:
                raise RuntimeError(f"Godot exited with code {rc}")
        finally:
            release_lock(CAPTURE_LOCK)
    finally:
        release_lock(GODOT_LOCK)
        if proj_dir.exists():
            shutil.rmtree(proj_dir, ignore_errors=True)

    if not out_avi.exists() or out_avi.stat().st_size < 50_000:
        raise RuntimeError(f"Missing or tiny AVI at {out_avi}")
    print(f"[godot] {out_avi.name}: {out_avi.stat().st_size / (1024**2):.1f} MB", flush=True)
    check_disk(f"post-render-{out_avi.stem}")


def probe_video(path: Path) -> dict:
    out = subprocess.check_output([
        FFPROBE, "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration,pix_fmt",
        "-show_entries", "format=duration,size",
        "-of", "json",
        str(path),
    ], text=True)
    return json.loads(out)


def _vol_expr(segments: list[tuple[float, float, float, float]]) -> str:
    expr = "0"
    for t0, t1, v0, v1 in reversed(segments):
        if abs(v0 - v1) < 1e-4:
            val = f"{v0:.4f}"
        else:
            dt = max(t1 - t0, 1e-4)
            val = f"({v0:.4f}+({v1-v0:.4f})*(t-{t0:.4f})/{dt:.4f})"
        expr = f"if(between(t,{t0:.4f},{t1:.4f}),{val},{expr})"
    return expr


def build_audio_filter(duration: float, stem_start_idx: int) -> str:
    b = BAR
    t_b3 = 3.0 * b
    t_b11 = 11.0 * b      # Exact watch bezel twist Still -> Drift!
    t_b17_5 = 17.5 * b    # Exact SHIFT UP Drift -> Rush!
    t_b24 = 24.0 * b
    t_b31 = 31.0 * b
    t_b32 = 32.0 * b
    t_b44 = 44.0 * b
    t_end = duration

    menu_v = _vol_expr([
        (0.0, 0.8, 0.0, 0.85),
        (0.8, t_b3, 0.85, 0.85),
        (t_b3, t_b3 + 1.0, 0.85, 0.0),
        (t_b24, t_b24 + 0.6, 0.0, 0.72),
        (t_b24 + 0.6, t_b31, 0.72, 0.72),
        (t_b31, t_b32, 0.72, 0.0),
        (t_b44, t_b44 + 0.25, 0.0, 0.82),
        (t_b44 + 0.25, max(t_end - 2.0, t_b44 + 0.5), 0.82, 0.82),
        (max(t_end - 2.0, t_b44 + 0.5), t_end, 0.82, 0.0),
    ])
    still_v = _vol_expr([
        (t_b3 - 0.1, t_b3 + 0.45, 0.0, 0.90),
        (t_b3 + 0.45, t_b24, 0.90, 0.90),
        (t_b24, t_b24 + 0.5, 0.90, 0.58),
        (t_b24 + 0.5, t_b31, 0.58, 0.58),
        (t_b31, t_b32, 0.58, 0.92),
        (t_b32, t_b44, 0.92, 0.92),
        (t_b44, t_b44 + 0.22, 0.92, 0.0),
    ])
    drift_v = _vol_expr([
        (t_b11 - 0.04, t_b11 + 0.06, 0.0, 0.96),
        (t_b11 + 0.06, t_b24, 0.96, 0.96),
        (t_b24, t_b24 + 0.45, 0.96, 0.0),
        (t_b31, t_b32, 0.0, 0.94),
        (t_b32, t_b44, 0.94, 0.94),
        (t_b44, t_b44 + 0.18, 0.94, 0.0),
    ])
    rush_v = _vol_expr([
        (t_b17_5 - 0.04, t_b17_5 + 0.12, 0.0, 0.90),
        (t_b17_5 + 0.12, t_b24, 0.90, 0.90),
        (t_b24, t_b24 + 0.5, 0.90, 0.52),
        (t_b24 + 0.5, t_b31, 0.52, 0.52),
        (t_b31, t_b32, 0.52, 0.88),
        (t_b32, t_b44, 0.88, 0.88),
        (t_b44, t_b44 + 0.22, 0.88, 0.0),
    ])
    redline_v = _vol_expr([
        (t_b32 - 0.05, t_b32 + 0.25, 0.0, 0.95),
        (t_b32 + 0.25, t_b44, 0.95, 0.95),
        (t_b44, t_b44 + 0.22, 0.95, 0.0),
    ])

    s = stem_start_idx
    return (
        f"[{s}:a]atrim=0:{duration:.4f},asetpts=PTS-STARTPTS,volume='{menu_v}':eval=frame[a0];"
        f"[{s+1}:a]atrim=0:{duration:.4f},asetpts=PTS-STARTPTS,volume='{still_v}':eval=frame[a1];"
        f"[{s+2}:a]atrim=0:{duration:.4f},asetpts=PTS-STARTPTS,volume='{drift_v}':eval=frame[a2];"
        f"[{s+3}:a]atrim=0:{duration:.4f},asetpts=PTS-STARTPTS,volume='{rush_v}':eval=frame[a3];"
        f"[{s+4}:a]atrim=0:{duration:.4f},asetpts=PTS-STARTPTS,volume='{redline_v}':eval=frame[a4];"
        f"[a0][a1][a2][a3][a4]amix=inputs=5:duration=first:normalize=0,"
        f"volume=1.15,alimiter=limit=0.92:attack=5:release=60[aout]"
    )


def encode_mp4(inputs: list[Path]) -> float:
    total_dur = 0.0
    for p in inputs:
        info = probe_video(p)
        st = info["streams"][0]
        raw_d = float(info["format"].get("duration", 0.0))
        trimmed_d = max(raw_d - PREROLL_FRAMES / 60.0, 0.0)
        total_dur += trimmed_d
        print(f"[encode] input {p.name}: {st['width']}x{st['height']} raw={raw_d:.3f}s trimmed={trimmed_d:.3f}s", flush=True)

    music_dir = REPO / "assets" / "music" / "liquid"
    stems = [
        music_dir / "menu_liquid.ogg",
        music_dir / "run_still.ogg",
        music_dir / "run_drift.ogg",
        music_dir / "run_rush.ogg",
        music_dir / "run_redline.ogg",
    ]
    for st in stems:
        if not st.exists():
            raise FileNotFoundError(f"Missing soundtrack stem: {st}")

    cmd = [FFMPEG, "-y", "-v", "warning"]
    for p in inputs:
        cmd += ["-i", str(p)]
    for st in stems:
        cmd += ["-stream_loop", "-1", "-i", str(st)]

    # Trim exact PREROLL_FRAMES from every act, concat seamlessly, convert full-range MJPEG -> strict TV yuv420p
    v_filters = []
    v_labels = []
    for i in range(len(inputs)):
        v_filters.append(f"[{i}:v]trim=start_frame={PREROLL_FRAMES},setpts=PTS-STARTPTS[v{i}]")
        v_labels.append(f"[v{i}]")
    v_concat = (
        ";".join(v_filters)
        + f";{''.join(v_labels)}concat=n={len(inputs)}:v=1:a=0,"
        + "scale=1920:1080:flags=lanczos:in_range=full:out_range=tv,format=yuv420p,fps=60[vout]"
    )
    a_filter = build_audio_filter(total_dur, len(inputs))

    cmd += [
        "-filter_complex", f"{v_concat};{a_filter}",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv",
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-c:a", "aac",
        "-ar", "48000",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(MP4_PATH),
    ]
    print("[encode] running ffmpeg...", flush=True)
    subprocess.run(cmd, check=True)

    mp4_info = probe_video(MP4_PATH)
    ms = mp4_info["streams"][0]
    mb = MP4_PATH.stat().st_size / (1024 ** 2)
    print(f"[encode] MP4 ready: {ms['width']}x{ms['height']} {ms.get('pix_fmt')} @ {ms['r_frame_rate']}, "
          f"dur={float(mp4_info['format']['duration']):.2f}s, size={mb:.2f} MB", flush=True)
    return float(mp4_info["format"]["duration"])


# ---- Quantitative Telemetry Proof ---------------------------------------------------------------

def _q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw*bx + ax*bw + ay*bz - az*by,
        aw*by - ax*bz + ay*bw + az*bx,
        aw*bz + ax*by - ay*bx + az*bw,
        aw*bw - ax*bx - ay*by - az*bz,
    )


def _q_conj(q):
    return (-q[0], -q[1], -q[2], q[3])


def _q_to_rotvec(q):
    x, y, z, w = q
    n = math.sqrt(x*x + y*y + z*z + w*w) or 1.0
    x, y, z, w = x/n, y/n, z/n, w/n
    if w < 0.0:
        x, y, z, w = -x, -y, -z, -w
    s = math.sqrt(x*x + y*y + z*z)
    if s < 1e-7:
        return (2.0*x, 2.0*y, 2.0*z)
    ang = 2.0 * math.atan2(s, w)
    return (x/s * ang, y/s * ang, z/s * ang)


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(max(int(round((p / 100.0) * (len(s) - 1))), 0), len(s) - 1)
    return s[idx]


def analyze_telemetry() -> dict:
    rows = []
    for num, _, _ in ACTS:
        tp = telemetry_path(num)
        if not tp.exists():
            continue
        for line in tp.read_text().splitlines():
            if line.strip():
                rows.append(json.loads(line))
    rows.sort(key=lambda r: r["f"])
    if not rows:
        print("[metrics] no telemetry files found!", flush=True)
        return {}

    dt = 1.0 / 60.0
    by_shot: dict[str, list[dict]] = {}
    for r in rows:
        by_shot.setdefault(r["shot"], []).append(r)

    report: dict = {"total_frames": len(rows), "shots": {}, "cuts": [], "fp_viewmodel": {}}

    print("\n================ QUANTITATIVE MOTION & CAMERA REPORT ================", flush=True)
    fp_total = 0
    fp_vis = 0

    for slug, t0, t1, label, _ in SHOTS:
        srows = by_shot.get(slug, [])
        if not srows:
            continue
        spds = []
        low_frames = []
        ang_vels = []
        ang_vecs = []
        ang_jerks = []
        scr_deltas = []

        for i, r in enumerate(srows):
            # Real runner speed: max of reported 3D velocity & actual displacement |dp/dt|
            spd = float(r["spd3"])
            if i > 0:
                p0, p1 = srows[i - 1]["pos"], r["pos"]
                disp_spd = math.sqrt((p1[0]-p0[0])**2 + (p1[1]-p0[1])**2 + (p1[2]-p0[2])**2) / dt
                spd = max(spd, disp_spd) if r["st"] == 5 else disp_spd
            spds.append(spd)
            if slug not in ("01_cold_open", "08a_dusk_rise", "08b_dusk_sweep", "12_logo_end") and spd < 7.0:
                low_frames.append({"f": r["f"], "t": r["t"], "spd": round(spd, 2), "st": r["st"]})

            if i > 0:
                dq = _q_mul(_q_conj(srows[i - 1]["cam_q"]), r["cam_q"])
                rv = _q_to_rotvec(dq)
                wv = (rv[0] / dt, rv[1] / dt, rv[2] / dt)
                ang_vecs.append(wv)
                ang_vels.append(math.degrees(math.sqrt(wv[0]**2 + wv[1]**2 + wv[2]**2)))

                s0, s1 = srows[i - 1]["scr"], r["scr"]
                if s0 is not None and s1 is not None:
                    scr_deltas.append(math.hypot(s1[0] - s0[0], s1[1] - s0[1]))

            if r.get("fp"):
                fp_total += 1
                if r.get("vm_vis"):
                    fp_vis += 1

        # Angular jerk = |d^2 w / dt^2| (deg/s^3)
        ang_accs = []
        for i in range(1, len(ang_vecs)):
            a0, a1 = ang_vecs[i - 1], ang_vecs[i]
            ang_accs.append(((a1[0]-a0[0])/dt, (a1[1]-a0[1])/dt, (a1[2]-a0[2])/dt))
        for i in range(1, len(ang_accs)):
            j0, j1 = ang_accs[i - 1], ang_accs[i]
            jv = math.sqrt(((j1[0]-j0[0])/dt)**2 + ((j1[1]-j0[1])/dt)**2 + ((j1[2]-j0[2])/dt)**2)
            ang_jerks.append(math.degrees(jv))

        info = {
            "frames": len(srows),
            "spd_min": round(min(spds), 2) if spds else 0.0,
            "spd_med": round(_pct(spds, 50), 2),
            "spd_max": round(max(spds), 2) if spds else 0.0,
            "under_7_count": len(low_frames),
            "under_7_sample": low_frames[:8],
            "ang_vel_p99_dps": round(_pct(ang_vels, 99), 2),
            "ang_vel_max_dps": round(max(ang_vels), 2) if ang_vels else 0.0,
            "ang_jerk_p99_dps3": round(_pct(ang_jerks, 99), 1),
            "ang_jerk_max_dps3": round(max(ang_jerks), 1) if ang_jerks else 0.0,
            "scr_px_med": round(_pct(scr_deltas, 50), 2),
            "scr_px_p95": round(_pct(scr_deltas, 95), 2),
            "scr_px_max": round(max(scr_deltas), 2) if scr_deltas else 0.0,
        }
        report["shots"][slug] = info
        print(
            f"  {slug:22s} n={info['frames']:3d} | spd {info['spd_min']:4.1f}/{info['spd_med']:4.1f}/{info['spd_max']:4.1f} m/s (<7:{info['under_7_count']:2d}) | "
            f"cam w p99={info['ang_vel_p99_dps']:5.1f} max={info['ang_vel_max_dps']:5.1f} deg/s | "
            f"jerk p99={info['ang_jerk_p99_dps3']:7.0f} max={info['ang_jerk_max_dps3']:7.0f} deg/s3 | "
            f"scr px med={info['scr_px_med']:4.1f} p95={info['scr_px_p95']:4.1f} max={info['scr_px_max']:4.1f}",
            flush=True,
        )

    # Speed match across every cut
    print("--- Speed Match Across Cuts ---", flush=True)
    for i in range(1, len(SHOTS)):
        sa, sb = SHOTS[i - 1][0], SHOTS[i][0]
        ra, rb = by_shot.get(sa, []), by_shot.get(sb, [])
        if not ra or not rb:
            continue
        va = float(ra[-1]["spd3"])
        vb = float(rb[0]["spd3"])
        dv = round(vb - va, 2)
        cut_row = {"from": sa, "to": sb, "v_out": round(va, 2), "v_in": round(vb, 2), "dv": dv}
        report["cuts"].append(cut_row)
        print(f"  {sa:22s} -> {sb:22s} : {va:5.2f} -> {vb:5.2f} m/s (dv={dv:+.2f})", flush=True)

    fp_pct = (100.0 * fp_vis / fp_total) if fp_total else 0.0
    report["fp_viewmodel"] = {"total": fp_total, "visible": fp_vis, "pct": round(fp_pct, 2)}
    print(f"--- FP Viewmodel Visibility: {fp_vis}/{fp_total} ({fp_pct:.2f}%) ---", flush=True)
    print("=====================================================================\n", flush=True)

    METRICS_PATH.write_text(json.dumps(report, indent=2))
    return report


# ---- Frame Extraction: Contact Sheet, Cut Pairs, AND 15 fps Strips for 0–33 s -------------------

def _grab_frame(ts: float, out_png: Path) -> None:
    subprocess.run([
        FFMPEG, "-y", "-v", "error",
        "-ss", f"{ts:.6f}",
        "-i", str(MP4_PATH),
        "-frames:v", "1",
        str(out_png),
    ], check=True)


def extract_inspection_frames(mp4_dur: float) -> None:
    frames_dir = OUT_DIR / "frames"
    cuts_dir = OUT_DIR / "cut_pairs"
    strips_dir = OUT_DIR / "strips_15fps"
    for d in (frames_dir, cuts_dir, strips_dir):
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("*.png"):
            old.unlink()

    # 1. One representative frame per shot
    tiles: list[tuple[Image.Image, str, str]] = []
    for slug, t0, t1, label, frac in SHOTS:
        ts = min(t0 + (t1 - t0) * frac, max(mp4_dur - 0.1, 0.0))
        out_png = frames_dir / f"{slug}.png"
        _grab_frame(ts, out_png)
        im = Image.open(out_png).convert("RGB")
        tiles.append((im, label, f"{t0:.1f}-{t1:.1f}s (@{ts:.1f}s)"))
    print(f"[inspect] extracted {len(SHOTS)} shot frames to {frames_dir}", flush=True)

    # 2. 3 kinetic type close-up crops
    for idx, (label, ts, box) in enumerate(KINETIC_CLOSEUPS):
        tmp_png = frames_dir / f"closeup_{idx + 1}.png"
        _grab_frame(min(ts, mp4_dur - 0.1), tmp_png)
        im = Image.open(tmp_png).convert("RGB")
        w, h = im.size
        crop = im.crop((int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3])))
        crop.save(tmp_png)
        tiles.append((crop, label, f"@{ts:.2f}s"))

    # 3. 15 fps visual strips for EVERY shot in 0–33 s (shots 0..6) for frame-by-frame motion QA!
    for slug, t0, t1, _, _ in SHOTS[:7]:
        dur = min(t1 - t0, max(mp4_dur - t0 - 0.05, 0.1))
        n_est = max(int(math.ceil(dur * 15.0)), 1)
        cols = 8
        rows = max(int(math.ceil(n_est / cols)), 1)
        out_strip = strips_dir / f"strip_{slug}.png"
        subprocess.run([
            FFMPEG, "-y", "-v", "error",
            "-ss", f"{t0:.4f}",
            "-t", f"{dur:.4f}",
            "-i", str(MP4_PATH),
            "-vf", f"fps=15,scale=240:135,tile={cols}x{rows}",
            "-frames:v", "1",
            str(out_strip),
        ], check=True)
    print(f"[inspect] wrote 15 fps strips for all 7 shots in 0–33 s to {strips_dir}", flush=True)

    # 4. Consecutive frame pairs at EVERY cut AND key kinetic beat slams!
    pair_targets: list[tuple[str, int]] = []
    for i in range(1, len(SHOTS)):
        cut_f = int(round(SHOTS[i][1] * 60.0))
        pair_targets.append((f"cut_{SHOTS[i-1][0]}_to_{SHOTS[i][0]}", max(cut_f - 1, 0)))

    slam_times = [
        ("slam_shift_dial",     11.0 * BAR + 0.02),
        ("slam_bridge_solid",   14.5 * BAR + 0.02),
        ("slam_speed_shift",    17.5 * BAR + 0.02),
        ("slam_endless",        32.0 * BAR + 0.5 * BEAT),
        ("slam_1v1",            36.0 * BAR + 0.45 * BEAT),
        ("slam_coop",           40.0 * BAR + 1.0 * BEAT),
        ("slam_logo_bezel",     44.0 * BAR + 4.5 * BEAT),
    ]
    for name, ts in slam_times:
        pair_targets.append((name, int(round(ts * 60.0))))

    for name, fidx in pair_targets:
        for tag, ts in (("a", fidx / 60.0), ("b", (fidx + 1) / 60.0)):
            if ts >= mp4_dur - 0.02:
                continue
            _grab_frame(ts, cuts_dir / f"{name}_{tag}.png")
    print(f"[inspect] extracted {len(pair_targets)} consecutive cut/slam pairs to {cuts_dir}", flush=True)

    # 5. Contact sheet (13 shots + 3 kinetic close-ups = 16 tiles -> crisp 4x4 grid!)
    cols = 4
    rows = (len(tiles) + cols - 1) // cols
    tw, th = 480, 270
    pad = 12
    bar_h = 30
    cw = cols * tw + (cols + 1) * pad
    ch = rows * (th + bar_h) + (rows + 1) * pad + 48
    sheet = Image.new("RGB", (cw, ch), (8, 9, 11))
    draw = ImageDraw.Draw(sheet)
    font_path = REPO / "assets" / "fonts" / "inter" / "Inter.ttf"
    try:
        font_hdr = ImageFont.truetype(str(font_path), 24)
        font_lbl = ImageFont.truetype(str(font_path), 14)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    draw.text((pad, 12), f"BEZEL LAUNCH TRAILER — CONTACT SHEET + KINETIC TYPE CLOSE-UPS ({mp4_dur:.2f}s · 1920x1080 · 60fps)",
              fill=(230, 228, 222), font=font_hdr)

    for idx, (im, label, tstr) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x = pad + c * (tw + pad)
        y = 48 + pad + r * (th + bar_h + pad)
        sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y))
        draw.rectangle([x, y + th, x + tw, y + th + bar_h], fill=(15, 16, 18))
        draw.text((x + 8, y + th + 6), f"{label}  {tstr}", fill=(224, 222, 216), font=font_lbl)

    sheet.save(CONTACT_PATH, optimize=True)
    print(f"[inspect] wrote contact sheet: {CONTACT_PATH} ({cw}x{ch})", flush=True)


def copy_deliverables() -> None:
    TMP_DELIVER_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(MP4_PATH, TMP_DELIVER_DIR / MP4_PATH.name)
    shutil.copy2(CONTACT_PATH, TMP_DELIVER_DIR / CONTACT_PATH.name)
    print(f"[deliver] copied MP4 + contact sheet to {TMP_DELIVER_DIR}", flush=True)


def act_avi(act_num: int) -> Path:
    return OUT_DIR / f"act_{act_num}.avi"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--acts", action="store_true", help="Render all 6 acts sequentially with pre-roll, releasing locks between acts")
    ap.add_argument("--act", type=int, default=0, help="Render only act N (1..6), keeping its AVI")
    ap.add_argument("--assemble", action="store_true", help="Encode existing act_1..6.avi into MP4 + frames + metrics")
    ap.add_argument("--frames-only", action="store_true", help="Only extract frames, 15fps strips + contact sheet from existing MP4")
    ap.add_argument("--metrics-only", action="store_true", help="Only analyze existing telemetry_act_*.jsonl")
    ap.add_argument("--keep-avi", action="store_true", help="Keep AVI files after encoding")
    ap.add_argument("--res", default="1920x1080", help="Render resolution")
    ap.add_argument("--extra", nargs="*", default=[], help="Extra user args passed to cinematic.gd")
    args = ap.parse_args()

    if args.metrics_only:
        analyze_telemetry()
        return 0

    if args.frames_only:
        info = probe_video(MP4_PATH)
        dur = float(info["format"]["duration"])
        extract_inspection_frames(dur)
        copy_deliverables()
        return 0

    if args.act > 0:
        spec = [a for a in ACTS if a[0] == args.act]
        if not spec:
            raise ValueError(f"Unknown act {args.act}; expected 1..{len(ACTS)}")
        num, s0, s1 = spec[0]
        render_segment(act_avi(num), args.res, s0, s1, num, args.extra)
        return 0

    if args.assemble:
        inputs = [act_avi(a[0]) for a in ACTS]
        for p in inputs:
            if not p.exists():
                raise FileNotFoundError(f"Missing {p}")
        mp4_dur = encode_mp4(inputs)
        if not args.keep_avi:
            for p in inputs:
                p.unlink(missing_ok=True)
            print("[cleanup] deleted act AVIs", flush=True)
        check_disk("post-cleanup")
        analyze_telemetry()
        extract_inspection_frames(mp4_dur)
        copy_deliverables()
        return 0

    if args.acts:
        inputs = []
        for num, s0, s1 in ACTS:
            p = act_avi(num)
            render_segment(p, args.res, s0, s1, num, args.extra)
            inputs.append(p)
        mp4_dur = encode_mp4(inputs)
        if not args.keep_avi:
            for p in inputs:
                p.unlink(missing_ok=True)
            print("[cleanup] deleted act AVIs", flush=True)
        check_disk("post-cleanup")
        analyze_telemetry()
        extract_inspection_frames(mp4_dur)
        copy_deliverables()
        return 0

    render_segment(AVI_PATH, args.res, 0, len(SHOTS) - 1, 0, args.extra)
    mp4_dur = encode_mp4([AVI_PATH])
    if not args.keep_avi and AVI_PATH.exists():
        AVI_PATH.unlink()
        print(f"[cleanup] deleted {AVI_PATH}", flush=True)
    check_disk("post-cleanup")
    analyze_telemetry()
    extract_inspection_frames(mp4_dur)
    copy_deliverables()
    return 0


if __name__ == "__main__":
    sys.exit(main())
