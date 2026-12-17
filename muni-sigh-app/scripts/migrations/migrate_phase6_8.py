# -*- coding: utf-8 -*-
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    if 'municipalities' not in existing:
        cur.execute('''
            CREATE TABLE municipalities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug VARCHAR(50) NOT NULL UNIQUE,
                name VARCHAR(150) NOT NULL,
                rut VARCHAR(20),
                db_path VARCHAR(500),
                logo_path VARCHAR(500),
                address VARCHAR(255),
                region VARCHAR(100),
                phone VARCHAR(50),
                email VARCHAR(120),
                mayor_name VARCHAR(150),
                mayor_rut VARCHAR(20),
                secretary_name VARCHAR(150),
                secretary_rut VARCHAR(20),
                signature_policy VARCHAR(30) NOT NULL DEFAULT 'AGIL_INTERNA',
                document_profile VARCHAR(30) NOT NULL DEFAULT 'ESTANDAR_CGR',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL
            )
        ''')
        print('  + Tabla municipalities creada')
    else:
        print('  = Tabla municipalities ya existe')

    if 'clause_templates' not in existing:
        cur.execute('''
            CREATE TABLE clause_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                municipality_id INTEGER,
                code VARCHAR(50) NOT NULL,
                title VARCHAR(200) NOT NULL,
                body TEXT NOT NULL,
                profile VARCHAR(30) NOT NULL DEFAULT 'ESTANDAR_CGR',
                clause_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL,
                FOREIGN KEY (municipality_id) REFERENCES municipalities(id) ON DELETE SET NULL
            )
        ''')
        print('  + Tabla clause_templates creada')
    else:
        print('  = Tabla clause_templates ya existe')

    if 'siaper_registrations' not in existing:
        cur.execute('''
            CREATE TABLE siaper_registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contract_id INTEGER NOT NULL,
                fecha_emision_decreto DATE,
                plazo_limite DATE,
                estado VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE',
                responsable_user_id INTEGER,
                folio_registro VARCHAR(50),
                comprobante_path VARCHAR(500),
                created_at DATETIME NOT NULL,
                FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE CASCADE,
                FOREIGN KEY (responsable_user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        ''')
        print('  + Tabla siaper_registrations creada')
    else:
        print('  = Tabla siaper_registrations ya existe')

    conn.commit()
    conn.close()
    print('Migración FASE 6-8 completada.')

if __name__ == '__main__':
    migrate()
