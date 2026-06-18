import logging
from functools import wraps
from flask import session, request, jsonify, redirect, url_for
from db.connection import get_db

logger = logging.getLogger(__name__)

PERMISOS = {
    'administrador': {
        'dashboard', 'financiamientos', 'beneficiarios', 'recuperacion',
        'resumen', 'exportar', 'usuarios', 'logs',
        'abonos_write', 'fin_write', 'ben_write',
        'solicitudes', 'solicitudes_write', 'solicitudes_approve'
    },
    'financiamiento': {
        'dashboard', 'financiamientos', 'beneficiarios', 'recuperacion',
        'resumen', 'exportar', 'fin_write', 'ben_write',
        'solicitudes', 'solicitudes_approve'
    },
    'recaudacion': {
        'dashboard', 'financiamientos', 'beneficiarios', 'recuperacion',
        'resumen', 'exportar', 'abonos_write'
    },
    'lector': {
        'dashboard', 'financiamientos', 'beneficiarios', 'recuperacion',
        'resumen', 'exportar'
    },
    'atencion_ciudadana': {
        'solicitudes', 'solicitudes_write'
    },
}

def puede(permiso):
    return permiso in PERMISOS.get(session.get('rol', ''), set())

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json:
                return jsonify({'error': 'No autorizado'}), 401
            # Redirigiremos a la ruta con namespace de fonpesca
            return redirect(url_for('auth.login_page'))
        return f(*args, **kwargs)
    return decorated

def require_perm(permiso):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return jsonify({'error': 'No autorizado'}), 401
            if not puede(permiso):
                return jsonify({'error': 'Sin permisos para esta acción'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator

def log_action(accion, detalle='', modulo=''):
    try:
        conn = get_db()
        conn.execute(
            '''INSERT INTO logs(usuario_id, usuario_nombre, accion, detalle, ip, modulo)
               VALUES (%s,%s,%s,%s,%s,%s)''',
            (
                session.get('user_id'),
                session.get('username', '?'),
                accion, detalle,
                request.remote_addr,
                modulo
            )
        )
        conn.commit()
    except Exception as e:
        logger.error("log_action falló [%s]: %s", accion, e)
