#!/usr/bin/env python3
"""Phase D: merge ages.json into data/branches.js (+ audit CSV + report)."""
import csv, json, os

SP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SP))

ages = json.load(open(f"{SP}/ages.json"))
raw = open(f"{ROOT}/data/branches.js", encoding="utf-8").read()
head, arr = raw[:raw.index("window.BRANCHES")], raw[raw.index("[")-0:]
B = json.loads(raw[raw.index("["):].rstrip().rstrip(";"))
assert len(B) == 316

for b in B:
    a = ages.get(str(b["id"]))
    if not a: continue
    b["est"] = {"omin": a["opened_min"], "omax": a["opened_max"], "conf": a["conf"]}

hdr = ("// Validated retail branches — official bank locators."
       "\n// Riyad/Rajhi/SNB fetched 2026-07-11; Alinma/SAB/BSF fetched 2026-07-22."
       "\n// est = estimated opening window {omin, omax, conf} from Wayback-archived"
       "\n// official branch lists + press anchors (2026-07-23); see data_pipeline/age/.\n")
open(f"{ROOT}/data/branches.js", "w", encoding="utf-8").write(
    hdr + "window.BRANCHES = " + json.dumps(B, ensure_ascii=False, separators=(",", ":")) + ";\n")
print("branches.js updated with est fields")

with open(f"{SP}/age_audit.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["id", "bank", "name", "name_ar", "conf", "opened_min", "opened_max", "evidence"])
    for b in B:
        a = ages.get(str(b["id"]), {})
        w.writerow([b["id"], b["bank"], b["name"], b.get("name_ar", ""), a.get("conf"),
                    a.get("opened_min"), a.get("opened_max"), " | ".join(a.get("evidence", []))[:400]])
print("age_audit.csv written")

from collections import Counter
cnt = Counter((b["bank"], b["est"]["conf"]) for b in B if "est" in b)
lines = ["", "═" * 70, "2026-07-23 — BRANCH AGE ESTIMATION (Wayback archival pipeline)", "═" * 70,
         "Sources: riyadbank findus.jsp code crawls 2003–05 + AboutUs list 2009–10;",
         "alrajhibank brancheslist.asp 2001–03 + press anchors 2013; SNB: no NCB-era",
         "archive (disclosed), ex-Samba tag => pre-2021-04; alinma wps addMarker",
         "rosters 2022–23 (1 complete) + founding floor 2009-06; alfransi ourbranches",
         "2010–16 + locator listings 2019–21 + press 2010; SABB AR-2001 branches PDF +",
         "Alawwal central-region lists 2001–02 + SHB/SABB press anchors 2011–19.",
         "Matching: codes (riyad), coordinates ≤180 m (alinma), normalized-Arabic stems",
         "via district lexicon (rajhi/riyad/bsf-ar), EN token+consonant-skeleton (sab/bsf-en).",
         "conf counts: " + ", ".join(f"{b}/{c}: {n}" for (b, c), n in sorted(cnt.items()))]
open(f"{SP}/../data_report.txt", "a", encoding="utf-8").write("\n".join(lines) + "\n")
print("data_report.txt appended")
