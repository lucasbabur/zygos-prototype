"""Fine-tune an ImageNet ResNet-18 per gamete kind on CPU and export it to ONNX.

Sperm (HuSHeM, 172 training images): 5-fold stratified CV on the training split picks the
learning rate from a small grid by mean macro-F1; the final model is then trained on the whole
training split with that learning rate for a fixed number of epochs.
Oocyte-side proxy (blastocysts): one configuration, early stopping on validation ROC AUC.
The test split is never read here.
"""
import copy
import json
import time

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from sklearn.metrics import f1_score, roc_auc_score
from torch import nn
from torchvision.models import ResNet18_Weights, resnet18
from torchvision.transforms import v2

from zygos.data.preprocess import load_splits
from zygos.paths import CHECKPOINTS, MEAN, PROCESSED, RESULTS, SEED, STD

CONFIG = {
    "sperm": {"epochs": 30, "batch_size": 32, "lr_grid": [1e-3, 3e-4], "weight_decay": 1e-4},
    "oocyte": {"epochs": 12, "batch_size": 32, "lr_grid": [3e-4], "weight_decay": 1e-4},
}
THREADS = 8  # shared machine: leave cores for other jobs


def seed_all(seed: int = SEED) -> None:
    torch.manual_seed(seed)
    np.random.seed(seed)


def load_images(kind: str, entries: list[dict]) -> torch.Tensor:
    arrs = [np.asarray(Image.open(PROCESSED / kind / f"{e['id']}.png").convert("RGB")) for e in entries]
    return torch.from_numpy(np.stack(arrs)).permute(0, 3, 1, 2).contiguous()  # uint8 N,3,H,W


def normalize(x_uint8: torch.Tensor) -> torch.Tensor:
    x = x_uint8.float() / 255.0
    mean = torch.tensor(MEAN).view(1, 3, 1, 1)
    std = torch.tensor(STD).view(1, 3, 1, 1)
    return (x - mean) / std


def augmenter() -> v2.Compose:
    # Gametes and embryos have no canonical orientation: full rotations and flips are label-preserving.
    return v2.Compose([
        v2.RandomHorizontalFlip(), v2.RandomVerticalFlip(),
        v2.RandomRotation(180),
        v2.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
    ])


def build_model(n_classes: int) -> nn.Module:
    model = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
    model.fc = nn.Linear(model.fc.in_features, n_classes)
    return model


@torch.no_grad()
def predict_proba(model: nn.Module, x: torch.Tensor, bs: int = 64) -> np.ndarray:
    model.eval()
    out = [F.softmax(model(normalize(x[i:i + bs])), 1) for i in range(0, len(x), bs)]
    return torch.cat(out).numpy()


def score(y: np.ndarray, proba: np.ndarray) -> dict:
    pred = proba.argmax(1)
    if proba.shape[1] == 2:
        auc = roc_auc_score(y == 0, proba[:, 0])
    else:
        auc = roc_auc_score(y, proba, multi_class="ovr", average="macro")
    return {"macro_f1": float(f1_score(y, pred, average="macro")), "auc": float(auc),
            "accuracy": float((pred == y).mean())}


def fit(x, y, n_classes, cfg, lr, xval=None, yval=None, log=""):
    """Train; if validation data is given keep the epoch with the best validation AUC."""
    seed_all()
    model = build_model(n_classes)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=cfg["weight_decay"])
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=cfg["epochs"])
    counts = np.bincount(y, minlength=n_classes)
    weights = torch.tensor(len(y) / (n_classes * np.maximum(counts, 1)), dtype=torch.float32)
    aug, yt = augmenter(), torch.from_numpy(y)
    gen = torch.Generator().manual_seed(SEED)
    best, best_auc, history = None, -1.0, []
    for epoch in range(cfg["epochs"]):
        model.train()
        perm = torch.randperm(len(x), generator=gen)
        losses = []
        for i in range(0, len(x), cfg["batch_size"]):
            idx = perm[i:i + cfg["batch_size"]]
            if len(idx) < 2:
                continue
            xb = normalize(torch.stack([aug(img) for img in x[idx]]))
            loss = F.cross_entropy(model(xb), yt[idx], weight=weights)
            opt.zero_grad()
            loss.backward()
            opt.step()
            losses.append(loss.item())
        sched.step()
        rec = {"epoch": epoch + 1, "train_loss": float(np.mean(losses))}
        if xval is not None:
            rec.update({f"val_{k}": v for k, v in score(yval, predict_proba(model, xval)).items()})
            if rec["val_auc"] > best_auc:
                best_auc, best = rec["val_auc"], copy.deepcopy(model.state_dict())
        history.append(rec)
        print(f"  {log} epoch {epoch + 1:2d} " + " ".join(f"{k}={v:.3f}" for k, v in rec.items() if k != "epoch"))
    if best is not None:
        model.load_state_dict(best)
    return model, history


def export_onnx(model: nn.Module, size: int, path) -> None:
    model.eval()
    torch.onnx.export(model, torch.zeros(1, 3, size, size), str(path), input_names=["input"],
                      output_names=["logits"], dynamic_axes={"input": {0: "N"}, "logits": {0: "N"}},
                      opset_version=17, dynamo=False)


def train_kind(kind: str, split: dict) -> dict:
    cfg, classes = CONFIG[kind], split["classes"]
    cidx = {c: i for i, c in enumerate(classes)}
    x = load_images(kind, split["train"])
    y = np.array([cidx[e["label"]] for e in split["train"]])
    log = {"config": cfg, "backbone": "resnet18 (torchvision IMAGENET1K_V1)", "input_size": split["size"]}

    if split["cv_folds"]:
        pos = {e["id"]: j for j, e in enumerate(split["train"])}
        cv = {}
        for lr in cfg["lr_grid"]:
            fold_scores = []
            for k, fold in enumerate(split["cv_folds"]):
                va = np.array([pos[i] for i in fold])
                tr = np.setdiff1d(np.arange(len(y)), va)
                m, _ = fit(x[tr], y[tr], len(classes), cfg, lr, log=f"{kind} cv lr={lr:g} fold={k}")
                fold_scores.append(score(y[va], predict_proba(m, x[va])))
            cv[str(lr)] = {k: float(np.mean([s[k] for s in fold_scores])) for k in fold_scores[0]}
            cv[str(lr)]["folds"] = fold_scores
            print(f"[train] {kind} cv lr={lr:g}: " + json.dumps({k: round(v, 3) for k, v in cv[str(lr)].items() if k != 'folds'}))
        best_lr = float(max(cv, key=lambda k: cv[k]["macro_f1"]))
        model, history = fit(x, y, len(classes), cfg, best_lr, log=f"{kind} final")
        log.update({"selection": "5-fold stratified CV, mean macro-F1", "cv": cv, "chosen_lr": best_lr})
    else:
        xv = load_images(kind, split["val"])
        yv = np.array([cidx[e["label"]] for e in split["val"]])
        lr = cfg["lr_grid"][0]
        model, history = fit(x, y, len(classes), cfg, lr, xv, yv, log=f"{kind}")
        best = max(history, key=lambda h: h["val_auc"])
        log.update({"selection": "early stopping on validation ROC AUC", "chosen_lr": lr,
                    "best_epoch": best["epoch"], "val_at_best": {k: v for k, v in best.items() if k.startswith("val_")}})
    log["history"] = history
    CHECKPOINTS.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), CHECKPOINTS / f"{kind}.pt")
    export_onnx(model, split["size"], CHECKPOINTS / f"{kind}.onnx")
    return log


def train_all() -> None:
    torch.set_num_threads(THREADS)
    splits = load_splits()
    out = {}
    for kind in ("sperm", "oocyte"):
        t0 = time.time()
        out[kind] = train_kind(kind, splits["models"][kind])
        out[kind]["train_seconds"] = round(time.time() - t0, 1)
        print(f"[train] {kind} done in {out[kind]['train_seconds']} s")
    (RESULTS / "training.json").write_text(json.dumps(out, indent=1) + "\n")
