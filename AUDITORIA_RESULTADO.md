# Informe de Auditoría — Plan de Desarrollo vs. Código (SIGH-MUNI / Contract Flow)

> **Fecha:** 2026-12-02
> **Alcance:** `plan_de_desarrollo.md` (Partes A–D), `plan_brechas.md` (§1–§10), `SESSION_SUMMARY.md`, `AUDITORIA_PLAN_PROMPT.md` y código en `muni-sigh-app/`.
> **Método:** revisión estática de modelos, rutas, plantillas, migraciones y configuración. No se ejecutó el flujo completo contra el piloto.
> **Estado de este informe:** refleja el código **después** de las correcciones de esta sesión (WRITE_DENIED, panel de firma por rol, verificación de email y fail-fast de correo en producción).

---

## 1. Resumen ejecutivo

El código está más avanzado que los checkboxes: FASE 1 (CSRF, RBAC por sección, Secretario, OTP), FASE 2 (carpeta + gate de kit mínimo), la base de FASE 3 (OTP, orden de firmas, validación pública), FASE 4 (requerimiento/CDP) y FASE 5 (modelos de visación y subrogación) existen en distinto grado. En cambio, **la máquina de estados completa, el gate de CDP, la UI de subrogaciones, multi-tenant, el motor de plantillas y SIAPER siguen pendientes**.

Antes de esta sesión, `plan_de_desarrollo.md` sobremarcaba varios ítems (`can_write`, correlativo anual, `SECRET_KEY`, `RESEND_TEST_TO`, email obligatorio, FEA, `signature_policy`) y `plan_brechas.md` no registraba avance alguno en FASES 1–9. Se corrigen ambos documentos en esta entrega.

Riesgo P0 vigente: **-secretos y correos de prueba en `.env`**, **uploads servidos públicamente desde `/static`** y **saltos de estado sin decreto emitido**.

---

## 2. Discrepancias plan ↔ código

| Ítem del plan | Estado real | Evidencia / observación |
|---|---|---|
| FASE 1.0 CSRF global | Implementado | `app/__init__.py` CSRFProtect; inyección automática en `base.html`. |
| FASE 1.2 whitelist + `WRITE_DENIED` | **Implementado en esta sesión** | `app/routes/contract_builder.py`: `_detect_denied_fields`, `_report_write_denied`, llamadas en create/edit; `notification_service.py` catálogo actualizado. |
| FASE 1.2 `sign-mayor` solo ALCALDE | Parcial | El decorador aún acepta `SUPERADMIN`; el bloqueo real depende de `has_permission('sign_mayor')` y del seed. |
| FASE 1.3 correlativo anual | Parcial | Cuenta **todos** los años (`Contract.query...count()+1`), no solo el año; formato no configurable. |
| FASE 1.5 `can_write` + candados en UI | **Implementado (2026-12-02)** | `g.can_write` se usa en `create.html`/`edit.html` para deshabilitar `provider_data`, `budget`, `functions`, `vistos` y `change_status` con aviso de solo lectura. |
| FASE 1.5 modal de firma por rol | **Implementado en esta sesión** | `pdf_generator._signature_options()` + `preview_template.html` muestran solo los botones permitidos; el servidor sigue validando rol/permiso/OTP. |
| FASE 1.4 firmas libres | Implementado | En esta sesión se eliminaron los modales de dibujo y su JS de `create.html`/`edit.html`. |
| FASE 2 semáforo de vencimiento en Antecedentes | Parcial | Solo calcula `express_ok`; sin `VENCIDO` ni filtros. |
| FASE 2 checklist en ficha / DJ inhabilidades / alertas | Pendiente | No hay código. |
| FASE 2 email obligatorio en modal | Parcial | El servidor rechaza email vacío; el input `m_email` no tiene `required`. |
| FASE 3 orden de firmas + `/validar` | Implementado | Endpoints validan predecesores; ruta pública activa. |
| FASE 3 `signature_policy` / FEA completa | Parcial | Config y columna existen, pero ningún endpoint consulta la política; la FEA no tiene entidad de firma propia. |
| FASE 3 auditoría OTP | Parcial | `OTP_REQUESTED/VERIFIED/FAILED` sí; faltan `SIGNATURE_OTP_INVALID`, `PROVIDER_EMAIL_MISSING`. Rate limiting en memoria. |
| FASE 3.4 dominio Resend / `RESEND_TEST_TO` | **Corregido en esta sesión (código)** | `config.py` falla en producción si `RESEND_TEST_TO` está definido o si `RESEND_FROM_EMAIL` termina en `@resend.dev`. Falta la tarea de infra: publicar SPF/DKIM y fijar el dominio real. |
| FASE 3.4 verificación de email nuevo | **Implementado en esta sesión** | `change-email` envía OTP al correo nuevo; `confirm-email` aplica el cambio solo tras verificar. |
| FASE 4 requerimiento/CDP | Implementado (modelos + UI básica) | `app/routes/expediente.py`, modelos y plantillas. |
| FASE 4 máquina de estados / gate CDP / expediente unificado | Pendiente | Solo transiciones lineales en `change-status`. |
| FASE 5 circuito con orden y permisos por etapa | Parcial | `visacion_accion` no impone orden real ni permisos `write_*`. |
| FASE 5 carril Control, UI subrogaciones, alertas | Pendiente | Modelos sin UI ni job. |
| FASE 6–8 multi-tenant, plantillas, SIAPER | Solo modelos base | `Municipality`, `ClauseTemplate`, `SiaperRegistration`; sin rutas ni aislamiento. |
| FASE 9 suite pytest | Base **implementada en esta sesión** (34 tests verdes) | `tests/`: CSRF, matriz de permisos, `WRITE_DENIED` y smoke de plantillas. Faltan tenant, estados, gates, OTP, SIAPER y OCR. |
| FASE 9 docs | Pendiente | `README.md` aún describe módulo de pagos eliminado. `.env.example` estaba corrupto; se reparó. |

---

## 3. Riesgos críticos (P0)

1. **Correos y OTP redirigidos a un tercero.** `.env` tiene `RESEND_TEST_TO` activo; `email_service.py` redirige **todos** los correos, incluidos códigos de firma. El nuevo fail-fast solo protege producción (`FLASK_ENV=production`); en desarrollo el riesgo reside en el destinatario de prueba. **Acción de infra:** vaciar `RESEND_TEST_TO`, rotar la API key expuesta en `.env` y verificar el dominio en Resend.
2. **`SECRET_KEY` con fallback predecible.** El fail-fast depende de `FLASK_ENV=production`, que no está en `.env`, `Procfile` ni `nixpacks.toml`. **Acción:** definir `FLASK_ENV=production` y `SECRET_KEY` en el despliegue, o eliminar el fallback.
3. **Uploads sensibles servidos sin autenticación.** Los PDFs se guardan en `app/static/uploads` y Flask los sirve por `/static/` sin control; nombres predecibles. **Acción:** mover fuera de `static/`, servir por ruta autenticada y randomizar nombres.
4. **Saltos de estado sin base legal.** `change-status` permite `INGRESADO/EN_EJECUCION` sin `EMITIDO`, CDP ni visación. **Acción:** unificar transiciones y bloquear hasta existir decreto emitido + visaciones + CDP.
5. **Emisión sin gates legales.** `sign-secretary` solo exige kit mínimo; no exige CDP ni `VISADO`. **Acción:** agregar ambos gates configurables.

Riesgo legal transversal: OTP + rúbrica es **firma electrónica simple** (Ley 19.799), no FEA; requiere validación de Jurídica/Control antes de vender como "cumple lo legal".

---

## 4. Recomendaciones priorizadas

**P0:** correos (dominio verificado, sin `RESEND_TEST_TO`, rotar API key), `SECRET_KEY` obligatoria en producción, uploads privados, máquina de estados con gates, validación jurídica de la política de firma.

**P1:** quitar `SUPERADMIN` de los decoradores de `sign_*`; usar `can_write(section)` en create/edit/preview; correlativo anual real; rate limiting persistente y eventos OTP faltantes; `required` en `m_email` del modal; DJ de inhabilidades y alertas de vencimiento; orden estricto de visaciones y permisos por etapa.

**P2:** completar pytest (tenant, estados, gates, OTP, SIAPER, OCR), multi-tenant, motor de plantillas/CONSIDERANDOS, SIAPER con 15 días hábiles, headers de seguridad y reescritura total de README/Requerimientos/Contexto.

---

## 5. Ítems re-marcados

- `plan_de_desarrollo.md`: se ajustaron los estados de FASES 1, 2, 3, 4, 5, 6–8 y 9 según la tabla anterior, incluyendo los cambios implementados en esta sesión.
- `plan_brechas.md`: se reflejó el avance real en §2 y en las FASES 1–9, manteniendo `[ ]` solo para trabajo efectivamente pendiente.
- Detalle de los cambios: ver el historial de esta sesión y la tabla §2 de ambos planes.

---

## 6. Conclusión

El piloto puede seguir operando con las correcciones de esta sesión, pero **no está listo para producción ni para ofrecerse a otras municipalidades** mientras queden los P0. La próxima prioridad funcional es **FASE 4** (máquina de estados + expediente unificado + gate CDP), en paralelo con el **cuestionario de descubrimiento de FASE 5** (§8 de `plan_brechas.md`).
