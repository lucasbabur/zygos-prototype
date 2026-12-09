"""Generate reports/RESULTS.md and reports/model_cards/*.md purely from results/*.json.

Every number printed here is read from results/metrics.json or results/simulation.json; nothing is
typed by hand. Dataset names, URLs and licenses come from data/datasets.json.
"""
import json

from zygos.data.download import registry
from zygos.pair.score import FORMULA, LIMITATION, METHOD
from zygos.paths import REPORTS, RESULTS

DISCLAIMER = "Research prototype, not for clinical use."
TITLES = {"sperm": "Sperm head morphology model",
          "oocyte": "Embryo (blastocyst) quality model — oocyte-side proxy"}


def f3(x: float) -> str:
    return f"{x:.3f}"


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def ci3(m: dict) -> str:
    return f"{f3(m['value'])} [{f3(m['ci95'][0])}, {f3(m['ci95'][1])}]"


def cipct(m: dict) -> str:
    return f"{pct(m['value'])} [{pct(m['ci95'][0])}, {pct(m['ci95'][1])}]"


def signed_pct(x: float) -> str:
    return ("+" if x >= 0 else "−") + pct(abs(x))


def uplift(m: dict) -> str:
    lo, hi = m["ci95"]
    return f"{signed_pct(m['value'])} [{signed_pct(lo)}, {signed_pct(hi)}]"


def _datasets_section(ds: list[dict], metrics: dict) -> list[str]:
    lines = ["## Datasets", ""]
    for d in ds:
        lines.append(f"- **{d['name']}** (used for the {d['used_for']} model): {d['url']} — license "
                     f"{d['license']} ({d['license_url']}). {d['citation']}")
    lines += ["", "The oocyte-side model is trained on **embryo (day-5 blastocyst) images as a proxy for oocyte "
              "quality**. No public human oocyte image dataset with quality labels was found; these images are "
              "not oocytes and the model has never seen an oocyte.", "",
              "| Model | Dataset id | Classes | Train | Validation | Test |", "|---|---|---|---|---|---|"]
    for kind, m in metrics["models"].items():
        lines.append(f"| {kind} | {m['dataset']} | {', '.join(m['classes'])} | {m['n_train']} | "
                     f"{m['n_val']} | {m['n_test']} |")
    return lines + [""]


def _methods_section(metrics: dict) -> list[str]:
    sp, oo = metrics["models"]["sperm"]["selection"], metrics["models"]["oocyte"]["selection"]
    lr_line = ", ".join(f"{float(lr):.0e}: macro-F1 {f3(v['macro_f1'])}, AUC {f3(v['auc'])}"
                        for lr, v in sp["cv"].items())
    return [
        "## Methods", "",
        "- **Backbone.** ImageNet-pretrained ResNet-18 (torchvision), all layers fine-tuned with AdamW, "
        "cosine learning-rate decay, class-balanced cross-entropy, flips + full rotations + mild colour "
        "jitter. CPU training, seed 0. Images are resized (no crop) to 128×128 (sperm) and 224×224 "
        "(blastocyst).",
        "- **Sperm (HuSHeM).** Four native classes (normal, tapered, pyriform, amorphous). Stratified "
        "80/20 train/test split. Model selection by 5-fold stratified cross-validation on the training "
        f"split over the learning rate (mean over folds: {lr_line}); chosen {float(sp['chosen_lr']):.0e}, "
        "then retrained on the full training split. P(good) = P(normal).",
        "- **Oocyte-side proxy (blastocysts).** Binary label: good = Gardner grade ≥3BB (expansion ≥3, "
        "inner cell mass A/B, trophectoderm A/B); not_good otherwise, including early blastocysts "
        "(expansion 1–2). Test set = the dataset's gold-standard consensus split; images whose grade "
        "cannot be derived are excluded. Training uses the dataset's single-embryologist (silver) labels; "
        "every training image sharing a patient/cycle file prefix or identical pixels with a test image "
        "was removed, so evaluation is patient-disjoint. Early stopping on a prefix-grouped validation "
        f"split (best epoch {oo['best_epoch']}).",
        "- **Evaluation.** The exported ONNX files (the same files the demo app loads) are evaluated on the "
        "untouched test splits. AUC is computed from probabilities (one-vs-rest macro for the 4-class "
        f"model). Intervals: {metrics['ci_method']}, reported as [lower, upper] at level "
        f"{metrics['ci_level']}.",
        f"- **Pair score.** `{METHOD}`: score = `{FORMULA}`, where each q is the model's P(good) "
        "(sum of softmax probabilities over the good classes). Defined in `src/zygos/pair/score.py`, "
        "shared with the app.", "",
    ]


def _metrics_section(metrics: dict) -> list[str]:
    lines = ["## Held-out test metrics", "",
             "| Model | n | Accuracy | Macro-F1 | AUC | Good-vs-not AUC | Test good rate |",
             "|---|---|---|---|---|---|---|"]
    for kind, m in metrics["models"].items():
        lines.append(f"| {kind} | n = {m['n_test']} | {ci3(m['accuracy'])} | {ci3(m['macro_f1'])} | "
                     f"{ci3(m['auc'])} | {ci3(m['good_vs_not_auc'])} | {pct(m['test_good_rate'])} |")
    lines += ["", "Each cell: point estimate [bootstrap interval]. AUC is "
              + "; ".join(f"{k}: {m['auc']['kind']}" for k, m in metrics["models"].items())
              + ". Good-vs-not AUC scores P(good), the quantity the pair score uses.", ""]
    for kind, m in metrics["models"].items():
        g = m["good_vs_not_auc"]
        if g["ci95"][1] - g["ci95"][0] < 1e-9:
            lines += [f"The {kind} good-vs-not AUC of {f3(g['value'])} means P(good) separated the "
                      f"{m['n_test_good']} good test images perfectly from the rest; with so few images the "
                      "bootstrap interval collapses to a point and says nothing about performance on new "
                      "data. Treat it as \"high on this small test set\", not as perfect.", ""]
    oo = metrics["models"]["oocyte"]
    lines += [f"Oocyte-side accuracy ({f3(oo['accuracy']['value'])}) should be read against the "
              f"{pct(oo['test_good_rate'])} good rate of its test set: always answering \"good\" would score "
              "that much. The model's value is in ranking (AUC), which is what the pair score uses.", ""]
    for kind, m in metrics["models"].items():
        lines += [f"Confusion matrix, {kind} (rows = true, columns = predicted; order: "
                  f"{', '.join(m['classes'])}):", "", "```"]
        lines += ["  ".join(f"{v:4d}" for v in row) for row in m["confusion_matrix"]]
        lines += ["```", ""]
    lines.append(f"Metrics computed at git revision `{metrics['git_rev'][:12]}`.")
    return lines + [""]


def _simulation_section(sim: dict) -> list[str]:
    prim = next(s for s in sim["settings"] if s["primary"])
    lines = [
        "## Selection simulation (the \"+25%\" idea)", "",
        f"**Label: {sim['label']}.**", "",
        f"Each simulated cohort draws k sperm from the sperm test set (n = {sim['n_sperm_pool']}, "
        f"{pct(sim['sperm_pool_good_rate'])} normal) and m oocyte-side images from the blastocyst test set "
        f"(n = {sim['n_oocyte_pool']}, {pct(sim['oocyte_pool_good_rate'])} ≥3BB). A pair succeeds when both "
        "gametes carry a good held-out label. We compare the rank-1 pair under the pair score with a "
        "uniformly random pair (expected over all pairs of the cohort) and with an oracle that knows the "
        f"labels. Point estimates use {sim['n_cohorts']} cohorts; intervals come from {sim['n_bootstrap']} "
        f"bootstrap resamples of both test sets ({sim['n_cohorts_per_bootstrap']} cohorts each).", "",
        "| k × m | Top-ranked pair both-good | Random pair both-good | Oracle | Relative uplift | vs +25% |",
        "|---|---|---|---|---|---|",
    ]
    for s in sim["settings"]:
        lines.append(f"| {s['k_sperm']} × {s['m_oocyte']} | {cipct(s['top_ranked_rate'])} | "
                     f"{cipct(s['random_rate'])} | {cipct(s['oracle_rate'])} | {uplift(s['relative_uplift'])} | "
                     f"{s['verdict_vs_reference']} |")
    v = prim["relative_uplift"]
    lines += [
        "",
        f"**Reading.** In the primary setting ({prim['k_sperm']} sperm × {prim['m_oocyte']} oocyte-side "
        f"images) picking the top-ranked pair gives a both-good rate of {pct(prim['top_ranked_rate']['value'])} "
        f"versus {pct(prim['random_rate']['value'])} for a random pair, a relative uplift of "
        f"{uplift(v)}. Its interval lies {'entirely above' if prim['verdict_vs_reference'] == 'exceeds' else 'entirely below' if prim['verdict_vs_reference'] == 'falls short of' else 'around'} "
        f"the +{pct(sim['reference_claim_uplift'])} reference, so this simulation **{prim['verdict_vs_reference']} "
        f"+{pct(sim['reference_claim_uplift'])}**. That is a statement about per-gamete morphology labels "
        "on public images, not about fertilization, embryo development or pregnancy.",
        "",
        "Why the uplift is large and what it does not mean: the relative uplift is driven by how rare "
        "\"both good\" is under random choice, and with a geometric-mean score the top pair is always the "
        "best-scored sperm with the best-scored oocyte-side image, so the simulation measures two "
        "independent per-gamete rankings, not any sperm–oocyte interaction. The sperm and blastocyst "
        "test images come from different people, so every simulated pair is synthetic.", "",
    ]
    return lines


LIMITS = [
    "## Limitations", "",
    LIMITATION, "",
    "- The oocyte-side model is trained and tested on blastocyst (embryo) images as a proxy. It says "
    "nothing validated about oocytes; an oocyte image given to the demo is out of distribution.",
    "- The sperm test set is small and HuSHeM has no patient ids, so sperm heads from the same patient "
    "can be in both training and test sets; intervals are wide.",
    "- HuSHeM images are pre-cropped, stained, single sperm heads from one clinic and one microscope; "
    "real semen samples and other stains are out of distribution.",
    "- Blastocyst training labels are one embryologist's (silver) grades while test labels are expert "
    "consensus (gold); the ≥3BB cut-off is a conventional morphology threshold, not an outcome.",
    "- P(good) values are not calibrated against each other, and the pair score has no interaction term.",
    "- The selection simulation uses per-gamete labels only. It is not a clinical outcome and must not be "
    "quoted as a fertilization, pregnancy or live-birth effect.",
    f"- {DISCLAIMER}", "",
]


def write_report() -> None:
    metrics = json.loads((RESULTS / "metrics.json").read_text())
    sim = json.loads((RESULTS / "simulation.json").read_text())
    ds = registry()
    lines = [
        "# Zygos research prototype — results", "",
        "<!-- generated by `uv run zygos report` from results/*.json; do not edit by hand -->", "",
        f"**{DISCLAIMER}**", "",
        LIMITATION, "",
        "Reproduce everything (download, preprocess, train, evaluate, simulate, export, report): "
        "`uv run zygos all`.", "",
    ]
    lines += _datasets_section(ds, metrics) + _methods_section(metrics) + _metrics_section(metrics)
    lines += _simulation_section(sim) + LIMITS
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "RESULTS.md").write_text("\n".join(lines))
    _model_cards(metrics, {d["id"]: d for d in ds})
    print(f"[report] wrote {REPORTS / 'RESULTS.md'} and model cards")


def _model_cards(metrics: dict, ds: dict) -> None:
    out = REPORTS / "model_cards"
    out.mkdir(parents=True, exist_ok=True)
    data_notes = {
        "sperm": "HuSHeM: 216 stained, pre-cropped human sperm-head images (131×131) from 15 patients at "
                 "one Iranian clinic, four consensus morphology classes.",
        "oocyte": "Kromp et al. 2023: day-5 human blastocyst images (embryos, not oocytes) with Gardner "
                  "grades; silver labels for training, gold consensus labels for the test split.",
    }
    for kind, m in metrics["models"].items():
        d = ds[m["dataset"]]
        card = [
            f"# Model card — {TITLES[kind]}", "",
            f"**{DISCLAIMER}** Not a medical device; do not use for any clinical decision.", "",
            "## Intended use",
            "Research and demonstration: scoring a single image for the Zygos prototype's pair-ranking demo, "
            "and as a documented baseline for future work. Not for selecting real gametes or embryos.", "",
            "## Model",
            f"ResNet-18 (ImageNet weights) fine-tuned end to end; input {m['input_size']} RGB, ImageNet "
            f"mean/std; output logits over {m['classes']}; P(good) = sum of softmax over {m['good_classes']}. "
            f"Exported as `{kind}.onnx` (input `input`, output `logits`).", "",
            "## Data",
            f"{d['name']} — {d['url']} — {d['license']}. {data_notes[kind]} Citation: {d['citation']}", "",
            f"Split sizes: train {m['n_train']}, validation {m['n_val']}, test {m['n_test']} "
            f"(see `results/splits.json`).", "",
            "## Task", m["task"], "",
            "## Held-out test metrics (bootstrap intervals)",
            f"- Accuracy: {ci3(m['accuracy'])}",
            f"- Macro-F1: {ci3(m['macro_f1'])}",
            f"- AUC ({m['auc']['kind']}): {ci3(m['auc'])}",
            f"- Good-vs-not AUC of P(good): {ci3(m['good_vs_not_auc'])}",
            f"- n_test = {m['n_test']} ({m['n_test_good']} good)", "",
            "## Limitations",
            "- No external validation; probabilities are not calibrated.",
        ]
        if kind == "oocyte":
            card += ["- Trained on embryo (blastocyst) images as a proxy for oocyte quality. It has never "
                     "seen an oocyte; its outputs on oocyte images are not validated.",
                     "- Silver (single-embryologist) training labels vs gold (consensus) test labels.",
                     "- Accuracy is near the majority-class rate; use it as a ranker (AUC), not a classifier."]
        else:
            card += ["- Tiny dataset (216 images, one clinic, one microscope, one stain): wide intervals.",
                     "- No patient ids in HuSHeM: train/test may share patients."]
        card += ["- Used inside a pair score that is a documented combination, not a model of pair outcomes:",
                 "", LIMITATION, ""]
        (out / f"{kind}.md").write_text("\n".join(card))
