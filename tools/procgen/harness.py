"""The level harness (docs/HARNESS.md; after Recursive Game Creator, arXiv 2610.08621): the loop
Designer -> Builder -> Player -> Reviewer, run on a fixed bench of seeds so generator versions
can be compared like benchmark rounds (@1, @2, ...).

  Designer   the owner's preference record (data/procgen/preferences.json) and the reviewer's
             revision goals (qa/out/harness/review_*.md) -> the next generator change (by hand)
  Builder    tools/procgen/city.py (plan) + tools/procgen/city_build.py (map, waypoints)
  Player     the route bot in the real game with play styles (tests/score_test.gd,
             SCORE_POLICIES): ace, sloppy, steady
  Reviewer   tools/procgen/review.py: rubric score, failures, where play styles stopped,
             A/B retention against data/procgen/retained.json

    python3 -I tools/procgen/harness.py bench [--tag r3] [--variants 3]   # plan-level bench round
    python3 -I tools/procgen/harness.py play 24 [31 ...]                  # build + Player + review
    python3 -I tools/procgen/harness.py best 24 --variants 4             # best variant of a seed

A seed's variants: variant 0 is the seed itself; variant v is seed + 1000 v (another city, named
by that number: City 1024 is seed 24's variant 1). The bench round's score is the mean reviewer score over the bench seeds (each at
its best variant) with the share that meet every explicit floor; a generator change is kept if
the round's score goes up (qa/out/harness/bench.jsonl keeps every round).
"""
import json
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
import city as C  # noqa: E402
import review as R  # noqa: E402

BENCH = [1, 3, 4, 6, 9, 10, 13, 21, 24, 25, 26, 27]
OUT = ROOT / "qa/out/harness"


def write_plan(seed, name=None, pieces=False):
    """city.py's main for one seed (plan json + png), under the name city_<name> (pieces: Gear
    Beats set pieces stamped, their records in the plan)."""
    c, g, start, goal, found, BR = C.make(seed, pieces=pieces)
    name = name or seed
    C.OUT.mkdir(parents=True, exist_ok=True)
    if found:
        C.draw(c, g, start, goal, found, C.OUT / f"city_{name}.png", BR)
    data = {"seed": seed, "box": c.box, "sections": c.arcs, "branches": len(BR), "plan": c.plan, "log": c.log,
            "lots": [{"id": L.id, "x0": L.x0, "z0": L.z0, "x1": L.x1, "z1": L.z1, "h": L.h, "kind": L.kind, "zone": L.zone} for L in c.lots],
            "surfaces": [{"id": x.id, "kind": x.kind, "x0": x.x0, "z0": x.z0, "x1": x.x1, "z1": x.z1, "h": x.h, "bld": x.bld,
                          "band": x.band, "face": x.face} for x in c.surf],
            "start": start.id, "goal": goal.id if goal else None,
            "routes": [{"time": round(t, 2), "moves": [{"from": a, "to": e["to"], "move": e["move"], "gap": round(e["gap"], 2),
                                                         "dy": round(e["dy"], 2), "band": e["band"], "wall": e["wall"], "v": round(vt, 2)}
                                                        for e, vt, a in path]} for t, path in found]}
    if getattr(c, "pieces", None):
        import setpieces
        data["pieces"] = [setpieces.plan_json(p) for p in c.pieces]
    (C.OUT / f"city_{name}.json").write_text(json.dumps(data))
    return data


def explicit_ok(r):
    return all(p["kind"] != "explicit" for p in r["fails"])


def best_variant(seed, variants):
    """Plan every variant of a seed (variant v is seed + 1000 v, written as city_<that seed>),
    review each on plan evidence, return the best review."""
    best = None
    for v in range(variants):
        s = seed + 1000 * v
        write_plan(s)
        r = R.review(f"city_{s}", plan_only=True)
        r["variant"], r["actual_seed"] = v, s
        if best is None or r["score"] > best["score"]:
            best = r
    return best


def _plan_review(s, pieces=False):
    try:
        write_plan(s, pieces=pieces)
        r = R.review(f"city_{s}", plan_only=True)
    except Exception as ex:          # a generator crash is a zero, not a stopped round
        return {"actual_seed": s, "score": 0.0, "metrics": {}, "fails": [], "error": repr(ex)}
    r["actual_seed"] = s
    r["rows"] = None
    return r


def _plan_review_pieces(s):
    return _plan_review(s, pieces=True)


def bench(tag, variants, procs=4, seeds=None, pieces=False):
    from multiprocessing import Pool
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    t0 = time.time()
    seeds = seeds or BENCH
    jobs = [seed + 1000 * v for seed in seeds for v in range(variants)]
    with Pool(procs) as pool:
        res = dict(zip(jobs, pool.map(_plan_review_pieces if pieces else _plan_review, jobs, chunksize=1)))
    for seed in seeds:
        cands = [res[seed + 1000 * v] for v in range(variants)]
        r = max(cands, key=lambda x: x["score"])
        r["variant"] = (r["actual_seed"] - seed) // 1000
        m = r["metrics"]
        rows.append({"seed": seed, "variant": r["variant"], "actual": r["actual_seed"], "score": r["score"], "explicit_ok": explicit_ok(r),
                     "routes": m.get("routes", 0), "fails": [p["id"] for p in r["fails"]], "error": r.get("error"),
                     "set_pieces": m.get("set_pieces"), "forced_shifts": m.get("forced_shifts")})
        print(f"  seed {seed:3d} v{r['variant']}  score {r['score']:5.1f}  routes {m.get('routes', 0)}  fails {[p['id'] for p in r['fails']]}", flush=True)
    mean = round(sum(x["score"] for x in rows) / len(rows), 1)
    two = sum(1 for x in rows if x["routes"] >= 2) / len(rows)
    ok = sum(1 for x in rows if x["explicit_ok"]) / len(rows)
    sp = sum(x["set_pieces"] or 0 for x in rows)
    fs = sum(x["forced_shifts"] or 0 for x in rows)
    print(f"set_pieces {sp} (in {sum(1 for x in rows if x['set_pieces'])} cities), forced_shifts {fs}")
    rec = {"tag": tag, "time": time.strftime("%Y-%m-%d %H:%M"), "variants": variants, "mean": mean,
           "set_pieces": sp, "forced_shifts": fs, "seeds": seeds,
           "two_routes": round(two, 2), "explicit_ok": round(ok, 2), "secs": round(time.time() - t0), "rows": rows}
    with open(OUT / "bench.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    prev = [json.loads(x) for x in (OUT / "bench.jsonl").read_text().splitlines()[:-1]]
    last = prev[-1] if prev else None
    print(f"bench {tag}: mean {mean}  two+ routes {two:.0%}  explicit floors met {ok:.0%}" +
          (f"   (previous {last['tag']}: {last['mean']}, {last['two_routes']:.0%})" if last else ""))
    return rec


def play(seed, policies="sloppy:6,steady:1"):
    """Builder (map + waypoints) -> Player (bot in the game, play styles) -> Reviewer."""
    name = f"city_{seed}"
    write_plan(seed)
    subprocess.run([sys.executable, "-I", str(ROOT / "tools/procgen/city_build.py"), str(seed)], check=True, cwd=ROOT)
    env = dict(os.environ, SCORE_MAP=name, SCORE_POLICIES=policies)
    log = OUT / f"score_{name}.log"
    with open(log, "w") as f:
        subprocess.run(["perl", "-e", "alarm shift; exec @ARGV", "1500", "godot", "--headless", "--fixed-fps", "120",
                        "--path", ".", "res://tests/test_main.tscn", "--", "--test=score"], cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
    r = R.review(name)
    (OUT / f"review_{name}.md").write_text(R.card(r))
    kept = R.retain(r)
    print(R.card(r) + f"\nretained: {kept}")
    return r


def main():
    a = sys.argv[1:]
    get = lambda k, d: a[a.index(k) + 1] if k in a else d
    if not a or a[0] == "bench":
        # --seeds 8101-8112 (new seeds have no variants: --variants 1) --pieces (Gear Beats)
        sd = get("--seeds", None)
        seeds = None
        if sd:
            lo, _, hi = sd.partition("-")
            seeds = list(range(int(lo), int(hi or lo) + 1))
        bench(get("--tag", time.strftime("r%m%d%H%M")), int(get("--variants", 1 if seeds else 3)),
              procs=int(get("--procs", 4)), seeds=seeds, pieces="--pieces" in a)
    elif a[0] == "play":
        for s in [x for x in a[1:] if x.isdigit()]:
            play(int(s))
    elif a[0] == "best":
        for s in [x for x in a[1:] if x.isdigit()]:
            r = best_variant(int(s), int(get("--variants", 4)))
            print(f"seed {s}: best variant {r['variant']} score {r['score']}")


if __name__ == "__main__":
    main()
