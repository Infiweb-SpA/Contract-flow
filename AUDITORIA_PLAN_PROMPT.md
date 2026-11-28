# Prompt de Auditoría — Plan de Desarrollo SIGH-MUNI

## Rol
Actúa como auditor técnico y de producto. Debes verificar la coherencia entre el código del repositorio y el documento `plan_de_desarrollo.md`.

## Objetivo
Auditar el estado real del proyecto frente al plan, detectando:
- Ítems marcados como `[x]` que NO están implementados en código.
- Ítems marcados como `[ ]` o `[~]` que SÍ están implementados.
- Inconsistencias entre modelos, rutas, plantillas y migraciones.
- Riesgos de seguridad (CSRF, permisos, firmas, OTP).
- Deuda técnica y puntos bloqueantes para producción.

## Alcance
- Revisar `plan_de_desarrollo.md` (Partes A, B, C, D).
- Revisar código en `muni-sigh-app/` (app/, migraciones, templates).
- Verificar migraciones idempotentes y tablas resultantes.
- Verificar permisos RBAC y matriz de roles.
- Verificar flujos de firma (mayor, secretario, prestador) y orden forzado.
- Verificar antecedentes y gate de kit mínimo.
- Verificar multi-tenant foundations (si aplica).

## Entregable
Genera un informe en Markdown con:
1. Resumen ejecutivo.
2. Tabla de discrepancias (ítem del plan vs estado real).
3. Riesgos críticos (seguridad/legal).
4. Recomendaciones priorizadas (P0/P1/P2).
5. Lista de ítems a re-marcar en el plan.

## Instrucciones
- No modifiques código; solo analiza y reporta.
- Cita archivos y líneas cuando sea posible.
- Distingue entre "implementado", "parcial" y "pendiente".
- Considera que el proyecto es single-tenant hoy y multi-tenant es futuro.
