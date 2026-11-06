#!/usr/bin/env python3
"""Investiga los prefijos y codigos de estado/municipio unicos en numero_contrato.

Para cada tabla, lista:
  - Prefijos (parte 1) y su conteo.
  - Codigos de estado/municipio (parte 2) con longitud != 3 y su conteo.
  - Sufijos (parte 5) no estandar.
"""
import os
import re
import sys
from collections import Counter

try:
    import psycopg2
except ImportError:
    print("ERROR: falta psycopg2")
    sys.exit(1)

TABLES = ["financiamientos", "cuotas", "renov_parque_motor", "actividades_conexas"]


def get_conn():
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/fonpesca")
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if m:
        return psycopg2.connect(host=m.group(4), port=int(m.group(5)),
                                dbname=m.group(6), user=m.group(2), password=m.group(3))
    return psycopg2.connect(host="localhost", dbname="fonpesca", user="postgres", password="admin123")


def main():
    conn = get_conn()
    cur = conn.cursor()

    print("=" * 90)
    print("PREFIJOS Y CODIGOS DE ESTADO EN numero_contrato")
    print("=" * 90)

    all_pref = Counter()
    all_estado = Counter()
    all_suf = Counter()

    for table in TABLES:
        cur.execute(f"SELECT \"numero_contrato\" FROM \"{table}\" WHERE \"numero_contrato\" IS NOT NULL")
        vals = [str(r[0]).strip() for r in cur.fetchall()]

        pref = Counter()
        estado = Counter()
        suf = Counter()
        for v in vals:
            parts = v.split("-")
            if parts:
                pref[parts[0]] += 1
            if len(parts) >= 2:
                estado[parts[1]] += 1
            if len(parts) >= 5:
                suf[parts[4]] += 1

        print(f"\n--- {table}: {len(vals)} no-null ---")
        print(f"  PREFIJOS: {dict(pref.most_common())}")
        # Estados con longitud != 3 (posible abreviacion)
        no3 = {k: c for k, c in estado.items() if len(k) != 3}
        if no3:
            print(f"  ESTADOS con len!=3: {no3}")
        suf_std = {k: c for k, c in suf.items() if k not in ("R", "NR")}
        if suf_std:
            print(f"  SUFIJOS no-estandar: {suf_std}")

        for k, c in pref.items():
            all_pref[k] += c
        for k, c in estado.items():
            all_estado[k] += c
        for k, c in suf.items():
            all_suf[k] += c

    print(f"\n{'=' * 90}")
    print(f"TOTAL PREFIJOS: {dict(all_pref.most_common())}")
    no3_all = {k: c for k, c in all_estado.items() if len(k) != 3}
    print(f"TOTAL ESTADOS len!=3: {dict(sorted(no3_all.items(), key=lambda x: -x[1]))}")
    suf_std_all = {k: c for k, c in all_suf.items() if k not in ("R", "NR")}
    print(f"TOTAL SUFIJOS no-estandar: {dict(sorted(suf_std_all.items(), key=lambda x: -x[1]))}")
    print("=" * 90)

    conn.close()


if __name__ == "__main__":
    main()
