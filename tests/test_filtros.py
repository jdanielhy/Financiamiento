"""test_filtros.py — FASE 7: filtros de clasificación/dominio.

Integración contra la BD real (si está disponible):
  (1) GET /financiamientos/filtros devuelve valores distintos no vacíos.
  (2) El listado de financiamientos filtra por tipo_contrato/origen/
      tipo_financiamiento/sub_tipo_financiamiento/programa.
  (3) /cuotas/pendientes filtra por origen/programa (Recuperación y Motores).

Se patchea login_required antes de importar los blueprints para que los
endpoints sean accesibles sin sesión. La BD se usa en modo solo-lectura
(no se inserta ni modifica nada).
"""
import os
import re
import sys

import pytest
from unittest.mock import patch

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


@pytest.fixture()
def client():
    """App Flask con financiamientos_bp + pagos_bp, login_required sin efecto."""
    # Garantizar import fresco bajo el patch (login_required = identidad).
    sys.modules.pop("routes.financiamientos", None)
    sys.modules.pop("routes.pagos", None)
    with patch("utils.security.login_required", lambda f: f):
        import flask
        from routes.financiamientos import financiamientos_bp
        from routes.pagos import pagos_bp

        app = flask.Flask(__name__)
        app.register_blueprint(financiamientos_bp, url_prefix="/fonpesca/api/financiamientos")
        app.register_blueprint(pagos_bp, url_prefix="/fonpesca/api")
        # CRÍTICO: sin este teardown las conexiones no vuelven al pool y se agota.
        from db.connection import close_db
        app.teardown_appcontext(close_db)
        yield app.test_client()
    # Limpiar para no dejar los blueprints con login_required parcheado en sys.modules.
    sys.modules.pop("routes.financiamientos", None)
    sys.modules.pop("routes.pagos", None)


@pytest.mark.skipif(not _bd_disponible(), reason="BD no disponible")
class TestEndpointsFiltros:
    def test_filtros_endpoint_estructura(self, client):
        r = client.get("/fonpesca/api/financiamientos/filtros")
        assert r.status_code == 200
        d = r.get_json()
        for key in ("tipos_contrato", "origenes", "tipos_financiamiento",
                    "sub_tipos_financiamiento", "programas"):
            assert key in d, f"Falta la clave {key}"
            assert isinstance(d[key], list)

    def test_filtros_endpoint_valores_no_vacios(self, client):
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        # La BD real tiene datos de clasificación (FASE 4) y dominio.
        assert len(d["tipos_contrato"]) > 0
        assert len(d["origenes"]) > 0
        assert len(d["tipos_financiamiento"]) > 0
        # El fallback 'NO CLASIFICADO' de FASE 4 vive en los campos de
        # clasificación (tipo_financiamiento / sub_tipo / programa), no en
        # tipo_contrato (que guarda COLECTIVO, INDIVIDUAL, etc.).
        clasificacion_vals = (
            d["tipos_financiamiento"] + d["sub_tipos_financiamiento"] + d["programas"]
        )
        assert "NO CLASIFICADO" in clasificacion_vals

    def test_filtros_no_duplicados(self, client):
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        for key in ("tipos_contrato", "origenes", "tipos_financiamiento",
                    "sub_tipos_financiamiento", "programas"):
            vals = d[key]
            assert len(vals) == len(set(vals)), f"Duplicados en {key}"

    def test_listado_filtra_por_origen(self, client):
        # Tomar un origen real del endpoint de filtros
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        origen = d["origenes"][0]
        r = client.get(f"/fonpesca/api/financiamientos?origen={origen}&per_page=200")
        assert r.status_code == 200
        data = r.get_json()
        assert "data" in data
        for row in data["data"]:
            assert row.get("origen") == origen

    def test_listado_filtra_por_tipo_contrato(self, client):
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        tipo = d["tipos_contrato"][0]
        r = client.get(f"/fonpesca/api/financiamientos?tipo_contrato={tipo}&per_page=200")
        data = r.get_json()
        for row in data["data"]:
            assert row.get("tipo_contrato") == tipo

    def test_listado_filtra_por_programa(self, client):
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        programa = d["programas"][0]
        r = client.get(f"/fonpesca/api/financiamientos?programa={programa}&per_page=200")
        data = r.get_json()
        for row in data["data"]:
            assert row.get("programa") == programa

    def test_listado_sin_filtros_devuelve_total(self, client):
        r = client.get("/fonpesca/api/financiamientos?per_page=5")
        data = r.get_json()
        assert "total" in data
        assert data["total"] > 0
        assert len(data["data"]) <= 5

    def test_listado_filtra_excepcion_ministerial(self, client):
        # FASE 5: excepción ministerial = origen 'ESPECIAL' (flag derivado).
        r = client.get("/fonpesca/api/financiamientos?excepcion_ministerial=true&per_page=200")
        data = r.get_json()
        assert data["total"] > 0, "La BD debe tener al menos una excepción ministerial (origen ESPECIAL)"
        for row in data["data"]:
            assert row.get("origen") == "ESPECIAL"
            assert row.get("es_excepcion_ministerial") is True

    def test_listado_no_excepcion_ministerial(self, client):
        r = client.get("/fonpesca/api/financiamientos?excepcion_ministerial=false&per_page=200")
        data = r.get_json()
        assert data["total"] > 0
        for row in data["data"]:
            assert row.get("origen") != "ESPECIAL"
            assert row.get("es_excepcion_ministerial") is False

    @staticmethod
    def _first_nonempty(client, field, values, motores):
        """Primer valor de filtro con al menos una fila en recuperación."""
        for v in values:
            rows = client.get(
                f"/fonpesca/api/cuotas/pendientes?{field}={v}&motores={str(motores).lower()}"
            ).get_json()
            if rows:
                return v, rows
        return None, []

    def test_cuotas_pendientes_filtra_por_origen(self, client):
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        origen, filtered = self._first_nonempty(client, "origen", d["origenes"], motores=False)
        assert origen is not None, "Ningún origen tiene filas en recuperación"
        all_rows = client.get("/fonpesca/api/cuotas/pendientes").get_json()
        all_ids = {r["financiamiento_id"] for r in all_rows}
        filtered_ids = {row["financiamiento_id"] for row in filtered}
        assert filtered_ids, "El filtro de origen devolvió 0 filas para un origen con datos"
        assert filtered_ids.issubset(all_ids), (
            "El filtro de origen devolvió financiamientos fuera del universo completo"
        )

    def test_cuotas_pendientes_filtra_por_programa(self, client):
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        programa, filtered = self._first_nonempty(client, "programa", d["programas"], motores=False)
        assert programa is not None, "Ningún programa tiene filas en recuperación"
        all_rows = client.get("/fonpesca/api/cuotas/pendientes").get_json()
        all_ids = {r["financiamiento_id"] for r in all_rows}
        filtered_ids = {row["financiamiento_id"] for row in filtered}
        assert filtered_ids, "El filtro de programa devolvió 0 filas para un programa con datos"
        assert filtered_ids.issubset(all_ids)

    def test_cuotas_pendientes_filtra_por_origen_motores(self, client):
        d = client.get("/fonpesca/api/financiamientos/filtros").get_json()
        origen, filtered = self._first_nonempty(client, "origen", d["origenes"], motores=True)
        assert origen is not None, "Ningún origen tiene filas de motores"
        all_rows = client.get("/fonpesca/api/cuotas/pendientes?motores=true").get_json()
        all_ids = {r["financiamiento_id"] for r in all_rows}
        filtered_ids = {row["financiamiento_id"] for row in filtered}
        assert filtered_ids, "El filtro de origen en motores devolvió 0 filas"
        assert filtered_ids.issubset(all_ids)
