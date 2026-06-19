"""End-to-end verification script for FONPESCA application."""
import urllib.request, json, http.cookiejar, sys, traceback, uuid

BASE = 'http://localhost:5000'
RESULTS = []

def log(status, test, detail=''):
    icon = '[OK]' if status == 'PASS' else '[FAIL]' if status == 'FAIL' else '[WARN]'
    RESULTS.append((status, test, detail))
    print(f'  {icon} {test}: {detail[:120]}')

def make_session():
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    return opener

def api(opener, method, path, data=None, headers=None):
    url = BASE + path
    h = {'Content-Type': 'application/json', 'Origin': 'http://localhost:5000'}
    if headers:
        h.update(headers)
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        r = opener.open(req)
        raw = r.read()
        ct = r.headers.get('Content-Type', '')
        if 'json' in ct or 'text' in ct:
            return r.status, raw.decode('utf-8', errors='replace')
        else:
            return r.status, f'binary:{len(raw)}bytes'
    except urllib.error.HTTPError as e:
        raw = e.read()
        ct = e.headers.get('Content-Type', '') if hasattr(e, 'headers') else ''
        if 'json' in ct or 'text' in ct:
            return e.code, raw.decode('utf-8', errors='replace')
        else:
            return e.code, f'binary:{len(raw)}bytes'
    except Exception as e:
        return 0, str(e)

# ============================================================
print('=' * 60)
print('FONPESCA E2E VERIFICATION')
print('=' * 60)

# 1. LOGIN
print('\n[1] LOGIN FLOW')
opener = make_session()
code, body = api(opener, 'POST', '/fonpesca/api/login', 
                 {'username': 'admin', 'password': 'admin123'})
if code == 200:
    d = json.loads(body)
    if d.get('ok') and d.get('rol') == 'administrador':
        log('PASS', 'Login admin', f'nombre={d["nombre"]}, rol={d["rol"]}')
    else:
        log('FAIL', 'Login admin', f'Response: {body[:200]}')
else:
    log('FAIL', 'Login admin', f'HTTP {code}: {body[:200]}')

# Bad credentials
code2, body2 = api(opener, 'POST', '/fonpesca/api/login',
                   {'username': 'admin', 'password': 'wrongpass'})
if code2 == 401 or (code2 == 200 and '"ok":false' in body2):
    log('PASS', 'Login bad creds rejected', f'HTTP {code2}')
else:
    log('FAIL', 'Login bad creds', f'HTTP {code2}: {body2[:200]}')

# 2. ME ENDPOINT
print('\n[2] /api/me')
code, body = api(opener, 'GET', '/fonpesca/api/me')
if code == 200:
    me = json.loads(body)
    permisos = me.get('permisos', [])
    has_users = 'usuarios' in permisos
    has_logs = 'logs' in permisos
    log('PASS', 'GET /api/me', f'rol={me.get("rol")}, permisos={len(permisos)}')
    log('PASS' if has_users else 'FAIL', 'Permiso usuarios', str(has_users))
    log('PASS' if has_logs else 'FAIL', 'Permiso logs', str(has_logs))
else:
    log('FAIL', 'GET /api/me', f'HTTP {code}: {body[:200]}')

# 3. HTML PAGE
print('\n[3] HTML PAGE STRUCTURE')
code, html = api(opener, 'GET', '/fonpesca/')
if code == 200:
    log('PASS', 'GET /fonpesca/', f'{len(html)} bytes')
    for nav_id in ['nav-usuarios', 'nav-logs', 'sep-admin']:
        found = f'id="{nav_id}"' in html
        log('PASS' if found else 'FAIL', f'HTML has {nav_id}', '')
    # Check script src
    has_main = '/static/app/main.js' in html
    log('PASS' if has_main else 'FAIL', 'Script src main.js', '')
else:
    log('FAIL', 'GET /fonpesca/', f'HTTP {code}')

# 4. JS MODULES LOAD
print('\n[4] JS MODULES')
for mod in ['main.js', 'globals.js', 'api.js', 'utils.js', 'ui.js', 
            'state.js', 'geo.js', 'autocomplete.js', 'chart.js', 'modals.js']:
    code, _ = api(opener, 'GET', f'/static/app/{mod}')
    log('PASS' if code == 200 else 'FAIL', f'/{mod}', f'HTTP {code}')

# 5. PAGE MODULES
for mod in ['financiamientos.js', 'recuperacion.js', 'motores.js', 
            'beneficiarios.js', 'solicitudes.js', 'usuarios.js', 
            'logs.js', 'dashboard.js', 'resumen.js']:
    code, _ = api(opener, 'GET', f'/static/app/pages/{mod}')
    log('PASS' if code == 200 else 'FAIL', f'pages/{mod}', f'HTTP {code}')

# 6. DASHBOARD DATA
print('\n[5] DASHBOARD DATA')
code, body = api(opener, 'GET', '/fonpesca/api/resumen')
if code == 200:
    d = json.loads(body)
    estados = d.get('estados', [])
    log('PASS', 'GET /resumen', f'{len(estados)} estados')
    # Check 24 states
    if len(estados) >= 22:
        log('PASS', 'Estados >= 22', f'{len(estados)} estados')
    else:
        log('FAIL', 'Estados >= 22', f'Solo {len(estados)} estados')
    # Check LARA exists with 0
    lara = [e for e in estados if e.get('estado') == 'LARA']
    if lara:
        log('PASS', 'LARA in entidades', f'monto_total={lara[0].get("monto_total")}')
    else:
        log('FAIL', 'LARA in entidades', 'NOT FOUND')
else:
    log('FAIL', 'GET /resumen', f'HTTP {code}: {body[:200]}')

# 7. ANIOS
code, body = api(opener, 'GET', '/fonpesca/api/anios')
if code == 200:
    anios = json.loads(body)
    log('PASS', 'GET /anios', f'{len(anios)} years: {anios[:5]}')
else:
    log('FAIL', 'GET /anios', f'HTTP {code}')

# 8. FINANCIAMIENTOS
print('\n[6] FINANCIAMIENTOS CRUD')
code, body = api(opener, 'GET', '/fonpesca/api/financiamientos?per_page=5')
if code == 200:
    d = json.loads(body)
    rows = d.get('rows', d.get('data', []))
    log('PASS', 'GET /financiamientos', f'{len(rows)} rows, total={d.get("total","?")}')
    if rows:
        f0 = rows[0]
        log('PASS', 'Financiamiento fields', 
            f'id={f0.get("id")}, nombre={f0.get("nombre","?")[:30]}, '
            f'estado={f0.get("estado","?")}')
else:
    log('FAIL', 'GET /financiamientos', f'HTTP {code}: {body[:200]}')

# Create a new financiamiento (fields per routes/financiamientos.py required list)
new_fin = {
    'numero_contrato': f'TEST-{uuid.uuid4().hex[:8].upper()}',
    'cedula_beneficiario': '12345678',
    'nombre_beneficiario': 'TEST E2E VERIFICATION',
    'modalidad': 'REEMBOLSABLE',
    'monto_total_usd': 1000.00,
    'total_cuotas': 12,
    'estado': 'ZULIA',
    'municipio': 'SAN FRANCISCO',
    'fecha_contrato': '2026-06-18',
    'tipo_financiamiento': 'PRUEBA E2E',
    'integrantes': []
}
code, body = api(opener, 'POST', '/fonpesca/api/financiamientos', new_fin)
if code == 200:
    d = json.loads(body)
    if d.get('ok') or d.get('id'):
        fin_id = d.get('id', d.get('financiamiento_id'))
        log('PASS', 'POST /financiamientos', f'id={fin_id}')
    else:
        log('FAIL', 'POST /financiamientos', f'{body[:200]}')
        fin_id = None
else:
    log('FAIL', 'POST /financiamientos', f'HTTP {code}: {body[:200]}')
    fin_id = None

# Read back the created financiamiento
if fin_id:
    code, body = api(opener, 'GET', f'/fonpesca/api/financiamientos/{fin_id}')
    if code == 200:
        log('PASS', f'GET /financiamientos/{fin_id}', 'Found')
    else:
        log('FAIL', f'GET /financiamientos/{fin_id}', f'HTTP {code}')

# Delete test financiamiento
if fin_id:
    code, body = api(opener, 'DELETE', f'/fonpesca/api/financiamientos/{fin_id}')
    if code == 200:
        log('PASS', f'DELETE /financiamientos/{fin_id}', 'Deleted')
    else:
        log('FAIL', f'DELETE /financiamientos/{fin_id}', f'HTTP {code}: {body[:200]}')

# 9. BENEFICIARIOS
print('\n[7] BENEFICIARIOS CRUD')
code, body = api(opener, 'GET', '/fonpesca/api/beneficiarios?per_page=5')
if code == 200:
    d = json.loads(body)
    rows = d.get('rows', d.get('data', []))
    log('PASS', 'GET /beneficiarios', f'{len(rows)} rows')
else:
    log('FAIL', 'GET /beneficiarios', f'HTTP {code}: {body[:200]}')

# Create beneficiario
new_ben = {
    'nombre': 'TEST BEN E2E',
    'cedula': '99999999',
    'telefono': '0412-9999999',
    'municipio': 'SAN FRANCISCO',
    'entidad': 'ZULIA',
    'sexo': 'M',
    'fecha_nacimiento': '1990-01-01'
}
code, body = api(opener, 'POST', '/fonpesca/api/beneficiarios', new_ben)
if code == 200:
    d = json.loads(body)
    if d.get('ok') or d.get('id'):
        ben_id = d.get('id')
        log('PASS', 'POST /beneficiarios', f'id={ben_id}')
    else:
        log('FAIL', 'POST /beneficiarios', f'{body[:200]}')
        ben_id = None
else:
    log('FAIL', 'POST /beneficiarios', f'HTTP {code}: {body[:200]}')
    ben_id = None

if ben_id:
    code, body = api(opener, 'DELETE', f'/fonpesca/api/beneficiarios/{ben_id}')
    log('PASS' if code == 200 else 'FAIL', f'DELETE beneficiario {ben_id}', f'HTTP {code}')

# 10. USUARIOS
print('\n[8] USUARIOS CRUD')
code, body = api(opener, 'GET', '/fonpesca/api/usuarios')
if code == 200:
    d = json.loads(body)
    users = d if isinstance(d, list) else d.get('data', d.get('rows', []))
    log('PASS', 'GET /usuarios', f'{len(users)} users')
else:
    log('FAIL', 'GET /usuarios', f'HTTP {code}: {body[:200]}')

# Create test user
new_usr = {
    'username': f'test_{uuid.uuid4().hex[:6]}',
    'password': 'test123',
    'nombre': 'Test E2E User',
    'rol': 'consulta'
}
code, body = api(opener, 'POST', '/fonpesca/api/usuarios', new_usr)
if code == 200:
    d = json.loads(body)
    usr_id = d.get('id')
    log('PASS', 'POST /usuarios', f'id={usr_id}')
else:
    log('FAIL', 'POST /usuarios', f'HTTP {code}: {body[:200]}')
    usr_id = None

if usr_id:
    code, body = api(opener, 'DELETE', f'/fonpesca/api/usuarios/{usr_id}')
    log('PASS' if code == 200 else 'FAIL', f'DELETE usuario {usr_id}', f'HTTP {code}')

# 11. SOLICITUDES
print('\n[9] SOLICITUDES')
code, body = api(opener, 'GET', '/fonpesca/api/solicitudes?per_page=5')
if code == 200:
    d = json.loads(body)
    sols = d.get('rows', d.get('data', []))
    log('PASS', 'GET /solicitudes', f'{len(sols)} solicitudes')
else:
    log('FAIL', 'GET /solicitudes', f'HTTP {code}: {body[:200]}')

# Create solicitud (fields per routes/solicitudes.py required list)
new_sol = {
    'nombre_apellido': 'TEST SOL E2E',
    'cedula_identidad': '88888888',
    'telefono': '0412-8888888',
    'municipio': 'SAN FRANCISCO',
    'entidad': 'ZULIA',
    'monto_solicitado': 500.00,
    'plazo_meses': 6,
    'descripcion': 'Prueba E2E'
}
code, body = api(opener, 'POST', '/fonpesca/api/solicitudes', new_sol)
if code == 200:
    d = json.loads(body)
    sol_id = d.get('id')
    log('PASS', 'POST /solicitudes', f'id={sol_id}')
else:
    log('FAIL', 'POST /solicitudes', f'HTTP {code}: {body[:200]}')
    sol_id = None

# Delete test solicitud
if sol_id:
    code, body = api(opener, 'DELETE', f'/fonpesca/api/solicitudes/{sol_id}')
    log('PASS' if code == 200 else 'FAIL', f'DELETE solicitud {sol_id}', f'HTTP {code}')

# 12. RECUPERACION / PAGOS
print('\n[10] RECUPERACION / PAGOS')
code, body = api(opener, 'GET', '/fonpesca/api/cuotas/pendientes')
if code == 200:
    d = json.loads(body)
    cuotas = d if isinstance(d, list) else d.get('data', d.get('rows', []))
    log('PASS', 'GET /cuotas/pendientes', f'{len(cuotas)} cuotas pendientes')
    if cuotas:
        c0 = cuotas[0]
        log('PASS', 'Cuota fields', f'id={c0.get("cuota_id","?")}, '
            f'monto={c0.get("monto_cuota","?")}, estado={c0.get("estado","?")}')
else:
    log('FAIL', 'GET /cuotas/pendientes', f'HTTP {code}: {body[:200]}')

# Get a cuota for recuperacion detail (endpoint expects cuota_id, not financiamiento_id)
code, body = api(opener, 'GET', '/fonpesca/api/cuotas/pendientes')
if code == 200:
    d = json.loads(body)
    cuotas = d if isinstance(d, list) else d.get('data', d.get('rows', []))
    if cuotas:
        cuota_id = cuotas[0].get('cuota_id', cuotas[0].get('id'))
        fin_id_test = cuotas[0].get('financiamiento_id')
        # Try recuperacion detail (cuota_id)
        code2, body2 = api(opener, 'GET', f'/fonpesca/api/recuperacion/detalle-contrato/{cuota_id}')
        log('PASS' if code2 == 200 else 'FAIL', 
            f'GET /recuperacion/detalle-contrato/{cuota_id}', f'HTTP {code2}')
        # Try financiamientos detail (financiamiento_id)
        if fin_id_test:
            code3, body3 = api(opener, 'GET', f'/fonpesca/api/financiamientos/{fin_id_test}')
            log('PASS' if code3 == 200 else 'FAIL',
                f'GET /financiamientos/{fin_id_test}', f'HTTP {code3}')

# 13. REPORTES (reportes_bp is registered at /fonpesca/api, so routes are /resumen, /metas, /exportar/*)
print('\n[11] REPORTES')
code, body = api(opener, 'GET', '/fonpesca/api/resumen')
if code == 200:
    log('PASS', 'GET /resumen (reportes)', f'{len(body)} bytes')
else:
    log('FAIL', 'GET /resumen (reportes)', f'HTTP {code}: {body[:200]}')

code, body = api(opener, 'GET', '/fonpesca/api/metas?mes=1&anio=2024')
if code == 200:
    log('PASS', 'GET /metas', f'{len(body)} bytes')
else:
    log('FAIL', 'GET /metas', f'HTTP {code}: {body[:200]}')

code, body = api(opener, 'GET', '/fonpesca/api/exportar/excel')
if code == 200 or code == 204:
    log('PASS', 'GET /exportar/excel', f'HTTP {code}, {len(body)} bytes')
else:
    log('FAIL', 'GET /exportar/excel', f'HTTP {code}: {body[:200]}')

# 14. AUTO COMPLETE DATA
print('\n[12] AUTOCOMPLETE')
code, body = api(opener, 'GET', '/fonpesca/api/beneficiarios?per_page=1&q=test')
if code == 200:
    log('PASS', 'GET /beneficiarios?q=test', 'Search OK')
else:
    log('FAIL', 'GET /beneficiarios?q=test', f'HTTP {code}')

# 15. SPA ROUTES
print('\n[13] SPA ROUTES')
for path in ['/fonpesca/', '/fonpesca/financiamientos', '/fonpesca/recuperacion',
             '/fonpesca/motores', '/fonpesca/beneficiarios', '/fonpesca/solicitudes',
             '/fonpesca/usuarios', '/fonpesca/logs', '/fonpesca/resumen']:
    code, _ = api(opener, 'GET', path)
    log('PASS' if code == 200 else 'FAIL', f'SPA {path}', f'HTTP {code}')

# 16. LOGS
print('\n[14] LOGS')
code, body = api(opener, 'GET', '/fonpesca/api/logs?per_page=5')
if code == 200:
    d = json.loads(body)
    logs = d.get('data', d.get('rows', [])) if isinstance(d, dict) else d
    log('PASS', 'GET /logs', f'{len(logs)} entries')
else:
    log('FAIL', 'GET /logs', f'HTTP {code}: {body[:200]}')

# 17. HEALTH
code, body = api(opener, 'GET', '/fonpesca/health')
if code == 200:
    d = json.loads(body)
    log('PASS', 'GET /health', f'status={d.get("status","?")}')
else:
    log('FAIL', 'GET /health', f'HTTP {code}')

# ============================================================
print('\n' + '=' * 60)
print('RESULTS SUMMARY')
print('=' * 60)
passed = sum(1 for s, _, _ in RESULTS if s == 'PASS')
failed = sum(1 for s, _, _ in RESULTS if s == 'FAIL')
warned = sum(1 for s, _, _ in RESULTS if s == 'WARN')
print(f'  PASS: {passed}')
print(f'  FAIL: {failed}')
print(f'  WARN: {warned}')
print(f'  Total:   {len(RESULTS)}')

if failed > 0:
    print(f'\nFailed tests:')
    for s, t, d in RESULTS:
        if s == 'FAIL':
            print(f'  [FAIL] {t}: {d[:100]}')

sys.exit(0 if failed == 0 else 1)
