// beneficiarios.js - Beneficiarios page logic

import { apiFetch } from '../api.js';
import { escapeHTML, fmt, debounce, badgeRol } from '../utils.js';
import { renderPag, showEmptyState } from '../ui.js';
import { state } from '../state.js';
import { openModal, showToast, closeModal } from '../ui.js';

export async function loadBen() {
  const q      = document.getElementById('ben-search').value;
  const estado = document.getElementById('ben-estado').value;
  const r = await apiFetch(`/fonpesca/api/beneficiarios?q=${encodeURIComponent(q)}&estado=${estado}&page=${state.benPage}&per_page=50`);
  const d = await r.json();
  state.currentBeneficiarios = d.data || [];
  const tbody = document.getElementById('ben-tbody');
  if (!state.currentBeneficiarios.length) {
    showEmptyState('ben-tbody', '👥', 'Sin resultados');
    return;
  }
  tbody.innerHTML = state.currentBeneficiarios.map(b => `
    <tr data-id="${b.id}" onclick="openBenModal(${b.id})">
      <td><strong>${escapeHTML(b.nombre)}</strong></td>
      <td class="mono" style="font-size:11px">${escapeHTML(b.cedula)||'—'}</td>
      <td style="font-size:12px">${escapeHTML(b.telefono)||'—'}</td>
      <td style="font-size:12px">${escapeHTML(b.estado)||'—'}</td>
      <td style="font-size:12px">${escapeHTML(b.municipio)||'—'}</td>
      <td style="font-size:11px">${escapeHTML(b.conppa)||'—'}</td>
      <td>${b.sexo ? `<span class="badge ${b.sexo==='Femenino'?'badge-red':'badge-blue'}">${escapeHTML(b.sexo)}</span>` : '—'}</td>
    </tr>`).join('');
  document.getElementById('ben-info').textContent = `${d.total.toLocaleString()} registros`;
  renderPag('ben-pag', state.benPage, Math.ceil(d.total / 50), p => { state.benPage = p; loadBen(); });
}

export function calcularEdadBen() {
  const fNac = document.getElementById('b-fecha-nacimiento').value;
  if (!fNac) {
    document.getElementById('b-edad').value = '';
    return;
  }
  const birthDate = new Date(fNac);
  const today = new Date();
  let age = today.getFullYear() - birthDate.getFullYear();
  const m = today.getMonth() - birthDate.getMonth();
  if (m < 0 || (m === 0 && today.getDate() < birthDate.getDate())) {
    age--;
  }
  document.getElementById('b-edad').value = age;
}

export function openBenModal(idOrNull = null) {
  const b = (typeof idOrNull === 'number')
    ? state.currentBeneficiarios.find(x => x.id === idOrNull) || null
    : null;
  document.getElementById('mben-title').textContent = b ? 'Editar Beneficiario' : 'Nuevo Beneficiario';
  const flds = {
    'ben-id': b?.id||'', 'b-nombre': b?.nombre||'', 'b-cedula': b?.cedula||'',
    'b-telefono': b?.telefono||'', 'b-estado': b?.estado||'', 'b-municipio': b?.municipio||'',
    'b-ciudad': b?.ciudad||'', 'b-parroquia': b?.parroquia||'', 'b-conppa': b?.conppa||'',
    'b-comunidad': b?.comunidad_pesquera||'', 'b-sexo': b?.sexo||'', 'b-edad': b?.edad||'',
    'b-fecha-nacimiento': b?.fecha_nacimiento||''
  };
  Object.entries(flds).forEach(([id, val]) => { const el = document.getElementById(id); if (el) el.value = val; });
  openModal('modal-ben');
}

export async function saveBen() {
  const id = document.getElementById('ben-id').value;
  const data = {
    nombre: document.getElementById('b-nombre').value,
    cedula: document.getElementById('b-cedula').value,
    telefono: document.getElementById('b-telefono').value,
    estado: document.getElementById('b-estado').value,
    municipio: document.getElementById('b-municipio').value,
    ciudad: document.getElementById('b-ciudad').value,
    parroquia: document.getElementById('b-parroquia').value,
    conppa: document.getElementById('b-conppa').value,
    comunidad_pesquera: document.getElementById('b-comunidad').value,
    sexo: document.getElementById('b-sexo').value,
    edad: document.getElementById('b-edad').value || null,
    fecha_nacimiento: document.getElementById('b-fecha-nacimiento').value || null
  };
  const url = id ? `/fonpesca/api/beneficiarios/${id}` : '/fonpesca/api/beneficiarios';
  const r = await apiFetch(url, {method: id?'PUT':'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(data)});
  if (r.ok) { showToast('✅ Guardado'); closeModal('modal-ben'); loadBen(); }
  else showToast('❌ Error', 'error');
}

window.loadBen = loadBen;
window.calcularEdadBen = calcularEdadBen;
window.openBenModal = openBenModal;
window.saveBen = saveBen;