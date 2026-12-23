# -*- coding: utf-8 -*-
"""
Roles del sistema y niveles de acceso por módulo.
`User.role` sigue siendo un string; la tabla `roles` registra los nombres
de rol disponibles (incluidos los personalizados creados por el
SUPERADMIN), y `role_module_permissions` asigna a cada rol un nivel
0/1/2 por módulo. No hay permisos granulares por acción.
"""
from datetime import datetime

from app import db


class Role(db.Model):
    """Nombre de rol disponible. No reemplaza a `User.role` (string)."""
    __tablename__ = 'roles'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(50), nullable=False, unique=True)
    description = db.Column(db.Text, nullable=True)
    is_base = db.Column(db.Integer, nullable=False, default=0)  # 1 = rol del sistema
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self):
        return f"<Role {self.name}>"


class RoleModulePermission(db.Model):
    """Nivel de acceso de un rol a un módulo: 0=sin acceso, 1=lectura, 2=lectura+escritura."""
    __tablename__ = 'role_module_permissions'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    role_name = db.Column(db.String(50), nullable=False)
    module = db.Column(db.String(50), nullable=False)
    level = db.Column(db.Integer, nullable=False, default=0)

    __table_args__ = (
        db.UniqueConstraint('role_name', 'module', name='uq_role_module'),
    )

    def __repr__(self):
        return f"<RoleModulePermission {self.role_name} -> {self.module}:{self.level}>"
