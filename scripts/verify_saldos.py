#!/usr/bin/env python3
"""verify_saldos.py — Verifica la consistencia de cuotas.por_cobrar vs la derivacion de la app.

La app (financiamientos.py, reportes.py) DERIVA el saldo pendiente como:
    GREATEST(0, monto_cuota - SUM(pagos.monto_usd_abonado))

La columna cuotas.por_cobrar es un campo importado (Excel original) que la app
NO usa para calcular saldos. Este script cuantifica:

  1. Cuantas cuotas tienen por_cobrar != derivacion (stale).
  2. Cuantas tienen por_cobrar NULL (cuotas creadas por la app).
  3. Cuantas tienen por_cobrar < 0 (negativo, invalido).
  4. Si la derivacion produce negativos (la app usa GREATEST(0,...)).

Uso:
    python scripts/verify_saldos.py [--fix]

    --fix: backfill de por_cobrar = GREATEST(0, monto_cuota - SUM(abonado))
           SOLO para las cuotas donde el valor persistido difiere. Escribe en
           logs via una transaccion. Sin --fix: solo reporta (read-only).

Salidas:
    - Estadisticas de consistencia por estado (NULL / OK / STALE / NEGATIVO).
    - Con --fix: aplica el backfill y reporta cuantas filas se actualizaron.
"""
import os
import re
import sys
import argparse

try:
    import psycopg2
except ImportError:
    print("ERROR: falta psycopg2. Instalar: pip install psycopg2-binary")
    sys.exit(1)


def get_conn():
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/fonpesca")
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if m:
        return psycopg2.connect(host=m.group(4), port=int(m.group(5)),
                                dbname=m.group(6), user=m.group(2), password=m.group(3))
    return psycopg2.connect(host="localhost", dbname="fonpesca", user="postgres", password="admin123")


def main():
    ap = argparse.ArgumentParser(description="Verifica consistencia de cuotas.por_cobrar")
    ap.add_argument("--fix", action="store_true",
                    help="Backfill por_cobrar = GREATEST(0, monto_cuota - SUM(abonado))")
    args = ap.parse_args()

    conn = get_conn()
    cur = conn.cursor()

    # Verificar que la columna exista (post numeric_money es numeric)
    cur.execute("""
        SELECT data_type FROM information_schema.columns
        WHERE table_schema='public' AND table_name='cuotas' AND column_name='por_cobrar'
    """)
    t = cur.fetchone()
    if not t:
        print("ERROR: no existe cuotas.por_cobrar")
        conn.close(); sys.exit(1)
    print(f"Tipo cuotas.por_cobrar: {t[0]}")

    # Estadisticas de consistencia
    cur.execute("""
        SELECT
          count(*) AS total,
          count(*) FILTER (WHERE c.por_cobrar IS NULL) AS nulls,
          count(*) FILTER (WHERE c.por_cobrar < 0) AS negativos,
          count(*) FILTER (WHERE c.por_cobrar IS NOT NULL AND c.por_cobrar < 0) AS neg_no_null,
          count(*) FILTER (WHERE abs(c.por_cobrar - deriv.saldo) > 0.005) AS stale
        FROM cuotas c
        LEFT JOIN (
          SELECT c2.id AS cuota_id, GREATEST(0, COALESCE(c2.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0)) AS saldo
          FROM cuotas c2
          LEFT JOIN pagos_detallados p ON p.cuota_id = c2.id
          GROUP BY c2.id, c2.monto_cuota
        ) deriv ON deriv.cuota_id = c.id
    """)
    total, nulls, negativos, neg_no_null, stale = cur.fetchone()
    print("\n=== Consistencia cuotas.por_cobrar ===")
    print(f"Total cuotas: {total}")
    print(f"NULL (creadas por la app, sin por_cobrar): {nulls}")
    print(f"Negativos (cualquiera): {negativos}  (de las cuales NO NULL: {neg_no_null})")
    print(f"STALE (persistido != derivacion): {stale}")

    # La derivacion produce negativos?
    cur.execute("""
        SELECT count(*) FROM (
          SELECT c.id
          FROM cuotas c
          LEFT JOIN pagos_detallados p ON p.cuota_id = c.id
          GROUP BY c.id, c.monto_cuota
          HAVING COALESCE(c.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0) < 0
        ) x
    """)
    deriv_neg = cur.fetchone()[0]
    print(f"Cuotas donde monto_cuota - SUM(abonado) < 0 (la app los clampa a 0): {deriv_neg}")

    # Muestra de STALE
    if stale > 0:
        cur.execute("""
            SELECT c.id, c.numero_cuota, c.monto_cuota, c.por_cobrar,
                   GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0)) AS derivado
            FROM cuotas c
            LEFT JOIN pagos_detallados p ON p.cuota_id = c.id
            GROUP BY c.id, c.numero_cuota, c.monto_cuota, c.por_cobrar
            HAVING abs(c.por_cobrar - GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0))) > 0.005
            ORDER BY abs(c.por_cobrar - GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0))) DESC
            LIMIT 5
        """)
        print("\nMuestra de STALE (top 5 por diferencia):")
        for r in cur.fetchall():
            print(f"  id={r[0]} cuota={r[1]} monto={r[2]} persistido={r[3]} derivado={r[4]}")

    if args.fix:
        # Backfill integral: por_cobrar = GREATEST(0, monto_cuota - SUM(abonado))
        # Un solo UPDATE via CTE cubre TODAS las cuotas (con y sin pagos).
        # Condiciones de actualizacion: NULL, negativo, o stale (> 0.005 de diferencia).
        cur.execute("""
            WITH deriv AS (
              SELECT c.id,
                     GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0)) AS saldo
              FROM cuotas c
              LEFT JOIN pagos_detallados p ON p.cuota_id = c.id
              GROUP BY c.id, c.monto_cuota
            )
            UPDATE cuotas c
            SET por_cobrar = d.saldo
            FROM deriv d
            WHERE d.id = c.id
              AND (c.por_cobrar IS NULL
                   OR c.por_cobrar < 0
                   OR abs(c.por_cobrar - d.saldo) > 0.005)
        """)
        updated = cur.rowcount
        conn.commit()
        print(f"\nBackfill integral aplicado: {updated} cuotas actualizadas (NULL/negativo/stale -> derivacion correcta).")

    # Re-verificar post-fix
    cur.execute("""
        SELECT
          count(*) FILTER (WHERE c.por_cobrar IS NULL) AS nulls,
          count(*) FILTER (WHERE c.por_cobrar < 0) AS negativos,
          count(*) FILTER (WHERE abs(c.por_cobrar - deriv.saldo) > 0.005) AS stale
        FROM cuotas c
        LEFT JOIN (
          SELECT c2.id AS cuota_id, GREATEST(0, COALESCE(c2.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0)) AS saldo
          FROM cuotas c2
          LEFT JOIN pagos_detallados p ON p.cuota_id = c2.id
          GROUP BY c2.id, c2.monto_cuota
        ) deriv ON deriv.cuota_id = c.id
    """)
    nulls2, neg2, stale2 = cur.fetchone()
    print(f"\nEstado final: NULL={nulls2} Negativos={neg2} STALE={stale2}")

    conn.close()


if __name__ == "__main__":
    main()
