# -*- coding: utf-8 -*-
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from datetime import datetime, date
from werkzeug.utils import secure_filename
import os
import re

from app import db
from app.auth.utils import login_required, role_required, module_required, get_current_user
from app.models.user import Department, User
from app.models.requerimiento import Requerimiento
from app.models.budget import BudgetCertificate
from app.models.bolsa import BolsaPresupuestaria
from app.models.contract import Contract, ContractSignature
from app.models.visacion import Visacion, VisacionStage
from app.models.subrogation import TemporarySubrogation
from app.models.provider import ProviderDocument
from app.models.siaper import SiaperRegistration
from app.models.distribution import ContractDistribution
from app.services.siaper_service import plazo_15_dias_habiles
from app.services.audit_service import log_action
from app.services.budget_service import estado_bolsa, current_year, cdp_gate_enabled, contract_has_cdp

expediente_bp = Blueprint('expediente', __name__, url_prefix='/expediente')


# =============================================================================
# REQUERIMIENTOS
# =============================================================================
@expediente_bp.route('/requerimientos')
@login_required
@role_required('JEFE_DEPTO', 'ADMIN_RRHH', 'FINANZAS_CONTROL', 'ALCALDE', 'SUPERADMIN')
@module_required('requerimientos', 1)
def requerimientos_list():
    items = Requerimiento.query.order_by(Requerimiento.created_at.desc()).all()
    return render_template('expediente/requerimientos_list.html', requerimientos=items)


@expediente_bp.route('/requerimientos/nuevo', methods=['GET', 'POST'])
@login_required
@role_required('JEFE_DEPTO', 'ADMIN_RRHH', 'SUPERADMIN')
@module_required('requerimientos', 2)
def requerimiento_create():
    if request.method == 'POST':
        try:
            department_id = request.form.get('department_id') or None
            cometido = (request.form.get('cometido') or '').strip()
            perfil_requerido = (request.form.get('perfil_requerido') or '').strip()
            plazo = (request.form.get('plazo') or '').strip()
            monto_raw = (request.form.get('monto_estimado') or '').strip()
            monto_estimado = float(re.sub(r'\D', '', monto_raw)) if monto_raw else None
            tipo_monto = (request.form.get('tipo_monto') or '').strip() or None
            duracion = (request.form.get('duracion') or '').strip() or None
            justificacion = (request.form.get('justificacion') or '').strip()
            decreto_delegacion = (request.form.get('decreto_delegacion') or '').strip() or None

            # Normalizar relación Duración <-> Plazo (meses)
            plazos_validos = {f"{i} {'mes' if i == 1 else 'meses'}" for i in range(1, 13)}
            if duracion == 'Semestral':
                plazo = '6 meses'
            elif duracion == 'Anual':
                plazo = '12 meses'
            elif duracion == 'Mensual':
                if plazo not in plazos_validos:
                    flash('Selecciona el plazo en meses para una duración mensual (1 a 12 meses).', 'danger')
                    raise ValueError('plazo')
            else:
                # Sin duración definida: aceptar plazo solo si es válido
                if plazo and plazo not in plazos_validos:
                    plazo = None

            if not cometido:
                flash('El cometido es obligatorio.', 'danger')
                raise ValueError('cometido')

            current_user = get_current_user()
            r = Requerimiento(
                department_id=int(department_id) if department_id else None,
                solicitado_por=current_user.id if current_user else None,
                cometido=cometido,
                perfil_requerido=perfil_requerido or None,
                plazo=plazo or None,
                monto_estimado=monto_estimado,
                tipo_monto=tipo_monto,
                duracion=duracion,
                justificacion=justificacion or None,
                decreto_delegacion=decreto_delegacion,
                estado='SOLICITADO',
            )
            db.session.add(r)
            db.session.commit()

            log_action('REQUERIMIENTO_CREATE', 'requerimiento', r.id, {
                'department_id': department_id,
                'monto_estimado': monto_estimado,
                'tipo_monto': tipo_monto,
                'duracion': duracion,
                'plazo': plazo,
            })
            flash('Requerimiento creado correctamente.', 'success')
            return redirect(url_for('expediente.requerimiento_detail', req_id=r.id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error al crear requerimiento: {str(e)}', 'danger')

    departments = Department.query.filter_by(is_active=1).all()
    return render_template('expediente/requerimiento_form.html', departments=departments)


@expediente_bp.route('/requerimientos/<int:req_id>')
@login_required
@role_required('JEFE_DEPTO', 'ADMIN_RRHH', 'FINANZAS_CONTROL', 'ALCALDE', 'SUPERADMIN')
@module_required('requerimientos', 1)
def requerimiento_detail(req_id):
    r = Requerimiento.query.get_or_404(req_id)
    cdps = BudgetCertificate.query.filter_by(requerimiento_id=r.id).order_by(BudgetCertificate.created_at.desc()).all()
    contracts = Contract.query.filter_by(requerimiento_id=r.id).all() if hasattr(Contract, 'requerimiento_id') else []
    return render_template('expediente/requerimiento_detail.html',
                           requerimiento=r, cdps=cdps, contracts=contracts)


@expediente_bp.route('/requerimientos/<int:req_id>/autorizar', methods=['POST'])
@login_required
@role_required('ALCALDE', 'ADMIN_RRHH', 'SUPERADMIN')
@module_required('requerimientos', 2)
def requerimiento_autorizar(req_id):
    r = Requerimiento.query.get_or_404(req_id)
    current_user = get_current_user()
    if r.estado != 'SOLICITADO':
        flash('El requerimiento no está en estado SOLICITADO.', 'warning')
        return redirect(url_for('expediente.requerimiento_detail', req_id=req_id))
    r.estado = 'AUTORIZADO'
    r.autorizado_por = current_user.id if current_user else None
    r.fecha_autorizacion = datetime.utcnow()
    observaciones = (request.form.get('observaciones') or '').strip()
    r.observaciones = observaciones or None
    db.session.commit()
    log_action('REQUERIMIENTO_AUTORIZADO', 'requerimiento', r.id, {
        'autorizado_por': r.autorizado_por,
        'decreto_delegacion': r.decreto_delegacion,
        'observaciones': r.observaciones,
    })
    flash('Requerimiento autorizado.', 'success')
    return redirect(url_for('expediente.requerimiento_detail', req_id=req_id))


@expediente_bp.route('/requerimientos/<int:req_id>/rechazar', methods=['POST'])
@login_required
@role_required('ALCALDE', 'ADMIN_RRHH', 'SUPERADMIN')
@module_required('requerimientos', 2)
def requerimiento_rechazar(req_id):
    r = Requerimiento.query.get_or_404(req_id)
    if r.estado != 'SOLICITADO':
        flash('El requerimiento no está en estado SOLICITADO.', 'warning')
        return redirect(url_for('expediente.requerimiento_detail', req_id=req_id))
    observaciones = (request.form.get('observaciones') or '').strip()
    if not observaciones:
        flash('Debe indicar el motivo del rechazo en las observaciones.', 'danger')
        return redirect(url_for('expediente.requerimiento_detail', req_id=req_id))
    r.estado = 'RECHAZADO'
    r.autorizado_por = get_current_user().id if get_current_user() else None
    r.fecha_autorizacion = datetime.utcnow()
    r.observaciones = observaciones
    db.session.commit()
    log_action('REQUERIMIENTO_RECHAZADO', 'requerimiento', r.id, {'motivo': observaciones})
    flash('Requerimiento rechazado.', 'danger')
    return redirect(url_for('expediente.requerimiento_detail', req_id=req_id))


# =============================================================================
# BOLSA PRESUPUESTARIA (DAF define el monto anual)
# =============================================================================
@expediente_bp.route('/presupuesto', methods=['GET', 'POST'])
@login_required
@role_required('FINANZAS_CONTROL', 'ADMIN_RRHH', 'ALCALDE', 'SUPERADMIN')
@module_required('presupuesto', 1)
def presupuesto():
    current_user = get_current_user()
    can_manage = bool(current_user and current_user.module_level('presupuesto') >= 2)
    form_data = {}

    if request.method == 'POST':
        form_data = request.form.to_dict()
        if not can_manage:
            flash('Solo Finanzas (DAF) puede definir la bolsa presupuestaria.', 'danger')
            return redirect(url_for('expediente.presupuesto'))
        try:
            anio = int(request.form.get('anio') or current_year())
            monto_raw = (request.form.get('monto_total') or '').strip()
            gasto_raw = (request.form.get('gasto_remuneraciones_planta') or '').strip()
            notas = (request.form.get('notas') or '').strip() or None

            if not gasto_raw:
                raise ValueError('El gasto anual en remuneraciones del personal de planta es obligatorio.')
            # El formulario formatea los montos con puntos de miles; se normalizan.
            def _numero(s):
                return float(re.sub(r'\D', '', s) or 0)
            gasto = _numero(gasto_raw)
            # El monto total se autocompleta con el tope legal (10% del gasto)
            # cuando el formulario no lo envía explícitamente.
            monto_total = _numero(monto_raw) if monto_raw else gasto * 0.10
            if monto_total <= 0:
                raise ValueError('El monto total de honorarios debe ser mayor a 0.')
            if gasto <= 0:
                raise ValueError('El gasto en remuneraciones de planta debe ser mayor a 0.')

            bolsa = BolsaPresupuestaria.query.filter_by(anio=anio).first()
            creada = bolsa is None
            if creada:
                bolsa = BolsaPresupuestaria(anio=anio)
                db.session.add(bolsa)
            bolsa.monto_total = monto_total
            bolsa.gasto_remuneraciones_planta = gasto
            bolsa.notas = notas
            bolsa.definido_por_user_id = current_user.id if current_user else None
            db.session.commit()

            log_action('BOLSA_PRESUPUESTARIA_UPDATE', 'bolsa_presupuestaria', bolsa.id, {
                'anio': anio,
                'monto_total': monto_total,
                'gasto_remuneraciones_planta': gasto,
                'creada': creada,
            })
            flash('Bolsa presupuestaria {} guardada correctamente.'.format(anio), 'success')
            return redirect(url_for('expediente.presupuesto', anio=anio))
        except (ValueError, TypeError) as e:
            db.session.rollback()
            flash('Error al guardar la bolsa: {}'.format(e), 'danger')
            # Se conservan los datos ingresados para corregir el formulario.

    anio = request.args.get('anio', type=int)
    if not anio and form_data.get('anio'):
        try:
            anio = int(form_data['anio'])
        except (TypeError, ValueError):
            anio = None
    anio = anio or current_year()
    estado = estado_bolsa(anio)
    bolsas = BolsaPresupuestaria.query.order_by(BolsaPresupuestaria.anio.desc()).all()
    years = sorted({current_year() + i for i in range(-3, 3)} | {b.anio for b in bolsas} | {anio})
    return render_template('expediente/presupuesto.html',
                           estado=estado, bolsa=estado['bolsa'], anio=anio,
                           bolsas=bolsas, can_manage=can_manage, years=years,
                           form_data=form_data)


# =============================================================================
# CDP (Certificados de Disponibilidad Presupuestaria)
# =============================================================================
@expediente_bp.route('/cdp')
@login_required
@role_required('FINANZAS_CONTROL', 'ADMIN_RRHH', 'ALCALDE', 'SUPERADMIN')
@module_required('presupuesto', 1)
def cdp_list():
    items = BudgetCertificate.query.order_by(BudgetCertificate.created_at.desc()).all()
    return render_template('expediente/cdp_list.html', cdps=items)


@expediente_bp.route('/cdp/nuevo', methods=['GET', 'POST'])
@login_required
@role_required('FINANZAS_CONTROL', 'ADMIN_RRHH', 'SUPERADMIN')
@module_required('presupuesto', 2)
def cdp_create():
    if request.method == 'POST':
        try:
            folio = (request.form.get('folio') or '').strip()
            emitido_por_unidad = (request.form.get('emitido_por_unidad') or '').strip()
            fecha_str = (request.form.get('fecha') or '').strip()
            fecha = datetime.strptime(fecha_str, '%Y-%m-%d').date() if fecha_str else None
            monto_raw = (request.form.get('monto') or '').strip()
            monto = float(monto_raw) if monto_raw else None
            budget_account = (request.form.get('budget_account') or '').strip() or None
            subtitulo = (request.form.get('subtitulo') or '').strip() or None
            item = (request.form.get('item') or '').strip() or None
            programa = (request.form.get('programa') or '').strip() or None
            atestacion = 1 if request.form.get('atestacion_10pct') else 0
            requerimiento_id = request.form.get('requerimiento_id') or None
            contract_id = request.form.get('contract_id') or None

            if not folio:
                flash('El folio es obligatorio.', 'danger')
                raise ValueError('folio')

            pdf_path = None
            if 'file' in request.files and request.files['file'].filename:
                file = request.files['file']
                from app.services.file_storage import save_upload, validate_upload
                ok, msg, _ = validate_upload(file)
                if not ok:
                    flash(msg or 'Solo se aceptan archivos PDF.', 'danger')
                    raise ValueError('pdf')
                try:
                    pdf_path = save_upload(file, 'cdp', prefix='cdp_{}'.format(folio))
                except ValueError as e:
                    flash(str(e), 'danger')
                    raise ValueError('pdf')

            cdp = BudgetCertificate(
                folio=folio,
                emitido_por_unidad=emitido_por_unidad or None,
                fecha=fecha,
                monto=monto,
                budget_account=budget_account,
                subtitulo=subtitulo,
                item=item,
                programa=programa,
                pdf_path=pdf_path,
                atestacion_10pct=atestacion,
                estado='REGISTRADO',
                requerimiento_id=int(requerimiento_id) if requerimiento_id else None,
                contract_id=int(contract_id) if contract_id else None,
            )
            db.session.add(cdp)
            db.session.commit()

            log_action('CDP_CREATE', 'budget_certificate', cdp.id, {
                'folio': folio,
                'monto': monto,
                'requerimiento_id': requerimiento_id,
                'contract_id': contract_id,
            })
            flash('CDP registrado correctamente.', 'success')
            return redirect(url_for('expediente.cdp_detail', cdp_id=cdp.id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error al registrar CDP: {str(e)}', 'danger')

    requerimientos = Requerimiento.query.filter_by(estado='AUTORIZADO').order_by(Requerimiento.created_at.desc()).all()
    contracts = Contract.query.order_by(Contract.id.desc()).limit(50).all()
    return render_template('expediente/cdp_form.html',
                           requerimientos=requerimientos, contracts=contracts)


@expediente_bp.route('/cdp/<int:cdp_id>')
@login_required
@role_required('FINANZAS_CONTROL', 'ADMIN_RRHH', 'ALCALDE', 'SUPERADMIN')
@module_required('presupuesto', 1)
def cdp_detail(cdp_id):
    cdp = BudgetCertificate.query.get_or_404(cdp_id)
    return render_template('expediente/cdp_detail.html', cdp=cdp)


# =============================================================================
# VISACIONES
# =============================================================================
@expediente_bp.route('/visacion/contrato/<int:contract_id>')
@login_required
@role_required('ADMIN_RRHH', 'FINANZAS_CONTROL', 'ALCALDE', 'SUPERADMIN', 'AUDITOR', 'JEFE_DEPTO')
@module_required('contratos', 1)
def visacion_detail(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    stages = VisacionStage.query.filter_by(is_active=1).order_by(VisacionStage.stage_order).all()
    history = Visacion.query.filter_by(contract_id=contract.id).order_by(Visacion.created_at.desc()).all()
    # Map stage -> latest visacion
    latest = {}
    for v in Visacion.query.filter_by(contract_id=contract.id).order_by(Visacion.created_at).all():
        latest[v.stage_id] = v
    all_visado = all(latest.get(s.id) and latest[s.id].accion == 'VISAR' for s in stages) if stages else False
    return render_template('expediente/visacion_detail.html',
                           contract=contract, stages=stages, history=history,
                           latest=latest, all_visado=all_visado)


@expediente_bp.route('/visacion/contrato/<int:contract_id>/iniciar', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('contratos', 2)
def visacion_iniciar(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    if contract.status not in ('BORRADOR', 'CREADO_PARA_FIRMA', 'OBSERVADO', 'REPARADO'):
        flash('No se puede iniciar visación en el estado actual.', 'warning')
        return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))
    # Gate CDP (configurable): sin CDP no se avanza a visaciones/emisión.
    if cdp_gate_enabled():
        if not contract_has_cdp(contract):
            flash('Se requiere un CDP registrado para iniciar la visación.', 'danger')
            return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))
    contract.status = 'EN_VISACION'
    current_user = get_current_user()
    contract.last_modified_by_user_id = current_user.id if current_user else None
    db.session.commit()
    log_action('VISACION_INICIADA', 'contract', contract.id, {})
    flash('Visación iniciada.', 'success')
    return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))


@expediente_bp.route('/visacion/contrato/<int:contract_id>/accion', methods=['POST'])
@login_required
@module_required('contratos', 2)
def visacion_accion(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    current_user = get_current_user()
    _prev_status = contract.status
    if current_user is None:
        flash('Sesión no válida.', 'danger')
        return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))

    stage_id = request.form.get('stage_id')
    accion = (request.form.get('accion') or '').strip().upper()
    observaciones = (request.form.get('observaciones') or '').strip()

    if accion not in ('VISAR', 'OBSERVAR', 'RECHAZAR', 'REPARAR'):
        flash('Acción inválida.', 'danger')
        return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))

    if contract.status not in ('EN_VISACION',):
        flash('El contrato no está en visación. Inicie la visación antes de actuar.', 'danger')
        return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))

    stage = VisacionStage.query.get(int(stage_id)) if stage_id and str(stage_id).isdigit() else None
    if not stage or not stage.is_active:
        flash('Etapa inválida.', 'danger')
        return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))

    # Orden real entre etapas: solo la próxima etapa pendiente puede actuar.
    active_stages = VisacionStage.query.filter_by(is_active=1).order_by(VisacionStage.stage_order).all()
    latest_accion = {}
    for vis in Visacion.query.filter_by(contract_id=contract.id).all():
        latest_accion[vis.stage_id] = vis.accion
    next_pending = None
    for s in active_stages:
        if latest_accion.get(s.id) != 'VISAR':
            next_pending = s
            break
    if next_pending is not None and stage.id != next_pending.id:
        flash('Debe respetar el orden de visación. Etapa pendiente: {}.'.format(next_pending.name), 'danger')
        return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))

    # Permiso: rol de la etapa o SUPERADMIN/ADMIN_RRHH
    allowed = False
    if current_user.role == 'SUPERADMIN' or current_user.role == 'ADMIN_RRHH':
        allowed = True
    elif stage.role_name and current_user.role == stage.role_name:
        allowed = True
    elif stage.role_name is None:
        allowed = True
    if not allowed:
        flash('Sin permiso para actuar en esta etapa.', 'danger')
        return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))

    v = Visacion(
        contract_id=contract.id,
        stage_id=stage.id,
        user_id=current_user.id,
        accion=accion,
        observaciones=observaciones or None,
    )
    db.session.add(v)

    if accion == 'VISAR':
        # Si todas las etapas activas tienen VISAR, marcar VISADO
        stages = VisacionStage.query.filter_by(is_active=1).all()
        latest = {}
        for vis in Visacion.query.filter_by(contract_id=contract.id).all():
            latest[vis.stage_id] = vis.accion
        latest[stage.id] = 'VISAR'
        all_visado = all(latest.get(s.id) == 'VISAR' for s in stages)
        if all_visado:
            contract.status = 'VISADO'
    elif accion == 'OBSERVAR':
        contract.status = 'OBSERVADO'
    elif accion == 'RECHAZAR':
        contract.status = 'RECHAZADO'
    elif accion == 'REPARAR':
        if not observaciones:
            flash('Debe indicar los reparos escritos.', 'danger')
            return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))
        contract.status = 'REPARADO'

    contract.last_modified_by_user_id = current_user.id
    db.session.commit()

    if contract.status != _prev_status:
        log_action('CONTRACT_STATUS_CHANGE', 'contract', contract.id, {
            'from': _prev_status, 'to': contract.status, 'via': 'visacion',
        })
    log_action(f'VISACION_{accion}', 'contract', contract.id, {
        'stage': stage.code,
        'observaciones': observaciones,
    })
    flash(f'Etapa {stage.name}: {accion}.', 'success')
    return redirect(url_for('expediente.visacion_detail', contract_id=contract_id))


# =============================================================================
# EXPEDIENTE UNIFICADO (FASE 4)
# =============================================================================
@expediente_bp.route('/expediente/contrato/<int:contract_id>')
@login_required
@role_required('JEFE_DEPTO', 'ADMIN_RRHH', 'FINANZAS_CONTROL', 'ALCALDE', 'SUPERADMIN', 'AUDITOR')
@module_required('contratos', 1)
def expediente_unificado(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    requerimiento = contract.requerimiento
    if contract.requerimiento_id:
        cdps = BudgetCertificate.query.filter(
            (BudgetCertificate.contract_id == contract.id) |
            (BudgetCertificate.requerimiento_id == contract.requerimiento_id)
        ).order_by(BudgetCertificate.created_at.desc()).all()
    else:
        cdps = BudgetCertificate.query.filter_by(contract_id=contract.id).order_by(BudgetCertificate.created_at.desc()).all()
    provider_docs = []
    if contract.provider:
        provider_docs = ProviderDocument.query.filter_by(provider_id=contract.provider.id).order_by(ProviderDocument.created_at.desc()).all()
    stages = VisacionStage.query.filter_by(is_active=1).order_by(VisacionStage.stage_order).all()
    visaciones = Visacion.query.filter_by(contract_id=contract.id).order_by(Visacion.created_at.desc()).all()
    signatures = contract.signatures
    siaper = SiaperRegistration.query.filter_by(contract_id=contract.id).first()
    return render_template('expediente/expediente_unificado.html',
                           contract=contract, requerimiento=requerimiento,
                           cdps=cdps, provider_docs=provider_docs,
                           stages=stages, visaciones=visaciones,
                           signatures=signatures, siaper=siaper)


@expediente_bp.route('/alertas-estancamiento', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def alertas_estancamiento():
    # Expedientes en EN_VISACION con más de 5 días
    from datetime import timedelta
    limite = datetime.utcnow() - timedelta(days=5)
    estancados = Contract.query.filter(
        Contract.status == 'EN_VISACION',
        Contract.last_modified_at if hasattr(Contract, 'last_modified_at') else Contract.created_at < limite
    ).all() if False else Contract.query.filter(Contract.status == 'EN_VISACION').all()
    enviados = 0
    for c in estancados:
        ref = c.last_modified_at if hasattr(c, 'last_modified_at') else c.created_at
        if ref and ref < limite:
            try:
                from app.services.email_service import send_email
                from app.models.user import User
                for u in User.query.filter(User.role.in_(['ADMIN_RRHH', 'SUPERADMIN']), User.is_active == True).all():
                    if u.email:
                        send_email(u.email, f'Expediente estancado: contrato {c.id}',
                                   f'El contrato {c.id} lleva más de 5 días en visación.')
                        enviados += 1
            except Exception:
                pass
    flash(f'Alertas enviadas: {enviados}', 'info')
    return redirect(url_for('expediente.visacion_detail', contract_id=estancados[0].id) if estancados else url_for('dashboard.index'))


@expediente_bp.route('/subrogaciones', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def subrogaciones():
    if request.method == 'POST':
        try:
            absent_id = int(request.form.get('absent_user_id'))
            sub_id = int(request.form.get('subrogate_user_id'))
            start = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
            end = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()
            decree_ref = (request.form.get('decree_reference') or '').strip() or None
            just = (request.form.get('justification') or '').strip() or None
            if not just:
                flash('La justificación es obligatoria.', 'danger')
                raise ValueError('justificacion')
            s = TemporarySubrogation(
                absent_user_id=absent_id,
                subrogate_user_id=sub_id,
                start_date=start,
                end_date=end,
                decree_reference=decree_ref,
                justification=just,
            )
            db.session.add(s)
            db.session.commit()
            log_action('SUBROGACION_CREATE', 'temporary_subrogation', s.id, {'absent': absent_id, 'subrogate': sub_id})
            flash('Subrogación registrada.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {e}', 'danger')
    items = TemporarySubrogation.query.order_by(TemporarySubrogation.created_at.desc()).all()
    users = User.query.filter_by(is_active=True).all()
    return render_template('expediente/subrogaciones.html', items=items, users=users)


# =============================================================================
# SIAPER
# =============================================================================
@expediente_bp.route('/siaper')
@login_required
@role_required('ADMIN_RRHH', 'FINANZAS_CONTROL', 'ALCALDE', 'SUPERADMIN')
@module_required('contratos', 1)
def siaper_list():
    items = SiaperRegistration.query.order_by(SiaperRegistration.created_at.desc()).all()
    # KPIs
    total = len(items)
    registrados = sum(1 for i in items if i.estado == 'REGISTRADO')
    vencidos = sum(1 for i in items if i.plazo_limite and i.plazo_limite < date.today() and i.estado != 'REGISTRADO')
    return render_template('expediente/siaper_list.html', items=items, total=total,
                           registrados=registrados, vencidos=vencidos)


@expediente_bp.route('/siaper/nuevo', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'FINANZAS_CONTROL', 'SUPERADMIN')
@module_required('contratos', 2)
def siaper_create():
    try:
        contract_id = int(request.form.get('contract_id'))
        fecha_emision = request.form.get('fecha_emision_decreto')
        fecha = datetime.strptime(fecha_emision, '%Y-%m-%d').date() if fecha_emision else None
        plazo = plazo_15_dias_habiles(fecha) if fecha else None
        s = SiaperRegistration(
            contract_id=contract_id,
            fecha_emision_decreto=fecha,
            plazo_limite=plazo,
            estado='PENDIENTE',
            responsable_user_id=get_current_user().id if get_current_user() else None,
        )
        db.session.add(s)
        db.session.commit()
        log_action('SIAPER_CREATE', 'siaper_registration', s.id, {'contract_id': contract_id})
        flash('Registro SIAPER creado. Plazo límite: {}'.format(plazo), 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {e}', 'danger')
    return redirect(url_for('expediente.siaper_list'))


@expediente_bp.route('/siaper/<int:sid>/estado', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'FINANZAS_CONTROL', 'SUPERADMIN')
@module_required('contratos', 2)
def siaper_update_estado(sid):
    s = SiaperRegistration.query.get_or_404(sid)
    s.estado = (request.form.get('estado') or s.estado).strip()
    s.folio_registro = (request.form.get('folio_registro') or '').strip() or s.folio_registro
    db.session.commit()
    flash('Estado actualizado.', 'success')
    return redirect(url_for('expediente.siaper_list'))


@expediente_bp.route('/siaper/<int:sid>/exportar', methods=['GET'])
@login_required
@role_required('ADMIN_RRHH', 'FINANZAS_CONTROL', 'SUPERADMIN')
@module_required('contratos', 1)
def siaper_exportar(sid):
    import io, zipfile
    from flask import send_file
    s = SiaperRegistration.query.get_or_404(sid)
    contract = s.contract
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        # contrato pdf
        try:
            from app.services.pdf_generator import generate_contract_pdf
            pdf_buf, fname = generate_contract_pdf(contract)
            z.writestr(fname, pdf_buf.read())
        except Exception:
            pass
    buf.seek(0)
    return send_file(buf, mimetype='application/zip', as_attachment=True,
                    download_name=f'siaper_{contract.id}.zip')


@expediente_bp.route('/siaper/alertas', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('contratos', 2)
def siaper_alertas():
    from app.services.siaper_service import dias_restantes
    items = SiaperRegistration.query.filter(SiaperRegistration.estado != 'REGISTRADO').all()
    enviados = 0
    for s in items:
        dr = dias_restantes(s.plazo_limite)
        if dr is not None and (dr <= 5 or dr < 0):
            try:
                from app.services.email_service import send_email
                from app.models.user import User
                for u in User.query.filter(User.role.in_(['ADMIN_RRHH', 'SUPERADMIN']), User.is_active == True).all():
                    if u.email:
                        send_email(u.email, f'Alerta SIAPER contrato {s.contract_id}',
                                   f'Plazo límite: {s.plazo_limite}. Días restantes: {dr}.')
                        enviados += 1
            except Exception:
                pass
    flash(f'Alertas SIAPER enviadas: {enviados}', 'info')
    return redirect(url_for('expediente.siaper_list'))


# =============================================================================
# DISTRIBUCIÓN DE COPIAS (FASE 8)
# =============================================================================
@expediente_bp.route('/distribucion/contrato/<int:contract_id>', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN_RRHH', 'FINANZAS_CONTROL', 'ALCALDE', 'SUPERADMIN')
@module_required('contratos', 1)
def distribucion_detail(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    if request.method == 'POST':
        _cu = get_current_user()
        if not (_cu and _cu.module_level('contratos') >= 2):
            flash('No tiene permisos suficientes para registrar entregas.', 'danger')
            return redirect(url_for('expediente.distribucion_detail', contract_id=contract_id))
        try:
            recipient = (request.form.get('recipient') or '').strip()
            # Unidad: el select envía el id del departamento; se guarda su nombre
            # en `unit` (texto) para compatibilidad con registros existentes.
            _unit_raw = (request.form.get('unit') or '').strip()
            unit = None
            if _unit_raw:
                _dept = Department.query.get(int(_unit_raw)) if _unit_raw.isdigit() else None
                unit = ((_dept.name if _dept else _unit_raw) or '')[:100] or None
            received_by = (request.form.get('received_by') or '').strip() or None
            notes = (request.form.get('notes') or '').strip() or None
            delivered_str = (request.form.get('delivered_at') or '').strip()
            delivered_at = datetime.strptime(delivered_str, '%Y-%m-%d') if delivered_str else datetime.utcnow()
            if not recipient:
                flash('El destinatario es obligatorio.', 'danger')
                raise ValueError('recipient')
            d = ContractDistribution(
                contract_id=contract.id,
                recipient=recipient,
                unit=unit,
                delivered_at=delivered_at,
                received_by=received_by,
                notes=notes,
            )
            db.session.add(d)
            db.session.commit()
            log_action('DISTRIBUTION_CREATE', 'contract_distribution', d.id, {
                'contract_id': contract.id, 'recipient': recipient, 'unit': unit,
            })
            flash('Entrega registrada.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {e}', 'danger')
    items = ContractDistribution.query.filter_by(contract_id=contract.id).order_by(ContractDistribution.created_at.desc()).all()
    departments = Department.query.filter_by(is_active=1).order_by(Department.name).all()
    return render_template('expediente/distribucion_detail.html', contract=contract, items=items, departments=departments)
