"""test_recibo.py — FASE 8: recibo DOCX de un abono.

Unitario:
  (1) generar_recibo_docx devuelve bytes DOCX válidos (python-docx los reabre).
  (2) Los montos aparecen en formato venezolano (1.234.567,89).
  (3) fmt_monto aplica el formato correctamente y tolera None.

Integración (contra la BD real si está disponible):
  (4) GET /abonos/<id>/recibo responde 200 con mimetype DOCX y Content-Disposition.
  (5) El DOCX devuelto es abrible con python-docx.
"""
import io
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Fijar DATABASE_URL ANTES de importar módulos que usan db.connection.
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


# ───────────────────────── UNITARIO ─────────────────────────

def _texto_doc(docx_bytes):
    """Extrae todo el texto (párrafos + tablas) de un DOCX en bytes."""
    from docx import Document
    doc = Document(io.BytesIO(docx_bytes))
    partes = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                partes.append(cell.text)
    return "\n".join(partes)


class TestReciboService:
    def _pago(self):
        return {
            'id': 2,
            'cuota_id': 23,
            'monto_bs_abonado': 1994.50,
            'monto_usd_abonado': 25.00,
            'tasa_bcv_dia': 79.78,
            'fecha_pago': '2025-04-16',
            'metodo_pago': 'TRANSFERENCIA',
            'numero_referencia': '735322',
            'observaciones': 'Importado de ABONOS cuota #1',
        }

    def _cuota(self):
        return {
            'id': 23,
            'numero_cuota': 1,
            'fecha_cuota': '2025-04-16',
            'monto_cuota': 500.00,
        }

    def _financiamiento(self):
        return {
            'id': 5,
            'numero_contrato': 'MF-FALCON-001-25',
            'nombre_beneficiario': 'JUAN PEREZ',
            'cedula_beneficiario': 'V-12345678',
            'estado': 'FALCON',
            'municipio': 'CARIRUBANA',
            'conppa': 'CP-01',
            'programa': 'PESCA SUSTENTABLE',
            'monto_total_usd': 1000.00,
        }

    def test_fmt_monto_formato_venezolano(self):
        from services.recibo_service import fmt_monto
        assert fmt_monto(1234567.89) == "1.234.567,89"
        assert fmt_monto(1994.5) == "1.994,50"
        assert fmt_monto(0) == "0,00"
        assert fmt_monto(None) == "0,00"

    def test_generar_recibo_devuelve_docx_valido(self):
        from services.recibo_service import generar_recibo_docx
        docx_bytes = generar_recibo_docx(
            self._pago(), self._cuota(), self._financiamiento()
        )
        assert isinstance(docx_bytes, bytes)
        assert len(docx_bytes) > 1000
        # Debe ser abrible por python-docx (marcador de OOXML).
        from docx import Document
        Document(io.BytesIO(docx_bytes))

    def test_recibo_contiene_montos_formateados(self):
        from services.recibo_service import generar_recibo_docx
        docx_bytes = generar_recibo_docx(
            self._pago(), self._cuota(), self._financiamiento()
        )
        texto = _texto_doc(docx_bytes)
        assert "JUAN PEREZ" in texto
        assert "MF-FALCON-001-25" in texto
        # Monto abonado USD: 25,00 → "25,00"; monto financiado 1000,00 → "1.000,00".
        assert "25,00" in texto
        assert "1.000,00" in texto
        # Fecha de emisión reemplaza la fecha dura de la plantilla.
        assert "16 abr 2025" in texto

    def test_recibo_sin_placeholders_sin_reemplazar(self):
        from services.recibo_service import generar_recibo_docx
        docx_bytes = generar_recibo_docx(
            self._pago(), self._cuota(), self._financiamiento()
        )
        texto = _texto_doc(docx_bytes)
        assert "<<BENEFICIARIO>>" not in texto
        assert "<<ABONO>>" not in texto
        assert "<<ENLACE QR>>" not in texto
        assert "<<" not in texto

    def test_recibo_etiqueta_recibo_nro(self):
        from services.recibo_service import generar_recibo_docx
        docx_bytes = generar_recibo_docx(
            self._pago(), self._cuota(), self._financiamiento()
        )
        texto = _texto_doc(docx_bytes)
        assert "COMPROBANTE DE PAGO" in texto
        assert "RECIBO N" in texto

    def test_recibo_tolerante_a_datos_faltantes(self):
        from services.recibo_service import generar_recibo_docx
        docx_bytes = generar_recibo_docx({}, {}, {})
        assert isinstance(docx_bytes, bytes)
        from docx import Document
        Document(io.BytesIO(docx_bytes))


# ───────────────────────── INTEGRACIÓN ─────────────────────────

@pytest.fixture()
def client():
    """App Flask con pagos_bp, login_required sin efecto."""
    sys.modules.pop("routes.pagos", None)
    with __import__("unittest.mock").mock.patch("utils.security.login_required", lambda f: f):
        import flask
        from routes.pagos import pagos_bp
        app = flask.Flask(__name__)
        app.register_blueprint(pagos_bp, url_prefix="/fonpesca/api")
        from db.connection import close_db
        app.teardown_appcontext(close_db)
        yield app.test_client()
    sys.modules.pop("routes.pagos", None)


def _primer_abono():
    """Devuelve un id de abono existente o None."""
    try:
        c = psycopg2.connect(
            host="localhost", port=5432, dbname="fonpesca",
            user="postgres", password="admin123", connect_timeout=2,
        )
        cur = c.cursor()
        cur.execute("SELECT id FROM pagos_detallados WHERE id IS NOT NULL ORDER BY id LIMIT 1")
        row = cur.fetchone()
        c.close()
        return row[0] if row else None
    except Exception:
        return None


@pytest.mark.skipif(not _bd_disponible() or _primer_abono() is None,
                    reason="BD no disponible o sin abonos")
class TestReciboEndpoint:
    def test_endpoint_devuelve_docx(self, client):
        abono_id = _primer_abono()
        r = client.get(f"/fonpesca/api/abonos/{abono_id}/recibo")
        assert r.status_code == 200
        assert r.mimetype == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        assert "attachment" in r.headers.get("Content-Disposition", "")
        assert "COMPROBANTE_" in r.headers.get("Content-Disposition", "")
        assert len(r.data) > 1000

    def test_endpoint_docx_abrible(self, client):
        abono_id = _primer_abono()
        r = client.get(f"/fonpesca/api/abonos/{abono_id}/recibo")
        from docx import Document
        Document(io.BytesIO(r.data))

    def test_endpoint_404_si_no_existe(self, client):
        r = client.get("/fonpesca/api/abonos/999999999/recibo")
        assert r.status_code == 404
        assert "error" in r.get_json()

    def test_post_abono_devuelve_recibo_url(self):
        """Al registrar un abono, la respuesta incluye recibo_id y recibo_url."""
        import sys
        import unittest.mock as mock
        with mock.patch("utils.security.login_required", lambda f: f), \
             mock.patch("utils.security.require_perm", lambda p: (lambda f: f)), \
             mock.patch("utils.security.log_action"), \
             mock.patch(
                 "services.payment_service.registrar_abono_service",
                 return_value=(
                     {'ok': True, 'monto_usd': 25.0, 'cuotas_afectadas': 1,
                      'pago_id': 2, 'log_msg': 'test'}, None, None
                 )
             ):
            sys.modules.pop("routes.pagos", None)
            import flask
            from routes.pagos import pagos_bp
            app = flask.Flask(__name__)
            app.register_blueprint(pagos_bp, url_prefix="/fonpesca/api")
            from db.connection import close_db
            app.teardown_appcontext(close_db)
            c = app.test_client()
            r = c.post("/fonpesca/api/abonos", json={
                "cuota_id": 1, "monto_bs_abonado": 1000, "tasa_bcv_dia": 40
            })
            assert r.status_code == 200
            d = r.get_json()
            assert d["recibo_id"] == 2
            assert d["recibo_url"] == "/fonpesca/api/abonos/2/recibo"
        sys.modules.pop("routes.pagos", None)
