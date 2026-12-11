# -*- coding: utf-8 -*-
"""Registro de prestadores desde Antecedentes y su disponibilidad en contratos."""
from app.models import ServiceProvider

VALID_RUT = '11111111-1'  # módulo 11: 11.111.111-1


def _provider_payload(**overrides):
    data = {
        'rut': VALID_RUT,
        'first_name': 'Juan',
        'paternal_last_name': 'Pérez',
        'maternal_last_name': 'González',
        'email': 'juan.perez@test.local',
        'phone': '+56 9 1111 1111',
        'address': 'Calle Nueva 456, Cunco',
        'profession_or_trade': 'Contador',
        'nationality': 'Chilena',
        'civil_status': 'Casado(a)',
        'birth_date': '1980-05-10',
        'bank_name': 'BancoEstado',
        'account_type': 'Cuenta RUT',
        'account_number': '000111222',
    }
    data.update(overrides)
    return data


def test_crear_prestador_desde_antecedentes(app, client, login_as, no_csrf):
    login_as('ADMIN_RRHH')

    response = client.post('/providers/nuevo', data=_provider_payload())
    assert response.status_code == 302

    provider = ServiceProvider.query.filter_by(rut=VALID_RUT).one()
    assert provider.full_name == 'Juan Pérez González'
    assert provider.address == 'Calle Nueva 456, Cunco'
    assert provider.email == 'juan.perez@test.local'


def test_prestador_creado_aparece_en_selector_de_contratos(app, client, login_as, no_csrf):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload())

    response = client.get('/contracts/create')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'Juan Pérez González' in body
    assert VALID_RUT in body


def test_rut_duplicado_es_rechazado(app, client, login_as, no_csrf):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload())
    client.post('/providers/nuevo', data=_provider_payload(email='otro@test.local'))

    assert ServiceProvider.query.filter_by(rut=VALID_RUT).count() == 1


def test_email_obligatorio(app, client, login_as, no_csrf):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload(email=''))
    assert ServiceProvider.query.filter_by(rut=VALID_RUT).first() is None


def test_rut_invalido_es_rechazado(app, client, login_as, no_csrf):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload(rut='12.345.678-0'))
    assert ServiceProvider.query.filter_by(rut='12.345.678-0').first() is None


def test_jefe_depto_no_puede_crear_prestadores(app, client, login_as, no_csrf):
    login_as('JEFE_DEPTO')
    response = client.post('/providers/nuevo', data=_provider_payload())
    assert response.status_code == 302
    assert ServiceProvider.query.filter_by(rut=VALID_RUT).first() is None
