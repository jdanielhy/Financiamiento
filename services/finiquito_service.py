"""Genera finiquito DOCX a partir de la plantilla."""

import io
import os
from datetime import date
from docx import Document


_TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                         'FORMATO FINIQUITO 2026.docx')


def _fmt_usd(val):
    if val is None:
        return '0.00'
    return f'{val:,.2f}'


def generar_finiquito_docx(financiamiento: dict) -> bytes:
    """Rellena la plantilla DOCX y devuelve los bytes del documento."""
    doc = Document(_TEMPLATE)

    numero = financiamiento.get('numero_contrato', 'S/N')
    nombre = financiamiento.get('nombre_beneficiario', 'N/D')
    cedula = financiamiento.get('cedula_beneficiario', 'N/D')
    estado = financiamiento.get('estado', 'N/D')
    monto = _fmt_usd(financiamiento.get('monto_total_usd'))
    MESES = {1: 'enero', 2: 'febrero', 3: 'marzo', 4: 'abril', 5: 'mayo', 6: 'junio',
             7: 'julio', 8: 'agosto', 9: 'septiembre', 10: 'octubre', 11: 'noviembre', 12: 'diciembre'}
    mes_nombre = MESES[date.today().month]
    anio = date.today().strftime('%Y')
    fecha_str = date.today().strftime('%d/%m/%Y')

    for p in doc.paragraphs:
        if 'FINIQUITO' in p.text and 'xxxxxxxx' in p.text:
            for run in p.runs:
                run.text = run.text.replace('xxxxxxxx', str(numero))
        if 'XXXXXXX' in p.text and 'C' in p.text:
            new_text = p.text.replace('XXXXXXX', nombre)
            new_text = new_text.replace('V- XX XXX XXX', f'V- {cedula}')
            new_text = new_text.replace('XXXXXX', estado)
            for run in p.runs:
                run.text = ''
            p.runs[0].text = new_text
        if 'de XXXXX' in p.text and 'de XXXX' in p.text:
            for run in p.runs:
                run.text = run.text.replace('XXXXX', mes_nombre).replace('XXXX', anio)

    if doc.tables:
        table = doc.tables[0]
        if len(table.rows) > 1:
            row = table.rows[1]
            cells = row.cells
            programa = financiamiento.get('programa', 'FONPESCA')
            tipo_fin = financiamiento.get('sub_tipo_financiamiento') or financiamiento.get('tipo_financiamiento') or financiamiento.get('modalidad', 'N/D')
            cells[0].text = f'\n{programa}\n'
            cells[1].text = f'\n{tipo_fin}\n'
            cells[2].text = f'\n{monto}\n'

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()
