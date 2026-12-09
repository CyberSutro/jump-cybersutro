// JUMP-CYBERSUTRO — arranque de la SPA, navegación y conexión en vivo.
if (new URLSearchParams(location.search).has('mock')) await import('./mock.js');

const { api, connectEvents } = await import('./api.js');
const { setMeta, META, logoSVG, wordmark, esc, $, $$, creditHTML, siteHTML, author, licenseShort, keyLabel, IS_MAC } = await import('./util.js');
const { store, emit, on } = await import('./store.js');
const { icon } = await import('./icons.js');
const { toast } = await import('./ui.js');

const VIEWS = {
  live: () => import('./views/live.js'),
  athletes: () => import('./views/athletes.js'),
  session: () => import('./views/session.js'),
  settings: () => import('./views/settings.js'),
  mattest: () => import('./views/mattest.js'),
  group: () => import('./views/group.js'),
};
const NAV = [
  { id: 'live', label: 'En vivo', icon: 'live', key: 'F1' },
  { id: 'athletes', label: 'Atletas', icon: 'athletes', key: 'F2' },
  { id: 'group', label: 'Grupos', icon: 'group', key: 'F3' },
  { id: 'mattest', label: 'Alfombra', icon: 'usb', key: 'F4' },
  { id: 'settings', label: 'Ajustes', icon: 'settings', key: 'F5' },
];

// ---------- armazón ----------
const app = $('#app');
app.innerHTML = `
  <nav class="side" aria-label="Navegación principal">
    <a class="brand" href="#/live" aria-label="JUMP-CYBERSUTRO, inicio">${logoSVG(40)}${wordmark()}</a>
    <ul class="nav">${NAV.map((n) => `<li><a href="#/${n.id}" data-nav="${n.id}" title="${n.label} (${keyLabel(n.key)})">${icon(n.icon, 22)}<span>${n.label}</span><kbd>${keyLabel(n.key)}</kbd></a></li>`).join('')}</ul>
    <div class="side-foot">
      <div class="matcard" id="matcard">
        <div class="matcard-row"><span class="led" id="matled"></span><b id="mattxt">Alfombra</b></div>
        <small id="matdev">—</small>
      </div>
      <div class="side-meta"><span id="linktxt" class="link-off">Servidor: conectando…</span></div>
    </div>
  </nav>
  <main id="view" class="view" tabindex="-1"></main>
  <footer class="appfoot" id="appfoot"></footer>
  <div id="toasts" class="toasts" aria-live="polite"></div>`;

function renderFoot() {
  $('#appfoot').innerHTML = `${creditHTML()}<span class="foot-app">${siteHTML()}${siteHTML() ? ' · ' : ''}${esc(META.app?.name || 'JUMP-CYBERSUTRO')}${META.app?.version ? ' v' + esc(META.app.version) : ''} · ${esc(licenseShort(author().license))}</span>`;
}
renderFoot();

function renderMat() {
  const c = store.mat.connected;
  $('#matcard').className = 'matcard ' + (c ? 'ok' : 'bad');
  $('#mattxt').textContent = c ? (store.mat.simulated ? 'Alfombra simulada' : 'Alfombra conectada') : 'Alfombra desconectada';
  $('#matdev').textContent = c ? (store.mat.device || 'USB') : 'Revisa el cable USB';
  $('#matcard').title = `${$('#mattxt').textContent} · ${$('#matdev').textContent}`;
  $('#linktxt').textContent = store.link ? 'Servidor: en línea' : 'Servidor: sin conexión';
  $('#linktxt').className = store.link ? 'link-on' : 'link-off';
}
on('mat', renderMat);
on('link', renderMat);

// ---------- router ----------
let current = null, currentKey = '';
async function route() {
  const parts = (location.hash.replace(/^#\/?/, '') || 'live').split('/');
  const name = VIEWS[parts[0]] ? parts[0] : 'live';
  const key = parts.join('/');
  if (key === currentKey) return;
  currentKey = key;
  $$('[data-nav]').forEach((a) => a.classList.toggle('active', a.dataset.nav === name || (name === 'session' && a.dataset.nav === 'athletes')));
  try { current?.(); } catch (e) { console.error(e); }
  current = null;
  const el = $('#view');
  el.innerHTML = '';
  el.className = `view view-${name}`;
  const mod = await VIEWS[name]();
  if (key !== currentKey) return;
  current = await mod.mount(el, parts.slice(1));
  el.focus({ preventScroll: true });
}
window.addEventListener('hashchange', route);

document.addEventListener('keydown', (e) => {
  const i = IS_MAC && e.metaKey && /^[1-5]$/.test(e.key) && !e.altKey && !e.shiftKey
    ? +e.key - 1 : NAV.findIndex((n) => n.key === e.key);
  if (i >= 0) { e.preventDefault(); location.hash = '#/' + NAV[i].id; }
});

// ---------- datos iniciales + SSE ----------
async function loadState() {
  const st = await api.state();
  store.mat = st.mat || store.mat;
  store.contact = !!st.live?.contact;
  store.session = st.session && !st.session.closed ? st.session : null;
  store.capturing = !!st.capturing;
  emit('mat'); emit('state');
}

async function boot() {
  try {
    setMeta(await api.meta());
    renderFoot();
    await loadState();
  } catch (e) {
    toast(esc(e.message) + ' Reintentando…', 'error');
    setTimeout(boot, 2500);
    return;
  }
  connectEvents({
    status: (d) => { store.mat = { ...store.mat, ...d }; emit('mat'); },
    contact: (d) => { store.contact = !!d.on; store.contactSince = performance.now(); emit('contact', d); },
    takeoff: (d) => emit('takeoff', d),
    landing: (d) => emit('landing', d),
    jump: (d) => emit('jump', d),
    jump_rejected: (d) => emit('jump_rejected', d),
    channel: (d) => emit('channel', d),
    session: (d) => {
      if (d && !d.closed) store.session = d;
      else if (d && store.session?.id === d.id) { store.session = null; store.capturing = false; }
      emit('session', d);
    },
  }, (ok) => {
    const was = store.link; store.link = ok; emit('link');
    if (ok && !was) loadState().catch(() => {}); // al reconectar, resincroniza
  });
  renderMat();
  route();
}
boot();
