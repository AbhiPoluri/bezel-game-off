"""The Flip's bot proof (tools/procgen/pieces/flip.py): a tiny map built from the kind's own fixture
(fixtures.facade_gap, run along -z so the bot starts facing it), with the morphs and fast waypoints
exactly as Flip.fit() makes them. Not a level: nothing here goes in data/routes.json.

    python3 -I tools/procgen/gen_flip_fixture.py [ramp|treads ...]
writes data/maps/kind_flip_<variant>.json and tests/kind_flip_<variant>_routes.json, then
    SCORE_MAP=kind_flip_ramp bash tests/run.sh score                                  # ace: fast + safe
    SCORE_MAP=kind_flip_ramp SCORE_ACE=0 SCORE_ROUTES=fast SCORE_POLICIES=hold:1 bash tests/run.sh score

Routes: "fast" (Rush on the ledge, Drift from the line-up, the wall-run across the slot), "safe"
(Rush held: the stair, the terrace, a climb up the jutting storey, its roof, the drop back onto
ledge B). The hold control runs "fast" holding Rush through the piece (its waypoints carry piece 0).
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
sys.path.insert(0, str(ROOT / "tools"))
import setpieces as SP  # noqa: E402
import fixtures  # noqa: E402
import gen_gear_demos as GD  # noqa: E402

GAP, DY, DH = 13.0, -1.0, 4.0


def build(variant):
    SP.load_kinds()
    fx = fixtures.facade_gap(gap=GAP, dy=DY, dh=DH, n=(0, -1), H0=0.0)
    ps = [p for p in SP.REGISTRY["flip"].fit(fx.ctx, fx.i, fx.j) if p["variant"] == variant]
    if not ps:
        sys.exit(f"flip/{variant} does not fit its fixture: {SP.REJECT}")
    p = ps[0]
    F = fx.geo["F"]

    def blk(m, a0, a1, l0, l1, y0, y1, windows=False):
        b = F.box(a0, a1, l0, l1, y0, y1)
        if y0 <= GD.STREET + 0.01:
            return m.building(b.x0, b.x1, b.z1, b.z0, y1, windows=windows)
        return m.add("block", pos=[(b.x0 + b.x1) / 2, (y0 + y1) / 2, (b.z0 + b.z1) / 2],
                     size=[b.x1 - b.x0, y1 - y0, b.z1 - b.z0], rot=[0, 0, 0], band=-1, surface="concrete")

    name = f"kind_flip_{variant}"
    m = GD.Map(name, "city+midmove", spawn=(4.0, 0.05, 126.0))
    st = GD.STREET
    blk(m, -130.0, -40.0, 0.0, 8.0, st, 0.0)                       # the start: a low building (a run-up into Rush)
    blk(m, -40.0, 0.0, 0.0, 2.5, st, 0.0)                          # ledge A (a setback storey)
    blk(m, -40.0, 0.0, -20.0, 0.0, st, 14.0, windows=True)         # tower A
    blk(m, GAP, GAP + 40.0, -20.0, 0.0, st, 14.0, windows=True)    # tower B
    blk(m, GAP, GAP + 40.0, 0.0, 2.5, st, DY)                      # ledge B
    blk(m, GAP, GAP + 10.0, 0.0, 2.5, DH - 0.8, DH)                # terrace T, a shelf on B's face
    blk(m, GAP + 10.0, GAP + 18.0, 0.0, 2.6, DH - 0.8, DH + 3.5)   # the jutting storey (its top: U)
    m.trigger("start", (4.0, 0.0, 122.0), (8, 4, 2))
    gb = F.box(GAP + 32.0, GAP + 39.0, 0.0, 2.5, 0, 0)
    m.trigger("goal", ((gb.x0 + gb.x1) / 2, DY, (gb.z0 + gb.z1) / 2), (2.5, 4, 7))
    m.m["gear_config"] = {"morphs": p["morphs"], "chain_flow": 0.0}

    def w(a, lat, y, **f):
        x, z = F.xz(a, lat)
        return [round(x, 2), round(y, 2), round(z, 2), f]
    head = [w(-124.0, 4.0, 0.0), w(-52.0, 2.0, 0.0), w(-38.0, 0.75, 0.0)]
    pw = [list(q[:3]) + [dict(q[3], piece="0")] for q in p["wps"]]
    tail = [w(GAP + 8.0, 1.25, DY), w(GAP + 36.0, 1.25, DY)]
    m.routes["_meta"] = {"auto_up": True, "pieces": [SP.plan_json(dict(p, k=0))]}
    m.routes["fast"] = head + pw + tail
    m.routes["safe"] = head[:2] + [w(-38.0, 1.4, 0.0, gear=2), w(-12.0, 1.4, 0.0, gear=2), w(-0.5, 1.4, 0.0, gear=2),
                                   w(GAP / 2, 1.4, DH / 2, gear=2), w(GAP + 2.5, 1.25, DH, gear=2),
                                   w(GAP + 9.4, 1.25, DH, gear=2, climb=True), w(GAP + 11.0, 1.25, DH + 3.5, gear=2, climb=True),
                                   w(GAP + 16.5, 1.25, DH + 3.5, gear=2), w(GAP + 24.0, 1.25, DY, gear=2)] + tail[1:]
    m.save()
    print(f"  {variant}: {len(p['morphs'])} morph(s), stair {p['theta']:.1f} deg, lead {p['lead']:.1f} m,"
          f" plan save {p['t_save']:.2f} s, plan hold loss {p['t_hold'] - p['t_piece']:.2f} s")
    return p


if __name__ == "__main__":
    for v in sys.argv[1:] or ["ramp", "treads"]:
        build(v)
