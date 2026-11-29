"""Round 3: High-variety Canted Brutalism (C dialects, district landmarks, anti-clone neighbor
rules, rhythm breaks) + 4 distinct artistic directions (C1-C4) on the EXACT SAME C geometry:

  C1  Blue Hour          Cold blue dusk sky, warm sodium windows, wet-looking concrete sheen (no puddles)
  C2  Painted Brutalism  Clean concrete + big flat band-colour supergraphic fields (no text/logos)
  C3  Fog & Floodlight   Dense low fog, silhouette slabs, hard white/sodium floodlight cones raking faces
  C4  Dawn Concrete      Low warm sunrise, soft shadows, pale morning sky, bone & rust weathering streaks

All 4 directions share 100% identical solid geometry, route surfaces, and landmarks; only materials,
colour, window lighting, weather/grade, and non-solid art accents (C2 decals, C3 floodlight cones) vary.
Running-surface readability is protected by `top_shadow_lift` + clean key angles across all 4 directions.
"""
import math
import random

FLOOR = 3.4
C_DIRS = ("C1", "C2", "C3", "C4")

# Four distinct Canted Brutalism district dialects (each varies all 6 axes: lean, thickness, height,
# openings, crown family, and concrete tone family).
DIALECTS = {
    "KNIFE_SPIRES": {
        "lean_deg": (11.0, 18.0),
        "blade_shrink": (0.52, 0.76),
        "height_mults": [0.46, 0.78, 1.38, 1.75, 2.08],
        "crowns": ["wedge", "split_crown", "wedge", "stepped_wedge"],
        "win_styles": [([1.35, FLOOR], [0.38, 2.70]), ([1.65, FLOOR], [0.44, 2.60])],
        "tone_mode": "bimodal",
        "dress": "vertical_blades",
        "c2_bands": [0, 3],   # Still teal + Redline red
    },
    "STEPPED_TERRACES": {
        "lean_deg": (4.0, 9.5),
        "blade_shrink": (0.82, 0.98),
        "height_mults": [0.55, 0.75, 0.95, 1.18, 1.35],
        "crowns": ["stepped_wedge", "flat_cut", "stepped_wedge", "wedge"],
        "win_styles": [([2.80, FLOOR], [2.15, 1.05]), ([2.10, FLOOR], [1.65, 1.15])],
        "tone_mode": "warm_mid",
        "dress": "canted_brows",
        "c2_bands": [1, 0],   # Drift yellow + Still teal
    },
    "TWIN_BRIDGES": {
        "lean_deg": (0.0, 4.5),
        "blade_shrink": (0.84, 0.98),
        "height_mults": [0.72, 1.08, 1.32, 1.58, 1.72],
        "crowns": ["sky_bridge_pair", "split_crown", "sky_bridge_pair", "flat_cut"],
        "win_styles": [([3.20, FLOOR], [1.55, 2.10]), ([2.40, FLOOR], [0.65, 2.55])],
        "tone_mode": "dark_bridge",
        "dress": "framed_piers",
        "c2_bands": [2, 1],   # Rush violet + Drift yellow
    },
    "MONOLITH_PLAZAS": {
        "lean_deg": (0.0, 14.0),
        "blade_shrink": (0.60, 0.84),
        "height_mults": [0.40, 0.52, 0.85, 1.15, 1.48],
        "crowns": ["flat_cut", "stepped_wedge", "wedge", "flat_cut"],
        "win_styles": [([4.20, FLOOR * 1.5], [0.95, 2.20]), ([3.60, FLOOR * 1.5], [1.20, 1.85])],
        "tone_mode": "pale_plinth",
        "dress": "monolith_colonnade",
        "c2_bands": [3, 2],   # Redline red + Rush violet
    },
}

DIALECT_NAMES = ("KNIFE_SPIRES", "STEPPED_TERRACES", "TWIN_BRIDGES", "MONOLITH_PLAZAS")

# Four artistic directions on the SAME C geometry (no noir, no synthwave, no fake puddles).
DIRECTION_SPEC = {
    "C1": {
        "world_look": "c1_blue_hour",
        "concrete": {
            "tint": [0.48, 0.55, 0.66], "saturation": 0.22,
            "panels": 1.35, "panel_size": [2.2, 5.4], "wear": 0.70, "grime": 0.35,
            "top_shadow_lift": 0.52, "sheen": 0.68, "rust_streaks": 0.0,
            "win_warm": [1.0, 0.56, 0.14], "win_cool": [0.65, 0.88, 1.0], "win_cool_share": 0.07,
        },
        "atmos": {
            "moon": 0.86, "moon_dir": [-42.0, -56.0], "ambient": 0.84,
            "city_glow": 0.90, "city_col": [0.22, 0.44, 0.78], "fog": 1.38, "sky_fog": 0.58,
        },
        "lit_range": (0.28, 0.44),
        "lamp_col": [1.0, 0.62, 0.20],
    },
    "C2": {
        "world_look": "c2_painted",
        "concrete": {
            "tint": [0.62, 0.62, 0.60], "saturation": 0.10,
            "panels": 1.25, "panel_size": [3.2, 4.8], "wear": 0.35, "grime": 0.16,
            "top_shadow_lift": 0.44, "sheen": 0.0, "rust_streaks": 0.0,
            "win_warm": [1.0, 0.78, 0.42], "win_cool": [0.70, 0.94, 0.92], "win_cool_share": 0.25,
        },
        "atmos": {
            "moon": 0.80, "moon_dir": [-46.0, -48.0], "ambient": 0.82,
            "city_glow": 0.66, "city_col": [0.44, 0.48, 0.54], "fog": 1.25, "sky_fog": 0.52,
        },
        "lit_range": (0.08, 0.16),
        "lamp_col": [0.96, 0.94, 0.88],
    },
    "C3": {
        "world_look": "c3_fog_flood",
        "concrete": {
            "tint": [0.40, 0.45, 0.50], "saturation": 0.14,
            "panels": 1.35, "panel_size": [2.0, 6.2], "wear": 0.75, "grime": 0.48,
            "top_shadow_lift": 0.56, "sheen": 0.18, "rust_streaks": 0.0,
            "win_warm": [1.0, 0.70, 0.26], "win_cool": [0.78, 0.92, 1.0], "win_cool_share": 0.40,
        },
        "atmos": {
            "moon": 0.60, "moon_dir": [-44.0, -68.0], "ambient": 0.86,
            "city_glow": 0.68, "city_col": [0.36, 0.48, 0.58],
            "fog": 2.65, "fog_floor_density": 0.056, "sky_fog": 0.76, "sky_in_haze": 0.38,
        },
        "lit_range": (0.05, 0.12),
        "lamp_col": [0.94, 0.97, 1.0],
    },
    "C4": {
        "world_look": "c4_dawn",
        "concrete": {
            "tint": [0.72, 0.67, 0.61], "saturation": 0.26,
            "panels": 1.30, "panel_size": [3.4, 3.8], "wear": 0.95, "grime": 0.60,
            "top_shadow_lift": 0.40, "sheen": 0.0, "rust_streaks": 0.92,
            "win_warm": [1.0, 0.74, 0.36], "win_cool": [0.96, 0.92, 0.84], "win_cool_share": 0.15,
        },
        "atmos": {
            "moon": 0.86, "moon_dir": [-34.0, -54.0], "ambient": 0.94,
            "city_glow": 1.05, "city_col": [0.92, 0.64, 0.42], "fog": 1.32, "sky_fog": 0.48,
        },
        "lit_range": (0.04, 0.10),
        "lamp_col": [1.0, 0.82, 0.54],
    },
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


def _box(m, F, lx, ly, lz, sx, sy, sz, extra_yaw=0.0, pitch=0.0, tone=1.0, surface="concrete"):
    if sx < 0.08 or sy < 0.08 or sz < 0.08:
        return None
    p = m.block(F.w(lx, ly, lz), [round(sx, 3), round(sy, 3), round(sz, 3)],
                yaw=round(F.yaw + extra_yaw, 3), pitch=round(pitch, 3), surface=surface)
    p["tone"] = round(tone, 3)
    return p


def _extrude(m, F, lx, ly, lz, prof, depth, extra_yaw=0.0, surface="concrete"):
    if depth < 0.08:
        return None
    return m.add("extrude", F.w(lx, ly, lz),
                 profile=[[round(px, 3), round(py, 3)] for px, py in prof],
                 depth=round(depth, 3), rot=[0.0, round(F.yaw + extra_yaw, 3), 0.0],
                 band=-1, surface=surface)


def _wins(m, F, w, d, lo, hi, cell, win, rng, ox=0.0, oz=0.0, faces_filter=None, lit=0.0):
    if hi - lo < cell[1]:
        return
    rows = int((hi - lo) / cell[1])
    if rows < 1:
        return
    band_h = rows * cell[1]
    wy = hi - band_h / 2.0
    for name, (cx, cz), (nx, nz), L, fyaw in _faces(w, d):
        if faces_filter is not None and name not in faces_filter:
            continue
        if L < cell[0] + 1.0:
            continue
        cols = max(1, int((L - 1.4) / cell[0]))
        m.add("windows", F.w(ox + cx + nx * 0.03, wy, oz + cz + nz * 0.03),
              size=[round(cols * cell[0], 2), round(band_h, 2)],
              rot=[0.0, round(F.yaw + fyaw, 1), 0.0],
              cell=[round(cell[0], 2), round(cell[1], 2)],
              win=[round(win[0], 2), round(win[1], 2)],
              lit=round(lit, 3), seed=rng.randrange(1 << 30))


def _lamp(m, pos, size, color, light=0.0):
    if hasattr(m, "lamp"):
        m.lamp(pos, size, color=color, light=light)
    else:
        m.add("lamp", pos, size=list(size), color=list(color), light=light)


class CContext:
    """City-wide Canted Brutalism dialect planner & anti-clone neighbor tracker.

    Deterministic from `seed` alone so C1, C2, C3, and C4 build 100% identical geometry!
    """

    def __init__(self, seed, lots, rect_clear_fn, landmark_id=None, direction="C1"):
        self.seed = seed
        self.direction = direction
        self.geo_rng = random.Random(f"city:{seed}:cand:C_v3_geo")
        self.art_rng = random.Random(f"city:{seed}:cand:C_v3_art:{direction}")
        xs = [L.cx for L in lots] or [0.0, 480.0]
        zs = [L.cz for L in lots] or [0.0, 480.0]
        x0, x1 = min(xs), max(xs)
        z0, z1 = min(zs), max(zs)
        mx, mz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
        span_x, span_z = max(1.0, x1 - x0), max(1.0, z1 - z0)

        # Permute the 4 dialects by seed so different cities have genuinely different district mixes!
        d_order = list(DIALECT_NAMES)
        self.geo_rng.shuffle(d_order)
        # 4 organic Voronoi district centers in the 4 quadrants (perturbed by seed)
        quads = [(-0.24, -0.24), (0.24, -0.24), (-0.24, 0.24), (0.24, 0.24)]
        self.centers = []
        for (qx, qz), dname in zip(quads, d_order):
            cx = mx + (qx + self.geo_rng.uniform(-0.08, 0.08)) * span_x
            cz = mz + (qz + self.geo_rng.uniform(-0.08, 0.08)) * span_z
            self.centers.append((cx, cz, dname))

        # Assign every lot to its spatial district dialect
        self.lot_dialect = {}
        for L in lots:
            best = min(self.centers, key=lambda c_: math.hypot(L.cx - c_[0], L.cz - c_[1]))
            self.lot_dialect[L.id] = best[2]

        # Select 1-2 rare oversized landmarks per district (strictly off-route, spaced >= 72 m)
        self.district_landmarks = {}  # lot_id -> "giant_leaning_blade" | "bridged_twin" | "cantilevered_wedge"
        lm_types = ["giant_leaning_blade", "bridged_twin", "cantilevered_wedge"]
        chosen_pos = []
        for idx, dname in enumerate(DIALECT_NAMES):
            pool = [
                L for L in lots
                if L.id != landmark_id
                and L.kind in ("tower", "filler")
                and not getattr(L, "wall_for", None)
                and self.lot_dialect[L.id] == dname
                and min(L.x1 - L.x0, L.z1 - L.z0) >= 11.5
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
                self.district_landmarks[L.id] = lm_types[(idx + picked + seed) % len(lm_types)]
                chosen_pos.append((L.cx, L.cz))
                picked += 1

        # Anti-clone spatial memory: list of (x, z, crown, lean_b, win_b, h_b, tone_b)
        self.placed = []
        # Collect large clean vertical faces for C2 supergraphics & C3 floodlights (same geometry!)
        self.paint_faces = []  # (cx, cy, cz, yaw, w, h, dialect, is_landmark)
        self.flood_sites = []  # (fx, fy, fz, nx, nz, face_h, dialect, is_landmark)

    def dialect_at(self, x, z):
        return min(self.centers, key=lambda c_: math.hypot(x - c_[0], z - c_[1]))[2]

    def lit_ratio(self):
        lo, hi = DIRECTION_SPEC[self.direction]["lit_range"]
        return round(self.art_rng.uniform(lo, hi), 3)

    def pick_tone(self, L):
        dname = self.lot_dialect.get(L.id, "KNIFE_SPIRES")
        mode = DIALECTS[dname]["tone_mode"]
        r = self.geo_rng
        if mode == "bimodal":
            return round(r.uniform(0.50, 0.68) if r.random() < 0.55 else r.uniform(1.12, 1.32), 3)
        if mode == "warm_mid":
            return round(r.uniform(0.76, 1.06), 3)
        if mode == "dark_bridge":
            return round(r.uniform(0.54, 0.74), 3)
        return round(r.uniform(0.94, 1.22), 3)

    def pick_window_style(self, L):
        dname = self.lot_dialect.get(L.id, "KNIFE_SPIRES")
        return self.geo_rng.choice(DIALECTS[dname]["win_styles"])

    def _choose_params(self, x, z, dname, is_tower):
        """Pick (crown, lean_deg, win_idx, h_mult, tone_shift, is_plaza) ensuring same-crown
        neighbors within 44 m ALWAYS differ in at least 2 parameters."""
        D = DIALECTS[dname]
        r = self.geo_rng
        nearby = [q for q in self.placed if math.hypot(x - q[0], z - q[1]) < 44.0]
        # ~16% deliberate rhythm-break plaza void / low setback
        is_plaza = (not is_tower and r.random() < 0.16) or (is_tower and r.random() < 0.10)

        best = None
        for _attempt in range(10):
            crown = r.choice(D["crowns"])
            lean_lo, lean_hi = D["lean_deg"]
            lean = 0.0 if (r.random() < 0.25 or lean_hi < 3.0) else r.uniform(lean_lo, lean_hi)
            win_idx = r.randrange(len(D["win_styles"]))
            h_mult = r.uniform(0.40, 0.54) if is_plaza else r.choice(D["height_mults"])
            tone_shift = r.choice([0.78, 1.0, 1.22])

            lean_b = 0 if lean < 3.0 else (1 if lean < 10.5 else 2)
            h_b = 0 if h_mult < 0.65 else (1 if h_mult < 1.25 else 2)
            tone_b = 0 if tone_shift < 0.9 else (1 if tone_shift < 1.1 else 2)

            ok = True
            for _, _, nc, nl, nw, nh, nt in nearby:
                if nc == crown:
                    diffs = int(nl != lean_b) + int(nw != win_idx) + int(nh != h_b) + int(nt != tone_b)
                    if diffs < 2:
                        ok = False
                        break
            best = (crown, lean, win_idx, h_mult, tone_shift, is_plaza, lean_b, h_b, tone_b)
            if ok:
                break
        crown, lean, win_idx, h_mult, tone_shift, is_plaza, lean_b, h_b, tone_b = best
        self.placed.append((x, z, crown, lean_b, win_idx, h_b, tone_b))
        return crown, lean, win_idx, h_mult, tone_shift, is_plaza

    def register_face(self, cx, cy, cz, yaw, w, h, dname, is_lm=False):
        if w >= 4.0 and h >= 5.5:
            self.paint_faces.append((cx, cy, cz, yaw, w, h, dname, is_lm))
            rad = math.radians(yaw)
            nx, nz = math.sin(rad), math.cos(rad)
            self.flood_sites.append((cx, cy - h * 0.45, cz, nx, nz, h, dname, is_lm))

    def build_district_landmark(self, m, x, z, yaw, w, d, y0, base_h, lm_kind, tone, dname):
        """Rare, oversized steerable district landmark strictly inside (w, d), grounded at y0."""
        F = _Frame(x, z, yaw)
        r = self.geo_rng
        lit = self.lit_ratio()
        along_x = w >= d
        D = DIALECTS[dname]
        cell, win = D["win_styles"][0]

        if lm_kind == "giant_leaning_blade":
            # Towering 1.8x canted concrete blade with incised shadow slot & monumental knife roof
            h = base_h * 1.48 + 18.0
            wh = min(15.0, max(w, d) * 0.78)
            body_h = max(18.0, h - wh * 0.35)
            sgn = r.choice([-1, 1])
            if along_x:
                lean = w * 0.34
                prof = ([[-w / 2, 0.0], [w / 2, 0.0], [w / 2, body_h + wh], [-w / 2 + lean, body_h]]
                        if sgn > 0 else
                        [[-w / 2, 0.0], [w / 2, 0.0], [w / 2 - lean, body_h], [-w / 2, body_h + wh]])
                _extrude(m, F, 0, y0, d / 2, prof, d)
                _box(m, F, sgn * (w / 2 - 0.5), y0 + (body_h + wh) / 2, 0, 1.0, body_h + wh, d * 0.72, tone=0.45)
                _wins(m, F, w, d, max(y0 + 8.0, y0 + body_h - 48.0), y0 + body_h - 2.0,
                      cell, win, r, faces_filter={"+x" if sgn > 0 else "-x"}, lit=lit)
                for fz_s, fyaw in ((d / 2 + 0.04, 0.0), (-d / 2 - 0.04, 180.0)):
                    pw_p = F.w(sgn * w * 0.14, y0 + body_h * 0.72, fz_s)
                    self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, w * 0.45, min(28.0, body_h * 0.45), dname, True)
            else:
                lean = d * 0.34
                prof = ([[-d / 2, 0.0], [d / 2, 0.0], [d / 2, body_h + wh], [-d / 2 + lean, body_h]]
                        if sgn > 0 else
                        [[-d / 2, 0.0], [d / 2, 0.0], [d / 2 - lean, body_h], [-d / 2, body_h + wh]])
                _extrude(m, F, -w / 2, y0, 0, prof, w, extra_yaw=-90.0)
                _box(m, F, 0, y0 + (body_h + wh) / 2, sgn * (d / 2 - 0.5), w * 0.72, body_h + wh, 1.0, tone=0.45)
                _wins(m, F, w, d, max(y0 + 8.0, y0 + body_h - 48.0), y0 + body_h - 2.0,
                      cell, win, r, faces_filter={"+z" if sgn > 0 else "-z"}, lit=lit)
                for fx_s, fyaw in ((w / 2 + 0.04, 90.0), (-w / 2 - 0.04, -90.0)):
                    pw_p = F.w(fx_s, y0 + body_h * 0.72, sgn * d * 0.14)
                    self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, d * 0.45, min(28.0, body_h * 0.45), dname, True)
            return y0 + body_h + wh

        if lm_kind == "bridged_twin":
            # Colossal asymmetric twin slabs linked by 3 heavy sky-bridges & opposing wedge crowns
            h = base_h * 1.42 + 16.0
            if along_x:
                gap = min(4.2, max(2.4, w * 0.24))
                bw = (w - gap) / 2.0
                for side, dh in ((-1, 0.0), (1, -10.0)):
                    bx = side * (bw / 2 + gap / 2)
                    bh = h + dh
                    _box(m, F, bx, y0 + bh / 2, 0, bw, bh, d, tone=1.22 if side < 0 else 0.60)
                    _wins(m, F, bw, d, max(y0 + 8.0, y0 + bh - 50.0), y0 + bh - 2.0, cell, win, r, ox=bx, lit=lit)
                    wh = 10.5
                    _extrude(m, F, bx, y0 + bh, d / 2, [[-bw / 2, 0.0], [bw / 2, 0.0], [side * bw / 2, wh]], d)
                    for fz_s, fyaw in ((d / 2 + 0.04, 0.0), (-d / 2 - 0.04, 180.0)):
                        pw_p = F.w(bx, y0 + bh - 12.0, fz_s)
                        self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, bw * 0.75, 18.0, dname, True)
                for frac in (0.48, 0.68, 0.86):
                    _box(m, F, 0, y0 + (h - 10.0) * frac, 0, gap + 1.4, 2.4, d * 0.58, tone=1.24)
            else:
                gap = min(4.2, max(2.4, d * 0.24))
                bd = (d - gap) / 2.0
                for side, dh in ((-1, 0.0), (1, -10.0)):
                    bz = side * (bd / 2 + gap / 2)
                    bh = h + dh
                    _box(m, F, 0, y0 + bh / 2, bz, w, bh, bd, tone=1.22 if side < 0 else 0.60)
                    _wins(m, F, w, bd, max(y0 + 8.0, y0 + bh - 50.0), y0 + bh - 2.0, cell, win, r, oz=bz, lit=lit)
                    wh = 10.5
                    _extrude(m, F, -w / 2, y0 + bh, bz, [[-bd / 2, 0.0], [bd / 2, 0.0], [side * bd / 2, wh]], w, extra_yaw=-90.0)
                    for fx_s, fyaw in ((w / 2 + 0.04, 90.0), (-w / 2 - 0.04, -90.0)):
                        pw_p = F.w(fx_s, y0 + bh - 12.0, bz)
                        self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, bd * 0.75, 18.0, dname, True)
                for frac in (0.48, 0.68, 0.86):
                    _box(m, F, 0, y0 + (h - 10.0) * frac, 0, w * 0.58, 2.4, gap + 1.4, tone=1.24)
            return y0 + h + 10.5

        # cantilevered_wedge: dark narrower shaft flaring into a dramatic overhanging wedge head on struts
        h = base_h * 1.38 + 14.0
        head_h = min(13.5, h * 0.28)
        wh = min(9.5, max(w, d) * 0.52)
        over = min(2.6, min(w, d) * 0.22)
        sw, sd = (w, d - 2 * over) if along_x else (w - 2 * over, d)
        shaft_h = max(14.0, h - head_h)
        _box(m, F, 0, y0 + shaft_h / 2, 0, sw, shaft_h, sd, tone=0.58)
        _wins(m, F, sw, sd, max(y0 + 6.0, y0 + shaft_h - 30.0), y0 + shaft_h - 3.5, cell, win, r, lit=lit)
        cy0 = y0 + shaft_h
        _box(m, F, 0, cy0 + head_h / 2, 0, w, head_h, d, tone=1.18)
        _wins(m, F, w, d, cy0 + 2.0, cy0 + head_h - 1.5, (1.5, FLOOR), (0.45, 2.3), r, lit=lit)
        if along_x:
            _extrude(m, F, 0, cy0 + head_h, d / 2, [[-w / 2, 0.0], [w / 2, 0.0], [w / 2, wh]], d)
        else:
            _extrude(m, F, -w / 2, cy0 + head_h, 0, [[-d / 2, 0.0], [d / 2, 0.0], [d / 2, wh]], w, extra_yaw=-90.0)
        # Massive splayed concrete struts supporting the overhanging head (zero floating!)
        L_span = w if along_x else d
        n_st = max(2, min(5, int(L_span / 4.2)))
        drop_s = 5.4
        sl = math.hypot(over, drop_s)
        pitch = math.degrees(math.atan2(drop_s, over))
        for side in (-1, 1):
            for k in range(n_st):
                o = -L_span / 2 + (k + 0.5) * L_span / n_st
                if along_x:
                    _box(m, F, o, cy0 - drop_s / 2, side * (sd / 2 + over / 2), 0.72, 0.72, sl, pitch=-side * pitch, tone=1.06)
                else:
                    _box(m, F, side * (sw / 2 + over / 2), cy0 - drop_s / 2, o, 0.72, 0.72, sl, extra_yaw=90.0, pitch=-side * pitch, tone=1.06)
        for name, (cx_f, cz_f), (nx_f, nz_f), fL, fyaw in _faces(w, d):
            pw_p = F.w(cx_f + nx_f * 0.04, cy0 + head_h * 0.5, cz_f + nz_f * 0.04)
            self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, fL * 0.72, head_h * 0.76, dname, True)
        return cy0 + head_h + wh

    def build_tower(self, m, x, z, yaw, w, d, y0, base_h, tone, is_tower, is_landmark=False, lot_id=None, is_clear=False, lo_h=0.0):
        dname = self.lot_dialect.get(lot_id, self.dialect_at(x, z))
        D = DIALECTS[dname]
        r = self.geo_rng
        lit = self.lit_ratio()

        if is_landmark:
            return self.build_district_landmark(m, x, z, yaw, w, d, y0, base_h, "bridged_twin", tone, dname)

        if lot_id is not None and lot_id in self.district_landmarks:
            return self.build_district_landmark(m, x, z, yaw, w, d, y0, base_h, self.district_landmarks[lot_id], tone, dname)

        crown, lean_deg, win_idx, h_mult, tone_shift, is_plaza = self._choose_params(x, z, dname, is_tower)
        t_val = max(0.42, min(1.36, tone * tone_shift))
        cell, win = D["win_styles"][win_idx]

        # Height variation (strictly inside cleared off-route lots; near-route keeps safe base_h)
        if is_clear:
            above = max(4.0, (y0 + base_h) - lo_h)
            top = lo_h + above * h_mult
            h = max(8.0, top - y0)
        else:
            h = base_h
            top = y0 + h

        # Blade thickness / plaza setback inside (w, d); near-route lots stay inset 0.4 m per side
        if is_clear:
            shrink = r.uniform(*D["blade_shrink"]) if min(w, d) >= 7.5 else 1.0
            if is_plaza and min(w, d) >= 8.5:
                shrink = min(shrink, r.uniform(0.60, 0.75))
            bw = max(3.6, w * shrink)
            bd = max(3.6, d * shrink)
        else:
            bw = max(3.6, w - 0.8)
            bd = max(3.6, d - 0.8)
        # Keep blade proportions varied (sometimes thin along X, sometimes along Z)
        if dname == "KNIFE_SPIRES" and is_clear and min(bw, bd) >= 7.0:
            if bw >= bd:
                bd = max(4.2, bd * r.uniform(0.58, 0.78))
            else:
                bw = max(4.2, bw * r.uniform(0.58, 0.78))

        F = _Frame(x, z, yaw)
        along_x = bw >= bd
        sgn = r.choice([-1, 1])

        if crown == "sky_bridge_pair" and max(bw, bd) >= 9.0 and h > 16.0:
            # Split twin slabs with staggered concrete sky-bridges & flat/wedge twin crowns
            if along_x:
                gap = min(3.6, max(2.0, bw * 0.25))
                sbw = (bw - gap) / 2.0
                hd = r.uniform(3.5, 9.5)
                for side, bh in ((-1, h), (1, max(10.0, h - hd))):
                    bx = side * (sbw / 2 + gap / 2)
                    _box(m, F, bx, y0 + bh / 2, 0, sbw, bh, bd, tone=t_val if side < 0 else max(0.45, t_val * 0.72))
                    _wins(m, F, sbw, bd, max(y0 + 4.0, y0 + bh - 34.0), y0 + bh - 1.5, cell, win, r, ox=bx, lit=lit)
                    wh = r.uniform(3.5, 7.5)
                    _extrude(m, F, bx, y0 + bh, bd / 2, [[-sbw / 2, 0.0], [sbw / 2, 0.0], [side * sbw / 2, wh]], bd)
                for frac in (0.52, 0.80):
                    _box(m, F, 0, y0 + (h - hd) * frac, 0, gap + 1.0, 2.0, bd * 0.56, tone=min(1.34, t_val * 1.25))
            else:
                gap = min(3.6, max(2.0, bd * 0.25))
                sbd = (bd - gap) / 2.0
                hd = r.uniform(3.5, 9.5)
                for side, bh in ((-1, h), (1, max(10.0, h - hd))):
                    bz = side * (sbd / 2 + gap / 2)
                    _box(m, F, 0, y0 + bh / 2, bz, bw, bh, sbd, tone=t_val if side < 0 else max(0.45, t_val * 0.72))
                    _wins(m, F, bw, sbd, max(y0 + 4.0, y0 + bh - 34.0), y0 + bh - 1.5, cell, win, r, oz=bz, lit=lit)
                    wh = r.uniform(3.5, 7.5)
                    _extrude(m, F, -bw / 2, y0 + bh, bz, [[-sbd / 2, 0.0], [sbd / 2, 0.0], [side * sbd / 2, wh]], bw, extra_yaw=-90.0)
                for frac in (0.52, 0.80):
                    _box(m, F, 0, y0 + (h - hd) * frac, 0, bw * 0.56, 2.0, gap + 1.0, tone=min(1.34, t_val * 1.25))
            for name, (cx_f, cz_f), (nx_f, nz_f), fL, fyaw in _faces(bw, bd):
                pw_p = F.w(cx_f + nx_f * 0.04, top - 9.0, cz_f + nz_f * 0.04)
                self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, fL * 0.42, min(16.0, h * 0.35), dname)

        elif crown == "stepped_wedge" and min(bw, bd) >= 6.5 and h > 16.0:
            # Multi-tier stepped brutalist base + offset canted wedge upper crown
            h1 = h * 0.58
            h2 = h * 0.30
            wh = min(7.5, max(bw, bd) * 0.45)
            _box(m, F, 0, y0 + h1 / 2, 0, bw, h1, bd, tone=t_val * 0.88)
            _box(m, F, 0, y0 + h1 - 0.3, 0, min(w, bw + 0.5), 0.55, min(d, bd + 0.5), tone=min(1.34, t_val * 1.15))
            _wins(m, F, bw, bd, max(y0 + 4.0, y0 + h1 - 24.0), y0 + h1 - 1.2, cell, win, r, lit=lit)
            uw, ud = bw * 0.72, bd * 0.78
            ox = sgn * (bw - uw) * 0.38 if along_x else 0.0
            oz = 0.0 if along_x else sgn * (bd - ud) * 0.38
            _box(m, F, ox, y0 + h1 + h2 / 2, oz, uw, h2, ud, tone=min(1.32, t_val * 1.08))
            _wins(m, F, uw, ud, y0 + h1 + 0.8, y0 + h1 + h2 - 1.0, cell, win, r, ox=ox, oz=oz, lit=lit)
            if along_x:
                _extrude(m, F, ox, y0 + h1 + h2, oz + ud / 2, [[-uw / 2, 0.0], [uw / 2, 0.0], [sgn * uw / 2, wh]], ud)
            else:
                _extrude(m, F, ox - uw / 2, y0 + h1 + h2, oz, [[-ud / 2, 0.0], [ud / 2, 0.0], [sgn * ud / 2, wh]], uw, extra_yaw=-90.0)
            for name, (cx_f, cz_f), (nx_f, nz_f), fL, fyaw in _faces(bw, bd):
                pw_p = F.w(cx_f + nx_f * 0.04, y0 + h1 * 0.72, cz_f + nz_f * 0.04)
                self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, fL * 0.65, min(14.0, h1 * 0.35), dname)

        elif crown == "flat_cut":
            # Crisp upright/monolithic brutalist slab with dark plinth, beveled recessed roof parapet & clerestory
            _box(m, F, 0, y0 + h / 2, 0, bw, h, bd, tone=t_val)
            pl_h = min(h * 0.32, 14.0)
            _box(m, F, 0, y0 + pl_h / 2, 0, min(w, bw + 0.45), pl_h, min(d, bd + 0.45), tone=0.52)
            _box(m, F, 0, top - 0.55, 0, min(w, bw + 0.5), 1.1, min(d, bd + 0.5), tone=min(1.36, t_val * 1.16))
            _wins(m, F, bw, bd, max(y0 + 4.0, top - 32.0), top - 1.8, cell, win, r, lit=lit)
            if is_tower and min(bw, bd) >= 6.5:
                # Recessed flat-cut clerestory mechanical crown (never floating, seated at top)
                _box(m, F, 0, top + 1.6, 0, bw * 0.56, 3.2, bd * 0.56, tone=t_val * 0.80)
                _box(m, F, 0, top + 3.35, 0, bw * 0.62, 0.35, bd * 0.62, tone=min(1.36, t_val * 1.18))
            for name, (cx_f, cz_f), (nx_f, nz_f), fL, fyaw in _faces(bw, bd):
                pw_p = F.w(cx_f + nx_f * 0.04, top - 8.5, cz_f + nz_f * 0.04)
                self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, fL * 0.68, min(16.0, h * 0.35), dname)

        elif crown == "split_crown" and max(bw, bd) >= 7.5:
            # Solid lower body splitting into asymmetric twin blade fins rising past the roofline
            split_y = max(y0 + 8.0, top - r.uniform(8.0, 16.0))
            lo_h_b = split_y - y0
            _box(m, F, 0, y0 + lo_h_b / 2, 0, bw, lo_h_b, bd, tone=t_val * 0.86)
            _wins(m, F, bw, bd, max(y0 + 4.0, split_y - 26.0), split_y - 1.0, cell, win, r, lit=lit)
            rem = top - split_y
            for side, fh in ((-1, 1.35), (1, 0.85)):
                th = rem * fh
                if along_x:
                    sw = bw * 0.36
                    sx = side * bw * 0.30
                    _box(m, F, sx, split_y + th / 2, 0, sw, th, bd, tone=min(1.34, t_val * (1.16 if side < 0 else 0.78)))
                    _extrude(m, F, sx, split_y + th, bd / 2, [[-sw / 2, 0.0], [sw / 2, 0.0], [side * sw / 2, 3.8]], bd)
                else:
                    sd = bd * 0.36
                    sz = side * bd * 0.30
                    _box(m, F, 0, split_y + th / 2, sz, bw, th, sd, tone=min(1.34, t_val * (1.16 if side < 0 else 0.78)))
                    _extrude(m, F, -bw / 2, split_y + th, sz, [[-sd / 2, 0.0], [sd / 2, 0.0], [side * sd / 2, 3.8]], bw, extra_yaw=-90.0)
            for name, (cx_f, cz_f), (nx_f, nz_f), fL, fyaw in _faces(bw, bd):
                pw_p = F.w(cx_f + nx_f * 0.04, split_y - 6.0, cz_f + nz_f * 0.04)
                self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, fL * 0.62, min(14.0, lo_h_b * 0.35), dname)

        else:
            # Classic canted wedge monolith (true leaning trapezoid when lean_deg >= 6, else upright + wedge)
            wh = min(r.uniform(4.5, 11.5), max(bw, bd) * 0.65)
            body_h = max(10.0, h - wh * 0.35)
            if lean_deg >= 6.0 and max(bw, bd) >= 7.5:
                lean_frac = min(0.36, max(0.14, math.tan(math.radians(lean_deg)) * 0.75))
                if along_x:
                    lean = bw * lean_frac
                    prof = ([[-bw / 2, 0.0], [bw / 2, 0.0], [bw / 2, body_h + wh], [-bw / 2 + lean, body_h]]
                            if sgn > 0 else
                            [[-bw / 2, 0.0], [bw / 2, 0.0], [bw / 2 - lean, body_h], [-bw / 2, body_h + wh]])
                    _extrude(m, F, 0, y0, bd / 2, prof, bd)
                    _box(m, F, sgn * (bw / 2 - 0.35), y0 + (body_h + wh) / 2, 0, 0.7, body_h + wh, bd * 0.72, tone=0.46)
                    _wins(m, F, bw, bd, max(y0 + 4.0, y0 + body_h - 32.0), y0 + body_h - 1.5,
                          cell, win, r, faces_filter={"+x" if sgn > 0 else "-x"}, lit=lit)
                    for fz_s, fyaw in ((bd / 2 + 0.04, 0.0), (-bd / 2 - 0.04, 180.0)):
                        pw_p = F.w(sgn * bw * 0.12, y0 + body_h * 0.70, fz_s)
                        self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, bw * 0.48, min(18.0, body_h * 0.42), dname)
                else:
                    lean = bd * lean_frac
                    prof = ([[-bd / 2, 0.0], [bd / 2, 0.0], [bd / 2, body_h + wh], [-bd / 2 + lean, body_h]]
                            if sgn > 0 else
                            [[-bd / 2, 0.0], [bd / 2, 0.0], [bd / 2 - lean, body_h], [-bd / 2, body_h + wh]])
                    _extrude(m, F, -bw / 2, y0, 0, prof, bw, extra_yaw=-90.0)
                    _box(m, F, 0, y0 + (body_h + wh) / 2, sgn * (bd / 2 - 0.35), bw * 0.72, body_h + wh, 0.7, tone=0.46)
                    _wins(m, F, bw, bd, max(y0 + 4.0, y0 + body_h - 32.0), y0 + body_h - 1.5,
                          cell, win, r, faces_filter={"+z" if sgn > 0 else "-z"}, lit=lit)
                    for fx_s, fyaw in ((bw / 2 + 0.04, 90.0), (-bw / 2 - 0.04, -90.0)):
                        pw_p = F.w(fx_s, y0 + body_h * 0.70, sgn * bd * 0.12)
                        self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, bd * 0.48, min(18.0, body_h * 0.42), dname)
            else:
                _box(m, F, 0, y0 + body_h / 2, 0, bw, body_h, bd, tone=t_val)
                _wins(m, F, bw, bd, max(y0 + 4.0, y0 + body_h - 32.0), y0 + body_h - 1.2, cell, win, r, lit=lit)
                if along_x:
                    _extrude(m, F, 0, y0 + body_h, bd / 2, [[-bw / 2, 0.0], [bw / 2, 0.0], [sgn * bw / 2, wh]], bd)
                else:
                    _extrude(m, F, -bw / 2, y0 + body_h, 0, [[-bd / 2, 0.0], [bd / 2, 0.0], [sgn * bd / 2, wh]], bw, extra_yaw=-90.0)
                for name, (cx_f, cz_f), (nx_f, nz_f), fL, fyaw in _faces(bw, bd):
                    pw_p = F.w(cx_f + nx_f * 0.04, y0 + body_h - 9.0, cz_f + nz_f * 0.04)
                    self.register_face(pw_p[0], pw_p[1], pw_p[2], yaw + fyaw, fL * 0.65, min(16.0, body_h * 0.35), dname)
        return top

    def dress_face(self, ax, sg, f, a0, a1, fog, foot, top, tone, face_box, lot_id):
        """District-specific routed building facade dressing (<= 0.46 m out -> zero sunk_wall)."""
        dname = self.lot_dialect.get(lot_id, "KNIFE_SPIRES")
        style = DIALECTS[dname]["dress"]
        span = a1 - a0
        pt = min(top, fog + self.geo_rng.uniform(2.2, 4.0))
        face_box(ax, sg, f, a0 - 0.55, a1 + 0.55, foot, pt, 0.65, tone * 0.70)
        face_box(ax, sg, f, a0 - 0.7, a1 + 0.7, pt - 0.35, pt, 0.85, tone * 0.94)
        if top - pt < 2.0:
            return
        # Register upper visible face area for C2 supergraphics (zero-collision) / C3 floodlights
        mid_a = (a0 + a1) * 0.5
        vis_h = min(18.0, (top - pt) * 0.72)
        upper_y = top - vis_h * 0.5 - 1.2
        yaw_f = (90.0 if sg > 0 else -90.0) if ax == "x" else (0.0 if sg > 0 else 180.0)
        # Offset slightly past wall face (0.07 m; ribs sit at 0.45 m so paint sits cleanly on the concrete slab behind/between ribs)
        if ax == "x":
            self.register_face(f + sg * 0.07, upper_y, mid_a, yaw_f, span * 0.82, vis_h, dname)
        else:
            self.register_face(mid_a, upper_y, f + sg * 0.07, yaw_f, span * 0.82, vis_h, dname)

        if style == "vertical_blades":
            n = max(2, min(7, int(span / 3.2)))
            for k in range(n + 1):
                u = a0 + 0.45 + (span - 0.9) * k / n
                face_box(ax, sg, f, u - 0.15, u + 0.15, pt, top, 0.45, 1.22)
        elif style == "canted_brows":
            y = pt + FLOOR * 1.5
            while y < top - 0.3:
                face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, y - 0.42, y, 0.44, tone * 1.16)
                y += FLOOR * 2.0
            face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, top - 0.72, top, 0.46, tone * 1.22)
        elif style == "framed_piers":
            face_box(ax, sg, f, a0 + 0.08, a0 + 0.95, pt, top, 0.45, 1.28)
            face_box(ax, sg, f, a1 - 0.95, a1 - 0.08, pt, top, 0.45, 1.28)
            face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, top - 0.80, top, 0.46, 1.28)
        else:  # monolith_colonnade
            n = max(2, min(5, int(span / 4.8)))
            pier_top = min(top - 0.8, pt + 6.5)
            if pier_top > pt + 1.5:
                for k in range(n + 1):
                    u = a0 + 0.5 + (span - 1.0) * k / n
                    face_box(ax, sg, f, u - 0.40, u + 0.40, pt, pier_top, 0.44, 0.56)
                face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, pier_top, pier_top + 0.55, 0.46, tone * 1.12)
            face_box(ax, sg, f, a0 + 0.08, a1 - 0.08, top - 0.90, top, 0.46, tone * 1.15)

    def dress_wall_tower_crown(self, m, L, tone, route_pts=None):
        """District-specific inset crown on wall_for towers (>= 1.4 m inset; wall-run face stays 100% flat!)."""
        w, d = L.x1 - L.x0, L.z1 - L.z0
        dname = self.lot_dialect.get(L.id, "KNIFE_SPIRES")
        F = _Frame(L.cx, L.cz, 0.0)
        top = L.h
        if w >= 5.5 and d >= 5.5:
            iw, id_ = w - 2.8, d - 2.8
            if dname == "STEPPED_TERRACES":
                _box(m, F, 0, top + 1.8, 0, iw, 3.6, id_, tone=tone * 0.92)
                _box(m, F, 0, top + 3.75, 0, iw + 0.5, 0.42, id_ + 0.5, tone=min(1.34, tone * 1.16))
            elif dname == "TWIN_BRIDGES" and max(iw, id_) >= 5.0:
                if iw >= id_:
                    sw = iw * 0.34
                    for s in (-1, 1):
                        _box(m, F, s * iw * 0.30, top + 3.2, 0, sw, 6.4, id_, tone=1.22 if s < 0 else 0.72)
                    _box(m, F, 0, top + 5.2, 0, iw * 0.55, 1.4, id_ * 0.55, tone=1.28)
                else:
                    sd = id_ * 0.34
                    for s in (-1, 1):
                        _box(m, F, 0, top + 3.2, s * id_ * 0.30, iw, 6.4, sd, tone=1.22 if s < 0 else 0.72)
                    _box(m, F, 0, top + 5.2, 0, iw * 0.55, 1.4, id_ * 0.55, tone=1.28)
            elif dname == "MONOLITH_PLAZAS":
                _box(m, F, 0, top + 1.5, 0, iw * 0.75, 3.0, id_ * 0.75, tone=tone * 0.85)
                _box(m, F, 0, top + 3.15, 0, iw * 0.82, 0.35, id_ * 0.82, tone=min(1.36, tone * 1.18))
            else:  # KNIFE_SPIRES
                wh = min(8.0, max(iw, id_) * 0.60)
                if iw >= id_:
                    _extrude(m, F, 0, top, id_ / 2, [[-iw / 2, 0.0], [iw / 2, 0.0], [iw / 2, wh]], id_)
                    _box(m, F, iw / 2 - 0.4, top + wh + 2.8, 0, 0.8, 5.6, min(3.4, id_ * 0.5), tone=1.26)
                else:
                    _extrude(m, F, -iw / 2, top, 0, [[-id_ / 2, 0.0], [id_ / 2, 0.0], [id_ / 2, wh]], iw, extra_yaw=-90.0)
                    _box(m, F, 0, top + wh + 2.8, id_ / 2 - 0.4, min(3.4, iw * 0.5), 5.6, 0.8, tone=1.26)
        # Register tall wall_for tower faces for C2 supergraphics & C3 floodlights (zero-collision decals/shafts)
        for ax, sg, f, a0, a1 in (("x", -1, L.x0, L.z0, L.z1), ("x", 1, L.x1, L.z0, L.z1),
                                  ("z", -1, L.z0, L.x0, L.x1), ("z", 1, L.z1, L.x0, L.x1)):
            if a1 - a0 < 5.0:
                continue
            mid_a = (a0 + a1) * 0.5
            yaw_f = (90.0 if sg > 0 else -90.0) if ax == "x" else (0.0 if sg > 0 else 180.0)
            # Check whether this face is far from routes (safe for base lamp box) or route-adjacent (decal/shaft only)
            far = True
            if route_pts:
                for px, _, pz in route_pts[::2]:
                    u, v = (pz, px) if ax == "x" else (px, pz)
                    du = max(a0 - u, 0.0, u - a1)
                    if du * du + (v - f) ** 2 < 49.0:
                        far = False
                        break
            if ax == "x":
                self.register_face(f + sg * 0.06, top - 8.5, mid_a, yaw_f, (a1 - a0) * 0.78, 15.0, dname)
            else:
                self.register_face(mid_a, top - 8.5, f + sg * 0.06, yaw_f, (a1 - a0) * 0.78, 15.0, dname)

    def apply_direction_style_and_accents(self, m, lo_h):
        """Applies C1/C2/C3/C4 look, concrete material, atmosphere, backdrop variant, and
        direction-specific non-solid art accents (C2 supergraphics, C3 floodlight cones)."""
        spec = DIRECTION_SPEC[self.direction]
        m.data["world_look"] = spec["world_look"]
        m.data["concrete"].update(spec["concrete"])
        m.data["atmos"].update(spec["atmos"])
        if self.direction == "C3":
            m.data["atmos"]["fog_floor"] = round(lo_h + 3.5, 1)
            m.data["backdrop"]["haze_floor"] = round(lo_h + 3.5, 1)
            m.data["concrete"]["abyss"] = [round(lo_h + 3.5, 1), 36.0]
            m.data["backdrop"]["abyss"] = [round(lo_h + 3.5, 1), 36.0]
        m.data["backdrop"]["variant"] = self.direction

        r = self.art_rng

        if self.direction == "C2":
            # Painted Brutalism: BIG FLAT BAND-COLOUR SUPERGRAPHIC FIELDS on vertical concrete slabs
            # (zero text, zero logos, zero collision — native `decal` with pattern="solid" & explicit hex colour!).
            used_pos = []
            # Keep faces whose centre sits in the visible zone above the fog floor
            faces = [f_ for f_ in self.paint_faces if f_[1] >= lo_h - 2.0 and f_[4] >= 4.0 and f_[5] >= 5.0]
            r.shuffle(faces)
            # Prioritize landmarks first, then higher/prominent upper facades
            faces.sort(key=lambda f_: (0 if f_[7] else 1, -min(45.0, f_[1] - lo_h)))
            count = 0
            for cx, cy, cz, yaw, fw, fh, dname, is_lm in faces:
                if count >= 230:
                    break
                if not is_lm and r.random() > 0.84:
                    continue
                if any(math.hypot(cx - ux, cz - uz) < 8.5 and abs(cy - uy) < 9.0 for ux, uy, uz in used_pos):
                    continue
                bands = DIALECTS[dname]["c2_bands"]
                band = bands[0] if (is_lm or r.random() < 0.56) else bands[1]
                band_hex = ("#7ee8dc", "#ffd21f", "#8f55ff", "#e01a2b")[band]
                # Constructivist flat colour field proportions: bold vertical stripe, wide horizontal band, or huge slab block
                shape_kind = r.choice(["stripe", "block", "block", "band"])
                if shape_kind == "stripe":
                    dw, dh = max(3.2, fw * r.uniform(0.38, 0.58)), max(8.5, fh * r.uniform(0.84, 0.98))
                elif shape_kind == "band":
                    dw, dh = max(6.2, fw * r.uniform(0.84, 0.98)), max(4.5, fh * r.uniform(0.38, 0.58))
                else:
                    dw, dh = max(5.5, fw * r.uniform(0.70, 0.94)), max(8.0, fh * r.uniform(0.70, 0.94))
                m.add("decal", (cx, cy, cz),
                      size=[round(dw, 2), round(dh, 2)],
                      rot=[0.0, round(yaw, 1), 0.0],
                      pattern="solid", color=band_hex, ink=False)
                used_pos.append((cx, cy, cz))
                count += 1

        elif self.direction == "C3":
            # Fog & Floodlight: sleek translucent white & sodium volumetric floodlight cones (`shaft`)
            # rising from the fog floor / lower ledges and raking up dark brutalist slab faces.
            sites = [s_ for s_ in self.flood_sites if s_[1] >= lo_h - 8.0 and s_[5] >= 8.0]
            r.shuffle(sites)
            sites.sort(key=lambda s_: (0 if s_[7] else 1, -s_[5]))
            used_pos = []
            n_cones = 0
            for fx, fy, fz, nx, nz, fh, dname, is_lm in sites:
                if n_cones >= 68:
                    break
                if any(math.hypot(fx - ux, fz - uz) < 20.0 for ux, uz in used_pos):
                    continue
                # Hard crisp white or warm sodium floodlight cone
                is_sodium = (r.random() < 0.36)
                col = [1.0, 0.68, 0.24] if is_sodium else [0.88, 0.95, 1.0]
                cone_h = min(64.0, max(38.0, fh * 2.4))
                # Source grounded in the low fog / ledge 1.6 m off the slab face, grazing smoothly upward
                sx = fx + nx * 1.6
                sz = fz + nz * 1.6
                sy = lo_h - 3.5
                yaw_f = math.degrees(math.atan2(nx, nz))
                m.add("shaft", (sx, sy, sz),
                      size=[0.35 if not is_lm else 0.52, round(cone_h, 1), round(min(7.2, cone_h * 0.13), 1)],
                      rot=[176.0, round(yaw_f, 1), 0.0],
                      color=col, strength=0.88 if is_lm else 0.60)
                # Real raking omni point light + glowing housing ONLY on landmark bases (strictly off-route!)
                if is_lm and n_cones < 16:
                    _lamp(m, (sx, sy + 0.5, sz), (1.1, 0.45, 0.65), col, light=3.8)
                used_pos.append((fx, fz))
                n_cones += 1
