// geo.js - Geo cascada functions (loadMunicipios, loadConppas, etc.)

import { apiFetch } from './api.js';

const GEO_CONFIG = {
  fin:   { estado: 'fin-estado',   municipio: 'fin-municipio',   conppa: 'fin-conppa' },
  rec:   { estado: 'rec-estado',   municipio: 'rec-municipio',   conppa: 'rec-conppa' },
  mot:   { estado: 'mot-estado',   municipio: 'mot-municipio',   conppa: 'mot-conppa' },
  ben:   { estado: 'b-estado',     municipio: 'b-municipio',     conppa: 'b-conppa' },
  sol:   { estado: 'f-estado',     municipio: 'f-municipio',     conppa: 'f-conppa', parroquia: 'f-parroquia', comunidad: 'f-comunidad' }
};

async function loadGeo(prefix, field) {
  const cfg = GEO_CONFIG[prefix];
  if (!cfg) return;
  
  const estadoSel = document.getElementById(cfg.estado);
  if (!estadoSel) return;
  const estado = estadoSel.value;

  if (field === 'municipio') {
    const r = await apiFetch('/fonpesca/api/municipios?estado=' + encodeURIComponent(estado));
    const d = await r.json();
    const sel = document.getElementById(cfg.municipio);
    sel.innerHTML = '<option value="">Municipio</option>';
    d.forEach(m => { const o = document.createElement('option'); o.value = m; o.textContent = m; sel.appendChild(o); });
    const conppaSel = document.getElementById(cfg.conppa);
    if (conppaSel) conppaSel.innerHTML = '<option value="">CONPPA</option>';
  } else if (field === 'conppa') {
    const municipioSel = document.getElementById(cfg.municipio);
    if (!municipioSel || !municipioSel.value) return;
    const municipio = municipioSel.value;
    const r = await apiFetch(`/fonpesca/api/conppas?estado=${encodeURIComponent(estado)}&municipio=${encodeURIComponent(municipio)}`);
    const d = await r.json();
    const sel = document.getElementById(cfg.conppa);
    sel.innerHTML = '<option value="">CONPPA</option>';
    d.forEach(c => { const o = document.createElement('option'); o.value = c; o.textContent = c; sel.appendChild(o); });
  }
}

export async function loadMunicipios(prefix) {
  await loadGeo(prefix, 'municipio');
}

export async function loadConppas(prefix) {
  await loadGeo(prefix, 'conppa');
}

// Expose globally for inline onclick handlers
window.loadMunicipios = (p) => loadMunicipios(p || 'fin');
window.loadConppas = (p) => loadConppas(p || 'fin');

// Specific functions for each prefix (for backward compatibility with inline handlers)
export async function loadFinMunicipios() { await loadGeo('fin', 'municipio'); }
export async function loadFinConppas() { await loadGeo('fin', 'conppa'); }
export async function loadRecMunicipios() { await loadGeo('rec', 'municipio'); }
export async function loadRecConppas() { await loadGeo('rec', 'conppa'); }
export async function loadMotMunicipios() { await loadGeo('mot', 'municipio'); }
export async function loadMotConppas() { await loadGeo('mot', 'conppa'); }
export async function loadBenMunicipios() { await loadGeo('ben', 'municipio'); }
export async function loadBenConppas() { await loadGeo('ben', 'conppa'); }
export async function loadSolMunicipios() { await loadGeo('sol', 'municipio'); }
export async function loadSolConppas() { await loadGeo('sol', 'conppa'); }

// Make specific functions global
window.loadFinMunicipios = loadFinMunicipios;
window.loadFinConppas = loadFinConppas;
window.loadRecMunicipios = loadRecMunicipios;
window.loadRecConppas = loadRecConppas;
window.loadMotMunicipios = loadMotMunicipios;
window.loadMotConppas = loadMotConppas;
window.loadBenMunicipios = loadBenMunicipios;
window.loadBenConppas = loadBenConppas;
window.loadSolMunicipios = loadSolMunicipios;
window.loadSolConppas = loadSolConppas;