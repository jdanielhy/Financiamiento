"""Genera el COMPROBANTE DE PAGO digital desde la plantilla oficial.

FASE 12: el recibo se construye desde la plantilla DOCX aprobada por el
usuario (``FORMATO COMPROBANTE DIGITAL.docx``) reemplazando los placeholders
``<<...>>``. Cada placeholder vive en un run independiente, por lo que el
reemplazo es a nivel de run (preserva el formato original de la plantilla).

La plantilla se ubica en la raíz del proyecto; si no existe se lanza un
``RuntimeError`` claro (mejor fallar alto que emitir un formato incorrecto).
"""

import io
import os
import re
from datetime import datetime

from docx import Document
from docx.shared import Pt, Inches

_MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
          'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
_MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun',
                 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']

_TEMPLATE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'FORMATO COMPROBANTE DIGITAL.docx'
)

# Patrón de la fecha dura embebida en la plantilla (p. ej. "23 oct 2026").
_DATE_RE = re.compile(r'^\s*\d{1,2} [A-Za-z]{3} \d{4}\s*$')

_QR_PLACEHOLDER = '<<ENLACE QR>>'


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


def _fecha_corta(fecha_str):
    """'2026-10-28' -> '28 oct 2026' (formato de la plantilla)."""
    if not fecha_str:
        return ''
    s = str(fecha_str)[:10]
    try:
        dt = datetime.strptime(s, '%Y-%m-%d')
        return f"{dt.day} {_MESES_CORTOS[dt.month - 1]} {dt.year}"
    except ValueError:
        return s


def _iter_paragraphs(doc):
    """Itera todos los párrafos (cuerpo, tablas, encabezados y pies)."""
    for p in doc.paragraphs:
        yield p
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    yield p
    for section in doc.sections:
        for hf in (section.header, section.footer):
            for p in hf.paragraphs:
                yield p
            for t in hf.tables:
                for row in t.rows:
                    for cell in row.cells:
                        for p in cell.paragraphs:
                            yield p


def _reemplazar_placeholders(doc, replacements):
    """Reemplaza placeholders en cada run (preserva formato por run)."""
    for p in _iter_paragraphs(doc):
        for run in p.runs:
            txt = run.text
            if not txt:
                continue
            new = txt
            for key, val in replacements.items():
                new = new.replace(key, val)
            if new != txt:
                run.text = new


def _reemplazar_fecha(doc, fecha_corta):
    """Reemplaza la fecha dura de la plantilla por la fecha real de emisión."""
    if not fecha_corta:
        return
    for p in _iter_paragraphs(doc):
        for run in p.runs:
            if _DATE_RE.match(run.text):
                run.text = fecha_corta


def _insertar_qr(doc, enlace_qr):
    """Genera el QR y lo inserta en el run que contiene <<ENLACE QR>>.

    Retorna True si logró insertar la imagen (consume el placeholder).
    """
    try:
        import qrcode
    except ImportError:
        return False
    try:
        img = qrcode.make(enlace_qr or 'FONPESCA')
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        qr_bytes = buf.getvalue()
    except Exception:
        return False
    for p in _iter_paragraphs(doc):
        for run in p.runs:
            if _QR_PLACEHOLDER in run.text:
                run.text = ''
                run.add_picture(io.BytesIO(qr_bytes), width=Inches(1.1))
                return True
    return False


def generar_recibo_docx(pago: dict, cuota: dict, financiamiento: dict,
                        contexto: dict = None) -> bytes:
    """Genera el comprobante digital y devuelve los bytes DOCX.

    pago: fila de pagos_detallados (id, monto_usd_abonado, fecha_pago,
          metodo_pago, numero_referencia, observaciones, ...).
    cuota: fila de cuotas (numero_cuota, monto_cuota, ...).
    financiamiento: fila de financiamientos (numero_contrato,
          nombre_beneficiario, cedula_beneficiario, monto_total_usd, ...).
    contexto: dict opcional con valores calculados por la ruta:
          total_abonado_usd, saldo_usd, telefono, serial_modelo, banco,
          concepto, enlace_qr, nro_recibo, fecha_emision.
    """
    if not os.path.exists(_TEMPLATE):
        raise RuntimeError(
            f'Plantilla de comprobante no encontrada: {_TEMPLATE}'
        )

    pago = pago or {}
    cuota = cuota or {}
    fin = financiamiento or {}
    contexto = contexto or {}

    monto_fin = fin.get('monto_total_usd') or 0
    total_abonado = contexto.get('total_abonado_usd', 0) or 0
    saldo = contexto.get('saldo_usd', 0) or 0
    nro_recibo = contexto.get('nro_recibo') or pago.get('id') or ''
    fecha_emision = contexto.get('fecha_emision') or _fecha_corta(pago.get('fecha_pago'))

    serial_modelo = contexto.get('serial_modelo') or fin.get('serial_insumo') or '—'
    concepto = (contexto.get('concepto') or pago.get('observaciones')
                or (f"Abono a la cuota N° {cuota.get('numero_cuota')}"
                    if cuota.get('numero_cuota') else 'Abono a financiamiento'))
    enlace_qr = contexto.get('enlace_qr') or f'FONPESCA-RECIBO-{nro_recibo}'

    replacements = {
        '<<N° RECIBO>>': str(nro_recibo),
        '<<BENEFICIARIO>>': str(fin.get('nombre_beneficiario') or ''),
        '<<CÉDULA>>': str(fin.get('cedula_beneficiario') or ''),
        '<<N° DE CONTRATO>>': str(fin.get('numero_contrato') or ''),
        '<<SERIAL/MODELO MOTOR>>': str(serial_modelo),
        '<<MONTO FINANCIADO>>': fmt_monto(monto_fin),
        '<<ABONO>>': fmt_monto(pago.get('monto_usd_abonado')),
        '<<ABONOS TOTAL EN USD>>': fmt_monto(total_abonado),
        '<<SALDO>>': fmt_monto(saldo),
        '<<MÉTODO DE PAGO>>': str(pago.get('metodo_pago') or '—'),
        '<<REFERENCIA ABONO>>': str(pago.get('numero_referencia') or '—'),
        '<<BANCO>>': str(contexto.get('banco') or '—'),
        '<<TELÉFONO>>': str(contexto.get('telefono') or '—'),
        '<<CONCEPTO PAGO>>': str(concepto),
    }

    doc = Document(_TEMPLATE)

    # Reemplazar texto (todos menos el QR).
    _reemplazar_placeholders(doc, replacements)
    # Reemplazar la fecha dura de la plantilla por la fecha real.
    _reemplazar_fecha(doc, fecha_emision)
    # Insertar QR; si falla, dejar la URL como texto para no perder el dato.
    if not _insertar_qr(doc, enlace_qr):
        _reemplazar_placeholders(doc, {_QR_PLACEHOLDER: str(enlace_qr)})

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()
