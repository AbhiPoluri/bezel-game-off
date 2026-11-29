"""CMU Graphics Lab motion capture (ASF/AMC, 120 Hz) onto Bezel's mannequin.

CMU's FAQ: "The motion capture data may be copied, modified, or redistributed without
permission." Clips derived from it may ship.

  python -I tools/mb_bake/cmu.py <dir with NNN.asf, NNN_TT.amc> 127_03 out.json   (stick figures, check)

Both skeletons are Y up with the left on +X and the toes along +Z at rest, so no axis swap.
CMU's rest (all DOFs zero) gives every bone an identity world rotation, pointing along its ASF
`direction`; the mannequin's rest is arms down. As for SOMA (rig.py), rotations move across as
world deltas relative to a correspondence pose: each mapped CMU bone turned onto the mannequin
bone's rest direction.
"""
from __future__ import annotations

import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json, math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R
from rig import load_mannequin, _align

INCH = 0.0254
# CMU bone -> mannequin bone (the bone whose world rotation drives it).
CMU_TO_MQ = {
    "root": "Hips", "thorax": "Spine", "head": "Head",
    "lhumerus": "LeftUpperArm", "lradius": "LeftLowerArm", "lhand": "LeftHand",
    "rhumerus": "RightUpperArm", "rradius": "RightLowerArm", "rhand": "RightHand",
    "lfemur": "LeftUpperLeg", "ltibia": "LeftLowerLeg", "lfoot": "LeftFoot", "ltoes": "LeftToes",
    "rfemur": "RightUpperLeg", "rtibia": "RightLowerLeg", "rfoot": "RightFoot", "rtoes": "RightToes",
}
# Mannequin bone -> child, for its rest direction.
MQ_CHILD = {"Spine": "Head", "LeftUpperArm": "LeftLowerArm", "LeftLowerArm": "LeftHand", "LeftHand": "LeftMiddleProximal",
            "RightUpperArm": "RightLowerArm", "RightLowerArm": "RightHand", "RightHand": "RightMiddleProximal",
            "LeftUpperLeg": "LeftLowerLeg", "LeftLowerLeg": "LeftFoot", "LeftFoot": "LeftToes",
            "RightUpperLeg": "RightLowerLeg", "RightLowerLeg": "RightFoot", "RightFoot": "RightToes"}


def _euler(order_axes, angles_deg):
    """Rotation applying the axes in order (x first for 'XYZ'): R = R_last ... R_first."""
    r = R.identity()
    for ax, a in zip(order_axes, angles_deg):
        r = R.from_euler(ax.lower(), a, degrees=True) * r
    return r


class ASF:
    def __init__(self, path):
        lines = [l.strip() for l in open(path, encoding="latin-1").read().replace("\r", "").split("\n")]
        self.unit = 1.0 / 0.45 * INCH
        self.bones = {"root": dict(dir=np.zeros(3), length=0.0, C=R.identity(), dof=["rx", "ry", "rz"])}
        self.children = {}
        i = 0
        while i < len(lines):
            l = lines[i]
            if l.startswith("length") and i < 12:
                self.unit = 1.0 / float(l.split()[1]) * INCH
            if l == "begin" and self.children == {} and ":hierarchy" not in lines[i - 1]:
                b = {}
                i += 1
                while lines[i] != "end":
                    t = lines[i].split()
                    if t[0] == "name":
                        b["name"] = t[1]
                    elif t[0] == "direction":
                        b["dir"] = np.array([float(x) for x in t[1:4]])
                    elif t[0] == "length":
                        b["length"] = float(t[1])
                    elif t[0] == "axis":
                        b["C"] = _euler(t[4], [float(x) for x in t[1:4]])
                    elif t[0] == "dof":
                        b["dof"] = t[1:]
                    i += 1
                b.setdefault("dof", [])
                self.bones[b["name"]] = b
            if l == ":hierarchy":
                i += 2
                while lines[i] != "end":
                    t = lines[i].split()
                    self.children[t[0]] = t[1:]
                    i += 1
            i += 1
        self.parent = {c: p for p, cs in self.children.items() for c in cs}
        self.order = []
        stack = ["root"]
        while stack:
            n = stack.pop(0)
            self.order.append(n)
            stack.extend(self.children.get(n, []))

    def fk(self, frame):
        """World rotation per bone and the world position of each bone's start (its joint) and end."""
        rot, start, end = {}, {}, {}
        rv = frame["root"]
        pos = np.array(rv[:3]) * self.unit
        rot["root"] = _euler("XYZ", rv[3:6])
        start["root"] = end["root"] = pos
        for n in self.order[1:]:
            b = self.bones[n]
            p = self.parent[n]
            vals = frame.get(n, [])
            ang = {"rx": 0.0, "ry": 0.0, "rz": 0.0}
            for d, v in zip(b["dof"], vals):
                ang[d] = v
            M = _euler("XYZ", [ang["rx"], ang["ry"], ang["rz"]])
            rot[n] = rot[p] * b["C"] * M * b["C"].inv()
            start[n] = end[p]
            end[n] = start[n] + rot[n].apply(b["dir"]) * b["length"] * self.unit
        return rot, start, end


def read_amc(path):
    frames, cur = [], None
    for l in open(path, encoding="latin-1").read().replace("\r", "").split("\n"):
        l = l.strip()
        if not l or l.startswith("#") or l.startswith(":"):
            continue
        t = l.split()
        if len(t) == 1 and t[0].isdigit():
            cur = {}
            frames.append(cur)
        elif cur is not None:
            cur[t[0]] = [float(x) for x in t[1:]]
    return frames


class CMURetarget:
    def __init__(self, asf: ASF, mq=None):
        self.asf = asf
        self.mq = mq or load_mannequin()
        self.mq_rest_wq, self.mq_rest_wp = self.mq.fk(self.mq.rest_q)
        idx = self.mq.idx
        # Correspondence: each mapped CMU bone's rest direction turned onto the mannequin's.
        self.A = {}
        for cb, mb in CMU_TO_MQ.items():
            if mb in MQ_CHILD:
                t = self.mq_rest_wp[idx[MQ_CHILD[mb]]] - self.mq_rest_wp[idx[mb]]
                self.A[cb] = _align(asf.bones[cb]["dir"], t)
            else:
                self.A[cb] = R.identity()
        # Toes: the mannequin's toe bone has no child; it points along the foot's line to the toes.
        L = lambda n: asf.bones[n]["length"] * asf.unit
        self.leg = L("lfemur") + L("ltibia")
        mq_leg = np.linalg.norm(self.mq_rest_wp[idx["LeftLowerLeg"]] - self.mq_rest_wp[idx["LeftUpperLeg"]]) + \
            np.linalg.norm(self.mq_rest_wp[idx["LeftFoot"]] - self.mq_rest_wp[idx["LeftLowerLeg"]])
        self.s = mq_leg / self.leg
        self.mq_hips_y = float(self.mq_rest_wp[idx["Hips"]][1])
        self.mq_ankle_y = float(self.mq_rest_wp[idx["LeftFoot"]][1])
        rest = {n: [0.0] * 6 if n == "root" else [0.0] * len(asf.bones[n]["dof"]) for n in asf.order}
        _, st, _ = asf.fk(rest)
        self.rest_root_to_ankle = float(st["root"][1] - st["lfoot"][1])

    def frame(self, f, ground_ankle_y):
        """One AMC frame -> mannequin local quats [48,4] and hips position (feet origin)."""
        rot, start, end = self.asf.fk(f)
        mq = self.mq
        wq = self.mq_rest_wq.copy()
        for cb, mb in CMU_TO_MQ.items():
            m = mq.idx[mb]
            d = rot[cb] * self.A[cb].inv()
            wq[m] = (d * R.from_quat(self.mq_rest_wq[m])).as_quat()
        mapped = {mq.idx[b] for b in CMU_TO_MQ.values()}
        for i, p in enumerate(mq.parents):
            if i not in mapped:
                wq[i] = mq.rest_q[i] if p < 0 else (R.from_quat(wq[p]) * R.from_quat(mq.rest_q[i])).as_quat()
        lq = mq.to_local(wq)
        root = start["root"]
        # Hips height over the lowest the ankles get in the clip (feet on the ground), scaled.
        sh = (self.mq_hips_y - self.mq_ankle_y) / self.rest_root_to_ankle
        hips = np.array([root[0] * self.s, self.mq_ankle_y + (root[1] - ground_ankle_y) * sh, root[2] * self.s])
        return lq, hips

    def clip(self, frames, step=4):
        """Every `step`th frame (120 Hz -> 30 Hz) on the mannequin: (lq [n,48,4], hips [n,3])."""
        ank = []
        for f in frames:
            _, st, _ = self.asf.fk(f)
            ank.append(min(st["lfoot"][1], st["rfoot"][1]))
        g = float(np.percentile(ank, 3))
        out = [self.frame(f, g) for f in frames[::step]]
        return np.array([o[0] for o in out]), np.array([o[1] for o in out])


def load(dirpath, trial):
    subj = trial.split("_")[0]
    asf = ASF(Path(dirpath) / f"{subj}.asf")
    return asf, read_amc(Path(dirpath) / f"{trial}.amc")


if __name__ == "__main__":
    asf, frames = load(sys.argv[1], sys.argv[2])
    rt = CMURetarget(asf)
    lq, hips = rt.clip(frames)
    mq = rt.mq
    pos = []
    for q, h in zip(lq, hips):
        p = mq.rest_pos.copy(); p[mq.idx["Hips"]] = h
        pos.append(mq.fk(q, p)[1].round(4).tolist())
    json.dump({"frames": pos, "parents": mq.parents, "names": mq.names}, open(sys.argv[3], "w"))
    print(f"{sys.argv[2]}: {len(frames)} frames @120 -> {len(lq)} @30, scale {rt.s:.3f}, unit {asf.unit:.4f} m")
