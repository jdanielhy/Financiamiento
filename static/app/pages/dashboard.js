// dashboard.js - Dashboard page logic

import { apiFetch } from '../api.js';
import { escapeHTML, fmt } from '../utils.js';
import { showToast } from '../ui.js';

export async function loadDashboard() {
  const r = await apiFetch('/fonpesca/api/resumen');
  const d = await r.json();
  document.getElementById('d-contratos').textContent = d.totales.total_contratos?.toLocaleString() || '—';
  document.getElementById('d-monto').textContent     = '$' + fmt(d.totales.monto_total);
  document.getElementById('d-ben').textContent       = d.totales.beneficiarios?.toLocaleString() || '—';
  const cobrar = d.estados.reduce((a, e) => a + (e.por_cobrar || 0), 0);
  document.getElementById('d-cobrar').textContent    = '$' + fmt(cobrar);
  const tbody = document.getElementById('dash-tbody');
  tbody.innerHTML = d.estados.slice(0, 12).map(e => `
    <tr onclick="goEstado('${escapeHTML(e.estado)}')">
      <td><strong>${escapeHTML(e.estado)}</strong></td>
      <td class="mono">${e.total_contratos?.toLocaleString()}</td>
      <td class="mono">${e.beneficiarios?.toLocaleString()}</td>
      <td class="mono highlight">$${fmt(e.monto_total)}</td>
      <td class="mono">${e.reembolsables?.toLocaleString()}</td>
      <td class="mono" style="color:${e.por_cobrar>0?'var(--red)':'var(--green)'}">$${fmt(e.por_cobrar)}</td>
      <td class="mono">${e.cuotas_pendientes}</td>
    </tr>`).join('');
}

export function goEstado(e) {
  document.getElementById('fin-estado').value = e;
  document.querySelectorAll('.nav-item')[1].click();
}

window.loadDashboard = loadDashboard;
window.goEstado = goEstado;