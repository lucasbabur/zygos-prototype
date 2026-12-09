"""Assemble artifacts/bundle/ in the contract layout: ONNX models, meta.json, held-out test samples."""
import json
import shutil

import numpy as np
import onnxruntime as ort
from PIL import Image

from zygos.data.download import registry
from zygos.data.preprocess import load_splits
from zygos.pair.score import FORMULA, METHOD
from zygos.paths import BUNDLE, CHECKPOINTS, MEAN, RAW, RESULTS, STD, VERSION

DISPLAY = {"sperm": "Sperm head morphology",
           "oocyte": "Embryo (blastocyst) quality — oocyte-side proxy"}
PREFIX = {"sperm": "s", "oocyte": "o"}
SAMPLES_PER_CLASS = {"sperm": 2, "oocyte": 4}  # 8 test images per kind, balanced across classes


def _pick_samples(kind: str, test: list[dict], classes: list[str]) -> list[dict]:
    """Deterministic, class-balanced pick from the TEST split (sorted by id within each class)."""
    picked = []
    for c in classes:
        picked += sorted((e for e in test if e["label"] == c), key=lambda e: e["id"])[:SAMPLES_PER_CLASS[kind]]
    return picked


def export_bundle() -> None:
    metrics = json.loads((RESULTS / "metrics.json").read_text())["models"]
    splits = load_splits()["models"]
    reg = {d["id"]: d for d in registry()}
    if BUNDLE.exists():
        shutil.rmtree(BUNDLE)
    (BUNDLE / "samples").mkdir(parents=True)
    meta = {"version": VERSION, "models": {},
            "pair_score": {"method": METHOD, "formula": FORMULA},
            "preprocessing": "RGB, bilinear resize (no crop) to input_size, /255, normalize with mean/std"}
    index = {}
    for kind in ("sperm", "oocyte"):
        s, m = splits[kind], metrics[kind]
        ds = reg[s["dataset"]]
        shutil.copy(CHECKPOINTS / f"{kind}.onnx", BUNDLE / f"{kind}.onnx")
        meta["models"][kind] = {
            "file": f"{kind}.onnx", "dataset": s["dataset"], "display_name": DISPLAY[kind],
            "classes": s["classes"], "good_classes": s["good_classes"],
            "input_size": [3, s["size"], s["size"]], "mean": MEAN, "std": STD,
            "metrics": {"accuracy": m["accuracy"]["value"], "macro_f1": m["macro_f1"]["value"],
                        "auc": m["auc"]["value"], "n_test": m["n_test"]},
            "dataset_license": ds["license"], "dataset_url": ds["url"],
        }
        (BUNDLE / "samples" / kind).mkdir()
        index[kind] = []
        short = ds["name"] if kind == "sperm" else "Kromp et al. 2023 blastocyst dataset"
        for n, e in enumerate(_pick_samples(kind, s["test"], s["classes"]), 1):
            sid = f"{PREFIX[kind]}{n:02d}"
            Image.open(RAW / e["raw"]).convert("RGB").save(BUNDLE / "samples" / kind / f"{sid}.png")
            index[kind].append({"id": sid, "file": f"{kind}/{sid}.png", "label": e["label"],
                                "dataset": s["dataset"], "source_id": e["id"], "split": "test",
                                "attribution": f"{short}, {ds['license']}"})
        _smoke(kind, meta["models"][kind])
    (BUNDLE / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
    (BUNDLE / "samples" / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n")
    print(f"[export] bundle written to {BUNDLE}")


def _smoke(kind: str, spec: dict) -> None:
    sess = ort.InferenceSession(str(BUNDLE / spec["file"]), providers=["CPUExecutionProvider"])
    out = sess.run(["logits"], {"input": np.zeros((2, *spec["input_size"]), np.float32)})[0]
    assert out.shape == (2, len(spec["classes"])), out.shape
