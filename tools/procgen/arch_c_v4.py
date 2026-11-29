"""Round 4: Canted Brutalism 12-family Architectural Shape Vocabulary (C_v4).

Evaluated in Bezel's shipped sodium look (`--look=sodium`) so the ONLY change vs Round 2 candC
is geometry & silhouette diversity.

12 silhouette-distinct building families (all grounded at y0, zero floating pieces, collision == visual,
strictly inside lot (w, d) and clear of routes):
  1. canted_blade        - Steeply leaning trapezoid blade with wedge crown & knife fin
  2. stepped_wedge       - 3-4 asymmetric stair-stepped setbacks climbing into a diagonal wedge
  3. split_twin          - Asymmetric twin shafts with wide open sky-slot + 2-3 recessed sky-bridges
  4. cantilever_L        - Offset vertical spine + bold overhanging top hammerhead on diagonal struts
  5. inverted_ziggurat   - Narrow pedestal flaring wide in stepped tiers toward top on splayed V-struts
  6. hollow_frame        - Monumental slab with a HUGE open sky portal/void punched through its middle
  7. tapering_obelisk    - 3-tier dramatically tapering spire crowned with a steep razor needle tip
  8. tri_wing            - Y-plan / 3-wing radiating vertical fins at 0/120/240 deg of staggered heights
  9. sawtooth_block      - Broad mass crowned by 3-4 rhythmic sharp triangular sawtooth roof peaks
 10. podium_offset_tower - Wide chunky flat-cut podium with a tall ultra-slim offset corner tower
 11. canted_drum         - Stepped cylindrical brutalist drum (`cyl`) pierced by a tall vertical spine fin
 12. jenga_stack         - 4-5 alternating horizontally cantilevered offset box tiers (>=55% overlap)
"""
import json
import math
import os
import pathlib
import random

FLOOR = 3.2

FAMILIES = (
    "canted_blade",
    "stepped_wedge",
    "split_twin",
    "cantilever_L",
    "inverted_ziggurat",
    "hollow_frame",
    "tapering_obelisk",
    "tri_wing",
    "sawtooth_block",
    "podium_offset_tower",
    "canted_drum",
    "jenga_stack",
)

# Minimum (min_dim, max_dim) required for each family to read crisply in silhouette
FAMILY_MIN_DIMS = {
    "canted_blade":        (4.5, 5.5),
    "stepped_wedge":       (5.5, 7.0),
    "split_twin":          (6.5, 8.5),
    "cantilever_L":        (6.0, 8.0),
    "inverted_ziggurat":   (6.5, 7.5),
    "hollow_frame":        (6.0, 9.0),
    "tapering_obelisk":    (5.0, 5.5),
    "tri_wing":            (6.5, 7.0),
    "sawtooth_block":      (6.0, 9.0),
    "podium_offset_tower": (6.0, 7.5),
    "canted_drum":         (5.5, 5.5),
    "jenga_stack":         (5.5, 6.5),
}

# 4 spatial district dialects (seed-permuted per city): each weights a distinct mix of families
# (never a single family!) so districts feel different while staying richly mixed everywhere.
DISTRICT_WEIGHTS = {
    "SPIRES_FRAMES": {
        "canted_blade": 2.4, "tapering_obelisk": 2.6, "hollow_frame": 2.5, "split_twin": 1.8,
        "tri_wing": 1.6, "cantilever_L": 1.4, "stepped_wedge": 1.0, "inverted_ziggurat": 1.1,
        "sawtooth_block": 0.9, "podium_offset_tower": 1.4, "canted_drum": 1.0, "jenga_stack": 1.0,
    },
    "TERRACES_ZIGGURATS": {
        "stepped_wedge": 2.6, "inverted_ziggurat": 2.5, "sawtooth_block": 2.4, "jenga_stack": 2.0,
        "podium_offset_tower": 1.7, "cantilever_L": 1.4, "canted_blade": 1.1, "hollow_frame": 1.1,
        "canted_drum": 1.3, "split_twin": 1.0, "tapering_obelisk": 0.9, "tri_wing": 1.0,
    },
    "CANTILEVERS_TWINS": {
        "cantilever_L": 2.6, "split_twin": 2.5, "jenga_stack": 2.4, "hollow_frame": 1.9,
        "podium_offset_tower": 1.7, "canted_blade": 1.5, "inverted_ziggurat": 1.4, "tri_wing": 1.2,
        "stepped_wedge": 1.0, "sawtooth_block": 1.0, "tapering_obelisk": 0.9, "canted_drum": 1.1,
    },
    "DRUMS_WINGS": {
        "canted_drum": 2.7, "tri_wing": 2.6, "podium_offset_tower": 2.3, "sawtooth_block": 1.8,
        "tapering_obelisk": 1.6, "stepped_wedge": 1.4, "cantilever_L": 1.2, "hollow_frame": 1.3,
        "canted_blade": 1.1, "split_twin": 1.1, "inverted_ziggurat": 1.1, "jenga_stack": 1.2,
    },
}
DISTRICT_NAMES = tuple(DISTRICT_WEIGHTS.keys())

DISTRICT_DRESS = {
    "SPIRES_FRAMES": "vertical_blades",
    "TERRACES_ZIGGURATS": "canted_brows",
    "CANTILEVERS_TWINS": "framed_piers",
    "DRUMS_WINGS": "monolith_colonnade",
}

DISTRICT_WIN = {
    "SPIRES_FRAMES":      [([1.5, FLOOR], [0.42, 2.55]), ([1.9, FLOOR], [0.50, 2.45])],
    "TERRACES_ZIGGURATS": [([2.8, FLOOR], [2.10, 1.10]), ([3.4, FLOOR], [2.50, 1.20])],
    "CANTILEVERS_TWINS":  [([3.2, FLOOR], [1.95, 1.80]), ([2.4, FLOOR], [0.65, 2.40])],
    "DRUMS_WINGS":        [([4.0, FLOOR * 1.4], [1.35, 1.65]), ([2.2, FLOOR], [0.55, 2.35])],
}


class _Frame:
    def __init__(self, x, z, yaw):
        self.x, self.z = x, z
        a = math.radians(yaw)
        self.ax = (math.cos(a), -math.sin(a))
        self.az = (math.sin(a), math.cos(a))
        self.yaw = yaw

    def w(self, lx, ly, lz):
        return (
            self.x + lx * self.ax[0] + lz * self.az[0],
            ly,
            self.z + lx * self.ax[1] + lz * self.az[1],
        )


def _faces(w, d):
    return [
        ("+z", (0.0, d / 2), (0.0, 1.0), w, 0.0),
        ("-z", (0.0, -d / 2), (0.0, -1.0), w, 180.0),
        ("+x", (w / 2, 0.0), (1.0, 0.0), d, 90.0),
        ("-x", (-w / 2, 0.0), (-1.0, 0.0), d, -90.0),
    ]


def _box(m, F, lx, ly, lz, sx, sy, sz, extra_yaw=0.0, pitch=0.0, roll=0.0, tone=1.0, surface="concrete"):
    if sx < 0.08 or sy < 0.08 or sz < 0.08:
        return None
    p = m.add("block", F.w(lx, ly, lz),
              size=[round(sx, 3), round(sy, 3), round(sz, 3)],
              rot=[round(pitch, 3), round(F.yaw + extra_yaw, 3), round(roll, 3)],
              band=-1, surface=surface)
    p["tone"] = round(tone, 3)
    return p


def _extrude(m, F, lx, ly, lz, prof, depth, extra_yaw=0.0, surface="concrete"):
    if depth < 0.08:
        return None
    return m.add("extrude", F.w(lx, ly, lz),
                 profile=[[round(px, 3), round(py, 3)] for px, py in prof],
                 depth=round(depth, 3), rot=[0.0, round(F.yaw + extra_yaw, 3), 0.0],
                 band=-1, surface=surface)


def _cyl(m, F, lx, ly, lz, radius, height, extra_yaw=0.0, tone=1.0, surface="concrete"):
    if radius < 0.15 or height < 0.15:
        return None
    p = m.add("cyl", F.w(lx, ly, lz),
              radius=round(radius, 3), height=round(height, 3),
              rot=[0.0, round(F.yaw + extra_yaw, 3), 0.0],
              band=-1, surface=surface)
    p["tone"] = round(tone, 3)
    return p


def _wins(m, F, w, d, lo, hi, cell, win, rng, ox=0.0, oz=0.0, faces_filter=None, lit=0.0):
    if hi - lo < cell[1] or w < 2.2 or d < 2.2:
        return
    rows = int((hi - lo) / cell[1])
    if rows < 1:
        return
    h = rows * cell[1]
    wy = (lo + hi) / 2
    for name, (cx, cz), (nx, nz), fL, fyaw in _faces(w, d):
        if faces_filter and name not in faces_filter:
            continue
        cols = int((fL - 1.2) / cell[0])
        if cols < 1:
            continue
        m.add("windows", F.w(ox + cx + nx * 0.03, wy, oz + cz + nz * 0.03),
              size=[round(cols * cell[0], 2), round(h, 2)],
              rot=[0.0, round(F.yaw + fyaw, 3), 0.0],
              cell=list(cell), win=list(win), lit=0.0, seed=rng.randrange(1 << 30))


# ================================================================================================
# 12 SILHOUETTE-DISTINCT BUILDING FAMILY BUILDERS
# All strictly inside (w, d), grounded at y0, zero floating pieces, collision == visuals!
# ================================================================================================

def build_family(fam, m, x, z, yaw, w, d, y0, h, tone, rng, cell, win, lit=0.0, lo_h=0.0):
    """Emits one of the 12 silhouette-distinct building families grounded at y0."""
    F = _Frame(x, z, yaw)
    top = y0 + h
    vis_y0 = max(y0 + 4.0, lo_h - 4.0)
    vis_h = max(10.0, top - vis_y0)
    along_x = (w >= d)
    sgn = rng.choice([-1, 1])

    # ---- 1. CANTED BLADE (signature C: steep leaning trapezoid + wedge peak + knife fin) ----
    if fam == "canted_blade":
        wh = min(rng.uniform(5.5, 12.5), max(w, d) * 0.72)
        body_h = max(10.0, h - wh * 0.35)
        lean_frac = rng.uniform(0.22, 0.36)
        if along_x:
            bd = max(3.6, d * rng.uniform(0.62, 0.86))
            lean = w * lean_frac
            prof = ([[-w / 2, 0.0], [w / 2, 0.0], [w / 2, body_h + wh], [-w / 2 + lean, body_h]]
                    if sgn > 0 else
                    [[-w / 2, 0.0], [w / 2, 0.0], [w / 2 - lean, body_h], [-w / 2, body_h + wh]])
            _extrude(m, F, 0, y0, bd / 2, prof, bd)
            # Spine knife fin jutting past high peak
            fin_h = min(9.0, vis_h * 0.24)
            _box(m, F, sgn * (w / 2 - 0.5), y0 + body_h + wh - 1.5 + fin_h / 2, 0, 1.0, fin_h + 3.0, bd * 0.45, tone=1.22)
            _wins(m, F, w, bd, max(y0 + 4.0, y0 + body_h - 32.0), y0 + body_h - 1.5, cell, win, rng,
                  faces_filter={"+x" if sgn > 0 else "-x"}, lit=lit)
        else:
            bw = max(3.6, w * rng.uniform(0.62, 0.86))
            lean = d * lean_frac
            prof = ([[-d / 2, 0.0], [d / 2, 0.0], [d / 2, body_h + wh], [-d / 2 + lean, body_h]]
                    if sgn > 0 else
                    [[-d / 2, 0.0], [d / 2, 0.0], [d / 2 - lean, body_h], [-d / 2, body_h + wh]])
            _extrude(m, F, -bw / 2, y0, 0, prof, bw, extra_yaw=-90.0)
            fin_h = min(9.0, vis_h * 0.24)
            _box(m, F, 0, y0 + body_h + wh - 1.5 + fin_h / 2, sgn * (d / 2 - 0.5), bw * 0.45, fin_h + 3.0, 1.0, tone=1.22)
            _wins(m, F, bw, d, max(y0 + 4.0, y0 + body_h - 32.0), y0 + body_h - 1.5, cell, win, rng,
                  faces_filter={"+z" if sgn > 0 else "-z"}, lit=lit)
        return y0 + body_h + wh

    # ---- 2. STEPPED WEDGE (3-4 dramatic stair-stepped terraces climbing one side + wedge) ----
    if fam == "stepped_wedge":
        n_tiers = rng.choice([3, 4])
        wh = min(6.5, max(w, d) * 0.38)
        # Keep lower pedestal grounded to y0, step above vis_y0 so every step reads clearly above rooftops!
        base_top = vis_y0 + vis_h * 0.28
        rem_h = max(8.0, top - base_top - wh * 0.5)
        th = rem_h / n_tiers
        _box(m, F, 0, (y0 + base_top) / 2, 0, w, base_top - y0, d, tone=tone * 0.84)
        cur_y = base_top
        for ti in range(n_tiers):
            frac = 1.0 - (ti + 1) * (0.62 / n_tiers)
            tw = max(3.0, w * frac) if along_x else max(3.2, w * (1.0 - ti * 0.08))
            td = max(3.2, d * (1.0 - ti * 0.08)) if along_x else max(3.0, d * frac)
            ox = sgn * (w - tw) * 0.48 if along_x else 0.0
            oz = 0.0 if along_x else sgn * (d - td) * 0.48
            _box(m, F, ox, cur_y + th / 2, oz, tw, th, td, tone=min(1.32, tone * (0.90 + ti * 0.09)))
            _wins(m, F, tw, td, cur_y + 0.6, cur_y + th - 0.6, cell, win, rng, ox=ox, oz=oz, lit=lit)
            cur_y += th
        if along_x:
            _extrude(m, F, ox, cur_y, oz + td / 2, [[-tw / 2, 0.0], [tw / 2, 0.0], [sgn * tw / 2, wh]], td)
        else:
            _extrude(m, F, ox - tw / 2, cur_y, oz, [[-td / 2, 0.0], [td / 2, 0.0], [sgn * td / 2, wh]], tw, extra_yaw=-90.0)
        return cur_y + wh

    # ---- 3. SPLIT TWIN (unequal paired towers + WIDE open sky-slot + 2-3 sky-bridges) ----
    if fam == "split_twin":
        if along_x:
            gap = min(5.4, max(2.6, w * rng.uniform(0.28, 0.36)))
            sbw = max(2.4, (w - gap) / 2.0)
            bd = max(4.2, d * rng.uniform(0.74, 0.96))
            hd = max(5.0, vis_h * rng.uniform(0.18, 0.34))
            h_short = max(12.0, h - hd)
            for side, bh in ((-1, h), (1, h_short)):
                bx = side * (sbw / 2 + gap / 2)
                _box(m, F, bx, y0 + bh / 2, 0, sbw, bh, bd, tone=tone if side < 0 else max(0.50, tone * 0.78))
                _wins(m, F, sbw, bd, max(y0 + 4.0, y0 + bh - 34.0), y0 + bh - 1.5, cell, win, rng, ox=bx, lit=lit)
                wh = min(6.5, sbw * 1.1)
                _extrude(m, F, bx, y0 + bh, bd / 2, [[-sbw / 2, 0.0], [sbw / 2, 0.0], [side * sbw / 2, wh]], bd)
            # 2-3 distinct sky-bridges spanning the open sky-slot (anchored 0.8 m into both shafts)
            for frac in (0.42, 0.72, 0.90) if vis_h > 28.0 else (0.50, 0.84):
                by = vis_y0 + (y0 + h_short - vis_y0) * frac
                if by > y0 + 8.0:
                    _box(m, F, 0, by, 0, gap + 1.6, 2.2, bd * 0.56, tone=min(1.34, tone * 1.24))
        else:
            gap = min(5.4, max(2.6, d * rng.uniform(0.28, 0.36)))
            sbd = max(2.4, (d - gap) / 2.0)
            bw = max(4.2, w * rng.uniform(0.74, 0.96))
            hd = max(5.0, vis_h * rng.uniform(0.18, 0.34))
            h_short = max(12.0, h - hd)
            for side, bh in ((-1, h), (1, h_short)):
                bz = side * (sbd / 2 + gap / 2)
                _box(m, F, 0, y0 + bh / 2, bz, bw, bh, sbd, tone=tone if side < 0 else max(0.50, tone * 0.78))
                _wins(m, F, bw, sbd, max(y0 + 4.0, y0 + bh - 34.0), y0 + bh - 1.5, cell, win, rng, oz=bz, lit=lit)
                wh = min(6.5, sbd * 1.1)
                _extrude(m, F, -bw / 2, y0 + bh, bz, [[-sbd / 2, 0.0], [sbd / 2, 0.0], [side * sbd / 2, wh]], bw, extra_yaw=-90.0)
            for frac in (0.42, 0.72, 0.90) if vis_h > 28.0 else (0.50, 0.84):
                by = vis_y0 + (y0 + h_short - vis_y0) * frac
                if by > y0 + 8.0:
                    _box(m, F, 0, by, 0, bw * 0.56, 2.2, gap + 1.6, tone=min(1.34, tone * 1.24))
        return top + 5.0

    # ---- 4. CANTILEVER L (offset vertical spine + huge overhanging hammerhead + diagonal knee struts) ----
    if fam == "cantilever_L":
        head_h = max(6.0, min(vis_h * rng.uniform(0.28, 0.42), 18.0))
        cy0 = top - head_h
        if along_x:
            sw = max(3.4, w * rng.uniform(0.36, 0.44))
            sd = max(3.8, d * rng.uniform(0.70, 0.90))
            sx_off = -sgn * (w - sw) * 0.5
            # Grounded vertical spine shaft on one side
            _box(m, F, sx_off, (y0 + cy0 + 0.5) / 2, 0, sw, (cy0 - y0) + 0.5, sd, tone=tone * 0.84)
            _wins(m, F, sw, sd, max(y0 + 4.0, cy0 - 26.0), cy0 - 1.0, cell, win, rng, ox=sx_off, lit=lit)
            # Bold overhanging hammerhead block spanning full lot width w
            _box(m, F, 0, cy0 + head_h / 2, 0, w, head_h, d * 0.94, tone=min(1.34, tone * 1.14))
            _wins(m, F, w, d * 0.94, cy0 + 1.0, top - 1.0, cell, win, rng, lit=lit)
            # Crisp wedge cap leaning in the direction of the cantilever
            wh = min(5.5, w * 0.30)
            _extrude(m, F, 0, top, d * 0.47, [[-w / 2, 0.0], [w / 2, 0.0], [sgn * w / 2, wh]], d * 0.94)
            # 2 bold diagonal knee struts connecting the spine to the underside of the overhang!
            over = w - sw
            drop_s = min(over * 1.15, max(5.0, (cy0 - vis_y0) * 0.72))
            sl = math.hypot(over * 0.82, drop_s)
            ang = math.degrees(math.atan2(drop_s, over * 0.82))
            strut_cx = sx_off + sgn * (sw * 0.5 + over * 0.42)
            for zs in (-sd * 0.34, sd * 0.34):
                _box(m, F, strut_cx, cy0 - drop_s * 0.5, zs, sl, 1.1, 0.95, roll=sgn * ang, tone=1.18)
        else:
            sd = max(3.4, d * rng.uniform(0.36, 0.44))
            sw = max(3.8, w * rng.uniform(0.70, 0.90))
            sz_off = -sgn * (d - sd) * 0.5
            _box(m, F, 0, (y0 + cy0 + 0.5) / 2, sz_off, sw, (cy0 - y0) + 0.5, sd, tone=tone * 0.84)
            _wins(m, F, sw, sd, max(y0 + 4.0, cy0 - 26.0), cy0 - 1.0, cell, win, rng, oz=sz_off, lit=lit)
            _box(m, F, 0, cy0 + head_h / 2, 0, w * 0.94, head_h, d, tone=min(1.34, tone * 1.14))
            _wins(m, F, w * 0.94, d, cy0 + 1.0, top - 1.0, cell, win, rng, lit=lit)
            wh = min(5.5, d * 0.30)
            _extrude(m, F, -w * 0.47, top, 0, [[-d / 2, 0.0], [d / 2, 0.0], [sgn * d / 2, wh]], w * 0.94, extra_yaw=-90.0)
            over = d - sd
            drop_s = min(over * 1.15, max(5.0, (cy0 - vis_y0) * 0.72))
            sl = math.hypot(over * 0.82, drop_s)
            ang = math.degrees(math.atan2(drop_s, over * 0.82))
            strut_cz = sz_off + sgn * (sd * 0.5 + over * 0.42)
            for xs in (-sw * 0.34, sw * 0.34):
                _box(m, F, xs, cy0 - drop_s * 0.5, strut_cz, 0.95, 1.1, sl, pitch=-sgn * ang, tone=1.18)
        return top + wh

    # ---- 5. INVERTED ZIGGURAT (narrow trunk flaring OUTWARD in 2-3 wider tiers + splayed V-struts) ----
    if fam == "inverted_ziggurat":
        # Grounded narrow core trunk rising from y0 up through lower 45% of visible height
        tw0, td0 = max(3.4, w * 0.48), max(3.4, d * 0.48)
        tier1_y = vis_y0 + vis_h * 0.38
        tier2_y = vis_y0 + vis_h * 0.66
        _box(m, F, 0, (y0 + tier1_y + 0.5) / 2, 0, tw0, (tier1_y - y0) + 0.5, td0, tone=tone * 0.74)
        # Middle flared tier (74% of lot)
        tw1, td1 = max(tw0 + 1.4, w * 0.74), max(td0 + 1.4, d * 0.74)
        h1 = max(4.0, tier2_y - tier1_y)
        _box(m, F, 0, tier1_y + h1 / 2, 0, tw1, h1 + 0.4, td1, tone=tone * 0.94)
        _wins(m, F, tw1, td1, tier1_y + 0.6, tier2_y - 0.6, cell, win, rng, lit=lit)
        # Crown widest tier (full lot w x d!)
        h2 = max(5.0, top - tier2_y)
        _box(m, F, 0, tier2_y + h2 / 2, 0, w, h2, d, tone=min(1.34, tone * 1.16))
        _wins(m, F, w, d, tier2_y + 0.8, top - 1.0, cell, win, rng, lit=lit)
        # Splayed V-struts bracing the overhanging middle & top flares directly back into the narrow trunk!
        over_x = (w - tw0) * 0.44
        drop_v = min(max(6.0, vis_h * 0.34), max(6.0, tier2_y - vis_y0))
        sl_x = math.hypot(over_x, drop_v)
        ang_x = math.degrees(math.atan2(drop_v, over_x))
        for side in (-1, 1):
            for zs in (-td0 * 0.36, td0 * 0.36):
                _box(m, F, side * (tw0 * 0.5 + over_x * 0.45), tier2_y - drop_v * 0.5, zs, sl_x, 0.95, 0.95,
                     roll=side * ang_x, tone=1.18)
        over_z = (d - td0) * 0.44
        sl_z = math.hypot(over_z, drop_v)
        ang_z = math.degrees(math.atan2(drop_v, over_z))
        for side in (-1, 1):
            for xs in (-tw0 * 0.36, tw0 * 0.36):
                _box(m, F, xs, tier2_y - drop_v * 0.5, side * (td0 * 0.5 + over_z * 0.45), 0.95, 0.95, sl_z,
                     pitch=-side * ang_z, tone=1.18)
        return top

    # ---- 6. HOLLOW FRAME (monumental ring/portal with a HUGE open sky-void punched through the middle!) ----
    if fam == "hollow_frame":
        # Grounded plinth up to vis_y0 + 18% of visible height, then 2 outer piers + giant open sky hole + thick lintel
        plinth_top = vis_y0 + vis_h * rng.uniform(0.12, 0.22)
        lintel_h = max(4.5, min(9.5, vis_h * rng.uniform(0.20, 0.26)))
        lintel_bot = max(plinth_top + 6.5, top - lintel_h)
        void_h = lintel_bot - plinth_top
        if along_x:
            bd = max(4.0, d * rng.uniform(0.62, 0.85))
            pw = max(2.2, w * rng.uniform(0.22, 0.26))
            _box(m, F, 0, (y0 + plinth_top) / 2, 0, w, plinth_top - y0, bd, tone=tone * 0.82)
            for side in (-1, 1):
                px = side * (w / 2 - pw / 2)
                _box(m, F, px, plinth_top + void_h / 2, 0, pw, void_h + 0.4, bd, tone=tone * 0.94)
            _box(m, F, 0, lintel_bot + lintel_h / 2, 0, w, lintel_h, bd, tone=min(1.34, tone * 1.16))
            _wins(m, F, w, bd, lintel_bot + 0.8, top - 0.8, cell, win, rng, lit=lit)
            wh = min(5.5, w * 0.26)
            _extrude(m, F, 0, top, bd / 2, [[-w / 2, 0.0], [w / 2, 0.0], [sgn * w / 2, wh]], bd)
        else:
            bw = max(4.0, w * rng.uniform(0.62, 0.85))
            pd = max(2.2, d * rng.uniform(0.22, 0.26))
            _box(m, F, 0, (y0 + plinth_top) / 2, 0, bw, plinth_top - y0, d, tone=tone * 0.82)
            for side in (-1, 1):
                pz = side * (d / 2 - pd / 2)
                _box(m, F, 0, plinth_top + void_h / 2, pz, bw, void_h + 0.4, pd, tone=tone * 0.94)
            _box(m, F, 0, lintel_bot + lintel_h / 2, 0, bw, lintel_h, d, tone=min(1.34, tone * 1.16))
            _wins(m, F, bw, d, lintel_bot + 0.8, top - 0.8, cell, win, rng, lit=lit)
            wh = min(5.5, d * 0.26)
            _extrude(m, F, -bw / 2, top, 0, [[-d / 2, 0.0], [d / 2, 0.0], [sgn * d / 2, wh]], bw, extra_yaw=-90.0)
        return top + wh

    # ---- 7. TAPERING OBELISK (3 dramatically narrowing tiers + tall pointed razor needle tip) ----
    if fam == "tapering_obelisk":
        # Grounded base + 3 steeply tapering concentric tiers + sharp pyramid/obelisk spire!
        t1_top = vis_y0 + vis_h * 0.30
        t2_top = vis_y0 + vis_h * 0.62
        t3_top = top - min(14.0, vis_h * 0.24)
        spire_h = max(7.0, top - t3_top + min(8.0, vis_h * 0.16))
        _box(m, F, 0, (y0 + t1_top) / 2, 0, w * 0.94, t1_top - y0, d * 0.94, tone=tone * 0.82)
        _wins(m, F, w * 0.94, d * 0.94, max(y0 + 4.0, t1_top - 22.0), t1_top - 1.0, cell, win, rng, lit=lit)
        w2, d2 = max(3.4, w * 0.66), max(3.4, d * 0.66)
        _box(m, F, 0, (t1_top + t2_top) / 2, 0, w2, (t2_top - t1_top) + 0.4, d2, tone=tone * 0.96)
        _wins(m, F, w2, d2, t1_top + 0.8, t2_top - 0.8, cell, win, rng, lit=lit)
        w3, d3 = max(2.2, w * 0.40), max(2.2, d * 0.40)
        _box(m, F, 0, (t2_top + t3_top) / 2, 0, w3, (t3_top - t2_top) + 0.4, d3, tone=min(1.32, tone * 1.12))
        # Sharp tapered obelisk tip (extrude symmetric triangle along longer axis + central needle fin)
        if along_x:
            _extrude(m, F, 0, t3_top, d3 / 2, [[-w3 / 2, 0.0], [w3 / 2, 0.0], [0.0, spire_h]], d3)
            _box(m, F, 0, t3_top + spire_h * 0.55, 0, 0.65, spire_h * 1.15, max(0.65, d3 * 0.30), tone=1.28)
        else:
            _extrude(m, F, -w3 / 2, t3_top, 0, [[-d3 / 2, 0.0], [d3 / 2, 0.0], [0.0, spire_h]], w3, extra_yaw=-90.0)
            _box(m, F, 0, t3_top + spire_h * 0.55, 0, max(0.65, w3 * 0.30), spire_h * 1.15, 0.65, tone=1.28)
        return t3_top + spire_h

    # ---- 8. TRI-WING (Y-plan: central core + 3 radiating thin wing fins at 0/120/240 deg of staggered heights) ----
    if fam == "tri_wing":
        rad = min(w, d) * 0.48
        core_r = max(1.6, rad * 0.34)
        _cyl(m, F, 0, y0 + h / 2, 0, core_r, h, tone=tone * 0.90)
        wing_thick = max(1.8, rad * 0.34)
        wing_len = max(2.6, rad - core_r * 0.25)
        h_fracs = [1.0, 0.80, 0.62]
        rng.shuffle(h_fracs)
        base_rot = rng.uniform(0.0, 120.0)
        for wi, hf in enumerate(h_fracs):
            ang_d = base_rot + wi * 120.0
            ar = math.radians(ang_d)
            wh_i = max(10.0, (vis_y0 - y0) + vis_h * hf)
            # Wing box extends radially outward from center along local +X rotated by ang_d
            r_mid = core_r * 0.45 + wing_len * 0.5
            lx = math.cos(ar) * r_mid
            lz = -math.sin(ar) * r_mid
            _box(m, F, lx, y0 + wh_i / 2, lz, wing_len, wh_i, wing_thick, extra_yaw=ang_d,
                 tone=min(1.34, tone * (0.86 + wi * 0.14)))
            # Angled tip wedge atop each wing (front face starts at local +wing_thick/2 in rotated frame)
            tip_h = min(5.0, wing_len * 0.75)
            _extrude(m, F, lx + math.sin(ar) * (wing_thick / 2), y0 + wh_i, lz + math.cos(ar) * (wing_thick / 2),
                     [[-wing_len / 2, 0.0], [wing_len / 2, 0.0], [-wing_len / 2, tip_h]],
                     wing_thick, extra_yaw=ang_d)
        return top + 4.0

    # ---- 9. SAWTOOTH BLOCK (broad brutalist block crowned by 3-4 sharp triangular sawtooth roof peaks!) ----
    if fam == "sawtooth_block":
        n_teeth = 4 if max(w, d) >= 13.5 else 3
        tooth_h = min(rng.uniform(5.0, 9.5), max(w, d) * 0.36)
        body_h = max(10.0, h - tooth_h * 0.55)
        _box(m, F, 0, y0 + body_h / 2, 0, w, body_h, d, tone=tone * 0.90)
        _wins(m, F, w, d, max(y0 + 4.0, y0 + body_h - 26.0), y0 + body_h - 1.2, cell, win, rng, lit=lit)
        if along_x:
            tw = w / n_teeth
            for ti in range(n_teeth):
                tx = -w / 2 + (ti + 0.5) * tw
                _extrude(m, F, tx, y0 + body_h, d / 2,
                         [[-tw / 2, 0.0], [tw / 2, 0.0], [sgn * tw / 2, tooth_h]], d)
        else:
            td = d / n_teeth
            for ti in range(n_teeth):
                tz = -d / 2 + (ti + 0.5) * td
                _extrude(m, F, -w / 2, y0 + body_h, tz,
                         [[-td / 2, 0.0], [td / 2, 0.0], [sgn * td / 2, tooth_h]], w, extra_yaw=-90.0)
        return y0 + body_h + tooth_h

    # ---- 10. PODIUM + SLIM OFFSET TOWER (broad flat-cut podium + ultra-slim corner shaft!) ----
    if fam == "podium_offset_tower":
        pod_top = vis_y0 + vis_h * rng.uniform(0.24, 0.38)
        _box(m, F, 0, (y0 + pod_top) / 2, 0, w, pod_top - y0, d, tone=tone * 0.78)
        _box(m, F, 0, pod_top - 0.45, 0, w, 0.9, d, tone=min(1.34, tone * 1.14))
        _wins(m, F, w, d, max(y0 + 4.0, pod_top - 16.0), pod_top - 1.2, cell, win, rng, lit=lit)
        # Tall ultra-slim tower anchored in one corner of the podium!
        tw = max(2.8, w * rng.uniform(0.32, 0.42))
        td = max(2.8, d * rng.uniform(0.34, 0.46))
        sx = sgn * (w / 2 - tw / 2 - 0.3)
        sz = rng.choice([-1, 1]) * (d / 2 - td / 2 - 0.3)
        shaft_top = top + rng.uniform(4.0, 11.0)
        sh_h = max(12.0, shaft_top - pod_top + 1.0)
        _box(m, F, sx, pod_top - 0.5 + sh_h / 2, sz, tw, sh_h, td, tone=min(1.34, tone * 1.16))
        _wins(m, F, tw, td, pod_top + 1.0, shaft_top - 1.2, cell, win, rng, ox=sx, oz=sz, lit=lit)
        wh = min(5.5, max(tw, td) * 0.85)
        _extrude(m, F, sx, shaft_top, sz + td / 2, [[-tw / 2, 0.0], [tw / 2, 0.0], [sgn * tw / 2, wh]], td)
        return shaft_top + wh

    # ---- 11. CANTED DRUM (stepped brutalist cylinder + tall protruding vertical spine fin) ----
    if fam == "canted_drum":
        r1 = min(w, d) * rng.uniform(0.42, 0.48)
        h1 = (vis_y0 - y0) + vis_h * rng.uniform(0.56, 0.70)
        _cyl(m, F, 0, y0 + h1 / 2, 0, r1, h1, tone=tone * 0.88)
        # Slight horizontal collar ring + narrower upper offset drum
        _cyl(m, F, 0, y0 + h1 - 0.4, 0, min(min(w, d) * 0.5, r1 + 0.35), 0.8, tone=min(1.34, tone * 1.14))
        r2 = max(1.8, r1 * rng.uniform(0.66, 0.78))
        h2 = max(6.0, h - h1 + 1.0)
        ox = sgn * (r1 - r2) * 0.55
        _cyl(m, F, ox, y0 + h1 - 0.5 + h2 / 2, 0, r2, h2, tone=min(1.32, tone * 1.08))
        # Tall vertical knife-spine fin slicing vertically along one side of the drum & poking above it!
        fin_top = top + rng.uniform(5.0, 10.0)
        fin_h = fin_top - y0
        _box(m, F, -sgn * (r1 * 0.78), y0 + fin_h / 2, 0, max(1.4, r1 * 0.38), fin_h, max(2.2, r1 * 0.82),
             tone=min(1.36, tone * 1.22))
        return fin_top

    # ---- 12. JENGA STACK (4-5 alternating cantilevered offset horizontal slab boxes, >=55% overlap) ----
    n_tiers = rng.choice([4, 5])
    # Grounded base up to vis_y0 + 18% of vis_h
    base_top = vis_y0 + vis_h * 0.16
    bw0, bd0 = w * 0.78, d * 0.78
    _box(m, F, 0, (y0 + base_top) / 2, 0, bw0, base_top - y0, bd0, tone=tone * 0.78)
    rem_h = max(10.0, top - base_top)
    th = rem_h / n_tiers
    cur_y = base_top
    for ti in range(n_tiers):
        side = sgn if (ti % 2 == 0) else -sgn
        # Alternate dramatic horizontal cantilevers while staying strictly inside (w, d) and >=55% overlapped!
        if along_x:
            tw = max(4.0, w * rng.uniform(0.68, 0.80))
            td = max(3.6, d * rng.uniform(0.66, 0.84))
            ox = side * (w - tw) * 0.48
            oz = (-side if ti % 3 == 0 else side) * (d - td) * 0.25
        else:
            tw = max(3.6, w * rng.uniform(0.66, 0.84))
            td = max(4.0, d * rng.uniform(0.68, 0.80))
            ox = (-side if ti % 3 == 0 else side) * (w - tw) * 0.25
            oz = side * (d - td) * 0.48
        _box(m, F, ox, cur_y + th / 2, oz, tw, th + 0.12, td,
             tone=min(1.34, tone * (0.86 if ti % 2 == 0 else 1.14)))
        _wins(m, F, tw, td, cur_y + 0.5, cur_y + th - 0.5, cell, win, rng, ox=ox, oz=oz, lit=lit)
        cur_y += th
    return cur_y


# ================================================================================================
# CITY-WIDE C_v4 PLANNER (Districts + Anti-Neighbor + Scale Variety + Family Tracking)
# ================================================================================================

class C4Context:
    def __init__(self, seed, lots, rect_clear_fn, landmark_id=None):
        self.seed = seed
        self.rng = random.Random(f"city:{seed}:cand:C_v4_geo")
        xs = [L.cx for L in lots] or [0.0, 480.0]
        zs = [L.cz for L in lots] or [0.0, 480.0]
        x0, x1 = min(xs), max(xs)
        z0, z1 = min(zs), max(zs)
        mx, mz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
        span_x, span_z = max(1.0, x1 - x0), max(1.0, z1 - z0)

        # Seed-permuted 4 spatial districts
        d_order = list(DISTRICT_NAMES)
        self.rng.shuffle(d_order)
        quads = [(-0.24, -0.24), (0.24, -0.24), (-0.24, 0.24), (0.24, 0.24)]
        self.centers = []
        for (qx, qz), dname in zip(quads, d_order):
            cx = mx + (qx + self.rng.uniform(-0.08, 0.08)) * span_x
            cz = mz + (qz + self.rng.uniform(-0.08, 0.08)) * span_z
            self.centers.append((cx, cz, dname))

        self.lot_dialect = {}
        for L in lots:
            best = min(self.centers, key=lambda c_: math.hypot(L.cx - c_[0], L.cz - c_[1]))
            self.lot_dialect[L.id] = best[2]

        # Select 1-2 giant landmark lots per district (spaced >= 72 m, large cleared lots)
        self.landmark_lots = {}  # lot_id -> landmark family
        lm_fams = ["hollow_frame", "split_twin", "cantilever_L", "inverted_ziggurat", "tapering_obelisk", "tri_wing", "canted_drum"]
        self.rng.shuffle(lm_fams)
        chosen_pos = []
        for idx, dname in enumerate(DISTRICT_NAMES):
            pool = [
                L for L in lots
                if L.id != landmark_id
                and L.kind in ("tower", "filler")
                and not getattr(L, "wall_for", None)
                and self.lot_dialect[L.id] == dname
                and min(L.x1 - L.x0, L.z1 - L.z0) >= 10.5
                and rect_clear_fn(L, 7.0)
            ]
            pool.sort(key=lambda L: -(L.x1 - L.x0) * (L.z1 - L.z0))
            picked = 0
            want = 2 if (idx + seed) % 2 == 0 else 1
            for L in pool:
                if picked >= want:
                    break
                if any(math.hypot(L.cx - px, L.cz - pz) < 72.0 for px, pz in chosen_pos):
                    continue
                self.landmark_lots[L.id] = lm_fams[(idx * 2 + picked) % len(lm_fams)]
                chosen_pos.append((L.cx, L.cz))
                picked += 1

        # Spatial tracking of placed families: list of dict(lot_id, family, district, cx, cz, top, w, d, scale_tier)
        self.placed = []
        self.fam_counts = {f: 0 for f in FAMILIES}
        self.dist_fam_counts = {dn: {f: 0 for f in FAMILIES} for dn in DISTRICT_NAMES}

    def dialect_at(self, x, z):
        return min(self.centers, key=lambda c_: math.hypot(x - c_[0], z - c_[1]))[2]

    def pick_tone(self, L):
        return round(self.rng.uniform(0.76, 1.16), 3)

    def pick_window_style(self, L):
        dname = self.lot_dialect.get(L.id, DISTRICT_NAMES[0])
        return self.rng.choice(DISTRICT_WIN[dname])

    def _choose_family(self, x, z, w, d, dname, forced_fam=None):
        if forced_fam is not None:
            return forced_fam
        mn, mx = min(w, d), max(w, d)
        eligible = [f for f in FAMILIES if mn >= FAMILY_MIN_DIMS[f][0] and mx >= FAMILY_MIN_DIMS[f][1]]
        if len(eligible) < 5:
            # Ensure small lots still have 6 distinct silhouette families so neighbors never collide
            for f in ("canted_blade", "tapering_obelisk", "jenga_stack", "stepped_wedge", "canted_drum", "podium_offset_tower"):
                if f not in eligible:
                    eligible.append(f)

        # STRICT ADJACENCY RULE: exclude any family already placed within 42 m (and strictly nearest 4 neighbors!)
        dists = sorted((math.hypot(p["cx"] - x, p["cz"] - z), p["family"]) for p in self.placed)
        near_fams = {f for dist, f in dists if dist < 42.0}
        for _, f in dists[:4]:
            near_fams.add(f)
        avail = [f for f in eligible if f not in near_fams]
        if not avail:
            # Never share with the closest 2 neighbors even on dense lots
            closest2 = {f for _, f in dists[:2]}
            avail = [f for f in eligible if f not in closest2] or eligible
            avail = sorted(avail, key=lambda f: min(
                (dist for dist, pf in dists if pf == f),
                default=1e9
            ), reverse=True)[:3]

        # Weighted choice: district dialect weight balanced by inverse city-wide & district frequency
        # so all 12 families flourish (high Shannon entropy) while districts keep real identity!
        w_map = DISTRICT_WEIGHTS[dname]
        weights = []
        for f in avail:
            dw = w_map[f]
            # Inverse frequency balancing keeps all 12 families richly represented without flattening districts
            bal = 1.0 / (1.0 + 0.16 * self.fam_counts[f] + 0.25 * self.dist_fam_counts[dname][f])
            weights.append(dw * bal)
        tot = sum(weights)
        u = self.rng.uniform(0.0, tot)
        acc = 0.0
        for f, wt in zip(avail, weights):
            acc += wt
            if u <= acc:
                return f
        return avail[-1]

    def build_tower(self, m, x, z, yaw, w, d, y0, base_h, tone, is_tower, is_landmark=False,
                    lot_id=None, is_clear=False, lo_h=0.0):
        dname = self.lot_dialect.get(lot_id, self.dialect_at(x, z))
        r = self.rng
        cell, win = r.choice(DISTRICT_WIN[dname])
        # Preserve exact RNG draw order (so Round 4 shapes stay 100% bit-for-bit identical!) while keeping lit=0.0
        _ = r.uniform(0.10, 0.22)
        lit = 0.0

        # Wide scale variation: Giant (~12%), Medium (~58%), Low (~30%) on cleared lots
        forced_fam = None
        if is_landmark:
            forced_fam = "hollow_frame" if (self.seed % 2 == 0) else "split_twin"
            scale_tier = "giant"
            h_mult = r.uniform(1.55, 1.82)
        elif lot_id is not None and lot_id in self.landmark_lots:
            forced_fam = self.landmark_lots[lot_id]
            scale_tier = "giant"
            h_mult = r.uniform(1.42, 1.72)
        elif is_clear:
            u = r.random()
            if u < 0.09 and is_tower:
                scale_tier = "giant"
                h_mult = r.uniform(1.35, 1.62)
            elif u < 0.38:
                scale_tier = "low"
                h_mult = r.uniform(0.38, 0.72)
            else:
                scale_tier = "medium"
                h_mult = r.uniform(0.84, 1.28)
        else:
            scale_tier = "near_route"
            h_mult = 1.0

        # Near-route lots stay inset 0.4 m per side so they never graze route turns
        if is_clear:
            bw, bd = max(4.2, w * r.uniform(0.84, 0.98)), max(4.2, d * r.uniform(0.84, 0.98))
            above = max(6.0, (y0 + base_h) - lo_h)
            top = lo_h + above * h_mult
            h = max(12.0, top - y0)
        else:
            bw, bd = max(3.6, w - 0.8), max(3.6, d - 0.8)
            h = base_h
            top = y0 + h

        fam = self._choose_family(x, z, bw, bd, dname, forced_fam=forced_fam)

        # Adjust low-scale bias nicely for horizontal families (sawtooth_block, podium_offset_tower, jenga_stack)
        if scale_tier == "low" and fam in ("tapering_obelisk", "split_twin"):
            h = max(h, (lo_h - y0) + 18.0)

        out_top = build_family(fam, m, x, z, yaw, bw, bd, y0, h, tone, r, cell, win, lit=lit, lo_h=lo_h)

        self.fam_counts[fam] += 1
        self.dist_fam_counts[dname][fam] += 1
        self.placed.append({
            "lot_id": lot_id, "family": fam, "district": dname,
            "cx": round(x, 2), "cz": round(z, 2), "top": round(out_top, 2),
            "w": round(bw, 2), "d": round(bd, 2), "scale": scale_tier,
        })
        return out_top

    def dress_face(self, ax, sg, f, a0, a1, fog, foot, top, tone, face_box, lot_id):
        """District-specific routed building facade dressing (<= 0.46 m out -> zero sunk_wall)."""
        dname = self.lot_dialect.get(lot_id, DISTRICT_NAMES[0])
        style = DISTRICT_DRESS[dname]
        span = a1 - a0
        pt = min(top, fog + self.rng.uniform(2.2, 4.0))
        face_box(ax, sg, f, a0 - 0.55, a1 + 0.55, foot, pt, 0.65, tone * 0.72)
        face_box(ax, sg, f, a0 - 0.7, a1 + 0.7, pt - 0.35, pt, 0.85, tone * 0.94)
        if top - pt < 2.0:
            return
        if style == "vertical_blades":
            n = max(2, min(7, int(span / 3.2)))
            for k in range(n + 1):
                u = a0 + 0.45 + (span - 0.9) * k / n
                face_box(ax, sg, f, u - 0.15, u + 0.15, pt, top, 0.45, 1.20)
        elif style == "canted_brows":
            y = pt + FLOOR * 1.5
            while y < top - 0.3:
                face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, y - 0.42, y, 0.44, tone * 1.15)
                y += FLOOR * 2.0
            face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, top - 0.72, top, 0.46, tone * 1.20)
        elif style == "framed_piers":
            face_box(ax, sg, f, a0 + 0.08, a0 + 0.95, pt, top, 0.45, 1.24)
            face_box(ax, sg, f, a1 - 0.95, a1 - 0.08, pt, top, 0.45, 1.24)
            face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, top - 0.80, top, 0.46, 1.24)
        else:
            n = max(2, min(5, int(span / 4.8)))
            pier_top = min(top - 0.8, pt + 6.5)
            if pier_top > pt + 1.5:
                for k in range(n + 1):
                    u = a0 + 0.5 + (span - 1.0) * k / n
                    face_box(ax, sg, f, u - 0.40, u + 0.40, pt, pier_top, 0.44, 0.58)
                face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, pier_top, pier_top + 0.55, 0.46, tone * 1.10)
            face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, top - 0.90, top, 0.46, tone * 1.14)

    def dress_wall_tower_crown(self, m, L, tone):
        """Inset silhouette crown on wall_for towers (>= 1.4 m inset; wall-run face stays 100% flat!)."""
        w, d = L.x1 - L.x0, L.z1 - L.z0
        if w < 5.5 or d < 5.5:
            return
        dname = self.lot_dialect.get(L.id, DISTRICT_NAMES[0])
        F = _Frame(L.cx, L.cz, 0.0)
        top = L.h
        iw, id_ = w - 2.8, d - 2.8
        # Vary wall-tower crown silhouette by district (sawtooth, hollow portal, stepped drum, or wedge fin)
        if dname == "TERRACES_ZIGGURATS" and max(iw, id_) >= 6.0:
            # 3-peak mini sawtooth crown
            if iw >= id_:
                tw = iw / 3.0
                for ti in range(3):
                    _extrude(m, F, -iw / 2 + (ti + 0.5) * tw, top, id_ / 2, [[-tw / 2, 0.0], [tw / 2, 0.0], [tw / 2, 4.2]], id_)
            else:
                td = id_ / 3.0
                for ti in range(3):
                    _extrude(m, F, -iw / 2, top, -id_ / 2 + (ti + 0.5) * td, [[-td / 2, 0.0], [td / 2, 0.0], [td / 2, 4.2]], iw, extra_yaw=-90.0)
        elif dname == "CANTILEVERS_TWINS" and max(iw, id_) >= 5.5:
            # Open rooftop portal frame
            if iw >= id_:
                for s in (-1, 1):
                    _box(m, F, s * iw * 0.34, top + 3.0, 0, iw * 0.26, 6.0, id_ * 0.72, tone=1.18 if s < 0 else 0.78)
                _box(m, F, 0, top + 6.4, 0, iw, 1.4, id_ * 0.78, tone=1.24)
            else:
                for s in (-1, 1):
                    _box(m, F, 0, top + 3.0, s * id_ * 0.34, iw * 0.72, 6.0, id_ * 0.26, tone=1.18 if s < 0 else 0.78)
                _box(m, F, 0, top + 6.4, 0, iw * 0.78, 1.4, id_, tone=1.24)
        elif dname == "DRUMS_WINGS":
            r = min(iw, id_) * 0.44
            _cyl(m, F, 0, top + 2.6, 0, r, 5.2, tone=tone * 0.92)
            _box(m, F, r * 0.65, top + 4.0, 0, 0.9, 8.0, r * 0.85, tone=1.22)
        else:
            wh = min(7.5, max(iw, id_) * 0.56)
            if iw >= id_:
                _extrude(m, F, 0, top, id_ / 2, [[-iw / 2, 0.0], [iw / 2, 0.0], [iw / 2, wh]], id_)
                _box(m, F, iw / 2 - 0.4, top + wh + 2.4, 0, 0.8, 4.8, min(3.2, id_ * 0.5), tone=1.24)
            else:
                _extrude(m, F, -iw / 2, top, 0, [[-id_ / 2, 0.0], [id_ / 2, 0.0], [id_ / 2, wh]], iw, extra_yaw=-90.0)
                _box(m, F, 0, top + wh + 2.4, id_ / 2 - 0.4, min(3.2, iw * 0.5), 4.8, 0.8, tone=1.24)

    def apply_map_style(self, m, lo_h):
        """Shipped midnight concrete & atmosphere (matching city_<seed>_gear decks 1:1) + calibrated
        shadow-only floor lift on shadowed running decks (never white-out, never pitch-black)."""
        m.data["concrete"].update({
            "panels": 1.25, "panel_size": [2.6, 4.8],
            "top_shadow_lift": 0.34, "sheen": 0.0, "rust_streaks": 0.0,
        })
        m.data["atmos"].update({
            "moon_dir": [-36.0, -58.0],
        })
        m.data["backdrop"]["variant"] = "C_v4"

        # Save sidecar family manifest for exact entropy, histogram, adjacency & frustum visibility audits
        out_dir = pathlib.Path(__file__).resolve().parents[2] / "qa/out/neon_buildings/checks"
        out_dir.mkdir(parents=True, exist_ok=True)
        tot = sum(self.fam_counts.values())
        entropy = 0.0
        for cnt in self.fam_counts.values():
            if cnt > 0 and tot > 0:
                p = cnt / tot
                entropy -= p * math.log2(p)
        manifest = {
            "seed": self.seed,
            "total_offroute_buildings": tot,
            "n_families_used": sum(1 for v in self.fam_counts.values() if v > 0),
            "entropy_bits": round(entropy, 4),
            "max_entropy_bits": round(math.log2(len(FAMILIES)), 4),
            "histogram": self.fam_counts,
            "district_centers": [(round(cx, 1), round(cz, 1), dn) for cx, cz, dn in self.centers],
            "district_histograms": self.dist_fam_counts,
            "buildings": self.placed,
        }
        (out_dir / f"r4_families_{self.seed}.json").write_text(json.dumps(manifest, indent=2))
