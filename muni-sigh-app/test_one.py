import re
from app import create_app
app = create_app()
app.config['DEBUG'] = True
app.config['TESTING'] = True
c = app.test_client()
page = c.get('/auth/login').get_data(as_text=True)
m = re.search(r'csrf_token" type="hidden" value="([^"]+)"', page)
t = m.group(1)
c.post('/auth/login', data={'rut_or_email':'alcalde@muni.cl','password':'alcalde@123','csrf_token':t}, follow_redirects=True)
r = c.get('/expediente/requerimientos', follow_redirects=False)
print('status', r.status_code)
print(r.get_data(as_text=True)[:1000])