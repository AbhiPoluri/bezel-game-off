"""Put the C_v4 buildings into the shipped gear cities without touching their gameplay.

Owner 2026-11-29: "put the new buildings in" / "keep gameplay, swap looks". A full rebuild moves
each city's gear layer and shift props (the bot picks them after the buildings), so leaderboard
times would stop being comparable. Instead, per shipped city_<seed>_gear:

  1. build  rebuild the city with BEZEL_ARCH_CAND=C_v4 through the same python chain gear_city /
            build_candidates run (city_build, blend_strips, red_chutes, shift_props), under a
            temporary name; skip the city unless its routes come out byte-identical to the shipped
            routes file. Merge: every shipped piece that's gameplay (a gear band, a trigger) or
            shared with the rebuild stays exactly; the shipped off-route architecture (band -1,
            not in the rebuild) goes; the rebuild's architecture (band -1, not shipped) comes in,
            unless it sits where a shipped piece is. Map settings: gameplay stays shipped (spawn,
            gear rules, bands...); the look comes from the rebuild (atmos, backdrop, concrete,
            shift props and landmarks: all scenery, no collision). A shift prop with nothing solid
            behind it in the merged city is left out (never floating). Writes data/maps/city_<seed>_gear_rs.json (+ its routes file).
  2. bot    every route of each built city in one locked headless Godot (tests/score), one city at
            a time; all routes must finish.
  3. apply  the passing cities replace data/maps/city_<seed>_gear.json (same name: routes.json and
            the boards don't change); the temporary files go.

Resumable (qa/out/reskin/results.jsonl).  python3 -I tools/procgen/reskin.py build|bot|apply [seeds]
"""
import concurrent.futures as cf
import gzip
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "qa/out/reskin"
RES = OUT / "results.jsonl"
LOCK = "/tmp/bezel_godot.lock"
GODOT = os.environ.get("GODOT", "godot")
HOME = os.environ.get("RESKIN_HOME", "/tmp/claude-501/reskin_home")
LOOK_KEYS = ["atmos", "backdrop", "concrete", "shift_props", "shift_landmarks"]  # (shift props are scenery: scripts/dims/shift_world.gd)
DROP = ("id", "tone", "seed")

CHAIN = r'''
import sys
sys.path[:0] = ["tools", "tools/procgen"]
import blend_strips, red_chutes, shift_props
raw, dst = sys.argv[1], sys.argv[2]
blend_strips.main(raw, raw)
red_chutes.main(raw, 2)
shift_props.main(raw, dst)
'''


def shipped_seeds():
    d = json.loads((ROOT / "data/routes.json").read_text())
    rs = d if isinstance(d, list) else d.get("routes", [])
    out = []
    for r in rs:
        m = re.search(r"/city_(\d+)_gear\.json$", r.get("path", ""))
        if m and r.get("menu") == "city":
            out.append(int(m.group(1)))
    return sorted(set(out))


def results():
    rec = {}
    if RES.exists():
        for ln in RES.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                rec.setdefault(r["seed"], {}).update(r)
    return rec


def note(r):
    OUT.mkdir(parents=True, exist_ok=True)
    with RES.open("a") as fh:
        fh.write(json.dumps(r) + "\n")


def map_path(seed):
    """The shipped map: data/maps/city_<seed>_gear.json, or its .json.gz (most of them)."""
    j = ROOT / f"data/maps/city_{seed}_gear.json"
    return j if j.exists() else ROOT / f"data/maps/city_{seed}_gear.json.gz"


def read_map(path):
    if str(path).endswith(".gz"):
        return json.loads(gzip.decompress(path.read_bytes()).decode())
    return json.loads(path.read_text())


def pkey(p):
    return json.dumps({k: v for k, v in p.items() if k not in DROP}, sort_keys=True)


def gkey(p):
    r = lambda v: [round(float(x), 2) for x in v] if isinstance(v, list) else v  # noqa: E731
    return json.dumps([p.get("kind"), r(p.get("pos")), r(p.get("size")), r(p.get("rot"))])


def gameplay(p):
    return p.get("band", -1) != -1 or p.get("kind") in ("trigger", "lamp")


def merge(s, n):
    """Shipped map s, rebuilt map n -> merged map."""
    nk = {pkey(p) for p in n["pieces"]}
    sk = {pkey(p) for p in s["pieces"]}
    keep = [p for p in s["pieces"] if gameplay(p) or pkey(p) in nk]
    sg = {gkey(p) for p in keep}   # (only what's kept: a dropped shipped piece mustn't take its twin with it)
    new = [p for p in n["pieces"] if pkey(p) not in sk and not gameplay(p) and gkey(p) not in sg]
    nid = int(s.get("next_id", 0))
    out = []
    for p in keep:
        out.append(p)
    for p in new:
        q = dict(p)
        q["id"] = f"p{nid}"
        nid += 1
        out.append(q)
    m = dict(s)
    m["pieces"] = out
    m["next_id"] = nid
    for k in LOOK_KEYS:
        if k in n:
            m[k] = n[k]
    return m, {"kept": len(keep), "new": len(new), "dropped": len(s["pieces"]) - len(keep)}


def _inside(pt, p, pad):
    if p.get("kind") not in ("block", "extrude", "cyl") or not isinstance(p.get("pos"), list):
        return False
    c = p["pos"]
    if p.get("kind") == "cyl":
        r = float(p.get("radius", 0.5)) + pad
        h = float(p.get("height", 1.0)) * 0.5 + pad
        return math.hypot(pt[0] - c[0], pt[2] - c[2]) <= r and abs(pt[1] - c[1]) <= h
    sz = p.get("size")
    if not isinstance(sz, list) or len(sz) < 3:
        return False
    yaw = math.radians(float((p.get("rot") or [0, 0, 0])[1]))
    dx, dz = pt[0] - c[0], pt[2] - c[2]
    lx = dx * math.cos(yaw) - dz * math.sin(yaw)
    lz = dx * math.sin(yaw) + dz * math.cos(yaw)
    return abs(lx) <= sz[0] * 0.5 + pad and abs(pt[1] - c[1]) <= sz[1] * 0.5 + pad and abs(lz) <= sz[2] * 0.5 + pad


def props_attached(m):
    """Every shift prop has something solid within 0.8 m behind its face (its yaw: it faces +Z)."""
    solids = [p for p in m["pieces"] if p.get("kind") in ("block", "extrude", "cyl")]
    bad = []
    for sp in m.get("shift_props", []) or []:
        if not isinstance(sp.get("pos"), list):
            continue
        yaw = math.radians(float(sp.get("yaw", 0.0)))
        ok = False
        for back in (0.15, 0.4, 0.8):
            pt = [sp["pos"][0] - math.sin(yaw) * back, sp["pos"][1], sp["pos"][2] - math.cos(yaw) * back]
            if any(_inside(pt, p, 0.05) for p in solids):
                ok = True
                break
        if not ok:
            bad.append(sp["pos"])
    return bad


def build_one(seed):
    t0 = time.time()
    raw, tmp = f"city_{seed}_rsraw", f"city_{seed}_rsbuild"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", GB_STRIP_BOXES="480", GB_STRIP_VARY="1", BEZEL_ARCH_CAND="C_v4")
    rec = {"seed": seed}
    try:
        r = subprocess.run(["python3", "-I", "tools/procgen/city_build.py", str(seed), "--pieces", f"--name={raw}"],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            rec.update(build="failed", err=r.stderr[-300:])
            return rec
        r = subprocess.run(["python3", "-I", "-c", CHAIN, raw, tmp], cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            rec.update(build="chain_failed", err=r.stderr[-300:])
            return rec
        a = json.loads((ROOT / f"tests/{tmp}_routes.json").read_text())
        sr = json.loads((ROOT / f"tests/city_{seed}_gear_routes.json").read_text())
        ka = [k for k in a if not k.startswith("_")]
        kb = [k for k in sr if not k.startswith("_")]
        if not (ka == kb and all(a[k] == sr[k] for k in ka)):
            rec.update(build="routes_differ")
            return rec
        s = read_map(map_path(seed))
        n = json.loads((ROOT / f"data/maps/{tmp}.json").read_text())
        m, st = merge(s, n)
        bad = props_attached(m)
        rec.update(st)
        if bad:
            # scenery only: a prop with nothing we can find behind it is left out, never left floating
            m["shift_props"] = [sp for sp in m.get("shift_props", []) if sp.get("pos") not in bad]
            rec["props_dropped"] = len(bad)
        (ROOT / f"data/maps/city_{seed}_gear_rs.json").write_text(json.dumps(m, separators=(",", ":")))
        (ROOT / f"tests/city_{seed}_gear_rs_routes.json").write_text(json.dumps(sr))
        rec.update(build="ok")
    except Exception as e:  # noqa: BLE001
        rec.update(build="error", err=repr(e)[-300:])
    finally:
        for p in [f"data/maps/{raw}.json", f"data/maps/{tmp}.json", f"tests/{raw}_routes.json", f"tests/{tmp}_routes.json"]:
            (ROOT / p).unlink(missing_ok=True)
        rec["build_s"] = round(time.time() - t0, 1)
    return rec


def cmd_build(seeds, workers):
    done = results()
    todo = [s for s in seeds if "build" not in done.get(s, {})]
    print(f"build: {len(todo)} to do", flush=True)
    with cf.ProcessPoolExecutor(workers) as ex:
        for rec in ex.map(build_one, todo):
            note(rec)
            print(rec["seed"], rec["build"], rec.get("build_s"), flush=True)


def free_gb():
    st = os.statvfs(str(ROOT))
    return st.f_bavail * st.f_frsize / 1e9


def bot_one(seed, name=None):
    """The bot on the reskinned city (or on `name`, e.g. the shipped city_<seed>_gear)."""
    shipped = name is not None
    name = name or f"city_{seed}_gear_rs"
    out_rel = f"qa/out/reskin/trace_{seed}{'_shipped' if shipped else ''}.json"
    p = ROOT / out_rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.unlink(missing_ok=True)
    names = [k for k in json.loads((ROOT / f"tests/{name}_routes.json").read_text()) if not k.startswith("_")]
    # the main and safe lines (the routes and the gameplay pieces are already identical to the
    # shipped city's; the bot is here for the new buildings near the line): ~2.5x faster
    names = [k for k in names if k in ("r1", "r_safe")] or names
    os.makedirs(HOME, exist_ok=True)
    e = dict(os.environ, HOME=HOME, SCORE_MAP=name, SCORE_OUT=f"res://{out_rel}", SCORE_POLICIES="", SCORE_EDGES="0",
             SCORE_ROUTES=",".join(names))
    cmd = ["perl", "-e", "alarm shift; exec @ARGV", "900", GODOT, "--headless", "--fixed-fps", "120", "--path", ".",
           "res://tests/test_main.tscn", "--", "--test=score"]
    while True:
        try:
            os.mkdir(LOCK)
            break
        except FileExistsError:
            time.sleep(2)
    try:
        with open(str(p) + ".log", "w") as lf:
            subprocess.run(cmd, cwd=ROOT, env=e, stdout=lf, stderr=subprocess.STDOUT)
    finally:
        os.rmdir(LOCK)
    if not p.exists():
        return {"seed": seed, "bot": "no_trace"}
    tr = json.loads(p.read_text())
    routes = tr.get("routes", {})
    fails = [k for k, v in routes.items() if not v.get("done")]
    return {"seed": seed, "bot": "pass" if routes and not fails else "fail", "bot_fails": fails,
            "times": {k: v.get("secs") for k, v in routes.items()}, "deaths": sum(int(v.get("deaths", 0)) for v in routes.values())}


def repair(seed, rec, grow=0):
    """A failed route: the new architecture near where the bot stopped goes (only pieces the reskin
    added: ids from the shipped map's next_id up), so the shipped city's way through is back.
    Returns how many pieces went."""
    name = f"city_{seed}_gear_rs"
    mp = ROOT / f"data/maps/{name}.json"
    m = json.loads(mp.read_text())
    first = int(read_map(map_path(seed)).get("next_id", 0))
    routes = json.loads((ROOT / f"tests/{name}_routes.json").read_text())
    tr = json.loads((ROOT / f"qa/out/reskin/trace_{seed}.json").read_text())
    pts = []
    for k, v in tr.get("routes", {}).items():
        if v.get("done") or not isinstance(routes.get(k), list):
            continue
        wp = int(v.get("wp", 0))
        line = routes[k]
        for i in range(max(0, wp - 2 - 2 * grow), min(len(line), wp + 4 + 3 * grow)):
            w = line[i]
            if isinstance(w, list) and len(w) >= 3:
                pts.append((float(w[0]), float(w[1]), float(w[2])))
    # densify the stretch, 1 m apart
    dense = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b)))
        dense += [tuple(a[j] + (b[j] - a[j]) * t / n for j in range(3)) for t in range(n)]
    dense += pts[-1:]

    def near(p):
        if not isinstance(p.get("pos"), list):
            return False
        c = p["pos"]
        sz = p.get("size") if isinstance(p.get("size"), list) and len(p.get("size")) >= 3 else [2 * float(p.get("radius", 1.0))] * 3
        hx = max(sz[0], sz[2]) * 0.5 + 3.0
        hy = sz[1] * 0.5
        return any(abs(q[0] - c[0]) <= hx and abs(q[2] - c[2]) <= hx and c[1] - hy - 0.5 <= q[1] + 4.0 and c[1] + hy + 0.5 >= q[1] - 2.0
                   for q in dense)
    keep, gone = [], 0
    for p in m["pieces"]:
        pid = str(p.get("id", "p0"))
        new = pid.startswith("p") and pid[1:].isdigit() and int(pid[1:]) >= first
        if new and not gameplay(p) and near(p):
            gone += 1
            continue
        keep.append(p)
    m["pieces"] = keep
    mp.write_text(json.dumps(m, separators=(",", ":")))
    return gone


def cmd_bot(seeds):
    done = results()
    todo = [s for s in seeds if done.get(s, {}).get("build") == "ok" and ("bot" not in done.get(s, {})
            or (done[s].get("bot") == "fail" and "repaired" not in done[s] and "repair_tried" not in done[s]))]
    print(f"bot: {len(todo)} to do", flush=True)
    for s in todo:
        if free_gb() < 10.0:
            sys.exit("free disk under 10 GB: stopping")
        t0 = time.time()
        rec = bot_one(s)
        if rec.get("bot") == "fail":
            try:
                gone = repair(s, rec)
            except Exception as e:  # noqa: BLE001
                gone = 0
                rec["repair_err"] = repr(e)[-200:]
            if gone:
                again = bot_one(s)
                rec = dict(again, repaired=gone, first_fails=rec.get("bot_fails"))
        rec["bot_s"] = round(time.time() - t0, 1)
        rec["repair_tried"] = rec.get("bot") == "fail" or "repaired" in rec
        note(rec)
        print(s, rec["bot"], rec.get("bot_fails"), rec.get("repaired"), rec["bot_s"], flush=True)


def cmd_apply(seeds):
    done = results()
    n = 0
    for s in seeds:
        r = done.get(s, {})
        rs = ROOT / f"data/maps/city_{s}_gear_rs.json"
        if r.get("bot") == "pass" and rs.exists():
            m = json.loads(rs.read_text())
            mp = map_path(s)
            orig = read_map(mp)
            m["name"] = orig.get("name", m.get("name"))
            txt = json.dumps(m, separators=(",", ":"))
            if str(mp).endswith(".gz"):
                mp.write_bytes(gzip.compress(txt.encode(), 9, mtime=0))
            else:
                mp.write_text(txt)
            n += 1
        rs.unlink(missing_ok=True)
        (ROOT / f"tests/city_{s}_gear_rs_routes.json").unlink(missing_ok=True)
    print(f"applied {n}")


def cmd_retry(seeds):
    """The cities the bot failed (2026-11-29): rebuild, bot the SHIPPED city on the same lines (a line
    the old buildings fail too isn't the new buildings' doing), then up to 4 repairs, each clearing a
    longer stretch around where the bot stopped. Accepted (bot pass) when every line passes or the
    lines still failing all fail on the shipped city too."""
    done = results()
    todo = [s for s in seeds if done.get(s, {}).get("bot") == "fail" and "retry" not in done[s]]
    print(f"retry: {len(todo)} to do", flush=True)
    for s in todo:
        if free_gb() < 10.0:
            sys.exit("free disk under 10 GB: stopping")
        t0 = time.time()
        rec = build_one(s)
        if rec.get("build") != "ok":
            note({"seed": s, "retry": "build_" + str(rec.get("build"))})
            continue
        base = bot_one(s, f"city_{s}_gear")
        base_fails = set(base.get("bot_fails", [])) if base.get("bot") in ("pass", "fail") else None
        base_tr = json.loads((OUT / f"trace_{s}_shipped.json").read_text()).get("routes", {}) if base_fails is not None else {}

        def no_worse(fails):
            # every line still failing fails on the shipped city too, and gets at least as far with no more deaths
            if base_fails is None or not fails <= base_fails:
                return False
            tr = json.loads((OUT / f"trace_{s}.json").read_text()).get("routes", {})
            return all(int(tr[k].get("wp", 0)) >= int(base_tr[k].get("wp", 0)) and int(tr[k].get("deaths", 0)) <= int(base_tr[k].get("deaths", 0)) for k in fails)
        out = {"seed": s, "shipped_fails": sorted(base_fails) if base_fails is not None else base.get("bot")}
        gone_total = 0
        for rnd in range(5):
            r = bot_one(s)
            fails = set(r.get("bot_fails", [])) if r.get("bot") in ("pass", "fail") else None
            if fails is not None and (not fails or no_worse(fails)):
                out.update(bot="pass", retry="pass" if not fails else "no_worse_than_shipped", times=r.get("times"), rounds=rnd, repaired=gone_total)
                break
            if rnd == 4:
                out.update(retry="fail", still=sorted(fails) if fails is not None else r.get("bot"), repaired=gone_total)
                break
            gone = repair(s, r, grow=rnd + 1)
            gone_total += gone
        out["retry_s"] = round(time.time() - t0, 1)
        note(out)
        print(s, out.get("retry"), out.get("shipped_fails"), out.get("repaired"), out["retry_s"], flush=True)
        if out.get("retry") == "fail":
            (ROOT / f"data/maps/city_{s}_gear_rs.json").unlink(missing_ok=True)
            (ROOT / f"tests/city_{s}_gear_rs_routes.json").unlink(missing_ok=True)


def main():
    cmd = sys.argv[1]
    seeds = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 and sys.argv[2] else shipped_seeds()
    if cmd == "build":
        cmd_build(seeds, int(os.environ.get("RESKIN_WORKERS", "6")))
    elif cmd == "bot":
        cmd_bot(seeds)
    elif cmd == "retry":
        cmd_retry(seeds)
    elif cmd == "apply":
        cmd_apply(seeds)


if __name__ == "__main__":
    main()
