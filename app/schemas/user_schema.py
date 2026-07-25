"""
Marshmallow schemas for Role, Employee, ImportField, and auth payloads.
"""
from marshmallow import Schema, fields, validate, validates, ValidationError


ALLOWED_PERMISSION_KEYS = {
    'dashboard', 'all_leads', 'add_lead', 'followups',
    'quotations', 'proforma_invoices', 'final_invoices', 'import_leads',
    'reports', 'employees', 'settings',
    'my_leads', 'allocation_summary', 'team_allocation',
}


def _validate_permissions(value):
    invalid = set(value.keys()) - ALLOWED_PERMISSION_KEYS
    if invalid:
        raise ValidationError(f'Invalid permission keys: {", ".join(sorted(invalid))}')
    for k, v in value.items():
        if not isinstance(v, bool):
            raise ValidationError(f'Permission "{k}" must be true or false')


# ─── Role ───────────────────────────────────────────
class RoleSummarySchema(Schema):
    """Compact role info nested in employee responses."""
    id = fields.Int()
    name = fields.Str()
    access_level = fields.Str()


class RoleSchema(Schema):
    """Serializer for Role model (used in GET responses)."""
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=2, max=80))
    access_level = fields.Str(
        required=True,
        validate=validate.OneOf(['full', 'manager', 'employee'])
    )
    locked = fields.Bool(dump_only=True)
    permissions = fields.Dict(required=True)
    employees_count = fields.Method('get_employees_count', dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)

    def get_employees_count(self, obj):
        if hasattr(obj, 'employees'):
            try:
                return obj.employees.count()
            except (TypeError, AttributeError):
                return len(obj.employees) if obj.employees else 0
        return 0


class RoleCreateSchema(Schema):
    name = fields.Str(required=True, validate=validate.Length(min=2, max=80))
    access_level = fields.Str(
        required=True,
        validate=validate.OneOf(['full', 'manager', 'employee'])
    )
    permissions = fields.Dict(required=True)

    @validates('permissions')
    def check_perms(self, value, **kwargs):
        _validate_permissions(value)


class RoleUpdateSchema(Schema):
    name = fields.Str(validate=validate.Length(min=2, max=80))
    access_level = fields.Str(validate=validate.OneOf(['full', 'manager', 'employee']))
    permissions = fields.Dict()

    @validates('permissions')
    def check_perms(self, value, **kwargs):
        _validate_permissions(value)


# ─── Employee ───────────────────────────────────────
class EmployeeSchema(Schema):
    id = fields.Int(dump_only=True)
    uid = fields.Str()
    name = fields.Str(required=True, validate=validate.Length(min=2, max=120))
    email = fields.Email(required=True)
    phone = fields.Str(allow_none=True, validate=validate.Length(max=20))
    status = fields.Str(validate=validate.OneOf(['Active', 'Inactive']))
    joined_at = fields.DateTime(dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)
    role_id = fields.Int(required=True)
    role = fields.Nested(RoleSummarySchema, dump_only=True)
    manager_id = fields.Int(allow_none=True)
    manager_name = fields.Method('get_manager_name', dump_only=True)

    def get_manager_name(self, obj):
        return obj.manager.name if obj.manager else None


class EmployeeCreateSchema(Schema):
    uid = fields.Str(validate=validate.Length(max=30))
    name = fields.Str(required=True, validate=validate.Length(min=2, max=120))
    email = fields.Email(required=True)
    phone = fields.Str(allow_none=True, validate=validate.Length(max=20))
    role_id = fields.Int(required=True)
    password = fields.Str(required=True, validate=validate.Length(min=6, max=255))
    status = fields.Str(
        load_default='Active',
        validate=validate.OneOf(['Active', 'Inactive'])
    )
    manager_id = fields.Int(allow_none=True, load_default=None)


class EmployeeUpdateSchema(Schema):
    uid = fields.Str(validate=validate.Length(max=30))
    name = fields.Str(validate=validate.Length(min=2, max=120))
    email = fields.Email()
    phone = fields.Str(allow_none=True, validate=validate.Length(max=20))
    role_id = fields.Int()
    password = fields.Str(validate=validate.Length(min=6, max=255))
    status = fields.Str(validate=validate.OneOf(['Active', 'Inactive']))
    manager_id = fields.Int(allow_none=True)


# ─── ImportField ────────────────────────────────────
class ImportFieldSchema(Schema):
    id = fields.Int(dump_only=True)
    key = fields.Str(dump_only=True, validate=validate.Length(max=80))
    label = fields.Str(required=True, validate=validate.Length(min=2, max=120))
    required = fields.Bool(load_default=False)
    sort_order = fields.Int(load_default=0)
    created_at = fields.DateTime(dump_only=True)


# ─── Auth payloads ──────────────────────────────────
class LoginSchema(Schema):
    email = fields.Email(required=True)
    password = fields.Str(required=True, validate=validate.Length(min=1))
    role = fields.Str(required=False)


class ForgotPasswordSchema(Schema):
    email = fields.Email(required=True)


class VerifyOTPSchema(Schema):
    email = fields.Email(required=True)
    otp = fields.Str(required=True, validate=validate.Length(equal=6))


class ResetPasswordSchema(Schema):
    email = fields.Email(required=True)
    otp = fields.Str(required=True, validate=validate.Length(equal=6))
    new_password = fields.Str(required=True, validate=validate.Length(min=6, max=255))


class ChangePasswordSchema(Schema):
    current_password = fields.Str(required=True)
    new_password = fields.Str(required=True, validate=validate.Length(min=6, max=255))


class UpdateProfileSchema(Schema):
    """Used by Settings → My Profile tab (self-service name/email/phone update)."""
    name = fields.Str(validate=validate.Length(min=2, max=120))
    email = fields.Email()
    phone = fields.Str(allow_none=True, validate=validate.Length(max=20))
