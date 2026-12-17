# -*- coding: utf-8 -*-
"""Tests P0: uploads privados y servicio autenticado."""
import os

import pytest

from app.services.file_storage import resolve_path, validate_upload, save_upload


def test_resolve_path_rejects_traversal(app):
    with app.app_context():
        assert resolve_path('../etc/passwd') is None
        assert resolve_path('foo/../../bar.pdf') is None
        assert resolve_path('/etc/passwd') is None


def test_resolve_path_accepts_valid(app):
    with app.app_context():
        root = app.config['UPLOAD_FOLDER']
        os.makedirs(root, exist_ok=True)
        target = os.path.join(root, 'sample.pdf')
        with open(target, 'wb') as f:
            f.write(b'%PDF-1.4')
        try:
            assert resolve_path('sample.pdf') == os.path.abspath(target)
        finally:
            os.remove(target)


def test_validate_upload_rejects_bad_magic(app):
    import io
    with app.app_context():
        buf = io.BytesIO(b'not a pdf content')
        buf.filename = 'fake.pdf'
        ok, msg, ext = validate_upload(buf)
        assert ok is False
        assert 'contenido' in msg or 'Formato' in msg


def test_anonymous_cannot_access_files(client):
    resp = client.get('/files/anything.pdf')
    # login_required redirige a login (302) o 401
    assert resp.status_code in (302, 401, 403)


def test_authenticated_can_access_own_file(app, client, login_as):
    import os
    with app.app_context():
        root = app.config['UPLOAD_FOLDER']
        os.makedirs(root, exist_ok=True)
        os.makedirs(os.path.join(root, 'fea'), exist_ok=True)
        target = os.path.join(root, 'fea', 'testfile.pdf')
        with open(target, 'wb') as f:
            f.write(b'%PDF-1.4 test')
    login_as('AUDITOR')
    resp = client.get('/files/fea/testfile.pdf')
    assert resp.status_code == 200


def test_upload_folder_outside_static(app):
    with app.app_context():
        folder = os.path.abspath(app.config['UPLOAD_FOLDER'])
        assert 'static' not in folder.split(os.sep)
