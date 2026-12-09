#!/usr/bin/env python3
"""A4: the live landing page has a working "Try the prototype" link to the live demo.

Usage: check_landing.py LANDING_URL DEMO_URL
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate, fetch  # noqa: E402  (sibling import of the fleet helper)

if len(sys.argv) < 3:
    print("usage: check_landing.py LANDING_URL DEMO_URL")
    sys.exit(2)
landing, demo = sys.argv[1], sys.argv[2].rstrip("/")
g = Gate("landing")
try:
    st, body, _ = fetch(landing)
except Exception as e:
    g.check(False, f"landing reachable: {e}")
    g.done()
html = body.decode(errors="replace")
g.check(st == 200, f"landing → {st}")
anchors = re.findall(r"<a\b([^>]*)>(.*?)</a>", html, re.S | re.I)
hits = [(a, t) for a, t in anchors if re.search(r"try the prototype", re.sub(r"<[^>]+>", "", t), re.I)]
g.check(len(hits) >= 1, f"'Try the prototype' anchor(s) found: {len(hits)}")
for attrs, _ in hits:
    href = re.search(r"href=\"([^\"]+)\"", attrs)
    h = href.group(1).rstrip("/") if href else ""
    g.check(h == demo or h.startswith(demo + "/"), f"href points at demo: {h}")
    if h.startswith("http"):
        st2, b2, _ = fetch(h)
        g.check(st2 == 200 and b"Research prototype" in b2, f"href target → {st2} and is the demo")
g.done()
