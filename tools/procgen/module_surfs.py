"""Gear Beats modules for the kinds that need more than lots (docs/GEAR_BEATS.md, "Interior
modules"): the kind's fixture geometry as a module (modules.Spec, the lead's API), plus the
surfaces the fixture adds on its lots (an open storey, a door through its wall, a side ledge),
emitted by roofs_and_pieces through modules.surfaces(). Heights are relative to the entry roof A.
Registered by the kinds (pieces/lift.py, pieces/points.py: Kind.modules()).

  lift_*    fixtures.two_lots(gap=0, dy): roof A runs into B's face dy m up. The slow way is the
            climb chain under the ramp's lane: off A sideways onto the strip A2, a climb onto the
            step D2 (a 1 m slit keeps it off A, where the ramp's lane is), a climb onto B; then
            straight on across B and a 3 m street onto the exit roof X (B's onward run stays off
            the ramp's top, test _clear_of). No proxy: the climbs are the line's own way up.
  points_*  fixtures.passage_lots: A (climbed onto from a lower roof A0: the runner comes into
            the storey in Drift, under 12.5 m/s), building B with a 5 m open storey right
            through it (1.5 m under A), a side ledge on B's face, a lower roof C past B's far
            face across a 10 m+ street (over a jump's 9 m: the planner can't go straight out;
            the panel does it). Planner-valid slow way: the storey, a walk out through the side
            door (a door stub surface: the planner can't jump sideways out of a 5 m storey, a
            turned move needs a straight run-up), the ledge, a jump down onto the low deck D1
            (more than 9 m off the door: no jump to it that skips the ledge), a climb onto C.

Only with the pieces flag (the flag-off path never imports this file)."""
import city as C
import modules as M

DOOR_H = 4.2           # pieces/points.py DOOR_H: the door the stub stands in


def lift(name, dy=6.0, depth_r=30.0, depth_a=44.0, depth_b=24.0, width=20.0, step=7.0, arrival=2):
    """Entry R (lip at a=0, the ramp's lane width), then A (the ramp's roof, against B's face) with
    its side strip A2 (from R's lip: R and A2 only meet at a corner, so the line lands on A) and the
    step D2 (past a 1 m slit off A: no climb onto it from the ramp's lane), B, the exit roof E 3 m
    past B (B's onward run stays straight). The slow way: A -> A2 -> D2 -> B."""
    w0 = width - step
    fa = depth_a
    sp = M.Spec(name, "lift", [
        ("R", -depth_r, 0.0, 0.0, w0, 0.0, "building"),
        ("A", 0.0, fa, 0.0, w0, 0.0, "building"),
        ("A2", 0.0, fa - 9.0, w0, width, 0.0, "building"),
        ("D2", fa - 9.0, fa, w0 + 1.0, width, round(dy / 2 * 2) / 2, "building"),
        ("B", fa, fa + depth_b, 0.0, width, dy, "building"),
        ("E", fa + depth_b + 3.0, fa + depth_b + 30.0, 0.0, width, dy, "building"),
    ], proxy=None, entry="R", exit="E", slow=["A", "A2", "D2"], margin_lat=12.0)
    return M._cond(sp, arrival=arrival)


def points(name, length=44.0, gap=10.0, dy=-3.0, door_wall=3.0, led=(8.0, 24.0), door=(13.0, 21.0), depth_e=34.0,
           depth_a=22.0, rise=2.5, tall=True):
    """Entry A0 (lip at a=0), a climb onto A (rise m up, depth_a m: the climb takes the speed, so
    the runner comes into the storey in Drift), then fixtures.passage_lots from A's lip on."""
    o = depth_a                                # A's lip
    x0, x1 = o + 3.0, o + 3.0 + length
    hi = 2.5 + door_wall                       # B's +l face
    P = rise - 1.5                             # the storey's floor (rel. A0)
    hc = P + dy                                # C
    l0, l1 = x0 + led[0], x0 + led[1]
    d0, d1 = x0 + door[0], x0 + door[1]
    lat_d = (hi + 2.5 + 6.7, hi + 2.5 + 6.7 + 16.0)    # D1: 9.2 m+ off the door stub, room to land and turn
    cx0 = x1 + gap
    sp = M.Spec(name, "points", [
        ("A0", -depth_e, 0.0, -12.0, 12.0, 0.0, "building"),
        ("A", 0.0, o, -12.0, 12.0, rise, "building"),
        ("B", x0, x1, -9.5, hi, P + (14.5 if tall else 7.5), "building"),
        ("D1", l0, cx0, lat_d[0], lat_d[1], hc - 3.0, "building"),
        ("C", cx0, cx0 + 30.0, -12.0, lat_d[1], hc, "building"),
    ], proxy=None, entry="A0", exit="C", slow=["A", "D1"], margin_lat=12.0)
    sp.unreached = ("B",)
    # (kind, lot, a0, a1, l0, l1, dh, face, attrs)
    sp.surfs = [("passage", "B", x0, x1, -2.5, 2.5, P, None, {"door_a": (d0, d1)}),
                ("passage", "B", d0, d1, 2.5, hi, P, None, {"door_stub": True}),
                ("ledge", "B", l0, l1, hi, hi + 2.5, P, ("l", 1), {})]
    return M._cond(sp, arrival=1)


LIFT = {"lift_tall": lambda: lift("lift_tall", 6.0), "lift_mid": lambda: lift("lift_mid", 5.0, depth_a=40.0)}
POINTS = {"points_storey": lambda: points("points_storey", length=44.0),
          "points_long": lambda: points("points_long", length=48.0, gap=11.5, dy=-4.5),
          # a longer roof after the climb: in at ~12.1 m/s (still Drift, under 12.5), Rush by the line-up
          "points_fast": lambda: points("points_fast", length=44.0, depth_a=28.0)}


def surfaces(c, m):
    """The module's surfaces on its lots (roofs_and_pieces, after the roofs), tagged with the
    module (design_gear and the facades leave them alone). A storey's door_a (the side door's
    along range) becomes the Points' P.door, so the door the kind cuts is the stub's."""
    A = m.lots[m.spec.entry]
    for kind, lot, a0, a1, l0, l1, dh, face, attrs in m.spec.surfs:
        L = m.lots[lot]
        if L.roof is None or L.kind != "building":
            continue
        x0, z0, x1, z1 = m.rect(a0, a1, *M._lat(m, l0, l1))
        f = None
        if face is not None:
            k, sg = face
            if k == "l":
                f = ("z" if m.F.ax == 0 else "x", -sg if m.mirror else sg)
            else:
                f = ("x" if m.F.ax == 0 else "z", sg * m.F.sg)
        s = c.add(C.Surface(kind, x0, z0, x1, z1, A.h + dh, bld=L.id, face=f))
        s.module = m.id
        for k, v in attrs.items():
            if k == "door_a":
                s.door = (m.a_org + v[0], m.a_org + v[1])     # (the piece frame's along = the module's)
            else:
                setattr(s, k, v)
        if attrs.get("door_stub"):
            # the opening through the wall, cut whether or not a piece is stamped (a door with
            # no panels is still a door: the slow way walks through it)
            s.cut = (A.h + dh, A.h + dh + DOOR_H)
