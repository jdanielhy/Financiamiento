// motores.js - Motores page logic

import { apiFetch } from '../api.js';
import { escapeHTML, fmt, badgeCuota } from '../utils.js';
import { showEmptyState } from '../ui.js';
import { state } from '../state.js';

export function getMotParams() {
  return {
    q:           document.getElementById('mot-search')?.value || '',
    estado:      document.getElementById('mot-estado')?.value || '',
    municipio:   document.getElementById('mot-municipio')?.value || '',
    conppa:      document.getElementById('mot-conppa')?.value || '',
    estadoCuota: document.getElementById('mot-estado-cuota')?.value || '',
    mesPago:     document.getElementById('mot-mes')?.value || '',
    anioPago:    document.getElementById('mot-anio')?.value || '',
    origen:      document.getElementById('mot-origen')?.value || '',
    programa:    document.getElementById('mot-programa')?.value || ''
  };
}

export async function loadMot() {
  try {
    const {q, estado, municipio, conppa, estadoCuota, mesPago, anioPago, origen, programa} = getMotParams();
    const r = await apiFetch(
      `/fonpesca/api/cuotas/pendientes?q=${encodeURIComponent(q)}&estado=${estado}` +
      `&municipio=${encodeURIComponent(municipio)}&conppa=${encodeURIComponent(conppa)}` +
      `&estado_cuota=${encodeURIComponent(estadoCuota)}&mes_pago=${mesPago}&anio_pago=${anioPago}&motores=true` +
      `&origen=${encodeURIComponent(origen)}&programa=${encodeURIComponent(programa)}`
    );
    if (!r.ok) throw new Error('Error en la respuesta del servidor');
    const d = await r.json();
    if (!d.length) {
      showEmptyState('mot-tbody', '📋', 'Sin registros');
      return;
    }
    const mapa = new Map();
    for (const c of d) {
      if (!mapa.has(c.financiamiento_id)) {
        mapa.set(c.financiamiento_id, c);
      } else {
        const actual = mapa.get(c.financiamiento_id);
        const actualPagada = actual.estado_cuota === 'Pagada';
        const nuevaPagada = c.estado_cuota === 'Pagada';
        if (actualPagada && !nuevaPagada) {
          mapa.set(c.financiamiento_id, c);
        } else if (!actualPagada && !nuevaPagada) {
          if (c.numero_cuota < actual.numero_cuota) {
            mapa.set(c.financiamiento_id, c);
          }
        } else if (actualPagada && nuevaPagada) {
          if (c.numero_cuota > actual.numero_cuota) {
            mapa.set(c.financiamiento_id, c);
          }
        }
      }
    }
    const agrupados = Array.from(mapa.values());
    agrupados.sort((a, b) => {
      if ((a.estado||'') !== (b.estado||'')) return (a.estado||'').localeCompare(b.estado||'');
      return (a.nombre_beneficiario||'').localeCompare(b.nombre_beneficiario||'');
    });
    document.getElementById('mot-tbody').innerHTML = agrupados.map(c => {
      const pagada = c.estado_cuota === 'Pagada';
      return `
      <tr style="${pagada ? 'opacity:.65' : ''};cursor:pointer" onclick="showRecDetalle(${c.financiamiento_id}, ${state.ME.permisos?.includes('abonos_write') && !pagada ? c.id : null})">
        <td class="mono" style="font-size:11px">${escapeHTML(c.numero_contrato)||'—'}</td>
        <td><strong style="font-size:12px">${escapeHTML(c.nombre_beneficiario)||'—'}</strong></td>
        <td style="font-size:12px">${escapeHTML(c.estado)||'—'}</td>
        <td style="font-size:11px">${escapeHTML(c.municipio)||'—'}</td>
        <td class="mono">#${c.numero_cuota}</td>
        <td style="font-size:12px">${escapeHTML(c.fecha_cuota)||'—'}</td>
        <td class="mono">$${fmt(c.monto_cuota)}</td>
        <td class="mono" style="color:var(--gold)">${fmt(c.total_abonado_bs)} Bs</td>
        <td class="mono" style="color:var(--green)">$${fmt(c.total_abonado)}</td>
        <td class="mono" style="color:${pagada?'var(--green)':'var(--red)'};font-weight:700">$${fmt(c.saldo)}</td>
        <td class="mono" style="color:${c.deuda_total > 0 ? 'var(--red)' : 'var(--green)'};font-weight:700">$${fmt(c.deuda_total)}</td>
        <td>${badgeCuota(c.estado_cuota)}</td>
        <td>${state.ME.permisos?.includes('abonos_write') && !pagada
          ? `<button class="btn btn-sm btn-gold"
               onclick="event.stopPropagation();showRecDetalle(${c.financiamiento_id}, ${c.id})">
               Abonar</button>`
          : `<button class="btn btn-sm btn-secondary" style="opacity:.5"
               onclick="event.stopPropagation();showRecDetalle(${c.financiamiento_id}, null)">
               Ver</button>`}</td>
      </tr>`;
    }).join('');
  } catch (e) {
    document.getElementById('mot-tbody').innerHTML = '<tr><td colspan="13" style="color:var(--red);text-align:center">Error al cargar: ' + e.message + '</td></tr>';
  }
}

export function exportarMotores() {
  const {q, estado, municipio, conppa, estadoCuota, mesPago, anioPago, origen, programa} = getMotParams();
  window.location.href =
    `/fonpesca/api/exportar/recuperacion?q=${encodeURIComponent(q)}&estado=${encodeURIComponent(estado)}` +
    `&municipio=${encodeURIComponent(municipio)}&conppa=${encodeURIComponent(conppa)}` +
    `&estado_cuota=${encodeURIComponent(estadoCuota)}` +
    `&mes_pago=${mesPago}&anio_pago=${anioPago}&motores=true` +
    `&origen=${encodeURIComponent(origen)}&programa=${encodeURIComponent(programa)}`;
}

window.loadMot = loadMot;
window.exportarMotores = exportarMotores;