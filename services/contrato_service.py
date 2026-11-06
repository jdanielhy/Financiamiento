"""contrato_service.py — Generacion de numero_contrato correlativo por estado.

FASE 3: el numero de contrato se genera automaticamente en el backend con
formato MF-{ESTADO}-{SEQ}-{YY}-{R|NR}, donde SEQ es el correlativo siguiente
para el par (codigo de estado, anio, sufijo). Se usa un advisory lock a nivel
de transaccion para evitar duplicados bajo concurrencia.

Uso tipico:
    from services.contrato_service import generar_siguiente_codigo
    codigo = generar_siguiente_codigo(estado='LA GUAIRA', anio='2026', modalidad='REEMBOLSABLE')
"""
import logging

from utils.nomenclatura import (
    code_state,
    suffix_for_modalidad,
    yy_from_anio,
    es_canonico,
    build_contrato,
)

logger = logging.getLogger(__name__)


def _lock_key(codigo, yy, sufijo):
    """Clave determinista del advisory lock (bigint via hashtextextended)."""
    return f"MF:{codigo}:{yy}:{sufijo}"


def _max_seq_por_clave(conn, codigo, yy, sufijo):
    """Retorna el maximo SEQ existente para (codigo, yy, sufijo) en financiamientos.

    Solo considera filas cuya 3a parte sea puramente numerica; asi un registro
    con secuencia no numerica (dato sucio) no rompe el CAST.
    """
    row = conn.execute(
        """
        SELECT COALESCE(MAX(split_part("numero_contrato",'-',3)::INTEGER), 0) AS max_seq
        FROM financiamientos
        WHERE "numero_contrato" IS NOT NULL
          AND split_part("numero_contrato",'-',1) = 'MF'
          AND split_part("numero_contrato",'-',2) = %s
          AND split_part("numero_contrato",'-',4) = %s
          AND split_part("numero_contrato",'-',5) = %s
          AND split_part("numero_contrato",'-',3) ~ '^[0-9]+$'
        """,
        (codigo, yy, sufijo),
    ).fetchone()
    return int(row["max_seq"]) if row else 0


def generar_siguiente_codigo(estado, anio, modalidad, conn=None):
    """Genera el siguiente numero_contrato canonico por estado.

    Retorna (codigo_str, None) en exito, o (None, mensaje_error) si el estado,
    anio o modalidad no permiten construir un codigo canonico.
    """
    codigo = code_state(estado)
    if not codigo:
        return None, f"Estado desconocido: {estado}"
    yy = yy_from_anio(anio)
    if not yy:
        return None, f"Anio invalido: {anio}"
    sufijo = suffix_for_modalidad(modalidad)
    if not sufijo:
        return None, f"Modalidad no genera sufijo R/NR: {modalidad}"

    # Si nos pasan una conexion externa (transaccion ya iniciada), usarla;
    # si no, abrir una conexion propia y commitear el lock al final.
    # En ambos casos trabajamos con la API de ConnWrapper (.execute/.cursor/.commit).
    propia = conn is None
    wrapper = None
    if propia:
        from db.connection import get_db_connection, put_db_connection, ConnWrapper
        raw = get_db_connection()
        wrapper = ConnWrapper(raw)
        conn = wrapper

    try:
        # Advisory lock a nivel de transaccion: serializa por (codigo, yy, sufijo).
        # Esto evita que dos requests simultaneos generen el mismo SEQ.
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (_lock_key(codigo, yy, sufijo),),
        )
        seq = _max_seq_por_clave(conn, codigo, yy, sufijo) + 1
        nuevo = build_contrato(codigo, seq, yy, sufijo)
        if propia:
            conn.commit()
        return nuevo, None
    except Exception as e:
        if propia:
            conn.rollback()
        logger.error("generar_siguiente_codigo: %s", e)
        return None, "Error al generar correlativo"
    finally:
        if propia:
            put_db_connection(wrapper.conn)


def validar_o_generar(numero_contrato, estado, anio, modalidad, conn=None):
    """Valida un numero_contrato dado o genera uno si viene vacio.

    Retorna (codigo_final, error, generado).
      - Si numero_contrato es None/'' -> genera correlativo.
      - Si ya viene con valor -> lo valida (formato canonico) y lo retorna.
    """
    if not numero_contrato:
        nuevo, err = generar_siguiente_codigo(estado, anio, modalidad, conn=conn)
        if err:
            return None, err, False
        return nuevo, None, True

    cod = str(numero_contrato).strip()
    if not es_canonico(cod) and not cod.upper().startswith(("MF-", "CF-", "C-", "DF-")):
        return None, "Numero de contrato con formato invalido", False
    return cod, None, False
