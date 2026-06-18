// resumen.js - Resumen page logic

import { apiFetch } from '../api.js';
import { escapeHTML, fmt } from '../utils.js';
import { goEstado } from './dashboard.js';

export async function loadResumen() {
  const r = await apiFetch('/fonpesca/api/resumen');
  const d = await r.json();
  document.getElementById('res-top').innerHTML = `
    <div class="stat-card"><div class="stat-label">Total Contratos</div><div class="stat-value mono">${d.totales.total_contratos?.toLocaleString()}</div></div>
    <div class="stat-card gold"><div class="stat-label">Monto Total (USD)</div><div class="stat-value mono">$${fmt(d.totales.monto_total)}</div></div>
    <div class="stat-card blue"><div class="stat-label">Beneficiarios</div><div class="stat-value mono">${d.totales.beneficiarios?.toLocaleString()}</div></div>`;
  document.getElementById('estado-grid').innerHTML = d.estados.map(e => `
    <div class="estado-card" onclick="goEstado('${escapeHTML(e.estado)}')">
      <h4>📍 ${escapeHTML(e.estado)}</h4>
      <div class="estado-stat"><span>Contratos</span><span>${e.total_contratos?.toLocaleString()}</span></div>
      <div class="estado-stat"><span>Beneficiarios</span><span>${e.beneficiarios?.toLocaleString()}</span></div>
      <div class="estado-stat"><span>Monto Total</span><span style="color:var(--gold)">$${fmt(e.monto_total)}</span></div>
      <div class="estado-stat"><span>Por Cobrar</span><span style="color:${e.por_cobrar>0?'var(--red)':'var(--green)'}">$${fmt(e.por_cobrar)}</span></div>
      <div class="estado-stat"><span>Cuotas Pend.</span><span style="color:${e.cuotas_pendientes>0?'var(--orange)':'var(--green)'}">${e.cuotas_pendientes}</span></div>
    </div>`).join('');
}

window.loadResumen = loadResumen;