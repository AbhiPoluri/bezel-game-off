"""The Flip (docs/GEAR_KIT.md #5): one object, two readings. A facade ledge run breaks over a 10-16 m
slot between two towers whose faces line up. In Rush the object is a stair flight climbing out of
the slot onto a terrace shelf on the far face (the safe line: the terrace and its long way round);
in Drift and Still it folds flat into the slot, a plate flush with both faces, and you wall-run it
across onto the far ledge. You usually arrive in Rush: turn down to Drift on the run-up, before the
lip (the downshift clamps you to 14, which a wall-run keeps).

Variants (owner: "im worried set pieces will feel samey"):
  ramp    one steel slab: a ramp up to the terrace (Rush) / the plate (Drift); it folds about its
          wall edge (gear_config morph "pivot", in the body's own frame: scripts/dims/morphs/pivot.gd)
  treads  a flight of separate concrete treads (Rush, a real stair, 0.44 m risers) that each fold
          up into a tile of the plate (Drift): the treads fold into the plate

Poses: Still and Drift = the plate (keyed 1 m into both towers' faces: held at both ends, flush
with them, its face where the facade is); Rush = the stair (resting on A's ledge end and on the
terrace lip). Redline gets no pose (it shows Rush's). The plate is the active pose: the fold never
sweeps the runner, who shifts 10+ m before the lip.

Site (slot type "face"): stops i and j on two ledges on one face plane with a 10-16 m slot
between, nothing solid in the slot over the run (else Rush could wall-run the back), and a main
line stop k between them on a shelf on the far face 2-5.5 m above A (the terrace) whose near edge
is at the slot. The bot proof: tools/procgen/gen_flip_fixture.py."""
import math

import city as C
from setpieces import (no, LEAD_MIN, LEAD_S, SAVE_MIN, Frame, Kind, SHIFT_V, approach_ok, arrival_gear, inside_mass,
                       line_hull, mass_hits, register, sight_clear, slab_boxes, slab_pose, union)

W = 2.8            # the stair's width out from the face = the plate's height
THICK = 0.5
KEY = 1.0          # the plate runs this far into each tower's face
LAT_RUN = 0.75     # the runner's line off the face (a wall-run catches within ~1.05 m)
RISE = 0.44        # the treads' riser (gen_gear_demos stairs: the bot runs 0.42-0.44)
TH_MAX = math.radians(22.0)
SURF = {"ramp": "plates", "treads": "concrete"}
GN = ["Still", "Drift", "Rush"]


def _face_plane(s):
    """A ledge's face: (axis, sign, plane coordinate): the tower face it stands out from."""
    if s.face is None:
        return None
    ax, sg = s.face
    if ax == "z":
        return ("z", sg, s.z0 if sg > 0 else s.z1)
    return ("x", sg, s.x0 if sg > 0 else s.x1)


def _roll(F, fsg):
    """Euler degrees that stand a flat slab up into the face plane (about the travel axis), its
    wall edge at the bottom and its underside facing out (a shelf folded up about its wall edge)."""
    if F.ax == 0:
        return [-90.0 * fsg, 0.0, 0.0]
    return [0.0, 0.0, 90.0 * fsg]


def _pivot(F, fsg, w):
    """The hinge in the slab's own frame: the middle of its wall-side bottom edge (w wide)."""
    lat = -fsg * w / 2
    if F.ax == 0:
        return [0.0, -THICK / 2, round(lat, 3)]
    return [round(lat, 3), -THICK / 2, 0.0]


def _pose(F, a, lat, y, rot):
    x, z = F.xz(a, lat)
    return {"pos": [round(x, 3), round(y, 3), round(z, 3)], "rot": rot}


@register
class Flip(Kind):
    kind = "flip"
    variants = ("ramp", "treads")
    motion = {"ramp": "fold", "treads": "fold"}
    space = {"ramp": "facade", "treads": "facade"}

    def fit(self, ctx, i, j):
        c, S = ctx.c, ctx.S
        st, sj = ctx.stops[i], ctx.stops[j]
        A, B = S[st["sid"]], S[sj["sid"]]
        if A.kind != "ledge" or B.kind != "ledge" or A.face is None or A.face != B.face:
            return []
        fa, fb = _face_plane(A), _face_plane(B)
        if abs(fa[2] - fb[2]) > 0.3:
            return []
        f = C.facing(A, B)
        if f is None:
            return []
        gap, t, l, n, span, depth = f
        F = Frame(n)
        if (F.ax == 0) != (fa[0] == "z"):
            return []               # the slot runs along the face, not off it
        if not 10.0 <= gap <= 16.0:
            return []
        dy = B.h - A.h
        if not -1.5 <= dy <= 0.5:
            return []
        a_lip, b_near = F.edge(A, True), F.edge(B, False)
        if abs((b_near - a_lip) - gap) > 0.05:
            return []
        fsg, plane = fa[1], fa[2]
        # the terrace: a main-line stop between i and j, on the far face, 2-5.5 m up, at the slot
        k_t = None
        for k in range(i + 1, j):
            T = S[ctx.stops[k]["sid"]]
            if T.kind not in ("ledge", "terrace", "deck") or T.bld != B.bld:
                continue
            dh = T.h - A.h
            tn = F.edge(T, False)
            t0, t1 = F.lat_range(T)
            cover = min(t1, max(plane, plane + fsg * W)) - max(t0, min(plane, plane + fsg * W))
            if 2.0 <= dh <= 5.5 and abs(tn - b_near) <= 1.0 and cover >= 1.5:
                k_t = k
                break
        if k_t is None:
            return no("flip:no_terrace_at_the_slot")
        out = []
        for variant in self.variants:
            p = self._at(ctx, st, sj, ctx.stops[k_t], A, B, S[ctx.stops[k_t]["sid"]], F, gap, dy, a_lip, b_near,
                         fsg, plane, variant, i, j)
            if p is not None:
                out.append(ctx.finish(p, i, j))
        return out

    def _at(self, ctx, st, sj, sk, A, B, T, F, gap, dy, a_lip, b_near, fsg, plane, variant, i, j):
        c = ctx.c
        dh = T.h - A.h
        lat_run = plane + fsg * LAT_RUN
        lat_plate = plane - fsg * THICK / 2
        lat_stair = plane + fsg * W / 2
        # ---- the plate (Drift / Still): keyed KEY into both faces, flush with them -------------
        a0p, a1p = a_lip - KEY, b_near + KEY
        L = a1p - a0p
        yb = min(A.h, B.h) - 0.3
        keyA = F.box(a0p, a_lip - 0.05, plane - fsg * THICK, plane, yb, yb + W)
        keyB = F.box(b_near + 0.05, a1p, plane - fsg * THICK, plane, yb, yb + W)
        if not (inside_mass(keyA, ctx.masses) and inside_mass(keyB, ctx.masses)):
            return no("flip:plate_not_keyed_into_both_faces")
        # the slot is open over the run (nothing to wall-run in Rush, nothing in the stair's way)
        slot = F.box(a_lip + 0.2, b_near - 0.2, plane - fsg * 3.0, plane + fsg * (W + 0.5), yb - 1.5, T.h + 0.5)
        if mass_hits(slot, ctx.masses):
            return no("flip:slot_not_open")
        # ---- the stair (Rush): the same length, from A's ledge end up onto the terrace lip -----
        a1s = F.edge(T, False) + 0.6
        if dh >= L - 0.5:
            return no("flip:terrace_too_high")
        run = math.sqrt(L * L - dh * dh)
        a0s = a1s - run
        th = math.atan2(dh, run)
        if th > TH_MAX:
            return no("flip:stair_too_steep")
        if not a0s <= a_lip - 0.5 or a0s < F.edge(A, False) + 1.0:
            return no("flip:stair_foot_not_on_A")
        if F.edge(T, True) < a1s + 0.1:
            return no("flip:terrace_too_short")
        morphs, plate_boxes, stair_boxes = [], [], []
        if variant == "ramp":
            plate = _pose(F, (a0p + a1p) / 2, lat_plate, yb + W / 2, _roll(F, fsg))
            stair = slab_pose(F, (a0s + a1s) / 2, lat_stair, A.h + dh / 2, th, THICK)
            morphs.append({"id": f"flip_{A.id}_{B.id}", "size": F.size(L, W, THICK), "surface": SURF[variant],
                           "pivot": _pivot(F, fsg, W), "poses": {"0": plate, "1": plate, "2": stair}})
            plate_boxes = [F.box(a0p + (L * q / 4), a0p + (L * (q + 1) / 4), plane - fsg * THICK, plane, yb, yb + W)
                           for q in range(4)]
            stair_boxes = slab_boxes(F, a0s, a1s, lambda a: A.h + dh * (a - a0s) / run, lat_stair, W / 2, THICK)
        else:
            N = max(5, int(math.ceil((dh - 0.3) / RISE)) + 1)    # the first tread a 0.3 m step off A
            tl = L / N                            # each tread's length = its tile of the plate
            step = (run - tl) / (N - 1) if N > 1 else 0.0
            if step > tl or step < 0.9:          # each tread meets the next (a connected flight)
                return no("flip:treads_dont_overlap")
            for q in range(N):
                wq = W - 0.02 * (q % 2)           # (overlapping treads: side faces never coplanar)
                a_t = a0s + q * step
                top = A.h + 0.3 + (dh - 0.3) * q / (N - 1)
                tread = _pose(F, a_t + tl / 2, plane + fsg * wq / 2, top - THICK / 2, [0.0, 0.0, 0.0])
                tile = _pose(F, a0p + (q + 0.5) * tl, lat_plate, yb + wq / 2, _roll(F, fsg))
                morphs.append({"id": f"flip_{A.id}_{B.id}_{q}", "size": F.size(tl, wq, THICK), "surface": SURF[variant],
                               "pivot": _pivot(F, fsg, wq),
                               "poses": {"0": tile, "1": tile, "2": tread}})
                plate_boxes.append(F.box(a0p + q * tl, a0p + (q + 1) * tl, plane - fsg * THICK, plane, yb, yb + wq))
                stair_boxes.append(F.box(a_t, a_t + tl, plane, plane + fsg * wq, top - THICK, top))
        sweep = [union(plate_boxes + stair_boxes)]
        # ---- the old line: the plate never on it; the stair joins it at the terrace ------------
        if any(b.hits(h, 0.6, -0.02) for b in plate_boxes for h in line_hull(c, ctx.stops, i, j)):
            return no("flip:plate_on_the_old_line")
        k = ctx.stops.index(sk)
        if any(b.hits(h, 0.6, -0.02) for b in stair_boxes for h in line_hull(c, ctx.stops, k, j)):
            return no("flip:stair_on_the_old_line")
        # ---- line-up and gears --------------------------------------------------------------------
        lead = LEAD_MIN
        ap = None
        for _ in range(3):
            ap = approach_ok(c, st, F, a_lip - 1.0 - lead, lat_run, lead)
            if ap is None:
                return no("flip:ap_is_none")
            need = max(LEAD_MIN, LEAD_S * min(ap[1], 15.2))
            if need <= lead + 0.01:
                break
            lead = need
        lu, v_lu = ap
        arrival = arrival_gear(c, st, v_lu)
        if arrival != 2:
            return no("flip:arrival_not_rush")      # arriving in Drift there's nothing to decide
        active = 1
        v_lip = C.run_speed(v_lu, lead + 1.0)
        v_x = min(v_lip, C.CAPS[active])
        if v_x < SHIFT_V[1] + 2.0:
            return no("flip:too_slow_for_the_wall")
        # ---- timing -------------------------------------------------------------------------------
        window = sj["t"] - st["t"]
        a_exit = b_near + 2.0
        t_in = C.run_time(st["v"], math.dist(st["p"], lu)) + C.run_time(v_lu, lead + 1.0)
        t_piece = t_in + (a_exit - a_lip) / v_x
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_x, 20.0)
        # holding Rush: the stair (a climb at ~85% pace), then the old line on from the terrace
        t_hold = t_in + L / (0.85 * v_lip) + (sj["t"] - sk["t"])
        if t_save < max(SAVE_MIN, 0.08 * window):
            return no("flip:t_save")
        if t_hold - t_piece < 1.0:
            return no("flip:hold_loses_under_1s")
        # ---- the ghost reads from the line-up -------------------------------------------------------
        gx, gz = F.xz((a0p + a1p) / 2, lat_plate)
        ghost = (gx, yb + W / 2, gz)
        eye = (lu[0], A.h + 1.7, lu[1])
        if not sight_clear(eye, ghost, ctx.masses):
            return no("flip:ghost_not_in_sight")
        lip = F.xz(a_lip - 0.5, lat_run)
        mid = F.xz((a_lip + b_near) / 2, lat_run)
        ex = F.xz(a_exit, lat_run)
        y_wall = A.h + 0.6
        wps = [[round(lu[0], 2), round(A.h, 2), round(lu[1], 2), {"gear": active}],
               [round(lip[0], 2), round(A.h, 2), round(lip[1], 2), {"gear": active}],
               [round(mid[0], 2), round(y_wall, 2), round(mid[1], 2), {"gear": active, "wallrun": True}],
               [round(ex[0], 2), round(B.h, 2), round(ex[1], 2), {"gear": active}]]
        all_boxes = plate_boxes + stair_boxes + sweep
        return {"kind": self.kind, "variant": variant, "moment": "run-up", "motion": self.motion[variant],
                "space": self.space[variant], "A": A.id, "B": B.id, "T": T.id, "n": F.n, "lat": lat_run,
                "active": active, "arrival": arrival, "morphs": morphs,
                "boxes": {"all": all_boxes, "sweep": sweep, "clear": plate_boxes + stair_boxes},
                # the inactive pose is a working stair, not housed: the gate rests it instead
                "housed": [], "open_boxes": stair_boxes, "open_rests": [A.id, T.id],
                "active_boxes": plate_boxes, "wall_pose": True, "keyed": [keyA, keyB],
                "housings": [], "extra_masses": [(b.rect(), [(b.y0, b.y1)]) for b in all_boxes],
                "rests": [("Aface", a0p, a_lip, yb), ("Bface", b_near, a1p, yb)], "hinge": "wall",
                "wps": wps, "exit": (B.id, ex, v_x, F.n), "t_piece": t_piece, "t_save": t_save, "t_hold": t_hold,
                "lineup": (lu[0], A.h + 1.7, lu[1]), "ghost": ghost, "hero": L * W, "gap": gap, "dy": dy, "dh": dh,
                "lead": lead, "v_lineup": v_lu, "theta": math.degrees(th),
                "intent": {"entry": f"A facade ledge run in Rush breaks over a {gap:.0f} m slot; a "
                                    + ("steel ramp" if variant == "ramp" else "flight of concrete treads")
                                    + f" climbs out of it {dh:.1f} m onto a terrace on the far face; its Drift ghost"
                                    " lies folded flat across the slot, flush with both faces.",
                           "decision": f"You arrive in {GN[arrival]}: hold it and climb the stair (the terrace's long"
                                       f" way round), or turn down to {GN[active]} {lead:.0f} m before the lip and"
                                       " wall-run the plate.",
                           "hero": "The stair folds up into the wall in front of you and you run on the thing you'd have climbed."}}

    def fixtures(self):
        from fixtures import facade_gap
        return [("flip 13 m slot", facade_gap(gap=13.0, dy=-1.0, dh=4.0), "flip"),
                ("flip 11 m level, along -z", facade_gap(gap=11.0, dy=0.0, dh=3.0, n=(0, -1)), "flip"),
                ("flip 16 m, high terrace", facade_gap(gap=16.0, dy=-1.5, dh=5.5, n=(-1, 0)), "flip")]
