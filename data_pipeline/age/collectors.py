#!/usr/bin/env python3
"""Phase B: fetch + parse historical snapshots into per-bank observation files.

Each observation file  obs_<bank>.json:
  { "rosters": [ {ts, source, complete, kind, items:[{code?|name_ar?|name_en?|bid?}...]} ],
    "anchors": [ {name, date, note} ] }        # press-release openings etc.
"""
import html as H, json, re, sys
from collections import defaultdict
from wb import cdx, snap

OUT = {}

def dec_entities(s):
    return H.unescape(re.sub(r'\s+', ' ', s)).strip()

def save(bank, data):
    json.dump(data, open(f"obs_{bank}.json", "w"), ensure_ascii=False, indent=1)
    n = sum(len(r["items"]) for r in data["rosters"])
    print(f"[{bank}] rosters={len(data['rosters'])} items={n} anchors={len(data.get('anchors', []))}")

# ═══════════════════════════════════ RIYAD ═══════════════════════════════════
def collect_riyad():
    rosters = []
    # 1) findus.jsp?branch=CODE enumeration (2003–2005) — presence roster by code
    codes_by_year = defaultdict(set)
    for path in ("riyadbank.com/English/MainArea/FindUs/findus.jsp",
                 "riyadbank.com/Arabic/MainArea/FindUs/findus.jsp"):
        for r in cdx(path, matchType="prefix", filters=(), limit=6000):
            m = re.search(r'branch=(\d+)', r[2])
            if m:
                codes_by_year[r[1][:4]].add(m.group(1))
    for yr in sorted(codes_by_year):
        if int(yr) > 2006: continue
        codes = sorted(codes_by_year[yr])
        rosters.append({"ts": yr + "0701", "source": f"findus.jsp crawl {yr}", "complete": len(codes) > 120,
                        "kind": "code", "items": [{"code": c} for c in codes]})
    # 2) AboutUs/Branches.html Arabic (2009/2010) — name_ar + city rows
    for url in ("riyadbank.com/Arabic/AboutUs/Branches.html",
                "www.riyadbank.com/Arabic/AboutUs/Branches.html"):
        for r in cdx(url, collapse="timestamp:6"):
            body = snap(r[1], r[2])
            if not body or len(body) < 100000: continue
            t = body.decode("utf-8", "ignore")
            items = []
            for row in re.finditer(r'<tr[^>]*>\s*<td class="?txt"?[^>]*>(.*?)</td>\s*<td class="?txt"?[^>]*>(.*?)</td>\s*<td class="?txt"?[^>]*>(.*?)</td>', t, re.S):
                region, name, city = (dec_entities(re.sub(r'<[^>]+>', '', x)) for x in row.groups())
                if 'الرياض' in city:
                    items.append({"name_ar": name})
            if len(items) > 10:
                rosters.append({"ts": r[1][:8], "source": "AboutUs/Branches.html", "complete": True,
                                "kind": "name_ar", "items": items})
    seen, uniq = set(), []
    for r in rosters:
        key = (r["ts"], r["kind"], len(r["items"]))
        if key in seen: continue
        seen.add(key); uniq.append(r)
    save("riyad", {"rosters": uniq, "anchors": []})

# ═══════════════════════════════════ RAJHI ═══════════════════════════════════
def collect_rajhi():
    rosters = []
    # 1) BID enumeration from BranchesDetail crawls 2001–2003
    bids_by_year = defaultdict(set)
    for path in ("alrajhibank.com.sa/branchesDetail.asp", "alrajhibank.com.sa/BranchesDetail.asp",
                 "alrajhibank.com.sa/site_arb/branchesDetail.asp", "alrajhibank.com.sa/site_arb/BranchesDetail.asp"):
        for r in cdx(path, matchType="prefix", filters=(), limit=6000):
            m = re.search(r'[AB]ID=(\d+)', r[2])
            if m:
                bids_by_year[r[1][:4]].add(m.group(1))
    for yr in sorted(bids_by_year):
        rosters.append({"ts": yr + "0701", "source": f"BranchesDetail crawl {yr}", "complete": False,
                        "kind": "bid", "items": [{"bid": b} for b in sorted(bids_by_year[yr], key=int)]})
    # 2) brancheslist.asp full list (BID -> name_ar) — city column filter الرياض
    seen_digest = set()
    for r in cdx("alrajhibank.com.sa/site_arb/brancheslist.asp", collapse="timestamp:6", filters=()):
        if r[5] in seen_digest: continue
        seen_digest.add(r[5])
        body = snap(r[1], r[2])
        if not body or len(body) < 50000: continue
        t = body.decode("utf-8", "ignore")
        from collections import defaultdict as _dd
        occ = _dd(list)
        for m in re.finditer(r'BID=(\d+)"[^>]*>\s*<font[^>]*>(.*?)</font>', t, re.S):
            txt = dec_entities(re.sub(r'<br\s*/?>', ' ', m.group(2)))
            txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', txt)).strip()
            occ[m.group(1)].append(txt)
        items = [{"bid": bid, "name_ar": cells[1]}
                 for bid, cells in occ.items()
                 if len(cells) >= 2 and 'الرياض' in cells[0]]
        if len(items) > 5:
            rosters.append({"ts": r[1][:8], "source": "brancheslist.asp", "complete": True,
                            "kind": "bid+name", "items": items})
    anchors = [
        {"name_ar": "قرطبة", "date": "2013-07", "note": "alrajhi news: ceo-qurtubah-branch"},
        {"name_ar": "اليرموك", "date": "2013-07", "note": "alrajhi news: yarmouk-district-branch"},
        {"name_ar": "المونسية", "date": "2013-08", "note": "alrajhi news: almonsah-new-branch"},
    ]
    save("rajhi", {"rosters": rosters, "anchors": anchors})

# ═══════════════════════════════════ ALINMA ═══════════════════════════════════
def collect_alinma():
    rosters = []
    caps = cdx("alinma.com/wps/portal/alinmaNew/Alinma/MenuPages/BranchAndATMLocator/List",
               matchType="prefix", filters=("statuscode:200",), limit=4000)
    # CDX length col = compressed size; complete pages are ~500KB+ compressed
    big = []
    for r in caps:
        try: ln = int(r[6])
        except Exception: ln = 0
        if ln > 30000: big.append((r[1], r[2], ln))
    # one per quarter
    byq = {}
    for ts, u, ln in sorted(big):
        byq.setdefault(ts[:6], (ts, u))
    for _, (ts, u) in sorted(byq.items()):
        body = snap(ts, u)
        if not body: continue
        complete = len(body) > 3000000                        # complete pages ≈ 6 MB raw
        t = body.decode("utf-8", "ignore")
        items, seen = [], set()
        for m in re.finditer(r'atm_type == "(brn[a-z]*)"[^{]{0,120}\{\s*addMarker\([^,]+,[^,]+,"([\d.]+)","([\d.]+)","([^"]*)","([^"]*)"', t):
            typ, lat, lng, name, dist = m.groups()
            k = (lat[:8], lng[:8])
            if k in seen: continue
            seen.add(k)
            items.append({"lat": float(lat), "lng": float(lng), "name_en": dec_entities(name)})
        if len(items) > 50:
            rosters.append({"ts": ts[:8], "source": "wps List addMarker" + (" (full)" if complete else " (partial)"),
                            "complete": complete, "kind": "coords", "items": items})
    save("alinma", {"rosters": rosters, "anchors": []})

# ═══════════════════════════════════ BSF ═══════════════════════════════════
def collect_bsf():
    rosters = []
    seen_digest = set()
    for url in ("alfransi.com.sa/ar/section/ourbranches",):
        for r in cdx(url, collapse="timestamp:6", filters=("statuscode:200",)):
            if r[5] in seen_digest: continue
            seen_digest.add(r[5])
            body = snap(r[1], r[2])
            if not body or len(body) < 20000: continue
            t = body.decode("utf-8", "ignore")
            items = [{"opt_id": m.group(1), "name_ar": dec_entities(m.group(2))}
                     for m in re.finditer(r'<option value="(\d+)"[^>]*>([^<]*فرع[^<]*)</option>', t)]
            if len(items) > 10:
                rosters.append({"ts": r[1][:8], "source": "ourbranches select", "complete": True,
                                "kind": "name_ar", "items": items})
    # 2019–2021 locator with embedded listing items (EN titles)
    for url in ("alfransi.com.sa/english/branch-atm-locator",):
        for r in cdx(url, collapse="timestamp:6", filters=("statuscode:200",)):
            body = snap(r[1], r[2])
            if not body or len(body) < 50000: continue
            t = body.decode("utf-8", "ignore")
            items = [{"name_en": dec_entities(m.group(1))}
                     for m in re.finditer(r'class="listingItem Branch"[^>]*title="([^"]+)"', t)]
            if not items:  # alternative markup: anchors in listing
                items = [{"name_en": dec_entities(x)} for x in
                         re.findall(r'ZoomToLocation\(this\);return false;">([^<]{3,60})</a>', t)]
            uniq, seen = [], set()
            for it in items:
                k = it["name_en"].lower()
                if k not in seen: seen.add(k); uniq.append(it)
            if len(uniq) > 10:
                rosters.append({"ts": r[1][:8], "source": "branch-atm-locator", "complete": True,
                                "kind": "name_en", "items": uniq})
    anchors = [{"name_en": "Suwaidi", "date": "2010-07", "note": "BSF news: launches new Suwaidi branch (alfransi.com.sa)"}]
    save("bsf", {"rosters": rosters, "anchors": anchors})

# ═══════════════════════════════════ SABB (SAB heritage) ═══════════════════════
def collect_sabb():
    rosters = []
    pdfs = [
        ("2001", "20071219", "http://www.sabb.com/Attachments/Annual%20Reports/2001%20Annual%20Report/SABB-AnnualReport2001-Branches-En.pdf"),
        ("2002", "20061030", "http://www.sabb.com/Attachments/Annual%20Reports/2002%20Annual%20Report/SABB-AnnualReport2002-Branches-En.pdf"),
        ("2003", "20061030", "http://www.sabb.com/Attachments/Annual%20Reports/2003%20Annual%20Report/SABB-AnnualReport2003-Branches-En.pdf"),
        ("2004", "20061030", "http://www.sabb.com/Attachments/Annual%20Reports/2004%20Annual%20Report/SABB-AnnualReport2004-Branches-En.pdf"),
        ("2005", "20061030", "http://www.sabb.com/Attachments/Annual%20Reports/2005%20Annual%20Report/SABB-AnnualReport2005-Branches-En.pdf"),
        ("2004", "20071220", "http://www.premier.sabb.com/Attachments/Annual%20Reports/2004%20Annual%20Report/SABB-AnnualReport2004-Branches-En.pdf"),
        ("2005", "20071220", "http://www.premier.sabb.com/Attachments/Annual%20Reports/2005%20Annual%20Report/SABB-AnnualReport2005-Branches-En.pdf"),
    ]
    for year, ts, url in pdfs:
        body = snap(ts, url)
        if not body or body[:4] != b"%PDF": continue
        # try naive PDF text extraction: inflate streams, pull printable text
        import zlib
        text = ""
        for m in re.finditer(rb'stream\r?\n(.*?)endstream', body, re.S):
            raw = m.group(1)
            try:
                text += zlib.decompress(raw).decode("latin-1", "ignore")
            except Exception:
                text += raw.decode("latin-1", "ignore")
        # PDF text operators: (...) Tj — collect strings
        strs = re.findall(r'\(((?:[^()\\]|\\.)+)\)\s*T[jJ]', text)
        joined = " ".join(s.replace("\\(", "(").replace("\\)", ")") for s in strs)
        if "Riyadh" not in joined: continue
        seg = joined[joined.find("Riyadh"):]
        for stop in ("Jeddah", "Al-Khobar", "Alkhobar", "Dammam", "Makkah"):
            j = seg.find(stop, 8)
            if j > 0: seg = seg[:j]
        names = re.findall(r"([A-Z][A-Za-z'’& .-]{2,32}?)\s*:", seg)
        drop = re.compile(r'\btel\b|fax|p\.?o\.?\b|box|bldg|building|hours|telex|telegram|toll', re.I)
        items = []
        for n in names:
            if drop.search(n): continue
            n = re.sub(r'\b(street|road|centre|center)\b', ' ', n, flags=re.I)
            n = re.sub(r'^[PTW ]{1,4}(?=[A-Z])', '', n.strip())     # PDF layout noise prefixes
            n = re.sub(r'\s+', ' ', n).strip(' -&')
            if len(n) > 2:
                items.append({"name_en": n})
        if len(items) > 5:
            rosters.append({"ts": year + "1231", "source": f"SABB Annual Report {year} branches PDF",
                            "complete": True, "kind": "name_en", "items": items})
    save("sabb", {"rosters": rosters, "anchors": [
        {"name_en": "Tahlia", "date": "2019-08", "note": "SABB news: new Tahlia branch"}]})

# ═══════════════════════════════════ ALAWWAL (SAB heritage) ════════════════════
def collect_alawwal():
    rosters = []
    pages = [
        ("20011013", "http://www.shb.com.sa:80/EnglishSite/TheBank/Html/Location/Branches/CentralRegion.htm", "name_en"),
        ("20020423", "http://www.shb.com.sa:80/e_site/thebank/location_branches_central_region.htm", "name_en"),
        ("20020427", "http://www.shb.com.sa:80/a_site/thebank/location_branches_central_region.htm", "name_ar"),
    ]
    for ts, url, kind in pages:
        body = snap(ts, url)
        if not body: continue
        enc = "cp1256" if kind == "name_ar" else "utf-8"
        t = body.decode(enc, "ignore")
        items = []
        # branch blocks: names in <b>/<strong>/<font> headers followed by address w/ Riyadh
        for m in re.finditer(r'<(?:b|strong|font[^>]*)>\s*([^<>]{3,60}?)\s*(?:Branch|فرع)?\s*</(?:b|strong|font)>', t):
            nm = dec_entities(m.group(1))
            if re.search(r'region|هاتف|فاكس|address|P\.?O\.?|Tel|Fax|صندوق', nm, re.I): continue
            if len(nm) < 3: continue
            items.append({kind: nm})
        uniq, seen = [], set()
        for it in items:
            k = list(it.values())[0].lower()
            if k not in seen: seen.add(k); uniq.append(it)
        if len(uniq) > 3:
            rosters.append({"ts": ts[:8], "source": url.split("/")[-1], "complete": True,
                            "kind": kind, "items": uniq})
    anchors = [
        {"name_en": "Olisha",   "date": "2011-11", "note": "SHB press: inaugurates Olisha branch (Islamic)"},
        {"name_en": "Nakheel",  "date": "2013-09", "note": "SHB press: Nakheel new branch"},
        {"name_en": "Ishbilya", "date": "2014-04", "note": "SHB press: new Ishbilia branch"},
    ]
    save("alawwal", {"rosters": rosters, "anchors": anchors})

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    fns = {"riyad": collect_riyad, "rajhi": collect_rajhi, "alinma": collect_alinma,
           "bsf": collect_bsf, "sabb": collect_sabb, "alawwal": collect_alawwal}
    for k, fn in fns.items():
        if which in ("all", k):
            print(f"── collecting {k} ──")
            fn()
