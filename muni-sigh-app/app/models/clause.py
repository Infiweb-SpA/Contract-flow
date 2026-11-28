# -*- coding: utf-8 -*-
from datetime import datetime
from app import db

class ClauseTemplate(db.Model):
    __tablename__ = 'clause_templates'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    municipality_id = db.Column(db.Integer, db.ForeignKey('municipalities.id', ondelete='SET NULL'), nullable=True)
    code = db.Column(db.String(50), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    profile = db.Column(db.String(30), nullable=False, default='ESTANDAR_CGR')  # ESTANDAR_CGR / CUNCO
    clause_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    municipality = db.relationship('Municipality', foreign_keys=[municipality_id])

    def __repr__(self):
        return f"<ClauseTemplate {self.code} - {self.profile}>"
