import logging
from flask import Blueprint, request, jsonify, session
from db.connection import get_db
from utils.security import login_required, require_perm, log_action
from services.payment_service import registrar_abono_service
from db.queries import build_rec_query

logger = logging.getLogger(__name__)

pagos_bp = Blueprint('pagos', __name__)

@pagos_bp.route('/abonos', methods=['POST'])
@require_perm('abonos_write')
def registrar_abono():
    d         = request.json
    cuota_id  = d.get('cuota_id')
    monto_bs  = float(d.get('monto_bs_abonado', 0))
    tasa      = float(d.get('tasa_bcv_dia', 0))

    if not cuota_id or monto_bs <= 0 or tasa <= 0:
        return jsonify({'error': 'Datos incompletos o invalidos'}), 400

    user_id = session.get('user_id')
    res, err, status = registrar_abono_service(cuota_id, monto_bs, tasa, user_id, d)
    
    if err:
        return jsonify({'error': err}), status
    
    log_action('REGISTRAR_ABONO', res['log_msg'], 'recuperacion')
    resp = {
        'ok': res['ok'],
        'monto_usd': res['monto_usd'],
        'cuotas_afectadas': res['cuotas_afectadas'],
    }
    # FASE 12: al registrar un abono se genera el comprobante digital.
    pago_id = res.get('pago_id')
    if pago_id:
        resp['recibo_id'] = pago_id
        resp['recibo_url'] = f'/fonpesca/api/abonos/{pago_id}/recibo'
    return jsonify(resp)

@pagos_bp.route('/abonos/<int:abono_id>', methods=['DELETE'])
@require_perm('abonos_write')
def eliminar_abono(abono_id):
    conn = get_db()
    try:
        p = conn.execute(
            "SELECT * FROM pagos_detallados WHERE id=%s", (abono_id,)
        ).fetchone()
        if not p:
            return jsonify({'error': 'No encontrado'}), 404

        cuota_id = p['cuota_id']
        conn.execute("DELETE FROM pagos_detallados WHERE id=%s", (abono_id,))

        cuota = conn.execute("SELECT monto_cuota FROM cuotas WHERE id=%s", (cuota_id,)).fetchone()
        if cuota:
            nuevo_total = round(
                conn.execute(
                    "SELECT COALESCE(SUM(monto_usd_abonado), 0) FROM pagos_detallados WHERE cuota_id=%s",
                    (cuota_id,)
                ).fetchone()[0], 4
            )
            monto_cuota_val = float(cuota['monto_cuota'] or 0)
            if nuevo_total >= monto_cuota_val and monto_cuota_val > 0:
                nuevo_estado = 'Pagada'
            elif nuevo_total > 0:
                nuevo_estado = 'Abonada'
            else:
                nuevo_estado = 'Pendiente'
            conn.execute(
                "UPDATE cuotas SET estado_cuota=%s, modificado=CURRENT_TIMESTAMP WHERE id=%s",
                (nuevo_estado, cuota_id)
            )

        conn.commit()
        log_action('ELIMINAR_ABONO', f"ID abono: {abono_id}", 'recuperacion')
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("eliminar_abono: %s", e)
        return jsonify({'error': 'Error al eliminar abono'}), 500


@pagos_bp.route('/abonos/<int:abono_id>/recibo', methods=['GET'])
@login_required
def recibo_abono(abono_id):
    """Genera el COMPROBANTE DE PAGO digital de un abono (FASE 12)."""
    conn = get_db()
    try:
        p = conn.execute(
            "SELECT * FROM pagos_detallados WHERE id=%s", (abono_id,)
        ).fetchone()
        if not p:
            return jsonify({'error': 'Abono no encontrado'}), 404

        c = conn.execute(
            "SELECT * FROM cuotas WHERE id=%s", (p['cuota_id'],)
        ).fetchone()
        f = None
        if c:
            f = conn.execute(
                "SELECT * FROM financiamientos WHERE id=%s", (c['financiamiento_id'],)
            ).fetchone()

        contexto = _contexto_recibo(conn, dict(p), dict(c) if c else {}, dict(f) if f else {})

        from services.recibo_service import generar_recibo_docx
        docx_bytes = generar_recibo_docx(
            dict(p), dict(c) if c else {}, dict(f) if f else {}, contexto
        )
        from flask import Response
        num_contrato = (f.get('numero_contrato') if f else None) or 'SIN'
        log_action('EXPORTAR_RECIBO', f'Abono: {abono_id} contrato: {num_contrato}', 'abonos_read')
        return Response(
            docx_bytes,
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            headers={
                'Content-Disposition': (
                    f'attachment; filename=COMPROBANTE_{num_contrato}_{abono_id}.docx'
                )
            }
        )
    except Exception as e:
        logger.error("recibo_abono: %s", e)
        return jsonify({'error': 'Error generando recibo'}), 500


def _contexto_recibo(conn, pago, cuota, financiamiento):
    """Calcula los valores extra del comprobante (totales, teléfono, QR).

    pago/cuota/financiamiento: dicts (o vacíos). Requiere `conn` para
    consultar totales abonados, teléfono del beneficiario y modelo del motor.
    """
    contexto = {}
    if not pago:
        return contexto

    contexto['nro_recibo'] = pago.get('id')

    fin = financiamiento or {}
    if fin.get('id'):
        total_abonado = conn.execute(
            """SELECT COALESCE(SUM(pd.monto_usd_abonado), 0)
               FROM pagos_detallados pd
               JOIN cuotas cc ON cc.id = pd.cuota_id
               WHERE cc.financiamiento_id = %s""",
            (fin['id'],)
        ).fetchone()[0]
        total_abonado = float(total_abonado or 0)
        contexto['total_abonado_usd'] = total_abonado
        monto_fin = float(fin.get('monto_total_usd') or 0)
        contexto['saldo_usd'] = max(0.0, monto_fin - total_abonado)

        ced = fin.get('cedula_beneficiario')
        if ced:
            b = conn.execute(
                "SELECT telefono FROM beneficiarios WHERE cedula = %s", (ced,)
            ).fetchone()
            if b and b['telefono']:
                contexto['telefono'] = b['telefono']

        if fin.get('serial_insumo'):
            contexto['serial_modelo'] = fin['serial_insumo']
        else:
            r = conn.execute(
                "SELECT modelo_motor FROM renov_parque_motor "
                "WHERE numero_contrato = %s LIMIT 1",
                (fin.get('numero_contrato'),)
            ).fetchone()
            if r and r['modelo_motor']:
                contexto['serial_modelo'] = r['modelo_motor']

    if cuota:
        contexto['concepto'] = (
            f"Abono a la cuota N° {cuota.get('numero_cuota')} "
            f"del contrato {financiamiento.get('numero_contrato') or ''}"
        ).strip()

    try:
        from flask import request as _req
        contexto['enlace_qr'] = (
            f"{_req.url_root.rstrip('/')}/fonpesca/api/abonos/{pago.get('id')}/recibo"
        )
    except Exception:
        pass

    return contexto



@pagos_bp.route('/cuotas/pendientes', methods=['GET'])
@login_required
def cuotas_pendientes():
    estado       = request.args.get('estado', '')
    municipio    = request.args.get('municipio', '')
    conppa       = request.args.get('conppa', '')
    q            = request.args.get('q', '')
    estado_cuota = request.args.get('estado_cuota', '')
    mes_pago     = request.args.get('mes_pago', '')
    anio_pago    = request.args.get('anio_pago', '')
    motores      = request.args.get('motores', 'false').lower() == 'true'
    fecha_desde  = request.args.get('fecha_desde', '')
    fecha_hasta  = request.args.get('fecha_hasta', '')
    origen       = request.args.get('origen', '')
    programa     = request.args.get('programa', '')
    tipo_financ  = request.args.get('tipo_financiamiento', '')

    sql, params = build_rec_query(estado, municipio, conppa, q, mes_pago, anio_pago, motores, estado_cuota, fecha_desde, fecha_hasta, origen, programa, tipo_financ)
    conn = get_db()
    rows = conn.execute(sql, params).fetchall()
    data = [dict(r) for r in rows]
    
    # Calcular deuda_total en Python (evita window function costosa)
    from db.queries import calculate_deuda_total
    deuda_map = calculate_deuda_total(data)
    for row in data:
        fid = row.get('financiamiento_id')
        row['deuda_total'] = deuda_map.get(fid, 0)
    
    return jsonify(data)

@pagos_bp.route('/municipios', methods=['GET'])
@login_required
def get_municipios():
    estado = request.args.get('estado', '')
    conn = get_db()
    sql = "SELECT DISTINCT municipio FROM financiamientos WHERE municipio IS NOT NULL"
    params = []
    if estado:
        sql += " AND estado=%s"
        params.append(estado)
    rows = conn.execute(sql + " ORDER BY municipio", params).fetchall()
    return jsonify([r[0] for r in rows if r[0]])

@pagos_bp.route('/conppas', methods=['GET'])
@login_required
def get_conppas():
    estado = request.args.get('estado', '')
    municipio = request.args.get('municipio', '')
    conn = get_db()
    sql = "SELECT DISTINCT conppa FROM financiamientos WHERE conppa IS NOT NULL"
    params = []
    if estado:
        sql += " AND estado=%s"
        params.append(estado)
    if municipio:
        sql += " AND municipio=%s"
        params.append(municipio)
    rows = conn.execute(sql + " ORDER BY conppa", params).fetchall()
    return jsonify([r[0] for r in rows if r[0]])

@pagos_bp.route('/anios', methods=['GET'])
@login_required
def get_anios():
    conn = get_db()
    rows = conn.execute("""
        SELECT DISTINCT COALESCE(NULLIF(anio,''), to_char(NULLIF(fecha_contrato,'')::timestamp,'YYYY'), to_char(creado::timestamp,'YYYY')) AS year
        FROM financiamientos
        ORDER BY year DESC
    """).fetchall()
    return jsonify([r[0] for r in rows if r[0]])
