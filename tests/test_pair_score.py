import numpy as np
import pytest

from zygos.pair.score import LIMITATION, explain, pair_score, quality, rank_pairs, softmax

GRID = np.linspace(0, 1, 21)


def test_bounded_and_symmetric():
    a, b = np.meshgrid(GRID, GRID)
    s = pair_score(a, b)
    assert ((s >= 0) & (s <= 1)).all()
    assert np.allclose(s, pair_score(b, a))


def test_monotone_in_each_input():
    a, b = np.meshgrid(GRID, GRID)
    s = pair_score(a, b)
    assert (np.diff(s, axis=0) >= -1e-12).all()
    assert (np.diff(s, axis=1) >= -1e-12).all()


def test_identity_and_non_compensatory():
    assert pair_score(0.7, 0.7) == pytest.approx(0.7)
    assert pair_score(0.0, 1.0) == 0.0
    # A weak gamete cannot be hidden by a strong one: lower than the arithmetic mean.
    assert pair_score(0.95, 0.05) < 0.5 * (0.95 + 0.05)


def test_quality_sums_good_classes():
    probs = softmax(np.array([2.0, 0.5, 0.1, -1.0]))
    q = quality(probs, ["normal", "tapered", "pyriform", "amorphous"], ["normal"])
    assert q == pytest.approx(probs[0])
    assert quality(probs, ["a", "b", "c", "d"], ["a", "b", "c", "d"]) == pytest.approx(1.0)


def test_rank_pairs_complete_sorted_and_ranked():
    sperm = [("s1", 0.9), ("s2", 0.2), ("s3", 0.6)]
    oocyte = [("o1", 0.4), ("o2", 0.8)]
    pairs = rank_pairs(sperm, oocyte)
    assert len(pairs) == 6
    assert [p["rank"] for p in pairs] == list(range(1, 7))
    scores = [p["score"] for p in pairs]
    assert scores == sorted(scores, reverse=True)
    assert (pairs[0]["sperm_id"], pairs[0]["oocyte_id"]) == ("s1", "o2")
    assert {(p["sperm_id"], p["oocyte_id"]) for p in pairs} == {(s, o) for s, _ in sperm for o, _ in oocyte}


def test_explanation_matches_score():
    e = explain(0.81, 0.25)
    assert e["sperm_quality"] == 0.81 and e["oocyte_quality"] == 0.25
    assert e["limiting_side"] == "oocyte"
    assert "0.45" in e["text"]


def test_limitation_sentence_is_canonical():
    assert LIMITATION.startswith("No public dataset has labelled sperm–oocyte pair outcomes")
    assert LIMITATION.endswith("not a model trained on real pair outcomes.")
