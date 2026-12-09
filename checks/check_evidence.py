#!/usr/bin/env python3
"""Final gate: evidence/ is complete — screenshots at 1440/375, REPORT.md with links, revisions, verdicts.

Usage: check_evidence.py [repo_root]
"""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate  # noqa: E402  (sibling import of the fleet helper)

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
ev = root / "evidence"
g = Gate("evidence")


def png_size(p):
    b = p.read_bytes()[:24]
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", b[16:24])


for w in (1440, 375):
    shots = [p for p in ev.glob("*.png") if str(w) in p.name]
    sizes = [png_size(p) for p in shots]
    ok = any(s and abs(s[0] - w) <= 2 or (s and abs(s[0] - 2 * w) <= 4) for s in sizes)
    g.check(ok, f"a {w}px-wide PNG screenshot exists ({[p.name for p in shots]} {sizes})")
landing = [p for p in ev.glob("*.png") if "landing" in p.name]
g.check(bool(landing), f"landing screenshot exists ({[p.name for p in landing]})")
rep = ev / "REPORT.md"
if g.check(rep.is_file(), "evidence/REPORT.md exists"):
    t = rep.read_text()
    g.check(bool(re.search(r"https://github\.com/lucasbabur/zygos-prototype", t)), "links the public repo")
    g.check(bool(re.search(r"https?://\S+", t)) and "Demo" in t, "names the live demo URL")
    g.check(bool(re.search(r"\b[0-9a-f]{7,40}\b", t)), "records a git revision")
    for a in ("A1", "A2", "A3", "A4", "A5"):
        g.check(a in t, f"covers {a}")
    g.check(len(re.findall(r"\bPASS\b", t)) >= 2, "records reviewer PASS verdicts")
    for m in re.findall(r"\]\((?!https?:)([^)#]+)\)", t):
        g.check((ev / m).exists() or (root / m).exists(), f"local link resolves: {m}")
    g.check(not re.search(r"\bTODO\b|TBD|lorem ipsum|\{\{", t), "no placeholders")
g.done()
