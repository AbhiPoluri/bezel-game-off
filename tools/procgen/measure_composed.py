"""The composed cities' acceptance (tools/procgen/composed.py), measured by the frame-stepped route
bot, at most two godot processes at once:

    python3 -I tools/procgen/measure_composed.py easy [--sloppy 8] [--only ace,hold,pol]

Per city: the ace finishes r1 (and r_safe and every r1_no<k>); per piece k, r1_no<k> - r1 >= 1.0 s
(the Piston: 0.6 s, its fixture's own measured margin); the hold control (PIECE=k, the gear held
through piece k) fails on r1 or loses time; sloppy finishes r1 above 0%. Writes
qa/out/composed/gear_city_<name>.json and prints a table row per piece."""
import concurrent.futures as CF
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "qa/out/composed"
GODOT = os.environ.get("GODOT", "godot")
SAVE = {"piston": 0.6}
SAVE_MIN = 1.0


def godot(name, out, **env):
    e = dict(os.environ, SCORE_MAP=name, SCORE_OUT=f"res://qa/out/composed/{out}.json", **env)
    p = OUT / f"{out}.json"
    if p.exists():
        p.unlink()
    with open(OUT / f"{out}.log", "w") as f:
        subprocess.run(["perl", "-e", "alarm shift; exec @ARGV", "1500", GODOT, "--headless", "--fixed-fps", "120",
                        "--path", ".", "res://tests/test_main.tscn", "--", "--test=score"], cwd=ROOT, env=e,
                       stdout=f, stderr=subprocess.STDOUT)
    return json.loads(p.read_text()) if p.exists() else None


def measure(city, sloppy=8, only=("ace", "hold", "pol")):
    name = f"gear_city_{city}"
    OUT.mkdir(parents=True, exist_ok=True)
    routes = json.loads((ROOT / f"tests/{name}_routes.json").read_text())
    pieces = routes["_meta"]["pieces"]
    jobs = {}
    with CF.ThreadPoolExecutor(max_workers=2) as ex:
        if "ace" in only:
            jobs["ace"] = ex.submit(godot, name, f"{name}_ace", SCORE_POLICIES="")
        if "pol" in only:
            jobs["pol"] = ex.submit(godot, name, f"{name}_pol", SCORE_ACE="0", SCORE_ROUTES="r1",
                                    SCORE_POLICIES=f"sloppy:{sloppy}")
        if "hold" in only:
            for pc in pieces:
                k = pc["k"]
                jobs[f"hold{k}"] = ex.submit(godot, name, f"{name}_hold{k}", SCORE_ACE="0", SCORE_ROUTES="r1",
                                             SCORE_POLICIES="hold:1", PIECE=str(k))
        res = {k: f.result() for k, f in jobs.items()}
    prev = OUT / f"{name}.json"
    out = json.loads(prev.read_text()) if prev.exists() and set(only) != {"ace", "hold", "pol"} else {}
    out["city"] = city
    if res.get("ace"):
        out["routes"] = {r: {"done": v["done"], "secs": round(v["secs"], 2), "wp": v["wp"], "of": v["of"]}
                         for r, v in res["ace"]["routes"].items()}
    if res.get("pol"):
        runs = res["pol"]["policies"]["sloppy"]["r1"]
        out["sloppy"] = {"done": sum(1 for x in runs if x["done"]), "of": len(runs),
                         "deaths_wp": [x["wp"] for x in runs if not x["done"]]}
    for pc in pieces:
        k = pc["k"]
        h = res.get(f"hold{k}")
        if h:
            row = h["policies"]["hold"]["r1"][0]
            out.setdefault("hold", {})[str(k)] = {"done": row["done"], "secs": round(row["secs"], 2),
                                                 "wp": f"{row['wp']}/{row['of']}", "held": row.get("held")}
    rs = out.get("routes", {})
    t1 = rs.get("r1", {}).get("secs") if rs.get("r1", {}).get("done") else None
    out["pieces"] = []
    for pc in pieces:
        k = pc["k"]
        no = rs.get(f"r1_no{k}", {})
        save = round(no["secs"] - t1, 2) if t1 is not None and no.get("done") else None
        h = out.get("hold", {}).get(str(k), {})
        loss = round(h["secs"] - t1, 2) if h.get("done") and t1 is not None else None
        bar = SAVE.get(pc["kind"], SAVE_MIN)
        forced = h != {} and (not h.get("done") or (loss is not None and loss > 0.05))
        out["pieces"].append(dict(pc, save=save, bar=bar, hold=("FAIL " + h.get("wp", "?")) if h and not h.get("done") else
                                  (f"+{loss:.2f} s" if loss is not None else "?"), forced=forced,
                                  ok=save is not None and save >= bar and forced))
    out["ace"] = t1
    out["ace_all"] = all(v["done"] for v in rs.values()) if rs else None
    sl = out.get("sloppy")
    out["accepted"] = bool(t1 and all(p["ok"] for p in out["pieces"]) and sl and sl["done"] > 0)
    prev.write_text(json.dumps(out, indent=1))
    return out


def show(o):
    rs = o.get("routes", {})
    print(f"{o['city']}: ace r1 {o.get('ace')} s; all routes {o.get('ace_all')}; sloppy {o.get('sloppy')}; ACCEPTED {o['accepted']}")
    print("  " + "  ".join(f"{r}:{'ok' if v['done'] else 'X'}{v['secs']}({v['wp']}/{v['of']})" for r, v in rs.items()))
    for p in o["pieces"]:
        print(f"  #{p['k']} {p['kind']}/{p['variant']:8s} {p['moment']:36s} {p['shift']:32s} save {p['save']} (bar {p['bar']}) "
              f"hold {p['hold']} {'OK' if p['ok'] else 'no'}")


if __name__ == "__main__":
    a = sys.argv[1:]
    sl = int(a[a.index("--sloppy") + 1]) if "--sloppy" in a else 8
    only = tuple(a[a.index("--only") + 1].split(",")) if "--only" in a else ("ace", "hold", "pol")
    for c in [x for x in a if (ROOT / f"tests/gear_city_{x}_routes.json").exists()]:
        show(measure(c, sl, only))
