# scripts/

Scripts auxiliares del proyecto Contract Flow (SIGH-MUNI).

## Estructura

- `seed.py` — siembra datos demo (contratos, prestadores, etc.).
- `seed_test_users.py` — recrea los usuarios de prueba por rol (ver `CREDENTIALS.md`).
- `migrations/` — scripts one-off de migración de BD (ALTER TABLE). **Legacy**: el esquema actual se crea automáticamente con `db.create_all()` en `app/__init__.py`. Estos scripts solo sirven para actualizar BDs desplegadas antes de la consolidación. Ejecutar con `python scripts/migrations/<nombre>.py`.
- `dev/` — scripts de humo/debug (`smoke_roles.py`, `debug_login.py`, `test_one.py`).
- `upgrade_db.py` — (pendiente) consolidación de todas las migraciones en un solo paso idempotente.

## Notas

- Ejecutar siempre desde la raíz de `muni-sigh-app/`.
- Hacer backup de `data/contract_flow.db` antes de correr migraciones.
- Las migraciones son idempotentes (verifican columnas antes de alterar).
