# -*- coding: utf-8 -*-
"""Migración idempotente: observaciones/motivo en requerimientos.

Agrega la columna ``observaciones`` a ``requerimientos`` para registrar
observaciones de la autorización o el motivo obligatorio del rechazo.
"""
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')


def migrate():
    if not os.path.exists(DB_PATH):
        print(f'ERROR: no existe la base de datos: {DB_PATH}')
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'requerimientos' not in existing:
        print('ERROR: tabla requerimientos no existe')
        conn.close()
        return
    cols = {row[1] for row in cur.execute("PRAGMA table_info(requerimientos)")}
    if 'observaciones' not in cols:
        cur.execute('ALTER TABLE requerimientos ADD COLUMN observaciones TEXT')
        print('  + Columna requerimientos.observaciones agregada')
    else:
        print('  = Columna requerimientos.observaciones ya existe')
    conn.commit()
    conn.close()
    print('Migración observaciones de requerimientos completada.')


if __name__ == '__main__':
    migrate()
