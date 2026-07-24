#!/usr/bin/env python3
"""Phase C: match current 316 branches to archival observations → age bounds.

Output ages.json: { "<branch id>": {opened_min, opened_max, conf, basis, evidence[]} }
conf: pre | anchored | bounded | floor | unknown
"""
import json, math, os, re, unicodedata

SP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SP)) + "/Competitive Branch Network Intelligence Platform"
ROOT = os.path.dirname(os.path.dirname(SP))  # .../Competitive Branch Network Intelligence Platform

CURRENT_TS = "2026-07"          # both fetch waves live in Jul 2026
FOUNDING = {  # earliest possible retail branch date per heritage
    "riyad": "1957-01", "rajhi": "1988-01", "snb": "1953-01",
    "alinma": "2009-06", "sab": "1978-01", "bsf": "1977-01",
}

# ── normalization & lexicon ────────────────────────────────────────────────
AR_DIAC = re.compile(r'[ً-ْـ]')
def nar(s):
    s = (s or "").strip()
    s = AR_DIAC.sub("", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي").replace("ئ", "ي").replace("ؤ", "و")
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r'\b(فرع|حي|شارع|طريق|مخرج|مركز|توافق|الاسلامي|اسلامي|قسم|السيدات|سيدات|رجال|نساء|مصرفيه|الخدمات|الذهبيه)\b', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

def nen(s):
    s = (s or "").lower()
    s = unicodedata.normalize("NFKD", s)
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r"[-'’.]", ' ', s)
    s = re.sub(r'\b(al|el|the|branch|br|st|street|rd|road|dist|district|main|hay|ladies|section|islamic|banking|center|centre)\b', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

# EN-token -> AR-stem lexicon: districts.js pairs + manual supplement
def load_lexicon():
    drw = open(f"{ROOT}/data/districts.js", encoding="utf-8").read()
    D = json.loads(drw[drw.index('['):].rstrip().rstrip(';'))
    lex = {}
    for d in D:
        en, ar = nen(d["en"]), nar(d["ar"])
        if en and ar:
            lex.setdefault(en, set()).add(ar)
    manual = {
        "takhassusi": "التخصصي", "sixty": "الستين", "dhabab": "الضباب", "wazir": "الوزير",
        "hijaz": "الحجاز", "kharis": "خريص", "khurais": "خريص", "dirah": "الديره",
        "batha": "البطحاء", "muather": "المعذر", "maather": "المعذر", "airport": "المطار",
        "olaya": "العليا", "sinaiyah": "الصناعيه", "senaah": "الصناعيه", "seteen": "الستين",
        "washem": "الوشم", "morouj": "المروج", "muruj": "المروج", "rawdah": "الروضه",
        "rabwah": "الربوه", "rabwa": "الربوه", "naseem": "النسيم", "suwaidi": "السويدي",
        "swaidi": "السويدي", "suwaidi west": "السويدي الغربي", "shifa": "الشفاء",
        "malaz": "الملز", "manfouha": "منفوحه", "wurood": "الورود", "worood": "الورود",
        "woroud": "الورود", "nozha": "النزهه", "nuzha": "النزهه", "muntazah": "المنتزه",
        "montazah": "المنتزه", "dhahran": "الظهران", "nazeem": "النظيم", "khaleej": "الخليج",
        "quds": "القدس", "urubah": "العروبه", "oruba": "العروبه", "tahlia": "التحليه",
        "king fahd": "الملك فهد", "king faisal": "الملك فيصل", "king abdullah": "الملك عبدالله",
        "king abdulaziz": "الملك عبدالعزيز", "aqiq": "العقيق", "izdihar": "الازدهار",
        "mursalat": "المرسلات", "mursilat": "المرسلات", "nakheel": "النخيل",
        "sahafa": "الصحافه", "sahafah": "الصحافه", "yasmin": "الياسمين", "yasmeen": "الياسمين",
        "sulaimaniah": "السليمانيه", "sulaimaniyah": "السليمانيه", "sulimaniah": "السليمانيه",
        "sulaimaniah b": "السلمانيه",
        "rayaan": "الريان", "rayyan": "الريان", "ghadeer": "الغدير", "yarmouk": "اليرموك",
        "yarmuk": "اليرموك", "hamra": "الحمراء", "gharnata": "غرناطه", "ghirnatah": "غرناطه",
        "qurtubah": "قرطبه", "qadisiyah": "القادسيه", "munsiyah": "المونسيه",
        "monsiah": "المونسيه", "hittin": "حطين", "hitteen": "حطين", "aziziyah": "العزيزيه",
        "azizia": "العزيزيه", "badiah": "البديعه", "badia": "البديعه", "dhahrat laban": "ظهره لبن",
        "laban": "لبن", "urayja": "العريجاء", "oraija": "العريجاء", "shumaisi": "الشميسي",
        "sharq": "الشرق", "wadi": "الوادي", "waha": "الواحه", "taawun": "التعاون",
        "taawon": "التعاون", "wahah": "الواحه", "falah": "الفلاح", "salam": "السلام",
        "manar": "المنار", "rawabi": "الروابي", "jazeera": "الجزيره", "jazirah": "الجزيره",
        "andalus": "الاندلس", "andlos": "الاندلس", "faisaliah": "الفيصليه",
        "faisaliyah": "الفيصليه", "kindi": "الكندي", "diplomatic": "السفارات",
        "safarat": "السفارات", "dabaab": "الضباب", "dabbab": "الضباب", "deirah": "الديره",
        "shohada": "الشهداء", "shuhada": "الشهداء", "malqa": "الملقا", "sahfa": "الصحافه",
        "nafal": "النفل", "masif": "المصيف", "wisham": "الوشام", "exit": "مخرج",
        "industrial": "الصناعيه", "sinnaiyah": "الصناعيه", "mohammadiah": "المحمديه",
        "muhammadiyah": "المحمديه", "rahmaniyah": "الرحمانيه", "olisha": "عليشه",
        "ulaysha": "عليشه", "aqeeq": "العقيق", "hamdaniah": "الحمدانيه",
        "north olaya": "العليا الشمالي", "khazan": "الخزان", "amir fahd": "الامير فهد",
        "seventy": "السبعين", "kharj": "الخرج", "granada": "غرناطه", "ishbilya": "اشبيليا",
        "ishbiliyah": "اشبيليا", "ishbilia": "اشبيليا", "nada": "النداء", "nahda": "النهضه",
        "nahdah": "النهضه", "mughrizat": "المغرزات", "moghrizat": "المغرزات",
        "riyadh main": "الرياض الرييسي", "head office": "الاداره العامه",
        "dar al baida": "الدار البيضاء", "dar albaida": "الدار البيضاء",
        "swaidi west": "السويدي الغربي", "west suwaidi": "السويدي الغربي",
        "quraywan": "القيروان", "qirawan": "القيروان", "irqah": "عرقه", "urqah": "عرقه",
        "hazm": "الحزم", "ghroub": "الغروب", "uraija": "العريجاء", "khalidiyah": "الخالديه",
        "silah": "صلاح", "sultana": "سلطانه", "um al hammam": "ام الحمام",
        "um hammam": "ام الحمام", "sweedy": "السويدي", "dbab": "الضباب",
        "saadah": "السعاده", "saada": "السعاده", "irka": "عرقه", "khaleg": "الخليج",
        "badr": "بدر", "badeya": "البديعه", "shimal": "الشمال",
        "sulaimaniah 2": "السلمانيه", "mushrifa": "مشرفه", "mushrifah": "مشرفه",
        "shubar": "شبرا", "shubra": "شبرا", "central hospital": "المستشفي المركزي",
        "specialized hospital": "المستشفي التخصصي", "intl airport": "مطار الملك خالد",
        "international airport": "مطار الملك خالد", "khaled intl": "مطار الملك خالد",
    }
    for k, v in manual.items():
        lex.setdefault(nen(k), set()).add(nar(v))
    return lex

LEX = load_lexicon()

def en_to_ar_stems(name_en):
    """translate an EN branch name into candidate AR stems via lexicon (longest first)."""
    n = nen(name_en)
    stems = set()
    if not n: return stems
    # full-phrase, then individual meaningful tokens
    if n in LEX: stems |= LEX[n]
    toks = n.split()
    for L in (3, 2):
        for i in range(len(toks) - L + 1):
            p = " ".join(toks[i:i+L])
            if p in LEX: stems |= LEX[p]
    for t in toks:
        if t in LEX: stems |= LEX[t]
    return stems

def skel(s):
    s = re.sub(r'[^a-z ]', '', (s or '').lower())
    s = s.replace('g', 'j').replace('q', 'k')
    return re.sub(r'[aeiouyhw]', '', s).replace(' ', '')

def en_similar(a, b):
    """normalized-EN name similarity: containment, shared long token, or skeleton."""
    if not a or not b: return False
    if a == b or a in b or b in a: return True
    ta = {t for t in a.split() if len(t) >= 4}
    tb = {t for t in b.split() if len(t) >= 4}
    if ta & tb: return True
    sa, sb = skel(a), skel(b)
    return len(sa) >= 3 and len(sb) >= 3 and (sa == sb or sa in sb or sb in sa)

def ar_match(name_ar, target_stems):
    """does normalized AR name share a stem with target stems?"""
    a = nar(name_ar)
    if not a: return False
    for s in target_stems:
        if s and (s in a or a in s):
            return True
    return False

def hav(a1, o1, a2, o2):
    R = 6371.0088
    p1, p2 = math.radians(a1), math.radians(a2)
    dp, dl = math.radians(a2 - a1), math.radians(o2 - o1)
    x = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.asin(math.sqrt(x))

def ts2ym(ts):
    return f"{ts[:4]}-{ts[4:6]}"

# ── load current + observations ────────────────────────────────────────────
raw = open(f"{ROOT}/data/branches.js", encoding="utf-8").read()
B = json.loads(raw[raw.index('['):].rstrip().rstrip(';'))
OBS = {b: json.load(open(f"{SP}/obs_{b}.json")) for b in
       ("riyad", "rajhi", "alinma", "bsf", "sabb", "alawwal")}
OBS["rajhi"]["rosters"] = [r for r in OBS["rajhi"]["rosters"] if r["kind"] == "bid+name"]

# manual overrides after audit review: id -> dict(updates)
OVERRIDES = {
    # Al-Rawdah 2 (rajhi): a SECOND Rawdah-district branch — name matches the 1988-era
    # branch; do not inherit its history. Bounded to the post-list window.
    110: {"opened_min": "2003-07", "opened_max": "2026-07", "conf": "bounded",
          "evidence": ["manual: second Rawdah branch — name collides with the original"]},
}

ages, audit = {}, []

def evidence_for(b):
    """returns (present:[(ym,src)], absent:[(ym,src)], exact:[(ym,src)])
    `exact` = a dated opening announcement, which pins the month itself."""
    pres, absent, exact = [], [], []
    bank = b["bank"]

    def roster_names_match(roster, stems, name_key):
        return any(ar_match(it.get(name_key, ""), stems) for it in roster["items"])

    if bank == "riyad":
        stems = en_to_ar_stems(b["name"]) | ({nar(b["name_ar"])} if b.get("name_ar") else set())
        for r in OBS["riyad"]["rosters"]:
            if r["kind"] == "code":
                hit = b.get("code") and any(it["code"] == b["code"].lstrip("0") for it in r["items"])
            else:
                hit = any(ar_match(it["name_ar"], stems) for it in r["items"] if it.get("name_ar"))
            (pres if hit else absent if r["complete"] else absent[:0]).append((ts2ym(r["ts"]), r["source"]))

    elif bank == "rajhi":
        stems = en_to_ar_stems(b["name"])
        for r in OBS["rajhi"]["rosters"]:
            if r["kind"] != "bid+name": continue
            hit = roster_names_match(r, stems, "name_ar")
            (pres if hit else absent).append((ts2ym(r["ts"]), r["source"]))
        for a in OBS["rajhi"]["anchors"]:
            if ar_match(a["name_ar"], stems):
                exact.append((a["date"], "press: " + a["note"]))

    elif bank == "snb":
        if b.get("tag") == "ex-Samba":
            pres.append(("2021-04", "carried Samba brand at merger"))

    elif bank == "alinma":
        for r in OBS["alinma"]["rosters"]:
            hit = any(hav(b["lat"], b["lng"], it["lat"], it["lng"]) <= 0.18 for it in r["items"])
            if hit: pres.append((ts2ym(r["ts"]), r["source"]))
            elif r["complete"]: absent.append((ts2ym(r["ts"]), r["source"]))

    elif bank == "bsf":
        stems = en_to_ar_stems(b["name"])
        enk = nen(b["name"])
        for r in OBS["bsf"]["rosters"]:
            if r["kind"] == "name_ar":
                hit = roster_names_match(r, stems, "name_ar")
            else:
                hit = any(en_similar(nen(it.get("name_en", "")), enk) for it in r["items"])
            (pres if hit else absent).append((ts2ym(r["ts"]), r["source"]))
        for a in OBS["bsf"].get("anchors", []):
            if nen(a["name_en"]) and nen(a["name_en"]) in enk:
                exact.append((a["date"], a["note"]))

    elif bank == "sab":
        enk = nen(b["name"])
        toks = {t for t in enk.split() if len(t) >= 4}
        def en_hit(items):
            return any(en_similar(nen(it.get("name_en", "")), enk) for it in items)
        for r in OBS["sabb"]["rosters"]:
            if en_hit(r["items"]): pres.append((ts2ym(r["ts"]), r["source"]))
            elif r["complete"]: absent.append((ts2ym(r["ts"]), r["source"] + " (SABB heritage assumed)"))
        for r in OBS["alawwal"]["rosters"]:
            if en_hit(r["items"]): pres.append((ts2ym(r["ts"]), "Alawwal " + r["source"]))
        for a in (OBS["sabb"].get("anchors", []) + OBS["alawwal"].get("anchors", [])):
            if nen(a["name_en"]) and nen(a["name_en"]) in enk:
                exact.append((a["date"], a["note"]))
    return pres, absent, exact

for b in B:
    pres, absent, exact = evidence_for(b)
    pres.sort(); absent.sort(); exact.sort()
    first_seen = pres[0][0] if pres else None
    floor = FOUNDING[b["bank"]]
    last_absent = None
    for ym, src in absent:
        if first_seen and ym < first_seen and (last_absent is None or ym > last_absent):
            last_absent = ym
        if not first_seen and (last_absent is None or ym > last_absent):
            last_absent = ym
    if exact:
        # a dated opening announcement fixes the month; nothing else can beat it
        d = exact[0][0]
        ages[str(b["id"])] = {"opened_min": d, "opened_max": d, "conf": "anchored",
                              "evidence": [f"{ym_} ★ {src}" for ym_, src in exact] +
                                          [f"{ym_} ✓ {src}" for ym_, src in pres[:3]]}
        ages[str(b["id"])].update(OVERRIDES.get(b["id"], {}))
        r = ages[str(b["id"])]
        audit.append((b["bank"], b["id"], b["name"], r["conf"], r["opened_min"], r["opened_max"], len(pres), len(absent)))
        continue
    if first_seen:
        omin = max(last_absent or floor, floor)
        omax = first_seen
        ros_src = (OBS["sabb"]["rosters"] + OBS["alawwal"]["rosters"]) if b["bank"] == "sab" else OBS.get(b["bank"], {"rosters": []})["rosters"]
        earliest_roster = min((ts2ym(r["ts"]) for r in ros_src), default=None)
        conf = "bounded"
        if last_absent is None and earliest_roster and first_seen <= earliest_roster:
            conf = "pre"; omin = floor
        elif (int(omax[:4]) - int(omin[:4])) <= 2:
            conf = "anchored"
    else:
        if b["bank"] == "snb":
            conf, omin, omax = "unknown", floor, CURRENT_TS
        else:
            # never seen historically → opened after last complete roster
            all_ros = (OBS["sabb"]["rosters"] + OBS["alawwal"]["rosters"]) if b["bank"] == "sab" else OBS.get(b["bank"], {"rosters": []})["rosters"]
            all_ros = [r for r in all_ros if r.get("complete")]
            last_r = max((ts2ym(r["ts"]) for r in all_ros), default=None)
            if last_r:
                conf, omin, omax = "bounded", last_r, CURRENT_TS
            else:
                conf, omin, omax = "unknown", floor, CURRENT_TS
    rec = {"opened_min": omin, "opened_max": omax, "conf": conf,
           "evidence": [f"{ym} ✓ {src}" for ym, src in pres[:6]] +
                       [f"{ym} ✗ {src}" for ym, src in absent[:4]]}
    rec.update(OVERRIDES.get(b["id"], {}))
    ages[str(b["id"])] = rec
    audit.append((b["bank"], b["id"], b["name"], rec["conf"], rec["opened_min"], rec["opened_max"], len(pres), len(absent)))

json.dump(ages, open(f"{SP}/ages.json", "w"), ensure_ascii=False, indent=1)

from collections import Counter
print("conf distribution by bank:")
cnt = Counter((a[0], a[3]) for a in audit)
for k in sorted(cnt): print("  ", k, cnt[k])
print("\nsamples:")
for bank in ("riyad", "rajhi", "snb", "alinma", "sab", "bsf"):
    rows = [a for a in audit if a[0] == bank][:8]
    print(f"── {bank}")
    for _, bid, nm, conf, omin, omax, np_, na in rows:
        print(f"   #{bid:<4} {nm[:30]:32} {conf:8} {omin} → {omax}   (+{np_}/−{na})")
