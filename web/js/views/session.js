// DETALLE DE SESIÓN: estadísticas, gráficos, tabla editable y exportación.
import { api } from '../api.js';
import { on } from '../store.js';
import { esc, $, $$, num, fmt, mLabel, mUnit, primaryOf, testInfo, testMetrics, usesContact, isContinuous, statsFor, bestJump,
  fDateTime, summaryItems } from '../util.js';
import { icon } from '../icons.js';
import { toast, confirmDlg, reportPreview, generatePdf } from '../ui.js';
import { chart, dispose, sessionBars, flightContact } from '../charts.js';

export async function mount(root, params) {
  const id = +params[0];
  const S = { s: null, metric: 'height_cm' };
  const off = [];

  async function load() {
    try { S.s = await api.session(id); render(); }
    catch (e) { root.innerHTML = `<div class="card" style="padding:48px;text-align:center"><p>${esc(e.message)}</p><a class="btn" href="#/athletes">Volver a atletas</a></div>`; }
  }

  function render() {
    const s = S.s, t = testInfo(s.test_id), ms = testMetrics(s.test_id);
    if (!ms.includes(S.metric)) S.metric = ms[0];
    const js = (s.jumps || []).slice().sort((a, b) => a.idx - b.idx);
    const bid = bestJump(s, 'height_cm')?.id;
    $$('.ch', root).forEach(dispose);
    const sum = summaryItems(s.summary);
    const tv = usesContact(s.test_id) && js.length > 1;
    root.innerHTML = `<div class="sessv">
      <a class="backlink" href="#/athletes/${s.athlete_id}">${icon('back', 18)} ${esc(s.athlete_name)}</a>
      <header class="shead">
        <div>
          <h1><span class="tbadge" style="font-size:16px;height:30px">${esc(t.short)}</span> ${esc(t.name)} ${s.closed ? '' : '<span class="badge-open">en curso</span>'}</h1>
          <p>${esc(s.athlete_name)} · ${fDateTime(s.created_at)} · Sesión #${s.id} · Masa ${num(s.body_mass, 1)} kg${s.extra_mass ? ` + ${num(s.extra_mass, 1)} kg extra` : ''}${s.drop_height_cm != null ? ` · Caída ${num(s.drop_height_cm, 0)} cm` : ''}</p>
        </div>
        <div class="acts">
          <button class="btn" id="prev">${icon('eye', 18)} Ver reporte</button>
          <button class="btn primary" id="pdf">${icon('pdf', 18)} Reporte PDF</button>
          <a class="btn" href="${api.exportUrl(s.id, 'xlsx')}" download>${icon('table', 18)} Excel</a>
          <a class="btn" href="${api.exportUrl(s.id, 'csv')}" download>${icon('download', 18)} CSV</a>
          <button class="btn-icon del" id="del" title="Eliminar sesión" aria-label="Eliminar sesión">${icon('trash', 20)}</button>
        </div>
      </header>
      <div class="kpirow">${ms.map((k) => { const st = statsFor(s, k);
        return `<div class="card kpi ${k === primaryOf(s.test_id) ? 'kpi-best' : ''}"><small>${esc(mLabel(k))} · mejor</small>
          <div class="kpi-v">${fmt(st?.best, k)}<i>${esc(mUnit(k))}</i></div>
          <div class="kpi-s">Media ${fmt(st?.mean, k)} ± ${fmt(st?.sd, k)} · CV ${num(st?.cv, 1)} %</div></div>`; }).join('')}</div>
      <div class="sgrid">
        <div class="card"><header class="card-h"><h3>${esc(mLabel(S.metric))} por salto</h3>
          <div class="chips">${ms.filter((k) => k !== 'flight_ms' && k !== 'contact_ms').map((k) => `<button class="chip${k === S.metric ? ' on' : ''}" data-m="${k}">${esc(mLabel(k))}</button>`).join('')}</div></header>
          <div class="ch" id="sbars"></div></div>
        <div class="card"><header class="card-h"><h3>Estadísticas</h3><span class="muted">${js.filter((j) => !j.excluded).length} saltos válidos de ${js.length}</span></header>
          <div class="tscroll"><table class="tbl statbl"><thead><tr><th>Métrica</th><th class="n">Media</th><th class="n">DE</th><th class="n">CV %</th><th class="n">Mín.</th><th class="n">Máx.</th></tr></thead>
          <tbody>${ms.map((k) => { const st = statsFor(s, k); return `<tr><td>${esc(mLabel(k))} <small class="muted">${esc(mUnit(k))}</small></td>
            <td class="n"><b>${fmt(st?.mean, k)}</b></td><td class="n">${fmt(st?.sd, k)}</td><td class="n">${num(st?.cv, 1)}</td><td class="n">${fmt(st?.min, k)}</td><td class="n">${fmt(st?.max, k)}</td></tr>`; }).join('')}</tbody></table></div>
          ${sum.length ? `<div class="sumrow">${sum.map((x) => `<div><small>${esc(x.label)}</small><b>${x.value}</b> <span class="muted">${esc(x.unit)}</span></div>`).join('')}</div>` : ''}
        </div>
      </div>
      ${tv ? `<div class="card"><header class="card-h"><h3>Tiempo de vuelo y de contacto${isContinuous(s.test_id) ? ' en la serie' : ''}</h3></header><div class="ch" id="stv" style="height:300px;padding:0 12px 12px"></div></div>` : ''}
      <div class="card"><header class="card-h"><h3>Saltos</h3><span class="muted">El ojo incluye o excluye un salto de las estadísticas</span></header>
        <div class="tscroll"><table class="tbl"><thead><tr><th>#</th>${ms.map((k) => `<th class="n">${esc(mLabel(k))}<small>${esc(mUnit(k))}</small></th>`).join('')}<th>Estado</th><th class="act"></th></tr></thead>
        <tbody>${js.map((j) => `<tr class="${j.excluded ? 'excl' : ''}${j.id === bid ? ' best' : ''}"><td class="ix">${j.id === bid ? icon('star', 14, 'star') : ''}${j.idx}</td>
          ${ms.map((k) => `<td class="n">${fmt(j.metrics?.[k] ?? j[k], k)}</td>`).join('')}
          <td class="muted">${j.excluded ? esc(j.exclusion_reason || 'Excluido') : j.id === bid ? 'Mejor salto' : 'Válido'}</td>
          <td class="act"><button class="btn-icon" data-x="${j.id}" title="${j.excluded ? 'Incluir' : 'Excluir'}" aria-label="${j.excluded ? 'Incluir' : 'Excluir'} salto ${j.idx}">${icon(j.excluded ? 'eyeoff' : 'eye', 18)}</button>
          <button class="btn-icon del" data-d="${j.id}" title="Borrar" aria-label="Borrar salto ${j.idx}">${icon('trash', 18)}</button></td></tr>`).join('')
          || `<tr class="empty"><td colspan="${ms.length + 3}">Sesión sin saltos.</td></tr>`}</tbody></table></div></div>
      ${s.notes ? `<div class="card" style="padding:16px 20px"><b>Notas</b><p class="muted" style="margin:6px 0 0">${esc(s.notes)}</p></div>` : ''}
    </div>`;
    chart($('#sbars', root)).setOption(sessionBars(js, S.metric, { bestId: bestJump(s, S.metric)?.id }), true);
    if (tv) chart($('#stv', root)).setOption(flightContact(js), true);
    $$('[data-m]', root).forEach((b) => b.onclick = () => { S.metric = b.dataset.m; render(); });
    $('#prev', root).onclick = () => reportPreview({ session: s.id });
    $('#pdf', root).onclick = (e) => generatePdf(s.id, e.currentTarget);
    $('#del', root).onclick = async () => {
      if (!await confirmDlg('Eliminar sesión', `Se eliminará la sesión #${s.id} (${js.length} saltos) de <b>${esc(s.athlete_name)}</b>. No se puede deshacer.`)) return;
      try { await api.deleteSession(s.id); toast('Sesión eliminada.', 'ok'); location.hash = `#/athletes/${s.athlete_id}`; } catch (e) { toast(esc(e.message), 'error'); }
    };
    $$('[data-x]', root).forEach((b) => b.onclick = async () => {
      const j = js.find((x) => x.id === +b.dataset.x);
      try { await api.setExcluded(j.id, !j.excluded); await load(); } catch (e) { toast(esc(e.message), 'error'); }
    });
    $$('[data-d]', root).forEach((b) => b.onclick = async () => {
      const j = js.find((x) => x.id === +b.dataset.d);
      if (!await confirmDlg('Borrar salto', `¿Borrar definitivamente el salto #${j.idx}?`)) return;
      try { await api.deleteJump(j.id); await load(); } catch (e) { toast(esc(e.message), 'error'); }
    });
  }

  off.push(on('session', (d) => { if (d?.id === id) { S.s = d; render(); } }));
  await load();
  return () => { off.forEach((f) => f()); $$('.ch', root).forEach(dispose); };
}
