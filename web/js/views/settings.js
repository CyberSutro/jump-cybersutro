// AJUSTES: estado del equipo, modo demo (simular saltos), atajos y créditos.
import { api } from '../api.js';
import { store, on } from '../store.js';
import { META, esc, $, $$, num, author, licenseShort, logoSVG, wordmark, keyLabel } from '../util.js';
import { icon } from '../icons.js';
import { toast } from '../ui.js';

const G = 9.81;
const hFromT = (ms) => G * (ms / 1000) ** 2 / 8 * 100;

export async function mount(root) {
  const a = author();
  root.innerHTML = `<div class="setv">
    <h1>Ajustes</h1>
    <div class="card">
      <h3>${icon('usb', 20)} Prueba de alfombra</h3>
      <p class="demo-note">Muestra en vivo qué sectores detectan el pie, para encontrar las zonas con sensor.</p>
      <a class="btn accent lg" href="#/mattest">${icon('usb', 20)} ABRIR PRUEBA DE ALFOMBRA (${keyLabel('F4')})</a>
    </div>
    <div class="card">
      <h3>${icon('usb', 20)} Alfombra de contacto</h3>
      <dl class="kv" id="matkv"></dl>
    </div>
    <div class="card">
      <h3>${icon('bolt', 20)} Modo demostración</h3>
      <p class="demo-note">Inyecta un salto falso en la sesión activa (<code>POST /api/simulate</code>). Útil para probar la pantalla en vivo sin alfombra. Debe haber una sesión activa capturando.</p>
      <div class="range-row"><label for="fl">Tiempo de vuelo</label><input id="fl" type="range" min="150" max="750" step="5" value="520"><output id="flo"></output></div>
      <div class="range-row"><label for="ct">Tiempo de contacto</label><input id="ct" type="range" min="0" max="450" step="5" value="0"><output id="cto"></output></div>
      <div class="presets">
        <button class="chip" data-p="560,0">CMJ ~38 cm</button><button class="chip" data-p="620,0">CMJ ~47 cm</button>
        <button class="chip" data-p="500,210">DJ reactivo</button><button class="chip" data-p="420,180">Rebote</button><button class="chip" data-p="160,0">Falso vuelo (rechazo)</button>
      </div>
      <button class="btn accent lg" id="sim">${icon('jump', 22)} SIMULAR SALTO</button>
    </div>
    <div class="card">
      <h3>${icon('info', 20)} Atajos de teclado</h3>
      <div class="shortcuts">
        <kbd>${keyLabel('F1')}</kbd><span>Pantalla en vivo</span><kbd>${keyLabel('F2')}</kbd><span>Atletas</span><kbd>${keyLabel('F3')}</kbd><span>Grupos</span><kbd>${keyLabel('F4')}</kbd><span>Prueba de alfombra</span><kbd>${keyLabel('F5')}</kbd><span>Ajustes</span>
        <kbd>Espacio</kbd><span>Iniciar / pausar captura (en vivo)</span><kbd>Esc</kbd><span>Cerrar ventanas</span>
      </div>
    </div>
    <div class="card">
      <h3>Acerca de</h3>
      <div style="display:flex;align-items:center;gap:12px">${logoSVG(44)}${wordmark()}</div>
      <dl class="kv">
        <dt>Versión</dt><dd>${esc(META.app?.version || '—')}</dd>
        <dt>Autor</dt><dd><b>${esc(a.name)}</b><br><span class="muted">${a.titles.map(esc).join('<br>')}</span></dd>
        <dt>Licencia</dt><dd>${esc(a.license || 'GPL-3.0-or-later')} · gráficos con Apache ECharts (Apache-2.0)</dd>
        <dt>Datos</dt><dd>Todo se guarda localmente en este equipo.</dd>
      </dl>
    </div>
  </div>`;

  function renderMat() {
    const m = store.mat;
    $('#matkv', root).innerHTML = `<dt>Estado</dt><dd><span class="st ${m.connected ? 'st-good' : 'st-bad'}">${icon(m.connected ? 'check' : 'alert', 16)} ${m.connected ? 'Conectada' : 'Desconectada'}</span></dd>
      <dt>Dispositivo</dt><dd style="word-break:break-all">${esc(m.device || '—')}</dd>
      <dt>Origen</dt><dd>${m.simulated ? 'Simulada (modo demo)' : 'Alfombra USB real'}</dd>
      <dt>Servidor en vivo</dt><dd>${store.link ? 'Conectado' : 'Sin conexión'}</dd>
      <dt>Sesión activa</dt><dd>${store.session ? `#${store.session.id} · ${esc(store.session.athlete_name)} ${store.capturing ? '(capturando)' : '(en pausa)'}` : 'Ninguna'}</dd>`;
  }
  const upd = () => {
    const f = +$('#fl', root).value, c = +$('#ct', root).value;
    $('#flo', root).textContent = `${f} ms · ${num(hFromT(f), 1)} cm`;
    $('#cto', root).textContent = c ? `${c} ms` : 'sin contacto';
  };
  $('#fl', root).oninput = upd; $('#ct', root).oninput = upd; upd();
  $$('[data-p]', root).forEach((b) => b.onclick = () => { const [f, c] = b.dataset.p.split(','); $('#fl', root).value = f; $('#ct', root).value = c; upd(); });
  $('#sim', root).onclick = async () => {
    if (!store.session) toast('No hay sesión activa: el salto se detectará pero no se guardará.', 'info');
    const c = +$('#ct', root).value;
    try { await api.simulate(+$('#fl', root).value, c || null); toast('Salto simulado enviado.', 'ok', 2000); } catch (e) { toast(esc(e.message), 'error'); }
  };
  const offs = [on('mat', renderMat), on('state', renderMat), on('link', renderMat), on('session', renderMat)];
  renderMat();
  return () => offs.forEach((f) => f());
}
