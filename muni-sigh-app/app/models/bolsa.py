# -*- coding: utf-8 -*-
"""Bolsa presupuestaria anual de honorarios.

Permite registrar el monto total destinado a honorarios por año y el gasto en
remuneraciones del personal de planta, base para calcular el tope legal del
artículo 13 de la Ley 19.280 (gasto anual en honorarios <= 10% del gasto en
remuneraciones de planta del presupuesto municipal).
"""
from datetime import datetime
from app import db


class BolsaPresupuestaria(db.Model):
    __tablename__ = 'bolsas_presupuestarias'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    anio = db.Column(db.Integer, nullable=False, unique=True, index=True)
    monto_total = db.Column(db.Float, nullable=False, default=0.0)
    # Base para el tope legal Ley 19.280 art. 13 (opcional, informativo).
    gasto_remuneraciones_planta = db.Column(db.Float, nullable=True)
    definido_por_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    notas = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    definido_por = db.relationship('User', foreign_keys=[definido_por_user_id])

    @property
    def tope_honorarios_10pct(self):
        """Tope legal anual de honorarios (10% de remuneraciones de planta)."""
        if self.gasto_remuneraciones_planta:
            return float(self.gasto_remuneraciones_planta) * 0.10
        return None

    def __repr__(self):
        return f"<BolsaPresupuestaria {self.anio} - {self.monto_total}>"
