import io
import logging
from datetime import datetime
import pandas as pd
from flask import Blueprint, request, jsonify, send_file, current_app
from db.connection import get_db
from utils.security import login_required, require_perm, log_action
from utils.excel_utils import style_ws
from db.queries import build_rec_query, build_consolidado_query
from services.finiquito_service import generar_finiquito_docx

logger = logging.getLogger(__name__)

reportes_bp = Blueprint('reportes', __name__)


def _df_from_query(conn, sql, params=None):
    """Ejecuta SQL vía ConnWrapper (evita pd.read_sql que depende de SQLAlchemy,
    el cual está roto en Python 3.14) y devuelve un DataFrame."""
    rows = conn.execute(sql, params).fetchall()
    return pd.DataFrame([dict(r) for r in rows])

 
@reportes_bp.route('/recuperacion/detalle-contrato/<int:cuota_id>', methods=['GET'])
@login_required
def rec_detalle_contrato(cuota_id):
    """Devuelve el detalle completo del financiamiento al que pertenece una cuota."""
    conn = get_db()
    cuota_row = conn.execute(
        "SELECT financiamiento_id FROM cuotas WHERE id=%s", (cuota_id,)
    ).fetchone()
    if not cuota_row:
        return jsonify({'error': 'Cuota no encontrada'}), 404
    
    # We can redirect to the financiamientos detail or just call it
    # For simplicity and to avoid circular imports if any, we'll do the logic here 
    # or just use a redirect if the frontend supports it. 
    # Actually, the frontend expects the JSON directly.
    from routes.financiamientos import get_financiamiento
    return get_financiamiento(cuota_row['financiamiento_id'])

@reportes_bp.route('/resumen', methods=['GET'])
@login_required
def resumen():
    conn = get_db()

    ESTADOS_VE = [
        'AMAZONAS','ANZOÁTEGUI','APURE','ARAGUA','BARINAS','BOLÍVAR',
        'CARABOBO','COJEDES','DELTA AMACURO','DISTRITO CAPITAL','FALCÓN',
        'GUÁRICO','LA GUAIRA','LARA','MÉRIDA','MIRANDA','MONAGAS',
        'NUEVA ESPARTA','PORTUGUESA','SUCRE','TÁCHIRA','YARACUY','ZULIA',
    ]
    estados = conn.execute(f"""
        SELECT e.estado,
               COALESCE(f.total_contratos, 0)   AS total_contratos,
               COALESCE(f.beneficiarios, 0)      AS beneficiarios,
               COALESCE(f.reembolsables, 0)      AS reembolsables,
               COALESCE(f.no_reembolsables, 0)   AS no_reembolsables,
               COALESCE(f.donaciones, 0)         AS donaciones,
               COALESCE(f.monto_total, 0)        AS monto_total
        FROM (VALUES {','.join(['(%s)'] * len(ESTADOS_VE))}) AS e(estado)
        LEFT JOIN (
            SELECT estado,
                   COUNT(*) AS total_contratos,
                   COUNT(DISTINCT cedula_beneficiario) AS beneficiarios,
                   SUM(CASE WHEN modalidad='REEMBOLSABLE'    THEN 1 ELSE 0 END) AS reembolsables,
                   SUM(CASE WHEN modalidad='NO REEMBOLSABLE' THEN 1 ELSE 0 END) AS no_reembolsables,
                   SUM(CASE WHEN modalidad='DONACIÓN'        THEN 1 ELSE 0 END) AS donaciones,
                   ROUND(SUM(COALESCE(monto_total_usd,0))::numeric,2) AS monto_total
            FROM financiamientos
            WHERE estado IS NOT NULL
            GROUP BY estado
        ) f ON f.estado = e.estado
        ORDER BY monto_total DESC
    """, ESTADOS_VE).fetchall()

    pend = conn.execute(
        """SELECT f.estado,
               COUNT(*) AS cuotas_pendientes,
               ROUND(SUM(COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0))::numeric,2) AS por_cobrar
           FROM cuotas c
           JOIN financiamientos f ON c.financiamiento_id=f.id
           LEFT JOIN (SELECT cuota_id, SUM(monto_usd_abonado) AS abonado
                      FROM pagos_detallados GROUP BY cuota_id) sub ON sub.cuota_id=c.id
           WHERE (COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)) > 0
           GROUP BY f.estado"""
    ).fetchall()
    totales = conn.execute(
        """SELECT COUNT(*) AS total_contratos,
               COUNT(DISTINCT cedula_beneficiario) AS beneficiarios,
               ROUND(SUM(COALESCE(monto_total_usd,0))::numeric,2) AS monto_total
           FROM financiamientos"""
    ).fetchone()
    pend_dict = {r['estado']: dict(r) for r in pend}
    result = []
    for e in estados:
        d = dict(e)
        p = pend_dict.get(d['estado'], {})
        d['cuotas_pendientes'] = p.get('cuotas_pendientes', 0)
        d['por_cobrar']        = float(p.get('por_cobrar', 0))
        result.append(d)
    return jsonify({'estados': result, 'totales': dict(totales)})


ESTADOS_VE = [
    'AMAZONAS','ANZOÁTEGUI','APURE','ARAGUA','BARINAS','BOLÍVAR',
    'CARABOBO','COJEDES','DELTA AMACURO','DISTRITO CAPITAL','FALCÓN',
    'GUÁRICO','LA GUAIRA','LARA','MÉRIDA','MIRANDA','MONAGAS',
    'NUEVA ESPARTA','PORTUGUESA','SUCRE','TÁCHIRA','YARACUY','ZULIA',
]


def _norm_estado(s):
    """Normaliza un estado: quita acentos, espacios y pone mayúsculas."""
    import unicodedata
    if not s:
        return ''
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return ' '.join(s.upper().split())


# Mapa: estado normalizado (sin acentos) -> nombre canónico con acentos
_ESTADO_CANON = {_norm_estado(e): e for e in ESTADOS_VE}


def _resumen_general_data(conn):
    """Reporte General completo: totales, por estado y por tipo de financiamiento."""
    # ── Por estado (con sexo desde beneficiarios); normaliza acentos ──
    estados_raw = conn.execute("""
        SELECT f.estado,
               COUNT(*) AS total_contratos,
               COUNT(DISTINCT f.cedula_beneficiario) AS beneficiarios,
               COUNT(DISTINCT f.cedula_beneficiario) FILTER (WHERE UPPER(COALESCE(b.sexo,'')) IN ('M','MASCULINO')) AS hombres,
               COUNT(DISTINCT f.cedula_beneficiario) FILTER (WHERE UPPER(COALESCE(b.sexo,'')) IN ('F','FEMENINO')) AS mujeres,
               SUM(CASE WHEN f.modalidad='REEMBOLSABLE'    THEN 1 ELSE 0 END) AS reembolsables,
               SUM(CASE WHEN f.modalidad='NO REEMBOLSABLE' THEN 1 ELSE 0 END) AS no_reembolsables,
               SUM(CASE WHEN f.modalidad='DONACIÓN'        THEN 1 ELSE 0 END) AS donaciones,
               ROUND(SUM(COALESCE(f.monto_total_usd,0))::numeric,2) AS monto_total
        FROM financiamientos f
        LEFT JOIN beneficiarios b ON b.cedula = f.cedula_beneficiario
        WHERE f.estado IS NOT NULL AND TRIM(f.estado) <> ''
        GROUP BY f.estado
    """).fetchall()

    # ── Por cobrar / cuotas pendientes por estado (saldos nunca negativos) ──
    pend = conn.execute("""
        SELECT f.estado,
               COUNT(*) AS cuotas_pendientes,
               ROUND(SUM(GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)))::numeric,2) AS por_cobrar
        FROM cuotas c
        JOIN financiamientos f ON c.financiamiento_id=f.id
        LEFT JOIN (SELECT cuota_id, SUM(monto_usd_abonado) AS abonado
                   FROM pagos_detallados GROUP BY cuota_id) sub ON sub.cuota_id=c.id
        WHERE GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)) > 0
        GROUP BY f.estado
    """).fetchall()

    from collections import defaultdict
    agg = defaultdict(lambda: {'total_contratos': 0, 'beneficiarios': 0, 'hombres': 0,
                               'mujeres': 0, 'reembolsables': 0, 'no_reembolsables': 0,
                               'donaciones': 0, 'monto_total': 0.0})
    for r in estados_raw:
        nombre = _ESTADO_CANON.get(_norm_estado(r['estado']), r['estado'].strip().upper())
        a = agg[nombre]
        a['total_contratos']   += int(r['total_contratos'] or 0)
        a['beneficiarios']     += int(r['beneficiarios'] or 0)
        a['hombres']           += int(r['hombres'] or 0)
        a['mujeres']           += int(r['mujeres'] or 0)
        a['reembolsables']     += int(r['reembolsables'] or 0)
        a['no_reembolsables']  += int(r['no_reembolsables'] or 0)
        a['donaciones']        += int(r['donaciones'] or 0)
        a['monto_total']       += float(r['monto_total'] or 0)

    pend_agg = defaultdict(lambda: {'cuotas_pendientes': 0, 'por_cobrar': 0.0})
    for r in pend:
        nombre = _ESTADO_CANON.get(_norm_estado(r['estado']), r['estado'].strip().upper())
        pend_agg[nombre]['cuotas_pendientes'] += int(r['cuotas_pendientes'] or 0)
        pend_agg[nombre]['por_cobrar']        += float(r['por_cobrar'] or 0)

    estados = []
    for nombre, a in agg.items():
        d = dict(a)
        d['estado'] = nombre
        d['cuotas_pendientes'] = pend_agg.get(nombre, {}).get('cuotas_pendientes', 0)
        d['por_cobrar'] = round(pend_agg.get(nombre, {}).get('por_cobrar', 0.0), 2)
        estados.append(d)
    estados.sort(key=lambda x: x['monto_total'], reverse=True)
    estados = [e for e in estados if e['total_contratos'] > 0]

    # ── Por Sub Tipo de financiamiento ──
    tipos = conn.execute("""
        SELECT COALESCE(NULLIF(TRIM(f.sub_tipo_financiamiento),''),'NO ESPECIFICADO') AS subtipo,
               COUNT(*) AS total_contratos,
               COUNT(DISTINCT f.cedula_beneficiario) AS beneficiarios,
               ROUND(SUM(COALESCE(f.monto_total_usd,0))::numeric,2) AS monto_total,
               ROUND(COALESCE(SUM(d.por_cobrar),0)::numeric,2) AS por_cobrar,
               COALESCE(SUM(d.cuotas_pendientes),0) AS cuotas_pendientes
        FROM financiamientos f
        LEFT JOIN (
            SELECT c.financiamiento_id,
                   ROUND(SUM(GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)))::numeric,2) AS por_cobrar,
                   COUNT(*) FILTER (WHERE GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)) > 0) AS cuotas_pendientes
            FROM cuotas c
            LEFT JOIN (SELECT cuota_id, SUM(monto_usd_abonado) AS abonado
                       FROM pagos_detallados GROUP BY cuota_id) sub ON sub.cuota_id=c.id
            GROUP BY c.financiamiento_id
        ) d ON d.financiamiento_id = f.id
        GROUP BY subtipo
        ORDER BY monto_total DESC
    """).fetchall()

    # ── Por Programa (FASE 6: refleja 'NO CLASIFICADO' de FASE 4) ──
    programas = conn.execute("""
        SELECT COALESCE(NULLIF(TRIM(f.programa),''),'NO ESPECIFICADO') AS programa,
               COUNT(*) AS total_contratos,
               COUNT(DISTINCT f.cedula_beneficiario) AS beneficiarios,
               ROUND(SUM(COALESCE(f.monto_total_usd,0))::numeric,2) AS monto_total,
               ROUND(COALESCE(SUM(d.por_cobrar),0)::numeric,2) AS por_cobrar,
               COALESCE(SUM(d.cuotas_pendientes),0) AS cuotas_pendientes
        FROM financiamientos f
        LEFT JOIN (
            SELECT c.financiamiento_id,
                   ROUND(SUM(GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)))::numeric,2) AS por_cobrar,
                   COUNT(*) FILTER (WHERE GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)) > 0) AS cuotas_pendientes
            FROM cuotas c
            LEFT JOIN (SELECT cuota_id, SUM(monto_usd_abonado) AS abonado
                       FROM pagos_detallados GROUP BY cuota_id) sub ON sub.cuota_id=c.id
            GROUP BY c.financiamiento_id
        ) d ON d.financiamiento_id = f.id
        GROUP BY programa
        ORDER BY monto_total DESC
    """).fetchall()

    # ── Totales generales ──
    totales = conn.execute("""
        SELECT COUNT(*) AS total_contratos,
               COUNT(DISTINCT cedula_beneficiario) AS beneficiarios,
               ROUND(SUM(COALESCE(monto_total_usd,0))::numeric,2) AS monto_total
        FROM financiamientos
    """).fetchone()
    gen_sexo = conn.execute("""
        SELECT COUNT(DISTINCT f.cedula_beneficiario) FILTER (WHERE UPPER(COALESCE(b.sexo,'')) IN ('M','MASCULINO')) AS hombres,
               COUNT(DISTINCT f.cedula_beneficiario) FILTER (WHERE UPPER(COALESCE(b.sexo,'')) IN ('F','FEMENINO')) AS mujeres
        FROM financiamientos f
        LEFT JOIN beneficiarios b ON b.cedula = f.cedula_beneficiario
    """).fetchone()

    tot = dict(totales)
    tot['hombres'] = int(gen_sexo['hombres'] or 0)
    tot['mujeres'] = int(gen_sexo['mujeres'] or 0)
    tot['por_cobrar'] = round(sum(float(p['por_cobrar']) for p in pend_agg.values()), 2)
    tot['cuotas_pendientes'] = int(sum(int(p['cuotas_pendientes']) for p in pend_agg.values()))
    tot['reembolsables'] = int(sum(int(e['reembolsables']) for e in estados))
    tot['no_reembolsables'] = int(sum(int(e['no_reembolsables']) for e in estados))
    tot['donaciones'] = int(sum(int(e['donaciones']) for e in estados))

    result_estados = estados

    # ── Excepción Ministerial (FASE 5): interpretada como origen='ESPECIAL' ──
    exc = conn.execute("""
        SELECT COUNT(*) AS total_contratos,
               ROUND(SUM(COALESCE(monto_total_usd,0))::numeric,2) AS monto_total
        FROM financiamientos
        WHERE origen='ESPECIAL'
    """).fetchone()
    exc_pend = conn.execute("""
        SELECT ROUND(SUM(GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)))::numeric,2) AS por_cobrar,
               COUNT(*) FILTER (WHERE GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)) > 0) AS cuotas_pendientes
        FROM cuotas c
        JOIN financiamientos f ON c.financiamiento_id=f.id
        LEFT JOIN (SELECT cuota_id, SUM(monto_usd_abonado) AS abonado
                   FROM pagos_detallados GROUP BY cuota_id) sub ON sub.cuota_id=c.id
        WHERE f.origen='ESPECIAL'
    """).fetchone()
    exc_data = {
        'total_contratos': int(exc.get('total_contratos') or 0),
        'monto_total': float(exc.get('monto_total') or 0),
        'por_cobrar': float(exc_pend.get('por_cobrar') or 0),
        'cuotas_pendientes': int(exc_pend.get('cuotas_pendientes') or 0),
    }

    return {
        'totales': tot,
        'estados': result_estados,
        'tipos': [dict(t) for t in tipos],
        'programas': [dict(p) for p in programas],
        'excepcion_ministerial': exc_data,
    }


@reportes_bp.route('/reporte/general', methods=['GET'])
@login_required
def resumen_general():
    return jsonify(_resumen_general_data(get_db()))


@reportes_bp.route('/reporte/general/excel', methods=['GET'])
@login_required
def resumen_general_excel():
    conn = get_db()
    data = _resumen_general_data(conn)

    # Hoja 1: Resumen General (clave → valor)
    t = data['totales']
    resumen_df = pd.DataFrame([
        {'Indicador': 'Total Contratos',       'Valor': t.get('total_contratos', 0)},
        {'Indicador': 'Beneficiarios',         'Valor': t.get('beneficiarios', 0)},
        {'Indicador': 'Hombres',               'Valor': t.get('hombres', 0)},
        {'Indicador': 'Mujeres',               'Valor': t.get('mujeres', 0)},
        {'Indicador': 'Monto Financiado (USD)', 'Valor': float(t.get('monto_total', 0))},
        {'Indicador': 'Por Cobrar (USD)',      'Valor': float(t.get('por_cobrar', 0))},
        {'Indicador': 'Cuotas Pendientes',     'Valor': t.get('cuotas_pendientes', 0)},
        {'Indicador': 'Reembolsables',         'Valor': t.get('reembolsables', 0)},
        {'Indicador': 'No Reembolsables',      'Valor': t.get('no_reembolsables', 0)},
        {'Indicador': 'Donaciones',            'Valor': t.get('donaciones', 0)},
    ])

    # Hoja 2: Por Estado
    estados_df = pd.DataFrame([{
        'Estado': e['estado'], 'Contratos': e['total_contratos'],
        'Beneficiarios': e['beneficiarios'], 'Hombres': e['hombres'],
        'Mujeres': e['mujeres'], 'Monto Total (USD)': float(e['monto_total']),
        'Por Cobrar (USD)': float(e['por_cobrar']),
        'Cuotas Pend.': e['cuotas_pendientes'],
        'Reembolsables': e['reembolsables'], 'No Reembolsables': e['no_reembolsables'],
        'Donaciones': e['donaciones'],
    } for e in data['estados']])

    # Hoja 3: Por Sub Tipo de Financiamiento
    tipos_df = pd.DataFrame([{
        'Sub Tipo de Financiamiento': tp['subtipo'],
        'Contratos': tp['total_contratos'], 'Beneficiarios': tp['beneficiarios'],
        'Monto Total (USD)': float(tp['monto_total']),
        'Por Cobrar (USD)': float(tp['por_cobrar']),
        'Cuotas Pend.': tp['cuotas_pendientes'],
    } for tp in data['tipos']])

    # Hoja 4: Por Programa (FASE 6 — integra clasificación 'NO CLASIFICADO')
    programas_df = pd.DataFrame([{
        'Programa': pr['programa'],
        'Contratos': pr['total_contratos'], 'Beneficiarios': pr['beneficiarios'],
        'Monto Total (USD)': float(pr['monto_total']),
        'Por Cobrar (USD)': float(pr['por_cobrar']),
        'Cuotas Pend.': pr['cuotas_pendientes'],
    } for pr in data['programas']])

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        resumen_df.to_excel(writer, sheet_name='Resumen General', index=False)
        estados_df.to_excel(writer, sheet_name='Por Estado', index=False)
        tipos_df.to_excel(writer, sheet_name='Por Sub Tipo Financiamiento', index=False)
        programas_df.to_excel(writer, sheet_name='Por Programa', index=False)
        style_ws(writer.book['Resumen General'], "B07800")
        style_ws(writer.book['Por Estado'], "1A3A6E")
        style_ws(writer.book['Por Sub Tipo Financiamiento'], "006644")
        style_ws(writer.book['Por Programa'], "704214")
    buf.seek(0)
    fname = f'Reporte_General_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True, download_name=fname)


def _clasificacion_data(conn):
    """Reporte de Clasificación (FASE 6): agrupa por tipo/sub_tipo/programa.

    Refleja los 'NO CLASIFICADO' de FASE 4 (246 filas) para su auditoría.
    """
    rows = conn.execute("""
        SELECT COALESCE(NULLIF(TRIM(f.tipo_financiamiento),''),'NO CLASIFICADO') AS tipo,
               COALESCE(NULLIF(TRIM(f.sub_tipo_financiamiento),''),'NO CLASIFICADO') AS subtipo,
               COALESCE(NULLIF(TRIM(f.programa),''),'NO CLASIFICADO') AS programa,
               COUNT(*) AS total_contratos,
               COUNT(DISTINCT f.cedula_beneficiario) AS beneficiarios,
               ROUND(SUM(COALESCE(f.monto_total_usd,0))::numeric,2) AS monto_total,
               ROUND(COALESCE(SUM(d.por_cobrar),0)::numeric,2) AS por_cobrar,
               COALESCE(SUM(d.cuotas_pendientes),0) AS cuotas_pendientes
        FROM financiamientos f
        LEFT JOIN (
            SELECT c.financiamiento_id,
                   ROUND(SUM(GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)))::numeric,2) AS por_cobrar,
                   COUNT(*) FILTER (WHERE GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(sub.abonado,0)) > 0) AS cuotas_pendientes
            FROM cuotas c
            LEFT JOIN (SELECT cuota_id, SUM(monto_usd_abonado) AS abonado
                       FROM pagos_detallados GROUP BY cuota_id) sub ON sub.cuota_id=c.id
            GROUP BY c.financiamiento_id
        ) d ON d.financiamiento_id = f.id
        GROUP BY tipo, subtipo, programa
        ORDER BY monto_total DESC, total_contratos DESC
    """).fetchall()
    return [dict(r) for r in rows]


@reportes_bp.route('/reporte/clasificacion', methods=['GET'])
@login_required
def reporte_clasificacion():
    """Devuelve la distribución de financiamientos por clasificación (tipo/sub_tipo/programa)."""
    data = _clasificacion_data(get_db())
    return jsonify({'data': data})


@reportes_bp.route('/reporte/clasificacion/excel', methods=['GET'])
@login_required
def reporte_clasificacion_excel():
    """Exporta el reporte de clasificación a Excel."""
    data = _clasificacion_data(get_db())
    clasif_df = pd.DataFrame([{
        'Tipo de Financiamiento': r['tipo'],
        'Sub Tipo': r['subtipo'],
        'Programa': r['programa'],
        'Contratos': r['total_contratos'],
        'Beneficiarios': r['beneficiarios'],
        'Monto Total (USD)': float(r['monto_total']),
        'Por Cobrar (USD)': float(r['por_cobrar']),
        'Cuotas Pend.': r['cuotas_pendientes'],
    } for r in data])

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        clasif_df.to_excel(writer, sheet_name='Clasificacion', index=False)
        style_ws(writer.book['Clasificacion'], "704214")

    buf.seek(0)
    fname = f'Reporte_Clasificacion_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True, download_name=fname)


def _month_range(fecha_desde, fecha_hasta):
    """Generate list of (mes, anio) tuples covering the date range."""
    from datetime import date
    d = fecha_desde
    h = fecha_hasta
    months = []
    while d <= h:
        months.append((d.strftime('%m'), d.strftime('%Y')))
        if d.month == 12:
            d = d.replace(year=d.year + 1, month=1)
        else:
            d = d.replace(month=d.month + 1)
    return months


@reportes_bp.route('/reporte/mensual', methods=['GET'])
@login_required
def reporte_mensual():
    from datetime import date as _date
    mes = request.args.get('mes', '')
    anio = request.args.get('anio', '')
    fecha_desde = request.args.get('fecha_desde', '')
    fecha_hasta = request.args.get('fecha_hasta', '')
    motores = request.args.get('motores', '') == '1'

    if not mes: mes = datetime.now().strftime('%m')
    if not anio: anio = datetime.now().strftime('%Y')

    conn = get_db()
    motores_filter = "AND f.artes_de_pesca = 'MOTOR'" if motores else ""

    use_range = bool(fecha_desde and fecha_hasta)
    if use_range:
        date_filter = "AND p.fecha_pago >= %s AND p.fecha_pago < (%s::date + 1)::text"
        sql_params = [fecha_desde, fecha_hasta]
    else:
        date_filter = "AND to_char(p.fecha_pago::timestamp, 'MM') = %s AND to_char(p.fecha_pago::timestamp, 'YYYY') = %s"
        sql_params = [mes, anio]

    sql = f"""
        SELECT 
            f.estado,
            ROUND(SUM(p.monto_usd_abonado)::numeric, 2) as monto_recuperado_usd,
            COUNT(DISTINCT p.id) as num_pagos,
            COUNT(DISTINCT f.id) as contratos_atendidos
        FROM pagos_detallados p
        JOIN cuotas c ON p.cuota_id = c.id
        JOIN financiamientos f ON c.financiamiento_id = f.id
        WHERE 1=1 {date_filter} {motores_filter}
        GROUP BY f.estado
        ORDER BY monto_recuperado_usd DESC
    """
    rows = conn.execute(sql, sql_params).fetchall()

    # Metas: for date range, sum across all months in range
    if use_range:
        months = _month_range(_date.fromisoformat(fecha_desde), _date.fromisoformat(fecha_hasta))
        if months:
            placeholders = ', '.join(['(%s, %s)'] * len(months))
            flat = []
            for m, a in months:
                flat += [m, a]
            metas_rows = conn.execute(
                f"SELECT estado, monto_meta FROM metas_recaudacion WHERE (mes, anio) IN ({placeholders})",
                flat
            ).fetchall()
        else:
            metas_rows = []
    else:
        metas_rows = conn.execute(
            "SELECT estado, monto_meta FROM metas_recaudacion WHERE mes=%s AND anio=%s",
            (mes, anio)
        ).fetchall()
    metas_dict = {r['estado']: r['monto_meta'] for r in metas_rows}

    data_final = []
    for r in rows:
        d = dict(r)
        d['monto_recuperado_usd'] = float(d['monto_recuperado_usd'])
        d['monto_meta'] = metas_dict.get(d['estado'], 0)
        data_final.append(d)

    total_usd = sum(r['monto_recuperado_usd'] for r in data_final)
    total_pagos = sum(r['num_pagos'] for r in data_final)
    total_meta = sum(metas_dict.values())

    return jsonify({
        'data': data_final,
        'total_usd': round(total_usd, 2),
        'total_pagos': total_pagos,
        'total_meta': round(total_meta, 2),
        'mes': mes,
        'anio': anio,
        'fecha_desde': fecha_desde or None,
        'fecha_hasta': fecha_hasta or None
    })

# ═══════════════════ REPORTE MENSUAL XLSX ═══════════════════

MESES_NOMBRE = {
    '01':'Enero','02':'Febrero','03':'Marzo','04':'Abril','05':'Mayo','06':'Junio',
    '07':'Julio','08':'Agosto','09':'Septiembre','10':'Octubre','11':'Noviembre','12':'Diciembre'
}

@reportes_bp.route('/reporte/excel', methods=['GET'])
@login_required
def reporte_excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, numbers
    from openpyxl.chart import BarChart, Reference
    from openpyxl.utils import get_column_letter
    from datetime import date as _date

    mes  = request.args.get('mes', '')
    anio = request.args.get('anio', '')
    fecha_desde = request.args.get('fecha_desde', '')
    fecha_hasta = request.args.get('fecha_hasta', '')
    motores = request.args.get('motores', '') == '1'
    if not mes:  mes  = datetime.now().strftime('%m')
    if not anio: anio = datetime.now().strftime('%Y')

    conn = get_db()
    motores_filter = "AND f.artes_de_pesca = 'MOTOR'" if motores else ""
    use_range = bool(fecha_desde and fecha_hasta)

    if use_range:
        date_filter = "AND p.fecha_pago >= %s AND p.fecha_pago < (%s::date + 1)::text"
        sql_params = [fecha_desde, fecha_hasta]
    else:
        date_filter = "AND to_char(p.fecha_pago::timestamp, 'MM') = %s AND to_char(p.fecha_pago::timestamp, 'YYYY') = %s"
        sql_params = [mes, anio]

    # ── Data ──
    rows = conn.execute(f"""
        SELECT f.estado,
               ROUND(SUM(p.monto_usd_abonado)::numeric, 2) AS monto_usd,
               COUNT(DISTINCT p.id) AS num_pagos,
               COUNT(DISTINCT f.id) AS contratos
        FROM pagos_detallados p
        JOIN cuotas c ON p.cuota_id = c.id
        JOIN financiamientos f ON c.financiamiento_id = f.id
        WHERE 1=1 {date_filter} {motores_filter}
        GROUP BY f.estado
        ORDER BY monto_usd DESC
    """, sql_params).fetchall()

    if use_range:
        months = _month_range(_date.fromisoformat(fecha_desde), _date.fromisoformat(fecha_hasta))
        if months:
            placeholders = ', '.join(['(%s, %s)'] * len(months))
            flat = []
            for m, a in months:
                flat += [m, a]
            metas_rows = conn.execute(
                f"SELECT estado, monto_meta FROM metas_recaudacion WHERE (mes, anio) IN ({placeholders})",
                flat
            ).fetchall()
        else:
            metas_rows = []
    else:
        metas_rows = conn.execute(
            "SELECT estado, monto_meta FROM metas_recaudacion WHERE mes=%s AND anio=%s",
            (mes, anio)
        ).fetchall()
    metas_dict = {r['estado']: r['monto_meta'] for r in metas_rows}

    total_usd  = sum(float(r['monto_usd']) for r in rows)
    total_pagos = sum(r['num_pagos'] for r in rows)
    total_meta = sum(metas_dict.values())
    pct = min(100, round((total_usd / total_meta) * 100)) if total_meta > 0 else 0
    mes_nombre = MESES_NOMBRE.get(mes, mes)
    periodo_label = f'{fecha_desde} — {fecha_hasta}' if use_range else f'{mes_nombre} {anio}'

    # ── Workbook ──
    wb = Workbook()
    ws = wb.active
    ws.title = 'Reporte Mensual'
    ws.sheet_properties.tabColor = '00B4A0'

    # Colors
    NAVY   = '0A1628'
    TEAL   = '00B4A0'
    GOLD   = 'D4A017'
    GREEN  = '22C55E'
    LGREY  = 'F0F4FF'
    WHITE  = 'FFFFFF'
    thin = Border(
        left=Side('thin', color='CCCCCC'), right=Side('thin', color='CCCCCC'),
        top=Side('thin', color='CCCCCC'), bottom=Side('thin', color='CCCCCC'))

    def _fill(c):  return PatternFill('solid', fgColor=c)
    def _font(bold=False, color='000000', size=10): return Font(bold=bold, color=color, size=size)
    def _align(h='left', v='center'): return Alignment(horizontal=h, vertical=v)

    # ── Header block ──
    ws.merge_cells('A1:F1')
    c = ws['A1']
    c.value = 'REPORTE DE RECUPERACIÓN MENSUAL'
    c.font = _font(True, WHITE, 14)
    c.fill = _fill(NAVY)
    c.alignment = _align('center')
    ws.row_dimensions[1].height = 36

    ws.merge_cells('A2:F2')
    c = ws['A2']
    c.value = f'{periodo_label}  —  FONPESCA'
    c.font = _font(False, WHITE, 11)
    c.fill = _fill(NAVY)
    c.alignment = _align('center')

    # ── Summary stats (row 4) ──
    stats = [
        ('Total Recuperado', f'${total_usd:,.2f}', TEAL),
        ('Meta del Periodo', f'${total_meta:,.2f}', GOLD),
        ('Cumplimiento', f'{pct}%', GREEN if pct >= 50 else 'E74C3C'),
        ('Total Abonos', str(total_pagos), '3B82F6'),
        ('Estados con Actividad', str(len(rows)), '8B5CF6'),
    ]
    col = 1
    for label, val, color in stats:
        ws.cell(row=4, column=col, value=label).font = _font(False, '666666', 9)
        ws.cell(row=4, column=col).alignment = _align('center')
        cell = ws.cell(row=5, column=col, value=val)
        cell.font = _font(True, color, 13)
        cell.alignment = _align('center')
        cell.border = thin
        ws.column_dimensions[get_column_letter(col)].width = 22
        col += 1

    # ── Data table (row 7+) ──
    headers = ['Estado', 'Monto Recuperado (USD)', 'Meta (USD)', '% Cumplimiento', 'N° Abonos', 'Contratos']
    hdr_fill = _fill(TEAL)
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=7, column=ci, value=h)
        cell.font = _font(True, WHITE, 10)
        cell.fill = hdr_fill
        cell.alignment = _align('center')
        cell.border = thin
    ws.row_dimensions[7].height = 28

    for ri, r in enumerate(rows, 8):
        estado = r['estado']
        monto  = float(r['monto_usd'])
        meta   = metas_dict.get(estado, 0)
        pct_e  = min(100, round((monto / meta) * 100)) if meta > 0 else 0

        vals = [estado, monto, meta, f'{pct_e}%', r['num_pagos'], r['contratos']]
        for ci, v in enumerate(vals, 1):
            cell = ws.cell(row=ri, column=ci, value=v)
            cell.border = thin
            cell.alignment = _align('center' if ci > 1 else 'left')
            if ri % 2 == 0:
                cell.fill = _fill(LGREY)
            if ci == 2:
                cell.number_format = '#,##0.00'
                cell.font = _font(True, TEAL, 10)
            elif ci == 3:
                cell.number_format = '#,##0.00'

    last_data_row = 7 + len(rows)

    # ── Total row ──
    tr = last_data_row + 1
    ws.cell(row=tr, column=1, value='TOTAL').font = _font(True, NAVY, 11)
    ws.cell(row=tr, column=1).border = thin
    ws.cell(row=tr, column=1).fill = _fill('E8F5E9')
    for ci, v in [(2, total_usd), (3, total_meta), (4, f'{pct}%'), (5, total_pagos)]:
        cell = ws.cell(row=tr, column=ci, value=v)
        cell.font = _font(True, NAVY, 11)
        cell.border = thin
        cell.fill = _fill('E8F5E9')
        if ci <= 3:
            cell.number_format = '#,##0.00'

    # Column widths
    ws.column_dimensions['A'].width = 22
    ws.column_dimensions['B'].width = 24
    ws.column_dimensions['C'].width = 18
    ws.column_dimensions['D'].width = 18
    ws.column_dimensions['E'].width = 14
    ws.column_dimensions['F'].width = 14

    # ── Bar Chart ──
    if len(rows) > 0:
        chart = BarChart()
        chart.type = 'bar'
        chart.style = 10
        chart.title = f'Recuperación por Estado — {mes_nombre} {anio}'
        chart.y_axis.title = 'Estados'
        chart.x_axis.title = 'Monto (USD)'
        chart.width = 22
        chart.height = max(8, len(rows) * 1.2)

        data_ref = Reference(ws, min_col=2, min_row=7, max_row=last_data_row)
        cats_ref = Reference(ws, min_col=1, min_row=8, max_row=last_data_row)
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        chart.shape = 4

        series = chart.series[0]
        series.graphicalProperties.solidFill = '00B4A0'
        series.graphicalProperties.line.solidFill = '008F80'

        chart_row = tr + 2
        ws.add_chart(chart, f'A{chart_row}')

    # ── Response ──
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f'Reporte_Recuperacion_{mes_nombre}_{anio}.xlsx'
    log_action('EXPORTAR_REPORTE', f'Reporte mensual {mes_nombre} {anio}', 'admin')
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True, download_name=fname)

@reportes_bp.route('/recuperacion/total', methods=['GET'])
@login_required
def total_recaudado():
    mes = request.args.get('mes', '')
    anio = request.args.get('anio', '')
    if not mes: mes = datetime.now().strftime('%m')
    if not anio: anio = datetime.now().strftime('%Y')
    conn = get_db()
    sql = """
        SELECT 
            COALESCE(SUM(p.monto_usd_abonado), 0) AS total_usd,
            COALESCE(SUM(p.monto_bs_abonado), 0)  AS total_bs,
            CASE WHEN COUNT(*) > 0 
                 THEN ROUND(SUM(p.tasa_bcv_dia)::numeric / COUNT(*), 2) 
                 ELSE 0 END AS tasa_promedio
        FROM pagos_detallados p
        WHERE to_char(p.fecha_pago::timestamp, 'MM') = %s 
          AND to_char(p.fecha_pago::timestamp, 'YYYY') = %s
    """
    row = conn.execute(sql, (mes, anio)).fetchone()

    por_estado = []
    if mes and anio:
        sql2 = """
            SELECT f.estado,
                   ROUND(SUM(p.monto_usd_abonado)::numeric, 2) AS monto_usd
            FROM pagos_detallados p
            JOIN cuotas c ON p.cuota_id = c.id
            JOIN financiamientos f ON c.financiamiento_id = f.id
            WHERE to_char(p.fecha_pago::timestamp, 'MM') = %s 
              AND to_char(p.fecha_pago::timestamp, 'YYYY') = %s
            GROUP BY f.estado ORDER BY monto_usd DESC
        """
        por_estado = [dict(r) for r in conn.execute(sql2, (mes, anio)).fetchall()]
    elif anio:
        sql2 = """
            SELECT f.estado,
                   ROUND(SUM(p.monto_usd_abonado)::numeric, 2) AS monto_usd
            FROM pagos_detallados p
            JOIN cuotas c ON p.cuota_id = c.id
            JOIN financiamientos f ON c.financiamiento_id = f.id
            WHERE to_char(p.fecha_pago::timestamp, 'YYYY') = %s
            GROUP BY f.estado ORDER BY monto_usd DESC
        """
        por_estado = [dict(r) for r in conn.execute(sql2, (anio,)).fetchall()]

    return jsonify({
        'total_usd': float(row['total_usd']),
        'total_bs': float(row['total_bs']),
        'tasa_promedio': float(row['tasa_promedio']),
        'por_estado': por_estado,
        'mes': mes,
        'anio': anio
    })

@reportes_bp.route('/metas', methods=['GET'])
@login_required
def get_metas():
    mes = request.args.get('mes')
    anio = request.args.get('anio')
    if not mes or not anio:
        return jsonify({'error': 'Faltan parámetros'}), 400
    conn = get_db()
    rows = conn.execute(
        "SELECT estado, monto_meta FROM metas_recaudacion WHERE mes=%s AND anio=%s",
        (mes, anio)
    ).fetchall()
    return jsonify({r['estado']: r['monto_meta'] for r in rows})

@reportes_bp.route('/metas', methods=['POST'])
@require_perm('usuarios')
def save_metas():
    data = request.json
    mes = data.get('mes')
    anio = data.get('anio')
    metas = data.get('metas')
    if not mes or not anio or not isinstance(metas, dict):
        return jsonify({'error': 'Datos inválidos'}), 400
        
    conn = get_db()
    try:
        for estado, monto in metas.items():
            conn.execute("""
                INSERT INTO metas_recaudacion (anio, mes, estado, monto_meta)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT(anio, mes, estado) DO UPDATE SET monto_meta = excluded.monto_meta
            """, (anio, mes, estado, float(monto or 0)))
        conn.commit()
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500

@reportes_bp.route('/logs', methods=['GET'])
@require_perm('usuarios')
def get_logs():
    page     = int(request.args.get('page', 1))
    per_page = 100
    offset   = (page - 1) * per_page
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
    rows  = conn.execute(
        "SELECT * FROM logs ORDER BY fecha DESC LIMIT %s OFFSET %s",
        (per_page, offset)
    ).fetchall()
    return jsonify({'total': total, 'data': [dict(r) for r in rows]})

@reportes_bp.route('/exportar/excel', methods=['GET'])
@login_required
def exportar_excel():
    conn = get_db()
    ben = _df_from_query(conn, "SELECT * FROM beneficiarios ORDER BY estado, nombre")
    fin = _df_from_query(conn, "SELECT * FROM financiamientos ORDER BY estado, fecha_contrato")
    
    bs_col = current_app.config.get('PAGOS_BS_COL', 'monto_bs_abonado')
    
    pag = _df_from_query(
        conn,
        f"""SELECT p.id, p.fecha_pago, p.{bs_col} AS monto_bs_abonado, p.tasa_bcv_dia,
                  p.monto_usd_abonado, p.metodo_pago, p.numero_referencia,
                  p.observaciones, p.creado,
                  c.numero_contrato, c.numero_cuota,
                  f.nombre_beneficiario, f.cedula_beneficiario, f.estado, f.municipio,
                  u.nombre_completo AS registrado_por
           FROM pagos_detallados p
           JOIN cuotas c ON c.id=p.cuota_id
           JOIN financiamientos f ON f.id=c.financiamiento_id
           LEFT JOIN usuarios u ON u.id=p.registrado_por
           ORDER BY p.fecha_pago DESC"""
    )
    res = _df_from_query(
        conn,
        """SELECT f.estado, f.municipio,
               COUNT(*) AS total_contratos,
               COUNT(DISTINCT f.cedula_beneficiario) AS beneficiarios,
               ROUND(SUM(COALESCE(f.monto_total_usd,0))::numeric,2) AS monto_total_usd,
               SUM(CASE WHEN f.modalidad='REEMBOLSABLE'    THEN 1 ELSE 0 END) AS reembolsables,
               SUM(CASE WHEN f.modalidad='NO REEMBOLSABLE' THEN 1 ELSE 0 END) AS no_reembolsables,
               SUM(CASE WHEN f.modalidad='DONACIÓN'        THEN 1 ELSE 0 END) AS donaciones
           FROM financiamientos f
           WHERE f.estado IS NOT NULL
           GROUP BY f.estado, f.municipio
           ORDER BY f.estado, monto_total_usd DESC"""
    )
    
    # Remove timezone from timestamps so Excel handles it
    for df in [ben, fin, pag, res]:
        for col in df.select_dtypes(['datetimetz']).columns:
            df[col] = df[col].dt.tz_localize(None)

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        ben.to_excel(writer, sheet_name='Beneficiarios',      index=False)
        fin.to_excel(writer, sheet_name='Financiamientos',    index=False)
        pag.to_excel(writer, sheet_name='Pagos Detallados',   index=False)
        res.to_excel(writer, sheet_name='Resumen por Estado', index=False)
        wb = writer.book
        style_ws(wb['Beneficiarios'],      "0A1628")
        style_ws(wb['Financiamientos'],    "1A3A6E")
        style_ws(wb['Pagos Detallados'],   "006644")
        style_ws(wb['Resumen por Estado'], "B07800")
    buf.seek(0)
    log_action('EXPORTAR_EXCEL', 'Exportación completa', 'admin')
    fname = f"FONPESCA_Backup_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True, download_name=fname)

@reportes_bp.route('/exportar/financiamientos', methods=['GET'])
@login_required
def exportar_financiamientos():
    q         = request.args.get('q', '')
    estado    = request.args.get('estado', '')
    municipio = request.args.get('municipio', '')
    conppa    = request.args.get('conppa', '')
    modalidad = request.args.get('modalidad', '')
    anio      = request.args.get('anio', '')

    filters, params = [], []
    if q:
        filters.append("(nombre_beneficiario LIKE %s OR numero_contrato LIKE %s OR cedula_beneficiario LIKE %s)")
        params += [f'%{q}%', f'%{q}%', f'%{q}%']
    if estado:    filters.append("estado=%s");         params.append(estado)
    if municipio: filters.append("municipio LIKE %s"); params.append(f'%{municipio}%')
    if conppa:    filters.append("conppa LIKE %s");    params.append(f'%{conppa}%')
    if modalidad: filters.append("modalidad=%s");      params.append(modalidad)
    if anio:      filters.append("anio=%s");           params.append(anio)

    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    sql = f"SELECT * FROM financiamientos {where} ORDER BY estado, fecha_contrato"

    conn = get_db()
    df = _df_from_query(conn, sql, tuple(params) if params else None)
    
    for col in df.select_dtypes(['datetimetz']).columns:
        df[col] = df[col].dt.tz_localize(None)

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Financiamientos', index=False)
        style_ws(writer.book['Financiamientos'], "1A3A6E")
    buf.seek(0)
    log_action('EXPORTAR_FINANCIAMIENTOS', f"estado={estado or 'todos'}", 'financiamientos')
    sufijo = estado or 'todos'
    fname = f"FONPESCA_Financiamientos_{sufijo}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True, download_name=fname)

@reportes_bp.route('/exportar/recuperacion', methods=['GET'])
@login_required
def exportar_recuperacion():
    estado       = request.args.get('estado', '')
    municipio    = request.args.get('municipio', '')
    conppa       = request.args.get('conppa', '')
    q = request.args.get('q', '')
    estado_cuota = request.args.get('estado_cuota', '')
    mes_pago = request.args.get('mes_pago', '')
    anio_pago = request.args.get('anio_pago', '')
    motores = request.args.get('motores', '') in ('1', 'true', 'True')
    fecha_desde = request.args.get('fecha_desde', '')
    fecha_hasta = request.args.get('fecha_hasta', '')
    origen = request.args.get('origen', '')
    programa = request.args.get('programa', '')
    tipo_financ = request.args.get('tipo_financiamiento', '')

    sql, params = build_rec_query(estado, municipio, conppa, q, mes_pago, anio_pago, motores, estado_cuota, fecha_desde, fecha_hasta, origen, programa, tipo_financ)
    
    # Resumen SQL usa la misma lógica pero sin filtro estado_cuota para totales globales
    resumen_sql, params2 = build_rec_query(estado, municipio, conppa, q, mes_pago, anio_pago, motores, None, fecha_desde, fecha_hasta, origen, programa, tipo_financ)
    resumen_sql = f"""
        SELECT estado                                              AS "Estado",
               COUNT(DISTINCT cedula_beneficiario)                AS "Beneficiarios",
               COUNT(id)                                          AS "Total Cuotas",
               SUM(CASE WHEN estado_cuota='Pagada'    THEN 1 ELSE 0 END)   AS "Pagadas",
               SUM(CASE WHEN estado_cuota='Abonada'   THEN 1 ELSE 0 END)   AS "Abonadas",
               SUM(CASE WHEN estado_cuota='Pendiente' THEN 1 ELSE 0 END)   AS "Pendientes",
               ROUND(SUM(monto_cuota)::numeric,2)                          AS "Total Cuotas (USD)",
               ROUND(SUM(total_abonado_bs)::numeric,2)                     AS "Total Abonado (Bs)",
               ROUND(SUM(total_abonado)::numeric,2)                        AS "Total Abonado (USD)",
               ROUND(SUM(CASE WHEN saldo>0 THEN saldo ELSE 0 END)::numeric,2) AS "Saldo Por Cobrar (USD)"
        FROM ({resumen_sql}) sub
        GROUP BY estado
        ORDER BY "Saldo Por Cobrar (USD)" DESC
    """
    conn = get_db()
    df      = _df_from_query(conn, sql, tuple(params))
    df_res  = _df_from_query(conn, resumen_sql, tuple(params2))
    
    # Renombrar columnas de inglés a español para el reporte
    df.rename(columns={
        'numero_contrato': 'N° Contrato',
        'nombre_beneficiario': 'Beneficiario',
        'cedula_beneficiario': 'Cédula',
        'estado': 'Estado',
        'municipio': 'Municipio',
        'conppa': 'CONPPA',
        'modalidad': 'Modalidad',
        'numero_cuota': 'N° Cuota',
        'monto_cuota': 'Monto Cuota (USD)',
        'total_abonado_bs': 'Total Abonado (Bs)',
        'total_abonado': 'Total Abonado (USD)',
        'saldo': 'Saldo (USD)',
        'estado_cuota': 'Estado Cuota',
        'fechas_pagos': 'Fechas de Pago',
        'montos_pagos': 'Abonos Parciales (USD)',
        'tasas_bcv': 'Tasas BCV',
        'referencias': 'N° Referencias',
    }, inplace=True)
    
    # Calcular deuda_total en Python para el dataframe principal
    if not df.empty:
        from db.queries import calculate_deuda_total
        deuda_map = calculate_deuda_total(df.to_dict('records'))
        df['deuda_total'] = df['financiamiento_id'].map(deuda_map).fillna(0)

    for dataframe in [df, df_res]:
        for col in dataframe.select_dtypes(['datetimetz']).columns:
            dataframe[col] = dataframe[col].dt.tz_localize(None)

    if not df.empty:
        idx_cols = ["N° Contrato", "Beneficiario", "Cédula", "Estado", "Municipio", "CONPPA", "Modalidad"]
        val_cols = [
            "Monto Cuota (USD)", "Total Abonado (Bs)", "Total Abonado (USD)",
            "Saldo (USD)", "Estado Cuota", "Fechas de Pago",
            "Abonos Parciales (USD)", "Tasas BCV", "N° Referencias"
        ]
        df_pivot = df.pivot_table(index=idx_cols, columns="N° Cuota", values=val_cols, aggfunc='first')
        
        flat_cols = []
        cuota_nums = sorted(df["N° Cuota"].dropna().unique())
        ord_cols = []
        for cnum in cuota_nums:
            for vcol in val_cols:
                if (vcol, cnum) in df_pivot.columns:
                    ord_cols.append((vcol, cnum))
                    cnum_int = int(cnum)
                    if " (" in vcol:
                        p = vcol.split(" (")
                        flat_cols.append(f"{p[0]} C{cnum_int} ({p[1]}")
                    else:
                        flat_cols.append(f"{vcol} C{cnum_int}")
        
        df_pivot = df_pivot[ord_cols]
        df_pivot.columns = flat_cols
        df = df_pivot.reset_index()

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        df.to_excel(writer,     sheet_name='Cuotas Recuperación', index=False)
        df_res.to_excel(writer, sheet_name='Resumen por Estado',  index=False)
        wb = writer.book
        style_ws(wb['Cuotas Recuperación'], "006644")
        style_ws(wb['Resumen por Estado'],  "B07800")
    buf.seek(0)
    log_action('EXPORTAR_RECUPERACION', f"estado={estado} mun={municipio} q={q} ec={estado_cuota} motores={motores}", 'recuperacion')
    sufijo = estado or 'todos'
    prefijo = 'Motores' if motores else 'Recuperacion'
    fname = f"FONPESCA_{prefijo}_{sufijo}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True, download_name=fname)

@reportes_bp.route('/recuperacion/finiquito/<int:fid>')
@login_required
def generar_finiquito(fid):
    conn = get_db()
    f = conn.execute('SELECT * FROM financiamientos WHERE id=%s', (fid,)).fetchone()
    if not f: return jsonify({'error': 'Contrato no encontrado'}), 404
    f = dict(f)
    
    cuotas = conn.execute('''SELECT c.estado_cuota, c.monto_cuota,
            COALESCE((SELECT SUM(p.monto_usd_abonado) FROM pagos_detallados p WHERE p.cuota_id = c.id), 0) AS abonado_usd
            FROM cuotas c WHERE c.financiamiento_id=%s''', (fid,)).fetchall()
    if not cuotas:
        return jsonify({'error': 'Este contrato no tiene cuotas generadas'}), 400
    # Considera pagada si estado='Pagada' O el abonado cubre el monto (contratos importados con estado NULL)
    if any(c['estado_cuota'] != 'Pagada' and (c['monto_cuota'] or 0) - (c['abonado_usd'] or 0) > 0.01 for c in cuotas):
        return jsonify({'error': 'Aún existen cuotas pendientes. El contrato no está 100% solvente.'}), 400
        
    docx_bytes = generar_finiquito_docx(f, app_root_path=current_app.root_path)
    buf = io.BytesIO(docx_bytes)
    buf.seek(0)
    log_action('EXPORTAR_FINIQUITO', f'Contrato: {f.get("numero_contrato")}', 'abonos_read')
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document', as_attachment=True, download_name=f'Finiquito_Solvencia_{f.get("cedula_beneficiario")}.docx')


@reportes_bp.route('/reporte/mailmerge', methods=['POST'])
@login_required
def reporte_mailmerge():
    """Genera un DOCX combinado (mail-merge) para varios financiamientos.

    FASE 9: cuerpo JSON con UNA de estas opciones:
      - {'financiamiento_ids': [1,2,3]} → usa esos financiamientos.
      - {'estado': ..., 'programa': ..., 'origen': ..., 'q': ...,
         'excepcion_ministerial': 'true'|'false', 'limite': N} → selecciona
         por filtros (límite por defecto 500) para evitar documentos enormes.
    """
    from services.mailmerge_service import generar_mailmerge_docx

    d = request.get_json(silent=True) or {}
    conn = get_db()

    ids = d.get('financiamiento_ids') or []
    if 'financiamiento_ids' in d:
        if not isinstance(ids, list) or not ids:
            return jsonify({'error': 'Se requiere financiamiento_ids (lista no vacía)'}), 400
        if len(ids) > 5000:
            return jsonify({'error': 'financiamiento_ids supera el límite de 5000'}), 400
        ids_int = []
        for i in ids:
            try:
                ids_int.append(int(i))
            except (TypeError, ValueError):
                return jsonify({'error': f'ID inválido: {i}'}), 400
        if not ids_int:
            return jsonify({'error': 'financiamiento_ids vacío'}), 400
        placeholders = ', '.join(['%s'] * len(ids_int))
        rows = conn.execute(
            f"SELECT * FROM financiamientos WHERE id IN ({placeholders}) ORDER BY id",
            ids_int
        ).fetchall()
    else:
        # Selección por filtros (como el listado de financiamientos).
        exc_min = d.get('excepcion_ministerial', '')
        try:
            limite = int(d.get('limite', 500) or 500)
        except (TypeError, ValueError):
            limite = 500
        if limite <= 0:
            limite = 500
        if limite > 5000:
            limite = 5000
        filters, params = [], []
        if d.get('estado'):
            filters.append("estado=%s"); params.append(d['estado'])
        if d.get('programa'):
            filters.append("programa=%s"); params.append(d['programa'])
        if d.get('origen'):
            filters.append("origen=%s"); params.append(d['origen'])
        if d.get('q'):
            filters.append(
                "(nombre_beneficiario LIKE %s OR numero_contrato LIKE %s OR cedula_beneficiario LIKE %s)"
            )
            params += [f'%{d["q"]}%', f'%{d["q"]}%', f'%{d["q"]}%']
        if str(exc_min).lower() == 'true':
            filters.append("origen = 'ESPECIAL'")
        elif str(exc_min).lower() == 'false':
            filters.append("origen IS DISTINCT FROM 'ESPECIAL'")
        where = ("WHERE " + " AND ".join(filters)) if filters else ""
        rows = conn.execute(
            f"SELECT * FROM financiamientos {where} ORDER BY id LIMIT %s",
            params + [limite]
        ).fetchall()
        if not rows:
            return jsonify({'error': 'No hay financiamientos con esos filtros'}), 404

    if not rows:
        return jsonify({'error': 'No hay financiamientos con esos IDs'}), 404

    registros = [dict(r) for r in rows]
    try:
        docx_bytes = generar_mailmerge_docx(registros, app_root_path=current_app.root_path)
    except Exception as e:
        logger.error("reporte_mailmerge: %s", e)
        return jsonify({'error': 'Error generando mail-merge'}), 500

    log_action('EXPORTAR_MAILMERGE', f'{len(registros)} contratos', 'abonos_read')
    buf = io.BytesIO(docx_bytes)
    buf.seek(0)
    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        as_attachment=True,
        download_name='MAIL_MERGE_FONPESCA.docx'
    )


def _consolidado_rows(conn, estado='', fuente='', programa='', q=''):
    """Ejecuta build_consolidado_query y normaliza los montos a float."""
    sql, params = build_consolidado_query(estado, fuente, programa, q)
    rows = conn.execute(sql, params).fetchall()
    data = []
    for r in rows:
        d = dict(r)
        for k in ('monto_financiado_usd', 'total_abonado_usd', 'deuda_total_usd'):
            d[k] = float(d.get(k) or 0)
        data.append(d)
    return data


@reportes_bp.route('/reporte/consolidado', methods=['GET'])
@login_required
def reporte_consolidado():
    """Reporte unificado de las 3 fuentes de recuperación (FASE 10)."""
    estado = request.args.get('estado', '')
    fuente = request.args.get('fuente', '')
    programa = request.args.get('programa', '')
    q = request.args.get('q', '')
    data = _consolidado_rows(get_db(), estado, fuente, programa, q)

    total_financiado = sum(float(r['monto_financiado_usd']) for r in data)
    total_abonado = sum(float(r['total_abonado_usd']) for r in data)
    total_deuda = sum(float(r['deuda_total_usd']) for r in data)

    return jsonify({
        'data': data,
        'resumen': {
            'total_financiado': round(total_financiado, 2),
            'total_abonado': round(total_abonado, 2),
            'total_deuda': round(total_deuda, 2),
        },
    })


@reportes_bp.route('/reporte/consolidado/excel', methods=['GET'])
@login_required
def reporte_consolidado_excel():
    """Exporta el reporte consolidado de las 3 fuentes a Excel."""
    estado = request.args.get('estado', '')
    fuente = request.args.get('fuente', '')
    programa = request.args.get('programa', '')
    q = request.args.get('q', '')
    data = _consolidado_rows(get_db(), estado, fuente, programa, q)

    df = pd.DataFrame([{
        'Fuente': r['fuente'],
        'Contrato': r['numero_contrato'],
        'Beneficiario': r['beneficiario'],
        'Cedula': r['cedula'],
        'Estado': r['estado'],
        'CONPPA': r['conppa'],
        'Anio': r['anio'],
        'Monto Financiado (USD)': r['monto_financiado_usd'],
        'Total Abonado (USD)': r['total_abonado_usd'],
        'Deuda Total (USD)': r['deuda_total_usd'],
        'Programa': r['programa'],
    } for r in data])

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Consolidado', index=False)
        style_ws(writer.book['Consolidado'], "704214")

    buf.seek(0)
    fname = f'Reporte_Consolidado_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    log_action('EXPORTAR_CONSOLIDADO', f'{len(data)} registros', 'abonos_read')
    return send_file(
        buf,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=fname,
    )
