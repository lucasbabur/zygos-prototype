#!/usr/bin/env python3
"""Prove every fleet gate can fail: known-good → exit 0, known-bad → non-zero, missing input → non-zero.

Usage: python3 checks/selftest.py [--no-browser]
"""
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from _common import DISCLAIMER, LIMITATION  # noqa: E402  (sibling import of the fleet helper)

results = []


def run(name, args, expect_ok):
    r = subprocess.run([sys.executable, str(HERE / args[0]), *args[1:]], capture_output=True, text=True, timeout=600)
    good = (r.returncode == 0) == expect_ok
    results.append(good)
    print(f"{'PASS' if good else 'BROKEN'}  {name}: exit {r.returncode} (expected {'0' if expect_ok else 'non-zero'})")
    if not good:
        print("    " + "\n    ".join((r.stdout + r.stderr).strip().splitlines()[-15:]))


def git_repo(d):
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)


def make_repo(d: Path, good: bool):
    (d / "results").mkdir(parents=True)
    (d / "reports").mkdir()
    (d / "data").mkdir()
    (d / "app/static").mkdir(parents=True)
    (d / "evidence").mkdir()
    m = {"models": {k: {"dataset": "x", "n_test": 54, "classes": ["a", "b"],
                        "accuracy": {"value": 0.8519, "ci95": [0.7407, 0.9444]},
                        "macro_f1": {"value": 0.8312, "ci95": [0.71, 0.93]},
                        "auc": {"value": 0.9123, "ci95": [0.84, 0.97]}} for k in ("sperm", "oocyte")},
         "seed": 0}
    (d / "results/metrics.json").write_text(json.dumps(m))
    (d / "results/simulation.json").write_text(json.dumps({"top1_good_rate": {"ranked": 0.62, "random": 0.41},
                                                           "relative_uplift": 0.512, "n_trials": 1000}))
    rows = "\n".join(f"| {k} | 0.852 [0.741, 0.944] | 0.831 | 0.912 | n=54 |" for k in ("sperm", "oocyte"))
    fake = "| bonus | 0.977 |" if not good else ""
    (d / "reports/RESULTS.md").write_text(
        f"# Results\nHuSHeM https://data.example/hushem and Blasto https://data.example/blasto\n\n{LIMITATION if good else 'Pairs are scored.'}\n\n"
        f"| model | acc | f1 | auc | n |\n|---|---|---|---|---|\n{rows}\n{fake}\n\nSimulation: ranked 62% vs random 41% (uplift 51.2%), 0.62 vs 0.41.\n")
    ds = [{"id": "hushem", "name": "HuSHeM", "used_for": "sperm", "url": "https://data.example/hushem",
           "license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/", "citation": "Shaker 2017"},
          {"id": "blasto", "name": "Blasto", "used_for": "oocyte", "url": "https://data.example/blasto",
           "license": "CC BY 4.0" if good else "unknown", "license_url": "https://creativecommons.org/licenses/by/4.0/",
           "citation": "Kromp 2023"}]
    (d / "data/datasets.json").write_text(json.dumps(ds))
    (d / "README.md").write_text(f"# Zygos\nHuSHeM https://data.example/hushem Blasto https://data.example/blasto\n"
                                 f"{'uv run zygos all' if good else 'python train.py'}\n{LIMITATION}\n**{DISCLAIMER}**\n")
    (d / ".gitignore").write_text("data/raw/\nartifacts/\n")
    css = ("body{background:#0a0506;color:#f6ecec}.a{color:#ff2a3d;border-color:#9b0f1f;fill:#ff6b5a}"
           "@import 'Fraunces Inter Tight JetBrains Mono';" if good else "body{background:#ffffff;color:#111111}")
    (d / "app/static/index.html").write_text(f"<html><style>{css}</style><p>{DISCLAIMER}</p><p>{LIMITATION if good else ''}</p></html>")
    (d / "src.py").write_text("x = 1  # noqa\n" if not good else "x = 1  # noqa: E501 — long generated literal\n")
    if not good:
        (d / "artifacts").mkdir()
        (d / "artifacts/model.onnx").write_bytes(b"\0" * 100)
    import struct, zlib
    def png(w):
        def ch(t, x):
            return len(x).to_bytes(4, "big") + t + x + zlib.crc32(t + x).to_bytes(4, "big")
        return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, 10, 8, 0, 0, 0, 0)) + ch(b"IDAT", zlib.compress(b"\0" * (w + 1) * 10)) + ch(b"IEND", b"")
    (d / "evidence/journey-1440.png").write_bytes(png(1440))
    if good:
        (d / "evidence/journey-375.png").write_bytes(png(375))
        (d / "evidence/landing-1440.png").write_bytes(png(1440))
    (d / "evidence/REPORT.md").write_text(
        "# Report\nRepo https://github.com/lucasbabur/zygos-prototype Demo https://demo.example rev abc1234\n"
        + ("A1 A2 A3 A4 A5\nML reviewer: PASS\nQA reviewer: PASS\n[shot](journey-1440.png)\n" if good else "A1 A2 TODO\n[shot](missing.png)\n"))
    (d / "app/run_local.sh").write_text(
        f'exec python3 {HERE / "fixtures/mock_app.py"} "$1" good\n' if good else 'echo boom; exit 1\n')
    git_repo(d)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


with tempfile.TemporaryDirectory(prefix="zygos-selftest-") as tmp:
    tmp = Path(tmp)
    good, bad, empty = tmp / "good", tmp / "bad", tmp / "empty"
    make_repo(good, True)
    make_repo(bad, False)
    empty.mkdir()
    git_repo(empty)
    for script, extra in (("check_report_numbers.py", []), ("check_datasets.py", ["--offline"]),
                          ("check_limitation.py", []), ("check_brand.py", []),
                          ("check_repo_hygiene.py", []), ("check_evidence.py", [])):
        run(f"{script} good", [script, str(good), *extra], True)
        run(f"{script} bad", [script, str(bad), *extra], False)
        run(f"{script} missing", [script, str(empty), *extra], False)

    run("check_app_local.py good", ["check_app_local.py", str(good), "--no-browser"], True)
    run("check_app_local.py bad", ["check_app_local.py", str(bad), "--no-browser"], False)
    run("check_app_local.py missing", ["check_app_local.py", str(empty), "--no-browser"], False)

    procs = {}
    try:
        for mode in ("good", "bad"):
            port = free_port()
            procs[mode] = (subprocess.Popen([sys.executable, str(HERE / "fixtures/mock_app.py"), str(port), mode]), port)
        time.sleep(1.5)
        gp, bp = procs["good"][1], procs["bad"][1]
        run("check_live_api good", ["check_live_api.py", f"http://127.0.0.1:{gp}"], True)
        run("check_live_api bad", ["check_live_api.py", f"http://127.0.0.1:{bp}"], False)
        run("check_live_api unreachable", ["check_live_api.py", f"http://127.0.0.1:{free_port()}"], False)
        run("check_limitation --live bad", ["check_limitation.py", str(good), "--live", f"http://127.0.0.1:{bp}"], False)
        site = tmp / "site"
        site.mkdir()
        (site / "good.html").write_text(f'<a class="btn" href="http://127.0.0.1:{gp}">Try the prototype <span>→</span></a>')
        (site / "bad.html").write_text(f'<a href="http://127.0.0.1:{bp}">Try the prototype</a>')
        sp = free_port()
        procs["site"] = (subprocess.Popen([sys.executable, "-m", "http.server", str(sp), "-d", str(site), "-b", "127.0.0.1"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), sp)
        time.sleep(1)
        run("check_landing good", ["check_landing.py", f"http://127.0.0.1:{sp}/good.html", f"http://127.0.0.1:{gp}"], True)
        run("check_landing wrong-target", ["check_landing.py", f"http://127.0.0.1:{sp}/bad.html", f"http://127.0.0.1:{gp}"], False)
        if "--no-browser" not in sys.argv:
            run("e2e_journey good", ["e2e_journey.py", f"http://127.0.0.1:{gp}", str(tmp / "shots-good")], True)
            run("e2e_journey bad", ["e2e_journey.py", f"http://127.0.0.1:{bp}", str(tmp / "shots-bad")], False)
        run("check_landing unreachable", ["check_landing.py", f"http://127.0.0.1:{free_port()}", f"http://127.0.0.1:{gp}"], False)
        run("check_landing no-button", ["check_landing.py", f"http://127.0.0.1:{gp}", f"http://127.0.0.1:{gp}"], False)
    finally:
        for p, _ in procs.values():
            p.terminate()

ok = all(results)
print(f"\nselftest: {'ALL GATES PROVEN' if ok else 'SOME GATES BROKEN'} ({sum(results)}/{len(results)})")
sys.exit(0 if ok else 1)
