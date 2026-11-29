"""Seat ceiling lights flush on sloped ceilings (owner: "the rooflights can't handle a slope, they
are half in the air"). A lamp is a box laid level; under a sloped ceiling (the escalators, the
shaft, the stairs, Line 1 north's drop) one end stuck out of the ceiling and the other hung in
the air. For every lamp under a sloped ceiling this finds that ceiling (the top of the carve the
lamp is in, with rock above it), moves the lamp up under it and tilts it to lie along it.

Works on the map file as saved, so it also follows carves the owner moved in the map editor.
Run it last: generator -> replay_edits apply -> snap_lamps.

  python3 tools/snap_lamps.py route2
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLOPE_MIN = 1.0   # degrees: flatter ceilings are left alone
REACH = 1.4       # m: a lamp this far under a ceiling belongs to it


def basis(rot):
    """Godot Basis.from_euler (order YXZ: R = Ry * Rx * Rz), rows."""
    rx, ry, rz = [math.radians(v) for v in (list(rot) + [0, 0, 0])[:3]]
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    Rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return mul(mul(Ry, Rx), Rz)


def mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def apply(R, v):
    return [sum(R[i][j] * v[j] for j in range(3)) for i in range(3)]


def apply_t(R, v):
    return [sum(R[j][i] * v[j] for j in range(3)) for i in range(3)]


class Carve:
    def __init__(self, p):
        self.c = p["pos"]
        self.s = p["size"]
        self.R = basis(p.get("rot", [0, 0, 0]))

    def local(self, q):
        return apply_t(self.R, [q[i] - self.c[i] for i in range(3)])

    def world(self, l):
        w = apply(self.R, l)
        return [self.c[i] + w[i] for i in range(3)]

    def inside(self, q, pad=0.0):
        l = self.local(q)
        return all(abs(l[i]) < self.s[i] / 2 - pad for i in range(3))

    def up(self):
        return [self.R[0][1], self.R[1][1], self.R[2][1]]


def snap(name):
    path = ROOT / "data" / "maps" / f"{name}.json"
    m = json.loads(path.read_text())
    carves = [Carve(p) for p in m["pieces"] if p["kind"] == "carve"]
    moved = 0
    for p in m["pieces"]:
        if p["kind"] != "lamp":
            continue
        size = p.get("size", [0.3, 0.1, 0.3])
        if size[1] <= 0.035 or size[1] > 0.4:
            continue  # floor paint; wall panels and light boxes
        q = p["pos"]
        best = None
        for c in carves:
            if not c.inside(q):
                continue
            l = c.local(q)
            gap = c.s[1] / 2 - l[1]
            if gap < 0 or gap > REACH:
                continue
            top = c.world([l[0], c.s[1] / 2, l[2]])
            u = c.up()
            above = [top[i] + u[i] * 0.3 for i in range(3)]
            if any(o.inside(above) for o in carves):
                continue  # open above: not this carve's ceiling
            if best is None or gap < best[0]:
                best = (gap, c, l)
        if best is None:
            continue
        gap, c, l = best
        u = c.up()
        tilt = math.degrees(math.acos(max(-1.0, min(1.0, u[1]))))
        if tilt < SLOPE_MIN:
            continue
        # Flush under the ceiling, along the carve's up.
        p["pos"] = [round(v, 3) for v in c.world([l[0], c.s[1] / 2 - size[1] / 2 - 0.02, l[2]])]
        # Keep the lamp's heading; tilt it so its up is the ceiling's normal (YXZ: R = Ry Rx Rz).
        yaw = math.radians(p.get("rot", [0, 0, 0])[1])
        cy, sy = math.cos(yaw), math.sin(yaw)
        n = [cy * u[0] - sy * u[2], u[1], sy * u[0] + cy * u[2]]  # Ry(-yaw) * up
        rz = -math.asin(max(-1.0, min(1.0, n[0])))
        rx = math.atan2(n[2], n[1])
        p["rot"] = [round(math.degrees(rx), 3), round(math.degrees(yaw), 3), round(math.degrees(rz), 3)]
        moved += 1
    # Then drop lights that can't hang where they are: buried in the rock (a room was cut back,
    # e.g. the owner narrowed the throat), or a strip running out from under its ceiling (a low
    # tunnel's last lamp, where it opens into a taller room).
    keep, buried, overhang = [], 0, 0
    for p in m["pieces"]:
        if p["kind"] == "lamp" and carves:
            size = p.get("size", [0.3, 0.1, 0.3])
            q = p["pos"]
            if size[1] > 0.035 and not any(c.inside(q) for c in carves):
                buried += 1
                continue
            if 0.035 < size[1] <= 0.13 and max(size[0], size[2]) >= 1.0:
                R = basis(p.get("rot", [0, 0, 0]))
                ax = [R[0][2], R[1][2], R[2][2]] if size[2] >= size[0] else [R[0][0], R[1][0], R[2][0]]
                up = [R[0][1], R[1][1], R[2][1]]
                half = max(size[0], size[2]) / 2 - 0.1
                def open_above(pt):
                    return any(c.inside([pt[i] + up[i] * (size[1] / 2 + 0.5) for i in range(3)]) for c in carves)
                ends = [[q[i] + ax[i] * half * sgn for i in range(3)] for sgn in (1, -1)]
                near_ceiling = any(not open_above(e) for e in ends + [q])
                buried_end = any(not any(c.inside(e) for c in carves) for e in ends)
                if (near_ceiling and any(open_above(e) for e in ends + [q])) or buried_end:
                    overhang += 1  # runs out from under its ceiling, or into a wall
                    continue
        keep.append(p)
    m["pieces"] = keep
    path.write_text(json.dumps(m, indent=1))
    print(f"seated {moved} lamps on sloped ceilings; dropped {buried} buried in rock, {overhang} running out from under their ceiling or into a wall")


if __name__ == "__main__":
    snap(sys.argv[1])
