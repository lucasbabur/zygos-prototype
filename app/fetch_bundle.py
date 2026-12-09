#!/usr/bin/env python3
"""Download the model bundle tar.gz and unpack it so DEST/meta.json exists.

Used by the Dockerfile at build time and by the Vercel entrypoint (deploy/vercel/app.py) on cold start.
Usage: python fetch_bundle.py URL DEST
Accepts archives with the bundle files at the top level or inside one directory.
"""
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REQUIRED = ("meta.json", "sperm.onnx", "oocyte.onnx", "samples/index.json")


def fetch(url: str, dest: Path) -> None:
    """Unpack the bundle at URL into DEST (which must not exist yet)."""
    if not url:
        raise SystemExit("BUNDLE_URL is empty: pass the release tar.gz URL")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        archive = Path(tmp) / "bundle.tar.gz"
        req = urllib.request.Request(url, headers={"User-Agent": "zygos-app-build"})
        with urllib.request.urlopen(req, timeout=300) as r, open(archive, "wb") as f:
            shutil.copyfileobj(r, f)
        out = Path(tmp) / "x"
        with tarfile.open(archive) as t:
            t.extractall(out, filter="data")
        archive.unlink()
        metas = sorted(out.rglob("meta.json"), key=lambda p: len(p.parts))
        if not metas:
            raise SystemExit(f"no meta.json inside {url}")
        for need in REQUIRED:
            if not (metas[0].parent / need).is_file():
                raise SystemExit(f"bundle is missing {need}")
        metas[0].parent.rename(dest)  # same filesystem: atomic, so a half-unpacked bundle is never visible


if __name__ == "__main__":
    target = Path(sys.argv[2]).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    fetch(sys.argv[1], target)
    print(f"bundle unpacked to {target}")
