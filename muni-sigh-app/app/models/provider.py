# app/models/provider.py
from datetime import datetime
from app import db

# Catálogo configurable de tipos de documento (FASE 2)
PROVIDER_DOC_TYPES = [
    ('CEDULA', 'Cédula de Identidad'),
    ('CV', 'Currículum Vitae'),
    ('ANTECEDENTES_FINES_ESPECIALES', 'Certificado de Antecedentes para Fines Especiales'),
    ('TITULO_EXPERTO', 'Título Profesional / Certificado de Experto'),
    ('DJ_INHABILIDADES', 'Declaración Jurada de Inhabilidades'),
    ('AFP', 'Certificado de AFP'),
    ('SALUD', 'Certificado de Salud / Fonasa / Isapre'),
    ('SITUACION_MILITAR', 'Situación Militar'),
    ('OTRO', 'Otro documento'),
]

# Kit mínimo para contratación express
EXPRESS_KIT = {'CEDULA', 'DJ_INHABILIDADES', 'TITULO_EXPERTO'}

# Metadata por tipo: (category, sort_order, has_issue_date, has_expiry_date)
# category: OBLIGATORIO | PERSONAL_LABORAL | PREVISIONAL_SALUD | OTRO
PROVIDER_DOC_META = {
    'CEDULA':                         ('OBLIGATORIO',       10, 1, 1),
    'DJ_INHABILIDADES':               ('OBLIGATORIO',       20, 1, 0),
    'TITULO_EXPERTO':                 ('OBLIGATORIO',       30, 1, 0),
    'CV':                             ('PERSONAL_LABORAL',  40, 0, 0),
    'ANTECEDENTES_FINES_ESPECIALES':  ('PERSONAL_LABORAL',  50, 1, 1),
    'SITUACION_MILITAR':              ('PERSONAL_LABORAL',  60, 1, 0),
    'AFP':                            ('PREVISIONAL_SALUD', 70, 1, 1),
    'SALUD':                          ('PREVISIONAL_SALUD', 80, 1, 1),
    'OTRO':                           ('OTRO',              90, 1, 1),
}


def kit_express_ok(provider_id):
    docs = ProviderDocument.query.filter_by(provider_id=provider_id).all()
    by_type = {d.doc_type: d for d in docs}
    missing = []
    for t in EXPRESS_KIT:
        d = by_type.get(t)
        if not d or d.status != 'VERIFICADO':
            missing.append(t)
    return (len(missing) == 0, missing)


# Categorías para checklist de antecedentes
DOC_CATEGORY_LABELS = {
    'OBLIGATORIO': 'Obligatorios (kit mínimo express)',
    'PERSONAL_LABORAL': 'Personales y laborales',
    'PREVISIONAL_SALUD': 'Previsionales y salud',
    'OTRO': 'Otros',
}
DOC_CATEGORY_ORDER = ['OBLIGATORIO', 'PERSONAL_LABORAL', 'PREVISIONAL_SALUD', 'OTRO']


class ProviderDocumentType(db.Model):
    __tablename__ = 'provider_document_types'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    code = db.Column(db.String(50), nullable=False, unique=True, index=True)
    label = db.Column(db.String(150), nullable=False)
    is_required_express = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Integer, nullable=False, default=1)
    category = db.Column(db.String(40), nullable=False, default='OTRO')
    sort_order = db.Column(db.Integer, nullable=False, default=100)
    has_issue_date = db.Column(db.Integer, nullable=False, default=1)
    has_expiry_date = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    @property
    def category_label(self):
        return DOC_CATEGORY_LABELS.get(self.category or 'OTRO', self.category or 'Otros')


class ProviderDocument(db.Model):
    __tablename__ = 'provider_documents'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    provider_id = db.Column(db.Integer, db.ForeignKey('service_providers.id', ondelete='CASCADE'), nullable=False, index=True)
    doc_type = db.Column(db.String(50), nullable=False, index=True)
    file_path = db.Column(db.String(500), nullable=True)
    original_filename = db.Column(db.String(255), nullable=True)
    issue_date = db.Column(db.Date, nullable=True)
    expiry_date = db.Column(db.Date, nullable=True)
    verified_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    verified_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='PENDIENTE')  # PENDIENTE/VERIFICADO/RECHAZADO/VENCIDO
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    provider = db.relationship('ServiceProvider', backref=db.backref('documents', lazy=True, cascade='all, delete-orphan'))
    verified_by = db.relationship('User', foreign_keys=[verified_by_user_id])

    def __repr__(self):
        return f"<ProviderDocument {self.id} {self.doc_type} - {self.status}>"


class ServiceProvider(db.Model):
    __tablename__ = 'service_providers'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    rut = db.Column(db.String(20), nullable=False, unique=True, index=True)
    first_name = db.Column(db.String(100), nullable=False)
    paternal_last_name = db.Column(db.String(100), nullable=False)
    maternal_last_name = db.Column(db.String(100), nullable=True)
    email = db.Column(db.String(120), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    address = db.Column(db.Text, nullable=True)  # Domicilio: calle y número
    comuna = db.Column(db.String(100), nullable=True)  # Comuna del domicilio

    # ── Nuevos campos personales (Contrato Freire) ──
    profession_or_trade = db.Column(db.String(150), nullable=True)   # "Fonoaudiología"
    nationality = db.Column(db.String(50), nullable=True, default='Chilena')
    civil_status = db.Column(db.String(30), nullable=True)           # "Soltero/a", "Casado/a"
    birth_date = db.Column(db.Date, nullable=True)

    # ── Datos bancarios (info estática para depósito, NO para validación de pagos) ──
    bank_name = db.Column(db.String(100), nullable=True)
    account_type = db.Column(db.String(50), nullable=True)
    account_number = db.Column(db.String(50), nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    carpeta_pendiente = db.Column(db.Integer, nullable=False, default=0)  # 1 si falta kit mínimo verificado

    # Relación sincronizada con back_populates hacia Contract
    contracts = db.relationship('Contract', back_populates='provider', lazy=True, cascade="all, delete-orphan")

    @property
    def full_name(self):
        maternal = f" {self.maternal_last_name}" if self.maternal_last_name else ""
        return f"{self.first_name} {self.paternal_last_name}{maternal}"

    def __repr__(self):
        return f"<ServiceProvider {self.rut} - {self.full_name}>"