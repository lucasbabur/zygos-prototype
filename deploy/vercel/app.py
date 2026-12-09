"""Vercel entrypoint for the Zygos demo (FastAPI app from app/server, built into this dir by deploy/vercel.sh).

The ONNX models are not in the function bundle. On cold start each instance downloads the release
tar.gz ($BUNDLE_URL) once, unpacks it under /tmp and reuses it for every later request.
"""
import fcntl
import os
from pathlib import Path

from fetch_bundle import fetch

BUNDLE_URL = os.environ.get(
    "BUNDLE_URL",
    "https://github.com/lucasbabur/zygos-prototype/releases/download/bundle-2026.12.0/zygos-bundle-2026.12.0.tar.gz")
TMP = Path("/tmp/zygos")
BUNDLE = TMP / ("bundle-" + BUNDLE_URL.rsplit("/", 1)[-1].removesuffix(".tar.gz"))

TMP.mkdir(parents=True, exist_ok=True)
with open(TMP / ".lock", "w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    if not (BUNDLE / "meta.json").is_file():
        fetch(BUNDLE_URL, BUNDLE)
os.environ["ZYGOS_BUNDLE_DIR"] = str(BUNDLE)

from server.main import app  # noqa: E402  (needs ZYGOS_BUNDLE_DIR set above)

__all__ = ["app"]
