import logging
from datetime import datetime
from db.connection import get_db

logger = logging.getLogger(__name__)

def registrar_abono_service(cuota_id, monto_bs, tasa, user_id, d_params):
    """
    Registra un abono y distribuye el excedente si es necesario.
    Implementa transacciones (ACID) para evitar Race Conditions (Logic Lens).
    """
    monto_usd = round(monto_bs / tasa, 4)
    conn = get_db()
    
    bs_col = "monto_bs_abonado"
    ultimo_pago_id = None

    def _insert_pago(cid, bs, usd, tasa_val, params):
        nonlocal ultimo_pago_id
        cur = conn.execute(
            f'''INSERT INTO pagos_detallados
               (cuota_id, {bs_col}, tasa_bcv_dia, monto_usd_abonado,
                fecha_pago, metodo_pago, numero_referencia, observaciones, registrado_por)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
               RETURNING id''',
            (
                cid, bs, tasa_val, usd,
                params.get('fecha_pago', datetime.now().strftime('%Y-%m-%d')),
                params.get('metodo_pago', 'TRANSFERENCIA'),
                params.get('numero_referencia', ''),
                params.get('observaciones', ''),
                user_id
            )
        )
        row = cur.fetchone()
        ultimo_pago_id = row[0] if row else None

    def _actualizar_estado_cuota(cid, monto_cuota_val):
        nuevo_total = round(
            conn.execute(
                "SELECT COALESCE(SUM(monto_usd_abonado), 0) FROM pagos_detallados WHERE cuota_id=%s",
                (cid,)
            ).fetchone()[0], 4
        )
        if nuevo_total >= monto_cuota_val:
            nuevo_estado = 'Pagada'
        elif nuevo_total > 0:
            nuevo_estado = 'Abonada'
        else:
            nuevo_estado = 'Pendiente'
        conn.execute(
            "UPDATE cuotas SET estado_cuota=%s, modificado=CURRENT_TIMESTAMP WHERE id=%s",
            (nuevo_estado, cid)
        )

    try:
        # En Postgres no hace falta explicit BEGIN si usamos el wrapper normal, 
        # pero es bueno confiar en que rollback funciona.
        
        # Obtener cuota actual con FOR UPDATE (evita Race Condition real)
        cuota = conn.execute(
            """SELECT c.*, f.numero_contrato, f.nombre_beneficiario, f.id AS fin_id,
                      COALESCE(c.monto_cuota, 0) -
                      COALESCE((SELECT SUM(monto_usd_abonado)
                                FROM pagos_detallados WHERE cuota_id = c.id), 0) AS saldo_real
               FROM cuotas c
               JOIN financiamientos f ON f.id = c.financiamiento_id
               WHERE c.id = %s FOR UPDATE""",
            (cuota_id,)
        ).fetchone()

        if not cuota:
            return None, "Cuota no encontrada", 404

        saldo_real = round(float(cuota['saldo_real']), 4)
        monto_cuota_val = float(cuota['monto_cuota'] or 0)
        cuotas_abonadas = []

        if monto_usd <= saldo_real + 0.02:
            usd_aplicado = min(monto_usd, saldo_real)
            bs_aplicado  = round(usd_aplicado * tasa, 2)
            _insert_pago(cuota_id, bs_aplicado, usd_aplicado, tasa, d_params)
            _actualizar_estado_cuota(cuota_id, monto_cuota_val)
            cuotas_abonadas.append(f"#{cuota['numero_cuota']} Bs {bs_aplicado:,.2f}/${usd_aplicado:.4f}")
        else:
            restante_usd = monto_usd
            # FOR UPDATE en todas las cuotas subsiguientes del contrato
            cuotas_fin = conn.execute(
                """SELECT c.id, c.numero_cuota, c.monto_cuota,
                          COALESCE(c.monto_cuota, 0) -
                          COALESCE((SELECT SUM(monto_usd_abonado)
                                    FROM pagos_detallados WHERE cuota_id = c.id), 0) AS saldo_c
                   FROM cuotas c
                   WHERE c.financiamiento_id = %s
                     AND c.numero_cuota >= %s
                   ORDER BY c.numero_cuota FOR UPDATE""",
                (cuota['fin_id'], cuota['numero_cuota'])
            ).fetchall()

            saldo_total_disponible = sum(
                max(0.0, round(float(row['saldo_c']), 4)) for row in cuotas_fin
            )
            if monto_usd > saldo_total_disponible + 0.02:
                conn.rollback()
                return None, f"El monto supera el saldo total pendiente (${saldo_total_disponible:.2f} USD)", 400

            for row in cuotas_fin:
                if restante_usd <= 0.0001:
                    break
                saldo_c = max(0.0, round(float(row['saldo_c']), 4))
                if saldo_c <= 0:
                    continue
                usd_a_aplicar = round(min(restante_usd, saldo_c), 4)
                bs_a_aplicar  = round(usd_a_aplicar * tasa, 2)
                _insert_pago(row['id'], bs_a_aplicar, usd_a_aplicar, tasa, d_params)
                _actualizar_estado_cuota(row['id'], float(row['monto_cuota'] or 0))
                cuotas_abonadas.append(f"#{row['numero_cuota']} Bs {bs_a_aplicar:,.2f}/${usd_a_aplicar:.4f}")
                restante_usd = round(restante_usd - usd_a_aplicar, 4)

        conn.commit()
        return {
            'ok': True,
            'monto_usd': monto_usd,
            'cuotas_afectadas': len(cuotas_abonadas),
            'pago_id': ultimo_pago_id,
            'log_msg': f"Contrato {cuota['numero_contrato']} | {cuota['nombre_beneficiario']} | Total Bs {monto_bs:,.2f} / ${monto_usd:.4f} USD | Tasa: {tasa} | Cuotas: {', '.join(cuotas_abonadas)}"
        }, None, 200

    except Exception as e:
        conn.rollback()
        logger.error("registrar_abono_service: %s", e)
        return None, "Error al registrar abono", 500
