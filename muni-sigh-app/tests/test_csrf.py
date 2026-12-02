# -*- coding: utf-8 -*-
"""Protección CSRF global (Flask-WTF CSRFProtect)."""


def test_login_post_without_csrf_token_returns_400(app, client, users, test_password):
    """Con CSRF activo, un POST representativo sin token debe ser rechazado."""
    assert app.config['WTF_CSRF_ENABLED'] is True

    user = users['ADMIN_RRHH']
    response = client.post('/auth/login', data={
        'rut_or_email': user.rut,
        'password': test_password,
    })

    assert response.status_code == 400
    with client.session_transaction() as session:
        assert 'user_id' not in session
