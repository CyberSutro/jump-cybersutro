// ATLETAS: lista con búsqueda, ficha, récords, evolución, índices comparativos y sesiones.
import { api } from '../api.js';
import { store, savePrefs } from '../store.js';
import { META, esc, $, $$, num, fmt, mLabel, mUnit, mHib, testInfo, testMetrics, primaryOf, initials, age, sexLabel,
  fDate, fDateTime, parseDate, sessionBest, sessionCount, ratingInfo, better, signed } from '../util.js';
import { icon } from '../icons.js';
import { toast, athleteForm, confirmDlg, reportPreview } from '../ui.js';
import { chart, dispose, evolution, spark } from '../charts.js';

export async function mount(root, params) {
  const S = { list: [], q: '', id: params[0] ? +params[0] : null, a: null, sessions: [], indices: [], evoTest: null, evoMetric: null, token: 0 };
  root.innerHTML = `<div class="athv">
    <aside class="card alist">
      <div class="alist-head"><h1>Atletas</h1><button class="btn sm primary" id="new">${icon('plus', 18)} Nuevo</button></div>
      <div class="search">${icon('search', 18)}<input id="q" placeholder="Buscar por nombre o deporte…" aria-label="Buscar atleta" autocomplete="off"></div>
      <ul id="list"></ul>
    </aside>
    <section class="adetail" id="det"></section>
  </div>`;

  function renderList() {
    const q = S.q.trim().toLowerCase();
    const xs = S.list.filter((a) => !q || a.name.toLowerCase().includes(q) || (a.sport || '').toLowerCase().includes(q));
    $('#list', root).innerHTML = xs.map((a) => `<li><a href="#/athletes/${a.id}" data-id="${a.id}" class="${a.id === S.id ? 'on' : ''}">
      <span class="avatar sm">${esc(initials(a.name))}</span>
      <span><b>${esc(a.name)}</b><small>${esc(a.sport || '—')}</small></span>
      ${a.last_session ? `<em>${fDate(a.last_session)}</em>` : ''}</a></li>`).join('') || `<li class="empty">Sin atletas${q ? ' que coincidan' : ''}.</li>`;
    $$('[data-id]', root).forEach((l) => l.onclick = (e) => { e.preventDefault(); select(+l.dataset.id); });
  }
  async function loadList() { try { S.list = await api.athletes(); store.athletes = S.list; } catch (e) { toast(esc(e.message), 'error'); } }

  async function select(id) {
    S.id = id; renderList();
    history.replaceState(null, '', `#/athletes/${id}`);
    const tok = ++S.token;
    $('#det', root).innerHTML = `<div class="card ahead"><span class="muted">Cargando…</span></div>`;
    try {
      const [a, ss, ix] = await Promise.all([api.athlete(id), api.athleteSessions(id), api.indices(id).catch(() => [])]);
      if (tok !== S.token) return;
      S.a = a; S.sessions = (ss || []).slice().sort((x, y) => (parseDate(y.created_at) - parseDate(x.created_at))); S.indices = ix || [];
      const tests = testsWithData();
      if (!tests.includes(S.evoTest)) S.evoTest = tests.includes('cmj') ? 'cmj' : tests[0] || null;
      S.evoMetric = S.evoTest ? (testMetrics(S.evoTest).includes(S.evoMetric) ? S.evoMetric : 'height_cm') : null;
      renderDetail();
    } catch (e) { $('#det', root).innerHTML = `<div class="card ahead"><span class="muted">${esc(e.message)}</span></div>`; }
  }
  const testsWithData = () => Object.keys(META.tests).filter((t) => S.sessions.some((s) => s.test_id === t));

  function renderDetail() {
    const a = S.a, ag = age(a.birth_date);
    const det = $('#det', root);
    $$('.ch, .spark', det).forEach(dispose);
    det.innerHTML = `
      <header class="card ahead">
        <span class="avatar xl">${esc(initials(a.name))}</span>
        <div>
          <h1>${esc(a.name)}</h1>
          <div class="facts">
            ${a.sport ? `<span>${esc(a.sport)}</span>` : ''}
            <span>Edad <b>${ag != null ? ag + ' años' : '—'}</b></span>
            <span>Sexo <b>${esc(sexLabel(a.sex))}</b></span>
            <span>Masa <b>${a.body_mass ? num(a.body_mass, 1) + ' kg' : '—'}</b></span>
            <span>Estatura <b>${a.height_cm ? num(a.height_cm, 0) + ' cm' : '—'}</b></span>
            <span>Sesiones <b>${S.sessions.length}</b></span>
          </div>
          ${a.notes ? `<div class="notes">${esc(a.notes)}</div>` : ''}
        </div>
        <div class="acts">
          <button class="btn primary" id="go">${icon('play', 18)} Evaluar ahora</button>
          <button class="btn" id="rep">${icon('pdf', 18)} Reporte histórico</button>
          <button class="btn ghost" id="ed">${icon('edit', 18)} Editar</button>
          <button class="btn-icon del" id="del" title="Eliminar atleta" aria-label="Eliminar atleta">${icon('trash', 20)}</button>
        </div>
      </header>
      ${S.sessions.length ? `
      <section>
        <div class="card-h" style="padding:0 2px 10px"><h3>${icon('trophy', 18)} Récords personales</h3><span class="muted">Mejor marca por test · clic para ver su evolución</span></div>
        <div class="records">${recordsHTML()}</div>
      </section>
      <div class="agrid">
        <div class="card evo">
          <header class="card-h"><h3>Evolución</h3>
            <div class="evo-ctrl">
              <div class="chips">${testsWithData().map((t) => `<button class="chip${t === S.evoTest ? ' on' : ''}" data-et="${t}">${esc(testInfo(t).short)}</button>`).join('')}</div>
              <select id="em" aria-label="Métrica">${testMetrics(S.evoTest).map((k) => `<option value="${k}" ${k === S.evoMetric ? 'selected' : ''}>${esc(mLabel(k))}</option>`).join('')}</select>
            </div></header>
          <div class="ch" id="evo"></div>
          <div class="evo-foot" id="evof"></div>
        </div>
        <div class="card indices">
          <header class="card-h"><h3>Índices comparativos</h3><span class="muted">últimos 30 días</span></header>
          <div class="idx-list">${indicesHTML()}</div>
        </div>
      </div>
      <div class="card sesslist">
        <header class="card-h"><h3>Sesiones</h3><span class="muted">${S.sessions.length} en total</span></header>
        <div class="tscroll">${sessionsTable()}</div>
      </div>` : `<div class="card" style="padding:48px;text-align:center"><p class="muted">Este atleta aún no tiene sesiones.</p><button class="btn primary" id="go2">${icon('play', 18)} Iniciar su primera evaluación</button></div>`}`;

    const goLive = () => { savePrefs({ athleteId: a.id }); location.hash = '#/live'; if (store.session) toast('Hay una sesión en curso: termínala antes de evaluar a otro atleta.', 'info'); };
    $('#go', det).onclick = goLive; $('#go2', det)?.addEventListener('click', goLive);
    $('#rep', det).onclick = () => reportPreview({ athlete: a.id });
    $('#ed', det).onclick = async () => { const r = await athleteForm(a); if (r) { toast('Datos actualizados.', 'ok'); await loadList(); select(a.id); } };
    $('#del', det).onclick = async () => {
      if (!await confirmDlg('Eliminar atleta', `Se eliminará a <b>${esc(a.name)}</b> y todo su historial (${S.sessions.length} sesiones). Esta acción no se puede deshacer.`)) return;
      try { await api.deleteAthlete(a.id); toast('Atleta eliminado.', 'ok'); await loadList(); S.id = null; S.list[0] ? select(S.list[0].id) : ($('#det', root).innerHTML = ''); renderList(); }
      catch (e) { toast(esc(e.message), 'error'); }
    };
    $$('[data-et]', det).forEach((b) => b.onclick = () => { S.evoTest = b.dataset.et; S.evoMetric = 'height_cm'; renderDetail(); });
    $$('[data-rt]', det).forEach((b) => b.onclick = () => { S.evoTest = b.dataset.rt; S.evoMetric = primaryOf(S.evoTest); renderDetail(); $('#evo', root)?.scrollIntoView({ behavior: 'smooth', block: 'center' }); });
    $('#em', det)?.addEventListener('change', (e) => { S.evoMetric = e.target.value; loadEvo(); });
    $$('tr[data-s]', det).forEach((r) => r.onclick = () => { location.hash = `#/session/${r.dataset.s}`; });
    // sparklines
    $$('.spark', det).forEach((el) => {
      const t = el.dataset.t, pm = primaryOf(t);
      const vals = S.sessions.filter((s) => s.test_id === t).map((s) => sessionBest(s, pm)).filter((v) => v != null).reverse();
      if (vals.length > 1) chart(el).setOption(spark(vals));
    });
    if (S.evoTest) loadEvo();
  }

  function recordsHTML() {
    return testsWithData().map((t) => {
      const pm = primaryOf(t), ss = S.sessions.filter((s) => s.test_id === t);
      let best = null, bs = null;
      for (const s of ss) { const v = sessionBest(s, pm); if (v != null && better(pm, v, best)) { best = v; bs = s; } }
      let hb = null; if (pm !== 'height_cm') for (const s of ss) { const v = sessionBest(s, 'height_cm'); if (v != null && (hb == null || v > hb)) hb = v; }
      return `<div class="card rec${t === S.evoTest ? ' on' : ''}" data-rt="${t}" role="button" tabindex="0">
        <div class="rec-top"><span class="tbadge">${esc(testInfo(t).short)}</span><small>${ss.length} ses.</small></div>
        <div class="rec-v">${fmt(best, pm)}<i>${esc(mUnit(pm) || mLabel(pm))}</i></div>
        <div class="rec-s">${pm !== 'height_cm' && hb != null ? `Máx. ${num(hb, 1)} cm · ` : ''}${bs ? fDate(bs.created_at) : ''}</div>
        <div class="spark" data-t="${t}"></div></div>`;
    }).join('');
  }

  function indicesHTML() {
    if (!S.indices.length) return `<p class="muted" style="margin:6px 4px">Se necesitan evaluaciones recientes de varios tests (p. ej. SJ, CMJ y ABK) para calcular índices.</p>`;
    return S.indices.map((x) => { const r = ratingInfo(x.rating);
      return `<div class="idx" title="${esc(x.reference || '')}">
        <div class="idx-top"><b>${esc(x.name)}</b><span class="idx-v">${x.value == null ? '—' : num(x.value, Math.abs(x.value) < 10 ? 2 : 1)}<i>${esc(x.unit || '')}</i></span></div>
        <div class="idx-top"><span class="idx-f">${esc(x.formula || '')}</span><span class="rating ${r.cls}">${esc(r.label)}</span></div>
        <div class="idx-meter ${r.cls}" aria-hidden="true"><span></span><span></span><span></span><span></span></div>
        ${x.interpretation ? `<p>${esc(x.interpretation)}</p>` : ''}
        ${x.reference ? `<div class="idx-ref">Ref.: ${esc(x.reference)}</div>` : ''}</div>`; }).join('');
  }

  function sessionsTable() {
    return `<table class="tbl"><thead><tr><th>Fecha</th><th>Test</th><th class="n">Saltos</th><th class="n">Mejor</th><th class="n">Altura máx.<small>cm</small></th><th class="n">Altura media<small>cm</small></th><th class="n">CV<small>%</small></th><th></th></tr></thead>
      <tbody>${S.sessions.map((s) => { const pm = primaryOf(s.test_id), h = s.stats?.height_cm;
        return `<tr class="link" data-s="${s.id}"><td>${fDateTime(s.created_at)} ${s.closed === false ? '<span class="badge-open">en curso</span>' : ''}</td>
          <td><span class="tbadge">${esc(testInfo(s.test_id).short)}</span></td>
          <td class="n">${sessionCount(s) ?? '—'}</td>
          <td class="n">${fmt(sessionBest(s, pm), pm, true)}</td>
          <td class="n">${fmt(h?.best ?? h?.max, 'height_cm')}</td><td class="n">${fmt(h?.mean, 'height_cm')}</td><td class="n">${num(h?.cv, 1)}</td>
          <td class="act">${icon('chevron', 18)}</td></tr>`; }).join('')}</tbody></table>`;
  }

  async function loadEvo() {
    const el = $('#evo', root); if (!el) return;
    const t = S.evoTest, k = S.evoMetric, tok = S.token;
    try {
      const h = await api.history(S.a.id, t, k);
      if (tok !== S.token || !el.isConnected) return;
      const c = chart(el);
      c.setOption(evolution(h, k), true);
      c.off('click'); c.on('click', (p) => { const sid = p.data?.sid; if (sid) location.hash = `#/session/${sid}`; });
      const pts = (h || []).filter((x) => x.best != null).sort((x, y) => parseDate(x.date) - parseDate(y.date));
      let pr = null; for (const x of pts) if (better(k, x.best, pr?.best)) pr = x;
      const first = pts[0], last = pts[pts.length - 1];
      const ch = first && last && pts.length > 1 ? (last.best - first.best) / first.best * 100 : null;
      $('#evof', root).innerHTML = pts.length ? `<span>Récord <b>${fmt(pr?.best, k, true)}</b> (${fDate(pr?.date)})</span>
        <span>Última <b>${fmt(last.best, k, true)}</b> (${fDate(last.date)})</span>
        ${ch != null ? `<span>Cambio desde ${fDate(first.date)} <b class="${(ch >= 0) === mHib(k) ? 'st-good' : 'st-bad'}">${signed(ch, 1)} %</b></span>` : ''}
        <span>Sesiones <b>${pts.length}</b></span>` : '<span class="muted">Sin datos para esta métrica.</span>';
    } catch (e) { toast(esc(e.message), 'error'); }
  }

  $('#q', root).oninput = (e) => { S.q = e.target.value; renderList(); };
  $('#new', root).onclick = async () => { const a = await athleteForm(); if (a?.id) { toast(`Atleta <b>${esc(a.name)}</b> creado.`, 'ok'); await loadList(); select(a.id); } };

  await loadList();
  renderList();
  if (S.id || S.list[0]) select(S.id || S.list[0].id);
  else $('#det', root).innerHTML = `<div class="card" style="padding:60px;text-align:center"><h2>Aún no hay atletas</h2><p class="muted">Crea el primero con el botón <b>Nuevo</b>.</p></div>`;

  return () => { $$('.ch, .spark', root).forEach(dispose); };
}
