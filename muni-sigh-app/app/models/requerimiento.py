# -*- coding: utf-8 -*-
from datetime import datetime
from app import db

class Requerimiento(db.Model):
    __tablename__ = 'requerimientos'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id', ondelete='SET NULL'), nullable=True)
    solicitado_por = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    cometido = db.Column(db.Text, nullable=True)
    perfil_requerido = db.Column(db.String(255), nullable=True)
    plazo = db.Column(db.String(100), nullable=True)  # ej: "6 meses"
    monto_estimado = db.Column(db.Float, nullable=True)
    tipo_monto = db.Column(db.String(50), nullable=True)  # Sueldo bruto / Sueldo liquido
    duracion = db.Column(db.String(50), nullable=True)     # Mensual / Semestral / Anual
    justificacion = db.Column(db.Text, nullable=True)
    estado = db.Column(db.String(30), nullable=False, default='SOLICITADO')  # SOLICITADO/AUTORIZADO/RECHAZADO
    autorizado_por = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    fecha_autorizacion = db.Column(db.DateTime, nullable=True)
    decreto_delegacion = db.Column(db.String(100), nullable=True)
    observaciones = db.Column(db.Text, nullable=True)  # observaciones de autorización / motivo de rechazo
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    department = db.relationship('Department', foreign_keys=[department_id])
    solicitante = db.relationship('User', foreign_keys=[solicitado_por])
    autorizador = db.relationship('User', foreign_keys=[autorizado_por])

    def __repr__(self):
        return f"<Requerimiento {self.id} - {self.estado}>"
