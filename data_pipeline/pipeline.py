#!/usr/bin/env python3
"""
Competitive Branch Network Intelligence Platform — data validation pipeline.
Sources (all fetched 2026-07-11 from the banks' OFFICIAL locators):
  - Riyad Bank : riyadbank.com Liferay locator API  (t=branches -> branch offices only)
  - Al Rajhi   : alrajhibank.com.sa BranchInfo/getlocationinfo (Type == 'Branch' only)
  - SNB        : alahli.com Sitecore GraphQL (branchFeatureType == 'Branches' only)
Validation: ATM/kiosk/self-service/remittance exclusion, coordinate checks,
dedup (incl. SNB dual record families & ladies-section merge), district
point-in-polygon assignment, OSM corroboration.
"""
import json, math, re, unicodedata, os

SP = os.path.dirname(os.path.abspath(__file__))
OUT = "/Users/maz/Documents/D&P/Competitive Branch Network Intelligence Platform"

report = []
def log(*a):
    s = " ".join(str(x) for x in a)
    report.append(s)
    print(s)

# ---------------------------------------------------------------- geometry
def hav(lat1, lon1, lat2, lon2):
    R = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.asin(math.sqrt(a))

def point_in_ring(lat, lng, ring):
    # ring: list of [lat, lng]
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
    # rough planar approximation good enough for <2km tolerance checks
    kx = 111.32 * math.cos(math.radians(lat))
    ky = 110.57
    px, py = (lng - a[1]) * kx, (lat - a[0]) * ky
    vx, vy = (b[1] - a[1]) * kx, (b[0] - a[0]) * ky
    L2 = vx*vx + vy*vy
    t = 0 if L2 == 0 else max(0, min(1, (px*vx + py*vy) / L2))
    dx, dy = px - t*vx, py - t*vy
    return math.hypot(dx, dy)

def rdp(points, eps):
    if len(points) < 3:
        return points
    # iterative Douglas-Peucker (degree space)
    def perp(pt, a, b):
        x, y = pt[1], pt[0]
        x1, y1, x2, y2 = a[1], a[0], b[1], b[0]
        dx, dy = x2-x1, y2-y1
        if dx == dy == 0:
            return math.hypot(x-x1, y-y1)
        t = max(0, min(1, ((x-x1)*dx + (y-y1)*dy) / (dx*dx + dy*dy)))
        return math.hypot(x - (x1+t*dx), y - (y1+t*dy))
    stack = [(0, len(points)-1)]
    keep = [False]*len(points)
    keep[0] = keep[-1] = True
    while stack:
        s, e = stack.pop()
        dmax, idx = 0, -1
        for i in range(s+1, e):
            d = perp(points[i], points[s], points[e])
            if d > dmax:
                dmax, idx = d, i
        if dmax > eps and idx != -1:
            keep[idx] = True
            stack.append((s, idx)); stack.append((idx, e))
    return [p for p, k in zip(points, keep) if k]

def ring_area_km2(ring):
    # shoelace with local metric
    if len(ring) < 3: return 0
    lat0 = sum(p[0] for p in ring)/len(ring)
    kx = 111.32*math.cos(math.radians(lat0)); ky = 110.57
    s = 0
    for i in range(len(ring)):
        j = (i+1) % len(ring)
        x1, y1 = ring[i][1]*kx, ring[i][0]*ky
        x2, y2 = ring[j][1]*kx, ring[j][0]*ky
        s += x1*y2 - x2*y1
    return abs(s)/2

def centroid(ring):
    la = sum(p[0] for p in ring)/len(ring)
    lo = sum(p[1] for p in ring)/len(ring)
    return [la, lo]

# ---------------------------------------------------------------- districts
log("=== DISTRICTS ===")
districts_all = json.load(open(f"{SP}/districts_all.json"))
riyadh = [d for d in districts_all if d.get("city_id") == 3]
log(f"Riyadh city (city_id=3) districts: {len(riyadh)}")

districts = []
for d in riyadh:
    rings = d.get("boundaries") or []
    if not rings: continue
    outer = rings[0]
    # dataset order: [lat, lng]? verify: Riyadh lat ~24.x lng ~46.x
    if outer and abs(outer[0][0]) > 40:  # first coord looks like lng
        rings = [[[p[1], p[0]] for p in r] for r in rings]
        outer = rings[0]
    districts.append({
        "id": d["district_id"],
        "en": d.get("name_en", "").replace(" Dist.", "").strip(),
        "ar": d.get("name_ar", ""),
        "rings": rings,
        "centroid": centroid(max(rings, key=len)),
        "area": round(sum(ring_area_km2(r) for r in rings), 2),
    })
sample = districts[0]["rings"][0][0]
log(f"coordinate order check, first vertex: {sample}")
# The KKIA "district" is 37 scattered infrastructure parcels, not a residential
# district — the airport is represented by a named special zone instead.
districts = [d for d in districts if d["id"] != 10100003149]
log(f"districts with polygons (KKIA fragment-district excluded): {len(districts)}, "
    f"total area {round(sum(d['area'] for d in districts))} km2")

def find_district_exact(lat, lng):
    for d in districts:
        for r0 in d["rings"]:
            # bbox prefilter
            if not (min(p[0] for p in r0) - .01 <= lat <= max(p[0] for p in r0) + .01):
                continue
            if not (min(p[1] for p in r0) - .01 <= lng <= max(p[1] for p in r0) + .01):
                continue
            if point_in_ring(lat, lng, r0):
                return d
    return None

def find_district_tolerant(lat, lng):
    # nearest polygon edge within 0.35 km (geocode jitter at district borders)
    best, bestd = None, 0.35
    for d in districts:
        if abs(d["centroid"][0]-lat) > 0.2 or abs(d["centroid"][1]-lng) > 0.2:
            continue
        for r0 in d["rings"]:
            for i in range(len(r0)):
                dd = dist_to_segment_km(lat, lng, r0[i], r0[(i+1) % len(r0)])
                if dd < bestd:
                    best, bestd = d, dd
    return best

# Special zones: real Riyadh-city sites not covered by any district polygon
# (airport terminals, PNU campus, SAR rail station). Included on the map and in
# totals; excluded from district-level rankings (captive-audience sites).
SPECIAL_ZONES = [
    {"id": -1, "en": "King Khalid Int'l Airport (special zone)", "ar": "مطار الملك خالد الدولي",
     "lat": 24.9497, "lng": 46.7092, "radius_km": 5.5},
    {"id": -2, "en": "Princess Nourah University (special zone)", "ar": "جامعة الأميرة نورة",
     "lat": 24.8465, "lng": 46.7175, "radius_km": 3.2},
    {"id": -3, "en": "SAR Rail Station (special zone)", "ar": "محطة سار",
     "lat": 24.8558, "lng": 46.7628, "radius_km": 1.2},
]
def find_special_zone(lat, lng):
    for z in SPECIAL_ZONES:
        if hav(lat, lng, z["lat"], z["lng"]) <= z["radius_km"]:
            return z
    return None

# ---------------------------------------------------------------- helpers
AR_DIAC = re.compile(r'[ؗ-ًؚ-ْٰـ]')
def norm_name(s):
    s = (s or "").lower().strip()
    s = AR_DIAC.sub("", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    s = re.sub(r'\(.*?\)', ' ', s)                     # (SAMBA), (Ladies)
    s = re.sub(r'\b(al|el|al-|hay|hai|dist|district|branch|br|riyadh|road|rd|st|street|quarter|main|off?ice)\b', ' ', s)
    s = re.sub(r'[#\-.,]|\bno\b', ' ', s)
    s = re.sub(r'\b\d+\b', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

def valid_coord(lat, lng):
    return 24.2 < lat < 25.2 and 46.2 < lng < 47.2

excluded = {"riyad": [], "rajhi": [], "snb": []}

# ---------------------------------------------------------------- Riyad Bank
log("\n=== RIYAD BANK (official riyadbank.com locator) ===")
rb_raw = json.load(open(f"{SP}/riyad_branches_api.json"))["locations"]
log(f"nationwide branch records: {len(rb_raw)}")
riyad_list = []
for l in rb_raw:
    try:
        lat, lng = float(l["Latitude"]), float(l["Longitude"])
    except Exception:
        excluded["riyad"].append((l.get("Title_Name_EN", "?"), "invalid coordinates")); continue
    if not valid_coord(lat, lng):
        continue  # outside Riyadh region bbox (rest of KSA) — not logged
    name = (l.get("Title_Name_EN") or "").strip()
    if re.search(r'\batm\b|kiosk|self[\s-]?service|express|cash deposit|digital', name, re.I):
        excluded["riyad"].append((name, "ATM/kiosk pattern name")); continue
    code = ""
    m = re.match(r'^(\d+)\.\s*(.*)$', name)
    if m:
        code, name = m.group(1), m.group(2).strip()
    nar = (l.get("Title_Name_AR") or "").strip()
    nar = re.sub(r'^\d+\.\s*', '', nar)
    riyad_list.append({
        "bank": "riyad", "name": name, "name_ar": nar, "code": code,
        "lat": lat, "lng": lng,
        "addr": (l.get("Address_EN") or "").split(" , ")[0].strip(),
        "addr_ar": (l.get("Address_AR") or "").split(" ، ")[0].split(" , ")[0].strip(),
        "phone": (l.get("Phone") or "").strip(),
        "hours": (l.get("OpeningHours") or "").strip(),
        "btype": l.get("BranchType_EN", ""),
        "services": [s.get("en", "") for s in (l.get("Services") or []) if isinstance(s, dict)][:6],
        "tag": "",
    })
log(f"in Riyadh bbox after name validation: {len(riyad_list)}")

# ---------------------------------------------------------------- Al Rajhi
log("\n=== AL RAJHI (official alrajhibank.com.sa locator) ===")
ar_raw = json.load(open(f"{SP}/rajhi_full.json"))["data"]
ar_br = [x for x in ar_raw if x.get("Type") == "Branch"]
log(f"nationwide records: {len(ar_raw)}, Type=Branch: {len(ar_br)}")
rajhi_list = []
for l in ar_br:
    try:
        lat, lng = float(l["Latitude"]), float(l["Longitude"])
    except Exception:
        excluded["rajhi"].append((l.get("Name", "?"), "invalid coordinates")); continue
    if not valid_coord(lat, lng):
        continue
    name = re.sub(r'\s+', ' ', (l.get("Name") or "")).strip()
    if re.search(r'^CA-|\batm\b|kiosk|self[\s-]?service|express|remit|tahweel', name, re.I):
        excluded["rajhi"].append((name, "ATM-pattern / remittance name")); continue
    rajhi_list.append({
        "bank": "rajhi", "name": name, "name_ar": "", "code": (l.get("BranchCode") or "").strip(),
        "lat": lat, "lng": lng,
        "addr": (l.get("Address") or "").strip(), "addr_ar": (l.get("Address") or "").strip(),
        "phone": (l.get("Phone") or "").strip(),
        "hours": (l.get("WorkingDaysHours") or "").strip(),
        "btype": "Branch", "services": [], "tag": "",
        "ladies": bool((l.get("LadiesSectionPhone") or "").strip()),
    })
log(f"in Riyadh bbox after name validation: {len(rajhi_list)}")

# ---------------------------------------------------------------- SNB
log("\n=== SNB (official alahli.com locator, GraphQL) ===")
snb_raw = json.load(open(f"{SP}/snb_full.json"))
def snb_is_branch(it):
    try:
        arr = (it.get("branchFeatures") or {}).get("branchFeatureTypes") or []
        for x in arr:
            v = (x.get("value") or {}).get("jsonValue") or ((x.get("branchFeatureType") or {}).get("value") or {}).get("jsonValue")
            if v and v.get("name") == "Branches":
                return True
    except Exception:
        pass
    return False

snb_br = [it for it in snb_raw if snb_is_branch(it)]
log(f"nationwide records: {len(snb_raw)}, typed Branches: {len(snb_br)}")
snb_list = []
for it in snb_br:
    t = ((it.get("title") or {}).get("value") or "").strip()
    try:
        lat = float((it.get("latitude") or {}).get("value"))
        lng = float((it.get("longitude") or {}).get("value"))
    except Exception:
        excluded["snb"].append((t, "invalid coordinates")); continue
    if not valid_coord(lat, lng):
        continue
    if re.search(r'\batm\b|atm\s*#|atm#', t, re.I):
        excluded["snb"].append((t, "ATM in title (mis-typed as branch)")); continue
    if re.search(r'quick\s*pay', t, re.I):
        excluded["snb"].append((t, "QuickPay remittance center")); continue
    if re.search(r'auto\s*lease', t, re.I):
        excluded["snb"].append((t, "auto-lease center, not a retail branch")); continue
    if re.search(r'sales\s*center', t, re.I):
        excluded["snb"].append((t, "sales center, not a retail branch")); continue
    if re.search(r'\bsss\b|sss-', t, re.I):
        excluded["snb"].append((t, "self-service station")); continue
    if ((it.get("isClosedTemporarily") or {}).get("value")):
        excluded["snb"].append((t, "temporarily closed")); continue
    if "Najmat Al-Ahsaa" in t:
        excluded["snb"].append((t, "geocode error (Al-Ahsa branch placed in Riyadh)")); continue
    loc = ((it.get("location") or {}).get("value") or {}).get("fields") or {}
    street = ((loc.get("street") or {}).get("value") or "").strip()
    mcode = re.search(r'-\s*(\d+)\s*$', t)
    samba = bool(re.search(r'samba', t, re.I))
    ladies = bool(re.search(r'ladies', t, re.I))
    # clean display name
    disp = re.sub(r'\s*-\s*RIYADH\s*-?\s*\d*\s*$', '', t, flags=re.I)
    disp = re.sub(r'\s*-\s*\d+\s*$', '', disp)
    disp = re.sub(r'\s*\(SAMBA\)\s*', ' ', disp, flags=re.I)
    disp = re.sub(r'\s*#\s*\d+\s*', ' ', disp)
    disp = re.sub(r'\s+', ' ', disp).strip(' -')
    snb_list.append({
        "bank": "snb", "name": disp, "name_ar": "", "code": mcode.group(1) if mcode else "",
        "lat": lat, "lng": lng,
        "addr": street if street.lower() != "riyadh" else "", "addr_ar": "",
        "phone": ((it.get("contactNumber") or {}).get("value") or "").strip(),
        "hours": "", "btype": "Branch", "services": [],
        "tag": "ex-Samba" if samba else "",
        "ladies": ladies,
        "canonical": bool(mcode),  # numbered family = canonical record
        "rawtitle": t,
    })
log(f"in Riyadh bbox after exclusions: {len(snb_list)}")

# SNB dedupe: canonical (numbered) records first, then fold the rest in
def dedupe_snb(items):
    kept = []
    # sort: canonical first, non-ladies first, then by title (stable)
    items = sorted(items, key=lambda b: (not b["canonical"], b["ladies"], b["rawtitle"]))
    dropped = []
    for b in items:
        dup = None
        for k in kept:
            d = hav(b["lat"], b["lng"], k["lat"], k["lng"])
            same = norm_name(b["name"]) and norm_name(b["name"]) == norm_name(k["name"])
            if d <= 0.13 or (same and d <= 0.6):
                dup = k; break
        if dup:
            if b["ladies"]: dup["ladies"] = True
            if b.get("tag") and not dup.get("tag"): dup["tag"] = b["tag"]
            if b.get("code") and not dup.get("code"): dup["code"] = b["code"]
            if b.get("addr") and not dup.get("addr"): dup["addr"] = b["addr"]
            dropped.append((b["rawtitle"], f"duplicate of '{dup['name']}' ({int(hav(b['lat'],b['lng'],dup['lat'],dup['lng'])*1000)} m)"))
        else:
            kept.append(b)
    return kept, dropped

snb_list, snb_dropped = dedupe_snb(snb_list)
excluded["snb"].extend(snb_dropped)
log(f"after dedupe (dual record families + ladies-section merge): {len(snb_list)}")

# in-bank proximity dedupe for riyad & rajhi (safety)
def dedupe_simple(items, bankkey):
    kept, dropped = [], []
    for b in items:
        dup = next((k for k in kept if hav(b["lat"], b["lng"], k["lat"], k["lng"]) <= 0.08
                    and (norm_name(b["name"]) == norm_name(k["name"]) or not norm_name(b["name"]))), None)
        if dup:
            dropped.append((b["name"], f"duplicate of '{dup['name']}'"))
        else:
            kept.append(b)
    excluded[bankkey].extend(dropped)
    return kept

riyad_list = dedupe_simple(riyad_list, "riyad")
rajhi_list = dedupe_simple(rajhi_list, "rajhi")

# ---------------------------------------------------------------- district assignment
log("\n=== DISTRICT ASSIGNMENT (point-in-polygon, Riyadh city districts) ===")
final = []
for b in riyad_list + rajhi_list + snb_list:
    # exact polygon hit -> real district; else named special zone; else 350 m
    # border tolerance; else outside the city scope
    d = find_district_exact(b["lat"], b["lng"])
    if d is None:
        z = find_special_zone(b["lat"], b["lng"])
        if z:
            b["district_id"] = z["id"]; b["district_en"] = z["en"]; b["district_ar"] = z["ar"]
            b["special"] = True
            final.append(b)
            log(f"   special zone: {b['bank']} '{b['name']}' -> {z['en']}")
            continue
        d = find_district_tolerant(b["lat"], b["lng"])
    if d is None:
        excluded[b["bank"]].append((b["name"], f"outside Riyadh city districts ({b['lat']:.4f},{b['lng']:.4f})"))
        continue
    b["district_id"] = d["id"]; b["district_en"] = d["en"]; b["district_ar"] = d["ar"]
    final.append(b)

counts = {}
for b in final: counts[b["bank"]] = counts.get(b["bank"], 0) + 1
log(f"FINAL VALIDATED BRANCHES: {counts} total={len(final)}")

# ---------------------------------------------------------------- OSM corroboration
try:
    osm = json.load(open(f"{SP}/osm_banks_best.json")).get("elements", [])
    pats = {"riyad": r'riyad bank|riyadh bank|بنك الرياض',
            "rajhi": r'rajhi|الراجحي|rahji',
            "snb": r'\bsnb\b|saudi national|alahli|al ahli|\bncb\b|الأهلي|الاهلي|national commercial|سامبا|samba'}
    osm_pts = {k: [] for k in pats}
    for e in osm:
        t = e.get("tags") or {}
        s = " ".join(str(t.get(k, "")) for k in ("name", "name:en", "name:ar", "brand", "brand:en", "brand:ar", "operator")).lower()
        lat = e.get("lat") or (e.get("center") or {}).get("lat")
        lon = e.get("lon") or (e.get("center") or {}).get("lon")
        if lat is None: continue
        for bk, p in pats.items():
            if re.search(p, s):
                osm_pts[bk].append((lat, lon)); break
    log("\n=== OSM CROSS-CHECK (independent corroboration within 400 m) ===")
    for bk in ("riyad", "rajhi", "snb"):
        mine = [b for b in final if b["bank"] == bk]
        if not osm_pts[bk] or not mine: continue
        hit = sum(1 for b in mine if any(hav(b["lat"], b["lng"], la, lo) < 0.4 for la, lo in osm_pts[bk]))
        log(f"{bk}: {len(osm_pts[bk])} OSM POIs; {hit}/{len(mine)} official branches corroborated by an OSM POI <400m")
except Exception as e:
    log("OSM cross-check skipped:", e)

# ---------------------------------------------------------------- exclusion report
log("\n=== EXCLUSION LOG (data-quality rules applied) ===")
for bk in ("riyad", "rajhi", "snb"):
    log(f"-- {bk}: {len(excluded[bk])} excluded")
    for n, why in excluded[bk]:
        log(f"   x {n[:64]:66s} {why}")

# ---------------------------------------------------------------- emit data files
os.makedirs(f"{OUT}/data", exist_ok=True)

for i, b in enumerate(final):
    b["id"] = i

branches_js = []
for b in final:
    branches_js.append({
        "id": b["id"], "bank": b["bank"], "name": b["name"], "name_ar": b.get("name_ar", ""),
        "code": b.get("code", ""), "lat": round(b["lat"], 6), "lng": round(b["lng"], 6),
        "district_id": b["district_id"], "district": b["district_en"], "district_ar": b["district_ar"],
        "addr": b.get("addr", ""), "phone": b.get("phone", ""), "hours": b.get("hours", ""),
        "btype": b.get("btype", ""), "services": b.get("services", []),
        "tag": b.get("tag", ""), "ladies": bool(b.get("ladies")), "special": bool(b.get("special")),
    })

with open(f"{OUT}/data/branches.js", "w") as f:
    f.write("// Validated retail branches — official bank locators, fetched 2026-07-11.\n")
    f.write("// ATMs, kiosks, self-service, remittance & leasing centers excluded; deduplicated.\n")
    f.write("window.BRANCHES = ")
    json.dump(branches_js, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")

dist_js = []
for d in districts:
    srings = [rdp(r, 0.00030) for r in d["rings"]]
    srings = [[[round(p[0], 5), round(p[1], 5)] for p in r] for r in srings if len(r) >= 4]
    dist_js.append({"id": d["id"], "en": d["en"], "ar": d["ar"],
                    "c": [round(d["centroid"][0], 5), round(d["centroid"][1], 5)],
                    "area": d["area"], "rings": srings})
with open(f"{OUT}/data/districts.js", "w") as f:
    f.write("// Riyadh city district boundaries (simplified for display).\n")
    f.write("window.DISTRICTS = ")
    json.dump(dist_js, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")

log(f"\nWROTE {OUT}/data/branches.js ({len(branches_js)} branches)")
log(f"WROTE {OUT}/data/districts.js ({len(dist_js)} districts, "
    f"{sum(len(r) for d in dist_js for r in d['rings'])} vertices)")

with open(f"{SP}/data_report.txt", "w") as f:
    f.write("\n".join(report))
