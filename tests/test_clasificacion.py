"""test_clasificacion.py — Valida las reglas de clasificacion (FASE 4).

Parte 1 (unitario, sin BD): predicado es_sin_clasificar, constantes y
fragmentos SQL del backfill. No escribe en la BD.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.clasificacion import (
    PENDIENTE,
    CAMPOS_CLASIFICACION,
    es_sin_clasificar,
    sql_predicate,
    sql_set_pendiente,
)


class TestEsSinClasificar:
    def test_todos_null(self):
        assert es_sin_clasificar(None, None, None) is True

    def test_todos_vacio(self):
        assert es_sin_clasificar("", "", "") is True

    def test_todos_espacios(self):
        assert es_sin_clasificar("   ", "  ", "") is True

    def test_mixto_null_vacio(self):
        assert es_sin_clasificar(None, "", None) is True

    def test_tipo_presente(self):
        assert es_sin_clasificar("PESCA CONTINENTAL", None, None) is False

    def test_subtipo_presente(self):
        assert es_sin_clasificar(None, "PESCA ARTESANAL", None) is False

    def test_programa_presente(self):
        assert es_sin_clasificar(None, None, "ACUICULTURA") is False

    def test_todos_presentes(self):
        assert es_sin_clasificar("PESCA FLUVIAL", "PESCA ARTESANAL", "PESCA SUSTENTABLE") is False


class TestConstantes:
    def test_pendiente_valor(self):
        assert PENDIENTE == "NO CLASIFICADO"

    def test_campos_orden(self):
        assert CAMPOS_CLASIFICACION == (
            "tipo_financiamiento",
            "sub_tipo_financiamiento",
            "programa",
        )


class TestSql:
    def test_predicate_menciona_los_3_campos(self):
        p = sql_predicate()
        for campo in CAMPOS_CLASIFICACION:
            assert campo in p, f"falta {campo} en predicado"
        assert "TRIM" in p
        assert "COALESCE" in p

    def test_set_pendiente_usa_placeholder(self):
        s = sql_set_pendiente()
        assert s.count("%s") == 3
        for campo in CAMPOS_CLASIFICACION:
            assert campo in s, f"falta {campo} en SET"
