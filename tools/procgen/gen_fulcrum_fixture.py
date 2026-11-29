"""Tiny playable fixture maps for the Fulcrum kind (tools/procgen/pieces/fulcrum.py), built from the
kind's own fit on a fixtures.two_lots city, so the game proves exactly what the generator places.
Not in data/routes.json (not in the menu): only tests/fulcrum_test.gd loads them.

    python3 -I tools/procgen/gen_fulcrum_fixture.py      # writes data/maps/fulcrum_{seesaw,gantry}.json
                                                        # and tests/fulcrum_{seesaw,gantry}_routes.json
Routes: fast (Drift on the run-in and onto the beam, Rush at the pivot; the piece's waypoints tagged piece "0" so the
hold policy can lock its gear), drift_only (the same line, never turning up), early_up (Rush from the line-up, on A), safe (off A's
side onto a street deck, up its steps onto B: any gear).
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/procgen"), str(ROOT / "tools")]
import setpieces as SP  # noqa: E402
from fixtures import two_lots, H  # noqa: E402
from gen_gear_demos import Map, wp  # noqa: E402

SITES = {"seesaw": dict(gap=16.0, dy=0.8), "gantry": dict(gap=18.0, dy=2.4)}
DEPTH_A = 110.0     # a long run-in: the runner reaches Rush under auto_up before the line-up
DEPTH_B = 30.0
WIDTH = 44.0


SAFE_OUT = {"seesaw": 4.0, "gantry": 4.0}    # m the safe deck + stair run out past the street's slot (see build)


def build(variant):
    site = SITES[variant]
    fx = two_lots(depth_a=DEPTH_A, depth_b=DEPTH_B, width=WIDTH, **site)
    # The plan's stop on A sits just behind the line-up and lands in Drift (12.6 m/s); the long run-in
    # before it is only there for the bot, which holds Drift on it (a city's upstream line would).
    fx.ctx.stops[1]["p"] = (-12.5, 0.0)
    for st in fx.ctx.stops[:2]:
        st["v"] = 12.6
    SP.load_kinds()
    ps = [p for p in SP.REGISTRY["fulcrum"].fit(fx.ctx, fx.i, fx.j) if p["variant"] == variant]
    if not ps:
        raise SystemExit(f"{variant}: no fit ({SP.REJECT})")
    p = ps[0]
    S = fx.c.surf
    A, B, D = S[0], S[1], S[2]
    lo_h = min(L.h for L in fx.c.lots)
    deep = lo_h - 30.0
    m = Map(f"fulcrum_{variant}", "city+midmove", spawn=(A.x0 + 3.0, A.h + 0.05, p["lat"]), yaw=-90.0, kill_y=lo_h - 3.0)
    m.m["gear_config"] = {"morphs": p["morphs"], "chain_flow": 0.0}
    m.m["atmos"]["fog_floor"] = lo_h - 5.0
    m.m["concrete"]["abyss"] = [lo_h - 5.0, 38.0]
    m.m["backdrop"].update({"rect": [A.x0 - 10, -WIDTH, B.x1 + 10, WIDTH], "root_y": deep - 60.0, "near_lo": lo_h - 18.0,
                            "near_hi": H + 10.0, "haze_floor": lo_h - 5.0, "abyss": [lo_h - 5.0, 38.0]})
    win_top = min(b.y0 for b in p["housed"] + p["active_boxes"][-1:]) - 1.5   # windows under the beam's slots

    def bld(R, top, bottom=deep, windows=True):
        m.building(R.x0, R.x1, R.z1, R.z0, top, bottom=bottom, windows=False)
        if windows:
            m.facade_windows(R.x0, R.x1, R.z1, R.z0, win_top, bottom)
    bld(A, A.h)
    bld(B, B.h)
    # the safe line: a deck in the street off A's side, steps up it onto B's lip. It runs SAFE_OUT m
    # further out (away from the line): in a city strip the 6 m drop into it is taken in Rush at
    # 15 m/s and the runner's lateral carry overshot the 7 m slot by 0.8 m (strip_fx fulcrum_seesaw,
    # 8111's r1_no<seesaw>; gantry: 8101 r_safe, 0.4 m past the slot)
    zs0 = (D.z0 + D.z1) / 2
    out = SAFE_OUT.get(variant, 0.0)
    dz0, dz1 = (D.z0, D.z1 + out) if zs0 >= p["lat"] else (D.z0 - out, D.z1)
    m.building(D.x0, D.x0 + 2.0, dz1, dz0, D.h, bottom=deep, windows=False)
    y, x = D.h, D.x0 + 2.0
    rise = 0.42
    n = int(round((B.h - D.h) / rise))
    run = (D.x1 - x) / n
    for k in range(n):
        y = D.h + (B.h - D.h) * (k + 1) / n
        m.building(x + k * run, x + (k + 1) * run, dz1, dz0, y, bottom=deep, windows=False)
    for b in p["housings"]:          # the pivot's mount: ordinary concrete standing on the street
        m.building(b.x0, b.x1, b.z1, b.z0, b.y1, bottom=b.y0, windows=False)
    gx = B.x1 - 6.0
    m.trigger("start", (A.x0 + 6.0, A.h, p["lat"]), (2, 4, 8))
    m.trigger("goal", (gx, B.h, p["lat"]), (4, 4, 8))
    for xx, zz in ((A.x0 + 30, -WIDTH / 2 + 0.3), (A.x0 + 80, WIDTH / 2 - 0.3), (B.x0 + 12, -WIDTH / 2 + 0.3)):
        m.lamp((xx, A.h + 2.5, zz))
    lat = p["lat"]
    run_in = [wp(A.x0 + 8.0, A.h, lat, gear=1), wp(A.x0 + 60.0, A.h, lat, gear=1)]
    piece = [[w[0], w[1], w[2], dict(w[3], piece="0")] for w in p["wps"]]
    out = [wp(gx, B.h, lat)]
    m.routes["_meta"] = {"auto_up": True, "variant": variant, "theta": [round(t, 2) for t in p["theta"]],
                         "half": round(p["half"], 3), "w": p["w"], "thick": p["thick"],
                         "pivot": [round(v, 3) for v in p["pivot"]], "crest": round(p["crest"], 2), "drop": round(p["drop"], 2),
                         "blank": round(p["blank"], 2), "morph": p["morphs"][0]["id"], "lineup": p["lineup"],
                         "ghost": p["ghost"], "A_h": A.h, "B_h": B.h, "a_lip": A.x1, "b_near": B.x0}
    m.routes["fast"] = run_in + piece + out
    m.routes["drift_only"] = run_in + [[w[0], w[1], w[2], {"gear": 1, "piece": "0"}] for w in p["wps"]] + out
    # an early upshift on A, before the lip (the beam is already tipped when you reach it)
    m.routes["early_up"] = run_in + [[w[0], w[1], w[2], dict(w[3], gear=2)] for w in p["wps"][:2]] + \
        [[w[0], w[1] if k < 2 else w[1], w[2], {"gear": 2}] for k, w in enumerate(p["wps"][2:])] + out
    # a human holding Drift who climbs out at the dead-end wall (not a planned line: the test
    # measures what it costs; the fit keeps that wall over the planner's tallest climb)
    bx = B.x0
    m.routes["drift_climb"] = run_in + [[w[0], w[1], w[2], {"gear": 1, "piece": "0"}] for w in p["wps"][:4]] + \
        [[bx - 0.6, round(B.h - p["blank"], 2), lat, {"gear": 1, "climb": True}], [bx + 0.6, B.h, lat, {"gear": 1, "climb": True}],
         [bx + 2.0, B.h, lat, {"gear": 1}]] + out
    zs = (D.z0 + D.z1) / 2
    m.routes["safe"] = run_in + [wp(-14.0, A.h, zs - 2.0), wp(-0.4, A.h, zs), wp(D.x0 + 1.5, D.h, zs),
                                 wp(D.x1 - 1.0, B.h, zs), wp(B.x0 + 4.0, B.h, zs), wp(gx, B.h, lat)]
    m.save()
    return p


if __name__ == "__main__":
    for v in sys.argv[1:] or list(SITES):
        p = build(v)
        print(f"  {v}: theta {p['theta'][0]:.1f}/{p['theta'][1]:.1f} half {p['half']:.2f} drop {p['drop']:.2f} blank {p['blank']:.2f}")
