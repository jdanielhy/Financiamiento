import urllib.request, json, http.cookiejar, re

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# Login
req = urllib.request.Request('http://localhost:5000/fonpesca/api/login',
    data=json.dumps({'username':'admin','password':'admin123'}).encode(),
    headers={'Content-Type':'application/json','Origin':'http://localhost:5000'})
opener.open(req)

# Fetch main page
r = opener.open('http://localhost:5000/fonpesca/')
html = r.read().decode()

# Check nav items
for nav_id in ['nav-usuarios', 'nav-logs', 'sep-admin']:
    pattern = r'id="' + nav_id + r'"[^>]*style="([^"]+)"'
    m = re.search(pattern, html)
    if m:
        print(f'{nav_id} style: {m.group(1)}')
    else:
        # check without style attribute
        if f'id="{nav_id}"' in html:
            print(f'{nav_id}: found but no style attribute')
        else:
            print(f'{nav_id}: NOT FOUND in HTML')

# Check script src
m4 = re.search(r'src="([^"]*main\.js[^"]*)"', html)
print(f'Script src: {m4.group(1)}' if m4 else 'Script: NOT FOUND')

# Check globals import in main.js
with open('static/app/main.js', 'r', encoding='utf-8') as f:
    content = f.read()
if "from './globals.js'" in content:
    print('globals.js import: OK')
else:
    print('globals.js import: MISSING')

# Check init() structure
if 'BLOCK 1: Authentication' in content and 'BLOCK 2: UI setup' in content:
    print('init() restructured: OK')
else:
    print('init() restructured: NOT APPLIED')
