# -*- coding: utf-8 -*-
"""
Migración: separa la comuna del domicilio en la ficha del prestador.

Agrega ``service_providers.comuna``. El domicilio (calle y número) sigue en
``address``; la comuna se precarga en los contratos desde Antecedentes.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')


def migrate():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cols = {row[1] for row in cur.execute("PRAGMA table_info(service_providers)")}
    if 'comuna' not in cols:
        cur.execute('ALTER TABLE service_providers ADD COLUMN comuna VARCHAR(100)')
        print('  + Columna comuna agregada')
    else:
        print('  = Columna comuna ya existe')
    conn.commit()
    conn.close()
    print('Migración comuna completada.')


if __name__ == '__main__':
    migrate()
