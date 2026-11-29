"""Hand-composed gear cities (docs/GEAR_BEATS.md, "Composed cities"): each chains 3-6 kinds' PROVEN
fixture maps (the very maps the route bot proved each kind on: gen_*_fixture.py, jaws_fixture_map.py,
sump_map.py, gen_shutters_fx.py, gen_reach_lift_fixture.py) into one race line. Every fixture is
turned to run along -z, stood on one street, and joined to the next by a connector: off its goal
roof's far lip, over a 5 m street, a 2 m drop onto the next fixture's run-in roof. Each fixture
keeps its whole run-in (so the arrival speed and gear are its fixture's), its safe way round and
its morphs (ids prefixed per piece).

    python3 -I tools/procgen/composed.py [easy medium hard]
    -> data/maps/gear_city_<name>.json, tests/gear_city_<name>_routes.json

Routes: r1 (every piece's fast line), r_safe (every piece's safe line), r1_no<k> (r1 with only
piece k run its safe way: r1_no<k> - r1 is piece k's saving). Piece k's fast waypoints carry
{piece: "k"} for the hold control (PIECE=k). Run-in waypoints before a piece are flagged with the
fixture's arrival gear, as its own run-in reached it. Measured by tools/procgen/measure_composed.py.

World rules kept: no text (stencils off), black windows only, no railings, every block that stood
on a fixture's street stands on the city's street (extended down), the rest are the fixtures' own
hinged / corbelled / housed parts; nothing off the route is reachable (the void between fixtures
is the kill plane)."""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]

GAP = 5.0          # the street between one fixture's goal roof and the next one's run-in roof
DROP = 2.0         # ... and the drop down onto it
DEEP = 30.0        # the street under the kill plane

# A component: map / routes files, the fast and safe route keys, the turn (deg) that makes its
# travel run along -z, the kind, the variant, the shift moment and the shift, as the route asks it.
FX = {
    "shutters_beat": dict(map="tests/fixtures/shutters_fx_beat.json", routes="tests/fixtures/shutters_fx_beat_routes.json",
                          fast="fast", safe="safe", turn=0, kind="shutters", variant="beat", moment="mid-air (chained)",
                          shift="R>D>R>D in the air, last hop held", arrival=2, active=1),
    "shutters_cascade": dict(map="tests/fixtures/shutters_fx_cascade.json", routes="tests/fixtures/shutters_fx_cascade_routes.json",
                             fast="fast", safe="safe", turn=0, kind="shutters", variant="cascade", moment="mid-air (chained)",
                             shift="R>D>R>D>R, every hop in the air", arrival=2, active=2),
    "points_slide": dict(map="data/maps/points_fx_slide.json", routes="tests/points_fx_slide_routes.json", fast="fast", safe="safe",
                         turn=90, kind="points", variant="slide", moment="pre-jump (run-up, indoors)", shift="up D>R"),
    "points_drop": dict(map="data/maps/points_fx_drop.json", routes="tests/points_fx_drop_routes.json", fast="fast", safe="safe",
                        turn=90, kind="points", variant="drop", moment="pre-jump (run-up, indoors)", shift="up D>R"),
    "jaws_hang": dict(map="data/maps/jaws_fx_hang.json", routes="tests/jaws_fx_hang_routes.json", fast="fast", safe="safe",
                      turn=90, kind="jaws", variant="hang", moment="pre-jump (run-up)", shift="up D>R"),
    "jaws_bascule": dict(map="data/maps/jaws_fx_bascule.json", routes="tests/jaws_fx_bascule_routes.json", fast="fast", safe="safe",
                         turn=90, kind="jaws", variant="bascule", moment="pre-jump (run-up)", shift="up D>R"),
    "reach": dict(map="data/maps/kind_reach_fx.json", routes="tests/kind_reach_fx_routes.json", fast="fast", safe="safe",
                  turn=90, kind="reach", variant="slide", moment="pre-jump (run-up)", shift="down R>D"),
    "lift": dict(map="data/maps/kind_lift_fx.json", routes="tests/kind_lift_fx_routes.json", fast="fast", safe="safe",
                 turn=90, kind="lift", variant="tilt", moment="run-up, onto the ramp", shift="down R>D"),
    "flip_ramp": dict(map="data/maps/kind_flip_ramp.json", routes="tests/kind_flip_ramp_routes.json", fast="fast", safe="safe",
                      turn=0, kind="flip", variant="ramp", moment="run-up, onto a wall-run", shift="down R>D"),
    "sump_drop": dict(map="data/maps/sump_drop_zone.json", routes="tests/sump_drop_zone_routes.json", fast="r1", safe="r_safe",
                      turn=90, kind="sump", variant="drop", moment="run-up, then on the floor", shift="down R>S, then up S>D"),
    "fulcrum_seesaw": dict(map="data/maps/fulcrum_seesaw.json", routes="tests/fulcrum_seesaw_routes.json", fast="fast", safe="safe",
                           turn=90, kind="fulcrum", variant="seesaw", moment="on-surface (standing on the beam)", shift="arrive D, up D>R on the beam", arrival=1, active=2),
    "fulcrum_gantry": dict(map="data/maps/fulcrum_gantry.json", routes="tests/fulcrum_gantry_routes.json", fast="fast", safe="safe",
                           turn=90, kind="fulcrum", variant="gantry", moment="on-surface (standing on the beam)", shift="arrive D, up D>R on the beam", arrival=1, active=2),
    "piston_column": dict(map="data/maps/gear_piston_column.json", routes="tests/gear_piston_column_routes.json", fast="fast", safe="safe",
                          turn=0, kind="piston", variant="column", moment="mid-air (mid-drop)", shift="down R>D in the air", arrival=2, active=1),
    # (kind-mod/sump-piston) the Piston with its module's way round: two climbs up into B, the
    # street, pad and fast line unchanged (tools/gen_piston_fixture.py --climbs 2). Alone, from
    # rest: column -1.29 s, rail -1.29 s; hold +1.74 / +1.67 s; sloppy 8/8.
    "piston_column_c2": dict(map="data/maps/gear_piston_column_c2.json", routes="tests/gear_piston_column_c2_routes.json",
                             fast="fast", safe="safe", turn=0, kind="piston", variant="column", moment="mid-air (mid-drop)",
                             shift="down R>D in the air", arrival=2, active=1),
    "piston_rail_c2": dict(map="data/maps/gear_piston_rail_c2.json", routes="tests/gear_piston_rail_c2_routes.json",
                           fast="fast", safe="safe", turn=0, kind="piston", variant="rail", moment="mid-air (mid-drop)",
                           shift="down R>D in the air", arrival=2, active=1),
}

CITIES = {
    # easy-ish: three kinds, three moments (indoors run-up, mid-air chain, street run-up)
    "easy": dict(title="Gear City: Points", parts=["points_slide", "shutters_beat", "jaws_hang"]),
    # medium: four kinds, every direction (down on the run-up, on the beam, onto a wall, to Still)
    "medium": dict(title="Gear City: Fulcrum", parts=["reach", "fulcrum_seesaw", "flip_ramp", "sump_drop"]),
    # hard: six kinds, the Lift and the Piston among them
    "hard": dict(title="Gear City: Piston", parts=["lift", "shutters_cascade", "points_drop", "piston_column",
                                                  "fulcrum_gantry", "jaws_bascule"]),
}

SOLID = ("block", "cyl", "extrude", "sweep", "loft")


class Xf:
    """Turn by `turn` degrees about +y (Godot's yaw: +x -> -z at 90), then move by d."""

    def __init__(self, turn, d=(0.0, 0.0, 0.0)):
        self.turn, self.d = turn, list(d)
        a = math.radians(turn)
        self.c, self.s = round(math.cos(a), 9), round(math.sin(a), 9)

    def rot(self, x, z):
        return x * self.c + z * self.s, -x * self.s + z * self.c

    def p(self, v):
        x, z = self.rot(v[0], v[2])
        return [round(x + self.d[0], 4), round(v[1] + self.d[1], 4), round(z + self.d[2], 4)]

    def quarter(self):
        return round(self.turn) % 180 == 90


def _bottom(p):
    if p["kind"] == "block":
        return p["pos"][1] - p["size"][1] / 2
    if p["kind"] == "cyl" and not any(p.get("rot", [0, 0, 0])[i] for i in (0, 2)):
        return p["pos"][1] - p["height"] / 2
    return None


def _top_box(p):
    """A block's world box (x0, y0, z0, x1, y1, z1), unturned blocks only."""
    if p["kind"] != "block" or any(p.get("rot", [0, 0, 0])):
        return None
    (x, y, z), (sx, sy, sz) = p["pos"], p["size"]
    return (x - sx / 2, y - sy / 2, z - sz / 2, x + sx / 2, y + sy / 2, z + sz / 2)


def turned(m, xf):
    """Every piece and morph of fixture map m under xf (a quarter turn swaps an unturned box's x and
    z sizes; anything already turned, and every panel, lamp and morph, gets the yaw added)."""
    out = []
    for p in m["pieces"]:
        q = json.loads(json.dumps(p))
        q["pos"] = xf.p(p["pos"])
        rot = list(p.get("rot") or [0, 0, 0])
        if xf.turn:
            if q["kind"] in ("block", "trigger") and not any(rot) and xf.quarter() and len(q.get("size", [])) == 3:
                q["size"] = [q["size"][2], q["size"][1], q["size"][0]]
            elif "rot" in q or q["kind"] in ("windows", "lamp", "deco", "cyl"):
                q["rot"] = [rot[0], round(rot[1] + xf.turn, 4), rot[2]]
        out.append(q)
    morphs = []
    for mo in m.get("gear_config", {}).get("morphs", []):
        q = json.loads(json.dumps(mo))
        for g, pz in q["poses"].items():
            r = list(pz.get("rot") or [0, 0, 0])
            pz["pos"] = xf.p(pz["pos"])
            pz["rot"] = [r[0], round(r[1] + xf.turn, 4), r[2]]
        morphs.append(q)
    zones = []
    for zb in m.get("gear_config", {}).get("flow_band_cap_zones", []):
        a, b = xf.p(zb[0:3]), xf.p(zb[3:6])
        zones.append([min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2]), max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2])])
    return out, morphs, zones


def roof_under(pieces, pt, slack=0.6):
    """The unturned block whose top is at pt's height and whose footprint holds pt."""
    best = None
    for p in pieces:
        b = _top_box(p)
        if b and b[0] - 0.01 <= pt[0] <= b[3] + 0.01 and b[2] - 0.01 <= pt[2] <= b[5] + 0.01 and abs(b[4] - pt[1]) <= slack:
            if best is None or b[4] > best[4]:
                best = b
    return best


def load(name):
    spec = FX[name]
    m = json.loads((ROOT / spec["map"]).read_text())
    r = json.loads((ROOT / spec["routes"]).read_text())
    return spec, m, r


def wps_of(route, xf, tag=None, arrival=None):
    """A fixture route under xf. tag: piece-tagged waypoints get {piece: tag}; arrival: the run-in
    (every unflagged waypoint before the first tagged one) is flagged with the arrival gear."""
    out, seen = [], False
    for w in route:
        f = dict(w[3]) if len(w) > 3 else {}
        if "piece" in f:
            seen = True
            if tag is None:
                del f["piece"]
            else:
                f["piece"] = tag
        elif not seen and arrival is not None and "gear" not in f:
            f["gear"] = arrival
        out.append(xf.p(w[:3]) + [f])
    return out


def compose(cname, parts_in=None):
    """parts_in: parts already turned and placed (strips.assemble's: strip_fx.py), built as they are."""
    city = CITIES[cname]
    parts = []
    at = None            # (x, y, z) the previous goal roof's far lip, on its line
    for k, name in enumerate([] if parts_in is not None else city["parts"]):
        spec, m, r = load(name)
        meta = r.get("_meta", {})
        mp = (meta.get("pieces") or [{}])[0]
        arrival = mp.get("arrival", spec.get("arrival", meta.get("arrival")))
        fast0, safe0 = r[spec["fast"]], r[spec["safe"]]
        xf = Xf(spec["turn"])
        pcs, _, _ = turned(m, xf)
        sp = xf.p(m["spawn"]["pos"])
        A = roof_under(pcs, [sp[0], sp[1] - 0.05, sp[2]])
        goal = xf.p(fast0[-1][:3])
        B = roof_under(pcs, goal)
        if A is None or B is None:
            raise SystemExit(f"{name}: no run-in / goal roof found")
        if at is None:
            d = (0.0, 0.0, 0.0)
        else:
            # the run-in roof's near edge GAP past the last lip, DROP under it, the spawn on its line
            d = (at[0] - sp[0], at[1] - DROP - A[4], at[2] - GAP - A[5])
        xf = Xf(spec["turn"], d)
        pcs, morphs, zones = turned(m, xf)
        sp = xf.p(m["spawn"]["pos"])
        A = roof_under(pcs, [sp[0], sp[1] - 0.05, sp[2]])
        goal = xf.p(fast0[-1][:3])
        B = roof_under(pcs, goal)
        lo = min(_top_box(p)[2] for p in pcs if _top_box(p))
        hi = max(_top_box(p)[5] for p in pcs if _top_box(p))
        parts.append(dict(name=name, spec=spec, m=m, r=r, xf=xf, pcs=pcs, morphs=morphs, zones=zones, A=A, B=B,
                          spawn=sp, goal=goal, kill=m.get("kill_y", -22.0) + d[1], arrival=arrival, mp=mp,
                          fast=wps_of(fast0, xf, str(k), arrival), safe=wps_of(safe0, xf, None, None),
                          z_lo=lo, z_hi=hi))
        if B[2] > lo + 0.05:
            print(f"  note {name}: geometry runs {B[2] - lo:.1f} m past the goal roof's far edge")
        at = (goal[0], B[4], B[2])
    if parts_in is not None:
        parts = parts_in
    # protrusions: a fixture's geometry past its goal roof must clear the next one's
    for a, b in zip(parts, parts[1:]):
        if a["z_lo"] < b["z_hi"] - 0.05:
            raise SystemExit(f"{a['name']} reaches {a['z_lo']:.1f}, {b['name']} starts {b['z_hi']:.1f}: overlap")
    kill = min(p["kill"] for p in parts)
    street = kill - DEEP
    pieces, morphs, zones = [], [], []
    nid = 1
    for k, P in enumerate(parts):
        for q in P["pcs"]:
            if q["kind"] == "trigger" and ((q["trigger"] == "start" and k > 0) or (q["trigger"] == "goal" and k < len(parts) - 1)):
                continue
            q = dict(q)
            if k < len(parts) - 1 and q["kind"] in ("cyl", "lamp") and math.dist((q["pos"][0], q["pos"][2]), (P["goal"][0], P["goal"][2])) < 2.5:
                q["pos"] = [q["pos"][0] + 4.0, q["pos"][1], q["pos"][2]]     # a goal post: off the line, the race goes on
            b = _bottom(q)
            if b is not None and b <= P["kill"] + 0.01:      # it stood on its fixture's street: on the city's now
                top = (q["pos"][1] + q["size"][1] / 2) if q["kind"] == "block" else q["pos"][1] + q["height"] / 2
                if q["kind"] == "block":
                    q["size"] = [q["size"][0], round(top - street, 4), q["size"][2]]
                    q["pos"] = [q["pos"][0], round((top + street) / 2, 4), q["pos"][2]]
                else:
                    q["height"] = round(top - street, 4)
                    q["pos"] = [q["pos"][0], round((top + street) / 2, 4), q["pos"][2]]
            q["id"] = f"p{nid}"
            nid += 1
            pieces.append(q)
        for mo in P["morphs"]:
            morphs.append(dict(mo, id=f"c{k}_{mo['id']}"))
        zones += P["zones"]
    # nothing floats: a fixture lamp that touches no block (some hang 2.5 m over a roof's edge) is
    # set down on the roof under it, or dropped if there is none
    boxes = [b for b in (_top_box(p) for p in pieces) if b]

    def touches(pos, r=0.45):
        return any(b[0] - r <= pos[0] <= b[3] + r and b[1] - r <= pos[1] <= b[4] + r and b[2] - r <= pos[2] <= b[5] + r for b in boxes)
    kept = []
    for q in pieces:
        if q["kind"] == "lamp" and not touches(q["pos"]):
            under = [b for b in boxes if b[0] <= q["pos"][0] <= b[3] and b[2] <= q["pos"][2] <= b[5] and b[4] <= q["pos"][1]]
            if not under:
                continue
            q["pos"] = [q["pos"][0], round(max(b[4] for b in under) + 0.05, 4), q["pos"][2]]
        kept.append(q)
    pieces = kept
    # connectors: the street between goal roof k and run-in roof k+1 is empty air (GAP m, DROP m
    # down): nothing to build but a lamp on the lip, so the jump reads in the dark
    for a in parts[:-1]:
        pieces.append({"id": f"p{nid}", "kind": "lamp", "pos": [a["goal"][0] + 3.0, a["B"][4] + 0.05, a["B"][2] + 0.4],
                       "size": [2.4, 0.08, 0.5], "color": [1.0, 0.9, 0.76], "light": 1.6, "rot": [0, 0, 0]})
        nid += 1
    # routes
    def lip_wps(a, b, last):
        """From route `last`'s end on a's goal roof, off its far lip, onto b's run-in roof."""
        x = last[0]
        y_b, z_lip = a["B"][4], a["B"][2]
        return [[x, y_b, round(z_lip + 0.6, 3), {"jump": True}], [b["spawn"][0], b["A"][4], round(b["A"][5] - 4.0, 3), {}]]

    def chain(choose):
        out = []
        for k, P in enumerate(parts):
            seg = choose(k, P)
            if k > 0:
                seg = seg[1:] if math.dist(seg[0][:3], out[-1][:3]) < 6.0 else seg
            out += seg
            if k < len(parts) - 1:
                out += lip_wps(P, parts[k + 1], out[-1])
        return out
    routes = {"_meta": {"auto_up": True, "source": "composed.py", "city": cname,
                        "pieces": [{"k": k, "kind": P["spec"]["kind"], "variant": P["spec"]["variant"],
                                    "fixture": P["name"], "moment": P["spec"]["moment"], "shift": P["spec"]["shift"],
                                    "arrival": P["arrival"], "active": P["mp"].get("active", P["spec"].get("active"))} for k, P in enumerate(parts)]}}
    routes["r1"] = chain(lambda k, P: P["fast"])
    routes["r_safe"] = chain(lambda k, P: P["safe"])
    for j in range(len(parts)):
        routes[f"r1_no{j}"] = chain(lambda k, P, j=j: P["safe"] if k == j else P["fast"])
    # the map
    first = parts[0]
    xs = [v for p in pieces if p["kind"] == "block" for v in (p["pos"][0] - p["size"][0] / 2, p["pos"][0] + p["size"][0] / 2)]
    zs = [v for p in pieces if p["kind"] == "block" for v in (p["pos"][2] - p["size"][2] / 2, p["pos"][2] + p["size"][2] / 2)]
    top = max(p["pos"][1] + p["size"][1] / 2 for p in pieces if p["kind"] == "block")
    m0 = first["m"]
    atmos = dict(m0["atmos"], fog_floor=kill - 2.0)
    out = {"name": f"gear_city_{cname}", "look": "city", "story": "", "stencils": False, "gear_rules": "city+midmove",
           "gear_config": {"morphs": morphs, "chain_flow": 0.0}, "kill_y": kill, "merge_solids": False,
           "atmos": atmos, "concrete": dict(m0.get("concrete", {}), abyss=[kill - 2.0, 38.0]),
           "backdrop": dict(m0["backdrop"], rect=[min(xs) - 10, min(zs) - 10, max(xs) + 10, max(zs) + 10],
                            root_y=street - 60.0, near_lo=kill - 14.0, near_hi=top + 8.0, margin=560.0, clear=30.0,
                            haze_floor=kill - 2.0, abyss=[kill - 2.0, 38.0]),
           "spawn": {"pos": first["spawn"], "yaw": round(first["m"]["spawn"].get("yaw", 0.0) + first["xf"].turn, 4)},
           "pieces": pieces, "next_id": nid}
    if zones:
        out["gear_config"]["flow_band_cap_zones"] = zones
    (ROOT / "data/maps" / f"gear_city_{cname}.json").write_text(json.dumps(out, indent=1))
    (ROOT / "tests" / f"gear_city_{cname}_routes.json").write_text(json.dumps(routes, indent=1))
    span = parts[0]["z_hi"] - parts[-1]["z_lo"]
    print(f"wrote gear_city_{cname}: {len(parts)} pieces ({', '.join(p['name'] for p in parts)}), {len(pieces)} map pieces, "
          f"{len(morphs)} morphs, {span:.0f} m long, kill {kill:.1f}, r1 {len(routes['r1'])} wps")
    return out, routes


if __name__ == "__main__":
    for c in sys.argv[1:] or list(CITIES):
        compose(c)
