from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from werkzeug.utils import secure_filename
from app import db
from app.auth.utils import login_required, role_required, module_required, get_current_user
from app.models.user import Department, User
from app.models.provider import ServiceProvider
from app.models.contract import Contract, ContractFunction, ContractSignature, VALID_TRANSITIONS
from app.models.decree import (DECREE_TYPE_LABELS, ContractDecree, DecreeTemplate,
                               VISTOS_SELECTABLE_TYPES, order_vistos)
from app.services.audit_service import log_action, get_contract_audit_trail
from app.services.pdf_generator import generate_contract_html, make_pdf_response, generate_contract_preview
from app.services.ocr_service import extract_text_from_pdf, parse_contract_data, format_date_es, OCRCancelledException
from app.services.otp_service import request_otp, verify_otp
from app.services.budget_service import gate_saldo, cdp_gate_enabled, contract_has_cdp
from sqlalchemy.exc import IntegrityError
import os
import re
import hashlib
import tempfile
import uuid
import threading

contract_builder_bp = Blueprint('contract_builder', __name__, url_prefix='/contracts')


# =============================================================================
# HELPERS DE VALIDACIÓN
# =============================================================================
def _normalize_rut_cl(rut):
    """Deja el RUT en formato canónico sin puntos: 12345678-9."""
    s = re.sub(r'[^0-9kK]', '', str(rut or '')).upper()
    if len(s) < 2:
        return s
    return s[:-1] + '-' + s[-1]


def _validate_rut_cl(rut):
    """Valida RUT chileno (con o sin puntos/guion). Devuelve True/False."""
    if not rut:
        return False
    s = rut.replace('.', '').replace(' ', '').upper()
    if '-' not in s:
        if len(s) < 2:
            return False
        s = s[:-1] + '-' + s[-1]
    parts = s.split('-')
    if len(parts) != 2:
        return False
    num, dv = parts[0], parts[1]
    if not num.isdigit() or len(dv) != 1 or (not dv.isdigit() and dv != 'K'):
        return False
    # Módulo 11
    reversed_digits = [int(d) for d in reversed(num)]
    factors = [2, 3, 4, 5, 6, 7]
    total = 0
    for i, d in enumerate(reversed_digits):
        total += d * factors[i % len(factors)]
    remainder = 11 - (total % 11)
    if remainder == 11:
        calc_dv = '0'
    elif remainder == 10:
        calc_dv = 'K'
    else:
        calc_dv = str(remainder)
    return calc_dv == dv


def _months_between(start_date, end_date):
    """Meses aproximados entre dos fechas (inclusive)."""
    if not start_date or not end_date:
        return 0
    return (end_date.year - start_date.year) * 12 + (end_date.month - start_date.month) + 1


# ── Campos protegidos por sección (FASE 1.2 / 1.6) ──────────────────────────
# (nombre del campo, módulo requerido con nivel 2, etiqueta legible para el usuario)
_WRITE_SECTION_FIELDS = [
    ('contract_number', 'contratos', 'N° de contrato'),
    ('position_title', 'contratos', 'Cargo'),
    ('program_name', 'contratos', 'Programa'),
    ('monthly_amount_gross', 'contratos', 'Monto mensual'),
    ('total_contract_amount', 'contratos', 'Monto total'),
    ('start_date', 'contratos', 'Fecha de inicio'),
    ('end_date', 'contratos', 'Fecha de término'),
    ('contract_date', 'contratos', 'Fecha del contrato'),
    ('payment_modality', 'contratos', 'Modalidad de pago'),
    ('provider_address', 'antecedentes', 'Dirección del prestador'),
    ('provider_comuna', 'antecedentes', 'Comuna del prestador'),
    ('hours_weekly', 'antecedentes', 'Jornada semanal'),
    ('total_amount_words', 'antecedentes', 'Monto en palabras'),
    ('budget_account', 'presupuesto', 'Cuenta presupuestaria'),
    ('sub_program', 'presupuesto', 'Subprograma'),
    ('cost_center', 'presupuesto', 'Centro de costo'),
    ('functions[]', 'contratos', 'Funciones / cometido'),
    ('decree_template_ids', 'contratos', 'VISTOS (plantillas)'),
    ('decree_description[]', 'contratos', 'VISTOS (detalles)'),
    ('status', 'contratos', 'Estado del contrato'),
    ('decline_number', 'contratos', 'N° del decreto'),
    ('decline_date', 'contratos', 'Fecha del decreto'),
]


def _detect_denied_fields(user, current_values=None):
    """Campos enviados por el formulario que el rol del usuario no puede escribir.

    En edición se entregan los valores actuales para no avisar por campos
    que simplemente fueron reenviados sin cambio por el formulario.
    """
    denied = []
    _is_secretary = user is not None and getattr(user, 'role', None) == 'SECRETARIO_MUNICIPAL'
    _decree_fields = ('decline_number', 'decline_date')
    for field, module, label in _WRITE_SECTION_FIELDS:
        values = request.form.getlist(field) if field.endswith('[]') else [request.form.get(field, '')]
        submitted = sorted({str(v or '').strip() for v in values if str(v or '').strip()})
        if not submitted:
            continue
        if current_values is not None:
            prior = current_values.get(field, [])
            if not isinstance(prior, (list, tuple)):
                prior = [prior]
            prior = sorted({str(v or '').strip() for v in prior if str(v or '').strip()})
            if prior == submitted:
                continue
        if _is_secretary:
            # El Secretario solo puede modificar N°/Fecha del decreto.
            if field not in _decree_fields:
                denied.append({'field': field, 'section': module, 'label': label})
        elif field in _decree_fields:
            # N°/Fecha del decreto: solo los escribe el Secretario.
            denied.append({'field': field, 'section': module, 'label': label})
        elif user is None or user.module_level(module) < 2:
            denied.append({'field': field, 'section': module, 'label': label})
    return denied


def _report_write_denied(denied, contract_id, action):
    """ bitácora + advertencia visible cuando se ignoran campos sin permiso."""
    if not denied:
        return
    fields = [item['field'] for item in denied]
    try:
        log_action('WRITE_DENIED', 'contract', contract_id, {
            'action': action,
            'denied_fields': fields,
            'sections': sorted({item['section'] for item in denied}),
        })
    except Exception:
        current_app.logger.exception('No se pudo registrar WRITE_DENIED')
    labels = ', '.join(dict.fromkeys(item['label'] for item in denied))
    flash(f'Se ignoraron campos que su rol no puede modificar: {labels}.', 'warning')


# =============================================================================
# REGISTRY DE CANCELACIÓN OCR (thread-safe)
# =============================================================================
# Diccionario que almacena tokens de OCR en curso.
# Cuando el usuario cancela, el frontend envía su token al endpoint
# /api/ocr-cancel, y se marca como True. El bucle de OCR consulta
# este diccionario entre cada página y detiene el procesamiento.
_ocr_cancel_registry = {}
_ocr_cancel_lock = threading.Lock()


def _register_cancel_token(token):
    """Registra un nuevo token como activo (no cancelado)."""
    with _ocr_cancel_lock:
        _ocr_cancel_registry[token] = False


def _mark_cancelled(token):
    """Marca un token como cancelado."""
    with _ocr_cancel_lock:
        if token in _ocr_cancel_registry:
            _ocr_cancel_registry[token] = True
            return True
        return False


def _is_token_cancelled(token):
    """Verifica si un token fue marcado como cancelado."""
    with _ocr_cancel_lock:
        return _ocr_cancel_registry.get(token, False)


def _unregister_cancel_token(token):
    """Limpia un token del registry (tanto si fue exitoso como cancelado)."""
    with _ocr_cancel_lock:
        _ocr_cancel_registry.pop(token, None)


# =============================================================================
# REGISTRY DE PROGRESO OCR (thread-safe)
# =============================================================================
# Almacena el progreso real del procesamiento OCR (0-100) por token,
# de modo que el frontend pueda consultarlo vía polling mientras el
# servidor extrae el texto página a página.
_ocr_progress_registry = {}
_ocr_progress_lock = threading.Lock()


def _register_ocr_progress(token):
    """Registra un token con progreso inicial 0%."""
    with _ocr_progress_lock:
        _ocr_progress_registry[token] = {
            'progress': 0,
            'status': 'processing',
            'total_pages': 0,
            'current_page': 0,
        }


def _update_ocr_progress(token, progress=None, status=None,
                          total_pages=None, current_page=None):
    """Actualiza el progreso real de un token en curso."""
    with _ocr_progress_lock:
        entry = _ocr_progress_registry.get(token)
        if entry is None:
            return
        if progress is not None:
            entry['progress'] = max(0, min(100, int(progress)))
        if status is not None:
            entry['status'] = status
        if total_pages is not None:
            entry['total_pages'] = int(total_pages)
        if current_page is not None:
            entry['current_page'] = int(current_page)


def _get_ocr_progress(token):
    """Devuelve el estado de progreso de un token (o None si no existe)."""
    with _ocr_progress_lock:
        entry = _ocr_progress_registry.get(token)
        return dict(entry) if entry else None


def _unregister_ocr_progress(token):
    """Limpia el progreso de un token (proceso finalizado)."""
    with _ocr_progress_lock:
        _ocr_progress_registry.pop(token, None)


# =============================================================================
# DECRETOS / VISTOS PREVIOS (helpers compartidos create/edit)
# =============================================================================
def _load_templates_for_context(year=None):
    """
    Plantillas activas del catálogo para precargar el formulario.
    Solo expone tipos seleccionables del bloque VISTOS (BASE_LEGAL y
    CONTRATO_ACTUAL se inyectan fijados en la plantilla del documento).
    Si se recibe `year`, filtra por ese año presupuestario (o plantillas
    sin año, que aplican a todos los años).
    """
    target_year = year or datetime.now().year
    return DecreeTemplate.query.filter(
        DecreeTemplate.is_active.is_(True),
        DecreeTemplate.decree_type.in_(list(VISTOS_SELECTABLE_TYPES)),
        db.or_(DecreeTemplate.year == target_year, DecreeTemplate.year.is_(None))
    ).order_by(DecreeTemplate.id).all()


def _collect_decrees_from_form():
    """
    Lee los decretos del formulario (create/edit):
      - decree_template_ids[]: plantillas del catálogo marcadas → copies.
      - decree_type[]/decree_number[]/decree_date[]/decree_description[]:
        filas manuales del prestador.
    Retorna (templates_ids, manual_rows) donde manual_rows es una lista de
    dicts {decree_type, decree_number, decree_date, description}.
    """
    template_ids = request.form.getlist('decree_template_ids')

    manual_rows = []
    types = request.form.getlist('decree_type[]')
    numbers = request.form.getlist('decree_number[]')
    dates = request.form.getlist('decree_date[]')
    descs = request.form.getlist('decree_description[]')

    for idx, desc in enumerate(descs):
        clean_desc = desc.strip()
        if not clean_desc:
            continue

        decree_type = types[idx] if idx < len(types) else 'OTRO'
        if decree_type not in DECREE_TYPE_LABELS:
            decree_type = 'OTRO'

        number = numbers[idx].strip() if idx < len(numbers) else ''
        decree_date = None
        if idx < len(dates) and dates[idx]:
            try:
                decree_date = datetime.strptime(dates[idx], '%Y-%m-%d').date()
            except ValueError:
                decree_date = None

        manual_rows.append({
            'decree_type': decree_type,
            'decree_number': number or None,
            'decree_date': decree_date,
            'description': clean_desc,
        })

    return template_ids, manual_rows


def _save_contract_decrees(contract):
    """
    Reemplaza los VISTOS de plantilla del contrato según el banco de decretos.
    La creación manual está deshabilitada: las filas manuales existentes se
    conservan como solo lectura y cualquier fila manual enviada se ignora.
    """
    template_ids, _ignored_manual = _collect_decrees_from_form()

    preserved_manual = [
        {
            'decree_type': d.decree_type,
            'decree_number': d.decree_number,
            'decree_date': d.decree_date,
            'description': d.description,
        }
        for d in sorted(contract.decrees, key=lambda d: (d.display_order or 0, d.id or 0))
        if d.origin == 'MANUAL'
    ]

    ContractDecree.query.filter_by(contract_id=contract.id).delete()

    templates = []
    if template_ids:
        templates = DecreeTemplate.query.filter(
            DecreeTemplate.id.in_([int(t) for t in template_ids if str(t).isdigit()])
        ).filter_by(is_active=True).order_by(DecreeTemplate.id).all()

    order = 0
    for tpl in templates:
        order += 1
        db.session.add(ContractDecree(
            contract_id=contract.id,
            template_id=tpl.id,
            decree_type=tpl.decree_type,
            decree_number=tpl.decree_number,
            decree_date=tpl.decree_date,
            description=tpl.description,
            origin='PLANTILLA',
            display_order=order,
        ))

    for row in preserved_manual:
        order += 1
        db.session.add(ContractDecree(
            contract_id=contract.id,
            decree_type=row['decree_type'],
            decree_number=row['decree_number'],
            decree_date=row['decree_date'],
            description=row['description'],
            origin='MANUAL',
            display_order=order,
        ))

    return len(templates), len(preserved_manual)


# =============================================================================
# CREAR CONTRATO
# =============================================================================
@contract_builder_bp.route('/create', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
@module_required('contratos', 2)
def create():
    if request.method == 'POST':
        try:
            provider_id = request.form.get('provider_id')
            department_id = request.form.get('department_id')
            requerimiento_id = (request.form.get('requerimiento_id') or '').strip()
            from app.models.requerimiento import Requerimiento
            if not requerimiento_id or not requerimiento_id.isdigit():
                flash('Debe seleccionar un requerimiento autorizado para crear el contrato.', 'danger')
                raise ValueError('requerimiento_requerido')
            req = Requerimiento.query.get(int(requerimiento_id))
            if not req or req.estado != 'AUTORIZADO':
                flash('El requerimiento seleccionado no existe o no está autorizado.', 'danger')
                raise ValueError('requerimiento')
            contract_number = request.form.get('contract_number', '').strip()
            # Numeración del decreto la asigna el Secretario (FASE 1.3): no se captura en create/edit
            decline_number = ''
            decline_date_str = None
            position_title = request.form.get('position_title', '').strip()
            program_name = request.form.get('program_name', '').strip()
            monthly_amount_gross = float(request.form.get('monthly_amount_gross', 0))
            total_contract_amount = float(request.form.get('total_contract_amount', 0)) or monthly_amount_gross
            start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
            end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()

            decline_date = datetime.strptime(decline_date_str, '%Y-%m-%d').date() if decline_date_str else None

            # ── Validaciones de fechas y montos ──
            if not (start_date < end_date):
                flash('La fecha de inicio debe ser anterior a la fecha de término.', 'danger')
                raise ValueError('fecha_inicio_fin')
            if end_date > datetime(start_date.year, 12, 31).date():
                flash('La fecha de término no puede superar el 31-12 del año de inicio.', 'danger')
                raise ValueError('fecha_fin_anio')
            if monthly_amount_gross <= 0:
                flash('El monto mensual debe ser mayor a 0.', 'danger')
                raise ValueError('monto_mensual')
            if total_contract_amount <= 0:
                flash('El monto total debe ser mayor a 0.', 'danger')
                raise ValueError('monto_total')
            months = _months_between(start_date, end_date)
            if months > 0:
                expected = monthly_amount_gross * months
                if expected > 0 and abs(total_contract_amount - expected) / expected > 0.05:
                    flash(f'Advertencia: el monto total ({total_contract_amount:,.0f}) difiere en más de 5% del monto mensual × meses ({expected:,.0f}).', 'warning')

            # ── Gate de saldo de la bolsa presupuestaria (Validación de Saldo) ──
            saldo_ok, saldo_disponible, saldo_msg = gate_saldo(start_date.year, total_contract_amount)
            if not saldo_ok:
                flash(saldo_msg, 'danger')
                raise ValueError('saldo_insuficiente')

            # ── Nuevos campos (estructura Freire) ──
            contract_date_str = request.form.get('contract_date')
            budget_account = request.form.get('budget_account', '').strip()
            sub_program = request.form.get('sub_program', '').strip()
            cost_center = request.form.get('cost_center', '').strip()
            payment_modality = request.form.get('payment_modality', 'MENSUAL_FIJO').strip()

            # ── Datos del Decreto Alcaldicio (estructura Cunco) ──
            provider_address = request.form.get('provider_address', '').strip() or None
            provider_comuna = request.form.get('provider_comuna', '').strip() or None
            try:
                hours_weekly = int(request.form.get('hours_weekly')) or None
            except (TypeError, ValueError):
                hours_weekly = None
            total_amount_words = request.form.get('total_amount_words', '').strip() or None
            # ── Firmas libres eliminadas (FASE 1.4): se registran vía OTP/ContractSignature ──
            mayor_signature = None
            secretary_signature = None

            # ── Trazabilidad: registrar quién crea ──
            current_user = get_current_user()
            denied_fields = _detect_denied_fields(current_user)

            # ── Whitelist de campos por permisos (FASE 1.2) ──
            if not (current_user and current_user.module_level('presupuesto') >= 2):
                budget_account = None
                sub_program = None
                cost_center = None
            if not (current_user and current_user.module_level('antecedentes') >= 2):
                provider_address = None
                provider_comuna = None
                hours_weekly = None
                total_amount_words = None

            # ── Sincronizar domicilio/comuna editados en el contrato con la ficha ──
            provider = None
            if provider_id and str(provider_id).isdigit():
                provider = ServiceProvider.query.get(int(provider_id))
            provider_profile_updated = False
            if provider and current_user and current_user.module_level('antecedentes') >= 2:
                if provider_address != ((provider.address or '').strip() or None):
                    provider.address = provider_address
                    provider_profile_updated = True
                if provider_comuna != ((provider.comuna or '').strip() or None):
                    provider.comuna = provider_comuna
                    provider_profile_updated = True

            new_contract = Contract(
                provider_id=provider_id,
                department_id=department_id,
                requerimiento_id=int(requerimiento_id) if (requerimiento_id and str(requerimiento_id).isdigit()) else None,
                creation_type='CREADO',
                contract_number=contract_number,
                decline_number=decline_number,
                decline_date=decline_date,
                position_title=position_title,
                program_name=program_name,
                monthly_amount_gross=monthly_amount_gross,
                total_contract_amount=total_contract_amount,
                start_date=start_date,
                end_date=end_date,
                contract_date=datetime.strptime(contract_date_str, '%Y-%m-%d').date() if contract_date_str else None,
                budget_account=budget_account or None,
                sub_program=sub_program or None,
                cost_center=cost_center or None,
                payment_modality=payment_modality,
                provider_address=provider_address,
                provider_comuna=provider_comuna,
                hours_weekly=hours_weekly,
                total_amount_words=total_amount_words,
                mayor_signature=mayor_signature,
                secretary_signature=secretary_signature,
                status='BORRADOR',
                created_by_user_id=current_user.id if current_user else None,
                last_modified_by_user_id=current_user.id if current_user else None,
            )
            db.session.add(new_contract)
            db.session.flush()

            if current_user and current_user.module_level('contratos') >= 2:
                functions = request.form.getlist('functions[]')
                for index, func_desc in enumerate(functions, start=1):
                    clean_desc = func_desc.strip()
                    if clean_desc:
                        func = ContractFunction(
                            contract_id=new_contract.id,
                            function_order=index,
                            function_description=clean_desc
                        )
                        db.session.add(func)

            # ── Decretos y Antecedentes Previos (VISTOS) ──
            if current_user and current_user.module_level('contratos') >= 2:
                tpl_count, manual_count = _save_contract_decrees(new_contract)
            else:
                tpl_count, manual_count = 0, 0

            db.session.commit()

            _report_write_denied(denied_fields, new_contract.id, 'create')
            log_action(
                action='CONTRACT_CREATE',
                entity_type='contract',
                entity_id=new_contract.id,
                payload={'contract_number': contract_number, 'provider_id': provider_id}
            )
            if provider_profile_updated:
                log_action(
                    action='PROVIDER_UPDATE',
                    entity_type='service_provider',
                    entity_id=provider.id,
                    payload={'rut': provider.rut, 'origen': 'contract_create', 'contract_id': new_contract.id}
                )
            if tpl_count or manual_count:
                log_action(
                    action='CONTRACT_DECREE_UPDATE',
                    entity_type='contract',
                    entity_id=new_contract.id,
                    payload={'templates': tpl_count, 'manual': manual_count}
                )

            flash(f'Contrato N° {contract_number} creado exitosamente.', 'success')
            return redirect(url_for('contract_builder.detail', contract_id=new_contract.id))

        except IntegrityError as e:
            db.session.rollback()
            msg = str(e).lower()
            if 'contract_number' in msg or 'unique' in msg:
                flash('El número de contrato ya existe. Por favor use uno diferente.', 'warning')
            else:
                flash('Error de integridad en la base de datos. Verifique los datos ingresados.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'Error al armar el contrato: {str(e)}', 'danger')

    providers = ServiceProvider.query.order_by(ServiceProvider.paternal_last_name).all()
    departments = Department.query.filter_by(is_active=1).all()
    from app.models.requerimiento import Requerimiento
    requerimientos_autorizados = Requerimiento.query.filter_by(estado='AUTORIZADO').order_by(Requerimiento.created_at.desc()).all()
    _templates = _load_templates_for_context()
    _decree_mayor_sig = next((t.mayor_signature for t in _templates if t.is_active and t.mayor_signature), None)
    return render_template('contracts/create.html', providers=providers, departments=departments,
                           requerimientos_autorizados=requerimientos_autorizados,
                           decree_templates=_templates,
                           decree_mayor_signature=_decree_mayor_sig,
                           decree_type_options=DECREE_TYPE_LABELS)


# =============================================================================
# API: PLANTILLAS DE DECRETOS POR AÑO (reactividad del paso 4 al año de inicio)
# =============================================================================
@contract_builder_bp.route('/api/decree-templates')
@login_required
def api_decree_templates():
    year = request.args.get('year', type=int)
    templates = _load_templates_for_context(year=year)
    target_year = year or datetime.now().year

    def _tpl_json(t):
        return {
            'id': t.id,
            'decree_type': t.decree_type,
            'decree_type_label': t.decree_type_label,
            'decree_number': t.decree_number or '',
            'decree_date': t.decree_date.strftime('%Y-%m-%d') if t.decree_date else '',
            'description': t.description,
            'mayor_signature': t.mayor_signature or '',
            'year': t.year,
        }

    # Plantillas activas de OTROS años (visibles en un grupo colapsable para
    # que nada del catálogo quede "invisible" al armar el contrato).
    other_years = DecreeTemplate.query.filter(
        DecreeTemplate.is_active.is_(True),
        DecreeTemplate.decree_type.in_(list(VISTOS_SELECTABLE_TYPES)),
        DecreeTemplate.year.isnot(None),
        DecreeTemplate.year != target_year,
    ).order_by(DecreeTemplate.year, DecreeTemplate.id).all()

    return jsonify({
        'success': True,
        'year': target_year,
        'templates': [_tpl_json(t) for t in templates],
        'other_years': [_tpl_json(t) for t in other_years],
    })


# =============================================================================
# DETALLE DEL CONTRATO
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/renew', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
def renew_contract(contract_id):
    original = Contract.query.get_or_404(contract_id)
    # Validar kit mínimo del prestador
    from app.models.provider import kit_express_ok
    ok, missing = kit_express_ok(original.provider_id)
    if not ok:
        flash('No se puede renovar: kit mínimo de antecedentes no verificado. Faltan: ' + ', '.join(missing), 'danger')
        return redirect(url_for('contract_builder.detail', contract_id=contract_id))
    # Validar CDP vigente
    try:
        from app.models.budget import BudgetCertificate
        cdp = BudgetCertificate.query.filter_by(contract_id=original.id).first()
        if cdp and cdp.expiry_date and cdp.expiry_date < datetime.now().date():
            flash('El CDP vinculado está vencido. Debe emitir uno nuevo antes de renovar.', 'danger')
            return redirect(url_for('contract_builder.detail', contract_id=contract_id))
    except Exception:
        pass
    # Vencimientos de antecedentes
    from app.routes.providers import _folder_status
    st = _folder_status(original.provider)
    vencidos = [d for d in st['docs'] if d.status == 'VENCIDO']
    if vencidos:
        flash('Advertencia: hay antecedentes vencidos (' + ', '.join(d.doc_type for d in vencidos) + '). Renueva la carpeta.', 'warning')
    # Clonar
    new_number = (original.contract_number or 'CT') + '-R' + str((original.id or 0))
    new_contract = Contract(
        provider_id=original.provider_id,
        department_id=original.department_id,
        requerimiento_id=original.requerimiento_id,
        creation_type='RENOVADO',
        contract_number=new_number,
        position_title=original.position_title,
        program_name=original.program_name,
        monthly_amount_gross=original.monthly_amount_gross,
        total_contract_amount=original.total_contract_amount,
        start_date=original.start_date,
        end_date=original.end_date,
        payment_modality=original.payment_modality,
        provider_address=original.provider_address,
        provider_comuna=original.provider_comuna,
        hours_weekly=original.hours_weekly,
        total_amount_words=original.total_amount_words,
        budget_account=original.budget_account,
        sub_program=original.sub_program,
        cost_center=original.cost_center,
        status='BORRADOR',
    )
    db.session.add(new_contract)
    db.session.commit()
    flash('Contrato renovado con nuevo correlativo. Complete y emita el nuevo decreto.', 'success')
    return redirect(url_for('contract_builder.edit', contract_id=new_contract.id))


@contract_builder_bp.route('/<int:contract_id>')
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO', 'FINANZAS_CONTROL', 'ALCALDE', 'SECRETARIO_MUNICIPAL', 'AUDITOR')
@module_required('contratos', 1)
def detail(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    audit_trail = get_contract_audit_trail(contract_id)
    folder_status = None
    if contract.provider:
        from app.routes.providers import _folder_status
        folder_status = _folder_status(contract.provider)
    return render_template('contracts/detail.html', contract=contract, audit_trail=audit_trail, folder_status=folder_status)


# =============================================================================
# EDITAR CONTRATO
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO', 'SECRETARIO_MUNICIPAL')
@module_required('contratos', 2)
def edit(contract_id):
    contract = Contract.query.get_or_404(contract_id)

    if request.method == 'POST':
        try:
            _cu = get_current_user()
            _iso = lambda d: d.strftime('%Y-%m-%d') if d else ''
            _current_values = {
                'contract_number': contract.contract_number,
                'position_title': contract.position_title,
                'program_name': contract.program_name,
                'monthly_amount_gross': contract.monthly_amount_gross,
                'total_contract_amount': contract.total_contract_amount,
                'start_date': _iso(contract.start_date),
                'end_date': _iso(contract.end_date),
                'contract_date': _iso(contract.contract_date),
                'payment_modality': contract.payment_modality,
                'provider_address': contract.provider_address,
                'provider_comuna': contract.provider_comuna,
                'hours_weekly': contract.hours_weekly,
                'total_amount_words': contract.total_amount_words,
                'budget_account': contract.budget_account,
                'sub_program': contract.sub_program,
                'cost_center': contract.cost_center,
                'status': contract.status,
                'decline_number': contract.decline_number,
                'decline_date': _iso(contract.decline_date),
                'functions[]': [f.function_description for f in contract.functions],
                'decree_template_ids': [d.template_id for d in contract.decrees if d.template_id],
                'decree_description[]': [d.description for d in contract.decrees],
            }
            denied_fields = _detect_denied_fields(_cu, _current_values)
            # El Secretario solo edita decline_number/decline_date; el resto queda intacto.
            _is_secretary = _cu and _cu.role == 'SECRETARIO_MUNICIPAL'
            _can_terms = _cu and _cu.module_level('contratos') >= 2 and not _is_secretary
            _can_status = _cu and _cu.module_level('contratos') >= 2 and not _is_secretary

            if _can_terms:
                contract.contract_number = request.form.get('contract_number', '').strip()
                contract.position_title = request.form.get('position_title', '').strip()
                contract.program_name = request.form.get('program_name', '').strip()
                contract.monthly_amount_gross = float(request.form.get('monthly_amount_gross', 0))
                contract.total_contract_amount = float(request.form.get('total_contract_amount', 0))
                contract.start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
                contract.end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()
            # decline_number/decline_date: los escribe solo el Secretario Municipal.
            if _is_secretary:
                contract.decline_number = request.form.get('decline_number', '').strip()
                _decline_date_str = (request.form.get('decline_date') or '').strip()
                contract.decline_date = (
                    datetime.strptime(_decline_date_str, '%Y-%m-%d').date()
                    if _decline_date_str else None
                )
            if _can_status:
                new_status = request.form.get('status', contract.status or 'BORRADOR')
                if new_status != contract.status and new_status not in VALID_TRANSITIONS.get(contract.status, []):
                    flash('Transición no permitida: {} → {}'.format(contract.status, new_status), 'danger')
                else:
                    contract.status = new_status
                    if contract.status == 'TERMINADO_ANTICIPADO' and not contract.early_termination_date:
                        contract.early_termination_date = datetime.now().date()

            # ── Validaciones de fechas y montos ──
            if not (contract.start_date < contract.end_date):
                flash('La fecha de inicio debe ser anterior a la fecha de término.', 'danger')
                raise ValueError('fecha_inicio_fin')
            if contract.end_date > datetime(contract.start_date.year, 12, 31).date():
                flash('La fecha de término no puede superar el 31-12 del año de inicio.', 'danger')
                raise ValueError('fecha_fin_anio')
            if contract.monthly_amount_gross <= 0:
                flash('El monto mensual debe ser mayor a 0.', 'danger')
                raise ValueError('monto_mensual')
            if contract.total_contract_amount <= 0:
                flash('El monto total debe ser mayor a 0.', 'danger')
                raise ValueError('monto_total')
            months = _months_between(contract.start_date, contract.end_date)
            if months > 0:
                expected = contract.monthly_amount_gross * months
                if expected > 0 and abs(contract.total_contract_amount - expected) / expected > 0.05:
                    flash(f'Advertencia: el monto total ({contract.total_contract_amount:,.0f}) difiere en más de 5% del monto mensual × meses ({expected:,.0f}).', 'warning')

            # ── Gate de saldo de la bolsa presupuestaria (excluye la reserva propia) ──
            # El Secretario no modifica montos: no se le bloquea el guardado del decreto.
            saldo_ok, saldo_disponible, saldo_msg = (True, None, '') if _is_secretary else gate_saldo(
                contract.start_date.year,
                contract.total_contract_amount,
                exclude_contract_id=contract.id,
            )
            if not saldo_ok:
                flash(saldo_msg, 'danger')
                raise ValueError('saldo_insuficiente')

            contract_date_str = request.form.get('contract_date')
            if _can_terms:
                contract.contract_date = datetime.strptime(contract_date_str, '%Y-%m-%d').date() if contract_date_str else None
                contract.payment_modality = request.form.get('payment_modality', 'MENSUAL_FIJO').strip()

            _can_budget = _cu and _cu.module_level('presupuesto') >= 2 and not _is_secretary
            if _can_budget:
                contract.budget_account = request.form.get('budget_account', '').strip() or None
                contract.sub_program = request.form.get('sub_program', '').strip() or None
                contract.cost_center = request.form.get('cost_center', '').strip() or None

            _can_provider = _cu and _cu.module_level('antecedentes') >= 2 and not _is_secretary
            provider_profile_updated = False
            if _can_provider:
                _old_address = (contract.provider_address or '').strip() or None
                _old_comuna = (contract.provider_comuna or '').strip() or None
                _new_address = request.form.get('provider_address', '').strip() or None
                _new_comuna = request.form.get('provider_comuna', '').strip() or None
                contract.provider_address = _new_address
                contract.provider_comuna = _new_comuna
                _provider = contract.provider
                if _provider:
                    if _new_address != _old_address:
                        _provider.address = _new_address
                        provider_profile_updated = True
                    if _new_comuna != _old_comuna:
                        _provider.comuna = _new_comuna
                        provider_profile_updated = True
                try:
                    contract.hours_weekly = int(request.form.get('hours_weekly')) or None
                except (TypeError, ValueError):
                    contract.hours_weekly = None
                # total_amount_words ya se asigna condicionadamente arriba
            # ── Firmas libres eliminadas (FASE 1.4) ──
            # (se conservan las firmas existentes; no se sobrescriben desde el formulario)

            # Vinculación a requerimiento autorizado (FASE 4)
            req_raw = request.form.get('requerimiento_id')
            if req_raw is not None and not _is_secretary:
                if req_raw == '':
                    contract.requerimiento_id = None
                elif str(req_raw).isdigit():
                    from app.models.requerimiento import Requerimiento
                    _req = Requerimiento.query.get(int(req_raw))
                    if not _req or _req.estado != 'AUTORIZADO':
                        flash('El requerimiento seleccionado no existe o no está autorizado.', 'danger')
                        raise ValueError('requerimiento')
                    contract.requerimiento_id = int(req_raw)

            current_user = get_current_user()
            contract.last_modified_by_user_id = current_user.id if current_user else None

            _cu_edit = get_current_user()
            if _cu_edit and _cu_edit.module_level('contratos') >= 2 and not _is_secretary:
                ContractFunction.query.filter_by(contract_id=contract.id).delete()
                functions = request.form.getlist('functions[]')
                for index, func_desc in enumerate(functions, start=1):
                    clean_desc = func_desc.strip()
                    if clean_desc:
                        db.session.add(ContractFunction(
                            contract_id=contract.id,
                            function_order=index,
                            function_description=clean_desc
                        ))

            # ── Decretos y Antecedentes Previos (VISTOS) ──
            _can_vistos = _cu and _cu.module_level('contratos') >= 2 and not _is_secretary
            if _can_vistos:
                tpl_count, manual_count = _save_contract_decrees(contract)
            else:
                tpl_count, manual_count = 0, 0

            db.session.commit()
            _report_write_denied(denied_fields, contract.id, 'edit')
            log_action('CONTRACT_UPDATE', 'contract', contract.id, {'contract_number': contract.contract_number})
            if provider_profile_updated and contract.provider:
                log_action(
                    action='PROVIDER_UPDATE',
                    entity_type='service_provider',
                    entity_id=contract.provider.id,
                    payload={'rut': contract.provider.rut, 'origen': 'contract_edit', 'contract_id': contract.id}
                )
            if tpl_count or manual_count:
                log_action(
                    action='CONTRACT_DECREE_UPDATE',
                    entity_type='contract',
                    entity_id=contract.id,
                    payload={'templates': tpl_count, 'manual': manual_count}
                )
            flash('Contrato actualizado exitosamente.', 'success')
            return redirect(url_for('contract_builder.detail', contract_id=contract.id))

        except IntegrityError as e:
            db.session.rollback()
            msg = str(e).lower()
            if 'contract_number' in msg or 'unique' in msg:
                flash('El número de contrato ya existe. Por favor use uno diferente.', 'warning')
            else:
                flash('Error de integridad en la base de datos. Verifique los datos ingresados.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'Error al actualizar: {str(e)}', 'danger')

    providers = ServiceProvider.query.order_by(ServiceProvider.paternal_last_name).all()
    departments = Department.query.filter_by(is_active=1).all()
    _templates = _load_templates_for_context(
        year=contract.start_date.year if contract.start_date else None)
    _decree_mayor_sig = None
    for d in contract.decrees:
        if getattr(d, 'template_id', None):
            tpl = DecreeTemplate.query.get(d.template_id)
            if tpl and tpl.is_active and tpl.mayor_signature:
                _decree_mayor_sig = tpl.mayor_signature
                break
    if not _decree_mayor_sig:
        _decree_mayor_sig = next((t.mayor_signature for t in _templates if t.is_active and t.mayor_signature), None)
    return render_template('contracts/edit.html', contract=contract, providers=providers,
                           departments=departments,
                           decree_templates=_templates,
                           decree_mayor_signature=_decree_mayor_sig,
                           decree_type_options=DECREE_TYPE_LABELS)


# =============================================================================
# VISTA PREVIA / BORRADOR
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/preview')
@login_required
def preview(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    return generate_contract_html(contract)


# =============================================================================
# DESCARGAR PDF
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/download-pdf')
@login_required
def download_pdf(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    try:
        current_user = get_current_user()
        ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
        if ',' in ip:
            ip = ip.split(',')[0].strip()
        from app.services.audit_service import log_action
        log_action('DOCUMENT_DOWNLOADED', 'contract', contract.id, {
            'contract_number': contract.contract_number,
            'ip_address': ip,
            'file': f'Contrato_{contract.contract_number}.pdf',
        }, user_id=current_user.id if current_user else None)
    except Exception:
        pass
    try:
        return make_pdf_response(contract)
    except Exception as e:
        flash(f'Error generando PDF: {str(e)}. Use la vista de impresión del navegador.', 'danger')
        return redirect(url_for('contract_builder.preview', contract_id=contract.id))


# =============================================================================
# OTP PARA FIRMA DE CONTRATOS
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/otp/request', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO', 'FINANZAS_CONTROL', 'ALCALDE', 'SECRETARIO_MUNICIPAL')
def request_contract_otp(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    data = request.get_json(silent=True) or {}
    signer_kind = (data.get('signer_kind') or '').strip().upper()
    if signer_kind not in ('USER', 'ALCALDE', 'PROVIDER', 'SECRETARY'):
        return jsonify({'success': False, 'message': 'Tipo de firmante inválido.'}), 400

    current_user = get_current_user()
    if current_user is None:
        return jsonify({'success': False, 'message': 'Sesión no válida.'}), 401

    if signer_kind == 'USER':
        email = current_user.email
        label = 'firma de documento'
    elif signer_kind == 'ALCALDE':
        if current_user.role != 'ALCALDE':
            return jsonify({'success': False, 'message': 'Sin permiso para firmar como Alcalde.'}), 403
        alcalde = User.query.filter_by(role='ALCALDE', is_active=1).first()
        if not alcalde or not alcalde.email:
            return jsonify({'success': False, 'message': 'No hay un usuario Alcalde activo con correo configurado.'}), 400
        email = alcalde.email
        label = 'firma del Alcalde'
    elif signer_kind == 'PROVIDER':
        if current_user.role not in ('ADMIN_RRHH', 'ALCALDE'):
            return jsonify({'success': False, 'message': 'Sin permiso para firmar por el prestador.'}), 403
        provider = contract.provider
        if not provider or not provider.email:
            return jsonify({'success': False, 'message': 'El prestador no tiene correo registrado. Debe actualizar sus datos.'}), 400
        email = provider.email
        label = 'firma del prestador (honorario)'
    else:  # SECRETARY
        if current_user.role != 'SECRETARIO_MUNICIPAL':
            return jsonify({'success': False, 'message': 'Sin permiso para firmar como Secretario.'}), 403
        secretary = User.query.filter_by(role='SECRETARIO_MUNICIPAL', is_active=1).first()
        if not secretary or not secretary.email:
            return jsonify({'success': False, 'message': 'No hay un usuario Secretario Municipal activo con correo configurado.'}), 400
        email = secretary.email
        label = 'firma del Secretario Municipal'

    purpose = f'CONTRACT_SIGN_{signer_kind}'
    request_uuid, code = request_otp(
        email=email,
        purpose=purpose,
        entity_type='contract',
        entity_id=contract.id,
        signer_kind=signer_kind,
        created_by_user_id=current_user.id,
        purpose_label=label,
    )
    if not request_uuid:
        return jsonify({'success': False, 'message': 'No se pudo generar el código.'}), 500

    # Enmascarar correo para la respuesta
    masked = email
    if '@' in email:
        local, domain = email.split('@', 1)
        masked = (local[:2] + '***@' + domain) if len(local) > 2 else ('***@' + domain)

    return jsonify({
        'success': True,
        'request_uuid': request_uuid,
        'email': masked,
        'expires_in': current_app.config.get('OTP_EXPIRY_MINUTES', 10) * 60,
        'message': f'Código enviado a {masked}.',
    })


# =============================================================================
# FIRMA ÁGIL (RÚBRICA) CON METADATOS DE VALIDACIÓN
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/sign', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO', 'FINANZAS_CONTROL', 'ALCALDE')
def sign_contract(contract_id):
    contract = Contract.query.get_or_404(contract_id)

    data = request.get_json(silent=True) or {}
    if not data and request.form:
        data = request.form.to_dict()

    signature = (data.get('signature') or data.get('signature_image') or data.get('signature_data') or '').strip()
    # La firma vectorial es opcional pero recomendada; si no viene, se registra solo el sello.

    current_user = get_current_user()
    if current_user is None:
        return jsonify({'success': False, 'message': 'Sesión no válida.'}), 401

    # ── Verificación OTP (identidad del firmante) ──
    request_uuid = (data.get('request_uuid') or data.get('otp_request_uuid') or '').strip()
    otp_code = (data.get('otp_code') or data.get('code') or '').strip()
    if not signature:
        return jsonify({'success': False, 'message': 'Por favor ingresar firma.'}), 400
    if not request_uuid or not otp_code:
        return jsonify({'success': False, 'message': 'Se requiere código de verificación (OTP). Solicite el código primero.'}), 400

    ok, vc, err = verify_otp(request_uuid, otp_code)
    if not ok:
        return jsonify({'success': False, 'message': err or 'Código inválido.'}), 400
    if not vc or vc.purpose != 'CONTRACT_SIGN_USER' or vc.entity_type != 'contract' or vc.entity_id != contract.id:
        return jsonify({'success': False, 'message': 'El código no corresponde a esta firma.'}), 400
    if (vc.email or '').lower() != (current_user.email or '').lower():
        return jsonify({'success': False, 'message': 'El código no corresponde al usuario firmante.'}), 400

    # Hash SHA-256 del contenido del documento al momento de firmar
    try:
        from app.services.pdf_generator import generate_contract_html
        doc_html = generate_contract_html(contract, include_sign_panel=False)
        document_hash = hashlib.sha256(doc_html.encode('utf-8')).hexdigest()
    except Exception as e:
        current_app.logger.warning(f"No se pudo generar hash del documento: {e}")
        document_hash = hashlib.sha256(str(contract.id).encode('utf-8')).hexdigest()

    # IP y dispositivo
    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
    if ',' in ip:
        ip = ip.split(',')[0].strip()
    user_agent = request.headers.get('User-Agent', '') or data.get('user_agent', '')
    device_type = data.get('device_type')
    if not device_type:
        ua_low = user_agent.lower()
        if 'mobile' in ua_low or 'android' in ua_low or 'iphone' in ua_low:
            device_type = 'Mobile'
        elif 'tablet' in ua_low or 'ipad' in ua_low:
            device_type = 'Tablet'
        else:
            device_type = 'Desktop'

    validation_code = 'CF-' + uuid.uuid4().hex[:12].upper()

    signed_at = datetime.utcnow()

    sig = ContractSignature(
        contract_id=contract.id,
        user_id=current_user.id,
        operator_user_id=current_user.id,
        signer_kind='USER',
        signer_rut=current_user.rut,
        signer_name=current_user.full_name,
        signer_role=current_user.role,
        signer_email=current_user.email,
        verification_code_id=vc.id if vc else None,
        otp_verified_at=vc.used_at if vc else None,
        signed_at=signed_at,
        ip_address=ip,
        ip=ip,
        user_agent=user_agent,
        device_type=device_type,
        device_info=data.get('device_info') or data.get('device'),
        document_hash=document_hash,
        document_hash_sha256=document_hash,
        signature_image=signature or None,
        signature_data=signature or None,
        validation_code=validation_code,
        is_valid=True,
    )
    db.session.add(sig)
    db.session.commit()

    log_action(
        action='DOCUMENT_SIGNED',
        entity_type='contract',
        entity_id=contract.id,
        payload={
            'signer_name': current_user.full_name,
            'signer_rut': current_user.rut,
            'validation_code': validation_code,
            'document_hash': document_hash,
            'ip_address': ip,
            'device_type': device_type,
        }
    )

    return jsonify({
        'success': True,
        'message': 'Documento firmado exitosamente.',
        'signature': sig.to_dict(),
        'validation_code': validation_code,
        'document_hash': document_hash,
        'signed_at': signed_at.isoformat(),
    })


# =============================================================================
# FIRMA DEL ALCALDE (OTP + imagen)
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/sign-mayor', methods=['POST'])
@login_required
@role_required('ALCALDE')
def sign_mayor(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    data = request.get_json(silent=True) or {}
    if not data and request.form:
        data = request.form.to_dict()

    signature = (data.get('signature') or data.get('signature_image') or data.get('signature_data') or '').strip()
    request_uuid = (data.get('request_uuid') or data.get('otp_request_uuid') or '').strip()
    otp_code = (data.get('otp_code') or data.get('code') or '').strip()

    current_user = get_current_user()
    if current_user is None:
        return jsonify({'success': False, 'message': 'Sesión no válida.'}), 401
    if current_user.role != 'ALCALDE':
        return jsonify({'success': False, 'message': 'Sin permiso para firmar como Alcalde.'}), 403
    # Orden forzado: prestador -> Alcalde
    if not ContractSignature.query.filter_by(contract_id=contract.id, signer_kind='PROVIDER', is_valid=True).first():
        return jsonify({'success': False, 'message': 'Se requiere la firma del prestador antes de la firma del Alcalde.'}), 400

    if not signature:
        return jsonify({'success': False, 'message': 'Por favor ingresar firma.'}), 400
    if not request_uuid or not otp_code:
        return jsonify({'success': False, 'message': 'Se requiere código de verificación (OTP).'}), 400

    ok, vc, err = verify_otp(request_uuid, otp_code)
    if not ok:
        return jsonify({'success': False, 'message': err or 'Código inválido.'}), 400

    alcalde = User.query.filter_by(role='ALCALDE', is_active=1).first()
    if not alcalde:
        return jsonify({'success': False, 'message': 'No hay un usuario Alcalde activo.'}), 400
    if not vc or vc.purpose != 'CONTRACT_SIGN_ALCALDE' or vc.entity_type != 'contract' or vc.entity_id != contract.id:
        return jsonify({'success': False, 'message': 'El código no corresponde a esta firma.'}), 400
    if (vc.email or '').lower() != (alcalde.email or '').lower():
        return jsonify({'success': False, 'message': 'El código no corresponde al Alcalde.'}), 400

    MAX_SIG_LEN = 300000
    if signature:
        contract.mayor_signature = signature[:MAX_SIG_LEN]

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
    if ',' in ip:
        ip = ip.split(',')[0].strip()
    user_agent = request.headers.get('User-Agent', '') or data.get('user_agent', '')

    signed_at = datetime.utcnow()
    doc_hash = None
    try:
        from app.services.pdf_generator import generate_contract_html
        doc_html = generate_contract_html(contract, include_sign_panel=False)
        doc_hash = hashlib.sha256(doc_html.encode('utf-8')).hexdigest()
    except Exception:
        doc_hash = hashlib.sha256(str(contract.id).encode('utf-8')).hexdigest()

    sig = ContractSignature(
        contract_id=contract.id,
        user_id=alcalde.id,
        operator_user_id=current_user.id,
        signer_kind='MAYOR',
        signer_rut=alcalde.rut,
        signer_name=alcalde.full_name,
        signer_role='ALCALDE',
        signer_email=alcalde.email,
        verification_code_id=vc.id if vc else None,
        otp_verified_at=vc.used_at if vc else None,
        signed_at=signed_at,
        ip_address=ip,
        ip=ip,
        user_agent=user_agent,
        device_type=data.get('device_type') or 'Desktop',
        document_hash=doc_hash,
        document_hash_sha256=doc_hash,
        signature_image=signature or None,
        signature_data=signature or None,
        validation_code='CF-' + uuid.uuid4().hex[:12].upper(),
        is_valid=True,
    )
    db.session.add(sig)
    contract.last_modified_by_user_id = current_user.id
    db.session.commit()

    log_action('DOCUMENT_SIGNED', 'contract', contract.id, {
        'signer_name': alcalde.full_name,
        'signer_rut': alcalde.rut,
        'validation_code': sig.validation_code,
        'document_hash': doc_hash,
        'role': 'ALCALDE',
    })

    return jsonify({
        'success': True,
        'message': 'Firma del Alcalde registrada exitosamente.',
        'validation_code': sig.validation_code,
        'signed_at': signed_at.isoformat(),
    })


# =============================================================================
# FIRMA DEL HONORARIO / PRESTADOR (OTP + imagen)
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/sign-provider', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'ALCALDE')
def sign_provider(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    data = request.get_json(silent=True) or {}
    if not data and request.form:
        data = request.form.to_dict()

    signature = (data.get('signature') or data.get('signature_image') or data.get('signature_data') or '').strip()
    request_uuid = (data.get('request_uuid') or data.get('otp_request_uuid') or '').strip()
    otp_code = (data.get('otp_code') or data.get('code') or '').strip()

    current_user = get_current_user()
    if current_user is None:
        return jsonify({'success': False, 'message': 'Sesión no válida.'}), 401
    if current_user.role not in ('ADMIN_RRHH', 'ALCALDE'):
        return jsonify({'success': False, 'message': 'Sin permiso para firmar por el prestador.'}), 403

    provider = contract.provider
    if not provider or not provider.email:
        return jsonify({'success': False, 'message': 'El prestador no tiene correo registrado. Debe actualizar sus datos.'}), 400

    if not signature:
        return jsonify({'success': False, 'message': 'Por favor ingresar firma.'}), 400
    if not request_uuid or not otp_code:
        return jsonify({'success': False, 'message': 'Se requiere código de verificación (OTP).'}), 400

    ok, vc, err = verify_otp(request_uuid, otp_code)
    if not ok:
        return jsonify({'success': False, 'message': err or 'Código inválido.'}), 400
    if not vc or vc.purpose != 'CONTRACT_SIGN_PROVIDER' or vc.entity_type != 'contract' or vc.entity_id != contract.id:
        return jsonify({'success': False, 'message': 'El código no corresponde a esta firma.'}), 400
    if (vc.email or '').lower() != (provider.email or '').lower():
        return jsonify({'success': False, 'message': 'El código no corresponde al prestador.'}), 400

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
    if ',' in ip:
        ip = ip.split(',')[0].strip()
    user_agent = request.headers.get('User-Agent', '') or data.get('user_agent', '')

    signed_at = datetime.utcnow()
    doc_hash = None
    try:
        from app.services.pdf_generator import generate_contract_html
        doc_html = generate_contract_html(contract, include_sign_panel=False)
        doc_hash = hashlib.sha256(doc_html.encode('utf-8')).hexdigest()
    except Exception:
        doc_hash = hashlib.sha256(str(contract.id).encode('utf-8')).hexdigest()

    sig = ContractSignature(
        contract_id=contract.id,
        user_id=current_user.id,
        operator_user_id=current_user.id,
        signer_kind='PROVIDER',
        provider_id=provider.id,
        signer_rut=provider.rut,
        signer_name=provider.full_name,
        signer_role='PRESTADOR',
        signer_email=provider.email,
        verification_code_id=vc.id if vc else None,
        otp_verified_at=vc.used_at if vc else None,
        signed_at=signed_at,
        ip_address=ip,
        ip=ip,
        user_agent=user_agent,
        device_type=data.get('device_type') or 'Desktop',
        document_hash=doc_hash,
        document_hash_sha256=doc_hash,
        signature_image=signature or None,
        signature_data=signature or None,
        validation_code='CF-' + uuid.uuid4().hex[:12].upper(),
        is_valid=True,
    )
    db.session.add(sig)
    contract.last_modified_by_user_id = current_user.id
    db.session.commit()

    log_action('DOCUMENT_SIGNED', 'contract', contract.id, {
        'signer_name': provider.full_name,
        'signer_rut': provider.rut,
        'validation_code': sig.validation_code,
        'document_hash': doc_hash,
        'role': 'PRESTADOR',
        'operator': current_user.full_name,
    })

    return jsonify({
        'success': True,
        'message': 'Firma del prestador registrada exitosamente.',
        'validation_code': sig.validation_code,
        'signed_at': signed_at.isoformat(),
    })


# =============================================================================
# FIRMA DEL SECRETARIO MUNICIPAL (OTP + numeración del decreto)
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/sign-secretary', methods=['POST'])
@login_required
@role_required('SECRETARIO_MUNICIPAL')
def sign_secretary(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    data = request.get_json(silent=True) or {}
    if not data and request.form:
        data = request.form.to_dict()

    signature = (data.get('signature') or data.get('signature_image') or data.get('signature_data') or '').strip()
    request_uuid = (data.get('request_uuid') or data.get('otp_request_uuid') or '').strip()
    otp_code = (data.get('otp_code') or data.get('code') or '').strip()

    current_user = get_current_user()
    if current_user is None:
        return jsonify({'success': False, 'message': 'Sesión no válida.'}), 401
    if current_user.role != 'SECRETARIO_MUNICIPAL':
        return jsonify({'success': False, 'message': 'Sin permiso para firmar como Secretario.'}), 403
    # Orden forzado: Alcalde -> Secretario
    # Alcalde opcional: también vale su firma estampada desde los decretos
    # (la misma que usa el documento), sin registro OTP de Alcalde.
    if not ContractSignature.query.filter_by(contract_id=contract.id, signer_kind='MAYOR', is_valid=True).first():
        _stamped_mayor = bool(getattr(contract, 'mayor_signature', None))
        if not _stamped_mayor:
            for _d in contract.decrees:
                _tid = getattr(_d, 'template_id', None)
                if _tid:
                    _tpl = DecreeTemplate.query.get(_tid)
                    if _tpl and _tpl.is_active and _tpl.mayor_signature:
                        _stamped_mayor = True
                        break
        if not _stamped_mayor:
            _stamped_mayor = DecreeTemplate.query.filter(
                DecreeTemplate.is_active.is_(True),
                DecreeTemplate.mayor_signature.isnot(None),
            ).first() is not None
        if not _stamped_mayor:
            return jsonify({'success': False, 'message': 'Se requiere la firma del Alcalde antes de la firma del Secretario.'}), 400

    secretary = User.query.filter_by(role='SECRETARIO_MUNICIPAL', is_active=1).first()
    if not secretary:
        return jsonify({'success': False, 'message': 'No hay un usuario Secretario Municipal activo.'}), 400

    # Gate: kit mínimo de antecedentes verificado (FASE 2.3)
    if contract.provider_id:
        from app.models.provider import kit_express_ok
        ok, missing = kit_express_ok(contract.provider_id)
        if not ok:
            return jsonify({'success': False, 'message': 'No se puede emitir el decreto: falta verificar el kit mínimo de antecedentes (' + ', '.join(missing) + ').'}), 400

    # Gate CDP (configurable): sin CDP no se emite el decreto.
    if cdp_gate_enabled():
        if not contract_has_cdp(contract):
            return jsonify({'success': False, 'message': 'Se requiere un CDP registrado para emitir el decreto.'}), 400

    # Gate visación (configurable): sin visación completa no se emite el decreto.
    try:
        if current_app.config.get('REQUIRE_VISACION_FOR_EMISSION'):
            if contract.status not in ('VISADO', 'EN_FIRMA', 'FIRMADO'):
                return jsonify({'success': False, 'message': 'Se requiere la visación completa del contrato para emitir el decreto.'}), 400
    except Exception:
        pass

    if not signature:
        return jsonify({'success': False, 'message': 'Por favor ingresar firma.'}), 400
    if not request_uuid or not otp_code:
        return jsonify({'success': False, 'message': 'Se requiere código de verificación (OTP).'}), 400

    ok, vc, err = verify_otp(request_uuid, otp_code)
    if not ok:
        return jsonify({'success': False, 'message': err or 'Código inválido.'}), 400
    if not vc or vc.purpose != 'CONTRACT_SIGN_SECRETARY' or vc.entity_type != 'contract' or vc.entity_id != contract.id:
        return jsonify({'success': False, 'message': 'El código no corresponde a esta firma.'}), 400
    if (vc.email or '').lower() != (secretary.email or '').lower():
        return jsonify({'success': False, 'message': 'El código no corresponde al Secretario.'}), 400

    # Numeración del decreto
    decline_number = (data.get('decline_number') or '').strip()
    decline_date_str = (data.get('decline_date') or '').strip()
    if not decline_number:
        year = datetime.now().year
        count = Contract.query.filter(Contract.decline_number.like(f'DEC-{year}-%')).count() + 1
        decline_number = f'DEC-{year}-{count:04d}'
    if decline_date_str:
        try:
            decline_date = datetime.strptime(decline_date_str, '%Y-%m-%d').date()
        except ValueError:
            decline_date = datetime.now().date()
    else:
        decline_date = datetime.now().date()

    MAX_SIG_LEN = 300000
    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
    if ',' in ip:
        ip = ip.split(',')[0].strip()
    user_agent = request.headers.get('User-Agent', '') or data.get('user_agent', '')
    signed_at = datetime.utcnow()
    doc_hash = None
    try:
        from app.services.pdf_generator import generate_contract_html
        doc_html = generate_contract_html(contract, include_sign_panel=False)
        doc_hash = hashlib.sha256(doc_html.encode('utf-8')).hexdigest()
    except Exception:
        doc_hash = hashlib.sha256(str(contract.id).encode('utf-8')).hexdigest()

    sig = ContractSignature(
        contract_id=contract.id,
        user_id=secretary.id,
        operator_user_id=current_user.id,
        signer_kind='SECRETARY',
        signer_rut=secretary.rut,
        signer_name=secretary.full_name,
        signer_role='SECRETARIO_MUNICIPAL',
        signer_email=secretary.email,
        verification_code_id=vc.id if vc else None,
        otp_verified_at=vc.used_at if vc else None,
        signed_at=signed_at,
        ip_address=ip,
        ip=ip,
        user_agent=user_agent,
        device_type=data.get('device_type') or 'Desktop',
        document_hash=doc_hash,
        document_hash_sha256=doc_hash,
        signature_image=signature or None,
        signature_data=signature or None,
        validation_code='CF-' + uuid.uuid4().hex[:12].upper(),
        is_valid=True,
    )
    db.session.add(sig)
    contract.decline_number = decline_number
    contract.decline_date = decline_date
    contract.status = 'EMITIDO'
    contract.last_modified_by_user_id = current_user.id
    if signature:
        contract.secretary_signature = signature[:MAX_SIG_LEN]
    db.session.commit()

    log_action('DECREE_ISSUED', 'contract', contract.id, {
        'decline_number': decline_number,
        'decline_date': decline_date.isoformat(),
        'signer_name': secretary.full_name,
        'validation_code': sig.validation_code,
    })
    log_action('SIGNATURE_SECRETARY', 'contract', contract.id, {
        'signer_name': secretary.full_name,
        'signer_rut': secretary.rut,
        'validation_code': sig.validation_code,
    })

    return jsonify({
        'success': True,
        'message': 'Decreto numerado y firmado exitosamente.',
        'validation_code': sig.validation_code,
        'decline_number': decline_number,
        'decline_date': decline_date.isoformat(),
        'signed_at': signed_at.isoformat(),
    })


# =============================================================================
# INGESTA FEA EXTERNA (documento firmado fuera del sistema)
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/upload-fea', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def upload_fea(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    if 'file' not in request.files or request.files['file'].filename == '':
        flash('Debe adjuntar el PDF firmado.', 'danger')
        return redirect(url_for('contract_builder.detail', contract_id=contract_id))
    file = request.files['file']
    from app.services.file_storage import save_upload, validate_upload
    ok, msg, _ = validate_upload(file)
    if not ok:
        flash(msg or 'Solo se aceptan archivos PDF.', 'danger')
        return redirect(url_for('contract_builder.detail', contract_id=contract_id))
    try:
        relpath = save_upload(file, 'fea', prefix='fea_{}'.format(contract_id))
    except ValueError as e:
        flash(str(e), 'danger')
        return redirect(url_for('contract_builder.detail', contract_id=contract_id))
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], relpath)
    # Hash del PDF externo
    try:
        with open(filepath, 'rb') as f:
            doc_hash = hashlib.sha256(f.read()).hexdigest()
    except Exception:
        doc_hash = None
    contract.status = 'FIRMADO_EXTERNO'
    contract.last_modified_by_user_id = get_current_user().id if get_current_user() else None
    db.session.commit()
    log_action('FEA_UPLOADED', 'contract', contract.id, {
        'file': relpath,
        'document_hash': doc_hash,
    })
    flash('Documento firmado externamente (FEA) registrado.', 'success')
    return redirect(url_for('contract_builder.detail', contract_id=contract_id))


# =============================================================================
# API: TRAZA DE AUDITORÍA (JSON) PARA ACTUALIZACIÓN EN VIVO
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/audit-trail', methods=['GET'])
@login_required
def audit_trail_json(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    trail = get_contract_audit_trail(contract.id, limit=100)
    entries = []
    for e in trail:
        entries.append({
            'action': e['action'],
            'action_label': e['action_label'],
            'user_name': e['user_name'],
            'user_role': e['user_role'],
            'timestamp_display': e['timestamp_display'],
            'details': e['details'],
        })
    return jsonify({'success': True, 'entries': entries})


# =============================================================================
# AUDITORÍA DE IMPRESIÓN LOCAL (evento silencioso desde el frontend)
# =============================================================================
@contract_builder_bp.route('/api/audit/print-event', methods=['POST'])
@login_required
def audit_print_event():
    data = request.get_json(silent=True)
    if not data:
        try:
            import json
            raw = request.get_data(as_text=True) or ''
            data = json.loads(raw) if raw else {}
        except Exception:
            data = {}
    if not isinstance(data, dict):
        data = {}
    contract_id = data.get('contract_id')
    try:
        contract_id = int(contract_id or 0)
    except (TypeError, ValueError):
        contract_id = 0
    if not contract_id:
        return jsonify({'success': False, 'message': 'contract_id requerido.'}), 400

    contract = Contract.query.get(contract_id)
    if not contract:
        return jsonify({'success': False, 'message': 'Contrato no encontrado.'}), 404

    current_user = get_current_user()
    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
    if ',' in ip:
        ip = ip.split(',')[0].strip()

    try:
        log_action('DOCUMENT_PRINTED', 'contract', contract.id, {
            'contract_number': contract.contract_number,
            'ip_address': ip,
            'user_agent': request.headers.get('User-Agent', ''),
        }, user_id=current_user.id if current_user else None)
    except Exception as e:
        current_app.logger.warning(f"No se pudo registrar impresión: {e}")

    return jsonify({'success': True})


# =============================================================================
# CAMBIAR ESTADO
# =============================================================================
@contract_builder_bp.route('/<int:contract_id>/change-status', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def change_status(contract_id):
    contract = Contract.query.get_or_404(contract_id)
    new_status = request.form.get('new_status')

    current = contract.status
    allowed = VALID_TRANSITIONS.get(current, [])

    # Gate CDP (configurable) para estados que implican visación/emisión/ejecución.
    if new_status in ('EN_VISACION', 'EMITIDO', 'REGISTRADO', 'EN_EJECUCION') and cdp_gate_enabled():
        if not contract_has_cdp(contract):
            flash('Se requiere un CDP registrado para avanzar a este estado.', 'danger')
            return redirect(url_for('contract_builder.detail', contract_id=contract.id))

    # P0: no se puede avanzar a estados posteriores sin decreto emitido (decline_number).
    if new_status in ('INGRESADO', 'EN_EJECUCION', 'EMITIDO', 'REGISTRADO', 'SIAPER_PENDIENTE') and not (contract.decline_number or '').strip():
        flash('Se requiere el decreto emitido (número de decreto) para avanzar a este estado.', 'danger')
        return redirect(url_for('contract_builder.detail', contract_id=contract.id))

    if new_status in allowed:
        if new_status == 'TERMINADO_ANTICIPADO':
            date_str = (request.form.get('early_termination_date') or '').strip()
            try:
                term_date = datetime.strptime(date_str, '%Y-%m-%d').date() if date_str else datetime.now().date()
            except ValueError:
                flash('La fecha de término anticipado no es válida.', 'danger')
                return redirect(url_for('contract_builder.detail', contract_id=contract.id))
            if term_date < contract.start_date:
                flash('La fecha de término anticipado no puede ser anterior al inicio del contrato.', 'danger')
                return redirect(url_for('contract_builder.detail', contract_id=contract.id))
            if term_date > contract.end_date:
                term_date = contract.end_date
            contract.early_termination_date = term_date

        contract.status = new_status
        current_user = get_current_user()
        contract.last_modified_by_user_id = current_user.id if current_user else None

        db.session.commit()
        log_action('CONTRACT_STATUS_CHANGE', 'contract', contract.id,
                   {'from': current, 'to': new_status})
        flash(f'Estado actualizado a: {contract.status_label}', 'success')
    else:
        flash(f'Transición no permitida: {current} → {new_status}', 'danger')

    return redirect(url_for('contract_builder.detail', contract_id=contract.id))


# =============================================================================
# CARGAR CONTRATO EXTERNO (OCR) — Flujo clásico
# =============================================================================
@contract_builder_bp.route('/upload', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
@module_required('contratos', 2)
def upload_external():
    if request.method == 'POST':
        try:
            provider_id = request.form.get('provider_id')
            department_id = request.form.get('department_id')
            contract_number = request.form.get('contract_number', '').strip()
            position_title = request.form.get('position_title', '').strip()
            monthly_amount_gross = float(request.form.get('monthly_amount_gross', 0))
            start_date = datetime.strptime(request.form.get('start_date'), '%Y-%m-%d').date()
            end_date = datetime.strptime(request.form.get('end_date'), '%Y-%m-%d').date()

            if not (start_date < end_date):
                flash('La fecha de inicio debe ser anterior a la fecha de término.', 'danger')
                return redirect(request.url)
            if end_date > datetime(start_date.year, 12, 31).date():
                flash('La fecha de término no puede superar el 31-12 del año de inicio.', 'danger')
                return redirect(request.url)
            if monthly_amount_gross <= 0:
                flash('El monto mensual debe ser mayor a 0.', 'danger')
                return redirect(request.url)

            # ── Gate de saldo de la bolsa presupuestaria (también en carga externa) ──
            months = _months_between(start_date, end_date)
            total_contract_amount = monthly_amount_gross * months
            saldo_ok, _, saldo_msg = gate_saldo(start_date.year, total_contract_amount)
            if not saldo_ok:
                flash(saldo_msg, 'danger')
                return redirect(request.url)

            if 'contract_pdf' not in request.files:
                flash('Debe adjuntar el PDF del contrato.', 'danger')
                return redirect(request.url)

            file = request.files['contract_pdf']
            if file.filename == '':
                flash('No se seleccionó ningún archivo.', 'danger')
                return redirect(request.url)

            if file and '.' in file.filename and file.filename.rsplit('.', 1)[1].lower() == 'pdf':
                from app.services.file_storage import save_upload, validate_upload
                ok, msg, _ = validate_upload(file)
                if not ok:
                    flash(msg or 'Solo se aceptan archivos PDF.', 'danger')
                    return redirect(request.url)
                try:
                    relpath = save_upload(file, 'ext', prefix='ext_{}'.format(contract_number))
                except ValueError as e:
                    flash(str(e), 'danger')
                    return redirect(request.url)
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], relpath)

                extracted_text = ""
                try:
                    extracted_text = extract_text_from_pdf(filepath)
                except Exception as ocr_e:
                    flash(f'Advertencia OCR: {str(ocr_e)}', 'warning')

                current_user = get_current_user()

                new_contract = Contract(
                    provider_id=provider_id,
                    department_id=department_id,
                    creation_type='CARGADO_EXTERNO',
                    contract_number=contract_number,
                    position_title=position_title,
                    monthly_amount_gross=monthly_amount_gross,
                    total_contract_amount=total_contract_amount,
                    start_date=start_date,
                    end_date=end_date,
                    pdf_file_path=relpath,
                    ocr_processed=1 if extracted_text else 0,
                    status='INGRESADO',
                    created_by_user_id=current_user.id if current_user else None,
                    last_modified_by_user_id=current_user.id if current_user else None,
                )
                db.session.add(new_contract)
                db.session.flush()

                if extracted_text:
                    lines = [l.strip() for l in extracted_text.split('\n') if len(l.strip()) > 10]
                    for idx, line in enumerate(lines[:15], start=1):
                        if any(k in line.lower() for k in ['función', 'cometido', 'deber', 'tarea', 'prestador', 'servicio']):
                            db.session.add(ContractFunction(
                                contract_id=new_contract.id,
                                function_order=idx,
                                function_description=line
                            ))

                    # ── VISTOS: deCRETOS y antecedentes detectados por OCR ──
                    from app.services.ocr_service import extract_decrees_vistos
                    for idx, dec in enumerate(extract_decrees_vistos(extracted_text), start=1):
                        decree_date = None
                        if dec.get('decree_date'):
                            try:
                                decree_date = datetime.strptime(dec['decree_date'], '%Y-%m-%d').date()
                            except (ValueError, TypeError):
                                decree_date = None
                        db.session.add(ContractDecree(
                            contract_id=new_contract.id,
                            decree_type=dec['decree_type'] if dec['decree_type'] in DECREE_TYPE_LABELS else 'OTRO',
                            decree_number=dec.get('decree_number'),
                            decree_date=decree_date,
                            description=dec['description'],
                            origin='MANUAL',
                            display_order=idx,
                        ))

                db.session.commit()
                log_action('CONTRACT_UPLOAD', 'contract', new_contract.id,
                           {'contract_number': contract_number, 'ocr': bool(extracted_text)})
                flash(f'Contrato externo N° {contract_number} cargado. Revise las funciones extraídas.', 'success')
                return redirect(url_for('contract_builder.edit', contract_id=new_contract.id))
            else:
                flash('Solo se permiten archivos PDF.', 'warning')

        except Exception as e:
            db.session.rollback()
            flash(f'Error al cargar contrato externo: {str(e)}', 'danger')

    providers = ServiceProvider.query.order_by(ServiceProvider.paternal_last_name).all()
    departments = Department.query.filter_by(is_active=1).all()
    return render_template('contracts/upload.html', providers=providers, departments=departments)


# =============================================================================
# API: PREVISUALIZACIÓN EN VIVO (Split-View)
# =============================================================================
@contract_builder_bp.route('/api/preview', methods=['POST'])
@login_required
def api_preview():
    try:
        data = request.get_json() or {}

        provider_name = data.get('provider_name', '____________________')
        provider_rut = data.get('provider_rut', '____________________')
        provider_profession = ''
        provider_nationality = ''
        department_name = data.get('department_name', '____________________')

        # ── Datos del Decreto Alcaldicio (domicilio/comuna para página 2) ──
        provider_address = (data.get('provider_address') or '').strip()
        provider_comuna = (data.get('provider_comuna') or '').strip()

        if data.get('provider_id'):
            provider = ServiceProvider.query.get(data['provider_id'])
            if provider:
                provider_name = provider.full_name
                provider_rut = provider.rut
                provider_profession = provider.profession_or_trade or ''
                provider_nationality = provider.nationality or ''
                # Domicilio y comuna desde la ficha si el formulario no los definió
                if not provider_address:
                    provider_address = provider.address or ''
                if not provider_comuna:
                    provider_comuna = provider.comuna or ''

        if data.get('department_id'):
            dept = Department.query.get(data['department_id'])
            if dept:
                department_name = dept.name

        start_date_str = format_date_es(data.get('start_date'))
        end_date_str = format_date_es(data.get('end_date'))
        decline_date_str = format_date_es(data.get('decline_date'))
        contract_date_str = format_date_es(data.get('contract_date'))

        monto = data.get('monthly_amount_gross')
        monto_str = "{:,.0f}".format(float(monto)) if monto else '__________'

        total = data.get('total_contract_amount')
        total_str = "{:,.0f}".format(float(total)) if total else None

        sd = data.get('start_date')
        ed = data.get('end_date')
        duration_months = None
        if sd and ed:
            try:
                sd_dt = datetime.strptime(sd, '%Y-%m-%d')
                ed_dt = datetime.strptime(ed, '%Y-%m-%d')
                duration_months = (ed_dt.year - sd_dt.year) * 12 + (ed_dt.month - sd_dt.month) + 1
            except:
                pass

        # ── VISTOS agrupados por tipo (solo los 7 tipos admitidos + OTRO) ──
        decrees_clean = [
            {
                'decree_type': d.get('decree_type', 'OTRO'),
                'decree_number': d.get('decree_number'),
                'decree_date': d.get('decree_date'),
                'description': (d.get('description') or '').strip(),
                'mayor_signature': d.get('mayor_signature') or '',
            }
            for d in (data.get('decrees') or [])
            if (d.get('description') or '').strip()
        ]
        vistos = order_vistos(decrees_clean)

        # ── Datos Decreto Alcaldicio (página 2, estructura Cunco) ──
        try:
            hours_weekly = int(data.get('hours_weekly')) or None
        except (TypeError, ValueError):
            hours_weekly = None
        try:
            budget_year = datetime.strptime(sd, '%Y-%m-%d').year if sd else datetime.now().year
        except (ValueError, TypeError):
            budget_year = datetime.now().year

        _mayor_sig_preview = (data.get('mayor_signature') or None) or next((d.get('mayor_signature') for d in decrees_clean if isinstance(d, dict) and d.get('mayor_signature')), None)
        if not _mayor_sig_preview:
            try:
                from app.models.decree import DecreeTemplate
                _tpl = DecreeTemplate.query.filter(
                    DecreeTemplate.is_active.is_(True),
                    DecreeTemplate.mayor_signature.isnot(None),
                ).first()
                if _tpl:
                    _mayor_sig_preview = _tpl.mayor_signature
            except Exception:
                pass

        preview_data = {
            'contract_number': data.get('contract_number', 'CT-XXXX-XXX') or 'CT-XXXX-XXX',
            'position_title': data.get('position_title', '____________________'),
            'program_name': data.get('program_name', 'Gestión Municipal'),
            'monthly_amount_gross': monto_str,
            'total_contract_amount': total_str,
            'start_date': start_date_str,
            'end_date': end_date_str,
            'decline_number': data.get('decline_number', ''),
            'decline_date': decline_date_str,
            'contract_date': contract_date_str,
            'created_at': datetime.now(),
            'provider_name': provider_name,
            'provider_rut': provider_rut,
            'provider_profession': provider_profession,
            'provider_nationality': provider_nationality,
            'department_name': department_name,
            'budget_account': data.get('budget_account', ''),
            'sub_program': data.get('sub_program', ''),
            'cost_center': data.get('cost_center', ''),
            'payment_modality': data.get('payment_modality', 'MENSUAL_FIJO'),
            'duration_months': duration_months,
            'functions': [f.strip() for f in data.get('functions', []) if f.strip()],
            'decrees': decrees_clean,
            # VISTOS filtrados + ordenados por decreto_type (bloque página 1)
            'vistos': vistos,
            # ── Datos Decreto Alcaldicio (página 2, estructura Cunco) ──
            'provider_address': provider_address,
            'provider_comuna': provider_comuna,
            'hours_weekly': hours_weekly,
            'total_amount_words': (data.get('total_amount_words') or '').strip(),
            # ── Firmas del decreto (dataURL PNG o None) ──
            'mayor_signature': _mayor_sig_preview,
            'secretary_signature': data.get('secretary_signature') or None,
            'budget_year': budget_year,
            'mayor_name': current_app.config.get('MAYOR_NAME', ''),
            'mayor_rut': current_app.config.get('MAYOR_RUT', ''),
            'municipality_name': current_app.config.get('MUNICIPALITY_NAME', ''),
            'municipality_short': current_app.config.get('MUNICIPALITY_SHORT', ''),
            'municipality_rut': current_app.config.get('MUNICIPALITY_RUT', ''),
            'municipality_address': current_app.config.get('MUNICIPALITY_ADDRESS', ''),
            'municipality_region': current_app.config.get('MUNICIPALITY_REGION', ''),
            'municipality_phone': current_app.config.get('MUNICIPALITY_PHONE', ''),
            'municipality_email': current_app.config.get('MUNICIPALITY_EMAIL', ''),
            'municipality_unit_name': current_app.config.get('MUNICIPALITY_UNIT_NAME', ''),
        }

        html = render_template('contracts/preview_template.html', contract=preview_data)
        return html

    except Exception as e:
        current_app.logger.error(f"Error en preview: {e}")
        return f"<html><body style='color:red;padding:20px;font-family:sans-serif;'><h3>Error al generar preview</h3><p>{str(e)}</p></body></html>", 500


# =============================================================================
# API: EXTRACCIÓN OCR PARA AUTOCOMPLETADO (Drag & Drop) — CON CANCELACIÓN
# =============================================================================
@contract_builder_bp.route('/api/ocr-extract', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
def api_ocr_extract():
    if 'contract_pdf' not in request.files:
        return jsonify({'success': False, 'message': 'No se envió ningún archivo.'}), 400

    file = request.files['contract_pdf']
    if file.filename == '':
        return jsonify({'success': False, 'message': 'Archivo vacío.'}), 400

    if not file.filename.lower().endswith('.pdf'):
        return jsonify({'success': False, 'message': 'Solo se permiten archivos PDF.'}), 400

    # ── El cancel_token viene del frontend (generado con crypto.randomUUID()) ──
    cancel_token = request.form.get('cancel_token', '').strip()
    if not cancel_token:
        cancel_token = uuid.uuid4().hex  # Fallback por seguridad

    _register_cancel_token(cancel_token)
    _register_ocr_progress(cancel_token)

    def is_cancelled():
        return _is_token_cancelled(cancel_token)

    def on_progress(info):
        """Reporta el progreso real del procesamiento OCR."""
        _update_ocr_progress(
            cancel_token,
            progress=info.get('progress'),
            total_pages=info.get('total_pages'),
            current_page=info.get('current_page'),
        )

    temp_path = None
    try:
        temp_dir = tempfile.gettempdir()
        temp_filename = f"ocr_{uuid.uuid4().hex}_{secure_filename(file.filename)}"
        temp_path = os.path.join(temp_dir, temp_filename)
        file.save(temp_path)

        _update_ocr_progress(cancel_token, progress=2, status='processing')

        extracted_text = extract_text_from_pdf(temp_path, is_cancelled=is_cancelled,
                                               on_progress=on_progress)

        _update_ocr_progress(cancel_token, progress=96, status='parsing')
        parsed = parse_contract_data(extracted_text)
        _update_ocr_progress(cancel_token, progress=99, status='parsing')

        # ── Buscar o AUTO-CREAR prestador ──
        provider_match = None
        provider_was_created = False
        if parsed.get('rut'):
            provider = ServiceProvider.query.filter(
                ServiceProvider.rut.ilike(f"%{parsed['rut']}%")
            ).first()

            if not provider and parsed.get('full_name'):
                try:
                    name_parts = parsed['full_name'].strip().split()
                    if len(name_parts) >= 2:
                        maternal_last_name = name_parts[-1]
                        paternal_last_name = name_parts[-2]
                        first_name = ' '.join(name_parts[:-2]) if len(name_parts) > 2 else name_parts[0]

                        provider = ServiceProvider(
                            rut=parsed['rut'],
                            first_name=first_name,
                            paternal_last_name=paternal_last_name,
                            maternal_last_name=maternal_last_name
                        )
                        db.session.add(provider)
                        db.session.flush()
                        provider_was_created = True

                        log_action('PROVIDER_AUTO_CREATE', 'service_provider', provider.id,
                                   {'rut': parsed['rut'], 'source': 'ocr_extract'})
                except Exception as create_err:
                    current_app.logger.warning(f"No se pudo auto-crear prestador: {create_err}")
                    db.session.rollback()

            if provider:
                provider_match = {
                    'id': provider.id,
                    'name': provider.full_name,
                    'rut': provider.rut,
                    'auto_created': provider_was_created
                }

        # ── Buscar o AUTO-CREAR departamento ──
        dept_match = None
        dept_was_created = False
        if parsed.get('department_name'):
            dept = Department.query.filter(
                Department.name.ilike(f"%{parsed['department_name']}%")
            ).first()
            if not dept:
                dept = Department.query.filter(
                    Department.code.ilike(f"%{parsed['department_name'][:6]}%")
                ).first()

            if not dept:
                try:
                    dept_name = parsed['department_name'].strip()
                    words = dept_name.split()
                    if len(words) >= 2:
                        code = ''.join(w[0] for w in words if w)[:10].upper()
                    else:
                        code = dept_name[:6].upper()

                    existing_code = Department.query.filter_by(code=code).first()
                    if existing_code:
                        code = code[:5] + str(Department.query.count() + 1)

                    dept = Department(
                        code=code,
                        name=dept_name,
                        is_active=1
                    )
                    db.session.add(dept)
                    db.session.flush()
                    dept_was_created = True

                    log_action('DEPARTMENT_AUTO_CREATE', 'department', dept.id,
                               {'code': code, 'name': dept_name, 'source': 'ocr_extract'})
                except Exception as create_err:
                    current_app.logger.warning(f"No se pudo auto-crear departamento: {create_err}")
                    db.session.rollback()

            if dept:
                dept_match = {
                    'id': dept.id,
                    'name': dept.name,
                    'code': dept.code,
                    'auto_created': dept_was_created
                }

        _update_ocr_progress(cancel_token, progress=100, status='done')

        return jsonify({
            'success': True,
            'cancel_token': cancel_token,
            'extracted_text': extracted_text,
            'parsed': parsed,
            'provider_match': provider_match,
            'department_match': dept_match
        })

    except OCRCancelledException:
        current_app.logger.info(f"OCR cancelado por el usuario (token: {cancel_token[:8]}...)")
        _update_ocr_progress(cancel_token, status='cancelled')
        return jsonify({
            'success': False,
            'status_text': 'cancelled',
            'message': 'El procesamiento OCR fue cancelado por el usuario.'
        }), 200

    except Exception as e:
        current_app.logger.error(f"Error OCR extract: {e}")
        _update_ocr_progress(cancel_token, status='error')
        return jsonify({'success': False, 'message': str(e)}), 500

    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass
        _unregister_cancel_token(cancel_token)
        _unregister_ocr_progress(cancel_token)


# =============================================================================
# API: PROGRESO REAL DEL PROCESAMIENTO OCR (polling)
# =============================================================================
@contract_builder_bp.route('/api/ocr-progress', methods=['GET'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN', 'JEFE_DEPTO')
def api_ocr_progress():
    """
    Devuelve el progreso real (0-100) del procesamiento OCR en curso.
    El frontend lo consulta por polling mientras el servidor extrae el texto.
    """
    token = (request.args.get('token') or '').strip()
    if not token:
        return jsonify({'success': False, 'message': 'Token no proporcionado.'}), 400

    progress = _get_ocr_progress(token)
    if progress is None:
        # El proceso ya terminó (o nunca existió): no es un error para el cliente.
        return jsonify({
            'success': True,
            'found': False,
            'progress': 100,
            'status': 'done'
        })

    return jsonify({
        'success': True,
        'found': True,
        'progress': progress.get('progress', 0),
        'status': progress.get('status', 'processing'),
        'total_pages': progress.get('total_pages', 0),
        'current_page': progress.get('current_page', 0),
    })


# =============================================================================
# API: CANCELAR PROCESO OCR EN CURSO (NUEVO)
# =============================================================================
@contract_builder_bp.route('/api/ocr-cancel', methods=['POST'])
@login_required
def api_ocr_cancel():
    """
    Endpoint para cancelar un proceso OCR en curso.
    Recibe el cancel_token que se devolvió en la respuesta de /api/ocr-extract.
    El motor OCR verificará este token entre cada página y detendrá el procesamiento.
    """
    data = request.get_json() or {}
    cancel_token = data.get('cancel_token', '').strip()

    if not cancel_token:
        return jsonify({'success': False, 'message': 'Token de cancelación no proporcionado.'}), 400

    was_marked = _mark_cancelled(cancel_token)

    if was_marked:
        current_app.logger.info(f"Solicitud de cancelación OCR registrada (token: {cancel_token[:8]}...)")
        return jsonify({
            'success': True,
            'message': 'Solicitud de cancelación registrada. El proceso se detendrá en la próxima página.'
        })
    else:
        return jsonify({
            'success': False,
            'message': 'El token no existe o el proceso ya finalizó.'
        }), 404


# =============================================================================
# API: BUSCADOR DINÁMICO DE PRESTADORES + ÚLTIMO CONTRATO
# =============================================================================
@contract_builder_bp.route('/api/search-provider-contract', methods=['GET'])
@login_required
def search_provider_contract():
    query = request.args.get('q', '').strip()
    if not query or len(query) < 2:
        return jsonify({'success': True, 'providers': []})

    providers = ServiceProvider.query.filter(
        db.or_(
            ServiceProvider.rut.ilike(f'%{query}%'),
            ServiceProvider.first_name.ilike(f'%{query}%'),
            ServiceProvider.paternal_last_name.ilike(f'%{query}%'),
            ServiceProvider.maternal_last_name.ilike(f'%{query}%')
        )
    ).limit(8).all()

    results = []
    for p in providers:
        last_contract = Contract.query.filter_by(provider_id=p.id)\
            .order_by(Contract.id.desc()).first()

        provider_data = {
            'id': p.id,
            'rut': p.rut,
            'full_name': p.full_name,
            'last_contract': None
        }

        if last_contract:
            functions = ContractFunction.query.filter_by(
                contract_id=last_contract.id
            ).order_by(ContractFunction.function_order).all()

            dept = Department.query.get(last_contract.department_id)

            provider_data['last_contract'] = {
                'id': last_contract.id,
                'contract_number': last_contract.contract_number,
                'position_title': last_contract.position_title,
                'program_name': last_contract.program_name or '',
                'monthly_amount_gross': last_contract.monthly_amount_gross,
                'total_contract_amount': last_contract.total_contract_amount,
                'start_date': last_contract.start_date.strftime('%Y-%m-%d') if last_contract.start_date else '',
                'end_date': last_contract.end_date.strftime('%Y-%m-%d') if last_contract.end_date else '',
                'decline_number': last_contract.decline_number or '',
                'decline_date': last_contract.decline_date.strftime('%Y-%m-%d') if last_contract.decline_date else '',
                'contract_date': last_contract.contract_date.strftime('%Y-%m-%d') if last_contract.contract_date else '',
                'budget_account': last_contract.budget_account or '',
                'sub_program': last_contract.sub_program or '',
                'cost_center': last_contract.cost_center or '',
                'payment_modality': last_contract.payment_modality or 'MENSUAL_FIJO',
                'department_id': last_contract.department_id,
                'department_code': dept.code if dept else '',
                'department_name': dept.name if dept else '',
                'functions': [
                    {'order': f.function_order, 'description': f.function_description}
                    for f in functions
                ]
            }

        results.append(provider_data)

    return jsonify({'success': True, 'providers': results})


# =============================================================================
# APIs AUXILIARES
# =============================================================================
@contract_builder_bp.route('/api/search-provider', methods=['GET'])
@login_required
def search_provider():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({'success': False, 'providers': []})

    providers = ServiceProvider.query.filter(
        db.or_(
            ServiceProvider.rut.ilike(f'%{query}%'),
            ServiceProvider.first_name.ilike(f'%{query}%'),
            ServiceProvider.paternal_last_name.ilike(f'%{query}%'),
            ServiceProvider.maternal_last_name.ilike(f'%{query}%')
        )
    ).limit(10).all()

    results = []
    for p in providers:
        results.append({
            'id': p.id,
            'rut': p.rut,
            'full_name': p.full_name,
            'email': p.email or '',
            'phone': p.phone or '',
            'address': p.address or '',
            'comuna': p.comuna or '',
            'email': p.email or '',
            'phone': p.phone or '',
            'profession_or_trade': p.profession_or_trade or ''
        })

    return jsonify({'success': True, 'providers': results})


@contract_builder_bp.route('/api/provider/<int:provider_id>/detail')
@login_required
def api_provider_detail(provider_id):
    provider = ServiceProvider.query.get_or_404(provider_id)
    return jsonify({
        'success': True,
        'provider': {
            'profession_or_trade': provider.profession_or_trade or '',
            'nationality': provider.nationality or '',
            'civil_status': provider.civil_status or '',
            'birth_date': str(provider.birth_date) if provider.birth_date else '',
            'bank_name': provider.bank_name or '',
            'account_type': provider.account_type or '',
            'account_number': provider.account_number or '',
            'address': provider.address or '',
            'comuna': provider.comuna or '',
            'email': provider.email or '',
            'phone': provider.phone or '',
        }
    })


@contract_builder_bp.route('/provider/quick-add', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def quick_add_provider():
    try:
        data = request.get_json()
        rut = _normalize_rut_cl(data.get('rut', ''))
        email = (data.get('email') or '').strip()

        if not _validate_rut_cl(rut):
            return jsonify({'success': False, 'message': 'El RUT ingresado no es válido.'}), 400
        if not email:
            return jsonify({'success': False, 'message': 'El correo del prestador es obligatorio para la firma OTP.'}), 400

        existing = ServiceProvider.query.filter_by(rut=rut).first()
        if existing:
            return jsonify({'success': False, 'message': 'El RUT ingresado ya se encuentra registrado.'}), 400

        new_provider = ServiceProvider(
            rut=rut,
            first_name=data.get('first_name', '').strip(),
            paternal_last_name=data.get('paternal_last_name', '').strip(),
            maternal_last_name=data.get('maternal_last_name', '').strip(),
            email=data.get('email', '').strip(),
            phone=data.get('phone', '').strip(),
            address=data.get('address', '').strip(),
            comuna=(data.get('comuna') or '').strip() or None,
            profession_or_trade=data.get('profession_or_trade', '').strip(),
            nationality=data.get('nationality', 'Chilena').strip(),
            civil_status=data.get('civil_status', '').strip(),
            birth_date=datetime.strptime(data['birth_date'], '%Y-%m-%d').date() if data.get('birth_date') else None,
            bank_name=data.get('bank_name', '').strip(),
            account_type=data.get('account_type', '').strip(),
            account_number=data.get('account_number', '').strip()
        )
        db.session.add(new_provider)
        db.session.commit()

        log_action('PROVIDER_CREATE', 'service_provider', new_provider.id, {'rut': rut})

        return jsonify({
            'success': True,
            'id': new_provider.id,
            'name': f"{new_provider.full_name} ({new_provider.rut})"
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500


@contract_builder_bp.route('/department/quick-add', methods=['POST'])
@login_required
@role_required('ADMIN_RRHH', 'SUPERADMIN')
def quick_add_department():
    try:
        data = request.get_json()
        code = data.get('code', '').strip().upper()
        name = data.get('name', '').strip()
        cost_center = data.get('cost_center', '').strip()

        if not code or not name:
            return jsonify({'success': False, 'message': 'Código y nombre son obligatorios.'}), 400

        existing = Department.query.filter(
            db.or_(Department.code == code, Department.name == name)
        ).first()
        if existing:
            return jsonify({'success': False, 'message': 'Ya existe un departamento con ese código o nombre.'}), 400

        new_dept = Department(
            code=code,
            name=name,
            cost_center=cost_center or None,
            is_active=1
        )
        db.session.add(new_dept)
        db.session.commit()

        log_action('DEPARTMENT_CREATE', 'department', new_dept.id, {'code': code, 'name': name})

        return jsonify({
            'success': True,
            'id': new_dept.id,
            'label': f"{new_dept.code} - {new_dept.name}"
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500