"""Run MotionBricks' SOMA engine on a Mac: the TensorRT InferenceEngine swapped for ONNX Runtime
on the CPU, Warp kernels on the CPU. Import this before anything from motionbricks."""
import os, sys, types, contextlib
from pathlib import Path
import numpy as np

REPO = Path(os.environ.get("MB_REPO", "")).expanduser()
if not (REPO / "motionbricks").is_dir():
    raise SystemExit("set MB_REPO to a clone of github.com/NVlabs/motionbricks (with the ONNX model fetched from LFS)")
sys.path.insert(0, str(REPO))

fake = types.ModuleType("tensorrt")
class _Any:
    def __getattr__(self, k): return _Any()
    def __call__(self, *a, **k): return _Any()
    def __mro_entries__(self, bases): return (object,)
fake.__getattr__ = lambda k: _Any()
sys.modules["tensorrt"] = fake

import warp as wp
wp.init()
wp.set_device("cpu")
import onnxruntime as ort
import motionbricks.inference.engine as ie
import motionbricks.model.generation as gen

class _Timer:
    def __init__(self, stream): self.milliseconds = dict.fromkeys(gen.GENERATION_STAGES, 0.0)
    @contextlib.contextmanager
    def stage(self, name): yield
    def read(self): pass
gen.GenerationTimer = _Timer

NP2WP = {np.dtype("float32"): wp.float32, np.dtype("int32"): wp.int32}

class OrtEngine:
    def __init__(self, onnx_path, *, build_options=None, stream=None, cache_dir=None, force_rebuild=False,
                 logger_severity="INFO", build_progress_monitor=None):
        self._closed = False
        self._sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self._tensor_specs = {s.name: s for s in self.contract.tensor_specs}
        self._buffers = {n: wp.zeros(s.shape, dtype=NP2WP[np.dtype(s.dtype)], device="cpu") for n, s in self._tensor_specs.items()}
        self._ins = [i.name for i in self._sess.get_inputs()]
        self._outs = [o.name for o in self._sess.get_outputs()]
    device = property(lambda self: wp.get_device("cpu"))
    stream = property(lambda self: None)
    tensor_specs = property(lambda self: self._tensor_specs)
    cuda_graph_baked = property(lambda self: True)
    def device_tensor(self, name): return self._buffers[name]
    def enqueue_async(self):
        feeds = {n: self._buffers[n].numpy() for n in self._ins}
        for n, v in zip(self._outs, self._sess.run(self._outs, feeds)):
            np.copyto(self._buffers[n].numpy(), v.reshape(self._buffers[n].shape))
    def synchronize(self): pass
    def bake_cuda_graph(self): pass
    def close(self): self._closed = True
    def _ensure_open(self):
        if self._closed: raise RuntimeError("closed")
    def __enter__(self): return self
    def __exit__(self, *a): self.close()

ie.InferenceEngine = OrtEngine
