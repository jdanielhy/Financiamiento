// chart.js - Chart utilities for reports

import { fmt, getMesNombre } from './utils.js';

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

export function renderReporteChart(data) {
  const ctx = document.getElementById('chartRecuperacion')?.getContext('2d');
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

export function exportarReporteExcel() {
  if (!currentReporteData || !currentReporteData.data.length) return;

  let csv = 'Estado,Monto Recuperado (USD),Numero de Pagos,Contratos Atendidos\n';
  currentReporteData.data.forEach(r => {
    csv += `"${r.estado}",${r.monto_recuperado_usd},${r.num_pagos},${r.contratos_atendidos}\n`;
  });
  csv += `\nTOTAL,${currentReporteData.total_usd},${currentReporteData.total_pagos},`;

  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.setAttribute('href', url);
  link.setAttribute('download', `Reporte_Recuperacion_${currentReporteData.mes}_${currentReporteData.anio}.csv`);
  link.click();
}