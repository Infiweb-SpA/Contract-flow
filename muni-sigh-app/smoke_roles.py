import re
from app import create_app
from app.models.permission import Role
from app.models.user import User
from credentials import DEV_USER_SPECS

app = create_app()

def csrf_token(resp_text):
    m = re.search(r'csrf_token" type="hidden" value="([^"]+)"', resp_text)
    return m.group(1) if m else ''

def login(email, password):
    page = c.get('/auth/login').get_data(as_text=True)
    t = csrf_token(page)
    r = c.post('/auth/login', data={'rut_or_email': email, 'password': password, 'csrf_token': t}, follow_redirects=True)
    return r.status_code == 200

routes = [
    ('/', 'Dashboard'),
    ('/contracts/create', 'Crear contrato'),
    ('/admin/users', 'Admin usuarios'),
    ('/providers/antecedentes', 'Antecedentes'),
    ('/expediente/requerimientos', 'Requerimientos'),
    ('/expediente/cdp', 'CDP'),
    ('/decrees', 'Decretos'),
]

with app.app_context():
    roles = [r.name for r in Role.query.order_by(Role.name).all()]

c = app.test_client()
for role in roles:
    with app.app_context():
        user = User.query.filter_by(role=role).first()
    if not user:
        print(f'{role}: sin usuario de prueba')
        continue
    spec = DEV_USER_SPECS.get(role, {})
    password = spec.get('password', f'{role.lower()}@123')
    ok = login(user.email, password)
    print(f'\n=== {role} ({user.email}) login={ok} ===')
    for path, label in routes:
        r = c.get(path, follow_redirects=False)
        print(f'  {label:20s} {path:32s} -> {r.status_code}')
    c.get('/auth/logout')