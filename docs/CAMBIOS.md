# CAMBIOS — FONPESCA

Registro de cambios, decisiones y hallazgos de la optimización a producción (FASE 0 → FASE 9).

---

## FASE 0 — Estabilizar

### 0.1 — Trabajo previo commitado y suite/build en verde

- **Commit `25da08d`** `feat(reportes): reporte general con sub tipo, saldos sin negativo, graficas PDF y finiquitos` — 18 archivos (16 modificados + `db/normalize.py` + `db/reset.py`).
- **Commit `d4b36e7`** `fix(test): pool diferido en db/connection y suite acotada a tests/`.
- Rama de trabajo: **`feat/optimizacion-100`**.

**Suite de pruebas:** 19 passed (`test_auth.py` 5, `test_build_rec_query.py` 8, `test_payment_service.py` 6).

**Notas de entorno:**
- `pytest 9.1.0` tiene un bug con Python 3.14 (falla en la captura `snap()` sobre archivo cerrado). Se usa **pytest 8.4.2** en el venv `C:\Temp\pytest_venv` (con las dependencias del proyecto instaladas).
- Solo existe **Python 3.14** en la máquina (`C:\Python314\python.exe`); el `python3` global no tiene `psycopg2`.
- Comando de tests: `C:\Temp\pytest_venv\Scripts\python.exe -m pytest`.

**Build:** la app usa **módulos ES directos** (`index.html` carga `static/app/main.js` con `type=module`), NO `bundle.js`. No hay `package.json`/`esbuild.config.js`/`node_modules` (el pipeline de build no está versionado). Validado con `esbuild --bundle` del entry point: **117 KB, exit 0, sin errores**.

### 0.3 — Diagnóstico de la caída del servidor

**Síntoma:** el proceso Python (Waitress) moría con frecuencia; `/fonpesca/health` devolvía `000` y no había proceso vivo. Se reiniciaba manualmente (`Start-Process python run_local.py`).

**Causa raíz identificada:**

1. **Pool de conexiones creado al importar (crítico).** `db/connection.py` ejecutaba `psycopg2.pool.ThreadedConnectionPool(...)` **en el momento del import** del módulo, usando `DATABASE_URL` del entorno **en ese instante**. Si el proceso se arrancaba sin `DATABASE_URL` seteado (o con la BD no disponible en ese momento), el import lanzaba `OperationalError` → `create_app()` fallaba → el proceso Waitress no arrancaba → "sin proceso". El default de `db/connection.py` era `postgres:postgres`, pero la BD real usa `postgres:admin123` (seteado por `run_local.py` antes del import). Este arranque frágil era la causa más probable de la caída.

2. **Sin fugas de conexión en el resto del código.** `get_db_connection()`/`put_db_connection()` no se usan fuera de `db/connection.py`. `import_csvs()` abre su propia conexión `psycopg2` y la cierra al final. Todo el acceso por request va por `get_db()` + `teardown_appcontext(close_db)`, que es el patrón correcto (Flask ejecuta el teardown incluso en excepciones).

3. **Sin hilos de fondo.** No hay `threading.Thread`, `atexit` ni handlers de señal que puedan matar el proceso.

4. **`import_csvs()` no es cuello de botella en esta máquina.** No existe `data/`, por lo que retorna `{}` inmediatamente. En un entorno con CSVs, recorrería ~4.901 filas con decenas de miles de queries, pero eso es un riesgo de arranque lento, no de muerte del proceso.

**Fix aplicado (Commit `d4b36e7`):** pool **diferido (lazy)** en `db/connection.py`:
- El pool ya no se crea al importar; se crea en el primer uso (`_ensure_pool()`), cuando `run_local.py` ya seteó `DATABASE_URL=postgres:admin123`.
- Es thread-safe con `threading.Lock` (Waitress es multihilo).
- Elimina la fragilidad del arranque: importar `db.connection` ya no requiere BD viva ni credenciales correctas.
- Esto además arregla la recolección de tests (`test_auth.py` ya no depende de una BD viva al importar).

**Evidencia de la prueba de estrés (15 min, escenario que mataba el servidor):**

| Métrica | Resultado |
|---|---|
| Ciclos de recarga del dashboard | 90 |
| Requests (7 endpoints por ciclo: `/api/me`, `/api/resumen`, `/api/financiamientos`, `/api/cuotas/pendientes`, `/api/reporte/general`, `/api/anios`, `/health`) | 630 |
| Fallos (status ≠ 200 o excepción) | **0** |
| `/fonpesca/health` | **200** durante toda la prueba |
| Proceso servidor | Vivo (PID 114840), RSS estable ~114 MB |
| Duración | ~15 min |

**Conclusión:** la causa principal era el arranque frágil por pool creado al importar. Con el fix del pool diferido, el servidor aguanta el escenario de recarga del dashboard sin caerse ni degradar memoria. El hallazgo queda documentado; el fix ya está aplicado.

**Criterio cumplido:** el servidor mantiene `/fonpesca/health` = 200 durante una prueba de 15 min con recarga del dashboard (el escenario que lo mataba), sin reinicio manual.

---

## FASE 1 — WP0

### WP0.0 — Verificación de consistencia Alembic ↔ esquema vivo

**Hallazgo (divergencia confirmada):** la migración inicial `16965abba91e_initial_schema.py` es un **stub vacío** (`upgrade()`/`downgrade()` = `pass`). El esquema real lo define `db/schema.py` (`init_db()`, DDL crudo) al arrancar la app, NO Alembic. Además, `migrations/env.py` tiene `target_metadata = None` (no hay modelo SQLAlchemy; el autogenerate no puede comparar contra un modelo).

**Decisión (alineación segura, no destructiva):** la interpretación literal de "dejar el esquema como la migración inicial declara" sería **destructiva** (borrar tablas), porque la migración inicial no declara nada. En su lugar se creó una migración de **adopción** del estado actual:

- `4155d429c3f7_align_schema_adopcion.py` — `upgrade()`/`downgrade()` = `pass` (no toca datos ni tablas). Registra el esquema vivo como línea base de la cadena de Alembic. Las migraciones futuras (`numeric_money`, `dates_to_date`) colgarán de `4155d429c3f7` y serán idempotentes y reversibles.

**Criterio cumplido:** `alembic upgrade head` + `alembic downgrade -1` + `alembic upgrade head` terminan sin error. La BD quedó en `4155d429c3f7 (head)`.

**Datos verificados (BD viva):** 11 tablas de negocio + `alembic_version` = 12. **59 columnas REAL/DOUBLE** en 7 tablas: `actividades_conexas` 19, `renov_parque_motor` 24, `financiamientos` 8, `pagos_detallados` 4, `cuotas` 2, `financiamiento_integrantes` 1, `metas_recaudacion` 1. Conteos: financiamientos 4901, cuotas 4198, pagos_detallados 3811, beneficiarios 4221.

### WP0.1 — Backup probado (innegociable)

- **Backup:** `C:\Temp\fonpesca_backup_fase1.dump` (0.5 MB), `pg_dump -Fc` (PostgreSQL 18), servidor 18.3.
- **Prueba de restauración real:** `pg_restore` en BD temporal `fonpesca_restore_test` → exit 0. Conteos idénticos a la BD real: financiamientos 4901, cuotas 4198, pagos_detallados 3811, beneficiarios 4221. La BD temporal se eliminó.
- **Rollback real (de ahora en adelante):** restaurar `fonpesca_backup_fase1.dump` (NO `alembic downgrade`).
- Comandos de referencia:
  - Backup: `pg_dump -h localhost -U postgres -d fonpesca -Fc -f C:\Temp\fonpesca_backup_fase1.dump`
  - Restaurar: `pg_restore -h localhost -U postgres -d fonpesca C:\Temp\fonpesca_backup_fase1.dump`

_(Continuará con WP0.2: `numeric_money`.)_
