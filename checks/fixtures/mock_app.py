#!/usr/bin/env python3
"""Contract-shaped mock of the demo app, used only to prove the gates pass/fail.

Usage: mock_app.py PORT good|bad
`bad` serves a constant-score stub: no disclaimer, unsorted pairs, 500 on corrupt upload,
no explanations, overflowing layout.
"""
import base64
import json
import sys
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from _common import DISCLAIMER, LIMITATION  # noqa: E402  (sibling import of the fleet helper)

PORT, MODE = int(sys.argv[1]), sys.argv[2]
GOOD = MODE == "good"


def png(seed):
    raw = b"".join(b"\x00" + bytes([(seed * 40 + x * 7 + y) % 256 for x in range(64)]) for y in range(64))
    def chunk(t, d):
        return len(d).to_bytes(4, "big") + t + d + zlib.crc32(t + d).to_bytes(4, "big")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", (64).to_bytes(4, "big") * 2 + b"\x08\x00\x00\x00\x00")
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


PNG = {i: png(i) for i in range(8)}
SAMPLES = {"sperm": [{"id": f"s{i}", "url": f"/samples/{i}.png", "label": "normal"} for i in range(3)],
           "oocyte": [{"id": f"o{i}", "url": f"/samples/{i + 3}.png", "label": "good"} for i in range(3)]}
PAGE = f"""<!doctype html><html><head><style>body{{background:#0a0506;color:#f6ecec;margin:0}}
.wide{{width:{'100%' if GOOD else '2000px'}}}</style></head><body><div class="wide">
<p data-testid="disclaimer">{DISCLAIMER if GOOD else 'Demo'}</p>
<p data-testid="limitation">{LIMITATION if GOOD else 'AI pair scores'}</p>
<input type="file" data-testid="upload-sperm" multiple><input type="file" data-testid="upload-oocyte" multiple>
<button data-testid="use-samples" onclick="window.useS=1">Use samples</button>
<button data-testid="score" onclick="run()">Score</button><div id="out"></div></div>
<script>
async function run(){{const fd=new FormData();
 const s=document.querySelector('[data-testid=upload-sperm]').files, o=document.querySelector('[data-testid=upload-oocyte]').files;
 for(const f of s)fd.append('sperm',f); for(const f of o)fd.append('oocyte',f);
 if(window.useS||(!s.length&&!o.length))fd.append('sample_ids',JSON.stringify(['s0','s1','s2','o0','o1','o2']));
 const r=await (await fetch('/api/score',{{method:'POST',body:fd}})).json();
 document.getElementById('out').innerHTML=r.gametes.map(g=>`<img data-testid="saliency" src="${{g.saliency_png}}">`).join('')+
 r.pairs.map(p=>`<div data-testid="pair-row">#${{p.rank}} ${{p.score}}<span data-testid="pair-explanation">${{p.explanation.text||''}}</span></div>`).join('');}}
</script></body></html>"""


def parse_multipart(body, ctype):
    b = ctype.split("boundary=")[1].encode()
    fields, files = {}, []
    for part in body.split(b"--" + b)[1:-1]:
        head, _, data = part.strip(b"\r\n").partition(b"\r\n\r\n")
        name = head.split(b'name="')[1].split(b'"')[0].decode()
        if b"filename=" in head:
            files.append((name, data))
        else:
            fields[name] = data.decode()
    return fields, files


class H(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # silence request logging
        pass

    def send(self, code, body, ctype="application/json"):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            return self.send(200, PAGE.encode(), "text/html")
        if self.path == "/healthz":
            return self.send(200, {"status": "ok", "models": {"sperm": "v1", "oocyte": "v1"}})
        if self.path == "/api/samples":
            return self.send(200, SAMPLES)
        if self.path.startswith("/samples/"):
            return self.send(200, PNG[int(self.path.split("/")[-1][0])] * 20, "image/png")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        fields, files = parse_multipart(self.rfile.read(int(self.headers["Content-Length"])), self.headers["Content-Type"])
        gam = []
        for i in json.loads(fields.get("sample_ids", "[]")):
            gam.append((i, "sperm" if i[0] == "s" else "oocyte", int(i[1:]) + (0 if i[0] == "s" else 3)))
        for n, (kind, data) in enumerate(files):
            if not data.startswith(b"\x89PNG"):
                return self.send(415 if GOOD else 500, {"error": "not an image"})
            gam.append((f"u{n}", kind, len(data) % 7))
        gametes = [{"id": i, "kind": k, "name": i, "quality": round(0.2 + 0.1 * s, 3) if GOOD else 0.5,
                    "class_probs": {"good": 0.5}, "features": {},
                    "saliency_png": "data:image/png;base64," + base64.b64encode(PNG[s % 8]).decode()} for i, k, s in gam]
        q = {g["id"]: g["quality"] for g in gametes}
        pairs = [{"sperm_id": a["id"], "oocyte_id": b["id"], "score": round((q[a["id"]] * q[b["id"]]) ** 0.5, 4),
                  "explanation": {"method": "geometric mean", "sperm_quality": q[a["id"]], "oocyte_quality": q[b["id"]],
                                  "text": "Geometric mean of the two per-gamete quality probabilities." if GOOD else ""}}
                 for a in gametes if a["kind"] == "sperm" for b in gametes if b["kind"] == "oocyte"]
        if GOOD:
            pairs.sort(key=lambda p: -p["score"])
        for r, p in enumerate(pairs, 1):
            p["rank"] = r
        self.send(200, {"gametes": gametes, "pairs": pairs, "limitation": LIMITATION if GOOD else "",
                        "disclaimer": DISCLAIMER if GOOD else "", "model_version": "mock"})


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
