"""The Gauntlet: Bezel's tutorial (owner 2026-11-21: "a titanfall gauntlet style tutorial with
sections to teach u every concept and movement tech"; then "a circular building with different
sections teaching u different mechanics" -> "hub with wings", "stylise it clean white and bright").

A round white atrium with doorways all round it. Each open doorway leads down a straight wing that
teaches one move through its geometry: the only way past is to do the move. The end of a wing
marks it done and puts you back in the hub (level.gd _wing_done); a fall puts you back at the
wing's start (map "stations": true). Wings are added a few at a time with the owner's sign-off.

    python3 -I tools/gauntlet/build_gauntlet.py   # writes data/maps/gauntlet.json, data/story/gauntlet.json

Wings so far (local frame: u along the wing from the hub's wall, v across; ground top y = 0):
  run    a long straight: hold forward, flow builds (flat out = faster)
  vault  a 1.0 m lip (vaulted at a run), then a 2.6 m wall (Space at the wall climbs it)
  slide  a bar with 1.1 m under it (only a slide gets under), then a 12 m gap that a plain jump
         falls short of and a slide long-jump clears (tests/gauntlet_test.gd)
"""
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
R_HUB = 16.0      # the atrium's radius (its wall's inner face)
WALL_T = 1.0
HUB_H = 10.0
W = 7.0           # a wing's width
HALF = W / 2
WHITE = 1.45      # tone: the walls' white (DimLayer.city_palette: 1 is the common grey)
FLOOR = 0.85      # the floors a light grey under them, so the walls stand up
OBST = 0.3        # obstacles in charcoal (owner: "way too white": the moves have to read)
TRIM = 0.82       # the hallway walls: a light grey against the white floors, so the edges read
SLOTS = 6         # doorways round the hub (owner: "fewer, bigger lessons")
FLOOR_BOTTOM = -48.0   # how deep the hallways' walls go (the Redline chute drops 24 m)
KILL_Y = -40.0

pieces = []
_id = [0]


def nid():
    _id[0] += 1
    return f"p{_id[0]}"


def r3(v):
    return [round(x, 3) for x in v]


def block(center, size, yaw_deg=0.0, tone=WHITE, surface="concrete", pitch=0.0):
    pieces.append({"id": nid(), "kind": "block", "pos": r3(center), "size": r3(size), "rot": [round(pitch, 3), round(yaw_deg, 3), 0.0],
                   "band": -1, "surface": surface, "tone": tone})


class Wing:
    """A wing's local frame: u along (out from the hub), v across (right), y up."""

    def __init__(self, slot):
        self.th = 2 * math.pi * slot / SLOTS
        self.dir = (math.sin(self.th), -math.cos(self.th))     # (x, z) of +u
        self.right = (math.cos(self.th), math.sin(self.th))    # (x, z) of +v

    def at(self, u, v, y):
        u += R_HUB
        return [self.dir[0] * u + self.right[0] * v, y, self.dir[1] * u + self.right[1] * v]

    def box(self, v0, y0, u0, v1, y1, u1, tone=WHITE, surface="concrete", band=-1):
        """A block from local corner to corner (band >= 0: solid only in that gear)."""
        c = self.at((u0 + u1) / 2, (v0 + v1) / 2, (y0 + y1) / 2)
        block(c, [abs(v1 - v0), abs(y1 - y0), abs(u1 - u0)], -math.degrees(self.th), tone, surface)
        if band >= 0:
            pieces[-1]["band"] = band

    def ramp(self, u0, y0, u1, y1, thick=1.0):
        """A sloped floor from (u0, y0) down/up to (u1, y1), its top surface on that line."""
        length = math.hypot(u1 - u0, y1 - y0)
        ang = math.atan2(y0 - y1, u1 - u0)                       # > 0: going down as u grows
        # the slab's middle sits half a thickness under the line's middle
        mu, my = (u0 + u1) / 2 + math.sin(ang) * thick / 2, (y0 + y1) / 2 - math.cos(ang) * thick / 2
        block(self.at(mu, 0.0, my), [W, thick, length], -math.degrees(self.th), FLOOR, "tiles", -math.degrees(ang))

    def gear_floor(self, u0, u1, band, top=0.0):
        """A gear-only platform: solid in its gear, a ghost in the others."""
        self.box(-HALF, top - 0.6, u0, HALF, top, u1, 1.0, "concrete", band)

    def floor(self, u0, u1, top=0.0):
        # (owner: "the floor needs a texture too": tiled, like a training hall's)
        self.box(-HALF, top - 1.0, u0, HALF, top, u1, FLOOR, "tiles")

    def walls(self, u0, u1):
        """A hallway (owner: "make the hallways hallways not tiny walls"): side walls from below the
        pits to the ceiling, and an end wall."""
        self.box(-HALF - 0.6, FLOOR_BOTTOM, u0 - 1.2, -HALF, CEIL + 1.0, u1, TRIM)   # (their ends tucked into the ring wall)
        self.box(HALF, FLOOR_BOTTOM, u0 - 1.2, HALF + 0.6, CEIL + 1.0, u1, TRIM)
        self.box(-HALF - 0.6, FLOOR_BOTTOM, u1, HALF + 0.6, CEIL + 1.0, u1 + 0.6, TRIM)

    def trig(self, kind, name, u, y=0.0):
        # (triggers are axis-aligned zones: a square W across fits any wing's direction)
        # (a trigger's pos is its bottom: scripts/trigger.gd contains() spans pos.y - 0.2 .. pos.y + size.y)
        pieces.append({"id": nid(), "kind": "trigger", "pos": r3(self.at(u, 0.0, y)), "trigger": kind, "name": name,
                       "size": [W, 4.0, W], "band": -1, "aim": None})


# ---- The hub: a round floor, a ring wall with doorways, a ceiling ring -----------------------
pieces.append({"id": nid(), "kind": "cyl", "pos": [0.0, -0.5, 0.0], "radius": R_HUB + WALL_T, "height": 1.0,
               "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "tiles", "tone": FLOOR})
OPEN = {0: "legs", 1: "walls", 2: "gears", 3: "midair", 4: "city", 5: "redline"}   # slot -> wing
door_half = math.degrees(math.atan2(HALF + 0.6, R_HUB))
SEG = 36
for k in range(SEG):
    a = 360.0 * (k + 0.5) / SEG
    near = min(range(SLOTS), key=lambda s: abs((a - 360.0 * s / SLOTS + 180) % 360 - 180))
    gap = abs((a - 360.0 * near / SLOTS + 180) % 360 - 180)
    if near in OPEN and gap < door_half + 360.0 / SEG / 2:
        continue                                 # a doorway
    th = math.radians(a)
    r = R_HUB + WALL_T / 2
    seg_len = 2 * math.pi * (R_HUB + WALL_T) / SEG + 0.05
    sealed = near not in OPEN and gap < door_half
    block([math.sin(th) * r, HUB_H / 2 - 1.0, -math.cos(th) * r], [seg_len, HUB_H, WALL_T], -a,
          tone=0.7 if sealed else 1.0)          # sealed doorways a softer grey: wings to come

# the hall's ceiling (indoors, evenly lit: atmos "shadows" off)
CEIL = 9.0
pieces.append({"id": nid(), "kind": "cyl", "pos": [0.0, CEIL + 0.5, 0.0], "radius": R_HUB + WALL_T, "height": 1.0,
               "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete", "tone": 2.4})


def ceiling(w, u0, u1):
    w.box(-HALF - 0.6, CEIL, u0, HALF + 0.6, CEIL + 1.0, u1, 2.4)


UP = 2.6
GAP = 11.0                                               # a plain jump falls short, a slide-jump clears

# ---- Wing "legs": run, vault, climb, slide, slide-jump (owner: "fewer, bigger lessons") ---------
w = Wing(0)
w.floor(-1.0, 54.0)
w.trig("checkpoint", "w_legs", 2.0)                      # flow builds down the straight
w.box(-HALF, 0.0, 34.0, HALF, 1.0, 35.6, OBST)           # the lip: 1.0 m, vaulted at a run
w.trig("hint", "w_legs_wall", 42.0)
w.box(-HALF, -1.0, 54.0, HALF, UP - 0.4, 96.0, OBST)     # the wall: climbed with Space (it ends at the gap)
w.floor(54.0, 96.0, top=UP)
w.trig("checkpoint", "w_legs_slide", 57.0, y=UP)
w.box(-HALF, UP + 1.1, 64.0, HALF, UP + 2.2, 65.0, OBST)        # the bar: 1.1 m under it
w.box(-HALF - 0.6, UP + 2.2, 64.0, HALF + 0.6, CEIL, 65.0, TRIM)
w.trig("hint", "w_legs_gap", 78.0, y=UP)
w.floor(96.0 + GAP, 130.0, top=UP)
w.box(-HALF, -1.0, 96.0 + GAP, HALF, UP - 0.4, 130.0, OBST)
w.trig("hint", "done_legs", 124.0, y=UP)
ceiling(w, 0.0, 130.0)
w.walls(0.0, 130.0)

# ---- Wing "walls": a pit no jump clears; run along the wall over it -----------------------------
WPIT = (24.0, 40.0)                                      # 16 m: past a slide-jump's reach
w = Wing(1)
w.floor(-1.0, WPIT[0])
w.trig("checkpoint", "w_walls", 2.0)
w.trig("hint", "w_walls_pit", 12.0)
w.floor(WPIT[1], 64.0)
w.trig("hint", "done_walls", 58.0)
ceiling(w, 0.0, 64.0)
w.walls(0.0, 64.0)

# ---- Wing "gears": shift up onto a Drift bridge, down onto a Still deck, up at the glow to Rush ----
w = Wing(2)
G1 = (44.0, 58.0)                                        # pit 1: a Drift-only bridge
G2 = (72.0, 84.0)                                        # pit 2: a Still-only deck
G3 = (172.0, 186.0)                                      # pit 3: a Rush-only bridge (88 m to build Drift up to its glow)
w.floor(-1.0, G1[0])
w.trig("checkpoint", "w_gears", 2.0)
w.trig("hint", "w_gears_drift", 26.0)
w.gear_floor(G1[0], G1[1], 1)
w.floor(G1[1], G2[0])
w.trig("checkpoint", "w_gears_still", G1[1] + 3.0)
w.gear_floor(G2[0], G2[1], 0)
w.floor(G2[1], G3[0])
w.trig("checkpoint", "w_gears_rush", G2[1] + 3.0)
w.trig("hint", "w_gears_glow", 140.0)
w.gear_floor(G3[0], G3[1], 2)
w.floor(G3[1], 206.0)
w.trig("hint", "done_gears", 200.0)
ceiling(w, 0.0, 206.0)
w.walls(0.0, 206.0)

# ---- Wing "midair": shift in the air onto a Drift ledge; shift down inside a Still block to pop up --
w = Wing(3)
M_EDGE = 40.0
w.floor(-1.0, M_EDGE)
w.trig("checkpoint", "w_midair", 2.0)
w.trig("hint", "w_midair_jump", 26.0)
w.gear_floor(M_EDGE + 6.0, 86.0, 1, top=-1.5)            # the Drift ledge, a step down past the gap
w.trig("checkpoint", "w_midair_pop", M_EDGE + 12.0, y=-1.5)
w.box(-HALF, -2.1, 70.0, HALF, 1.4, 86.0, 1.0, "concrete", 0)   # a Still block, 2.9 m over the ledge
w.trig("hint", "w_midair_block", 62.0, y=-1.5)
w.floor(86.0, 110.0, top=1.4)
w.box(-HALF, -13.0, 86.0, HALF, 0.8, 110.0, OBST)
w.trig("hint", "done_midair", 104.0, y=1.4)
ceiling(w, 0.0, 110.0)
w.walls(0.0, 110.0)

# ---- Wing "city": a lift that rises when you shift down, a see-saw that flings you --------------
MORPHS = []


def morph(w, mid, size, poses, surface="plates", launch=False):
    """A set piece (scripts/dims/gear_rules.gd "city" mode): a box with a pose per gear, given in
    the wing's frame as {gear: (u, v, y, pitch)}; it moves to the gear's pose when you shift."""
    out = {}
    for g, (u, v, y, pitch) in poses.items():
        out[str(g)] = {"pos": r3(w.at(u, v, y)), "rot": [round(pitch, 3), round(-math.degrees(w.th), 3), 0.0]}
    MORPHS.append({"id": mid, "size": r3(size), "surface": surface, "poses": out})
    if launch:
        MORPHS[-1]["launch"] = True


w = Wing(4)
LIFT = (46.0, 52.0)
LIFT_UP = 4.6                                            # past a climb: only the lift gets you up
w.floor(-1.0, LIFT[0])
w.trig("checkpoint", "w_city", 2.0)
w.trig("hint", "w_city_lift", 30.0)
lift_c = (LIFT[0] + LIFT[1]) / 2
morph(w, "g4_0_lift_0_1", [W, 0.8, LIFT[1] - LIFT[0]],
      {0: (lift_c, 0.0, LIFT_UP - 0.4, 0.0), 1: (lift_c, 0.0, -0.4, 0.0), 2: (lift_c, 0.0, -0.4, 0.0)})
w.box(-HALF, -13.0, LIFT[0], HALF, -1.0, LIFT[1], OBST)  # the lift's shaft floor
w.floor(LIFT[1], 76.0, top=LIFT_UP)
w.box(-HALF, -1.0, LIFT[1], HALF, LIFT_UP - 0.4, 76.0, OBST)
w.trig("checkpoint", "w_city_ledge", LIFT[1] + 4.0, y=LIFT_UP)
# down to the floor again, then the launch plate (owner: "the seesaw catapult doesnt launch": a
# see-saw throws you up, not forward, and in Drift it was just a ramp to the roof). A piston plate
# flush with the floor in Drift punches up in Still; its fling plus your run carries you over
# the wall in front of it, which is too tall to climb.
w.floor(76.0, 100.0)
w.trig("checkpoint", "w_city_fling", 80.0)
PL = (100.0, 106.0)
pl_c = (PL[0] + PL[1]) / 2
PLATE_UP = 4.6                                           # how far it punches up
morph(w, "g4_1_piston_0_1", [W, 0.6, PL[1] - PL[0]],
      {0: (pl_c, 0.0, PLATE_UP - 0.3, 0.0), 1: (pl_c, 0.0, -0.3, 0.0), 2: (pl_c, 0.0, -0.3, 0.0)}, launch=True)
w.box(-HALF, -13.0, PL[0], HALF, -0.6, PL[1], OBST)      # its shaft floor
ROOF = 6.0
w.floor(106.0, 140.0, top=ROOF)                          # the roof it throws you onto
w.box(-HALF, -13.0, 106.0, HALF, ROOF - 0.4, 140.0, OBST)
w.trig("hint", "done_city", 134.0, y=ROOF)
ceiling(w, 0.0, 140.0)
w.walls(0.0, 140.0)

# ---- Wing "redline": hold your gear over a Drift deck; slide the chute, shift up to Redline ------
w = Wing(5)
RD = (40.0, 72.0)                                        # the Drift deck: slow on it and you drop
w.floor(-1.0, RD[0])
w.trig("checkpoint", "w_redline", 2.0)
w.trig("hint", "w_redline_deck", 24.0)
w.gear_floor(RD[0], RD[1], 1)
w.floor(RD[1], 80.0)
w.trig("checkpoint", "w_redline_chute", 74.0)
CH = (80.0, 160.0, -24.0)                                # the chute: 24 m down over 80 m
w.ramp(CH[0], 0.0, CH[1], CH[2])
w.trig("hint", "w_redline_shift", 92.0, y=-3.5)
w.floor(CH[1], 168.0, top=CH[2])
RB = (168.0, 186.0)                                      # a Redline-only bridge
w.gear_floor(RB[0], RB[1], 3, top=CH[2])
w.floor(RB[1], 206.0, top=CH[2])
w.trig("hint", "done_redline", 200.0, y=CH[2])
ceiling(w, 0.0, 206.0)
w.walls(0.0, 206.0)

# ---- The final Gauntlet (owner: "also need the final gauntlet"): every lesson in one timed run ----
# Its own enclosed course away from the hub (the centre kiosk takes you there): start line,
# run, vault, climb, slide, slide-jump, wall-run, Drift bridge, Still deck, mid-air shift onto a
# Drift ledge, pop out of a Still block, the launch plate onto a roof, the Redline chute and a
# Redline bridge to the finish. tests/gauntlet_test.gd ("final") runs it end to end.
class Course(Wing):
    """A straight course frame: u along -z from an origin far from the hub."""

    def __init__(self, x0, z0):
        super().__init__(0)
        self.x0, self.z0 = x0, z0

    def at(self, u, v, y):
        return [self.x0 + self.dir[0] * u + self.right[0] * v, y, self.z0 + self.dir[1] * u + self.right[1] * v]


FX, FZ = 600.0, 0.0
F_TOP = 16.0                                             # the course's ceiling (its floors climb to 7.4)
crs = Course(FX, FZ)
FINAL = {}


def c_hall(u0, u1):
    crs.box(-HALF - 0.6, FLOOR_BOTTOM, u0, -HALF, F_TOP + 1.0, u1, TRIM)
    crs.box(HALF, FLOOR_BOTTOM, u0, HALF + 0.6, F_TOP + 1.0, u1, TRIM)
    crs.box(-HALF - 0.6, F_TOP, u0, HALF + 0.6, F_TOP + 1.0, u1, 2.4)


# 1 legs
crs.floor(-12.0, 60.0)
crs.box(-HALF - 0.6, FLOOR_BOTTOM, -12.6, HALF + 0.6, F_TOP + 1.0, -12.0, TRIM)   # the back wall
FINAL["spawn"] = r3(crs.at(-8.0, 0.0, 0.05))
crs.trig("start", "final_start", 0.0)
crs.box(-HALF, 0.0, 40.0, HALF, 1.0, 41.6, OBST)           # lip
crs.box(-HALF, -1.0, 60.0, HALF, UP - 0.4, 100.0, OBST)    # climb wall
crs.floor(60.0, 100.0, top=UP)
crs.box(-HALF, UP + 1.1, 68.0, HALF, UP + 2.2, 69.0, OBST) # bar
crs.box(-HALF - 0.6, UP + 2.2, 68.0, HALF + 0.6, F_TOP, 69.0, TRIM)
crs.floor(100.0 + GAP, 130.0, top=UP)                      # slide-jump gap 100..111
crs.box(-HALF, -1.0, 100.0 + GAP, HALF, UP - 0.4, 130.0, OBST)
# 2 walls: drop to the floor, a 16 m pit you wall-run
crs.floor(130.0, 154.0)
crs.floor(170.0, 200.0)
# 3 gears: a Drift bridge, then a Still deck
crs.gear_floor(200.0, 214.0, 1)
crs.floor(214.0, 226.0)
crs.gear_floor(226.0, 238.0, 0)
crs.floor(238.0, 262.0)
# 4 mid-air: a Drift ledge a step down past the gap, a Still block on it to pop onto
crs.gear_floor(268.0, 312.0, 1, top=-1.5)
crs.box(-HALF, -2.1, 296.0, HALF, 1.4, 312.0, 1.0, "concrete", 0)
crs.floor(312.0, 340.0, top=1.4)
crs.box(-HALF, -13.0, 312.0, HALF, 0.8, 340.0, OBST)
# 5 moving city: the launch plate onto a roof
F_PL = (340.0, 346.0)
morph(crs, "g9_0_piston_0_1", [W, 0.6, F_PL[1] - F_PL[0]],
      {0: ((F_PL[0] + F_PL[1]) / 2, 0.0, 1.4 + PLATE_UP - 0.3, 0.0), 1: ((F_PL[0] + F_PL[1]) / 2, 0.0, 1.1, 0.0),
       2: ((F_PL[0] + F_PL[1]) / 2, 0.0, 1.1, 0.0)}, launch=True)
crs.box(-HALF, -13.0, F_PL[0], HALF, 0.8, F_PL[1], OBST)
F_ROOF = 1.4 + ROOF
crs.floor(346.0, 362.0, top=F_ROOF)
crs.box(-HALF, -13.0, 346.0, HALF, F_ROOF - 0.4, 362.0, OBST)
# 6 redline: the chute, a Redline bridge, the finish
F_LOW = F_ROOF - 24.0
crs.ramp(362.0, F_ROOF, 442.0, F_LOW)
crs.floor(442.0, 450.0, top=F_LOW)
crs.gear_floor(450.0, 468.0, 3, top=F_LOW)
crs.floor(468.0, 496.0, top=F_LOW)
crs.trig("goal", "final_goal", 486.0, y=F_LOW)
c_hall(-12.6, 496.0)
crs.box(-HALF - 0.6, FLOOR_BOTTOM, 496.0, HALF + 0.6, F_TOP + 1.0, 496.6, TRIM)
FINAL["yaw"] = 0.0

# ---- Gates: each open wing's doorway is shut until its lesson starts at the kiosk ------------
for k, wing in OPEN.items():
    w = Wing(k)
    w.box(-HALF, -1.0, -1.4, HALF, CEIL, -0.6, 0.55)
    pieces[-1]["gate"] = wing

# ---- Dressing (owner: "need to dress the scene and add kiosks and stuff") -----------------------
# Looked at, not run on: kept off every wing's line and out of the hub's middle. "deco" pieces at
# least 0.2 m thick are solid (MapBuilder.deco_node), so kiosks and benches stand as furniture.
DARK = 0.32
ACCENT = [0.55, 0.95, 0.9]       # the hall's light colour: Still's teal, quietly


def deco(center, size, yaw=0.0, pitch=0.0, tone=WHITE, shape="box"):
    pieces.append({"id": nid(), "kind": "deco", "pos": r3(center), "size": r3(size), "rot": [round(pitch, 3), round(yaw, 3), 0.0],
                   "shape": shape, "tone": tone})


def lamp(center, size, yaw=0.0, col=None):
    pieces.append({"id": nid(), "kind": "lamp", "pos": r3(center), "size": r3(size), "rot": [0.0, round(yaw, 3), 0.0],
                   "color": col or [1.0, 1.0, 1.0], "light": 0.0})


def polar(r, deg, y):
    t = math.radians(deg)
    return [math.sin(t) * r, y, -math.cos(t) * r]


# door frames round every doorway: two jambs and a lintel standing proud of the ring, a teal
# light strip over the open ones
for k in range(SLOTS):
    a_deg = 360.0 * k / SLOTS
    for side in (-1, 1):
        t = math.radians(a_deg)
        right = (math.cos(t), math.sin(t))
        c = polar(R_HUB - 0.35, a_deg, 3.0)
        off = side * (HALF + 0.9)
        deco([c[0] + right[0] * off, 3.0, c[2] + right[1] * off], [0.9, 8.0, 0.7], -a_deg, tone=1.7)
    deco(polar(R_HUB - 0.35, a_deg, 6.9), [W + 2.6, 1.0, 0.7], -a_deg, tone=1.7)
    if k in OPEN:
        lamp(polar(R_HUB - 0.75, a_deg, 6.25), [W - 0.4, 0.16, 0.12], -a_deg, ACCENT)

# kiosks between the doorways (owner: "make a better kiosk model"): a dark plinth, a white body
# with a recessed band and dark side fins, a slim neck, a white screen housing leaning back, a dark
# screen framed by teal light lines, a white light on its top edge. Facing the hub's middle.
def kiosk(a_deg, r):
    t = math.radians(a_deg)
    c = (math.sin(t) * r, -math.cos(t) * r)
    fwd = (-math.sin(t), math.cos(t))        # toward the hub's middle
    rt = (math.cos(t), math.sin(t))
    yaw = -a_deg + 180.0                     # its front (+z local) faces fwd

    def at(x, y, z):
        return [c[0] + rt[0] * x + fwd[0] * z, y, c[1] + rt[1] * x + fwd[1] * z]

    def part(x, y, z, size, tone, pitch=0.0):
        deco(at(x, y, z), size, yaw, pitch, tone)

    def light(x, y, z, size, col, pitch=0.0):
        pieces.append({"id": nid(), "kind": "lamp", "pos": r3(at(x, y, z)), "size": r3(size),
                       "rot": [round(pitch, 3), round(yaw, 3), 0.0], "color": col, "light": 0.0})

    part(0, 0.06, 0, [1.25, 0.12, 0.85], 0.45)                 # plinth
    part(0, 0.62, 0, [0.9, 1.0, 0.56], 1.75)                   # body
    part(0, 0.98, 0.0, [0.94, 0.06, 0.6], DARK)                # recessed band
    for sx in (-1, 1):
        part(sx * 0.47, 0.6, 0.0, [0.04, 0.9, 0.5], DARK)       # side fins
    # (owner: "maybe remove the screen from the kiosk model": it's a hologram projector now)
    part(0, 1.17, 0, [0.7, 0.06, 0.4], 1.75)                   # the top plate
    deco(at(0, 1.22, 0), [0.42, 0.06, 0.42], yaw, 0.0, DARK, "cyl")   # the lens
    light(0, 1.255, 0, [0.3, 0.012, 0.3], ACCENT)              # its glow (the hologram rises from it)
    return at(0, 1.26, 0)


for k in range(6, 490, 8):                                # the final course's ceiling lights
    lamp(crs.at(k, 0.0, F_TOP - 0.1), [1.4, 0.06, 3.0])

KIOSK_TOP = {}
FINAL_KIOSK = kiosk(0.0, 0.0)                            # the final Gauntlet's kiosk, under the bezel
for k in range(SLOTS):
    a_deg = 360.0 * (k + 0.5) / SLOTS
    KIOSK_TOP[k] = kiosk(a_deg, R_HUB - 2.6)
    # a bench in front of every other kiosk
    if k % 2 == 0:
        deco(polar(R_HUB - 5.2, a_deg, 0.25), [2.6, 0.5, 0.6], -a_deg, tone=1.6)
        deco(polar(R_HUB - 5.2, a_deg, 0.5), [2.8, 0.08, 0.7], -a_deg, tone=DARK)

# the bezel overhead: a big dark ring hung from the ceiling, its edge lit, over the hub's middle
deco([0.0, 7.4, 0.0], [10.0, 0.35, 10.0], shape="cyl", tone=2.2)  # (its underside only gets fill light: pushed so it reads grey, not black)
deco([0.0, 7.62, 0.0], [8.4, 0.12, 8.4], shape="cyl", tone=1.7)
for k in range(24):
    lamp(polar(5.05, 360.0 * k / 24, 7.25), [1.1, 0.08, 0.08], -360.0 * k / 24, ACCENT if k % 6 else [1.0, 0.85, 0.2])
for k in range(3):
    deco(polar(4.0, 120.0 * k + 30.0, 8.3), [0.06, 1.4, 0.06], tone=DARK)   # its hangers

# the hallways: panel seams up the walls, a light strip down the ceiling, a dark guide line on
# the floor's edge
for k, length in ((0, 130.0), (1, 64.0), (2, 206.0), (3, 110.0), (4, 140.0), (5, 206.0)):
    w = Wing(k)
    for u in range(6, int(length), 6):
        for side in (-1, 1):
            c = w.at(u, side * (HALF - 0.02), CEIL / 2)
            deco(c, [0.04, CEIL - 0.2, 0.08], -math.degrees(w.th), tone=0.6)
    for u in range(4, int(length) - 2, 8):
        lamp(w.at(u, 0.0, CEIL - 0.1), [1.4, 0.06, 3.0], -math.degrees(w.th))
    for side in (-1, 1):
        c = w.at(length / 2, side * (HALF - 0.35), 0.01)
        deco(c, [0.12, 0.02, length - 2.0], -math.degrees(w.th), tone=DARK)

story = {"_note": "The Gauntlet's lines are Cadence's lesson cards now (map lessons, scripts/gauntlet/gauntlet.gd)."}

# The kiosk beside each doorway (kiosk k sits just clockwise of door k) runs that wing's lesson.
# "at": "start" shows when you click the kiosk; the rest show as you reach that trigger.
# (owner 2026-11-22: "this is so jargon ... review to be human": plain words for a first-timer. Gear
# names stay out of it; a gear-only floor is "see-through" until you're in its gear, which is what
# the player sees, and "the edges light up" is the shift cue.)
LESSONS = [
    ("legs", "Basics", "Run, vault, climb and slide without losing speed.", [
        ("start", "Door's open. Hold forward and keep going.", "move_forward"),
        ("w_legs", "The longer you run, the faster you get. Low wall ahead: run straight at it and you'll hop over.", "move_forward"),
        ("w_legs_wall", "Tall wall. Run at it and hold jump to climb up.", "move_forward+jump"),
        ("w_legs_slide", "Low bar. Crouch while you're running to slide under.", "crouch"),
        ("w_legs_gap", "That gap's too far to jump. Slide, then jump while you're sliding.", "crouch>jump"),
    ], "That's the basics. Pick another kiosk."),
    ("walls", "Wall running", "Run along a wall to cross a gap you can't jump.", [
        ("start", "Door's open. Off you go.", ""),
        ("w_walls_pit", "Too far to jump. Jump at the wall at an angle and keep holding forward. You'll run along it.", "jump>move_forward"),
    ], "That's wall running. Pick another kiosk."),
    ("gears", "Gears", "The city changes with your gear. Some floors only exist in one gear.", [
        ("start", "Door's open. Start running.", "move_forward"),
        ("w_gears_drift", "That bridge is see-through, so you can't stand on it yet. When the edges of your screen light up, change up a gear and it turns solid.", "shift_up"),
        ("w_gears_still", "This next one only works in your first gear. Change down to make it solid.", "shift_down"),
        ("w_gears_rush", "One more ahead. Get going fast, wait for the edges to light up, and change up again.", "shift_up"),
        ("w_gears_glow", "Change up right as the edges light up and you get a burst of speed.", "shift_up"),
    ], "That's gears. Pick another kiosk."),
    ("midair", "Gears in the air", "Change gear in the air to land on floors from another gear.", [
        ("start", "Door's open. Get some speed up.", "move_forward"),
        ("w_midair_jump", "The ledge past this gap is see-through. Jump, then change up a gear while you're in the air.", "jump>shift_up"),
        ("w_midair_pop", "Stay in this gear and run into that see-through block.", "move_forward"),
        ("w_midair_block", "Now change down while you're inside it. You'll pop up on top.", "shift_down"),
    ], "That's gears in the air. Pick another kiosk."),
    ("city", "Moving floors", "Some floors move when you change gear. Ride them.", [
        ("start", "Door's open. Get some speed up and change up a gear.", "move_forward>shift_up"),
        ("w_city_lift", "Stand on the lift and change down a gear, or just slow down. It'll carry you up.", "shift_down"),
        ("w_city_fling", "See that plate? Run onto it, then change down a gear. It'll throw you over the wall.", "shift_up>shift_down"),
    ], "That's moving floors. Pick another kiosk."),
    ("redline", "Top gear", "Keep your speed up and work your way to top gear.", [
        ("start", "Door's open. Get some speed up and change up a gear.", "move_forward>shift_up"),
        ("w_redline_deck", "This floor only holds while you're fast. Slow down and you'll drop through it.", "move_forward"),
        ("w_redline_chute", "Slide down the ramp. Every time the edges light up, change up.", "crouch>shift_up"),
        ("w_redline_shift", "The bridge at the bottom only holds in top gear. Keep changing up.", "shift_up"),
    ], "That's top gear. The dial in the bottom right fills up as you string moves together. Pick another kiosk."),
]
lessons = {"final": {"title": "The Gauntlet", "desc": "The full course, against the clock.", "kiosk": r3(FINAL_KIOSK),
                     "open": True, "final": True, "spawn": FINAL["spawn"], "yaw": FINAL["yaw"],
                     "steps": [{"at": "start", "text": "This is the full course. The clock starts at the line. Fall and you go back to the start.", "keys": "move_forward"}],
                     "done": ""}}
# (owner 2026-11-22: "number the tutorials"; the entry breakdown lists them with these short lines)
SHORT = {"legs": "Run, vault, climb, slide", "walls": "Run along walls", "gears": "Change gear, change the city",
         "midair": "Change gear in the air", "city": "Floors that move when you change gear", "redline": "Reach top gear"}
lessons["final"]["short"] = "The full course, timed"
lessons["final"]["num"] = 7
for k, (wing, title, desc, steps, done) in enumerate(LESSONS):
    lessons[wing] = {"title": title, "desc": desc, "kiosk": r3(KIOSK_TOP[k]), "open": k in OPEN, "num": k + 1, "short": SHORT[wing],
                     "steps": [{"at": at, "text": t, "keys": keys} for at, t, keys in steps], "done": done}

# ---- Guidance (owner 2026-11-22: "make the gauntlet more guided ... arrows and stuff") -----------
# Per lesson, the way there and through: a trail of floor chevrons from in front of its kiosk round
# to its doorway and down the wing (shown while the lesson runs), and per step the spot to act at
# (shown from that step until the next): a pulsing bar across the floor where you vault, slide,
# jump or shift, arrows up a wall you climb, along a wall you run. scripts/gauntlet/gauntlet.gd
# draws them. Each chevron: [x, y, z, dir x, y, z, normal x, y, z, distance along the trail].
CHEV = 2.6                                                # m between trail chevrons
TRAIL_R = 11.5                                            # the hub's walkway in front of the kiosks


def _v(a):
    return [round(x, 3) for x in a]


def trail(k, segs):
    """segs: wing-local floor runs (u0, u1, y0[, y1]); a run with y1 slopes (the chute)."""
    w = Wing(k)
    out, d = [], 0.0
    # round the walkway from in front of kiosk k (just clockwise of door k) to door k
    a0, a1 = 360.0 * (k + 0.5) / SLOTS, 360.0 * k / SLOTS
    n = max(2, int(math.radians(a0 - a1) * TRAIL_R / CHEV))
    for i in range(n):
        a = math.radians(a0 + (a1 - a0) * i / n)
        out.append(_v([math.sin(a) * TRAIL_R, 0.03, -math.cos(a) * TRAIL_R, -math.cos(a), 0.0, -math.sin(a), 0, 1, 0, d]))
        d += CHEV
    for seg in [(TRAIL_R - R_HUB, -1.6, 0.0)] + list(segs):
        u0, u1, y0 = seg[0], seg[1], seg[2]
        y1 = seg[3] if len(seg) > 3 else y0
        ang = math.atan2(y0 - y1, u1 - u0)
        dv = [w.dir[0] * math.cos(ang), -math.sin(ang), w.dir[1] * math.cos(ang)]
        nv = [w.dir[0] * math.sin(ang), math.cos(ang), w.dir[1] * math.sin(ang)]
        L = math.hypot(u1 - u0, y1 - y0)
        for i in range(max(1, int(L / CHEV)) + 1):
            f = min(1.0, i * CHEV / L) if L > 0 else 0.0
            u, y = u0 + (u1 - u0) * f, y0 + (y1 - y0) * f
            out.append(_v(w.at(u, 0.0, y + 0.03) + dv + nv + [d]))
            d += CHEV
        d += 4.0                                          # (a break in the wave over a gap or a step)
    return out


def bar(k, u, y=0.0):
    """Act here: a bar across the floor at u."""
    w = Wing(k)
    return {"kind": "bar", "pos": _v(w.at(u, 0.0, y + 0.04)), "dir": [w.dir[0], 0.0, w.dir[1]], "n": [0, 1, 0]}


def climb(k, u, y=0.0):
    """Climb this: arrows up the face at u (facing back down the wing)."""
    w = Wing(k)
    return {"kind": "up", "pos": _v(w.at(u - 0.06, 0.0, y)), "dir": [0, 1, 0], "n": [-w.dir[0], 0.0, -w.dir[1]]}


def along(k, u0, u1, side, y=2.2):
    """Run this wall: arrows along the side wall (side +1 right, -1 left) from u0 to u1."""
    w = Wing(k)
    return [{"kind": "side", "pos": _v(w.at(u, side * (HALF - 0.06), y)), "dir": [w.dir[0], 0.0, w.dir[1]],
             "n": [-side * w.right[0], 0.0, -side * w.right[1]]} for u in (u0, (u0 + u1) / 2, u1)]


GUIDE = {
    "legs": (trail(0, [(1, 32.5, 0), (36.5, 53, 0), (55, 95, UP), (108, 126, UP)]), {
        "w_legs": [bar(0, 32.5)], "w_legs_wall": [climb(0, 54.0, 0.9)],
        "w_legs_slide": [bar(0, 61.0, UP)], "w_legs_gap": [bar(0, 95.5, UP)]}),
    "walls": (trail(1, [(1, 22, 0), (41, 60, 0)]), {
        "w_walls_pit": [bar(1, 21.0)] + along(1, 25.0, 39.0, 1)}),
    "gears": (trail(2, [(1, 202, 0)]), {
        "w_gears_drift": [bar(2, 41.0)], "w_gears_still": [bar(2, 70.0)], "w_gears_rush": [bar(2, 168.0)]}),
    "midair": (trail(3, [(1, 39, 0), (47, 69, -1.5), (87, 106, 1.4)]), {
        "w_midair_jump": [bar(3, 39.5)], "w_midair_pop": [bar(3, 67.0, -1.5)], "w_midair_block": [climb(3, 70.0, -0.2)]}),
    "city": (trail(4, [(1, 45, 0), (53, 75, LIFT_UP), (77, 99, 0), (107, 136, ROOF)]), {
        "w_city_lift": [bar(4, 49.0)], "w_city_fling": [bar(4, 103.0)]}),
    "redline": (trail(5, [(1, 79, 0), (81, 159, 0.0, -24.0), (161, 202, -24.0)]), {
        "w_redline_deck": [bar(5, 40.0)], "w_redline_chute": [bar(5, 80.5)], "w_redline_shift": [bar(5, 166.0, -24.0)]}),
}
for wing, (chev, marks) in GUIDE.items():
    lessons[wing]["trail"] = chev
    lessons[wing]["door"] = _v(Wing([k for k, v in OPEN.items() if v == wing][0]).at(0.0, 0.0, 1.2))
    for st in lessons[wing]["steps"]:
        if st["at"] in marks:
            st["marks"] = marks[st["at"]]

# Cadence's talk-through as you arrive (owner 2026-11-22: "on entry needs a breakdown", then "make it
# like cadence talking to u"): a line at a time, typed out on her channel; "list" brings up the
# numbered lessons beside her.
INTRO = [
    {"text": "Hi, I'm Cadence. I'll talk you through this."},
    {"text": "Each kiosk teaches you one thing. They're numbered. Go in any order, but start with 1 if you're new.", "list": True},
    {"text": "Walk up to one and look at it. Click to start."},
    {"text": "Then follow the arrows on the floor. I'll tell you what to do as you get there."},
    {"text": "Number 7, in the middle, is the full course. Everything you've learned, against the clock."},
]

m = {
    "name": "The Gauntlet",
    "intro_lines": INTRO,
    "look": "city",
    "world_look": "white",
    "story": "res://data/story/gauntlet.json",
    "spawn": {"pos": [0.0, 0.05, 7.0], "yaw": 0.0},   # (facing the final Gauntlet's kiosk under the bezel)
    "stations": True,
    "lessons": lessons,
    "gear_rules": "city",
    "gear_config": {"morphs": MORPHS},
    # (owner: "add texture to the white": precast panel joints on the walls)
    "concrete": {"panels": 0.8, "panel_size": [2.4, 2.4]},
    "atmos": {"shadows": False, "ambient": 1.3, "moon": 0.5, "fog": 0.12},
    "kill_y": KILL_Y,
    "merge_solids": False,
    "next_id": _id[0] + 1,
    "pieces": pieces,
}
(ROOT / "data/maps/gauntlet.json").write_text(json.dumps(m, indent=1))
(ROOT / "data/story/gauntlet.json").write_text(json.dumps(story, indent=1))
print(f"{len(pieces)} pieces")
