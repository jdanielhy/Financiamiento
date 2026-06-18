import os
import logging
from flask import Flask, request, jsonify
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from db.schema import init_db
from db.importer import import_csvs
from db.connection import close_db, get_db

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)

csrf = CSRFProtect()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200 per minute"],
    storage_uri="memory://",
)

def create_app():
    app = Flask(__name__)
    
    secret_key = os.environ.get('SECRET_KEY')
    if not secret_key:
        raise RuntimeError("SECRET_KEY environment variable is required. Set it in .env or environment.")
    app.secret_key = secret_key

    # Security headers
    app.config['WTF_CSRF_TIME_LIMIT'] = None
    app.config['WTF_CSRF_SSL_STRICT'] = False

    # Initialize extensions
    csrf.init_app(app)
    limiter.init_app(app)

    # CSRF exempt for API endpoints that validate Origin/Referer
    @csrf.exempt
    def _csrf_exempt_api():
        pass

    # Register blueprints (we will import them here to avoid circular imports)
    from routes.auth import auth_bp
    from routes.beneficiarios import beneficiarios_bp
    from routes.financiamientos import financiamientos_bp
    from routes.pagos import pagos_bp
    from routes.reportes import reportes_bp
    from routes.core import core_bp
    from routes.solicitudes import solicitudes_bp

    # Mount everything under /fonpesca
    app.register_blueprint(auth_bp, url_prefix='/fonpesca')
    app.register_blueprint(beneficiarios_bp, url_prefix='/fonpesca/api/beneficiarios')
    app.register_blueprint(financiamientos_bp, url_prefix='/fonpesca/api/financiamientos')
    app.register_blueprint(pagos_bp, url_prefix='/fonpesca/api')
    app.register_blueprint(reportes_bp, url_prefix='/fonpesca/api')
    app.register_blueprint(core_bp, url_prefix='/fonpesca')
    app.register_blueprint(solicitudes_bp, url_prefix='/fonpesca/api/solicitudes')

    # Exempt API blueprints from CSRF (we validate Origin/Referer in before_request)
    csrf.exempt(auth_bp)
    csrf.exempt(beneficiarios_bp)
    csrf.exempt(financiamientos_bp)
    csrf.exempt(pagos_bp)
    csrf.exempt(reportes_bp)
    csrf.exempt(solicitudes_bp)

    # CSRF validation for API endpoints via Origin/Referer check
    @app.before_request
    def validate_csrf_origin():
        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            if request.path.startswith('/fonpesca/api/'):
                origin = request.headers.get('Origin') or request.headers.get('Referer')
                if not origin:
                    return jsonify({'error': 'CSRF: Missing Origin/Referer header'}), 403
                # Allow same-origin only
                if not origin.startswith(request.host_url.rstrip('/')):
                    return jsonify({'error': 'CSRF: Invalid origin'}), 403

    # Add teardown context
    app.teardown_appcontext(close_db)

    # Healthcheck endpoint
    @app.route('/fonpesca/health')
    def health():
        return jsonify({'status': 'healthy', 'service': 'fonpesca'}), 200

    # Initialize Database and CSVs
    with app.app_context():
        try:
            init_db()
            import_csvs()
            
            # Auto-create admin if not exists
            conn = get_db()
            from werkzeug.security import generate_password_hash
            if conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO usuarios(username,password_hash,nombre_completo,rol) "
                    "VALUES (%s,%s,%s,%s)",
                    ('admin', generate_password_hash('admin123'),
                     'Administrador del Sistema', 'administrador')
                )
                conn.commit()
                logger.info("Usuario admin creado: admin / admin123")
        except Exception as e:
            logger.error(f"Failed to initialize database: %s", e, exc_info=True)

    return app
