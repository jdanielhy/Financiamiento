// globals.js - Global functions called from inline onclick handlers

import { apiFetch } from './api.js';
import { escapeHTML, fmt, badgeCuota, getMesNombre, ESTADOS } from './utils.js';
import { openModal, closeModal, showToast } from './ui.js';
import { state } from './state.js';
import { renderReporteChart, setReporteData } from './chart.js';

// ═══════════════════ DETALLE RECUPERACIÓN ═══════════════════

export async function showRecDetalle(financiamientoId, cuotaId) {
  openModal('modal-rec-detalle');
  const body = document.getElementById('rec-detail-body');
  body.innerHTML = '<div class="loading">Cargando...</div>';
  try {
    const r = await apiFetch('/fonpesca/api/financiamientos/' + financiamientoId);
    const d = await r.json();
    const f = d.financiamiento;

    // Extract pagos from each cuota (d.pagos is always [])
    const pagosByCuota = {};
    for (const c of d.cuotas) {
      if (c.pagos && c.pagos.length) {
        pagosByCuota[c.id] = c.pagos;
      }
    }

    // Totals
    const totalAbonado = d.cuotas.reduce((s, c) => s + (c.total_abonado || 0), 0);
    const totalRestante = d.cuotas.reduce((s, c) => s + (c.saldo_pendiente || 0), 0);
    const todasPagadas = d.cuotas.length > 0 && d.cuotas.every(c => c.estado_cuota === 'Pagada');

    const cuotasHtml = d.cuotas.map(c => {
      const hist = pagosByCuota[c.id] || [];
      const pct = c.monto_cuota > 0 ? Math.min(100, Math.round(c.total_abonado / c.monto_cuota * 100)) : 0;
      const isActive = cuotaId && c.id === cuotaId;
      return `
      <div class="cuota-item" style="${isActive ? 'border:1px solid var(--accent);' : ''}">
        <div class="cuota-header">
          <span style="font-weight:700">Cuota #${c.numero_cuota}</span>
          <div style="display:flex;gap:8px;align-items:center">
            ${badgeCuota(c.estado_cuota)}
            ${state.ME.permisos?.includes('abonos_write') && c.estado_cuota !== 'Pagada'
              ? `<button class="btn btn-sm btn-green"
                   onclick="openAbono(${c.id},'${escapeHTML(f.numero_contrato||'')}','${escapeHTML(f.nombre_beneficiario||'')}',${c.numero_cuota},${c.monto_cuota||0},${c.saldo_pendiente||0},${f.tasa_bcv||0})">
                  + Abonar</button>` : ''}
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
            <thead><tr><th>Fecha</th><th>Monto Bs</th><th>Tasa</th><th>USD</th><th>Método</th><th>Ref</th><th></th></tr></thead>
            <tbody>${hist.map(p => `
              <tr>
                <td>${escapeHTML(p.fecha_pago)}</td>
                <td class="mono" style="color:var(--gold)">${fmt(p.monto_bs_abonado)} Bs</td>
                <td class="mono">${fmt(p.tasa_bcv_dia)}</td>
                <td class="mono" style="color:var(--green)">$${fmt(p.monto_usd_abonado, 4)}</td>
                <td>${escapeHTML(p.metodo_pago)||'—'}</td>
                <td style="font-size:11px;color:var(--accent2)">${escapeHTML(p.numero_referencia)||'—'}</td>
                <td>${state.ME.permisos?.includes('abonos_write')
                  ? `<button class="btn btn-sm btn-red" onclick="event.stopPropagation();delAbono(${p.id},${financiamientoId})">✕</button>` : ''}</td>
              </tr>`).join('')}
            </tbody>
          </table>` : ''}
      </div>`;
    }).join('');

    body.innerHTML = `
      <div style="background:rgba(255,255,255,.04);border-radius:8px;padding:14px;margin-bottom:14px">
        <div class="form-grid cols3" style="margin-bottom:10px">
          <div><div class="stat-label">Beneficiario</div><div style="margin-top:4px;font-weight:600">${escapeHTML(f.nombre_beneficiario)||'—'}</div></div>
          <div><div class="stat-label">Cédula</div><div style="margin-top:4px">${escapeHTML(f.cedula_beneficiario)||'—'}</div></div>
          <div><div class="stat-label">Modalidad</div><div style="margin-top:4px"><span class="badge badge-blue">${escapeHTML(f.modalidad)||'—'}</span></div></div>
        </div>
        <div class="form-grid cols3" style="margin-bottom:10px">
          <div><div class="stat-label">Estado</div><div style="margin-top:4px">${escapeHTML(f.estado)||'—'}</div></div>
          <div><div class="stat-label">Municipio</div><div style="margin-top:4px">${escapeHTML(f.municipio)||'—'}</div></div>
          <div><div class="stat-label">CONPPA</div><div style="margin-top:4px;font-size:12px">${escapeHTML(f.conppa)||'—'}</div></div>
        </div>
        <div class="sec-title" style="margin-top:16px">Montos</div>
        <div class="form-grid cols3">
          <div><div class="stat-label">Capital</div><div style="margin-top:4px" class="mono">$${fmt(f.monto_capital_usd)}</div></div>
          <div><div class="stat-label">Intereses</div><div style="margin-top:4px" class="mono">$${fmt(f.monto_intereses_usd)}</div></div>
          <div><div class="stat-label">Monto Total</div><div style="margin-top:4px;color:var(--gold);font-size:20px;font-weight:700" class="mono">$${fmt(f.monto_total_usd)}</div></div>
          <div><div class="stat-label">Cuotas</div><div style="margin-top:4px;font-weight:700">${f.total_cuotas||0} × $${fmt(f.valor_cuota_usd)}</div></div>
          <div><div class="stat-label">Total Abonado</div><div style="margin-top:4px;color:var(--green);font-size:20px;font-weight:700" class="mono">$${fmt(totalAbonado)}</div></div>
          <div><div class="stat-label">Total Restante</div><div style="margin-top:4px;font-size:20px;font-weight:700;color:${totalRestante>0?'var(--red)':'var(--green)'}" class="mono">$${fmt(totalRestante)}</div></div>
        </div>
        ${f.descripcion_insumo ? `<div class="sec-title" style="margin-top:16px">Insumos</div><p style="font-size:12px;color:var(--text2);line-height:1.6">${escapeHTML(f.descripcion_insumo)}</p>` : ''}
      </div>
      <div class="sec-title" style="margin:0 0 10px 0">Cuotas</div>
      ${d.cuotas.length ? cuotasHtml : '<p style="color:var(--text2);font-size:13px">Sin cuotas registradas</p>'}
      ${todasPagadas
        ? `<div style="margin-top:20px;padding:16px;background:rgba(45,198,83,0.1);border:1px solid var(--green);border-radius:10px;text-align:center">
            <h4 style="color:var(--green);margin-bottom:8px">¡Contrato Totalmente Pagado!</h4>
            <p style="font-size:12px;color:var(--text2);margin-bottom:12px">El beneficiario ha cumplido con todas sus obligaciones financieras.</p>
            <a class="btn btn-green" href="/fonpesca/api/financiamientos/${financiamientoId}/finiquito" target="_blank" style="text-decoration:none">📄 Generar Finiquito de Solvencia</a>
          </div>`
        : ''}
    `;
  } catch (e) {
    body.innerHTML = '<p style="color:var(--red)">Error al cargar detalle</p>';
    console.error('showRecDetalle:', e);
  }
}

// ═══════════════════ MODAL ABONO ═══════════════════

export function openAbono(cuotaId, contrato, nombre, numCuota, monto, saldo, tasaBcv) {
  document.getElementById('ab-cuota-id').value = cuotaId;
  document.getElementById('ab-cuota-info').innerHTML =
    `<strong>${escapeHTML(contrato)}</strong> — ${escapeHTML(nombre)}<br>Cuota #${numCuota} | Monto: $${fmt(monto)} | Saldo: $${fmt(saldo)}`;
  document.getElementById('ab-fecha').value = new Date().toISOString().split('T')[0];
  document.getElementById('ab-monto-bs').value = '';
  document.getElementById('ab-tasa').value = (tasaBcv > 0) ? tasaBcv : '';
  document.getElementById('ab-usd').value = '';
  document.getElementById('ab-referencia').value = '';
  document.getElementById('ab-obs').value = '';
  onMetodoPagoChange();
  openModal('modal-abono');
}

export function onMetodoPagoChange() {
  const metodo = document.getElementById('ab-metodo').value;
  const isEfectivo = metodo.startsWith('EFECTIVO');
  document.getElementById('ab-row-tasa').style.display = isEfectivo ? 'none' : '';
  document.getElementById('ab-row-usd').style.display = isEfectivo ? 'none' : '';
  document.getElementById('ab-row-ref').style.display = isEfectivo ? 'none' : '';
}

export function calcAbono(field) {
  const bs = parseFloat(document.getElementById('ab-monto-bs').value) || 0;
  const tasa = parseFloat(document.getElementById('ab-tasa').value) || 0;
  const usd = parseFloat(document.getElementById('ab-usd').value) || 0;
  if (field === 'bs' && tasa > 0) {
    document.getElementById('ab-usd').value = (bs / tasa).toFixed(2);
  } else if (field === 'usd' && tasa > 0) {
    document.getElementById('ab-monto-bs').value = (usd * tasa).toFixed(2);
  } else if (field === 'tasa' && tasa > 0) {
    if (bs > 0) {
      document.getElementById('ab-usd').value = (bs / tasa).toFixed(2);
    } else if (usd > 0) {
      document.getElementById('ab-monto-bs').value = (usd * tasa).toFixed(2);
    }
  }
}

export async function saveAbono() {
  console.log('[ABONO] saveAbono called');
  const cuotaId = parseInt(document.getElementById('ab-cuota-id').value);
  const fecha = document.getElementById('ab-fecha').value;
  const metodo = document.getElementById('ab-metodo').value;
  const montoBs = parseFloat(document.getElementById('ab-monto-bs').value) || 0;
  const tasa = parseFloat(document.getElementById('ab-tasa').value) || 0;
  const referencia = document.getElementById('ab-referencia').value;
  const obs = document.getElementById('ab-obs').value;
  const isEfectivo = metodo.startsWith('EFECTIVO');
  console.log('[ABONO] cuotaId:', cuotaId, 'montoBs:', montoBs, 'tasa:', tasa, 'metodo:', metodo, 'isEfectivo:', isEfectivo);

  if (!cuotaId || montoBs <= 0) { console.warn('[ABONO] Validation failed: cuotaId or montoBs invalid'); showToast('Complete el monto', 'error'); return; }
  if (!isEfectivo && tasa <= 0) { console.warn('[ABONO] Validation failed: tasa invalid for non-efectivo'); showToast('Ingrese la tasa BCV', 'error'); return; }

  try {
    const payload = {
      cuota_id: cuotaId,
      fecha_pago: fecha,
      metodo_pago: metodo,
      monto_bs_abonado: montoBs,
      tasa_bcv_dia: isEfectivo ? 1 : tasa,
      numero_referencia: referencia,
      observaciones: obs
    };
    console.log('[ABONO] Sending POST /fonpesca/api/abonos with payload:', payload);
    const r = await apiFetch('/fonpesca/api/abonos', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    console.log('[ABONO] Response status:', r.status, 'ok:', r.ok);
    const text = await r.text();
    console.log('[ABONO] Response body:', text);
    let d;
    try { d = JSON.parse(text); } catch(e) { console.error('[ABONO] Failed to parse response as JSON:', text); showToast('Error inesperado del servidor', 'error'); return; }
    if (!r.ok) { showToast(d.error || 'Error al registrar abono', 'error'); return; }
    showToast('Abono registrado: $' + (d.monto_usd || 0).toFixed(2), 'success');
    closeModal('modal-abono');
    // Reload current page data
    if (typeof window.loadFin === 'function') window.loadFin();
    if (typeof window.loadRec === 'function') window.loadRec();
    if (typeof window.loadMot === 'function') window.loadMot();
  } catch (e) {
    console.error('[ABONO] Exception:', e);
    showToast('Error de conexión: ' + e.message, 'error');
  }
}

export async function delAbono(abonoId, financiamientoId) {
  if (!confirm('¿Eliminar este abono?')) return;
  try {
    const r = await apiFetch('/fonpesca/api/abonos/' + abonoId, { method: 'DELETE' });
    const d = await r.json();
    if (!r.ok) { showToast(d.error || 'Error al eliminar', 'error'); return; }
    showToast('Abono eliminado', 'success');
    if (financiamientoId) {
      // Refresh the detail modal
      showRecDetalle(financiamientoId);
    }
    if (typeof window.loadFin === 'function') window.loadFin();
    if (typeof window.loadRec === 'function') window.loadRec();
    if (typeof window.loadMot === 'function') window.loadMot();
  } catch (e) {
    showToast('Error de conexión', 'error');
    console.error('delAbono:', e);
  }
}

// ═══════════════════ MODAL FINANCIAMIENTO ═══════════════════

export function openFinModal(f) {
  const isEdit = f && f.id;
  document.getElementById('mfin-title').textContent = isEdit ? 'Editar Financiamiento' : 'Nuevo Financiamiento';
  document.getElementById('fin-id').value = isEdit ? f.id : '';
  document.getElementById('f-fecha').value = isEdit ? (f.fecha_contrato || '') : '';
  document.getElementById('f-numero').value = isEdit ? (f.numero_contrato || '') : '';
  document.getElementById('f-tipo-contrato').value = isEdit ? (f.tipo_contrato || 'INDIVIDUAL') : 'INDIVIDUAL';
  document.getElementById('f-modalidad').value = isEdit ? (f.modalidad || 'REEMBOLSABLE') : 'REEMBOLSABLE';
  document.getElementById('f-origen').value = isEdit ? (f.origen || 'ORDINARIO') : 'ORDINARIO';
  document.getElementById('f-estado').value = isEdit ? (f.estado || '') : '';
  document.getElementById('f-municipio').value = isEdit ? (f.municipio || '') : '';
  document.getElementById('f-parroquia').value = isEdit ? (f.parroquia || '') : '';
  document.getElementById('f-conppa').value = isEdit ? (f.conppa || '') : '';
  document.getElementById('f-comunidad').value = isEdit ? (f.comunidad_pesquera || '') : '';
  document.getElementById('f-nombre-ben').value = isEdit ? (f.nombre_beneficiario || '') : '';
  document.getElementById('f-cedula-ben').value = isEdit ? (f.cedula_beneficiario || '') : '';
  document.getElementById('f-tipo-fin').value = isEdit ? (f.tipo_financiamiento || 'PESCA FLUVIAL Y MARITIMA') : 'PESCA FLUVIAL Y MARITIMA';
  document.getElementById('f-subtipo').value = isEdit ? (f.sub_tipo || 'PESCA ARTESANAL PEQUEÑA ESCALA') : 'PESCA ARTESANAL PEQUEÑA ESCALA';
  document.getElementById('f-programa').value = isEdit ? (f.programa || 'PESCA SUSTENTABLE') : 'PESCA SUSTENTABLE';
  document.getElementById('f-descripcion').value = isEdit ? (f.descripcion_insumo || '') : '';
  document.getElementById('f-cantidad').value = isEdit ? (f.cantidad || '') : '';
  document.getElementById('f-serial').value = isEdit ? (f.serial_insumo || '') : '';
  document.getElementById('f-tasa').value = isEdit ? (f.tasa_bcv || '') : '';
  document.getElementById('f-fecha-tasa').value = isEdit ? (f.fecha_tasa_bcv || '') : '';
  document.getElementById('f-costo').value = isEdit ? (f.costo_insumos_usd || '') : '';
  document.getElementById('f-gastos').value = isEdit ? (f.gastos_admin_usd || '') : '';
  document.getElementById('f-capital').value = isEdit ? (f.monto_capital_usd || '') : '';
  document.getElementById('f-intereses').value = isEdit ? (f.monto_intereses_usd || '') : '';
  document.getElementById('f-total').value = isEdit ? (f.monto_total_usd || '') : '';
  document.getElementById('f-total-cuotas').value = isEdit ? (f.total_cuotas || '') : '';
  document.getElementById('f-valor-cuota').value = isEdit ? (f.valor_cuota_usd || '') : '';
  document.getElementById('f-obs').value = isEdit ? (f.observaciones || '') : '';
  toggleTipoContrato();
  toggleSubtipoOtro();
  openModal('modal-fin');
}

export function toggleTipoContrato() {
  const tipo = document.getElementById('f-tipo-contrato').value;
  document.getElementById('f-seccion-integrantes').style.display =
    (tipo === 'COLECTIVO' || tipo === 'GRUPO SOLIDARIO') ? '' : 'none';
}

export function toggleSubtipoOtro() {
  const val = document.getElementById('f-subtipo').value;
  document.getElementById('f-subtipo-otro').style.display =
    val === 'OTRO (ESPECIFICAR)' ? '' : 'none';
}

export function agregarIntegranteFila() {
  const container = document.getElementById('f-integrantes-lista');
  const idx = container.children.length;
  const row = document.createElement('div');
  row.className = 'form-grid cols3';
  row.style.gap = '8px';
  row.style.alignItems = 'end';
  row.innerHTML = `
    <div class="form-group"><label>Nombre</label><input type="text" class="int-nombre" data-idx="${idx}"></div>
    <div class="form-group"><label>Cédula</label><input type="text" class="int-cedula" data-idx="${idx}"></div>
    <div class="form-group"><label>Teléfono</label><input type="text" class="int-telefono" data-idx="${idx}"></div>
    <div class="form-group"><label>Sexo</label><select class="int-sexo" data-idx="${idx}"><option value="">—</option><option>Masculino</option><option>Femenino</option></select></div>
    <div class="form-group"><label>Monto Individual ($)</label><input type="number" class="int-monto" data-idx="${idx}" step="0.01" min="0"></div>
    <div class="form-group"><label>Obs</label><input type="text" class="int-obs" data-idx="${idx}"></div>
    <div class="form-group"><button type="button" class="btn btn-sm btn-red" onclick="this.closest('.form-grid').remove()">✕</button></div>
  `;
  container.appendChild(row);
}

export async function saveFin() {
  const id = document.getElementById('fin-id').value;
  const isEdit = !!id;

  // Collect artes checkboxes
  const artes = [];
  document.querySelectorAll('input[name="f-artes-cb"]:checked').forEach(cb => artes.push(cb.value));

  // Collect integrantes
  const integrantes = [];
  document.querySelectorAll('#f-integrantes-lista .form-grid').forEach(row => {
    const nombre = row.querySelector('.int-nombre')?.value;
    if (nombre) {
      integrantes.push({
        nombre,
        cedula: row.querySelector('.int-cedula')?.value || '',
        telefono: row.querySelector('.int-telefono')?.value || '',
        sexo: row.querySelector('.int-sexo')?.value || '',
        monto_individual: parseFloat(row.querySelector('.int-monto')?.value) || 0,
        observaciones: row.querySelector('.int-obs')?.value || ''
      });
    }
  });

  const payload = {
    fecha_contrato: document.getElementById('f-fecha').value,
    numero_contrato: document.getElementById('f-numero').value,
    tipo_contrato: document.getElementById('f-tipo-contrato').value,
    modalidad: document.getElementById('f-modalidad').value,
    origen: document.getElementById('f-origen').value,
    estado: document.getElementById('f-estado').value,
    municipio: document.getElementById('f-municipio').value,
    parroquia: document.getElementById('f-parroquia').value,
    conppa: document.getElementById('f-conppa').value,
    comunidad_pesquera: document.getElementById('f-comunidad').value,
    nombre_beneficiario: document.getElementById('f-nombre-ben').value,
    cedula_beneficiario: document.getElementById('f-cedula-ben').value,
    tipo_financiamiento: document.getElementById('f-tipo-fin').value,
    sub_tipo: document.getElementById('f-subtipo').value,
    sub_tipo_otro: document.getElementById('f-subtipo-otro').value,
    artes_de_pesca: artes.join(', '),
    programa: document.getElementById('f-programa').value,
    descripcion_insumo: document.getElementById('f-descripcion').value,
    cantidad: parseInt(document.getElementById('f-cantidad').value) || 0,
    serial_insumo: document.getElementById('f-serial').value,
    tasa_bcv: parseFloat(document.getElementById('f-tasa').value) || 0,
    fecha_tasa_bcv: document.getElementById('f-fecha-tasa').value,
    costo_insumos_usd: parseFloat(document.getElementById('f-costo').value) || 0,
    gastos_admin_usd: parseFloat(document.getElementById('f-gastos').value) || 0,
    monto_capital_usd: parseFloat(document.getElementById('f-capital').value) || 0,
    monto_intereses_usd: parseFloat(document.getElementById('f-intereses').value) || 0,
    monto_total_usd: parseFloat(document.getElementById('f-total').value) || 0,
    total_cuotas: parseInt(document.getElementById('f-total-cuotas').value) || 0,
    valor_cuota_usd: parseFloat(document.getElementById('f-valor-cuota').value) || 0,
    observaciones: document.getElementById('f-obs').value,
    integrantes
  };

  if (!payload.numero_contrato) { showToast('Ingrese el número de contrato', 'error'); return; }
  if (!payload.nombre_beneficiario) { showToast('Ingrese el beneficiario', 'error'); return; }

  try {
    const url = isEdit ? '/fonpesca/api/financiamientos/' + id : '/fonpesca/api/financiamientos';
    const r = await apiFetch(url, {
      method: isEdit ? 'PUT' : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const d = await r.json();
    if (!r.ok) { showToast(d.error || 'Error al guardar', 'error'); return; }
    showToast(isEdit ? 'Financiamiento actualizado' : 'Financiamiento creado', 'success');
    closeModal('modal-fin');
    if (typeof window.loadFin === 'function') window.loadFin();
  } catch (e) {
    showToast('Error de conexión', 'error');
    console.error('saveFin:', e);
  }
}

export function calcMontos() {
  const costo = parseFloat(document.getElementById('f-costo').value) || 0;
  if (costo) {
    document.getElementById('f-gastos').value = (costo * 0.07).toFixed(2);
  }
  const gastos = parseFloat(document.getElementById('f-gastos').value) || 0;
  document.getElementById('f-capital').value = (costo + gastos).toFixed(2);
  const cap = parseFloat(document.getElementById('f-capital').value) || 0;
  const pct = parseFloat(document.getElementById('f-intereses').value) || 0;
  const total = cap + (cap * pct / 100);
  document.getElementById('f-total').value = total.toFixed(2);
  calcCuota();
}

export function calcCuota() {
  const total = parseFloat(document.getElementById('f-total').value) || 0;
  const cuotas = parseInt(document.getElementById('f-total-cuotas').value) || 0;
  document.getElementById('f-valor-cuota').value = cuotas > 0 ? (total / cuotas).toFixed(2) : '';
}

// ═══════════════════ MODAL TOTAL RECAUDADO ═══════════════════

export async function showModalTotalRec() {
  const now = new Date();
  const mesSel  = document.getElementById('tot-mes');
  const anioSel = document.getElementById('tot-anio');
  if (mesSel) mesSel.value = String(now.getMonth() + 1).padStart(2, '0');
  // Populate year dropdown from /api/anios
  if (anioSel && !anioSel.options.length) {
    try {
      const r = await apiFetch('/fonpesca/api/anios');
      const years = await r.json();
      const curYear = new Date().getFullYear().toString();
      let yrs = (years || []).filter(a => a && a.toString().toUpperCase() !== 'TOTAL').map(String);
      if (!yrs.includes(curYear)) yrs.push(curYear);
      yrs.sort((a, b) => b - a);
      yrs.forEach(y => {
        const o = document.createElement('option');
        o.value = y; o.textContent = y;
        anioSel.appendChild(o);
      });
      anioSel.value = curYear;
    } catch (_) {
      anioSel.innerHTML = `<option value="${new Date().getFullYear()}">${new Date().getFullYear()}</option>`;
    }
  }
  await updateTotalRecModal();
  openModal('modal-total-rec');
}

export async function updateTotalRecModal() {
  const mes = document.getElementById('tot-mes')?.value || '';
  const anio = document.getElementById('tot-anio')?.value || new Date().getFullYear();
  const tbody = document.getElementById('tot-tbody');
  const elTotal = document.getElementById('tot-gr-total');
  const elBs = document.getElementById('tot-gr-bs');
  if (tbody) tbody.innerHTML = '<tr><td colspan="2" style="padding:20px;text-align:center;color:var(--text2)">Cargando...</td></tr>';
  try {
    const url = `/fonpesca/api/recuperacion/total${mes ? '?mes=' + mes + '&anio=' + anio : '?anio=' + anio}`;
    const r = await apiFetch(url);
    const d = await r.json();
    if (tbody) {
      const porEstado = d.por_estado || [];
      const map = {};
      porEstado.forEach(pe => { map[pe.estado] = pe.monto_usd; });
      const rows = ESTADOS.map(e => {
        const val = map[e] || 0;
        return `<tr style="border-bottom:1px solid var(--border)">
          <td style="padding:10px 12px; font-weight:500">${e}</td>
          <td style="padding:10px 12px; text-align:right; font-family:monospace">$${fmt(val)}</td>
        </tr>`;
      }).join('');
      tbody.innerHTML = rows || '<tr><td colspan="2" style="padding:20px;text-align:center;color:var(--text2)">Sin datos para este período</td></tr>';
    }
    if (elTotal) elTotal.textContent = `$${fmt(d.total_usd || 0)}`;
    if (elBs) elBs.textContent = `${fmt(d.total_bs || 0, 0)} Bs`;
  } catch (e) {
    if (tbody) tbody.innerHTML = '<tr><td colspan="2" style="padding:20px;text-align:center;color:var(--red)">Error al calcular</td></tr>';
  }
}

// ═══════════════════ DETALLE (placeholder) ═══════════════════
// showDetail is defined in financiamientos.js and set to window there

// ═══════════════════ EXPORTAR FINANCIAMIENTOS ═══════════════════

export function exportarFinanciamientos() {
  const q         = document.getElementById('fin-search')?.value || '';
  const estado    = document.getElementById('fin-estado')?.value || '';
  const municipio = document.getElementById('fin-municipio')?.value || '';
  const conppa    = document.getElementById('fin-conppa')?.value || '';
  const modalidad = document.getElementById('fin-modalidad')?.value || '';
  const anio      = document.getElementById('fin-anio')?.value || '';
  const params = new URLSearchParams({ q, estado, municipio, conppa, modalidad, anio });
  window.location.href = '/fonpesca/api/exportar/financiamientos?' + params.toString();
}

// ═══════════════════ REPORTE MENSUAL ═══════════════════

export async function loadReporteMensual() {
  const mes  = document.getElementById('rec-mes')?.value || document.getElementById('mot-mes')?.value || String(new Date().getMonth() + 1).padStart(2, '0');
  const anio = document.getElementById('rec-anio')?.value || document.getElementById('mot-anio')?.value || String(new Date().getFullYear());
  const mod  = document.getElementById('rec-reporte-modulo');
  try {
    const r = await apiFetch(`/fonpesca/api/reporte/mensual?mes=${mes}&anio=${anio}`);
    const d = await r.json();
    // Show the section
    if (mod) mod.style.display = 'block';
    // Fill header name
    const elMes = document.getElementById('rep-mes-nombre');
    if (elMes) elMes.textContent = `${getMesNombre(mes)} ${anio}`;
    // Fill stats
    const totalUsd   = d.total_usd   || 0;
    const totalPagos = d.total_pagos || 0;
    const totalMeta  = d.total_meta  || 0;
    const porcentaje = totalMeta > 0 ? Math.min(100, Math.round((totalUsd / totalMeta) * 100)) : 0;
    const elMeta = document.getElementById('rep-meta-global');
    if (elMeta) elMeta.textContent = `$${fmt(totalMeta)}`;
    const elRecuperado = document.getElementById('rep-total-usd');
    if (elRecuperado) elRecuperado.textContent = `$${fmt(totalUsd)}`;
    const elPct = document.getElementById('rep-porcentaje-global');
    if (elPct) elPct.textContent = `${porcentaje}%`;
    const elBar = document.getElementById('rep-bar-global');
    if (elBar) elBar.style.width = `${porcentaje}%`;
    const elPagos = document.getElementById('rep-total-pagos');
    if (elPagos) elPagos.textContent = totalPagos;
    const elEstados = document.getElementById('rep-total-estados');
    if (elEstados) elEstados.textContent = d.data ? d.data.filter(r => r.monto_recuperado_usd > 0).length : 0;
    // Render chart
    if (d.data && d.data.length) {
      renderReporteChart(d.data);
      setReporteData(d);
    }
  } catch (e) {
    showToast('Error cargando reporte mensual', 'error');
  }
}

// ═══════════════════ CONFIGURAR METAS ═══════════════════

export async function toggleConfigMetas() {
  const metaMesEl  = document.getElementById('meta-mes');
  const metaAnioEl = document.getElementById('meta-anio');

  // On first open, populate year dropdown and sync with page filters
  if (metaAnioEl && metaAnioEl.options.length <= 1) {
    try {
      const ry = await apiFetch('/fonpesca/api/anios');
      const anios = await ry.json();
      const years = (Array.isArray(anios) ? anios : []).filter(a => a !== 'TOTAL').sort((a,b) => Number(b)-Number(a));
      years.forEach(a => { const o = document.createElement('option'); o.value = a; o.textContent = a; metaAnioEl.appendChild(o); });
    } catch (_) {}
  }

  // Pre-select from page filters if available
  const pageMes  = document.getElementById('rec-mes')?.value;
  const pageAnio = document.getElementById('rec-anio')?.value;
  if (pageMes  && metaMesEl)  metaMesEl.value  = pageMes;
  if (pageAnio && metaAnioEl) metaAnioEl.value = pageAnio;

  // Default to current month/year if nothing selected
  if (metaMesEl  && !metaMesEl.value)  metaMesEl.value  = String(new Date().getMonth() + 1).padStart(2, '0');
  if (metaAnioEl && !metaAnioEl.value) metaAnioEl.value = String(new Date().getFullYear());

  // Fetch metas for selected period
  const mes  = metaMesEl?.value  || String(new Date().getMonth() + 1).padStart(2, '0');
  const anio = metaAnioEl?.value || String(new Date().getFullYear());

  let metas = {};
  try {
    const r = await apiFetch(`/fonpesca/api/metas?mes=${mes}&anio=${anio}`);
    const d = await r.json();
    if (d && typeof d === 'object' && !Array.isArray(d)) Object.entries(d).forEach(([estado, monto]) => { metas[estado] = monto; });
  } catch (_) {}

  // Populate grid
  const grid = document.getElementById('meta-inputs-grid');
  if (grid) {
    grid.innerHTML = ESTADOS.map(e => `
      <div style="display:flex;flex-direction:column;gap:4px">
        <label style="font-size:12px;color:var(--text2)">${e}</label>
        <input type="number" min="0" step="0.01" data-estado="${e}" value="${metas[e] || 0}"
          style="padding:8px 10px; background:var(--navy2); color:var(--text); border:1px solid var(--border); border-radius:8px; font-size:13px; width:100%; box-sizing:border-box" />
      </div>
    `).join('');
  }
  openModal('modal-metas');
}

// ═══════════════════ GUARDAR METAS ═══════════════════

export async function saveMetas() {
  const mesEl  = document.getElementById('meta-mes');
  const anioEl = document.getElementById('meta-anio');
  const mes  = mesEl?.value;
  const anio = anioEl?.value;
  if (!mes || !anio) { showToast('Seleccione mes y año en el modal de metas', 'error'); return; }
  const inputs = document.querySelectorAll('#meta-inputs-grid input[data-estado]');
  const metas = {};
  inputs.forEach(inp => { metas[inp.dataset.estado] = parseFloat(inp.value) || 0; });
  try {
    const r = await apiFetch('/fonpesca/api/metas', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mes, anio, metas })
    });
    if (r.ok) {
      showToast('Metas guardadas correctamente');
      toggleConfigMetas();
    } else {
      showToast('Error guardando metas', 'error');
    }
  } catch (e) {
    showToast('Error de red', 'error');
  }
}
