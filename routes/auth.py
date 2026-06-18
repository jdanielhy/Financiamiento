from flask import Blueprint, request, jsonify, session, redirect, url_for, render_template
from werkzeug.security import generate_password_hash, check_password_hash
from db.connection import get_db
from utils.security import login_required, require_perm, log_action, PERMISOS
import logging
import time
from collections import defaultdict

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__)

# Simple in-memory rate limiting for login
_login_attempts = defaultdict(list)

def _check_rate_limit(ip: str) -> bool:
    """Check if IP has exceeded 5 login attempts per minute."""
    now = time.time()
    attempts = _login_attempts[ip]
    # Remove attempts older than 60 seconds
    attempts[:] = [t for t in attempts if now - t < 60]
    if len(attempts) >= 5:
        return False
    attempts.append(now)
    return True

@auth_bp.route('/login', methods=['GET'])
def login_page():
    if 'user_id' in session:
        return redirect(url_for('core.index'))
    return render_template('login.html')

@auth_bp.route('/api/login', methods=['POST'])
def do_login():
    if not _check_rate_limit(request.remote_addr or 'unknown'):
        return jsonify({'error': 'Demasiados intentos. Intente de nuevo en 1 minuto.'}), 429
    d = request.json or {}
    username = d.get('username', '').strip()
    password = d.get('password', '')
    conn = get_db()
    u = conn.execute(
        "SELECT * FROM usuarios WHERE username=%s AND activo=1", (username,)
    ).fetchone()
    if u and check_password_hash(u['password_hash'], password):
        session.clear()
        session['user_id']  = u['id']
        session['username'] = u['username']
        session['nombre']   = u['nombre_completo'] or u['username']
        session['rol']      = u['rol']
        conn.execute(
            "UPDATE usuarios SET ultimo_acceso=CURRENT_TIMESTAMP WHERE id=%s",
            (u['id'],)
        )
        conn.commit()
        log_action('LOGIN', 'Acceso al sistema', 'auth')
        return jsonify({'ok': True, 'rol': u['rol'], 'nombre': session['nombre']})
    return jsonify({'error': 'Usuario o contraseña incorrectos'}), 401

@auth_bp.route('/logout')
def logout():
    log_action('LOGOUT', 'Cierre de sesión', 'auth')
    session.clear()
    return redirect(url_for('auth.login_page'))

@auth_bp.route('/api/me')
@login_required
def me():
    return jsonify({
        'username': session['username'],
        'nombre':   session['nombre'],
        'rol':      session['rol'],
        'permisos': list(PERMISOS.get(session['rol'], set()))
    })

# ═══════════════════════════════════════════════════════════════
# ── USUARIOS ───────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════
@auth_bp.route('/api/usuarios', methods=['GET'])
@require_perm('usuarios')
def get_usuarios():
    conn = get_db()
    rows = conn.execute(
        "SELECT id,username,nombre_completo,rol,activo,creado,ultimo_acceso "
        "FROM usuarios ORDER BY creado DESC"
    ).fetchall()
    return jsonify([dict(r) for r in rows])

@auth_bp.route('/api/usuarios', methods=['POST'])
@require_perm('usuarios')
def create_usuario():
    d = request.json
    if not d.get('username') or not d.get('password'):
        return jsonify({'error': 'Usuario y contraseña requeridos'}), 400
    conn = get_db()
    try:
        conn.execute(
            '''INSERT INTO usuarios(username,password_hash,nombre_completo,rol)
               VALUES (%s,%s,%s,%s)''',
            (
                d['username'].strip(),
                generate_password_hash(d['password']),
                d.get('nombre_completo', ''),
                d.get('rol', 'lector')
            )
        )
        conn.commit()
        log_action('CREAR_USUARIO', f"Usuario: {d['username']}", 'usuarios')
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("create_usuario: %s", e)
        return jsonify({'error': 'El usuario ya existe'}), 400

@auth_bp.route('/api/usuarios/<int:uid>', methods=['PUT'])
@require_perm('usuarios')
def update_usuario(uid):
    d = request.json
    conn = get_db()
    try:
        if d.get('password'):
            conn.execute(
                'UPDATE usuarios SET nombre_completo=%s,rol=%s,activo=%s,password_hash=%s WHERE id=%s',
                (d.get('nombre_completo'), d.get('rol'), d.get('activo', 1),
                 generate_password_hash(d['password']), uid)
            )
        else:
            conn.execute(
                'UPDATE usuarios SET nombre_completo=%s,rol=%s,activo=%s WHERE id=%s',
                (d.get('nombre_completo'), d.get('rol'), d.get('activo', 1), uid)
            )
        conn.commit()
        log_action('EDITAR_USUARIO', f"ID: {uid}", 'usuarios')
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("update_usuario: %s", e)
        return jsonify({'error': 'Error al actualizar usuario'}), 500

@auth_bp.route('/api/usuarios/<int:uid>', methods=['DELETE'])
@require_perm('usuarios')
def delete_usuario(uid):
    if uid == 1:
        return jsonify({'error': 'No se puede eliminar al usuario administrador principal'}), 400
    conn = get_db()
    try:
        conn.execute('DELETE FROM usuarios WHERE id=%s', (uid,))
        conn.commit()
        log_action('ELIMINAR_USUARIO', f"ID: {uid}", 'usuarios')
        return jsonify({'ok': True})
    except Exception as e:
        conn.rollback()
        logger.error("delete_usuario: %s", e)
        return jsonify({'error': 'Error al eliminar usuario, compruebe que no tiene dependencias registradas'}), 500
