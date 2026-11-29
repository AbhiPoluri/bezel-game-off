"""MotionBricks access for the bake: the SOMA skeleton and the engine (ort_shim must be imported first)."""
import numpy as np
import warp as wp
from motionbricks.io.usd import load_skeleton_from_usd
from motionbricks.io.utils import SOMA_SKELETON_PRIM_PATH, get_asset_file
from rig import Skel


def load_soma():
    """The SOMA skeleton as a rig.Skel, plus the Warp skeleton the engine wants."""
    s = load_skeleton_from_usd(get_asset_file("human", "soma_base_skel_minimal_no_root.usd"), SOMA_SKELETON_PRIM_PATH)
    ref = s.reference_local_transforms.numpy()
    return Skel(list(s.joint_names), s.parent_indices.numpy().tolist(), ref[:, :3], ref[:, 3:]), s
