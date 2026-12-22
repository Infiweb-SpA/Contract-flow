# -*- coding: utf-8 -*-
from datetime import datetime
from app import db


class ContractDistribution(db.Model):
    __tablename__ = 'contract_distributions'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    contract_id = db.Column(db.Integer, db.ForeignKey('contracts.id', ondelete='CASCADE'), nullable=False, index=True)
    recipient = db.Column(db.String(150), nullable=False)
    unit = db.Column(db.String(100), nullable=True)
    delivered_at = db.Column(db.DateTime, nullable=True)
    received_by = db.Column(db.String(150), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    contract = db.relationship('Contract', foreign_keys=[contract_id])

    def __repr__(self):
        return f"<ContractDistribution {self.id} - {self.recipient}>"