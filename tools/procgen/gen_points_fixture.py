"""A tiny map per Points variant (tools/procgen/pieces/points.py), built from the kind's own fixture
(fixtures.passage_lots) and its fit(), so the route bot can prove the piece in the game. Not in
data/routes.json (no menu entry): it's a test bed.

    python3 -I tools/procgen/gen_points_fixture.py [slide drop]
    -> data/maps/points_fx_<variant>.json, tests/points_fx_<variant>_routes.json,
       qa/out/points_fx_<variant>_shots.json (for tests/capture_map.tscn)

Three lots: A (the run-in roof), B (the building with the open storey, its side door, the ledge
on its side face), C (the lower roof past B's far face), plus the slow way's low deck D and step
E. Routes: "fast" (Drift in, Rush at the line-up, straight out of the far face onto C; its piece
waypoints tagged piece 0 for the hold control) and "safe" (Drift held through the side door, the
ledge, the drop, two climbs). Rules kept: no text (stencils off), black windows only, no railings,
everything stands on the dark, the panels rest in floor tracks and run into their jambs."""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/procgen"))
from map_kit import Map  # noqa: E402
import city as C  # noqa: E402
import fixtures as X  # noqa: E402
import setpieces as SP  # noqa: E402
from pieces.points import DOOR_H  # noqa: E402

WARM = [1.0, 0.9, 0.76]


def build(variant):
    SP.load_kinds()
    fx = X.passage_lots()
    kind = SP.REGISTRY["points"]
    ps = [p for p in kind.fit(fx.ctx, fx.i, fx.j) if p["variant"] == variant]
    if not ps:
        raise SystemExit(f"points/{variant}: no fit ({SP.REJECT})")
    p = ps[0]
    A, B, P, led, D, E, Cs = fx.A, fx.B, fx.P, fx.led, fx.D, fx.E, fx.Cs
    L = fx.c.lots[P.bld]
    lo_h = min(Lo.h for Lo in fx.c.lots)
    deep = lo_h - 30.0
    m = Map(f"points_fx_{variant}", look="city", seed=7)
    m.data["merge_solids"] = False
    m.data["kill_y"] = lo_h - 14.0
    m.data["stencils"] = False

    def mass(x0, z0, x1, z1, y0, y1, surface="concrete"):
        if x1 - x0 < 0.05 or z1 - z0 < 0.05 or y1 - y0 < 0.05:
            return
        m.block(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), [x1 - x0, y1 - y0, z1 - z0], surface=surface)

    def windows(x0, z0, x1, z1, lo, hi):
        """Black window grids (lit 0) on the faces of a mass between heights lo and hi."""
        if hi - lo < 3.0:
            return
        for (cx, cz), yaw, w in ((((x0 + x1) / 2, z1), 0.0, x1 - x0), (((x0 + x1) / 2, z0), 180.0, x1 - x0),
                                 ((x1, (z0 + z1) / 2), 90.0, z1 - z0), ((x0, (z0 + z1) / 2), -90.0, z1 - z0)):
            if w >= 4.0:
                m.add("windows", (cx, (lo + hi) / 2, cz), size=[round(w - 2.0, 2), round(hi - lo, 2)], rot=[0, yaw, 0],
                      cell=[2.2, 3.4], win=[1.2, 1.6], lit=0.0, seed=len(m.data["pieces"]))

    # A, C, the slow way's deck and step: plain masses from the dark
    for R in (A, Cs, D, E):
        mass(R.x0, R.z0, R.x1, R.z1, deep, R.h)
    windows(A.x0, A.z0, A.x1, A.z1, lo_h - 6.0, A.h - 1.5)
    windows(Cs.x0, Cs.z0, Cs.x1, Cs.z1, lo_h - 6.0, Cs.h - 1.5)
    # B: the open storey cut through it, the side door cut through its wall
    y0, top = P.h, P.h + C.PASS_H
    door = p["door"]
    face_lo, face_hi = led.z0, led.z1
    door_side_hi = P.z1 < led.z0 + 0.01            # the door is on B's +z side
    for (z0, z1), has_door in (((L.z0, P.z0), not door_side_hi), ((P.z1, L.z1), door_side_hi)):
        if not has_door:
            mass(L.x0, z0, L.x1, z1, deep, L.h)
            continue
        mass(L.x0, z0, door.x0, z1, deep, L.h)
        mass(door.x1, z0, L.x1, z1, deep, L.h)
        mass(door.x0, z0, door.x1, z1, deep, y0)
        mass(door.x0, z0, door.x1, z1, y0 + DOOR_H, L.h)
    mass(L.x0, P.z0, L.x1, P.z1, deep, y0)                  # the storey's floor
    mass(L.x0, P.z0, L.x1, P.z1, top, L.h)                  # the floors above, carried by the walls
    windows(L.x0, L.z0, L.x1, L.z1, top + 1.0, L.h - 1.5)    # (only above the open storey)
    windows(L.x0, L.z0, L.x1, L.z1, lo_h - 6.0, y0 - 1.5)
    # the ledge on B's side face, on corbels
    mass(led.x0, led.z0, led.x1, led.z1, led.h - 0.6, led.h)
    k = led.x0 + 1.0
    while k < led.x1 - 0.5:
        mass(k - 0.18, led.z0, k + 0.18, led.z1, led.h - 1.8, led.h - 0.6)
        k += 3.5
    # the panels' floor tracks (dressing: dark steel strips flush with the floor)
    for b in p["tracks"]:
        m.deco(((b.x0 + b.x1) / 2, b.y1 - 0.01, (b.z0 + b.z1) / 2), [b.x1 - b.x0, 0.04, b.z1 - b.z0], tone=0.45)
    # a lamp in the storey's ceiling over the panels, and one by the goal
    m.lamp((L.x1 - 4.0, top - 0.05, (P.z0 + P.z1) / 2), (2.4, 0.08, 0.5), color=WARM, light=1.6)
    gx = Cs.x0 + 22.0
    m.lamp((gx, Cs.h + 3.3, 0.0), (0.5, 0.25, 0.5), color=WARM, light=2.4)
    m.add("cyl", (gx, Cs.h + 1.6, 0.0), radius=0.18, height=3.2, rot=[0, 0, 0], band=-1, surface="concrete")
    sp = (A.x0 + 2.0, A.h + 0.05, 0.0)
    m.spawn(sp, yaw=-90.0)
    m.trigger("start", (sp[0], A.h, 0.0), (8, 4, 8), name="start")
    m.trigger("goal", (gx, Cs.h, 0.0), (6, 4, 6), name="goal")
    m.data["gear_rules"] = "city+midmove"
    m.data["gear_config"] = {"morphs": p["morphs"], "chain_flow": 0.0}
    m.data["atmos"] = {"fog_floor": lo_h - 5.0, "fog_floor_density": 0.03, "fog": 1.45, "scatter": 0.12, "ambient": 0.85,
                       "moon": 0.72, "moon_dir": [-30.0, -62.0], "shadow_dist": 90.0, "ramp_hi": 0.66, "ramp_gamma": 1.25,
                       "city_glow": 0.9, "city_col": [0.6, 0.33, 0.15], "sky_fog": 0.6}
    abyss = [round(lo_h - 5.0, 1), 38.0]
    m.data["concrete"] = {"panels": 1.0, "panel_size": [3.2, 3.4], "abyss": abyss}
    m.data["backdrop"] = {"rect": [A.x0 - 6, -20.0, Cs.x1 + 6, 20.0], "seed": 7, "structures": 120, "root_y": round(deep - 60.0, 1),
                          "near_lo": round(lo_h - 18.0, 1), "near_hi": round(L.h, 1), "margin": 400.0, "clear": 40.0,
                          "haze_floor": round(lo_h - 5.0, 1), "abyss": abyss}
    m.save()

    # ---- routes ------------------------------------------------------------------------------------
    run_in = [[sp[0] + 2.0, A.h, 0.0, {}], [A.x1 - 0.5, A.h, 0.0, {}], [P.x0 + 5.0, y0, 0.0, {}]]
    fast = run_in + [list(w[:3]) + [dict(w[3], piece="0")] for w in p["wps"]] + [[gx, Cs.h, 0.0, {}]]
    lat_l = (led.z0 + led.z1) / 2
    sgn = 1.0 if door_side_hi else -1.0
    g1 = {"gear": 1}
    safe = run_in[:2] + [[P.x0 + 5.0, y0, 0.0, dict(g1)],
                         [door.x0 - 2.0, y0, 0.5 * sgn, dict(g1)],
                         [door.x1 - 0.8, y0, lat_l, dict(g1)],
                         [led.x1 - 0.5, y0, lat_l, dict(g1)],
                         [E.x0 - 0.6, D.h, lat_l, {"climb": True}], [E.x0 + 1.5, E.h, lat_l, {"climb": True}],
                         [Cs.x0 - 0.6, E.h, lat_l, {"climb": True}], [Cs.x0 + 2.0, Cs.h, lat_l, {"climb": True}],
                         [gx, Cs.h, 0.0, {}]]
    routes = {"_meta": {"auto_up": True, "source": "gen_points_fixture.py", "pieces": [SP.plan_json(dict(p, k=0))]},
              "fast": fast, "safe": safe}
    (ROOT / "tests" / f"points_fx_{variant}_routes.json").write_text(json.dumps(routes, indent=1))
    # ---- capture shots: the piece in each pose from the line-up, and from outside -----------------------
    lu = p["lineup"]
    shots = []
    side_z = L.z1 if sgn > 0 else L.z0
    views = [("entry", (P.x0 + 6.0, y0 + 1.7, 0.0), (L.x1, y0 + 2.5, 0.0)),            # down the storey: door and exit
             ("door", ((door.x0 + door.x1) / 2 - 7.0, y0 + 1.7, -1.0 * sgn), ((door.x0 + door.x1) / 2, y0 + 2.0, side_z)),
             ("outside", (L.x1 + 14.0, y0 + 4.0, side_z + 16.0 * sgn), ((door.x0 + L.x1) / 2, y0 + 1.0, side_z - 2.0 * sgn))]
    for d in (0, 1, 2):
        for nm, eye, tgt in views:
            dx, dz = tgt[0] - eye[0], tgt[2] - eye[2]
            shots.append({"name": f"points_{variant}_{d}_{nm}", "pos": [round(v, 2) for v in eye],
                          "yaw": round(math.degrees(math.atan2(-dx, -dz)), 1),
                          "pitch": round(math.degrees(math.atan2(tgt[1] - eye[1], math.hypot(dx, dz))), 1), "dim": d, "tick": 0})
    out = ROOT / "qa/out"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"points_fx_{variant}_shots.json").write_text(json.dumps(shots, indent=1))
    print(f"points_fx_{variant}: {len(m.data['pieces'])} pieces, 2 morphs; save {p['t_save']:.2f}s plan, lead {p['lead']:.1f} m, "
          f"v entry {p['v_entry']:.1f} lineup {p['v_lineup']:.2f}, shift reachable {p['a_shift']:.0f} m in; fast {len(fast)} wps, safe {len(safe)} wps")


if __name__ == "__main__":
    for v in sys.argv[1:] or ["slide", "drop"]:
        build(v)
