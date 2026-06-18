// usuarios.js - Usuarios page logic

import { apiFetch } from '../api.js';
import { escapeHTML, badgeRol } from '../utils.js';
import { state } from '../state.js';
import { openModal, closeModal, showToast } from '../ui.js';

export async function loadUsers() {
  const r = await apiFetch('/fonpesca/api/usuarios');
  const d = await r.json();
  state.currentUsuarios = d;
  document.getElementById('usr-tbody').innerHTML = d.map(u => `
    <tr data-id="${u.id}" onclick="openUserModal(${u.id})">
      <td class="mono">${escapeHTML(u.username)}</td>
      <td>${escapeHTML(u.nombre_completo)||'—'}</td>
      <td>${badgeRol(u.rol)}</td>
      <td>${u.activo ? '<span class="badge badge-green">Activo</span>' : '<span class="badge badge-red">Inactivo</span>'}</td>
      <td style="font-size:11px;color:var(--text2)">${escapeHTML(u.ultimo_acceso)||'Nunca'}</td>
      <td>
        <button class="btn btn-sm btn-secondary">✏️ Editar</button>
        ${(state.ME.rol === 'administrador' || state.ME.rol === 'superadmin') ? `<button class="btn btn-sm" style="background:var(--red);border-color:var(--red);color:white;margin-left:4px" onclick="event.stopPropagation(); deleteUser(${u.id}, '${escapeHTML(u.username)}')">🗑️</button>` : ''}
      </td>
    </tr>`).join('');
}

export function openUserModal(idOrNull = null) {
  const u = (typeof idOrNull === 'number')
    ? state.currentUsuarios.find(x => x.id === idOrNull) || null
    : null;
  document.getElementById('musr-title').textContent = u ? 'Editar Usuario' : 'Nuevo Usuario';
  document.getElementById('usr-id').value       = u?.id || '';
  document.getElementById('u-username').value   = u?.username || '';
  document.getElementById('u-nombre').value     = u?.nombre_completo || '';
  document.getElementById('u-password').value   = '';
  document.getElementById('u-rol').value        = u?.rol || 'lector';
  document.getElementById('u-activo').value     = u?.activo !== undefined ? String(u.activo) : '1';
  document.getElementById('u-pw-hint').style.display = u ? 'inline' : 'none';
  openModal('modal-usr');
}

export async function saveUser() {
  const id = document.getElementById('usr-id').value;
  const data = {
    username: document.getElementById('u-username').value,
    nombre_completo: document.getElementById('u-nombre').value,
    password: document.getElementById('u-password').value || undefined,
    rol: document.getElementById('u-rol').value,
    activo: parseInt(document.getElementById('u-activo').value)
  };
  const url = id ? `/fonpesca/api/usuarios/${id}` : '/fonpesca/api/usuarios';
  const r = await apiFetch(url, {method: id?'PUT':'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(data)});
  const resBody = await r.json();
  if (r.ok) { showToast('✅ Usuario guardado'); closeModal('modal-usr'); loadUsers(); }
  else showToast('❌ ' + (resBody.error || 'Error'), 'error');
}

export async function deleteUser(id, username) {
  if (!confirm('¿Estás seguro de que deseas eliminar permanentemente al usuario "' + username + '"?')) return;
  const r = await apiFetch('/fonpesca/api/usuarios/' + id, {method: 'DELETE'});
  const res = await r.json();
  if (r.ok) { showToast('✅ Usuario eliminado'); loadUsers(); }
  else showToast('❌ ' + (res.error || 'Error al eliminar'), 'error');
}

window.loadUsers = loadUsers;
window.openUserModal = openUserModal;
window.saveUser = saveUser;
window.deleteUser = deleteUser;