"""CPU adapter for the pinned Depth Anything V2 Small INT8 ONNX export."""
from __future__ import annotations
from pathlib import Path
import os
import sys
from PIL import Image

class DepthModel:
    def __init__(self, path: Path):
        # The embeddable Windows interpreter keeps app-local VC++ DLLs beside itself.
        self.dll_dir = os.add_dll_directory(str(Path(sys.executable).parent)) if os.name=="nt" else None
        import numpy as np
        import onnxruntime as ort
        self.np = np
        # Avoid multiplying CPU workers when inference is used from the local HTTP service.
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        ort.disable_telemetry_events()
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        if [arg.name for arg in self.session.get_inputs()] != ["pixel_values"]:
            raise ValueError("Unexpected depth-model inputs")
        if "predicted_depth" not in {arg.name for arg in self.session.get_outputs()}:
            raise ValueError("Unexpected depth-model outputs")

    def __call__(self, img: Image.Image) -> Image.Image:
        np = self.np
        w, h = img.size
        if max(w,h)>4*min(w,h):
            return Image.new("L",(w,h),128)
        # Resize with aspect ratio (up to rounding), to a multiple of the ViT patch size.
        factor = 518/max(w,h)
        nw, nh = (max(14,14*round(n*factor/14)) for n in (w,h))
        x = np.asarray(img.resize((nw,nh),Image.Resampling.BICUBIC),dtype=np.float32)/255.0
        x = (x-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32)
        x = np.ascontiguousarray(x.transpose(2,0,1)[None],dtype=np.float32)
        z = self.session.run(["predicted_depth"],{"pixel_values":x})[0][0]
        if z.ndim!=2 or not np.isfinite(z).all():
            raise ValueError("Invalid depth map")
        lo,hi=float(z.min()),float(z.max())
        if hi-lo<1e-5:
            return Image.new("L",(w,h),128)
        byte_map=np.rint(np.clip((z-lo)/(hi-lo),0,1)*255).astype(np.uint8)
        return Image.fromarray(byte_map).resize((w,h),Image.Resampling.BILINEAR)
