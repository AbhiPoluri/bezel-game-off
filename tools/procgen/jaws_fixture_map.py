"""A tiny playable fixture map per Jaws variant, built from the kind's own fit() on a test fixture
(so the game runs exactly the poses the gate checked). Not a shipped course: nothing goes into
data/routes.json. Writes data/maps/jaws_fx_<variant>.json, tests/jaws_fx_<variant>_routes.json
(routes: fast = the Jaws in Rush, safe = the drop to the street deck and the stairs up) and
qa/out/jaws_fx_<variant>_shots.json (capture_gear shots: each pose, and mid-swing).

    python3 -I tools/procgen/jaws_fixture_map.py [hang bascule]
    SCORE_MAP=jaws_fx_hang SCORE_POLICIES=hold:1 bash tests/run.sh score      # ace + hold
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/procgen"), str(ROOT / "tools")]
import setpieces as SP  # noqa: E402
from fixtures import H, two_lots  # noqa: E402
import gen_gear_demos as G  # noqa: E402

OY = -H                  # the fixture's roofs (H) sit at y 0 in the map
GAP, DEPTH_A, V = 16.0, 80.0, 13.2


def build(variant):
    kinds = SP.load_kinds()
    fx = two_lots(gap=GAP, dy=0.0, v=V)            # the gate's fixture; A is run back to DEPTH_A below
    ps = [p for p in kinds["jaws"].fit(fx.ctx, fx.i, fx.j) if p["variant"] == variant]
    if not ps:
        raise SystemExit(f"jaws/{variant} doesn't fit the fixture: {SP.REJECT}")
    p = ps[0]
    name = f"jaws_fx_{variant}"
    m = G.Map(name, "city+midmove", spawn=(-DEPTH_A + 3.0, 0.05, p["lat"]), yaw=-90.0)
    m.m["gear_config"]["chain_flow"] = 0.0
    S = fx.c.surf
    A, B, D = S[0], S[1], S[2]
    m.building(-DEPTH_A, A.x1, A.z1, A.z0, A.h + OY)                      # A, lengthened back: a run-in from rest
    m.building(B.x0, B.x1, B.z1, B.z0, B.h + OY)
    m.building(D.x0, D.x1, D.z1, D.z0, D.h + OY, windows=False)           # the street deck (the way round)
    # the safe line's stairs back up from the deck onto B (6 m: 14 steps)
    # (the deck's whole width and length, so a runner dropping in at speed lands on the flight)
    m.stairs_x(D.z1, D.z0, D.x0, D.h + OY, 14, rise=0.43, run=(D.x1 - D.x0) / 14, dx=1)
    for b in p["housings"]:
        m.building(b.x0, b.x1, b.z1, b.z0, b.y1 + OY, bottom=b.y0 + OY, windows=False)
    for mo in p["morphs"]:
        mo = json.loads(json.dumps(mo))
        for pz in mo["poses"].values():
            pz["pos"][1] = round(pz["pos"][1] + OY, 3)
        # ("pivot" is in the leaf's own frame: it moves with the poses, unshifted)
        m.m["gear_config"].setdefault("morphs", []).append(mo)
    lat = p["lat"]
    x_start = -DEPTH_A + 3.0
    m.trigger("start", (x_start + 3.0, 0.0, lat), (2, 4, 8))
    m.trigger("goal", (B.x1 - 4.0, 0.0, lat), (6, 4, 8))
    wps = [[w[0], w[1] + OY, w[2], dict(w[3], piece="0")] for w in p["wps"]]
    # the run-in: build speed in Drift (the arrival gear), then the piece's own line-up shift
    m.routes["fast"] = ([G.wp(x_start, 0, lat), G.wp(-60.0, 0, lat, gear=1), G.wp(-40.0, 0, lat, gear=1),
                         G.wp(-26.0, 0, lat, gear=1)]
                        + wps + [G.wp(B.x1 - 6.0, 0, lat), G.wp(B.x1 - 3.0, 0, lat)])
    zd = (D.z0 + D.z1) / 2
    m.routes["safe"] = [G.wp(x_start, 0, lat), G.wp(-30.0, 0, lat), G.wp(-8.0, 0, zd), G.wp(-0.5, 0, zd),
                        G.wp(D.x1 - 0.5, 0, zd), G.wp(B.x0 + 2.0, 0, zd),
                        G.wp(B.x0 + 6.0, 0, lat), G.wp(B.x1 - 3.0, 0, lat)]
    m.routes["_meta"] = {"auto_up": True, "pieces": [{"k": 0, "kind": "jaws", "variant": variant, "active": p["active"],
                                                       "arrival": p["arrival"], "intent": p["intent"]}]}
    m.save()
    # capture shots: the line-up view in Drift (open, ghosts shut), in Rush (shut), mid-swing, side
    lu = p["lineup"]
    eye = [lu[0], lu[1] + OY, lu[2]]
    side = [GAP / 2, 4.0, lat - 22.0]
    shots = [
        {"name": f"{name}_drift", "pos": eye, "yaw": -90, "pitch": -6, "dim": 1, "noarms": True},
        {"name": f"{name}_rush", "pos": eye, "yaw": -90, "pitch": -6, "dim": 2, "noarms": True},
        {"name": f"{name}_still_side", "pos": side, "yaw": 0, "pitch": -12, "dim": 0, "noarms": True},
        {"name": f"{name}_rush_side", "pos": side, "yaw": 0, "pitch": -12, "dim": 2, "noarms": True},
        # from Drift, shift up and stop 0.12 s in: halfway through the 0.25 s swing
        {"name": f"{name}_mid_side", "pos": side, "yaw": 0, "pitch": -12, "dim": 1, "vel": [14.2, 0, 0],
         "flow": 1.0, "shift": 1, "ticks": 14, "noarms": True},
    ]
    out = ROOT / "qa/out"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}_shots.json").write_text(json.dumps(shots, indent=1))
    print(f"{name}: lat {lat:.1f}, active {p['active']} arrival {p['arrival']}, v_lineup {p['v_lineup']:.2f} "
          f"v_lip {p['v_lip']:.2f}, save {p['t_save']:.2f}s")


if __name__ == "__main__":
    for v in sys.argv[1:] or ["hang", "bascule"]:
        build(v)
