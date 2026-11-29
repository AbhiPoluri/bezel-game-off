"""The Piston's in-game fixture (docs/GEAR_KIT.md #3): one tiny map per variant, built from the kind's
own fit on its gate fixture (tools/procgen/pieces/piston.py), so the bot proves the poses and the
waypoints the generator would stamp. Not in data/routes.json (not a menu level).

    python3 -I tools/gen_piston_fixture.py          # writes data/maps/gear_piston_<variant>.json
                                                    # and tests/gear_piston_<variant>_routes.json

The plan's fixture city (fixtures.drop_lots) runs along +x at roof height 20; the map turns it to
run along -z from the spawn (x_plan -> -z_map, z_plan -> x_map) and drops it 20 m so the high roof
sits at y 0. Routes: fast (the piece's own waypoints: Rush to the lip, Drift in the air), safe (the
way round: the side deck and the stair tower), each with the line-up run in Rush first.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/procgen"))
sys.path.insert(0, str(ROOT / "tools"))
from gen_gear_demos import Map  # noqa: E402  (its main never runs on import)
import setpieces as SP  # noqa: E402

DY = -20.0
STREET = -30.0


def to_map(x, y, z):
    return (round(z, 3), round(y + DY, 3), round(-x, 3))


def box_map(b):
    """A plan Box -> (x0, x1, z0, z1, y0, y1) in map space."""
    xa, ya, za = to_map(b.x0, b.y0, b.z0)
    xb, yb, zb = to_map(b.x1, b.y1, b.z1)
    return min(xa, xb), max(xa, xb), max(za, zb), min(za, zb), min(ya, yb), max(ya, yb)


def block(m, b, windows=False, surface="concrete"):
    x0, x1, z0, z1, y0, y1 = box_map(b)
    m.add("block", pos=[(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], size=[x1 - x0, y1 - y0, z0 - z1], rot=[0, 0, 0],
          band=-1, surface=surface)
    if windows and y1 - STREET > 8:
        m.facade_windows(x0, x1, z0, z1, min(y1 - 2.5, -8.0), STREET)


def morph_map(mo):
    """A plan morph -> a map morph: sizes swap x/z, poses move, rotations (none here) stay 0."""
    sx, sy, sz = mo["size"]
    poses = {}
    for k, pz in mo["poses"].items():
        x, y, z = pz["pos"]
        poses[k] = {"pos": list(to_map(x, y, z)), "rot": [0.0, 0.0, 0.0]}
    return {"id": mo["id"], "size": [sz, sy, sx], "surface": mo["surface"], "poses": poses}


def wp(x, y, z, **f):
    return [round(x, 2), round(y, 2), round(z, 2), f]


def build(variant, climbs=1):
    from pieces.piston import Piston
    kind = Piston()
    fx = next(f for label, f, _ in kind.fixtures() if variant in label)   # the gate's own fixture
    if climbs == 2:
        # the module's way round (modkinds/piston.py): the same street and pad, two climbs up into B
        from fixtures import drop_lots
        g = {"column": dict(gap=16.0, dd=5.0), "rail": dict(gap=17.0, dd=5.0)}[variant]
        fx = drop_lots(variant, depth_a=110.0, climbs=2, **g)
    ps = [p for p in kind.fit(fx.ctx, fx.i, fx.j) if p["variant"] == variant]
    if not ps:
        raise SystemExit(f"piston/{variant}: no fit on its fixture {dict(SP.REJECT)}")
    p = ps[0]
    m = Map(f"gear_piston_{variant}" + ("_c2" if climbs == 2 else ""), "city+midmove", spawn=(0.0, 0.05, 0.0), kill_y=-24.0)
    m.m["gear_config"]["chain_flow"] = 0.0
    # The buildings, solid from the street (a passage storey left open), black windows only.
    for L in fx.c.lots:
        if getattr(L, "fixture_skip", False):
            continue
        dk = getattr(L, "deck", None)
        if dk is None:
            block(m, SP.Box(L.x0, STREET - DY, L.z0, L.x1, L.h, L.z1), windows=True)
        else:
            block(m, SP.Box(L.x0, STREET - DY, L.z0, L.x1, dk.h, L.z1), windows=True)
            block(m, SP.Box(L.x0, dk.h + 6.0, L.z0, L.x1, L.h, L.z1))
            for cb in getattr(L, "columns", []):
                block(m, SP.Box(cb[0], dk.h, cb[1], cb[2], dk.h + 6.0, cb[3]))
    for b in fx.extra_blocks:
        block(m, b)
    for b in p["housings"]:
        block(m, b, surface="steel")
    for mo in p["morphs"]:
        m.m["gear_config"].setdefault("morphs", []).append(morph_map(mo))
    sx, sy, sz = to_map(*fx.spawn)
    m.m["spawn"] = {"pos": [sx, sy + 0.05, sz], "yaw": 0.0}
    m.trigger("start", (sx, sy, sz - 2.0), (8, 4, 2))
    gx, gy, gz = to_map(*fx.goal)
    m.trigger("goal", (gx, gy, gz), (fx.goal_w, 4, 3))
    # The run-up: up to Drift, then Rush, on A, straight at the line-up.
    lu = p["wps"][0]
    lux, luy, luz = to_map(lu[0], lu[1], lu[2])
    runup = [wp(sx, sy, sz - 2.0), wp(lux, luy, sz - 12.0, gear=1), wp(lux, luy, luz + 4.0, gear=2)]
    fast = runup + [list(to_map(w[0], w[1], w[2])) + [dict(w[3], piece="0")] for w in p["wps"]]
    ex = p["wps"][-1]
    ex_m = to_map(ex[0], ex[1], ex[2])
    fast.append(wp(ex_m[0], ex_m[1], gz - 2.0, gear=1))
    safe = runup[:2] + [wp(lux, luy, 70.0, gear=2)] + [list(to_map(*w[:3])) + [dict(w[3]) if len(w) > 3 else {}] for w in fx.safe_wps] + [wp(to_map(*fx.safe_wps[-1][:3])[0], gy, gz - 2.0)]
    m.routes["fast"] = fast
    m.routes["safe"] = safe
    m.routes["_meta"] = {"auto_up": False, "source": "tools/gen_piston_fixture.py", "variant": variant,
                         "piece": SP.plan_json(dict(p, k=0)), "air_from": len(runup) + p["air_wp"]}
    if climbs == 2:
        m.routes["_meta"]["pieces"] = [m.routes["_meta"]["piece"]]     # (composed.FX / strips read pieces[0])
    m.save()
    print(f"wrote gear_piston_{variant}: active {p['active']} arrival {p['arrival']} save {p['t_save']:.2f}s "
          f"pad {p['pad']}")
    return p


if __name__ == "__main__":
    from pieces.piston import Piston
    climbs = 2 if "--climbs" in sys.argv and sys.argv[sys.argv.index("--climbs") + 1] == "2" else 1
    for v in ([a for a in sys.argv[1:] if a in Piston.variants] or Piston.variants):
        build(v, climbs)
