# Fleet zygos-t3 — interface contract (owned by the coordinator)

Every builder and every check works against this contract. Builders do not change it;
they report to the coordinator if it cannot hold.

## Repo layout
```
pyproject.toml            uv project "zygos" (Python 3.11/3.12)
src/zygos/                package: data/, train/, eval/, pair/, export/
app/                      demo web app (FastAPI server + static frontend), own Dockerfile
data/datasets.json        dataset registry (schema below) — committed
data/raw/, data/processed/  downloaded data — gitignored
artifacts/                checkpoints, onnx — gitignored, published as GitHub release assets
results/metrics.json      written ONLY by the eval step — committed
results/simulation.json   written ONLY by the selection simulation — committed
reports/RESULTS.md        generated from results/*.json by `uv run zygos report` — committed
reports/model_cards/*.md  one per model
README.md                 one documented reproduce command + the limitation + disclaimer
checks/                   fleet gates (coordinator-owned; builders run, never edit)
evidence/                 screenshots, check logs, REPORT.md
```

## Acceptance criteria (from the brief)
- **A1** `uv run zygos all` reproduces training + evaluation from a clean clone; report numbers match results files.
- **A2** every dataset cited with URL + license; no fabricated numbers; pair-score limitation in report, README and app.
- **A3** live demo URL → 200; browser journey picks/uploads images, gets ranked pairs with explanations; 1440px + 375px screenshots in `evidence/`.
- **A4** live landing page has a working "Try the prototype" button (screenshot + curl).
- **A5** independent ML reviewer (re-runs eval) and QA/design reviewer (uses live app) both PASS.

## One reproduce command (A1)
`uv run zygos all` = download → preprocess → train → evaluate → simulate → export (writes `artifacts/bundle/`) → report.
No separate step. Deterministic seeds. Must work from a clean clone with no manual step.

## Model bundle (`artifacts/bundle/`, published as release tar.gz; app reads it from `ZYGOS_BUNDLE_DIR`)
```
sperm.onnx  oocyte.onnx        input "input" float32 [N,3,H,W]; output "logits" [N,C]
meta.json
samples/index.json
samples/sperm/<id>.png  samples/oocyte/<id>.png     ≥6 held-out TEST images per kind
```
`meta.json`:
```json
{"version":"2026.12.0",
 "models":{"sperm":{"file":"sperm.onnx","dataset":"hushem","display_name":"Sperm head morphology",
   "classes":["normal","tapered","pyriform","amorphous"],"good_classes":["normal"],
   "input_size":[3,128,128],"mean":[0.485,0.456,0.406],"std":[0.229,0.224,0.225],
   "metrics":{"accuracy":0.0,"macro_f1":0.0,"auc":0.0,"n_test":0}},
  "oocyte":{"file":"oocyte.onnx","dataset":"…","display_name":"honest name, e.g. Embryo (blastocyst) quality — oocyte-side proxy", "…":"same keys"}},
 "pair_score":{"method":"geometric_mean","formula":"sqrt(q_sperm * q_oocyte)"}}
```
`samples/index.json`: `{"sperm":[{"id":"s01","file":"sperm/s01.png","label":"normal","dataset":"hushem","attribution":"HuSHeM, CC BY 4.0"}],"oocyte":[…]}`
P(good) = sum of softmax probabilities over `good_classes`.

## data/datasets.json
```json
[{"id":"hushem","name":"HuSHeM","used_for":"sperm","url":"https://…","license":"CC BY 4.0",
  "license_url":"https://…","citation":"Shaker et al. 2017 …","n_images":216}]
```
`license` must be a real license name, never "unknown". Datasets with no license that allows use are not used.

## results/metrics.json (shape the checks parse)
```json
{"models":{"sperm":{"dataset":"hushem","task":"…","classes":[…],"n_test":…,
   "accuracy":{"value":0.0,"ci95":[0.0,0.0]},"macro_f1":{"value":…,"ci95":[…]},
   "auc":{"value":…,"ci95":[…]}, "confusion_matrix":[[…]]},
  "oocyte":{…same…}},
 "git_rev":"…","seed":0}
```
CIs: bootstrap over the held-out set (≥1000 resamples), or Wilson for accuracy.

## Pair compatibility score
Explicit, documented, deterministic function of the two per-gamete quality outputs (e.g.
geometric mean of P(good) for each gamete), defined in `src/zygos/pair/score.py`, shared by the app.
Canonical limitation sentence, verbatim (checked in RESULTS.md, README.md and the app HTML):

> No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a documented combination of per-gamete quality models, not a model trained on real pair outcomes.

Disclaimer, verbatim, visible in the app and in the README: **Research prototype, not for clinical use.**

The "+25%" idea is reproduced only as a labelled simulation in results/simulation.json:
ranking pairs by score vs random selection, measured on held-out per-gamete quality labels.
It is labelled "simulation on held-out per-gamete labels, not a clinical outcome".

## App local run
`app/run_local.sh PORT` starts the server on PORT against `ZYGOS_BUNDLE_DIR` (default `app/bundle`, else `app/.dev-bundle`).
`checks/check_app_local.py` boots it and runs the API + browser gates.

## App HTTP API (A3; checks/check_live_api.py tests it)
- `GET /` → 200 HTML, contains the disclaimer and the limitation sentence.
- `GET /healthz` → `{"status":"ok","models":{"sperm":"<ver>","oocyte":"<ver>"}}`
- `GET /api/samples` → `{"sperm":[{"id","url","label"}…≥3], "oocyte":[…≥3]}` (bundled held-out test images; `url` serves the image)
- `POST /api/score` multipart: `sperm` (files, repeatable), `oocyte` (files, repeatable),
  and/or `sample_ids` (JSON list of sample ids). Limits: ≤8 per kind, ≤5 MB per file.
  Returns:
```json
{"gametes":[{"id","kind":"sperm|oocyte","name","quality":0-1,"class_probs":{…},
             "saliency_png":"data:image/png;base64,…","features":{…}}],
 "pairs":[{"rank":1,"sperm_id","oocyte_id","score":0-1,
           "explanation":{"method":"…","sperm_quality":…,"oocyte_quality":…,"text":"…"}}],
 "limitation":"<canonical sentence>","disclaimer":"Research prototype, not for clinical use.",
 "model_version":"…"}
```
  pairs = every sperm × oocyte, sorted by score desc, rank 1..N. Invalid/corrupt image → 4xx JSON, never 500.

## Frontend test ids (checks/e2e_journey.py drives these)
`data-testid`: `use-samples` (button loading bundled samples), `upload-sperm`, `upload-oocyte`
(file inputs), `score` (run button), `pair-row` (one per ranked pair), `pair-explanation`
(explanation inside a row), `saliency` (img), `disclaimer`, `limitation`.

## Brand
Landing tokens: bg #0a0506, scarlet #ff2a3d, crimson #9b0f1f, coral #ff6b5a, ink #f6ecec;
fonts Fraunces / Inter Tight / JetBrains Mono. Source: ~/Developer/personal/ivf-ai-landing/index.html.
