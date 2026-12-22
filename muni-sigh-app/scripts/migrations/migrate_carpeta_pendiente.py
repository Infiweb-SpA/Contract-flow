# -*- coding: utf-8 -*-
"""
Migración FASE 2: flag carpeta_pendiente en service_providers.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cols = {row[1] for row in cur.execute("PRAGMA table_info(service_providers)")}
    if 'carpeta_pendiente' not in cols:
        cur.execute('ALTER TABLE service_providers ADD COLUMN carpeta_pendiente INTEGER NOT NULL DEFAULT 0')
        print('  + Columna carpeta_pendiente agregada')
    else:
        print('  = Columna carpeta_pendiente ya existe')
    conn.commit()
    conn.close()
    print('Migración carpeta_pendiente completada.')

if __name__ == '__main__':
    migrate()