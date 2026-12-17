# -*- coding: utf-8 -*-
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    if 'temporary_subrogations' not in existing:
        cur.execute('''
            CREATE TABLE temporary_subrogations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                absent_user_id INTEGER NOT NULL,
                subrogate_user_id INTEGER NOT NULL,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                decree_reference VARCHAR(100),
                justification TEXT,
                created_at DATETIME NOT NULL,
                FOREIGN KEY (absent_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (subrogate_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        ''')
        print('  + Tabla temporary_subrogations creada')
    else:
        print('  = Tabla temporary_subrogations ya existe')

    conn.commit()
    conn.close()
    print('Migración subrogaciones completada.')

if __name__ == '__main__':
    migrate()
