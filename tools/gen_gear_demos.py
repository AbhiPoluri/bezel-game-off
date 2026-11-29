"""The gear direction demos (owner 2026-11-18): four short levels, one idea each, so the owner can
play them and pick a direction for the gear. Writes data/maps/gear_<a..d>.json and the bot routes
tests/gear_<a..d>_routes.json. Each map turns its rules on with "gear_rules" (scripts/dims/gear_rules.gd).

  python3 tools/gen_gear_demos.py [a b c d]

Rules every demo keeps (docs/DECISIONS.md): no text or signs in the world ("stencils": false), black
windows only, no railings, nothing floats (every block stands on the street), a safe line and a faster
line that uses the mechanic, never a brake.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STREET = -30.0  # every building stands on the street


class Map:
    def __init__(self, name, rules, spawn=(0.0, 0.05, 0.0), yaw=0.0, kill_y=-22.0):
        self.name = name
        self.pieces = []
        self.n = 1
        self.m = {"name": name, "look": "city", "story": "", "stencils": False, "gear_rules": rules,
                  "gear_config": {}, "kill_y": kill_y, "merge_solids": False,
                  # The city look the generated districts use (city_24): dark grade, a black abyss
                  # under the roofs, a skyline round the course.
                  "atmos": {"fog_floor": -12.0, "fog_floor_density": 0.03, "fog": 1.45, "scatter": 0.12,
                            "ambient": 0.85, "moon": 0.72, "moon_dir": [-30.0, -62.0], "shadow_dist": 90.0,
                            "ramp_hi": 0.66, "ramp_gamma": 1.25, "city_glow": 0.9, "city_col": [0.6, 0.33, 0.15],
                            "sky_fog": 0.6},
                  "concrete": {"panels": 1.0, "panel_size": [3.2, 3.4], "abyss": [-12.0, 30.0]},
                  "backdrop": {"rect": [-40.0, -430.0, 40.0, 20.0], "seed": 7, "structures": 170, "root_y": -91.5,
                               "near_lo": -14.0, "near_hi": 22.0, "margin": 560.0, "clear": 30.0,
                               "haze_floor": -12.0, "abyss": [-12.0, 30.0]},
                  "spawn": {"pos": list(spawn), "yaw": yaw}}
        self.routes = {}

    def _id(self):
        i = "p%d" % self.n
        self.n += 1
        return i

    def add(self, kind, **kw):
        p = {"id": self._id(), "kind": kind}
        p.update(kw)
        self.pieces.append(p)
        return p

    def building(self, x0, x1, z0, z1, top, band=-1, bottom=STREET, windows=True, **extra):
        """A solid mass from the street up to `top`, x0..x1 by z0..z1 (z0 > z1: the run goes -z)."""
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        sx, sz = abs(x1 - x0), abs(z0 - z1)
        h = top - bottom
        p = self.add("block", pos=[cx, bottom + h / 2, cz], size=[sx, h, sz], rot=[0, 0, 0], band=band,
                     surface="concrete", **extra)
        if windows and band == -1 and h > 8:
            # Windows start well under the route (-8 m), so none sit where a roof meets a wall.
            self.facade_windows(x0, x1, z0, z1, min(top - 2.5, -8.0), bottom)
        return p

    def facade_windows(self, x0, x1, z0, z1, top, bottom):
        """Black windows (owner: black windows only) on the four faces, under the roof line."""
        h = max(2.0, top - bottom - 4.0)
        cy = bottom + 2.0 + h / 2
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        sx, sz = abs(x1 - x0), abs(z0 - z1)
        for pos, w, yaw in (([cx, cy, max(z0, z1)], sx, 0), ([cx, cy, min(z0, z1)], sx, 180),
                            ([max(x0, x1), cy, cz], sz, 90), ([min(x0, x1), cy, cz], sz, -90)):
            if w < 3.0:
                continue
            self.add("windows", pos=pos, size=[w - 1.0, h], rot=[0, yaw, 0], cell=[2.2, 3.2], win=[1.0, 1.6],
                     lit=0.0, seed=self.n)

    def stairs(self, x0, x1, z_start, y_start, steps, rise=0.42, run=1.3, dz=-1):
        """A flight of solid steps (each down to the street), climbing toward dz from z_start."""
        y = y_start
        for k in range(steps):
            y += rise
            za = z_start + dz * k * run
            self.building(x0, x1, za, za + dz * run, y, windows=False)
        return y

    def ramp(self, x, z0, y0, z1, y1, width, band=-1, bury=1.5):
        """A slab whose top runs from (x, y0, z0) down to (x, y1, z1) heading -z (Arena.ramp's maths),
        its low end carried on into the roof below so there's no lip."""
        import math
        run = abs(z1 - z0)
        drop = y0 - y1
        th = math.atan2(drop, run)
        # Bury the low end: carry the slope on past z1.
        z1b = z1 - bury * math.cos(th)
        y1b = y1 - bury * math.sin(th)
        run = abs(z1b - z0)
        drop = y0 - y1b
        length = math.hypot(run, drop)
        n = (0.0, math.cos(th), -math.sin(th))
        mid = (x, (y0 + y1b) / 2, (z0 + z1b) / 2)
        c = [mid[0] - n[0] * 0.5, mid[1] - n[1] * 0.5, mid[2] - n[2] * 0.5]
        p = self.add("block", pos=c, size=[width, 1.0, length], rot=[-math.degrees(th), 0, 0], band=band,
                     surface="concrete")
        # Nothing floats: a stepped buttress under the slab, down to the street, each step just
        # under the slab's underside at its lower end.
        za, zb = (z0, z1) if y0 < y1 else (z1, z0)   # low end first
        ylo, yhi = min(y0, y1), max(y0, y1)
        seg = 3.0
        k = 0
        span = abs(z1 - z0)
        while k * seg < span - 0.01:
            d0 = k * seg
            d1 = min(span, d0 + seg)
            zz0 = za - (d0 if zb < za else -d0)
            zz1 = za - (d1 if zb < za else -d1)
            under = ylo + (yhi - ylo) * (d0 / span) - 1.0 / math.cos(th) - 0.02
            if under > STREET + 0.5:
                self.add("block", pos=[x, (STREET + under) / 2, (zz0 + zz1) / 2], size=[width - 0.2, under - STREET, abs(zz1 - zz0)],
                         rot=[0, 0, 0], band=band, surface="concrete")
            k += 1
        return p

    def stairs_x(self, z0, z1, x_start, y_start, steps, rise=0.42, run=1.2, dx=1):
        """A flight of solid steps across the run (along x, toward dx), between z0 and z1."""
        y = y_start
        for k in range(steps):
            y += rise
            xa = x_start + dx * k * run
            self.building(min(xa, xa + dx * run), max(xa, xa + dx * run), z0, z1, y, windows=False)
        return y

    def trigger(self, kind, pos, size, name=""):
        return self.add("trigger", pos=list(pos), trigger=kind, name=name or kind, size=list(size), band=-1, aim=None)

    def lamp(self, pos, color=(1.0, 0.9, 0.76), light=1.6, size=(0.3, 0.3, 0.6)):
        return self.add("lamp", pos=list(pos), size=list(size), color=list(color), light=light, rot=[0, 0, 0])

    def save(self):
        self.m["pieces"] = self.pieces
        self.m["next_id"] = self.n
        (ROOT / "data/maps" / (self.name + ".json")).write_text(json.dumps(self.m, indent=1))
        (ROOT / "tests" / (self.name + "_routes.json")).write_text(json.dumps(self.routes, indent=1))
        print("wrote", self.name, len(self.pieces), "pieces;", ", ".join("%s %d wps" % (k, len(v)) for k, v in self.routes.items()))


def wp(x, y, z, **f):
    return [x, y, z, f]


# ------------------------------------------------------------------------------------------------
# A: gears change you. Each gear is a body: Still grips and climbs, Drift floats, Rush sprints.
# Two cycles: up through the gears (climb, glide, sprint, climb) and back down (slide into a
# sprint, turn down to glide, turn down to climb). Each beat has a slower common detour.
# ------------------------------------------------------------------------------------------------
def demo_a():
    m = Map("gear_a", "bodies", spawn=(0.0, 0.05, 2.0))
    W = 4.0  # main line half-width
    # R0: the start roof. Run up to Still's pace.
    m.building(-W, W, 8, -40, 0.0)
    m.trigger("start", (0, 0.0, -2), (8, 4, 2))
    # Beat 1, grip wall: R1 is 6 m up. Still climbs it; Drift and Rush can't.
    m.building(-W, W, -40, -78, 6.0)
    # Its detour: steps out to the right along the wall face, a deck back over to R1 (+34 m).
    m.stairs_x(-34, -40, W, 0.0, 14, run=1.2, dx=1)
    m.building(W, W + 17.0, -40, -46, 6.0, windows=False)
    # Beat 2, glide gap: 13 m to R2, 2 m lower. Drift floats it; Still and Rush drop short.
    m.building(-W, W, -91, -205, 4.0)
    # Under the gap: the catch deck (a 7 m drop), then steps up R2's left side.
    m.building(-W - 1, W + 1, -78, -91, -1.0, windows=False)
    m.stairs(-W - 6, -W, -91, -1.0, 12, run=1.15, dz=-1)
    # Beat 3, sprint: 110 m of open roof on R2. Rush runs it at 18; Drift at 14.
    # Beat 4, grip wall: R3 is 6 m above R2. Turn down to Still (free) and climb.
    m.building(-W, W, -205, -232, 10.0)
    m.stairs_x(-199, -205, -W, 4.0, 14, run=1.2, dx=-1)
    m.building(-W - 17.0, -W, -205, -211, 10.0, windows=False)
    # Cycle 2, down through the gears. R3's far end drops away as a long slide ramp onto R4.
    m.ramp(0, -232.0, 10.0, -259.0, 1.6, 2 * W)
    m.building(-W, W, -236, -255, 0.5, windows=False)            # under the ramp: nothing floats
    # R4: the second sprint, 70 m, then a gap of 12 m to R5 (2 m lower): turn down to Drift and float.
    m.building(-W, W, -255, -330, 1.6)
    m.building(-W, W, -342, -370, -0.4)
    m.building(-W - 1, W + 1, -330, -342, -5.0, windows=False)   # catch deck under the gap
    m.stairs(W, W + 6, -342, -5.0, 11, run=1.1, dz=-1)
    # The finish: R6, 6 m above R5. Turn down to Still and climb onto the goal roof.
    m.building(-W, W, -370, -395, 5.6)
    m.stairs_x(-364, -370, -W, -0.4, 14, run=1.2, dx=-1)
    m.building(-W - 17.0, -W, -370, -376, 5.6, windows=False)
    m.trigger("goal", (0, 5.6, -388), (8, 4, 6))
    for x, y, z in ((W - 0.3, 2.5, -30), (-W + 0.3, 8.5, -60), (W - 0.3, 6.5, -140), (-W + 0.3, 12.5, -220),
                    (W - 0.3, 3.5, -300), (-W + 0.3, 8.0, -385)):
        m.lamp((x, y, z))

    # Routes. "fast": every beat the intended body. "drift": a generalist who stays in Drift and
    # takes the detours where Drift can't go.
    fast = [
        wp(0, 0, -2), wp(0, 0, -30), wp(0, 0, -39.4, climb=True), wp(0, 6, -42, climb=True), wp(0, 6, -46),
        wp(0, 6, -60), wp(0, 6, -70, gear=1), wp(0, 6, -77.4, jump=True, gear=1),
        wp(0, 4, -96, gear=1), wp(0, 4, -110, gear=2), wp(0, 4, -150, gear=2), wp(0, 4, -190, gear=2),
        wp(0, 4, -196, gear=0), wp(0, 4, -204.4, climb=True, gear=0), wp(0, 10, -207, climb=True, gear=0), wp(0, 10, -211, gear=0),
        wp(0, 10, -228, gear=0), wp(0, 6, -240, crouch=True), wp(0, 2, -256, crouch=True),
        wp(0, 1.6, -262, gear=1), wp(0, 1.6, -275, gear=2), wp(0, 1.6, -315, gear=2),
        wp(0, 1.6, -322, gear=1), wp(0, 1.6, -329.4, jump=True, gear=1), wp(0, -0.4, -348, gear=1),
        wp(0, -0.4, -360, gear=0), wp(0, -0.4, -369.4, climb=True, gear=0), wp(0, 5.6, -372, climb=True, gear=0), wp(0, 5.6, -376, gear=0),
        wp(0, 5.6, -390, gear=0),
    ]
    m.routes["fast"] = fast
    # "safe": never shift. Still climbs the walls fine, but drops short at both gaps and takes the
    # catch deck and the steps back up.
    m.routes["safe"] = [
        wp(0, 0, -2), wp(0, 0, -30), wp(0, 0, -39.4, climb=True), wp(0, 6, -42, climb=True), wp(0, 6, -46),
        wp(0, 6, -76), wp(0, -1, -84), wp(-6.5, -1, -89.5), wp(-7, 4, -104.5), wp(0, 4, -109),
        wp(0, 4, -196), wp(0, 4, -204.4, climb=True), wp(0, 10, -207, climb=True), wp(0, 10, -211),
        wp(0, 10, -228), wp(0, 6, -240, crouch=True), wp(0, 2, -256), wp(0, 1.6, -328),
        wp(0, -5, -336), wp(6.5, -5, -341), wp(7, -0.4, -353.5), wp(0, -0.4, -357),
        wp(0, -0.4, -369.4, climb=True), wp(0, 5.6, -372, climb=True), wp(0, 5.6, -376), wp(0, 5.6, -390),
    ]
    # "drift": a generalist who stays in Drift: can't climb, so takes both stair detours.
    m.routes["drift"] = [
        wp(0, 0, -2), wp(0, 0, -20), wp(0, 0, -26, gear=1), wp(3.5, 0, -36.5, gear=1), wp(20.4, 5.9, -37, gear=1),
        wp(20.0, 6, -43, gear=1), wp(3.0, 6, -43, gear=1), wp(0, 6, -50, gear=1),
        wp(0, 6, -70, gear=1), wp(0, 6, -77.4, jump=True, gear=1), wp(0, 4, -96, gear=1),
        wp(0, 4, -195, gear=1), wp(-3.5, 4, -202, gear=1), wp(-20.4, 9.9, -202, gear=1), wp(-20.0, 10, -208, gear=1),
        wp(-3.0, 10, -208, gear=1), wp(0, 10, -215, gear=1),
        wp(0, 10, -228, gear=1), wp(0, 6, -240, crouch=True, gear=1), wp(0, 2, -256, crouch=True, gear=1),
        wp(0, 1.6, -322, gear=1), wp(0, 1.6, -329.4, jump=True, gear=1), wp(0, -0.4, -348, gear=1),
        wp(0, -0.4, -362, gear=1), wp(-3.5, -0.4, -367, gear=1), wp(-20.4, 5.5, -367, gear=1), wp(-20.0, 5.6, -373, gear=1),
        wp(-3.0, 5.6, -373, gear=1), wp(0, 5.6, -380, gear=1), wp(0, 5.6, -390, gear=1),
    ]
    m.save()


# ------------------------------------------------------------------------------------------------
# B: gears change the city. Whole structures take a different pose in each gear and move there in
# 0.25 s when you shift; the other gears' poses show as ghosts. A bridge slides out in Drift, a
# tower sinks in Still, a drawbridge tilts up into a ramp in Drift, a gap closes in Rush.
# ------------------------------------------------------------------------------------------------
def morph(m, mid, size, poses):
    m.m["gear_config"].setdefault("morphs", []).append(
        {"id": mid, "size": list(size), "surface": "concrete",
         "poses": {str(k): {"pos": [round(c, 3) for c in v[0]], "rot": list(v[1]) if len(v) > 1 else [0, 0, 0]}
                   for k, v in poses.items()}})


def demo_b():
    import math
    m = Map("gear_b", "city", spawn=(0.0, 0.05, 2.0))
    m.m["gear_config"]["flow_band_cap"] = True  # each gear caps your run pace: turning up is going faster
    W = 4.0
    m.building(-W, W, 8, -45, 0.0)
    m.trigger("start", (0, 0.0, -2), (8, 4, 2))
    # Beat 1, the bridge: a 14 m gap. In Still the deck is housed in R0's roof; in Drift and Rush it
    # slides out across. Catch deck under the gap, steps back up R1's left side.
    morph(m, "bridge", (2 * W, 0.8, 14.6), {0: ((0, -1.6, -37.7),), 1: ((0, -0.4, -52.2),)})
    m.building(-W, W, -59, -140, 0.0)
    m.building(-W - 1, W + 1, -45, -59, -9.0, windows=False)   # deep, so the gap reads as a gap
    m.stairs(-W - 6, -W, -59, -9.0, 21, rise=0.43, run=1.1, dz=-1)
    # Beat 2, the tower: 9 m of concrete across R1. In Drift and Rush it stands 8 m tall; in Still it
    # sinks to a 1 m step you vault at speed. The way round is down a level and back up the steps.
    morph(m, "tower", (2 * W, 9.0, 6.0), {0: ((0, -3.5, -95.0),), 1: ((0, 3.5, -95.0),)})
    m.building(W, W + 7, -82, -108, -2.6, windows=False)
    for k in range(6):  # steps down onto the side deck and back up at its far end
        m.building(W, W + 7, -76 - k * 1.0, -77 - k * 1.0, -0.43 * (k + 1), windows=False)
        m.building(W, W + 7, -114 + k * 1.0, -113 + k * 1.0, -0.43 * (k + 1), windows=False)
    # Beat 3, the drawbridge: in Still it lies flat on a pier, short of R2's 8 m wall; in Drift and
    # Rush it tilts up into a ramp onto R2. Still's way up is the steps on the left.
    z0, y0, z1, y1 = -138.0, -0.57, -168.0, 7.95
    L = math.hypot(z1 - z0, y1 - y0)
    th = math.atan2(y1 - y0, abs(z1 - z0))
    nrm = (0.0, math.cos(th), math.sin(th))  # the top's normal (rising toward -z)
    mid = (0.0, (y0 + y1) / 2 - nrm[1] * 0.5, (z0 + z1) / 2 - nrm[2] * 0.5)
    morph(m, "drawbridge", (2 * W, 1.0, L), {0: ((0, -0.52, z0 - L / 2),), 1: (mid, (math.degrees(th), 0, 0))})
    m.building(-W, W, -165, -168, -1.02, windows=False)  # the pier the flat deck rests on
    m.building(-W, W, -168, -230, 8.0)
    m.stairs(-W - 6, -W, -146, 0.0, 18, rise=0.44, run=1.2, dz=-1)
    m.building(-W - 6, -W, -167.6, -173, 7.92, windows=False)  # landing beside R2
    # Beat 4, the closing gap: 16 m. Two slabs are housed in the towers either side; in Rush they
    # slide in and close it. Catch deck below, steps back up.
    m.building(-W - 10, -W, -230, -238, 15.0)   # the left slab's housing
    m.building(W, W + 10, -238, -246, 15.0)     # the right slab's housing
    morph(m, "door_l", (2 * W, 0.8, 8.0), {0: ((-W - 5.2, 7.6, -234.0),), 2: ((0, 7.6, -234.0),)})
    morph(m, "door_r", (2 * W, 0.8, 8.0), {0: ((W + 5.2, 7.6, -242.0),), 2: ((0, 7.6, -242.0),)})
    m.building(-W, W, -230, -246, 1.0, windows=False)   # catch deck
    m.building(-W, W, -246, -372, 8.0)
    # Beat 5, the zipper: three walls across R3, 16 m apart. The first and last sink in Still, the
    # middle one in Drift: down, up, down, without slowing. The way round is a lower lane on the
    # right, down steps and back up.
    for zc, low in ((-292.0, 0), (-308.0, 1), (-324.0, 0)):
        tall = (0, 11.5, zc)
        short = (0, 4.5, zc)
        morph(m, "zip%d" % int(-zc), (2 * W, 9.0, 4.0), {0: (short if low == 0 else tall,), 1: (short if low == 1 else tall,),
                                                         2: (tall,)})
    for k in range(8):
        m.building(W, W + 7, -276 - k * 1.0, -277 - k * 1.0, 8.0 - 0.44 * (k + 1), windows=False)
        m.building(W, W + 7, -346 + k * 1.0, -345 + k * 1.0, 8.0 - 0.44 * (k + 1), windows=False)
    m.building(W, W + 7, -284, -338, 8.0 - 0.44 * 8, windows=False)
    m.building(-W - 6, -W, -238, -240, 1.0, windows=False)   # a landing off the deck
    m.stairs(-W - 6, -W, -240, 1.0, 16, rise=0.44, run=1.1, dz=-1)
    m.building(-W - 6, -W, -257.6, -262, 8.04, windows=False)
    m.trigger("goal", (0, 8.0, -364), (8, 4, 6))
    for x, y, z in ((W - 0.3, 2.5, -30), (-W + 0.3, 2.5, -100), (W - 0.3, 10.5, -200), (-W + 0.3, 10.5, -270)):
        m.lamp((x, y, z))
    m.routes["fast"] = [
        wp(0, 0, -2), wp(0, 0, -30), wp(0, 0, -38, gear=1), wp(0, 0, -52, gear=1), wp(0, 0, -78, gear=1),
        wp(0, 0, -86, gear=0), wp(0, 1, -95, gear=0), wp(0, 0, -104, gear=0), wp(0, 0, -112, gear=1),
        wp(0, 0, -136, gear=1), wp(0, 4, -153, gear=1), wp(0, 8, -172, gear=1), wp(0, 8, -205, gear=1),
        wp(0, 8, -215, gear=2), wp(0, 8, -228, gear=2), wp(0, 7.6, -238, gear=2), wp(0, 8, -255, gear=2),
        wp(0, 8, -276, gear=2), wp(0, 8, -284, gear=0), wp(0, 9, -292, gear=0), wp(0, 8, -300, gear=1),
        wp(0, 9, -308, gear=1), wp(0, 8, -316, gear=0), wp(0, 9, -324, gear=0), wp(0, 8, -340, gear=1),
        wp(0, 8, -368, gear=1),
    ]
    # Never shift (Still): drop into the bridge gap and climb out, the tower is a step, the stairs
    # up to R2, the catch deck at the closing gap.
    m.routes["safe"] = [
        wp(0, 0, -2), wp(0, 0, -44), wp(0, -9, -50), wp(-4.5, -9, -58), wp(-6.5, -8.5, -61), wp(-7, 0, -81.5),
        wp(-2, 0, -84), wp(0, 0, -88),
        wp(0, 1, -95), wp(0, 0, -140), wp(-2.5, 0, -145), wp(-6.5, 0.4, -147), wp(-7, 7.9, -168), wp(-6, 7.9, -171),
        wp(-1, 8, -172), wp(0, 8, -229), wp(0, 1, -236), wp(-3, 1, -238.6), wp(-6.5, 1, -239.2), wp(-7, 8, -258.5),
        wp(-2, 8, -260.5), wp(0, 8, -270), wp(3, 8, -274.5), wp(7.5, 6, -280), wp(7.5, 4.5, -300),
        wp(7.5, 4.5, -330), wp(7.5, 6, -342), wp(2.5, 8, -347.5), wp(0, 8, -368),
    ]
    m.save()


# ------------------------------------------------------------------------------------------------
# C: high gear is the risk. Three lines stacked over one street: Rush beams (thin, gaps, lips) at
# 8 m, a wide Drift deck at 4 m, the street. Each gear caps your pace, Rush highest. A mistake in a
# high gear (bonk, heavy landing, falling off) drops you a gear onto the line below; Rush-only
# ramps lift you back up if you can find the speed again.
# ------------------------------------------------------------------------------------------------
def demo_c():
    import math
    m = Map("gear_c", "risk", spawn=(0.0, 16.05, 4.0))
    # Each gear sets your run pace (u/s, flow bonus): Still ~8-9.7, Drift ~12.5-13.7, Rush ~16.5-17.7.
    m.m["gear_config"].update({"flow_band_cap": True, "pace": {"0": [320.0, 3.0], "1": [492.0, 2.0], "2": [650.0, 2.0]}})
    # The start: a tall roof and a slide ramp down to the fork at 8 m (speed for Drift, then Rush).
    m.building(-4, 4, 8, -4, 16.0)
    m.trigger("start", (0, 16.0, 2), (8, 4, 2))
    m.ramp(0, -4.0, 16.0, -34.0, 8.0, 8.0)
    m.building(-4, 4, -10, -30, 9.0, windows=False)     # under the ramp
    m.building(-4, 4, -30, -46, 8.0)                    # the fork, P0
    # The street (Still's line), 24 m wide, all the way, and the steps down to it from P0.
    m.building(-12, 12, -46, -330, 0.0)
    for k in range(18):  # steps down the right side of P0 to the street
        m.building(4, 9, -30 - k * 1.0, -31 - k * 1.0, 8.0 - 0.44 * (k + 1), windows=False)
    # The Drift deck at 4 m: a band-1 slab on band-1 piers, x -6..4. A common ramp from P0's left
    # takes Drift down to it.
    m.ramp(-6, -30.0, 8.0, -52.0, 4.0, 4.0)
    m.building(-8, -4, -30, -52, 3.9, windows=False)    # under the ramp
    for za, zb in ((-46, -120), (-120, -200), (-200, -300)):
        m.add("block", pos=[-1, 3.6, (za + zb) / 2], size=[10, 0.8, abs(za - zb)], rot=[0, 0, 0], band=1, surface="concrete")
        for z in range(int(za) - 2, int(zb), -18):
            for x in (-5.4, 3.4):
                m.add("block", pos=[x, 1.6, z], size=[0.8, 3.2, 0.8], rot=[0, 0, 0], band=1, surface="concrete")
    # Drift's way up onto the finish: a common ramp on the deck's left half, 4 -> 8 m.
    m.ramp(-4, -300.0, 4.0, -330.0, 8.0, 4.0)
    # Rush beams at 8 m: 1.8 m wide, 5-7 m gaps with jogs, lips to jump. Band-2 piers to the street.
    beams = [(-46, -92, 0.0), (-98, -128, 1.0), (-134, -176, -0.8), (-183, -214, 0.6), (-220, -262, -0.6),
             (-268, -300, 0.4), (-306, -330, 0.0)]
    for za, zb, x in beams:
        m.add("block", pos=[x, 7.6, (za + zb) / 2], size=[1.8, 0.8, abs(za - zb)], rot=[0, 0, 0], band=2, surface="concrete")
        for z in (za - 0.6, zb + 0.6):
            m.add("block", pos=[x, 3.6, z], size=[0.6, 7.2, 0.6], rot=[0, 0, 0], band=2, surface="concrete")
    # Gantries: a Rush bar across the beam at head height (1.15 m clear). Slide under or bonk.
    gantries = [(-112, 1.0), (-196, 0.6), (-280, 0.4)]
    for z, x in gantries:
        m.add("block", pos=[x, 9.45, z], size=[3.4, 0.6, 0.6], rot=[0, 0, 0], band=2, surface="concrete")
        for sx in (-1.5, 1.5):
            m.add("block", pos=[x + sx, 4.875, z], size=[0.4, 9.75, 0.4], rot=[0, 0, 0], band=2, surface="concrete")
    # Rush's way back up: a Rush pad flush with the deck (turn up on it), then a Rush ramp to the
    # beams and a link across. All on band-2 supports down to the street.
    for z0, bx in ((-224.0, -0.6),):
        m.add("block", pos=[-3.2, 3.6, z0 + 3.5], size=[1.8, 0.8, 7.0], rot=[0, 0, 0], band=2, surface="concrete")
        m.ramp(-3.2, z0, 4.0, z0 - 22.0, 8.0, 1.8, band=2)
        m.add("block", pos=[-3.2, 1.6, z0 - 2.0], size=[1.0, 3.2, 14.0], rot=[0, 0, 0], band=2, surface="concrete")
        m.add("block", pos=[(-4.1 + bx) / 2, 7.6, z0 - 24.0], size=[abs(-4.1 - bx), 0.8, 4.0], rot=[0, 0, 0], band=2,
              surface="concrete")
    # The street's way up to the finish: a common ramp on the right, 0 -> 8 m.
    m.ramp(9, -282.0, 0.0, -330.0, 8.0, 6.0)
    # The finish roof.
    m.building(-12, 12, -330, -352, 8.0)
    m.trigger("goal", (0, 8.0, -342), (24, 4, 6))
    for x, y, z in ((3.7, 10.5, -40), (-11.7, 2.5, -120), (-11.7, 2.5, -220), (11.7, 10.5, -345)):
        m.lamp((x, y, z))
    lane = [wp(0, 16, 0), wp(0, 12, -18, crouch=True), wp(0, 10, -26, crouch=True, gear=1), wp(0, 8, -36, gear=2)]
    hi = list(lane)
    for (za, zb, x), nxt in zip(beams, beams[1:] + [None]):
        hi.append(wp(x, 8, za - 3, gear=2))
        for z, lx in gantries:
            if zb < z < za:
                hi.append(wp(x, 8, z + 7.0, gear=2))
                hi.append(wp(x, 8, z - 2.0, gear=2, crouch=True))
        if nxt:
            hi.append(wp(x, 8, zb + 0.6, gear=2, jump=True))
    hi.append(wp(0, 8, -346, gear=2))
    m.routes["rush"] = hi
    # Lose the line at the first lip (no jump: a stumble drops you to the deck), run the deck at
    # Drift's pace, turn up onto the first Rush ramp and finish on the beams.
    rec = []
    for w in hi:
        if w[2] > -96:
            rec.append(w)
    rec += [wp(1.0, 8, -101, gear=2), wp(1.0, 8, -110), wp(1.0, 4, -118, gear=1), wp(-3.2, 4, -200, gear=1),
            wp(-3.2, 4, -219.5, gear=1), wp(-3.2, 4, -223, gear=2), wp(-3.2, 6, -235, gear=2), wp(-3.2, 8, -247, gear=2), wp(-0.6, 8, -249, gear=2),
            wp(-0.6, 8, -258, gear=2)]
    rec += [w for w in hi if w[2] < -261]
    m.routes["recover"] = rec
    m.routes["drift"] = [wp(0, 16, 0), wp(0, 12, -18, crouch=True), wp(0, 10, -26, crouch=True, gear=1),
                         wp(-4, 8, -31, gear=1), wp(-6, 6, -42, gear=1), wp(-3, 4, -56, gear=1), wp(-3, 4, -150, gear=1),
                         wp(-4.5, 4, -250, gear=1), wp(-4, 4, -298, gear=1), wp(-4, 8, -332, gear=1), wp(0, 8, -346, gear=1)]
    m.routes["still"] = [wp(0, 16, 0), wp(0, 12, -18, crouch=True), wp(0, 8, -28), wp(6.5, 8, -29.5),
                         wp(6.5, 0, -50), wp(8, 0, -100), wp(9, 0, -278), wp(9, 8, -331), wp(0, 8, -346)]
    m.save()


# ------------------------------------------------------------------------------------------------
# D: shift mid-move. A snap braid (four wall-runs over a drop, each wall in the other gear and 2 m
# off the last: shift on the wall and you snap across) and a hop chain (pads that alternate Still
# and Drift over a gap: shift in each jump). Shifts chained off the ground count up.
# ------------------------------------------------------------------------------------------------
def low_road_exit(m, z_end, y_deck, y_top, x_deck=-8.0):
    """The way up from a catch deck: steps out sideways from its far end, a landing back to the
    next roof (out and back: falling costs ~60 m). Returns the waypoints for it."""
    import math
    n = int(math.ceil((y_top - y_deck) / 0.42 - 0.3))
    m.stairs_x(z_end + 6, z_end, x_deck, y_deck, n, rise=0.42, run=1.05, dx=-1)
    x_out = x_deck - n * 1.05
    m.building(x_out, 0, z_end, z_end - 6, y_top, windows=False)
    return [wp(x_deck + 1.0, y_deck, z_end + 3), wp(x_deck - 1.0, y_deck + 0.4, z_end + 3), wp(x_out + 1.5, y_top - 0.2, z_end + 3),
            wp(x_out + 1.5, y_top, z_end - 3), wp(-1.0, y_top, z_end - 3)]


def demo_d():
    m = Map("gear_d", "midmove", spawn=(2.0, 0.05, 2.0))
    m.building(-4, 4, 8, -40, 0.0)
    m.trigger("start", (2, 0.0, -2), (8, 4, 2))
    # Beat 1, the snap braid, on the right over a 12 m drop. Faces at x 4 (Drift) and x 6 (Still).
    walls = [(1, 4.0, -33, -50), (0, 6.0, -46, -66), (1, 4.0, -62, -82), (0, 6.0, -78, -98)]
    for band, face, za, zb in walls:
        m.add("block", pos=[face + 0.5, (STREET + 5.0) / 2, (za + zb) / 2], size=[1.0, 5.0 - STREET, abs(za - zb)],
              rot=[0, 0, 0], band=band, surface="concrete")
    # The catch deck under the braid (12 m down) and steps back up to R1 at its far end.
    m.building(-8, 8, -40, -100, -12.0, windows=False)
    exit1 = low_road_exit(m, -100.0, -12.0, -1.0)
    # R1: where the braid comes down, and the run-up to the drop chain.
    m.building(0, 8, -96, -152, -1.0)
    # Beat 2, the drop chain: five pads stepping down 1.4 m each over a gap, alternating Drift and
    # Still. Run off each edge and turn the bezel in the fall to land on the next. Each on its pier.
    pads = []
    z = -154.5
    for k in range(5):
        band = 1 if k % 2 == 0 else 0
        top = -1.0 - 1.4 * (k + 1)
        pads.append((band, z, z - 7.0, top))
        m.add("block", pos=[2.0, top - 0.4, z - 3.5], size=[6.0, 0.8, 7.0], rot=[0, 0, 0], band=band, surface="concrete")
        m.add("block", pos=[2.0, (STREET + top - 0.8) / 2, z - 3.5], size=[1.2, top - 0.8 - STREET, 1.2], rot=[0, 0, 0],
              band=band, surface="concrete")
        z -= 9.5
    r2 = -1.0 - 1.4 * 6
    m.building(-8, 8, -152, -202, -16.0, windows=False)    # catch deck under the chain
    exit2 = low_road_exit(m, -202.0, -16.0, r2)
    m.building(0, 8, -202, -240, r2)                        # R2
    # Beat 3, the cross braid: a corridor over a drop, walls 3 m apart, the right ones Drift, the
    # left ones Still. Each shift snaps you across to the other side.
    cross = [(1, "r", -235, -252), (0, "l", -248, -266), (1, "r", -262, -280), (0, "l", -276, -296)]
    for band, side, za, zb in cross:
        face = 5.0 if side == "r" else 2.0
        cx = face + 0.5 if side == "r" else face - 0.5
        m.add("block", pos=[cx, (STREET + r2 + 6.0) / 2, (za + zb) / 2], size=[1.0, r2 + 6.0 - STREET, abs(za - zb)],
              rot=[0, 0, 0], band=band, surface="concrete")
    m.building(-8, 8, -240, -296, r2 - 12.0, windows=False)  # catch deck under the corridor
    exit3 = low_road_exit(m, -296.0, r2 - 12.0, r2)
    m.building(0, 8, -292, -330, r2)                          # R3, the finish
    m.trigger("goal", (4, r2, -322), (8, 4, 6))
    for x, y, z in ((-3.7, 2.5, -20), (7.7, 1.5, -120), (7.7, 1.5, -220)):
        m.lamp((x, y, z))
    # Never shift (Still): off R0 onto the catch deck, steps up to R1, off its end onto the next
    # deck (clear of the pads), steps up to R2, off it onto the corridor's deck, steps up to R3.
    m.routes["safe"] = (
        [wp(2, 0, -2), wp(-2, 0, -36), wp(-2, -12, -46)] + exit1 +
        [wp(2, -1, -110), wp(2, -1, -146), wp(-2.5, -1, -151), wp(-2.5, -16, -160)] + exit2 +
        [wp(2, r2, -212), wp(2, r2, -234), wp(-2.5, r2, -239), wp(-2.5, r2 - 12, -246)] + exit3 +
        [wp(3, r2, -310), wp(4, r2, -324)])
    m.save()


if __name__ == "__main__":
    which = sys.argv[1:] or ["a"]
    for w in which:
        {"a": demo_a, "b": demo_b, "c": demo_c, "d": demo_d}[w]()
