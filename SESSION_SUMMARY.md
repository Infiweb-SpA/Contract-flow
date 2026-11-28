# Resumen de Sesión — Contract Flow (SIGH-MUNI)

## Fecha
2026-11-28 (actualización)

## Trabajo realizado

### Corrección de arranque
- Eliminado Python 3.15 del sistema; se usa Python 3.9.
- Proyecto corre con `python app.py` desde `muni-sigh-app`.

### Decretos
- Catálogo: activar/desactivar solo para rol ALCALDE (backend + UI).
- Formulario: checkbox "Plantilla activa" solo visible para Alcalde y desmarcado por defecto.
- Backend ajustado para no desactivar decretos al editar por no-Alcalde.

### Gestión de Usuarios / Roles
- Tabla de usuarios ajustada (overflow-x-auto, nowrap, acciones en flex).
- Acciones de notificaciones/activación movidas a "Roles y Permisos".
- Tabla de usuarios ahora solo muestra "Contraseña".

### FASE 1 — Higiene previa y enforcement
- CSRFProtect global + inyección de tokens (forms/fetch).
- Eliminado `pdf_template.html` legacy.
- Validaciones servidor (fechas, montos, RUT) en create/edit/upload.
- Advertencia UI `hours_weekly`.
- Permisos por sección + rol `SECRETARIO_MUNICIPAL` (migración).
- Bypass SUPERADMIN no aplica a `sign_*`.
- Enforcement: sign-mayor solo ALCALDE, sign-provider con permiso, sign-secretary nuevo endpoint, otp/request con SECRETARY.
- Whitelist de campos en create/edit por permisos.
- Numeración del decreto asignada por Secretario (read-only en forms).
- Eliminación de firmas libres en POST.
- `can_write(section)` en contexto; panel Secretario en preview.

### FASE 2 — Antecedentes del prestador
- Modelos `ProviderDocument`, `ProviderDocumentType` + migración.
- Catálogo de 9 tipos + kit mínimo express.
- UI Antecedentes (lista, carpeta, upload, verificación, checklist).
- Permisos `write_provider_documents`, `verify_provider_documents`.
- Gate de kit mínimo en sign-secretary.

### FASE 3 — Firmas OTP
- Orden forzado prestador → Alcalde → Secretario.
- FEA upload + hash + estado FIRMADO_EXTERNO.
- `signature_policy` configurable.
- Página pública `/validar/<codigo>`.
- Seguridad OTP: email obligatorio, rate limiting, auditoría OTP, SECRET_KEY fail-fast.

### FASE 4 — Expediente
- Modelos `Requerimiento`, `BudgetCertificate`.
- Feature flag `BUDGET_MODULE_INTEGRATION`.

### FASE 5 — Visaciones
- Modelos `VisacionStage`, `Visacion`, `TemporarySubrogation`.

### FASE 6-8 — Fundaciones
- Modelos `Municipality`, `ClauseTemplate`, `SiaperRegistration`.
- Migraciones correspondientes.

## Archivos clave modificados
- app/__init__.py, app/models/*, app/routes/*, app/templates/*, migrate_*.py, plan_de_desarrollo.md.

## Pendientes principales
- Tests pytest (matriz de permisos, CSRF).
- UI de requerimientos/CDP/expediente unificado.
- Circuito de visaciones y subrogaciones (UI).
- Multi-tenant routing y onboarding.
- Motor de plantillas y SIAPER (UI/alertas).
- Endurecimiento comercial y docs (FASE 9).
- Validación de dominio Resend (infra).

## Próximos pasos sugeridos
1. Completar UI de FASE 4 (requerimientos/CDP).
2. Implementar circuito de visaciones (FASE 5).
3. Agregar tests pytest básicos.
4. Ejecutar auditoría con `AUDITORIA_PLAN_PROMPT.md`.

## Notas
- Se creó usuario de prueba `secretario@muni.cl` / `secretario123`.
- La contraseña del superadmin se restableció a `super123` (cambiar en producción).
