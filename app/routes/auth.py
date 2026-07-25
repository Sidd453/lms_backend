"""
Authentication & password recovery endpoints.
Frontend pages: index.html (login), forgot-password.html, reset-password.html,
                settings.html (My Profile tab)
"""
import hashlib
import random
from datetime import datetime, timedelta
from flask import Blueprint, request, current_app
from flask_jwt_extended import (
    create_access_token, create_refresh_token,
    jwt_required, get_jwt, get_jwt_identity,
)
from marshmallow import ValidationError
 
from app.extensions import db
from app.models import Employee, PasswordResetOTP, JWTBlacklist, Role
from app.schemas.user_schema import (
    LoginSchema, ForgotPasswordSchema, VerifyOTPSchema,
    ResetPasswordSchema, ChangePasswordSchema, EmployeeSchema,
    UpdateProfileSchema,
)
from app.utils.responses import success_response, error_response
 
 
auth_bp = Blueprint('auth', __name__)
 
 
def _hash_otp(otp: str) -> str:
    return hashlib.sha256(otp.encode()).hexdigest()
 
 
def _generate_otp() -> str:
    return f'{random.randint(0, 999999):06d}'
 
 
def _user_payload(emp: Employee) -> dict:
    """Build the user object sent back to the frontend (with perms & access)."""
    data = EmployeeSchema().dump(emp)
    data['permissions'] = (emp.role.permissions or {}) if emp.role else {}
    data['access_level'] = emp.role.access_level if emp.role else None
    return data
 
 
@auth_bp.route('/public-roles', methods=['GET'])
def public_roles():
    """
    Public (no-auth) endpoint returning just role names for the
    login page's "Login As" dropdown. Used by index.html on load.
    """
    rows = Role.query.order_by(Role.id).all()
    data = [{'id': r.id, 'name': r.name, 'access_level': r.access_level} for r in rows]
    return success_response(data=data, message='Public role list')
 
 
@auth_bp.route('/login', methods=['POST'])
def login():
    try:
        data = LoginSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    emp = Employee.query.filter_by(email=data['email'].lower()).first()
    if not emp:
        return error_response('Invalid email or password.', 401)
    if emp.status != 'Active':
        return error_response('This account has been deactivated. Contact your admin.', 403)
    if not emp.check_password(data['password']):
        return error_response('Invalid email or password.', 401)
 
    if data.get('role') and emp.role and emp.role.name != data['role']:
        return error_response('The selected role does not match your account.', 401)
 
    access = create_access_token(identity=str(emp.id))
    refresh = create_refresh_token(identity=str(emp.id))
 
    return success_response(
        data={
            'access_token': access,
            'refresh_token': refresh,
            'user': _user_payload(emp),
        },
        message='Login successful',
    )
 
 
@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
def logout():
    claims = get_jwt()
    jti = claims['jti']
    token_type = claims.get('type', 'access')
    emp_id = int(get_jwt_identity())
    exp_ts = claims.get('exp')
    expires_at = datetime.utcfromtimestamp(exp_ts) if exp_ts else datetime.utcnow() + timedelta(days=30)
 
    if not JWTBlacklist.query.filter_by(jti=jti).first():
        db.session.add(JWTBlacklist(
            jti=jti, token_type=token_type,
            employee_id=emp_id, expires_at=expires_at,
        ))
        db.session.commit()
 
    return success_response(message='Logged out successfully')
 
 
@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    emp_id = get_jwt_identity()
    emp = Employee.query.get(int(emp_id))
    if not emp or emp.status != 'Active':
        return error_response('Account inactive or not found.', 403)
    access = create_access_token(identity=str(emp.id))
    return success_response(data={'access_token': access}, message='Token refreshed')
 
 
@auth_bp.route('/me', methods=['GET'])
@jwt_required()
def me():
    emp_id = get_jwt_identity()
    emp = Employee.query.get(int(emp_id))
    if not emp:
        return error_response('User not found', 404)
    return success_response(data=_user_payload(emp), message='Current user profile')
 
 
@auth_bp.route('/update-profile', methods=['PUT'])
@jwt_required()
def update_profile():
    """Update the logged-in user's own name/email (Settings → My Profile tab)."""
    emp_id = get_jwt_identity()
    emp = Employee.query.get(int(emp_id))
    if not emp:
        return error_response('User not found', 404)
 
    try:
        data = UpdateProfileSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    # Email uniqueness check
    if 'email' in data:
        new_email = data['email'].lower()
        if new_email != emp.email:
            if Employee.query.filter(
                Employee.email == new_email, Employee.id != emp.id
            ).first():
                return error_response(
                    f'Email "{new_email}" is already used by another employee.', 409
                )
            emp.email = new_email
 
    if 'name' in data:
        emp.name = data['name'].strip()
    if 'phone' in data:
        emp.phone = data['phone'] or None
 
    db.session.commit()
    return success_response(data=_user_payload(emp), message='Profile updated successfully')
 
 
@auth_bp.route('/change-password', methods=['POST'])
@jwt_required()
def change_password():
    try:
        data = ChangePasswordSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    emp_id = get_jwt_identity()
    emp = Employee.query.get(int(emp_id))
    if not emp:
        return error_response('User not found', 404)
    if not emp.check_password(data['current_password']):
        return error_response('Current password is incorrect.', 401)
 
    emp.set_password(data['new_password'])
    db.session.commit()
    return success_response(message='Password changed successfully')
 
 
@auth_bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    try:
        data = ForgotPasswordSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    email = data['email'].lower()
    emp = Employee.query.filter_by(email=email).first()
 
    if not emp or emp.status != 'Active':
        return success_response(
            message='If an account with this email exists, an OTP has been sent.',
        )
 
    PasswordResetOTP.query.filter_by(
        employee_id=emp.id, used=False
    ).update({'used': True, 'used_at': datetime.utcnow()})
 
    otp = _generate_otp()
    expires_at = datetime.utcnow() + timedelta(minutes=10)
    record = PasswordResetOTP(
        employee_id=emp.id,
        email=email,
        otp_hash=_hash_otp(otp),
        expires_at=expires_at,
        ip_address=request.remote_addr,
    )
    db.session.add(record)
    db.session.commit()
 
    # ── Send OTP via email ────────────────────────────────────
    try:
        from flask_mail import Message
        from app.extensions import mail
        msg = Message(
            subject='LeadPro LMS — Your Password Reset OTP',
            recipients=[email],
            body=f"""Hello {emp.name},
 
You requested a password reset for your LeadPro LMS account.
 
Your OTP: {otp}
 
This OTP is valid for 10 minutes. Do not share it with anyone.
 
If you did not request this, please ignore this email.
 
Regards,
LeadPro LMS Team
""")
        mail.send(msg)
    except Exception as mail_err:
        current_app.logger.warning(f'OTP email not sent to {email}: {mail_err}')
 
    response_data = None
    if current_app.config.get('DEBUG'):
        response_data = {
            'otp_dev_only': otp,
            'expires_at': expires_at.isoformat(),
        }
 
    return success_response(
        data=response_data,
        message='If an account with this email exists, an OTP has been sent (valid for 10 minutes).',
    )
 
 
@auth_bp.route('/verify-otp', methods=['POST'])
def verify_otp():
    try:
        data = VerifyOTPSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    record = PasswordResetOTP.query.filter_by(
        email=data['email'].lower(), used=False
    ).order_by(PasswordResetOTP.created_at.desc()).first()
 
    if not record:
        return error_response('Invalid or expired OTP.', 400)
    if record.expires_at < datetime.utcnow():
        return error_response('OTP has expired. Please request a new one.', 400)
    if record.otp_hash != _hash_otp(data['otp']):
        return error_response('Invalid OTP.', 400)
 
    return success_response(message='OTP verified successfully. You can now set a new password.')
 
 
@auth_bp.route('/reset-password', methods=['POST'])
def reset_password():
    try:
        data = ResetPasswordSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)
 
    record = PasswordResetOTP.query.filter_by(
        email=data['email'].lower(), used=False
    ).order_by(PasswordResetOTP.created_at.desc()).first()
 
    if not record:
        return error_response('Invalid or expired OTP.', 400)
    if record.expires_at < datetime.utcnow():
        return error_response('OTP has expired. Please request a new one.', 400)
    if record.otp_hash != _hash_otp(data['otp']):
        return error_response('Invalid OTP.', 400)
 
    emp = Employee.query.get(record.employee_id)
    if not emp or emp.status != 'Active':
        return error_response('Account not found or inactive.', 404)
 
    emp.set_password(data['new_password'])
    record.used = True
    record.used_at = datetime.utcnow()
    db.session.commit()
 
    return success_response(message='Password reset successfully. Please log in with your new password.')
 
 
# ── User Preferences (column visibility etc.) ─────────────────
@auth_bp.route('/preferences', methods=['GET'])
@jwt_required()
def get_preferences():
    from app.models import Employee
    from flask_jwt_extended import get_jwt_identity
    emp = Employee.query.get(get_jwt_identity())
    if not emp:
        return error_response('Employee not found', 404)
    return success_response(data=emp.preferences or {})
 
 
@auth_bp.route('/preferences', methods=['PUT'])
@jwt_required()
def save_preferences():
    from app.models import Employee
    from flask_jwt_extended import get_jwt_identity
    emp = Employee.query.get(get_jwt_identity())
    if not emp:
        return error_response('Employee not found', 404)
    body = request.get_json() or {}
    # Merge with existing prefs so other keys are preserved
    prefs = dict(emp.preferences or {})
    prefs.update(body)
    emp.preferences = prefs
    db.session.commit()
    return success_response(data=emp.preferences, message='Preferences saved')
 