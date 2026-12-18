// Componentes de interfaz: avisos (toast), modales, formulario de atleta, vista previa de reporte.
import { esc, $ } from './util.js';
import { icon } from './icons.js';
import { api } from './api.js';

export function toast(msg, kind = 'info', ms = 4200) {
  const host = $('#toasts');
  const t = document.createElement('div');
  t.className = `toast toast-${kind}`;
  t.setAttribute('role', kind === 'error' ? 'alert' : 'status');
  t.innerHTML = `${icon(kind === 'error' ? 'alert' : kind === 'ok' ? 'check' : 'info', 20)}<div>${msg}</div>`;
  host.appendChild(t);
  setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 300); }, ms);
}

// Aviso con un botón de acción (p. ej. Deshacer). La acción solo se puede usar una vez.
export function toastAction(msg, label, onAction, kind = 'info', ms = 7000) {
  const host = $('#toasts');
  const t = document.createElement('div');
  t.className = `toast toast-${kind} toast-act`;
  t.setAttribute('role', 'status');
  t.innerHTML = `${icon(kind === 'error' ? 'alert' : kind === 'ok' ? 'check' : 'info', 20)}<div>${msg}</div><button class="btn ghost sm" type="button">${esc(label)}</button>`;
  const close = () => { t.classList.add('out'); setTimeout(() => t.remove(), 300); };
  const timer = setTimeout(close, ms);
  t.querySelector('button').onclick = () => { clearTimeout(timer); close(); onAction(); };
  host.appendChild(t);
}

export function modal({ title, body, actions = [], wide = false, onMount }) {
  return new Promise((resolve) => {
    const wrap = document.createElement('div');
    wrap.className = 'modal-wrap';
    wrap.innerHTML = `<div class="modal${wide ? ' wide' : ''}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <header><h2>${esc(title)}</h2><button class="btn-icon" data-x aria-label="Cerrar">${icon('close')}</button></header>
      <div class="modal-body">${body}</div>
      ${actions.length ? `<footer>${actions.map((a, i) => `<button class="btn ${a.cls || ''}" data-a="${i}">${a.label}</button>`).join('')}</footer>` : ''}
    </div>`;
    document.body.appendChild(wrap);
    requestAnimationFrame(() => wrap.classList.add('in'));
    const close = (v) => { wrap.classList.remove('in'); setTimeout(() => wrap.remove(), 200); document.removeEventListener('keydown', onKey); resolve(v); };
    const onKey = (e) => { if (e.key === 'Escape') close(null); };
    document.addEventListener('keydown', onKey);
    wrap.addEventListener('mousedown', (e) => { if (e.target === wrap) close(null); });
    wrap.querySelector('[data-x]').onclick = () => close(null);
    wrap.querySelectorAll('[data-a]').forEach((b) => {
      b.onclick = async () => {
        const a = actions[+b.dataset.a];
        if (a.run) { b.disabled = true; try { const v = await a.run(wrap); if (v !== false) close(v ?? true); } finally { b.disabled = false; } }
        else close(a.value ?? null);
      };
    });
    onMount?.(wrap, close);
    setTimeout(() => wrap.querySelector('input,select,textarea')?.focus(), 60);
  });
}

export const confirmDlg = (title, text, okLabel = 'Eliminar') =>
  modal({ title, body: `<p class="muted">${text}</p>`, actions: [{ label: 'Cancelar', cls: 'ghost', value: false }, { label: okLabel, cls: 'danger', value: true }] });

// Crear/editar atleta. Devuelve el atleta guardado o null.
export function athleteForm(a = null) {
  const v = (k) => esc(a?.[k] ?? '');
  const body = `<form class="form grid2" onsubmit="return false">
    <label class="span2">Nombre completo<input name="name" required value="${v('name')}" placeholder="Ej.: Camila Pérez Soto" autocomplete="off"></label>
    <label>Fecha de nacimiento<input name="birth_date" type="date" value="${v('birth_date')}"></label>
    <label>Sexo<select name="sex">
      <option value="">—</option><option value="F" ${a?.sex === 'F' ? 'selected' : ''}>Femenino</option>
      <option value="M" ${a?.sex === 'M' ? 'selected' : ''}>Masculino</option><option value="X" ${a?.sex === 'X' ? 'selected' : ''}>Otro</option></select></label>
    <label>Deporte / disciplina<input name="sport" value="${v('sport')}" placeholder="Ej.: Vóleibol"></label>
    <label>Masa corporal (kg)<input name="body_mass" type="number" step="0.1" min="10" max="250" value="${v('body_mass')}"></label>
    <label>Estatura (cm)<input name="height_cm" type="number" step="0.5" min="80" max="250" value="${v('height_cm')}"></label>
    <label class="span2">Notas<textarea name="notes" rows="3" placeholder="Lesiones, posición, observaciones…">${v('notes')}</textarea></label>
    <p class="form-err span2" hidden></p>
  </form>`;
  return modal({
    title: a ? 'Editar atleta' : 'Nuevo atleta', body,
    actions: [{ label: 'Cancelar', cls: 'ghost' }, { label: a ? 'Guardar cambios' : 'Crear atleta', cls: 'primary', run: async (w) => {
      const f = w.querySelector('form'), fd = Object.fromEntries(new FormData(f));
      const err = w.querySelector('.form-err');
      if (!fd.name.trim()) { err.hidden = false; err.textContent = 'El nombre es obligatorio.'; return false; }
      const data = { name: fd.name.trim(), birth_date: fd.birth_date || null, sex: fd.sex || null, sport: fd.sport.trim(),
        body_mass: fd.body_mass ? +fd.body_mass : null, height_cm: fd.height_cm ? +fd.height_cm : null, notes: fd.notes.trim() };
      try { return a ? await api.updateAthlete(a.id, data) : await api.createAthlete(data); }
      catch (e) { err.hidden = false; err.textContent = e.message; return false; }
    } }],
    onMount: (w) => w.querySelector('form').addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') w.querySelector('footer .primary').click(); }),
  });
}

const mockQ = () => (new URLSearchParams(location.search).has('mock') ? '&mock=1' : '');

// Vista previa del reporte dentro de la app + generar PDF.
export function reportPreview({ session = null, athlete = null, group = null }) {
  if (group) return modal({
    title: 'Reporte grupal', wide: true,
    body: `<iframe class="report-frame" src="report.html?${new URLSearchParams({ group: group.ids, test: group.test, metric: group.metric || '', days: group.days || 0 })}${mockQ()}" title="Vista previa del reporte grupal"></iframe>`,
    actions: [
      { label: 'Cerrar', cls: 'ghost' },
      { label: `${icon('pdf', 18)} Guardar PDF`, cls: 'primary', run: async () => {
        try { const r = await api.groupReport(group); toast(`PDF guardado en <b>${esc(r?.path || '~/Documentos/CYBER-JUMP/')}</b>`, 'ok', 7000); }
        catch (e) { toast(esc(e.message), 'error'); }
        return false;
      } },
    ],
  });
  const q = session ? `session=${session}` : `athlete=${athlete}`;
  return modal({
    title: session ? 'Reporte de la sesión' : 'Reporte histórico del atleta', wide: true,
    body: `<iframe class="report-frame" src="report.html?${q}${mockQ()}" title="Vista previa del reporte"></iframe>`,
    actions: [
      { label: 'Cerrar', cls: 'ghost' },
      ...(session ? [{ label: `${icon('pdf', 18)} Guardar PDF`, cls: 'primary', run: async () => {
        try { const r = await api.report(session); toast(`PDF guardado en <b>${esc(r?.path || '~/Documentos/CYBER-JUMP/')}</b>`, 'ok', 7000); }
        catch (e) { toast(esc(e.message), 'error'); }
        return false;
      } }] : [{ label: `${icon('pdf', 18)} Imprimir / PDF`, cls: 'primary', run: async (w) => { w.querySelector('iframe').contentWindow.print(); return false; } }]),
    ],
  });
}

export async function generatePdf(sessionId, btn) {
  if (btn) { btn.disabled = true; btn.classList.add('busy'); }
  try { const r = await api.report(sessionId); toast(`PDF guardado en <b>${esc(r?.path || '~/Documentos/CYBER-JUMP/')}</b>`, 'ok', 7000); }
  catch (e) { toast(esc(e.message), 'error'); }
  finally { if (btn) { btn.disabled = false; btn.classList.remove('busy'); } }
}
