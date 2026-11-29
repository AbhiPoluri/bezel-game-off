"""The Fulcrum (docs/GEAR_KIT.md #8): a see-saw beam across a street, on a pivot in the middle,
that tips while you stand on it (owner: the floor tipping under you is "exciting").
You arrive in Drift and the beam lies in its Drift pose: its near end flush in your roof, sloping
gently down over the street toward a blank wall low on the far building's face. Run onto it and
turn up to Rush on the beam (at the pivot, or anywhere you have the 13.5 m/s): the beam tips under
your feet, its far half lifts onto the far building's lip, and you run uphill into it without
breaking stride.
  Hold Drift: the beam runs you down into the blank wall (a dead end; the way out is back).
  Safe line: the original way round, any gear; the beam and its mount never cover it.
Why a Drift arrival (the kit asked Rush -> Drift to board, then Drift -> Rush at the pivot): measured
2026-11-19 on the fixture maps, a runner who simply holds Rush drops off the lip onto the Rush pose
keeping all 15.1 m/s and ties the ace (11.15 s vs 11.13 s). Every gear runs the same flow speed,
landings keep full speed and the step-up climbs a 52-60 degree face at full speed, so no tilt can
stop him; a latch leaf at the lip either hides the beam (2.4 m) or is jumped (1.25 m: 11.18 s).
So the fit asks for a Drift arrival and rejects a Rush one by name.
Variants, chosen by the site (owner: "im worried set pieces will feel samey"):
  seesaw   a concrete beam on one pier in the street, held in a yoke (two cheek plates) on an
           axle block (B up to ~1.6 m above A)
  gantry   a steel-plate beam hung on an axle between two columns standing either side of it, no
           pier under it: steeper, for a taller B (1.2-3.4 m above A)
Both turn about the beam's own centre (the axle), so the poses share an origin and gear_rules'
interpolate_with turns the beam about the axle exactly (no runtime change).
Poses: Still and Drift = the boarding pose (near end flush in A's roof, far end keyed low in B's
face); Rush = the tipped pose (near end keyed in A's face, far end lying on B's lip, cresting
0.2-0.35 m over B's floor so there is no step up at the face). Each end is always inside a
building's mass and the middle always on the axle."""
import math

import city as C
from setpieces import (no, LEAD_MIN, LEAD_S, SAVE_MIN, Frame, Kind, SHIFT_V, approach_ok, arrival_gear, lat_choices, line_hull,
                       register, sight_clear)

THICK = 0.8
KEY = 0.6             # m each end is keyed into a building's mass (inside its footprint)
SPEC = {
    # variant: beam width, Drift's downhill tilt (deg), B over A (m), Rush tilt range (deg), surface
    "seesaw": {"w": 4.0, "drift": 22.0, "dh": (-0.6, 1.6), "rush": (12.0, 32.0), "surface": "concrete"},
    "gantry": {"w": 3.4, "drift": 16.0, "dh": (1.2, 3.4), "rush": (16.0, 36.0), "surface": "plates"},
}
GAP = (14.0, 20.0)    # under 14-15 m the blank wall (BLANK_MIN) needs too steep a Drift pose
# The blank wall over the Drift pose's far end. Measured 2026-11-19: a running climb (climb speed
# 0.55 x run speed at 0.75 g, then a jump and a 2.1 m mantle) takes a Drift holder up 4.8 m (0.5 s
# lost) and 6.0 m (0.57 s lost) of it at speed; the planner's CLIMB_MAX is 3.7. Keep it out of reach.
BLANK_MIN = 7.5


def half_len(G, ths):
    """Half the beam's length: each end keyed KEY m into its building at every tilt it takes."""
    return max((G / 2 + KEY + THICK / 2 * math.sin(t)) / math.cos(t) for t in ths) + 0.05


def top_at(a, a_p, cy, th):
    """The beam's top surface height at along a (centre (a_p, cy), tilted th, +travel end up)."""
    return cy + (a - a_p) * math.tan(th) + THICK / 2 / math.cos(th)


def solve(G, dh, th_d):
    """The Rush tilt and half length, and the axle height relative to A's roof, that put the Drift
    pose's near end flush in A's roof and the Rush pose's top 2 cm over B's lip at B's face (so the
    runner never meets a step there: the keyed end crests 0.2-0.35 m over B's floor, lying on it)."""
    lo, hi = th_d, math.radians(40.0)
    for _ in range(50):
        th_r = (lo + hi) / 2
        h = half_len(G, (th_d, th_r))
        cy = -(h * math.sin(th_d) + THICK / 2 * math.cos(th_d)) - 0.002     # 2 mm under the roof
        if top_at(G / 2, 0.0, cy, th_r) > dh + 0.02:
            hi = th_r
        else:
            lo = th_r
    return th_r, h, cy


def _corners(a_p, cy, th, s):
    u = (math.cos(th), math.sin(th))
    nv = (-math.sin(th), math.cos(th))
    return [(a_p + s * u[0] + d * nv[0], cy + s * u[1] + d * nv[1]) for d in (-THICK / 2, THICK / 2)]


def beam_boxes(F, a_p, lat, cy, th, h, w, n=8):
    """AABBs of the beam tilted th about its centre: n chunks along it."""
    out = []
    for k in range(n):
        s0, s1 = -h + 2 * h * k / n, -h + 2 * h * (k + 1) / n
        pts = _corners(a_p, cy, th, s0) + _corners(a_p, cy, th, s1)
        out.append(F.box(min(p[0] for p in pts), max(p[0] for p in pts), lat - w / 2, lat + w / 2,
                         min(p[1] for p in pts), max(p[1] for p in pts)))
    return out


def end_box(F, a_p, lat, cy, th, h, w, near, a_face):
    """The part of one end that lies past a building's face (inside it), for the housed test."""
    pts = _corners(a_p, cy, th, -h if near else h)
    a_end = min(p[0] for p in pts) if near else max(p[0] for p in pts)
    a0, a1 = (a_end, a_face - 0.05) if near else (a_face + 0.05, a_end)
    # the top and bottom faces end at the end's corners: evaluate each only along its own extent
    top_c = max(pts, key=lambda p: p[1] - (p[0] - a_p) * math.tan(th))
    bot_c = min(pts, key=lambda p: p[1] - (p[0] - a_p) * math.tan(th))

    def clip(a, c):
        return min(a, c[0]) if not near else max(a, c[0])
    ys = [top_at(clip(a, top_c), a_p, cy, th) for a in (a0, a1)]
    ys += [top_at(clip(a, bot_c), a_p, cy, th) - THICK / math.cos(th) for a in (a0, a1)]
    return F.box(a0, a1, lat - w / 2, lat + w / 2, min(ys), max(ys))


def mount(F, variant, a_p, lat, cy, w, th_max, deep):
    """The pivot's mount, ordinary concrete masses standing on the street: the axle block through
    the beam's centre (inside the beam at every tilt) and (seesaw) a pier under the beam's swing
    with a yoke of two cheek plates, or (gantry) two columns either side of the beam."""
    out = [F.box(a_p - 0.25, a_p + 0.25, lat - w / 2 - 0.5, lat + w / 2 + 0.5, cy - 0.25, cy + 0.25)]
    under = cy - (THICK / 2 * math.cos(th_max) + 0.6 * math.sin(th_max)) - 0.05
    if variant == "seesaw":
        out.append(F.box(a_p - 0.6, a_p + 0.6, lat - w / 2 - 0.5, lat + w / 2 + 0.5, deep, under))
        for sg in (-1, 1):
            l0, l1 = sorted((lat + sg * (w / 2 + 0.06), lat + sg * (w / 2 + 0.5)))
            out.append(F.box(a_p - 0.7, a_p + 0.7, l0, l1, under, cy + 0.15))
    else:
        for sg in (-1, 1):
            l0, l1 = sorted((lat + sg * (w / 2 + 0.06), lat + sg * (w / 2 + 0.7)))
            out.append(F.box(a_p - 0.55, a_p + 0.55, l0, l1, deep, cy + 0.3))
    return out


def pose(F, a_p, lat, y, th):
    x, z = F.xz(a_p, lat)
    return {"pos": [round(x, 3), round(y, 3), round(z, 3)], "rot": F.rot(th)}


@register
class Fulcrum(Kind):
    kind = "fulcrum"
    variants = ("seesaw", "gantry")
    motion = {"seesaw": "tilt", "gantry": "tilt"}
    space = {"seesaw": "street", "gantry": "street"}

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        A, B = S[st["sid"]], S[sj["sid"]]
        if A.bld is None or B.bld is None or A.bld == B.bld:
            return []
        if A.kind not in ("roof", "terrace", "deck") or B.kind not in ("roof", "terrace", "deck", "passage"):
            return []
        f = C.facing(A, B, min_over=6.0)
        if f is None:
            return []
        G = f[0]
        if not GAP[0] <= G <= GAP[1]:
            return []
        F = Frame(f[3])
        a_lip, b_near = F.edge(A, True), F.edge(B, False)
        if abs((b_near - a_lip) - G) > 0.05:
            return []
        dh = B.h - A.h
        lo_h = min(L.h for L in c.lots)
        window = sj["t"] - st["t"]
        detour = line_hull(c, ctx.stops, i, j)
        out = []
        for variant in self.variants:
            sp = SPEC[variant]
            if not sp["dh"][0] <= dh <= sp["dh"][1]:
                continue
            for lat in lat_choices(F, A, B, sp["w"] / 2 + 0.75):
                p = self._at(ctx, st, sj, A, B, F, G, dh, a_lip, b_near, lat, variant, lo_h, window, detour)
                if p is not None:
                    out.append(ctx.finish(p, i, j))
                    break
        return out

    def _at(self, ctx, st, sj, A, B, F, G, dh, a_lip, b_near, lat, variant, lo_h, window, detour):
        c = ctx.c
        sp = SPEC[variant]
        w = sp["w"]
        th_d = math.radians(sp["drift"])
        th_r, h, cy0 = solve(G, dh, th_d)
        if not math.radians(sp["rush"][0]) - 1e-6 <= th_r <= math.radians(sp["rush"][1]) + 1e-6:
            return no(f"fulcrum:{variant}:rush_tilt")
        cy = A.h + cy0
        a_p = a_lip + G / 2
        # ---- the line-up: Rush on the run-in, turn down 10 m+ before the lip ---------------------
        lead = LEAD_MIN
        ap = None
        for _ in range(3):
            ap = approach_ok(c, st, F, a_lip - 1.0 - lead, lat, lead)
            if ap is None:
                return no("fulcrum:approach")
            need = max(LEAD_MIN, LEAD_S * min(ap[1], 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        lu, v_lu = ap
        arrival = arrival_gear(c, st, v_lu)
        if arrival != 1:
            # a Rush holder drops onto the Rush pose at full speed and ties (see the docstring)
            return no("fulcrum:needs_a_drift_arrival")
        active = 2
        v_piv = C.run_speed(v_lu, lead + 1.0 + G / 2)          # the upshift on the beam needs Rush's minimum
        if v_piv < SHIFT_V[2] + 0.3:
            return no("fulcrum:too_slow_to_turn_up_on_the_beam")
        v_x = v_piv
        # ---- poses and boxes -----------------------------------------------------------------------
        drift = pose(F, a_p, lat, cy, -th_d)
        rush = pose(F, a_p, lat, cy, th_r)
        act_boxes = beam_boxes(F, a_p, lat, cy, -th_d, h, w)
        rush_boxes = beam_boxes(F, a_p, lat, cy, th_r, h, w)
        sweep = []
        for k in range(1, 4):
            sweep += beam_boxes(F, a_p, lat, cy, -th_d + (th_r + th_d) * k / 4, h, w, n=4)
        housings = mount(F, variant, a_p, lat, cy, w, max(th_d, th_r), lo_h - 30.0)
        # the Rush pose's ends: near end in A's face (under its roof), far end on B's lip
        far_end = end_box(F, a_p, lat, cy, th_r, h, w, False, b_near)
        crest = far_end.y1 - B.h                             # the keyed end lying on B's floor
        far_end.y1 = min(far_end.y1, B.h)
        # the inactive (Still/Drift) pose's ends: flush in A's roof, keyed low in B's face
        housed = [end_box(F, a_p, lat, cy, -th_d, h, w, True, a_lip), end_box(F, a_p, lat, cy, -th_d, h, w, False, b_near)]
        if end_box(F, a_p, lat, cy, th_r, h, w, True, a_lip).y1 > A.h + 0.01:
            return no("fulcrum:near_end_above_roof")
        if crest > 0.55:
            return no("fulcrum:crest_over_B")
        drop = A.h - top_at(a_lip, a_p, cy, th_r)            # the Rush pose's near end under A's lip
        blank = B.h - top_at(b_near, a_p, cy, -th_d)         # downshift only: wall above Drift's far end
        if blank < BLANK_MIN:
            return no("fulcrum:drift_end_climbable")         # holding Drift must not climb out at the wall
        all_boxes = act_boxes + rush_boxes + sweep + housings
        if any(b.hits(x, 0.6, 0.0) for b in all_boxes for x in detour):
            return no("fulcrum:on_the_safe_line")
        # ---- timing ---------------------------------------------------------------------------------
        a_exit = b_near + 2.0
        t_piece = (C.run_time(st["v"], math.dist(st["p"], lu)) + C.run_time(v_lu, lead + 1.0)
                   + (G + 1.0) / max(v_x, 1.0) + 2.0 / max(v_x, 1.0))
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_x, 20.0)
        if t_save < max(SAVE_MIN, 0.08 * window):
            return no("fulcrum:t_save")
        # ---- the ghost reads from the line-up: Rush's far half tipped up to B's lip -----------------
        gfa = a_p + h * 0.5 * math.cos(th_r)
        gx, gz = F.xz(gfa, lat)
        ghost = (gx, top_at(gfa, a_p, cy, th_r) + 0.1, gz)
        eye = (lu[0], A.h + 1.7, lu[1])
        if not sight_clear(eye, ghost, ctx.masses, skip=()):
            return no("fulcrum:ghost_hidden")
        # ---- the bot's line: Drift onto the beam, Rush at the pivot (the shift made standing on it) ----------------------------------
        def wp(a, y, g):
            x, z = F.xz(a, lat)
            return [round(x, 2), round(y, 2), round(z, 2), {"gear": g}]
        wps = [wp(F.a(*lu), A.h, 1), wp(a_lip - 1.0, A.h, 1),
               wp(a_lip + 2.5, top_at(a_lip + 2.5, a_p, cy, -th_d), 1),
               wp(a_p, top_at(a_p, a_p, cy, 0.0), 1),
               wp(a_p + G / 4, top_at(a_p + G / 4, a_p, cy, th_r), 2),
               wp(a_exit, B.h, 2)]
        gname = ["Still", "Drift", "Rush"]
        look = {"seesaw": "a concrete beam on a pier in the street", "gantry": "a steel beam hung between two columns"}[variant]
        px, pz = F.xz(a_p, lat)
        return {"kind": self.kind, "variant": variant, "moment": "standing", "motion": self.motion[variant],
                "space": self.space[variant], "A": A.id, "B": B.id, "n": F.n, "lat": lat,
                "active": active, "arrival": arrival, "shifts": [[arrival, active]],
                "morphs": [{"id": f"fulcrum_{A.id}_{B.id}", "size": F.size(2 * h, w, THICK), "surface": sp["surface"],
                            "poses": {"0": drift, "1": drift, "2": rush}}],
                "boxes": {"all": all_boxes, "sweep": sweep, "clear": all_boxes},
                "housed": housed, "active_boxes": rush_boxes, "drift_boxes": act_boxes,
                "housings": housings, "extra_masses": [(b.rect(), [(b.y0, b.y1)]) for b in all_boxes],
                "rests": [("Aface", a_lip - KEY, a_lip, A.h - drop), ("B", b_near, b_near + KEY, B.h)],
                "crest": crest,
                "pivot": (px, cy, pz), "half": h, "w": w, "thick": THICK,
                "theta": [-math.degrees(th_d), math.degrees(th_r)], "drop": drop, "blank": blank,
                "wps": wps, "exit": (B.id, F.xz(a_exit, lat), v_x, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": (lu[0], A.h + 1.7, lu[1]), "ghost": ghost, "hero": 2 * h * w, "gap": G, "dy": dh,
                "lead": lead, "v_lineup": v_lu, "cut": None,
                "intent": {"entry": f"A roof run at a {G:.0f} m street; {look} lies level with your roof, sloping down "
                                    f"into a blank wall {blank:.1f} m under the far lip; its Rush ghost is tipped up onto that lip.",
                           "decision": f"You arrive in {gname[arrival]}: run onto the beam and turn up to {gname[active]} "
                                       "standing on it (you need Rush's 13.5 m/s); hold Drift and it runs you into the wall.",
                           "hero": "The floor under you changes slope at the pivot and you run uphill into the "
                                   "building opposite without breaking stride."}}

    def fixtures(self):
        from fixtures import two_lots
        # A short roof: the runner lands on it at 12.6 m/s (Drift) and lines up straight away
        return [("fulcrum seesaw 16 m", two_lots(gap=16.0, dy=0.8, depth_a=14.0, v=12.6), "fulcrum"),
                ("fulcrum seesaw 19 m +0.3", two_lots(gap=19.0, dy=0.3, depth_a=14.0, v=12.6), "fulcrum"),
                ("fulcrum gantry 18 m +2.4", two_lots(gap=18.0, dy=2.4, depth_a=14.0, v=12.6), "fulcrum")]
