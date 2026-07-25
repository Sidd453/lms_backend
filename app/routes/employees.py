"""
Employees endpoints.
Frontend page: employees.html
"""
from datetime import datetime
from flask import Blueprint, request
from sqlalchemy import or_
from marshmallow import ValidationError

from app.extensions import db
from app.models import Employee, Role
from app.schemas.user_schema import (
    EmployeeSchema, EmployeeCreateSchema, EmployeeUpdateSchema,
)
from flask_jwt_extended import jwt_required
from app.utils.decorators import admin_required, require_permission
from app.utils.responses import success_response, error_response
from app.utils.id_generators import generate_employee_uid


employees_bp = Blueprint('employees', __name__)


@employees_bp.route('/next-uid', methods=['GET'])
@admin_required
def next_uid():
    """Preview the next auto-generated Employee UID (for the Add form)."""
    return success_response(data={'uid': generate_employee_uid()})


@employees_bp.route('/stats', methods=['GET'])
@require_permission('employees')
def stats():
    """Stat card counts for the employees page."""
    total = Employee.query.count()
    active = Employee.query.filter_by(status='Active').count()
    inactive = Employee.query.filter_by(status='Inactive').count()
    roles = Role.query.count()
    return success_response(data={
        'total': total,
        'active': active,
        'inactive': inactive,
        'roles': roles,
    })


@employees_bp.route('', methods=['GET'])
@employees_bp.route('/', methods=['GET'])
@jwt_required()
def list_employees():
    """
    Filters:
      ?search=xyz        → match on name/email/uid
      ?role_id=3
      ?status=Active|Inactive
    """
    q = Employee.query
    search = request.args.get('search', '').strip()
    role_id = request.args.get('role_id', type=int)
    status = request.args.get('status')

    if search:
        like = f'%{search}%'
        q = q.filter(or_(
            Employee.name.ilike(like),
            Employee.email.ilike(like),
            Employee.uid.ilike(like),
        ))
    if role_id:
        q = q.filter(Employee.role_id == role_id)
    if status in ('Active', 'Inactive'):
        q = q.filter(Employee.status == status)

    employees = q.order_by(Employee.id.desc()).all()
    return success_response(data=EmployeeSchema(many=True).dump(employees))


@employees_bp.route('/<int:emp_id>', methods=['GET'])
@require_permission('employees')
def get_employee(emp_id):
    emp = Employee.query.get(emp_id)
    if not emp:
        return error_response('Employee not found', 404)
    return success_response(data=EmployeeSchema().dump(emp))


@employees_bp.route('', methods=['POST'])
@employees_bp.route('/', methods=['POST'])
@admin_required
def create_employee():
    try:
        data = EmployeeCreateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    # Role exists?
    role = Role.query.get(data['role_id'])
    if not role:
        return error_response('Selected role does not exist.', 400)

    # Email uniqueness
    email = data['email'].lower()
    if Employee.query.filter_by(email=email).first():
        return error_response(f'An employee with email "{email}" already exists.', 409)

    # UID — use provided or auto-generate
    uid = data.get('uid', '').strip() if data.get('uid') else ''
    if uid:
        if Employee.query.filter_by(uid=uid).first():
            return error_response(f'Employee ID "{uid}" already exists.', 409)
    else:
        uid = generate_employee_uid()

    emp = Employee(
        uid=uid,
        name=data['name'],
        email=email,
        phone=data.get('phone') or None,
        role_id=role.id,
        status=data.get('status', 'Active'),
        manager_id=data.get('manager_id') or None,
        joined_at=datetime.utcnow(),
    )
    emp.set_password(data['password'])

    db.session.add(emp)
    db.session.commit()

    # ── Send welcome email with login credentials ─────────────
    raw_password = data['password']
    try:
        from flask_mail import Message
        from app.extensions import mail
        from flask import current_app, request as flask_request

        # Build login URL from current request
        base_url = flask_request.host_url.rstrip('/')
        login_url = f'{base_url}/pages/index.html'

        # Build permissions list from role
        perms = role.permissions or {}
        perm_labels = {
            'dashboard':        '📊 Dashboard',
            'all_leads':        '📋 All Leads',
            'add_lead':         '➕ Add Lead',
            'followups':        '📞 Follow-ups',
            'quotations':       '📄 Quotations',
            'proforma_invoices':'🧾 Proforma Invoices',
            'final_invoices':   '💰 Final Invoices',
            'import_leads':     '📥 Import Leads',
            'reports':          '📈 Reports',
            'employees':        '👥 Employees',
            'settings':         '⚙️ Settings',
        }
        allowed = [label for key, label in perm_labels.items() if perms.get(key)]
        perm_str = '\n'.join(f'    ✅ {p}' for p in allowed) if allowed else '    (Contact admin for access)'

        subject = f'Welcome to LeadPro LMS — Your Login Credentials'
        body = f"""Hello {emp.name},

Your LeadPro LMS account has been created. Here are your login details:

  Employee ID : {emp.uid}
  Email       : {emp.email}
  Password    : {raw_password}
  Role        : {role.name} ({role.access_level.title()})

🔗 Login URL:
  {login_url}

📋 Your Access Permissions:
{perm_str}

Please log in using the URL above and change your password after first login.

For support, contact your administrator.

Regards,
LeadPro LMS Team
"""
        msg = Message(
            subject=subject,
            recipients=[emp.email],
            body=body,
        )
        mail.send(msg)
    except Exception as mail_err:
        current_app.logger.warning(f'Welcome email not sent to {emp.email}: {mail_err}')

    return success_response(
        data=EmployeeSchema().dump(emp),
        message=f'Employee {emp.uid} ({emp.name}) created successfully',
        status_code=201,
    )


@employees_bp.route('/<int:emp_id>', methods=['PUT'])
@admin_required
def update_employee(emp_id):
    emp = Employee.query.get(emp_id)
    if not emp:
        return error_response('Employee not found', 404)

    try:
        data = EmployeeUpdateSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if 'name' in data:
        emp.name = data['name']

    if 'email' in data:
        new_email = data['email'].lower()
        if new_email != emp.email:
            if Employee.query.filter(Employee.email == new_email, Employee.id != emp.id).first():
                return error_response(f'Email "{new_email}" is already used by another employee.', 409)
            emp.email = new_email

    if 'phone' in data:
        emp.phone = data['phone'] or None

    if 'uid' in data and data['uid'] != emp.uid:
        if Employee.query.filter(Employee.uid == data['uid'], Employee.id != emp.id).first():
            return error_response(f'Employee ID "{data["uid"]}" already exists.', 409)
        emp.uid = data['uid']

    if 'role_id' in data:
        role = Role.query.get(data['role_id'])
        if not role:
            return error_response('Selected role does not exist.', 400)
        emp.role_id = role.id

    if 'status' in data:
        emp.status = data['status']

    # Manager assignment — admin sets which manager this employee reports to
    if 'manager_id' in data:
        mid = data['manager_id']
        if mid:
            mgr = Employee.query.get(int(mid))
            if not mgr:
                return error_response('Manager not found.', 400)
            if mgr.role and mgr.role.access_level != 'manager':
                return error_response('Selected employee is not a Manager.', 400)
            if int(mid) == emp_id:
                return error_response('Employee cannot be their own manager.', 400)
        emp.manager_id = mid or None

    if data.get('password'):
        emp.set_password(data['password'])

    db.session.commit()
    return success_response(
        data=EmployeeSchema().dump(emp),
        message=f'{emp.name} updated successfully',
    )


@employees_bp.route('/<int:emp_id>/status', methods=['PATCH'])
@admin_required
def toggle_status(emp_id):
    emp = Employee.query.get(emp_id)
    if not emp:
        return error_response('Employee not found', 404)

    body = request.get_json() or {}
    new_status = body.get('status')

    if new_status in ('Active', 'Inactive'):
        emp.status = new_status
    else:
        emp.status = 'Inactive' if emp.status == 'Active' else 'Active'

    db.session.commit()
    return success_response(
        data=EmployeeSchema().dump(emp),
        message=f'{emp.name} is now {emp.status}',
    )


# ── GET /api/employees/managers — list of all manager-role employees ──
@employees_bp.route('/managers', methods=['GET'])
@jwt_required()
def list_managers():
    """Returns all active employees whose role access_level is 'manager'."""
    from app.models import Role as RoleModel
    mgrs = (Employee.query
            .join(RoleModel, Employee.role_id == RoleModel.id)
            .filter(RoleModel.access_level == 'manager', Employee.status == 'Active')
            .order_by(Employee.name).all())
    return success_response(data=[{
        'id': m.id, 'name': m.name, 'uid': m.uid,
        'role': m.role.name if m.role else '',
    } for m in mgrs])
