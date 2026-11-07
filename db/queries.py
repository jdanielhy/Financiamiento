"""Query builders compartidos entre rutas."""


def calculate_deuda_total(cuotas):
    """
    Calcula deuda_total por financiamiento a partir de lista de cuotas.
    deuda_total = suma de max(0, monto_cuota - total_abonado) por financiamiento_id.

    IMPORTANTE: se suman los saldos positivos por cuota. Un sobrepago en una cuota
    (saldo negativo) NO debe compensar la deuda de otras cuotas; de lo contrario
    el Total Restante se muestra en $0,00 cuando aún hay cuotas pendientes.
    """
    from collections import defaultdict
    deuda = defaultdict(float)
    for c in cuotas:
        fid = c.get('financiamiento_id')
        if fid is not None:
            saldo_cuota = float(c.get('monto_cuota', 0) or 0) - float(c.get('total_abonado', 0) or 0)
            deuda[fid] += max(0.0, saldo_cuota)
    return {fid: round(d, 2) for fid, d in deuda.items()}


def build_rec_query(estado, municipio, conppa, q, mes_pago=None, anio_pago=None, motores=False, estado_cuota=None, fecha_desde=None, fecha_hasta=None, origen=None, programa=None, tipo_financ=None):
    """Construye la subconsulta de recuperación (cuotas + financiamientos + pagos)."""
    bs_col = 'monto_bs_abonado'
    filters, params = [], []
    if estado:
        filters.append("f.estado=%s")
        params.append(estado)
    if municipio:
        filters.append("f.municipio LIKE %s")
        params.append(f'%{municipio}%')
    if conppa:
        filters.append("f.conppa LIKE %s")
        params.append(f'%{conppa}%')
    if q:
        filters.append(
            "(f.nombre_beneficiario LIKE %s OR f.cedula_beneficiario LIKE %s "
            "OR c.numero_contrato LIKE %s)"
        )
        params += [f'%{q}%', f'%{q}%', f'%{q}%']
    if origen:
        filters.append("f.origen=%s")
        params.append(origen)
    if programa:
        filters.append("f.programa=%s")
        params.append(programa)
    if tipo_financ:
        filters.append("f.tipo_financiamiento=%s")
        params.append(tipo_financ)
    if fecha_desde and fecha_hasta:
        filters.append("c.id IN (SELECT cuota_id FROM pagos_detallados WHERE fecha_pago >= %s AND fecha_pago < (%s::date + 1)::text)")
        params += [fecha_desde, fecha_hasta]
    elif mes_pago:
        filters.append("c.id IN (SELECT cuota_id FROM pagos_detallados WHERE to_char(fecha_pago::timestamp, 'MM') = %s)")
        params.append(mes_pago)
    if anio_pago:
        if not (fecha_desde and fecha_hasta):
            filters.append("COALESCE(NULLIF(f.anio, ''), to_char(NULLIF(f.fecha_contrato, '')::timestamp, 'YYYY'), to_char(f.creado::timestamp, 'YYYY')) = %s")
            params.append(anio_pago)
    if motores:
        filters.append("f.artes_de_pesca = 'MOTOR'")
    where = ("WHERE " + " AND ".join(filters)) if filters else ""

    # Subquery base con agregaciones (sin window function deuda_total)
    inner = f"""
        SELECT c.id, c.numero_cuota, c.fecha_cuota, c.monto_cuota,
               c.numero_contrato, f.nombre_beneficiario, f.cedula_beneficiario,
               f.estado, f.municipio, f.conppa, f.modalidad, f.id AS financiamiento_id,
               COALESCE(SUM(p.monto_usd_abonado),0) AS total_abonado,
               COALESCE(SUM(p.{bs_col}),0) AS total_abonado_bs,
               GREATEST(0, COALESCE(c.monto_cuota,0) - COALESCE(SUM(p.monto_usd_abonado),0)) AS saldo,
               STRING_AGG(p.fecha_pago::text, ' | ' ORDER BY p.fecha_pago) AS fechas_pagos,
               STRING_AGG(p.monto_usd_abonado::text, ' | ' ORDER BY p.fecha_pago) AS montos_pagos,
               STRING_AGG(p.numero_referencia, ' | ' ORDER BY p.fecha_pago) AS referencias,
               STRING_AGG(p.tasa_bcv_dia::text, ' | ' ORDER BY p.fecha_pago) AS tasas_bcv,
               CASE
                   WHEN COALESCE(SUM(p.monto_usd_abonado),0) = 0 THEN 'Pendiente'
                   WHEN COALESCE(SUM(p.monto_usd_abonado),0) >= COALESCE(c.monto_cuota,0)
                        THEN 'Pagada'
                   ELSE 'Abonada'
               END AS ec
        FROM cuotas c
        JOIN financiamientos f ON c.financiamiento_id = f.id
        LEFT JOIN pagos_detallados p ON p.cuota_id = c.id
        {where}
        GROUP BY c.id, f.id
    """

    # Filtro por estado_cuota: para 'Pagada' usar CTE que filtra contratos totalmente pagados
    if estado_cuota == 'Pagada':
        params.append('Pagada')
        sql = f"""
            WITH base AS ({inner})
            SELECT id, numero_cuota, fecha_cuota, monto_cuota, numero_contrato,
                   nombre_beneficiario, cedula_beneficiario, estado, municipio,
                   conppa, modalidad, financiamiento_id, total_abonado, total_abonado_bs, saldo,
                   0 AS deuda_total,
                   fechas_pagos, montos_pagos, referencias, tasas_bcv,
                   ec AS estado_cuota
            FROM base
            WHERE ec = %s
              AND financiamiento_id NOT IN (
                  SELECT c2.financiamiento_id FROM cuotas c2
                  LEFT JOIN pagos_detallados p2 ON p2.cuota_id = c2.id
                  GROUP BY c2.financiamiento_id
                  HAVING COALESCE(SUM(p2.monto_usd_abonado),0) < COALESCE(MAX(c2.monto_cuota),0)
              )
            ORDER BY fecha_cuota
        """
        return sql, params
    elif estado_cuota in ('Pendiente', 'Abonada'):
        sql = f"""
            WITH base AS ({inner})
            SELECT id, numero_cuota, fecha_cuota, monto_cuota, numero_contrato,
                   nombre_beneficiario, cedula_beneficiario, estado, municipio,
                   conppa, modalidad, financiamiento_id, total_abonado, total_abonado_bs, saldo,
                   0 AS deuda_total,
                   fechas_pagos, montos_pagos, referencias, tasas_bcv,
                   ec AS estado_cuota
            FROM base
            WHERE ec = %s
            ORDER BY fecha_cuota
        """
        params.append(estado_cuota)
        return sql, params
    else:
        sql = f"""
            WITH base AS ({inner})
            SELECT id, numero_cuota, fecha_cuota, monto_cuota, numero_contrato,
                   nombre_beneficiario, cedula_beneficiario, estado, municipio,
                   conppa, modalidad, financiamiento_id, total_abonado, total_abonado_bs, saldo,
                   0 AS deuda_total,
                   fechas_pagos, montos_pagos, referencias, tasas_bcv,
                   ec AS estado_cuota
            FROM base
            ORDER BY fecha_cuota
        """
        return sql, params


def build_consolidado_query(estado='', fuente='', programa='', q=''):
    """UNION ALL de las 3 fuentes de recuperación en forma común (FASE 10).

    Fuentes:
      FINANCIAMIENTOS    → financiamientos + cuotas + pagos_detallados
      ACTIVIDADES CONEXAS → actividades_conexas
      RENOV PARQUE MOTOR → renov_parque_motor

    Forma común: fuente, numero_contrato, beneficiario, cedula, estado,
    conppa, anio, monto_financiado_usd, total_abonado_usd, deuda_total_usd,
    programa.

    Devuelve (sql, params). Filtros opcionales: estado, fuente, programa, q.
    """
    params = []
    filters = []
    if estado:
        filters.append("t.estado=%s")
        params.append(estado)
    if fuente in ('FINANCIAMIENTOS', 'ACTIVIDADES CONEXAS', 'RENOV PARQUE MOTOR'):
        filters.append("t.fuente=%s")
        params.append(fuente)
    if q:
        filters.append(
            "(t.beneficiario LIKE %s OR t.numero_contrato LIKE %s OR t.cedula LIKE %s)"
        )
        params += [f'%{q}%', f'%{q}%', f'%{q}%']
    if programa:
        filters.append("t.programa=%s")
        params.append(programa)
    where = ("WHERE " + " AND ".join(filters)) if filters else ""

    base = """
        SELECT 'FINANCIAMIENTOS' AS fuente,
               f.numero_contrato,
               COALESCE(NULLIF(TRIM(f.nombre_beneficiario), ''), 'SIN NOMBRE') AS beneficiario,
               f.cedula_beneficiario AS cedula,
               f.estado, f.conppa, f.anio,
               ROUND(COALESCE(f.monto_total_usd, 0), 2) AS monto_financiado_usd,
               ROUND(COALESCE(d.total_abonado, 0), 2) AS total_abonado_usd,
               ROUND(GREATEST(0, COALESCE(d.por_cobrar, 0)), 2) AS deuda_total_usd,
               COALESCE(NULLIF(TRIM(f.programa), ''), 'NO ESPECIFICADO') AS programa
        FROM financiamientos f
        LEFT JOIN (
            SELECT c.financiamiento_id,
                   SUM(COALESCE(sub.abonado, 0)) AS total_abonado,
                   SUM(GREATEST(0, COALESCE(c.monto_cuota, 0) - COALESCE(sub.abonado, 0))) AS por_cobrar
            FROM cuotas c
            LEFT JOIN (
                SELECT cuota_id, SUM(monto_usd_abonado) AS abonado
                FROM pagos_detallados GROUP BY cuota_id
            ) sub ON sub.cuota_id = c.id
            GROUP BY c.financiamiento_id
        ) d ON d.financiamiento_id = f.id

        UNION ALL

        SELECT 'ACTIVIDADES CONEXAS' AS fuente,
               numero_contrato,
               COALESCE(NULLIF(TRIM(beneficiario), ''), 'SIN NOMBRE') AS beneficiario,
               cedula, estado, conppa, anio,
               ROUND(COALESCE(monto_financiado_usd, 0), 2) AS monto_financiado_usd,
               ROUND(COALESCE(total_abonado_usd, 0), 2) AS total_abonado_usd,
               ROUND(GREATEST(0, COALESCE(deuda_total_usd, 0)), 2) AS deuda_total_usd,
               'NO APLICA' AS programa
        FROM actividades_conexas

        UNION ALL

        SELECT 'RENOV PARQUE MOTOR' AS fuente,
               numero_contrato,
               COALESCE(NULLIF(TRIM(beneficiario), ''), 'SIN NOMBRE') AS beneficiario,
               cedula, estado, conppa, anio,
               ROUND(COALESCE(costo_motor_usd, 0), 2) AS monto_financiado_usd,
               ROUND(COALESCE(total_abonado_usd, 0), 2) AS total_abonado_usd,
               ROUND(GREATEST(0, COALESCE(deuda_total_usd, 0)), 2) AS deuda_total_usd,
               'NO APLICA' AS programa
        FROM renov_parque_motor
    """

    sql = (
        f"SELECT * FROM ({base}) t {where} "
        "ORDER BY t.fuente, t.numero_contrato"
    )
    return sql, params
