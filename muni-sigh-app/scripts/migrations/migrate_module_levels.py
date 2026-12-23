# -*- coding: utf-8 -*-
"""
Migración idempotente para niveles de acceso por módulo (0/1/2).
Crea la tabla `role_module_permissions` si no existe y siembra los niveles
por defecto de los roles base (los mismos que usa el fallback en
app/auth/modules.py). Sin esta migración la app sigue funcionando con los
valores por defecto; al correrla quedan filas explícitas editables.
"""

import sqlite3
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from app.auth.modules import MODULES, DEFAULT_ROLE_MODULE_LEVELS  # noqa: E402

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')


def migrate():
    if not os.path.exists(DB_PATH):
        print(f'ERROR: no existe la base de datos: {DB_PATH}')
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS role_module_permissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role_name VARCHAR(50) NOT NULL,
            module VARCHAR(50) NOT NULL,
            level INTEGER NOT NULL DEFAULT 0,
            UNIQUE(role_name, module)
        )
    ''')
    print('  = Tabla role_module_permissions lista')

    inserted = 0
    for role_name, levels in DEFAULT_ROLE_MODULE_LEVELS.items():
        for module in MODULES:
            cur.execute('SELECT 1 FROM role_module_permissions WHERE role_name = ? AND module = ?',
                        (role_name, module))
            if cur.fetchone() is None:
                cur.execute('INSERT INTO role_module_permissions (role_name, module, level) VALUES (?, ?, ?)',
                            (role_name, module, levels.get(module, 0)))
                inserted += 1
    print(f'  + Niveles de módulo insertados: {inserted}')

    conn.commit()
    conn.close()
    print('Migración de niveles por módulo completada.')


if __name__ == '__main__':
    migrate()
