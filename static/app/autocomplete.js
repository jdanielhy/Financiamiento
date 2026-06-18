// autocomplete.js - Autocomplete functionality for beneficiarios and integrantes

import { apiFetch } from './api.js';
import { escapeHTML } from './utils.js';

export async function initAutocompleteBen() {
  const nameInp = document.getElementById('f-nombre-ben');
  const cedInp  = document.getElementById('f-cedula-ben');
  const nameRes = document.getElementById('f-nombre-results');
  const cedRes  = document.getElementById('f-cedula-results');

  const handleInput = async (e, resEl) => {
    const q = e.target.value.trim();
    if (q.length < 3) { resEl.style.display = 'none'; return; }
    const r = await apiFetch(`/fonpesca/api/beneficiarios?q=${encodeURIComponent(q)}&per_page=10`);
    const d = await r.json();
    if (!d.data || d.data.length === 0) { resEl.style.display = 'none'; return; }
    
    resEl.innerHTML = d.data.map(b => `
      <div class="autocomplete-item" onclick="seleccionarBenAC(${JSON.stringify(b).replace(/"/g, '&quot;')})">
        <b>${escapeHTML(b.cedula)}</b> — ${escapeHTML(b.nombre)}
      </div>`).join('');
    resEl.style.display = 'block';
  };

  nameInp.oninput = (e) => handleInput(e, nameRes);
  cedInp.oninput  = (e) => handleInput(e, cedRes);

  document.addEventListener('click', (e) => {
    if (!e.target.closest('.autocomplete-container')) {
      if (nameRes) nameRes.style.display = 'none';
      if (cedRes) cedRes.style.display  = 'none';
    }
  });
}

export async function seleccionarBenAC(b) {
  document.getElementById('f-nombre-results').style.display = 'none';
  document.getElementById('f-cedula-results').style.display = 'none';
  document.getElementById('f-nombre-ben').value = b.nombre;
  document.getElementById('f-cedula-ben').value = b.cedula;
  document.getElementById('f-estado').value     = b.estado || '';
  document.getElementById('f-municipio').value  = b.municipio || '';
  document.getElementById('f-parroquia').value  = b.parroquia || '';
  document.getElementById('f-conppa').value     = b.conppa || '';
  document.getElementById('f-comunidad').value  = b.comunidad_pesquera || '';
  checkSolvencia(b.cedula);
}

export async function checkSolvencia(cedula) {
  const alerta = document.getElementById('f-ben-alerta');
  alerta.style.display = 'none';
  if (!cedula) return;
  const r = await apiFetch('/fonpesca/api/beneficiarios/check-solvencia/' + encodeURIComponent(cedula));
  const d = await r.json();
  if (!d.es_solvente) {
    alerta.innerHTML = `<h4>⚠️ Advertencia de Morosidad</h4>
      El beneficiario tiene una deuda total de <b>$${d.deuda_total?.toLocaleString()}</b>.
      <ul>${d.contratos_pendientes?.map(c => `<li>Contrato <b>${escapeHTML(c.numero_contrato)}</b>: pendiente $${c.monto_pendiente?.toLocaleString()}</li>`).join('')}</ul>
      <p style="margin-top:5px; font-size:11px; opacity:0.8">Tome esto en cuenta antes de aprobar un nuevo financiamiento.</p>`;
    alerta.style.display = 'block';
  }
}

// Autocomplete for integrantes
export async function autocompleteIntegrante(inputEl, field) {
  const container = inputEl.closest('.autocomplete-container');
  const listEl = container.querySelector('.autocomplete-list');
  const q = inputEl.value.trim();
  if (q.length < 3) { listEl.style.display = 'none'; return; }
  
  const r = await apiFetch(`/fonpesca/api/beneficiarios?q=${encodeURIComponent(q)}&per_page=10`);
  const d = await r.json();
  if (!d.data || d.data.length === 0) { listEl.style.display = 'none'; return; }
  
  listEl.innerHTML = d.data.map(b => `
    <div class="autocomplete-item" onclick="seleccionarIntegranteAC(this, ${JSON.stringify(b).replace(/"/g, '&quot;')})">
      <b>${escapeHTML(b.cedula)}</b> — ${escapeHTML(b.nombre)}
    </div>`).join('');
  listEl.style.display = 'block';
}

export function seleccionarIntegranteAC(itemEl, b) {
  const row = itemEl.closest('.form-grid');
  row.querySelector('.fi-nombre').value = b.nombre;
  row.querySelector('.fi-cedula').value = b.cedula;
  row.querySelector('.fi-telefono').value = b.telefono || '';
  row.querySelector('.fi-sexo').value = b.sexo || '';
  row.querySelectorAll('.autocomplete-list').forEach(el => el.style.display = 'none');
}

// Make globally available for inline handlers
window.seleccionarBenAC = seleccionarBenAC;
window.autocompleteIntegrante = autocompleteIntegrante;
window.seleccionarIntegranteAC = seleccionarIntegranteAC;