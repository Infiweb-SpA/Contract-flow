# -*- coding: utf-8 -*-
"""Autorización/rechazo de requerimientos con observaciones."""
from app import db
from app.models import Requerimiento


def _crear_requerimiento(department, users, decreto='DEC-001'):
    req = Requerimiento(
        department_id=department.id,
        solicitado_por=users['JEFE_DEPTO'].id,
        cometido='Asesoría técnica',
        estado='SOLICITADO',
        decreto_delegacion=decreto,
    )
    db.session.add(req)
    db.session.commit()
    return req.id


def test_rechazo_sin_observaciones_no_cambia_estado(app, client, login_as, no_csrf, department, users):
    req_id = _crear_requerimiento(department, users)
    login_as('ALCALDE')

    response = client.post('/expediente/requerimientos/{}/rechazar'.format(req_id), data={})
    assert response.status_code == 302

    req = Requerimiento.query.get(req_id)
    assert req.estado == 'SOLICITADO'
    assert req.observaciones is None


def test_rechazo_con_observaciones_guarda_motivo(app, client, login_as, no_csrf, department, users):
    req_id = _crear_requerimiento(department, users)
    login_as('ALCALDE')

    client.post('/expediente/requerimientos/{}/rechazar'.format(req_id),
                data={'observaciones': 'No hay disponibilidad presupuestaria.'})

    req = Requerimiento.query.get(req_id)
    assert req.estado == 'RECHAZADO'
    assert req.observaciones == 'No hay disponibilidad presupuestaria.'


def test_autorizar_sin_observaciones_es_valido(app, client, login_as, no_csrf, department, users):
    req_id = _crear_requerimiento(department, users)
    login_as('ALCALDE')

    client.post('/expediente/requerimientos/{}/autorizar'.format(req_id), data={})

    req = Requerimiento.query.get(req_id)
    assert req.estado == 'AUTORIZADO'
    assert req.observaciones is None


def test_autorizar_con_observaciones_y_conserva_decreto(app, client, login_as, no_csrf, department, users):
    req_id = _crear_requerimiento(department, users, decreto='DEC-001')
    login_as('ALCALDE')

    client.post('/expediente/requerimientos/{}/autorizar'.format(req_id), data={
        'observaciones': 'Autorizado con observación de plazo.',
        'decreto_delegacion': 'INTENTO-SOBRESCRITURA',
    })

    req = Requerimiento.query.get(req_id)
    assert req.estado == 'AUTORIZADO'
    assert req.observaciones == 'Autorizado con observación de plazo.'
    # El decreto se define al crear el requerimiento y ya no se sobrescribe.
    assert req.decreto_delegacion == 'DEC-001'
