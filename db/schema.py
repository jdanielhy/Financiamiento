import logging
from flask import current_app
from db.connection import get_db

def init_db():
    conn = get_db()
    # Execute each statement separately for PostgreSQL
    statements = [
        """CREATE TABLE IF NOT EXISTS beneficiarios (
            id SERIAL PRIMARY KEY,
            nombre TEXT NOT NULL, cedula TEXT UNIQUE, telefono TEXT,
            estado TEXT, municipio TEXT, parroquia TEXT, conppa TEXT,
            comunidad_pesquera TEXT, sexo TEXT, edad INTEGER,
            fecha_nacimiento TEXT, ciudad TEXT,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            modificado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS financiamientos (
            id SERIAL PRIMARY KEY,
            anio TEXT, fecha_contrato TEXT, tipo_contrato TEXT,
            numero_contrato TEXT UNIQUE, estado TEXT, municipio TEXT,
            parroquia TEXT, conppa TEXT, comunidad_pesquera TEXT,
            beneficiario_id INTEGER REFERENCES beneficiarios(id),
            nombre_beneficiario TEXT, cedula_beneficiario TEXT,
            origen TEXT, modalidad TEXT, tipo_financiamiento TEXT,
            sub_tipo_financiamiento TEXT, artes_de_pesca TEXT,
            programa TEXT, descripcion_insumo TEXT, cantidad_insumos REAL,
            tasa_bcv REAL, fecha_tasa_bcv TEXT, costo_insumos_usd REAL,
            gastos_adm_usd REAL, monto_capital_usd REAL,
            monto_intereses_usd REAL, monto_total_usd REAL,
            total_cuotas INTEGER, valor_cuota_usd REAL,
            serial_insumo TEXT, observaciones TEXT,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            modificado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS cuotas (
            id SERIAL PRIMARY KEY,
            financiamiento_id INTEGER REFERENCES financiamientos(id),
            numero_contrato TEXT, numero_cuota INTEGER,
            fecha_cuota TEXT, monto_cuota REAL, por_cobrar REAL,
            estado_cuota TEXT, fecha_pago TEXT,
            observaciones TEXT,
            modificado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS usuarios (
            id SERIAL PRIMARY KEY,
            username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
            nombre_completo TEXT, rol TEXT NOT NULL,
            activo INTEGER DEFAULT 1,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            ultimo_acceso TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS metas_recaudacion (
            id SERIAL PRIMARY KEY,
            anio TEXT,
            mes TEXT,
            estado TEXT,
            monto_meta REAL,
            UNIQUE(anio, mes, estado)
        )""",
        """CREATE TABLE IF NOT EXISTS pagos_detallados (
            id SERIAL PRIMARY KEY,
            cuota_id INTEGER NOT NULL REFERENCES cuotas(id),
            monto_bs_abonado REAL NOT NULL,
            monto_bs_pagado REAL,
            tasa_bcv_dia REAL NOT NULL,
            monto_usd_abonado REAL NOT NULL,
            fecha_pago TEXT NOT NULL,
            metodo_pago TEXT DEFAULT 'TRANSFERENCIA',
            numero_referencia TEXT,
            observaciones TEXT,
            registrado_por INTEGER REFERENCES usuarios(id),
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS logs (
            id SERIAL PRIMARY KEY,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            usuario_id INTEGER REFERENCES usuarios(id),
            usuario_nombre TEXT, accion TEXT NOT NULL,
            detalle TEXT, ip TEXT, modulo TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS data_quality_issues (
            id SERIAL PRIMARY KEY,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            tabla TEXT NOT NULL,
            columna TEXT NOT NULL,
            valor TEXT,
            tipo_issue TEXT NOT NULL,
            descripcion TEXT,
            referencia TEXT,
            resuelto BOOLEAN DEFAULT FALSE,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE INDEX IF NOT EXISTS idx_pagos_cuota       ON pagos_detallados(cuota_id)""",
        """CREATE INDEX IF NOT EXISTS idx_pagos_cuota_fecha ON pagos_detallados(cuota_id, fecha_pago)""",
        """CREATE INDEX IF NOT EXISTS idx_fin_estado        ON financiamientos(estado)""",
        """CREATE INDEX IF NOT EXISTS idx_fin_municipio     ON financiamientos(municipio)""",
        """CREATE INDEX IF NOT EXISTS idx_fin_conppa        ON financiamientos(conppa)""",
        """CREATE INDEX IF NOT EXISTS idx_fin_beneficiario  ON financiamientos(beneficiario_id)""",
        """CREATE INDEX IF NOT EXISTS idx_fin_cedula        ON financiamientos(cedula_beneficiario)""",
        """CREATE INDEX IF NOT EXISTS idx_fin_estado_mun    ON financiamientos(estado, municipio)""",
        """CREATE INDEX IF NOT EXISTS idx_pagos_user_fecha  ON pagos_detallados(registrado_por, fecha_pago)""",
        """CREATE INDEX IF NOT EXISTS idx_cuotas_fin_num    ON cuotas(financiamiento_id, numero_cuota)""",
        """CREATE INDEX IF NOT EXISTS idx_cuotas_estado_fin ON cuotas(estado_cuota, financiamiento_id)""",
        """CREATE INDEX IF NOT EXISTS idx_ben_nombre_cedula ON beneficiarios(nombre, cedula)""",
        """CREATE INDEX IF NOT EXISTS idx_logs_fecha_user   ON logs(fecha DESC, usuario_id)""",
        """CREATE TABLE IF NOT EXISTS financiamiento_integrantes (
            id SERIAL PRIMARY KEY,
            financiamiento_id INTEGER NOT NULL REFERENCES financiamientos(id) ON DELETE CASCADE,
            beneficiario_id INTEGER REFERENCES beneficiarios(id),
            nombre TEXT NOT NULL,
            cedula TEXT NOT NULL,
            telefono TEXT,
            sexo TEXT,
            monto_individual REAL,
            observaciones TEXT,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS solicitudes (
            id SERIAL PRIMARY KEY,
            anio TEXT,
            nombre_apellido TEXT NOT NULL,
            cedula_identidad TEXT NOT NULL,
            telefonos TEXT,
            estado TEXT,
            municipio TEXT,
            parroquia TEXT,
            comunidad_pesquera TEXT,
            conppa TEXT,
            otro TEXT,
            artes_de_pesca TEXT,
            reparacion_embarcacion INTEGER DEFAULT 0,
            embarcacion_nueva INTEGER DEFAULT 0,
            reparacion_motor INTEGER DEFAULT 0,
            motor_nuevo INTEGER DEFAULT 0,
            actividades_conexas INTEGER DEFAULT 0,
            programa_tejiendo_redes INTEGER DEFAULT 0,
            posee_financiamiento_otorgado INTEGER DEFAULT 0,
            otras_solicitudes TEXT,
            observaciones TEXT,
            acampada TEXT,
            estado_solicitud TEXT DEFAULT 'Pendiente',
            comentario_decision TEXT,
            creado_por INTEGER REFERENCES usuarios(id),
            decidido_por INTEGER REFERENCES usuarios(id),
            fecha_decision TEXT,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            modificado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE INDEX IF NOT EXISTS idx_solicitudes_cedula ON solicitudes(cedula_identidad)""",
        """CREATE INDEX IF NOT EXISTS idx_solicitudes_estado ON solicitudes(estado_solicitud)""",
        """CREATE INDEX IF NOT EXISTS idx_fi_financiamiento ON financiamiento_integrantes(financiamiento_id)""",
        """CREATE TABLE IF NOT EXISTS actividades_conexas (
            id SERIAL PRIMARY KEY,
            numero_contrato TEXT,
            anio TEXT, fecha_entrega TEXT,
            estado TEXT, conppa TEXT,
            beneficiario TEXT, cedula TEXT,
            monto_financiado_usd REAL, tasa_bcv_ini REAL, monto_equivalente_bs REAL,
            fecha_pago_ini TEXT, ref_bancaria_ini TEXT, tasa_bcv_ini2 REAL,
            monto_abonado_ini_bs REAL, equivalente_ini_usd REAL,
            fecha_1era_cuota TEXT, ref_1era_cuota TEXT, tasa_bcv_1era REAL,
            monto_abonado_1era_bs REAL, equivalente_1era_usd REAL,
            fecha_3ra_cuota TEXT, ref_3ra_cuota TEXT, tasa_bcv_3ra REAL,
            monto_abonado_3ra_bs REAL, equivalente_3ra_usd REAL,
            fecha_4ta_cuota TEXT, ref_4ta_cuota TEXT, tasa_bcv_4ta REAL,
            monto_abonado_4ta_bs REAL, equivalente_4ta_usd REAL,
            total_abonado_bs REAL, total_abonado_usd REAL,
            deuda_total_usd REAL, deuda_total_bs REAL, estatus TEXT,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS renov_parque_motor (
            id SERIAL PRIMARY KEY,
            numero_contrato TEXT,
            anio TEXT, fecha_entrega TEXT,
            estado TEXT, conppa TEXT,
            beneficiario TEXT, cedula TEXT,
            modelo_motor TEXT, costo_motor_usd REAL,
            monto_inicial_50_usd REAL,
            fecha_pago_50_1 TEXT, ref_50_1 TEXT, tasa_bcv_50_1 REAL,
            monto_pagado_50_1_bs REAL, monto_ref_50_1_usd REAL,
            fecha_pago_50_2 TEXT, ref_50_2 TEXT, tasa_bcv_50_2 REAL,
            monto_pagado_50_2_bs REAL, monto_ref_50_2_usd REAL,
            fecha_cuota_1 TEXT, ref_cuota_1 TEXT, tasa_bcv_cuota_1 REAL,
            monto_abonado_cuota_1_bs REAL, equivalente_cuota_1_usd REAL,
            fecha_cuota_1_50 TEXT, ref_cuota_1_50 TEXT, tasa_bcv_cuota_1_50 REAL,
            monto_abonado_cuota_1_50_bs REAL, equivalente_cuota_1_50_usd REAL,
            fecha_1era_cuota TEXT, ref_1era_cuota TEXT, tasa_bcv_1era REAL,
            monto_abonado_1era_bs REAL, monto_ref_1era_usd REAL,
            fecha_2da_cuota TEXT, ref_2da_cuota TEXT, tasa_bcv_2da REAL,
            monto_abonado_2da_bs REAL, monto_ref_2da_usd REAL,
            total_abonado_bs REAL, total_abonado_usd REAL,
            deuda_total_usd REAL, deuda_total_bs REAL, estatus TEXT,
            creado TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    ]
    for stmt in statements:
        try:
            conn.execute(stmt)
        except Exception as e:
            logging.warning(f"DDL ignored (may already exist): {e}")
            conn.rollback()
    conn.commit()

    for alter in [
        "ALTER TABLE financiamientos ADD COLUMN IF NOT EXISTS serial_insumo TEXT",
        "ALTER TABLE pagos_detallados ADD COLUMN IF NOT EXISTS numero_referencia TEXT",
        "ALTER TABLE pagos_detallados ADD COLUMN IF NOT EXISTS monto_bs_abonado REAL",
        "ALTER TABLE pagos_detallados ADD COLUMN IF NOT EXISTS monto_usd_abonado REAL",
    ]:
        try:
            conn.execute(alter)
        except Exception:
            conn.rollback()

    # Partial indexes for motores (WHERE clause)
    for idx in [
        "CREATE INDEX IF NOT EXISTS idx_fin_motor_subtipo ON financiamientos (sub_tipo_financiamiento) WHERE sub_tipo_financiamiento ILIKE '%MOTOR%'",
        "CREATE INDEX IF NOT EXISTS idx_fin_motor_artes ON financiamientos (artes_de_pesca) WHERE artes_de_pesca ILIKE '%MOTOR%'",
        "CREATE INDEX IF NOT EXISTS idx_fin_motor_descripcion ON financiamientos (descripcion_insumo) WHERE descripcion_insumo ILIKE '%MOTOR%'",
    ]:
        try:
            conn.execute(idx)
        except Exception:
            conn.rollback()
    conn.commit()
    _pagos_cols = [r[0] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'pagos_detallados'").fetchall()]
    current_app.config['PAGOS_BS_COL'] = 'monto_bs_abonado' if 'monto_bs_abonado' in _pagos_cols else 'monto_bs_pagado'
