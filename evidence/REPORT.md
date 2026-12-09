# Zygos prototype: Fleet zygos-t3 delivery report

**Status: ACCEPTED.** All gates pass, and the independent ML and QA/design reviewers both returned PASS (details below).

- **Demo:** https://zygos-prototype.vercel.app
- **Repo:** https://github.com/lucasbabur/zygos-prototype
- **Model bundle (GitHub release):** https://github.com/lucasbabur/zygos-prototype/releases/tag/bundle-2026.12.0
- **Landing page:** https://lucasbabur.github.io/ivf-ai-landing/ ("Try the prototype" in the nav and hero, landing commit `23088a5`)
- **Revisions:** ML review on `8b12175`; final app and evidence on `3fbfc7d` (later commits only add evidence)

## What this report covers

1. [The story in one minute](#1-the-story-in-one-minute)
2. [A1: one command reproduces everything](#a1-one-command-reproduces-everything)
3. [A2: honest data, honest numbers, a stated limitation](#a2-honest-data-honest-numbers-a-stated-limitation)
4. [A3: the live demo works in a real browser](#a3-the-live-demo-works-in-a-real-browser)
5. [A4: the landing page sends people to it](#a4-the-landing-page-sends-people-to-it)
6. [A5: independent reviewers](#a5-independent-reviewers)
7. [Results at a glance](#results-at-a-glance)
8. [What went sideways, and what is still open](#what-went-sideways-and-what-is-still-open)

## 1. The story in one minute

Zygos claims that AI can pick better sperm–oocyte pairs before fertilization. No public dataset records which pairs went on to succeed, so this prototype does the honest version of that claim:

1. A model rates sperm heads (HuSHeM).
2. A second model rates the egg side. **No labelled public human oocyte dataset exists**, so it is trained on human *blastocyst* images (Kromp et al. 2023) as a stated proxy, and it is labelled as a proxy everywhere.
3. A documented formula combines the two: pair score = √(q_sperm × q_oocyte), the geometric mean of the two P(good) values, so the weaker gamete pulls the pair down.
4. The "+25%" idea is tested only as a **simulation on held-out per-gamete labels, not a clinical outcome**.

The canonical limitation appears word for word in the report, the README and the app:

> No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a documented combination of per-gamete quality models, not a model trained on real pair outcomes.

## A1: one command reproduces everything

| Check | How | Result |
|---|---|---|
| Clean-clone reproduction | ML reviewer: fresh clone of `8b12175`, then `timeout 5400 uv run zygos all` and nothing else | exit 0 in **12 min 02 s** (download, preprocess, train, evaluate, simulate, export, report) |
| Numbers match the run | Re-run `results/*.json` compared with the committed files | every metric, CI bound, confusion matrix and simulation value identical (diff 0.0000); `splits.json` and `test_predictions.json` byte-identical |
| Report numbers come from the run | `python3 checks/check_report_numbers.py .` | PASS, 99 numbers traced ([log](checks/check_report_numbers.log)) |
| Tests | `uv run pytest -q` | 15 passed (ML), 16 passed (app) |

Environment: principal-ubuntu, CPU training (the GTX 1660 SUPER was not needed), Python via `uv`.

## A2: honest data, honest numbers, a stated limitation

| Dataset | Used for | License | URL |
|---|---|---|---|
| HuSHeM (Shaker et al. 2017) | sperm head morphology, 4 classes | CC BY 4.0 (confirmed via the Mendeley API) | https://data.mendeley.com/datasets/tt3yj2pf38/3 |
| Human blastocyst dataset (Kromp et al. 2023) | egg-side proxy, good = Gardner ≥ 3BB | CC BY 4.0 (confirmed via DataCite) | https://doi.org/10.6084/m9.figshare.20123153.v3 |

| Gate | Result |
|---|---|
| `check_datasets.py`: every dataset has a URL, a named license and a citation in RESULTS.md and README.md, and the URLs resolve | PASS 27/0 ([log](checks/check_datasets.log)) |
| `check_limitation.py`: the canonical sentence and the disclaimer appear in the report, README and app, with no claim of real pair labels | PASS repo ([log](checks/check_limitation.log)) and live ([log](checks/check_limitation-live.log)) |
| `check_report_numbers.py`: no number in the report is missing from `results/*.json` | PASS 99/0 |

## A3: the live demo works in a real browser

| Gate | Result |
|---|---|
| `check_live_api.py https://zygos-prototype.vercel.app --image …`: contract routes, 9 pairs for 3 × 3, sorted, explained, PNG saliency maps, model output varies (not a stub), deterministic, corrupt upload returns 4xx, upload path works | PASS 21/0 ([log](checks/check_live_api.log)) |
| `e2e_journey.py`: agent-browser at 1440×900 and 375×812, samples → score → ranked pairs with explanations, saliency images loaded, no horizontal overflow, plus a real file upload | PASS 32/0 ([log](checks/e2e_journey.log)) |
| `curl -sI` on the demo and `/healthz` | HTTP/2 200 ([curl.txt](curl.txt)) |
| `check_brand.py`: landing tokens, fonts, dark canvas | PASS 12/0 ([log](checks/check_brand.log)) |

Desktop (1440px):

![Ranked pairs at 1440px](journey-1440-results.png)

Mobile (375px):

![Ranked pairs at 375px](journey-375-results.png)

Full pages: [journey-1440.png](journey-1440.png), [journey-375.png](journey-375.png), [upload journey](journey-upload-1440.png).

## A4: the landing page sends people to it

| Check | Result |
|---|---|
| `check_landing.py https://lucasbabur.github.io/ivf-ai-landing/ https://zygos-prototype.vercel.app` | PASS 6/0: two "Try the prototype" anchors, both pointing at the demo, and the target returns 200 and is the demo ([log](checks/check_landing.log)) |
| `curl` on the live landing page | 200, with both anchors quoted in [curl.txt](curl.txt) |
| Only the nav CTA and hero CTA row were touched (another agent owns the founder section) | landing commit `23088a5` |

![Landing page at 1440px](landing-1440.png)

Mobile: [landing-375.png](landing-375.png).

## A5: independent reviewers

**ML reviewer: PASS** (round 2, on `8b12175`). It reproduced the run exactly and recomputed the metrics with sklearn from the per-image predictions. It confirmed that AUC is computed from probabilities (a hard-label AUC would be 0.742, not 0.854), that the blastocyst split is disjoint by patient and cycle, that no model is selected on the test set, that the bootstrap CIs are correct, and that both licenses are CC BY 4.0. It found the "+25%" simulation honestly labelled and not tuned. It left four minor notes (below). Full verdict: [reviews/ml-review.md](reviews/ml-review.md).

**QA/design reviewer: PASS.** Round 1 used the live app as a first-time visitor at both widths, with the keyboard only, through every state (empty, loading, client error, server error, results) and both landing buttons. It judged the app usable, finished and clearly on-brand, with one major finding: heat maps for near-zero gametes looked like confident evidence. The app builder fixed that (fixed-scale maps, with a flat "no single patch changes this score" state), plus a balanced sample set and rounding below 0.01 (`9794174`, `5f8f658`). The reviewer then re-checked the live app (round 2). Full verdict and screenshots: [reviews/qa-design-review.md](reviews/qa-design-review.md), [qa/](qa/).

**Round-2 QA verdict: PASS.** On the live app at 1440 and 375 px, all three fixes were confirmed by eye: flat, dimmed maps for s03, s04, o05 and o06, a balanced sample set, and no self-contradicting formula on any row. A full regression pass (samples, upload, error, keyboard, console, overflow) found nothing broken. Screenshots: [round2-gamete-cards-1440.png](qa/round2-gamete-cards-1440.png), [round2-flat-pair-rows-1440.png](qa/round2-flat-pair-rows-1440.png), [round2-low-score-rounding-1440.png](qa/round2-low-score-rounding-1440.png).

## Results at a glance

From `results/metrics.json` and `results/simulation.json` (held-out test sets, bootstrap 95% CIs):

| Model | n test | Accuracy | Macro-F1 | AUC |
|---|---|---|---|---|
| Sperm head morphology (HuSHeM, 4 classes) | 44 | 0.886 [0.795, 0.977] | 0.885 [0.767, 0.972] | 0.995 [0.985, 1.0] |
| Egg-side proxy: blastocyst quality (not oocytes) | 279 | 0.728 [0.677, 0.781] | 0.716 [0.661, 0.770] | 0.854 [0.803, 0.900] |

**"+25%" simulation (simulation on held-out per-gamete labels, not a clinical outcome).** For cohorts of 5 sperm × 5 egg-side images drawn from the test sets, the top-ranked pair had both gametes labelled good 71.5% of the time [45.3%, 86.3%], against 16.7% for a randomly chosen pair. That is a relative uplift of +328% [+224%, +467%], so the simulation exceeds the +25% reference. Treat it with care: the sperm test set is small (n = 44, 11 normal) and HuSHeM cannot be split by patient, so its good-vs-not AUC of 1.0 is optimistic, and this uplift builds on it. The report says so.

## What went sideways, and what is still open

**Hosting took three detours.** Railway's trial had expired. Hugging Face Spaces needed an account: Hermes tried three times and got stuck each time on his vault's password handling. (The fleet added a generated login to his vault without ever displaying it, but his fill tool refuses signup fields.) After three attempts the blocker was closed, and the demo went to **Vercel** (Hobby, CLI already logged in). The function downloads the model bundle from the GitHub release into `/tmp` on cold start, because 88 MB of ONNX would not fit in the function package. Cold start takes about 8 s; warm requests about 0.7 s. Logs: [deploy-railway.log](deploy-railway.log), [deploy-vercel.log](deploy-vercel.log).

**Open items, all minor:**
- QA round-2 minors: thumbnail captions are cut off on desktop ("s05.png · f…"); the flat-map caption shifts card headers by about 12 px; the "limits this pair" wording is unclear when both sides are below 0.001.
- QA findings 4–9 (polish): a broken-image tile for unreadable uploads, identical "upload" labels on upload tiles, letterboxed oocyte images, section numbering before scoring, a very long mobile results page, and no special emphasis on rank 1.
- ML notes: cite DataCite as the blastocyst license source; show the gap between the egg-side validation AUC (0.976, silver labels) and the test AUC (0.854, gold labels); the sperm AUC of 1.0 is optimistic (already disclosed).
- Each push to `main` also triggers a Vercel Git deploy that fails within seconds. Production is served by `deploy/vercel.sh`, so the site is unaffected; disconnecting the Git integration would silence it.
- Side effect of the first run: the integrator ran `docker builder prune -f` to free a full disk, which cleared about 46.6 GB of Docker build cache across all projects.

## How each result was verified

Every gate is a script in `checks/`. `python3 checks/selftest.py` proves that each one passes on known-good input and fails on known-bad and missing input: 29/29 cases, including the browser journey against a deliberately broken mock app ([log](checks/selftest.log)). Gate logs end in their real exit codes. The coordinator re-ran every command gate on `3fbfc7d` after the last redeploy: all exit 0.
