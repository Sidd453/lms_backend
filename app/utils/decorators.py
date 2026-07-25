"""
Permission decorators for protecting API routes.

Usage:
    @require_permission('add_lead')
    def add_lead():
        ...

    @admin_required
    def delete_employee(id):
        ...
"""
from functools import wraps
from flask_jwt_extended import get_jwt_identity, jwt_required
from app.models import Employee
from app.utils.responses import error_response


def require_permission(permission_key: str):
    """
    Allow access only if the logged-in employee's role has the given
    permission flag set to True in its JSON permissions.

    `permission_key` must be one of the 11 sidebar keys:
      dashboard | all_leads | add_lead | followups |
      quotations | proforma_invoices | final_invoices | import_leads |
      reports | employees | settings
    """
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            emp_id = get_jwt_identity()
            emp = Employee.query.get(emp_id)
            if not emp or emp.status != 'Active':
                return error_response('Account inactive or not found.', 403)
            role = emp.role
            if not role:
                return error_response('No role assigned.', 403)
            # Admin (access_level='full') always allowed
            if role.access_level == 'full':
                return fn(*args, **kwargs)
            perms = role.permissions or {}
            if not perms.get(permission_key, False):
                return error_response(
                    f'You do not have permission to access this resource ({permission_key}).',
                    403
                )
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def admin_required(fn):
    """Only employees with an Admin role (access_level='full') may access."""
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        emp_id = get_jwt_identity()
        emp = Employee.query.get(emp_id)
        if not emp or emp.status != 'Active':
            return error_response('Account inactive or not found.', 403)
        if not emp.role or emp.role.access_level != 'full':
            return error_response('Admin access required.', 403)
        return fn(*args, **kwargs)
    return wrapper


def role_required(*allowed_levels):
    """
    Allow only employees whose role.access_level is in allowed_levels.

    Usage:
        @role_required('full', 'manager')
        def view_team_reports():
            ...
    """
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            emp_id = get_jwt_identity()
            emp = Employee.query.get(emp_id)
            if not emp or emp.status != 'Active':
                return error_response('Account inactive or not found.', 403)
            if not emp.role or emp.role.access_level not in allowed_levels:
                return error_response(
                    f'Access denied. Required role levels: {", ".join(allowed_levels)}.',
                    403
                )
            return fn(*args, **kwargs)
        return wrapper
    return decorator
