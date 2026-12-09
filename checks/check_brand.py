#!/usr/bin/env python3
"""Design-system gate: the app uses the landing page's tokens, fonts and a dark canvas.

Usage: check_brand.py [repo_root]   (scans app/**/*.html|css)
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate  # noqa: E402  (sibling import of the fleet helper)

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
g = Gate("brand")
src = [p for p in (root / "app").rglob("*") if p.suffix in (".html", ".css") and "node_modules" not in p.parts] \
    if (root / "app").is_dir() else []
g.check(bool(src), f"{len(src)} app html/css files")
css = "\n".join(p.read_text(errors="replace") for p in src).lower()
for tok in ("#0a0506", "#ff2a3d", "#9b0f1f", "#ff6b5a", "#f6ecec"):
    g.check(tok in css, f"landing token {tok} used")
for font in ("fraunces", "inter tight", "jetbrains mono"):
    g.check(font in css, f"font {font} loaded")
bodybg = re.findall(r"body\s*\{[^}]*background(?:-color)?\s*:\s*([^;}]+)", css)
g.check(bool(bodybg) and all(not re.search(r"#fff\b|#ffffff|white", b) for b in bodybg),
        f"body background is dark ({bodybg[:2]})")
hexes = set(re.findall(r"#[0-9a-f]{6}\b", css))
landing = {"#0a0506", "#120809", "#f6ecec", "#b9a2a3", "#9a8183", "#9b0f1f", "#e3142c", "#ff2a3d", "#ff6b5a",
           "#ffffff", "#000000", "#5a3a3c", "#7d5a5c", "#140a0b"}
off = sorted(hexes - landing)
g.check(len(off) <= 6, f"off-palette hex colours limited (≤6): {off}")
g.check("research prototype" in css, "disclaimer present in markup")
g.done()
