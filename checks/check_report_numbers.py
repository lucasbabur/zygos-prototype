#!/usr/bin/env python3
"""A1/A2: every number in the results report must come from the run's output files.

Usage: check_report_numbers.py [repo_root]
Every decimal (0.873), percentage (87.3%) and n=<int> in reports/RESULTS.md must match a leaf
number in results/metrics.json or results/simulation.json (rounding to the printed precision,
percentages also matched as fractions). Required metric fields per model must exist.
Lines may only opt out with `<!-- not-a-result: reason -->`; each opt-out is listed.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate  # noqa: E402  (sibling import of the fleet helper)

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
g = Gate("report-numbers")
report = root / "reports/RESULTS.md"
mpath, spath = root / "results/metrics.json", root / "results/simulation.json"
for p in (report, mpath, spath):
    g.check(p.is_file(), f"{p.relative_to(root)} exists")
if g.fails:
    g.done()

metrics = json.loads(mpath.read_text())
sim = json.loads(spath.read_text())
leaves = []


def walk(x):
    if isinstance(x, bool):
        return
    if isinstance(x, (int, float)):
        leaves.append(float(x))
    elif isinstance(x, dict):
        for v in x.values():
            walk(v)
    elif isinstance(x, list):
        for v in x:
            walk(v)


walk(metrics)
walk(sim)

models = metrics.get("models", {})
g.check({"sperm", "oocyte"} <= set(models), "metrics.json has sperm and oocyte models")
for name, m in models.items():
    for k in ("accuracy", "macro_f1", "auc"):
        v = m.get(k, {})
        ok = isinstance(v, dict) and isinstance(v.get("value"), (int, float)) and \
            isinstance(v.get("ci95"), list) and len(v["ci95"]) == 2 and \
            v["ci95"][0] <= v["value"] <= v["ci95"][1]
        g.check(ok, f"{name}.{k} has value inside its ci95")
    g.check(isinstance(m.get("n_test"), int) and m["n_test"] > 0, f"{name}.n_test is a positive int")


def matches(token: str, pct: bool) -> bool:
    val = float(token)
    decimals = len(token.split(".")[1]) if "." in token else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    cands = [val / 100, val] if pct else [val]
    for c in cands:
        d = decimals + (2 if pct and c == val / 100 else 0)
        t = 0.5 * 10 ** (-d) + 1e-9 if pct and c == val / 100 else tol
        if any(abs(leaf - c) <= t for leaf in leaves):
            return True
    return False


text = report.read_text()
checked = optouts = 0
num_re = re.compile(r"(?<![\w.\-/#])(\d+\.\d+)(%?)|(?<![\w.])(\d{1,3}(?:\.\d+)?)(%)|\bn\s*=\s*(\d+)")
for ln, line in enumerate(text.splitlines(), 1):
    if "not-a-result:" in line:
        optouts += 1
        print(f"  note opt-out line {ln}: {line.strip()[:100]}")
        continue
    if line.strip().startswith("```") or "http" in line and not "|" in line:
        continue
    for m in num_re.finditer(line):
        if m.group(1):
            tok, pct = m.group(1), bool(m.group(2))
        elif m.group(3):
            tok, pct = m.group(3), True
        else:
            tok, pct = m.group(5), False
        checked += 1
        g.check(matches(tok, pct), f"line {ln}: {tok}{'%' if pct else ''} found in results/*.json")

g.check(checked >= 10, f"report contains result numbers ({checked} checked)")
g.check(optouts <= 5, f"opt-outs are few ({optouts})")
g.done()
