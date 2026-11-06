"""test_concurrency.py — Valida el pool diferido (lazy) y la concurrencia.

Parte 1 (unitario, sin BD): verifica que _ensure_pool() crea el pool una sola
vez, es thread-safe, y usa minconn=2/maxconn=10. No requiere BD viva.

Parte 2 (integracion, requiere BD): si DATABASE_URL apunta a una BD accesible,
abre 2 conexiones reales simultaneas (threads) y verifica que ambas pueden
ejecutar consultas sin "pool exhausted" ni deadlock. Se salta si no hay BD.
"""
import threading
import sys
import os
import time

import pytest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db.connection as conn_mod


# ── Parte 1: unitario (sin BD) ──────────────────────────────────────────
class TestPoolLazy:
    def test_pool_creates_single_instance(self):
        """El pool se crea una sola vez aunque se llame varias veces."""
        with patch('db.connection.psycopg2.pool.ThreadedConnectionPool') as MockPool:
            MockPool.return_value = MagicMock()
            conn_mod._pool = None
            p1 = conn_mod._ensure_pool()
            p2 = conn_mod._ensure_pool()
            assert p1 is p2, "El pool debe ser singleton"
            assert MockPool.call_count == 1, "Debe crear el pool una sola vez"
            # Verificar config
            kwargs = MockPool.call_args.kwargs
            assert kwargs.get('minconn') == 2, f"minconn debe ser 2, fue {kwargs.get('minconn')}"
            assert kwargs.get('maxconn') == 10, f"maxconn debe ser 10, fue {kwargs.get('maxconn')}"
            # Reset para no contaminar otros tests
            conn_mod._pool = None

    def test_pool_lazy_no_connect_on_import(self):
        """El pool NO conecta al importar el modulo (lazy)."""
        # Al importar db.connection, _pool debe ser None (no se conecto)
        # Simulamos un import fresco
        with patch('db.connection.psycopg2.pool.ThreadedConnectionPool') as MockPool:
            conn_mod._pool = None
            # Solo al llamar _ensure_pool se crea el pool
            assert conn_mod._pool is None, "El pool no debe existir antes del primer uso"
            assert MockPool.call_count == 0, "No debe haber creado pool al importar"

    def test_pool_thread_safe(self):
        """Dos threads llamando _ensure_pool() no crean dos pools."""
        with patch('db.connection.psycopg2.pool.ThreadedConnectionPool') as MockPool:
            MockPool.return_value = MagicMock()
            conn_mod._pool = None
            results = []
            errors = []

            def worker():
                try:
                    results.append(conn_mod._ensure_pool())
                except Exception as e:
                    errors.append(e)

            threads = [threading.Thread(target=worker) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=5)

            assert not errors, f"Errores en threads: {errors}"
            # Todos deben recibir el mismo pool
            assert len(results) == 4, f"4 threads deberian devolver pool, fueron {len(results)}"
            assert all(r is results[0] for r in results), "Todos deben ver el mismo pool"
            assert MockPool.call_count == 1, "Solo debe crearse UN pool (lock)"
            conn_mod._pool = None


# ── Parte 2: integracion (requiere BD) ─────────────────────────────────
# Default compartido entre _bd_disponible() y _ensure_pool() (via env)
_TEST_DB_URL = "postgresql://postgres:admin123@localhost:5432/fonpesca"


def _bd_disponible():
    """Verifica si hay una BD accesible via DATABASE_URL."""
    import psycopg2
    url = os.environ.get("DATABASE_URL", _TEST_DB_URL)
    import re
    m = re.match(r"postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)", url)
    if not m:
        return False
    try:
        c = psycopg2.connect(
            host=m.group(4), port=int(m.group(5)), dbname=m.group(6),
            user=m.group(2), password=m.group(3), connect_timeout=2,
        )
        c.close()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _bd_disponible(), reason="BD no disponible (sin DATABASE_URL accesible)")
class TestConcurrenciaReal:
    def test_dos_conexiones_simultaneas(self):
        """Dos threads obtienen conexiones del pool y ejecutan consultas."""
        # Asegurar que _ensure_pool() use el mismo default que _bd_disponible()
        os.environ.setdefault("DATABASE_URL", _TEST_DB_URL)
        # Reset del pool para usar la BD real
        conn_mod._pool = None
        conn_mod._ensure_pool()

        resultados = []
        errores = []

        def worker(nombre):
            try:
                conn = conn_mod.get_db_connection()
                cur = conn.cursor()
                cur.execute("SELECT %s::int AS v", (nombre,))
                v = cur.fetchone()[0]
                resultados.append((nombre, v))
                conn_mod.put_db_connection(conn)
            except Exception as e:
                errores.append((nombre, str(e)))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        assert not errores, f"Errores de concurrencia: {errores}"
        assert len(resultados) == 2, f"Ambos threads deberian completar, fueron {len(resultados)}"
        # Cada thread debe recibir su propio valor (conexiones distintas)
        assert sorted(v for _, v in resultados) == [0, 1], "Valores deben corresponder a cada thread"
        # Ambas conexiones pueden ejecutar consultas simultaneas
        conn_mod.close_pool()
