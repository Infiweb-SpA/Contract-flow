# Contract Flow — SIGH-MUNI

**SIGH-MUNI** (Sistema Integrado de Gestión de Honorarios Municipales) es una solución SaaS para municipalidades de Chile que cubre el ciclo de vida completo de los **contratos a honorarios**: desde el requerimiento y la disponibilidad presupuestaria, hasta la firma, el registro SIAPER y la distribución.

> Piloto: Ilustre Municipalidad de Cunco. Objetivo: producto estandarizado para todas las municipalidades de Chile.

## Estado del proyecto

El código está más avanzado que la documentación histórica. Resumen por fases (ver `plan_de_desarrollo.md` y `plan_brechas.md`):

| Fase | Nombre | Estado |
|---|---|---|
| 1 | Permisos por sección + rol Secretario + numeración del decreto | ~80% |
| 2 | Antecedentes del prestador + contratación express | ~70% |
| 3 | Firmas OTP unificadas + FEA complementaria + correos | ~60% |
| 4 | Expediente pre-contractual (Requerimiento + CDP pasivo) + estados | ~40% |
| 5 | Circuito de visaciones + subrogaciones + alertas | ~30% |
| 6 | Fundación multi-tenant + config institucional | modelos base |
| 7 | Motor de plantillas (ESTANDAR_CGR + CUNCO) + CONSIDERANDOS | modelos base |
| 8 | SIAPER + distribución | modelos base |
| 9 | Endurecimiento comercial + validación jurídica + docs | en curso |

**Importante:** el módulo de pagos mensuales fue **eliminado** (decisión 2026-11-09); los pagos se gestionan vía SMC externo. Las referencias a "aprobación de pagos en 4 niveles" en documentación antigua ya no aplican.

La firma **no** está "100% externalizada": el sistema firma con **OTP interno + rúbrica + hash SHA-256 + metadatos** (firma electrónica simple, Ley 19.799) y permite ingerir PDFs firmados externamente con FEA como complemento. La política por municipalidad es configurable (`AGIL_INTERNA` / `FEA_EXTERNA` / `HIBRIDA`).

## Funcionalidades implementadas

- Armador stepper + split-view en vivo (3 hojas: VISTOS / DECRETO / CONTRATO, réplica Cunco).
- Contrato de 13 cláusulas (naturaleza jurídica sin relación laboral, funciones, informe, terminación anticipada).
- Catálogo anual de decretos VISTOS con snapshot por contrato, filtro por año, activación con firma OTP del Alcalde.
- OCR (PaddleOCR + pdfplumber) calibrado contra escaneo real de Cunco (VISTOS 16/16).
- Firma ágil: canvas + OTP (Resend) + hash SHA-256 + IP/dispositivo + QR/código de validación (Alcalde, prestador, Secretario).
- RBAC granular (roles base + personalizados, permisos, gestión de usuarios); rol `ALCALDE` y `SECRETARIO_MUNICIPAL`.
- Auditoría + notificaciones por correo + eventos de descarga/impresión.
- Buscador global `Ctrl+K`; renovación/clonación de contratos.
- Estados `BORRADOR → CREADO_PARA_FIRMA → EMITIDO → INGRESADO → EN_EJECUCION → FINALIZADO`.
- Requerimiento + CDP pasivo + visaciones (modelos y UI básica).
- Antecedentes del prestador + gate de kit mínimo en la emisión del decreto.
- CSRF global + `WRITE_DENIED` + panel de firma por rol + verificación de email.
- Suite pytest (72 tests verdes).

## Stack técnico

- **Backend:** Python 3.9 + Flask (blueprints).
- **BD:** SQLite (WAL), un archivo por tenant (multi-tenant en FASE 6).
- **Frontend:** Tailwind CSS + Vanilla JS.
- **OCR:** PaddleOCR (PP-OCRv5) + pdfplumber + PyMuPDF.
- **Correo:** Resend (OTP, notificaciones).
- **Despliegue:** Railway (contenedorizado, `Dockerfile`/`nixpacks.toml`).

## Estructura del proyecto

```
Contract-flow/
├── muni-sigh-app/          # Aplicación Flask
│   ├── app/                # Código (models, routes, services, templates, static)
│   ├── scripts/            # seed, migraciones, dev
│   │   ├── migrations/     # Migraciones one-off de BD (legacy; db.create_all() crea el esquema)
│   │   ├── dev/            # Scripts de humo/debug
│   │   └── upgrade_db.py   # Consolida todas las migraciones
│   ├── tests/              # Suite pytest
│   ├── data/               # BD SQLite + uploads privados (no versionado)
│   ├── .env.example
│   ├── app.py
│   └── requirements.txt
├── plan_de_desarrollo.md   # Plan maestro (Partes A–D)
├── plan_brechas.md         # Brechas y ruta de desarrollo (FASES 1–9)
├── AUDITORIA_RESULTADO.md  # Auditoría plan ↔ código
└── README.md
```

## Setup rápido

```bash
cd muni-sigh-app
python -m venv .venv
# Windows:
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # completar SECRET_KEY, RESEND_*, datos institucionales
python app.py          # http://localhost:5000
```

Credenciales de desarrollo: ver `muni-sigh-app/CREDENTIALS.md` (usuarios por rol, contraseña `TestPass123!` para los de prueba).

Tests:
```bash
python -m pytest -q   # 72 passed
```

Migraciones (BDs ya desplegadas):
```bash
python scripts/upgrade_db.py
```

## Endpoints principales

- `GET/POST /contracts/create` — creación de contrato (stepper + split-view).
- `GET/POST /contracts/upload` — ingesta externa + OCR.
- `GET /contracts/<id>/preview` — vista previa.
- `GET /contracts/<id>/download-pdf` — descarga PDF (auditable).
- `POST /contracts/<id>/sign` — firma con OTP.
- `GET /contracts/<id>/change-status` — cambio de estado.
- `/decrees` — catálogo de decretos VISTOS.
- `/expediente` — requerimientos, CDP, visaciones.
- `/providers/antecedentes` — carpeta documental del prestador.
- `/admin/*` — roles, permisos, usuarios (SUPERADMIN).
- `/auth/profile` — perfil, contraseña, correo, notificaciones.
- `GET /validar/<codigo>` — validación pública de firma.

## Documentación de referencia

- `plan_de_desarrollo.md` — plan maestro y trazabilidad.
- `plan_brechas.md` — brechas por etapa del flujo legal y ruta de desarrollo.
- `AUDITORIA_RESULTADO.md` — auditoría plan ↔ código, P0/P1/P2.
- `AUDITORIA_PLAN_PROMPT.md` — prompt usado para la auditoría.
- `PLAN_P0_SEGURIDAD.md` — plan P0 de seguridad.

## Riesgos P0 (estado tras esta entrega)

1. Correos/OTP: `RESEND_TEST_TO` sigue activo en desarrollo; dominio Resend sin verificar; API key expuesta. **Bloqueado por infra (correos institucionales).**
2. `SECRET_KEY`: fail-fast activo en producción (deploy fija `FLASK_ENV=production`); fallback solo en modo dev explícito.
3. Uploads sensibles: migrados a `data/uploads` y servidos por `/files/<path>` con autenticación y validación de magic bytes. ✅
4. Saltos de estado: bloqueados sin decreto emitido; gate CDP y visación configurables. ✅
5. Emisión: kit mínimo + CDP + visación (configurable) en `sign-secretary`. ✅

Ver `AUDITORIA_RESULTADO.md` §3.

## Licencia

Ver `LICENSE`.
