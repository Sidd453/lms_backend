"""
Roles & Permissions endpoints.
Frontend page: settings.html → Role Management tab
"""
from flask import Blueprint, request
from marshmallow import ValidationError

from app.extensions import db
from app.models import Role
from app.schemas.user_schema import (
    RoleSchema, RoleCreateSchema, RoleUpdateSchema,
    ALLOWED_PERMISSION_KEYS,
)
from app.utils.decorators import admin_required, require_permission
from app.utils.responses import success_response, error_response


roles_bp = Blueprint('roles', __name__)


# Map each permission to its sidebar group + display label (for frontend)
PERMISSION_META = [
    {'key': 'dashboard',         'label': 'Dashboard',         'group': 'Main'},
    {'key': 'all_leads',         'label': 'All Leads',         'group': 'Leads'},
    {'key': 'add_lead',          'label': 'Add Lead',          'group': 'Leads'},
    {'key': 'followups',         'label': 'Follow-ups',        'group': 'Leads'},
    {'key': 'quotations',        'label': 'Quotations',        'group': 'Sales'},
    {'key': 'proforma_invoices', 'label': 'Proforma Invoices', 'group': 'Sales'},
    {'key': 'final_invoices',    'label': 'Final Invoices',    'group': 'Sales'},
    {'key': 'import_leads',      'label': 'Import Leads',      'group': 'Sales'},
    {'key': 'reports',           'label': 'Reports',           'group': 'Analytics'},
    {'key': 'my_leads',          'label': 'My Leads',          'group': 'Leads'},
    {'key': 'allocation_summary','label': 'Allocation Summary','group': 'Analytics'},
    {'key': 'team_allocation',   'label': 'Team Allocation',   'group': 'Analytics'},
    {'key': 'employees',         'label': 'Employees',         'group': 'Admin'},
    {'key': 'settings',          'label': 'Settings',          'group': 'Admin'},
]


@roles_bp.route('/permissions', methods=['GET'])
@require_permission('settings')
def list_permission_keys():
    """List the 11 sidebar permission keys with metadata (for the UI to render toggles)."""
    return success_response(data=PERMISSION_META, message='Available permission keys')


@roles_bp.route('', methods=['GET'])
@roles_bp.route('/', methods=['GET'])
@require_permission('settings')
def list_roles():
    """List all roles with employee counts."""
    roles = Role.query.order_by(Role.id).all()
    return success_response(data=RoleSchema(many=True).dump(roles))


@roles_bp.route('/<int:role_id>', methods=['GET'])
@require_permission('settings')
def get_role(role_id):
    role = Role.query.get(role_id)
    if not role:
        return error_response('Role not found', 404)
    return success_response(data=RoleSchema().dump(role))


@roles_bp.route('', methods=['POST'])
@roles_bp.route('/', methods=['POST'])
@admin_required
def create_role():
    try:
        data = RoleCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    # Prevent duplicate names
    if Role.query.filter_by(name=data['name']).first():
        return error_response(f'A role named "{data["name"]}" already exists.', 409)

    # Ensure all 11 keys are present — missing ones default to False
    full_perms = {k: bool(data['permissions'].get(k, False)) for k in ALLOWED_PERMISSION_KEYS}

    # If access_level is 'full' — auto-enable all (matches Admin behaviour)
    if data['access_level'] == 'full':
        full_perms = {k: True for k in ALLOWED_PERMISSION_KEYS}

    role = Role(
        name=data['name'],
        access_level=data['access_level'],
        locked=False,
        permissions=full_perms,
    )
    db.session.add(role)
    db.session.commit()
    return success_response(
        data=RoleSchema().dump(role),
        message=f'Role "{role.name}" created successfully',
        status_code=201,
    )


@roles_bp.route('/<int:role_id>', methods=['PUT'])
@admin_required
def update_role(role_id):
    role = Role.query.get(role_id)
    if not role:
        return error_response('Role not found', 404)
    if role.locked:
        return error_response('The built-in Admin role cannot be edited.', 403)

    try:
        data = RoleUpdateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if 'name' in data:
        # Duplicate name check (excluding this role)
        other = Role.query.filter(Role.name == data['name'], Role.id != role.id).first()
        if other:
            return error_response(f'A role named "{data["name"]}" already exists.', 409)
        role.name = data['name']
    if 'access_level' in data:
        role.access_level = data['access_level']
    if 'permissions' in data:
        full_perms = {k: bool(data['permissions'].get(k, False)) for k in ALLOWED_PERMISSION_KEYS}
        role.permissions = full_perms

    db.session.commit()
    return success_response(
        data=RoleSchema().dump(role),
        message=f'Role "{role.name}" updated successfully',
    )


@roles_bp.route('/<int:role_id>', methods=['DELETE'])
@admin_required
def delete_role(role_id):
    role = Role.query.get(role_id)
    if not role:
        return error_response('Role not found', 404)
    if role.locked:
        return error_response('The built-in Admin role cannot be deleted.', 403)

    emp_count = role.employees.count() if hasattr(role.employees, 'count') else len(role.employees or [])
    if emp_count:
        return error_response(
            f'Cannot delete this role — {emp_count} employee(s) are still assigned to it. '
            f'Reassign them first.',
            409,
        )

    name = role.name
    db.session.delete(role)
    db.session.commit()
    return success_response(message=f'Role "{name}" deleted')
