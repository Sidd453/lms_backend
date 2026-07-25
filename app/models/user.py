"""
User-related models: Role, Employee, ImportField.
Mirrors the Settings → Role Management + Employees + Import Lead Fields tabs.
"""
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from app.extensions import db
 
 
class Role(db.Model):
    """
    Roles are fully admin-configurable (no sample roles by default, only
    the built-in 'Admin' seeded once on first run).
    `permissions` is a JSON dict with 11 keys matching the sidebar:
      dashboard, all_leads, add_lead, followups, quotations,
      proforma_invoices, final_invoices, import_leads, reports,
      employees, settings.
    """
    __tablename__ = 'roles'
 
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    access_level = db.Column(db.String(20), nullable=False, default='employee')
    # 'full' | 'manager' | 'employee'
    locked = db.Column(db.Boolean, default=False, nullable=False)
    # Only the built-in Admin role is locked; it cannot be deleted/edited.
    permissions = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
 
    # Relationship: one Role → many Employees
    employees = db.relationship('Employee', back_populates='role', lazy='dynamic')
 
    def __repr__(self):
        return f'<Role {self.name} ({self.access_level})>'
 
 
class Employee(db.Model):
    """
    Corresponds to the "Add New Employee" form.
    `uid` is the human-readable Employee ID (EMP-2026-0001).
    """
    __tablename__ = 'employees'
 
    id = db.Column(db.Integer, primary_key=True)
    uid = db.Column(db.String(30), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
 
    role_id = db.Column(db.Integer, db.ForeignKey('roles.id'), nullable=False)
    role = db.relationship('Role', back_populates='employees')
 
    # Which manager does this employee report to (nullable = no manager assigned)
    manager_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    manager    = db.relationship('Employee', remote_side='Employee.id',
                                  foreign_keys='Employee.manager_id', backref='team_members')
 
    status = db.Column(db.String(20), default='Active', nullable=False)  # Active | Inactive
    joined_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
 
    # User preferences (JSON) — stores per-user UI settings like hidden columns
    preferences = db.Column(db.JSON, nullable=False, default=dict)
 
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
 
    # ── Password helpers ─────────────────────────────
    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)
 
    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)
 
    def __repr__(self):
        return f'<Employee {self.uid} {self.name}>'
 
 
class ImportField(db.Model):
    """
    Admin-added field used by the Import Leads (Excel mapping) screen.
    NO defaults — only what admin adds via Settings → Import Lead Fields.
 
    Note: Python attribute is `key`, but it maps to DB column `field_key`
    (to match the existing Phase 1/2 schema).
    """
    __tablename__ = 'import_fields'
 
    id = db.Column(db.Integer, primary_key=True)
    # Map Python attribute `key` → DB column `field_key`
    key = db.Column('field_key', db.String(80), unique=True, nullable=False)
    label = db.Column(db.String(120), nullable=False)             # shown in mapping UI
    required = db.Column(db.Boolean, default=False, nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
 
    def __repr__(self):
        return f'<ImportField {self.label} required={self.required}>'