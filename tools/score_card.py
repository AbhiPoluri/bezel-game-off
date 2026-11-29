"""The score card: a course's measurements (qa/out/score/<map>.json, from tests/score_test.gd)
graded against docs/PROCGEN_BENCHMARK.md. Writes qa/out/score/<map>_card.json and _card.md.

    python3 -I tools/score_card.py the_slot [--look qa/out/look_r4]

Everything is measured from what the bot actually did on each route (its trace), except the speed
puzzles, which the course declares (routes "_meta") and the bot's runs can only confirm.
"""
import json
import math
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MOVE = {0: "ground", 1: "air", 2: "slide", 3: "wallrun", 4: "climb", 5: "mantle"}


# ---- geometry helpers -------------------------------------------------------------------------------

def resample(trace, step=1.0):
    """Points every `step` m along the route (3D), carrying the sample they came from."""
    out = [trace[0]]
    acc = 0.0
    for a, b in zip(trace, trace[1:]):
        acc += math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"]))
        if acc >= step:
            out.append(b)
            acc = 0.0
    return out


def p3(s):
    return (s["x"], s["y"], s["z"])


def near(s, pts, r):
    return min(math.dist(p3(s), p3(q)) for q in pts) < r


def heading(pts, i, ahead=8):
    j = min(i + ahead, len(pts) - 1)
    dx, dz = pts[j]["x"] - pts[i]["x"], pts[j]["z"] - pts[i]["z"]
    return math.atan2(dx, dz) if abs(dx) + abs(dz) > 0.5 else None


def cluster(points, r=6.0):
    out = []
    for p in points:
        if not any(math.dist(p, q) < r for q in out):
            out.append(p)
    return out


# ---- the graph, from the routes as run --------------------------------------------------------------

def graph(R):
    names = list(R)
    pts = {n: resample(R[n]["trace"]) for n in names}
    splits, rejoins, crossings, diverge, separation, stacked = [], [], [], [], [], []
    for ai, a in enumerate(names):
        for b in names[ai + 1:]:
            A, B = pts[a], pts[b]
            shared = [near(s, B, 2.5) for s in A]
            for i in range(1, len(A)):
                if shared[i - 1] and not shared[i]:
                    splits.append((p3(A[i - 1]), a, b, i - 1))
                if not shared[i - 1] and shared[i]:
                    rejoins.append((p3(A[i]), a, b, i))
            # Over/under: one passes over the other (plan within 2 m, 4 m or more apart in height).
            # A crossing is one where their headings differ by 45 deg or more; running stacked and
            # parallel (one above the other along the same line) is "stacked length", not crossings.
            for i in range(0, len(A), 2):
                s = A[i]
                for j in range(0, len(B), 2):
                    q = B[j]
                    if math.hypot(s["x"] - q["x"], s["z"] - q["z"]) < 2.0 and abs(s["y"] - q["y"]) >= 4.0:
                        ha, hb = heading(A, i, 3), heading(B, j, 3)
                        if ha is None or hb is None:
                            continue
                        d = abs((ha - hb + math.pi) % (2 * math.pi) - math.pi)
                        d = min(d, math.pi - d)  # the direction of travel doesn't matter for a crossing
                        if d >= math.radians(45):
                            crossings.append(((s["x"] + q["x"]) / 2, (s["y"] + q["y"]) / 2, (s["z"] + q["z"]) / 2))
                        else:
                            stacked.append((a, b, i))
            # Divergence just after each split, and how far apart the two get before they meet again.
            for i in range(1, len(A)):
                if shared[i - 1] and not shared[i]:
                    j = min(range(len(B)), key=lambda k: math.dist(p3(B[k]), p3(A[i - 1])))
                    ha, hb = heading(A, i - 1), heading(B, j)
                    if ha is not None and hb is not None:
                        d = abs((ha - hb + math.pi) % (2 * math.pi) - math.pi)
                        diverge.append((a, b, round(math.degrees(d))))
            far_plan = max(min(math.hypot(s["x"] - q["x"], s["z"] - q["z"]) for q in B) for s in A)
            ups = [max(abs(s["y"] - q["y"]) for q in B if math.hypot(s["x"] - q["x"], s["z"] - q["z"]) <= 4.0)
                   for s in A if any(math.hypot(s["x"] - q["x"], s["z"] - q["z"]) <= 4.0 for q in B)]
            separation.append((a, b, round(far_plan, 1), round(max(ups, default=0.0), 1)))
    split_pts = cluster([s[0] for s in splits])
    rejoin_pts = cluster([s[0] for s in rejoins])
    cross_pts = cluster(crossings, 8.0)
    # Nesting: along each route, how many distinct splits it takes part in before its first rejoin
    # (events found along its own path against every other route).
    depth = 0
    for n in names:
        ev = []
        N = pts[n]
        for m in names:
            if m == n:
                continue
            sh = [near(s, pts[m], 2.5) for s in N]
            for i in range(1, len(N)):
                if sh[i - 1] != sh[i]:
                    ev.append((i, "split" if sh[i - 1] else "rejoin", p3(N[i])))
        ev.sort()
        met = []
        for i, kind, q in ev:
            if kind == "rejoin":
                break
            if not any(math.dist(q, r) < 6.0 for r in met):
                met.append(q)
        depth = max(depth, len(met))
    ys = [s["y"] for n in names for s in R[n]["trace"]]
    return {
        "routes_finished": sum(1 for n in names if R[n]["done"]), "routes": len(names),
        "splits": len(split_pts), "nesting": depth, "rejoins": len(rejoin_pts), "crossings": len(cross_pts),
        "height_range": round(max(ys) - min(ys), 1),
        "divergence_min": min((d[2] for d in diverge), default=0), "divergence": diverge,
        "separation": separation, "stacked_m": len({(a, b, i) for a, b, i in stacked}) * 2,
    }


# ---- per-route measures ---------------------------------------------------------------------------

def moves(trace):
    """The moves the bot made, in order: run, slide, jump, drop, climb, mantle, wall-run, wall jump,
    ledge pop, long jump, phase pop, slope boost, gear (standing on a band's piece), slope."""
    seq = []
    prev_st, air_from, jumped = None, None, False
    for s in trace:
        st = MOVE.get(s["st"], "?")
        if s["tech"]:
            seq.append(s["tech"])
        if st != prev_st:
            if st == "slide":
                seq.append("slide")
            elif st == "wallrun":
                seq.append("wall-run")
            elif st == "climb":
                seq.append("climb")
            elif st == "mantle":
                seq.append("mantle")
            elif st == "air":
                air_from = s["y"]
                jumped = s["vy"] > 2.0
            elif st == "ground" and prev_st == "air" and air_from is not None:
                fall = air_from - s["y"]
                seq.append("jump" if jumped and fall < 2.0 else "drop" if fall >= 2.0 else "hop")
        if s.get("band", -1) >= 0 and (not seq or seq[-1] != "gear"):
            seq.append("gear")
        if s["fl"] and s.get("ny", 1.0) < 0.97 and (not seq or seq[-1] != "slope"):
            seq.append("slope")
        prev_st = st
    return [m for m in seq if m != "hop"]


def route_measures(r):
    tr = r["trace"]
    dist = sum(math.dist(p3(a), p3(b)) for a, b in zip(tr, tr[1:]))
    shifts = [(a["dim"], b["dim"], b["t"]) for a, b in zip(tr, tr[1:]) if a["dim"] != b["dim"]]
    downs = sum(1 for a, b, _ in shifts if b < a)
    seq = moves(tr)
    # Back to back: the same move in a row (gear and slope runs count once each).
    run, longest = 1, 1
    for a, b in zip(seq, seq[1:]):
        run = run + 1 if a == b else 1
        longest = max(longest, run)
    # Decisions: a jump, a shift, a slide, a wall-run, a climb.
    ev = [b["t"] for a, b in zip(tr, tr[1:]) if (b["st"] != a["st"] and b["st"] in (1, 2, 3, 4)) or a["dim"] != b["dim"]]
    ev = [tr[0]["t"]] + ev + [tr[-1]["t"]]
    gap = max((b - a for a, b in zip(ev, ev[1:])), default=0)
    # Momentum: the slowest the bot goes after its first 2 s (climbs and mantles excepted).
    moving = [s for s in tr if s["t"] > 2.0 and s["st"] not in (4, 5)]
    slow = min(moving, key=lambda s: s["hs"]) if moving else None
    # Gear moments: separate stretches standing on a band's pieces.
    gear_moments, on = 0, False
    for s in tr:
        b = s.get("band", -1) >= 0
        if b and not on:
            gear_moments += 1
        on = b
    # Kit: share of the running line on 1.5-3 m structures, and with a drop of 8 m or more beside it.
    fl = [s for s in tr if s["fl"] and "w" in s]
    narrow = sum(1 for s in fl if 1.4 <= s["w"] <= 3.2) / max(len(fl), 1)
    dropped = sum(1 for s in fl if s.get("drop", 0) >= 8.0) / max(len(fl), 1)
    deep = sum(1 for s in fl if s.get("drop", 0) >= 20.0) / max(len(fl), 1)
    return {
        "done": r["done"], "secs": r["secs"], "distance": round(dist, 1),
        "shifts": len(shifts), "shifts_per_min": round(len(shifts) / max(r["secs"], 0.01) * 60, 1),
        "downshift_share": round(downs / max(len(shifts), 1), 2),
        "moves": seq, "distinct_moves": sorted(set(seq)), "wallruns": seq.count("wall-run"),
        "same_move_in_a_row": longest, "longest_no_decision_s": round(gap, 2),
        "slowest": {"v": slow["hs"], "at": [slow["x"], slow["y"], slow["z"]], "t": slow["t"]} if slow else None,
        "gear_moments": gear_moments, "narrow_share": round(narrow, 2), "drop8_share": round(dropped, 2),
        "drop20_share": round(deep, 2),
    }


# ---- the card ------------------------------------------------------------------------------------

def grade(label, value, ok, target):
    return {"measure": label, "value": value, "target": target, "pass": bool(ok)}


def card(data, look=None):
    R = data["routes"]
    meta = data.get("meta", {})
    tiers = meta.get("tiers", {})
    g = graph(R)
    M = {n: route_measures(R[n]) for n in R}
    done = {n: M[n] for n in M if M[n]["done"]}
    fastest = min(done, key=lambda n: done[n]["secs"]) if done else None
    speed = next((n for n in done if tiers.get(n) == "speed"), fastest)
    safe = meta.get("safe") or next((n for n in done if tiers.get(n) == "safe"), None)
    shortest = min(done, key=lambda n: done[n]["distance"]) if done else None
    F = M[fastest] if fastest else {}
    rows = []
    # Routes and branching.
    rows.append(grade("Full routes, entry to exit", g["routes_finished"], g["routes_finished"] >= 6, ">= 6"))
    rows.append(grade("Split points", g["splits"], g["splits"] >= 3, ">= 3"))
    rows.append(grade("Nesting (splits met before a rejoin)", g["nesting"], g["nesting"] >= 2, ">= 2"))
    rows.append(grade("Rejoins", g["rejoins"], g["rejoins"] >= 2, ">= 2"))
    rows.append(grade("Over/under crossings", g["crossings"], g["crossings"] >= 1, ">= 1"))
    rows.append(grade("Height range used (m)", g["height_range"], g["height_range"] >= 15, ">= 15"))
    rows.append(grade("Divergence at splits (deg, smallest)", g["divergence_min"], g["divergence_min"] >= 45, ">= 45"))
    # Tiers and timing.
    if fastest:
        ft = M[fastest]["secs"]
        rows.append(grade("Fastest route", f"{fastest} {ft} s", True, ""))
        if speed and safe and speed in done and safe in done:
            gain = (M[safe]["secs"] - M[speed]["secs"]) / M[safe]["secs"]
            rows.append(grade("Speedrun line faster than the safe line", f"{gain * 100:.0f}%", 0.15 <= gain <= 0.30, "15-30%"))
        others = sum(1 for n in done if n != fastest and done[n]["secs"] <= ft * 1.15)
        rows.append(grade("Other routes within 15% of the fastest", others, others >= 2, ">= 2"))
        slowest = max(done[n]["secs"] for n in done)
        rows.append(grade("Slowest over the fastest", f"{(slowest / ft - 1) * 100:.0f}%", slowest <= ft * 1.6, "<= 60%"))
        rows.append(grade("Fastest is not the shortest by distance", f"shortest {shortest}", fastest != shortest, "yes"))
        rows.append(grade("Time to run the fastest route (s)", ft, 30 <= ft <= 55, "30-55 per district"))
        # Shift demand on the fastest route.
        rows.append(grade("Shifts per minute (fastest)", F["shifts_per_min"], F["shifts_per_min"] >= 6, ">= 6"))
        rows.append(grade("Downshare of shifts (fastest)", F["downshift_share"], F["downshift_share"] >= 0.3, ">= 0.3"))
        puzzles = meta.get("puzzles", [])
        rows.append(grade("Speed puzzles (declared)", len(puzzles), len(puzzles) >= 1, ">= 1"))
        gm = sum(M[n]["gear_moments"] for n in done)
        rows.append(grade("Gear moments (all routes)", gm, gm >= 3, ">= 3"))
        # Movement on the fastest route.
        rows.append(grade("Distinct moves (fastest)", len(F["distinct_moves"]), len(F["distinct_moves"]) >= 5, ">= 5"))
        wr = sum(M[n]["wallruns"] for n in done)
        rows.append(grade("Wall-run sections (all routes)", wr, wr >= 2, ">= 2"))
        rows.append(grade("Same move back to back (fastest)", F["same_move_in_a_row"], F["same_move_in_a_row"] <= 3, "<= 3"))
        rows.append(grade("Longest stretch with no decision (s, fastest)", F["longest_no_decision_s"], F["longest_no_decision_s"] <= 6, "<= 6"))
        sl = F["slowest"]
        rows.append(grade("No dead stops (slowest after 2 s, fastest)", sl["v"] if sl else "-", sl is not None and sl["v"] >= 6.0, ">= 6 m/s"))
        # Kit on the speedrun line.
        S = M[speed]
        rows.append(grade("Running line on 1.5-3 m structures (speedrun)", S["narrow_share"], S["narrow_share"] >= 0.6, ">= 0.6"))
        rows.append(grade("Drop of 8 m+ beside the line (speedrun)", S["drop8_share"], S["drop8_share"] >= 0.7, ">= 0.7"))
        rows.append(grade("Drop of 20 m+ beside the line (speedrun)", S["drop20_share"], S["drop20_share"] >= 0.5, "(big spaces)"))
    gp = data.get("gear_pieces", [])
    kinds = len({(p["band"], p["kind"]) for p in gp})
    rows.append(grade("Gear pieces / kinds", f"{len(gp)} / {kinds}", len(gp) >= 4 and kinds >= 3, ">= 4 of >= 3 kinds"))
    # Solid and cost.
    rows.append(grade("Edge faults (lips, overlaps, stubs, notches, jogs)", len(data.get("edges", [])), not data.get("edges"), "0"))
    rows.append(grade("Build time (ms, desktop)", data["build_ms"], data["build_ms"] < 2000, "< 2000"))
    if look:
        rows.append(grade("Dark share", look["dark"], 0.40 <= look["dark"] <= 0.50, "0.40-0.50"))
        rows.append(grade("Median value", look["v_med"], 0.18 <= look["v_med"] <= 0.25, "0.18-0.25"))
        rows.append(grade("Contrast p95/p5", look["contrast_p95_p5"], look["contrast_p95_p5"] >= 8, ">= 8"))
        rows.append(grade("Accent share", look["accent"], 0.02 <= look["accent"] <= 0.08, "0.02-0.08"))
    return {"map": data["map"], "rows": rows, "routes": {n: {k: v for k, v in M[n].items() if k != "moves"} | {"moves": M[n]["moves"]} for n in M},
            "graph": g, "passed": sum(r["pass"] for r in rows), "of": len(rows)}


def markdown(c):
    lines = [f"# Score card: {c['map']}", "", f"**{c['passed']} of {c['of']} targets met.**", "",
             "| Measure | Value | Target | |", "|---|---|---|---|"]
    for r in c["rows"]:
        lines.append(f"| {r['measure']} | {r['value']} | {r['target']} | {'ok' if r['pass'] else '**miss**'} |")
    lines += ["", "## Routes", "", "| Route | Time (s) | Distance (m) | Shifts/min | Moves |", "|---|---|---|---|---|"]
    for n, m in c["routes"].items():
        lines.append(f"| {n} | {m['secs']} | {m['distance']} | {m['shifts_per_min']} | {', '.join(m['distinct_moves'])} |")
    return "\n".join(lines) + "\n"


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "the_slot"
    look = None
    if "--look" in sys.argv:
        d = sys.argv[sys.argv.index("--look") + 1]
        r = subprocess.run([sys.executable, "-I", str(ROOT / "qa/out/design_system/measure.py"), "/dev/null", f"x={d}/d*.png"],
                           capture_output=True, text=True)
        import ast
        line = r.stdout.strip().splitlines()[-1]
        look = ast.literal_eval(line.split(" ", 2)[2])
    data = json.loads((ROOT / f"qa/out/score/{name}.json").read_text())
    c = card(data, look)
    (ROOT / f"qa/out/score/{name}_card.json").write_text(json.dumps(c, indent=1))
    (ROOT / f"qa/out/score/{name}_card.md").write_text(markdown(c))
    print(markdown(c))


if __name__ == "__main__":
    main()
