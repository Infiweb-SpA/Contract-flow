# -*- coding: utf-8 -*-
"""
Módulos navegables y niveles de acceso por rol: 0=sin acceso, 1=lectura, 2=lectura+escritura.

Única lógica de permisos del sistema: un rol tiene un nivel por módulo
(fila en `role_module_permissions`, editable por SUPERADMIN). Nivel 0:
el módulo ni se muestra en navegación ni es accesible por URL; nivel 1
solo lee; nivel 2 lee y escribe. SUPERADMIN siempre tiene nivel 2.
Si un rol no tiene fila en `role_module_permissions`, el nivel se deriva
de `DEFAULT_ROLE_MODULE_LEVELS` (roles base) o es 0 (roles personalizados
sin asignar).
"""

MODULES = {
    'contratos': {'label': 'Contratos'},
    'requerimientos': {'label': 'Requerimientos'},
    'presupuesto': {'label': 'Presupuesto'},
    'antecedentes': {'label': 'Antecedentes'},
    'decretos': {'label': 'Catálogo de Decretos'},
    'roles': {'label': 'Roles y Permisos'},
    'usuarios': {'label': 'Usuarios'},
}

# Niveles por defecto de los roles base (sin fila explícita en BD).
DEFAULT_ROLE_MODULE_LEVELS = {
    'SUPERADMIN': {m: 2 for m in MODULES},
    'ADMIN_RRHH': {'contratos': 2, 'requerimientos': 2, 'presupuesto': 1,
                   'antecedentes': 2, 'decretos': 2, 'roles': 0, 'usuarios': 0},
    'JEFE_DEPTO': {'contratos': 2, 'requerimientos': 2, 'presupuesto': 0,
                   'antecedentes': 1, 'decretos': 0, 'roles': 0, 'usuarios': 0},
    'FINANZAS_CONTROL': {'contratos': 2, 'requerimientos': 1, 'presupuesto': 2,
                         'antecedentes': 0, 'decretos': 0, 'roles': 0, 'usuarios': 0},
    'ALCALDE': {'contratos': 2, 'requerimientos': 2, 'presupuesto': 1,
                'antecedentes': 0, 'decretos': 2, 'roles': 0, 'usuarios': 0},
    'SECRETARIO_MUNICIPAL': {'contratos': 2, 'requerimientos': 0, 'presupuesto': 0,
                             'antecedentes': 0, 'decretos': 0, 'roles': 0, 'usuarios': 0},
    'AUDITOR': {'contratos': 1, 'requerimientos': 0, 'presupuesto': 0,
                'antecedentes': 0, 'decretos': 0, 'roles': 0, 'usuarios': 0},
}


def get_module_level(role_name, module):
    """Nivel efectivo (0/1/2) de un rol en un módulo."""
    if module not in MODULES or not role_name:
        return 0
    if role_name == 'SUPERADMIN':
        return 2
    try:
        from app.models.permission import RoleModulePermission
        row = RoleModulePermission.query.filter_by(
            role_name=role_name, module=module).first()
        if row is not None:
            return max(0, min(2, int(row.level or 0)))
    except Exception:
        pass
    defaults = DEFAULT_ROLE_MODULE_LEVELS.get(role_name)
    if defaults is not None:
        return defaults.get(module, 0)
    return 0


def get_all_module_levels(role_name):
    """{modulo: nivel} efectivo para un rol (para `g.module_levels` en plantillas)."""
    return {module: get_module_level(role_name, module) for module in MODULES}
