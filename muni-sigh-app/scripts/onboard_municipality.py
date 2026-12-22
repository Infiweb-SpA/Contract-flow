# -*- coding: utf-8 -*-
"""Onboarding básico de una nueva municipalidad (FASE 6).

Crea el registro institucional en la BD actual. El aislamiento real por BD
(multi-tenant completo) se implementará en una iteración posterior; por ahora
este script deja la muni lista para configurar en /admin/municipality.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app, db
from app.models.tenant import Municipality


def main():
    if len(sys.argv) < 3:
        print('Uso: python scripts/onboard_municipality.py <slug> <nombre> [rut]')
        return
    slug = sys.argv[1]
    name = sys.argv[2]
    rut = sys.argv[3] if len(sys.argv) > 3 else None

    app = create_app()
    with app.app_context():
        existing = Municipality.query.filter_by(slug=slug).first()
        if existing:
            print('La municipalidad ya existe:', existing.name)
            return
        m = Municipality(slug=slug, name=name, rut=rut, is_active=1)
        db.session.add(m)
        db.session.commit()
        print('Municipalidad creada:', m.id, m.slug, m.name)


if __name__ == '__main__':
    main()