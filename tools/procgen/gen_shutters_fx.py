"""The Shutters' game fixtures (tools/procgen/pieces/shutters.py): one tiny map per variant, built
from the same fixture the gate fits (fixtures.facade), so the bot proves the piece the kind
actually wrote. Not a level: written to tests/fixtures/ (not data/maps, not data/routes.json),
run by tests/shutters_test.gd.

    python3 -I tools/procgen/gen_shutters_fx.py        # writes tests/fixtures/shutters_fx_<variant>.json

Each map: A's long run-up, the tower T with the shutters on its face, B; the catch deck under
the gap (an annex standing on the street), run 9 m off the face, and at its far end a stair out
sideways and a landing back onto B (the safe line, demo D's low_road_exit mirrored). Rules kept: no text (stencils off), black windows only, no railings,
everything stands on the street or is hinged and strutted into T's face. Routes:
  fast  the line-up, then the kind's waypoints (every hop's shift in the air: {air: true})
  safe  off A's lip onto the deck, the stair, B; never a gear flag (auto_up only)
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
sys.path.insert(0, str(ROOT / "tools"))
import setpieces as SP  # noqa: E402
import fixtures as FX  # noqa: E402
from gen_gear_demos import Map, wp  # noqa: E402

OUT = ROOT / "tests/fixtures"
Y0 = FX.H                         # fixture heights -> game heights (A's roof at y 0)


def _y(v):
    return round(v - Y0, 3)


def _shift_pose(pz):
    return {"pos": [pz["pos"][0], _y(pz["pos"][1]), pz["pos"][2]], "rot": pz["rot"]}


def build(label, fx, variant):
    kind = SP.REGISTRY["shutters"]
    ps = [p for p in kind.fit(fx.ctx, fx.i, fx.j) if p["variant"] == variant]
    if not ps:
        raise SystemExit(f"{label}: no {variant} fit ({SP.REJECT})")
    p = ps[0]
    c = fx.c
    A, B, T, D = c.surf[p["A"]], c.surf[p["B"]], fx.tower, fx.low
    xl = p["lat"]
    name = f"shutters_fx_{variant}"
    m = Map(name, "city+midmove", spawn=(xl, 0.05, A.z1 - 2.0))
    m.m["gear_config"] = {"chain_flow": 0.0, "morphs": [
        {**mo, "poses": {k: _shift_pose(v) for k, v in mo["poses"].items()}}    # ("pivot" is in the body's
        for mo in p["morphs"]]}                                                  # own frame: it rides along)
    m.building(A.x0, A.x1, A.z1, A.z0, _y(A.h))
    m.building(B.x0, B.x1, B.z1, B.z0, _y(B.h))
    m.building(T.x0, T.x1, T.z1, T.z0, _y(T.h))
    m.building(D.x0, D.x1, D.z1, D.z0, _y(D.h), windows=False)          # the catch deck, on the street
    # the safe line's way up: out and back, demo D's low_road_exit mirrored. A stair climbs out
    # sideways from the deck's far end (away from the face), a landing brings you back onto B.
    n = int(-(-(B.h - D.h) // 0.42))
    x_deck = D.x1
    z_end = B.z1
    m.stairs_x(z_end + 6, z_end, x_deck, _y(D.h), n, rise=0.42, run=1.05, dx=1)
    x_out = x_deck + n * 1.05
    m.building(x_deck, x_out, z_end, z_end - 6, _y(B.h), windows=False)
    m.trigger("start", (xl, 0.0, A.z1 - 4.0), (8, 4, 2))
    m.trigger("goal", (xl + 2.0, _y(B.h), B.z0 + 8.0), (10, 4, 4))
    m.lamp((T.x1 + 0.3, _y(max(A.h, B.h)) + 4.5, (A.z0 + B.z1) / 2))
    m.lamp((A.x1 - 0.3, 2.5, A.z0 + 20.0))
    # (untagged run-up points first: the hold control locks its gear from the line-up, in Rush)
    fast = [wp(xl, 0.0, A.z1 - 3.0), wp(xl, 0.0, 30.0), wp(xl, 0.0, 13.0)] + [[w[0], _y(w[1]), w[2], dict(w[3], piece="0")] for w in p["wps"]]
    fast.append(wp(xl, _y(B.h), B.z0 + 8.0))
    xs = D.x0 + 9.0
    yd, yb = _y(D.h), _y(B.h)
    safe = [wp(xl, 0.0, A.z1 - 3.0), wp(xs, 0.0, A.z1 - 24.0), wp(xs, 0.0, 12.0), wp(xs, 0.0, 1.0),
            wp(xs, yd, -16.0), wp(xs, yd, z_end + 8.0), wp(x_deck - 1.0, yd, z_end + 3), wp(x_deck + 1.0, yd + 0.4, z_end + 3),
            wp(x_out - 1.5, yb - 0.2, z_end + 3), wp(x_out - 1.5, yb, z_end - 3), wp(1.0, yb, z_end - 3),
            wp(xl + 2.0, yb, B.z0 + 8.0)]
    m.routes = {"_meta": {"auto_up": True, "variant": variant, "gears": p["gears"], "arrival": p["arrival"],
                          "shifts": p["shifts"], "ledges": p["ledges"], "t_save_plan": round(p["t_save"], 2)},
                "fast": fast, "safe": safe}
    m.m["pieces"] = m.pieces
    m.m["next_id"] = m.n
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(m.m, indent=1))
    (OUT / f"{name}_routes.json").write_text(json.dumps(m.routes, indent=1))
    print(f"wrote {name}: {len(m.pieces)} pieces, {len(p['morphs'])} morphs, gears {p['gears']} (arrival {p['arrival']}), "
          f"{p['shifts']} shifts, gaps {[L['gap'] for L in p['ledges']]}")


def main():
    SP.load_kinds()
    for label, fx, _ in SP.REGISTRY["shutters"].fixtures():
        variant = label.split()[1]
        build(label, fx, variant)


if __name__ == "__main__":
    main()
