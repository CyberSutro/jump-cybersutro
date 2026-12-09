// Reporte A4 imprimible: report.html?session=ID  |  report.html?athlete=ID
// Al terminar de dibujar pone document.body.dataset.ready = "1" (report.py espera esa señal).
const Q = new URLSearchParams(location.search);
if (Q.has('mock')) await import('./mock.js');

const { api } = await import('./api.js');
const U = await import('./util.js');
const C = await import('./charts.js');
const { setMeta, META, esc, num, fmt, mLabel, mUnit, testInfo, testMetrics, primaryOf, usesContact, statsFor, bestJump,
  fDate, fDateTime, fLong, age, sexLabel, summaryItems, ratingInfo, sessionBest, sessionCount, better, parseDate, logoSVG, creditHTML, siteHTML, author, licenseShort } = U;

const doc = document.getElementById('doc');
const charts = [], pending = [];
let RUN = '';   // texto del encabezado corrido (páginas 2+)
// Los gráficos se dibujan después de paginar (ECharts necesita el tamaño final).
function draw(id, option) { pending.push([id, option]); }
function drawAll() {
  for (const [id, option] of pending) {
    const el = document.getElementById(id); if (!el) continue;
    const c = C.chart(el, 'light', true);
    c.setOption({ ...option, animation: false });
    charts.push(c);
  }
}

// Paginación explícita: WebKit no repite pies fijos al imprimir, así que armamos cada hoja A4.
function paginate() {
  const host = document.getElementById('pages');
  host.innerHTML = '';
  const queue = [...doc.children];
  const pages = [];
  let body;
  const newPage = () => {
    const p = document.createElement('div');
    p.className = 'page';
    p.innerHTML = `${pages.length ? `<div class="runhead">${RUN}</div>` : ''}<div class="page-body"></div><footer class="pfoot"></footer>`;
    host.appendChild(p); pages.push(p);
    body = p.querySelector('.page-body');
    if (pages.length > 1) body.style.height = `calc(261mm - ${p.querySelector('.runhead').offsetHeight}px - 4mm)`;
  };
  const over = () => body.scrollHeight > body.clientHeight + 1;
  newPage();
  while (queue.length) {
    const el = queue.shift();
    body.appendChild(el);
    if (!over()) continue;
    const tb = el.matches('section.flow') && el.querySelector('table.t tbody');
    if (tb && tb.rows.length > 1) {
      const rest = el.cloneNode(true);
      const rtb = rest.querySelector('table.t tbody'); rtb.innerHTML = '';
      const h2 = rest.querySelector('h2'); if (h2 && !h2.dataset.cont) { h2.dataset.cont = '1'; h2.insertAdjacentHTML('beforeend', ' <small>(continuación)</small>'); }
      while (over() && tb.rows.length > 1) rtb.insertBefore(tb.rows[tb.rows.length - 1], rtb.firstChild);
      if (over() || tb.rows.length < 2 && body.children.length > 1) { // no cabe ni lo mínimo: todo a la página siguiente
        while (rtb.firstChild) tb.appendChild(rtb.firstChild);
        body.removeChild(el); newPage(); queue.unshift(el); continue;
      }
      if (rtb.rows.length) { newPage(); queue.unshift(rest); }
      continue;
    }
    if (body.children.length > 1) { body.removeChild(el); newPage(); body.appendChild(el); }
  }
  pages.forEach((p, i) => { p.querySelector('.pfoot').innerHTML = footerHTML(i + 1, pages.length); });
}

function header(title, sub) {
  const a = author();
  return `<div class="hdr"><header class="rhead">
      <div class="brand">${logoSVG(30, true)}<span class="wordmark"><b>JUMP</b><i>-</i><span>CYBERSUTRO</span></span></div>
      <div class="ttl"><h1>${esc(title)}</h1><small>${esc(sub)}</small><br><small>Emitido ${fDateTime(new Date().toISOString())}${META.app?.version ? ' · v' + esc(META.app.version) : ''}</small></div>
    </header>
    <div class="accentbar"></div>
    <div class="evaluator">Evaluador: <b>${esc(a.name)}</b>, ${a.titles.map(esc).join(', ')}${siteHTML() ? ' · ' + siteHTML() : ''}</div></div>`;
}
function footerHTML(i, n) {
  return `<div class="in">${creditHTML()}<span class="app">${siteHTML()}${siteHTML() ? ' · ' : ''}${esc(META.app?.name || 'JUMP-CYBERSUTRO')} · ${esc(licenseShort(author().license))} · Pág. ${i}/${n}</span></div>`;
}
function athleteBox(a) {
  const ag = age(a.birth_date);
  return `<div class="box"><h3>Atleta</h3><div class="big">${esc(a.name)}</div>
    <dl class="kv"><dt>Edad</dt><dd>${ag != null ? ag + ' años' : '—'}</dd><dt>Sexo</dt><dd>${esc(sexLabel(a.sex))}</dd>
    <dt>Deporte</dt><dd>${esc(a.sport || '—')}</dd><dt>Estatura</dt><dd>${a.height_cm ? num(a.height_cm, 0) + ' cm' : '—'}</dd>
    <dt>Nacimiento</dt><dd>${fDate(a.birth_date)}</dd><dt>Masa</dt><dd>${a.body_mass ? num(a.body_mass, 1) + ' kg' : '—'}</dd></dl></div>`;
}
function indicesBlock(ix) {
  if (!ix?.length) return '';
  return `<section><h2>Índices comparativos <small>mejor salto por test · últimos 30 días</small></h2><div class="idx-grid">${ix.map((x) => { const r = ratingInfo(x.rating);
    return `<div class="idx"><div class="top"><b>${esc(x.name)}</b><span class="v">${x.value == null ? '—' : num(x.value, Math.abs(x.value) < 10 ? 2 : 1)}<i>${esc(x.unit || '')}</i></span></div>
      <div class="top"><span class="f">${esc(x.formula || '')}</span><span class="rating ${r.cls}">${esc(r.label)}</span></div>
      <div class="meter ${r.cls}"><span></span><span></span><span></span><span></span></div>
      ${x.interpretation ? `<p>${esc(x.interpretation)}</p>` : ''}${x.reference ? `<div class="ref">Ref.: ${esc(x.reference)}</div>` : ''}</div>`; }).join('')}</div></section>`;
}
function histTable(h, k, limit = 10) {
  const rows = (h || []).slice().sort((a, b) => parseDate(b.date) - parseDate(a.date)).slice(0, limit);
  return `<table class="t"><thead><tr><th>Fecha</th><th class="n">Mejor<small>${esc(mUnit(k))}</small></th><th class="n">Media ± DE<small>${esc(mUnit(k))}</small></th><th class="n">n</th></tr></thead>
    <tbody>${rows.map((r) => `<tr><td>${fDate(r.date)}</td><td class="n"><b>${fmt(r.best, k)}</b></td><td class="n">${fmt(r.mean, k)} ± ${fmt(r.sd, k)}</td><td class="n">${r.n ?? '—'}</td></tr>`).join('')}</tbody></table>`;
}

// ---------------- reporte de sesión ----------------
async function sessionReport(id) {
  const s = await api.session(id);
  const [a, ix, hist] = await Promise.all([
    api.athlete(s.athlete_id).catch(() => ({ name: s.athlete_name })),
    api.indices(s.athlete_id).catch(() => []),
    api.history(s.athlete_id, s.test_id, primaryOf(s.test_id)).catch(() => []),
  ]);
  const t = testInfo(s.test_id), ms = testMetrics(s.test_id), pm = primaryOf(s.test_id);
  const js = (s.jumps || []).slice().sort((x, y) => x.idx - y.idx);
  const bid = bestJump(s, pm)?.id, valid = js.filter((j) => !j.excluded).length;
  const h = statsFor(s, 'height_cm');
  const kpiKeys = [...new Set(['height_cm', pm, ...ms.filter((k) => k !== 'flight_ms' && k !== 'contact_ms')])].filter((k) => ms.includes(k)).slice(0, 3);
  const sum = summaryItems(s.summary);
  document.title = `Reporte ${t.short} · ${s.athlete_name} · ${fDate(s.created_at)}`;
  RUN = `<span><b>JUMP-CYBERSUTRO</b> · Informe de evaluación de salto</span><span><b>${esc(s.athlete_name)}</b> · ${esc(t.short)} · ${fDate(s.created_at)}</span>`;

  doc.innerHTML = `${header('Informe de evaluación de salto', `${t.name} · ${fLong(s.created_at)}`)}
    <section class="info">
      ${athleteBox(a)}
      <div class="box"><h3>Sesión</h3><div class="big"><span class="tb">${esc(t.short)}</span> ${esc(t.name)}</div>
        <dl class="kv"><dt>Fecha</dt><dd>${fDateTime(s.created_at)}</dd><dt>N.º</dt><dd>#${s.id}</dd>
        <dt>Masa usada</dt><dd>${num(s.body_mass, 1)} kg</dd><dt>Carga extra</dt><dd>${num(s.extra_mass || 0, 1)} kg</dd>
        <dt>Saltos</dt><dd>${valid} válidos / ${js.length}</dd><dt>Caída</dt><dd>${s.drop_height_cm != null ? num(s.drop_height_cm, 0) + ' cm' : '—'}</dd></dl></div>
    </section>
    <section><h2>Resultados principales</h2><div class="kpis">
      ${kpiKeys.map((k, i) => { const st = statsFor(s, k); return `<div class="kpi ${k === pm ? 'hl' : ''}"><small>${esc(mLabel(k))} · mejor</small><div class="v">${fmt(st?.best, k)}<i>${esc(mUnit(k))}</i></div><div class="s">Media ${fmt(st?.mean, k)} ± ${fmt(st?.sd, k)}</div></div>`; }).join('')}
      <div class="kpi"><small>Coef. de variación</small><div class="v">${num(h?.cv, 1)}<i>%</i></div><div class="s">${h?.cv == null ? '—' : h.cv < 5 ? 'Muy consistente (&lt; 5 %)' : h.cv < 10 ? 'Aceptable (5–10 %)' : 'Variable (&gt; 10 %)'} · altura</div></div>
    </div></section>
    <section><h2>${esc(mLabel('height_cm'))} por salto <small>★ mejor salto · línea discontinua = media · gris = excluido</small></h2><div class="chart" id="c1"></div></section>
    ${usesContact(s.test_id) && js.length > 1 ? `<section><h2>Tiempo de vuelo y de contacto</h2><div class="chart sm" id="c2"></div></section>` : ''}
    <section class="flow"><h2>Detalle de saltos</h2><table class="t"><thead><tr><th>#</th>${ms.map((k) => `<th class="n">${esc(mLabel(k))}<small>${esc(mUnit(k))}</small></th>`).join('')}<th>Estado</th></tr></thead>
      <tbody>${js.map((j) => `<tr class="${j.excluded ? 'excl' : ''}${j.id === bid ? ' best' : ''}"><td>${j.id === bid ? '<span class="star">★</span> ' : ''}${j.idx}</td>${ms.map((k) => `<td class="n">${fmt(j.metrics?.[k] ?? j[k], k)}</td>`).join('')}
        <td class="st">${j.excluded ? esc(j.exclusion_reason || 'Excluido') : j.id === bid ? 'Mejor' : 'Válido'}</td></tr>`).join('')}</tbody></table></section>
    <section><h2>Estadísticas de la sesión <small>saltos válidos</small></h2><table class="t"><thead><tr><th>Métrica</th><th class="n">Media</th><th class="n">DE</th><th class="n">CV %</th><th class="n">Mín.</th><th class="n">Máx.</th><th class="n">n</th></tr></thead>
      <tbody>${ms.map((k) => { const st = statsFor(s, k); return `<tr><td>${esc(mLabel(k))} <span style="color:var(--ink-3)">${esc(mUnit(k))}</span></td><td class="n"><b>${fmt(st?.mean, k)}</b></td><td class="n">${fmt(st?.sd, k)}</td><td class="n">${num(st?.cv, 1)}</td><td class="n">${fmt(st?.min, k)}</td><td class="n">${fmt(st?.max, k)}</td><td class="n">${st?.n ?? '—'}</td></tr>`; }).join('')}</tbody></table>
      ${sum.length ? `<div class="sum">${sum.map((x) => `<div>${esc(x.label)}: <b>${x.value}</b> ${esc(x.unit)}</div>`).join('')}</div>` : ''}</section>
    ${indicesBlock(ix)}
    ${(hist || []).length > 1 ? `<section><h2>Historial · ${esc(t.short)} · ${esc(mLabel(pm))} <small>mejor por sesión, media ± DE · RP = récord personal</small></h2>
      <div class="two"><div class="chart sm" id="c3"></div>${histTable(hist, pm, 8)}</div></section>` : ''}
    ${s.notes ? `<section><h2>Observaciones</h2><div class="note">${esc(s.notes)}</div></section>` : ''}
    ${t.protocol?.length ? `<section><h2>Protocolo aplicado</h2><ol class="proto">${t.protocol.map((p) => `<li>${esc(p)}</li>`).join('')}</ol></section>` : ''}
    ${METHOD_NOTE}`;

  draw('c1', C.sessionBars(js, 'height_cm', { mode: 'light', print: true, bestId: bestJump(s, 'height_cm')?.id }));
  if (document.getElementById('c2')) draw('c2', C.flightContact(js, { mode: 'light', print: true }));
  if (document.getElementById('c3')) draw('c3', C.evolution(hist, pm, { mode: 'light', print: true }));
}

// ---------------- reporte histórico del atleta ----------------
async function athleteReport(id) {
  const [a, ss, ix] = await Promise.all([api.athlete(id), api.athleteSessions(id), api.indices(id).catch(() => [])]);
  const sessions = (ss || []).slice().sort((x, y) => parseDate(y.created_at) - parseDate(x.created_at));
  const tests = Object.keys(META.tests).filter((t) => sessions.some((s) => s.test_id === t));
  const hists = await Promise.all(tests.map((t) => api.history(id, t, primaryOf(t)).catch(() => [])));
  document.title = `Reporte histórico · ${a.name}`;
  RUN = `<span><b>JUMP-CYBERSUTRO</b> · Informe histórico del atleta</span><span><b>${esc(a.name)}</b></span>`;
  const first = sessions[sessions.length - 1], last = sessions[0];
  doc.innerHTML = `${header('Informe histórico del atleta', first ? `${fDate(first.created_at)} — ${fDate(last.created_at)} · ${sessions.length} sesiones` : 'Sin sesiones')}
    <section class="info">${athleteBox(a)}
      <div class="box"><h3>Resumen</h3><div class="big">${sessions.length} sesiones · ${tests.length} tests</div>
        <dl class="kv"><dt>Primera</dt><dd>${fDate(first?.created_at)}</dd><dt>Última</dt><dd>${fDate(last?.created_at)}</dd>
        <dt>Notas</dt><dd style="grid-column:2/-1;font-weight:400">${esc(a.notes || '—')}</dd></dl></div></section>
    <section><h2>Récords personales</h2><table class="t"><thead><tr><th>Test</th><th class="n">Mejor marca</th><th class="n">Altura máx.<small>cm</small></th><th>Fecha récord</th><th class="n">Sesiones</th><th class="n">Última</th></tr></thead>
      <tbody>${tests.map((t) => { const pm = primaryOf(t), list = sessions.filter((s) => s.test_id === t); let b = null, bs = null, hb = null;
        for (const s of list) { const v = sessionBest(s, pm); if (v != null && better(pm, v, b)) { b = v; bs = s; } const hv = sessionBest(s, 'height_cm'); if (hv != null && (hb == null || hv > hb)) hb = hv; }
        return `<tr><td><span class="tb">${esc(testInfo(t).short)}</span> ${esc(testInfo(t).name)}</td><td class="n"><b>${fmt(b, pm, true)}</b></td><td class="n">${fmt(hb, 'height_cm')}</td><td>${fDate(bs?.created_at)}</td><td class="n">${list.length}</td><td class="n">${fDate(list[0]?.created_at)}</td></tr>`; }).join('')}</tbody></table></section>
    ${indicesBlock(ix)}
    ${tests.map((t, i) => `<section><h2>Evolución · ${esc(testInfo(t).name)} <small>${esc(mLabel(primaryOf(t)))}${mUnit(primaryOf(t)) ? ' (' + esc(mUnit(primaryOf(t))) + ')' : ''}</small></h2>
      <div class="two"><div class="chart sm" id="h${i}"></div>${histTable(hists[i], primaryOf(t), 7)}</div></section>`).join('')}
    <section class="flow"><h2>Sesiones <small>más recientes primero</small></h2><table class="t"><thead><tr><th>Fecha</th><th>Test</th><th class="n">Saltos</th><th class="n">Mejor</th><th class="n">Altura media<small>cm</small></th><th class="n">CV<small>%</small></th></tr></thead>
      <tbody>${sessions.slice(0, 40).map((s) => { const pm = primaryOf(s.test_id), h = s.stats?.height_cm; return `<tr><td>${fDateTime(s.created_at)}</td><td><span class="tb">${esc(testInfo(s.test_id).short)}</span></td><td class="n">${sessionCount(s) ?? '—'}</td><td class="n">${fmt(sessionBest(s, pm), pm, true)}</td><td class="n">${fmt(h?.mean, 'height_cm')}</td><td class="n">${num(h?.cv, 1)}</td></tr>`; }).join('')}</tbody></table></section>
    ${METHOD_NOTE}`;
  tests.forEach((t, i) => draw(`h${i}`, C.evolution(hists[i], primaryOf(t), { mode: 'light', print: true })));
}

// ---------------- reporte grupal ----------------
async function groupReport(ids, test, metric, days) {
  const g = await api.group({ ids, test, metric: metric || '', days: days || 0 });
  const k = g.metric, st = g.stats, t = testInfo(test), rows = g.athletes || [], ranked = rows.filter((r) => r.best != null);
  if (!st) throw new Error('Ninguno de los atletas elegidos tiene sesiones de este test en el período.');
  const per = days ? `Últimos ${days} días` : 'Todo el historial';
  const u = mUnit(k), uu = u ? ` (${u})` : '';
  const zl = (z) => z == null ? '—' : z >= 1 ? 'Muy sobre el grupo' : z >= 0.2 ? 'Sobre el grupo' : z > -0.2 ? 'En la media' : z > -1 ? 'Bajo el grupo' : 'Muy bajo el grupo';
  const zc = (z) => z == null ? '' : z >= 0.2 ? 'r-good' : z > -0.2 ? 'r-mid' : 'r-low';
  // índices comparativos presentes en al menos un atleta
  const ixIds = [...new Set(ranked.flatMap((r) => Object.keys(r.indices || {})))];
  const ixName = (id) => ranked.map((r) => r.indices?.[id]).find(Boolean);
  document.title = `Reporte grupal · ${t.short} · ${fDate(new Date().toISOString())}`;
  RUN = `<span><b>JUMP-CYBERSUTRO</b> · Informe grupal</span><span><b>${esc(t.short)}</b> · ${esc(mLabel(k))} · ${rows.length} atletas</span>`;
  doc.innerHTML = `${header('Informe grupal de salto', `${t.name} · ${mLabel(k)}${uu} · ${per}`)}
    <section class="info" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr)">
      <div class="box"><h3>Grupo</h3><div class="big">${rows.length} atletas · ${ranked.length} con datos</div>
        <dl class="kv kv2"><dt>Test</dt><dd>${esc(t.name)}</dd><dt>Métrica</dt><dd>${esc(mLabel(k))}${esc(uu)}</dd>
        <dt>Período</dt><dd>${esc(per)}</dd><dt>Valor usado</dt><dd>Mejor marca de cada atleta</dd></dl></div>
      <div class="box"><h3>Composición</h3><div class="big">${(() => { const sp = [...new Set(rows.map((r) => r.sport).filter(Boolean))]; return sp.length === 1 ? esc(sp[0]) : sp.length ? sp.length + ' deportes' : '—'; })()}</div>
        <dl class="kv kv2"><dt>Mujeres</dt><dd>${rows.filter((r) => /^f$/i.test(r.sex || '')).length}</dd><dt>Hombres</dt><dd>${rows.filter((r) => /^m$/i.test(r.sex || '')).length}</dd>
        <dt>Deportes</dt><dd style="font-weight:400">${[...new Set(rows.map((r) => r.sport).filter(Boolean))].map(esc).join(', ') || '—'}</dd>
        <dt>Sesiones</dt><dd>${rows.reduce((a, r) => a + (r.n_sessions || 0), 0)}</dd><dt>Edad media</dt><dd>${(() => { const ag = rows.map((r) => age(r.birth_date)).filter((x) => x != null); return ag.length ? num(ag.reduce((a, b) => a + b, 0) / ag.length, 1) + ' años' : '—'; })()}</dd></dl></div>
    </section>
    <section><h2>Estadística del grupo</h2><div class="kpis">
      <div class="kpi hl"><small>Media ± DE</small><div class="v">${fmt(st.mean, k)}<i>${esc(u)}</i></div><div class="s">± ${fmt(st.sd, k)} · n = ${st.n}</div></div>
      <div class="kpi"><small>Mediana (Q1–Q3)</small><div class="v">${fmt(st.median, k)}<i>${esc(u)}</i></div><div class="s">${st.q1 == null ? 'rango ' + fmt(st.min, k) + '–' + fmt(st.max, k) : fmt(st.q1, k) + ' – ' + fmt(st.q3, k)}</div></div>
      <div class="kpi"><small>Coef. de variación</small><div class="v">${num(st.cv, 1)}<i>%</i></div><div class="s">${st.cv == null ? '—' : st.cv < 10 ? 'Grupo homogéneo' : st.cv < 20 ? 'Heterogeneidad moderada' : 'Grupo muy heterogéneo'}</div></div>
      <div class="kpi"><small>Menor dif. importante</small><div class="v">${fmt(st.swc, k)}<i>${esc(u)}</i></div><div class="s">0,2 × DE entre atletas</div></div>
    </div></section>
    <section><h2>Ranking · ${esc(mLabel(k))}${esc(uu)} <small>verde = sobre la media · ámbar = bajo la media · banda = media ± DE</small></h2>
      <div class="chart" id="g1" style="height:${Math.max(60, ranked.length * 9 + 22)}mm"></div></section>
    <section class="flow"><h2>Posición de cada atleta</h2><table class="t"><thead><tr><th>#</th><th>Atleta</th><th class="n">Mejor<small>${esc(u)}</small></th><th class="n">Media sesiones<small>${esc(u)}</small></th>
      <th class="n">z</th><th class="n">% media</th><th class="n">Cambio<small>1.ª → última</small></th><th class="n">Ses.</th><th>Lectura</th></tr></thead>
      <tbody>${rows.map((r) => `<tr class="${r.best == null ? 'excl' : ''}"><td>${r.rank ?? '—'}</td><td><b>${esc(r.name)}</b><br><span style="color:var(--ink-3)">${esc(r.sport || '')}</span></td>
        <td class="n"><b>${fmt(r.best, k)}</b></td><td class="n">${fmt(r.mean_best, k)}</td><td class="n">${r.z == null ? '—' : U.signed(r.z, 2)}</td>
        <td class="n">${r.pct_of_mean == null ? '—' : num(r.pct_of_mean, 0) + ' %'}</td><td class="n">${r.change_pct == null ? '—' : U.signed(r.change_pct, 1) + ' %'}</td>
        <td class="n">${r.n_sessions}</td><td class="st"><span class="rating ${zc(r.z)}">${r.best == null ? 'Sin datos' : zl(r.z)}</span></td></tr>`).join('')}</tbody></table></section>
    ${ixIds.length ? `<section class="flow"><h2>Índices comparativos por atleta <small>mejor salto de cada test en el período</small></h2><table class="t"><thead><tr><th>Atleta</th>
      ${ixIds.map((id) => `<th class="n">${esc((ixName(id)?.name || id).replace(/^Índice de /, '').replace(/ \(.*\)$/, ''))}<small>${esc(ixName(id)?.unit || '')}</small></th>`).join('')}</tr></thead>
      <tbody>${ranked.map((r) => `<tr><td><b>${esc(r.name)}</b></td>${ixIds.map((id) => { const x = r.indices?.[id]; return `<td class="n">${x ? `${num(x.value, 1)} <span class="rating ${ratingInfo(x.rating).cls}">${esc(ratingInfo(x.rating).label)}</span>` : '—'}</td>`; }).join('')}</tr>`).join('')}</tbody></table></section>` : ''}
    <section><h2>Cómo leer este informe</h2><ol class="proto">
      <li><b>Puntaje z</b> = (marca − media del grupo) / DE. 0 es la media; ±1 incluye a ~2/3 de un grupo con distribución normal.</li>
      <li><b>Menor diferencia importante</b> (0,2 × DE entre atletas): diferencias menores entre dos atletas, o cambios menores de un atleta, probablemente no son relevantes en la práctica (${esc(g.swc_reference || 'Hopkins et al. 2009')}).</li>
      <li><b>CV del grupo</b> describe cuán parecidos son los atletas entre sí, no la fiabilidad de la medición.</li>
      <li>Con menos de ~8 atletas la media y la DE son inestables: úselas como referencia del propio grupo, no como norma poblacional.</li>
    </ol></section>
    ${METHOD_NOTE}`;
  draw('g1', C.groupBars(rows, k, st, { mode: 'light', print: true }));
}

// ---------------- reporte grupal multitest ----------------
async function groupAllReport(ids, days) {
  const g = await api.group({ ids, test: 'all', days: days || 0 });
  const cols = g.tests || [], rows = g.athletes || [], ranked = rows.filter((r) => r.z_global != null);
  if (!cols.length) throw new Error('Ninguno de los atletas elegidos tiene sesiones en el período.');
  const per = days ? `Últimos ${days} días` : 'Todo el historial';
  const sh = (c) => testInfo(c.test_id).short;
  const sg = U.signed;
  document.title = `Reporte grupal multitest · ${fDate(new Date().toISOString())}`;
  RUN = `<span><b>JUMP-CYBERSUTRO</b> · Informe grupal multitest</span><span>${cols.map(sh).join(' · ')} · ${rows.length} atletas</span>`;
  const verdict = (r) => {
    const ps = cols.map((c) => ({ c, x: r.cells[c.test_id] })).filter((o) => o.x?.z != null).sort((a, b) => b.x.z - a.x.z);
    if (ps.length < 2) return ps.length ? `Solo ${sh(ps[0].c)} evaluado.` : 'Sin datos.';
    const hi = ps[0], lo = ps[ps.length - 1];
    return `Fortaleza: <b>${esc(sh(hi.c))}</b> (${sg(hi.x.z, 2)}). A mejorar: <b>${esc(sh(lo.c))}</b> (${sg(lo.x.z, 2)}).${hi.x.z - lo.x.z > 1 ? ' Perfil desequilibrado.' : ' Perfil equilibrado.'}`;
  };
  doc.innerHTML = `${header('Informe grupal multitest', `Perfil de salto completo · ${per}`)}
    <section class="info" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr)">
      <div class="box"><h3>Grupo</h3><div class="big">${rows.length} atletas · ${cols.length} tests</div>
        <dl class="kv kv2"><dt>Tests</dt><dd>${cols.map((c) => esc(testInfo(c.test_id).name)).join(', ')}</dd><dt>Período</dt><dd>${esc(per)}</dd>
        <dt>Valor usado</dt><dd>Mejor marca de cada atleta en la métrica principal de cada test</dd></dl></div>
      <div class="box"><h3>Puntaje z global</h3><div class="big">Promedio de los z de cada test</div>
        <dl class="kv kv2"><dt>Qué es</dt><dd style="font-weight:400">Pone todos los tests en la misma escala (desviaciones respecto del grupo) para comparar perfiles completos.</dd>
        <dt>Completitud</dt><dd>${num(rows.reduce((a, r) => a + r.n_tests, 0) / Math.max(1, rows.length * cols.length) * 100, 0)} % de celdas con dato</dd></dl></div>
    </section>
    <section><h2>Ranking global <small>z promedio · 0 = media del grupo · verde ≥ +0,2 · ámbar ≤ −0,2</small></h2>
      <div class="chart" id="za" style="height:${Math.max(40, ranked.length * 8 + 14)}mm"></div></section>
    <section class="flow"><h2>Matriz de rendimiento <small>mejor marca · z respecto del grupo en cada test</small></h2><table class="t"><thead><tr><th>#</th><th>Atleta</th>
      ${cols.map((c) => `<th class="n">${esc(sh(c))}<small>${esc(mUnit(c.metric) || mLabel(c.metric))}</small></th>`).join('')}<th class="n">z global</th></tr></thead>
      <tbody>${rows.map((r) => `<tr class="${r.z_global == null ? 'excl' : ''}"><td>${r.rank ?? '—'}</td><td><b>${esc(r.name)}</b></td>
        ${cols.map((c) => { const x = r.cells[c.test_id]; return x ? `<td class="n z ${C.zClass(x.z)}"><b>${fmt(x.value, c.metric)}</b><small>${x.z == null ? '—' : sg(x.z, 2)}</small></td>` : '<td class="n">—</td>'; }).join('')}
        <td class="n"><b>${r.z_global == null ? '—' : sg(r.z_global, 2)}</b></td></tr>`).join('')}
      <tr><td></td><td style="color:var(--ink-3)">Media ± DE</td>${cols.map((c) => `<td class="n" style="color:var(--ink-3)">${fmt(c.stats.mean, c.metric)}<small>± ${fmt(c.stats.sd, c.metric)}</small></td>`).join('')}<td></td></tr></tbody></table></section>
    <section class="flow"><h2>Estadística del grupo por test</h2><table class="t"><thead><tr><th>Test</th><th>Métrica</th><th class="n">n</th><th class="n">Media</th><th class="n">DE</th><th class="n">CV %</th><th class="n">Mín.</th><th class="n">Máx.</th><th class="n">Menor dif. importante</th></tr></thead>
      <tbody>${cols.map((c) => { const st = c.stats, k = c.metric; return `<tr><td><span class="tb">${esc(sh(c))}</span> ${esc(testInfo(c.test_id).name)}</td><td>${esc(mLabel(k))}${mUnit(k) ? ' (' + esc(mUnit(k)) + ')' : ''}</td>
        <td class="n">${st.n}</td><td class="n"><b>${fmt(st.mean, k)}</b></td><td class="n">${fmt(st.sd, k)}</td><td class="n">${num(st.cv, 1)}</td><td class="n">${fmt(st.min, k)}</td><td class="n">${fmt(st.max, k)}</td><td class="n">${fmt(st.swc, k)}</td></tr>`; }).join('')}</tbody></table></section>
    <section><h2>Perfil de cada atleta <small>z por test · línea punteada = media del grupo · cada anillo = 1 DE</small></h2>
      <div class="radars">${ranked.map((r, i) => `<div><div class="chart" id="zr${i}"></div><p style="font-size:7.4pt;margin:1.2mm 0 0;color:var(--ink-2)">${verdict(r)}</p></div>`).join('')}</div></section>
    <section><h2>Cómo leer este informe</h2><ol class="proto">
      <li><b>Puntaje z</b> = (marca − media del grupo) / DE de ese test, con el signo invertido en métricas donde menos es mejor. Permite comparar tests con unidades distintas (cm, RSI, W/kg).</li>
      <li><b>z global</b> = promedio de los z disponibles del atleta. Si a un atleta le faltan tests, su z global se basa solo en los que hizo.</li>
      <li><b>Fortaleza / a mejorar</b> son relativas al grupo, no a normas poblacionales. Una diferencia &gt; 1 DE entre el mejor y el peor test indica un perfil desequilibrado que puede orientar el entrenamiento.</li>
      <li>Diferencias menores a 0,2 DE probablemente no son relevantes en la práctica (${esc(g.swc_reference || 'Hopkins et al. 2009')}).</li>
      <li>Con menos de ~8 atletas la media y la DE son inestables: úselas como referencia del propio grupo.</li>
    </ol></section>
    ${METHOD_NOTE}`;
  draw('za', C.zBars(rows, { mode: 'light', print: true }));
  ranked.forEach((r, i) => draw(`zr${i}`, C.radarProfile(r, cols, { mode: 'light', print: true, title: `${r.rank}. ${r.name}` })));
}

// Nota metodológica común a los reportes (limitaciones de la alfombra de contacto).
const METHOD_NOTE = `<section class="method-note"><h2>Nota metodológica</h2>
  <p>La alfombra de contacto mide tiempos (vuelo y contacto). La altura se calcula por tiempo de vuelo
  (h = g·t²/8) y la potencia, la fuerza y la rigidez son <b>estimaciones</b> por modelos publicados. Aterrizar con
  rodillas o tobillos flexionados alarga el vuelo y sobrestima la altura. Distintos sistemas de medición entregan
  valores absolutos distintos (Whitmer et al., 2015, doi:10.1519/JSC.0000000000000542): compare a cada atleta
  consigo mismo y con el mismo equipo. Los rangos de interpretación marcados como «definición propia» son
  orientativos. Fórmulas y referencias verificadas: docs/sport_science.md del proyecto JUMP-CYBERSUTRO.</p></section>`;

async function main() {
  try { setMeta(await api.meta()); } catch { /* respaldo: autor por defecto */ }
  try {
    if (Q.get('session')) await sessionReport(+Q.get('session'));
    else if (Q.get('athlete')) await athleteReport(+Q.get('athlete'));
    else if (Q.get('group') && Q.get('test') === 'all') await groupAllReport(Q.get('group'), +Q.get('days') || 0);
    else if (Q.get('group')) await groupReport(Q.get('group'), Q.get('test') || 'cmj', Q.get('metric'), +Q.get('days') || 0);
    else throw new Error('Falta ?session=ID, ?athlete=ID o ?group=IDS en la URL.');
  } catch (e) {
    doc.innerHTML = `${header('Informe de evaluación de salto', '')}<p class="err">No se pudo generar el reporte: ${esc(e.message)}</p>`;
    document.body.dataset.error = e.message;
  }
  // En una vista oculta (generación de PDF) WebKit puede pausar fuentes y frames: no esperar indefinidamente.
  try { await Promise.race([document.fonts?.ready, new Promise((r) => setTimeout(r, 1500))]); } catch {}
  paginate();
  drawAll();
  const markReady = () => { document.body.dataset.ready = '1'; };
  requestAnimationFrame(() => requestAnimationFrame(markReady));
  setTimeout(markReady, 400);
}
main();
