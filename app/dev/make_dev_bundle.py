#!/usr/bin/env python3
"""Build a DEV model bundle (random weights) in the CONTRACT §Model bundle layout.

Usage: python app/dev/make_dev_bundle.py [OUT_DIR]   (default: app/.dev-bundle)

The real bundle comes from the ML pipeline (`uv run zygos all` → artifacts/bundle/). This one only
lets the app be built and tested before that exists: two tiny CNNs with random weights, written
directly as ONNX graphs with the `onnx` helper API (no torch needed), plus synthetic sample images.
Its scores mean nothing, and meta.json says so.
"""
import json
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / ".dev-bundle"
SIZE = 128


def tiny_cnn(n_classes: int, seed: int) -> onnx.ModelProto:
    """Conv(5x5,s2)→ReLU→Conv(3x3,s2)→ReLU→GlobalAvgPool→Flatten→Gemm, dynamic batch."""
    rng = np.random.default_rng(seed)
    w1 = rng.normal(0, 0.25, (8, 3, 5, 5)).astype(np.float32)
    b1 = rng.normal(0, 0.1, 8).astype(np.float32)
    w2 = rng.normal(0, 0.2, (16, 8, 3, 3)).astype(np.float32)
    b2 = rng.normal(0, 0.1, 16).astype(np.float32)
    w3 = rng.normal(0, 1.5, (n_classes, 16)).astype(np.float32)
    b3 = np.zeros(n_classes, np.float32)
    inits = [numpy_helper.from_array(a, n) for a, n in ((w1, "w1"), (b1, "b1"), (w2, "w2"), (b2, "b2"), (w3, "w3"), (b3, "b3"))]
    nodes = [
        helper.make_node("Conv", ["input", "w1", "b1"], ["c1"], strides=[2, 2], pads=[2, 2, 2, 2]),
        helper.make_node("Relu", ["c1"], ["r1"]),
        helper.make_node("Conv", ["r1", "w2", "b2"], ["c2"], strides=[2, 2], pads=[1, 1, 1, 1]),
        helper.make_node("Relu", ["c2"], ["r2"]),
        helper.make_node("GlobalAveragePool", ["r2"], ["gap"]),
        helper.make_node("Flatten", ["gap"], ["flat"]),
        helper.make_node("Gemm", ["flat", "w3", "b3"], ["logits"], transB=1),
    ]
    graph = helper.make_graph(
        nodes, "dev_cnn",
        [helper.make_tensor_value_info("input", TensorProto.FLOAT, ["N", 3, SIZE, SIZE])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, ["N", n_classes])],
        inits)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 8
    onnx.checker.check_model(model)
    return model


def sperm_image(i: int, rng) -> Image.Image:
    """Stained sperm head on a light background, shape varying from round to tapered."""
    img = Image.new("RGB", (131, 131), (226, 220, 232))
    d = ImageDraw.Draw(img)
    a, b = 22 + i * 2, 15 - i * 1.3
    cx, cy = 65 + rng.integers(-6, 6), 62 + rng.integers(-6, 6)
    d.ellipse([cx - b, cy - a, cx + b, cy + a], fill=(120, 70, 150))
    d.ellipse([cx - b + 3, cy - a + 3, cx + b - 3, cy - a / 3], fill=(165, 120, 185))
    d.rectangle([cx - 2, cy + a - 2, cx + 2, cy + a + 30], fill=(140, 100, 160))
    noise = rng.normal(0, 8, (131, 131, 3))
    arr = np.clip(np.asarray(img, np.float32) + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr).filter(ImageFilter.GaussianBlur(1.2))


def oocyte_image(i: int, rng) -> Image.Image:
    """Grey microscopy-like embryo: zona ring, textured interior, varying regularity."""
    s = 200
    img = Image.new("L", (s, s), 150)
    d = ImageDraw.Draw(img)
    r = 70 - i * 2
    squash = 1 + i * 0.07
    d.ellipse([s / 2 - r * squash, s / 2 - r, s / 2 + r * squash, s / 2 + r], fill=95, outline=60, width=6)
    for _ in range(25 + i * 15):
        x, y = rng.normal(s / 2, r / 2.5, 2)
        rr = rng.uniform(3, 9)
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=int(rng.uniform(70, 135)))
    arr = np.clip(np.asarray(img, np.float32) + rng.normal(0, 6, (s, s)), 0, 255).astype(np.uint8)
    return Image.fromarray(arr).filter(ImageFilter.GaussianBlur(0.8)).convert("RGB")


def main():
    rng = np.random.default_rng(0)
    (OUT / "samples/sperm").mkdir(parents=True, exist_ok=True)
    (OUT / "samples/oocyte").mkdir(parents=True, exist_ok=True)
    sperm_classes = ["normal", "tapered", "pyriform", "amorphous"]
    oocyte_classes = ["good", "fair", "poor"]
    onnx.save(tiny_cnn(len(sperm_classes), 1), OUT / "sperm.onnx")
    onnx.save(tiny_cnn(len(oocyte_classes), 2), OUT / "oocyte.onnx")
    index = {"sperm": [], "oocyte": []}
    for i in range(6):
        sid, oid = f"s{i + 1:02d}", f"o{i + 1:02d}"
        sperm_image(i, rng).save(OUT / f"samples/sperm/{sid}.png")
        oocyte_image(i, rng).save(OUT / f"samples/oocyte/{oid}.png")
        index["sperm"].append({"id": sid, "file": f"sperm/{sid}.png", "label": sperm_classes[i % 4],
                               "dataset": "synthetic-dev", "attribution": "Synthetic dev image (not real data)"})
        index["oocyte"].append({"id": oid, "file": f"oocyte/{oid}.png", "label": oocyte_classes[i % 3],
                                "dataset": "synthetic-dev", "attribution": "Synthetic dev image (not real data)"})
    (OUT / "samples/index.json").write_text(json.dumps(index, indent=1))
    common = {"input_size": [3, SIZE, SIZE], "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225],
              "metrics": {"accuracy": 0.0, "macro_f1": 0.0, "auc": 0.0, "n_test": 0}}
    meta = {"version": "dev-0",
            "models": {
                "sperm": {"file": "sperm.onnx", "dataset": "synthetic-dev",
                          "display_name": "Sperm head morphology (DEV random weights)",
                          "classes": sperm_classes, "good_classes": ["normal"], **common},
                "oocyte": {"file": "oocyte.onnx", "dataset": "synthetic-dev",
                           "display_name": "Embryo (blastocyst) quality — oocyte-side proxy (DEV random weights)",
                           "classes": oocyte_classes, "good_classes": ["good"], **common}},
            "pair_score": {"method": "geometric_mean", "formula": "sqrt(q_sperm * q_oocyte)"}}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    print(f"dev bundle written to {OUT}")


if __name__ == "__main__":
    main()
