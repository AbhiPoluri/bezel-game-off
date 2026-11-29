"""The Lift (docs/GEAR_BEATS.md): the main line climbs a 2.4-8 m face (one climb or a chain); turn
to the ramp's gear (chosen to oppose the one you arrive in) and a slab becomes a ramp up onto the
high roof. Variants (owner: "im worried set pieces will feel samey"):
  tilt   the roof slab ahead of you lifts its far end onto the high lip (concrete): demo B's
         drawbridge
  fold   a slab stands upright on the high roof's edge, a gate; it folds down toward you into
         the ramp (steel plates)
Safe line: the original climb chain, any gear (the ramp never covers it)."""
import math

import city as C
from setpieces import (no, LEAD_MIN, LEAD_S, SAVE_MIN, SAVE_LOCAL, Frame, Kind, SHIFT_V, approach_ok, arrival_gear, shift_speed, inside_mass, lat_choices, lats_near_line, line_hull, run_in,
                       opposite, poses_for, register, sight_clear, slab_boxes, slab_pose, union)

W = 4.0
THICK = 0.8
TH_MAX = math.radians(30.0)   # the player walks up to 46 deg (floor_max_angle); 22 deg measured at full speed (8105), steeper ones are proved by the bot (measure_pieces)
DH_MIN = 2.4          # a single climb (2.4-3.7 m) or a chain up to 8 m: the climb costs the speed (C.CLIMB_V)
SURF = {"tilt": "concrete", "fold": "plates"}


def _ray_boxes(F, a_h, y_h, phi, L, lat, sgn=1.0, step=2.0):
    """Boxes along a slab from its hinge (a_h, y_h) at angle phi above the horizontal, pointing
    sgn along the travel (+1 toward B, -1 back toward A)."""
    a1 = a_h + sgn * L * math.cos(phi)
    y1 = y_h + L * math.sin(phi)
    lo, hi = (a_h, a1) if a1 >= a_h else (a1, a_h)
    ylo, yhi = (y_h, y1) if a1 >= a_h else (y1, y_h)
    if hi - lo < 0.5:
        return [F.box(lo - 0.5, hi + 0.5, lat - W / 2, lat + W / 2, min(y_h, y1) - THICK, max(y_h, y1))]
    return slab_boxes(F, lo, hi, lambda a: ylo + (yhi - ylo) * (a - lo) / (hi - lo), lat, W / 2, THICK, step)


@register
class Lift(Kind):
    kind = "lift"
    variants = ("tilt", "fold")
    motion = {"tilt": "tilt", "fold": "fold"}
    space = {"tilt": "roof", "fold": "facade"}
    slots = ("face",)

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        A, B = S[st["sid"]], S[sj["sid"]]
        if A.bld is None or B.bld is None:
            return []
        if A.bld == B.bld and A.kind != "terrace":
            return []
        if A.kind not in ("roof", "terrace", "deck") or B.kind not in ("roof", "terrace", "deck"):
            return []
        dh = B.h - A.h
        if not DH_MIN <= dh <= 8.0:
            return []
        if not any(s.get("e") is not None and s["e"]["move"] == "climb" for s in ctx.stops[i + 1:j + 1]):
            return []           # a climb chain: the line goes up B's face the slow way
        f = C.facing(A, B, min_over=W + 2.0)
        if f is None:
            return []
        gap = f[0]
        if gap > 3.0:
            return []
        F = Frame(f[3])
        a_lip, b_near = F.edge(A, True), F.edge(B, False)
        if abs((b_near - a_lip) - gap) > 0.05:
            return []
        window = sj["t"] - st["t"]
        detour = line_hull(c, ctx.stops, i, j)
        out = []
        for variant in self.variants:
            if variant == "fold" and B.kind != "roof":
                continue            # it stands upright on an open roof
            for lat in lats_near_line(F, A, B, W / 2, st):
                p = self._at(ctx, st, A, B, F, gap, dh, a_lip, b_near, lat, variant, window, detour, sj)
                if p is not None:
                    out.append(ctx.finish(p, i, j))
                    break
        return out

    def _at(self, ctx, st, A, B, F, gap, dh, a_lip, b_near, lat, variant, window, detour, sj):
        c = ctx.c
        R = max(dh / math.tan(TH_MAX), gap + 4.0)
        a_h = b_near - R                       # the foot of the ramp, on A
        if a_h < F.edge(A, False) + 1.0 or a_h > a_lip - 0.5:
            return no("lift:a_h__fedgea_false___or_a_h")
        th = math.atan2(dh, R)
        L = R / math.cos(th) + 0.6
        lead = LEAD_MIN
        ap = None
        for _ in range(3):
            ap = approach_ok(c, st, F, a_h - 1.0 - lead, lat, lead)
            if ap is None:
                return no("lift:ap_is_none")
            need = max(LEAD_MIN, LEAD_S * min(ap[1], 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        lu, v_lu = ap
        lead += ap.extra            # (a line-up moved back onto the stop before A)
        arrival = arrival_gear(c, st, v_lu)
        v_foot = C.run_speed(v_lu, lead + 1.0)
        active = opposite(arrival, v_foot, still=True)
        if active is None or v_foot < SHIFT_V[active] + 0.3:
            return no("lift:active_is_none_or_v_foot__sh")
        v_x = shift_speed(v_foot, active)
        # the ramp: its top from the foot (a_h, A.h) through B's lip (b_near, B.h), 0.6 m on
        a_mid = a_h + L * math.cos(th) / 2
        y_mid = A.h + L * math.sin(th) / 2
        act = slab_pose(F, a_mid, lat, y_mid, th, THICK)
        act_boxes = _ray_boxes(F, a_h, A.h, th, L, lat)
        if variant == "tilt":
            # flat in A's roof (and across the gap into B's face), its top flush with the roof
            # flat in A's roof, its top flush, its tip keyed into B's face (A must meet B: a
            # flat pose across a gap would be a bridge in the other gears)
            if gap > 0.6:
                return no("lift:tilt_needs_A_against_B")
            housed = slab_pose(F, a_h + L / 2, lat, A.h, 0.0, THICK)
            hb = F.box(a_h, a_h + L, lat - W / 2, lat + W / 2, A.h - THICK, A.h)
            parts = [F.box(a_h, a_lip, lat - W / 2, lat + W / 2, A.h - THICK, A.h),
                     F.box(b_near, a_h + L, lat - W / 2, lat + W / 2, A.h - THICK, A.h)]
            if not all(inside_mass(b, ctx.masses) for b in parts):
                return no("lift:tilt_not_flush_in_roof_and_face")
            sweep = _ray_boxes(F, a_h, A.h, th / 2, L, lat)
            hinge = "foot"
        else:
            # upright on B's roof, just behind its lip: a gate
            a0 = b_near + 0.2
            housed = {"pos": [round(v, 3) for v in (lambda xz: (xz[0], B.h + L / 2, xz[1]))(F.xz(a0 + THICK / 2, lat))],
                      "rot": F.rot(math.pi / 2)}
            hb = F.box(a0, a0 + THICK, lat - W / 2, lat + W / 2, B.h, B.h + L)
            if not inside_mass(F.box(a0, a0 + THICK, lat - W / 2, lat + W / 2, B.h - 1.0, B.h), ctx.masses):
                return None             # it stands on B's roof
            sweep = []
            for phi in (math.radians(60.0), math.radians(30.0), 0.0):
                sweep += _ray_boxes(F, b_near, B.h, phi, L, lat, sgn=-1.0)
            hinge = "lip"
        all_boxes = act_boxes + [hb] + sweep
        # the safe climb chain never under the ramp, its sweep or (tilt) its slab in the roof
        hb_touch = hb.grow(0.0, 0.1)
        if any(b.hits(h, 0.6, 0.0) for b in act_boxes + sweep + [hb_touch] for h in detour):
            return no("lift:anybhitsh___for_b_in_act_box")
        a_exit = b_near + 2.0
        v_ramp = v_x            # (measured, 8105: the ace keeps 15.1 m/s up a 22 deg ramp)
        t_piece = (ap.t_to + C.run_time(v_lu, lead + 1.0)
                   + L / max(v_ramp, 1.0) + 2.0 / max(v_ramp, 1.0))
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_x, 20.0)
        if t_save < SAVE_LOCAL:
            return no("lift:t_save")
        gx, gz = F.xz(a_mid, lat)
        ghost = (gx, y_mid + 0.1, gz)
        h_lu = c.surf[ap.prev["sid"]].h if ap.prev is not None else A.h
        eye = (lu[0], h_lu + 1.7, lu[1])
        if not sight_clear(eye, ghost, ctx.masses, skip=()):
            return no("lift:not_sight_cleareye_ghost_ctx")
        foot = F.xz(a_h - 1.0, lat)
        q1 = F.xz(a_h + R * 0.5, lat)
        q2 = F.xz(a_h + R * 0.85, lat)
        ex = F.xz(a_exit, lat)
        wps = run_in(ap, A, active) + [
               [round(foot[0], 2), round(A.h, 2), round(foot[1], 2), {"gear": active}],
               [round(q1[0], 2), round(A.h + dh * 0.5, 2), round(q1[1], 2), {"gear": active}],
               [round(q2[0], 2), round(A.h + dh * 0.85, 2), round(q2[1], 2), {"gear": active}],
               [round(ex[0], 2), round(B.h, 2), round(ex[1], 2), {"gear": active}]]
        gname = ["Still", "Drift", "Rush"]
        return {"kind": self.kind, "variant": variant, "moment": "run-up", "motion": self.motion[variant],
                "space": self.space[variant], "A": A.id, "B": B.id, "n": F.n, "lat": lat,
                "active": active, "arrival": arrival,
                "morphs": [{"id": f"lift_{A.id}_{B.id}", "size": F.size(L, W, THICK), "surface": SURF[variant],
                            "poses": poses_for(active, act, housed)}],
                "boxes": {"all": all_boxes, "sweep": sweep}, "housed": parts if variant == "tilt" else [hb],
                "active_boxes": act_boxes,
                "housings": [], "extra_masses": [(b.rect(), [(b.y0, b.y1)]) for b in all_boxes],
                "rests": [("A", a_h, a_h + 1.0, A.h), ("B", b_near, b_near + 0.6, B.h)], "hinge": hinge,
                "wps": wps, "exit": (B.id, ex, v_x, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": (lu[0], h_lu + 1.7, lu[1]), "ghost": ghost, "hero": L * W, "dh": dh, "gap": gap,
                "lead": lead, "v_lineup": v_lu, "theta": math.degrees(th), "lu_prev": ap.prev is not None,
                "intent": {"entry": f"A flat roof runs at a face {dh:.1f} m taller, a stair of ledge climbs up it; "
                                    + ("a ghost ramp leans from the slab ahead onto the high lip." if variant == "tilt"
                                       else "a slab stands upright on the high roof's edge, its ghost folded down to you."),
                           "decision": f"You arrive in {gname[arrival]}: turn to {gname[active]} on the run-in.",
                           "hero": "The slab ahead lifts its far end and you run up a storey without breaking stride." if variant == "tilt"
                           else "The gate on the high roof folds down into a ramp in front of you and you run up it."}}

    def modules(self):
        import module_surfs     # (the interior modules: tools/procgen/module_surfs.py)
        return module_surfs.LIFT

    def fixtures(self):
        from fixtures import two_lots
        return [("lift 6 m", two_lots(gap=0.0, dy=6.0, depth_a=60.0), "lift"),
                ("lift 3 m (one climb)", two_lots(gap=0.0, dy=3.0, depth_a=50.0), "lift")]
