# app/auth/routes.py
from flask import Blueprint, render_template, redirect, url_for, flash, request, session, current_app
from app import db
from app.models.user import User
from app.auth.forms import LoginForm, ChangePasswordForm, ChangeEmailForm, ConfirmEmailForm
from app.auth.utils import login_required, get_current_user
from app.services.otp_service import request_otp, verify_otp

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard.index'))

    form = LoginForm()
    if form.validate_on_submit():
        identifier = form.rut_or_email.data.strip()
        password = form.password.data

        # Búsqueda por RUT o Email
        user = User.query.filter(
            (User.rut == identifier) | (User.email == identifier)
        ).first()

        if user and user.check_password(password):
            if user.is_active != 1:
                flash('Su cuenta se encuentra desactivada. Contacte al administrador.', 'danger')
                return redirect(url_for('auth.login'))

            # Guardar datos en la sesión Flask
            session.clear()
            session['user_id'] = user.id
            session['user_name'] = user.full_name
            session['user_role'] = user.role
            session['user_rut'] = user.rut

            flash(f'Bienvenido(a) al sistema, {user.first_name}.', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard.index'))
        else:
            flash('Credenciales inválidas. Verifique su RUT/Correo y contraseña.', 'danger')

    return render_template('auth/login.html', form=form)


@auth_bp.route('/logout')
def logout():
    session.clear()
    flash('Ha cerrado sesión correctamente.', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = get_current_user()
    password_form = ChangePasswordForm()
    email_form = ChangeEmailForm()
    confirm_form = ConfirmEmailForm()
    return render_template('auth/profile.html', user=user,
                           password_form=password_form, email_form=email_form,
                           confirm_form=confirm_form,
                           pending_email=session.get('pending_email'))


@auth_bp.route('/profile/notifications', methods=['POST'])
@login_required
def profile_notifications():
    user = get_current_user()
    enabled = request.form.get('receive_email_notifications') == '1'
    user.receive_email_notifications = 1 if enabled else 0
    db.session.commit()
    flash('Preferencia de notificaciones actualizada.', 'success')
    return redirect(url_for('auth.profile'))


@auth_bp.route('/profile/change-password', methods=['POST'])
@login_required
def change_password():
    user = get_current_user()
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not user.check_password(form.current_password.data):
            flash('La contraseña actual es incorrecta.', 'danger')
            return redirect(url_for('auth.profile'))
        if form.current_password.data == form.new_password.data:
            flash('La nueva contraseña no puede ser igual a la actual.', 'warning')
            return redirect(url_for('auth.profile'))
        user.set_password(form.new_password.data)
        db.session.commit()
        try:
            from app.services.audit_service import log_action
            log_action('USER_PASSWORD_CHANGE', 'user', user.id,
                       {'user_id': user.id})
        except Exception:
            pass
        flash('Contraseña actualizada correctamente.', 'success')
    else:
        for field, errors in form.errors.items():
            for err in errors:
                flash(err, 'danger')
    return redirect(url_for('auth.profile'))


@auth_bp.route('/profile/change-email', methods=['POST'])
@login_required
def change_email():
    """Paso 1: enviar un OTP al NEW email; el cambio no se aplica todavía."""
    user = get_current_user()
    form = ChangeEmailForm()
    if form.validate_on_submit():
        if not user.check_password(form.current_password.data):
            flash('La contraseña actual es incorrecta.', 'danger')
            return redirect(url_for('auth.profile'))
        new_email = form.new_email.data.strip().lower()
        if new_email == (user.email or '').lower():
            flash('El nuevo correo es igual al actual.', 'warning')
            return redirect(url_for('auth.profile'))
        if User.query.filter(User.email == new_email, User.id != user.id).first():
            flash('Ya existe un usuario con ese correo electrónico.', 'danger')
            return redirect(url_for('auth.profile'))

        request_uuid, code = request_otp(
            email=new_email,
            purpose='EMAIL_CHANGE',
            entity_type='user',
            entity_id=user.id,
            signer_kind='USER',
            created_by_user_id=user.id,
            purpose_label='verificación de correo electrónico',
        )
        if not request_uuid:
            flash('No se pudo enviar el código. Intente nuevamente en unos minutos.', 'danger')
            return redirect(url_for('auth.profile'))

        session['pending_email'] = new_email
        session['pending_email_request_uuid'] = request_uuid
        flash(f'Enviamos un código de verificación a {new_email}. Ingréselo abajo para confirmar el cambio.', 'success')
        if code and current_app.debug and not current_app.config.get('RESEND_API_KEY'):
            flash(f'[DESARROLLO] Código: {code}', 'info')
    else:
        for field, errors in form.errors.items():
            for err in errors:
                flash(err, 'danger')
    return redirect(url_for('auth.profile'))


@auth_bp.route('/profile/change-email/resend', methods=['POST'])
@login_required
def resend_email_code():
    """Reenvía el OTP al correo pendiente (respeta el rate limiting)."""
    user = get_current_user()
    pending_email = session.get('pending_email')
    if not pending_email:
        flash('No hay un cambio de correo pendiente.', 'warning')
        return redirect(url_for('auth.profile'))
    request_uuid, code = request_otp(
        email=pending_email,
        purpose='EMAIL_CHANGE',
        entity_type='user',
        entity_id=user.id,
        signer_kind='USER',
        created_by_user_id=user.id,
        purpose_label='verificación de correo electrónico',
    )
    if not request_uuid:
        flash('No se pudo reenviar el código. Intente nuevamente en unos minutos.', 'danger')
        return redirect(url_for('auth.profile'))
    session['pending_email_request_uuid'] = request_uuid
    flash('Código reenviado.', 'success')
    if code and current_app.debug and not current_app.config.get('RESEND_API_KEY'):
        flash(f'[DESARROLLO] Código: {code}', 'info')
    return redirect(url_for('auth.profile'))


@auth_bp.route('/profile/confirm-email', methods=['POST'])
@login_required
def confirm_email():
    """Paso 2: validar el OTP y recién entonces aplicar el cambio."""
    user = get_current_user()
    form = ConfirmEmailForm()
    pending_email = session.get('pending_email')
    request_uuid = session.get('pending_email_request_uuid')
    if not form.validate_on_submit():
        for field, errors in form.errors.items():
            for err in errors:
                flash(err, 'danger')
        return redirect(url_for('auth.profile'))
    if not pending_email or not request_uuid:
        flash('No hay un cambio de correo pendiente.', 'warning')
        return redirect(url_for('auth.profile'))

    ok, vc, err = verify_otp(request_uuid, form.otp_code.data.strip())
    if not ok:
        flash(err or 'Código inválido.', 'danger')
        return redirect(url_for('auth.profile'))
    if (not vc or vc.purpose != 'EMAIL_CHANGE' or vc.entity_type != 'user' or
            vc.entity_id != user.id or (vc.email or '').lower() != pending_email):
        flash('El código no corresponde al cambio de correo solicitado.', 'danger')
        return redirect(url_for('auth.profile'))
    if User.query.filter(User.email == pending_email, User.id != user.id).first():
        flash('El correo ya está en uso por otro usuario.', 'danger')
        return redirect(url_for('auth.profile'))

    old_email = user.email
    user.email = pending_email
    db.session.commit()
    try:
        from app.services.audit_service import log_action
        log_action('USER_EMAIL_CHANGE', 'user', user.id,
                   {'from': old_email, 'to': pending_email, 'verified_by_otp': True})
    except Exception:
        pass
    session.pop('pending_email', None)
    session.pop('pending_email_request_uuid', None)
    flash('Correo electrónico verificado y actualizado correctamente.', 'success')
    return redirect(url_for('auth.profile'))