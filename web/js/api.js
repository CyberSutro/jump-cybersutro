// Cliente HTTP + SSE de CYBER-JUMP (ver docs/CONTRACT.md)

async function req(method, path, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  let r;
  try { r = await fetch('/api' + path, opts); }
  catch { throw new Error('No hay conexión con el servidor local.'); }
  const txt = await r.text();
  let data = null;
  try { data = txt ? JSON.parse(txt) : null; } catch { data = txt; }
  if (!r.ok) throw new Error((data && data.error) || `Error ${r.status} en ${path}`);
  return data;
}

export const api = {
  meta: () => req('GET', '/meta'),
  state: () => req('GET', '/state'),
  athletes: () => req('GET', '/athletes'),
  athlete: (id) => req('GET', `/athletes/${id}`),
  createAthlete: (a) => req('POST', '/athletes', a),
  updateAthlete: (id, a) => req('PUT', `/athletes/${id}`, a),
  deleteAthlete: (id) => req('DELETE', `/athletes/${id}`),
  athleteSessions: (id) => req('GET', `/athletes/${id}/sessions`),
  history: (id, test, metric) => req('GET', `/athletes/${id}/history?test=${encodeURIComponent(test)}&metric=${encodeURIComponent(metric)}`),
  indices: (id) => req('GET', `/athletes/${id}/indices`),
  createSession: (s) => req('POST', '/sessions', s),
  session: (id) => req('GET', `/sessions/${id}`),
  capture: (id, on) => req('POST', `/sessions/${id}/capture`, { on }),
  closeSession: (id) => req('POST', `/sessions/${id}/close`, {}),
  deleteSession: (id) => req('DELETE', `/sessions/${id}`),
  setExcluded: (jumpId, excluded) => req('PATCH', `/jumps/${jumpId}`, { excluded }),
  deleteJump: (jumpId) => req('DELETE', `/jumps/${jumpId}`),
  restoreJump: (jump) => req('POST', '/jumps/restore', jump),
  report: (id) => req('POST', `/sessions/${id}/report`, {}),
  simulate: (flight_ms, contact_ms) => req('POST', '/simulate', contact_ms == null ? { flight_ms } : { flight_ms, contact_ms }),
  exportUrl: (id, ext) => `/api/sessions/${id}/export.${ext}`,
  group: (g) => req('GET', `/group?${new URLSearchParams(g)}`),
  groupReport: (g) => req('POST', '/group/report', g),
  matChannels: () => req('GET', '/mat/channels'),
  resetChannels: () => req('POST', '/mat/channels/reset', {}),
};

export const SSE_EVENTS = ['status', 'contact', 'takeoff', 'landing', 'jump', 'jump_rejected', 'session', 'channel'];

// Abre /api/events; EventSource se reconecta solo. handlers: {evento: fn(data)}; onLink(bool) informa enlace.
export function connectEvents(handlers, onLink) {
  const es = new EventSource('/api/events');
  for (const ev of SSE_EVENTS) {
    es.addEventListener(ev, (e) => {
      let d; try { d = JSON.parse(e.data); } catch { d = e.data; }
      try { handlers[ev]?.(d); } catch (err) { console.error('SSE', ev, err); }
    });
  }
  es.onopen = () => onLink?.(true);
  es.onerror = () => onLink?.(false);
  return es;
}
