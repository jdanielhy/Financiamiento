import urllib.request, http.cookiejar, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

login_data = json.dumps({'username': 'admin', 'password': 'admin123'}).encode()
req = urllib.request.Request('http://localhost:5000/fonpesca/api/login', data=login_data, headers={'Content-Type': 'application/json', 'Origin': 'http://localhost:5000'})
r = opener.open(req)
print('Login OK')

endpoints = [
    ('/fonpesca/api/resumen', 'GET', None),
    ('/fonpesca/api/financiamientos', 'GET', None),
    ('/fonpesca/api/beneficiarios', 'GET', None),
    ('/fonpesca/api/solicitudes', 'GET', None),
    ('/fonpesca/api/anios', 'GET', None),
    ('/fonpesca/api/reportes/recuperacion', 'GET', None),
    ('/fonpesca/api/reportes/general', 'GET', None),
    ('/fonpesca/api/reportes/cuadro1', 'GET', None),
    ('/fonpesca/api/pagos', 'GET', None),
    ('/fonpesca/api/usuarios', 'GET', None),
    ('/fonpesca/api/logs', 'GET', None),
    ('/fonpesca/api/me', 'GET', None),
]

for path, method, data in endpoints:
    url = f'http://localhost:5000{path}'
    try:
        body = json.dumps(data).encode() if data else None
        req = urllib.request.Request(url, data=body, method=method, headers={
            'Origin': 'http://localhost:5000',
            'Content-Type': 'application/json'
        })
        r = opener.open(req)
        resp = json.loads(r.read().decode())
        if isinstance(resp, dict):
            keys = list(resp.keys())
            print(f'  OK  {path:<45} keys={keys}')
        elif isinstance(resp, list):
            print(f'  OK  {path:<45} list len={len(resp)}')
        else:
            print(f'  OK  {path:<45} type={type(resp).__name__}')
    except Exception as e:
        code = e.code if hasattr(e, 'code') else '?'
        body = ''
        if hasattr(e, 'read'):
            body = e.read().decode()[:200]
        print(f'  ERR {path:<45} {code} {body[:100]}')
