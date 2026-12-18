// CYBER-JUMP — modo maqueta (?mock=1)
// Intercepta fetch('/api/...') y EventSource('/api/events') con datos falsos realistas.
// Solo se carga dinámicamente cuando la URL trae ?mock=1 (ver app.js y report.js).

const G = 9.81;
const params = new URLSearchParams(location.search);

// ---------- aleatorio con semilla (datos estables entre recargas) ----------
let seed = 20261208;
function rnd() { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; }
function gauss(m = 0, s = 1) { const u = 1 - rnd(), v = rnd(); return m + s * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); }
const round = (x, d = 2) => Math.round(x * 10 ** d) / 10 ** d;

// ---------- catálogo (imita science.py) ----------
const METRICS = {
  height_cm:   { label: 'Altura', unit: 'cm', decimals: 1, higher_is_better: true, description: 'Altura del centro de masa calculada por tiempo de vuelo: h = g·t²/8.' },
  flight_ms:   { label: 'Tiempo de vuelo', unit: 'ms', decimals: 0, higher_is_better: true, description: 'Tiempo entre despegue y aterrizaje.' },
  contact_ms:  { label: 'Tiempo de contacto', unit: 'ms', decimals: 0, higher_is_better: false, description: 'Tiempo en la alfombra antes del despegue.' },
  rsi:         { label: 'RSI', unit: '', decimals: 2, higher_is_better: true, description: 'Índice de fuerza reactiva: altura (m) / contacto (s).' },
  velocity_ms: { label: 'Velocidad de despegue', unit: 'm/s', decimals: 2, higher_is_better: true, description: 'v = g·t/2.' },
  power_w:     { label: 'Potencia pico', unit: 'W', decimals: 0, higher_is_better: true, description: 'Ecuación de Sayers (1999).' },
  power_wkg:   { label: 'Potencia relativa', unit: 'W/kg', decimals: 1, higher_is_better: true, description: 'Potencia pico / masa corporal.' },
};

const TESTS = {
  sj: { name: 'Squat Jump', short: 'SJ', mode: 'single', needs_drop_height: false, uses_contact: false, primary_metric: 'height_cm',
    description: 'Salto desde media sentadilla sin contramovimiento. Evalúa fuerza explosiva concéntrica.',
    protocol: ['Manos en la cintura durante todo el salto.', 'Bajar a 90° de rodilla y mantener 2–3 s sin moverse.', 'Saltar lo más alto posible sin contramovimiento.', 'Aterrizar con piernas extendidas y luego amortiguar.', '3 a 5 intentos con 30–60 s de pausa.'],
    metrics: ['height_cm', 'flight_ms', 'velocity_ms', 'power_w', 'power_wkg'] },
  cmj: { name: 'Countermovement Jump', short: 'CMJ', mode: 'single', needs_drop_height: false, uses_contact: false, primary_metric: 'height_cm',
    description: 'Salto con contramovimiento y manos en la cintura. Evalúa fuerza explosiva con ciclo estiramiento‑acortamiento.',
    protocol: ['De pie y quieto sobre la alfombra, manos en la cintura.', 'Contramovimiento rápido hasta ~90° de rodilla.', 'Saltar lo más alto posible de forma continua.', 'Aterrizar con piernas extendidas en el mismo lugar.', '3 a 5 intentos con 30–60 s de pausa.'],
    metrics: ['height_cm', 'flight_ms', 'velocity_ms', 'power_w', 'power_wkg'] },
  abk: { name: 'Abalakov', short: 'ABK', mode: 'single', needs_drop_height: false, uses_contact: false, primary_metric: 'height_cm',
    description: 'Salto con contramovimiento y braceo libre. Evalúa coordinación brazos‑piernas.',
    protocol: ['De pie y quieto sobre la alfombra, brazos libres.', 'Contramovimiento con impulso de brazos.', 'Saltar lo más alto posible.', 'Aterrizar con piernas extendidas.', '3 a 5 intentos.'],
    metrics: ['height_cm', 'flight_ms', 'velocity_ms', 'power_w', 'power_wkg'] },
  dj: { name: 'Drop Jump', short: 'DJ', mode: 'single', needs_drop_height: true, uses_contact: true, primary_metric: 'rsi',
    description: 'Caída desde un cajón y rebote inmediato. Evalúa fuerza reactiva.',
    protocol: ['Subir al cajón de la altura indicada, manos en la cintura.', 'Dejarse caer (no saltar) sobre la alfombra.', 'Rebotar lo más alto y rápido posible.', 'Minimizar el tiempo de contacto.', '3 a 5 intentos.'],
    metrics: ['height_cm', 'contact_ms', 'flight_ms', 'rsi', 'velocity_ms'] },
  rj: { name: 'Saltos repetidos', short: 'RJ', mode: 'continuous', needs_drop_height: false, uses_contact: true, primary_metric: 'rsi',
    description: 'Rebotes continuos con rodillas casi extendidas. Evalúa rigidez y fuerza reactiva.',
    protocol: ['Manos en la cintura.', 'Saltar de forma continua con mínimo contacto.', 'Rodillas casi extendidas, rebote de tobillo.', 'Serie de 10–15 saltos o 15 s.'],
    metrics: ['height_cm', 'contact_ms', 'flight_ms', 'rsi'] },
  free: { name: 'Salto libre', short: 'Libre', mode: 'single', needs_drop_height: false, uses_contact: false, primary_metric: 'height_cm',
    description: 'Registro libre sin protocolo fijo.', protocol: ['Saltar sobre la alfombra cuando quieras.'],
    metrics: ['height_cm', 'flight_ms', 'contact_ms'] },
};

function compute(test_id, flight_ms, contact_ms, mass) {
  const t = flight_ms / 1000, h = G * t * t / 8 * 100;
  const all = {
    height_cm: round(h, 2), flight_ms: round(flight_ms, 1), contact_ms: contact_ms != null ? round(contact_ms, 1) : null,
    velocity_ms: round(G * t / 2, 3), power_w: round(60.7 * h + 45.3 * mass - 2055, 1),
    rsi: contact_ms ? round((h / 100) / (contact_ms / 1000), 3) : null,
  };
  all.power_wkg = round(all.power_w / mass, 2);
  const out = {};
  for (const k of TESTS[test_id].metrics) out[k] = all[k];
  return out;
}
const flightFromHeight = (h) => Math.sqrt(8 * (h / 100) / G) * 1000;

function stats(jumps, test_id) {
  const valid = jumps.filter(j => !j.excluded), res = {};
  for (const k of TESTS[test_id].metrics) {
    const v = valid.map(j => j.metrics[k]).filter(x => x != null);
    if (!v.length) continue;
    const n = v.length, mean = v.reduce((a, b) => a + b, 0) / n;
    const sd = n > 1 ? Math.sqrt(v.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1)) : 0;
    const hib = METRICS[k].higher_is_better;
    res[k] = { mean: round(mean, 3), sd: round(sd, 3), cv: round(mean ? sd / mean * 100 : 0, 2), n,
      min: Math.min(...v), max: Math.max(...v), best: hib ? Math.max(...v) : Math.min(...v) };
  }
  return res;
}

function summary(s) {
  const valid = s.jumps.filter(j => !j.excluded);
  if (s.test_id !== 'rj' || valid.length < 4) return {};
  const h = valid.map(j => j.metrics.height_cm), first = h.slice(0, 3), last = h.slice(-3);
  const avg = a => a.reduce((x, y) => x + y, 0) / a.length;
  return {
    fatigue_pct: { label: 'Índice de fatiga', value: round((1 - avg(last) / avg(first)) * 100, 1), unit: '%' },
    rsi_mean: { label: 'RSI medio', value: round(avg(valid.map(j => j.metrics.rsi)), 2), unit: '' },
    n_jumps: { label: 'Saltos de la serie', value: valid.length, unit: '' },
  };
}

function finalize(s) {
  s.stats = stats(s.jumps, s.test_id);
  s.summary = summary(s);
  const pm = TESTS[s.test_id].primary_metric, hib = METRICS[pm].higher_is_better;
  const valid = s.jumps.filter(j => !j.excluded && j.metrics[pm] != null);
  valid.sort((a, b) => hib ? b.metrics[pm] - a.metrics[pm] : a.metrics[pm] - b.metrics[pm]);
  s.best_jump_id = valid[0]?.id ?? null;
  return s;
}

// ---------- base de datos falsa ----------
const athletes = [
  { id: 1, name: 'Catalina Rojas Vidal', birth_date: '2004-03-12', sex: 'F', sport: 'Vóleibol', body_mass: 62.5, height_cm: 176, notes: 'Atacante. Selección regional sub‑23.', base: 36 },
  { id: 2, name: 'Matías Fuentes Lagos', birth_date: '2001-07-23', sex: 'M', sport: 'Básquetbol', body_mass: 84.0, height_cm: 193, notes: '', base: 46 },
  { id: 3, name: 'Josefa Muñoz Pizarro', birth_date: '2007-11-02', sex: 'F', sport: 'Atletismo — salto alto', body_mass: 55.2, height_cm: 172, notes: 'Lesión de tobillo izq. en 2025, sin molestias.', base: 39 },
  { id: 4, name: 'Benjamín Soto Carrasco', birth_date: '1999-01-30', sex: 'M', sport: 'Fútbol', body_mass: 76.4, height_cm: 180, notes: '', base: 41 },
  { id: 5, name: 'Antonia Herrera Díaz', birth_date: '2003-05-17', sex: 'F', sport: 'Handball', body_mass: 66.0, height_cm: 171, notes: '', base: 32 },
  { id: 6, name: 'Vicente Araya Tapia', birth_date: '2006-09-08', sex: 'M', sport: 'Rugby', body_mass: 92.3, height_cm: 185, notes: 'Pilar. Foco en potencia.', base: 38 },
];
const bases = Object.fromEntries(athletes.map(a => [a.id, a.base]));
athletes.forEach(a => { delete a.base; a.created_at = '2026-05-02T10:00:00'; });

const sessions = [];
let nextSession = 1, nextJump = 1;
const factor = { sj: 0.9, cmj: 1, abk: 1.13, dj: 0.93, rj: 0.72, free: 1 };

function makeSession(ath, test_id, date, trend, nJumps, closed = true) {
  const s = { id: nextSession++, athlete_id: ath.id, athlete_name: ath.name, test_id, created_at: date.toISOString().slice(0, 19),
    body_mass: round(ath.body_mass + gauss(0, 0.6), 1), extra_mass: 0, drop_height_cm: test_id === 'dj' ? 40 : null,
    notes: '', closed, jumps: [] };
  const target = bases[ath.id] * factor[test_id] * trend;
  let t0 = date.getTime() / 1000;
  for (let i = 0; i < nJumps; i++) {
    let h = target * (1 + gauss(0, test_id === 'rj' ? 0.05 : 0.035));
    if (test_id === 'rj') h *= 1 - i * 0.008;
    const flight = flightFromHeight(h);
    const contact = test_id === 'dj' ? gauss(215, 18) : test_id === 'rj' ? gauss(185, 14) + i * 1.5 : null;
    t0 += test_id === 'rj' ? 0.65 : 35 + rnd() * 20;
    s.jumps.push({ id: nextJump++, session_id: s.id, idx: i + 1, t_takeoff: round(t0, 3), flight_ms: round(flight, 1),
      contact_ms: contact != null ? round(contact, 1) : null, excluded: false, exclusion_reason: null,
      metrics: compute(test_id, flight, contact, s.body_mass) });
  }
  if (nJumps > 4 && rnd() < 0.25) { const j = s.jumps[Math.floor(rnd() * nJumps)]; j.excluded = true; j.exclusion_reason = 'Excluido por el evaluador'; }
  sessions.push(finalize(s));
  return s;
}

const NOW = new Date('2026-12-08T18:30:00');
for (const a of athletes) {
  const start = new Date('2026-05-12T09:30:00');
  let d = new Date(start), k = 0;
  while (d < new Date('2026-12-05')) {
    const progress = (d - start) / (NOW - start);
    const trend = 1 + 0.085 * progress + gauss(0, 0.018);
    makeSession(a, 'cmj', d, trend, 4 + Math.floor(rnd() * 3));
    if (k % 2 === 0) { const d2 = new Date(d.getTime() + 15 * 60000); makeSession(a, 'sj', d2, trend, 3 + Math.floor(rnd() * 2)); }
    if (k % 2 === 0) { const d3 = new Date(d.getTime() + 30 * 60000); makeSession(a, 'abk', d3, trend, 3 + Math.floor(rnd() * 2)); }
    if (k % 3 === 1) { const d4 = new Date(d.getTime() + 45 * 60000); makeSession(a, 'dj', d4, trend, 4); }
    if (k % 3 === 2) { const d5 = new Date(d.getTime() + 50 * 60000); makeSession(a, 'rj', d5, trend, 12 + Math.floor(rnd() * 4)); }
    d = new Date(d.getTime() + (12 + Math.floor(rnd() * 8)) * 86400000);
    k++;
  }
}

// ---------- estado en vivo ----------
const live = { contact: true, capturing: false, session: null, connected: true };
if (!params.has('nosession')) {
  const testId = params.get('test') || 'cmj';
  const s = makeSession(athletes[0], testId, new Date(NOW), 1.09, testId === 'rj' ? 9 : 5, false);
  s.jumps.forEach(j => { j.excluded = false; });
  finalize(s);
  live.session = s;
  live.capturing = true;
}

// ---------- SSE falso ----------
const listeners = new Set();
class MockEventSource {
  constructor(url) { this.url = url; this.readyState = 0; this.handlers = {}; listeners.add(this);
    setTimeout(() => { this.readyState = 1; this.onopen?.({}); }, 30); }
  addEventListener(type, fn) { (this.handlers[type] ||= []).push(fn); }
  removeEventListener(type, fn) { this.handlers[type] = (this.handlers[type] || []).filter(f => f !== fn); }
  close() { this.readyState = 2; listeners.delete(this); }
  _emit(type, data) { const e = { type, data: JSON.stringify(data) }; (this.handlers[type] || []).forEach(f => f(e)); if (type === 'message') this.onmessage?.(e); }
}
function emit(type, data) { listeners.forEach(l => l._emit(type, data)); }
const clone = (x) => JSON.parse(JSON.stringify(x));

// Simula un salto completo: despegue -> vuelo -> aterrizaje -> jump/jump_rejected -> session
function simulateJump(flight_ms, contact_ms) {
  const s = live.session;
  const tNow = performance.now() / 1000;
  const fromLanding = contact_ms != null;
  live.contact = false;
  emit('contact', { on: false, t: tNow });
  emit('takeoff', { t: tNow, contact_ms: contact_ms ?? 0, contact_from_landing: fromLanding });
  setTimeout(() => {
    live.contact = true;
    emit('contact', { on: true, t: tNow + flight_ms / 1000 });
    emit('landing', { t: tNow + flight_ms / 1000, flight_ms, takeoff_t: tNow });
    setTimeout(() => {
      if (!s || s.closed || !live.capturing) return;
      if (flight_ms < 200) { emit('jump_rejected', { flight_ms, reason: 'Vuelo demasiado corto (posible rebote de contacto o paso fuera de la alfombra).' }); return; }
      if (s.test_id === 'dj' && contact_ms && contact_ms > 400) { emit('jump_rejected', { flight_ms, reason: 'Contacto mayor a 400 ms: no es un rebote reactivo.' }); return; }
      const uses = TESTS[s.test_id].uses_contact;
      const j = { id: nextJump++, session_id: s.id, idx: s.jumps.length + 1, t_takeoff: round(tNow, 3), flight_ms: round(flight_ms, 1),
        contact_ms: uses && contact_ms ? round(contact_ms, 1) : null, excluded: false, exclusion_reason: null,
        metrics: compute(s.test_id, flight_ms, uses ? contact_ms : null, s.body_mass + (s.extra_mass || 0)) };
      s.jumps.push(j);
      finalize(s);
      emit('jump', clone(j));
      emit('session', clone(s));
    }, 25);
  }, flight_ms);
}

let autoTimer = null, rjCount = 0;
function scheduleAuto() {
  clearTimeout(autoTimer);
  if (params.get('auto') === '0') return;
  const s = live.session;
  const continuous = s && TESTS[s.test_id].mode === 'continuous';
  autoTimer = setTimeout(() => {
    if (live.capturing && live.session && !live.session.closed) {
      const s = live.session, base = bases[s.athlete_id] * factor[s.test_id] * 1.09;
      if (continuous) {
        rjCount++;
        simulateJump(flightFromHeight(base * (1 + gauss(0, 0.05)) * (1 - rjCount * 0.004)), gauss(185, 14));
      } else if (rnd() < 0.14) {
        simulateJump(120 + rnd() * 90, null);
      } else {
        simulateJump(flightFromHeight(base * (1 + gauss(0, 0.035))), s.test_id === 'dj' ? gauss(215, 18) : null);
      }
    }
    scheduleAuto();
  }, continuous ? 750 : 4200 + rnd() * 2000);
}
scheduleAuto();

// ---------- router de la API falsa ----------
function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}
const err = (msg, status = 400) => json({ error: msg }, status);
const lite = (s) => { const { jumps, ...rest } = s; return { ...rest, n_jumps: jumps.length, best: s.stats[TESTS[s.test_id].primary_metric]?.best ?? null }; };

async function route(method, path, query, body) {
  let m;
  if (path === '/api/meta') return json({ tests: TESTS, metrics: METRICS, app: { name: 'CYBER-JUMP', version: '1.4.0-maqueta', author: { name: 'Luis Salinas', titles: ['Tecnólogo en Deportes y Recreación', 'Magíster en Ciencias de la Salud y el Deporte', 'Ingeniero en Ciberseguridad'], credit: 'Luis Salinas · Tecnólogo en Deportes y Recreación · Magíster en Ciencias de la Salud y el Deporte · Ingeniero en Ciberseguridad', license: 'GPL-3.0-or-later' } } });
  if (path === '/api/state') return json({ mat: { connected: live.connected, device: 'usb-0079_USB_Gamepad-event-joystick', simulated: true },
    live: { contact: live.contact }, session: live.session ? clone(live.session) : null, capturing: live.capturing });
  if (path === '/api/athletes' && method === 'GET') return json(athletes.map(a => {
    const ss = sessions.filter(s => s.athlete_id === a.id);
    return { ...a, n_sessions: ss.length, last_session: ss.length ? ss[ss.length - 1].created_at : null };
  }));
  if (path === '/api/athletes' && method === 'POST') {
    if (!body.name?.trim()) return err('El nombre es obligatorio.');
    const a = { id: Math.max(...athletes.map(x => x.id)) + 1, birth_date: null, sex: null, sport: '', body_mass: null, height_cm: null, notes: '', ...body, created_at: new Date().toISOString().slice(0, 19) };
    athletes.push(a); bases[a.id] = 38; return json(a, 201);
  }
  if ((m = path.match(/^\/api\/athletes\/(\d+)$/))) {
    const a = athletes.find(x => x.id === +m[1]); if (!a) return err('Atleta no encontrado.', 404);
    if (method === 'GET') return json(a);
    if (method === 'PUT') { Object.assign(a, body, { id: a.id }); return json(a); }
    if (method === 'DELETE') { athletes.splice(athletes.indexOf(a), 1); return json({ ok: true }); }
  }
  if ((m = path.match(/^\/api\/athletes\/(\d+)\/sessions$/))) {
    return json(sessions.filter(s => s.athlete_id === +m[1]).map(lite).reverse());
  }
  if ((m = path.match(/^\/api\/athletes\/(\d+)\/history$/))) {
    const test = query.get('test') || 'cmj', metric = query.get('metric') || 'height_cm';
    return json(sessions.filter(s => s.athlete_id === +m[1] && s.test_id === test && s.stats[metric])
      .map(s => ({ session_id: s.id, date: s.created_at, best: s.stats[metric].best, mean: s.stats[metric].mean, sd: s.stats[metric].sd, n: s.stats[metric].n })));
  }
  if ((m = path.match(/^\/api\/athletes\/(\d+)\/indices$/))) {
    const id = +m[1], best = {};
    for (const s of sessions.filter(x => x.athlete_id === id)) {
      const pm = s.test_id === 'dj' ? 'rsi' : 'height_cm';
      const v = s.stats[pm]?.best; if (v == null) continue;
      if (!best[s.test_id] || v > best[s.test_id][pm]) best[s.test_id] = { ...s.stats.height_cm && { height_cm: s.stats.height_cm.best }, [pm]: v };
    }
    const out = [];
    const rate = (v, cuts) => v < cuts[0] ? 'bajo' : v < cuts[1] ? 'normal' : v < cuts[2] ? 'bueno' : 'excelente';
    if (best.abk && best.cmj) { const v = (best.abk.height_cm - best.cmj.height_cm) / best.cmj.height_cm * 100;
      out.push({ id: 'iub', name: 'Índice de uso de brazos (IUB)', formula: '(ABK − CMJ) / CMJ × 100', value: round(v, 1), unit: '%', rating: rate(v, [8, 12, 18]),
        interpretation: v < 8 ? 'Baja contribución del braceo: trabajar coordinación brazos‑piernas.' : 'Buena transferencia del impulso de brazos al salto.', reference: 'Bosco (1994)' }); }
    if (best.cmj && best.sj) { const v = (best.cmj.height_cm - best.sj.height_cm) / best.sj.height_cm * 100;
      out.push({ id: 'ie', name: 'Índice de elasticidad (IE)', formula: '(CMJ − SJ) / SJ × 100', value: round(v, 1), unit: '%', rating: rate(v, [5, 10, 15]),
        interpretation: 'Aprovechamiento de la energía elástica del ciclo estiramiento‑acortamiento.', reference: 'Bosco et al. (1982)' }); }
    if (best.dj) { const v = best.dj.rsi;
      out.push({ id: 'rsi_dj', name: 'Fuerza reactiva (RSI DJ40)', formula: 'h (m) / tc (s)', value: round(v, 2), unit: '', rating: rate(v, [1.2, 1.6, 2.0]),
        interpretation: 'Capacidad de producir fuerza rápida en contactos cortos.', reference: 'Flanagan & Comyns (2008)' }); }
    if (best.dj && best.cmj && best.dj.height_cm) { const v = (best.dj.height_cm - best.cmj.height_cm) / best.cmj.height_cm * 100;
      out.push({ id: 'ir', name: 'Índice de reactividad', formula: '(DJ − CMJ) / CMJ × 100', value: round(v, 1), unit: '%', rating: rate(v, [-10, 0, 8]),
        interpretation: v < 0 ? 'El rebote no supera al CMJ: priorizar pliometría de contacto corto.' : 'Buen aprovechamiento de la caída.', reference: 'Young (1995)' }); }
    return json(out);
  }
  if (path === '/api/sessions' && method === 'POST') {
    const a = athletes.find(x => x.id === +body.athlete_id); if (!a) return err('Selecciona un atleta.');
    if (!TESTS[body.test_id]) return err('Test desconocido.');
    if (TESTS[body.test_id].needs_drop_height && !body.drop_height_cm) return err('Indica la altura de caída.');
    if (live.session && !live.session.closed) live.session.closed = true;
    const s = finalize({ id: nextSession++, athlete_id: a.id, athlete_name: a.name, test_id: body.test_id, created_at: new Date().toISOString().slice(0, 19),
      body_mass: +body.body_mass || a.body_mass, extra_mass: +body.extra_mass || 0, drop_height_cm: body.drop_height_cm ?? null, notes: body.notes || '', closed: false, jumps: [] });
    sessions.push(s); live.session = s; live.capturing = false; rjCount = 0; scheduleAuto();
    emit('session', clone(s));
    return json(clone(s), 201);
  }
  if ((m = path.match(/^\/api\/sessions\/(\d+)$/))) {
    const s = sessions.find(x => x.id === +m[1]); if (!s) return err('Sesión no encontrada.', 404);
    if (method === 'GET') return json(clone(s));
    if (method === 'DELETE') { sessions.splice(sessions.indexOf(s), 1); if (live.session === s) { live.session = null; live.capturing = false; } return json({ ok: true }); }
  }
  if ((m = path.match(/^\/api\/sessions\/(\d+)\/capture$/))) {
    const s = sessions.find(x => x.id === +m[1]); if (!s || s.closed) return err('La sesión no está activa.');
    live.capturing = !!body.on; return json({ capturing: live.capturing, session: clone(s) });
  }
  if ((m = path.match(/^\/api\/sessions\/(\d+)\/close$/))) {
    const s = sessions.find(x => x.id === +m[1]); if (!s) return err('Sesión no encontrada.', 404);
    s.closed = true; live.capturing = false; if (live.session === s) live.session = null; emit('session', clone(s)); return json(clone(s));
  }
  if ((m = path.match(/^\/api\/sessions\/(\d+)\/report$/))) {
    const s = sessions.find(x => x.id === +m[1]);
    await new Promise(r => setTimeout(r, 900));
    return json({ path: `~/Documentos/CYBER-JUMP/${s.created_at.slice(0, 10)}_${s.athlete_name.split(' ')[0]}_${TESTS[s.test_id].short}.pdf` });
  }
  if (path === '/api/jumps/restore' && method === 'POST') {
    const s = sessions.find(x => x.id === +body.session_id); if (!s) return err('Sesión no encontrada.', 404);
    if (s.jumps.some(j => j.id === +body.id)) return err('El salto ya existe.', 409);
    s.jumps.push(clone(body)); s.jumps.sort((a, b) => a.idx - b.idx);
    finalize(s); emit('session', clone(s)); return json(clone(body));
  }
  if ((m = path.match(/^\/api\/jumps\/(\d+)$/))) {
    const s = sessions.find(x => x.jumps.some(j => j.id === +m[1])); if (!s) return err('Salto no encontrado.', 404);
    const j = s.jumps.find(x => x.id === +m[1]);
    if (method === 'PATCH') { j.excluded = !!body.excluded; j.exclusion_reason = j.excluded ? 'Excluido por el evaluador' : null; }
    if (method === 'DELETE') { s.jumps.splice(s.jumps.indexOf(j), 1); }
    finalize(s); emit('session', clone(s));
    return json(method === 'DELETE' ? { ok: true } : clone(j));
  }
  if (path === '/api/simulate' && method === 'POST') {
    simulateJump(+body.flight_ms || 480, body.contact_ms != null ? +body.contact_ms : null);
    return json({ ok: true });
  }
  return err('Ruta no encontrada (maqueta): ' + path, 404);
}

const realFetch = window.fetch.bind(window);
window.fetch = async (input, init = {}) => {
  const url = new URL(typeof input === 'string' ? input : input.url, location.href);
  if (!url.pathname.startsWith('/api/')) return realFetch(input, init);
  const method = (init.method || 'GET').toUpperCase();
  let body = {};
  try { body = init.body ? JSON.parse(init.body) : {}; } catch { body = {}; }
  await new Promise(r => setTimeout(r, 40 + Math.random() * 60));
  return route(method, url.pathname, url.searchParams, body);
};
window.EventSource = MockEventSource;
window.__JUMP_MOCK__ = { simulateJump, live, sessions, athletes };
console.info('[CYBER-JUMP] Modo maqueta activo: API y SSE simulados.');
