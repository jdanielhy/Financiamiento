// main.js - Application entry point

import { apiFetch, getCsrfToken } from './api.js';
import { escapeHTML, fmt, debounce, populateEstados, formatDate, getMesNombre, badge, badgeCuota, badgeRol, badgeSol, ESTADOS } from './utils.js';
import { showToast, openModal, closeModal, renderPag, showPage, toggleSubmenu, showEmptyState } from './ui.js';
import { loadMunicipios, loadConppas } from './geo.js';
import { initAutocompleteBen, seleccionarBenAC, autocompleteIntegrante, seleccionarIntegranteAC } from './autocomplete.js';
import { renderReporteChart, exportarReporteExcel, setReporteData, setChartInstance, getReporteData } from './chart.js';
import { state, setME } from './state.js';
import {
  showRecDetalle, openAbono, saveAbono, delAbono, calcAbono,
  onMetodoPagoChange, openFinModal, toggleTipoContrato, toggleSubtipoOtro,
  agregarIntegranteFila, saveFin, calcMontos, calcCuota, genContrato,
  showModalTotalRec, updateTotalRecModal,
  exportarFinanciamientos, loadReporteMensual, toggleConfigMetas, saveMetas,
  openReporteGeneral, exportarReporteGeneralExcel, exportarReporteGeneralPdf,
  openReporteClasificacion, renderReporteClasificacion, exportarReporteClasificacionExcel,
  openReporteConsolidado, renderReporteConsolidado, exportarReporteConsolidadoExcel,
  generarMailmergeConsolidado
} from './globals.js';

// Re-export for global access (inline handlers)
window.escapeHTML = escapeHTML;
window.fmt = fmt;
window.formatDate = formatDate;
window.getMesNombre = getMesNombre;
window.badge = badge;
window.badgeCuota = badgeCuota;
window.badgeRol = badgeRol;
window.badgeSol = badgeSol;
window.showToast = showToast;
window.openModal = openModal;
window.closeModal = closeModal;
window.renderPag = renderPag;
window.showPage = showPage;
window.toggleSubmenu = toggleSubmenu;
window.loadMunicipios = loadMunicipios;
window.loadConppas = loadConppas;
window.seleccionarBenAC = seleccionarBenAC;
window.autocompleteIntegrante = autocompleteIntegrante;
window.seleccionarIntegranteAC = seleccionarIntegranteAC;

// Global functions from globals.js
window.showRecDetalle       = showRecDetalle;
window.openAbono            = openAbono;
window.saveAbono            = saveAbono;
window.delAbono             = delAbono;
window.calcAbono            = calcAbono;
window.onMetodoPagoChange   = onMetodoPagoChange;
window.openFinModal         = openFinModal;
window.toggleTipoContrato   = toggleTipoContrato;
window.toggleSubtipoOtro    = toggleSubtipoOtro;
window.agregarIntegranteFila = agregarIntegranteFila;
window.saveFin              = saveFin;
window.genContrato          = genContrato;
window.calcMontos           = calcMontos;
window.calcCuota            = calcCuota;
window.showModalTotalRec    = showModalTotalRec;
window.updateTotalRecModal  = updateTotalRecModal;
window.exportarFinanciamientos = exportarFinanciamientos;
window.loadReporteMensual   = loadReporteMensual;
window.toggleConfigMetas    = toggleConfigMetas;
window.saveMetas            = saveMetas;
window.exportarReporteExcel = exportarReporteExcel;
window.openReporteGeneral   = openReporteGeneral;
window.exportarReporteGeneralExcel = exportarReporteGeneralExcel;
window.exportarReporteGeneralPdf  = exportarReporteGeneralPdf;
window.openReporteClasificacion   = openReporteClasificacion;
window.renderReporteClasificacion = renderReporteClasificacion;
window.exportarReporteClasificacionExcel = exportarReporteClasificacionExcel;
window.openReporteConsolidado   = openReporteConsolidado;
window.renderReporteConsolidado = renderReporteConsolidado;
window.exportarReporteConsolidadoExcel = exportarReporteConsolidadoExcel;
window.generarMailmergeConsolidado = generarMailmergeConsolidado;

// API fetch helper
window.apiFetch = apiFetch;
window.getCsrfToken = getCsrfToken;

// Global state
window.currentFinanciamientos = state.currentFinanciamientos;
window.currentBeneficiarios = state.currentBeneficiarios;
window.currentUsuarios = state.currentUsuarios;
window.currentRecuperacion = state.currentRecuperacion;
window.finPage = 1;
window.benPage = 1;
window.solPage = 1;
window.ME = state.ME;

// Page reset helpers — must update state.*Page (loaders read state, not window)
window.setFinPage = (p = 1) => { state.finPage = p; };
window.setBenPage = (p = 1) => { state.benPage = p; };
window.setSolPage = (p = 1) => { state.solPage = p; };

// Debounced search handlers
const searchFin = debounce(() => { state.finPage = 1; loadFin(); }, 400);
const searchBen = debounce(() => { state.benPage = 1; loadBen(); }, 400);
const searchRec = debounce(() => { loadRec(); }, 400);
const searchMot = debounce(() => { loadMot(); }, 400);
const searchSol = debounce(() => { state.solPage = 1; loadSolicitudes(); }, 400);

window.searchFin = searchFin;
window.searchBen = searchBen;
window.searchRec = searchRec;
window.searchMot = searchMot;
window.searchSol = searchSol;

// Load page-specific modules dynamically
let pageModules = {};

async function loadPageModule(pageName) {
  if (pageModules[pageName]) return pageModules[pageName];
  
  try {
    switch (pageName) {
      case 'financiamientos':
        pageModules[pageName] = await import('./pages/financiamientos.js');
        break;
      case 'recuperacion':
        pageModules[pageName] = await import('./pages/recuperacion.js');
        break;
      case 'motores':
        pageModules[pageName] = await import('./pages/motores.js');
        break;
      case 'beneficiarios':
        pageModules[pageName] = await import('./pages/beneficiarios.js');
        break;
      case 'solicitudes':
        pageModules[pageName] = await import('./pages/solicitudes.js');
        break;
      case 'usuarios':
        pageModules[pageName] = await import('./pages/usuarios.js');
        break;
      case 'logs':
        pageModules[pageName] = await import('./pages/logs.js');
        break;
      case 'dashboard':
        pageModules[pageName] = await import('./pages/dashboard.js');
        break;
      case 'resumen':
        pageModules[pageName] = await import('./pages/resumen.js');
        break;
    }
    return pageModules[pageName];
  } catch (e) {
    console.error(`Failed to load page module ${pageName}:`, e);
  }
}

// Main page loader that routes to the correct module
const loaders = {
  dashboard: () => loadPageModule('dashboard').then(m => m.loadDashboard?.()),
  financiamientos: () => loadPageModule('financiamientos').then(m => m.loadFin?.()),
  recuperacion: () => loadPageModule('recuperacion').then(m => m.loadRec?.()),
  motores: () => loadPageModule('motores').then(m => m.loadMot?.()),
  beneficiarios: () => loadPageModule('beneficiarios').then(m => m.loadBen?.()),
  resumen: () => loadPageModule('resumen').then(m => m.loadResumen?.()),
  solicitudes: () => loadPageModule('solicitudes').then(m => m.loadSolicitudes?.()),
  usuarios: () => loadPageModule('usuarios').then(m => m.loadUsers?.()),
  logs: () => loadPageModule('logs').then(m => m.loadLogs?.())
};

window.__loaders = loaders;

window.loadFin = () => loaders.financiamientos();
window.loadRec = () => loaders.recuperacion();
window.loadMot = () => loaders.motores();
window.loadBen = () => loaders.beneficiarios();
window.loadSolicitudes = () => loaders.solicitudes();
window.loadUsers = () => loaders.usuarios();
window.loadLogs = () => loaders.logs();
window.loadDashboard = () => loaders.dashboard();
window.loadResumen = () => loaders.resumen();

async function init() {
  // BLOCK 1: Authentication — redirect on failure
  let me;
  try {
    const r = await apiFetch('/fonpesca/api/me');
    if (!r.ok) { window.location.href = '/fonpesca/login'; return; }
    me = await r.json();
    setME(me);
    window.ME = me;
  } catch (e) {
    console.error('Auth failed:', e);
    window.location.href = '/fonpesca/login';
    return;
  }

  // BLOCK 2: UI setup (nav, permissions) — never redirects
  try {
    document.getElementById('sb-nombre').textContent = me.nombre;
    document.getElementById('sb-rol').textContent    = me.rol;

    if (me.permisos.includes('usuarios')) {
      document.getElementById('sep-admin').style.display   = 'block';
      document.getElementById('nav-usuarios').style.display = 'flex';
      document.getElementById('nav-logs').style.display     = 'flex';
    }
    if (me.rol === 'atencion_ciudadana') {
      document.querySelectorAll('.nav-item[data-page]').forEach(n => {
        if (n.dataset.page !== 'solicitudes') n.style.display = 'none';
      });
      document.querySelectorAll('.nav-group, .nav-sep').forEach(n => {
        n.style.display = 'none';
      });
    }
    if (!me.permisos.includes('fin_write')) {
      const b = document.getElementById('btn-nuevo-fin');
      if (b) b.style.display = 'none';
    }
    if (!me.permisos.includes('ben_write')) {
      const b = document.getElementById('btn-nuevo-ben');
      if (b) b.style.display = 'none';
    }
    if (me.permisos.includes('solicitudes_write')) {
      const b = document.getElementById('btn-nueva-solicitud');
      if (b) b.style.display = '';
    }
  } catch (e) {
    console.error('UI setup error:', e);
  }

  // BLOCK 3: Data loading — never redirects
  try {
    populateEstados();
    await loadAnios();
    if (me.rol === 'atencion_ciudadana') {
      showPage(document.querySelector('.nav-item[data-page="solicitudes"]'));
      await loaders.solicitudes();
    } else {
      await loadDashboard();
    }
    // Poblar filtros de clasificación/dominio (FASE 7)
    try {
      const finMod = await loadPageModule('financiamientos');
      await finMod.loadFinFiltros?.();
    } catch (fe) {
      console.error('Filtros load error:', fe);
    }
  } catch (e) {
    console.error('Dashboard load error:', e);
  }

  // BLOCK 4: Autocomplete init — never redirects
  try {
    await initAutocompleteBen();
  } catch (e) {
    console.error('Autocomplete init error:', e);
  }
}

// Helper functions needed globally
async function loadAnios() {
  const r = await apiFetch('/fonpesca/api/anios');
  let d = await r.json();
  
  const currentYear = new Date().getFullYear().toString();
  if (!d.includes(currentYear)) d.push(currentYear);
  
  d = d.filter(a => a && a.toString().toUpperCase() !== 'TOTAL');
  d.sort((a, b) => b - a);

  ['fin-anio', 'rec-anio', 'mot-anio', 'sol-anio'].forEach(id => {
    const sel = document.getElementById(id);
    if (!sel) return;
    const first = sel.options[0];
    sel.innerHTML = '';
    sel.appendChild(first);
    d.forEach(a => {
      const o = document.createElement('option');
      o.value = a; o.textContent = a;
      sel.appendChild(o);
    });
  });
}

// Make init available globally for backward compatibility
window.init = init;

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', init);

// Export for modules
export { init, loadAnios, loaders, searchFin, searchBen, searchRec, searchMot, searchSol };