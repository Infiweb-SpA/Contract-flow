import re
from app import create_app
app = create_app()
c = app.test_client()
page = c.get('/auth/login').get_data(as_text=True)
m = re.search(r'csrf_token" type="hidden" value="([^"]+)"', page)
t = m.group(1)
r = c.post('/auth/login', data={'rut_or_email':'superadmin@muni.cl','password':'superadmin@123','csrf_token':t}, follow_redirects=False)
print('login status', r.status_code)
print('location', r.headers.get('Location'))
print('session', c.get_cookie('session'))
# try dashboard
r2 = c.get('/', follow_redirects=False)
print('dashboard status', r2.status_code, r2.headers.get('Location'))