"""test_consolidado.py — FASE 10: reporte unificado de las 3 fuentes.

Unitario:
  (1) build_consolidado_query genera UNION ALL de las 3 fuentes.
  (2) Usa GREATEST(0, ...) para evitar saldos negativos.
  (3) Filtros (estado/fuente/programa/q) se reflejan en la cláusula WHERE.

Integración (BD real):
  (4) GET /reporte/consolidado devuelve data + resumen con montos >= 0.
  (5) GET /reporte/consolidado?fuente=X filtra por fuente.
  (6) GET /reporte/consolidado/excel devuelve un .xlsx.
"""
import io
import os
import re
import sys
from urllib.parse import quote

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


# ───────────────────────── UNITARIO ─────────────────────────

class TestBuildConsolidadoQuery:
    def test_incluye_las_tres_fuentes(self):
        from db.queries import build_consolidado_query
        sql, params = build_consolidado_query()
        assert 'FINANCIAMIENTOS' in sql
        assert 'ACTIVIDADES CONEXAS' in sql
        assert 'RENOV PARQUE MOTOR' in sql
        assert 'UNION ALL' in sql
        assert params == []

    def test_usa_greatest_para_evitar_negativos(self):
        from db.queries import build_consolidado_query
        sql, _ = build_consolidado_query()
        assert 'GREATEST(0' in sql

    def test_filtro_estado(self):
        from db.queries import build_consolidado_query
        sql, params = build_consolidado_query(estado='FALCON')
        assert 'WHERE' in sql
        assert 't.estado=%s' in sql
        assert params == ['FALCON']

    def test_filtro_fuente(self):
        from db.queries import build_consolidado_query
        sql, params = build_consolidado_query(fuente='ACTIVIDADES CONEXAS')
        assert 't.fuente=%s' in sql
        assert params == ['ACTIVIDADES CONEXAS']

    def test_filtro_q(self):
        from db.queries import build_consolidado_query
        sql, params = build_consolidado_query(q='JUAN')
        assert 't.beneficiario LIKE %s' in sql
        assert params == ['%JUAN%', '%JUAN%', '%JUAN%']

    def test_filtro_programa(self):
        from db.queries import build_consolidado_query
        sql, params = build_consolidado_query(programa='PESCA SUSTENTABLE')
        assert 't.programa=%s' in sql
        assert params == ['PESCA SUSTENTABLE']

    def test_fuente_invalida_se_ignora(self):
        from db.queries import build_consolidado_query
        sql, params = build_consolidado_query(fuente='INVENTADA')
        assert 't.fuente=%s' not in sql
        assert params == []


# ───────────────────────── INTEGRACIÓN ─────────────────────────

def _conteo(tabla):
    try:
        c = psycopg2.connect(
            host="localhost", port=5432, dbname="fonpesca",
            user="postgres", password="admin123", connect_timeout=2,
        )
        cur = c.cursor()
        cur.execute(f"SELECT COUNT(*) FROM {tabla}")
        n = cur.fetchone()[0]
        c.close()
        return n
    except Exception:
        return 0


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


@pytest.mark.skipif(
    not _bd_disponible()
    or _conteo('financiamientos') == 0
    or _conteo('actividades_conexas') == 0
    or _conteo('renov_parque_motor') == 0,
    reason="BD no disponible o alguna fuente sin datos",
)
class TestConsolidadoEndpoint:
    def test_endpoint_devuelve_datos_y_resumen(self, client):
        r = client.get("/fonpesca/api/reporte/consolidado")
        assert r.status_code == 200
        d = r.get_json()
        assert "data" in d
        assert "resumen" in d
        assert len(d["data"]) > 0
        # Las 3 fuentes están presentes.
        fuentes = {row["fuente"] for row in d["data"]}
        assert {"FINANCIAMIENTOS", "ACTIVIDADES CONEXAS", "RENOV PARQUE MOTOR"} <= fuentes
        # Montos normalizados a float y sin negativos.
        for row in d["data"]:
            assert isinstance(row["monto_financiado_usd"], float)
            assert row["monto_financiado_usd"] >= 0
            assert row["total_abonado_usd"] >= 0
            assert row["deuda_total_usd"] >= 0
        assert d["resumen"]["total_financiado"] >= 0
        assert d["resumen"]["total_deuda"] >= 0

    def test_endpoint_filtra_por_fuente(self, client):
        fuente = "ACTIVIDADES CONEXAS"
        r = client.get(f"/fonpesca/api/reporte/consolidado?fuente={quote(fuente)}")
        assert r.status_code == 200
        d = r.get_json()
        assert len(d["data"]) > 0
        for row in d["data"]:
            assert row["fuente"] == fuente

    def test_endpoint_excel(self, client):
        r = client.get("/fonpesca/api/reporte/consolidado/excel")
        assert r.status_code == 200
        assert r.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert len(r.data) > 1000
        # Verifica que es un .xlsx (marcador ZIP).
        assert r.data[:2] == b'PK'
