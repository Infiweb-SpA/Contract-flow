# -*- coding: utf-8 -*-
from datetime import datetime
from app import db

class Municipality(db.Model):
    __tablename__ = 'municipalities'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    slug = db.Column(db.String(50), nullable=False, unique=True, index=True)
    name = db.Column(db.String(150), nullable=False)
    rut = db.Column(db.String(20), nullable=True)
    db_path = db.Column(db.String(500), nullable=True)
    logo_path = db.Column(db.String(500), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    region = db.Column(db.String(100), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    email = db.Column(db.String(120), nullable=True)
    mayor_name = db.Column(db.String(150), nullable=True)
    mayor_rut = db.Column(db.String(20), nullable=True)
    secretary_name = db.Column(db.String(150), nullable=True)
    secretary_rut = db.Column(db.String(20), nullable=True)
    signature_policy = db.Column(db.String(30), nullable=False, default='AGIL_INTERNA')
    document_profile = db.Column(db.String(30), nullable=False, default='ESTANDAR_CGR')
    is_active = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self):
        return f"<Municipality {self.slug} - {self.name}>"
