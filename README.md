# Zygos prototype

**Research prototype, not for clinical use.**

Zygos is an IVF + AI idea: score sperm–oocyte ("two-cell") compatibility before fertilization so
embryologists can pick better pairs. This repository is an honest, reproducible prototype of that idea
built only from public data: two per-gamete image-quality models, a documented pair score that combines
them, a selection simulation, and a demo web app that ranks every pair.

No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a documented combination of per-gamete quality models, not a model trained on real pair outcomes.

## Contents

1. [Reproduce](#reproduce)
2. [Research: data, models, pair score](#research)
3. [Results](#results)
4. [Model bundle](#model-bundle)
5. [Demo app](#demo-app)
6. [Repository layout](#repository-layout)

## Reproduce

One command, from a clean clone (needs [uv](https://docs.astral.sh/uv/), internet access and about
1.5 GB of free disk for data and checkpoints; CPU only, about 12 minutes on a 12-core desktop CPU):

```bash
uv run zygos all
```

It runs, in order: `download` (scripted, checksum-verified downloads into `data/raw/`) → `preprocess`
(labels, resizing, `results/splits.json`) → `train` (ResNet-18 fine-tuning, ONNX export) → `evaluate`
(ONNX models on the untouched test splits, `results/metrics.json`) → `simulate`
(`results/simulation.json`) → `export` (`artifacts/bundle/`) → `report` (`reports/RESULTS.md` and
`reports/model_cards/`). Each step can also be run alone, e.g. `uv run zygos report`.
Seeds are fixed (seed 0). A fresh clone run reproduced the committed `results/*.json` exactly, apart
from training wall-clock times and the recorded git revision. Tests: `uv run pytest -q`.

Archive extraction uses libarchive through `libarchive-c` (present on most Linux distributions and
macOS; on Debian/Ubuntu `apt install libarchive13`).

## Research

### Data

| Model | Dataset | License |
|---|---|---|
| Sperm | **HuSHeM** — Human Sperm Head Morphology dataset, https://data.mendeley.com/datasets/tt3yj2pf38/3 | CC BY 4.0 |
| Oocyte-side proxy | **Human blastocyst dataset (Kromp et al. 2023)**, https://doi.org/10.6084/m9.figshare.20123153.v3 | CC BY 4.0 |

Full citations, file checksums and the license sources are in `data/datasets.json`.

The oocyte-side model is an **egg-side model trained on embryo (blastocyst) images as a proxy for
oocyte quality**. We searched for a public human oocyte image dataset with quality labels and found
none that is openly licensed; the blastocyst images are embryos, not oocytes, and the model's output on an
oocyte image is not validated.

### Models

- **Sperm:** ResNet-18 (ImageNet) fine-tuned on HuSHeM's four consensus classes (normal, tapered,
  pyriform, amorphous) at 128×128. Stratified 80/20 train/test split; the learning rate is chosen by
  5-fold stratified cross-validation on the training split. P(good) = P(normal).
- **Oocyte-side proxy:** ResNet-18 fine-tuned at 224×224 on a binary Gardner label, good = ≥3BB. Tested
  on the dataset's gold-standard consensus split; training images that share a patient/cycle prefix or
  identical pixels with any test image are removed, so the test is patient-disjoint.
- Metrics: accuracy, macro-F1 and ROC AUC (one-vs-rest macro for the 4-class model) on the held-out
  test sets, each with a 2000-resample bootstrap interval.

### Pair score

`score = sqrt(q_sperm * q_oocyte)`, the geometric mean of the two models' P(good), implemented in
`src/zygos/pair/score.py` (pure numpy, shared with the app). Rationale: it is symmetric, bounded in 0–1,
monotone in each input, keeps the ranking of the product (P(both good) under independence) and is
non-compensatory, so one poor gamete pulls the pair down. Failure modes: it has no interaction term (the
best pair is always the best sperm with the best oocyte-side image), it inherits each model's
miscalibration and dataset shift, and the oocyte side is a proxy.

### Selection simulation and what would prove compatibility

The selection simulation is a labelled **simulation on held-out per-gamete labels, not a clinical
outcome**: simulated cohorts of k sperm × m oocyte-side test images, top-ranked pair vs a random pair,
success = both gametes carry a good label (numbers in `reports/RESULTS.md`). It measures two independent
per-gamete rankings, not compatibility, so Zygos makes no compatibility-uplift claim.
[`docs/COMPATIBILITY_STUDY.md`](docs/COMPATIBILITY_STUDY.md) is the study design that could earn one:
ICSI pairs with linked outcomes, a joint model that must beat the additive one on an external clinic.

## Results

`reports/RESULTS.md` is generated from `results/metrics.json` and `results/simulation.json` by
`uv run zygos report`; model cards are in `reports/model_cards/`. No number in the report is typed by hand.

## Model bundle

`uv run zygos all` writes `artifacts/bundle/` (gitignored; published as a release asset):
`sperm.onnx`, `oocyte.onnx`, `meta.json` (classes, good classes, input size, normalization, test
metrics, pair-score formula) and `samples/` with held-out **test** images per kind plus
`samples/index.json` (label and attribution for each). The demo app reads it from `ZYGOS_BUNDLE_DIR`.

## Demo app

The demo in `app/` lets you pick bundled held-out test images ("Use sample images" loads 2 good-labelled and
2 not-good-labelled images per kind, chosen by dataset label) or upload up to 8 sperm and 8 oocyte-side
images (5 MB each). Both ONNX models run on CPU with onnxruntime. For each gamete it shows P(good)
(softmax summed over the model card's "good" classes), the class probabilities, an occlusion-sensitivity
map (P(good) re-computed with each of 6×6 patches replaced by the ImageNet normalisation mean; colour
is scaled on the absolute drop in P(good), 0 to 0.5, the same for every image, so a brighter patch always
means a larger drop; when no patch lowers P(good) by 0.02 or more the map is drawn flat and dimmed and
captioned "no single patch changes this score", in the per-gamete cards and the pair-row thumbnails),
and descriptive image features that the score does not use (sperm: head area, ellipticity; egg side:
circularity, texture contrast). Every sperm × oocyte pair is ranked by `sqrt(q_sperm * q_oocyte)`, and each
row states both qualities and which side limits the pair. The egg-side model is an embryo (blastocyst)
quality proxy and is named as one.

Run locally (needs [uv](https://docs.astral.sh/uv/)):

```
app/run_local.sh 8000          # http://127.0.0.1:8000
```

The server reads the bundle from `ZYGOS_BUNDLE_DIR`; without it, `app/bundle/` (the real bundle, e.g.
copied from `artifacts/bundle/`), else `app/.dev-bundle/`, which `app/dev/make_dev_bundle.py` builds with
random-weight models and synthetic images for development only.

Tests: `app/.venv/bin/python -m pytest -q app/tests`.

Container (python:3.12-slim, onnxruntime, no torch; listens on `$PORT`, health at `/healthz`):

```
docker build -f app/Dockerfile --build-arg BUNDLE_URL=<release zygos-bundle tar.gz URL> -t zygos-app .
docker run -e PORT=8000 -p 8000:8000 zygos-app
```

Live demo: https://zygos-prototype.vercel.app, a Vercel Python function. Redeploy with one command,
`deploy/vercel.sh` (needs the Vercel CLI, logged in). It copies `app/server`, `app/static` and
`src/zygos/pair` into `deploy/vercel/` and runs `vercel deploy --prod`. The ONNX models are not uploaded. On
cold start each instance downloads the release tar.gz (`BUNDLE_URL`, default the `bundle-2026.12.0`
asset) into `/tmp` once, which takes about 7 s. `maxDuration` is 60 s. Measured on the deployment, an
uncached 3 sperm + 3 oocyte-side request takes 13–19 s with the full 6×6 occlusion grid, so the grid is
kept. The largest allowed request (8 + 8 uploads) took 22 s.

API: `GET /healthz`, `GET /api/samples`, `GET /api/meta`, `POST /api/score` (multipart `sperm`, `oocyte`,
`sample_ids`), as specified in `docs/CONTRACT.md`.

## Repository layout

```
src/zygos/      data/ (download, preprocess)  train/  eval/ (evaluate, simulate, report)  pair/  export/
data/datasets.json   dataset registry (URL, license, checksums)
results/        splits.json, training.json, metrics.json, test_predictions.json, simulation.json
reports/        RESULTS.md, model_cards/
tests/          split leakage and pair-score property tests
app/            demo web app
deploy/         Vercel deploy (deploy/vercel.sh builds deploy/vercel/)
checks/         acceptance gates
```

Dataset credits: HuSHeM by Shaker et al. (CC BY 4.0); human blastocyst dataset by Kromp et al. 2023
(CC BY 4.0). Images in `artifacts/bundle/samples/` are unmodified copies converted to PNG.
