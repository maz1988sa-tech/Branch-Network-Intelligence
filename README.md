# Riyad Bank — Competitive Branch Network Intelligence · Riyadh City

An executive geographic-intelligence platform comparing **Riyad Bank**'s Riyadh branch
network against **Al Rajhi Bank**, **SNB (Saudi National Bank)**, **Alinma Bank**,
**SAB (Saudi Awwal Bank)** and **BSF (Banque Saudi Fransi)**, and identifying
where to expand next.

## Open it

Double-click **`index.html`** — it runs entirely in the browser (any modern browser).
An internet connection is needed only for the basemap tiles; all branch data and
analytics are local to this folder.

## What's inside

| Tab | What it answers |
|-----|-----------------|
| **Overview** | Network totals, market share across the six banks, key insights, district watchlists (white space, unbanked, hot zones, strongholds) |
| **Explore** | Executive search (branch / district / street / code / bank / coordinates, Arabic & English), smart filters (district, status, proximity-radius) |
| **Analysis** | Coverage-radius circles (500 m – 10 km, per bank or all), strategic grid (white space · market gaps · Riyad advantage), competitive-density heat map, district choropleths |
| **Top 10** | Recommendation engine: ranked expansion districts with per-bank competitor mix and reasons, plus CSV export and a printable executive brief |

Click any branch for its full competitive dossier: nearest branch of **each**
competitor (distance, estimated drive time, direction), "is Riyad Bank within
500 m / 1 / 2 / 3 / 5 km" checklist, 2 km density, and a Google Maps link.
Selecting a branch draws its coverage ring and distance connectors on the map.

Each popup also carries an **estimated branch age**, derived from the banks' own
historical branch lists recovered from the Internet Archive — read it as a bounded
range, never an exact date: “≥ 23 yrs” (already listed in the oldest surviving
list), “≤ 16 yrs” (absent from that list, so opened later), or “12–15 yrs” (bounded
both sides). SNB is shown as *not established* because no NCB-era branch list
survives in the archive. Full method and per-branch evidence: the in-app
methodology window and `data_pipeline/age/age_audit.csv`.

**My-location button** (crosshair, top-right under the zoom control): like Google
Maps, it locates you with the browser's GPS/Wi-Fi position — gold pulsing dot +
accuracy circle — and answers *"which district am I standing in, and how far is
the nearest branch of each bank?"* One tap then filters the branches within 2 km
of where you stand. Requires the browser's location permission (asked once).

Branch cards always show their **full content — no scrollbars, nothing cut off**,
and they are **draggable**: grab a card anywhere (except its buttons) and drop it
wherever you like to see the map behind it. A card stays where you dropped it while
you pan or zoom, can never be dragged fully off the map, and returns to its pin the
next time you open it. On opening, cards automatically slide clear of the top bar
and the legend. The **legend folds away** — click its header to collapse or expand
it; the choice is remembered.

**Marker key:** circles = Riyad (blue) / Al Rajhi (orange) / SNB (green);
violet **squares** = Alinma; plum **diamonds** = SAB; sky-blue **rings** = BSF.
Shapes are a colorblind-safe secondary encoding (palette validated all-pairs
for protan/deutan/tritan on both surfaces).

## Data (validated 2026-07-11 · new banks 2026-07-22)

All branch locations come from the **banks' own official locators** — not from
public map POIs:

| Bank | Source | Validated branches (Riyadh city) |
|------|--------|-----------------------------|
| Riyad Bank | riyadbank.com locator API | **55** |
| Al Rajhi Bank | alrajhibank.com.sa locator API | **56** |
| SNB | alahli.com locator GraphQL | **115** (incl. tagged ex-Samba sites) |
| Alinma Bank | alinma.com locator API (`GetBranches`) | **33** (men/ladies rows merged) |
| SAB | sab.com `BranchLocator.json` (`Category=Branch`) | **34** |
| BSF | bsf.sa locator API (`Type=Branch`) | **23** |

**ATMs are excluded by construction** — each source exposes a branch/ATM type
field, and a second name-pattern pass removed 16 ATMs that SNB had mis-typed as
branches, QuickPay remittance centers (21), auto-lease/sales centers (4 SNB +
3 Alinma), self-service stations (2), one temporarily-closed branch, and records
with invalid coordinates. **Non-retail offices are also excluded**: BSF's corporate
banking group, finance center, SME center, business banking center and wealth-management
office (5). SNB's duplicate record families and ladies-section records were merged
(~45 folded); Alinma's separate men/ladies rows were merged with a ladies flag.
Branches were then assigned to the **188 official Riyadh districts** by
point-in-polygon; Diriyah/Kharj/Muzahmiyah (separate governorates) are excluded,
and airport/campus/rail sites are kept as tagged "special zones".

**Source authenticity note:** `alinmabank.com` was evaluated and **rejected** — it
is not an official Alinma Bank property (no link to alinma.com, non-corporate
markup). Only `alinma.com` data is used.

The full audit trail is in `data_pipeline/data_report.txt`, and the in-app
**"Data sources & validation methodology"** link documents every rule.

## Rebuilding the data

```
cd data_pipeline
python3 pipeline.py           # re-validates the saved raw pulls for Riyad/Rajhi/SNB
python3 pipeline_addbanks.py  # re-validates & appends Alinma/SAB/BSF from saved pulls
```

Branch ages (Internet Archive pipeline, all snapshots disk-cached in `age/cache/`):

```
cd data_pipeline/age
python3 discover.py && python3 collectors.py all && python3 matcher.py && python3 finalize.py
```

Each script's header comments contain the fetch commands (curl / in-page API calls)
for its bank sources — rerun those first to refresh the raw data, then the pipelines
regenerate `data/branches.js`.

## Files

```
index.html              the platform (open this)
assets/app.js           all analytics & UI logic (client-side only)
assets/styles.css       executive theme (palette CVD-validated, 6-bank)
assets/vendor/          Leaflet 1.9.4 + markercluster + heat (vendored)
data/branches.js        316 validated branches (6 banks)
data/districts.js       188 Riyadh districts (simplified boundaries)
data_pipeline/          validation pipelines + audit report + raw API pulls
data_pipeline/age/      branch-age pipeline (Wayback) + ages.json + age_audit.csv
```
