"""The Points (docs/GEAR_KIT.md #4): two interior panels swap which doorway of an open storey is
open. In Still and Drift a panel closes the straight exit at the far face and the side door is
open; in Rush the first panel is housed and a second one shuts the side door instead. The first
through-building piece: it turns carried speed into a decision.

Entry: you come into a building's open storey (a passage) in Drift. At its far end a panel
closes the straight exit; a Rush ghost shuts the side door, part way along.
Decision: build speed down the storey and turn up to Rush at the line-up (at least
max(10 m, 0.6 s x v) before the panel): the far exit opens onto a long jump to a lower roof.
Hold Drift and you're routed out of the side door onto a ledge, a drop and a climb (the slow way).
Placement (Neon's critique: "arriving in Rush skips shifting"): the runner must come in slow
enough to be in Drift: at most V_ENTRY m/s at the landing, so a Rush runner is under Rush's
13.5 m/s floor for longer than its 0.8 s collapse time and drops to Drift before the panels
(or on a Drift-only floor). The passage is long enough to build back to Rush's minimum + 0.3
by the line-up.

Variants (distinct in look and motion):
  slide  corrugated steel shutters slide sideways: the exit panel into a pocket in the side
         wall opposite the door, the door panel along its wall into a pocket beyond the door.
         Dark floor tracks show where each one runs.
  drop   steel portcullis plates move up and down: the exit plate rises into the storey above
         the passage, the door plate drops out of the wall over the side door.
Both: the closed exit panel stops SLOT m under the ceiling, so daylight shows over it (a door,
not a dead end); every closed panel stands in a floor track and runs into its jambs.

Safe line: the main line through the side door (it needs Drift or Still: in Rush the door is
shut). The lead builder's interior slot must keep that stretch in Drift (gear 1 flags from the
passage landing through the door: p["safe_hold"]) and cut the side door (p["door"]).

What the slot gives (fit's inputs): stop i on a passage (kind "passage", the open storey), the
runner heading along it; a ledge on the same building's side face on the main line after it
(the side door's landing); stop j a lower roof straight past the far face across a 6-16 m
street, its lateral range clear of the ledge's (so the ledge can't jump to it). An optional
P.door = (a0, a1) on the passage surface fixes the door's along range."""
import math

import city as C
from setpieces import (no, LEAD_MIN, LEAD_S, SAVE_MIN, Frame, Kind, SHIFT_V, arrival_gear, inside_mass, opposite,
                       register, sight_clear, union)

T = 0.6               # panel thickness
KEY = 0.5             # how far the closed exit panel runs into the side walls either side
FLOOR_KEY = 0.6       # how far a closed panel stands in its floor track (it rests in it)
DOOR_H = 4.2          # the side door's clear height
DOOR_L = 8.0          # its length along the passage (a long door: the safe line swerves out at ~30 deg, no braking)
V_ENTRY = C.MINS[2] - 1.0     # landing speed at most (12.5): a Rush runner collapses before it can shift
SHIFT_ROOM = 6.0      # m before the exit panel the runner must be able to make the shift (0.25 s morph + 8 ticks)
INSET = 0.3           # the door panel sits this far into the door's reveal (never flush with the passage wall)
SLOT = 0.9            # daylight over the closed exit panel, under the ceiling: it reads as a door, not a dead end
SURF = {"slide": "steel", "drop": "plates"}


def _pose(b):
    return {"pos": [round((b.x0 + b.x1) / 2, 3), round((b.y0 + b.y1) / 2, 3), round((b.z0 + b.z1) / 2, 3)], "rot": [0.0, 0.0, 0.0]}


def _size(b):
    return [round(b.x1 - b.x0, 3), round(b.y1 - b.y0, 3), round(b.z1 - b.z0, 3)]


def _same(a, b):
    return _size(a) == _size(b)


@register
class Points(Kind):
    kind = "points"
    variants = ("slide", "drop")
    motion = {"slide": "slide", "drop": "rise"}
    space = {"slide": "through", "drop": "through"}

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        P, Cs = S[st["sid"]], S[sj["sid"]]
        if P.kind != "passage" or P.bld is None or Cs.bld is None or Cs.bld == P.bld:
            return []
        if Cs.kind not in ("roof", "terrace", "deck"):
            return []
        din = st.get("din")
        if din is None or (abs(din[0]) + abs(din[1])) != 1:
            return []
        F = Frame(tuple(din))
        lo_l, hi_l = F.lat_range(P)
        along_len = F.edge(P, True) - F.edge(P, False)
        if along_len < hi_l - lo_l:
            return []           # heading across the passage, not along it
        f = C.facing(P, Cs)
        if f is None or tuple(f[3]) != tuple(F.n):
            return []
        gap = f[0]
        dy = Cs.h - P.h
        if not 6.0 <= gap <= 16.0 or not -4.5 <= dy <= 0.5:
            return []
        # the side door: onto a ledge on the main line, on this building's side face
        led = None
        for s in ctx.stops[i + 1:j]:
            L = S[s["sid"]]
            if L.kind == "ledge" and L.bld == P.bld and L.face is not None and (L.face[0] == ("z" if F.ax == 0 else "x")):
                led = L
                break
        if led is None:
            return no("points:no_side_ledge")
        llo, lhi = F.lat_range(led)
        side = 1 if llo >= hi_l - 0.05 else -1 if lhi <= lo_l + 0.05 else 0
        if side == 0:
            return no("points:ledge_not_beside")
        # the slow way must not be able to jump from the ledge's end straight to the far roof
        if F.edge(Cs, False) - F.edge(led, True) < C.reach(C.V_MAX, Cs.h - led.h) + 1.0:
            return no("points:ledge_can_jump_to_landing")
        return [ctx.finish(p, i, j) for p in (self._at(ctx, st, sj, P, Cs, led, F, side, gap, dy, v) for v in self.variants)
                if p is not None]

    def _at(self, ctx, st, sj, P, Cs, led, F, side, gap, dy, variant):
        c = ctx.c
        Lot = c.lots[P.bld]
        lo_l, hi_l = F.lat_range(P)
        lat = (lo_l + hi_l) / 2
        PW = hi_l - lo_l
        a_land = F.a(*st["p"])
        a_far = F.edge(P, True)
        a_near = F.edge(P, False)
        # ---- speeds: in Drift on arrival, Rush-able at the line-up -----------------------------
        v0 = st["v"]
        if v0 > V_ENTRY and S_band(c, st) != 1:
            return no("points:arrives_fast_enough_to_be_in_rush")
        a_p0 = a_far - 0.3 - T              # the exit panel's near face
        lead = LEAD_MIN
        for _ in range(3):
            v_lu = C.run_speed(v0, max(0.0, a_p0 - lead - a_land))
            need = max(LEAD_MIN, LEAD_S * min(v_lu, 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        a_lu = a_p0 - lead
        if a_lu < a_land + 2.0:
            return no("points:passage_too_short_for_lineup")
        v_lu = C.run_speed(v0, a_lu - a_land)
        arrival = arrival_gear(c, st, v0)
        if arrival != 1:
            return no("points:arrival_not_drift")
        active = opposite(arrival, v_lu)
        if active != 2:
            return no("points:not_rush_by_the_lineup")
        # where speed first reaches Rush's shift point: the shift can't go in before it
        a_sh, v = a_land, v0
        while v < SHIFT_V[2] and a_sh < a_far:
            v = C.run_speed(v, 1.0)
            a_sh += 1.0
        if a_sh > a_p0 - SHIFT_ROOM:
            return no("points:no_room_to_shift")
        # ---- the side door -----------------------------------------------------------------------
        l0, l1 = F.edge(led, False), F.edge(led, True)
        door = getattr(P, "door", None)
        if door is not None:
            d0, d1 = door
        else:
            d0 = max(l0 + 0.5, a_land + 6.0)
            d1 = d0 + DOOR_L
        if d1 > l1 - 1.5 or d1 > a_p0 - 4.0 or d0 < a_near + 2.0:
            return no("points:no_room_for_side_door")
        llo, lhi = F.lat_range(led)
        Llo, Lhi = F.lat_range(Lot)
        wall = (llo - hi_l) if side > 0 else (lo_l - lhi)          # the side wall's thickness
        if not INSET + T + 0.3 <= wall <= 4.0:
            return no("points:side_wall_thickness")
        face_in = hi_l if side > 0 else lo_l                       # the wall's passage face (lat)
        y0 = P.h
        top = y0 + C.PASS_H
        # ---- the panels --------------------------------------------------------------------------
        w_lat = (lo_l - KEY, hi_l + KEY)
        exit_closed = F.box(a_p0, a_p0 + T, w_lat[0], w_lat[1], y0 - FLOOR_KEY, top - SLOT)
        d_lat = (face_in + side * INSET, face_in + side * (INSET + T))
        # the door panel stands clear of its jambs and lintel (5 cm, 0.5 m): its ghost's outline shows in
        # the doorway in the other gears (keyed into the jambs, the edges would be buried)
        door_closed = F.box(d0 + 0.05, d1 - 0.05, d_lat[0], d_lat[1], y0 - FLOOR_KEY, y0 + DOOR_H - 0.5)
        if variant == "slide":
            # the exit panel slides across, into the wall on the side away from the door
            if side > 0:
                h_lat = (lo_l - 0.1 - (w_lat[1] - w_lat[0]), lo_l - 0.1)
                ok = h_lat[0] >= Llo + 0.3
            else:
                h_lat = (hi_l + 0.1, hi_l + 0.1 + (w_lat[1] - w_lat[0]))
                ok = h_lat[1] <= Lhi - 0.3
            if not ok:
                return no("points:slide_no_wall_for_exit_pocket")
            exit_open = F.box(a_p0, a_p0 + T, h_lat[0], h_lat[1], y0 - FLOOR_KEY, top - SLOT)
            # the door panel slides along its wall into a pocket beyond the door (else before it)
            dl = F.edge(door_closed, True) - F.edge(door_closed, False)
            if d1 + KEY + 0.4 + dl <= a_p0 - 0.5:
                h_a = (d1 + KEY + 0.4, d1 + KEY + 0.4 + dl)
            elif d0 - KEY - 0.4 - dl >= a_near + 0.5:
                h_a = (d0 - KEY - 0.4 - dl, d0 - KEY - 0.4)
            else:
                return no("points:slide_no_wall_for_door_pocket")
            door_open = F.box(h_a[0], h_a[1], d_lat[0], d_lat[1], door_closed.y0, door_closed.y1)
        else:
            # portcullis plates: the exit plate rises into the storey above, the door plate
            # drops out of the wall over the door
            hgt = exit_closed.y1 - exit_closed.y0
            if Lot.h < top + 0.3 + hgt + 0.6:
                return no("points:drop_no_storey_above")
            exit_open = F.box(a_p0, a_p0 + T, w_lat[0], w_lat[1], top + 0.3, top + 0.3 + hgt)
            dh = door_closed.y1 - door_closed.y0
            door_open = F.box(d0 + 0.05, d1 - 0.05, d_lat[0], d_lat[1], y0 + DOOR_H + 0.1, y0 + DOOR_H + 0.1 + dh)
            if door_open.y1 > Lot.h - 0.3:
                return no("points:drop_no_wall_over_door")
        # housed means inside the building's solid: off the passage, its door and the face
        void = [F.box(a_near - 0.1, a_far + 0.1, lo_l + 0.02, hi_l - 0.02, y0, top),
                F.box(d0, d1, min(face_in, face_in + side * (wall + 0.1)), max(face_in, face_in + side * (wall + 0.1)), y0, y0 + DOOR_H)]
        for hb in (exit_open, door_open):
            if any(hb.hits(v_, -0.01, -0.01) for v_ in void) or not inside_mass(hb, ctx.masses):
                return no("points:housing_not_in_solid")
            hl0, hl1 = F.lat_range(hb.rect())
            if hl0 < Llo + 0.25 or hl1 > Lhi - 0.25 or F.edge(hb, False) < F.edge(Lot, False) + 0.25 or F.edge(hb, True) > F.edge(Lot, True) - 0.25:
                return no("points:housing_breaks_the_face")
        sweep_exit = union([exit_closed, exit_open])
        sweep_door = union([door_closed, door_open])
        # ---- timing --------------------------------------------------------------------------
        a_lip = a_far - 0.5
        v_lip = min(C.run_speed(v_lu, a_lip - a_lu), C.CAPS[2])
        if C.reach(v_lip, dy) * C.JUMP_MARGIN < gap + 1.0:
            return no("points:exit_jump_out_of_reach")
        air = (gap + 1.5) / max(v_lip, 1.0)
        t_piece = C.run_time(v0, a_lip - a_land) + air + C.run_time(v_lip, 2.0)
        window = sj["t"] - st["t"]
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_lip, 20.0)
        if t_save < max(SAVE_MIN, 0.08 * window):
            return no("points:t_save")
        if window - t_piece < 1.2:
            return no("points:side_door_not_1.2s_slower")
        # ---- readability: from the line-up, the door's Rush ghost and the exit panel ---------------
        eye = F.xz(a_lu, lat)
        eye = (eye[0], y0 + 1.7, eye[1])
        dg = F.xz((d0 + d1) / 2, face_in)
        eg = F.xz(a_p0, lat)
        if a_lu < d1:
            if not sight_clear(eye, (dg[0], y0 + DOOR_H / 2, dg[1]), ctx.masses, skip={P.bld}):
                return no("points:door_ghost_hidden")
        if not sight_clear(eye, (eg[0], y0 + 2.0, eg[1]), ctx.masses, skip={P.bld}):
            return no("points:exit_panel_hidden")
        # ---- the bot's line ----------------------------------------------------------------------
        b_near = F.edge(Cs, False)
        lu = F.xz(a_lu, lat)
        pre = F.xz(a_p0 - 2.0, lat)
        lip = F.xz(a_lip, lat)
        land = F.xz(b_near + 1.5, lat)
        ex = F.xz(b_near + 3.5, lat)
        g = active
        wps = [[round(lu[0], 2), round(y0, 2), round(lu[1], 2), {"gear": g}],
               [round(pre[0], 2), round(y0, 2), round(pre[1], 2), {"gear": g}],
               [round(lip[0], 2), round(y0, 2), round(lip[1], 2), {"gear": g, "jump": True}],
               [round(land[0], 2), round(Cs.h, 2), round(land[1], 2), {"gear": g}],
               [round(ex[0], 2), round(Cs.h, 2), round(ex[1], 2), {"gear": g}]]
        # floor tracks (dressing, no collision) under each sliding panel: they read as "this moves"
        tracks = []
        if variant == "slide":
            t0, t1 = F.lat_range(sweep_exit)
            tracks.append(F.box(a_p0 + 0.1, a_p0 + T - 0.1, t0, t1, y0, y0 + 0.02))
            tracks.append(F.box(min(d0, F.edge(door_open, False)), max(d1, F.edge(door_open, True)),
                                min(d_lat) + 0.1, max(d_lat) - 0.1, y0, y0 + 0.02))
        pid = f"points_{P.id}_{Cs.id}"
        morphs = [{"id": pid + "_exit", "size": _size(exit_closed), "surface": SURF[variant],
                   "poses": {"0": _pose(exit_closed), "1": _pose(exit_closed), "2": _pose(exit_open)}},
                  {"id": pid + "_door", "size": _size(door_closed), "surface": SURF[variant],
                   "poses": {"0": _pose(door_open), "1": _pose(door_open), "2": _pose(door_closed)}}]
        assert _same(exit_closed, exit_open) and _same(door_closed, door_open)
        housed = [exit_open, door_open]
        all_boxes = [exit_closed, exit_open, door_closed, door_open, sweep_exit, sweep_door]
        gname = ["Still", "Drift", "Rush"]
        mtxt = {"slide": "concrete panels in floor tracks", "drop": "steel portcullis plates"}[variant]
        return {"kind": self.kind, "variant": variant, "moment": "run-up", "motion": self.motion[variant], "space": self.space[variant],
                # A and B are both the passage: the active pose stands in its floor (test_setpieces' rest check);
                # the landing is "land"
                "A": P.id, "B": P.id, "land": Cs.id, "n": F.n, "lat": lat, "active": active, "arrival": arrival,
                "morphs": morphs,
                # clear: what other lines must keep off. The side door's Rush panel is left out: the safe
                # line goes through that door, in Drift, by design (safe_hold).
                "boxes": {"all": all_boxes, "sweep": [sweep_exit, sweep_door],
                          "clear": [exit_closed, exit_open, sweep_exit, door_open]},
                "housed": housed, "active_boxes": [door_closed], "housings": [],
                # the planner sees every pose but the door panel's (that one shuts the safe line's door in Rush)
                "extra_masses": [(b.rect(), [(b.y0, b.y1)]) for b in (exit_closed, exit_open, sweep_exit, door_open)],
                "door": F.box(d0, d1, min(face_in, face_in + side * wall), max(face_in, face_in + side * wall), y0, y0 + DOOR_H),
                "safe_hold": arrival, "tracks": tracks,
                "rests": [("floor", a_p0, a_p0 + T, y0), ("floor", d0, d1, y0)],
                "wps": wps, "exit": (Cs.id, ex, v_lip, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": (lu[0], y0 + 1.7, lu[1]), "ghost": (dg[0], y0 + DOOR_H / 2, dg[1]),
                "hero": (PW + 2 * KEY) * (top - y0) + (d1 - d0) * DOOR_H, "gap": gap, "dy": dy,
                "lead": lead, "v_lineup": v_lu, "v_entry": v0, "a_shift": a_sh - a_land, "cut": None,
                "intent": {"entry": f"You come into an open storey in {gname[arrival]}; {mtxt}: one shuts the far exit, "
                                    f"a {gname[active]} ghost shuts the side door {d0 - a_land:.0f} m in.",
                           "decision": f"Build speed down the storey and turn up to {gname[active]} {lead:.0f} m before the far panel, "
                                       f"or take the side door in {gname[arrival]}.",
                           "hero": "The panels cross as you sprint at them: the far exit opens and you go straight out of the "
                                   f"building into a {gap:.0f} m jump to the roof below."}}

    def modules(self):
        import module_surfs     # (the interior modules: tools/procgen/module_surfs.py)
        return module_surfs.POINTS

    def fixtures(self):
        from fixtures import passage_lots
        return [("points 36 m storey", passage_lots(), "points"),
                ("points into a long street", passage_lots(gap=11.5, dy=-4.5, length=40.0), "points"),
                ("points door on the right", passage_lots(side=-1, tall=False), "points")]


def S_band(c, st):
    return c.surf[st["sid"]].band
