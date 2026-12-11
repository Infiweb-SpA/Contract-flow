# app/routes/dashboard.py
from flask import Blueprint, render_template, request
from app.auth.utils import login_required, get_current_user
from app.models.contract import Contract, STATUS_LABELS
from app.models.provider import ServiceProvider
from app.models.user import Department
from app.services.budget_service import estado_bolsa, current_year

dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/')
@login_required
def index():
    user = get_current_user()

    # ── Filtro por departamento ──
    selected_dept = request.args.get('dept', '', type=str)
    departments = Department.query.filter_by(is_active=1).order_by(Department.code).all()

    # ── Query base de contratos ──
    contracts_query = Contract.query

    if selected_dept:
        try:
            dept_id = int(selected_dept)
            contracts_query = contracts_query.filter(Contract.department_id == dept_id)
        except (ValueError, TypeError):
            pass

    total_contracts = contracts_query.count()
    total_providers = ServiceProvider.query.count()
    recent_contracts = contracts_query.order_by(Contract.id.desc()).limit(50).all()

    # ── Bolsa presupuestaria del año vigente ──
    bolsa = estado_bolsa(current_year())
    can_manage_budget = bool(user and user.role in ('FINANZAS_CONTROL', 'SUPERADMIN'))

    # ── Opciones del filtro por estado (todas las etiquetas conocidas) ──
    status_options = sorted(
        [(code, label) for code, label in STATUS_LABELS.items()],
        key=lambda item: item[1]
    )

    return render_template(
        'dashboard/index.html',
        total_contracts=total_contracts,
        total_providers=total_providers,
        recent_contracts=recent_contracts,
        departments=departments,
        selected_dept=selected_dept,
        bolsa=bolsa,
        current_year=bolsa['anio'],
        can_manage_budget=can_manage_budget,
        status_options=status_options,
        user=user
    )
