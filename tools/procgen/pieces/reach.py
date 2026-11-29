"""The Reach (docs/GEAR_BEATS.md): a slab spans a 9-22 m street the main line goes round. You
usually arrive in Rush; give up top speed and turn down to Drift before the lip, and the slab is
there under your feet. Variants (owner: "im worried set pieces will feel samey"), chosen by the site:
  slide      out of A's roof, at your feet (concrete); flat, or sloping down to a lower B
  telescope  out of B's face toward you (steel plates); flush, or a lower deck you drop onto,
             its near end keyed into A's face; mid-jump when A is a gear-only floor of the
             arrival gear (shift early and the floor goes), else on the run-up
  rise       up out of the street on two piers (corrugated steel): a column of motion
Safe line: the original detour, any gear (the slab never covers it)."""
import math

import city as C
from setpieces import (no, LEAD_MIN, LEAD_S, SAVE_MIN, SAVE_LOCAL, Box, Frame, Kind, SHIFT_V, approach_ok, arrival_gear, shift_speed, inside_mass, lat_choices, lats_near_line, run_in,
                       line_hull, opposite, poses_for, register, sight_clear, slab_boxes, slab_pose, union)

W = 4.0
THICK = 0.8
SURF = {"slide": "concrete", "telescope": "plates", "rise": "steel"}


@register
class Reach(Kind):
    kind = "reach"
    variants = ("slide", "telescope", "rise")
    motion = {"slide": "slide", "telescope": "telescope", "rise": "rise"}
    space = {"slide": "street", "telescope": "street", "rise": "street"}
    slots = ("gap",)

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        A, B = S[st["sid"]], S[sj["sid"]]
        if A.bld is None or B.bld is None or A.bld == B.bld:
            return []
        if A.kind not in ("roof", "terrace", "deck") or B.kind not in ("roof", "terrace", "deck"):
            return []
        f = C.facing(A, B)
        if f is None:
            return []
        gap, t, l, n, span, depth = f
        if not 9.0 <= gap <= 22.0:
            return []
        dy = B.h - A.h
        window = sj["t"] - st["t"]
        F = Frame(n)
        a_lip, b_near = F.edge(A, True), F.edge(B, False)
        if abs((b_near - a_lip) - gap) > 0.05:
            return []
        lo_h = min(L.h for L in c.lots if L.kind == "building")
        # A bridge on the main line across this street: the slab can take its place (the bridge
        # goes; the way round becomes the safe line; the saving is measured on stamping).
        cut = None
        if j == i + 2 and S[ctx.stops[i + 1]["sid"]].kind == "bridge" and not getattr(S[ctx.stops[i + 1]["sid"]], "low", False):
            Bg = S[ctx.stops[i + 1]["sid"]]
            cut = (Bg.id, F.lat(Bg.cx, Bg.cz))
        detour = [] if cut else line_hull(c, ctx.stops, i, j)
        out = []
        for variant in self.variants:
            if variant == "slide" and not -2.5 <= dy <= 0.6:
                continue
            if variant == "telescope" and not -4.5 <= dy <= 0.6:
                continue
            if variant == "rise" and not -0.6 <= dy <= 0.6:
                continue
            slot = getattr(S[ctx.stops[i + 1]["sid"]], "slot", None) if j == i + 2 else None
            lats = lats_near_line(F, A, B, W / 2, st, first=slot["lats"] if slot else None)
            if cut:
                lats = [x for x in lats if abs(x - cut[1]) < 1.01][:1] or ([cut[1]] if lats and min(lats) <= cut[1] <= max(lats) else [])
            for lat in lats:
                p = self._at(ctx, st, A, B, F, gap, dy, a_lip, b_near, lat, variant, lo_h, window, detour, sj, cut)
                if p is not None:
                    out.append(ctx.finish(p, i, j))
                    break           # one line across per variant
        return out

    def _at(self, ctx, st, A, B, F, gap, dy, a_lip, b_near, lat, variant, lo_h, window, detour, sj, cut):
        c = ctx.c
        # Line up straight at the lip: 11 m or 0.6 s, whichever is further (the shift and the
        # 0.25 s morph are done before the lip).
        lead = LEAD_MIN
        ap = None
        for _ in range(3):
            ap = approach_ok(c, st, F, a_lip - 1.0 - lead, lat, lead)
            if ap is None:
                return no("reach:ap_is_none")
            need = max(LEAD_MIN, LEAD_S * min(ap[1], 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        lu, v_lu = ap
        lead += ap.extra            # (a line-up moved back onto the stop before A)
        arrival = arrival_gear(c, st, v_lu)
        v_lip = C.run_speed(v_lu, lead + 1.0)
        active = opposite(arrival, v_lip, still=True)
        if active is None or v_lip < SHIFT_V[active] + 0.3:
            return no("reach:active_is_none_or_v_lip__shi")
        v_x = shift_speed(v_lip, active)
        mid_jump = variant == "telescope" and dy <= -1.2 and A.band == arrival and arrival >= 1
        drop = variant == "telescope" and dy <= -1.2
        # ---- the active pose: resting 0.6 m on each lip (a drop deck: keyed into A's face) ----
        if drop:
            a0, a1 = a_lip - 0.6, b_near + 0.6
            y_at = lambda a: B.h
            th = 0.0
            # its near end sits in A's wall: there must be wall there
            if not inside_mass(F.box(a_lip - 0.6, a_lip - 0.05, lat - W / 2, lat + W / 2, B.h - THICK, B.h), ctx.masses):
                return no("reach:not_inside_massfboxa_lip___a")
        else:
            a0, a1 = a_lip - 0.6, b_near + 0.6
            y0, y1 = A.h, (B.h if dy < 0.0 else A.h)     # (never standing proud of a lower B)
            th = math.atan2(y1 - y0, a1 - a0)
            y_at = lambda a: y0 + (y1 - y0) * (a - a0) / (a1 - a0)
        Ls = math.hypot(a1 - a0, y_at(a1) - y_at(a0))
        a_mid = (a0 + a1) / 2
        act = slab_pose(F, a_mid, lat, (y_at(a0) + y_at(a1)) / 2, th, THICK)
        act_boxes = slab_boxes(F, a0, a1, y_at, lat, W / 2, THICK)
        # ---- the inactive pose ----------------------------------------------------------------
        housings = []
        if variant == "slide":
            h0, h1 = a_lip - 0.3 - (a1 - a0), a_lip - 0.3
            top = A.h - 1.0
        elif variant == "telescope":
            h0, h1 = b_near + 0.3, b_near + 0.3 + (a1 - a0)
            top = y_at(a1) - 1.0
        else:
            h0, h1 = a0, a1
            top = min(A.h, B.h) - 7.5
            if top - THICK < lo_h - 10.0:
                return no("reach:top__thick__lo_h")
        hb = F.box(h0, h1, lat - W / 2, lat + W / 2, top - THICK, top)
        if variant in ("slide", "telescope"):
            if not inside_mass(hb, ctx.masses):
                return None             # housed out of sight, inside the building
        else:
            deep = lo_h - 30.0
            for q0, q1 in ((a_lip + 0.3, a_lip + 1.5), (b_near - 1.5, b_near - 0.3)):
                housings.append(F.box(q0, q1, lat - 1.6, lat + 1.6, deep, top - THICK))
        housed = slab_pose(F, (h0 + h1) / 2, lat, top, 0.0, THICK)
        sweep = [union(act_boxes + [hb])]
        all_boxes = act_boxes + [hb] + sweep + housings
        # the safe detour (stops i..j): the slab, its sweep and piers never in its way
        if any(b.hits(h, 0.6, 0.0) for b in act_boxes + sweep + housings for h in detour):
            return no("reach:anybhitsh___for_b_in_act_box")
        # ---- timing ---------------------------------------------------------------------------
        a_exit = b_near + 2.0
        t_piece = (ap.t_to + C.run_time(v_lu, lead + 1.0)
                   + C.run_time(v_x, a_exit - a_lip))
        # (and what the speed it leaves with is worth over the next 20 m)
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_x, 20.0)
        if cut:
            t_save = 0.0            # measured on stamping: what the way round costs
        elif t_save < SAVE_LOCAL:
            return no("reach:t_save")
        # ---- the ghost reads from the line-up ---------------------------------------------------
        gx, gz = F.xz(a_mid, lat)
        ghost = (gx, (y_at(a0) + y_at(a1)) / 2 + 0.1, gz)
        h_lu = c.surf[ap.prev["sid"]].h if ap.prev is not None else A.h
        eye = (lu[0], h_lu + 1.7, lu[1])
        if drop:
            # a deck under the lip shows as you come to it (the shift is in the air): its far half
            ex4 = F.xz(a_lip - 4.0, lat)
            eye = (ex4[0], A.h + 1.7, ex4[1])
            gfx, gfz = F.xz(a1 - 1.5, lat)
            ghost = (gfx, B.h + 0.1, gfz)
        if not sight_clear(eye, ghost, ctx.masses, skip=()):
            return no("reach:not_sight_cleareye_ghost_ctx")
        # ---- the bot's line ---------------------------------------------------------------------
        g_run = arrival if mid_jump else active
        lip = F.xz(a_lip - 1.0, lat)
        mid = F.xz(a_mid, lat)
        ex = F.xz(a_exit, lat)
        wps = run_in(ap, A, g_run) + [
               [round(lip[0], 2), round(A.h, 2), round(lip[1], 2), {"gear": g_run}],
               [round(mid[0], 2), round(y_at(a_mid), 2), round(mid[1], 2), {"gear": active}],
               [round(ex[0], 2), round(B.h, 2), round(ex[1], 2), {"gear": active}]]
        ext = [(b.rect(), [(b.y0, b.y1)]) for b in all_boxes]
        mid_txt = {"slide": "a Drift-tinted ghost slab lies lip to lip, flush with your roof",
                   "telescope": "a ghost deck runs out of the far face" + (" below your lip" if drop else ""),
                   "rise": "a ghost slab hangs over the street, its piers standing in the dark below"}[variant]
        gname = ["Still", "Drift", "Rush"]
        return {"kind": self.kind, "variant": variant, "moment": "mid-jump" if mid_jump else "run-up",
                "motion": self.motion[variant], "space": self.space[variant],
                "A": A.id, "B": B.id, "n": F.n, "lat": lat, "active": active, "arrival": arrival,
                "morphs": [{"id": f"reach_{A.id}_{B.id}", "size": F.size(Ls, W, THICK), "surface": SURF[variant],
                            "poses": poses_for(active, act, housed)}],
                "boxes": {"all": all_boxes, "sweep": sweep,
                          "clear": act_boxes + housings + ([] if variant in ("slide", "telescope") else [hb])}, "housed": [hb], "active_boxes": act_boxes,
                "housings": housings, "extra_masses": ext,
                "rests": [("A", a0, a_lip, y_at(a0)), ("B", b_near, a1, y_at(a1))] if not drop else [("Aface", a0, a_lip, B.h), ("B", b_near, a1, B.h)],
                "wps": wps, "exit": (B.id, ex, v_x, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": (lu[0], h_lu + 1.7, lu[1]), "ghost": ghost, "hero": Ls * W, "gap": gap, "dy": dy,
                "lead": lead, "v_lineup": v_lu, "cut": cut[0] if cut else None, "lu_prev": ap.prev is not None,
                "intent": {"entry": f"A roof run at a {gap:.0f} m street; the old line drops away; {mid_txt}.",
                           "decision": f"You arrive in {gname[arrival]}: turn to {gname[active]} "
                                       + ("in the air off the lip (the floor you run on is " + gname[arrival] + "-only)" if mid_jump else f"{lead:.0f} m before the lip"),
                           "hero": {"slide": "The slab slides out of the roof under your feet and you cross the street.",
                                    "telescope": "The deck shoots out of the far building to meet you.",
                                    "rise": "The slab comes up out of the street and you run across it."}[variant]}}

    def fixtures(self):
        from fixtures import two_lots
        return [("reach flat 12 m", two_lots(gap=12.0, dy=0.0), "reach"),
                ("reach drop 3 m", two_lots(gap=11.0, dy=-3.0), "reach"),
                ("reach wide 17 m", two_lots(gap=17.0, dy=0.4), "reach")]
