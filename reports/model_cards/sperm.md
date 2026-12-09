# Model card — Sperm head morphology model

**Research prototype, not for clinical use.** Not a medical device; do not use for any clinical decision.

## Intended use
Research and demonstration: scoring a single image for the Zygos prototype's pair-ranking demo, and as a documented baseline for future work. Not for selecting real gametes or embryos.

## Model
ResNet-18 (ImageNet weights) fine-tuned end to end; input [3, 128, 128] RGB, ImageNet mean/std; output logits over ['normal', 'tapered', 'pyriform', 'amorphous']; P(good) = sum of softmax over ['normal']. Exported as `sperm.onnx` (input `input`, output `logits`).

## Data
HuSHeM — https://data.mendeley.com/datasets/tt3yj2pf38/3 — CC BY 4.0. HuSHeM: 216 stained, pre-cropped human sperm-head images (131×131) from 15 patients at one Iranian clinic, four consensus morphology classes. Citation: Shaker F., Monadjemi S.A., Alirezaie J., Naghsh-Nilchi A.R. (2017). A dictionary learning approach for human sperm heads classification. Computers in Biology and Medicine 91:181-190. Data: Shaker F. (2018), Human Sperm Head Morphology dataset (HuSHeM), Mendeley Data, V3, doi:10.17632/tt3yj2pf38.3

Split sizes: train 172, validation 0, test 44 (see `results/splits.json`).

## Task
4-class sperm head morphology (HuSHeM); P(good) = P(normal)

## Held-out test metrics (bootstrap intervals)
- Accuracy: 0.886 [0.795, 0.977]
- Macro-F1: 0.885 [0.767, 0.972]
- AUC (one-vs-rest macro ROC AUC): 0.995 [0.985, 1.000]
- Good-vs-not AUC of P(good): 1.000 [1.000, 1.000]
- n_test = 44 (11 good)

## Limitations
- No external validation; probabilities are not calibrated.
- Tiny dataset (216 images, one clinic, one microscope, one stain): wide intervals.
- No patient ids in HuSHeM: train/test may share patients.
- Used inside a pair score that is a documented combination, not a model of pair outcomes:

No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a documented combination of per-gamete quality models, not a model trained on real pair outcomes.
