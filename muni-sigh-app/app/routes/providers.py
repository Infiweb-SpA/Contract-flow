# -*- coding: utf-8 -*-
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from werkzeug.utils import secure_filename
from datetime import datetime, date
import os

from app import db
from app.auth.utils import login_required, role_required, get_current_user
from app.models.provider import ServiceProvider, ProviderDocument, ProviderDocumentType, EXPRESS_KIT
from app.models.user import User

providers_bp = Blueprint('providers', __name__, url_prefix='/providers')


def _folder_status(provider):
    docs = ProviderDocument.query.filter_by(provider_id=provider.id).all()
    by_type = {d.doc_type: d for d in docs}
    verified = [d for d in docs if d.status == 'VERIFICADO']
    express_ok = all(by_type.get(t) and by_type[t].status == 'VERIFICADO' for t in EXPRESS_KIT)
    return {
        'total': len(docs),
        'verified': len(verified),
        'express_ok': express_ok,
        'docs': docs,
        'by_type': by_type,
    }


@providers_bp.route('/antecedentes')
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
def antecedentes_list():
    providers = ServiceProvider.query.order_by(ServiceProvider.paternal_last_name).all()
    statuses = {p.id: _folder_status(p) for p in providers}
    return render_template('providers/antecedentes_list.html', providers=providers, statuses=statuses)


@providers_bp.route('/<int:provider_id>/antecedentes')
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
def antecedentes_folder(provider_id):
    provider = ServiceProvider.query.get_or_404(provider_id)
    status = _folder_status(provider)
    doc_types = ProviderDocumentType.query.filter_by(is_active=1).order_by(ProviderDocumentType.code).all()
    return render_template('providers/antecedentes_folder.html', provider=provider, status=status, doc_types=doc_types)


@providers_bp.route('/<int:provider_id>/antecedentes/upload', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def antecedentes_upload(provider_id):
    provider = ServiceProvider.query.get_or_404(provider_id)
    current_user = get_current_user()
    if not (current_user and current_user.has_permission('write_provider_documents')):
        flash('Sin permiso para subir documentos.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    doc_type = (request.form.get('doc_type') or '').strip()
    issue_date_str = request.form.get('issue_date')
    expiry_date_str = request.form.get('expiry_date')
    notes = (request.form.get('notes') or '').strip()

    if 'file' not in request.files or request.files['file'].filename == '':
        flash('Debe seleccionar un archivo.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    file = request.files['file']
    if not (file.filename.rsplit('.', 1)[-1].lower() in ('pdf', 'jpg', 'jpeg', 'png')):
        flash('Formato no permitido (PDF/JPG/PNG).', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    filename = secure_filename(f"prov{provider_id}_{doc_type}_{file.filename}")
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    doc = ProviderDocument(
        provider_id=provider.id,
        doc_type=doc_type,
        file_path='uploads/' + filename,
        original_filename=file.filename,
        issue_date=datetime.strptime(issue_date_str, '%Y-%m-%d').date() if issue_date_str else None,
        expiry_date=datetime.strptime(expiry_date_str, '%Y-%m-%d').date() if expiry_date_str else None,
        status='PENDIENTE',
        notes=notes or None,
    )
    db.session.add(doc)
    db.session.commit()

    from app.services.audit_service import log_action
    log_action('PROVIDER_DOC_UPLOADED', 'service_provider', provider.id, {'doc_type': doc_type, 'file': filename})
    flash('Documento subido correctamente.', 'success')
    return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))


@providers_bp.route('/documents/<int:doc_id>/verify', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def antecedentes_verify(doc_id):
    doc = ProviderDocument.query.get_or_404(doc_id)
    current_user = get_current_user()
    if not (current_user and current_user.has_permission('verify_provider_documents')):
        flash('Sin permiso para verificar documentos.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=doc.provider_id))

    action = (request.form.get('action') or '').strip().upper()
    notes = (request.form.get('notes') or '').strip()
    if action == 'VERIFICAR':
        doc.status = 'VERIFICADO'
    elif action == 'RECHAZAR':
        doc.status = 'RECHAZADO'
    else:
        flash('Acción inválida.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=doc.provider_id))
    doc.verified_by_user_id = current_user.id
    doc.verified_at = datetime.utcnow()
    if notes:
        doc.notes = notes
    db.session.commit()

    from app.services.audit_service import log_action
    log_action('PROVIDER_DOC_VERIFIED' if action == 'VERIFICAR' else 'PROVIDER_DOC_REJECTED',
               'provider_document', doc.id, {'status': doc.status})
    flash(f'Documento {doc.status.lower()}.', 'success')
    return redirect(url_for('providers.antecedentes_folder', provider_id=doc.provider_id))


@providers_bp.route('/documents/<int:doc_id>/delete', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def antecedentes_delete(doc_id):
    doc = ProviderDocument.query.get_or_404(doc_id)
    pid = doc.provider_id
    try:
        if doc.file_path and os.path.exists(doc.file_path):
            os.remove(doc.file_path)
    except Exception:
        pass
    db.session.delete(doc)
    db.session.commit()
    flash('Documento eliminado.', 'success')
    return redirect(url_for('providers.antecedentes_folder', provider_id=pid))
