"""data_quality_issues_table

Revision ID: 0aca5888fe19
Revises: ea11508af62f
Create Date: 2026-11-06 01:54:55.711935

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0aca5888fe19'
down_revision: Union[str, None] = 'ea11508af62f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crea la tabla data_quality_issues para registrar problemas de calidad de datos.

    Es aditiva y segura: no toca tablas existentes. La usa sanitize_dates.py (y
    futuros sanitizadores) para registrar valores anomalos (fechas no parseables,
    'S/I', nombres de mes en columnas de fecha, sentinelas, etc.) sin perderlos.
    """
    op.execute("""
        CREATE TABLE IF NOT EXISTS data_quality_issues (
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
        )
    """)


def downgrade() -> None:
    """Elimina la tabla data_quality_issues (aditiva, reversible)."""
    op.execute("DROP TABLE IF EXISTS data_quality_issues")