"""The Shutters (docs/GEAR_KIT.md #7): a facade unfolds ledge by ledge as you shift in the air,
and closes behind you. The main line goes the slow way (down onto a low ledge, back up a
climb); the fast line hops along a tower's face on storm shutters, each one hinged at the face
and swung up on two struts into a ledge in its own gear, hanging in a slot in the wall in the
others (Still folds them all). Each hop's air phase is where you shift: the shift folds the
ledge you left and swings up the one ahead, so a run along the face is a chain of mid-air shifts
(demo D's "Shift chain xN", gear_rules city+midmove).

Neon's critique, taken: the hops are as wide as the jump allows (each gap set from the measured
reach so you land 1.6 m onto the ledge: about 5 m climbing, 5.8 m level, widening to 7 m down a
cascade) and the gear order is not a metronome. Variants, chosen by the site:
  climb    the ledges climb the face to a higher B; every hop a shift (D/R alternating)
  cascade  the ledges step down the face to a lower B, the hops widening as you drop; every hop
           a shift
  beat     a held beat: two ledges in a row share a gear (X, Y, Y, X ...), so the hop between
           them asks you NOT to shift; the metronome shifter folds the ledge under their landing.
           The other hops are shifts (chain >= 3)
A strict alternation of two gears is forced when every hop shifts (there are only two gears
with poses: Redline gets none, Still is the city's one Still piece); the beat is how the order
varies. The first ledge's gear is never the arrival gear, so the piece always asks a shift.

Poses: hinge along the face at the ledge's top; the ledge (and its struts, rigid with it) turns
90 deg about the hinge (morph "pivot": scripts/dims/morphs/pivot.gd). Active: a ledge
DEPTH m out, on two diagonal struts keyed into the face. Folded: hanging in a slot in the wall
below its hinge, inside the tower's mass (out of sight; the ghost shows it). A late shift is
forgiving: the ledge swings up under you (gear_rules _carry) rather than down onto you.
Safe line: the original detour (the low ledge and the climb), any gear; the folding sweeps keep
2+ m over its heads."""
import math

import city as C
from setpieces import (no, pivot_local, LEAD_MIN, LEAD_S, SAVE_MIN, Box, Frame, Kind, SHIFT_V, approach_ok, arrival_gear, inside_mass,
                       line_hull, mass_hits, opposite, register, sight_clear, union)

DEPTH = 3.2        # m a ledge stands out of the face
LEN = 3.6          # m of ledge along the face, at least: land, one stride, go (0.23 s at 14 m/s)
LEN_MAX = 4.6
TAKEOFF = 1.0      # m short of a lip the ace leaves (the lip point is 0.5 in; it jumps within 0.6 of it)
LAND = 1.6         # m onto a ledge the hop is planned to come down
THICK = 0.5
LINE = 1.8         # m off the face the line runs (a wall-run catches at ~1.05 m)
INSET = 0.04       # the hinge sits this far inside the face (the folded ledge never z-fights it)
STRUT_W = 0.22
STRUT_IN = 0.45    # m in from each ledge end
STRUT_DROP = 1.5   # m under the ledge the strut's foot is keyed into the face
GAP_MIN = 4.8      # hops wider than demo D's 2.5 m and the kit's 4 m
V_DOWN = 14.0      # a hop with an air downshift: clamped to Drift's top
V_UP = 15.8        # any other hop in a chain (landing + jump boost, measured 15.9 on the ace)
SURF = "plates"
STRUT_SURF = "steel"
VARIANTS = ("climb", "cascade", "beat")


def _rot2(a, b, phi):
    c, s = math.cos(phi), math.sin(phi)
    return a * c - b * s, a * s + b * c


class Face:
    """The facade's frame: s along the travel (Frame's along), o out of the face toward the
    line, y up. World <-> (s, o, y), and a rotation by phi in the (o, y) plane (o toward y is
    positive) as Godot Euler degrees."""

    def __init__(self, F, f_lat, so):
        self.F, self.f, self.so = F, f_lat, so

    def xyz(self, s, o, y):
        x, z = self.F.xz(s, self.f + self.so * o)
        return x, y, z

    def euler(self, phi):
        d = math.degrees(phi)
        if self.F.ax == 0:                 # travel along x: the hinge axis is x, o is +-z
            return [round(-self.so * d, 3), 0.0, 0.0]
        return [0.0, 0.0, round(self.so * d, 3)]   # travel along z: hinge axis z, o is +-x

    def size(self, s_len, o_len, y_len):
        return [round(s_len, 3), round(y_len, 3), round(o_len, 3)] if self.F.ax == 0 else [round(o_len, 3), round(y_len, 3), round(s_len, 3)]

    def aabb(self, s0, s1, corners, y0):
        """World AABB of a prism: s0..s1 along, the (o, dy) polygon `corners` (dy over y0)."""
        os_ = [o for o, _ in corners]
        ys = [y0 + dy for _, dy in corners]
        lat = sorted((self.f + self.so * min(os_), self.f + self.so * max(os_)))
        return self.F.box(s0, s1, lat[0], lat[1], min(ys), max(ys))


def _rect(o0, o1, b0, b1):
    return [(o0, b0), (o1, b0), (o1, b1), (o0, b1)]


def _turn(pts, phi, ho):
    """Points (o, dy) about the hinge (ho, 0), turned by phi."""
    out = []
    for o, b in pts:
        a2, b2 = _rot2(o - ho, b, phi)
        out.append((a2 + ho, b2))
    return out


def _strut():
    """The strut in the hinge's (o, dy) frame, active pose: from under the ledge's outer end
    down to its foot keyed 0.15 m into the face. -> (centre, length, angle)."""
    p1 = (DEPTH - 0.5, -THICK)
    p2 = (-0.15, -THICK - STRUT_DROP)
    L = math.dist(p1, p2) + 0.1
    ang = math.atan2(p1[1] - p2[1], p1[0] - p2[0])
    return ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2), L, ang


def _strut_poly(phi):
    (cx, cy), L, ang = _strut()
    hw = STRUT_W / 2
    pts = []
    for u, v in ((-L / 2, -hw), (L / 2, -hw), (L / 2, hw), (-L / 2, hw)):
        a, b = _rot2(u, v, ang)
        pts.append((cx + a, cy + b))
    return _turn(pts, phi, -INSET)


def _ledge_poly(phi):
    return _turn(_rect(-INSET, -INSET + DEPTH, -THICK, 0.0), phi, -INSET)


FOLD = -math.pi / 2            # the folded pose: outer edge swung down, hanging in the slot
SWEEP = (-math.pi / 6, -math.pi / 3)


def gears_for(variant, n, first, seed=None):
    """The gear of each ledge, the first `first` (never the arrival gear); the beat's held ledge
    moves with the site (seed), never the first two."""
    other = 3 - first
    if variant != "beat":
        return [first if k % 2 == 0 else other for k in range(n)]
    hold = n // 2 if seed is None else 2 + seed % (n - 2)   # ledge hold repeats the one before it
    out = []
    g = first
    for k in range(n):
        if k > 0 and k != hold:
            g = 3 - g
        out.append(g)
    return out


@register
class Shutters(Kind):
    kind = "shutters"
    variants = VARIANTS
    motion = {v: "fold" for v in VARIANTS}
    space = {v: "facade" for v in VARIANTS}

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        A, B = S[st["sid"]], S[sj["sid"]]
        if A.kind not in ("roof", "terrace", "deck", "ledge") or B.kind not in ("roof", "terrace", "deck", "ledge"):
            return []
        f = C.facing(A, B, min_over=2 * LINE + 2.0)
        if f is None:
            return []
        G = f[0]
        if not 24.0 <= G <= 62.0:
            return []
        F = Frame(f[3])
        a_lip, b_near = F.edge(A, True), F.edge(B, False)
        if abs((b_near - a_lip) - G) > 0.05:
            return []
        dy = B.h - A.h
        window = sj["t"] - st["t"]
        detour = line_hull(c, ctx.stops, i, j)
        out = []
        for T in c.lots:
            if T.kind == "filler" or T.id in (A.bld, B.bld):
                continue
            if F.edge(T, False) > a_lip + 0.3 or F.edge(T, True) < b_near - 0.3:
                continue                    # the face runs the whole gap
            t0, t1 = F.lat_range(T)
            for f_lat, so in ((t1, 1.0), (t0, -1.0)):
                lat = f_lat + so * LINE
                if not all(lo + 1.0 <= lat <= hi - 1.0 for lo, hi in (F.lat_range(A), F.lat_range(B))):
                    continue
                for variant in self.variants:
                    p = self._at(ctx, st, sj, A, B, T, F, Face(F, f_lat, so), lat, a_lip, b_near, G, dy, variant, window, detour)
                    if p is not None:
                        out.append(ctx.finish(p, i, j))
        return out

    def _layout(self, variant, G, dy, arrival, first, v_lip, seed):
        """-> (ledge tops relative to A, gaps, ledge length, gears) or None. Each hop's gap is
        set from the measured reach so the landing comes LAND m onto the ledge from a takeoff
        TAKEOFF m short of the lip (the bot's ace, measured): the gaps are as wide as the jump
        allows. A hop's speed is its own: an air downshift clamps it to Drift's top (V_DOWN); any
        other hop carries the landing-and-jump boost a chain builds (V_UP, measured: 15.9), so the
        upshift and held hops are the wide ones, and a cascade widens as it drops faster. The
        ledges stretch (LEN..LEN_MAX) to fit the site; the last hop onto B is the remainder, a
        real gap within reach."""
        if variant == "climb" and not 0.4 <= dy <= 2.6:
            return None
        if variant == "cascade" and not -6.0 <= dy <= -1.2:
            return None
        if variant == "beat" and not -1.2 < dy < 0.4:
            return None
        for n in ((4, 5, 3) if variant != "beat" else (4, 5)):
            hops = n + 1
            gears = gears_for(variant, n, first, seed=seed)
            prev = [arrival] + gears
            vs = [V_DOWN if b < a else (min(v_lip + 1.0, V_UP) if k == 0 else V_UP)
                  for k, (a, b) in enumerate(zip(prev, gears + [gears[-1]]))]
            w = [1.0 + 0.3 * k for k in range(hops)] if variant == "cascade" else [1.0] * hops
            dys = [dy * x / sum(w) for x in w]
            ys = [sum(dys[:k + 1]) for k in range(n)]
            gaps = [C.reach(v, d) - TAKEOFF - LAND for v, d in zip(vs[:n], dys[:n])]
            if min(gaps) < GAP_MIN:
                continue
            r_last = C.reach(min(vs[n], V_DOWN), dys[n])        # (the slower case still makes B)
            last_max = min(C.JUMP_MARGIN * r_last, r_last - TAKEOFF - 0.9)
            for k in range(int((LEN_MAX - LEN) / 0.2) + 1):
                ln = LEN + 0.2 * k
                last = G - sum(gaps) - n * ln
                if GAP_MIN <= last <= last_max:
                    return ys, gaps + [last], ln, gears
        return None

    def _at(self, ctx, st, sj, A, B, T, F, K, lat, a_lip, b_near, G, dy, variant, window, detour):
        c = ctx.c
        # ---- the line-up, the arrival gear and the gear order -------------------------------------
        lead = LEAD_MIN
        ap = None
        for _ in range(3):
            ap = approach_ok(c, st, F, a_lip - 0.5 - lead, lat, lead)
            if ap is None:
                return no("shutters:ap_is_none")
            need = max(LEAD_MIN, LEAD_S * min(ap[1], 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        lu, v_lu = ap
        arrival = arrival_gear(c, st, v_lu)
        v_lip = C.run_speed(v_lu, lead)
        first = opposite(arrival, v_lip)
        if first is None:
            return no("shutters:no_gear_to_oppose_arrival")
        lay = self._layout(variant, G, dy, arrival, first, v_lip, A.id + B.id + T.id)
        if lay is None:
            return no(f"shutters:{variant}:layout")
        ys, gaps, ln, gears = lay
        n = len(ys)
        tops = [A.h + y for y in ys]
        if T.h < max(tops) + 2.5:
            return no("shutters:face_too_low")      # a wall beside you all the way, not a pole
        # ---- the ledges: along the face, each its slab and two struts, three poses ---------------
        morphs, act_boxes, housed, sweeps, mounts, ledges = [], [], [], [], [], []
        s = a_lip
        for k in range(n):
            s += gaps[k]
            s0, s1, sm = s, s + ln, s + ln / 2
            s = s1
            y = tops[k]
            hinge = K.xyz(sm, -INSET, y)
            pid = f"shut_{A.id}_{B.id}_{k}"
            act_l, fold_l = _ledge_poly(0.0), _ledge_poly(FOLD)
            act_boxes.append(K.aabb(s0, s1, act_l, y))
            housed.append(K.aabb(s0, s1, fold_l, y))
            sweeps += [K.aabb(s0, s1, _ledge_poly(ph), y) for ph in SWEEP]

            def pose(poly_c, phi):
                cx = sum(o for o, _ in poly_c) / 4
                cy = sum(b for _, b in poly_c) / 4
                return {"pos": [round(v, 3) for v in K.xyz(sm, cx, y + cy)], "rot": K.euler(phi)}
            g = gears[k]
            poses = {str(d): (pose(act_l, 0.0) if d == g else pose(fold_l, FOLD)) for d in (0, 1, 2)}
            morphs.append({"id": pid, "size": K.size(ln, DEPTH, THICK), "surface": SURF, "poses": poses,
                           "pivot": pivot_local(poses["0"], hinge)})
            _, L, ang = _strut()
            for q, ss in enumerate((s0 + STRUT_IN, s1 - STRUT_IN)):
                pa, pf = _strut_poly(0.0), _strut_poly(FOLD)
                sb0, sb1 = ss - STRUT_W / 2, ss + STRUT_W / 2
                act_boxes.append(K.aabb(sb0, sb1, pa, y))
                housed.append(K.aabb(sb0, sb1, pf, y))
                sweeps += [K.aabb(sb0, sb1, _strut_poly(ph), y) for ph in SWEEP]
                cxa = sum(o for o, _ in pa) / 4
                cya = sum(b for _, b in pa) / 4
                cxf = sum(o for o, _ in pf) / 4
                cyf = sum(b for _, b in pf) / 4
                sp = {str(d): ({"pos": [round(v, 3) for v in K.xyz(ss, cxa, y + cya)], "rot": K.euler(ang)} if d == g else
                               {"pos": [round(v, 3) for v in K.xyz(ss, cxf, y + cyf)], "rot": K.euler(ang + FOLD)}) for d in (0, 1, 2)}
                morphs.append({"id": f"{pid}s{q}", "size": K.size(STRUT_W, L, STRUT_W), "surface": STRUT_SURF, "poses": sp,
                               "pivot": pivot_local(sp["0"], K.xyz(ss, -INSET, y))})
                # where it is keyed into the face: its foot, inside the tower
                mounts.append(("strut foot", K.aabb(sb0, sb1, _rect(-0.15, -0.05, -THICK - STRUT_DROP - 0.1, -THICK - STRUT_DROP + 0.1), y)))
            # the hinge: the face behind the ledge's wall edge is solid
            mounts.append(("hinge", K.aabb(s0 + 0.2, s1 - 0.2, _rect(-0.3, -0.05, -THICK, 0.0), y)))
            ledges.append({"k": k, "gear": g, "s": (round(s0, 2), round(s1, 2)), "top": round(y, 2), "gap": round(gaps[k], 2)})
        # every folded pose inside the tower, out of sight; every mount keyed into solid
        if not all(inside_mass(b, ctx.masses) for b in housed):
            return no("shutters:fold_not_inside_face")
        if not all(inside_mass(b, ctx.masses) for _, b in mounts):
            return no("shutters:mount_not_in_face")
        # the air along the face: ledges, sweeps and the runner's body clear of anything but T
        body = []
        for k in range(n + 1):
            sa = a_lip + 0.05 if k == 0 else ledges[k - 1]["s"][0]
            sb = b_near - 0.05 if k == n else ledges[k]["s"][1]
            ya = A.h if k == 0 else tops[k - 1]
            yb = B.h if k == n else tops[k]
            body.append(F.box(sa, sb, lat - 0.6, lat + 0.6, min(ya, yb) - 0.3, max(ya, yb) + BODY_UP))
        for b in act_boxes + sweeps + body:
            if any(bld != T.id for _, _, bld, _ in mass_hits(b, ctx.masses)):
                return no("shutters:air_not_clear")
        # over a drop: nothing to stand on under the ledges for 3 m (holding your gear falls)
        under = F.box(a_lip + 0.5, b_near - 0.5, lat - 1.0, lat + 1.0, min(tops) - 3.5, min(tops) - 0.6)
        if mass_hits(under, ctx.masses):
            return no("shutters:not_over_a_drop")
        # the safe detour clear of every pose and sweep
        if any(b.hits(h, 0.6, 0.0) for b in act_boxes + sweeps for h in detour):
            return no("shutters:detour_under_it")
        # ---- timing ---------------------------------------------------------------------------------
        a_exit = b_near + 2.5
        v_x = min(V_UP, C.CAPS[gears[-1]])
        t_piece = (C.run_time(st["v"], math.dist(st["p"], lu)) + C.run_time(v_lu, lead)
                   + (G + 2.5) / V_DOWN)
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_x, 20.0)
        if t_save < max(SAVE_MIN, 0.08 * window):
            return no("shutters:t_save")
        # ---- the first ledge's ghost reads from the line-up ----------------------------------------
        gx, _, gz = K.xyz(ledges[0]["s"][0] + ln / 2, DEPTH / 2, 0.0)
        ghost = (gx, tops[0] + 0.1, gz)
        eye = (lu[0], A.h + 1.7, lu[1])
        if not sight_clear(eye, ghost, ctx.masses, skip=(T.id,)):
            return no("shutters:ghost_unseen")
        # ---- the bot's line: hold the arrival gear to A's lip, then each hop's shift in the air -----
        def wp(sv, y, flags):
            x, z = F.xz(sv, lat)
            return [round(x, 2), round(y, 2), round(z, 2), flags]
        wps = [[round(lu[0], 2), round(A.h, 2), round(lu[1], 2), {"gear": arrival}],
               wp(a_lip - 0.5, A.h, {"gear": arrival, "jump": True})]
        for L_ in ledges:
            # one point per ledge, its lip: steered at from the takeoff before it, so its gear goes
            # in during that hop's air phase ({air}: only once airborne; held until jumped from)
            wps.append(wp(L_["s"][1] - 0.5, L_["top"], {"gear": L_["gear"], "jump": True, "air": True}))
        wps.append(wp(b_near + 1.0, B.h, {"gear": gears[-1]}))
        wps.append(wp(a_exit, B.h, {"gear": gears[-1]}))
        shifts = sum(1 for a, b in zip([arrival] + gears, gears) if a != b)
        ex = F.xz(a_exit, lat)
        gname = ["Still", "Drift", "Rush"]
        order = " ".join(gname[x][0] for x in gears)
        all_boxes = act_boxes + housed + sweeps
        return {"kind": self.kind, "variant": variant, "moment": "chained", "motion": "fold", "space": "facade",
                "A": A.id, "B": B.id, "T": T.id, "n": F.n, "lat": lat, "active": first, "arrival": arrival,
                "gears": gears, "shifts": shifts, "ledges": ledges,
                "morphs": morphs,
                "boxes": {"all": all_boxes, "sweep": sweeps, "clear": act_boxes + sweeps},
                "housed": housed, "active_boxes": act_boxes, "mount": "face", "mounts": mounts,
                "housings": [], "extra_masses": [(b.rect(), [(b.y0, b.y1)]) for b in act_boxes + sweeps],
                "rests": [], "wps": wps, "exit": (B.id, ex, v_x, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": (lu[0], A.h + 1.7, lu[1]), "ghost": ghost, "hero": n * ln * DEPTH, "gap": G, "dy": dy,
                "lead": lead, "v_lineup": v_lu,
                "intent": {"entry": f"A {G:.0f} m facade over a drop; {n} shutters lie in slots in the face, their ghosts "
                                    f"folded out as ledges on struts, tinted {order}.",
                           "decision": f"You arrive in {gname[arrival]}: turn to {gname[first]} in the air off the lip, then "
                                       + ("hold your gear on the repeated colour, shift on every other hop"
                                          if variant == "beat" else "shift in the air on every hop") + f" ({shifts} shifts).",
                           "hero": "Each shift swings the next ledge up out of the wall and folds the last one away: "
                                   "you look back and the face has zipped shut behind you."}}

    def fixtures(self):
        from fixtures import facade
        return [("shutters climb 2 m", facade(length=43.0, dy=2.0), "shutters"),
                ("shutters cascade -4 m", facade(length=51.0, dy=-4.0), "shutters"),
                ("shutters beat level", facade(length=46.0, dy=0.0), "shutters")]


BODY_UP = 1.9 + 1.3            # a body over a hop's arc (a running jump tops out 1.3 m up)
