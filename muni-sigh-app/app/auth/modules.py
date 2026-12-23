# -*- coding: utf-8 -*-
"""Módulos navegables y niveles de acceso por rol: 0=sin acceso, 1=lectura, 2=lectura+escritura.

Fuente de verdad de visibilidad en la navegación. Un rol con nivel 0 en un
módulo no ve su pestaña ni puede entrar a sus rutas; nivel 1 solo lee;
nivel 2 lee y escribe. Los permisos granulares (`role_permissions`) siguen
gobernando acciones finas dentro del módulo (firmas, escritura por sección).
Si un rol no tiene fila en `role_module_permissions`, el nivel se deriva de
`DEFAULT_ROLE_MODULE_LEVELS` (roles base) o se infiere de sus permisos
granulares (roles personalizados).
"""

MODULES = {
    'contratos': {
        'label': 'Contratos',
        'read_perms': ('view_contract',),
        'write_perms': ('create_contract', 'edit_contract', 'delete_contract', 'change_status',
                        'write_provider_data', 'write_contract_terms', 'write_functions',
                        'write_vistos', 'write_budget', 'write_decree_number',
                        'sign_contract', 'sign_mayor', 'sign_secretary', 'sign_provider_assisted'),
    },
    'requerimientos': {
        'label': 'Requerimientos',
        'read_perms': ('view_contract',),
        'write_perms': ('create_contract', 'edit_contract', 'change_status'),
    },
    'presupuesto': {
        'label': 'Presupuesto',
        'read_perms': ('write_budget', 'view_contract'),
        'write_perms': ('write_budget',),
    },
    'antecedentes': {
        'label': 'Antecedentes',
        'read_perms': ('write_provider_documents', 'verify_provider_documents'),
        'write_perms': ('write_provider_documents', 'verify_provider_documents'),
    },
    'decretos': {
        'label': 'Catálogo de Decretos',
        'read_perms': ('create_decree', 'edit_decree', 'delete_decree', 'sign_decree'),
        'write_perms': ('create_decree', 'edit_decree', 'delete_decree', 'sign_decree'),
    },
    'roles': {
        'label': 'Roles y Permisos',
        'read_perms': ('manage_roles',),
        'write_perms': ('manage_roles',),
    },
    'usuarios': {
        'label': 'Usuarios',
        'read_perms': ('manage_users',),
        'write_perms': ('manage_users',),
    },
}

# Niveles por defecto de los roles base: replican el acceso que hoy otorgan
# las listas @role_required de cada módulo (sin fila explícita en BD).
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


def _role_perm_names(role_name):
    from app.models.permission import Permission, RolePermission
    return {
        p.name for p in Permission.query.join(
            RolePermission, Permission.id == RolePermission.permission_id)
        .filter(RolePermission.role_name == role_name).all()
    }


def _infer_level(module, perm_names):
    spec = MODULES[module]
    if any(p in perm_names for p in spec['write_perms']):
        return 2
    if any(p in perm_names for p in spec['read_perms']):
        return 1
    return 0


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
    try:
        return _infer_level(module, _role_perm_names(role_name))
    except Exception:
        return 0


def get_all_module_levels(role_name):
    """{modulo: nivel} efectivo para un rol (para `g.module_levels` en plantillas)."""
    return {module: get_module_level(role_name, module) for module in MODULES}
