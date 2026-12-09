// Temas ECharts propios ("cyber-dark" para la app, "cyber-light" para el reporte) y constructores de gráficos.
// Paleta validada (OKLCH/CVD) contra la superficie de cada tema.
import { META, esc, num, fmt, mLabel, mUnit, mDec, mHib, fDate, fShort, parseDate } from './util.js';

const echarts = window.echarts;
const FONT = '"Inter", "Adwaita Sans", "Cantarell", system-ui, sans-serif';

export const PAL = {
  dark: { a: '#10A9C4', b: '#6DB01A', c: '#9A7BF3', d: '#D47E08', best: '#B4EA3A', bestDim: '#6DB01A', mute: '#3A4658',
    text: '#E8EEF5', text2: '#A9B6C8', text3: '#8593A8', grid: '#1F2937', axis: '#2E3B4F', surface: '#121821', band: 'rgba(16,169,196,.16)', tipBg: '#0E141C' },
  light: { a: '#0891B2', b: '#65A30D', c: '#7C3AED', d: '#D97706', best: '#4D7C0F', bestDim: '#65A30D', mute: '#CBD5E1',
    text: '#0F172A', text2: '#334155', text3: '#5B6B80', grid: '#E5EAF0', axis: '#CBD5E1', surface: '#FFFFFF', band: 'rgba(8,145,178,.13)', tipBg: '#FFFFFF' },
};

function theme(p) {
  const axis = { axisLine: { lineStyle: { color: p.axis } }, axisTick: { show: false }, axisLabel: { color: p.text3, fontSize: 12 },
    splitLine: { lineStyle: { color: p.grid } }, nameTextStyle: { color: p.text3, fontSize: 12 } };
  return {
    color: [p.a, p.b, p.c, p.d], backgroundColor: 'transparent',
    textStyle: { fontFamily: FONT, color: p.text2 },
    title: { textStyle: { color: p.text, fontWeight: 600 } },
    legend: { textStyle: { color: p.text2, fontSize: 12 }, itemWidth: 14, itemHeight: 8, icon: 'roundRect' },
    tooltip: { backgroundColor: p.tipBg, borderColor: p.axis, borderWidth: 1, padding: [8, 12], textStyle: { color: p.text, fontSize: 13 },
      extraCssText: 'border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.25);' },
    categoryAxis: axis, valueAxis: { ...axis, axisLine: { show: false } }, timeAxis: axis,
    line: { symbolSize: 8, lineStyle: { width: 2 } }, bar: { itemStyle: { borderRadius: [4, 4, 0, 0] } },
  };
}
if (echarts) { echarts.registerTheme('cyber-dark', theme(PAL.dark)); echarts.registerTheme('cyber-light', theme(PAL.light)); }

// Crea (o reutiliza) un gráfico con auto‑resize.
export function chart(el, mode = 'dark', print = false) {
  let c = echarts.getInstanceByDom(el);
  if (!c) {
    c = echarts.init(el, mode === 'light' ? 'cyber-light' : 'cyber-dark', { renderer: print ? 'svg' : 'canvas' });
    if (!print) { const ro = new ResizeObserver(() => c.resize()); ro.observe(el); c.__ro = ro; }
  }
  return c;
}
export function dispose(el) { const c = el && echarts.getInstanceByDom(el); if (c) { c.__ro?.disconnect(); c.dispose(); } }

const tipRow = (color, label, value) => `<div style="display:flex;gap:14px;justify-content:space-between;align-items:center"><span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:${color};margin-right:6px"></span>${label}</span><b style="font-variant-numeric:tabular-nums">${value}</b></div>`;

// Barras de la sesión: un salto por barra, media como línea, mejor salto resaltado, excluidos en gris.
export function sessionBars(jumps, k, { mode = 'dark', print = false, bestId = null, lastId = null, animate = true } = {}) {
  const p = PAL[mode];
  const valid = jumps.filter((j) => !j.excluded && j.metrics?.[k] != null);
  const mean = valid.length ? valid.reduce((a, j) => a + j.metrics[k], 0) / valid.length : null;
  if (bestId == null && valid.length) bestId = valid.reduce((a, b) => (mHib(k) ? (b.metrics[k] > a.metrics[k] ? b : a) : (b.metrics[k] < a.metrics[k] ? b : a))).id;
  const d = mDec(k), u = mUnit(k);
  const data = jumps.map((j) => {
    const isBest = j.id === bestId, isLast = j.id === lastId;
    return {
      value: j.metrics?.[k] ?? null, jump: j,
      itemStyle: { color: j.excluded ? p.mute : isBest ? p.best : p.a, opacity: j.excluded ? 0.55 : 1,
        decal: j.excluded ? { symbol: 'rect', dashArrayX: [1, 0], dashArrayY: [2, 4], rotation: Math.PI / 4, color: 'rgba(255,255,255,.18)' } : null },
      label: { show: (isBest || isLast) && !j.excluded, position: 'top', color: p.text, fontWeight: 700, fontSize: print ? 10 : 14,
        formatter: () => (isBest ? '★ ' : '') + num(j.metrics?.[k], d) },
    };
  });
  return {
    animation: !print && animate, animationDuration: 450, animationDurationUpdate: 300, animationEasing: 'cubicOut',
    grid: { left: 8, right: print ? 70 : 96, top: print ? 22 : 34, bottom: 4, containLabel: true },
    tooltip: { trigger: 'item', formatter: (it) => {
      const j = it.data.jump;
      return `<div style="font-weight:700;margin-bottom:4px">Salto ${j.idx ?? it.dataIndex + 1}${j.excluded ? ' · <span style="color:' + p.text3 + '">excluido</span>' : ''}</div>`
        + Object.keys(j.metrics || {}).filter((m) => j.metrics[m] != null).map((m) => tipRow(m === k ? p.a : p.mute, META.metrics[m]?.label || m, fmt(j.metrics[m], m, true))).join('');
    } },
    xAxis: { type: 'category', data: jumps.map((j, i) => String(j.idx ?? i + 1)), name: print ? '' : 'Salto', nameLocation: 'end', nameGap: 6,
      axisLabel: { fontSize: print ? 9 : 12 } },
    yAxis: { type: 'value', name: u, nameGap: 10, scale: false, axisLabel: { fontSize: print ? 9 : 12, formatter: (v) => num(v, 0) }, splitNumber: 4 },
    series: [{
      type: 'bar', data, barMaxWidth: print ? 28 : 52, barCategoryGap: '28%',
      markLine: mean == null ? undefined : { silent: true, symbol: 'none',
        lineStyle: { color: p.text2, type: [6, 4], width: 1.5 },
        label: { position: 'end', color: p.text2, fontSize: print ? 9 : 12, formatter: `Media\n${num(mean, d)}` },
        data: [{ yAxis: mean }] },
    }],
  };
}

// TV y TC por salto (misma unidad ms, un solo eje).
export function flightContact(jumps, { mode = 'dark', print = false } = {}) {
  const p = PAL[mode];
  const xs = jumps.map((j, i) => String(j.idx ?? i + 1));
  const ser = (name, key, color) => ({ name, type: 'line', smooth: 0.2, symbol: 'circle', symbolSize: print ? 5 : 8, showSymbol: true,
    lineStyle: { width: 2, color }, itemStyle: { color, borderColor: p.surface, borderWidth: 2 },
    data: jumps.map((j) => ({ value: j.excluded ? null : (j[key] ?? j.metrics?.[key] ?? null) })), connectNulls: true });
  return {
    animation: !print, animationDuration: 350,
    grid: { left: 8, right: 16, top: 36, bottom: 4, containLabel: true },
    legend: { top: 0, right: 8, data: ['Tiempo de vuelo', 'Tiempo de contacto'], textStyle: { fontSize: print ? 9 : 12 } },
    tooltip: { trigger: 'axis', axisPointer: { type: 'line', lineStyle: { color: p.axis } },
      formatter: (its) => `<div style="font-weight:700;margin-bottom:4px">Salto ${its[0].axisValue}</div>` + its.map((it) => tipRow(it.color, it.seriesName, it.value == null ? '—' : num(it.value, 0) + ' ms')).join('') },
    xAxis: { type: 'category', data: xs, boundaryGap: false, axisLabel: { fontSize: print ? 9 : 12 } },
    yAxis: { type: 'value', name: 'ms', min: 0, axisLabel: { fontSize: print ? 9 : 12 }, splitNumber: 4 },
    series: [ser('Tiempo de vuelo', 'flight_ms', p.a), ser('Tiempo de contacto', 'contact_ms', p.d)],
  };
}

// Evolución: mejor por sesión (línea), media (discontinua) y banda media ± DE.
export function evolution(hist, k, { mode = 'dark', print = false, onClick = null } = {}) {
  const p = PAL[mode], d = mDec(k);
  const pts = (hist || []).map((h) => ({ ...h, t: parseDate(h.date)?.getTime() })).filter((h) => h.t).sort((a, b) => a.t - b.t);
  const lower = pts.map((h) => [h.t, h.mean != null && h.sd != null ? h.mean - h.sd : null]);
  const width = pts.map((h) => [h.t, h.sd != null ? 2 * h.sd : null]);
  let pr = null;
  for (const h of pts) if (h.best != null && (pr == null || (mHib(k) ? h.best > pr.best : h.best < pr.best))) pr = h;
  const opt = {
    animation: !print, animationDuration: 500,
    grid: { left: 8, right: 22, top: 48, bottom: 4, containLabel: true },
    legend: { top: 0, right: 8, data: ['Mejor', 'Media', 'Media ± DE'], textStyle: { fontSize: print ? 9 : 12 } },
    tooltip: { trigger: 'axis', axisPointer: { type: 'line', lineStyle: { color: p.axis } }, formatter: (its) => {
      const h = pts[its[0].dataIndex]; if (!h) return '';
      return `<div style="font-weight:700;margin-bottom:4px">${fDate(h.date)}</div>`
        + tipRow(p.a, 'Mejor', fmt(h.best, k, true)) + tipRow(p.text2, 'Media ± DE', `${num(h.mean, d)} ± ${num(h.sd, d)}`) + tipRow(p.mute, 'Saltos', h.n ?? '—');
    } },
    xAxis: { type: 'time', axisLabel: { fontSize: print ? 9 : 12, formatter: (v) => fShort(new Date(v).toISOString()), hideOverlap: true }, splitLine: { show: false } },
    yAxis: { type: 'value', name: mUnit(k), scale: true, axisLabel: { fontSize: print ? 9 : 12 }, splitNumber: 4 },
    series: [
      { name: '_base', type: 'line', data: lower, stack: 'band', symbol: 'none', lineStyle: { opacity: 0 }, silent: true, tooltip: { show: false } },
      { name: 'Media ± DE', type: 'line', data: width, stack: 'band', symbol: 'none', lineStyle: { opacity: 0 }, areaStyle: { color: p.band }, silent: true, itemStyle: { color: p.band } },
      { name: 'Media', type: 'line', data: pts.map((h) => [h.t, h.mean]), symbol: 'none', lineStyle: { width: 1.5, type: [5, 4], color: p.text2 }, itemStyle: { color: p.text2 } },
      { name: 'Mejor', type: 'line', data: pts.map((h) => ({ value: [h.t, h.best], sid: h.session_id })), symbol: 'circle', symbolSize: print ? 5 : 8,
        lineStyle: { width: 2.2, color: p.a }, itemStyle: { color: p.a, borderColor: p.surface, borderWidth: 2 },
        markPoint: pr ? { symbol: 'pin', symbolSize: print ? 34 : 46, itemStyle: { color: p.best }, label: { color: mode === 'dark' ? '#0A0E13' : '#fff', fontWeight: 700, fontSize: print ? 8 : 10, formatter: 'RP' },
          data: [{ coord: [pr.t, pr.best] }] } : undefined },
    ],
  };
  return opt;
}

// Mini sparkline (tarjetas de récords)
export function spark(values, { mode = 'dark' } = {}) {
  const p = PAL[mode];
  return { animation: false, grid: { left: 2, right: 2, top: 4, bottom: 2 }, xAxis: { type: 'category', show: false, data: values.map((_, i) => i) },
    yAxis: { type: 'value', show: false, scale: true }, tooltip: { show: false },
    series: [{ type: 'line', data: values, symbol: 'none', smooth: 0.3, lineStyle: { width: 1.6, color: p.a }, areaStyle: { color: p.band } }] };
}

// Ranking grupal: barra horizontal por atleta (mejor marca), banda media ± DE y línea de la media.
// Color según la diferencia con la media del grupo frente a la menor diferencia importante (SWC):
// sobre la media + SWC = verde, dentro de ± SWC = cian, bajo la media − SWC = ámbar.
export function groupBars(rows, k, stats, { mode = 'dark', print = false } = {}) {
  const p = PAL[mode], d = mDec(k), hib = mHib(k);
  const list = rows.filter((r) => r.best != null).slice().reverse();   // el primero del ranking queda arriba
  const m = stats?.mean, sd = stats?.sd, swc = stats?.swc ?? 0;
  const colorOf = (v) => {
    if (m == null || !swc) return p.a;
    const diff = hib ? v - m : m - v;
    return diff > swc ? p.best : diff < -swc ? p.d : p.a;
  };
  return {
    animation: !print, animationDuration: 450,
    grid: { left: 8, right: print ? 40 : 56, top: print ? 26 : 34, bottom: 4, containLabel: true },
    tooltip: { trigger: 'item', formatter: (it) => {
      const r = it.data.row;
      return `<div style="font-weight:700;margin-bottom:4px">${r.rank}. ${esc(r.name)}</div>`
        + tipRow(it.color, 'Mejor', fmt(r.best, k, true)) + tipRow(p.mute, 'Puntaje z', r.z == null ? '—' : num(r.z, 2))
        + tipRow(p.mute, '% de la media', r.pct_of_mean == null ? '—' : num(r.pct_of_mean, 0) + ' %') + tipRow(p.mute, 'Sesiones', r.n_sessions);
    } },
    xAxis: { type: 'value', name: mUnit(k), scale: false, axisLabel: { fontSize: print ? 9 : 12 }, splitNumber: 5 },
    yAxis: { type: 'category', data: list.map((r) => r.name), axisLabel: { fontSize: print ? 9 : 13, color: p.text, width: print ? 120 : 170, overflow: 'truncate' } },
    series: [{
      type: 'bar', barMaxWidth: print ? 16 : 26, barCategoryGap: '32%', itemStyle: { borderRadius: [0, 4, 4, 0] },
      data: list.map((r) => ({ value: r.best, row: r, itemStyle: { color: colorOf(r.best) } })),
      label: { show: true, position: 'right', color: p.text, fontWeight: 700, fontSize: print ? 9 : 12, formatter: (it) => num(it.value, d) },
      markArea: m != null && sd ? { silent: true, itemStyle: { color: p.band }, label: { show: false }, data: [[{ xAxis: m - sd }, { xAxis: m + sd }]] } : undefined,
      markLine: m == null ? undefined : { silent: true, symbol: 'none', lineStyle: { color: p.text2, type: [6, 4], width: 1.5 },
        label: { position: 'end', color: p.text2, fontSize: print ? 9 : 12, formatter: `Media ${num(m, d)}` }, data: [{ xAxis: m }] },
    }],
  };
}

// Perfil multitest de un atleta: radar del puntaje z en cada test frente a la media del grupo (z = 0).
export function radarProfile(row, tests, { mode = 'dark', print = false, title = null } = {}) {
  const p = PAL[mode], LIM = 2.5;
  const ind = tests.map((c) => ({ name: META.tests[c.test_id]?.short || c.test_id, min: -LIM, max: LIM }));
  const zs = tests.map((c) => row.cells?.[c.test_id]?.z ?? null);
  const clamp = (z) => (z == null ? -LIM : Math.max(-LIM, Math.min(LIM, z)));
  return {
    animation: !print, animationDuration: 450,
    title: title ? { text: title, left: 'center', top: 0, textStyle: { fontSize: print ? 10 : 14, fontWeight: 700, color: p.text } } : undefined,
    tooltip: print ? undefined : { trigger: 'item', formatter: () => `<div style="font-weight:700;margin-bottom:4px">${esc(row.name)}</div>`
      + tests.map((c, i) => tipRow(p.a, ind[i].name, zs[i] == null ? 'sin dato' : `z ${zs[i] > 0 ? '+' : ''}${num(zs[i], 2)} · ${fmt(row.cells[c.test_id].value, c.metric, true)}`)).join('') },
    radar: { indicator: ind, radius: print ? '62%' : '66%', center: ['50%', title ? '56%' : '52%'], splitNumber: 5, shape: 'polygon',
      axisName: { color: p.text2, fontSize: print ? 8 : 12, fontWeight: 600 },
      splitLine: { lineStyle: { color: p.grid } }, splitArea: { show: false }, axisLine: { lineStyle: { color: p.grid } } },
    series: [{ type: 'radar', symbol: 'circle', symbolSize: print ? 3 : 6, data: [
      { value: tests.map(() => 0), name: 'Media del grupo', lineStyle: { color: p.text3, type: [4, 3], width: 1.2 }, itemStyle: { color: p.text3 }, symbol: 'none', areaStyle: { opacity: 0 } },
      { value: zs.map(clamp), name: row.name, lineStyle: { color: p.a, width: 2 }, itemStyle: { color: p.a }, areaStyle: { color: p.band } },
    ] }],
  };
}

// Ranking global por puntaje z promedio (barras divergentes alrededor de 0 = media del grupo).
export function zBars(rows, { mode = 'dark', print = false } = {}) {
  const p = PAL[mode];
  const list = rows.filter((r) => r.z_global != null).slice().reverse();
  return {
    animation: !print, animationDuration: 450,
    grid: { left: 8, right: print ? 36 : 48, top: 10, bottom: 4, containLabel: true },
    tooltip: print ? undefined : { trigger: 'item', formatter: (it) => `<b>${esc(it.name)}</b><br>z global ${num(it.value, 2)} · ${it.data.n} tests` },
    xAxis: { type: 'value', min: (v) => Math.min(-1, Math.floor(v.min * 2) / 2), max: (v) => Math.max(1, Math.ceil(v.max * 2) / 2), axisLabel: { fontSize: print ? 9 : 12 }, name: 'z', splitNumber: 6 },
    yAxis: { type: 'category', data: list.map((r) => r.name), axisLabel: { fontSize: print ? 9 : 13, color: p.text, width: print ? 120 : 170, overflow: 'truncate' }, axisLine: { show: false } },
    series: [{ type: 'bar', barMaxWidth: print ? 14 : 24, data: list.map((r) => ({ value: r.z_global, n: r.n_tests,
      itemStyle: { color: r.z_global >= 0.2 ? p.best : r.z_global <= -0.2 ? p.d : p.a, borderRadius: r.z_global >= 0 ? [0, 4, 4, 0] : [4, 0, 0, 4] } })),
      label: { show: true, position: 'right', color: p.text, fontWeight: 700, fontSize: print ? 9 : 12, formatter: (it) => (it.value > 0 ? '+' : '') + num(it.value, 2) },
      markLine: { silent: true, symbol: 'none', lineStyle: { color: p.text2, width: 1.2 }, label: { show: false }, data: [{ xAxis: 0 }] } }],
  };
}

// Color de celda según el puntaje z (tabla multitest).
export function zClass(z) { return z == null ? '' : z >= 1 ? 'z-hi2' : z >= 0.2 ? 'z-hi' : z > -0.2 ? 'z-mid' : z > -1 ? 'z-lo' : 'z-lo2'; }
