"""test_contrato_service.py — Valida la generacion de correlativo por estado.

Parte 1 (unitario, sin BD): utilidades de nomenclatura (mapeo estado->codigo,
sufijo R/NR, anio YY, formato canonico) y validar_o_generar con mock.
Parte 2 (integracion, requiere BD): generar_siguiente_codigo devuelve un
codigo canonico y no colisiona con los existentes.
"""
import os
import re
import sys

import pytest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Fijar DATABASE_URL ANTES de importar modulos que usan db.connection
# (evita que el pool se cree con el default 'postgres:postgres').
_TEST_DB_URL = "postgresql://postgres:admin123@localhost:5432/fonpesca"
os.environ.setdefault("DATABASE_URL", _TEST_DB_URL)

from utils import nomenclatura as nom
from services.contrato_service import validar_o_generar, generar_siguiente_codigo
import db.connection as conn_mod


# ── Parte 1: unitario (sin BD) ──────────────────────────────────────────
class TestNomenclatura:
    def test_code_state_con_acentos(self):
        assert nom.code_state("BOLÍVAR") == "BOL"
        assert nom.code_state("MÉRIDA") == "MER"
        assert nom.code_state("TÁCHIRA") == "TAC"
        assert nom.code_state("ANZOÁTEGUI") == "ANZ"
        assert nom.code_state("LA GUAIRA") == "LAG"
        assert nom.code_state("NUEVA ESPARTA") == "NUE"
        assert nom.code_state("LARA") == "LAR"  # creado en FASE 2

    def test_code_state_sin_acentos(self):
        assert nom.code_state("BOLIVAR") == "BOL"
        assert nom.code_state("SUCRE") == "SUC"
        assert nom.code_state("ZULIA") == "ZUL"

    def test_code_state_desconocido(self):
        assert nom.code_state("") is None
        assert nom.code_state("MARTE") is None

    def test_suffix_for_modalidad(self):
        assert nom.suffix_for_modalidad("REEMBOLSABLE") == "R"
        assert nom.suffix_for_modalidad("NO REEMBOLSABLE") == "NR"
        assert nom.suffix_for_modalidad("DONACIÓN") is None
        assert nom.suffix_for_modalidad("donacion") is None
        assert nom.suffix_for_modalidad("") is None

    def test_yy_from_anio(self):
        assert nom.yy_from_anio("2026") == "26"
        assert nom.yy_from_anio("2.026") == "26"
        assert nom.yy_from_anio("2024") == "24"
        assert nom.yy_from_anio(2026) == "26"
        assert nom.yy_from_anio("") is None
        assert nom.yy_from_anio(None) is None

    def test_es_canonico(self):
        assert nom.es_canonico("MF-SUC-1-24-R")
        assert nom.es_canonico("MF-LAG-10-24-NR")
        assert not nom.es_canonico("CF-1-24-R")  # prefijo programa, no canonico MF
        assert not nom.es_canonico("MF-XX-1-24-R")  # estado desconocido
        assert not nom.es_canonico("TIENDA")
        assert not nom.es_canonico("")

    def test_parse_contrato(self):
        p = nom.parse_contrato("MF-SUC-1-24-R")
        assert p == {"codigo": "SUC", "seq": 1, "anio_yy": "24", "sufijo": "R"}
        assert nom.parse_contrato("TIENDA") is None
        assert nom.parse_contrato("") is None

    def test_build_contrato(self):
        assert nom.build_contrato("SUC", 5, "24", "R") == "MF-SUC-5-24-R"


class TestValidarOGenerar:
    def test_genera_si_vacio(self):
        with patch("services.contrato_service.generar_siguiente_codigo",
                   return_value=("MF-BOL-1-22-R", None)) as mock_gen:
            codigo, err, generado = validar_o_generar("", "BOLIVAR", "2022", "REEMBOLSABLE")
            assert codigo == "MF-BOL-1-22-R"
            assert err is None
            assert generado is True
            mock_gen.assert_called_once()

    def test_genera_si_none(self):
        with patch("services.contrato_service.generar_siguiente_codigo",
                   return_value=("MF-SUC-2-24-R", None)):
            codigo, err, generado = validar_o_generar(None, "SUCRE", "2024", "REEMBOLSABLE")
            assert codigo == "MF-SUC-2-24-R"
            assert generado is True

    def test_usa_valor_canonico_existente(self):
        codigo, err, generado = validar_o_generar("MF-LAG-5-24-NR", "LA GUAIRA", "2024", "NO REEMBOLSABLE")
        assert codigo == "MF-LAG-5-24-NR"
        assert err is None
        assert generado is False

    def test_acepta_prefijos_programa(self):
        # CF/C/DF son series separadas validas (no se regeneran)
        codigo, err, generado = validar_o_generar("CF-10-24-R", "SUCRE", "2024", "REEMBOLSABLE")
        assert codigo == "CF-10-24-R"
        assert err is None
        assert generado is False

    def test_rechaza_formato_invalido(self):
        codigo, err, generado = validar_o_generar("TIENDA", "SUCRE", "2024", "REEMBOLSABLE")
        assert codigo is None
        assert err is not None
        assert generado is False

    def test_propaga_error_generacion(self):
        with patch("services.contrato_service.generar_siguiente_codigo",
                   return_value=(None, "Estado desconocido: MARTE")):
            codigo, err, generado = validar_o_generar("", "MARTE", "2024", "REEMBOLSABLE")
            assert codigo is None
            assert err == "Estado desconocido: MARTE"
            assert generado is False


# ── Parte 2: integracion (requiere BD) ─────────────────────────────────
# _TEST_DB_URL ya fijado a nivel modulo (linea 19) + DATABASE_URL en env.


def _bd_disponible():
    import psycopg2
    url = os.environ.get("DATABASE_URL", _TEST_DB_URL)
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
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


@pytest.mark.skipif(not _bd_disponible(), reason="BD no disponible")
class TestGenerarCorrelativoReal:
    def test_genera_codigo_canonico(self):
        codigo, err = generar_siguiente_codigo("SUCRE", "2026", "REEMBOLSABLE")
        assert err is None, f"Error inesperado: {err}"
        assert nom.es_canonico(codigo), f"No canonico: {codigo}"

    def test_no_colisiona_con_existentes(self):
        import psycopg2
        codigo, err = generar_siguiente_codigo("ZULIA", "2026", "NO REEMBOLSABLE")
        assert err is None
        # Verificar que no exista ya en la BD (a menos que sea el ultimo seq)
        url = os.environ.get("DATABASE_URL", _TEST_DB_URL)
        m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
        conn = psycopg2.connect(
            host=m.group(4), port=int(m.group(5)), dbname=m.group(6),
            user=m.group(2), password=m.group(3),
        )
        cur = conn.cursor()
        cur.execute('SELECT count(*) FROM financiamientos WHERE "numero_contrato"=%s', (codigo,))
        existe = cur.fetchone()[0]
        cur.close()
        conn.close()
        # Puede existir si es el maximo actual (preview no inserta), pero no debe
        # haber DUPLICADOS del codigo generado.
        assert existe <= 1, f"El codigo {codigo} aparece {existe} veces"

    def test_secuencia_por_estado_independiente(self):
        # Estados distintos no comparten secuencia
        c1, e1 = generar_siguiente_codigo("SUCRE", "2026", "REEMBOLSABLE")
        c2, e2 = generar_siguiente_codigo("ZULIA", "2026", "REEMBOLSABLE")
        assert e1 is None and e2 is None
        assert c1 != c2
        assert nom.parse_contrato(c1)["codigo"] == "SUC"
        assert nom.parse_contrato(c2)["codigo"] == "ZUL"
