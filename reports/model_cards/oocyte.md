# Model card — Embryo (blastocyst) quality model — oocyte-side proxy

**Research prototype, not for clinical use.** Not a medical device; do not use for any clinical decision.

## Intended use
Research and demonstration: scoring a single image for the Zygos prototype's pair-ranking demo, and as a documented baseline for future work. Not for selecting real gametes or embryos.

## Model
ResNet-18 (ImageNet weights) fine-tuned end to end; input [3, 224, 224] RGB, ImageNet mean/std; output logits over ['good', 'not_good']; P(good) = sum of softmax over ['good']. Exported as `oocyte.onnx` (input `input`, output `logits`).

## Data
Human blastocyst dataset (Kromp et al. 2023) — https://doi.org/10.6084/m9.figshare.20123153.v3 — CC BY 4.0. Kromp et al. 2023: day-5 human blastocyst images (embryos, not oocytes) with Gardner grades; silver labels for training, gold consensus labels for the test split. Citation: Kromp F., Wagner R., Balaban B., et al. (2023). An annotated human blastocyst dataset to benchmark deep learning architectures for in vitro fertilization. Scientific Data 10:271. doi:10.1038/s41597-023-02182-3

Split sizes: train 1212, validation 202, test 279 (see `results/splits.json`).

## Task
binary blastocyst quality, good = Gardner >=3BB (embryo images used as an oocyte-side proxy, not oocytes)

## Held-out test metrics (bootstrap intervals)
- Accuracy: 0.728 [0.677, 0.781]
- Macro-F1: 0.716 [0.661, 0.770]
- AUC (binary ROC AUC): 0.854 [0.803, 0.900]
- Good-vs-not AUC of P(good): 0.854 [0.803, 0.900]
- n_test = 279 (186 good)

## Limitations
- No external validation; probabilities are not calibrated.
- Trained on embryo (blastocyst) images as a proxy for oocyte quality. It has never seen an oocyte; its outputs on oocyte images are not validated.
- Silver (single-embryologist) training labels vs gold (consensus) test labels.
- Accuracy is near the majority-class rate; use it as a ranker (AUC), not a classifier.
- Used inside a pair score that is a documented combination, not a model of pair outcomes:

No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a documented combination of per-gamete quality models, not a model trained on real pair outcomes.
