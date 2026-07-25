#!/usr/bin/env python3
"""Fetch OpenStreetMap POIs for the Riyadh bbox -> cache/osm_<theme>.json.
Used ONLY for facility classes the RCRC open-data portal does not publish
(hospitals, universities, parks, landmarks, eateries). Attribution: © OpenStreetMap
contributors, ODbL. Endpoint: overpass.kumi.systems (overpass-api.de rejects this host).
"""
import json, os, time, urllib.request, urllib.parse

SP = os.path.dirname(os.path.abspath(__file__))
CACHE = f"{SP}/cache"
EP = "https://overpass.kumi.systems/api/interpreter"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
BBOX = "24.45,46.35,25.05,47.10"   # Riyadh city envelope (S,W,N,E)

THEMES = {
    "hospital":   f'nwr["amenity"~"^(hospital|clinic)$"]["name"]({BBOX});',
    "university": f'nwr["amenity"~"^(university|college)$"]["name"]({BBOX});',
    "park":       f'nwr["leisure"~"^(park|garden)$"]["name"]({BBOX});',
    "landmark":   (f'nwr["tourism"~"^(attraction|museum|viewpoint|theme_park|zoo)$"]["name"]({BBOX});'
                   f'nwr["historic"]["name"]({BBOX});'
                   f'nwr["man_made"="tower"]["name"]({BBOX});'
                   f'nwr["amenity"="place_of_worship"]["heritage"]({BBOX});'),
    "mall":       f'nwr["shop"~"^(mall|department_store)$"]["name"]({BBOX});',
    "eatery":     f'nwr["amenity"~"^(restaurant|cafe)$"]["name"]({BBOX});',
    "tower":      (f'nwr["building"="skyscraper"]["name"]({BBOX});'
                   f'nwr["building"]["name"]["height"]({BBOX});'
                   f'nwr["building"]["name"]["building:levels"~"^(2[0-9]|[3-9][0-9])$"]({BBOX});'
                   f'nwr["leisure"="stadium"]["name"]({BBOX});'
                   f'nwr["amenity"="exhibition_centre"]["name"]({BBOX});'
                   f'nwr["tourism"="gallery"]["name"]({BBOX});'),
    "library":    f'nwr["amenity"~"^(library|theatre|arts_centre)$"]["name"]({BBOX});',
}

def run(q):
    data = urllib.parse.urlencode({"data": f"[out:json][timeout:180];({q});out tags center;"}).encode()
    for i in range(4):
        try:
            r = urllib.request.Request(EP, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(r, timeout=200) as f:
                return json.loads(f.read().decode("utf-8"))
        except Exception as e:
            print("  retry", i, e)
            if i == 3: raise
            time.sleep(8 + 10 * i)

if __name__ == "__main__":
    os.makedirs(CACHE, exist_ok=True)
    for name, q in THEMES.items():
        path = f"{CACHE}/osm_{name}.json"
        if os.path.exists(path) and os.path.getsize(path) > 100:
            print(f"cached  {name}"); continue
        d = run(q)
        els = d.get("elements", [])
        json.dump({"timestamp": d.get("osm3s", {}).get("timestamp_osm_base"), "elements": els},
                  open(path, "w"), ensure_ascii=False)
        print(f"fetched {name}: {len(els)}  (osm base {d.get('osm3s',{}).get('timestamp_osm_base')})")
        time.sleep(3)
