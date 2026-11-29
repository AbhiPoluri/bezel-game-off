"""The Sump's proof map (pieces/sump.py): a tiny level built from the kind's own fixture and fit, so
the bot runs exactly the poses and fast_wps the generator would stamp. Not a menu level (never in
data/routes.json). Writes data/maps/sump_<variant>.json and tests/sump_<variant>_routes.json:
  r1      the fast line: Still before the plate, down the shaft, under the hall, Drift out
  r_safe  the way over: climb the hall's face, across its roof, run off onto the exit roof
Both start at the same spawn and finish at the same goal, 30 m past the exit (so the rebuild from
Still's 10 m/s is in the time).

    python3 -I tools/procgen/sump_map.py [drop|ramp ...] [--nocap | --zone]   (--nocap: sump_<v>_nocap, no flow_band_cap; --zone: sump_<v>_zone, the cap only in the piece's window, as city_build ships it)
    SCORE_MAP=sump_drop SCORE_POLICIES=hold:1 godot --headless --fixed-fps 120 --path . \
        res://tests/test_main.tscn -- --test=score
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/procgen"), str(ROOT / "tools")]
import gen_gear_demos as G  # noqa: E402
import setpieces as SP  # noqa: E402
from fixtures import H, sump_site  # noqa: E402

Y = -H                 # fixture roofs at 20 m -> the map's A roof at 0 (street at -30)
import os  # noqa: E402
SITE = dict(drop=3.8, rise=float(os.environ.get("SUMP_RISE", "8.2")), hall_len=float(os.environ.get("SUMP_HALL", "24")), depth_a=90.0, depth_b=40.0, width=30.0,
            safe_lat=8.0)
CLIMB = 3.5            # the way over: plant plinths up to the hall roof, one climb (<= this) each


def box(m, b, windows=False, surface="concrete"):
    """A Box (fixture coords) as a solid block standing on whatever is under it."""
    return m.add("block", pos=[(b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2 + Y, (b.z0 + b.z1) / 2],
                 size=[b.x1 - b.x0, b.y1 - b.y0, b.z1 - b.z0], rot=[0, 0, 0], band=-1, surface=surface)


def build(variant, cap=True):
    SP.load_kinds()
    K = SP.REGISTRY["sump"]
    import pieces.sump as M
    save_min = M.SAVE_MIN
    M.SAVE_MIN = -99.0      # the plan's estimate of the way over is a guess: the bot measures it here
    fx = sump_site(**SITE)
    ps = [p for p in K.fit(fx.ctx, fx.i, fx.j) if p["variant"] == variant]
    M.SAVE_MIN = save_min
    assert ps, f"no {variant} fit: {SP.REJECT}"
    p = ps[0]
    S = fx.c.surf
    A, Hr, P, B = S[0], S[1], S[p["passage"]], S[3]
    lat, drop = p["lat"], p["drop"]
    shaft = p["voids"][0]
    m = G.Map(f"sump_{variant}" + ("_zone" if cap == "zone" else "" if cap else "_nocap"), "city+midmove", spawn=(A.x0 + 3.0, 0.05, SITE["safe_lat"]), yaw=-90.0)
    import copy
    morphs = copy.deepcopy(p["morphs"])
    for mo in morphs:
        mo["poses"] = {k: {"pos": [pz["pos"][0], round(pz["pos"][1] + Y, 3), pz["pos"][2]], "rot": list(pz["rot"])}
                       for k, pz in mo["poses"].items()}
    # city_build's piece config, plus (cap=True) flow_band_cap: each gear caps your run pace, so Still
    # holds you at 10 m/s (the trade GEAR_KIT prices). Piece cities ship without it today.
    m.m["gear_config"] = {"morphs": morphs, "chain_flow": 0.0}
    if cap == "zone":
        # as city_build ships it: the cap only in the piece's window
        xs, ys, zs = [w[0] for w in p["wps"]], [w[1] + Y for w in p["wps"]], [w[2] for w in p["wps"]]
        m.m["gear_config"]["flow_band_cap_zones"] = [[min(xs) - 3.0, min(ys) - 8.0, min(zs) - 3.0,
                                                      max(xs) + 3.0, max(ys) + 6.0, max(zs) + 3.0]]
    elif cap:
        m.m["gear_config"]["flow_band_cap"] = True
    st = G.STREET - Y
    # A: solid round the shaft; the shaft's floor; the shaft is left open (no carving)
    sz0, sz1 = shaft.z0, shaft.z1
    for b in (SP.Box(A.x0, st, A.z0, shaft.x0, A.h, A.z1),
              SP.Box(shaft.x0, st, A.z0, A.x1, A.h, sz0),
              SP.Box(shaft.x0, st, sz1, A.x1, A.h, A.z1)):
        box(m, b)
    for b in p["housings"]:
        if b.y1 <= P.h:     # the shaft floor, down to the street
            box(m, SP.Box(b.x0, st, b.z0, b.x1, b.y1, b.z1))
        else:               # the guide columns, standing on it
            box(m, b, surface="steel")
    # the hall: the floor under the open storey, walls either side, the storeys over it on them
    hx0, hx1 = 0.0, SITE["hall_len"]
    slot_top = P.h + P.slot_h
    box(m, SP.Box(hx0, st, Hr.z0, hx1, P.h, Hr.z1))
    box(m, SP.Box(hx0, P.h, Hr.z0, hx1, slot_top, P.z0))
    box(m, SP.Box(hx0, P.h, P.z1, hx1, slot_top, Hr.z1))
    box(m, SP.Box(hx0, slot_top, Hr.z0, hx1, Hr.h, Hr.z1))
    # the way over's first climb: a plant plinth at the hall's foot, on the safe lane
    sl = SITE["safe_lat"]
    n_up = -(-SITE["rise"] // CLIMB)
    n_up = int(n_up)
    STEP = SITE["rise"] / n_up
    for k in range(1, n_up):                      # plinth k: STEP*k tall, 4 m deep, stepping back from the hall
        box(m, SP.Box(-4.0 * (n_up - k), A.h, sl - 3.0, -4.0 * (n_up - k - 1), A.h + STEP * k, sl + 3.0))
    box(m, SP.Box(B.x0, st, B.z0, B.x1, B.h, B.z1))
    # black windows on the outer faces, under the roofs (owner: black windows only)
    # (not on the faces where A, the hall and B meet: the shaft and the passage mouth are there)
    for (x0, x1, z0, z1, top, faces) in ((A.x0, A.x1, A.z0, A.z1, A.h, "-x +z -z"), (hx0, hx1, Hr.z0, Hr.z1, Hr.h, "+z -z"),
                                         (B.x0, B.x1, B.z0, B.z1, B.h, "+x +z -z")):
        hgt = (top + Y - 2.5) - G.STREET - 4.0
        cy = G.STREET + 2.0 + hgt / 2
        for face, pos, w, yaw in (("+z", [(x0 + x1) / 2, cy, z1], x1 - x0, 0), ("-z", [(x0 + x1) / 2, cy, z0], x1 - x0, 180),
                                  ("+x", [x1, cy, (z0 + z1) / 2], z1 - z0, 90), ("-x", [x0, cy, (z0 + z1) / 2], z1 - z0, -90)):
            if face in faces.split():
                m.add("windows", pos=pos, size=[w - 1.0, hgt], rot=[0, yaw, 0], cell=[2.2, 3.2], win=[1.0, 1.6], lit=0.0, seed=m.n)
    gx = B.x0 + 30.0
    m.trigger("start", (A.x0 + 6.0, A.h + Y, sl), (2, 4, 8))
    m.trigger("goal", (gx, B.h + Y, 0.0), (2, 4, 30))
    m.lamp((A.x1 - 0.3, A.h + Y + 2.0, A.z1 - 0.3))

    def W(x, y, z, **f):
        return [round(x, 2), round(y + Y, 2), round(z, 2), f]
    run_in = [W(A.x0 + 8.0, A.h, sl), W(-40.0, A.h, sl)]
    lu = p["wps"][0]
    pre = W(lu[0] - 2.0, A.h, lu[2])        # untagged, so the Still shift goes in at the line-up's lead
    fast = run_in + [W(lu[0] - 12.0, A.h, (sl + lu[2]) / 2), pre]
    for w in p["wps"]:
        f = dict(w[3])
        f["piece"] = "0"
        fast.append(W(w[0], w[1], w[2], **f))
    fast += [W(B.x0 + 16.0, B.h, 0.0), W(gx + 1.0, B.h, 0.0)]
    over = []
    for k in range(n_up):                          # each climb: at the face, then up on top
        xf = -4.0 * (n_up - 1 - k)
        y0 = A.h + STEP * k
        y1 = Hr.h if k == n_up - 1 else y0 + STEP
        over += [W(xf - 0.6, y0, sl, climb=True), W(xf + 2.0 if k == n_up - 1 else xf + 2.0, y1, sl, climb=True)]
    safe = run_in + over + [W(4.0, Hr.h, sl),
                     W(hx1 - 1.0, Hr.h, sl), W(B.x0 + 16.0, B.h, sl), W(gx + 1.0, B.h, sl)]
    # (the run-off from the hall carries ~15 m: a landing waypoint nearer than that makes the bot
    # brake and steer back to it, which charged the way over ~0.7 s it doesn't cost)
    m.routes = {"_meta": {"auto_up": True, "pieces": [SP.plan_json(dict(p, k=0))]}, "r1": fast, "r_safe": safe}
    m.save()
    print(f"  {variant}: plan saving {p['t_save']:.2f}s, lead {p['lead']:.1f} m, shaft {p['shaft_len']:.1f} m, "
          f"Still from x={lu[0]:.1f}, plate {p['morphs'][0]['size']}")
    return p


if __name__ == "__main__":
    cap = "zone" if "--zone" in sys.argv else "--nocap" not in sys.argv
    for v in [a for a in sys.argv[1:] if not a.startswith("--")] or ["drop", "ramp"]:
        build(v, cap)
