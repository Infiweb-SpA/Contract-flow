# -*- coding: utf-8 -*-
"""Smoke de las vistas nuevas: bolsa, filtro de estados, prestador y decretos."""
from app import db
from app.models import BolsaPresupuestaria, DecreeTemplate


def test_dashboard_muestra_bolsa_y_filtro_por_estado(app, client, login_as):
    db.session.add(BolsaPresupuestaria(anio=2026, monto_total=5_000_000,
                                       gasto_remuneraciones_planta=10_000_000))
    db.session.commit()

    login_as('ADMIN_RRHH')
    response = client.get('/')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'Bolsa Presupuestaria de Honorarios' in body
    assert 'Saldo disponible' in body
    assert 'status_filter_select' in body
    assert 'Tope legal (Ley 19.280, art. 13)' in body


def test_dashboard_sin_bolsa_muestra_estado_vacio(app, client, login_as):
    login_as('FINANZAS_CONTROL')
    response = client.get('/')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'Aún no se ha definido la bolsa presupuestaria' in body
    assert 'Definir ahora' in body


def test_selector_de_paletas_en_dashboard(client, login_as):
    login_as('ADMIN_RRHH')
    response = client.get('/')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'palette-switcher' in body
    for p in ('1', '2', '3'):
        assert 'data-palette="{}"'.format(p) in body
        assert client.get('/static/css/palette{}.css'.format(p)).status_code == 200
    assert client.get('/static/css/theme-base.css').status_code == 200


def test_pagina_presupuesto_para_finanzas(client, login_as):
    login_as('FINANZAS_CONTROL')
    response = client.get('/expediente/presupuesto')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'Bolsa Presupuestaria de Honorarios' in body
    assert 'Guardar bolsa' in body
    # Sin bolsa definida no debe mostrar un saldo negativo: muestra estado vacío.
    assert 'Aún no se ha definido la bolsa presupuestaria' in body


def test_finanzas_define_bolsa_y_calcula_tope(app, client, login_as, no_csrf):
    login_as('FINANZAS_CONTROL')
    response = client.post('/expediente/presupuesto', data={
        'anio': '2026',
        'monto_total': '2000000',
        'gasto_remuneraciones_planta': '10000000',
    })
    assert response.status_code == 302

    bolsa = BolsaPresupuestaria.query.filter_by(anio=2026).one()
    assert bolsa.monto_total == 2_000_000
    assert bolsa.tope_honorarios_10pct == 1_000_000


def test_bolsa_exige_gasto_de_planta(app, client, login_as, no_csrf):
    login_as('FINANZAS_CONTROL')
    response = client.post('/expediente/presupuesto', data={
        'anio': '2026',
        'monto_total': '2000000',
    })
    assert response.status_code == 200
    assert 'gasto anual en remuneraciones del personal de planta es obligatorio' in response.get_data(as_text=True).lower()
    assert BolsaPresupuestaria.query.filter_by(anio=2026).first() is None


def test_bolsa_rechaza_montos_en_cero(app, client, login_as, no_csrf):
    login_as('FINANZAS_CONTROL')
    response = client.post('/expediente/presupuesto', data={
        'anio': '2026',
        'monto_total': '0',
        'gasto_remuneraciones_planta': '0',
    })
    assert response.status_code == 200
    assert BolsaPresupuestaria.query.filter_by(anio=2026).first() is None


def test_formulario_nuevo_prestador(client, login_as):
    login_as('ADMIN_RRHH')
    response = client.get('/providers/nuevo')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'Nuevo Prestador' in body
    assert 'name="address"' in body
    assert 'name="email"' in body


def test_boton_aprobar_decreto_verde_en_catalogo(app, client, login_as):
    template = DecreeTemplate(
        decree_type='OTRO',
        decree_number='DEC-SMOKE-1',
        description='Visto de prueba',
        year=2026,
        is_active=False,
    )
    db.session.add(template)
    db.session.commit()

    login_as('ALCALDE')
    response = client.get('/decrees/')
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'text-green-600' in body
    assert '>Aprobar</a>' in body
