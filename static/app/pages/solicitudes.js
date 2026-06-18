// solicitudes.js - Solicitudes page logic

import { apiFetch } from '../api.js';
import { escapeHTML, fmt, formatDate, badgeSol, getMesNombre } from '../utils.js';
import { renderPag, showEmptyState, showToast } from '../ui.js';
import { state } from '../state.js';
import { openModal, closeModal } from '../ui.js';

export async function loadSolicitudes(p) {
  if (p !== undefined) state.solPage = p;
  const search = document.getElementById('sol-search').value.trim();
  const estado = document.getElementById('sol-estado').value;
  const anio   = document.getElementById('sol-anio').value;
  let url = `/fonpesca/api/solicitudes?page=${state.solPage}&per_page=25`;
  if (estado) url += `&estado=${encodeURIComponent(estado)}`;
  if (anio) url += `&anio=${encodeURIComponent(anio)}`;
  if (search) url += `&search=${encodeURIComponent(search)}`;
  const r = await apiFetch(url);
  const d = await r.json();
  const selEstado = document.getElementById('sol-estado');
  selEstado.innerHTML = '<option value="">Todos los estados</option><option value="Pendiente">Pendiente</option><option value="Aprobado">Aprobado</option><option value="Rechazado">Rechazado</option>';
  if (estado) selEstado.value = estado;
  const tbody = document.getElementById('sol-tbody');
  if (!d.data || !d.data.length) {
    showEmptyState('sol-tbody', '📭', 'Sin resultados');
    document.getElementById('sol-info').textContent = '—';
    document.getElementById('sol-pag').innerHTML = '';
    return;
  }
  tbody.innerHTML = d.data.map(s => {
    const canEdit = state.ME.permisos?.includes('solicitudes_write');
    const canApprove = state.ME.permisos?.includes('solicitudes_approve');
    return `<tr onclick="openSolicitudDetail(${s.id})" style="cursor:pointer">
      <td><strong>${escapeHTML(s.nombre_apellido)}</strong></td>
      <td class="mono" style="font-size:11px">${escapeHTML(s.cedula_identidad)}</td>
      <td style="font-size:12px">${escapeHTML(s.telefonos)||'—'}</td>
      <td style="font-size:12px">${escapeHTML(s.estado)||'—'}</td>
      <td style="font-size:12px">${escapeHTML(s.municipio)||'—'}</td>
      <td>${s.anio ? formatDate(s.anio) : '—'}</td>
      <td>${badgeSol(s.estado_solicitud)}</td>
      <td style="font-size:11px;color:var(--text2)">${escapeHTML((s.creado||'').slice(0,10))}</td>
      <td class="mono" style="font-size:11px">${escapeHTML(s.creador_nombre)||'—'}</td>
      <td style="white-space:nowrap">
        ${canEdit && s.estado_solicitud === 'Pendiente' ? `<button class="btn btn-sm btn-secondary" onclick="event.stopPropagation();openSolicitudModal(${s.id})">✏️</button>` : ''}
        ${canApprove && s.estado_solicitud === 'Pendiente' ? `<button class="btn btn-sm btn-green" onclick="event.stopPropagation();openDecidirModal(${s.id},'aprobar')">✓</button><button class="btn btn-sm btn-red" onclick="event.stopPropagation();openDecidirModal(${s.id},'rechazar')">✕</button>` : ''}
      </td>
    </tr>`;
  }).join('');
  document.getElementById('sol-info').textContent = `${d.total.toLocaleString()} solicitudes`;
  renderPag('sol-pag', state.solPage, d.pages || 1, p => { state.solPage = p; loadSolicitudes(); });
}

export function openSolicitudModal(id) {
  const title = document.getElementById('msol-title');
  document.getElementById('sol-id').value = id || '';
  document.getElementById('f-sol-nombre').value = '';
  document.getElementById('f-sol-cedula').value = '';
  document.getElementById('f-sol-cedula-result').innerHTML = '';
  document.getElementById('f-sol-telefonos').value = '';
  document.getElementById('f-sol-municipio').value = '';
  document.getElementById('f-sol-parroquia').value = '';
  document.getElementById('f-sol-comunidad').value = '';
  document.getElementById('f-sol-conppa').value = '';
  document.getElementById('f-sol-otro').value = '';
  document.getElementById('f-sol-artes').value = '';
  document.getElementById('f-sol-observaciones').value = '';
  ['f-sol-reparacion-emb','f-sol-emb-nueva','f-sol-reparacion-motor','f-sol-motor-nuevo',
   'f-sol-actividades-conexas','f-sol-tejiendo-redes','f-sol-otras','f-sol-posee-financiamiento','f-sol-acampada'].forEach(id => {
    document.getElementById(id).checked = false;
  });
  document.getElementById('f-sol-anio').value = new Date().toISOString().slice(0,10);
  const selEst = document.getElementById('f-sol-estado');
  selEst.innerHTML = '<option value="">—</option>';
  ['AMAZONAS','ANZOÁTEGUI','APURE','ARAGUA','BARINAS','BOLÍVAR','CARABOBO','COJEDES',
   'DELTA AMACURO','DISTRITO CAPITAL','FALCÓN','GUARICO','LA GUAIRA','LARA','MIRANDA','MONAGAS',
   'MÉRIDA','NUEVA ESPARTA','PORTUGUESA','SUCRE','TÁCHIRA','YARACUY','ZULIA'].forEach(e => {
    const o = document.createElement('option');
    o.value = e; o.textContent = e;
    selEst.appendChild(o);
  });
  if (id) {
    title.textContent = 'Editar Solicitud';
    apiFetch('/fonpesca/api/solicitudes/' + id).then(r => r.json()).then(s => {
      document.getElementById('f-sol-anio').value = s.anio || '';
      document.getElementById('f-sol-nombre').value = s.nombre_apellido || '';
      document.getElementById('f-sol-cedula').value = s.cedula_identidad || '';
      document.getElementById('f-sol-telefonos').value = s.telefonos || '';
      document.getElementById('f-sol-estado').value = s.estado || '';
      document.getElementById('f-sol-municipio').value = s.municipio || '';
      document.getElementById('f-sol-parroquia').value = s.parroquia || '';
      document.getElementById('f-sol-comunidad').value = s.comunidad_pesquera || '';
      document.getElementById('f-sol-conppa').value = s.conppa || '';
      document.getElementById('f-sol-otro').value = s.otro || '';
      document.getElementById('f-sol-artes').value = s.artes_de_pesca || '';
      document.getElementById('f-sol-reparacion-emb').checked = s.reparacion_embarcacion || false;
      document.getElementById('f-sol-emb-nueva').checked = s.embarcacion_nueva || false;
      document.getElementById('f-sol-reparacion-motor').checked = s.reparacion_motor || false;
      document.getElementById('f-sol-motor-nuevo').checked = s.motor_nuevo || false;
      document.getElementById('f-sol-actividades-conexas').checked = s.actividades_conexas || false;
      document.getElementById('f-sol-tejiendo-redes').checked = s.programa_tejiendo_redes || false;
      document.getElementById('f-sol-posee-financiamiento').checked = s.posee_financiamiento_otorgado || false;
      document.getElementById('f-sol-otras').checked = s.otras_solicitudes || false;
      document.getElementById('f-sol-observaciones').value = s.observaciones || '';
      document.getElementById('f-sol-acampada').checked = s.acampada || false;
    });
  } else {
    title.textContent = 'Nueva Solicitud';
  }
  openModal('modal-solicitud');
}

export async function saveSolicitud() {
  const id = document.getElementById('sol-id').value;
  const data = {
    anio: document.getElementById('f-sol-anio').value,
    nombre_apellido: document.getElementById('f-sol-nombre').value.trim(),
    cedula_identidad: document.getElementById('f-sol-cedula').value.trim(),
    telefonos: document.getElementById('f-sol-telefonos').value.trim(),
    estado: document.getElementById('f-sol-estado').value,
    municipio: document.getElementById('f-sol-municipio').value.trim(),
    parroquia: document.getElementById('f-sol-parroquia').value.trim(),
    comunidad_pesquera: document.getElementById('f-sol-comunidad').value.trim(),
    conppa: document.getElementById('f-sol-conppa').value.trim(),
    otro: document.getElementById('f-sol-otro').value.trim(),
    artes_de_pesca: document.getElementById('f-sol-artes').value.trim(),
    reparacion_embarcacion: document.getElementById('f-sol-reparacion-emb').checked ? 1 : 0,
    embarcacion_nueva: document.getElementById('f-sol-emb-nueva').checked ? 1 : 0,
    reparacion_motor: document.getElementById('f-sol-reparacion-motor').checked ? 1 : 0,
    motor_nuevo: document.getElementById('f-sol-motor-nuevo').checked ? 1 : 0,
    actividades_conexas: document.getElementById('f-sol-actividades-conexas').checked ? 1 : 0,
    programa_tejiendo_redes: document.getElementById('f-sol-tejiendo-redes').checked ? 1 : 0,
    otras_solicitudes: document.getElementById('f-sol-otras').checked ? 1 : 0,
    posee_financiamiento_otorgado: document.getElementById('f-sol-posee-financiamiento').checked ? 1 : 0,
    acampada: document.getElementById('f-sol-acampada').checked ? 1 : 0,
    observaciones: document.getElementById('f-sol-observaciones').value.trim()
  };
  const url = id ? `/fonpesca/api/solicitudes/${id}` : '/fonpesca/api/solicitudes';
  const r = await apiFetch(url, {
    method: id ? 'PUT' : 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify(data)
  });
  const res = await r.json();
  if (r.ok) {
    showToast(id ? '✅ Solicitud actualizada' : '✅ Solicitud creada');
    closeModal('modal-solicitud');
    loadSolicitudes();
  } else {
    showToast('❌ ' + (res.error || 'Error'), 'error');
  }
}

export async function checkCedulaSol() {
  const cedula = document.getElementById('f-sol-cedula').value.trim();
  const resEl = document.getElementById('f-sol-cedula-result');
  if (!cedula) { resEl.innerHTML = ''; return; }
  const r = await apiFetch('/fonpesca/api/solicitudes/check-cedula/' + encodeURIComponent(cedula));
  const d = await r.json();
  if (d.length === 0) {
    resEl.innerHTML = '<span style="color:var(--green)">✓ Sin financiamientos previos</span>';
  } else {
    resEl.innerHTML = '<span style="color:var(--gold)">⚠️ Registros previos:</span><ul style="margin:3px 0 0 14px;font-size:11px;color:var(--text2)">' +
      d.map(f => `<li><b>#${escapeHTML(f.numero_contrato||f.id)}</b> — ${escapeHTML(f.tipo_financiamiento||'')} — ${escapeHTML(f.estado||'')}</li>`).join('') + '</ul>';
  }
}

export function openSolicitudDetail(id) {
  const modal = document.getElementById('modal-solicitud-detalle');
  modal.querySelector('.modal-body').innerHTML = '<div class="loading">Cargando...</div>';
  openModal('modal-solicitud-detalle');
  apiFetch('/fonpesca/api/solicitudes/' + id).then(r => r.json()).then(s => {
    const si = x => s[x] ? 'Sí' : 'No';
    const v = x => escapeHTML(s[x] || '—');
    modal.querySelector('.modal-body').innerHTML = `
      <div class="sec-title">Datos Personales</div>
      <div class="det-grid">
        <div><strong>Nombre</strong><p>${v('nombre_apellido')}</p></div>
        <div><strong>Cédula</strong><p>${v('cedula_identidad')}</p></div>
        <div><strong>Teléfonos</strong><p>${v('telefonos')}</p></div>
        <div><strong>Fecha de Solicitud</strong><p>${s.anio ? formatDate(s.anio) : '—'}</p></div>
        <div><strong>Estado</strong><p>${v('estado')}</p></div>
        <div><strong>Municipio</strong><p>${v('municipio')}</p></div>
        <div><strong>Parroquia</strong><p>${v('parroquia')}</p></div>
        <div><strong>Comunidad Pesquera</strong><p>${v('comunidad_pesquera')}</p></div>
        <div><strong>CONPPA</strong><p>${v('conppa')}</p></div>
        <div><strong>Otro</strong><p>${v('otro')}</p></div>
      </div>
      <div class="sec-title">Información de Pesca</div>
      <div class="det-grid">
        <div><strong>Artes de Pesca</strong><p>${v('artes_de_pesca')}</p></div>
      </div>
      <div class="sec-title">Tipos de Solicitud</div>
      <div class="det-grid">
        <div><strong>Reparación de Embarcación</strong><p>${si('reparacion_embarcacion')}</p></div>
        <div><strong>Embarcación Nueva</strong><p>${si('embarcacion_nueva')}</p></div>
        <div><strong>Reparación de Motor</strong><p>${si('reparacion_motor')}</p></div>
        <div><strong>Motor Nuevo</strong><p>${si('motor_nuevo')}</p></div>
        <div><strong>Actividades Conexas</strong><p>${si('actividades_conexas')}</p></div>
        <div><strong>Programa Tejiendo Redes</strong><p>${si('programa_tejiendo_redes')}</p></div>
        <div><strong>Otras Solicitudes</strong><p>${si('otras_solicitudes')}</p></div>
        <div><strong>Acampada</strong><p>${si('acampada')}</p></div>
        <div><strong>Posee Financiamiento Otorgado</strong><p>${si('posee_financiamiento_otorgado')}</p></div>
      </div>
      <div class="sec-title">Información Adicional</div>
      <div class="det-grid">
        <div><strong>Observaciones</strong><p>${v('observaciones')}</p></div>
      </div>
      <div class="sec-title">Estado y Auditoría</div>
      <div class="det-grid">
        <div><strong>Estado</strong><p>${badgeSol(s.estado_solicitud)}</p></div>
        <div><strong>Creado</strong><p>${(s.creado||'—').slice(0,19).replace('T',' ')}</p></div>
        <div><strong>Creador</strong><p>${v('creador_nombre')}</p></div>
        ${s.comentario_revision ? `<div><strong>Comentario de Revisión</strong><p>${v('comentario_revision')}</p></div>` : ''}
        ${s.fecha_revision ? `<div><strong>Fecha de Revisión</strong><p>${s.fecha_revision.slice(0,19).replace('T',' ')}</p></div>` : ''}
      </div>
    `;
  }).catch(() => {
    modal.querySelector('.modal-body').innerHTML = '<p style="color:var(--red)">Error al cargar los detalles.</p>';
  });
}

export function openDecidirModal(id, accion) {
  document.getElementById('dec-sol-id').value = id;
  document.getElementById('dec-sol-accion').value = accion;
  document.getElementById('dec-sol-comentario').value = '';
  document.getElementById('mdec-title').textContent = accion === 'aprobar' ? 'Aprobar Solicitud' : 'Rechazar Solicitud';
  document.getElementById('dec-sol-info').textContent = accion === 'aprobar'
    ? '¿Está seguro de aprobar esta solicitud?'
    : '¿Está seguro de rechazar esta solicitud?';
  document.getElementById('dec-btn').textContent = accion === 'aprobar' ? '✓ Aprobar' : '✕ Rechazar';
  document.getElementById('dec-btn').className = 'btn btn-' + (accion === 'aprobar' ? 'green' : 'red');
  openModal('modal-decidir-solicitud');
}

export async function decidirSolicitud() {
  const id = document.getElementById('dec-sol-id').value;
  const accion = document.getElementById('dec-sol-accion').value;
  const comentario = document.getElementById('dec-sol-comentario').value.trim();
  const url = accion === 'aprobar' ? `/fonpesca/api/solicitudes/${id}/aprobar` : `/fonpesca/api/solicitudes/${id}/rechazar`;
  const r = await apiFetch(url, {
    method: 'PUT',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({comentario})
  });
  const res = await r.json();
  if (r.ok) {
    showToast(accion === 'aprobar' ? '✅ Solicitud aprobada' : '✅ Solicitud rechazada');
    closeModal('modal-decidir-solicitud');
    loadSolicitudes();
  } else {
    showToast('❌ ' + (res.error || 'Error'), 'error');
  }
}

window.loadSolicitudes = loadSolicitudes;
window.openSolicitudModal = openSolicitudModal;
window.saveSolicitud = saveSolicitud;
window.checkCedulaSol = checkCedulaSol;
window.openSolicitudDetail = openSolicitudDetail;
window.openDecidirModal = openDecidirModal;
window.decidirSolicitud = decidirSolicitud;