"""Genera DOCX combinado (mail-merge) a partir de la plantilla de finiquito.

FASE 9: permite generar un documento por cada registro y combinarlos en un
único DOCX con salto de página entre ellos. No depende de dependencias
externas (docxcompose); usa clonado del XML del body.

Cada registro es un dict de financiamiento (las mismas claves que consume
generar_finiquito_docx).
"""

import copy
import io

from docx import Document
from docx.enum.text import WD_BREAK
from docx.oxml.ns import qn

from services.finiquito_service import generar_finiquito_docx

_MIMETYPE_DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def combinar_docx(lista_bytes: list) -> bytes:
    """Combina varios DOCX (bytes) en uno solo con salto de página entre ellos.

    Toma el primero como base y anexa el contenido de los siguientes,
    insertando un salto de página antes de cada bloque. El <w:sectPr> del
    documento base se conserva al final.
    """
    if not lista_bytes:
        raise ValueError('No hay documentos para combinar')

    base = Document(io.BytesIO(lista_bytes[0]))
    base_body = base.element.body
    sectPr = base_body.find(qn('w:sectPr'))

    for next_bytes in lista_bytes[1:]:
        sub = Document(io.BytesIO(next_bytes))

        # Salto de página entre documentos.
        p = base.add_paragraph()
        p.add_run().add_break(WD_BREAK.PAGE)

        # Clonar el contenido del siguiente documento (sin su sectPr) e
        # insertarlo antes del sectPr del documento base para conservar el
        # orden y la estructura de secciones.
        for child in list(sub.element.body):
            if child.tag == qn('w:sectPr'):
                continue
            clon = copy.deepcopy(child)
            if sectPr is not None:
                sectPr.addprevious(clon)
            else:
                base_body.append(clon)

    buf = io.BytesIO()
    base.save(buf)
    buf.seek(0)
    return buf.getvalue()


def generar_mailmerge_docx(registros: list, template_path=None,
                           app_root_path=None) -> bytes:
    """Genera un DOCX combinado con un documento (finiquito) por registro.

    registros: lista de dicts de financiamiento. Si está vacía, lanza
    ValueError. Cada documento se genera reutilizando la plantilla de
    finiquito.
    """
    if not registros:
        raise ValueError('Se requiere al menos un registro para el mail-merge')

    docs = [
        generar_finiquito_docx(
            r, template_path=template_path, app_root_path=app_root_path
        )
        for r in registros
    ]
    return combinar_docx(docs)
