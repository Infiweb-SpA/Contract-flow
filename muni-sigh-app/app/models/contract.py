# app/models/contract.py
from datetime import datetime
from app import db


# ── Catálogo central de estados de contrato (código -> etiqueta) ──
STATUS_LABELS = {
    'REQUERIMIENTO': 'Requerimiento',
    'AUTORIZADO': 'Autorizado',
    'CDP_EMITIDO': 'CDP Emitido',
    'ANTECEDENTES_OK': 'Antecedentes OK',
    'BORRADOR': 'Borrador',
    'CREADO_PARA_FIRMA': 'Creado para Firma',
    'EN_VISACION': 'En Visacion',
    'VISADO': 'Visado',
    'OBSERVADO': 'Observado',
    'RECHAZADO': 'Rechazado',
    'INGRESADO': 'Ingresado',
    'EN_EJECUCION': 'En Ejecucion',
    'FINALIZADO': 'Finalizado',
    'EMITIDO': 'Emitido',
    'FIRMADO_EXTERNO': 'Firmado Externo',
    'EN_FIRMA': 'En Firma',
    'FIRMADO': 'Firmado',
    'SIAPER_PENDIENTE': 'SIAPER Pendiente',
    'REGISTRADO': 'Registrado',
    'REPARADO': 'Reparado',
    'TERMINADO_ANTICIPADO': 'Terminado Anticipado',
}


# ── Descripción de cada estado (tooltips informativos) ──
STATUS_DESCRIPTIONS = {
    'REQUERIMIENTO': 'Expediente iniciado con el requerimiento de la unidad solicitante.',
    'AUTORIZADO': 'El requerimiento fue autorizado por la autoridad competente.',
    'CDP_EMITIDO': 'Se registró el Certificado de Disponibilidad Presupuestaria.',
    'ANTECEDENTES_OK': 'La carpeta de antecedentes del prestador está completa y verificada.',
    'BORRADOR': 'Contrato en redacción, aún sin enviar a firma.',
    'CREADO_PARA_FIRMA': 'Contrato listo para iniciar el proceso de firma.',
    'EN_VISACION': 'El contrato está en revisión por las etapas de visación.',
    'VISADO': 'Todas las etapas de visación aprobaron el contrato.',
    'EN_FIRMA': 'En proceso de firma por el Alcalde y el Secretario Municipal.',
    'FIRMADO': 'Las firmas institucionales están completas.',
    'EMITIDO': 'Decreto numerado y firmado; el contrato queda emitido formalmente.',
    'SIAPER_PENDIENTE': 'Pendiente de registro en SIAPER.',
    'REGISTRADO': 'Registrado en SIAPER.',
    'EN_EJECUCION': 'Contrato vigente y en ejecución.',
    'FINALIZADO': 'Contrato ejecutado y cerrado.',
    'OBSERVADO': 'El contrato fue devuelto con observaciones y requiere correcciones.',
    'REPARADO': 'Las observaciones fueron corregidas; listo para nueva visación.',
    'RECHAZADO': 'El contrato fue rechazado y no continúa el proceso.',
    'INGRESADO': 'Contrato ingresado al sistema (flujo clásico).',
    'FIRMADO_EXTERNO': 'Documento firmado fuera del sistema (FEA) e ingresado.',
    'TERMINADO_ANTICIPADO': 'El contrato termina antes de la fecha original.',
}


# ── Máquina de estados: transiciones permitidas (fuente única) ──
VALID_TRANSITIONS = {
    'REQUERIMIENTO': ['AUTORIZADO', 'OBSERVADO', 'RECHAZADO'],
    'AUTORIZADO': ['CDP_EMITIDO', 'OBSERVADO', 'RECHAZADO'],
    'CDP_EMITIDO': ['ANTECEDENTES_OK', 'OBSERVADO', 'RECHAZADO'],
    'ANTECEDENTES_OK': ['BORRADOR', 'OBSERVADO', 'RECHAZADO'],
    'BORRADOR': ['CREADO_PARA_FIRMA', 'OBSERVADO', 'RECHAZADO'],
    'CREADO_PARA_FIRMA': ['INGRESADO', 'EN_VISACION', 'OBSERVADO', 'RECHAZADO'],
    'INGRESADO': ['EN_EJECUCION', 'OBSERVADO', 'RECHAZADO'],
    'EN_VISACION': ['VISADO', 'OBSERVADO', 'RECHAZADO'],
    'VISADO': ['EN_FIRMA', 'OBSERVADO', 'RECHAZADO'],
    'EN_FIRMA': ['FIRMADO', 'OBSERVADO', 'RECHAZADO'],
    'FIRMADO': ['EMITIDO', 'OBSERVADO', 'RECHAZADO'],
    'EMITIDO': ['SIAPER_PENDIENTE', 'REGISTRADO', 'OBSERVADO'],
    'SIAPER_PENDIENTE': ['REGISTRADO', 'OBSERVADO'],
    'REGISTRADO': ['EN_EJECUCION', 'OBSERVADO'],
    'EN_EJECUCION': ['FINALIZADO', 'TERMINADO_ANTICIPADO', 'OBSERVADO'],
    'OBSERVADO': ['BORRADOR', 'REPARADO', 'RECHAZADO'],
    'REPARADO': ['EN_VISACION', 'OBSERVADO', 'REPRESENTADO_POR_CONTROL'],
    'REPRESENTADO_POR_CONTROL': ['EN_VISACION', 'OBSERVADO'],
    'RECHAZADO': [],
    'FINALIZADO': [],
    'TERMINADO_ANTICIPADO': [],
    'FIRMADO_EXTERNO': ['EMITIDO', 'REGISTRADO', 'EN_EJECUCION', 'OBSERVADO'],
}


class Contract(db.Model):
    __tablename__ = 'contracts'

    id = db.Column(db.Integer, primary_key=True)
    provider_id = db.Column(db.Integer, db.ForeignKey('service_providers.id'), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=False)
    requerimiento_id = db.Column(db.Integer, db.ForeignKey('requerimientos.id', ondelete='SET NULL'), nullable=True)

    # ── Trazabilidad: quién creó y modificó ──
    created_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    last_modified_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)

    creation_type = db.Column(db.String(50), default='CREADO')
    contract_number = db.Column(db.String(50), unique=True, nullable=False)
    decline_number = db.Column(db.String(50), nullable=True)
    decline_date = db.Column(db.Date, nullable=True)
    early_termination_date = db.Column(db.Date, nullable=True)  # fecha de término anticipado (prorrateo de saldo)
    position_title = db.Column(db.String(150), nullable=False)
    program_name = db.Column(db.String(150), nullable=True)
    monthly_amount_gross = db.Column(db.Float, nullable=False)
    total_contract_amount = db.Column(db.Float, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)

    # ── Nuevos campos (estructura Freire) ──
    contract_date = db.Column(db.Date, nullable=True)
    budget_account = db.Column(db.String(50), nullable=True)
    sub_program = db.Column(db.String(30), nullable=True)
    cost_center = db.Column(db.String(30), nullable=True)
    payment_modality = db.Column(db.String(30), nullable=True, default='MENSUAL_FIJO')

    # ── Datos del Decreto Alcaldicio (estructura Cunco, página 2) ──
    provider_address = db.Column(db.String(255), nullable=True)      # Domicilio del prestador
    provider_comuna = db.Column(db.String(100), nullable=True)       # Comuna de domicilio
    hours_weekly = db.Column(db.Integer, nullable=True, default=44)  # Jornada horas semanales
    total_amount_words = db.Column(db.String(255), nullable=True)    # Monto total en palabras
    # ── Firmas del Decreto Alcaldicio (dibujo canvas, dataURL PNG) ──
    mayor_signature = db.Column(db.Text, nullable=True)              # Firma del Alcalde
    secretary_signature = db.Column(db.Text, nullable=True)          # Firma del Secretario Municipal

    pdf_file_path = db.Column(db.String(255), nullable=True)
    ocr_processed = db.Column(db.Integer, default=0)
    status = db.Column(db.String(30), default='BORRADOR')

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    provider = db.relationship('ServiceProvider', back_populates='contracts', lazy=True)
    department = db.relationship('Department', backref=db.backref('department_contracts', lazy=True))

    # ── Relaciones de trazabilidad ──
    created_by_user = db.relationship('User', foreign_keys=[created_by_user_id], lazy=True)
    last_modified_by_user = db.relationship('User', foreign_keys=[last_modified_by_user_id], lazy=True)

    functions = db.relationship('ContractFunction', backref='contract', cascade='all, delete-orphan', lazy=True,
                                order_by='ContractFunction.function_order')

    # ── Decretos y Antecedentes Previos (VISTOS) ──
    decrees = db.relationship('ContractDecree', backref='contract', cascade='all, delete-orphan', lazy=True,
                              order_by='ContractDecree.display_order')

    # ── Expediente pre-contractual (FASE 4) ──
    requerimiento = db.relationship('Requerimiento', foreign_keys=[requerimiento_id], lazy=True)

    # ── Firmas ágiles (rúbrica) con metadatos de validación ──
    signatures = db.relationship('ContractSignature', backref='contract', cascade='all, delete-orphan', lazy=True,
                                 order_by='ContractSignature.signed_at')

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def next_status_options(self):
        """Transiciones permitidas desde el estado actual: [(código, etiqueta)]."""
        return [(s, STATUS_LABELS.get(s, s))
                for s in VALID_TRANSITIONS.get(self.status or '', [])]

    def status_description(self, code):
        """Descripción legible de un estado (para tooltips)."""
        return STATUS_DESCRIPTIONS.get(code, '')

    @property
    def creation_type_label(self):
        labels = {
            'CREADO': 'Creado',
            'CARGADO_EXTERNO': 'Cargado Externo',
            'PROCESADO_OCR': 'Procesado OCR'
        }
        return labels.get(self.creation_type, self.creation_type)

    @property
    def payment_modality_label(self):
        labels = {
            'MENSUAL_FIJO': 'Mensual Fijo',
            'POR_PRODUCTO': 'Por Producto'
        }
        return labels.get(self.payment_modality, self.payment_modality or 'No definida')

    @property
    def duration_months(self):
        if self.start_date and self.end_date:
            return (self.end_date.year - self.start_date.year) * 12 + (self.end_date.month - self.start_date.month) + 1
        return 0

    @property
    def budget_code_full(self):
        parts = []
        if self.budget_account:
            parts.append(self.budget_account)
        if self.sub_program:
            parts.append(self.sub_program)
        if self.cost_center:
            parts.append(f"Centro de Costo {self.cost_center}")
        return ' '.join(parts) if parts else None

    def __repr__(self):
        return f"<Contract {self.contract_number} - {self.status}>"


class ContractFunction(db.Model):
    __tablename__ = 'contract_functions'

    id = db.Column(db.Integer, primary_key=True)
    contract_id = db.Column(db.Integer, db.ForeignKey('contracts.id'), nullable=False)
    function_order = db.Column(db.Integer, nullable=False)
    function_description = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<ContractFunction {self.function_order}: {self.function_description[:30]}...>"


class ContractSignature(db.Model):
    """Firma ágil (rúbrica) con metadatos inmutables de validación."""
    __tablename__ = 'contract_signatures'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    contract_id = db.Column(db.Integer, db.ForeignKey('contracts.id', ondelete='CASCADE'), nullable=False)

    # Firmante (sesión activa)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    operator_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    signer_kind = db.Column(db.String(20), nullable=True)  # USER, ALCALDE, PROVIDER, SECRETARY
    provider_id = db.Column(db.Integer, db.ForeignKey('service_providers.id', ondelete='SET NULL'), nullable=True)
    signer_rut = db.Column(db.String(20), nullable=False)
    signer_name = db.Column(db.String(200), nullable=False)
    signer_role = db.Column(db.String(50), nullable=True)
    signer_email = db.Column(db.String(120), nullable=True)
    verification_code_id = db.Column(db.Integer, db.ForeignKey('verification_codes.id', ondelete='SET NULL'), nullable=True)
    otp_verified_at = db.Column(db.DateTime, nullable=True)

    # Metadatos inmutables
    signed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ip_address = db.Column(db.String(64), nullable=True)
    ip = db.Column(db.String(64), nullable=True)  # alias
    user_agent = db.Column(db.Text, nullable=True)
    device_type = db.Column(db.String(50), nullable=True)
    device_info = db.Column(db.Text, nullable=True)
    document_hash = db.Column(db.String(64), nullable=False)
    document_hash_sha256 = db.Column(db.String(64), nullable=True)  # alias

    # Firma vectorial + validación
    signature_image = db.Column(db.Text, nullable=True)
    signature_data = db.Column(db.Text, nullable=True)  # alias
    validation_code = db.Column(db.String(64), nullable=False, unique=True)
    is_valid = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', foreign_keys=[user_id], backref='contract_signatures', lazy=True)
    operator = db.relationship('User', foreign_keys=[operator_user_id], lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'contract_id': self.contract_id,
            'user_id': self.user_id,
            'operator_user_id': self.operator_user_id,
            'signer_kind': self.signer_kind,
            'provider_id': self.provider_id,
            'signer_rut': self.signer_rut,
            'signer_name': self.signer_name,
            'signer_role': self.signer_role,
            'signer_email': self.signer_email,
            'verification_code_id': self.verification_code_id,
            'otp_verified_at': self.otp_verified_at.isoformat() if self.otp_verified_at else None,
            'signed_at': self.signed_at.isoformat() if self.signed_at else None,
            'timestamp': self.signed_at.isoformat() if self.signed_at else None,
            'ip_address': self.ip_address or self.ip,
            'ip': self.ip_address or self.ip,
            'user_agent': self.user_agent,
            'device_type': self.device_type,
            'document_hash': self.document_hash or self.document_hash_sha256,
            'document_hash_sha256': self.document_hash or self.document_hash_sha256,
            'sha256': self.document_hash or self.document_hash_sha256,
            'signature_image': self.signature_image or self.signature_data,
            'signature': self.signature_image or self.signature_data,
            'validation_code': self.validation_code,
            'is_valid': bool(self.is_valid),
        }

    def __repr__(self):
        return f"<ContractSignature {self.validation_code} by {self.signer_name}>"