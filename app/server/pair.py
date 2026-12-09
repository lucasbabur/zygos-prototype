"""Pair compatibility score — TEMPORARY SHIM.

INTEGRATOR: replace this module with a copy of `src/zygos/pair/score.py` once the ML branch ships it
(the Dockerfile copies `app/server/`), then point `server/main.py` at that module's function.
This shim implements the CONTRACT formula only: the geometric mean of the two per-gamete P(good).
"""
import math

METHOD = "geometric_mean"
FORMULA = "sqrt(q_sperm * q_oocyte)"


def pair_score(q_sperm: float, q_oocyte: float) -> float:
    """Geometric mean of two probabilities in [0, 1]; 0 if either side is 0."""
    qs = min(max(float(q_sperm), 0.0), 1.0)
    qo = min(max(float(q_oocyte), 0.0), 1.0)
    return math.sqrt(qs * qo)
