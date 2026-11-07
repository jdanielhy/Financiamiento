"""test_mailmerge.py — FASE 9: mail-merge (DOCX combinado con salto de página).

Unitario:
  (1) combinar_docx combina 2+ documentos con salto de página entre ellos.
  (2) generar_mailmerge_docx genera un doc por registro (finiquito) y combina.
  (3) Entradas vacías lanzan ValueError.

Integración (BD real):
  (4) POST /reporte/mailmerge devuelve DOCX con N documentos combinados.
  (5) Validaciones: lista vacía → 400, id inválido → 400, sin resultados → 404.
"""
import io
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_TEST_DB_URL = "postgresql://postgres:admin123@localhost:5432/fonpesca"
os.environ.setdefault("DATABASE_URL", _TEST_DB_URL)

import psycopg2  # noqa: E402


def _bd_disponible():
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", _TEST_DB_URL)
    if not m:
        return False
    try:
        c = psycopg2.connect(
            host=m.group(4), port=int(m.group(5)), dbname=m.group(6),
            user=m.group(2), password=m.group(3), connect_timeout=2,
        )
        c.close()
        return True
    except Exception:
        return False


def _registro(nombre, cedula, nro):
    return {
        'id': nro,
        'numero_contrato': f'MF-FALCON-{nro:03d}-25',
        'nombre_beneficiario': nombre,
        'cedula_beneficiario': cedula,
        'estado': 'FALCON',
        'municipio': 'CARIRUBANA',
        'programa': 'PESCA SUSTENTABLE',
        'sub_tipo_financiamiento': 'ARTESANAL',
        'monto_total_usd': 1000.00,
    }


def _texto_doc(docx_bytes):
    from docx import Document
    doc = Document(io.BytesIO(docx_bytes))
    partes = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                partes.append(cell.text)
    return "\n".join(partes)


def _contar_saltos_pagina(docx_bytes):
    """Cuenta <w:br w:type='page'/> en el XML del body."""
    from docx import Document
    doc = Document(io.BytesIO(docx_bytes))
    xml = doc.element.body.xml
    return xml.count('w:type="page"')


# ───────────────────────── UNITARIO ─────────────────────────

class TestCombinarDocx:
    def test_combinar_dos_docs_con_salto(self):
        from services.finiquito_service import generar_finiquito_docx
        from services.mailmerge_service import combinar_docx
        a = generar_finiquito_docx(_registro('ALFA', 'V-1', 1))
        b = generar_finiquito_docx(_registro('BETA', 'V-2', 2))
        combinado = combinar_docx([a, b])
        assert isinstance(combinado, bytes)
        from docx import Document
        Document(io.BytesIO(combinado))  # abrible
        texto = _texto_doc(combinado)
        assert 'ALFA' in texto
        assert 'BETA' in texto
        assert _contar_saltos_pagina(combinado) == 1

    def test_combinar_un_doc_sin_salto(self):
        from services.finiquito_service import generar_finiquito_docx
        from services.mailmerge_service import combinar_docx
        a = generar_finiquito_docx(_registro('ALFA', 'V-1', 1))
        combinado = combinar_docx([a])
        assert _contar_saltos_pagina(combinado) == 0
        assert 'ALFA' in _texto_doc(combinado)

    def test_combinar_vacio_lanza(self):
        from services.mailmerge_service import combinar_docx
        with pytest.raises(ValueError):
            combinar_docx([])


class TestMailmergeService:
    def test_genera_doc_por_registro(self):
        from services.mailmerge_service import generar_mailmerge_docx
        registros = [
            _registro('JUAN', 'V-11', 11),
            _registro('MARIA', 'V-12', 12),
            _registro('PEDRO', 'V-13', 13),
        ]
        docx_bytes = generar_mailmerge_docx(registros)
        texto = _texto_doc(docx_bytes)
        for r in registros:
            assert r['nombre_beneficiario'] in texto
        assert _contar_saltos_pagina(docx_bytes) == 2  # 3 docs → 2 saltos

    def test_registros_vacios_lanza(self):
        from services.mailmerge_service import generar_mailmerge_docx
        with pytest.raises(ValueError):
            generar_mailmerge_docx([])


# ───────────────────────── INTEGRACIÓN ─────────────────────────

def _primeros_financiamientos(n=2):
    try:
        c = psycopg2.connect(
            host="localhost", port=5432, dbname="fonpesca",
            user="postgres", password="admin123", connect_timeout=2,
        )
        cur = c.cursor()
        cur.execute("SELECT id FROM financiamientos ORDER BY id LIMIT %s", (n,))
        ids = [r[0] for r in cur.fetchall()]
        c.close()
        return ids
    except Exception:
        return []


@pytest.fixture()
def client():
    sys.modules.pop("routes.reportes", None)
    from unittest.mock import patch
    with patch("utils.security.login_required", lambda f: f):
        import flask
        from routes.reportes import reportes_bp
        app = flask.Flask(__name__)
        app.register_blueprint(reportes_bp, url_prefix="/fonpesca/api")
        from db.connection import close_db
        app.teardown_appcontext(close_db)
        yield app.test_client()
    sys.modules.pop("routes.reportes", None)


@pytest.mark.skipif(not _bd_disponible() or len(_primeros_financiamientos(2)) < 2,
                    reason="BD no disponible o sin suficientes financiamientos")
class TestMailmergeEndpoint:
    def test_endpoint_devuelve_docx_combinado(self, client):
        ids = _primeros_financiamientos(2)
        r = client.post("/fonpesca/api/reporte/mailmerge", json={"financiamiento_ids": ids})
        assert r.status_code == 200
        assert r.mimetype == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        assert "attachment" in r.headers.get("Content-Disposition", "")
        assert len(r.data) > 1000
        from docx import Document
        Document(io.BytesIO(r.data))
        # 2 contratos → al menos 1 salto de página.
        assert _contar_saltos_pagina(r.data) >= 1

    def test_endpoint_lista_vacia_400(self, client):
        r = client.post("/fonpesca/api/reporte/mailmerge", json={"financiamiento_ids": []})
        assert r.status_code == 400

    def test_endpoint_id_invalido_400(self, client):
        r = client.post("/fonpesca/api/reporte/mailmerge", json={"financiamiento_ids": ["abc"]})
        assert r.status_code == 400

    def test_endpoint_sin_resultados_404(self, client):
        r = client.post("/fonpesca/api/reporte/mailmerge", json={"financiamiento_ids": [99999999]})
        assert r.status_code == 404

    def test_endpoint_por_filtros_estado(self, client):
        # Selección server-side por estado (FASE 9).
        r = client.post(
            "/fonpesca/api/reporte/mailmerge",
            json={"estado": "FALCON", "limite": 10},
        )
        assert r.status_code == 200
        assert r.mimetype == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        assert len(r.data) > 1000

    def test_endpoint_por_filtros_sin_resultados_404(self, client):
        r = client.post(
            "/fonpesca/api/reporte/mailmerge",
            json={"estado": "ESTADO_INEXISTENTE"},
        )
        assert r.status_code == 404
