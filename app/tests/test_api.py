"""API tests against the dev bundle (built on demand). Run: app/.venv/bin/python -m pytest -q app/tests"""
import base64
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

APP = Path(__file__).resolve().parent.parent
DEV = APP / ".dev-bundle"
if not (DEV / "meta.json").is_file():
    subprocess.run([sys.executable, str(APP / "dev/make_dev_bundle.py"), str(DEV)], check=True)
os.environ.setdefault("ZYGOS_BUNDLE_DIR", str(DEV))
sys.path.insert(0, str(APP))
sys.path.insert(0, str(APP.parent / "src"))

from fastapi.testclient import TestClient  # noqa: E402  (imported after the sys.path and bundle env setup above)

from server import features, inference  # noqa: E402  (imported after the sys.path and bundle env setup above)
from server.main import DISCLAIMER, LIMITATION, app  # noqa: E402  (imported after the sys.path and bundle env setup above)
from zygos.pair.score import pair_score  # noqa: E402  (imported after the sys.path and bundle env setup above)

client = TestClient(app)


def _ids():
    s = client.get("/api/samples").json()
    return [x["id"] for x in s["sperm"][:3]], [x["id"] for x in s["oocyte"][:3]]


def _png(color=(120, 60, 140), size=(64, 64)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_index_has_disclaimer_and_limitation():
    r = client.get("/")
    assert r.status_code == 200 and DISCLAIMER in r.text and LIMITATION in r.text


def test_healthz():
    h = client.get("/healthz").json()
    assert h["status"] == "ok" and set(h["models"]) == {"sperm", "oocyte"}


def test_head_on_page_and_health():
    assert client.head("/").status_code == 200
    assert client.head("/healthz").status_code == 200


def test_samples_served():
    s = client.get("/api/samples").json()
    assert len(s["sperm"]) >= 3 and len(s["oocyte"]) >= 3
    assert client.get(s["sperm"][0]["url"]).status_code == 200


def test_score_samples_contract():
    sp, oo = _ids()
    r = client.post("/api/score", data={"sample_ids": json.dumps(sp + oo)})
    assert r.status_code == 200
    body = r.json()
    assert len(body["gametes"]) == 6 and len(body["pairs"]) == 9
    scores = [p["score"] for p in body["pairs"]]
    assert scores == sorted(scores, reverse=True)
    assert [p["rank"] for p in body["pairs"]] == list(range(1, 10))
    q = {g["id"]: g["quality"] for g in body["gametes"]}
    for p in body["pairs"]:
        assert p["score"] == pytest.approx(pair_score(q[p["sperm_id"]], q[p["oocyte_id"]]), abs=1e-5)
        assert p["explanation"]["limiting_side"] in {"sperm", "oocyte", "neither"}
    for g in body["gametes"]:
        assert base64.b64decode(g["saliency_png"].split(",", 1)[1])[:4] == b"\x89PNG"
        assert abs(sum(g["class_probs"].values()) - 1) < 1e-4
    assert body["limitation"] == LIMITATION and body["disclaimer"] == DISCLAIMER


def test_upload_and_sample_mix():
    _, oo = _ids()
    r = client.post("/api/score", files=[("sperm", ("a.png", _png(), "image/png"))],
                    data={"sample_ids": json.dumps(oo[:2])})
    assert r.status_code == 200 and len(r.json()["pairs"]) == 2


@pytest.mark.parametrize("payload,status", [
    ({"files": [("sperm", ("bad.png", b"nope", "image/png")), ("oocyte", ("b.png", b"x", "image/png"))]}, 400),
    ({"data": {"sample_ids": "not json"}}, 400),
    ({"data": {"sample_ids": json.dumps(["zzz"])}}, 400),
    ({"files": [("sperm", ("a.png", _png(), "image/png"))]}, 400),
    ({"files": [("sperm", (f"{i}.png", _png((i, 0, 0)), "image/png")) for i in range(9)]
      + [("oocyte", ("o.png", _png(), "image/png"))]}, 400),
    ({"files": [("sperm", ("big.png", b"0" * (5 * 1024 * 1024 + 1), "image/png")),
                ("oocyte", ("o.png", _png(), "image/png"))]}, 413),
])
def test_bad_input_is_readable_4xx(payload, status):
    r = client.post("/api/score", **payload)
    assert r.status_code == status and r.json()["error"]


def test_features_on_synthetic_shapes():
    img = Image.new("L", (200, 200), 200)
    from PIL import ImageDraw
    ImageDraw.Draw(img).ellipse([50, 50, 150, 150], fill=60)
    f = features.compute("oocyte", img.convert("RGB"))
    assert f["segmented"] and f["shape_regularity"]["value"] > 0.85
    img2 = Image.new("L", (200, 200), 200)
    ImageDraw.Draw(img2).ellipse([70, 30, 130, 170], fill=60)
    s = features.compute("sperm", img2.convert("RGB"))
    assert s["segmented"] and 0.4 < s["ellipticity"]["value"] < 0.7


def test_pair_score_properties():
    assert pair_score(1, 1) == 1 and pair_score(0, 0.9) == 0
    assert pair_score(0.25, 1) == pytest.approx(0.5)
    assert pair_score(0.3, 0.8) == pair_score(0.8, 0.3)


def test_saliency_flat_flag_matches_max_drop():
    sp, oo = _ids()
    body = client.post("/api/score", data={"sample_ids": json.dumps(sp + oo)}).json()
    for g in body["gametes"]:
        assert g["saliency_flat"] == (g["saliency_max_drop"] < inference.FLAT_BELOW)


def test_overlay_uses_absolute_scale():
    img = Image.new("L", (60, 60), 128)
    decode = lambda uri: np.asarray(Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))), np.float32)
    tiny = np.zeros((inference.GRID, inference.GRID)); tiny[0, 0] = 0.01   # under FLAT_BELOW: flat, no hotspot
    small = np.zeros_like(tiny); small[0, 0] = 0.05
    large = np.zeros_like(tiny); large[0, 0] = 0.5
    flat = decode(inference.GameteModel._overlay(img, tiny))
    assert flat.std(axis=(0, 1)).max() < 1e-6  # every pixel the same dimmed grey
    # Per-image normalisation would make these identical; on the absolute scale the small drop is fainter.
    peak = lambda d: decode(inference.GameteModel._overlay(img, d)).max()
    assert flat.max() < peak(small) < 0.6 * peak(large)
