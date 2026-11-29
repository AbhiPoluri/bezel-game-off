"""Collision and clipping audits over the game's maps and Endless (tests/lib/clip_audit.gd, run by
tests/clip_audit.tscn), ranked, with a screenshot of each top finding.

    python3 -I tools/clip_audit.py                 # the default sample (about 25 min)
    python3 -I tools/clip_audit.py --cities 4 --seeds 54393559 --km 1 --gen-seeds 0 --no-shots   # quick
    python3 -I tools/clip_audit.py --report-only   # re-rank the last raw results

What it runs (each a godot --headless --fixed-fps 120, one at a time, holding /tmp/bezel_godot.lock):
  maps     a sample of the 1v1 cities (the match pool's, those with a checked route, as
           tools/roof_sweep.py takes them: every k-th of --cities), the Gauntlet's hub, route1, route2,
           The Slot. Audits: visual (drawn with no collider), invisible (collider with nothing drawn),
           pen (props sunk into walls; spawn inside geometry), stuck (pockets the runner can't leave),
           snag (flat runs that lose speed or pop), run (the route bot's r1: speed lost, the first-person
           camera's near plane and the replay chase camera inside geometry).
  endless  --seeds (default: today's Daily Endless and four more) to --km: every jump's flight swept
           through the real colliders, each segment's pockets and flat runs, then the ace and the sloppy
           bot run it (stalls, camera, snags).
  known    seed 99991 with BEZEL_ENDLESS_ARC=0 (the course before the arc check): the arc audit must
           flag the jump at ~2,811 m that stranded a runner, or the audit is broken.
  gen      Endless's generator alone over --gen-seeds seeds: its own sweep faults left after rebuilds.
Then: qa/out/clip_audit/report.json (every finding, classed real / minor / by_design, ranked) and
summary.md; windowed screenshots of the top 10 real ones (holding /tmp/bezel_capture.lock too) in
qa/out/clip_audit/shots/, copied with the report to /tmp/claude-501/clip_audit/.

The cheap audits on planted faults and small maps are tests/clip_audit_test.gd (bash tests/run.sh clip_audit).
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "qa/out/clip_audit"
COPY = pathlib.Path("/tmp/claude-501/clip_audit")
GODOT = os.environ.get("GODOT", "godot")
LOCK = "/tmp/bezel_godot.lock"
CAPTURE_LOCK = "/tmp/bezel_capture.lock"

# how much a finding of each kind matters (rank = weight * (1 + log10(1 + its raw score)))
WEIGHT = {"arc": 10, "endless_stall": 10, "pocket": 9, "spawn_inside": 9, "bot_stuck": 8, "gen": 8, "snag": 7,
          "bot_ground_loss": 6, "bot_wallrun_loss": 6, "invisible_wall": 6, "camera": 5, "walk_through": 4,
          "endless_fell": 4, "loose": 1, "pen": 2, "by_design_on_line": 1}


def cities():
    pool = json.loads((ROOT / "server/leaderboard/lib/match_pool.json").read_text())["unranked"]
    out = []
    for p in pool:
        name = p.split("/")[-1].replace(".json", "")
        if (ROOT / "tests" / f"{name}_routes.json").exists():
            out.append(name)
    return sorted(set(out), key=lambda n: int(n.split("_")[1]))


def daily_seed(date):
    """scripts/modes/endless_store.gd daily_seed: today's Daily Endless."""
    h = hashlib.sha256(("bezel-endless:" + date).encode()).digest()
    return ((h[0] << 24) | (h[1] << 16) | (h[2] << 8) | h[3]) % 99999989 + 1


def pacific_today():
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=8)).strftime("%Y-%m-%d")


class Lock:
    """mkdir lock shared with the other agents; removed only if we made it."""

    def __init__(self, path):
        self.path = path
        self.mine = False

    def __enter__(self):
        while True:
            try:
                os.mkdir(self.path)
                self.mine = True
                return self
            except FileExistsError:
                time.sleep(3)

    def __exit__(self, *a):
        if self.mine:
            os.rmdir(self.path)
            self.mine = False


def free_gb():
    st = os.statvfs(str(ROOT))
    return st.f_bavail * st.f_frsize / 1e9


def godot(args, env=None, timeout=3600, windowed=False, log=None):
    if free_gb() < 10:
        sys.exit("free disk under 10 GB: stopping")
    cmd = ["perl", "-e", "alarm shift; exec @ARGV", str(timeout), GODOT]
    if not windowed:
        cmd += ["--headless", "--fixed-fps", "120"]
    cmd += ["--path", str(ROOT)] + args
    e = dict(os.environ)
    e.update(env or {})
    t0 = time.time()
    with Lock(LOCK):
        pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=e)
        try:
            stdout, _ = pr.communicate()
        finally:
            if pr.poll() is None:  # (stopped: our godot goes before the lock does)
                pr.terminate()
                pr.wait()
    if log:
        (OUT / log).write_text(stdout)
    for line in stdout.splitlines():
        if line.startswith("CLIPAUDIT") or line.startswith("SHOT") or "SCRIPT ERROR" in line:
            print("   ", line[:220], flush=True)
    return time.time() - t0


def run_all(a):
    OUT.mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw.jsonl"
    if raw.exists():
        raw.unlink()
    times = {}
    pool = cities()
    k = max(1, len(pool) // max(1, a.cities)) if a.cities else 0
    sample = pool[::k][:a.cities] if a.cities else []
    maps = sample + ["gauntlet", "route1", "route2", "the_slot"]
    print(f"maps: {len(maps)} ({len(sample)} of {len(pool)} cities)", flush=True)
    for i in range(0, len(maps), a.batch):
        b = maps[i:i + a.batch]
        times[f"maps {i}"] = godot(["res://tests/clip_audit.tscn", "--", "--maps=" + ",".join(b), "--out=" + str(raw)], log=f"log_maps_{i}.txt")
    seeds = [int(s) for s in a.seeds.split(",")] if a.seeds else []
    if seeds:
        print(f"endless: {seeds} to {a.km} km", flush=True)
        for s in seeds:
            times[f"endless {s}"] = godot(["res://tests/clip_audit.tscn", "--", f"--endless={s}", f"--km={a.km}",
                                           "--policies=ace,sloppy", "--out=" + str(raw)], log=f"log_endless_{s}.txt")
    if a.known:
        print("known positive: 99991 before the arc check", flush=True)
        kr = OUT / "raw_known.jsonl"
        if kr.exists():
            kr.unlink()
        times["known"] = godot(["res://tests/clip_audit.tscn", "--", "--endless=99991", "--km=3.2", "--audits=arc", "--out=" + str(kr)],
                               env={"BEZEL_ENDLESS_ARC": "0"}, log="log_known.txt")
    if a.gen_seeds:
        times["gen"] = godot(["res://tests/clip_audit.tscn", "--", f"--gen_seeds=1-{a.gen_seeds}," + ",".join(map(str, seeds)), "--km=4", "--out=" + str(raw)], log="log_gen.txt")
    (OUT / "times.json").write_text(json.dumps(times, indent=1))


def kind_of(f):
    k = f["kind"]
    if f["audit"] == "arc":
        return "arc"
    if f["audit"] == "camera":
        return "camera"
    if f["audit"] == "pen" and k != "spawn_inside":
        return "pen"
    if f["audit"] == "snag":
        return "snag"
    if f["audit"] == "gen":
        return "gen"
    if k.startswith("bot_ground_loss"):
        return "bot_ground_loss"
    if k.startswith("bot_wallrun_loss"):
        return "bot_wallrun_loss"
    return k


def classify(f):
    """real: worth a look before release; minor: true but small or off the course; by_design: what the
    builder means to do (a rule or a note in the code says so)."""
    k, a = f["kind"], f["audit"]
    rd = f.get("route_d")
    rd = 1e9 if rd is None or (isinstance(rd, float) and math.isinf(rd)) else rd
    if k == "by_design_on_line":
        return "by_design"
    if a == "visual":
        if k == "loose":
            return "minor"
        return "real" if f["score"] >= 2.0 and rd <= 3.0 else "minor"
    if a == "invisible":
        if k == "loose":
            return "minor"
        return "real" if rd <= 3.0 else "minor"
    if a == "pen":
        if k == "spawn_inside":
            return "real"
        tag = f.get("tag", "")
        if "Animatable" in tag or "morph" in tag or "hutter" in tag:
            return "by_design"  # (a moving part parked in its housing: a piston ram in the floor, a shutter rolled up)
        return "real" if rd <= 1.0 and f["score"] >= 0.3 and k == "sunk_wall" else "minor"
    if a == "arc" and k == "jump_clips_landing":
        # past the landing: the runner meets a wall after touching down (a climb the chunk asks for?)
        return "real" if f.get("along", 0) < f.get("span", 0) + 0.5 else "minor"
    if a == "snag" and k == "pop" and f["score"] < 0.3 * 20:
        return "minor"  # (a step up of under 30 cm: the step-up, over something low at the body's side)
    if a == "camera":
        return "real" if f["score"] >= 8 else "minor"
    if a == "run":
        if k.endswith("_wall_ahead"):
            return "minor"
        return "real"
    return "real"


def report(a):
    rows = []
    known = None
    for path in [OUT / "raw.jsonl"]:
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            rows.append(json.loads(line))
    kp = OUT / "raw_known.jsonl"
    if kp.exists():
        kr = [json.loads(l) for l in kp.read_text().splitlines()]
        hits = [f for r in kr for f in r.get("findings", []) if f["audit"] == "arc" and 2600 <= f.get("d", 0) <= 2900]
        known = {"flagged": bool(hits), "hits": hits[:3], "all_arc": sum(1 for r in kr for f in r.get("findings", []) if f["audit"] == "arc")}
    finds = []
    counts = {}
    secs = {}
    for r in rows:
        secs[r["map"]] = r.get("wall_s")
        for f in r.get("findings", []):
            f["class"] = classify(f)
            kk = kind_of(f)
            f["rank"] = round(WEIGHT.get(kk, 3) * (1 + math.log10(1 + max(0.0, f["score"] if not math.isinf(f["score"]) else 999))), 2)
            finds.append(f)
            c = counts.setdefault(f["audit"], {})
            c[f["class"]] = c.get(f["class"], 0) + 1
    # one finding per spot: the same fault seen twice (two patches of one pit, the ace and the sloppy bot)
    finds.sort(key=lambda f: -f["rank"])
    kept = []
    for f in finds:
        dup = next((g for g in kept if g["map"] == f["map"] and g["audit"] == f["audit"] and
                    sum((g["pos"][i] - f["pos"][i]) ** 2 for i in range(3)) < 36), None)
        if dup:
            dup["also"] = dup.get("also", 0) + 1
        else:
            kept.append(f)
    real = [f for f in kept if f["class"] == "real"]
    # the top 10: one per kind of fault on a map (route 2's trains or one city's chase camera once)
    seen = set()
    top = []
    for f in real:
        key = (f["map"], f["audit"], f["kind"], f.get("tag", "").split("/")[0])
        if key in seen:
            continue
        seen.add(key)
        top.append(f)
    rep = {"when": datetime.datetime.now().isoformat(timespec="seconds"), "counts": counts, "known_positive": known,
           "wall_s": secs, "times": json.loads((OUT / "times.json").read_text()) if (OUT / "times.json").exists() else {},
           "per_map": {r["map"]: r.get("counts") for r in rows}, "top": top[:10], "findings": kept}
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    lines = [f"# Clip audit {rep['when']}", "", "| audit | real | minor | by design |", "|---|---|---|---|"]
    for au, c in sorted(counts.items()):
        lines.append(f"| {au} | {c.get('real', 0)} | {c.get('minor', 0)} | {c.get('by_design', 0)} |")
    lines += ["", f"known positive (99991, arc check off): {known}", "", "## Worst 10 real", ""]
    for i, f in enumerate(top[:10]):
        lines.append(f"{i + 1}. **{f['map']}** {f['audit']}/{f['kind']} at {f['pos']}{' d ' + str(f['d']) + ' m' if 'd' in f else ''}: {f['note']}"
                     f"{' (seen ' + str(f['also'] + 1) + 'x)' if f.get('also') else ''}  ![](shots/{i + 1:02d}.png)")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:12 + len(counts)]), flush=True)
    return top


def shots(real):
    sh = []
    for i, f in enumerate(real[:10]):
        sh.append({"name": f"{i + 1:02d}", "map": f["map"] if not f["map"].startswith("endless:") else f["map"], "pos": f["pos"], "d": f.get("d", 0.0)})
    (OUT / "shots.json").write_text(json.dumps(sh))
    if not sh:
        return
    with Lock(CAPTURE_LOCK):
        godot(["res://tests/capture_clip.tscn", "--", "--shots=" + str(OUT / "shots.json")], windowed=True, timeout=900, log="log_shots.txt")


def copy_out():
    COPY.mkdir(parents=True, exist_ok=True)
    for name in ["report.json", "summary.md", "times.json"]:
        if (OUT / name).exists():
            shutil.copy(OUT / name, COPY / name)
    if (OUT / "shots").exists():
        (COPY / "shots").mkdir(exist_ok=True)
        for p in (OUT / "shots").glob("*.png"):
            shutil.copy(p, COPY / "shots" / p.name)


def main():
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))  # (so a stop still frees the lock)
    ap = argparse.ArgumentParser()
    ap.add_argument("--cities", type=int, default=16, help="how many 1v1 cities (every k-th of the pool)")
    ap.add_argument("--batch", type=int, default=6, help="maps per godot run")
    ap.add_argument("--seeds", default=f"{daily_seed(pacific_today())},99991,7,20261124,31337")
    ap.add_argument("--km", type=float, default=3.5)
    ap.add_argument("--gen-seeds", type=int, default=60)
    ap.add_argument("--no-known", dest="known", action="store_false")
    ap.add_argument("--no-shots", dest="shots", action="store_false")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    print(f"today's Daily Endless ({pacific_today()}): {daily_seed(pacific_today())}", flush=True)
    if not a.report_only:
        run_all(a)
    real = report(a)
    if a.shots:
        shots(real)
    copy_out()
    print(f"report: {OUT / 'report.json'}, {OUT / 'summary.md'}; copied to {COPY}", flush=True)


if __name__ == "__main__":
    main()
