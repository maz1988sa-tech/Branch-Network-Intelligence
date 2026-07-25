#!/usr/bin/env python3
"""Fetch RCRC (Royal Commission for Riyadh City) open-data datasets -> cache/*.json.
Portal: https://opendata.rcrc.gov.sa  (Opendatasoft Explore API v2.1)
"""
import json, os, sys, time, urllib.request, urllib.parse

SP = os.path.dirname(os.path.abspath(__file__))
CACHE = f"{SP}/cache"
BASE = "https://opendata.rcrc.gov.sa/api/explore/v2.1/catalog/datasets"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

DATASETS = [
    "commercial-services-by-category-sub-municipality-and-district-2024",
    "entertainment-services-by-sub-municipality-and-district-2024",
    "metro-stations-in-riyadh-by-metro-line-and-station-type-2024",
    "metro-lines-in-riyadh-2024",
    "traffic-intersections-by-main-street-and-cross-street-2024",
]

def get(url, tries=4):
    for i in range(tries):
        try:
            r = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(r, timeout=60) as f:
                return json.loads(f.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1: raise
            time.sleep(2 + 3 * i)

def fetch_all(ds):
    out, offset = [], 0
    while True:
        url = f"{BASE}/{ds}/records?limit=100&offset={offset}"
        d = get(url)
        rows = d.get("results", [])
        out += rows
        total = d.get("total_count", 0)
        offset += 100
        if offset >= total or not rows: break
        if offset >= 10000: break          # ODS hard cap
    return out

if __name__ == "__main__":
    os.makedirs(CACHE, exist_ok=True)
    for ds in DATASETS:
        path = f"{CACHE}/{ds}.json"
        if os.path.exists(path) and os.path.getsize(path) > 100:
            print(f"cached  {ds}"); continue
        rows = fetch_all(ds)
        json.dump(rows, open(path, "w"), ensure_ascii=False)
        print(f"fetched {ds}: {len(rows)} records")
