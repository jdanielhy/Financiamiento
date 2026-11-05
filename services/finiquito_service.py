"""Genera finiquito DOCX a partir de la plantilla (implementación única)."""

import io
import os
from datetime import datetime
from docx import Document

_TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                         'FORMATO FINIQUITO 2026.docx')

_MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
          'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']


def _fmt_monto(val):
    """Formatea monto en formato venezolano: 1.234.567,89."""
    if val is None:
        val = 0.0
    return f'{val:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _resolver_plantilla(template_path=None, app_root_path=None):
    """Resuelve la ruta de la plantilla: arg > env PLANTILLA_FINIQUITO > default."""
    if template_path:
        return template_path
    env_path = os.environ.get('PLANTILLA_FINIQUITO')
    if env_path and os.path.isabs(env_path):
        return env_path
    if env_path and app_root_path:
        return os.path.join(app_root_path, env_path)
    return _TEMPLATE


def generar_finiquito_docx(financiamiento: dict, template_path=None, app_root_path=None) -> bytes:
    """Rellena la plantilla DOCX y devuelve los bytes del documento.

    Implementación única: reemplaza placeholders en párrafos y tablas.
    Orden de reemplazo longest-first para no corromper placeholders anidados
    (XXXXXX antes que XXXXX antes que XXXX).
    """
    docx_path = _resolver_plantilla(template_path, app_root_path)
    doc = Document(docx_path)

    now = datetime.now()
    mes_actual = _MESES[now.month - 1]
    anio_actual = str(now.year)
    cedula_fmt = str(financiamiento.get('cedula_beneficiario') or '')
    monto_fmt = _fmt_monto(financiamiento.get('monto_total_usd'))

    # Párrafos: primero los placeholders más largos (7, 6, 5, 4 X's)
    for p in doc.paragraphs:
        if 'xxxxxxxx' in p.text:
            p.text = p.text.replace('xxxxxxxx', str(financiamiento.get('numero_contrato') or ''))
        if 'XXXXXXX' in p.text:
            p.text = p.text.replace('XXXXXXX', str(financiamiento.get('nombre_beneficiario') or ''))
        if 'XX XXX XXX' in p.text:
            p.text = p.text.replace('XX XXX XXX', cedula_fmt)
        if 'XXXXXX' in p.text:
            p.text = p.text.replace('XXXXXX', str(financiamiento.get('estado') or ''))
        if 'XXXXX' in p.text:
            p.text = p.text.replace('XXXXX', mes_actual)
        if 'XXXX' in p.text:
            p.text = p.text.replace('XXXX', anio_actual)

    # Tablas
    for t in doc.tables:
        for r in t.rows:
            for i, c in enumerate(r.cells):
                if 'XXXXXX' in c.text:
                    c.text = c.text.replace('XXXXXX', str(financiamiento.get('sub_tipo_financiamiento') or ''))
                elif 'XXXX' in c.text:
                    if i == 0:
                        c.text = c.text.replace('XXXX', str(financiamiento.get('programa') or ''))
                    elif i == 2:
                        c.text = c.text.replace('XXXX', monto_fmt)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()
