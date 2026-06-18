import os
import psycopg2
import psycopg2.extras
import psycopg2.pool
import logging
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/fonpesca")

# Connection pool (min 2, max 10 connections)
# DictCursor: rows support BOTH r['col'] (dict) and r[0] (positional) access
_pool = psycopg2.pool.ThreadedConnectionPool(
    minconn=2,
    maxconn=10,
    dsn=DATABASE_URL,
    cursor_factory=psycopg2.extras.DictCursor
)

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
    return _pool.getconn()

def put_db_connection(conn):
    """Devuelve una conexión al pool."""
    _pool.putconn(conn)

@contextmanager
def get_db_ctx():
    """Context manager para obtener y liberar conexión automáticamente."""
    conn = _pool.getconn()
    try:
        yield conn
    finally:
        _pool.putconn(conn)

# Flask integration
from flask import g

def get_db():
    """Retorna una conexión del pool para el request actual (almacenada en g)."""
    if 'db' not in g:
        raw = _pool.getconn()
        g.db = ConnWrapper(raw)
    return g.db

def close_db(exception=None):
    """Devuelve la conexión al pool al final del request."""
    wrapper = g.pop('db', None)
    if wrapper is not None:
        wrapper.close()
        _pool.putconn(wrapper.conn)

def init_pool():
    """Inicializa el pool (se llama al crear la app)."""
    pass

def close_pool():
    """Cierra todas las conexiones del pool (shutdown)."""
    _pool.closeall()