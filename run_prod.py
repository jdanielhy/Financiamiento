"""Arranque de producción (Waitress) — usado por el contenedor Docker.

Lee DATABASE_URL/SECRET_KEY del entorno (obligatorio en Docker). El puerto
interno es configurable vía PORT (default 8000); el host lo expone
docker-compose en 5010.
"""
import os

from waitress import serve

from app_factory import create_app

app = create_app()
port = int(os.environ.get('PORT', '8000'))
print(f'=== FONPESCA sirviendo en http://0.0.0.0:{port} ===', flush=True)
serve(app, host='0.0.0.0', port=port, threads=4)
