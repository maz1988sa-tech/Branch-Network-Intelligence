SNB source: alahli.com Sitecore GraphQL (official locator), fetched 2026-07-11.
Query: searchBranches, template=Branch, filtered client-side to branchFeatureType name == "Branches".
Riyadh bbox 24.2-25.2 / 46.2-47.2 -> 235 raw records saved in snb_riyadh_raw.json.
Cleaning rules for pipeline:
- EXCLUDE titles matching /atm/i  (ATMs mis-typed as Branches)
- EXCLUDE /quick\s*pay/i          (remittance centers)
- EXCLUDE /auto\s*lease/i         (car leasing centers)
- EXCLUDE /sales\s*center/i
- EXCLUDE /\bSSS\b/i              (self-service stations)
- EXCLUDE closed==1               (Al Deerah 202, temporarily closed)
- EXCLUDE "Najmat Al-Ahsaa Al-Mumayyaz - 652" (city=Hafouf, geocode error)
- MERGE (Ladies) with same-site main branch (proximity <=150m), keep ladies=true attr
- DEDUPE two record families ("#N - RIYADH" vs "Name - RIYADH - NNN") by coords ~100m + prefer numbered family (canonical branch numbers)
- Tag "(SAMBA)" as legacy Samba sites now operating as SNB
