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


def test_rut_con_formato_es_normalizado_y_detecta_duplicado(app, client, login_as, no_csrf):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload(rut='11.111.111-1'))
    client.post('/providers/nuevo', data=_provider_payload(rut='11.111.111-1', email='otro@test.local'))

    assert ServiceProvider.query.filter_by(rut=VALID_RUT).count() == 1


def test_rut_invalido_es_rechazado(app, client, login_as, no_csrf):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload(rut='12.345.678-0'))
    assert ServiceProvider.query.filter_by(rut='12.345.678-0').first() is None


def test_jefe_depto_no_puede_crear_prestadores(app, client, login_as, no_csrf):
    login_as('JEFE_DEPTO')
    response = client.post('/providers/nuevo', data=_provider_payload())
    assert response.status_code == 302
    assert ServiceProvider.query.filter_by(rut=VALID_RUT).first() is None


def test_detalle_prestador_expone_domicilio_y_comuna_para_autocompletar(
    app, client, login_as, no_csrf
):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload(
        address='Segundo Nahuelcura 1234', comuna='Cunco',
    ))
    provider = ServiceProvider.query.filter_by(rut=VALID_RUT).one()

    response = client.get('/contracts/api/provider/{}/detail'.format(provider.id))
    assert response.status_code == 200
    detail = response.get_json()['provider']
    assert detail['address'] == 'Segundo Nahuelcura 1234'
    assert detail['comuna'] == 'Cunco'
    assert detail['profession_or_trade'] == 'Contador'
    assert detail['bank_name'] == 'BancoEstado'

    create_html = client.get('/contracts/create').get_data(as_text=True)
    assert "replace('/0/detail', '/')" in create_html
    assert "API_PROVIDER_DETAIL_URL + providerId + '/detail'" in create_html


def test_editar_prestador_desde_carpeta_y_reflejar_en_autocompletado(
    app, client, login_as, no_csrf
):
    login_as('ADMIN_RRHH')
    client.post('/providers/nuevo', data=_provider_payload(
        address='Calle Uno 1', comuna='Cunco',
    ))
    provider = ServiceProvider.query.filter_by(rut=VALID_RUT).one()

    folder = client.get('/providers/{}/antecedentes'.format(provider.id))
    assert folder.status_code == 200
    assert '/providers/{}/editar'.format(provider.id).encode() in folder.data

    edit_form = client.get('/providers/{}/editar'.format(provider.id))
    assert edit_form.status_code == 200
    assert b'Editar Prestador' in edit_form.data
    assert b'Calle Uno 1' in edit_form.data
    assert b'Cunco' in edit_form.data

    response = client.post('/providers/{}/editar'.format(provider.id), data=_provider_payload(
        address='Calle Dos 2', comuna='Freire',
        profession_or_trade='Ingeniero', email='nuevo@test.local',
    ))
    assert response.status_code == 302

    provider = ServiceProvider.query.get(provider.id)
    assert provider.address == 'Calle Dos 2'
    assert provider.comuna == 'Freire'
    assert provider.profession_or_trade == 'Ingeniero'
    assert provider.email == 'nuevo@test.local'

    detail = client.get('/contracts/api/provider/{}/detail'.format(provider.id)).get_json()['provider']
    assert detail['address'] == 'Calle Dos 2'
    assert detail['comuna'] == 'Freire'
    assert detail['profession_or_trade'] == 'Ingeniero'


def test_crear_contrato_sincroniza_domicilio_y_comuna_en_la_ficha(
    app, client, login_as, no_csrf, contract_form, provider
):
    login_as('ADMIN_RRHH')
    response = client.post('/contracts/create', data=contract_form(
        number='TEST-SYNC-PROFILE-001',
        provider_address='Nueva Dirección 999',
        provider_comuna='Temuco',
    ))
    assert response.status_code == 302

    updated = ServiceProvider.query.get(provider.id)
    assert updated.address == 'Nueva Dirección 999'
    assert updated.comuna == 'Temuco'
