"""
Interactive CLI to create an admin employee from the terminal.

Usage:
    python create_admin.py

The script will prompt you for:
    - Full Name
    - Email
    - Phone (optional)
    - Role (will auto-create 'Admin' locked role if it doesn't exist)
    - Password (hidden input, confirmed twice)

Employee UID (EMP-YYYY-NNNN) is auto-generated.
"""
import getpass
import re
import sys
from datetime import datetime
from app import create_app
from app.extensions import db
from app.models import Role, Employee


# All 11 permission keys (matching the sidebar 1:1)
FULL_PERMISSIONS = {
    'dashboard':         True,
    'all_leads':         True,
    'add_lead':          True,
    'followups':         True,
    'quotations':        True,
    'proforma_invoices': True,
    'final_invoices':    True,
    'import_leads':      True,
    'reports':           True,
    'employees':         True,
    'settings':          True,
}

EMPTY_PERMISSIONS = {k: False for k in FULL_PERMISSIONS.keys()}


# ─── Helpers ────────────────────────────────────────────────
def prompt(label, required=True, default=None):
    """Ask for input with optional default."""
    suffix = f' [{default}]' if default else ''
    while True:
        value = input(f'{label}{suffix}: ').strip()
        if not value and default:
            return default
        if not value and not required:
            return ''
        if value:
            return value
        print('  ⚠️  This field is required. Please enter a value.\n')


def prompt_password():
    """Hidden password input with confirmation."""
    while True:
        pwd = getpass.getpass('Password (min 6 chars, hidden): ').strip()
        if len(pwd) < 6:
            print('  ⚠️  Password must be at least 6 characters long.\n')
            continue
        confirm = getpass.getpass('Confirm Password: ').strip()
        if pwd != confirm:
            print('  ⚠️  Passwords do not match. Try again.\n')
            continue
        return pwd


def valid_email(email):
    return bool(re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', email))


def generate_next_uid():
    """Generate the next employee UID: EMP-YYYY-NNNN."""
    year = datetime.utcnow().year
    prefix = f'EMP-{year}-'
    existing = Employee.query.filter(Employee.uid.like(f'{prefix}%')).all()
    max_num = 0
    for e in existing:
        try:
            num = int(e.uid.split('-')[-1])
            max_num = max(max_num, num)
        except (ValueError, IndexError):
            continue
    return f'{prefix}{str(max_num + 1).zfill(4)}'


def choose_role():
    """
    Let admin pick an existing role or create a new one.
    Returns a Role instance.
    """
    roles = Role.query.order_by(Role.id).all()

    if not roles:
        # First run — no roles exist yet. Auto-create the locked Admin role.
        print('\nℹ️  No roles found. Creating the built-in "Admin" role automatically...')
        admin_role = Role(
            name='Admin',
            access_level='full',
            locked=True,
            permissions=FULL_PERMISSIONS,
        )
        db.session.add(admin_role)
        db.session.commit()
        print(f'✅ Created "Admin" role (id={admin_role.id}, locked=True)\n')
        return admin_role

    print('\n📋 Available roles:')
    for i, r in enumerate(roles, 1):
        lock_icon = '🔒' if r.locked else '  '
        print(f'   {i}. {lock_icon} {r.name}  ({r.access_level})')
    print(f'   {len(roles) + 1}. ➕ Create a new role')
    print()

    while True:
        choice = prompt('Pick a role by number', required=True)
        if not choice.isdigit():
            print('  ⚠️  Please enter a number.\n')
            continue
        choice = int(choice)
        if 1 <= choice <= len(roles):
            selected = roles[choice - 1]
            print(f'✅ Selected role: {selected.name}\n')
            return selected
        if choice == len(roles) + 1:
            return create_new_role()
        print(f'  ⚠️  Please enter a number between 1 and {len(roles) + 1}.\n')


def create_new_role():
    """Interactive new role creation."""
    print('\n━━━ Create New Role ━━━')
    name = prompt('Role Name (e.g. Sales Manager, BDE)', required=True)

    # Check duplicate
    if Role.query.filter_by(name=name).first():
        print(f'  ⚠️  Role "{name}" already exists. Aborting.\n')
        sys.exit(1)

    print('\nAccess levels:')
    print('   1. full      (same as Admin — all permissions enabled)')
    print('   2. manager   (start with NO permissions — you decide below)')
    print('   3. employee  (start with NO permissions — you decide below)')
    print()

    while True:
        lvl_choice = prompt('Pick access level (1-3)', required=True)
        if lvl_choice == '1':
            access = 'full'; perms = FULL_PERMISSIONS.copy(); break
        if lvl_choice == '2':
            access = 'manager'; perms = EMPTY_PERMISSIONS.copy(); break
        if lvl_choice == '3':
            access = 'employee'; perms = EMPTY_PERMISSIONS.copy(); break
        print('  ⚠️  Please enter 1, 2, or 3.\n')

    # For non-full levels, ask admin to toggle permissions interactively
    if access != 'full':
        print('\n━━━ Configure Permissions ━━━')
        print('Type y/n for each permission (Enter = n):\n')
        permission_labels = [
            ('dashboard',         'Dashboard'),
            ('all_leads',         'All Leads'),
            ('add_lead',          'Add Lead'),
            ('followups',         'Follow-ups'),
            ('quotations',        'Quotations'),
            ('proforma_invoices', 'Proforma Invoices'),
            ('final_invoices',    'Final Invoices'),
            ('import_leads',      'Import Leads'),
            ('reports',           'Reports'),
            ('employees',         'Employees'),
            ('settings',          'Settings'),
        ]
        for key, label in permission_labels:
            ans = input(f'  {label} (y/n): ').strip().lower()
            perms[key] = (ans == 'y' or ans == 'yes')

    new_role = Role(name=name, access_level=access, locked=False, permissions=perms)
    db.session.add(new_role)
    db.session.commit()
    enabled = [k for k, v in perms.items() if v]
    print(f'\n✅ Created role "{name}" with {len(enabled)} permission(s) enabled:')
    for k in enabled:
        print(f'   • {k}')
    print()
    return new_role


# ─── Main flow ──────────────────────────────────────────────
def main():
    app = create_app()
    with app.app_context():
        print('\n' + '=' * 60)
        print('  🚀 LMS — Create Admin / Employee')
        print('=' * 60)

        # ── Basic details ─────────────────────────────
        print('\n━━━ Employee Details ━━━')
        name = prompt('Full Name', required=True)

        while True:
            email = prompt('Email Address', required=True).lower()
            if not valid_email(email):
                print('  ⚠️  Invalid email format. Try again.\n')
                continue
            if Employee.query.filter_by(email=email).first():
                print(f'  ⚠️  An employee with email "{email}" already exists.\n')
                continue
            break

        phone = prompt('Phone (optional — press Enter to skip)', required=False)

        # ── Role ──────────────────────────────────────
        role = choose_role()

        # ── Password ──────────────────────────────────
        print('━━━ Set Password ━━━')
        password = prompt_password()

        # ── Auto-generate UID ─────────────────────────
        uid = generate_next_uid()

        # ── Create employee ───────────────────────────
        emp = Employee(
            uid=uid,
            name=name,
            email=email,
            phone=phone or None,
            role=role,
            status='Active',
            joined_at=datetime.utcnow(),
        )
        emp.set_password(password)
        db.session.add(emp)
        db.session.commit()

        # ── Success summary ───────────────────────────
        print('\n' + '=' * 60)
        print('  ✅ Employee Created Successfully!')
        print('=' * 60)
        print(f'   UID:        {emp.uid}')
        print(f'   Name:       {emp.name}')
        print(f'   Email:      {emp.email}')
        print(f'   Phone:      {emp.phone or "—"}')
        print(f'   Role:       {role.name} ({role.access_level})')
        print(f'   Status:     {emp.status}')
        print(f'   Joined:     {emp.joined_at.strftime("%d %b %Y, %I:%M %p")}')
        print('=' * 60)
        print(f'   🔐 Login with:  {emp.email}  /  (the password you just set)')
        print('=' * 60 + '\n')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\n\n❌ Cancelled by user.\n')
        sys.exit(1)
    except Exception as e:
        print(f'\n❌ Error: {e}\n')
        sys.exit(1)
