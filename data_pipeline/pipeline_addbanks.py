#!/usr/bin/env python3
"""
Add Alinma, BSF (Banque Saudi Fransi) and SAB (Saudi Awwal Bank) to the
validated Riyadh branch dataset. Sources (fetched 2026-07-22, official locators):
  - Alinma : alinma.com  POST /api/sitecore/BranchLocator/GetBranches {City, IsAtm:false}
             (City 1 = Riyadh, 69 = Ad Diriyah, 76 = Al Kharj fetched; polygons decide)
  - BSF    : bsf.sa      POST /Toolkit/FilterGoogleMapListingNodes  [TypeFilterField]='Branch'
             (+ GetGoogleMapListingPaging; 82 nationwide, HTML fragments parsed)
  - SAB    : sab.com     /content/dam/sabpws/files/branchLocator/BranchLocator.json
             (1,230 records; Category=='Branch' -> 101 nationwide)
Validation mirrors pipeline.py: ATM/kiosk exclusion, retail-only (corporate/SME/
wealth centers dropped), coordinate bbox, men+ladies merge, point-in-polygon
district assignment with 0.35 km edge tolerance and airport/PNU/SAR special zones.
NOTE: alinmabank.com was rejected as a data source — it is NOT the official
Alinma Bank site (no link to alinma.com, non-corporate markup, Yemen-tz chat).
"""
import json, math, re, html, os, sys

SP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SP)

report = []
def log(*a):
    s = " ".join(str(x) for x in a)
    report.append(s); print(s)

# ---------------------------------------------------------------- geometry
def hav(lat1, lon1, lat2, lon2):
    R = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.asin(math.sqrt(a))

def point_in_ring(lat, lng, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        yi, xi = ring[i][0], ring[i][1]
        yj, xj = ring[j][0], ring[j][1]
        if ((xi > lng) != (xj > lng)) and (lat < (yj - yi) * (lng - xi) / ((xj - xi) or 1e-12) + yi):
            inside = not inside
        j = i
    return inside

def dist_to_segment_km(lat, lng, a, b):
    kx = 111.32 * math.cos(math.radians(lat)); ky = 110.57
    px, py = (lng - a[1]) * kx, (lat - a[0]) * ky
    vx, vy = (b[1] - a[1]) * kx, (b[0] - a[0]) * ky
    L2 = vx*vx + vy*vy
    t = 0 if L2 == 0 else max(0, min(1, (px*vx + py*vy) / L2))
    return math.hypot(px - t*vx, py - t*vy)

def valid_coord(lat, lng):
    return 24.2 < lat < 25.2 and 46.2 < lng < 47.2

# ---------------------------------------------------------------- load app data
raw = open(f"{ROOT}/data/branches.js", encoding="utf-8").read()
BR = json.loads(raw[raw.index('['):].rstrip().rstrip(';'))
BR = [b for b in BR if b["bank"] in ("riyad", "rajhi", "snb")]   # idempotent re-runs
assert len(BR) == 226 and max(b["id"] for b in BR) == 225, "unexpected existing dataset"

drw = open(f"{ROOT}/data/districts.js", encoding="utf-8").read()
DIST = json.loads(drw[drw.index('['):].rstrip().rstrip(';'))
assert len(DIST) == 188

SPECIAL_ZONES = [
    {"id": -1, "en": "King Khalid Int'l Airport (special zone)", "ar": "مطار الملك خالد الدولي", "lat": 24.9497, "lng": 46.7092, "radius_km": 5.5},
    {"id": -2, "en": "Princess Nourah University (special zone)", "ar": "جامعة الأميرة نورة", "lat": 24.8465, "lng": 46.7175, "radius_km": 3.2},
    {"id": -3, "en": "SAR Rail Station (special zone)", "ar": "محطة سار", "lat": 24.8558, "lng": 46.7628, "radius_km": 1.2},
]

def find_district(lat, lng):
    for d in DIST:
        for r0 in d["rings"]:
            if not (min(p[0] for p in r0) - .01 <= lat <= max(p[0] for p in r0) + .01): continue
            if not (min(p[1] for p in r0) - .01 <= lng <= max(p[1] for p in r0) + .01): continue
            if point_in_ring(lat, lng, r0):
                return d, "exact"
    best, bestd = None, 0.35
    for d in DIST:
        if abs(d["c"][0]-lat) > 0.2 or abs(d["c"][1]-lng) > 0.2: continue
        for r0 in d["rings"]:
            for i in range(len(r0)):
                dd = dist_to_segment_km(lat, lng, r0[i], r0[(i+1) % len(r0)])
                if dd < bestd: best, bestd = d, dd
    if best: return best, "tolerant"
    for z in SPECIAL_ZONES:
        if hav(lat, lng, z["lat"], z["lng"]) <= z["radius_km"]:
            return z, "special"
    return None, None

excluded = {"alinma": [], "bsf": [], "sab": []}
raw_counts = {}

# ---------------------------------------------------------------- Alinma
log("=== ALINMA (alinma.com official locator API) ===")
ROW = re.compile(r'<tr class=footable-(?:even|odd)>(.*?)</tr>', re.S)
TD = re.compile(r'<td>(.*?)</td>', re.S)
GM = re.compile(r'maps\?q=([\d.]+),([\d.]+)')

def parse_alinma(path):
    txt = open(path, encoding="utf-8").read()
    out = []
    for m in ROW.finditer(txt):
        tds = TD.findall(m.group(1))
        if len(tds) < 6: continue
        gm = GM.search(tds[5])
        out.append({
            "name_ar": html.unescape(re.sub(r'\s+', ' ', tds[0])).strip(),
            "district_ar": html.unescape(re.sub(r'\s+', ' ', tds[1])).strip(),
            "street_ar": html.unescape(re.sub(r'\s+', ' ', tds[2])).strip(),
            "phone": tds[3].strip(), "phone_ladies": tds[4].strip(),
            "lat": float(gm.group(1)) if gm else None,
            "lng": float(gm.group(2)) if gm else None,
        })
    return out

al_rows = parse_alinma(f"{SP}/alinma_riyadh_branches.html")
for extra in ("alinma_city_69.html", "alinma_city_76.html"):
    al_rows += parse_alinma(f"{SP}/{extra}")
raw_counts["alinma"] = len(al_rows)
log(f"raw rows (Riyadh + Diriyah + Kharj lists): {len(al_rows)}")

# EN names for Alinma branches — EXACT match on the cleaned Arabic stem
AL_EN = {
    "السويدي الغربي": "West Suwaidi", "التخصصي": "Takhassusi", "حي الملك فيصل": "King Faisal District",
    "الروضة": "Al Rawdah", "الملز": "Al Malaz", "حي العمل (البطحاء": "Al Amal — Batha",
    "حي الشفاء": "Al Shifa", "حي الشفاء - طريق ديراب": "Al Shifa — Dirab Rd",
    "طريق الأمير محمد بن عبدالعزيز ( التحلية": "Tahlia St",
    "العزيزية": "Al Aziziyah", "الياسمين": "Al Yasmin", "السويدي": "Al Suwaidi",
    "ظهرة البديعة": "Dhahrat Al Badiah", "ظهرة لبن": "Dhahrat Laban", "قرطبة": "Qurtubah",
    "الربوة": "Al Rabwah", "الروابي": "Al Rawabi", "اليرموك": "Al Yarmuk", "النسيم": "Al Naseem",
    "الإدارة العامة": "Head Office Main Branch", "الديرة": "Al Dirah", "الريان": "Al Rayyan",
    "الغدير": "Al Ghadeer", "الفاروق": "Al Farouk", "المدينة الرقمية": "Digital City",
    "المربع": "Al Murabba", "المروج": "Al Muruj", "النزهة": "Al Nuzha", "النهضة": "Al Nahda",
    "حطين": "Hittin", "حي القاديسية": "Al Qadisiyah", "حي المدينة الصناعية": "Industrial City",
    "حي الندى": "Al Nada", "الدرعية": "Ad Diriyah", "الخرج": "Al Kharj",
}
def alinma_clean(name_ar):
    base = re.sub(r'^فرع\s*', '', name_ar)
    base = re.sub(r'\(?\s*رجال\s*و\s*نساء\s*\)?|\(?\s*رجال\s*\)?|\(?\s*نساء\s*\)?', '', base)
    return base.strip(' ()-،')

alinma_list = []
for r in al_rows:
    disp_ar = re.sub(r'\s+', ' ', r["name_ar"]).strip()
    if r["lat"] is None:
        excluded["alinma"].append((disp_ar, "no coordinates in locator row")); continue
    if not valid_coord(r["lat"], r["lng"]):
        excluded["alinma"].append((disp_ar, "outside Riyadh bbox (Al Kharj list)")); continue
    if re.search(r'مركز\s*(ال)?مبيعات', disp_ar):
        excluded["alinma"].append((disp_ar, "sales center, not a retail branch")); continue
    ladies = bool(re.search(r'نساء', disp_ar)) or (r["phone_ladies"] not in ("", "-"))
    men = bool(re.search(r'رجال', disp_ar))
    stem = alinma_clean(disp_ar)
    clean_ar = stem
    en = AL_EN.get(stem, stem)
    alinma_list.append({
        "bank": "alinma", "name": en, "name_ar": clean_ar, "code": "",
        "lat": r["lat"], "lng": r["lng"],
        "addr": "", "addr_ar": r["street_ar"],
        "phone": r["phone"] if r["phone"] not in ("", "-") else "",
        "hours": "", "btype": "Branch", "services": [], "tag": "",
        "ladies": ladies, "menonly": men and not ladies,
    })
log(f"in bbox after parse: {len(alinma_list)}")

# merge separate men / ladies rows of the same branch (same name-stem or <=150 m)
def merge_alinma(items):
    kept = []
    for b in items:
        dup = None
        for k in kept:
            d = hav(b["lat"], b["lng"], k["lat"], k["lng"])
            if d <= 0.15 or (b["name_ar"] == k["name_ar"] and d <= 0.6):
                dup = k; break
        if dup:
            dup["ladies"] = dup["ladies"] or b["ladies"]
            if not dup["phone"]: dup["phone"] = b["phone"]
            excluded["alinma"].append((b["name_ar"] + " (dup row)", f"merged into same branch {dup['name_ar']} @{round(hav(b['lat'],b['lng'],dup['lat'],dup['lng'])*1000)} m"))
        else:
            kept.append(b)
    return kept
alinma_list = merge_alinma(alinma_list)
for b in alinma_list: b.pop("menonly", None)
log(f"after men/ladies merge: {len(alinma_list)}")

# ---------------------------------------------------------------- BSF
log("\n=== BSF (bsf.sa official locator) ===")
bsf_raw = json.load(open(f"{SP}/bsf_riyadh_raw.json"))
raw_counts["bsf"] = 82  # nationwide official total (28 in Riyadh bbox saved here)
log(f"nationwide Type=Branch: 82; in Riyadh bbox: {len(bsf_raw)}")
BSF_NON_RETAIL = {
    "CBG Riyadh Main Branch": "Corporate Banking Group office, not retail",
    "Dabbab FC": "corporate finance center (same coords as CBG office)",
    "SME Center | Banque Saudi Fransi": "SME center (side door of Al Taawon branch)",
    "Olaya BBC": "business banking center, not retail",
    "Wealth Management***": "wealth-management office, not a retail branch",
}
bsf_list = []
for r in bsf_raw:
    t = r["title"].strip()
    if t in BSF_NON_RETAIL or t.strip() in BSF_NON_RETAIL:
        excluded["bsf"].append((t, BSF_NON_RETAIL[t if t in BSF_NON_RETAIL else t.strip()])); continue
    lat, lng = float(r["lat"]), float(r["lng"])
    if not valid_coord(lat, lng):
        excluded["bsf"].append((t, "outside bbox")); continue
    name = re.sub(r'\*+$', '', t).strip()
    name = re.sub(r'\s+', ' ', name)
    bsf_list.append({
        "bank": "bsf", "name": name, "name_ar": "", "code": "",
        "lat": lat, "lng": lng,
        "addr": r.get("addr", "").strip(), "addr_ar": "",
        "phone": (r.get("phone") or "").strip(),
        "hours": "", "btype": "Branch", "services": [], "tag": "",
        "ladies": False,
    })
log(f"retail branches kept: {len(bsf_list)}")

# ---------------------------------------------------------------- SAB
log("\n=== SAB (sab.com official locator JSON) ===")
sab_raw = json.load(open(f"{SP}/sab_full.json"))
sab_br = [r for r in sab_raw if r.get("Category") == "Branch"]
raw_counts["sab"] = len(sab_br)
log(f"records: {len(sab_raw)}, Category=Branch: {len(sab_br)}")
sab_list = []
for r in sab_br:
    name = re.sub(r'\s+', ' ', r["Branch Name"]).strip()
    loc = (r.get("Location") or "").strip().lower()
    try:
        lat, lng = float(r["Latitude"]), float(r["Longitude"])
    except Exception:
        excluded["sab"].append((name, "invalid coordinates")); continue
    if not valid_coord(lat, lng):
        continue  # rest of KSA
    if loc and loc != "riyadh":
        excluded["sab"].append((name, f"bbox hit but Location={r['Location']} (border case)")); continue
    if r.get("isClosedTemporarily") == "true":
        excluded["sab"].append((name, "temporarily closed")); continue
    gb = (r.get("General banking") or r.get("General banking ") or "").strip().upper()
    if gb == "NO":
        excluded["sab"].append((name, "no general banking (corporate/private-only office)")); continue
    disp = re.sub(r'\s*Branch\s*$', '', name, flags=re.I).strip()
    svc = []
    for f, label in [("Private Banking", "Private Banking"), ("SME Banking", "SME Banking"),
                     ("Corporate Banking", "Corporate Banking"), ("Safe Deposit Locker (SDL)", "Safe Deposit Locker"),
                     ("Multi-currency ATM", "Multi-currency ATM"), ("Interactive Teller Machine (ITM)", "ITM")]:
        if (r.get(f) or "").strip().upper() == "YES": svc.append(label)
    sab_list.append({
        "bank": "sab", "name": disp, "name_ar": re.sub(r'^فرع\s*', '', (r.get("Branch Name AR") or "").strip()),
        "code": (r.get("Branch Code") or "").strip(),
        "lat": lat, "lng": lng,
        "addr": "", "addr_ar": "",
        "phone": (r.get("Contact") or "").strip(),
        "hours": re.sub(r'\s+', ' ', (r.get("Opening Hours") or "")).strip(),
        "btype": "Branch", "services": svc[:6], "tag": "",
        "ladies": False,
    })
log(f"Riyadh retail branches kept: {len(sab_list)}")

# intra-bank proximity dedupe (<=130 m same bank)
def dedupe(items, bank):
    kept = []
    for b in items:
        dup = next((k for k in kept if hav(b["lat"], b["lng"], k["lat"], k["lng"]) <= 0.13), None)
        if dup:
            excluded[bank].append((b["name"] or b["name_ar"], f"duplicate of {dup['name']} @<=130 m"))
        else:
            kept.append(b)
    return kept
alinma_list = dedupe(alinma_list, "alinma")
bsf_list = dedupe(bsf_list, "bsf")
sab_list = dedupe(sab_list, "sab")

# ---------------------------------------------------------------- districts
log("\n=== district assignment ===")
new_all = []
for lst in (alinma_list, sab_list, bsf_list):
    for b in lst:
        d, how = find_district(b["lat"], b["lng"])
        if d is None:
            excluded[b["bank"]].append((b["name"] or b["name_ar"], f"outside all Riyadh district polygons ({b['lat']},{b['lng']})"))
            continue
        if how == "special":
            b["district_id"] = d["id"]; b["district"] = d["en"]; b["district_ar"] = d["ar"]; b["special"] = True
        else:
            b["district_id"] = d["id"]; b["district"] = d["en"]; b["district_ar"] = "حي " + d["ar"] if not d["ar"].startswith("حي") else d["ar"]
            b["special"] = False
        new_all.append(b)
        if how == "tolerant":
            log(f"  tolerant-edge assign: [{b['bank']}] {b['name']} -> {d['en']}")

log(f"assigned: {len(new_all)} (alinma {sum(1 for b in new_all if b['bank']=='alinma')}, "
    f"sab {sum(1 for b in new_all if b['bank']=='sab')}, bsf {sum(1 for b in new_all if b['bank']=='bsf')})")

# ---------------------------------------------------------------- write
order = {"alinma": 0, "sab": 1, "bsf": 2}
new_all.sort(key=lambda b: (order[b["bank"]], b["name"]))
for i, b in enumerate(new_all):
    b["id"] = 226 + i
final = BR + new_all
assert len({b["id"] for b in final}) == len(final)
for b in final:
    assert valid_coord(b["lat"], b["lng"]), b["name"]
    assert b["bank"] in ("riyad", "rajhi", "snb", "alinma", "sab", "bsf")

HEADER = ("// Validated retail branches — official bank locators."
          "\n// Riyad/Rajhi/SNB fetched 2026-07-11; Alinma/SAB/BSF fetched 2026-07-22."
          "\n// ATMs, kiosks, self-service, remittance, leasing, corporate/SME/wealth-only"
          "\n// centers excluded; men/ladies rows merged; deduplicated; PIP district-assigned.\n")
out = HEADER + "window.BRANCHES = " + json.dumps(final, ensure_ascii=False, separators=(',', ':')) + ";\n"
open(f"{ROOT}/data/branches.js", "w", encoding="utf-8").write(out)
log(f"\nwrote data/branches.js: {len(final)} branches "
    f"(riyad 55, rajhi 56, snb 115, alinma {sum(1 for b in final if b['bank']=='alinma')}, "
    f"sab {sum(1 for b in final if b['bank']=='sab')}, bsf {sum(1 for b in final if b['bank']=='bsf')})")

log("\n=== exclusion audit ===")
for bank in ("alinma", "bsf", "sab"):
    log(f"[{bank}] excluded {len(excluded[bank])}:")
    for n, why in excluded[bank]:
        log(f"   - {n} :: {why}")

# EN-name fallback audit (Arabic leaked into EN name)
arfb = [b["name"] for b in new_all if re.search(r'[؀-ۿ]', b["name"])]
log(f"\nEN-name fallbacks still Arabic: {len(arfb)} {arfb}")

with open(f"{SP}/data_report.txt", "a", encoding="utf-8") as f:
    f.write("\n\n" + "═" * 70 + "\n2026-07-22 — ADD ALINMA / SAB / BSF\n" + "═" * 70 + "\n")
    f.write("\n".join(report))
print("\nOK")
