import logging
from datetime import datetime
import calendar
from flask import Blueprint, request, jsonify, current_app, send_file
from db.connection import get_db
from utils.security import login_required, require_perm, log_action
from services.finiquito_service import generar_finiquito_docx
from services.contrato_service import validar_o_generar, generar_siguiente_codigo
from db.normalize import normalize_anio


def _add_months(source_date, months):
    """Suma meses a una fecha evitando días inválidos (ej. 31->30/28)."""
    month = source_date.month - 1 + months
    year = source_date.year + month // 12
    month = month % 12 + 1
    day = min(source_date.day, calendar.monthrange(year, month)[1])
    return source_date.replace(year=year, month=month, day=day)


def _calcular_fechas_cuotas(fecha_contrato, total_cuotas):
    """Retorna lista de fechas de cuota: cuota i vence i meses después del contrato."""
    if not fecha_contrato:
        return [None] * total_cuotas
    try:
        base = datetime.strptime(fecha_contrato[:10], '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return [None] * total_cuotas
    return [(_add_months(base, i)).strftime('%Y-%m-%d') for i in range(1, total_cuotas + 1)]


def _sync_beneficiario(conn, cedula, nombre=''):
    """Crea un beneficiario si no existe por cédula. Retorna el id o None."""
    if not cedula:
        return None
    existing = conn.execute(
        'SELECT id FROM beneficiarios WHERE cedula=%s', (cedula,)
    ).fetchone()
    if existing:
        return existing[0]
    c = conn.cursor()
    c.execute(
        'INSERT INTO beneficiarios (nombre, cedula) VALUES (%s, %s) RETURNING id',
        (nombre, cedula)
    )
    return c.fetchone()[0]


logger = logging.getLogger(__name__)

financiamientos_bp = Blueprint('financiamientos', __name__)

@financiamientos_bp.route('', methods=['GET'])
@login_required
def get_financiamientos():
    q         = request.args.get('q', '')
    estado    = request.args.get('estado', '')
    municipio = request.args.get('municipio', '')
    conppa    = request.args.get('conppa', '')
    modalidad = request.args.get('modalidad', '')
    anio      = request.args.get('anio', '')
    tipo_contrato     = request.args.get('tipo_contrato', '')
    origen            = request.args.get('origen', '')
    tipo_financ       = request.args.get('tipo_financiamiento', '')
    sub_tipo_financ   = request.args.get('sub_tipo_financiamiento', '')
    programa          = request.args.get('programa', '')
    exc_ministerial   = request.args.get('excepcion_ministerial', '')
    page      = int(request.args.get('page', 1))
    per_page  = int(request.args.get('per_page', 50))
    offset    = (page - 1) * per_page
    conn = get_db()
    filters, params = [], []
    if q:
        filters.append(
            "(nombre_beneficiario LIKE %s OR numero_contrato LIKE %s OR cedula_beneficiario LIKE %s)"
        )
        params += [f'%{q}%', f'%{q}%', f'%{q}%']
    if estado:    filters.append("estado=%s");         params.append(estado)
    if municipio: filters.append("municipio LIKE %s"); params.append(f'%{municipio}%')
    if conppa:    filters.append("conppa LIKE %s");    params.append(f'%{conppa}%')
    if modalidad: filters.append("modalidad=%s");      params.append(modalidad)
    if anio:      filters.append("anio=%s");           params.append(anio)
    if tipo_contrato:   filters.append("tipo_contrato=%s");         params.append(tipo_contrato)
    if origen:          filters.append("origen=%s");                params.append(origen)
    if tipo_financ:     filters.append("tipo_financiamiento=%s");   params.append(tipo_financ)
    if sub_tipo_financ: filters.append("sub_tipo_financiamiento=%s"); params.append(sub_tipo_financ)
    if programa:        filters.append("programa=%s");              params.append(programa)
    if exc_ministerial in ('true', 'false'):
        if exc_ministerial == 'true':
            filters.append("origen = 'ESPECIAL'")
        else:
            filters.append("origen IS DISTINCT FROM 'ESPECIAL'")
    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    total = conn.execute(
        f"SELECT COUNT(*) FROM financiamientos {where}", params
    ).fetchone()[0]
    rows = conn.execute(
        f"SELECT *, (origen = 'ESPECIAL') AS es_excepcion_ministerial "
        f"FROM financiamientos {where} "
        "ORDER BY fecha_contrato DESC LIMIT %s OFFSET %s",
        params + [per_page, offset]
    ).fetchall()
    return jsonify({'total': total, 'data': [dict(r) for r in rows]})


@financiamientos_bp.route('/filtros', methods=['GET'])
@login_required
def get_financiamientos_filtros():
    """Valores distintos para poblar los filtros de clasificación/dominio (FASE 7)."""
    conn = get_db()
    def distinct(column):
        rows = conn.execute(
            f"SELECT DISTINCT {column} AS v FROM financiamientos "
            f"WHERE {column} IS NOT NULL AND TRIM({column}) <> '' ORDER BY 1"
        ).fetchall()
        return [r['v'] for r in rows]
    return jsonify({
        'tipos_contrato': distinct('tipo_contrato'),
        'origenes': distinct('origen'),
        'tipos_financiamiento': distinct('tipo_financiamiento'),
        'sub_tipos_financiamiento': distinct('sub_tipo_financiamiento'),
        'programas': distinct('programa'),
    })

@financiamientos_bp.route('/correlativo', methods=['GET'])
@login_required
def get_correlativo():
    """Devuelve el siguiente numero_contrato correlativo por estado (preview).

    No inserta nada; solo calcula el siguiente SEQ para (estado, anio, modalidad).
    Query params: estado, anio, modalidad.
    """
    estado = request.args.get('estado', '')
    anio = request.args.get('anio', '')
    modalidad = request.args.get('modalidad', '')
    if not estado or not anio or not modalidad:
        return jsonify({'error': 'Faltan estado, anio o modalidad'}), 400
    codigo, err = generar_siguiente_codigo(estado, anio, modalidad)
    if err:
        return jsonify({'error': err}), 400
    return jsonify({'ok': True, 'numero_contrato': codigo})

@financiamientos_bp.route('/<int:fid>', methods=['GET'])
@login_required
def get_financiamiento(fid):
    """Obtiene financiamiento con cuotas, pagos e integrantes en una sola query con JSON_AGG."""
    conn = get_db()
    bs_col = current_app.config.get('PAGOS_BS_COL', 'monto_bs_abonado')

    # Single query with JSON_AGG for all related data
    sql = f"""
        SELECT 
            f.*,
            COALESCE((
                SELECT json_agg(cuota ORDER BY cuota.numero_cuota)
                FROM (
                    SELECT 
                        c.id, c.numero_cuota, c.fecha_cuota, c.monto_cuota,
                        c.estado_cuota, c.observaciones, c.modificado,
                        COALESCE(SUM(p.monto_usd_abonado),0) AS total_abonado,
                        COALESCE(SUM(p.{bs_col}),0) AS total_abonado_bs,
                        GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0)) AS saldo_pendiente,
                        CASE
                            WHEN COALESCE(SUM(p.monto_usd_abonado),0) = 0 THEN 'Pendiente'
                            WHEN COALESCE(SUM(p.monto_usd_abonado),0) >= COALESCE(c.monto_cuota,0) THEN 'Pagada'
                            ELSE 'Abonada'
                        END AS estado_cuota_calc,
                        (
                            SELECT json_agg(pago ORDER BY pago.fecha_pago DESC, pago.id DESC)
                            FROM (
                                SELECT 
                                    p.id, p.cuota_id, p.{bs_col} AS monto_bs_abonado,
                                    p.tasa_bcv_dia, p.monto_usd_abonado, p.fecha_pago,
                                    p.metodo_pago, p.numero_referencia, p.observaciones,
                                    p.registrado_por, p.creado,
                                    u.nombre_completo AS registrado_nombre
                                FROM pagos_detallados p
                                LEFT JOIN usuarios u ON u.id = p.registrado_por
                                WHERE p.cuota_id = c.id
                            ) pago
                        ) AS pagos
                    FROM cuotas c
                    LEFT JOIN pagos_detallados p ON p.cuota_id = c.id
                    WHERE c.financiamiento_id = f.id
                    GROUP BY c.id
                ) cuota
            ), '[]'::json) AS cuotas,
            COALESCE((
                SELECT json_agg(i ORDER BY i.id)
                FROM financiamiento_integrantes i
                WHERE i.financiamiento_id = f.id
            ), '[]'::json) AS integrantes
        FROM financiamientos f
        WHERE f.id = %s
    """
    row = conn.execute(sql, (fid,)).fetchone()
    if not row:
        return ('', 404)

    r = dict(row)
    # Asegurar estado_cuota en cada cuota (fallback a estado_cuota_calc)
    for c in r.get('cuotas', []) or []:
        if c.get('estado_cuota') is None:
            c['estado_cuota'] = c.get('estado_cuota_calc', 'Pendiente')

    return jsonify({
        'financiamiento': r,
        'cuotas': r.get('cuotas', []),
        'pagos': [],  # Incluidos dentro de cada cuota
        'integrantes': r.get('integrantes', [])
    })

@financiamientos_bp.route('/detalle-contrato/<int:cuota_id>', methods=['GET'])
@login_required
def rec_detalle_contrato(cuota_id):
    conn = get_db()
    cuota_row = conn.execute(
        "SELECT financiamiento_id FROM cuotas WHERE id=%s", (cuota_id,)
    ).fetchone()
    if not cuota_row:
        return ('', 404)
    return get_financiamiento(cuota_row['financiamiento_id'])

@financiamientos_bp.route('/<int:fid>', methods=['DELETE'])
@require_perm('fin_write')
def delete_financiamiento(fid):
    conn = get_db()
    try:
        conn.execute("DELETE FROM pagos_detallados WHERE cuota_id IN (SELECT id FROM cuotas WHERE financiamiento_id=%s)", (fid,))
        conn.execute("DELETE FROM financiamiento_integrantes WHERE financiamiento_id=%s", (fid,))
        conn.execute("DELETE FROM cuotas WHERE financiamiento_id=%s", (fid,))
        conn.execute("DELETE FROM financiamientos WHERE id=%s", (fid,))
        conn.commit()
        log_action('ELIMINAR_FINANCIAMIENTO', f"ID: {fid}", 'financiamientos')
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("delete_financiamiento: %s", e)
        return jsonify({'error': 'No se pudo eliminar el financiamiento'}), 500

@financiamientos_bp.route('', methods=['POST'])
@require_perm('fin_write')
def create_financiamiento():
    d = request.json
    # Normalizar nombres de campos del frontend → DB
    if 'sub_tipo' in d and 'sub_tipo_financiamiento' not in d:
        d['sub_tipo_financiamiento'] = d.pop('sub_tipo')
    if 'cantidad' in d and 'cantidad_insumos' not in d:
        d['cantidad_insumos'] = d.pop('cantidad')
    if 'gastos_admin_usd' in d and 'gastos_adm_usd' not in d:
        d['gastos_adm_usd'] = d.pop('gastos_admin_usd')
    required = ['cedula_beneficiario', 'nombre_beneficiario', 'modalidad', 'monto_total_usd', 'total_cuotas']
    missing = [f for f in required if not d.get(f)]
    if missing:
        return jsonify({'error': f'Faltan campos obligatorios: {", ".join(missing)}'}), 400
    if not d.get('anio') and d.get('fecha_contrato'):
        d['anio'] = d['fecha_contrato'][:4]
    d['anio'] = normalize_anio(d.get('anio'))
    conn = get_db()
    # FASE 3: generar correlativo por estado si el numero_contrato viene vacio.
    numero, err_num, generado = validar_o_generar(
        d.get('numero_contrato'), d.get('estado'), d.get('anio'), d.get('modalidad'), conn=conn
    )
    if err_num:
        conn.rollback()
        return jsonify({'error': err_num}), 400
    d['numero_contrato'] = numero
    try:
        c = conn.cursor()
        ben_id = _sync_beneficiario(conn, d.get('cedula_beneficiario'), d.get('nombre_beneficiario'))
        c.execute(
            '''INSERT INTO financiamientos
               (anio,fecha_contrato,tipo_contrato,numero_contrato,estado,municipio,parroquia,
                conppa,comunidad_pesquera,nombre_beneficiario,cedula_beneficiario,beneficiario_id,origen,
                modalidad,tipo_financiamiento,sub_tipo_financiamiento,artes_de_pesca,programa,
                descripcion_insumo,cantidad_insumos,tasa_bcv,fecha_tasa_bcv,costo_insumos_usd,
                gastos_adm_usd,monto_capital_usd,monto_intereses_usd,monto_total_usd,
                total_cuotas,valor_cuota_usd,serial_insumo,observaciones)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
            (
                d.get('anio'), d.get('fecha_contrato'), d.get('tipo_contrato'),
                d.get('numero_contrato'), d.get('estado'), d.get('municipio'),
                d.get('parroquia'), d.get('conppa'), d.get('comunidad_pesquera'),
                d.get('nombre_beneficiario'), d.get('cedula_beneficiario'),
                ben_id,
                d.get('origen'), d.get('modalidad'), d.get('tipo_financiamiento'),
                d.get('sub_tipo_financiamiento'), d.get('artes_de_pesca'),
                d.get('programa'), d.get('descripcion_insumo'),
                d.get('cantidad_insumos'), d.get('tasa_bcv'), d.get('fecha_tasa_bcv'),
                d.get('costo_insumos_usd'), d.get('gastos_adm_usd'),
                d.get('monto_capital_usd'), d.get('monto_intereses_usd'),
                d.get('monto_total_usd'), d.get('total_cuotas'),
                d.get('valor_cuota_usd'), d.get('serial_insumo'),
                d.get('observaciones')
            )
        )
        row = c.fetchone()
        fin_id = row['id'] if row else None
        if not fin_id:
            conn.rollback()
            return jsonify({'error': 'Ya existe un financiamiento con ese número de contrato'}), 409
        total_c = int(d.get('total_cuotas') or 0)
        valor_c = float(d.get('valor_cuota_usd') or 0)
        if total_c > 0:
            from psycopg2.extras import execute_values
            fechas = _calcular_fechas_cuotas(d.get('fecha_contrato'), total_c)
            cuota_rows = [
                (fin_id, d.get('numero_contrato'), i, valor_c, fechas[i - 1])
                for i in range(1, total_c + 1)
            ]
            execute_values(
                c,
                'INSERT INTO cuotas(financiamiento_id,numero_contrato,numero_cuota,monto_cuota,fecha_cuota) VALUES %s',
                cuota_rows
            )
        # ── Integrantes (colectivo / grupo solidario) ──
        integrantes = d.get('integrantes', [])
        for integ in integrantes:
            if not integ.get('beneficiario_id') and integ.get('cedula'):
                integ['beneficiario_id'] = _sync_beneficiario(conn, integ.get('cedula'), integ.get('nombre'))
            c.execute(
                '''INSERT INTO financiamiento_integrantes
                   (financiamiento_id,beneficiario_id,nombre,cedula,telefono,sexo,monto_individual,observaciones)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
                (fin_id, integ.get('beneficiario_id'), integ.get('nombre',''),
                 integ.get('cedula',''), integ.get('telefono'), integ.get('sexo'),
                 integ.get('monto_individual'), integ.get('observaciones'))
            )
        conn.commit()
        log_action(
            'CREAR_FINANCIAMIENTO',
            f"Contrato: {d.get('numero_contrato')} | "
            f"{d.get('nombre_beneficiario')} | ${d.get('monto_total_usd')}",
            'financiamientos'
        )
        return jsonify({'id': fin_id, 'ok': True, 'numero_contrato': d.get('numero_contrato'), 'generado': generado})
    except Exception as e:
        conn.rollback()
        logger.error("create_financiamiento: %s", e)
        # Detectar violación de UNIQUE en numero_contrato → 409
        if 'unique' in str(e).lower() or 'duplicate' in str(e).lower() or 'numero_contrato' in str(e).lower():
            return jsonify({'error': 'Ya existe un financiamiento con ese número de contrato'}), 409
        return jsonify({'error': 'Error al crear financiamiento'}), 500

@financiamientos_bp.route('/<int:fid>', methods=['PUT'])
@require_perm('fin_write')
def update_financiamiento(fid):
    d = request.json
    # Normalizar nombres de campos del frontend → DB
    if 'sub_tipo' in d and 'sub_tipo_financiamiento' not in d:
        d['sub_tipo_financiamiento'] = d.pop('sub_tipo')
    if 'cantidad' in d and 'cantidad_insumos' not in d:
        d['cantidad_insumos'] = d.pop('cantidad')
    if 'gastos_admin_usd' in d and 'gastos_adm_usd' not in d:
        d['gastos_adm_usd'] = d.pop('gastos_admin_usd')
    if not d.get('anio') and d.get('fecha_contrato'):
        d['anio'] = d['fecha_contrato'][:4]
    d['anio'] = normalize_anio(d.get('anio'))
    conn = get_db()
    try:
        # FASE 3: si el numero_contrato viene vacio al editar, conservar el existente.
        if not d.get('numero_contrato'):
            actual = conn.execute(
                'SELECT "numero_contrato" FROM financiamientos WHERE id=%s', (fid,)
            ).fetchone()
            if actual and actual['numero_contrato']:
                d['numero_contrato'] = actual['numero_contrato']
        conn.execute(
            '''UPDATE financiamientos SET anio=%s,fecha_contrato=%s,tipo_contrato=%s,
               numero_contrato=%s,estado=%s,municipio=%s,parroquia=%s,conppa=%s,comunidad_pesquera=%s,
               nombre_beneficiario=%s,cedula_beneficiario=%s,origen=%s,modalidad=%s,
               tipo_financiamiento=%s,sub_tipo_financiamiento=%s,artes_de_pesca=%s,programa=%s,
               descripcion_insumo=%s,cantidad_insumos=%s,tasa_bcv=%s,fecha_tasa_bcv=%s,
               costo_insumos_usd=%s,
               gastos_adm_usd=%s,monto_capital_usd=%s,monto_intereses_usd=%s,monto_total_usd=%s,
               total_cuotas=%s,valor_cuota_usd=%s,serial_insumo=%s,observaciones=%s,
               modificado=CURRENT_TIMESTAMP WHERE id=%s''',
            (
                d.get('anio'), d.get('fecha_contrato'), d.get('tipo_contrato'),
                d.get('numero_contrato'), d.get('estado'), d.get('municipio'),
                d.get('parroquia'), d.get('conppa'), d.get('comunidad_pesquera'),
                d.get('nombre_beneficiario'), d.get('cedula_beneficiario'),
                d.get('origen'), d.get('modalidad'), d.get('tipo_financiamiento'),
                d.get('sub_tipo_financiamiento'), d.get('artes_de_pesca'),
                d.get('programa'), d.get('descripcion_insumo'),
                d.get('cantidad_insumos'), d.get('tasa_bcv'), d.get('fecha_tasa_bcv'),
                d.get('costo_insumos_usd'), d.get('gastos_adm_usd'),
                d.get('monto_capital_usd'), d.get('monto_intereses_usd'),
                d.get('monto_total_usd'), d.get('total_cuotas'),
                d.get('valor_cuota_usd'), d.get('serial_insumo'),
                d.get('observaciones'), fid
            )
        )
        # ── Sincronizar cuotas ──
        total_c = int(d.get('total_cuotas') or 0)
        valor_c = float(d.get('valor_cuota_usd') or 0)
        if total_c > 0:
            fechas = _calcular_fechas_cuotas(d.get('fecha_contrato'), total_c)
            existentes = conn.execute(
                'SELECT id, numero_cuota FROM cuotas WHERE financiamiento_id=%s ORDER BY numero_cuota',
                (fid,)
            ).fetchall()
            existentes_count = len(existentes)
            # Actualizar fecha_cuota de cuotas existentes
            for idx, row in enumerate(existentes):
                if idx < len(fechas) and fechas[idx]:
                    conn.execute(
                        'UPDATE cuotas SET fecha_cuota=%s, monto_cuota=%s WHERE id=%s',
                        (fechas[idx], valor_c, row['id'])
                    )
            # Agregar cuotas faltantes
            if total_c > existentes_count:
                from psycopg2.extras import execute_values
                cur = conn.cursor()
                nuevas = [
                    (fid, d.get('numero_contrato'), i, valor_c, fechas[i - 1])
                    for i in range(existentes_count + 1, total_c + 1)
                ]
                execute_values(
                    cur,
                    'INSERT INTO cuotas(financiamiento_id,numero_contrato,numero_cuota,monto_cuota,fecha_cuota) VALUES %s',
                    nuevas
                )
            # Eliminar cuotas sobrantes (solo las que no tienen pagos)
            if total_c < existentes_count:
                conn.execute(
                    '''DELETE FROM cuotas WHERE financiamiento_id=%s AND numero_cuota>%s
                       AND id NOT IN (SELECT cuota_id FROM pagos_detallados WHERE cuota_id IS NOT NULL)''',
                    (fid, total_c)
                )
        # ── Sincronizar beneficiario principal ──
        ben_id = _sync_beneficiario(conn, d.get('cedula_beneficiario'), d.get('nombre_beneficiario'))
        if ben_id:
            conn.execute('UPDATE financiamientos SET beneficiario_id=%s WHERE id=%s', (ben_id, fid))
        # ── Actualizar integrantes ──
        integrantes = d.get('integrantes')
        if integrantes is not None:
            conn.execute('DELETE FROM financiamiento_integrantes WHERE financiamiento_id=%s', (fid,))
            for integ in integrantes:
                if not integ.get('beneficiario_id') and integ.get('cedula'):
                    integ['beneficiario_id'] = _sync_beneficiario(conn, integ.get('cedula'), integ.get('nombre'))
                conn.execute(
                    '''INSERT INTO financiamiento_integrantes
                       (financiamiento_id,beneficiario_id,nombre,cedula,telefono,sexo,monto_individual,observaciones)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
                    (fid, integ.get('beneficiario_id'), integ.get('nombre',''),
                     integ.get('cedula',''), integ.get('telefono'), integ.get('sexo'),
                     integ.get('monto_individual'), integ.get('observaciones'))
                )
        conn.commit()
        log_action(
            'EDITAR_FINANCIAMIENTO',
            f"ID:{fid} Contrato:{d.get('numero_contrato')}",
            'financiamientos'
        )
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("update_financiamiento: %s", e)
        return jsonify({'error': 'Error al actualizar financiamiento'}), 500


# ═══════════════════ FINIQUITO ═══════════════════

@financiamientos_bp.route('/<int:fid>/finiquito')
@login_required
def finiquito(fid):
    """Genera finiquito DOCX para un financiamiento con todas las cuotas pagadas."""
    conn = get_db()
    try:
        f = conn.execute(
            'SELECT * FROM financiamientos WHERE id=%s', (fid,)
        ).fetchone()
        if not f:
            return jsonify({'error': 'Financiamiento no encontrado'}), 404

        cuotas = conn.execute(
            '''SELECT c.*, COALESCE((
                 SELECT SUM(p.monto_usd_abonado) FROM pagos_detallados p WHERE p.cuota_id = c.id
               ), 0) AS abonado_usd
               FROM cuotas c WHERE c.financiamiento_id=%s ORDER BY c.numero_cuota''',
            (fid,)
        ).fetchall()

        if not cuotas:
            return jsonify({'error': 'Sin cuotas registradas'}), 400

        # Considera pagada si estado='Pagada' O el abonado cubre el monto (contratos importados con estado NULL)
        todas_pagadas = all(
            c.get('estado_cuota') == 'Pagada'
            or (c.get('monto_cuota') or 0) - (c.get('abonado_usd') or 0) <= 0.01
            for c in cuotas
        )
        if not todas_pagadas:
            return jsonify({'error': 'No todas las cuotas están pagadas'}), 400

        docx_bytes = generar_finiquito_docx(dict(f))
        from flask import Response
        return Response(
            docx_bytes,
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            headers={
                'Content-Disposition': f'attachment; filename=FINIQUITO_{f.get("numero_contrato","SIN")}.docx'
            }
        )
    except Exception as e:
        logger.error("finiquito: %s", e)
        return jsonify({'error': 'Error generando finiquito'}), 500
