"""The Piston (docs/GEAR_KIT.md #3): drop off a high roof over a street too wide to clear, turn down
to Drift in the air, and a pad rises to catch you level with the floor across (an open storey's
sill, or a lower roof's lip). Owner: keep the trade, a mid-air downshift clamps you to Drift's top
speed (down_clamp) and shortens the jump; the pad sits under that shorter arc.

You arrive in Rush (the fit asks for it: a Drift arrival finds the pad already up, no decision).
Hold Rush and the pad stays down: the street is wider than a Rush arc reaches at the floor's
height, so you hit B's face and fall to the pad's retracted top deep in the street (alive, off the
line; turning down there rides you up, slowly). Shift on the run-up and it works too, a little
slower; on a Rush-only lip (A.band == 2) only the air shift does.

Variants (owner: "im worried set pieces will feel samey"):
  column  a telescoping ram stands in the street on its sleeve (a steel footing down into the
          dark); the pad rides on it, and in Drift its far end rests keyed 0.6 m into B's sill.
          The ram is a second morph (it telescopes out of the sleeve with the pad).
  rail    the pad is a lift car on B's own face: two steel rails run up the face either side of
          it, a knee block under its far end rides them, and at rest it sits on a foot bracket
          between the rails. In Drift its far end is keyed into B's lip. No street footprint.
Safe line: the original way round (any gear); neither pose nor the rise ever covers it.
Slot type (the lead's reserve-first generator): vertical drop, a 4-8 m drop across a street of
about reach(15.6, -drop) + 0.8 to 20 m onto a floor (passage sill or roof) the main line reaches
the slow way."""
import math

import city as C
from setpieces import (no, LEAD_MIN, LEAD_S, SAVE_MIN, Box, Frame, Kind, SHIFT_V, approach_ok, arrival_gear, lat_choices,
                       line_hull, register, sight_clear)

W = 4.0             # pad width (across the travel)
THICK = 0.8         # pad thickness
KEY = 0.6           # the pad's far end keyed into B's sill / lip
RISE_MAX = 7.0      # the pad's travel (deeper reads as a fall; less and Rush lands on it)
RISE_MIN = 4.5
V_DRIFT = C.CAPS[1]             # a downshift clamps to Drift's top (14)
V_HOLD = C.V_MAX + 0.5          # the fastest Rush a runner brings to the lip (full flow + slack)
HOLD_MARGIN = 0.8   # m a held-Rush arc falls short of B's face at the floor's height
EARLY = 3.0         # m a sloppy takeoff lands short of the ace's (jumps 0.7-2.8 m before the lip)
PAD_MAX = 9.5       # longest pad
RAM = 1.8           # the column's ram, square
SLEEVE = 2.6        # its sleeve
RAIL = 0.5          # rail section
SURF = {"column": "steel", "rail": "plates"}


def _pad(F, a0, a1, lat, top):
    return F.box(a0, a1, lat - W / 2, lat + W / 2, top - THICK, top)


def _centre(b):
    return [round((b.x0 + b.x1) / 2, 3), round((b.y0 + b.y1) / 2, 3), round((b.z0 + b.z1) / 2, 3)]


def _size(b):
    return [round(b.x1 - b.x0, 3), round(b.y1 - b.y0, 3), round(b.z1 - b.z0, 3)]


def _morph(mid, up, down, active, surface):
    """One box morph from its two poses (up in the active gear, down in the others: Redline has
    none and falls back to Rush's)."""
    return {"id": mid, "size": _size(up), "surface": surface,
            "poses": {str(d): {"pos": _centre(up if d == active else down), "rot": [0.0, 0.0, 0.0]} for d in (0, 1, 2)}}


@register
class Piston(Kind):
    kind = "piston"
    variants = ("column", "rail")
    motion = {"column": "rise", "rail": "rise"}
    space = {"column": "street", "rail": "facade"}

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        A, B = S[st["sid"]], S[sj["sid"]]
        if A.bld is None or B.bld is None or A.bld == B.bld:
            return []
        if A.kind not in ("roof", "terrace", "deck") or B.kind not in ("passage", "roof", "terrace", "deck"):
            return []
        dd = A.h - B.h
        if not 4.0 <= dd <= 8.0:
            return []
        f = C.facing(A, B, min_over=W + 2.0)
        if f is None:
            return []
        gap = f[0]
        F = Frame(f[3])
        a_lip, b_near = F.edge(A, True), F.edge(B, False)
        if abs((b_near - a_lip) - gap) > 0.05:
            return []
        # The street: wider than a held Rush arc reaches at B's floor, and the pad (from the
        # earliest Drift landing to B's sill) no longer than PAD_MAX.
        d_drift = C.reach(V_DRIFT, -dd)
        if gap < C.reach(V_HOLD, -dd) + HOLD_MARGIN:
            no("piston:street_narrow_rush_lands")
            return []
        a_p0 = a_lip + d_drift - EARLY
        if b_near + KEY - a_p0 > PAD_MAX:
            no("piston:street_wide_pad_long")
            return []
        lo_h = min(L.h for L in c.lots if getattr(L, "kind", "building") == "building")
        rise = min(RISE_MAX, B.h - THICK - (lo_h - 10.0) - 0.1)
        if rise < RISE_MIN:
            no("piston:street_shallow")
            return []
        window = sj["t"] - st["t"]
        detour = line_hull(c, ctx.stops, i, j)
        out = []
        for variant in self.variants:
            for lat in lat_choices(F, A, B, W / 2 + (RAIL + 0.1 if variant == "rail" else 0.0)):
                p = self._at(ctx, st, sj, A, B, F, gap, dd, a_lip, b_near, a_p0, rise, lat, variant, window, detour, lo_h)
                if p is not None:
                    out.append(ctx.finish(p, i, j))
                    break
        return out

    def _at(self, ctx, st, sj, A, B, F, gap, dd, a_lip, b_near, a_p0, rise, lat, variant, window, detour, lo_h):
        c = ctx.c
        lead = LEAD_MIN
        ap = None
        for _ in range(3):
            ap = approach_ok(c, st, F, a_lip - 0.5 - lead, lat, lead)
            if ap is None:
                return no("piston:ap_is_none")
            need = max(LEAD_MIN, LEAD_S * min(ap[1], 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        lu, v_lu = ap
        arrival = arrival_gear(c, st, v_lu)
        v_lip = C.run_speed(v_lu, lead + 0.5)
        if arrival != 2 or v_lip < SHIFT_V[2]:
            return no("piston:not_rush_at_the_lip")
        active = 1
        # ---- the pad: up (Drift) flush with B's floor, keyed KEY into it; down `rise` lower ----
        a_p1 = b_near + KEY
        up = _pad(F, a_p0, a_p1, lat, B.h)
        down = _pad(F, a_p0, a_p1, lat, B.h - rise)
        morphs = []
        housings = []
        moving = [up, down]
        if variant == "column":
            a_m = (a_p0 + b_near) / 2           # the ram stands under the pad's street part
            L_ram = rise + 1.2
            ram_up = F.box(a_m - RAM / 2, a_m + RAM / 2, lat - RAM / 2, lat + RAM / 2, up.y0 - L_ram, up.y0)
            ram_dn = F.box(a_m - RAM / 2, a_m + RAM / 2, lat - RAM / 2, lat + RAM / 2, down.y0 - L_ram, down.y0)
            sleeve = F.box(a_m - SLEEVE / 2, a_m + SLEEVE / 2, lat - SLEEVE / 2, lat + SLEEVE / 2, lo_h - 30.0, down.y0 - 0.3)
            if a_m - SLEEVE / 2 < a_lip + 0.8:
                return no("piston:column_against_A")
            housings.append(sleeve)
            morphs.append(_morph(f"piston_{A.id}_{B.id}", up, down, active, SURF[variant]))
            morphs.append(_morph(f"piston_ram_{A.id}_{B.id}", ram_up, ram_dn, active, "steel"))
            moving += [ram_up, ram_dn]
            supports = {"pad_on_ram": (ram_up, ram_dn), "ram_in_sleeve": sleeve}
        else:
            # rails up B's face either side of the pad, a knee under its far end riding them, a
            # foot bracket the knee sits on at rest
            k0 = b_near - 3.0
            knee_up = F.box(k0, b_near, lat - W / 2, lat + W / 2, up.y0 - 1.4, up.y0)
            knee_dn = F.box(k0, b_near, lat - W / 2, lat + W / 2, down.y0 - 1.4, down.y0)
            for s in (-1, 1):
                l0 = lat + s * (W / 2 + 0.05)
                l1 = l0 + s * RAIL
                housings.append(F.box(b_near - 1.2, b_near, min(l0, l1), max(l0, l1), lo_h - 30.0, B.h))
            foot = F.box(k0, b_near, lat - W / 2, lat + W / 2, knee_dn.y0 - 0.6, knee_dn.y0)
            housings.append(foot)
            morphs.append(_morph(f"piston_{A.id}_{B.id}", up, down, active, SURF[variant]))
            morphs.append(_morph(f"piston_knee_{A.id}_{B.id}", knee_up, knee_dn, active, "plates"))
            moving += [knee_up, knee_dn]
            supports = {"pad_on_knee": (knee_up, knee_dn), "knee_on_foot": foot}
        sweep = [Box(min(b.x0 for b in moving), min(b.y0 for b in moving), min(b.z0 for b in moving),
                     max(b.x1 for b in moving), max(b.y1 for b in moving), max(b.z1 for b in moving))]
        all_boxes = moving + sweep + housings
        if any(b.hits(h, 0.6, 0.0) for b in moving + sweep + housings for h in detour):
            return no("piston:on_the_safe_line")
        # ---- timing: run-in, the air, the pad to the exit (all at the clamp) ------------------
        d_land = C.reach(V_DRIFT, -dd)
        t_air = d_land / V_DRIFT
        a_exit = b_near + 2.5
        t_piece = (C.run_time(st["v"], math.dist(st["p"], lu)) + C.run_time(v_lu, lead + 0.5) + t_air
                   + C.run_time(V_DRIFT, a_exit - (a_lip + d_land)))
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(V_DRIFT, 20.0)
        if t_save < max(SAVE_MIN, 0.08 * window):
            return no("piston:t_save")
        # ---- the ghost (the risen pad) reads from the lip ----------------------------------
        gx, gz = F.xz((a_p0 + a_p1) / 2, lat)
        ghost = (gx, B.h + 0.1, gz)
        # (a floor under the lip shows as you come to it, like the Reach's drop deck: from 1.5 m
        # before the lip, over it)
        e4 = F.xz(a_lip - 1.5, lat)
        eye = (e4[0], A.h + 1.7, e4[1])
        if not sight_clear(eye, ghost, ctx.masses, skip=()):
            return no("piston:ghost_hidden")
        # ---- the bot's line: Rush to the lip, jump, Drift once airborne ------------------------
        lip = F.xz(a_lip - 0.5, lat)
        land = F.xz(a_lip + d_land - 1.0, lat)     # (the bot takes off ~0.5 m short: lands 12.3-13 m out at 5 m)
        ex = F.xz(a_exit, lat)
        ex2 = F.xz(b_near + 6.0, lat)
        wps = [[round(lu[0], 2), round(A.h, 2), round(lu[1], 2), {"gear": arrival}],
               [round(lip[0], 2), round(A.h, 2), round(lip[1], 2), {"gear": arrival, "jump": True}],
               [round(land[0], 2), round(B.h, 2), round(land[1], 2), {"gear": active, "air": True}],
               [round(ex[0], 2), round(B.h, 2), round(ex[1], 2), {"gear": active}],
               [round(ex2[0], 2), round(B.h, 2), round(ex2[1], 2), {"gear": active}]]
        into = "the open storey" if B.kind == "passage" else "the lower roof"
        gname = ["Still", "Drift", "Rush"]
        return {"kind": self.kind, "variant": variant, "moment": "mid-jump", "motion": self.motion[variant],
                "space": "through" if B.kind == "passage" and variant == "column" else self.space[variant],
                "A": A.id, "B": B.id, "n": F.n, "lat": lat, "active": active, "arrival": arrival,
                "morphs": morphs,
                "boxes": {"all": all_boxes, "sweep": sweep, "clear": moving + housings},
                "housed": [down], "active_boxes": [up], "on_piers": True, "rest_on": ("B",),
                "supports": supports, "housings": housings,
                "extra_masses": [(b.rect(), [(b.y0, b.y1)]) for b in all_boxes],
                "rests": [("B", b_near, a_p1, B.h)],
                "wps": wps, "air_wp": 2, "exit": (B.id, ex, V_DRIFT, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": (lu[0], A.h + 1.7, lu[1]), "ghost": ghost, "hero": (a_p1 - a_p0) * W, "gap": gap, "dd": dd,
                "rise": rise, "lead": lead, "v_lineup": v_lu, "pad": [round(a_p0 - a_lip, 2), round(a_p1 - a_lip, 2)],
                "intent": {"entry": f"A high roof over a {gap:.0f} m street; {into} across sits {dd:.1f} m down, "
                                    + ("a pad on a telescoping ram stands low in the street, its Drift ghost up at the sill."
                                       if variant == "column" else
                                       "a lift car hangs low on the far face between two rails, its Drift ghost up at the lip."),
                           "decision": f"You arrive in {gname[arrival]}: take off, then turn down to {gname[active]} in the air "
                                       "(the clamp shortens your arc onto the risen pad). Hold Rush and you fall.",
                           "hero": "The pad punches up under you mid-fall; you land level with the floor and run in."}}

    def checks(self, p, fx):
        """The Piston's own gate checks (test_setpieces.py runs a kind's checks() if it has one)."""
        out = []
        dd, gap = p["dd"], p["gap"]
        up, down = p["active_boxes"][0], p["housed"][0]
        sup = p["supports"]
        if p["variant"] == "column":
            ram_up, ram_dn = sup["pad_on_ram"]
            sl = sup["ram_in_sleeve"]
            out.append(("the pad sits on its ram in both poses", abs(ram_up.y1 - up.y0) < 0.01 and abs(ram_dn.y1 - down.y0) < 0.01, ""))
            out.append(("the ram stays >= 0.9 m in its sleeve", min(ram_up.y0, ram_dn.y0) >= sl.y0 and sl.y1 - ram_up.y0 >= 0.9 - 1e-6,
                        f"{sl.y1 - ram_up.y0:.2f}"))
        else:
            ku, kd = sup["pad_on_knee"]
            foot = sup["knee_on_foot"]
            out.append(("the car sits on its knee in both poses", abs(ku.y1 - up.y0) < 0.01 and abs(kd.y1 - down.y0) < 0.01, ""))
            out.append(("the knee rests on the foot bracket", abs(foot.y1 - kd.y0) < 0.01, ""))
        out.append(("a held Rush arc falls short of B at its floor", C.reach(V_HOLD, -dd) + HOLD_MARGIN <= gap + 1e-6,
                    f"{C.reach(V_HOLD, -dd):.2f} + {HOLD_MARGIN} vs {gap:.2f}"))
        lo, hi = p["pad"]
        out.append(("the pad covers every Drift landing (sloppy to Rush-late)",
                    lo <= C.reach(V_DRIFT, -dd) - EARLY + 0.01 and hi >= gap, f"pad {lo}..{hi}"))
        out.append(("the lip flag holds Rush through the jump, the air flag turns to Drift",
                    p["wps"][1][3] == {"gear": 2, "jump": True} and p["wps"][p["air_wp"]][3] == {"gear": 1, "air": True}, ""))
        out.append(("Redline has no pose (falls back to Rush's)", all(set(m["poses"]) == {"0", "1", "2"} for m in p["morphs"]), ""))
        return out

    def modules(self):
        """Its module specs (docs/GEAR_BEATS.md "Module API"; modules.load_specs collects them)."""
        return {"piston_drop": lambda: piston_module("piston_drop", 16.0, 5.0),     # the column fixture's street
                "piston_wide": lambda: piston_module("piston_wide", 17.5, 5.0)}     # wider, a longer pad

    def fixtures(self):
        from fixtures import drop_lots
        # (a long A: the in-game fixture's bot runs up from rest into Rush before the line-up)
        return [("piston column 16 m / 5 m", drop_lots("column", gap=16.0, dd=5.0, depth_a=110.0), "piston"),
                ("piston rail 17 m / 6 m", drop_lots("rail", gap=17.0, dd=6.0, depth_a=110.0), "piston")]


# ---- the module (module-first composition, tools/procgen/modules.py) ---------------------------
MOD_DOC = """The Piston as a module (docs/GEAR_BEATS.md, module-first; the kind is tools/procgen/pieces/piston.py).

Its fixture (fixtures.drop_lots: a 16-17 m street, the sill 5-6 m under A, the way round a side deck
and ONE climb) saved only 0.59 s in the bot (tests/gear_piston). The variant here keeps the street,
the pad, the shift and the fast line exactly, and builds the way round as the street modules do:
TWO climbs (the deck a storey lower, a step block at its end). Measured on its fixture maps
(gen_piston_fixture.py --climbs 2, the frame-stepped bot): column 10.55 s vs safe 11.84 s (-1.29 s),
rail 10.62 vs 11.91 (-1.29 s); hold +1.74 / +1.67 s; sloppy 8/8 on the fast line.

    l 43 +----------------------------- Xhi (filler) ------------------------------+
    l 29 | Xw (filler) | wing |  D  deck, sill - 6.5 (runs on beside A)  | E sill-3.5 |
    l 18 +-------------+------+-------------------------------+--------+-----+      |
         |            A  (run-in, the pad lane)               | street |   B        |  (sill: A - dd)
    l  0 +----------------------------------------------------+ (pad)  |            |
    l-14 +----------------------------- Xlo (filler) ------------------------------+
       a -60         -44    -30                               0       gap         gap+30

Every move of the way round runs along the travel (a drop off A's side onto a 6 m deck asks a 90
deg turn at 15 m/s the move search doesn't make): the line steps over from A onto the wing (level),
runs off the wing's end onto the deck (11.5 m down: it lands ~23 m on), runs it, climbs E, climbs B.
The street at the pad's lateral is open to the dark (the column's sleeve and the rails go down into
it). The filler behind the wing: the line comes onto A first. The proxy (gone before the
re-search): a low catwalk at A's height across the street on the pad lane, dropped off onto B (a
catwalk that drops: B is a storey down)."""
MA_W = 18.0          # A's width: the pad lane and its rails
WING = (18.0, 29.0)  # the wing and the deck's lateral (11 m: room to turn onto the travel off the step-over)
MB_W = 35.0          # B across A and the deck (the climb off E comes up its face)
LANE = 9.0           # the pad lane's middle: the proxy


def piston_module(name, gap=16.0, dd=5.0, depth_a=60.0, depth_b=30.0):
    """The Piston's module (MOD_DOC): arrival Rush (the fit asks for it)."""
    import modules as M
    sill = -dd
    lots = [
        ("A", -depth_a, 0.0, 0.0, MA_W, 0.0, "building"),
        ("W", -44.0, -30.0, WING[0], WING[1], 0.0, "building"),
        ("D", -29.5, gap - 5.0, WING[0], WING[1], sill - 6.5, "building"),
        ("E", gap - 5.0, gap, WING[0], WING[1], sill - 3.5, "building"),
        ("B", gap, gap + depth_b, 0.0, MB_W, sill, "building"),
        ("Xw", -depth_a, -44.0, WING[0], WING[1], 0.0, "filler"),
        ("Xlo", -depth_a, gap, -M.GUARD, 0.0, 0.0, "filler"),
        ("Xhi", -depth_a, gap, WING[1], WING[1] + M.GUARD, 0.0, "filler"),
    ]
    # the proxy: a LOW catwalk across the street on the pad lane (B is a storey down: it drops)
    proxies = [("bridge", 0.3, gap - 0.3, LANE - 1.2, LANE + 1.2, 0.0, None, True)]
    return M.Spec(name, "piston", lots, proxy=(0.3, gap - 0.3, LANE - 1.2, LANE + 1.2), arrival=2,
                  slow=["W", "D", "E"], proxies=proxies)
