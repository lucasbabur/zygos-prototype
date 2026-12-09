#!/usr/bin/env python3
"""Readiness gate for the app unit: boot it locally, run the API contract and browser journey.

Usage: check_app_local.py [repo_root] [--no-browser]
Starts `app/run_local.sh <port>` (contract: serves the app on that port against whatever bundle
ZYGOS_BUNDLE_DIR or the script picks), waits up to 120 s for /healthz, runs check_live_api.py and
e2e_journey.py (screenshots to app/.shots/), then stops the server. Any boot failure is a failure.
"""
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import Gate, fetch  # noqa: E402  (sibling import of the fleet helper)

args = [a for a in sys.argv[1:] if not a.startswith("--")]
root = Path(args[0] if args else ".").resolve()
here = Path(__file__).parent.resolve()
g = Gate("app-local")
script = root / "app/run_local.sh"
if not g.check(script.is_file(), "app/run_local.sh exists"):
    g.done()
s = socket.socket()
s.bind(("127.0.0.1", 0))
port = s.getsockname()[1]
s.close()
base = f"http://127.0.0.1:{port}"
log = open(root / "app/.run_local.log", "w")
proc = subprocess.Popen(["bash", str(script), str(port)], cwd=root, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
try:
    up = False
    for _ in range(120):
        try:
            if fetch(base + "/healthz", timeout=2)[0] == 200:
                up = True
                break
        except Exception:
            pass
        if proc.poll() is not None:
            break
        time.sleep(1)
    if not g.check(up, f"server healthy on {base} (log: app/.run_local.log)"):
        g.done()
    r = subprocess.run([sys.executable, str(here / "check_live_api.py"), base], capture_output=True, text=True)
    print(r.stdout[-3000:])
    g.check(r.returncode == 0, "check_live_api.py against local app")
    if "--no-browser" not in sys.argv:
        r = subprocess.run([sys.executable, str(here / "e2e_journey.py"), base, str(root / "app/.shots")], capture_output=True, text=True)
        print(r.stdout[-3000:])
        g.check(r.returncode == 0, "e2e_journey.py against local app (screenshots in app/.shots/)")
finally:
    import os
    import signal
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
g.done()
