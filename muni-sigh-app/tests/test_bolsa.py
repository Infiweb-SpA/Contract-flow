# -*- coding: utf-8 -*-
"""Bolsa presupuestaria: saldo, reserva/compromiso y gate de creación."""
from datetime import date

import pytest

from app.models import BolsaPresupuestaria, Contract
from app.services.budget_service import estado_bolsa, gate_saldo


def _bolsa(app, anio=2026, monto_total=1_000_000, gasto=None):
    with app.app_context():
        bolsa = BolsaPresupuestaria(
            anio=anio,
            monto_total=monto_total,
            gasto_remuneraciones_planta=gasto,
        )
        from app import db
        db.session.add(bolsa)
        db.session.commit()
        return bolsa


def test_estado_bolsa_clasifica_reservado_comprometido_y_liberado(app, make_contract):
    _bolsa(app, monto_total=10_000_000)
    make_contract(contract_number='B-1', total_contract_amount=1_000_000, status='BORRADOR')
    make_contract(contract_number='B-2', total_contract_amount=2_000_000, status='EMITIDO')
    make_contract(contract_number='B-3', total_contract_amount=3_000_000, status='RECHAZADO')
    make_contract(contract_number='B-4', total_contract_amount=1_000_000, status='FINALIZADO')

    estado = estado_bolsa(2026)
    assert estado['existe'] is True
    assert estado['reservado'] == 1_000_000
    assert estado['comprometido'] == 3_000_000  # EMITIDO + FINALIZADO
    assert estado['disponible'] == 6_000_000
    assert estado['reservados_count'] == 1
    assert estado['comprometidos_count'] == 2


def test_tope_legal_10pct_es_informativo_y_alerta(app):
    _bolsa(app, monto_total=10_000_000, gasto=1_000_000)  # tope legal = 100.000
    estado = estado_bolsa(2026)
    assert estado['tope_legal'] == 100_000
    assert estado['excede_tope'] is False


def test_gate_saldo_sin_bolsa_no_bloquea(app):
    ok, disponible, msg = gate_saldo(2027, 999_999_999)
    assert ok is True
    assert disponible is None
    assert msg is None


def test_gate_saldo_respeta_reservas(app, make_contract):
    _bolsa(app, monto_total=1_000_000)
    make_contract(contract_number='G-1', total_contract_amount=800_000, status='BORRADOR')

    ok, disponible, msg = gate_saldo(2026, 300_000)
    assert ok is False
    assert disponible == 200_000
    assert msg and 'Saldo insuficiente' in msg

    ok, disponible, msg = gate_saldo(2026, 200_000)
    assert ok is True


def test_gate_saldo_excluye_reserva_propia_en_edicion(app, make_contract):
    _bolsa(app, monto_total=1_000_000)
    contrato = make_contract(contract_number='G-2', total_contract_amount=900_000, status='BORRADOR')

    ok, disponible, _ = gate_saldo(2026, 900_000, exclude_contract_id=contrato.id)
    assert ok is True
    assert disponible == 1_000_000


def test_create_bloqueado_por_saldo_insuficiente(app, client, login_as, no_csrf, contract_form):
    _bolsa(app, monto_total=1_000)
    login_as('ADMIN_RRHH')

    response = client.post('/contracts/create', data=contract_form('SALDO-INSUF-1'))
    # El flujo re-renderiza el formulario con el aviso de saldo insuficiente
    # (mismo patrón que las demás validaciones del builder).
    assert response.status_code in (200, 302)
    assert 'Saldo insuficiente' in response.get_data(as_text=True)
    assert Contract.query.filter_by(contract_number='SALDO-INSUF-1').first() is None


def test_create_permitido_con_saldo_suficiente(app, client, login_as, no_csrf, contract_form):
    _bolsa(app, monto_total=20_000)
    login_as('ADMIN_RRHH')

    response = client.post('/contracts/create', data=contract_form('SALDO-OK-1'))
    assert response.status_code == 302
    contrato = Contract.query.filter_by(contract_number='SALDO-OK-1').one()
    assert contrato.total_contract_amount == 12_000


def test_terminado_anticipado_prorratea_ejecutado(app, make_contract):
    _bolsa(app, monto_total=20_000)
    make_contract(
        contract_number='TERM-1',
        total_contract_amount=12_000,
        monthly_amount_gross=1_000,
        status='TERMINADO_ANTICIPADO',
        early_termination_date=date(2026, 3, 15),
    )

    estado = estado_bolsa(2026)
    # Enero, febrero y marzo ejecutados: 3 x 1.000 = 3.000
    assert estado['comprometido'] == 3_000
    assert estado['liberado'] == 9_000
    assert estado['disponible'] == 17_000


def test_terminado_sin_fecha_no_libera_saldo(app, make_contract):
    _bolsa(app, monto_total=20_000)
    make_contract(
        contract_number='TERM-2',
        total_contract_amount=12_000,
        monthly_amount_gross=1_000,
        status='TERMINADO_ANTICIPADO',
        early_termination_date=None,
    )

    estado = estado_bolsa(2026)
    assert estado['comprometido'] == 12_000
    assert estado['liberado'] == 0
    assert estado['disponible'] == 8_000


def test_gate_excluye_solo_lo_ejecutado_de_terminado(app, make_contract):
    _bolsa(app, monto_total=20_000)
    contrato = make_contract(
        contract_number='TERM-3',
        total_contract_amount=12_000,
        monthly_amount_gross=1_000,
        status='TERMINADO_ANTICIPADO',
        early_termination_date=date(2026, 3, 15),
    )

    ok, disponible, _ = gate_saldo(2026, 20_000, exclude_contract_id=contrato.id)
    assert ok is True
    assert disponible == 20_000


def test_alerta_saldo_bajo_segun_umbral(app, make_contract):
    _bolsa(app, monto_total=1_000)
    make_contract(contract_number='LOW-1', total_contract_amount=900, status='BORRADOR')

    estado = estado_bolsa(2026)
    assert estado['disponible'] == 100
    assert round(estado['pct_disponible'], 1) == 10.0
    assert estado['alerta_saldo_bajo'] is True


def test_upload_externo_bloqueado_por_saldo(app, client, login_as, no_csrf, department, provider):
    _bolsa(app, monto_total=1_000)
    login_as('ADMIN_RRHH')

    response = client.post('/contracts/upload', data={
        'provider_id': str(provider.id),
        'department_id': str(department.id),
        'contract_number': 'EXT-SALDO-1',
        'position_title': 'Cargo externo',
        'monthly_amount_gross': '1000',
        'start_date': '2026-01-01',
        'end_date': '2026-12-31',
    })
    assert response.status_code == 302
    assert Contract.query.filter_by(contract_number='EXT-SALDO-1').first() is None


def test_change_status_terminado_captura_fecha(app, client, login_as, no_csrf, make_contract):
    contrato = make_contract(
        contract_number='TERM-ROUTE-1',
        total_contract_amount=12_000,
        monthly_amount_gross=1_000,
        status='EN_EJECUCION',
    )
    login_as('ADMIN_RRHH')

    response = client.post(
        '/contracts/{}/change-status'.format(contrato.id),
        data={'new_status': 'TERMINADO_ANTICIPADO', 'early_termination_date': '2026-03-15'},
    )
    assert response.status_code == 302

    actualizado = Contract.query.get(contrato.id)
    assert actualizado.status == 'TERMINADO_ANTICIPADO'
    assert actualizado.early_termination_date == date(2026, 3, 15)
