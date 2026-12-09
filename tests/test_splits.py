"""Leakage tests on the committed results/splits.json (no dataset download needed)."""
import json
from itertools import combinations

import pytest

from zygos.paths import RESULTS

SPLITS = json.loads((RESULTS / "splits.json").read_text())["models"]
KINDS = sorted(SPLITS)


@pytest.mark.parametrize("kind", KINDS)
def test_no_image_id_in_two_splits(kind):
    s = SPLITS[kind]
    ids = {name: {e["id"] for e in s[name]} for name in ("train", "val", "test")}
    for a, b in combinations(ids, 2):
        assert not ids[a] & ids[b], f"{kind}: ids shared by {a} and {b}"


@pytest.mark.parametrize("kind", KINDS)
def test_no_pixel_identical_image_across_train_and_test(kind):
    s = SPLITS[kind]
    fit = {e["hash"] for e in s["train"] + s["val"]}
    assert not fit & {e["hash"] for e in s["test"]}


def test_blastocyst_patient_prefix_disjoint():
    s = SPLITS["oocyte"]
    fit = {e["id"].split("_")[0] for e in s["train"] + s["val"]}
    assert not fit & {e["id"].split("_")[0] for e in s["test"]}


@pytest.mark.parametrize("kind", KINDS)
def test_labels_are_known_classes_and_test_has_every_class(kind):
    s = SPLITS[kind]
    for name in ("train", "test"):
        assert {e["label"] for e in s[name]} == set(s["classes"])
    assert set(s["good_classes"]) <= set(s["classes"])


def test_sperm_cv_folds_partition_train():
    s = SPLITS["sperm"]
    fold_ids = [i for fold in s["cv_folds"] for i in fold]
    assert sorted(fold_ids) == sorted(e["id"] for e in s["train"])
    assert len(s["cv_folds"]) == 5
