"""test_reportes.py — Valida la logica de agregacion de FASE 6 (Reportes).

Parte unitaria, sin BD: se mockea la conexion y se verifican
(1) la estructura de _clasificacion_data (tipo/sub_tipo/programa),
(2) que _resumen_general_data expone el bloque 'programas',
(3) que las consultas usan GREATEST(0,...) (saldos nunca negativos) y
    los fallbacks 'NO CLASIFICADO' / 'NO ESPECIFICADO'.
"""
import sys
import os
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from routes.reportes import _clasificacion_data, _resumen_general_data


def _row(**kw):
    """Fila tipo RealDictRow: dict con acceso por clave."""
    return kw


def _conn_sequential(results):
    """Crea un conn cuya execute() devuelve resultados por orden de llamada.

    results: lista de tuplas (rows_fetchall, row_fetchone). Si se agotan,
    devuelve listas/dicts vacios.
    """
    conn = MagicMock()
    sql_calls = []

    def execute(sql, params=None):
        sql_calls.append(sql)
        idx = len(sql_calls) - 1
        res = MagicMock()
        if idx < len(results):
            rows, one = results[idx]
            res.fetchall.return_value = rows
            res.fetchone.return_value = one
        else:
            res.fetchall.return_value = []
            res.fetchone.return_value = {}
        return res

    conn.execute.side_effect = execute
    conn._sql_calls = sql_calls
    return conn


# ───────────────────────── CLASIFICACION ─────────────────────────

class TestClasificacionData:
    def test_devuelve_lista_de_dicts(self):
        conn = _conn_sequential([(
            [_row(tipo='PESCA FLUVIAL Y MARITIMA', subtipo='PESCA ARTESANAL',
                  programa='PESCA SUSTENTABLE', total_contratos=10,
                  beneficiarios=8, monto_total=5000.0, por_cobrar=1000.0,
                  cuotas_pendientes=5)],
            {},
        )])
        data = _clasificacion_data(conn)
        assert isinstance(data, list)
        assert isinstance(data[0], dict)
        assert data[0]['tipo'] == 'PESCA FLUVIAL Y MARITIMA'
        assert data[0]['subtipo'] == 'PESCA ARTESANAL'
        assert data[0]['programa'] == 'PESCA SUSTENTABLE'
        assert data[0]['total_contratos'] == 10
        assert data[0]['por_cobrar'] == 1000.0

    def test_sql_usa_no_clasificado_y_greatest(self):
        conn = _conn_sequential([([], {})])
        _clasificacion_data(conn)
        sql = conn._sql_calls[0]
        assert 'NO CLASIFICADO' in sql
        assert 'GREATEST(0' in sql
        assert 'TRIM' in sql

    def test_sql_no_clasificado_en_los_tres_campos(self):
        conn = _conn_sequential([([], {})])
        _clasificacion_data(conn)
        sql = conn._sql_calls[0]
        # el fallback 'NO CLASIFICADO' debe aparecer para tipo, subtipo y programa
        assert sql.count('NO CLASIFICADO') >= 3


# ───────────────────────── RESUMEN GENERAL ─────────────────────────

class TestResumenGeneralProgramas:
    def _make_full_conn(self):
        # orden de llamadas en _resumen_general_data:
        # 0=estados_raw, 1=pend, 2=tipos, 3=programas, 4=totales(fetchone), 5=gen_sexo(fetchone)
        # 6=exc(fetchone), 7=exc_pend(fetchone)  [FASE 5]
        return _conn_sequential([
            ([_row(estado='FALCON', total_contratos=5, beneficiarios=4,
                   hombres=3, mujeres=1, reembolsables=2, no_reembolsables=2,
                   donaciones=1, monto_total=3000.0)], {}),
            ([_row(estado='FALCON', cuotas_pendientes=3, por_cobrar=500.0)], {}),
            ([_row(subtipo='PESCA ARTESANAL', total_contratos=5,
                   beneficiarios=4, monto_total=3000.0, por_cobrar=500.0,
                   cuotas_pendientes=3)], {}),
            ([_row(programa='PESCA SUSTENTABLE', total_contratos=5,
                   beneficiarios=4, monto_total=3000.0, por_cobrar=500.0,
                   cuotas_pendientes=3)], {}),
            ([], _row(total_contratos=5, beneficiarios=4, monto_total=3000.0)),
            ([], _row(hombres=3, mujeres=1)),
            ([], _row(total_contratos=2, monto_total=1200.0)),
            ([], _row(por_cobrar=200.0, cuotas_pendientes=2)),
        ])

    def test_incluye_programas(self):
        conn = self._make_full_conn()
        data = _resumen_general_data(conn)
        assert 'programas' in data
        assert data['programas'][0]['programa'] == 'PESCA SUSTENTABLE'

    def test_sql_programas_usa_no_especificado(self):
        conn = self._make_full_conn()
        _resumen_general_data(conn)
        # la 4a llamada (indice 3) es la consulta de programas
        prog_sql = conn._sql_calls[3]
        assert 'AS programa' in prog_sql
        assert 'NO ESPECIFICADO' in prog_sql
        assert 'GREATEST(0' in prog_sql

    def test_totales_sin_saldos_negativos(self):
        conn = self._make_full_conn()
        data = _resumen_general_data(conn)
        assert data['totales']['por_cobrar'] == 500.0
        assert data['totales']['por_cobrar'] >= 0

    def test_incluye_excepcion_ministerial(self):
        conn = self._make_full_conn()
        data = _resumen_general_data(conn)
        assert 'excepcion_ministerial' in data
        exc = data['excepcion_ministerial']
        assert exc['total_contratos'] == 2
        assert exc['monto_total'] == 1200.0
        assert exc['por_cobrar'] == 200.0
        assert exc['cuotas_pendientes'] == 2
        assert exc['por_cobrar'] >= 0

    def test_sql_excepcion_ministerial_filtra_especial(self):
        conn = self._make_full_conn()
        _resumen_general_data(conn)
        # La 7a llamada (indice 6) es la consulta de excepción ministerial
        exc_sql = conn._sql_calls[6]
        assert "origen='ESPECIAL'" in exc_sql
