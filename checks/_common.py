"""Shared constants and helpers for the zygos-t3 fleet gates (stdlib only)."""
import json
import re
import sys
import urllib.error
import urllib.request

LIMITATION = ("No public dataset has labelled sperm–oocyte pair outcomes, so the pair "
              "compatibility score is a documented combination of per-gamete quality models, "
              "not a model trained on real pair outcomes.")
DISCLAIMER = "Research prototype, not for clinical use."
UA = {"User-Agent": "fleet-check/1.0"}


def norm(text: str) -> str:
    """Collapse whitespace, unify dashes, strip HTML tags and entities for phrase matching."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = (text.replace("&ndash;", "–").replace("&#8211;", "–").replace("&nbsp;", " ")
            .replace("&amp;", "&").replace("&#39;", "'"))
    text = text.replace("‑", "-").replace("—", "–")
    text = re.sub(r"sperm\s*[-–]\s*oocyte", "sperm–oocyte", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def contains(text: str, phrase: str) -> bool:
    return norm(phrase) in norm(text)


def fetch(url: str, timeout: int = 60, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers or {})


def fetch_json(url: str, **kw):
    status, body, _ = fetch(url, **kw)
    return status, json.loads(body.decode() or "null")


class Gate:
    def __init__(self, name):
        self.name, self.fails, self.passes = name, [], 0

    def check(self, ok: bool, msg: str):
        if ok:
            self.passes += 1
            print(f"  ok   {msg}")
        else:
            self.fails.append(msg)
            print(f"  FAIL {msg}")
        return ok

    def done(self):
        if self.passes == 0 and not self.fails:
            self.fails.append("no assertions ran")
        verdict = "PASS" if not self.fails else "FAIL"
        print(f"{self.name}: {verdict} ({self.passes} ok, {len(self.fails)} failed)")
        sys.exit(0 if not self.fails else 1)
