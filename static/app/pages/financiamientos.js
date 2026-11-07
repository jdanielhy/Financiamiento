// financiamientos.js - Financiamientos page logic

import { apiFetch } from '../api.js';
import { escapeHTML, fmt, badge, badgeCuota, debounce, populateEstados } from '../utils.js';
import { renderPag, showEmptyState } from '../ui.js';
import { state, setFinPage, getFinPage } from '../state.js';
import { openModal, closeModal, showToast } from '../ui.js';
import { openFinModal } from '../globals.js';

export async function loadFin() {
  const q         = document.getElementById('fin-search').value;
  const estado    = document.getElementById('fin-estado').value;
  const municipio = document.getElementById('fin-municipio').value;
  const conppa    = document.getElementById('fin-conppa').value;
  const modalidad = document.getElementById('fin-modalidad').value;
  const anio      = document.getElementById('fin-anio').value;
  const tipoContrato = document.getElementById('fin-tipo-contrato').value;
  const origen       = document.getElementById('fin-origen').value;
  const tipoFin      = document.getElementById('fin-tipo-fin').value;
  const subTipo      = document.getElementById('fin-sub-tipo').value;
  const programa     = document.getElementById('fin-programa').value;
  const excMin       = document.getElementById('fin-exc-min').value;
  const page = state.finPage;
  const url = `/fonpesca/api/financiamientos?q=${encodeURIComponent(q)}&estado=${estado}` +
              `&municipio=${encodeURIComponent(municipio)}&conppa=${encodeURIComponent(conppa)}` +
              `&modalidad=${modalidad}&anio=${anio}` +
              `&tipo_contrato=${encodeURIComponent(tipoContrato)}&origen=${encodeURIComponent(origen)}` +
              `&tipo_financiamiento=${encodeURIComponent(tipoFin)}&sub_tipo_financiamiento=${encodeURIComponent(subTipo)}` +
              `&programa=${encodeURIComponent(programa)}&excepcion_ministerial=${excMin}` +
              `&page=${page}&per_page=50`;
  const r = await apiFetch(url);
  const d = await r.json();
  state.currentFinanciamientos = d.data || [];
  const tbody = document.getElementById('fin-tbody');
  if (!state.currentFinanciamientos.length) {
    showEmptyState('fin-tbody', '📭', 'Sin resultados');
    return;
  }
  tbody.innerHTML = state.currentFinanciamientos.map(f => `
    <tr data-id="${f.id}" onclick="showDetail(${f.id})">
      <td class="mono" style="font-size:11px">${escapeHTML(f.numero_contrato)||'—'}</td>
      <td><strong>${escapeHTML(f.nombre_beneficiario)||'—'}</strong><br>
          <span style="font-size:11px;color:var(--text2)">${escapeHTML(f.cedula_beneficiario)||''}</span></td>
      <td style="font-size:12px">${escapeHTML(f.estado)||'—'}</td>
      <td style="font-size:12px">${escapeHTML(f.municipio)||'—'}</td>
      <td style="font-size:11px">${escapeHTML(f.conppa)||'—'}</td>
      <td>${badge(f.modalidad)}${f.es_excepcion_ministerial ? '<span style="display:inline-block;margin-left:4px;padding:2px 6px;border-radius:6px;background:rgba(255,193,7,.15);color:#ffc107;font-size:10px;font-weight:600">EXC. MIN.</span>' : ''}</td>
      <td class="mono highlight">$${fmt(f.monto_total_usd)}</td>
      <td style="font-size:11px;color:var(--accent)">${escapeHTML(f.serial_insumo)||'—'}</td>
      <td>${escapeHTML(f.anio)||'—'}</td>
    </tr>`).join('');
  document.getElementById('fin-info').textContent = `${d.total.toLocaleString()} contratos`;
  renderPag('fin-pag', page, Math.ceil(d.total / 50), p => { state.finPage = p; loadFin(); });
}

export async function loadFinFiltros() {
  /* Pobla los selects de clasificación/dominio (FASE 7) desde valores distintos reales. */
  try {
    const r = await apiFetch('/fonpesca/api/financiamientos/filtros');
    const d = await r.json();
    const fill = (id, values, label) => {
      const sel = document.getElementById(id);
      if (!sel) return;
      sel.innerHTML = `<option value="">${label}</option>` +
        values.map(v => `<option value="${escapeHTML(v)}">${escapeHTML(v)}</option>`).join('');
    };
    fill('fin-tipo-contrato', d.tipos_contrato || [], 'Tipo Contrato');
    fill('fin-origen',        d.origenes || [], 'Origen');
    fill('fin-tipo-fin',      d.tipos_financiamiento || [], 'Tipo Financiamiento');
    fill('fin-sub-tipo',      d.sub_tipos_financiamiento || [], 'Sub Tipo');
    fill('fin-programa',      d.programas || [], 'Programa');
    // Recuperación y Motores comparten origen/programa
    fill('rec-origen',   d.origenes || [], 'Origen');
    fill('rec-programa', d.programas || [], 'Programa');
    fill('mot-origen',   d.origenes || [], 'Origen');
    fill('mot-programa', d.programas || [], 'Programa');
  } catch (e) {
    console.error('[FILTROS] Error cargando valores:', e);
  }
}

export async function showDetail(id) {
  openModal('modal-detail');
  const body = document.getElementById('detail-body');
  body.innerHTML = '<div class="loading">Cargando...</div>';
  const r = await apiFetch('/fonpesca/api/financiamientos/' + id);
  const d = await r.json();
  const f = d.financiamiento;
  f.integrantes = d.integrantes;
  document.getElementById('detail-title').textContent = f.numero_contrato || 'Detalle';
  document.getElementById('detail-edit-btn').onclick = () => {
    if (!state.ME.permisos?.includes('fin_write')) { showToast('Sin permisos para editar', 'error'); return; }
    closeModal('modal-detail'); openFinModal(f);
  };
  const pagosByCuota = {};
  d.pagos.forEach(p => {
    if (!pagosByCuota[p.cuota_id]) pagosByCuota[p.cuota_id] = [];
    pagosByCuota[p.cuota_id].push(p);
  });
  const cuotasHtml = d.cuotas.map(c => {
    const hist = pagosByCuota[c.id] || [];
    const pct  = c.monto_cuota > 0 ? Math.min(100, Math.round(c.total_abonado / c.monto_cuota * 100)) : 0;
    return `
    <div class="cuota-item">
      <div class="cuota-header">
        <span style="font-weight:700">Cuota #${c.numero_cuota}</span>
        <div style="display:flex;gap:8px;align-items:center">
          ${badgeCuota(c.estado_cuota)}
          ${state.ME.permisos?.includes('abonos_write') && c.estado_cuota !== 'Pagada'
            ? `<button class="btn btn-sm btn-green"
                 onclick="openAbono(${c.id},'${escapeHTML(f.numero_contrato||'')}','${escapeHTML(f.nombre_beneficiario||'')}',${c.numero_cuota},${c.monto_cuota||0},${c.saldo_pendiente||0},${f.tasa_bcv||0})">
                + Abonar</button>`
            : ''}
        </div>
      </div>
      <div class="cuota-stats">
        <div class="cuota-stat"><div class="lbl">Monto</div><div class="val">$${fmt(c.monto_cuota)}</div></div>
        <div class="cuota-stat"><div class="lbl">Abonado</div><div class="val" style="color:var(--green)">$${fmt(c.total_abonado)}</div></div>
        <div class="cuota-stat"><div class="lbl">Saldo</div><div class="val" style="color:${c.saldo_pendiente>0?'var(--red)':'var(--green)'}">$${fmt(c.saldo_pendiente)}</div></div>
      </div>
      <div style="background:rgba(255,255,255,.06);border-radius:4px;height:6px;margin-bottom:8px">
        <div style="background:${pct>=100?'var(--green)':'var(--accent)'};height:6px;border-radius:4px;width:${pct}%;transition:width .5s"></div>
      </div>
      ${hist.length ? `
        <table class="hist-table">
          <thead><tr><th>Fecha</th><th>Monto Bs</th><th>Tasa BCV</th><th>Equiv. USD</th><th>Método</th><th>Referencia</th><th>Registrado por</th><th></th></tr></thead>
          <tbody>${hist.map(p => `
            <tr>
              <td>${escapeHTML(p.fecha_pago)}</td>
              <td class="mono" style="color:var(--gold)">${fmt(p.monto_bs_abonado)} Bs</td>
              <td class="mono">${fmt(p.tasa_bcv_dia)}</td>
              <td class="mono" style="color:var(--green)">$${fmt(p.monto_usd_abonado)}</td>
              <td>${escapeHTML(p.metodo_pago)||'—'}</td>
              <td style="font-size:11px;color:var(--accent2)">${escapeHTML(p.numero_referencia)||'—'}</td>
              <td style="font-size:11px">${escapeHTML(p.registrado_nombre)||'—'}</td>
              <td>${state.ME.permisos?.includes('abonos_write')
                ? `<button class="btn btn-sm btn-red" onclick="delAbono(${p.id},${id})">✕</button>` : ''}</td>
            </tr>`).join('')}
          </tbody>
        </table>` : '<div style="font-size:11px;color:var(--text2);padding:4px 0">Sin abonos registrados</div>'}
    </div>`;
  }).join('');

  let integrantesHtml = '';
  if ((f.tipo_contrato === 'COLECTIVO' || f.tipo_contrato === 'GRUPO SOLIDARIO') && d.integrantes && d.integrantes.length > 0) {
    integrantesHtml = `
      <div class="sec-title" style="margin-top:18px">Integrantes del Grupo / Colectivo</div>
      <table class="hist-table" style="margin-top:8px;">
        <thead>
          <tr>
            <th>Nombre</th>
            <th>Cédula</th>
            <th>Teléfono</th>
            <th>Sexo</th>
            <th style="text-align:right">Monto Individual</th>
            <th>Observaciones</th>
          </tr>
        </thead>
        <tbody>
          ${d.integrantes.map(i => `
            <tr>
              <td><strong>${escapeHTML(i.nombre)}</strong></td>
              <td class="mono" style="font-size:11px">${escapeHTML(i.cedula)}</td>
              <td style="font-size:12px">${escapeHTML(i.telefono)||'—'}</td>
              <td>${i.sexo ? `<span class="badge ${i.sexo==='Femenino'?'badge-red':'badge-blue'}">${escapeHTML(i.sexo)}</span>` : '—'}</td>
              <td class="mono font-semibold" style="text-align:right;color:var(--gold)">$${fmt(i.monto_individual)}</td>
              <td style="font-size:12px;color:var(--text2)">${escapeHTML(i.observaciones)||'—'}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  }

  body.innerHTML = `
    <div class="form-grid cols3">
      <div><div class="stat-label">Contrato</div><div style="margin-top:4px;font-family:monospace;font-size:12px">${escapeHTML(f.numero_contrato)||'—'}</div></div>
      <div><div class="stat-label">Fecha</div><div style="margin-top:4px">${escapeHTML(f.fecha_contrato)||'—'}</div></div>
      <div><div class="stat-label">Año</div><div style="margin-top:4px">${escapeHTML(f.anio)||'—'}</div></div>
      <div><div class="stat-label">Beneficiario</div><div style="margin-top:4px;font-weight:600">${escapeHTML(f.nombre_beneficiario)||'—'}</div></div>
      <div><div class="stat-label">Cédula</div><div style="margin-top:4px">${escapeHTML(f.cedula_beneficiario)||'—'}</div></div>
      <div><div class="stat-label">Modalidad</div><div style="margin-top:4px">${badge(f.modalidad)}</div></div>
      <div><div class="stat-label">Estado</div><div style="margin-top:4px">${escapeHTML(f.estado)||'—'}</div></div>
      <div><div class="stat-label">Municipio</div><div style="margin-top:4px">${escapeHTML(f.municipio)||'—'}</div></div>
      <div><div class="stat-label">CONPPA</div><div style="margin-top:4px;font-size:12px">${escapeHTML(f.conppa)||'—'}</div></div>
      <div><div class="stat-label">Serial Insumo</div><div style="margin-top:4px;color:var(--accent);font-family:monospace">${escapeHTML(f.serial_insumo)||'—'}</div></div>
      <div><div class="stat-label">Programa</div><div style="margin-top:4px;font-size:12px">${escapeHTML(f.programa)||'—'}</div></div>
      <div><div class="stat-label">Tipo</div><div style="margin-top:4px;font-size:12px">${escapeHTML(f.artes_de_pesca)||'—'}</div></div>
      <div><div class="stat-label">Origen</div><div style="margin-top:4px;font-size:12px">${escapeHTML(f.origen)||'—'}</div></div>
      <div><div class="stat-label">Excepción Ministerial</div><div style="margin-top:4px">${f.es_excepcion_ministerial ? '<span style="padding:2px 8px;border-radius:6px;background:rgba(255,193,7,.15);color:#ffc107;font-size:11px;font-weight:600">SÍ — ESPECIAL</span>' : '<span style="font-size:12px;color:var(--text2)">No</span>'}</div></div>
    </div>
    <div class="sec-title" style="margin-top:18px">Montos</div>
    <div class="form-grid cols3">
      <div><div class="stat-label">Capital</div><div style="margin-top:4px" class="mono">$${fmt(f.monto_capital_usd)}</div></div>
      <div><div class="stat-label">Intereses</div><div style="margin-top:4px" class="mono">${fmt(f.monto_intereses_usd)}%</div></div>
      <div><div class="stat-label">Monto Total</div><div style="margin-top:4px;color:var(--gold);font-size:20px;font-weight:700" class="mono">$${fmt(f.monto_total_usd)}</div></div>
      <div><div class="stat-label">Cuotas</div><div style="margin-top:4px;font-weight:700">${f.total_cuotas||'—'} × $${fmt(f.valor_cuota_usd)}</div></div>
      <div><div class="stat-label">Total Abonado</div><div style="margin-top:4px;color:var(--green);font-size:20px;font-weight:700" class="mono">$${fmt(d.cuotas.reduce((sum, c) => sum + (Number(c.total_abonado) || 0), 0))}</div></div>
    </div>
    ${f.descripcion_insumo ? `<div class="sec-title" style="margin-top:18px">Insumos</div><p style="font-size:12px;color:var(--text2);line-height:1.6">${escapeHTML(f.descripcion_insumo)}</p>` : ''}
    ${integrantesHtml}
    ${f.observaciones ? `<div style="margin-top:10px;padding:10px;background:var(--card);border-radius:8px;font-size:12px;color:var(--text2)">📝 ${escapeHTML(f.observaciones)}</div>` : ''}
    <div class="sec-title" style="margin-top:18px">Cuotas y Abonos</div>
    ${d.cuotas.length ? cuotasHtml : '<p style="color:var(--text2);font-size:13px">Sin cuotas registradas</p>'}
  `;
}

// Make globally available
window.loadFin = loadFin;
window.showDetail = showDetail;
window.loadFinFiltros = loadFinFiltros;

// FASE 9: mail-merge con los filtros actuales de la página.
export async function generarMailmergeFin() {
  const q         = document.getElementById('fin-search').value;
  const estado    = document.getElementById('fin-estado').value;
  const programa  = document.getElementById('fin-programa').value;
  const origen    = document.getElementById('fin-origen').value;
  const excMin    = document.getElementById('fin-exc-min').value;
  const body = { limite: 500 };
  if (q) body.q = q;
  if (estado) body.estado = estado;
  if (programa) body.programa = programa;
  if (origen) body.origen = origen;
  if (excMin) body.excepcion_ministerial = excMin;

  if (!confirm('¿Generar finiquitos (mail-merge) con los filtros actuales? Máx. 500 contratos.')) return;
  try {
    const r = await apiFetch('/fonpesca/api/reporte/mailmerge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      const d = await r.json().catch(() => ({}));
      showToast(d.error || 'Error al generar mail-merge', 'error');
      return;
    }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'MAIL_MERGE_FONPESCA.docx';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast('Mail-merge generado', 'success');
  } catch (e) {
    console.error('[MAILMERGE FIN] Error:', e);
    showToast('Error de red al generar mail-merge', 'error');
  }
}
window.generarMailmergeFin = generarMailmergeFin;