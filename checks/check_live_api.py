#!/usr/bin/env python3
"""A3: the demo's HTTP API honours the contract and the models are real (not constant).

Usage: check_live_api.py BASE_URL [--image PATH]
  --image: an extra local image uploaded as both sperm and oocyte (exercises the upload path).
"""
import base64
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import DISCLAIMER, LIMITATION, Gate, contains, fetch, fetch_json  # noqa: E402

argv = sys.argv[1:]
if not argv:
    print("usage: check_live_api.py BASE_URL [--image PATH]")
    sys.exit(2)
base = argv[0].rstrip("/")
img = Path(argv[argv.index("--image") + 1]) if "--image" in argv else None
g = Gate("live-api")


def multipart(fields, files):
    b = uuid.uuid4().hex
    out = []
    for k, v in fields:
        out += [f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()]
    for k, name, data, ctype in files:
        out += [f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n".encode(), data, b"\r\n"]
    out.append(f"--{b}--\r\n".encode())
    return b"".join(out), {"Content-Type": f"multipart/form-data; boundary={b}"}


def score(fields=(), files=()):
    body, hdr = multipart(fields, files)
    st, raw, _ = fetch(f"{base}/api/score", data=body, headers=hdr, timeout=120)
    try:
        return st, json.loads(raw.decode() or "null")
    except ValueError:
        return st, None


try:
    st, body, _ = fetch(base + "/")
except Exception as e:  # connection failure must be a failure, never a pass
    g.check(False, f"GET / reachable: {e}")
    g.done()
html = body.decode(errors="replace")
g.check(st == 200, f"GET / → {st}")
g.check(contains(html, DISCLAIMER) and contains(html, LIMITATION), "GET / shows disclaimer + limitation")

st, h = fetch_json(base + "/healthz")
g.check(st == 200 and isinstance(h, dict) and h.get("status") == "ok", f"/healthz ok ({st})")
g.check(isinstance(h, dict) and {"sperm", "oocyte"} <= set(h.get("models", {})), "/healthz lists both models")

st, s = fetch_json(base + "/api/samples")
ok = st == 200 and isinstance(s, dict) and len(s.get("sperm", [])) >= 3 and len(s.get("oocyte", [])) >= 3
g.check(ok, f"/api/samples has ≥3 sperm and ≥3 oocyte ({st})")
if not ok:
    g.done()
for kind in ("sperm", "oocyte"):
    u = s[kind][0]["url"]
    st, raw, hd = fetch(u if u.startswith("http") else base + "/" + u.lstrip("/"))
    g.check(st == 200 and len(raw) > 500, f"{kind} sample image served ({st}, {len(raw)} bytes)")

ids = [x["id"] for x in s["sperm"][:3]] + [x["id"] for x in s["oocyte"][:3]]
st, r = score(fields=[("sample_ids", json.dumps(ids))])
g.check(st == 200 and isinstance(r, dict), f"POST /api/score with 3+3 samples → {st}")
if not isinstance(r, dict):
    g.done()
pairs, gametes = r.get("pairs", []), r.get("gametes", [])
g.check(len(gametes) == 6, f"6 gametes scored ({len(gametes)})")
g.check(len(pairs) == 9, f"every sperm×oocyte pair returned (9 expected, got {len(pairs)})")
scores = [p.get("score") for p in pairs]
g.check(all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in scores), "pair scores in [0,1]")
g.check(scores == sorted(scores, reverse=True), "pairs sorted by score desc")
g.check([p.get("rank") for p in pairs] == list(range(1, len(pairs) + 1)), "ranks are 1..N")
g.check(all(p.get("explanation", {}).get("text") and p["explanation"].get("method") for p in pairs),
        "every pair has an explanation text + method")
sal_ok = True
for gm in gametes:
    sp = gm.get("saliency_png", "")
    try:
        raw = base64.b64decode(sp.split(",", 1)[1])
        sal_ok &= sp.startswith("data:image/png;base64,") and raw[:8] == b"\x89PNG\r\n\x1a\n"
    except Exception:
        sal_ok = False
g.check(sal_ok, "every gamete has a decodable PNG saliency map")
g.check(all(0 <= gm.get("quality", -1) <= 1 and gm.get("class_probs") for gm in gametes), "gamete quality + class_probs present")
q = {round(gm["quality"], 4) for gm in gametes if isinstance(gm.get("quality"), (int, float))}
g.check(len(q) >= 3, f"model outputs vary across images ({len(q)} distinct qualities) — not a constant stub")
g.check(contains(r.get("limitation", ""), LIMITATION) and r.get("disclaimer") == DISCLAIMER, "response carries limitation + disclaimer")

st2, r2 = score(fields=[("sample_ids", json.dumps(ids))])
g.check(isinstance(r2, dict) and [p["score"] for p in r2.get("pairs", [])] == scores, "scoring is deterministic")

st, r = score(files=[("sperm", "bad.png", b"not an image at all", "image/png"),
                     ("oocyte", "bad.png", b"garbage", "image/png")])
g.check(400 <= st < 500, f"corrupt upload → 4xx, not 500 ({st})")

if img:
    data = img.read_bytes()
    st, r = score(files=[("sperm", img.name, data, "image/png"), ("oocyte", img.name, data, "image/png")],
                  fields=[("sample_ids", json.dumps([s["oocyte"][0]["id"]]))])
    g.check(st == 200 and isinstance(r, dict) and len(r.get("pairs", [])) == 2, f"upload path scores uploaded file ({st})")
g.done()
