#!/usr/bin/env python3
"""preflight_contracts.py — Verifica colisiones para normalizacion de codigos.

Analiza, en las 4 tablas, si cada normalizacion de codigo de estado
(LG->LAG, LGU->LAG, NES->NUE, etc.) colisionaria con un codigo ya existente.

Uso:
    python scripts/preflight_contracts.py
"""
import os
import re
import sys

try:
    import psycopg2
except ImportError:
    print("ERROR: falta psycopg2")
    sys.exit(1)

TABLES = ["financiamientos", "cuotas", "renov_parque_motor", "actividades_conexas"]

# Mapeo: codigo de estado actual -> codigo canonico (estado)
# Basado en el analisis del mapeo estado->codigo (dominante por estado).
STATE_MAP = {
    "LG": "LAG",     # La Guaira (2 letras)
    "LGU": "LAG",    # La Guaira (Lagunillas? — legacy)
    "NE": "NUE",     # Nueva Esparta (2 letras)
    "NES": "NUE",    # Nueva Esparta (legacy)
    "ZUIL": "ZUL",   # Zulia (typo)
    "MER": "MER",    # Merida (sin acento — se mantiene)
    "MER": "MER",    # no-op, para claridad
    "TAC": "TAC",    # Tachira (sin acento — se mantiene)
    "DEL": "DTA",    # Delta Amacuro (legacy)
    "DIS": "DCA",    # Distrito Capital (legacy)
    "AMA": "AMZ",    # Amazonas (legacy)
    "DCA": "DCA",    # no-op
    "DTA": "DTA",    # no-op
    "AMZ": "AMZ",    # no-op
    "LAG": "LAG",    # no-op
    "NUE": "NUE",    # no-op
    "ZUL": "ZUL",    # no-op
    "SUC": "SUC",    # no-op
    "APU": "APU",    # no-op
    "ARA": "ARA",    # no-op
    "BAR": "BAR",    # no-op
    "BOL": "BOL",    # no-op
    "CAR": "CAR",    # no-op
    "COJ": "COJ",    # no-op
    "FAL": "FAL",    # no-op
    "GUA": "GUA",    # no-op
    "MIR": "MIR",    # no-op
    "MON": "MON",    # no-op
    "POR": "POR",    # no-op
    "TAC": "TAC",    # no-op
    "YAR": "YAR",    # no-op
    "ANZ": "ANZ",    # no-op
    "MER": "MER",    # no-op
}


def get_conn():
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/fonpesca")
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if m:
        return psycopg2.connect(host=m.group(4), port=int(m.group(5)),
                                dbname=m.group(6), user=m.group(2), password=m.group(3))
    return psycopg2.connect(host="localhost", dbname="fonpesca", user="postgres", password="admin123")


def normalize_code(code):
    """Normaliza un codigo de estado (parte 2) segun STATE_MAP."""
    if code in STATE_MAP:
        return STATE_MAP[code]
    return code  # desconocido -> sin cambio


def main():
    conn = get_conn()
    cur = conn.cursor()

    print("=" * 90)
    print("PRE-FLIGHT: COLISIONES DE NORMALIZACION DE CODIGOS DE ESTADO")
    print("=" * 90)

    # Para cada tabla, colectar (codigo_actual, codigo_destino, numero_contrato)
    # y detectar colisiones.
    total_colisiones = 0

    for table in TABLES:
        cur.execute(f'SELECT "numero_contrato" FROM "{table}" WHERE "numero_contrato" IS NOT NULL')
        vals = [str(r[0]).strip() for r in cur.fetchall()]

        # Indice de codigos existentes (para detectar colisiones)
        existing = set(vals)

        # Procesos de normalizacion: (numero_contrato_actual -> numero_contrato_destino)
        cambios = {}  # destino -> [origenes]
        colisiones = []  # (actual, destino, por_que)

        for v in vals:
            parts = v.split("-")
            if len(parts) < 2:
                continue
            actual = parts[1]
            destino = normalize_code(actual)
            if destino != actual:
                # Construir el numero_contrato normalizado
                parts[1] = destino
                new_v = "-".join(parts)
                cambios.setdefault(new_v, []).append(v)

        # Detectar colisiones: un destino que ya existe Y tiene >1 origen
        for new_v, origenes in cambios.items():
            if len(origenes) > 1:
                colisiones.append((new_v, "multiple_origenes", len(origenes)))
            elif new_v in existing and new_v not in origenes:
                colisiones.append((new_v, "ya_existia", 1))

        print(f"\n--- {table}: {len(vals)} no-null ---")
        print(f"  CANDIDATOS A NORMALIZAR: {len(cambios)} (unicos)")
        for new_v, origenes in sorted(cambios.items())[:8]:
            print(f"    {origenes[0]} -> {new_v}")
        if len(cambios) > 8:
            print(f"    ... y {len(cambios) - 8} mas")

        if colisiones:
            print(f"  *** COLISIONES: {len(colisiones)} ***")
            for new_v, por_que, n in colisiones[:10]:
                print(f"    {new_v} ({por_que}, {n})")
            total_colisiones += len(colisiones)
        else:
            print(f"  COLISIONES: 0 (seguro)")

    print(f"\n{'=' * 90}")
    print(f"TOTAL COLISIONES: {total_colisiones}")
    if total_colisiones == 0:
        print("RESULTADO: Todas las normalizaciones son seguras (0 colisiones).")
    else:
        print("RESULTADO: Hay colisiones; revisar antes de aplicar.")
    print("=" * 90)

    conn.close()


if __name__ == "__main__":
    main()
