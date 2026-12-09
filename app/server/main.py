"""Zygos demo API (CONTRACT §App HTTP API) and static frontend."""
import io
import json
import os
import re
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from .inference import GameteModel
from .pair import FORMULA, METHOD, pair_score

LIMITATION = ("No public dataset has labelled sperm–oocyte pair outcomes, so the pair compatibility score is a "
              "documented combination of per-gamete quality models, not a model trained on real pair outcomes.")
DISCLAIMER = "Research prototype, not for clinical use."
KINDS = ("sperm", "oocyte")
MAX_PER_KIND = 8
MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000

APP_DIR = Path(__file__).resolve().parent.parent
BUNDLE = Path(os.environ.get("ZYGOS_BUNDLE_DIR", APP_DIR / "bundle")).resolve()
STATIC = APP_DIR / "static"
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

META = json.loads((BUNDLE / "meta.json").read_text())
VERSION = str(META["version"])
MODELS = {k: GameteModel(k, BUNDLE, META["models"][k]) for k in KINDS}
INDEX = json.loads((BUNDLE / "samples/index.json").read_text())
SAMPLES: dict[str, tuple[str, dict]] = {}
for _kind in KINDS:
    for _s in INDEX[_kind]:
        if _s["id"] in SAMPLES:
            raise RuntimeError(f"duplicate sample id {_s['id']} in samples/index.json")
        SAMPLES[_s["id"]] = (_kind, _s)


class BadInput(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def _decode(data: bytes, name: str) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Image.DecompressionBombError:
        raise BadInput(f"“{name}” is too large in pixels (limit {MAX_PIXELS // 1_000_000} megapixels).", 413)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise BadInput(f"“{name}” is not a readable image. Use PNG, JPEG, BMP or TIFF.")
    if min(img.size) < 16:
        raise BadInput(f"“{name}” is too small ({img.width}×{img.height}px); use at least 16×16.")
    return img.convert("RGB")


def _warm():
    for kind, s in SAMPLES.values():
        data = (BUNDLE / "samples" / s["file"]).read_bytes()
        MODELS[kind].analyse(data, _decode(data, s["id"]))


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=_warm, daemon=True).start()
    yield


app = FastAPI(title="Zygos prototype", version=VERSION, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/samples", StaticFiles(directory=BUNDLE / "samples"), name="samples")


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message, "detail": message}, status_code=status)


@app.exception_handler(BadInput)
async def _bad_input(_req: Request, exc: BadInput):
    return _error(exc.status, exc.message)


@app.exception_handler(RequestValidationError)
async def _invalid(_req: Request, exc: RequestValidationError):
    return _error(422, "The request was not understood: send images as multipart fields “sperm” / “oocyte” or a JSON list in “sample_ids”.")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html", media_type="text/html")


@app.get("/healthz")
def healthz():
    return {"status": "ok", "models": {k: VERSION for k in KINDS}}


@app.get("/api/meta")
def meta():
    keep = ("display_name", "dataset", "classes", "good_classes", "metrics")
    return {"version": VERSION,
            "models": {k: {f: META["models"][k].get(f) for f in keep} for k in KINDS},
            "pair_score": {"method": METHOD, "formula": FORMULA},
            "limitation": LIMITATION, "disclaimer": DISCLAIMER,
            "limits": {"per_kind": MAX_PER_KIND, "bytes": MAX_BYTES}}


@app.get("/api/samples")
def samples():
    return {k: [{"id": s["id"], "url": f"/samples/{s['file']}", "label": s.get("label"),
                 "dataset": s.get("dataset"), "attribution": s.get("attribution")} for s in INDEX[k]]
            for k in KINDS}


def _clean_name(name: str | None, fallback: str) -> str:
    name = re.sub(r"[^\w.\- ]+", "_", Path(name or "").name)[:60]
    return name or fallback


@app.post("/api/score")
async def score(sperm: list[UploadFile] = File(default=[]), oocyte: list[UploadFile] = File(default=[]),
                sample_ids: str | None = Form(default=None)):
    items: dict[str, list[dict]] = {k: [] for k in KINDS}
    if sample_ids:
        try:
            ids = json.loads(sample_ids)
            assert isinstance(ids, list) and all(isinstance(i, str) for i in ids)
        except (ValueError, AssertionError):
            raise BadInput("“sample_ids” must be a JSON list of sample id strings.")
        for sid in dict.fromkeys(ids):
            if sid not in SAMPLES:
                raise BadInput(f"Unknown sample id “{sid}”.")
            kind, s = SAMPLES[sid]
            data = (BUNDLE / "samples" / s["file"]).read_bytes()
            items[kind].append({"id": sid, "name": f"Sample {sid}", "true_label": s.get("label"),
                                "source": "sample", "data": data})
    for kind, files in (("sperm", sperm), ("oocyte", oocyte)):
        for n, f in enumerate(files, 1):
            name = _clean_name(f.filename, f"{kind}-{n}")
            data = await f.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise BadInput(f"“{name}” is larger than 5 MB.", 413)
            if not data:
                raise BadInput(f"“{name}” is empty.")
            items[kind].append({"id": f"{kind}-upload-{n}", "name": name, "true_label": None,
                                "source": "upload", "data": data})
    for kind in KINDS:
        if len(items[kind]) > MAX_PER_KIND:
            raise BadInput(f"At most {MAX_PER_KIND} {kind} images per request (got {len(items[kind])}).")
    if not items["sperm"] or not items["oocyte"]:
        missing = " and ".join(k for k in KINDS if not items[k])
        raise BadInput(f"Add at least one {missing} image to build pairs.")
    decoded = {k: [(it, _decode(it["data"], it["name"])) for it in items[k]] for k in KINDS}

    gametes = []
    for kind in KINDS:
        for it, img in decoded[kind]:
            res = MODELS[kind].analyse(it["data"], img)
            gametes.append({"id": it["id"], "kind": kind, "name": it["name"], "source": it["source"],
                            "true_label": it["true_label"], "width": img.width, "height": img.height, **res})
    by_kind = {k: [g for g in gametes if g["kind"] == k] for k in KINDS}
    pairs = []
    for s in by_kind["sperm"]:
        for o in by_kind["oocyte"]:
            qs, qo = s["quality"], o["quality"]
            sc = pair_score(qs, qo)
            limiting = "sperm" if qs < qo else "oocyte" if qo < qs else "neither"
            lim_text = ("Both sides are equal, so neither limits the pair." if limiting == "neither" else
                        f"The {'sperm' if limiting == 'sperm' else 'oocyte-side (embryo proxy)'} quality "
                        f"{min(qs, qo):.2f} limits this pair; raising it would raise the score most.")
            pairs.append({"sperm_id": s["id"], "oocyte_id": o["id"], "score": round(sc, 6),
                          "explanation": {"method": METHOD, "formula": FORMULA,
                                          "sperm_quality": qs, "oocyte_quality": qo, "limiting_side": limiting,
                                          "text": f"Score = {FORMULA} = √({qs:.2f} × {qo:.2f}) = {sc:.2f}. {lim_text}"}})
    pairs.sort(key=lambda p: (-p["score"], p["sperm_id"], p["oocyte_id"]))
    for r, p in enumerate(pairs, 1):
        p["rank"] = r
    return {"gametes": gametes, "pairs": [{"rank": p.pop("rank"), **p} for p in pairs],
            "limitation": LIMITATION, "disclaimer": DISCLAIMER, "model_version": VERSION}
