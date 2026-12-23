# app/__init__.py
import os
import time
from flask import Flask, g, request, abort
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from app.config import Config

db = SQLAlchemy()
migrate = Migrate()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    CSRFProtect(app)

    # ── FASE 9: headers de seguridad ────────────────────────────────────────
    @app.after_request
    def _security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.headers.setdefault('X-XSS-Protection', '0')
        return response

    # ── FASE 9: rate limiting global simple (desactivado en tests) ──────────
    _GLOBAL_RATE = {}

    @app.before_request
    def _global_rate_limit():
        if app.config.get('TESTING'):
            return
        if request.path.startswith('/static'):
            return
        ip = request.remote_addr or 'unknown'
        now = time.time()
        window = 60.0
        max_hits = 240
        hits = [t for t in _GLOBAL_RATE.get(ip, []) if t > now - window]
        if len(hits) >= max_hits:
            abort(429)
        hits.append(now)
        _GLOBAL_RATE[ip] = hits

    # Crear carpeta de subidas de PDFs si no existe
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    # Inicializar extensiones
    db.init_app(app)
    migrate.init_app(app, db)

    # Habilitar llaves foráneas explícitamente en SQLite
    if 'sqlite' in app.config['SQLALCHEMY_DATABASE_URI']:
        from sqlalchemy import event
        from sqlalchemy.engine import Engine

        @event.listens_for(Engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

    # Asegurar que todas las tablas (incluidas las nuevas de Fase 3) existan
    with app.app_context():
        import importlib
        importlib.import_module('app.models')  # noqa: F401
        db.create_all()

    # ── Context Processor: Datos Institucionales ──────────────────────
    # Inyecta variables de municipalidad en TODAS las plantillas Jinja2.
    # Accesibles como {{ g.municipio_nombre }}, {{ g.mayor_name }}, etc.
    @app.before_request
    def load_municipal_globals():
        g.municipio_nombre = app.config.get('MUNICIPALITY_NAME', 'SIGH-MUNI')
        g.municipio_corto = app.config.get('MUNICIPALITY_SHORT', 'Municipalidad')
        g.municipio_rut = app.config.get('MUNICIPALITY_RUT', '')
        g.municipio_direccion = app.config.get('MUNICIPALITY_ADDRESS', '')
        g.municipio_region = app.config.get('MUNICIPALITY_REGION', '')
        g.municipio_telefono = app.config.get('MUNICIPALITY_PHONE', '')
        g.municipio_email = app.config.get('MUNICIPALITY_EMAIL', '')
        g.municipio_unidad = app.config.get('MUNICIPALITY_UNIT_NAME', '')
        g.mayor_name = app.config.get('MAYOR_NAME', '')
        g.mayor_rut = app.config.get('MAYOR_RUT', '')

        # FASE 6: config institucional desde BD (Municipality) si existe.
        try:
            from app.models.tenant import Municipality
            muni = Municipality.query.first()
            if muni:
                g.muni = muni
                if muni.name:
                    g.municipio_nombre = muni.name
                if muni.address:
                    g.municipio_direccion = muni.address
                if muni.region:
                    g.municipio_region = muni.region
                if muni.phone:
                    g.municipio_telefono = muni.phone
                if muni.email:
                    g.municipio_email = muni.email
                if muni.mayor_name:
                    g.mayor_name = muni.mayor_name
                if muni.mayor_rut:
                    g.mayor_rut = muni.mayor_rut
                g.municipality_profile = muni.document_profile or 'ESTANDAR_CGR'
                g.signature_policy = muni.signature_policy or app.config.get('SIGNATURE_POLICY', 'AGIL_INTERNA')
        except Exception:
            g.muni = None
            g.municipality_profile = 'ESTANDAR_CGR'
            g.signature_policy = app.config.get('SIGNATURE_POLICY', 'AGIL_INTERNA')

        # Permisos del usuario en sesión (para visibilidad en UI)
        from app.auth.utils import get_current_user
        user = get_current_user()
        g.user_perms = set()
        if user:
            try:
                from app.models.permission import RolePermission, Permission
                if user.role == 'SUPERADMIN':
                    g.user_perms = {p.name for p in Permission.query.all()}
                else:
                    rp_ids = {rp.permission_id for rp in RolePermission.query.filter_by(role_name=user.role).all()}
                    g.user_perms = {p.name for p in Permission.query.filter(Permission.id.in_(rp_ids)).all()} if rp_ids else set()
            except Exception:
                g.user_perms = set()

        # Niveles por módulo del rol (0/1/2): gobiernan visibilidad en navegación
        g.module_levels = {}
        if user:
            try:
                from app.auth.modules import get_all_module_levels
                g.module_levels = get_all_module_levels(user.role)
            except Exception:
                g.module_levels = {}

        # Helper de escritura por sección (FASE 1.5)
        _section_perm = {
            'provider_data': 'write_provider_data',
            'contract_terms': 'write_contract_terms',
            'functions': 'write_functions',
            'vistos': 'write_vistos',
            'budget': 'write_budget',
        }
        def _can_write(section):
            if not user:
                return False
            if user.role == 'SUPERADMIN' and not _section_perm.get(section, '').startswith('sign_'):
                return True
            perm = _section_perm.get(section)
            return bool(perm) and user.has_permission(perm)
        g.can_write = _can_write

    # Importación deferred de Blueprints
    from app.auth.routes import auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    from app.routes.files import files_bp
    app.register_blueprint(files_bp)

    from app.routes import register_routes
    register_routes(app)

    return app