// globals.js - Global functions called from inline onclick handlers

import { apiFetch } from './api.js';
import { escapeHTML, fmt, badgeCuota, getMesNombre, ESTADOS } from './utils.js';
import { openModal, closeModal, showToast } from './ui.js';
import { state } from './state.js';
import { renderReporteChart, setReporteData } from './chart.js';

// ═══════════════════ DETALLE RECUPERACIÓN ═══════════════════

export async function showRecDetalle(financiamientoId, cuotaId) {
  state.recDetalleFinId = financiamientoId;
  state.recDetalleCuotaId = cuotaId;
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
    // IMPORTANTE: totalRestante suma solo saldos POSITIVOS por cuota. Un sobrepago
    // (saldo negativo) no debe compensar la deuda de otras cuotas; de lo contrario
    // se muestra $0,00 cuando aún hay cuotas pendientes.
    const totalAbonado = d.cuotas.reduce((s, c) => s + (c.total_abonado || 0), 0);
    const totalRestante = d.cuotas.reduce((s, c) => s + Math.max(0, (c.saldo_pendiente || 0)), 0);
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
          <div class="cuota-stat"><div class="lbl">Saldo</div><div class="val" style="color:${Math.max(0,c.saldo_pendiente||0)>0?'var(--red)':'var(--green)'}">$${fmt(Math.max(0, c.saldo_pendiente||0))}</div></div>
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
                <td class="mono" style="color:var(--green)">$${fmt(p.monto_usd_abonado)}</td>
                <td>${escapeHTML(p.metodo_pago)||'—'}</td>
                <td style="font-size:11px;color:var(--accent2)">${escapeHTML(p.numero_referencia)||'—'}</td>
                <td style="white-space:nowrap">
                  <a class="btn btn-sm" href="/fonpesca/api/abonos/${p.id}/recibo" target="_blank" style="text-decoration:none" title="Descargar recibo">🧾 Recibo</a>
                  ${state.ME.permisos?.includes('abonos_write')
                    ? `<button class="btn btn-sm btn-red" onclick="event.stopPropagation();delAbono(${p.id},${financiamientoId})">✕</button>` : ''}
                </td>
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
  const cuotaId = parseInt(document.getElementById('ab-cuota-id').value);
  const fecha = document.getElementById('ab-fecha').value;
  const metodo = document.getElementById('ab-metodo').value;
  const montoBs = parseFloat(document.getElementById('ab-monto-bs').value) || 0;
  const tasa = parseFloat(document.getElementById('ab-tasa').value) || 0;
  const referencia = document.getElementById('ab-referencia').value;
  const obs = document.getElementById('ab-obs').value;
  const isEfectivo = metodo.startsWith('EFECTIVO');

  if (!cuotaId || montoBs <= 0) { showToast('Complete el monto', 'error'); return; }
  if (!isEfectivo && tasa <= 0) { showToast('Ingrese la tasa BCV', 'error'); return; }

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
    const r = await apiFetch('/fonpesca/api/abonos', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const d = await r.json();
    if (!r.ok) { showToast(d.error || 'Error al registrar abono', 'error'); return; }
    showToast('Abono registrado: $' + (d.monto_usd || 0).toFixed(2), 'success');
    closeModal('modal-abono');
    // FASE 12: al registrar un abono se genera el comprobante digital.
    if (d.recibo_url) {
      const a = document.createElement('a');
      a.href = d.recibo_url;
      a.download = '';
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
    // Refresh the detail modal if it's open
    if (state.recDetalleFinId) {
      showRecDetalle(state.recDetalleFinId, state.recDetalleCuotaId);
    }
    // Reload current page data
    if (typeof window.loadFin === 'function') window.loadFin();
    if (typeof window.loadRec === 'function') window.loadRec();
    if (typeof window.loadMot === 'function') window.loadMot();
  } catch (e) {
    console.error('saveAbono:', e);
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

// FASE 3: genera el correlativo por estado via API (preview, no inserta).
export async function genContrato() {
  const estado = document.getElementById('f-estado').value;
  const fecha = document.getElementById('f-fecha').value || '';
  const anio = fecha.slice(0, 4);
  const modalidad = document.getElementById('f-modalidad').value;
  if (!estado) { showToast('Seleccione el estado primero', 'error'); return; }
  if (!anio) { showToast('Ingrese la fecha del contrato', 'error'); return; }
  try {
    const r = await apiFetch(
      `/fonpesca/api/financiamientos/correlativo?estado=${encodeURIComponent(estado)}` +
      `&anio=${encodeURIComponent(anio)}&modalidad=${encodeURIComponent(modalidad)}`
    );
    const d = await r.json();
    if (!r.ok) { showToast(d.error || 'Error al generar correlativo', 'error'); return; }
    document.getElementById('f-numero').value = d.numero_contrato;
    showToast('Correlativo generado: ' + d.numero_contrato, 'success');
  } catch (e) {
    showToast('Error de conexión', 'error');
    console.error('genContrato:', e);
  }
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
    showToast(isEdit ? 'Financiamiento actualizado' : ('Financiamiento creado' + (d.generado ? ': ' + d.numero_contrato : '')), 'success');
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

export async function loadReporteMensual(modo) {
  console.log('[REPORTE] === loadReporteMensual INICIADA ===', modo || 'auto');
  // modo: 'rec' (recuperación) | 'mot' (motores). Si no se pasa, se detecta por página activa.
  const isMotores = modo === 'mot' || (modo !== 'rec' && !!document.getElementById('page-motores')?.classList.contains('active'));
  const p = isMotores ? 'mot' : 'rec';
  const mes  = document.getElementById(`${p}-mes`)?.value || String(new Date().getMonth() + 1).padStart(2, '0');
  const anio = document.getElementById(`${p}-anio`)?.value || String(new Date().getFullYear());
  const fechaDesde = document.getElementById(`${p}-fecha-desde`)?.value || '';
  const fechaHasta = document.getElementById(`${p}-fecha-hasta`)?.value || '';
  const mod  = document.getElementById(`${p}-reporte-modulo`);
  console.log('[REPORTE] mes:', mes, 'anio:', anio, 'isMotores:', isMotores, 'mod:', !!mod);
  try {
    let url = `/fonpesca/api/reporte/mensual?mes=${mes}&anio=${anio}${isMotores ? '&motores=1' : ''}`;
    if (fechaDesde && fechaHasta) {
      url = `/fonpesca/api/reporte/mensual?mes=${mes}&anio=${anio}&fecha_desde=${fechaDesde}&fecha_hasta=${fechaHasta}${isMotores ? '&motores=1' : ''}`;
    }
    console.log('[REPORTE] URL:', url);
    const r = await apiFetch(url);
    console.log('[REPORTE] Response status:', r.status);
    const d = await r.json();
    console.log('[REPORTE] Data:', d);
    // Store date range for Excel export
    d.mes = mes;
    d.anio = anio;
    d.fecha_desde = fechaDesde || null;
    d.fecha_hasta = fechaHasta || null;
    d.isMotores = isMotores;
    // Show the section INSIDE the modal (emergente), ocultando el otro módulo
    const otroId = p === 'rec' ? 'mot' : 'rec';
    const otroMod = document.getElementById(`${otroId}-reporte-modulo`);
    if (otroMod) otroMod.style.display = 'none';
    if (mod) mod.style.display = 'block';
    const tituloModal = document.getElementById('reporte-modal-titulo');
    if (tituloModal) tituloModal.textContent = isMotores ? 'Reporte de Recuperación — Motores' : 'Reporte de Recuperación';
    // Abrir el modal ANTES de renderizar el chart para que el canvas tenga dimensiones
    openModal('modal-reporte');
    // Fill header name
    const elMes = document.getElementById(`${p}-rep-mes-nombre`);
    if (elMes) {
      if (fechaDesde && fechaHasta) {
        elMes.textContent = `${fechaDesde} — ${fechaHasta}`;
      } else {
        elMes.textContent = `${getMesNombre(mes)} ${anio}`;
      }
    }
    // Fill stats
    const totalUsd   = d.total_usd   || 0;
    const totalPagos = d.total_pagos || 0;
    const totalMeta  = d.total_meta  || 0;
    const porcentaje = totalMeta > 0 ? Math.min(100, Math.round((totalUsd / totalMeta) * 100)) : 0;
    const elMeta = document.getElementById(`${p}-rep-meta-global`);
    if (elMeta) elMeta.textContent = `$${fmt(totalMeta)}`;
    const elRecuperado = document.getElementById(`${p}-rep-total-usd`);
    if (elRecuperado) elRecuperado.textContent = `$${fmt(totalUsd)}`;
    const elPct = document.getElementById(`${p}-rep-porcentaje-global`);
    if (elPct) elPct.textContent = `${porcentaje}%`;
    const elBar = document.getElementById(`${p}-rep-bar-global`);
    if (elBar) elBar.style.width = `${porcentaje}%`;
    const elPagos = document.getElementById(`${p}-rep-total-pagos`);
    if (elPagos) elPagos.textContent = totalPagos;
    const elEstados = document.getElementById(`${p}-rep-total-estados`);
    if (elEstados) elEstados.textContent = d.data ? d.data.filter(r => r.monto_recuperado_usd > 0).length : 0;
    // Render chart
    if (d.data && d.data.length) {
      renderReporteChart(d.data, `${p}-chartRecuperacion`);
    }
    // SIEMPRE actualizar currentReporteData, incluso si está vacío:
    // evita que el botón "Exportar Resumen" use datos obsoletos de otro reporte.
    setReporteData(d);
    console.log('[REPORTE] === COMPLETADA OK ===');
  } catch (e) {
    console.error('[REPORTE] ERROR:', e);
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

// ═══════════════════ REPORTE GENERAL (Dashboard) ═══════════════════

let _rgCharts = {};

function _rgDestroyCharts() {
  for (const k in _rgCharts) {
    try { _rgCharts[k]?.destroy?.(); } catch (_) {}
  }
  _rgCharts = {};
}

function _rgMakeChart(canvasId, config) {
  const ctx = document.getElementById(canvasId)?.getContext('2d');
  if (!ctx || typeof Chart === 'undefined') return;
  if (_rgCharts[canvasId]) { try { _rgCharts[canvasId].destroy(); } catch (_) {} }
  // Sin animación: el reporte son datos estáticos y así el dibujo es inmediato, sin depender
  // de requestAnimationFrame (que se congela si la ventana del navegador no está visible).
  if (config.options) config.options.animation = false;
  else config.options = { animation: false };
  _rgCharts[canvasId] = new Chart(ctx, config);
}

export async function openReporteGeneral() {
  openModal('modal-reporte-general');
  _rgDestroyCharts();
  // Placeholder mientras carga
  document.getElementById('rg-contratos').textContent = '…';
  document.getElementById('rg-beneficiarios').textContent = '…';
  document.getElementById('rg-hombres').textContent = '…';
  document.getElementById('rg-mujeres').textContent = '…';
  document.getElementById('rg-monto').textContent = '…';
  document.getElementById('rg-porcobrar').textContent = '…';
  document.getElementById('rg-cuotaspend').textContent = '…';
  document.getElementById('rg-reemb').textContent = '…';
  document.getElementById('rg-tbody-estados').innerHTML = '<tr><td colspan="11" class="loading">Cargando...</td></tr>';
  document.getElementById('rg-tbody-tipos').innerHTML = '<tr><td colspan="6" class="loading">Cargando...</td></tr>';
  document.getElementById('rg-tbody-programas').innerHTML = '<tr><td colspan="6" class="loading">Cargando...</td></tr>';
  try {
    const r = await apiFetch('/fonpesca/api/reporte/general');
    const d = await r.json();
    const t = d.totales || {};

    document.getElementById('rg-contratos').textContent = (t.total_contratos ?? 0).toLocaleString();
    document.getElementById('rg-beneficiarios').textContent = (t.beneficiarios ?? 0).toLocaleString();
    document.getElementById('rg-hombres').textContent = (t.hombres ?? 0).toLocaleString();
    document.getElementById('rg-mujeres').textContent = (t.mujeres ?? 0).toLocaleString();
    document.getElementById('rg-monto').textContent = '$' + fmt(t.monto_total);
    document.getElementById('rg-porcobrar').textContent = '$' + fmt(t.por_cobrar);
    document.getElementById('rg-cuotaspend').textContent = (t.cuotas_pendientes ?? 0).toLocaleString();
    document.getElementById('rg-reemb').textContent = (t.reembolsables ?? 0).toLocaleString();
    const exc = d.excepcion_ministerial || {};
    document.getElementById('rg-exc').textContent = (exc.total_contratos ?? 0).toLocaleString();
    document.getElementById('rg-exc').title = `Monto: $${fmt(exc.monto_total)} · Por cobrar: $${fmt(exc.por_cobrar)}`;

    const estados = d.estados || [];
    const tipos = d.tipos || [];
    const programas = d.programas || [];

    // Tabla detalle por estado
    document.getElementById('rg-tbody-estados').innerHTML = estados.map(e => `
      <tr>
        <td><strong>${escapeHTML(e.estado)}</strong></td>
        <td class="mono">${(e.total_contratos||0).toLocaleString()}</td>
        <td class="mono">${(e.beneficiarios||0).toLocaleString()}</td>
        <td class="mono">${(e.hombres||0).toLocaleString()}</td>
        <td class="mono">${(e.mujeres||0).toLocaleString()}</td>
        <td class="mono highlight">$${fmt(e.monto_total)}</td>
        <td class="mono" style="color:${e.por_cobrar>0?'var(--red)':'var(--green)'}">$${fmt(e.por_cobrar)}</td>
        <td class="mono">${e.cuotas_pendientes||0}</td>
        <td class="mono">${e.reembolsables||0}</td>
        <td class="mono">${e.no_reembolsables||0}</td>
        <td class="mono">${e.donaciones||0}</td>
      </tr>`).join('');

    // Tabla detalle por sub tipo de financiamiento
    document.getElementById('rg-tbody-tipos').innerHTML = tipos.map(tp => `
      <tr>
        <td><strong>${escapeHTML(tp.subtipo)}</strong></td>
        <td class="mono">${(tp.total_contratos||0).toLocaleString()}</td>
        <td class="mono">${(tp.beneficiarios||0).toLocaleString()}</td>
        <td class="mono highlight">$${fmt(tp.monto_total)}</td>
        <td class="mono" style="color:${tp.por_cobrar>0?'var(--red)':'var(--green)'}">$${fmt(tp.por_cobrar)}</td>
        <td class="mono">${tp.cuotas_pendientes||0}</td>
      </tr>`).join('');

    // Tabla detalle por programa (FASE 6)
    document.getElementById('rg-tbody-programas').innerHTML = programas.map(pr => `
      <tr>
        <td><strong>${escapeHTML(pr.programa)}</strong></td>
        <td class="mono">${(pr.total_contratos||0).toLocaleString()}</td>
        <td class="mono">${(pr.beneficiarios||0).toLocaleString()}</td>
        <td class="mono highlight">$${fmt(pr.monto_total)}</td>
        <td class="mono" style="color:${pr.por_cobrar>0?'var(--red)':'var(--green)'}">$${fmt(pr.por_cobrar)}</td>
        <td class="mono">${pr.cuotas_pendientes||0}</td>
      </tr>`).join('');

    // Gráficas (Chart.js) — abrir modal ANTES de renderizar para que los canvas tengan tamaño
    const act = estados.filter(e => (e.total_contratos||0) > 0);
    _rgMakeChart('rg-chart-estados', {
      type: 'bar',
      data: {
        labels: act.map(e => e.estado),
        datasets: [{ label: 'Monto (USD)', data: act.map(e => e.monto_total),
          backgroundColor: 'rgba(54,162,235,.7)', borderColor: 'rgba(54,162,235,1)', borderWidth: 1 }]
      },
      options: { responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } } }
    });
    _rgMakeChart('rg-chart-sexo', {
      type: 'doughnut',
      data: {
        labels: ['Hombres', 'Mujeres'],
        datasets: [{ data: [t.hombres||0, t.mujeres||0],
          backgroundColor: ['rgba(54,162,235,.8)', 'rgba(255,99,132,.8)'] }]
      },
      options: { responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: 'bottom' } } }
    });
    _rgMakeChart('rg-chart-tipos', {
      type: 'bar',
      data: {
        labels: tipos.map(tp => tp.subtipo),
        datasets: [{ label: 'Monto (USD)', data: tipos.map(tp => tp.monto_total),
          backgroundColor: 'rgba(255,184,0,.7)', borderColor: 'rgba(255,184,0,1)', borderWidth: 1 }]
      },
      options: { responsive: true, maintainAspectRatio: false, indexAxis: 'y',
        plugins: { legend: { display: false } },
        scales: { x: { beginAtZero: true } } }
    });
  } catch (e) {
    console.error('[REPORTE GENERAL] Error:', e);
    document.getElementById('rg-tbody-estados').innerHTML = '<tr><td colspan="11" style="color:var(--red);text-align:center">Error al cargar</td></tr>';
  }
}

export async function exportarReporteGeneralExcel() {
  try {
    const r = await apiFetch('/fonpesca/api/reporte/general/excel');
    if (!r.ok) { showToast('Error al exportar', 'error'); return; }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'Reporte_General.xlsx';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (e) {
    console.error('[REPORTE GENERAL] Error exportando:', e);
    showToast('Error de red al exportar', 'error');
  }
}

export async function exportarReporteGeneralPdf() {
  try {
    if (typeof html2canvas === 'undefined' || typeof window.jspdf === 'undefined') {
      showToast('Librerías PDF no cargadas. Recargue la página.', 'error');
      return;
    }
    const overlay = document.getElementById('modal-reporte-general');
    const target = overlay ? overlay.querySelector('.modal') : null;
    if (!target) { showToast('No se encontró el reporte', 'error'); return; }

    showToast('Generando PDF…', 'info');

    // Quitar restricciones de scroll para capturar TODO el contenido (incluye gráficas)
    const prevOverflow = document.body.style.overflow;
    const prevMaxH = target.style.maxHeight;
    const prevOverflowY = target.style.overflowY;
    // Ocultar los botones de exportar para que NO aparezcan en el PDF
    const acciones = document.getElementById('rg-acciones');
    const prevAccionesDisplay = acciones ? acciones.style.display : '';
    // Ocultar también la "×" de cierre (no es parte del informe)
    const closeBtn = overlay.querySelector('.modal-close');
    const prevCloseDisplay = closeBtn ? closeBtn.style.display : '';
    document.body.style.overflow = 'hidden';
    target.style.maxHeight = 'none';
    target.style.overflowY = 'visible';
    if (acciones) acciones.style.display = 'none';
    if (closeBtn) closeBtn.style.display = 'none';

    try {
      // Límites de filas (en px CSS) para cortar el PDF entre filas, no a mitad
      let rowBounds = [];
      const cssW = target.scrollWidth;
      // Capturar cada gráfica a PNG: se dibuja sin animación (depende solo del canvas, no de
      // requestAnimationFrame) y se guarda la imagen. Luego, en onclone, se sustituye el <canvas>
      // por un <img> con esa imagen, para que html2canvas la incluya aunque el canvas quede en
      // blanco por la expansión del modal durante la captura.
      const chartImgs = {};
      Object.values(_rgCharts || {}).forEach(chart => {
        try {
          chart.options.animation = false;
          chart.render();
          chartImgs[chart.canvas.id] = chart.toBase64Image('image/png', 2);
        } catch (_) { /* ignorar gráfica con fallo */ }
      });
      const canvas = await html2canvas(target, {
        scale: 2,
        useCORS: true,
        backgroundColor: '#ffffff',
        scrollX: 0,
        scrollY: 0,
        windowWidth: target.scrollWidth,
        onclone: (doc) => {
          // Paleta clara para que el PDF sea legible en papel (fondo blanco, texto oscuro)
          const style = doc.createElement('style');
          style.textContent = `
            :root, .modal {
              --navy:#ffffff; --navy2:#ffffff; --card:#f4f6fb; --card2:#eef1f6;
              --border:#d4dae4; --text:#111827; --text2:#4b5563;
              --blue:#1d4ed8; --gold:#b45309; --red:#b91c1c; --green:#15803d; --accent:#0e7490;
            }
            .modal{background:#ffffff!important}
            .modal-header{background:#ffffff!important}
            .modal-header h3{color:#111827!important}
            .modal-close{color:#4b5563!important}
            .modal-body{color:#111827}
            .chart-container{background:#ffffff!important;border:1px solid #d4dae4!important}
            .table-card{background:#ffffff!important;border:1px solid #d4dae4!important}
            .table-card table{color:#111827!important}
            .table-card th{background:#eef1f6!important;color:#111827!important}
            .table-card td{color:#111827!important;border-color:#d4dae4!important}
            .mono{color:#111827!important}
            .highlight{color:#b45309!important}
            .stat-card{background:#f4f6fb!important;border:1px solid #d4dae4!important}
            .stat-label{color:#4b5563!important}
            .stat-sub{color:#6b7280!important}
            .stat-value{color:#111827!important}
            .stat-card.gold .stat-value{color:#b45309!important}
            .stat-card.red .stat-value{color:#b91c1c!important}
            .stat-card.blue .stat-value{color:#1d4ed8!important}
            h4{color:#111827!important}
          `;
          doc.head.appendChild(style);

          const ov = doc.getElementById('modal-reporte-general');
          if (ov) {
            ov.style.position = 'static';
            ov.style.display = 'block';
            ov.style.background = 'transparent';
            ov.style.backdropFilter = 'none';
            ov.style.alignItems = 'initial';
            ov.style.justifyContent = 'initial';
          }
          const md = ov ? ov.querySelector('.modal') : null;
          if (md) { md.style.maxHeight = 'none'; md.style.overflowY = 'visible'; md.style.margin = '0'; }
          // Medir límites de filas de las dos tablas (relativos al .modal) para no cortar filas
          if (md) {
            const mTop = md.getBoundingClientRect().top;
            md.querySelectorAll('#rg-tbody-estados tr, #rg-tbody-tipos tr').forEach(tr => {
              const r = tr.getBoundingClientRect();
              rowBounds.push({ top: r.top - mTop, bottom: r.bottom - mTop });
            });
          }
          // Sustituir los <canvas> de las gráficas por <img> con la imagen ya capturada,
          // para que el PDF las incluya aunque el canvas esté en blanco en la captura.
          Object.keys(chartImgs).forEach(id => {
            const cv = doc.getElementById(id);
            if (!cv || !cv.parentNode) return;
            const img = doc.createElement('img');
            img.src = chartImgs[id];
            img.style.cssText = 'width:100%;height:100%;display:block;object-fit:contain;';
            cv.parentNode.replaceChild(img, cv);
          });
        }
      });

      const { jsPDF } = window.jspdf;
      const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });
      const pageW = pdf.internal.pageSize.getWidth();
      const pageH = pdf.internal.pageSize.getHeight();
      const marginMm = 8;                       // margen vertical para que nada toque el borde
      const scaleMm = pageW / canvas.width;     // mm por px de canvas
      const pxPerCss = canvas.width / cssW;     // px de canvas por px CSS
      const usablePx = (pageH - 2 * marginMm) / scaleMm; // alto útil por página (px canvas)
      const totalPx = canvas.height;

      // Candidatos de corte: 0, total, y cada límite de fila (convertido a px de canvas)
      const candidates = [0, totalPx];
      rowBounds.forEach(b => { candidates.push(b.top * pxPerCss, b.bottom * pxPerCss); });
      candidates.sort((a, b) => a - b);
      const cut = [];
      for (const c of candidates) {
        const v = Math.max(0, Math.min(totalPx, c));
        if (!cut.length || v - cut[cut.length - 1] > 0.5) cut.push(v);
      }

      // Dividir en segmentos [inicio, fin] alineados a límites de fila (sin cortar filas)
      const segments = [];
      let prev = 0;
      while (prev < totalPx - 0.5) {
        const targetEnd = Math.min(totalPx, prev + usablePx);
        let best = null;
        for (const c of cut) {
          if (c <= prev + 0.5) continue;          // debe avanzar
          if (c <= targetEnd + 0.5) best = c;     // último límite que cabe
          else break;
        }
        if (best === null) best = Math.min(totalPx, prev + usablePx); // bloque más alto que la página
        if (best <= prev + 0.5) best = Math.min(totalPx, prev + usablePx);
        segments.push([prev, best]);
        prev = best;
      }

      // Dibujar cada segmento en su propia página (imagen recortada, sin solape)
      segments.forEach(([s, e], i) => {
        const h = e - s;
        const segCanvas = document.createElement('canvas');
        segCanvas.width = canvas.width;
        segCanvas.height = Math.max(1, Math.round(h));
        const ctx = segCanvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, segCanvas.width, segCanvas.height);
        ctx.drawImage(canvas, 0, s, canvas.width, h, 0, 0, canvas.width, h);
        const imgData = segCanvas.toDataURL('image/jpeg', 0.92);
        if (i > 0) pdf.addPage();
        pdf.addImage(imgData, 'JPEG', 0, marginMm, pageW, h * scaleMm);
      });
      pdf.save('Reporte_General.pdf');
      showToast('PDF generado correctamente');
    } finally {
      target.style.maxHeight = prevMaxH;
      target.style.overflowY = prevOverflowY;
      document.body.style.overflow = prevOverflow;
      if (acciones) acciones.style.display = prevAccionesDisplay;
      if (closeBtn) closeBtn.style.display = prevCloseDisplay;
    }
  } catch (e) {
    console.error('[REPORTE GENERAL] Error generando PDF:', e);
    showToast('Error generando PDF', 'error');
  }
}

// ═══════════════════ REPORTE DE CLASIFICACIÓN (FASE 6) ═══════════════════

let _rcData = [];
let _csData = [];

export async function openReporteClasificacion() {
  openModal('modal-reporte-clasificacion');
  document.getElementById('rc-grupos').textContent = '…';
  document.getElementById('rc-sinclas').textContent = '…';
  document.getElementById('rc-monto').textContent = '…';
  document.getElementById('rc-porcobrar').textContent = '…';
  document.getElementById('rc-tbody').innerHTML = '<tr><td colspan="8" class="loading">Cargando...</td></tr>';
  try {
    const r = await apiFetch('/fonpesca/api/reporte/clasificacion');
    const d = await r.json();
    _rcData = d.data || [];
    _rcFillFilters();
    renderReporteClasificacion();
  } catch (e) {
    console.error('[REPORTE CLASIFICACION] Error:', e);
    document.getElementById('rc-tbody').innerHTML = '<tr><td colspan="8" style="color:var(--red);text-align:center">Error al cargar</td></tr>';
  }
}

function _rcFillFilters() {
  const tiposSel = document.getElementById('rc-f-tipo');
  const estadosSel = document.getElementById('rc-f-estado');
  const tipos = [...new Set(_rcData.map(r => r.tipo))].sort();
  const estados = [...new Set(_rcData.map(r => r.programa))].sort();
  tiposSel.innerHTML = '<option value="">Todos los tipos</option>' +
    tipos.map(t => `<option value="${escapeHTML(t)}">${escapeHTML(t)}</option>`).join('');
  estadosSel.innerHTML = '<option value="">Todos los estados</option>' +
    estados.map(e => `<option value="${escapeHTML(e)}">${escapeHTML(e)}</option>`).join('');
}

export function renderReporteClasificacion() {
  const fTipo = document.getElementById('rc-f-tipo').value;
  const fProg = document.getElementById('rc-f-estado').value;
  const rows = _rcData.filter(r =>
    (!fTipo || r.tipo === fTipo) && (!fProg || r.programa === fProg));

  const sinClas = rows.filter(r => r.tipo === 'NO CLASIFICADO')
    .reduce((a, r) => a + (r.total_contratos || 0), 0);
  const montoTotal = rows.reduce((a, r) => a + (r.monto_total || 0), 0);
  const porCobrar = rows.reduce((a, r) => a + (r.por_cobrar || 0), 0);

  document.getElementById('rc-grupos').textContent = rows.length.toLocaleString();
  document.getElementById('rc-sinclas').textContent = sinClas.toLocaleString();
  document.getElementById('rc-monto').textContent = '$' + fmt(montoTotal);
  document.getElementById('rc-porcobrar').textContent = '$' + fmt(porCobrar);

  document.getElementById('rc-tbody').innerHTML = rows.map(r => `
    <tr>
      <td><strong>${escapeHTML(r.tipo)}</strong></td>
      <td>${escapeHTML(r.subtipo)}</td>
      <td>${escapeHTML(r.programa)}</td>
      <td class="mono">${(r.total_contratos||0).toLocaleString()}</td>
      <td class="mono">${(r.beneficiarios||0).toLocaleString()}</td>
      <td class="mono highlight">$${fmt(r.monto_total)}</td>
      <td class="mono" style="color:${r.por_cobrar>0?'var(--red)':'var(--green)'}">$${fmt(r.por_cobrar)}</td>
      <td class="mono">${r.cuotas_pendientes||0}</td>
    </tr>`).join('') || '<tr><td colspan="8" style="text-align:center;color:var(--text2)">Sin resultados</td></tr>';
}

export async function exportarReporteClasificacionExcel() {
  try {
    const r = await apiFetch('/fonpesca/api/reporte/clasificacion/excel');
    if (!r.ok) { showToast('Error al exportar', 'error'); return; }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'Reporte_Clasificacion.xlsx';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (e) {
    console.error('[REPORTE CLASIFICACION] Error exportando:', e);
    showToast('Error de red al exportar', 'error');
  }
}

// ═══════════════════ REPORTE CONSOLIDADO (FASE 10) ═══════════════════

export async function openReporteConsolidado() {
  openModal('modal-reporte-consolidado');
  document.getElementById('cs-financiado').textContent = '…';
  document.getElementById('cs-abonado').textContent = '…';
  document.getElementById('cs-deuda').textContent = '…';
  document.getElementById('cs-registros').textContent = '…';
  document.getElementById('cs-tbody').innerHTML = '<tr><td colspan="9" class="loading">Cargando...</td></tr>';
  try {
    const r = await apiFetch('/fonpesca/api/reporte/consolidado');
    if (!r.ok) { throw new Error('HTTP ' + r.status); }
    const d = await r.json();
    _csData = d.data || [];
    _csResumen = d.resumen || {};
    renderReporteConsolidado();
  } catch (e) {
    console.error('[CONSOLIDADO] Error:', e);
    document.getElementById('cs-tbody').innerHTML = '<tr><td colspan="9" style="color:var(--red);text-align:center">Error al cargar</td></tr>';
  }
}

let _csResumen = {};

export function renderReporteConsolidado() {
  const fFuente = document.getElementById('cs-f-fuente').value;
  const fQ = (document.getElementById('cs-f-q').value || '').trim().toLowerCase();

  const rows = _csData.filter(r => {
    if (fFuente && r.fuente !== fFuente) return false;
    if (fQ) {
      const hay = (r.beneficiario || '') + ' ' + (r.numero_contrato || '') + ' ' + (r.cedula || '');
      if (!hay.toLowerCase().includes(fQ)) return false;
    }
    return true;
  });

  const financiado = rows.reduce((a, r) => a + (r.monto_financiado_usd || 0), 0);
  const abonado = rows.reduce((a, r) => a + (r.total_abonado_usd || 0), 0);
  const deuda = rows.reduce((a, r) => a + (r.deuda_total_usd || 0), 0);

  document.getElementById('cs-financiado').textContent = '$' + fmt(financiado);
  document.getElementById('cs-abonado').textContent = '$' + fmt(abonado);
  document.getElementById('cs-deuda').textContent = '$' + fmt(deuda);
  document.getElementById('cs-registros').textContent = rows.length.toLocaleString();

  document.getElementById('cs-tbody').innerHTML = rows.map(r => `
    <tr>
      <td><span class="badge">${escapeHTML(r.fuente)}</span></td>
      <td class="mono">${escapeHTML(r.numero_contrato) || '—'}</td>
      <td>${escapeHTML(r.beneficiario)}</td>
      <td class="mono">${escapeHTML(r.cedula) || '—'}</td>
      <td>${escapeHTML(r.estado) || '—'}</td>
      <td class="mono">$${fmt(r.monto_financiado_usd)}</td>
      <td class="mono highlight">$${fmt(r.total_abonado_usd)}</td>
      <td class="mono" style="color:${(r.deuda_total_usd || 0) > 0 ? 'var(--red)' : 'var(--green)'}">$${fmt(r.deuda_total_usd)}</td>
      <td style="font-size:12px">${escapeHTML(r.programa) || '—'}</td>
    </tr>`).join('') || '<tr><td colspan="9" style="text-align:center;color:var(--text2)">Sin resultados</td></tr>';
}

export async function exportarReporteConsolidadoExcel() {
  const fFuente = document.getElementById('cs-f-fuente').value;
  const fQ = (document.getElementById('cs-f-q').value || '').trim();
  const params = new URLSearchParams();
  if (fFuente) params.set('fuente', fFuente);
  if (fQ) params.set('q', fQ);
  try {
    const r = await apiFetch('/fonpesca/api/reporte/consolidado/excel?' + params.toString());
    if (!r.ok) { showToast('Error al exportar', 'error'); return; }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'Reporte_Consolidado.xlsx';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  } catch (e) {
    console.error('[CONSOLIDADO] Error exportando:', e);
    showToast('Error de red al exportar', 'error');
  }
}

export async function generarMailmergeConsolidado() {
  // Mail-merge SOLO para financiamientos (genera finiquito por contrato).
  const fFuente = document.getElementById('cs-f-fuente').value;
  const fQ = (document.getElementById('cs-f-q').value || '').trim();
  if (fFuente && fFuente !== 'FINANCIAMIENTOS') {
    showToast('El mail-merge solo aplica a la fuente Financiamientos', 'error');
    return;
  }
  const body = { limite: 500 };
  if (fQ) body.q = fQ;
  if (!confirm('¿Generar finiquitos (mail-merge) para los financiamientos visibles? Máx. 500.')) return;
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
    console.error('[MAILMERGE] Error:', e);
    showToast('Error de red al generar mail-merge', 'error');
  }
}
