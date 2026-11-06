#!/usr/bin/env python3
"""classify_financiamientos.py — Clasificacion de financiamientos (FASE 4).

Marca como 'NO CLASIFICADO' los financiamientos cuyos 3 campos de
clasificacion (tipo_financiamiento, sub_tipo_financiamiento, programa)
estan todos vacios/NULL. Antes de --apply debe existir un backup
(pg_dump) validado con pg_restore -l.

Uso:
    python scripts/classify_financiamientos.py            # dry-run (reporta)
    python scripts/classify_financiamientos.py --apply    # aplica + registra log
    python scripts/classify_financiamientos.py --verify   # verifica estado final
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
from utils.clasificacion import (
    PENDIENTE,
    sql_predicate,
    sql_set_pendiente,
)

APPLY = "--apply" in sys.argv
VERIFY = "--verify" in sys.argv


def get_conn():
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/fonpesca")
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if m:
        return psycopg2.connect(host=m.group(4), port=int(m.group(5)),
                                dbname=m.group(6), user=m.group(2), password=m.group(3))
    return psycopg2.connect(host="localhost", dbname="fonpesca", user="postgres", password="admin123")


def count_unclassified(cur):
    cur.execute(f"SELECT count(*) FROM financiamientos WHERE {sql_predicate()}")
    return cur.fetchone()[0]


def count_pendiente(cur):
    cur.execute(
        "SELECT count(*) FROM financiamientos "
        "WHERE tipo_financiamiento=%s AND sub_tipo_financiamiento=%s AND programa=%s",
        (PENDIENTE, PENDIENTE, PENDIENTE),
    )
    return cur.fetchone()[0]


def main():
    conn = get_conn()
    cur = conn.cursor()

    if VERIFY:
        n_unclassified = count_unclassified(cur)
        n_pendiente = count_pendiente(cur)
        # Total de filas que quedan con algun campo de clasificacion NULL/vacio
        cur.execute(
            "SELECT count(*) FROM financiamientos "
            "WHERE COALESCE(TRIM(tipo_financiamiento),'')='' "
            "   OR COALESCE(TRIM(sub_tipo_financiamiento),'')='' "
            "   OR COALESCE(TRIM(programa),'')=''"
        )
        n_any_null = cur.fetchone()[0]
        print("=== VERIFY ===")
        print(f"Sin clasificar (3 campos NULL) : {n_unclassified}")
        print(f"Marcados 'NO CLASIFICADO' (3)   : {n_pendiente}")
        print(f"Con algun campo de clasificacion vacio: {n_any_null}")
        cur.close()
        conn.close()
        return 0 if n_unclassified == 0 else 1

    n_before = count_unclassified(cur)
    print(f"=== DRY-RUN / {'APPLY' if APPLY else 'REPORT'} ===")
    print(f"Financiamientos sin clasificar a marcar '{PENDIENTE}': {n_before}")

    if not APPLY:
        cur.close()
        conn.close()
        print("(Solo reporte. Use --apply para aplicar; respalde antes.)")
        return 0

    if n_before == 0:
        print("Nada que hacer.")
        cur.close()
        conn.close()
        return 0

    # Aplicar en transaccion: marcar + log. Si algo falla, rollback total.
    try:
        # Usuario para el log (admin por defecto, si existe)
        cur.execute("SELECT id FROM usuarios WHERE username='admin'")
        row = cur.fetchone()
        log_uid = row[0] if row else None
        log_uname = "admin" if row else "script"

        cur.execute(
            f"UPDATE financiamientos SET {sql_set_pendiente()} "
            f"WHERE {sql_predicate()}",
            (PENDIENTE, PENDIENTE, PENDIENTE),
        )
        n_updated = cur.rowcount
        # Registro de la operacion sensible en logs
        cur.execute(
            """INSERT INTO logs(usuario_id, usuario_nombre, accion, detalle, ip, modulo)
               VALUES (%s,%s,%s,%s,%s,%s)""",
            (
                log_uid, log_uname,
                "CLASIFICAR_FINANCIAMIENTOS",
                f"Marcados {n_updated} financiamientos como '{PENDIENTE}' en "
                f"tipo_financiamiento/sub_tipo_financiamiento/programa",
                "localhost", "financiamientos",
            ),
        )
        conn.commit()
        print(f"Actualizados: {n_updated}")
    except Exception as e:
        conn.rollback()
        print(f"ERROR: {e}")
        cur.close()
        conn.close()
        return 1

    cur.close()
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
