#!/usr/bin/env python3
"""Wayback helpers: rate-limited CDX queries + snapshot fetch with disk cache."""
import json, os, re, subprocess, time, urllib.parse

SP = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(SP, "cache")
os.makedirs(CACHE, exist_ok=True)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
_last = [0.0]

def _throttle(sec=1.4):
    dt = time.time() - _last[0]
    if dt < sec:
        time.sleep(sec - dt)
    _last[0] = time.time()

def fetch(url, cache_key=None, timeout=60, retries=3):
    key = cache_key or re.sub(r'[^A-Za-z0-9_.-]', '_', url)[-180:]
    path = os.path.join(CACHE, key)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return open(path, "rb").read()
    for i in range(retries):
        _throttle()
        r = subprocess.run(["curl", "-s", "-L", "--max-time", str(timeout), "-A", UA,
                            "-w", "\n%{http_code}", url], capture_output=True)
        out = r.stdout
        nl = out.rfind(b"\n")
        body, code = out[:nl], out[nl+1:].decode().strip()
        if code == "200" and body:
            open(path, "wb").write(body)
            return body
        if code in ("429", "503", "502", "504", "000"):
            time.sleep(6 * (i + 1))
            continue
        break
    return None

def cdx(url, filters=("statuscode:200",), **kw):
    """CDX query -> list of rows [urlkey, timestamp, original, mimetype, statuscode, digest, length]."""
    params = {"url": url, "output": "json", "limit": "3000"}
    params.update({k: str(v) for k, v in kw.items()})
    pairs = list(params.items()) + [("filter", f) for f in filters]
    q = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(pairs)
    body = fetch(q, cache_key="cdx_" + re.sub(r'[^A-Za-z0-9]', '_', urllib.parse.urlencode(params))[:160])
    if not body:
        return []
    try:
        rows = json.loads(body)
        return rows[1:] if rows else []
    except Exception:
        return []

def snap(ts, original):
    """Fetch an archived page (id_ = raw, no wayback chrome)."""
    url = f"https://web.archive.org/web/{ts}id_/{original}"
    return fetch(url, cache_key=f"snap_{ts}_" + re.sub(r'[^A-Za-z0-9]', '_', original)[-120:])
