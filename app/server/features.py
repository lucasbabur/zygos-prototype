"""Descriptive image features. They are shown next to the model output; they do not feed the score.

Segmentation: Otsu threshold on the greyscale image, the side that touches the image border least is
the object, keep the largest connected component and fill its holes (scipy.ndimage).
"""
import math

import numpy as np
from PIL import Image
from scipy import ndimage

WORK = 256  # longest side used for feature extraction


def _otsu(gray: np.ndarray) -> float:
    hist, edges = np.histogram(gray, bins=256, range=(0, 256))
    p = hist.astype(np.float64) / max(hist.sum(), 1)
    w0 = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mu[-1] * w0 - mu) ** 2 / (w0 * (1 - w0))
    return float(edges[int(np.nanargmax(between))])


def _object_mask(gray: np.ndarray) -> np.ndarray | None:
    if np.ptp(gray) < 8:  # flat image: nothing to segment
        return None
    t = _otsu(gray)
    border = np.zeros_like(gray, bool)
    border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
    cands = [gray <= t, gray > t]
    mask = min(cands, key=lambda m: m[border].mean())
    lab, n = ndimage.label(mask)
    if n == 0:
        return None
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    obj = ndimage.binary_fill_holes(lab == int(np.argmax(sizes)) + 1)
    return obj if obj.sum() >= 30 else None


def _perimeter(mask: np.ndarray) -> float:
    """Weighted boundary-pixel perimeter (same scheme as skimage.measure.perimeter, 4-connectivity)."""
    border = mask & ~ndimage.binary_erosion(mask, border_value=0)
    kernel = np.array([[10, 2, 10], [2, 1, 2], [10, 2, 10]])
    codes = ndimage.convolve(border.astype(np.int64), kernel, mode="constant")
    w = np.zeros(50)
    w[[5, 7, 15, 17, 25, 27]] = 1
    w[[21, 33]] = math.sqrt(2)
    w[[13, 23]] = (1 + math.sqrt(2)) / 2
    return float(w[np.clip(codes, 0, 49)].sum())


def _feature(label, value, unit, note):
    return {"label": label, "value": value, "unit": unit, "note": note, "descriptive": True}


def compute(kind: str, img: Image.Image) -> dict:
    scale = min(1.0, WORK / max(img.size))
    small = img.convert("L").resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.BILINEAR)
    gray = np.asarray(small, np.float64)
    mask = _object_mask(gray)
    if mask is None:
        return {"segmented": False}
    area_px = float(mask.sum()) / (scale * scale)
    if kind == "sperm":
        ys, xs = np.nonzero(mask)
        cov = np.cov(np.vstack([xs, ys]))
        ev = np.sort(np.linalg.eigvalsh(cov))
        ellipticity = 1 - math.sqrt(max(ev[0], 0) / ev[1]) if ev[1] > 0 else 0.0
        return {"segmented": True,
                "head_area": _feature("Head area", round(area_px), "px²", "Pixels of the segmented head at upload resolution; not calibrated to µm."),
                "ellipticity": _feature("Ellipticity", round(ellipticity, 3), "", "1 − minor/major axis of the fitted ellipse; 0 is a circle.")}
    perim = _perimeter(mask)
    circ = min(1.0, 4 * math.pi * mask.sum() / perim ** 2) if perim > 0 else 0.0
    levels = 16
    q = np.floor(gray / 256 * levels)
    pair_mask = mask[:, :-1] & mask[:, 1:]
    diff = (q[:, :-1] - q[:, 1:])[pair_mask]
    contrast = float(np.mean(diff ** 2) / (levels - 1) ** 2) if diff.size else 0.0
    return {"segmented": True,
            "shape_regularity": _feature("Shape regularity (circularity)", round(circ, 3), "", "4πA/P² of the segmented cell; 1 is a perfect circle."),
            "texture_contrast": _feature("Texture contrast", round(contrast, 4), "", "Grey-level co-occurrence contrast inside the cell (16 levels, 1-px offset), scaled to 0–1.")}
