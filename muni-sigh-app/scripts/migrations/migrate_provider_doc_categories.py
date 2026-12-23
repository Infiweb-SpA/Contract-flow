# -*- coding: utf-8 -*-
"""
Migración idempotente: categorías y política de fechas para tipos de documento de prestador.

Agrega a provider_document_types:
- category (TEXT)
- sort_order (INTEGER)
- has_issue_date (INTEGER)
- has_expiry_date (INTEGER)

Y rellena valores por defecto para los tipos conocidos.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

# (category, sort_order, has_issue_date, has_expiry_date)
META = {
    'CEDULA':                         ('OBLIGATORIO',       10, 1, 1),
    'DJ_INHABILIDADES':               ('OBLIGATORIO',       20, 1, 0),
    'TITULO_EXPERTO':                 ('OBLIGATORIO',       30, 1, 0),
    'CV':                             ('PERSONAL_LABORAL',  40, 0, 0),
    'ANTECEDENTES_FINES_ESPECIALES':  ('PERSONAL_LABORAL',  50, 1, 1),
    'SITUACION_MILITAR':              ('PERSONAL_LABORAL',  60, 1, 0),
    'AFP':                            ('PREVISIONAL_SALUD', 70, 1, 1),
    'SALUD':                          ('PREVISIONAL_SALUD', 80, 1, 1),
    'OTRO':                           ('OTRO',              90, 1, 1),
}


def _columns(cur, table):
    return {row[1] for row in cur.execute(f"PRAGMA table_info({table})")}


def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing_tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'provider_document_types' not in existing_tables:
        print('  = provider_document_types no existe; nada que migrar')
        conn.close()
        return

    cols = _columns(cur, 'provider_document_types')
    to_add = [
        ('category', "ALTER TABLE provider_document_types ADD COLUMN category VARCHAR(40) NOT NULL DEFAULT 'OTRO'"),
        ('sort_order', "ALTER TABLE provider_document_types ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 100"),
        ('has_issue_date', "ALTER TABLE provider_document_types ADD COLUMN has_issue_date INTEGER NOT NULL DEFAULT 1"),
        ('has_expiry_date', "ALTER TABLE provider_document_types ADD COLUMN has_expiry_date INTEGER NOT NULL DEFAULT 1"),
    ]
    for name, sql in to_add:
        if name not in cols:
            cur.execute(sql)
            print(f'  + Columna {name} agregada')
        else:
            print(f'  = Columna {name} ya existe')

    # Actualizar metadatos conocidos
    updated = 0
    for code, (category, sort_order, has_issue, has_expiry) in META.items():
        cur.execute(
            """UPDATE provider_document_types
               SET category=?, sort_order=?, has_issue_date=?, has_expiry_date=?
               WHERE code=?""",
            (category, sort_order, has_issue, has_expiry, code)
        )
        updated += cur.rowcount
    print(f'  + Tipos actualizados: {updated}')

    conn.commit()
    conn.close()
    print('Migración provider doc categories completada.')


if __name__ == '__main__':
    migrate()
