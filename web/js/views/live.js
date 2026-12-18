// Pantalla EN VIVO: configuración de sesión, estado de la alfombra, último salto, KPIs, gráfico y tabla.
import { api } from '../api.js';
import { store, on, savePrefs } from '../store.js';
import { META, esc, $, $$, num, fmt, signed, mLabel, mUnit, mDec, mHib, testInfo, testMetrics, isContinuous, usesContact,
  statsFor, bestJump, initials, fDateTime, fDate, age, IS_MAC } from '../util.js';
import { icon } from '../icons.js';
import { toast, toastAction, modal, athleteForm, confirmDlg } from '../ui.js';
import { chart, dispose, sessionBars, flightContact } from '../charts.js';

const G = 9.81;
const HK = 'height_cm';
const DEL_KEY = IS_MAC ? '⌫' : 'Supr';   // en Mac la tecla «delete» envía Backspace

export async function mount(root) {
  const S = {
    athletes: [], athleteId: store.prefs.athleteId ?? null, testId: store.prefs.testId || 'cmj',
    query: '', pr: null, prKey: '', last: null, provisional: null, newId: null,
    chartMetric: HK, airRaf: 0, rejectTimer: 0, prTimer: 0,
  };
  const off = [];

  root.innerHTML = `
  <div class="live">
    <aside class="panel setup" id="setup" aria-label="Configuración de la sesión"></aside>
    <section class="live-main">
      <header class="live-head" id="lhead"></header>
      <div class="live-top">
        <div class="card hero" id="hero">
          <div class="status" id="status" data-s="empty" role="status" aria-live="off">
            <span class="status-dot"><i></i></span>
            <span class="status-txt" id="stxt">—</span>
            <span class="status-sub" id="ssub"></span>
            <span class="status-ms" id="airms"></span>
          </div>
          <div class="hero-body">
            <div class="hero-label"><span>Último salto</span><span id="hidx" class="hero-idx"></span>
              <button class="btn ghost sm hero-del" id="hdel" type="button" hidden title="Borrar este salto (tecla ${DEL_KEY})">${icon('trash', 16)} Borrar<kbd>${DEL_KEY}</kbd></button></div>
            <div class="hero-num" id="hnum"><span id="hval">—</span><small>cm</small></div>
            <div class="hero-sub" id="hsub"></div>
            <div class="hero-cmp" id="hcmp"></div>
          </div>
          <div class="hero-metrics" id="hmet"></div>
          <div class="reject" id="reject" hidden role="alert"></div>
          <div class="pr-burst" id="prb" hidden>${icon('trophy', 28)}<span>¡Nuevo récord personal!</span></div>
        </div>
        <div class="kpis" id="kpis"></div>
      </div>
      <div class="live-bottom">
        <div class="card chartcard">
          <header class="card-h"><h3 id="ctitle">Saltos de la sesión</h3><div class="chips" id="cchips"></div></header>
          <div class="charts" id="charts"><div class="ch" id="cbars"></div><div class="ch" id="ctvtc" hidden></div></div>
          <div class="empty-chart" id="cempty" hidden>${icon('jump', 40)}<p>Los saltos aparecerán aquí a medida que el atleta salte.</p></div>
        </div>
        <div class="card tablecard">
          <header class="card-h"><h3>Registro</h3><span class="muted" id="tcount"></span></header>
          <div class="tscroll"><table class="tbl" id="jt"></table></div>
        </div>
      </div>
    </section>
  </div>`;

  // ---------------- estado de la alfombra (crítico en latencia) ----------------
  const statusEl = $('#status', root), stxt = $('#stxt', root), ssub = $('#ssub', root), airms = $('#airms', root);
  function setStatus() {
    cancelAnimationFrame(S.airRaf); S.airRaf = 0;
    let s;
    if (!store.mat.connected) s = 'disc';
    else if (store.contact) s = 'contact';
    else s = performance.now() - store.contactSince < 2500 && store.contactSince ? 'air' : 'empty';
    statusEl.dataset.s = s;
    stxt.textContent = { disc: 'ALFOMBRA DESCONECTADA', contact: 'CONTACTO', air: 'EN EL AIRE', empty: 'SIN CONTACTO' }[s];
    ssub.textContent = { disc: 'Conecta la alfombra USB', contact: 'Atleta sobre la alfombra', air: '', empty: 'Alfombra libre' }[s];
    airms.textContent = '';
    if (s === 'air') {
      const t0 = store.contactSince;
      const tick = () => {
        const dt = performance.now() - t0;
        if (dt > 2500) { setStatus(); return; }
        airms.textContent = `${Math.round(dt)} ms`;
        S.airRaf = requestAnimationFrame(tick);
      };
      S.airRaf = requestAnimationFrame(tick);
    }
  }
  off.push(on('contact', setStatus), on('mat', () => { setStatus(); renderSetup(); }));
  setStatus();

  // ---------------- helpers ----------------
  const sess = () => store.session;
  const tid = () => sess()?.test_id || S.testId;
  const athlete = () => S.athletes.find((a) => a.id === (sess()?.athlete_id ?? S.athleteId)) || null;
  const jumps = () => (sess()?.jumps || []).slice().sort((a, b) => (a.idx ?? 0) - (b.idx ?? 0));

  async function loadAthletes() {
    try { S.athletes = await api.athletes(); store.athletes = S.athletes; } catch (e) { toast(esc(e.message), 'error'); }
    if (S.athleteId && !S.athletes.some((a) => a.id === S.athleteId)) S.athleteId = null;
  }
  async function loadPR() {
    const s = sess(); if (!s) { S.pr = null; S.prKey = ''; return; }
    const key = `${s.athlete_id}/${s.test_id}/${s.id}`;
    if (key === S.prKey) return;
    S.prKey = key;
    try {
      const h = await api.history(s.athlete_id, s.test_id, HK);
      let pr = null;
      for (const r of h || []) if (r.session_id !== s.id && r.best != null && (!pr || r.best > pr.best)) pr = r;
      S.pr = pr;
    } catch { S.pr = null; }
    renderHero(); renderKpis();
  }

  // ---------------- panel de configuración ----------------
  function renderSetup() {
    const el = $('#setup', root), s = sess();
    if (s) return renderActive(el, s);
    const a = athlete(), t = testInfo(S.testId);
    const q = S.query.trim().toLowerCase();
    const list = S.athletes.filter((x) => !q || x.name.toLowerCase().includes(q) || (x.sport || '').toLowerCase().includes(q));
    el.innerHTML = `
      <h2 class="panel-title">Nueva sesión</h2>
      <section class="field">
        <div class="field-h"><span>Atleta</span><button class="btn-link" id="newath">${icon('plus', 16)} Nuevo</button></div>
        ${a ? `<div class="ath-pick selected">
            <span class="avatar">${esc(initials(a.name))}</span>
            <div><b>${esc(a.name)}</b><small>${esc([a.sport, age(a.birth_date) != null ? age(a.birth_date) + ' años' : ''].filter(Boolean).join(' · '))}</small></div>
            <button class="btn-link" id="chg">Cambiar</button></div>`
        : `<div class="search">${icon('search', 18)}<input id="aq" placeholder="Buscar atleta…" value="${esc(S.query)}" autocomplete="off" aria-label="Buscar atleta"></div>
           <ul class="ath-list-mini" role="listbox">${list.slice(0, 5).map((x) => `<li role="option" data-id="${x.id}"><span class="avatar sm">${esc(initials(x.name))}</span><span>${esc(x.name)}<small>${esc(x.sport || '')}</small></span></li>`).join('')
             || `<li class="muted empty">Sin resultados. Crea un atleta nuevo.</li>`}</ul>`}
      </section>
      <section class="field">
        <div class="field-h"><span>Test</span></div>
        <div class="test-grid">${Object.entries(META.tests).map(([id, x]) => `<button class="test-tile${id === S.testId ? ' on' : ''}" data-t="${id}" aria-pressed="${id === S.testId}">
          <b>${esc(x.short || id)}</b><small>${esc(x.name)}</small></button>`).join('')}</div>
      </section>
      ${protocolBox(t)}
      <section class="field ${t.needs_drop_height ? 'grid3' : 'grid2'}">
        <label>Masa (kg)<input id="bm" type="number" step="0.1" min="10" max="250" value="${a?.body_mass ?? ''}" placeholder="kg"></label>
        <label>Carga extra (kg)<input id="xm" type="number" step="0.5" min="0" max="200" value="0"></label>
        ${t.needs_drop_height ? `<label class="need">Caída (cm)<input id="dh" type="number" step="1" min="5" max="120" value="${store.prefs.drop ?? 40}"></label>` : ''}
        <label class="span2" style="grid-column:1/-1">Notas (opcional)<input id="nt" placeholder="Ej.: post calentamiento, superficie, calzado…"></label>
      </section>
      <div class="setup-actions">
        <button class="btn primary xl" id="start" ${a ? '' : 'disabled'}>${icon('play', 26)}<span>INICIAR</span></button>
        <p class="hint">${a ? 'Crea la sesión y comienza a registrar saltos.' : 'Elige un atleta para comenzar.'}</p>
      </div>`;
    $('#newath', el).onclick = async () => { const n = await athleteForm(); if (n?.id) { await loadAthletes(); S.athleteId = n.id; savePrefs({ athleteId: n.id }); renderSetup(); toast(`Atleta <b>${esc(n.name)}</b> creado.`, 'ok'); } };
    $('#chg', el)?.addEventListener('click', () => { S.athleteId = null; S.query = ''; renderSetup(); $('#aq', root)?.focus(); });
    const aq = $('#aq', el);
    if (aq) aq.oninput = () => { S.query = aq.value; const pos = aq.selectionStart; renderSetup(); const n = $('#aq', root); n.focus(); n.setSelectionRange(pos, pos); };
    $$('[data-id]', el).forEach((li) => li.onclick = () => { S.athleteId = +li.dataset.id; savePrefs({ athleteId: S.athleteId }); renderSetup(); });
    $$('[data-t]', el).forEach((b) => b.onclick = () => { S.testId = b.dataset.t; savePrefs({ testId: S.testId }); renderSetup(); renderAll(); });
    $('#start', el).onclick = startSession;
  }

  function protocolBox(t) {
    return `<details class="protocol" ${store.prefs.protoClosed ? '' : 'open'}>
      <summary>${icon('info', 16)} Protocolo · ${esc(t.name)}</summary>
      ${t.description ? `<p>${esc(t.description)}</p>` : ''}
      <ol>${(t.protocol || []).map((p) => `<li>${esc(p)}</li>`).join('')}</ol></details>`;
  }

  function renderActive(el, s) {
    const a = athlete(), t = testInfo(s.test_id);
    el.innerHTML = `
      <h2 class="panel-title">Sesión en curso</h2>
      <div class="ath-pick selected big">
        <span class="avatar">${esc(initials(s.athlete_name || a?.name))}</span>
        <div><b>${esc(s.athlete_name || a?.name || 'Atleta')}</b><small>${esc(a?.sport || '')}</small></div>
      </div>
      <div class="sess-facts">
        <div><small>Test</small><b><span class="tbadge">${esc(t.short)}</span> ${esc(t.name)}</b></div>
        <div><small>Masa corporal</small><b>${num(s.body_mass, 1)} kg</b></div>
        <div><small>Carga extra</small><b>${num(s.extra_mass || 0, 1)} kg</b></div>
        ${s.drop_height_cm != null ? `<div><small>Altura de caída</small><b>${num(s.drop_height_cm, 0)} cm</b></div>` : ''}
      </div>
      <section class="field">
        <div class="field-h"><span>Cambiar test</span><small class="muted">sin terminar la evaluación</small></div>
        <div class="test-grid compact">${Object.entries(META.tests).map(([id, x]) => `<button class="test-tile${id === s.test_id ? ' on' : ''}" data-t="${id}" aria-pressed="${id === s.test_id}" title="${esc(x.name)}">
          <b>${esc(x.short || id)}</b></button>`).join('')}</div>
      </section>
      ${protocolBox(t)}
      <div class="setup-actions">
        <button class="btn xl ${store.capturing ? 'warn' : 'primary'}" id="cap" aria-keyshortcuts="Space">
          ${icon(store.capturing ? 'pause' : 'play', 26)}<span>${store.capturing ? 'PAUSAR' : (s.jumps?.length ? 'REANUDAR' : 'INICIAR')}</span></button>
        <button class="btn danger-outline lg" id="end">${icon('stop', 20)}<span>TERMINAR SESIÓN</span></button>
        <p class="hint"><kbd>Espacio</kbd> inicia o pausa la captura</p>
        ${store.mat.simulated ? `<button class="btn ghost" id="sim">${icon('bolt', 18)} Simular salto (demo)</button>` : ''}
      </div>`;
    $('#cap', el).onclick = toggleCapture;
    $('#end', el).onclick = endSession;
    $$('[data-t]', el).forEach((b) => b.onclick = () => switchTest(b.dataset.t));
    $('#sim', el)?.addEventListener('click', () => api.simulate(Math.round(430 + Math.random() * 160), usesContact(s.test_id) ? Math.round(170 + Math.random() * 70) : null).catch((e) => toast(esc(e.message), 'error')));
    $('details.protocol', el).addEventListener('toggle', (e) => savePrefs({ protoClosed: !e.target.open }));
  }

  async function startSession() {
    const btn = $('#start', root); btn.disabled = true;
    const t = testInfo(S.testId);
    const body = { athlete_id: S.athleteId, test_id: S.testId, body_mass: +$('#bm', root).value || null,
      extra_mass: +$('#xm', root).value || 0, drop_height_cm: t.needs_drop_height ? (+$('#dh', root).value || null) : null, notes: $('#nt', root).value.trim() };
    if (!body.body_mass) { toast('Indica la masa corporal del atleta (se usa para calcular potencia).', 'error'); btn.disabled = false; return; }
    if (t.needs_drop_height) savePrefs({ drop: body.drop_height_cm });
    try {
      const s = await api.createSession(body);
      store.session = s; S.last = null; S.provisional = null;
      await api.capture(s.id, true); store.capturing = true;
      renderAll(); loadPR();
    } catch (e) { toast(esc(e.message), 'error'); btn.disabled = false; }
  }
  // Cambia de test en medio de la evaluación: guarda la sesión del test actual y abre otra
  // para el mismo atleta (misma masa, carga y notas), manteniendo el estado de captura.
  // Si la sesión actual no tiene saltos, se descarta para no dejar sesiones vacías.
  let switching = false;
  async function switchTest(newTest) {
    const s = sess(); if (!s || switching || newTest === s.test_id) return;
    const t = testInfo(newTest);
    let drop = null;
    if (t.needs_drop_height) {
      drop = await modal({
        title: `Altura de caída · ${t.short}`,
        body: `<form class="form" onsubmit="return false"><label>Altura del cajón (cm)<input id="dhq" type="number" step="1" min="5" max="120" value="${s.drop_height_cm ?? store.prefs.drop ?? 40}"></label></form>`,
        actions: [{ label: 'Cancelar', cls: 'ghost' }, { label: `Cambiar a ${esc(t.short)}`, cls: 'primary', run: (w) => +w.querySelector('#dhq').value || false }],
        onMount: (w) => w.querySelector('#dhq').addEventListener('keydown', (e) => { if (e.key === 'Enter') w.querySelector('footer .primary').click(); }),
      });
      if (!drop) return;
      savePrefs({ drop });
    }
    switching = true;
    const wasCapturing = store.capturing, n = s.jumps?.length || 0, prev = testInfo(s.test_id).short;
    try {
      // Crear la nueva sesión cierra la activa en el servidor; así no hay parpadeo de "sin sesión".
      if (!n) await api.deleteSession(s.id);
      const ns = await api.createSession({ athlete_id: s.athlete_id, test_id: newTest, body_mass: s.body_mass,
        extra_mass: s.extra_mass || 0, drop_height_cm: drop, notes: s.notes || '' });
      store.session = ns; S.testId = newTest; savePrefs({ testId: newTest });
      S.last = null; S.provisional = null; S.pr = null; S.prKey = '';
      if (wasCapturing) await api.capture(ns.id, true);
      store.capturing = wasCapturing;
      renderAll(); loadPR();
      toast(n ? `${esc(prev)} guardado (${n} salto${n === 1 ? '' : 's'}). Ahora: <b>${esc(t.short)}</b>.` : `Ahora: <b>${esc(t.short)}</b>.`, 'ok');
    } catch (e) { toast(esc(e.message), 'error'); }
    finally { switching = false; }
  }

  async function toggleCapture() {
    const s = sess(); if (!s) return;
    try { const want = !store.capturing; await api.capture(s.id, want); store.capturing = want; renderSetup(); renderHead(); }
    catch (e) { toast(esc(e.message), 'error'); }
  }
  async function endSession() {
    const s = sess(); if (!s) return;
    const ok = await confirmDlg('Terminar sesión', `Se cerrará la sesión de <b>${esc(s.athlete_name)}</b> con ${s.jumps?.length || 0} saltos. Podrás verla y exportarla desde la ficha del atleta.`, 'Terminar sesión');
    if (!ok) return;
    try {
      await api.closeSession(s.id);
      store.session = null; store.capturing = false; S.last = null; S.pr = null; S.prKey = '';
      toast('Sesión guardada. Desde aquí puedes generar el Reporte PDF o exportar a Excel.', 'ok', 6000);
      location.hash = `#/session/${s.id}`;   // ir directo al detalle, donde están los botones de reporte
    } catch (e) { toast(esc(e.message), 'error'); }
  }

  // ---------------- cabecera ----------------
  function renderHead() {
    const s = sess(), el = $('#lhead', root);
    if (!s) { el.innerHTML = `<div><h1>En vivo</h1><p class="muted">Sin sesión activa · configura atleta y test a la izquierda</p></div>`; return; }
    const t = testInfo(s.test_id);
    el.innerHTML = `<div><h1>${esc(s.athlete_name)} <span class="sep">/</span> <span class="accent">${esc(t.short)}</span> <span class="h-test">${esc(t.name)}</span></h1>
      <p class="muted">Sesión #${s.id} · ${fDateTime(s.created_at)}</p></div>
      <div class="head-right">
        <span class="cap-pill ${store.capturing ? 'on' : ''}"><i></i>${store.capturing ? 'Capturando' : 'En pausa'}</span>
        <a class="btn ghost" href="#/session/${s.id}">${icon('session', 18)} Ver detalle</a>
      </div>`;
  }

  // ---------------- héroe: último salto ----------------
  function renderHero() {
    const s = sess(), js = jumps();
    const last = S.provisional || S.last || js[js.length - 1] || null;
    const hero = $('#hero', root);
    hero.classList.toggle('provisional', !!S.provisional);
    const hv = $('#hval', root);
    hv.textContent = last ? num(last.metrics?.[HK], 1) : '00,0';
    hv.classList.toggle('nil', !last);
    $('#hidx', root).textContent = last && !S.provisional ? `#${last.idx ?? js.length}` : '';
    const tc = last?.contact_ms ?? last?.metrics?.contact_ms;
    const canDel = !!(last && !S.provisional && last.id != null && js.some((x) => x.id === last.id));
    $('#hsub', root).innerHTML = last ? `<span>Vuelo <b>${num(last.flight_ms ?? last.metrics?.flight_ms, 0)} ms</b></span>${usesContact(tid()) && tc != null ? `<span>Contacto <b>${num(tc, 0)} ms</b></span>` : ''}${last.excluded ? '<span class="tag">excluido</span>' : ''}`
      : `<span class="muted">${s ? (store.capturing ? 'Esperando el primer salto…' : 'Captura en pausa') : 'Sin sesión activa'}</span>`;
    const hdel = $('#hdel', root);
    hdel.hidden = !canDel; hdel.onclick = () => removeJump(last);
    // comparaciones
    let cmp = '';
    if (last && !S.provisional && last.metrics?.[HK] != null) {
      const v = last.metrics[HK], b = statsFor(s, HK)?.best;
      const d1 = b != null ? v - b : null;
      cmp += `<div class="cmp"><small>vs mejor de la sesión</small><b class="${d1 >= -1e-9 ? 'up' : 'down'}">${d1 != null && Math.abs(d1) < 1e-9 ? '★ Mejor salto' : signed(d1, 1) + ' cm'}</b></div>`;
      if (S.pr) {
        const d2 = v - S.pr.best;
        cmp += `<div class="cmp"><small>vs récord personal<br>${num(S.pr.best, 1)} cm · ${fDate(S.pr.date)}</small><b class="${d2 > 0 ? 'up' : 'down'}">${signed(d2, 1)} cm <span class="pct">${num(v / S.pr.best * 100, 0)} %</span></b></div>`;
      } else if (s) cmp += `<div class="cmp"><small>Récord personal</small><b class="muted">Primera sesión de este test</b></div>`;
    }
    $('#hcmp', root).innerHTML = cmp;
    // otras métricas del último salto
    const others = testMetrics(tid()).filter((k) => k !== HK && k !== 'flight_ms' && k !== 'contact_ms');
    $('#hmet', root).innerHTML = others.map((k) => `<div><small>${esc(mLabel(k))}</small><b>${last && !S.provisional ? fmt(last.metrics?.[k], k) : '<span class="nil">—</span>'}<i>${esc(mUnit(k))}</i></b></div>`).join('');
  }

  function flashHero(isPR) {
    const n = $('#hnum', root);
    n.classList.remove('pop'); void n.offsetWidth; n.classList.add('pop');
    if (isPR) {
      const b = $('#prb', root); b.hidden = false; b.classList.remove('show'); void b.offsetWidth; b.classList.add('show');
      clearTimeout(S.prTimer); S.prTimer = setTimeout(() => { b.hidden = true; }, 4500);
    }
  }

  // ---------------- KPIs ----------------
  function renderKpis() {
    const s = sess(), st = statsFor(s, HK), js = jumps();
    const bj = bestJump(s, HK), nValid = js.filter((j) => !j.excluded).length;
    const cv = st?.cv;
    const cvR = cv == null || st.n < 2 ? null : cv < 5 ? ['good', 'Muy consistente'] : cv < 10 ? ['warn', 'Aceptable'] : ['bad', 'Variable'];
    const hasRsi = testMetrics(tid()).includes('rsi');
    const rs = hasRsi ? statsFor(s, 'rsi') : null;
    const card = (lbl, val, unit, sub, cls = '') => (val === '—' ? (val = '<span class="nil">—</span>') : 0, `<div class="card kpi ${cls}"><small>${lbl}</small><div class="kpi-v">${val}${unit ? `<i>${unit}</i>` : ''}</div><div class="kpi-s">${sub}</div></div>`);
    $('#kpis', root).innerHTML =
      card(`${icon('star', 14)} Mejor de la sesión`, st ? num(st.best, 1) : '—', 'cm', bj ? `Salto #${bj.idx}` : '&nbsp;', 'kpi-best')
      + card('Media ± DE', st ? `${num(st.mean, 1)}<span class="pm">± ${num(st.sd, 1)}</span>` : '—', 'cm', `${nValid} válidos de ${js.length}`)
      + card('Coef. de variación', cv != null && st.n > 1 ? num(cv, 1) : '—', '%', cvR ? `<span class="st st-${cvR[0]}">${icon(cvR[0] === 'good' ? 'check' : 'alert', 14)} ${cvR[1]}</span>` : 'Requiere 2 saltos')
      + (hasRsi
        ? card('RSI', rs ? num(rs.best, 2) : '—', '', rs ? `Mejor · media ${num(rs.mean, 2)}` : 'Fuerza reactiva', 'kpi-rsi')
        : card(`${icon('trophy', 14)} Récord personal`, S.pr ? num(S.pr.best, 1) : '—', 'cm', S.pr ? `${st ? `Hoy al ${num(st.best / S.pr.best * 100, 0)} % · ` : ''}${fDate(S.pr.date)}` : 'Sin registros previos'));
  }

  // ---------------- gráficos ----------------
  function renderChart() {
    const s = sess(), js = jumps(), t = tid(), cont = isContinuous(t);
    const ms = testMetrics(t).filter((k) => k !== 'flight_ms' && k !== 'contact_ms');
    if (!ms.includes(S.chartMetric)) S.chartMetric = ms[0] || HK;
    $('#cchips', root).innerHTML = ms.map((k) => `<button class="chip${k === S.chartMetric ? ' on' : ''}" data-m="${k}">${esc(mLabel(k))}</button>`).join('');
    $$('[data-m]', root).forEach((b) => b.onclick = () => { S.chartMetric = b.dataset.m; renderChart(); });
    $('#ctitle', root).textContent = `${mLabel(S.chartMetric)}${mUnit(S.chartMetric) ? ` (${mUnit(S.chartMetric)})` : ''} por salto`;
    const empty = !js.length;
    $('#cempty', root).hidden = !empty;
    $('#charts', root).classList.toggle('two', cont && usesContact(t));
    const tv = $('#ctvtc', root); tv.hidden = !(cont && usesContact(t));
    const bars = chart($('#cbars', root));
    bars.setOption(sessionBars(js, S.chartMetric, { lastId: js[js.length - 1]?.id, bestId: bestJump(s, S.chartMetric)?.id }), true);
    if (!tv.hidden) chart(tv).setOption(flightContact(js), true);
    bars.off('click');
    bars.on('click', (p) => { const j = p.data?.jump; if (j) toggleExclude(j); });
  }

  // ---------------- tabla ----------------
  function renderTable() {
    const s = sess(), js = jumps().reverse(), t = tid();
    let cols = testMetrics(t).slice();
    cols = [HK, ...cols.filter((k) => k !== HK)].filter((k) => k !== 'contact_ms' || usesContact(t)).slice(0, 3);
    const bid = bestJump(s, HK)?.id;
    $('#tcount', root).textContent = js.length ? `${js.length} salto${js.length === 1 ? '' : 's'}` : '';
    $('#jt', root).innerHTML = `<thead><tr><th>#</th>${cols.map((k) => `<th class="n">${esc(mLabel(k))}${mUnit(k) ? `<small>${esc(mUnit(k))}</small>` : ''}</th>`).join('')}<th class="act"><span class="sr">Acciones</span></th></tr></thead>
      <tbody>${js.map((j) => `<tr class="${j.excluded ? 'excl' : ''}${j.id === bid ? ' best' : ''}${j.id === S.newId ? ' new' : ''}" data-j="${j.id}">
        <td class="ix">${j.id === bid ? icon('star', 14, 'star') : ''}${j.idx}</td>
        ${cols.map((k) => `<td class="n">${fmt(j.metrics?.[k] ?? j[k], k)}</td>`).join('')}
        <td class="act"><button class="btn-icon" data-x="${j.id}" title="${j.excluded ? 'Incluir salto' : 'Excluir salto'}" aria-label="${j.excluded ? 'Incluir' : 'Excluir'} salto ${j.idx}">${icon(j.excluded ? 'eyeoff' : 'eye', 18)}</button>
          <button class="btn-icon del" data-d="${j.id}" title="Borrar salto" aria-label="Borrar salto ${j.idx}">${icon('trash', 18)}</button></td></tr>`).join('')
        || `<tr class="empty"><td colspan="${cols.length + 2}">${s ? 'Aún no hay saltos.' : 'Inicia una sesión para registrar saltos.'}</td></tr>`}</tbody>`;
    $$('[data-x]', root).forEach((b) => b.onclick = () => toggleExclude(js.find((j) => j.id === +b.dataset.x)));
    $$('[data-d]', root).forEach((b) => b.onclick = () => removeJump(js.find((j) => j.id === +b.dataset.d)));
  }

  async function refreshSession() {
    const s = sess(); if (!s) return;
    try { const f = await api.session(s.id); if (sess()?.id === f.id) { store.session = f; renderData(); } } catch {}
  }
  async function toggleExclude(j) {
    if (!j) return;
    try { await api.setExcluded(j.id, !j.excluded); j.excluded = !j.excluded; renderData(); refreshSession(); }
    catch (e) { toast(esc(e.message), 'error'); }
  }
  // Borrado inmediato (sin confirmar) con "Deshacer": en vivo hay que poder quitar rápido un salto malo.
  async function removeJump(j) {
    if (!j || j.id == null) return;
    const copy = JSON.parse(JSON.stringify(j));
    try {
      await api.deleteJump(j.id);
      const s = sess(); if (s) s.jumps = (s.jumps || []).filter((x) => x.id !== j.id);
      if (S.last?.id === j.id) S.last = null;
      if (S.newId === j.id) S.newId = null;
      renderData(); refreshSession();
      toastAction(`Salto #${esc(copy.idx)} borrado (${esc(fmt(copy.metrics?.[HK], HK, true))}).`, 'Deshacer', async () => {
        try { await api.restoreJump(copy); refreshSession(); toast(`Salto #${esc(copy.idx)} recuperado.`, 'ok'); }
        catch (e) { toast(esc(e.message), 'error'); }
      });
    } catch (e) { toast(esc(e.message), 'error'); }
  }
  function removeLastJump() {
    const js = jumps(); if (!sess() || S.provisional || !js.length) return;
    const last = (S.last && js.find((x) => x.id === S.last.id)) || js[js.length - 1];
    removeJump(last);
  }

  function renderData() { renderHero(); renderKpis(); renderChart(); renderTable(); }
  function renderAll() { renderSetup(); renderHead(); renderData(); }

  // ---------------- eventos en vivo ----------------
  off.push(on('landing', (d) => {
    if (!sess() || !store.capturing || !d?.flight_ms) return;
    const t = d.flight_ms / 1000;
    S.provisional = { flight_ms: d.flight_ms, metrics: { [HK]: G * t * t / 8 * 100, flight_ms: d.flight_ms } };
    renderHero(); flashHero(false);
  }));
  off.push(on('jump', (j) => {
    const s = sess(); if (!s || j.session_id !== s.id) return;
    s.jumps = s.jumps || [];
    if (!s.jumps.some((x) => x.id === j.id)) s.jumps.push(j);
    const isPR = S.pr && j.metrics?.[HK] > S.pr.best && !j.excluded;
    if (isPR) S.pr = { ...S.pr, best: j.metrics[HK], date: s.created_at, session_id: s.id, beaten: true };
    S.provisional = null; S.last = j; S.newId = j.id;
    renderData(); flashHero(isPR);
  }));
  off.push(on('jump_rejected', (d) => {
    S.provisional = null; renderHero();
    const el = $('#reject', root);
    el.innerHTML = `${icon('alert', 22)}<div><b>${esc(d?.title || 'Salto no registrado')}</b><span>${esc((d?.title && d?.reason?.startsWith(d.title + ': ') ? d.reason.charAt(d.title.length + 2).toUpperCase() + d.reason.slice(d.title.length + 3) : d?.reason) || 'No cumple los criterios del test.')}${d?.flight_ms ? ` · vuelo ${num(d.flight_ms, 0)} ms` : ''}</span></div>`;
    el.hidden = false; el.classList.remove('show'); void el.offsetWidth; el.classList.add('show');
    clearTimeout(S.rejectTimer); S.rejectTimer = setTimeout(() => { el.hidden = true; }, d?.title === 'Medición dudosa' ? 10000 : 5000);
  }));
  off.push(on('session', (d) => {
    if (sess() && d?.id === sess().id) { if (S.last) S.last = (d.jumps || []).find((j) => j.id === S.last.id) || S.last; renderData(); renderSetup(); }
    else if (!sess() || d?.closed) { renderAll(); }
  }));
  off.push(on('state', () => { renderAll(); loadPR(); }));

  const onKey = (e) => {
    if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName) || document.querySelector('.modal-wrap')) return;
    if ((e.key === 'Delete' || e.key === 'Backspace') && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); removeLastJump(); return; }
    if (e.code !== 'Space' || document.activeElement?.tagName === 'BUTTON') return;
    e.preventDefault(); if (sess()) toggleCapture();
  };
  document.addEventListener('keydown', onKey);

  await loadAthletes();
  renderAll();
  loadPR();

  return () => {
    off.forEach((f) => f()); document.removeEventListener('keydown', onKey);
    cancelAnimationFrame(S.airRaf); clearTimeout(S.rejectTimer); clearTimeout(S.prTimer);
    ['#cbars', '#ctvtc'].forEach((id) => dispose($(id, root)));
  };
}
