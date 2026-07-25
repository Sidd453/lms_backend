"""
Import Lead Fields endpoints.
Frontend page: settings.html → Import Lead Fields tab

Endpoints:
  GET    /api/import-fields        → list all admin-configured import fields
  POST   /api/import-fields        → add a new field (auto-derives key from label)
  PUT    /api/import-fields/<id>   → edit field (label / required / sort_order)
  DELETE /api/import-fields/<id>   → remove field
"""
import re
from flask import Blueprint, request
from marshmallow import ValidationError

from app.extensions import db
from app.models import ImportField
from app.schemas.user_schema import ImportFieldSchema
from flask_jwt_extended import jwt_required
from app.utils.decorators import admin_required, require_permission
from app.utils.responses import success_response, error_response


import_fields_bp = Blueprint('import_fields', __name__)


def _derive_key(label: str) -> str:
    """Convert 'Lead Source Name!' → 'lead_source_name'."""
    key = (label or '').lower().strip()
    key = re.sub(r'[^a-z0-9]+', '_', key)
    key = re.sub(r'^_+|_+$', '', key)
    return key


@import_fields_bp.route('', methods=['GET'])
@import_fields_bp.route('/', methods=['GET'])
@jwt_required()
def list_fields():
    rows = ImportField.query.order_by(ImportField.sort_order, ImportField.id).all()
    return success_response(data=ImportFieldSchema(many=True).dump(rows))


@import_fields_bp.route('', methods=['POST'])
@import_fields_bp.route('/', methods=['POST'])
@admin_required
def create_field():
    try:
        data = ImportFieldSchema().load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    label = data['label'].strip()
    key = _derive_key(label)
    if not key:
        return error_response('Invalid field label — cannot derive a key from it.', 400)

    # Uniqueness: both label and key
    if ImportField.query.filter(
        (ImportField.key == key) | (ImportField.label == label)
    ).first():
        return error_response(f'A field with this name already exists.', 409)

    row = ImportField(
        key=key,
        label=label,
        required=data.get('required', False),
        sort_order=data.get('sort_order', 0),
    )
    db.session.add(row)
    db.session.commit()
    return success_response(
        data=ImportFieldSchema().dump(row),
        message=f'Field "{row.label}" added',
        status_code=201,
    )


@import_fields_bp.route('/<int:row_id>', methods=['PUT'])
@admin_required
def update_field(row_id):
    row = ImportField.query.get(row_id)
    if not row:
        return error_response('Field not found', 404)

    try:
        data = ImportFieldSchema(partial=True).load(request.get_json() or {})
    except ValidationError as e:
        return error_response('Validation failed', 400, errors=e.messages)

    if 'label' in data:
        new_label = data['label'].strip()
        new_key = _derive_key(new_label)
        if not new_key:
            return error_response('Invalid field label.', 400)
        # Uniqueness against other rows
        clash = ImportField.query.filter(
            ImportField.id != row.id,
            ((ImportField.key == new_key) | (ImportField.label == new_label))
        ).first()
        if clash:
            return error_response('A field with this name already exists.', 409)
        row.label = new_label
        row.key = new_key
    if 'required' in data:
        row.required = bool(data['required'])
    if 'sort_order' in data:
        row.sort_order = data['sort_order']

    db.session.commit()
    return success_response(
        data=ImportFieldSchema().dump(row),
        message=f'Field "{row.label}" updated',
    )


@import_fields_bp.route('/<int:row_id>', methods=['DELETE'])
@admin_required
def delete_field(row_id):
    row = ImportField.query.get(row_id)
    if not row:
        return error_response('Field not found', 404)
    name = row.label
    db.session.delete(row)
    db.session.commit()
    return success_response(message=f'Field "{name}" deleted')
