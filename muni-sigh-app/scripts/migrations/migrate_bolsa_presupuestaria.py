# -*- coding: utf-8 -*-
"""Migración idempotente: bolsa presupuestaria anual de honorarios.

Crea la tabla ``bolsas_presupuestarias`` si no existe. En arranques nuevos
``db.create_all()`` también la crea; este script sirve para bases existentes.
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
    if 'bolsas_presupuestarias' not in existing:
        cur.execute("""
            CREATE TABLE bolsas_presupuestarias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                anio INTEGER NOT NULL UNIQUE,
                monto_total FLOAT NOT NULL DEFAULT 0,
                gasto_remuneraciones_planta FLOAT,
                definido_por_user_id INTEGER,
                notas TEXT,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                FOREIGN KEY (definido_por_user_id) REFERENCES users (id) ON DELETE SET NULL
            )
        """)
        cur.execute("CREATE INDEX ix_bolsas_presupuestarias_anio ON bolsas_presupuestarias (anio)")
        print('  + Tabla bolsas_presupuestarias creada')
    else:
        print('  = Tabla bolsas_presupuestarias ya existe')
    conn.commit()
    conn.close()
    print('Migración bolsa presupuestaria completada.')


if __name__ == '__main__':
    migrate()
