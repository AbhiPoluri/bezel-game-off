"""A fixture strip on its own (tools/procgen/strips.py), as a city would place it: the fixtures'
run-ins trimmed to strips.RUNIN_KEEP before the lip, the connectors, the entry lot E and the exit
lot X, plus a LEAD-IN roof before E (level with it) so the runner reaches E at a city's speed
instead of from rest. The bot measures whether a fixture still passes once its run-in is cut.

    python3 -I tools/procgen/strip_fixture_map.py sump_drop [piston_column_c2 ...] [--keep 50] [--lead 60]
    -> data/maps/strip_<names>.json, tests/strip_<names>_routes.json  (r1 fast, r_safe safe, r1_no<k>)
    SCORE_MAP=strip_sump_drop SCORE_POLICIES=hold:1,sloppy:8 godot --headless --fixed-fps 120 \\
        --path . res://tests/test_main.tscn -- --test=score

Not a menu level. Every block stands on the street; no text; windows only as the fixtures have them."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/procgen"), str(ROOT / "tools")]
import composed as K  # noqa: E402
import setpieces as SP  # noqa: E402
import strips  # noqa: E402


class _Spec:
    pass


class _Mod:
    """Just what strips.world_xf / emit read: an identity placement (travel -z, no turn)."""

    def __init__(self, S):
        self.id = 0
        self.spec = _Spec()
        self.spec.strip = S
        self.F = SP.Frame((0, -1))
        self.a_org = self.F.a(0.0, 0.0) - S["zE"]
        self.l_org = self.F.lat(0.0, 0.0)


def block(x0, z0, x1, z1, y0, y1, nid):
    return {"id": f"p{nid}", "kind": "block", "pos": [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2],
            "size": [x1 - x0, y1 - y0, z1 - z0], "rot": [0, 0, 0], "band": -1, "surface": "concrete"}


def build(names, keep=strips.RUNIN_KEEP, lead=60.0):
    S = strips.assemble(names, keep=keep)
    m = _Mod(S)
    base = S["E"][4]
    kill = min(P["kill"] for P in S["parts"])
    street = kill - K.DEEP
    em = strips.emit(m, base, street, 0)
    xf = strips.world_xf(m, base)
    assert xf.turn == 0 and xf.d == [0.0, 0.0, 0.0], (xf.turn, xf.d)
    pieces = []
    for k, q in enumerate(em["pieces"]):
        q = dict(q, id=f"p{k + 1}")
        pieces.append(q)
    nid = len(pieces) + 1
    ex0, ez0, ex1, ez1, eh = S["E"]
    xx0, xz0, xx1, xz1, xh = S["X"]
    pieces.append(block(ex0, ez0, ex1, ez1 + lead, street, eh, nid))         # E with the lead-in behind it
    pieces.append(block(xx0, xz0, xx1, xz1, street, xh, nid + 1))            # X
    nid += 2
    sx = S["sx"]
    spawn = [sx, eh + 0.05, ez1 + lead - 3.0]
    pieces.append({"id": f"p{nid}", "kind": "trigger", "trigger": "start", "pos": [sx, eh, ez1 + lead - 6.0],
                   "size": [8, 4, 2], "rot": [0, 0, 0]})
    gz = xz0 + 6.0
    gx = (xx0 + xx1) / 2
    pieces.append({"id": f"p{nid + 1}", "kind": "trigger", "trigger": "goal", "pos": [gx, xh, gz],
                   "size": [xx1 - xx0, 4, 3], "rot": [0, 0, 0]})
    nid += 2
    run = [[sx, eh, ez1 + lead - 8.0, {}], [sx, eh, ez1 - 4.0, {}]]
    tail = [[gx, xh, gz + 2.0, {}]]
    routes = {"_meta": {"auto_up": True, "source": "strip_fixture_map.py", "keep": keep, "lead": lead,
                        "pieces": em["metas"]}}
    n = len(S["parts"])
    routes["r1"] = run + strips.route(em, lambda k: "fast") + tail
    routes["r_safe"] = run + strips.route(em, lambda k: "safe") + tail
    for j in range(n):
        routes[f"r1_no{j}"] = run + strips.route(em, lambda k, j=j: "safe" if k == j else "fast") + tail
    m0 = S["parts"][0]["m"]
    xs = [v for p in pieces if p["kind"] == "block" for v in (p["pos"][0] - p["size"][0] / 2, p["pos"][0] + p["size"][0] / 2)]
    zs = [v for p in pieces if p["kind"] == "block" for v in (p["pos"][2] - p["size"][2] / 2, p["pos"][2] + p["size"][2] / 2)]
    top = max(p["pos"][1] + p["size"][1] / 2 for p in pieces if p["kind"] == "block")
    atmos = dict(m0["atmos"], fog_floor=kill - 2.0)
    name = "strip_" + "_".join(names) + ("" if keep == strips.RUNIN_KEEP else f"_k{int(keep)}")
    out = {"name": name, "look": "city", "story": "", "stencils": False, "gear_rules": "city+midmove",
           "gear_config": {"morphs": em["morphs"], "chain_flow": 0.0}, "kill_y": kill, "merge_solids": False,
           "atmos": atmos, "concrete": dict(m0.get("concrete", {}), abyss=[kill - 2.0, 38.0]),
           "backdrop": dict(m0["backdrop"], rect=[min(xs) - 10, min(zs) - 10, max(xs) + 10, max(zs) + 10],
                            root_y=street - 60.0, near_lo=kill - 14.0, near_hi=top + 8.0, margin=560.0, clear=30.0,
                            haze_floor=kill - 2.0, abyss=[kill - 2.0, 38.0]),
           "spawn": {"pos": spawn, "yaw": 0.0}, "pieces": pieces, "next_id": nid}
    if em["zones"]:
        out["gear_config"]["flow_band_cap_zones"] = em["zones"]
    (ROOT / "data/maps" / f"{name}.json").write_text(json.dumps(out, indent=1))
    (ROOT / "tests" / f"{name}_routes.json").write_text(json.dumps(routes, indent=1))
    print(f"wrote {name}: {len(pieces)} pieces, {len(em['morphs'])} morphs, {len(em['zones'])} cap zones, "
          f"r1 {len(routes['r1'])} wps")
    return name


if __name__ == "__main__":
    a = sys.argv[1:]
    keep = float(a[a.index("--keep") + 1]) if "--keep" in a else strips.RUNIN_KEEP
    lead = float(a[a.index("--lead") + 1]) if "--lead" in a else 60.0
    names = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] not in ("--keep", "--lead"))]
    for nm in names:
        build([nm], keep, lead)
