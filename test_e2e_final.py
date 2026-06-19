"""Final E2E verification for Reporte, Metas, Total Recaudado."""
import requests, json, sys

BASE = 'http://localhost:5000/fonpesca'
s = requests.Session()
r = s.post(BASE + '/api/login', json={'username': 'admin', 'password': 'admin123'},
           headers={'Origin': 'http://localhost:5000'})
assert r.status_code == 200 and r.json().get('ok'), 'Login failed'
print('LOGIN OK')

errors = []

# 1. Reporte Mensual
print('\n=== 1. REPORTE MENSUAL ===')
r = s.get(BASE + '/api/reporte/mensual?mes=06&anio=2026')
d = r.json()
assert r.status_code == 200, f'Status {r.status_code}'
assert d['total_usd'] == 597.35, f'Wrong total_usd: {d["total_usd"]}'
assert len(d['data']) >= 1, 'No data rows'
assert d['data'][0]['estado'] == 'AMAZONAS', f'Wrong estado: {d["data"][0]["estado"]}'
print(f'  total_usd={d["total_usd"]}, pagos={d["total_pagos"]}, rows={len(d["data"])}')
print(f'  Estado: {d["data"][0]["estado"]} = ${d["data"][0]["monto_recuperado_usd"]}')
print('  PASS')

# 2. Total Recaudado
print('\n=== 2. TOTAL RECAUDADO ===')
r = s.get(BASE + '/api/recuperacion/total?mes=06&anio=2026')
d = r.json()
assert r.status_code == 200, f'Status {r.status_code}'
assert 'por_estado' in d, f'Missing por_estado key: {list(d.keys())}'
assert len(d['por_estado']) >= 1, f'Empty por_estado: {d["por_estado"]}'
assert d['por_estado'][0]['estado'] == 'AMAZONAS', f'Wrong estado: {d["por_estado"][0]["estado"]}'
print(f'  total_usd={d["total_usd"]}, tasa={d["tasa_promedio"]}')
print(f'  por_estado: {len(d["por_estado"])} entries')
for pe in d['por_estado']:
    print(f'    {pe["estado"]}: ${pe["monto_usd"]}')
print('  PASS')

# 3. Metas POST/GET
print('\n=== 3. METAS ===')
metas = {'AMAZONAS': 1000, 'ZULIA': 5000, 'SUCRE': 2000}
r = s.post(BASE + '/api/metas', json={'mes': '06', 'anio': '2026', 'metas': metas},
           headers={'Origin': 'http://localhost:5000'})
assert r.status_code == 200, f'POST metas status {r.status_code}: {r.text}'
print(f'  POST: {r.json()}')
r = s.get(BASE + '/api/metas?mes=06&anio=2026')
d = r.json()
assert r.status_code == 200, f'GET metas status {r.status_code}'
assert 'AMAZONAS' in d, f'Missing AMAZONAS in metas: {d}'
assert d['AMAZONAS'] == 1000, f'Wrong AMAZONAS value: {d["AMAZONAS"]}'
assert d['ZULIA'] == 5000, f'Wrong ZULIA value: {d["ZULIA"]}'
print(f'  GET: {d}')
print('  PASS')

# 4. Export Financiamientos
print('\n=== 4. EXPORT FINANCIAMIENTOS ===')
r = s.get(BASE + '/api/exportar/financiamientos')
assert r.status_code == 200, f'Status {r.status_code}'
assert len(r.content) > 1000, f'Too small: {len(r.content)} bytes'
print(f'  Size: {len(r.content)} bytes, Type: {r.headers.get("Content-Type")}')
print('  PASS')

# 5. Export Recuperacion
print('\n=== 5. EXPORT RECUPERACION ===')
r = s.get(BASE + '/api/exportar/recuperacion?mes=06&anio=2026')
assert r.status_code == 200, f'Status {r.status_code}'
print(f'  Size: {len(r.content)} bytes, Type: {r.headers.get("Content-Type")}')
print('  PASS')

# 6. Reporte Excel
print('\n=== 6. REPORTE EXCEL ===')
r = s.get(BASE + '/api/exportar/excel?mes=06&anio=2026')
assert r.status_code == 200, f'Status {r.status_code}'
print(f'  Size: {len(r.content)} bytes, Type: {r.headers.get("Content-Type")}')
print('  PASS')

print('\n=== ALL 6 SECTIONS VERIFIED OK ===')
