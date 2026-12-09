// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
// PRUEBA DE ALFOMBRA: muestra en vivo qué sectores de la alfombra detectan el pie, para encontrar las
// zonas con sensor y las zonas muertas antes de evaluar.
import { api } from '../api.js';
import { store, on } from '../store.js';
import { esc, $, num } from '../util.js';
import { icon } from '../icons.js';
import { toast } from '../ui.js';

const DEAD_S = 1.2;   // más que esto sin contacto = no es un vuelo: zona sin sensor o fuera de la alfombra

const label = (ch) => /^A\d+$/.test(ch) ? `Eje ${ch.slice(1)}` : /^K\d+$/.test(ch) ? `Sector ${ch.slice(1)}` : 'Simulado';

export async function mount(root) {
  root.innerHTML = `<div class="mtv">
    <div class="mtv-head">
      <div><h1>${icon('usb', 26)} Prueba de alfombra</h1>
        <p class="muted">Encuentra dónde detecta la alfombra antes de evaluar.</p></div>
      <button class="btn" id="mtreset">Reiniciar conteo</button>
    </div>
    <div class="mt-state big" id="mtstate"></div>
    <div class="mtv-body">
      <div class="card mtv-grid-card"><h3>Sectores detectados</h3><div class="mt-grid big" id="mtgrid"></div></div>
      <div class="card mtv-steps"><h3>Cómo usarla</h3><ol>
        <li>Párate en distintos puntos: centro, bordes, esquinas y cada flecha o cuadro dibujado.</li>
        <li><b class="c-lime">Verde</b>: hay sensor, y la tarjeta del sector se ilumina.</li>
        <li><b class="c-amber">Ámbar</b> estando de pie: <b>zona sin sensor</b>. No despegues ni caigas ahí.</li>
        <li>Marca con cinta dónde va cada pie, idealmente cada pie sobre un sector distinto.</li>
        <li>Evalúa siempre en esa misma posición: así los resultados son comparables entre sesiones.</li>
      </ol></div>
    </div>
  </div>`;

  const MT = { active: new Set(), seen: {}, lastContact: performance.now() };
  function renderGrid() {
    const chs = Object.keys(MT.seen).sort((a, b) => a.localeCompare(b, 'es', { numeric: true }));
    $('#mtgrid', root).innerHTML = chs.length
      ? chs.map((ch) => `<div class="mt-tile ${MT.active.has(ch) ? 'on' : ''}">
          <b>${esc(label(ch))}</b><span>${MT.seen[ch] || 0} pisadas</span></div>`).join('')
      : '<p class="muted">Aún no se detecta ningún sector. Pisa la alfombra para descubrirlos.</p>';
  }
  function renderState() {
    const el = $('#mtstate', root); if (!el) return;
    if (!store.mat.connected) {
      el.className = 'mt-state big dead';
      el.innerHTML = '<b>ALFOMBRA DESCONECTADA</b><span>Conecta el cable USB; la app la detecta sola.</span>';
      return;
    }
    const idle = (performance.now() - MT.lastContact) / 1000;
    el.className = `mt-state big ${store.contact ? 'on' : (idle > DEAD_S ? 'dead' : 'off')}`;
    el.innerHTML = store.contact
      ? `<b>CONTACTO</b><span>${[...MT.active].map(label).join(' · ') || '—'}</span>`
      : `<b>SIN CONTACTO</b><span>${idle > DEAD_S ? `hace ${num(idle, 1)} s · si estás de pie, esta es una zona sin sensor` : 'en el aire o fuera de la alfombra'}</span>`;
  }
  async function load() {
    try {
      const d = await api.matChannels();
      MT.active = new Set(d.active); MT.seen = { ...d.seen };
    } catch { /* sin servidor */ }
    MT.lastContact = performance.now();
    renderGrid(); renderState();
  }
  $('#mtreset', root).onclick = async () => {
    try { await api.resetChannels(); } catch (e) { toast(esc(e.message), 'error'); }
    load();
  };
  const tick = setInterval(renderState, 200);
  const offs = [
    on('channel', (d) => {
      if (d.on) MT.active.add(d.channel); else MT.active.delete(d.channel);
      MT.seen[d.channel] = d.count ?? MT.seen[d.channel] ?? 0;
      renderGrid(); renderState();
    }),
    on('contact', () => { MT.lastContact = performance.now(); renderState(); }),
    on('mat', renderState),
  ];
  load();
  return () => { clearInterval(tick); offs.forEach((f) => f()); };
}
