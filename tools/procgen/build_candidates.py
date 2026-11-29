"""Build and verify candidate building redesigns for sample seeds using the exact gear_city.py
pipeline and verdict rules, writing only to new candidate map names (city_<seed>_<cand>.json)
and never touching shipped maps or data/routes.json.

    python3 -I tools/procgen/build_candidates.py --seeds=8148,8202 --cands=candA,candB,candC,candD
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/procgen"))
import arch_candidates  # noqa: E402
import blend_strips  # noqa: E402
import gear_city  # noqa: E402
import gear_layer  # noqa: E402
import map_pack  # noqa: E402
import red_chutes  # noqa: E402
import shift_props  # noqa: E402

LOCK = "/tmp/bezel_godot.lock"
NEON_HOME = "/tmp/claude-501/neon_home"
GODOT = os.environ.get("GODOT", "godot")
OUT = ROOT / "qa/out/neon_buildings/verdicts"


class Lock:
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
                time.sleep(2)

    def __exit__(self, *a):
        if self.mine:
            os.rmdir(self.path)
            self.mine = False


def free_gb():
    st = os.statvfs(str(ROOT))
    return st.f_bavail * st.f_frsize / 1e9


def run_bot(map_name, out_rel):
    """Run every route of map_name in a single locked headless Godot process (machine-safe)."""
    if free_gb() < 10.0:
        sys.exit("free disk under 10 GB: stopping")
    os.makedirs(NEON_HOME, exist_ok=True)
    p = ROOT / out_rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    names = [k for k in json.loads((ROOT / f"tests/{map_name}_routes.json").read_text()) if not k.startswith("_")]
    e = dict(os.environ, HOME=NEON_HOME, SCORE_MAP=map_name, SCORE_OUT=f"res://{out_rel}",
             SCORE_POLICIES="", SCORE_EDGES="0", SCORE_ROUTES=",".join(names))
    log_path = str(p) + ".log"
    cmd = ["perl", "-e", "alarm shift; exec @ARGV", "1800", GODOT, "--headless", "--fixed-fps",
           "120", "--path", ".", "res://tests/test_main.tscn", "--", "--test=score"]
    with Lock(LOCK):
        with open(log_path, "w") as lf:
            pr = subprocess.Popen(cmd, cwd=ROOT, env=e, stdout=lf, stderr=subprocess.STDOUT)
            try:
                pr.wait()
            finally:
                if pr.poll() is None:
                    pr.terminate()
                    pr.wait()
    return json.loads(p.read_text()) if p.exists() else None


def measure_map(map_path):
    m = map_pack.load(map_path)
    pcs = m["pieces"]
    kinds = {}
    for q in pcs:
        k = q["kind"]
        kinds[k] = kinds.get(k, 0) + 1
    bzm = map_pack.encode(m)
    # Round-trip check
    ref = json.loads(json.dumps(m))
    for p in ref["pieces"]:
        if p.get("kind") == "windows" and not p.get("lit", 0) and "seed" in p:
            p["seed"] = map_pack.seed_for(p.get("id"))
    ok_rt = map_pack._same(map_pack.decode(bzm), ref)
    return {
        "pieces": len(pcs),
        "kinds": kinds,
        "bzm_bytes": len(bzm),
        "bzm_kb": round(len(bzm) / 1024.0, 2),
        "bzm_roundtrip_ok": ok_rt,
    }


def build_one(seed, cand):
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    raw = f"city_{seed}_{cand}_raw"
    dst = f"city_{seed}_{cand}"
    verdict = {"seed": seed, "cand": cand, "map": dst}

    env = dict(os.environ, GB_STRIP_BOXES="480", GB_STRIP_VARY="1", BEZEL_ARCH_CAND=cand)
    os.environ["BEZEL_ARCH_CAND"] = cand
    build_log = OUT / f"{seed}_{cand}_build.log"
    rc = gear_city.sh(["python3", "-I", "tools/procgen/city_build.py", str(seed), "--pieces", f"--name={raw}"],
                      env=env, timeout=1800, log=str(build_log))
    if rc != 0 or not (ROOT / f"data/maps/{raw}.json").exists():
        verdict["result"] = f"build failed (rc {rc})"
        (OUT / f"{seed}_{cand}.json").write_text(json.dumps(verdict, indent=2))
        print(f"{dst}: FAILED build rc={rc}", flush=True)
        return verdict

    try:
        routes = json.loads((ROOT / f"tests/{raw}_routes.json").read_text())
        verdict["pieces_meta"] = [p["kind"] for p in routes.get("_meta", {}).get("pieces", [])]
        # Verify routes are byte-identical to shipped city_<seed>_gear (before red_chutes/gear_layer)
        blend_strips.main(raw, raw)
        verdict["chutes"] = len(red_chutes.main(raw, 2))
        shift_props.main(raw, dst)
    finally:
        (ROOT / f"data/maps/{raw}.json").unlink(missing_ok=True)
        (ROOT / f"tests/{raw}_routes.json").unlink(missing_ok=True)

    mp = ROOT / f"data/maps/{dst}.json"
    rp = ROOT / f"tests/{dst}_routes.json"
    m = json.loads(mp.read_text())
    routes = json.loads(rp.read_text())
    m["bands_override"] = gear_city.BANDS
    mp.write_text(json.dumps(m, separators=(",", ":")))

    # Check route waypoints match shipped city_<seed>_gear_routes.json identically!
    shipped_rp = ROOT / f"tests/city_{seed}_gear_routes.json"
    if shipped_rp.exists():
        shipped_routes = json.loads(shipped_rp.read_text())
        rkeys = [k for k in routes if not k.startswith("_")]
        skeys = [k for k in shipped_routes if not k.startswith("_")]
        verdict["routes_identical_to_shipped"] = (rkeys == skeys and all(routes[k] == shipped_routes[k] for k in rkeys))

    tr_rel = f"qa/out/neon_buildings/verdicts/{seed}_{cand}_trace.json"
    vf_rel = f"qa/out/neon_buildings/verdicts/{seed}_{cand}_verify.json"

    tr1 = run_bot(dst, tr_rel)
    if tr1 and not all(r.get("done") for r in tr1["routes"].values()):
        cleared = gear_city.clear_failed_bodies(dst, tr1, routes)
        verdict["city_bodies_cleared"] = cleared
        if cleared:
            tr1 = run_bot(dst, tr_rel)
    if not tr1 or not all(r.get("done") for r in tr1["routes"].values()):
        verdict["result"] = "the bot fails a route before the gear layer"
        verdict["before"] = gear_city.metrics(tr1, m) if tr1 else None
        verdict["minutes"] = round((time.time() - t0) / 60.0, 2)
        (OUT / f"{seed}_{cand}.json").write_text(json.dumps(verdict, indent=2))
        print(f"{dst}: FAIL before gear layer: {verdict['before']}", flush=True)
        return verdict

    chosen = gear_layer.main(dst, tr_rel, 40)
    m = json.loads(mp.read_text())
    # Add candidate-specific architectural accents on the gear buildings (clear of routes)
    acc_n = arch_candidates.add_gear_accents(cand, m, routes, seed)
    mp.write_text(json.dumps(m, separators=(",", ":")))
    verdict["gear_accent_pieces"] = acc_n

    bands = {g: sum(1 for p in m["pieces"] if p.get("band", -1) == g) for g in (1, 2)}
    verdict["gear_roofs"] = {"drift": bands[1], "rush": bands[2], "added": len(chosen)}

    tr2 = run_bot(dst, vf_rel)
    if not tr2:
        verdict["result"] = "verify run wrote nothing"
        (OUT / f"{seed}_{cand}.json").write_text(json.dumps(verdict, indent=2))
        return verdict
    met = gear_city.metrics(tr2, m)
    worst = max(v["max_empty"] for v in met.values())
    if worst > gear_city.MAX_EMPTY and all(v["done"] for v in met.values()):
        more = gear_layer.main(dst, vf_rel, 60, gear_city.FILL_SAMPLES, gear_city.FILL_SLACK)
        if more:
            m = json.loads(mp.read_text())
            acc_n2 = arch_candidates.add_gear_accents(cand, m, routes, seed)
            mp.write_text(json.dumps(m, separators=(",", ":")))
            verdict["gear_accent_pieces"] += acc_n2
            bands = {g: sum(1 for p in m["pieces"] if p.get("band", -1) == g) for g in (1, 2)}
            verdict["gear_roofs"] = {"drift": bands[1], "rush": bands[2], "added": len(chosen) + len(more), "fill": len(more)}
            tr3 = run_bot(dst, vf_rel)
            if tr3:
                met = gear_city.metrics(tr3, m)
                worst = max(v["max_empty"] for v in met.values())

    verdict["routes"] = met
    ok = all(v["done"] for v in met.values()) and worst <= gear_city.MAX_EMPTY and gear_city.balanced(bands)
    verdict["max_empty"] = worst
    verdict["result"] = "KEEP" if ok else "reject: " + ", ".join(
        x for x, bad in [
            ("a route fails", not all(v["done"] for v in met.values())),
            (f"{worst} s without a gear moment", worst > gear_city.MAX_EMPTY),
            (f"drift {bands[1]} / rush {bands[2]}", not gear_city.balanced(bands)),
        ] if bad)
    verdict["size"] = measure_map(mp)
    base_mp = ROOT / f"data/maps/city_{seed}_gear.json"
    if base_mp.exists():
        base_sz = measure_map(base_mp)
        verdict["baseline_size"] = base_sz
        verdict["delta_pieces_pct"] = round((verdict["size"]["pieces"] / base_sz["pieces"] - 1.0) * 100.0, 1)
        verdict["delta_bzm_pct"] = round((verdict["size"]["bzm_bytes"] / base_sz["bzm_bytes"] - 1.0) * 100.0, 1)
    verdict["minutes"] = round((time.time() - t0) / 60.0, 2)
    # Clean up large traces
    for f in (tr_rel, vf_rel):
        (ROOT / f).unlink(missing_ok=True)
    (OUT / f"{seed}_{cand}.json").write_text(json.dumps(verdict, indent=2))
    print(f"{dst}: {verdict['result']}  routes_same={verdict.get('routes_identical_to_shipped')}  "
          f"pieces={verdict['size']['pieces']} ({verdict.get('delta_pieces_pct', 0):+.1f}%)  "
          f"bzm={verdict['size']['bzm_kb']}KB ({verdict.get('delta_bzm_pct', 0):+.1f}%)  "
          f"roofs={verdict['gear_roofs']}  max_empty={worst}  ({verdict['minutes']} min)", flush=True)
    return verdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="8148,8202")
    ap.add_argument("--cands", default="candA,candB,candC,candD")
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",") if s]
    cands = [c for c in a.cands.split(",") if c]
    results = []
    for cand in cands:
        for seed in seeds:
            results.append(build_one(seed, cand))
    (OUT / "summary.json").write_text(json.dumps(results, indent=2))
    print("=== SUMMARY ===")
    for r in results:
        sz = r.get("size", {})
        print(f"  {r['map']:18s} {r['result']:10s} pieces={sz.get('pieces')} ({r.get('delta_pieces_pct', 0):+.1f}%) "
              f"bzm={sz.get('bzm_kb')}KB ({r.get('delta_bzm_pct', 0):+.1f}%) routes_same={r.get('routes_identical_to_shipped')}")


if __name__ == "__main__":
    main()
