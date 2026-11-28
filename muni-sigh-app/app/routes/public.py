# -*- coding: utf-8 -*-
from flask import Blueprint, render_template
from app.models.contract import ContractSignature

public_bp = Blueprint('public', __name__)


@public_bp.route('/validar/<codigo>')
def validar_firma(codigo):
    sig = ContractSignature.query.filter_by(validation_code=codigo).first()
    return render_template('public/validar.html', sig=sig, codigo=codigo)
