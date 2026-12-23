# app/models/user.py
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from app import db

class Department(db.Model):
    __tablename__ = 'departments'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    code = db.Column(db.String(50), nullable=False, unique=True)
    name = db.Column(db.String(150), nullable=False)
    cost_center = db.Column(db.String(50), nullable=True)
    is_active = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    # Relación con Usuarios
    users = db.relationship('User', backref='department', lazy=True)

    def __repr__(self):
        return f"<Department {self.code} - {self.name}>"


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    rut = db.Column(db.String(20), nullable=False, unique=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), nullable=False)  # SUPERADMIN, ADMIN_RRHH, JEFE_DEPTO, FINANZAS_CONTROL
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id', ondelete='SET NULL'), nullable=True)
    is_active = db.Column(db.Integer, nullable=False, default=1)
    receive_email_notifications = db.Column(db.Integer, nullable=False, default=0)
    disabled_notifications = db.Column(db.Text, nullable=True)  # JSON list of action codes
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def set_password(self, password):
        """Genera el hash seguro de la contraseña."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Verifica la contraseña entregada contra el hash almacenado."""
        return check_password_hash(self.password_hash, password)

    def has_role(self, *roles):
        """Comprueba si el usuario posee alguno de los roles indicados."""
        return self.role in roles

    def has_permission(self, *perms):
        """Comprueba si el rol del usuario posee alguno de los permisos indicados."""
        # El bypass de SUPERADMIN no aplica a permisos de firma (sign_*)
        if self.role == 'SUPERADMIN' and not any(p.startswith('sign_') for p in perms):
            return True
        try:
            from app.models.permission import RolePermission, Permission
            perm_ids = {p.id for p in Permission.query.filter(Permission.name.in_(perms)).all()}
            if not perm_ids:
                return False
            return RolePermission.query.filter(
                RolePermission.role_name == self.role,
                RolePermission.permission_id.in_(perm_ids)
            ).count() > 0
        except Exception:
            return False

    def module_level(self, module):
        """Nivel de acceso del rol en un módulo: 0=sin acceso, 1=lectura, 2=lectura+escritura."""
        from app.auth.modules import get_module_level
        return get_module_level(self.role, module)

    def has_module_access(self, module, min_level=1):
        return self.module_level(module) >= min_level

    def __repr__(self):
        return f"<User {self.rut} - {self.full_name} ({self.role})>"