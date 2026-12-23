# -*- coding: utf-8 -*-
"""Requerimiento obligatorio y autocompletado de Monto y Vigencia al crear contrato."""
from app.models import Contract, Requerimiento


def test_create_exige_requerimiento_autorizado(app, client, login_as, no_csrf, contract_form):
    login_as('ADMIN_RRHH')
    data = contract_form('REQ-FALTA-1')
    data.pop('requerimiento_id', None)

    response = client.post('/contracts/create', data=data)
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'Debe seleccionar un requerimiento autorizado para crear el contrato.' in body
    assert 'req_required_alert' in body
    assert Contract.query.filter_by(contract_number='REQ-FALTA-1').first() is None


def test_create_expone_datos_del_requerimiento_y_lo_vincula(
    app, client, login_as, no_csrf, contract_form
):
    req = Requerimiento.query.filter_by(estado='AUTORIZADO').first()
    login_as('ADMIN_RRHH')

    html = client.get('/contracts/create').get_data(as_text=True)
    assert 'req_required_alert' in html
    assert 'data-monto="{}"'.format(req.monto_estimado) in html
    assert 'data-plazo="6 meses"' in html
    assert 'Requerimiento Autorizado <span class="text-red-500">*</span>' in html

    response = client.post('/contracts/create', data=contract_form('REQ-OK-1'))
    assert response.status_code == 302
    contrato = Contract.query.filter_by(contract_number='REQ-OK-1').one()
    assert contrato.requerimiento_id == req.id
