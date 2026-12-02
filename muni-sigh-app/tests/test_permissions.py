# -*- coding: utf-8 -*-
"""Matriz rol × sección y whitelist de escritura por permisos."""
import json

import pytest

from app.models import AuditLog, Contract


@pytest.mark.parametrize('role, permission, expected', [
    # SUPERADMIN tiene todo excepto firmas (sign_*)
    ('SUPERADMIN', 'write_budget', True),
    ('SUPERADMIN', 'write_provider_data', True),
    ('SUPERADMIN', 'sign_mayor', False),
    ('SUPERADMIN', 'sign_secretary', False),
    # RRHH escribe datos del prestador/funciones, pero no firmas de alcalde/secretario
    ('ADMIN_RRHH', 'write_provider_data', True),
    ('ADMIN_RRHH', 'write_contract_terms', True),
    ('ADMIN_RRHH', 'sign_provider_assisted', True),
    ('ADMIN_RRHH', 'sign_mayor', False),
    ('ADMIN_RRHH', 'sign_secretary', False),
    # Jefe de depto: términos/funciones/vistos, sin presupuesto ni datos del prestador
    ('JEFE_DEPTO', 'write_contract_terms', True),
    ('JEFE_DEPTO', 'write_functions', True),
    ('JEFE_DEPTO', 'write_budget', False),
    ('JEFE_DEPTO', 'write_provider_data', False),
    # Finanzas: presupuesto, pero no datos del prestador
    ('FINANZAS_CONTROL', 'write_budget', True),
    ('FINANZAS_CONTROL', 'write_provider_data', False),
    ('FINANZAS_CONTROL', 'sign_mayor', False),
    # Firmas Institucionales
    ('ALCALDE', 'sign_mayor', True),
    ('ALCALDE', 'sign_secretary', False),
    ('SECRETARIO_MUNICIPAL', 'sign_secretary', True),
    ('SECRETARIO_MUNICIPAL', 'sign_mayor', False),
    # Auditoría: solo lectura
    ('AUDITOR', 'view_contract', True),
    ('AUDITOR', 'create_contract', False),
])
def test_role_permission_matrix(users, role, permission, expected):
    assert users[role].has_permission(permission) is expected


@pytest.mark.parametrize('role, can_write_budget, can_write_provider', [
    ('JEFE_DEPTO', False, False),
    # ADMIN_RRHH no tiene write_budget en la matriz de migrate_rbac_fields.py.
    ('ADMIN_RRHH', False, True),
    ('SUPERADMIN', True, True),
])
def test_create_section_write_whitelist(
    role, can_write_budget, can_write_provider, client, login_as, no_csrf, contract_form
):
    """Solo se persisten los campos de sección autorizados para el rol."""
    login_as(role)
    number = 'TEST-WHITELIST-{}'.format(role)

    response = client.post('/contracts/create', data=contract_form(number))
    assert response.status_code == 302, response.get_data(as_text=True)[:1000]

    contract = Contract.query.filter_by(contract_number=number).one()
    budget_fields = {
        'budget_account': 'CTA-TEST-001',
        'sub_program': 'SP-TEST',
        'cost_center': 'CC-TEST',
    }
    provider_fields = {
        'provider_address': 'Calle Falsa 123',
        'provider_comuna': 'Cunco',
        'total_amount_words': 'Doce mil pesos',
    }
    # `hours_weekly` se omite: el modelo aplica default=44 aunque se descarte.
    for field, submitted_value in budget_fields.items():
        expected = submitted_value if can_write_budget else None
        assert getattr(contract, field) == expected, field
    for field, submitted_value in provider_fields.items():
        expected = submitted_value if can_write_provider else None
        assert getattr(contract, field) == expected, field

    # Comprobación explícita de los dos campos mencionados en el requisito.
    assert contract.budget_account == (budget_fields['budget_account'] if can_write_budget else None)
    assert contract.provider_address == (
        provider_fields['provider_address'] if can_write_provider else None
    )


def test_superadmin_cannot_sign_mayor(client, login_as, no_csrf, make_contract):
    """SUPERADMIN no tiene sign_mayor: debe recibir 403 por permiso."""
    contract = make_contract()
    login_as('SUPERADMIN')

    response = client.post(
        '/contracts/{}/sign-mayor'.format(contract.id),
        json={'signature': 'data:image/png;base64,AAAA'},
    )

    assert response.status_code == 403
    assert 'Sin permiso' in response.get_json()['message']


def test_alcalde_passes_mayor_permission_gate(client, login_as, no_csrf, make_contract):
    """ALCALDE pasa la verificación de permiso; puede fallar después por Orden/OTP."""
    contract = make_contract()
    login_as('ALCALDE')

    response = client.post(
        '/contracts/{}/sign-mayor'.format(contract.id),
        json={'signature': 'data:image/png;base64,AAAA'},
    )

    assert response.status_code != 403
    # Sin la firma previa del prestador el flujo continúa y rechaza con 400.
    assert response.status_code == 400
    assert 'prestador' in response.get_json()['message'].lower()


def test_secretary_permission(client, login_as, no_csrf, make_contract, users):
    """SECRETARIO_MUNICIPAL tiene sign_secretary; ADMIN_RRHH no."""
    assert users['SECRETARIO_MUNICIPAL'].has_permission('sign_secretary') is True
    assert users['ADMIN_RRHH'].has_permission('sign_secretary') is False

    contract = make_contract()
    login_as('SECRETARIO_MUNICIPAL')

    response = client.post(
        '/contracts/{}/sign-secretary'.format(contract.id),
        json={'signature': 'data:image/png;base64,AAAA'},
    )

    # Pasa el gate de permiso: el rechazo posterior es por orden de firmas/OTP.
    assert response.status_code != 403


def test_write_denied_audit_log_on_create(client, login_as, no_csrf, contract_form):
    """La escritura denegada de secciones debe quedar registrada en AuditLog.

    El evento ``WRITE_DENIED`` incluye la acción (create/edit) y los campos
    denegados. La entidad puede venir explícita en el payload o deducirse de
    ``AuditLog.entity_type``.
    """
    login_as('JEFE_DEPTO')
    number = 'TEST-WRITE-DENIED-001'

    response = client.post('/contracts/create', data=contract_form(number))
    assert response.status_code == 302, response.get_data(as_text=True)[:1000]

    denied_entries = AuditLog.query.filter_by(action='WRITE_DENIED').all()
    assert denied_entries, 'No se registró el evento de auditoría WRITE_DENIED'

    matching = []
    for entry in denied_entries:
        payload = json.loads(entry.payload) if entry.payload else {}
        denied_fields = set(payload.get('denied_fields') or [])
        if (
            entry.entity_type == 'contract'
            and payload.get('entity', entry.entity_type) == 'contract'
            and payload.get('action') == 'create'
            and {'budget_account', 'provider_address'}.issubset(denied_fields)
        ):
            matching.append(entry)

    assert matching, 'El payload de WRITE_DENIED no incluye los campos denegados esperados'
