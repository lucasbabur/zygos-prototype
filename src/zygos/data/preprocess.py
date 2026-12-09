"""Build labelled image indexes, resize images to model input size, and write results/splits.json.

Sperm (HuSHeM): 4 native classes from the folder names. Stratified 80/20 train/test split with a
fixed seed; 5 stratified CV folds inside train for model selection. HuSHeM ships no patient ids,
so patient-level grouping is impossible (documented limitation).

Oocyte-side proxy (Kromp et al. 2023 blastocysts): binary label "good" = Gardner >=3BB
(expansion grade >=3 and ICM in {A,B} and TE in {A,B}); "not_good" otherwise. Early
blastocysts (expansion 1-2) are "not_good" by definition (their ICM/TE are not gradable).
Images whose label cannot be derived (NA / ND at expansion >=3) are excluded and listed.
The test set is the dataset's own gold-standard consensus test split. To keep evaluation
patient-disjoint, every training image whose file-name prefix (patient/cycle id) also occurs in
the test set, or whose pixels are identical to a test image, is dropped from training.
Validation (early stopping) is a stratified, prefix-grouped 1/7 of the remaining training images.
"""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold, train_test_split

from zygos.paths import PROCESSED, RAW, RESULTS, SEED

SPECS = {
    "sperm": {"dataset": "hushem", "classes": ["normal", "tapered", "pyriform", "amorphous"],
              "good_classes": ["normal"], "size": 128},
    "oocyte": {"dataset": "blastocyst", "classes": ["good", "not_good"],
               "good_classes": ["good"], "size": 224},
}


def pixel_hash(path: Path) -> str:
    return hashlib.sha256(Image.open(path).convert("RGB").tobytes()).hexdigest()[:16]


def _hushem_items() -> list[dict]:
    base = RAW / "hushem" / "extracted" / "HuSHem"
    items = []
    for folder in sorted(p for p in base.iterdir() if p.is_dir()):
        cls = folder.name.split("_", 1)[1].lower()
        for img in sorted(folder.iterdir()):
            if img.suffix.lower() == ".bmp":
                items.append({"id": f"{cls}/{img.stem}", "path": img, "label": cls})
    return items


def _gardner_label(exp: str, icm: str, te: str) -> tuple[str | None, str]:
    """Return (label, reason). Codes: EXP 0-4 = Gardner 1-5; ICM/TE 0=A 1=B 2=C."""
    if exp not in {"0", "1", "2", "3", "4"}:
        return None, f"expansion not assessable ({exp})"
    if int(exp) <= 1:
        return "not_good", "early blastocyst (expansion 1-2)"
    if icm not in {"0", "1", "2"} or te not in {"0", "1", "2"}:
        return None, f"ICM/TE not gradable at expansion >=3 (ICM={icm}, TE={te})"
    good = icm in {"0", "1"} and te in {"0", "1"}
    return ("good" if good else "not_good"), "graded"


def _blastocyst_items() -> tuple[list[dict], list[dict], list[dict]]:
    base = RAW / "blastocyst" / "extracted"

    def read(name, suffix):
        with (base / name).open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter=";"):
                lab, why = _gardner_label(r[f"EXP_{suffix}"].strip(), r[f"ICM_{suffix}"].strip(),
                                          r[f"TE_{suffix}"].strip())
                yield {"id": Path(r["Image"]).stem, "path": base / "Images" / r["Image"],
                       "label": lab, "reason": why, "group": r["Image"].split("_")[0],
                       "grades": {k: r[f"{k}_{suffix}"].strip() for k in ("EXP", "ICM", "TE")}}

    train = list(read("Gardner_train_silver.csv", "silver"))
    test = list(read("Gardner_test_gold_onlyGardnerScores.csv", "gold"))
    for i in train + test:
        i["hash"] = pixel_hash(i["path"])
    # Grouping uses every test image, including ones later excluded for missing grades.
    test_groups = {i["group"] for i in test}
    test_hashes = {i["hash"] for i in test}
    excluded = [{"id": i["id"], "reason": i["reason"]} for i in train + test if i["label"] is None]
    train = [i for i in train if i["label"] is not None]
    test = [i for i in test if i["label"] is not None]
    kept = []
    for i in train:
        if i["group"] in test_groups:
            excluded.append({"id": i["id"], "reason": "patient/cycle prefix also in test set"})
        elif i["hash"] in test_hashes:
            excluded.append({"id": i["id"], "reason": "pixel-identical to a test image"})
        else:
            kept.append(i)
    return kept, test, excluded


def _save_resized(items: list[dict], kind: str, size: int) -> None:
    out = PROCESSED / kind
    for i in items:
        dest = out / f"{i['id']}.png"
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            Image.open(i["path"]).convert("RGB").resize((size, size), Image.BILINEAR).save(dest)


def _entry(i: dict) -> dict:
    return {"id": i["id"], "label": i["label"], "hash": i.get("hash") or pixel_hash(i["path"]),
            "raw": str(i["path"].relative_to(RAW))}


def preprocess() -> dict:
    splits = {"seed": SEED, "models": {}}

    # Sperm
    items = _hushem_items()
    labels = [i["label"] for i in items]
    tr, te = train_test_split(items, test_size=0.2, stratify=labels, random_state=SEED)
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    folds = [[tr[j]["id"] for j in val_idx]
             for _, val_idx in skf.split(np.zeros(len(tr)), [i["label"] for i in tr])]
    _save_resized(items, "sperm", SPECS["sperm"]["size"])
    splits["models"]["sperm"] = {
        **SPECS["sperm"], "train": [_entry(i) for i in tr], "val": [], "test": [_entry(i) for i in te],
        "cv_folds": folds, "excluded": [],
        "protocol": "stratified 80/20 train/test (seed 0); 5-fold stratified CV on train for selection",
    }

    # Oocyte-side proxy (blastocysts)
    tr, te, excluded = _blastocyst_items()
    sgkf = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=SEED)
    fit_idx, val_idx = next(sgkf.split(np.zeros(len(tr)), [i["label"] for i in tr], [i["group"] for i in tr]))
    _save_resized(tr + te, "oocyte", SPECS["oocyte"]["size"])
    splits["models"]["oocyte"] = {
        **SPECS["oocyte"], "train": [_entry(tr[j]) for j in fit_idx], "val": [_entry(tr[j]) for j in val_idx],
        "test": [_entry(i) for i in te], "cv_folds": [], "excluded": excluded,
        "protocol": ("official gold-standard test split; training images sharing a patient/cycle prefix "
                     "or pixels with the test set removed; prefix-grouped stratified 1/7 validation split"),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "splits.json").write_text(json.dumps(splits, indent=1) + "\n")
    for kind, s in splits["models"].items():
        print(f"[preprocess] {kind}: train {len(s['train'])} val {len(s['val'])} "
              f"test {len(s['test'])} excluded {len(s['excluded'])}")
    return splits


def load_splits() -> dict:
    return json.loads((RESULTS / "splits.json").read_text())
