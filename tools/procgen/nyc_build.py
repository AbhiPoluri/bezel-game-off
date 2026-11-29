"""Noir Streets (tools/procgen/nyc.py) built for the game, plus the bot's waypoints for its routes.

    python3 -I tools/procgen/nyc_build.py 9001      # data/maps/nyc_9001.json, tests/nyc_9001_routes.json

Concrete for now (the noir kit dresses it later through the art hook: docs/ART_HOOK.md). Every
piece carries a "role" (nyc.py) for the dressing. Street, sidewalk and plate slabs carry
"nogear": the gear layer never takes the floor of a street away.
BUILD_OUT=<dir> writes both files there instead (scratch builds).
"""
import json
import math
import os
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/procgen"))
from map_kit import Map  # noqa: E402
import arch  # noqa: E402
import city_build as CB  # noqa: E402
import nyc as N  # noqa: E402

WARM = [1.0, 0.86, 0.62]
BUILD_OUT = os.environ.get("BUILD_OUT") or None
TONE = {"car": 0.55, "taxi": 1.25, "kiosk": 0.7, "newsstand": 0.7, "dock": 0.85, "stoop": 0.8, "shed": 0.6,
        "awning": 0.5, "landing": 0.45, "pier": 0.45, "mailbox": 0.5, "subway": 0.65, "plate": 0.5,
        "hoarding": 0.6, "street": 1.0, "sidewalk": 1.3, "walkup": 0.9, "taxpayer": 0.95, "tower": 0.8}


def minus(r, holes):
    """Rect r minus the holes, as rects (guillotine: split on each hole in turn)."""
    out = [r]
    for h in holes:
        nxt = []
        for (x0, z0, x1, z1) in out:
            if not (h[0] < x1 and h[2] > x0 and h[1] < z1 and h[3] > z0):
                nxt.append((x0, z0, x1, z1))
                continue
            if h[1] > z0:
                nxt.append((x0, z0, x1, h[1]))
            if h[3] < z1:
                nxt.append((x0, h[3], x1, z1))
            mz0, mz1 = max(z0, h[1]), min(z1, h[3])
            if h[0] > x0:
                nxt.append((x0, mz0, h[0], mz1))
            if h[2] < x1:
                nxt.append((h[2], mz0, x1, mz1))
        out = [q for q in nxt if q[2] - q[0] > 0.05 and q[3] - q[1] > 0.05]
    return out


def build(seed):
    c = N.district(seed)
    if c.mirror:
        N.mirror(c)
    g, found = N.plan(c)
    if not found:
        raise SystemExit(f"nyc {seed}: no route")
    name = f"nyc_{seed}"
    m = Map(name, look="city", seed=seed)
    m.data["merge_solids"] = True
    m.data["kill_y"] = N.KILL_Y
    art = random.Random(f"nyc:{seed}:art")

    def block(x0, z0, x1, z1, y0, y1, role, band=-1, tone=None, **kw):
        if x1 - x0 < 0.05 or z1 - z0 < 0.05 or y1 - y0 < 0.02:
            return None
        p = m.block(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), [x1 - x0, y1 - y0, z1 - z0], band=band)
        p["role"] = role
        p["tone"] = round(tone if tone is not None else TONE.get(role, 1.0), 3)
        for k, v in kw.items():
            p[k] = v
        return p

    def windows(L):
        hi = L.h - 1.5
        lo = 3.6
        if hi - lo < 3.0:
            return
        cell, win = ([arch.BAY * 1.4, N.STOREY], [1.2, 1.6])
        for (cx, cz), yaw, ln in ((((L.x0 + L.x1) / 2, L.z1), 0.0, L.x1 - L.x0), (((L.x0 + L.x1) / 2, L.z0), 180.0, L.x1 - L.x0),
                                  ((L.x1, (L.z0 + L.z1) / 2), 90.0, L.z1 - L.z0), ((L.x0, (L.z0 + L.z1) / 2), -90.0, L.z1 - L.z0)):
            if ln < 4.0:
                continue
            m.add("windows", (cx, (lo + hi) / 2, cz), size=[round(ln - 1.6, 2), round(hi - lo, 2)], rot=[0, yaw, 0],
                  cell=cell, win=win, lit=0.0, seed=art.randrange(1 << 30))

    # ---- buildings ------------------------------------------------------------------------------
    furniture = {id(b) for b in c.items}
    for L in c.lots:
        if L.role in ("walkup", "taxpayer", "tower"):
            block(L.x0, L.z0, L.x1, L.z1, N.DEEP, L.h, L.role, tone=round(art.uniform(0.75, 1.1), 3), lot=L.id)
            windows(L)
            if L.role != "tower":
                # a cornice lip on the street faces (looked at; the roof edge reads)
                m.deco(((L.x0 + L.x1) / 2, L.h - 0.15, (L.z0 + L.z1) / 2), [L.x1 - L.x0 + 0.3, 0.3, L.z1 - L.z0 + 0.3], tone=1.25)
    # ---- solids: furniture, fire escapes, hoardings, plates -------------------------------------
    for b in c.solids:
        kw = {("heading" if k == "yaw" else k): v for k, v in b.kw.items()}     # (a car's heading: for the art)
        block(b.x0, b.z0, b.x1, b.z1, b.y0, b.y1, b.role, band=b.band, **kw)
    # ---- the street: slabs under every corridor (minus the pits), sidewalks along the walls ------
    voids = list(c.voids)      # (corridors and voids are kept unflipped: flipped here)
    corr = c.corridors
    for r in corr:
        x0, z0, x1, z1 = r[:4]
        if c.mirror:
            x0, x1 = -x1, -x0
        for q in minus((x0, z0, x1, z1), [(-v[2], v[1], -v[0], v[3]) if c.mirror else v for v in voids]):
            block(q[0], q[1], q[2], q[3], N.DEEP, 0.0, "street", nogear=True)
    # sidewalk kerbs: a 0.15 m slab along each long wall of each corridor, cut at street mouths
    rects = [(-r[2], r[1], -r[0], r[3]) if c.mirror else tuple(r[:4]) for r in corr]
    vs = [(-v[2], v[1], -v[0], v[3]) if c.mirror else v for v in voids]
    for i, r in enumerate(rects):
        ax = corr[i][4]
        sw = 5.0 if ax == "z" else 4.0
        strips = [(r[0], r[1], r[0] + sw, r[3]), (r[2] - sw, r[1], r[2], r[3])] if ax == "z" else \
                 [(r[0], r[1], r[2], r[1] + sw), (r[0], r[3] - sw, r[2], r[3])]
        for st in strips:
            mouths = []
            for j, o in enumerate(rects):
                if j == i:
                    continue
                if ax == "z" and (abs(o[2] - r[0]) < 0.05 or abs(o[0] - r[2]) < 0.05):
                    mouths.append((st[0], o[1], st[2], o[3]))
                if ax == "x" and (abs(o[3] - r[1]) < 0.05 or abs(o[1] - r[3]) < 0.05):
                    mouths.append((o[0], st[1], o[2], st[3]))
            for q in minus(st, mouths + vs):
                block(q[0], q[1], q[2], q[3], 0.0, 0.15, "sidewalk", nogear=True)
    # street lamps on the avenue walls, 6 m up (a lamp has a body: none stands on a sidewalk, where
    # the line may run, and none hangs where a shed or landing puts a runner's head)
    lamp_n = 0
    walls = [L for L in c.lots if L.role in ("walkup", "taxpayer", "tower")]

    def on_wall(x, z):
        """A building face right behind the lamp (none hangs in a street's mouth)."""
        return any(L.x0 - 0.6 <= x <= L.x1 + 0.6 and L.z0 - 0.6 <= z <= L.z1 + 0.6 for L in walls)
    for i, r in enumerate(rects):
        ax = corr[i][4]
        # (the street is the floor you play on: pools of light down it, both walls, staggered)
        if ax == "z":
            sides = [((r[0] + 0.35), 0.0), ((r[2] - 0.35), 12.0)]
            for xk, off in sides:
                zk = r[1] + 8.0 + off
                while zk < r[3] - 4.0 and lamp_n < 48:
                    if not any(v[0] <= xk <= v[2] and v[1] - 2 <= zk <= v[3] + 2 for v in vs) and on_wall(xk, zk):
                        m.lamp((xk, 6.0, zk), (0.5, 0.25, 0.5), color=WARM, light=1.8)
                        lamp_n += 1
                    zk += 24.0
        elif r[2] - r[0] > 40.0:      # the long cross street: its south wall (the fire escape is on the north)
            xk = r[0] + 10.0
            while xk < r[2] - 6.0 and lamp_n < 48:
                if not any(v[0] - 2 <= xk <= v[2] + 2 and v[1] <= r[1] + 0.35 <= v[3] for v in vs) and on_wall(xk, r[1] + 0.35):
                    m.lamp((xk, 6.0, r[1] + 0.35), (0.5, 0.25, 0.5), color=WARM, light=1.8)
                    lamp_n += 1
                xk += 22.0

    # ---- start, goal, light, fog ----------------------------------------------------------------
    sx, sy, sz, syaw = c.spawn
    m.spawn((sx, sy, sz), yaw=180.0)      # (Godot: yaw 180 looks down +z, north up the avenue)
    m.trigger("start", (sx, 0.0, sz), (8, 4, 8), name="start")
    G = c.goal
    m.trigger("goal", (G.cx, 0.0, G.cz), (G.x1 - G.x0, 4, 6), name="goal")
    m.add("cyl", (G.cx, 1.6, G.cz), radius=0.18, height=3.2, rot=[0, 0, 0], band=-1, surface="concrete")
    m.lamp((G.cx, 3.3, G.cz), (0.5, 0.25, 0.5), color=WARM, light=2.4)
    # Night in the canyons: the haze pooled down in the pits and trenches, the street itself clear.
    m.data["atmos"] = {"fog_floor": -2.0, "fog_floor_density": 0.03, "fog": 1.2, "scatter": 0.12, "ambient": 1.15,
                       "moon": 0.7, "moon_dir": [-30.0, -74.0], "shadow_dist": 90.0, "ramp_hi": 0.66, "ramp_gamma": 1.25,
                       "city_glow": 0.9, "city_col": [0.6, 0.33, 0.15], "sky_fog": 0.6}
    bx = c.bbox
    m.data["backdrop"] = {"rect": [bx[0] - 6, bx[1] - 6, bx[2] + 6, bx[3] + 6], "seed": seed, "structures": 150,
                          "root_y": -60.0, "near_lo": 10.0, "near_hi": 60.0, "margin": 500.0, "clear": 60.0, "haze_floor": -2.0}
    abyss = [-3.0, 30.0]
    m.data["concrete"] = {"panels": 1.0, "panel_size": [3.2, N.STOREY], "abyss": abyss}
    m.data["backdrop"]["abyss"] = abyss
    m.data["stencils"] = False      # owner: no text, signs or lettering
    m.data["gear_rules"] = "city+midmove"
    m.data["gear_config"] = {"morphs": [], "chain_flow": 0.0, "flow_band_cap": False, "flow_band_cap_zones": []}
    m.data["layout"] = {"kind": "nyc", "seed": seed, "notes": c.notes, "mirror": c.mirror}
    out = m.save(BUILD_OUT)

    # ---- the bot's waypoints --------------------------------------------------------------------
    routes = {"_meta": {"auto_up": True, "source": "nyc.py", "times": [round(t, 1) for t, _ in found]}}
    for k, (t, p) in enumerate(found):
        routes[f"r{k + 1}"] = CB.waypoints(c, g, c.start, p)
    (pathlib.Path(BUILD_OUT) if BUILD_OUT else ROOT / "tests").joinpath(f"{name}_routes.json").write_text(json.dumps(routes))
    print(f"wrote {out}: {len(m.data['pieces'])} pieces; routes {[round(t, 1) for t, _ in found]}")
    for t, p in found:
        print("  ", round(t, 1), " | ".join(N.describe(c, p)))
    return c, g, found


if __name__ == "__main__":
    for s in [int(a) for a in sys.argv[1:] if not a.startswith("--")] or [9001]:
        build(s)
