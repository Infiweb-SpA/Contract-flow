# -*- coding: utf-8 -*-
"""Servicio autenticado de archivos privados (P0 seguridad)."""
import os

from flask import Blueprint, current_app, abort, send_file, g

from app.auth.utils import login_required, get_current_user
from app.services.file_storage import resolve_path

files_bp = Blueprint('files', __name__)


def _can_access(relpath, user):
    """Regla de acceso por prefijo de ruta."""
    if not user:
        return False
    # Roles con permisos amplios.
    if user.role in ('SUPERADMIN',):
        return True
    has_view = user.has_permission('view_contract')
    has_prov = user.has_permission('write_provider_documents') or user.has_permission('verify_provider_documents')
    has_budget = user.has_permission('write_budget')
    if relpath.startswith('provider_docs/'):
        return has_view or has_prov
    if relpath.startswith('cdp/'):
        return has_view or has_budget
    # fea/, ext/, ocr/, default -> requiere view_contract
    return has_view


@files_bp.route('/files/<path:relpath>')
@login_required
def serve(relpath):
    user = get_current_user()
    if not _can_access(relpath, user):
        abort(403)
    full = resolve_path(relpath)
    if not full or not os.path.isfile(full):
        abort(404)
    # Evitar caché compartida entre usuarios.
    response = send_file(full, as_attachment=False)
    response.headers['Cache-Control'] = 'private, no-store'
    return response
