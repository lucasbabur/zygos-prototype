"""Pair compatibility score: a documented combination of two per-gamete quality probabilities.

Pure numpy, no other dependency, so the research report and the demo app share this exact file.

No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a
documented combination of per-gamete quality models, not a model trained on real pair outcomes.

Definition
    q_sperm  = P(good | sperm image)   = sum of softmax probabilities over the sperm good classes
    q_oocyte = P(good | oocyte image)  = sum of softmax probabilities over the oocyte good classes
    score    = sqrt(q_sperm * q_oocyte)          (geometric mean)

Why the geometric mean
    * If the two quality calls were independent calibrated probabilities, q_sperm * q_oocyte would
      be P(both good). The square root keeps that ranking (it is monotone) but puts the score back
      on the same 0-1 scale as each input, so "0.8" reads like a per-gamete quality.
    * It is non-compensatory: a near-zero gamete drives the pair to near zero, which an arithmetic
      mean would hide (0.95 and 0.05 average to 0.5 but score 0.22 here).
    * Symmetric, bounded in [0, 1], monotone non-decreasing in each input, deterministic.

Failure modes (stated, not solved)
    * It encodes no interaction between the two gametes: the best pair is always the best sperm with
      the best oocyte. Real compatibility effects (if any) are invisible to it.
    * It inherits miscalibration and dataset shift of each model; P(good) from a 216-image sperm
      model and an embryo-proxy model are not calibrated against each other.
    * The oocyte-side model is trained on blastocyst (embryo) images as a proxy, not oocytes.
"""
import numpy as np

METHOD = "geometric_mean"
FORMULA = "sqrt(q_sperm * q_oocyte)"
LIMITATION = ("No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility "
              "score is a documented combination of per-gamete quality models, not a model trained "
              "on real pair outcomes.")


def softmax(logits) -> np.ndarray:
    z = np.asarray(logits, dtype=np.float64)
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def quality(probs, classes: list[str], good_classes: list[str]) -> np.ndarray:
    """P(good) = sum of class probabilities over good_classes. probs: [C] or [N, C]."""
    p = np.asarray(probs, dtype=np.float64)
    mask = np.array([c in good_classes for c in classes])
    return np.clip(p[..., mask].sum(axis=-1), 0.0, 1.0)


def pair_score(q_sperm, q_oocyte) -> np.ndarray:
    """Geometric mean of the two P(good); broadcasts over arrays."""
    qs = np.clip(np.asarray(q_sperm, dtype=np.float64), 0.0, 1.0)
    qo = np.clip(np.asarray(q_oocyte, dtype=np.float64), 0.0, 1.0)
    return np.sqrt(qs * qo)


def explain(q_sperm: float, q_oocyte: float) -> dict:
    s = float(pair_score(q_sperm, q_oocyte))
    weaker = "sperm" if q_sperm < q_oocyte else "oocyte"
    text = (f"Score {s:.2f} = sqrt({q_sperm:.2f} x {q_oocyte:.2f}), the geometric mean of the sperm "
            f"quality ({q_sperm:.2f}) and the oocyte-side quality ({q_oocyte:.2f}). "
            f"The {weaker} side limits this pair.")
    return {"method": METHOD, "formula": FORMULA, "sperm_quality": float(q_sperm),
            "oocyte_quality": float(q_oocyte), "limiting_side": weaker, "text": text}


def rank_pairs(sperm: list[tuple[str, float]], oocyte: list[tuple[str, float]]) -> list[dict]:
    """Every sperm x oocyte pair, sorted by score desc (ties: sperm id, oocyte id), rank 1..N."""
    pairs = [(float(pair_score(qs, qo)), sid, oid, qs, qo) for sid, qs in sperm for oid, qo in oocyte]
    pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
    return [{"rank": r, "sperm_id": sid, "oocyte_id": oid, "score": s, "explanation": explain(qs, qo)}
            for r, (s, sid, oid, qs, qo) in enumerate(pairs, 1)]
