// utils.js - Utility functions

export const ESTADOS = [
  'AMAZONAS','ANZOÁTEGUI','APURE','ARAGUA','BARINAS','BOLÍVAR','CARABOBO','COJEDES',
  'DELTA AMACURO','DISTRITO CAPITAL','FALCÓN','GUARICO','LA GUAIRA','LARA','MIRANDA','MONAGAS',
  'MÉRIDA','NUEVA ESPARTA','PORTUGUESA','SUCRE','TÁCHIRA','YARACUY','ZULIA'
];

export function escapeHTML(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function fmt(n, d = 2) {
  if (!n && n !== 0) return '—';
  return parseFloat(n).toLocaleString('es-VE', {minimumFractionDigits: d, maximumFractionDigits: d});
}

export function formatDate(d) {
  if (!d) return '—';
  const dt = new Date(d);
  if (isNaN(dt)) return d;
  return dt.toLocaleDateString('es-ES', {year:'numeric',month:'2-digit',day:'2-digit'});
}

export function debounce(fn, delay) {
  let t;
  return function(...args) { clearTimeout(t); t = setTimeout(() => fn(...args), delay); };
}

export function badge(modalidad) {
  const m = {REEMBOLSABLE:'badge-blue','NO REEMBOLSABLE':'badge-gold','DONACIÓN':'badge-green'};
  return `<span class="badge ${m[modalidad]||'badge-gray'}">${escapeHTML(modalidad)||'—'}</span>`;
}

export function badgeCuota(estado) {
  const m = {Pendiente:'badge-gold', Pagada:'badge-green', Abonada:'badge-orange'};
  return `<span class="badge ${m[estado]||'badge-gray'}">${escapeHTML(estado)}</span>`;
}

export function badgeRol(rol) {
  const m = {administrador:'badge-red', financiamiento:'badge-gold', recaudacion:'badge-green', lector:'badge-gray', atencion_ciudadana:'badge-blue'};
  return `<span class="badge ${m[rol]||'badge-gray'}">${escapeHTML(rol)}</span>`;
}

export function badgeSol(est) {
  const m = {Pendiente:'badge-gold', Aprobado:'badge-green', Rechazado:'badge-red'};
  return `<span class="badge ${m[est]||'badge-gray'}">${escapeHTML(est)||'—'}</span>`;
}

export function getMesNombre(m) {
  const meses = {
    '01':'Enero','02':'Febrero','03':'Marzo','04':'Abril','05':'Mayo','06':'Junio',
    '07':'Julio','08':'Agosto','09':'Septiembre','10':'Octubre','11':'Noviembre','12':'Diciembre'
  };
  return meses[m] || 'Mes Desconocido';
}

export function populateEstados(ids = ['fin-estado','ben-estado','rec-estado','mot-estado','f-estado','b-estado']) {
  ids.forEach(id => {
    const sel = document.getElementById(id);
    if (!sel) return;
    ESTADOS.forEach(e => {
      const o = document.createElement('option');
      o.value = e; o.textContent = e;
      sel.appendChild(o);
    });
  });
}