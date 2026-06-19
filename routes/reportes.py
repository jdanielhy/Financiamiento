import io
import logging
from datetime import datetime
import pandas as pd
from flask import Blueprint, request, jsonify, send_file, current_app
from docx import Document
from db.connection import get_db
from utils.security import login_required, require_perm, log_action
from utils.excel_utils import style_ws
from db.queries import build_rec_query

logger = logging.getLogger(__name__)

reportes_bp = Blueprint('reportes', __name__)
 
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

@reportes_bp.route('/reporte/mensual', methods=['GET'])
@login_required
def reporte_mensual():
    mes = request.args.get('mes', '')
    anio = request.args.get('anio', '')
    motores = request.args.get('motores', '') == '1'
    if not mes: mes = datetime.now().strftime('%m')
    if not anio: anio = datetime.now().strftime('%Y')
    
    conn = get_db()
    motores_filter = "AND f.artes_de_pesca = 'MOTOR'" if motores else ""
    sql = f"""
        SELECT 
            f.estado,
            ROUND(SUM(p.monto_usd_abonado)::numeric, 2) as monto_recuperado_usd,
            COUNT(DISTINCT p.id) as num_pagos,
            COUNT(DISTINCT f.id) as contratos_atendidos
        FROM pagos_detallados p
        JOIN cuotas c ON p.cuota_id = c.id
        JOIN financiamientos f ON c.financiamiento_id = f.id
        WHERE to_char(p.fecha_pago::timestamp, 'MM') = %s 
          AND to_char(p.fecha_pago::timestamp, 'YYYY') = %s
          {motores_filter}
        GROUP BY f.estado
        ORDER BY monto_recuperado_usd DESC
    """
    rows = conn.execute(sql, (mes, anio)).fetchall()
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
        'anio': anio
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

    mes  = request.args.get('mes', '')
    anio = request.args.get('anio', '')
    motores = request.args.get('motores', '') == '1'
    if not mes:  mes  = datetime.now().strftime('%m')
    if not anio: anio = datetime.now().strftime('%Y')

    conn = get_db()
    motores_filter = "AND f.artes_de_pesca = 'MOTOR'" if motores else ""

    # ── Data ──
    rows = conn.execute(f"""
        SELECT f.estado,
               ROUND(SUM(p.monto_usd_abonado)::numeric, 2) AS monto_usd,
               COUNT(DISTINCT p.id) AS num_pagos,
               COUNT(DISTINCT f.id) AS contratos
        FROM pagos_detallados p
        JOIN cuotas c ON p.cuota_id = c.id
        JOIN financiamientos f ON c.financiamiento_id = f.id
        WHERE to_char(p.fecha_pago::timestamp, 'MM') = %s
          AND to_char(p.fecha_pago::timestamp, 'YYYY') = %s
          {motores_filter}
        GROUP BY f.estado
        ORDER BY monto_usd DESC
    """, (mes, anio)).fetchall()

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
    c.value = f'{mes_nombre} {anio}  —  FONPESCA'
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
    raw_conn = conn.conn  # psycopg2 raw connection is extremely fast for Pandas
    ben = pd.read_sql("SELECT * FROM beneficiarios ORDER BY estado, nombre", raw_conn)
    fin = pd.read_sql("SELECT * FROM financiamientos ORDER BY estado, fecha_contrato", raw_conn)
    
    bs_col = current_app.config.get('PAGOS_BS_COL', 'monto_bs_abonado')
    
    pag = pd.read_sql(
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
           ORDER BY p.fecha_pago DESC""",
        raw_conn
    )
    res = pd.read_sql(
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
           ORDER BY f.estado, monto_total_usd DESC""",
        raw_conn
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
    df = pd.read_sql(sql, conn.conn, params=tuple(params) if params else None)
    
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

    sql, params = build_rec_query(estado, municipio, conppa, q, mes_pago, anio_pago, False, estado_cuota)
    
    # Resumen SQL usa la misma lógica pero sin filtro estado_cuota para totales globales
    resumen_sql, params2 = build_rec_query(estado, municipio, conppa, q, mes_pago, anio_pago, False, None)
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
    df      = pd.read_sql(sql,         conn.conn, params=tuple(params))
    df_res  = pd.read_sql(resumen_sql, conn.conn, params=tuple(params2))
    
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
    log_action('EXPORTAR_RECUPERACION', f"estado={estado} mun={municipio} q={q} ec={estado_cuota}", 'recuperacion')
    sufijo = estado or 'todos'
    fname = f"FONPESCA_Recuperacion_{sufijo}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True, download_name=fname)

@reportes_bp.route('/recuperacion/finiquito/<int:fid>')
@login_required
def generar_finiquito(fid):
    conn = get_db()
    f = conn.execute('SELECT * FROM financiamientos WHERE id=%s', (fid,)).fetchone()
    if not f: return jsonify({'error': 'Contrato no encontrado'}), 404
    f = dict(f)
    
    cuotas = conn.execute('SELECT estado_cuota FROM cuotas WHERE financiamiento_id=%s', (fid,)).fetchall()
    if not cuotas:
        return jsonify({'error': 'Este contrato no tiene cuotas generadas'}), 400
    if any(c['estado_cuota'] != 'Pagada' for c in cuotas):
        return jsonify({'error': 'Aún existen cuotas pendientes. El contrato no está 100% solvente.'}), 400
        
    import os
    template_path = os.environ.get('PLANTILLA_FINIQUITO')
    if template_path and os.path.isabs(template_path):
        docx_path = template_path
    else:
        docx_path = os.path.join(current_app.root_path, template_path or 'FORMATO FINIQUITO 2026.docx')
    doc = Document(docx_path)
    
    meses = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
    now = datetime.now()
    mes_actual = meses[now.month - 1]
    anio_actual = str(now.year)
    cedula_fmt = f.get('cedula_beneficiario') or ''
    monto_val = f.get('monto_total_usd') or 0.0
    monto_fmt = f"{monto_val:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')

    for p in doc.paragraphs:
        if 'xxxxxxxx' in p.text: p.text = p.text.replace('xxxxxxxx', f.get('numero_contrato') or '')
        if 'XXXXXXX' in p.text: p.text = p.text.replace('XXXXXXX', f.get('nombre_beneficiario') or '')
        if 'XX XXX XXX' in p.text: p.text = p.text.replace('XX XXX XXX', cedula_fmt)
        if 'XXXXXX' in p.text: p.text = p.text.replace('XXXXXX', f.get('estado') or '')
        if 'XXXXX' in p.text: p.text = p.text.replace('XXXXX', mes_actual)
        if 'XXXX' in p.text: p.text = p.text.replace('XXXX', anio_actual)

    for t in doc.tables:
        for r in t.rows:
            for i, c in enumerate(r.cells):
                if 'XXXXXX' in c.text:
                    c.text = c.text.replace('XXXXXX', f.get('sub_tipo_financiamiento') or '')
                elif 'XXXX' in c.text:
                    if i == 0: c.text = c.text.replace('XXXX', f.get('programa') or '')
                    elif i == 2: c.text = c.text.replace('XXXX', monto_fmt)
    
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    log_action('EXPORTAR_FINIQUITO', f'Contrato: {f.get("numero_contrato")}', 'abonos_read')
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document', as_attachment=True, download_name=f'Finiquito_Solvencia_{f.get("cedula_beneficiario")}.docx')
