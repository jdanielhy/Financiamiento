"""Tests de normalize_anio: deduplicación del año '2.026' (separador de miles)."""
from db.normalize import normalize_anio


class TestNormalizeAnio:
    def test_2026_limpio(self):
        assert normalize_anio('2026') == '2026'

    def test_separador_punto(self):
        assert normalize_anio('2.026') == '2026'

    def test_separador_coma(self):
        assert normalize_anio('2,026') == '2026'

    def test_float(self):
        assert normalize_anio(2026.0) == '2026'

    def test_int(self):
        assert normalize_anio(2025) == '2025'

    def test_otro_anio(self):
        assert normalize_anio('2024') == '2024'

    def test_invalido_texto(self):
        assert normalize_anio('xx') is None

    def test_vacio(self):
        assert normalize_anio('') is None

    def test_none(self):
        assert normalize_anio(None) is None

    def test_dos_digitos(self):
        assert normalize_anio('26') is None

    def test_fuera_de_rango(self):
        assert normalize_anio('1800') is None
