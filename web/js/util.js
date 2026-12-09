// Utilidades compartidas (app y reporte): formato es-CL, métricas genéricas, estadística, DOM.

// En el Mac las teclas F1–F5 son de brillo/volumen: los atajos son ⌘1–⌘5 (F1–F5 siguen andando con fn).
export const IS_MAC = /Mac/.test(navigator.platform || navigator.userAgent);
export const keyLabel = (fkey) => (IS_MAC && /^F\d$/.test(fkey) ? '⌘' + fkey.slice(1) : fkey);
export const DEFAULT_AUTHOR = { name: 'Luis Salinas', titles: ['Tecnólogo en Deportes y Recreación', 'Magíster en Ciencias de la Salud y el Deporte', 'Ingeniero en Ciberseguridad'],
  credit: 'Luis Salinas · Tecnólogo en Deportes y Recreación · Magíster en Ciencias de la Salud y el Deporte · Ingeniero en Ciberseguridad', license: 'GPL-3.0-or-later', website: 'https://adansalinas.cl' };
export const META = { tests: {}, metrics: {}, app: { name: 'JUMP-CYBERSUTRO', version: '', author: DEFAULT_AUTHOR } };
export function setMeta(m) { Object.assign(META, m || {}); META.app = { name: 'JUMP-CYBERSUTRO', ...(META.app || {}) }; }
export function author() {
  const a = META.app?.author;
  if (!a || !a.name) return DEFAULT_AUTHOR;
  const titles = Array.isArray(a.titles) && a.titles.length ? a.titles : DEFAULT_AUTHOR.titles;
  return { ...DEFAULT_AUTHOR, ...a, titles, credit: a.credit || [a.name, ...titles].join(' · ') };
}
export const licenseShort = (l) => String(l || 'GPL-3.0-or-later').replace(/-or-later$/, '+').replace(/-only$/, '');
// Sitio web del autor como enlace (app y reporte)
export function siteHTML() {
  const w = author().website; if (!w) return '';
  return `<a class="site" href="${esc(w)}" target="_blank" rel="noopener">${esc(w.replace(/^https?:\/\//, '').replace(/\/$/, ''))}</a>`;
}
// Pie de crédito del autor (app y reporte)
export function creditHTML() {
  const a = author();
  return `<span class="credit"><b>${esc(a.name)}</b>${a.titles.map((t) => `<span class="dot">·</span><span>${esc(t)}</span>`).join('')}</span>`;
}

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const nfCache = {};
export function num(v, d = 1) {
  if (v == null || v === '' || Number.isNaN(+v)) return '—';
  const f = (nfCache[d] ||= new Intl.NumberFormat('es-CL', { minimumFractionDigits: d, maximumFractionDigits: d }));
  return f.format(+v).replace('-', '−');
}
export function signed(v, d = 1) { if (v == null || Number.isNaN(+v)) return '—'; return (v > 0 ? '+' : v < 0 ? '' : '±') + num(v, d); }

export const metricInfo = (k) => META.metrics[k] || { label: k, unit: '', decimals: 1, higher_is_better: true };
export const mLabel = (k) => metricInfo(k).label;
export const mUnit = (k) => metricInfo(k).unit || '';
export const mDec = (k) => metricInfo(k).decimals ?? 1;
export const mHib = (k) => metricInfo(k).higher_is_better !== false;
export function fmt(v, k, withUnit = false) { const s = num(v, mDec(k)); return withUnit && mUnit(k) && s !== '—' ? `${s} ${mUnit(k)}` : s; }
export const testInfo = (id) => META.tests[id] || { name: id, short: id, metrics: ['height_cm', 'flight_ms'], protocol: [], primary_metric: 'height_cm', mode: 'single' };
export const testMetrics = (id) => testInfo(id).metrics?.length ? testInfo(id).metrics : ['height_cm', 'flight_ms'];
export const primaryOf = (id) => testInfo(id).primary_metric || 'height_cm';
export const isContinuous = (id) => testInfo(id).mode === 'continuous';
export const usesContact = (id) => !!testInfo(id).uses_contact;

// ---------- fechas ----------
const pad = (n) => String(n).padStart(2, '0');
export function parseDate(iso) { if (!iso) return null; const d = new Date(String(iso).replace(' ', 'T')); return Number.isNaN(+d) ? null : d; }
export function fDate(iso) { const d = parseDate(iso); return d ? `${pad(d.getDate())}-${pad(d.getMonth() + 1)}-${d.getFullYear()}` : '—'; }
export function fDateTime(iso) { const d = parseDate(iso); return d ? `${fDate(iso)} ${pad(d.getHours())}:${pad(d.getMinutes())}` : '—'; }
const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sept', 'oct', 'nov', 'dic'];
export function fShort(iso) { const d = parseDate(iso); return d ? `${d.getDate()} ${MES[d.getMonth()]}` : '—'; }
export function fLong(iso) { const d = parseDate(iso); return d ? `${d.getDate()} de ${['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'][d.getMonth()]} de ${d.getFullYear()}` : '—'; }
export function age(birth) { const b = parseDate(birth); if (!b) return null; const n = new Date(); let a = n.getFullYear() - b.getFullYear(); if (n < new Date(n.getFullYear(), b.getMonth(), b.getDate())) a--; return a; }
export const sexLabel = (s) => ({ F: 'Femenino', M: 'Masculino', f: 'Femenino', m: 'Masculino', X: 'Otro' }[s] || (s ? String(s) : '—'));
export const initials = (name) => String(name || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();

// ---------- estadística local (respaldo si el servidor aún no envía stats) ----------
export function localStats(jumps, k) {
  const v = (jumps || []).filter((j) => !j.excluded).map((j) => j.metrics?.[k]).filter((x) => x != null && !Number.isNaN(+x)).map(Number);
  if (!v.length) return null;
  const n = v.length, mean = v.reduce((a, b) => a + b, 0) / n;
  const sd = n > 1 ? Math.sqrt(v.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1)) : 0;
  return { n, mean, sd, cv: mean ? (sd / mean) * 100 : 0, min: Math.min(...v), max: Math.max(...v), best: mHib(k) ? Math.max(...v) : Math.min(...v) };
}
export function statsFor(session, k) {
  const valid = (session?.jumps || []).filter((j) => !j.excluded).length;
  const s = session?.stats?.[k];
  if (s && (!session.jumps || s.n === valid)) return s;
  return localStats(session?.jumps, k) || s || null;
}
export function bestJump(session, k) {
  const v = (session?.jumps || []).filter((j) => !j.excluded && j.metrics?.[k] != null);
  if (!v.length) return null;
  return v.reduce((a, b) => (mHib(k) ? (b.metrics[k] > a.metrics[k] ? b : a) : (b.metrics[k] < a.metrics[k] ? b : a)));
}
// valor "mejor" de una sesión resumida (sin jumps) para la métrica k
export function sessionBest(s, k) {
  if (s?.stats?.[k]?.best != null) return s.stats[k].best;
  if (typeof s?.best === 'number' && k === primaryOf(s.test_id)) return s.best;
  if (s?.best && typeof s.best === 'object') return s.best.metrics?.[k] ?? s.best[k] ?? null;
  return null;
}
export const sessionCount = (s) => s?.jumps?.length ?? s?.n_jumps ?? s?.stats?.[primaryOf(s?.test_id)]?.n ?? s?.stats?.height_cm?.n ?? null;
export const better = (k, a, b) => (b == null ? true : mHib(k) ? a > b : a < b);

export const RATING = {
  bajo: { label: 'Bajo', cls: 'r-low' }, normal: { label: 'Normal', cls: 'r-mid' },
  bueno: { label: 'Bueno', cls: 'r-good' }, excelente: { label: 'Excelente', cls: 'r-top' },
};
export const ratingInfo = (r) => RATING[String(r || '').toLowerCase()] || { label: r || '—', cls: 'r-mid' };

// Resumen genérico: {k: número} o {k: {label, value, unit}}
export function summaryItems(summary) {
  const out = [];
  for (const [k, v] of Object.entries(summary || {})) {
    if (v == null) continue;
    if (typeof v === 'object' && !Array.isArray(v) && 'value' in v) out.push({ label: v.label || humanize(k), value: typeof v.value === 'number' ? num(v.value, v.decimals ?? (Number.isInteger(v.value) ? 0 : 2)) : esc(v.value), unit: v.unit || '' });
    else if (typeof v === 'number') out.push({ label: META.metrics[k]?.label || humanize(k), value: META.metrics[k] ? fmt(v, k) : num(v, Number.isInteger(v) ? 0 : 2), unit: META.metrics[k]?.unit || (k.endsWith('_pct') ? '%' : '') });
    else if (typeof v === 'string') out.push({ label: humanize(k), value: esc(v), unit: '' });
  }
  return out;
}
const DICT = { fatigue: 'fatiga', pct: '%', mean: 'media', best: 'mejor', idx: 'n.º', jump: 'salto', stability: 'estabilidad', index: 'índice', n: 'n' };
export function humanize(k) { const s = String(k).split('_').map((w) => DICT[w] || w).join(' '); return s.charAt(0).toUpperCase() + s.slice(1); }

// ---------- DOM ----------
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
export function html(strings, ...vals) { return strings.reduce((a, s, i) => a + s + (i < vals.length ? (vals[i] ?? '') : ''), ''); }

// Logo: marca simple (alfombra + trayectoria de salto), sin imitar marcas existentes.
export function logoSVG(size = 36, light = false) {
  const g = light ? '#0E7490' : '#2CD5EE', l = light ? '#4D7C0F' : '#B4EA3A', ink = light ? '#0F172A' : '#E8EEF5';
  return `<svg width="${size}" height="${size}" viewBox="0 0 48 48" aria-hidden="true" class="logo-mark">
    <rect x="2" y="2" width="44" height="44" rx="12" fill="none" stroke="${g}" stroke-opacity=".35" stroke-width="2"/>
    <path d="M10 36 C 16 8, 32 8, 38 36" fill="none" stroke="${g}" stroke-width="3.2" stroke-linecap="round" stroke-dasharray="2.5 5.5"/>
    <circle cx="24" cy="15.2" r="4.2" fill="${l}"/>
    <rect x="8" y="37" width="32" height="4" rx="2" fill="${ink}"/>
  </svg>`;
}
export function wordmark(light = false) {
  return `<span class="wordmark${light ? ' light' : ''}"><b>JUMP</b><i>-</i><span>CYBERSUTRO</span></span>`;
}
