"""align_schema_adopcion

Revision ID: 4155d429c3f7
Revises: 16965abba91e
Create Date: 2026-11-06 00:33:32.912049

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '4155d429c3f7'
down_revision: Union[str, None] = '16965abba91e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Adopta el esquema vivo como línea base de Alembic.

    El esquema real fue creado por db/schema.py (init_db, DDL crudo) al arrancar
    la app, NO por la migración inicial 16965abba91e (que es un stub vacío).
    Esta migración NO toca datos ni tablas: solo establece un punto conocido en
    la cadena de Alembic a partir del cual las migraciones futuras (numeric_money,
    dates_to_date, etc.) serán idempotentes y reversibles.

    Es la alineación SEGURA: la interpretación literal de "dejar el esquema como
    la migración inicial declara" sería destructiva (borrar tablas), porque la
    migración inicial no declara nada.
    """
    pass


def downgrade() -> None:
    """No borra el esquema: no fue creado por Alembic sino por db/schema.py."""
    pass