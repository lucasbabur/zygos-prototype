"""Selection simulation on held-out per-gamete labels (not a clinical outcome).

A simulated cohort = k sperm drawn without replacement from the sperm test set and m oocyte-side
images drawn without replacement from the blastocyst test set. Every k x m pair is scored with
zygos.pair.score.pair_score on the models' test-set P(good). A pair "succeeds" when BOTH gametes
carry a good ground-truth label (sperm: normal; oocyte-side proxy: Gardner >=3BB).

    top-ranked rate : success rate of the rank-1 pair
    random rate     : success rate of a uniformly random pair (the exact expectation over all k x m
                      pairs of the cohort, which has the same mean as drawing one at random)
    oracle rate     : success rate if the true labels were known (ceiling)
    uplift          : top-ranked rate / random rate - 1

Point estimates use N_COHORTS cohorts on the observed test sets. 95% intervals come from an outer
bootstrap of each test set (images resampled with replacement), with N_INNER cohorts per resample,
so they reflect test-set sampling uncertainty as well as Monte-Carlo noise.
"""
import json

import numpy as np

from zygos.pair.score import FORMULA, METHOD, pair_score
from zygos.paths import RESULTS, SEED

SETTINGS = [(3, 3), (5, 5), (8, 8)]
PRIMARY = (5, 5)
N_COHORTS = 20000
N_BOOT = 1000
N_INNER = 400
REFERENCE_UPLIFT = 0.25
LABEL = "simulation on held-out per-gamete labels, not a clinical outcome"


def run_cohorts(qs, gs, qo, go, k, m, n, rng):
    """Return per-cohort (top success, random expected success, oracle success) arrays."""
    si = np.argsort(rng.random((n, len(qs))), axis=1)[:, :k]
    oi = np.argsort(rng.random((n, len(qo))), axis=1)[:, :m]
    cqs, cgs, cqo, cgo = qs[si], gs[si], qo[oi], go[oi]
    scores = pair_score(cqs[:, :, None], cqo[:, None, :]).reshape(n, -1)
    success = (cgs[:, :, None] & cgo[:, None, :]).reshape(n, -1)
    top = success[np.arange(n), scores.argmax(1)]
    return top.astype(float), success.mean(1), success.any(1).astype(float)


def summarize(top, rnd, orc):
    t, r, o = top.mean(), rnd.mean(), orc.mean()
    return {"top_ranked_rate": float(t), "random_rate": float(r), "oracle_rate": float(o),
            "relative_uplift": float(t / r - 1) if r > 0 else None}


def verdict(lo: float, hi: float) -> str:
    if lo > REFERENCE_UPLIFT:
        return "exceeds"
    if hi < REFERENCE_UPLIFT:
        return "falls short of"
    return "is consistent with"


def simulate() -> dict:
    preds = json.loads((RESULTS / "test_predictions.json").read_text())
    qs = np.array([p["q_good"] for p in preds["sperm"]])
    gs = np.array([p["good"] for p in preds["sperm"]])
    qo = np.array([p["q_good"] for p in preds["oocyte"]])
    go = np.array([p["good"] for p in preds["oocyte"]])
    out = {"label": LABEL, "method": METHOD, "formula": FORMULA,
           "reference_claim_uplift": REFERENCE_UPLIFT, "seed": SEED,
           "n_sperm_pool": len(qs), "n_oocyte_pool": len(qo),
           "sperm_pool_good_rate": float(gs.mean()), "oocyte_pool_good_rate": float(go.mean()),
           "n_cohorts": N_COHORTS, "n_bootstrap": N_BOOT, "n_cohorts_per_bootstrap": N_INNER,
           "ci_level": 0.95, "success_definition": "both gametes carry a good held-out label",
           "settings": []}
    for k, m in SETTINGS:
        rng = np.random.default_rng([SEED, k, m])
        point = summarize(*run_cohorts(qs, gs, qo, go, k, m, N_COHORTS, rng))
        boot = []
        for _ in range(N_BOOT):
            bs, bo = rng.integers(0, len(qs), len(qs)), rng.integers(0, len(qo), len(qo))
            boot.append(summarize(*run_cohorts(qs[bs], gs[bs], qo[bo], go[bo], k, m, N_INNER, rng)))
        ci = {key: [float(np.percentile([b[key] for b in boot if b[key] is not None], q)) for q in (2.5, 97.5)]
              for key in point}
        row = {"k_sperm": k, "m_oocyte": m, "n_pairs": k * m, "primary": (k, m) == PRIMARY}
        for key, v in point.items():
            row[key] = {"value": v, "ci95": ci[key]}
        row["verdict_vs_reference"] = verdict(*ci["relative_uplift"])
        out["settings"].append(row)
        print(f"[simulate] k={k} m={m}: top {point['top_ranked_rate']:.3f} random {point['random_rate']:.3f} "
              f"uplift {point['relative_uplift']:+.2f} CI {ci['relative_uplift']} -> {row['verdict_vs_reference']} +25%")
    (RESULTS / "simulation.json").write_text(json.dumps(out, indent=1) + "\n")
    return out
