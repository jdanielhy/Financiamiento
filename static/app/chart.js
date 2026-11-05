// chart.js - Chart utilities for reports

import { fmt, getMesNombre } from './utils.js';
import { apiFetch } from './api.js';

let chartRecInstance = null;
let currentReporteData = null;

export function setChartInstance(chart) {
  chartRecInstance = chart;
}

export function getChartInstance() {
  return chartRecInstance;
}

export function setReporteData(data) {
  currentReporteData = data;
}

export function getReporteData() {
  return currentReporteData;
}

export function renderReporteChart(data, canvasId = 'chartRecuperacion') {
  const ctx = document.getElementById(canvasId)?.getContext('2d');
  if (!ctx) return;

  if (chartRecInstance) {
    chartRecInstance.destroy();
  }

  const labels = data.map(r => r.estado);
  const values = data.map(r => r.monto_recuperado_usd);

  // Use Chart.js if available (loaded via CDN in index.html)
  if (typeof Chart !== 'undefined') {
    chartRecInstance = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [{
          label: 'Monto Recuperado (USD)',
          data: values,
          backgroundColor: 'rgba(0, 196, 180, 0.6)',
          borderColor: '#00c4b4',
          borderWidth: 1,
          borderRadius: 5
        }]
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => ` $${fmt(ctx.raw)} USD`
            }
          }
        },
        scales: {
          x: {
            grid: { color: 'rgba(255,255,255,0.05)' },
            ticks: { color: '#8fa3c0', callback: (v) => '$' + v }
          },
          y: {
            grid: { display: false },
            ticks: { color: '#e8edf5', font: { weight: '600' } }
          }
        }
      }
    });
  }
}

export async function exportarReporteExcel() {
  if (!currentReporteData || !currentReporteData.data.length) return;
  const mes  = currentReporteData.mes;
  const anio = currentReporteData.anio;
  const isMotores = currentReporteData.isMotores || false;
  const fechaDesde = currentReporteData.fecha_desde || '';
  const fechaHasta = currentReporteData.fecha_hasta || '';
  try {
    let url = `/fonpesca/api/reporte/excel?mes=${mes}&anio=${anio}${isMotores ? '&motores=1' : ''}`;
    if (fechaDesde && fechaHasta) {
      url = `/fonpesca/api/reporte/excel?mes=${mes}&anio=${anio}&fecha_desde=${fechaDesde}&fecha_hasta=${fechaHasta}${isMotores ? '&motores=1' : ''}`;
    }
    const r = await apiFetch(url);
    if (!r.ok) { alert('Error al generar reporte'); return; }
    const blob = await r.blob();
    const urlB  = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = urlB;
    if (fechaDesde && fechaHasta) {
      link.download = `Reporte_${isMotores ? 'Motores' : 'Recuperacion'}_${fechaDesde}_a_${fechaHasta}.xlsx`;
    } else {
      link.download = `Reporte_${isMotores ? 'Motores' : 'Recuperacion'}_${getMesNombre(mes)}_${anio}.xlsx`;
    }
    link.click();
    URL.revokeObjectURL(urlB);
  } catch (e) {
    console.error('Error exportando reporte:', e);
    alert('Error al generar reporte');
  }
}