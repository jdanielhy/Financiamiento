import os
os.environ['DATABASE_URL'] = 'postgresql://postgres:admin123@localhost:5432/fonpesca'
os.environ['SECRET_KEY'] = 'dev-secret-key-fonpesca-2026'

from waitress import serve
from app_factory import create_app

app = create_app()
print('=== FONPESCA corriendo en http://localhost:5000/fonpesca ===')
print('Login: admin / admin123')
serve(app, host='0.0.0.0', port=5000, threads=4)
