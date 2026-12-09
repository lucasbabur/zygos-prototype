"""Download every registered dataset into data/raw/<id>/ and verify its published checksum.

Checksums are the ones the host publishes (Mendeley: sha256, figshare: md5), stored in
data/datasets.json. A file that already exists and verifies is not downloaded again.
"""
import hashlib
import json
import urllib.request
from pathlib import Path

import libarchive

from zygos.paths import RAW, REGISTRY

UA = {"User-Agent": "zygos-research-pipeline/1.0"}


def registry() -> list[dict]:
    return json.loads(REGISTRY.read_text())


def _digest(path: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify(path: Path, spec: dict) -> bool:
    if not path.is_file():
        return False
    for algo in ("sha256", "md5"):
        if algo in spec:
            return _digest(path, algo) == spec[algo]
    raise ValueError(f"no checksum registered for {spec['filename']}")


def _fetch(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:
        total, done = int(r.headers.get("Content-Length") or 0), 0
        for chunk in iter(lambda: r.read(1 << 20), b""):
            f.write(chunk)
            done += len(chunk)
            if total and done % (50 << 20) < (1 << 20):
                print(f"    {done >> 20} / {total >> 20} MB")
    tmp.rename(dest)


def _extract(archive: Path, out: Path) -> None:
    """Extract zip or rar with libarchive (handles both formats, no external binary)."""
    out.mkdir(parents=True, exist_ok=True)
    root = out.resolve()
    with libarchive.file_reader(str(archive)) as entries:
        for entry in entries:
            target = (out / entry.pathname).resolve()
            if not str(target).startswith(str(root)):
                raise ValueError(f"unsafe path in archive: {entry.pathname}")
            if entry.isdir:
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not entry.isfile:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("wb") as f:
                for block in entry.get_blocks():
                    f.write(block)


def download_all() -> None:
    for ds in registry():
        ddir = RAW / ds["id"]
        ddir.mkdir(parents=True, exist_ok=True)
        for spec in ds["files"]:
            dest = ddir / spec["filename"]
            if _verify(dest, spec):
                print(f"[download] {ds['id']}: {dest.name} present, checksum ok")
            else:
                print(f"[download] {ds['id']}: fetching {spec['url']}")
                _fetch(spec["url"], dest)
                if not _verify(dest, spec):
                    dest.unlink()
                    raise RuntimeError(f"checksum mismatch for {dest}")
                print(f"[download] {ds['id']}: checksum ok")
            marker = ddir / "extracted" / f".{spec['filename']}.done"
            if not marker.exists():
                print(f"[download] {ds['id']}: extracting {dest.name}")
                _extract(dest, ddir / "extracted")
                marker.touch()
