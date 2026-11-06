#!/usr/bin/env python3
"""diagnose_contracts.py — Diagnostico de nomenclatura de numero_contrato.

Analiza el estado de numero_contrato en financiamientos, cuotas,
renov_parque_motor y actividades_conexas:

  1. Cuantos son NULL / vacios.
  2. Cuantos ya son formato canonico (MF-XXX-N-YY-R|NR).
  3. Cuantos tienen prefijo alterno (CF-, C-, DF-, otros).
  4. Cuantos son malformados / no parseables.
  5. Cuantos CAMBIARIAN al aplicar normalize_contract() (normalizacion actual).

Uso:
    python scripts/diagnose_contracts.py
"""
import os
import re
import sys

try:
    import psycopg2
except ImportError:
    print("ERROR: falta psycopg2")
    sys.exit(1)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db.normalize import normalize_contract, KNOWN_NON_CONTRACTS

TABLES = ["financiamientos", "cuotas", "renov_parque_motor", "actividades_conexas"]


def get_conn():
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/fonpesca")
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if m:
        return psycopg2.connect(host=m.group(4), port=int(m.group(5)),
                                dbname=m.group(6), user=m.group(2), password=m.group(3))
    return psycopg2.connect(host="localhost", dbname="fonpesca", user="postgres", password="admin123")


# Formato canonico: MF-XXX-N-YY-R|NR (3 letras estado, 1+ digitos, 2 digitos anio, R/NR)
RE_CANON = re.compile(r"^MF-[A-Z]{3}-\d{1,4}-\d{2}-(R|NR)$")


def classify(s):
    """Clasifica un numero_contrato en una categoria."""
    if s is None or s.strip() == "":
        return "NULL_VACIO"
    s = s.strip().upper()
    if s in KNOWN_NON_CONTRACTS:
        return "NO_CONTRATO"
    if RE_CANON.match(s):
        return "CANONICO"
    pref = s.split("-")[0]
    if pref in ("CF", "C", "DF"):
        return f"PREFIJO_{pref}"
    # Tiene 5 partes pero prefijo no MF/CF/C/DF
    if len(s.split("-")) == 5 and pref.isalpha():
        return "PREFIJO_OTRO"
    # Valores sueltos
    if "-" not in s:
        return "VALOR_SUELTO"
    return "MALFORMADO"


def main():
    conn = get_conn()
    cur = conn.cursor()

    print("=" * 86)
    print("DIAGNOSTICO DE NOMENCLATURA numero_contrato")
    print("=" * 86)

    grand_total = 0
    grand_cambio = 0

    for table in TABLES:
        cur.execute(f"SELECT \"numero_contrato\" FROM \"{table}\"")
        vals = [r[0] for r in cur.fetchall()]

        # Estadisticas
        cat = {}
        cambios = 0
        for v in vals:
            c = classify(v)
            cat[c] = cat.get(c, 0) + 1
            # Cuantos cambiarian con normalize_contract
            if v is not None and v.strip():
                norm = normalize_contract(v)
                if norm is None:
                    # Actualmente es un valor pero normalize lo elimina -> cambio
                    cambios += 1
                elif norm != v.strip().upper():
                    cambios += 1

        print(f"\n--- {table}: {len(vals)} filas ---")
        for k in sorted(cat):
            print(f"    {k:20s} {cat[k]:6d}")
        print(f"    {'CAMBIARIAN (normalize)':20s} {cambios:6d}")
        grand_total += len(vals)
        grand_cambio += cambios

        # Muestras de no-canonico
        no_canon = [v for v in vals if classify(v) != "CANONICO" and v is not None and v.strip()]
        if no_canon:
            uniq = sorted(set(str(v) for v in no_canon))[:8]
            print(f"    muestras no-canonico: {uniq}")

    print(f"\n{'=' * 86}")
    print(f"TOTAL: {grand_total} filas, {grand_cambio} cambiarian con normalize_contract()")
    print("=" * 86)

    conn.close()


if __name__ == "__main__":
    main()
