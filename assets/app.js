/* ═══════════════════════════════════════════════════════════════════════
   Riyad Bank · Competitive Branch Network Intelligence — Riyadh City
   Data: official bank locators (Riyad/Rajhi/SNB 2026-07-11; Alinma/SAB/BSF
   2026-07-22) + Riyadh district boundaries. All analytics run client-side.
   ═══════════════════════════════════════════════════════════════════════ */
(function () {
'use strict';

/* ── constants ─────────────────────────────────────────────────────── */
const BANKS = {
  riyad:  { label: 'Riyad Bank',    ar: 'بنك الرياض',           color: '#1259B8', dark: '#4C8DF5', shape: '' },
  rajhi:  { label: 'Al Rajhi Bank', ar: 'مصرف الراجحي',         color: '#DB6A04', dark: '#D97706', shape: '' },
  snb:    { label: 'SNB',           ar: 'البنك الأهلي السعودي',  color: '#158A57', dark: '#1FA167', shape: '' },
  alinma: { label: 'Alinma Bank',   ar: 'مصرف الإنماء',         color: '#8B5CF6', dark: '#8F6BF3', shape: 'sh-square' },
  sab:    { label: 'SAB',           ar: 'البنك السعودي الأول',   color: '#B85C93', dark: '#CB6FA8', shape: 'sh-diamond' },
  bsf:    { label: 'BSF',           ar: 'البنك السعودي الفرنسي', color: '#3E93D6', dark: '#3D97DE', shape: 'sh-ring' },
};
const BANK_KEYS = ['riyad', 'rajhi', 'snb', 'alinma', 'sab', 'bsf'];
const COMPETITORS = ['rajhi', 'snb', 'alinma', 'sab', 'bsf'];
const COL = { white: '#D97706', gap: '#64748B', adv: '#4C8DF5' };
const RADII = [0.5, 1, 2, 3, 5];               // competitive checklist radii (km)
const CLUSTER_OFF_ZOOM = 15;                   // markercluster disableClusteringAtZoom
const FETCH_DATE = '11–22 Jul 2026';
const NOW_YM = 2026 + 6 / 12;                  // Jul 2026, as decimal years
// earliest possible opening per bank heritage — an `omin` at this value means the
// archive trail runs out, not that the branch is known to be that old
const HERITAGE_FLOOR = { riyad: '1957-01', rajhi: '1988-01', snb: '1953-01',
                         alinma: '2009-06', sab: '1978-01', bsf: '1977-01' };
const CONF_META = {
  pre:      { label: 'Present in the earliest archived list', cls: 'c-pre' },
  anchored: { label: 'Narrow archival window',                cls: 'c-anch' },
  bounded:  { label: 'Bounded by archived lists',             cls: 'c-bnd' },
  unknown:  { label: 'No archival record',                    cls: 'c-unk' },
};

const B = window.BRANCHES, D = window.DISTRICTS;
const $  = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const fmt1 = (x) => (Math.round(x * 10) / 10).toLocaleString('en');
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

/* ── geometry ──────────────────────────────────────────────────────── */
function hav(a1, o1, a2, o2) {
  const R = 6371.0088, p1 = a1 * Math.PI / 180, p2 = a2 * Math.PI / 180;
  const dp = (a2 - a1) * Math.PI / 180, dl = (o2 - o1) * Math.PI / 180;
  const s = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(s));
}
function bearing(a1, o1, a2, o2) {
  const p1 = a1 * Math.PI / 180, p2 = a2 * Math.PI / 180, dl = (o2 - o1) * Math.PI / 180;
  const y = Math.sin(dl) * Math.cos(p2);
  const x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  return (Math.atan2(y, x) * 180 / Math.PI + 360) % 360;
}
const WINDS = ['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW'];
const ARROWS = ['↑','↗','↗','↗','→','↘','↘','↘','↓','↙','↙','↙','←','↖','↖','↖'];
function compass(deg) { const i = Math.round(deg / 22.5) % 16; return { txt: WINDS[i], arrow: ARROWS[i] }; }
function driveMin(km) { return Math.max(1, Math.round(km * 1.4 / 28 * 60)); } // 1.4 route factor, 28 km/h urban
function safeFly(latlng, zoom) {
  // Leaflet caches a 0×0 container size if the tab initialized while hidden;
  // flyTo then divides by it and throws NaN. Recompute, and fall back to setView.
  map.invalidateSize({ pan: false });
  try { map.flyTo(latlng, zoom, { duration: 0.8 }); }
  catch (e) { map.setView(latlng, zoom); }
}
/* ── branch age (archival estimate) ────────────────────────────────────
   est = {omin, omax, conf}: the branch is known to have existed by `omax`
   and cannot predate `omin`. Age is therefore a RANGE, never a single year. */
function ym(s) { const [y, m] = s.split('-').map(Number); return y + (m - 1) / 12; }
function ageInfo(b) {
  const e = b.est;
  if (!e || e.conf === 'unknown') return null;
  const ageMin = NOW_YM - ym(e.omax);          // existed by omax ⇒ at least this old
  const ageMax = NOW_YM - ym(e.omin);          // cannot predate omin ⇒ at most this old
  const openOld = e.omin === HERITAGE_FLOOR[b.bank];   // trail stops at the founding era
  const openNew = ageMin < 0.5;                        // no list newer than its first sighting
  let text, window_;
  if (openOld) {                    // known present early, could be much older
    text = `≥ ${Math.floor(ageMin)} yrs`;
    window_ = `operating since ${e.omax.slice(0, 4)} or earlier`;
  } else if (openNew) {             // known absent at omin, no later list to pin it
    text = `≤ ${Math.ceil(ageMax)} yrs`;
    window_ = `opened after ${e.omin.slice(0, 4)}`;
  } else if (Math.round(ageMin) === Math.round(ageMax)) {
    text = `~${Math.round(ageMin)} yrs`;
    window_ = `opened around ${e.omax.slice(0, 4)}`;
  } else {
    text = `${Math.floor(ageMin)}–${Math.ceil(ageMax)} yrs`;
    window_ = `opened between ${e.omin.slice(0, 4)} and ${e.omax.slice(0, 4)}`;
  }
  return { ageMin, ageMax, openOld, openNew, conf: e.conf, text, window: window_ };
}
function pointInRing(lat, lng, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const yi = ring[i][0], xi = ring[i][1], yj = ring[j][0], xj = ring[j][1];
    if ((xi > lng) !== (xj > lng) && lat < (yj - yi) * (lng - xi) / ((xj - xi) || 1e-12) + yi) inside = !inside;
  }
  return inside;
}

/* ── precomputed intelligence ──────────────────────────────────────── */
// nearest branch of each bank, for every branch
B.forEach((b) => {
  b.nearest = {};                 // bank -> {b, d}
  b.nearestSame = null;
  B.forEach((o) => {
    if (o === b) return;
    const d = hav(b.lat, b.lng, o.lat, o.lng);
    if (o.bank === b.bank) {
      if (!b.nearestSame || d < b.nearestSame.d) b.nearestSame = { b: o, d };
    } else {
      if (!b.nearest[o.bank] || d < b.nearest[o.bank].d) b.nearest[o.bank] = { b: o, d };
    }
  });
  b.density2 = B.filter((o) => o !== b && hav(b.lat, b.lng, o.lat, o.lng) <= 2).length;
  b.nearby1  = B.filter((o) => o !== b && hav(b.lat, b.lng, o.lat, o.lng) <= 1).length;
});

// district stats & strategic class
const DSTATS = {};
D.forEach((d) => {
  DSTATS[d.id] = { d, branches: [] };
  BANK_KEYS.forEach((k) => { DSTATS[d.id][k] = 0; });
});
B.forEach((b) => {
  if (DSTATS[b.district_id]) { DSTATS[b.district_id][b.bank]++; DSTATS[b.district_id].branches.push(b); }
});
Object.values(DSTATS).forEach((s) => {
  const r = s.riyad, c = COMPETITORS.reduce((t, k) => t + s[k], 0);
  s.comp = c; s.total = r + c;
  s.cls = (r === 0 && c === 0) ? 'unbanked'
        : (r === 0)            ? 'whitespace'
        : (c === 0)            ? 'exclusive'
        : (r >= c)             ? 'stronghold'
        : (c >= 2 * r)         ? 'dominated'
        :                        'contested';
});
const CLS_META = {
  whitespace: { label: 'White space — competitors only', color: '#D97706' },
  dominated:  { label: 'Competitor-dominated',           color: '#E2A33C' },
  contested:  { label: 'Contested',                      color: '#93A8C4' },
  stronghold: { label: 'Riyad Bank stronghold',          color: '#2F6FCC' },
  exclusive:  { label: 'Riyad Bank exclusive',           color: '#123B7A' },
  unbanked:   { label: 'Unbanked — no branches',         color: '#64748B' },
};

// nearest Riyad Bank branch from each district centroid
const riyadBranches = B.filter((b) => b.bank === 'riyad');
Object.values(DSTATS).forEach((s) => {
  let best = null;
  riyadBranches.forEach((rb) => {
    const d = hav(s.d.c[0], s.d.c[1], rb.lat, rb.lng);
    if (!best || d < best.d) best = { b: rb, d };
  });
  s.nearestRiyad = best;
  s.nearComp = B.filter((b) => b.bank !== 'riyad' && hav(s.d.c[0], s.d.c[1], b.lat, b.lng) <= 2.5).length;
});

// recommendation engine — competitor-validated white space first
const RECS = Object.values(DSTATS)
  .filter((s) => s.cls === 'whitespace')
  .map((s) => {
    // demand proxy (competitors in district) dominates; coverage gap & catchment
    // context are tie-breakers, so remote sparse districts can't outrank proven hubs
    const gapKm = Math.min(s.nearestRiyad ? s.nearestRiyad.d : 6, 6);
    s.score = s.comp * 14 + s.nearComp * 2.5 + gapKm * 2.5 + Math.min(s.d.area, 12) * 0.5;
    return s;
  })
  .sort((a, b) => b.score - a.score)
  .slice(0, 10);
const maxScore = RECS.length ? RECS[0].score : 1;

const UNBANKED = Object.values(DSTATS).filter((s) => s.cls === 'unbanked')
  .sort((a, b) => b.d.area - a.d.area);

/* ── map init ──────────────────────────────────────────────────────── */
const map = L.map('map', { zoomControl: false, minZoom: 9.5, zoomSnap: 0.5 }).setView([24.713, 46.70], 11);
// Heal Leaflet if the page booted in a hidden/zero-size tab (e.g. Safari
// background tab): recompute the cached size whenever the container resizes.
new ResizeObserver(() => {
  if (document.getElementById('map').clientWidth > 0) map.invalidateSize({ pan: false });
}).observe(document.getElementById('map'));
// ResizeObserver only fires at a rendering opportunity, which a background tab
// never gets — pair it with plain events so the map heals however it is revealed.
['resize', 'load', 'pageshow', 'focus'].forEach((ev) =>
  window.addEventListener(ev, () => map.invalidateSize({ pan: false })));
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) setTimeout(() => map.invalidateSize({ pan: false }), 60);
});
L.control.zoom({ position: 'topright' }).addTo(map);
L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);

const BASEMAPS = {
  light: L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png',
    { attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a> &copy; <a href="https://carto.com/">CARTO</a>', maxZoom: 20 }),
  dark: L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
    { attribution: '&copy; OSM &copy; CARTO', maxZoom: 20 }),
  osm: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    { attribution: '&copy; OpenStreetMap contributors', maxZoom: 19 }),
  sat: L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    { attribution: 'Imagery &copy; Esri', maxZoom: 19 }),
};
let curBase = BASEMAPS.light.addTo(map);
$('#basemap').addEventListener('change', (e) => {
  map.removeLayer(curBase); curBase = BASEMAPS[e.target.value].addTo(map);
});

map.on('popupclose', () => selLayer.clearLayers());
map.createPane('districtPane').style.zIndex = 350;
map.createPane('gridPane').style.zIndex = 360;
map.createPane('coveragePane').style.zIndex = 380;
map.createPane('connectPane').style.zIndex = 640;

/* ── state ─────────────────────────────────────────────────────────── */
const state = {
  banks: { riyad: true, rajhi: true, snb: true, alinma: true, sab: true, bsf: true },
  district: '', status: '',
  prox: null, proxR: 2, proxPicking: false,
  cluster: true,
  covBank: '', covR: 2,
  grid: { white: false, gap: false, adv: false, r: 1.5 },
  heat: false, choro: 'class',
  selected: null,
};

/* ── filtering ─────────────────────────────────────────────────────── */
function passFilters(b) {
  if (!state.banks[b.bank]) return false;
  if (state.district && String(b.district_id) !== state.district) return false;
  if (state.status) {
    if (state.status === 'ladies') { if (!b.ladies) return false; }
    else if (state.status === 'ex-Samba') { if (b.tag !== 'ex-Samba') return false; }
    else if (state.status === 'special') { if (!b.special) return false; }
    else if (b.btype !== state.status) return false;
  }
  if (state.prox && hav(b.lat, b.lng, state.prox[0], state.prox[1]) > state.proxR) return false;
  return true;
}
const visible = () => B.filter(passFilters);

/* ── markers ───────────────────────────────────────────────────────── */
function mkRadius() { const z = map.getZoom(); return z <= 11 ? 6 : z <= 12 ? 7 : z <= 13 ? 8 : 9; }
function mkIcon(b) {
  const r = mkRadius();
  const bk = BANKS[b.bank];
  const style = bk.shape === 'sh-ring'
    ? `width:${r * 2}px;height:${r * 2}px;background:#fff;border:${Math.max(3, Math.round(r * 0.62))}px solid ${bk.color}`
    : `width:${r * 2}px;height:${r * 2}px;background:${bk.color}`;
  return L.divIcon({
    className: '', iconSize: [r * 2, r * 2], iconAnchor: [r, r],
    html: `<div class="branch-icon ${bk.shape}" style="${style}"></div>`,
  });
}
function clusterIcon(bank) {
  return (cluster) => {
    const n = cluster.getChildCount();
    const s = n < 10 ? 30 : n < 25 ? 36 : 43;
    return L.divIcon({
      html: `<div class="cluster ${n >= 25 ? 'big' : ''}" style="width:${s}px;height:${s}px;background:${BANKS[bank].color}">${n}</div>`,
      className: '', iconSize: [s, s],
    });
  };
}
const groups = {};   // bank -> {cluster, plain}
BANK_KEYS.forEach((k) => {
  groups[k] = {
    cluster: L.markerClusterGroup({
      maxClusterRadius: 46, disableClusteringAtZoom: CLUSTER_OFF_ZOOM, showCoverageOnHover: false,
      spiderfyOnMaxZoom: true, iconCreateFunction: clusterIcon(k),
    }),
    plain: L.layerGroup(),
  };
});

/* Popups always show their FULL content — never scrolled, never truncated. To
   keep the map readable behind them they are draggable: grab the card and drop
   it anywhere. Leaflet's own autoPan is animated (and unreliable), so the
   opening nudge that clears the top bar is done here, instantly. */
const POPUP_PAD = { top: 58, bottom: 24, side: 12 };   // top clears the map top bar
const POPUP_OFFSET = [0, 7];                           // Leaflet's default anchor offset
function popupOpts(extra) {
  return Object.assign({ maxWidth: 300, autoPan: false, keepInView: false,
                         offset: POPUP_OFFSET.slice() }, extra || {});
}
function fitPopupInView(p) {
  const el = p && p._container;
  if (!el) return;
  const m = map.getContainer().getBoundingClientRect();
  const r = el.getBoundingClientRect();
  const top = m.top + POPUP_PAD.top, bottom = m.bottom - POPUP_PAD.bottom;
  const left = m.left + POPUP_PAD.side, right = m.right - POPUP_PAD.side;
  let dx = 0, dy = 0;
  // a card taller than the free space is pinned by its header, not its footer,
  // so the branch name stays visible and the rest simply runs down the map
  if (r.height > bottom - top || r.top < top) dy = r.top - top;
  else if (r.bottom > bottom) dy = r.bottom - bottom;
  if (r.width > right - left || r.left < left) dx = r.left - left;
  else if (r.right > right) dx = r.right - right;
  if (dx || dy) map.panBy([dx, dy], { animate: false });

  // The map pane carries a CSS transform, which traps the popup pane in its own
  // stacking context — so a card CANNOT be painted above the legend box. Slide it
  // clear of the legend instead (only if there is room on the left).
  const leg = $('#legend');
  if (!leg) return;
  const lr = leg.getBoundingClientRect(), r2 = el.getBoundingClientRect();
  const hits = !(r2.right <= lr.left || lr.right <= r2.left || r2.bottom <= lr.top || lr.bottom <= r2.top);
  if (!hits) return;
  const shift = Math.min(r2.right - (lr.left - 10), Math.max(0, r2.left - left));
  if (shift > 0) map.panBy([shift, 0], { animate: false });
}

/* drag & drop: the offset is stored on the popup, so the card keeps the place
   you dropped it in while the map is panned or zoomed */
function makePopupDraggable(p) {
  const el = p && p._container;
  if (!el || el._ppDrag) return;
  el._ppDrag = true;
  const KEEP = { x: 140, y: 56 };     // never let the card leave the map entirely
  let id = null, sx = 0, sy = 0, ox = 0, oy = 0, r0 = null;
  el.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0) return;
    if (ev.target.closest('a, button, input, select, .leaflet-popup-close-button')) return;
    const off = L.point(p.options.offset);
    id = ev.pointerId; sx = ev.clientX; sy = ev.clientY; ox = off.x; oy = off.y;
    r0 = el.getBoundingClientRect();
    el.classList.add('pp-dragging');
    try { el.setPointerCapture(id); } catch (e) { /* older engines */ }
    ev.preventDefault();
  });
  el.addEventListener('pointermove', (ev) => {
    if (id === null || ev.pointerId !== id) return;
    const m = map.getContainer().getBoundingClientRect();
    // clamp so a grabbable strip always stays on the map — a dropped card can
    // never end up under the sidebar or clipped away at an edge
    const dx = Math.max((m.left + KEEP.x) - r0.right, Math.min((m.right - KEEP.x) - r0.left, ev.clientX - sx));
    const dy = Math.max((m.top + KEEP.y) - r0.bottom, Math.min((m.bottom - KEEP.y) - r0.top, ev.clientY - sy));
    // offset.x grows to the right, offset.y grows downward — same axes as the pointer
    p.options.offset = L.point(ox + dx, oy + dy);
    el.classList.add('pp-moved');
    p._updatePosition();
  });
  const end = (ev) => {
    if (id === null || (ev && ev.pointerId !== id)) return;
    try { el.releasePointerCapture(id); } catch (e) { /* ignore */ }
    id = null;
    el.classList.remove('pp-dragging');
  };
  el.addEventListener('pointerup', end);
  el.addEventListener('pointercancel', end);
}

map.on('popupopen', (e) => {
  e.popup.options.offset = POPUP_OFFSET.slice();   // every open starts on its pin
  if (e.popup._container) e.popup._container.classList.remove('pp-moved');
  e.popup._updatePosition();
  fitPopupInView(e.popup);
  makePopupDraggable(e.popup);
});
function popupHTML(b) {
  const bk = BANKS[b.bank];
  const gm = `https://www.google.com/maps?q=${b.lat},${b.lng}`;
  const tags = [];
  if (b.btype && b.btype !== 'Branch') tags.push(b.btype);
  if (b.ladies) tags.push('Ladies section');
  if (b.tag) tags.push(b.tag);
  if (b.special) tags.push('Special zone');
  if (b.code) tags.push('Code ' + b.code);

  let compRows = '', checks = '';
  if (b.bank === 'riyad') {
    COMPETITORS
      .map((ck) => ({ ck, n: b.nearest[ck] }))
      .filter((x) => x.n)
      .sort((a, z) => a.n.d - z.n.d)
      .forEach(({ ck, n }) => {
        const c = compass(bearing(b.lat, b.lng, n.b.lat, n.b.lng));
        compRows += `<div class="pp-kv"><span class="k">${esc(BANKS[ck].label)}</span>
          <span class="v">${fmt1(n.d)} km · ~${driveMin(n.d)} min · ${c.txt} ${c.arrow} <span style="font-weight:500;color:#5a6b85">· ${esc(n.b.name)}</span></span></div>`;
      });
    compRows = `<div class="pp-kv" style="margin-bottom:2px"><span class="k" style="font-size:10.5px">Nearest branch of each competitor</span></div>` + compRows;
  } else {
    const n = b.nearest.riyad;
    if (n) {
      const c = compass(bearing(b.lat, b.lng, n.b.lat, n.b.lng));
      compRows = `<div class="pp-kv"><span class="k">Nearest Riyad Bank</span>
        <span class="v">${fmt1(n.d)} km · ~${driveMin(n.d)} min · ${c.txt} ${c.arrow}</span></div>
        <div class="pp-kv"><span class="k"></span><span class="v" style="font-weight:500;color:#5a6b85">${esc(n.b.name)}</span></div>`;
      checks = `<div class="pp-checks">` + RADII.map((r) =>
        `<span class="${n.d <= r ? 'yes' : 'no'}">${r < 1 ? r * 1000 + ' m' : r + ' km'} ${n.d <= r ? '✓' : '✗'}</span>`).join('') + `</div>
        <div class="pp-kv" style="margin-top:3px"><span class="k" style="font-size:10.5px">Riyad Bank within radius?</span></div>`;
    }
  }
  const nc = nearestAny(b);
  const dens = b.density2 >= 8 ? 'High' : b.density2 >= 4 ? 'Medium' : b.density2 >= 1 ? 'Low' : 'None';
  return `
    <div class="pp-grip">drag to move</div>
    <div class="pp-bank"><span class="dot" style="background:${bk.color}"></span>${esc(bk.label)}</div>
    <div style="font-weight:650;margin-top:3px">${esc(b.name)}${b.name_ar ? ` <span dir="rtl" style="color:#5a6b85;font-weight:500">· ${esc(b.name_ar)}</span>` : ''}</div>
    ${tags.length ? `<div class="pp-tags">${tags.map((t) => `<span class="pp-tag">${esc(t)}</span>`).join('')}</div>` : ''}
    <div class="pp-sec">
      <div class="pp-kv"><span class="k">District</span><span class="v">${esc(b.district)}${b.district_ar ? ` <span dir="rtl">· ${esc(b.district_ar)}</span>` : ''}</span></div>
      ${b.addr ? `<div class="pp-kv"><span class="k">Street</span><span class="v">${esc(b.addr)}</span></div>` : ''}
      ${b.phone ? `<div class="pp-kv"><span class="k">Phone</span><span class="v">${esc(b.phone)}</span></div>` : ''}
      <div class="pp-kv"><span class="k">Coordinates</span><span class="v">${b.lat.toFixed(5)}, ${b.lng.toFixed(5)}</span></div>
      ${(() => { const a = ageInfo(b); return a
        ? `<div class="pp-kv"><span class="k">Estimated age</span><span class="v">${a.text}
             <span class="pp-conf ${a.conf}" title="${esc(CONF_META[a.conf].label)}">${esc(a.window)}</span></span></div>`
        : `<div class="pp-kv"><span class="k">Estimated age</span><span class="v" style="color:#6C7F9E">not established — no archived list for this bank</span></div>`; })()}
    </div>
    <div class="pp-sec"><div class="t">Competitive position</div>
      <div class="pp-kv"><span class="k">Nearest competitor</span>
        <span class="v">${nc ? `${fmt1(nc.d)} km — ${esc(BANKS[nc.b.bank].label)}` : '—'}</span></div>
      ${compRows}${checks}
      <div class="pp-kv"><span class="k">Density (2 km, all banks)</span><span class="v">${b.density2} branches — ${dens}</span></div>
      <div class="pp-kv"><span class="k">Nearby (1 km)</span><span class="v">${b.nearby1} branch${b.nearby1 === 1 ? '' : 'es'}</span></div>
      <div class="pp-kv"><span class="k">Coverage radius shown</span><span class="v">${state.covBank ? state.covR + ' km' : 'off'}</span></div>
    </div>
    <div class="pp-actions">
      <a href="${gm}" target="_blank" rel="noopener">Google Maps ↗</a>
      <button onclick="APP.focusBranch(${b.id})">Analyze ⊚</button>
    </div>`;
}
function nearestAny(b) {
  let best = null;
  Object.values(b.nearest).forEach((n) => { if (!best || n.d < best.d) best = n; });
  return best;
}

function rebuildMarkers() {
  BANK_KEYS.forEach((k) => {
    groups[k].cluster.clearLayers(); groups[k].plain.clearLayers();
    map.removeLayer(groups[k].cluster); map.removeLayer(groups[k].plain);
  });
  const vis = visible();
  vis.forEach((b) => {
    const m = L.marker([b.lat, b.lng], { icon: mkIcon(b) });
    m.bindPopup(() => popupHTML(b), popupOpts());
    m.on('click', () => selectBranch(b, false));
    b._marker = m;
    groups[b.bank][state.cluster ? 'cluster' : 'plain'].addLayer(m);
  });
  BANK_KEYS.forEach((k) => { if (state.banks[k]) map.addLayer(groups[k][state.cluster ? 'cluster' : 'plain']); });
  updateChips(vis);
  renderCoverage();
}
map.on('zoomend', () => { // resize plain markers with zoom
  if (!state.cluster) rebuildMarkers();
});

function updateChips(vis) {
  $$('.bank-chip').forEach((ch) => {
    const k = ch.dataset.bank;
    ch.querySelector('b').textContent = vis.filter((b) => b.bank === k).length;
    ch.classList.toggle('on', state.banks[k]);
  });
}

/* ── selection: connectors + coverage ring ─────────────────────────── */
const selLayer = L.layerGroup([], { pane: 'connectPane' }).addTo(map);
function selectBranch(b, fly) {
  state.selected = b;
  selLayer.clearLayers();
  // coverage ring for the selected branch
  L.circle([b.lat, b.lng], { radius: state.covR * 1000, pane: 'coveragePane',
    color: BANKS[b.bank].color, weight: 1.4, dashArray: '5 5', fillColor: BANKS[b.bank].color, fillOpacity: 0.06 }).addTo(selLayer);
  // connectors to nearest relevant branches
  const targets = b.bank === 'riyad'
    ? COMPETITORS.map((k) => b.nearest[k]).filter(Boolean)
    : [b.nearest.riyad].filter(Boolean);
  targets.forEach((n) => {
    L.polyline([[b.lat, b.lng], [n.b.lat, n.b.lng]], { pane: 'connectPane',
      color: BANKS[n.b.bank].color, weight: 2.2, dashArray: '6 6', opacity: 0.9 }).addTo(selLayer);
    const mid = [(b.lat + n.b.lat) / 2, (b.lng + n.b.lng) / 2];
    L.marker(mid, { pane: 'connectPane', interactive: false, icon: L.divIcon({
      className: '', html: `<div class="dist-label">${fmt1(n.d)} km · ${driveMin(n.d)} min</div>`, iconSize: [0, 0] }) }).addTo(selLayer);
  });
  renderSelectedCard(b);
  if (fly) {
    let done = false;
    const reveal = () => {
      if (done) return;
      done = true;
      openBranchPopup(b);
    };
    map.once('moveend', reveal);
    safeFly([b.lat, b.lng], Math.max(map.getZoom(), 14));
    setTimeout(reveal, 1100);                 // in case no movement was needed
  }
}
// A marker held inside a cluster is not on the map, so openPopup() would silently
// do nothing — markercluster has to expand/zoom to it first.
function openBranchPopup(b) {
  if (!b._marker) return;
  if (map.hasLayer(b._marker)) { b._marker.openPopup(); return; }
  const grp = groups[b.bank][state.cluster ? 'cluster' : 'plain'];
  // Jump (no animation) past the clustering threshold so the marker is really on
  // the map — relying on zoomToShowLayer's animation alone can leave it hidden.
  map.setView([b.lat, b.lng], Math.max(map.getZoom(), CLUSTER_OFF_ZOOM), { animate: false });
  if (map.hasLayer(b._marker)) { b._marker.openPopup(); return; }
  if (grp && typeof grp.zoomToShowLayer === 'function') {
    grp.zoomToShowLayer(b._marker, () => b._marker.openPopup());
  } else {
    b._marker.openPopup();
  }
}
function renderSelectedCard(b) {
  const bk = BANKS[b.bank];
  const rows = [];
  if (b.bank === 'riyad') {
    COMPETITORS.forEach((k) => { const n = b.nearest[k]; if (n)
      rows.push(`<div class="krow"><span class="k">Nearest ${esc(BANKS[k].label)}</span><span>${fmt1(n.d)} km · ${esc(n.b.name)}</span></div>`); });
    if (b.nearestSame) rows.push(`<div class="krow"><span class="k">Nearest own branch</span><span>${fmt1(b.nearestSame.d)} km · ${esc(b.nearestSame.b.name)}</span></div>`);
  } else {
    const n = b.nearest.riyad;
    if (n) {
      rows.push(`<div class="krow"><span class="k">Nearest Riyad Bank</span><span>${fmt1(n.d)} km · ${esc(n.b.name)}</span></div>`);
      rows.push(`<div class="checks">` + RADII.map((r) =>
        `<span class="${n.d <= r ? 'yes' : 'no'}">${r < 1 ? r * 1000 + ' m' : r + ' km'} ${n.d <= r ? '✓ covered' : '✗ absent'}</span>`).join('') + `</div>`);
    }
  }
  $('#selected-card').hidden = false;
  $('#selected-body').innerHTML = `
    <div class="bank-line"><span class="dot" style="width:10px;height:10px;border-radius:50%;background:${bk.dark}"></span>
      ${esc(b.name)}</div>
    <div class="meta">${esc(bk.label)} · ${esc(b.district)} · density (2 km): <b>${b.density2}</b> branches</div>
    <div class="klist">${rows.join('')}</div>`;
}
window.APP = { focusBranch: (id) => { const b = B.find((x) => x.id === id); if (b) selectBranch(b, true); }, _map: null };

/* ── coverage circles layer ────────────────────────────────────────── */
const covLayer = L.layerGroup([], { pane: 'coveragePane' }).addTo(map);
function renderCoverage() {
  covLayer.clearLayers();
  if (!state.covBank) return;
  const banks = state.covBank === 'all' ? BANK_KEYS : [state.covBank];
  visible().filter((b) => banks.includes(b.bank)).forEach((b) => {
    L.circle([b.lat, b.lng], { radius: state.covR * 1000, pane: 'coveragePane',
      color: BANKS[b.bank].color, weight: 0.9, opacity: 0.55,
      fillColor: BANKS[b.bank].color, fillOpacity: 0.07 }).addTo(covLayer);
  });
}

/* ── district layer (borders + choropleth) ─────────────────────────── */
const distLayer = L.layerGroup([], { pane: 'districtPane' }).addTo(map);
function choroColor(s) {
  if (state.choro === 'class') return CLS_META[s.cls].color;
  if (state.choro === 'comp') {
    const c = s.comp;
    return c === 0 ? '#E3E9F0' : c <= 2 ? '#F5D9A8' : c <= 4 ? '#EBAE55' : c <= 7 ? '#D97706' : '#A84E04';
  }
  if (state.choro === 'share') {
    if (s.total === 0) return '#E3E9F0';
    const sh = s.riyad / s.total;
    return sh === 0 ? '#F3C98B' : sh < 0.34 ? '#B9CDE8' : sh < 0.67 ? '#6E9BD8' : '#2F6FCC';
  }
  return 'transparent';
}
function renderDistricts() {
  distLayer.clearLayers();
  if (!$('#dist-borders').checked) { renderChoroLegend(); return; }
  D.forEach((d) => {
    const s = DSTATS[d.id];
    const fill = state.choro ? choroColor(s) : 'transparent';
    const poly = L.polygon(d.rings, {
      pane: 'districtPane', color: '#8AA0BC', weight: 0.8, opacity: 0.5,
      fillColor: fill, fillOpacity: state.choro ? 0.34 : 0,
    }).addTo(distLayer);
    const counts = BANK_KEYS
      .filter((k) => k === 'riyad' || s[k] > 0)
      .map((k) => `<span style="color:${BANKS[k].color}">■</span> ${esc(BANKS[k].label.replace(' Bank', ''))} ${s[k]}`)
      .join(' &nbsp;');
    poly.bindTooltip(
      `<b>${esc(d.en)}</b> · <span dir="rtl">${esc(d.ar)}</span><br>` + counts +
      (state.choro === 'class' ? `<br><i>${CLS_META[s.cls].label}</i>` : ''),
      { sticky: true, className: 'district-tip', direction: 'top' });
    poly.on('click', () => zoomDistrict(d.id));
  });
  renderChoroLegend();
}
function renderChoroLegend() {
  const el = $('#choro-legend'); const ex = $('#leg-extra');
  let html = '';
  if (state.choro === 'class') {
    html = Object.entries(CLS_META).map(([k, m]) =>
      `<div class="leg-row"><span class="sq" style="background:${m.color};opacity:.75"></span>${m.label} <b style="margin-left:auto">${Object.values(DSTATS).filter((s) => s.cls === k).length}</b></div>`).join('');
  } else if (state.choro === 'comp') {
    html = `<div class="leg-row"><span class="sq" style="background:#E3E9F0"></span>0 competitors</div>
      <div class="leg-row"><span class="sq" style="background:#F5D9A8"></span>1–2</div>
      <div class="leg-row"><span class="sq" style="background:#EBAE55"></span>3–4</div>
      <div class="leg-row"><span class="sq" style="background:#D97706"></span>5–7</div>
      <div class="leg-row"><span class="sq" style="background:#A84E04"></span>8+</div>`;
  } else if (state.choro === 'share') {
    html = `<div class="leg-row"><span class="sq" style="background:#F3C98B"></span>0% Riyad Bank</div>
      <div class="leg-row"><span class="sq" style="background:#B9CDE8"></span>&lt;34%</div>
      <div class="leg-row"><span class="sq" style="background:#6E9BD8"></span>34–66%</div>
      <div class="leg-row"><span class="sq" style="background:#2F6FCC"></span>≥67%</div>
      <div class="leg-row"><span class="sq" style="background:#E3E9F0"></span>No branches</div>`;
  }
  el.innerHTML = html;
  // mirror active overlays into map legend
  let extra = '';
  if (state.choro === 'class' && $('#dist-borders').checked) extra += `<div class="leg-title" style="margin-top:7px">Districts</div>` +
    Object.values(CLS_META).map((m) => `<div class="leg-row"><span class="sq" style="background:${m.color};opacity:.7"></span>${m.label}</div>`).join('');
  if (state.grid.white) extra += `<div class="leg-row"><span class="sq" style="background:${COL.white};opacity:.75"></span>White space (grid)</div>`;
  if (state.grid.gap) extra += `<div class="leg-row"><span class="sq" style="background:${COL.gap};opacity:.75"></span>Market gap (grid)</div>`;
  if (state.grid.adv) extra += `<div class="leg-row"><span class="sq" style="background:${COL.adv};opacity:.75"></span>Riyad advantage (grid)</div>`;
  ex.innerHTML = extra;
}
function zoomDistrict(id) {
  const d = D.find((x) => x.id === id); if (!d) return;
  map.flyToBounds(L.polygon(d.rings).getBounds().pad(0.15), { duration: 0.7 });
}

/* ── strategic grid (white space / gaps / advantage) ───────────────── */
const CELL = 0.7; // km
let gridCells = null;
function buildGrid() {
  const lats = D.flatMap((d) => d.rings.flatMap((r) => r.map((p) => p[0])));
  const lngs = D.flatMap((d) => d.rings.flatMap((r) => r.map((p) => p[1])));
  const la0 = Math.min(...lats), la1 = Math.max(...lats), lo0 = Math.min(...lngs), lo1 = Math.max(...lngs);
  const dLat = CELL / 110.57, dLng = CELL / (111.32 * Math.cos(24.7 * Math.PI / 180));
  // district bbox index
  const idx = D.map((d) => ({ d,
    la0: Math.min(...d.rings.flatMap((r) => r.map((p) => p[0]))), la1: Math.max(...d.rings.flatMap((r) => r.map((p) => p[0]))),
    lo0: Math.min(...d.rings.flatMap((r) => r.map((p) => p[1]))), lo1: Math.max(...d.rings.flatMap((r) => r.map((p) => p[1]))) }));
  gridCells = [];
  for (let la = la0; la < la1; la += dLat) {
    for (let lo = lo0; lo < lo1; lo += dLng) {
      const cy = la + dLat / 2, cx = lo + dLng / 2;
      let inside = false;
      for (const e of idx) {
        if (cy < e.la0 || cy > e.la1 || cx < e.lo0 || cx > e.lo1) continue;
        if (e.d.rings.some((r) => pointInRing(cy, cx, r))) { inside = true; break; }
      }
      if (inside) gridCells.push({ la, lo, la2: la + dLat, lo2: lo + dLng, cy, cx });
    }
  }
  // min distance per bank for every cell
  const byBank = {};
  BANK_KEYS.forEach((k) => { byBank[k] = []; });
  B.forEach((b) => byBank[b.bank].push(b));
  gridCells.forEach((c) => {
    c.d = {};
    BANK_KEYS.forEach((k) => {
      let m = 99;
      byBank[k].forEach((b) => { const dd = hav(c.cy, c.cx, b.lat, b.lng); if (dd < m) m = dd; });
      c.d[k] = m;
    });
  });
}
const gridLayer = L.layerGroup([], { pane: 'gridPane' }).addTo(map);
function renderGrid() {
  gridLayer.clearLayers();
  const g = state.grid;
  if (!g.white && !g.gap && !g.adv) { $('#g-stats').textContent = ''; renderChoroLegend(); return; }
  if (!gridCells) buildGrid();
  const R = g.r;
  const rects = { white: [], gap: [], adv: [] };
  gridCells.forEach((c) => {
    const dr = c.d.riyad;
    const compIn = COMPETITORS.some((k) => c.d[k] <= R);
    let cls = null;
    if (dr > R && compIn) cls = 'white';
    else if (dr > R && !compIn) cls = 'gap';
    else if (dr <= R && !compIn) cls = 'adv';
    if (cls) rects[cls].push([[c.la, c.lo], [c.la2, c.lo], [c.la2, c.lo2], [c.la, c.lo2]]);
  });
  const opts = (color) => ({ pane: 'gridPane', stroke: false, fillColor: color, fillOpacity: 0.38, interactive: false });
  if (g.white && rects.white.length) L.polygon(rects.white, opts(COL.white)).addTo(gridLayer);
  if (g.gap && rects.gap.length) L.polygon(rects.gap, opts(COL.gap)).addTo(gridLayer);
  if (g.adv && rects.adv.length) L.polygon(rects.adv, opts(COL.adv)).addTo(gridLayer);
  const km2 = (n) => fmt1(n * CELL * CELL);
  const parts = [];
  if (g.white) parts.push(`white space ≈ <b>${km2(rects.white.length)} km²</b>`);
  if (g.gap) parts.push(`market gaps ≈ <b>${km2(rects.gap.length)} km²</b>`);
  if (g.adv) parts.push(`Riyad advantage ≈ <b>${km2(rects.adv.length)} km²</b>`);
  $('#g-stats').innerHTML = `At ${R < 1 ? R * 1000 + ' m' : R + ' km'} service radius: ` + parts.join(' · ') +
    (g.gap ? `<br><span style="color:var(--ink3)">market-gap area spans the full municipal districts, incl. peripheral/desert zones</span>` : '');
  renderChoroLegend();
}

/* ── heat map ──────────────────────────────────────────────────────── */
let heatLayer = null;
function renderHeat() {
  if (heatLayer) { map.removeLayer(heatLayer); heatLayer = null; }
  $('#heat-legend').hidden = !state.heat;
  if (!state.heat) return;
  heatLayer = L.heatLayer(B.map((b) => [b.lat, b.lng, 1]), {
    radius: 30, blur: 22, maxZoom: 13, max: 2.6,
    gradient: { 0.0: 'rgba(255,247,222,0)', 0.35: 'rgba(253,230,138,0.75)', 0.6: '#F59E0B', 0.82: '#E2543E', 1: '#B91C1C' },
  }).addTo(map);
}

/* ── proximity picker ──────────────────────────────────────────────── */
const proxLayer = L.layerGroup().addTo(map);
map.on('click', (e) => {
  if (!state.proxPicking) return;
  state.prox = [e.latlng.lat, e.latlng.lng];
  state.proxPicking = false;
  $('#prox-btn').classList.remove('on');
  drawProx(); rebuildMarkers(); refreshSearch();
});
function drawProx() {
  proxLayer.clearLayers();
  if (!state.prox) { $('#prox-state').textContent = 'Inactive — all branches shown.'; return; }
  L.circle(state.prox, { radius: state.proxR * 1000, color: '#C9A227', weight: 1.6, dashArray: '4 5', fillColor: '#C9A227', fillOpacity: 0.07 }).addTo(proxLayer);
  L.circleMarker(state.prox, { radius: 5, color: '#C9A227', fillColor: '#C9A227', fillOpacity: 1 }).addTo(proxLayer);
  const n = visible().length;
  $('#prox-state').innerHTML = `Active: <b>${n}</b> branches within <b>${state.proxR} km</b> of the marked point. <button class="linklike" id="prox-clear">clear</button>`;
  $('#prox-clear').onclick = () => { state.prox = null; drawProx(); rebuildMarkers(); refreshSearch(); };
}

/* ── my location (Google-Maps-style locate button) ─────────────────── */
const locLayer = L.layerGroup([], { pane: 'connectPane' }).addTo(map);
let locBtn = null, locWatchdog = null;

const LocateControl = L.Control.extend({
  options: { position: 'topright' },
  onAdd() {
    const div = L.DomUtil.create('div', 'leaflet-bar locate-ctl');
    locBtn = L.DomUtil.create('a', '', div);
    locBtn.href = '#'; locBtn.title = 'My location — locate me on the map';
    locBtn.setAttribute('role', 'button');
    locBtn.innerHTML = `<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">
      <circle cx="12" cy="12" r="3.2" fill="currentColor"/>
      <path d="M12 2v3.2M12 18.8V22M2 12h3.2M18.8 12H22" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>
      <circle cx="12" cy="12" r="7.2" fill="none" stroke="currentColor" stroke-width="2"/></svg>`;
    L.DomEvent.on(locBtn, 'click', (e) => { L.DomEvent.stop(e); locateMe(); });
    L.DomEvent.disableClickPropagation(div);
    return div;
  },
});
map.addControl(new LocateControl());

function locateMe() {
  if (!('geolocation' in navigator)) {
    locFail('This browser does not support location. Use a current version of Safari/Chrome/Edge.'); return;
  }
  locBtn.classList.add('locating');
  clearTimeout(locWatchdog);
  locWatchdog = setTimeout(() => locBtn.classList.remove('locating'), 16000); // UI never sticks
  navigator.geolocation.getCurrentPosition(locFound, (err) => {
    const msgs = {
      1: 'Location permission was denied. Allow location access for this page in the browser prompt (or the browser’s site settings) and try again.',
      2: 'Your position could not be determined (no GPS/Wi-Fi fix). Try again near a window or with Wi-Fi on.',
      3: 'Locating timed out. Try again.',
    };
    let m = msgs[err.code] || 'Could not get your location.';
    if (!window.isSecureContext) m += ' Note: this page is not in a secure context — open the platform via its local address or double-click index.html directly.';
    locFail(m);
  }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 });
}

function locFound(pos) {
  clearTimeout(locWatchdog);
  locBtn.classList.remove('locating');
  const la = pos.coords.latitude, lo = pos.coords.longitude, acc = Math.round(pos.coords.accuracy || 0);
  locLayer.clearLayers();
  if (acc > 0 && acc < 4000) {
    L.circle([la, lo], { radius: acc, color: '#C9A227', weight: 1, opacity: 0.55,
      fillColor: '#C9A227', fillOpacity: 0.10, interactive: false }).addTo(locLayer);
  }
  const me = L.marker([la, lo], { icon: L.divIcon({ className: '', iconSize: [18, 18], iconAnchor: [9, 9],
    html: '<div class="me-dot"></div>' }), zIndexOffset: 1200 }).addTo(locLayer);

  // where am I? district lookup + nearest branch of every bank
  const d = D.find((dd) => dd.rings.some((r) => pointInRing(la, lo, r)));
  const rows = BANK_KEYS.map((k) => {
    let best = null;
    B.forEach((b) => { if (b.bank !== k) return; const dd = hav(la, lo, b.lat, b.lng); if (!best || dd < best.d) best = { b, d: dd }; });
    return best && { k, ...best };
  }).filter(Boolean).sort((a, z) => a.d - z.d);
  const inCity = hav(la, lo, 24.713, 46.70) <= 80;
  const html = `
    <div class="pp-bank"><span class="dot" style="background:#C9A227"></span>My location</div>
    <div style="font-weight:650;margin-top:3px">You are here</div>
    <div class="pp-sec">
      <div class="pp-kv"><span class="k">District</span><span class="v">${d ? `${esc(d.en)} <span dir="rtl">· ${esc(d.ar)}</span>` : (inCity ? 'Outside the mapped districts' : 'Outside Riyadh city')}</span></div>
      <div class="pp-kv"><span class="k">Coordinates</span><span class="v">${la.toFixed(5)}, ${lo.toFixed(5)}</span></div>
      ${acc ? `<div class="pp-kv"><span class="k">GPS accuracy</span><span class="v">± ${acc.toLocaleString('en')} m</span></div>` : ''}
    </div>
    <div class="pp-sec"><div class="t">Nearest branch of each bank</div>
      ${rows.map(({ k, b, d: dd }) => `<div class="pp-kv">
        <span class="k"><span class="dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${BANKS[k].color};margin-right:5px"></span>${esc(BANKS[k].label.replace(' Bank', ''))}</span>
        <span class="v">${fmt1(dd)} km · ~${driveMin(dd)} min <span style="font-weight:500;color:#5a6b85">· ${esc(b.name)}</span></span></div>`).join('')}
    </div>
    <div class="pp-actions">
      <button onclick="APP.proxHere(${la},${lo})">⌖ Branches within 2 km</button>
      <button onclick="APP.clearMyLocation()">Remove</button>
    </div>`;
  me.bindPopup(html, popupOpts());
  map.once('moveend', () => me.openPopup());
  safeFly([la, lo], Math.max(map.getZoom(), 15));
  setTimeout(() => { if (!me.isPopupOpen()) me.openPopup(); }, 1200); // no-move / fallback path
}

function locFail(msg) {
  clearTimeout(locWatchdog);
  locBtn.classList.remove('locating');
  L.popup(popupOpts()).setLatLng(map.getCenter())
    .setContent(`<div class="pp-bank"><span class="dot" style="background:#B3305C"></span>My location</div>
      <div style="margin-top:4px;font-size:12px;line-height:1.5">${esc(msg)}</div>`).openOn(map);
}

window.APP.proxHere = (la, lo) => {
  state.prox = [la, lo]; state.proxR = 2; $('#prox-radius').value = '2';
  map.closePopup(); drawProx(); rebuildMarkers(); refreshSearch();
};
window.APP.clearMyLocation = () => { locLayer.clearLayers(); map.closePopup(); };

/* ── search ────────────────────────────────────────────────────────── */
function normAr(s) {
  return (s || '').toLowerCase()
    .replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي').replace(/[ً-ْـ]/g, '');
}
B.forEach((b) => {
  b._search = normAr([b.name, b.name_ar, b.district, b.district_ar, b.addr, b.code,
    BANKS[b.bank].label, BANKS[b.bank].ar, b.btype, b.tag].join(' '));
});
let searchTimer = null;
$('#search').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(refreshSearch, 140); });
function refreshSearch() {
  const q = normAr($('#search').value.trim());
  const out = $('#search-results');
  if (!q) { out.innerHTML = ''; return; }
  // coordinates?
  const cm = q.match(/^(\d{1,2}(?:\.\d+)?)[ ,;]+(\d{1,2}(?:\.\d+)?)$/);
  if (cm) {
    const la = parseFloat(cm[1]), lo = parseFloat(cm[2]);
    if (la > 23 && la < 26 && lo > 45 && lo < 48) {
      out.innerHTML = `<div class="sr" id="sr-coord"><span class="dot" style="background:#C9A227"></span>Go to ${la.toFixed(4)}, ${lo.toFixed(4)}</div>`;
      $('#sr-coord').onclick = () => { map.flyTo([la, lo], 14.5); L.popup().setLatLng([la, lo]).setContent(`${la.toFixed(5)}, ${lo.toFixed(5)}`).openOn(map); };
      return;
    }
  }
  const toks = q.split(/\s+/).filter(Boolean);
  const hitB = B.filter((b) => toks.every((t) => b._search.includes(t))).slice(0, 30);
  const hitD = D.filter((d) => toks.every((t) => normAr(d.en + ' ' + d.ar).includes(t))).slice(0, 6);
  let html = '';
  if (hitD.length) {
    html += `<div class="sr-head">Districts</div>` + hitD.map((d) => {
      const s = DSTATS[d.id];
      return `<div class="sr" data-district="${d.id}"><span class="dot" style="background:#8AA0BC"></span>
        <span>${esc(d.en)} <span dir="rtl" style="color:#6C7F9E">${esc(d.ar)}</span></span>
        <span class="d">${s.total} branches</span></div>`;
    }).join('');
  }
  if (hitB.length) {
    html += `<div class="sr-head">Branches</div>` + hitB.map((b) =>
      `<div class="sr" data-branch="${b.id}"><span class="dot" style="background:${BANKS[b.bank].color}"></span>
        <span>${esc(b.name)}</span><span class="d">${esc(b.district)}</span></div>`).join('');
  }
  out.innerHTML = html || `<div class="sr-head">No matches — try a district, street, code or “24.7, 46.7”.</div>`;
  out.querySelectorAll('[data-branch]').forEach((el) => el.onclick = () => {
    const b = B.find((x) => x.id === +el.dataset.branch); selectBranch(b, true);
  });
  out.querySelectorAll('[data-district]').forEach((el) => el.onclick = () => zoomDistrict(+el.dataset.district));
}

/* ── overview panel ────────────────────────────────────────────────── */
function renderOverview() {
  const counts = {};
  BANK_KEYS.forEach((k) => { counts[k] = B.filter((b) => b.bank === k).length; });
  const nR = counts.riyad;
  const nComp = COMPETITORS.reduce((t, k) => t + counts[k], 0);
  const white = Object.values(DSTATS).filter((s) => s.cls === 'whitespace');
  const dom = Object.values(DSTATS).filter((s) => s.cls === 'dominated');
  const strong = Object.values(DSTATS).filter((s) => s.cls === 'stronghold' || s.cls === 'exclusive');
  const hot = Object.values(DSTATS).filter((s) => s.total > 0).sort((a, b) => b.total - a.total);

  $('#kpis').innerHTML = `
    <div class="kpi"><span class="accent" style="background:${BANKS.riyad.dark}"></span><div class="v">${nR}</div><div class="t">Riyad Bank branches<br>validated in Riyadh</div></div>
    <div class="kpi"><span class="accent" style="background:${BANKS.rajhi.dark}"></span><div class="v">${nComp}</div><div class="t">Competitor branches<br>across 5 banks</div></div>
    <div class="kpi clickable" id="kpi-ops"><span class="accent" style="background:#C9A227"></span><div class="v">${white.length}</div><div class="t">White-space districts —<br>expansion opportunities</div></div>
    <div class="kpi"><span class="accent" style="background:${COL.gap}"></span><div class="v">${UNBANKED.length}</div><div class="t">Unbanked districts —<br>no branch of any bank</div></div>`;
  $('#kpi-ops').onclick = () => switchTab('top10');

  const tot = nR + nComp;
  $('#share-bar').innerHTML = BANK_KEYS.map((k) =>
    `<div style="width:${(counts[k] / tot * 100).toFixed(1)}%;background:${BANKS[k].dark}" title="${BANKS[k].label}: ${counts[k]}"></div>`
  ).join('');
  $('#share-legend').innerHTML = BANK_KEYS.map((k) =>
    `<span><span class="dot" style="background:${BANKS[k].dark}"></span>${BANKS[k].label.replace(' Bank', '')} <b>${(counts[k] / tot * 100).toFixed(0)}%</b></span>`
  ).join('');

  // gap chart: competitor count in whitespace districts (stacked by bank)
  const top = white.slice().sort((a, b) => b.comp - a.comp).slice(0, 10);
  const mx = Math.max(...top.map((s) => s.comp), 1);
  $('#gap-chart').innerHTML = top.map((s) => `
    <div class="hbar">
      <span class="nm" data-district="${s.d.id}" title="${esc(s.d.en)}">${esc(s.d.en)}</span>
      <div class="tr">
        ${COMPETITORS.map((k) => s[k]
          ? `<div style="width:${s[k] / mx * 100}%;background:${BANKS[k].dark}" title="${BANKS[k].label} ${s[k]}"></div>` : '').join('')}
      </div>
      <span class="val">${s.comp}</span>
    </div>`).join('') +
    `<div style="display:flex;flex-wrap:wrap;gap:8px 12px;margin-top:7px;font-size:10.5px;color:var(--ink2)">
       ${COMPETITORS.map((k) =>
         `<span><span class="dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${BANKS[k].dark};margin-right:4px"></span>${BANKS[k].label.replace(' Bank', '')}</span>`).join('')}
       <span style="margin-left:auto">competitor branches</span></div>`;
  $('#gap-chart').querySelectorAll('[data-district]').forEach((el) => el.onclick = () => zoomDistrict(+el.dataset.district));

  // insights
  const shR = (nR / tot * 100).toFixed(0);
  const topWhite = white.slice().sort((a, b) => b.comp - a.comp)[0];
  const covered = Object.values(DSTATS).filter((s) => s.riyad > 0).length;
  const biggest = COMPETITORS.slice().sort((a, b) => counts[b] - counts[a]);
  $('#insights').innerHTML = `
    <li>Riyad Bank holds <b>${shR}%</b> of the six-bank branch network in Riyadh (${nR} of ${tot}), with presence in <b>${covered}</b> of ${D.length} districts.</li>
    <li><b>${white.length} districts</b> have competitor branches but <b>no Riyad Bank</b> — the primary expansion frontier${topWhite ? `, led by <b>${esc(topWhite.d.en)}</b> (${topWhite.comp} competitor branches)` : ''}.</li>
    <li><b>${UNBANKED.length} districts</b> have no branch of any of the six banks — mostly peripheral or newly developing areas.</li>
    <li>Riyad Bank matches or beats the combined competition in <b>${strong.length}</b> districts, and is out-branched ≥2:1 in <b>${dom.length}</b>.</li>
    <li>Highest concentration: <b>${esc(hot[0].d.en)}</b> (${hot[0].total} branches across the six banks)${hot[1] ? `, then <b>${esc(hot[1].d.en)}</b> (${hot[1].total})` : ''}.</li>
    <li>Largest competitor networks: <b>${esc(BANKS[biggest[0]].label)}</b> (${counts[biggest[0]]}, ${(counts[biggest[0]] / nR).toFixed(1)}× Riyad Bank) and <b>${esc(BANKS[biggest[1]].label)}</b> (${counts[biggest[1]]}); Alinma, SAB and BSF add ${counts.alinma + counts.sab + counts.bsf} branches of mid-size competition.</li>
    ${networkAgeInsight()}`;

  // watchlists
  const wl = (sel, items, mk) => { $(sel).innerHTML = items.map(mk).join('') || '<span class="sub">none</span>';
    $(sel).querySelectorAll('[data-district]').forEach((el) => el.onclick = () => zoomDistrict(+el.dataset.district)); };
  $('#wl-white-h').textContent = `No Riyad Bank, competitors present (${white.length})`;
  wl('#wl-white', white.sort((a, b) => b.comp - a.comp).slice(0, 14),
    (s) => `<button class="chip" data-district="${s.d.id}">${esc(s.d.en)} <b>${s.comp}</b></button>`);
  $('#wl-unbanked-h').textContent = `No banking presence at all (${UNBANKED.length})`;
  wl('#wl-unbanked', UNBANKED.slice(0, 14),
    (s) => `<button class="chip" data-district="${s.d.id}">${esc(s.d.en)}</button>`);
  $('#wl-hot-h').textContent = 'Highest-competition districts';
  wl('#wl-hot', hot.slice(0, 8),
    (s) => `<button class="chip" data-district="${s.d.id}">${esc(s.d.en)} <b>${s.total}</b></button>`);
  $('#wl-strong-h').textContent = `Riyad Bank strongholds (${strong.length})`;
  wl('#wl-strong', strong.sort((a, b) => b.riyad - a.riyad).slice(0, 8),
    (s) => `<button class="chip" data-district="${s.d.id}">${esc(s.d.en)} <b>${s.riyad}v${s.comp}</b></button>`);
}

// Network vintage. Archive depth differs per bank, so the only like-for-like
// statement is per bank: what share of today's network postdates THAT bank's own
// last complete archived list (whose date is always shown alongside).
function networkAgeInsight() {
  const rows = BANK_KEYS.map((k) => {
    const list = B.filter((b) => b.bank === k && b.est && b.est.conf !== 'unknown');
    if (!list.length) return null;
    // the reference date is the newest "opened by" among branches already on the list
    const seen = list.filter((b) => b.est.omin === HERITAGE_FLOOR[k] || b.est.omax < b.est.omin);
    const cutoff = list.reduce((mx, b) => (b.est.omin > mx && b.est.omin !== HERITAGE_FLOOR[k] ? b.est.omin : mx), '');
    if (!cutoff) return null;
    const after = list.filter((b) => b.est.omin >= cutoff).length;   // opened after that list
    return { k, n: list.length, after, cutoff, pct: after / list.length * 100 };
  }).filter(Boolean).sort((a, z) => z.pct - a.pct);
  const rb = rows.find((r) => r.k === 'riyad');
  if (!rb || rows.length < 2) return '';
  const top = rows.find((r) => r.k !== 'riyad');
  return `<li>Network vintage: only <b>${rb.after} of Riyad Bank's ${rb.n}</b> Riyadh branches
    (${rb.pct.toFixed(0)}%) postdate its ${rb.cutoff.slice(0, 4)} branch list — the rest are legacy sites.
    ${top ? `${esc(BANKS[top.k].label.replace(' Bank', ''))} has renewed faster: <b>${top.after} of ${top.n}</b>
    (${top.pct.toFixed(0)}%) opened after its ${top.cutoff.slice(0, 4)} list.` : ''}
    <span style="color:var(--ink3)">Each bank is measured against its own archive, so the shares are indicative,
    not a like-for-like race; SNB has no archived list and is excluded — see methodology.</span></li>`;
}

/* ── top 10 recommendations ────────────────────────────────────────── */
function levelChip(s) {
  return s.comp >= 6 ? '<span class="lvl hi">High competition</span>'
       : s.comp >= 3 ? '<span class="lvl md">Medium competition</span>'
       : '<span class="lvl lo">Early-mover window</span>';
}
function renderRecs() {
  $('#recs').innerHTML = RECS.map((s, i) => {
    const tier = i < 3 ? ['t1', 'Very high opportunity'] : i < 7 ? ['t2', 'High opportunity'] : ['t3', 'Promising'];
    const gap = s.nearestRiyad ? fmt1(s.nearestRiyad.d) : '—';
    const mix = COMPETITORS.filter((k) => s[k]).map((k) => `${s[k]} ${BANKS[k].label.replace(' Bank', '')}`).join(', ');
    const why = [
      `<b>${s.comp} competitor branch${s.comp > 1 ? 'es' : ''}</b> (${mix}) already bank this district — demand is proven, Riyad Bank captures none of it.`,
      `Nearest Riyad Bank branch is <b>${gap} km</b> away${s.nearestRiyad ? ` (${esc(s.nearestRiyad.b.name)})` : ''} — residents leave the district for every visit.`,
      `${s.nearComp} competitor branch${s.nearComp === 1 ? '' : 'es'} within 2.5 km of the district core — a ${s.nearComp >= 6 ? 'dense retail-banking corridor' : 'growing catchment'}.`,
    ];
    if (s.d.area >= 8) why.push(`Large district (${fmt1(s.d.area)} km²) — one branch can anchor the whole catchment.`);
    return `<div class="rec">
      <div class="head"><span class="rank">${i + 1}</span>
        <span class="nm">${esc(s.d.en)}</span><span class="ar" dir="rtl">${esc(s.d.ar)}</span>
        <button class="zoom" data-district="${s.d.id}">Zoom ⌖</button></div>
      <div class="scorebar"><div style="width:${(s.score / maxScore * 100).toFixed(0)}%"></div></div>
      <div class="stats">
        ${levelChip(s)}<span class="tier ${tier[0]}">${tier[1]}</span>
        <span class="stat">Riyad <b>0</b></span>
        ${COMPETITORS.filter((k) => s[k]).map((k) => `<span class="stat">${BANKS[k].label.replace(' Bank', '')} <b>${s[k]}</b></span>`).join('')}
        <span class="stat">Nearest RB <b>${gap} km</b></span>
        <span class="stat">Area <b>${fmt1(s.d.area)} km²</b></span>
      </div>
      <ul>${why.map((w) => `<li>${w}</li>`).join('')}</ul>
      <ul style="margin-top:4px"><li><i>Strategic value:</i> ${s.comp >= 6
        ? 'defensive + offensive — recapture share in an established banking hub'
        : s.nearComp >= 6 ? 'corridor infill — extend the network along a proven demand corridor'
        : 'early-mover positioning in an under-penetrated growth district'}.
        Population data is not published per district; competitor presence is the demand proxy.</li></ul>
    </div>`;
  }).join('');
  $('#recs').querySelectorAll('[data-district]').forEach((el) => el.onclick = () => {
    switchTabKeep(); zoomDistrict(+el.dataset.district);
  });
  $('#unbanked-list').innerHTML = UNBANKED.map((s) =>
    `<button class="chip" data-district="${s.d.id}">${esc(s.d.en)} <b>${fmt1(s.d.area)} km²</b></button>`).join('');
  $('#unbanked-list').querySelectorAll('[data-district]').forEach((el) => el.onclick = () => zoomDistrict(+el.dataset.district));
}
function switchTabKeep() {} // zoom without leaving tab

/* ── methodology modal ─────────────────────────────────────────────── */
function methodologyHTML() {
  return `
  <p>This platform maps <b>validated retail branches only</b> for Riyad Bank, Al Rajhi Bank,
  Saudi National Bank (SNB), Alinma Bank, Saudi Awwal Bank (SAB) and Banque Saudi Fransi (BSF)
  inside Riyadh city, and derives all competitive analytics from those locations client-side.</p>
  <h3>Sources (fetched ${FETCH_DATE})</h3>
  <table>
    <tr><th>Bank</th><th>Official source</th><th>Raw</th><th>Validated (Riyadh)</th></tr>
    <tr><td>Riyad Bank</td><td>riyadbank.com branch locator API (<code>t=branches</code>)</td><td>254 nationwide</td><td><b>${B.filter((b) => b.bank === 'riyad').length}</b></td></tr>
    <tr><td>Al Rajhi</td><td>alrajhibank.com.sa locator API (<code>Type = Branch</code>)</td><td>291 nationwide</td><td><b>${B.filter((b) => b.bank === 'rajhi').length}</b></td></tr>
    <tr><td>SNB</td><td>alahli.com locator GraphQL (<code>type = Branches</code>)</td><td>1,052 nationwide</td><td><b>${B.filter((b) => b.bank === 'snb').length}</b></td></tr>
    <tr><td>Alinma</td><td>alinma.com locator API (<code>GetBranches, IsAtm=false</code>)</td><td>38 Riyadh-area rows</td><td><b>${B.filter((b) => b.bank === 'alinma').length}</b></td></tr>
    <tr><td>SAB</td><td>sab.com BranchLocator.json (<code>Category = Branch</code>)</td><td>101 nationwide</td><td><b>${B.filter((b) => b.bank === 'sab').length}</b></td></tr>
    <tr><td>BSF</td><td>bsf.sa locator API (<code>Type = Branch</code>)</td><td>82 nationwide</td><td><b>${B.filter((b) => b.bank === 'bsf').length}</b></td></tr>
  </table>
  <p>District boundaries: Saudi open district dataset (${D.length} Riyadh-city districts; the KKIA
  fragment-district is represented by a named special zone instead). Basemaps © OSM/CARTO/Esri.</p>
  <h3>Validation rules (ATMs are NOT branches)</h3>
  <ul>
    <li><b>Excluded categories:</b> ATMs and items with ATM-pattern names mis-typed as branches (16 found at SNB;
      SAB's 1,129 ATM records filtered by category), QuickPay / remittance centers (21), auto-lease and sales
      centers (4 SNB + 3 Alinma), self-service stations (2), temporarily-closed branches (1), records with
      invalid coordinates (9), geocoding errors (1), and non-retail offices — BSF corporate-banking group,
      finance center, SME center, business-banking center and wealth-management office (5).</li>
    <li><b>Deduplication:</b> SNB publishes two record families per branch plus separate ladies-section records —
      merged by proximity + normalized-name matching (~45 duplicates folded). Alinma men/ladies rows merged into
      single branches (ladies kept as an attribute across all banks).</li>
    <li><b>Scope:</b> branches inside Riyadh city district boundaries. Diriyah, Kharj and Muzahmiyah (separate
      governorates) are excluded — incl. Alinma's Diriyah and Kharj branches. Airport / university-campus /
      rail-station branches are kept as “special zones”, shown on the map and counted in totals but excluded
      from district rankings (captive-audience sites).</li>
    <li><b>Source authenticity:</b> alinmabank.com was evaluated and rejected — it is not an official Alinma Bank
      property; only alinma.com data is used.</li>
    <li><b>ex-Samba:</b> SNB branches still labelled (SAMBA) in the official locator are operating SNB branches and are included, tagged.</li>
    <li><b>Cross-check:</b> OpenStreetMap POIs corroborate the official coordinates where OSM coverage exists;
      official locator data is authoritative throughout.</li>
  </ul>
  <h3>Analytics definitions</h3>
  <ul>
    <li><b>White space</b> — district (or grid cell) with ≥1 competitor branch (any of the five competitors) and no Riyad Bank branch within the service radius.</li>
    <li><b>Market gap</b> — no branch of any of the six banks.</li>
    <li><b>Strategic grid</b> — the city scanned in ${CELL * 1000} m cells against a selectable service radius.</li>
    <li><b>Travel time</b> — straight-line distance × 1.4 route factor at 28 km/h average urban speed (estimate).</li>
    <li><b>Density</b> — branches of all six banks within 2 km.</li>
    <li><b>Recommendation score</b> — 14·(competitors in district) + 2.5·(competitor branches ≤2.5 km of core)
      + 2.5·(km to nearest Riyad Bank, capped 6) + 0.5·(district area, capped 12 km²), white-space districts only —
      proven competitor demand dominates; coverage gap and catchment size act as tie-breakers.</li>
    <li><b>Population</b> — official district-level population is not published; competitor presence serves as the demand proxy and this is disclosed wherever recommendations appear.</li>
  </ul>
  <h3>Branch age — how it is estimated (and what it is not)</h3>
  <p>Banks do not publish per-branch opening dates. Ages here are <b>derived, bounded estimates</b>, never
  exact dates: each bank's own branch list was recovered from the Internet Archive at many points in time, and
  every current branch was traced through those historical lists.</p>
  <ul>
    <li><b>Method:</b> a branch that appears in a list dated <i>T</i> existed by <i>T</i>; if it is missing from the
      preceding complete list dated <i>T−1</i>, it opened between them. Matching is by branch code (Riyad Bank),
      coordinates within 180 m (Alinma), and normalized Arabic-stem / English consonant-skeleton name matching
      (Al Rajhi, BSF, SAB) — with each branch's evidence trail recorded in <code>data_pipeline/age/age_audit.csv</code>.</li>
    <li><b>Archives used:</b> riyadbank.com branch pages (2003–2010), alrajhibank.com.sa branch list (2001–2003)
      + dated press releases, alinma.com locator (2022–2023), alfransi.com.sa branch lists (2010–2021),
      SABB 2001 annual-report branch list + Alawwal/SHB regional lists (2001–2002) and opening press releases.</li>
    <li><b>Reading the estimate:</b> “≥ 22 yrs” — already present in the oldest surviving list, so it may be
      considerably older. “≤ 22 yrs” — absent from that list and no newer list survives, so it opened at some
      point after it. “12–15 yrs” — bounded on both sides, the strongest case.</li>
    <li><b>SNB is not dated:</b> the NCB-era site never published a machine-readable branch list that survives in
      the archive, so SNB branches are shown as “not established” rather than guessed. The 16 ex-Samba sites are
      the exception — they demonstrably predate the April 2021 merger.</li>
    <li><b>Caveats:</b> a branch relocated within its district keeps its identity here; renamed branches may date to
      the new name; and “age” is the age of the branch as a network node, not of the building.</li>
  </ul>`;
}

/* ── exports & print ───────────────────────────────────────────────── */
function dl(name, text) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  a.download = name; a.click(); URL.revokeObjectURL(a.href);
}
$('#exp-br').onclick = () => {
  const rows = [['bank', 'name', 'name_ar', 'code', 'district', 'district_ar', 'lat', 'lng', 'type', 'tags',
    'nearest_competitor', 'nearest_competitor_km', 'density_2km',
    'age_estimate', 'opened_not_before', 'opened_by', 'age_confidence']];
  visible().forEach((b) => {
    const nc = nearestAny(b);
    const a = ageInfo(b);
    rows.push([BANKS[b.bank].label, b.name, b.name_ar, b.code, b.district, b.district_ar, b.lat, b.lng,
      b.btype, [b.ladies ? 'ladies' : '', b.tag, b.special ? 'special-zone' : ''].filter(Boolean).join('|'),
      nc ? nc.b.name : '', nc ? nc.d.toFixed(2) : '', b.density2,
      a ? a.text : 'not established', b.est ? b.est.omin : '', b.est ? b.est.omax : '', b.est ? b.est.conf : '']);
  });
  dl('riyadh_branches_validated.csv', rows.map((r) => r.map((c) => `"${String(c ?? '').replace(/"/g, '""')}"`).join(',')).join('\n'));
};
$('#exp-rec').onclick = () => {
  const rows = [['rank', 'district_en', 'district_ar', 'competitors_total', ...COMPETITORS, 'riyad_bank', 'nearest_riyad_km', 'area_km2', 'score']];
  RECS.forEach((s, i) => rows.push([i + 1, s.d.en, s.d.ar, s.comp, ...COMPETITORS.map((k) => s[k]), 0,
    s.nearestRiyad ? s.nearestRiyad.d.toFixed(2) : '', s.d.area, s.score.toFixed(1)]));
  dl('riyadh_expansion_recommendations.csv', rows.map((r) => r.map((c) => `"${String(c ?? '').replace(/"/g, '""')}"`).join(',')).join('\n'));
};
$('#print-btn').onclick = () => {
  const cnt = {};
  BANK_KEYS.forEach((k) => { cnt[k] = B.filter((b) => b.bank === k).length; });
  const white = Object.values(DSTATS).filter((s) => s.cls === 'whitespace');
  $('#print-brief').innerHTML = `
    <h1>Branch Network Intelligence — Riyadh City</h1>
    <p class="sub">Riyad Bank vs Al Rajhi · SNB · Alinma · SAB · BSF — validated retail branches only (no ATMs) · data ${FETCH_DATE}</p>
    <div class="kpi-strip">
      ${BANK_KEYS.map((k) => `<div><b>${cnt[k]}</b>${esc(BANKS[k].label.replace(' Bank', ''))}</div>`).join('')}
      <div><b>${white.length}</b>White-space districts</div><div><b>${UNBANKED.length}</b>Unbanked districts</div>
    </div>
    <h2>Top 10 recommended districts for expansion</h2>
    <table><tr><th>#</th><th>District</th><th>الحي</th>${COMPETITORS.map((k) => `<th>${esc(BANKS[k].label.replace(' Bank', ''))}</th>`).join('')}<th>Competitors</th><th>Nearest Riyad Bank</th><th>Area km²</th></tr>
    ${RECS.map((s, i) => `<tr><td>${i + 1}</td><td>${esc(s.d.en)}</td><td>${esc(s.d.ar)}</td>${COMPETITORS.map((k) => `<td>${s[k] || ''}</td>`).join('')}<td><b>${s.comp}</b></td><td>${s.nearestRiyad ? fmt1(s.nearestRiyad.d) + ' km' : '—'}</td><td>${fmt1(s.d.area)}</td></tr>`).join('')}
    </table>
    <h2>Fully unbanked districts (no branch of the six banks)</h2>
    <p>${UNBANKED.map((s) => esc(s.d.en)).join(' · ') || 'none'}</p>
    <h2>Method</h2>
    <p>Official bank locators (riyadbank.com, alrajhibank.com.sa, alahli.com, alinma.com, sab.com, bsf.sa),
    fetched ${FETCH_DATE}; ATMs, kiosks, self-service, remittance, leasing, sales-center and corporate/SME/wealth-only
    sites excluded; duplicates merged; branches assigned to the 189 official Riyadh districts by point-in-polygon.
    District population is not published — competitor presence is the demand proxy.</p>`;
  window.print();
};

/* ── wiring ────────────────────────────────────────────────────────── */
function switchTab(name) {
  $$('.tab').forEach((t) => t.classList.toggle('on', t.dataset.tab === name));
  $$('.panel').forEach((p) => p.classList.toggle('on', p.id === 'panel-' + name));
}
$$('.tab').forEach((t) => t.onclick = () => switchTab(t.dataset.tab));
$$('.bank-chip').forEach((ch) => ch.onclick = () => {
  state.banks[ch.dataset.bank] = !state.banks[ch.dataset.bank];
  rebuildMarkers();
});
$('#cluster-on').onchange = (e) => { state.cluster = e.target.checked; rebuildMarkers(); };
$('#dist-borders').onchange = renderDistricts;
$('#choro').onchange = (e) => { state.choro = e.target.value; renderDistricts(); };
$('#cov-bank').onchange = (e) => { state.covBank = e.target.value; renderCoverage(); };
$('#cov-radius').onchange = (e) => { state.covR = +e.target.value; renderCoverage(); if (state.selected) selectBranch(state.selected, false); };
['white', 'gap', 'adv'].forEach((k) => {
  $('#g-' + k).onchange = (e) => {
    state.grid[k] = e.target.checked;
    if (e.target.checked && state.choro) {          // declutter: grid replaces choropleth fills
      state.choro = ''; $('#choro').value = ''; renderDistricts();
    }
    renderGrid();
  };
});
$('#g-radius').onchange = (e) => { state.grid.r = +e.target.value; renderGrid(); };
$('#heat-on').onchange = (e) => { state.heat = e.target.checked; renderHeat(); };
$('#f-district').onchange = (e) => { state.district = e.target.value; rebuildMarkers(); if (state.district) zoomDistrict(+state.district); };
$('#f-status').onchange = (e) => { state.status = e.target.value; rebuildMarkers(); };
$('#prox-btn').onclick = () => { state.proxPicking = !state.proxPicking; $('#prox-btn').classList.toggle('on', state.proxPicking);
  $('#prox-state').textContent = state.proxPicking ? 'Click anywhere on the map…' : 'Inactive — all branches shown.'; };
$('#prox-radius').onchange = (e) => { state.proxR = +e.target.value; if (state.prox) { drawProx(); rebuildMarkers(); } };
$('#reset-filters').onclick = () => {
  state.district = ''; state.status = ''; state.prox = null;
  $('#f-district').value = ''; $('#f-status').value = ''; $('#search').value = '';
  $('#search-results').innerHTML = ''; drawProx(); rebuildMarkers();
};
$('#open-method').onclick = () => { $('#modal-body').innerHTML = methodologyHTML(); $('#modal').hidden = false; };
$('#modal-x').onclick = () => $('#modal').hidden = true;
$('#modal').addEventListener('click', (e) => { if (e.target.id === 'modal') $('#modal').hidden = true; });
// collapsible legend — it is large with six banks, so let it fold away
const LEG_KEY = 'rb.legend.open';
function setLegend(open) {
  $('#legend').classList.toggle('on', open);
  $('#legend-toggle').setAttribute('aria-expanded', String(open));
  try { localStorage.setItem(LEG_KEY, open ? '1' : '0'); } catch (e) { /* private mode */ }
}
$('#legend-toggle').onclick = () => setLegend(!$('#legend').classList.contains('on'));
(() => {
  let saved = null;
  try { saved = localStorage.getItem(LEG_KEY); } catch (e) { /* ignore */ }
  // default: open, but folded on short viewports where it would eat the map
  setLegend(saved === null ? window.innerHeight >= 620 : saved === '1');
})();

$('#collapse-btn').onclick = () => { $('#sidebar').classList.add('hidden'); $('#expand-btn').hidden = false; setTimeout(() => map.invalidateSize(), 60); };
$('#expand-btn').onclick = () => { $('#sidebar').classList.remove('hidden'); $('#expand-btn').hidden = true; setTimeout(() => map.invalidateSize(), 60); };

// district dropdown (sorted)
const opts = D.slice().sort((a, b) => a.en.localeCompare(b.en))
  .map((d) => `<option value="${d.id}">${esc(d.en)} · ${esc(d.ar)}</option>`).join('');
$('#f-district').insertAdjacentHTML('beforeend', opts);

/* ── boot ──────────────────────────────────────────────────────────── */
window.APP._map = map;
window.APP._popupHTML = popupHTML;      // QA hook: assert popup content without map geometry
renderOverview();
renderRecs();
renderDistricts();
rebuildMarkers();
renderGrid();

})();
