# -*- coding: utf-8 -*-
from datetime import datetime
from app import db

class SiaperRegistration(db.Model):
    __tablename__ = 'siaper_registrations'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    contract_id = db.Column(db.Integer, db.ForeignKey('contracts.id', ondelete='CASCADE'), nullable=False, index=True)
    fecha_emision_decreto = db.Column(db.Date, nullable=True)
    plazo_limite = db.Column(db.Date, nullable=True)
    estado = db.Column(db.String(20), nullable=False, default='PENDIENTE')  # PENDIENTE/ENVIADO/REGISTRADO/OBSERVADO
    responsable_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    folio_registro = db.Column(db.String(50), nullable=True)
    comprobante_path = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    contract = db.relationship('Contract', foreign_keys=[contract_id])
    responsable = db.relationship('User', foreign_keys=[responsable_user_id])
