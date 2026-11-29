#!/usr/bin/env python3
"""Side-by-side body-animation comparisons: the old procedural body (left) and the MotionBricks
clips (right), same move, same inputs, the same fixed side camera per shot.

  python3 tools/anim_compare.py [--only vault,mantle] [--skip-capture]

1. A headless run of tests/capture_poses.tscn (BEZEL_CHASE) logs the player's path per shot.
2. Each shot gets a fixed camera beside its path (qa/out/anims/cams.json).
3. Two windowed Movie Maker captures with those cameras: BEZEL_PROC_BODY=1, then the clips.
   The sim never reads the body, so both runs take the same path tick for tick.
4. Per shot, qa/out/anims/compare/<shot>.mp4 and .gif, labelled.
Needs Pillow and ffmpeg.
"""
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "qa/out/anims"
CMP = OUT / "compare"
SCENE = "res://tests/capture_poses.tscn"


def slug(label):
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40]


def godot(args, env, log, timeout=420, root=ROOT):
    e = dict(os.environ); e.update(env)
    with open(log, "w") as f:
        subprocess.run(["perl", "-e", f"alarm {timeout}; exec @ARGV", "godot", *args], cwd=root, env=e,
                       stdout=f, stderr=subprocess.STDOUT)


def paths():
    log = OUT / "path.log"
    godot(["--headless", "--path", ".", SCENE], {"BEZEL_CHASE": "1", "BEZEL_CHASE_LOG": "1"}, log)
    per = {}
    for line in open(log):
        if line.startswith("PATH "):
            _, i, x, y, z, st, tick = line.split()
            per.setdefault(int(i), []).append((float(x), float(y), float(z), int(st), int(tick)))
    return per


def cams(per):
    """A fixed camera per shot, beside the part of the path where something happens: the ticks
    off the ground (jump, slide, wall, climb, mantle), or the whole path for ground-only shots."""
    out = []
    for i in range(max(per) + 1):
        pts = per.get(i, [(0, 0, 0, 0, 99)])
        busy = [p for p in pts if p[3] != 0 and p[4] > 15]  # skip the drop out of each shot's reset
        sel = busy or [p for p in pts if p[4] > 15] or pts
        xs, ys, zs = [p[0] for p in sel], [p[1] for p in sel], [p[2] for p in sel]
        c = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
        span = max(max(xs) - min(xs), max(zs) - min(zs), max(ys) - min(ys))
        d = min(max(3.4, span * 0.7 + 2.0), 6.5)
        lift = 1.1
        if max(ys) - min(ys) > 2.5:  # a drop: back off so the whole fall is in frame, eye level with its middle
            d, lift = 8.0, 0.0
        out.append([[c[0] - d, c[1] + lift, c[2] + 0.25 * d], [c[0], c[1] + 0.8, c[2]]])
    return out


def capture(tag, env, root=ROOT, fp=False):
    """Movie Maker capture of the pose gallery from `root` (a Godot project: this one, or a
    worktree of an older commit, which gets this tree's capture_poses.gd so the shots match)."""
    d = OUT / f"raw_{tag}"
    shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
    root = Path(root)
    if root != ROOT:
        shutil.copy(ROOT / "tests/capture_poses.gd", root / "tests/capture_poses.gd")
    (root / "qa/out").mkdir(parents=True, exist_ok=True)
    if not fp:
        env = dict(env, BEZEL_CHASE="1", BEZEL_CAM_FILE=str(OUT / "cams.json"))
    godot(["--audio-driver", "Dummy", "--path", ".", "--resolution", "960x540", "--write-movie", str(d / "f.png"),
           "--fixed-fps", "30", SCENE], env, OUT / f"capture_{tag}.log", root=root)
    shutil.copy(root / "qa/out/poses_log.json", d / "log.json")
    return d


LABELS = ["OLD  procedural", "NEW  clips"]


def compose(shot, first, old, new, name):
    s0 = (shot["start_tick"] - first) // 4
    n = shot["ticks"] // 4
    fo, fn = sorted(old.glob("f*.png")), sorted(new.glob("f*.png"))
    tmp = CMP / f".{name}"
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    for k in range(n):
        a = Image.open(fo[min(s0 + k, len(fo) - 1)]).convert("RGB")
        b = Image.open(fn[min(s0 + k, len(fn) - 1)]).convert("RGB")
        w, h = 640, int(a.height * 640 / a.width)
        im = Image.new("RGB", (2 * w + 4, h + 26), (10, 10, 12))
        im.paste(a.resize((w, h)), (0, 26)); im.paste(b.resize((w, h)), (w + 4, 26))
        dr = ImageDraw.Draw(im)
        dr.text((8, 7), LABELS[0], fill=(235, 200, 120))
        dr.text((w + 12, 7), LABELS[1], fill=(140, 220, 255))
        dr.text((2 * w - 300, 7), f"{shot['label']}   frame {k:3d}/{n}", fill=(220, 220, 220))
        im.save(tmp / f"{k:04d}.png")
    mp4, gif = CMP / f"{name}.mp4", CMP / f"{name}.gif"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", str(tmp / "%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(mp4)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", str(tmp / "%04d.png"), "-vf",
                    "fps=15,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse",
                    str(gif)], check=True)
    shutil.rmtree(tmp)
    return mp4, gif


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma list of label substrings, encoded first in that order")
    ap.add_argument("--skip-capture", action="store_true")
    ap.add_argument("--old-root", default="", help="Godot project for the left side (e.g. a worktree of the "
                    "commit to compare against); default: this tree with BEZEL_PROC_BODY=1")
    ap.add_argument("--labels", default="", help="left,right labels")
    ap.add_argument("--first-person", action="store_true", help="the gallery's own first-person shots")
    ap.add_argument("--prefix", default="", help="output name prefix")
    a = ap.parse_args()
    if a.labels:
        LABELS[:] = [x.strip() for x in a.labels.split(",")]
    OUT.mkdir(parents=True, exist_ok=True); CMP.mkdir(parents=True, exist_ok=True)
    tag = "fp" if a.first_person else "tp"
    if not a.skip_capture:
        if not a.first_person:
            (OUT / "cams.json").write_text(json.dumps(cams(paths())))
        if a.old_root:
            capture(f"old_{tag}", {}, a.old_root, a.first_person)
        else:
            capture(f"old_{tag}", {"BEZEL_PROC_BODY": "1"}, ROOT, a.first_person)
        capture(f"new_{tag}", {}, ROOT, a.first_person)
    old, new = OUT / f"raw_old_{tag}", OUT / f"raw_new_{tag}"
    log = json.load(open(new / "log.json"))
    first = log[0]["start_tick"]
    want = [w.strip() for w in a.only.split(",") if w.strip()]
    order = [s for w in want for s in log if w in s["label"]] if want else log
    for shot in order:
        mp4, gif = compose(shot, first, old, new, a.prefix + slug(shot["label"]))
        print(mp4, gif, flush=True)


if __name__ == "__main__":
    main()
