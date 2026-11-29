"""Gear Beats acceptance, measured by the route bot (docs/GEAR_BEATS.md): builds a piece city
(city_build --pieces) and runs it in the game, then keeps or rejects each piece.

    python3 -I tools/procgen/measure_pieces.py 8105 [8106 ...] [--sloppy 6] [--no-build]

A piece k is ACCEPTED when
  - the ace on r1 beats the ace on r_safe by at least 1.0 s over the piece's window: with one
    piece in the city, r_safe - r1; with several, r1_no<k> - r1 (the same fast line with only
    piece k's stretch run the old way). Both are recorded (bot noise between them ~0.1 s);
  - the hold control (policy hold, PIECE=k: the gear held through the piece, no shift) fails on
    r1 or is at least 1.0 s slower than the ace: the shift is forced;
and the city: the ace finishes every route, sloppy (SCORE_POLICIES sloppy:N) finishes r1 above
0%, steady finishes r_safe. Writes qa/out/pieces/city_<seed>.json (and the plan's predicted
savings beside the measured ones, for the planner's cost model). Godot runs headless with a
1500 s alarm per run; the score files go to qa/out/pieces/ (never data/ or tests/ beyond the
81xx city files city_build writes)."""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "qa/out/pieces"
GODOT = os.environ.get("GODOT", "godot")
SAVE = 1.0
HOLD_LOSS = 1.0


def godot(name, out, **env):
    e = dict(os.environ, SCORE_MAP=name, SCORE_OUT=f"res://qa/out/pieces/{out}.json", **env)
    e.setdefault("SCORE_EDGES", "0")     # (nothing here reads the edge scan)
    log = OUT / f"{out}.log"
    with open(log, "w") as f:
        subprocess.run(["perl", "-e", "alarm shift; exec @ARGV", "1500", GODOT, "--headless", "--fixed-fps", "120",
                        "--path", ".", "res://tests/test_main.tscn", "--", "--test=score"], cwd=ROOT, env=e,
                       stdout=f, stderr=subprocess.STDOUT)
    p = OUT / f"{out}.json"
    return json.loads(p.read_text()) if p.exists() else None


def measure(seed, sloppy=6, build=True):
    name = f"city_{seed}"
    OUT.mkdir(parents=True, exist_ok=True)
    if build:
        r = subprocess.run([sys.executable, "-I", str(ROOT / "tools/procgen/city_build.py"), str(seed), "--pieces"],
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            return {"seed": seed, "error": (r.stdout + r.stderr)[-800:]}
    routes = json.loads((ROOT / f"tests/{name}_routes.json").read_text())
    meta = routes["_meta"]
    pieces = meta.get("pieces", [])
    rnames = [k for k in routes if not k.startswith("_")]
    ace = godot(name, f"{name}_ace", SCORE_POLICIES="")
    out = {"seed": seed, "pieces": [], "routes": {}, "times_plan": meta.get("times")}
    if ace is None:
        out["error"] = "no ace run"
        return out
    for r in rnames:
        a = ace["routes"].get(r, {})
        out["routes"][r] = {"done": a.get("done"), "secs": a.get("secs"), "wp": a.get("wp"), "of": a.get("of")}
    pol = godot(name, f"{name}_pol", SCORE_ACE="0", SCORE_ROUTES="r1,r_safe" if pieces else "r1",
                SCORE_POLICIES=f"sloppy:{sloppy},steady:1")
    if pol is not None:
        for pname, per in pol["policies"].items():
            for r, runs in per.items():
                out.setdefault("policies", {}).setdefault(pname, {})[r] = sum(1 for x in runs if x["done"]) / max(1, len(runs))
    t1 = out["routes"].get("r1", {}).get("secs")
    for pc in pieces:
        k = pc["k"]
        no = out["routes"].get(f"r1_no{k}", {})
        hold = godot(name, f"{name}_hold{k}", SCORE_ACE="0", SCORE_ROUTES="r1", SCORE_POLICIES="hold:1", PIECE=str(k))
        h = (hold or {}).get("policies", {}).get("hold", {}).get("r1", [{}])[0]
        r1ok = out["routes"]["r1"].get("done")
        sv_no = (no.get("secs") - t1) if (no.get("done") and r1ok) else None
        rs = out["routes"].get("r_safe", {})
        sv_safe = (rs.get("secs") - t1) if (rs.get("done") and r1ok) else None
        # the stated rule: r1 against r_safe over the piece's window. One piece: the whole routes
        # differ only there. Several: r1_no<k> runs every other piece too, so only k's window differs.
        saved = sv_safe if len(pieces) == 1 else sv_no
        hold_loss = None if not h.get("done") else h["secs"] - t1
        forced = (not h.get("done", False)) or (hold_loss is not None and hold_loss >= HOLD_LOSS)
        ok = saved is not None and saved >= SAVE and forced
        out["pieces"].append({"k": k, "kind": pc["kind"], "variant": pc["variant"], "moment": pc["moment"],
                              "active": pc["active"], "arrival": pc["arrival"], "t0": pc["t0"],
                              "plan_save": pc["t_save"], "bot_save": None if saved is None else round(saved, 2),
                              "bot_save_vs_safe": None if sv_safe is None else round(sv_safe, 2),
                              "bot_save_vs_no_k": None if sv_no is None else round(sv_no, 2),
                              "hold_done": h.get("done"), "hold_loss": None if hold_loss is None else round(hold_loss, 2),
                              "hold_wp": f"{h.get('wp')}/{h.get('of')}", "forced": forced, "accepted": ok})
    out["ace_all"] = all(v.get("done") for v in out["routes"].values())
    out["accepted"] = sum(1 for p in out["pieces"] if p["accepted"])
    (OUT / f"{name}.json").write_text(json.dumps(out, indent=1))
    tally()
    return out


def tally():
    """qa/out/pieces/accepted_kinds.json: bot-accepted pieces per kind over every measured city
    (modules.pick_queue tries the kinds with fewest first)."""
    acc = {}
    for f in OUT.glob("city_*.json"):
        if not f.stem[5:].isdigit():
            continue                # (the score files beside: city_N_ace.json ...)
        try:
            o = json.loads(f.read_text())
        except Exception:       # noqa: BLE001
            continue
        for p in o.get("pieces", []):
            if p.get("accepted"):
                acc[p["kind"]] = acc.get(p["kind"], 0) + 1
    (OUT / "accepted_kinds.json").write_text(json.dumps(acc, indent=1, sort_keys=True))


def line(o):
    if "error" in o:
        return f"city {o['seed']}: ERROR {o['error'][-300:]}"
    rs = " ".join(f"{r}:{'ok' if v['done'] else 'X'}{v['secs']}" for r, v in o["routes"].items())
    pol = o.get("policies", {})
    ps = "; ".join(f"#{p['k']} {p['kind']}/{p['variant']} {p['moment']} {p['arrival']}->{p['active']} plan -{p['plan_save']}s "
                   f"bot -{p['bot_save']}s (safe {p['bot_save_vs_safe']}, no_k {p['bot_save_vs_no_k']}) hold {'ok+' + str(p['hold_loss']) if p['hold_done'] else 'FAIL ' + p['hold_wp']} "
                   f"{'ACCEPT' if p['accepted'] else 'reject'}" for p in o["pieces"])
    return (f"city {o['seed']}: {o['accepted']}/{len(o['pieces'])} accepted; ace all {o['ace_all']}; "
            f"sloppy r1 {pol.get('sloppy', {}).get('r1')} steady r_safe {pol.get('steady', {}).get('r_safe')}\n  {rs}\n  {ps}")


if __name__ == "__main__":
    a = sys.argv[1:]
    sl = int(a[a.index("--sloppy") + 1]) if "--sloppy" in a else 6
    seeds = [int(x) for x in a if x.isdigit() and (a.index(x) == 0 or a[a.index(x) - 1] != "--sloppy")]
    for s in seeds:
        print(line(measure(s, sl, build="--no-build" not in a)), flush=True)
