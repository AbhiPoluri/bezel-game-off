"""Gear cities: the whole pipeline behind "Gear City 8131 (shift world)", for any seed (owner
2026-11-19: "pretty good can we make a gen with similar levels").

    python3 -I tools/procgen/gear_city.py 8129 [8133 ...] [--menu]
    python3 -I tools/procgen/gear_city.py 9001 [...] --layout=nyc [--menu]   # Noir Streets (nyc.py)

Per seed:
1. Build a set-piece city: city_build.py <seed> --pieces (strip modules, one 480 m box by default:
   GB_STRIP_BOXES overrides).
2. Blend the strips into the city (blend_strips.py: towers in their cleared corridors), then add
   the shift world: shift_props.py's reactive props and landmarks.
3. Use the new speed bands (BANDS: normal running is Rush, Drift the slower range, Redline past
   run speed).
4. Run the route bot over every route, then add the gear layer (gear_layer.py) from its traces:
   Drift- and Rush-only roofs, balanced.
5. Run the bot again and keep the city only if every route finishes, the longest stretch with no
   gear moment (a gear-only roof, a set piece, a shift) is at most MAX_EMPTY s, and Drift and Rush
   roofs are within one of each other.

Writes data/maps/city_<seed>_gear.json, tests/city_<seed>_gear_routes.json and
qa/out/gearcity/<seed>.json (the verdict and metrics). --menu appends kept cities to
data/routes.json. One godot at a time (laptop-safe).
"""
import json
import math
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
import blend_strips  # noqa: E402
import gear_layer  # noqa: E402
import red_chutes  # noqa: E402
import shift_props  # noqa: E402

GODOT = os.environ.get("GODOT", "godot")
OUT = ROOT / "qa/out/gearcity"
BANDS = [{"min": 0.0, "max": 9.5}, {"min": 9.0, "max": 12.5}, {"min": 12.0, "max": 16.0}, {"min": 15.5, "max": 26.0}]
MAX_EMPTY = 6.0
FILL_SLACK = 0.15     # ... and how far it may tip yellow / purple (KEEP allows the same)
FILL_SAMPLES = 6     # a second gear layer's floor samples per roof (the first: gear_layer.MIN_SAMPLES)
PIECE_R = 30.0
# A layout: how its city is built and named, where its verdicts go, how it goes on the menu.
# "city" is the gear cities' own (city_build.py); "nyc" the Noir Streets (nyc_build.py: no strips
# to blend, the same gear steps after it).
LAYOUTS = {
    "city": {"build": ["tools/procgen/city_build.py", "{seed}", "--pieces"], "name": "city_{seed}", "out": "qa/out/gearcity",
             "blend": True},
    "nyc": {"build": ["tools/procgen/nyc_build.py", "{seed}"], "name": "nyc_{seed}", "out": "qa/out/nycstreets", "blend": False},
}


def sh(cmd, env=None, timeout=3000, log=None):
    e = dict(os.environ, **(env or {}))
    with open(log or os.devnull, "w") as f:
        return subprocess.run(["perl", "-e", "alarm shift; exec @ARGV", str(timeout)] + cmd, cwd=ROOT, env=e,
                              stdout=f, stderr=subprocess.STDOUT).returncode


BOT_SPLIT = int(os.environ.get("GB_BOT_SPLIT", "2"))   # godot processes a bot run splits its routes over


def bot(name, out):
    """Every route of the map run by the bot (tests/score_test.gd) -> its score json. The routes are
    split over BOT_SPLIT godot processes at once (perf 2026-11-20: 5 routes back to back were ~20 s
    of a ~60 s city) and the parts merged back, routes in the file's order, into `out`."""
    p = ROOT / out
    if p.exists():
        p.unlink()
    names = [k for k in json.loads((ROOT / f"tests/{name}_routes.json").read_text()) if not k.startswith("_")]
    n = max(1, min(BOT_SPLIT, len(names)))
    groups = [names[i::n] for i in range(n)]
    procs = []
    for i, g in enumerate(groups):
        part = out if n == 1 else f"{out}.part{i}"
        pp = ROOT / part
        if pp.exists():
            pp.unlink()
        e = dict(os.environ, SCORE_MAP=name, SCORE_OUT=f"res://{part}", SCORE_POLICIES="", SCORE_EDGES="0",
                 SCORE_ROUTES=",".join(g))
        log = open(str(ROOT / part) + ".log", "w")
        procs.append((subprocess.Popen(["perl", "-e", "alarm shift; exec @ARGV", "2400", GODOT, "--headless", "--fixed-fps",
                                        "120", "--path", ".", "res://tests/test_main.tscn", "--", "--test=score"],
                                       cwd=ROOT, env=e, stdout=log, stderr=subprocess.STDOUT), log, pp))
    parts = []
    for pr, log, pp in procs:
        pr.wait()
        log.close()
        parts.append(json.loads(pp.read_text()) if pp.exists() else None)
    if n == 1:
        return parts[0]
    if any(x is None for x in parts):
        return None
    merged = dict(parts[0])
    got = {}
    for x in parts:
        got.update(x.get("routes", {}))
    merged["routes"] = {k: got[k] for k in names if k in got}
    p.write_text(json.dumps(merged))
    for _, _, pp in procs:
        pp.unlink()
    return merged


def balanced(bands):
    """Yellow and purple roofs similar in number: within one, or FILL_SLACK of the pair."""
    return abs(bands[1] - bands[2]) <= max(1, FILL_SLACK * (bands[1] + bands[2]))


def metrics(score, m):
    zones = [mo["poses"]["0"]["pos"] for mo in m.get("gear_config", {}).get("morphs", [])]
    # a chute is a gear moment on every route (a slide into Redline), as a set piece is
    zones += [[q["pos"][0], q["pos"][1], q["pos"][2]] for q in m["pieces"] if q.get("chute")]
    out = {}
    for k, r in score["routes"].items():
        tr = r.get("trace", [])
        ts, prev = [], None
        for s in tr:
            g = (s.get("fl") and s.get("band", -1) >= 1) \
                or any(math.dist((s["x"], s["z"]), (z[0], z[2])) < PIECE_R for z in zones) \
                or (prev is not None and s["dim"] != prev)
            prev = s["dim"]
            if g:
                ts.append(s["t"])
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        if ts and tr:
            gaps += [ts[0] - tr[0]["t"], tr[-1]["t"] - ts[-1]]
        out[k] = {"done": bool(r.get("done")), "secs": round(r.get("secs") or 0, 2),
                  "max_empty": round(max(gaps) if gaps else 99.0, 1),
                  "shifts": sum(1 for a, b in zip(tr, tr[1:]) if a["dim"] != b["dim"]),
                  "red_s": round(sum(b["t"] - a["t"] for a, b in zip(tr, tr[1:]) if a["dim"] == 3), 2)}
    return out


def clear_failed_bodies(name, score, routes, r=14.0):
    """Gear bodies of the city's own (not a set piece's) within r m of where a failed route last
    stood on a floor: set solid in every gear. -> how many."""
    mp = ROOT / f"data/maps/{name}.json"
    m = json.loads(mp.read_text())
    n0 = len(m["pieces"]) - blend_strips.strip_tail(routes)
    spots = []
    for k, rr in score["routes"].items():
        if rr.get("done"):
            continue
        fl = [t for t in rr.get("trace", []) if t.get("fl")]
        if fl:
            spots.append((fl[-1]["x"], fl[-1]["z"]))
    n = 0
    for q in m["pieces"][:n0]:
        if q.get("band", -1) in (1, 2) and q["kind"] == "block" and \
                any(blend_strips.pdist(blend_strips.span(q), x, z) < r for x, z in spots):
            q["band"] = -1
            n += 1
    if n:
        mp.write_text(json.dumps(m, separators=(",", ":")))
    return n


def one(seed, menu=False, layout="city"):
    LY = LAYOUTS[layout]
    out_rel = LY["out"]
    out_dir = ROOT / out_rel
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    src = LY["name"].format(seed=seed)
    dst = f"{src}_gear"
    verdict = {"seed": seed, "layout": layout}
    env = {"GB_STRIP_BOXES": os.environ.get("GB_STRIP_BOXES", "480"),
           "GB_STRIP_VARY": os.environ.get("GB_STRIP_VARY", "1")}   # (varied connectors: strips.py)
    rc = sh(["python3", "-I"] + [a.format(seed=seed) for a in LY["build"]], env=env, timeout=3000,
            log=str(out_dir / f"{seed}_build.log"))
    if rc != 0 or not (ROOT / f"data/maps/{src}.json").exists():
        verdict["result"] = f"build failed (rc {rc})"
        return finish(seed, verdict, t0, out_dir)
    routes = json.loads((ROOT / f"tests/{src}_routes.json").read_text())
    verdict["pieces"] = [p["kind"] for p in routes.get("_meta", {}).get("pieces", [])]
    # the strips' cleared corridors filled with towers like the city's (owner: "i can really notice
    # the set pieces super easily"), before the shift world dresses the result
    if LY["blend"]:
        blend_strips.main(src, src)
    # slide chutes on up to two of the line's drops: where Redline is reached (red_chutes.py)
    verdict["chutes"] = len(red_chutes.main(src, 2))
    shift_props.main(src, dst)
    mp = ROOT / f"data/maps/{dst}.json"
    m = json.loads(mp.read_text())
    m["bands_override"] = BANDS
    mp.write_text(json.dumps(m, separators=(",", ":")))
    tr1 = bot(dst, f"{out_rel}/{seed}_trace.json")
    if tr1 and not all(r.get("done") for r in tr1["routes"].values()):
        # The city's own gear bodies were planned for the old bands (Drift to 14 m/s): a runner
        # reaching a Drift-only roof at 13.5 m/s can't be in Drift and falls through (8149). Clear
        # only the ones a failed route fell at (most hold, and they are much of a city's yellow:
        # clearing them all left 8151 / 8152 one yellow roof each), then run the bot again.
        cleared = clear_failed_bodies(dst, tr1, routes)
        verdict["city_bodies_cleared"] = cleared
        if cleared:
            tr1 = bot(dst, f"{out_rel}/{seed}_trace.json")
    if not tr1 or not all(r.get("done") for r in tr1["routes"].values()):
        verdict["result"] = "the bot fails a route before the gear layer"
        verdict["before"] = metrics(tr1, m) if tr1 else None
        return finish(seed, verdict, t0, out_dir)
    chosen = gear_layer.main(dst, f"{out_rel}/{seed}_trace.json", 40)
    m = json.loads(mp.read_text())
    bands = {g: sum(1 for p in m["pieces"] if p.get("band", -1) == g) for g in (1, 2)}
    verdict["gear_roofs"] = {"drift": bands[1], "rush": bands[2], "added": len(chosen)}
    tr2 = bot(dst, f"{out_rel}/{seed}_verify.json")
    if not tr2:
        verdict["result"] = "verify run wrote nothing"
        return finish(seed, verdict, t0, out_dir)
    met = metrics(tr2, m)
    worst = max(v["max_empty"] for v in met.values())
    if worst > MAX_EMPTY and all(v["done"] for v in met.values()):
        # Too long without a gear moment somewhere: a second gear layer from the verify run, taking
        # roofs the line touches more briefly (a landing and a jump), then verify again.
        more = gear_layer.main(dst, f"{out_rel}/{seed}_verify.json", 60, FILL_SAMPLES, FILL_SLACK)
        if more:
            m = json.loads(mp.read_text())
            bands = {g: sum(1 for p in m["pieces"] if p.get("band", -1) == g) for g in (1, 2)}
            verdict["gear_roofs"] = {"drift": bands[1], "rush": bands[2], "added": len(chosen) + len(more), "fill": len(more)}
            tr3 = bot(dst, f"{out_rel}/{seed}_verify.json")
            if tr3:
                met = metrics(tr3, m)
                worst = max(v["max_empty"] for v in met.values())
    verdict["routes"] = met
    ok = all(v["done"] for v in met.values()) and worst <= MAX_EMPTY and balanced(bands)
    verdict["max_empty"] = worst
    verdict["result"] = "KEEP" if ok else "reject: " + ", ".join(
        x for x, bad in [("a route fails", not all(v["done"] for v in met.values())),
                         (f"{worst} s without a gear moment", worst > MAX_EMPTY),
                         (f"drift {bands[1]} / rush {bands[2]}", not balanced(bands))] if bad)
    if ok and menu:
        (add_menu_nyc if layout == "nyc" else add_menu)(seed, dst, verdict)
    for f in (f"{seed}_trace.json", f"{seed}_verify.json"):   # keep the verdict, not the 5 MB traces
        (out_dir / f).unlink(missing_ok=True)
    return finish(seed, verdict, t0, out_dir)


def finish(seed, verdict, t0, out_dir=OUT):
    verdict["minutes"] = round((time.time() - t0) / 60, 1)
    (out_dir / f"{seed}.json").write_text(json.dumps(verdict, indent=1))
    print(f"{seed}: {verdict['result']}  pieces {verdict.get('pieces')}  roofs {verdict.get('gear_roofs')}  "
          f"max_empty {verdict.get('max_empty')}  ({verdict['minutes']} min)", flush=True)
    return verdict


def rescue(seed, menu=False):
    """A built city that missed only on its gaps: run the bot, add the second gear layer, verify."""
    t0 = time.time()
    dst = f"city_{seed}_gear"
    mp = ROOT / f"data/maps/{dst}.json"
    verdict = json.loads((OUT / f"{seed}.json").read_text())
    tr = bot(dst, f"qa/out/gearcity/{seed}_verify.json")
    if not tr or not all(r.get("done") for r in tr["routes"].values()):
        verdict["result"] = "rescue: a route fails"
        return finish(seed, verdict, t0)
    more = gear_layer.main(dst, f"qa/out/gearcity/{seed}_verify.json", 60, FILL_SAMPLES, FILL_SLACK)
    m = json.loads(mp.read_text())
    bands = {g: sum(1 for p in m["pieces"] if p.get("band", -1) == g) for g in (1, 2)}
    verdict["gear_roofs"] = {"drift": bands[1], "rush": bands[2], "fill": len(more)}
    tr2 = bot(dst, f"qa/out/gearcity/{seed}_verify.json")
    met = metrics(tr2, m) if tr2 else {}
    worst = max((v["max_empty"] for v in met.values()), default=99.0)
    ok = bool(met) and all(v["done"] for v in met.values()) and worst <= MAX_EMPTY and balanced(bands)
    verdict["routes"], verdict["max_empty"] = met, worst
    verdict["result"] = "KEEP (rescued)" if ok else f"rescue failed: {worst} s, drift {bands[1]} / rush {bands[2]}"
    if ok and menu:
        add_menu(seed, dst, verdict)
    (OUT / f"{seed}_verify.json").unlink(missing_ok=True)
    return finish(seed, verdict, t0)


def add_menu(seed, dst, verdict):
    rp = ROOT / "data/routes.json"
    rs = json.loads(rp.read_text())
    path = f"res://data/maps/{dst}.json"
    if not any(r["path"] == path for r in rs):
        kinds = ", ".join(verdict.get("pieces") or []) or "no pieces"
        line = f"Generated gear city: {kinds}. Yellow and purple roofs, a city that answers every shift."
        if verdict.get("chutes"):
            line += " A slide chute into Redline."
        rs.append({"name": f"Gear City {seed} (shift world)", "path": path, "line": line,
                   "bands": [0, 1, 2, 3] if verdict.get("chutes") else [0, 1, 2],
                   "menu": "city"})     # (the title's random City pool)
        rp.write_text(json.dumps(rs, indent=1) + "\n")


def add_menu_nyc(seed, dst, verdict):
    """A kept Noir Streets district on the menu (the tutorial pool: the owner plays it straight off)."""
    rp = ROOT / "data/routes.json"
    rs = json.loads(rp.read_text())
    path = f"res://data/maps/{dst}.json"
    if not any(r["path"] == path for r in rs):
        line = ("Noir streets: up the avenue in Rush over the street-works plates, vault the jam, into the cross "
                "street, up the fire escape, over the walk-up roofs and down into the next avenue.")
        if verdict.get("chutes"):
            line += " A slide chute into Redline."
        rs.append({"name": f"Noir Streets {seed}", "path": path, "line": line,
                   "bands": [0, 1, 2, 3] if verdict.get("chutes") else [0, 1, 2], "menu": "tutorial"})
        rp.write_text(json.dumps(rs, indent=1) + "\n")


if __name__ == "__main__":
    if "--rescue" in sys.argv:
        for a in sys.argv[1:]:
            if not a.startswith("--"):
                rescue(int(a), "--menu" in sys.argv)
        sys.exit(0)
    menu = "--menu" in sys.argv
    layout = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--layout=")), "city")
    for a in sys.argv[1:]:
        if not a.startswith("--"):
            one(int(a), menu, layout)
