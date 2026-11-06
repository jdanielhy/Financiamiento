#!/usr/bin/env python3
"""sanitize_dates.py — Diagnostico de calidad de datos en columnas de fecha TEXT.

Genera un histograma de formatos por columna de fecha y registra los valores
anomalos en la tabla `data_quality_issues` (sin borrarlos ni modificarlos).

Uso:
    python scripts/sanitize_dates.py [--dry-run]

Salidas:
    - Histograma de formatos por columna (consola).
    - Registro en data_quality_issues de los valores no-parseables / anomalos.
    - `--dry-run`: solo imprime, no escribe en data_quality_issues.

Este script NO convierte columnas a DATE: la app (financiamientos.py, reportes.py)
depende de que las fechas sean TEXT (slicing de strings, comparaciones de texto).
La conversion a DATE se hara como cambio coordinado (migracion + codigo) en una
fase posterior.
"""
import os
import re
import sys
import argparse
from collections import Counter

try:
    import psycopg2
except ImportError:
    print("ERROR: falta psycopg2. Instalar: pip install psycopg2-binary")
    sys.exit(1)


# ── Columnas de fecha TEXT a analizar (tabla, columna) ─────────────────────
DATE_COLS = [
    ("actividades_conexas", "fecha_1era_cuota"),
    ("actividades_conexas", "fecha_3ra_cuota"),
    ("actividades_conexas", "fecha_4ta_cuota"),
    ("actividades_conexas", "fecha_entrega"),
    ("actividades_conexas", "fecha_pago_ini"),
    ("beneficiarios", "fecha_nacimiento"),
    ("cuotas", "fecha_cuota"),
    ("cuotas", "fecha_pago"),
    ("financiamientos", "fecha_contrato"),
    ("financiamientos", "fecha_tasa_bcv"),
    ("pagos_detallados", "fecha_pago"),
    ("renov_parque_motor", "fecha_1era_cuota"),
    ("renov_parque_motor", "fecha_2da_cuota"),
    ("renov_parque_motor", "fecha_cuota_1"),
    ("renov_parque_motor", "fecha_cuota_1_50"),
    ("renov_parque_motor", "fecha_entrega"),
    ("renov_parque_motor", "fecha_pago_50_1"),
    ("renov_parque_motor", "fecha_pago_50_2"),
    ("solicitudes", "fecha_decision"),
]

MESES = {
    "ENERO": "01", "FEBRERO": "02", "MARZO": "03", "ABRIL": "04",
    "MAYO": "05", "JUNIO": "06", "JULIO": "07", "AGOSTO": "08",
    "SEPTIEMBRE": "09", "OCTUBRE": "10", "NOVIEMBRE": "11", "DICIEMBRE": "12",
}

RE_DDMMYYYY = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
RE_YYYYMMDD = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_DDMMYY = re.compile(r"^\d{1,2}/\d{1,2}/\d{2}$")   # anio 2 digitos
RE_MONTO = re.compile(r"^\d{1,3}(\.\d{3})*,\d{2}$")   # 1.234.567,89
RE_MALFORM = re.compile(r"^\d[\d/]*$")                # digitos/slashes mal ordenados


def get_conn():
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/fonpesca")
    # postgresql://user:pass@host:port/dbname
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if m:
        return psycopg2.connect(host=m.group(4), port=int(m.group(5)),
                                dbname=m.group(6), user=m.group(2), password=m.group(3))
    return psycopg2.connect(host="localhost", dbname="fonpesca", user="postgres", password="admin123")


def classify(val):
    """Clasifica un valor de columna de fecha. Devuelve (tipo, descripcion)."""
    s = str(val).strip()
    if not s:
        return ("VACIO", "Valor vacio")
    if s.upper() in ("S/I", "SIN INFO", "N/A", "SIN INFORMACION", "-"):
        return ("SIN_INFORMACION", "Marca de 'sin informacion' en columna de fecha")
    if s.upper() in MESES:
        return ("MES_SIN_FECHA", f"Nombre de mes '{s.upper()}' sin dia/anio")
    if RE_MONTO.match(s):
        return ("MONTO_EN_COLUMNA_FECHA", f"Valor monetario '{s}' en columna de fecha")
    if RE_DDMMYYYY.match(s):
        d, mo, y = s.split("/")
        if len(y) == 4:
            if int(y) < 1901:
                return ("FECHA_SENTINELA", f"Fecha '{s}' con anio < 1901 (sentinel/erronea)")
            return ("VALIDO_DDMMYYYY", "Valido DD/MM/YYYY")
    if RE_YYYYMMDD.match(s):
        y = int(s[:4])
        if y < 1901:
            return ("FECHA_SENTINELA", f"Fecha '{s}' con anio < 1901 (sentinel/erronea)")
        return ("VALIDO_YYYYMMDD", "Valido YYYY-MM-DD")
    if RE_DDMMYY.match(s):
        return ("ANIO_2_DIGITOS", f"Fecha '{s}' con anio de 2 digitos (normalizable)")
    if RE_MALFORM.match(s):
        return ("FORMATO_MALFORMADO", f"Valor '{s}' con digitos/slashes mal ordenados")
    return ("FORMATO_NO_PARSEABLE", f"Valor '{s}' no parseable como fecha")


def main():
    ap = argparse.ArgumentParser(description="Diagnostico de calidad de fechas TEXT")
    ap.add_argument("--dry-run", action="store_true", help="No escribir en data_quality_issues")
    args = ap.parse_args()

    conn = get_conn()
    cur = conn.cursor()

    # Verificar que la tabla data_quality_issues exista
    cur.execute("""SELECT to_regclass('public.data_quality_issues')""")
    if cur.fetchone()[0] is None:
        print("ERROR: no existe la tabla data_quality_issues. Aplicar migracion 0aca5888fe19.")
        conn.close()
        sys.exit(1)

    total_issues = 0
    print("=" * 78)
    print("SANITIZE DATES - Histograma de formatos por columna de fecha TEXT")
    print("=" * 78)

    for table, col in DATE_COLS:
        cur.execute(f'SELECT "{col}" FROM "{table}" WHERE "{col}" IS NOT NULL AND "{col}" <> \'\'')
        vals = [r[0] for r in cur.fetchall()]
        if not vals:
            print(f"\n[{table}.{col}] (vacio)")
            continue

        # Histograma por tipo
        types = Counter()
        issues = Counter()   # (tipo, valor) -> count
        for v in vals:
            t, desc = classify(v)
            types[t] += 1
            if not t.startswith("VALIDO"):
                issues[(t, str(v))] += 1

        total_issues += sum(issues.values())
        print(f"\n[{table}.{col}]  n={len(vals)}")
        for t, n in types.most_common():
            print(f"    {t:28s} {n:6d}")

        # Registrar issues en data_quality_issues (idempotente)
        if issues and not args.dry_run:
            for (tipo, valor), n in issues.items():
                # No duplicar si ya existe esta combinacion
                cur.execute(
                    """SELECT 1 FROM data_quality_issues
                       WHERE tabla=%s AND columna=%s AND tipo_issue=%s AND valor=%s
                       LIMIT 1""",
                    (table, col, tipo, valor),
                )
                if cur.fetchone():
                    continue
                desc = f"{n}x {classify(valor)[1]}"
                cur.execute(
                    """INSERT INTO data_quality_issues (tabla, columna, valor, tipo_issue, descripcion)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (table, col, valor, tipo, desc),
                )
        elif issues:
            for (tipo, valor), n in issues.most_common():
                print(f"    [dry-run] issue {tipo}: {n}x {valor!r}")

    if not args.dry_run:
        conn.commit()
        cur.execute("SELECT count(*) FROM data_quality_issues")
        logged = cur.fetchone()[0]
        print(f"\n{'=' * 78}")
        print(f"RESUMEN: {total_issues} valores anomalos detectados, {logged} registrados en data_quality_issues.")
        print("=" * 78)
    else:
        print(f"\n[dry-run] {total_issues} valores anomalos (no escritos).")

    conn.close()


if __name__ == "__main__":
    main()
