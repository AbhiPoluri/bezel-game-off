"""Building blocks for writing Bezel maps (data/maps/*.json, the map editor's format) from Python:
the pieces, and whole modules like a curved metro station. The owner can open the result in the
map editor and move anything.

  from map_kit import Map
  m = Map("route2", look="sublevel", story="res://data/story/route2.json")
  m.station(...)
  m.save()
"""
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YELLOW = [0.95, 0.75, 0.1]
SODIUM = [1.0, 0.74, 0.46]
COLD = [0.75, 0.85, 1.0]
DEAD = [0.22, 0.24, 0.26]


def r3(v):
    return [round(float(x), 3) for x in v]


class Path2:
    """A centre line on the ground: points (x, z) every `step` metres, with their headings."""

    def __init__(self, pts):
        self.pts = pts  # [(x, z)]

    @staticmethod
    def arc(start, heading_deg, length, radius=0.0, step=2.0):
        """From start (x, z), heading (0 = toward -z, 90 = toward +x), for length metres; radius > 0
        curves right, < 0 left, 0 straight."""
        pts = [start]
        h = math.radians(heading_deg)
        x, z = start
        n = max(1, int(math.ceil(length / step)))
        ds = length / n
        for _ in range(n):
            if radius:
                h += ds / radius
            x += math.sin(h) * ds
            z -= math.cos(h) * ds
            pts.append((x, z))
        return Path2(pts)

    @staticmethod
    def line(points, step=3.0, radius=0.0):
        """Through the given (x, z) points, sampled every `step` metres along each leg. With a
        radius, every corner is rounded into an arc of (up to) that radius, so a train running it
        turns smoothly (owner: trains "turn abruptly and go through the wall")."""
        if radius > 0.0 and len(points) > 2:
            return Path2._rounded(points, step, radius)
        pts = [points[0]]
        for a, b in zip(points, points[1:]):
            n = max(1, int(math.ceil(math.dist(a, b) / step)))
            for k in range(1, n + 1):
                pts.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
        return Path2(pts)

    @staticmethod
    def _rounded(points, step, radius):
        # Each interior corner B: tangent points on BA and BC at distance t = R tan(theta / 2),
        # joined by the arc; t is capped to under half of each leg (the radius shrinks to fit).
        corners = []  # (tangent in, tangent out, centre, radius, turn sign)
        for i in range(1, len(points) - 1):
            a, b, c = points[i - 1], points[i], points[i + 1]
            u = ((a[0] - b[0]), (a[1] - b[1]))
            v = ((c[0] - b[0]), (c[1] - b[1]))
            lu, lv = math.hypot(*u), math.hypot(*v)
            u = (u[0] / lu, u[1] / lu)
            v = (v[0] / lv, v[1] / lv)
            cosang = max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))
            ang = math.acos(cosang)            # the angle at B between the legs
            theta = math.pi - ang              # how far the line turns
            if theta < 1e-3:
                corners.append(None)
                continue
            t = radius * math.tan(theta / 2)
            t = min(t, 0.45 * lu, 0.45 * lv)
            r = t / math.tan(theta / 2)
            p_in = (b[0] + u[0] * t, b[1] + u[1] * t)
            p_out = (b[0] + v[0] * t, b[1] + v[1] * t)
            bis = (u[0] + v[0], u[1] + v[1])
            lb = math.hypot(*bis)
            d = r / math.sin(ang / 2)
            centre = (b[0] + bis[0] / lb * d, b[1] + bis[1] / lb * d)
            corners.append((p_in, p_out, centre, r))
        out = [points[0]]

        def run_to(q):
            a = out[-1]
            n = max(1, int(math.ceil(math.dist(a, q) / step)))
            for k in range(1, n + 1):
                out.append((a[0] + (q[0] - a[0]) * k / n, a[1] + (q[1] - a[1]) * k / n))

        for i, cr in enumerate(corners):
            if cr is None:
                run_to(points[i + 1])
                continue
            p_in, p_out, centre, r = cr
            if math.dist(out[-1], p_in) > 1e-3:
                run_to(p_in)
            a0 = math.atan2(p_in[1] - centre[1], p_in[0] - centre[0])
            a1 = math.atan2(p_out[1] - centre[1], p_out[0] - centre[0])
            da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            n = max(2, int(math.ceil(abs(da) * r / step)))
            for k in range(1, n + 1):
                ang = a0 + da * k / n
                out.append((centre[0] + math.cos(ang) * r, centre[1] + math.sin(ang) * r))
        run_to(points[-1])
        return Path2(out)

    def reversed(self):
        return Path2(list(reversed(self.pts)))

    def at(self, s):
        """The point s metres along (clamped)."""
        acc = 0.0
        for i in range(1, len(self.pts)):
            seg = math.dist(self.pts[i - 1], self.pts[i])
            if acc + seg >= s:
                f = (s - acc) / seg if seg > 0 else 0
                a, b = self.pts[i - 1], self.pts[i]
                return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            acc += seg
        return self.pts[-1]

    def heading(self, i):
        a = self.pts[max(i - 1, 0)]
        b = self.pts[min(i + 1, len(self.pts) - 1)]
        return math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1])))

    def end_heading(self):
        return self.heading(len(self.pts) - 1)

    def offset(self, i, lateral):
        """Point i moved `lateral` metres to the right of travel."""
        h = math.radians(self.heading(i))
        x, z = self.pts[i]
        return (x + math.cos(h) * lateral, z + math.sin(h) * lateral)

    def length(self):
        return sum(math.dist(self.pts[i - 1], self.pts[i]) for i in range(1, len(self.pts)))


class Map:
    def __init__(self, name, look="sublevel", story="", seed=7):
        self.name = name
        self.data = {"name": name, "look": look, "story": story, "spawn": {"pos": [0, 0.05, 0], "yaw": 0}, "pieces": []}
        self.n = 0
        self.rng = random.Random(seed)

    # ---- raw pieces -------------------------------------------------------------------------
    def add(self, kind, pos, **kw):
        self.n += 1
        p = {"id": f"p{self.n}", "kind": kind, "pos": r3(pos)}
        for k, v in kw.items():
            p[k] = r3(v) if isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) else v
        self.data["pieces"].append(p)
        return p

    def block(self, pos, size, yaw=0.0, pitch=0.0, band=-1, surface="concrete"):
        return self.add("block", pos, size=size, rot=[pitch, yaw, 0], band=band, surface=surface)

    def deco(self, pos, size, yaw=0.0, pitch=0.0, shape="box", tone=1.0):
        """Concrete dressing that is only looked at: no collision (scripts/maps/map_builder.gd
        deco_node). A "cyl" is size [diameter, height, diameter]."""
        return self.add("deco", pos, size=[round(v, 3) for v in size], rot=[pitch, yaw, 0], shape=shape, tone=round(tone, 3))

    def carve(self, pos, size, yaw=0.0, pitch=0.0):
        return self.add("carve", pos, size=size, rot=[pitch, yaw, 0])

    def prop(self, name, pos, yaw=0.0, scale=1.0, collide=False):
        return self.add("prop", pos, prop=name, rot=[0, yaw, 0], scale=scale, collide=collide)

    def lamp(self, pos, size=(2.4, 0.08, 0.5), color=COLD, light=1.8, yaw=0.0):
        return self.add("lamp", pos, size=list(size), color=list(color), light=light, rot=[0, yaw, 0])

    def hazard(self, pos, size):
        return self.add("hazard", pos, size=list(size))

    def pipe(self, pts, r=0.12, color=(0.3, 0.32, 0.36)):
        o = pts[0]
        return self.add("pipe", o, pts=[r3((p[0] - o[0], p[1] - o[1], p[2] - o[2])) for p in pts], r=r, color=list(color))

    def trigger(self, kind, pos, size=(8, 3, 3), name="", band=-1, aim=None):
        return self.add("trigger", pos, trigger=kind, name=name, size=list(size), band=band, aim=r3(aim) if aim else None)

    def train(self, path3, band=-1, branches=(), switch_map=(0, 0, 1, 1), speed=15.0, period=10.0, offset=0.0, cars=2,
              bore=3.2, signals=(), doors=()):
        def dedupe(pts):  # joined path pieces repeat their seam point: a zero-length leg
            out = []
            for q in pts:
                if not out or math.dist(out[-1], q) > 0.05:
                    out.append(q)
            return out
        path3 = dedupe(path3)
        branches = [dedupe(b) for b in branches]
        o = path3[0]
        rel = lambda pts: [r3((p[0] - o[0], p[1] - o[1], p[2] - o[2])) for p in pts]
        return self.add("train", o, path=rel(path3), branches=[rel(b) for b in branches], switch_map=list(switch_map),
                        band=band, speed=speed, period=period, offset=offset, cars=cars, bore=bore, signals=rel(signals),
                        doors=rel(doors))

    def spawn(self, pos, yaw=0.0):
        self.data["spawn"] = {"pos": r3(pos), "yaw": yaw}

    # ---- modules -----------------------------------------------------------------------------
    @staticmethod
    def _simplify(pts, max_turn=4.0, max_len=10.0):
        """Merge runs of nearly straight points (fewer, longer carves)."""
        out = [pts[0]]
        for i in range(1, len(pts) - 1):
            a, b, c = out[-1], pts[i], pts[i + 1]
            h1 = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
            h2 = math.degrees(math.atan2(c[0] - b[0], c[1] - b[1]))
            turn = abs((h2 - h1 + 180) % 360 - 180)
            if turn > max_turn or math.dist(a, c) > max_len * (1 if turn > 0.5 else 1000):
                out.append(b)
        out.append(pts[-1])
        return out

    def track(self, path, y, lateral=0.0, ys=None):
        """Ballast and rails down a line: one piece (one mesh) for the whole run. `ys`: a height
        per path point (a track that climbs or drops), else level at y."""
        pts = [path.offset(i, lateral) for i in range(len(path.pts))]
        if ys is None:
            pts = self._simplify(pts, max_turn=2.0, max_len=6.0)
            hs = [y] * len(pts)
        else:
            hs = list(ys)
        o = pts[0]
        return self.add("track", (o[0], hs[0], o[1]), pts=[r3((q[0] - o[0], h - hs[0], q[1] - o[1])) for q, h in zip(pts, hs)])

    def tube(self, path, floor, width, height, overlap=1.2):
        """Carve along a path: one box per leg (nearly straight runs merged), overlapping so curves
        don't open seams."""
        pts = self._simplify(path.pts, max_turn=3.0, max_len=10.0)
        for i in range(1, len(pts)):
            a, b = pts[i - 1], pts[i]
            seg = math.dist(a, b)
            yaw = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            self.carve((mid[0], floor + height / 2, mid[1]), [width, height, seg + overlap], yaw=yaw)

    def station(self, path, y, worn=0.5, tracks=(-2.2, 2.2), platform=4.6, ceiling=5.0, beam_step=3.6,
                left_platform=True, right_platform=True, seats=True, style="working"):
        """A metro station along `path` (the line between its two tracks), floor (the platforms) at
        y: side platforms, two tracks in a trench 1.2 m down, a low ceiling with deep beams across,
        yellow edges and railings, service doors, seats, strip lights. `worn` (0..1): how far
        gone it is (dead lights, missing railing, rubble, hanging cable)."""
        rng = self.rng
        track_w = 4.4
        inner = max(abs(t) for t in tracks) + track_w / 2       # half-width of the trench
        half = inner + (platform if (left_platform or right_platform) else 0.4)
        width = 2 * half
        pts = path.pts
        self.tube(path, y, width, ceiling)                     # the hall
        self.tube(path, y - 1.2, 2 * inner, 1.5)               # the trench
        if not left_platform:
            self.tube(Path2([path.offset(i, -half + platform / 2) for i in range(len(pts))]), y - 1.2, platform, 1.5)
        if not right_platform:
            self.tube(Path2([path.offset(i, half - platform / 2) for i in range(len(pts))]), y - 1.2, platform, 1.5)
        L = path.length()
        # Along the station: beams, lights, edges, rails, doors, seats.
        acc, i, s_next_beam, s_next_door = 0.0, 1, 1.0, 3.0
        door_at = []  # (side, s) of doors and seat groups: the cladding leaves room for them
        door_p = {"working": 0.16, "industrial": 0.3}.get(style, 0.45)  # a running station is mostly clad wall
        beam_k = 0
        while i < len(pts):
            a, b = pts[i - 1], pts[i]
            seg = math.dist(a, b)
            yaw = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
            hd = math.radians(path.heading(i))
            right = (math.cos(hd), math.sin(hd))
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

            def at(lat, along=0.0):
                return (mid[0] + right[0] * lat + math.sin(hd) * along, mid[1] + right[1] * lat - math.cos(hd) * along)

            # Yellow platform edges.
            for side, on in ((-1, left_platform), (1, right_platform)):
                if on:
                    # The edge: pale concrete coping, then the yellow tactile band (ref).
                    q = at(side * (inner + 0.16))
                    self.lamp((q[0], y + 0.012, q[1]), (0.32, 0.024, seg + 0.3), color=[0.2, 0.2, 0.19], light=0.0, yaw=yaw)
                    q = at(side * (inner + 0.62))
                    self.lamp((q[0], y + 0.015, q[1]), (0.5, 0.03, seg + 0.3), color=[0.32, 0.23, 0.03], light=0.0, yaw=yaw)
            while s_next_beam <= acc + seg:
                f = (s_next_beam - acc) / seg
                q = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                self.block((q[0], y + ceiling - 0.45, q[1]), [width, 0.9, 0.55], yaw=yaw)
                # Strip lights between beams, over the platforms; worn: some dead.
                if True:
                    for side, on in ((-1, left_platform), (1, right_platform)):
                        if not on:
                            continue
                        lq = (q[0] + right[0] * side * (half - platform / 2) - math.sin(hd) * beam_step / 2,
                              q[1] + right[1] * side * (half - platform / 2) + math.cos(hd) * beam_step / 2)
                        if s_next_beam + beam_step / 2 > L - 0.6 or s_next_beam - beam_step / 2 < 0.6:
                            continue  # past the station's end: it would hang in the tunnel mouth
                        dead = rng.random() < {"working": worn * 0.3, "industrial": worn * 0.45}.get(style, 0.82)  # the old line is mostly dark
                        self.lamp((lq[0], y + ceiling - 0.08, lq[1]), (0.35, 0.06, 2.2),
                                  color=DEAD if dead else ([1.0, 0.55, 0.18] if style == "industrial" else COLD),  # Kerr: deep sodium
                                  light=0.0 if (dead or beam_k % 2) else 1.9, yaw=yaw)
                beam_k += 1
                s_next_beam += beam_step
            # Railings on the outer edge of each platform's lip, with gaps where it's worn.
            while s_next_door <= acc + seg:
                f = (s_next_door - acc) / seg
                q = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                for side, on in ((-1, left_platform), (1, right_platform)):
                    if not on:
                        continue
                    wall = (q[0] + right[0] * side * (half - 0.05), q[1] + right[1] * side * (half - 0.05))
                    r = rng.random()
                    if r < door_p:
                        self.prop("service_door", (wall[0], y, wall[1]), yaw=yaw + (90 if side < 0 else -90))
                        door_at.append((side, s_next_door))
                    elif r < door_p + 0.14 and seats:
                        sq = (q[0] + right[0] * side * (half - 0.8), q[1] + right[1] * side * (half - 0.8))
                        for k in (-0.6, 0.0, 0.6):
                            self.prop("metro_seat", (sq[0] + math.sin(hd) * k, y, sq[1] - math.cos(hd) * k), yaw=yaw + (90 if side < 0 else -90))
                        self.prop("litter_bin", (sq[0] + math.sin(hd) * 1.3, y, sq[1] - math.cos(hd) * 1.3))
                        door_at.append((side, s_next_door))
                    elif r < door_p + 0.14 + worn * 0.3 and 8.0 < s_next_door < L - 8.0:  # rubble, but never in the way in
                        rb = (q[0] + right[0] * side * (half - 1.2), q[1] + right[1] * side * (half - 1.2))
                        self.block((rb[0], y + 0.25, rb[1]), [rng.uniform(0.8, 1.8), rng.uniform(0.3, 0.6), rng.uniform(0.8, 1.6)], yaw=yaw + rng.uniform(-30, 30))
                s_next_door += rng.uniform(5.0, 8.0)
            acc += seg
            i += 1
        self._station_walls(path, y, half, inner, platform, ceiling, worn, left_platform, right_platform, door_at, style)
        # Railings: 4 m sections down the right platform's lip, every other gap missing when worn.
        if right_platform:
            s = 2.0
            while s < L - 2.0:
                i2 = min(int(s / (L / (len(pts) - 1))), len(pts) - 2)
                if rng.random() > worn * 0.35:
                    q = path.offset(i2, inner + 0.2)
                    self.prop("railing", (q[0], y, q[1]), yaw=path.heading(i2) + 90)
                s += 4.0
        for t in tracks:
            self.track(path, y - 1.2, lateral=t)
        # The conduit: one yellow pipe between the tracks, along the whole station.
        if len(tracks) > 1:
            cpts = [path.offset(k, (tracks[0] + tracks[1]) / 2) for k in range(len(pts))]
            self.pipe([(p[0], y - 1.0, p[1]) for p in cpts], r=0.13, color=YELLOW)
        # Hanging cable: a sagging run under the ceiling on the left wall.
        if worn > 0.3:
            k0 = rng.randrange(1, max(2, len(pts) - 3))
            c0 = path.offset(k0, -half + 0.6)
            c1 = path.offset(min(k0 + 3, len(pts) - 1), -half + 1.4)
            self.pipe([(c0[0], y + ceiling - 0.3, c0[1]), ((c0[0] + c1[0]) / 2, y + ceiling - 1.8, (c0[1] + c1[1]) / 2), (c1[0], y + ceiling - 0.6, c1[1])],
                      r=0.04, color=(0.08, 0.08, 0.09))

    def _station_walls(self, path, y, half, inner, platform, ceiling, worn, left_platform, right_platform, door_at,
                       style="working"):
        """Each station has its own identity (owner: "are you making them all look the same"):
          working     the photo's metro, still running: enamel cladding, lit pictogram light boxes,
                      screens, cameras, speakers, fire cabinets, a yellow conduit in the trench.
          industrial  an interchange stripped to its structure: bare concrete, steel pilasters
                      with striped feet, conduit runs and junction boxes, sodium light.
          abandoned   the old line, left to rot: panels fallen or leaning, doors boarded, screens
                      down, signs hanging askew, standing water, rust instead of paint."""
        rng = self.rng
        L = path.length()
        n = len(path.pts)

        def pose(s, lat):
            i = max(1, min(n - 1, int(round(s / max(L, 1e-6) * (n - 1)))))
            h = math.radians(path.heading(i))
            c = path.at(s)
            a, b = path.pts[i - 1], path.pts[i]
            return (c[0] + math.cos(h) * lat, c[1] + math.sin(h) * lat), math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))

        for side, on in ((-1, left_platform), (1, right_platform)):
            if not on:
                continue
            face = 90 if side < 0 else -90
            busy = [d for (sd, d) in door_at if sd == side]

            def free(s, r):
                return all(abs(s - d) > r for d in busy)

            if style == "working":
                # Cladding the whole way, every third bay a lit pictogram light box (no words).
                s, k = 2.6, 0
                while s < L - 2.4:
                    if free(s, 3.0):
                        q, yaw = pose(s, side * (half - 0.04))
                        self.prop("wall_panels", (q[0], y, q[1]), yaw=yaw + face)
                        if k % 3 == 1:
                            lq, _ = pose(s - 0.4, side * (half - 0.1))
                            tint = [(0.85, 0.32, 0.55), (0.95, 0.72, 0.2), (0.3, 0.7, 0.85)][(k // 3) % 3]
                            self.lamp((lq[0], y + 1.7, lq[1]), (0.03, 1.1, 1.7), color=tint, light=0.0, yaw=yaw)
                        k += 1
                    s += 4.8
                for s0, step, prop, h, turn in ((6.0, 12.0, "pa_speaker", 1.25, 0), (8.0, 24.0, "cctv", 1.1, 25)):
                    s = s0 + (3.0 if side > 0 else 0.0)
                    while s < L - 4.0:
                        q, yaw = pose(s, side * (half - 0.05))
                        self.prop(prop, (q[0], y + ceiling - h, q[1]), yaw=yaw + face + (turn if side < 0 else -turn))
                        s += step
                s = 12.5
                while s < L - 6.0:
                    if free(s, 1.5):
                        q, yaw = pose(s, side * (half - 0.07))
                        self.prop("roundel_line", (q[0], y + 3.2, q[1]), yaw=yaw + face)
                    s += 25.0
                for s in (2.2, L - 2.2):
                    q, yaw = pose(s, side * (half - 0.07))
                    self.prop("roundel_exit", (q[0], y + 3.15, q[1]), yaw=yaw + face)
                s = 17.0 + rng.uniform(0, 6)
                while s < L - 6.0:
                    if free(s, 2.0):
                        q, yaw = pose(s, side * (half - 0.06))
                        self.prop("fire_cabinet", (q[0], y + 0.55, q[1]), yaw=yaw + face)
                    s += 30.0
                s = 10.0
                while s < L - 6.0:
                    q, yaw = pose(s, side * (half - platform / 2))
                    self.prop("hung_screen", (q[0], y + ceiling - 1.0, q[1]), yaw=yaw + (180 if (int(s / 20) % 2) else 0))
                    s += 20.0
                conduit = YELLOW
            elif style == "industrial":
                # Steel pilasters every 7.2 m (striped feet), conduit runs along the wall high up,
                # junction boxes feeding them, a camera at each end, fire cabinets.
                s = 3.6
                while s < L - 2.0:
                    q, yaw = pose(s, side * (half - 0.22))
                    self.block((q[0], y + ceiling / 2, q[1]), [0.44, ceiling, 0.36], yaw=yaw + 90)
                    hq, _ = pose(s, side * (half - 0.45))
                    self.hazard((hq[0], y + 0.3, hq[1]), [0.02, 0.6, 0.38])
                    s += 7.2
                cpts = [pose(k * L / max(1, n - 1), side * (half - 0.28))[0] for k in range(n)]
                for h, r, c in ((3.75, 0.07, (0.3, 0.31, 0.33)), (3.95, 0.05, (0.3, 0.31, 0.33)), (4.15, 0.09, (0.55, 0.3, 0.1))):
                    self.pipe([(p[0], y + h, p[1]) for p in cpts], r=r, color=c)
                s = 9.0 + (4.0 if side > 0 else 0.0)
                while s < L - 4.0:
                    if free(s, 2.0):
                        q, yaw = pose(s, side * (half - 0.05))
                        self.prop("junction_box", (q[0], y, q[1]), yaw=yaw + face)
                    s += 16.0
                for s in (5.0, L - 5.0):
                    q, yaw = pose(s, side * (half - 0.05))
                    self.prop("cctv", (q[0], y + ceiling - 1.1, q[1]), yaw=yaw + face + (25 if side < 0 else -25))
                s = 21.0
                while s < L - 6.0:
                    if free(s, 2.0):
                        q, yaw = pose(s, side * (half - 0.06))
                        self.prop("fire_cabinet", (q[0], y + 0.55, q[1]), yaw=yaw + face)
                    s += 32.0
                for s in (2.2, L - 2.2):
                    q, yaw = pose(s, side * (half - 0.07))
                    self.prop("roundel_exit", (q[0], y + 3.15, q[1]), yaw=yaw + face)
                conduit = (0.3, 0.31, 0.33)
            else:  # abandoned
                s = 2.6
                while s < L - 2.4:
                    if free(s, 3.0):
                        r = rng.random()
                        q, yaw = pose(s, side * (half - 0.04))
                        if r < 0.22:
                            self.prop("wall_panels", (q[0], y, q[1]), yaw=yaw + face)        # still up
                        elif r < 0.5:
                            lq, _ = pose(s, side * (half - 0.55))                             # leaning off the wall
                            self.add("prop", (lq[0], y, lq[1]), prop="wall_panels", rot=[-12.0, yaw + face, 0.0], scale=1.0, collide=False)
                        elif r < 0.78 and 8.0 < s < L - 8.0:
                            lq, _ = pose(s, side * (half - 1.6))                              # fallen flat
                            self.add("prop", (lq[0], y + 0.06, lq[1]), prop="wall_panels", rot=[-88.0, yaw + face, 0.0], scale=1.0, collide=False)
                    s += 4.8
                # Boarded doors: planks across every door.
                for sd, d in door_at:
                    if sd != side:
                        continue
                    q, yaw = pose(d, side * (half - 0.2))
                    for j, (h, tilt) in enumerate(((0.7, 14.0), (1.35, -9.0), (1.9, 6.0))):
                        self.add("block", (q[0], y + h, q[1]), size=[0.05, 0.16, 1.5], rot=[tilt, yaw, 0.0])
                # A sign hanging askew, a screen down on the platform.
                s = 14.0
                while s < L - 6.0:
                    if free(s, 1.5):
                        q, yaw = pose(s, side * (half - 0.07))
                        self.add("prop", (q[0], y + 3.0, q[1]), prop="roundel_line", rot=[0.0, yaw + face, 18.0 * side], scale=1.0, collide=False)
                    s += 31.0
                if L > 30.0:
                    q, yaw = pose(L * (0.35 if side < 0 else 0.6), side * (half - platform / 2 - 0.6))
                    self.add("prop", (q[0], y + 0.1, q[1]), prop="hung_screen", rot=[-75.0, yaw + 30.0, 0.0], scale=1.0, collide=False)
                # Standing water: dark pools where the floor dips by the wall.
                for _ in range(max(1, int(L / 22.0))):
                    q, yaw = pose(rng.uniform(6.0, L - 6.0), side * (half - rng.uniform(0.8, 1.8)))
                    self.lamp((q[0], y + 0.012, q[1]), (rng.uniform(1.0, 1.8), 0.01, rng.uniform(1.8, 3.4)), color=(0.03, 0.045, 0.05), light=0.0, yaw=yaw)
                conduit = (0.35, 0.2, 0.12)  # rust
            # The trench: a conduit along the platform face.
            cp = [pose(k * L / max(1, n - 1), side * (inner - 0.12))[0] for k in range(n)]
            self.pipe([(p[0], y - 0.55, p[1]) for p in cp], r=0.09, color=conduit)

    def bed(self, path, y, lateral=0.0, width=4.4, rails=True):
        """Ballast and rails down a track at bed height y (one track piece)."""
        return self.track(path, y, lateral)

    def tunnel_lamps(self, path, y_ceiling, step=14.0, color=COLD, light=1.6, worn=0.4, lateral=0.0):
        L = path.length()
        s = step / 2
        while s < L:
            i = min(range(len(path.pts)), key=lambda k: abs(sum(math.dist(path.pts[j - 1], path.pts[j]) for j in range(1, k + 1)) - s))
            q = path.offset(i, lateral)
            dead = self.rng.random() < worn * 0.4
            self.lamp((q[0], y_ceiling - 0.08, q[1]), (0.35, 0.06, 2.0), color=DEAD if dead else color, light=0.0 if dead else light, yaw=path.heading(i))
            s += step

    def signals(self, path3, wall_lateral, step=28.0):
        """Signal lamp positions every `step` m beside a 3D train path (on the wall to its right)."""
        p2 = Path2([(p[0], p[2]) for p in path3])
        out = []
        L = p2.length()
        s = step * 0.5
        while s < L:
            i = min(range(len(p2.pts)), key=lambda k: abs(sum(math.dist(p2.pts[j - 1], p2.pts[j]) for j in range(1, k + 1)) - s))
            q = p2.offset(i, wall_lateral)
            out.append((q[0], path3[i][1] + 2.6, q[1]))
            s += step
        return out

    def parked_train(self, path, y_bed, lateral=0.0, s0=0.0, cars=3, collide=True):
        """A dead train standing on a track: car props, and a solid box per car (its roof walkable)."""
        for k in range(cars):
            sc = s0 + 8.0 + k * 17.2
            a = path.at(sc - 1.0)
            b = path.at(sc + 1.0)
            hd = math.atan2(b[0] - a[0], -(b[1] - a[1]))
            c = path.at(sc)
            c = (c[0] + math.cos(hd) * lateral, c[1] + math.sin(hd) * lateral)
            yaw = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
            self.prop("metro_car", (c[0], y_bed, c[1]), yaw=yaw, collide=collide)  # solid: its box, roof walkable

    def dress_tunnel(self, path, floor, width, height, light_color=SODIUM, worn=0.5, pipes=True, ribs=True, step=11.0):
        """Fill a plain tunnel: lamps on alternating walls (caged fittings, some dead), a pipe run and a
        cable tray along one wall, ribs across the ceiling, junction boxes, rubble when worn."""
        rng = self.rng
        L = path.length()
        n = len(path.pts)
        def at(s, lat, y):
            i = min(range(n), key=lambda k: abs(sum(math.dist(path.pts[j - 1], path.pts[j]) for j in range(1, k + 1)) - s)) if n < 400 else 0
            q = path.offset(i, lat)
            return (q[0], y, q[1]), path.heading(i)
        s = step * 0.5
        k = 0
        while s < L:
            side = -1 if k % 2 else 1
            (pos, hd) = at(s, side * (width / 2 - 0.05), floor + height - 1.0)
            yaw = hd + (-90 if side > 0 else 90)
            dead = rng.random() < worn * 0.35
            self.prop("tunnel_lamp", pos, yaw=yaw)
            (lp, _) = at(s, side * (width / 2 - 0.35), floor + height - 1.0)
            self.lamp(lp, (0.14, 0.14, 0.14), color=DEAD if dead else light_color, light=0.0 if dead else 1.7)
            if ribs:
                (rp, rh) = at(s + step * 0.5, 0.0, floor + height - 0.2)
                self.block(rp, [width, 0.4, 0.35], yaw=-rh)    # across the tunnel (heading h -> box yaw -h)
            if rng.random() < 0.25:
                (jp, jh) = at(s + 2.0, -(width / 2 - 0.05), floor)
                self.prop("junction_box", jp, yaw=jh + 90)
            if rng.random() < worn * 0.25:
                (bp, bh) = at(s + 4.0, (width / 2 - 0.9) * (1 if rng.random() < 0.5 else -1), floor + 0.2)
                self.block(bp, [rng.uniform(0.6, 1.3), rng.uniform(0.25, 0.5), rng.uniform(0.6, 1.4)], yaw=bh + rng.uniform(-40, 40))
            s += step
            k += 1
        if pipes:
            pts = [path.offset(i, -(width / 2 - 0.25)) for i in range(0, n, max(1, n // 12))] + [path.offset(n - 1, -(width / 2 - 0.25))]
            self.pipe([(q[0], floor + height - 0.6, q[1]) for q in pts], r=0.12, color=(0.28, 0.3, 0.34))
            self.pipe([(q[0], floor + height - 1.0, q[1]) for q in pts], r=0.07, color=(0.42, 0.3, 0.22))

    def track_path(self, path, lateral, y):
        """A train path down one track of a station path (3D points, track bed height)."""
        return [(p[0], y, p[1]) for p in (path.offset(i, lateral) for i in range(len(path.pts)))]

    def save(self, out_dir=None):
        out = (Path(out_dir) if out_dir else ROOT / "data" / "maps") / f"{self.name}.json"
        self.data["next_id"] = self.n + 1
        out.write_text(json.dumps(self.data, indent=1))
        return out
