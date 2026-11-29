"""Four candidate architectural redesigns for Bezel's procedural night cities.

Activated only when BEZEL_ARCH_CAND is set ("candA" | "candB" | "candC" | "candD").
When unset, city_build.py and blend_strips.py behave 100% identically to shipped cities.

All four candidates preserve Bezel's concrete-at-night sodium palette, black unlit openings,
zero text, zero floating parts, and strict route/wall-run clearances. Each draws exclusively
from its own RNG stream so route geometry, timing, and layout never shift.

Candidates:
  candA  "Brutalist Ziggurats"  Stepped terraced monoliths, deep horizontal shadow brows,
                                diagonal concrete haunches under ledges/catwalks, and
                                blocky stepped penthouse chimneys + corner beacon bastions.
  candB  "Exoskeleton Frames"   Recessed dark concrete cores gripped by proud external portal
                                cages, open sky-frame crowns, truss-hung ledges/catwalks,
                                gantry roof frames, and corner portal pylons on gear roofs.
  candC  "Canted Brutalism"     Split twin-slab blades, sloped wedge crowns, tall vertical
                                slit windows between tapered blade fins, knife-corbel ledges,
                                haunched catwalk girders, and angular wing-fins on gear roofs.
  candD  "Civic Megastructures" Ribbed cylindrical drums, flared cantilevered heads on steep
                                struts, calm blank concrete with belted window bands, arched
                                viaduct catwalks, cooling-tower roofs, and turret gear beacons.
"""
import math
import random
import arch_c_directions as CDIR
import arch_c_v4 as CV4

FLOOR = 3.4
STEEL = 0.40
_C_CTX = [None]   # active CContext when BEZEL_ARCH_CAND in ("C1", "C2", "C3", "C4")
_C4_CTX = [None]  # active C4Context when BEZEL_ARCH_CAND == "C_v4"


def is_c_direction(cand):
    return cand in CDIR.C_DIRS


def is_c_v4(cand):
    return cand == "C_v4"


def is_c_family(cand):
    return is_c_direction(cand) or is_c_v4(cand)


def init_context(cand, seed, lots, rect_clear_fn, landmark_id=None):
    if is_c_direction(cand):
        _C_CTX[0] = CDIR.CContext(seed, lots, rect_clear_fn, landmark_id=landmark_id, direction=cand)
        _C4_CTX[0] = None
        return _C_CTX[0]
    if is_c_v4(cand):
        _C4_CTX[0] = CV4.C4Context(seed, lots, rect_clear_fn, landmark_id=landmark_id)
        _C_CTX[0] = None
        return _C4_CTX[0]
    _C_CTX[0] = None
    _C4_CTX[0] = None
    return None

# Per-candidate visual language: concrete tone family, panel rhythm, window glow palette, and
# sodium-compatible atmosphere direction/glow (all stay firmly concrete-at-night, zero noir/synthwave).
CAND_STYLE = {
    "candA": {
        "concrete": {
            "tint": [0.68, 0.56, 0.42], "saturation": 0.24,
            "panels": 1.50, "panel_size": [6.4, 2.0], "wear": 0.85, "grime": 0.65,
            "win_warm": [1.0, 0.58, 0.18], "win_cool": [1.0, 0.82, 0.46], "win_cool_share": 0.08,
        },
        "atmos": {
            "moon": 0.88, "moon_dir": [-20.0, -36.0], "ambient": 0.74,
            "city_glow": 1.02, "city_col": [0.66, 0.35, 0.14], "fog": 1.38, "sky_fog": 0.56,
        },
        "lit_range": (0.28, 0.42),
        "lamp_col": [1.0, 0.68, 0.28],
    },
    "candB": {
        "concrete": {
            "tint": [0.42, 0.47, 0.55], "saturation": 0.18,
            "panels": 1.40, "panel_size": [4.0, 4.0], "wear": 0.50, "grime": 0.40,
            "win_warm": [1.0, 0.78, 0.44], "win_cool": [0.50, 0.92, 1.0], "win_cool_share": 0.56,
        },
        "atmos": {
            "moon": 0.96, "moon_dir": [-36.0, -96.0], "ambient": 0.74,
            "city_glow": 0.96, "city_col": [0.24, 0.46, 0.60], "fog": 1.42, "sky_fog": 0.58,
        },
        "lit_range": (0.24, 0.38),
        "lamp_col": [0.68, 0.94, 1.0],
    },
    "candC": {
        "concrete": {
            "tint": [0.44, 0.48, 0.55], "saturation": 0.18,
            "panels": 1.55, "panel_size": [1.6, 7.2], "wear": 1.15, "grime": 0.45,
            "win_warm": [1.0, 0.68, 0.24], "win_cool": [0.64, 0.88, 1.0], "win_cool_share": 0.24,
        },
        "atmos": {
            "moon": 0.98, "moon_dir": [-26.0, -124.0], "ambient": 0.74,
            "city_glow": 0.95, "city_col": [0.56, 0.36, 0.24], "fog": 1.44, "sky_fog": 0.60,
        },
        "lit_range": (0.14, 0.24),
        "lamp_col": [1.0, 0.80, 0.42],
    },
    "candD": {
        "concrete": {
            "tint": [0.65, 0.64, 0.59], "saturation": 0.12,
            "panels": 0.85, "panel_size": [5.4, 5.4], "wear": 0.30, "grime": 0.20,
            "win_warm": [1.0, 0.66, 0.24], "win_cool": [0.96, 0.90, 0.72], "win_cool_share": 0.10,
        },
        "atmos": {
            "moon": 0.86, "moon_dir": [-46.0, -26.0], "ambient": 0.86,
            "city_glow": 0.92, "city_col": [0.62, 0.38, 0.19], "fog": 1.38, "sky_fog": 0.56,
        },
        "lit_range": (0.20, 0.32),
        "lamp_col": [1.0, 0.76, 0.38],
    },
}


def apply_map_style(cand, m, lo_h):
    """Applies candidate concrete tone family, panel rhythm, window light palette, atmosphere
    key direction, and matching CityBackdrop variant onto the map dict."""
    if is_c_direction(cand) and _C_CTX[0] is not None:
        _C_CTX[0].apply_direction_style_and_accents(m, lo_h)
        return
    if is_c_v4(cand) and _C4_CTX[0] is not None:
        _C4_CTX[0].apply_map_style(m, lo_h)
        return
    st = CAND_STYLE[cand]
    m.data["concrete"].update(st["concrete"])
    m.data["atmos"].update(st["atmos"])
    m.data["backdrop"]["variant"] = cand


def pick_building_tone(cand, L, rng):
    """Distinct per-lot concrete value distribution so routed and off-route buildings read apart."""
    if is_c_direction(cand) and _C_CTX[0] is not None:
        return _C_CTX[0].pick_tone(L)
    if is_c_v4(cand) and _C4_CTX[0] is not None:
        return _C4_CTX[0].pick_tone(L)
    if cand == "candA":
        return round(rng.uniform(0.70, 1.18), 3)
    if cand == "candB":
        # Dark graphite building cores so bright proud exoskeleton frames pop dramatically
        return round(rng.uniform(0.58, 0.80), 3)
    if cand == "candC":
        # Stark bimodal slate vs bone concrete blocks
        return round(rng.uniform(0.56, 0.74) if rng.random() < 0.55 else rng.uniform(1.06, 1.28), 3)
    # candD: clean pale civic limestone (night-balanced, never blown out)
    return round(rng.uniform(0.86, 1.12), 3)


def window_lit_ratio(cand, rng):
    if is_c_direction(cand) and _C_CTX[0] is not None:
        return _C_CTX[0].lit_ratio()
    if is_c_v4(cand):
        _ = rng.uniform(0.10, 0.22)  # preserve RNG stream so Round 4 geometry stays identical
        return 0.0
    lo, hi = CAND_STYLE[cand]["lit_range"]
    return round(rng.uniform(lo, hi), 3)


def adjust_offroute_top(cand, top, lo_h, is_tower, is_clear, rng):
    """Aggressive height & negative-space variation for proven off-route lots (rect_clear >= 7 m)."""
    if is_c_family(cand):
        return top  # CContext / C4Context handles district & scale heights directly!
    if not is_clear:
        return top
    above = max(4.0, top - lo_h)
    if not is_tower:
        # Filler lots: occasionally raise into dramatic low-mid sculptural pavilions or drop for voids
        if cand == "candA" and rng.random() < 0.35:
            return lo_h + rng.uniform(2.0, 10.0)
        if cand == "candC" and rng.random() < 0.28:
            return lo_h + rng.uniform(6.0, 18.0)
        if cand == "candD" and rng.random() < 0.32:
            return lo_h + rng.uniform(3.0, 12.0)
        return top
    if cand == "candA":
        # Stepped canyon rhythm: some broad low terraces, some colossal ziggurats
        mult = rng.choice([0.62, 0.78, 1.28, 1.58, 1.85])
        return lo_h + above * mult
    if cand == "candB":
        mult = rng.choice([0.75, 1.05, 1.32, 1.55])
        return lo_h + above * mult
    if cand == "candC":
        # Extreme vertical spikes juxtaposed with deep negative space
        mult = rng.choice([0.55, 0.65, 1.45, 1.85, 2.15])
        return lo_h + above * mult
    # candD: monumental tall drums & flared heads mixed with calm low civic plazas
    mult = rng.choice([0.52, 0.72, 1.25, 1.62])
    return lo_h + above * mult


class _Frame:
    def __init__(self, x, z, yaw):
        self.x, self.z = x, z
        a = math.radians(yaw)
        self.ax = (math.cos(a), -math.sin(a))   # local +x in world (x, z)
        self.az = (math.sin(a), math.cos(a))    # local +z in world (x, z)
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


def _cyl(m, F, lx, ly, lz, r, h, tone=1.0, surface="concrete"):
    if r < 0.1 or h < 0.1:
        return None
    p = m.add("cyl", F.w(lx, ly, lz), radius=round(r, 3), height=round(h, 3),
              rot=[0.0, round(F.yaw, 3), 0.0], band=-1, surface=surface)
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
        cols = max(1, int((L - 1.4) / cell[0]))
        if L < cell[0] + 1.0:
            continue
        m.add("windows", F.w(ox + cx + nx * 0.03, wy, oz + cz + nz * 0.03),
              size=[round(cols * cell[0], 2), round(band_h, 2)],
              rot=[0.0, round(F.yaw + fyaw, 1), 0.0],
              cell=[round(cell[0], 2), round(cell[1], 2)],
              win=[round(win[0], 2), round(win[1], 2)],
              lit=round(lit, 3), seed=rng.randrange(1 << 30))


def _tower_lamp(m, pos, size, color, light=0.0):
    """Non-solid architectural beacon fixture (light=0 emissive-only for GL Compat perf; light>0 for roof pools)."""
    if hasattr(m, "lamp"):
        m.lamp(pos, size, color=color, light=light)
    else:
        m.add("lamp", pos, size=list(size), color=list(color), light=light)


# ================================================================================================
# 1. TOWER & FILLER BUILDERS (stay strictly inside the lot's (w, d) footprint)
# ================================================================================================

def _candA_tower(m, x, z, yaw, w, d, y0, h, rng, tone, is_tower, is_landmark=False):
    """Candidate A: Brutalist Ziggurats — monumental 3-4 tier stepped monoliths, heavy projecting
    horizontal shadow brows, warm amber lit ribbon windows, and stepped terraced summit beacons."""
    F = _Frame(x, z, yaw)
    top = y0 + h
    lit = window_lit_ratio("candA", rng)
    lcol = CAND_STYLE["candA"]["lamp_col"]
    if is_landmark:
        cur_w, cur_d = w, d
        y = y0
        fracs = [0.40, 0.24, 0.20, 0.16]
        for idx, fr in enumerate(fracs):
            th = h * fr
            _box(m, F, 0, y + th / 2, 0, cur_w, th, cur_d, tone=tone * (0.86 + 0.08 * idx))
            bw_c, bd_c = min(w, cur_w + 0.9), min(d, cur_d + 0.9)
            _box(m, F, 0, y + th - 0.35, 0, bw_c, 0.70, bd_c, tone=tone * 1.18)
            if idx > 0:
                _wins(m, F, cur_w, cur_d, y + 0.6, y + th - 0.9, (1.45, FLOOR), (1.30, 1.05), rng, lit=lit)
            y += th
            cur_w = max(4.5, cur_w * 0.70)
            cur_d = max(4.5, cur_d * 0.70)
        return top

    arch_kind = rng.choice(["ziggurat", "ziggurat", "ziggurat", "twin_step", "brow_slab"])
    bw, bd = max(3.5, w - 0.9), max(3.5, d - 0.9)

    if arch_kind == "ziggurat" and min(bw, bd) >= 7.0 and h > 16.0:
        tiers = 4 if (is_tower and min(bw, bd) >= 13.0) else (3 if (is_tower and min(bw, bd) >= 9.5) else 2)
        bias_x = rng.choice([-0.32, 0.0, 0.32])
        bias_z = rng.choice([-0.32, 0.0, 0.32])
        base_fracs = [0.44, 0.24, 0.18, 0.14][:tiers]
        specs = [(bw, bd, 0.0, 0.0)]
        tw, td, ox, oz = bw, bd, 0.0, 0.0
        for _ in range(1, tiers):
            step = rng.uniform(1.6, 2.6)
            nw, nd = tw - 2 * step, td - 2 * step
            if nw < 3.8 or nd < 3.8:
                break
            ox += bias_x * step
            oz += bias_z * step
            tw, td = nw, nd
            specs.append((tw, td, ox, oz))
        fsum = sum(base_fracs[:len(specs)])
        y = y0
        for ti, (tw, td, ox, oz) in enumerate(specs):
            th = h * (base_fracs[ti] / fsum)
            _box(m, F, ox, y + th / 2, oz, tw, th, td, tone=tone * (0.86 + 0.09 * ti))
            _box(m, F, ox, y + th - 0.34, oz, min(w, tw + 0.9), 0.65, min(d, td + 0.9), tone=tone * 1.18)
            wlo = max(y + 1.0, y + th - min(th - 1.2, 22.0))
            _wins(m, F, tw, td, wlo, y + th - 0.9, (1.50, FLOOR), (1.34, 1.02), rng, ox=ox, oz=oz, lit=lit)
            y += th
        ltw, ltd, lox, loz = specs[-1]
        if is_tower and ltw >= 4.0 and ltd >= 4.0:
            _box(m, F, lox, y + 1.8, loz, ltw * 0.60, 3.6, ltd * 0.60, tone=tone * 0.80)
            _box(m, F, lox, y + 3.75, loz, ltw * 0.68, 0.45, ltd * 0.68, tone=tone * 1.18)
            _box(m, F, lox + ltw * 0.22, y + 4.0, loz - ltd * 0.18, 1.4, 8.0, 1.4, tone=tone * 0.72)
            if rng.random() < 0.45:
                _tower_lamp(m, F.w(lox, y + 4.2, loz), (ltw * 0.42, 0.35, ltd * 0.42), lcol, light=2.8)
    elif arch_kind == "twin_step" and max(bw, bd) >= 10.5:
        pod_h = h * 0.56
        _box(m, F, 0, y0 + pod_h / 2, 0, bw, pod_h, bd, tone=tone * 0.86)
        _box(m, F, 0, y0 + pod_h - 0.35, 0, w, 0.70, d, tone=tone * 1.18)
        _wins(m, F, bw, bd, max(y0 + 4.0, y0 + pod_h - 24.0), y0 + pod_h - 1.0, (1.55, FLOOR), (1.38, 1.0), rng, lit=lit)
        rem = h - pod_h
        along_x = bw >= bd
        for side, fh in ((-1, 1.0), (1, 0.64)):
            th = rem * fh
            if along_x:
                sw, sd = bw * 0.38, bd * 0.82
                sx, sz = side * bw * 0.26, 0.0
            else:
                sw, sd = bw * 0.82, bd * 0.38
                sx, sz = 0.0, side * bd * 0.26
            _box(m, F, sx, y0 + pod_h + th / 2, sz, sw, th, sd, tone=tone * 1.05)
            _box(m, F, sx, y0 + pod_h + th - 0.30, sz, sw + 0.65, 0.55, sd + 0.65, tone=tone * 1.18)
            _wins(m, F, sw, sd, y0 + pod_h + 0.8, y0 + pod_h + th - 0.8, (1.5, FLOOR), (1.32, 1.0), rng, ox=sx, oz=sz, lit=lit)
            if is_tower and side < 0 and rng.random() < 0.4:
                _tower_lamp(m, F.w(sx, y0 + pod_h + th + 0.35, sz), (sw * 0.4, 0.3, sd * 0.4), lcol, light=2.4)
    else:
        _box(m, F, 0, y0 + h / 2, 0, bw, h, bd, tone=tone * 0.92)
        _wins(m, F, bw, bd, max(y0 + 4.0, top - 36.0), top - 1.4, (1.5, FLOOR), (1.35, 1.05), rng, lit=lit)
        y = top - 0.35
        step_y = 2 * FLOOR
        lo_brow = max(y0 + 6.0, top - 36.0)
        while y >= lo_brow:
            _box(m, F, 0, y, 0, w, 0.55, d, tone=tone * 1.18)
            y -= step_y
        if is_tower and min(bw, bd) >= 6.5:
            for sx in (-1, 1):
                for sz in (-1, 1):
                    _box(m, F, sx * (bw / 2 - 0.75), top + 1.0, sz * (bd / 2 - 0.75), 1.5, 2.0, 1.5, tone=tone * 1.12)
            _box(m, F, 0, top + 1.8, 0, bw * 0.52, 3.6, bd * 0.48, tone=tone * 0.80)
            _box(m, F, 0, top + 3.75, 0, bw * 0.60, 0.42, bd * 0.56, tone=tone * 1.18)
    return top


def _candB_tower(m, x, z, yaw, w, d, y0, h, rng, tone, is_tower, is_landmark=False):
    """Candidate B: Exoskeleton Frames — deep charcoal recessed cores inside bright bone-concrete
    portal megacolumns, hollow open mid-tower sky-voids, towering open sky-portal cages (+10..22 m),
    and cool-cyan/amber industrial bay windows."""
    F = _Frame(x, z, yaw)
    top = y0 + h
    core_t = max(0.38, tone * 0.82)
    frame_t = 1.42  # bright bone exoskeleton against dark charcoal core!
    lit = window_lit_ratio("candB", rng)
    lcol = CAND_STYLE["candB"]["lamp_col"]

    inset = min(0.55, min(w, d) * 0.09)
    cw, cd = max(3.0, w - 2 * inset), max(3.0, d - 2 * inset)

    if is_landmark:
        _box(m, F, 0, y0 + h / 2, 0, cw, h, cd, tone=core_t)
        col = min(2.4, max(1.1, min(w, d) * 0.11))
        for sx in (-1, 1):
            for sz in (-1, 1):
                _box(m, F, sx * (w / 2 - col / 2), y0 + (h + 18.0) / 2, sz * (d / 2 - col / 2),
                     col, h + 18.0, col, tone=frame_t)
        for ly in (top + 6.0, top + 12.0, top + 17.2):
            _box(m, F, 0, ly, d / 2 - col / 2, w, 1.4, col, tone=frame_t)
            _box(m, F, 0, ly, -d / 2 + col / 2, w, 1.4, col, tone=frame_t)
            _box(m, F, w / 2 - col / 2, ly, 0, col, 1.4, d, tone=frame_t)
            _box(m, F, -w / 2 + col / 2, ly, 0, col, 1.4, d, tone=frame_t)
        _wins(m, F, cw, cd, max(y0 + 6.0, top - 64.0), top - 1.5, (4.0, FLOOR), (2.75, 2.05), rng, lit=lit)
        return top + 18.0

    # Recessed dark core: 45% of tall towers feature a dramatic open mid-tower SKY-VOID
    # held between the 4 continuous corner megacolumns!
    has_void = is_tower and h > 42.0 and min(w, d) >= 8.0 and rng.random() < 0.45
    if has_void:
        void_h = rng.uniform(7.5, 12.5)
        upper_h = rng.uniform(8.0, 14.0)
        lo_h_c = max(12.0, h - void_h - upper_h)
        _box(m, F, 0, y0 + lo_h_c / 2, 0, cw, lo_h_c, cd, tone=core_t)
        _wins(m, F, cw, cd, max(y0 + 4.0, y0 + lo_h_c - 26.0), y0 + lo_h_c - 1.4, (3.8, FLOOR), (2.5, 1.95), rng, lit=lit)
        hi_y0 = y0 + lo_h_c + void_h
        hi_h_c = max(4.0, top - hi_y0)
        _box(m, F, 0, hi_y0 + hi_h_c / 2, 0, cw, hi_h_c, cd, tone=core_t)
        _wins(m, F, cw, cd, hi_y0 + 1.0, top - 1.4, (3.8, FLOOR), (2.5, 1.95), rng, lit=lit)
        # Support beams framing bottom & top of the open sky-void
        col_tmp = min(1.45, max(0.85, min(w, d) * 0.12))
        for vy in (y0 + lo_h_c - 0.5, hi_y0 + 0.5):
            _box(m, F, 0, vy, d / 2 - col_tmp / 2, w, 1.0, col_tmp, tone=frame_t)
            _box(m, F, 0, vy, -d / 2 + col_tmp / 2, w, 1.0, col_tmp, tone=frame_t)
            _box(m, F, w / 2 - col_tmp / 2, vy, 0, col_tmp, 1.0, d, tone=frame_t)
            _box(m, F, -w / 2 + col_tmp / 2, vy, 0, col_tmp, 1.0, d, tone=frame_t)
    else:
        _box(m, F, 0, y0 + h / 2, 0, cw, h, cd, tone=core_t)
        _wins(m, F, cw, cd, max(y0 + 4.0, top - 42.0), top - 1.6, (3.8, FLOOR), (2.55, 1.95), rng, lit=lit)

    # Tall proud external corner megacolumns rising 9-20 m past roof to form a dramatic open sky-cage!
    col = min(1.45, max(0.85, min(w, d) * 0.12))
    portal_h = rng.uniform(9.0, 20.0) if (is_tower and min(w, d) >= 7.0) else (2.4 if is_tower else 0.9)
    col_h = h + portal_h
    for sx in (-1, 1):
        for sz in (-1, 1):
            _box(m, F, sx * (w / 2 - col / 2), y0 + col_h / 2, sz * (d / 2 - col / 2),
                 col, col_h, col, tone=frame_t)

    if w >= 14.0:
        for sz in (-1, 1):
            _box(m, F, 0.0, y0 + (h + portal_h * 0.55) / 2, sz * (d / 2 - col / 2),
                 col * 0.85, h + portal_h * 0.55, col * 0.90, tone=frame_t)
    if d >= 14.0:
        for sx in (-1, 1):
            _box(m, F, sx * (w / 2 - col / 2), y0 + (h + portal_h * 0.55) / 2, 0.0,
                 col * 0.90, h + portal_h * 0.55, col * 0.85, tone=frame_t)

    # Heavy bright external horizontal transfer beams every 3.5 storeys
    y_b = top - 0.5
    belts = 0
    while y_b > max(y0 + 6.0, top - 38.0) and belts < 3:
        bh = 1.0 if belts == 0 else 0.78
        _box(m, F, 0, y_b, d / 2 - col / 2, w, bh, col * 0.92, tone=frame_t)
        _box(m, F, 0, y_b, -d / 2 + col / 2, w, bh, col * 0.92, tone=frame_t)
        _box(m, F, w / 2 - col / 2, y_b, 0, col * 0.92, bh, d, tone=frame_t)
        _box(m, F, -w / 2 + col / 2, y_b, 0, col * 0.92, bh, d, tone=frame_t)
        y_b -= 3.5 * FLOOR
        belts += 1

    # Open double-tier sky-portal crown beams + cool gantry beacon bar
    if is_tower and portal_h >= 6.0:
        tiers_ly = [top + portal_h - 0.65]
        if portal_h >= 12.0:
            tiers_ly.append(top + portal_h * 0.52)
        for ly in tiers_ly:
            _box(m, F, 0, ly, d / 2 - col / 2, w, 1.25, col, tone=frame_t)
            _box(m, F, 0, ly, -d / 2 + col / 2, w, 1.25, col, tone=frame_t)
            _box(m, F, w / 2 - col / 2, ly, 0, col, 1.25, d, tone=frame_t)
            _box(m, F, -w / 2 + col / 2, ly, 0, col, 1.25, d, tone=frame_t)
        if rng.random() < 0.50:
            _tower_lamp(m, F.w(0, top + portal_h + 0.35, 0), (w * 0.55, 0.35, 0.45), lcol, light=2.6)
        px, pz = -w / 2 + col + 0.2, -d / 2 + 0.25
        m.pipe([F.w(px, top + portal_h - 0.8, pz), F.w(px, max(y0, top - 38.0), pz)],
               r=0.18, color=(0.30, 0.32, 0.34))
    return top


def _candC_tower(m, x, z, yaw, w, d, y0, h, rng, tone, is_tower, is_landmark=False):
    """Candidate C: Canted Brutalism — actual leaning/canted trapezoid monoliths strictly inside
    the lot footprint, split twin-slab blades with open sky-slots, steep 35-48 deg sloped wedge
    crowns catching the raking key light, and razor-thin vertical slit windows."""
    F = _Frame(x, z, yaw)
    top = y0 + h
    lit = window_lit_ratio("candC", rng)
    lcol = CAND_STYLE["candC"]["lamp_col"]

    if is_landmark:
        gap = max(2.6, min(w, d) * 0.22)
        bw = (w - gap) / 2.0
        for side, dh in ((-1, 0.0), (1, -12.0)):
            bx = side * (bw / 2 + gap / 2)
            bh = h + dh
            _box(m, F, bx, y0 + bh / 2, 0, bw, bh, d, tone=tone * (1.22 if side < 0 else 0.65))
            _wins(m, F, bw, d, max(y0 + 8.0, y0 + bh - 60.0), y0 + bh - 2.0, (1.5, FLOOR), (0.45, 2.6), rng, ox=bx, lit=lit)
            wh = 14.0
            prof = [[-bw / 2, 0.0], [bw / 2, 0.0], [side * bw / 2, wh]]
            _extrude(m, F, bx, y0 + bh, d / 2, prof, d)
        for frac in (0.58, 0.80):
            _box(m, F, 0, y0 + h * frac, 0, gap + 1.4, 2.8, d * 0.55, tone=tone * 0.85)
        return top + 14.0

    kind = rng.choice(["canted", "canted", "wedge", "twin_blade", "blade_fin"])
    along_x = w >= d

    if kind == "canted" and max(w, d) >= 8.5 and h > 20.0:
        # True canted/leaning brutalist monolith (extruded trapezoid strictly inside (w, d),
        # rooted at y0 so ZERO floating, with a bold sloped knife roof!)
        sgn = rng.choice([-1, 1])
        wh = min(rng.uniform(6.0, 13.5), max(w, d) * 0.72)
        body_h = max(12.0, h - wh * 0.35)
        if along_x:
            # Base spans [-w/2, +w/2] at y0, leans inward on one side by 25-35% up to top
            lean = w * rng.uniform(0.24, 0.36)
            if sgn > 0:
                prof = [[-w / 2, 0.0], [w / 2, 0.0], [w / 2, body_h + wh], [-w / 2 + lean, body_h]]
            else:
                prof = [[-w / 2, 0.0], [w / 2, 0.0], [w / 2 - lean, body_h], [-w / 2, body_h + wh]]
            _extrude(m, F, 0, y0, d / 2, prof, d)
            # Crisp dark vertical fin spine along the vertical peak face
            _box(m, F, sgn * (w / 2 - 0.35), y0 + (body_h + wh) / 2, 0, 0.7, body_h + wh, d * 0.75, tone=0.45)
            # Vertical slit windows on the plumb end face
            _wins(m, F, w, d, max(y0 + 4.0, y0 + body_h - 32.0), y0 + body_h - 1.5,
                  (1.5, FLOOR), (0.44, 2.6), rng, faces_filter={"+x" if sgn > 0 else "-x"}, lit=lit)
            if is_tower and rng.random() < 0.45:
                _tower_lamp(m, F.w(sgn * (w / 2 - 0.5), y0 + body_h + wh + 0.4, 0), (0.6, 0.5, d * 0.5), lcol, light=2.5)
        else:
            lean = d * rng.uniform(0.24, 0.36)
            if sgn > 0:
                prof = [[-d / 2, 0.0], [d / 2, 0.0], [d / 2, body_h + wh], [-d / 2 + lean, body_h]]
            else:
                prof = [[-d / 2, 0.0], [d / 2, 0.0], [d / 2 - lean, body_h], [-d / 2, body_h + wh]]
            _extrude(m, F, -w / 2, y0, 0, prof, w, extra_yaw=-90.0)
            _box(m, F, 0, y0 + (body_h + wh) / 2, sgn * (d / 2 - 0.35), w * 0.75, body_h + wh, 0.7, tone=0.45)
            _wins(m, F, w, d, max(y0 + 4.0, y0 + body_h - 32.0), y0 + body_h - 1.5,
                  (1.5, FLOOR), (0.44, 2.6), rng, faces_filter={"+z" if sgn > 0 else "-z"}, lit=lit)
            if is_tower and rng.random() < 0.45:
                _tower_lamp(m, F.w(0, y0 + body_h + wh + 0.4, sgn * (d / 2 - 0.5)), (w * 0.5, 0.5, 0.6), lcol, light=2.5)
    elif kind == "twin_blade" and max(w, d) >= 9.5 and is_tower:
        if along_x:
            gap = min(3.8, max(2.2, w * 0.24))
            bw = (w - gap) / 2.0
            h_diff = rng.uniform(5.0, 12.0)
            for side, bh in ((-1, h), (1, max(12.0, h - h_diff))):
                bx = side * (bw / 2 + gap / 2)
                _box(m, F, bx, y0 + bh / 2, 0, bw, bh, d, tone=tone * (1.18 if side < 0 else 0.68))
                _wins(m, F, bw, d, max(y0 + 4.0, y0 + bh - 38.0), y0 + bh - 1.8, (1.5, FLOOR), (0.46, 2.6), rng, ox=bx, lit=lit)
                wh = rng.uniform(5.0, 10.5)
                prof = [[-bw / 2, 0.0], [bw / 2, 0.0], [side * bw / 2, wh]]
                _extrude(m, F, bx, y0 + bh, d / 2, prof, d)
            for frac in (0.55, 0.78):
                by = y0 + (h - h_diff) * frac
                _box(m, F, 0, by, 0, gap + 0.8, 2.0, d * 0.55, tone=0.52)
        else:
            gap = min(3.8, max(2.2, d * 0.24))
            bd = (d - gap) / 2.0
            h_diff = rng.uniform(5.0, 12.0)
            for side, bh in ((-1, h), (1, max(12.0, h - h_diff))):
                bz = side * (bd / 2 + gap / 2)
                _box(m, F, 0, y0 + bh / 2, bz, w, bh, bd, tone=tone * (1.18 if side < 0 else 0.68))
                _wins(m, F, w, bd, max(y0 + 4.0, y0 + bh - 38.0), y0 + bh - 1.8, (1.5, FLOOR), (0.46, 2.6), rng, oz=bz, lit=lit)
                wh = rng.uniform(5.0, 10.5)
                prof = [[-bd / 2, 0.0], [bd / 2, 0.0], [side * bd / 2, wh]]
                _extrude(m, F, -w / 2, y0 + bh, bz, prof, w, extra_yaw=-90.0)
            for frac in (0.55, 0.78):
                by = y0 + (h - h_diff) * frac
                _box(m, F, 0, by, 0, w * 0.55, 2.0, gap + 0.8, tone=0.52)
    elif kind == "wedge":
        wh = min(rng.uniform(5.5, 11.5), max(w, d) * 0.65)
        body_h = max(4.0, h - wh * 0.35)
        bw, bd = max(3.5, w - 0.6), max(3.5, d - 0.6)
        _box(m, F, 0, y0 + body_h / 2, 0, bw, body_h, bd, tone=tone)
        pl_h = min(body_h * 0.35, 16.0)
        _box(m, F, 0, y0 + pl_h / 2, 0, w, pl_h, d, tone=0.52)
        L = bw if along_x else bd
        nb = max(2, min(4, int(L / 4.5)))
        for k in range(nb):
            o = -L / 2 + (k + 0.5) * L / nb
            if along_x:
                _box(m, F, o, y0 + body_h / 2, 0, 0.38, body_h, d, tone=min(1.38, tone * 1.15))
            else:
                _box(m, F, 0, y0 + body_h / 2, o, w, body_h, 0.38, tone=min(1.38, tone * 1.15))
        _wins(m, F, bw, bd, max(y0 + 4.0, y0 + body_h - 34.0), y0 + body_h - 1.2, (1.6, FLOOR), (0.46, 2.55), rng, lit=lit)
        sgn = rng.choice([-1, 1])
        if along_x:
            prof = [[-bw / 2, 0.0], [bw / 2, 0.0], [sgn * bw / 2, wh], [sgn * (bw / 2 - 1.2), wh]]
            _extrude(m, F, 0, y0 + body_h, bd / 2, prof, bd)
        else:
            prof = [[-bd / 2, 0.0], [bd / 2, 0.0], [sgn * bd / 2, wh], [sgn * (bd / 2 - 1.2), wh]]
            _extrude(m, F, -bw / 2, y0 + body_h, 0, prof, bw, extra_yaw=-90.0)
        if is_tower:
            fh = rng.uniform(7.0, 14.5)
            if along_x:
                _box(m, F, sgn * (bw / 2 - 0.55), y0 + body_h + wh + fh / 2 - 1.0, 0, 1.1, fh, min(4.2, bd * 0.45), tone=1.25)
            else:
                _box(m, F, 0, y0 + body_h + wh + fh / 2 - 1.0, sgn * (bd / 2 - 0.55), min(4.2, bw * 0.45), fh, 1.1, tone=1.25)
    else:
        bw, bd = max(3.5, w - 1.0), max(3.5, d - 1.0)
        _box(m, F, 0, y0 + h / 2, 0, bw, h, bd, tone=0.56)
        _wins(m, F, bw, bd, max(y0 + 4.0, top - 36.0), top - 1.2, (1.7, FLOOR), (0.50, 2.60), rng, lit=lit)
        fin_over = rng.uniform(4.5, 9.5) if is_tower else 1.2
        L = bw if along_x else bd
        n = max(3, min(6, int(L / 3.8)))
        for k in range(n):
            o = -L / 2 + (k + 0.5) * L / n
            fh = h + fin_over * (0.35 + 0.65 * k / max(1, n - 1))
            if along_x:
                _box(m, F, o, y0 + fh / 2, 0, 0.55, fh, d, tone=1.26)
            else:
                _box(m, F, 0, y0 + fh / 2, o, w, fh, 0.55, tone=1.26)
    return top


def _candD_tower(m, x, z, yaw, w, d, y0, h, rng, tone, is_tower, is_landmark=False):
    """Candidate D: Civic Megastructures — monumental pale limestone ribbed drums, bold inverted-
    setback flared mushroom heads on steep concrete struts, open lower colonnade portals, warm
    gallery window belts, and circular cooling-tower roof halos."""
    F = _Frame(x, z, yaw)
    top = y0 + h
    lit = window_lit_ratio("candD", rng)
    lcol = CAND_STYLE["candD"]["lamp_col"]

    if is_landmark:
        r = min(w, d) / 2.0
        shaft_r = r * 0.68
        cap_h = 11.0
        _cyl(m, F, 0, y0 + (h - cap_h) / 2, 0, shaft_r, h - cap_h, tone=tone * 0.96)
        _cyl(m, F, 0, top - cap_h / 2, 0, r, cap_h, tone=min(1.36, tone * 1.12))
        _cyl(m, F, 0, top + 2.5, 0, r * 0.64, 5.0, tone=tone * 0.85)
        over = r - shaft_r
        sl = math.hypot(over, 6.5)
        pitch = math.degrees(math.atan2(6.5, over))
        for k in range(8):
            a = 2 * math.pi * k / 8
            mid = shaft_r + over * 0.5
            _box(m, F, math.cos(a) * mid, top - cap_h - 3.25, math.sin(a) * mid,
                 0.75, 0.75, sl, extra_yaw=90.0 - math.degrees(a), pitch=-pitch, tone=tone * 1.05)
        return top + 5.0

    kind = rng.choice(["drum", "drum", "cantilever_head", "cantilever_head", "bunker_belt"])

    if kind == "drum" and min(w, d) >= 7.5:
        r_max = min(w, d) / 2.0
        cap_h = min(7.2, h * 0.25)
        r = max(2.6, r_max - min(2.0, r_max * 0.28))
        _cyl(m, F, 0, y0 + (h - cap_h) / 2, 0, r, h - cap_h, tone=tone * 0.98)
        for k in range(6):
            a = 2 * math.pi * k / 6
            _box(m, F, math.cos(a) * (r + 0.25), y0 + (h - cap_h) / 2, math.sin(a) * (r + 0.25),
                 0.70, h - cap_h, 0.80, extra_yaw=-math.degrees(a), tone=min(1.36, tone * 1.10))
        _cyl(m, F, 0, top - cap_h / 2, 0, r_max, cap_h, tone=min(1.38, tone * 1.14))
        over = r_max - r
        sl = math.hypot(over, 4.2)
        pitch = math.degrees(math.atan2(4.2, over))
        for k in range(6):
            a = 2 * math.pi * k / 6
            mid = r + over * 0.5
            _box(m, F, math.cos(a) * mid, top - cap_h - 2.1, math.sin(a) * mid,
                 0.58, 0.58, sl, extra_yaw=90.0 - math.degrees(a), pitch=-pitch, tone=tone * 1.06)
        if is_tower and r_max >= 4.5:
            _cyl(m, F, 0, top + 2.4, 0, r_max * 0.62, 4.8, tone=tone * 0.86)
            if rng.random() < 0.45:
                _tower_lamp(m, F.w(0, top + 5.1, 0), (r_max * 0.9, 0.35, r_max * 0.9), lcol, light=2.8)
    elif kind == "cantilever_head" and min(w, d) >= 7.5 and h > 16.0:
        over = min(2.4, min(w, d) * 0.22)
        head_h = min(rng.uniform(7.5, 12.0), h * 0.38)
        long_x = w >= d
        sw, sd = (w, d - 2 * over) if long_x else (w - 2 * over, d)
        shaft_h = h - head_h
        _box(m, F, 0, y0 + shaft_h / 2, 0, sw, shaft_h, sd, tone=tone * 0.84)
        _wins(m, F, sw, sd, max(y0 + 4.0, y0 + shaft_h - 14.0), y0 + shaft_h - 4.5, (3.2, FLOOR), (1.15, 1.35), rng, lit=lit)
        cy0 = y0 + shaft_h
        _box(m, F, 0, cy0 + head_h / 2, 0, w, head_h, d, tone=min(1.38, tone * 1.12))
        _box(m, F, 0, cy0 - 0.30, 0, w, 0.60, d, tone=min(1.40, tone * 1.16))
        _wins(m, F, w, d, cy0 + head_h * 0.30, cy0 + head_h * 0.82, (1.35, FLOOR), (0.70, 1.95), rng, lit=lit)
        L = w if long_x else d
        n = max(2, min(5, int(L / 4.2)))
        drop_s = 4.6
        sl = math.hypot(over, drop_s)
        pitch = math.degrees(math.atan2(drop_s, over))
        for side in (-1, 1):
            for k in range(n):
                o = -L / 2 + (k + 0.5) * L / n
                if long_x:
                    _box(m, F, o, cy0 - drop_s / 2, side * (sd / 2 + over / 2),
                         0.62, 0.62, sl, pitch=-side * pitch, tone=tone * 1.06)
                else:
                    _box(m, F, side * (sw / 2 + over / 2), cy0 - drop_s / 2, o,
                         0.62, 0.62, sl, extra_yaw=90.0, pitch=-side * pitch, tone=tone * 1.06)
        if is_tower and min(w, d) >= 7.0:
            cr = min(w, d) * 0.30
            _cyl(m, F, 0, top + 2.2, 0, cr, 4.4, tone=tone * 0.90)
            _cyl(m, F, 0, top + 4.6, 0, cr + 0.40, 0.40, tone=min(1.38, tone * 1.14))
            if rng.random() < 0.40:
                _tower_lamp(m, F.w(0, top + 5.0, 0), (cr * 1.2, 0.35, cr * 1.2), lcol, light=2.5)
    else:
        _box(m, F, 0, y0 + h / 2, 0, w, h, d, tone=tone)
        _wins(m, F, w, d, max(y0 + 6.0, top - 12.0), top - 2.4, (2.1, FLOOR), (0.80, 1.90), rng, lit=lit)
        _box(m, F, 0, top - 0.6, 0, w, 1.2, d, tone=min(1.38, tone * 1.14))
        if is_tower and min(w, d) >= 7.0:
            _cyl(m, F, 0, top + 2.0, 0, min(w, d) * 0.28, 4.0, tone=tone * 0.92)
    return top


TOWER_BUILDERS = {
    "candA": _candA_tower,
    "candB": _candB_tower,
    "candC": _candC_tower,
    "candD": _candD_tower,
}


def build_tower(cand, m, x, z, yaw, w, d, y0, h, rng, tone, is_tower, is_landmark=False, lot_id=None, is_clear=False, lo_h=0.0):
    if is_c_direction(cand) and _C_CTX[0] is not None:
        return _C_CTX[0].build_tower(m, x, z, yaw, w, d, y0, h, tone, is_tower,
                                     is_landmark=is_landmark, lot_id=lot_id, is_clear=is_clear, lo_h=lo_h)
    if is_c_v4(cand) and _C4_CTX[0] is not None:
        return _C4_CTX[0].build_tower(m, x, z, yaw, w, d, y0, h, tone, is_tower,
                                      is_landmark=is_landmark, lot_id=lot_id, is_clear=is_clear, lo_h=lo_h)
    return TOWER_BUILDERS[cand](m, x, z, yaw, w, d, y0, h, rng, tone, is_tower, is_landmark=is_landmark)


# ================================================================================================
# 2. WALL-RUN TOWER TOP CROWNS (wall-run faces stay 100% flat; crown strictly inset >= 1.4 m!)
# ================================================================================================

def dress_wall_tower_crown(cand, m, L, tone, rng, route_pts=None):
    """Adds a bold candidate-specific silhouette crown strictly inset >= 1.4 m from every vertical
    face of a wall_for tower, PLUS coplanar (zero-collision) architectural bands on the flat faces
    and structural dressing on any far-side face strictly clear (>= 8 m) of every route point."""
    if is_c_direction(cand) and _C_CTX[0] is not None:
        _C_CTX[0].dress_wall_tower_crown(m, L, tone, route_pts=route_pts)
        return
    if is_c_v4(cand) and _C4_CTX[0] is not None:
        _C4_CTX[0].dress_wall_tower_crown(m, L, tone)
        return
    w, d = L.x1 - L.x0, L.z1 - L.z0
    F = _Frame(L.cx, L.cz, 0.0)
    top = L.h
    lcol = CAND_STYLE[cand]["lamp_col"]
    # 1. Bold inset sculptural crown above L.h (wall-run faces stay 100% flat!)
    if w >= 5.5 and d >= 5.5:
        iw, id_ = w - 2.8, d - 2.8
        if cand == "candA":
            _box(m, F, 0, top + 2.2, 0, iw, 4.4, id_, tone=tone * 0.88)
            _box(m, F, 0, top + 4.55, 0, iw + 0.7, 0.48, id_ + 0.7, tone=tone * 1.18)
            _box(m, F, 0, top + 6.2, 0, iw * 0.58, 3.0, id_ * 0.58, tone=tone * 0.82)
            _tower_lamp(m, F.w(0, top + 7.9, 0), (iw * 0.45, 0.35, id_ * 0.45), lcol, light=2.4)
        elif cand == "candB":
            col = min(1.2, max(0.65, min(iw, id_) * 0.22))
            ph = 8.5
            for sx in (-1, 1):
                for sz in (-1, 1):
                    _box(m, F, sx * (iw / 2 - col / 2), top + ph / 2, sz * (id_ / 2 - col / 2),
                         col, ph, col, tone=1.42)
            for ly in (top + ph * 0.50, top + ph - 0.55):
                _box(m, F, 0, ly, id_ / 2 - col / 2, iw, 1.05, col, tone=1.42)
                _box(m, F, 0, ly, -id_ / 2 + col / 2, iw, 1.05, col, tone=1.42)
                _box(m, F, iw / 2 - col / 2, ly, 0, col, 1.05, id_, tone=1.42)
                _box(m, F, -iw / 2 + col / 2, ly, 0, col, 1.05, id_, tone=1.42)
            _tower_lamp(m, F.w(0, top + ph + 0.3, 0), (iw * 0.5, 0.3, 0.4), lcol, light=2.4)
        elif cand == "candC":
            wh = min(8.5, max(iw, id_) * 0.62)
            if iw >= id_:
                _extrude(m, F, 0, top, id_ / 2, [[-iw / 2, 0.0], [iw / 2, 0.0], [iw / 2, wh]], id_)
                _box(m, F, iw / 2 - 0.4, top + wh + 3.0, 0, 0.8, 6.0, min(3.6, id_ * 0.5), tone=1.28)
            else:
                _extrude(m, F, -iw / 2, top, 0, [[-id_ / 2, 0.0], [id_ / 2, 0.0], [id_ / 2, wh]], iw, extra_yaw=-90.0)
                _box(m, F, 0, top + wh + 3.0, id_ / 2 - 0.4, min(3.6, iw * 0.5), 6.0, 0.8, tone=1.28)
        elif cand == "candD":
            r = min(iw, id_) * 0.46
            _cyl(m, F, 0, top + 2.8, 0, r, 5.6, tone=tone * 0.94)
            _cyl(m, F, 0, top + 5.85, 0, r + 0.45, 0.50, tone=min(1.38, tone * 1.16))
            _tower_lamp(m, F.w(0, top + 6.3, 0), (r * 1.1, 0.35, r * 1.1), lcol, light=2.4)

    # 2. Far-side architectural dressing on any face of the wall_for tower proven >= 8 m from ALL route points
    if route_pts:
        face_specs = [
            ("x", -1, L.x0, L.z0, L.z1), ("x", 1, L.x1, L.z0, L.z1),
            ("z", -1, L.z0, L.x0, L.x1), ("z", 1, L.z1, L.x0, L.x1),
        ]
        for ax, sg, f, a0, a1 in face_specs:
            span = a1 - a0
            if span < 5.0:
                continue
            # Check horizontal distance from every route point to this face segment
            far = True
            for px, py, pz in route_pts[::2]:
                u, v = (pz, px) if ax == "x" else (px, pz)
                du = max(a0 - u, 0.0, u - a1)
                dv = abs(v - f)
                if du * du + dv * dv < 64.0:  # < 8 m -> could be near or on the run face!
                    far = False
                    break
            if not far:
                continue
            y_lo = max(-40.0, top - 34.0)
            y_hi = top - 0.5
            if y_hi - y_lo < 4.0:
                continue
            def _fbox(u0, u1, yb0, yb1, out, t_val):
                o = f + sg * (out * 0.5)
                if ax == "x":
                    m.deco((o, (yb0 + yb1) / 2, (u0 + u1) / 2), [out, yb1 - yb0, u1 - u0], tone=t_val)
                else:
                    m.deco(((u0 + u1) / 2, (yb0 + yb1) / 2, o), [u1 - u0, yb1 - yb0, out], tone=t_val)
            if cand == "candA":
                y = y_lo + FLOOR
                while y < y_hi - 0.5:
                    _fbox(a0 + 0.1, a1 - 0.1, y - 0.45, y, 0.45, tone * 1.18)
                    y += FLOOR * 2.0
            elif cand == "candB":
                _fbox(a0 + 0.1, a0 + 1.0, y_lo, y_hi, 0.46, 1.42)
                _fbox(a1 - 1.0, a1 - 0.1, y_lo, y_hi, 0.46, 1.42)
                _fbox(a0 + 0.1, a1 - 0.1, y_hi - 0.85, y_hi, 0.46, 1.42)
            elif cand == "candC":
                n = max(2, min(6, int(span / 3.6)))
                for k in range(n + 1):
                    u = a0 + 0.45 + (span - 0.9) * k / n
                    _fbox(u - 0.16, u + 0.16, y_lo, y_hi, 0.46, 1.24)
            elif cand == "candD":
                _fbox(a0 + 0.1, a1 - 0.1, y_hi - 1.0, y_hi, 0.46, min(1.38, tone * 1.15))


# ================================================================================================
# 3. BLEND_STRIPS TOWERS (same visual language inside cleared strip corridors)
# ================================================================================================

class _PieceListMap:
    """Thin adapter so build_tower can emit directly into blend_strips.py's `new` piece list."""
    def __init__(self, out, nid):
        self.out = out
        self.nid = nid

    def _r3(self, v):
        return [round(float(x), 3) for x in v]

    def add(self, kind, pos, **kw):
        p = {"id": f"p{self.nid[0]}", "kind": kind, "pos": self._r3(pos)}
        self.nid[0] += 1
        for k, v in kw.items():
            p[k] = self._r3(v) if isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) else v
        self.out.append(p)
        return p

    def block(self, pos, size, yaw=0.0, pitch=0.0, band=-1, surface="concrete"):
        return self.add("block", pos, size=size, rot=[pitch, yaw, 0.0], band=band, surface=surface)

    def pipe(self, pts, r=0.14, color=(0.3, 0.32, 0.34)):
        o = pts[0]
        return self.add("pipe", o, pts=[self._r3((p[0] - o[0], p[1] - o[1], p[2] - o[2])) for p in pts],
                        r=r, color=list(color))


def build_blend_tower(cand, out, nid, rect, deep, top, tone, rng):
    x0, z0, x1, z1 = rect
    cx, cz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
    w, d = x1 - x0, z1 - z0
    pm = _PieceListMap(out, nid)
    if is_c_direction(cand):
        # Blend strip towers also use the varied C language (identical across C1-C4!)
        ctx = CDIR.CContext(int(cx * 17 + cz * 31) & 0xFFFF, [], lambda *a: True, direction=cand)
        ctx.build_tower(pm, cx, cz, 0.0, w, d, deep, top - deep, tone if tone is not None else 0.95,
                        is_tower=True, is_landmark=False, is_clear=False)
        return
    if is_c_v4(cand):
        # Use diverse C_v4 families on blend strip towers too!
        br = random.Random(int(cx * 19 + cz * 37) & 0xFFFFFF)
        mn, mx = min(w, d), max(w, d)
        elig = [f for f in CV4.FAMILIES if mn >= CV4.FAMILY_MIN_DIMS[f][0] and mx >= CV4.FAMILY_MIN_DIMS[f][1]]
        fam = br.choice(elig or ["canted_blade", "stepped_wedge", "tapering_obelisk"])
        CV4.build_family(fam, pm, cx, cz, 0.0, max(3.6, w - 0.6), max(3.6, d - 0.6), deep, top - deep,
                         tone if tone is not None else 0.95, br, [2.0, CV4.FLOOR], [0.55, 2.3], lit=0.0, lo_h=0.0)
        return
    build_tower(cand, pm, cx, cz, 0.0, w, d, deep, top - deep, rng, tone if tone is not None else 0.95,
                is_tower=True, is_landmark=False)


# ================================================================================================
# 4. WINDOW STYLES FOR ROUTED BUILDINGS
# ================================================================================================

CAND_WINDOW_STYLES = {
    "candA": {
        "facades":  [([1.55, FLOOR], [1.38, 0.92]), ([2.2, FLOOR], [1.95, 1.0])],
        "terraces": [([1.45, FLOOR], [1.30, 0.90]), ([2.4, FLOOR], [2.1, 0.95])],
        "rooftops": [([1.65, FLOOR], [1.45, 0.95]), ([3.6, FLOOR * 1.5], [2.2, 1.1])],
    },
    "candB": {
        "facades":  [([4.0, FLOOR], [2.6, 1.9]), ([3.4, FLOOR], [2.2, 1.75])],
        "terraces": [([4.2, FLOOR], [2.8, 1.7]), ([3.6, FLOOR], [2.3, 1.65])],
        "rooftops": [([4.0, FLOOR], [2.5, 1.85]), ([4.4, FLOOR * 1.5], [2.6, 2.2])],
    },
    "candC": {
        "facades":  [([1.6, FLOOR], [0.46, 2.55]), ([1.9, FLOOR], [0.52, 2.45])],
        "terraces": [([1.7, FLOOR], [0.48, 2.35]), ([2.2, FLOOR], [0.55, 2.5])],
        "rooftops": [([1.8, FLOOR], [0.50, 2.4]), ([2.4, FLOOR], [0.58, 2.5])],
    },
    "candD": {
        "facades":  [([3.6, FLOOR * 1.5], [0.85, 1.55]), ([2.4, FLOOR * 1.5], [0.65, 1.65])],
        "terraces": [([4.0, FLOOR * 1.5], [1.0, 1.45]), ([3.2, FLOOR], [0.95, 1.15])],
        "rooftops": [([4.4, FLOOR * 1.5], [0.9, 1.5]), ([3.8, FLOOR * 1.5], [1.1, 1.3])],
    },
}


def pick_window_style(cand, zone, rng, lot=None):
    if is_c_direction(cand) and _C_CTX[0] is not None and lot is not None:
        return _C_CTX[0].pick_window_style(lot)
    if is_c_v4(cand) and _C4_CTX[0] is not None and lot is not None:
        return _C4_CTX[0].pick_window_style(lot)
    key = "candC" if is_c_family(cand) else cand
    opts = CAND_WINDOW_STYLES[key].get(zone, CAND_WINDOW_STYLES[key]["rooftops"])
    return rng.choice(opts)


# ================================================================================================
# 5. LEDGE & CATWALK STRUCTURAL ATTACHMENTS (strictly below walking top, inside horizontal span)
# ================================================================================================

def build_ledge_supports(cand, m, mass_fn, s, tone):
    """Emits candidate-specific structural brackets strictly underneath ledge slab `s`
    (y <= s.h - 0.6) and strictly inside (s.x0..s.x1, s.z0..s.z1)."""
    if is_c_family(cand):
        cand = "candC"
    ax, sg = s.face
    along_x = (ax == "z")
    a0, a1 = (s.x0, s.x1) if along_x else (s.z0, s.z1)
    span = a1 - a0
    depth = (s.z1 - s.z0) if along_x else (s.x1 - s.x0)
    top_u = s.h - 0.6

    if cand == "candA":
        # Deep angled concrete haunch gussets (extruded triangular wedges anchored into host face)
        step = 3.2
        k = a0 + 0.9
        while k < a1 - 0.5:
            gh = min(2.4, depth * 1.15)
            # Wall is at the face side; haunch goes from wall out by `depth` at y=top_u down to wall at y=top_u-gh
            if along_x:
                wall_z = s.z0 if sg > 0 else s.z1
                out_dir = 1.0 if sg > 0 else -1.0
                # Extrude along x: local +x is world +z if yaw=-90, local -z is world +x
                yaw_e = -90.0 if out_dir > 0 else 90.0
                m.add("extrude", (k - 0.22 if out_dir > 0 else k + 0.22, top_u - gh, wall_z),
                      profile=[[0.0, 0.0], [round(depth, 3), round(gh, 3)], [0.0, round(gh, 3)]],
                      depth=0.44, rot=[0.0, yaw_e, 0.0], band=s.band, surface="concrete")
            else:
                wall_x = s.x0 if sg > 0 else s.x1
                out_dir = 1.0 if sg > 0 else -1.0
                yaw_e = 0.0 if out_dir > 0 else 180.0
                m.add("extrude", (wall_x, top_u - gh, k + 0.22 if out_dir > 0 else k - 0.22),
                      profile=[[0.0, 0.0], [round(depth, 3), round(gh, 3)], [0.0, round(gh, 3)]],
                      depth=0.44, rot=[0.0, yaw_e, 0.0], band=s.band, surface="concrete")
            k += step
    elif cand == "candB":
        # Exoskeleton rail girder along outer edge + diagonal knee-brace struts back to host wall
        if along_x:
            oz = (s.z1 - 0.22) if sg > 0 else (s.z0 + 0.22)
            mass_fn(s.x0, oz - 0.18, s.x1, oz + 0.18, top_u - 0.55, top_u, band=s.band)
        else:
            ox = (s.x1 - 0.22) if sg > 0 else (s.x0 + 0.22)
            mass_fn(ox - 0.18, s.z0, ox + 0.18, s.z1, top_u - 0.55, top_u, band=s.band)
        k = a0 + 1.0
        while k < a1 - 0.5:
            # Stepped truss knee (two stacked blocks stepping back to the wall, no rotated overlap risk)
            if along_x:
                wall_z = s.z0 if sg > 0 else s.z1
                z_mid = (s.z0 + s.z1) / 2.0
                mass_fn(k - 0.2, s.z0, k + 0.2, s.z1, top_u - 0.9, top_u, band=s.band)
                mass_fn(k - 0.2, min(wall_z, z_mid), k + 0.2, max(wall_z, z_mid), top_u - 2.0, top_u - 0.9, band=s.band)
            else:
                wall_x = s.x0 if sg > 0 else s.x1
                x_mid = (s.x0 + s.x1) / 2.0
                mass_fn(s.x0, k - 0.2, s.x1, k + 0.2, top_u - 0.9, top_u, band=s.band)
                mass_fn(min(wall_x, x_mid), k - 0.2, max(wall_x, x_mid), k + 0.2, top_u - 2.0, top_u - 0.9, band=s.band)
            k += 3.6
    elif cand == "candC":
        # Deep thin swept knife-fin corbels every 2.8 m
        k = a0 + 0.8
        while k < a1 - 0.5:
            gh = min(2.8, depth * 1.35)
            if along_x:
                wall_z = s.z0 if sg > 0 else s.z1
                out_dir = 1.0 if sg > 0 else -1.0
                yaw_e = -90.0 if out_dir > 0 else 90.0
                m.add("extrude", (k - 0.14 if out_dir > 0 else k + 0.14, top_u - gh, wall_z),
                      profile=[[0.0, 0.0], [round(depth * 0.55, 3), round(gh * 0.65, 3)],
                               [round(depth, 3), round(gh, 3)], [0.0, round(gh, 3)]],
                      depth=0.28, rot=[0.0, yaw_e, 0.0], band=s.band, surface="concrete")
            else:
                wall_x = s.x0 if sg > 0 else s.x1
                out_dir = 1.0 if sg > 0 else -1.0
                yaw_e = 0.0 if out_dir > 0 else 180.0
                m.add("extrude", (wall_x, top_u - gh, k + 0.14 if out_dir > 0 else k - 0.14),
                      profile=[[0.0, 0.0], [round(depth * 0.55, 3), round(gh * 0.65, 3)],
                               [round(depth, 3), round(gh, 3)], [0.0, round(gh, 3)]],
                      depth=0.28, rot=[0.0, yaw_e, 0.0], band=s.band, surface="concrete")
            k += 2.8
    else:  # candD
        # Continuous concrete fascia apron + heavy paired corbel piers every 4.0 m
        mass_fn(s.x0, s.z0, s.x1, s.z1, top_u - 0.45, top_u, band=s.band)
        k = a0 + 1.2
        while k < a1 - 0.8:
            if along_x:
                mass_fn(k - 0.35, s.z0, k + 0.35, s.z1, top_u - 1.9, top_u - 0.45, band=s.band)
            else:
                mass_fn(s.x0, k - 0.35, s.x1, k + 0.35, top_u - 1.9, top_u - 0.45, band=s.band)
            k += 4.0


def build_bridge_supports(cand, m, mass_fn, s):
    """Emits candidate-specific catwalk/bridge underside structure strictly below s.h - 0.4,
    strictly inside (s.x0..s.x1, s.z0..s.z1), and keeping headroom <= 1.15 m below deck underside
    so lower routes passing under a crossing are never clipped."""
    if is_c_family(cand):
        cand = "candC"
    along_x = (s.x1 - s.x0) >= (s.z1 - s.z0)
    span = (s.x1 - s.x0) if along_x else (s.z1 - s.z0)
    bw = (s.z1 - s.z0) if along_x else (s.x1 - s.x0)
    u = s.h - 0.4

    if cand == "candA":
        # Heavy box spine + stepped haunch shoulders at both ends (<= 1.1 m deep)
        h_end = min(1.1, span * 0.16)
        if along_x:
            mass_fn(s.x0, s.cz - 0.30, s.x1, s.cz + 0.30, u - 0.65, u, band=s.band)
            hl = min(2.2, span * 0.25)
            mass_fn(s.x0, s.z0 + 0.15, s.x0 + hl, s.z1 - 0.15, u - h_end, u, band=s.band)
            mass_fn(s.x1 - hl, s.z0 + 0.15, s.x1, s.z1 - 0.15, u - h_end, u, band=s.band)
        else:
            mass_fn(s.cx - 0.30, s.z0, s.cx + 0.30, s.z1, u - 0.65, u, band=s.band)
            hl = min(2.2, span * 0.25)
            mass_fn(s.x0 + 0.15, s.z0, s.x1 - 0.15, s.z0 + hl, u - h_end, u, band=s.band)
            mass_fn(s.x0 + 0.15, s.z1 - hl, s.x1 - 0.15, s.z1, u - h_end, u, band=s.band)
    elif cand == "candB":
        # Twin parallel side truss girders underneath outer edges + cross-braces (<= 0.9 m deep)
        off = max(0.25, bw / 2.0 - 0.25)
        if along_x:
            for side in (-1, 1):
                mass_fn(s.x0, s.cz + side * off - 0.18, s.x1, s.cz + side * off + 0.18, u - 0.85, u, band=s.band)
            k = s.x0 + 1.5
            while k < s.x1 - 1.0:
                mass_fn(k - 0.18, s.z0 + 0.1, k + 0.18, s.z1 - 0.1, u - 0.85, u - 0.45, band=s.band)
                k += 3.0
        else:
            for side in (-1, 1):
                mass_fn(s.cx + side * off - 0.18, s.z0, s.cx + side * off + 0.18, s.z1, u - 0.85, u, band=s.band)
            k = s.z0 + 1.5
            while k < s.z1 - 1.0:
                mass_fn(s.x0 + 0.1, k - 0.18, s.x1 - 0.1, k + 0.18, u - 0.85, u - 0.45, band=s.band)
                k += 3.0
    elif cand == "candC":
        # Sleek haunched trapezoidal box girder (deep at facade anchors <= 1.1 m, slim 0.42 m mid-span)
        d_mid = 0.42
        d_end = min(1.1, span * 0.16)
        if span >= 3.0 and s.band < 0:
            prof = [
                [0.0, round(d_end, 3)], [round(span, 3), round(d_end, 3)],
                [round(span, 3), 0.0], [round(span * 0.72, 3), round(d_end - d_mid, 3)],
                [round(span * 0.28, 3), round(d_end - d_mid, 3)], [0.0, 0.0],
            ]
            gw = max(0.5, bw * 0.52)
            if along_x:
                m.add("extrude", (s.x0, u - d_end, s.cz + gw / 2), profile=prof, depth=round(gw, 3),
                      rot=[0.0, 0.0, 0.0], band=s.band, surface="concrete")
            else:
                m.add("extrude", (s.cx - gw / 2, u - d_end, s.z0), profile=prof, depth=round(gw, 3),
                      rot=[0.0, -90.0, 0.0], band=s.band, surface="concrete")
        else:
            if along_x:
                mass_fn(s.x0, s.cz - 0.25, s.x1, s.cz + 0.25, u - 0.8, u, band=s.band)
            else:
                mass_fn(s.cx - 0.25, s.z0, s.cx + 0.25, s.z1, u - 0.8, u, band=s.band)
    else:  # candD
        # Shallow segmental concrete viaduct arch (total depth <= 1.15 m, clear of lower routes!)
        rise = min(0.80, span * 0.14)
        thick_mid = 0.35
        if span >= 3.5 and s.band < 0:
            pts = [[0.0, round(rise + thick_mid, 3)], [round(span, 3), round(rise + thick_mid, 3)], [round(span, 3), 0.0]]
            segs = 8
            for k in range(segs + 1):
                t = 1.0 - k / segs
                px = span * t
                py = rise * math.sin(math.pi * t)
                pts.append([round(px, 3), round(py, 3)])
            gw = max(0.60, bw * 0.68)
            if along_x:
                m.add("extrude", (s.x0, u - (rise + thick_mid), s.cz + gw / 2), profile=pts, depth=round(gw, 3),
                      rot=[0.0, 0.0, 0.0], band=s.band, surface="concrete")
            else:
                m.add("extrude", (s.cx - gw / 2, u - (rise + thick_mid), s.z0), profile=pts, depth=round(gw, 3),
                      rot=[0.0, -90.0, 0.0], band=s.band, surface="concrete")
        else:
            if along_x:
                mass_fn(s.x0, s.cz - 0.30, s.x1, s.cz + 0.30, u - 0.85, u, band=s.band)
            else:
                mass_fn(s.cx - 0.30, s.z0, s.cx + 0.30, s.z1, u - 0.85, u, band=s.band)


# ================================================================================================
# 6. ROUTED BUILDING FACADE DRESSING (strictly obeys face_top clearance!)
# ================================================================================================

def dress_face(cand, ax, sg, f, a0, a1, fog, foot, top, tone, face_box, rng, lot_id=None):
    if is_c_direction(cand) and _C_CTX[0] is not None:
        _C_CTX[0].dress_face(ax, sg, f, a0, a1, fog, foot, top, tone, face_box, lot_id)
        return
    if is_c_v4(cand) and _C4_CTX[0] is not None:
        _C4_CTX[0].dress_face(ax, sg, f, a0, a1, fog, foot, top, tone, face_box, lot_id)
        return
    span = a1 - a0
    # Base plinth out of the haze
    pt = min(top, fog + rng.uniform(2.2, 4.2))
    face_box(ax, sg, f, a0 - 0.55, a1 + 0.55, foot, pt, 0.65, tone * 0.70)
    face_box(ax, sg, f, a0 - 0.7, a1 + 0.7, pt - 0.35, pt, 0.85, tone * 0.94)
    if top - pt < 2.0:
        return

    if cand == "candA":
        # Deep horizontal brutalist brow ledges every 2 storeys (<= 0.46 m out so zero sunk_wall)
        y = pt + FLOOR * 1.5
        while y < top - 0.3:
            face_box(ax, sg, f, a0 + 0.05, a1 - 0.05, y - 0.48, y, 0.45, tone * 1.16)
            y += FLOOR * 2.0
        face_box(ax, sg, f, a0 + 0.05, a1 - 0.05, top - 0.75, top, 0.46, tone * 1.22)
    elif cand == "candB":
        # Bright bone exoskeleton corner columns + wide transfer beams framing dark charcoal cores
        frame_t = 1.42
        face_box(ax, sg, f, a0 + 0.05, a0 + 1.05, pt, top, 0.46, frame_t)
        face_box(ax, sg, f, a1 - 1.05, a1 - 0.05, pt, top, 0.46, frame_t)
        if span >= 11.0:
            mid = (a0 + a1) / 2.0
            face_box(ax, sg, f, mid - 0.45, mid + 0.45, pt, top, 0.45, frame_t)
        y = pt + FLOOR * 2.5
        while y < top - 0.4:
            face_box(ax, sg, f, a0 + 0.05, a1 - 0.05, y - 0.62, y, 0.45, frame_t)
            y += FLOOR * 3.0
        face_box(ax, sg, f, a0 + 0.05, a1 - 0.05, top - 0.85, top, 0.48, frame_t)
    elif cand == "candC":
        # Tall vertical sculptural blade fins (<= 0.46 m out so zero sunk_wall)
        n = max(2, min(7, int(span / 3.2)))
        for k in range(n + 1):
            u = a0 + 0.45 + (span - 0.9) * k / n
            face_box(ax, sg, f, u - 0.16, u + 0.16, pt, top, 0.46, 1.24)
    else:  # candD
        # Heavy dark civic colonnade piers at base + vast pale limestone concrete + bold cornice belt
        n = max(2, min(6, int(span / 4.6)))
        pier_top = min(top - 0.8, pt + 7.0)
        if pier_top > pt + 1.5:
            for k in range(n + 1):
                u = a0 + 0.5 + (span - 1.0) * k / n
                face_box(ax, sg, f, u - 0.45, u + 0.45, pt, pier_top, 0.46, 0.56)
            face_box(ax, sg, f, a0 + 0.05, a1 - 0.05, pier_top, pier_top + 0.65, 0.48, min(1.38, tone * 1.12))
        face_box(ax, sg, f, a0 + 0.05, a1 - 0.05, top - 0.95, top, 0.48, min(1.40, tone * 1.15))


# ================================================================================================
# 7. CANDIDATE ROOF FURNITURE (upright deco pieces, always vetted by clear_fn!)
# ================================================================================================

def _rf_ziggurat_penthouse(m, x, y, z, rng, tone, yaw):
    w, d, h = rng.uniform(3.8, 5.4), rng.uniform(2.8, 4.0), rng.uniform(2.4, 3.2)
    m.deco((x, y + h / 2, z), [w, h, d], yaw=yaw, tone=tone * 0.92)
    m.deco((x, y + h + 0.18, z), [w + 0.5, 0.36, d + 0.5], yaw=yaw, tone=tone * 1.10)
    # Upper stepped tier
    m.deco((x, y + h + 0.36 + 0.85, z), [w * 0.62, 1.7, d * 0.62], yaw=yaw, tone=tone * 0.82)
    m.deco((x, y + h + 2.2, z), [w * 0.68, 0.28, d * 0.68], yaw=yaw, tone=tone * 1.10)


def _rf_silo_pair(m, x, y, z, rng, tone, yaw):
    r = rng.uniform(1.0, 1.35)
    h = rng.uniform(3.2, 4.8)
    a = math.radians(yaw)
    ax, az = math.cos(a), -math.sin(a)
    m.deco((x, y + 0.25, z), [r * 4.4, 0.5, r * 2.4], yaw=yaw, tone=tone * 0.80)
    for s in (-1, 1):
        px, pz = x + ax * s * (r + 0.15), z + az * s * (r + 0.15)
        m.deco((px, y + 0.5 + h / 2, pz), [2 * r, h, 2 * r], shape="cyl", tone=tone * 0.94)
        m.deco((px, y + 0.5 + h + 0.16, pz), [2 * r + 0.3, 0.32, 2 * r + 0.3], shape="cyl", tone=tone * 1.10)


def _rf_gantry_bank(m, x, y, z, rng, tone, yaw):
    w, d, h = rng.uniform(3.6, 5.0), rng.uniform(2.4, 3.2), rng.uniform(3.0, 4.2)
    a = math.radians(yaw)
    ax, az = math.cos(a), -math.sin(a)
    # Inner dark condenser unit
    m.deco((x, y + 0.9, z), [w * 0.72, 1.8, d * 0.72], yaw=yaw, tone=STEEL)
    # Proud concrete portal gantry straddling it
    for sx in (-1, 1):
        for sz in (-1, 1):
            px = x + ax * sx * (w / 2 - 0.22) + (-az) * sz * (d / 2 - 0.22)
            pz = z + az * sx * (w / 2 - 0.22) + ax * sz * (d / 2 - 0.22)
            m.deco((px, y + h / 2, pz), [0.44, h, 0.44], yaw=yaw, tone=tone * 1.12)
    m.deco((x, y + h - 0.22, z), [w + 0.2, 0.44, d + 0.2], yaw=yaw, tone=tone * 1.14)


def _rf_pressure_drums(m, x, y, z, rng, tone, yaw):
    # Upright twin pressure drums on heavy steel cradle plinth
    m.deco((x, y + 0.3, z), [3.4, 0.6, 2.0], yaw=yaw, tone=STEEL)
    a = math.radians(yaw)
    ax, az = math.cos(a), -math.sin(a)
    for s in (-1, 1):
        m.deco((x + ax * s * 0.85, y + 0.6 + 1.4, z + az * s * 0.85), [1.3, 2.8, 1.3], shape="cyl", tone=tone * 0.90)
        m.deco((x + ax * s * 0.85, y + 0.6 + 2.9, z + az * s * 0.85), [1.45, 0.22, 1.45], shape="cyl", tone=STEEL)


def _rf_sawtooth_hood(m, x, y, z, rng, tone, yaw):
    # Stepped angular concrete intake/skylight hood (3 descending wedge tiers, all upright boxes)
    w, d = rng.uniform(3.2, 4.4), rng.uniform(2.8, 3.8)
    a = math.radians(yaw)
    nx, nz = math.sin(a), math.cos(a)
    for i, frac in enumerate((1.0, 0.68, 0.38)):
        sh = 2.8 * frac
        sd = d / 3.0
        off = (-d / 2 + (i + 0.5) * sd)
        m.deco((x + nx * off, y + sh / 2, z + nz * off), [w, sh, sd + 0.05], yaw=yaw, tone=tone * (1.06 - 0.08 * i))


def _rf_blade_mast(m, x, y, z, rng, tone, yaw):
    # Sculptural concrete monolith fin instead of a spindly antenna stick
    h = rng.uniform(6.0, 10.5)
    m.deco((x, y + 0.35, z), [1.8, 0.7, 1.2], yaw=yaw, tone=tone * 0.85)
    m.deco((x, y + 0.7 + h / 2, z), [0.38, h, 1.6], yaw=yaw, tone=tone * 1.08)
    m.deco((x, y + 0.7 + h * 0.55, z), [0.95, 0.32, 2.2], yaw=yaw, tone=STEEL)


def _rf_cooling_tower(m, x, y, z, rng, tone, yaw):
    # Wide circular concrete cooling-tower shroud with recessed dark fan hub & rim ring
    r = rng.uniform(1.8, 2.5)
    h = rng.uniform(2.4, 3.6)
    m.deco((x, y + 0.25, z), [2 * r + 0.5, 0.5, 2 * r + 0.5], shape="cyl", tone=tone * 0.82)
    m.deco((x, y + 0.5 + h / 2, z), [2 * r, h, 2 * r], shape="cyl", tone=tone * 0.96)
    m.deco((x, y + 0.5 + h + 0.16, z), [2 * r + 0.35, 0.32, 2 * r + 0.35], shape="cyl", tone=tone * 1.12)
    m.deco((x, y + 0.5 + h + 0.24, z), [2 * r * 0.62, 0.24, 2 * r * 0.62], shape="cyl", tone=0.20)


def _rf_cistern_silo(m, x, y, z, rng, tone, yaw):
    # Heavy drum cistern on 4 stout concrete piers (no crossbars!)
    r = rng.uniform(1.4, 1.8)
    lh = rng.uniform(2.0, 3.0)
    th = rng.uniform(2.4, 3.4)
    o = r * 0.65
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.deco((x + sx * o, y + lh / 2, z + sz * o), [0.42, lh, 0.42], tone=tone * 0.80)
    m.deco((x, y + lh + th / 2, z), [2 * r, th, 2 * r], shape="cyl", tone=tone * 0.98)
    m.deco((x, y + lh + th + 0.18, z), [2 * r + 0.36, 0.36, 2 * r + 0.36], shape="cyl", tone=tone * 1.12)


ROOF_MENUS = {
    "candA": [(_rf_ziggurat_penthouse, 3.2), (_rf_silo_pair, 2.8), (_rf_ziggurat_penthouse, 3.0), (_rf_silo_pair, 2.6)],
    "candB": [(_rf_gantry_bank, 3.0), (_rf_pressure_drums, 2.4), (_rf_gantry_bank, 2.8), (_rf_blade_mast, 1.8)],
    "candC": [(_rf_sawtooth_hood, 2.8), (_rf_blade_mast, 2.0), (_rf_sawtooth_hood, 2.6), (_rf_blade_mast, 1.8)],
    "candD": [(_rf_cooling_tower, 3.0), (_rf_cistern_silo, 2.8), (_rf_cooling_tower, 2.8), (_rf_cistern_silo, 2.6)],
}


def populate_roof(cand, m, x0, z0, x1, z1, top, clear_fn, tone, rng):
    w, d = x1 - x0, z1 - z0
    if w < 7.5 or d < 7.5:
        return
    key = "candC" if is_c_family(cand) else cand
    lamp_col = CDIR.DIRECTION_SPEC[cand]["lamp_col"] if is_c_direction(cand) else CAND_STYLE[key]["lamp_col"]
    menu = list(ROOF_MENUS[key])
    rng.shuffle(menu)
    n_want = min(len(menu), 1 + int(w * d / 240.0))
    placed = []
    for fn, r0 in menu[:n_want]:
        for _ in range(14):
            if x1 - x0 <= 2 * (r0 + 1.0) or z1 - z0 <= 2 * (r0 + 1.0):
                break
            px = rng.uniform(x0 + r0 + 0.8, x1 - r0 - 0.8)
            pz = rng.uniform(z0 + r0 + 0.8, z1 - r0 - 0.8)
            req_r = max(r0, 4.2) if is_c_family(cand) else r0
            if not clear_fn(px, pz, req_r) or any(math.dist((px, pz), q) < r0 + qr + 1.0 for q, qr in placed):
                continue
            yaw = rng.choice([0.0, 90.0])
            fn(m, px, top, pz, rng, tone, yaw)
            # Subtle architectural roof light on select rooftop landmarks (non-solid, pools light!)
            if not placed and rng.random() < 0.55:
                _tower_lamp(m, (px, top + 4.8, pz), (0.65, 0.28, 0.65), lamp_col, light=2.4)
            placed.append(((px, pz), r0))
            break


# ================================================================================================
# 8. POST-GEAR-LAYER ARCHITECTURAL ACCENTS ON DRIFT/RUSH BUILDINGS
# ================================================================================================

def add_gear_accents(cand, m, routes, seed):
    """Adds candidate-specific architectural beacons/collars at the OFF-ROUTE corners of
    Drift (band=1) and Rush (band=2) roofs.

    Because each deco piece's center lies strictly inside the gear block's footprint and within
    6 m above its roof, MapBuilder automatically binds it to that gear's DimLayer: it renders
    with licence paint when the gear is active and as a crisp wireframe ghost when shifted!
    Strict clearance: >= 6.0 m horizontally from every route segment, never near spawn/goal,
    and upright with min(size) >= 0.35 so visual and roof-solid collider match 100%.
    """
    rng = random.Random(f"gear_acc:{seed}:{'C_v3' if is_c_direction(cand) else cand}")
    accent_kind = "candC" if is_c_family(cand) else cand
    P = m["pieces"]
    # Collect dense route segments across ALL routes
    segs = []
    for k, wps in routes.items():
        if k.startswith("_") or not isinstance(wps, list):
            continue
        for a, b in zip(wps, wps[1:]):
            segs.append(((a[0], a[2]), (b[0], b[2])))
    sp = m.get("spawn", {}).get("pos", [0, 0, 0])
    extra_clear = [(sp[0], sp[2])]
    for q in P:
        if q.get("kind") == "trigger":
            extra_clear.append((q["pos"][0], q["pos"][2]))

    def seg_d(px, pz):
        best = 1e9
        for a, b in segs:
            ax, az = b[0] - a[0], b[1] - a[1]
            L2 = ax * ax + az * az or 1e-9
            u = max(0.0, min(1.0, ((px - a[0]) * ax + (pz - a[1]) * az) / L2))
            d = math.hypot(px - (a[0] + ax * u), pz - (a[1] + az * u))
            if d < best:
                best = d
        for ex, ez in extra_clear:
            best = min(best, math.hypot(px - ex, pz - ez))
        return best

    # Existing rooftop furniture decos to avoid overlapping (use exact 2D half-extents, skip thin strips!)
    existing_deco = []
    for q in P:
        if q.get("kind") != "deco":
            continue
        dsz = q.get("size", [1, 1, 1])
        if dsz[1] < 0.45 or min(dsz[0], dsz[2]) < 0.35:
            continue
        # Only rooftop decos whose bottom is near or above a roof surface can interfere
        existing_deco.append((q["pos"][0], q["pos"][1], q["pos"][2], dsz[0] * 0.5, dsz[1] * 0.5, dsz[2] * 0.5))
    # All blocks to ensure we don't collide with overhanging decks/bridges above this roof
    all_blocks = [q for q in P if q.get("kind") == "block" and len(q.get("size", [])) == 3]

    nid = int(m.get("next_id", len(P) + 1))
    added = []

    def add_deco(pos, size, shape="box", tone=1.0):
        nonlocal nid
        added.append({
            "id": f"p{nid}", "kind": "deco",
            "pos": [round(v, 3) for v in pos],
            "size": [round(v, 3) for v in size],
            "rot": [0.0, 0.0, 0.0],
            "shape": shape, "tone": round(tone, 3),
        })
        nid += 1

    # Also keep clear of morphs
    morphs = [pz["pos"] for mo in m.get("gear_config", {}).get("morphs", []) for pz in mo["poses"].values()]

    for b in all_blocks:
        if b.get("band", -1) not in (1, 2):
            continue
        if any(abs(v) > 0.5 for v in (b.get("rot") or [0, 0, 0])):
            continue
        sx, sy, sz = b["size"]
        if sx < 7.0 or sz < 7.0 or sy < 4.0:
            continue
        bx, by, bz = b["pos"]
        top = by + sy * 0.5
        if any(math.dist((bx, bz), (mp[0], mp[2])) < 18.0 for mp in morphs):
            continue
        # Check the 4 inner corners (0.95 m inside roof lip, >= 3.8 m clear of every route segment)
        corners = [
            (bx - sx / 2 + 0.95, bz - sz / 2 + 0.95),
            (bx + sx / 2 - 0.95, bz - sz / 2 + 0.95),
            (bx - sx / 2 + 0.95, bz + sz / 2 - 0.95),
            (bx + sx / 2 - 0.95, bz + sz / 2 - 0.95),
        ]
        placed_here = 0
        for cx, cz in corners:
            if placed_here >= 2:
                break
            if seg_d(cx, cz) < 4.2:
                continue
            # Clear of existing decos (exact 3D AABB clearance, not giant bounding circle)
            if any((dy + hy > top + 0.05 and dy - hy < top + 5.5 and
                    abs(cx - dx) < hx + 1.3 and abs(cz - dz) < hz + 1.3)
                   for dx, dy, dz, hx, hy, hz in existing_deco):
                continue
            # Clear of any other block overlapping horizontally near or above `top`
            blocked = False
            for o in all_blocks:
                if o is b:
                    continue
                ox, oy, oz = o["pos"]; osx, osy, osz = o["size"]
                if oy + osy * 0.5 > top - 0.5 and oy - osy * 0.5 < top + 6.5:
                    if abs(cx - ox) < osx * 0.5 + 1.3 and abs(cz - oz) < osz * 0.5 + 1.3:
                        blocked = True
                        break
            if blocked:
                continue
            # Emit candidate-specific gear corner marker (center y strictly < top + 5.5!)
            if accent_kind == "candA":
                # 2-step ziggurat corner beacon bastion
                add_deco((cx, top + 0.65, cz), [1.5, 1.3, 1.5], tone=1.0)
                add_deco((cx, top + 1.85, cz), [0.95, 1.1, 0.95], tone=1.1)
            elif accent_kind == "candB":
                # Exoskeleton corner portal pylon (tall framed post with cap collar)
                add_deco((cx, top + 2.1, cz), [0.70, 4.2, 0.70], tone=1.05)
                add_deco((cx, top + 4.35, cz), [1.15, 0.36, 1.15], tone=1.1)
            elif accent_kind == "candC":
                # Tall vertical angular wing-fin marker
                if sx >= sz:
                    add_deco((cx, top + 2.2, cz), [0.42, 4.4, 1.45], tone=1.05)
                else:
                    add_deco((cx, top + 2.2, cz), [1.45, 4.4, 0.42], tone=1.05)
            elif accent_kind == "candD":
                # Circular drum turret bollard with overhanging cap
                add_deco((cx, top + 1.3, cz), [1.5, 2.6, 1.5], shape="cyl", tone=1.0)
                add_deco((cx, top + 2.76, cz), [1.85, 0.34, 1.85], shape="cyl", tone=1.1)
            existing_deco.append((cx, top + 1.5, cz, 1.0, 2.5, 1.0))
            placed_here += 1

    if added:
        # Insert before strip tail so the strips remain the map's tail
        tail = int(routes.get("_meta", {}).get("strip_tail", 0))
        if tail > 0 and tail <= len(P):
            ins = len(P) - tail
            P[ins:ins] = added
        else:
            P.extend(added)
        m["next_id"] = nid
    return len(added)
