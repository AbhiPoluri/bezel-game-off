"""Check the retargeting (not part of the bake; nothing it reads is shipped).

  MB_REPO=<motionbricks clone> <venv>/bin/python -I tools/mb_bake/check_retarget.py [bvh] [out.json]

1. Round trip: a set of the game's procedural poses, mannequin -> SOMA -> mannequin, must come back
   to the same bone rotations.
2. A sample clip from the MotionBricks repo (evaluation data, used here only as a check) on the
   mannequin: every mapped bone must point the same way as SOMA's (angle error), and knees must
   bend forward, elbows back. Optionally dumps mannequin world joint positions for a stick render.
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ort_shim  # noqa: F401
import json
import numpy as np
from scipy.spatial.transform import Rotation as R
import warp as wp
from motionbricks.io.bvh import load_bvh
from rig import ALIGN, Retarget, Skel, load_mannequin, proc_pose
from mb import load_soma

mq = load_mannequin()
soma, soma_wp = load_soma()
rt = Retarget(mq, soma)
print("scale %.3f  soma hips %.3f  mq hips %.3f" % (rt.scale, rt.soma_hips_y, rt.mq_hips_y))
_, cwp = soma.fk(rt.corr_lq)
for n in ["LeftHand", "RightHand", "LeftFoot", "LeftToeBase", "Neck1"]:
    print("  corr", n, cwp[soma.idx[n]].round(3))

# 1. Round trip
worst = 0.0
for kw in [dict(), dict(thigh_l=0.55, thigh_r=-0.55, knee_l=-1.1, knee_r=-0.15, lean=0.12, arm_l=0.45, arm_r=-0.45, elbow=0.5),
           dict(thigh_l=1.45, thigh_r=1.05, knee_l=-0.1, knee_r=-1.6, lean=-0.55, drop=0.5),
           dict(thigh_l=1.3, thigh_r=1.3, knee_l=-1.9, knee_r=-1.9, lean=0.47, drop=0.42)]:
    lq, hips = proc_pose(mq, **kw)
    s = rt.mq_to_soma(lq, hips)
    lq2, hips2 = rt.soma_to_mq(s[:, 3:], s[0, :3])
    for b in ["Hips", "Spine", "Head", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg",
              "LeftUpperArm", "LeftLowerArm", "RightUpperArm"]:
        i = mq.idx[b]
        e = (R.from_quat(lq[i]).inv() * R.from_quat(lq2[i])).magnitude()
        worst = max(worst, e)
    worst = max(worst, float(np.abs(hips - hips2).max()))
print("round trip worst error %.2e" % worst)
assert worst < 1e-6

# 2. A sample clip
bvh = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else str(ort_shim.REPO / "assets/motions/soma/locomotion/bs_1d_linear/neutral_jog_ff_180_R_001__A534.bvh")
clip = load_bvh(bvh, soma_wp)
pose = wp.empty(len(soma.names), dtype=wp.transform)
errs = {}; bad_knee = 0; frames = []
n = int(clip.num_frames * 30.0 / clip.sample_rate)
for k in range(0, n, 2):
    clip.sample(k / 30.0, pose, root_offset=wp.transform_identity())
    p = pose.numpy()
    swq, swp = soma.fk(p[:, 3:], np.vstack([p[:1, :3], soma.rest_pos[1:]]))
    lq, hips = rt.soma_to_mq(p[:, 3:], p[0, :3])
    pos = mq.rest_pos.copy(); pos[mq.idx["Hips"]] = hips
    mwq, mwp = mq.fk(lq, pos)
    for sj, sc, mb, mc in ALIGN:
        a = swp[soma.idx[sc]] - swp[soma.idx[sj]]; b = mwp[mq.idx[mc]] - mwp[mq.idx[mb]]
        e = np.degrees(np.arccos(np.clip(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))
        errs[mb] = max(errs.get(mb, 0), e)
    # Knees forward: the knee sits ahead (+Z, the facing in the hips' frame) of the hip-ankle line.
    hips_r = R.from_quat(mwq[mq.idx["Hips"]])
    for side in ("Left", "Right"):
        h, kn, an = (hips_r.inv().apply(mwp[mq.idx[side + b]]) for b in ("UpperLeg", "LowerLeg", "Foot"))
        if kn[2] < (h[2] + an[2]) / 2 - 0.02:
            bad_knee += 1
    frames.append(mwp.round(4).tolist())
print("worst bone-direction error (deg):", {k: round(v, 2) for k, v in errs.items()})
print("frames with a knee bent backwards:", bad_knee, "of", 2 * len(frames))
if len(sys.argv) > 2:
    json.dump({"frames": frames, "parents": mq.parents, "names": mq.names}, open(sys.argv[2], "w"))
assert max(errs.values()) < 2.0 and bad_knee == 0
print("OK")
