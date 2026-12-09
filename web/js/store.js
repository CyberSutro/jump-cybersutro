// Estado global mínimo + bus de eventos.
export const store = {
  mat: { connected: false, device: '', simulated: false },
  link: false,          // conexión SSE con el servidor
  contact: false,       // estado en vivo de la alfombra
  contactSince: 0,      // performance.now() del último cambio
  session: null,        // sesión activa (o null)
  capturing: false,
  athletes: [],
  prefs: JSON.parse(localStorage.getItem('jc.prefs') || '{}'),
};
export const bus = new EventTarget();
export const emit = (type, detail) => bus.dispatchEvent(new CustomEvent(type, { detail }));
export function on(type, fn) { const h = (e) => fn(e.detail); bus.addEventListener(type, h); return () => bus.removeEventListener(type, h); }
export function savePrefs(p) { Object.assign(store.prefs, p); localStorage.setItem('jc.prefs', JSON.stringify(store.prefs)); }
