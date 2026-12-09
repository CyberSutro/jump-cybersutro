// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
// GRUPOS: compara a los atletas elegidos en un test y genera el reporte PDF grupal.
import { api } from '../api.js';
import { META, esc, $, $$, num, fmt, mLabel, mUnit, testInfo, testMetrics, primaryOf, fDate, signed } from '../util.js';
import { icon } from '../icons.js';
import { toast, reportPreview } from '../ui.js';
import { chart, dispose, groupBars, radarProfile, zBars, zClass } from '../charts.js';

const PERIODS = [[0, 'Todo el historial'], [30, 'Últimos 30 días'], [90, 'Últimos 3 meses'], [180, 'Últimos 6 meses'], [365, 'Último año']];
const SINGLE = ['sj', 'cmj', 'abk', 'dj', 'rj', 'rj15'];

export async function mount(root) {
  const G = { all: [], sel: new Set(), filter: '', sport: '', test: 'cmj', metric: '', days: 0, data: null, seq: 0 };
  try { G.all = await api.athletes(); } catch (e) { toast(esc(e.message), 'error'); }
  G.sel = new Set(G.all.map((a) => a.id));
  const tests = Object.keys(META.tests).filter((t) => SINGLE.includes(t));
  const sports = [...new Set(G.all.map((a) => a.sport).filter(Boolean))].sort();

  root.innerHTML = `<div class="grp">
    <div class="grp-head"><div><h1>${icon('group', 26)} Comparación grupal</h1>
      <p class="muted">Elige atletas, test y período. Compara un test o el perfil completo (todos los tests). El PDF incluye ranking, estadística del grupo y la posición de cada atleta.</p></div>
      <div class="grp-actions"><button class="btn" id="gprev">${icon('eye', 18)} Ver reporte</button>
        <button class="btn primary" id="gpdf">${icon('pdf', 18)} Reporte PDF grupal</button></div></div>
    <div class="grp-body">
      <aside class="card grp-side">
        <section class="field"><div class="field-h"><span>Test</span></div>
          <select id="gtest"><option value="all">★ Todos los tests (perfil completo)</option>${tests.map((t) => `<option value="${t}">${esc(testInfo(t).short)} · ${esc(testInfo(t).name)}</option>`).join('')}</select></section>
        <section class="field" id="gmetricf"><div class="field-h"><span>Métrica</span></div><select id="gmetric"></select></section>
        <section class="field"><div class="field-h"><span>Período</span></div>
          <select id="gdays">${PERIODS.map(([d, l]) => `<option value="${d}">${l}</option>`).join('')}</select></section>
        <section class="field"><div class="field-h"><span>Atletas <b id="gcount"></b></span>
          <span><button class="btn-link" id="gall">Todos</button> · <button class="btn-link" id="gnone">Ninguno</button></span></div>
          <input id="gq" placeholder="Buscar…" autocomplete="off">
          ${sports.length > 1 ? `<select id="gsport"><option value="">Todos los deportes</option>${sports.map((s) => `<option>${esc(s)}</option>`).join('')}</select>` : ''}
          <div class="grp-list" id="glist"></div></section>
      </aside>
      <main class="grp-main">
        <div class="kpis grp-kpis" id="gkpis"></div>
        <div class="card"><h3 id="gctitle">Ranking</h3><div class="chart grp-chart" id="gchart"></div>
          <p class="muted grp-legend" id="glegend"><i class="sw lime"></i> sobre la media más que la menor diferencia importante · <i class="sw cyan"></i> similar a la media · <i class="sw amber"></i> bajo la media · banda = media ± DE</p></div>
        <div class="card" id="gprofc" hidden><h3>Perfil del atleta frente al grupo</h3><div class="grp-prof">
          <div><select id="gpsel"></select><div class="chart" id="gradar"></div></div>
          <div class="muted" id="gptext"></div></div></div>
        <div class="card"><h3 id="gttitle">Detalle por atleta</h3><div class="tbl-wrap" id="gtable"></div></div>
      </main>
    </div></div>`;

  $('#gtest', root).value = G.test;
  G.test = $('#gtest', root).value;
  const fillMetrics = () => {
    $('#gmetricf', root).hidden = G.test === 'all';
    if (G.test === 'all') { G.metric = ''; return; }
    const ms = testMetrics(G.test).filter((k) => k !== 'contact_ms' || G.test === 'dj' || G.test.startsWith('rj'));
    G.metric = primaryOf(G.test);
    $('#gmetric', root).innerHTML = ms.map((k) => `<option value="${k}" ${k === G.metric ? 'selected' : ''}>${esc(mLabel(k))}${mUnit(k) ? ' (' + esc(mUnit(k)) + ')' : ''}</option>`).join('');
  };
  fillMetrics();

  function renderList() {
    const q = G.filter.toLowerCase();
    const vis = G.all.filter((a) => (!q || a.name.toLowerCase().includes(q)) && (!G.sport || a.sport === G.sport));
    $('#glist', root).innerHTML = vis.map((a) => `<label class="grp-ath ${G.sel.has(a.id) ? 'on' : ''}">
      <input type="checkbox" data-id="${a.id}" ${G.sel.has(a.id) ? 'checked' : ''}><span><b>${esc(a.name)}</b><small>${esc(a.sport || '—')}</small></span></label>`).join('')
      || '<p class="muted">Sin atletas.</p>';
    $('#gcount', root).textContent = `(${G.sel.size})`;
    $$('#glist input', root).forEach((c) => { c.onchange = () => { const id = +c.dataset.id; c.checked ? G.sel.add(id) : G.sel.delete(id); renderList(); load(); }; });
  }

  async function load() {
    const seq = ++G.seq;
    if (!G.sel.size) { G.data = null; render(); return; }
    try {
      const d = await api.group(params());
      if (seq !== G.seq) return;
      G.data = d; render();
    } catch (e) { toast(esc(e.message), 'error'); }
  }
  const params = () => ({ ids: [...G.sel].join(','), test: G.test, metric: G.metric, days: G.days });

  function renderAll() {
    const d = G.data, cols = d?.tests || [], rows = d?.athletes || [], ranked = rows.filter((r) => r.z_global != null);
    $('#gprofc', root).hidden = !cols.length;
    $('#gctitle', root).textContent = 'Ranking global · puntaje z promedio de todos los tests';
    $('#glegend', root).innerHTML = '<i class="sw lime"></i> z ≥ +0,2 · <i class="sw cyan"></i> similar a la media · <i class="sw amber"></i> z ≤ −0,2 · 0 = media del grupo';
    $('#gttitle', root).textContent = 'Mejor marca de cada atleta en cada test';
    const kp = (label, v, sub, hl) => `<div class="kpi ${hl ? 'hl' : ''}"><small>${label}</small><div class="v">${v}</div><div class="s">${sub}</div></div>`;
    const top = ranked[0];
    $('#gkpis', root).innerHTML = cols.length ? [
      kp('Atletas con datos', `${ranked.length}<i>de ${rows.length}</i>`, `${cols.length} tests comparados`, true),
      kp('Tests en el perfil', `${cols.length}`, cols.map((c) => testInfo(c.test_id).short).join(' · ')),
      kp('Mejor perfil global', top ? `${signed(top.z_global, 2)}<i>z</i>` : '—', top ? esc(top.name) : '—'),
      kp('Completitud', `${num(rows.reduce((a, r) => a + r.n_tests, 0) / Math.max(1, rows.length * cols.length) * 100, 0)}<i>%</i>`, 'celdas con dato'),
    ].join('') : '<p class="muted">Los atletas elegidos no tienen sesiones en el período.</p>';
    const el = $('#gchart', root);
    el.style.height = `${Math.max(200, ranked.length * 40 + 50)}px`;
    if (ranked.length) chart(el).setOption(zBars(rows), true); else dispose(el);
    $('#gtable', root).innerHTML = cols.length ? `<table class="tbl zmx"><thead><tr><th>#</th><th>Atleta</th>${cols.map((c) => `<th class="n">${esc(testInfo(c.test_id).short)}<small>${esc(mLabel(c.metric))}${mUnit(c.metric) ? ' · ' + esc(mUnit(c.metric)) : ''}</small></th>`).join('')}<th class="n">z global</th><th class="n">Tests</th></tr></thead>
      <tbody>${rows.map((r) => `<tr class="${r.z_global == null ? 'dim' : ''}"><td>${r.rank ?? '—'}</td><td><a href="#/athletes/${r.athlete_id}">${esc(r.name)}</a></td>
        ${cols.map((c) => { const x = r.cells[c.test_id]; return x ? `<td class="z ${zClass(x.z)}">${fmt(x.value, c.metric)}<small>z ${x.z == null ? '—' : signed(x.z, 2)}</small></td>` : '<td class="n">—</td>'; }).join('')}
        <td class="n"><b>${r.z_global == null ? '—' : signed(r.z_global, 2)}</b></td><td class="n">${r.n_tests}/${cols.length}</td></tr>`).join('')}
        <tr><td></td><td class="muted">Media ± DE del grupo</td>${cols.map((c) => `<td class="n muted">${fmt(c.stats.mean, c.metric)} ± ${fmt(c.stats.sd, c.metric)}</td>`).join('')}<td></td><td></td></tr></tbody></table>
      <p class="muted grp-legend"><i class="sw lime"></i> z ≥ +0,2 (sobre el grupo) · <i class="sw cyan"></i> similar · <i class="sw amber"></i> z ≤ −0,2 (bajo el grupo). Color más intenso = |z| ≥ 1.</p>` : '';
    const sel = $('#gpsel', root);
    const prev = +sel.value;
    sel.innerHTML = ranked.map((r) => `<option value="${r.athlete_id}">${esc(r.name)}</option>`).join('');
    if (ranked.some((r) => r.athlete_id === prev)) sel.value = String(prev);
    drawProfile();
  }
  function drawProfile() {
    const d = G.data; if (!d || G.test !== 'all') return;
    const r = d.athletes.find((x) => x.athlete_id === +$('#gpsel', root).value); const el = $('#gradar', root);
    if (!r) { dispose(el); $('#gptext', root).innerHTML = ''; return; }
    chart(el).setOption(radarProfile(r, d.tests), true);
    const parts = d.tests.map((c) => ({ c, x: r.cells[c.test_id] })).filter((o) => o.x && o.x.z != null).sort((a, b) => b.x.z - a.x.z);
    const nm = (o) => `<b>${esc(testInfo(o.c.test_id).short)}</b> (z ${signed(o.x.z, 2)})`;
    $('#gptext', root).innerHTML = parts.length ? `<p style="font-size:16px;line-height:1.55;color:var(--text-2)"><b style="color:var(--text)">${esc(r.name)}</b>: puntaje z global <b>${signed(r.z_global, 2)}</b> en ${r.n_tests} tests.<br>
      Fortaleza relativa: ${nm(parts[0])}.${parts.length > 1 ? `<br>Aspecto a mejorar respecto del grupo: ${nm(parts[parts.length - 1])}.` : ''}
      ${parts.length > 1 && parts[0].x.z - parts[parts.length - 1].x.z > 1 ? '<br>Perfil desequilibrado (más de 1 DE entre su mejor y su peor test): conviene priorizar el test más bajo.' : parts.length > 1 ? '<br>Perfil equilibrado entre tests.' : ''}</p>
      <p>La línea punteada es la media del grupo (z = 0); cada anillo equivale a 1 DE. Fuera del gráfico se recorta a ±2,5.</p>` : '';
  }

  function render() {
    if (G.test === 'all') return renderAll();
    $('#gprofc', root).hidden = true;
    $('#gttitle', root).textContent = 'Detalle por atleta';
    $('#glegend', root).innerHTML = '<i class="sw lime"></i> sobre la media más que la menor diferencia importante · <i class="sw cyan"></i> similar a la media · <i class="sw amber"></i> bajo la media · banda = media ± DE';
    const d = G.data, k = G.metric, st = d?.stats;
    $('#gctitle', root).textContent = `Ranking · ${testInfo(G.test).short} · ${mLabel(k)}${mUnit(k) ? ' (' + mUnit(k) + ')' : ''} · mejor marca del período`;
    const kp = (label, v, s, hl) => `<div class="kpi ${hl ? 'hl' : ''}"><small>${label}</small><div class="v">${v}</div><div class="s">${s}</div></div>`;
    $('#gkpis', root).innerHTML = st ? [
      kp('Media del grupo', `${fmt(st.mean, k)}<i>${esc(mUnit(k))}</i>`, `DE ${fmt(st.sd, k)} · n = ${st.n}`, true),
      kp('Mediana', `${fmt(st.median, k)}<i>${esc(mUnit(k))}</i>`, `rango ${fmt(st.min, k)} – ${fmt(st.max, k)}`),
      kp('Coef. de variación', `${num(st.cv, 1)}<i>%</i>`, st.cv == null ? 'se necesitan 2 atletas' : st.cv < 10 ? 'grupo homogéneo' : st.cv < 20 ? 'heterogeneidad moderada' : 'grupo muy heterogéneo'),
      kp('Menor diferencia importante', `${fmt(st.swc, k)}<i>${esc(mUnit(k))}</i>`, '0,2 × DE (Hopkins et al. 2009)'),
    ].join('') : '<p class="muted">Elige al menos un atleta con sesiones de este test.</p>';
    const el = $('#gchart', root);
    const rows = (d?.athletes || []);
    el.style.height = `${Math.max(220, rows.filter((r) => r.best != null).length * 40 + 60)}px`;
    if (rows.some((r) => r.best != null)) chart(el).setOption(groupBars(rows, k, st), true); else { dispose(el); el.innerHTML = '<p class="muted" style="padding:20px">Sin datos para este test en el período.</p>'; }
    $('#gtable', root).innerHTML = rows.length ? `<table class="tbl"><thead><tr><th>#</th><th>Atleta</th><th class="n">Mejor</th><th class="n">Media de sesiones</th><th class="n">z</th><th class="n">% media</th><th class="n">Cambio 1.ª → última</th><th class="n">Sesiones</th><th>Última</th></tr></thead>
      <tbody>${rows.map((r) => `<tr class="${r.best == null ? 'dim' : ''}"><td>${r.rank ?? '—'}</td><td><a href="#/athletes/${r.athlete_id}">${esc(r.name)}</a></td>
        <td class="n"><b>${fmt(r.best, k)}</b></td><td class="n">${fmt(r.mean_best, k)}</td><td class="n">${r.z == null ? '—' : signed(r.z, 2)}</td>
        <td class="n">${r.pct_of_mean == null ? '—' : num(r.pct_of_mean, 0) + ' %'}</td><td class="n">${r.change_pct == null ? '—' : signed(r.change_pct, 1) + ' %'}</td>
        <td class="n">${r.n_sessions}</td><td>${fDate(r.last_date)}</td></tr>`).join('')}</tbody></table>` : '';
  }

  $('#gtest', root).onchange = (e) => { G.test = e.target.value; G.data = null; fillMetrics(); load(); };
  $('#gpsel', root).onchange = drawProfile;
  $('#gmetric', root).onchange = (e) => { G.metric = e.target.value; load(); };
  $('#gdays', root).onchange = (e) => { G.days = +e.target.value; load(); };
  $('#gq', root).oninput = (e) => { G.filter = e.target.value; renderList(); };
  if ($('#gsport', root)) $('#gsport', root).onchange = (e) => { G.sport = e.target.value; renderList(); };
  const visibleIds = () => $$('#glist input', root).map((c) => +c.dataset.id);
  $('#gall', root).onclick = () => { visibleIds().forEach((id) => G.sel.add(id)); renderList(); load(); };
  $('#gnone', root).onclick = () => { visibleIds().forEach((id) => G.sel.delete(id)); renderList(); load(); };
  const guard = () => { if (!(G.data?.stats || G.data?.tests?.length)) { toast('Elige atletas con sesiones de este test.', 'error'); return false; } return true; };
  $('#gprev', root).onclick = () => guard() && reportPreview({ group: params() });
  $('#gpdf', root).onclick = async (e) => {
    if (!guard()) return;
    const b = e.currentTarget; b.disabled = true; b.classList.add('busy');
    try { const r = await api.groupReport(params()); toast(`PDF guardado en <b>${esc(r?.path || '~/Documentos/JUMP-CYBERSUTRO/')}</b>`, 'ok', 7000); }
    catch (err) { toast(esc(err.message), 'error'); }
    finally { b.disabled = false; b.classList.remove('busy'); }
  };

  renderList(); load();
  return () => { dispose($('#gchart', root)); dispose($('#gradar', root)); };
}
