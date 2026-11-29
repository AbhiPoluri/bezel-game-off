"""Gear Beats fixture STRIPS in generated cities (docs/GEAR_BEATS.md, "PLAN: the generator makes
it"). A strip is composed.py's chain of bot-proven fixture maps (each turned to run -z, its whole
run-in flagged with its arrival gear, 5 m gap + 2 m drop connectors), placed by the generator as a
module (modules.py) between two ordinary city lots:

    E (entry lot, the city lands on it and runs up) -> connector -> fixture 1 -> connector -> ...
    fixture n -> connector -> X (exit lot, the city goes on from its far end)

The planner sees E, a LOW proxy catwalk (it takes the drops and climbs onto X) and X; the fixture
body is a hole in the lot layout (the module's footprint, a "void" lot, plus its alleys).
city_build emits the turned fixture blocks, morphs and cap zones in place of the proxy and splices
the fixture routes into every route through the strip: r1 takes every fixture's fast line, r_safe
and the alternatives the safe lines, r1_no<k> the safe line on piece k only. Fast waypoints keep
their {piece: k} tags (k numbered over the whole city) for the hold control.

Local strip coordinates are composed.py's: travel along -z, the first fixture as it is turned
(its spawn on its run-in roof). The module frame: a = zE - z (zE: E's lip, A1's far end + GAP), l = x
(the placer mirrors l to match the turn: see world_xf)."""
import math

import composed as K

E_DEPTH = 30.0      # m of entry lot before the first connector (the city's run-up onto the strip)
X_DEPTH = 34.0      # m of exit lot after the last connector
LOT_HALF = 10.0     # half width of E and X round the line


# Varied connectors (owner 2026-11-19, of 8139: the pieces are "really easy to notice once you play
# once"; every strip was entered and left the same way: a 5 m gap, a 2 m drop, a 30 m lot). With
# SEED set (city_build sets the city's seed when GB_STRIP_VARY is on), each connector takes its own
# gap and drop from CONNECTORS (each within 0.8 of a 9 m/s running jump's reach: a fixture's goal
# roof can be left slowly) and the entry and exit lots their own depth. SEED None: the old fixed
# ones (every map built before stays as it was).
SEED = None
CONNECTORS = [(3.5, 0.0), (4.0, 0.0), (4.0, 1.0), (4.5, 1.0), (5.0, 2.0), (5.5, 2.0), (5.0, 3.0), (6.0, 3.5)]


def connectors(names, n):
    """(gap, drop) for each of the n connectors of the strip `names` (entry, links, exit), and the
    entry and exit lot depths."""
    if SEED is None:
        # (STRIP_E_DEPTH: strip_fx's lead-in, so a fixture is proved at a city runner's speed and
        # flow, not from rest: a short run-in from rest arrives slow)
        import os
        return [(K.GAP, K.DROP)] * n, float(os.environ.get("STRIP_E_DEPTH", E_DEPTH)), X_DEPTH
    import random
    rng = random.Random(f"strip:{SEED}:{'+'.join(names)}")
    out, last = [], None
    for _ in range(n):
        c = rng.choice([c for c in CONNECTORS if c != last])
        out.append(c)
        last = c
    # (entry and exit lots short as a city roof: 2026-11-20, the flat run-ups gave the pieces away)
    return out, round(rng.uniform(14.0, 26.0), 1), round(rng.uniform(18.0, 30.0), 1)


REJOIN = 6.0        # m on past a safe line's end where it crosses back to the fast line's end


RUNIN_KEEP = 50.0   # m of each fixture's run-in roof kept before its lip (the fixtures start from rest;
                    # a city delivers 13-15 m/s): the bot measure says whether it holds
# Short run-ins (owner 2026-11-20, of 8148: the pieces still "dont blend in if we can reduce the
# wierd flat run ups into the sections i think it would fix it"): 50 m of bare run-in roof after a
# 30 m entry lot read as a set piece's runway. With SEED set each strip keeps its own RUNIN_SHORT
# m (a city runner arrives at run speed; strip_fx proves each fixture from rest with STRIP_KEEP).
RUNIN_SHORT = (16.0, 24.0)
# fixtures a short run-in breaks even at city speed (strip_fx, 90 m lead-in, keep 16: sump_drop's
# safe line misses its goal; it passes at 50)
MIN_KEEP = {"sump_drop": RUNIN_KEEP}


def run_in(names):
    """m of run-in kept before each fixture's lip in the strip `names`."""
    import os
    if os.environ.get("STRIP_KEEP"):
        return float(os.environ["STRIP_KEEP"])
    if SEED is None:
        return RUNIN_KEEP
    import random
    return round(random.Random(f"runin:{SEED}:{'+'.join(names)}").uniform(*RUNIN_SHORT), 1)


def _span(q):
    """A piece's footprint (x0, z0, x1, z1) as far as a trim needs it, or None."""
    if q["kind"] == "block" and len(q.get("size", [])) == 3 and not any((q.get("rot") or [0, 0, 0])[i] for i in (0, 2)):
        yaw = round((q.get("rot") or [0, 0, 0])[1]) % 180
        sx, sz = (q["size"][0], q["size"][2]) if yaw == 0 else (q["size"][2], q["size"][0])
        return (q["pos"][0] - sx / 2, q["pos"][2] - sz / 2, q["pos"][0] + sx / 2, q["pos"][2] + sz / 2)
    if q["kind"] == "windows":
        yaw = round((q.get("rot") or [0, 0, 0])[1]) % 180
        L = q["size"][0]
        if yaw == 90:
            return (q["pos"][0], q["pos"][2] - L / 2, q["pos"][0], q["pos"][2] + L / 2)
        return (q["pos"][0] - L / 2, q["pos"][2], q["pos"][0] + L / 2, q["pos"][2])
    return (q["pos"][0], q["pos"][2], q["pos"][0], q["pos"][2])


def trim(pcs, A, keep, side=False):
    """A fixture's run-in roof A cut to `keep` m before its lip (its far end, +z, goes): what stood
    wholly on or in the cut part goes, what straddles it is cut at it. -> (pieces, A, z_cut).
    side: the cut taken across the whole fixture, not only over A's width (see assemble)."""
    z_cut = A[2] + keep
    if A[5] <= z_cut + 0.5:
        return pcs, A, None
    out = []
    for q in pcs:
        sp = _span(q)
        inside = side or (sp[0] >= A[0] - 1.5 and sp[2] <= A[3] + 1.5)
        if not inside or sp[3] <= z_cut + 0.01:
            out.append(q)
            continue
        if sp[1] >= z_cut - 0.01:
            continue                            # wholly on the cut part
        q = json_copy(q)
        if q["kind"] == "block":
            yaw = round((q.get("rot") or [0, 0, 0])[1]) % 180
            iz = 2 if yaw == 0 else 0
            nz0, nz1 = sp[1], z_cut
            q["size"][iz] = round(nz1 - nz0, 4)
            q["pos"][2] = round((nz0 + nz1) / 2, 4)
        elif q["kind"] == "windows" and round((q.get("rot") or [0, 0, 0])[1]) % 180 == 90:
            nz0, nz1 = sp[1], z_cut - 1.0
            if nz1 - nz0 < 4.0:
                continue
            q["size"][0] = round(nz1 - nz0, 4)
            q["pos"][2] = round((nz0 + nz1) / 2, 4)
        else:
            continue
        out.append(q)
    return out, (A[0], A[1], A[2], A[3], A[4], z_cut), z_cut


def json_copy(q):
    import json
    return json.loads(json.dumps(q))


def _cut_wps(wps, z_cut):
    """A route with its waypoints on the cut part of the run-in dropped (z past the cut)."""
    if z_cut is None:
        return wps
    cut = [w for w in wps if w[2] > z_cut - 2.0]
    kept = [w for w in wps if w[2] <= z_cut - 2.0]
    if cut:
        # the last waypoint cut (the nearest the lip) comes forward to the new run-in's start, its
        # gear and line kept: 8103's Fulcrum safe line held Drift to 50 m out, then swung over
        last = cut[-1]
        kept = [[last[0], last[1], round(z_cut - 3.0, 4), dict(last[3])]] + kept
    return kept


def _on(pcs, pt, top):
    b = K.roof_under(pcs, pt, 0.3)
    return b is not None and abs(b[4] - top) <= 0.3 and b[0] + 0.8 <= pt[0] <= b[3] - 0.8 and b[2] + 0.8 <= pt[2] <= b[5] - 0.8


def _drops(wps, pcs):
    """A safe line's drops (>= 3 m down) as a city runner takes them. The fixtures were proved from
    rest; a strip delivers 13-15 m/s (auto_up in gear 2), and the bot went off each drop with the
    sideways speed of its approach: fulcrum_seesaw's swing onto the alley lip left it drifting 3.6 m
    across the 7 m alley in the fall (off its far side, fell), piston_column_c2's diagonal off the
    wing's side landed 10 m out, past the 6 m deck (fell; strip_fx, 8113 / 8114 / 8120). Waypoints
    only (the geometry and the fast line are untouched):
      - a straight-ahead drop (landing at the lip's lateral): the approach waypoint before the lip
        comes onto the lip's lateral, if the roof it stands on holds it there;
      - a side drop (landing offset sideways from the lip): the landing waypoint moves half way
        along the floor to the next waypoint, so the bot leaves the edge at a shallow angle."""
    w = [list(x[:3]) + [dict(x[3])] for x in wps]
    for i in range(1, len(w) - 1):
        a, l, n = w[i - 1], w[i], w[i + 1]
        if n[1] > l[1] - 3.0:
            continue
        if abs(n[0] - l[0]) <= 0.5:
            if abs(a[0] - l[0]) > 0.5 and abs(a[1] - l[1]) < 0.3 and _on(pcs, [l[0], a[1], a[2]], a[1]):
                w[i - 1] = [l[0], a[1], a[2], a[3]]
        elif i + 2 < len(w):
            f = w[i + 2]
            if abs(f[1] - n[1]) < 0.3 and abs(f[0] - n[0]) < 0.5 and not f[3].get("climb"):
                m = [n[0], n[1], round((n[2] + f[2]) / 2, 4)]
                if _on(pcs, m, n[1]):
                    w[i + 1] = m + [n[3]]
    return w


def assemble(names, keep=None, vary=True, side=False):
    """The fixtures `names` chained as composed.compose does, in local coordinates. -> dict with
    parts (each: name, spec, A, B, spawn, goal, fast, safe, kill, arrival, mp), pieces (map pieces,
    ids unset, street blocks not yet extended), morphs (ids unprefixed), zones, E / X lot boxes
    (x0, z0, x1, z1, top) and the footprint (x0, z0, x1, z1).
    side: the run-in trims cut across the whole fixture (a retry, only where the strip overlapped
    without it: every strip that assembled before assembles as it did)."""
    if keep is None:
        keep = run_in(list(names))
    parts = []
    at = None
    conns, e_depth, x_depth = connectors(list(names), len(names) + 1) if vary else ([(K.GAP, K.DROP)] * (len(names) + 1), E_DEPTH, X_DEPTH)
    for k, name in enumerate(names):
        spec, m, r = K.load(name)
        meta = r.get("_meta", {})
        mp = (meta.get("pieces") or [{}])[0]
        arrival = mp.get("arrival", spec.get("arrival", meta.get("arrival")))
        fast0, safe0 = r[spec["fast"]], r[spec["safe"]]
        xf = K.Xf(spec["turn"])
        pcs, _, _ = K.turned(m, xf)
        sp = xf.p(m["spawn"]["pos"])
        A = K.roof_under(pcs, [sp[0], sp[1] - 0.05, sp[2]])
        if keep:
            # (keep enough run-in for any waypoint off the spawn's line: a safe line that swings
            # 15 m sideways on its run-in needs the room, 8103's Fulcrum fell off its low deck)
            off = [w[2] - A[2] for w in K.wps_of(fast0, xf) + K.wps_of(safe0, xf)
                   if A[0] <= w[0] <= A[3] and A[2] <= w[2] <= A[5] and abs(w[1] - A[4]) < 0.6 and abs(w[0] - sp[0]) > 1.0]
            keep_k = max(keep, MIN_KEEP.get(name, 0.0), max(off, default=0.0) + 15.0)
        else:
            keep_k = keep
        A_t = trim(pcs, A, keep_k, side)[1] if keep else A
        gap_k, drop_k = conns[k]
        d = (0.0, 0.0, 0.0) if at is None else (at[0] - sp[0], at[1] - drop_k - A_t[4], at[2] - gap_k - A_t[5])
        xf = K.Xf(spec["turn"], d)
        pcs, morphs, zones = K.turned(m, xf)
        sp = xf.p(m["spawn"]["pos"])
        A = K.roof_under(pcs, [sp[0], sp[1] - 0.05, sp[2]])
        z_cut = None
        if keep:
            pcs, A, z_cut = trim(pcs, A, keep_k, side)
            if z_cut is not None:
                sp = [sp[0], sp[1], round(z_cut - 3.0, 4)]
        goal = xf.p(fast0[-1][:3])
        B = K.roof_under(pcs, goal)
        if A is None or B is None:
            raise ValueError(f"{name}: no run-in / goal roof")
        boxes = [b for b in (K._top_box(p) for p in pcs) if b]
        parts.append(dict(name=name, spec=spec, m=m, xf=xf, pcs=pcs, morphs=morphs, zones=zones, A=A, B=B, spawn=sp,
                          goal=goal, kill=m.get("kill_y", -22.0) + d[1], arrival=arrival, mp=mp,
                          fast=_cut_wps(K.wps_of(fast0, xf, "?", arrival), z_cut), safe=_drops(_cut_wps(K.wps_of(safe0, xf, None, None), z_cut), pcs),
                          z_lo=min(b[2] for b in boxes), z_hi=max(b[5] for b in boxes),
                          x_lo=min(b[0] for b in boxes), x_hi=max(b[3] for b in boxes)))
        at = (goal[0], B[4], B[2])
    for a, b in zip(parts, parts[1:]):
        if a["z_lo"] < b["z_hi"] - 0.05:
            if vary and SEED is not None:
                return assemble(names, keep, vary=False, side=side)     # (a short connector: the fixed ones)
            if keep and not side:
                # The Piston fixtures' low side deck (x 12.5..24.5, 8-12 m under the run-in, the safe
                # line's landing at z 12) runs 55 m back past the lip, beside the run-in, so the trim
                # (over A's width) left it whole: it reached 30-40 m back under the fixture before
                # (26 of 100 seeds of 8200-8299 stopped here). Cut it with the run-in and try again.
                return assemble(names, keep, vary=SEED is not None, side=True)
            raise ValueError(f"{a['name']} overlaps {b['name']}")
    p0, pn = parts[0], parts[-1]
    zE = p0["A"][5] + conns[0][0]
    sx = p0["spawn"][0]
    E = (sx - LOT_HALF, zE, sx + LOT_HALF, zE + e_depth, p0["A"][4] + conns[0][1])
    gx = pn["goal"][0]
    zX = pn["B"][2] - conns[-1][0]
    X = (min(gx, sx) - LOT_HALF, zX - x_depth, max(gx, sx) + LOT_HALF, zX, pn["B"][4] - conns[-1][1])
    foot = (min(P["x_lo"] for P in parts), min(P["z_lo"] for P in parts),
            max(P["x_hi"] for P in parts), max(P["z_hi"] for P in parts))
    return dict(names=list(names), parts=parts, E=E, X=X, zE=zE, foot=foot, sx=sx)


def spec(name, names):
    """A modules.Spec for the strip of fixtures `names` (name "strip:a+b"): lots E, V (the fixture
    body: a void, no lot is made for it), X; one sub per strip (its pieces are the fixtures')."""
    import modules as M
    S = assemble(names)
    zE = S["zE"]
    A_ = lambda z: zE - z                                   # local z -> along
    ex0, ez0, ex1, ez1, eh = S["E"]
    xx0, xz0, xx1, xz1, xh = S["X"]
    fx0, fz0, fx1, fz1 = S["foot"]
    lots = [("E", A_(ez1), A_(ez0), ex0, ex1, 0.0, "building"),
            ("V", A_(fz1), A_(fz0), fx0, fx1, 0.0, "void"),
            ("X", A_(xz1), A_(xz0), xx0, xx1, round(xh - eh, 2), "building")]
    proxy = (0.5, A_(xz1) - 0.5, S["sx"] - 1.2, S["sx"] + 1.2)       # (to X's near edge)
    sp = M.Spec(name, "+".join(P["spec"]["kind"] for P in S["parts"]), lots, proxy, entry="E", exit="X",
                slow=[], margin_lat=10.0)
    sp.strip = S
    sp.subs[0]["strip"] = True
    sp.subs[0]["kinds"] = [P["spec"]["kind"] for P in S["parts"]]
    return sp


def mirror_for(n):
    """The module mirror a strip running along world n must use: its local +x (the fixture's
    lateral) is world (-nz, nx), the Frame's lateral is world z (travel along x) or x (along z)."""
    nx, nz = n
    sign = nx if nx else -nz
    return sign < 0


def turn_for(n):
    """composed.Xf's turn (deg) taking local -z to world n."""
    nx, nz = n
    return round(math.degrees(math.atan2(-nx, -nz)), 6)


def world_xf(m, base_h):
    """The Xf placing module m's strip in the world: local (x, y, z) -> world, the E lot at its
    settled height (base_h: E's roof)."""
    S = m.spec.strip
    a_o, l_o = m.a_org + S["zE"], m.l_org          # local (0, 0): a = zE, l = 0
    ox, oz = m.F.xz(a_o, l_o)
    return K.Xf(turn_for(m.F.n), (ox, base_h - S["E"][4], oz))


def emit(m, base_h, street, k0):
    """Module m's strip in the world: -> (map pieces, morphs, zones, routes {fast, safe} per part,
    entry wps, exit wps, piece metas). k0: the city's piece number of its first fixture. street:
    the city's street height (blocks that stood on a fixture's street stand on it)."""
    S = m.spec.strip
    xf0 = world_xf(m, base_h)
    W = lambda v: xf0.p(v)
    pieces, morphs, zones, metas = [], [], [], []
    rots = []
    for k, P in enumerate(S["parts"]):
        for q in P["pcs"]:
            if q["kind"] == "trigger":
                continue                        # (the city has its own start and goal)
            q = dict(q)
            if q["kind"] in ("cyl", "lamp") and math.dist((q["pos"][0], q["pos"][2]), (P["goal"][0], P["goal"][2])) < 2.5:
                q["pos"] = [q["pos"][0] + 4.0, q["pos"][1], q["pos"][2]]     # a goal post: off the line
            b = K._bottom(q)
            ext = b is not None and b <= P["kill"] + 0.01
            pieces.append((q, ext, P))
        for mo in P["morphs"]:
            morphs.append(dict(mo, id=f"s{m.id}_{k}_{mo['id']}"))
        zones += P["zones"]
    # into the world: turn about +y by the strip's turn, then move
    out = []
    for q, ext, P in pieces:
        r = dict(q)
        r["pos"] = W(q["pos"])
        rot = list(q.get("rot") or [0, 0, 0])
        if xf0.turn:
            if r["kind"] in ("block", "trigger") and not any(rot) and xf0.quarter() and len(r.get("size", [])) == 3:
                r["size"] = [r["size"][2], r["size"][1], r["size"][0]]
            elif "rot" in r or r["kind"] in ("windows", "lamp", "deco", "cyl"):
                r["rot"] = [rot[0], round(rot[1] + xf0.turn, 4), rot[2]]
        if ext:
            top = (r["pos"][1] + r["size"][1] / 2) if r["kind"] == "block" else r["pos"][1] + r["height"] / 2
            if r["kind"] == "block":
                r["size"] = [r["size"][0], round(top - street, 4), r["size"][2]]
            else:
                r["height"] = round(top - street, 4)
            r["pos"] = [r["pos"][0], round((top + street) / 2, 4), r["pos"][2]]
        out.append(r)
    wmorphs = []
    for mo in morphs:
        q = dict(mo, poses={})
        for g, pz in mo["poses"].items():
            rr = list(pz.get("rot") or [0, 0, 0])
            q["poses"][g] = dict(pz, pos=W(pz["pos"]), rot=[rr[0], round(rr[1] + xf0.turn, 4), rr[2]])
        wmorphs.append(q)
    wzones = []
    for zb in zones:
        a, b = W(zb[0:3]), W(zb[3:6])
        wzones.append([min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2]), max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2])])
    # routes, per part, in the world; fast waypoints tagged with the city's piece number
    per = []
    for k, P in enumerate(S["parts"]):
        tag = str(k0 + k)
        fast = [W(w[:3]) + [dict(w[3], piece=tag) if "piece" in w[3] else dict(w[3])] for w in P["fast"]]
        safe = [W(w[:3]) + [dict(w[3])] for w in P["safe"]]
        a0, a1 = W(P["A"][0:3]), W(P["A"][3:6])
        per.append({"fast": fast, "safe": safe, "A": (min(a0[0], a1[0]), min(a0[2], a1[2]), max(a0[0], a1[0]), max(a0[2], a1[2]))})
        mp = P["mp"]
        metas.append({"k": k0 + k, "kind": P["spec"]["kind"], "variant": P["spec"]["variant"], "fixture": P["name"],
                      "moment": P["spec"]["moment"], "shift": P["spec"]["shift"], "arrival": P["arrival"],
                      "active": mp.get("active", P["spec"].get("active")), "t0": 0.0, "t_save": 0.0, "strip": m.id})
    # connectors: E's lip onto fixture 1's run-in; each goal roof's far lip onto the next run-in; the
    # last goal roof's far lip onto X
    def lip(P, last_x):
        return [W([last_x, P["B"][4], round(P["B"][2] + 0.6, 3)]) + [{"jump": True}]]
    p0 = S["parts"][0]
    # (each connector's landing carries the next fixture's arrival gear: unflagged, auto_up shifts
    # up on the link and the runner comes onto the run-in in the wrong gear, 8103's Fulcrum)
    arr = lambda P: {"gear": P["arrival"]} if P["arrival"] is not None else {}
    entry = [W([S["sx"], S["E"][4], S["zE"] + 0.6]) + [dict(arr(p0), jump=True)],
             W([p0["spawn"][0], p0["A"][4], round(p0["A"][5] - 4.0, 3)]) + [arr(p0)]]
    links = []
    for a, b in zip(S["parts"], S["parts"][1:]):
        links.append(lip(a, a["goal"][0]) + [W([b["spawn"][0], b["A"][4], round(b["A"][5] - 4.0, 3)]) + [arr(b)]])
    pn = S["parts"][-1]
    exit_ = lip(pn, pn["goal"][0]) + [W([pn["goal"][0], S["X"][4], round(S["X"][3] - 4.0, 3)]) + [{}]]
    for q in out:
        if q["kind"] == "lamp" and False:
            pass
    return dict(pieces=out, morphs=wmorphs, zones=wzones, per=per, entry=entry, links=links, exit=exit_, metas=metas)


def _swing_landing(j, l, n, A):
    """A connector's landing waypoint l (after its jump j) moved onto the straight line j -> n when
    the line's first waypoint n swings sideways: the bot then swings from the landing on, as the
    fixture's own run-in lets it. 8114 / 8120's Piston safe line: landed on the lane, swung 8 m
    sideways in 11 m onto the wing, still drifting at the wing's lip, and overshot the 6 m deck
    11.8 m below (fell). Kept only if the moved point stays on the run-in roof A (x0, z0, x1, z1)."""
    dx, dz = n[0] - j[0], n[2] - j[2]
    L2 = dx * dx + dz * dz
    if L2 < 1.0:
        return l
    t = ((l[0] - j[0]) * dx + (l[2] - j[2]) * dz) / L2
    if not 0.0 < t < 1.0:
        return l
    px, pz = j[0] + t * dx, j[2] + t * dz
    if math.hypot(px - l[0], pz - l[2]) < 1.0:
        return l
    if not (A[0] + 0.8 <= px <= A[2] - 0.8 and A[1] + 0.8 <= pz <= A[3] - 0.8):
        return l
    return [round(px, 4), l[1], round(pz, 4), dict(l[3])]


def route(em, choose):
    """A strip's waypoints for one route: choose(k) -> "fast" | "safe" per part."""
    out = list(em["entry"])
    for k, seg in enumerate(em["per"]):
        s = seg[choose(k)]
        if s and out and math.dist(s[0][:3], out[-1][:3]) < 6.0:
            s = s[1:]
        if s and len(out) >= 2 and "A" in seg:
            out[-1] = _swing_landing(out[-2], out[-1], s[0], seg["A"])
        out += s
        f = seg["fast"]
        if s is not f and s and f and abs(s[-1][1] - f[-1][1]) < 0.3 and math.dist(s[-1][::2][:2], [f[-1][0], f[-1][2]]) > 1.5:
            # the safe line ends off the fast line on the goal roof (Piston: its climbs come up 15.5 m
            # to the side): rejoin the fast line's end first, so the connector jump off the lip runs
            # straight (8126 r1_no2 ran diagonally to the lip and missed X)
            # ... REJOIN m further on along the safe line's last heading: straight across at the
            # goal ran into the Piston column wall, which since strip-m1 stops 12 m short of B's
            # end (the opening is further on; 8144 / 8147 r_safe stuck at the wall)
            dx, dz = s[-1][0] - s[-2][0], s[-1][2] - s[-2][2]
            n = math.hypot(dx, dz) or 1.0
            dx, dz = dx / n * REJOIN, dz / n * REJOIN
            out.append([round(s[-1][0] + dx, 4), s[-1][1], round(s[-1][2] + dz, 4), {}])
            out.append([round(f[-1][0] + dx, 4), f[-1][1], round(f[-1][2] + dz, 4), {}])
        if k < len(em["links"]):
            out += em["links"][k]
    out += em["exit"]
    return out
