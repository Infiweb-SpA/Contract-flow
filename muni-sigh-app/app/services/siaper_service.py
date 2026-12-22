# -*- coding: utf-8 -*-
"""Cómputo de plazo SIAPER: 15 días hábiles con feriados de Chile."""
from datetime import date, timedelta

# Feriados Chile 2026-2027 (aprox). Se pueden ampliar.
_FERIADOS = {
    date(2026,1,1), date(2026,4,3), date(2026,4,4), date(2026,5,1),
    date(2026,5,21), date(2026,6,29), date(2026,7,16), date(2026,8,15),
    date(2026,9,18), date(2026,9,19), date(2026,10,12), date(2026,10,31),
    date(2026,11,1), date(2026,12,8), date(2026,12,25),
    date(2027,1,1), date(2027,4,2), date(2027,4,3), date(2027,5,1),
    date(2027,5,21), date(2027,6,28), date(2027,7,16), date(2027,8,15),
    date(2027,9,18), date(2027,9,19), date(2027,10,11), date(2027,10,31),
    date(2027,11,1), date(2027,12,8), date(2027,12,25),
}

def es_feriado(d):
    return d in _FERIADOS or d.weekday() >= 5  # sáb/dom

def plazo_15_dias_habiles(fecha_inicio):
    if not fecha_inicio:
        return None
    d = fecha_inicio
    count = 0
    while count < 15:
        d = d + timedelta(days=1)
        if not es_feriado(d):
            count += 1
    return d

def dias_restantes(plazo_limite):
    if not plazo_limite:
        return None
    return (plazo_limite - date.today()).days