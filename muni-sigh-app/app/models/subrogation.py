# -*- coding: utf-8 -*-
from datetime import datetime
from app import db

class TemporarySubrogation(db.Model):
    __tablename__ = 'temporary_subrogations'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    absent_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    subrogate_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    decree_reference = db.Column(db.String(100), nullable=True)
    justification = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    absent_user = db.relationship('User', foreign_keys=[absent_user_id])
    subrogate_user = db.relationship('User', foreign_keys=[subrogate_user_id])
