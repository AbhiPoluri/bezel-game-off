"""The Slot: the golden district (docs/PROCGEN_BENCHMARK.md section 5), built by hand from the
VHOLUME study (docs/refs/vholume/NOTES.md). The yardstick the procedural generator must match.

  python3 tools/gen_the_slot.py      # writes data/maps/the_slot.json, tests/the_slot_routes.json

Routes (all from the entry courtyard to the exit terrace under the lit doorway):
  high      (speedrun) up by the pillars, the launcher or the chimney; the curving wall-top; across
            the gap by the wall-run and Drift corbels, the Rush caps, or the wall-jump skip; the arch
  middle    (safe) the catwalk along the east building to the second courtyard, which splits:
              brake: uphill, then Still-only caps (shed speed under 10 m/s)
              rush:  down a ramp roof into a Rush-only arched bridge
  bside     off the courtyard's north edge, a blind drop onto a slope into the slot, the ledge 12 m
            down (under the gap and the corbels: the over/under), then a Drift-only ramp uphill out
            (a collapse sprint: lose speed and it drops you)
  The middle and the B-side rejoin on the jumble; from it, climbs or a hop to the exit terrace.

North is -z. The slot canyon runs north from the entry courtyard. Night, blocks only (no carving,
no trains), murky masses, light only where you're going.

  courtyard (y 0) -> stepping blocks -> climb -> kinked wall-top run on the slot's west lip (y 6,
  2 m wide, the slot 36 m down on the right, lower roofs 12 m down on the left) -> off the end, a
  wall-run along the flank of a tower standing in the slot (no floor under you) -> two Drift-only
  brackets stepping down the tower's side -> an arch bridge -> the exit terrace, under a tower
  with one lit doorway (the landmark, seen from the courtyard).

Below the high line, a ledge strip runs along the slot's west wall at y -12: the B-side route,
seen from above (the over/under).
"""
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from map_kit import Map  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
rng = random.Random(19)
m = Map("the_slot", look="city", seed=19)
m.data["merge_solids"] = True   # touching concrete solids melt into one union (no seams or lips where they meet)
WARM = [1.0, 0.9, 0.76]      # lamps: warm bone (the design system: lamps are bone, not band-tinted)
STONE = [0.11, 0.11, 0.1]    # edge seams: a shade lighter than the concrete, the leading lines
DEEP = -40.0                  # where masses end (lost in the fog)
routes = {"high": [], "middle_brake": [], "middle_rush": [], "bside": []}
route = routes["high"]        # the bot's line being written: [x, y, z, flags]


def W(x, y, z, **f):
    route.append([round(x, 2), round(y, 2), round(z, 2), f])


def on(*names):
    """Write the next waypoints to these routes."""
    global route
    route = _Multi([routes[n] for n in names])


class _Multi(list):
    def __init__(self, targets):
        super().__init__()
        self.t = targets

    def append(self, x):
        for t in self.t:
            t.append(json.loads(json.dumps(x)))


def mass(x0, x1, z0, z1, top, yaw=0.0, lean=0.0, far=False):
    """A building mass from DEEP up to top. Near the route it's readable concrete (you touch it,
    wall-run it, land by it); far ones are murky silhouettes."""
    h = top - DEEP
    return m.block(((x0 + x1) / 2, DEEP + h / 2, (z0 + z1) / 2), [abs(x1 - x0), h, abs(z1 - z0)], yaw=yaw, pitch=lean,
            surface="facade" if far else "concrete")


def slab(x, y_top, z, sx, sz, th=0.6, yaw=0.0, band=-1):
    """A walkable slab, its top at y_top."""
    return m.block((x, y_top - th / 2, z), [sx, th, sz], yaw=yaw, band=band)


def wall_top(a, b, y_top, width=2.0):
    """A wall whose top is the path: from (x, z) a to b, standing from DEEP. Its edges painted."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dz)
    yaw = math.degrees(math.atan2(dx, dz))
    cx, cz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    m.block((cx, (y_top + DEEP) / 2, cz), [width, y_top - DEEP, L + 0.4], yaw=yaw)
    nx, nz = dz / L, -dx / L
    for s in (-1, 1):
        m.lamp((cx + nx * s * (width / 2 - 0.12), y_top + 0.012, cz + nz * s * (width / 2 - 0.12)), (0.1, 0.01, L), color=STONE, light=0.0, yaw=yaw)
    return yaw


def bracket(x, y_top, z, sx, sz, wall_x, band=-1):
    """A slab cantilevered off a wall face at wall_x, held by two angled struts that run from
    under its outer edge down and back into the wall (structure: solid in every gear)."""
    slab(x, y_top, z, sx, sz, th=0.5, band=band)
    side = 1.0 if wall_x > x else -1.0
    outer = x - side * (sx * 0.5 - 0.3)                 # under the slab's free edge
    foot = (wall_x - side * 0.1, y_top - 3.0)            # into the wall, lower down
    top = (outer, y_top - 0.5)
    L = math.hypot(foot[0] - top[0], foot[1] - top[1])
    roll = math.degrees(math.atan2(foot[1] - top[1], foot[0] - top[0]))
    for dz in (-sz * 0.3, sz * 0.3):
        m.add("block", ((top[0] + foot[0]) / 2, (top[1] + foot[1]) / 2, z + dz), size=[L, 0.4, 0.4], rot=[0.0, 0.0, roll], band=-1, surface="concrete")


def cyl(x, top, z, r, band=-1, height=None):
    """A round column, its top at `top`, standing from DEEP (or `height` tall)."""
    h = (top - DEEP) if height is None else height
    m.add("cyl", (x, top - h / 2, z), radius=r, height=h, rot=[0, 0, 0], band=band, surface="concrete")


def sweep(pts, profile, band=-1):
    """A cross-section swept along a smooth curve through pts ([(x, y, z)], world)."""
    o = pts[0]
    m.add("sweep", o, pts=[[round(p[0] - o[0], 3), round(p[1] - o[1], 3), round(p[2] - o[2], 3)] for p in pts],
          profile=profile, smooth=True, rot=[0, 0, 0], band=band, surface="concrete")


def loft(pts, w, h, rnd=0.3, band=-1):
    """One continuous surface along a smooth curve through pts (world; the top's centre line),
    its width w and thickness h changing along it (lists, one per point), top edges rounded:
    pieces that melt into each other."""
    o = pts[0]
    m.add("loft", o, pts=[[round(p[0] - o[0], 3), round(p[1] - o[1], 3), round(p[2] - o[2], 3)] for p in pts],
          w=w, h=h, round=rnd, rot=[0, 0, 0], band=band, surface="concrete")


OPENINGS = []   # the punched openings' pieces: any cutting into another mass are dropped before saving


def building(x0, x1, z0, z1, top, face="+x", yaw=0.0, far=False, openings=True):
    """A building seen from above, not a crate (VHOLUME kit): a base mass, a set-back top tier, a
    ledge strip round its upper storey, and dark punched openings (no glow) on the face toward
    the route ("+x", "-x", "+z" or "-z"). Faces you wall-run stay bare: pass openings=False."""
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    w, d = abs(x1 - x0), abs(z1 - z0)
    base = mass(x0, x1, z0, z1, top - 2.6, yaw=yaw, far=far)
    ix, iz = (1.6 if w >= 5.0 else 0.0), (1.6 if d >= 5.0 else 0.0)   # a real step back, never a sliver
    sx = ix if face in ("+x", "-x") else 0.0
    sz = iz if face in ("+z", "-z") else 0.0
    off_x = -sx * 0.5 if face == "+x" else sx * 0.5 if face == "-x" else 0.0   # set back from the route side
    off_z = -sz * 0.5 if face == "+z" else sz * 0.5 if face == "-z" else 0.0
    ya = math.radians(yaw)   # the set-back turns with the building
    off_x, off_z = off_x * math.cos(ya) + off_z * math.sin(ya), -off_x * math.sin(ya) + off_z * math.cos(ya)
    m.block((cx + off_x, top - 1.3, cz + off_z), [w - sx, 2.6, d - sz], yaw=yaw, surface="facade" if far else "concrete")
    m.block((cx, top - 4.2, cz), [w + 0.7, 0.45, d + 0.7], yaw=yaw, surface="facade" if far else "concrete")   # the ledge strip: well under the roof edge, never a lip on it
    if not openings:
        return
    n_along = max(1, int((d if face in ("+x", "-x") else w) / 3.6))
    for row in range(2):
        y = top - 6.5 - row * 6.0
        for k in range(n_along):
            t = (k + 0.5) / n_along
            if face in ("+x", "-x"):
                fx = x1 + 0.05 if face == "+x" else x0 - 0.05
                fz = z0 + (z1 - z0) * t
                OPENINGS.append((m.block((fx, y, fz), [0.2, 2.3, 1.4], surface="facade"), base))
            else:
                fz = z1 - 0.05 if face == "-z" else z0 + 0.05
                fx = x0 + (x1 - x0) * t
                OPENINGS.append((m.block((fx, y, fz), [1.4, 2.3, 0.2], surface="facade"), base))


def corbel(z0, z1, y_top, wall_x, reach, band=-1):
    """A ledge growing out of a wall face at wall_x (to -x), its underside curving back into the
    wall: one extruded outline, no slab-on-a-stick."""
    prof = [[wall_x + 0.3, 0.0], [wall_x - reach, 0.0], [wall_x - reach, -0.45]]
    for k in range(1, 9):   # the underside: a quarter curve from the outer edge back into the wall
        a = math.radians(90.0 * k / 8.0)
        prof.append([round(wall_x - reach + reach * (1.0 - math.cos(a)), 3), round(-0.45 - 2.4 * math.sin(a), 3)])
    prof.append([wall_x + 0.3, -2.85])
    m.add("extrude", (0.0, y_top, z0), profile=list(reversed(prof)), depth=z0 - z1, rot=[0, 0, 0], band=band, surface="concrete")


def chamfer_slab(x, y_top, z, sx, sz, band=-1):
    """A slab with a chamfered underside (extruded outline, not a box), sz deep along z."""
    hx = sx / 2
    prof = [[-hx, 0.0], [hx, 0.0], [hx, -0.3], [hx - 0.45, -0.55], [-hx + 0.45, -0.55], [-hx, -0.3]]
    m.add("extrude", (x, y_top, z + sz / 2), profile=prof, depth=sz, rot=[0, 0, 0], band=band, surface="concrete")


# ---- The entry courtyard (y 0), with one warm lamp on its west wall ------------------------------
# A hub: one rounded loft the routes grow out of (its west terrace runs on up to the chimney).
loft([(-2.0, 0.0, 20.2), (-2.0, 0.0, 0.0)], [22.0, 22.0], [1.2, 1.2], rnd=0.4)
slab(-9.0, 0.0, -1.6, 7.0, 3.4, th=1.2)    # its west terrace up to the chimney: dead level (the launcher needs it)
mass(-13.0, 9.0, 0.0, 20.0, -1.0)
mass(-16.0, -13.0, -4.0, 22.0, 9.0)                             # its west wall, a tall plain mass
m.lamp((-12.85, 3.2, 12.0), (0.3, 0.3, 0.6), color=WARM, light=1.6)
m.data["spawn"] = {"pos": [-2.0, 0.05, 16.0], "yaw": 0.0}
on("high", "middle_brake", "middle_rush", "bside")
W(-2.0, 0.0, 12.0)
on("high")
W(-1.4, 0.0, 2.6)

# ---- Up to the 6 m wall-top: three ways ----------------------------------------------------------
# (1) Safe: round stepping pillars rising out of the fog (rises of 1.2 m), then a climb.
for (x, y, z, y_from, z_jump) in ((-1.2, 1.2, -1.5, 0.0, 0.8), (-2.2, 2.4, -4.6, 1.2, -2.6), (-3.0, 3.6, -7.8, 2.4, -5.9)):
    cyl(x, y, z, 1.5)
    W(x, y_from, z_jump, jump=True)
    W(x, y, z)
# (the wall-top's foot is the swept wall's own end: its face is the climb, below)
W(-3.6, 3.6, -9.0, climb=True)
W(-4.0, 6.0, -11.4)
# (2) The chimney: a tall mass at the courtyard's west corner, 6 m of sheer face. Climb it as a
#     chain (arrive in Drift, climb, shift down mid-climb: the shift cancel resets your climb,
#     climb again, pop the lip).
mass(-12.5, -5.5, -3.0, -7.0, 6.0)
# (3) Its phase-pop launcher: a Drift-only block against the chimney's face. Run into it in Still
#     (it isn't there), shift up inside it: it pops you out on its top, rising; climb the last 3 m.
m.block((-10.5, 1.5, -1.6), [3.0, 3.0, 2.8], band=1)
# From the chimney's top, a curved beam swings round to the wall-top's foot.
# One loft: wide over the chimney's top, narrowing to a beam, swinging round and flaring as it
# lands on the wall-top (it runs on along the wall-top's top a little way: no seam where it lands).
loft([(-9.0, 6.0, -4.4), (-8.4, 6.0, -6.6), (-7.4, 6.0, -8.8), (-5.8, 6.0, -10.8), (-4.4, 6.0, -12.6), (-4.4, 6.0, -15.0)],
     [6.5, 5.0, 1.6, 1.6, 3.0, 2.0], [2.0, 1.6, 0.8, 0.8, 1.2, 1.2], rnd=0.35)

# ---- The slot's west lip: one swept wall that curves, its top the path ---------------------------
# Level for its first 22 m, then sloping down 1 m to the gap (slide it for speed). The slot falls
# away on the right, lower roofs 12 m down on the left.
WT = 6.0
wall = [(-3.9, 6.0, -9.7), (-4.2, 6.0, -14.0), (-4.7, 6.0, -20.0), (-4.3, 6.0, -28.0), (-3.7, 5.6, -35.0), (-3.3, 5.0, -41.0)]
# One tall loft: the wall and its top are the same piece, wide at its foot (3.4 m) and narrowing to
# the 2 m run, the top's edges rounded along its whole length (no second piece laid on top).
loft(wall, [3.4, 2.6, 2.0, 2.0, 2.0, 2.0], [46.0] * len(wall), rnd=0.3)
for (x, y, z) in wall[2:]:
    W(x, y, z, gear=1)

# West of the wall-top: a lower jumble of offset roofs, 12 m down (the drop on the left).
for (x0, x1, z0, z1, top, yw) in ((-14.6, -6.6, -10, -20, -6.0, 3), (-18, -7.5, -21, -33, -8.5, -4), (-13, -7.5, -34, -44, -5.0, 6),
                                  (-26, -16, -14, -30, -3.0, -2), (-24, -15, -34.2, -46, -10.0, 5)):
    building(x0, x1, z0, z1, top, face="+x", yaw=yw)

# ---- The gap, three ways across ------------------------------------------------------------------
# A tower stands in the slot's east half; its west face (x -1.7) runs north past the 13 m gap.
mass(-1.1, 4.6, -40.0, -74.0, 12.0)
for k in range(5):   # dark openings on its east face (the west face is the wall-run: bare)
    m.block((4.65, 4.5, -48.0 - k * 5.0), [0.2, 2.3, 1.4], surface="facade")
m.block((1.75, 9.0, -74.3), [6.4, 0.45, 0.7])          # a ledge strip round its north end
m.lamp((-1.02, 8.0, -44.0), (0.06, 0.4, 0.3), color=WARM, light=1.2)   # a sconce where the run starts
# (a) Drift: wall-run the tower's flank, land on two Drift-only brackets (chamfered slabs on
#     angled struts) at the height you leave the wall, step down to the bridge.
W(-3.3, 5.0, -41.2, jump=True, gear=1)
W(-1.7, 5.6, -47.5, gear=1)
W(-1.7, 5.6, -53.0, gear=1)
for (y, z0, z1) in ((5.6, -55.8, -59.2), (4.4, -60.5, -63.9)):
    corbel(z0, z1, y, wall_x=-1.1, reach=3.2, band=1)
    W(-3.0, y, (z0 + z1) / 2, gear=1)
# (b) Rush: slide the wall-top's slope, long-jump onto a Rush-only column cap in the gap, hop to a
#     second, then onto the bridge.
# Spaced for Rush speed (a jump at 14 m/s carries about 11 m), west of the Drift brackets.
cyl(-6.5, 3.6, -52.0, 1.6, band=2, height=1.2)
cyl(-6.8, 3.4, -62.0, 1.6, band=2, height=1.2)
# (c) The skip: ride the wall-run to its end (over the brackets) and kick off the tower straight
#     onto the bridge.

# ---- The arch bridge: one extruded elevation (deck over a true arch), 3 m wide ------------------
BZ0, BZ1, BY = -64.0, -80.0, 3.6
half = (BZ0 - BZ1) / 2
prof = [[-half, 0.0]]
for k in range(13):                       # the underside: an arch springing from the piers
    t = k / 12.0
    xx = -half + 1.5 + (2 * half - 3.0) * t
    prof.append([round(xx, 3), round(-4.6 + 3.8 * math.sin(math.pi * t), 3)])
prof += [[half, -4.6], [half, 0.0]]
prof = [prof[0]] + [[-half, -4.6]] + prof[1:]
prof = list(reversed(prof))
m.add("extrude", (-1.5, BY, (BZ0 + BZ1) / 2), profile=prof, depth=3.0, rot=[0, 90, 0], band=-1, surface="concrete")
mass(-8.0, -3.7, -60.0, -64.0, BY - 4.6)                  # its piers, down into the fog (the south one
mass(-6.5, 0.5, -80.0, -84.0, BY - 4.6)                   #  narrow: the B-side ledge passes beside it)
# The deck flares into the exit terrace (no butt joint).
loft([(-3.0, BY, -76.0), (-3.0, BY, -79.5), (-1.6, BY, -83.0), (-1.0, BY, -86.0)], [3.0, 3.6, 10.0, 16.0], [1.0, 1.0, 1.0, 1.0], rnd=0.3)
W(-3.0, BY, -68.0)
W(-3.0, BY, -78.0)

# ---- The middle (safe line): a catwalk along the east building to the second courtyard -----------
# The east building rises 14 m beside the slot; its west face is bare (a wall-run if you want it).
building(5.0, 16.0, -6.0, -29.0, 14.0, face="+x", openings=True)
loft([(7.0, 0.0, 1.5), (6.6, 0.03, -1.0), (5.4, 0.6, -4.0), (3.9, 2.0, -10.0), (3.8, 2.0, -20.0), (3.9, 2.0, -27.0), (6.0, 2.0, -31.0)],
     [4.0, 4.6, 3.0, 2.6, 2.6, 2.6, 4.0], [1.0, 1.0, 0.9, 0.8, 0.8, 0.8, 1.0], rnd=[0.0, 0.0, 0.25, 0.25, 0.25, 0.25, 0.0])   # square where it joins the courtyards
for z0, z1 in ((-9.0, -18.0), (-18.0, -27.0)):          # one slim rail along the slot side
    m.pipe([(2.62, 3.05, z0), (2.62, 3.05, z1)], r=0.04, color=(0.35, 0.36, 0.38))
    m.pipe([(2.62, 2.0, z0), (2.62, 3.05, z0)], r=0.035, color=(0.35, 0.36, 0.38))
on("middle_brake", "middle_rush")
W(5.0, 0.0, 3.0)
W(4.6, 1.0, -6.0)
W(3.8, 2.0, -12.0)
W(3.8, 2.0, -24.0)
# The second courtyard: a hub on its own building, one warm lamp on the tower's east face.
loft([(9.2, 2.0, -29.0), (9.2, 2.0, -46.0)], [13.6, 13.6], [1.2, 1.2], rnd=0.4)   # wide enough to take the catwalk's end whole
mass(2.8, 15.6, -29.4, -45.6, 0.8)
m.lamp((4.66, 5.0, -41.5), (0.06, 0.5, 0.4), color=WARM, light=1.4)
W(8.0, 2.0, -34.0)
# It splits. (brake) Up an uphill catwalk, then three Still-only round caps over a drop: only
# under 10 m/s are they there, so you shed speed on the climb.
on("middle_brake")
W(13.6, 2.0, -42.0, gear=0)
loft([(14.5, 2.0, -44.0), (14.5, 2.03, -46.6), (14.2, 3.2, -50.5), (14.2, 4.5, -56.0)], [3.0, 3.0, 2.6, 2.6], [1.0] * 4, rnd=[0.0, 0.1, 0.25, 0.25])   # flush with Court 2's east side, level off its edge
W(14.0, 3.2, -50.5, gear=0)
W(14.2, 4.5, -55.4, gear=0)
for k, z in enumerate((-59.4, -63.6, -67.8)):
    cyl(14.6, 4.5, z, 1.3, band=0, height=1.4)
    W(14.4, 4.5, z + 1.6, gear=0, jump=True)
    W(14.6, 4.5, z, gear=0)
# (rush) Down a ramp roof into a Rush-only arched bridge over the street.
on("middle_rush")
W(7.6, 2.0, -42.0, gear=1)
loft([(7.6, 2.0, -44.0), (7.6, 1.97, -46.6), (7.6, -0.5, -53.0), (7.6, -3.0, -59.5)], [4.0, 4.0, 4.0, 4.0], [1.0] * 4, rnd=[0.0, 0.1, 0.25, 0.25])   # level off Court 2's edge, then down
W(7.6, 2.0, -45.5, gear=2)
W(7.6, -0.5, -52.5, gear=2)
W(7.6, -3.0, -59.0, gear=2)
RZ0, RZ1, RY = -59.5, -72.0, -3.0
rh = (RZ0 - RZ1) / 2
rprof = [[-rh, 0.0], [-rh, -3.6]]
for k in range(11):
    t = k / 10.0
    rprof.append([round(-rh + 1.2 + (2 * rh - 2.4) * t, 3), round(-3.6 + 2.9 * math.sin(math.pi * t), 3)])
rprof += [[rh, -3.6], [rh, 0.0]]
m.add("extrude", (9.1, RY, (RZ0 + RZ1) / 2), profile=list(reversed(rprof)), depth=3.0, rot=[0, 90, 0], band=2, surface="concrete")
m.lamp((5.62, -1.2, -58.0), (0.06, 0.4, 0.3), color=WARM, light=1.2)   # a lamp where the ramp meets the Rush arch
W(7.6, RY, -66.0, gear=2)
W(7.6, RY, -71.0, gear=2)

# ---- The B-side: a blind drop off the courtyard into the slot, the ledge, the collapse sprint -----
# Off the courtyard's north edge, 8 m down onto a slope (a slope boost: the fall becomes speed),
# down to the ledge 12 m under the courtyard, along the slot's west wall, past the tower, under
# the gap and the corbels (the high route crosses 16 m overhead).
on("bside")
W(1.4, 0.0, 3.0)
W(1.5, 0.0, 0.2)
loft([(1.6, -7.6, -1.6), (1.2, -9.4, -7.5), (0.2, -10.8, -12.5), (-1.3, -12.0, -18.0)], [6.0, 5.0, 3.0, 1.8], [1.0, 1.0, 1.0, 1.0], rnd=0.25)   # a forgiving landing for a blind drop
W(1.4, -8.2, -4.0)
W(1.0, -9.8, -9.0)
W(-1.3, -12.0, -18.0)
ledge = [(-1.3, -12.0, -18.0), (-2.2, -12.0, -28.0), (-1.7, -12.0, -35.0), (-1.75, -12.0, -42.0), (-1.95, -12.0, -57.0)]
loft(ledge, [1.8] * len(ledge), [1.0] * len(ledge), rnd=0.2)
for (x, y, z) in ledge[1:]:
    W(x, y, z, gear=1)
m.lamp((-2.82, -10.4, -21.0), (0.06, 0.4, 0.3), color=WARM, light=0.9)   # a faint sconce: seen from the courtyard's edge
for (x, z) in ((-3.32, -31.0), (-1.04, -48.0)):     # sconces down the ledge: on the slot wall, then the tower's foot
    m.lamp((x, -10.2, z), (0.06, 0.4, 0.3), color=WARM, light=1.0)
# The collapse sprint: a Drift-only ramp up out of the slot (20 degrees). Under 9.5 m/s for a moment
# and you drop to Still: the ramp goes, and so do you.
ramp = [(-1.95, -12.0, -57.0), (-1.95, -9.2, -66.0), (-1.0, -6.6, -73.4), (1.6, -4.4, -76.6), (4.6, -3.07, -77.4), (6.6, -3.025, -77.4)]   # a wide arc (no fold on the inside), level before J1's edge   # levels out before J1's edge: no step onto it   # runs on 0.6 m into J1 a hair under its top: fills J1's rounded edge, no groove, no flicker
loft(ramp, [1.8, 1.8, 2.0, 2.4, 2.8, 3.0], [0.8] * 6, rnd=[0.2, 0.2, 0.2, 0.2, 0.08, 0.0], band=1)
for (x, y, z) in ramp[1:]:
    W(x, y, z, gear=1)

# ---- The jumble: where the middle and the B-side meet ---------------------------------------------
# Offset blocks at several heights, a little turned. From the low one, two climbs to the exit
# terrace; from the high one (where the brake line lands), a beam melts down onto the terrace.
loft([(9.0, -3.0, -72.0), (9.0, -3.0, -80.0)], [6.0, 6.0], [1.0, 1.0], rnd=0.1)          # J1, low (-3): tight edges, the ramps join it
mass(6.3, 11.7, -72.3, -79.7, -4.0)
# J3 (-0.4) and J4 (2.2): play pieces, so plain climbable faces (2.6 m each) and rounded tops,
# each a little turned off the last.
loft([(9.4, -0.4, -80.2), (9.7, -0.4, -85.8)], [5.2, 5.2], [1.2, 1.2], rnd=0.04)
mass(7.0, 12.0, -80.4, -85.6, -1.6, yaw=3.0)
loft([(9.7, 2.2, -86.2), (10.1, 2.2, -92.4)], [5.2, 5.2], [1.2, 1.2], rnd=0.3)
mass(7.3, 12.5, -86.4, -92.2, 1.0, yaw=-4.0)
loft([(15.0, 4.5, -69.4), (15.0, 4.5, -76.0)], [6.0, 6.0], [1.0, 1.0], rnd=0.3)         # J2, high (4.5)
mass(12.3, 17.7, -69.7, -75.7, 3.5)
loft([(15.0, 4.5, -74.0), (14.1, 4.5, -76.6), (11.2, 4.2, -80.0), (7.8, 3.61, -82.6), (5.4, 3.6, -84.5)], [3.0, 2.8, 2.6, 2.8, 3.0], [0.9] * 5, rnd=[0.0, 0.12, 0.25, 0.0, 0.0])   # J2 to the terrace
m.lamp((6.66, 0.2, -76.0), (0.06, 0.4, 0.3), color=WARM, light=1.2)   # a warm practical by J1
# The B-side arrives on J1 heading east at speed: a curving uphill ramp carries it on round, south
# and up onto J3 without braking (the climbs suit the middle, which arrives heading south).
loft([(10.4, -3.0, -74.6), (12.3, -3.0, -75.3), (14.0, -2.4, -76.6), (14.8, -1.4, -80.0), (13.6, -0.45, -82.9), (11.0, -0.425, -83.6)],
     [3.0, 3.0, 2.6, 2.6, 3.0, 3.8], [0.9] * 6, rnd=[0.0, 0.0, 0.2, 0.25, 0.0, 0.0])   # flaring as it lands on J3 at an angle (no V between them); it ends aimed at J4's face
on("bside")
W(8.5, -3.0, -76.2)
W(12.0, -2.9, -75.2)
W(14.2, -2.3, -77.4)
W(14.7, -1.4, -80.4)
W(13.8, -0.6, -83.4)
W(11.2, -0.4, -84.2)
W(11.8, 0.9, -86.0, climb=True)
W(11.0, 2.2, -88.6)
on("middle_rush")
W(8.5, -3.0, -76.0)
W(9.4, -1.7, -79.2, climb=True)     # (climb waypoints sit halfway up their face: passed from below or above)
W(9.5, -0.4, -83.0)
W(9.6, 0.9, -85.4, climb=True)
on("middle_rush", "bside")
W(9.7, 2.2, -89.0)
W(7.4, 2.2, -89.0, jump=True)
W(5.0, 3.6, -89.0)
on("middle_brake")
W(15.0, 4.5, -71.0)
W(15.0, 4.5, -74.0)
W(11.2, 4.2, -80.0)
W(5.4, 3.6, -84.5)

# ---- The exit terrace and the landmark tower with its one lit doorway ----------------------------
loft([(-1.0, 3.6, -80.4), (-1.0, 3.6, -97.0)], [16.0, 16.0], [1.2, 1.2], rnd=0.4)    # the exit terrace: a hub
mass(-8.6, 6.6, -81.0, -96.6, 2.4)
m.trigger("goal", (-1.0, 3.6, -92.0), (14, 4, 2), name="goal")
on("high", "middle_brake", "middle_rush", "bside")
W(-1.0, 3.6, -93.0)
# The tower: masses round a 2.4 x 3.2 m doorway at y 20, in line with the wall-top so it's seen
# from the courtyard over everything; warm light deep inside it.
TX, TZ, DY = -4.0, -102.0, 22.0
mass(TX - 8.0, TX + 8.0, TZ + 4.0, TZ - 4.0, DY, far=True)          # below the doorway
mass(TX - 8.0, TX - 1.2, TZ + 4.0, TZ - 4.0, 40.0, far=True)        # left of it
mass(TX + 1.2, TX + 8.0, TZ + 4.0, TZ - 4.0, 40.0, far=True)        # right of it
m.block((TX, (DY + 3.2 + 40.0) / 2, TZ), [2.4, 40.0 - DY - 3.2, 8.0], surface="facade")   # above it
m.block((TX, DY + 1.8, TZ - 3.5), [2.4, 3.6, 1.0], surface="facade")                       # its back
m.lamp((TX, DY + 1.6, TZ - 2.95), (2.3, 3.1, 0.1), color=WARM, light=2.6)                 # the doorway's back, glowing
# A start line where the climb begins (the timer runs from here).
m.trigger("start", (-3.0, 0.0, 6.0), (12, 4, 1), name="start")

# ---- Overhead: cables slung across the slot, a pipe up the tower ----------------------------------
for (z, h) in ((-18.0, 13.0), (-33.0, 17.0), (-52.0, 15.0), (-76.0, 14.0), (-88.0, 12.0)):
    for k in range(3):
        a = (-30.0, h + k * 0.3, z + k * 0.5)
        b = (30.0, h + 1.0 + k * 0.3, z - 1.5 + k * 0.5)
        mid = (0.0, h - 2.4, z - 0.7 + k * 0.5)
        m.pipe([a, mid, b], r=0.03, color=(0.05, 0.05, 0.06))
m.pipe([(3.9, -20.0, -60.0), (3.9, 11.6, -60.0), (3.9, 11.6, -66.0)], r=0.14, color=(0.17, 0.18, 0.2))

# ---- Silhouettes beyond: a punched arcade wall to the west, a leaning buttress to the east --------
for k in range(6):   # an arcade: piers with dark openings between (no glow)
    z = -14.0 - k * 6.0
    mass(-34.0, -32.0, z, z - 3.4, 8.0, far=True)
m.block((-33.0, 9.0, -30.5), [2.0, 2.0, 36.0], surface="facade")   # the arcade's lintel band
m.block((-33.0, 13.0, -30.5), [2.0, 6.0, 36.0], surface="facade")
mass(30.0, 36.0, -50.0, -58.0, 22.0, lean=-8.0, far=True)            # a leaning buttress
mass(32.0, 46.0, -60.0, -96.0, 26.0, yaw=4.0, far=True)

# ---- The graphic layer (docs/DESIGN_SYSTEM.md 7.6; owner: "not washed out, the Marathon look") ---
# Flat fields of colour that carry information, no lettering: a band's chevrons where a line
# needs that band, ink-and-bone hazard where you drop, a big band symbol over the launcher, a bone
# leading line along the catwalk; light shafts under the lamps for the bright shapes.
def decal(pos, rot, size, pattern="chevrons", band=-1, ink=False, pitch=0.6, flip=False):
    m.add("decal", pos, size=list(size), pattern=pattern, band=band, ink=ink, pitch=pitch, flip=flip, rot=list(rot))


def shaft(pos, size, rot=(0, 0, 0), strength=0.3):
    m.add("shaft", pos, size=list(size), color=[0.92, 0.9, 0.86], strength=strength, rot=list(rot))


UP = (-90, 0, 0)
decal((-1.13, 7.6, -48.5), (0, -90, 0), (9.0, 1.1), band=1, flip=True)              # Drift: wall-run the tower here
decal((13.6, 2.03, -41.0), (-90, 90, 0), (5.0, 1.4), band=0)                        # Court 2: Still, to the brake line
decal((7.6, 2.03, -41.0), (-90, 90, 0), (5.0, 1.4), band=2)                         #          Rush, to the ramp roof
decal((14.2, 4.53, -54.6), UP, (2.4, 1.6), pattern="hatch", band=0, pitch=0.45)     # Still caps ahead: shed speed
decal((-1.95, -11.97, -54.5), (-90, 90, 0), (4.0, 1.2), band=1)                     # B-side: Drift up the ramp
decal((1.8, 0.03, 0.55), UP, (4.6, 0.9), pattern="hatch", ink=True, pitch=0.5)      # the blind drop's edge
decal((-3.35, 5.03, -40.4), UP, (2.0, 0.7), pattern="hatch", ink=True, pitch=0.5)    # the gap's edge
decal((-10.5, 4.6, -2.97), (0, 0, 0), (2.6, 2.6), pattern="symbol", band=1)         # the launcher is Drift
decal((4.98, 6.6, -19.0), (0, -90, 0), (19.0, 0.35), pattern="solid")              # a bone line along the catwalk
decal((9.0, -2.97, -77.6), (-90, -90, 0), (3.0, 1.2))                               # J1: the climbs are this way
shaft((-12.3, 3.0, 12.0), (0.3, 3.0, 1.9))                                          # under the courtyard lamp
shaft((5.1, 4.8, -41.5), (0.3, 2.8, 1.9))                                           # under Court 2's lamp
shaft((7.0, 0.0, -76.0), (0.3, 3.0, 1.9))                                           # by J1
shaft((TX, DY + 1.6, TZ + 4.2), (1.2, 16.0, 4.5), rot=(-90, 0, 0), strength=0.22)  # the landmark doorway's beam


def _aabb(p):
    """A block's rough world box (yawed ones by their diagonal)."""
    (x, y, z), (sx, sy, sz) = p["pos"], p["size"]
    if abs(p.get("rot", [0, 0, 0])[1]) > 0.01:
        r = math.hypot(sx, sz) / 2
        return (x - r, y - sy / 2, z - r, x + r, y + sy / 2, z + r)
    return (x - sx / 2, y - sy / 2, z - sz / 2, x + sx / 2, y + sy / 2, z + sz / 2)


# Punched openings that cut into another mass (a roof, a neighbour) poke through it: drop them.
_open_ids = {o["id"] for o, _ in OPENINGS}
_solids = [p for p in m.data["pieces"] if p["kind"] == "block" and p["id"] not in _open_ids and min(p["size"]) > 0.5]
_drop = []
for o, base in OPENINGS:
    a = _aabb(o)
    a = (a[0] + 0.08, a[1] + 0.08, a[2] + 0.08, a[3] - 0.08, a[4] - 0.08, a[5] - 0.08)
    for q in _solids:
        if q is base:
            continue
        b = _aabb(q)
        if all(a[i] < b[i + 3] and b[i] < a[i + 3] for i in range(3)):
            _drop.append(o["id"])
            break
m.data["pieces"] = [p for p in m.data["pieces"] if p["id"] not in _drop]
print("dropped openings cutting into other masses:", _drop)

m.save()
# For the score card (tools/score_card.py): each route's tier, and the speed puzzles as built.
routes["_meta"] = {
    "tiers": {"high": "speed", "middle_brake": "safe", "middle_rush": "safe", "bside": "bside"},
    "safe": "middle_brake",
    "puzzles": [{"kind": "brake_to_enter", "route": "middle_brake"}, {"kind": "collapse_sprint", "route": "bside"},
                {"kind": "gear_bridge", "route": "middle_rush"}],
}
(ROOT / "tests" / "the_slot_routes.json").write_text(json.dumps(routes, indent=1))
print("wrote data/maps/the_slot.json", len(m.data["pieces"]), "pieces;", {k: len(v) for k, v in routes.items()}, "waypoints")
