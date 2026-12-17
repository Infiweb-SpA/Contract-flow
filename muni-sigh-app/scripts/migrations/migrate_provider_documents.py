# -*- coding: utf-8 -*-
"""
Migración idempotente FASE 2: antecedentes del prestador (ProviderDocument + catálogo de tipos).
"""
import sqlite3
import os
from app.models.provider import PROVIDER_DOC_TYPES, EXPRESS_KIT

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    if 'provider_document_types' not in existing:
        cur.execute('''
            CREATE TABLE provider_document_types (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code VARCHAR(50) NOT NULL UNIQUE,
                label VARCHAR(150) NOT NULL,
                is_required_express INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL
            )
        ''')
        print('  + Tabla provider_document_types creada')
    else:
        print('  = Tabla provider_document_types ya existe')

    if 'provider_documents' not in existing:
        cur.execute('''
            CREATE TABLE provider_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider_id INTEGER NOT NULL,
                doc_type VARCHAR(50) NOT NULL,
                file_path VARCHAR(500),
                original_filename VARCHAR(255),
                issue_date DATE,
                expiry_date DATE,
                verified_by_user_id INTEGER,
                verified_at DATETIME,
                status VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE',
                notes TEXT,
                created_at DATETIME NOT NULL,
                FOREIGN KEY (provider_id) REFERENCES service_providers(id) ON DELETE CASCADE,
                FOREIGN KEY (verified_by_user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        ''')
        cur.execute('CREATE INDEX IF NOT EXISTS ix_provider_documents_provider_id ON provider_documents (provider_id)')
        cur.execute('CREATE INDEX IF NOT EXISTS ix_provider_documents_doc_type ON provider_documents (doc_type)')
        print('  + Tabla provider_documents creada')
    else:
        print('  = Tabla provider_documents ya existe')

    # Seed catálogo de tipos
    inserted = 0
    for code, label in PROVIDER_DOC_TYPES:
        cur.execute('SELECT 1 FROM provider_document_types WHERE code = ?', (code,))
        if cur.fetchone() is None:
            cur.execute(
                'INSERT INTO provider_document_types (code, label, is_required_express, is_active, created_at) VALUES (?,?,?,?,datetime("now"))',
                (code, label, 1 if code in EXPRESS_KIT else 0, 1)
            )
            inserted += 1
    print(f'  + Tipos de documento insertados: {inserted}')

    conn.commit()
    conn.close()
    print('Migración provider documents completada.')

if __name__ == '__main__':
    migrate()
