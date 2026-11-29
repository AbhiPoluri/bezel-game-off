"""Bake Bezel's body clips with NVIDIA MotionBricks (offline; the game only plays the result).

  MB_REPO=<motionbricks clone> <venv>/bin/python -I tools/mb_bake/bake.py [--only run_fast,idle] [--review DIR]

Needs a clone of github.com/NVlabs/motionbricks with its LFS ONNX model
(motionbricks/assets/onnx/soma/mmm_v6_soma_fp32.onnx) and a Python 3.12 env with warp-lang (CPU),
onnxruntime, usd-core, numpy, scipy and pillow. ort_shim.py runs the engine on ONNX Runtime on
the CPU (no TensorRT/CUDA): about 30 ms a generation, the whole set in under a minute.

Every clip starts from the game's own poses: the mannequin's rest pose and body_rig.gd's
procedural key poses, retargeted onto the SOMA skeleton (rig.py). Those are the context and the
targets; MotionBricks generates the motion between them. The sample clips in the MotionBricks
repo are not read here (their licence forbids shipping anything made from them).

Writes assets/characters/anims/body_clips.json: per clip, 30 Hz frames of the mannequin's
played bones (local pose rotations, xyzw) and the hips offset from rest, plus metadata
body_rig.gd uses (loop, stride, how the clip is driven). --review writes a stick-figure contact
sheet per clip.
"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ort_shim  # noqa: F401  (must be first)
import argparse, json, math, time
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp
import warp as wp
from motionbricks.model.config import MotionBricksInferenceConfig
from motionbricks.model.soma.contract import SOMA_N1_FP32_ONNX_PATH
from motionbricks.model.soma.engine import MotionBricksSOMAEngine
from rig import MQ_PLAYED, Retarget, load_mannequin, proc_pose
from mb import load_soma
import sheet as sheetmod
import cmu as cmumod

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets/characters/anims/body_clips.json"
FPS = 30.0
SEED = 7  # the model samples tokens; a fixed seed keeps a re-bake the same


class Baker:
    def __init__(self):
        self.mq = load_mannequin()
        self.soma, self.soma_wp = load_soma()
        self.rt = Retarget(self.mq, self.soma)
        self.s = self.rt.scale  # mannequin metres per SOMA metre
        t0 = time.time()
        self.eng = MotionBricksSOMAEngine(SOMA_N1_FP32_ONNX_PATH)
        print("engine %.1fs" % (time.time() - t0), flush=True)
        nj = len(self.soma.names)
        self.ctx = self.eng.create_input(self.soma_wp)
        self.tgt = self.eng.create_input(self.soma_wp)
        self.out = self.eng.create_output(self.soma_wp)
        self.nj = nj

    # --- poses ------------------------------------------------------------------------------
    def pose(self, root=(0.0, 0.0, 0.0), yaw=0.0, pitch=0.0, roll=0.0, **kw):
        """A procedural mannequin pose (rig.proc_pose kwargs) placed with its feet-origin at `root`
        (game metres), as a SOMA local pose [77,7]. pitch/roll tilt the whole body about the hips."""
        lq, hips = proc_pose(self.mq, **kw)
        h = self.mq.idx["Hips"]
        if yaw or pitch or roll:
            lq[h] = (R.from_euler("YXZ", [yaw, pitch, roll]) * R.from_quat(lq[h])).as_quat()
        hips = hips + np.asarray(root, float)
        return self.rt.mq_to_soma(lq, hips)

    def run_kw(self, phase, amt=1.0, stride_amp=0.55):
        """body_rig.gd's run cycle at a phase (radians)."""
        s, c = math.sin(phase), math.cos(phase)
        return dict(thigh_l=stride_amp * s * amt, thigh_r=-stride_amp * s * amt,
                    knee_l=-(0.15 + 0.95 * max(0.0, -c)) * amt, knee_r=-(0.15 + 0.95 * max(0.0, c)) * amt,
                    lean=0.12 * amt, drop=0.03 * abs(s) * amt, arm_l=-0.6 * s * amt, arm_r=0.6 * s * amt,
                    elbow=0.2 + 1.1 * amt)

    def run_window(self, v, t0, n=4, z0=0.0, amt=1.0, y=0.0, extra=None):
        """n procedural run frames at speed v (game m/s) from time t0, moving +Z."""
        out = []
        for i in range(n):
            t = t0 + i / FPS
            kw = self.run_kw(t * v / 2.4 * math.pi, amt)
            kw.update(extra or {})
            out.append(self.pose(root=(0, y, z0 + v * (t - t0)), **kw))
        return np.array(out)

    def held(self, p, n=4, vel=(0, 0, 0)):
        """A pose held for n frames, its root moving at vel (game m/s)."""
        out = []
        for i in range(n):
            q = p.copy(); q[0, :3] = q[0, :3] + np.asarray(vel) / self.s * (i / FPS)
            out.append(q)
        return np.array(out)

    # --- generation ---------------------------------------------------------------------------
    def gen(self, ctx, tgt, tokens=None):
        """Generate from 4 context poses to 1-4 target poses (SOMA local, root in SOMA world).
        Returns the valid frames [n,77,7]: frame 0 is the last context pose, the last frame the
        first target pose."""
        wp.copy(self.ctx.poses, wp.array(np.ascontiguousarray(ctx, np.float32), dtype=wp.transform))
        self.ctx._num_poses = 4
        t = wp.array(np.ascontiguousarray(tgt, np.float32), dtype=wp.transform)
        self.tgt.update_from_poses(t)
        cfg = MotionBricksInferenceConfig(allowed_token_counts=tuple(tokens)) if tokens else MotionBricksInferenceConfig()
        self.eng.generate_animation(self.ctx, self.tgt, self.out, config=cfg)
        n = self.out.num_frames
        return self.out.poses.numpy()[:n].copy()

    def chain(self, ctx, steps):
        """Run generations back to back. steps: list of (target poses, keep frames or None, tokens).
        Each step continues from the last 4 frames it kept. Returns all kept frames (after ctx)."""
        frames = list(ctx)
        for tgt, keep, tokens in steps:
            if callable(tgt):
                tgt = tgt(np.array(frames))
            g = self.gen(np.array(frames[-4:]), tgt, tokens)
            g = g[1:] if keep is None else g[1:keep + 1]
            frames.extend(g)
        return np.array(frames[len(ctx):])

    # --- conversion -------------------------------------------------------------------------
    def to_mq(self, frames):
        """SOMA frames -> (mannequin local quats [n,48,4], hips positions [n,3])."""
        lqs, hs = [], []
        for f in frames:
            lq, h = self.rt.soma_to_mq(f[:, 3:], f[0, :3])
            lqs.append(lq); hs.append(h)
        return np.array(lqs), np.array(hs)

    def positions(self, lq, hips):
        out = []
        for q, h in zip(lq, hips):
            pos = self.mq.rest_pos.copy(); pos[self.mq.idx["Hips"]] = h
            out.append(self.mq.fk(q, pos)[1])
        return np.array(out)


def heading(lq_hips):
    """Yaw (about +Y) of the hips' forward (+Z) direction."""
    f = R.from_quat(lq_hips).apply([0, 0, 1.0])
    return math.atan2(f[0], f[2])


def unyaw(lq, hips, yaw, about):
    """Turn a clip by -yaw about the vertical through `about` (xz)."""
    r = R.from_euler("y", -yaw)
    h = MQ_IDX["Hips"]
    lq = lq.copy(); hips = hips.copy()
    for i in range(len(lq)):
        lq[i, h] = (r * R.from_quat(lq[i, h])).as_quat()
        d = hips[i] - np.array([about[0], 0, about[1]])
        hips[i] = r.apply(d) + np.array([about[0], 0, about[1]])
    return lq, hips


def find_loop(feat, lo, hi, start_min, k_blend):
    """Best period P in [lo,hi] and start i (>= start_min) with frame i ~ frame i+P."""
    best = None
    n = len(feat)
    for P in range(lo, hi + 1):
        for i in range(max(start_min, k_blend), n - P - 1):
            d = np.linalg.norm(feat[i] - feat[i + P]) + 0.5 * np.linalg.norm((feat[i + 1] - feat[i]) - (feat[i + P + 1] - feat[i + P]))
            if best is None or d < best[0]:
                best = (d, i, P)
    return best


def make_loop(lq, hips, i, P, k):
    """Frames i..i+P-1, the last k blended toward the frames just before i, so frame P-1 runs into 0."""
    L = lq[i:i + P].copy(); H = hips[i:i + P].copy()
    for j in range(P - k, P):
        w = (j - (P - k) + 1) / (k + 1)
        src = i + j - P
        for b in range(lq.shape[1]):
            a, c = R.from_quat(lq[i + j, b]), R.from_quat(lq[src, b])
            L[j, b] = Slerp([0, 1], R.concatenate([a, c]))(w).as_quat()
        H[j] = (1 - w) * hips[i + j] + w * hips[src]
    return L, H


MQ_IDX = {}


def pack(name, lq, hips, mq, **meta):
    """Clip record: hips offset from rest (x,y,z) then the played bones' quats, per frame."""
    rest = mq.rest_pos[mq.idx["Hips"]]
    idx = [mq.idx[b] for b in MQ_PLAYED]
    frames = []
    for q, h in zip(lq, hips):
        # Keep quats in one hemisphere per bone track so the game's slerp/nlerp takes the short way.
        frames.append(np.concatenate([h - rest, q[idx].reshape(-1)]))
    F = np.array(frames)
    for b in range(len(idx)):
        sl = slice(3 + 4 * b, 7 + 4 * b)
        for f in range(1, len(F)):
            if np.dot(F[f, sl], F[f - 1, sl]) < 0:
                F[f, sl] *= -1
    rec = {"frames": np.round(F, 4).tolist(), "n": len(F)}
    rec.update(meta)
    return name, rec


# ---------------------------------------------------------------------------------------------
# Recipes. Each returns (lq [n,48,4], hips [n,3], meta) in mannequin space, facing +Z.

RECIPES = {}
TRY = [0]  # which try of a clip this is: recipes vary their targets with pick()


def pick(*vals):
    """One of vals by try number: the model is deterministic for a given input, so tries differ
    by their targets (lead distance, timing, how deep a pose)."""
    return vals[TRY[0] % len(vals)]


def recipe(name):
    def deco(f):
        RECIPES[name] = f
        return f
    return deco


# --- shared pose sets (game-side parameters, as in body_rig.gd) ------------------------------
CROUCH = dict(thigh_l=1.1, thigh_r=1.1, knee_l=-1.9, knee_r=-1.9, lean=0.35, drop=0.42, elbow=0.6)
TUCK = dict(thigh_l=0.75, thigh_r=0.35, knee_l=-1.2, knee_r=-0.9, lean=0.15, arm_l=0.5, arm_r=0.3, elbow=0.9)
SLIDES = {  # body_rig.gd's four slide styles
    0: dict(thigh_l=1.45, knee_l=-0.1, thigh_r=1.05, knee_r=-1.6, lean=-0.55, drop=0.5, arm_l=0.3, arm_r=-0.6, elbow=0.4),
    1: dict(thigh_l=1.05, knee_l=-1.6, thigh_r=1.45, knee_r=-0.1, lean=-0.55, drop=0.5, arm_l=-0.6, arm_r=0.3, elbow=0.4),
    2: dict(thigh_l=1.4, knee_l=-0.15, thigh_r=1.35, knee_r=-0.2, lean=-0.65, drop=0.55, arm_l=-0.4, arm_r=-0.4, elbow=0.3),
    3: dict(thigh_l=0.25, knee_l=-1.95, thigh_r=0.2, knee_r=-1.95, lean=-0.12, drop=0.5, arm_l=0.2, arm_r=0.2, elbow=0.8),
}
G_UP, G_DOWN = 23.4, 31.6  # game gravity, m/s^2: rising (800u x 1.15) and falling (x 1.35)
JUMP_V = 7.75              # jump_speed_u 305 -> m/s


def ground_y(b):
    """SOMA root height when standing at the game's ground (y = 0)."""
    return b.rt.soma_hips_y


def to_game(b, frames):
    lq, hips = b.to_mq(frames)
    return lq, hips


def resample(lq, hips, src):
    """Frames at fractional indices src (array), slerped per bone."""
    n = len(lq)
    L = np.zeros((len(src),) + lq.shape[1:]); H = np.zeros((len(src), 3))
    for k, f in enumerate(src):
        i = int(np.clip(math.floor(f), 0, n - 1)); j = min(i + 1, n - 1); w = float(f - i)
        H[k] = (1 - w) * hips[i] + w * hips[j]
        for bn in range(lq.shape[1]):
            if w < 1e-6:
                L[k, bn] = lq[i, bn]
            else:
                L[k, bn] = Slerp([0, 1], R.concatenate([R.from_quat(lq[i, bn]), R.from_quat(lq[j, bn])]))(w).as_quat()
    return L, H


def warm_run(b, v, gens=2):
    """A few generations of running at v from body_rig's run poses: context for other clips."""
    ctx = b.run_window(v, 0.0)
    steps = [(lambda fr: b.run_window(v, 0.0, z0=float(fr[-1][0, 2]) * b.s + v), 20, None)] * gens
    return b.chain(ctx, steps)


def strip_travel(hips, keep_y=True):
    H = hips.copy(); H[:, 0] = 0.0; H[:, 2] = 0.0
    return H


@recipe("idle")
def _(b):
    """Standing: rest pose to rest pose with a small shift of weight between, so it breathes."""
    rest = b.pose()
    mid = b.pose(root=(0.04, 0, 0.0), lean=0.03)
    fr = b.chain(b.held(rest), [(b.held(mid), None, (12,)), (b.held(rest), None, (12,))])
    lq, h = to_game(b, fr)
    return lq, strip_travel(h), dict(loop=True, drive="time")


@recipe("stop")
def _(b):
    """Run (6 m/s) to standing still about 1.6 m on."""
    warm = warm_run(b, 6.0)
    z = float(warm[-1][0, 2]) * b.s
    fr = b.gen(warm[-4:], b.held(b.pose(root=(0, 0, z + 1.6))), (8, 9, 10))
    lq, h = to_game(b, fr)
    vz = np.gradient(h[:, 2]) * FPS
    return lq, strip_travel(h), dict(loop=False, drive="time", vz=np.round(vz, 2).tolist())


@recipe("crouch_idle")
def _(b):
    c = b.pose(**CROUCH)
    c2 = b.pose(root=(0.03, 0, 0), **dict(CROUCH, lean=0.4))
    fr = b.chain(b.held(c), [(b.held(c2), None, (10,)), (b.held(c), None, (10,))])
    lq, h = to_game(b, fr)
    return lq, strip_travel(h), dict(loop=True, drive="time")


@recipe("crouch_walk")
def _(b):
    """Crouch-walk: body_rig's run cycle at a short stride, crouched deep, at a sneak."""
    v = 1.4  # the game crouch-walks at 3.56 m/s, but the model only keeps a crouch at sneaking pace; at 2+ it stands up into a run
    def win(t0, z0):
        out = []
        for i in range(4):
            t = t0 + i / FPS
            kw = b.run_kw(t * v / 1.6 * math.pi, 0.6)
            for k in ("thigh_l", "thigh_r"):
                kw[k] += 1.1
            for k in ("knee_l", "knee_r"):
                kw[k] -= 1.6
            kw["lean"] += 0.4; kw["drop"] = 0.45; kw["elbow"] = 1.0
            out.append(b.pose(root=(0, 0, z0 + v * (t - t0)), **kw))
        return np.array(out)
    # The model straightens a crouch toward a run; the deeper the targets, the lower it stays.
    # (Shorter keeps, to make the targets count for more, sent the chain off into the air.)
    steps = [(lambda fr: win(0.0, float(fr[-1][0, 2]) * b.s + v), 20, None)] * 6
    frames = b.chain(win(0.0, 0.0), steps)
    # The model only keeps a crouch at a sneak's stride (0.56 m); the game crouch-walks at
    # 3.56 m/s, which spun those legs at 8-9 steps a second. Half again the swing: 0.8 m.
    return loop_from(b, frames, "crouch_walk", gains={"LeftUpperLeg": 1.5, "RightUpperLeg": 1.5, "LeftLowerLeg": 1.3,
                                                       "RightLowerLeg": 1.3, "LeftFoot": 1.2, "RightFoot": 1.2,
                                                       "LeftUpperArm": 1.3, "RightUpperArm": 1.3})


def loop_from(b, frames, label, lo=14, hi=36, start=30, gains=None):
    lq, hips = b.to_mq(frames)
    yaw = np.mean([heading(q[MQ_IDX["Hips"]]) for q in lq[start:]])
    lq, hips = unyaw(lq, hips, yaw, (0.0, 0.0))
    pos = b.positions(lq, hips)
    feat = (pos - pos[:, MQ_IDX["Hips"]:MQ_IDX["Hips"] + 1]).reshape(len(pos), -1)
    d, i, P = find_loop(feat, lo, hi, start, 4)
    L, H = make_loop(lq, hips, i, P, 4)
    stride = float(hips[i + P, 2] - hips[i, 2])
    H = H.copy(); H[:, 0] -= H[:, 0].mean(); H[:, 2] = 0.0
    if gains:
        # A longer stride from the same cycle: the swing scaled up, the stride with it (by how
        # much faster the legs now sweep back), so phase lock asks for fewer steps a second.
        raw = planted_speed(b, L, H, P)
        L = knees_bent(b, exaggerate(L, gains))
        H = ground(b, L, H, 0.0)
        stride *= planted_speed(b, L, H, P) / max(raw, 1e-6)
    # Start every loop at the same point of the gait (left foot furthest ahead of the right), so
    # body_rig can blend two speeds' loops at one shared phase.
    p = b.positions(L, H)
    lf, rf = MQ_IDX["LeftFoot"], MQ_IDX["RightFoot"]
    k0 = int(np.argmax(p[:, lf, 2] - p[:, rf, 2]))
    L = np.roll(L, -k0, axis=0); H = np.roll(H, -k0, axis=0)
    print(f"  {label}: loop at {i}, period {P} ({P / 30:.2f} s), stride {stride:.2f} m -> {stride / (P / 30):.2f} m/s, seam {d:.3f}")
    return L, H, dict(loop=True, stride_m=round(stride, 4), speed=round(stride / (P / 30), 3), drive="distance")


def sim_mantle_path(t, h, d):
    """player.gd _tick_mantle's feet path from (0,0,0) to (0,h,d) at progress t."""
    rise = min(max(t / 0.6, 0.0), 1.0); over = min(max((t - 0.45) / 0.55, 0.0), 1.0)
    rise = 1.0 - (1.0 - rise) ** 2; over = over * over * (3.0 - 2.0 * over)
    return np.array([0.0, h * rise, d * over])


def ledge(b, v_in, h, d, v_out, label, tokens=(6, 7, 8)):
    """Onto a ledge h high, d ahead: by mantle progress (0..1). The clip's hips are stored
    relative to the sim's own mantle path, so the body moves as the model's does."""
    warm = warm_run(b, v_in) if v_in > 0.5 else np.array([b.pose()] * 4)
    z = float(warm[-1][0, 2]) * b.s
    d_t = d * pick(1.0, 0.8, 1.25)
    tgt = b.run_window(v_out, 0.0, z0=z + d_t, y=h) if v_out > 2 else b.held(b.pose(root=(0, h, z + d_t)), vel=(0, 0, v_out))
    g = b.gen(warm[-4:], tgt, (pick(*tokens),))
    lq, hips = to_game(b, g)
    n = 16
    src = np.linspace(0, len(g) - 1, n)
    L, H = resample(lq, hips, src)
    rest = b.mq.rest_pos[b.mq.idx["Hips"]]
    z0 = hips[0, 2]
    for k in range(n):
        t = k / (n - 1)
        H[k] = H[k] - np.array([0, 0, z0]) - sim_mantle_path(t, h, d) - rest + rest
        H[k, 0] = 0.0
    y = (g[:, 0, 1] - ground_y(b)) * b.s
    print(f"  {label}: {len(g)} frames, root height {y.min():.2f}..{y.max():.2f} (ledge {h})")
    return L, H, dict(loop=False, drive="progress")


@recipe("mantle")
def _(b):
    return ledge(b, 3.5, 1.6, 0.7, 3.5, "mantle")


@recipe("vault")
def _(b):
    return ledge(b, 6.5, 0.9, 1.2, 6.2, "vault", (6, 7))


@recipe("climb")
def _(b):
    """Scramble up a face: run in, then body_rig's climb pose a metre up the wall, arms reaching."""
    warm = warm_run(b, 5.0)
    z = float(warm[-1][0, 2]) * b.s
    reach = dict(thigh_l=1.0, thigh_r=0.3, knee_l=-1.3, knee_r=-1.0, lean=0.05, arm_l=2.7, arm_r=2.4, elbow=0.4)
    reach2 = dict(reach, thigh_l=0.3, thigh_r=1.0, arm_l=2.4, arm_r=2.7)
    seq = np.array([b.pose(root=(0, pick(0.9, 0.8, 1.0) + 0.12 * i, z + pick(0.35, 0.5, 0.25)), **(reach if i < 2 else reach2)) for i in range(4)])
    g = b.gen(warm[-4:], seq, (6,))
    lq, hips = to_game(b, g)
    y = (g[:, 0, 1] - ground_y(b)) * b.s
    i0 = max([i for i in range(len(y)) if y[i] < 0.05] or [0])
    lq, hips = lq[i0:], hips[i0:]
    H = strip_travel(hips)
    # The capsule rises up the face over the clip; take a straight rise out of the hips.
    H[:, 1] -= np.linspace(0, H[-1, 1] - H[0, 1], len(H))
    print(f"  climb: {len(g)} frames, from {i0}, rise {y[-1] - y[i0]:.2f} m")
    return lq, H, dict(loop=False, drive="progress")

# --- CMU Graphics Lab mocap (subjects 127/128: runs, jumps, landings, rolls, ducks) ------------
# "The motion capture data may be copied, modified, or redistributed without permission."
# CMU_DIR: a directory with 127.asf, 128.asf and the NNN_TT.amc trials (mocap.cs.cmu.edu).
CMU_DIR = os.environ.get("CMU_DIR", "")
_cmu = {}
FOOT_JOINTS = (("LeftFoot", 0.085), ("LeftToes", 0.03), ("RightFoot", 0.085), ("RightToes", 0.03))


def cmu_clip(b, trial):
    """A CMU trial on the mannequin at 30 Hz, turned to run along +Z, starting at x = z = 0."""
    if trial not in _cmu:
        if not CMU_DIR:
            raise SystemExit("set CMU_DIR to the downloaded CMU asf/amc files")
        asf, frames = cmumod.load(CMU_DIR, trial)
        lq, h = cmumod.CMURetarget(asf, b.mq).clip(frames)
        d = h[-1] - h[0]
        yaw = math.atan2(d[0], d[2]) if math.hypot(d[0], d[2]) > 0.5 else heading(lq[0][MQ_IDX["Hips"]])
        lq, h = unyaw(lq, h, yaw, (h[0, 0], h[0, 2]))
        h[:, 0] -= h[0, 0]; h[:, 2] -= h[0, 2]
        _cmu[trial] = (lq, h)
    lq, h = _cmu[trial]
    return lq.copy(), h.copy()


def foot_clearance(b, lq, hips):
    """Per frame, how far the lowest foot point is above the ground (soles, not joints)."""
    pos = b.positions(lq, hips)
    return np.min([pos[:, MQ_IDX[n], 1] - off for n, off in FOOT_JOINTS], axis=0), pos


def ground(b, lq, hips, pct=3.0):
    """Put the clip's feet on the ground: shift the hips so the low feet touch y = 0."""
    c, _ = foot_clearance(b, lq, hips)
    hips = hips.copy(); hips[:, 1] -= np.percentile(c, pct)
    return hips


def exaggerate(lq, gains):
    """Scale each bone's swing about its mean over the clip (a jog's legs into a sprint's)."""
    out = lq.copy()
    for name, k in gains.items():
        i = MQ_IDX[name]
        rs = R.from_quat(lq[:, i]); m = rs.mean()
        out[:, i] = (m * R.from_rotvec((m.inv() * rs).as_rotvec() * k)).as_quat()
    return out


def knees_bent(b, lq, least=0.08):
    """Knees may not straighten past `least` rad of bend (an exaggerated swing overshoots)."""
    for n in ("LeftLowerLeg", "RightLowerLeg"):
        i = MQ_IDX[n]; rest = R.from_quat(b.mq.rest_q[i])
        for f in range(len(lq)):
            rv = (rest.inv() * R.from_quat(lq[f, i])).as_rotvec()
            if rv[0] > -least:
                rv[0] = -least
                lq[f, i] = (rest * R.from_rotvec(rv)).as_quat()
    return lq


def planted_speed(b, lq, hips, period):
    """How fast the stance foot sweeps back under the hips (m/s), the ground speed at which
    phase-locked playback doesn't skate: each foot from its heel strike (furthest forward) to its
    toe-off (furthest back), averaged. Root travel stops meaning this once the legs are
    exaggerated; on raw mocap the two agree."""
    pos = b.positions(lq, hips)
    n = len(lq)
    vs = []
    for s in ("Left", "Right"):
        z = pos[:, MQ_IDX[s + "Foot"], 2] - pos[:, MQ_IDX["Hips"], 2]
        f0 = int(np.argmax(z))
        k = min(range(n), key=lambda j: z[(f0 + j) % n])
        if k > 0:
            vs.append((z[f0] - z[(f0 + k) % n]) / (k / FPS))
    return float(np.mean(vs)) if vs else 0.0


def cmu_loop(b, trial, label, gains=None, lean=0.0, lo=14, hi=26):
    lq, h = cmu_clip(b, trial)
    pos = b.positions(lq, h)
    feat = (pos - pos[:, MQ_IDX["Hips"]:MQ_IDX["Hips"] + 1]).reshape(len(pos), -1)
    # One gait cycle, cut at the clip's own footfalls: from a right foot's swing reversal (it
    # stops reaching forward and starts back: the heel strike) to its next. A best-matching
    # pose search picked 14 frames out of 127_07's 20-frame cycle: a lopsided loop, its steps
    # 5 and 9 frames apart, cycling 40% too fast.
    ev = []
    for side in ("Right", "Left"):
        z = pos[:, MQ_IDX[side + "Foot"], 2] - pos[:, MQ_IDX["Hips"], 2]
        dz = np.diff(z)
        ev.append([f for f in range(1, len(dz)) if dz[f - 1] > 0 and dz[f] <= 0])
    rights = [f for f in ev[0] if f >= 4]
    if len(rights) >= 2:
        i, P = rights[0], rights[1] - rights[0]
        d = float(np.linalg.norm(feat[i] - feat[i + P]))
    else:
        d, i, P = find_loop(feat, lo, hi, 4, 4)
    L, H = make_loop(lq, h, i, P, 4)
    root_speed = float(h[i + P, 2] - h[i, 2]) / (P / FPS)
    H = H.copy(); H[:, 0] -= H[:, 0].mean(); H[:, 2] = 0.0
    raw_sweep = planted_speed(b, L, H, P)
    if gains:
        L = knees_bent(b, exaggerate(L, gains))
    if lean:
        k = MQ_IDX["Spine"]
        for f in range(len(L)):
            L[f, k] = (R.from_quat(L[f, k]) * R.from_rotvec([lean, 0, 0])).as_quat()
    H = ground(b, L, H, 0.0)
    p = b.positions(L, H)
    k0 = int(np.argmax(p[:, MQ_IDX["LeftFoot"], 2] - p[:, MQ_IDX["RightFoot"], 2]))
    L = np.roll(L, -k0, axis=0); H = np.roll(H, -k0, axis=0)
    # Ground speed: the capture's own (root travel), scaled by how much faster the exaggerated
    # legs sweep back than the captured ones did.
    v = root_speed * planted_speed(b, L, H, P) / max(raw_sweep, 1e-6)
    stride = v * P / FPS
    print(f"  {label}: {trial} loop at {i}, period {P} ({P / FPS:.2f} s, {FPS / P:.2f} Hz), root {root_speed:.2f} m/s, "
          f"feet locked at {v:.2f} m/s -> stride {stride:.2f} m, seam {d:.3f}")
    return L, H, dict(loop=True, stride_m=round(stride, 4), speed=round(v, 3), drive="distance", source=f"CMU {trial}")


SPRINT = {"LeftUpperLeg": 1.45, "RightUpperLeg": 1.45, "LeftLowerLeg": 1.35, "RightLowerLeg": 1.35,
          "LeftFoot": 1.2, "RightFoot": 1.2, "LeftUpperArm": 1.4, "RightUpperArm": 1.4,
          "LeftLowerArm": 1.2, "RightLowerArm": 1.2}


@recipe("run_slow")
def _(b):
    """CMU 127_07 as captured: a ~4.5 m/s run."""
    return cmu_loop(b, "127_07", "run_slow")


@recipe("run_fast")
def _(b):
    """The same run with the legs' and arms' swing scaled up into a sprint's (high knee, heel
    kick, arms pumping), a touch more lean."""
    return cmu_loop(b, "127_07", "run_fast", SPRINT, lean=0.06)


def run_phase(b, lq_frame, hips_frame):
    """Where in the run loops (all start left foot forward) a pose sits, 0..1."""
    L, H, _ = cmu_loop(b, "127_07", "  (phase ref)")
    p = b.positions(L, H)
    ref = (p - p[:, MQ_IDX["Hips"]:MQ_IDX["Hips"] + 1]).reshape(len(p), -1)
    q = b.positions(lq_frame[None], hips_frame[None])
    f = (q - q[:, MQ_IDX["Hips"]:MQ_IDX["Hips"] + 1]).reshape(1, -1)
    return float(np.argmin(np.linalg.norm(ref - f, axis=1))) / len(L)


def cmu_landing(b, trial, apex, td, end, label):
    """From the top of a jump, down onto the ground and on: by time to impact before touchdown
    (frame td - t*30), by time after it. In the air the hips ride the capsule and the feet
    reach down for its bottom (they are on it at touchdown); after, the clip's own hips."""
    lq, h = cmu_clip(b, trial)
    h = ground(b, lq, h)
    c, _ = foot_clearance(b, lq, h)
    L = lq[apex:end + 1]; H = h[apex:end + 1].copy(); C = c[apex:end + 1]
    rest = b.mq.rest_pos[MQ_IDX["Hips"]][1]
    n_air = td - apex
    out = np.zeros_like(H)
    for k in range(len(H)):
        if k < n_air:
            out[k, 1] = (k / n_air) * (H[k, 1] - max(C[k], 0.0) - rest)
        else:
            out[k, 1] = H[k, 1] - rest
    out[:, 0] = H[:, 0] - H[:, 0].mean()
    out += np.array([0, rest, 0])
    after = h[td:end + 1, 2]
    speed = float((after[-1] - after[0]) / max(1, len(after) - 1) * FPS)
    ph = run_phase(b, L[-1], out[-1])
    print(f"  {label}: CMU {trial} apex {apex}, touchdown {td} (+{n_air} frames, {n_air / FPS:.2f} s), "
          f"on to {end}; {speed:.1f} m/s after; ends at run phase {ph:.2f}")
    return L, out, dict(loop=False, drive="impact", td=n_air, speed=round(speed, 3), exit_phase=round(ph, 3),
                        source=f"CMU {trial}")


@recipe("air_up")
def _(b):
    """Takeoff to the top of a running jump (CMU 127_25): body_rig plays it by vertical velocity."""
    lq, h = cmu_clip(b, "127_25")
    rest = b.mq.rest_pos[MQ_IDX["Hips"]]
    H = np.tile(rest, (24 - 14, 1))
    return lq[14:24], H, dict(loop=False, drive="vy", source="CMU 127_25")


@recipe("land_run")
def _(b):
    """CMU 127_25: down from the jump, the legs reach for the ground, take it, and run on.
    Cut 8 frames after touchdown, where body_rig hands over to the run loop in step."""
    return cmu_landing(b, "127_25", 23, 34, 34 + 8, "land_run")


@recipe("land_stand")
def _(b):
    """CMU 127_21: down from a leap onto both feet, sink, stand."""
    return cmu_landing(b, "127_21", 24, 33, 62, "land_stand")


# --- Slides: authored key poses --------------------------------------------------------------
# No free mocap has a feet-first running slide, so these are keyed from how real ones go (a
# baseball bent-leg slide, a parkour power slide): one quick step down into it, the lead leg
# straight out, heel down, toes up; the trail leg folded under it, its knee out to the side;
# the pelvis and back laid back; one hand trailing at the ground, the other forward for balance;
# the head up, looking ahead. Out of it: the lead foot plants, the hips come forward over it and
# the trail leg swings through into a run stride.

_slide_cache = {}


def slide_pose(b, lead="Left", back=0.55, lean=-0.1, roll=0.2, hips_y=0.2, trail_hand=0.7, reach=1.2):
    """A bent-leg (figure-4) slide, solved for contact: the hips 20 cm up, the lead leg out
    straight with its heel on the ground, the trail leg on its side on the ground, its knee out
    to its own side and its foot tucked under the lead knee. Returns (lq, hips) on the mannequin.
    Mirrored for a right lead (rotations about local Y and Z flip with the X mirror)."""
    from scipy.optimize import minimize
    L = lead == "Left"
    m = 1.0 if L else -1.0
    o = "Right" if L else "Left"
    lt_k, tt_k = ("thigh_l", "thigh_r") if L else ("thigh_r", "thigh_l")
    lk_k, tk_k = ("knee_l", "knee_r") if L else ("knee_r", "knee_l")
    lf_k, tf_k = ("foot_l", "foot_r") if L else ("foot_r", "foot_l")
    la_k, ta_k = ("arm_l", "arm_r") if L else ("arm_r", "arm_l")
    idx = b.mq.idx

    def build(x):
        lt, tt, ta, tk, tz, tw = x
        kw = {lt_k: lt, lk_k: -0.05, lf_k: 0.25, tt_k: tt, tk_k: tk, tf_k: -0.4, "lean": lean, "head": 0.5,
              la_k: reach, ta_k: -trail_hand, "elbow": 0.0}
        extra = {f"{o}UpperLeg": [0, m * tw, -m * ta], f"{o}LowerLeg": [0, 0, m * tz],
                 f"{o}UpperArm": [0.5, 0, 0],                          # trailing arm out from the body
                 f"{lead}LowerArm": [0, 0, -m * 0.8]}                  # lead elbow bent, hand up
        lq, _ = proc_pose(b.mq, extra=extra, **kw)
        lq[idx["Hips"]] = (R.from_euler("ZX", [m * roll, -back]) * R.from_quat(lq[idx["Hips"]])).as_quat()
        hips = np.array([0.0, hips_y, 0.0])
        p = b.mq.rest_pos.copy(); p[idx["Hips"]] = hips
        return lq, hips, b.mq.fk(lq, p)[1]

    key = (lead, back, lean, roll, hips_y)
    if key not in _slide_cache:
        T = {f"{o}LowerLeg": (-m * 0.26, 0.06, 0.16), f"{o}Foot": (m * 0.08, 0.07, 0.42)}

        def cost(x):
            w = build(x)[2]
            c = sum(np.sum((w[idx[j]] - np.array(t)) ** 2) for j, t in T.items())
            c += (w[idx[f"{lead}Foot"]][1] - 0.07) ** 2
            c += max(0, 0.03 - w[idx[f"{lead}Toes"]][1]) ** 2 + max(0, 0.02 - w[idx[f"{o}Toes"]][1]) ** 2
            return c + 0.001 * float(np.sum(np.square(x)))
        best = None
        for x0 in ([0.8, 0.9, 0.9, -1.9, 0.5, 0.0], [0.9, 1.2, 1.2, -2.2, 0.8, 0.5], [0.7, 0.6, 0.6, -1.6, 0.2, -0.5],
                   [0.8, 1.0, 0.5, -2.4, 1.2, 1.0]):
            r = minimize(cost, x0, method="Nelder-Mead", options=dict(maxiter=6000, xatol=1e-5, fatol=1e-10))
            if best is None or r.fun < best.fun:
                best = r
        _slide_cache[key] = best.x
        print(f"  slide pose {key}: contact error {best.fun:.4f}")
    lq, hips, _ = build(_slide_cache[key])
    return lq, hips


def keyed(b, keys, n):
    """Frames along keys [(t 0..1, lq, hips, ease)] at n samples, slerped per bone."""
    out_q, out_h = [], []
    for f in range(n):
        t = f / (n - 1)
        j = max(i for i in range(len(keys)) if keys[i][0] <= t + 1e-9)
        j = min(j, len(keys) - 2)
        t0, q0, h0, _ = keys[j]; t1, q1, h1, ease = keys[j + 1]
        u = (t - t0) / (t1 - t0)
        u = u * u * (3 - 2 * u) if ease == "smooth" else u * u if ease == "in" else 1 - (1 - u) ** 2
        q = np.array([Slerp([0, 1], R.concatenate([R.from_quat(q0[i]), R.from_quat(q1[i])]))(u).as_quat()
                      for i in range(len(q0))])
        out_q.append(q); out_h.append((1 - u) * h0 + u * h1)
    return np.array(out_q), np.array(out_h)


def above_ground(b, lq, hips):
    """Raise the hips just enough that no foot, shin or hand goes under the ground."""
    p = b.mq.rest_pos.copy(); p[MQ_IDX["Hips"]] = hips
    w = b.mq.fk(lq, p)[1]
    low = min(w[MQ_IDX[j], 1] - r for j, r in (("LeftFoot", 0.06), ("RightFoot", 0.06), ("LeftToes", 0.02),
              ("RightToes", 0.02), ("LeftLowerLeg", 0.05), ("RightLowerLeg", 0.05), ("LeftHand", 0.03), ("RightHand", 0.03)))
    return hips + np.array([0, max(0.0, -low), 0])


def run_frame(b, phase):
    L, H, _ = cmu_loop(b, "127_07", "  (run ref)", SPRINT, lean=0.06)
    f = phase * len(L)
    i = int(f) % len(L)
    return L[i], H[i]


SLIDE_STYLES = {  # lead leg, pelvis back, torso lean, roll onto the trail hip, hips height
    0: ("Left", 0.55, -0.10, 0.20, 0.20),
    1: ("Right", 0.55, -0.10, 0.20, 0.20),
    2: ("Left", 0.75, -0.20, 0.30, 0.17),   # laid further back
    3: ("Right", 0.40, 0.05, 0.15, 0.24),   # sitting up, chest over the lead knee
}


def slide_clip(b, style):
    lead, back, lean, roll, hy = SLIDE_STYLES[style]
    sq, sh = slide_pose(b, lead, back, lean, roll, hy)
    # From the run stride with the lead leg forward (left forward is phase 0, right 0.5): one
    # quick drop, 0.2 s, the hips falling fastest at the end.
    rq, rh = run_frame(b, 0.0 if lead == "Left" else 0.5)
    q, h = keyed(b, [(0, rq, rh, None), (1.0, sq, sh, "in")], 7)
    entry_q = list(q); entry_h = [above_ground(b, a, c) for a, c in zip(q, h)]
    # Held skid, with a little life: the body rocks on the trail hip, the lead heel chatters,
    # the trailing hand brushes the ground.
    n = 30
    hold_q, hold_h = [], []
    idx = MQ_IDX
    o = "Right" if lead == "Left" else "Left"
    for f in range(n):
        a = 2 * math.pi * f / n
        lq = sq.copy()
        lq[idx["Spine"]] = (R.from_quat(sq[idx["Spine"]]) * R.from_rotvec([0.04 * math.sin(a), 0, 0])).as_quat()
        lq[idx[f"{lead}UpperLeg"]] = (R.from_quat(sq[idx[f"{lead}UpperLeg"]]) * R.from_rotvec([0.04 * math.sin(3 * a), 0, 0])).as_quat()
        lq[idx[f"{o}UpperArm"]] = (R.from_quat(sq[idx[f"{o}UpperArm"]]) * R.from_rotvec([0, 0, 0.08 * math.sin(a + 1.0)])).as_quat()
        hold_q.append(lq); hold_h.append(above_ground(b, lq, sh + np.array([0, 0.01 * math.sin(2 * a), 0])))
    L = np.array(entry_q + hold_q); H = np.array(entry_h + hold_h)
    return L, H, dict(loop=False, drive="time", hold_from=len(entry_q), source="keyed, contact-solved (bake.py slide_pose)")


def slide_exit_clip(b, style):
    """Pop-up: the lead foot comes back under the hips and plants, they come up and forward over
    it, and the trail leg swings through into the run stride with the trail leg forward."""
    lead, back, lean, roll, hy = SLIDE_STYLES[style]
    sq, sh = slide_pose(b, lead, back, lean, roll, hy)
    L_ = lead == "Left"
    kwp = dict(lean=0.45, head=0.1, elbow=0.6)
    kwp["thigh_l" if L_ else "thigh_r"] = 1.5; kwp["knee_l" if L_ else "knee_r"] = -2.0
    kwp["foot_l" if L_ else "foot_r"] = 0.3
    kwp["thigh_r" if L_ else "thigh_l"] = 0.3; kwp["knee_r" if L_ else "knee_l"] = -1.8
    kwp["arm_r" if L_ else "arm_l"] = -0.5; kwp["arm_l" if L_ else "arm_r"] = 0.6
    pq, ph = proc_pose(b.mq, **kwp)
    ph = above_ground(b, pq, ph - np.array([0, 0.5, 0]))
    exit_phase = 0.5 if L_ else 0.0  # trail leg forward
    rq, rh = run_frame(b, exit_phase)
    q, h = keyed(b, [(0, sq, sh, None), (0.45, pq, ph, "smooth"), (1.0, rq, rh, "out")], 9)
    h = np.array([above_ground(b, a, c) for a, c in zip(q, h)])
    return q, h, dict(loop=False, drive="time", exit_phase=exit_phase, source="keyed")


for _s in range(4):
    RECIPES[f"slide_{_s}"] = (lambda st: (lambda b: slide_clip(b, st)))(_s)
    RECIPES[f"slide_exit_{_s}"] = (lambda st: (lambda b: slide_exit_clip(b, st)))(_s)


def clip_score(b, lq, H, name):
    """Lower is better: the body should keep facing +Z and stay level side to side; slides
    should not hop; a roll is allowed to pitch (that is the point) but not to yaw."""
    h = MQ_IDX["Hips"]
    yaw = max(abs(heading(q[h])) for q in lq)
    roll = max(abs(math.asin(np.clip(R.from_quat(q[h]).apply([1.0, 0, 0])[1], -1, 1))) for q in lq)
    sp = max(abs(heading((R.from_quat(q[h]) * R.from_quat(q[MQ_IDX["Spine"]])).as_quat())) for q in lq)
    hop = 0.0
    if name.startswith("slide"):
        hop = float(np.maximum(0.0, H[:, 1] - 1.0).max()) * 4
    pos = b.positions(lq, H)
    jerk = float(np.linalg.norm(np.diff(pos, 2, axis=0), axis=2).mean()) * 10 if len(pos) > 2 else 0.0
    return yaw + roll + 0.5 * sp + hop + jerk


TRIES = {"air": 8, "land_soft": 6, "land_hard": 6, "land_roll": 8, "mantle": 6, "vault": 6, "climb": 6,
         "slide_0": 8, "slide_1": 8, "slide_2": 10, "slide_3": 8, "stop": 4}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--review", default="")
    a = ap.parse_args()
    np.random.seed(SEED)
    b = Baker()
    MQ_IDX.update(b.mq.idx)
    clips = json.load(open(OUT))["clips"] if OUT.exists() and a.only else {}
    names = a.only.split(",") if a.only else list(RECIPES)
    for n in names:
        t0 = time.time()
        best = None
        for k in range(TRIES.get(n, 1)):
            TRY[0] = k
            lq, hips, meta = RECIPES[n](b)
            sc = clip_score(b, lq, hips, n)
            if best is None or sc < best[0]:
                best = (sc, lq, hips, meta)
        sc, lq, hips, meta = best
        print(f"  {n}: best score {sc:.2f} of {TRIES.get(n, 1)}")
        name, rec = pack(n, lq, hips, b.mq, **meta)
        clips[name] = rec
        print(f"{n}: {rec['n']} frames, {time.time() - t0:.1f}s", flush=True)
        if a.review:
            pos = b.positions(lq, hips)
            names_ = b.mq.names
            left = [1 if x.startswith("Left") else -1 if x.startswith("Right") else 0 for x in names_]
            sheetmod.sheet(str(Path(a.review) / f"{n}.png"), pos.round(4).tolist(), b.mq.parents,
                           cols=min(12, len(pos)), label=f"{n} ({len(pos)} frames) {meta}", left=left)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = {"fps": FPS, "bones": MQ_PLAYED, "source": "NVIDIA MotionBricks (SOMA-RP-v1), tools/mb_bake/bake.py",
           "clips": {k: clips[k] for k in sorted(clips)}}
    OUT.write_text(json.dumps(doc, separators=(",", ":")))
    print("wrote", OUT, f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
