"""numeric_money

Convierte las 59 columnas REAL/DOUBLE de la BD a numeric con precisión decimal:
- 45 columnas de DINERO  -> numeric(18,2)  (Bs/USD a 2 decimales, representación correcta)
- 13 columnas de TASA    -> numeric(18,6)  (tasa BCV: preserva precisión, no truncar el multiplicador)
- 1 columna de CANTIDAD  -> numeric(18,4)  (cantidad_insumos puede ser fraccionaria)

Motivo: REAL (float de precisión simple) acumula error de redondeo en sumas de
miles de pagos. numeric(18,2) es la corrección de fondo para dinero. Las tasas y
cantidades NO son dinero: se les da más escala para no alterar precisión guardada.

Revision ID: ea11508af62f
Revises: 4155d429c3f7
Create Date: 2026-11-06 00:41:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'ea11508af62f'
down_revision: Union[str, None] = '4155d429c3f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# ── 45 columnas de DINERO ──────────────────────────────────────────────
MONEY_COLS = [
    ("actividades_conexas", "deuda_total_bs"), ("actividades_conexas", "deuda_total_usd"),
    ("actividades_conexas", "equivalente_1era_usd"), ("actividades_conexas", "equivalente_3ra_usd"),
    ("actividades_conexas", "equivalente_4ta_usd"), ("actividades_conexas", "equivalente_ini_usd"),
    ("actividades_conexas", "monto_abonado_1era_bs"), ("actividades_conexas", "monto_abonado_3ra_bs"),
    ("actividades_conexas", "monto_abonado_4ta_bs"), ("actividades_conexas", "monto_abonado_ini_bs"),
    ("actividades_conexas", "monto_equivalente_bs"), ("actividades_conexas", "monto_financiado_usd"),
    ("actividades_conexas", "total_abonado_bs"), ("actividades_conexas", "total_abonado_usd"),
    ("cuotas", "monto_cuota"), ("cuotas", "por_cobrar"),
    ("financiamiento_integrantes", "monto_individual"),
    ("financiamientos", "costo_insumos_usd"), ("financiamientos", "gastos_adm_usd"),
    ("financiamientos", "monto_capital_usd"), ("financiamientos", "monto_intereses_usd"),
    ("financiamientos", "monto_total_usd"), ("financiamientos", "valor_cuota_usd"),
    ("metas_recaudacion", "monto_meta"),
    ("pagos_detallados", "monto_bs_abonado"), ("pagos_detallados", "monto_bs_pagado"),
    ("pagos_detallados", "monto_usd_abonado"),
    ("renov_parque_motor", "costo_motor_usd"), ("renov_parque_motor", "deuda_total_bs"),
    ("renov_parque_motor", "deuda_total_usd"), ("renov_parque_motor", "equivalente_cuota_1_50_usd"),
    ("renov_parque_motor", "equivalente_cuota_1_usd"), ("renov_parque_motor", "monto_abonado_1era_bs"),
    ("renov_parque_motor", "monto_abonado_2da_bs"), ("renov_parque_motor", "monto_abonado_cuota_1_50_bs"),
    ("renov_parque_motor", "monto_abonado_cuota_1_bs"), ("renov_parque_motor", "monto_inicial_50_usd"),
    ("renov_parque_motor", "monto_pagado_50_1_bs"), ("renov_parque_motor", "monto_pagado_50_2_bs"),
    ("renov_parque_motor", "monto_ref_1era_usd"), ("renov_parque_motor", "monto_ref_2da_usd"),
    ("renov_parque_motor", "monto_ref_50_1_usd"), ("renov_parque_motor", "monto_ref_50_2_usd"),
    ("renov_parque_motor", "total_abonado_bs"), ("renov_parque_motor", "total_abonado_usd"),
]

# ── 13 columnas de TASA ────────────────────────────────────────────────
TASA_COLS = [
    ("actividades_conexas", "tasa_bcv_1era"), ("actividades_conexas", "tasa_bcv_3ra"),
    ("actividades_conexas", "tasa_bcv_4ta"), ("actividades_conexas", "tasa_bcv_ini"),
    ("actividades_conexas", "tasa_bcv_ini2"),
    ("financiamientos", "tasa_bcv"),
    ("pagos_detallados", "tasa_bcv_dia"),
    ("renov_parque_motor", "tasa_bcv_1era"), ("renov_parque_motor", "tasa_bcv_2da"),
    ("renov_parque_motor", "tasa_bcv_50_1"), ("renov_parque_motor", "tasa_bcv_50_2"),
    ("renov_parque_motor", "tasa_bcv_cuota_1"), ("renov_parque_motor", "tasa_bcv_cuota_1_50"),
]

# ── 1 columna de CANTIDAD ──────────────────────────────────────────────
CANT_COLS = [
    ("financiamientos", "cantidad_insumos"),
]

# Columnas que originalmente eran double precision (el resto era real)
DOUBLE_COLS = {
    ("cuotas", "monto_cuota"),
    ("financiamientos", "monto_capital_usd"),
    ("financiamientos", "tasa_bcv"),
    ("pagos_detallados", "monto_bs_abonado"),
    ("pagos_detallados", "monto_bs_pagado"),
    ("pagos_detallados", "monto_usd_abonado"),
    ("pagos_detallados", "tasa_bcv_dia"),
}


def upgrade() -> None:
    """Convierte REAL/DOUBLE -> numeric con la escala adecuada por categoría.

    IMPORTANTE: se castea via double precision (col::double precision::numeric).
    El cast directo real::numeric de PostgreSQL produce solo 6 digitos
    significativos (config extra_float_digits), lo que pierde precision en
    valores con >6 cifras (p.ej. 1017775.125::real::numeric(18,2) = 1017780.00,
    un error de 4.90). Castear a float8 primero es exacto (float4->float8 es
    widening sin perdida) y float8->numeric conserva ~15 digitos.
    """
    for table, col in MONEY_COLS:
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE numeric(18,2) USING "{col}"::double precision::numeric(18,2)')
    for table, col in TASA_COLS:
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE numeric(18,6) USING "{col}"::double precision::numeric(18,6)')
    for table, col in CANT_COLS:
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE numeric(18,4) USING "{col}"::double precision::numeric(18,4)')


def downgrade() -> None:
    """Revierte numeric -> el tipo original (real o double precision)."""
    for table, col in MONEY_COLS + TASA_COLS + CANT_COLS:
        orig = 'double precision' if (table, col) in DOUBLE_COLS else 'real'
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE {orig}')
