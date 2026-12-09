## Demo app

**Research prototype, not for clinical use.**

No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a documented combination of per-gamete quality models, not a model trained on real pair outcomes.

The demo in `app/` lets you pick bundled held-out test images or upload up to 8 sperm and 8 oocyte-side
images (5 MB each). Both ONNX models run on CPU with onnxruntime. For each gamete it shows P(good)
(softmax summed over the model card's "good" classes), the class probabilities, an occlusion-sensitivity
map (P(good) re-computed with each of 6×6 patches replaced by the dataset mean; brighter = larger drop),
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

API: `GET /healthz`, `GET /api/samples`, `GET /api/meta`, `POST /api/score` (multipart `sperm`, `oocyte`,
`sample_ids`), as specified in `docs/CONTRACT.md`.
