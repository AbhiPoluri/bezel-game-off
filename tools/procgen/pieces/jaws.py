"""The Jaws (docs/GEAR_BEATS.md, set pieces): a closing gap. Two half-slabs, one hinged on each lip
of a wide 14-20 m street, slam together in Rush and nowhere else. You arrive in Drift; carry top
speed into Rush from a line-up about 12 m back (at least 14.7 m/s at the lip) and both halves shut
under you. A runner who lost speed can't make the upshift: that is the difficulty. No gear jumps
the street open (Rush's best running jump is about 11 m).

Not the Reach: the Reach translates one slab (slide, telescope, rise); the Jaws rotates two, each
about a hinge on its own building, and meets in the middle. Variants (owner: "im worried set
pieces will feel samey"), chosen by the site:
  hang     both leaves hang down the two facing faces (steel plates) and swing up from below to
           meet: the street stays open until the last moment, and the ghosts read across it
  bascule  both leaves stand upright on the two lips, a pair of doors (concrete), and swing down
           across the street: in Drift the near one is a wall at the lip
Each leaf is mounted by concrete hinge knuckles either side of it (housings), so it reads as
hinged, never floating. The morphs carry a "pivot" (scripts/dims/morphs/pivot.gd) so they swing
about their hinge mid-move instead of sliding through the air.
Safe line: the original main segment, any gear (the leaves, their sweep and knuckles never on it).
Slot type: gap (a 14-20 m street the main line goes round)."""
import math

import city as C
from setpieces import (no, pivot_local, SAVE_MIN, Box, Frame, Kind, SHIFT_V, approach_ok, arrival_gear, lat_choices, line_hull, register,
                       sight_clear, union)

W = 4.0
THICK = 0.8
LEAD = 12.0                       # the line-up, m before the lip (spec: "a line-up about 12 m back")
ENTRY_V = C.MINS[2] + C.GEAR_MARGIN   # 14.7 m/s at the lip, in Rush
RUSH = 2
SURF = {"hang": "plates", "bascule": "concrete"}
KNUCKLE = 0.7                     # hinge knuckle width, either side of a leaf


def _rot(da, dy, phi):
    c, s = math.cos(phi), math.sin(phi)
    return da * c - dy * s, da * s + dy * c


def _corners(u0, u1, y_at):
    """A leaf in its active pose, as (along, y) corners: its top runs u0 -> u1 at y_at."""
    th = math.atan2(y_at(u1) - y_at(u0), u1 - u0)
    nd = (math.sin(th) * THICK, -math.cos(th) * THICK)
    top = [(u0, y_at(u0)), (u1, y_at(u1))]
    return top + [(a + nd[0], y + nd[1]) for a, y in reversed(top)], th


def _turn(pts, piv, phi):
    out = []
    for a, y in pts:
        da, dy = _rot(a - piv[0], y - piv[1], phi)
        out.append((piv[0] + da, piv[1] + dy))
    return out


def _bbox(F, pts, lat):
    a = [p[0] for p in pts]
    y = [p[1] for p in pts]
    return F.box(min(a), max(a), lat - W / 2, lat + W / 2, min(y), max(y))


def _pose(F, pts, th, lat):
    ca = sum(p[0] for p in pts) / 4
    cy = sum(p[1] for p in pts) / 4
    x, z = F.xz(ca, lat)
    return {"pos": [round(x, 3), round(cy, 3), round(z, 3)], "rot": F.rot(th)}


@register
class Jaws(Kind):
    kind = "jaws"
    variants = ("hang", "bascule")
    motion = {"hang": "swing", "bascule": "swing"}
    space = {"hang": "street", "bascule": "street"}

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
        gap = f[0]
        if not 14.0 <= gap <= 20.0:
            return []
        dy = B.h - A.h
        if abs(dy) > 0.6:
            return no("jaws:dy")
        F = Frame(f[3])
        a_lip, b_near = F.edge(A, True), F.edge(B, False)
        if abs((b_near - a_lip) - gap) > 0.05:
            return []
        # no gear jumps it open, not even past a hanging leaf (which sticks THICK out of each face)
        if C.reach(C.CAPS[RUSH], dy) >= gap - 2 * THICK - 1.0:
            return no("jaws:jumpable")
        detour = line_hull(c, ctx.stops, i, j)
        out = []
        for variant in self.variants:
            for lat in lat_choices(F, A, B, W / 2 + KNUCKLE + 0.2):
                p = self._at(ctx, st, sj, A, B, F, gap, dy, a_lip, b_near, lat, variant, detour)
                if p is not None:
                    out.append(ctx.finish(p, i, j))
                    break           # one line across per variant
        return out

    def _at(self, ctx, st, sj, A, B, F, gap, dy, a_lip, b_near, lat, variant, detour):
        c = ctx.c
        lead = LEAD
        ap = approach_ok(c, st, F, a_lip - 1.0 - lead, lat, lead)
        if ap is None:
            return no("jaws:approach")
        lu, v_lu = ap
        arrival = arrival_gear(c, st, v_lu)
        if arrival == RUSH:
            return no("jaws:arrives_in_rush")       # no decision: it's already shut for you
        if v_lu < SHIFT_V[RUSH] + 0.3:
            return no("jaws:no_upshift_at_lineup")
        v_lip = C.run_speed(v_lu, lead + 1.0)
        if v_lip < ENTRY_V:
            return no("jaws:entry_v")
        v_x = min(v_lip, C.CAPS[RUSH])
        # ---- the active pose: two leaves meeting mid-street, each resting 0.6 m on its lip -----
        a0, a1 = a_lip - 0.6, b_near + 0.6
        y0, y1 = A.h, B.h
        y_at = lambda a: y0 + (y1 - y0) * (a - a0) / (a1 - a0)
        am = (a_lip + b_near) / 2
        near, th = _corners(a0, am, y_at)
        far, _ = _corners(am, a1, y_at)
        # ---- hinges: each leaf turns 90 degrees about its own lip ---------------------------------
        if variant == "hang":
            piv_n, phi_n = (a_lip, y_at(a_lip) - THICK), -math.pi / 2     # far end down the A face
            piv_f, phi_f = (b_near, y_at(b_near) - THICK), math.pi / 2    # near end down the B face
        else:
            piv_n, phi_n = near[0], math.pi / 2                            # stands up on A's lip
            piv_f, phi_f = far[1], -math.pi / 2                            # stands up on B's lip
        leaves = []
        for name, pts, piv, phi in (("n", near, piv_n, phi_n), ("f", far, piv_f, phi_f)):
            rest = _turn(pts, piv, phi)
            sweep = union([_bbox(F, _turn(pts, piv, phi * k / 6), lat) for k in range(7)])
            leaves.append({"name": name, "pts": pts, "rest": rest, "piv": piv, "phi": phi,
                           "act_box": _bbox(F, pts, lat), "rest_box": _bbox(F, rest, lat), "sweep": sweep})
        # the active pose as boxes along the travel (the gate's rest test takes its two ends)
        act_boxes = []
        for L in leaves:
            u = sorted(p[0] for p in L["pts"])
            lo, hi = u[0], u[-1]
            n = max(1, int(math.ceil((hi - lo) / 2.0)))
            for k in range(n):
                q0, q1 = lo + (hi - lo) * k / n, lo + (hi - lo) * (k + 1) / n
                act_boxes.append(F.box(q0, q1, lat - W / 2, lat + W / 2, min(y_at(q0), y_at(q1)) - THICK - 0.05,
                                       max(y_at(q0), y_at(q1))))
        rest_boxes = [L["rest_box"] for L in leaves]
        sweeps = [L["sweep"] for L in leaves]
        # ---- hinge knuckles, either side of each leaf: ordinary concrete, mounted on the lip ------
        housings = []
        for s in (-1.0, 1.0):
            l0, l1 = sorted((lat + s * (W / 2 + 0.1), lat + s * (W / 2 + 0.1 + KNUCKLE)))
            if variant == "hang":       # corbels under the lips, on the faces
                housings.append(F.box(a_lip, a_lip + 1.0, l0, l1, A.h - 1.6, A.h - 0.1))
                housings.append(F.box(b_near - 1.0, b_near, l0, l1, B.h - 1.6, B.h - 0.1))
            else:                       # low knuckle blocks on the roofs, at the hinge line
                housings.append(F.box(a0 - 0.3, a_lip, l0, l1, A.h, A.h + 0.7))
                housings.append(F.box(b_near, a1 + 0.3, l0, l1, B.h, B.h + 0.7))
        all_boxes = act_boxes + rest_boxes + sweeps + housings
        # the safe line (stops i..j) never under a leaf, its swing or a knuckle
        if any(b.hits(h, 0.6, 0.0) for b in all_boxes for h in detour):
            return no("jaws:on_the_safe_line")
        # ---- timing ---------------------------------------------------------------------------
        a_exit = b_near + 2.0
        window = sj["t"] - st["t"]
        t_piece = (C.run_time(st["v"], math.dist(st["p"], lu)) + C.run_time(v_lu, lead + 1.0)
                   + C.run_time(v_x, a_exit - a_lip))
        t_save = window - t_piece + C.run_time(sj["v"], 20.0) - C.run_time(v_x, 20.0)
        if t_save < max(SAVE_MIN, 0.08 * window):
            return no("jaws:t_save")
        # ---- the ghost (the shut jaws, mid-street) reads from the line-up ------------------------
        gx, gz = F.xz(am, lat)
        ghost = (gx, y_at(am) + 0.1, gz)
        eye = (lu[0], A.h + 1.7, lu[1])
        if not sight_clear(eye, ghost, ctx.masses, skip=()):
            return no("jaws:sight")
        # ---- morphs: Rush shut, Still and Drift open (Redline gets no pose: it keeps Rush's) ------
        morphs = []
        L_len = math.hypot(am - a0, y_at(am) - y_at(a0))
        for L in leaves:
            Ln = L_len if L["name"] == "n" else math.hypot(a1 - am, y_at(a1) - y_at(am))
            act = _pose(F, L["pts"], th, lat)
            rst = _pose(F, L["rest"], th + L["phi"], lat)
            px, pz = F.xz(L["piv"][0], lat)
            morphs.append({"id": f"jaws_{A.id}_{B.id}_{L['name']}", "size": F.size(Ln, W, THICK), "surface": SURF[variant],
                           "pivot": pivot_local(act, (px, L["piv"][1], pz)),
                           "poses": {"0": rst, "1": rst, "2": act}})
        lip = F.xz(a_lip - 1.0, lat)
        mid = F.xz(am, lat)
        ex = F.xz(a_exit, lat)
        wps = [[round(lu[0], 2), round(A.h, 2), round(lu[1], 2), {"gear": RUSH}],
               [round(lip[0], 2), round(A.h, 2), round(lip[1], 2), {"gear": RUSH}],
               [round(mid[0], 2), round(y_at(am), 2), round(mid[1], 2), {"gear": RUSH}],
               [round(ex[0], 2), round(B.h, 2), round(ex[1], 2), {"gear": RUSH}]]
        ext = [(b.rect(), [(b.y0, b.y1)]) for b in all_boxes]
        gname = ["Still", "Drift", "Rush"]
        entry = {"hang": "two steel leaves hang down the facing walls; their Rush ghosts meet across the street",
                 "bascule": "two concrete doors stand on the lips; their Rush ghosts lie shut across the street"}[variant]
        return {"kind": self.kind, "variant": variant, "moment": "run-up", "motion": self.motion[variant],
                "space": self.space[variant], "A": A.id, "B": B.id, "n": F.n, "lat": lat, "active": RUSH, "arrival": arrival,
                "morphs": morphs, "hinge": "lip",
                "boxes": {"all": all_boxes, "sweep": sweeps, "clear": act_boxes + rest_boxes + housings},
                "housed": rest_boxes, "active_boxes": act_boxes, "housings": housings, "extra_masses": ext,
                "rests": [("A", a0, a_lip, y_at(a0)), ("B", b_near, a1, y_at(a1))],
                "wps": wps, "exit": (B.id, ex, v_x, F.n), "t_piece": t_piece, "t_save": t_save,
                "lineup": (lu[0], A.h + 1.7, lu[1]), "ghost": ghost, "hero": 2 * L_len * W, "gap": gap, "dy": dy,
                "lead": lead, "v_lineup": v_lu, "v_lip": v_lip, "cut": None,
                "intent": {"entry": f"A fast roof run at a {gap:.0f} m street, too wide for any jump; {entry}.",
                           "decision": f"You arrive in {gname[arrival]}: carry top speed and turn up to Rush {lead:.0f} m "
                                       f"before the lip ({ENTRY_V:.1f} m/s at the lip). Lose speed and the upshift won't go.",
                           "hero": {"hang": "Both leaves swing up out of the street and slam shut under you at 15 m/s.",
                                    "bascule": "Both doors fall across the street and slam shut in front of you; "
                                               "you cross at 15 m/s."}[variant]}}

    def fixtures(self):
        from fixtures import two_lots
        # arrival in Drift: the line lands on A under Rush's minimum (13.55) and builds speed on A
        return [("jaws flat 16 m", two_lots(gap=16.0, dy=0.0, v=13.2), "jaws"),
                ("jaws wide 19.5 m", two_lots(gap=19.5, dy=-0.5, v=13.0), "jaws"),
                ("jaws narrow 14.2 m", two_lots(gap=14.2, dy=0.5, v=13.4), "jaws")]
