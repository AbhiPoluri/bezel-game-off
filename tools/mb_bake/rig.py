"""Retargeting between Bezel's mannequin (assets/characters/mannequin.glb) and the SOMA skeleton
MotionBricks generates on. Pure numpy/scipy: no Warp, no engine, so it can be tested on its own.

Both skeletons are Y up, metres, facing +Z with their left on +X, so no axis swap is needed.
Rotations transfer in world space relative to a *correspondence pose* on each side: the
mannequin's rest (standing, arms down) and SOMA's reference pose with each mapped bone turned to
point the way the mannequin's bone points at rest (SOMA's reference is a T-pose). A world delta
D = W_soma * inv(W_soma_corr) is the same rotation as W_mq * inv(W_mq_rest).

Quaternions are xyzw (scipy, Warp's wp.transform and Godot's Quaternion all agree).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

HERE = Path(__file__).resolve().parent

# SOMA joint -> mannequin bone. Mannequin's single Spine takes SOMA's Chest (the end of the
# Spine1/Spine2/Chest chain); the neck folds into Head.
SOMA_TO_MQ = {
    "Hips": "Hips", "Chest": "Spine", "Head": "Head",
    "LeftArm": "LeftUpperArm", "LeftForeArm": "LeftLowerArm", "LeftHand": "LeftHand",
    "RightArm": "RightUpperArm", "RightForeArm": "RightLowerArm", "RightHand": "RightHand",
    "LeftLeg": "LeftUpperLeg", "LeftShin": "LeftLowerLeg", "LeftFoot": "LeftFoot", "LeftToeBase": "LeftToes",
    "RightLeg": "RightUpperLeg", "RightShin": "RightLowerLeg", "RightFoot": "RightFoot", "RightToeBase": "RightToes",
}
# Bones whose direction defines the correspondence pose: (soma joint, soma child, mq bone, mq child).
ALIGN = [
    ("Chest", "Neck1", "Spine", "Head"),
    ("LeftArm", "LeftForeArm", "LeftUpperArm", "LeftLowerArm"),
    ("LeftForeArm", "LeftHand", "LeftLowerArm", "LeftHand"),
    ("LeftHand", "LeftHandMiddle1", "LeftHand", "LeftMiddleProximal"),
    ("RightArm", "RightForeArm", "RightUpperArm", "RightLowerArm"),
    ("RightForeArm", "RightHand", "RightLowerArm", "RightHand"),
    ("RightHand", "RightHandMiddle1", "RightHand", "RightMiddleProximal"),
    ("LeftLeg", "LeftShin", "LeftUpperLeg", "LeftLowerLeg"),
    ("LeftShin", "LeftFoot", "LeftLowerLeg", "LeftFoot"),
    ("LeftFoot", "LeftToeBase", "LeftFoot", "LeftToes"),
    ("RightLeg", "RightShin", "RightUpperLeg", "RightLowerLeg"),
    ("RightShin", "RightFoot", "RightLowerLeg", "RightFoot"),
    ("RightFoot", "RightToeBase", "RightFoot", "RightToes"),
]
# The bones the game plays (body_rig.gd): everything mapped, in mannequin order.
MQ_PLAYED = ["Hips", "Spine", "Head", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "LeftToes",
             "RightUpperLeg", "RightLowerLeg", "RightFoot", "RightToes",
             "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm", "RightLowerArm", "RightHand"]


def _align(a: np.ndarray, b: np.ndarray) -> R:
    """Smallest rotation turning direction a onto direction b."""
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    axis = np.cross(a, b); s = np.linalg.norm(axis); c = float(np.dot(a, b))
    if s < 1e-9:
        return R.identity() if c > 0 else R.from_rotvec(np.pi * np.array([0, 0, 1.0]))
    return R.from_rotvec(axis / s * np.arctan2(s, c))


class Skel:
    """A joint hierarchy with local rest transforms; parents come before children."""

    def __init__(self, names, parents, rest_pos, rest_q):
        self.names = list(names)
        self.idx = {n: i for i, n in enumerate(self.names)}
        self.parents = list(parents)
        self.rest_pos = np.asarray(rest_pos, float)
        self.rest_q = np.asarray(rest_q, float)
        assert all(p < i for i, p in enumerate(self.parents))

    def fk(self, local_q: np.ndarray, local_pos: np.ndarray | None = None):
        """World rotations (as quats) and positions from local ones."""
        pos = self.rest_pos if local_pos is None else local_pos
        n = len(self.names)
        wq = np.zeros((n, 4)); wp_ = np.zeros((n, 3))
        for i, p in enumerate(self.parents):
            if p < 0:
                wq[i] = local_q[i]; wp_[i] = pos[i]
            else:
                rp = R.from_quat(wq[p])
                wq[i] = (rp * R.from_quat(local_q[i])).as_quat()
                wp_[i] = wp_[p] + rp.apply(pos[i])
        return wq, wp_

    def to_local(self, world_q: np.ndarray) -> np.ndarray:
        out = np.zeros_like(world_q)
        for i, p in enumerate(self.parents):
            out[i] = world_q[i] if p < 0 else (R.from_quat(world_q[p]).inv() * R.from_quat(world_q[i])).as_quat()
        return out


def load_mannequin() -> Skel:
    bones = json.load(open(HERE / "mannequin_skel.json"))
    return Skel([b["name"] for b in bones], [b["parent"] for b in bones],
                [b["rest_pos"] for b in bones], [b["rest_q"] for b in bones])


class Retarget:
    """Both directions between a mannequin pose and a SOMA pose."""

    def __init__(self, mq: Skel, soma: Skel):
        self.mq, self.soma = mq, soma
        self.mq_rest_wq, self.mq_rest_wp = mq.fk(mq.rest_q)
        # SOMA correspondence pose: reference locals, each ALIGN bone turned onto the mannequin's.
        lq = soma.rest_q.copy()
        for sj, sc, mb, mc in ALIGN:
            wq, wpos = soma.fk(lq)
            i, c = soma.idx[sj], soma.idx[sc]
            d = wpos[c] - wpos[i]
            t = self.mq_rest_wp[mq.idx[mc]] - self.mq_rest_wp[mq.idx[mb]]
            new_w = _align(d, t) * R.from_quat(wq[i])
            p = soma.parents[i]
            lq[i] = (R.from_quat(wq[p]).inv() * new_w).as_quat()
        self.corr_lq = lq
        self.corr_wq, self.corr_wp = soma.fk(lq)
        # Leg length (hip to ankle) sets the scale between the two.
        def leg(sk, wp_, a, b, c):
            return np.linalg.norm(wp_[sk.idx[b]] - wp_[sk.idx[a]]) + np.linalg.norm(wp_[sk.idx[c]] - wp_[sk.idx[b]])
        self.scale = leg(mq, self.mq_rest_wp, "LeftUpperLeg", "LeftLowerLeg", "LeftFoot") / \
            leg(soma, self.corr_wp, "LeftLeg", "LeftShin", "LeftFoot")
        self.mq_hips_y = float(self.mq_rest_wp[mq.idx["Hips"]][1])
        self.soma_hips_y = float(self.corr_wp[soma.idx["Hips"]][1])

    # --- SOMA -> mannequin ---------------------------------------------------------------
    def soma_to_mq(self, soma_lq: np.ndarray, soma_root_pos: np.ndarray):
        """SOMA local quats [77,4] + root position -> mannequin local quats [48,4], hips position."""
        swq, _ = self.soma.fk(soma_lq, self._soma_pos(soma_root_pos))
        mq = self.mq
        wq = self.mq_rest_wq.copy()
        for sj, mb in SOMA_TO_MQ.items():
            i, m = self.soma.idx[sj], mq.idx[mb]
            d = R.from_quat(swq[i]) * R.from_quat(self.corr_wq[i]).inv()
            wq[m] = (d * R.from_quat(self.mq_rest_wq[m])).as_quat()
        # Bones not mapped (Root, fingers) keep their rest local rotation: rebuild their world.
        mapped = {mq.idx[b] for b in SOMA_TO_MQ.values()}
        for i, p in enumerate(mq.parents):
            if i not in mapped:
                wq[i] = mq.rest_q[i] if p < 0 else (R.from_quat(wq[p]) * R.from_quat(mq.rest_q[i])).as_quat()
        lq = mq.to_local(wq)
        hips = np.array([soma_root_pos[0] * self.scale,
                         self.mq_hips_y + (soma_root_pos[1] - self.soma_hips_y) * self.scale,
                         soma_root_pos[2] * self.scale])
        return lq, hips

    # --- mannequin -> SOMA ---------------------------------------------------------------
    def mq_to_soma(self, mq_lq: np.ndarray, mq_hips: np.ndarray):
        """Mannequin local quats [48,4] + hips position -> SOMA local transforms [77,7] (pos, xyzw)."""
        pos = self.mq.rest_pos.copy(); pos[self.mq.idx["Hips"]] = mq_hips
        mwq, _ = self.mq.fk(mq_lq, pos)
        soma, n = self.soma, len(self.soma.names)

        def delta(mb):
            m = self.mq.idx[mb]
            return R.from_quat(mwq[m]) * R.from_quat(self.mq_rest_wq[m]).inv()
        d_hips, d_chest, d_head = delta("Hips"), delta("Spine"), delta("Head")
        override = {}
        for sj, mb in SOMA_TO_MQ.items():
            override[soma.idx[sj]] = delta(mb)
        # Spread the spine and neck bends over the in-between joints.
        q_sp = d_chest * d_hips.inv(); q_nk = d_head * d_chest.inv()
        for name, frac, base, q in (("Spine1", 1 / 3, d_hips, q_sp), ("Spine2", 2 / 3, d_hips, q_sp),
                                    ("Neck1", 1 / 3, d_chest, q_nk), ("Neck2", 2 / 3, d_chest, q_nk)):
            override[soma.idx[name]] = R.from_rotvec(q.as_rotvec() * frac) * base
        wq = np.zeros((n, 4))
        for i, p in enumerate(soma.parents):
            if i in override:
                wq[i] = (override[i] * R.from_quat(self.corr_wq[i])).as_quat()
            else:
                wq[i] = self.corr_lq[i] if p < 0 else (R.from_quat(wq[p]) * R.from_quat(self.corr_lq[i])).as_quat()
        lq = soma.to_local(wq)
        root = np.array([mq_hips[0] / self.scale, self.soma_hips_y + (mq_hips[1] - self.mq_hips_y) / self.scale,
                         mq_hips[2] / self.scale])
        out = np.zeros((n, 7))
        out[:, :3] = self._soma_pos(root)
        out[:, 3:] = lq
        return out

    def _soma_pos(self, root):
        p = self.soma.rest_pos.copy(); p[0] = root
        return p


# --- The game's procedural key poses (a port of body_rig.gd's pose maths) --------------------

def proc_pose(mq: Skel, thigh_l=0.0, thigh_r=0.0, knee_l=0.0, knee_r=0.0, lean=0.0, drop=0.0,
              arm_l=0.0, arm_r=0.0, elbow=0.0, foot_l=None, foot_r=None, head=None, extra=None):
    """Mannequin local quats and hips position for body_rig's pose parameters. Angles are about each
    bone's local X (legs and spine have local Z forward: + swings a thigh forward, leans the spine
    forward). `extra` maps bone name -> rotvec (local) applied after the rest, for arm reaches."""
    lq = mq.rest_q.copy()

    def rot(n, a, axis=(1.0, 0, 0)):
        i = mq.idx[n]
        lq[i] = (R.from_quat(mq.rest_q[i]) * R.from_rotvec(np.asarray(axis) * a)).as_quat()
    rot("LeftUpperLeg", thigh_l); rot("RightUpperLeg", thigh_r)
    rot("LeftLowerLeg", knee_l); rot("RightLowerLeg", knee_r)
    rot("LeftFoot", -(thigh_l + knee_l) * 0.7 if foot_l is None else foot_l)
    rot("RightFoot", -(thigh_r + knee_r) * 0.7 if foot_r is None else foot_r)
    rot("Spine", lean)
    rot("Head", -lean * 0.6 if head is None else head)
    # The arms' local X runs along the body (world Z) at rest, so a pitch is about local Z:
    # -Z on the left, +Z on the right. + swings the arm forward, + elbow bends the forearm up.
    # (body_rig.gd's procedural arms rotate about local X, which swings them sideways.)
    rot("LeftUpperArm", arm_l, (0, 0, -1.0)); rot("RightUpperArm", arm_r, (0, 0, 1.0))
    rot("LeftLowerArm", elbow, (0, 0, -1.0)); rot("RightLowerArm", elbow, (0, 0, 1.0))
    for n, rv in (extra or {}).items():
        i = mq.idx[n]
        lq[i] = (R.from_quat(lq[i]) * R.from_rotvec(np.asarray(rv, float))).as_quat()
    hips = mq.rest_pos[mq.idx["Hips"]] - np.array([0, drop, 0])
    return lq, hips
