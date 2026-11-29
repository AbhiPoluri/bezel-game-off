"""The harness's Reviewer (docs/HARNESS.md; after Recursive Game Creator, arXiv 2610.08621): scores
a generated district against the owner's preference record (data/procgen/preferences.json) from
two kinds of evidence, the plan (qa/out/city/city_N.json: routes, moves, surfaces) and the
Player's runs in the real game (qa/out/score/city_N.json: the bot's trace and its play-style
trials), then compares it with the retained best (data/procgen/retained.json) and keeps the better.

    python3 -I tools/procgen/review.py 24 [31 ...]            # review; prints the card
    python3 -I tools/procgen/review.py 24 --plan-only         # plan evidence only (no bot run yet)
    python3 -I tools/procgen/review.py 24 --retain            # and keep it if it beats the retained best

Writes qa/out/harness/review_city_N.md: the scores, what failed and the revision goals (each
failing preference, its owner quote and what to change), for the next design round.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PREFS = ROOT / "data/procgen/preferences.json"
RETAINED = ROOT / "data/procgen/retained.json"
OUT = ROOT / "qa/out/harness"

# What to change when a preference fails (the Designer's starting point for the next round).
FIX = {
    "routes": "grow more bypasses (add_bypasses spans, competitive limit) or pick another seed",
    "alt_close": "bypass detours too long: tighten the detour length limit in add_bypasses",
    "jumps": "more alley widths in the 6.5-8.5 m class (City.ALLEYS) or a higher JUMP_MARGIN",
    "speed_gaps": "more level landings across 6.5-9 m (the speed-gap chance in heights())",
    "off_roof": "more facade sections / decks (facadize_all share, SECTIONS mix)",
    "gear": "more gear plans kept (design_gear margins) or more gear-only buildings",
    "gear_pieces": "more gear-only pieces on lines and branches",
    "no_staircase": "terraces: more vault steps, fewer 3.2 m climbs in a row; break climbs with drops",
    "length": "a longer lap (goal further round) or larger box",
    "moves": "denser lots on the line (smaller split sizes)",
    "branches": "more branch candidates (branches() slack)",
    "wallruns": "more wide alleys 10-15 m with a face beside them",
    "drops": "deeper rooftop descents (_profile down arcs)",
    "flow": "fewer dead stops (climbs) and sharp turns on the main line",
    "fair": "sloppy runs fail: widen the tightest landings / ease gaps at the margin",
    "bot_ok": "the bot fails a route: a modelled move that doesn't work in game; check the trace where it stopped",
}


def need_speed(gap, dy):
    """The slowest run-up speed whose measured jump (city.reach, with the planner's margin)
    clears gap to a landing dy higher: a jump needing 12.5+ m/s is a speed gap, level or not."""
    sys.path.insert(0, str(ROOT / "tools/procgen"))
    import city as C
    v = 6.0
    while v <= 15.2:
        if C.reach(v, dy) * C.JUMP_MARGIN >= gap:
            return v
        v += 0.25
    return 99.0


def plan_metrics(plan):
    S = {s["id"]: s for s in plan["surfaces"]}
    routes = plan.get("routes", [])
    m = {"routes": len(routes), "branches": plan.get("branches", 0)}
    if not routes:
        return m
    main = routes[0]
    mv = main["moves"]
    jumps = [x for x in mv if x["move"] in ("jump", "dropjump")]
    m["main_time"] = main["time"]
    m["moves"] = len(mv)
    m["long_jump_share"] = sum(1 for x in jumps if x["gap"] >= 7.0) / max(1, len(jumps))
    m["speed_gaps"] = sum(1 for x in jumps if need_speed(x["gap"], x["dy"]) >= 12.5)
    zone = {L["id"]: L.get("zone") for L in plan.get("lots", [])}
    m["terrace_share"] = sum(1 for x in mv if zone.get(S[x["to"]].get("bld")) == "terraces") / max(1, len(mv))
    m["terrace_climbs"] = sum(1 for x in mv if x["move"] == "climb" and zone.get(S[x["to"]].get("bld")) == "terraces")
    m["off_roof_share"] = sum(1 for x in mv if S[x["to"]]["kind"] != "roof") / max(1, len(mv))
    m["gear_landings"] = sum(1 for x in mv if x.get("band", -1) >= 1)
    m["gear_pieces"] = sum(1 for s in plan["surfaces"] if s.get("band", -1) >= 1)
    run = best = 0
    for x in mv:
        run = run + 1 if x["move"] == "climb" else 0
        best = max(best, run)
    m["climb_run"] = best
    m["wallruns"] = sum(1 for x in mv if x["move"] == "wallrun")
    m["big_drops"] = sum(1 for x in mv if x["move"] in ("drop", "dropjump") and x["dy"] <= -6.0)
    alts = [r["time"] / main["time"] for r in routes[1:]]
    m["alt_ratio"] = max(alts) if alts else 9.0
    # Gear Beats set pieces (docs/GEAR_BEATS.md): planned pieces, their share of the line, variety;
    # forced_shifts comes from the bot (tools/procgen/measure_pieces.py: accepted = saves >= 1.0 s
    # over r_safe and the hold control fails or loses >= 1.0 s), absent until measured.
    pcs = plan.get("pieces", [])
    m["set_pieces"] = len(pcs)
    if pcs:
        m["piece_share"] = sum(x["t1"] - x["t0"] for x in pcs) / max(1e-6, main["time"])
        m["piece_kinds"] = len({(x["kind"], x["variant"]) for x in pcs})
        m["piece_moments"] = len({x["moment"] for x in pcs})
    mp = ROOT / f"qa/out/pieces/city_{plan.get('seed')}.json"
    if pcs and mp.exists():
        mm = json.loads(mp.read_text())
        # (only a measurement of these pieces: same kinds at the same times)
        if [(x["kind"], round(x["t0"], 1)) for x in mm.get("pieces", [])] == [(x["kind"], round(x["t0"], 1)) for x in pcs]:
            m["forced_shifts"] = sum(1 for x in mm.get("pieces", []) if x.get("accepted"))
    return m


def stalls(trace):
    """Dead stops in a run: 0.25 s+ on the floor under 2 m/s, away from the start and finish,
    and not picked straight back up (a step-up's one-tick zero speed recovers at once)."""
    n = run = 0
    end = trace[-1]["t"] if trace else 0.0
    for i, p in enumerate(trace):
        if 1.5 < p["t"] < end - 1.0 and p.get("fl") and p["hs"] < 2.0:
            run += 1
            if run == 10:
                nxt = [q["hs"] for q in trace[i + 1:i + 21]]
                if nxt and sum(nxt) / len(nxt) < 6.0:
                    n += 1
        else:
            run = 0
    return n


def bot_metrics(score):
    m = {}
    rs = score.get("routes", {})
    if rs:
        m["ace_success"] = sum(1 for r in rs.values() if r.get("done")) / len(rs)
        m["ace_stalls"] = sum(stalls(r.get("trace", [])) for r in rs.values())
        hs = [p["hs"] for r in rs.values() for p in r.get("trace", []) if p.get("fl")]
        m["bot_mean_speed"] = sum(hs) / max(1, len(hs))
        m["bot_secs"] = [r.get("secs") for r in rs.values()]
    pol = score.get("policies", {})
    for name, per in pol.items():
        runs = [x for rr in per.values() for x in rr]
        if runs:
            m[f"{name}_success"] = sum(1 for x in runs if x["done"]) / len(runs)
            # where the failed ones stopped (waypoint index / count), for the revision notes
            m[f"{name}_stops"] = sorted({f"{r}@{x['wp']}/{x['of']}" for r, rr in per.items() for x in rr if not x["done"]})
    return m


def grade(v, p):
    t, f = p["target"], p["floor"]
    low = p.get("lower_is_better", False)
    if v is None:
        return None
    if low:
        if v <= t:
            return 1.0
        if v > f:
            return 0.0
        return 0.5 + 0.5 * (f - v) / max(1e-9, f - t)
    if v >= t:
        return 1.0
    if v < f:
        return 0.0
    return 0.5 + 0.5 * (v - f) / max(1e-9, t - f)


def review(name, plan_only=False):
    prefs = json.loads(PREFS.read_text())["prefs"]
    plan = json.loads((ROOT / f"qa/out/city/{name}.json").read_text())
    m = plan_metrics(plan)
    sp = ROOT / f"qa/out/score/{name}.json"
    if not plan_only and sp.exists():
        m.update(bot_metrics(json.loads(sp.read_text())))
    rows, tot, wsum, fails = [], 0.0, 0.0, []
    for p in prefs:
        if p.get("superseded"):
            continue
        v = m.get(p["metric"])
        if p.get("pieces") and (plan.get("pieces") or plan.get("strips")):
            p = dict(p, **{k: p["pieces"][k] for k in ("target", "floor")})     # (a piece city's own bar)
        g = grade(v, p)
        if g is None:
            rows.append((p, v, None))
            continue
        tot += g * p["weight"]
        wsum += p["weight"]
        rows.append((p, v, g))
        if g == 0.0:
            fails.append(p)
    score = round(100 * tot / max(1e-9, wsum), 1)
    return {"name": name, "score": score, "metrics": m, "rows": rows, "fails": fails, "plan_only": plan_only or not sp.exists()}


def card(r):
    L = [f"# Review: {r['name']}  score {r['score']}" + ("  (plan evidence only)" if r["plan_only"] else ""), "",
         "| pref | kind | value | floor | target | grade |", "|---|---|---|---|---|---|"]
    for p, v, g in r["rows"]:
        vs = "n/a" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v))
        gs = "n/a" if g is None else f"{g:.2f}"
        L.append(f"| {p['id']} | {p['kind']} | {vs} | {p['floor']} | {p['target']} | {gs} |")
    if r["fails"]:
        L += ["", "## Revision goals"]
        for p in r["fails"]:
            L.append(f"- **{p['id']}** ({p['kind']}, \"{p['quote']}\"): {FIX.get(p['id'], '')}")
    stops = {k: v for k, v in r["metrics"].items() if k.endswith("_stops") and v}
    if stops:
        L += ["", "## Where play styles failed"] + [f"- {k[:-6]}: {', '.join(v)}" for k, v in stops.items()]
    return "\n".join(L) + "\n"


def retain(r):
    """Keep the candidate if it beats the retained best (and the bot finishes all its routes)."""
    cur = json.loads(RETAINED.read_text()) if RETAINED.exists() else {}
    ok = r["metrics"].get("ace_success", 0) >= 1.0 and not r["plan_only"]
    best = cur.get("best")
    if ok and (best is None or r["score"] > best["score"]):
        cur.setdefault("history", []).append({"name": r["name"], "score": r["score"], "replaced": best and best["name"]})
        cur["best"] = {"name": r["name"], "score": r["score"], "metrics": {k: v for k, v in r["metrics"].items() if not k.endswith("_stops")}}
        RETAINED.write_text(json.dumps(cur, indent=1))
        return True
    return False


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plan_only = "--plan-only" in sys.argv
    for a in sys.argv[1:]:
        if a.startswith("--"):
            continue
        name = a if a.startswith("city_") else f"city_{a}"
        r = review(name, plan_only)
        c = card(r)
        (OUT / f"review_{name}.md").write_text(c)
        kept = retain(r) if "--retain" in sys.argv else None
        print(c + (f"\nretained: {kept}\n" if kept is not None else ""))


if __name__ == "__main__":
    main()
