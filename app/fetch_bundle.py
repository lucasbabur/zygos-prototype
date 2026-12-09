#!/usr/bin/env python3
"""Download the model bundle tar.gz and unpack it so DEST/meta.json exists (used by the Dockerfile).

Usage: python fetch_bundle.py URL DEST
Accepts archives with the bundle files at the top level or inside one directory.
"""
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

url, dest = sys.argv[1], Path(sys.argv[2])
if not url:
    sys.exit("BUNDLE_URL build arg is empty: pass --build-arg BUNDLE_URL=<release tar.gz URL>")
with tempfile.TemporaryDirectory() as tmp:
    archive = Path(tmp) / "bundle.tar.gz"
    req = urllib.request.Request(url, headers={"User-Agent": "zygos-app-build"})
    with urllib.request.urlopen(req, timeout=300) as r, open(archive, "wb") as f:
        shutil.copyfileobj(r, f)
    out = Path(tmp) / "x"
    with tarfile.open(archive) as t:
        t.extractall(out, filter="data")
    metas = sorted(out.rglob("meta.json"), key=lambda p: len(p.parts))
    if not metas:
        sys.exit(f"no meta.json inside {url}")
    shutil.copytree(metas[0].parent, dest)
for need in ("meta.json", "sperm.onnx", "oocyte.onnx", "samples/index.json"):
    if not (dest / need).is_file():
        sys.exit(f"bundle is missing {need}")
print(f"bundle unpacked to {dest}")
