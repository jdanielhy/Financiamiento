"""Genera recibo DOCX de un abono/pago (implementación única).

El recibo se construye desde cero con python-docx (sin plantilla externa),
lo que lo hace robusto ante ausencia de archivos. Montos en formato
venezolano (1.234.567,89).
"""

import io
from datetime import datetime
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

_MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
          'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

_ORO = RGBColor(0xB8, 0x86, 0x0B)
_GRIS = RGBColor(0x55, 0x55, 0x55)


def fmt_monto(val):
    """Formatea monto en formato venezolano: 1.234.567,89."""
    if val is None:
        val = 0.0
    return f'{float(val):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _fecha_texto(fecha_str):
    """'2024-03-15' -> '15 de Marzo de 2024'."""
    if not fecha_str:
        return ''
    s = str(fecha_str)[:10]
    try:
        dt = datetime.strptime(s, '%Y-%m-%d')
        return f"{dt.day} de {_MESES[dt.month - 1]} de {dt.year}"
    except ValueError:
        return s


def _set_cell(cell, text, bold=False, size=10, color=None, align=None):
    cell.text = ''
    p = cell.paragraphs[0]
    run = p.add_run(str(text))
    run.bold = bold
    run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color
    if align is not None:
        p.alignment = align


def generar_recibo_docx(pago: dict, cuota: dict, financiamiento: dict) -> bytes:
    """Genera el recibo DOCX y devuelve los bytes.

    pago: fila de pagos_detallados (id, monto_bs_abonado, monto_usd_abonado,
          tasa_bcv_dia, fecha_pago, metodo_pago, numero_referencia, observaciones).
    cuota: fila de cuotas (numero_cuota, fecha_cuota, monto_cuota).
    financiamiento: fila de financiamientos (numero_contrato, nombre_beneficiario,
          cedula_beneficiario, estado, municipio, conppa, programa).
    """
    doc = Document()

    # Margen moderado
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.9)
        section.right_margin = Inches(0.9)

    # ── Encabezado institucional ──
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('FONPESCA')
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = _ORO

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('Fondo para el Desarrollo Pesquero y Acuícola')
    run.font.size = Pt(10)
    run.font.color.rgb = _GRIS

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('RECIBO DE PAGO')
    run.bold = True
    run.font.size = Pt(14)
    run.font.color.rgb = _GRIS

    # N° de recibo + fecha de emisión
    nro_recibo = pago.get('id')
    emitido = _fecha_texto(pago.get('fecha_pago') or '')
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run(f"Recibo N° {nro_recibo}    Fecha: {emitido}")
    run.font.size = Pt(9)
    run.font.color.rgb = _GRIS

    doc.add_paragraph()

    # ── Datos del beneficiario y del pago ──
    table = doc.add_table(rows=0, cols=2)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    def add_row(label, value, bold_value=False):
        row = table.add_row()
        _set_cell(row.cells[0], label, bold=True, size=10)
        _set_cell(row.cells[1], value, bold=bold_value, size=10)
        return row

    add_row('Beneficiario:', financiamiento.get('nombre_beneficiario') or '', bold_value=True)
    add_row('Cédula:', str(financiamiento.get('cedula_beneficiario') or ''))
    add_row('Contrato:', str(financiamiento.get('numero_contrato') or ''))
    add_row('Cuota N°:', str(cuota.get('numero_cuota') or ''))
    add_row('Programa:', str(financiamiento.get('programa') or ''))
    add_row('Estado / Municipio:',
            f"{financiamiento.get('estado') or ''} / {financiamiento.get('municipio') or ''}")
    add_row('Monto cuota (USD):', fmt_monto(cuota.get('monto_cuota')))
    add_row('Monto abonado (USD):', fmt_monto(pago.get('monto_usd_abonado')), bold_value=True)
    add_row('Monto abonado (Bs):', fmt_monto(pago.get('monto_bs_abonado')))
    add_row('Tasa BCV (Bs/USD):', fmt_monto(pago.get('tasa_bcv_dia')))
    add_row('Método de pago:', str(pago.get('metodo_pago') or 'TRANSFERENCIA'))
    add_row('Referencia:', str(pago.get('numero_referencia') or ''))
    if pago.get('observaciones'):
        add_row('Observaciones:', str(pago.get('observaciones')))

    doc.add_paragraph()

    # ── Firma / sello ──
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run('_' * 40).font.size = Pt(10)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('Firma del Receptor / Sello')
    run.font.size = Pt(9)
    run.font.color.rgb = _GRIS

    # ── Pie ──
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run('Documento generado por FONPESCA — Este recibo no tiene validez fiscal')
    run.font.size = Pt(8)
    run.font.color.rgb = _GRIS

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()
