# -*- coding: utf-8 -*-
"""
Migración idempotente: tabla `roles` base del sistema.

El acceso se gobierna solo por niveles por módulo (0/1/2, ver
`migrate_module_levels.py`); ya no existen permisos granulares por acción.
Esta migración crea la tabla `roles` si falta y siembra los roles base.
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'contract_flow.db')

BASE_ROLES = [
    'SUPERADMIN',
    'ADMIN_RRHH',
    'JEFE_DEPTO',
    'FINANZAS_CONTROL',
    'AUDITOR',
    'ALCALDE',
    'SECRETARIO_MUNICIPAL',
]


def migrate():
    if not os.path.exists(DB_PATH):
        print(f'ERROR: no existe la base de datos: {DB_PATH}')
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    existing = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    # 1. Crear tabla roles
    if 'roles' not in existing:
        cur.execute('''
            CREATE TABLE roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name VARCHAR(50) NOT NULL UNIQUE,
                description TEXT,
                is_base INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL
            )
        ''')
        print('  + Tabla roles creada')
    else:
        print('  = Tabla roles ya existe')

    # 2. Insertar roles base
    inserted_roles = 0
    for role_name in BASE_ROLES:
        cur.execute('SELECT 1 FROM roles WHERE name = ?', (role_name,))
        if cur.fetchone() is None:
            cur.execute('INSERT INTO roles (name, description, is_base, created_at) VALUES (?, ?, 1, datetime("now"))',
                        (role_name, f'Rol base del sistema {role_name}'))
            inserted_roles += 1
    print(f'  + Roles base insertados: {inserted_roles}')

    conn.commit()
    conn.close()
    print('Migración de roles base completada.')


if __name__ == '__main__':
    migrate()
