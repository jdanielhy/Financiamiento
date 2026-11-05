"""
Truncate all tables in FK-safe order and re-create the admin user.
Run standalone:
    python db/reset.py
"""
import os
import re
import sys
import logging

logger = logging.getLogger(__name__)

TABLES_IN_ORDER = [
    'pagos_detallados',
    'cuotas',
    'actividades_conexas',
    'renov_parque_motor',
    'financiamiento_integrantes',
    'solicitudes',
    'metas_recaudacion',
    'logs',
    'financiamientos',
    'beneficiarios',
    'usuarios',
]


def reset_all():
    import psycopg2
    import psycopg2.extras

    db_url = os.environ.get('DATABASE_URL', 'postgresql://postgres:admin123@localhost:5432/fonpesca')
    m = re.match(r'postgresql://(\w+):(\w+)@([^:]+):(\d+)/(\w+)', db_url)
    if not m:
        logger.error("DATABASE_URL inválida: %s", db_url)
        return
    user, password, host, port, dbname = m.groups()

    conn = psycopg2.connect(
        host=host, port=int(port), dbname=dbname,
        user=user, password=password,
        cursor_factory=psycopg2.extras.DictCursor
    )
    c = conn.cursor()

    for tbl in TABLES_IN_ORDER:
        c.execute(f"TRUNCATE TABLE {tbl} RESTART IDENTITY CASCADE")
        logger.info("Truncated %s", tbl)

    from hashlib import sha256
    ADMIN_USER = 'admin'
    ADMIN_PASS = 'admin123'
    pw_hash = sha256(ADMIN_PASS.encode()).hexdigest()
    c.execute(
        "INSERT INTO usuarios (username, password_hash, nombre_completo, rol, activo) VALUES (%s,%s,%s,%s,1) ON CONFLICT (username) DO NOTHING",
        (ADMIN_USER, pw_hash, 'Administrador', 'admin')
    )
    logger.info("Admin user seeded: %s / %s", ADMIN_USER, ADMIN_PASS)

    conn.commit()
    conn.close()
    logger.info("Reset completo.")


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    reset_all()
