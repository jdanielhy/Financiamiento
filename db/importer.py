"""
Importador masivo de CSVs FONPESCA (2022-2026).
Lee los archivos CSV de formato ancho (115-118 columnas) y los importa
a las tablas: beneficiarios, financiamientos, cuotas.

Uso independiente de Flask (directo con psycopg2):
    python -m db.importer

Uso dentro de Flask (app context):
    from db.importer import import_csvs
    stats = import_csvs()
"""
import os
import re
import sys
import logging
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

# ── Utilidades ──────────────────────────────────────────────────────

def _s(v):
    """Convierte a string limpio o None."""
    if v is None:
        return None
    if isinstance(v, float) and np.isnan(v):
        return None
    r = str(v).strip()
    if r in ('nan', 'NaN', '', '#DIV/0!', 'N/A', 'S/N', 'NA', 'None', '#REF!'):
        return None
    return r


def _n(v):
    """Convierte a float limpio, admite coma como separador decimal."""
    if v is None:
        return None
    if isinstance(v, float) and np.isnan(v):
        return None
    s = str(v).strip()
    if s in ('nan', 'NaN', '', '#DIV/0!', 'N/A', 'S/N', 'NA', 'None', '#REF!'):
        return None
    s = s.replace(' ', '')
    if ',' in s and '.' in s:
        if s.rindex(',') > s.rindex('.'):
            s = s.replace('.', '').replace(',', '.')
        else:
            s = s.replace(',', '')
    elif ',' in s:
        s = s.replace(',', '.')
    try:
        f = float(s)
        return None if np.isnan(f) or np.isinf(f) else round(f, 4)
    except Exception:
        return None


def _clean_cedula(v):
    """Limpia cédula: quita prefijo V-/E-, puntos, espacios."""
    s = _s(v)
    if not s:
        return None
    s = re.sub(r'^[VE]-', '', s, flags=re.IGNORECASE)
    s = s.replace('.', '').replace(' ', '')
    return s if s else None


def _determine_sexo(row):
    """Determina sexo desde columnas FEMENINO/MASCULINO."""
    fem = str(row.iloc[10]).strip() if len(row) > 10 else ''
    masc = str(row.iloc[11]).strip() if len(row) > 11 else ''
    if fem == '1' or fem.lower() == 'x':
        return 'F'
    if masc == '1' or masc.lower() == 'x':
        return 'M'
    return None


# ── Columnas CSV mapeadas por posición ─────────────────────────────

CSV1_MAP = {
    'anio': 0, 'fecha': 1, 'tipo_contrato': 2, 'numero_contrato': 3,
    'entidad': 4, 'municipio': 5, 'parroquia': 6, 'conppa': 7,
    'comunidad_pesquera': 8, 'nombre': 9, 'femenino': 10, 'masculino': 11,
    'financiamiento': 12, 'cedula': 13, 'fecha_nacimiento': 14, 'edad': 15,
    'telefono': 16, 'origen': 17, 'modalidad': 18, 'tipo_fin': 19,
    'sub_tipo_fin': 20, 'clasificacion': 21, 'programa': 22,
    'lagunas': 23, 'has': 24, 'desc_insumo': 25, 'cant_insumos': 26,
    'tasa_bcv': 27, 'fecha_tasa_bcv': 28,
    'costo_usd': 29, 'costo_bs': 30,
    'gastos_adm_usd': 31, 'gastos_adm_bs': 32,
    'capital_usd': 33, 'capital_bs': 34,
    'interes_usd': 35, 'interes_bs': 36,
    'total_usd': 37, 'total_bs': 38,
    'total_cuotas': 39, 'valor_cuota': 40,
    'cuota_start': 41,
    'observaciones': 113,
}

CSV2_MAP = {
    'anio': 0, 'fecha': 1, 'tipo_contrato': 2, 'numero_contrato': 3,
    'entidad': 4, 'municipio': 5, 'parroquia': 6, 'conppa': 7,
    'comunidad_pesquera': 8, 'nombre': 9, 'femenino': 10, 'masculino': 11,
    'financiamiento': 12, 'cedula': 13, 'fecha_nacimiento': 14, 'edad': 15,
    'telefono': 16, 'origen': 17, 'modalidad': 18, 'tipo_fin': 19,
    'sub_tipo_fin': 20, 'clasificacion': 21, 'programa': 22,
    'lagunas': 23, 'has': 24, 'desc_insumo': 25, 'cant_insumos': 26,
    'tasa_bcv': 27, 'fecha_tasa_bcv': 28,
    'costo_usd': 34, 'costo_bs': 35,
    'gastos_adm_usd': 36, 'gastos_adm_bs': 37,
    'capital_usd': 38, 'capital_bs': 39,
    'interes_usd': 40, 'interes_bs': 41,
    'total_usd': 42, 'total_bs': 43,
    'total_cuotas': 44, 'valor_cuota': 45,
    'cuota_start': 46,
    'observaciones': None,
}


def _gv(row, idx):
    """Obtiene valor de row por índice con protección."""
    if idx is None or idx >= len(row):
        return None
    return row.iloc[idx]


# ── Importación principal ──────────────────────────────────────────

def import_csvs(data_dir=None):
    """Importa ambos CSVs. Funciona con psycopg2 directo."""
    import psycopg2
    import psycopg2.extras

    if data_dir is None:
        data_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            'data'
        )

    db_url = os.environ.get('DATABASE_URL', 'postgresql://postgres:admin123@localhost:5432/fonpesca')
    # Parsear URL
    m = re.match(r'postgresql://(\w+):(\w+)@([^:]+):(\d+)/(\w+)', db_url)
    if not m:
        logger.error("DATABASE_URL inválida: %s", db_url)
        return {}
    user, password, host, port, dbname = m.groups()

    conn = psycopg2.connect(
        host=host, port=int(port), dbname=dbname,
        user=user, password=password,
        cursor_factory=psycopg2.extras.DictCursor
    )
    c = conn.cursor()

    stats = {
        'beneficiarios_creados': 0,
        'beneficiarios_existentes': 0,
        'financiamientos_creados': 0,
        'financiamientos_existentes': 0,
        'cuotas_creadas': 0,
        'cuotas_vacias': 0,
        'errores': [],
    }

    c.execute("SELECT COUNT(*) FROM financiamientos")
    existing = c.fetchone()[0]
    if existing > 0:
        logger.info("Ya existen %d financiamientos. Saltando.", existing)
        conn.close()
        return stats

    csv1 = os.path.join(data_dir, 'DATA FINANCIAMIENTO 2022-2025.xlsx - DATA.csv')
    csv2 = os.path.join(data_dir, 'FINANCIAMIENTO 2026.xlsx - DATA.csv')

    if os.path.exists(csv1):
        logger.info("Importando CSV 2022-2025...")
        _import_file(c, csv1, CSV1_MAP, skip=0, stats=stats)
    if os.path.exists(csv2):
        logger.info("Importando CSV 2026...")
        _import_file(c, csv2, CSV2_MAP, skip=1, stats=stats)

    conn.commit()
    conn.close()

    logger.info(
        "COMPLETADO: %d beneficiarios, %d financiamientos, %d cuotas.",
        stats['beneficiarios_creados'],
        stats['financiamientos_creados'],
        stats['cuotas_creadas'],
    )
    if stats['errores']:
        logger.warning("Errores: %d", len(stats['errores']))
        for e in stats['errores'][:30]:
            logger.warning("  %s", e)

    return stats


def _import_file(cursor, filepath, col_map, skip, stats):
    """Importa un CSV individual."""
    try:
        df = pd.read_csv(filepath, dtype=str, header=None,
                         skiprows=skip if skip else None,
                         encoding='utf-8', on_bad_lines='skip')
    except UnicodeDecodeError:
        df = pd.read_csv(filepath, dtype=str, header=None,
                         skiprows=skip if skip else None,
                         encoding='latin-1', on_bad_lines='skip')
    except Exception as e:
        logger.error("Error leyendo %s: %s", filepath, e)
        stats['errores'].append(f"Lectura {filepath}: {e}")
        return

    if skip == 0:
        headers = [str(v).strip() for v in df.iloc[0]]
        df = df.iloc[1:].reset_index(drop=True)
    else:
        headers = [str(v).strip() for v in df.iloc[1]]
        df = df.iloc[2:].reset_index(drop=True)

    logger.info("Archivo: %s → %d filas de datos", filepath, len(df))

    ben_cache = {}

    for row_idx, row in df.iterrows():
        try:
            nombre = _s(_gv(row, col_map['nombre']))
            if not nombre:
                continue

            cedula = _clean_cedula(_gv(row, col_map['cedula']))
            telefono = _s(_gv(row, col_map['telefono']))
            fecha_nac = _s(_gv(row, col_map['fecha_nacimiento']))
            edad_raw = _n(_gv(row, col_map['edad']))
            sexo = _determine_sexo(row)

            parroquia = _s(_gv(row, col_map['parroquia']))
            conppa = _s(_gv(row, col_map['conppa']))
            comunidad = _s(_gv(row, col_map['comunidad_pesquera']))
            municipio = _s(_gv(row, col_map['municipio']))

            # ── Beneficiario ─────────────────────────────
            ben_id = None
            if cedula:
                if cedula in ben_cache:
                    ben_id = ben_cache[cedula]
                else:
                    cursor.execute(
                        "SELECT id FROM beneficiarios WHERE cedula=%s", (cedula,)
                    )
                    r = cursor.fetchone()
                    if r:
                        ben_id = r['id']
                        ben_cache[cedula] = ben_id
                    else:
                        try:
                            cursor.execute(
                                '''INSERT INTO beneficiarios
                                   (nombre, cedula, telefono, sexo, edad,
                                    fecha_nacimiento, municipio, parroquia,
                                    conppa, comunidad_pesquera)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                   RETURNING id''',
                                (nombre, cedula, telefono, sexo,
                                 int(edad_raw) if edad_raw else None,
                                 fecha_nac, municipio, parroquia,
                                 conppa, comunidad)
                            )
                            r = cursor.fetchone()
                            ben_id = r['id'] if r else None
                            ben_cache[cedula] = ben_id
                            stats['beneficiarios_creados'] += 1
                        except Exception as e:
                            stats['errores'].append(
                                f"Ben [{nombre}/{cedula}]: {e}"
                            )
                            conn_rollback_safe(cursor)
                    if ben_id and cedula not in ben_cache:
                        stats['beneficiarios_existentes'] += 1

            # ── Financiamiento ───────────────────────────
            anio = _s(_gv(row, col_map['anio']))
            fecha = _s(_gv(row, col_map['fecha']))
            tipo_cont = _s(_gv(row, col_map['tipo_contrato']))
            num_cont = _s(_gv(row, col_map['numero_contrato']))
            modalidad = _s(_gv(row, col_map['modalidad']))
            estado = _s(_gv(row, col_map['entidad']))

            if not num_cont:
                continue

            tipo_fin = _s(_gv(row, col_map['tipo_fin']))
            sub_tipo = _s(_gv(row, col_map['sub_tipo_fin']))
            clasif = _s(_gv(row, col_map['clasificacion']))
            prog = _s(_gv(row, col_map['programa']))
            desc = _s(_gv(row, col_map['desc_insumo']))
            cant = _n(_gv(row, col_map['cant_insumos']))
            tasa = _n(_gv(row, col_map['tasa_bcv']))
            fecha_tasa = _s(_gv(row, col_map['fecha_tasa_bcv']))
            costo = _n(_gv(row, col_map['costo_usd']))
            gastos = _n(_gv(row, col_map['gastos_adm_usd']))
            capital = _n(_gv(row, col_map['capital_usd']))
            interes = _n(_gv(row, col_map['interes_usd']))
            total = _n(_gv(row, col_map['total_usd']))
            n_cuo = _n(_gv(row, col_map['total_cuotas']))
            val_cuo = _n(_gv(row, col_map['valor_cuota']))
            origen = _s(_gv(row, col_map['origen']))
            obs = None
            if col_map.get('observaciones') is not None:
                obs = _s(_gv(row, col_map['observaciones']))

            try:
                cursor.execute(
                    '''INSERT INTO financiamientos
                       (anio, fecha_contrato, tipo_contrato, numero_contrato,
                        estado, municipio, parroquia, conppa, comunidad_pesquera,
                        beneficiario_id, nombre_beneficiario, cedula_beneficiario,
                        origen, modalidad, tipo_financiamiento,
                        sub_tipo_financiamiento, artes_de_pesca, programa,
                        descripcion_insumo, cantidad_insumos, tasa_bcv,
                        fecha_tasa_bcv, costo_insumos_usd, gastos_adm_usd,
                        monto_capital_usd, monto_intereses_usd, monto_total_usd,
                        total_cuotas, valor_cuota_usd, observaciones)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (numero_contrato) DO NOTHING
                       RETURNING id''',
                    (
                        anio, fecha, tipo_cont, num_cont,
                        estado, municipio, parroquia, conppa, comunidad,
                        ben_id, nombre, cedula,
                        origen, modalidad, tipo_fin, sub_tipo,
                        clasif, prog, desc, cant, tasa, fecha_tasa,
                        costo, gastos, capital, interes, total,
                        int(n_cuo) if n_cuo else None, val_cuo, obs,
                    )
                )
                r = cursor.fetchone()
                fin_id = r['id'] if r else None

                if fin_id is None:
                    cursor.execute(
                        "SELECT id FROM financiamientos WHERE numero_contrato=%s",
                        (num_cont,)
                    )
                    r = cursor.fetchone()
                    fin_id = r['id'] if r else None
                    stats['financiamientos_existentes'] += 1
                else:
                    stats['financiamientos_creados'] += 1

                # ── Cuotas ───────────────────────────────
                if fin_id and n_cuo and int(n_cuo) > 0:
                    limit = min(int(n_cuo), 12)
                    cs = col_map['cuota_start']

                    for i in range(1, limit + 1):
                        off = cs + (i - 1) * 6
                        fc = _s(_gv(row, off))
                        mc = _n(_gv(row, off + 1))
                        pc = _n(_gv(row, off + 2))

                        if fc or mc:
                            cursor.execute(
                                '''INSERT INTO cuotas
                                   (financiamiento_id, numero_contrato, numero_cuota,
                                    fecha_cuota, monto_cuota, por_cobrar)
                                   VALUES (%s,%s,%s,%s,%s,%s)''',
                                (fin_id, num_cont, i, fc, mc, pc)
                            )
                            stats['cuotas_creadas'] += 1
                elif fin_id:
                    stats['cuotas_vacias'] += 1

            except Exception as e:
                stats['errores'].append(f"Fin [{num_cont}]: {e}")
                conn_rollback_safe(cursor)

        except Exception as e:
            stats['errores'].append(f"Row {row_idx}: {e}")

    logger.info(
        "Archivo terminado: %d nuevos, %d existentes, %d cuotas",
        stats['financiamientos_creados'],
        stats['financiamientos_existentes'],
        stats['cuotas_creadas'],
    )


def conn_rollback_safe(cursor):
    """Rollback seguro que no mata el proceso."""
    try:
        cursor.connection.rollback()
    except Exception:
        pass


# ── Punto de entrada directo ───────────────────────────────────────
if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s'
    )
    data = sys.argv[1] if len(sys.argv) > 1 else None
    import_csvs(data)
