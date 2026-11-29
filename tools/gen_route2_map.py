"""Route 2, "Sublevel": the metro network (owner-approved plan, 2026-11-14). Writes
data/maps/route2.json, a map the owner can open in the map editor (F1) and change.
Run: python3 tools/gen_route2_map.py

Layout (docs: qa/out/route2_v4_network.png; references: qa/out/route2_refs_board.png):
  ASH STREET    start. Street stairs down to the ticket hall. Two ways on: the escalators to
                Halden, or the broken escalator shaft (behind a shutter solid in Still) down to
                Line 2.
  HALDEN        a curved two-track station on Line 1 (Still trains on the south track, Drift
                trains on the north). You arrive on the south platform; the tube to Kerr carries
                the north track, so cross the Still track to reach it, and run the tube in Still
                (the Drift trains pass through you). Or the service gallery from the east end,
                or the old line west to Marrow.
  SHAFT         the broken escalator shaft: a long slide with two missing panels bridged in
                Drift then Rush; it drops you onto Line 2's express track (Rush trains) in Rush.
  KERR          an interchange: Line 1 (upper, one track) crosses over Line 2 (lower, two
                tracks, 12 m below); stairs between them.
  MARROW        the dead station west on the old line: lights out, an old train left in it.
                On by the flooded bore (water slows you; a Drift catwalk over it) or the old
                passage down to Kerr lower.
  THE THROAT    north of Kerr lower Line 2 splits: the express (Rush) keeps east to the relay;
                the switched line goes to the relay or to the depot by your gear.
  DEPOT 12      sidings of parked trains over pits (slide under) or their roofs (climb), a slow
                Still shunter; Line 1 north and the flooded bore come in here too.
  RELAY, SHOP   rob the relay (the alarm shutters slam behind you); Wren's shop is the goal.
Depths: street/ticket hall 0, Line 1 level -7.44, deep level -19.44 (track beds 1.2 lower).
Trains come and go through blast doors (no tunnel you can walk into ends).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from map_kit import Map, Path2, COLD, SODIUM, DEAD, YELLOW  # noqa: E402

m = Map("route2", look="sublevel", story="res://data/story/route2.json", seed=11)
Y0 = 0.0
YH = -35 * math.tan(math.radians(12))   # Line 1 platforms (-7.44)
YD = YH - 12.0                          # the deep level (-19.44)
BED = 1.2                               # track beds sit this far under the platforms
S, D, R, X = 0, 1, 2, 3
WARM = (1.0, 0.8, 0.55)
RED = (1.0, 0.12, 0.1)


def eye(x, y, z):
    return (x, y, z)


# =================================================================================================
# ASH STREET: the street stairs and the ticket hall
# =================================================================================================
m.carve((0, 6 + 2.25, -9), [6, 4.5, 10])                                   # top of the street stairs
m.carve((0, 3 + 2.6, -21), [6, 5.2, 17], pitch=-21.0)                    # the stairs (a slide)
m.add("carve", (0, 2.75, -43), size=[24, 5.5, 31], rot=[0, 0, 0])        # the ticket hall (z -27.5..-58.5)
m.spawn((0, 6.05, -6), 0)
m.lamp((0, 10.4, -9), (1.6, 0.06, 0.35), color=WARM, light=1.6)
# Columns, beams, the turnstile line, a kiosk, junk.
for z in (-32, -40, -48, -56):
    for x in (-6.5, 6.5):
        m.block((x, 2.75, z), [0.7, 5.5, 0.7])
for z in range(-30, -58, 4):
    m.block((0, 5.2, z), [24, 0.6, 0.4])
m.block((-7.2, 0.4, -37), [9.6, 0.8, 0.5])           # the turnstile line (the west half; the east is a staff way)
for x in (-10.8, -8.4, -6.0, -3.6):
    m.prop("turnstile", (x, 0, -37), yaw=90, scale=0.8)
m.block((-9.5, 1.2, -44), [4, 2.4, 5])
for z in (-34, -46, -55):
    m.lamp((0, 5.42, z), (0.35, 0.06, 2.4), color=COLD if z != -46 else DEAD, light=1.8 if z != -46 else 0.0)
m.lamp((-6, 5.42, -52), (0.35, 0.06, 2.4), color=COLD, light=1.4)
m.trigger("checkpoint", (0, 0, -31), (20, 3, 3), name="cp_ticket")

# =================================================================================================
# HALDEN: a curved station on Line 1. West to east along an arc bulging south.
# =================================================================================================
def ahead(p, heading_deg, d):
    """The point d metres from p along heading (0 = toward -z, 90 = toward +x)."""
    h = math.radians(heading_deg)
    return (p[0] + math.sin(h) * d, p[1] - math.cos(h) * d)

halden = Path2.arc((-90.0, -110.7), 120.0, 83.8, radius=-80.0, step=4.0)
m.station(halden, YH, worn=0.2, style="working")          # still running: the photo
H_ALONG = halden.length()
# The escalators: from the ticket hall's west side down to an underpass beneath Halden, with
# stairs up to both platforms (nobody has to cross the tracks unless they choose to).
YU = YH - 6.0                      # the underpass floor (its ceiling clears the track beds)
def slope(a, ya, b, yb, width, h, extra=3.0):
    dx, dz = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dz)
    yaw = math.degrees(math.atan2(dx, dz))
    pitch = math.degrees(math.atan2(ya - yb, ln))
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    m.carve((mid[0], (ya + yb) / 2 + h / 2, mid[1]), [width, h, ln + extra], yaw=yaw, pitch=pitch)
    return ln, yaw, pitch


esc_top, esc_end = (-6.0, -50.0), (-38.0, -80.0)
esc_len, esc_yaw, esc_pitch = slope(esc_top, Y0, esc_end, YU, 8.0, 5.2)
ESC_A, ESC_B = esc_top, esc_end  # kept: esc_end is reused for the north stairs below
mid = ((esc_top[0] + esc_end[0]) / 2, (esc_top[1] + esc_end[1]) / 2)
for lat in (-1.4, 1.4):  # the dead escalators' balustrades (lanes to slide down)
    ox, oz = math.cos(math.radians(esc_yaw)) * lat, -math.sin(math.radians(esc_yaw)) * lat
    m.block((mid[0] + ox, (Y0 + YU) / 2 + 0.55, mid[1] + oz), [0.35, 1.1, esc_len], yaw=esc_yaw, pitch=esc_pitch)
und = Path2.line([(-38.0, -78.0), (-40.0, -132.0)], step=4.0)
m.tube(und, YU, 5.0, 3.6)
m.tunnel_lamps(und, YU + 3.6, step=9.0, worn=0.5, color=SODIUM, light=1.4)
# The stairs up run beside the underpass, not over it (carving the underpass under a stair would
# take its floor away), joined to it by short landings.
m.add("carve", (-35.0, YU + 1.8, -78.5), size=[12.0, 3.6, 5.0], rot=[0, 0, 0])           # landing to the south stairs
slope((-31.0, -80.0), YU, (-31.0, -95.0), YH, 3.4, 3.6)        # up to the south platform
m.add("carve", (-42.5, YU + 1.8, -132.5), size=[9.0, 3.6, 5.0], rot=[0, 0, 0])           # landing to the north stairs
slope((-45.0, -130.0), YU, (-45.0, -108.0), YH, 3.4, 3.6)      # up to the north platform
esc_end = (-45.0, -108.0)
m.trigger("checkpoint", (-38.5, YU, -90.0), (4, 3, 6), name="cp_halden")
m.trigger("hint", (-45.0, YH, -108.5), (4, 4, 2), name="tip_licensed",
          aim=(halden.offset(10, -2.2)[0], YH - 0.5, halden.offset(10, -2.2)[1]))

# Line 1's trains. The Still line runs the south track (lateral +2.2) west to east and leaves by a
# portal curving south-east; the Drift line comes from Kerr down the tube onto the north track
# (-2.2) and leaves west by a portal curving south-west.
south = [(p[0], YH - BED, p[1]) for p in (halden.offset(i, 2.2) for i in range(len(halden.pts)))]
north = [(p[0], YH - BED, p[1]) for p in (halden.offset(i, -2.2) for i in range(len(halden.pts)))]
# Portals: short curving tunnels into blast doors.
west_in = Path2.arc(halden.offset(0, 2.2), 120.0 + 180.0, 26.0, radius=-40.0, step=3.0)  # back out of the west end, curving south
east_out = Path2.arc(halden.offset(len(halden.pts) - 1, 2.2), halden.end_heading(), 26.0, radius=40.0, step=3.0)
west_out = Path2.arc(halden.offset(0, -2.2), 120.0 + 180.0, 26.0, radius=-40.0, step=3.0)
for pth in (west_in, east_out, west_out):
    m.tube(pth, YH - BED, 5.0, 5.2)
    m.bed(pth, YH - BED)
still_l1 = [(p[0], YH - BED, p[1]) for p in reversed(west_in.pts)] + south[1:] + [(p[0], YH - BED, p[1]) for p in east_out.pts[1:]]

# =================================================================================================
# THE TUBE: Line 1's north track from Halden's east end, north-east to Kerr upper.
# =================================================================================================
kerr_up = Path2.line([(40.0, -150.0), (100.0, -186.0)], step=4.0)        # Kerr upper: one track, WSW to ENE
# Straight out of Halden and straight into Kerr (the curves sit in the tunnel, not the stations),
# corners rounded so a train runs it smoothly.
_h_end = halden.offset(len(halden.pts) - 1, -2.2)
_k_head = kerr_up.heading(1)
tube = Path2.line([_h_end, ahead(_h_end, halden.end_heading(), 12.0), (16.0, -126.0),
                   ahead(kerr_up.pts[0], _k_head + 180.0, 14.0), kerr_up.pts[0]], step=3.0, radius=28.0)
m.tube(tube, YH - BED, 5.6, 5.4)
m.bed(tube, YH - BED)
m.tunnel_lamps(tube, YH - BED + 5.4, step=13.0, worn=0.5)
m.trigger("hint", (halden.offset(len(halden.pts) - 2, -2.2)[0], YH - BED, halden.offset(len(halden.pts) - 2, -2.2)[1]),
          (5, 4, 3), name="hint_tube")

# =================================================================================================
# THE SERVICE GALLERY: from Halden's north platform, a narrow cable tunnel north of the tube to Kerr
# upper's north platform.
# Its middle leg has a cable trench (2 m down) and wall brackets in Drift, then Still, then
# Drift: wall-run across, shifting as the brackets change, or drop in and climb out.
# =================================================================================================
g0 = halden.offset(len(halden.pts) - 3, -6.8)     # the north platform's east end
g1 = (-6.0, -128.0)
g2 = (14.0, -150.0)
g3 = kerr_up.offset(3, -5.2)                       # Kerr upper's north platform (cross its track to the stairs)
gallery = Path2.line([g0, g1, g2, g3], step=3.0)
m.tube(gallery, YH, 3.6, 4.2)
glen = math.dist(g1, g2)
gyaw = math.degrees(math.atan2(g2[0] - g1[0], g2[1] - g1[1]))
gmid = ((g1[0] + g2[0]) / 2, (g1[1] + g2[1]) / 2)
m.carve((gmid[0], YH - 1.0, gmid[1]), [3.6, 2.0, glen - 4.0], yaw=gyaw)     # the cable trench
hd = math.radians(gyaw)
fwd = (math.sin(hd), math.cos(hd))
lef = (-math.cos(hd), math.sin(hd))
for k, band in enumerate((D, S, D)):
    along = -glen / 2 + 3.0 + (k + 0.5) * ((glen - 6.0) / 3)
    c = (gmid[0] + fwd[0] * along + lef[0] * 1.55, gmid[1] + fwd[1] * along + lef[1] * 1.55)
    m.block((c[0], YH + 1.3, c[1]), [0.3, 3.0, (glen - 6.0) / 3 + 2.0], yaw=gyaw, band=band)
m.pipe([(gmid[0] - lef[0] * 1.6 - fwd[0] * glen / 2, YH + 3.2, gmid[1] - lef[1] * 1.6 - fwd[1] * glen / 2),
        (gmid[0] - lef[0] * 1.6 + fwd[0] * glen / 2, YH + 3.2, gmid[1] - lef[1] * 1.6 + fwd[1] * glen / 2)], r=0.18, color=(0.25, 0.4, 0.32))
m.tunnel_lamps(gallery, YH + 4.2, step=9.0, worn=0.6, color=COLD, light=1.2)
m.trigger("hint", (g1[0], YH, g1[1]), (3.6, 4, 2), name="hint_gallery")

# =================================================================================================
# KERR: Line 1 upper (one track) crossing over Line 2 lower (two tracks, 12 m down).
# =================================================================================================
m.station(kerr_up, YH, tracks=(0.0,), worn=0.5, platform=4.2, style="industrial")
kerr_lo = Path2.line([(78.0, -122.0), (78.0, -204.0)], step=4.0)
m.station(kerr_lo, YD, worn=0.6, style="industrial")
m.trigger("checkpoint", (kerr_up.offset(4, -4.6)[0], YH, kerr_up.offset(4, -4.6)[1]), (5, 3, 5), name="cp_kerr")
m.trigger("checkpoint", (kerr_lo.offset(4, -6.6)[0], YD, kerr_lo.offset(4, -6.6)[1]), (4, 3, 6), name="cp_kerr_lo")
# The stairs: from Kerr upper's south platform down to Kerr lower's west platform, a flight at
# 30 degrees (walkable, or slide it).
# The stairs between Kerr upper and Kerr lower: their own stair hall in the rock west of Kerr
# lower, clear of every track (owner: the old flight dropped through Kerr lower's track bed).
# A doorway in Kerr upper's south wall, a passage to the top landing, the flight south down 12 m,
# the bottom landing, and a passage east through Kerr lower's west wall onto its platform.
_ku = ((kerr_up.pts[-1][0] - kerr_up.pts[0][0]), (kerr_up.pts[-1][1] - kerr_up.pts[0][1]))
_kl = math.hypot(*_ku)
_ku = (_ku[0] / _kl, _ku[1] / _kl)
_kn = (-_ku[1], _ku[0])                                   # toward Kerr upper's south wall
_door_base = (kerr_up.pts[0][0] + _ku[0] * 17.2, kerr_up.pts[0][1] + _ku[1] * 17.2)
st_door = (_door_base[0] + _kn[0] * 6.4, _door_base[1] + _kn[1] * 6.4)
st_top = (st_door[0] + _kn[0] * 3.6, st_door[1] + _kn[1] * 3.6)
st_len = 20.8
st_bot = (st_top[0], st_top[1] + st_len)
st_land = (st_top[0], st_bot[1] + 2.0)
st_in = (kerr_lo.pts[0][0] - 9.0, st_land[1])             # Kerr lower's west wall
sdx, sdz = st_bot[0] - st_top[0], st_bot[1] - st_top[1]
st_yaw = math.degrees(math.atan2(sdx, sdz))
st_pitch = math.degrees(math.atan2(12.0, st_len))
_pd = math.degrees(math.atan2(_kn[0], _kn[1]))
m.carve(((_door_base[0] + _kn[0] * 5.4 + st_top[0]) / 2, YH + 1.7, (_door_base[1] + _kn[1] * 5.4 + st_top[1]) / 2),
        [3.6, 3.4, 3.6 + 1.0 + 2.0], yaw=_pd)                                                       # door passage
m.carve((st_top[0], YH + 1.8, st_top[1]), [4.0, 3.6, 4.0])                                          # top landing
m.carve(((st_top[0] + st_bot[0]) / 2, (YH + YD) / 2 + 2.4, (st_top[1] + st_bot[1]) / 2), [3.6, 4.8, math.hypot(st_len, 12.0) + 2.0],
        yaw=st_yaw, pitch=st_pitch)                                                                 # the flight (its length along the slope)
m.carve((st_land[0], YD + 1.8, st_land[1]), [4.0, 3.6, 4.4])                                        # bottom landing
m.carve(((st_land[0] + st_in[0]) / 2 + 0.5, YD + 1.7, st_land[1]), [st_in[0] - st_land[0] + 1.0, 3.4, 3.6])  # into Kerr lower (east)
# Dressing: handrails down both sides of the flight, a bulkhead over each landing, a way-out sign.
for lat in (-1.55, 1.55):
    m.pipe([(st_top[0] + lat, YH + 1.0, st_top[1] - 1.0), (st_bot[0] + lat, YD + 1.0, st_bot[1] + 0.6)], r=0.035, color=(0.85, 0.68, 0.2))
m.lamp((st_top[0] - 1.85, YH + 2.7, st_top[1]), (0.3, 0.2, 0.3), color=COLD, light=1.4)   # on the landing's wall
m.lamp((st_land[0], YD + 3.5, st_land[1]), (0.3, 0.2, 0.3), color=COLD, light=1.4)
m.prop("roundel_exit", (st_in[0] - 0.1, YD + 2.6, st_land[1] - 1.85), yaw=180.0)

# Line 1 north: from Kerr upper's east end, north then west and down to the depot.
# One continuous curve off Kerr upper's end (left, round to the west), then a long straight that
# drops to the depot level: no corners for a train to snap round (owner: trains turned abruptly).
_k_end = kerr_up.pts[-1]
_l1n_arc = Path2.arc(_k_end, _k_head, 30.0 * math.radians(_k_head + 90.0), radius=-30.0, step=3.0)
_l1n_w = _l1n_arc.pts[-1]
l1n = Path2(_l1n_arc.pts + Path2.line([_l1n_w, (30.0, _l1n_w[1]), (-40.0, -258.0)], step=3.0, radius=60.0).pts[1:])
# It stays at Line 1's level to x = 30, then drops to the deep level on the last leg.
pts_l1n = l1n.pts
l1n_y = []
acc = 0.0
L1N = l1n.length()
for i, p in enumerate(pts_l1n):
    if i:
        acc += math.dist(pts_l1n[i - 1], p)
    f = max(0.0, (acc - (L1N - 68.0)) / 68.0)
    l1n_y.append(YH - BED + (YD - YH) * min(f, 1.0))
for i in range(1, len(pts_l1n)):
    a, b = pts_l1n[i - 1], pts_l1n[i]
    seg = math.dist(a, b)
    yaw = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
    pitch = math.degrees(math.atan2(l1n_y[i - 1] - l1n_y[i], seg))
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    m.carve((mid[0], (l1n_y[i - 1] + l1n_y[i]) / 2 + 2.7, mid[1]), [5.6, 5.4, seg + 1.4], yaw=yaw, pitch=pitch)
m.track(l1n, YH - BED, ys=l1n_y)  # real track, climbing down with the tunnel
_l1e = l1n.pts[-1]
_l1h = math.radians(l1n.heading(len(l1n.pts) - 1))
m.block((_l1e[0], YD + 0.55, _l1e[1]), [2.6, 1.1, 0.5], yaw=math.degrees(_l1h))   # its buffer stop, at the depot
# Lamps follow the tunnel's roof down (they hung at a fixed height before: floating lights).
for k in range(3, len(pts_l1n) - 5, 5):
    q = pts_l1n[k]
    if abs(k - (len(pts_l1n) - 16)) < 9:
        continue  # the Drift portal's junction: its roof opens up there
    m.lamp((q[0], l1n_y[k] + 5.15, q[1]), (0.35, 0.06, 2.0), color=DEAD if k % 15 == 3 else COLD,
           light=0.0 if k % 15 == 3 else 1.6, yaw=l1n.heading(k))
# The Drift line: in from a portal off Line 1 north (just before the depot), down to Kerr upper,
# the tube, Halden's north track, out west.
l1n_portal = Path2.arc(pts_l1n[-12], l1n.heading(len(pts_l1n) - 12) - 180.0 + 180.0, 1.0)  # placeholder (unused)
# The Drift line's portal leaves Line 1 north as a turnout: tangent to it, curving gently away.
DRIFT_AT = len(pts_l1n) - 16
drift_src = Path2.arc(pts_l1n[DRIFT_AT], l1n.heading(DRIFT_AT), 30.0, radius=-45.0, step=3.0)
# It keeps falling at Line 1 north's grade as it peels away, so where the two tunnels overlap their
# floors meet. (It was level: its track was drawn over Line 1's falling tunnel, a floor you fell
# through, owner: "this section is bad, you walk through the floor".)
_grade = (l1n_y[DRIFT_AT + 1] - l1n_y[DRIFT_AT]) / math.dist(pts_l1n[DRIFT_AT], pts_l1n[DRIFT_AT + 1])
drift_y = []
_acc = 0.0
for i, q in enumerate(drift_src.pts):
    if i:
        _acc += math.dist(drift_src.pts[i - 1], q)
    drift_y.append(l1n_y[DRIFT_AT] + _grade * _acc)
for i in range(1, len(drift_src.pts)):
    a, b = drift_src.pts[i - 1], drift_src.pts[i]
    seg = math.dist(a, b)
    m.carve(((a[0] + b[0]) / 2, (drift_y[i - 1] + drift_y[i]) / 2 + 2.6, (a[1] + b[1]) / 2), [5.0, 5.2, seg + 1.2],
            yaw=math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])), pitch=math.degrees(math.atan2(drift_y[i - 1] - drift_y[i], seg)))
m.track(drift_src, drift_y[0], ys=drift_y)
drift_l1 = ([(p[0], y, p[1]) for p, y in zip(reversed(drift_src.pts), reversed(drift_y))][:-1]
            + [(p[0], y, p[1]) for p, y in zip(reversed(pts_l1n[:DRIFT_AT + 1]), reversed(l1n_y[:DRIFT_AT + 1]))][:-1]
            + [(p[0], YH - BED, p[1]) for p in reversed(kerr_up.pts)]
            + [(p[0], YH - BED, p[1]) for p in reversed(tube.pts)]
            + list(reversed(north))[1:]
            + [(p[0], YH - BED, p[1]) for p in west_out.pts[1:]])
m.train(drift_l1, band=D, speed=15.0, period=13.0, offset=2.0, cars=2,
        doors=[drift_l1[0], drift_l1[-1]], signals=m.signals(drift_l1, 2.4, step=30.0))
m.train(still_l1, band=S, speed=13.0, period=11.0, offset=6.0, cars=2,
        doors=[still_l1[0], still_l1[-1]], signals=m.signals(still_l1, -2.4, step=24.0))

# =================================================================================================
# THE BROKEN ESCALATOR SHAFT: the ticket hall's north-east corner, down onto Line 2's express.
# =================================================================================================
express_in = Path2.line([(80.2, -70.0), (80.2, -122.0)], step=3.0)        # the express's tunnel, from its south portal
m.tube(express_in, YD - BED, 5.2, 5.4)
m.bed(express_in, YD - BED)
sh_top = (8.0, -57.0)
sh_bot = (78.8, -104.0)
sdx, sdz = sh_bot[0] - sh_top[0], sh_bot[1] - sh_top[1]
sh_len = math.hypot(sdx, sdz)
sh_yaw = math.degrees(math.atan2(sdx, sdz))
drop = Y0 - (YD - BED)
sh_pitch = math.degrees(math.atan2(drop, sh_len))
sh_mid = ((sh_top[0] + sh_bot[0]) / 2, (sh_top[1] + sh_bot[1]) / 2)
m.carve((sh_mid[0], (Y0 + YD - BED) / 2 + 3.0, sh_mid[1]), [7.0, 6.0, sh_len + 5], yaw=sh_yaw, pitch=sh_pitch)
# The shutter at its head: solid in Still. Drift (or faster) runs through it.
m.block((sh_top[0] + 0.0, 2.6, sh_top[1] + 0.6), [6.6, 5.2, 0.5], yaw=sh_yaw, band=S)
# Two missing panels on the way down, bridged only in Drift, then only in Rush (pits under).
def shaft_point(f):
    return (sh_top[0] + sdx * f, Y0 - drop * f, sh_top[1] + sdz * f)


for f, band in ((0.36, D), (0.66, R)):
    c = shaft_point(f)
    m.carve((c[0], c[1] - 1.6, c[2]), [7.0, 3.2, 9.0], yaw=sh_yaw, pitch=sh_pitch)
    m.block((c[0], c[1] - 0.2, c[2]), [6.8, 0.3, 9.0], yaw=sh_yaw, pitch=sh_pitch, band=band)
for f in (0.12, 0.3, 0.5, 0.7, 0.88):
    c = shaft_point(f)
    m.lamp((c[0], c[1] + 5.9, c[2]), (0.4, 0.06, 2.2), color=WARM if f < 0.6 else DEAD, light=1.6 if f < 0.6 else 0.0, yaw=sh_yaw)
m.trigger("hint", (sh_top[0], Y0, sh_top[1] + 3.0), (6, 4, 2), name="tip_shaft", aim=(sh_top[0], 2.0, sh_top[1]))

# =================================================================================================
# LINE 2 and THE THROAT. Express (Rush) on the east track, the switched line on the west.
# =================================================================================================
throat_floor = YD - BED
m.add("carve", (75.0, throat_floor + 3.5, -246.0), size=[38, 7.0, 86], rot=[0, 0, 0])   # the throat cavern z -203..-289, where the tracks fan out
# Each branch leaves its trunk as a turnout (starts on the trunk's line, curves off it); every
# corner rounded (owner: rails didn't connect, trains turned abruptly through walls).
SPLIT = -236.0
e_branch = Path2.line([(80.2, SPLIT), (80.2, -258.0), (96.0, -300.0), (84.0, -350.0), (58.0, -372.0)], step=3.0, radius=28.0)
m_branch = Path2.line([(75.8, SPLIT), (75.8, -300.0), (52.0, -346.0), (28.0, -346.0)], step=3.0, radius=28.0)
w_branch = Path2.line([(75.8, SPLIT), (75.8, -260.0), (44.0, -286.0), (-24.0, -300.0)], step=3.0, radius=28.0)
def out_of_throat(br):
    """The part of a branch past the throat cavern (x 56..94, z -203..-289): its tunnel proper."""
    return Path2([p for p in br.pts if not (56.0 < p[0] < 94.0 and -289.0 < p[1] < -203.0)])


for br in (e_branch, m_branch, w_branch):
    m.tube(br, throat_floor, 5.4, 5.4)
    m.bed(br, throat_floor)
    m.tunnel_lamps(out_of_throat(br), throat_floor + 5.4, step=15.0, worn=0.6, color=SODIUM)
for x in (75.8, 80.2):
    m.bed(Path2.line([(x, -204.0), (x, SPLIT)]), throat_floor)
m.trigger("checkpoint", (66.0, throat_floor, -214.0), (6, 3, 6), name="cp_throat")
m.trigger("hint", (70.0, throat_floor, -208.0), (10, 4, 2), name="tip_switch", aim=(78.0, throat_floor + 4.5, -256.0))
# The express: south portal, Kerr lower east track, the east branch, into the relay's east door.
express = ([(p[0], YD - BED, p[1]) for p in express_in.pts]
           + [(80.2, YD - BED, z) for z in range(-126, int(SPLIT), -4)]
           + [(p[0], throat_floor, p[1]) for p in e_branch.pts[1:]])
m.train(express, band=R, speed=17.0, period=10.0, offset=0.0, cars=3,
        doors=[express[0], express[-1]], signals=m.signals(express, -2.4, step=26.0))
# The switched line: south portal, Kerr lower west track, the throat, then by your gear: the
# relay (Still, Drift) or the depot (Rush, Redline).
sw_in = Path2.line([(75.8, -82.0), (75.8, -122.0)], step=3.0)
m.tube(sw_in, YD - BED, 5.2, 5.4)
m.bed(sw_in, YD - BED)
sw_trunk = [(p[0], YD - BED, p[1]) for p in sw_in.pts] + [(75.8, YD - BED, z) for z in range(-126, int(SPLIT) - 1, -4)]
m.train(sw_trunk, band=-1, speed=16.0, period=6.0, offset=4.0, cars=2,
        branches=[[sw_trunk[-1]] + [(p[0], throat_floor, p[1]) for p in m_branch.pts],
                  [sw_trunk[-1]] + [(p[0], throat_floor, p[1]) for p in w_branch.pts]],
        switch_map=(1, 0, 0, 0),   # Still: west, to the depot. Drift and up: the middle, to the relay.
        doors=[sw_trunk[0], (m_branch.pts[-1][0], throat_floor, m_branch.pts[-1][1]), (w_branch.pts[-1][0], throat_floor, w_branch.pts[-1][1])],
        signals=m.signals(sw_trunk, 2.4, step=26.0))
# Switch lamps over the branch mouths: lit on the branch your gear sends trains down.
m.data["pieces"][-1]["switch_lamps"] = [[76.0 - 75.8, 5.0, -260.0 - (-82.0)], [72.0 - 75.8, 5.0, -262.0 - (-82.0)]]

# =================================================================================================
# THE OLD LINE, MARROW, THE OLD PASSAGE, THE FLOODED BORE
# =================================================================================================
old_line = Path2.line([halden.offset(0, -8.0), (-112.0, -134.0), (-115.4, -150.0), (-115.4, -170.0)], step=3.0)   # onto Marrow's east platform
m.tube(old_line, YH, 5.0, 5.0)
m.bed(old_line, YH)
m.tunnel_lamps(old_line, YH + 5.0, step=12.0, worn=0.9, color=SODIUM)
marrow = Path2.line([(-122.0, -166.0), (-122.0, -232.0)], step=4.0)
m.station(marrow, YH, worn=1.0, seats=False, style="abandoned")
m.parked_train(marrow, YH - BED, lateral=-2.2, s0=4.0, cars=3)
m.trigger("checkpoint", (marrow.offset(3, 6.6)[0], YH, marrow.offset(3, 6.6)[1]), (4, 3, 6), name="cp_marrow")
# The old passage: from Marrow's east platform, east and down stairs to Kerr lower's west side.
op = Path2.line([marrow.offset(9, 9.0), (-40.0, -200.0), (40.0, -178.0)], step=3.0)
m.tube(op, YH, 3.4, 3.6)
m.tunnel_lamps(op, YH + 3.6, step=14.0, worn=0.8, color=SODIUM)
op_end = op.pts[-1]
k_side = kerr_lo.offset(13, -9.0)
odx, odz = k_side[0] - op_end[0], k_side[1] - op_end[1]
o_len = math.hypot(odx, odz)
m.carve(((op_end[0] + k_side[0]) / 2, (YH + YD) / 2 + 2.0, (op_end[1] + k_side[1]) / 2), [3.4, 4.0, o_len + 3],
        yaw=math.degrees(math.atan2(odx, odz)), pitch=math.degrees(math.atan2(12.0, o_len)))
# Its foot: a flat landing through Kerr lower's wall (the sloped cut's end face left a 1.1 m sill
# of rock in the doorway).
m.carve((k_side[0] - 0.8, YD + 1.8, k_side[1]), [4.2, 3.6, 3.4])
# The flooded bore: from Marrow's north end down to the depot. Water at the bottom; a Drift
# catwalk along it (hold Drift speed or wade).
fb_slope = Path2.line([marrow.pts[-1], (-110.0, -262.0)], step=3.0)
fs_a, fs_b = fb_slope.pts[0], fb_slope.pts[-1]
f_len = math.dist(fs_a, fs_b)
m.carve(((fs_a[0] + fs_b[0]) / 2, (YH + YD) / 2 - BED / 2 + 3.0, (fs_a[1] + fs_b[1]) / 2), [6.0, 6.0, f_len + 3],
        yaw=math.degrees(math.atan2(fs_b[0] - fs_a[0], fs_b[1] - fs_a[1])), pitch=math.degrees(math.atan2(YH - YD + BED, f_len)))
fb_flat = Path2.line([(-110.0, -262.0), (-82.0, -262.0)], step=3.0)
m.tube(fb_flat, YD - BED, 6.0, 6.0)
m.add("water", (-96.0, YD - BED, -262.0), size=[30.0, 0.7, 6.0])
m.block((-96.0, YD - BED + 0.95, -264.0), [26.0, 0.25, 1.6], band=D)   # the Drift catwalk, along the south wall
m.tunnel_lamps(fb_flat, YD - BED + 6.0, step=10.0, worn=0.5, color=SODIUM)
m.trigger("checkpoint", (fs_a[0], YH, fs_a[1] - 3.0), (5, 3, 3), name="cp_flood")

# =================================================================================================
# DEPOT 12: sidings of parked trains over pits; a slow Still shunter.
# =================================================================================================
DX0, DX1, DZ0, DZ1 = -84.0, -36.0, -252.0, -330.0
m.add("carve", ((DX0 + DX1) / 2, YD + 4.5, (DZ0 + DZ1) / 2), size=[DX1 - DX0, 9.0, DZ0 - DZ1], rot=[0, 0, 0])
# Sidings run across the shed (east-west), across your way south to the exit. Each holds a dead
# two-car train with a gap at one end (alternating): go round the ends (slow), over the roofs
# (climb), or under them along the inspection pits (slide). The last siding is the shunter's: a
# slow Still train, crossing it in Still is the risk.
SIDINGS = (-268.0, -282.0, -296.0, -310.0)


def buffer_stop(x, y, z, facing):
    """A buffer stop at a siding's end: a steel frame with a striped beam (rails must end on
    something, not stop in the air)."""
    m.block((x, y + 0.55, z), [0.5, 1.1, 2.6])
    m.hazard((x + facing * 0.27, y + 0.85, z), [0.06, 0.3, 2.4])


for i, z in enumerate(SIDINGS):
    siding = Path2.line([(DX0 + 2.0, z), (DX1 - 2.0, z)], step=4.0)
    m.bed(siding, YD)
    for bx, sgn in ((DX0 + 1.6, 1.0), (DX1 - 1.6, -1.0)):
        buffer_stop(bx, YD, z, sgn)
    m.carve(((DX0 + DX1) / 2, YD - 0.7, z), [DX1 - DX0 - 6.0, 1.4, 2.0])          # the inspection pit
    gap_west = i % 2 == 0
    start = 9.0 if gap_west else 0.5
    m.parked_train(siding, YD, s0=start - 8.0 + 8.0, cars=2)
shunt_z = -322.0
shunt = Path2.line([(DX0 + 1.0, shunt_z), (DX1 - 1.0, shunt_z)], step=4.0)
m.bed(shunt, YD)
m.train([(p[0], YD, p[1]) for p in shunt.pts], band=S, speed=4.0, period=24.0, offset=0.0, cars=1,
        doors=[(shunt.pts[0][0], YD, shunt.pts[0][1]), (shunt.pts[-1][0], YD, shunt.pts[-1][1])])
# Fluorescent fittings in rows over the sidings (a few dead, a real light on every third), not
# full-width strips (they blew out to white lines).
k = 0
for z in range(int(DZ0) - 8, int(DZ1), -14):
    for x in range(int(DX0) + 6, int(DX1) - 2, 8):
        dead = (k * 7) % 11 == 0
        m.lamp((float(x), YD + 8.9, float(z)), (2.4, 0.06, 0.28), color=DEAD if dead else (0.62, 0.72, 0.76), light=0.0 if dead or k % 3 else 1.9)
        k += 1
# Steps up to the first train's roof: real treads with yellow nosing, a railing on the open side.
roof_y = YD + 3.3
n_steps = 9
for k in range(n_steps):
    rise = roof_y - YD
    top = YD + rise * (k + 1) / n_steps
    zc = SIDINGS[0] + 1.45 + 9.0 - (k + 0.5) * (9.0 / n_steps)   # from 10.5 m short of the train to its side
    m.block((-58.0, (YD + top) / 2, zc), [2.4, top - YD, 9.0 / n_steps + 0.02])
    m.lamp((-58.0, top + 0.012, zc + 9.0 / n_steps * 0.5 - 0.06), (2.4, 0.02, 0.1), color=[0.42, 0.33, 0.04], light=0.0)
for k in range(2):
    m.prop("railing", (-56.75, YD + (roof_y - YD) * (0.3 + 0.45 * k), SIDINGS[0] + 9.0 - 3.6 - 3.8 * k), yaw=90.0)
m.trigger("checkpoint", (-60.0, YD, DZ0 - 4.0), (36, 3, 3), name="cp_depot")
m.trigger("hint", (-60.0, YD, DZ0 - 7.0), (36, 4, 2), name="hint_depot")
m.add("depot", (-80.0, YD, -318.0), rot=[0, 90, 0], number=12, inside=[10.0, 5.0, 6.0], barred=True, rows=2, cols=4)

# =================================================================================================
# THE RELAY ROOM and WREN'S SHOP
# =================================================================================================
RX0, RX1, RZ0, RZ1 = 14.0, 44.0, -362.0, -392.0
m.add("carve", ((RX0 + RX1) / 2, YD + 3.5, (RZ0 + RZ1) / 2), size=[RX1 - RX0, 7.0, RZ0 - RZ1], rot=[0, 0, 0])
dr = Path2.line([(-40.0, DZ1 + 2.0), (-20.0, -350.0), (RX0 + 1.0, -376.0)], step=3.0)    # depot to relay
m.tube(dr, YD, 4.0, 4.5)
m.tunnel_lamps(dr, YD + 4.5, step=14.0, worn=0.6)
m.prop("relay_cabinet", ((RX0 + RX1) / 2, YD, -380.0))
m.lamp(((RX0 + RX1) / 2, YD + 3.2, -379.2), (0.5, 0.12, 0.1), color=RED, light=1.8)
for x in (RX0 + 3, RX1 - 3):
    for z in (RZ0 - 3, RZ1 + 3):
        m.prop("relay_cabinet", (x, YD, z), yaw=90 if x < 30 else -90)
m.trigger("checkpoint", ((RX0 + RX1) / 2, YD, -376.0), (26, 4, 4), name="alarm_relay")
# Side passages from the two Line 2 branches into the relay room (the tracks end at blast doors
# beside them), and from the west branch into the depot.
m.add("carve", (54.0, throat_floor + 2.2, -366.0), size=[20.0, 4.4, 4.0], rot=[0, 0, 0])     # east branch -> relay east wall
m.add("carve", (38.0, throat_floor + 2.2, -355.0), size=[4.0, 4.4, 16.0], rot=[0, 0, 0])     # middle branch -> relay south wall
m.add("carve", (-28.0, throat_floor + 2.2, -296.0), size=[20.0, 4.4, 4.0], rot=[0, 0, 0])    # west branch -> depot east wall (leaves the tunnel before its door)
# Alarm shutters on the ways in (behind you once you have the key).
m.add("shutter", (RX0 + 0.6, YD, -376.0), rot=[0, 90, 0], width=4.2, height=4.4, role="alarm")
m.add("shutter", (38.0, throat_floor, RZ0 + 0.6), rot=[0, 0, 0], width=4.2, height=4.4, role="alarm")
m.add("shutter", (RX1 - 0.6, throat_floor, -366.0), rot=[0, 90, 0], width=4.2, height=4.4, role="alarm")
# The way out to Wren's, and the shop.
m.add("carve", (29.0, YD + 2.0, -404.0), size=[4.0, 4.0, 26.0], rot=[0, 0, 0])
m.add("carve", (29.0, YD + 2.6, -428.0), size=[16.0, 5.2, 22.0], rot=[0, 0, 0])
m.prop("workbench", (23.0, YD, -428.0), yaw=90)
m.prop("workbench", (35.0, YD, -432.0), yaw=-90)
m.lamp((29.0, YD + 5.1, -424.0), (2.4, 0.08, 0.6), color=WARM, light=1.8)
m.lamp((29.0, YD + 5.1, -434.0), (2.4, 0.08, 0.6), color=WARM, light=1.4)
m.trigger("goal", (29.0, YD, -420.0), (14, 5, 2), name="goal")

# =================================================================================================
# DRESSING, per section, to its reference (qa/out/route2_refs_board.png): run down, dystopian.
# =================================================================================================
# The ticket hall: ticket windows lit behind grilles, junk dumped at the dead shaft head.
for x in (-10.0, -6.0):
    m.block((x, 1.4, -58.2), [3.4, 2.8, 0.4])
    m.lamp((x, 1.9, -57.95), (2.8, 0.9, 0.04), color=(0.55, 0.75, 0.7), light=0.0)
for x in (-10.0, -6.0):
    m.lamp((x, 2.55, -57.86), (3.0, 0.12, 0.24), color=WARM, light=0.8)   # a hood light along each booth's face
for (x, z, yaw) in ((10.6, -40.0, 4.0), (10.4, -33.5, -6.0)):
    m.prop("container", (x, 0.0, z), yaw=yaw + 90.0, scale=0.5, collide=True)
m.prop("barrier", (-1.0, 0.0, -57.4), yaw=90.0, collide=True)
for z in (-31.0, -42.0):
    m.prop("service_door", (11.95, 0.0, z), yaw=-90.0)
    m.prop("service_door", (-11.95, 0.0, z), yaw=90.0)
for x in (-9.0, -7.8, -6.6):
    m.prop("metro_seat", (x, 0.0, -29.0), yaw=180.0)
# More of a ticket hall: ticket machines with lit screens along the east wall, a grid of
# ceiling fittings (a third dead), cable trays and pipes overhead, a fallen ceiling panel, puddles.
for z in (-46.0, -49.0, -52.0):
    m.block((11.3, 0.9, z), [0.8, 1.8, 1.4])
    m.lamp((10.88, 1.25, z), (0.04, 0.5, 0.7), color=(0.35, 0.8, 0.75), light=0.0)
k = 0
for z in (-30.0, -38.0, -46.0, -54.0):
    for x in (-8.0, 0.0, 8.0):
        dead = k % 3 == 1
        m.lamp((x, 5.42, z), (0.35, 0.06, 2.4), color=DEAD if dead else COLD, light=0.0 if dead else 1.5)
        k += 1
for x in (-11.4, 11.4):
    m.pipe([(x, 4.7, -28.0), (x, 4.7, -58.0)], r=0.14, color=(0.28, 0.3, 0.34))
    m.pipe([(x, 4.35, -28.0), (x, 4.35, -58.0)], r=0.08, color=(0.42, 0.3, 0.22))
m.block((3.5, 0.15, -43.0), [2.6, 0.12, 1.4], yaw=28.0)
m.lamp((3.5, 5.0, -43.0), (0.3, 0.8, 0.05), color=DEAD, light=0.0)
for (x, z, w, d) in ((-3.0, -52.0, 3.0, 1.8), (5.5, -33.0, 2.2, 1.4)):
    m.lamp((x, 0.012, z), (w, 0.01, d), color=(0.05, 0.07, 0.08), light=0.0)
# The escalators: balustrade lamps down the middle.
for f in (0.42, 0.62, 0.82):  # not at the top: the hall's higher ceiling opens up there
    c = (ESC_A[0] + (ESC_B[0] - ESC_A[0]) * f, Y0 + (YU - Y0) * f, ESC_A[1] + (ESC_B[1] - ESC_A[1]) * f)
    m.lamp((c[0], c[1] + 4.9, c[2]), (0.4, 0.06, 1.8), color=WARM, light=1.6, yaw=esc_yaw)
m.dress_tunnel(und, YU, 5.0, 3.6, light_color=COLD, worn=0.5, ribs=False, step=10.0)
# The shaft (the long vaulted escalator tube): two dead escalators either side of the slide, a
# lamp post every 10 m on each balustrade, half of them out.
for lat in (-2.2, 2.2):
    ox, oz = math.cos(math.radians(sh_yaw)) * lat, -math.sin(math.radians(sh_yaw)) * lat
    m.block((sh_mid[0] + ox, (Y0 + YD - BED) / 2 + 0.6, sh_mid[1] + oz), [0.5, 1.2, sh_len - 4.0], yaw=sh_yaw, pitch=sh_pitch)
    for f in (0.1, 0.22, 0.34, 0.46, 0.58, 0.7, 0.82, 0.94):
        c = shaft_point(f)
        m.block((c[0] + ox, c[1] + 1.9, c[2] + oz), [0.12, 1.4, 0.12])
        dead = (int(f * 50) + int(lat)) % 3 == 0
        m.lamp((c[0] + ox, c[1] + 2.65, c[2] + oz), (0.12, 0.16, 0.12), color=DEAD if dead else (0.7, 0.5, 0.3), light=0.0 if dead else 1.3)
m.dress_tunnel(tube, YH - BED, 5.6, 5.4, light_color=SODIUM, worn=0.5, step=12.0)
m.dress_tunnel(gallery, YH, 3.6, 4.2, light_color=COLD, worn=0.4, pipes=False, ribs=False, step=8.0)
m.dress_tunnel(old_line, YH, 5.0, 5.0, light_color=(1.0, 0.62, 0.3), worn=0.9, step=9.0)
# The old line: a row of columns down its middle (the unused tunnel in the reference), work
# floodlights.
for i in range(3, len(old_line.pts) - 2, 3):
    q = old_line.offset(i, 0.0)
    m.block((q[0], YH + 2.5, q[1]), [0.5, 5.0, 0.5])
for i in (5, 14):
    q = old_line.offset(i, -1.9)
    m.prop("floodlight", (q[0], YH, q[1]), yaw=old_line.heading(i) + 160.0)
    m.lamp((q[0], YH + 3.2, q[1]), (0.3, 0.2, 0.3), color=(1.0, 0.7, 0.4), light=2.2)
m.dress_tunnel(op, YH, 3.4, 3.6, light_color=SODIUM, worn=0.8, ribs=False, step=12.0)
m.dress_tunnel(dr, YD, 4.0, 4.5, light_color=COLD, worn=0.5, step=11.0)
for br in (e_branch, m_branch, w_branch):
    m.dress_tunnel(out_of_throat(br), throat_floor, 5.4, 5.4, light_color=SODIUM, worn=0.6, ribs=True, step=12.0)
m.dress_tunnel(express_in, YD - BED, 5.2, 5.4, light_color=SODIUM, worn=0.6, step=12.0)
m.dress_tunnel(sw_in, YD - BED, 5.2, 5.4, light_color=SODIUM, worn=0.6, step=12.0)
# The throat: rock pillars between the fanning tracks, signal gantries, work lights.
for (x, z) in ((80.6, -272.0), (82.6, -284.0), (58.0, -240.0), (58.0, -222.0), (92.0, -240.0), (92.0, -222.0), (60.0, -212.0)):
    m.block((x, throat_floor + 3.5, z), [1.4, 7.0, 1.4])
for z in (-226.0, -250.0):
    m.block((78.0, throat_floor + 5.6, z), [22.0, 0.4, 0.4])
    for x in (75.8, 80.2):
        m.lamp((x, throat_floor + 5.2, z), (0.25, 0.4, 0.25), color=RED if x < 78 else (0.9, 0.95, 1.0), light=1.2)
for (x, z) in ((60.0, -210.0), (92.0, -262.0), (60.0, -286.0)):
    m.prop("floodlight", (x, throat_floor, z), yaw=45.0 if x < 75 else -45.0)
    m.lamp((x + (1.0 if x < 75 else -1.0), throat_floor + 3.2, z), (0.3, 0.2, 0.3), color=(1.0, 0.85, 0.6), light=2.4)
for x in (58.0, 92.0):
    m.pipe([(x, throat_floor + 6.2, -204.0), (x, throat_floor + 6.2, -288.0)], r=0.16, color=(0.3, 0.32, 0.36))
# The throat's services: pipe bundles down both walls (a red fire main, a yellow gas line, grey
# water and cable ducts), cross-runs under the ceiling every 20 m with drops down the pillars, and
# a run that dives into each branch mouth. All overhead (4.2 m and up), so they never touch a line.
T = throat_floor
FIRE, GAS, GREY, DARK = (0.85, 0.13, 0.08), (0.92, 0.72, 0.12), (0.5, 0.52, 0.55), (0.28, 0.29, 0.31)
for (x, inward) in ((56.35, 1.0), (93.65, -1.0)):
    for (dx, h, r, c) in ((0.0, 4.4, 0.2, FIRE), (0.1, 5.0, 0.12, GREY), (0.05, 5.45, 0.14, DARK), (0.12, 5.9, 0.09, GAS if inward < 0 else GREY)):
        m.pipe([(x + dx * inward, T + h, -204.0), (x + dx * inward, T + h, -288.0)], r=r, color=c)
for z in (-216.0, -236.0, -256.0, -276.0):
    m.pipe([(56.5, T + 5.45, z), (57.4, T + 6.55, z), (92.6, T + 6.55, z), (93.5, T + 5.45, z)], r=0.11, color=DARK)
    m.pipe([(56.5, T + 4.4, z + 1.2), (57.0, T + 6.3, z + 1.2), (75.0, T + 6.3, z + 1.2)], r=0.08, color=FIRE)
for (x, z) in ((58.0, -240.0), (58.0, -222.0), (92.0, -240.0), (92.0, -222.0)):
    sx = 0.85 if x < 75 else -0.85
    m.pipe([(x + sx, T + 6.55, z + 0.4), (x + sx, T + 0.25, z + 0.4), (x + sx + sx * 0.6, T + 0.25, z + 0.4)], r=0.09, color=GREY)
for (bx, bz) in ((80.2, -260.0), (75.8, -260.0), (72.0, -262.0)):
    m.pipe([(bx - 2.2, T + 6.4, -250.0), (bx - 2.2, T + 6.4, bz), (bx - 2.4, T + 5.1, bz - 4.0)], r=0.1, color=GREY)
# The throat's ceiling: rows of sodium fittings (some dead) so the fan of tracks reads, and a
# lit signal head over each branch mouth.
k = 0
for z in range(-208, -290, -10):
    for x in (62.0, 72.0, 82.0, 90.0):
        dead = (k * 5) % 7 == 0
        m.lamp((x, throat_floor + 6.92, float(z)), (0.4, 0.06, 2.2), color=DEAD if dead else SODIUM, light=0.0 if dead or k % 2 else 1.8)
        k += 1
for (x, z, c) in ((74.0, -262.0, RED), (77.5, -262.0, (0.9, 0.95, 1.0)), (82.0, -262.0, (0.55, 0.3, 1.0))):
    m.block((x, throat_floor + 4.6, z), [0.4, 0.9, 0.3])
    m.lamp((x, throat_floor + 4.8, z + 0.17), (0.22, 0.22, 0.04), color=c, light=1.0)
# The flooded bore: work lights to catch the water.
for x in (-104.0, -92.0):
    m.lamp((x, YD - BED + 5.7, -264.6), (0.3, 0.12, 0.3), color=(1.0, 0.8, 0.5), light=2.4)
# Depot 12: inspection pit edges, racks and benches along the walls, the stairs' yellow nosing.
for z in SIDINGS:
    for sz in (-1.05, 1.05):
        m.lamp(((DX0 + DX1) / 2, YD + 0.012, z + sz), (DX1 - DX0 - 6.0, 0.02, 0.12), color=[0.3, 0.22, 0.03], light=0.0)
for z in (-262.0, -300.0):
    m.prop("pipe_rack", (DX0 + 0.8, YD, z), yaw=0.0)
m.prop("workbench", (DX1 - 1.2, YD, -322.0), yaw=-90.0)
m.prop("generator", (DX0 + 2.0, YD, -326.0), yaw=90.0, collide=True)
# The relay room: racks in rows behind a cage, red light.
# Rack rows along the west and east walls, clear of all three ways in and the way out south.
for (x, zs) in ((RX0 + 3.0, (-367.0, -371.0, -385.0, -389.0)), (RX0 + 6.0, (-367.0, -371.0, -385.0, -389.0)),
                (RX1 - 4.0, (-376.0, -380.0, -385.0, -389.0)), (RX1 - 1.5, (-376.0, -380.0, -385.0, -389.0))):
    for z in zs:
        m.prop("relay_cabinet", (x, YD, z), yaw=0.0 if z > -377 else 180.0, collide=True)
m.lamp((29.0, YD + 6.9, -370.0), (6.0, 0.06, 0.4), color=(1.0, 0.25, 0.2), light=2.0)
m.lamp((29.0, YD + 6.9, -386.0), (6.0, 0.06, 0.4), color=COLD, light=2.0)
# Wren's shop: warm and cluttered.
m.lamp((24.0, YD + 4.9, -424.0), (0.4, 0.3, 0.4), color=WARM, light=2.2)
m.lamp((34.0, YD + 4.9, -434.0), (0.4, 0.3, 0.4), color=WARM, light=2.0)
m.prop("container", (24.0, YD, -436.0), yaw=90.0, scale=0.6, collide=True)
m.prop("pipe_rack", (35.5, YD, -424.0), yaw=0.0)
m.block((29.0, YD + 0.525, -437.0), [0.7, 1.05, 0.7])                                       # its pedestal
m.lamp((29.0, YD + 1.3, -437.0), (0.5, 0.5, 0.5), color=(0.4, 1.0, 0.7), light=1.4)      # the memory core

# =================================================================================================
# ROUTES for the bots (tests/route2_map_test.gd): waypoints [x, y, z, {flags}] for the leg that
# ends there: gear (the gear to be in on the leg), crouch (slide), jump (at the waypoint), climb
# (hold jump into a wall), wait (a train line to let pass before entering the leg).
# =================================================================================================
import json  # noqa: E402

BEDH = YH - BED
def W(x, y, z, **f):
    return [round(x, 2), round(y, 2), round(z, 2), f]


start = [W(0, 6, -12), W(0, Y0, -32, crouch=True), W(0, Y0, -40)]
north_track = [halden.offset(i, -2.2) for i in range(len(halden.pts))]
to_relay_tail = [W(30.0, YD, -378.0), W(29.0, YD, -394.0), W(29.0, YD, -420.0)]
depot_slalom = [W(-40.0, YD, -258.0, climb=True), W(-42.0, YD, -255.0),
                # along the north wall (clear of the roof steps), then siding 1 (gap west), 2 (gap
                # east), 3 (west), 4 (east), then the shunter's siding
                W(-81.0, YD, -255.0), W(-81.0, YD, -275.0), W(-40.0, YD, -276.0), W(-40.0, YD, -289.0),
                W(-81.0, YD, -290.0), W(-81.0, YD, -303.0), W(-40.0, YD, -304.0), W(-40.0, YD, -316.0),
                W(-40.0, YD, -328.0, wait="shunter", gear=S), W(-38.0, YD, -332.0)]
dr_pts = [W(p[0], YD, p[1]) for p in dr.pts[::4]] + [W(dr.pts[-1][0], YD, dr.pts[-1][1])]
halden_to_kerr = (start + [W(-6.0, Y0, -50.0), W(-38.0, YU, -80.0, crouch=True), W(-40.0, YU, -128.0), W(-45.0, YU, -132.5), W(-45.0, YH, -107.5)]
    + [W(halden.offset(13, -5.2)[0], YH, halden.offset(13, -5.2)[1], gear=S)]
    + [W(north_track[i][0], BEDH, north_track[i][1], gear=S) for i in range(15, len(north_track), 2)]
    + [W(p[0], BEDH, p[1], gear=S) for p in tube.pts[::4]]
    + [W(p[0], BEDH, p[1], gear=S) for p in kerr_up.pts[:8:3]])
routes = {
    # The middle: the tube in Still, down Kerr's stairs (a slide into Rush), the throat's middle
    # branch in Rush (your gear sends the switched trains west; the express can't touch you off
    # its track).
    "middle": halden_to_kerr + [W(kerr_up.offset(8, 4.0)[0], YH, kerr_up.offset(8, 4.0)[1], gear=S, climb=True),
        W(st_door[0] - _kn[0] * 1.5, YH, st_door[1] - _kn[1] * 1.5), W(st_door[0], YH, st_door[1]), W(st_top[0], YH, st_top[1]),
       W(st_bot[0], YD, st_bot[1], crouch=True), W(st_land[0], YD, st_land[1]), W(st_in[0] + 1.5, YD, st_land[1]),
       W(kerr_lo.offset(3, -6.2)[0], YD, kerr_lo.offset(3, -6.2)[1], gear=R), W(kerr_lo.offset(12, -6.2)[0], YD, kerr_lo.offset(12, -6.2)[1], gear=R)]
    + [W(kerr_lo.offset(i, -6.2)[0], YD, kerr_lo.offset(i, -6.2)[1], gear=R) for i in range(18, len(kerr_lo.pts), 2)]
    + [W(71.0, throat_floor, -232.0, gear=D), W(71.2, throat_floor, -255.0, gear=D), W(71.4, throat_floor, -266.0, gear=D),
       W(71.6, throat_floor, -278.0, gear=S), W(76.2, throat_floor, -292.0, gear=S, wait="any")]
    + [W(p[0], throat_floor, p[1], gear=S) for p in m_branch.pts if p[1] < -296.0][::4]
    + [W(38.0, throat_floor, -346.0, gear=S), W(38.0, throat_floor, -358.0), W(38.0, YD, -364.0, climb=True)] + to_relay_tail,
    # The fast: the shutter in Drift, the shaft (Drift plate, then Rush plate), shift down off the
    # express the moment you land, the express track in Drift to the throat, its east branch to
    # the relay.
    "fast": start + [W(4.0, Y0, -48.0, gear=D), W(7.8, Y0, -55.0, gear=D)]
    + [W(*shaft_point(f), gear=g, crouch=True) for f, g in ((0.2, D), (0.33, D), (0.45, R), (0.6, R), (0.75, R), (0.95, R))]
    + [W(80.2, BEDH - 12.0, -112.0, gear=D), W(80.2, BEDH - 12.0, -200.0, gear=D), W(80.2, throat_floor, -256.0, gear=D)]
    + [W(p[0], throat_floor, p[1], gear=D) for p in e_branch.pts if p[1] < -260.0][::5]
    + [W(63.0, throat_floor, -366.0, gear=D), W(46.0, throat_floor, -366.0), W(41.0, YD, -366.0, climb=True)] + to_relay_tail,
    # Line 1 all the way: the tube and Line 1 north in Still (its Drift trains pass through you),
    # through the depot.
    "line1": halden_to_kerr + [W(p[0], BEDH, p[1], gear=S) for p in kerr_up.pts[9::3]]
    + [W(p[0], y, p[1], gear=S) for p, y in list(zip(pts_l1n, l1n_y))[::4]]
    + depot_slalom + dr_pts + to_relay_tail,
    "safe": start + [W(-6.0, Y0, -50.0), W(-38.0, YU, -80.0, crouch=True), W(-40.0, YU, -128.0), W(-45.0, YU, -132.5), W(-45.0, YH, -107.5)]
    + [W(*halden.offset(i, -7.0), YH) if False else W(halden.offset(i, -7.0)[0], YH, halden.offset(i, -7.0)[1]) for i in range(10, -1, -3)]
    + [W(old_line.offset(i, 1.3)[0], YH, old_line.offset(i, 1.3)[1]) for i in range(0, len(old_line.pts), 4)]
    + [W(marrow.offset(i, 5.9)[0], YH, marrow.offset(i, 5.9)[1]) for i in range(2, len(marrow.pts), 2)]
    + [W(-122.0, YH, -236.0), W(-110.0, YD - BED, -262.0, crouch=True), W(-96.0, YD - BED, -262.0), W(-84.0, YD - BED, -262.0), W(-80.0, YD, -262.0, climb=True)]
    + [W(-81.0, YD, -264.0), W(-81.0, YD, -275.0), W(-40.0, YD, -276.0), W(-40.0, YD, -289.0)]
    + depot_slalom[6:] + dr_pts + to_relay_tail,
}
# The other connections (every way on must reach the goal: no dead ends).
south_side = start + [W(-6.0, Y0, -50.0), W(-38.0, YU, -80.0, crouch=True), W(-34.0, YU, -78.5), W(-31.0, YU, -81.0), W(-31.0, YH, -96.0)]
# Down the throat's west side (the owner narrowed it to x 69..94: keep inside, clear of the
# west branch's tunnel mouth), then across the trunk in Still once it's clear.
throat_m = ([W(71.0, throat_floor, -232.0, gear=D), W(71.2, throat_floor, -255.0, gear=D), W(71.4, throat_floor, -266.0, gear=D),
             W(71.6, throat_floor, -278.0, gear=S), W(76.2, throat_floor, -292.0, gear=S, wait="any")]
            + [W(p[0], throat_floor, p[1], gear=S) for p in m_branch.pts if p[1] < -296.0][::4]
            + [W(38.0, throat_floor, -346.0, gear=S), W(38.0, throat_floor, -358.0), W(38.0, YD, -364.0, climb=True)] + to_relay_tail)
kl_west = [W(kerr_lo.offset(i, -6.2)[0], YD, kerr_lo.offset(i, -6.2)[1], gear=R) for i in range(14, len(kerr_lo.pts), 2)]
north_side = start + [W(-6.0, Y0, -50.0), W(-38.0, YU, -80.0, crouch=True), W(-40.0, YU, -128.0), W(-45.0, YU, -132.5), W(-45.0, YH, -107.5)]
routes["gallery"] = (north_side + [W(halden.offset(i, -6.8)[0], YH, halden.offset(i, -6.8)[1]) for i in range(12, len(halden.pts) - 3, 3)]
    + [W(g0[0], YH, g0[1]), W(g1[0], YH, g1[1])]
    + [W(gmid[0] - fwd[0] * glen * 0.3, YH - 2.0, gmid[1] - fwd[1] * glen * 0.3), W(gmid[0] + fwd[0] * (glen / 2 - 2.2), YH - 2.0, gmid[1] + fwd[1] * (glen / 2 - 2.2)),
       W(g2[0], YH, g2[1], climb=True), W(g3[0], YH, g3[1]), W(kerr_up.offset(5, -4.6)[0], YH, kerr_up.offset(5, -4.6)[1], gear=S),
       W(kerr_up.offset(7, 0.0)[0], BEDH, kerr_up.offset(7, 0.0)[1], gear=S), W(kerr_up.offset(8, 4.0)[0], YH, kerr_up.offset(8, 4.0)[1], gear=S, climb=True),
       W(st_door[0] - _kn[0] * 1.5, YH, st_door[1] - _kn[1] * 1.5), W(st_door[0], YH, st_door[1]), W(st_top[0], YH, st_top[1]),
       W(st_bot[0], YD, st_bot[1], crouch=True), W(st_land[0], YD, st_land[1]), W(st_in[0] + 1.5, YD, st_land[1]),
       W(kerr_lo.offset(3, -6.2)[0], YD, kerr_lo.offset(3, -6.2)[1], gear=R), W(kerr_lo.offset(12, -6.2)[0], YD, kerr_lo.offset(12, -6.2)[1], gear=R)]
    + kl_west + throat_m)
routes["old_passage"] = (routes["safe"][:routes["safe"].index(next(w for w in routes["safe"] if abs(w[2] + 236.0) < 0.1))][:-6]
    + [W(op.pts[0][0], YH, op.pts[0][1])] + [W(q[0], YH, q[1]) for q in op.pts[4::6]] + [W(op_end[0], YH, op_end[1]),
       W(k_side[0], YD, k_side[1]), W(k_side[0] + 1.6, YD, k_side[1]), W(k_side[0] + 1.9, YD, k_side[1] - 6.0)]   # out of the doorway, then north
    + kl_west[1:] + throat_m)   # run the stairs, stand up and turn before the platform edge
routes["west_branch"] = (routes["middle"][:routes["middle"].index(next(w for w in routes["middle"] if abs(w[0] - 71.0) < 0.1 and abs(w[2] + 232.0) < 0.1))]
    + [W(71.0, throat_floor, -232.0, gear=D), W(71.2, throat_floor, -255.0, gear=D)]
    + [W(p[0], throat_floor, p[1], gear=D) for p in w_branch.pts if p[0] < 70.0][::4]   # once clear of the shared trunk
    + [W(-18.0, throat_floor, -298.5, gear=D), W(-21.0, throat_floor, -295.5, gear=D), W(-35.0, throat_floor, -295.5), W(-38.5, YD, -295.5, climb=True), W(-40.0, YD, -303.0), W(-40.0, YD, -316.0),
       W(-40.0, YD, -328.0, wait="shunter", gear=S), W(-38.0, YD, -332.0)] + dr_pts + to_relay_tail)
(Path(__file__).resolve().parent.parent / "tests" / "route2_routes.json").write_text(json.dumps(routes, indent=0))
(Path(__file__).resolve().parent.parent / "tests" / "route2_cuts.json").write_text(json.dumps(
    [{"name": p["id"], "c": p["pos"], "size": p["size"], "rot": [math.radians(p["rot"][0]), math.radians(p["rot"][1])]}
     for p in m.data["pieces"] if p["kind"] == "carve"]))

# Eye-level review shots of every section (tests/capture_map.gd).
def shot(name, x, y, z, yaw_to, pitch=-3.0, dim=0, tick=0):
    yaw = math.degrees(math.atan2(-(yaw_to[0] - x), -(yaw_to[1] - z)))
    return {"name": name, "pos": [x, y + 1.7, z], "yaw": yaw, "pitch": pitch, "dim": dim, "tick": tick}


hm = halden.offset(6, -6.8)
shots = [
    shot("01_ticket_hall", 0.0, Y0, -30.0, (0.0, -60.0)),
    shot("02_shaft_mouth", 2.0, Y0, -46.0, (8.0, -57.0)),
    shot("03_escalators", -6.0, Y0, -48.0, (-38.0, -80.0), pitch=-12.0),
    shot("04_underpass", -38.0, YU, -84.0, (-40.0, -126.0)),
    shot("05_halden_north", hm[0], YH, hm[1], halden.offset(16, -6.8), tick=900),
    shot("06_halden_track", north_track[4][0], BEDH, north_track[4][1], north_track[14], tick=1500),
    shot("07_tube", tube.pts[4][0], BEDH, tube.pts[4][1], tube.pts[14], tick=2000),
    shot("08_shaft_down", *shaft_point(0.08), (sh_bot[0], sh_bot[1]), pitch=-12.0, dim=1),
    shot("09_kerr_upper", kerr_up.offset(2, -4.6)[0], YH, kerr_up.offset(2, -4.6)[1], kerr_up.offset(12, -4.6)),
    shot("10_kerr_lower", kerr_lo.offset(2, -6.6)[0], YD, kerr_lo.offset(2, -6.6)[1], kerr_lo.offset(16, -6.6), tick=700),
    shot("11_throat", 68.0, throat_floor, -226.0, (76.0, -280.0), tick=1200),
    shot("12_gallery", g1[0], YH, g1[1], g2),
    shot("13_old_line", old_line.pts[3][0], YH, old_line.pts[3][1], old_line.pts[-1]),
    shot("14_marrow", marrow.offset(1, 6.0)[0], YH, marrow.offset(1, 6.0)[1], marrow.offset(14, 6.0)),
    shot("15_flooded", -108.0, YD - BED, -262.0, (-84.0, -262.0), dim=1),
    shot("16_depot", -60.0, YD, -256.0, (-60.0, -300.0), pitch=-6.0),
    shot("17_relay", 18.0, YD, -366.0, (29.0, -380.0)),
    shot("18_shop", 29.0, YD, -419.0, (29.0, -435.0)),
]
(Path(__file__).resolve().parent.parent / "qa" / "out" / "route2_shots.json").write_text(json.dumps(shots))

# Doorways cut through station walls after the stations were dressed (the old passage's stairs
# into Kerr lower, both ends of the Kerr stair hall): clear the wall dressing out of them (a steel
# pilaster and a fire cabinet stood in the old passage's doorway).
OPENINGS = [(k_side[0], YD, k_side[1]), (st_in[0], YD, st_in[1]), (st_door[0], YH, st_door[1])]


def _in_opening(p):
    x, y, z = p["pos"]
    for ox, oy, oz in OPENINGS:
        if math.hypot(x - ox, z - oz) < 2.6 and oy - 0.5 < y < oy + 5.5:
            return True
    return False


m.data["pieces"] = [p for p in m.data["pieces"]
                    if not (_in_opening(p) and (p["kind"] in ("prop", "hazard")
                                                or (p["kind"] == "block" and max(p["size"][0], p["size"][2]) < 2.0)
                                                or (p["kind"] == "lamp" and p["size"][1] > 0.035)))]
# Floor paint (the platform edges) never runs over the stairwell cut through Kerr upper's
# platform (it floated over the hole).
def _in_stairwell(x, z):
    ux, uz = sdx_st / st_len, sdz_st / st_len
    rx, rz = x - (st_top[0] + st_bot[0]) / 2, z - (st_top[1] + st_bot[1]) / 2
    return abs(rx * ux + rz * uz) < st_len / 2 + 2.0 and abs(-rx * uz + rz * ux) < 1.8 + 0.4


sdx_st, sdz_st = st_bot[0] - st_top[0], st_bot[1] - st_top[1]
m.data["pieces"] = [p for p in m.data["pieces"]
                    if not (p["kind"] == "lamp" and p["size"][1] <= 0.035 and abs(p["pos"][1] - YH) < 0.1
                            and _in_stairwell(p["pos"][0], p["pos"][2]))]
out = m.save()
print("wrote", out, len(m.data["pieces"]), "pieces")
print(f"YH {YH:.2f} YD {YD:.2f}  halden {H_ALONG:.0f} m  shaft {sh_len:.0f} m at {sh_pitch:.1f} deg  escalator {esc_len:.0f} m at {esc_pitch:.1f} deg  stairs {st_len:.0f} m at {st_pitch:.1f} deg")
