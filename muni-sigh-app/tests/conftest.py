# -*- coding: utf-8 -*-
"""Fixtures base para la suite pytest de Contract Flow.

Cada test usa una app de prueba con SQLite en memoria, CSRF activo por defecto,
tablas creadas con ``db.create_all()`` y la matriz RBAC sembrada desde los
mismos valores que ``migrate_rbac_fields.py``. Al terminar se limpia la BD.

Uso:
    python -m pytest -q
"""
import itertools
import shutil
import tempfile
from datetime import date, datetime

import pytest

from app import create_app, db
from app.config import Config
from app.models import (
    Contract,
    Department,
    Permission,
    Role,
    RoleModulePermission,
    RolePermission,
    ServiceProvider,
    User,
)
from app.auth.modules import DEFAULT_ROLE_MODULE_LEVELS
from app.services import otp_service


# ── Copia de migrate_rbac_fields.py (fuente única de la matriz RBAC) ─────────
DEFAULT_PERMISSIONS = [
    ('create_contract', 'Crear contratos', 'contract'),
    ('edit_contract', 'Editar contratos', 'contract'),
    ('view_contract', 'Ver contratos', 'contract'),
    ('delete_contract', 'Eliminar contratos', 'contract'),
    ('sign_contract', 'Firmar contratos', 'contract'),
    ('write_provider_data', 'Escribir datos del prestador (personales/bancarios)', 'contract'),
    ('write_contract_terms', 'Escribir condiciones del contrato', 'contract'),
    ('write_functions', 'Escribir funciones / cometido específico', 'contract'),
    ('write_vistos', 'Escribir VISTOS específicos del prestador', 'contract'),
    ('write_budget', 'Escribir presupuesto (cuenta, subprograma, centro de costo)', 'contract'),
    ('write_decree_number', 'Numerar y fechar el decreto', 'contract'),
    ('sign_mayor', 'Firmar como Alcalde', 'contract'),
    ('sign_secretary', 'Firmar y numerar como Secretario Municipal', 'contract'),
    ('sign_provider_assisted', 'Firmar por el prestador de forma asistida', 'contract'),
    ('change_status', 'Cambiar estado del contrato', 'contract'),
    ('create_decree', 'Crear decretos/plantillas', 'decree'),
    ('edit_decree', 'Editar decretos/plantillas', 'decree'),
    ('delete_decree', 'Eliminar decretos/plantillas', 'decree'),
    ('sign_decree', 'Firmar decretos/plantillas', 'decree'),
    ('manage_users', 'Gestionar usuarios', 'user'),
    ('manage_roles', 'Gestionar roles y permisos', 'user'),
    ('view_audit', 'Ver bitácora de auditoría', 'audit'),
    ('write_provider_documents', 'Subir documentos de antecedentes del prestador', 'provider'),
    ('verify_provider_documents', 'Verificar/rechazar documentos de antecedentes', 'provider'),
]

DEFAULT_ROLE_PERMISSIONS = {
    'SUPERADMIN': [p[0] for p in DEFAULT_PERMISSIONS if not p[0].startswith('sign_')],
    'ADMIN_RRHH': ['create_contract', 'edit_contract', 'view_contract', 'create_decree', 'edit_decree',
                   'manage_users', 'view_audit',
                   'write_provider_data', 'write_contract_terms', 'write_functions', 'write_vistos',
                   'sign_provider_assisted', 'change_status',
                   'write_provider_documents', 'verify_provider_documents'],
    'JEFE_DEPTO': ['view_contract', 'edit_contract', 'view_audit',
                   'write_contract_terms', 'write_functions', 'write_vistos'],
    'FINANZAS_CONTROL': ['view_contract', 'view_audit',
                         'write_contract_terms', 'write_budget'],
    'AUDITOR': ['view_contract', 'view_audit'],
    'ALCALDE': ['view_contract', 'sign_contract', 'sign_decree', 'view_audit',
                'sign_mayor'],
    'SECRETARIO_MUNICIPAL': ['view_contract', 'view_audit',
                             'write_decree_number', 'sign_secretary'],
}

TEST_PASSWORD = 'TestPass123!'
DEPARTMENT_CODE = 'DEPT-TEST'
PROVIDER_RUT = '12.345.678-9'

_TEST_USERS = {
    'SUPERADMIN': ('99.999.999-1', 'superadmin@test.local', 'Super', 'Admin'),
    'ADMIN_RRHH': ('88.888.888-8', 'rrhh@test.local', 'Ana', 'RRHH'),
    'JEFE_DEPTO': ('77.777.777-7', 'jefe@test.local', 'Jorge', 'Jefe'),
    'FINANZAS_CONTROL': ('66.666.666-6', 'finanzas@test.local', 'Fiona', 'Finanzas'),
    'ALCALDE': ('55.555.555-5', 'alcalde@test.local', 'Alcalde', 'Prueba'),
    'SECRETARIO_MUNICIPAL': ('44.444.444-4', 'secretario@test.local', 'Secretario', 'Prueba'),
    'AUDITOR': ('33.333.333-3', 'auditor@test.local', 'Auditor', 'Prueba'),
}


class TestConfig(Config):
    """Configuración de prueba: BD en memoria, CSRF activo, sin correo real."""

    TESTING = True
    DEBUG = False
    WTF_CSRF_ENABLED = True
    SECRET_KEY = 'test-secret-key-contract-flow-2026'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = tempfile.mkdtemp(prefix='contract-flow-pytest-')
    RESEND_API_KEY = None
    # No se envían correos ni se aplica rate limiting de OTP en los tests.
    OTP_RATE_LIMIT_ENABLED = False
    OTP_EXPIRY_MINUTES = 10
    OTP_MAX_ATTEMPTS = 5
    OTP_LENGTH = 6


def _seed_rbac():
    """Carga permisos y matriz rol->permiso (idéntica a la migración RBAC)."""
    permission_ids = {}
    for name, description, module in DEFAULT_PERMISSIONS:
        permission = Permission(name=name, description=description, module=module)
        db.session.add(permission)
        db.session.flush()
        permission_ids[name] = permission.id

    for role_name, perm_names in DEFAULT_ROLE_PERMISSIONS.items():
        db.session.add(Role(
            name=role_name,
            description='Rol base de prueba {}'.format(role_name),
            is_base=1,
            created_at=datetime.utcnow(),
        ))
        for perm_name in perm_names:
            if perm_name in permission_ids:
                db.session.add(RolePermission(
                    role_name=role_name,
                    permission_id=permission_ids[perm_name],
                ))

    # Niveles por módulo (0/1/2) de los roles base
    for role_name, levels in DEFAULT_ROLE_MODULE_LEVELS.items():
        for module, level in levels.items():
            db.session.add(RoleModulePermission(
                role_name=role_name, module=module, level=level))
    db.session.commit()


def _seed_base_data():
    """Crea departamento, prestador y usuarios de prueba por rol."""
    department = Department(
        code=DEPARTMENT_CODE,
        name='Departamento de Prueba',
        cost_center='CC-TEST',
        is_active=1,
        created_at=datetime.utcnow(),
    )
    provider = ServiceProvider(
        rut=PROVIDER_RUT,
        first_name='Prestador',
        paternal_last_name='Prueba',
        maternal_last_name='Demo',
        email='prestador@test.local',
        address='Calle Falsa 123',
        created_at=datetime.utcnow(),
    )
    db.session.add_all([department, provider])
    db.session.flush()

    for role, (rut, email, first_name, last_name) in _TEST_USERS.items():
        user = User(
            rut=rut,
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=role,
            department_id=department.id,
            is_active=1,
            created_at=datetime.utcnow(),
        )
        user.set_password(TEST_PASSWORD)
        db.session.add(user)
    db.session.commit()


@pytest.fixture
def app(monkeypatch):
    """App de prueba con BD en memoria, RBAC sembrada y limpieza final."""
    application = create_app(TestConfig)
    application.config['TESTING'] = True
    application.config['WTF_CSRF_ENABLED'] = True

    # El rate limiting de OTP es un dict global en memoria; se neutraliza.
    otp_service._RATE_STORE.clear()
    monkeypatch.setattr(otp_service, '_RATE_MAX', 10 ** 6)

    with application.app_context():
        db.drop_all()
        db.create_all()
        _seed_rbac()
        _seed_base_data()

    yield application

    with application.app_context():
        db.session.remove()
        db.drop_all()
    otp_service._RATE_STORE.clear()
    shutil.rmtree(TestConfig.UPLOAD_FOLDER, ignore_errors=True)


@pytest.fixture
def client(app):
    """Cliente HTTP de Flask para la app de prueba."""
    with app.test_client() as test_client:
        yield test_client


@pytest.fixture
def test_password():
    return TEST_PASSWORD


@pytest.fixture
def users(app):
    """Usuarios sembrados, indexados por rol."""
    return {user.role: user for user in User.query.all()}


@pytest.fixture
def department(app):
    return Department.query.filter_by(code=DEPARTMENT_CODE).one()


@pytest.fixture
def provider(app):
    return ServiceProvider.query.filter_by(rut=PROVIDER_RUT).one()


@pytest.fixture
def login_as(app, client):
    """Inicia sesión vía POST /auth/login para el rol indicado.

    Desactiva CSRF *solo* durante esa petición (el formulario de login exige
    token) y restaura la configuración anterior inmediatamente después.
    """
    def _login(role, password=TEST_PASSWORD):
        user = User.query.filter_by(role=role).first()
        assert user is not None, 'No hay usuario de prueba para el rol {}'.format(role)

        previous = app.config['WTF_CSRF_ENABLED']
        app.config['WTF_CSRF_ENABLED'] = False
        try:
            response = client.post('/auth/login', data={
                'rut_or_email': user.rut,
                'password': password,
            })
        finally:
            app.config['WTF_CSRF_ENABLED'] = previous

        assert response.status_code == 302, (
            'Login falló para {}: status {}'.format(role, response.status_code)
        )
        with client.session_transaction() as session:
            assert session.get('user_id') == user.id
        return user

    return _login


@pytest.fixture
def no_csrf(app):
    """Desactiva CSRF únicamente en tests que hacen POST sin token."""
    previous = app.config['WTF_CSRF_ENABLED']
    app.config['WTF_CSRF_ENABLED'] = False
    yield
    app.config['WTF_CSRF_ENABLED'] = previous


@pytest.fixture
def contract_form(department, provider):
    """Constructor de datos válidos para POST /contracts/create."""
    def _build(number='TEST-2026-001', **overrides):
        data = {
            'provider_id': str(provider.id),
            'department_id': str(department.id),
            'contract_number': number,
            'position_title': 'Analista de Prueba',
            'program_name': 'Programa de Prueba',
            'monthly_amount_gross': '1000',
            'total_contract_amount': '12000',
            'start_date': '2026-01-01',
            'end_date': '2026-12-31',
            'contract_date': '2026-01-01',
            'payment_modality': 'MENSUAL_FIJO',
            'budget_account': 'CTA-TEST-001',
            'sub_program': 'SP-TEST',
            'cost_center': 'CC-TEST',
            'provider_address': 'Calle Falsa 123',
            'provider_comuna': 'Cunco',
            'hours_weekly': '44',
            'total_amount_words': 'Doce mil pesos',
        }
        data.update(overrides)
        return data

    return _build


@pytest.fixture
def make_contract(app, department, provider, users):
    """Crea un contrato directamente en la BD de prueba (para gates de firma)."""
    counter = itertools.count(1)

    def _make(**overrides):
        number = overrides.pop('contract_number', 'TEST-C-{:04d}'.format(next(counter)))
        creator = users['ADMIN_RRHH']
        contract = Contract(
            provider_id=provider.id,
            department_id=department.id,
            contract_number=number,
            creation_type='CREADO',
            position_title='Analista de Prueba',
            monthly_amount_gross=1000.0,
            total_contract_amount=12000.0,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            status='BORRADOR',
            payment_modality='MENSUAL_FIJO',
            created_by_user_id=creator.id,
            last_modified_by_user_id=creator.id,
        )
        for field, value in overrides.items():
            setattr(contract, field, value)
        db.session.add(contract)
        db.session.commit()
        return contract

    return _make
