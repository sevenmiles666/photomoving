"""Build soft depth planes and concealed background margins locally.

Depth is relative inverse depth (near = 1). OpenCV only supplies classical
inpainting, morphology and image resizing. The neural estimate and native
C++ edge refinement are performed by the existing generation pipeline.
"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def make_layers(photo: Image.Image, depth: Image.Image, folder: Path) -> dict:
    width, height = photo.size
    # Inpainting only needs to cover the margin exposed by a small camera move.
    # Limit its working size, but restore original visible RGB at full resolution.
    scale = min(1.0, 720 / max(width, height))
    size = (max(32, round(width * scale)), max(32, round(height * scale)))
    rgb = np.asarray(photo.resize(size, Image.Resampling.LANCZOS))
    z = np.asarray(depth.resize(size, Image.Resampling.BILINEAR), dtype=np.float32) / 255
    z = cv2.bilateralFilter(z, 7, .07, 3)
    quantiles = np.quantile(z, [.03, .25, .50, .75, .97])
    spread = float(quantiles[-1] - quantiles[0])
    fine = cv2.Canny((z * 255).astype(np.uint8), 30, 80)
    edge_ratio = float((fine > 0).mean())
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    texture = float(cv2.Laplacian(gray, cv2.CV_32F).std())
    fine_rgb = float((cv2.Canny(gray, 60, 140) > 0).mean())
    conservative = spread < .25 or edge_ratio > .04 or texture < 3 or fine_rgb > .18
    reason = ""
    if spread < .25:
        reason = "照片的前后深度差较小，已采用轻柔视差。"
    elif texture < 3:
        reason = "可辨认的纹理较少，已降低移动幅度。"
    elif edge_ratio > .04 or fine_rgb > .18:
        reason = "细碎深度边界较多，已降低移动幅度。"

    # Fixed depth thresholds keep neighboring surfaces together. A soft overlap
    # handles sloping surfaces without leaving transparent seams between planes.
    thresholds = [.16, .40, .68]
    levels = [0., .12, .37, .92]
    full_rgb = np.asarray(photo)
    sources = []
    for index, level in enumerate(levels):
        if index == 0:
            alpha = np.ones(z.shape, np.float32)
        else:
            threshold = thresholds[index - 1]
            silhouette = (z > threshold).astype(np.float32)
            # Feather in pixel space, not in depth space. A wide depth ramp can
            # span a whole face or boat plank and produces duplicate contours.
            alpha = cv2.GaussianBlur(silhouette, (0, 0), .7)

        if index < len(thresholds):
            hidden = (z > thresholds[index]).astype(np.uint8) * 255
            hidden = cv2.dilate(hidden, np.ones((3, 3), np.uint8))
            # A full masked region can be large. Only the inner rim is revealed
            # at supported amplitudes, but filling the entire region avoids holes.
            if hidden.min() == 255:
                filled = rgb.copy()
            else:
                filled = cv2.inpaint(rgb, hidden, 3, cv2.INPAINT_TELEA)
            enlarged = cv2.resize(filled, (width, height), interpolation=cv2.INTER_CUBIC)
            replace = cv2.resize(hidden, (width, height), interpolation=cv2.INTER_LINEAR) / 255
            color = np.clip(enlarged * replace[..., None] + full_rgb * (1-replace[..., None]), 0, 255).astype(np.uint8)
        else:
            color = full_rgb.copy()

        a = cv2.resize(alpha, (width, height), interpolation=cv2.INTER_LINEAR)
        if index:
            # Avoid opaque halos caused by resizing an alpha image separately.
            a = cv2.GaussianBlur(a, (0, 0), .65)
        rgba = np.dstack((color, np.clip(a * 255, 0, 255).astype(np.uint8)))
        filename = f"layer-{index}.png"
        Image.fromarray(rgba, "RGBA").save(folder / filename, optimize=True)
        sources.append({"file": filename, "depth": level})

    return {
        "layers": sources,
        "quality": "gentle" if conservative else "normal",
        "reason": reason,
        "edge_ratio": round(edge_ratio, 4),
        "depth_spread": round(spread, 4),
        "render_version": 2,
    }
