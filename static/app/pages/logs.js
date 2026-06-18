// logs.js - Logs page logic

import { apiFetch } from '../api.js';
import { escapeHTML } from '../utils.js';

export async function loadLogs() {
  const r = await apiFetch('/fonpesca/api/logs?per_page=200');
  const d = await r.json();
  const c = document.getElementById('logs-container');
  if (!d.data.length) { c.innerHTML = '<div class="loading">Sin registros</div>'; return; }
  c.innerHTML = d.data.map(l => `
    <div class="log-row">
      <div class="log-fecha">${escapeHTML((l.fecha||'').replace('T',' ').slice(0,16))}</div>
      <div class="log-user">${escapeHTML(l.usuario_nombre)||'—'}</div>
      <div>
        <span style="color:var(--text)">${escapeHTML(l.accion)}</span>
        ${l.detalle ? `<span style="color:var(--text2);font-size:11px"> · ${escapeHTML(l.detalle)}</span>` : ''}
        ${l.ip      ? `<span style="color:var(--text2);font-size:10px;float:right">${escapeHTML(l.ip)}</span>` : ''}
      </div>
    </div>`).join('');
}

window.loadLogs = loadLogs;