# -*- coding: utf-8 -*-
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    if 'requerimientos' not in existing:
        cur.execute('''
            CREATE TABLE requerimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                department_id INTEGER,
                solicitado_por INTEGER,
                cometido TEXT,
                perfil_requerido VARCHAR(255),
                plazo VARCHAR(100),
                monto_estimado FLOAT,
                tipo_monto VARCHAR(50),
                duracion VARCHAR(50),
                justificacion TEXT,
                estado VARCHAR(30) NOT NULL DEFAULT 'SOLICITADO',
                autorizado_por INTEGER,
                fecha_autorizacion DATETIME,
                decreto_delegacion VARCHAR(100),
                created_at DATETIME NOT NULL,
                FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL,
                FOREIGN KEY (solicitado_por) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY (autorizado_por) REFERENCES users(id) ON DELETE SET NULL
            )
        ''')
        print('  + Tabla requerimientos creada')
    else:
        print('  = Tabla requerimientos ya existe')
        cols = {row[1] for row in cur.execute('PRAGMA table_info(requerimientos)').fetchall()}
        if 'tipo_monto' not in cols:
            cur.execute('ALTER TABLE requerimientos ADD COLUMN tipo_monto VARCHAR(50)')
            print('  + Columna tipo_monto agregada')
        if 'duracion' not in cols:
            cur.execute('ALTER TABLE requerimientos ADD COLUMN duracion VARCHAR(50)')
            print('  + Columna duracion agregada')

    if 'budget_certificates' not in existing:
        cur.execute('''
            CREATE TABLE budget_certificates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                folio VARCHAR(50),
                emitido_por_unidad VARCHAR(150),
                fecha DATE,
                monto FLOAT,
                budget_account VARCHAR(100),
                subtitulo VARCHAR(100),
                item VARCHAR(100),
                programa VARCHAR(150),
                pdf_path VARCHAR(500),
                atestacion_10pct INTEGER NOT NULL DEFAULT 0,
                estado VARCHAR(30) NOT NULL DEFAULT 'REGISTRADO',
                requerimiento_id INTEGER,
                contract_id INTEGER,
                created_at DATETIME NOT NULL,
                FOREIGN KEY (requerimiento_id) REFERENCES requerimientos(id) ON DELETE SET NULL,
                FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE SET NULL
            )
        ''')
        print('  + Tabla budget_certificates creada')
    else:
        print('  = Tabla budget_certificates ya existe')

    conn.commit()
    conn.close()
    print('Migración FASE 4 completada.')

if __name__ == '__main__':
    migrate()
