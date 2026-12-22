# app/config.py
import os

# Cargar variables de entorno desde .env (sin dependencias externas)
try:
    _env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env')
    if os.path.exists(_env_path):
        with open(_env_path, 'r', encoding='utf-8') as _f:
            for _line in _f:
                _line = _line.strip()
                if not _line or _line.startswith('#') or '=' not in _line:
                    continue
                _key, _val = _line.split('=', 1)
                _key = _key.strip()
                _val = _val.strip().strip('"').strip("'")
                if _key and _key not in os.environ:
                    os.environ[_key] = _val
except Exception:
    pass

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    # ── Seguridad y Base de Datos ──
    _secret = os.environ.get('SECRET_KEY')
    _dev_mode = os.environ.get('FLASK_ENV') == 'development' or os.environ.get('APP_ENV') == 'development' or os.environ.get('FLASK_DEBUG') == '1'
    # Fail-fast: en producción (o cuando no se declara explícitamente modo dev)
    # SECRET_KEY es obligatoria. Evita el fallback predecible en despliegues
    # que no fijan FLASK_ENV.
    if not _secret and not _dev_mode:
        raise RuntimeError('SECRET_KEY debe estar definida. Defina FLASK_ENV=development solo en desarrollo local.')
    SECRET_KEY = _secret or 'dev-secret-key-contract-flow-2026'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, '..', 'data', 'contract_flow.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ── Paths ──
    # Los uploads sensibles se guardan FUERA de static/ y se sirven por una
    # ruta autenticada (ver app/routes/files.py). Ver PLAN_P0_SEGURIDAD.md §1.
    UPLOAD_FOLDER = os.path.join(basedir, '..', 'data', 'uploads')
    ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png'}
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max

    # ── Datos Institucionales (Municipalidad) ──
    # Estas variables se inyectan en todas las plantillas vía context_processor.
    # Para desplegar en otra municipalidad, solo cambiar estos valores.
    MUNICIPALITY_NAME = os.environ.get('MUNICIPALITY_NAME') or 'Ilustre Municipalidad de Cunco'
    MUNICIPALITY_SHORT = os.environ.get('MUNICIPALITY_SHORT') or 'Municipalidad de Cunco'
    MUNICIPALITY_RUT = os.environ.get('MUNICIPALITY_RUT') or '69.191.000-8'
    MUNICIPALITY_ADDRESS = os.environ.get('MUNICIPALITY_ADDRESS') or 'Pedro Aguirre Cerda 600, Cunco.'
    MUNICIPALITY_REGION = os.environ.get('MUNICIPALITY_REGION') or 'Región de La Araucanía'
    MUNICIPALITY_PHONE = os.environ.get('MUNICIPALITY_PHONE') or ' +56 45 2200101'
    MUNICIPALITY_EMAIL = os.environ.get('MUNICIPALITY_EMAIL') or 'consulta@municipalidaddecunco.cl'
    MUNICIPALITY_UNIT_NAME = os.environ.get('MUNICIPALITY_UNIT_NAME') or 'Unidad de Personal Municipal'

    # ── Representante Legal (Alcalde) ──
    MAYOR_NAME = os.environ.get('MAYOR_NAME') or 'Cristian Moraga Lagos'
    MAYOR_RUT = os.environ.get('MAYOR_RUT') or '15.260.138-7'

    # ── Correo (Resend) ──
    # En producción el dominio remitente debe estar verificado en Resend
    # (registro DNS SPF/DKIM) y no puede usarse el dominio de prueba resend.dev
    # ni redirigirse todo a RESEND_TEST_TO (FASE 3.4).
    _is_production = os.environ.get('FLASK_ENV') == 'production'
    _resend_from = os.environ.get('RESEND_FROM_EMAIL') or 'onboarding@resend.dev'
    _resend_test_to = os.environ.get('RESEND_TEST_TO')
    if _is_production and _resend_test_to:
        raise RuntimeError('RESEND_TEST_TO no debe estar definido en producción: redirige todos los correos.')
    if _is_production and (not _resend_from or _resend_from.lower().endswith('@resend.dev')):
        raise RuntimeError(
            'RESEND_FROM_EMAIL debe usar un dominio verificado en Resend (SPF/DKIM); '
            'no se permite onboarding@resend.dev en producción.'
        )
    RESEND_API_KEY = os.environ.get('RESEND_API_KEY')
    RESEND_FROM_EMAIL = _resend_from
    RESEND_FROM_NAME = os.environ.get('RESEND_FROM_NAME') or 'Contract Flow - Municipalidad'
    RESEND_TEST_TO = _resend_test_to

    # ── OTP (código de un solo uso) ──
    OTP_EXPIRY_MINUTES = int(os.environ.get('OTP_EXPIRY_MINUTES') or 10)
    OTP_MAX_ATTEMPTS = int(os.environ.get('OTP_MAX_ATTEMPTS') or 5)
    OTP_LENGTH = int(os.environ.get('OTP_LENGTH') or 6)

    # ── Política de firma (FASE 3.2) ──
    SIGNATURE_POLICY = os.environ.get('SIGNATURE_POLICY') or 'AGIL_INTERNA'  # AGIL_INTERNA / FEA_EXTERNA / HIBRIDA

    # ── Módulo presupuestario pasivo (FASE 4.2) ──
    BUDGET_MODULE_INTEGRATION = False

    # ── Gate CDP (FASE 4.2) ──
    # Exige un CDP registrado para avanzar a visaciones/emisión. Configurable por
    # entorno o por flag en app.config (cualquier clave que contenga "CDP").
    def _env_bool(name, default=False):
        raw = os.environ.get(name)
        if raw is None:
            return default
        return str(raw).strip().lower() in ('1', 'true', 'yes', 'on', 'si', 'sí')

    REQUIRE_CDP_FOR_VISACION = _env_bool('REQUIRE_CDP_FOR_VISACION', False)
    REQUIRE_CDP_FOR_EMISSION = _env_bool('REQUIRE_CDP_FOR_EMISSION', False)
    REQUIRE_CDP_FOR_ADVANCE = _env_bool('REQUIRE_CDP_FOR_ADVANCE', False)
    REQUIRE_VISACION_FOR_EMISSION = _env_bool('REQUIRE_VISACION_FOR_EMISSION', False)
    # Porcentaje del saldo disponible bajo el cual se muestra alerta (0 = desactivada).
    BUDGET_LOW_BALANCE_ALERT_PCT = float(os.environ.get('BUDGET_LOW_BALANCE_ALERT_PCT') or 20)