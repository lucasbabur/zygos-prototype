#!/usr/bin/env python3
"""A2: the canonical pair-score limitation and the clinical disclaimer appear verbatim.

Usage: check_limitation.py [repo_root] [--live URL] [--app-only|--docs-only]  (skip docs / skip app html)
Checks reports/RESULTS.md, README.md, the app's HTML (app/**/index.html) and, with --live,
the served page. Also scans for language presenting pair labels as real.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import DISCLAIMER, LIMITATION, Gate, contains, fetch  # noqa: E402

argv = sys.argv[1:]
live = argv[argv.index("--live") + 1] if "--live" in argv else None
pos = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] != "--live")]
root = Path(pos[0] if pos else ".")
g = Gate("limitation")

htmls = [] if "--docs-only" in argv else sorted(p for p in (root / "app").rglob("index.html") if "node_modules" not in p.parts) if (root / "app").is_dir() else []
if "--docs-only" not in argv:
    g.check(bool(htmls), f"app index.html found ({[str(p.relative_to(root)) for p in htmls]})")
targets = {} if "--app-only" in argv else {"reports/RESULTS.md": root / "reports/RESULTS.md", "README.md": root / "README.md"}
targets.update({str(p.relative_to(root)): p for p in htmls})
for label, p in targets.items():
    txt = p.read_text() if p.is_file() else ""
    g.check(contains(txt, LIMITATION), f"{label}: canonical limitation sentence")
    if label != "reports/RESULTS.md":
        g.check(contains(txt, DISCLAIMER), f"{label}: clinical disclaimer")

claims = re.compile(r"(trained|validated|labell?ed) on (real|actual|clinical) (sperm[–-]oocyte )?pair", re.I)
for label, p in targets.items():
    txt = p.read_text() if p.is_file() else ""
    for m in claims.finditer(txt):
        ctx = txt[max(0, m.start() - 40):m.end()]
        g.check(re.search(r"\bnot\b|\bno\b|never", ctx, re.I) is not None, f"{label}: no positive claim of real pair labels: '{ctx.strip()}'")

if live:
    st, body, _ = fetch(live)
    html = body.decode(errors="replace")
    g.check(st == 200, f"live {live} → {st}")
    g.check(contains(html, LIMITATION), "live page: canonical limitation sentence")
    g.check(contains(html, DISCLAIMER), "live page: clinical disclaimer")
g.done()
