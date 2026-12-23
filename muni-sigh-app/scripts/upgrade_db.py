# -*- coding: utf-8 -*-
"""Consolidación de migraciones de BD (idempotente).

Ejecuta todas las migraciones one-off en un orden seguro. Cada migración
verifica columnas/tablas antes de alterar, por lo que es seguro re-ejecutar.

Uso (desde la raíz de muni-sigh-app):
    python scripts/upgrade_db.py
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Orden: primero roles y niveles por módulo, luego el resto por fase.
MIGRATIONS = [
    'migrate_rbac_fields',
    'migrate_module_levels',
    'migrate_cunco_fields',
    'migrate_phase3_signature',
    'migrate_phase4_contract_link',
    'migrate_phase4_expediente',
    'migrate_phase4_signature_otp',
    'migrate_phase5_notifications',
    'migrate_phase6_8',
    'migrate_phase6_notification_events',
    'migrate_phase7_decree_signature',
    'migrate_provider_documents',
    'migrate_provider_doc_categories',
    'migrate_requerimiento_observaciones',
    'migrate_subrogations',
    'migrate_visaciones',
    'migrate_bolsa_presupuestaria',
    'migrate_early_termination',
    'migrate_provider_comuna',
]

def main():
    import importlib
    for name in MIGRATIONS:
        mod = importlib.import_module('scripts.migrations.' + name)
        print('\n=== {} ==='.format(name))
        mod.migrate()
    print('\nTodas las migraciones completadas.')

if __name__ == '__main__':
    main()
