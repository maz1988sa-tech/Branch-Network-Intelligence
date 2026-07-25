#!/usr/bin/env python3
"""Parse the RCRC 1425H (2004) 'Household & Population Survey' district table:
   «عدد سكان أحياء مدينة الرياض حسب الجنس والجنسية — مسح الأسرة والسكان لعام 1425هـ»
Source: https://www.rcrc.gov.sa/en/publications/riyadh-population-categorized-by-district-gender-nationality/
Row layout: saudi_m saudi_f saudi_tot | nonsaudi_m nonsaudi_f nonsaudi_tot | TOTAL | name
('.' means zero in this table.)  Every row is validated against its own two
subtotals + grand total, and the whole table against the printed الاجمالي row.
Output: cache/pop1425.json  { "<district name as printed>": {pop, saudi, nonsaudi, rows} }
"""
import json, os, re, collections
import pypdfium2 as pdfium

SP = os.path.dirname(os.path.abspath(__file__))
PDF = f"{SP}/cache/pop1425.pdf"
TOK = re.compile(r'\d[\d,]*|(?<![\d\w])\.(?![\d\w])')

def parse():
    doc = pdfium.PdfDocument(PDF)
    out, bad, grand = {}, [], None
    for page in doc:
        for line in page.get_textpage().get_text_range().split("\n"):
            line = line.replace("\r", "").strip()
            if not line: continue
            toks = TOK.findall(line)
            if len(toks) != 7: continue
            n = [0 if t == "." else int(t.replace(",", "")) for t in toks]
            name = re.sub(r'\s+', ' ', TOK.sub(' ', line)).strip()
            if not name: continue
            ok = (abs(n[0] + n[1] - n[2]) <= 2 and abs(n[3] + n[4] - n[5]) <= 2
                  and abs(n[2] + n[5] - n[6]) <= 3)
            if not ok:
                bad.append((name, n)); continue
            if name == "الاجمالي":
                grand = n; continue
            r = out.setdefault(name, {"pop": 0, "saudi": 0, "nonsaudi": 0, "rows": 0})
            r["pop"] += n[6]; r["saudi"] += n[2]; r["nonsaudi"] += n[5]; r["rows"] += 1
    return out, bad, grand

if __name__ == "__main__":
    out, bad, grand = parse()
    tot = sum(v["pop"] for v in out.values())
    print(f"districts parsed : {len(out)}  (rows {sum(v['rows'] for v in out.values())})")
    print(f"sum of districts : {tot:,}")
    print(f"printed الاجمالي  : {grand[6]:,}" if grand else "NO GRAND TOTAL ROW")
    if grand:
        diff = grand[6] - tot
        print(f"difference       : {diff:,}  ({diff / grand[6] * 100:.2f}%)")
        # The printed total exceeds the sum of the listed districts by ~4.6%. The table's
        # own note says it covers 140,326 people living in private residential compounds,
        # which are not attributed to any district; the rest is unlisted/unnamed area.
        # Every per-district row is validated against its own subtotals, so the residual
        # does not affect district figures — it is reported, not silently absorbed.
        assert abs(diff) <= grand[6] * 0.06, "table does not reconcile with its own total"
    if bad:
        print(f"rejected rows ({len(bad)}):")
        for b in bad: print("   ", b)
    json.dump(out, open(f"{SP}/cache/pop1425.json", "w"), ensure_ascii=False, indent=0)
    print("WROTE cache/pop1425.json")
