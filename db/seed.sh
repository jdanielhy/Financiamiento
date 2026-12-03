#!/bin/sh
# Seed automático de FONPESCA — se ejecuta SOLO en el primer arranque del
# contenedor postgres (data dir vacío). Restaura la base consolidada
# (post-FASE 11) con todos los financiamientos/beneficiarios/pagos.
set -e

echo ">>> FONPESCA: restaurando datos consolidados en $POSTGRES_DB ..."
pg_restore --no-owner --no-privileges \
  -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  /docker-entrypoint-initdb.d/fonpesca_consolidado.dump
echo ">>> FONPESCA: datos restaurados correctamente."
