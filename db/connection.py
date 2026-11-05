import os
import psycopg2
import psycopg2.extras
import psycopg2.pool
import logging
import threading
from contextlib import contextmanager
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
load_dotenv()

DATABASE_URL_DEFAULT = "postgresql://postgres:postgres@localhost:5432/fonpesca"

# El pool se crea de forma DIFERIDA (lazy) en el primer uso, no en el import.
# Razones:
#   1) Los tests unitarios no deben requerir una BD viva al importar el módulo.
#   2) Se usan las credenciales del entorno en el momento del primer uso
#      (run_local.py / docker-compose setean DATABASE_URL antes de create_app()).
#   3) Un pool que conecta al importar es una causa de caída del servidor si la
#      BD no está disponible en ese instante.
# DictCursor: rows support BOTH r['col'] (dict) and r[0] (positional) access
_pool = None
_pool_lock = threading.Lock()


def _database_url():
    return os.environ.get("DATABASE_URL", DATABASE_URL_DEFAULT)


def _ensure_pool():
    """Crea el pool si aún no existe (thread-safe)."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = psycopg2.pool.ThreadedConnectionPool(
                    minconn=2,
                    maxconn=10,
                    dsn=_database_url(),
                    cursor_factory=psycopg2.extras.DictCursor
                )
    return _pool

class ConnWrapper:
    """Wrapper that makes a psycopg2 connection behave like the old PgCursorWrapper.
    Provides .execute(), .fetchone(), .fetchall(), .commit(), .rollback()
    using an internal cursor (regular cursor, NOT RealDictCursor).
    """
    def __init__(self, conn):
        self._conn = conn
        # Inherits DictCursor from pool — rows support both r['col'] and r[0]
        self._cur = conn.cursor()

    def execute(self, sql, params=None):
        if params:
            self._cur.execute(sql, params)
        else:
            self._cur.execute(sql)
        return self

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        try:
            self._cur.close()
        except Exception:
            pass

    def cursor(self):
        return self._conn.cursor()

    @property
    def conn(self):
        return self._conn

    # For backward compatibility with code using c.lastrowid
    @property
    def lastrowid(self):
        return self._cur.lastrowid

def get_db_connection():
    """Retorna una conexión del pool."""
    return _ensure_pool().getconn()

def put_db_connection(conn):
    """Devuelve una conexión al pool."""
    pool = _pool
    if pool is not None:
        pool.putconn(conn)

@contextmanager
def get_db_ctx():
    """Context manager para obtener y liberar conexión automáticamente."""
    pool = _ensure_pool()
    conn = pool.getconn()
    try:
        yield conn
    finally:
        pool.putconn(conn)

# Flask integration
from flask import g

def get_db():
    """Retorna una conexión del pool para el request actual (almacenada en g)."""
    if 'db' not in g:
        raw = _ensure_pool().getconn()
        g.db = ConnWrapper(raw)
    return g.db

def close_db(exception=None):
    """Devuelve la conexión al pool al final del request."""
    wrapper = g.pop('db', None)
    if wrapper is not None:
        wrapper.close()
        pool = _pool
        if pool is not None:
            pool.putconn(wrapper.conn)

def init_pool():
    """Inicializa el pool (se llama al crear la app)."""
    _ensure_pool()

def close_pool():
    """Cierra todas las conexiones del pool (shutdown)."""
    global _pool
    if _pool is not None:
        _pool.closeall()
        _pool = None