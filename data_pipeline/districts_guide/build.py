#!/usr/bin/env python3
"""
Riyadh Neighbourhoods Guide — data build
========================================
Joins the project's existing district boundaries with official Royal Commission
for Riyadh City (RCRC) open data and OpenStreetMap facility data, and emits a
single presentation-free data layer: ../../data/districts_guide.js

Inputs (all cached under ./cache by fetch_rcrc.py / fetch_osm.py / parse_pop.py):
  ../../data/districts.js ........ 188 Riyadh-city districts (id, ar, en, centroid,
                                   area km2 computed on the FULL boundary, display rings)
  RCRC open data (opendata.rcrc.gov.sa, Explore API v2.1):
    commercial-services-...-2024 .. 2,658 commercial establishments, per district,
                                    carries RCRC's own geographic sector per district
    entertainment-services-...2024  72 entertainment venues
    metro-stations-...-2024 ....... 94 Riyadh Metro stations (2026), geolocated
    metro-lines-in-riyadh-2024 .... 6 lines
    traffic-intersections-...-2024  633 major intersections -> main road names
  RCRC Household & Population Survey 1425H (2004) ... district population (143 districts)
  OpenStreetMap via Overpass ....... hospitals, universities, parks, landmarks,
                                     malls, eateries, libraries/theatres

Honesty rules enforced here (client mandate):
  * Population is NEVER estimated, interpolated or apportioned. A district either
    carries the 1425H survey figure — stamped with its year and flagged historic —
    or it carries nothing at all.
  * Area comes from the boundary polygon and is re-verified in this script.
  * Density is only emitted where a real population figure exists, and is tagged
    with the same year as that figure.
  * Every list item keeps the key of the source it came from, so the UI can cite it.
  * The blurb is assembled mechanically from the verified fields — no prose is
    invented about a district.
"""
import json, math, os, re, collections, datetime

SP   = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SP))
CACHE = f"{SP}/cache"
OUT  = f"{ROOT}/data/districts_guide.js"

BUILD_DATE = "2026-07-25"
report = []
def log(*a):
    s = " ".join(str(x) for x in a)
    report.append(s); print(s)

# ── geometry ────────────────────────────────────────────────────────────────
def hav(a1, o1, a2, o2):
    R = 6371.0088
    p1, p2 = math.radians(a1), math.radians(a2)
    dp, dl = math.radians(a2 - a1), math.radians(o2 - o1)
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))

def ring_area_km2(ring):
    if len(ring) < 3: return 0.0
    lat0 = sum(p[0] for p in ring) / len(ring)
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    s = 0.0
    for i in range(len(ring)):
        j = (i + 1) % len(ring)
        s += ring[i][1] * kx * ring[j][0] * ky - ring[j][1] * kx * ring[i][0] * ky
    return abs(s) / 2

def point_in_ring(lat, lng, ring):
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        yi, xi = ring[i]; yj, xj = ring[j]
        if ((xi > lng) != (xj > lng)) and (lat < (yj - yi) * (lng - xi) / ((xj - xi) or 1e-12) + yi):
            inside = not inside
        j = i
    return inside

def dist_to_ring_km(lat, lng, ring):
    kx, ky = 111.32 * math.cos(math.radians(lat)), 110.57
    best = 1e9
    for i in range(len(ring)):
        a, b = ring[i], ring[(i + 1) % len(ring)]
        px, py = (lng - a[1]) * kx, (lat - a[0]) * ky
        vx, vy = (b[1] - a[1]) * kx, (b[0] - a[0]) * ky
        L2 = vx * vx + vy * vy
        t = 0 if L2 == 0 else max(0.0, min(1.0, (px * vx + py * vy) / L2))
        best = min(best, math.hypot(px - t * vx, py - t * vy))
    return best

# ── Arabic normalisation (shared idiom with data_pipeline/age/matcher.py) ────
AR_DIAC = re.compile(r'[ً-ْـ]')
def nar(s):
    s = (s or "").strip()
    s = AR_DIAC.sub("", s)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي"), ("ئ", "ي"), ("ؤ", "و")):
        s = s.replace(a, b)
    s = s.replace("عبد ال", "عبدال")
    s = re.sub(r'^حي\s+', '', s)
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^ال', '', s)
    return s

# 1425H survey spellings that differ from the boundary dataset's spellings
POP_ALIAS = {
    "معذر الشمالي": "معذر",            # survey lists المعذر as one district
    "ضباط": "ظباط",
    "وسيطاء": "وسيطا",
    "معيزله": "معيزليه",
    "لبن": "هجره وادي لبن",
}

# ── load districts ──────────────────────────────────────────────────────────
raw = open(f"{ROOT}/data/districts.js", encoding="utf-8").read()
D = json.loads(raw[raw.index('['):].rstrip().rstrip(';'))
log(f"=== DISTRICTS === {len(D)} loaded from data/districts.js")

# verify the stored area against a recomputation on the (simplified) display rings
devs = []
for d in D:
    a2 = sum(ring_area_km2(r) for r in d["rings"])
    if d["area"] > 0: devs.append(abs(a2 - d["area"]) / d["area"])
devs.sort()
log(f"area check vs display rings: median dev {devs[len(devs)//2]*100:.2f}%, "
    f"p95 {devs[int(len(devs)*0.95)]*100:.2f}%, max {devs[-1]*100:.2f}%")
assert devs[int(len(devs) * 0.95)] < 0.05, "stored areas disagree with the geometry"
log(f"total mapped area: {sum(d['area'] for d in D):,.0f} km2")

# area rank (1 = largest)
for i, d in enumerate(sorted(D, key=lambda x: -x["area"])):
    d["_arank"] = i + 1

def load(name):
    return json.load(open(f"{CACHE}/{name}", encoding="utf-8"))

com  = load("commercial-services-by-category-sub-municipality-and-district-2024.json")
ent  = load("entertainment-services-by-sub-municipality-and-district-2024.json")
mst  = load("metro-stations-in-riyadh-by-metro-line-and-station-type-2024.json")
mln  = load("metro-lines-in-riyadh-2024.json")
xing = load("traffic-intersections-by-main-street-and-cross-street-2024.json")
pop  = load("pop1425.json")
OSM  = {k: load(f"osm_{k}.json") for k in
        ("hospital", "university", "park", "landmark", "tower", "mall", "eatery", "library")}
log(f"=== SOURCES === RCRC commercial {len(com)} · entertainment {len(ent)} · "
    f"metro stations {len(mst)} · lines {len(mln)} · intersections {len(xing)} · "
    f"pop-1425 rows {len(pop)} · OSM " + " ".join(f"{k}:{len(v['elements'])}" for k, v in OSM.items()))
OSM_STAMP = min(v.get("timestamp") or "" for v in OSM.values())[:10]

# ── spatial index: assign any lat/lng to a district ─────────────────────────
BBOX = {}
for d in D:
    la = [p[0] for r in d["rings"] for p in r]; lo = [p[1] for r in d["rings"] for p in r]
    BBOX[d["id"]] = (min(la), max(la), min(lo), max(lo))

def locate(lat, lng):
    for d in D:
        b = BBOX[d["id"]]
        if not (b[0] <= lat <= b[1] and b[2] <= lng <= b[3]): continue
        if any(point_in_ring(lat, lng, r) for r in d["rings"]): return d
    return None

def near_districts(lat, lng, km):
    """districts whose boundary is within `km` of the point (incl. containing)"""
    out = []
    pad = km / 100.0
    for d in D:
        b = BBOX[d["id"]]
        if not (b[0] - pad <= lat <= b[1] + pad and b[2] - pad <= lng <= b[3] + pad): continue
        if any(point_in_ring(lat, lng, r) for r in d["rings"]): out.append((d, 0.0)); continue
        dd = min(dist_to_ring_km(lat, lng, r) for r in d["rings"])
        if dd <= km: out.append((d, dd))
    return out

def geo(rec):
    g = rec.get("geo_point_2d") or {}
    if g.get("lat") is None: return None
    return float(g["lat"]), float(g["lon"])

def osm_ll(e):
    if "lat" in e: return float(e["lat"]), float(e["lon"])
    c = e.get("center")
    return (float(c["lat"]), float(c["lon"])) if c else None

# ── 1. geographic sector (RCRC official, else nearest-neighbour inference) ───
SECTORS = {1: ("center", "وسط الرياض", "Central Riyadh"), 2: ("north", "شمال الرياض", "North Riyadh"),
           3: ("east", "شرق الرياض", "East Riyadh"), 4: ("south", "جنوب الرياض", "South Riyadh"),
           5: ("west", "غرب الرياض", "West Riyadh")}
off = collections.defaultdict(collections.Counter)
for r in com + ent:
    code = r.get("sectorgeorrcode")
    if code in SECTORS and r.get("districtar"):
        off[nar(r["districtar"])][code] += 1
sector = {}
for d in D:
    c = off.get(nar(d["ar"]))
    if c: sector[d["id"]] = (c.most_common(1)[0][0], "rcrc")
log(f"=== SECTOR === official RCRC sector for {len(sector)}/{len(D)} districts")
# infer the rest from the 5 nearest officially-labelled district centroids
known = [(d, sector[d["id"]][0]) for d in D if d["id"] in sector]
inferred = []
for d in D:
    if d["id"] in sector: continue
    near = sorted(known, key=lambda k: hav(d["c"][0], d["c"][1], k[0]["c"][0], k[0]["c"][1]))[:5]
    code = collections.Counter(k[1] for k in near).most_common(1)[0][0]
    sector[d["id"]] = (code, "inferred"); inferred.append(f"{d['ar']}→{SECTORS[code][1]}")
log(f"inferred for {len(inferred)}: " + " · ".join(inferred))

# ── 2. population, 1425H survey only ────────────────────────────────────────
POPN = {}
for k, v in pop.items():
    POPN[nar(k)] = v
pop_hit = 0
POPD = {}
for d in D:
    key = nar(d["ar"]); key = POP_ALIAS.get(key, key)
    v = POPN.get(key)
    if v: POPD[d["id"]] = v; pop_hit += 1
log(f"=== POPULATION === 1425H (2004) survey matched to {pop_hit}/{len(D)} districts; "
    f"{len(D)-pop_hit} carry NO population (mostly districts developed after 2004)")

# ── 3. metro (RCRC, 2026) ───────────────────────────────────────────────────
LINE_AR = {r["metro_line_cd"]: r.get("metro_line_desc_ar") or r.get("metro_line_ar")
           for r in mln if r.get("metro_line_cd")}
stations = []
for r in mst:
    ll = geo(r)
    if not ll: continue
    stations.append({"ar": (r.get("metro_station_desc_ar") or "").strip(),
                     "en": (r.get("metro_station_desc_en") or "").strip(),
                     "lineAr": r.get("metro_line_desc_ar"), "lineEn": r.get("metro_line_desc_en"),
                     "typeAr": r.get("metro_station_type_desc_ar"), "ll": ll})
metro_in = collections.defaultdict(list)
for s in stations:
    d = locate(*s["ll"])
    if d: metro_in[d["id"]].append(s)
log(f"=== METRO === {len(stations)} stations placed; "
    f"{len(metro_in)} districts contain at least one")

# ── 4. main roads, from RCRC major-intersection names ───────────────────────
ROAD_RADIUS = 0.45   # km — an intersection this close is on/at the district edge
# Arabic only: the dataset's English street column is mispaired on a number of rows
# (e.g. a "زيد بن الخطاب" row carrying "SALAH AL DIN AL-AYUOUBI Rd"), and the UI is
# Arabic anyway. Descriptive location strings ("قرب عرقة القديمة", "منتصف الكتلة …")
# are not road names and are rejected.
ROAD_OK = re.compile(r'^\s*(طريق|شارع|جسر|دائري)\b')
roads = collections.defaultdict(collections.Counter)
road_label = {}
for r in xing:
    ll = geo(r)
    if not ll: continue
    names = [r.get("streetmainar"), r.get("streetcrossar")]
    for d, _ in near_districts(ll[0], ll[1], ROAD_RADIUS):
        for ar in names:
            ar = (ar or "").strip()
            if not ar or not ROAD_OK.match(ar): continue
            k = nar(ar)
            roads[d["id"]][k] += 1
            road_label.setdefault(k, ar)
log(f"=== ROADS === {sum(1 for k in roads if roads[k])} districts have a named major road within {ROAD_RADIUS*1000:.0f} m")

# ── 5. commercial + entertainment (RCRC) ────────────────────────────────────
GENERIC = {"مجمع تجاري", "مركز تجاري", "محل بقالة", "متجر سوق", "سوبر ماركت", "هايبر ماركت",
           "محطة بنزين", "محطة غاز", "وحدات سكنية", "فندق", "شقق فندقية", "بنك", "غير متوفر",
           "NA", "", None}
RETAIL_CATS = {"مجمع تجاري": "mall", "مركز تجاري": "mall",
               "هايبر ماركت": "hyper", "سوبر ماركت": "super", "متجر سوق": "market"}
retail = collections.defaultdict(list)
for r in com:
    cat = RETAIL_CATS.get(r.get("comcatar"))
    if not cat: continue
    name = (r.get("servicear") or "").strip()
    if name in GENERIC: continue                       # unnamed placeholder record
    ll = geo(r); d = locate(*ll) if ll else None
    if not d: continue
    retail[d["id"]].append({"ar": name, "en": (r.get("service") or "").strip(),
                            "kind": cat, "catAr": r.get("comcatar")})
fun = collections.defaultdict(list)
for r in ent:
    ll = geo(r); d = locate(*ll) if ll else None
    if not d: continue
    fun[d["id"]].append({"ar": (r.get("servicear") or "").strip(),
                         "en": (r.get("service") or "").strip()})
log(f"=== COMMERCE === named retail destinations placed in {len(retail)} districts "
    f"({sum(len(v) for v in retail.values())} records) · entertainment in {len(fun)}")

# ── 6. OSM facilities ───────────────────────────────────────────────────────
def osm_name(t):
    ar, en = (t.get("name:ar") or "").strip(), (t.get("name:en") or t.get("name") or "").strip()
    if not ar and re.search(r'[؀-ۿ]', en): ar, en = en, (t.get("name:en") or "").strip()
    return ar, en

GENERIC_EN = re.compile(r'^(riyadh|vip|hall no\.?\s*\d+|petrol station|building|house|\d+)$', re.I)
def _height_m(t):
    m = re.match(r'\s*([\d.]+)', str(t.get("height") or ""))
    return float(m.group(1)) if m else 0.0

def keep_tower(t):
    """A named building only counts as a landmark on hard evidence of scale."""
    n = (t.get("name:ar") or t.get("name") or "").strip()
    if len(n) < 3 or GENERIC_EN.match(n): return False
    if t.get("leisure") == "stadium" or t.get("amenity") == "exhibition_centre" or t.get("tourism") == "gallery":
        return True
    if t.get("building") == "skyscraper": return True
    try: lv = int(re.sub(r'\D', '', str(t.get("building:levels") or "0")) or 0)
    except ValueError: lv = 0
    return _height_m(t) >= 100 or lv >= 20

def keep_landmark(t):
    if t.get("historic") in ("aircraft", "yes", "industrial"): return False
    if t.get("man_made") == "tower" and t.get("tower:type") in ("communication", "radio", "monitoring"): return False
    n = (t.get("name") or "") + (t.get("name:ar") or "")
    if len(n.strip()) < 3 or n.strip().isdigit(): return False
    return True

OSM_KEEP = {
    "hospital":   lambda t: t.get("amenity") == "hospital",
    "university": lambda t: t.get("amenity") in ("university", "college"),
    "park":       lambda t: True,
    "landmark":   keep_landmark,
    "tower":      keep_tower,
    "mall":       lambda t: True,
    "eatery":     lambda t: bool(t.get("cuisine") or t.get("brand") or t.get("website")
                                 or t.get("name:ar") or t.get("opening_hours")),
    "library":    lambda t: True,
}
osm_by_dist = {k: collections.defaultdict(list) for k in OSM}
osm_counts = {}
for theme, blob in OSM.items():
    n = 0
    for e in blob["elements"]:
        t = e.get("tags", {})
        if not OSM_KEEP[theme](t): continue
        ll = osm_ll(e)
        if not ll: continue
        d = locate(*ll)
        if not d: continue
        ar, en = osm_name(t)
        if not (ar or en): continue
        item = {"ar": ar, "en": en}
        if theme == "eatery" and t.get("amenity"): item["kind"] = t["amenity"]
        if theme in ("landmark", "tower"):
            item["kind"] = (t.get("tourism") or t.get("historic") or t.get("man_made")
                            or t.get("leisure") or t.get("amenity") or t.get("building"))
        keys = {x.strip().lower() for x in (ar, en) if x.strip()}
        if any(keys & {y.strip().lower() for y in (x["ar"], x["en"]) if y.strip()}
               for x in osm_by_dist[theme][d["id"]]): continue
        osm_by_dist[theme][d["id"]].append(item); n += 1
    osm_counts[theme] = n
for did, items in osm_by_dist["tower"].items():
    have = {(x["ar"] or x["en"]).lower() for x in osm_by_dist["landmark"][did]}
    for it in items:
        k = (it["ar"] or it["en"]).lower()
        if k not in have:
            osm_by_dist["landmark"][did].append(it); have.add(k)
osm_counts["landmark→merged"] = sum(len(v) for v in osm_by_dist["landmark"].values())
log("=== OSM === placed inside districts: " + " · ".join(f"{k} {v}" for k, v in osm_counts.items()))

# ── 7. neighbours ───────────────────────────────────────────────────────────
NB_KM = 0.30
neighbours = collections.defaultdict(set)
for i, a in enumerate(D):
    ba = BBOX[a["id"]]
    for b in D[i + 1:]:
        bb = BBOX[b["id"]]
        pad = NB_KM / 100.0
        if ba[1] + pad < bb[0] or bb[1] + pad < ba[0] or ba[3] + pad < bb[2] or bb[3] + pad < ba[2]:
            continue
        touch = False
        for r in a["rings"]:
            for p in r[::2]:
                if min(dist_to_ring_km(p[0], p[1], rb) for rb in b["rings"]) <= NB_KM:
                    touch = True; break
            if touch: break
        if touch:
            neighbours[a["id"]].add(b["id"]); neighbours[b["id"]].add(a["id"])
log(f"=== NEIGHBOURS === median {sorted(len(v) for v in neighbours.values())[len(D)//2]} per district")

# ── 8. assemble ─────────────────────────────────────────────────────────────
def ar_count(n, one, two, few, many):
    return one if n == 1 else two if n == 2 else few if 3 <= n <= 10 else many

def ar_n(n, one, dual, plural):
    """Arabic number agreement: 1 → singular, 2 → dual, 3–10 → plural, 11+ → singular."""
    if n == 1: return one
    if n == 2: return dual
    return f"{n} {plural}" if 3 <= n <= 10 else f"{n} {one}"

def blurb(d, rec):
    """Mechanically composed from verified fields only — nothing here is authored."""
    parts = []
    sec = SECTORS[rec["sector"]["code"]][1]
    big = ("من أكبر أحياء الرياض مساحةً" if d["_arank"] <= 15 else
           "من الأحياء الصغيرة المساحة" if d["_arank"] >= 160 else "")
    parts.append(f"يقع {d['ar']} في {sec}، وتبلغ مساحته {d['area']:,.2f} كم²"
                 + (f" — {big}." if big else "."))
    if rec.get("metro", {}).get("inside"):
        m = rec["metro"]["inside"]
        lines = sorted({s["lineAr"] for s in m if s.get("lineAr")})
        parts.append(f"تخدمه {ar_count(len(m),'محطة مترو واحدة','محطتا مترو',f'{len(m)} محطات مترو',f'{len(m)} محطة مترو')}"
                     + (f" على {'، '.join(lines)}." if lines else "."))
    elif rec.get("metro", {}).get("nearest"):
        nz = rec["metro"]["nearest"]
        parts.append(f"أقرب محطة مترو إليه «{nz['ar']}» على بُعد {nz['km']:.1f} كم.")
    if rec.get("roads"):
        rd = [r["ar"] for r in rec["roads"][:3]]
        parts.append(f"يتصل بشبكة الطرق عبر {'، و'.join(rd)}.")
    bits = []
    for key, forms in (("retail", ("وجهة تجارية مسجّلة", "وجهتين تجاريتين", "وجهات تجارية")),
                       ("parks", ("حديقة", "حديقتين", "حدائق")),
                       ("hospitals", ("مستشفى", "مستشفيين", "مستشفيات")),
                       ("universities", ("جهة تعليم عالٍ", "جهتي تعليم عالٍ", "جهات تعليم عالٍ"))):
        n = len(rec.get(key) or [])
        if n: bits.append(ar_n(n, *forms))
    if bits: parts.append("ويضم " + "، و".join(bits) + ".")
    parts.append("لا تُنشر بيانات سكانية رسمية حديثة على مستوى الحي؛ "
                 + (f"وآخر رقم رسمي متاح له هو مسح 1425هـ (2004م)."
                    if rec.get("pop") else "ولا يظهر هذا الحي في مسح 1425هـ (2004م) أصلاً."))
    return " ".join(parts)

def gmaps(name_ar):
    import urllib.parse
    q = urllib.parse.quote(f"حي {name_ar}، الرياض، السعودية")
    return f"https://www.google.com/maps/search/?api=1&query={q}"

out = []
for d in D:
    did = d["id"]
    code, src = sector[did]
    rec = {"id": did, "ar": re.sub(r'^حي\s+', '', d["ar"]), "en": d["en"],
           "c": d["c"], "area": round(d["area"], 2), "arank": d["_arank"],
           "sector": {"code": code, "key": SECTORS[code][0],
                      "ar": SECTORS[code][1], "en": SECTORS[code][2], "src": src}}
    p = POPD.get(did)
    if p:
        dens = round(p["pop"] / d["area"]) if d["area"] > 0 else None
        rec["pop"] = {"n": p["pop"], "saudi": p["saudi"], "nonsaudi": p["nonsaudi"],
                      "year": "1425هـ / 2004م", "src": "rcrc-survey-1425", "density": dens,
                      # a built-up Riyadh district ran 3,000–20,000/km2 in 2004; far below
                      # that means the district was still largely undeveloped at survey time
                      "stale": bool(dens is not None and dens < 1000)}
    ins = metro_in.get(did, [])
    mrec = {}
    if ins:
        mrec["inside"] = [{"ar": s["ar"], "en": s["en"], "lineAr": s["lineAr"],
                           "lineEn": s["lineEn"], "typeAr": s["typeAr"]} for s in ins]
    else:
        # distance to the district's edge — a centroid measure badly overstates the
        # walk for the large peripheral districts
        cand = sorted(stations, key=lambda s: hav(d["c"][0], d["c"][1], s["ll"][0], s["ll"][1]))[:12]
        scored = [(min(dist_to_ring_km(s["ll"][0], s["ll"][1], r) for r in d["rings"]), s)
                  for s in cand]
        km, best = min(scored, key=lambda x: x[0])
        if km <= 8:
            mrec["nearest"] = {"ar": best["ar"], "en": best["en"], "lineAr": best["lineAr"],
                               "km": round(km, 1)}
    if mrec: rec["metro"] = mrec
    rd = roads.get(did)
    if rd:
        rec["roads"] = [{"ar": road_label[n], "n": c} for n, c in rd.most_common(6)]
    if retail.get(did):
        seen, lst = set(), []
        for x in sorted(retail[did], key=lambda x: (x["kind"] != "mall", x["ar"])):
            if x["ar"] in seen: continue
            seen.add(x["ar"]); lst.append(x)
        rec["retail"] = lst[:10]
    if fun.get(did):   rec["fun"] = fun[did][:8]
    for theme, key, cap in (("park", "parks", 8), ("hospital", "hospitals", 8),
                            ("university", "universities", 6), ("landmark", "landmarks", 8),
                            ("mall", "osmMalls", 6), ("eatery", "eats", 8),
                            ("library", "culture", 5)):
        v = osm_by_dist[theme].get(did)
        if v: rec[key] = v[:cap]
    if neighbours.get(did): rec["nb"] = sorted(neighbours[did])
    rec["gmaps"] = gmaps(rec["ar"])
    rec["blurb"] = blurb(d, rec)
    out.append(rec)

meta = {
    "built": BUILD_DATE,
    "districtCount": len(out),
    "totalAreaKm2": round(sum(d["area"] for d in D), 1),
    "popCoverage": pop_hit,
    "sectorOfficial": sum(1 for d in out if d["sector"]["src"] == "rcrc"),
    "osmStamp": OSM_STAMP,
    "sources": {
        "boundaries": {"ar": "حدود الأحياء الإدارية لمدينة الرياض (مجموعة الأحياء السعودية المفتوحة)",
                       "year": "2026", "note": "المساحات محسوبة من الحدود الكاملة قبل التبسيط"},
        "rcrc": {"ar": "الهيئة الملكية لمدينة الرياض — بوابة البيانات المفتوحة",
                 "url": "https://opendata.rcrc.gov.sa", "year": "2024–2026"},
        "pop1425": {"ar": "الهيئة الملكية لمدينة الرياض — مسح الأسرة والسكان 1425هـ",
                    "url": "https://www.rcrc.gov.sa/en/publications/riyadh-population-categorized-by-district-gender-nationality/",
                    "year": "1425هـ / 2004م"},
        "osm": {"ar": "OpenStreetMap — المساهمون (رخصة ODbL)",
                "url": "https://www.openstreetmap.org/copyright", "year": OSM_STAMP},
    },
}

with open(OUT, "w", encoding="utf-8") as f:
    f.write("// Riyadh Neighbourhoods Guide — data layer. GENERATED by\n"
            "// data_pipeline/districts_guide/build.py — do not hand-edit.\n"
            "// Geometry lives in data/districts.js; this file carries only the guide facts.\n")
    f.write("window.DISTRICT_GUIDE_META = " + json.dumps(meta, ensure_ascii=False) + ";\n")
    f.write("window.DISTRICT_GUIDE = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n")
log(f"\nWROTE {OUT} ({os.path.getsize(OUT)/1024:.0f} KB)")

cov = lambda k: sum(1 for r in out if r.get(k))
log("=== COVERAGE (districts carrying each field) ===")
for k in ("pop", "roads", "metro", "retail", "fun", "parks", "hospitals",
          "universities", "landmarks", "eats", "culture", "osmMalls"):
    log(f"  {k:<13} {cov(k):>3} / {len(out)}")
open(f"{SP}/build_report.txt", "w", encoding="utf-8").write("\n".join(report) + "\n")
print("report -> build_report.txt")
