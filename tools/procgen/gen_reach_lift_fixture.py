"""Bot-proof maps for the Reach and the Lift (tools/procgen/pieces/reach.py, lift.py), built from the
kinds' own fit on a fixtures.two_lots city (the same way gen_fulcrum_fixture.py does the Fulcrum),
so the game runs exactly the poses and waypoints the generator would stamp. Not menu levels: they
feed tools/procgen/composed.py (the hand-composed cities) and are measured on their own first.

    python3 -I tools/procgen/gen_reach_lift_fixture.py [reach lift]
    -> data/maps/kind_<kind>_fx.json, tests/kind_<kind>_fx_routes.json

Routes: "fast" (a long run-in under auto_up, then the kind's waypoints tagged piece "0" for the
hold control) and "safe" (no gear flag: the Reach's drop onto a street deck and its steps up onto
B; the Lift's two ledge climbs up B's face, off to the side of the slab)."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/procgen"), str(ROOT / "tools")]
import setpieces as SP  # noqa: E402
from fixtures import two_lots, H  # noqa: E402
from gen_gear_demos import Map, wp  # noqa: E402

WIDTH = 44.0
SITES = {"reach": dict(gap=17.0, dy=0.4, depth_a=80.0, depth_b=30.0, width=WIDTH, v=15.4),
         "lift": dict(gap=0.0, dy=6.0, depth_a=110.0, depth_b=30.0, width=WIDTH, v=15.4)}


def build(kind):
    fx = two_lots(**SITES[kind])
    # the plan's stop on A sits just behind the line-up (the long run-in before it is only there for
    # the bot, which reaches the arrival gear on it, as a city's upstream line would)
    fx.ctx.stops[1]["p"] = ((-14.0 if kind == "reach" else -30.0), 0.0)
    SP.load_kinds()
    ps = SP.REGISTRY[kind].fit(fx.ctx, fx.i, fx.j)
    if not ps:
        raise SystemExit(f"{kind}: no fit ({SP.REJECT})")
    p = ps[0]
    S = fx.c.surf
    A, B, D = S[0], S[1], S[2]
    lo_h = min(L.h for L in fx.c.lots)
    deep = lo_h - 30.0
    lat = p["lat"]
    m = Map(f"kind_{kind}_fx", "city+midmove", spawn=(A.x0 + 3.0, A.h + 0.05, lat), yaw=-90.0, kill_y=lo_h - 3.0)
    m.m["gear_config"] = {"morphs": p["morphs"], "chain_flow": 0.0}
    m.m["atmos"]["fog_floor"] = lo_h - 5.0
    m.m["concrete"]["abyss"] = [lo_h - 5.0, 38.0]
    m.m["backdrop"].update({"rect": [A.x0 - 10, -WIDTH, B.x1 + 10, WIDTH], "root_y": deep - 60.0, "near_lo": lo_h - 18.0,
                            "near_hi": H + 10.0, "haze_floor": lo_h - 5.0, "abyss": [lo_h - 5.0, 38.0]})
    win_top = H - 4.0

    def bld(x0, x1, z0, z1, top, windows=True):
        m.building(x0, x1, z1, z0, top, bottom=deep, windows=False)
        if windows:
            m.facade_windows(x0, x1, z1, z0, min(win_top, top - 3.0), deep)
    bld(A.x0, A.x1, A.z0, A.z1, A.h)
    bld(B.x0, B.x1, B.z0, B.z1, B.h)
    for b in p.get("housings", []):          # ordinary concrete standing on the street / in a face
        m.building(b.x0, b.x1, b.z1, b.z0, b.y1, bottom=b.y0, windows=False)
    zs = (D.z0 + D.z1) / 2
    gx = B.x1 - 6.0
    if kind == "reach":
        # the way round: a deck in the street off the slab's side, 2.2 m under A (a run-off you can
        # take at Rush speed), then one climb up B's face
        d_h = A.h - 2.2
        m.building(D.x0, D.x1, D.z1, D.z0, d_h, bottom=deep, windows=False)
        safe = [wp(-14.0, A.h, zs - 2.0), wp(-0.4, A.h, zs), wp(D.x1 - 0.6, d_h, zs),
                wp(B.x0 + 0.8, B.h, zs, climb=True), wp(B.x0 + 4.0, B.h, zs)]
    else:
        # the way up: a 3 m step block against B's face, off to the side, then B's lip (two climbs)
        step_h = A.h + (B.h - A.h) / 2
        m.building(A.x1 - 6.0, A.x1, D.z1, D.z0, step_h, bottom=deep, windows=False)
        safe = [wp(-20.0, A.h, zs - 2.0), wp(A.x1 - 6.6, A.h, zs), wp(A.x1 - 5.0, step_h, zs, climb=True),
                wp(A.x1 - 0.6, step_h, zs), wp(B.x0 + 0.8, B.h, zs, climb=True), wp(B.x0 + 4.0, B.h, zs)]
    m.trigger("start", (A.x0 + 6.0, A.h, lat), (2, 4, 8))
    m.trigger("goal", (gx, B.h, lat), (4, 4, 8))
    for xx, zz in ((A.x0 + 30, -WIDTH / 2 + 0.3), (A.x0 + 70, WIDTH / 2 - 0.3), (B.x0 + 12, -WIDTH / 2 + 0.3)):
        m.lamp((xx, max(A.h, B.h) + 2.5, zz))
    run_in = [wp(A.x0 + 8.0, A.h, lat, gear=p["arrival"]), wp(p["wps"][0][0] - 6.0, A.h, lat, gear=p["arrival"])]
    piece = [[w[0], w[1], w[2], dict(w[3], piece="0")] for w in p["wps"]]
    out = [wp(gx, B.h, lat)]
    m.routes["_meta"] = {"auto_up": True, "source": "gen_reach_lift_fixture.py",
                         "pieces": [{"k": 0, "kind": kind, "variant": p["variant"], "moment": p["moment"],
                                     "motion": p["motion"], "active": p["active"], "arrival": p["arrival"],
                                     "t_save": round(p["t_save"], 2), "lineup": p["lineup"], "ghost": p["ghost"],
                                     "intent": p["intent"]}]}
    m.routes["fast"] = run_in + piece + out
    m.routes["safe"] = run_in + safe + out
    m.save()
    return p


if __name__ == "__main__":
    for k in sys.argv[1:] or list(SITES):
        p = build(k)
        print(f"  {k}/{p['variant']}: {p['moment']} {p['arrival']}->{p['active']} lat {p['lat']} plan save {p['t_save']:.2f}s")
