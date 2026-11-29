"""Endless's chunk library (owner 2026-11-24, of the first Endless: "endless map design sucks";
picked "chain real city chunks"): stretches of the approved generated cities, cut out round the
ace bot's proven line, for scripts/modes/endless_gen.gd to chain end to end.

    python3 -I tools/endless_chunks.py                     # cut: qa/out/endless/chunk_candidates.json.gz
    BEZEL_ENDLESS_CHUNKS=$PWD/qa/out/endless/chunk_candidates.json.gz \
        godot --headless --fixed-fps 120 --path . res://tests/test_main.tscn -- --test=endless_chunk_verify
    python3 -I tools/endless_chunks.py --verified qa/out/endless/chunk_verify.json   # the shipped library:
        # data/endless/chunks.json.gz, the candidates the bot ran clean
    python3 -I tools/endless_chunks.py --widths            # how much of a city's side options each corridor width keeps
The shipped library's verify results: tools/endless_chunk_verify.json (the three passes merged, and the
two chunks dropped after losing the bot on a full course, "course").

A chunk is a window of a city's r1 line (tests/city_<n>_gear_routes.json) about 120-180 m of route
long that
  - uses no moving set piece: no "piece"-flagged waypoint, no morph pose, shift prop or shift
    landmark near the line (they need the city's GearRules; they stay out for now);
  - starts and ends on solid ground: the cut waypoints aren't a jump, air or climb point, nor the
    landing after one, and a block's top is under them;
  - runs forward: projected onto entry->exit (the chord) it never turns back more than 6 m, and
    never strays more than 40 m to the side.
Normalised: the chord runs along -z; the entry's roof edge behind the entry (the landing, found by a
ray back along the chord) is the origin; heights are over the city's fog floor (the look is tied
to it: a city's air, abyss and street sit by it). The exit's lip (a ray on along the chord) ends it.

What's kept: every piece whose footprint is within WIDTH m of the line, wholly between the landing
edge's plane and the lip's (the roof you land on and the one you leave from may overhang by up to
MAX_OVERHANG m where they stand at an angle; the seams clear it). Then what no longer stands:
a solid that neither reaches the street (under the fog floor) nor touches a kept solid goes, and
so (again and again) does what it held; windows, dressing, pipes and lamps go with their building.
Every waypoint of the line must still stand on something (else the window's refused), and the
runner's body must be clear along the run-in and run-out.

Each chunk keeps its line (the bot's waypoints), its length along the chord, its heights in and out,
the gears it asks for and a difficulty (jumps, climbs, gear moments, the biggest gap, how much the
line winds; the bot's time per metre once tests/endless_chunk_verify.gd has run it).
"""
import argparse
import gzip
import json
import math
import multiprocessing
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data/endless/chunks.json.gz"  ## the shipped library (only --verified writes it)
CAND = ROOT / "qa/out/endless/chunk_candidates.json.gz"  ## the cut, before the bot has run it

WIDTH = 22.0  ## m each side of the line (--widths measured it: see DECISIONS 2026-11-24 chunks)
MIN_LEN, MAX_LEN = 120.0, 180.0  ## m of route
MAX_BACK = 6.0  ## m a window may turn back along its chord
MAX_SIDE = 40.0  ## m it may stray from the chord
MAX_OVERHANG = 3.0  ## m the landing / takeoff roof may reach past its edge (a building at an angle)
MIN_RUNOUT = 4.0  ## m from the exit waypoint to the lip (the takeoff into the seam)
MAX_RUNOUT = 30.0
MIN_RUNIN = 1.0  ## m from the landing edge to the entry waypoint
MAX_RUNIN = 30.0
MAX_TURN = 55.0  ## deg: the exit's last leg against the chord (and the entry's first)
DETAIL_REACH = 2.0  ## (MapBuilder: a gear building's details take its gear)
PER_CITY = 1  ## chunks kept per city (variety: a district each)
KEEP = 260  ## candidates written (the bot's run then decides)


# ---- geometry -----------------------------------------------------------------------------------

def euler(r):
    """Godot's Basis.from_euler(deg, YXZ) = Ry * Rx * Rz, as rows."""
    x, y, z = (math.radians(float(v)) for v in r)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return mm(mm(ry, rx), rz)


def mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mv(m, v):
    return [m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
            m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2]]


def box_corners(pos, size, rot):
    m = euler(rot)
    h = [float(s) * 0.5 for s in size]
    out = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                d = mv(m, [h[0] * sx, h[1] * sy, h[2] * sz])
                out.append([pos[0] + d[0], pos[1] + d[1], pos[2] + d[2]])
    return out


def corners_of(p):
    k = p["kind"]
    pos = [float(v) for v in p["pos"]]
    rot = p.get("rot", [0, 0, 0]) or [0, 0, 0]
    if k in ("block", "deco", "lamp"):
        return box_corners(pos, p.get("size", [1, 1, 1]), rot)
    if k == "cyl":
        r = float(p.get("radius", 1.0))
        return box_corners(pos, [r * 2, float(p.get("height", 1.0)), r * 2], rot)
    if k == "extrude":
        xs = [float(q[0]) for q in p["profile"]]
        ys = [float(q[1]) for q in p["profile"]]
        d = float(p.get("depth", 2.0))
        m = euler(rot)
        out = []
        for x in (min(xs), max(xs)):
            for y in (min(ys), max(ys)):
                for z in (0.0, -d):
                    q = mv(m, [x, y, z])
                    out.append([pos[0] + q[0], pos[1] + q[1], pos[2] + q[2]])
        return out
    if k == "windows":
        w, h = float(p["size"][0]), float(p["size"][1])
        m = euler(rot)
        out = []
        for sx in (-1, 1):
            for sy in (-1, 1):
                q = mv(m, [w * 0.5 * sx, h * 0.5 * sy, 0.0])
                out.append([pos[0] + q[0], pos[1] + q[1], pos[2] + q[2]])
        return out
    if k == "pipe":
        r = float(p.get("r", 0.15))
        out = []
        for q in p.get("pts", []):
            for s in (-r, r):
                out.append([pos[0] + float(q[0]) + s, pos[1] + float(q[1]), pos[2] + float(q[2]) + s])
        return out or [pos]
    return [pos]


def aabb(cs):
    return ([min(c[0] for c in cs), min(c[1] for c in cs), min(c[2] for c in cs)],
            [max(c[0] for c in cs), max(c[1] for c in cs), max(c[2] for c in cs)])


def touch(a, b, grow=0.06):
    return all(a[0][i] - grow <= b[1][i] and b[0][i] - grow <= a[1][i] for i in range(3))


def seg_box_dist(p0, p1, lo, hi):
    """xz distance from a segment to a box (sampled: segments are a few metres)."""
    n = max(1, int(math.dist(p0, p1) / 1.5))
    best = 1e9
    for k in range(n + 1):
        t = k / n
        x = p0[0] + (p1[0] - p0[0]) * t
        z = p0[1] + (p1[1] - p0[1]) * t
        dx = max(lo[0] - x, 0.0, x - hi[0])
        dz = max(lo[2] - z, 0.0, z - hi[2])
        best = min(best, math.hypot(dx, dz))
    return best


# ---- a city -------------------------------------------------------------------------------------

def load_map(n):
    p = ROOT / f"data/maps/city_{n}_gear.json"
    if p.exists():
        return json.loads(p.read_text())
    return json.loads(gzip.decompress((ROOT / f"data/maps/city_{n}_gear.json.gz").read_bytes()))


def effective_bands(pieces, ab):
    """MapBuilder.build's gear assignment, on the whole city: details wholly within DETAIL_REACH of a
    gear building take its gear; windows (0.6 m up) and dressing (6 m up) on one go with it."""
    bands = {}
    boxes = [(ab[i], int(p["band"])) for i, p in enumerate(pieces) if p["kind"] == "block" and int(p.get("band", -1)) >= 0]
    for i, p in enumerate(pieces):
        k = p["kind"]
        b = int(p.get("band", -1)) if k in ("block", "cyl", "extrude") else -1
        if k == "block" and b < 0 and boxes and "paint" not in p:
            lo, hi = ab[i]
            for (alo, ahi), bb in boxes:
                if lo[0] >= alo[0] - DETAIL_REACH and hi[0] <= ahi[0] + DETAIL_REACH and lo[2] >= alo[2] - DETAIL_REACH \
                        and hi[2] <= ahi[2] + DETAIL_REACH and lo[1] >= alo[1] - 0.5 and hi[1] <= ahi[1] + 1.5:
                    b = bb
                    break
        elif k in ("windows", "deco") and boxes:
            up = 0.6 if k == "windows" else 6.0
            x, y, z = (float(v) for v in p["pos"])
            for (alo, ahi), bb in boxes:
                if alo[0] - 0.6 < x < ahi[0] + 0.6 and alo[2] - 0.6 < z < ahi[2] + 0.6 and alo[1] - 0.6 < y < ahi[1] + up:
                    b = bb
                    break
        bands[i] = b
    return bands


def flat_tilt(p):
    r = p.get("rot", [0, 0, 0]) or [0, 0, 0]
    return abs(float(r[0])) < 0.5 and abs(float(r[2])) < 0.5


class Frame:
    """City -> chunk: translate the entry to the origin, turn the chord onto -z, heights over the fog."""

    def __init__(self, entry, exit_, fog):
        cx, cz = exit_[0] - entry[0], exit_[2] - entry[2]
        theta = math.atan2(-cx, -cz)  # the chord's yaw (0 = toward -z)
        self.a = -theta  # turn by this (deg in yaw) to put it on -z
        self.ca, self.sa = math.cos(self.a), math.sin(self.a)
        self.e = entry
        self.fog = fog
        self.dz = 0.0  # set once the landing edge is known (the origin moves back to it)

    def pt(self, v):
        x, z = v[0] - self.e[0], v[2] - self.e[2]
        # Ry(a) * (x, z): x' = x cos a + z sin a, z' = -x sin a + z cos a
        return [x * self.ca + z * self.sa, v[1] - self.fog, -x * self.sa + z * self.ca - self.dz]

    def vec(self, v):
        return [v[0] * self.ca + v[2] * self.sa, v[1], -v[0] * self.sa + v[2] * self.ca]

    def yaw(self):
        return math.degrees(self.a)


def city_job(n):
    try:
        return cut_city(n)
    except Exception as ex:  # (a bad city is skipped, said)
        return {"city": n, "error": repr(ex), "chunks": [], "stats": {}}


def windows_of(r):
    """Candidate (s, e) index pairs: 120-180 m of route, piece-free, solid ends, forward."""
    out = []
    n = len(r)
    bad_end = lambda k: any(r[k][3].get(f) for f in ("jump", "air", "climb", "piece")) or \
        (k > 0 and any(r[k - 1][3].get(f) for f in ("jump", "air", "climb")))
    for s in range(n):
        if bad_end(s) or s == 0:
            continue
        L = 0.0
        for e in range(s + 1, n):
            if r[e][3].get("piece"):
                break
            L += math.dist(r[e - 1][:3], r[e][:3])
            if L > MAX_LEN:
                break
            if L < MIN_LEN or bad_end(e) or e >= n - 1:
                continue
            ax, az = r[e][0] - r[s][0], r[e][2] - r[s][2]
            al = math.hypot(ax, az)
            if al < 0.5 * L:
                continue
            ux, uz = ax / al, az / al
            proj = [(r[k][0] - r[s][0]) * ux + (r[k][2] - r[s][2]) * uz for k in range(s, e + 1)]
            side = [abs(-(r[k][0] - r[s][0]) * uz + (r[k][2] - r[s][2]) * ux) for k in range(s, e + 1)]
            run = -1e9
            back = 0.0
            for pv in proj:
                run = max(run, pv)
                back = max(back, run - pv)
            if back > MAX_BACK or max(side) > MAX_SIDE or min(proj) < -3.0 or max(proj) > al + 3.0:
                continue
            out.append((s, e, L, al))
    return out


def cut_city(n, width=WIDTH, stats_only=False):
    rf = json.loads((ROOT / f"tests/city_{n}_gear_routes.json").read_text())
    r = rf["r1"]
    cands = windows_of(r)
    if not cands:
        return {"city": n, "chunks": [], "stats": {"windows": 0}}
    m = load_map(n)
    fog = float(m.get("atmos", {}).get("fog_floor", 0.0))
    kill = float(m.get("kill_y", fog - 12.0))
    pieces = [p for p in m["pieces"] if p["kind"] in ("block", "extrude", "cyl", "windows", "deco", "pipe", "lamp")]
    cs = [corners_of(p) for p in pieces]
    ab = [aabb(c) for c in cs]
    bands = effective_bands(pieces, ab)
    movers = []  # [x, y, z] of everything that moves with the gears (kept away from the line)
    for mo in (m.get("gear_config", {}) or {}).get("morphs", []):
        for po in mo.get("poses", {}).values():
            movers.append([float(v) for v in po["pos"]] + [10.0])
    for sp in m.get("shift_props", []) or []:
        movers.append([float(v) for v in sp["pos"]] + [4.0])
    for lm in m.get("shift_landmarks", []) or []:
        movers.append([float(v) for v in lm["pos"]] + [8.0 + float(lm.get("r", 0.0))])
    open_ids = set(str(i) for i in json.loads((ROOT / "data/roof_open.json").read_text()).get(str(n), []))
    stats = {"windows": len(cands)}
    out = []
    # longest windows first, then spread through the route (non-overlapping)
    cands.sort(key=lambda c: -c[2])
    used = []
    for (s, e, L, al) in cands:
        if any(not (e < u0 or s > u1) for (u0, u1) in used):
            continue
        ch, why = cut_window(n, r, s, e, L, pieces, cs, ab, bands, movers, fog, kill, open_ids, width)
        stats[why] = stats.get(why, 0) + 1
        if ch:
            used.append((s, e))
            out.append(ch)
            if stats_only or len(out) >= PER_CITY + 2:
                break
    return {"city": n, "chunks": out, "stats": stats}


def supported_at(sup, x, z, y, tol=0.25):
    """Is (x, z) on the top of a flat block or cylinder at height y (chunk frame)? -> the piece index."""
    for i, (kind, c, h, ca, sa, top) in sup:
        if abs(top - y) > tol:
            continue
        dx, dz = x - c[0], z - c[2]
        if kind == "cyl":
            if dx * dx + dz * dz <= h[0] * h[0]:
                return i
            continue
        lx = dx * ca - dz * sa
        lz = dx * sa + dz * ca
        if abs(lx) <= h[0] + 0.02 and abs(lz) <= h[2] + 0.02:
            return i
    return -1


def cut_window(n, r, s, e, L, pieces, cs, ab, bands, movers, fog, kill, open_ids, width):
    fr = Frame(r[s], r[e], fog)
    wl = [fr.pt(w) for w in r[s:e + 1]]
    # prefilter: pieces near the window's line (city frame, generous)
    xs = [w[0] for w in r[s:e + 1]]
    zs = [w[2] for w in r[s:e + 1]]
    pad = width + 45.0
    near = [i for i in range(len(pieces)) if ab[i][1][0] >= min(xs) - pad and ab[i][0][0] <= max(xs) + pad
            and ab[i][1][2] >= min(zs) - pad and ab[i][0][2] <= max(zs) + pad]
    # in the chunk frame (origin at the entry for now)
    P = {}
    for i in near:
        c2 = [fr.pt(c) for c in cs[i]]
        P[i] = (c2, aabb(c2))
    # flat tops that can hold a runner (blocks with no tilt, cylinders)
    sup = []
    for i in near:
        p = pieces[i]
        if p["kind"] == "block" and flat_tilt(p) and int(bands[i]) < 0:
            c = fr.pt(p["pos"])
            h = [float(v) * 0.5 for v in p["size"]]
            yaw = math.radians(float((p.get("rot") or [0, 0, 0])[1])) + fr.a
            sup.append((i, ("block", c, h, math.cos(yaw), math.sin(yaw), c[1] + h[1])))
        elif p["kind"] == "cyl" and int(bands[i]) < 0:
            c = fr.pt(p["pos"])
            sup.append((i, ("cyl", c, [float(p["radius"])], 1.0, 0.0, c[1] + float(p["height"]) * 0.5)))
    # the turn at each end (the chord is -z now)
    def leg_dir(a, b):
        dx, dz = b[0] - a[0], b[2] - a[2]
        ln = math.hypot(dx, dz)
        return None if ln < 0.5 else math.degrees(math.atan2(abs(dx), -dz))
    t_in = leg_dir(wl[0], wl[1])
    t_out = leg_dir(wl[-2], wl[-1])
    if t_in is None or t_out is None or t_in > MAX_TURN or t_out > MAX_TURN:
        return None, "turn"
    # the landing edge behind the entry, the lip past the exit (rays along the chord, x = the wp's)
    h_in, h_out = wl[0][1], wl[-1][1]
    in_sup = set()
    b = 0.0
    while b < MAX_RUNIN:
        k = supported_at(sup, wl[0][0], wl[0][2] + b + 0.1, h_in)
        if k < 0:
            break
        in_sup.add(k)
        b += 0.1
    if b < MIN_RUNIN or b >= MAX_RUNIN:
        return None, "runin"
    out_sup = set()
    f = 0.0
    while f < MAX_RUNOUT:
        k = supported_at(sup, wl[-1][0], wl[-1][2] - f - 0.1, h_out)
        if k < 0:
            break
        out_sup.add(k)
        f += 0.1
    if f < MIN_RUNOUT or f >= MAX_RUNOUT:
        return None, "runout"
    if abs(wl[0][0]) > 0.01 or abs(wl[-1][0]) > 0.01:
        return None, "frame"
    z_land = wl[0][2] + b  # (in the entry frame)
    z_lip = wl[-1][2] - f
    # how far the landing / takeoff roofs reach past their edges (standing at an angle)
    ov_in = max([0.3] + [P[i][1][1][2] - z_land for i in in_sup])
    ov_out = max([0.3] + [z_lip - P[i][1][0][2] for i in out_sup])
    if ov_in > MAX_OVERHANG or ov_out > MAX_OVERHANG:
        return None, "overhang"
    # movers near the line
    for mv_ in movers:
        q = fr.pt(mv_[:3])
        rad = mv_[3]
        if z_lip - rad < q[2] < z_land + rad and abs(q[1] - (h_in + h_out) * 0.5) < 25.0:
            for k in range(len(wl) - 1):
                if seg_box_dist((wl[k][0], wl[k][2]), (wl[k + 1][0], wl[k + 1][2]), q, q) < rad and abs(q[1] - wl[k][1]) < 10.0:
                    return None, "mover"
    # keep: between the planes (supports may overhang), in the corridor
    line2 = [(w[0], w[2]) for w in wl]
    line2 = [(0.0, z_land)] + line2 + [(0.0, z_lip)]
    keep = set()
    for i in near:
        p = pieces[i]
        if "paint" in p or "chute" in p:
            continue
        lo, hi = P[i][1]
        if i not in in_sup and hi[2] > z_land + ov_in + 0.001:
            continue
        if i not in out_sup and lo[2] < z_lip - ov_out - 0.001:
            continue
        if hi[2] > z_land + MAX_OVERHANG + 0.5 or lo[2] < z_lip - MAX_OVERHANG - 0.5:
            continue  # (a support that runs on: a long slab)
        d = min(seg_box_dist(line2[k], line2[k + 1], lo, hi) for k in range(len(line2) - 1))
        if d > width:
            continue
        keep.add(i)
    if not (in_sup <= keep and out_sup <= keep):
        return None, "support_cut"
    # what still stands: solids reach the street or touch a kept solid, again and again
    solid = lambda i: pieces[i]["kind"] in ("block", "extrude", "cyl")
    grounded = lambda i: P[i][1][0][1] <= -1.5
    changed = True
    while changed:
        changed = False
        ks = [i for i in keep if solid(i)]
        for i in ks:
            if grounded(i):
                continue
            if not any(j != i and touch(P[i][1], P[j][1]) for j in ks):
                keep.discard(i)
                changed = True
    ks = [i for i in keep if solid(i)]
    for i in list(keep):
        if solid(i):
            continue
        k = pieces[i]["kind"]
        g = 0.5 if k == "windows" else (1.0 if k == "pipe" else 0.1)
        if not any(touch(P[i][1], P[j][1], g) for j in ks):
            keep.discard(i)
    # every waypoint stands on something kept (tops: blocks and cylinders; a ramp or dressing in a pinch)
    ksup = [(i, d) for (i, d) in sup if i in keep]
    for k, w in enumerate(wl):
        if r[s + k][3].get("air"):
            continue
        if supported_at(ksup, w[0], w[2], w[1], 0.45) >= 0:
            continue
        ok = False
        for i in keep:
            if pieces[i]["kind"] in ("extrude", "deco", "block", "cyl"):
                lo, hi = P[i][1]
                if lo[0] - 0.3 <= w[0] <= hi[0] + 0.3 and lo[2] - 0.3 <= w[2] <= hi[2] + 0.3 and w[1] - 0.9 <= hi[1] <= w[1] + 0.6:
                    ok = True
                    break
        if not ok:
            return None, "unsupported"
    # the body clear along the run-in and run-out (a parapet at the lip, a tank on the landing)
    body = [i for i in keep if pieces[i]["kind"] in ("block", "extrude", "cyl") or (pieces[i]["kind"] == "deco" and min(float(v) for v in pieces[i]["size"]) >= 0.25)]
    # (and on past the edges, over the jumps in and out: nothing of the chunk overhead there)
    for (x, z0, z1, y) in ((wl[0][0], z_land + MAX_OVERHANG + 1.5, wl[0][2], h_in), (wl[-1][0], wl[-1][2], z_lip - MAX_OVERHANG - 1.5, h_out)):
        zz = z0
        while zz >= z1 - 0.01:
            for hgt in ((0.5, 1.0, 1.7) if z_lip + 0.2 <= zz <= z_land - 0.2 else (0.5, 1.0, 1.7, 2.4)):
                for i in body:
                    lo, hi = P[i][1]
                    if lo[0] < x + 0.31 and hi[0] > x - 0.31 and lo[2] - 0.3 < zz < hi[2] + 0.3 and lo[1] < y + hgt < hi[1]:
                        if any(inside_obb(pieces[i], fr, [x + dx, y + hgt, zz]) for dx in (-0.3, 0.0, 0.3)):
                            return None, "blocked_lip"
            zz -= 0.5
    return pack(n, r, s, e, L, pieces, P, keep, bands, fr, wl, b, f, z_land, z_lip, ov_in, ov_out, fog, kill, open_ids), "ok"


def inside_obb(p, fr, pt):
    """Is the chunk-frame point inside the piece's box (blocks, cylinders, dressing: their real shape)?"""
    if p["kind"] == "extrude":
        return True  # (its box: a ramp is in the way enough)
    rot = list(p.get("rot") or [0, 0, 0])
    rot[1] = float(rot[1]) + fr.yaw()
    c = fr.pt(p["pos"])
    d = [pt[0] - c[0], pt[1] - c[1], pt[2] - c[2]]
    m = euler(rot)
    l = [m[0][k] * d[0] + m[1][k] * d[1] + m[2][k] * d[2] for k in range(3)]  # (m^T d)
    if p["kind"] == "cyl":
        rr = float(p["radius"])
        return l[0] * l[0] + l[2] * l[2] < rr * rr and abs(l[1]) < float(p["height"]) * 0.5
    h = [float(v) * 0.5 for v in p["size"]]
    return all(abs(l[k]) < h[k] for k in range(3))


def rnd(v, q=100):
    return round(float(v) * q) / q


def pack(n, r, s, e, L, pieces, P, keep, bands, fr, wl, b, f, z_land, z_lip, ov_in, ov_out, fog, kill, open_ids):
    fr.dz = z_land  # the origin moves back to the landing edge
    yaw = fr.yaw()
    B, E, C, W, D, Pp, Lm, opened = [], [], [], [], [], [], [], []
    tones = 0
    for i in sorted(keep):
        p = pieces[i]
        k = p["kind"]
        pos = [rnd(v) for v in fr.pt(p["pos"])]
        rot = list(p.get("rot") or [0, 0, 0])
        rot = [rnd(rot[0]), rnd(float(rot[1]) + yaw), rnd(rot[2])]
        bd = int(bands[i])
        if k == "block":
            B.append(pos + [rnd(v) for v in p["size"]] + rot + [bd, rnd(p.get("tone", 1.0))])
        elif k == "cyl":
            C.append(pos + [rnd(p["radius"]), rnd(p["height"]), bd, rnd(p.get("tone", 1.0))])
        elif k == "extrude":
            E.append(pos + rot + [rnd(p.get("depth", 2.0)), bd, [rnd(v) for q in p["profile"] for v in q]])
        elif k == "windows":
            W.append(pos + [rnd(p["size"][0]), rnd(p["size"][1]), rot[1]] + [rnd(v) for v in p.get("cell", [1.8, 3.0])]
                     + [rnd(v) for v in p.get("win", [0.7, 1.3])] + [rnd(p.get("lit", 0.0)), int(p.get("seed", 1)) % 1000003, bd])
        elif k == "deco":
            if str(p.get("id", "")) in open_ids:
                opened.append(len(D))
            D.append(pos + [rnd(v) for v in p["size"]] + rot + [1 if p.get("shape", "box") == "cyl" else 0, rnd(p.get("tone", 1.0)), bd])
        elif k == "pipe":
            pts = [rnd(v) for q in p.get("pts", []) for v in fr.vec([float(x) for x in q])]
            Pp.append(pos + [rnd(p.get("r", 0.15), 1000)] + [rnd(v) for v in p.get("color", [0.32, 0.33, 0.34])] + [pts])
        elif k == "lamp":
            Lm.append(pos + [rnd(v) for v in p["size"]] + rot + [rnd(v) for v in p.get("color", [1, 0.9, 0.76])])
    wps = []
    for k, w in enumerate(r[s:e + 1]):
        q = fr.pt(w)
        fl = {kk: vv for kk, vv in w[3].items() if kk in ("jump", "gear", "crouch", "climb", "air")}
        wps.append([rnd(q[0]), rnd(q[1]), rnd(q[2]), fl])
    # what it asks
    jumps = sum(1 for w in wps if w[3].get("jump"))
    climbs = sum(1 for w in wps if w[3].get("climb"))
    gears = sorted(set(int(w[3]["gear"]) for w in wps if "gear" in w[3]))
    gear_n = sum(1 for k in range(1, len(wps)) if wps[k][3].get("gear") != wps[k - 1][3].get("gear"))
    max_gap = 0.0
    for k in range(len(wps) - 1):
        if wps[k][3].get("jump"):
            max_gap = max(max_gap, math.hypot(wps[k + 1][0] - wps[k][0], wps[k + 1][2] - wps[k][2]))
    length = -(z_lip - z_land)
    axial = -(wl[-1][2] - wl[0][2])
    ys = [w[1] for w in wps]
    per = 100.0 / length
    diff = jumps * per * 1.0 + climbs * per * 1.6 + gear_n * per * 0.6 + max(0.0, max_gap - 5.0) * 0.35 + (L / max(axial, 1.0) - 1.0) * 3.0 \
        + (max(ys) - min(ys)) * 0.05
    xs = [c[0] for i in keep for c in P[i][0]]
    return {"id": "%d_%d" % (n, s), "city": n, "wp0": s, "wp1": e, "len": rnd(length), "route": rnd(L),
            "h_in": rnd(wl[0][1]), "h_out": rnd(wl[-1][1]), "b": rnd(b), "f": rnd(f), "ov_in": rnd(ov_in), "ov_out": rnd(ov_out),
            "kill": rnd(kill - fog), "x": [rnd(min(xs)), rnd(max(xs))], "y": [rnd(min(ys)), rnd(max(ys))],
            "gears": gears, "feat": {"jumps": jumps, "climbs": climbs, "gear_moments": gear_n, "max_gap": rnd(max_gap),
            "wind": rnd(L / max(axial, 1.0))}, "diff": rnd(diff), "wps": wps,
            "blocks": B, "cyls": C, "extrudes": E, "windows": W, "deco": D, "pipes": Pp, "lamps": Lm, "open": opened}


def city_numbers():
    return sorted(int(p.name.split("_")[1]) for p in (ROOT / "tests").glob("city_*_gear_routes.json")
                  if (ROOT / f"data/maps/city_{p.name.split('_')[1]}_gear.json").exists()
                  or (ROOT / f"data/maps/city_{p.name.split('_')[1]}_gear.json.gz").exists())


def widths_report(nums):
    """For a sample of windows: how many roofs you could stand on near the line's height (a side
    option) each corridor width keeps, and the pieces it costs."""
    for wdt in (8.0, 14.0, 22.0, 30.0, 40.0):
        tot_p = tot_r = nch = 0
        for n in nums:
            res = cut_city(n, wdt, True)
            for ch in res["chunks"]:
                nch += 1
                tot_p += sum(len(ch[k]) for k in ("blocks", "cyls", "extrudes", "windows", "deco", "pipes", "lamps"))
                lo, hi = ch["y"]
                tot_r += sum(1 for bl in ch["blocks"] if bl[3] * bl[5] > 30.0 and lo - 6.0 <= bl[1] + bl[4] * 0.5 <= hi + 3.0)
        print("width %4.0f m: %d chunks, %.0f pieces a chunk, %.0f roofs near the line's height a chunk" % (wdt, nch, tot_p / max(nch, 1), tot_r / max(nch, 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--widths", action="store_true")
    ap.add_argument("--verified", default="")
    ap.add_argument("--cities", default="")
    ap.add_argument("--keep", type=int, default=KEEP)
    ap.add_argument("--budget_mb", type=float, default=3.5)
    ap.add_argument("--drop-floating-windows", dest="drop_floating_windows", action="store_true")
    ap.add_argument("--entries", default="")
    a = ap.parse_args()
    nums = city_numbers()
    if a.cities:
        nums = [int(x) for x in a.cities.split(",")]
    if a.widths:
        widths_report(nums[::60])
        return
    if a.verified:
        return keep_verified(pathlib.Path(a.verified), a.budget_mb)
    if a.drop_floating_windows:
        return drop_floating_windows()
    if a.entries:
        return write_entries([pathlib.Path(x) for x in a.entries.split(",")])
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) - 2)) as pool:
        res = pool.map(city_job, nums, chunksize=4)
    stats = {}
    chunks = []
    errs = 0
    for rr in res:
        if rr.get("error"):
            errs += 1
        for k, v in rr["stats"].items():
            stats[k] = stats.get(k, 0) + v
        chunks.extend(rr["chunks"][:PER_CITY])
    print("cities %d (%d errors), windows tried %s" % (len(nums), errs, json.dumps(stats)))
    # an even spread of difficulty: sort, take every k-th
    chunks.sort(key=lambda c: c["diff"])
    if len(chunks) > a.keep:
        step = len(chunks) / a.keep
        chunks = [chunks[int(i * step)] for i in range(a.keep)]
    write(chunks, {"source": "tools/endless_chunks.py", "width": WIDTH, "cities": len(set(c["city"] for c in chunks))}, CAND)


def write(chunks, meta, out=OUT):
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"version": 1, "meta": meta, "chunks": chunks}
    raw = json.dumps(doc, separators=(",", ":")).encode()
    out.write_bytes(gzip.compress(raw, 9, mtime=0))
    np = sum(sum(len(c[k]) for k in ("blocks", "cyls", "extrudes", "windows", "deco", "pipes", "lamps")) for c in chunks)
    print("wrote %s: %d chunks from %d cities, %d pieces (%.0f a chunk), %.2f MB (%.2f MB raw)" % (
        out.relative_to(ROOT), len(chunks), len(set(c["city"] for c in chunks)), np, np / max(len(chunks), 1),
        out.stat().st_size / 1e6, len(raw) / 1e6))


ENTRIES = ROOT / "data/endless/entries.json"


def write_entries(paths):
    """tests/endless_entry.gd's results -> data/endless/entries.json: for each chunk the ways in the
    bot ran clean every time ("direct" off another chunk's lip, "pad" off a short roof, "runway" off a
    13-16 m one; a runway that wasn't run because the pad was clean counts: it's version 2's way in, the
    library's verify). scripts/modes/endless_gen.gd allows() reads it."""
    res = {}
    lead = None
    for p in paths:
        d = json.loads(p.read_text())
        res.update(d["results"])
        lead = d.get("lead", lead)
    out = {}
    counts = {"direct": 0, "pad": 0, "runway": 0, "none": 0}
    for cid, row in sorted(res.items()):
        ok = lambda w: bool(row.get(w)) and all(r["ok"] for r in row[w])
        ways = [w for w in ("direct", "pad") if ok(w)]
        if ok("runway") or ok("pad"):
            ways.append("runway")
        for w in ways:
            counts[w] += 1
        if not ways:
            counts["none"] += 1
        out[cid] = ways
    # chunks the ace lost in full-course sweeps (kept by hand in the table's "course": their way in
    # isn't the trouble, their line is): the generator takes the next pick in their place
    course = json.loads(ENTRIES.read_text()).get("course", {}) if ENTRIES.exists() else {}
    doc = {"source": "tests/endless_entry.gd (tools/endless_chunks.py --entries)", "lead": lead, "counts": counts, "entries": out, "course": course}
    ENTRIES.write_text(json.dumps(doc, indent=0, sort_keys=True) + "\n")
    print("wrote %s: %d chunks, %s" % (ENTRIES.relative_to(ROOT), len(out), counts))


def drop_floating_windows():
    """The shipped library, its window grids whose centre isn't within 0.6 m of one of the chunk's own
    solids dropped (a grid kept because it touched a kept solid while its own building was cut away
    hung in the air: seen at a seam, 2026-11-24). Windows only: nothing the bot runs on changes."""
    doc = json.loads(gzip.decompress(OUT.read_bytes()))
    dropped = 0
    for c in doc["chunks"]:
        boxes = []
        for r in c["blocks"]:
            boxes.append(aabb(box_corners(r[0:3], r[3:6], r[6:9])))
        for r in c["cyls"]:
            boxes.append(([r[0] - r[3], r[1] - r[4] / 2, r[2] - r[3]], [r[0] + r[3], r[1] + r[4] / 2, r[2] + r[3]]))
        for r in c["extrudes"]:
            e = max([abs(float(v)) for v in r[8]] + [float(r[6])])
            boxes.append(([r[0] - e, r[1] - e, r[2] - e], [r[0] + e, r[1] + e, r[2] + e]))
        keep = []
        for w in c["windows"]:
            if any(all(lo[i] - 0.6 <= w[i] <= hi[i] + 0.6 for i in range(3)) for lo, hi in boxes):
                keep.append(w)
            else:
                dropped += 1
        c["windows"] = keep
    meta = dict(doc.get("meta", {}))
    meta["floating_windows_dropped"] = dropped
    print("dropped %d floating window grids" % dropped)
    write(doc["chunks"], meta)


def keep_verified(path, budget_mb):
    v = json.loads(path.read_text())
    doc = json.loads(gzip.decompress((CAND if CAND.exists() else OUT).read_bytes()))
    res = v.get("results", {})
    keep = []
    for c in doc["chunks"]:
        rr = res.get(c["id"])
        if not rr or not rr.get("ok"):
            continue
        c["bot_s"] = rnd(rr["secs"])
        # difficulty: the static score plus the bot's time per 100 m over the pace of a flat run
        c.setdefault("diff0", c["diff"])  # (the static score: run twice, the bot's time isn't added twice)
        c["diff"] = rnd(c["diff0"] + max(0.0, rr["secs"] / c["len"] * 100.0 - 6.5) * 0.8)
        keep.append(c)
    keep.sort(key=lambda c: c["diff"])
    # the size budget: drop from the middle of the difficulty spread first (the ends are rarer)
    meta = dict(doc.get("meta", {}))
    meta["verified"] = "%d of %d ran clean" % (len(keep), len(doc["chunks"]))
    while True:
        raw = json.dumps({"version": 1, "meta": meta, "chunks": keep}, separators=(",", ":")).encode()
        if len(gzip.compress(raw, 6)) <= budget_mb * 1e6 or len(keep) < 20:
            break
        keep.pop(len(keep) // 2)
    write(keep, meta)


if __name__ == "__main__":
    main()
