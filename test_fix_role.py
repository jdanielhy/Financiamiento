import psycopg2
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

conn = psycopg2.connect(host='localhost', port=5432, dbname='fonpesca', user='postgres', password='admin123')
cur = conn.cursor()

# Fix admin role
cur.execute("UPDATE usuarios SET rol='administrador' WHERE username='admin'")
conn.commit()
print('Rol actualizado a administrador')

cur.execute('SELECT id, username, rol, activo FROM usuarios')
print('Usuarios:', cur.fetchall())

conn.close()
