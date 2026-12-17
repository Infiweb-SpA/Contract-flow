# -*- coding: utf-8 -*-
"""Migración idempotente: fecha de término anticipado en contratos.

Agrega ``early_termination_date`` a ``contracts`` para prorratear el monto
ejecutado cuando un contrato pasa a TERMINADO_ANTICIPADO y liberar solo la
parte no ejecutada del saldo presupuestario.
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
    if 'contracts' not in existing:
        print('ERROR: tabla contracts no existe')
        conn.close()
        return
    cols = {row[1] for row in cur.execute("PRAGMA table_info(contracts)")}
    if 'early_termination_date' not in cols:
        cur.execute('ALTER TABLE contracts ADD COLUMN early_termination_date DATE')
        print('  + Columna contracts.early_termination_date agregada')
    else:
        print('  = Columna contracts.early_termination_date ya existe')
    conn.commit()
    conn.close()
    print('Migración término anticipado completada.')


if __name__ == '__main__':
    migrate()
