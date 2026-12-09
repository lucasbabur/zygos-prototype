"""Evaluate the exported ONNX models (the exact files the app ships) on the held-out test splits.

Writes results/metrics.json (contract shape) and results/test_predictions.json (per-image
probabilities, used by the simulation and by reviewers who want to recompute any metric).
CIs: percentile bootstrap over test images, 2000 resamples, seed 0.
"""
import json
import subprocess

import numpy as np
import onnxruntime as ort
from PIL import Image
from sklearn.metrics import confusion_matrix, f1_score, roc_auc_score

from zygos.data.preprocess import load_splits
from zygos.pair.score import quality, softmax
from zygos.paths import CHECKPOINTS, MEAN, PROCESSED, RESULTS, ROOT, SEED, STD

N_BOOT = 2000
TASKS = {
    "sperm": "4-class sperm head morphology (HuSHeM); P(good) = P(normal)",
    "oocyte": ("binary blastocyst quality, good = Gardner >=3BB (embryo images used as an "
               "oocyte-side proxy, not oocytes)"),
}


def onnx_proba(kind: str, entries: list[dict]) -> np.ndarray:
    sess = ort.InferenceSession(str(CHECKPOINTS / f"{kind}.onnx"), providers=["CPUExecutionProvider"])
    mean, std = np.array(MEAN, np.float32).reshape(1, 3, 1, 1), np.array(STD, np.float32).reshape(1, 3, 1, 1)
    out = []
    for i in range(0, len(entries), 32):
        batch = np.stack([np.asarray(Image.open(PROCESSED / kind / f"{e['id']}.png").convert("RGB"))
                          for e in entries[i:i + 32]]).astype(np.float32).transpose(0, 3, 1, 2) / 255.0
        out.append(sess.run(["logits"], {"input": (batch - mean) / std})[0])
    return softmax(np.concatenate(out))


def auc(y: np.ndarray, proba: np.ndarray) -> float:
    if proba.shape[1] == 2:
        return float(roc_auc_score(y == 0, proba[:, 0]))
    return float(roc_auc_score(y, proba, multi_class="ovr", average="macro", labels=list(range(proba.shape[1]))))


def point_metrics(y, proba, good):
    pred = proba.argmax(1)
    n_cls = proba.shape[1]
    return {"accuracy": float((pred == y).mean()),
            "macro_f1": float(f1_score(y, pred, average="macro", labels=list(range(n_cls)), zero_division=0)),
            "auc": auc(y, proba),
            "good_auc": float(roc_auc_score(good, proba[:, 0]))}  # class 0 is the good class in both models


def bootstrap(y, proba, good, n_boot=N_BOOT):
    rng = np.random.default_rng(SEED)
    n, n_cls = len(y), proba.shape[1]
    samples = {k: [] for k in ("accuracy", "macro_f1", "auc", "good_auc")}
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(y[idx])) < n_cls or len(np.unique(good[idx])) < 2:
            continue  # AUC undefined when a class is missing from the resample
        for k, v in point_metrics(y[idx], proba[idx], good[idx]).items():
            samples[k].append(v)
    return {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for k, v in samples.items()}, len(samples["auc"])


def git_rev() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def evaluate_all() -> dict:
    splits = load_splits()
    metrics = {"models": {}, "git_rev": git_rev(), "seed": SEED, "ci_level": 0.95,
               "ci_method": f"percentile bootstrap over test images, {N_BOOT} resamples"}
    training = json.loads((RESULTS / "training.json").read_text())
    preds = {}
    for kind in ("sperm", "oocyte"):
        s = splits["models"][kind]
        classes, test = s["classes"], s["test"]
        y = np.array([classes.index(e["label"]) for e in test])
        proba = onnx_proba(kind, test)
        q = quality(proba, classes, s["good_classes"])
        good = np.array([e["label"] in s["good_classes"] for e in test])
        pm = point_metrics(y, proba, good)
        ci, n_valid = bootstrap(y, proba, good)
        n_good = int(good.sum())
        metrics["models"][kind] = {
            "dataset": s["dataset"], "task": TASKS[kind], "classes": classes,
            "good_classes": s["good_classes"], "input_size": [3, s["size"], s["size"]],
            "n_train": len(s["train"]), "n_val": len(s["val"]), "n_test": len(test),
            "n_test_good": n_good, "test_good_rate": n_good / len(test),
            "accuracy": {"value": pm["accuracy"], "ci95": ci["accuracy"]},
            "macro_f1": {"value": pm["macro_f1"], "ci95": ci["macro_f1"]},
            "auc": {"value": pm["auc"], "ci95": ci["auc"],
                    "kind": "binary ROC AUC" if len(classes) == 2 else "one-vs-rest macro ROC AUC"},
            "good_vs_not_auc": {"value": pm["good_auc"], "ci95": ci["good_auc"]},
            "bootstrap_valid_resamples": n_valid,
            "backbone": training[kind]["backbone"],
            "selection": {k: v for k, v in training[kind].items() if k not in ("history", "config")},
            "confusion_matrix": confusion_matrix(y, proba.argmax(1), labels=list(range(len(classes)))).tolist(),
        }
        preds[kind] = [{"id": e["id"], "label": e["label"], "good": bool(g), "q_good": float(qq),
                        "probs": [float(p) for p in row]} for e, g, qq, row in zip(test, good, q, proba)]
        m = metrics["models"][kind]
        print(f"[evaluate] {kind}: n={len(test)} acc={pm['accuracy']:.3f} f1={pm['macro_f1']:.3f} "
              f"auc={pm['auc']:.3f} {ci['auc']} good_auc={pm['good_auc']:.3f}")
    (RESULTS / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n")
    (RESULTS / "test_predictions.json").write_text(json.dumps(preds, indent=1) + "\n")
    return metrics
