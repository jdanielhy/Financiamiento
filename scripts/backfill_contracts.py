#!/usr/bin/env python3
"""backfill_contracts.py — Backfill de numero_contrato (FASE 2 Nomenclatura).

Operaciones:
  1. Normalizar abreviaciones de estado en codigos existentes:
     LG->LAG (La Guaira), NE->NUE (Nueva Esparta).
     (Verificado: 0 colisiones en las 4 tablas para estas dos.)
  2. Generar codigos para financiamientos con numero_contrato NULL
     (excluye modalidad DONACION: no son contratos).
     Formato: MF-{COD}-{SEQ}-{YY}-{SUF}
       COD = codigo de estado (BOL, LAG, LAR, DTA, ANZ, SUC, ...)
       YY  = ultimos 2 digitos del anio
       SUF = R si REEMBOLSABLE, NR si NO REEMBOLSABLE
       SEQ = secuencia por (COD, YY, SUF), continua tras max existente
  3. Sincronizar cuotas: copiar numero_contrato del financiamiento
     (via financiamiento_id) donde la cuota tenga codigo NULL o vacio.
  4. Sincronizar renov_parque_motor / actividades_conexas: copiar el
     codigo del financiamiento cuando matchee por cedula normalizada
     (sin puntos/espacios) + estado normalizado (sin acentos) + anio.

Uso:
    python scripts/backfill_contracts.py            # dry-run (solo reporta)
    python scripts/backfill_contracts.py --apply    # ejecuta cambios
    python scripts/backfill_contracts.py --verify   # verifica estado final
"""
import os
import re
import sys
import unicodedata
from collections import defaultdict

try:
    import psycopg2
except ImportError:
    print("ERROR: falta psycopg2")
    sys.exit(1)

APPLY = "--apply" in sys.argv
VERIFY = "--verify" in sys.argv

# Mapeo estado -> codigo de 3 letras (dominante en datos existentes)
ESTADO_TO_CODE = {
    "AMAZONAS": "AMZ",
    "ANZOATEGUI": "ANZ", "ANZOATEGUI": "ANZ",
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
    "LARA": "LAR",  # no existia; se crea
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

# Abreviaciones de estado a normalizar en codigos existentes (verificado 0 colisiones)
CODE_NORMALIZE = {
    "LG": "LAG",  # La Guaira 2 letras
    "NE": "NUE",  # Nueva Esparta 2 letras
}


def normalize_estado(s):
    """Quita acentos y espacios, uppercase."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.upper().strip().replace("  ", " ")


def normalize_cedula(s):
    """Quita puntos, espacios, guiones; solo digitos."""
    if not s:
        return ""
    return re.sub(r"\D", "", str(s))


def normalize_anio(s):
    """Normaliza anio: '2.026' -> '2026', '2026' -> '2026'."""
    if not s:
        return ""
    s = re.sub(r"\D", "", str(s))
    # Si es 2-3 digitos, asumir 20XX
    if len(s) == 2:
        return "20" + s
    if len(s) == 3:
        return "20" + s
    return s


def get_conn():
    url = os.environ.get("DATABASE_URL", "postgresql://postgres:admin123@localhost:5432/fonpesca")
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if m:
        return psycopg2.connect(host=m.group(4), port=int(m.group(5)),
                                dbname=m.group(6), user=m.group(2), password=m.group(3))
    return psycopg2.connect(host="localhost", dbname="fonpesca", user="postgres", password="admin123")


def code_state(estado):
    """Estado (nombre) -> codigo de 3 letras."""
    e = normalize_estado(estado)
    return ESTADO_TO_CODE.get(e)


def suffix_for_modalidad(modalidad):
    """Modalidad -> sufijo R/NR."""
    m = normalize_estado(modalidad)
    if "REEMBOL" in m and "NO" not in m:
        return "R"
    if "NO REEMBOL" in m or ("NO" in m and "REEMBOL" in m):
        return "NR"
    return None  # donacion u otra


def yy_from_anio(anio):
    """Anio -> ultimos 2 digitos."""
    a = normalize_anio(anio)
    if len(a) >= 2:
        return a[-2:]
    return None


def step1_normalize_abbreviations(conn, cur, apply=False):
    """Normaliza LG->LAG, NE->NUE en las 4 tablas (verifica colisiones)."""
    print("\n=== PASO 1: Normalizar abreviaciones (LG->LAG, NE->NUE) ===")
    total = 0
    for table in ("financiamientos", "cuotas", "renov_parque_motor", "actividades_conexas"):
        cur.execute(f'SELECT id, "numero_contrato" FROM "{table}" WHERE "numero_contrato" IS NOT NULL')
        rows = cur.fetchall()
        # Indice de codigos existentes (para detectar colision con destinos)
        existing = {str(r[1]) for r in rows}
        updates = []
        colisiones = []
        for rid, code in rows:
            parts = str(code).split("-")
            if len(parts) >= 2 and parts[1] in CODE_NORMALIZE:
                parts[1] = CODE_NORMALIZE[parts[1]]
                new_code = "-".join(parts)
                if new_code in existing and new_code != str(code):
                    colisiones.append((rid, str(code), new_code))
                    continue
                updates.append((rid, new_code, str(code)))
        if colisiones:
            print(f"  {table}: *** {len(colisiones)} COLISIONES (no se aplican) ***")
            for rid, old, new in colisiones[:5]:
                print(f"    id={rid} {old} -> {new} (YA EXISTE)")
        if updates:
            print(f"  {table}: {len(updates)} codigos a normalizar")
            for rid, new_code, old in updates[:5]:
                print(f"    {old} -> {new_code}")
            if len(updates) > 5:
                print(f"    ... y {len(updates) - 5} mas")
            if apply:
                cur.executemany(f'UPDATE "{table}" SET "numero_contrato"=%s WHERE id=%s',
                                [(new_code, rid) for rid, new_code, _ in updates])
                total += len(updates)
        else:
            print(f"  {table}: 0")
    if apply:
        conn.commit()
    return total


def step2_fill_null_financiamientos(conn, cur, apply=False):
    """Genera codigos MF-... para financiamientos NULL (no DONACION)."""
    print("\n=== PASO 2: Generar codigos para financiamientos NULL ===")
    cur.execute("""
        SELECT id, COALESCE(estado,''), COALESCE(anio,''), COALESCE(modalidad,'')
        FROM financiamientos
        WHERE "numero_contrato" IS NULL OR "numero_contrato" = ''
        ORDER BY id
    """)
    rows = cur.fetchall()
    print(f"  Financiamientos NULL totales: {len(rows)}")

    # Colectar (estado, yy, suf) -> count
    groups = defaultdict(list)
    sin_modalidad = []
    for rid, estado, anio, modalidad in rows:
        cod = code_state(estado)
        yy = yy_from_anio(anio)
        suf = suffix_for_modalidad(modalidad)
        if suf is None:
            sin_modalidad.append((rid, estado, anio, modalidad))
            continue
        if not cod or not yy:
            sin_modalidad.append((rid, estado, anio, modalidad))
            continue
        groups[(cod, yy, suf)].append(rid)

    print(f"  Con codigo generable: {sum(len(v) for v in groups.values())}")
    print(f"  Sin codigo (DONACION/u otra): {len(sin_modalidad)}")
    for rid, estado, anio, modalidad in sin_modalidad[:10]:
        print(f"    id={rid} estado={estado} anio={anio} modalidad={modalidad}")

    # Calcular max SEQ existente por (cod, yy, suf) — solo MF
    cur.execute("""
        SELECT split_part("numero_contrato",'-',2) AS cod,
               split_part("numero_contrato",'-',4) AS yy,
               split_part("numero_contrato",'-',5) AS suf,
               MAX(split_part("numero_contrato",'-',3)::INTEGER) AS max_seq
        FROM financiamientos
        WHERE "numero_contrato" IS NOT NULL
          AND split_part("numero_contrato",'-',1) = 'MF'
          AND split_part("numero_contrato",'-',5) IN ('R','NR')
        GROUP BY cod, yy, suf
    """)
    max_seq = {}
    for cod, yy, suf, ms in cur.fetchall():
        if ms is not None:
            max_seq[(cod, yy, suf)] = int(ms)

    # Generar codigos
    generated = []
    for (cod, yy, suf), rids in sorted(groups.items()):
        seq = max_seq.get((cod, yy, suf), 0)
        for rid in sorted(rids):
            seq += 1
            new_code = f"MF-{cod}-{seq}-{yy}-{suf}"
            generated.append((rid, new_code, cod, yy, suf))

    print(f"  Codigos a generar: {len(generated)}")
    for rid, new_code, cod, yy, suf in generated[:8]:
        print(f"    id={rid} -> {new_code}")
    if len(generated) > 8:
        print(f"    ... y {len(generated) - 8} mas")

    # Verificar colisiones
    cur.execute('SELECT "numero_contrato" FROM financiamientos WHERE "numero_contrato" IS NOT NULL')
    existing = {str(r[0]) for r in cur.fetchall()}
    colisiones = [(rid, nc) for rid, nc, _, _, _ in generated if nc in existing]
    if colisiones:
        print(f"  *** COLISIONES: {len(colisiones)} ***")
        for rid, nc in colisiones[:10]:
            print(f"    id={rid} -> {nc} (YA EXISTE)")
        return 0, len(colisiones), []

    if apply:
        cur.executemany('UPDATE financiamientos SET "numero_contrato"=%s WHERE id=%s',
                        [(nc, rid) for rid, nc, _, _, _ in generated])
        conn.commit()
    return len(generated), 0, [(rid, nc) for rid, nc, _, _, _ in generated]


def step3_sync_cuotas(conn, cur, apply=False):
    """Copia numero_contrato del financiamiento a cuotas via financiamiento_id."""
    print("\n=== PASO 3: Sincronizar cuotas ===")
    cur.execute("""
        SELECT c.id, f."numero_contrato"
        FROM cuotas c
        JOIN financiamientos f ON c.financiamiento_id = f.id
        WHERE c."numero_contrato" IS NULL OR c."numero_contrato" = ''
           OR c."numero_contrato" != f."numero_contrato"
    """)
    rows = cur.fetchall()
    print(f"  Cuotas con codigo NULL/diferente: {len(rows)}")
    for cid, fc in rows[:8]:
        print(f"    cuota id={cid} -> {fc}")
    if len(rows) > 8:
        print(f"    ... y {len(rows) - 8} mas")
    if apply and rows:
        cur.executemany('UPDATE cuotas SET "numero_contrato"=%s WHERE id=%s',
                        [(fc, cid) for cid, fc in rows])
        conn.commit()
    return len(rows)


def step4_sync_renov_actv(conn, cur, apply=False, generated_codes=None):
    """Genera codigos para renov_parque_motor / actividades_conexas NULLs.

    Estos programas tienen su PROPIA secuencia de codigos (MF-{COD}-{SEQ}-{YY}-R),
    independiente de financiamientos. Se genera siguiendo el max SEQ existente
    en la misma tabla, evitando colisiones con cualquier tabla.
    """
    print("\n=== PASO 4: Generar codigos para renov/actividades NULLs ===")

    # Colectar todos los codigos existentes en TODAS las tablas (evitar colision)
    all_existing = set()
    for table in ("financiamientos", "cuotas", "renov_parque_motor", "actividades_conexas"):
        cur.execute(f'SELECT "numero_contrato" FROM "{table}" WHERE "numero_contrato" IS NOT NULL')
        all_existing.update(str(r[0]) for r in cur.fetchall())

    total_generated = 0
    for table in ("renov_parque_motor", "actividades_conexas"):
        cur.execute(f'SELECT id, estado, anio FROM "{table}" WHERE "numero_contrato" IS NULL OR "numero_contrato" = \'\'')
        rows = cur.fetchall()
        print(f"  {table}: {len(rows)} NULLs")

        # Max SEQ por (cod, yy) en esta tabla (sufijo R por convencion)
        cur.execute(f"""
            SELECT split_part("numero_contrato",'-',2) AS cod,
                   split_part("numero_contrato",'-',4) AS yy,
                   MAX(split_part("numero_contrato",'-',3)::INTEGER) AS max_seq
            FROM "{table}"
            WHERE "numero_contrato" IS NOT NULL
              AND split_part("numero_contrato",'-',1) = 'MF'
              AND split_part("numero_contrato",'-',5) = 'R'
            GROUP BY cod, yy
        """)
        max_seq = {}
        for cod, yy, ms in cur.fetchall():
            if ms is not None:
                max_seq[(cod, yy)] = int(ms)

        generated = []
        unmatched = []
        for rid, estado, anio in rows:
            cod = code_state(estado)
            yy = yy_from_anio(anio)
            if not cod or not yy:
                unmatched.append((rid, estado, anio))
                continue
            key = (cod, yy)
            seq = max_seq.get(key, 0)
            # Buscar siguiente SEQ sin colision (contra todas las tablas)
            while True:
                seq += 1
                new_code = f"MF-{cod}-{seq}-{yy}-R"
                if new_code not in all_existing:
                    break
            max_seq[key] = seq
            all_existing.add(new_code)
            generated.append((rid, new_code))

        print(f"    Codigos a generar: {len(generated)}")
        for rid, cod in generated[:5]:
            print(f"      id={rid} -> {cod}")
        if len(generated) > 5:
            print(f"      ... y {len(generated) - 5} mas")
        if unmatched:
            print(f"    Sin generar (estado/anio invalido): {len(unmatched)}")
            for rid, estado, anio in unmatched[:5]:
                print(f"      id={rid} estado={estado} anio={anio}")
        if apply and generated:
            cur.executemany(f'UPDATE "{table}" SET "numero_contrato"=%s WHERE id=%s',
                            [(cod, rid) for rid, cod in generated])
            conn.commit()
            total_generated += len(generated)
    return total_generated


def verify(conn, cur):
    """Verifica estado final."""
    print("\n=== VERIFICACION FINAL ===")
    cur.execute("SELECT count(*), count(\"numero_contrato\") FROM financiamientos")
    total, nonnull = cur.fetchone()
    print(f"  financiamientos: {total} total, {nonnull} con codigo, {total - nonnull} NULL")
    cur.execute("SELECT count(*) FROM financiamientos WHERE \"numero_contrato\" IS NOT NULL AND \"numero_contrato\" !~ '^(MF|CF|C|DF)-'")
    print(f"  financiamientos no-parseables: {cur.fetchone()[0]}")
    cur.execute("SELECT count(*) FROM (SELECT \"numero_contrato\" FROM financiamientos WHERE \"numero_contrato\" IS NOT NULL GROUP BY 1 HAVING count(*)>1) t")
    print(f"  duplicados financiamientos: {cur.fetchone()[0]}")
    for table in ("cuotas", "renov_parque_motor", "actividades_conexas"):
        cur.execute(f'SELECT count(*) FROM "{table}" WHERE "numero_contrato" IS NULL OR "numero_contrato" = \'\'')
        print(f"  {table} NULLs: {cur.fetchone()[0]}")
    # Distribucion de codigos generados
    cur.execute("""
        SELECT split_part("numero_contrato",'-',2) AS cod, count(*)
        FROM financiamientos WHERE "numero_contrato" LIKE 'MF-%' GROUP BY cod ORDER BY count(*) DESC LIMIT 8
    """)
    print("  Top codigos:")
    for cod, n in cur.fetchall():
        print(f"    {cod}: {n}")


def main():
    conn = get_conn()
    cur = conn.cursor()

    print("=" * 90)
    print("BACKFILL DE numero_contrato (FASE 2 Nomenclatura)")
    print(f"MODO: {'APPLY (ejecuta cambios)' if APPLY else 'DRY-RUN (solo reporta)'}")
    print("=" * 90)

    if VERIFY:
        verify(conn, cur)
        conn.close()
        return

    n1 = step1_normalize_abbreviations(conn, cur, apply=APPLY)
    n2, col2, gen_codes = step2_fill_null_financiamientos(conn, cur, apply=APPLY)
    n3 = step3_sync_cuotas(conn, cur, apply=APPLY)
    n4 = step4_sync_renov_actv(conn, cur, apply=APPLY, generated_codes=gen_codes)

    print(f"\n{'=' * 90}")
    print(f"RESUMEN: normalize={n1}, generar_null={n2}, colisiones={col2}, sync_cuotas={n3}, sync_renov_actv={n4}")
    print(f"{'APLICADO' if APPLY else 'DRY-RUN (usar --apply para ejecutar)'}")
    print("=" * 90)

    conn.close()


if __name__ == "__main__":
    main()
