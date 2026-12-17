# -*- coding: utf-8 -*-
"""Servicio de bolsa presupuestaria y saldo de honorarios.

El saldo se deriva de los contratos del año según su estado:

- ``RESERVADO``: contrato creado pero aún no emitido (descuento preventivo,
  fiel al flujo legal: "Reserva en Borrador").
- ``COMPROMETIDO``: contrato emitido en adelante (compromiso firme).
- ``TERMINADO_ANTICIPADO``: se prorratea el monto ejecutado hasta la fecha de
  término anticipado; solo la parte no ejecutada libera saldo.
- ``RECHAZADO``: libera el total.

El saldo disponible para una nueva contratación es
``monto_total - reservado - comprometido``.
"""
from datetime import datetime

from flask import current_app
from sqlalchemy import extract

from app import db
from app.models.bolsa import BolsaPresupuestaria
from app.models.contract import Contract

# Estados que representan un compromiso firme (decreto emitido en adelante).
COMMITTED_STATUSES = {'EMITIDO', 'SIAPER_PENDIENTE', 'REGISTRADO',
                      'EN_EJECUCION', 'FINALIZADO'}


def current_year():
    return datetime.now().year


def get_bolsa(anio=None):
    """Devuelve la bolsa del año indicado (o del año vigente)."""
    if anio is None:
        anio = current_year()
    return BolsaPresupuestaria.query.filter_by(anio=anio).first()


def _months_between(start, end):
    if not start or not end:
        return 0
    return (end.year - start.year) * 12 + (end.month - start.month) + 1


def _executed_amount(contrato):
    """Monto efectivamente ejecutado de un contrato terminado anticipadamente.

    Se prorratea por meses (mismo criterio inclusivo usado en el contrato).
    Si no hay fecha de término anticipado registrada, se considera ejecutado
    el total (criterio conservador: no libera saldo sin respaldo).
    """
    total = float(contrato.total_contract_amount or 0)
    start = contrato.start_date
    end = contrato.end_date
    term = getattr(contrato, 'early_termination_date', None)

    if not start or not end or not term:
        return total
    if term < start:
        return 0.0

    effective_end = min(term, end)
    months_total = _months_between(start, end)
    months_exec = _months_between(start, effective_end)
    if months_total <= 0:
        return total

    months_exec = max(0, min(months_exec, months_total))
    monthly = float(contrato.monthly_amount_gross or 0)
    if monthly > 0:
        executed = monthly * months_exec
    else:
        executed = total * (months_exec / months_total)

    return min(total, max(0.0, executed))


def _consumed_amount(contrato):
    """Monto que el contrato consume hoy del saldo (para excluirlo al editar)."""
    status = (contrato.status or 'BORRADOR').upper()
    if status == 'RECHAZADO':
        return 0.0
    if status == 'TERMINADO_ANTICIPADO':
        return _executed_amount(contrato)
    return float(contrato.total_contract_amount or 0)


def estado_bolsa(anio=None):
    """Calcula el estado completo de la bolsa de un año.

    Devuelve un dict con montos y contadores listo para plantillas/reportes.
    Funciona aunque no exista una bolsa definida (montos en cero).
    """
    if anio is None:
        anio = current_year()

    bolsa = get_bolsa(anio)
    contratos = Contract.query.filter(
        extract('year', Contract.start_date) == anio
    ).all()

    reservado = 0.0
    comprometido = 0.0
    liberado = 0.0
    reservados_count = 0
    comprometidos_count = 0
    terminados_count = 0
    liberados_count = 0

    for contrato in contratos:
        total = float(contrato.total_contract_amount or 0)
        status = (contrato.status or 'BORRADOR').upper()

        if status == 'RECHAZADO':
            liberado += total
            liberados_count += 1
        elif status == 'TERMINADO_ANTICIPADO':
            ejecutado = _executed_amount(contrato)
            comprometido += ejecutado
            liberado += max(0.0, total - ejecutado)
            terminados_count += 1
        elif status in COMMITTED_STATUSES:
            comprometido += total
            comprometidos_count += 1
        else:
            reservado += total
            reservados_count += 1

    monto_total = float(bolsa.monto_total or 0.0) if bolsa else 0.0
    disponible = monto_total - reservado - comprometido
    honorarios = reservado + comprometido
    tope = bolsa.tope_honorarios_10pct if bolsa else None
    excede_tope = tope is not None and honorarios > (tope + 0.5)

    umbral = float(current_app.config.get('BUDGET_LOW_BALANCE_ALERT_PCT', 20) or 0)
    pct_disponible = (disponible / monto_total * 100) if monto_total > 0 else None
    alerta_saldo_bajo = bool(
        umbral > 0 and pct_disponible is not None and pct_disponible <= umbral
    )

    return {
        'anio': anio,
        'existe': bolsa is not None,
        'bolsa': bolsa,
        'monto_total': monto_total,
        'reservado': reservado,
        'comprometido': comprometido,
        'liberado': liberado,
        'honorarios_anio': honorarios,
        'disponible': disponible,
        'reservados_count': reservados_count,
        'comprometidos_count': comprometidos_count,
        'terminados_count': terminados_count,
        'liberados_count': liberados_count,
        'gasto_remuneraciones_planta': float(bolsa.gasto_remuneraciones_planta or 0.0) if bolsa else 0.0,
        'tope_legal': tope,
        'excede_tope': excede_tope,
        'pct_disponible': pct_disponible,
        'umbral_alerta': umbral,
        'alerta_saldo_bajo': alerta_saldo_bajo,
    }


def gate_saldo(anio, monto, exclude_contract_id=None):
    """Valida si un monto cabe en el saldo disponible del año.

    Si no existe bolsa definida para el año, no bloquea (retorna ok=True con
    disponible None). En edición, ``exclude_contract_id`` libera el consumo
    actual del contrato antes de comparar (para terminados, solo lo ejecutado).

    Retorna ``(ok, disponible, mensaje_error)``.
    """
    bolsa = get_bolsa(anio)
    if not bolsa:
        return True, None, None

    disponible = estado_bolsa(anio)['disponible']

    if exclude_contract_id:
        contrato = db.session.get(Contract, exclude_contract_id)
        if contrato and contrato.start_date and contrato.start_date.year == anio:
            disponible += _consumed_amount(contrato)

    disponible = round(disponible, 2)
    monto = float(monto or 0)

    if monto <= disponible + 0.5:
        return True, disponible, None

    mensaje = (
        'Saldo insuficiente en la bolsa presupuestaria {anio}: el contrato '
        '(${monto:,.0f}) excede el saldo disponible (${disponible:,.0f}). '
        'Requiere ajuste o suplemento presupuestario.'
    ).format(anio=anio, monto=monto, disponible=disponible)
    return False, disponible, mensaje


def contract_has_cdp(contract):
    """Indica si el contrato (o su requerimiento) tiene un CDP registrado."""
    if contract is None:
        return False
    try:
        from app.models.budget import BudgetCertificate
    except Exception:
        return False
    try:
        if BudgetCertificate.query.filter_by(contract_id=contract.id).first() is not None:
            return True
    except Exception:
        pass
    req_id = getattr(contract, 'requerimiento_id', None)
    if req_id is not None:
        try:
            if BudgetCertificate.query.filter_by(requerimiento_id=req_id).first() is not None:
                return True
        except Exception:
            pass
    return False


def cdp_gate_enabled():
    """Devuelve True si el gate de CDP está activo (configurable)."""
    try:
        cfg = current_app.config
    except RuntimeError:
        return False
    if cfg.get('BUDGET_MODULE_INTEGRATION'):
        return True
    for key, value in list(cfg.items()):
        if 'CDP' in str(key).upper() and value:
            return True
    return False
