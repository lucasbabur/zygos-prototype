"""ONNX Runtime inference for one gamete kind: class probabilities, P(good) and occlusion saliency."""
import base64
import hashlib
import io
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

from . import features

GRID = 6           # occlusion grid: GRID x GRID patches, each replaced by the ImageNet normalisation mean
OVERLAY_SIDE = 224  # longest side of the saliency overlay PNG
# The overlay is scaled on the absolute drop in P(good), not per image, so maps are comparable across images
# and a near-zero score cannot turn background noise into a bright hotspot.
DROP_FULL_SCALE = 0.5  # a patch whose occlusion lowers P(good) by >= 0.5 gets the full colour ramp
FLAT_BELOW = 0.02      # if no patch lowers P(good) by this much, the map is drawn flat and dimmed
# Heat ramp in brand colours: crimson → scarlet → coral → near-white.
RAMP = np.array([[0x9b, 0x0f, 0x1f], [0xff, 0x2a, 0x3d], [0xff, 0x6b, 0x5a], [0xf6, 0xec, 0xec]], np.float32)


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _png(rgb: np.ndarray) -> str:
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


class GameteModel:
    def __init__(self, kind: str, bundle: Path, spec: dict):
        self.kind, self.spec = kind, spec
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(bundle / spec["file"]), opts, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        batch_dim = self.session.get_inputs()[0].shape[0]
        self.max_batch = batch_dim if isinstance(batch_dim, int) else 64
        self.classes = spec["classes"]
        self.good = [self.classes.index(c) for c in spec["good_classes"]]
        _, self.h, self.w = spec["input_size"]
        self.mean = np.array(spec["mean"], np.float32).reshape(3, 1, 1)
        self.std = np.array(spec["std"], np.float32).reshape(3, 1, 1)
        self._cache: OrderedDict[str, dict] = OrderedDict()
        self._lock = threading.Lock()

    def _tensor(self, img: Image.Image) -> np.ndarray:
        arr = np.asarray(img.convert("RGB").resize((self.w, self.h), Image.BILINEAR), np.float32) / 255.0
        return (arr.transpose(2, 0, 1) - self.mean) / self.std

    def _probs(self, batch: np.ndarray) -> np.ndarray:
        out = [self.session.run(None, {self.input_name: batch[i:i + self.max_batch]})[0]
               for i in range(0, len(batch), self.max_batch)]
        return _softmax(np.concatenate(out).astype(np.float64))

    def _occlusion(self, x: np.ndarray, base_q: float) -> np.ndarray:
        ys = np.linspace(0, self.h, GRID + 1).round().astype(int)
        xs = np.linspace(0, self.w, GRID + 1).round().astype(int)
        batch = np.repeat(x[None], GRID * GRID, axis=0)
        for i in range(GRID):
            for j in range(GRID):
                batch[i * GRID + j, :, ys[i]:ys[i + 1], xs[j]:xs[j + 1]] = 0.0  # 0 == ImageNet normalisation mean
        q = self._probs(batch)[:, self.good].sum(axis=1)
        return (base_q - q).reshape(GRID, GRID)

    @staticmethod
    def _overlay(img: Image.Image, drop: np.ndarray) -> str:
        scale = OVERLAY_SIDE / max(img.size)
        size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
        base = np.asarray(img.convert("L").resize(size, Image.BILINEAR), np.float32)[..., None] / 255.0
        base = np.concatenate([base * 0.62, base * 0.55, base * 0.56], axis=2) * 255  # dim, warm grey
        if float(drop.max()) < FLAT_BELOW:  # flat map: no heat, image dimmed further
            return _png((base * 0.55).clip(0, 255).astype(np.uint8))
        heat = np.clip(drop / DROP_FULL_SCALE, 0, 1)
        h = np.asarray(Image.fromarray(heat.astype(np.float32), mode="F").resize(size, Image.BICUBIC), np.float32)
        h = np.clip(h, 0, 1)
        pos = h * (len(RAMP) - 1)
        lo = np.floor(pos).astype(int).clip(0, len(RAMP) - 2)
        t = (pos - lo)[..., None]
        color = RAMP[lo] * (1 - t) + RAMP[lo + 1] * t
        alpha = (0.85 * h ** 0.8)[..., None]
        return _png((base * (1 - alpha) + color * alpha).clip(0, 255).astype(np.uint8))

    def analyse(self, data: bytes, img: Image.Image) -> dict:
        key = hashlib.sha256(data).hexdigest()
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        x = self._tensor(img)
        probs = self._probs(x[None])[0]
        q = float(probs[self.good].sum())
        drop = self._occlusion(x, q)
        result = {"quality": round(q, 6),
                  "class_probs": {c: round(float(p), 6) for c, p in zip(self.classes, probs)},
                  "predicted_class": self.classes[int(np.argmax(probs))],
                  "saliency_png": self._overlay(img, drop),
                  "saliency_max_drop": round(float(max(drop.max(), 0.0)), 6),
                  "saliency_flat": bool(drop.max() < FLAT_BELOW),
                  "features": features.compute(self.kind, img)}
        with self._lock:
            self._cache[key] = result
            while len(self._cache) > 256:
                self._cache.popitem(last=False)
        return result
