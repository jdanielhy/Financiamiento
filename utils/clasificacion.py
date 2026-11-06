"""clasificacion.py — Reglas de clasificacion de financiamientos.

FASE 4: los financiamientos sin clasificar (tipo_financiamiento,
sub_tipo_financiamiento y programa todos vacios/NULL) se marcan
explicitamente como 'NO CLASIFICADO' en los 3 campos, en lugar de
quedar NULL. Esto los hace visibles en filtros y reportes.

Modulo compartido entre el script de backfill (scripts/classify_financiamientos.py)
y los tests (tests/test_clasificacion.py).
"""

# Valor explicito para filas sin clasificar.
PENDIENTE = "NO CLASIFICADO"

# Campos de clasificacion en el orden jerarquico usado por la app.
CAMPOS_CLASIFICACION = (
    "tipo_financiamiento",
    "sub_tipo_financiamiento",
    "programa",
)


def _vacio(s):
    """True si s es None, cadena vacia o solo espacios."""
    return s is None or (isinstance(s, str) and s.strip() == "")


def es_sin_clasificar(tipo, sub_tipo, programa):
    """True si los 3 campos de clasificacion estan vacios/NULL.

    Corresponde exactamente a la condicion WHERE del backfill:
      COALESCE(TRIM(tipo_financiamiento),'') = ''
      AND COALESCE(TRIM(sub_tipo_financiamiento),'') = ''
      AND COALESCE(TRIM(programa),'') = ''
    """
    return _vacio(tipo) and _vacio(sub_tipo) and _vacio(programa)


def sql_predicate():
    """Fragmente WHERE reutilizable (coincide con es_sin_clasificar).

    Usa TRIM + COALESCE para que NULL, '' y '   ' sean equivalentes,
    igual que el fallback de reportes.py ('NO ESPECIFICADO').
    """
    return (
        "COALESCE(TRIM(tipo_financiamiento),'')='' "
        "AND COALESCE(TRIM(sub_tipo_financiamiento),'')='' "
        "AND COALESCE(TRIM(programa),'')=''"
    )


def sql_set_pendiente():
    """Clausula SET para marcar los 3 campos como PENDIENTE."""
    return (
        "tipo_financiamiento=%s, "
        "sub_tipo_financiamiento=%s, "
        "programa=%s"
    )
