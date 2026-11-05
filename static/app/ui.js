// ui.js - UI utilities (modals, toasts, pagination, etc.)

import { escapeHTML } from './utils.js';

export function showToast(msg, type = 'success') {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = `toast show ${type}`;
  setTimeout(() => t.className = 'toast', 3500);
}

export function openModal(id) {
  document.getElementById(id).classList.add('open');
}

export function closeModal(id) {
  document.getElementById(id).classList.remove('open');
}

export function renderPag(containerId, cur, total, cb) {
  const c = document.getElementById(containerId);
  c.innerHTML = '';

  const mkBtn = (label, page, disabled, active) => {
    const btn = document.createElement('button');
    btn.className = 'pag-btn' + (active ? ' active' : '');
    btn.textContent = label;
    btn.disabled = disabled;
    btn.addEventListener('click', () => cb(page));
    return btn;
  };

  c.appendChild(mkBtn('‹', cur - 1, cur === 1, false));
  const start = Math.max(1, cur - 2);
  const end   = Math.min(total, cur + 2);
  for (let i = start; i <= end; i++) {
    c.appendChild(mkBtn(String(i), i, false, i === cur));
  }
  c.appendChild(mkBtn('›', cur + 1, cur === total || total === 0, false));
}

export function showPage(el) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  // Cerrar modal de reporte si estaba abierto (antes se superponía en la página)
  const repModal = document.getElementById('modal-reporte');
  if (repModal) repModal.classList.remove('open');
  const rgModal = document.getElementById('modal-reporte-general');
  if (rgModal) rgModal.classList.remove('open');
  const name = el.dataset.page;
  document.getElementById('page-' + name).classList.add('active');
  el.classList.add('active');
  const group = el.closest('.nav-group');
  if (group) {
    group.querySelector('.nav-parent').classList.add('open');
    group.querySelector('.nav-submenu').classList.add('open');
  }
  if (window.__loaders && typeof window.__loaders[name] === 'function') {
    window.__loaders[name]();
  }
  return name;
}

export function toggleSubmenu(el) {
  el.classList.toggle('open');
  const sub = el.parentElement.querySelector('.nav-submenu');
  if (sub) sub.classList.toggle('open');
}

export function showEmptyState(containerId, icon = '📭', message = 'Sin resultados') {
  const tbody = document.getElementById(containerId);
  tbody.innerHTML = `<tr><td colspan="100%"><div class="empty-state"><div class="icon">${icon}</div>${escapeHTML(message)}</div></td></tr>`;
}