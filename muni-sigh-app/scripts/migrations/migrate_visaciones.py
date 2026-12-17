# -*- coding: utf-8 -*-
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    if 'visacion_stages' not in existing:
        cur.execute('''
            CREATE TABLE visacion_stages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code VARCHAR(50) NOT NULL UNIQUE,
                name VARCHAR(150) NOT NULL,
                stage_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                department_id INTEGER,
                role_name VARCHAR(50),
                created_at DATETIME NOT NULL,
                FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL
            )
        ''')
        print('  + Tabla visacion_stages creada')
    else:
        print('  = Tabla visacion_stages ya existe')

    if 'visaciones' not in existing:
        cur.execute('''
            CREATE TABLE visaciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contract_id INTEGER NOT NULL,
                stage_id INTEGER,
                user_id INTEGER,
                accion VARCHAR(20) NOT NULL,
                observaciones TEXT,
                created_at DATETIME NOT NULL,
                FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE CASCADE,
                FOREIGN KEY (stage_id) REFERENCES visacion_stages(id) ON DELETE SET NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        ''')
        cur.execute('CREATE INDEX IF NOT EXISTS ix_visaciones_contract_id ON visaciones (contract_id)')
        print('  + Tabla visaciones creada')
    else:
        print('  = Tabla visaciones ya existe')

    # Seed etapas base
    stages = [
        ('RRHH', 'Recursos Humanos', 1, 'ADMIN_RRHH'),
        ('FINANZAS', 'Finanzas', 2, 'FINANZAS_CONTROL'),
        ('JURIDICA', 'Jurídica', 3, None),
        ('CONTROL', 'Control Interno', 4, None),
    ]
    inserted = 0
    for code, name, order, role in stages:
        cur.execute('SELECT 1 FROM visacion_stages WHERE code = ?', (code,))
        if cur.fetchone() is None:
            cur.execute(
                'INSERT INTO visacion_stages (code, name, stage_order, is_active, role_name, created_at) VALUES (?,?,?,?,?,datetime("now"))',
                (code, name, order, 1, role)
            )
            inserted += 1
    print(f'  + Etapas base insertadas: {inserted}')

    conn.commit()
    conn.close()
    print('Migración visaciones completada.')

if __name__ == '__main__':
    migrate()
