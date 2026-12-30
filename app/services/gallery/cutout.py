"""Pillow + numpy chroma-key cutout with edge softening, despill, and padded crop.

No scipy or pymupdf required.
"""
from __future__ import annotations

from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image


def detect_background_rgb(arr: np.ndarray) -> np.ndarray:
    """Detect the flat background RGB color from the 4 image border edges."""
    h, w, _ = arr.shape
    band = max(1, min(6, h // 20, w // 20))
    top = arr[:band, :, :3].reshape(-1, 3)
    bottom = arr[-band:, :, :3].reshape(-1, 3)
    left = arr[:, :band, :3].reshape(-1, 3)
    right = arr[:, -band:, :3].reshape(-1, 3)
    borders = np.concatenate([top, bottom, left, right], axis=0)
    return np.median(borders, axis=0).astype(np.float32)


def remove_flat_background(
    src_path: Path,
    dst_path: Path,
    tolerance: float = 42.0,
    softness: float = 28.0,
    margin_ratio: float = 0.05,
) -> Tuple[Path, bool]:
    """Remove flat border background, soften edges, despill, crop with margin, save RGBA PNG.

    Returns (dst_path, background_clean).
    """
    img = Image.open(src_path).convert("RGBA")
    arr = np.asarray(img, dtype=np.float32)
    rgb = arr[:, :, :3]
    bg = detect_background_rgb(arr)

    # Euclidean color distance from detected flat background
    dist = np.linalg.norm(rgb - bg[None, None, :], axis=2)

    # Soft alpha ramp: 0 inside tolerance, 1 beyond tolerance + softness
    alpha = np.clip((dist - tolerance) / max(1.0, softness), 0.0, 1.0)
    out_rgb = rgb.copy()

    # Despill on semi-transparent edge pixels and dominant green/blue screens
    edge_mask = (alpha > 0.0) & (alpha < 1.0)
    if bg[1] > bg[0] + 25 and bg[1] > bg[2] + 25:  # green screen
        cap = np.maximum(out_rgb[:, :, 0], out_rgb[:, :, 2])
        out_rgb[:, :, 1] = np.where(edge_mask, np.minimum(out_rgb[:, :, 1], cap), out_rgb[:, :, 1])
    elif bg[2] > bg[0] + 25 and bg[2] > bg[1] + 25:  # blue screen
        cap = np.maximum(out_rgb[:, :, 0], out_rgb[:, :, 1])
        out_rgb[:, :, 2] = np.where(edge_mask, np.minimum(out_rgb[:, :, 2], cap), out_rgb[:, :, 2])

    rgba = np.zeros_like(arr, dtype=np.uint8)
    rgba[:, :, :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)

    # Crop to non-transparent bounding box with margin
    ys, xs = np.where(rgba[:, :, 3] > 16)
    bg_clean = len(xs) > 0 and len(xs) < (rgba.shape[0] * rgba.shape[1])
    if len(xs) > 0 and len(ys) > 0:
        x0, x1 = int(xs.min()), int(xs.max())
        y0, y1 = int(ys.min()), int(ys.max())
        pad = int(max(x1 - x0, y1 - y0) * margin_ratio)
        x0 = max(0, x0 - pad)
        y0 = max(0, y0 - pad)
        x1 = min(rgba.shape[1], x1 + pad + 1)
        y1 = min(rgba.shape[0], y1 + pad + 1)
        rgba = rgba[y0:y1, x0:x1]

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(dst_path, format="PNG")
    return dst_path, bg_clean
