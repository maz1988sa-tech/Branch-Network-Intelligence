#!/usr/bin/env python3
"""Phase A: discover archived branch-list URL families for each bank."""
import json, re, sys
from collections import Counter
from wb import cdx

TARGETS = {
    "riyad":   [("riyadbank.com", "branch"), ("riyadbank.com", "locat")],
    "rajhi":   [("alrajhibank.com.sa", "branch"), ("alrajhibank.com.sa", "locat"), ("alrajhibank.com.sa", "network")],
    "snb":     [("alahli.com", "branch"), ("alahli.com", "locat")],
    "samba":   [("samba.com", "branch"), ("samba.com", "locat")],
    "alinma":  [("alinma.com", "branch"), ("alinma.com", "locat"), ("alinma.com", "BranchAndATM")],
    "sab":     [("sab.com", "BranchLocator"), ("sab.com", "branch")],
    "sabb":    [("sabb.com", "branch"), ("sabb.com", "locat")],
    "alawwal": [("alawwal.com", "branch"), ("shb.com.sa", "branch")],
    "bsf":     [("alfransi.com.sa", "branch"), ("alfransi.com.sa", "locat"), ("bsf.sa", "locator")],
}

out = {}
for bank, specs in TARGETS.items():
    seen = {}
    for domain, kw in specs:
        rows = cdx(domain, matchType="domain", collapse="urlkey",
                   filters=("statuscode:200", f"urlkey:.*{kw.lower()}.*"))
        for r in rows:
            urlkey, ts, orig = r[0], r[1], r[2]
            mime = r[3] if len(r) > 3 else ""
            if re.search(r'\.(png|jpe?g|gif|css|js|svg|ico|woff2?)($|\?)', orig, re.I):
                continue
            key = re.sub(r':80/', '/', orig.lower())
            if key not in seen:
                seen[key] = {"url": orig, "first": ts, "mime": mime}
    out[bank] = seen
    print(f"[{bank}] {len(seen)} candidate URLs")
    for k, v in sorted(seen.items(), key=lambda x: x[1]["first"])[:40]:
        print("   ", v["first"][:8], v["url"][:150])

json.dump(out, open("candidates.json", "w"), indent=1)
print("saved candidates.json")
