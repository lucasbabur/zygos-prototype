#!/usr/bin/env python3
"""A3: real browser journey with agent-browser at 1440px and 375px.

Usage: e2e_journey.py URL OUT_DIR [--upload SPERM_IMG OOCYTE_IMG]
Per viewport: open → disclaimer + limitation visible → click use-samples → click score →
pair-row ≥ 1 with pair-explanation + saliency images loaded → no horizontal overflow →
screenshot OUT_DIR/journey-<w>.png (full page) and journey-<w>-results.png.
With --upload, also uploads one image per kind via the file inputs and re-scores (1440 only).
Exit non-zero on any failed step, missing tool, or browser error.
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate  # noqa: E402  (sibling import of the fleet helper)

argv = sys.argv[1:]
if len(argv) < 2:
    print("usage: e2e_journey.py URL OUT_DIR [--upload SPERM OOCYTE]")
    sys.exit(2)
url, out = argv[0], Path(argv[1]).resolve()
up = argv[argv.index("--upload") + 1: argv.index("--upload") + 3] if "--upload" in argv else None
out.mkdir(parents=True, exist_ok=True)
g = Gate("e2e-journey")
if not g.check(shutil.which("agent-browser") is not None, "agent-browser installed"):
    g.done()
SESSION = f"zygos-e2e-{int(time.time())}"


def ab(*args, timeout=90):
    r = subprocess.run(["agent-browser", "--session", SESSION, *args], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def js(expr):
    rc, o = ab("eval", f"JSON.stringify({expr})")
    try:
        v = json.loads(o.splitlines()[-1])
        return json.loads(v) if isinstance(v, str) else v
    except Exception:
        return None


def wait_for(expr, secs=90):
    t = time.time()
    while time.time() - t < secs:
        if js(expr):
            return True
        time.sleep(1.5)
    return False


TID = "document.querySelector('[data-testid=\"{}\"]')"
VIS = "(e=>!!e&&e.getBoundingClientRect().height>0&&getComputedStyle(e).visibility!=='hidden')(" + TID + ")"
try:
    for w, h in ((1440, 900), (375, 812)):
        print(f"-- viewport {w}x{h}")
        ab("set", "viewport", str(w), str(h))
        rc, o = ab("open", url, timeout=120)
        g.check(rc == 0, f"[{w}] open {url}")
        g.check(wait_for(VIS.format("use-samples"), 60), f"[{w}] use-samples button visible")
        for t in ("disclaimer", "limitation"):
            g.check(bool(js(VIS.format(t))), f"[{w}] {t} visible")
        rc, o = ab("click", '[data-testid="use-samples"]')
        g.check(rc == 0, f"[{w}] click use-samples")
        time.sleep(1)
        rc, o = ab("click", '[data-testid="score"]')
        g.check(rc == 0, f"[{w}] click score")
        g.check(wait_for("document.querySelectorAll('[data-testid=\"pair-row\"]').length>0", 120), f"[{w}] ranked pairs rendered")
        n = js("document.querySelectorAll('[data-testid=\"pair-row\"]').length")
        g.check(isinstance(n, int) and n >= 4, f"[{w}] ≥4 pair rows ({n})")
        expl = js("[...document.querySelectorAll('[data-testid=\"pair-row\"]')].every(r=>(r.querySelector('[data-testid=\"pair-explanation\"]')||{}).textContent?.trim().length>20)")
        g.check(expl is True, f"[{w}] every pair row has an explanation")
        sal = js("[...document.querySelectorAll('img[data-testid=\"saliency\"]')].filter(i=>i.complete&&i.naturalWidth>0).length")
        g.check(isinstance(sal, int) and sal >= 2, f"[{w}] saliency maps loaded ({sal})")
        ov = js("document.documentElement.scrollWidth - window.innerWidth")
        g.check(isinstance(ov, (int, float)) and ov <= 1, f"[{w}] no horizontal overflow ({ov}px)")
        errs = js("(window.__zygosErrors||[]).length")
        g.check(errs in (0, None), f"[{w}] no captured page errors ({errs})")
        ab("scrollintoview", '[data-testid="pair-row"]')
        rc, _ = ab("screenshot", str(out / f"journey-{w}-results.png"))
        g.check(rc == 0 and (out / f"journey-{w}-results.png").is_file(), f"[{w}] results screenshot saved")
        rc, _ = ab("screenshot", "--full", str(out / f"journey-{w}.png"))
        g.check(rc == 0 and (out / f"journey-{w}.png").is_file(), f"[{w}] full-page screenshot saved")
    if up:
        ab("set", "viewport", "1440", "900")
        ab("open", url)
        wait_for(VIS.format("score"), 60)
        g.check(ab("upload", '[data-testid="upload-sperm"]', up[0])[0] == 0, "upload sperm image")
        g.check(ab("upload", '[data-testid="upload-oocyte"]', up[1])[0] == 0, "upload oocyte image")
        ab("click", '[data-testid="score"]')
        g.check(wait_for("document.querySelectorAll('[data-testid=\"pair-row\"]').length>=1", 120), "uploaded pair scored")
        ab("screenshot", str(out / "journey-upload-1440.png"))
except subprocess.TimeoutExpired as e:
    g.check(False, f"browser step timed out: {e}")
finally:
    ab("close")
g.done()
