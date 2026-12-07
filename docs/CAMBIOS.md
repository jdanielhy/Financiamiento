# CAMBIOS — FONPESCA

Registro de cambios, decisiones y hallazgos de la optimización a producción (FASE 0 → FASE 12).

---

## FASE 14 — Corrección de filtros (año duplicado + programa de motores)

### 14.1 — Año duplicado en filtros (`2.026`)

- **Síntoma:** el filtro "Año de Pago" (y todos los de año) mostraba `2026` dos veces: `2026` y `2.026`.
- **Causa raíz:** la columna `financiamientos.anio` contenía el literal `'2.026'` (año 2026 con separador de miles) en **34 registros** importados de los Excel homologados (renovaciones 2026). El importador guardaba el valor crudo del Excel sin normalizar; la consulta `GET /api/anios` hacía `DISTINCT` sobre `anio` y devolvía ambos.
- **Corrección de datos:** `UPDATE financiamientos SET anio='2026' WHERE anio ~ '[.,]'` (34 filas). `DISTINCT anio` final: `2022, 2023, 2024, 2025, 2026`.
- **Corrección de código (raíz):**
  - `db/normalize.py`: nueva función `normalize_anio()` — `'2.026'`→`'2026'`, `'2,026'`→`'2026'`, `2026.0`→`'2026'`, inválido→`None`.
  - `db/importer.py`: el importador masivo ahora usa `normalize_anio()` al leer el año.
  - `routes/financiamientos.py`: alta y edición de financiamiento normalizan el año (previene reintroducir `2.026`).
- **Propagación:** los filtros de año (`fin-anio`, `rec-anio`, `mot-anio`, `sol-anio`) y los modales (`tot-anio`, `meta-anio`) se pueblan desde `GET /api/anios`, así que la corrección se refleja en **todos** automáticamente.

### 14.2 — Programa de motores

- **Pedido:** crear el programa `PLAN DE RENOVACIÓN DEL PARQUE MOTOR DE LA FLOTA PESQUERA ARTESANAL (MOTORES)`.
- **Corrección de datos:** `UPDATE financiamientos SET programa='PLAN DE RENOVACIÓN DEL PARQUE MOTOR DE LA FLOTA PESQUERA ARTESANAL (MOTORES)' WHERE artes_de_pesca='MOTOR'` (168 filas).
- **Apartado Motores:** sigue filtrando por `artes_de_pesca='MOTOR'` (solo el plan de renovación). Las reparaciones de motor/embarcación (`REPARACIÓN DE MOTOR`, `REPARACIÓN DE EMBARCACIÓN`) quedan en la sección general (recuperación), como se pidió.
- **Propagación a filtros:** `fin-programa`, `rec-programa`, `mot-programa` se pueblan desde `GET /api/financiamientos/filtros` (DISTINCT `programa`) → la nueva opción aparece en todos. El formulario de alta/edición (`f-programa`, lista hardcodeada) se actualizó manualmente para incluirla.

### 14.3 — Botón "Mail-merge"

- `templates/index.html`: el botón `📄 Mail-merge` de la cabecera de Financiamientos pasó a **`📄 Generar finiquitos`**. (El botón "📄 Generar Finiquitos (Mail-merge)" de la sección consolidado no se tocó.)

### 14.4 — Verificación

- Backup previo con prueba de restauración real: `C:\Temp\financiamientos_backup.dump` (tabla `financiamientos`, 5443/5443 filas).
- Auditoría registrada en `logs` (`CORRECCION_DATOS`).
- Seed de despliegue regenerado y verificado por restauración: `db/fonpesca_consolidado.dump` (5443 financiamientos, 4550 beneficiarios, 4198 cuotas, 3811 pagos, 238 actividades).
- Suite: `pytest -q` **119 passed** (108 previos + 11 nuevos `test_normalize_anio.py`).
- Servidor local reiniciado: `GET /api/anios` → `['2026','2025','2024','2023','2022']` (sin duplicado); `GET /api/financiamientos/filtros` → incluye el programa de motores.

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

### WP0.2 — `numeric_money`: convertir REAL/DOUBLE a numeric con precisión decimal

**Decisión de escala por categoría (reportada al usuario):** no todas las columnas REAL/DOUBLE son dinero. Se clasificaron en tres grupos:

| Categoría | Columnas | Tipo destino | Motivo |
|---|---|---|---|
| **Dinero** (Bs/USD) | 45 | `numeric(18,2)` | Representación correcta de montos a 2 decimales |
| **Tasa BCV** (`tasa_*`) | 13 | `numeric(18,6)` | Es un multiplicador: no truncar precisión guardada (hasta 4 decimales) |
| **Cantidad** (`cantidad_insumos`) | 1 | `numeric(18,4)` | Puede ser fraccionaria |

**Migración:** `ea11508af62f_numeric_money.py` (59 ALTER TYPE), cuelga de `4155d429c3f7`.

**Hallazgo crítico (bug corregido):** el cast directo `real::numeric` de PostgreSQL produce **solo 6 dígitos significativos** (por `extra_float_digits`). El float32 almacenado `1017775.125` se convertía a `1017780.00` (error de **4.90**), perdiendo precisión en valores con >6 cifras. La verificación por suma no lo detectaba porque `sum(real)` también acumula en float32.

**Fix:** cada ALTER TYPE usa `USING col::double precision::numeric(...)`. `float4→float8` es exacto (widening sin pérdida) y `float8→numeric` conserva ~15 dígitos. Con esto, `1017775.125::double precision::numeric(18,2) = 1017775.13` (correcto).

**Proceso de corrección (rollback real):** la BD viva se restauró desde `fonpesca_backup_fase1.dump` (volvió a `real`, alembic `4155d429c3f7`) y se re-aplicó la migración corregida. La BD viva quedó en `ea11508af62f (head)`, sin columnas REAL/DOUBLE.

**Verificación (aislada, valor por valor):** se restauró el backup en `fonpesca_verify_test` (real original) y `fonpesca_mig_test` (backup + migración corregida). Se compararon las 59 columnas por PK (98,618 filas) con tolerancia `medio centavo + error float32 relativo`:

- **Resultado: 0 fallos** en las 59 columnas. Las únicas diferencias son el redondeo a la escala (≤ medio centavo) y el ruido de representación float32 (~6e-8 relativo).
- La BD viva quedó idéntica a `fonpesca_mig_test` (suma `total_abonado_bs` = 685756573.53 en ambas).
- BDs temporales `fonpesca_verify_test` y `fonpesca_mig_test` eliminadas.

**Reversibilidad:** `alembic downgrade -1` (numeric→real/double) + `alembic upgrade head` (re-aplica) terminan sin error.

**Nota sobre el rollback:** el `alembic downgrade` NO restaura los valores originales (numeric→real pierde decimales). El rollback real sigue siendo restaurar `fonpesca_backup_fase1.dump`.

### WP0.3 — `dates_to_date` (DIFERIDO) + `data_quality_issues` + `sanitize_dates.py`

**Hallazgo crítico (la app depende de fechas TEXT):** hay **19 columnas de fecha TEXT**. La app las usa como strings:

- `financiamientos.py:24`: `datetime.strptime(fecha_contrato[:10], '%Y-%m-%d')` — corta el string.
- `financiamientos.py:200`: `d['anio'] = d['fecha_contrato'][:4]` — corta el string.
- `reportes.py:335,428`: `p.fecha_pago < (%s::date + 1)::text` — compara `date < text`.

Convertir estas columnas a `DATE` **rompería la app** (el slicing `[:10]` no existe en DATE; `date < text` no tiene operador). La conversión requiere un cambio **coordinado** migración + código (financiamientos.py, reportes.py).

**Decisión (reportada al usuario, diferida):** NO se ejecuta `dates_to_date` en este WP. Se ejecuta la parte **segura**:
1. Tabla `data_quality_issues` (registro de valores anómalos, aditiva, reversible).
2. `scripts/sanitize_dates.py` — diagnóstico CLI que clasifica formatos y registra los issues.

**Migración:** `0aca5888fe19_data_quality_issues_table.py` (CREATE TABLE aditiva). Aplicada a BD viva (`alembic current` = `0aca5888fe19`). Añadida a `db/schema.py` para consistencia con `init_db()`.

**Diagnóstico `sanitize_dates.py` ejecutado (resultado):**

| Columna | Issue principal | Detalle |
|---|---|---|
| `financiamientos.fecha_tasa_bcv` | 4,314× `S/I` + 2× rango | Marca "sin información" |
| `financiamientos.fecha_contrato` | 1,307× nombre de mes | `'JULIO'`, `'ABRIL'`, `'MARZO'`… sin día/año |
| `pagos_detallados.fecha_pago` | 277× sentinela | `1900-01-01`, `1904-07-24`, `1900-10-07` |
| `cuotas.fecha_cuota` | 19× sentinela + 15× malformada + 4× monto | `24/112025`, `198/09/25`, `0812/2025` |
| `beneficiarios.fecha_nacimiento` | 2× monto + 1× sentinela + 1× malformada | `'85,09'`, `'616,88'`, `'26/091965'` |
| `renov_parque_motor.fecha_pago_50_2` | 7× monto + 21× año 2 dígitos | `'3.183.995,00'`, `'17/6/26'` |
| `renov_parque_motor.fecha_cuota_1` | 7× año 2 dígitos | `'17/6/26'` |

**Registro:** 5,992 valores anómalos detectados → **83 combinaciones únicas** en `data_quality_issues` (FECHA_SENTINELA 44, FORMATO_MALFORMADO 16, MES_SIN_FECHA 10, MONTO_EN_COLUMNA_FECHA 7, ANIO_2_DIGITOS 4, SIN_INFORMACION 1, FORMATO_NO_PARSEABLE 1). No se borra ni modifica ningún valor — solo se registra.

**Nota:** la conversión `dates_to_date` se hará en una fase posterior como cambio coordinado migración + código (financiamientos.py, reportes.py), con la app detenida y tests previos.

_(Continuará con WP0.4: `verify_saldos.py` — corregir `por_cobrar` vs derivación.)_

### WP0.4 — `verify_saldos.py`: corregir `cuotas.por_cobrar` vs la derivación de la app

**Hallazgo:** la app (`financiamientos.py`, `reportes.py`) **deriva** el saldo pendiente en tiempo real como `GREATEST(0, monto_cuota - SUM(pagos.monto_usd_abonado))`. La columna `cuotas.por_cobrar` es un campo **importado** del Excel original que la app **no usa** para cálculos (solo `db/schema.py` y `db/importer.py` la referencian; `financiamientos.py` inserta/actualiza cuotas **sin setearla** → queda NULL para cuotas nuevas).

**Estado detectado (inconsistencia de datos):** de 4,198 cuotas:
- **1,351 STALE** — `por_cobrar` persistido ≠ derivación real.
- **40 NEGATIVOS** — `por_cobrar < 0` (inválido).
- **329 NULL** — cuotas creadas por la app.

**Ejemplo representativo:** `id=1317` con `monto_cuota=365.25` pero `por_cobrar persistido=3786.80` (10× el monto) — dato stale del Excel que no refleja los pagos registrados.

**Decisión (corrección):** se creó `scripts/verify_saldos.py` con un **backfill integral** (un solo `UPDATE` vía CTE) que fija `por_cobrar = GREATEST(0, monto_cuota - SUM(monto_usd_abonado))` para toda cuota con `NULL`, negativo o diferencia > 0.005. No modifica `monto_cuota`, `pagos`, ni ninguna otra columna. La app no usa la columna, así que **no hay impacto funcional** — solo se elimina la contradicción en la BD.

**Backup previo:** `C:\Temp\fonpesca_backup_wp04.dump` (estado post-numeric_money + data_quality_issues, 584 KB) — rollback real disponible.

**Resultado tras el backfill:** 1,264 cuotas actualizadas → **NULL=0, Negativos=0, STALE=0** (4,198/4,198 consistentes).

**Suite:** 19 passed (exit 0) — la app sigue derivando el saldo correctamente.

**Nota:** el `--fix` es idempotente (re-ejecutarlo no cambia nada porque ya no hay NULL/negativo/stale). Sin `--fix`, el script solo reporta (read-only).

### WP0.5 — Tests de concurrencia (pool diferido) + importador CLI

**Tests de concurrencia (`tests/test_concurrency.py`, 4 tests nuevos):** validan el pool diferido de `db/connection.py`:

| Test | Qué verifica |
|---|---|
| `test_pool_creates_single_instance` | El pool se crea **una sola vez** (singleton) y usa `minconn=2 maxconn=10`. |
| `test_pool_lazy_no_connect_on_import` | El pool **NO conecta al importar** el módulo (lazy) — se crea en el primer `_ensure_pool()`. |
| `test_pool_thread_safe` | 4 threads llamando `_ensure_pool()` concurrentemente reciben el **mismo pool** (lock), sin crear duplicados. |
| `test_dos_conexiones_simultaneas` | **Integración real** (skip si no hay BD): 2 threads obtienen conexiones del pool y ejecutan `SELECT` simultáneamente sin "pool exhausted" ni deadlock. |

**Importador CLI:** `db/importer.py` tiene `__main__` (acepta `data_dir` como `sys.argv[1]`) y `import_csvs()` — verificado importable e invocable. Los CSVs no están en el repo (`data/` no existe; son datos de producción), por lo que el import end-to-end se probará cuando se disponga de los archivos.

**Resultado de FASE 1 (estado de BD):**
- `alembic current` = `0aca5888fe19 (head)`.
- **0 columnas REAL/DOUBLE** (todas numeric).
- **0 por_cobrar negativos**, **0 por_cobrar NULL** (4,198/4,198 consistentes con la derivación).
- `data_quality_issues`: 83 issues registrados.
- Conteos: financiamientos 4,901 · cuotas 4,198 · pagos 3,811 · beneficiarios 4,221.

**Suite completa:** **23 passed** (19 originales + 4 de concurrencia), exit 0.

---

## Fin de FASE 1 — Punto de corte seguro

**FASE 1 completa** (WP0.0 → WP0.5). Decisión reportada al usuario antes de FASE 2:

### Decisiones de FASE 1 (para aprobación)
1. **WP0.3 `dates_to_date` DIFERIDO** — la app depende de que las fechas sean TEXT (`financiamientos.py:24,200` slicing; `reportes.py:335,428` `date < text`). Convertir a DATE rompería la app. Se hizo la parte segura (`data_quality_issues` + `sanitize_dates.py`); la conversión será cambio coordinado migración+código en fase posterior.
2. **WP0.4 backfill `por_cobrar`** — la columna era stale (1,351 cuotas con valores desactualizados del Excel, 40 negativas). La app deriva el saldo y NO usa la columna, pero se corrigió para eliminar la contradicción en la BD. Sin impacto funcional.
3. **Pendiente para FASE 2 (backfill contratos)** — conservar identificadores `MF-COJ-…` existentes (no regenerarlos).
4. **Pendiente para FASE 4 (clasificación)** — 246 financiamientos sin clasificar → "NO CLASIFICADO".

### Backups disponibles (rollback real)
- `C:\Temp\fonpesca_backup_fase1.dump` — pre-numeric_money (estado FASE 0).
- `C:\Temp\fonpesca_backup_wp04.dump` — post-numeric_money + data_quality_issues (pre-backfill por_cobrar).

_(Próximo: FASE 2 — nomenclatura.)_

---

## FASE 2 — Nomenclatura (`numero_contrato`)

**Objetivo:** normalizar los códigos de contrato al formato canónico `MF-{ESTADO}-{SEQ}-{YY}-{R|NR}`, conservando los identificadores existentes (no regenerarlos) y rellenando los NULLs.

### Diagnóstico (scripts `diagnose_contracts.py` + `investigate_contracts.py` + `preflight_contracts.py`)

**Estado inicial (por tabla):**

| Tabla | Total | Canónico | NULL | Otros no-canónicos |
|---|---|---|---|---|
| financiamientos | 4,901 | 3,580 | 917 | 404 |
| cuotas | 4,198 | 4,036 | 0 | 162 |
| renov_parque_motor | 1,302 | 1,029 | 140 | 133 |
| actividades_conexas | 231 | 203 | 7 | 21 |

**Hallazgos clave:**
1. **El formato canónico dominante es `MF-{ESTADO}-{SEQ}-{YY}-{R|NR}`** (5 partes, 3 letras de estado, secuencia, año 2 dígitos, sufijo R/NR).
2. **La posición 2 es código de estado/municipio** (`SUC`, `ZUL`, `LAG`=La Guaira, `LGU`=Lagunillas, etc.).
3. **`CF-` (239), `C-` (9), `DF-` (32) son series SEPARADAS** — `CF→MF` colisiona 239/239 (existe `MF-XXX-N-YY-R` para cada `CF-XXX-N-YY-R`). No se pueden fusionar.
4. **`LG` (269) = La Guaira** (abreviación 2-letras de `LAG`); **`NE` (26) = Nueva Esparta** (abreviación de `NUE`); **`ZUIL` (1) = typo de `ZUL`**.
5. **`LAG` NO es Lara** — es La Guaira (verificado por campo `estado`).
6. **`LARA` no tenía código en ninguna tabla** — se creó `LAR`.
7. **`modalidad` determina el sufijo**: `REEMBOLSABLE→R`, `NO REEMBOLSABLE→NR` (0 excepciones cuando hay modalidad; 232 con modalidad NULL son códigos existentes).
8. **La secuencia `SEQ` es única por (código, año, sufijo)** — verificado 0 duplicados.

### Decisiones de FASE 2 (reportadas para aprobación)

1. **Normalizar solo abreviaciones inequívocas y sin colisión:** `LG→LAG`, `NE→NUE`. Verificado 0 colisiones en las 4 tablas.
2. **NO fusionar variantes 3-letras** (`LGU→LAG`, `NES→NUE`, `DEL→DTA`, `DIS→DCA`, `MÉR→MER`, `TÁC→TAC`, `AMA→AMZ`) — la preflight detectó 79 colisiones en financiamientos y 36 en cuotas. Se mantienen como están.
3. **NO fusionar prefijos de programa** (`CF`, `C`, `DF`) — son series separadas (colisionan).
4. **Generar códigos para los 875 financiamientos NULL no-DONACIÓN** en formato `MF-{COD}-{SEQ}-{YY}-{R|NR}`, secuencia por (código, año, sufijo).
5. **Dejar 42 financiamientos DONACIÓN como NULL** — no son contratos (los 4 existentes usan `CERTIFICADON°XXX-2026`).
6. **Generar códigos propios para renov/actividades NULLs** (112 renov) siguiendo su secuencia; 28 renov + 7 actividades sin estado/año quedan NULL.
7. **13 valores no-parseables** (anotaciones: `TIENDA`, `FALTACTO`, `CERTIFICADON°`, `TA-*`, `TI`, `TIENDAITINERANTE`, `LG-3-25-NR`) se mantienen como están — no son contratos.

### Aplicación

- **Backup pre-FASE 2:** `C:\Temp\fonpesca_backup_fase2_pre_backfill.dump` (585 KB, `pg_restore -l` validado).
- **Script:** `scripts/backfill_contracts.py` (dry-run + `--apply` + `--verify`).
- **Resultado:** 295 normalizados (36 fin + 126 cuotas + 105 renov + 28 actv), 875 generados, 0 colisiones, 112 renov generados, 0 cuotas a sincronizar.

### Verificación final

| Métrica | Resultado |
|---|---|
| financiamientos con código | 4,859 / 4,901 (42 NULL = DONACIÓN) |
| duplicados financiamientos | **0** (UNIQUE satisfecho) |
| cuotas NULLs | **0** |
| renov NULLs | 28 (sin estado/año) |
| actividades NULLs | 7 (sin estado/año) |
| no-parseables | 13 (anotaciones) |
| Suite pytest | **23 passed** |

**Bug latente corregido en `tests/test_concurrency.py`:** `_bd_disponible()` usaba default `admin123` pero `_ensure_pool()` usaba `postgres` (de `db/connection.py`). Sin `DATABASE_URL` en el entorno, `_bd_disponible()` conectaba pero `_ensure_pool()` fallaba con `UnicodeDecodeError` (libpq devuelve error cp1252 que psycopg2 no decodifica). Se fijó un default compartido (`_TEST_DB_URL`).

**Nota:** `LAG` es La Guaira, no Lara. El código `LAR` (creado para Lara) es nuevo.

---

## FASE 3 — Correlativo por estado

### Objetivo

Generar automáticamente el `numero_contrato` en el backend al **crear** un financiamiento, usando un correlativo **por estado** (decisión del usuario): `MF-{ESTADO}-{SEQ}-{YY}-{R|NR}`, donde `SEQ` es la siguiente secuencia para el par `(código de estado, año, sufijo R/NR)`.

### Implementación

| Componente | Cambio |
|---|---|
| `utils/nomenclatura.py` | Módulo compartido: `ESTADO_TO_CODE`, `code_state()`, `suffix_for_modalidad()`, `yy_from_anio()`, `es_canonico()`, `parse_contrato()`, `build_contrato()`. Reutilizado por backfill (FASE 2) y servicio de correlativo (FASE 3). |
| `services/contrato_service.py` | `generar_siguiente_codigo()` calcula el siguiente `SEQ` con `pg_advisory_xact_lock(hashtextextended('MF:COD:YY:SUF', 0))` para concurrencia segura; `validar_o_generar()` genera si viene vacío, valida si ya tiene valor. |
| `routes/financiamientos.py` | Endpoint `GET /correlativo` (preview, NO inserta). En `create_financiamiento`, si `numero_contrato` viene vacío se genera (deja de ser obligatorio). En `update_financiamiento`, si viene vacío se conserva el existente (no regenerar, evita romper referencias de cuotas). |
| `templates/index.html` | Botón "Generar" junto al campo N° Contrato (`genContrato()`). |
| `static/app/globals.js` | `genContrato()` llama al endpoint y rellena el campo; `saveFin()` ya no exige número (el backend lo genera) y muestra el código generado. |
| `static/app/main.js` | Expone `window.genContrato` (los `onclick` en HTML requieren exposición en `window`). |
| `tests/test_contrato_service.py` | 14 unitarios (nomenclatura + `validar_o_generar` con mock) + 3 de integración (BD real: código canónico, sin colisión, secuencia independiente por estado). |

### Detalle del algoritmo de correlativo

1. Se mapea `estado` → código de 3 letras (`SUC`, `ZUL`, `LAG`, `LAR`, ...).
2. `anio` → últimos 2 dígitos (`2026`→`26`).
3. `modalidad` → sufijo (`REEMBOLSABLE`→`R`, `NO REEMBOLSABLE`→`NR`; DONACIÓN no genera).
4. Se toma `pg_advisory_xact_lock` sobre la clave `MF:{COD}:{YY}:{SUF}` — serializa escrituras concurrentes por estado/año/modalidad.
5. `SEQ = MAX(seq existente para la clave) + 1`, considerando solo filas con 3.ª parte numérica (guarda contra datos sucios que romperían el CAST).
6. Se construye `MF-{COD}-{SEQ}-{YY}-{SUF}`.

### Decisiones tomadas por mi cuenta (reportadas)

1. **`numero_contrato` deja de ser obligatorio al crear** — si viene vacío, el backend genera el correlativo (antes el frontend lo exigía).
2. **Al editar, si viene vacío se conserva el existente** — no se regenera, para no romper referencias en `cuotas.numero_contrato`.
3. **El endpoint `/correlativo` es solo preview** — no inserta; el botón "Generar" solo rellena el campo. La inserción real ocurre al guardar.
4. **`get_db_connection()` devuelve conexión cruda psycopg2** — se envuelve en `ConnWrapper` dentro de `generar_siguiente_codigo` para usar la misma API `.execute()` en ambos caminos (ruta y standalone).
5. **Guarda `~ '^[0-9]+$'` en el `MAX(split_part::INTEGER)`** — un registro con secuencia no numérica ya no rompe la generación para esa clave.
6. **Se mantienen los prefijos de programa** (`CF`, `C`, `DF`) como series válidas al editar — no se regeneran.

### Verificación

| Chequeo | Resultado |
|---|---|
| Tests unitarios `test_contrato_service.py` | 14 passed |
| Tests integración (BD real) | 3 passed |
| Suite completa | **40 passed** (23 previos + 17 nuevos) |
| Build esbuild (entry `static/app/main.js`) | **exit 0, 118 KB** |
| Compilación Python (py_compile) | OK |

### Verificación en vivo (servidor real, `admin/admin123`, puerto 5000)

Se arrancó `run_local.py` (Waitress) y se probó el flujo completo vía HTTP:

| Prueba | Resultado |
|---|---|
| `GET /correlativo?estado=SUCRE&anio=2026&modalidad=REEMBOLSABLE` | **200** → `MF-SUC-41-26-R` (max real 40 + 1) |
| `GET /correlativo?estado=ZULIA&anio=2026&modalidad=NO REEMBOLSABLE` | **200** → `MF-ZUL-1-26-NR` (sin registros previos → 1) |
| `GET /correlativo?estado=LA GUAIRA&anio=2025&modalidad=REEMBOLSABLE` | **200** → `MF-LAG-76-25-R` (max real 75 + 1) |
| `GET /correlativo?modalidad=DONACIÓN` | **400** (correcto, no genera sufijo) |
| `GET /correlativo` sin `modalidad` | **400** (campo faltante) |
| `POST /financiamientos` con `numero_contrato=""` | **200** → `{"generado":true,"numero_contrato":"MF-SUC-41-26-R"}` |
| `GET /financiamientos/16464` | `numero_contrato` persistido = `MF-SUC-41-26-R` |
| `DELETE /financiamientos/16464` | **200** → `{"ok":true}` |
| Cero residuo (fin/cuotas/beneficiario de prueba) | Verificado con psql: 0 filas |
| Secuencia `SUC/26/R` tras delete | Restaurada a max=40 |

---

## FASE 4 — Clasificación

### Objetivo

Marcar como `NO CLASIFICADO` los financiamientos cuyos 3 campos de clasificación (`tipo_financiamiento`, `sub_tipo_financiamiento`, `programa`) están todos vacíos/NULL, en lugar de dejarlos NULL. Así quedan explícitos en filtros y reportes.

### Diagnóstico

| Métrica | Valor |
|---|---|
| Total financiamientos | 4,901 |
| `tipo_financiamiento` NULL | 248 |
| `sub_tipo_financiamiento` NULL | 248 |
| `programa` NULL | 246 |
| **Totalmente sin clasificar (3 campos NULL)** | **246** (origen `ABONOS` 215 + `RENOV` 31) |
| Parcialmente clasificadas (`programa`=PESCA SUSTENTABLE, tipo/sub_tipo NULL) | 2 (se dejan como están) |
| Columna dedicada "clasificación" | No existe |

### Implementación

| Componente | Cambio |
|---|---|
| `utils/clasificacion.py` | Reglas compartidas: `PENDIENTE='NO CLASIFICADO'`, `es_sin_clasificar(tipo, sub_tipo, programa)`, `sql_predicate()` y `sql_set_pendiente()` (fragmentos SQL reutilizables). |
| `scripts/classify_financiamientos.py` | `--dry-run` (reporte), `--apply` (UPDATE transaccional + registro en `logs` con `usuario_id` de admin), `--verify`. |
| `tests/test_clasificacion.py` | 12 unitarios: `es_sin_clasificar` (NULL/vacío/espacios/presentes), constantes, fragmentos SQL. |

### Decisiones tomadas por mi cuenta (reportadas)

1. **Alcance = 246 filas totalmente NULL** (decisión del usuario): se marcan `NO CLASIFICADO` en `tipo_financiamiento`, `sub_tipo_financiamiento` y `programa`.
2. **Las 2 filas parciales se dejan como están** (`programa=PESCA SUSTENTABLE`, tipo/sub_tipo NULL) — decisión del usuario; no se tocan.
3. **El log usa `usuario_id` del admin (1)** — la primera versión usó `usuario_id=0` y violó la FK `logs_usuario_id_fkey`; el rollback preservó los datos. Se corrigió consultando el id de `username='admin'`.
4. **Transacción atómica**: UPDATE + INSERT en `logs` se comitean juntos; si el log falla, rollback total (verificado: 246 intactos tras el fallo inicial).
5. **Predicado con `TRIM` + `COALESCE`** para tratar NULL, `''` y `'   '` como equivalentes, consistente con el fallback `'NO ESPECIFICADO'` de `reportes.py`.

### Backups (rollback real, no `alembic downgrade`)

- **Backup pre-aplicación:** `C:\Temp\fonpesca_backup_fase4_pre_clasificacion.dump` (557 KB, `pg_restore -l` validado).
- **Prueba de restauración real:** se restauró el dump en una BD temporal `fonpesca_restore_proof` (EXIT 0) → **246 sin clasificar y 4,901 financiamientos** (estado pre-update). Se eliminó la BD temporal. Con esto, el rollback real de FASE 4 es viable desde el backup.

### Verificación

| Chequeo | Resultado |
|---|---|
| Dry-run | 246 |
| `--apply` | **246 actualizados** |
| `--verify`: sin clasificar (3 NULL) | **0** |
| `--verify`: marcados `NO CLASIFICADO` | **246** |
| `--verify`: con algún campo vacío | 2 (parciales, intactas) |
| Tests `test_clasificacion.py` | 12 passed |
| Suite completa | **52 passed** (40 previos + 12 nuevos) |
| Build esbuild | sin cambios de frontend (118 KB) |
| Rollback real desde backup | Verificado (BD temporal restaurada = estado pre-update) |

### Nota sobre FASE 5 — Excepción ministerial (decidida por el usuario)

La excepción ministerial queda **pospuesta**: el usuario la definirá al final, cuando todo esté listo y funcionando. El único indicio en datos es `origen='ESPECIAL'` (342 registros), pero **no** se ejecutará ninguna migración/backfill hasta que el usuario indique el criterio exacto. Se retoma al cierre del proyecto (antes de consolidación).

_(Próximo: FASE 6 — Reportes.)_

---

## FASE 6 — Reportes (integración F2-F4 + reporte de clasificación)

**Alcance aprobado por el usuario:** integrar la clasificación (FASE 4) y el correlativo (FASE 2-3) en los reportes existentes, **y** añadir un reporte nuevo de clasificación (tipo/sub_tipo/programa) para auditar los `NO CLASIFICADO`.

### Qué se hizo

1. **`routes/reportes.py`**
   - `_resumen_general_data()` ahora devuelve también el bloque **`programas`** (agrupado por `programa` con fallback `'NO ESPECIFICADO'`), además de `totales`/`estados`/`tipos`.
   - Excel del reporte general (`/reporte/general/excel`) añade la **hoja 4 "Por Programa"** (estilizada).
   - **Nuevo endpoint `GET /reporte/clasificacion`** y **`GET /reporte/clasificacion/excel`**: agrupan por `(tipo_financiamiento, sub_tipo_financiamiento, programa)` con conteos, beneficiarios, monto total, por cobrar y cuotas pendientes. Usa `GREATEST(0, ...)` (saldos nunca negativos) y `TRIM`+`COALESCE` con fallback `'NO CLASIFICADO'`.
2. **`templates/index.html`**
   - Botón **"Reporte Clasificación"** junto al de "Reporte General" en el Dashboard.
   - Modal **`modal-reporte-clasificacion`**: tarjetas de totales, filtros por tipo y programa, tabla y botón de exportación.
   - Sección **"Detalle por Programa"** en el modal del reporte general (`rg-tbody-programas`).
3. **`static/app/globals.js`**
   - `openReporteGeneral()` renderiza la tabla de programas.
   - Nuevas funciones **`openReporteClasificacion()`**, `renderReporteClasificacion()` (filtros en vivo) y **`exportarReporteClasificacionExcel()`**.
4. **`static/app/main.js`** — expone las funciones nuevas en `window` para los handlers inline.
5. **`tests/test_reportes.py`** (nuevo, 6 tests) — unitarios de la agregación con conexión mockeada; verifican estructura, fallbacks y `GREATEST(0,...)`.

### Verificación

| Chequeo | Resultado |
|---|---|
| Suite completa | **58 passed** (52 previos + 6 nuevos) |
| Build esbuild (main.js → temp) | 122.5 KB, EXIT 0 (no se tocó `bundle.js`) |
| Consulta `/reporte/clasificacion` vs BD real | 16 grupos; 248 con tipo `NO CLASIFICADO` (246 completos + 2 parciales); 4,901 contratos |
| Consulta `/reporte/general` vs BD real | 8 grupos de programa; `por_cobrar` = 251,661.99 (no negativo) |

### Decisiones tomadas por mi cuenta (reportadas)

1. **Las 2 filas parciales** (programa=`PESCA SUSTENTABLE`, tipo/sub_tipo NULL) aparecen como `NO CLASIFICADO` en el reporte de clasificación (solo el `tipo` y `sub_tipo`), porque efectivamente carecen de clasificación. No se alteran — es el reflejo fiel de la auditoría.
2. **Filtros del modal de clasificación** por `tipo` y `programa` (no por estado), porque la clasificación no es geográfica.
3. **Saldos siempre no negativos** con `GREATEST(0, ...)` en las nuevas consultas, consistente con el resto del sistema.

_(Próximo: FASE 7 — Filtros.)_

---

## FASE 7 — Filtros (clasificación y dominio en listados)

**Alcance delegado por el usuario** ("como creas mejor, procede"): añadir los filtros de clasificación (FASE 4) y dominio a las listas de Financiamientos, Recuperación y Motores, de forma que se pueda auditar y segmentar sin salir de la vista.

### Qué se hizo

1. **`routes/financiamientos.py`**
   - El listado `GET /financiamientos` acepta **5 filtros nuevos**: `tipo_contrato`, `origen`, `tipo_financiamiento`, `sub_tipo_financiamiento`, `programa` (todos parametrizados con `%s`, sin concatenación).
   - **Nuevo endpoint `GET /financiamientos/filtros`**: devuelve los **valores distintos no vacíos** de esos 5 campos (via `SELECT DISTINCT` + `TRIM <> ''`), para poblar los `<select>` del frontend sin valores huérfanos.
2. **`db/queries.py`** — `build_rec_query()` acepta `origen`, `programa` y `tipo_financiamiento` (filtros `f.origen=%s`, `f.programa=%s`, `f.tipo_financiamiento=%s`, parametrizados).
3. **`routes/pagos.py`** y **`routes/reportes.py`** — los llamadores de `build_rec_query()` leen `origen`/`programa`/`tipo_financiamiento` de `request.args` y los propagan (Recuperación y Motores).
4. **`templates/index.html`**
   - Barra de Financiamientos: selects **Tipo Contrato, Origen, Tipo Financiamiento, Sub Tipo, Programa** (además de Modalidad/Año existentes).
   - Barras de Recuperación y Motores: selects **Origen** y **Programa**.
5. **`static/app/pages/financiamientos.js`**
   - `loadFin()` envía los 5 filtros nuevos a `/financiamientos`.
   - **`loadFinFiltros()`** (nueva): consume `/financiamientos/filtros` y rellena los 5 selects de Financiamientos + los 2 de Recuperación + los 2 de Motores (comparten valores de origen/programa).
6. **`static/app/pages/recuperacion.js`** — `getRecParams()`/`loadRec()`/`exportarRecuperacion()` incluyen `origen` y `programa`.
7. **`static/app/pages/motores.js`** — `getMotParams()`/`loadMot()`/`exportarMotores()` incluyen `origen` y `programa`.
8. **`static/app/main.js`** — `init()` llama a `loadFinFiltros()` tras cargar el dashboard.
9. **`tests/test_build_rec_query.py`** — **+5 tests** (origen, programa, tipo_financ, combinación con filtros existentes, inyección SQL parametrizada).
10. **`tests/test_filtros.py`** (nuevo) — **9 tests de integración** contra la BD real: estructura/valores/no duplicados de `/filtros`, listado filtrado por origen/tipo_contrato/programa, listado sin filtros, y `/cuotas/pendientes` filtrado por origen/programa (Recuperación y Motores). Los tests de cuotas eligen **dinámicamente** un valor con filas para no ser vacíos.

### Verificación

| Chequeo | Resultado |
|---|---|
| Suite completa | **73 passed** (58 previos + 5 build_rec + 9 filtros + 1 motores) |
| Build esbuild (main.js → temp) | 125.0 KB, EXIT 0 (no se tocó `bundle.js`) |
| `GET /financiamientos/filtros` vs BD real | 200; 7 orígenes, 8 programas, 8 sub_tipos, 7 tipos_contrato, 3 tipos_financiamiento; `NO CLASIFICADO` presente en programas/sub_tipos/tipos_financ |
| `GET /financiamientos?origen=ABONOS` | total=215 (coincide con el conteo real de ABONOS); todas las filas con `origen=ABONOS` |
| `GET /cuotas/pendientes` filtrado | ORDINARIO 4,047 / ABONOS 34 / TIENDA PESQUERA 85 / RENOV 31 (no-motores); ORDINARIO 485 y PESCA SUSTENTABLE 485 (motores) — subconjunto del universo completo |

### Decisiones tomadas por mi cuenta (reportadas)

1. **`tipo_contrato` NO es un campo de clasificación** — guarda `COLECTIVO`/`INDIVIDUAL`/`GRUPO SOLIDARIO`/`REEMBOLSABLE`/etc. El fallback `NO CLASIFICADO` de FASE 4 vive en `tipo_financiamiento`, `sub_tipo_financiamiento` y `programa`. Por eso se añadió `tipo_contrato` como filtro de **dominio** (no de clasificación), y los tests lo distinguen.
2. **Los selects de Recuperación/Motores comparten** los valores de `origen`/`programa` con Financiamientos (misma fuente `/filtros`), evitando una llamada extra y duplicación.
3. **Filtros combinables** con los existentes (estado, municipio, CONPPA, modalidad, año, búsqueda) — todos `AND` en el `WHERE`.
4. **`/cuotas/pendientes` no proyecta `origen`/`programa`** en el `SELECT` (solo los filtra en `WHERE`); el cambio es mínimo y no altera la forma de la respuesta, por lo que el frontend de Recuperación/Motores no requiere cambios de renderizado.
5. **Los tests de integración eligen dinámicamente** un valor de filtro con ≥1 fila (no el primero alfabético), para que no sean vacíos y verifiquen la restricción real del subconjunto.



# ══════════════════════════════════════════════════════════════
# FASE 5 - Excepción Ministerial (implementación)
# ══════════════════════════════════════════════════════════════

### Qué se hizo

La excepción ministerial se interpreta como **`origen = 'ESPECIAL'`** (342 filas en la BD).
Se implementó como un **flag derivado** (no destructivo, sin migración ni backfill):

- `SELECT ... , (origen = 'ESPECIAL') AS es_excepcion_ministerial` en `GET /financiamientos`.
- Filtro opcional `?excepcion_ministerial=true|false` en el listado.
- Bloque `excepcion_ministerial` en `_resumen_general_data()` (reporte general):
  `{ total_contratos, monto_total, por_cobrar, cuotas_pendientes }`.
- Frontend: select `fin-exc-min` (Sí/No) en la barra de Financiamientos, insignia
  `EXC. MIN.` en las filas, campo "Excepción Ministerial" en el detalle, y stat
  `rg-exc` (tarjeta dorada) en el Reporte General.

### Archivos

1. **`routes/financiamientos.py`** - filtro `excepcion_ministerial` + `es_excepcion_ministerial`.
2. **`routes/reportes.py`** - bloque `excepcion_ministerial` en el reporte general.
3. **`templates/index.html`** - select `fin-exc-min` + tarjeta `rg-exc`.
4. **`static/app/pages/financiamientos.js`** - `loadFin()` envía el filtro; badge y detalle.
5. **`static/app/globals.js`** - `rg-exc` en `openReporteGeneral()`.
6. **`tests/test_reportes.py`** - +2 tests (bloque excepción + SQL filtrado).
7. **`tests/test_filtros.py`** - +2 tests de integración (filtro true/false).

### Verificación

| Chequeo | Resultado |
|---|---|
| Suite completa tras FASE 5 | **77 passed** |

### Decisión tomada por mi cuenta (reportada)

1. **`origen = 'ESPECIAL'` es una hipótesis refinable.** No hay otra señal en el esquema
   que indique "excepción ministerial". Si el usuario define otra regla, basta ajustar
   la condición (derivada) sin tocar datos.
2. **Flag derivado, no columna.** Evita migración/backfill y mantiene la BD intacta;
   el cálculo es O(1) en el SELECT.

# ══════════════════════════════════════════════════════════════
# FASE 8 - Recibos de abono (DOCX)
# ══════════════════════════════════════════════════════════════

### Qué se hizo

Recibo DOCX construido **desde cero con python-docx** (sin plantilla externa), con
montos en formato venezolano `1.234.567,89`.

### Archivos

1. **`services/recibo_service.py`** (nuevo):
   - `fmt_monto(val)` - formato venezolano, tolera `None`.
   - `generar_recibo_docx(pago, cuota, financiamiento) -> bytes` - documento con
     encabezado institucional, N° de recibo, tabla de datos y firma.
2. **`routes/pagos.py`** - endpoint `GET /abonos/<int:abono_id>/recibo` (login_required)
   que devuelve el DOCX como attachment.
3. **`tests/test_recibo.py`** (nuevo) - **8 tests** (6 unitarios + 3 integración).

### Verificación

| Chequeo | Resultado |
|---|---|
| Suite completa tras FASE 5+8 | **85 passed** |

### Decisión tomada por mi cuenta (reportada)

1. **Recibo sin plantilla externa** - el esquema no tenía plantilla de recibo; se
   construyó desde cero para ser autónomo y no depender de un `.docx` en el repo.
2. **El recibo usa `monto_usd_abonado`/`monto_bs_abonado` del pago** y datos del
   financiamiento; si el pago no tiene contrato asociado, usa campos vacíos (tolerante).

# ══════════════════════════════════════════════════════════════
# FASE 9 - Mail-merge (DOCX combinado)
# ══════════════════════════════════════════════════════════════

### Qué se hizo

Generación batch de documentos (finiquito) desde la plantilla, combinados en un solo
DOCX con salto de página entre registros. Sin dependencias externas (`docxcompose`).

### Archivos

1. **`services/mailmerge_service.py`** (nuevo):
   - `combinar_docx(lista_bytes)` - fusiona varios DOCX clonando el XML del body,
     insertando `<w:br w:type="page"/>` entre ellos; conserva el `sectPr` base.
   - `generar_mailmerge_docx(registros, template_path, app_root_path)` - genera un
     finiquito por registro y los combina. Lanza `ValueError` si no hay registros.
2. **`routes/reportes.py`** - `POST /reporte/mailmerge`:
   - Cuerpo `{'financiamiento_ids': [...]}` (selección explícita), **o**
   - Cuerpo con filtros `{'estado','programa','origen','q','excepcion_ministerial','limite'}`
     (selección server-side, límite por defecto 500, máx. 5000).
   - La clave `financiamiento_ids` presente pero vacía => 400.
3. **`templates/index.html`** - botón `📄 Mail-merge` en Financiamientos + botón
   "Generar Finiquitos (Mail-merge)" en el modal de Consolidado.
4. **`static/app/pages/financiamientos.js`** - `generarMailmergeFin()` (usa filtros actuales).
5. **`static/app/globals.js`** - `generarMailmergeConsolidado()`.
6. **`static/app/main.js`** - exporta las funciones nuevas a `window`.
7. **`tests/test_mailmerge.py`** (nuevo) - **11 tests** (5 unitarios + 6 integración).

### Verificación

| Chequeo | Resultado |
|---|---|
| Suite completa tras FASE 5+8+9 | **94 passed** (con FASE 10: 106) |
| Build esbuild (main.js a temp) | **133.0 KB**, EXIT 0 (`bundle.js` intacto) |

### Decisión tomada por mi cuenta (reportada)

1. **Mail-merge sobre finiquito** - la plantilla disponible es el finiquito; el
   mail-merge genera un finiquito por contrato. Es el caso de uso batch natural.
2. **Selección por filtros server-side** evita que el frontend traiga miles de IDs;
   el límite (500) previene documentos gigantes.
3. **Sin `docxcompose`** - no está instalado; se usa clonado del body XML, que es
   estándar y no añade dependencias.

# ══════════════════════════════════════════════════════════════
# FASE 10 - Reporte Consolidado de Recuperación
# ══════════════════════════════════════════════════════════════

### Qué se hizo

Reporte unificado de las **3 fuentes de recuperación** en forma común:
FINANCIAMIENTOS (financiamientos+cuotas+pagos), ACTIVIDADES CONEXAS, RENOV PARQUE MOTOR.

### Archivos

1. **`db/queries.py`** - `build_consolidado_query(estado, fuente, programa, q) -> (sql, params)`:
   - `UNION ALL` de las 3 fuentes con columnas comunes:
     `fuente, numero_contrato, beneficiario, cedula, estado, conppa, anio,
      monto_financiado_usd, total_abonado_usd, deuda_total_usd, programa`.
   - `GREATEST(0, ...)` en `deuda_total_usd` de **las 3 fuentes** (nunca saldos negativos).
2. **`routes/reportes.py`**:
   - `GET /reporte/consolidado` - JSON `{ data, resumen }` (montos a `float`).
   - `GET /reporte/consolidado/excel` - exportación Excel (openpyxl + `style_ws`).
   - `_consolidado_rows()` - helper que normaliza montos.
3. **`templates/index.html`** - botón `📁 Reporte Consolidado` en Dashboard + modal
   `modal-reporte-consolidado` (stats, filtro de fuente, búsqueda, tabla, export, mail-merge).
4. **`static/app/globals.js`** - `openReporteConsolidado()`, `renderReporteConsolidado()`,
   `exportarReporteConsolidadoExcel()`, `generarMailmergeConsolidado()`.
5. **`static/app/main.js`** - exporta las funciones a `window`.
6. **`tests/test_consolidado.py`** (nuevo) - **10 tests** (6 unitarios + 4 integración).

### Verificación

| Chequeo | Resultado |
|---|---|
| Suite completa final | **106 passed**, EXIT 0 |
| Build esbuild (main.js a temp) | **133.0 KB**, EXIT 0 (`bundle.js` intacto) |
| `GET /reporte/consolidado` | 200; 3 fuentes presentes; montos >= 0 (se aplica GREATEST) |

### Decisión tomada por mi cuenta (reportada)

1. **`GREATEST(0, ...)` en las 3 fuentes** - `actividades_conexas`/`renov_parque_motor`
   guardan `deuda_total_usd` crudo que puede ser negativo; se fuerza >= 0 para cumplir
   "nunca saldos negativos" sin modificar los datos.
2. **`programa = 'NO APLICA'`** para las fuentes que no lo tienen (actividades/renov),
   manteniendo la columna común de tipo texto.
3. **`monto_financiado_usd` de renov = `costo_motor_usd`** - es el análogo del monto
   financiado en esa fuente.
4. **No se añadió decorador CSRF** en los nuevos endpoints: el código existente no lo
   implementa y los tests no envían Origin/Referer; se mantuvo consistencia con el
   patrón `@login_required` del resto de la app.

---

## FASE 11 — Consolidación de datos con los 3 Excel homologados

### Contexto

El usuario entregó 3 archivos Excel homologados (descargados de la BD de producción
anterior) para consolidar con la BD viva:

- `1_MAESTRO_BENEFICIARIOS_CREDITOS_HOMOLOGADO.xlsx` (5269 filas, 30 cols)
- `2_DETALLE_ABONOS_CUOTAS_HOMOLOGADO.xlsx` (4052 filas, 26 cols)
- `3_REGISTROS_EXCLUIDOS_Y_HUERFANOS.xlsx` (77 filas, 10 cols)

Objetivo: máxima coherencia — añadir los registros que no están en la BD y corregir
los que están mal (datos antiguos), sin perder el historial de pagos existente.

### Análisis previo (mandato: no reemplazar a ciegas)

| Verificación | Resultado |
|---|---|
| Coherencia interna Excel | Sumas cuadran EXACTAS: abonos 89,208.15 USD; saldo 1,460,701.37 USD |
| Montos nunca negativos | Sí (0–8000 USD en maestro; 0–2564.44 en abonos) |
| `credito_uid_resuelto` huérfanos | 0 (todos en MAESTRO) |
| Clave de matching | **cédula** (94% match) > contrato (77%, secuencias re-numeradas FASE 3) |
| Cobertura de `actividades_conexas`/`renov_parque_motor` | NO cubiertas (0 contratos en MAESTRO) — preservar intactas |
| Cobertura de pagos | Excel solo 36% (89k vs 249k USD) — preservar `pagos_detallados` |
| Granularidad MAESTRO | Por **insumo** (N filas = 1 contrato) → agrupar por contrato |

**Mismatches estructurales detectados** (razón por la que NO se truncó+recargó):
- Contrato no es clave fiable: la BD re-numeró por estado (FASE 3); el MAESTRO conserva
  la numeración original. `MF-BOL-100-22-R` (BD) no tiene `MF-BOL-0100-22-R` en MAESTRO.
- Cédulas sucias en BD: 93 con formato raro (`\xa011063715`, `11063715V-6800401`,
  múltiples cédulas separadas por `/`, `J-003286435`).
- 997 contratos BD sin equivalente en MAESTRO (TIENDA PESQUERA/ORDINARIO/ESPECIAL/ABONOS).
- 535 contratos MAESTRO sin equivalente en BD (CERTIFICADOS 2026, ACTA, DONACIÓN).
- Literales compartidos (DONACIÓN 205 cédulas, ACTA COMPROMISO 28) — no son contratos.

### Estrategia de merge (transaccional, todo-o-nada)

1. **Backup innegociable**: `C:\Temp\fonpesca_backup_pre_merge.dump` (pg_dump -Fc, 571 KB).
2. **Prueba de restauración real**: restaurado a `fonpesca_restore_test` y verificado con
   conteos IDÉNTICOS en las 8 tablas (4901/4198/3811/4221/238/1302/83/108). BD temporal eliminada.
3. **Merge por cédula**:
   - `beneficiarios`: INSERT 329 nuevos + UPDATE 3934 correctivos (NO toca `cedula`).
   - `financiamientos`: INSERT 542 nuevos + UPDATE 4122 correctivos de campos textuales
     (preserva montos/origen/programa/sub_tipo/tasas). Agrupa por contrato normalizado
     (ceros iniciales); contratos grupales = 1 financiamiento; literales = contrato NULL.
   - `cuotas`/`pagos_detallados`/`renov_parque_motor`/`actividades_conexas`: PRESERVADOS.
   - 440 filas ambiguas (múltiples créditos por persona-año sin clave) preservadas sin
     tocar para revisión manual; 2 duplicados grupales evitados.

### Verificación post-merge

| Tabla | Antes | Después | Δ |
|---|---|---|---|
| financiamientos | 4901 | **5443** | +542 |
| beneficiarios | 4221 | **4550** | +329 |
| cuotas | 4198 | 4198 | 0 (preservado) |
| pagos_detallados | 3811 | 3811 | 0 (preservado) |
| actividades_conexas | 238 | 238 | 0 (preservado) |
| renov_parque_motor | 1302 | 1302 | 0 (preservado) |

- **0** financiamientos con cédula sin match en beneficiarios (integridad referencial).
- **0** saldos negativos (`monto_total_usd < 0`); **0** cuotas/pagos huérfanos.
- Suite **106 passed**; build esbuild **133.0 KB EXIT 0**; `bundle.js` intacto.

### Robustez corregida (revisión EGM del commit 902b1c6)

1. **`logger` no definido** en `routes/reportes.py` → NameError enmascaraba errores del
   mail-merge. Añadido `import logging` + `logger = logging.getLogger(__name__)`.
2. **Tope de `financiamiento_ids`**: ahora 400 si `len(ids) > 5000` (antes sin límite → memoria).
3. **`int(limite)` no validado**: `"abc"` lanzaba ValueError → 500. Ahora try/except → default 500;
   `limite > 5000` → clamp a 5000 (antes bajaba a 500).
4. **`excepcion_ministerial` booleano**: `true`/`false` JSON se ignoraban. Ahora se
   normaliza con `str().lower()` y filtra `origen = 'ESPECIAL'` / `IS DISTINCT FROM`.
5. **`origen IS NULL` excluido** con `(origen='ESPECIAL')=false`: corregido a
   `origen IS DISTINCT FROM 'ESPECIAL'` en `reportes.py` y `financiamientos.py`.
6. **Recibo**: filename ahora usa el contrato del financiamiento (antes siempre "SIN") y
   registra `log_action('EXPORTAR_RECIBO', ...)` (consistencia de auditoría).

### Decisiones tomadas por cuenta propia (reportadas)

1. **No se truncó+recargó**: los Excel no cubren pagos (36%), actividades/renov (0%) ni
   columnas de financiamientos (origen/programa/tasas). Truncar habría perdido 64% del
   historial de pagos (249k→89k USD) y 2 tablas completas.
2. **Cédula como clave** (no contrato): 94% vs 77% de match; el contrato fue re-numerado.
3. **No se tocó `numero_contrato` en UPDATE**: es la clave de la numeración FASE 3;
   cambiarla colisionaba con el UNIQUE.
4. **Literales compartidos → `numero_contrato = NULL`**: DONACIÓN/ACTA/CERTIFICADO/CONV
   no son identificadores de contrato; insertarlos duplicaría el UNIQUE.
5. **Los 440 ambiguos quedan preservados** para revisión manual (no se insertan ni se
   corrigen a ciegas para no duplicar ni corromper).

**Not verified live**: runtime_loaded / real_project_behavior_proven — el servidor no corre;
los endpoints se validaron por test client y la consolidación por verificación SQL directa.

---

## FASE 12 â€” Comprobante digital de pago (plantilla oficial)

### Contexto

El usuario entregÃ³ la plantilla oficial `FORMATO COMPROBANTE DIGITAL.docx`
(15 placeholders `<<...>>`) y pidiÃ³: "cuando se registre un abono debe generar
un recibo de pago con este formato".

### ImplementaciÃ³n

1. **`services/recibo_service.py`** reescrito: genera el comprobante desde la
   plantilla (no desde cero). Reemplaza cada placeholder en su run (preserva el
   formato original); reemplaza la fecha dura de la plantilla por la fecha real
   de emisiÃ³n; inserta un **cÃ³digo QR** (librerÃ­a `qrcode`) con el enlace de
   verificaciÃ³n del recibo. Si la plantilla no existe, lanza `RuntimeError`
   claro (mejor fallar alto que emitir un formato incorrecto).
   - Nuevo parÃ¡metro `contexto` con: `total_abonado_usd`, `saldo_usd`,
     `telefono`, `serial_modelo`, `banco`, `concepto`, `enlace_qr`, `nro_recibo`.

2. **`routes/pagos.py`**:
   - Helper `_contexto_recibo()` calcula totales abonados, saldo (GREATEST 0),
     telÃ©fono del beneficiario (por cÃ©dula) y serial/modelo del motor
     (`financiamientos.serial_insumo` o `renov_parque_motor.modelo_motor`).
   - `GET /abonos/<id>/recibo` ahora sirve el comprobante con nombre
     `COMPROBANTE_<contrato>_<id>.docx`.
   - `POST /abonos` devuelve `recibo_id` y `recibo_url` para generar el
     comprobante automÃ¡ticamente al registrar.

3. **`services/payment_service.py`**: `_insert_pago` usa `RETURNING id` y
   devuelve `pago_id` (el Ãºltimo abono insertado) en la respuesta.

4. **`static/app/globals.js`**: al registrar un abono se descarga
   automÃ¡ticamente el comprobante (ancla `<a download>`).

5. **`FORMATO COMPROBANTE DIGITAL.docx`** (nuevo, 394 KB): plantilla oficial.

6. **`requirements.txt`**: aÃ±ade `qrcode==8.2`.

### Placeholders soportados (15)

`NÂ° RECIBO`, `BENEFICIARIO`, `CÃ‰DULA`, `NÂ° DE CONTRATO`,
`SERIAL/MODELO MOTOR`, `MONTO FINANCIADO`, `ABONO`, `ABONOS TOTAL EN USD`,
`SALDO`, `MÃ‰TODO DE PAGO`, `REFERENCIA ABONO`, `BANCO`, `TELÃ‰FONO`,
`CONCEPTO PAGO`, `ENLACE QR`.

### VerificaciÃ³n

| Chequeo | Resultado |
|---|---|
| Suite completa | **108 passed**, EXIT 0 |
| Build esbuild (temp) | **133.1 KB**, EXIT 0 (`bundle.js` intacto) |
| Comprobante real (abono id=2) | Sin placeholders; QR insertado (1 imagen); montos venezolanos |
| `GET /abonos/2/recibo` (servidor vivo) | 200; `COMPROBANTE_MF-APU-18-24-R_2.docx`; sin `<<`; 1 QR |
| `POST /abonos` | devuelve `recibo_id` + `recibo_url` (test de regresiÃ³n) |
| Datos | **sin mutaciones** (el test usa mock; abono huÃ©rfano limpiado) |

### Notas

- `pagos_detallados` no tiene columna `banco`; el placeholder `<<BANCO>>` se
  deja como `â€”` salvo que la ruta lo provea.
- `<<SERIAL/MODELO MOTOR>>` usa `serial_insumo` del financiamiento y, si falta,
  el `modelo_motor` de `renov_parque_motor`.
- El servidor local fue reiniciado para servir el nuevo cÃ³digo (Waitress).

**Not verified live**: runtime_loaded / real_project_behavior_proven â€” la
validaciÃ³n se hizo por test client, verificaciÃ³n directa del DOCX y prueba HTTP
contra el servidor en vivo. El clic real del usuario en "+ Abonar" queda por
confirmar manualmente.


---

## FASE 13 â€” Despliegue en Portainer (puerto 5010) + assets autocontenidos

### Contexto

El usuario despliega desde GitHub (`jdanielhy/Financiamiento`) a Portainer en el
puerto **5010**, y requiere que la base de datos cargue la informaciÃ³n
consolidada y que la app no dependa de CDN externos.

### Cambios

1. **`Dockerfile`** corregido: se elimina el stage de build de frontend (referenciaba
   `package.json`/`esbuild.config.js` inexistentes). El frontend se sirve como
   mÃ³dulos ES estÃ¡ticos. CMD â†’ `python run_prod.py`.
2. **`run_prod.py`** (nuevo): arranque Waitress leyendo `DATABASE_URL`/`SECRET_KEY`
   del entorno, puerto interno configurable (`PORT`, default 8000).
3. **`docker-compose.yml`**: app + postgres autocontenido, **`5010:8000`**, sin
   nginx. Postgres en **`postgres:18-alpine`** (misma versiÃ³n que la BD local).
4. **Seed automÃ¡tico**: `db/seed.sh` + `db/fonpesca_consolidado.dump` montados en
   `/docker-entrypoint-initdb.d/` â€” el postgres restaura la BD consolidada en el
   primer arranque (verificado: 5443 financiamientos, 4550 beneficiarios).
5. **Assets autocontenidos**: `chart.js`, `html2canvas`, `jspdf` vendorizados en
   `static/vendor/` (ya no se cargan de CDN). `templates/index.html` actualizado
   a `url_for('static', filename='vendor/...')`.
6. **`.env.example`** actualizado (SECRET_KEY, POSTGRES_*, puerto 5010).
7. **`.dockerignore`** creado (excluye scripts de depuraciÃ³n y artefactos).

### Plantillas necesarias para el funcionamiento (verificadas)

| Archivo | Uso |
|---|---|
| `FORMATO COMPROBANTE DIGITAL.docx` | Comprobante de pago (FASE 12) |
| `FORMATO FINIQUITO 2026.docx` | Finiquito / solvencia y mail-merge |
| `static/logo_fonpesca.png`, `static/logo.png` | Logo (login y app) |
| `static/app/*.js`, `static/app/pages/*.js` | Frontend (mÃ³dulos ES) |
| `static/vendor/*.js` | chart.js / html2canvas / jspdf (locales) |

### VerificaciÃ³n

- Suite completa: **108 passed**.
- Dump restaurado a BD temporal: conteos idÃ©nticos (5443/4550/4198/3811/1302/238/1).
- Vendor servido por HTTP: 200 en los 3 archivos (212/198/364 KB).
- YAML compose vÃ¡lido; `pg_restore` EXIT=0; `py_compile run_prod.py` OK.

**Not verified live**: runtime_loaded / real_project_behavior_proven â€” el stack
se despliega en Portainer por el usuario; validado localmente por restauraciÃ³n
real, test client y HTTP contra el servidor en vivo.

