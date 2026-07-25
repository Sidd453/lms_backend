"""
System-level models:
  - PasswordResetOTP  (forgot-password OTP flow)
  - Activity          (timeline / audit log)
  - ImportBatch       (Excel import history)
  - JWTBlacklist      (revoked tokens for secure logout)
"""
from datetime import datetime
from app.extensions import db


class PasswordResetOTP(db.Model):
    """
    Stores hashed OTP codes sent to users during password reset.
    OTPs expire (typically 10 minutes) and can only be used once.
    """
    __tablename__ = 'password_reset_otps'

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer,
                             db.ForeignKey('employees.id', ondelete='CASCADE'),
                             nullable=False, index=True)
    employee = db.relationship('Employee')
    email = db.Column(db.String(160), nullable=False, index=True)
    otp_hash = db.Column(db.String(255), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    used = db.Column(db.Boolean, default=False, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<PasswordResetOTP {self.email} used={self.used}>'


class Activity(db.Model):
    """
    Generic timeline/audit log entry.
    Polymorphic: `entity_type` + `entity_id` can point to any record.
    Rendered in lead-detail.html → Timeline tab.
    """
    __tablename__ = 'activities'

    id = db.Column(db.Integer, primary_key=True)
    entity_type = db.Column(db.String(30), nullable=False)
    # 'lead' | 'followup' | 'quotation' | 'proforma' | 'invoice' |
    # 'payment' | 'employee' | 'role'
    entity_id = db.Column(db.Integer, nullable=False)
    action = db.Column(db.String(40), nullable=False)
    # 'created' | 'updated' | 'deleted' | 'assigned' | 'status_changed' | ...
    icon = db.Column(db.String(10), nullable=True)  # emoji
    description = db.Column(db.Text, nullable=False)
    meta = db.Column(db.JSON, nullable=True)

    actor_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    actor = db.relationship('Employee')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    __table_args__ = (
        db.Index('idx_act_entity', 'entity_type', 'entity_id'),
    )

    def __repr__(self):
        return f'<Activity {self.entity_type}#{self.entity_id} {self.action}>'


class ImportBatch(db.Model):
    """
    Tracks each Excel import run (file name, row counts, errors).
    Shown as "Import History" for admin audit purposes.
    """
    __tablename__ = 'import_batches'

    id = db.Column(db.Integer, primary_key=True)
    file_name = db.Column(db.String(255), nullable=False)
    total_rows = db.Column(db.Integer, default=0, nullable=False)
    imported_rows = db.Column(db.Integer, default=0, nullable=False)
    skipped_rows = db.Column(db.Integer, default=0, nullable=False)
    error_rows = db.Column(db.Integer, default=0, nullable=False)
    status = db.Column(db.String(20), default='completed', nullable=False)
    # 'processing' | 'completed' | 'failed'

    field_mapping = db.Column(db.JSON, nullable=True)
    # { "excel_col_A": "company", "excel_col_B": "phone", ... }
    error_log = db.Column(db.JSON, nullable=True)
    # [{ "row": 5, "reason": "Missing phone" }, ...]

    uploaded_by_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=True)
    uploaded_by = db.relationship('Employee')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def __repr__(self):
        return f'<ImportBatch {self.file_name} {self.status} ({self.imported_rows}/{self.total_rows})>'


class JWTBlacklist(db.Model):
    """
    Revoked JWT tokens (on logout).
    Checked on every protected request via the @jwt.token_in_blocklist_loader
    callback. A cron job should clear expired rows periodically.
    """
    __tablename__ = 'jwt_blacklist'

    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(120), unique=True, nullable=False, index=True)
    token_type = db.Column(db.String(10), nullable=False)  # 'access' | 'refresh'

    employee_id = db.Column(db.Integer,
                             db.ForeignKey('employees.id', ondelete='CASCADE'),
                             nullable=True, index=True)
    employee = db.relationship('Employee')

    revoked_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)

    def __repr__(self):
        return f'<JWTBlacklist jti={self.jti[:16]}... type={self.token_type}>'
