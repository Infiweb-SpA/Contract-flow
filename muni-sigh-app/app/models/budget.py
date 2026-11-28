# -*- coding: utf-8 -*-
from datetime import datetime
from app import db

class BudgetCertificate(db.Model):
    __tablename__ = 'budget_certificates'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    folio = db.Column(db.String(50), nullable=True)
    emitido_por_unidad = db.Column(db.String(150), nullable=True)
    fecha = db.Column(db.Date, nullable=True)
    monto = db.Column(db.Float, nullable=True)
    budget_account = db.Column(db.String(100), nullable=True)
    subtitulo = db.Column(db.String(100), nullable=True)
    item = db.Column(db.String(100), nullable=True)
    programa = db.Column(db.String(150), nullable=True)
    pdf_path = db.Column(db.String(500), nullable=True)
    atestacion_10pct = db.Column(db.Integer, nullable=False, default=0)
    estado = db.Column(db.String(30), nullable=False, default='REGISTRADO')
    requerimiento_id = db.Column(db.Integer, db.ForeignKey('requerimientos.id', ondelete='SET NULL'), nullable=True)
    contract_id = db.Column(db.Integer, db.ForeignKey('contracts.id', ondelete='SET NULL'), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    requerimiento = db.relationship('Requerimiento', foreign_keys=[requerimiento_id])
    contract = db.relationship('Contract', foreign_keys=[contract_id])

    def __repr__(self):
        return f"<BudgetCertificate {self.id} - {self.folio}>"
