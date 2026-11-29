"""Strip fixtures (docs/GEAR_BEATS.md "PLAN: the generator makes it"): every composed.FX fixture as
the generator emits it in a city (strips.py: the entry lot E, the connector, the fixture with its
run-in cut, the connector, the exit lot X), alone on a map, with r1 (fast) and r_safe (safe) routes
from strips.route. If the bot proves a strip fixture here (ace r1 and r_safe, r_safe - r1 >= 1.0 s,
hold PIECE=0 fails or loses >= 1.0 s), the trim and the connectors kept the fixture's proof.

    python3 -I tools/procgen/strip_fx.py [names...]      # -> data/maps/strip_fx_<name>.json + tests/..._routes.json
    python3 -I tools/procgen/strip_fx.py --measure [names...]   # builds, then ace + hold (two godot at most)
"""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
import composed as K  # noqa: E402
import strips  # noqa: E402
import setpieces as SP  # noqa: E402

BASE = 20.0


class _M:
    """A stand-in module: strip along world -z, its E lot's lip at z = 0."""

    def __init__(self, spec):
        self.spec, self.id = spec, 0
        self.F = SP.Frame((0, -1))
        self.a_org, self.l_org = -spec.strip["zE"], 0.0


def build(names, out_name=None):
    sp = strips.spec("strip:" + "+".join(names), names)
    S = sp.strip
    m = _M(sp)
    street = BASE - 40.0
    em = strips.emit(m, BASE, street, 0)
    xf = strips.world_xf(m, BASE)
    pieces = []
    nid = [0]

    def add(q):
        nid[0] += 1
        q = dict(q, id=f"p{nid[0]}")
        pieces.append(q)

    for q in em["pieces"]:
        add(q)
    for nm in ("E", "X"):
        x0, z0, x1, z1, top = S[nm]
        a, b = xf.p([x0, top, z0]), xf.p([x1, top, z1])
        y = top + (BASE - S["E"][4])
        add({"kind": "block", "pos": [round((a[0] + b[0]) / 2, 3), round((y + street) / 2, 3), round((a[2] + b[2]) / 2, 3)],
             "size": [round(abs(b[0] - a[0]), 3), round(y - street, 3), round(abs(b[2] - a[2]), 3)], "rot": [0, 0, 0],
             "band": -1, "surface": "concrete"})
    ex0, ez0, ex1, ez1, etop = S["E"]
    spawn = xf.p([S["sx"], etop + 0.05, ez1 - 3.0])
    xx0, xz0, xx1, xz1, xtop = S["X"]
    g = xf.p([(xx0 + xx1) / 2, xtop + 1.0, (xz0 + xz1) / 2])
    add({"kind": "trigger", "trigger": "goal", "pos": g, "size": [xx1 - xx0, 2.0, xz1 - xz0], "rot": [0, 0, 0]})
    m0 = S["parts"][0]["m"]
    kill = min(P["kill"] for P in S["parts"]) + (BASE - S["E"][4])
    out = {"name": out_name or "strip_fx_" + "_".join(names), "look": "city", "story": "", "stencils": False,
           "gear_rules": "city+midmove", "gear_config": {"morphs": em["morphs"], "chain_flow": 0.0, "flow_band_cap_zones": em["zones"]},
           "kill_y": kill, "merge_solids": False, "atmos": dict(m0["atmos"], fog_floor=kill - 2.0),
           "concrete": dict(m0.get("concrete", {}), abyss=[kill - 2.0, 38.0]),
           "backdrop": dict(m0["backdrop"], root_y=street - 60.0, near_lo=kill - 14.0, haze_floor=kill - 2.0, abyss=[kill - 2.0, 38.0]),
           "spawn": {"pos": spawn, "yaw": 0.0}, "pieces": pieces, "next_id": nid[0] + 1}
    run = [[spawn[0], spawn[1] - 0.05, round(spawn[2] - 6.0, 3), {}]]
    meta = {"auto_up": True, "source": "strip_fx.py", "pieces": em["metas"]}
    routes = {"_meta": meta, "r1": run + strips.route(em, lambda k: "fast"), "r_safe": run + strips.route(em, lambda k: "safe")}
    (ROOT / "data/maps" / f"{out['name']}.json").write_text(json.dumps(out, indent=1))
    (ROOT / "tests" / f"{out['name']}_routes.json").write_text(json.dumps(routes, indent=1))
    return out["name"]


def measure(name):
    import measure_pieces as MP
    ace = MP.godot(name, f"{name}_ace", SCORE_POLICIES="")
    hold = MP.godot(name, f"{name}_hold0", SCORE_ACE="0", SCORE_ROUTES="r1", SCORE_POLICIES="hold:1", PIECE="0")
    r = (ace or {}).get("routes", {})
    h = (hold or {}).get("policies", {}).get("hold", {}).get("r1", [{}])[0]
    r1, rs = r.get("r1", {}), r.get("r_safe", {})
    save = (rs["secs"] - r1["secs"]) if r1.get("done") and rs.get("done") else None
    loss = (h["secs"] - r1["secs"]) if h.get("done") and r1.get("done") else None
    ok = save is not None and save >= 1.0 and (not h.get("done") or (loss or 0) >= 1.0)
    return (f"{name}: r1 {'ok' if r1.get('done') else 'X'} {r1.get('secs')} wp {r1.get('wp')}/{r1.get('of')}  "
            f"r_safe {'ok' if rs.get('done') else 'X'} {rs.get('secs')} wp {rs.get('wp')}/{rs.get('of')}  save {save}  "
            f"hold {'ok+' + str(round(loss, 2)) if h.get('done') and loss is not None else 'FAIL ' + str(h.get('wp')) + '/' + str(h.get('of'))}  "
            f"{'PASS' if ok else 'fail'}")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    names = a or list(K.FX)
    built_ = [build([n]) for n in names]
    if "--measure" in sys.argv:
        from concurrent.futures import ThreadPoolExecutor
        import os
        with ThreadPoolExecutor(int(os.environ.get("STRIP_FX_WORKERS", "2"))) as ex:
            for line in ex.map(measure, built_):
                print(line, flush=True)
    else:
        print("\n".join(built_))
