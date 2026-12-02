# Resumen de Sesión — Contract Flow (SIGH-MUNI)

## Fecha
2026-12-02 (actualización: auditoría + cierre parcial de FASES 1/3/9)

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

### Cierre FASE 1 — WRITE_DENIED + firma por rol (2026-12-02)
- `_detect_denied_fields()` / `_report_write_denied()` en `contract_builder.py`: campos prohibidos se ignoran, se avisa con flash y se registran en bitácora (`WRITE_DENIED` con `denied_fields`).
- En edición no se avisa por campos reenviados sin cambio; `write_vistos` ahora gating real en edit.
- `WRITE_DENIED`, `DECREE_ISSUED`, `SIGNATURE_SECRETARY` agregados al catálogo de `notification_service` y al formateador de `audit_service`.
- Panel OTP de `preview_template.html` visible solo según `sign_options` (`pdf_generator.py`): USER/Alcalde/Prestador/Secretario; servidor sigue validando.
- Eliminados los modales de dibujo libre y su JS de `create.html`/`edit.html` (FASE 1.4).
- UI por rol (FASE 1.5): secciones `provider_data`, `budget`, `functions`, `vistos` y `change_status` se renderizan deshabilitadas con aviso "solo lectura para su rol" (fieldset + JS), usando `g.can_write`.

### Suite pytest base (FASE 9 adelantada)
- `tests/conftest.py`, `tests/test_csrf.py`, `tests/test_permissions.py`; `pytest`/`pytest-flask` en `requirements.txt`.
- `python -m pytest -q`: **30 passed** (CSRF, matriz rol×sección, WRITE_DENIED, permisos de firma) + 3 smoke de plantillas => **34 passed**.

### FASE 3.4 — correos
- `config.py`: falla en producción si `RESEND_TEST_TO` está definido o si `RESEND_FROM_EMAIL` usa `@resend.dev`. `.env.example` reparado y documentado.
- `change-email` envía OTP a la nueva dirección; nuevo `confirm-email` aplica el cambio solo tras verificar; `resend` y UI en `profile.html`.
- Token CSRF agregado al formulario de preferencias de notificaciones.

### Auditoría y documentación
- `AUDITORIA_RESULTADO.md` nuevo: discrepancias, P0/P1/P2 e ítems a re-marcar.
- Checkboxes de `plan_de_desarrollo.md` y `plan_brechas.md` sincronizados con el código real.

## Archivos clave modificados
- app/__init__.py, app/models/*, app/routes/*, app/templates/*, migrate_*.py, plan_de_desarrollo.md.

## Pendientes principales
- FASE 4: máquina de estados completa, gate CDP y vista de expediente unificado.
- FASE 5: descubrimiento con la muni, orden real de visaciones, carril de Control, UI de subrogaciones y alertas de estancamiento.
- FASE 6–8: multi-tenant, motor de plantillas/CONSIDERANDOS y SIAPER.
- FASE 9: ampliar tests, seguridad de uploads/secretos (P0), reescritura de README/docs y validación jurídica.
- Infra: publicar SPF/DKIM y fijar `RESEND_FROM_EMAIL` definitivo; vaciar `RESEND_TEST_TO` y rotar API key antes de producción.

## Próximos pasos sugeridos
1. Corregir los P0 de `AUDITORIA_RESULTADO.md` (correos, SECRET_KEY, uploads).
2. Completar FASE 4 (estados + expediente unificado + gate CDP).
3. Aplicar el cuestionario §8 de `plan_brechas.md` y cerrar FASE 5.
4. Seguir con FASE 6–9.

## Notas
- Credenciales de desarrollo estaticas: ver `muni-sigh-app/CREDENTIALS.md` y `muni-sigh-app/credentials.py` (superadmin@muni.cl / superadmin@123, etc.).
- Login incluye boton "ojito" para mostrar la contraseña mientras se mantiene presionado.
