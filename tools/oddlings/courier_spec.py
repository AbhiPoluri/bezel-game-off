"""Bezel courier, authored as Oddlings Studio specs (~/oddlings-studio).

Writes two specs from one set of part builders, so they can't drift apart:
  courier.spec.json       full body: one fused padded-suit surface, Oddlings' humanoid rig,
                          plus finger joints (hand + 3 per finger) hanging off each forearm
  courier-arms.spec.json  first-person arms: shoulders to fingertips, joints-only skeleton
                          named the way the game drives it (LeftUpperArm .. LeftLittleDistal)

Style: chunky padded spacesuit (one dominant courier orange, dark under-layer), glass dome
helmet over a dark head with a three-segment light bar, chunky mechanical gauntlets. Risk of
Rain is a style reference only; the design is ours. The visor is NOT a watch bezel (owner).

Oddlings axes: Y up, +Z front, the character's LEFT is +X. Rest pose: T-pose, palms down.

  python3 tools/oddlings/courier_spec.py            # writes the specs into tools/oddlings/
  tools/oddlings/build.sh                           # builds both GLBs into assets/characters/
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))

ORANGE = "#ff6a1a"
ORANGE_DK = "#d9531a"
DARK = "#1c1f26"
DARK2 = "#2a2e38"
METAL = "#5a6170"
METAL_LT = "#8a93a3"
GLASS = "#cfeeff"
GLOW = "#6ff3ff"

# Skeleton, metres.
ARM_Y = 1.42
SH_X = 0.27            # shoulder joint
UPPER, LOWER, PALM = 0.29, 0.27, 0.105
ELBOW_X = SH_X + UPPER
WRIST_X = ELBOW_X + LOWER
KNUCKLE_X = WRIST_X + PALM
LEG_X = 0.155
FINGERS = {  # name: (z offset at the knuckle, segment lengths) - +Z is the thumb side (front)
    "Index": (0.045, (0.05, 0.036, 0.031)),
    "Middle": (0.015, (0.055, 0.038, 0.032)),
    "Ring": (-0.015, (0.051, 0.036, 0.03)),
    "Little": (-0.043, (0.042, 0.03, 0.026)),
}
SEG = ("Proximal", "Intermediate", "Distal")
THUMB_SEG = ("Metacarpal", "Proximal", "Distal")
THUMB_LEN = (0.048, 0.041, 0.035)

QUILT = ("const b = s.stripes(%s, 0.075, 0.82);"
         " return { color: s.shade(base, 0.86 + 0.14 * b), bump: b * 0.007, roughness: 0.8 }")


def quilt(axis):
    return QUILT % axis


def norm(v):
    L = math.sqrt(sum(c * c for c in v))
    return [c / L for c in v]


def add(a, b, k=1.0):
    return [a[i] + b[i] * k for i in range(3)]


def side_parts(side, bind):
    """One arm, shoulder to fingertips. side: 'Left' (+x) or 'Right' (-x).
    bind(part_name, bone) records which bone the part rides."""
    sx = 1 if side == "Left" else -1
    X = lambda x: sx * x
    s = side[0].lower()
    parts = []

    def P(name, bone, **kw):
        kw["name"] = "%s-%s" % (name, s)
        parts.append(kw)
        bind(kw["name"], bone)

    up, lo, hand = side + "UpperArm", side + "LowerArm", side + "Hand"
    # Puffy quilted sleeves.
    P("shoulder-puff", up, shape="sphere", size=[0.24, 0.24, 0.24], position=[X(SH_X + 0.01), ARM_Y + 0.01, 0],
      color=ORANGE, material="cloth", paint=quilt("x"))
    P("sleeve-upper", up, shape="limb", **{"from": [X(SH_X + 0.04), ARM_Y, 0], "to": [X(ELBOW_X - 0.03), ARM_Y, 0]},
      radius=0.088, taper=0.9, color=ORANGE, material="cloth", paint=quilt("x"))
    P("elbow-pad", lo, shape="sphere", size=[0.15, 0.15, 0.15], position=[X(ELBOW_X + 0.005), ARM_Y + 0.008, -0.01],
      color=DARK2, material={"roughness": 0.7})
    P("sleeve-lower", lo, shape="limb", **{"from": [X(ELBOW_X + 0.03), ARM_Y, 0], "to": [X(WRIST_X - 0.11), ARM_Y, 0]},
      radius=0.08, taper=0.88, color=ORANGE, material="cloth", paint=quilt("x"))
    # Gauntlet: a chunky machined cuff that swallows the sleeve end.
    P("gauntlet", lo, shape="cylinder", size=[0.2, 0.16, 0.2], position=[X(WRIST_X - 0.07), ARM_Y, 0],
      rotation=[0, 0, 90], taper=0.82, color=METAL, material={"preset": "steel", "roughness": 0.45}, detail=16)
    P("gauntlet-rim", lo, shape="cylinder", size=[0.215, 0.025, 0.215], position=[X(WRIST_X - 0.148), ARM_Y, 0],
      rotation=[0, 0, 90], color=DARK, detail=16)
    P("gauntlet-band", lo, shape="cylinder", size=[0.18, 0.018, 0.18], position=[X(WRIST_X - 0.035), ARM_Y, 0],
      rotation=[0, 0, 90], color=DARK, detail=16)
    P("gauntlet-light", lo, shape="box", size=[0.07, 0.012, 0.03], position=[X(WRIST_X - 0.08), ARM_Y + 0.085, 0],
      bevel=0.004, color=GLOW, material={"emissive": GLOW, "emissiveStrength": 2.5})

    # Mechanical hand: palm block, a dark back plate with a light, a knuckle bar.
    P("palm", hand, shape="box", size=[PALM - 0.012, 0.058, 0.142], position=[X(WRIST_X + PALM * 0.45), ARM_Y, 0],
      bevel=0.012, color=METAL, material={"preset": "steel", "roughness": 0.45})
    P("hand-plate", hand, shape="box", size=[0.075, 0.014, 0.1], position=[X(WRIST_X + PALM * 0.45), ARM_Y + 0.034, 0],
      bevel=0.005, color=DARK)
    P("hand-light", hand, shape="box", size=[0.032, 0.008, 0.032], position=[X(WRIST_X + PALM * 0.45), ARM_Y + 0.043, 0],
      bevel=0.003, color=GLOW, material={"emissive": GLOW, "emissiveStrength": 2.5})
    P("knuckle-bar", hand, shape="cylinder", size=[0.03, 0.15, 0.03], position=[X(KNUCKLE_X), ARM_Y, 0],
      rotation=[90, 0, 0], color=DARK, detail=10)

    for f, (fz, lens) in FINGERS.items():
        x = KNUCKLE_X
        w = 0.031 if f != "Little" else 0.027
        for i, L in enumerate(lens):
            bone = "%s%s%s" % (side, f, SEG[i])
            tag = "%s-%d" % (f.lower(), i)
            P(tag, bone, shape="box", size=[L * 0.8, 0.036, w], position=[X(x + L * 0.5 + 0.002), ARM_Y, fz],
              bevel=0.006, color=METAL_LT if i else METAL, material={"preset": "steel", "roughness": 0.5})
            P(tag + "-joint", bone, shape="cylinder", size=[0.034, w * 1.4, 0.034], position=[X(x), ARM_Y, fz],
              rotation=[90, 0, 0], color=DARK, detail=10)
            if i == 2:
                P(tag + "-pad", bone, shape="box", size=[L * 0.6, 0.01, w * 0.82], position=[X(x + L * 0.62), ARM_Y - 0.015, fz],
                  bevel=0.003, color=ORANGE)
            x += L
    # Thumb: from the palm's front edge, angled forward and a little down, curving in.
    p = [WRIST_X + 0.025, ARM_Y - 0.01, 0.062]
    d = norm([0.5, -0.12, 0.86])
    for i, L in enumerate(THUMB_LEN):
        q = add(p, d, L)
        bone = "%sThumb%s" % (side, THUMB_SEG[i])
        c = add(p, d, L * 0.5)
        yaw = math.degrees(math.atan2(-d[2], d[0]))  # turn local +x toward d (about y)
        pitch = math.degrees(math.asin(d[1]))
        P("thumb-%d" % i, bone, shape="box", size=[L * 0.8, 0.038, 0.038], position=[X(c[0]), c[1], c[2]],
          rotation=[0, sx * yaw if sx > 0 else 180 - yaw, pitch * sx], bevel=0.007,
          color=METAL_LT if i else METAL, material={"preset": "steel", "roughness": 0.5})
        P("thumb-%d-joint" % i, bone, shape="sphere", size=[0.044, 0.044, 0.044], position=[X(p[0]), p[1], p[2]], color=DARK)
        if i == 2:
            P("thumb-pad", bone, shape="sphere", size=[0.02, 0.012, 0.02], position=[X(q[0]), q[1] - 0.012, q[2]], color=ORANGE)
        p = q
        d = norm(add(d, [0.3, 0.0, -0.1]))
    return parts


def hand_joints(side, parent):
    """Joint chain for a hand: wrist, then 3 per finger and the thumb. Positions match
    side_parts. Returns [(name, parent, at)]."""
    sx = 1 if side == "Left" else -1
    J = [(side + "Hand", parent, [sx * WRIST_X, ARM_Y, 0])]
    for f, (fz, lens) in FINGERS.items():
        x = KNUCKLE_X
        par = side + "Hand"
        for i, L in enumerate(lens):
            n = "%s%s%s" % (side, f, SEG[i])
            J.append((n, par, [sx * x, ARM_Y, fz]))
            par = n
            x += L
    p = [WRIST_X + 0.025, ARM_Y - 0.01, 0.062]
    d = norm([0.5, -0.12, 0.86])
    par = side + "Hand"
    for i, L in enumerate(THUMB_LEN):
        n = "%sThumb%s" % (side, THUMB_SEG[i])
        J.append((n, par, [sx * p[0], p[1], p[2]]))
        par = n
        p = add(p, d, L)
        d = norm(add(d, [0.3, 0.0, -0.1]))
    return J


def body_parts(bind):
    parts = []

    def P(name, bone, **kw):
        kw["name"] = name
        kw["rigPart"] = bone
        parts.append(kw)

    # Torso: a barrel loft, quilted, with a dark yoke and harness.
    P("torso", "spine", shape="loft", size=[0.58, 0.42, 0.58], position=[0, 1.2, 0.0], rotation=[-90, 0, 0],
      closed="mirror", color=ORANGE, material="cloth", paint=quilt("y"),
      stations=[
          {"at": 0.0, "profile": [[0, -0.16], [0.17, -0.15], [0.24, -0.04], [0.23, 0.08], [0.15, 0.15], [0, 0.17]]},
          {"at": 0.45, "profile": [[0, -0.2], [0.22, -0.18], [0.29, -0.04], [0.28, 0.1], [0.18, 0.19], [0, 0.21]]},
          {"at": 1.0, "profile": [[0, -0.17], [0.2, -0.15], [0.27, -0.03], [0.25, 0.08], [0.16, 0.15], [0, 0.17]]},
      ])
    P("hips", "hips", shape="sphere", size=[0.46, 0.26, 0.34], position=[0, 0.97, 0], color=ORANGE, material="cloth",
      paint=quilt("y"))
    P("belt", "hips", shape="cylinder", size=[0.6, 0.07, 0.5], position=[0, 1.02, 0], color=DARK, detail=24,
      wrap={"on": ["torso", "hips"], "thickness": 0.025})
    P("buckle", "hips", shape="box", size=[0.09, 0.06, 0.04], position=[0, 1.02, 0.235], bevel=0.01, color=METAL_LT,
      material={"preset": "steel"})
    P("yoke", "spine", shape="cylinder", size=[0.62, 0.12, 0.5], position=[0, 1.43, 0], color=DARK2, detail=24,
      wrap={"on": ["torso"], "thickness": 0.03})
    P("chest-unit", "spine", shape="box", size=[0.14, 0.09, 0.05], position=[0.09, 1.3, 0.22], bevel=0.012, color=DARK)
    P("chest-light", "spine", shape="box", size=[0.07, 0.025, 0.02], position=[0.09, 1.31, 0.245], bevel=0.005,
      color=GLOW, material={"emissive": GLOW, "emissiveStrength": 2.5})
    # Back: a slim courier pack with a light strip.
    P("pack", "spine", shape="box", size=[0.36, 0.38, 0.14], position=[0, 1.27, -0.24], bevel=0.04, color=DARK2)
    P("pack-lid", "spine", shape="box", size=[0.3, 0.06, 0.12], position=[0, 1.47, -0.24], bevel=0.02, color=ORANGE_DK)
    P("pack-light", "spine", shape="box", size=[0.2, 0.025, 0.02], position=[0, 1.3, -0.315], bevel=0.005, color=GLOW,
      material={"emissive": GLOW, "emissiveStrength": 2.5})

    # Helmet: dark collar ring, a dark head with a three-segment light bar, a hollow glass dome.
    P("neck", "spine", shape="cylinder", size=[0.26, 0.16, 0.26], position=[0, 1.47, 0.0], color=DARK, detail=16)
    P("collar", "spine", shape="cylinder", size=[0.4, 0.11, 0.38], position=[0, 1.5, 0.01], color=DARK, detail=24)
    P("head", "head", shape="sphere", size=[0.25, 0.27, 0.25], position=[0, 1.67, 0.02], color=DARK)
    for i, x in enumerate((-0.05, 0.0, 0.05)):
        P("lightbar-%d" % i, "head", shape="box", size=[0.038, 0.022, 0.02], position=[x, 1.69, 0.135], bevel=0.005,
          color=GLOW, material={"emissive": GLOW, "emissiveStrength": 3})
    P("vent", "head", shape="box", size=[0.1, 0.03, 0.03], position=[0, 1.63, 0.125], bevel=0.008, color=METAL)
    P("dome", "head", shape="field", size=[0.4, 0.38, 0.4], position=[0, 1.69, 0.02], color=GLASS,
      material={"preset": "glass", "roughness": 0.05}, lipschitz=1.2,
      field="s.smax(s.onion(s.sphere(x, y, z, 0.5), 0.022), -(y + 0.36), 0.01)")
    P("beacon-stem", "head", shape="cylinder", size=[0.02, 0.08, 0.02], position=[0.0, 1.9, -0.09], color=DARK, detail=8)
    P("beacon", "head", shape="sphere", size=[0.045, 0.045, 0.045], position=[0.0, 1.95, -0.09], color=GLOW,
      material={"emissive": GLOW, "emissiveStrength": 3})

    # Legs: quilted thighs and shins, dark knee pads, big rounded boots.
    for side, sx in (("l", 1), ("r", -1)):
        X = lambda x: sx * x
        P("thigh-" + side, "thigh_" + side, shape="limb", **{"from": [X(LEG_X), 0.9, 0], "to": [X(LEG_X), 0.56, 0.01]},
          radius=0.13, taper=0.85, color=ORANGE, material="cloth", paint=quilt("y"))
        P("knee-" + side, "shin_" + side, shape="sphere", size=[0.19, 0.17, 0.13], position=[X(LEG_X), 0.5, 0.09],
          color=DARK2)
        P("shin-" + side, "shin_" + side, shape="limb", **{"from": [X(LEG_X), 0.47, 0.01], "to": [X(LEG_X), 0.2, 0]},
          radius=0.108, taper=0.92, color=ORANGE, material="cloth", paint=quilt("y"))
        P("boot-" + side, "foot_" + side, shape="sphere", size=[0.27, 0.24, 0.28], position=[X(LEG_X), 0.16, 0.0], color=DARK)
        P("boot-toe-" + side, "foot_" + side, shape="box", size=[0.25, 0.15, 0.37], position=[X(LEG_X), 0.08, 0.08],
          bevel=0.06, color=DARK)
        P("sole-" + side, "foot_" + side, shape="box", size=[0.27, 0.04, 0.41], position=[X(LEG_X), 0.02, 0.08],
          bevel=0.012, color=METAL)
        P("boot-strap-" + side, "foot_" + side, shape="box", size=[0.28, 0.035, 0.16], position=[X(LEG_X), 0.165, 0.05],
          bevel=0.01, color=ORANGE_DK, wrap={"on": ["boot-" + side, "boot-toe-" + side], "thickness": 0.015})
    return parts


SURFACE = {"blend": 0.012, "detail": 360, "budget": 14000, "crease": 55}


def write(path, spec):
    with open(path, "w") as f:
        json.dump(spec, f, indent=1)
    print("wrote", path)


def main():
    # ---- Full body ---------------------------------------------------------------------
    binds = {}
    body = body_parts(None)
    for side, arm_l in (("Left", "_l"), ("Right", "_r")):
        def bind(name, bone, _a=arm_l):
            if bone.endswith("UpperArm"):
                part_rig[name] = "arm" + _a
            elif bone.endswith("LowerArm"):
                part_rig[name] = "forearm" + _a
            else:
                binds.setdefault(bone, []).append(name)
        part_rig = {}
        arm = side_parts(side, bind)
        for p in arm:
            if p["name"] in part_rig:
                p["rigPart"] = part_rig[p["name"]]
        body += arm
    joints = []
    for side, fa in (("Left", "Forearm_L"), ("Right", "Forearm_R")):
        for name, parent, at in hand_joints(side, fa):
            joints.append({"name": name, "parent": parent, "at": at, "binds": binds.get(name, [])})
    sx = {"L": 1, "R": -1}
    bones = {"Hips": [0, 0.95, 0], "Spine": [0, 1.16, 0], "Head": [0, 1.55, 0]}
    for k in ("L", "R"):
        bones["Arm_" + k] = [sx[k] * SH_X, ARM_Y, 0]
        bones["Forearm_" + k] = [sx[k] * ELBOW_X, ARM_Y, 0]
        bones["Thigh_" + k] = [sx[k] * LEG_X, 0.9, 0]
        bones["Shin_" + k] = [sx[k] * LEG_X, 0.5, 0.01]
        bones["Foot_" + k] = [sx[k] * LEG_X, 0.12, 0]
    write(os.path.join(HERE, "courier.spec.json"), {
        "version": 1, "name": "Courier", "kind": "person", "seed": 2026, "scale": 1,
        "rig": {"hipHeight": 0.95, "headPivot": 1.55, "shoulderWidth": SH_X, "bones": bones},
        "joints": joints, "surface": SURFACE, "parts": body,
    })

    # ---- First-person arms: one asset per arm, so each gets the full grid resolution --------
    for side, sxx in (("Left", 1), ("Right", -1)):
        binds = {}
        arm = side_parts(side, lambda name, bone: binds.setdefault(bone, []).append(name))
        joints = [{"name": side + "UpperArm", "at": [sxx * SH_X, ARM_Y, 0], "binds": binds.get(side + "UpperArm", [])},
                  {"name": side + "LowerArm", "parent": side + "UpperArm", "at": [sxx * ELBOW_X, ARM_Y, 0],
                   "binds": binds.get(side + "LowerArm", [])}]
        for name, parent, at in hand_joints(side, side + "LowerArm"):
            joints.append({"name": name, "parent": parent, "at": at, "binds": binds.get(name, [])})
        write(os.path.join(HERE, "courier-arm-%s.spec.json" % side[0].lower()), {
            "version": 1, "name": "Courier Arm %s" % side[0], "kind": "prop", "seed": 2026, "scale": 1,
            "joints": joints, "surface": {"blend": 0.008, "detail": 512, "budget": 7000, "crease": 50},
            "parts": arm,
        })


if __name__ == "__main__":
    main()
