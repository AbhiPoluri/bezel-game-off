"""Generate original, metered technical reference sheets for Courier V2 (AnyMachine Step 1 & 2).

Outputs under qa/out/courier_v2/sheets/:
  - sheet_01_six_views.png       : Six-side orthographic turnaround (Front, Left, Back, Right, Top, Bottom)
  - sheet_02_hands_arms.png      : 6-panel construction close-up sheet for Hands, Watch-Dock & Forearms
  - sheet_03_shoes_legs_body.png : 6-panel construction close-up sheet for Sneakers, Legs, Torso & Head

Zero external generation services. Purely original Bezel runner design locked to the 48-bone rig.
"""
import math
import os
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = "qa/out/courier_v2/sheets"
os.makedirs(OUT_DIR, exist_ok=True)

# Bezel Design-System Palette (sRGB 0..255)
C_BG       = (44, 47, 56)
C_PANEL    = (54, 58, 68)
C_GRID     = (66, 71, 83)
C_BORDER   = (88, 94, 108)
C_TEXT     = (226, 228, 234)
C_MUTED    = (156, 162, 176)

C_BONE     = (230, 228, 222)
C_BONE_SH  = (194, 192, 186)
C_CONCRETE = (148, 152, 162)
C_GRAPHITE = (58, 63, 76)
C_INK      = (28, 30, 38)
C_INK_DEEP = (12, 13, 18)
C_VISOR    = (14, 18, 26)
C_VISOR_HI = (110, 128, 150)
C_STILL    = (126, 232, 220)
C_DRIFT    = (255, 210, 31)
C_RUSH     = (143, 85, 255)
C_REDLINE  = (224, 26, 43)


def get_font(size):
    for p in (
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
    ):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


F_TITLE = get_font(26)
F_HEAD  = get_font(18)
F_LABEL = get_font(14)
F_SMALL = get_font(12)


def draw_grid(d, x0, y0, w, h, step=40):
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=C_PANEL, outline=C_BORDER, width=2)
    for x in range(x0 + step, x0 + w, step):
        d.line([(x, y0), (x, y0 + h)], fill=C_GRID, width=1)
    for y in range(y0 + step, y0 + h, step):
        d.line([(x0, y), (x0 + w, y)], fill=C_GRID, width=1)


def poly(d, pts, fill, outline=C_INK_DEEP, width=2):
    d.polygon(pts, fill=fill, outline=outline)
    if width > 1:
        d.line(pts + [pts[0]], fill=outline, width=width, joint="curve")


def rect(d, p0, p1, fill=None, outline=None, width=1):
    x0, x1 = min(p0[0], p1[0]), max(p0[0], p1[0])
    y0, y1 = min(p0[1], p1[1]), max(p0[1], p1[1])
    d.rectangle([x0, y0, x1, y1], fill=fill, outline=outline, width=width)


def draw_orthographic_figure(d, cx, y_ground, scale, view="front"):
    """Draw exact 1:1 metre orthographic silhouette + real panel-gap shell layout."""
    def P(x_m, z_m):
        return (cx + x_m * scale, y_ground - z_m * scale)

    if view in ("front", "back"):
        sgn_l = 1.0 if view == "front" else -1.0  # +X is character Left; in front view (+X is right of image? Let's put Left on viewer-right in front, viewer-left in back)
        # Convention: Front view faces viewer -> character Left (+X) is on viewer's RIGHT (+px)
        # Back view faces away -> character Left (+X) is on viewer's LEFT (-px)
        lx_s = 1.0 if view == "front" else -1.0

        # Inner dark woven endosuit torso silhouette (feminine hourglass athletic profile)
        torso_inner = [
            P(-0.044, 1.448), P(-0.068, 1.422), P(-0.148, 1.370), P(-0.146, 1.300),
            P(-0.124, 1.210), P(-0.092, 1.080), P(-0.088, 1.020), P(-0.118, 0.955),
            P(-0.145, 0.898), P(-0.128, 0.840), P(-0.050, 0.798),
            P( 0.050, 0.798), P( 0.128, 0.840), P( 0.145, 0.898), P( 0.118, 0.955),
            P( 0.088, 1.020), P( 0.092, 1.080), P( 0.124, 1.210), P( 0.146, 1.300),
            P( 0.148, 1.370), P( 0.068, 1.422), P( 0.044, 1.448),
        ]
        poly(d, torso_inner, C_INK, C_INK_DEEP, 2)

        # Neck column + clavicle collar
        poly(d, [P(-0.038, 1.512), P(0.038, 1.512), P(0.045, 1.442), P(-0.045, 1.442)], C_GRAPHITE, C_INK_DEEP, 2)
        d.line([P(-0.038, 1.460), P(0.038, 1.460)], fill=C_INK_DEEP, width=3)

        # Upper chest / scapular Bone shell plate (separate floating armor panel!)
        chest_plate = [
            P(-0.116, 1.396), P(-0.148, 1.366), P(-0.144, 1.295), P(-0.122, 1.195),
            P(-0.080, 1.158), P(0.0, 1.148), P(0.080, 1.158),
            P(0.122, 1.195), P(0.144, 1.295), P(0.148, 1.366), P(0.116, 1.396),
            P(0.064, 1.404), P(0.0, 1.394), P(-0.064, 1.404),
        ]
        poly(d, chest_plate, C_BONE, C_INK_DEEP, 2)
        # Center split panel gap on chest/back
        d.line([P(0.0, 1.394), P(0.0, 1.148)], fill=C_INK_DEEP, width=2)
        # Iliac hip shell panels (floating Concrete/Graphite trim over Ink pelvis)
        for s in (-1, 1):
            poly(d, [P(s * 0.065, 0.968), P(s * 0.124, 0.950), P(s * 0.146, 0.900),
                     P(s * 0.130, 0.870), P(s * 0.072, 0.910)], C_GRAPHITE, C_INK_DEEP, 2)

        if view == "front":
            # 4-band sternum micro-telemetry housing
            d.rectangle([P(-0.038, 1.352), P(0.038, 1.324)], fill=C_INK_DEEP, outline=C_GRAPHITE, width=2)
            for i, col in enumerate((C_STILL, C_DRIFT, C_RUSH, C_REDLINE)):
                bx = -0.028 + i * 0.017
                bh = 0.010 + i * 0.003
                d.rectangle([P(bx, 1.328 + bh), P(bx + 0.010, 1.328)], fill=col)
        else:
            # 270-degree recessed dorsal Bezel dial ring
            r_o, r_i = 0.062 * scale, 0.044 * scale
            bc = P(0.0, 1.295)
            d.arc([bc[0] - r_o, bc[1] - r_o, bc[0] + r_o, bc[1] + r_o], 135, 405, fill=C_GRAPHITE, width=10)
            for i, col in enumerate((C_STILL, C_DRIFT, C_RUSH, C_REDLINE)):
                a0 = 148 + i * 62
                d.arc([bc[0] - r_o + 2, bc[1] - r_o + 2, bc[0] + r_o - 2, bc[1] + r_o - 2],
                      a0, a0 + 46, fill=col, width=5)

        # Head (sleek sculpted feminine aero-shell + wraparound visor)
        head_pts = [
            P(0.0, 1.703), P(-0.046, 1.690), P(-0.076, 1.655), P(-0.083, 1.600),
            P(-0.078, 1.555), P(-0.056, 1.515), P(-0.026, 1.490), P(0.0, 1.486),
            P(0.026, 1.490), P(0.056, 1.515), P(0.078, 1.555), P(0.083, 1.600),
            P(0.076, 1.655), P(0.046, 1.690),
        ]
        poly(d, head_pts, C_BONE, C_INK_DEEP, 2)
        # Jaw graphite shell
        poly(d, [P(-0.066, 1.536), P(-0.052, 1.510), P(0.0, 1.486), P(0.052, 1.510), P(0.066, 1.536), P(0.0, 1.524)],
             C_GRAPHITE, C_INK_DEEP, 2)
        if view == "front":
            # Panoramic wraparound obsidian visor + machined gasket
            poly(d, [P(-0.076, 1.628), P(0.0, 1.620), P(0.076, 1.628),
                     P(0.074, 1.572), P(0.0, 1.548), P(-0.074, 1.572)], C_VISOR, C_GRAPHITE, 3)
            d.line([P(-0.056, 1.612), P(0.032, 1.606)], fill=C_VISOR_HI, width=2)
            d.rectangle([P(-0.011, 1.646), P(0.011, 1.638)], fill=C_STILL)
        else:
            d.line([P(0.0, 1.702), P(0.0, 1.530)], fill=C_INK_DEEP, width=2)
        # Temple bezel pips
        for s_char in (1, -1):
            px_s = s_char * lx_s
            col = C_STILL if s_char > 0 else C_REDLINE
            d.rectangle([P(px_s * 0.082 - 0.004, 1.604), P(px_s * 0.082 + 0.004, 1.580)], fill=col)

        # Arms (Left = +1 character X, Right = -1 character X)
        for s_char in (1, -1):
            ax = s_char * lx_s * 0.190
            out = s_char * lx_s
            acc = C_STILL if s_char > 0 else C_REDLINE
            # Inner dark arm core
            poly(d, [P(ax - 0.036, 1.390), P(ax + 0.036, 1.390), P(ax + 0.032, 1.100),
                     P(ax + 0.028, 0.855), P(ax - 0.028, 0.855), P(ax - 0.032, 1.100)], C_INK, C_INK_DEEP, 2)
            # Deltoid Bone cap
            poly(d, [P(ax - out * 0.034, 1.402), P(ax + out * 0.044, 1.376), P(ax + out * 0.044, 1.304),
                     P(ax - out * 0.036, 1.326)], C_BONE, C_INK_DEEP, 2)
            d.rectangle([P(ax + out * 0.040 - 0.004, 1.360), P(ax + out * 0.040 + 0.004, 1.348)], fill=acc)
            # Elbow condyle hinge band
            d.rectangle([P(ax - 0.033, 1.112), P(ax + 0.033, 1.088)], fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
            # Flared split forearm gauntlet (dorsal Bone shell)
            poly(d, [P(ax - out * 0.032, 1.028), P(ax + out * 0.046, 1.048), P(ax + out * 0.044, 0.922),
                     P(ax - out * 0.030, 0.920)], C_BONE, C_INK_DEEP, 2)
            # Accent wrist bezel ring + watch-dock collar (Z=0.855..0.903, r=0.027m)
            d.rectangle([P(ax - 0.031, 0.916), P(ax + 0.031, 0.904)], fill=acc, outline=C_INK_DEEP, width=1)
            d.rectangle([P(ax - 0.027, 0.902), P(ax + 0.027, 0.856)], fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
            # Sculpted seamless hand + Bone fingers
            poly(d, [P(ax - 0.017, 0.854), P(ax + 0.017, 0.854), P(ax + 0.018, 0.768), P(ax - 0.015, 0.768)],
                 C_GRAPHITE, C_INK_DEEP, 2)
            poly(d, [P(ax - 0.012, 0.768), P(ax + 0.014, 0.768), P(ax + 0.010, 0.675), P(ax - 0.009, 0.675)],
                 C_BONE, C_INK_DEEP, 2)

        # Legs + Multi-part Technical Sneakers
        for s_char in (1, -1):
            lx = s_char * lx_s * 0.090
            out = s_char * lx_s
            acc = C_STILL if s_char > 0 else C_REDLINE
            k_acc = C_DRIFT if s_char > 0 else C_RUSH
            # Thigh Bone shell (feminine sculpted quad/outer sweep)
            poly(d, [P(lx - out * 0.068, 0.840), P(lx + out * 0.080, 0.865),
                     P(lx + out * 0.076, 0.750), P(lx + out * 0.050, 0.506),
                     P(lx - out * 0.044, 0.506), P(lx - out * 0.066, 0.740)], C_BONE, C_INK_DEEP, 2)
            # Knee joint pocket + patella shield
            poly(d, [P(lx - 0.044, 0.504), P(lx + 0.046, 0.504), P(lx + 0.044, 0.440), P(lx - 0.042, 0.440)],
                 C_INK, C_INK_DEEP, 2)
            if view == "front":
                poly(d, [P(lx - 0.028, 0.494), P(lx + 0.028, 0.494), P(lx + 0.024, 0.448), P(lx - 0.024, 0.448)],
                     C_GRAPHITE, C_INK_DEEP, 2)
            d.ellipse([P(lx + out * 0.042 - 0.008, 0.480), P(lx + out * 0.042 + 0.008, 0.464)],
                      outline=k_acc, width=3)
            # Sculpted asymmetric Graphite calf shell
            poly(d, [P(lx - out * 0.042, 0.438), P(lx + out * 0.046, 0.438),
                     P(lx + out * 0.052, 0.325), P(lx + out * 0.032, 0.120),
                     P(lx - out * 0.028, 0.120), P(lx - out * 0.046, 0.300)], C_GRAPHITE, C_INK_DEEP, 2)
            # Ankle accent band
            d.rectangle([P(lx - 0.030, 0.118), P(lx + 0.030, 0.104)], fill=acc, outline=C_INK_DEEP, width=1)
            # Sneaker (multi-part bootie + Bone upper + midsole + outsole + heel stabilizer)
            poly(d, [P(lx - 0.042, 0.104), P(lx + 0.042, 0.104), P(lx + 0.052, 0.032), P(lx - 0.052, 0.032)],
                 C_BONE, C_INK_DEEP, 2)
            poly(d, [P(lx - 0.054, 0.034), P(lx + 0.054, 0.034), P(lx + 0.056, 0.012), P(lx - 0.056, 0.012)],
                 C_CONCRETE, C_INK_DEEP, 2)
            poly(d, [P(lx - 0.055, 0.012), P(lx + 0.055, 0.012), P(lx + 0.053, 0.0), P(lx - 0.053, 0.0)],
                 C_INK, C_INK_DEEP, 2)
            if view == "back":
                d.rectangle([P(lx - 0.044, 0.060), P(lx + 0.044, 0.038)], fill=acc, outline=C_INK_DEEP, width=2)
            else:
                poly(d, [P(lx - 0.036, 0.052), P(lx + 0.036, 0.052), P(lx + 0.046, 0.020), P(lx - 0.046, 0.020)],
                     C_INK, C_INK_DEEP, 2)

    elif view in ("left", "right"):
        # Left view looks at character's Left (+X) side -> Front (-Y) is to the LEFT (-px)!
        # Right view looks at character's Right (-X) side -> Front (-Y) is to the RIGHT (+px)!
        f_sgn = -1.0 if view == "left" else 1.0
        acc = C_STILL if view == "left" else C_REDLINE
        k_acc = C_DRIFT if view == "left" else C_RUSH

        # Torso S-curve (feminine bust forward, lumbar hollow, gluteal curve back)
        torso_side = [
            P(f_sgn * -0.042, 1.448), P(f_sgn * 0.042, 1.448),
            P(f_sgn * 0.095, 1.360), P(f_sgn * 0.112, 1.285), P(f_sgn * 0.090, 1.180),
            P(f_sgn * 0.070, 1.035), P(f_sgn * 0.088, 0.905), P(f_sgn * 0.060, 0.805),
            P(f_sgn * -0.070, 0.815), P(f_sgn * -0.114, 0.895), P(f_sgn * -0.076, 1.035),
            P(f_sgn * -0.092, 1.190), P(f_sgn * -0.104, 1.320), P(f_sgn * -0.082, 1.395),
        ]
        poly(d, torso_side, C_INK, C_INK_DEEP, 2)
        # Upper Bone chest/back shell plates
        poly(d, [P(f_sgn * 0.092, 1.368), P(f_sgn * 0.114, 1.285), P(f_sgn * 0.086, 1.168),
                 P(f_sgn * -0.086, 1.168), P(f_sgn * -0.104, 1.320), P(f_sgn * -0.076, 1.395),
                 P(f_sgn * 0.060, 1.398)], C_BONE, C_INK_DEEP, 2)
        # Neck + Head profile
        poly(d, [P(f_sgn * -0.040, 1.512), P(f_sgn * 0.040, 1.512), P(f_sgn * 0.042, 1.442), P(f_sgn * -0.042, 1.442)],
             C_GRAPHITE, C_INK_DEEP, 2)
        poly(d, [P(f_sgn * 0.010, 1.703), P(f_sgn * 0.078, 1.662), P(f_sgn * 0.100, 1.608),
                 P(f_sgn * 0.096, 1.552), P(f_sgn * 0.068, 1.500), P(f_sgn * 0.016, 1.486),
                 P(f_sgn * -0.066, 1.512), P(f_sgn * -0.110, 1.585), P(f_sgn * -0.108, 1.652),
                 P(f_sgn * -0.056, 1.696)], C_BONE, C_INK_DEEP, 2)
        # Visor profile
        poly(d, [P(f_sgn * 0.098, 1.628), P(f_sgn * 0.102, 1.560), P(f_sgn * 0.036, 1.576), P(f_sgn * 0.034, 1.628)],
             C_VISOR, C_GRAPHITE, 2)
        # Temple 270-degree bezel ring
        tc = P(f_sgn * -0.008, 1.592)
        r_t = 0.018 * scale
        d.arc([tc[0] - r_t, tc[1] - r_t, tc[0] + r_t, tc[1] + r_t], 40, 310, fill=acc, width=3)

        # Leg profile (sculpted quad + asymmetric calf + technical sneaker)
        poly(d, [P(f_sgn * 0.080, 0.855), P(f_sgn * 0.076, 0.690), P(f_sgn * 0.054, 0.506),
                 P(f_sgn * -0.050, 0.506), P(f_sgn * -0.084, 0.760), P(f_sgn * -0.072, 0.860)],
             C_BONE, C_INK_DEEP, 2)
        d.line([P(0.0, 0.835), P(0.0, 0.515)], fill=C_GRAPHITE, width=3)
        poly(d, [P(f_sgn * 0.052, 0.504), P(f_sgn * 0.050, 0.440), P(f_sgn * -0.048, 0.440), P(f_sgn * -0.048, 0.504)],
             C_INK, C_INK_DEEP, 2)
        kc = P(f_sgn * 0.004, 0.472)
        rk = 0.014 * scale
        d.ellipse([kc[0] - rk, kc[1] - rk, kc[0] + rk, kc[1] + rk], outline=k_acc, width=3)
        poly(d, [P(f_sgn * 0.048, 0.438), P(f_sgn * 0.042, 0.280), P(f_sgn * 0.032, 0.118),
                 P(f_sgn * -0.036, 0.118), P(f_sgn * -0.068, 0.315), P(f_sgn * -0.046, 0.438)],
             C_GRAPHITE, C_INK_DEEP, 2)
        rect(d, P(f_sgn * -0.035, 0.118), P(f_sgn * 0.034, 0.102), fill=acc, outline=C_INK_DEEP, width=1)

        # Technical Sneaker Lateral Profile (multi-part!)
        poly(d, [P(f_sgn * -0.050, 0.106), P(f_sgn * 0.048, 0.112), P(f_sgn * 0.044, 0.068), P(f_sgn * -0.056, 0.064)],
             C_INK, C_INK_DEEP, 2)  # bootie collar
        poly(d, [P(f_sgn * -0.066, 0.068), P(f_sgn * 0.015, 0.095), P(f_sgn * 0.125, 0.054),
                 P(f_sgn * 0.180, 0.026), P(f_sgn * 0.145, 0.016), P(f_sgn * -0.064, 0.030)],
             C_BONE, C_INK_DEEP, 2)  # sculpted Bone upper
        poly(d, [P(f_sgn * 0.125, 0.054), P(f_sgn * 0.180, 0.026), P(f_sgn * 0.172, 0.014), P(f_sgn * 0.116, 0.016)],
             C_INK, C_INK_DEEP, 2)  # toe guard
        poly(d, [P(f_sgn * -0.088, 0.036), P(f_sgn * 0.014, 0.036), P(f_sgn * 0.010, 0.008), P(f_sgn * -0.076, 0.008)],
             C_CONCRETE, C_INK_DEEP, 2)  # swept heel midsole pod
        poly(d, [P(f_sgn * 0.042, 0.032), P(f_sgn * 0.174, 0.020), P(f_sgn * 0.164, 0.004), P(f_sgn * 0.040, 0.004)],
             C_CONCRETE, C_INK_DEEP, 2)  # forefoot rocker midsole
        poly(d, [P(f_sgn * 0.010, 0.032), P(f_sgn * 0.044, 0.030), P(f_sgn * 0.042, 0.012), P(f_sgn * 0.010, 0.012)],
             C_GRAPHITE, C_INK_DEEP, 2)  # lifted torsion arch
        poly(d, [P(f_sgn * 0.004, 0.072), P(f_sgn * 0.072, 0.056), P(f_sgn * 0.062, 0.026), P(f_sgn * -0.004, 0.040)],
             C_GRAPHITE, C_INK_DEEP, 2)  # exoskeleton cage wing
        rect(d, P(f_sgn * -0.078, 0.058), P(f_sgn * -0.058, 0.036), fill=acc, outline=C_INK_DEEP, width=2)  # heel stabilizer

        # Arm & Hand overlaid cleanly on side silhouette
        poly(d, [P(f_sgn * -0.044, 1.385), P(f_sgn * 0.044, 1.385), P(f_sgn * 0.040, 1.100), P(f_sgn * -0.040, 1.100)],
             C_INK, C_INK_DEEP, 2)
        poly(d, [P(f_sgn * -0.048, 1.388), P(f_sgn * 0.048, 1.388), P(f_sgn * 0.046, 1.318), P(f_sgn * -0.046, 1.318)],
             C_BONE, C_INK_DEEP, 2)
        rect(d, P(f_sgn * -0.014, 1.360), P(f_sgn * 0.014, 1.348), fill=acc)
        # Flared forearm gauntlet + watch dock
        poly(d, [P(f_sgn * -0.044, 1.046), P(f_sgn * 0.044, 1.028), P(f_sgn * 0.038, 0.922), P(f_sgn * -0.038, 0.922)],
             C_BONE, C_INK_DEEP, 2)
        d.line([P(0.0, 1.032), P(0.0, 0.924)], fill=C_GRAPHITE, width=3)
        rect(d, P(f_sgn * -0.034, 0.916), P(f_sgn * 0.034, 0.904), fill=acc, outline=C_INK_DEEP, width=1)
        rect(d, P(f_sgn * -0.029, 0.902), P(f_sgn * 0.029, 0.856), fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
        # Sculpted dorsal hand + thumb + 4 Bone fingers
        poly(d, [P(f_sgn * -0.028, 0.854), P(f_sgn * 0.032, 0.854), P(f_sgn * 0.034, 0.768), P(f_sgn * -0.030, 0.768)],
             C_GRAPHITE, C_INK_DEEP, 2)
        # Sweeping thumb
        poly(d, [P(f_sgn * 0.024, 0.836), P(f_sgn * 0.068, 0.790), P(f_sgn * 0.088, 0.742),
                 P(f_sgn * 0.070, 0.735), P(f_sgn * 0.030, 0.785)], C_INK, C_INK_DEEP, 2)
        d.line([P(f_sgn * 0.072, 0.768), P(f_sgn * 0.082, 0.746)], fill=acc, width=4)
        # 4 Bone fingers with PIP knuckle rings + black dorsal tip slits
        for fi, (fy, fl) in enumerate(((0.024, 0.084), (0.008, 0.094), (-0.008, 0.086), (-0.023, 0.068))):
            x0, x1 = fy + 0.006, fy - 0.006
            poly(d, [P(f_sgn * x0, 0.770), P(f_sgn * x1, 0.770), P(f_sgn * x1, 0.770 - fl), P(f_sgn * x0, 0.770 - fl)],
                 C_BONE, C_INK_DEEP, 2)
            # PIP ring
            pc = P(f_sgn * fy, 0.770 - fl * 0.48)
            d.ellipse([pc[0] - 4, pc[1] - 4, pc[0] + 4, pc[1] + 4], outline=C_GRAPHITE, width=2)
            # Fingertip slit
            d.line([P(f_sgn * fy, 0.770 - fl * 0.78), P(f_sgn * fy, 0.770 - fl)], fill=C_INK_DEEP, width=3)


def make_sheet_01():
    W, H = 2200, 1280
    im = Image.new("RGB", (W, H), C_BG)
    d = ImageDraw.Draw(im)
    d.text((28, 18), "COURIER V2 ('CALIBRE SHELL') — SHEET 01: SIX-SIDE ORTHOGRAPHIC TURNAROUND (1:1 METRE SCALE, H = 1.703 m)", fill=C_TEXT, font=F_TITLE)
    d.text((28, 52), "Original Bezel Runner | Smooth Feminine Sculpted Shell + Real Physical Panel Gaps | 48-Bone Mannequin Rig | Zero Text / Zero Logos", fill=C_MUTED, font=F_LABEL)

    # 4 Main Standing Elevations: Front, Left, Back, Right (left 1680px)
    panel_w, panel_h = 395, 1150
    y0 = 88
    views = [("FRONT (-Y)", "front"), ("LEFT (+X, PORT / STILL)", "left"), ("BACK (+Y)", "back"), ("RIGHT (-X, STBD / REDLINE)", "right")]
    scale = 560.0  # px per metre
    y_ground = y0 + panel_h - 62

    for idx, (label, v) in enumerate(views):
        x0 = 28 + idx * (panel_w + 16)
        draw_grid(d, x0, y0, panel_w, panel_h, step=56)
        d.text((x0 + 12, y0 + 10), label, fill=C_TEXT, font=F_HEAD)
        # Joint elevation lines
        for z_m, z_lbl in ((0.000, "0.00"), (0.085, "0.085"), (0.470, "0.47"), (0.850, "0.85"),
                           (0.885, "0.885 W"), (0.950, "0.95"), (1.100, "1.10"), (1.380, "1.38"), (1.703, "1.703")):
            yy = int(y_ground - z_m * scale)
            d.line([(x0 + 2, yy), (x0 + panel_w - 2, yy)], fill=(78, 84, 98), width=1)
            if idx == 0:
                d.text((x0 + 6, yy - 13), z_lbl, fill=C_MUTED, font=F_SMALL)
        draw_orthographic_figure(d, x0 + panel_w // 2, y_ground, scale, v)

    # Right column: TOP (+Z) and BOTTOM (-Z) orthographic projections
    rx0 = 28 + 4 * (panel_w + 16)
    rw = W - rx0 - 28
    rh = (panel_h - 16) // 2

    # TOP VIEW
    draw_grid(d, rx0, y0, rw, rh, step=48)
    d.text((rx0 + 12, y0 + 10), "TOP (+Z CROWN / SHOULDERS)", fill=C_TEXT, font=F_HEAD)
    tcx, tcy = rx0 + rw // 2, y0 + rh // 2 + 12
    ts = 720.0
    # Shoulders & chest plan
    d.ellipse([tcx - 0.235 * ts, tcy - 0.095 * ts, tcx + 0.235 * ts, tcy + 0.095 * ts], fill=C_BONE, outline=C_INK_DEEP, width=2)
    # Shoulder caps
    for s in (-1, 1):
        d.ellipse([tcx + s * 0.19 * ts - 0.048 * ts, tcy - 0.048 * ts, tcx + s * 0.19 * ts + 0.048 * ts, tcy + 0.048 * ts],
                  fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
        d.ellipse([tcx + s * 0.19 * ts - 0.042 * ts, tcy - 0.040 * ts, tcx + s * 0.19 * ts + 0.042 * ts, tcy + 0.040 * ts],
                  fill=C_BONE, outline=C_INK_DEEP, width=2)
    # Clavicle collar
    d.ellipse([tcx - 0.115 * ts, tcy - 0.072 * ts, tcx + 0.115 * ts, tcy + 0.072 * ts], fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
    # Aero-head crown (front is UP = -Y)
    d.ellipse([tcx - 0.082 * ts, tcy - 0.105 * ts, tcx + 0.082 * ts, tcy + 0.105 * ts], fill=C_BONE, outline=C_INK_DEEP, width=2)
    d.arc([tcx - 0.080 * ts, tcy - 0.106 * ts, tcx + 0.080 * ts, tcy + 0.060 * ts], 205, 335, fill=C_VISOR, width=8)
    # Sneakers sticking forward
    for s in (-1, 1):
        sx = tcx + s * 0.090 * ts
        d.rounded_rectangle([sx - 0.050 * ts, tcy - 0.185 * ts, sx + 0.050 * ts, tcy - 0.092 * ts],
                            radius=18, fill=C_BONE, outline=C_INK_DEEP, width=2)
        d.rounded_rectangle([sx - 0.042 * ts, tcy - 0.185 * ts, sx + 0.042 * ts, tcy - 0.140 * ts],
                            radius=14, fill=C_INK, outline=C_INK_DEEP, width=2)
    d.text((rx0 + 14, y0 + rh - 26), "FRONT (-Y) = UP | +X LEFT = RIGHT", fill=C_MUTED, font=F_SMALL)

    # BOTTOM VIEW (Sneaker Outsole Tread & Stance Plan)
    by0 = y0 + rh + 16
    draw_grid(d, rx0, by0, rw, rh, step=48)
    d.text((rx0 + 12, by0 + 10), "BOTTOM (-Z OUTSOLES / TREAD)", fill=C_TEXT, font=F_HEAD)
    bcx, bcy = rx0 + rw // 2, by0 + rh // 2 + 16
    for s in (-1, 1):
        sx = bcx + s * 0.090 * ts
        acc = C_STILL if s > 0 else C_REDLINE
        # Heel traction pad
        d.rounded_rectangle([sx - 0.048 * ts, bcy + 0.008 * ts, sx + 0.048 * ts, bcy + 0.096 * ts],
                            radius=14, fill=C_INK, outline=C_CONCRETE, width=3)
        # Torsion arch shank
        d.rectangle([sx - 0.036 * ts, bcy - 0.042 * ts, sx + 0.036 * ts, bcy + 0.012 * ts],
                    fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
        d.line([(sx, bcy - 0.035 * ts), (sx, bcy + 0.005 * ts)], fill=acc, width=4)
        # Forefoot propulsion pod + segmented grip lugs
        d.rounded_rectangle([sx - 0.054 * ts, bcy - 0.180 * ts, sx + 0.054 * ts, bcy - 0.038 * ts],
                            radius=22, fill=C_INK, outline=C_CONCRETE, width=3)
        for row in range(3):
            ry = bcy - (0.068 + row * 0.034) * ts
            d.line([(sx - 0.044 * ts, ry), (sx + 0.044 * ts, ry)], fill=C_GRAPHITE, width=3)
    d.text((rx0 + 14, by0 + rh - 26), "GROUND PLANE Z=0.000 m | STANCE X=+/-0.090 m", fill=C_MUTED, font=F_SMALL)

    out = os.path.join(OUT_DIR, "sheet_01_six_views.png")
    im.save(out)
    print("Wrote", out)


def make_sheet_02():
    """6-panel close-up construction sheet for Priority #1: Hands, Watch-Dock & Forearm Gauntlets."""
    W, H = 2100, 1360
    im = Image.new("RGB", (W, H), C_BG)
    d = ImageDraw.Draw(im)
    d.text((28, 18), "COURIER V2 — SHEET 02: CONSTRUCTION CLOSE-UPS — HANDS, WATCH-DOCK & FOREARM GAUNTLETS (PRIORITY #1)", fill=C_TEXT, font=F_TITLE)
    d.text((28, 52), "Real Multi-Piece Shell Assemblies Over Sculpted Dark Endosuit | Exact Watch Seat Z=0.885 m (r=27 mm, 100% LeftLowerArm)", fill=C_MUTED, font=F_LABEL)

    pw, ph = 660, 600
    titles = [
        "1. LEFT HAND — DORSAL (+X) HERO DETAIL",
        "2. LEFT HAND — PALMAR (-X) GRIP PADS & SEAMS",
        "3. WRIST & WATCH-DOCK PROFILE (Z = 0.850..0.925 m)",
        "4. FOREARM GAUNTLET — OUTER DORSAL COWLING",
        "5. ELBOW HINGE & INNER VOLAR FOREARM PLATE",
        "6. PANEL-GAP CROSS SECTION & BEVEL SPEC",
    ]
    coords = [(28 + (i % 3) * (pw + 32), 88 + (i // 3) * (ph + 32)) for i in range(6)]
    for (x0, y0), t in zip(coords, titles):
        draw_grid(d, x0, y0, pw, ph, step=44)
        d.text((x0 + 14, y0 + 12), t, fill=C_TEXT, font=F_HEAD)

    # Panel 1: Dorsal Hand Close-Up
    x0, y0 = coords[0]
    cx, cy = x0 + 340, y0 + 120
    # Wrist cuff overhang
    poly(d, [(cx - 88, cy - 35), (cx + 88, cy - 35), (cx + 98, cy + 45), (cx - 98, cy + 45)], C_GRAPHITE, C_INK_DEEP, 3)
    d.rectangle([cx - 94, cy - 18, cx + 94, cy - 2], fill=C_STILL, outline=C_INK_DEEP, width=2)
    # Recessed dark wrist collar gap
    d.rectangle([cx - 78, cy + 45, cx + 78, cy + 68], fill=C_INK_DEEP)
    # Continuous smooth Graphite palm dorsum + sweeping thumb web
    poly(d, [(cx - 82, cy + 66), (cx + 82, cy + 66), (cx + 96, cy + 165), (cx + 90, cy + 250),
             (cx - 96, cy + 250), (cx - 104, cy + 165), (cx - 165, cy + 185), (cx - 215, cy + 295),
             (cx - 178, cy + 312), (cx - 115, cy + 218), (cx - 98, cy + 250)], C_GRAPHITE, C_INK_DEEP, 3)
    # Dorsal metacarpal shell plate inset (subtle secondary faceted shield on back of hand!)
    poly(d, [(cx - 66, cy + 92), (cx + 66, cy + 92), (cx + 76, cy + 195), (cx - 72, cy + 195)],
         (72, 78, 92), C_INK_DEEP, 2)
    # Thumbtip Still + Drift dual accent strip
    poly(d, [(cx - 196, cy + 252), (cx - 178, cy + 260), (cx - 192, cy + 286), (cx - 210, cy + 278)], C_STILL, C_INK_DEEP, 2)
    poly(d, [(cx - 208, cy + 276), (cx - 190, cy + 284), (cx - 200, cy + 306), (cx - 218, cy + 298)], C_DRIFT, C_INK_DEEP, 2)
    # 4 Articulated Bone Finger Shells with dark elastomer knuckle joints, flush PIP rings, dorsal slits
    f_xs = [cx - 72, cx - 24, cx + 26, cx + 72]
    f_ls = [185, 206, 190, 148]
    for fx, fl in zip(f_xs, f_ls):
        # Proximal dark-to-Bone split
        d.rounded_rectangle([fx - 19, cy + 245, fx + 19, cy + 245 + fl], radius=16, fill=C_BONE, outline=C_INK_DEEP, width=3)
        d.rectangle([fx - 19, cy + 245, fx + 19, cy + 282], fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
        # Flush circular PIP knuckle emboss ring (matching ref!)
        py = cy + 245 + int(fl * 0.48)
        d.ellipse([fx - 12, py - 12, fx + 12, py + 12], fill=C_BONE, outline=C_GRAPHITE, width=3)
        d.ellipse([fx - 8, py - 8, fx + 8, py + 8], outline=C_BONE_SH, width=1)
        # DIP crease + dark dorsal fingertip sensor slit
        dy = cy + 245 + int(fl * 0.74)
        d.line([(fx - 14, dy), (fx + 14, dy)], fill=C_GRAPHITE, width=2)
        d.rectangle([fx - 5, cy + 245 + int(fl * 0.78), fx + 5, cy + 245 + fl - 2], fill=C_INK_DEEP)
    d.text((x0 + 18, y0 + ph - 32), "Unified Sub-D base + flush metacarpal shield + PIP rings + fingertip slits", fill=C_MUTED, font=F_SMALL)

    # Panel 2: Palmar Hand Close-Up
    x0, y0 = coords[1]
    cx, cy = x0 + 320, y0 + 120
    poly(d, [(cx - 82, cy + 56), (cx + 82, cy + 56), (cx + 96, cy + 250), (cx - 96, cy + 250)], C_INK, C_INK_DEEP, 3)
    # Sculpted knurled rubber grip islands (thenar, hypothenar, transverse metacarpal)
    d.rounded_rectangle([cx - 80, cy + 166, cx + 80, cy + 236], radius=16, fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
    d.rounded_rectangle([cx + 6, cy + 78, cx + 84, cy + 162], radius=24, fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)  # thenar pad
    d.rounded_rectangle([cx - 82, cy + 84, cx - 18, cy + 160], radius=18, fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
    # Cross-hatch knurl lines
    for ky in range(cy + 174, cy + 232, 10):
        d.line([(cx - 72, ky), (cx + 72, ky)], fill=C_INK, width=1)
    # Thumb palm side
    poly(d, [(cx + 80, cy + 115), (cx + 185, cy + 240), (cx + 152, cy + 266), (cx + 68, cy + 182)], C_INK, C_INK_DEEP, 3)
    # 4 Fingers palm side (dark knurled pads inside Bone side shells)
    for fx, fl in zip([cx + 70, cx + 22, cx - 26, cx - 72], f_ls):
        d.rounded_rectangle([fx - 19, cy + 245, fx + 19, cy + 245 + fl], radius=16, fill=C_BONE, outline=C_INK_DEEP, width=2)
        for seg_a, seg_b in ((0.06, 0.36), (0.44, 0.68), (0.76, 0.96)):
            d.rounded_rectangle([fx - 13, cy + 245 + int(fl * seg_a), fx + 13, cy + 245 + int(fl * seg_b)],
                                radius=7, fill=C_INK, outline=C_GRAPHITE, width=1)
    d.text((x0 + 18, y0 + ph - 32), "Knurled rubber grip mask (orm.A) on palm pads + finger flexor pads", fill=C_MUTED, font=F_SMALL)

    # Panel 3: Wrist & Watch-Dock Profile
    x0, y0 = coords[2]
    cx, cy = x0 + 330, y0 + 310
    # Forearm gauntlet distal end (left) -> watch dock -> wrist cuff -> hand (right)
    poly(d, [(x0 + 40, cy - 95), (x0 + 230, cy - 86), (x0 + 230, cy + 86), (x0 + 40, cy + 95)], C_BONE, C_INK_DEEP, 3)
    d.rectangle([x0 + 230, cy - 72, x0 + 264, cy + 72], fill=C_STILL, outline=C_INK_DEEP, width=2)
    # Watch dock (Z=0.865..0.903, exact r=27mm cylindrical collar!)
    d.rectangle([x0 + 264, cy - 62, x0 + 410, cy + 62], fill=C_GRAPHITE, outline=C_INK_DEEP, width=3)
    # Dashed watch overlay showing strap & case clearance!
    d.rectangle([x0 + 305, cy - 69, x0 + 365, cy + 69], outline=C_DRIFT, width=3)
    d.rounded_rectangle([x0 + 288, cy - 118, x0 + 382, cy - 72], radius=10, outline=C_DRIFT, width=3)
    d.text((x0 + 276, cy - 146), "WATCH CASE (LIFT=37mm)", fill=C_DRIFT, font=F_SMALL)
    d.text((x0 + 276, cy + 82), "STRAP SEAT r=27mm (100% LowerArm)", fill=C_STILL, font=F_SMALL)
    # Chamfered distal wrist cuff overhanging recessed hand neck
    poly(d, [(x0 + 410, cy - 66), (x0 + 444, cy - 58), (x0 + 444, cy + 58), (x0 + 410, cy + 66)], C_GRAPHITE, C_INK_DEEP, 3)
    poly(d, [(x0 + 444, cy - 46), (x0 + 610, cy - 54), (x0 + 610, cy + 54), (x0 + 444, cy + 46)], C_INK, C_INK_DEEP, 3)
    d.text((x0 + 18, y0 + ph - 32), "Zero wrist-bend skinning under strap -> watch stays locked in slides", fill=C_MUTED, font=F_SMALL)

    # Panel 4: Outer Forearm Gauntlet Assembly
    x0, y0 = coords[3]
    cy = y0 + 310
    # Inner woven core
    poly(d, [(x0 + 70, cy - 72), (x0 + 570, cy - 52), (x0 + 570, cy + 52), (x0 + 70, cy + 72)], C_INK, C_INK_DEEP, 3)
    # Split dorsal Bone cowling (upper) + volar Bone shell (lower) with 3mm physical gap!
    poly(d, [(x0 + 120, cy - 92), (x0 + 470, cy - 76), (x0 + 455, cy - 12), (x0 + 150, cy - 14)], C_BONE, C_INK_DEEP, 3)
    poly(d, [(x0 + 165, cy + 12), (x0 + 455, cy + 10), (x0 + 470, cy + 74), (x0 + 140, cy + 84)], C_BONE_SH, C_INK_DEEP, 3)
    # Recessed dorsal mechanical channel + fastener pins (bake-only micro-detail)
    d.rectangle([x0 + 190, cy - 54, x0 + 425, cy - 42], fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
    for fx in (x0 + 170, x0 + 438):
        d.ellipse([fx - 7, cy - 55, fx + 7, cy - 41], fill=C_CONCRETE, outline=C_INK_DEEP, width=2)
    d.rectangle([x0 + 476, cy - 64, x0 + 506, cy + 64], fill=C_STILL, outline=C_INK_DEEP, width=2)
    d.text((x0 + 18, y0 + ph - 32), "Two-piece flared gauntlet shells + 3mm shadow gap + dorsal flute", fill=C_MUTED, font=F_SMALL)

    # Panel 5: Elbow Hinge & Inner Volar Plate
    x0, y0 = coords[4]
    cx, cy = x0 + 330, y0 + 310
    # Upper arm + lower arm bent 45 deg
    poly(d, [(cx - 210, cy - 125), (cx - 10, cy - 55), (cx - 40, cy + 35), (cx - 240, cy - 35)], C_INK, C_INK_DEEP, 3)
    poly(d, [(cx + 10, cy - 45), (cx + 220, cy - 115), (cx + 245, cy - 35), (cx + 35, cy + 45)], C_BONE, C_INK_DEEP, 3)
    # Condyle hinge housing + olecranon protective cup
    d.ellipse([cx - 58, cy - 58, cx + 58, cy + 58], fill=C_GRAPHITE, outline=C_INK_DEEP, width=3)
    d.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], fill=C_INK, outline=C_CONCRETE, width=3)
    d.arc([cx - 72, cy - 72, cx + 72, cy + 72], 45, 135, fill=C_CONCRETE, width=10)
    d.text((x0 + 18, y0 + ph - 32), "Condyle hinge drum + olecranon cap prevent elbow collapse at 140 deg", fill=C_MUTED, font=F_SMALL)

    # Panel 6: Cross-Section Detail — Real Physical Panel Gap
    x0, y0 = coords[5]
    cy = y0 + 320
    # Inner dark woven endosuit
    d.rectangle([x0 + 60, cy + 10, x0 + 600, cy + 120], fill=C_INK, outline=C_INK_DEEP, width=3)
    d.text((x0 + 185, cy + 55), "INNER WOVEN CHASSIS (fabric mask = 1)", fill=C_MUTED, font=F_LABEL)
    # Two adjacent chamfered Bone shell plates separated by real 3.5mm physical recess!
    poly(d, [(x0 + 60, cy - 75), (x0 + 292, cy - 75), (x0 + 308, cy - 52), (x0 + 308, cy + 8), (x0 + 60, cy + 8)],
         C_BONE, C_INK_DEEP, 3)
    poly(d, [(x0 + 352, cy - 52), (x0 + 368, cy - 75), (x0 + 600, cy - 75), (x0 + 600, cy + 8), (x0 + 352, cy + 8)],
         C_BONE, C_INK_DEEP, 3)
    # Shadow recess callout
    d.line([(x0 + 308, cy - 110), (x0 + 352, cy - 110)], fill=C_STILL, width=3)
    d.text((x0 + 248, cy - 142), "3.5 mm PHYSICAL GAP + AO", fill=C_STILL, font=F_LABEL)
    d.text((x0 + 18, y0 + ph - 32), "True thickened chamfered plates -> crisp AO & worn edges in Cycles bake", fill=C_MUTED, font=F_SMALL)

    out = os.path.join(OUT_DIR, "sheet_02_hands_arms.png")
    im.save(out)
    print("Wrote", out)


def make_sheet_03():
    """6-panel close-up construction sheet for Priority #2 (Sneakers & Legs) + Torso/Head/Rig."""
    W, H = 2100, 1360
    im = Image.new("RGB", (W, H), C_BG)
    d = ImageDraw.Draw(im)
    d.text((28, 18), "COURIER V2 — SHEET 03: CONSTRUCTION CLOSE-UPS — SNEAKERS, LEGS, TORSO & HEAD (PRIORITY #2 + BODY)", fill=C_TEXT, font=F_TITLE)
    d.text((28, 52), "Multi-Part Technical Running Shoe | Sculpted Knee & Thigh Shells | Feminine Torso | Aero-Visored Head", fill=C_MUTED, font=F_LABEL)

    pw, ph = 660, 600
    titles = [
        "1. TECHNICAL SNEAKER — LATERAL MULTI-PART ELEVATION",
        "2. SNEAKER — TOP UPPER & BOTTOM LUG OUTSOLE",
        "3. KNEE JOINT MECHANISM & SPLIT THIGH/CALF SHELLS",
        "4. FEMININE TORSO — STERNUM & 270 DEG DORSAL BEZEL",
        "5. AERO-VISORED HEAD — GASKET, BROW & JAW PLATES",
        "6. VIEW-GROUP ISOLATION & SKINNING CONTRACT",
    ]
    coords = [(28 + (i % 3) * (pw + 32), 88 + (i // 3) * (ph + 32)) for i in range(6)]
    for (x0, y0), t in zip(coords, titles):
        draw_grid(d, x0, y0, pw, ph, step=44)
        d.text((x0 + 14, y0 + 12), t, fill=C_TEXT, font=F_HEAD)

    # Panel 1: Sneaker Lateral Multi-Part
    x0, y0 = coords[0]
    yb = y0 + 470
    # Bootie ankle collar + Achilles notch + rear pull loop
    poly(d, [(x0 + 120, yb - 250), (x0 + 260, yb - 265), (x0 + 275, yb - 165), (x0 + 100, yb - 160)], C_INK, C_INK_DEEP, 3)
    d.rectangle([x0 + 92, yb - 240, x0 + 114, yb - 185], fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
    # Multi-panel Bone upper (heel counter + quarter + vamp)
    poly(d, [(x0 + 96, yb - 165), (x0 + 250, yb - 215), (x0 + 455, yb - 125), (x0 + 570, yb - 55),
             (x0 + 540, yb - 28), (x0 + 102, yb - 58)], C_BONE, C_INK_DEEP, 3)
    # Separate dark toe-cap guard
    poly(d, [(x0 + 445, yb - 128), (x0 + 570, yb - 55), (x0 + 558, yb - 22), (x0 + 432, yb - 32)], C_INK, C_INK_DEEP, 3)
    # Swept beveled Concrete heel propulsion block with recessed cutaway window!
    poly(d, [(x0 + 62, yb - 84), (x0 + 255, yb - 80), (x0 + 245, yb - 18), (x0 + 82, yb - 18)], C_CONCRETE, C_INK_DEEP, 3)
    d.rounded_rectangle([x0 + 118, yb - 62, x0 + 205, yb - 36], radius=8, fill=C_INK_DEEP, outline=C_GRAPHITE, width=2)
    # Lifted dark torsion arch shank
    poly(d, [(x0 + 245, yb - 68), (x0 + 345, yb - 64), (x0 + 342, yb - 28), (x0 + 248, yb - 28)], C_GRAPHITE, C_INK_DEEP, 3)
    # Sculpted forefoot propulsion rocker + flex grooves
    poly(d, [(x0 + 335, yb - 72), (x0 + 556, yb - 42), (x0 + 538, yb - 8), (x0 + 332, yb - 8)], C_CONCRETE, C_INK_DEEP, 3)
    for gx in (x0 + 385, x0 + 435, x0 + 485):
        d.line([(gx, yb - 48), (gx - 10, yb - 10)], fill=C_INK_DEEP, width=3)
    # Segmented rubber lug outsole touching ground yb
    d.rectangle([x0 + 84, yb - 18, x0 + 244, yb], fill=C_INK, outline=C_INK_DEEP, width=2)
    d.rectangle([x0 + 334, yb - 12, x0 + 530, yb], fill=C_INK, outline=C_INK_DEEP, width=2)
    # Swept TPU exoskeleton midfoot cage ribs + Still heel stabilizer
    poly(d, [(x0 + 225, yb - 180), (x0 + 360, yb - 140), (x0 + 342, yb - 60), (x0 + 210, yb - 95)], C_GRAPHITE, C_INK_DEEP, 3)
    d.line([(x0 + 265, yb - 165), (x0 + 250, yb - 84)], fill=C_INK_DEEP, width=4)
    d.line([(x0 + 310, yb - 150), (x0 + 295, yb - 74)], fill=C_INK_DEEP, width=4)
    d.rounded_rectangle([x0 + 78, yb - 140, x0 + 132, yb - 84], radius=12, fill=C_STILL, outline=C_INK_DEEP, width=3)
    d.text((x0 + 18, y0 + ph - 32), "10 distinct parts per shoe: bootie, upper, toe cap, heel pod, arch, cage, lugs", fill=C_MUTED, font=F_SMALL)

    # Panel 2: Top & Bottom Sneaker Plan
    x0, y0 = coords[1]
    for si, (cx, lbl, is_bot) in enumerate(((x0 + 180, "TOP PLAN", False), (x0 + 475, "BOTTOM TREAD", True))):
        d.text((cx - 56, y0 + 52), lbl, fill=C_MUTED, font=F_LABEL)
        if not is_bot:
            d.rounded_rectangle([cx - 88, y0 + 100, cx + 88, y0 + 505], radius=65, fill=C_BONE, outline=C_INK_DEEP, width=3)
            d.rounded_rectangle([cx - 72, y0 + 100, cx + 72, y0 + 200], radius=50, fill=C_INK, outline=C_INK_DEEP, width=2)
            d.ellipse([cx - 60, y0 + 330, cx + 60, y0 + 460], fill=C_INK, outline=C_GRAPHITE, width=3)
            d.arc([cx - 78, y0 + 415, cx + 78, y0 + 515], 15, 165, fill=C_STILL, width=8)
        else:
            d.rounded_rectangle([cx - 88, y0 + 100, cx + 88, y0 + 300], radius=58, fill=C_INK, outline=C_CONCRETE, width=4)
            d.rectangle([cx - 56, y0 + 295, cx + 56, y0 + 370], fill=C_GRAPHITE, outline=C_INK_DEEP, width=2)
            d.rounded_rectangle([cx - 76, y0 + 365, cx + 76, y0 + 505], radius=40, fill=C_INK, outline=C_CONCRETE, width=4)
            for ly in range(y0 + 145, y0 + 285, 36):
                d.line([(cx - 72, ly), (cx + 72, ly)], fill=C_GRAPHITE, width=4)
            d.line([(cx, y0 + 305), (cx, y0 + 360)], fill=C_STILL, width=5)

    # Panel 3: Knee Joint Mechanism
    x0, y0 = coords[2]
    cx, cy = x0 + 330, y0 + 320
    # Thigh Bone shell (front + rear split by vertical seam)
    poly(d, [(cx - 105, cy - 230), (cx + 105, cy - 230), (cx + 85, cy - 55), (cx - 85, cy - 55)], C_BONE, C_INK_DEEP, 3)
    d.line([(cx, cy - 230), (cx, cy - 55)], fill=C_GRAPHITE, width=5)
    # Knee dark pocket + floating patella shield + condyle bezel
    d.rectangle([cx - 78, cy - 55, cx + 78, cy + 55], fill=C_INK, outline=C_INK_DEEP, width=3)
    poly(d, [(cx - 52, cy - 42), (cx + 52, cy - 42), (cx + 42, cy + 44), (cx - 42, cy + 44)], C_BONE_SH, C_INK_DEEP, 3)
    d.ellipse([cx + 42, cy - 26, cx + 94, cy + 26], fill=C_GRAPHITE, outline=C_DRIFT, width=4)
    # Sculpted Graphite calf shell
    poly(d, [(cx - 82, cy + 55), (cx + 82, cy + 55), (cx + 68, cy + 230), (cx - 68, cy + 230)], C_GRAPHITE, C_INK_DEEP, 3)
    d.text((x0 + 18, y0 + ph - 32), "Floating patella cap + condyle hinge ring stay clean at 150 deg crouch", fill=C_MUTED, font=F_SMALL)

    # Panel 4: Feminine Torso Front/Back
    x0, y0 = coords[3]
    for sx, is_bk in ((x0 + 185, False), (x0 + 475, True)):
        cy = y0 + 330
        poly(d, [(sx - 92, cy - 170), (sx + 92, cy - 170), (sx + 74, cy - 15), (sx + 58, cy + 80),
                 (sx + 92, cy + 165), (sx - 92, cy + 165), (sx - 58, cy + 80), (sx - 74, cy - 15)],
             C_INK, C_INK_DEEP, 3)
        poly(d, [(sx - 96, cy - 175), (sx + 96, cy - 175), (sx + 82, cy - 30), (sx, cy - 8), (sx - 82, cy - 30)],
             C_BONE, C_INK_DEEP, 3)
        d.line([(sx, cy - 175), (sx, cy - 8)], fill=C_INK_DEEP, width=3)
        if not is_bk:
            d.rectangle([sx - 38, cy - 145, sx + 38, cy - 115], fill=C_INK_DEEP, outline=C_GRAPHITE, width=2)
            for i, col in enumerate((C_STILL, C_DRIFT, C_RUSH, C_REDLINE)):
                d.rectangle([sx - 28 + i * 16, cy - 140 + (3 - i) * 3, sx - 18 + i * 16, cy - 120], fill=col)
        else:
            d.arc([sx - 54, cy - 152, sx + 54, cy - 44], 135, 405, fill=C_GRAPHITE, width=12)
            for i, col in enumerate((C_STILL, C_DRIFT, C_RUSH, C_REDLINE)):
                d.arc([sx - 50, cy - 148, sx + 50, cy - 48], 148 + i * 62, 194 + i * 62, fill=col, width=5)

    # Panel 5: Aero-Visored Head Side & Front
    x0, y0 = coords[4]
    cx, cy = x0 + 205, y0 + 315
    d.ellipse([cx - 115, cy - 155, cx + 115, cy + 145], fill=C_BONE, outline=C_INK_DEEP, width=3)
    poly(d, [(cx - 102, cy - 45), (cx + 102, cy - 45), (cx + 92, cy + 45), (cx, cy + 72), (cx - 92, cy + 45)],
         C_VISOR, C_GRAPHITE, 5)
    d.line([(cx - 75, cy - 22), (cx + 42, cy - 28)], fill=C_VISOR_HI, width=4)
    poly(d, [(cx - 86, cy + 80), (cx, cy + 148), (cx + 86, cy + 80), (cx, cy + 104)], C_GRAPHITE, C_INK_DEEP, 3)
    # Side profile beside it
    cx2 = x0 + 485
    poly(d, [(cx2 + 10, cy - 150), (cx2 + 105, cy - 95), (cx2 + 125, cy - 10), (cx2 + 95, cy + 105),
             (cx2 + 25, cy + 145), (cx2 - 90, cy + 95), (cx2 - 135, cy - 15), (cx2 - 115, cy - 115)],
         C_BONE, C_INK_DEEP, 3)
    poly(d, [(cx2 + 120, cy - 35), (cx2 + 124, cy + 45), (cx2 + 35, cy + 32), (cx2 + 32, cy - 38)],
         C_VISOR, C_GRAPHITE, 4)
    d.arc([cx2 - 36, cy - 24, cx2 + 12, cy + 24], 40, 310, fill=C_STILL, width=5)

    # Panel 6: View-Group & Rig Contract
    x0, y0 = coords[5]
    lines = [
        ("SKELETON CONTRACT", C_STILL),
        ("  48 bones matching mannequin_skel.json byte-for-byte", C_TEXT),
        ("  6 view groups: head, body, arm_l, arm_r, leg_l, leg_r", C_TEXT),
        ("  Zero cross-group skinning (arms != Spine, legs != Hips)", C_TEXT),
        ("", C_TEXT),
        ("ANYMACHINE DUAL-GEOMETRY BUDGET", C_DRIFT),
        ("  Hi-Res Sculpt  : Subsurf 2 + bake-only micro-parts", C_TEXT),
        ("  Game Remesh    : ~18k-24k tris, Shrinkwrapped quad flow", C_TEXT),
        ("  Texture Atlas  : 2048->1024 Cycles bake (detail/normal/orm)", C_TEXT),
        ("  Materials      : 2 (courier_shell, courier_visor)", C_TEXT),
        ("", C_TEXT),
        ("OPT-IN RUNTIME SWITCH", C_STILL),
        ("  BEZEL_COURIER=1 -> assets/characters/courier.glb (unchanged)", C_TEXT),
        ("  BEZEL_COURIER=2 -> assets/characters/courier_v2.glb (new)", C_TEXT),
    ]
    for i, (txt, col) in enumerate(lines):
        d.text((x0 + 22, y0 + 68 + i * 32), txt, fill=col, font=F_LABEL)

    out = os.path.join(OUT_DIR, "sheet_03_shoes_legs_body.png")
    im.save(out)
    print("Wrote", out)


if __name__ == "__main__":
    make_sheet_01()
    make_sheet_02()
    make_sheet_03()
