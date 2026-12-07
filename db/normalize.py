import re

KNOWN_NON_CONTRACTS = frozenset({
    'SIN CONTRATO', 'SIN CONTRATO/ LUBRICANTE', 'SIN CONTRATO/ TIENDA',
    'DONACIÓN', 'DONACION', 'ACTA COMPROMISO', 'ACTA', 'S/C', 'SC',
})

_MONTHS = frozenset({
    'ENERO', 'FEBRERO', 'MARZO', 'ABRIL', 'MAYO', 'JUNIO',
    'JULIO', 'AGOSTO', 'SEPTIEMBRE', 'OCTUBRE', 'NOVIEMBRE', 'DICIEMBRE',
    'ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN',
    'JUL', 'AGO', 'SEP', 'OCT', 'NOV', 'DIC',
})


def normalize_anio(raw):
    """Normaliza un año a cadena de 4 dígitos.

    Maneja los formatos sucios que llegan del import masivo:
      '2.026'  -> '2026'   (separador de miles)
      '2,026'  -> '2026'   (separador de miles con coma)
      2026.0   -> '2026'   (float)
      '2026'   -> '2026'
    Devuelve None si el valor no es un año válido (1900-2100).
    """
    if raw is None:
        return None
    if isinstance(raw, float) and raw != raw:  # NaN
        return None
    s = str(raw).strip()
    if not s or s.upper() in ('NAN', 'NONE', '#REF!', '#DIV/0!', 'SN', 'S/N', 'NA', ''):
        return None
    # 1) intentar como número (maneja '2026.0' -> 2026 y '2026' -> 2026)
    try:
        f = float(s)
        if f == int(f) and 1900 <= int(f) <= 2100:
            return str(int(f))
    except Exception:
        pass
    # 2) quitar separadores de miles ('2.026' / '2,026' -> '2026')
    t = s.replace('.', '').replace(',', '').strip()
    if t.isdigit() and 1900 <= int(t) <= 2100:
        return str(int(t))
    return None


def normalize_contract(raw):
    if raw is None:
        return None
    s = str(raw).strip().upper()
    if not s or s in ('NAN', 'NONE', '#REF!', '#DIV/0!', 'SN', 'S/N', 'NA', ''):
        return None
    if s in KNOWN_NON_CONTRACTS:
        return None
    if re.match(r'^\d{1,2}/\d{1,2}/\d{2,4}$', s):
        return None
    if s in _MONTHS:
        return None
    s = s.replace(' ', '')
    s = re.sub(r'^(MF|CF|DF)(?![-\s])', r'\1-', s)
    s = re.sub(r'-{2,}', '-', s)
    s = s.rstrip('-')
    parts = s.split('-')
    normalized_parts = []
    for p in parts:
        if p.isdigit():
            stripped = p.lstrip('0')
            normalized_parts.append(stripped if stripped else '0')
        else:
            normalized_parts.append(p)
    s = '-'.join(normalized_parts)
    return s
