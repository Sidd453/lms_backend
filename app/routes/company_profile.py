"""
Company Profile endpoints (singleton — only one row).
Frontend page: settings.html → Company Profile tab

Endpoints:
  GET /api/company   → get company profile (auto-creates if missing)
  PUT /api/company   → update company profile (full replace of provided fields)
"""
from flask import Blueprint, request
from marshmallow import ValidationError

from app.extensions import db
from app.models import CompanyProfile
from app.schemas.masters_schema import CompanyProfileSchema
from app.utils.decorators import admin_required, require_permission
from app.utils.responses import success_response, error_response


company_profile_bp = Blueprint('company_profile', __name__)


def _get_or_create():
    """Singleton — we always work with row id=1. Create one if DB is empty."""
    row = CompanyProfile.query.first()
    if not row:
        row = CompanyProfile(name='My Company Pvt Ltd')
        db.session.add(row)
        db.session.commit()
    return row


@company_profile_bp.route('', methods=['GET'])
@company_profile_bp.route('/', methods=['GET'])
@require_permission('settings')
def get_company():
    row = _get_or_create()
    return success_response(data=CompanyProfileSchema().dump(row))


@company_profile_bp.route('', methods=['PUT'])
@company_profile_bp.route('/', methods=['PUT'])
@admin_required
def update_company():
    row = _get_or_create()

    try:
        data = CompanyProfileSchema(partial=True).load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    # Apply every field that was provided (allow null to clear)
    for field in (
        'name', 'gst_number', 'phone', 'email', 'address',
        'bank_name', 'account_number', 'ifsc_code', 'account_holder',
    ):
        if field in data:
            setattr(row, field, data[field])

    db.session.commit()
    return success_response(
        data=CompanyProfileSchema().dump(row),
        message='Company profile saved successfully',
    )
