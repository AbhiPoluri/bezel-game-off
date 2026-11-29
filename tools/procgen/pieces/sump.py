"""The Sump (docs/GEAR_KIT.md 9): the city's one Still piece, a deliberate downshift trade. The main line
runs at a plant hall that blocks it and climbs over. Under the hall runs an open storey; at A's lip a
roof plate in a guide shaft covers its mouth. Turn all the way down to Still (clamped to 10 m/s, the
biggest speed sacrifice in the game) and the plate sinks: you drop into the passage, run under the
hall, and turn up to Drift once you're clear of the plate. Owner: Still at most once per city, as a
deliberate downshift trade, never forced: the safe line (over the hall) never needs Still.

Variants (chosen by the site):
  drop   the plate sinks flat to the passage floor (a guide shaft 9 m long): you run off the rim and
         drop a storey onto it
  ramp   the plate's far end sinks to the passage floor, its near end stays at roof level on its
         hinge pins: a ramp down into the passage, no fall

Mounting (owner: nothing floats): the plate runs in a shaft cut in A's roof at the lip, between four
steel guide columns standing on the shaft floor and 0.9 m proud of the roof (the tell you read from
the line-up; the Still ghost is down in the shaft). Flush (Drift/Rush) it fills the shaft; its far
end runs 0.6+ m into the passage mouth's top. Still: drop rests on the shaft floor and the passage
sill; ramp rests on its near pins and the sill.

The site (a reserve slot, the generator's open-storey idiom: no carving): A a roof whose far edge
meets the hall lot H (gap <= 0.6 m); P a "passage" surface right through H along the travel, its
floor DROP_MIN..DROP_MAX under A's roof, its clear height (P.slot_h, default SLOT_H) no more than
0.7 m over A's roof (nothing at roof level runs or slides in); H standing more than two climbs over A (RISE_MIN: it
blocks the line, the main line climbs over); the exit B (the stop the fit ends on) beyond the hall at P's
floor or up to 4 m under it. The builder leaves the shaft (piece["voids"]) open and the passage
open: see piece["voids"], piece["housings"] (the columns and the shaft floor)."""
import math

import city as C
from setpieces import (no, LEAD_MIN, LEAD_S, SAVE_MIN, Frame, Kind, approach_ok, arrival_gear, inside_mass, line_hull,
                       poses_for, register, sight_clear, slab_boxes, slab_pose, union)

W = 4.0               # plate width
THICK = 0.8
SHAFT_CLEAR = 0.15    # plate edge to shaft wall, each side
COL = 0.35            # guide column section
COL_PROUD = 0.9       # columns stand this far over the roof
DROP_MIN, DROP_MAX = 3.6, 4.8
SLOT_H = 4.5          # an open storey's clear height when the surface doesn't say (city_build)
L_DROP = 9.0          # drop: shaft length (at 10 m/s a runner falls 2.2 m, under the mouth, in 5.4 m)
TH_RAMP = math.radians(22.0)
# Measured in the bot (tools/procgen/sump_map.py, Still capped by flow_band_cap, 24 m hall): the fast line
# against the way over by two climbs (6.4 m) saved 0.39 s, by three (9.6 m) 1.25 s; hall length barely
# moves it (24 m and 32 m both 0.39 s over two climbs). So the hall must take three climbs to get over.
RISE_MIN = 2 * C.CLIMB_MAX + 0.1
HALL_MIN = 20.0       # a passage you can rebuild speed in (the plan model overrates short ones)
SILL = 0.6            # the Still pose's far end on the passage sill
STILL = 0
SURF = {"drop": "plates", "ramp": "plates"}


def _t_still(d):
    """Seconds to run d m in Still: the downshift clamps you to its cap, and the cap holds."""
    return d / C.CAPS[STILL]


@register
class Sump(Kind):
    kind = "sump"
    variants = ("drop", "ramp")
    motion = {"drop": "sink", "ramp": "sink"}
    space = {"drop": "through", "ramp": "through"}
    max_per_city = 1      # Still pieces per city (GEAR_KIT variety rule 2); setpieces.pick enforces it
    active_gear = STILL

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        A, X = S[st["sid"]], S[sj["sid"]]
        if A.bld is None or X.bld is None or A.bld == X.bld:
            return []
        if A.kind not in ("roof", "terrace", "deck"):
            return []
        if not any(s.get("e") is not None and s["e"]["move"] == "climb" for s in ctx.stops[i + 1:j + 1]):
            return []           # the main line goes over: a climb between A and the exit
        window = sj["t"] - st["t"]
        detour = line_hull(c, ctx.stops, i, j)
        out = []
        for P in S:
            if P.kind != "passage" or P.bld in (None, A.bld, X.bld):
                continue
            hall = c.lots[P.bld]
            f = C.facing(A, P, min_over=W + 1.0)
            if f is None:
                continue
            gap, n = f[0], f[3]
            if gap > 0.6:
                continue
            drop = A.h - P.h
            if not DROP_MIN <= drop <= DROP_MAX:
                continue
            if hall.h - A.h < RISE_MIN:
                continue                # the way over isn't dear enough to pay for Still (three climbs)
            if P.h + getattr(P, "slot_h", SLOT_H) > A.h + 0.7:
                continue                # a runner at roof level could slide into the mouth
            F = Frame(n)
            a_lip, p_near, p_far = F.edge(A, True), F.edge(P, False), F.edge(P, True)
            if p_far - p_near < HALL_MIN or abs(p_far - F.edge(hall, True)) > 0.05 or abs(p_near - F.edge(hall, False)) > 0.05:
                continue                # the open storey runs right through the hall, along the travel
            x_near = F.edge(X, False)
            if not -0.05 <= x_near - p_far <= 2.5 or not -4.0 <= X.h - P.h <= 0.3 or hall.h - X.h > C.DROP_MAX:
                continue                # the exit: straight out of the passage, level or a drop
            # the line: down the middle of the passage, the shaft inside A with a rim each side
            l0, l1 = F.lat_range(P)
            lat = (l0 + l1) / 2
            if (l1 - l0) < W + 0.6:
                continue
            al0, al1 = F.lat_range(A)
            xl0, xl1 = F.lat_range(X)
            half_sh = W / 2 + SHAFT_CLEAR
            if lat - half_sh - COL - 0.6 < al0 or lat + half_sh + COL + 0.6 > al1 or not xl0 + 1.0 <= lat <= xl1 - 1.0:
                continue
            for variant in self.variants:
                p = self._at(ctx, st, sj, A, P, X, hall, F, drop, a_lip, p_far, lat, variant, window, detour)
                if p is not None:
                    out.append(ctx.finish(p, i, j))
        return out

    def _at(self, ctx, st, sj, A, P, X, hall, F, drop, a_lip, p_far, lat, variant, window, detour):
        c = ctx.c
        # ---- the plate and its shaft ---------------------------------------------------------------
        if variant == "drop":
            Ls = L_DROP
            Lp = Ls + SILL                           # flush and sunk: the same horizontal plate
        else:
            Ls = max(drop / math.tan(TH_RAMP), L_DROP)
            Lp = math.sqrt((Ls + SILL) ** 2 + drop ** 2)   # rigid: its sunk span reaches the sill
        s0 = a_lip - Ls                              # the shaft's near rim (along)
        if s0 < F.edge(A, False) + 2.0:
            return no("sump:shaft_off_A")
        half_sh = W / 2 + SHAFT_CLEAR
        # flush (Drift / Rush): top at A's roof from the near rim, far end in the mouth's top
        housed = slab_pose(F, s0 + Lp / 2, lat, A.h, 0.0, THICK)
        h_in_a = F.box(s0, a_lip, lat - W / 2, lat + W / 2, A.h - THICK, A.h)
        h_in_hall = F.box(a_lip, s0 + Lp, lat - W / 2, lat + W / 2, A.h - THICK, A.h)
        # Still
        if variant == "drop":
            act = slab_pose(F, s0 + Lp / 2, lat, P.h, 0.0, THICK)
            act_boxes = slab_boxes(F, s0, s0 + Lp, lambda a: P.h, lat, W / 2, THICK)
            th = 0.0
        else:
            th = -math.atan2(drop, Ls + SILL)
            a1 = a_lip + SILL
            y_at = lambda a: A.h - drop * (a - s0) / (a1 - s0)
            act = slab_pose(F, (s0 + a1) / 2, lat, A.h - drop / 2, th, THICK)
            act_boxes = slab_boxes(F, s0, a1, y_at, lat, W / 2, THICK)
        # the shaft (left open by the builder), its floor (the Still pose's bearing) and columns
        shaft = F.box(s0 - 0.05, a_lip, lat - half_sh, lat + half_sh, P.h - THICK, A.h)
        floor = F.box(s0 - 0.05, a_lip, lat - half_sh, lat + half_sh, P.h - THICK - 1.0, P.h - THICK)
        cols = []
        for a_c in (s0 - COL, a_lip - COL - 0.05):
            for sg in (-1, 1):
                q0 = lat + sg * (W / 2 + 0.05)
                q1 = lat + sg * (W / 2 + 0.05 + COL)
                cols.append(F.box(a_c, a_c + COL, min(q0, q1), max(q0, q1), P.h - THICK, A.h + COL_PROUD))
        if not (inside_mass(h_in_a, ctx.masses) and inside_mass(h_in_hall, ctx.masses)):
            return no("sump:flush_plate_not_in_roof_and_mouth")
        if not inside_mass(floor, ctx.masses):
            return no("sump:shaft_floor_not_in_A")
        sweep = [union(act_boxes + [h_in_a, h_in_hall])]
        all_boxes = act_boxes + [h_in_a, h_in_hall] + sweep + cols
        # the way over (stops i..j) never crosses the shaft, the plate or the columns
        if any(b.hits(h, 0.6, 0.0) for b in all_boxes + [shaft] for h in detour):
            return no("sump:on_the_way_over")
        # ---- the line-up: Still before the rim, as late as the gate allows ------------------------
        lead = LEAD_MIN
        ap = None
        for _ in range(3):
            ap = approach_ok(c, st, F, s0 - 1.0 - lead, lat, lead)
            if ap is None:
                return no("sump:ap_is_none")
            need = max(LEAD_MIN, LEAD_S * min(ap[1], 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        lu, v_lu = ap
        arrival = arrival_gear(c, st, v_lu)
        if arrival < 1:
            return no("sump:arrives_in_still")      # no decision: it must be a downshift trade
        # ---- timing: Still from the line-up to clear of the plate, then Drift --------------------
        a_clear = s0 + Lp + 0.8                      # the runner past the flush pose's far end
        a_exit = p_far + 2.0
        t_still = _t_still(lead + 1.0 + (a_clear - s0))
        v_x = min(C.run_speed(C.CAPS[STILL], a_exit - a_clear), C.CAPS[1])
        t_piece = C.run_time(st["v"], math.dist(st["p"], lu)) + t_still + C.run_time(C.CAPS[STILL], a_exit - a_clear)
        if X.h < P.h - 0.3:
            t_piece += 0.2                           # a drop out of the passage
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_x, 20.0)
        if t_save < max(SAVE_MIN, 0.08 * window):
            return no("sump:t_save")
        # ---- the tell reads from the line-up: the flush plate between its proud columns -----------
        eye = (lu[0], A.h + 1.7, lu[1])
        gx, gz = F.xz(s0 + Ls / 2, lat)
        ghost = (gx, A.h + 0.1, gz)
        cx, cz = F.xz(a_lip - COL / 2, lat + W / 2 + 0.05 + COL / 2)
        if not (sight_clear(eye, ghost, ctx.masses) and sight_clear(eye, (cx, A.h + COL_PROUD - 0.1, cz), ctx.masses)):
            return no("sump:tell_not_in_sight")
        # ---- the bot's line -------------------------------------------------------------------------
        def w(a, y, g):
            x, z = F.xz(a, lat)
            return [round(x, 2), round(y, 2), round(z, 2), {"gear": g}]
        wps = [w(s0 - 1.0 - lead, A.h, STILL), w(s0 - 1.0, A.h, STILL)]
        if variant == "drop":
            wps.append(w(a_lip - 0.5, P.h, STILL))
        else:
            wps += [w(s0 + Ls * 0.5, A.h - drop * 0.5 * Ls / (Ls + SILL), STILL), w(a_lip - 0.5, P.h + drop * 0.5 / (Ls + SILL), STILL)]
        wps += [w(a_clear, P.h, STILL),             # in, clear of the plate: then up out of Still
                w(a_clear + 4.0, P.h, 1)]
        for a in (p_far - 1.0, a_exit):            # Drift and Rush share the flush pose: no pin (auto_up)
            x, z = F.xz(a, lat)
            wps.append([round(x, 2), round(P.h if a < p_far else X.h, 2), round(z, 2), {}])
        ext = [(b.rect(), [(b.y0, b.y1)]) for b in act_boxes + [h_in_a, h_in_hall] + cols]
        gname = ["Still", "Drift", "Rush"]
        return {"kind": self.kind, "variant": variant, "moment": "run-up", "motion": self.motion[variant],
                "space": self.space[variant], "A": A.id, "B": P.id, "n": F.n, "lat": lat,
                "active": STILL, "arrival": arrival, "still": True,
                "morphs": [{"id": f"sump_{A.id}_{P.id}", "size": F.size(Lp, W, THICK), "surface": SURF[variant],
                            "poses": poses_for(STILL, act, housed)}],
                "boxes": {"all": all_boxes, "sweep": sweep, "clear": act_boxes + [h_in_a, h_in_hall] + cols},
                "housed": [h_in_a, h_in_hall], "active_boxes": act_boxes,
                "housings": cols + [floor], "extra_masses": ext,
                "voids": [shaft], "passage": P.id, "hall": hall.id, "exit_sid": X.id,
                "rests": [("Ashaft", s0, s0 + 0.6, P.h if variant == "drop" else A.h), ("Psill", a_lip, a_lip + SILL, P.h)],
                "wps": wps, "exit": (X.id, F.xz(a_exit, lat), v_x, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": eye, "ghost": ghost, "hero": Lp * W, "drop": drop, "lead": lead, "v_lineup": v_lu,
                "theta": math.degrees(th), "shaft_len": Ls,
                "intent": {"entry": f"A roof run in {gname[arrival]} at a plant hall {hall.h - A.h:.1f} m tall that blocks the line; "
                                    "at its foot a roof plate sits flush between four steel guide columns.",
                           "decision": f"Turn all the way down to Still {lead:.0f} m before the plate (clamped to 10 m/s) and it "
                                       "sinks into the passage under the hall; or keep your speed and climb over.",
                           "hero": ("The roof drops out under your line and you fall a storey onto the sunk plate, "
                                    if variant == "drop" else "The plate tips down into a ramp and you run down it ")
                                   + "under the hall, turning up to Drift as you come out the far side."}}

    def checks(self, p, fx):
        """The Sump's own gate checks (test_setpieces.py runs a kind's checks if it has them)."""
        S = fx.c.surf
        A, P = S[p["A"]], S[p["passage"]]
        F = Frame(p["n"])
        act = sorted(p["active_boxes"], key=lambda b: F.edge(b, False))
        cols = [b for b in p["housings"] if b.y1 > A.h]
        floor = [b for b in p["housings"] if b.y1 <= P.h - THICK + 0.01]
        poses = p["morphs"][0]["poses"]
        ws = p["wps"][:-1] if p.get("rejoined") else p["wps"]     # (less setpieces' rejoin point)
        return [
            ("Still pose bears on the shaft floor (drop) or its near pins (ramp)",
             abs(act[0].y0 + 0.05 - (P.h - THICK)) < 0.01 if p["variant"] == "drop" else abs(act[0].y1 - A.h) < 0.01),
            ("Still pose's far end on the passage sill", abs(act[-1].y0 + 0.05 - (P.h - THICK)) < 0.6
             and F.edge(act[-1], True) - F.edge(P, False) >= SILL - 0.05),
            ("flush pose top at the roof", all(abs(b.y1 - A.h) < 0.01 for b in p["housed"])),
            ("four guide columns, on the shaft floor, proud of the roof", len(cols) == 4
             and all(abs(b.y0 - (P.h - THICK)) < 0.01 and b.y1 > A.h + 0.5 for b in cols)),
            ("the shaft floor is solid (inside A)", len(floor) == 1 and inside_mass(floor[0], fx.ctx.g.masses)),
            ("only Still moves it: Drift and Rush share the flush pose", poses["1"] == poses["2"] != poses["0"]),
            ("a downshift trade into Still (one per city)", p["active"] == STILL and p["arrival"] >= 1 and self.max_per_city == 1),
            ("the line holds Still to clear of the plate, then turns up", [w[3].get("gear") for w in ws][-3:] == [1, None, None]
             and all(w[3].get("gear") == STILL for w in ws[:-3])),
        ]

    def modules(self):
        """Its module specs (docs/GEAR_BEATS.md "Module API"; modules.load_specs collects them)."""
        return {"sump_drop": lambda: sump_module("sump_drop", 4.0, 8.0, 24.0),       # the proven fixture
                "sump_deep": lambda: sump_module("sump_deep", 4.5, 7.5, 30.0)}       # gate fixture 2: deeper, longer

    def fixtures(self):
        from fixtures import sump_site
        return [("sump 3.8 m under an 8.2 m hall (three climbs over)", sump_site(drop=3.8, rise=8.2, hall_len=24.0), "sump"),
                ("sump deep 4.4 m, long hall", sump_site(drop=4.4, rise=7.55, hall_len=30.0), "sump"),
                ("sump 4.2 m, generator slot 4.5 m", sump_site(drop=4.2, rise=7.6, hall_len=22.0, slot_h=4.5), "sump")]


# ---- the module (module-first composition, tools/procgen/modules.py) ---------------------------
MOD_DOC = """The Sump as a module (docs/GEAR_BEATS.md, module-first; the kind is tools/procgen/pieces/sump.py).

The proven fixture (tools/procgen/sump_map.py: drop 3.8 m, a hall 8.2 m over A and 24 m long, three
plant plinths up its face on a lane 8 m off the passage; the bot measured 1.22 s), pasted as lots in
a piece frame (travel a, lateral l; any of the four axis directions, mirrored either side):

    l 30 +----------------------+------+------+------------------------+-----------------+
         |  (open: street)      |  A2  |K1 K2 |                        |                 |
    l 19 |       +--------------+------+------+           H            |        B        |
         |       |              A          [shaft]==== passage P =====>|                 |
    l  0 +-------+---------------------------+------------------------+-----------------+
       a -48                  -22    -8 -4  0                       hall             hall+40

  A    the entry roof, 19 m wide: the shaft at its lip on the passage lane (l 9.5)
  A2   a wing of A (level) on the safe lane, in front of the plinths
  K1   plinth +2.5, K2 plinth +5.5 (4 m deep each, as the fixture's), then the hall H +8.0:
       the way over is three climbs, its roof 24 m, then the run-off onto B (12 m down)
  H    the plant hall, full width, with an open storey P right through it (l 7..12), its floor
       `drop` under A and its clear height `drop` (the mouth's top at A's roof: city_build keeps a
       passage's slot_h; at its 6 m default a runner holding Rush runs into the mouth at roof
       height and the trade is gone)
  B    the exit roof at the passage floor

Guards (filler lots, no roof: the street's dark) 14 m wide down both sides of the run-in, and
under the wing's run-up: with the alley a city roof is 17 m off A's side, past any move, so the
line comes onto A from behind, along the piece (8106: it jumped onto A from the side 15 m before
the lip and walked onto the wing, no straight run at the shaft).

Heights are multiples of 0.5 (heights() rounds a module's lots), so drop 4.0 / rise 8.0 stands for
the fixture's 3.8 / 8.2 (three climbs either way; the run-off is DROP_MAX, 12 m).

The proxy (the cheap crossing the lines are planned over, gone before the re-search): a floor of
the hall at A's height on the passage lane, walked onto off A's lip and dropped off onto B (a
catwalk can only walk, and B is a storey down)."""
PASS_L = (7.0, 12.0)          # the passage across the hall (5 m, as city.py's open storeys)
LANE = 9.5                    # its middle: the shaft and the fast line
MW = 30.0                     # the module's width (A + the safe lane's wing)
A_W = 19.0                    # A's width (the shaft's rims inside it)


def sump_module(name, drop=4.0, rise=8.0, hall=24.0, depth_a=48.0, depth_b=40.0, wing=14.0):
    """The Sump's module (MOD_DOC): arrival Rush, as its fixture was proven (sump_map.py)."""
    import modules as M
    steps = (2.5, 5.5) if rise >= 8.0 else (2.5, 5.0)     # three climbs, none over CLIMB_MAX
    lots = [
        ("A", -depth_a, 0.0, 0.0, A_W, 0.0, "building"),
        ("A2", -8.0 - wing, -8.0, A_W, MW, 0.0, "building"),
        ("K1", -8.0, -4.0, A_W, MW, steps[0], "building"),
        ("K2", -4.0, 0.0, A_W, MW, steps[1], "building"),
        ("H", 0.0, hall, 0.0, MW, rise, "building"),
        ("B", hall, hall + depth_b, 0.0, MW, -drop, "building"),
    ] + M.guards(-depth_a, 0.0, 0.0, MW) + [("Xw", -depth_a, -8.0 - wing, A_W, MW, 0.0, "filler")]
    surfaces = [("H", "passage", 0.0, hall, PASS_L[0], PASS_L[1], -drop, {"slot_h": drop})]
    # the proxy: a floor of the hall at A's height on the passage lane (B is a storey down: it drops)
    proxies = [("passage", 0.3, hall - 0.3, LANE - 1.2, LANE + 1.2, 0.0, "H", False)]
    return M.Spec(name, "sump", lots, proxy=(0.3, hall - 0.3, LANE - 1.2, LANE + 1.2), arrival=2,
                  slow=["A2", "K1", "K2", "H"], surfaces=surfaces, proxies=proxies)
