"""Redline chutes: slide ramps on a built city's drops, so a runner can reach Redline (owner
2026-11-19: "no clue how u reach red, feels like u need a slope or something").

    python3 -I tools/procgen/red_chutes.py city_8139_blend [--max 2]

Why a slope: run speed is 15.1 m/s and Redline starts at 15.5 (the gear cities' bands). A slide
started at run speed adds 1.8 m/s (slide_boost), but on the flat its friction and drag take that
back in under a second. Down a 25 degree slope a slide keeps gaining (terminal ~23 m/s), so a
chute is where red lives: slide in, shift up, carry it off the bottom.

Each chute replaces one drop on r1 (a run off a roof edge onto a roof 3-8 m lower, ~10 m on): a
solid wedge from the street up to a CHUTE_DEG slope, from the upper roof's edge down to the
lower roof, CHUTE_W wide on the line. Nothing floats (the wedge stands on the street), the line
and its waypoints stay where they were (r1 gets crouch + gear 3 flags on the chute; the other
routes run down it). Chutes go only on city drops (not a set piece's), away from moving pieces,
where the wedge's footprint is clear of everything but the two roofs it joins.
"""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
from blend_strips import span, pdist, dense, strip_tail  # noqa: E402
from gear_layer import on_top  # noqa: E402

CHUTE_DEG = 25.0
CHUTE_W = 6.0
DROP_RANGE = (3.0, 8.5)
MORPH_CLEAR = 25.0
SLIDE_IN = 4.0      # m before the edge the slide starts
RUNUP = 15.0        # m of flat roof before a chute's edge
RED_PACE = (430.0, 7.0)   # Redline's run pace: max_speed_u, flow_bonus (gear_rules "pace")


def main(name, cap=2):
    mp = ROOT / f"data/maps/{name}.json"
    rp = ROOT / f"tests/{name}_routes.json"
    m = json.loads(mp.read_text())
    routes = json.loads(rp.read_text())
    P = m["pieces"]
    tail = strip_tail(routes)
    deep = min(q["pos"][1] - q["size"][1] / 2 for q in P if q["kind"] == "block" and len(q.get("size", [])) == 3)
    blocks = [q for q in P if q["kind"] == "block" and len(q.get("size", [])) == 3]
    morphs = [pz["pos"] for mo in m.get("gear_config", {}).get("morphs", []) for pz in mo["poses"].values()]
    r1 = routes["r1"]
    made = []
    tan = math.tan(math.radians(CHUTE_DEG))

    def roof_at(x, y, z):
        for b in blocks:
            if on_top(b, x, y, z):
                return b
        return None

    for i in range(len(r1) - 1):
        if len(made) >= cap:
            break
        a, b = r1[i], r1[i + 1]
        dy = a[1] - b[1]
        if not (DROP_RANGE[0] <= dy <= DROP_RANGE[1]):
            continue
        if "piece" in a[3] or "piece" in b[3] or a[3].get("climb") or b[3].get("climb"):
            continue
        # not where the line already asks for a gear (a Drift drop into a Drift moment: 8142 slid
        # in slow, shifted up for nothing and came off the chute's side)
        if any(w[3].get("gear", 2) < 2 for w in r1[max(0, i - 1):i + 3]):
            continue
        if any(math.dist((a[0], a[2]), (z[0], z[2])) < MORPH_CLEAR for z in morphs):
            continue
        if made and min(abs(i - j) for j, _ in made) < 6:
            continue
        hx, hz = b[0] - a[0], b[2] - a[2]
        L0 = math.hypot(hx, hz)
        if L0 < 3.0:
            continue
        ux, uz = hx / L0, hz / L0
        up = roof_at(a[0], a[1], a[2])
        lo = roof_at(b[0], b[1], b[2])
        if up is None or lo is None or up is lo:
            continue
        # every roof the run-up, the chute and the run-out touch is solid in every gear (a Rush-only
        # roof under the run-up drops a runner who shifts up to Redline for the chute: 8131)
        prev = roof_at(*r1[i - 1][:3]) if i > 0 else None
        nxt = roof_at(*r1[i + 2][:3]) if i + 2 < len(r1) else None
        if any(q is not None and q.get("band", -1) != -1 for q in (up, lo, prev, nxt)):
            continue
        y_hi = up["pos"][1] + up["size"][1] / 2
        y_lo = lo["pos"][1] + lo["size"][1] / 2
        # a run-up at run speed: RUNUP m of the line on the upper roof before the edge, not straight
        # off a climb (8138: a climb onto a 5 m roof, a slide in at 8 m/s, no red)
        j = i
        while j > 0 and roof_at(*r1[j - 1][:3]) is up and not r1[j][3].get("climb"):
            j -= 1
        if r1[j][3].get("climb") or (j > 0 and r1[j - 1][3].get("climb")):
            continue
        runup = sum(math.dist((p[0], p[2]), (q[0], q[2])) for p, q in zip(r1[j:i], r1[j + 1:i + 1]))
        # the upper roof's edge on the line
        t = 0.0
        while t < L0 + 4.0 and on_top(up, a[0] + ux * t, y_hi, a[2] + uz * t):
            t += 0.25
        ex, ez = a[0] + ux * (t - 0.25), a[2] + uz * (t - 0.25)
        if runup + math.dist((a[0], a[2]), (ex, ez)) < RUNUP:
            continue
        L = (y_hi - y_lo) / tan
        # the chute must come down onto the lower roof, with 6 m of it to run out on
        if not all(on_top(lo, ex + ux * s, y_lo, ez + uz * s) for s in (L + 0.5, L + 3.0, L + 6.0)):
            continue
        # its footprint clear of everything but the two roofs it joins (and the low city under it)
        px, pz = -uz, ux
        corners = [(ex + ux * s + px * w, ez + uz * s + pz * w) for s in (0.0, L) for w in (-CHUTE_W / 2, CHUTE_W / 2)]
        rect = (min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners))
        clash = False
        for q in P:
            if q is up or q is lo or q["kind"] in ("windows", "lamp", "deco", "trigger"):
                continue
            s_ = span(q)
            if s_ is None or s_[4] < y_lo - 0.5:
                continue
            if min(rect[2], s_[2]) - max(rect[0], s_[0]) > 0.2 and min(rect[3], s_[3]) - max(rect[1], s_[1]) > 0.2:
                clash = True
                break
        if clash:
            continue
        # the wedge: profile in its own x (down the chute) / y (up from the street), extruded
        # CHUTE_W across (along its -z), turned so its +x runs down the line
        yaw = math.degrees(math.atan2(-uz, ux))
        lzx, lzz = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))     # its local +z in the world
        pos = [round(ex + lzx * CHUTE_W / 2, 3), round(deep, 3), round(ez + lzz * CHUTE_W / 2, 3)]
        prof = [[-0.4, 0.0], [round(L + 0.3, 3), 0.0], [round(L + 0.3, 3), round(y_lo - deep, 3)],
                [round(L, 3), round(y_lo - deep, 3)], [0.0, round(y_hi - deep, 3)], [-0.4, round(y_hi - deep, 3)]]
        nid = int(m.get("next_id", len(P) + 1))
        # (before the strips' pieces: they stay the map's tail, as the other passes expect)
        P.insert(len(P) - tail, {"id": f"p{nid}", "kind": "extrude", "pos": pos, "profile": prof, "depth": CHUTE_W,
                  "rot": [0.0, round(yaw, 3), 0.0], "band": -1, "surface": "plates", "chute": True})
        m["next_id"] = nid + 1
        made.append((i, {"edge": [round(ex, 2), round(y_hi, 2), round(ez, 2)], "drop": round(y_hi - y_lo, 2),
                         "len": round(L, 2), "roofs": [up["id"], lo["id"]]}))
    # r1: run at full speed to SLIDE_IN m before the edge, slide from there (a waypoint's flags
    # hold all the way to it: a crouch flag on the run-up slid 30 m of flat roof and lost 6 m/s,
    # 8133), shift up to Redline on the chute (from the last chute back: indices before it hold)
    for i, info in sorted(made, key=lambda t: -t[0]):
        a, b = r1[i], r1[i + 1]
        ex, ey, ez = info["edge"]
        base = {k: v for k, v in a[3].items() if k != "jump"}
        hx, hz = b[0] - a[0], b[2] - a[2]
        n = math.hypot(hx, hz)
        r1[i] = a[:3] + [base]
        r1[i + 1] = b[:3] + [dict(b[3], crouch=True, gear=3)]
        ins = [[ex, ey, ez, dict(base, crouch=True)]]
        if math.dist((a[0], a[2]), (ex, ez)) > SLIDE_IN + 1.0:
            ins.insert(0, [round(ex - hx / n * SLIDE_IN, 3), ey, round(ez - hz / n * SLIDE_IN, 3), dict(base)])
        r1[i + 1:i + 1] = ins
    routes["_meta"]["chutes"] = [inf for _, inf in made]
    if made:
        # Redline runs faster (owner 2026-11-20, "i didnt hit redline once"): a chute gets you in,
        # its own pace (10.9 + 7 flow = 17.9 m/s) keeps you there until you slow under 15.5
        m.setdefault("gear_config", {})["pace"] = {"3": list(RED_PACE)}
    mp.write_text(json.dumps(m, separators=(",", ":")))
    rp.write_text(json.dumps(routes))
    print(f"{name}: {len(made)} redline chutes {[inf for _, inf in made]}")
    return made


if __name__ == "__main__":
    cap = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 2
    main(sys.argv[1], cap)
