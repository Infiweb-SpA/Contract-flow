# Credenciales de desarrollo (estaticas)

Estas credenciales son **fijas** y no deben modificarse. Fuente unica: `credentials.py`.

| Rol | Correo | Contraseña |
|---|---|---|
| SUPERADMIN | superadmin@muni.cl | superadmin@123 |
| ADMIN_RRHH | admin_rrhh@muni.cl | admin_rrhh@123 |
| ALCALDE | alcalde@muni.cl | alcalde@123 |
| AUDITOR | auditor@muni.cl | auditor@123 |
| FINANZAS_CONTROL | finanzas_control@muni.cl | finanzas_control@123 |
| HONORARIO | honorario@muni.cl | honorario@123 |
| JEFE_DEPTO | jefe_depto@muni.cl | jefe_depto@123 |
| JEFE_DIDECO | jefe_dideco@muni.cl | jefe_dideco@123 |
| SECRETARIO_MUNICIPAL | secretario@muni.cl | secretario@123 |

Para recrear los usuarios de prueba: `python scripts/seed_test_users.py`
Para datos demo (contratos): `python scripts/seed.py`
Para migraciones de BD: `python scripts/migrations/<nombre>.py`
Scripts de humo/dev: `scripts/dev/`
