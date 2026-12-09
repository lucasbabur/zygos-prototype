#!/usr/bin/env python3
"""A2: every dataset is registered with URL + real license, resolves, and is cited.

Usage: check_datasets.py [repo_root] [--offline]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate, fetch  # noqa: E402  (sibling import of the fleet helper)

args = [a for a in sys.argv[1:] if not a.startswith("--")]
offline = "--offline" in sys.argv
root = Path(args[0] if args else ".")
g = Gate("datasets")
reg = root / "data/datasets.json"
if not g.check(reg.is_file(), "data/datasets.json exists"):
    g.done()
ds = json.loads(reg.read_text())
g.check(isinstance(ds, list) and len(ds) >= 2, f"{len(ds)} datasets registered (need ≥2)")
kinds = {d.get("used_for") for d in ds}
g.check({"sperm", "oocyte"} <= kinds, f"datasets cover sperm and oocyte ({sorted(map(str, kinds))})")
docs = {p: (root / p).read_text() if (root / p).is_file() else "" for p in ("reports/RESULTS.md", "README.md")}
bad_lic = {"", "unknown", "n/a", "none", "tbd", "?", "unspecified"}
for d in ds:
    name = d.get("name", "?")
    for f in ("id", "name", "used_for", "url", "license", "license_url", "citation"):
        g.check(bool(str(d.get(f, "")).strip()), f"{name}: field {f} present")
    g.check(str(d.get("license", "")).strip().lower() not in bad_lic, f"{name}: license is named ({d.get('license')})")
    for p, txt in docs.items():
        g.check(name in txt and d.get("url", "@@") in txt, f"{name}: name and URL cited in {p}")
    if not offline:
        for f in ("url", "license_url"):
            u = d.get(f, "")
            if u.startswith("http"):
                st, _, _ = fetch(u, timeout=30)
                g.check(st < 400 or st in (403, 429), f"{name}: {f} resolves ({st}) {u}")
g.done()
