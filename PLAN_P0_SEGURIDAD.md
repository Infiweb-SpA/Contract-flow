# Plan P0 — Seguridad (Contract Flow / SIGH-MUNI)

Prioridad elegida por el usuario (2026-12-17). Bloqueante para producción según AUDITORIA_RESULTADO.md.

## Progreso

- [x] **1. Uploads privados** — implementado (config, file_storage, blueprint /files, handlers, plantillas, migración, tests).
- [ ] 2. SECRET_KEY obligatoria.
- [ ] 3. Correos / RESEND_TEST_TO / dominio.
- [ ] 4. Rate limiting OTP persistente + eventos.
- [ ] 5. Gates de estado/emisión.

## 1. Uploads privados (mover fuera de /static, servir autenticado, randomizar nombres)

Problema: UPLOAD_FOLDER = app/static/uploads se sirve por /static/ sin auth; paths como uploads/prov1_CEDULA_archivo.pdf.

Cambios:
- app/config.py: UPLOAD_FOLDER = os.path.join(basedir, '..', 'data', 'uploads') (fuera de static). Crear en create_app.
- Estandarizar guardado: todos los handlers (providers.py, expediente.py, contract_builder.py para FEA/OCR) usan uuid4().hex + extension validada. Helper save_upload(file, subdir) en app/services/file_storage.py.
- Validacion: extension permitida + magic bytes (%PDF) + tamano (MAX_CONTENT_LENGTH).
- Nuevo endpoint autenticado GET /files/<path:relpath> (blueprint files) con login, path seguro (sin ..), permiso por tipo, send_file con Cache-Control: private.
- Plantillas: antecedentes_folder.html y cdp_detail.html -> url_for('files.serve', ...).
- Guardar paths relativos al UPLOAD_FOLDER (sin prefijo uploads/). Migracion de datos: script migrate_uploads_to_private.py mueve archivos y actualiza columnas.
- Tests: anonimo 401/403, autenticado 200, path traversal 400/404.

## 2. SECRET_KEY obligatoria (eliminar fallback dev)

- app/config.py: eliminar or 'dev-secret-key-...'. Lanzar RuntimeError siempre si no esta definida. TestConfig ya define SECRET_KEY.
- Procfile/nixpacks.toml/Dockerfile: inyectar SECRET_KEY y FLASK_ENV=production.
- .env.example: SECRET_KEY obligatorio con instruccion de generar.
- Tests: arrancar app sin SECRET_KEY -> error.

## 3. Correos: desactivar RESEND_TEST_TO y verificar dominio (infra + codigo)

Codigo:
- config.py: mantener fail-fast en prod. Anadir log de advertencia al arrancar si RESEND_TEST_TO activo en cualquier entorno.
- email_service.py: si RESEND_TEST_TO activo, loguear warning por cada envio.
- .env.example: documentar RESEND_FROM_EMAIL con dominio verificado, RESEND_TEST_TO vacio en prod, rotacion de API key.

Infra (tarea del usuario):
- Vaciar RESEND_TEST_TO en .env de produccion.
- Rotar la API key expuesta.
- Verificar dominio en Resend (SPF/DKIM) y fijar RESEND_FROM_EMAIL.

## 4. Rate limiting OTP persistente + eventos faltantes

- otp_service.py: reemplazar _RATE_STORE (dict en memoria) por tabla OtpRateLimit o flask-limiter con storage. Recomendacion: tabla simple, persistente entre workers.
- Agregar OTP_RATE_LIMIT_ENABLED (default True), respetado en tests.
- Eventos faltantes: SIGNATURE_OTP_INVALID, PROVIDER_EMAIL_MISSING en notification_service y audit_service.
- Marcar required en input m_email del modal de prestador (create.html, edit.html, quick-add).

## 5. Gates de estado/emision (P0 legal, enlace con FASE 4)

- change-status: bloquear transiciones a INGRESADO/EN_EJECUCION si el contrato no esta EMITIDO.
- sign-secretary: ademas del kit minimo, exigir CDP (flag REQUIRE_CDP_FOR_EMISSION) y visaciones completas (cuando FASE 5 activa) — gates configurables.
- Documentar como puente hacia FASE 4.

## 6. Tests a anadir

- tests/test_uploads.py
- tests/test_config.py
- tests/test_otp_rate_limit.py
- Ampliar tests/test_permissions.py (gates de estado).

## Orden de implementacion

1. Uploads privados.
2. SECRET_KEY.
3. Rate limiting OTP persistente + eventos.
4. Email required en modal + eventos OTP.
5. Gates de estado/emision.
6. Infra de correos (tarea del usuario).

## Riesgos / notas

- Migrar archivos existentes requiere script y backup de data/contract_flow.db + static/uploads.
- Cambiar UPLOAD_FOLDER rompe tests que usan TestConfig.UPLOAD_FOLDER (ya definido, OK).
- Endpoint /files/... debe mantener compatibilidad con archivos guardados antes de la migracion.
- No borrar static/uploads hasta verificar migracion.
