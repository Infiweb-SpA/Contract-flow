# seed_test_users.py
# Elimina TODOS los usuarios existentes y crea un usuario de prueba por cada rol.
#
# Credenciales ESTATICAS: ver credentials.py (no modificar).
# Contraseña de cada cuenta: <rol en minusculas con guion bajo>@123
# (ej: superadmin@123, secretario@123).
import os
from app import create_app, db
from app.models.user import User, Department
from app.models.permission import Role
from credentials import DEV_USER_SPECS

app = create_app()

with app.app_context():
    # 1. Eliminar usuarios existentes (FKs con ondelete=SET NULL se ponen en NULL)
    deleted = User.query.delete()
    db.session.commit()
    print(f"-> {deleted} usuarios antiguos eliminados.")

    # 2. Asegurar departamentos (crear los base si faltan)
    depts_data = [
        ('DIDECO', 'Dirección de Desarrollo Comunitario', 'CC-1001'),
        ('SECPLA', 'Secretaría de Planificación', 'CC-1002'),
        ('DOM', 'Dirección de Obras Municipales', 'CC-1003'),
        ('AM', 'Administración Municipal', 'CC-1004'),
        ('FINANZAS', 'Departamento de Finanzas', 'CC-1005'),
    ]
    departments = {}
    for code, name, cc in depts_data:
        dept = Department.query.filter_by(code=code).first()
        if not dept:
            dept = Department(code=code, name=name, cost_center=cc)
            db.session.add(dept)
            db.session.commit()
        departments[code] = dept

    roles = [r.name for r in Role.query.order_by(Role.name).all()]
    if not roles:
        roles = list(DEV_USER_SPECS.keys())

    print("\n--- CREDENCIALES DE PRUEBA (ESTATICAS) ---")
    for idx, role in enumerate(roles, start=1):
        spec = DEV_USER_SPECS.get(role)
        if spec:
            email = spec['email']
            password = spec['password']
            rut = spec['rut']
            first_name = spec['first_name']
            last_name = spec['last_name']
            dept_code = spec['dept_code']
        else:
            # Rol personalizado (no base): credencial generada, solo para pruebas.
            email = f"{role.lower()}@muni.cl"
            password = f"{role.lower()}@123"
            rut = f"1000000{idx}-{idx}"
            first_name = role.replace('_', ' ').title()
            last_name = 'Prueba'
            dept_code = 'DIDECO'

        if dept_code not in departments:
            dept_code = 'DIDECO'

        user = User(
            rut=rut,
            first_name=first_name,
            last_name=last_name,
            email=email,
            role=role,
            department_id=departments[dept_code].id,
            is_active=1,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        print(f"{role:20s} | {email:32s} | {password}")

    print(f"\nOK: {len(roles)} usuarios de prueba creados.")
    print("Credenciales estaticas definidas en credentials.py (no modificar).")
