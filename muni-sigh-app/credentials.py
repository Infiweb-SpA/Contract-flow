# -*- coding: utf-8 -*-
"""
Credenciales estaticas de desarrollo para Contract Flow (SIGH-MUNI).

Fuente unica de verdad para los usuarios de prueba. Estas credenciales son
FIJAS y NO deben modificarse por integrantes, agentes o migraciones, de modo
que todos los colaboradores usen las mismas cuentas al programar y probar.

Uso:
    - scripts/seed_test_users.py  (recrea todos los usuarios de prueba)
    - scripts/seed.py             (siembra datos demo, reutiliza estas cuentas)
    - scripts/dev/                (smoke_roles.py, debug_login.py, test_one.py)

NO usar en produccion.
"""
from __future__ import annotations

# Mapeo rol -> datos de usuario (estatico, no generar dinamicamente).
DEV_USER_SPECS = {
    'SUPERADMIN': {
        'rut': '10000008-8',
        'first_name': 'Superadmin',
        'last_name': 'Prueba',
        'email': 'superadmin@muni.cl',
        'password': 'superadmin@123',
        'dept_code': 'DIDECO',
    },
    'ADMIN_RRHH': {
        'rut': '10000001-1',
        'first_name': 'Admin Rrhh',
        'last_name': 'Prueba',
        'email': 'admin_rrhh@muni.cl',
        'password': 'admin_rrhh@123',
        'dept_code': 'DIDECO',
    },
    'ALCALDE': {
        'rut': '10000002-2',
        'first_name': 'Alcalde',
        'last_name': 'Prueba',
        'email': 'alcalde@muni.cl',
        'password': 'alcalde@123',
        'dept_code': 'AM',
    },
    'AUDITOR': {
        'rut': '10000003-3',
        'first_name': 'Auditor',
        'last_name': 'Prueba',
        'email': 'auditor@muni.cl',
        'password': 'auditor@123',
        'dept_code': 'SECPLA',
    },
    'FINANZAS_CONTROL': {
        'rut': '10000004-4',
        'first_name': 'Finanzas Control',
        'last_name': 'Prueba',
        'email': 'finanzas_control@muni.cl',
        'password': 'finanzas_control@123',
        'dept_code': 'FINANZAS',
    },
    'HONORARIO': {
        'rut': '10000005-5',
        'first_name': 'Honorario',
        'last_name': 'Prueba',
        'email': 'honorario@muni.cl',
        'password': 'honorario@123',
        'dept_code': 'DIDECO',
    },
    'JEFE_DEPTO': {
        'rut': '10000006-6',
        'first_name': 'Jefe Depto',
        'last_name': 'Prueba',
        'email': 'jefe_depto@muni.cl',
        'password': 'jefe_depto@123',
        'dept_code': 'DIDECO',
    },
    'JEFE_DIDECO': {
        'rut': '10000007-7',
        'first_name': 'Jefe Dideco',
        'last_name': 'Prueba',
        'email': 'jefe_dideco@muni.cl',
        'password': 'jefe_dideco@123',
        'dept_code': 'DIDECO',
    },
    'SECRETARIO_MUNICIPAL': {
        'rut': '99999999-9',
        'first_name': 'Secretario',
        'last_name': 'Municipal',
        'email': 'secretario@muni.cl',
        'password': 'secretario@123',
        'dept_code': 'AM',
    },
}

# Lista ordenada de roles base para iterar.
DEV_USER_ROLES = list(DEV_USER_SPECS.keys())
