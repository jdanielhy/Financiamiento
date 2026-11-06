"""nomenclatura.py — Mapeo de estados y utilidades de numero_contrato.

Modulo compartido entre el backfill (scripts/backfill_contracts.py), el
servicio de correlativo (services/contrato_service.py) y las rutas.

Formato canonico: MF-{ESTADO}-{SEQ}-{YY}-{R|NR}
  - ESTADO = codigo de 3 letras (SUC, ZUL, LAG, LAR, BOL, ...)
  - SEQ    = correlativo por (codigo, anio, sufijo)  [FASE 3: por estado]
  - YY     = ultimos 2 digitos del anio
  - R|NR   = REEMBOLSABLE -> R, NO REEMBOLSABLE -> NR
"""
import re
import unicodedata

# Mapeo estado (nombre normalizado sin acentos) -> codigo de 3 letras.
# Basado en el analisis de FASE 2 (codigo dominante por estado en los datos).
ESTADO_TO_CODE = {
    "AMAZONAS": "AMZ",
    "ANZOATEGUI": "ANZ",
    "APURE": "APU",
    "ARAGUA": "ARA",
    "BARINAS": "BAR",
    "BOLIVAR": "BOL",
    "CARABOBO": "CAR",
    "COJEDES": "COJ",
    "DELTA AMACURO": "DTA",
    "DISTRITO CAPITAL": "DCA",
    "FALCON": "FAL",
    "GUARICO": "GUA",
    "LA GUAIRA": "LAG",
    "LARA": "LAR",  # creado en FASE 2 (no existia)
    "MERIDA": "MER",
    "MIRANDA": "MIR",
    "MONAGAS": "MON",
    "NUEVA ESPARTA": "NUE",
    "PORTUGUESA": "POR",
    "SUCRE": "SUC",
    "TACHIRA": "TAC",
    "YARACUY": "YAR",
    "ZULIA": "ZUL",
}

# Abreviaciones de estado a normalizar en codigos existentes (verificado 0 colisiones).
CODE_NORMALIZE = {
    "LG": "LAG",  # La Guaira 2 letras
    "NE": "NUE",  # Nueva Esparta 2 letras
}

# Codigo de estado -> nombre (para validaciones / mensajes).
CODE_TO_ESTADO = {v: k for k, v in ESTADO_TO_CODE.items()}

# Prefijos de programa que son series separadas (NO fusionar con MF).
PREFIJOS_PROGRAMA = ("CF", "C", "DF")

# Formato canonico valido (5 partes, sufijo R|NR).
RE_CANONICO = re.compile(r"^MF-([A-Z]{2,3})-(\d+)-(\d{2})-(R|NR)$")


def normalize_estado(s):
    """Quita acentos, espacios multiples y pasa a uppercase."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.upper().strip().replace("  ", " ")


def code_state(estado):
    """Estado (nombre) -> codigo de 3 letras, o None si desconocido."""
    return ESTADO_TO_CODE.get(normalize_estado(estado))


def estado_name(codigo):
    """Codigo de 3 letras -> nombre de estado, o None."""
    return CODE_TO_ESTADO.get(codigo)


def suffix_for_modalidad(modalidad):
    """Modalidad -> sufijo R/NR. None si no es reembolsable/no reembolsable."""
    m = normalize_estado(modalidad)
    if "REEMBOL" in m and "NO" not in m:
        return "R"
    if "NO REEMBOL" in m or ("NO" in m and "REEMBOL" in m):
        return "NR"
    return None  # donacion u otra


def yy_from_anio(anio):
    """Anio -> ultimos 2 digitos. '2.026'->'26', '2026'->'26'. None si invalido."""
    if not anio:
        return None
    digits = re.sub(r"\D", "", str(anio))
    if len(digits) == 2:
        return digits
    if len(digits) >= 3:
        return digits[-2:]
    return None


def es_canonico(codigo):
    """True si el codigo cumple el formato canonico MF-{ESTADO}-{SEQ}-{YY}-{R|NR}."""
    if not codigo:
        return False
    m = RE_CANONICO.match(str(codigo).strip().upper())
    if not m:
        return False
    return m.group(1) in CODE_TO_ESTADO


def parse_contrato(codigo):
    """Descompone un codigo canonico en dict; None si no es canonico."""
    if not codigo:
        return None
    m = RE_CANONICO.match(str(codigo).strip().upper())
    if not m:
        return None
    return {
        "codigo": m.group(1),
        "seq": int(m.group(2)),
        "anio_yy": m.group(3),
        "sufijo": m.group(4),
    }


def build_contrato(codigo, seq, anio_yy, sufijo):
    """Construye un numero_contrato canonico."""
    return f"MF-{codigo}-{seq}-{anio_yy}-{sufijo}"
