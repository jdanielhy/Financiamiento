from flask import Blueprint, request, jsonify, session
from db.connection import get_db
from utils.security import login_required, require_perm, log_action
import logging

logger = logging.getLogger(__name__)

solicitudes_bp = Blueprint('solicitudes', __name__)

COLS = [
    'anio', 'nombre_apellido', 'cedula_identidad', 'telefonos',
    'estado', 'municipio', 'parroquia', 'comunidad_pesquera', 'conppa', 'otro',
    'artes_de_pesca', 'reparacion_embarcacion', 'embarcacion_nueva',
    'reparacion_motor', 'motor_nuevo', 'actividades_conexas',
    'programa_tejiendo_redes', 'posee_financiamiento_otorgado',
    'otras_solicitudes', 'observaciones', 'acampada'
]


def solicitud_to_dict(row):
    d = dict(row)
    for k in ('reparacion_embarcacion', 'embarcacion_nueva', 'reparacion_motor',
              'motor_nuevo', 'actividades_conexas', 'programa_tejiendo_redes',
              'posee_financiamiento_otorgado', 'otras_solicitudes', 'acampada'):
        d[k] = bool(d.get(k))
    return d


@solicitudes_bp.route('', methods=['GET'])
@login_required
def list_solicitudes():
    conn = get_db()
    page = request.args.get('page', 1, type=int)
    per_page = 25
    estado = request.args.get('estado', '')
    anio = request.args.get('anio', '')
    search = request.args.get('search', '').strip()

    where = []
    params = []

    if estado:
        where.append('s.estado_solicitud = %s')
        params.append(estado)
    if anio:
        where.append('s.anio LIKE %s')
        params.append(anio + '%')
    if search:
        like = f'%{search}%'
        where.append('(s.nombre_apellido LIKE %s OR s.cedula_identidad LIKE %s)')
        params.extend([like, like])

    w = 'WHERE ' + ' AND '.join(where) if where else ''

    total = conn.execute(
        f'SELECT COUNT(*) FROM solicitudes s {w}', params
    ).fetchone()[0]

    offset = (page - 1) * per_page
    rows = conn.execute(
        f'SELECT s.*, u.nombre_completo AS creador_nombre '
        f'FROM solicitudes s '
        f'LEFT JOIN usuarios u ON u.id = s.creado_por '
        f'{w} ORDER BY s.creado DESC LIMIT %s OFFSET %s',
        params + [per_page, offset]
    ).fetchall()

    return jsonify({
        'data': [solicitud_to_dict(r) for r in rows],
        'total': total,
        'page': page,
        'pages': max(1, (total + per_page - 1) // per_page)
    })


@solicitudes_bp.route('/<int:sid>', methods=['GET'])
@login_required
def get_solicitud(sid):
    conn = get_db()
    row = conn.execute(
        'SELECT s.*, u1.nombre_completo AS creador_nombre, '
        'u2.nombre_completo AS decision_nombre '
        'FROM solicitudes s '
        'LEFT JOIN usuarios u1 ON u1.id = s.creado_por '
        'LEFT JOIN usuarios u2 ON u2.id = s.decidido_por '
        'WHERE s.id = %s', (sid,)
    ).fetchone()
    if not row:
        return jsonify({'error': 'No encontrada'}), 404
    return jsonify(solicitud_to_dict(row))


@solicitudes_bp.route('', methods=['POST'])
@require_perm('solicitudes_write')
def create_solicitud():
    d = request.json
    if not d.get('nombre_apellido') or not d.get('cedula_identidad'):
        return jsonify({'error': 'Nombre y cédula son requeridos'}), 400

    conn = get_db()
    cols = ', '.join(COLS)
    placeholders = ', '.join(['%s'] * len(COLS))
    values = [d.get(c) for c in COLS]

    # Convert boolean fields to int
    bool_fields = ['reparacion_embarcacion', 'embarcacion_nueva', 'reparacion_motor',
                   'motor_nuevo', 'actividades_conexas', 'programa_tejiendo_redes',
                   'posee_financiamiento_otorgado', 'otras_solicitudes', 'acampada']
    for i, c in enumerate(COLS):
        if c in bool_fields:
            values[i] = 1 if values[i] else 0

    result = conn.execute(
        f'INSERT INTO solicitudes ({cols}, creado_por) VALUES ({placeholders}, %s) RETURNING id',
        values + [session['user_id']]
    )
    row = result.fetchone()
    conn.commit()
    sid = row['id'] if row else None
    log_action('CREAR_SOLICITUD', f'ID: {sid} - {d.get("nombre_apellido")}', 'solicitudes')
    return jsonify({'ok': True, 'id': sid})


@solicitudes_bp.route('/<int:sid>', methods=['PUT'])
@require_perm('solicitudes_write')
def update_solicitud(sid):
    conn = get_db()
    current = conn.execute(
        'SELECT * FROM solicitudes WHERE id = %s', (sid,)
    ).fetchone()
    if not current:
        return jsonify({'error': 'No encontrada'}), 404
    if current['estado_solicitud'] != 'Pendiente':
        return jsonify({'error': 'No se puede editar una solicitud que ya fue procesada'}), 400

    d = request.json
    bool_fields = ['reparacion_embarcacion', 'embarcacion_nueva', 'reparacion_motor',
                   'motor_nuevo', 'actividades_conexas', 'programa_tejiendo_redes',
                   'posee_financiamiento_otorgado', 'otras_solicitudes', 'acampada']

    sets = []
    values = []
    for c in COLS:
        if c in d:
            val = d[c]
            if c in bool_fields:
                val = 1 if val else 0
            sets.append(f'{c} = %s')
            values.append(val)

    if not sets:
        return jsonify({'error': 'Sin datos para actualizar'}), 400

    sets.append('modificado = CURRENT_TIMESTAMP')
    values.append(sid)

    conn.execute(
        f'UPDATE solicitudes SET {", ".join(sets)} WHERE id = %s',
        values
    )
    conn.commit()
    log_action('EDITAR_SOLICITUD', f'ID: {sid}', 'solicitudes')
    return jsonify({'ok': True})


@solicitudes_bp.route('/<int:sid>/aprobar', methods=['PUT'])
@require_perm('solicitudes_approve')
def aprobar_solicitud(sid):
    conn = get_db()
    row = conn.execute(
        'SELECT * FROM solicitudes WHERE id = %s', (sid,)
    ).fetchone()
    if not row:
        return jsonify({'error': 'No encontrada'}), 404
    if row['estado_solicitud'] != 'Pendiente':
        return jsonify({'error': 'La solicitud ya fue procesada'}), 400

    comentario = (request.json or {}).get('comentario', '')

    conn.execute(
        'UPDATE solicitudes SET estado_solicitud = %s, comentario_decision = %s, '
        'decidido_por = %s, fecha_decision = CURRENT_TIMESTAMP, modificado = CURRENT_TIMESTAMP '
        'WHERE id = %s',
        ('Aprobado', comentario, session['user_id'], sid)
    )
    conn.commit()
    log_action('APROBAR_SOLICITUD', f'ID: {sid}', 'solicitudes')
    return jsonify({'ok': True})


@solicitudes_bp.route('/<int:sid>/rechazar', methods=['PUT'])
@require_perm('solicitudes_approve')
def rechazar_solicitud(sid):
    conn = get_db()
    row = conn.execute(
        'SELECT * FROM solicitudes WHERE id = %s', (sid,)
    ).fetchone()
    if not row:
        return jsonify({'error': 'No encontrada'}), 404
    if row['estado_solicitud'] != 'Pendiente':
        return jsonify({'error': 'La solicitud ya fue procesada'}), 400

    comentario = (request.json or {}).get('comentario', '')

    conn.execute(
        'UPDATE solicitudes SET estado_solicitud = %s, comentario_decision = %s, '
        'decidido_por = %s, fecha_decision = CURRENT_TIMESTAMP, modificado = CURRENT_TIMESTAMP '
        'WHERE id = %s',
        ('Rechazado', comentario, session['user_id'], sid)
    )
    conn.commit()
    log_action('RECHAZAR_SOLICITUD', f'ID: {sid}', 'solicitudes')
    return jsonify({'ok': True})


@solicitudes_bp.route('/check-cedula/<cedula>', methods=['GET'])
@login_required
def check_cedula(cedula):
    conn = get_db()
    rows = conn.execute(
        'SELECT id, nombre_beneficiario, tipo_financiamiento, estado '
        'FROM financiamientos WHERE cedula_beneficiario = %s',
        (cedula,)
    ).fetchall()
    return jsonify([dict(r) for r in rows])
