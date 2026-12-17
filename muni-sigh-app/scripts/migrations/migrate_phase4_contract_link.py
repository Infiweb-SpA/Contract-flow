# -*- coding: utf-8 -*-
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cols = {row[1] for row in cur.execute("PRAGMA table_info(contracts)").fetchall()}
    if 'requerimiento_id' not in cols:
        cur.execute('ALTER TABLE contracts ADD COLUMN requerimiento_id INTEGER REFERENCES requerimientos(id) ON DELETE SET NULL')
        print('  + Columna contracts.requerimiento_id agregada')
    else:
        print('  = Columna contracts.requerimiento_id ya existe')
    conn.commit()
    conn.close()
    print('Migración FASE 4 (link contrato-requerimiento) completada.')

if __name__ == '__main__':
    migrate()