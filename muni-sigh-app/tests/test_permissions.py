# -*- coding: utf-8 -*-
"""Niveles por módulo, whitelist de escritura por sección y gates de firma."""
import json

import pytest

from app.models import AuditLog, Contract


@pytest.mark.parametrize('role, module, expected', [
    # SUPERADMIN: nivel 2 en todo
    ('SUPERADMIN', 'contratos', 2),
    ('SUPERADMIN', 'presupuesto', 2),
    ('SUPERADMIN', 'antecedentes', 2),
    # RRHH: escribe contratos y antecedentes; presupuesto solo lectura
    ('ADMIN_RRHH', 'contratos', 2),
    ('ADMIN_RRHH', 'presupuesto', 1),
    ('ADMIN_RRHH', 'antecedentes', 2),
    ('ADMIN_RRHH', 'roles', 0),
    # Jefe de depto: contratos escritura, sin presupuesto, antecedentes lectura
    ('JEFE_DEPTO', 'contratos', 2),
    ('JEFE_DEPTO', 'presupuesto', 0),
    ('JEFE_DEPTO', 'antecedentes', 1),
    # Finanzas: presupuesto escritura, sin antecedentes
    ('FINANZAS_CONTROL', 'presupuesto', 2),
    ('FINANZAS_CONTROL', 'antecedentes', 0),
    # Firmas institucionales por rol (contratos escritura)
    ('ALCALDE', 'contratos', 2),
    ('SECRETARIO_MUNICIPAL', 'contratos', 2),
    ('SECRETARIO_MUNICIPAL', 'antecedentes', 0),
    # Auditoría: solo lectura en contratos
    ('AUDITOR', 'contratos', 1),
    ('AUDITOR', 'presupuesto', 0),
])
def test_role_module_levels(users, role, module, expected):
    assert users[role].module_level(module) == expected


@pytest.mark.parametrize('role, can_write_budget, can_write_provider', [
    ('JEFE_DEPTO', False, False),
    # ADMIN_RRHH tiene presupuesto solo lectura (nivel 1) en DEFAULT_ROLE_MODULE_LEVELS.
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
    """Solo el rol ALCALDE firma como alcalde: SUPERADMIN recibe 403."""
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
    """Solo el rol SECRETARIO_MUNICIPAL firma como secretario."""
    assert users['SECRETARIO_MUNICIPAL'].role == 'SECRETARIO_MUNICIPAL'
    assert users['ADMIN_RRHH'].role != 'SECRETARIO_MUNICIPAL'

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
