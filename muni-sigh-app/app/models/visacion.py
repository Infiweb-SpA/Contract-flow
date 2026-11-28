# -*- coding: utf-8 -*-
from datetime import datetime
from app import db

class VisacionStage(db.Model):
    __tablename__ = 'visacion_stages'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    code = db.Column(db.String(50), nullable=False, unique=True, index=True)
    name = db.Column(db.String(150), nullable=False)
    stage_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Integer, nullable=False, default=1)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id', ondelete='SET NULL'), nullable=True)
    role_name = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    department = db.relationship('Department', foreign_keys=[department_id])


class Visacion(db.Model):
    __tablename__ = 'visaciones'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    contract_id = db.Column(db.Integer, db.ForeignKey('contracts.id', ondelete='CASCADE'), nullable=False, index=True)
    stage_id = db.Column(db.Integer, db.ForeignKey('visacion_stages.id', ondelete='SET NULL'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    accion = db.Column(db.String(20), nullable=False)  # VISAR/OBSERVAR/RECHAZAR
    observaciones = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    contract = db.relationship('Contract', foreign_keys=[contract_id])
    stage = db.relationship('VisacionStage', foreign_keys=[stage_id])
    user = db.relationship('User', foreign_keys=[user_id])
