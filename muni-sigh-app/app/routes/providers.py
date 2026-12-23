# -*- coding: utf-8 -*-
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from werkzeug.utils import secure_filename
from datetime import datetime, date
import os

from app import db
from app.auth.utils import login_required, role_required, module_required, get_current_user
from app.models.provider import (
    ServiceProvider, ProviderDocument, ProviderDocumentType, EXPRESS_KIT,
    DOC_CATEGORY_LABELS, DOC_CATEGORY_ORDER,
)
from app.models.user import User

providers_bp = Blueprint('providers', __name__, url_prefix='/providers')


def _folder_status(provider):
    docs = ProviderDocument.query.filter_by(provider_id=provider.id).all()
    by_type = {d.doc_type: d for d in docs}
    verified = [d for d in docs if d.status == 'VERIFICADO']
    # Kit mínimo: usar flag en BD si existe; fallback al set hardcodeado
    required_codes = [dt.code for dt in ProviderDocumentType.query.filter_by(is_active=1, is_required_express=1).all()]
    if not required_codes:
        required_codes = list(EXPRESS_KIT)
    missing = [t for t in required_codes if not (by_type.get(t) and by_type[t].status == 'VERIFICADO')]
    express_ok = (len(missing) == 0)
    return {
        'total': len(docs),
        'verified': len(verified),
        'express_ok': express_ok,
        'missing': missing,
        'docs': docs,
        'by_type': by_type,
    }


@providers_bp.route('/antecedentes')
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
@module_required('antecedentes', 1)
def antecedentes_list():
    providers = ServiceProvider.query.order_by(ServiceProvider.paternal_last_name).all()
    statuses = {p.id: _folder_status(p) for p in providers}
    return render_template('providers/antecedentes_list.html', providers=providers, statuses=statuses)


def _provider_payload(existing=None):
    """Valida el formulario de prestador y devuelve los valores a guardar."""
    from app.routes.contract_builder import _validate_rut_cl

    rut = (request.form.get('rut') or '').strip()
    first_name = (request.form.get('first_name') or '').strip()
    paternal_last_name = (request.form.get('paternal_last_name') or '').strip()
    maternal_last_name = (request.form.get('maternal_last_name') or '').strip()
    email = (request.form.get('email') or '').strip()

    if not _validate_rut_cl(rut):
        raise ValueError('El RUT ingresado no es válido.')
    if not first_name or not paternal_last_name:
        raise ValueError('Nombres y apellido paterno son obligatorios.')
    if not email or '@' not in email:
        raise ValueError('El correo del prestador es obligatorio para la firma OTP.')
    duplicate = ServiceProvider.query.filter_by(rut=rut).first()
    if duplicate and (existing is None or duplicate.id != existing.id):
        raise ValueError('El RUT ingresado ya se encuentra registrado.')

    birth_date = None
    birth_date_str = (request.form.get('birth_date') or '').strip()
    if birth_date_str:
        try:
            birth_date = datetime.strptime(birth_date_str, '%Y-%m-%d').date()
        except ValueError:
            raise ValueError('La fecha de nacimiento no es válida.')

    return {
        'rut': rut,
        'first_name': first_name,
        'paternal_last_name': paternal_last_name,
        'maternal_last_name': maternal_last_name or None,
        'email': email,
        'phone': (request.form.get('phone') or '').strip() or None,
        'address': (request.form.get('address') or '').strip() or None,
        'comuna': (request.form.get('comuna') or '').strip() or None,
        'profession_or_trade': (request.form.get('profession_or_trade') or '').strip() or None,
        'nationality': (request.form.get('nationality') or '').strip() or 'Chilena',
        'civil_status': (request.form.get('civil_status') or '').strip() or None,
        'birth_date': birth_date,
        'bank_name': (request.form.get('bank_name') or '').strip() or None,
        'account_type': (request.form.get('account_type') or '').strip() or None,
        'account_number': (request.form.get('account_number') or '').strip() or None,
    }


def _provider_form_data(provider):
    return {
        'rut': provider.rut or '',
        'first_name': provider.first_name or '',
        'paternal_last_name': provider.paternal_last_name or '',
        'maternal_last_name': provider.maternal_last_name or '',
        'email': provider.email or '',
        'phone': provider.phone or '',
        'address': provider.address or '',
        'comuna': provider.comuna or '',
        'profession_or_trade': provider.profession_or_trade or '',
        'nationality': provider.nationality or 'Chilena',
        'civil_status': provider.civil_status or '',
        'birth_date': provider.birth_date.strftime('%Y-%m-%d') if provider.birth_date else '',
        'bank_name': provider.bank_name or '',
        'account_type': provider.account_type or '',
        'account_number': provider.account_number or '',
    }


@providers_bp.route('/nuevo', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('antecedentes', 2)
def provider_create():
    """Registra un nuevo prestador desde el módulo de Antecedentes.

    Los datos quedan disponibles automáticamente en el selector y autocompletado
    del formulario de creación de contratos.
    """
    form_data = {}
    if request.method == 'POST':
        form_data = request.form.to_dict()
        try:
            values = _provider_payload()
            provider = ServiceProvider(**values)
            db.session.add(provider)
            db.session.commit()

            from app.services.audit_service import log_action
            log_action('PROVIDER_CREATE', 'service_provider', provider.id,
                       {'rut': provider.rut, 'origen': 'antecedentes'})
            flash('Prestador registrado correctamente. Ya puede cargar sus documentos.', 'success')
            return redirect(url_for('providers.antecedentes_folder', provider_id=provider.id))
        except Exception as e:
            db.session.rollback()
            flash('No se pudo registrar el prestador: {}'.format(e), 'danger')

    return render_template('providers/provider_form.html', form_data=form_data, provider=None)


@providers_bp.route('/<int:provider_id>/editar', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('antecedentes', 2)
def provider_edit(provider_id):
    """Edita los datos de registro de un prestador desde su carpeta de Antecedentes."""
    provider = ServiceProvider.query.get_or_404(provider_id)
    form_data = _provider_form_data(provider)
    if request.method == 'POST':
        form_data = request.form.to_dict()
        try:
            values = _provider_payload(existing=provider)
            for field, value in values.items():
                setattr(provider, field, value)
            db.session.commit()

            from app.services.audit_service import log_action
            log_action('PROVIDER_UPDATE', 'service_provider', provider.id,
                       {'rut': provider.rut, 'origen': 'antecedentes'})
            flash('Datos del prestador actualizados correctamente.', 'success')
            return redirect(url_for('providers.antecedentes_folder', provider_id=provider.id))
        except Exception as e:
            db.session.rollback()
            flash('No se pudo actualizar el prestador: {}'.format(e), 'danger')

    return render_template('providers/provider_form.html', form_data=form_data, provider=provider)

@providers_bp.route('/<int:provider_id>/antecedentes')
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
@module_required('antecedentes', 1)
def antecedentes_folder(provider_id):
    provider = ServiceProvider.query.get_or_404(provider_id)
    status = _folder_status(provider)
    doc_types = ProviderDocumentType.query.filter_by(is_active=1).order_by(
        ProviderDocumentType.sort_order.asc(), ProviderDocumentType.code.asc()
    ).all()
    # Agrupar por categoría para el checklist
    grouped = []
    seen = set()
    for cat in DOC_CATEGORY_ORDER:
        items = [dt for dt in doc_types if (dt.category or 'OTRO') == cat]
        if items:
            grouped.append({'key': cat, 'label': DOC_CATEGORY_LABELS.get(cat, cat), 'docs': items})
            seen.add(cat)
    # Cualquier categoría no prevista
    for dt in doc_types:
        cat = dt.category or 'OTRO'
        if cat not in seen:
            grouped.append({'key': cat, 'label': DOC_CATEGORY_LABELS.get(cat, cat),
                            'docs': [x for x in doc_types if (x.category or 'OTRO') == cat]})
            seen.add(cat)

    # Documentos disponibles para subir: se excluyen los ya verificados y vigentes.
    # Un verificado vencido sigue disponible para cargar su renovación.
    today_date = date.today()

    def _already_verified(dt):
        d = status['by_type'].get(dt.code)
        if not d or d.status != 'VERIFICADO':
            return False
        if d.expiry_date and d.expiry_date < today_date:
            return False
        return True

    uploadable_grouped = []
    for group in grouped:
        available = [dt for dt in group['docs'] if not _already_verified(dt)]
        if available:
            uploadable_grouped.append({'key': group['key'], 'label': group['label'], 'docs': available})

    doc_types_meta = {
        dt.code: {
            'label': dt.label,
            'has_issue_date': bool(dt.has_issue_date),
            'has_expiry_date': bool(dt.has_expiry_date),
        }
        for dt in doc_types
    }
    return render_template(
        'providers/antecedentes_folder.html',
        provider=provider,
        status=status,
        doc_types=doc_types,
        grouped_doc_types=grouped,
        uploadable_grouped=uploadable_grouped,
        doc_types_meta=doc_types_meta,
        today=today_date,
    )


@providers_bp.route('/<int:provider_id>/antecedentes/upload', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('antecedentes', 2)
def antecedentes_upload(provider_id):
    provider = ServiceProvider.query.get_or_404(provider_id)
    current_user = get_current_user()
    if not (current_user and current_user.has_permission('write_provider_documents')):
        flash('Sin permiso para subir documentos.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    doc_type = (request.form.get('doc_type') or '').strip()
    issue_date_str = (request.form.get('issue_date') or '').strip()
    expiry_date_str = (request.form.get('expiry_date') or '').strip()
    notes = (request.form.get('notes') or '').strip()

    if 'file' not in request.files or request.files['file'].filename == '':
        flash('Debe seleccionar un archivo.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    dt = ProviderDocumentType.query.filter_by(code=doc_type, is_active=1).first()
    if not dt:
        flash('Tipo de documento inválido.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    # No permitir subir si ya existe verificado y vigente (vencido sí admite renovación)
    _today = date.today()
    _verified = ProviderDocument.query.filter_by(
        provider_id=provider.id, doc_type=doc_type, status='VERIFICADO'
    ).all()
    if any(not (d.expiry_date and d.expiry_date < _today) for d in _verified):
        flash('Este documento ya está verificado para este prestador.', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    # Respetar política de fechas por tipo (si no aplica, se ignora)
    if not dt.has_issue_date:
        issue_date_str = ''
    if not dt.has_expiry_date:
        expiry_date_str = ''

    file = request.files['file']
    from app.services.file_storage import save_upload, validate_upload
    ok, msg, _ = validate_upload(file)
    if not ok:
        flash(msg or 'Formato no permitido (PDF/JPG/PNG).', 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    try:
        relpath = save_upload(file, 'provider_docs', prefix='prov{}_{}'.format(provider_id, doc_type))
    except ValueError as e:
        flash(str(e), 'danger')
        return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))

    doc = ProviderDocument(
        provider_id=provider.id,
        doc_type=doc_type,
        file_path=relpath,
        original_filename=file.filename,
        issue_date=datetime.strptime(issue_date_str, '%Y-%m-%d').date() if issue_date_str else None,
        expiry_date=datetime.strptime(expiry_date_str, '%Y-%m-%d').date() if expiry_date_str else None,
        status='PENDIENTE',
        notes=notes or None,
    )
    db.session.add(doc)
    db.session.commit()

    from app.services.audit_service import log_action
    log_action('PROVIDER_DOC_UPLOADED', 'service_provider', provider.id, {'doc_type': doc_type, 'file': file.filename})
    flash('Documento subido correctamente.', 'success')
    return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))


@providers_bp.route('/documents/<int:doc_id>/verify', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('antecedentes', 2)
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
    # actualizar flag carpeta_pendiente
    try:
        provider = ServiceProvider.query.get(doc.provider_id)
        st = _folder_status(provider)
        provider.carpeta_pendiente = 0 if st['express_ok'] else 1
        db.session.commit()
    except Exception:
        pass

    from app.services.audit_service import log_action
    log_action('PROVIDER_DOC_VERIFIED' if action == 'VERIFICAR' else 'PROVIDER_DOC_REJECTED',
               'provider_document', doc.id, {'status': doc.status})
    flash(f'Documento {doc.status.lower()}.', 'success')
    return redirect(url_for('providers.antecedentes_folder', provider_id=doc.provider_id))


@providers_bp.route('/documents/<int:doc_id>/delete', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('antecedentes', 2)
def antecedentes_delete(doc_id):
    doc = ProviderDocument.query.get_or_404(doc_id)
    pid = doc.provider_id
    try:
        from app.services.file_storage import resolve_path
        full = resolve_path(doc.file_path)
        if full and os.path.exists(full):
            os.remove(full)
    except Exception:
        pass
    db.session.delete(doc)
    db.session.commit()
    flash('Documento eliminado.', 'success')
    return redirect(url_for('providers.antecedentes_folder', provider_id=pid))


@providers_bp.route('/<int:provider_id>/antecedentes/dj-inhabilidades', methods=['GET'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
@module_required('antecedentes', 1)
def generar_dj_inhabilidades(provider_id):
    provider = ServiceProvider.query.get_or_404(provider_id)
    from flask import render_template, make_response
    from xhtml2pdf import pisa
    import io
    from datetime import date
    html = render_template('providers/dj_inhabilidades.html', provider=provider, fecha=date.today().strftime('%d/%m/%Y'))
    buf = io.BytesIO()
    pisa.CreatePDF(html, dest=buf)
    buf.seek(0)
    resp = make_response(buf.read())
    resp.headers['Content-Type'] = 'application/pdf'
    resp.headers['Content-Disposition'] = f'attachment; filename="DJ_Inhabilidades_{provider.rut}.pdf"'
    return resp


@providers_bp.route('/<int:provider_id>/antecedentes/alertas-vencimiento', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('antecedentes', 2)
def alertas_vencimiento(provider_id):
    provider = ServiceProvider.query.get_or_404(provider_id)
    status = _folder_status(provider)
    vencidos = []
    proximos = []
    today = date.today() if False else __import__('datetime').date.today()
    for d in status['docs']:
        if d.expiry_date:
            delta = (d.expiry_date - today).days
            if delta < 0:
                vencidos.append(d)
                if d.status != 'VENCIDO':
                    d.status = 'VENCIDO'
            elif delta <= 30:
                proximos.append(d)
    db.session.commit()
    # enviar correo de alerta al admin
    try:
        from app.services.email_service import send_email
        from app.models.user import User
        admins = User.query.filter(User.role.in_(['ADMIN_RRHH', 'SUPERADMIN']), User.is_active == True).all()
        for u in admins:
            if u.email:
                body = f"Alertas de vencimiento para {provider.full_name} ({provider.rut}):\n"
                if vencidos:
                    body += "VENCIDOS: " + ", ".join(d.doc_type for d in vencidos) + "\n"
                if proximos:
                    body += "Próximos a vencer (<=30 días): " + ", ".join(d.doc_type for d in proximos) + "\n"
                send_email(u.email, f"Alerta vencimiento antecedentes - {provider.full_name}", body)
    except Exception:
        pass
    flash(f"Alertas procesadas: {len(vencidos)} vencidos, {len(proximos)} próximos.", 'info')
    return redirect(url_for('providers.antecedentes_folder', provider_id=provider_id))
