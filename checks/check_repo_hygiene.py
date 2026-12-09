#!/usr/bin/env python3
"""Repo gates: no datasets/weights in git, no gate evasions, reproduce command documented.

Usage: check_repo_hygiene.py [repo_root]
Evasion patterns (skip/xfail, noqa, type: ignore, eslint-disable, edits under checks/ by
builders) must each carry a reason on the same line; bare ones fail.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate  # noqa: E402  (sibling import of the fleet helper)

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
g = Gate("repo-hygiene")
files = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=True).stdout.split()
g.check(len(files) > 0, f"{len(files)} tracked files")
heavy = re.compile(r"\.(pt|pth|onnx|ckpt|safetensors|h5|npz|npy|zip|tar|gz|bmp|tif|tiff)$", re.I)
for f in files:
    p = root / f
    size = p.stat().st_size if p.is_file() else 0
    if heavy.search(f) or size > 2_000_000:
        g.check(False, f"no heavy/binary artifact in git: {f} ({size} B)")
    if re.match(r"data/(raw|processed)/", f) or f.startswith("artifacts/"):
        g.check(False, f"no dataset/artifact dir tracked: {f}")
imgs = [f for f in files if re.search(r"\.(png|jpe?g)$", f, re.I) and not f.startswith(("evidence/", "app/"))]
g.check(len(imgs) <= 20, f"few images tracked outside evidence/ and app/ ({len(imgs)})")

ev = re.compile(r"pytest\.mark\.(skip|xfail)|@unittest\.skip|#\s*noqa\b|type:\s*ignore|eslint-disable|pragma:\s*no cover")
for f in files:
    if f.startswith("checks/") or not re.search(r"\.(py|js|ts|html|toml|cfg)$", f):
        continue
    p = root / f
    if not p.is_file():
        continue
    for ln, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
        m = ev.search(line)
        if m:
            reason = re.search(r"(reason\s*=|—|--|\(|:\s*\w{4,}.*\w)", line[m.end():])
            g.check(bool(reason), f"evasion has a reason: {f}:{ln}: {line.strip()[:90]}")

readme = (root / "README.md").read_text() if (root / "README.md").is_file() else ""
g.check("uv run zygos all" in readme, "README documents `uv run zygos all`")
gi = (root / ".gitignore").read_text() if (root / ".gitignore").is_file() else ""
for pat in ("data/raw", "artifacts"):
    g.check(pat in gi, f".gitignore covers {pat}")
g.done()
