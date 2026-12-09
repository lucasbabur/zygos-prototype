# ML review — Fleet zygos-t3, round 2

- **Verdict: PASS** (A1, A2, and the ML half of A5)
- Reviewer: independent ML reviewer (not a builder), 2026-12-09
- Revision reviewed: `8b12175020a1626bf522b64ac98255ee77bbb815` (https://github.com/lucasbabur/zygos-prototype)
- Clean clone: `~/Documents/Zygos/review-clone-8b12175`
- Full run log: `~/Documents/Zygos/review-run-8b12175.log`

## 1. Reproduction (A1)

Box state before the run: 60 GB RAM (49 GB available), GPU 1.0/6.1 GB in use, 0 % utilisation. The pipeline trains on CPU only.

```
cd ~/Documents/Zygos/review-clone-8b12175
/usr/bin/time -v timeout 5400 uv run zygos all
```

- The run needed no manual step. `uv` built the env, downloaded both datasets with checksums verified, then ran preprocess, train, evaluate, simulate, export and report.
- Exit status 0. **Wall time 12:01.99**, well under the 90-minute limit. Stage times: download 65 s, preprocess 38 s, train 601 s, evaluate 11 s, simulate 4 s.
- The regenerated `results/splits.json` is byte-identical to the committed file.
- `results/test_predictions.json` is byte-identical to the committed file.
- `uv run pytest -q` gives 15 passed.

### Rerun compared with the committed results

Every metric value and CI bound below matches exactly (absolute difference 0.0000). The tolerance was 0.02.

| key | committed | rerun | abs diff |
|---|---|---|---|
| models.sperm.accuracy (value / ci95) | 0.8864 [0.7955, 0.9773] | 0.8864 [0.7955, 0.9773] | 0 |
| models.sperm.macro_f1 | 0.8848 [0.7674, 0.9721] | 0.8848 [0.7674, 0.9721] | 0 |
| models.sperm.auc (OvR macro) | 0.9954 [0.9852, 1.0000] | 0.9954 [0.9852, 1.0000] | 0 |
| models.sperm.good_vs_not_auc | 1.0000 [1.0000, 1.0000] | 1.0000 [1.0000, 1.0000] | 0 |
| models.sperm n_train / n_test / n_test_good | 172 / 44 / 11 | 172 / 44 / 11 | 0 |
| models.sperm.selection.chosen_lr | 3e-4 | 3e-4 | — |
| models.oocyte.accuracy | 0.7276 [0.6774, 0.7814] | 0.7276 [0.6774, 0.7814] | 0 |
| models.oocyte.macro_f1 | 0.7157 [0.6611, 0.7701] | 0.7157 [0.6611, 0.7701] | 0 |
| models.oocyte.auc | 0.8536 [0.8030, 0.8996] | 0.8536 [0.8030, 0.8996] | 0 |
| models.oocyte.good_vs_not_auc | 0.8536 [0.8030, 0.8996] | 0.8536 [0.8030, 0.8996] | 0 |
| models.oocyte n_train / n_val / n_test / n_test_good | 1212 / 202 / 279 / 186 | same | 0 |
| models.oocyte.selection.best_epoch | 7 | 7 | — |
| confusion matrices (both models) | — | identical | — |
| simulation 3×3 top / random / oracle / uplift | 0.5158 / 0.1676 / 0.5678 / 2.0784 | identical | 0 |
| simulation 5×5 (primary) | 0.7151 / 0.1669 / 0.7779 / 3.2844 | identical | 0 |
| simulation 8×8 | 0.8689 / 0.1676 / 0.9253 / 4.1845 | identical | 0 |
| rerun uplift inside the committed CI? 3×3 [1.598, 2.664], 5×5 [2.238, 4.672], 8×8 [2.656, 6.761] | — | yes, yes, yes | — |
| verdict_vs_reference (all three settings) | exceeds | exceeds | — |

Only two kinds of field differ:

- `train_seconds`: sperm 309.7 → 303.3, oocyte 316.3 → 294.1.
- `git_rev`: `38a05ee…` → `8b12175…`. The report line "Metrics computed at git revision" changes with it.

The README says to expect exactly these differences.

### Gates on the clone

- `python3 checks/check_report_numbers.py ~/Documents/Zygos/review-clone-8b12175`: **PASS** (99 ok, 0 failed, 85 numbers checked, 0 opt-outs).
- `python3 checks/check_datasets.py ~/Documents/Zygos/review-clone-8b12175`: **PASS** (27 ok, 0 failed; both URLs and both licence URLs resolve).

### Independent recomputation

I recomputed the metrics with sklearn directly from `results/test_predictions.json` (script at `/tmp/claude-1000/s/341945975811/scratchpad/recompute.py`):

- Accuracy, macro-F1, AUC and good-vs-not AUC all reproduce to 4 decimals for both models.
- **AUC is computed on probabilities, not hard labels.** The oocyte AUC computed on hard labels would be 0.742, not the reported 0.854.
- The simulation's random-pair rate equals the product of the two pool good rates (0.25 × 0.667 = 0.1667), as it should.

## 2. Methodology

### Train/test leakage

**Blastocyst (oocyte-side proxy)**
- The test set is the dataset's own gold-standard consensus split.
- Every silver training image that shares a patient/cycle filename prefix with any test image is dropped. That is 629 images, and the grouping also counts test images later excluded for missing grades (`src/zygos/data/preprocess.py:78-91`).
- One more training image is dropped because its pixels are identical to a test image.
- I checked that zero-padding does not hide a collision: there is no numeric prefix overlap between fit and test (`int("0146")` vs `int("146")` style).
- Train and test filenames do not overlap.
- The validation split is prefix-grouped (`preprocess.py:128-129`).

**Test sets are never used for model selection**
- Sperm: the learning rate is picked by 5-fold CV on the training split (`src/zygos/train/train.py:133-148`).
- Oocyte: early stopping uses the validation split only (`train.py:149-156`).
- `evaluate.py` scores the exported ONNX files once.

**Sperm (HuSHeM)**
- HuSHeM has no patient ids, so the split is not patient-grouped. The report's Limitations section states this.
- There are no pixel-identical images across the sperm splits (checked with `results/splits.json` hashes).

### Class imbalance

- The oocyte test set is 66.7 % "good". The report sets accuracy 0.728 against that majority rate explicitly (RESULTS.md, "Oocyte-side accuracy…") and leans on AUC.
- The confusion matrices are published.

### Confidence intervals

- Metric CIs are a percentile bootstrap over test images, 2000 resamples, seed 0. Resamples missing a class are skipped, and the number kept is recorded (`bootstrap_valid_resamples`).
- The degenerate sperm good-vs-not interval [1, 1] is called out in the report as uninformative.
- The simulation CIs come from an outer bootstrap of both test pools with 400 inner cohorts each. That is appropriate.

### Labels

- The Gardner mapping (`preprocess.py:50-59`) is consistent with the raw CSVs: ICM and TE are graded only from EXP code ≥2, with code 3 or "ND" for earlier stages.
- "Good" = ≥3BB is documented as a morphology threshold, not an outcome.

### Proxy

- The egg-side model is trained on blastocysts and named a proxy in all of these places: README, RESULTS.md, the model card, `data/datasets.json` `proxy_note`, and the metrics `task` string.

### Pair score

- `sqrt(q_sperm*q_oocyte)` (`src/zygos/pair/score.py:51-55`) is an explicit deterministic combination.
- No pair labels are fabricated.
- The limitation sentence appears in RESULTS.md, README.md and `app/static/index.html:40`.

### "+25%" simulation

- It is labelled "simulation on held-out per-gamete labels, not a clinical outcome".
- Nothing in it is tuned toward +25 %. It reports +328 % [+224 %, +467 %] for 5×5 and explains why the figure is large: a rare both-good base rate, plus a score with no interaction term, means it measures two independent per-gamete rankings.
- It warns against quoting the figure as a clinical effect.

### Hand-typed numbers

- None. `src/zygos/eval/report.py` builds every number from `results/*.json`, and the gate confirms it.
- Bundle samples are chosen by sorted id within each class from the **test** split (`src/zygos/export/bundle.py:20-24`), not cherry-picked by score.

### Licences

- HuSHeM: CC BY 4.0, confirmed through the Mendeley public API `data_licence`.
- Kromp blastocyst dataset: CC BY 4.0, confirmed through DataCite `rightsList` for DOI 10.6084/m9.figshare.20123153.v3 (`cc-by-4.0`).
- Both allow this use with attribution, and attribution is given.

## 3. Findings (none blocking)

1. **minor, ml.** `data/datasets.json:33` gives the blastocyst licence source as "the live figshare page, checked in a browser". The figshare API returns `license: null` for this article (`curl -s https://api.figshare.com/v2/articles/20123153`), so the stated source is hard to verify by script. The licence itself is correct: DataCite confirms CC BY 4.0 (`curl -s https://api.datacite.org/dois/10.6084/m9.figshare.20123153.v3`). Suggest citing DataCite as the machine-checkable source.
2. **minor, ml.** The oocyte validation AUC at the chosen epoch is 0.976 (`results/training.json` `oocyte.val_at_best.val_auc`), against a test AUC of 0.854. The likely cause is silver validation labels vs gold test labels, plus selection on that split. The report names the silver/gold difference as a limitation but does not show this gap. Worth one sentence so readers do not take validation numbers as indicative.
3. **minor, app.** `README.md:101` and `app/server/inference.py:15,59` say occluded patches are filled with "the dataset mean". The value is the ImageNet normalisation mean (`src/zygos/paths.py:18`), not a HuSHeM or blastocyst mean. It is a wording fix with no effect on any metric.
4. **minor, ml (already disclosed).** Sperm test n = 44 with 11 normal, and no patient grouping. The sperm good-vs-not AUC of 1.000 and the simulation uplift (which depends on it) are optimistic for new data. The report states this plainly, so this is recorded for completeness, not as a defect.

## 4. Verdict

**PASS.**

- A clean clone reproduces every committed metric and simulation value exactly with the one documented command, in 12 minutes.
- The methodology is sound for a research prototype: patient-disjoint blastocyst test, no test-set selection, AUC computed on probabilities, correct bootstrap CIs, a documented pair score with no fabricated pair labels.
- Every number in the report traces to `results/*.json`.
- The proxy, pair-score and simulation limitations are stated plainly.
- Both licences permit the use.
