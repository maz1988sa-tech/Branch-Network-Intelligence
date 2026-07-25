/* ═══════════════════════════════════════════════════════════════════════
   خريطة أحياء الرياض — Riyadh Neighbourhoods Guide
   Standalone feature. Reuses the platform's vendored Leaflet, its district
   boundaries (data/districts.js) and its CVD-validated palette; adds the
   generated guide layer (data/districts_guide.js). No framework, no server,
   no network calls beyond the basemap tiles — it runs from file:// too.
   ═══════════════════════════════════════════════════════════════════════ */
(function () {
'use strict';

const $  = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const esc = (s) => String(s ?? '').replace(/[&<>"]/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = (n) => Number(n).toLocaleString('ar-EG-u-nu-latn');
const fmt2 = (n) => Number(n).toLocaleString('ar-EG-u-nu-latn', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/* ── fail loudly, not silently ─────────────────────────────────────────── */
function fatal(msg) {
  $('#nb-loading').hidden = true;
  $('#nb-error').hidden = false;
  $('#nb-error-msg').textContent = msg;
  throw new Error(msg);
}
if (typeof L === 'undefined') fatal('لم يتم تحميل مكتبة الخرائط (Leaflet).');
if (!window.DISTRICTS || !window.DISTRICTS.length) fatal('ملف حدود الأحياء data/districts.js غير متوفر أو فارغ.');
if (!window.DISTRICT_GUIDE || !window.DISTRICT_GUIDE.length) fatal('ملف بيانات الأحياء data/districts_guide.js غير متوفر أو فارغ.');

const GEOM = window.DISTRICTS;
const G    = window.DISTRICT_GUIDE;
const META = window.DISTRICT_GUIDE_META || {};
const GEOM_BY_ID = Object.fromEntries(GEOM.map((d) => [d.id, d]));
const BY_ID = Object.fromEntries(G.map((d) => [d.id, d]));
G.forEach((d) => { d._geom = GEOM_BY_ID[d.id]; });
const DATA = G.filter((d) => d._geom);          // guide rows that still have geometry
if (!DATA.length) fatal('لا يوجد أي حي تتطابق بياناته مع الحدود الجغرافية.');

/* ── النطاقات الجغرافية ───────────────────────────────────────────────── */
const SECTORS = {
  center: { ar: 'وسط الرياض',  color: '#1259B8' },
  north:  { ar: 'شمال الرياض', color: '#158A57' },
  east:   { ar: 'شرق الرياض',  color: '#DB6A04' },
  west:   { ar: 'غرب الرياض',  color: '#8B5CF6' },
  south:  { ar: 'جنوب الرياض', color: '#B85C93' },
};
const secOf = (d) => SECTORS[d.sector.key] || SECTORS.center;

/* ── الخريطة ──────────────────────────────────────────────────────────── */
const map = L.map('nb-map', {
  center: [24.713, 46.675], zoom: 11, minZoom: 8, maxZoom: 18,
  zoomControl: false, preferCanvas: false, attributionControl: true,
});
L.control.zoom({ position: 'topleft', zoomInTitle: 'تقريب', zoomOutTitle: 'إبعاد' }).addTo(map);
L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a> &copy; <a href="https://carto.com/">CARTO</a>',
  maxZoom: 20,
}).addTo(map);
map.createPane('nbDistricts').style.zIndex = 350;
map.createPane('nbLabels');
map.getPane('nbLabels').style.zIndex = 620;
map.getPane('nbLabels').style.pointerEvents = 'none';

const state = { selected: null, hidden: new Set(), touched: false };
const layers = new Map();      // id -> L.Polygon

const BASE  = { weight: 0.9, opacity: 0.75, color: '#FFFFFF', fillOpacity: 0.55 };
const HOVER = { weight: 2.6, opacity: 1,    color: '#0B1524', fillOpacity: 0.78 };
const SEL   = { weight: 3.4, opacity: 1,    color: '#0B1524', fillOpacity: 0.86 };
// fade the fill as the user zooms in, so the streets underneath stay readable
function fillScale() {
  const z = map.getZoom();
  return z <= 12 ? 1 : z >= 15 ? 0.42 : 1 - (z - 12) * 0.193;
}

function styleFor(d, mode) {
  const c = secOf(d).color;
  const s = mode === 'sel' ? SEL : mode === 'hover' ? HOVER : BASE;
  if (state.hidden.has(d.sector.key)) {
    return Object.assign({ fillColor: c }, s, { fillOpacity: 0.05, opacity: 0.2 });
  }
  return Object.assign({ fillColor: c }, s, { fillOpacity: s.fillOpacity * fillScale() });
}

function restyleAll() {
  DATA.forEach((d) => layers.get(d.id).setStyle(styleFor(d, state.selected === d.id ? 'sel' : null)));
}

DATA.forEach((d) => {
  const poly = L.polygon(d._geom.rings, Object.assign({ pane: 'nbDistricts' }, styleFor(d)));
  poly._d = d;
  poly.bindTooltip(
    `<b>${esc(d.ar)}</b><span class="s">${esc(d.sector.ar)} · ${fmt2(d.area)} كم²</span>`,
    { className: 'nb-tip', sticky: true, direction: 'top', opacity: 1 });
  poly.on('mouseover', () => { if (state.selected !== d.id) poly.setStyle(styleFor(d, 'hover')); });
  poly.on('mouseout',  () => { if (state.selected !== d.id) poly.setStyle(styleFor(d)); });
  poly.on('click', () => select(d.id, true));
  // keyboard: Leaflet gives each path an SVG element we can focus
  poly.on('add', () => {
    const el = poly.getElement();
    if (!el) return;
    el.setAttribute('tabindex', '0');
    el.setAttribute('role', 'button');
    el.setAttribute('aria-label', `حي ${d.ar}، ${d.sector.ar}`);
    el.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(d.id, true); }
    });
    el.addEventListener('focus', () => { if (state.selected !== d.id) poly.setStyle(styleFor(d, 'hover')); });
    el.addEventListener('blur',  () => { if (state.selected !== d.id) poly.setStyle(styleFor(d)); });
  });
  poly.addTo(map);
  layers.set(d.id, poly);
});

/* fit to the districts once, and remember that view as "home" */
const ALL_BOUNDS = L.featureGroup(Array.from(layers.values())).getBounds();
map.fitBounds(ALL_BOUNDS, { padding: [18, 18] });
// once the opening fit has settled, any pan/zoom means the view belongs to the
// user — attached late so the fit itself is not mistaken for an interaction
map.whenReady(() => setTimeout(() => {
  map.on('dragstart zoomstart', () => { state.touched = true; });
}, 0));

/* ── أسماء الأحياء على الخريطة (بدون تداخل) ───────────────────────────── */
const labelLayer = L.layerGroup([], { pane: 'nbLabels' }).addTo(map);
const MIN_PX_AREA = 2600;      // a polygon smaller than this on screen gets no label

function polyPixelArea(d) {
  const b = layers.get(d.id).getBounds();
  const a = map.latLngToLayerPoint(b.getNorthWest());
  const c = map.latLngToLayerPoint(b.getSouthEast());
  return Math.abs(c.x - a.x) * Math.abs(c.y - a.y);
}

function renderLabels() {
  labelLayer.clearLayers();
  const view = map.getBounds();
  const placed = [];
  let skipped = 0;
  const cands = DATA
    .filter((d) => !state.hidden.has(d.sector.key) && view.intersects(layers.get(d.id).getBounds()))
    .map((d) => ({ d, px: polyPixelArea(d) }))
    .sort((a, b) => b.px - a.px);

  for (const { d, px } of cands) {
    if (px < MIN_PX_AREA) { skipped++; continue; }
    const big = px > 26000;
    const p = map.latLngToLayerPoint(L.latLng(d.c[0], d.c[1]));
    const w = d.ar.length * (big ? 8.2 : 7.2) + 8, h = big ? 17 : 15;
    const box = { x1: p.x - w / 2, y1: p.y - h / 2, x2: p.x + w / 2, y2: p.y + h / 2 };
    if (placed.some((q) => !(box.x2 < q.x1 || box.x1 > q.x2 || box.y2 < q.y1 || box.y1 > q.y2))) {
      skipped++; continue;
    }
    placed.push(box);
    L.marker([d.c[0], d.c[1]], {
      pane: 'nbLabels', interactive: false, keyboard: false,
      icon: L.divIcon({ className: 'nb-label' + (big ? ' big' : ''),
                        html: `<span>${esc(d.ar)}</span>`, iconSize: [0, 0] }),
    }).addTo(labelLayer);
  }
  const hint = $('#nb-zoomhint');
  hint.hidden = skipped === 0;
  if (skipped) {
    hint.textContent = skipped === 1 ? 'قرّب الخريطة لإظهار اسم حي إضافي'
      : skipped === 2 ? 'قرّب الخريطة لإظهار اسمَي حيَّين إضافيَّين'
      : skipped <= 10 ? `قرّب الخريطة لإظهار ${num(skipped)} أسماء إضافية`
      : `قرّب الخريطة لإظهار ${num(skipped)} اسماً إضافياً`;
  }
}
map.on('zoomend', restyleAll);
map.on('zoomend moveend', renderLabels);

/* ── بطاقة الحي ───────────────────────────────────────────────────────── */
const SECTION_DEFS = [
  { key: 'roads',        icon: '🛣️', title: 'أبرز الطرق الرئيسية',        src: 'rcrc', type: 'chips' },
  { key: 'metro',        icon: '🚇', title: 'مترو الرياض',                 src: 'rcrc', type: 'metro' },
  { key: 'retail',       icon: '🛍️', title: 'الوجهات التجارية',            src: 'rcrc', type: 'list' },
  { key: 'osmMalls',     icon: '🏬', title: 'مجمعات تجارية إضافية',        src: 'osm',  type: 'list' },
  { key: 'fun',          icon: '🎡', title: 'الترفيه',                     src: 'rcrc', type: 'list' },
  { key: 'landmarks',    icon: '🏛️', title: 'المعالم والمباني البارزة',    src: 'osm',  type: 'list' },
  { key: 'eats',         icon: '🍽️', title: 'مطاعم ومقاهٍ في الحي',        src: 'osm',  type: 'list' },
  { key: 'parks',        icon: '🌳', title: 'الحدائق',                     src: 'osm',  type: 'list' },
  { key: 'hospitals',    icon: '🏥', title: 'المستشفيات والمراكز الطبية',  src: 'osm',  type: 'list' },
  { key: 'universities', icon: '🎓', title: 'التعليم العالي',              src: 'osm',  type: 'list' },
  { key: 'culture',      icon: '📚', title: 'مكتبات ومرافق ثقافية',        src: 'osm',  type: 'list' },
];
const SRC_LABEL = {
  rcrc: 'المصدر: الهيئة الملكية لمدينة الرياض — البيانات المفتوحة (2024–2026)',
  osm:  'المصدر: OpenStreetMap — المساهمون، رخصة ODbL' + (META.osmStamp ? ` (لقطة ${META.osmStamp})` : ''),
};

function itemName(x) {
  const ar = (x.ar || '').trim(), en = (x.en || '').trim();
  if (ar && en && ar !== en) return `<span class="t">${esc(ar)}</span> <span class="m ltr">${esc(en)}</span>`;
  const only = ar || en;
  return `<span class="t${ar ? '' : ' '}">${esc(only)}</span>`;
}

function listHTML(items) {
  return `<ul class="nb-list">${items.map((x) => `<li>${itemName(x)}</li>`).join('')}</ul>`;
}

function metroHTML(m) {
  if (m.inside && m.inside.length) {
    const rows = m.inside.map((s) =>
      `<li><span class="t">${esc(s.ar || s.en)}</span> <span class="m">${esc(s.lineAr || '')}${s.typeAr ? ' · ' + esc(s.typeAr) : ''}</span></li>`).join('');
    return `<ul class="nb-list">${rows}</ul>`;
  }
  if (m.nearest) {
    return `<p class="nb-na">لا توجد محطة داخل الحي. أقرب محطة: <b>${esc(m.nearest.ar || m.nearest.en)}</b>
      (${esc(m.nearest.lineAr || '')}) على بُعد ${fmt2(m.nearest.km)} كم من حدود الحي.</p>`;
  }
  return '';
}

function popKPI(d) {
  const hist = d.pop;
  let html = `<div class="nb-kpi"><span class="k">عدد السكان (بيانات حديثة)</span>
      <span class="v na">لا تتوفر بيانات موثوقة حالياً</span>
      <span class="note">لا تنشر الهيئة العامة للإحصاء ولا الهيئة الملكية لمدينة الرياض أعداد السكان على مستوى الحي.</span></div>`;
  html += `<div class="nb-kpi"><span class="k">الكثافة السكانية</span>`;
  if (hist && hist.density != null && hist.stale) {
    // the 2004 figure implies a near-empty district: publishing it as a density
    // number would mislead more than the honest "unavailable"
    html += `<span class="v na">لا تتوفر بيانات موثوقة حالياً</span>
      <span class="note">مسح 1425هـ يعطي ${num(hist.density)} نسمة/كم² فقط (${num(hist.n)} ÷ ${fmt2(d.area)} كم²)،
      أي أن الحي كان شبه غير مأهول عام 2004م — فلا يصلح مؤشراً على كثافته اليوم.</span>`;
  } else if (hist && hist.density != null) {
    html += `<span class="v">${num(hist.density)} <small>نسمة/كم² — وفق مسح 1425هـ</small></span>
      <span class="note">= ${num(hist.n)} ÷ ${fmt2(d.area)} كم². رقم تاريخي (2004م)، لا يعبّر عن الوضع الحالي.</span>`;
  } else {
    html += `<span class="v na">لا تتوفر بيانات موثوقة حالياً</span>
      <span class="note">تُحسب من عدد السكان ÷ المساحة، ولا يتوفر عدد سكان موثوق لهذا الحي.</span>`;
  }
  html += `</div>`;
  return html;
}

function historicBlock(d) {
  const h = d.pop;
  if (!h) {
    return `<div class="nb-sec"><h3><span class="ico">👥</span> بيانات السكان</h3>
      <p class="nb-na">لا يظهر هذا الحي في مسح الأسرة والسكان لعام 1425هـ (2004م) — وهو آخر إحصاء رسمي
      مُتاح على مستوى الحي في الرياض. غالباً ما يعني ذلك أن الحي طُوّر بعد ذلك التاريخ.
      ولا تتوفر أي بيانات سكانية رسمية أحدث على مستوى الحي.</p>
      <p class="nb-srcline">المصدر: الهيئة الملكية لمدينة الرياض — مسح الأسرة والسكان 1425هـ (2004م)</p></div>`;
  }
  const warn = h.stale
    ? `<p class="nb-na" style="margin-top:8px"><b>تنبيه:</b> الكثافة المسجّلة وقت المسح
       (${num(h.density)} نسمة/كم²) تُشير إلى أن الحي كان شبه غير مأهول عام 2004م،
       فلا يصلح هذا الرقم مؤشراً على عدد سكانه اليوم.</p>` : '';
  return `<div class="nb-sec"><h3><span class="ico">👥</span> بيانات السكان
      <span class="cnt">آخر إحصاء رسمي متاح</span></h3>
    <ul class="nb-list">
      <li><span class="t">إجمالي السكان (1425هـ / 2004م)</span> <span class="m">${num(h.n)} نسمة</span></li>
      <li><span class="t">سعوديون</span> <span class="m">${num(h.saudi)}</span></li>
      <li><span class="t">غير سعوديين</span> <span class="m">${num(h.nonsaudi)}</span></li>
    </ul>${warn}
    <p class="nb-srcline">المصدر: الهيئة الملكية لمدينة الرياض — مسح الأسرة والسكان 1425هـ (2004م).
      رقم تاريخي معلن السنة، وليس تقديراً.</p></div>`;
}

function cardHTML(d) {
  const s = secOf(d);
  const secSrc = d.sector.src === 'rcrc'
    ? 'تصنيف رسمي — الهيئة الملكية لمدينة الرياض'
    : 'مُستنتج من أقرب الأحياء المصنّفة رسمياً';
  let html = `
    <div class="nb-head">
      <span class="sw" style="background:${s.color}"></span>
      <div><h2>حي ${esc(d.ar)}</h2><p class="en">${esc(d.en)}</p></div>
    </div>
    <div class="nb-badges">
      <span class="nb-badge sec" style="background:${s.color}">${esc(d.sector.ar)}</span>
      ${d.sector.src === 'inferred' ? '<span class="nb-badge warn">النطاق مُستنتج</span>' : ''}
      <span class="nb-badge">الترتيب بالمساحة: ${num(d.arank)} من ${num(DATA.length)}</span>
    </div>
    <div class="nb-kpis">
      <div class="nb-kpi"><span class="k">المساحة</span>
        <span class="v">${fmt2(d.area)} <small>كم²</small></span>
        <span class="note">محسوبة من حدود الحي الجغرافية.</span></div>
      <div class="nb-kpi"><span class="k">النطاق داخل الرياض</span>
        <span class="v" style="font-size:14px">${esc(d.sector.ar)}</span>
        <span class="note">${esc(secSrc)}</span></div>
      ${popKPI(d)}
    </div>
    <a class="nb-btn" href="${esc(d.gmaps)}" target="_blank" rel="noopener noreferrer">
      <span aria-hidden="true">📍</span> فتح الحي في خرائط Google</a>
    <div class="nb-sec"><h3><span class="ico">📝</span> نبذة عن الحي</h3>
      <p class="blurb">${esc(d.blurb)}</p>
      <p class="nb-srcline">نبذة مُولّدة آلياً من الحقول الموثّقة أدناه — لا تتضمّن أي وصف غير مستند إلى مصدر.</p>
    </div>`;

  html += historicBlock(d);

  for (const sec of SECTION_DEFS) {
    const v = d[sec.key];
    if (!v || (Array.isArray(v) && !v.length)) continue;
    let body = '';
    if (sec.type === 'metro') { body = metroHTML(v); if (!body) continue; }
    else if (sec.type === 'chips') {
      body = `<div class="nb-chips">${v.map((r) => `<span class="nb-chip plain">${esc(r.ar)}</span>`).join('')}</div>`;
    } else body = listHTML(v);
    const cnt = Array.isArray(v) ? `<span class="cnt">${num(v.length)}</span>` : '';
    html += `<div class="nb-sec"><h3><span class="ico">${sec.icon}</span> ${sec.title}${cnt}</h3>
      ${body}<p class="nb-srcline">${esc(SRC_LABEL[sec.src])}</p></div>`;
  }

  if (d.nb && d.nb.length) {
    const chips = d.nb.map((id) => BY_ID[id]).filter(Boolean)
      .map((n) => `<button class="nb-chip" type="button" data-go="${n.id}">${esc(n.ar)}</button>`).join('');
    html += `<div class="nb-sec"><h3><span class="ico">🧭</span> الأحياء المجاورة<span class="cnt">${num(d.nb.length)}</span></h3>
      <div class="nb-chips">${chips}</div></div>`;
  }

  html += `<button class="nb-btn ghost" type="button" id="nb-back">↺ العودة لعرض كامل المدينة</button>`;
  return html;
}

function select(id, fly) {
  const d = BY_ID[id];
  if (!d || !layers.has(id)) return;
  if (state.selected != null && layers.has(state.selected)) {
    const prev = BY_ID[state.selected];
    layers.get(state.selected).setStyle(styleFor(prev));
  }
  state.selected = id;
  state.touched = true;
  const poly = layers.get(id);
  poly.setStyle(styleFor(d, 'sel'));
  poly.bringToFront();
  if (fly) {
    // cancel any flight still in the air first: interrupting a Leaflet zoom
    // animation mid-way leaves the tile and vector panes rendered at the old
    // scale (visible if the user clicks a second district before the first lands)
    map.stop();
    try { map.flyToBounds(poly.getBounds().pad(0.25), { duration: 0.65 }); }
    catch (e) { map.fitBounds(poly.getBounds().pad(0.25)); }
  }
  const card = $('#nb-card');
  card.innerHTML = cardHTML(d);
  card.scrollTop = 0;
  card.querySelectorAll('[data-go]').forEach((b) => {
    b.onclick = () => select(Number(b.dataset.go), true);
  });
  const back = $('#nb-back');
  if (back) back.onclick = () => resetView();
  if (window.matchMedia('(max-width:860px)').matches) openSide();
  document.title = `حي ${d.ar} — خريطة أحياء الرياض`;
}

function resetView() {
  if (state.selected != null && layers.has(state.selected)) {
    layers.get(state.selected).setStyle(styleFor(BY_ID[state.selected]));
  }
  state.selected = null;
  state.touched = false;
  $('#nb-card').innerHTML = EMPTY_HTML;
  wireStats();
  map.stop();
  map.flyToBounds(ALL_BOUNDS, { padding: [18, 18], duration: 0.6 });
  document.title = 'خريطة أحياء الرياض — دليل تفاعلي';
}

/* ── الحالة الفارغة ───────────────────────────────────────────────────── */
const EMPTY_HTML = $('#nb-empty').outerHTML;
function wireStats() {
  const el = $('#nb-stats');
  if (!el) return;
  const withMetro = DATA.filter((d) => d.metro && d.metro.inside).length;
  el.innerHTML = `
    <div class="nb-stat"><b>${num(DATA.length)}</b><span>حياً على الخريطة</span></div>
    <div class="nb-stat"><b>${num(Math.round(DATA.reduce((s, d) => s + d.area, 0)))}</b><span>كم² إجمالي المساحة</span></div>
    <div class="nb-stat"><b>${num(withMetro)}</b><span>حياً به محطة مترو</span></div>
    <div class="nb-stat"><b>${num(Object.keys(SECTORS).length)}</b><span>نطاقات جغرافية</span></div>`;
}

/* ── البحث ────────────────────────────────────────────────────────────── */
function normAr(s) {
  return String(s || '').trim().toLowerCase()
    .replace(/[ً-ْـ]/g, '')
    .replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه').replace(/[ىئ]/g, 'ي').replace(/ؤ/g, 'و')
    .replace(/^حي\s+/, '')
    .replace(/\s+/g, ' ');
}
DATA.forEach((d) => { d._q = normAr(d.ar) + ' ' + normAr(d.ar).replace(/^ال/, '') + ' ' + String(d.en).toLowerCase(); });

const input = $('#nb-search'), results = $('#nb-results');
let cursor = -1, current = [];

function runSearch() {
  const q = normAr(input.value);
  results.innerHTML = ''; cursor = -1; current = [];
  input.setAttribute('aria-expanded', 'false');
  if (q.length < 1) return;
  const qs = q.replace(/^ال/, '');
  current = DATA
    .map((d) => {
      const i = d._q.indexOf(q), j = qs && qs !== q ? d._q.indexOf(qs) : -1;
      const hit = i >= 0 ? i : j;
      return hit < 0 ? null : { d, score: hit === 0 ? 0 : 1 };
    })
    .filter(Boolean)
    .sort((a, b) => a.score - b.score || a.d.ar.localeCompare(b.d.ar, 'ar'))
    .slice(0, 12)
    .map((x) => x.d);
  input.setAttribute('aria-expanded', 'true');
  if (!current.length) {
    results.innerHTML = `<p class="nb-nores">لا يوجد حي بهذا الاسم. جرّب جزءاً من الاسم، مثل «نرجس» أو «Olaya».</p>`;
    return;
  }
  results.innerHTML = current.map((d, i) => `
    <button class="nb-res" role="option" aria-selected="false" data-i="${i}" type="button">
      <span class="sw" style="background:${secOf(d).color}"></span>
      <span>${esc(d.ar)}</span><span class="sec">${esc(d.sector.ar)}</span>
      <span class="en">${esc(d.en)}</span></button>`).join('');
  results.querySelectorAll('.nb-res').forEach((b) => {
    b.onclick = () => pick(Number(b.dataset.i));
  });
}
function pick(i) {
  const d = current[i];
  if (!d) return;
  results.innerHTML = ''; input.value = d.ar;
  input.setAttribute('aria-expanded', 'false');
  select(d.id, true);
}
input.addEventListener('input', runSearch);
input.addEventListener('keydown', (e) => {
  if (!current.length) { if (e.key === 'Enter') runSearch(); return; }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    cursor = (cursor + (e.key === 'ArrowDown' ? 1 : -1) + current.length) % current.length;
    results.querySelectorAll('.nb-res').forEach((b, i) => {
      b.classList.toggle('on', i === cursor);
      b.setAttribute('aria-selected', i === cursor ? 'true' : 'false');
      if (i === cursor) b.scrollIntoView({ block: 'nearest' });
    });
  } else if (e.key === 'Enter') { e.preventDefault(); pick(cursor >= 0 ? cursor : 0); }
  else if (e.key === 'Escape') { results.innerHTML = ''; input.setAttribute('aria-expanded', 'false'); }
});

/* ── المفتاح ──────────────────────────────────────────────────────────── */
function renderLegend() {
  const counts = {};
  DATA.forEach((d) => { counts[d.sector.key] = (counts[d.sector.key] || 0) + 1; });
  $('#nb-legend-rows').innerHTML = Object.entries(SECTORS).map(([k, v]) => `
    <button class="nb-leg-row${state.hidden.has(k) ? ' off' : ''}" type="button" data-sec="${k}"
      aria-pressed="${!state.hidden.has(k)}" title="إظهار / إخفاء أحياء ${v.ar}">
      <span class="sw" style="background:${v.color}"></span>${v.ar}<b>${num(counts[k] || 0)}</b></button>`).join('');
  $('#nb-legend-rows').querySelectorAll('[data-sec]').forEach((b) => {
    b.onclick = () => {
      const k = b.dataset.sec;
      if (state.hidden.has(k)) state.hidden.delete(k); else state.hidden.add(k);
      restyleAll();
      renderLegend(); renderLabels();
    };
  });
}
if (window.matchMedia('(max-width:860px)').matches) {
  $('#nb-legend').classList.remove('on');
  $('#nb-legend-toggle').setAttribute('aria-expanded', 'false');
}
$('#nb-legend-toggle').onclick = () => {
  const el = $('#nb-legend');
  el.classList.toggle('on');
  $('#nb-legend-toggle').setAttribute('aria-expanded', el.classList.contains('on'));
};

/* ── اللوحة على الجوال ────────────────────────────────────────────────── */
function openSide()  { $('#nb-side').classList.remove('hidden'); $('#nb-open-side').hidden = true;  invalidate(); }
function closeSide() { $('#nb-side').classList.add('hidden');    $('#nb-open-side').hidden = false; invalidate(); }
$('#nb-close-side').onclick = closeSide;
$('#nb-open-side').onclick = openSide;

/* ── نافذة المصادر ────────────────────────────────────────────────────── */
const SRC = META.sources || {};
$('#nb-modal-body').innerHTML = `
  <p>هذه الصفحة دليل تعريفي بأحياء مدينة الرياض. كل رقم أو اسم فيها مأخوذ من مصدر مُعلَن،
     ولا يوجد فيها أي بيان مُقدَّر أو مُختلَق. ما لا يتوفر له مصدر موثوق يُعرض صراحةً بعبارة
     «لا تتوفر بيانات موثوقة حالياً».</p>
  <h3>المصادر</h3>
  <table>
    <tr><th>المصدر</th><th>ما يوفّره</th><th>السنة</th></tr>
    <tr><td>حدود الأحياء الإدارية لمدينة الرياض</td>
        <td>حدود ${num(DATA.length)} حياً وأسماءها العربية والإنجليزية، والمساحة المحسوبة من الحدود الكاملة</td>
        <td>${esc((SRC.boundaries || {}).year || '—')}</td></tr>
    <tr><td><a href="https://opendata.rcrc.gov.sa" target="_blank" rel="noopener noreferrer">الهيئة الملكية لمدينة الرياض — بوابة البيانات المفتوحة</a></td>
        <td>النطاق الجغرافي الرسمي لكل حي، محطات مترو الرياض ومساراتها، التقاطعات الرئيسية (أسماء الطرق)،
            الخدمات التجارية والترفيهية المسجّلة</td>
        <td>${esc((SRC.rcrc || {}).year || '2024–2026')}</td></tr>
    <tr><td><a href="${esc((SRC.pop1425 || {}).url || '#')}" target="_blank" rel="noopener noreferrer">الهيئة الملكية لمدينة الرياض — مسح الأسرة والسكان</a></td>
        <td>عدد سكان الحي وتوزيعه بين سعوديين وغير سعوديين</td>
        <td>1425هـ / 2004م</td></tr>
    <tr><td><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap — المساهمون (ODbL)</a></td>
        <td>المستشفيات، جهات التعليم العالي، الحدائق، المعالم والمباني البارزة، المجمعات، المطاعم والمقاهي، المرافق الثقافية</td>
        <td>${esc(META.osmStamp || '2026')}</td></tr>
  </table>
  <h3>عدد السكان والكثافة السكانية</h3>
  <p><b>لا تُنشر أعداد السكان على مستوى الحي في الرياض من أي جهة رسمية بشكل حديث.</b>
     تجميع الهيئة العامة للإحصاء ينتهي عند مستوى المحافظة، وبوابة الهيئة الملكية لمدينة الرياض
     لا تتضمّن مجموعة بيانات سكانية على مستوى الحي. آخر إحصاء رسمي متاح على هذا المستوى هو
     <b>مسح الأسرة والسكان لعام 1425هـ (2004م)</b>، وقد استُخرج من نشرة الهيئة الملكية الرسمية،
     ودُقّق حسابياً: كل صف تحقّقنا من تطابق مجاميعه الفرعية مع إجماليه.</p>
  <p>لذلك: خانة «عدد السكان (بيانات حديثة)» تعرض دائماً «لا تتوفر بيانات موثوقة حالياً»،
     ورقم 1425هـ يُعرض منفصلاً وموسوماً بسنته. الكثافة = عدد السكان ÷ المساحة، وتُحسب من رقم
     1425هـ فقط، وتحمل السنة نفسها. الأحياء التي طُوّرت بعد 2004م
     (${num(DATA.length - (META.popCoverage || 0))} حياً) لا تحمل أي رقم سكاني.
     ولم يُوزَّع إجمالي سكان الرياض على الأحياء ولم تُستخدم أي تقديرات.</p>
  <h3>المساحة</h3>
  <p>محسوبة من مضلّع حدود الحي بمعادلة Shoelace على إسقاط متري محلي، قبل أي تبسيط للعرض.
     إجمالي المساحة المغطاة ${num(Math.round(DATA.reduce((s, d) => s + d.area, 0)))} كم².</p>
  <h3>النطاق الجغرافي (لون الحي)</h3>
  <p>اللون يمثّل النطاق الجغرافي الرسمي للحي داخل الرياض (وسط · شمال · شرق · غرب · جنوب)
     كما تصنّفه الهيئة الملكية لمدينة الرياض في بياناتها المفتوحة —
     ${num(META.sectorOfficial || 0)} من ${num(DATA.length)} حياً مصنّفة رسمياً.
     الأحياء التي لا ترد في تلك البيانات استُنتج نطاقها من أقرب خمسة أحياء مصنّفة رسمياً،
     وتحمل في بطاقتها وسم «النطاق مُستنتج» بوضوح.</p>
  <h3>حدود هذه البيانات</h3>
  <ul>
    <li>القوائم ليست حصرية: تعرض ما هو مسجّل في المصادر أعلاه، لا كل ما يوجد فعلياً في الحي.</li>
    <li>بيانات OpenStreetMap تطوّعية، وقد تتفاوت دقّتها وتغطيتها من حي لآخر.</li>
    <li>أسماء الطرق مأخوذة من التقاطعات الرئيسية المسجّلة على بُعد 450 متراً من حدود الحي أو داخله.</li>
    <li>خرائط Google تُستخدم هنا لفتح موقع الحي فقط، ولم تُستخدم مصدراً لأي رقم في هذه الصفحة.</li>
  </ul>
  <p class="nb-srcline">تاريخ بناء طبقة البيانات: ${esc(META.built || '—')}.</p>`;

function openModal()  { $('#nb-modal').hidden = false; $('#nb-modal-x').focus(); }
function closeModal() { $('#nb-modal').hidden = true;  $('#nb-open-sources').focus(); }
$('#nb-open-sources').onclick = openModal;
$('#nb-modal-x').onclick = closeModal;
$('#nb-modal').addEventListener('click', (e) => { if (e.target.id === 'nb-modal') closeModal(); });
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  if (!$('#nb-modal').hidden) closeModal();
  else if (state.selected != null && document.activeElement !== input) resetView();
});

/* ── إصلاح مقاس الخريطة (تبويب مخفي / تغيير مقاس) ────────────────────── */
function invalidate() {
  requestAnimationFrame(() => {
    map.invalidateSize();
    // re-frame only while the view is still the untouched default — otherwise a
    // resize, a tab switch or a phone rotation would throw away where the user is
    if (!state.touched) map.fitBounds(ALL_BOUNDS, { padding: [18, 18], animate: false });
    renderLabels();
  });
}
['resize', 'load', 'pageshow', 'focus'].forEach((ev) => window.addEventListener(ev, invalidate));
document.addEventListener('visibilitychange', () => { if (!document.hidden) invalidate(); });
if (window.ResizeObserver) new ResizeObserver(() => invalidate()).observe($('#nb-mapwrap'));

/* ── الإقلاع ──────────────────────────────────────────────────────────── */
renderLegend();
wireStats();
renderLabels();
$('#nb-loading').hidden = true;
$('#nb-sub').textContent = `${num(DATA.length)} حياً · بيانات رسمية من الهيئة الملكية لمدينة الرياض`;

// QA hooks, mirroring the platform's convention
window.NB = { map, select, DATA, BY_ID, layers, state, renderLabels, resetView };
})();
