# -*- coding: utf-8 -*-
"""Smoke de plantillas tras el cierre de FASE 1/3.4."""
from app.models.user import User


def test_create_y_edit_sin_modal_de_firma_libre(client, login_as, make_contract, no_csrf):
    login_as('JEFE_DEPTO')
    contract = make_contract()

    create = client.get('/contracts/create')
    assert create.status_code == 200
    assert b'signature_modal' not in create.data
    assert b'signature_canvas' not in create.data
    assert b'OTP' in create.data

    edit = client.get('/contracts/{}/edit'.format(contract.id))
    assert edit.status_code == 200
    assert b'signature_modal' not in edit.data
    assert b'signature_canvas' not in edit.data


def _preview_buttons(response):
    data = response.data
    return {
        'user': b"requestOtp('USER')" in data,
        'alcalde': b"requestOtp('ALCALDE')" in data,
        'provider': b"requestOtp('PROVIDER')" in data,
        'secretary': b"requestOtp('SECRETARY')" in data,
    }


def test_panel_de_firma_por_rol(client, login_as, make_contract):
    contract = make_contract()
    url = '/contracts/{}/preview'.format(contract.id)

    login_as('ADMIN_RRHH')
    buttons = _preview_buttons(client.get(url))
    assert buttons['user'] and buttons['provider']
    assert not buttons['alcalde'] and not buttons['secretary']

    client.get('/auth/logout')
    login_as('ALCALDE')
    buttons = _preview_buttons(client.get(url))
    assert buttons['user'] and buttons['alcalde']
    assert not buttons['provider'] and not buttons['secretary']

    client.get('/auth/logout')
    login_as('SECRETARIO_MUNICIPAL')
    buttons = _preview_buttons(client.get(url))
    assert buttons['secretary']
    assert not buttons['user'] and not buttons['alcalde'] and not buttons['provider']

    client.get('/auth/logout')
    login_as('AUDITOR')
    buttons = _preview_buttons(client.get(url))
    assert not any(buttons.values())


def test_perfil_tiene_csrf_y_no_muestra_confirmacion_sin_pendiente(client, login_as):
    login_as('ADMIN_RRHH')
    response = client.get('/auth/profile')
    assert response.status_code == 200
    assert b'name="csrf_token"' in response.data
    assert b'Pendiente de verificaci' not in response.data


def test_hash_de_firma_no_depende_del_rol(client, login_as, make_contract):
    from app.services.pdf_generator import generate_contract_html

    contract = make_contract(contract_number='HASH-STABLE-001')
    login_as('ADMIN_RRHH')
    html_rrhh = generate_contract_html(contract, include_sign_panel=False)

    client.get('/auth/logout')
    login_as('ALCALDE')
    html_alcalde = generate_contract_html(contract, include_sign_panel=False)

    assert html_rrhh == html_alcalde
