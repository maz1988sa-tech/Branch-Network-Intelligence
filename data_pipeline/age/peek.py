#!/usr/bin/env python3
"""Fetch one snapshot per format family and probe for Riyadh branch markers."""
import json, re, sys
from wb import snap, cdx

C = json.load(open("candidates.json"))

def find(bank, substr):
    for k, v in C[bank].items():
        if substr.lower() in k:
            return v
    return None

PEEKS = [
    ("riyad",  "20030118", "http://www.riyadbank.com:80/atm-branch/list.htm"),
    ("riyad",  None, "jsp/branches/branches_en.html"),
    ("riyad",  None, "arabic/aboutus/branches.html"),
    ("riyad",  None, "/ar/branches-atms"),
    ("rajhi",  "20000916", "http://www.alrajhibank.com.sa:80/branches.asp"),
    ("rajhi",  None, "site_arb/brancheslist.asp"),
    ("rajhi",  None, "westernbranches.asp"),
    ("snb",    None, "branches/pages/branches.aspx"),
    ("snb",    None, "pages/branches_page.aspx"),
    ("samba",  "20001029", "http://www.samba.com:80/atm&branches/index.htm"),
    ("samba",  None, "ecity.asp"),
    ("samba",  None, "english/products_n_services/branches_atms.asp"),
    ("sabb",   None, "branch_locator.php?cmd=xml&arabic"),
    ("sabb",   None, "sabb-en/personal/services/sabb-branch-locator"),
    ("sabb",   None, "everyday-banking/ways-to-bank"),
    ("alawwal", None, "location/branches/centralregion.htm"),
    ("alawwal", None, "e_site/thebank/location_branches_central_region.htm"),
    ("alawwal", None, "en/branchlocator.aspx"),
    ("alawwal", None, "ar/branchlocator.html"),
    ("bsf",    None, "event=area&branchoratm=branch&cityid=1"),
    ("bsf",    None, "ar/section/ourbranches"),
    ("bsf",    None, "english/branch-atm-locator"),
]

MARKERS = re.compile(r'(سويدي|السويدي|Suwaidi|Swaidi|Olaya|العليا|عليا|Malaz|الملز|Batha|البطحاء|Takhas|التخصصي|Riyadh|الرياض)', re.I)

for bank, ts, sub in PEEKS:
    if ts:
        url, use_ts = sub, ts
    else:
        v = find(bank, sub)
        if not v:
            print(f"✗ {bank} {sub} — NOT FOUND in candidates"); continue
        url, use_ts = v["url"], v["first"]
    body = snap(use_ts, url)
    if not body:
        print(f"✗ {bank} {use_ts} {url[:90]} — fetch failed"); continue
    try:
        txt = body.decode("utf-8", "ignore")
    except Exception:
        txt = str(body[:200])
    hits = MARKERS.findall(txt)
    is_pdf = body[:4] == b"%PDF"
    print(f"✓ {bank} {use_ts} {len(body):>8}B {'PDF' if is_pdf else ''} hits={len(hits)} {url[:95]}")

# Alinma List page: earliest + latest capture (urls carry portal state)
al = [(v["first"], v["url"]) for k, v in C["alinma"].items() if "/branchandatmlocator/list/" in k]
al.sort()
for ts, url in (al[0], al[-1]):
    body = snap(ts, url)
    txt = (body or b"").decode("utf-8", "ignore")
    print(f"✓ alinma {ts} {len(body or b''):>8}B hits={len(MARKERS.findall(txt))} {url[:95]}")
