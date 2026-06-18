import logging
from flask import Blueprint, request, jsonify
from db.connection import get_db
from utils.security import login_required, require_perm, log_action

logger = logging.getLogger(__name__)

beneficiarios_bp = Blueprint('beneficiarios', __name__)

@beneficiarios_bp.route('', methods=['GET'])
@login_required
def get_beneficiarios():
    q        = request.args.get('q', '')
    estado   = request.args.get('estado', '')
    page     = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 50))
    offset   = (page - 1) * per_page
    conn = get_db()
    filters, params = [], []
    if q:
        filters.append("(nombre ILIKE %s OR cedula ILIKE %s)")
        params += [f'%{q}%', f'%{q}%']
    if estado:
        filters.append("estado=%s")
        params.append(estado)
    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    total = conn.execute(
        f"SELECT COUNT(*) FROM beneficiarios {where}", params
    ).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM beneficiarios {where} ORDER BY nombre LIMIT %s OFFSET %s",
        params + [per_page, offset]
    ).fetchall()
    return jsonify({'total': total, 'data': [dict(r) for r in rows]})

@beneficiarios_bp.route('', methods=['POST'])
@require_perm('ben_write')
def create_beneficiario():
    d = request.json
    conn = get_db()
    try:
        c = conn.cursor()
        c.execute(
            '''INSERT INTO beneficiarios
               (nombre,cedula,telefono,estado,municipio,parroquia,
                conppa,comunidad_pesquera,sexo,edad,fecha_nacimiento,ciudad)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
            (d.get('nombre'), d.get('cedula'), d.get('telefono'),
             d.get('estado'), d.get('municipio'), d.get('parroquia'),
             d.get('conppa'), d.get('comunidad_pesquera'), d.get('sexo'),
             d.get('edad'), d.get('fecha_nacimiento'), d.get('ciudad'))
        )
        new_id = c.fetchone()[0]
        conn.commit()
        log_action('CREAR_BENEFICIARIO', f"{d.get('nombre')} - {d.get('cedula')}", 'beneficiarios')
        return jsonify({'id': new_id, 'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("create_beneficiario: %s", e)
        return jsonify({'error': 'Error al crear beneficiario'}), 500

@beneficiarios_bp.route('/<int:bid>', methods=['PUT'])
@require_perm('ben_write')
def update_beneficiario(bid):
    d = request.json
    conn = get_db()
    try:
        conn.execute(
            '''UPDATE beneficiarios SET nombre=%s,cedula=%s,telefono=%s,estado=%s,municipio=%s,
               parroquia=%s,conppa=%s,comunidad_pesquera=%s,sexo=%s,edad=%s,fecha_nacimiento=%s,ciudad=%s,
               modificado=CURRENT_TIMESTAMP WHERE id=%s''',
            (d.get('nombre'), d.get('cedula'), d.get('telefono'),
             d.get('estado'), d.get('municipio'), d.get('parroquia'),
             d.get('conppa'), d.get('comunidad_pesquera'), d.get('sexo'),
             d.get('edad'), d.get('fecha_nacimiento'), d.get('ciudad'), bid)
        )
        conn.commit()
        log_action('EDITAR_BENEFICIARIO', f"ID: {bid}", 'beneficiarios')
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("update_beneficiario: %s", e)
        return jsonify({'error': 'Error al actualizar beneficiario'}), 500

@beneficiarios_bp.route('/<int:bid>', methods=['GET'])
@login_required
def get_beneficiario(bid):
    conn = get_db()
    rows = conn.execute("SELECT * FROM beneficiarios WHERE id=%s", (bid,)).fetchall()
    if not rows:
        return jsonify({'error': 'No encontrado'}), 404
    return jsonify({'data': dict(rows[0])})

@beneficiarios_bp.route('/<int:bid>', methods=['DELETE'])
@require_perm('ben_write')
def delete_beneficiario(bid):
    conn = get_db()
    try:
        rel = conn.execute(
            "SELECT COUNT(*) FROM financiamientos WHERE beneficiario_id=%s OR cedula_beneficiario=(SELECT cedula FROM beneficiarios WHERE id=%s)",
            (bid, bid)
        ).fetchone()[0]
        if rel > 0:
            return jsonify({'error': 'No se puede eliminar: tiene financiamientos asociados'}), 400
        conn.execute("DELETE FROM beneficiarios WHERE id=%s", (bid,))
        conn.commit()
        log_action('ELIMINAR_BENEFICIARIO', f"ID: {bid}", 'beneficiarios')
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("delete_beneficiario: %s", e)
        return jsonify({'error': 'Error al eliminar beneficiario'}), 500

@beneficiarios_bp.route('/check-solvencia/<cedula>', methods=['GET'])
@login_required
def check_solvencia(cedula):
    conn = get_db()
    data = conn.execute('''
        SELECT 
            f.id as fin_id,
            f.numero_contrato,
            f.modalidad,
            SUM(c.monto_cuota) as total_contrato,
            COALESCE((
                SELECT SUM(p.monto_usd_abonado)
                FROM pagos_detallados p
                JOIN cuotas c2 ON p.cuota_id = c2.id
                WHERE c2.financiamiento_id = f.id
            ), 0) as total_abonado
        FROM financiamientos f
        JOIN cuotas c ON c.financiamiento_id = f.id
        WHERE f.cedula_beneficiario = %s 
           OR f.beneficiario_id = (SELECT id FROM beneficiarios WHERE cedula = %s)
        GROUP BY f.id, f.numero_contrato, f.modalidad
    ''', (cedula, cedula)).fetchall()
    
    deuda_total = 0
    contratos_pendientes = []
    
    for row in data:
        row = dict(row)
        pendiente = round(row['total_contrato'] - row['total_abonado'], 4)
        if pendiente > 0.01:
            deuda_total += pendiente
            contratos_pendientes.append({
                'numero_contrato': row['numero_contrato'],
                'monto_pendiente': round(pendiente, 2),
                'modalidad': row['modalidad']
            })
            
    return jsonify({
        'es_solvente': len(contratos_pendientes) == 0,
        'deuda_total': round(deuda_total, 2),
        'contratos_pendientes': contratos_pendientes
    })
